"""BIST hisselerinin eski fiyatları İş Yatırım'dan (G-960): Yahoo'nun eski BIST fiyatları bozuk.

Ölçüm (22.12.2026, 100 hisse): Yahoo'da 23 hissenin düzeltilmiş kapanışı 2004'e kadar sıfır ya da eksi; 2000–2009'da
hisselerin ortalama günlük getirisi BIST 100 ile 0,26–0,82 korelasyonlu (sonra 0,91–0,96). İş Yatırım'ın aynı
dönemdeki fiyatları endeksle 0,90–0,98 korelasyonlu; 2012'den sonra iki kaynağın oranı on binde bir içinde sabit.
Bu yüzden `CUTOVER`'dan önceki günler İş Yatırım'dan, sonrası Yahoo'dan alınır.

Akış (gece işi, `vela-veri`):
- `python -m vela.data.old_prices --dir gece`: `HISTORY_FILE`'da olmayan BIST hisselerini indirir. Geçmiş değişmez:
  dosyadaki hisse yeniden istenmez.
- `nightly`: Yahoo'dan gelen tabloyu olduğu gibi saklar (`fiyatlar.parquet`); veri paketi ve hizalı tablo `splice`
  uygulanmış fiyatlardan kurulur.

Birleştirme (`splice`): İş Yatırım'ın düzeltilmiş fiyatı, iki kaynağın `CUTOVER` sonrasındaki ortak günlerindeki
oranla (medyan) Yahoo'nun ölçeğine çevrilir; birleşme gününde yapay sıçrama olmaz. Ortak gün azsa ya da oran o günlerde
sabit değilse birleştirilmez (tablo aynen kalır). İş Yatırım açılış fiyatı vermez: açılış boş yazılır, okuyan
(`quality.clean_prices`) önceki günün kapanışını kullanır. Hacim = işlem tutarı / ağırlıklı ortalama fiyat,
o da ortak günlerdeki oranla Yahoo'nun ölçeğine çevrilir. Ham kapanış olduğu gibi kalır (o gün işlem gören fiyat).
"""

from __future__ import annotations

import argparse
import http.client
import json
import sys
import time
import urllib.parse
import urllib.request
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

from vela.data.atomic import atomic_write_with

HISTORY_FILE = "eski-fiyat.parquet"
URL = "https://www.isyatirim.com.tr/_layouts/15/Isyatirim.Website/Common/Data.aspx/HisseTekil"
START, END = pd.Timestamp("2000-01-01"), pd.Timestamp("2012-12-31")  # CUTOVER'dan sonraki yıl ölçek için
CUTOVER = pd.Timestamp("2012-01-01")
FIELDS = {"HGDG_KAPANIS": "close", "HGDG_MIN": "low", "HGDG_MAX": "high", "HGDG_AOF": "vwap",
          "HGDG_HACIM": "turnover", "HG_KAPANIS": "raw_close"}
COLUMNS = ["open", "high", "low", "close", "volume", "raw_close"]
MIN_COMMON = 60  # ölçek: `cutover`dan sonraki ilk bu kadar ortak gün (daha azı varsa birleştirilmez)
MAX_SPREAD = 0.05  # ortak günlerde oranın %10–%90 aralığı bundan genişse kaynaklar uyuşmuyor: birleştirilmez
TIMEOUT, TRIES, WORKERS, BUDGET_MINUTES = 90, 3, 6, 25

Fetch = Callable[[str], dict]


def parse(payload: dict) -> pd.DataFrame:
    """İş Yatırım cevabı → tarih indeksli tablo (`COLUMNS`); kapanışı olmayan gün atılır, boş cevap boş tablodur."""
    rows = pd.DataFrame(payload.get("value") or [])
    if rows.empty:
        return pd.DataFrame(columns=COLUMNS, index=pd.DatetimeIndex([]), dtype="float64")
    missing = [name for name in ["HGDG_TARIH", *FIELDS] if name not in rows.columns]
    if missing:
        raise ValueError(f"İş Yatırım cevabında alan eksik: {missing}")
    days = pd.to_datetime(rows["HGDG_TARIH"], format="%d-%m-%Y")
    data = rows[list(FIELDS)].apply(pd.to_numeric, errors="coerce").rename(columns=FIELDS)
    data.index = pd.DatetimeIndex(days)
    data["open"] = float("nan")
    data["volume"] = (data["turnover"] / data["vwap"].where(data["vwap"] > 0)).fillna(0.0)
    data = data.loc[(data["close"] > 0) & (data.index.dayofweek < 5), COLUMNS].astype("float64")
    data.index.name = None
    return data[~data.index.duplicated(keep="last")].sort_index()


def splice(df: pd.DataFrame, old: pd.DataFrame | None, cutover: pd.Timestamp = CUTOVER) -> pd.DataFrame:
    """`df` (Yahoo) + `old` (İş Yatırım ya da daha önce birleştirilmiş tablo): `cutover` öncesi `old`'dan, `df`'nin
    ölçeğinde. Birleştirilemiyorsa (`MIN_COMMON`, `MAX_SPREAD`) `df` aynen döner."""
    if old is None or old.empty or df.empty or old.index[0] >= cutover:
        return df
    common = df.index[df.index >= cutover].intersection(old.index)
    ratio = (df.loc[common, "close"] / old.loc[common, "close"]).iloc[:MIN_COMMON]  # birleşme günündeki ölçek
    ratio = ratio[(ratio > 0) & (ratio < float("inf"))]
    if len(ratio) < MIN_COMMON or ratio.quantile(0.9) / ratio.quantile(0.1) - 1 > MAX_SPREAD:
        return df
    before = old[old.index < cutover].reindex(columns=COLUMNS).copy()
    prices = ["open", "high", "low", "close"]
    before[prices] = before[prices] * float(ratio.median())
    shares = (df.loc[ratio.index, "volume"] / old.loc[ratio.index, "volume"].where(old["volume"] > 0)).median()
    if shares > 0:  # Yahoo'nun hacmi sadece bölünmeye, İş Yatırım'ınki temettüye göre de düzeltilmiş
        before["volume"] = before["volume"] * float(shares)
    joined = pd.concat([before[[c for c in COLUMNS if c in df.columns]], df[df.index >= cutover]])
    return joined[list(df.columns)]


