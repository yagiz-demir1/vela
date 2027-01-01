"""Günlük dış seriler: devlet tahvili getirileri (ABD, Almanya, Euro bölgesi, Japonya) ve petrol spot fiyatı (G-1473).

Kullanım: `python -m vela.data.daily_series` (GitHub iş akışı çalıştırır; internete çıkar). Dosyalar
`veri/makro/gunluk/<ad>.csv` (`date,value`). Kaynaklar resmî, anahtarsız ve yeniden dağıtımı serbesttir:
- `ecb`: Avrupa Merkez Bankası, AAA notlu euro bölgesi devlet tahvili eğrisi (kaynak belirtilir, değer değiştirilmez).
  Sıfır kuponlu getiridir, sürekli bileşik yazılır.
- `fed`: ABD Merkez Bankası Kurulu, H.15 (sabit vadeli Hazine getirileri). FRED kullanılmadı: şartları saklamayı yasaklıyor.
- `bundesbank`: Almanya Merkez Bankası, federal tahvil eğrisinden yıllık kuponlu getiri (G-1804; kaynak belirtilir, değer
  değiştirilmez).
- `mof`: Japonya Maliye Bakanlığı, sabit vadeli JGB getirisi, 15:00 fiyatları (G-1804; PDL 1.0). Biten aylar ve içinde
  bulunulan ay ayrı dosyalardadır.
- `eia`: ABD Enerji Bilgi İdaresi, spot petrol. Spot fiyattır, bu fiyattan alım satım yapılamaz.
Programda günün değeri ertesi günden itibaren bilinir sayılır (`external.on_bars`): getiri ve fiyat gün sonunda oluşur.
"""

from __future__ import annotations

import csv
import html
import io
import os
import re
import sys
from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import pandas as pd

from vela.data import download, macro
from vela.data.atomic import atomic_write_text

FOLDER = "gunluk"
HEADERS = {"User-Agent": "vela/1.0 (+https://github.com/yagiz-demir1/vela)", "Accept": "text/csv, text/html"}
ECB_URL = ("https://data-api.ecb.europa.eu/service/data/YC/B.U2.EUR.4F.G_N_A.SV_C_YM.{key}"
           "?format=csvdata&detail=dataonly")
FED_URL = ("https://www.federalreserve.gov/datadownload/Output.aspx?rel=H15&series=bf17364827e38702b42a58cf8eaa3f78"
           "&lastobs=&from=&to=&filetype=csv&label=include&layout=seriescolumn&type=package")
BUNDESBANK_URL = "https://api.statistiken.bundesbank.de/rest/data/BBSIS/{key}?format=csv&lang=en"
BUNDESBANK_KEY = "D.I.ZAR.ZI.EUR.S1311.B.A604.R{years:02d}XX.R.A.A._Z._Z.A"
MOF_FOLDER = "https://www.mof.go.jp/english/policy/jgbs/reference/interest_rate/"
MOF_URL = f"{MOF_FOLDER}historical/jgbcme_all.csv {MOF_FOLDER}jgbcme.csv"  # iki dosya: metinleri art arda okunur
EIA_URL = "https://www.eia.gov/dnav/pet/hist/LeafHandler.ashx?n=PET&s={key}&f=D"
YIELD_BOUNDS = (-5.0, 25.0)
OIL_BOUNDS = (-50.0, 500.0)  # WTI 20.04.2020'de −36,98 $ idi


def _series(rows: list[tuple[str, str]], source: str) -> pd.Series:
    """(gün, değer) metinlerinden sıralı seri; sayı olmayan satırlar (tatil: boş, "ND") atlanır."""
    known = []
    for day, text in rows:
        try:
            known.append((day, float(text)))  # pd.to_numeric son haneyi kaydırabilir
        except (TypeError, ValueError):
            continue
    if not known:
        raise ValueError(f"{source} çıktısında değer yok ya da biçimi beklenenden farklı")
    values = pd.Series([value for _, value in known], index=pd.to_datetime([day for day, _ in known], format="%Y-%m-%d"))
    values = values[values.notna()].sort_index()
    if values.index.has_duplicates:
        raise ValueError(f"{source} çıktısında aynı gün iki kez var")
    return values


