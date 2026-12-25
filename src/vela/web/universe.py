"""Çok sembollü testlerin ortak adımları (G-713, G-716): listenin sembolleri (eski üyeler dahil), verinin okunması
ve geliştirme dönemine kırpılması, hayatta kalma notu.

Toplu test (`batch_api`), strateji karması (`portfolio_api`) ve faktör testi (`factor_api`) aynı kuralı kullanır:
- Hayatta kalma yanılgısı (07.12): endeks listesinde eski üyeler de teste girer; herkes sadece üye olduğu günlerde
  pozisyon alır (`vela.data.membership`). Sembol kataloğunda olmayan eski üye test edilemez.
- Okunamayan ya da boş veri sembolü atlatır; neden cevapta listelenir.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from functools import cached_property
from typing import Callable

import pandas as pd
from fastapi import HTTPException

import vela.ui.watchlists as watchlists
from vela.data import closing, yahoo_errors
from vela.data import membership
from vela.data.history import default_test_start, shared_history
from vela.data.symbols import get_symbol
from vela.data.turn import taking_turns
from vela.research.evaluate import Member
from vela.validation.holdout import holdout_start
from vela.web.assumptions import native_currency


FINAL_YEARS = 2


def final_boundary(frames: dict[str, pd.DataFrame]) -> pd.Timestamp:
    """Final döneminin ilk günü: sabit sınır (G-045), yoksa evrenin son tarihinden 2 yıl önce."""
    cutoff = holdout_start()
    if cutoff:
        return pd.Timestamp(cutoff)
    last = max(df.index.max() for df in frames.values())
    return last - pd.DateOffset(years=FINAL_YEARS)


@dataclass
class Universe:
    symbols: list[str]  # bugünkü üyeler, sonra katalogda olan eski üyeler
    current: set[str]  # listenin bugünkü üyeleri
    index: str | None  # üyelik kuralı uygulanan endeks etiketi; değilse None
    events: pd.DataFrame | None  # üyelik değişiklikleri (endeksse)
    former: list[str] = field(default_factory=list)  # teste eklenen eski üyeler

    @cached_property
    def member(self) -> Member | None:
        """Sembolün verilen günlerdeki üyeliği (`evaluate.members_only`); endeks listesi değilse None. Aynı günler her
        adayda yeniden sorulduğu için cevap saklanır."""
        if self.index is None:
            return None
        known: dict[tuple, pd.Series] = {}
        records = membership.records_of(self.events, self.index)  # tablo liste başına bir kez süzülür (G-1086)

        def member(symbol: str, dates: pd.DatetimeIndex) -> pd.Series:
            key = (symbol, dates.asi8.tobytes())
            if key not in known:
                known[key] = membership.member_mask(self.index, symbol, dates, current=symbol in self.current,
                                                    records=records)
            return known[key]

        return member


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


def session_universe(session: dict) -> Universe:
    """Araştırma oturumunun listesi (G-1032): o günkü üyeler + oturumda saklanan eski üyeler. Eski üyesi saklanmamış
    oturumda (G-1032'den önce ya da endeks listesi değil) üyelik kuralı yoktur: hesabı değişmez."""
    listed, former = list(session["universe"]), session.get("former")
    if former is None:
        return Universe(listed, set(listed), None, None)
    return Universe(listed + former, set(listed), session["universe_name"], membership.load_events(), former)


def member_notes(members: Universe, tested, development: dict[str, pd.DataFrame]) -> tuple[list[str], str | None]:
    """Endeks listesinin notları ve hayatta kalma uyarısı (notların sonuncusu; yoksa None). `tested`: sonucu olan
    semboller, `development`: verisi okunan semboller."""
    if members.index is None:
        return [], None
    notes = []
    former = [symbol for symbol in tested if symbol in members.former]
    if former:
        notes.append(f"{len(former)} eski üye teste girdi; sadece endekste oldukları günlerde pozisyon "
                     f"alabildiler ({', '.join(former[:5])}{'…' if len(former) > 5 else ''}).")
    first_day = min(frame.index[0] for frame in development.values())
    warning = survivorship_text(members.index, first_day, members.events, development, members.current)
    return notes + ([warning] if warning else []), warning


def read_frame(read: Callable[[str], pd.DataFrame], symbol: str) -> tuple[pd.DataFrame | None, str | None]:
    """(veri, hata). Okunamazsa (None, neden); boş veride (boş tablo, "Veri yüklenemedi.")."""
    if closing.begun():  # G-1393: kalan sembolleri beklemeden durur; eksik listeyle sonuç da kaydedilmez
        raise HTTPException(503, "Program kapanıyor.")
    try:
        frame = read(symbol)
    except Exception as exc:  # indirilemeyen sembol atlanır; cevapta nedeniyle listelenir
        return None, f"Veri yüklenemedi: {getattr(exc, 'detail', None) or exc}"
    return frame, ("Veri yüklenemedi." if frame.empty else None)


LIMIT_WAIT_SECONDS = 100  # Yahoo istek sınırı dolunca toplu testin veri okumasının toplam en uzun beklemesi


@dataclass
class Development:
    """Okunan veri ve geliştirme dönemi (final sınırından önceki günler)."""
    frames: dict[str, pd.DataFrame]  # okunan bütün veri
    development: dict[str, pd.DataFrame]  # geliştirme döneminde verisi olan semboller
    boundary: pd.Timestamp  # final döneminin ilk günü
    failed: dict[str, str]  # okunamayan sembol → neden
    late: dict[str, str]  # bütün verisi final döneminde olan sembol (ör. yeni halka arz) → neden
    warnings: dict[str, list[str]]  # sembol → veri temizliğinin notları (`data.quality`)
    start: pd.Timestamp | None = None  # testin ilk günü (G-1162); öncesi göstergeleri ısıtır. None: verinin ilk günü


def load_development(read: Callable[[str], pd.DataFrame], symbols: list[str],
                     prefetch: Callable[[list[str]], None], empty_message: str, workers: int = 1,
                     currency: str = "local") -> Development:
    """Sembolleri okur (eskimişler önce aynı anda indirilir) ve geliştirme dönemine kırpar. Hiçbiri okunamazsa 502."""
    with yahoo_errors.patient(LIMIT_WAIT_SECONDS):  # G-915: sınıra takılan semboller testten düşmesin
        prefetch(list(symbols))
    if workers > 1:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            # G-1082: işçiler hesabı sırayla yapar (aynı anda pandas işi birbirini bekletir), kaynağı birlikte bekler
            results = list(pool.map(taking_turns(lambda symbol: read_frame(read, symbol)), symbols))
    else:
        results = [read_frame(read, symbol) for symbol in symbols]
    frames, failed, warnings = {}, {}, {}
    for symbol, (frame, reason) in zip(symbols, results):
        if frame is not None and frame.attrs.get("veri_uyarilari"):
            warnings[symbol] = list(frame.attrs["veri_uyarilari"])
        if reason:
            failed[symbol] = reason
        else:
            frames[symbol] = frame
    if not frames:
        raise HTTPException(502, empty_message)
    frames = shared_history(frames, native_currency(frames, currency))  # G-1033
    boundary = final_boundary(frames)
    development, late = {}, {}
    for symbol, frame in frames.items():
        part = frame[frame.index < boundary]
        if part.empty:
            late[symbol] = (f"Verisi {frame.index[0].date().isoformat()} tarihinde başlıyor; geliştirme "
                            f"dönemi {boundary.date().isoformat()} tarihinde bitti.")
        else:
            development[symbol] = part
    first = default_test_start(frames, native_currency(frames, currency))
    start = pd.Timestamp(first) if first and any(df.index[0] < pd.Timestamp(first) <= df.index[-1]
                                                 for df in development.values()) else None
    return Development(frames, development, boundary, failed, late, warnings, start)


def survivorship_text(index: str, since: pd.Timestamp, events: pd.DataFrame | None, tested, current: set[str]) -> str | None:
    """Endeks listesinin hayatta kalma notu: üyelik geçmişi `since`'ten başlamıyorsa onu söyler; başlıyorsa fiyatı
    bulunamayan (teste giremeyen) eski üyeleri sayar (G-362); üyeliğin bir kısmı tahminse onu da söyler (G-995).
    Hiçbiri yoksa None."""
    text = membership.survivorship_note(index, since)
    if text is None:
        missing = [symbol for symbol in membership.former_members(index, events=events, since=since)
                   if symbol not in tested and symbol not in current]
        notes = [membership.estimate_note(index, since), membership.missing_former_note(index, missing)]
        text = " ".join(note for note in notes if note) or None
    return text


def lookahead_found(result: dict) -> bool:
    """Çalıştırıcının ileriye bakma denetimi bir gün bile bulduysa True (sonuç sembol → günler ya da tek liste)."""
    looked = result.get("lookahead") or {}
    return any(len(days) > 0 for days in (looked.values() if isinstance(looked, dict) else [looked]))
