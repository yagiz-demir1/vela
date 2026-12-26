"""Olay kütüphanesi paketi (G-785, Yağız 13.12: "eski olaylar kütüphanede bulunsun … sonradan arşive bir şey
eklenebilir olsun"; "VIX'i de ekle, karşılaştırırken ve olayları yakalamada yardımı olur").

Gece veri hazırlamadan sonra (gizli `vela-veri`, `gece-veri.yml`) geçmişin bütün olayları tek dosyaya yazılır:

- `olay-kutuphanesi.parquet`: `events.library` satırları (faiz, makro, takvim, sert piyasa hareketi, GPR ve GDELT;
  2000'den bugüne) + haber olay arşivindeki (`headline_archive`) sınıflanmış başlıklardan çıkan olaylar + Wikipedia
  olay kaydındaki (`wiki_log`, 2005'ten bugüne) sınıflanmış maddelerden çıkan olaylar (G-799).
- `olay-kutuphanesi-icerik.json`: içerik listesi (sha256, içerik özeti, satır sayısı, kaynak başına satır, VIX özeti).
  Adı `-icerik.json` ile bittiği için program ayrı kod olmadan indirir (`pack_sync.sync`, özet denetimiyle).

Sütunlar (`COLUMNS`): `events.COLUMNS` + `source` (`veri` | `haber` | `wikipedia`), `headlines` (o gün o türde kaç
başlık), `region` (haber olayında en sık bölge, Wikipedia olayında olayın bölgesi), `vix`, `vix_regime`.

Haber olayları:
- Gün, haberin tarihidir (UTC; görüldüğü günden sonra olamaz); hafta sonu pazartesiye düşer (takvim olaylarıyla aynı).
- Aynı iş günü aynı tür **tek olaydır**; `headlines` ve `size` başlık sayısıdır. Böylece aynı olayın farklı kaynaklardan
  gelen başlıkları olay sayısını şişirmez.
- Olay kimliği (`event`, G-792) taşıyan başlıklar tek olaydır: hepsi olayın **ilk gününe** ve başlıklarının çoğunun
  türüne yazılır. Böylece günlerce süren bir olayın ardıl başlıkları her gün yeni olay açmaz; bir haftayı aşan haberin
  yeni kimliği de önceki olaya bağlanır (`_continued`, G-1384).
- Bu satırlar programın ölçümlerine girmez (G-1380, `workspace.news_events`): kütüphanede ayrı kaynak olarak durur.
- Tabloda aynı gün aynı türde olay varsa (ör. faiz artırımı) yeni satır eklenmez: o satırın `headlines` sayısı dolar
  (veri olayı haberle teyit edilmiş olur).
- `diger` ve katalogda (`events.catalog`) olmayan türler girmez; arşivin önemli bulunmayan başlıkları (G-786, genel
  kayıt) olay sayılmaz.

Wikipedia olayları (G-799; nadir türler günlük haberden yıllarca yeterli örneğe ulaşmaz, bu kayıt 20 yıl verir):
- Tür × bölge × iş günü başına en çok bir olay; hafta sonu maddesi pazartesiye düşer. Aynı konu başlığı altındaki
  ardışık iş günleri tek olaydır (ilk gün); başlıksız madde kendi gününde sayılır (`wiki_events`).
- Önem bayrağı süzgeç değildir (G-798); `diger`, `belirsiz`, elenmiş ve katalogda olmayan türler girmez.
- Ayrı satırdır: aynı gün aynı türdeki tablo ya da haber olayına katılmaz, `headlines` 0'dır. Aynı olay birden çok
  bölgede ve kaynakta görünebilir; gün sayan tüketici kaynak ve bölge üstünden tekilleştirmelidir.
- Kayıt yoksa ya da özeti tutmuyorsa gece işi durmaz, kütüphane bu olaylar olmadan yazılır (neden çıktıda).

VIX ortamı (her satırda):
- `vix`: olay gününden **önceki** iş gününün VIX kapanışı (olay günü açılmadan bilinen değer; geleceğe bakmaz).
- `vix_regime`: o değer, kendi son `REGIME_WINDOW` (5 yıl) iş gününün alt üçte birindeyse `sakin`, üst üçte birindeyse
  `gergin`, arada `normal`; `REGIME_MIN` (1 yıl) geçmiş yoksa boş. Eşikler sadece geçmişten gelir.

Korku günü denetimi (`quiet_fear_days`): VIX'in sert yükseldiği (`sert_yukselis:^VIX`) ama o gün ve bir önceki iş günü
hiçbir jeopolitik olayın ya da haber olayının bulunmadığı günler (Wikipedia olayları sayılmaz). Haber kaydı başladıktan sonraki böyle bir gün, kaydın
bir olayı kaçırmış olabileceğini gösterir. Ölçüm (gerçek tablo, 13.12): 2015 sonrası 73 VIX sıçramasının %45'inde GPR
ya da GDELT sıçraması var; rastgele günde bu oran %49, yani bu vekil ölçüler VIX sıçramalarını açıklamıyor.

Bilinen sınırlar: haber başlığı olaylarının geçmişi kaydın başladığı 13.12.2026'dan öncesini kapsamaz (Wikipedia
olayları 2005'ten başlar); şirket haberlerinde şirket adı tutulmaz (tür ve bölge var); dosya her içerik değişiminde
bütün olarak yeniden yazılır (ölçüm: ~10 bin satır 0,1 MB; yılda ~5 bin haber olayıyla 1 MB'ın altında; gerçek
Wikipedia kaydı, 19.12: 114.763 madde → 57.154 olay, ek ~0,3 MB, testi var).
"""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from vela.causal import events, headline_archive, headline_log, headlines, wiki_log
from vela.data import pack, parquet_file
from vela.data import panel as panel_mod
from vela.data.atomic import atomic_write_text, atomic_write_with

