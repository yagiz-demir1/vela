"""Dış seriler mum tarihlerinde: politika faizi, yıllık enflasyon ve reel faiz, o gün bilinen değerle (G-135).

Gece veri hazırlamanın 2. parçasının ilk adımı (08.12): hizalanmış veri tablosu ve ileride grafik alt paneli ile
strateji kodu bu serileri buradan alır. Geleceğe bakılmaz:
- faiz: karar günü dahil o gün geçerli politika faizi (`veri/faiz/<PARA>.csv`).
- enflasyon: o gün **yayımlanmış** son dönemin yıllık değişimi (`veri/makro/<seri>.csv`, `published` sütunu).
  Dönemin kendisi değil yayın günü esas alınır: Şubat enflasyonu Mart'ta açıklandıysa Şubat'ta bilinmiyordu.
- reel: `((1 + faiz) / (1 + enflasyon) − 1)`, yüzde.
- makro (G-352): işsizlik oranı, yıllık reel büyüme (çeyreklik GSYH seviyesinden, 4 çeyrek önceye göre), iş dünyası
  ve tüketici güveni (OECD, 100 = uzun dönem ortalaması); enflasyon gibi yayın gününe göre (`veri/makro/<seri>.csv`).
- getiri ve petrol (G-1473): günlük tahvil getirisi ve spot petrol (`veri/makro/gunluk`); günün değeri ertesi günden
  itibaren bilinir.
Dosya yoksa seri boştur (NaN), hata değildir; bozuk dosya ise `rates`/`macro` modüllerinin hatasını verir.
"""

from __future__ import annotations

import os

import numpy as np
import pandas as pd

from vela.data import daily_series
from vela.data.macro import load_series
from vela.data.rates import load_history, load_rates

RATE_TITLES = {"TRY": "Türkiye", "EUR": "Euro bölgesi", "USD": "ABD"}
# G-426: BoE ve BoJ politika faizi sadece hizalı tabloda (nedensellik) durur; grafik göstergesi olarak sunulmaz
# (`available` ve `on_bars` bunları tanımaz). Tabloya `policy_rate` ile girer.
PANEL_RATES = {"GBP": "Birleşik Krallık", "JPY": "Japonya"}
INFLATION_TITLES = {"tufe_tr": "Türkiye", "cpi_us": "ABD", "cpi_de": "Almanya", "cpi_uk": "Birleşik Krallık"}
REAL_INFLATION = {"TRY": "tufe_tr", "EUR": "cpi_de", "USD": "cpi_us"}  # reel faizde kullanılan enflasyon
# G-352: makro seriler. tür → (başlık, birim, dosya öneki, yıllık değişim mi). Dış seri adı `<tür>:<ülke>`.
COUNTRY_TITLES = {"tr": "Türkiye", "us": "ABD", "de": "Almanya", "uk": "Birleşik Krallık"}
MACRO_KINDS = {
    "issizlik": ("İşsizlik oranı", "%", "issizlik", False),
    "buyume": ("Yıllık reel büyüme", "%", "gsyh", True),
    "is_guveni": ("İş dünyası güveni", "endeks", "is_guveni", False),
    "tuketici_guveni": ("Tüketici güveni", "endeks", "tuketici_guveni", False),
}
DAILY_KINDS = ("getiri", "petrol")  # G-1473: dış seri adı `getiri:usd_10`, dosyası `getiri_usd_10`
DAILY_MAX_AGE = np.timedelta64(30, "D")  # ABD 30 yıllığı 2002–2006 yok: dört yıl eski değer taşınmasın


def available() -> list[dict]:
    """Seçilebilen dış seriler: {"name", "title", "unit"}."""
    items = [{"name": f"faiz:{c}", "title": f"Politika faizi – {t}", "unit": "%"} for c, t in RATE_TITLES.items()]
    items += [{"name": f"enflasyon:{s}", "title": f"Yıllık enflasyon – {t}", "unit": "%"}
              for s, t in INFLATION_TITLES.items()]
    items += [{"name": f"reel:{c}", "title": f"Reel faiz – {t}", "unit": "%"} for c, t in RATE_TITLES.items()]
    items += [{"name": f"{kind}:{c}", "title": f"{title} – {t}", "unit": unit}
              for kind, (title, unit, _, _) in MACRO_KINDS.items() for c, t in COUNTRY_TITLES.items()]
    return items


def daily_available() -> list[dict]:
    """Günlük piyasa serileri (G-1473). `available`dan ayrıdır: gece tablosuna (nedensellik) sütun olarak girmez."""
    return [{"name": name.replace("_", ":", 1), "title": item.title, "unit": item.unit}
            for name, item in daily_series.SERIES.items()]


def _daily(name: str, index: pd.DatetimeIndex, macro_dir) -> np.ndarray:
    """Her gün, bir önceki güne kadarki son değer; `DAILY_MAX_AGE`den eskiyse boş."""
    values = daily_series.load(name, macro_dir)
    result = np.full(len(index), np.nan)
    if values.empty or len(index) == 0:
        return result
    dates, days = values.index.to_numpy(dtype="datetime64[ns]"), _days(index)
    pos = np.searchsorted(dates, days, side="left") - 1
    known = pos >= 0
    known[known] = days[known] - dates[pos[known]] <= DAILY_MAX_AGE
    result[known] = values.to_numpy()[pos[known]]
    return result


