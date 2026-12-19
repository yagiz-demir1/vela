"""Parametre arama (G-829, Yağız 19.12 "kurduğumuz stratejinin değerlerini istediğimiz aralıklarla değiştirerek ideal
sayıları bulalım"): yapay zekâsız aday kaynağı.

Kodun `@strateji(..., parametreler={...})` sözlüğündeki sayı değerleri kullanıcının verdiği başlangıç:bitiş:adım
aralıklarıyla değiştirilir; her kombinasyon ayrı bir aday koddur (değer koda yazılır, yorumlar ve geri kalan kod
aynen kalır). Adaylar araştırma oturumunda Gemini ve şablon adaylarıyla aynı ölçülür (`vela.research.session`):
sadece geliştirme dönemi, her kombinasyon bir deneme (kaynak "parametre"), deflated Sharpe bütün denemelerle.

- Kombinasyon sınırı `MAX_COMBOS` (grafik altındaki Tarama ile aynı: 200). Çok kombinasyon şans düzeltmesini
  sertleştirir: en iyi kombinasyonun "iyi" görünmesi şans olabilir; final ve çapraz test bu yüzden ayrı.
- Bitiş dahildir; adıma tam bölünmüyorsa bitişi geçmeyen son değer alınır.
"""

import ast
from itertools import product

from vela.research.own_code import OwnCodeProposer
from vela.ui.saved_strategies import decorator_calls

SOURCE = "parametre"
MAX_COMBOS = 200
MAX_VALUES = 50  # bir parametrenin en çok değeri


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


def code_params(code: str) -> dict[str, int | float]:
    """Koddaki sayı parametreleri ve varsayılan değerleri (metin parametreleri atlanır). Sözlük yoksa boş."""
    return {name: _number(node) for name, node in _number_nodes(code).items()}


def _text(value: int | float) -> str:
    return str(value) if isinstance(value, int) else repr(round(float(value), 10))


def with_params(code: str, values: dict[str, int | float]) -> str:
    """Kodun kopyası: verilen parametrelerin değerleri değişmiş, gerisi (yorumlar dahil) aynen."""
    nodes = _number_nodes(code)
    lines = code.splitlines(keepends=True)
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
    return [int(round(v)) for v in values] if whole else [round(v, 10) for v in values]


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
    model = "parametre arama (yapay zekâsız)"
    empty_message = "Bazı kombinasyonlar çalışmadı: hatalar aday satırlarında."
