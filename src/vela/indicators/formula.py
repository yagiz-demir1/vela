"""Formül dili ve dinamik gösterge hesaplama modülü (G-065).

Kullanıcıların Python ast kullanarak güvenli formüllerle yeni göstergeler ve koşullar
tanımlamasını sağlar. Formüller geleceğe bakamaz ve sadece izinli işlemlere izin verilir.
"""

import ast
from typing import Any

import numpy as np
import pandas as pd

from vela.indicators import registry
from vela.indicators.moving_averages import ema as ema_fn, sma as sma_fn
from vela.indicators.rsi import rsi as rsi_fn


PRICE_COLUMNS = {"open", "high", "low", "close", "volume"}
# Seri fonksiyonu → (en az, en çok) argüman sayısı ve sayı sabiti olması gereken argümanların sırası.
SERIES_FUNCTIONS = {
    "sma": (2, 2, (1,)),
    "ema": (2, 2, (1,)),
    "rsi": (2, 2, (1,)),
    "stdev": (2, 2, (1,)),
    "highest": (2, 2, (1,)),
    "lowest": (2, 2, (1,)),
    "shift": (2, 2, (1,)),
    "change": (1, 2, (1,)),
    "abs": (1, 1, ()),
    "log": (1, 1, ()),
    "crosses_above": (2, 2, ()),
    "crosses_below": (2, 2, ()),
    # G-600 (12.12): Matriks/MetaStock taramalarındaki SUM, BARSSINCE, VALUEWHEN, IF, MAX, MIN karşılıkları
    "sum": (2, 2, (1,)),
    "bars_since": (1, 1, ()),
    "value_when": (2, 2, ()),
    "iff": (3, 3, ()),
    "max": (2, 2, ()),
    "min": (2, 2, ()),
}


def _number(node: ast.AST) -> float | None:
    """Sayı sabiti (−5 gibi tekli eksi dahil) ise değeri, değilse None."""
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        inner = _number(node.operand)
        return None if inner is None else -inner
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        return node.value
    return None


class Formula:
    """Ayrıştırılmış ve doğrulanmış formül nesnesi."""

    def __init__(self, text: str, tree: ast.AST):
        self.text = text
        self.tree = tree

    def __repr__(self) -> str:
        return f"Formula({self.text!r})"


