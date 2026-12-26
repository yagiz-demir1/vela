"""Hizalanmış veri tablosu: her iş günü için o gün bilinen değerler tek tabloda (gece veri hazırlama 2. parça, 08.12).

Nedensellik testleri ("petrol düştükten sonraki gün THY ne yaptı") bu tablodan okur. Satırlar pazartesi–cuma
günleridir; sütunlar:
- `close:<SEMBOL>`: o günün kapanışı; sembol o gün işlem görmediyse boş (NaN). Doldurma yapılmaz, böylece hangi
  günün gerçek işlem günü olduğu kaybolmaz; doldurulmuş seri için `asof_close`, getiri için `returns`.
- `faiz:…`, `enflasyon:…`, `reel:…`: `vela.data.external` serileri, o gün bilinen değer (yayın günü esas).
- `jeopolitik:gpr`, `jeopolitik:gpr_eylem`, `jeopolitik:gpr_tehdit`: jeopolitik risk endeksi (`vela.data.gpr`), **olay
  gününe** hizalı (gazete günü − 1). "O gün bilinen değer" değildir; sadece olay kütüphanesi kullanır (G-427).
- `jeopolitik:gdelt_<sınıf>_<kapsam>`: GDELT olay kayıtlarından günlük binde pay (`vela.data.gdelt`; protesto, tehdit,
  yaptırım, çatışma, yumuşama × dünya, Türkiye, Orta Doğu, Rusya–Ukrayna), olay gününe hizalı; sadece olay kütüphanesi
  kullanır (G-428).
- `jeopolitik:ucdp_can_kaybi_<kapsam>`: UCDP çatışma kayıtlarından günlük can kaybı (`vela.data.ucdp`; dünya, Orta
  Doğu, Rusya–Ukrayna), olay gününe hizalı ama **sonradan derlenmiş** (son aylar boş); sadece olay kütüphanesi
  kullanır (G-797).
- `jeopolitik:polecat_<sınıf>_<kapsam>`: POLECAT olay kayıtlarından günlük binde pay (`vela.data.polecat`; seçilmiş
  altı seri), olay gününe hizalı; kayıt 2018'de başlar, 2024 ortasında biter (sonrası boş); sadece olay kütüphanesi
  kullanır (G-801).
- `olay:<kod>`: ekonomik takvimdeki olayın açıklandığı ilk iş günü 1, diğer günler 0 (hafta sonu açıklanan olay
  pazartesiye düşer).
- `haber:<tür>` (G-782): o iş günü o türdeki Wikipedia olayı sayısı (olay kütüphanesinin `wikipedia`
  satırları; hafta sonu pazartesiye; G-1380: haber başlıkları girmez). Sadece `news` verilince ve `events.news_kinds` türleri için; olay
  gününe hizalı, sadece olay kütüphanesi kullanır. Gece işinin tablosunda yoktur (kütüphane o tablodan kurulur).
  G-804: kaydın bilmediği dönemlerin (`news_gaps`; G-1380: son Wikipedia gününden sonrası) günlerinde olay yoksa değer 0 değil boştur
  (NaN: o gün kayıt eksikti, "olay yok" bilinmiyor); olay varsa sayı kalır. `news_gap_days` bu günleri sayar.

Geleceğe bakmama kuralı: D satırındaki her değer D günü sonunda (UTC) biliniyordu. Ama piyasalar farklı saatlerde
kapanır: aynı gün ABD kapanışı BIST kapanışından sonradır; aynı gündeki ABD → BIST karşılaştırmasında en az bir gün
gecikme kullanılmalı. Tablonun D'ye kadarki satırları D'den sonraki veriden etkilenmez (testi var).
Tek istisna hatalı kapanışlardır (G-884, Yağız 19.12): bir kapanışın veri hatası olduğu ancak ertesi işlem günü
anlaşılır. `bad_days`: (1) bir günde ×3'ten büyük ya da ÷3'ten küçük sıçrayıp ertesi işlem günü ters yönde aynı ölçüde
geri dönen kapanış; (2) `CLUSTER_TRADED_DAYS` işlem günü içinde en az `CLUSTER_MIN` böyle sıçrama varsa (iki listeleme
karışmış, ör. LIN.DE 2007) ilk sıçrama gününden sonuncusuna kadar her gün. Bu günler tabloda boştur (getiri ve olay
ölçümüne girmez). Kalıcı tek sıçrama (ör. FNMA 08.09.2008 −%90) gerçek olabilir, kalır; veri karnesi
(G-882) onu "şüpheli gün" olarak gösterir. Tahvil getirileri (`YIELD_SYMBOLS`) hiç boşaltılmaz. Gerçek tabloda (19.12)
247 şüpheli günün 207'si bu kuralla gider; kalan 40'ı 31 serideki kalıcı sıçramalardır.

Bilinen sınırlar:
- Kapanışlar temettü ve bölünme **düzeltilmiş**tir: getiriler geleceğe bakmaz ama fiyat **düzeyi** sonradan değişir
  (2027'deki 2'ye 1 bölünme 2026 kapanışlarını yarıya indirir). "Kapanış 10 TL'nin altında" gibi düzey kuralları
  bu tabloyla geçmişte sınanmamalı; getiri ve oran kuralları güvenlidir.
- Enflasyon değerleri dosyadaki bugünkü (düzeltilmiş olabilecek) değerlerdir; ilk açıklanan değer saklanmaz.
  Yayın günü doğrudur, değerdeki küçük düzeltme farkı kalabilir.
- Hafta sonu tarihli kapanışlar (nadir) tabloya girmez; `weekend_closes` sayar.
"""

