"""UCDP silahlı çatışma olaylarından günlük can kaybı (G-797, Yağız 13.12: geçmiş olay arşivleri olay kütüphanesine).

Kaynak: Uppsala Conflict Data Program (UCDP), https://ucdp.uu.se/downloads/ (CC BY 4.0: kaynak ve yayınlar belirtilerek
kullanılır ve dağıtılır; atıflar `veri/jeopolitik/README.md`'de).
- **Kesin dosya:** UCDP Georeferenced Event Dataset (GED) Global; 1989'dan bir önceki yılın sonuna, yılda bir yayımlanır.
  Bir olay = örgütlü bir tarafın silahlı güç kullandığı ve en az bir kişinin öldüğü, yeri ve günü belli tek olay.
  İnsan eliyle haber kaynaklarından kodlanır (GDELT gibi makine kodlaması değildir).
- **Aday dosyalar:** UCDP Candidate Events Dataset; içinde bulunulan yılın olayları, yaklaşık bir ay gecikmeyle aylık.
  Sadece kesin dosyanın bittiği günden sonraki olaylar için kullanılır; yeni kesin dosya gelince yerini ona bırakır.

Depoya ham kayıt girmez, sadece günlük sayılar (`veri/jeopolitik/ucdp.csv`): her takvim günü ve her kapsam (`SCOPES`:
dünya, Türkiye, Orta Doğu, Rusya–Ukrayna; olayın geçtiği ülke) için olay sayısı (`<kapsam>_olay`) ve can kaybı
(`<kapsam>_olu`, kaynağın en iyi tahmini `best`). Üç şiddet türü de sayılır (devletin taraf olduğu çatışma, devlet dışı
gruplar arası çatışma, sivillere tek taraflı şiddet).

Gün: olayın olabileceği **son** gündür (`date_end`). Tarihi kesin (`date_prec` 1) ya da 2–6 günlük aralık (2) olan
olaylar alınır; aralıklı olay son güne yazıldığı için olmadan önce görünmez. Haftaya, aya ya da daha uzun bir döneme
yayılan özet kayıtlar (3–5) hangi gün olduğu bilinmediği için günlük seriye girmez (payları `update` özetinde yazar).

Serinin sonu: bir olayın **başladığı** son gündür (`date_start`). Aylık aday dosya ayın sonunda biter; ay sonunda
başlayıp sonraki aya uzanan birkaç aralıklı olay seriyi neredeyse boş günlerle uzatırdı (ilk gerçek dosyada Ekim
2026'dan sonraki 5 günde toplam 6 olay vardı; normal gün 60 olay). O günlere yazılacak olaylar alınmaz; sonraki ayın
dosyası gelince yerlerini bulur. Aynı nedenle aday dosyadan sadece kesin dosyanın son başlangıç gününden sonra
**başlayan** olaylar alınır (yıl sonunu aşan olay kesin dosyanındır; iki kez sayılmaz).

Hizalı tabloya giriş (`on_event_days`): `jeopolitik:ucdp_can_kaybi_<kapsam>` = o iş gününe düşen takvim günlerinin
(hafta sonu pazartesiye) **günlük ortalama** can kaybı. Toplam değil ortalama: toplam yazılsaydı pazartesi üç günlük
sayı taşır, sıçrama günleri pazartesiye yığılırdı. Bedeli: hafta sonundaki tek günlük büyük olay üçe bölünür, pazartesi
günleri sıçrama olarak daha az seçilir (gerçek veride dünya serisinin 167 sıçrama gününün 19'u pazartesi). Dosyanın
bittiği günden sonrası boştur (bilinmiyor; sıfır değil).

Seyrek seri (`SPARSE`): Türkiye'de 2000'den beri günde ortalama 0,25 olay vardır ve günlerin %81'inde can kaybı
sıfırdır; "son bir yılın uç dilimi" kuralı 3 can kayıplı günü de sıçrama sayar (gerçek veride 189 sıçrama gününün
118'inde can kaybı 10'dan azdı). GDELT'teki kuralla (günde 2 olaydan az → tabloya girmez) Türkiye serisi dosyada durur
ama hizalı tabloya ve olay türlerine girmez. Aynı sorunun hafifi sakin dönemlerde öteki serilerde de vardır
(Rusya–Ukrayna 2014 öncesi ve 2016–2021): olay kütüphanesi günlük can kaybı `MIN_DEATHS`'ten az olan günü olay saymaz.

Zamanlama uyarısı: değer **olay gününe** hizalıdır ama o gün bilinen değer **değildir**. Can kaybı sayıları haftalar
ya da aylar sonra derlenir ve düzeltilir; aday dosyalar bir ay, kesin dosya bir yıla kadar geç gelir. Bu yüzden seri
sadece olay kütüphanesinde ("o gün ne oldu, sonrasında fiyatlar ne yaptı") kullanılır: al-sat kuralına girdi olmaz,
zincir aramasında neden adayı değildir, son haftalar hep boştur.

Güvenlik ağları: bağlantı sayfada yoksa, beklenen sütunlar yoksa, kesin dosya boşsa, negatif can kaybı varsa, kaynak
güncel değilse (son gün `STALE_DAYS` günden eski) ya da var olan dosyadan erken bitiyorsa dosya yazılmaz.

Kullanım: `python -m vela.data.ucdp` (iş akışı: `.github/workflows/makro-veri.yml`; internete çıkar).
"""