FILE = "olay-kutuphanesi.parquet"
MANIFEST = "olay-kutuphanesi-icerik.json"  # `-icerik.json` ile biter: `pack_sync.sync` kendiliğinden eşitler
VERSION = 1
COLUMNS = (*events.COLUMNS, "source", "headlines", "region", "vix", "vix_regime")
DATA, NEWS, WIKI = "veri", "haber", "wikipedia"
VIX = "close:^VIX"
SPIKE = "sert_yukselis:^VIX"
REGIME_WINDOW = 1260  # 5 yıl
REGIME_MIN = 252  # 1 yıldan az geçmişle rejim söylenmez
CALM, NORMAL, STRESSED = "sakin", "normal", "gergin"
CATEGORIES = ("type", "group", "subject", "direction", "title", "source", "region", "vix_regime")
UP_PREFIXES, DOWN_PREFIXES = ("faiz_artis", "sert_yukselis"), ("faiz_indirim", "sert_dusus")
LAST_QUIET = 5  # içerik listesinde gösterilen son sessiz korku günleri


def _typed(frame: pd.DataFrame) -> pd.DataFrame:
    """Sabit sütun sırası ve tipleri (yazılanla okunan aynı olsun)."""
    frame = frame[list(COLUMNS)].reset_index(drop=True)
    return frame.assign(date=pd.to_datetime(frame["date"]).astype("datetime64[ns]"),
                        size=frame["size"].astype("float64"), vix=frame["vix"].astype("float64"),
                        headlines=frame["headlines"].astype("int64"),
                        **{column: frame[column].astype(str) for column in COLUMNS
                           if column not in ("date", "size", "vix", "headlines")})


def vix_context(panel: pd.DataFrame, days) -> pd.DataFrame:
    """`days` için olay gününden önce bilinen VIX kapanışı ve rejimi (`vix`, `vix_regime`). Tablonun son gününden
    sonraki günlerde son bilinen kapanış kullanılır."""
    days = pd.DatetimeIndex(days)
    if VIX not in panel.columns:
        return pd.DataFrame({"vix": np.nan, "vix_regime": ""}, index=days)
    index = panel.index.union(days)
    known = panel[VIX].reindex(index).ffill().shift(1)
    window = known.rolling(REGIME_WINDOW, min_periods=REGIME_MIN)
    low, high = window.quantile(1 / 3), window.quantile(2 / 3)
    regime = pd.Series(NORMAL, index=index, dtype=object)
    regime[known < low] = CALM
    regime[known > high] = STRESSED
    regime[low.isna() | known.isna()] = ""
    return pd.DataFrame({"vix": known, "vix_regime": regime.astype(str)}).reindex(days)


def _direction(kind: str) -> str:
    prefix = kind.partition(":")[0]
    if prefix in UP_PREFIXES or prefix.endswith("_yukari"):
        return "up"
    if prefix in DOWN_PREFIXES or prefix.endswith("_asagi"):
        return "down"
    return "flat" if prefix == "faiz_sabit" else ""


