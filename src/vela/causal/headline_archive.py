"""Haber olay arşivi (G-783, Yağız 13.12: "önemli olan optimize ve iyi çalışan bir arşiv sistemi").

Haber olay kaydı (`headline_log`, tek büyüyen CSV) arşive aylık dosyalar olarak yazılır:

- `haber-olaylari-YYYY-AA.parquet`: o ay **görülen** (`seen_utc`) satırlar, zstd sıkıştırmalı. Satır ilk görüldüğü aya
  yazıldığı için bir çalışmada sadece içinde bulunulan ayın dosyası değişir; eski aylar hiç yeniden yazılmaz.
- `haber-olaylari-icerik.json`: içerik listesi; dosya başına `sha256` (bayt özeti: indiren doğrular), `content` (satır
  içeriğinin özeti: değişmediyse dosya yeniden yazılmaz ve yüklenmez), `bytes`, `rows`, `first`, `last`.

Barınma: gizli `vela-veri` deposunun `veri-paketi` sürümü (dal değil: her yeniden yazımda ikili dosya depo geçmişini
büyütürdü). Program tarafında ayrı indirme kodu yok: `pack_sync.sync` sürümdeki her `*-icerik.json` listesini eşitler,
sadece sha256'sı değişen dosyayı indirir ve özeti tutmayan dosyayı yazmaz.

Kurallar:
- Arşiv kayıttan türetilir (`add` aynı satırları ikinci kez eklemez): CSV kaynak, arşiv hızlı okunan kopyadır. Bir ayın
  içinde aynı başlık (katlanmış, `headlines._key`) bir kez yer alır; ilk görülen kalır.
- `add` eski ay dosyaları yerelde olmasa da çalışır (GitHub makinesi sadece içerik listesini indirir): içerik özeti
  listedekiyle aynı olan ay atlanır. Değişen ayın dosyası yerelde yoksa o ay kayıttaki satırlardan yeniden kurulur.
- `verify` her dosyanın bayt özetini listeyle karşılaştırır; `read` özeti tutmayan dosyayı okumaz (hata verir).
- G-786: arşiv genel kaydın bütün satırlarını tutar; `important` sütunu önemli kayıttakileri ayırır ("1" / "0").
  G-1655, G-1656 (26.12.2026): gereksiz başlık artık genel kayda girmez; "0" satırlar çoğunlukla o tarihten eskidir.
  Bu sütundan önce yazılmış dosyaların bütün satırları önemlidir ("1" sayılır).
- G-819 (önem kuralı): `orgs` sütunu satırın olayını kaç farklı kuruluşun yazdığını tutar (`headline_log.breadth`;
  olayı olmayan satırda "0"). Olay önemlidir ⇔ sayı ≥ `headline_log.IMPORTANT_ORGS`; sayı saklandığı için eşik
  değişince arşiv yeniden yazılmaz. Modelin işareti `important` sütununda ayrı durur. Sayı `add`'e verilen satırlar
  içinde hesaplanır (taramada son ayların tamamı: ay sınırını aşan olay iki dosyada da aynı sayıyı alır). Biçim
  sadece eklemeyle büyür: eski sürüm program bildiği sütunları seçer; bu sütundan önce yazılmış dosyada sayı "0"dır
  ve ay kayıttan yeniden kurulunca dolar.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

import pandas as pd

from vela.causal import headline_log, headlines
from vela.data import parquet_file
from vela.data.atomic import atomic_write_text, atomic_write_with

PAST = "gecmis"  # `model` sütunu (G-1983): geriye dönük eklenen haber; yalnız günü bilinir, saati değil
MANIFEST = "haber-olaylari-icerik.json"  # `-icerik.json` ile biter: `pack_sync.sync` kendiliğinden eşitler
PREFIX = "haber-olaylari-"
VERSION = 1
CATEGORIES = ("source", "topic", "region", "type", "model", "prompt_version", "important", "orgs")  # az farklı değer: sözlük kodlaması
BREADTH = "orgs"  # G-819: satırın olayını yazan farklı kuruluş sayısı (metin); kayıtta yoktur, arşive işlenirken hesaplanır
COLUMNS = (*headline_log.ALL_COLUMNS, BREADTH)


class Corrupt(Exception):
    """Arşiv dosyasının özeti içerik listesiyle tutmuyor ya da dosya yok."""


class Shrunk(Exception):
    """Bir ay, içerik listesindekinden izin verilenden fazla satır eksik yazılacaktı (G-802); hiçbir dosya yazılmadı."""


def month_file(month: str) -> str:
    return f"{PREFIX}{month}.parquet"


def read_manifest(folder: str | os.PathLike) -> dict:
    try:
        manifest = json.loads((Path(folder) / MANIFEST).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"version": VERSION, "files": {}}
    return manifest if isinstance(manifest, dict) and isinstance(manifest.get("files"), dict) else {
        "version": VERSION, "files": {}}


def _sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def manifest_sha(folder: str | os.PathLike) -> str:
    """İçerik listesinin bayt özeti; liste yoksa boş (G-1656: yazılan liste sürüme yüklenmiş mi)."""
    path = Path(folder) / MANIFEST
    return _sha(path) if path.is_file() else ""


def _content(table: pd.DataFrame) -> str:
    """Satır içeriğinin özeti (dosya baytlarından bağımsız)."""
    return hashlib.sha256(table.to_csv(index=False).encode("utf-8")).hexdigest()


def _full(frame: pd.DataFrame) -> pd.DataFrame:
    """Sabit sütunlar, düz metin; `important` sütunu olmayan (G-786 öncesi) satırlar önemlidir, `event` sütunu olmayan
    (G-792 öncesi) satırların olay kimliği boştur."""
    if "important" not in frame.columns:
        frame = frame.assign(important="1")
    frame = frame.assign(event=frame["event"].astype(object).fillna("") if "event" in frame.columns else "")
    if BREADTH not in frame.columns:  # G-819 öncesi dosya ya da kayıt satırı: sayı henüz hesaplanmadı
        frame = frame.assign(**{BREADTH: "0"})
    return frame[list(COLUMNS)].astype(str)


def _tidy(frame: pd.DataFrame) -> pd.DataFrame:
    """Bir ayın satırları: ilk görülen üstte, aynı başlık bir kez, sabit sütun sırası, düz metin."""
    frame = _full(frame)
    frame = frame.assign(_key=[headlines._key(title) for title in frame["title"]])
    frame = frame.sort_values(["seen_utc", "published_utc", "url"], kind="stable").drop_duplicates("_key")
    return frame.drop(columns="_key").reset_index(drop=True)


def _write(path: Path, table: pd.DataFrame) -> None:
    stored = table.astype({column: "category" for column in CATEGORIES})
    atomic_write_with(path, lambda temp: stored.to_parquet(temp, index=False, engine="pyarrow", compression="zstd",
                                                           compression_level=9))


def _read_file(path: Path) -> pd.DataFrame:
    return _full(parquet_file.read(path))


def add(folder: str | os.PathLike, rows: pd.DataFrame, *, now=None, complete: bool = False,
        status: dict | None = None, allow_shrink: int | None = None, traces: pd.DataFrame | None = None,
        empty: tuple[str, ...] = ()) -> list[str]:
    """Kayıt satırlarını arşive işler; yazılan dosyaların adlarını döner (içerik listesi dahil; değişiklik yoksa boş).
    Görülme zamanı okunamayan satır atlanır. `complete` (G-791): verilen satırlar o ayların **tamamıdır** (genel
    kayıttan); ay dosyası üstüne eklenmeden yeniden kurulur, böylece yeniden sınıflanan satır yeni etiketiyle yazılır
    ve kayıttan çıkarılan satır arşivden de çıkar. Verilmeyen aylara iki durumda da dokunulmaz.

    G-802: `status` (tarama durumu, `scan_health.status`) içerik listesinin `status` anahtarına yazılır; verilmezse
    listedeki korunur, değiştiyse ay dosyası değişmese de liste yeniden yazılır. `allow_shrink` verilirse bir ayın
    satır sayısı listedekinden en çok o kadar küçülebilir; fazlasında `Shrunk` (hiçbir dosya yazılmaz): sürümdeki
    dosyanın geçmişi yoktur, kırpılmış bir kayıt dosyası arşivi sessizce küçültmesin. `traces` (G-1656): kaydedilmeyen
    önemsiz başlıkların olay izleri; `orgs` sayısına katılır. `empty` (G-2222): kayıtta hiç satırı kalmayan aylar; içerik
    listesinden çıkar."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    manifest = read_manifest(folder)
    files = dict(manifest["files"])
    rows = _full(rows)
    rows = rows.assign(**{BREADTH: headline_log.breadth(rows, traces)})  # G-819: verilen satırların bütününde, aya bölmeden önce
    seen = pd.to_datetime(rows["seen_utc"], errors="coerce", utc=True)
    rows, months = rows[seen.notna().to_numpy()], seen[seen.notna()].dt.strftime("%Y-%m")
    changed = []
    for month, part in rows.groupby(months.to_numpy(), sort=True):
        name = month_file(month)
        path = folder / name
        old = files.get(name)
        if not complete and old and path.is_file() and _sha(path) == old.get("sha256"):  # yerelde sağlam: üstüne eklenir
            part = pd.concat([_read_file(path), part], ignore_index=True)
        table = _tidy(part)
        content = _content(table)
        if old and old.get("content") == content:
            continue
        changed.append((name, path, table, content, int(old.get("rows") or 0) if old else 0))
    given = set(months)
    gone = [name for month in empty if month not in given and (name := month_file(month)) in files]
    if allow_shrink is not None:
        shrunk = [f"{name}: {files[name]['rows']} satır yerine 0" for name in gone if int(files[name]["rows"]) > allow_shrink]
        shrunk += [f"{name}: {before} satır yerine {len(table)}" for name, _, table, _, before in changed
                  if len(table) < before - allow_shrink]
        if shrunk:
            raise Shrunk("arşiv ayı küçülecekti, yazılmadı (" + "; ".join(shrunk) + ")")
    for name in gone:
        del files[name]
    written = []
    for name, path, table, content, _ in changed:
        _write(path, table)
        files[name] = {"sha256": _sha(path), "content": content, "bytes": path.stat().st_size, "rows": len(table),
                       "first": table["seen_utc"].min(), "last": table["seen_utc"].max()}
        written.append(name)
    kept = manifest.get("status") if status is None else status
    if not written and not gone and (not files or kept == manifest.get("status")):
        return []
    stamp = pd.Timestamp(now if now is not None else pd.Timestamp.now(tz="UTC").tz_localize(None))
    manifest = {"version": VERSION, "date": stamp.strftime("%Y-%m-%d"), "updated": stamp.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "rows": sum(entry["rows"] for entry in files.values()), "files": dict(sorted(files.items())),
                **({} if kept is None else {"status": kept})}
    atomic_write_text(folder / MANIFEST, json.dumps(manifest, ensure_ascii=False, indent=1), newline="")
    for name in gone:  # liste yazıldıktan sonra: yazılamazsa eski liste eksik dosya göstermesin
        (folder / name).unlink(missing_ok=True)
    return [*written, MANIFEST]


