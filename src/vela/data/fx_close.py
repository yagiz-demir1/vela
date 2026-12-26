"""Yahoo'nun döviz kurlarında günün gerçek kapanışı (G-1596).

Yahoo Ağustos 2010'dan beri kurların günlük mumunda kapanışa günün **açılışını** yazar; en yüksek ve en düşük gerçektir.
Kapanışı okuyan her hesap kuru bir gün geç görüyordu (Brexit düşüşü 24.06.2016 yerine 27.06'da).

Ölçüm (26.12.2026, 31 kur): |kapanış − açılış| / (en yüksek − en düşük) ortancası Temmuz 2010'a kadar 0,4–0,5, Eylül
2010'dan sonra 0,01–0,03. Kurlar gün boyu işlem gördüğü için kapanış ertesi işlem gününün açılışıdır: 2010 öncesinde ikisi
arasında on binde 1–3 fark var; son iki yılın saatlik mumlarına göre ertesi açılışın hatası EURUSD'de ortanca on binde 2,5,
Yahoo'nun kapanışınınki on binde 23. ECB kurlarıyla karşılaştırma aynı sonucu 31 kurdan 30'unda verir (TWD orada yok).

Hafta sonu ve tatilden önceki günde de kapanış sonraki açılıştır (G-1750); mumun ucu onu kapsar. Piyasa kapalıyken işlem
olmadığı için kapanışta verilen karar o açılışta gerçekleşir ve sonraki günün getirisi oradan başlar. Önce bu değer günün
aralığına çekiliyordu: pazartesi aralığın üstünde açılınca cuma tam tepesinde kapanmış görünüyor, "kapanış = tepe" koşulu
pazartesinin yükselişini önceden söylüyordu. Aralıktan `SLIP`'ten çok taşan açılış ancak bir sonraki açılış da onu
doğrularsa alınır. Bu değer ancak sonraki açılışta bilinir: `market_close.close_time` cumayı pazar 23:59 Londra'da biter sayar.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pandas as pd

FAULTY_SINCE = pd.Timestamp("2010-08-01")
MAX_GAP = pd.Timedelta(days=5)  # sonraki açılış bundan uzaksa bu günün kapanışı sayılmaz (hafta sonu ve tatil sığar)
SLIP = 0.01  # sonraki açılış günün aralığından bundan çok taşıyorsa hatalı olabilir: aralığa çekilir (`true_closes`)
MAX_CLIPPED = 5  # tabloda aralığın dışında açılan bu kadardan çok tatil ertesi varsa kapanışlar eski düzeltmeyledir (G-1750)
ROUND_THE_CLOCK = "kesintisiz"  # tablo `attrs` anahtarı (`store.read_prices` yazar): açılış, dünkü kapanışın ta kendisidir
SAME = 0.1  # kapanışın açılıştan farkı günün aralığının bu kadarından azsa kapanış, açılışın kopyasıdır (günlerin %95–99'u)


def is_rate(symbol: str) -> bool:
    return symbol.endswith("=X")


def true_closes(symbol: str, raw: pd.DataFrame, now: datetime | None = None) -> pd.DataFrame:
    """Yahoo'nun ham tablosu (`Open` … `Adj Close`), kur ise kapanışları ertesi işlem gününün açılışıyla.

    Sonraki açılış yoksa: süren günün canlı fiyatı kalır; biten günün kapanışı açılışın kopyasıysa boş yazılır (gerçek
    kapanış ertesi gün gelir), değilse kalır. Sonraki açılış aralıktan `SLIP`'e kadar taşıyorsa mumun ucu onu kapsar; daha
    çok taşıyorsa aralığa çekilir. Tatil ve hafta sonu sıçraması gerçekten büyük olabilir: ondan sonraki açılış aralığın
    ucundan çok ona yakınsa olduğu gibi alınır. `raw` değişmez."""
    if not is_rate(symbol) or raw is None or raw.empty:
        return raw
    df = raw.copy()
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    days = pd.DatetimeIndex(df.index)
    days = (days.tz_localize(None) if days.tz else days).normalize()
    opens = df["Open"].astype(float)
    opens = opens.where(opens > 0)
    own = pd.Series(days, index=df.index)
    following = opens.bfill().shift(-1)
    distance = own.where(opens.notna()).bfill().shift(-1) - own
    known = following.notna() & (distance <= MAX_GAP)
    beyond = (following > df["High"] * (1 + SLIP)) | (following < df["Low"] * (1 - SLIP))
    inside = following.clip(df["Low"], df["High"])
    after = opens.dropna().shift(-1).reindex(df.index).bfill().shift(-1)  # sonraki açılıştan bir sonraki
    kept = (after / following - 1).abs() < (after / inside - 1).abs()
    long = distance > pd.Timedelta(days=1)
    shut = long & opens.shift(-1).notna()  # aradaki gün yoksa piyasa kapalıydı; açılışı boş gün kapalı sayılmaz
    following = following.mask((long & ~shut) | (beyond & ~(shut & kept)), inside)

    today = pd.Timestamp(now or datetime.now(UTC)).tz_convert("Europe/London").tz_localize(None).normalize()
    copied = (df["Close"] - df["Open"]).abs() <= SAME * (df["High"] - df["Low"])
    faulty = days >= FAULTY_SINCE
    replaced, unknown = faulty & known, faulty & ~known & copied & (days < today)
    for column in df.columns.intersection(["Close", "Adj Close"]):
        df[column] = df[column].astype(float).mask(replaced, following).mask(unknown)
    df["High"] = df["High"].mask(replaced, df[["High", "Close"]].max(axis=1))
    df["Low"] = df["Low"].mask(replaced, df[["Low", "Close"]].min(axis=1))
    return df


def clipped(symbol: str, prices: pd.DataFrame) -> bool:
    """Saklı kur tablosu, tatil öncesi kapanışı günün aralığına çeken eski düzeltmeyle mi yazılmış? Yeni düzeltmede mumun ucu
    sonraki açılışı kapsar; dışarıda ancak hatalı sayılan (`SLIP`'ten çok taşan) açılış kalır."""
    if not is_rate(symbol) or prices.empty:
        return False
    df = prices[prices.index >= FAULTY_SINCE]
    days = df.index.to_series()
    distance, following = days.shift(-1) - days, df["open"].shift(-1)
    outside = (following / df["high"] - 1).clip(lower=0) + (1 - following / df["low"]).clip(lower=0)
    held = (distance > pd.Timedelta(days=1)) & (distance <= MAX_GAP)
    return int((held & (outside > 1e-6) & (outside <= SLIP)).sum()) > MAX_CLIPPED