from __future__ import annotations

import io
import os
import re
import sys
import zipfile
from datetime import date
from pathlib import Path
from typing import Callable
from urllib.parse import urljoin

import numpy as np
import pandas as pd

from vela.data import download, gpr

PAGE_URL = "https://ucdp.uu.se/downloads/"
HEADERS = {"User-Agent": "vela/1.0 (+https://github.com/yagiz-demir1/vela)"}
FINAL_LINK = re.compile(r"""href\s*=\s*["']([^"']*ged/ged(\d{3})-csv\.zip)["']""", re.IGNORECASE)
CANDIDATE_LINK = re.compile(r"""href\s*=\s*["']([^"']*candidateged/GEDEvent_v[\d_]+\.csv)["']""", re.IGNORECASE)
FILE = "ucdp.csv"
START = pd.Timestamp("1989-01-01")
STALE_DAYS = 120  # aday dosyalar ~1 ay geç gelir, iş ayda bir çalışır
MAX_PRECISION = 2  # date_prec: 1 kesin gün, 2 = 2–6 günlük aralık; daha belirsiz kayıt günlük seriye girmez
SOURCE_COLUMNS = ("id", "country_id", "date_prec", "date_start", "date_end", "best")
# Kapsam: olayın geçtiği ülke (Gleditsch–Ward numarası, `country_id`). None = bütün dünya. Orta Doğu, GDELT
# kapsamıyla aynı ülkelerdir; Gazze ve Batı Şeria kaynakta İsrail (666) altında kayıtlıdır.
SCOPES: dict[str, frozenset[int] | None] = {
    "dunya": None,
    "tr": frozenset({640}),
    "ortadogu": frozenset({630, 645, 651, 652, 660, 663, 666, 670, 678, 680, 690, 692, 694, 696, 698}),
    "rusya_ukrayna": frozenset({365, 369}),
}
SCOPE_TITLES = {"dunya": "Dünya", "tr": "Türkiye", "ortadogu": "Orta Doğu", "rusya_ukrayna": "Rusya–Ukrayna"}
FILE_COLUMNS = [f"{scope}_{part}" for scope in SCOPES for part in ("olay", "olu")]
SPARSE = frozenset({"tr"})  # dosyada durur, hizalı tabloya girmez (modül açıklaması)
PANEL_SCOPES = tuple(scope for scope in SCOPES if scope not in SPARSE)
MIN_DEATHS = 10  # olay kütüphanesi: günlük can kaybı bundan azsa sıçrama günü olay sayılmaz (`events.library`)
PANEL_PREFIX = "jeopolitik:ucdp_"


def panel_column(scope: str) -> str:
    return f"{PANEL_PREFIX}can_kaybi_{scope}"


