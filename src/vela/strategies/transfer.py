"""Strateji alt sürecinden ana sürece sonuç aktarımı (G-1310).

Alt süreçte yabancı kod çalışmış olabilir; ana süreç oradan gelen nesneleri kurmaz. Alt süreç diziyi (tür, bayt) olarak
gönderir, ana süreç yalnız Python'un temel türlerini (sayı, metin, bayt, liste, demet, sözlük) kabul eder ve seriyi
kendi elindeki fiyat tarihleriyle yeniden kurar.
"""

import io
import pickle
from dataclasses import fields

import numpy as np
import pandas as pd

from vela.engine.layers import Leg

UNEXPECTED = "Alt süreçten beklenmeyen veri geldi."
_NUMERIC_KINDS = "biuf"


class _PlainUnpickler(pickle.Unpickler):
    def find_class(self, module, name):
        raise ValueError(UNEXPECTED)


def receive(conn) -> dict:
    """Bağlantıdaki mesaj; temel türlerin dışında bir şey taşıyorsa ValueError. Bağlantı kapandıysa EOFError."""
    data = conn.recv_bytes()
    try:
        message = _PlainUnpickler(io.BytesIO(data)).load()
    except Exception:
        raise ValueError(UNEXPECTED) from None
    if not isinstance(message, dict):
        raise ValueError(UNEXPECTED)
    return message


def plain(value):
    """Parametre değeri: numpy sayısı Python sayısına çevrilir, liste ve demet kopyalanır."""
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, (list, tuple)):
        return type(value)(map(plain, value))
    return value


def pack_series(series: pd.Series) -> tuple:
    values = series.to_numpy()
    return values.dtype.str, values.tobytes()


def unpack_series(packed, index: pd.Index, name: str | None = None) -> pd.Series:
    try:
        kind, data = packed
        dtype = np.dtype(str(kind))
        if dtype.kind not in _NUMERIC_KINDS:
            raise ValueError
        values = np.frombuffer(data, dtype=dtype).copy()  # kopya: frombuffer salt okunur dizi verir
        return pd.Series(values, index=index, name=name)
    except (TypeError, ValueError):
        raise ValueError(UNEXPECTED) from None


def pack_legs(legs: list[Leg] | None) -> list[dict] | None:
    if legs is None:
        return None
    return [{item.name: pack_series(value) if isinstance(value, pd.Series) else plain(value)
             for item in fields(Leg) for value in [getattr(leg, item.name)]} for leg in legs]


def unpack_legs(packed: list[dict] | None, index: pd.Index) -> list[Leg] | None:
    if packed is None:
        return None
    return [Leg(**{name: unpack_series(value, index) if isinstance(value, tuple) else value for name, value in leg.items()})
            for leg in packed]


def pack_frame(frame: pd.DataFrame) -> dict:
    return {str(name): pack_series(frame[name]) for name in frame.columns}


def unpack_frame(packed: dict, index: pd.Index) -> pd.DataFrame:
    return pd.DataFrame({name: unpack_series(values, index) for name, values in packed.items()}, index=index)


def pack_days(days: list, index: pd.Index) -> list[int]:
    """Günler fiyat tablosundaki sıralarıyla."""
    return np.flatnonzero(index.isin(days)).tolist()


def unpack_days(packed: list[int], index: pd.Index) -> list[pd.Timestamp]:
    return list(index[np.asarray(packed, dtype=int)].unique())
