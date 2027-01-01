"""Kural kurucudan Python strateji kodu üreten modül (G-126).

Bir seri `{"name", "params", "column", "timeframe", "lag"}` sözlüğüdür. `lag` (G-1640) kaç mum önceki değerin
kullanıldığıdır. Adı `ozel:` ile başlayan seri kullanıcının kendi göstergesidir (G-1641): kodu stratejinin içine yazılır,
böylece test edilen strateji tek başına çalışır ve gösterge sonradan değişse de eski sonuç değişmez.
"""

import json
from typing import List
from vela.indicators import registry as indicator_registry
from vela.indicators.custom import OUTPUT_NAME, embedded_source
from vela.indicators.timeframe import CODE_NAMES, TIMEFRAME_NAMES

OPERATOR_TEXT = {">": "büyüktür", "<": "küçüktür", "crosses_above": "yukarı keser", "crosses_below": "aşağı keser"}
MAX_LAG = 250  # en çok bu kadar mum önceki değer (yaklaşık bir yıl)


def _describe(rule: dict) -> str:
    """Kuralın okunur hâli (üretilen kodun başındaki yorum için), ör. "sma(window=20) yukarı keser sma(window=50)"."""
    def part(spec):
        if not isinstance(spec, dict):
            return f"{spec:g}" if isinstance(spec, (int, float)) else str(spec)
        params = ", ".join(f"{k}={v}" for k, v in (spec.get("params") or {}).items())
        text = spec["name"] if spec["name"] == "close" and not params else f"{spec['name']}({params})"
        text = f"{text}[{spec['column']}]" if spec.get("column") else text
        text = f"{text} {spec['lag']} mum önce" if spec.get("lag") else text
        return f"{text} ({TIMEFRAME_NAMES[spec['timeframe']]})" if spec.get("timeframe") else text
    return " ".join([part(rule["left"]), OPERATOR_TEXT.get(rule["op"], str(rule["op"])), part(rule["right"])])


def _python_name(name: str) -> str:
    """Kodda kullanılan ad: `ozel:yumusak-rsi` → `ozel_yumusak_rsi`; yerleşik göstergenin adı değişmez."""
    return name.replace(":", "_").replace("-", "_")