def apply(prices: dict[str, pd.DataFrame], history: dict[str, pd.DataFrame]) -> tuple[dict[str, pd.DataFrame], list[str]]:
    """(birleştirilmiş fiyatlar, birleştirilen semboller); verilen sözlük değişmez."""
    result, done = dict(prices), []
    for symbol, old in history.items():
        if symbol in prices:
            joined = splice(prices[symbol], old)
            if joined is not prices[symbol]:
                result[symbol] = joined
                done.append(symbol)
    return result, sorted(done)


def read(path: str | Path) -> dict[str, pd.DataFrame]:
    """`HISTORY_FILE` → {sembol: tablo}; dosya yoksa boş."""
    path = Path(path)
    if not path.is_file():
        return {}
    result = {}
    for symbol, part in pd.read_parquet(path).groupby("symbol", sort=True):
        table = part.set_index("date")[COLUMNS].astype("float64").sort_index()
        table.index = pd.DatetimeIndex(table.index)
        table.index.name = None
        result[str(symbol)] = table
    return result


def write(path: str | Path, history: dict[str, pd.DataFrame]) -> None:
    parts = [table.rename_axis("date").reset_index().assign(symbol=symbol) for symbol, table in sorted(history.items())]
    long = pd.concat(parts, ignore_index=True)[["symbol", "date", *COLUMNS]]
    atomic_write_with(path, lambda temp: long.to_parquet(temp, index=False, compression="zstd"))


def _get(url: str) -> dict:
    from vela.data.fundamentals import ISYATIRIM_HEADERS

    with urllib.request.urlopen(urllib.request.Request(url, headers=ISYATIRIM_HEADERS), timeout=TIMEOUT) as response:
        return json.load(response)


def download(symbol: str, get: Fetch = _get, pause: float = 3.0) -> pd.DataFrame:
    """Hissenin `START`–`END` arası günleri; `TRIES` denemede okunamazsa son hata yükselir."""
    query = urllib.parse.urlencode({"hisse": symbol.removesuffix(".IS"), "startdate": START.strftime("%d-%m-%Y"),
                                    "enddate": END.strftime("%d-%m-%Y")})
    for attempt in range(TRIES):
        try:
            return parse(get(f"{URL}?{query}"))
        except (OSError, http.client.HTTPException, ValueError):
            if attempt == TRIES - 1:
                raise
            time.sleep(pause)
    raise AssertionError("ulaşılmaz")


def update(out_dir: str | Path, first_days: dict[str, pd.Timestamp], get: Fetch = _get, pause: float = 3.0,
           clock: Callable[[], float] = time.monotonic) -> dict:
    """Dosyada olmayan BIST hisselerini indirip ekler. `first_days`: hisse → Yahoo'daki ilk gün.

    `END`'den sonra başlayan hissede ortak gün olamaz: istenmez. Süre (`BUDGET_MINUTES`) dolunca kalanlar sonraki
    geceye kalır; indirilen saklanır.
    """
    path = Path(out_dir) / HISTORY_FILE
    history = read(path)
    wanted = sorted(s for s, day in first_days.items() if s not in history and day <= END)
    stop = clock() + BUDGET_MINUTES * 60

    def one(symbol: str):
        if clock() > stop:
            return symbol, None, "süre doldu"
        try:
            table = download(symbol, get, pause)
        except (OSError, http.client.HTTPException, ValueError) as error:
            return symbol, None, f"{type(error).__name__}: {error}"
        return symbol, table, "" if len(table) else "kaynak boş döndü"

    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        results = list(pool.map(one, wanted))
    added = {symbol: table for symbol, table, note in results if not note}
    if added:
        write(path, history | added)
    return {"stored": len(history) + len(added), "added": sorted(added),
            "failed": {symbol: note for symbol, _, note in results if note}}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="BIST hisselerinin eski fiyatlarını İş Yatırım'dan tamamlar.")
    parser.add_argument("--dir", default="gece", help=f"fiyatlar.parquet ve {HISTORY_FILE} klasörü")
    args = parser.parse_args(argv)
    from vela.data import nightly
    from vela.data.symbols import load_symbols

    listed = load_symbols()  # endeksler (XU100…) Yahoo'da doğru: sadece hisseler
    stocks = set(listed.loc[(listed["asset_class"] == "hisse") & listed["symbol"].str.endswith(".IS"), "symbol"])
    prices = nightly.read_prices(Path(args.dir) / nightly.PRICES_FILE)
    first = {symbol: df.index[0] for symbol, df in prices.items() if symbol in stocks and len(df)}
    result = update(args.dir, first)
    print(f"Eski fiyat: {result['stored']} hisse, yeni {len(result['added'])}")
    for symbol, note in result["failed"].items():
        print(f"- {symbol}: {note}")
    return 0  # eksik hisse geceyi durdurmaz: Yahoo fiyatıyla kalır, sonraki gece yeniden denenir


if __name__ == "__main__":
    sys.exit(main())