def _continued(event: pd.Series, day: pd.Series) -> pd.Series:
    """G-1384: kayıt bir olayı en çok `headline_log.EVENT_LIFE` gün sürdürür, sonra aynı anahtarla yeni kimlik açar. Aynı
    anahtarın kimlikleri arasında en çok `headline_log.EVENT_DAYS` gün varsa haber sürüyordur: sonrakinin başlıkları
    ilk kimliğe yazılır, süren haber yeni bir olay günü saymaz."""
    known = event != ""
    if not known.any():
        return event
    spans = day[known].groupby(event[known]).agg(["min", "max"]).sort_values(["min", "max"])
    first: dict[str, str] = {}
    chain: dict[str, tuple[str, pd.Timestamp]] = {}  # anahtar → (süren olayın ilk kimliği, son günü)
    for name, (start, end) in zip(spans.index, spans.to_numpy()):
        key = name.partition("-")[2]
        root, last = chain.get(key, (name, start))
        if start - last > pd.Timedelta(days=headline_log.EVENT_DAYS):
            root, last = name, end
        first[name] = root
        chain[key] = (root, max(last, end))
    return event.map(lambda name: first.get(name, name))


def headline_events(rows: pd.DataFrame) -> pd.DataFrame:
    """Haber olay kaydı satırları → iş günü ve tür başına tek olay (sütunlar `COLUMNS`, VIX hariç). Aynı olay kimliğini
    (`event`, G-792) taşıyan başlıklar tek olaydır: olayın ilk gününe ve başlıklarının çoğunun türüne yazılır (ardıl
    günlerin başlıkları yeni olay günü açmaz). Kimliği olmayan başlık kendi gününde sayılır."""
    known = {row["type"]: row for row in events.catalog()}
    rows = rows[rows["type"].isin(list(known))].reset_index(drop=True)  # aşağıdaki atamalar sıra numarasıyla hizalanır
    day = pd.to_datetime(rows["date"], errors="coerce", format="%Y-%m-%d")
    seen = pd.to_datetime(rows["seen_utc"], errors="coerce", utc=True).dt.tz_localize(None).dt.normalize()
    day = day.where(seen.isna() | (day <= seen), seen)  # haber görüldüğü günden sonra olamaz
    rows, day = rows[day.notna().to_numpy()], day[day.notna()]
    day = day + pd.to_timedelta(day.dt.dayofweek.map({5: 2, 6: 1}).fillna(0), unit="D")  # hafta sonu → pazartesi
    rows = rows.assign(_day=day.to_numpy(), _key=[headlines._key(title) for title in rows["title"].astype(str)],
                       region=rows["region"].fillna("").astype(str))  # bölgesi boş satır olayı düşürmesin
    event = rows["event"].astype(object).fillna("").astype(str) if "event" in rows.columns else pd.Series("", index=rows.index)
    event = _continued(event, rows["_day"])
    if (event != "").any():
        same = rows[(event != "").to_numpy()].groupby(event[event != ""])
        rows.loc[(event != "").to_numpy(), "_day"] = same["_day"].transform("min")
        rows.loc[(event != "").to_numpy(), "type"] = same["type"].transform(lambda kinds: kinds.mode().iloc[0])
    out = []
    for (date, kind), part in rows.drop_duplicates(["_day", "type", "_key"]).groupby(["_day", "type"], sort=True):
        out.append({"date": date, "type": kind, "group": known[kind]["group"], "subject": kind.partition(":")[2],
                    "direction": _direction(kind), "size": float(len(part)), "title": known[kind]["title"],
                    "source": NEWS, "headlines": len(part), "region": part["region"].mode().iloc[0]})
    return pd.DataFrame(out, columns=[c for c in COLUMNS if not c.startswith("vix")])


