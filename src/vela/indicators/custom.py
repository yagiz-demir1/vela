"""Kullanıcı tarafından yazılan Python göstergelerini derleme ve hesaplama modülü (G-132)."""

import ast
import re
import textwrap
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from vela.strategies.guard import check_params, facade
from vela.strategies.python_strategy import call_arguments, rare_cuts

OUTPUT_NAME = re.compile(r"[a-z_][a-z0-9_]*")


@dataclass
class CustomIndicator:
    """Derlenmiş kullanıcı göstergesi nesnesi."""
    name: str
    func: Any
    params: Dict[str, Any] = field(default_factory=dict)
    panel: str = "alt"
    levels: Tuple[float, ...] = ()

    def compute(self, prices: pd.DataFrame, **params) -> pd.DataFrame:
        """Göstergeyi hesaplar ve çıktıları doğrulayıp DataFrame olarak döndürür."""
        p_obj, f, g = call_arguments(self.params, params, prices)

        try:
            result = self.func(f, g, p_obj)
        except Exception as exc:
            raise ValueError(f"Gösterge çalışırken hata: {exc}")

        # Çıktı tipi ve miktar kontrolü
        if isinstance(result, pd.Series):
            outputs = {"deger": result}
        elif isinstance(result, dict):
            outputs = result
        else:
            raise ValueError("Gösterge dönüşü pd.Series veya dict[str, Series] olmalıdır.")

        if not (1 <= len(outputs) <= 8):
            raise ValueError(f"Gösterge 1 ile 8 arasında çıktı üretmelidir, {len(outputs)} çıktı bulundu.")

        frames = []
        for name, ser in outputs.items():
            if not OUTPUT_NAME.fullmatch(name):
                raise ValueError(f"Geçersiz çıktı adı: {name}")
            if not isinstance(ser, pd.Series):
                raise ValueError(f"{name} çıktısı bir pandas Serisi olmalıdır.")
            if len(ser) != len(prices):
                raise ValueError(f"{name} çıktısı uzunluğu fiyat verisiyle aynı olmalıdır.")
            if not ser.index.equals(prices.index):
                raise ValueError(f"{name} çıktısı indeksi fiyat verisiyle aynı olmalıdır.")

            # Tip kontrolü ve float64 dönüşümü
            if pd.api.types.is_bool_dtype(ser.dtype):
                frames.append(ser.astype(float).rename(name))
            elif pd.api.types.is_numeric_dtype(ser.dtype):
                frames.append(ser.astype(np.float64).rename(name))
            else:
                raise ValueError(f"{name} çıktısı sayı veya mantıksal değer içermelidir.")

        return pd.concat(frames, axis=1)

    def param_specs(self) -> Dict[str, Dict[str, Any]]:
        """Parametre özelliklerini (tip, varsayılan, sınırlar) döndürür."""
        specs = {}
        for name, val in self.params.items():
            if isinstance(val, int):
                specs[name] = {
                    "type": "int",
                    "default": val,
                    "min": int(val - 100),
                    "max": int(val + 100),
                    "step": 1
                }
            else:
                specs[name] = {
                    "type": "float",
                    "default": float(val),
                    "min": float(val - 10.0),
                    "max": float(val + 10.0),
                    "step": 0.1
                }
        return specs

def compile_indicator(code: str) -> CustomIndicator:
    """Metin halindeki kodu derleyip CustomIndicator nesnesi üretir."""
    collected = []

    def gosterge(ad: str, parametreler: Optional[Dict] = None, panel: str = "alt", seviyeler: Optional[List[float]] = None):
        if not ad or not ad.strip():
            raise ValueError("Gösterge adı ('ad') boş olamaz.")
        if panel not in ("alt", "fiyat"):
            raise ValueError(f"Geçersiz panel: {panel} ('alt' veya 'fiyat' olmalı)")
        if parametreler:
            for p_name, p_val in parametreler.items():
                if not isinstance(p_val, (int, float)) or isinstance(p_val, bool):
                    raise ValueError(f"'{p_name}' parametre değeri sayı olmalıdır.")

        def decorator(f):
            collected.append({
                "name": ad,
                "func": f,
                "params": check_params(parametreler or {}),
                "panel": panel,
                "levels": tuple(float(s) for s in (seviyeler or []))
            })
            return f
        return decorator

    from vela.strategies.sandbox import safe_globals  # G-907: kısıtlı yerleşikler

    env = safe_globals(gosterge=gosterge, pd=facade("pandas"), np=facade("numpy"))

    try:
        exec(code, env)
    except SyntaxError as exc:
        raise ValueError(f"Sözdizimi hatası: satır {exc.lineno}")
    except Exception as exc:
        raise ValueError(f"Kod derlenirken hata: {exc}")

    if not collected:
        raise ValueError("@gosterge ile işaretli bir fonksiyon bulunamadı.")
    if len(collected) > 1:
        raise ValueError("Birden fazla @gosterge fonksiyonu tanımlanamaz.")

    return CustomIndicator(**collected[0])