def _validate_node(node: ast.AST, is_column_kw: bool = False) -> None:
    """AST düğümünün izinli parçalardan oluştuğunu doğrular."""
    if isinstance(node, ast.Expression):
        _validate_node(node.body)
    elif isinstance(node, ast.Constant):
        if isinstance(node.value, str):
            if not is_column_kw:
                raise ValueError(f"Metin sabiti izin verilmiyor: {node.value!r}")
        elif isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            pass
        else:
            raise ValueError(f"Sabit değer izin verilmiyor: {node.value!r}")
    elif isinstance(node, ast.Name):
        if node.id.startswith("__") or "__" in node.id:
            raise ValueError(f"Geçersiz ad: {node.id}")
        if node.id not in PRICE_COLUMNS:  # fonksiyon adları sadece çağrı olarak geçebilir
            raise ValueError(f"Bilinmeyen ad: {node.id}")
    elif isinstance(node, ast.UnaryOp):
        if not isinstance(node.op, (ast.USub, ast.Not)):
            raise ValueError(f"İzin verilmeyen tekli işlem: {type(node.op).__name__}")
        _validate_node(node.operand)
    elif isinstance(node, ast.BinOp):
        if not isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow)):
            raise ValueError(f"İzin verilmeyen ikili işlem: {type(node.op).__name__}")
        _validate_node(node.left)
        _validate_node(node.right)
    elif isinstance(node, ast.BoolOp):
        if not isinstance(node.op, (ast.And, ast.Or)):
            raise ValueError(f"İzin verilmeyen mantıksal işlem: {type(node.op).__name__}")
        for value in node.values:
            _validate_node(value)
    elif isinstance(node, ast.Compare):
        for op in node.ops:
            if not isinstance(op, (ast.Lt, ast.LtE, ast.Gt, ast.GtE)):
                raise ValueError(f"İzin verilmeyen karşılaştırma işlemi: {type(op).__name__}")
        _validate_node(node.left)
        for comp in node.comparators:
            _validate_node(comp)
    elif isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name):
            func_str = ast.unparse(node.func) if hasattr(ast, "unparse") else str(node.func)
            raise ValueError(f"Fonksiyon çağrısı bir ad olmalıdır (öznitelik veya lambda izin verilmez): {func_str}")
        func_name = node.func.id
        if func_name in PRICE_COLUMNS:
            raise ValueError(f"Fiyat adı fonksiyon olarak çağrılamaz: {func_name}")
        if func_name not in SERIES_FUNCTIONS and func_name not in registry.names():
            raise ValueError(f"Bilinmeyen fonksiyon: {func_name}")

        if func_name in SERIES_FUNCTIONS:
            low, high, numeric = SERIES_FUNCTIONS[func_name]
            if node.keywords or not low <= len(node.args) <= high:
                count = low if low == high else f"{low}–{high}"
                raise ValueError(f"{func_name} {count} argüman alır, anahtar kelime almaz: {ast.unparse(node)}")
            for idx, arg in enumerate(node.args):
                if idx in numeric:
                    value = _number(arg)
                    if value is None:
                        raise ValueError(f"{func_name}: periyot bir sayı olmalı: {ast.unparse(node)}")
                    if value < 0 or (func_name != "shift" and value < 1):
                        raise ValueError(f"{func_name}: periyot negatif olamaz (geleceğe bakma): {ast.unparse(node)}")
                else:
                    _validate_node(arg)
        else:
            # Kayıttaki gösterge: sayılar param_specs sırasıyla; anahtar kelimeler sayı, column metin.
            n_params = len(registry.get(func_name).param_specs)
            if len(node.args) > n_params:
                raise ValueError(f"{func_name} en fazla {n_params} sayı alır: {ast.unparse(node)}")
            for arg in node.args:
                if _number(arg) is None:
                    raise ValueError(f"{func_name}: argümanlar sayı olmalı: {ast.unparse(node)}")
            for kw in node.keywords:
                if kw.arg == "column":
                    if not (isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str)):
                        raise ValueError(f"{func_name}: column metin olmalı: {ast.unparse(node)}")
                elif kw.arg is None or _number(kw.value) is None:
                    raise ValueError(f"{func_name}: parametreler sayı olmalı: {ast.unparse(node)}")
    else:
        node_str = ast.unparse(node) if hasattr(ast, "unparse") else type(node).__name__
        raise ValueError(f"İzin verilmeyen yapı: {node_str}")


def parse_formula(text: str | Formula) -> Formula:
    """Formül metnini AST ile ayrıştırır ve sadece izinli parçaları kabul eder.

    Başka her şey ValueError verir; mesajda ilgili kısım yer alır.
    """
    if isinstance(text, Formula):
        return text
    if not isinstance(text, str):
        raise ValueError("Formül metin olmalıdır.")

    try:
        tree = ast.parse(text, mode="eval")
    except SyntaxError as err:
        raise ValueError(f"Sözdizimi hatası: {text}") from err

    _validate_node(tree)
    return Formula(text, tree)


