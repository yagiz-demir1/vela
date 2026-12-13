"""GDELT olay kayıtlarından günlük siyasi olay sayıları (G-428, olay tabanlı nedensellik: siyasi olay geçmişi).

Kaynak: The GDELT Project (https://www.gdeltproject.org), GDELT 2.0 olay veritabanı. Dünya basınından (İngilizce ve
65 dilden çevrilen haberlerden) makine ile çıkarılan olay kayıtlarıdır; her 15 dakikada bir dosya yayımlanır
(2015-02-19'dan beri). Veri serbesttir; kullanımda kaynak belirtilir. Olaylar CAMEO koduyla sınıflanır.

Depoya ham kayıt girmez, sadece günlük sayılar (`veri/jeopolitik/gdelt.csv`):
- Her gün ve her kapsam (`SCOPES`: dünya, Türkiye, Orta Doğu, Rusya–Ukrayna; olayın yeri `ActionGeo_CountryCode`)
  için kök olay sayısı (`<kapsam>_toplam`) ve sınıf sayıları (`CLASSES`: protesto, tehdit, yaptırım, silahlı çatışma,
  gerilimin azaltılması).
- Sadece kök olaylar (`IsRootEvent = 1`, haberin ana olayı) sayılır; gün, kaydın GDELT'e girdiği UTC günüdür
  (`DATEADDED`, dosya adındaki zaman). Olayın kendi tarihi değil: o gün **bilinen** haberdir.
- `dosya`: o gün okunan 15 dakikalık dosya sayısı (iki akış, gün başına en çok 192). Eksik dosyalı gün az haber gibi
  görünmesin diye ölçü sayı değil paydır (aşağıda); `MIN_FILES`'tan az dosyalı gün kullanılmaz.

Hizalı tabloya giriş (`on_event_days`): `jeopolitik:gdelt_<sınıf>_<kapsam>` = binde pay: sınıfın o kapsamdaki kök olay
sayısı / dünyadaki bütün kök olaylar × 1000. Dünya toplamına bölmek, GDELT'in yıllar içinde değişen kaynak sayısını
ve eksik dosyaları dengeler. Hafta sonu günleri pazartesi satırına toplanır (cumartesi + pazar + pazartesi sayıları
birlikte oranlanır): cumartesi olan bir saldırı pazartesi satırında görünür, pencere cuma kapanışından başlar.
GPR gibi **olay gününe** hizalıdır: D satırındaki değer D günü bitince bilinir; al-sat kuralına girdi olmaz.

Ticaret ve ekonomik baskı olayları (G-747, Yağız 13.12: "ticaret savaşlarını ölçmek için"): yukarıdaki kapsamlar olayın
**yerine** bakar; ticaret gerilimi ise iki ülke **arasındadır** (olay Washington'da da Pekin'de de geçebilir). Bu yüzden
ayrı sayılır: `TRADE_CLASSES` (ekonomik baskı: yaptırım, ambargo, boykot uygulama ya da bununla tehdit; gevşeme: ekonomik
yaptırımın hafifletilmesi; ekonomik işbirliği) × `PAIRS` (olayın iki tarafının ülkesi, `Actor1CountryCode` /
`Actor2CountryCode`, sıra fark etmez: ABD ile herhangi bir ülke, ABD–Çin, ABD–AB, Türkiye ile herhangi bir ülke). Sütun
`cift_<çift>_<sınıf>`, tabloda `jeopolitik:gdelt_ticaret_<sınıf>_<çift>` (yine dünya kök olay toplamına binde pay; günde
ortalama 2 olaydan seyrek dört seri tabloya girmez, `SPARSE`).
CAMEO'da **gümrük vergisi için ayrı kod yoktur**: vergi haberleri çoğunlukla "yaptırım uygulama" (163) ya da "yaptırımla
tehdit" (1312) olarak kodlanır ve gerçek yaptırımlarla aynı sayıya girer. Bu seri ticaret savaşının kendisi değil, iki
ülke arasındaki ekonomik baskı haberlerinin yoğunluğudur.

Bilinen sınırlar: makine kodlamasıdır (aynı olay birçok kez, yanlış ülke ya da yanlış tür kodlanabilir); bu yüzden tek
kayıt değil günlük yoğunluk kullanılır. Seçim ve hükümet değişikliği CAMEO'da ayrı bir tür değildir.

Kullanım (iş akışı `.github/workflows/gdelt-veri.yml`; internete çıkar, program çalışırken çıkmaz):
- `python -m vela.data.gdelt guncelle`: dosyadaki son günden dünkü güne kadar ekler.
- `python -m vela.data.gdelt parca --yil 2019 --cikti p.csv`, `python -m vela.data.gdelt birlestir p*.csv`: ilk
  doldurma, yıl başına ayrı makinede.
- `python -m vela.data.gdelt bicim`: depodaki dosya bugünkü sütunları taşıyor mu ("tam" / "eksik"); "eksik"se iş akışı
  bütün yılları yeniden doldurur (yeni bir sınıf ya da kapsam eklendiğinde).
- `python -m vela.data.gdelt deneme --gun 2024-10-07`: bir günün dosyalarını indirip boyut, süre ve sayıları yazar.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import os
import re
import sys
import time
import zipfile
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from vela.data import download, gpr

MASTER_URLS = {"ingilizce": "http://data.gdeltproject.org/gdeltv2/masterfilelist.txt",
               "ceviri": "http://data.gdeltproject.org/gdeltv2/masterfilelist-translation.txt"}
HEADERS = {"User-Agent": "vela/1.0 (+https://github.com/yagiz-demir1/vela)"}
FILE = "gdelt.csv"
START = date(2015, 2, 19)
FIELDS = 61  # GDELT 2.0 olay kaydının sütun sayısı
IS_ROOT, BASE_CODE, ROOT_CODE, COUNTRY = 25, 27, 28, 53  # sütun sırası (0'dan)
ACTOR1, ACTOR2, EVENT_CODE = 7, 17, 26  # iki tarafın ülkesi (CAMEO üç harf), tam olay kodu (dört haneye kadar)
MIN_FILES = 96  # günde 192 dosyanın en az yarısı okunmadıysa gün kullanılmaz
WORKERS = 16
EXPORT = re.compile(r"/(\d{14})\.(?:translation\.)?export\.CSV\.zip$")

# CAMEO sınıfları: kök kod (iki hane) ya da temel kod (üç hane).
CLASSES = {
    "protesto": {"root": ("14",)},  # gösteri, grev, boykot, abluka
    "tehdit": {"root": ("13",)},  # tehdit, ültimatom, kuvvet kullanma tehdidi
    "yaptirim": {"base": ("163",)},  # ambargo, boykot ya da yaptırım uygulama
    "catisma": {"root": ("18", "19", "20")},  # saldırı, silahlı çatışma, kitlesel şiddet
    "yumusama": {"base": ("087",)},  # ateşkes, askeri gerilimi azaltma, geri çekilme
}
CLASS_TITLES = {"protesto": "protesto ve gösteri", "tehdit": "tehdit ve ültimatom", "yaptirim": "yaptırım ve ambargo",
                "catisma": "silahlı çatışma ve saldırı", "yumusama": "ateşkes ve gerilimi azaltma"}
# Kapsam: olayın yeri (FIPS ülke kodu). None = bütün dünya.
SCOPES: dict[str, frozenset[str] | None] = {
    "dunya": None,
    "tr": frozenset({"TU"}),
    "ortadogu": frozenset({"IS", "GZ", "WE", "IR", "IZ", "SY", "LE", "JO", "SA", "YM", "KU", "AE", "QA", "MU", "BA",
                           "EG"}),
    "rusya_ukrayna": frozenset({"RS", "UP"}),
}
SCOPE_TITLES = {"dunya": "Dünya", "tr": "Türkiye", "ortadogu": "Orta Doğu", "rusya_ukrayna": "Rusya–Ukrayna"}
# Ticaret ve ekonomik baskı (G-747): temel kod (üç hane) ya da tam kod (dört hane).
TRADE_CLASSES = {
    "baski": {"base": ("163",), "code": ("1312",)},  # yaptırım, ambargo, boykot uygulama; bunlarla tehdit
    "gevseme": {"base": ("085",)},  # ekonomik yaptırımı, boykotu, ambargoyu hafifletme
    "isbirligi": {"base": ("061",)},  # ekonomik işbirliği
}
TRADE_TITLES = {"baski": "ekonomik baskı (yaptırım, ambargo, vergi tehdidi)", "gevseme": "ekonomik yaptırımın gevşetilmesi",
                "isbirligi": "ekonomik işbirliği"}
EU = frozenset({"EUR", "AUT", "BEL", "BGR", "HRV", "CYP", "CZE", "DNK", "EST", "FIN", "FRA", "DEU", "GRC", "HUN", "IRL",
                "ITA", "LVA", "LTU", "LUX", "MLT", "NLD", "POL", "PRT", "ROU", "ROM", "SVK", "SVN", "ESP", "SWE"})
# Çift: (bir taraf, öbür taraf). None = o ülkenin dışındaki herhangi bir ülke (ülkesi yazılmamış taraf sayılmaz).
PAIRS: dict[str, tuple[frozenset[str], frozenset[str] | None]] = {
    "abd": (frozenset({"USA"}), None),
    "abd_cin": (frozenset({"USA"}), frozenset({"CHN"})),
    "abd_ab": (frozenset({"USA"}), EU),
    "tr": (frozenset({"TUR"}), None),
}
PAIR_TITLES = {"abd": "ABD ile diğer ülkeler", "abd_cin": "ABD–Çin", "abd_ab": "ABD–AB", "tr": "Türkiye ile diğer ülkeler"}
TRADE_COLUMNS = [f"cift_{pair}_{name}" for pair in PAIRS for name in TRADE_CLASSES]
BASE_COLUMNS = [f"{scope}_{name}" for scope in SCOPES for name in ("toplam", *CLASSES)]  # G-428 dosyasındaki sayılar
COUNT_COLUMNS = [*BASE_COLUMNS, *TRADE_COLUMNS]
COLUMNS = [*COUNT_COLUMNS, "dosya"]
PANEL_PREFIX = "jeopolitik:gdelt_"


def default_dir() -> Path:
    """GPR ile aynı klasör (`VELA_JEOPOLITIK_DIR`, yoksa depo kökündeki `veri/jeopolitik`)."""
    return gpr.default_dir()


def panel_column(name: str, scope: str) -> str:
    return f"{PANEL_PREFIX}{name}_{scope}"


def trade_column(name: str, pair: str) -> str:
    return f"{PANEL_PREFIX}ticaret_{name}_{pair}"


# Günde ortalama 2 olaydan seyrek seriler tabloya girmez (gerçek dosyada 2015–2026 ortalaması: ABD–Çin gevşeme 0,1,
# ABD–AB gevşeme 0,2, Türkiye gevşeme 0,5, ABD–AB baskı 1,4): sıçraması tek tük kayıttır, deneme sayısını boşuna büyütür.
# Kural hedef sonuçlarına bakılmadan konuldu; sayılar dosyada durur.
SPARSE = frozenset({("gevseme", "abd_cin"), ("gevseme", "abd_ab"), ("gevseme", "tr"), ("baski", "abd_ab")})
TRADE_SERIES = [(name, pair) for name in TRADE_CLASSES for pair in PAIRS if (name, pair) not in SPARSE]
TRADE_PANEL_COLUMNS = [trade_column(name, pair) for name, pair in TRADE_SERIES]
PANEL_COLUMNS = [*(panel_column(name, scope) for name in CLASSES for scope in SCOPES), *TRADE_PANEL_COLUMNS]


# --- kaynak -------------------------------------------------------------------------------------------------------------


def export_files(master: str, first: date, last: date) -> list[dict]:
    """Ana dosya listesinden (`boyut md5 adres` satırları) `first`..`last` günlerinin olay dosyaları:
    {day, url, size, md5}. Bahsetme (mentions) ve GKG dosyaları atlanır."""
    rows = []
    for line in master.splitlines():
        parts = line.split()
        if len(parts) != 3:
            continue
        match = EXPORT.search(parts[2])
        if not match:
            continue
        day = datetime.strptime(match.group(1)[:8], "%Y%m%d").date()
        if first <= day <= last:
            rows.append({"day": day, "url": parts[2], "size": int(parts[0]), "md5": parts[1].lower()})
    return rows


def empty_counts() -> dict[str, int]:
    return dict.fromkeys(COUNT_COLUMNS, 0)


def _class_of(base: str, root: str) -> str | None:
    for name, rule in CLASSES.items():
        if root in rule.get("root", ()) or base in rule.get("base", ()):
            return name
    return None


def _trade_class(base: str, code: str) -> str | None:
    for name, rule in TRADE_CLASSES.items():
        if base in rule.get("base", ()) or code in rule.get("code", ()):
            return name
    return None


def _pairs_of(first: str, second: str) -> list[str]:
    """Olayın iki tarafının ülkesine göre girdiği çiftler (sıra fark etmez; iki taraf da yazılmış ve farklı olmalı)."""
    if not first or not second or first == second:
        return []
    found = []
    for pair, (one, other) in PAIRS.items():
        for a, b in ((first, second), (second, first)):
            if a in one and (b in other if other is not None else b not in one):
                found.append(pair)
                break
    return found


def count_text(text: str) -> tuple[dict[str, int], int]:
    """Bir olay dosyasının metni → (sayılar, hatalı satır sayısı). Sütun sayısı 61 olmayan satır hatalıdır."""
    counts = empty_counts()
    bad = 0
    for line in text.splitlines():
        if not line:
            continue
        fields = line.split("\t")
        if len(fields) != FIELDS:
            bad += 1
            continue
        if fields[IS_ROOT] != "1":
            continue
        name = _class_of(fields[BASE_CODE], fields[ROOT_CODE])
        country = fields[COUNTRY]
        for scope, members in SCOPES.items():
            if members is None or country in members:
                counts[f"{scope}_toplam"] += 1
                if name:
                    counts[f"{scope}_{name}"] += 1
        trade = _trade_class(fields[BASE_CODE], fields[EVENT_CODE])
        if trade:
            for pair in _pairs_of(fields[ACTOR1], fields[ACTOR2]):
                counts[f"cift_{pair}_{trade}"] += 1
    return counts, bad


def unzip(data: bytes) -> str:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        names = archive.namelist()
        if len(names) != 1:
            raise ValueError(f"zip içinde {len(names)} dosya var (1 beklenir)")
        return archive.read(names[0]).decode("utf-8", errors="replace")


def fetch_bytes(url: str) -> bytes:
    return download.fetch_bytes(url, HEADERS)


def fetch_text(url: str) -> str:
    return download.fetch_text(url, HEADERS, errors="replace")


def _one(item: dict, fetch: Callable[[str], bytes]) -> dict:
    """Tek dosya: indir, md5 kontrolü, say. Hata olursa sayı yok, nedeni `error`."""
    try:
        data = fetch(item["url"])
        if item.get("md5") and hashlib.md5(data).hexdigest() != item["md5"]:  # noqa: S324 (bütünlük kontrolü)
            raise ValueError("md5 tutmadı")
        counts, bad = count_text(unzip(data))
        return {"day": item["day"], "counts": counts, "bad": bad, "bytes": len(data), "error": ""}
    except Exception as exc:  # eksik dosya günün `dosya` sayısını düşürür; çok eksikse gün kullanılmaz
        return {"day": item["day"], "counts": None, "bad": 0, "bytes": 0, "error": f"{type(exc).__name__}: {exc}"}


def collect(files: Iterable[dict], fetch: Callable[[str], bytes] = fetch_bytes, workers: int = WORKERS) -> tuple[
        pd.DataFrame, dict]:
    """Dosyaları paralel okur, gün başına toplar. Döner: (gün dizinli tablo `COLUMNS`, özet {files, ok, bytes, bad,
    errors (ilk 5)})."""
    files = list(files)
    by_day: dict[date, dict[str, int]] = {}
    summary = {"files": len(files), "ok": 0, "bytes": 0, "bad": 0, "errors": []}
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        for result in pool.map(lambda item: _one(item, fetch), files):
            day = by_day.setdefault(result["day"], {**empty_counts(), "dosya": 0})
            if result["counts"] is None:
                if len(summary["errors"]) < 5:
                    summary["errors"].append(result["error"])
                continue
            summary["ok"] += 1
            summary["bytes"] += result["bytes"]
            summary["bad"] += result["bad"]
            day["dosya"] += 1
            for column, value in result["counts"].items():
                day[column] += value
    frame = pd.DataFrame.from_dict(by_day, orient="index", columns=COLUMNS).sort_index()
    frame.index = pd.DatetimeIndex(frame.index, name="date")
    return frame.astype("int64"), summary


def check(frame: pd.DataFrame) -> None:
    """Akıl kontrolü; geçmezse ValueError (dosya yazılmaz)."""
    if frame.empty:
        raise ValueError("hiç gün okunamadı")
    if frame.index.has_duplicates:
        raise ValueError("aynı gün birden fazla kez var")
    if not complete(frame):
        raise ValueError("eksik sütun var (eski biçim)")
    if (frame[COLUMNS] < 0).any().any():
        raise ValueError("negatif sayı var")
    for scope in SCOPES:
        if (frame[[f"{scope}_{name}" for name in CLASSES]].sum(axis=1) > frame[f"{scope}_toplam"]).any():
            raise ValueError(f"{scope}: sınıf sayıları toplamı aşıyor")
    usable = frame[frame["dosya"] >= MIN_FILES]
    if len(usable) and (usable["dunya_toplam"] <= 0).any():
        raise ValueError("dosyası tam olan bir günde hiç kök olay yok")


# --- dosya ---------------------------------------------------------------------------------------------------------------


def _text(frame: pd.DataFrame) -> str:
    lines = ["date," + ",".join(COLUMNS)]
    lines += [f"{day:%Y-%m-%d}," + ",".join(str(int(v)) for v in row)
              for day, row in zip(frame.index, frame[COLUMNS].to_numpy(), strict=True)]
    return "\n".join(lines) + "\n"


def _empty() -> pd.DataFrame:
    return pd.DataFrame(columns=COLUMNS, index=pd.DatetimeIndex([], name="date"), dtype="int64")


def load(folder: str | os.PathLike | None = None, path: str | os.PathLike | None = None) -> pd.DataFrame:
    """Günlük sayılar (dizin: UTC gün). Dosya yoksa boş tablo."""
    file = Path(path) if path is not None else (Path(folder) if folder is not None else default_dir()) / FILE
    if not file.is_file():
        return _empty()
    frame = pd.read_csv(file, parse_dates=["date"]).set_index("date")
    # Eski biçimli dosyada (ör. G-747'den önce: ticaret sütunları yok) olan sütunlar okunur: `complete` False döner,
    # tabloda eksik seriler boş kalır.
    return frame[[c for c in COLUMNS if c in frame.columns]].astype("int64").sort_index()


def complete(frame: pd.DataFrame) -> bool:
    """Dosya bugünkü bütün sayı sütunlarını taşıyor mu (taşımıyorsa yeniden doldurulmalı; üstüne eklenmez)."""
    return all(column in frame.columns for column in COLUMNS)


def write(frame: pd.DataFrame, path: str | os.PathLike) -> None:
    check(frame)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(_text(frame.sort_index()), encoding="utf-8")


def merge(frames: Iterable[pd.DataFrame]) -> pd.DataFrame:
    """Parçaları birleştirir; aynı gün iki parçada varsa daha çok dosyası okunmuş olan kalır."""
    parts = [frame for frame in frames if not frame.empty]
    if not parts:
        return _empty()
    if not all(complete(part) for part in parts):  # karışık birleştirmede eksik sütun NaN olur: önceden reddedilir
        raise ValueError("eski biçimde parça var (eksik sütun): yeniden doldurulmalı")
    joined = pd.concat(parts).reset_index().sort_values(["date", "dosya"], kind="stable")
    joined = joined.drop_duplicates("date", keep="last").set_index("date")
    return joined[COLUMNS].astype("int64").sort_index()


def _yesterday() -> date:
    return datetime.now(timezone.utc).date() - timedelta(days=1)


def master_files(first: date, last: date, text: Callable[[str], str] = fetch_text) -> list[dict]:
    files: list[dict] = []
    for url in MASTER_URLS.values():
        files += export_files(text(url), first, last)
    return files


def update(folder: str | os.PathLike | None = None, *, text: Callable[[str], str] = fetch_text,
           binary: Callable[[str], bytes] = fetch_bytes, until: date | None = None) -> dict:
    """Dosyaya son günden `until` gününe (varsayılan dün, UTC) kadar ekler. Son gün yeniden okunur (o gün eksik
    okunmuş olabilir). Döner: {status, rows, last_date, added, summary, message}."""
    entry: dict = {"status": "hata", "rows": 0, "last_date": None, "added": 0, "summary": {}, "message": ""}
    try:
        root = Path(folder) if folder is not None else default_dir()
        old = load(root)
        if len(old) and not complete(old):
            raise ValueError("dosya eski biçimde (ticaret sütunları yok): üstüne eklenmez, yeniden doldurulmalı")
        first = old.index.max().date() if len(old) else START
        last = until or _yesterday()
        if first > last:
            entry.update(status="ayni", rows=len(old), last_date=f"{first:%Y-%m-%d}")
            return entry
        new, summary = collect(master_files(first, last, text), binary)
        entry["summary"] = summary
        if new.empty:
            raise ValueError(f"{first}..{last} için hiç dosya okunamadı ({summary['errors'][:1]})")
        frame = merge([old, new])
        write(frame, root / FILE)
        entry.update(status="guncellendi", rows=len(frame), last_date=f"{frame.index.max():%Y-%m-%d}",
                     added=len(frame) - len(old))
    except Exception as exc:  # iş akışı kırmızı olur; dosya değişmez
        entry["message"] = f"{type(exc).__name__}: {exc}"
    return entry


# --- hizalı tablo ----------------------------------------------------------------------------------------------------------


def shares(frame: pd.DataFrame, index) -> pd.DataFrame:
    """Her iş günü için binde pay (modül açıklaması): hafta sonu günleri sonraki pazartesiye toplanır; `MIN_FILES`'tan
    az dosyalı gün sayılmaz; hiç geçerli günü olmayan satır boş (NaN)."""
    days = pd.DatetimeIndex(index)
    if days.tz is not None:
        days = days.tz_localize(None)
    days = days.normalize()
    out = pd.DataFrame(np.nan, index=pd.DatetimeIndex(index), columns=PANEL_COLUMNS)
    usable = frame[frame["dosya"] >= MIN_FILES]
    if usable.empty or len(days) == 0:
        return out
    # Her takvim günü, kendisinden sonraki (ya da kendisi olan) ilk tablo gününe yazılır (searchsorted "left":
    # önceki tablo günü < takvim günü <= tablo günü). Tablonun ilk gününden önceki geçmiş ilk satıra yığılmaz.
    calendar_days = usable.index.to_numpy(dtype="datetime64[ns]")
    positions = np.searchsorted(days.to_numpy(dtype="datetime64[ns]"), calendar_days, side="left")
    keep = (positions < len(days)) & (calendar_days > np.datetime64(days[0] - pd.offsets.BDay(1)))
    pooled = usable[keep].groupby(positions[keep]).sum()
    total = pooled["dunya_toplam"].astype(float).to_numpy()
    rows = pooled.index.to_numpy()
    for name in CLASSES:
        for scope in SCOPES:
            column = np.full(len(days), np.nan)
            with np.errstate(divide="ignore", invalid="ignore"):
                column[rows] = np.where(total > 0, 1000.0 * pooled[f"{scope}_{name}"].to_numpy() / total, np.nan)
            out[panel_column(name, scope)] = column
    for name, pair in TRADE_SERIES:
        source = f"cift_{pair}_{name}"
        if source not in pooled.columns:  # eski biçimli dosya: seri boş kalır
            continue
        column = np.full(len(days), np.nan)
        with np.errstate(divide="ignore", invalid="ignore"):
            column[rows] = np.where(total > 0, 1000.0 * pooled[source].to_numpy() / total, np.nan)
        out[trade_column(name, pair)] = column
    return out


def on_event_days(index, folder: str | os.PathLike | None = None) -> pd.DataFrame:
    """Hizalı tablo sütunları (`PANEL_COLUMNS`); dosya yoksa hepsi boş."""
    return shares(load(folder), index)


# --- komut satırı ---------------------------------------------------------------------------------------------------------


def _print_summary(label: str, frame: pd.DataFrame, summary: dict, seconds: float) -> None:
    print(f"{label}: {summary.get('ok', 0)}/{summary.get('files', 0)} dosya, {summary.get('bytes', 0) / 1e6:.1f} MB, "
          f"{seconds:.0f} sn, hatalı satır {summary.get('bad', 0)}, gün {len(frame)}")
    for error in summary.get("errors", []):
        print(f"  okunamayan: {error}")


def _trial(day: date) -> int:
    """Tek günün iki akışını ayrı ayrı indirip özetler (iş akışı denemesi)."""
    for stream, url in MASTER_URLS.items():
        started = time.monotonic()
        master = fetch_text(url)
        print(f"{stream} ana liste: {len(master) / 1e6:.1f} MB, {time.monotonic() - started:.1f} sn, "
              f"son satır: {master.strip().splitlines()[-1]}")
        files = export_files(master, day, day)
        started = time.monotonic()
        frame, summary = collect(files)
        _print_summary(f"{stream} {day}", frame, summary, time.monotonic() - started)
        if len(frame):
            row = frame.iloc[0]
            for scope in SCOPES:
                print(f"  {scope}: " + ", ".join(f"{name} {int(row[f'{scope}_{name}'])}"
                                                 for name in ("toplam", *CLASSES)))
            for pair in PAIRS:
                print(f"  çift {pair}: " + ", ".join(f"{name} {int(row[f'cift_{pair}_{name}'])}" for name in TRADE_CLASSES))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m vela.data.gdelt")
    sub = parser.add_subparsers(dest="komut", required=True)
    sub.add_parser("guncelle")
    trial = sub.add_parser("deneme")
    trial.add_argument("--gun", required=True)
    part = sub.add_parser("parca")
    part.add_argument("--yil", type=int, required=True)
    part.add_argument("--cikti", required=True)
    sub.add_parser("bicim")  # depodaki dosya bugünkü sütunları taşıyor mu: "tam" / "eksik" yazar (iş akışı okur)
    joined = sub.add_parser("birlestir")
    joined.add_argument("parcalar", nargs="+")
    args = parser.parse_args(argv)
    if args.komut == "deneme":
        return _trial(date.fromisoformat(args.gun))
    if args.komut == "bicim":
        frame = load()
        print("tam" if len(frame) and complete(frame) else "eksik")
        return 0
    if args.komut == "parca":
        first = max(START, date(args.yil, 1, 1))
        last = min(date(args.yil, 12, 31), _yesterday())
        started = time.monotonic()
        frame, summary = collect(master_files(first, last))
        _print_summary(f"{args.yil}", frame, summary, time.monotonic() - started)
        if frame.empty:
            return 1
        frame.reset_index().to_csv(args.cikti, index=False, date_format="%Y-%m-%d")
        return 0
    if args.komut == "birlestir":
        frame = merge(load(path=path) for path in args.parcalar)
        write(frame, default_dir() / FILE)
        short = int((frame["dosya"] < MIN_FILES).sum())
        print(f"gdelt.csv: {len(frame)} gün, {frame.index.min():%Y-%m-%d}..{frame.index.max():%Y-%m-%d}, "
              f"dosyası eksik (kullanılmayan) gün {short}")
        return 0
    entry = update()
    detail = entry["message"] or f"{entry['rows']} gün, son gün {entry['last_date']}, eklenen {entry['added']}"
    print(f"GDELT günlük olay sayıları: {entry['status']} ({detail})")
    if entry["summary"]:
        _print_summary("okunan", load(), entry["summary"], 0)
    return 1 if entry["status"] == "hata" else 0


if __name__ == "__main__":
    sys.exit(main())