def parse_ecb(text: str, key: str) -> pd.Series:
    rows = list(csv.DictReader(io.StringIO(text)))
    if not rows or not {"KEY", "TIME_PERIOD", "OBS_VALUE"} <= rows[0].keys():
        raise ValueError("ECB çıktısı beklenen biçimde değil")
    if any(not (row["KEY"] or "").endswith(f".{key}") for row in rows):
        raise ValueError(f"ECB çıktısında istenen dışında seri var (beklenen {key})")
    return _series([(row["TIME_PERIOD"], row["OBS_VALUE"]) for row in rows], "ECB")


def parse_fed(text: str, key: str) -> pd.Series:
    rows = list(csv.reader(io.StringIO(text)))
    head = next((i for i, row in enumerate(rows) if row and row[0] == "Time Period"), None)
    if head is None or key not in rows[head]:
        raise ValueError(f"Fed H.15 çıktısında {key} sütunu yok")
    column = rows[head].index(key)
    return _series([(row[0], row[column]) for row in rows[head + 1:] if len(row) > column], "Fed H.15")


def parse_bundesbank(text: str, key: str) -> pd.Series:
    """Başlık satırında seri anahtarı; hafta sonu ve tatil "."."""
    rows = list(csv.reader(io.StringIO(text)))
    if not rows or len(rows[0]) < 2 or not rows[0][1].endswith(f".{key}"):
        raise ValueError(f"Bundesbank çıktısında {key} serisi yok")
    return _series([(row[0], row[1]) for row in rows if len(row) > 1 and re.fullmatch(r"\d{4}-\d{2}-\d{2}", row[0])],
                   "Bundesbank")


def parse_mof(text: str, key: str) -> pd.Series:
    """İki dosya art arda: biten aylar ve bu ay. Ay başında ikisi aynı günleri taşıyabilir; sonraki dosya geçerlidir."""
    column, values = None, {}
    for row in csv.reader(io.StringIO(text)):
        if row and row[0] == "Date":
            column = row.index(key) if key in row else None
        elif column is not None and len(row) > column and re.fullmatch(r"\d{4}/\d{1,2}/\d{1,2}", row[0]):
            year, month, day = row[0].split("/")
            values[f"{year}-{month:0>2}-{day:0>2}"] = row[column]
    return _series(list(values.items()), "Japonya Maliye Bakanlığı")


def parse_eia(text: str, key: str) -> pd.Series:
    """Haftalık tablo: "1986 Jan- 6 to Jan-10" ve pazartesiden cumaya beş değer."""
    rows = []
    for row in re.findall(r"<tr[^>]*>(.*?)</tr>", text, re.S):
        cells = [html.unescape(re.sub(r"<[^>]+>", "", cell)).strip() for cell in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]
        week = re.fullmatch(r"(\d{4}) ([A-Z][a-z]{2})- ?(\d{1,2}) to .*", cells[0]) if len(cells) == 6 else None
        if not week:
            continue
        monday = pd.to_datetime(" ".join(week.groups()), format="%Y %b %d")
        if monday.weekday() != 0:
            raise ValueError(f"EIA {key} tablosunda hafta pazartesi başlamıyor: {cells[0]}")
        rows += [(f"{monday + pd.Timedelta(days=i):%Y-%m-%d}", cell.replace(",", "")) for i, cell in enumerate(cells[1:])]
    return _series(rows, f"EIA {key}")


@dataclass(frozen=True)
class DailySeries:
    title: str
    unit: str
    url: str
    key: str
    parse: Callable[[str, str], pd.Series]
    bounds: tuple[float, float]


SERIES = {
    **{f"getiri_usd_{n}": DailySeries(f"ABD {n} yıllık tahvil getirisi", "%", FED_URL, f"RIFLGFCY{n:02d}_N.B", parse_fed,
                                      YIELD_BOUNDS) for n in (2, 10, 30)},
    **{f"getiri_eur_{n}": DailySeries(f"Euro bölgesi {n} yıllık tahvil getirisi", "%", ECB_URL.format(key=f"SR_{n}Y"),
                                      f"SR_{n}Y", parse_ecb, YIELD_BOUNDS) for n in (2, 10, 30)},
    **{f"getiri_de_{n}": DailySeries(f"Almanya {n} yıllık tahvil getirisi", "%",
                                     BUNDESBANK_URL.format(key=BUNDESBANK_KEY.format(years=n)),
                                     BUNDESBANK_KEY.format(years=n), parse_bundesbank, YIELD_BOUNDS) for n in (2, 10, 30)},
    **{f"getiri_jp_{n}": DailySeries(f"Japonya {n} yıllık tahvil getirisi", "%", MOF_URL, f"{n}Y", parse_mof, YIELD_BOUNDS)
       for n in (2, 10, 30)},
    "petrol_wti": DailySeries("WTI petrol (spot)", "USD", EIA_URL.format(key="RWTC"), "RWTC", parse_eia, OIL_BOUNDS),
    "petrol_brent": DailySeries("Brent petrol (spot)", "USD", EIA_URL.format(key="RBRTE"), "RBRTE", parse_eia, OIL_BOUNDS),
}


