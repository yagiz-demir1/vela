"""Nakit getirisi için faiz verisi (G-051).

Faiz dosyaları `{klasör}/{para_birimi}.csv` biçimindedir; sütunlar `date,annual_pct`. Her satır,
o tarihten itibaren geçerli yıllık faizi (yüzde) verir. Gerçek veri ve kaynakları: `veri/faiz/README.md`.
"""

import os
from pathlib import Path

import numpy as np
import pandas as pd

# src/vela/data/rates.py → depo kökü üç klasör yukarıda.
_REPO_RATES_DIR = Path(__file__).resolve().parents[3] / "veri" / "faiz"
HISTORY_FOLDER = "gecmis"  # G-743: ana dosyanın ilk gününden önceki kararlar (faiz klasörünün altında)


# Kodundan para birimi anlaşılmayan endeksler (07.12). Katalogla aynı olmalı (tests/test_symbol_universe.py).
_INDEX_CURRENCIES = {"^GDAXI": "EUR", "^MDAXI": "EUR", "^STOXX50E": "EUR", "^FTSE": "GBP", "^N225": "JPY",
                     # G-1510: yeni ülke endeksleri (^SOX ve ^IXIC dolar: aşağıdaki genel kural)
                     "^TECDAX": "EUR", "^SDAXI": "EUR", "^FCHI": "EUR", "^AEX": "EUR", "^IBEX": "EUR", "^STOXX": "EUR",
                     "FTSEMIB.MI": "EUR", "^SSMI": "CHF", "^HSI": "HKD", "^KS11": "KRW", "^TWII": "TWD", "^NSEI": "INR",
                     "^BSESN": "INR", "000001.SS": "CNY", "^GSPTSE": "CAD", "^AXJO": "AUD", "^BVSP": "BRL",
                     # G-1571
                     "^ATX": "EUR", "^BFX": "EUR", "^OMXH25": "EUR", "PSI20.LS": "EUR", "^FTMC": "GBP", "^OMX": "SEK",
                     "OSEBX.OL": "NOK", "^OMXC25": "DKK", "^MXX": "MXN", "^STI": "SGD", "^KQ11": "KRW", "^NZ50": "NZD"}
_OWN_CURRENCIES = {"CPG.L": "USD", "IHG.L": "USD", "MTLN.L": "EUR"}  # G-1068: Londra'da sterlin dışı fiyatlananlar
_SUFFIX_CURRENCIES = {".IS": "TRY", ".DE": "EUR", ".HM": "EUR", ".L": "GBP", ".T": "JPY"}


def currency_of(ticker: str) -> str:
    """Varlık kodundan para birimini bulur: `.IS` → TRY, `.DE` ve `.HM` (Hamburg) → EUR, `.L` → GBP (dolar ya da euro ile fiyatlanan üç hisse dışında), `.T` → JPY; bilinen endeksler
    tablodan (ör. `^GDAXI` → EUR, `^N225` → JPY); diğerleri USD."""
    if ticker in _INDEX_CURRENCIES:
        return _INDEX_CURRENCIES[ticker]
    if ticker in _OWN_CURRENCIES:
        return _OWN_CURRENCIES[ticker]
    for suffix, currency in _SUFFIX_CURRENCIES.items():
        if ticker.endswith(suffix):
            return currency
    return "USD"


def default_rates_dir() -> Path:
    """Faiz klasörü: `VELA_FAIZ_DIR` ortam değişkeni, yoksa depo kökündeki `veri/faiz`.

    Paket depo dışından kurulmuşsa (depo kökü bulunamazsa) çalışma klasöründeki `veri/faiz` kullanılır.
    """
    env = os.environ.get("VELA_FAIZ_DIR")
    if env:
        return Path(env)
    if _REPO_RATES_DIR.is_dir():
        return _REPO_RATES_DIR
    return Path("veri") / "faiz"


def _empty_rates() -> pd.Series:
    return pd.Series(dtype=float, index=pd.DatetimeIndex([], name="date"), name="annual_pct")


