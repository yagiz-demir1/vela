"""Endeks üyelik geçmişi (hayatta kalma yanılgısı, güvenilirlik denetimi 2, 07.12).

Endeks listeleri (`semboller.csv` `indices`) bugünkü üyelerdir. Geçmişe dönük testte bugünkü üyeleri kullanmak
sonucu yukarı saptırır: endeksten düşen ya da batan şirketler testte yoktur, sonradan yükselip endekse girenler
baştan beri vardır (hayatta kalma yanılgısı).

`veri/endeks_degisiklikleri.csv` (`date,index,symbol,change`; change "giris" ya da "cikis") günlük endeks kontrolü
(`.github/kontrol/endeks_guncelle.py`) tarafından doldurulur. Çıkış günü üye sayılmaz (pozisyon o günün
kapanışında kapanır), giriş günü üye sayılır.

Kayıt `RECORDING_START`'ta başladı; ücretsiz kaynaklarda geçmiş üye listesi yok. Bu yüzden:
- bir sembolün ilk kaydından önceki günler için o kaydın tersi geçerlidir (ilk kayıt "cikis" ise önceden üyeydi);
- hiç kaydı olmayan sembolde bugünkü durum bütün geçmişe uygulanır (yanılgı burada kalır ve not edilir).
S&P 500, DAX ve BIST'in geçmişi ayrıca yüklendi (`HISTORY_START`).
Ortam değişkeni `VELA_UYELIK_DOSYASI` başka dosya gösterir (testler).
"""

from __future__ import annotations

import os
from pathlib import Path

import numpy as np
import pandas as pd

RECORDING_START = "2026-12-07"
COLUMNS = ["date", "index", "symbol", "change"]
CHANGES = ("giris", "cikis")
# Üyelik kuralı uygulanan listeler: `semboller.csv`'deki endeks etiketleri.
INDEX_TAGS = ("BIST30", "BIST100", "DAX40", "MDAX", "NASDAQ100", "SP100", "SP500", "FTSE100", "N225")
# G-362 (11.12): geçmişi kaynaktan bir kez yüklenen listeler (dönüştürücü 13.12'de silindi; git geçmişinde): kayıt bu günden başlar.
# S&P 500: github.com/fja05680/sp500 (1996'dan beri); DAX: Wikipedia (de) değişiklik tablosu (2000'den beri).
# BIST (G-995): 2017-07-01'den beri Borsa İstanbul'un KAP'taki endeks duyuruları; öncesi tahmindir (`ESTIMATED_UNTIL`).
HISTORY_START = {"SP500": "1996-01-02", "DAX40": "2000-01-01", "BIST30": "2000-01-01", "BIST100": "2000-01-01"}
# Bu günden önceki üyelik resmî liste değil tahmindir: her çeyrekte halka açık değer ve işlem hacmi sıralaması, resmî
# listeden geriye doğru yürütülür (ilk hesap 2000-04; ilk üç ay o listeyle sayılır). Aynı yöntem 2017–2024'ün resmî listeleriyle BIST 100'de ortalama %88, BIST 30'da
# %92 örtüştü (KARARLAR.md, 2026-12-23).
ESTIMATED_UNTIL = {"BIST30": "2017-07-01", "BIST100": "2017-07-01"}
ESTIMATE_OVERLAP = {"BIST30": 92, "BIST100": 88}

_REPO_FILE = Path(__file__).resolve().parents[3] / "veri" / "endeks_degisiklikleri.csv"


def _path(path: str | Path | None) -> Path:
    if path is not None:
        return Path(path)
    if os.environ.get("VELA_UYELIK_DOSYASI"):
        return Path(os.environ["VELA_UYELIK_DOSYASI"])
    return _REPO_FILE if _REPO_FILE.is_file() else Path("veri") / "endeks_degisiklikleri.csv"