def _path(name: str, macro_dir: str | os.PathLike | None) -> Path:
    if name not in SERIES:
        raise KeyError(f"Bilinmeyen günlük seri: {name}")
    return (Path(macro_dir) if macro_dir is not None else macro.default_macro_dir()) / FOLDER / f"{name}.csv"


def load(name: str, macro_dir: str | os.PathLike | None = None) -> pd.Series:
    """Serinin günlük değerleri. Dosya yoksa boş seri; bozuksa ValueError."""
    path = _path(name, macro_dir)
    if not path.is_file():
        return pd.Series(dtype=float, index=pd.DatetimeIndex([]))
    stat = path.stat()
    return _read(path.absolute(), (stat.st_mtime_ns, stat.st_size)).copy()


@lru_cache(maxsize=16)
def _read(path: Path, version: tuple[int, int]) -> pd.Series:
    try:
        frame = pd.read_csv(path, float_precision="round_trip")  # varsayılan okuma son haneyi kaydırabilir
        values = pd.Series(frame["value"].to_numpy(dtype=float), index=pd.to_datetime(frame["date"], format="%Y-%m-%d"))
    except (KeyError, ValueError) as exc:
        raise ValueError(f"{path.name} okunamadı: {exc}") from exc
    if values.isna().any() or not values.index.is_monotonic_increasing or values.index.has_duplicates:
        raise ValueError(f"{path.name}: günler sıralı ve tek, değerler dolu olmalı")
    return values


def save(name: str, values: pd.Series, macro_dir: str | os.PathLike | None = None) -> None:
    path = _path(name, macro_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [f"{day:%Y-%m-%d},{float(value)!r}\n" for day, value in values.items()]
    atomic_write_text(path, "date,value\n" + "".join(lines), newline="\n")


def _fetch(url: str) -> str:
    # Boşlukla ayrılmış adreslerin metinleri art arda; Japonya dosyasının dipnotu UTF-8 değildir.
    return "\n".join(download.fetch_text(part, HEADERS, errors="replace") for part in url.split())


def update_all(fetch: Callable[[str], str] = _fetch, macro_dir: str | os.PathLike | None = None) -> list[dict]:
    """Bütün serileri günceller; döner: seri başına `{name, status, message}` ("guncellendi", "ayni", "hata"). Hatalı,
    kısalmış ya da sınır dışı değer veren kaynağın dosyası değişmez, ötekiler sürer."""
    report = []
    texts: dict[str, str] = {}  # ABD vadeleri aynı dosyadadır: bir kez indirilir
    for name, item in SERIES.items():
        try:
            if item.url not in texts:
                texts[item.url] = fetch(item.url)
            values = item.parse(texts[item.url], item.key)
            outside = values[~values.between(*item.bounds)]
            if len(outside):
                raise ValueError(f"beklenen aralık dışında değer: {outside.index[0]:%Y-%m-%d} {outside.iloc[0]}")
            old = load(name, macro_dir)
            if len(values) < len(old):
                raise ValueError(f"yeni veri eskisinden kısa ({len(values)} < {len(old)} satır); yazılmadı")
            same = len(old) == len(values) and (old.index == values.index).all() and (old.to_numpy() == values.to_numpy()).all()
            if not same:
                save(name, values, macro_dir)
            report.append({"name": name, "status": "ayni" if same else "guncellendi",
                           "message": f"{len(values)} gün, {values.index[0]:%Y-%m-%d} … {values.index[-1]:%Y-%m-%d}"})
        except Exception as exc:  # bir serinin hatası diğerlerini durdurmaz
            report.append({"name": name, "status": "hata", "message": f"{type(exc).__name__}: {exc}"})
    return report


def main() -> int:
    report = update_all()
    for entry in report:
        print(f"{entry['name']}: {entry['status']} ({entry['message']})")
    return 1 if any(entry["status"] == "hata" for entry in report) else 0


if __name__ == "__main__":
    sys.exit(main())
