"""BIST hisselerinin ikinci fiyat kaynağı İş Yatırım (G-990): eski günler ve yanlış ham kapanış.

Ölçüm (22.12.2026, 100 hisse): Yahoo'da 23 hissenin düzeltilmiş kapanışı 2004'e kadar sıfır ya da eksi; 2000–2009'da
hisselerin ortalama günlük getirisi BIST 100 ile 0,26–0,82 korelasyonlu (sonra 0,91–0,96). İş Yatırım'ın aynı
dönemdeki fiyatları endeksle 0,90–0,98 korelasyonlu; 2012'den sonra iki kaynağın oranı on binde bir içinde sabit.
Bu yüzden `CUTOVER`'dan önceki günler İş Yatırım'dan, sonrası Yahoo'dan alınır.

Akış (gece işi, `vela-veri`):
- `python -m vela.data.old_prices --dir gece`: `HISTORY_FILE`'da olmayan BIST hisselerini indirir. Eski günler değişmez;
  dosyadaki hisse `REFRESH_DAYS` günde bir yenilenir, gecede en çok `REFRESH_LIMIT` hisse. Son parçasının ham kapanışı
  yanlış çıkan hisse (yeni bedelli ya da bedelsiz) öne alınır ve `URGENT_DAYS` sonra yenilenir.
- `nightly`: Yahoo'dan gelen tabloyu olduğu gibi saklar (`fiyatlar.parquet`); veri paketi ve hizalı tablo `splice`
  uygulanmış fiyatlardan kurulur.

Birleştirme (`splice`): İş Yatırım'ın düzeltilmiş fiyatı, iki kaynağın `CUTOVER` sonrasındaki ortak günlerindeki
oranla (medyan) Yahoo'nun ölçeğine çevrilir; birleşme gününde yapay sıçrama olmaz. Ortak gün azsa ya da oran o günlerde
sabit değilse birleştirilmez (tablo aynen kalır). İş Yatırım açılış fiyatı vermez: açılış boş yazılır, okuyan
(`quality.clean_prices`) önceki günün kapanışını kullanır. Hacim = işlem tutarı / ağırlıklı ortalama fiyat,
o da ortak günlerdeki oranla Yahoo'nun ölçeğine çevrilir. Ham kapanış olduğu gibi kalır (o gün işlem gören fiyat).

Ham kapanış (`fix_raw`): Yahoo bazı bedelli ve bedelsizleri bölünme olarak bildirmez ya da fiyata hiç işlemez; ondan
önceki ham kapanış sabit bir katsayıyla yanlış çıkar (100 hissenin 18'inde; CCOLA 2024 öncesi 11 kat, HEKTS 2019 öncesi
0,06 kat). F/K ve piyasa değeri geçmişi ham kapanıştan hesaplanır. İki kaynağın oranı parça parça sabittir: her parçanın
medyanıyla düzeltilir. Günlük fark (yuvarlama) düzeltilmez.

Düzeltilmiş kapanış (`fix_close`, G-1067): Yahoo 2012'den sonra da bazı bedelsiz, bedelli ve temettüleri fiyata işlemez
ya da iki kez işler (100 hissenin 20'sinde bugüne kadarki kat %5'ten çok yanlış; FENER 0,09 kat görünüyordu, doğrusu 4,2).
İki kaynağın oranındaki kalıcı basamaklar kaldırılır. `BIG_STEP`'ten büyük basamakta o günün hareketi İş Yatırım'da daha
küçük olmalı; değilse Yahoo'nunki kalır (FENER 11.10.2018 bedellisi). Bölünme büyüklüğündeki
basamakta (`SPLIT_STEP` üstü) hacim de ters yönde ölçeklenir; küçüğü işlenmemiş temettüdür, hacme dokunmaz (G-2130).

Borsadan çıkmış hisseler (G-995): `symbols.DELISTED_BIST`'teki hissenin bütün geçmişi buradan gelir, Yahoo'ya sorulmaz.

Kurlar (G-991): Yahoo'da USDTRY ve EURTRY 2005-01-03'te, EURUSD ve GBPUSD 2003-12-01'de başlar; GBPTRY'nin eski günleri
eski liradır ve 2002–2004'te boştur. O günler Avrupa Merkez Bankası'nın günlük euro kurlarından (kaynak: ECB) çapraz
hesaplanır; TRY baştan yeni liradır. Değerler ölçeklenmez. ECB kuru öğleden sonra 14:15'te belirlenir, gün sonu değildir.
G-993: USDCHF, USDCAD (2003) ve AUDUSD (2006) de aynı yolla 2000'e uzar.

Hatalı kur günleri (`fix_rate`, G-993): Yahoo'nun kurlarında tek günlük yanlış kapanışlar var (EURUSD 2008-12-08: 1,27 →
1,49 → 1,29; gün ile ayı karışmış gibi). Ölçüm (22.12.2026, 10 kur): kapanışın, ECB'nin önceki, aynı ve sonraki gününün
aralığından uzaklığı gerçek kriz günlerinde en çok %4,7 (2021-12-27 TRY), hatalı 10 günde %5,4–%16,9. Bu aralığın
`RATE_LIMIT` dışındaki gün ECB'den alınır. Gün içi en yüksek/en düşük gerçekten uzağa gidebilir (2015-01-15 CHF %16):
onlar ancak `WICK_LIMIT` dışındaysa (GBPTRY 280,54) mumun gövdesine çekilir. Küçük hatalar (%2–3) gerçek hareketten
ayrılamadığı için kalır. G-1596: kapanış artık ertesi günün açılışıdır (`fx_close`), hatalı değer o günün açılışında da durur:
`RATE_LIMIT` dışındaki açılış boş yazılır, mumun ucu aralığa çekilir.
"""