class _Embedding(ast.NodeTransformer):
    """Modül kodunu bir fonksiyonun içinde aynı çalışır yapar: modül düzeyindeki `@gosterge`yi bulup kaldırır, `global`i
    `nonlocal`e çevirir (modülün adları artık saran fonksiyonundur)."""

    def __init__(self) -> None:
        self.depth = 0
        self.shared: set[str] = set()
        self.found: list[tuple[str, ast.Call]] = []

    def _scope(self, node):
        self.depth += 1
        self.generic_visit(node)
        self.depth -= 1
        return node

    visit_ClassDef = _scope

    def visit_FunctionDef(self, node: ast.FunctionDef):
        if self.depth == 0:
            marks = [d for d in node.decorator_list if isinstance(d, ast.Call) and getattr(d.func, "id", None) == "gosterge"]
            self.found += [(node.name, mark) for mark in marks]
            node.decorator_list = [d for d in node.decorator_list if d not in marks]
        return self._scope(node)

    def visit_Global(self, node: ast.Global):
        self.shared.update(node.names)
        return ast.Nonlocal(node.names) if self.depth else ast.Pass()


def embedded_source(code: str, name: str) -> str:
    """Göstergeyi strateji kodunun içinde çağrılabilir yapan parça (G-1641): `name(f, g, Ayar_name(ayarlar…), çıktı)`.

    Kodun tamamı `name` fonksiyonunun içine alınır: iki göstergenin aynı adlı yardımcı fonksiyonları karışmaz. `Ayar_name`
    göstergenin gördüğü `p`dir; ayarlar `@gosterge(parametreler=...)` sırasıyla verilir. çıktı None ise ilk çıktı."""
    embedding = _Embedding()
    tree = embedding.visit(ast.parse(code))
    if not embedding.found:
        raise ValueError("@gosterge ile işaretli bir fonksiyon bulunamadı.")
    if len(embedding.found) > 1:
        raise ValueError("Birden fazla @gosterge fonksiyonu tanımlanamaz.")
    function, mark = embedding.found[0]
    values = [*mark.args[1:2], *(k.value for k in mark.keywords if k.arg == "parametreler")]
    params = list(ast.literal_eval(values[0]) or {}) if values else []
    check_params(dict.fromkeys(params, 0))  # adlar koda yazılacak: düz ad olmalı
    settings = [f"        self.{key} = ayar_{key}" for key in params] or ["        pass"]
    return "\n".join([
        f"class Ayar_{name}:",
        f"    def __init__({', '.join(['self', *(f'ayar_{key}' for key in params)])}):",
        *settings,
        "",
        f"def {name}(f_, g_, ayar_, cikti_):",  # göstergenin kendi f, g, p gibi adlarıyla karışmasın
        *[f"    {key}: None" for key in sorted(embedding.shared)],  # değersiz bildirim: `nonlocal` adı burada bulsun
        textwrap.indent(ast.unparse(tree), "    "),
        f"    sonuc_ = {function}(f_, g_, ayar_)",
        "    if isinstance(sonuc_, dict):",
        "        sonuc_ = sonuc_[cikti_ or list(sonuc_)[0]]",
        "    return sonuc_.astype(float)",
        "",
    ])


def _unusual_days(output: pd.DataFrame) -> List[np.ndarray]:
    """Her çıktıda değerin alışılmıştan farklı olduğu günler: işaret gibi çoğu gün aynı (ya da boş) kalan çıktılar için."""
    found = []
    for column in output.columns:
        values = output[column]
        common = values.mode()
        found.append((values.notna() & (values != common.iloc[0])).to_numpy() if len(common) else values.notna().to_numpy())
    return found


def lookahead_dates(indicator: CustomIndicator, prices: pd.DataFrame, **params) -> List[pd.Timestamp]:
    """Geleceğe bakma hatasını tespit eder."""
    n = len(prices)
    if n < 2:
        return []

    start = 0
    if n < 5:
        cuts = [n]
    else:
        start = int(n * 0.3)
        cuts = np.unique(np.linspace(start, n, 20, dtype=int)).tolist()
        if n not in cuts:
            cuts.append(n)

    full_out = indicator.compute(prices, **params)
    if n >= 5:
        cuts = sorted({*cuts, *rare_cuts(_unusual_days(full_out), start)})
    diff_days = set()

    for cut in cuts:
        if cut == 0: continue
        part_prices = prices.iloc[:cut]
        try:
            part_out = indicator.compute(part_prices, **params)
            expected = full_out.iloc[:cut]
            
            p_val = part_out.to_numpy()
            e_val = expected.to_numpy()
            
            if p_val.shape != e_val.shape:
                diff_days.add(part_prices.index[-1])
                continue

            mismatch = ~np.isclose(p_val, e_val, equal_nan=True)
            if mismatch.any():
                mismatch_indices = np.where(mismatch.any(axis=1))[0]
                diff_days.update(part_prices.index[mismatch_indices])
        except Exception:
            diff_days.add(part_prices.index[-1])

    return sorted(list(diff_days))