from __future__ import annotations

import os

import numpy as np
import pandas as pd

from vela.data import external, gdelt, gpr, parquet_file, polecat, ucdp
from vela.data.quality import SUSPICIOUS_RATIO

PANEL_FILE = "hizali.parquet"
START = "2000-01-03"
CLUSTER_TRADED_DAYS = 60  # G-884: bu kadar işlem günü içinde
CLUSTER_MIN = 3  # en az bu kadar ×3 sıçrama: aradaki dönem bozuk veri
YIELD_SYMBOLS = ("^IRX", "^FVX", "^TNX", "^TYX")  # sıfıra yakın getiride oran anlamsız
MAX_FILL_DAYS = 5  # `asof_close`: işlem görmeyen en çok 5 iş günü (tatil) son kapanışla doldurulur


def _business_days(prices: dict[str, pd.DataFrame], start) -> pd.DatetimeIndex:
    lasts = [df.index.max() for df in prices.values() if not df.empty]
    if not lasts:
        return pd.DatetimeIndex([])
    return pd.bdate_range(pd.Timestamp(start), max(lasts))


def bad_days(close: pd.Series) -> pd.DatetimeIndex:
    """G-884: hatalı sayılan kapanış günleri (modül belgesindeki kural). Kapanışı boş ya da sıfır/negatif günler atlanır."""
    traded = close.dropna()
    traded = traded[traded > 0]
    if len(traded) < 2:
        return pd.DatetimeIndex([])
    ratio = (traded / traded.shift(1)).to_numpy()
    jump = (ratio > SUSPICIOUS_RATIO) | (ratio < 1 / SUSPICIOUS_RATIO)
    bad = np.zeros(len(traded), dtype=bool)
    for i in np.flatnonzero(jump[:-1]):
        if jump[i + 1] and (ratio[i] > 1) != (ratio[i + 1] > 1):
            bad[i] = True  # sıçrayıp ertesi gün geri dönen tek kapanış
    where = np.flatnonzero(jump)
    for k in range(len(where) - CLUSTER_MIN + 1):
        if where[k + CLUSTER_MIN - 1] - where[k] <= CLUSTER_TRADED_DAYS:
            bad[where[k]:where[k + CLUSTER_MIN - 1] + 1] = True
    return traded.index[bad]


def _calendar_flags(rows: list[dict], days: pd.DatetimeIndex) -> dict[str, np.ndarray]:
    flags: dict[str, np.ndarray] = {}
    if len(days) == 0:
        return flags
    day_values = days.to_numpy(dtype="datetime64[ns]")
    for row in rows:
        event, date = row.get("event", ""), row.get("date", "")
        if not event or not date:
            continue
        day = np.datetime64(pd.Timestamp(date).normalize())
        column = flags.setdefault(f"olay:{event}", np.zeros(len(days)))
        if day < day_values[0]:  # tablodan önceki olay ilk satıra düşmez
            continue
        pos = np.searchsorted(day_values, day, side="left")
        if pos < len(days):
            column[pos] = 1.0
    return flags


