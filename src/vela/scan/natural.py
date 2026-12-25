"""Yazıyla tarif edilen taramayı formüle çevirme (G-650, Yağız 12.12).

Kullanıcı Tarayıcı'da "hacmi artan, RSI 30 altı bankalar" gibi bir istek yazar; Gemini (Strateji fikirleriyle aynı
anahtar, `research.keys.load_keys`) bunu tarama formülüne (G-065 dili), isteğe bağlı bir evrene ve sektöre çevirir.
Model sadece **önerir**: formül `parse_formula` ile denetlenir, mantıksal (doğru/yanlış) olmalıdır ve fiyat
göstergeleriyle kurulmuşsa sahte bir fiyat tablosunda bir kez hesaplanır. Geçersizse hata modele bir kez gösterilip
düzeltmesi istenir; yine geçersizse reddedilir. Kullanıcı formülü görür, değiştirebilir, sonra kendisi "Tara"ya basar.
"""

from __future__ import annotations

import ast
import json
import re
from typing import Callable

import numpy as np
import pandas as pd

import vela.indicators.builtin  # noqa: F401  (göstergeler kayıt sistemine eklenir)
from vela.indicators import registry
from vela.indicators.companions import BREADTH_INDICATORS, INDEX_INDICATORS, MARKET_SERIES
from vela.indicators.formula import SERIES_FUNCTIONS, evaluate, parse_formula
from vela.scan import presets

MAX_TEXT = 1000
MAX_FORMULA = 5000  # tarama kutusunun sınırı (G-600)
ATTEMPTS = 2  # ilk cevap + bir düzeltme isteği (her deneme bir model çağrısı)

# Sahte tabloda hesaplanamayan göstergeler: dış seri (faiz, makro), finansal oran ya da endeks verisi ister.
DATA_MODULES = ("vela.indicators.external_series", "vela.indicators.fundamental_ratios")
INDEX_FUNCTIONS = {*INDEX_INDICATORS, *BREADTH_INDICATORS, *MARKET_SERIES}

SERIES_HELP = {
    "sma": "sma(x, n): basit ortalama", "ema": "ema(x, n): üssel ortalama", "rsi": "rsi(x, n): RSI",
    "stdev": "stdev(x, n): standart sapma", "highest": "highest(x, n): son n mumun en yükseği",
    "lowest": "lowest(x, n): son n mumun en düşüğü",
    "shift": "shift(x, n): n mum önceki değer (n ≥ 0)", "change": "change(x) ya da change(x, n): n mumluk fark",
    "abs": "abs(x)", "log": "log(x)", "crosses_above": "crosses_above(a, b): a, b'yi bu mumda yukarı kesti",
    "crosses_below": "crosses_below(a, b): a, b'yi bu mumda aşağı kesti", "sum": "sum(x, n): son n mumun toplamı",
    "bars_since": "bars_since(koşul): koşul en son kaç mum önce doğruydu",
    "value_when": "value_when(koşul, x): koşulun en son doğru olduğu mumdaki x",
    "iff": "iff(koşul, a, b): koşul doğruysa a, değilse b", "max": "max(a, b)", "min": "min(a, b)",
}

