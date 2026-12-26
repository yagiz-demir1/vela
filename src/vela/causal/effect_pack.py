"""Önceden hesaplanmış olay etkileri (G-787, Yağız 13.12: "ilişki istatistiği kısmı için büyük kısmını önceden
arşivlemiş ve tamamlamış olalım … çok derin aramalar sadece spesifik hisse düzeyinde istenince yapılır").

Her olay türü (en az `step.MIN_SAMPLE` örneği olan) × tablodaki her fiyat serisi için `analog.event_effect` ölçümü
(`permutations=0`: hisse görünümü ve Sektör/Makro bölümleriyle aynı analitik p) ayda bir GitHub'da hesaplanır ve
`veri-paketi` sürümüne yazılır. Programın tek hedef için hesapladığı sayılarla **aynıdır** (testi var); kazanç, tek
bilgisayarda dakikalar süren enine sorunun ("bu olay türü en çok hangi serileri oynattı?") hazır gelmesidir.

Dosyalar (içerik listesi `olay-etkileri-icerik.json`, `pack_sync.sync` kendiliğinden indirir):
- `olay-etkileri.parquet` (`COLUMNS`): hedef, tür, `after` (pencere D+1 kapanışında mı başlar), `measure` (`yon`:
  yükselme sıklığı; `buyukluk`: büyük hareket sıklığı), `days` (1, 5, 20), `n`, `hits`, `median_event`, `p_raw`.
  Sadece n ≥ `step.MIN_SAMPLE` satırlar. Hedefe göre sıralı: tek hedef okunurken diğer satır grupları atlanır.
- `olay-etkileri-taban.parquet` (`BASE_COLUMNS`): hedef × pencere başına taban oran ve taban ortanca (olay türünden
  bağımsızdır; her satırda yinelenmesin diye ayrı).
`join` ikisini birleştirir: `rate` = hits / n, `lift` = rate − base_rate.

Şans düzeltmesi pakette **yapılmaz**: `p_raw` ham değerdir. Düzeltme sorulan soruya göre kurulur (tek hedefin bütün
türleri, tek türün bütün serileri…) ve okuyan taraf yapar (`trials.benjamini_hochberg`). İçerik listesindeki `clear`,
bütün tablonun tek aile sayılmasıyla geçen satır sayısıdır: tablonun tamamına bakıp en iyi satırları seçen biri için
doğru ölçü odur.

Bilinen sınırlar: ölçümler tepki ölçümüdür (bkz. `analog`), nedensellik kanıtı değildir; aynı piyasanın serileri
birlikte hareket eder, aynı türde birçok serinin birlikte belirgin çıkması bağımsız kanıt sayılmaz; p_raw 32 bit
saklanır (1e-38'den küçük değer 0 okunur). VIX rejimine göre ayrım yok (koşullu taban oran ayrı tasarım ister).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pandas as pd

from vela.causal import analog, events, headline_archive, sectors, step, trials
from vela.data import pack, parquet_file
from vela.data import panel as panel_mod
from vela.data.atomic import atomic_write_text, atomic_write_with

FILE = "olay-etkileri.parquet"
BASE_FILE = "olay-etkileri-taban.parquet"
MANIFEST = "olay-etkileri-icerik.json"  # `-icerik.json` ile biter: `pack_sync.sync` kendiliğinden eşitler
VERSION = 1
DIRECTION, SIZE = "yon", "buyukluk"
MEASURES = ((DIRECTION, "windows", "p_up"), (SIZE, "magnitude", "rate"))
KEY = ("target", "after", "measure", "days")
COLUMNS = ("target", "type", "after", "measure", "days", "n", "hits", "median_event", "p_raw")
BASE_COLUMNS = (*KEY, "base_rate", "median_base")
ROW_GROUP = 50_000
_STATE: dict = {}  # işçi süreçlerinde: tablo, kütüphane, türler


def _typed(frame: pd.DataFrame, columns: tuple[str, ...]) -> pd.DataFrame:
    frame = frame[list(columns)].reset_index(drop=True)
    kinds = {"after": "bool", "days": "int16", "n": "int32", "hits": "int32", "median_event": "float32",
             "p_raw": "float32", "base_rate": "float64", "median_base": "float64"}
    return frame.astype({column: kinds.get(column, "str") for column in columns})


def kinds(library: pd.DataFrame) -> list[str]:
    """Ölçülen olay türleri: geçmişte en az `step.MIN_SAMPLE` örneği olanlar (ad sırasıyla)."""
    return sorted(row["type"] for row in events.summary(library) if row["enough"])


def targets(panel: pd.DataFrame) -> list[str]:
    """Ölçülen seriler: tablodaki bütün fiyat sütunları (hisse, endeks, emtia, döviz, sektör serisi)."""
    return [column for column in panel.columns if column.startswith("close:")]


def _one(panel: pd.DataFrame, library: pd.DataFrame, names: list[str], target: str) -> tuple[list[tuple], list[tuple]]:
    """Bir hedefin satırları ve taban satırları. Hedefin kendi sert hareketi neden sayılmaz (hisse görünümüyle aynı)."""
    prepared = analog.target_outcomes(panel, target)
    base = []
    for (days, after), (valid, big) in prepared.items():
        base.append((target, after, DIRECTION, days, float((valid > 0).mean()) if len(valid) else float("nan"),
                     float(valid.median()) if len(valid) else float("nan")))
        size = valid.reindex(big.index).abs()
        base.append((target, after, SIZE, days, float(big.mean()) if len(big) else float("nan"),
                     float(size.median()) if len(size) else float("nan")))
    rows, symbol = [], target[len("close:"):]
    for kind in names:
        if kind.partition(":")[2] == symbol:
            continue
        effect = analog.event_effect(panel, library, kind, target, permutations=0, prepared=prepared)
        for after, block in ((False, effect), (True, effect["after"])):
            for name, key, rate in MEASURES:
                rows += [(target, kind, after, name, window["days"], window["n"], round(window[rate] * window["n"]),
                          window["median_event"], window["p_raw"])
                         for window in block[key] if window["n"] >= step.MIN_SAMPLE]
    return rows, base


def _start(panel: pd.DataFrame, library: pd.DataFrame, names: list[str]) -> None:
    _STATE.update(panel=panel, library=library, names=names)


def _work(target: str) -> tuple[list[tuple], list[tuple]]:
    return _one(_STATE["panel"], _STATE["library"], _STATE["names"], target)


def measure(panel: pd.DataFrame, library: pd.DataFrame, *, targets: list[str] | None = None,
            workers: int = 1) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(satırlar `COLUMNS`, taban `BASE_COLUMNS`), hedef sırasıyla. `targets` verilmezse bütün fiyat serileri;
    tabloda olmayan hedef `ValueError`. `workers` > 1: hedefler ayrı süreçlerde ölçülür (sonuç aynıdır)."""
    chosen = list(targets) if targets is not None else globals()["targets"](panel)
    for target in chosen:
        analog._check_target(panel, target)
    names = kinds(library)
    if workers > 1 and len(chosen) > 1:
        with ProcessPoolExecutor(max_workers=workers, initializer=_start, initargs=(panel, library, names)) as pool:
            parts = list(pool.map(_work, chosen, chunksize=max(1, len(chosen) // (workers * 8))))
    else:
        parts = [_one(panel, library, names, target) for target in chosen]
    rows = pd.DataFrame([row for part, _ in parts for row in part], columns=list(COLUMNS))
    base = pd.DataFrame([row for _, part in parts for row in part], columns=list(BASE_COLUMNS))
    return _typed(rows, COLUMNS), _typed(base, BASE_COLUMNS)


def join(rows: pd.DataFrame, base: pd.DataFrame) -> pd.DataFrame:
    """Satırlar + taban: `rate`, `base_rate`, `lift`, `median_base` eklenir (ekranda gösterilen alanlar)."""
    table = rows.merge(base, on=list(KEY), how="left", validate="many_to_one")
    rate = table["hits"] / table["n"]
    return table.assign(rate=rate, lift=rate - table["base_rate"])


def _content(frame: pd.DataFrame) -> str:
    return hashlib.sha256(pd.util.hash_pandas_object(frame, index=False).to_numpy().tobytes()).hexdigest()


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(folder: str | os.PathLike, rows: pd.DataFrame, base: pd.DataFrame, *, now=None,
          table_day: str = "") -> list[str]:
    """İki dosyayı ve içerik listesini yazar; yazılan adları döner. İçerik önceki listedekiyle aynıysa hiçbir şey
    yazılmaz (dosyalar yerelde olmasa da). `table_day`: ölçümün yapıldığı tablonun son günü."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    rows, base = _typed(rows, COLUMNS), _typed(base, BASE_COLUMNS)
    contents = {FILE: _content(rows), BASE_FILE: _content(base)}
    old = pack.read_manifest(folder, MANIFEST)["files"]
    if all(old.get(name, {}).get("content") == content for name, content in contents.items()):
        return []
    files = {}
    for name, frame, categories in ((FILE, rows, ("target", "type", "measure")), (BASE_FILE, base, ("target", "measure"))):
        stored = frame.astype({column: "category" for column in categories})
        atomic_write_with(folder / name, lambda temp, stored=stored: stored.to_parquet(
            temp, index=False, engine="pyarrow", compression="zstd", compression_level=9, row_group_size=ROW_GROUP))
        files[name] = {"sha256": _sha(folder / name), "content": contents[name], "bytes": (folder / name).stat().st_size,
                       "rows": len(frame)}
    passed, _ = trials.benjamini_hochberg(rows["p_raw"].astype("float64").tolist())
    stamp = pd.Timestamp(now if now is not None else pd.Timestamp.now(tz="UTC").tz_localize(None))
    manifest = {"version": VERSION, "date": stamp.strftime("%Y-%m-%d"), "updated": stamp.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "table_day": table_day, "rows": len(rows), "targets": int(base["target"].nunique()),
                "types": int(rows["type"].nunique()), "q": trials.Q, "clear": int(sum(passed)), "files": files}
    atomic_write_text(folder / MANIFEST, json.dumps(manifest, ensure_ascii=False, indent=1), newline="")
    return [FILE, BASE_FILE, MANIFEST]


def read(folder: str | os.PathLike, *, target: str | None = None, kind: str | None = None) -> pd.DataFrame:
    """İndirilmiş tablo, tabanla birleşik (`join`). `target` / `kind` verilirse sadece o hedefin / türün satırları
    (dosyadan süzülerek okunur). Paket yoksa boş tablo; dosya eksikse ya da özeti tutmuyorsa `Corrupt`."""
    folder = Path(folder)
    entries = pack.read_manifest(folder, MANIFEST)["files"]
    if FILE not in entries or BASE_FILE not in entries:
        return join(_typed(pd.DataFrame(columns=list(COLUMNS)), COLUMNS),
                    _typed(pd.DataFrame(columns=list(BASE_COLUMNS)), BASE_COLUMNS))
    for name in (FILE, BASE_FILE):
        if not (folder / name).is_file() or _sha(folder / name) != entries[name].get("sha256"):
            raise headline_archive.Corrupt(f"{name}: özet tutmuyor ya da dosya yok")
    wanted = [(column, "==", value) for column, value in (("target", target), ("type", kind)) if value]
    rows = parquet_file.read(folder / FILE, filters=wanted or None)
    base = parquet_file.read(folder / BASE_FILE, filters=[("target", "==", target)] if target else None)
    return join(_typed(rows, COLUMNS), _typed(base, BASE_COLUMNS))


def main(argv: list[str] | None = None) -> int:
    """GitHub Actions girişi (aylık). Çıkış kodu: 0 tamam, 1 tablo okunamadı ya da yazılamadı."""
    parser = argparse.ArgumentParser(description="Her olay türü × her seri için olay etkisi tablosunu yazar.")
    parser.add_argument("--tablo", required=True, help="hizalı tablo (hizali.parquet)")
    parser.add_argument("--cikti", required=True, help="paket klasörü (önceki içerik listesi buradaysa aynı içerik yazılmaz)")
    parser.add_argument("--semboller", help="sembol dosyası: verilirse sektör serileri de ölçülür")
    parser.add_argument("--is", dest="workers", type=int, default=os.cpu_count() or 1, help="aynı anda çalışan süreç")
    parser.add_argument("--hedef", action="append", help="sadece bu seri(ler) (deneme için; yinelenebilir)")
    args = parser.parse_args(argv)
    try:
        panel = panel_mod.read(args.tablo)
        if args.semboller:
            from vela.data.symbols import load_symbols

            panel = sectors.add_sector_series(panel, load_symbols(args.semboller), min_members=3)
        rows, base = measure(panel, events.library(panel), targets=args.hedef, workers=args.workers)
        written = write(args.cikti, rows, base, table_day=panel.index.max().strftime("%Y-%m-%d"))
        if written and len(read(args.cikti)) != len(rows):  # yazılan dosyalar özetleriyle geri okunabilmeli
            raise ValueError("yazılan dosya geri okunamadı")
    except Exception as error:  # noqa: BLE001 — neden çıktıda görünür
        print(json.dumps({"error": f"{type(error).__name__}: {error}"[:500]}, ensure_ascii=False))
        return 1
    print(json.dumps({"written": written, "rows": len(rows), "targets": int(base["target"].nunique()),
                      "types": int(rows["type"].nunique())}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