def load_rates(currency: str, rates_dir: str | os.PathLike | None = None) -> pd.Series:
    """`{rates_dir}/{currency}.csv` dosyasındaki yıllık faizleri (yüzde) tarih sıralı seri olarak döndürür.

    Dosya yoksa boş seri döner. Dosya varsa ama bozuksa (eksik sütun, sayı olmayan değer, aynı tarih
    iki kez) `ValueError` verir: bozuk bir dosyanın sessizce "faiz yok" sayılması sonuçları yanlış gösterir.
    """
    folder = Path(rates_dir) if rates_dir is not None else default_rates_dir()
    return _read(folder / f"{currency}.csv")


def load_history(currency: str, rates_dir: str | os.PathLike | None = None) -> pd.Series:
    """`load_rates` + `{rates_dir}/gecmis/{currency}.csv`'deki eski kararlar (G-743). Nakit getirisi (G-1031),
    faiz göstergeleri (G-1033) ve nedensellik tablosu bunu okur; piyasa özeti `load_rates`'i.

    Geçmiş dosyasının yalnız ana dosyanın ilk gününden önceki satırları alınır: ana dosya hiç değişmez.
    Geçmiş dosyası ya da ana dosya yoksa `load_rates` ile aynıdır.
    """
    folder = Path(rates_dir) if rates_dir is not None else default_rates_dir()
    rates = _read(folder / f"{currency}.csv")
    if rates.empty:
        return rates
    old = _read(folder / HISTORY_FOLDER / f"{currency}.csv")
    return pd.concat([old[old.index < rates.index[0]], rates])


def _read(path: Path) -> pd.Series:
    if not path.is_file():
        return _empty_rates()

    frame = pd.read_csv(path)
    missing = {"date", "annual_pct"} - set(frame.columns)
    if missing:
        raise ValueError(f"{path}: eksik sütun: {', '.join(sorted(missing))}")
    if frame.empty:
        return _empty_rates()

    try:
        dates = pd.DatetimeIndex(pd.to_datetime(frame["date"], format="%Y-%m-%d"), name="date")
        values = pd.to_numeric(frame["annual_pct"]).to_numpy(dtype=float)
    except (ValueError, TypeError) as exc:
        raise ValueError(f"{path}: okunamayan tarih ya da faiz değeri ({exc})") from exc
    if np.isnan(values).any() or dates.hasnans:
        raise ValueError(f"{path}: boş tarih ya da faiz değeri var")
    if dates.has_duplicates:
        raise ValueError(f"{path}: aynı tarih birden fazla kez yazılmış")

    return pd.Series(values, index=dates, name="annual_pct").sort_index()


def daily_cash_returns(index: pd.DatetimeIndex, rates: pd.Series) -> pd.Series:
    """Verilen işlem günleri için nakdin günlük getirisini hesaplar.

    Gün i'nin getirisi = (1 + r/100) ^ (takvim günü farkı / 365) − 1. r, bir önceki işlem gününde
    geçerli olan orandır (tarihi o güne eşit ya da ondan önce olan son değişiklik). İlk gün ve ilk
    orandan önceki günler 0'dır; `rates` boşsa bütün getiriler 0'dır. Saat dilimli tarihler yerel
    takvim günüyle karşılaştırılır.
    """
    index = pd.DatetimeIndex(index)
    returns = np.zeros(len(index))
    if len(index) < 2 or rates.empty:
        return pd.Series(returns, index=index)
    if not index.is_monotonic_increasing:
        raise ValueError("İşlem günleri tarih sırasında olmalıdır.")

    days_index = index.tz_localize(None) if index.tz is not None else index
    days_index = days_index.normalize()
    rate_dates = pd.DatetimeIndex(rates.index)
    if rate_dates.tz is not None:
        rate_dates = rate_dates.tz_localize(None)
    if not rate_dates.is_monotonic_increasing:
        raise ValueError("Faiz serisi tarih sırasında olmalıdır.")

    # Gün i-1'de geçerli oran: tarihi gün i-1'e eşit ya da ondan önce olan son değişiklik.
    pos = rate_dates.searchsorted(days_index[:-1], side="right") - 1
    rate_values = rates.to_numpy(dtype=float)
    prev_rate = np.where(pos >= 0, rate_values[np.clip(pos, 0, None)], 0.0)
    calendar_days = np.asarray((days_index[1:] - days_index[:-1]).days, dtype=float)
    returns[1:] = (1.0 + prev_rate / 100.0) ** (calendar_days / 365.0) - 1.0
    return pd.Series(returns, index=index)