def _eval_node(node: ast.AST, prices: pd.DataFrame) -> Any:
    """AST düğümünü verilen fiyat verisine göre hesaplar."""
    if isinstance(node, ast.Expression):
        return _eval_node(node.body, prices)
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Name):
        if node.id in prices.columns:
            return prices[node.id]
        raise ValueError(f"Bilinmeyen ad: {node.id}")
    if isinstance(node, ast.UnaryOp):
        val = _eval_node(node.operand, prices)
        if isinstance(node.op, ast.USub):
            return -_numeric(val)
        if isinstance(node.op, ast.UAdd):
            return +val
        if isinstance(node.op, ast.Not):
            if isinstance(val, pd.Series):
                return (~val.astype(bool)).fillna(False).astype(bool)
            return not bool(val)
    if isinstance(node, ast.BinOp):
        left = _eval_node(node.left, prices)
        right = _eval_node(node.right, prices)
        # İki mantıksal değerin * ve + işlemi eskisi gibi "ve" / "veya" kalır (kayıtlı formüller bozulmasın).
        if _is_bool(left) and _is_bool(right) and isinstance(node.op, (ast.Mult, ast.Add)):
            res = (left & right) if isinstance(node.op, ast.Mult) else (left | right)
            return res.fillna(False).astype(bool) if isinstance(res, pd.Series) else bool(res)
        # G-600: diğer hesaplarda doğru = 1, yanlış = 0 (Matriks gibi "kesişim sayısı > 2" yazılabilsin)
        left, right = _numeric(left), _numeric(right)
        if isinstance(node.op, ast.Add):
            return left + right
        if isinstance(node.op, ast.Sub):
            return left - right
        if isinstance(node.op, ast.Mult):
            return left * right
        if isinstance(node.op, ast.Div):
            return left / right
        if isinstance(node.op, ast.Pow):
            # tam sayılarla 9**9**9 dakikalarca hesaplanır ve programı dondurur; ondalık sayı hemen taşma hatası verir
            return (float(left) if isinstance(left, int) else left) ** right
    if isinstance(node, ast.BoolOp):
        vals = [_eval_node(v, prices) for v in node.values]
        if isinstance(node.op, ast.And):
            res = vals[0]
            for v in vals[1:]:
                res = res & v
            if isinstance(res, pd.Series):
                return res.fillna(False).astype(bool)
            return bool(res)
        if isinstance(node.op, ast.Or):
            res = vals[0]
            for v in vals[1:]:
                res = res | v
            if isinstance(res, pd.Series):
                return res.fillna(False).astype(bool)
            return bool(res)
    if isinstance(node, ast.Compare):
        left = _eval_node(node.left, prices)
        res = None
        for op, comp in zip(node.ops, node.comparators):
            right = _eval_node(comp, prices)
            if isinstance(op, ast.Lt):
                cur = left < right
            elif isinstance(op, ast.LtE):
                cur = left <= right
            elif isinstance(op, ast.Gt):
                cur = left > right
            elif isinstance(op, ast.GtE):
                cur = left >= right
            elif isinstance(op, ast.Eq):
                cur = left == right
            elif isinstance(op, ast.NotEq):
                cur = left != right
            left = right
            res = cur if res is None else res & cur
        if isinstance(res, pd.Series):
            return res.fillna(False).astype(bool)
        return bool(res)
    if isinstance(node, ast.Call):
        func_name = node.func.id
        args = [_eval_node(a, prices) for a in node.args]
        kwargs = {kw.arg: _eval_node(kw.value, prices) for kw in node.keywords}

        if func_name == "sma":
            return sma_fn(args[0], int(args[1]))
        if func_name == "ema":
            return ema_fn(args[0], int(args[1]))
        if func_name == "rsi":
            return rsi_fn(args[0], int(args[1]))
        if func_name == "stdev":
            return args[0].rolling(int(args[1])).std()
        if func_name == "highest":
            return args[0].rolling(int(args[1])).max()
        if func_name == "lowest":
            return args[0].rolling(int(args[1])).min()
        if func_name == "shift":
            n = int(args[1])
            if n < 0:
                raise ValueError("shift için negatif periyot izin verilmiyor (geleceğe bakma).")
            return args[0].shift(n)
        if func_name == "change":
            n = int(args[1]) if len(args) > 1 else 1
            return args[0] - args[0].shift(n)
        if func_name == "abs":
            return args[0].abs() if isinstance(args[0], pd.Series) else abs(args[0])
        if func_name == "log":
            return np.log(args[0])
        if func_name == "crosses_above":
            a, b = args[0], args[1]
            return (a.shift(1) <= b.shift(1)) & (a > b)
        if func_name == "crosses_below":
            a, b = args[0], args[1]
            return (a.shift(1) >= b.shift(1)) & (a < b)

        if func_name == "sum":
            return _as_series(args[0], prices).astype(float).rolling(int(args[1])).sum()
        if func_name == "bars_since":
            return _bars_since(_as_series(args[0], prices))
        if func_name == "value_when":
            cond = _as_series(args[0], prices).fillna(False).astype(bool)
            return _as_series(args[1], prices).astype(float).where(cond).ffill()
        if func_name == "iff":
            cond = _as_series(args[0], prices).fillna(False).astype(bool)
            return pd.Series(np.where(cond, _as_series(args[1], prices).astype(float),
                                      _as_series(args[2], prices).astype(float)), index=prices.index)
        if func_name in ("max", "min"):
            pick = np.maximum if func_name == "max" else np.minimum  # boş (NaN) değer boş kalır
            return pd.Series(pick(_as_series(args[0], prices).astype(float), _as_series(args[1], prices).astype(float)),
                             index=prices.index)

        if func_name in registry.names():
            defn = registry.get(func_name)
            column = kwargs.pop("column", None)
            param_keys = list(defn.param_specs.keys())
            for idx, val in enumerate(args):
                if idx < len(param_keys):
                    kwargs[param_keys[idx]] = val
            res_df = registry.compute(func_name, prices, **kwargs)
            if column is not None:
                if column not in res_df.columns:
                    raise ValueError(f"{func_name} için bilinmeyen sütun: {column}. Sütunlar: {', '.join(res_df.columns)}")
                return res_df[column]
            if isinstance(res_df, pd.DataFrame):
                return res_df[defn.outputs[0]]
            return res_df

    raise ValueError("Formül hesaplanamadı.")