from __future__ import annotations

import argparse
import hashlib
import http.client
import io
import json
import math
import sys
import time
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

from vela.data import parquet_file
from vela.data import symbols as catalog
from vela.data.atomic import atomic_write_with
from vela.data.fx_close import RULE, is_rate

HISTORY_FILE = "eski-fiyat.parquet"
URL = "https://www.isyatirim.com.tr/_layouts/15/Isyatirim.Website/Common/Data.aspx/HisseTekil"
START = pd.Timestamp("2000-01-01")
CUTOVER = pd.Timestamp("2012-01-01")
RATES_URL = ("https://data-api.ecb.europa.eu/service/data/EXR/D.{codes}.EUR.SP00.A?format=csvdata&detail=dataonly"
             "&startPeriod={start}")
RATES = {  # kur → (bölünen, bölen, Yahoo'nun güvenilir ilk günü; `START`: eski gün eklenmez); 1 euro karşılığı
    "USDTRY=X": ("TRY", "USD", pd.Timestamp("2005-01-03")),
    "EURTRY=X": ("TRY", None, pd.Timestamp("2005-01-03")),
    "GBPTRY=X": ("TRY", "GBP", pd.Timestamp("2005-01-03")),
    "EURUSD=X": ("USD", None, pd.Timestamp("2003-12-01")),
    "GBPUSD=X": ("USD", "GBP", pd.Timestamp("2003-12-01")),
    "USDCHF=X": ("CHF", "USD", pd.Timestamp("2003-12-01")),
    "USDCAD=X": ("CAD", "USD", pd.Timestamp("2003-12-01")),
    "AUDUSD=X": ("USD", "AUD", pd.Timestamp("2006-06-01")),
    "JPY=X": ("JPY", "USD", START),
    "USDCNY=X": ("CNY", "USD", START),
    # G-1511: sadece hatalı günler düzeltilir. ECB'de Tayvan doları yok.
    "HKD=X": ("HKD", "USD", START),
    "KRW=X": ("KRW", "USD", START),
    "INR=X": ("INR", "USD", START),
    "BRL=X": ("BRL", "USD", START),
    # G-1571: Yahoo'da tek günlük hatalar var (NOK 20.03.2020: 7,74 yerine ~11,4)
    "NZDUSD=X": ("USD", "NZD", START),
    "SEK=X": ("SEK", "USD", START),
    "NOK=X": ("NOK", "USD", START),
    "DKK=X": ("DKK", "USD", START),
    "MXN=X": ("MXN", "USD", START),
    "ZAR=X": ("ZAR", "USD", START),
    "PLN=X": ("PLN", "USD", START),
    "SGD=X": ("SGD", "USD", START),
    "EURJPY=X": ("JPY", None, START),
    "EURGBP=X": ("GBP", None, START),
    "EURCHF=X": ("CHF", None, START),
    "EURSEK=X": ("SEK", None, START),
    "EURNOK=X": ("NOK", None, START),
    "GBPJPY=X": ("JPY", "GBP", START),
    "AUDJPY=X": ("JPY", "AUD", START),
    "AUDNZD=X": ("NZD", "AUD", START),
}
# ECB'de 2000'den geç başlayabilir; serisi eksikse sadece kendi kurları düşer
OPTIONAL_CODES = {"HKD", "KRW", "INR", "BRL", "SEK", "NOK", "DKK", "MXN", "ZAR", "PLN", "SGD", "NZD"}
RATE_LIMIT, WICK_LIMIT = 0.05, 0.20  # kapanışın ve gün içi uçların ECB aralığından en çok uzaklığı
RATE_MAX_WRONG = 0.05  # hatalı gün seyrektir (ölçümde kur başına en çok 5 gün)
RATE_REFRESH_DAYS, RATE_MAX_AGE_DAYS = 7, 10  # yenileme aralığı; ECB'nin son günü bundan eskiyse cevap eksiktir
FIELDS = {"HGDG_KAPANIS": "close", "HGDG_MIN": "low", "HGDG_MAX": "high", "HGDG_AOF": "vwap",
          "HGDG_HACIM": "turnover", "HG_KAPANIS": "raw_close"}