PANEL_COLUMNS = [panel_column(scope) for scope in PANEL_SCOPES]


def default_dir() -> Path:
    """Jeopolitik veri klasörü (`gpr.default_dir` ile aynı: `VELA_JEOPOLITIK_DIR`, yoksa `veri/jeopolitik`)."""
    return gpr.default_dir()


def _today() -> date:
    return date.today()


# --- kaynak -------------------------------------------------------------------------------------------------------------


def find_links(html: str) -> dict:
    """Sayfadaki en yeni kesin dosyanın (`gedNNN-csv.zip`) ve bütün aday dosyaların tam adresi. Aday dosyalar
    kapsadıkları son aya göre sıralıdır (`…_v26_01_26_09` ocak–eylül, `…_v26_0_10` ekim): aynı olay iki dosyadaysa
    `combine` sonuncuyu alır; adın yazı sırası "0_10"u "0_9"dan önce koyardı."""
    finals = sorted((int(version), link) for link, version in FINAL_LINK.findall(html))
    if not finals:
        raise ValueError("UCDP kesin olay dosyasının (ged…-csv.zip) bağlantısı sayfada bulunamadı")

    def order(link: str) -> tuple[int, int, str]:
        numbers = [int(part) for part in re.findall(r"\d+", link.rsplit("/", 1)[-1])] or [0]
        return numbers[0], numbers[-1], link  # (yıl, son ay)

    candidates = sorted({urljoin(PAGE_URL, link) for link in CANDIDATE_LINK.findall(html)}, key=order)
    return {"final": urljoin(PAGE_URL, finals[-1][1]), "candidates": candidates}


def read_events(data: bytes) -> tuple[pd.DataFrame, dict]:
    """Kaynak dosyası (csv ya da içinde tek csv olan zip) → (`id`, `day`, `start`, `country_id`, `deaths`) satırları
    ve özet (`events`, `kept`, `deaths`, `kept_deaths`). `day` olayın son, `start` ilk günü; hangi kayıtların alındığı
    modül açıklamasında."""
    if data[:2] == b"PK":
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            names = [name for name in archive.namelist() if name.lower().endswith(".csv")]
            if not names:
                raise ValueError("UCDP zip dosyasında csv yok")
            data = archive.read(names[0])
    head = data[:4096].split(b"\n", 1)[0]
    separator = ";" if head.count(b";") > head.count(b",") else ","
    columns = [name.strip().strip('"').lstrip("﻿") for name in head.decode("utf-8-sig").split(separator)]
    missing = [name for name in SOURCE_COLUMNS if name not in columns]
    if missing:
        raise ValueError(f"UCDP dosyasında beklenen sütun yok: {', '.join(missing)}")
    raw = pd.read_csv(io.BytesIO(data), sep=separator, usecols=list(SOURCE_COLUMNS), encoding="utf-8-sig",
                      dtype={"date_start": str, "date_end": str}, low_memory=False)
    frame = pd.DataFrame({
        "id": pd.to_numeric(raw["id"], errors="coerce"),
        "day": pd.to_datetime(raw["date_end"].str.slice(0, 10), format="%Y-%m-%d", errors="coerce"),
        "start": pd.to_datetime(raw["date_start"].str.slice(0, 10), format="%Y-%m-%d", errors="coerce"),
        "country_id": pd.to_numeric(raw["country_id"], errors="coerce"),
        "deaths": pd.to_numeric(raw["best"], errors="coerce"),
        "precision": pd.to_numeric(raw["date_prec"], errors="coerce"),
    }).dropna()
    kept = frame[frame["precision"] <= MAX_PRECISION].drop(columns="precision").astype(
        {"id": "int64", "country_id": "int64", "deaths": "int64"}).reset_index(drop=True)
    stats = {"events": len(frame), "kept": len(kept), "deaths": int(frame["deaths"].sum()),
             "kept_deaths": int(kept["deaths"].sum())}
    return kept, stats