def load_events(path: str | Path | None = None) -> pd.DataFrame:
    """Değişiklik kayıtları, tarihe göre sıralı. Dosya yoksa boş tablo; bozuksa ValueError."""
    file = _path(path)
    if not file.is_file():
        return pd.DataFrame(columns=COLUMNS)
    events = pd.read_csv(file, dtype=str).fillna("")
    if list(events.columns) != COLUMNS:
        raise ValueError(f"{file.name}: sütunlar {', '.join(COLUMNS)} olmalı.")
    bad = events[~events["change"].isin(CHANGES)]
    if not bad.empty:
        raise ValueError(f"{file.name}: bilinmeyen değişiklik {bad['change'].iloc[0]!r} (giris ya da cikis olmalı).")
    events["date"] = pd.to_datetime(events["date"], format="%Y-%m-%d")
    return events.sort_values("date", kind="stable").reset_index(drop=True)


Records = tuple[np.ndarray, list[bool], bool]  # sembolün kayıtları, tablo sırasıyla: günler, giriş mi; ilki çıkış mı


def records_of(events: pd.DataFrame, index: str) -> dict[str, Records]:
    """Endeksin kayıtları sembol sembol (G-1086): bütün listenin maskeleri istenirken tablo bir kez süzülür
    (`member_mask(..., records=...)`)."""
    own = np.flatnonzero((events["index"] == index).to_numpy())
    symbols, days = events["symbol"].iloc[own].tolist(), events["date"].to_numpy()[own]
    entered, left = ((events["change"] == change).to_numpy()[own] for change in ("giris", "cikis"))
    rows: dict[str, list[int]] = {}
    for row, symbol in enumerate(symbols):
        rows.setdefault(symbol, []).append(row)
    return {symbol: (days[at], entered[at].tolist(), bool(left[at[0]])) for symbol, at in rows.items()}


def _apply(mask: np.ndarray, dates, days, entered: list[bool]) -> None:
    for day, state in zip(days, entered):
        mask[dates >= day] = state


def member_mask(index: str, symbol: str, dates, current: bool, path: str | Path | None = None,
                events: pd.DataFrame | None = None, records: dict[str, Records] | None = None) -> pd.Series:
    """Her gün için sembol o gün endeksin üyesi miydi? `current`: bugün üye mi (kaydı yoksa geçmişe uygulanır).
    İlk kayıt çıkışsa ondan önce üyedir, değilse üye değildir; kayıtlar tablo sırasıyla uygulanır (sonraki
    öncekini ezer).

    G-1086: kayıtlar düz bir doğru/yanlış dizisine uygulanır (önce her kayıt günlük seriye tablo işlemiyle
    yazılıyordu); `records` (`records_of(events, index)`) verilirse tablo bu sembol için yeniden süzülmez.
    Sonuç aynıdır (`tests/test_hiz_g1086.py`)."""
    dates = pd.DatetimeIndex(dates)
    if records is None:
        events = load_events(path) if events is None else events
        own = np.flatnonzero((events["index"] == index).to_numpy() & (events["symbol"] == symbol).to_numpy())
        found = None if not len(own) else (
            events["date"].to_numpy()[own], (events["change"] == "giris").to_numpy()[own].tolist(),
            bool(events["change"].iloc[own[0]] == "cikis"))
    else:
        found = records.get(symbol)
    if found is None:
        return pd.Series(bool(current), index=dates)
    days, entered, before = found
    naive = dates.tz_localize(None) if dates.tz is not None else dates
    mask = np.full(len(dates), before)
    direct = days.dtype.kind == "M"  # iki taraf da tarih dizisi: doğrudan karşılaştırılır
    if direct:
        try:
            _apply(mask, naive.to_numpy(), days, entered)
        except OverflowError:  # birimleri farklı ve yıllar çok uzak: çeviri taşar
            direct = False
    if not direct:  # eski yol, günleri pandas karşılaştırır (metin günler de); kayıtlar baştan, aynı sırayla yazılır
        _apply(mask, naive, pd.Series(days), entered)
    return pd.Series(mask, index=dates)