def _days(index) -> np.ndarray:
    days = pd.DatetimeIndex(index)
    if days.tz is not None:
        days = days.tz_localize(None)
    return days.normalize().to_numpy(dtype="datetime64[ns]")


def _rate(currency: str, index: pd.DatetimeIndex, rates_dir, history: bool = False) -> np.ndarray:
    rates = (load_history if history else load_rates)(currency, rates_dir)
    result = np.full(len(index), np.nan)
    if rates.empty or len(index) == 0:
        return result
    dates = rates.index.normalize().to_numpy(dtype="datetime64[ns]")
    pos = np.searchsorted(dates, _days(index), side="right") - 1
    known = pos >= 0
    result[known] = rates.to_numpy(dtype=float)[pos[known]]
    return result


def policy_rate(currency: str, index, rates_dir: str | os.PathLike | None = None, history: bool = False) -> pd.Series:
    """`veri/faiz/<PARA>.csv`'deki politika faizinin her gündeki (karar günü dahil o gün geçerli) değeri; adı
    `faiz:<PARA>`. Dosya yoksa ya da ilk satırdan önceki günlerde boş (NaN). `history`: eski kararlar da
    (`veri/faiz/gecmis`, G-743) eklenir."""
    index = pd.DatetimeIndex(index)
    return pd.Series(_rate(currency, index, rates_dir, history), index=index, name=f"faiz:{currency}",
                     dtype="float64")


def _published(series: str, index: pd.DatetimeIndex, macro_dir, year_over_year: bool) -> np.ndarray:
    """Her gün o gün yayımlanmış en geç dönemin değeri; `year_over_year` ise aynı dönemin bir yıl öncesine göre % değişimi."""
    result = np.full(len(index), np.nan)
    if len(index) == 0:
        return result
    try:
        frame = load_series(series, macro_dir=macro_dir)
    except KeyError:  # dosya yok
        return result
    if frame.empty:
        return result
    periods = pd.to_datetime(frame["period"]).dt.normalize()
    raw = frame["value"].to_numpy(dtype=float)
    if year_over_year:  # aylık ve çeyreklik dönemde de 12 ay öncesi aynı dönemdir
        values = pd.Series(raw, index=pd.DatetimeIndex(periods))
        year_ago = values.reindex(pd.DatetimeIndex(periods) - pd.DateOffset(months=12)).to_numpy()
        raw = (raw / year_ago - 1) * 100

    # Yayın gününe göre sırala; her yayın anında bilinen en geç dönemin satırı (yeniden yayın eski dönemi geri almaz).
    published = pd.to_datetime(frame["published"]).dt.normalize().to_numpy(dtype="datetime64[ns]")
    order = np.argsort(published, kind="stable")
    period_ns = periods.to_numpy(dtype="datetime64[ns]")[order].astype("int64")
    best = np.zeros(len(order), dtype=int)
    for k in range(len(order)):
        best[k] = k if k == 0 or period_ns[k] >= period_ns[best[k - 1]] else best[k - 1]
    pos = np.searchsorted(published[order], _days(index), side="right") - 1
    known = pos >= 0
    result[known] = raw[order][best[pos[known]]]
    return result


def _inflation(series: str, index: pd.DatetimeIndex, macro_dir) -> np.ndarray:
    return _published(series, index, macro_dir, year_over_year=True)


def on_bars(name: str, index, rates_dir: str | os.PathLike | None = None,
            macro_dir: str | os.PathLike | None = None, history: bool = False) -> pd.Series:
    """`name` serisinin verilen her gündeki (o gün bilinen) değeri; `index` ile aynı sırada, float64. `history` (G-1033):
    faiz ve reel faiz eski kararları da okur (gösterge ve strateji); hizalı tablonun reel sütunları ana dosyayla kalır."""
    index = pd.DatetimeIndex(index)
    kind, _, key = name.partition(":")
    if kind == "faiz" and key in RATE_TITLES:
        values = _rate(key, index, rates_dir, history)
    elif kind == "enflasyon" and key in INFLATION_TITLES:
        values = _inflation(key, index, macro_dir)
    elif kind == "reel" and key in REAL_INFLATION:
        rate = _rate(key, index, rates_dir, history)
        inflation = _inflation(REAL_INFLATION[key], index, macro_dir)
        values = ((1 + rate / 100) / (1 + inflation / 100) - 1) * 100
    elif kind in MACRO_KINDS and key in COUNTRY_TITLES:
        _, _, prefix, yoy = MACRO_KINDS[kind]
        values = _published(f"{prefix}_{key}", index, macro_dir, year_over_year=yoy)
    elif kind in DAILY_KINDS and f"{kind}_{key}" in daily_series.SERIES:
        values = _daily(f"{kind}_{key}", index, macro_dir)
    else:
        raise ValueError(f"Bilinmeyen dış seri: {name}")
    return pd.Series(np.asarray(values, dtype="float64"), index=index, name=name)
