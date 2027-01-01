"""Parametre arama (G-829, Yağız 19.12 "kurduğumuz stratejinin değerlerini istediğimiz aralıklarla değiştirerek ideal
sayıları bulalım"): yapay zekâsız aday kaynağı.

Kodun `@strateji(..., parametreler={...})` sözlüğündeki sayı değerleri kullanıcının verdiği başlangıç:bitiş:adım
aralıklarıyla değiştirilir; her kombinasyon ayrı bir aday koddur (değer koda yazılır, yorumlar ve geri kalan kod
aynen kalır). Adaylar araştırma oturumunda Gemini ve şablon adaylarıyla aynı ölçülür (`vela.research.session`):
sadece geliştirme dönemi, her kombinasyon bir deneme (kaynak "parametre"), şans testi bütün denemelerle.

- Sınırlar burada tek yerdedir (G-906): sayfa da buradan okur (`GET /api/research/param-limits`). Çok kombinasyon
  şans düzeltmesini sertleştirir: en iyi kombinasyonun "iyi" görünmesi şans olabilir; final ve çapraz test bu yüzden
  ayrı.
- Bitiş dahildir; adıma tam bölünmüyorsa bitişi geçmeyen son değer alınır.
"""

import ast
import re
from functools import lru_cache
from itertools import product
from math import prod

from vela.research.own_code import OwnCodeProposer
from vela.ui.saved_strategies import decorator_calls

SOURCE = "parametre"
MAX_COMBOS = 5000  # G-906 (Yağız 20.12): 200'den
MAX_VALUES = 200  # bir parametrenin en çok değeri (G-906: 50'den)
# G-906: bir kombinasyonun süresi ölçüldü (22.12, 4 çekirdekli Linux, günlük 10–26 yıl, 20 kombinasyon): kod ayrı
# süreçte başladığı için sabit pay büyük, sembol başına pay küçük (1 sembol 0,49–0,62 sn, 25 sembol 0,58–0,65 sn).
BASE_SECONDS = 0.55
SYMBOL_SECONDS = 0.004


def _params_dict(code: str) -> ast.Dict | None:
    for decorator in decorator_calls(code, "strateji"):
        for keyword in decorator.keywords:
            if keyword.arg == "parametreler" and isinstance(keyword.value, ast.Dict):
                return keyword.value
    return None


def _number(node: ast.expr) -> int | float | None:
    try:
        value = ast.literal_eval(node)
    except ValueError:
        return None
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def _number_nodes(code: str) -> dict[str, ast.expr]:
    """Sayı değerli parametrelerin ad → değer düğümü (yazıldığı sırayla)."""
    table = _params_dict(code)
    if table is None:
        return {}
    nodes = {}
    for key, value in zip(table.keys, table.values):
        if isinstance(key, ast.Constant) and isinstance(key.value, str) and _number(value) is not None:
            nodes[key.value] = value
    return nodes


@lru_cache(maxsize=2 * MAX_COMBOS)  # G-906: büyük aramada her yenilemede aynı binlerce kod yeniden okunmaz
def _code_params(code: str) -> tuple[tuple[str, int | float], ...]:
    return tuple((name, _number(node)) for name, node in _number_nodes(code).items())


def code_params(code: str) -> dict[str, int | float]:
    """Koddaki sayı parametreleri ve varsayılan değerleri (metin parametreleri atlanır). Sözlük yoksa boş."""
    return dict(_code_params(code))


def estimate_rates(last: dict | None) -> dict[str, float]:
    """Süre tahmininin payları: kombinasyon başına saniye = `base_seconds` + sembol sayısı × `symbol_seconds`.

    `last`: bu bilgisayardaki son aramanın ölçümü `{"seconds": kombinasyon başına, "symbols": sembol sayısı}`
    (`store.last_pace`); varsa sabit ölçüm onun hızına göre ölçeklenir, yoksa olduğu gibi kullanılır.
    """
    scale = 1.0 if last is None else last["seconds"] / (BASE_SECONDS + last["symbols"] * SYMBOL_SECONDS)
    return {"base_seconds": scale * BASE_SECONDS, "symbol_seconds": scale * SYMBOL_SECONDS}


def _text(value: int | float) -> str:
    return str(value) if isinstance(value, int) else repr(round(float(value), 10))


def with_params(code: str, values: dict[str, int | float]) -> str:
    """Kodun kopyası: verilen parametrelerin değerleri değişmiş, gerisi (yorumlar dahil) aynen."""
    nodes = _number_nodes(code)
    lines = re.split(r"(?<=\n)|(?<=\r)(?!\n)", code)  # ast gibi: sayfa sonu ve U+2028 satır bölmez (G-1405)
    starts = [0]
    for line in lines:
        starts.append(starts[-1] + len(line))
    edits = []
    for name, value in values.items():
        node = nodes[name]
        begin = starts[node.lineno - 1] + len(lines[node.lineno - 1].encode()[:node.col_offset].decode())
        end = starts[node.end_lineno - 1] + len(lines[node.end_lineno - 1].encode()[:node.end_col_offset].decode())
        edits.append((begin, end, _text(value)))
    for begin, end, text in sorted(edits, reverse=True):
        code = code[:begin] + text + code[end:]
    return code


