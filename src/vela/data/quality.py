"""Fiyat verisinin kalitesi (gerçek veri denemesi, 06.12): kesin hatalar düzeltilir, şüpheli olanlar bildirilir.

Düzeltilen (veri sağlayıcı hatası olduğu kesin olanlar):
- Birim kırılması: fiyat bir günde 10'un kuvveti kadar (×100 ve üstü) sıçrar ya da düşer. Ör. THYAO.IS 2005-01-03
  (YTL geçişi, ×981), GBPTRY=X (×1046). Kırılmadan önceki fiyatlar yeni birime çevrilir, adet ters orantılı.
- Eksik açılış (0 ya da boş; eski BIST verisi): önceki günün kapanışı, ilk günde aynı günün kapanışı.
- Başıboş kapanış (`fix_stray_close`, G-1067): günün aralığının belirgin dışında, bir önceki ve sonraki kapanıştan da uzak
  olan kapanış aralığın yakın ucuna çekilir. Ör. PSH.L 21.12.2026: en yüksek 4.000, kapanış 6.113, ertesi gün 3.976.
- OHLC sınırları: yüksek/düşük, açılış ve kapanışı kapsayacak şekilde genişletilir; 0 ya da negatif düşük düzeltilir.

Sadece bildirilen (gerçek olabilir; değiştirmek sonucu uydurmak olurdu):
- Tek günde ×3'ten büyük ya da 1/3'ten küçük hareket (ör. ASELS 2000-06-02 −%98).
- Mumların %20'den fazlası düz (açılış = yüksek = düşük = kapanış): veri seyrek ya da bayat.
- 30 günden uzun boşluk.
Sıfır/negatif kapanış (CL=F 20.04.2020) değiştirilmez: ölçüm onu açıkça reddeder (`web/assumptions.measured`).
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

from vela.data import symbols as catalog

UNIT_BREAK_RATIO = 100.0  # bir günde en az ×100 ya da ÷100
UNIT_BREAK_TOLERANCE = 0.15  # log10 oranının tam sayıya uzaklığı (×1046 → 3,02: 1000)
SUSPICIOUS_RATIO = 3.0
FLAT_SHARE = 0.20
STOCK_STRAY_LIMIT = 0.02  # hissede kapanış müzayedesi aralığın bu kadar dışına çıkmaz
STRAY_LIMIT = 0.05  # başıboş kapanış: vadelilerde uzlaşma fiyatı aralığın %4,6'ya kadar dışında olabiliyor (SI=F 24.08.2011)
MAX_GAP_DAYS = 30
PRICES = ["open", "high", "low", "close"]


def _day(stamp) -> str:
    return pd.Timestamp(stamp).date().isoformat()


def _fix_unit_breaks(df: pd.DataFrame, notes: list[str]) -> pd.DataFrame:
    for _ in range(10):  # birden fazla kırılma olabilir; her turda ilk kırılma düzeltilir
        close = df["close"]
        ratio = (close / close.shift(1)).where((close > 0) & (close.shift(1) > 0))
        candidates = ratio[(ratio >= UNIT_BREAK_RATIO) | (ratio <= 1 / UNIT_BREAK_RATIO)]
        found = None
        for stamp, value in candidates.items():
            power = math.log10(value)
            if abs(power - round(power)) <= UNIT_BREAK_TOLERANCE:
                found = stamp, round(power)
                break
        if found is None:
            return df
        stamp, power = found
        factor = 10.0 ** power
        before = df.index < stamp
        scaled = PRICES + (["raw_close"] if "raw_close" in df.columns else [])  # ham kapanış da aynı birime
        df.loc[before, scaled] = df.loc[before, scaled] * factor
        df.loc[before, "volume"] = df.loc[before, "volume"] / factor
        shown = f"×{factor:g}" if factor >= 1 else f"÷{1 / factor:g}"
        notes.append(f"{_day(stamp)}: fiyat birimi değişmiş ({shown}); önceki fiyatlar yeni birime çevrildi.")
    return df


def fix_stray_close(df: pd.DataFrame, limit: float = STRAY_LIMIT) -> tuple[pd.DataFrame, list]:
    """(düzeltilmiş tablo, düzeltilen günler). Aralığın dışındaki kapanış ancak aralığın ucu iki komşu kapanışa da en az iki
    kat yakınsa hatalı sayılır; yoksa yanlış olan aralıktır (az işlem gören günler) ve kapanış kalır. Son günün sonrası
    bilinmediği için tek komşuya bakılır ve en az `STRAY_LIMIT` aranır. `limit`: aralığın ucundan uzaklık (log).
    Ertesi günün kapanışı kullanılır ama taşıdığı bilgi sınırlıdır (G-2128): düzeltilen değerden ertesi güne kalan hareket,
    düzeltmenin kendisinden hep küçüktür."""
    close = df["close"].where(df["close"] > 0)
    usable = (df["low"] > 0) & (df["high"] >= df["low"])
    if not (usable & ((close > df["high"]) | (close < df["low"]))).any():
        return df, []
    edge = close.clip(df["low"], df["high"]).where(usable)
    away = np.log(close / edge).abs()

    def nearer(neighbour: pd.Series) -> pd.Series:
        return 2 * np.log(edge / neighbour).abs() < np.log(close / neighbour).abs()

    known = close.ffill().shift(1), close.bfill().shift(-1)
    wrong = nearer(known[0]) & ((nearer(known[1]) & (away > limit)) | (known[1].isna() & (away > STRAY_LIMIT)))
    if not wrong.any():
        return df, []
    fixed = df.copy()
    for column in fixed.columns.intersection(["close", "raw_close"]):
        fixed[column] = fixed[column].astype(float).where(~wrong, fixed[column] * edge / close)
    return fixed, list(df.index[wrong])


def stray_limit(symbol: str) -> float:
    """Sembolün başıboş kapanış sınırı: hissede `STOCK_STRAY_LIMIT`; endeks, vadeli, kur ve bilinmeyende `STRAY_LIMIT`."""
    try:
        stock = catalog.get_symbol(symbol)["asset_class"] == "hisse"
    except KeyError:
        stock = False
    return STOCK_STRAY_LIMIT if stock else STRAY_LIMIT


def without_stray_closes(symbol: str, df: pd.DataFrame) -> pd.DataFrame:
    """`fix_stray_close`, sembolün sınırıyla; gece işi, veri paketi ve program aynı kuralı kullanır."""
    return _mended(symbol, df)[0]


def stray_days(symbol: str, df: pd.DataFrame) -> list:
    """`without_stray_closes`'un düzelttiği günler (gece raporu, G-2128)."""
    return _mended(symbol, df)[1]