COLUMNS = ["open", "high", "low", "close", "volume", "raw_close"]
MIN_COMMON = 60  # ölçek: `cutover`dan sonraki ilk bu kadar ortak gün (daha azı varsa birleştirilmez)
MAX_SPREAD = 0.05  # ortak günlerde oranın %10–%90 aralığı bundan genişse kaynaklar uyuşmuyor: birleştirilmez
ROUNDING = 0.5001e-4  # düzeltilmiş kapanış dört basamağa yuvarlı
RAW_STEP = 0.015  # ham kapanış oranı bu kadar değişince yeni parça başlar
RAW_WINDOW, RAW_MIN_DAYS = 21, 10  # oranın ortalanmış medyanı; daha kısa parça sonraki parçaya katılır
JUMP_DAYS = 45  # bu kadar takvim günü geriye bakılır
LIMIT_MOVE = 0.13  # BIST'in günlük sınırı %10: bundan büyük hareket büyük olasılıkla işlenmemiş bir bölünmedir
BIG_STEP = 0.08  # düzeltilmiş kapanışta bundan büyük basamak ancak günün hareketini küçültüyorsa kaldırılır
SPLIT_STEP = 1.15  # fiyattaki daha küçük basamak temettüdür (`share_counts.MIN_STEP`)
RAW_TOLERANCE = 0.02  # parçanın oranı 1'e bu kadar yakınsa ham kapanış doğru sayılır
REFRESH_DAYS, REFRESH_LIMIT, URGENT_DAYS = 60, 5, 7
SHORT_HISTORY_DAYS = 90  # yenileme saklanandan bu kadar geç başlıyorsa cevap eksiktir; saklanan kalır
TIMEOUT, TRIES, WORKERS, BUDGET_MINUTES = 90, 3, 6, 25

Fetch = Callable[[str], dict]


def precise_close(close: pd.Series, raw: pd.Series) -> pd.Series:
    """İş Yatırım'ın düzeltilmiş kapanışı dört basamağa yuvarlıdır; çok bölünmüş hissede (HEKTS 0,0022) bu günlük
    getiriyi yüzde birkaç bozar. Ham kapanış tamdır ve düzeltme çarpanı iki sermaye olayı arasında sabittir: yuvarlamanın
    izin verdiği aralıklar kesiştikçe aynı çarpan kullanılır, kesişmeyince yeni çarpan başlar."""
    known = (raw > 0) & (close > 0)
    prices = raw[known].to_numpy()
    lows = ((close[known] - ROUNDING) / raw[known]).to_numpy()
    highs = ((close[known] + ROUNDING) / raw[known]).to_numpy()
    factors, start, low, high = [], 0, float("-inf"), float("inf")
    for i in range(len(prices)):
        if max(low, lows[i]) > min(high, highs[i]):
            factors += [(low + high) / 2] * (i - start)
            start, low, high = i, lows[i], highs[i]
        else:
            low, high = max(low, lows[i]), min(high, highs[i])
    factors += [(low + high) / 2] * (len(prices) - start)
    result = close.copy()
    result[known] = prices * factors
    return result


def parse(payload: dict) -> pd.DataFrame:
    """İş Yatırım cevabı → tarih indeksli tablo (`COLUMNS`); kapanışı olmayan gün atılır, boş cevap boş tablodur."""
    if not isinstance(payload, dict) or not isinstance(payload.get("value") or [], list):
        raise ValueError("İş Yatırım cevabı beklenen biçimde değil")
    rows = pd.DataFrame(payload.get("value") or [])
    if rows.empty:
        return pd.DataFrame(columns=COLUMNS, index=pd.DatetimeIndex([]), dtype="float64")
    missing = [name for name in ["HGDG_TARIH", *FIELDS] if name not in rows.columns]
    if missing:
        raise ValueError(f"İş Yatırım cevabında alan eksik: {missing}")
    days = pd.to_datetime(rows["HGDG_TARIH"], format="%d-%m-%Y")
    data = rows[list(FIELDS)].apply(pd.to_numeric, errors="coerce").rename(columns=FIELDS)
    data.index = pd.DatetimeIndex(days)
    data["raw_close"] = data["raw_close"].where(data["raw_close"] > 0)
    data["open"] = float("nan")
    data["volume"] = (data["turnover"] / data["vwap"].where(data["vwap"] > 0)).fillna(0.0)
    data = data.loc[(data["close"] > 0) & (data.index.dayofweek < 5), COLUMNS].astype("float64")
    data.index.name = None
    data = data[~data.index.duplicated(keep="last")].sort_index()
    data["close"] = precise_close(data["close"], data["raw_close"])
    data["low"], data["high"] = data[["low", "close"]].min(axis=1), data[["high", "close"]].max(axis=1)
    return data


