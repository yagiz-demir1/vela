"""Bir endeksin bütün üyelerinin kapanışları ve o günkü üyelik (G-1500): piyasa genişliği göstergelerinin verisi.

- Kapanışlar gece hazırlanan fiyat paketinden topluca okunur (`pack_sync.closes`, düzeltilmiş). Yüzlerce hisse tek tek
  indirilmez; paket yoksa genişlik hesaplanmaz. Paket en son dünkü kapanışı taşır: genişlik bir gün geriden gelir.
- Her gün o gün endekste olan şirketler sayılır (`membership`): sonradan endeksten çıkanlar da vardır. Üyelik geçmişi
  olmayan endekslerde (NASDAQ-100, FTSE 100, Nikkei 225) bugünkü üyeler kullanılır; sonuç geçmişte olduğundan iyidir.
- Fiyatı bulunmayan eski üyeler `total`'da sayılır, `closes`'ta yoktur.
"""

from __future__ import annotations

import threading
from collections import OrderedDict
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from vela.data import membership, pack_sync
from vela.data.loader import real_sessions
from vela.data.symbols import load_symbols

DAY_COVERAGE = 0.7  # son 20 günde görülen üye sayısının bu payından azı işlem gördüyse gün sayılmaz (yarım gün, başka tatil)
MEMO_SIZE = 6

_MEMO: OrderedDict[tuple, "Members"] = OrderedDict()
_LOCK = threading.Lock()


@dataclass(eq=False)
class Members:
    """Üye olmuş hisselerin kapanışları (gün × sembol), aynı biçimde o günkü üyelik ve günlük toplam üye sayısı."""

    index: str
    closes: pd.DataFrame
    member: np.ndarray
    total: np.ndarray
    measured: dict = field(default_factory=dict, repr=False)  # hesaplanmış ölçüler (`indicators.genislik`)
    later: bool = False  # `until` ile kesilen günler var (G-1773)

    def until(self, end: pd.Timestamp) -> "Members":
        """`end` gününden sonrası olmadan."""
        count = int(self.closes.index.searchsorted(pd.Timestamp(end), side="right"))
        return Members(self.index, self.closes.iloc[:count].copy(), self.member[:count].copy(), self.total[:count].copy(),
                       later=count < len(self.closes))


def has_history(index: str) -> bool:
    """Endeksin geçmiş üyeleri biliniyor mu?"""
    return index in membership.HISTORY_START


def build(index: str, closes: pd.DataFrame, current: set[str], events: pd.DataFrame) -> Members:
    """`closes`: gün × sembol (işlem yoksa boş). `current`: bugünkü üyeler."""
    everyone = sorted(current | set(events.loc[events["index"] == index, "symbol"]))
    records = membership.records_of(events, index)
    masks = {s: membership.member_mask(index, s, closes.index, s in current, records=records).to_numpy() for s in everyone}
    total = np.sum(list(masks.values()), axis=0) if masks else np.zeros(len(closes), dtype=int)
    closes = closes[[s for s in everyone if s in closes.columns]]
    member = np.column_stack([masks[s] for s in closes.columns]) if len(closes.columns) else np.zeros((len(closes), 0), bool)
    traded = pd.Series((closes.notna().to_numpy() & member).sum(axis=1))
    usual = traded.rolling(20, min_periods=1).max()
    keep = ((traded > 0) & (traded >= DAY_COVERAGE * usual)).to_numpy()
    return Members(index, closes[keep].astype("float32"), member[keep], total[keep])


def members(index: str, pack_dir: str | Path | None = None) -> Members | None:
    """Endeksin üyeleri; fiyat paketi yoksa None. Aynı paketle ikinci kez okunmaz."""
    if index not in membership.INDEX_TAGS:
        raise ValueError(f"Bilinmeyen endeks: {index}")
    with _LOCK:
        stamp = pack_sync.version(pack_dir)
        if stamp is None:
            return None
        key = (*stamp, index)
        if key in _MEMO:
            _MEMO.move_to_end(key)
            return _MEMO[key]
        table, events = load_symbols(), membership.load_events()
        current = set(table.loc[table["indices"].map(lambda tags: index in tags), "symbol"])
        closes = pack_sync.closes(current | set(events.loc[events["index"] == index, "symbol"]), pack_dir)
        if closes is None or closes.empty:
            return None
        closes = real_sessions(closes.columns[0], closes)  # endeksin üyeleri tek borsadadır (G-2120)
        found = build(index, closes, current, events)
        _MEMO[key] = found
        while len(_MEMO) > MEMO_SIZE:
            _MEMO.popitem(last=False)
        return found