SCHEMA = {
    "type": "object",
    "properties": {
        "formula": {"type": "string"},
        "universe": {"type": "string"},
        "sector": {"type": "string"},
        "explanation": {"type": "string"},
        "unsupported": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["formula", "universe", "sector", "explanation", "unsupported"],
}


def _indicator_lines() -> str:
    lines = []
    for name in registry.names():
        definition = registry.get(name)
        params = ", ".join(f"{key}={spec.get('default')}" for key, spec in definition.param_specs.items())
        outputs = definition.outputs
        extra = "" if len(outputs) == 1 else f'; sütunlar: {", ".join(outputs)} (ilki varsayılan, öteki column="…")'
        lines.append(f"- {name}({params}){extra}" + (f"  [{definition.title}]" if definition.title else ""))
    return "\n".join(lines)


def _preset_lines() -> str:
    lines = []
    for group in presets.catalog():
        for item in group["items"]:
            formula = item["formula"].format(*(_number(p["default"]) for p in item["params"]))
            lines.append(f"- {item['label']} → {formula}")
    return "\n".join(lines)


def _number(value: float) -> str:
    return str(int(value)) if float(value).is_integer() else f"{value:g}"


def build_prompt(text: str, *, sectors: list[str], universes: list[str]) -> str:
    """Modelin göreceği istem (Türkçe; arayüz dili başka ise `GeminiProposer` cevap dilini değiştirir)."""
    series = "\n".join(f"- {SERIES_HELP[name]}" for name in SERIES_FUNCTIONS)
    return f"""Görevin: kullanıcının yazıyla tarif ettiği hisse taramasını Vela tarayıcısının formül diline çevirmek.

Kullanıcının isteği: {text}

Formül dili (Python ifadesi gibi, başka hiçbir şey kabul edilmez):
- Fiyat adları: open, high, low, close, volume (günlük mumlar).
- İşlemler: + - * / **, karşılaştırma < <= > >= (== ve != YOK), and, or, not, parantez, sayılar.
- Metin sabiti sadece göstergelerin column="…" seçiminde kullanılır.
- Koşul her hissenin SON günlük mumunda denenir ve doğru/yanlış (mantıksal) sonuç vermelidir.
- Geleceğe bakma yok: shift'te n ≥ 0; periyotlar pozitif sayı sabiti.

Seri fonksiyonları (ilk argüman seri ya da ifade):
{series}

Göstergeler (fiyat tablosundan hesaplanır; argümanlar sadece sayı, sırayla ya da adıyla; fiyat argümanı ALMAZ, ör.
macd(12, 26, 9, column="signal"), bollinger(20, 2, column="lower"), fk() < 10):
{_indicator_lines()}

Hazır koşul örnekleri (etiket → formül):
{_preset_lines()}

Evrenler (taranacak liste): {", ".join(universes) or "yok"}
Sektörler (sadece bu adlardan biri yazılabilir): {", ".join(sectors) or "yok"}

Kurallar:
1. "formula": isteğin fiyat, gösterge ve finansal oran kısmı. Belirsiz ifadeleri makul ve yaygın bir eşikle çevir
   (ör. "hacmi artan" → volume > 1.5 * sma(volume, 20); "aşırı satılmış" → rsi(close, 14) < 30) ve seçtiğin eşiği
   açıklamada söyle.
2. "sector": istek bir sektörü kastediyorsa (ör. "bankalar") yukarıdaki listeden tam adını yaz; yoksa boş metin.
   Sektörü formüle yazma (formülde sektör fonksiyonu yok).
3. "universe": istek bir piyasayı ya da endeksi kastediyorsa (ör. "BIST 100'de") listeden tam adını yaz; yoksa boş.
4. "unsupported": formül diliyle ifade edilemeyen istek parçaları (ör. haber, yabancı payı, takas); yoksa boş liste.
   Bu parçalar için formül uydurma.
5. "explanation": formülün ne aradığını Türkçe, 1–3 kısa cümleyle anlat.
Cevabı sadece şu JSON nesnesi olarak ver: {{"formula": "...", "universe": "...", "sector": "...",
"explanation": "...", "unsupported": ["..."]}}
"""


def _repair_prompt(prompt: str, formula: str, error: str) -> str:
    return (f"{prompt}\nÖnceki cevabındaki formül geçersizdi.\nFormül: {formula}\nHata: {error}\n"
            "Hatayı düzelterek aynı JSON biçiminde yeniden cevap ver.\n")


def _parse_answer(text: str) -> dict:
    """Model cevabından JSON nesnesi (kod bloğu içinde ya da düz)."""
    text = (text or "").strip()
    block = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if block:
        text = block.group(1).strip()
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        raise ValueError("Model cevabı JSON değil.")
    try:
        data = json.loads(text[start:end + 1])
    except json.JSONDecodeError:
        raise ValueError("Model cevabı JSON değil.") from None
    if not isinstance(data, dict):
        raise ValueError("Model cevabı JSON değil.")
    return data


BOOLEAN_CALLS = {"crosses_above", "crosses_below"}


def _is_boolean(node: ast.AST) -> bool:
    """İfadenin kökü doğru/yanlış verir mi (karşılaştırma, and/or/not, kesişim)."""
    if isinstance(node, ast.Expression):
        return _is_boolean(node.body)
    if isinstance(node, ast.Compare):
        return True
    if isinstance(node, ast.BoolOp):
        return all(_is_boolean(value) for value in node.values)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
        return _is_boolean(node.operand)
    return isinstance(node, ast.Call) and getattr(node.func, "id", None) in BOOLEAN_CALLS


def _needs_data(tree: ast.AST) -> bool:
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            name = node.func.id
            if name in INDEX_FUNCTIONS:
                return True
            if name in registry.names() and getattr(registry.get(name).func, "__module__", "") in DATA_MODULES:
                return True
    return False


def _sample_prices(bars: int = 600) -> pd.DataFrame:
    rng = np.random.default_rng(650)
    close = 100 * np.exp(np.cumsum(rng.normal(0, 0.015, bars)))
    index = pd.bdate_range(end="2026-12-11", periods=bars, name="date")
    high = close * (1 + rng.uniform(0, 0.02, bars))
    low = close * (1 - rng.uniform(0, 0.02, bars))
    return pd.DataFrame({"open": np.r_[close[0], close[:-1]], "high": high, "low": low, "close": close,
                         "volume": rng.uniform(1e5, 1e6, bars)}, index=index)


def check_formula(formula: str) -> None:
    """Geçersiz tarama formülünde ValueError (mesaj kullanıcıya ve düzeltme için modele gösterilir)."""
    if not formula:
        raise ValueError("Formül boş.")
    if len(formula) > MAX_FORMULA:
        raise ValueError(f"Formül {MAX_FORMULA} karakterden uzun.")
    parsed = parse_formula(formula)
    if not _is_boolean(parsed.tree):
        raise ValueError(f"Koşul mantıksal (doğru/yanlış) olmalı: {formula}")
    if _needs_data(parsed.tree):  # dış seri, finansal oran ya da endeks: hesap taramada yapılır
        return
    try:
        result = evaluate(parsed, _sample_prices())
    except Exception as error:  # noqa: BLE001 - göstergenin her türlü hatası formül hatasıdır
        raise ValueError(f"Formül hesaplanamadı: {error}") from None
    if getattr(result, "dtype", None) != bool:
        raise ValueError(f"Koşul mantıksal (doğru/yanlış) olmalı: {formula}")


def _clean(data: dict, sectors: list[str], universes: list[str]) -> dict:
    formula = str(data.get("formula") or "").strip()
    sector = str(data.get("sector") or "").strip()
    universe = str(data.get("universe") or "").strip()
    unsupported = [str(item).strip() for item in (data.get("unsupported") or []) if str(item).strip()]
    by_lower = {name.casefold(): name for name in sectors}
    if sector and sector.casefold() not in by_lower:
        unsupported.append(f"Sektör: {sector}")  # listede olmayan sektör süzgece konmaz
        sector = ""
    return {"formula": formula, "sector": by_lower.get(sector.casefold(), ""),
            "universe": universe if universe in universes else "",
            "explanation": str(data.get("explanation") or "").strip(), "unsupported": unsupported}


def translate(text: str, ask: Callable[..., str], *, sectors: list[str], universes: list[str]) -> dict:
    """Yazıyı formüle çevirir. Döner: {"formula", "universe", "sector", "explanation", "unsupported", "attempts"}.

    `ask(istem, schema)`: model çağrısı (`GeminiProposer.ask`). Formül iki denemede de geçersizse ValueError."""
    text = (text or "").strip()
    if not text:
        raise ValueError("Önce taramayı yazıyla tarif et.")
    if len(text) > MAX_TEXT:
        raise ValueError(f"Tarif {MAX_TEXT} karakterden uzun.")
    prompt = build_prompt(text, sectors=sectors, universes=universes)
    current, error, formula = prompt, "", ""
    for attempt in range(1, ATTEMPTS + 1):
        try:
            answer = _clean(_parse_answer(ask(current, SCHEMA)), sectors, universes)
            formula = answer["formula"]
            check_formula(formula)
        except ValueError as problem:
            error = str(problem)
            current = _repair_prompt(prompt, formula, error)
            continue
        return {**answer, "attempts": attempt}
    shown = f" Son önerilen formül: {formula}" if formula else ""
    raise ValueError(f"Yapay zeka geçerli bir formül üretemedi ({error}).{shown}")