def former_members(index: str, path: str | Path | None = None, events: pd.DataFrame | None = None,
                   since=None) -> list[str]:
    """Endeksten çıkmış (son kaydı "cikis" olan) semboller, ilk çıkış sırasıyla. `since`: sadece o günden sonra çıkanlar."""
    events = load_events(path) if events is None else events
    own = events[events["index"] == index]
    last = own.groupby("symbol", sort=False).agg(change=("change", "last"), date=("date", "last"))
    if since is not None:
        since = pd.Timestamp(since)
        last = last[last["date"] >= (since.tz_localize(None) if since.tzinfo else since)]
    return [symbol for symbol, row in last.iterrows() if row["change"] == "cikis"]


def survivorship_note(index: str, start, path: str | Path | None = None) -> str | None:
    """Test kayıt başlangıcından önce başlıyorsa hayatta kalma yanılgısı notu; endeks listesi değilse None."""
    since = HISTORY_START.get(index, RECORDING_START)
    if index not in INDEX_TAGS or pd.Timestamp(start) >= pd.Timestamp(since):
        return None
    # G-360 (11.12): sapma ölçüldü (vela-veri `olcum/hayatta_kalma.py`, S&P 500 2006–2025 eşit ağırlık): bugünkü
    # üyelerle yıllık %16,5 / Sharpe 0,84; o gün üye olanlarla %11,6 / 0,62; gerçek eşit ağırlıklı fon (RSP) %9,7.
    # Trend stratejisinde 2,8 puan; strateji−al-tut farkında ~2 puan. Her 5 yıllık dilimde 4–6 puan.
    return (f"{index} üyelik geçmişi {pd.Timestamp(since):%d.%m.%Y} gününden beri kayıtlı; öncesi için bugünkü üyeler kullanıldı "
            "(hayatta kalma yanılgısı: endeksten düşen ya da batan şirketler testte yok). Ölçüm: S&P 500'de "
            "2006–2025 testinde bugünkü üyeler, o gün endekste olanlara göre yılda ~5–7 puan fazla getiri ve ~0,2 "
            "fazla Sharpe gösterdi; strateji ile al-tut farkı da ~2 puan saptı. Bu sonuç büyük olasılıkla olduğundan iyi.")


def estimate_note(index: str, start) -> str | None:
    """Test, üyeliğin tahmin olduğu yılları kapsıyorsa bunu söyleyen not (G-995). `HISTORY_START` öncesini
    `survivorship_note` anlatır."""
    until = ESTIMATED_UNTIL.get(index)
    start = pd.Timestamp(start)
    start = start.tz_localize(None) if start.tzinfo else start
    if until is None or not pd.Timestamp(HISTORY_START[index]) <= start < pd.Timestamp(until):
        return None
    return (f"{index} üyeleri {pd.Timestamp(until):%d.%m.%Y} gününden beri resmî listeden; öncesi tahmin (şirketin halka açık değeri ve işlem hacmi "
            f"sıralaması). Aynı tahmin sonraki yılların resmî listeleriyle ortalama %{ESTIMATE_OVERLAP[index]} örtüştü.")


def missing_former_note(index: str, missing: list[str]) -> str | None:
    """Geçmişi olan listede fiyatı bulunamayan (katalogda olmayan) eski üyeler: sonuç hâlâ biraz iyimser (G-362)."""
    if index not in HISTORY_START or not missing:
        return None
    sample = ", ".join(missing[:5]) + ("…" if len(missing) > 5 else "")
    return (f"{index} geçmiş üyelerle test edildi. {len(missing)} eski üyenin fiyatı bulunamadı ({sample}); bunlar "
            "çoğunlukla batan ya da satın alınan şirketler. Sonuç hâlâ biraz iyimser olabilir (S&P 500 ölçümünde "
            "geçmiş üyelerle yıllık %11,6, gerçek eşit ağırlıklı fonda %9,7).")
