"""Reel getiri (G-118): strateji ve al-tut sonucunun enflasyondan arındırılmış hâli.

Enflasyon serisi ölçüm para birimine göre seçilir (USD → ABD, TRY → Türkiye, EUR → Almanya, GBP → Birleşik Krallık
TÜFE'si; euro bölgesi yerine Almanya: DAX hisseleri ve kullanıcının yaşadığı ülke) ve **yayın tarihiyle**
hizalanır (`vela.data.macro.as_of`): her gün, o gün bilinen son endeks değeri kullanılır.

Reel getiri hesaplanmaz ve neden not düşülür:
- para birimi için seri tanımlı değilse ya da verisi henüz indirilmediyse;
- test, serinin ilk yayın gününden önce başlıyorsa;
- seri testin sonunu kapsamıyorsa. Son değeri ileri taşımak o günlerde enflasyonu sıfır saymak olur ve reel getiriyi
  olduğundan iyi gösterir; bu yüzden eksik veride hiç hesaplanmaz.
"""

from functools import lru_cache
from pathlib import Path

import pandas as pd

from vela.data import macro
from vela.metrics import finite_or_none

SERIES_BY_CURRENCY = {"USD": "cpi_us", "TRY": "tufe_tr", "EUR": "cpi_de", "GBP": "cpi_uk"}
# Aylık seri: son yayından sonra bir sonraki yayın en geç ~1,5 ay içinde gelir. Bundan eski veri "bitmiş" sayılır.
MAX_STALE_DAYS = 75


def inflation_between(start, end, currency: str) -> tuple[dict | None, str | None]:
    """İki gün arasındaki enflasyon: (bilgi, not). Bilgi: `series`, `title`, `last_period`, `inflation`.

    Her iki günde de **o gün yayımlanmış** son endeks değeri kullanılır. Hesaplanamazsa bilgi None, not nedenidir.
    """
    start, end = pd.Timestamp(start), pd.Timestamp(end)
    name = SERIES_BY_CURRENCY.get(currency)
    if name is None:
        return None, f"Reel getiri hesaplanmadı: {currency} için enflasyon serisi tanımlı değil."
    folder = macro.default_macro_dir()
    info, note = _series_inflation(start, end, name, folder, _file_version(folder / f"{name}.csv"),
                                   _file_version(folder / "seriler.csv"))
    return (None if info is None else dict(info)), note  # çağıran sonucu değiştirirse bellektekine dokunmasın


def _file_version(path: Path) -> tuple[int, int, int] | None:
    """Dosyanın sürümü: içerik değişince değişir; dosya yoksa None."""
    try:
        stat = path.stat()
    except OSError:
        return None
    return stat.st_mtime_ns, stat.st_size, stat.st_ino


@lru_cache(maxsize=256)
def _series_inflation(start: pd.Timestamp, end: pd.Timestamp, name: str, folder, series_version, catalog_version):
    """`inflation_between`'in hesabı. Aynı günler için, seri ve katalog dosyası değişmedikçe bellekten gelir (G-1291):
    atölye araması her adayda aynı dönemi sorar; eskisi her seferinde kataloğu ve bütün seri dosyalarını okuyordu.
    Son üç değer sadece bellek anahtarıdır; hata (ör. bozuk katalog) bellekte tutulmaz."""
    try:
        frame = macro.load_series(name)
    except KeyError:
        return None, "Reel getiri hesaplanmadı: enflasyon verisi henüz indirilmedi."
    except ValueError as exc:
        return None, f"Reel getiri hesaplanmadı: enflasyon dosyası okunamadı ({exc})."
    if frame.empty:
        return None, "Reel getiri hesaplanmadı: enflasyon verisi boş."
    first_published, last_published = frame["published"].min(), frame["published"].max()
    last_period = frame["period"].iloc[-1].date().isoformat()
    if start < first_published:
        return None, (f"Reel getiri hesaplanmadı: enflasyon verisi {first_published.date().isoformat()} tarihinde "
                      "başlıyor; test daha erken başlıyor.")
    if end > last_published + pd.Timedelta(days=MAX_STALE_DAYS):
        return None, (f"Reel getiri hesaplanmadı: enflasyon verisi {last_period} döneminde bitiyor; test "
                      f"{end.date().isoformat()} tarihine kadar sürüyor.")
    prices = macro.as_of(frame, pd.DatetimeIndex([start, end]))
    titles = {item["name"]: item["title"] for item in macro.list_series()}
    return {"series": name, "title": titles.get(name, name), "last_period": last_period,
            "inflation": finite_or_none(prices.iloc[1] / prices.iloc[0] - 1)}, None


def real_return(total_return: float | None, inflation: float | None) -> float | None:
    """Nominal toplam getiriyi dönem enflasyonundan arındırır: (1 + getiri) / (1 + enflasyon) − 1."""
    if total_return is None or inflation is None:
        return None
    return finite_or_none((1 + total_return) / (1 + inflation) - 1)


def real_summary(equity: pd.Series, benchmark: pd.Series, currency: str) -> tuple[dict | None, str | None]:
    """(özet, not). Özet: `series`, `title`, `inflation`, `total_return`, `benchmark_total_return`, `last_period`.

    Hesaplanamazsa özet None olur ve not nedenini söyler. `equity` ve `benchmark` aynı tarihlerde olmalı.
    """
    info, note = inflation_between(equity.index[0], equity.index[-1], currency)
    if info is None:
        return None, note
    return {**info,
            "total_return": real_return(finite_or_none(equity.iloc[-1] / equity.iloc[0] - 1), info["inflation"]),
            "benchmark_total_return": real_return(finite_or_none(benchmark.iloc[-1] / benchmark.iloc[0] - 1),
                                                  info["inflation"])}, None