def combine(final: pd.DataFrame, candidates: list[pd.DataFrame]) -> pd.DataFrame:
    """Kesin dosya + onun son başlangıç gününden sonra başlayan aday olaylar. Aynı olay birkaç aday dosyadaysa
    sonuncusu geçerlidir."""
    last = final["start"].max()
    extra = [part[part["start"] > last] for part in candidates]
    later = pd.concat(extra, ignore_index=True).drop_duplicates("id", keep="last") if extra else final.iloc[:0]
    later = later[~later["id"].isin(final["id"])]
    return pd.concat([final, later], ignore_index=True).sort_values(["day", "id"], kind="stable").reset_index(drop=True)


def daily(events: pd.DataFrame, start: pd.Timestamp = START) -> pd.DataFrame:
    """Her takvim günü (`start` … bir olayın başladığı son gün) ve kapsam için olay sayısı ve can kaybı; olaysız
    gün 0. Son günden sonraya yazılacak (aralığı ileri taşan) olaylar alınmaz."""
    end = events["start"].max()
    events = events[(events["day"] >= start) & (events["day"] <= end)]
    days = pd.date_range(start, end, freq="D", name="date")
    frame = pd.DataFrame(0, index=days, columns=FILE_COLUMNS, dtype="int64")
    for scope, countries in SCOPES.items():
        part = events if countries is None else events[events["country_id"].isin(countries)]
        grouped = part.groupby("day")["deaths"].agg(["size", "sum"]).reindex(days, fill_value=0)
        frame[f"{scope}_olay"] = grouped["size"].to_numpy(dtype="int64")
        frame[f"{scope}_olu"] = grouped["sum"].to_numpy(dtype="int64")
    return frame


def check(frame: pd.DataFrame, today: date, old: pd.DataFrame) -> None:
    """Akıl kontrolü; geçmezse ValueError (dosya yazılmaz)."""
    if (frame < 0).any().any():
        raise ValueError("kaynakta negatif can kaybı var")
    last = frame.index.max().date()
    if len(old) and frame.index.max() < old.index.max():
        raise ValueError(f"kaynak var olan dosyadan kısa (son gün {last} < {old.index.max().date()})")
    if (today - last).days > STALE_DAYS:
        raise ValueError(f"kaynak güncel değil: son gün {last}")


def _text(frame: pd.DataFrame) -> str:
    lines = ["date," + ",".join(frame.columns)]
    lines += [f"{day:%Y-%m-%d}," + ",".join(str(int(value)) for value in row)
              for day, row in zip(frame.index, frame.to_numpy(), strict=True)]
    return "\n".join(lines) + "\n"


def fetch_text(url: str) -> str:
    return download.fetch_text(url, HEADERS, errors="replace")


def fetch_bytes(url: str) -> bytes:
    return download.fetch_bytes(url, HEADERS)


def _share(part: int, whole: int) -> str:
    return f"%{100 * part / whole:.1f}".replace(".", ",") if whole else "%0"


def update(text: Callable[[str], str] | None = None, binary: Callable[[str], bytes] | None = None,
           folder: str | Path | None = None, today: date | None = None) -> dict:
    """Dosyayı kaynaktan yeniden kurar. Döner: `{status, rows, last_date, changed, detail, message}`; `changed`: var
    olan günlerden sayısı değişenler (kaynak geçmişi düzeltir), `detail`: kaç olayın alındığı ve belirsiz tarih payı."""
    entry = {"status": "hata", "rows": 0, "last_date": None, "changed": 0, "detail": "", "message": ""}
    try:
        text, binary = text or fetch_text, binary or fetch_bytes
        root = Path(folder) if folder is not None else default_dir()
        path = root / FILE
        old = load(root)
        links = find_links(text(PAGE_URL))
        final, stats = read_events(binary(links["final"]))
        if final.empty:
            raise ValueError("UCDP kesin olay dosyası boş")
        parts = []
        for link in links["candidates"]:
            part, extra = read_events(binary(link))
            parts.append(part)
            stats = {key: stats[key] + extra[key] for key in stats}
        frame = daily(combine(final, parts))
        check(frame, today or _today(), old)
        common = old.index.intersection(frame.index)
        changed = int((old.loc[common, FILE_COLUMNS].to_numpy() != frame.loc[common].to_numpy()).any(axis=1).sum())
        vague, vague_deaths = stats["events"] - stats["kept"], stats["deaths"] - stats["kept_deaths"]
        entry.update(rows=len(frame), last_date=frame.index.max().strftime("%Y-%m-%d"), changed=changed, detail=(
            f"olay {int(frame['dunya_olay'].sum())}, can kaybı {int(frame['dunya_olu'].sum())}; tarihi belirsiz olduğu için alınmayan "
            f"kayıt {vague} ({_share(vague, stats['events'])}), can kaybı {vague_deaths} "
            f"({_share(vague_deaths, stats['deaths'])}); aday dosya {len(links['candidates'])}"))
        new_text = _text(frame)
        if path.is_file() and path.read_text(encoding="utf-8") == new_text:
            entry["status"] = "ayni"
            return entry
        root.mkdir(parents=True, exist_ok=True)
        path.write_text(new_text, encoding="utf-8")
        entry["status"] = "guncellendi"
    except Exception as exc:  # hata öteki güncellemeleri (makro, faiz, GPR) durdurmaz; iş akışı kırmızı olur
        entry["message"] = f"{type(exc).__name__}: {exc}"
    return entry