def _is_bool(value: Any) -> bool:
    return (isinstance(value, pd.Series) and value.dtype == bool) or isinstance(value, (bool, np.bool_))


def _numeric(value: Any) -> Any:
    """Mantıksal seriyi/değeri sayıya çevirir (doğru 1, yanlış 0); diğerlerini olduğu gibi bırakır."""
    if isinstance(value, pd.Series) and value.dtype == bool:
        return value.astype(float)
    if isinstance(value, (bool, np.bool_)):
        return float(value)
    return value


def _as_series(value: Any, prices: pd.DataFrame) -> pd.Series:
    """Sabit sayıyı ya da mantıksal değeri fiyat tablosunun uzunluğunda seriye çevirir."""
    if isinstance(value, pd.Series):
        return value
    return pd.Series(value, index=prices.index)


def _bars_since(cond: pd.Series) -> pd.Series:
    """Koşulun en son doğru olduğu mumdan bu yana geçen mum sayısı (o mumda 0); hiç olmadıysa boş (NaN)."""
    flags = cond.fillna(False).astype(bool).to_numpy()
    positions = np.arange(len(flags), dtype=float)
    last = pd.Series(np.where(flags, positions, np.nan)).ffill().to_numpy()
    return pd.Series(positions - last, index=cond.index)


def evaluate(formula_or_text: str | Formula, prices: pd.DataFrame) -> pd.Series:
    """Formülü verilen fiyat verisi üzerinde hesaplar ve pandas.Series döndürür."""
    parsed = parse_formula(formula_or_text)
    res = _eval_node(parsed.tree, prices)
    if not isinstance(res, pd.Series):
        if isinstance(res, (bool, np.bool_)):
            res = pd.Series(bool(res), index=prices.index)
        else:
            res = pd.Series(res, index=prices.index)
    if res.dtype == bool:
        res = res.fillna(False).astype(bool)
    return res


