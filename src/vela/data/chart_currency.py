"""Grafikte para birimi (G-340): mumları TL, USD ya da EUR olarak gösterme.

Her mum **kendi gününün kuruyla** çevrilir; bütün geçmiş boyunca (ör. 2010'daki mum 2010'un kuruyla).
- Günlük mum: o günün kur kapanışıyla (açılış, yüksek, düşük ve kapanış aynı kurla; mumun şekli korunur).
- Haftalık/aylık mum: önce günlük mumlar çevrilir, sonra haftalık/aylık mum kurulur (yüksek = çevrilmiş günlüklerin
  en yükseği).
- Saatlik mum: bir önceki günün kur kapanışıyla. Neden: günün kapanış kuru gün içinde henüz bilinmez (geleceğe bakmaz).

Kurun olmadığı günde (tatil, eksik veri) son bilinen kur kullanılır (sadece geçmişten, ileri doldurma). Kur verisi
başlamadan önceki mumlar çevrilemez ve gösterilmez; uyarıda yazılır. Hacim (adet) değişmez.

Kur zinciri USD üzerinden: 1 birim yerel paranın hedef para karşılığı = (yerel → USD) / (hedef → USD).
Londra hisseleri peni (GBp) ile fiyatlanır: GBP'ye çevirirken 100'e bölünür.
"""

from collections.abc import Callable

import numpy as np
import pandas as pd

# 1 birim paranın USD değeri: (kur sembolü, ters mi). USD/TRY ters çevrilir (1 TL = 1 / kur dolar).
FX_SYMBOLS = {"TRY": ("USDTRY=X", True), "EUR": ("EURUSD=X", False), "GBP": ("GBPUSD=X", False),
              "JPY": ("JPY=X", True),  # JPY=X: USD/JPY
              "CHF": ("USDCHF=X", True), "CAD": ("USDCAD=X", True), "CNY": ("USDCNY=X", True),  # G-894
              # G-1510: yeni ülke endekslerinin paraları (ilk güvenilir gün: `data.history.RELIABLE_STARTS`)
              "AUD": ("AUDUSD=X", False), "HKD": ("HKD=X", True), "KRW": ("KRW=X", True), "TWD": ("TWD=X", True),
              "INR": ("INR=X", True), "BRL": ("BRL=X", True),
              # G-1571
              "NZD": ("NZDUSD=X", False), "SEK": ("SEK=X", True), "NOK": ("NOK=X", True), "DKK": ("DKK=X", True),
              "MXN": ("MXN=X", True), "ZAR": ("ZAR=X", True), "PLN": ("PLN=X", True), "SGD": ("SGD=X", True)}
CHART_CURRENCIES = ("TRY", "USD", "EUR")
# Kur bu kadar takvim gününden eskiyse "eksik" sayılır (hafta sonu ve kısa tatiller sayılmaz).
STALE_DAYS = 4


def price_scale(info: dict) -> float:
    """Fiyatın para birimine oranı: Londra hisseleri peni (GBp) → 0,01; diğerleri 1."""
    if info.get("exchange") == "LSE" and info.get("currency") == "GBP" and info.get("asset_class") != "endeks":
        return 0.01
    return 1.0


def check_target(info: dict, target: str) -> None:
    """Çevrilemeyen istekte ValueError (sunucu 400 döner)."""
    if target not in CHART_CURRENCIES:
        raise ValueError(f"Bilinmeyen para birimi: {target!r}. Geçerli: {', '.join(CHART_CURRENCIES)}")
    if info.get("asset_class") == "doviz":
        raise ValueError("Döviz kurları başka para birimine çevrilmez; Grafik ayarlarında 'Kendi parası'nı seçin.")
    if info.get("asset_class") == "tahvil":  # G-1096: ^TNX %5,01 getiri kurla çarpılıp "257,86 TRY" görünüyordu
        raise ValueError("Tahvil getirisi yüzdedir, başka para birimine çevrilmez; Grafik ayarlarında 'Kendi parası'nı seçin.")
    source = info.get("currency")
    if source != "USD" and source not in FX_SYMBOLS:
        raise ValueError(f"{info.get('symbol')}: {source} için kur tanımlı değil.")