def build(prices: dict[str, pd.DataFrame], *, calendar_rows: list[dict] | None = None, start=START,
          rates_dir: str | os.PathLike | None = None, macro_dir: str | os.PathLike | None = None,
          geo_dir: str | os.PathLike | None = None, news: pd.DataFrame | None = None,
          news_gaps: list[tuple[str, str]] | None = None) -> pd.DataFrame:
    """Fiyatlar (`nightly.read_prices`), dış seriler ve takvimden hizalanmış tablo. `news`: olay kütüphanesinin haber
    ve Wikipedia satırları (`date`, `type`; G-782) → `haber:<tür>` sütunları; `news_gaps`: (başlangıç, bitiş) UTC
    zamanları, haber kaydının eksik olduğu dönemler (G-804)."""
    days = _business_days(prices, start)
    columns: dict[str, np.ndarray] = {}
    for symbol in sorted(prices):
        df = prices[symbol]
        close = df["close"]
        if symbol not in YIELD_SYMBOLS:
            close = close.mask(close.index.isin(bad_days(close)))  # G-884: hatalı kapanış boş
        columns[f"close:{symbol}"] = close.reindex(days).to_numpy(dtype="float64")
    for item in external.available():
        columns[item["name"]] = external.on_bars(item["name"], days, rates_dir=rates_dir,
                                                 macro_dir=macro_dir).to_numpy()
    # G-426: BoE ve BoJ faizi de tabloda (olay kütüphanesi için). G-743: tablodaki faiz sütunları eski kararlarla
    # uzar (`veri/faiz/gecmis`); grafik göstergesi, reel faiz ve nakit getirisi ana dosyadan okumaya devam eder.
    for currency in (*external.RATE_TITLES, *external.PANEL_RATES):
        columns[f"faiz:{currency}"] = external.policy_rate(currency, days, rates_dir, history=True).to_numpy()
    for name, values in gpr.on_event_days(days, geo_dir).items():  # G-427: olay gününe hizalı (o gün bilinen değil)
        columns[name] = values.to_numpy()
    for name, values in gdelt.on_event_days(days, geo_dir).items():  # G-428: GDELT olay payları, olay gününe hizalı
        columns[name] = values.to_numpy()
    for name, values in ucdp.on_event_days(days, geo_dir).items():  # G-797: UCDP günlük can kaybı, olay gününe hizalı
        columns[name] = values.to_numpy()
    for name, values in polecat.on_event_days(days, geo_dir).items():  # G-801: POLECAT olay payları (2018 … 2024 ortası)
        columns[name] = values.to_numpy()
    columns.update(_calendar_flags(calendar_rows or [], days))
    columns.update(_news_counts(news, days, news_gaps))
    panel = pd.DataFrame(columns, index=days)
    panel.index.name = "date"
    return panel


def _gap_mask(gaps: list[tuple[str, str]] | None, days: pd.DatetimeIndex) -> np.ndarray:
    """Boşluk dönemlerinin değdiği iş günleri (başlangıç gününden bitiş gününe, UTC; G-804). Okunamayan satır atlanır."""
    mask = np.zeros(len(days), dtype=bool)
    for start, end in gaps or []:
        first = pd.to_datetime(start, errors="coerce", utc=True)
        last = pd.to_datetime(end, errors="coerce", utc=True)
        if pd.isna(first) or pd.isna(last):
            continue
        mask |= (days >= first.tz_localize(None).normalize()) & (days <= last.tz_localize(None).normalize())
    return mask


def news_gap_days(panel: pd.DataFrame) -> int:
    """Haber sütunlarından en az biri boş (boşluk günü, G-804) olan iş günü sayısı."""
    columns = [c for c in panel.columns if c.startswith("haber:")]
    return int(panel[columns].isna().any(axis=1).sum()) if columns else 0


def _news_counts(news: pd.DataFrame | None, days: pd.DatetimeIndex,
                 gaps: list[tuple[str, str]] | None = None) -> dict[str, np.ndarray]:
    """`haber:<tür>` → iş günü başına olay sayısı (G-782). Hafta sonu tarihli olay pazartesiye yazılır. Boşluk gününde
    olay yoksa değer NaN'dır (G-804)."""
    if news is None or news.empty or len(days) == 0:
        return {}
    from vela.causal import events  # döngüsel içe aktarmayı önler (events tablo modülünü kullanır)

    known = events.news_kinds()
    part = news[news["type"].isin(list(known))]
    day = pd.to_datetime(part["date"], errors="coerce").dt.normalize()
    day = day + pd.to_timedelta(day.dt.dayofweek.map({5: 2, 6: 1}).fillna(0), unit="D")
    counts = pd.crosstab(day, part["type"]) if len(part) else pd.DataFrame()
    gap = _gap_mask(gaps, days)
    out = {}
    for kind in sorted(counts.columns):
        values = counts[kind].reindex(days, fill_value=0).to_numpy(dtype="float64")
        values[gap & (values == 0)] = np.nan
        out[f"{events.NEWS_COLUMN}{kind}"] = values
    return out


def weekend_closes(prices: dict[str, pd.DataFrame]) -> int:
    """Cumartesi ya da pazar tarihli kapanış sayısı (tabloya girmezler)."""
    return int(sum((df.index.dayofweek >= 5).sum() for df in prices.values()))


def asof_close(panel: pd.DataFrame, symbol: str, max_fill: int = MAX_FILL_DAYS) -> pd.Series:
    """Her gün o güne kadarki son kapanış; en çok `max_fill` iş günü ileri taşınır (sonrası boş)."""
    return panel[f"close:{symbol}"].ffill(limit=max_fill)


def returns(panel: pd.DataFrame, symbol: str) -> pd.Series:
    """Getiri: bir işlem gününden sonrakine; sadece işlem günlerinde değer var (doldurulmuş günler sıfır sayılmaz)."""
    close = panel[f"close:{symbol}"]
    traded = close.dropna()
    return (traded / traded.shift(1) - 1).reindex(close.index)


def write(panel: pd.DataFrame, path: str | os.PathLike) -> None:
    from vela.data.atomic import atomic_write_with

    atomic_write_with(path, lambda temp: panel.to_parquet(temp, compression="zstd"))


def read(path: str | os.PathLike) -> pd.DataFrame:
    return parquet_file.read(path)
