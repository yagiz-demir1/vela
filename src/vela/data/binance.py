"""Kripto fiyatları: Binance'in herkese açık arşivi `data.binance.vision` (G-1471; hesap ve anahtar gerekmez).

Arşiv her çift ve mum boyu için biten ayları aylık, içinde bulunulan ayı günlük zip dosyalarıyla verir; bir gün UTC
gece yarısından birkaç saat sonra yayımlanır. Canlı fiyat yoktur: son mum dünküdür.

Kullanım şartı (CC BY-NC-SA, 24.12.2026'da okundu): kişisel test için indirmek serbest, dağıtmak yasak. Bu yüzden her
kurulum kendisi indirir; kripto gece işine ve veri paketine girmez (`nightly.main`).

Fiyatlar USDT cinsindendir ve listede USD yazar: 1 USDT genelde 1 dolardan binde birkaç sapar.
"""

import io
import urllib.error
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from itertools import takewhile

import pandas as pd

from vela.data.turn import out_of_turn
from vela.data.yahoo_errors import SourceError

ARCHIVE = "https://data.binance.vision/data/spot"
# Çift → arşivdeki ilk ay. İlk altısında seçim ölçütü sonradan yükselmiş olmak değil, dolar karşılığının Mayıs 2018'de
# listede olmasıdır. `HINDSIGHT` bugün büyük olduğu bilinenlerdir (G-1572): al-tut getirileri parlak görünür, sonuçta yazar.
FIRST_MONTH = {"BTCUSDT": "2017-08", "ETHUSDT": "2017-08", "BNBUSDT": "2017-11", "LTCUSDT": "2017-12", "XRPUSDT": "2018-05",
               "ADAUSDT": "2018-04", "TRXUSDT": "2018-06", "LINKUSDT": "2019-01", "DOGEUSDT": "2019-07",
               "SOLUSDT": "2020-08"}
HINDSIGHT = ("TRXUSDT", "LINKUSDT", "DOGEUSDT", "SOLUSDT")
LATE_DAYS = 3  # bu kadar yeni gün henüz yayımlanmamış olabilir
MONTH_DELAY = 10  # aylık dosya ay bittikten günler sonra çıkar; o zamana kadar günlük dosyalar istenir
TIMEOUT = 60
WORKERS = 8
COLUMNS = ["open", "high", "low", "close", "volume"]


def is_crypto(symbol: str) -> bool:
    return symbol in FIRST_MONTH


def _get(url: str) -> bytes | None:
    """Dosyanın içeriği; arşivde yoksa None."""
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}),
                                    timeout=TIMEOUT) as response:  # noqa: S310 (sabit https adresi)
            return response.read()
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return None
        raise SourceError("binance") from error
    except OSError as error:
        raise SourceError("binance") from error


def parse(content: bytes) -> pd.DataFrame:
    """Arşiv dosyası (zip içinde başlıksız csv) → UTC zaman indeksli OHLCV. Hacim ana paranın adedidir (BTC)."""
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        table = pd.read_csv(archive.open(archive.namelist()[0]), header=None, usecols=range(6), dtype=str)
    table = table[table[0].str.isdigit()]  # bazı dosyalarda başlık satırı olabilir
    stamps = table[0].astype("int64")
    stamps = stamps.where(stamps < 10**14, stamps // 1000)  # 2025'ten beri mikrosaniye, öncesi milisaniye
    out = table[[1, 2, 3, 4, 5]].astype(float).set_axis(COLUMNS, axis=1)
    return out.set_axis(pd.DatetimeIndex(pd.to_datetime(stamps.to_numpy(), unit="ms", utc=True), name="date"))


def _files(symbol: str, interval: str, start: pd.Timestamp, end: pd.Timestamp, now: datetime) -> list[tuple[str, bool]]:
    """[start, end) günleri için istenecek dosyalar: (ad, henüz yayımlanmamış olabilir mi)."""
    today = pd.Timestamp(now.date())
    first, last = max(start, pd.Timestamp(FIRST_MONTH[symbol])), min(end, today) - pd.Timedelta(days=1)
    files = []
    for month in pd.period_range(first, last, freq="M") if first <= last else []:
        days = pd.date_range(max(first, month.start_time), min(last, month.end_time.normalize()))
        if len(days) > LATE_DAYS and today - month.end_time.normalize() > pd.Timedelta(days=MONTH_DELAY):
            files.append((f"monthly/klines/{symbol}/{interval}/{symbol}-{interval}-{month}.zip", False))
        else:
            files += [(f"daily/klines/{symbol}/{interval}/{symbol}-{interval}-{day:%Y-%m-%d}.zip",
                       today - day <= pd.Timedelta(days=LATE_DAYS)) for day in days]
    return files


def fetch(symbol: str, interval: str, start: str, end: str, now: datetime | None = None) -> pd.DataFrame:
    """`interval` ("1d", "1h") mumları, [start, end). Eski bir dosya arşivde yoksa hata: sessiz boşluk kalmasın."""
    first, last = pd.Timestamp(start), pd.Timestamp(end)
    files = _files(symbol, interval, first, last, now or datetime.now(UTC))
    with out_of_turn(), ThreadPoolExecutor(max_workers=WORKERS) as pool:
        contents = list(pool.map(lambda file: _get(f"{ARCHIVE}/{file[0]}"), files))
    if any(content is None and not late for content, (_, late) in zip(contents, files)):
        raise SourceError("binance")
    # Dosyalar gün sırasında: yayımlanmamış ilk günde kesilir. Sonraki gün alınsaydı aradaki boşluk bir daha dolmazdı.
    parts = [parse(content) for content in takewhile(lambda content: content is not None, contents)]
    if not parts:
        return pd.DataFrame(columns=COLUMNS, dtype=float, index=pd.DatetimeIndex([], tz="UTC", name="date"))
    table = pd.concat(parts).sort_index()
    table = table[~table.index.duplicated(keep="last")]
    return table[(table.index >= first.tz_localize("UTC")) & (table.index < last.tz_localize("UTC"))]


def fetch_daily(symbol: str, start: str, end: str) -> pd.DataFrame:
    """`load_prices` biçiminde günlük kaynak: saat dilimsiz UTC günü. Temettü ve bölünme yoktur: ham kapanış aynıdır."""
    table = fetch(symbol, "1d", start, end)
    return table.set_axis(table.index.tz_localize(None)).assign(raw_close=table["close"].to_numpy())


def fetch_hourly(symbol: str, since: pd.Timestamp | None = None) -> pd.DataFrame:
    """Saatlik mumlar; `since`: elde olan son mum (o gün yeniden istenir), None ise baştan."""
    start = "2000-01-01" if since is None else f"{since:%Y-%m-%d}"
    return fetch(symbol, "1h", start, f"{pd.Timestamp.now(tz='UTC') + pd.Timedelta(days=1):%Y-%m-%d}")
