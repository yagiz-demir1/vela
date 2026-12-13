"""Çok sembollü testlerin ortak adımları (G-713): listenin sembolleri (eski üyeler dahil) ve verinin okunması.

Toplu test (`batch_api`), strateji karması (`portfolio_api`) ve faktör testi (`factor_api`) aynı kuralı kullanır:
- Hayatta kalma yanılgısı (07.12): endeks listesinde eski üyeler de teste girer; herkes sadece üye olduğu günlerde
  pozisyon alır (`vela.data.membership`). Sembol kataloğunda olmayan eski üye test edilemez.
- Okunamayan ya da boş veri sembolü atlatır; neden cevapta listelenir.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

import pandas as pd
from fastapi import HTTPException

import vela.ui.watchlists as watchlists
from vela.data import membership
from vela.data.symbols import get_symbol


@dataclass
class Universe:
    symbols: list[str]  # bugünkü üyeler, sonra katalogda olan eski üyeler
    current: set[str]  # listenin bugünkü üyeleri
    index: str | None  # üyelik kuralı uygulanan endeks etiketi; değilse None
    events: pd.DataFrame | None  # üyelik değişiklikleri (endeksse)
    former: list[str] = field(default_factory=list)  # teste eklenen eski üyeler


def universe(name: str, lists: dict | None = None, events: pd.DataFrame | None = None) -> Universe:
    """Listenin test edilecek sembolleri. Liste yoksa ya da boşsa 400. `events` verilirse yeniden okunmaz."""
    symbols = (lists if lists is not None else watchlists.load_watchlists()).get(name)
    if not symbols:
        raise HTTPException(400, f"Bilinmeyen ya da boş liste: {name}")
    current = set(symbols)
    index = name if name in membership.INDEX_TAGS else None
    former: list[str] = []
    if index:
        events = membership.load_events() if events is None else events
        for symbol in membership.former_members(index, events=events):
            try:
                get_symbol(symbol)
            except KeyError:
                continue
            if symbol not in current:
                former.append(symbol)
    return Universe(list(symbols) + former, current, index, events if index else None, former)


def read_frame(read: Callable[[str], pd.DataFrame], symbol: str) -> tuple[pd.DataFrame | None, str | None]:
    """(veri, hata). Okunamazsa (None, neden); boş veride (boş tablo, "Veri yüklenemedi.")."""
    try:
        frame = read(symbol)
    except Exception as exc:  # indirilemeyen sembol atlanır; cevapta nedeniyle listelenir
        return None, f"Veri yüklenemedi: {getattr(exc, 'detail', None) or exc}"
    return frame, ("Veri yüklenemedi." if frame.empty else None)