def rules_to_code(name: str, entry: List[dict], exit: List[dict] | None,
                  entry_join: str = "ve", exit_join: str = "veya", 
                  direction: str = "uzun", custom: dict[str, dict] | None = None) -> str:
    """Kural listelerini çalıştırılabilir Python strateji koduna çevirir.

    `exit` None ise ayrı çıkış yoktur (G-1643): giriş koşulu bozulunca çıkılır.
    `custom`: kurallarda geçen kendi göstergeleri, adıyla (`ozel:<dosya>`): {"file", "code", "params"}."""
    custom = custom or {}
    # Girdi doğrulamaları
    if not name or not name.strip():
        raise ValueError("strateji adı (name) boş olamaz")
    if not entry:
        raise ValueError("giriş kuralı listesi en az bir kural içermelidir")
    if exit is not None and not exit:
        raise ValueError("çıkış kuralı listesi en az bir kural içermelidir")
    if entry_join not in ("ve", "veya"):
        raise ValueError(f"geçersiz giriş bağlacı (entry_join): {entry_join} (ve/veya olmalı)")
    if exit_join not in ("ve", "veya"):
        raise ValueError(f"geçersiz çıkış bağlacı (exit_join): {exit_join} (ve/veya olmalı)")
    if direction not in ("uzun", "kisa"):
        raise ValueError(f"geçersiz yön (direction): {direction} (uzun/kisa olmalı)")

    allowed_ops = (">", "<", "crosses_above", "crosses_below")
    
    # Parametre ve gösterge haritalama
    strat_params = {}
    unique_indicator_defs = {} # (name, tuple(sorted_params.items())) -> mapping_of_param_names
    param_base_counts = {}
    
    threshold_counter = 1
    rule_thresholds = {}  # id(rule_dict) -> param_name

    def scan_specs(rules):
        nonlocal threshold_counter
        for r in rules:
            if r["op"] not in allowed_ops:
                raise ValueError(f"bilinmeyen işlem: {r['op']}")
            
            for part in ["left", "right"]:
                spec = r.get(part)
                if not isinstance(spec, dict):
                    continue
                
                ind_name = spec["name"]
                timeframe = spec.get("timeframe")
                # 08.12: parçanın zaman dilimi; boşsa grafiğin (stratejinin) kendi mumları.
                if timeframe and timeframe not in CODE_NAMES:
                    raise ValueError(f"bilinmeyen zaman dilimi: {timeframe} (haftalık için 1w, aylık için 1mo)")
                lag = spec.get("lag") or 0
                if isinstance(lag, bool) or not isinstance(lag, int) or not 0 <= lag <= MAX_LAG:
                    raise ValueError(f"kaç mum önce sayısı 0 ile {MAX_LAG} arasında tam sayı olmalı: {lag!r}")
                if lag and timeframe:
                    raise ValueError("haftalık ya da aylık değerde kaç mum önce seçilemez")
                if ind_name == "close":
                    continue
                
                if ind_name in custom:
                    if timeframe:
                        raise ValueError("kendi göstergelerinde haftalık ya da aylık değer seçilemez")
                    if spec.get("column") and not OUTPUT_NAME.fullmatch(spec["column"]):  # koda ve açıklamasına yazılır
                        raise ValueError(f"Geçersiz çıktı adı: {spec['column']}")
                    known_params = custom[ind_name]["params"]
                else:
                    try:
                        defn = indicator_registry.get(ind_name)
                    except ValueError:
                        raise ValueError(f"bilinmeyen gösterge: {ind_name}")
                    col = spec.get("column")
                    if col and col not in defn.outputs:
                        raise ValueError(f"göstergede ({ind_name}) olmayan çıktı sütunu: {col}")
                    known_params = defn.param_specs
                
                p_dict = spec.get("params") or {}
                # Parametre adları koda yazılır: sadece göstergenin kendi parametreleri ve sayı değerleri kabul edilir.
                for pk, pv in p_dict.items():
                    if pk not in known_params:
                        raise ValueError(f"{ind_name} göstergesinde bilinmeyen parametre: {pk}")
                    if isinstance(pv, bool) or not isinstance(pv, (int, float)):
                        raise ValueError(f"{ind_name} göstergesinin {pk} parametresi sayı olmalı: {pv!r}")
                if p_dict:
                    p_items = tuple(sorted(p_dict.items()))
                    key = (ind_name, p_items, timeframe)
                    if key not in unique_indicator_defs:
                        mapping = {}
                        for pk, pv in p_items:
                            # Haftalık/aylık parçanın parametresi ayrı ad alır (tarama ikisini ayrı değiştirebilsin).
                            prefix = f"{CODE_NAMES[timeframe]}_" if timeframe else ""
                            base = f"{prefix}{_python_name(ind_name)}_{pk}"
                            count = param_base_counts.get(base, 0) + 1
                            # Kendi göstergesinin ayarı "n_2" adını taşıyabilir: alınmış ad atlanır.
                            while (p_name := base if count == 1 else f"{base}_{count}") in strat_params:
                                count += 1
                            param_base_counts[base] = count
                            mapping[pk] = p_name
                            strat_params[p_name] = pv
                        unique_indicator_defs[key] = mapping
            
            if not isinstance(r["right"], dict):
                if isinstance(r["right"], bool) or not isinstance(r["right"], (int, float)):
                    raise ValueError(f"eşik sayı olmalı: {r['right']!r}")
                p_name = f"esik_{threshold_counter}"
                threshold_counter += 1
                strat_params[p_name] = float(r["right"])
                rule_thresholds[id(r)] = p_name

    scan_specs(entry)
    scan_specs(exit or [])

    var_lines = []
    unique_vars = {} # (name, params_tuple, col) -> variable_name
    v_counter = 1

    def get_var(spec):
        nonlocal v_counter
        ind_name = spec["name"]
        p_dict = spec.get("params") or {}
        p_items = tuple(sorted(p_dict.items()))
        col = spec.get("column")
        timeframe = spec.get("timeframe")
        lag = spec.get("lag") or 0
        key = (ind_name, p_items, col, timeframe, lag)
        
        if key in unique_vars:
            return unique_vars[key]
        
        v_name = f"v{v_counter}"
        v_counter += 1
        unique_vars[key] = v_name
        
        within = f"{CODE_NAMES[timeframe]}." if timeframe else ""  # f.haftalik.close, g.aylik.rsi(...)
        shifted = f".shift({lag})" if lag else ""
        if ind_name == "close":
            var_lines.append(f"    {v_name} = f.{within}close{shifted}")
        elif ind_name in custom:
            p_map = unique_indicator_defs.get((ind_name, p_items, timeframe), {})
            values = ", ".join(f"p.{p_map[k]}" if k in p_map else repr(v) for k, v in custom[ind_name]["params"].items())
            own = _python_name(ind_name)
            output = json.dumps(col) if col else "None"  # None: göstergenin ilk çıktısı
            var_lines.append(f"    {v_name} = {own}(f, g, Ayar_{own}({values}), {output}){shifted}")
        else:
            p_map = unique_indicator_defs.get((ind_name, p_items, timeframe), {})
            args = ", ".join(f"{k}=p.{v}" for k, v in p_map.items())
            defn = indicator_registry.get(ind_name)
            
            call = f"g.{within}{ind_name}({args})"
            if col:
                if len(defn.outputs) > 1:
                    var_lines.append(f"    {v_name} = {call}[{json.dumps(col)}]{shifted}")
                else:
                    var_lines.append(f"    {v_name} = {call}{shifted}")
            elif len(defn.outputs) > 1:
                var_lines.append(f"    {v_name} = {call}.iloc[:, 0]{shifted}")
            else:
                var_lines.append(f"    {v_name} = {call}{shifted}")
        return v_name

    cond_counter = 1
    def build_expr(rules, join_type):
        nonlocal cond_counter
        cond_vars = []
        for r in rules:
            l_var = get_var(r["left"])
            if isinstance(r["right"], dict):
                r_expr = get_var(r["right"])
                r_is_scalar = False
            else:
                r_expr = f"p.{rule_thresholds[id(r)]}"
                r_is_scalar = True
            
            c_name = f"c{cond_counter}"
            cond_counter += 1
            op = r["op"]
            
            if op == ">":
                line = f"({l_var} > {r_expr})"
            elif op == "<":
                line = f"({l_var} < {r_expr})"
            elif op == "crosses_above":
                if r_is_scalar:
                    line = f"(({l_var}.shift(1) <= {r_expr}) & ({l_var} > {r_expr}))"
                else:
                    line = f"(({l_var}.shift(1) <= {r_expr}.shift(1)) & ({l_var} > {r_expr}))"
            elif op == "crosses_below":
                if r_is_scalar:
                    line = f"(({l_var}.shift(1) >= {r_expr}) & ({l_var} < {r_expr}))"
                else:
                    line = f"(({l_var}.shift(1) >= {r_expr}.shift(1)) & ({l_var} < {r_expr}))"
            
            var_lines.append(f"    {c_name} = {line}.fillna(False).astype(bool)")
            cond_vars.append(c_name)
            
        op_sym = " & " if join_type == "ve" else " | "
        return f"({op_sym.join(cond_vars)})"

    entry_expr = build_expr(entry, entry_join)
    exit_expr = build_expr(exit, exit_join) if exit is not None else f"~{entry_expr}"

    # Türkçe karakterler kodda okunur kalsın (ensure_ascii=False); tırnak ve satır sonu yine kaçışlı yazılır.
    header = (f"@strateji(ad={json.dumps(name, ensure_ascii=False)}, "
              f"parametreler={json.dumps(strat_params, ensure_ascii=False)}, yon={json.dumps(direction)})")
    used = sorted({key[0] for key in unique_vars if key[0] in custom})
    lines = [
        "# Kural kurucu ile oluşturuldu (değiştirilebilir).",
        f"# Giriş ({entry_join}): " + "; ".join(_describe(r) for r in entry),
        "# Çıkış: giriş koşulu bozulunca." if exit is None else f"# Çıkış ({exit_join}): " + "; ".join(_describe(r) for r in exit),
        *[embedded_source(custom[own]["code"], _python_name(own)) for own in used],
        header,
        "def strategy(f, g, p):",
    ] + var_lines + [
        f"    return {entry_expr}, {exit_expr}"
    ]
    
    return "\n".join(lines) + "\n"