def splice(df: pd.DataFrame, old: pd.DataFrame | None, cutover: pd.Timestamp = CUTOVER,
           rescale: bool = True) -> pd.DataFrame:
    """`df` (Yahoo) + `old` (İş Yatırım ya da daha önce birleştirilmiş tablo): `cutover` öncesi `old`'dan, `df`'nin
    ölçeğinde. Birleştirilemiyorsa (`MIN_COMMON`, `MAX_SPREAD`) `df` aynen döner. `rescale=False` (kurlar): `old`
    olduğu gibi kullanılır; iki kaynak `MAX_SPREAD`'den çok ayrışıyorsa kullanılmaz."""
    if old is None or old.empty or df.empty or old.index[0] >= cutover:
        return df
    common = df.index[df.index >= cutover].intersection(old.index)
    ratio = df.loc[common, "close"] / old.loc[common, "close"]
    ratio = ratio[(ratio > 0) & (ratio < float("inf"))].iloc[:MIN_COMMON]  # birleşme günündeki ölçek
    if len(ratio) < MIN_COMMON or ratio.quantile(0.9) / ratio.quantile(0.1) - 1 > MAX_SPREAD:
        return df
    if not rescale and abs(ratio.median() - 1) > MAX_SPREAD:
        return df
    before = old[old.index < cutover].reindex(columns=COLUMNS).copy()
    if rescale:
        prices = ["open", "high", "low", "close"]
        before[prices] = before[prices] * float(ratio.median())
        shares = (df.loc[ratio.index, "volume"] / old.loc[ratio.index, "volume"].where(old["volume"] > 0)).median()
        if shares > 0:  # Yahoo'nun hacmi sadece bölünmeye, İş Yatırım'ınki temettüye göre de düzeltilmiş
            before["volume"] = before["volume"] * float(shares)
    joined = pd.concat([before[[c for c in COLUMNS if c in df.columns]], df[df.index >= cutover]])
    return joined[list(df.columns)]


def _pieces(ratio: pd.Series) -> list[int]:
    """Günlük oranın kalıcı olarak değiştiği yerler (parçaların ilk sırası)."""
    smooth = ratio.rolling(RAW_WINDOW, center=True, min_periods=1).median().to_numpy()
    starts = [0]
    for i, value in enumerate(smooth):
        if abs(value / smooth[starts[-1]] - 1) > RAW_STEP:
            if i - starts[-1] < RAW_MIN_DAYS:
                starts[-1] = i  # geçiş günleri sonraki parçanındır
                if len(starts) == 1:
                    starts = [0, i]
            else:
                starts.append(i)
    return starts