def range_values(start: float, stop: float, step: float) -> list[int | float]:
    """Başlangıçtan bitişe (dahil) adım adım değerler; üçü de tam sayıysa tam sayı. Geçersizse ValueError."""
    if step <= 0:
        raise ValueError("Adım sıfırdan büyük olmalı.")
    if start > stop:
        raise ValueError("Başlangıç bitişten büyük olamaz.")
    count = int((stop - start) / step + 1e-9) + 1
    if count > MAX_VALUES:
        raise ValueError(f"Bir parametre en çok {MAX_VALUES} değer alabilir ({count} çıktı); adımı büyüt.")
    whole = all(float(x).is_integer() for x in (start, stop, step))
    values = [start + i * step for i in range(count)]
    # 10,5 adımıyla gelen 20,0 da 20 yazılır: gün sayısı tam sayı isteyen göstergede çalışsın (G-1405)
    return [int(round(v)) if whole or float(round(v, 10)).is_integer() else round(v, 10) for v in values]


def oner_adim(araliklar: dict[str, dict]) -> dict[str, int | float]:
    """G-904: sınırlara (`MAX_VALUES`, `MAX_COMBOS`) sığan en küçük adımlar: `{ad: adım}`; sığanın adımı değişmez.

    Yeni adım yazılan adımın tam katıdır (değerler yazılan ızgaranın üstünde kalır). Toplam aşılıyorsa her turda en çok
    değeri olan parametre bir basamak seyreltilir (denge); sonda gereksiz büyüyen adım geri küçültülür. Geçersiz aralık →
    ValueError.
    """
    spans, factor = {}, {}
    for name, spec in araliklar.items():
        start, stop, step = spec["start"], spec["stop"], spec["step"]
        if step <= 0:
            raise ValueError(f"{name}: Adım sıfırdan büyük olmalı.")
        if start > stop:
            raise ValueError(f"{name}: Başlangıç bitişten büyük olamaz.")
        spans[name] = int((stop - start) / step + 1e-9)  # yazılan adımla aralık sayısı
        factor[name] = spans[name] // MAX_VALUES + 1

    def total() -> int:
        return prod(spans[name] // factor[name] + 1 for name in spans)

    while total() > MAX_COMBOS:
        name = max(spans, key=lambda n: spans[n] // factor[n])
        factor[name] = spans[name] // (spans[name] // factor[name]) + 1  # değer sayısını düşüren ilk kat
    for name in spans:
        while factor[name] > spans[name] // MAX_VALUES + 1:
            factor[name] -= 1
            if total() > MAX_COMBOS:
                factor[name] += 1
                break
    steps = {name: factor[name] * araliklar[name]["step"] for name in spans}
    return {name: int(step) if float(step).is_integer() else round(step, 10) for name, step in steps.items()}


def grid_codes(code: str, ranges: dict[str, dict]) -> list[str]:
    """Her kombinasyonun kodu (parametreler verildiği sırayla, son parametre en hızlı değişir). Hata → ValueError."""
    if not ranges:
        raise ValueError("En az bir parametre için aralık ver.")
    known = code_params(code)
    unknown = [name for name in ranges if name not in known]
    if unknown:
        raise ValueError(f"Kodda bilinmeyen ya da sayı olmayan parametre: {', '.join(unknown)}")
    names = list(ranges)
    values = []
    for name in names:
        try:
            values.append(range_values(ranges[name]["start"], ranges[name]["stop"], ranges[name]["step"]))
        except ValueError as exc:
            raise ValueError(f"{name}: {exc}") from None
    total = 1
    for options in values:
        total *= len(options)
    if total > MAX_COMBOS:
        raise ValueError(f"En çok {MAX_COMBOS} kombinasyon denenir ({total} çıktı); aralığı daralt ya da adımı büyüt.")
    return [with_params(code, dict(zip(names, combo))) for combo in product(*values)]


def describe(ranges: dict[str, dict]) -> str:
    """Oturum adında görünen aralıklar: "n 10…30 (+10); m 1…3 (+1)" (dile bağlı kelime yok: çevrilmeden okunur)."""
    def short(value):
        return _text(int(value) if float(value).is_integer() else value)
    return "; ".join(f"{name} {short(r['start'])}…{short(r['stop'])} (+{short(r['step'])})" for name, r in ranges.items())


class ParamGridProposer(OwnCodeProposer):
    """Kombinasyon kodlarını sırayla öneren `Proposer` (dil modeli yok, maliyet 0)."""

    source = SOURCE
    model = "parametre arama"
    empty_message = "Bazı kombinasyonlar çalışmadı: hatalar aday satırlarında."