# --- okuma ---------------------------------------------------------------------------------------------------------------


def load(folder: str | os.PathLike | None = None) -> pd.DataFrame:
    """Dosyadaki günlük sayılar (dizin: takvim günü). Dosya yoksa boş tablo."""
    path = (Path(folder) if folder is not None else default_dir()) / FILE
    if not path.is_file():
        return pd.DataFrame(columns=FILE_COLUMNS, index=pd.DatetimeIndex([], name="date"), dtype="int64")
    frame = pd.read_csv(path, parse_dates=["date"]).set_index("date")
    return frame[FILE_COLUMNS].astype("int64").sort_index()


def on_event_days(index, folder: str | os.PathLike | None = None) -> pd.DataFrame:
    """Hizalı tablo sütunları (`PANEL_COLUMNS`): her iş gününe, o güne düşen takvim günlerinin günlük ortalama can
    kaybı (modül açıklaması). Dosya yoksa ya da gün dosyanın kapsamı dışındaysa boş (NaN)."""
    days = pd.DatetimeIndex(index)
    if days.tz is not None:
        days = days.tz_localize(None)
    days = days.normalize()
    out = pd.DataFrame(np.nan, index=pd.DatetimeIndex(index), columns=PANEL_COLUMNS)
    frame = load(folder)
    if frame.empty or len(days) == 0:
        return out
    # Her takvim günü, kendisinden sonraki (ya da kendisi olan) ilk tablo gününe yazılır; tablonun ilk gününden
    # önceki geçmiş ilk satıra yığılmaz (`gdelt.shares` ile aynı kural).
    calendar_days = frame.index.to_numpy(dtype="datetime64[ns]")
    positions = np.searchsorted(days.to_numpy(dtype="datetime64[ns]"), calendar_days, side="left")
    keep = (positions < len(days)) & (calendar_days > np.datetime64(days[0] - pd.offsets.BDay(1)))
    pooled = frame[keep].groupby(positions[keep]).mean()
    rows = pooled.index.to_numpy()
    # Dosya cumartesi bitiyorsa pazartesi satırının günleri eksiktir: yarım ortalama yazılmaz.
    unknown = np.asarray(days > frame.index.max())
    for scope in PANEL_SCOPES:
        column = np.full(len(days), np.nan)
        column[rows] = pooled[f"{scope}_olu"].to_numpy(dtype=float)
        column[unknown] = np.nan
        out[panel_column(scope)] = column
    return out


def main() -> int:
    entry = update(today=_today())
    if entry["message"]:
        detail = entry["message"]
    else:
        detail = (f"{entry['rows']} gün, son gün {entry['last_date']}, değişen eski gün {entry['changed']}; "
                  f"{entry['detail']}")
    print(f"çatışma olayları (UCDP): {entry['status']} ({detail})")
    return 1 if entry["status"] == "hata" else 0


if __name__ == "__main__":
    sys.exit(main())