def raw_ratio(ratio: pd.Series) -> pd.Series:
    """Günlük oranı parça parça sabit seriye indirir (parçanın medyanı; 1'e yakınsa tam 1)."""
    starts = _pieces(ratio)
    result = pd.Series(1.0, index=ratio.index)
    for first, last in zip(starts, [*starts[1:], len(ratio)]):
        level = float(ratio.iloc[first:last].median())
        result.iloc[first:last] = level if abs(level - 1) > RAW_TOLERANCE else 1.0
    # Serinin sonuna birkaç gün kala olan olayı ortalanmış medyan göremez: kendi oranı doğru olan son günler doğrudur.
    tail = ratio.index[-(RAW_WINDOW // 2):]
    result.loc[tail] = result.loc[tail].where((ratio.loc[tail] - 1).abs() > RAW_TOLERANCE, 1.0)
    return result


def _raw_level(df: pd.DataFrame, old: pd.DataFrame) -> pd.Series | None:
    """Ortak günlerde ham kapanışın katsayı hatası (`raw_ratio`); ortak gün azsa None."""
    if "raw_close" not in df.columns:
        return None
    ratio = df["raw_close"] / old["raw_close"].where(old["raw_close"] > 0).reindex(df.index)
    ratio = ratio[(ratio > 0) & (ratio < float("inf"))]
    return raw_ratio(ratio) if len(ratio) >= MIN_COMMON else None


def fix_raw(df: pd.DataFrame, old: pd.DataFrame | None) -> pd.DataFrame:
    """`df`'nin ham kapanışındaki kalıcı katsayı hatasını `old`'a göre düzeltir; hata yoksa `df` aynen döner."""
    level = _raw_level(df, old) if old is not None and not old.empty else None
    if level is None or (level == 1.0).all():
        return df
    # Kaynakta olmayan gün komşu parçadandır; `old`'un son gününden sonrası düzeltilmez.
    level = level.reindex(df.index).ffill().bfill().where(df.index <= old.index[-1], 1.0)
    return df.assign(raw_close=df["raw_close"] / level)


def _close_level(df: pd.DataFrame, old: pd.DataFrame) -> pd.DataFrame | None:
    """`CUTOVER` sonrası ortak günlerde düzeltilmiş kapanışın, son günlere göre katsayı hatası (`price`) ve bunun yalnız
    bölünmelerden gelen payı (`volume`); hata yoksa None."""
    ratio = df["close"] / old["close"].where(old["close"] > 0).reindex(df.index)
    ratio = ratio[(ratio > 0) & (ratio < float("inf")) & (ratio.index >= CUTOVER)]
    if len(ratio) < MIN_COMMON:
        return None
    starts = _pieces(ratio)
    if len(ratio) - starts[-1] < RAW_MIN_DAYS and len(starts) > 1:
        starts.pop()  # son günlerdeki fark henüz kalıcı sayılmaz
    jump = ratio.map(math.log).diff().abs().to_numpy()  # basamak, oranın gerçekten sıçradığı gündedir (yakındaki en büyük)
    for k in range(1, len(starts)):
        first, last = max(starts[k - 1] + 1, starts[k] - RAW_MIN_DAYS), starts[k] + RAW_WINDOW // 2 + 1
        starts[k] = first + int(jump[first:last].argmax())
    levels = [float(ratio.iloc[first:last].median()) for first, last in zip(starts, [*starts[1:], len(ratio)])]
    result, level, splits = pd.DataFrame(1.0, index=ratio.index, columns=["price", "volume"]), 1.0, 1.0
    for i in range(len(starts) - 1, 0, -1):  # sondan başa: bugünkü ölçek Yahoo'nunki
        step, day = levels[i] / levels[i - 1], ratio.index[starts[i]]
        before = ratio.index[starts[i] - 1]
        move, other = (abs(math.log(t.at[day, "close"] / t.at[before, "close"])) for t in (df, old))
        if abs(step - 1) <= BIG_STEP or other < move:
            level = float(f"{level / step:.6g}")  # yuvarlı: yeni temettüde son basamaklar oynamaz, paketin eski yılları değişmez
            if max(step, 1 / step) > SPLIT_STEP:
                splits = float(f"{splits / step:.6g}")
        result.iloc[starts[i - 1]:starts[i]] = [level, splits]
    return None if (result["price"] == 1.0).all() else result


def fix_close(df: pd.DataFrame, old: pd.DataFrame | None) -> pd.DataFrame:
    """`df`'nin 2012 sonrası düzeltilmiş fiyatlarındaki eksik ya da fazla düzeltmeleri `old`'a göre onarır (G-1067)."""
    level = _close_level(df, old) if old is not None and not old.empty and not df.empty else None
    if level is None:
        return df
    level = level.reindex(df.index).bfill().ffill()
    prices = ["open", "high", "low", "close"]
    return df.assign(**{c: df[c] / level["price"] for c in prices}, volume=df["volume"] * level["volume"])


def fix_rate(df: pd.DataFrame, old: pd.DataFrame | None) -> pd.DataFrame:
    """`df`'nin (Yahoo kuru) ECB'den (`old`) `RATE_LIMIT`'ten çok ayrılan günlerini ECB'den alır, `WICK_LIMIT` dışındaki
    en yüksek/en düşüğü gövdeye çeker, `RATE_LIMIT` dışındaki açılışı boşaltır. Sonraki ECB günü henüz yoksa gün
    yargılanmaz. Hata yoksa ya da çok gün ayrılıyorsa (`RATE_MAX_WRONG`: kaynaklar uyuşmuyor) `df` aynen döner."""
    if old is None or old.empty or df.empty:
        return df
    known = old["close"].to_numpy()
    before = old.index.searchsorted(df.index, side="left") - 1  # önceki ECB günü
    after = old.index.searchsorted(df.index, side="right")  # sonraki ECB günü
    judged = (before >= 0) & (after < len(known))
    days = df.index[judged]
    band = pd.DataFrame({"before": known[before[judged]], "same": known[after[judged] - 1],
                         "after": known[after[judged]]}, index=days)
    low, high = band.min(axis=1), band.max(axis=1)
    rows = df.loc[days]
    wrong = (rows["close"] > high * (1 + RATE_LIMIT)) | (rows["close"] < low * (1 - RATE_LIMIT))
    body = rows[["open", "close"]]
    spike = ~wrong & (rows["high"] > high * (1 + WICK_LIMIT))
    dip = ~wrong & (rows["low"] < low * (1 - WICK_LIMIT))
    high_open = ~wrong & (rows["open"] > high * (1 + RATE_LIMIT))
    low_open = ~wrong & (rows["open"] < low * (1 - RATE_LIMIT))
    if not (wrong | spike | dip | high_open | low_open).any() or wrong.mean() > RATE_MAX_WRONG:
        return df
    fixed = df.copy()
    fixed.loc[days[spike], "high"] = body.max(axis=1)[spike]
    fixed.loc[days[dip], "low"] = body.min(axis=1)[dip]
    fixed.loc[days[high_open], "high"] = pd.concat([high, rows["close"]], axis=1).max(axis=1)[high_open]
    fixed.loc[days[low_open], "low"] = pd.concat([low, rows["close"]], axis=1).min(axis=1)[low_open]
    for column in fixed.columns.intersection(["high", "low", "close", "raw_close"]):
        fixed.loc[days[wrong], column] = band.loc[wrong, "same"]
    fixed.loc[days[wrong | high_open | low_open], "open"] = float("nan")
    return fixed


def _version(before: pd.DataFrame, after: pd.DataFrame, rate: bool = False) -> str:
    """Düzeltmenin sürümü: ikinci kaynaktan gelen günler ve ham kapanış katsayıları değişince değişir, yeni temettüde
    (düzeltilmiş fiyatlar yeniden ölçeklenir) değişmez. Program önbelleğini buna göre yeniler."""
    old_days = after.loc[after.index < CUTOVER, "raw_close"] if "raw_close" in after else pd.Series(dtype="float64")
    digest = hashlib.sha256(pd.util.hash_pandas_object(old_days.round(4)).to_numpy().tobytes())
    if "raw_close" in after:
        level = (before["raw_close"] / after["raw_close"].reindex(before.index))[before.index >= CUTOVER].round(2)
        steps = level[level != level.shift()].dropna()
        digest.update(pd.util.hash_pandas_object(steps).to_numpy().tobytes())
    if not rate and "close" in after:  # G-1067: düzeltilmiş kapanıştaki katsayılar (son güne göre)
        level = (before["close"] / after["close"].reindex(before.index))[before.index >= CUTOVER].dropna()
        if len(level):
            level = (level / level.iloc[-1]).round(3)
            steps = level[level != level.shift()]
            if len(steps) > 1:
                digest.update(pd.util.hash_pandas_object(steps).to_numpy().tobytes())
                volume = (after["volume"].reindex(before.index) / before["volume"].where(before["volume"] > 0)).reindex(level.index)
                kept = (level / (volume / volume.ffill().iloc[-1])).round(3).dropna()
                kept = kept[kept != kept.shift()]
                if len(kept) > 1:  # G-2130: temettü büyüklüğündeki düzeltme hacme dokunmaz; bu kurala geçen hisse yenilenir
                    digest.update(pd.util.hash_pandas_object(kept).to_numpy().tobytes())
    if rate:
        digest.update(RULE.encode())  # G-1750: kapanış kuralı değişince eski günü olmayan kur da yenilenir
        # sadece en yüksek/en düşüğü düzelen gün ham kapanıştan görülmez
        prices = ["high", "low", "close"]
        now = after[prices].reindex(before.index)
        changed = now[(now != before[prices]).any(axis=1) & now["close"].notna()]
        digest.update(pd.util.hash_pandas_object(changed.round(4)).to_numpy().tobytes())
    return digest.hexdigest()[:12]


def apply(prices: dict[str, pd.DataFrame], history: dict[str, pd.DataFrame]) -> tuple[dict[str, pd.DataFrame], dict[str, str]]:
    """(birleştirilmiş fiyatlar, değişen semboller → düzeltmenin sürümü); verilen sözlük değişmez."""
    result, done = dict(prices), {}
    for symbol, old in history.items():
        if catalog.is_delisted(symbol):
            result[symbol] = old
            done[symbol] = _version(old, old)
        elif symbol in prices:
            if symbol in RATES:
                joined = fix_rate(splice(prices[symbol], old, RATES[symbol][2], rescale=False), old)
            else:
                joined = splice(fix_close(fix_raw(prices[symbol], old), old), old)
            # G-1596: eski günü eklenmeyen kurun da sürümü yazılır; kapanışları değişince program önbelleğini yeniler
            if joined is not prices[symbol] or (symbol in RATES and RATES[symbol][2] == START):
                result[symbol] = joined
                done[symbol] = _version(prices[symbol], joined, symbol in RATES)
    for symbol, df in prices.items():  # G-1750: ECB serisi olmayan kurun da (TWD) sürümü yazılır
        if is_rate(symbol) and symbol not in RATES:
            done[symbol] = _version(df, df, rate=True)
    return result, done


def read(path: str | Path) -> dict[str, pd.DataFrame]:
    """`HISTORY_FILE` → {sembol: tablo}; dosya yoksa boş."""
    path = Path(path)
    if not path.is_file():
        return {}
    result = {}
    for symbol, part in parquet_file.read(path).groupby("symbol", sort=True):
        table = part.set_index("date")[COLUMNS].astype("float64").sort_index()
        table.index = pd.DatetimeIndex(table.index)
        table.index.name = None
        result[str(symbol)] = table
    return result


def read_checked(path: str | Path) -> dict[str, pd.Timestamp]:
    """Hisse → kaynağa son sorulduğu gün."""
    path = Path(path)
    if not path.is_file():
        return {}
    return parquet_file.read(path, columns=["symbol", "checked"]).groupby("symbol")["checked"].max().to_dict()


def write(path: str | Path, history: dict[str, pd.DataFrame], checked: dict[str, pd.Timestamp]) -> None:
    parts = [table.rename_axis("date").reset_index().assign(symbol=symbol, checked=checked[symbol])
             for symbol, table in sorted(history.items())]
    long = pd.concat(parts, ignore_index=True)[["symbol", "date", *COLUMNS, "checked"]]
    atomic_write_with(path, lambda temp: long.to_parquet(temp, index=False, compression="zstd"))


def _get(url: str) -> dict:
    from vela.data.fundamentals import ISYATIRIM_HEADERS

    with urllib.request.urlopen(urllib.request.Request(url, headers=ISYATIRIM_HEADERS), timeout=TIMEOUT) as response:
        return json.load(response)


def download(symbol: str, today: pd.Timestamp, get: Fetch = _get, pause: float = 3.0) -> pd.DataFrame:
    """Hissenin `START`–`today` arası günleri; `TRIES` denemede okunamazsa son hata yükselir."""
    query = urllib.parse.urlencode({"hisse": symbol.removesuffix(".IS"), "startdate": START.strftime("%d-%m-%Y"),
                                    "enddate": today.strftime("%d-%m-%Y")})
    for attempt in range(TRIES):
        try:
            return parse(get(f"{URL}?{query}"))
        except (OSError, http.client.HTTPException, ValueError):
            if attempt == TRIES - 1:
                raise
            time.sleep(pause)
    raise AssertionError("ulaşılmaz")


def _get_text(url: str) -> str:
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; vela/1.0)"})
    with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
        return response.read().decode("utf-8")


def download_rates(today: pd.Timestamp, get_text: Callable[[str], str] = _get_text) -> dict[str, pd.DataFrame]:
    """`RATES`'teki kurların `START`'tan bugüne günleri: ECB'nin euro kurlarından, tek istekte; açılış boş, hacim 0.
    `OPTIONAL_CODES`'tan serisi eksik olan sonuçta yoktur; ötekilerden biri eksikse ValueError."""
    codes = sorted({code for top, bottom, _ in RATES.values() for code in (top, bottom) if code})
    text = get_text(RATES_URL.format(codes="+".join(codes), start=START.strftime("%Y-%m-%d")))
    frame = pd.read_csv(io.StringIO(text), dtype=str)
    if not {"CURRENCY", "TIME_PERIOD", "OBS_VALUE"} <= set(frame.columns):
        raise ValueError("ECB çıktısında beklenen sütunlar yok")
    values = pd.to_numeric(frame["OBS_VALUE"], errors="coerce")
    days = pd.to_datetime(frame["TIME_PERIOD"])
    per_euro = {}
    for code in codes:
        mine = (frame["CURRENCY"] == code) & (values > 0) & (days >= START)
        series = pd.Series(values[mine].to_numpy(), index=pd.DatetimeIndex(days[mine])).sort_index()
        optional = code in OPTIONAL_CODES
        first = series.index[0] if optional and len(series) else START
        expected = 0.95 * len(pd.bdate_range(first, today))  # ECB yılda birkaç tatil günü kur yayımlamaz
        if (series.empty or len(series) < expected
                or (not optional and series.index[0] > pd.Timestamp("2000-01-20"))  # CNY 13 Ocak'ta başlar
                or series.index[-1] < today - pd.Timedelta(days=RATE_MAX_AGE_DAYS)):
            if optional:
                continue
            raise ValueError(f"ECB {code} serisi eksik ({len(series)} gün)")  # saklanan kurlar korunur
        per_euro[code] = series
    result = {}
    for symbol, (top, bottom, _) in RATES.items():
        if top not in per_euro or (bottom is not None and bottom not in per_euro):
            continue
        close = per_euro[top] if bottom is None else (per_euro[top] / per_euro[bottom]).dropna()
        close = close[close.index >= START].sort_index()
        table = pd.DataFrame({name: close for name in COLUMNS}).assign(open=float("nan"), volume=0.0)
        table.index.name = None
        result[symbol] = table
    return result


def _unjudged_jump(df: pd.DataFrame, old: pd.DataFrame, today: pd.Timestamp) -> bool:
    """G-1067: Yahoo'da son `JUMP_DAYS` günde sınırdan büyük hareket var, ikinci kaynakta aynı hareket yok ve saklanan
    geçmiş onu düzeltecek kadar gün (`RAW_MIN_DAYS`) taşımıyor: büyük olasılıkla işlenmemiş bir bölünme."""
    move = df["close"].where(df["close"] > 0).pct_change(fill_method=None)
    move = move[move.index >= today - pd.Timedelta(days=JUMP_DAYS)]
    seen = old["close"].where(old["close"] > 0).pct_change(fill_method=None)
    for day in move.index[move.abs() > LIMIT_MOVE]:
        same = day in seen.index and abs(float(seen[day]) - float(move[day])) < RAW_TOLERANCE
        if not same and int((old.index >= day).sum()) < RAW_MIN_DAYS:
            return True
    return False


def _due(history: dict[str, pd.DataFrame], checked: dict[str, pd.Timestamp], prices: dict[str, pd.DataFrame],
         today: pd.Timestamp) -> list[str]:
    """Yenilenecek hisseler: önce son günlerinin ham kapanışı hâlâ yanlış olanlar, sonra en uzun süredir sorulmayanlar."""
    due = []
    for symbol, old in history.items():
        if symbol in RATES or catalog.is_delisted(symbol):  # kurlar birlikte yenilenir (`update`); ötekinin geçmişi değişmez
            continue
        age = (today - checked[symbol]).days
        ask = age > URGENT_DAYS and symbol in prices
        level = _raw_level(prices[symbol], old) if ask else None
        urgent = (level is not None and level.iloc[-1] != 1.0) or (ask and _unjudged_jump(prices[symbol], old, today))
        if urgent or age > REFRESH_DAYS:
            due.append((not urgent, checked[symbol], symbol))
    return [symbol for *_, symbol in sorted(due)[:REFRESH_LIMIT]]


def update(out_dir: str | Path, symbols: Iterable[str], today: pd.Timestamp, get: Fetch = _get, pause: float = 3.0,
           clock: Callable[[], float] = time.monotonic, prices: dict[str, pd.DataFrame] | None = None,
           get_text: Callable[[str], str] = _get_text) -> dict:
    """Dosyada olmayan hisseleri ve kurları indirir, birkaç hisseyi yeniler (`_due`; `prices`: Yahoo'nun tabloları).

    Süre (`BUDGET_MINUTES`) dolunca kalanlar sonraki geceye kalır; indirilen saklanır. Yenilenemeyen hissenin eski
    kaydı durur.
    """
    path = Path(out_dir) / HISTORY_FILE
    symbols = sorted(set(symbols))
    history = {symbol: table for symbol, table in read(path).items() if symbol in symbols or symbol in RATES}
    checked = {symbol: day for symbol, day in read_checked(path).items() if symbol in history}
    due = _due(history, checked, prices or {}, today)
    wanted = [s for s in symbols if s not in history] + due
    stop = clock() + BUDGET_MINUTES * 60

    def one(symbol: str):
        if clock() > stop:
            return symbol, None, "süre doldu"
        try:
            table = download(symbol, today, get, pause)
        except (OSError, http.client.HTTPException, ValueError) as error:
            return symbol, None, f"{type(error).__name__}: {error}"
        if table.empty:
            return symbol, None, "kaynak boş döndü"
        if symbol in history and table.index[0] > history[symbol].index[0] + pd.Timedelta(days=SHORT_HISTORY_DAYS):
            return symbol, None, f"cevap eksik ({table.index[0]:%Y-%m-%d} başlıyor); saklanan korundu"
        return symbol, table, ""

    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        results = list(pool.map(one, wanted))
    added = {symbol: table for symbol, table, note in results if not note}
    failed = {symbol: note for symbol, _, note in results if note}
    if any(s not in checked or (today - checked[s]).days > RATE_REFRESH_DAYS for s in RATES
           if not OPTIONAL_CODES & set(RATES[s][:2])):  # eksik kalan ek kur her gece yeniden istetmez
        try:
            added |= download_rates(today, get_text)
        except (OSError, http.client.HTTPException, ValueError) as error:
            failed["kurlar"] = f"{type(error).__name__}: {error}"
    if added or due:  # sorulan ama yenilenemeyen hisse de sıranın sonuna geçer, ötekileri bekletmez
        checked |= {symbol: today for symbol in [*added, *due]}
        write(path, history | added, checked)
    return {"stored": len(history | added), "added": sorted(added), "failed": failed}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="BIST hisselerinin eski fiyatlarını İş Yatırım'dan tamamlar.")
    parser.add_argument("--dir", default="gece", help=f"{HISTORY_FILE} klasörü")
    args = parser.parse_args(argv)
    from vela.data import nightly
    from vela.data.symbols import load_symbols

    listed = load_symbols()  # endeksler (XU100…) Yahoo'da doğru: sadece hisseler
    stocks = set(listed.loc[(listed["asset_class"] == "hisse") & listed["symbol"].str.endswith(".IS"), "symbol"])
    prices = nightly.read_prices(Path(args.dir) / nightly.PRICES_FILE, raw=True)
    result = update(args.dir, stocks, pd.Timestamp.now(tz="UTC").tz_localize(None).normalize(),
                    prices={symbol: df for symbol, df in prices.items() if symbol in stocks})
    print(f"Eski fiyat: {result['stored']} sembol, indirilen {len(result['added'])}")
    for symbol, note in result["failed"].items():
        print(f"- {symbol}: {note}")
    return 0  # eksik hisse geceyi durdurmaz: Yahoo fiyatıyla kalır, sonraki gece yeniden denenir


if __name__ == "__main__":
    sys.exit(main())