def _mended(symbol: str, df: pd.DataFrame) -> tuple[pd.DataFrame, list]:
    if df.empty or not {"high", "low", "close"} <= set(df.columns):
        return df, []
    return fix_stray_close(df, stray_limit(symbol))


def _fix_open_and_bounds(df: pd.DataFrame, notes: list[str]) -> pd.DataFrame:
    close = df["close"]
    bad_open = ~(df["open"] > 0) & (close > 0)
    if bad_open.any():
        df["open"] = df["open"].where(~bad_open, close.shift(1).where(close.shift(1) > 0)).fillna(close)
        notes.append(f"{int(bad_open.sum())} günde açılış fiyatı yoktu; önceki günün kapanışı kullanıldı.")
    body_low = df[["open", "close"]].min(axis=1)
    body_high = df[["open", "close"]].max(axis=1)
    low = df["low"].where((df["low"] > 0) | (body_low <= 0), body_low)
    df["low"] = np.minimum(low, body_low)
    df["high"] = np.maximum(df["high"].fillna(body_high), body_high)
    return df


def _report(df: pd.DataFrame, notes: list[str]) -> None:
    close = df["close"]
    ratio = (close / close.shift(1)).where((close > 0) & (close.shift(1) > 0))
    big = ratio[(ratio >= SUSPICIOUS_RATIO) | (ratio <= 1 / SUSPICIOUS_RATIO)]
    if not big.empty:
        first, value = big.index[0], big.iloc[0]
        notes.append(f"{len(big)} günde tek günde çok büyük hareket var (ilki {_day(first)}: "
                     f"{value - 1:+.0%}); veri hatası olabilir.")
    if len(df) >= 20:
        flat = (df["open"] == df["high"]) & (df["high"] == df["low"]) & (df["low"] == df["close"])
        share = float(flat.mean())
        if share > FLAT_SHARE:
            notes.append(f"Mumların %{share * 100:.0f}'i düz (açılış = yüksek = düşük = kapanış): "
                         "veri seyrek ya da bayat olabilir.")
    if len(df) >= 2:
        days = pd.Series(df.index[1:] - df.index[:-1], index=df.index[1:]).dt.days
        long = days[days > MAX_GAP_DAYS]
        if not long.empty:
            end = long.idxmax()
            start = df.index[df.index.get_loc(end) - 1]
            notes.append(f"{len(long)} yerde {MAX_GAP_DAYS} günden uzun veri boşluğu var (en uzunu "
                         f"{_day(start)} – {_day(end)}, {int(long.max())} gün).")


def clean_prices(df: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """(düzeltilmiş kopya, notlar). Notu olmayan veri değişmeden döner."""
    notes: list[str] = []
    if df.empty or not set(PRICES) <= set(df.columns):
        return df, notes
    cleaned = df.copy()
    cleaned[PRICES] = cleaned[PRICES].astype(float)
    if "volume" in cleaned:
        cleaned["volume"] = cleaned["volume"].astype(float)
    cleaned = _fix_unit_breaks(cleaned, notes)
    cleaned, stray = fix_stray_close(cleaned)
    if stray:
        notes.append(f"{len(stray)} günde kapanış günün en düşük–en yüksek aralığının çok dışındaydı (sonuncusu "
                     f"{_day(stray[-1])}); aralığın ucuna çekildi, en yakın değer kullanıldı.")
    cleaned = _fix_open_and_bounds(cleaned, notes)
    _report(cleaned, notes)
    return cleaned, notes