def _usd_rate(currency: str, read_fx: Callable[[str], pd.DataFrame]) -> pd.Series | None:
    """1 birim paranın USD değeri (günlük kapanış, tarih sıralı); USD için None."""
    if currency == "USD":
        return None
    fx_symbol, inverse = FX_SYMBOLS[currency]
    try:
        fx = read_fx(fx_symbol)
    except Exception:
        fx = pd.DataFrame()
    if fx is None or fx.empty or "close" not in fx:
        raise ValueError(f"{currency} kuru ({fx_symbol}) yüklenemedi; grafik çevrilemedi.")
    rate = fx["close"].astype(float)
    rate = rate[rate > 0].sort_index()
    rate.index = _dates(rate.index)
    rate = rate[~rate.index.duplicated(keep="last")]
    return 1.0 / rate if inverse else rate


def _dates(index, zone: str = "UTC") -> pd.DatetimeIndex:
    """Zamanların `zone` saatindeki günü (saat dilimsiz)."""
    index = pd.DatetimeIndex(index)
    if index.tz is not None:
        index = index.tz_convert(zone).tz_localize(None)
    return index.normalize()


def daily_factor(info: dict, target: str, read_fx: Callable[[str], pd.DataFrame]) -> pd.Series | None:
    """Günlük çevirme çarpanı (fiyat × çarpan = hedef para); çevirme gerekmezse None."""
    source = info["currency"]
    scale = price_scale(info)
    if source == target and scale == 1.0:
        return None
    src, dst = _usd_rate(source, read_fx), _usd_rate(target, read_fx)
    if src is None and dst is None:  # USD → USD (peni yoksa buraya gelinmez)
        return None
    if src is None:
        factor = 1.0 / dst
    elif dst is None:
        factor = src
    else:  # ikisi de USD değil: iki kurun ortak günleri, eksik gün son bilinen değerle
        union = src.index.union(dst.index)
        factor = src.reindex(union).ffill() / dst.reindex(union).ffill()
        factor = factor.dropna()
    return factor * scale


def _factor_on(factor: pd.Series, days: pd.DatetimeIndex, previous_day: bool) -> tuple[pd.Series, int]:
    """Her güne çarpan: o güne kadarki son değer (previous_day: bir önceki günün sonuna kadar). (çarpan, eksik gün)."""
    lookup = days - pd.Timedelta(days=1) if previous_day else days
    pos = factor.index.searchsorted(lookup, side="right") - 1
    values = pd.Series(float("nan"), index=days)
    valid = pos >= 0
    values[valid] = factor.to_numpy()[pos[valid]]
    used = pd.DatetimeIndex(factor.index[pos[valid]])
    stale = int(((lookup[valid] - used) > pd.Timedelta(days=STALE_DAYS)).sum())
    return values, stale


def rate_on(factor: pd.Series, index, previous_day: bool = False) -> np.ndarray:
    """Her muma `daily_factor` çarpanı: o güne (`previous_day`: bir önceki güne) kadarki son değer; kur başlamadan önce NaN
    (finansal oranlar, G-1242)."""
    return _factor_on(factor, _dates(index), previous_day=previous_day)[0].to_numpy()


def convert(df: pd.DataFrame, info: dict, target: str, read_fx: Callable[[str], pd.DataFrame], *,
            intraday: bool = False) -> tuple[pd.DataFrame, str | None]:
    """Mumları hedef para birimine çevirir: (yeni tablo, not). Not sadece sorun varsa: kurdan önceki mumlar, eksik kur."""
    check_target(info, target)
    factor = daily_factor(info, target, read_fx)
    if factor is None or df.empty:
        return df, None
    zone = info.get("timezone", "UTC") if intraday else "UTC"  # Sidney 10:00 UTC'de önceki gündür (G-1510)
    values, stale = _factor_on(factor, _dates(df.index, zone), previous_day=intraday)
    values.index = df.index
    missing = values.isna()
    out = df[~missing.to_numpy()].copy()
    values = values[~missing]
    for column in ("open", "high", "low", "close"):
        if column in out:
            out[column] = out[column].astype(float) * values
    out.attrs = dict(df.attrs)
    notes = []  # sadece sorun varsa (grafiğin başlığında para birimi zaten yazar)
    if missing.any():
        first = factor.index[0].date().isoformat()
        notes.append(f"Kur verisi {first} tarihinde başlıyor; önceki {int(missing.sum())} mum gösterilmiyor.")
    if stale:
        notes.append(f"{stale} mumda güncel kur yoktu; son bilinen kur kullanıldı.")
    return out, " · ".join(notes) or None  # " · ": İngilizcede her parça ayrı çevrilir
