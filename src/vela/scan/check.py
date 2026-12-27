"""Tarama formülünün denetimi (G-650; G-1781'den beri formülü kullanıcının bağladığı yapay zekâ yazar).

Formül `parse_formula` ile okunur, doğru/yanlış sonuç vermelidir ve yalnız fiyat göstergeleri varsa sahte bir fiyat tablosunda bir kez
hesaplanır. Hiçbir sembol taranmaz.
"""

from __future__ import annotations

import ast

import numpy as np
import pandas as pd

import vela.indicators.builtin  # noqa: F401  (göstergeler kayıt sistemine eklenir)
from vela.indicators import registry
from vela.indicators.companions import BREADTH_INDICATORS, INDEX_INDICATORS, MARKET_SERIES
from vela.indicators.formula import evaluate, parse_formula

MAX_FORMULA = 5000  # tarama kutusunun sınırı (G-600)

# Sahte tabloda hesaplanamayan göstergeler: dış seri (faiz, makro), finansal oran ya da endeks verisi ister.
DATA_MODULES = ("vela.indicators.external_series", "vela.indicators.fundamental_ratios")
INDEX_FUNCTIONS = {*INDEX_INDICATORS, *BREADTH_INDICATORS, *MARKET_SERIES}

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
    """Geçersiz tarama formülünde ValueError (mesajı yapay zekâ okuyup formülü düzeltir)."""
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