def verify(folder: str | os.PathLike) -> list[str]:
    """Özeti içerik listesiyle tutmayan ya da eksik dosyalar (boş liste: arşiv sağlam)."""
    folder = Path(folder)
    return [name for name, entry in read_manifest(folder)["files"].items()
            if not (folder / name).is_file() or _sha(folder / name) != entry.get("sha256")]


def read(folder: str | os.PathLike, *, since: str | None = None, until: str | None = None,
         important: bool = False) -> pd.DataFrame:
    """Arşivin satırları (ilk görülen üstte). `since` / `until` ("YYYY-AA-GG", haber tarihi `date`, dahil) verilirse
    sadece o ayları kapsayabilecek dosyalar açılır; `important`: sadece önemli başlıklar. Arşiv yoksa boş tablo; bozuk
    dosyada `Corrupt`."""
    folder = Path(folder)
    parts = []
    for name, entry in read_manifest(folder)["files"].items():
        # haber tarihi görülme zamanından en çok iki gün eski (48 saatlik akış penceresi) ya da bir gün ileri (akışın
        # ileri tarihli başlığı, `headlines.collect`) olabilir: ay süzgecinde iki yönde pay bırakılır
        if since and str(entry.get("last", ""))[:10] < str(pd.Timestamp(since) - pd.Timedelta(days=2))[:10]:
            continue
        if until and str(entry.get("first", ""))[:10] > str(pd.Timestamp(until) + pd.Timedelta(days=3))[:10]:
            continue
        path = folder / name
        if not path.is_file() or _sha(path) != entry.get("sha256"):
            raise Corrupt(f"{name}: özet tutmuyor ya da dosya yok")
        parts.append(_read_file(path))
    if not parts:
        return pd.DataFrame(columns=list(COLUMNS))
    frame = pd.concat(parts, ignore_index=True)
    if important:
        frame = frame[frame["important"] == "1"]
    if since:
        frame = frame[frame["date"] >= since]
    if until:
        frame = frame[frame["date"] <= until]
    return frame.reset_index(drop=True)