def wiki_events(items: pd.DataFrame) -> pd.DataFrame:
    """Wikipedia olay kaydı maddeleri (`wiki_log`) → tür × bölge × iş günü başına en çok bir olay (sütunlar `COLUMNS`,
    VIX hariç; G-799). Olay günü, o türde ve bölgede en az bir maddesi olan iş günüdür; hafta sonu maddesi pazartesiye
    yazılır. O günün bütün maddeleri, bir önceki iş günü de aynı tür ve bölgede maddesi olan bir konu başlığının
    (`topics`) altındaysa gün yeni olay değildir: aynı konunun ardışık günleri tek olaydır, olay ilk gündür. Konu
    başlığı olmayan madde ya da yeni bir konu o günü olay yapar. `size` olay günündeki madde sayısıdır; `headlines` 0.
    Önem bayrağı (`important`) süzgeç değildir (G-798); `diger`, `belirsiz`, elenmiş ve katalogda olmayan türler girmez."""
    known = {row["type"]: row for row in events.catalog()}
    items = items[items["type"].isin(list(known))]
    day = pd.to_datetime(items["date"], errors="coerce", format="%Y-%m-%d")
    items, day = items[day.notna().to_numpy()], day[day.notna()]
    day = day + pd.to_timedelta(day.dt.dayofweek.map({5: 2, 6: 1}).fillna(0), unit="D")  # hafta sonu → pazartesi
    records = sorted(zip(items["type"].astype(str), items["region"].fillna("").astype(str), day,
                         items["topics"].fillna("").astype(str)))
    out = []
    for (kind, region), part in itertools.groupby(records, key=lambda record: record[:2]):
        last: dict[str, pd.Timestamp] = {}  # konu başlığı → bu tür ve bölgede görüldüğü son iş günü
        for date, same_day in itertools.groupby(part, key=lambda record: record[2]):
            topics = [record[3] for record in same_day]
            previous = date - pd.Timedelta(days=3 if date.dayofweek == 0 else 1)
            if not all(topic and last.get(topic) == previous for topic in topics):
                out.append({"date": date, "type": kind, "group": known[kind]["group"],
                            "subject": kind.partition(":")[2], "direction": _direction(kind),
                            "size": float(len(topics)), "title": known[kind]["title"], "source": WIKI,
                            "headlines": 0, "region": region})
            last.update(dict.fromkeys((topic for topic in topics if topic), date))
    return pd.DataFrame(out, columns=[c for c in COLUMNS if not c.startswith("vix")])


def build(panel: pd.DataFrame, news: pd.DataFrame | None = None, wiki: pd.DataFrame | None = None) -> pd.DataFrame:
    """Kütüphane: tablodaki bütün olaylar + haber olayları + Wikipedia olayları, tarih sırasıyla, VIX ortamıyla.
    Wikipedia olayları ayrı satırdır: aynı gün aynı türdeki tablo ya da haber olayına katılmaz (G-799)."""
    frame = events.library(panel).assign(source=DATA, headlines=0, region="")
    if news is not None and len(news):
        extra = headline_events(news)
        key = pd.MultiIndex.from_frame(frame[["date", "type"]])
        counts = extra.set_index(["date", "type"])["headlines"]
        frame["headlines"] = counts.reindex(key).fillna(0).astype("int64").to_numpy()
        extra = extra[~pd.MultiIndex.from_frame(extra[["date", "type"]]).isin(key)]
        if len(extra):
            frame = pd.concat([frame, extra], ignore_index=True)
    if wiki is not None and len(wiki):
        extra = wiki_events(wiki)
        if len(extra):
            frame = pd.concat([frame, extra], ignore_index=True)
    frame["date"] = pd.to_datetime(frame["date"])
    context = vix_context(panel, sorted(frame["date"].unique())).reindex(frame["date"])
    frame = frame.assign(vix=context["vix"].to_numpy(), vix_regime=context["vix_regime"].to_numpy())
    return _typed(frame.sort_values(["date", "type", "source", "region"], kind="stable"))


def quiet_fear_days(library: pd.DataFrame) -> list[pd.Timestamp]:
    """VIX'in sert yükseldiği ama o gün ve bir önceki iş günü jeopolitik ya da haber olayı olmayan günler. Wikipedia
    olayları sayılmaz: kayıt hemen her gün bir çatışma maddesi taşır; denetim haber kaydının kaçırdığı olayı arar."""
    library = library[library["source"] != WIKI]
    told = library[(library["group"] == "jeopolitik") | (library["source"] == NEWS) | (library["headlines"] > 0)]
    days = set(told["date"])
    spikes = sorted(set(library.loc[library["type"] == SPIKE, "date"]))
    return [day for day in spikes if day not in days and day - pd.offsets.BDay(1) not in days]


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(folder: str | os.PathLike, library: pd.DataFrame, *, now=None) -> list[str]:
    """Kütüphaneyi ve içerik listesini yazar; yazılan dosya adlarını döner. İçerik önceki listedekiyle aynıysa hiçbir
    şey yazılmaz (dosya yerelde olmasa da: GitHub makinesi sadece içerik listesini indirir)."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    library = _typed(library)
    content = hashlib.sha256(library.to_csv(index=False).encode("utf-8")).hexdigest()
    if pack.read_manifest(folder, MANIFEST)["files"].get(FILE, {}).get("content") == content:
        return []
    path = folder / FILE
    stored = library.astype({column: "category" for column in CATEGORIES})
    atomic_write_with(path, lambda temp: stored.to_parquet(temp, index=False, engine="pyarrow", compression="zstd",
                                                           compression_level=9))
    stamp = pd.Timestamp(now if now is not None else pd.Timestamp.now(tz="UTC").tz_localize(None))
    quiet = quiet_fear_days(library)
    manifest = {
        "version": VERSION, "date": stamp.strftime("%Y-%m-%d"), "updated": stamp.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "rows": len(library), "types": int(library["type"].nunique()),
        "first": library["date"].min().strftime("%Y-%m-%d") if len(library) else "",
        "last": library["date"].max().strftime("%Y-%m-%d") if len(library) else "",
        "sources": {name: int(count) for name, count in sorted(library["source"].value_counts().items())},
        "vix": {"spikes": int((library["type"] == SPIKE).sum()), "quiet": len(quiet),
                "last_quiet": [day.strftime("%Y-%m-%d") for day in quiet[-LAST_QUIET:]]},
        "files": {FILE: {"sha256": _sha(path), "content": content, "bytes": path.stat().st_size,
                         "rows": len(library)}}}
    atomic_write_text(folder / MANIFEST, json.dumps(manifest, ensure_ascii=False, indent=1), newline="")
    return [FILE, MANIFEST]


def read(folder: str | os.PathLike) -> pd.DataFrame:
    """İndirilmiş kütüphane. Paket yoksa boş tablo; dosya eksikse ya da özeti listeyle tutmuyorsa `Corrupt`."""
    folder = Path(folder)
    entry = pack.read_manifest(folder, MANIFEST)["files"].get(FILE)
    if not entry:
        return _typed(pd.DataFrame(columns=list(COLUMNS)))
    path = folder / FILE
    if not path.is_file() or _sha(path) != entry.get("sha256"):
        raise headline_archive.Corrupt(f"{FILE}: özet tutmuyor ya da dosya yok")
    return _typed(parquet_file.read(path))


def _wiki(folder: str | None) -> tuple[pd.DataFrame | None, dict]:
    """Wikipedia kaydı ve çıktıdaki özeti. Kayıt okunamazsa (özeti tutmayan dosya, `wiki_log.Corrupt`) gece işi durmaz:
    kütüphane bu olaylar olmadan yazılır, neden özete girer."""
    if not folder:
        return None, {}
    try:
        items = wiki_log.read(folder)
    except Exception as error:  # noqa: BLE001 — kayıt bozuksa sadece bu kaynak eksik kalır
        return None, {"error": f"{type(error).__name__}: {error}"[:300]}
    return items, {"items": len(items)}


def main(argv: list[str] | None = None) -> int:
    """GitHub Actions girişi (gece veri hazırlamadan sonra). Çıkış kodu: 0 tamam, 1 tablo okunamadı ya da yazılamadı."""
    parser = argparse.ArgumentParser(description="Hizalı tablodan ve haber arşivinden olay kütüphanesi paketini yazar.")
    parser.add_argument("--tablo", required=True, help="hizalı tablo (hizali.parquet)")
    parser.add_argument("--haber", help="haber olay arşivi klasörü (yoksa sadece tablo olayları)")
    parser.add_argument("--wiki", help="Wikipedia olay kaydı klasörü (yoksa ya da okunamazsa bu olaylar olmadan)")
    parser.add_argument("--cikti", required=True, help="paket klasörü (önceki içerik listesi buradaysa aynı içerik yazılmaz)")
    args = parser.parse_args(argv)
    try:
        panel = panel_mod.read(args.tablo)
        news = headline_archive.read(args.haber, important=True) if args.haber else None  # olay = önemli başlık
        wiki, report = _wiki(args.wiki)
        library = build(panel, news, wiki)
        if wiki is not None:
            report["events"] = int((library["source"] == WIKI).sum())
        written = write(args.cikti, library)
        if written and len(read(args.cikti)) != len(library):  # yazılan dosya özetiyle birlikte geri okunabilmeli
            raise ValueError("yazılan dosya geri okunamadı")
    except Exception as error:  # noqa: BLE001 — gece işi bu adım yüzünden durmasın; neden çıktıda
        print(json.dumps({"error": f"{type(error).__name__}: {error}"[:500]}, ensure_ascii=False))
        return 1
    quiet = quiet_fear_days(library)
    print(json.dumps({"written": written, "rows": len(library), "types": int(library["type"].nunique()),
                      "sources": {name: int(count) for name, count in sorted(library["source"].value_counts().items())},
                      "vix_spikes": int((library["type"] == SPIKE).sum()), "quiet_fear_days": len(quiet),
                      "last_quiet": [day.strftime("%Y-%m-%d") for day in quiet[-LAST_QUIET:]],
                      **({"wiki": report} if args.wiki else {})}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
