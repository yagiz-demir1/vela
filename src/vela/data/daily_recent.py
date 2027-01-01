"""Günlük serilerin (`daily_series`) son günleri, program sürümü beklemeden (G-2231).

Programla gelen `veri/makro/gunluk` dosyaları ancak haftalık öneri birleşip yeni sürüm çıkınca ilerler; Piyasa bakışındaki tahvil ve petrol
satırları bu yüzden günlerce geride kalıyordu. GitHub her gün son `DAYS` günü `kayit/takvim` dalındaki `gunluk_seriler.csv`'ye yazar
(`ekonomik-takvim.yml`), program oradan indirir. Yalnız ekrandaki satırlar okur: strateji testleri ve göstergeler programla gelen dosyayı
kullanmayı sürdürür, aynı sürüm her bilgisayarda aynı sonucu verir.

Yenileme: `python -m vela.data.daily_recent --file <dosya>` (internete çıkar).
"""

from __future__ import annotations

import argparse
import csv
import io
import os
import shutil
import tempfile
import threading
import time
import urllib.request
from collections.abc import Callable
from pathlib import Path

import pandas as pd

from vela.data import daily_series, macro
from vela.data.atomic import atomic_write_text

COLUMNS = ["series", "date", "value"]
DAYS = 400  # en uzun dönem değişimi bir yıldır
URL = "https://raw.githubusercontent.com/yagiz-demir1/vela/kayit/takvim/gunluk_seriler.csv"
STALE_HOURS = 6
RETRY_SECONDS = 1800  # indirilemeyen dosya bu kadar sonra yeniden denenir

Recent = dict[str, pd.Series]
_lock = threading.Lock()
_last_try: dict[str, float] = {}  # dosya → son deneme


def local_path() -> Path:
    """GitHub'dan indirilen dosya."""
    return Path(os.environ.get("VELA_GUNLUK_SERILER") or Path("veri") / "takvim" / "gunluk_seriler.csv")


def parse(text: str) -> Recent:
    reader = csv.DictReader(io.StringIO(text))
    if reader.fieldnames != COLUMNS:
        raise ValueError("Günlük seriler dosyası beklenen biçimde değil.")
    found: dict[str, dict[pd.Timestamp, float]] = {}
    for row in reader:
        value, item = float(row["value"]), daily_series.SERIES.get(row["series"])
        if item is None:
            continue  # yeni bir seri: eski program onu tanımaz
        if not item.bounds[0] <= value <= item.bounds[1]:  # NaN da burada kalır
            raise ValueError(f"{row['series']}: beklenen aralık dışında değer")
        found.setdefault(row["series"], {})[pd.to_datetime(row["date"], format="%Y-%m-%d")] = value
    return {name: pd.Series(values).sort_index() for name, values in found.items()}


def to_csv(recent: Recent) -> str:
    lines = [f"{name},{day:%Y-%m-%d},{float(value)!r}\n" for name, values in sorted(recent.items())
             for day, value in values[values.index > values.index[-1] - pd.Timedelta(days=DAYS)].items()]
    return ",".join(COLUMNS) + "\n" + "".join(lines)


def _read(path: Path) -> Recent:
    try:
        return parse(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return {}


def _join(values: pd.Series, recent: pd.Series | None) -> pd.Series:
    """İki serinin birleşimi; ikisinde de olan günde, son günü daha yeni olan geçerlidir (yeni sürüm, eski inmiş dosyaya ezilmesin)."""
    if recent is None or recent.empty or not values.empty and recent.index[-1] <= values.index[-1]:
        return values
    return recent.combine_first(values)


def download() -> str:
    request = urllib.request.Request(URL, headers={"User-Agent": "Vela"})
    with urllib.request.urlopen(request, timeout=8) as response:  # noqa: S310 (sabit https adresi)
        return response.read().decode("utf-8")


def refresh(fetch: Callable[[], str] | None = None) -> None:
    """Eldeki dosya eskidiyse yenisini indirir; indirilemezse ya da bozuksa eldeki kalır."""
    path = local_path()
    with _lock:  # aynı anda açılan sayfalar tek indirmeyi bekler
        now = time.time()
        if path.is_file() and now - path.stat().st_mtime < STALE_HOURS * 3600 or now - _last_try.get(str(path), 0) < RETRY_SECONDS:
            return
        _last_try[str(path)] = now
        try:
            text = (fetch or download)()
            parse(text)  # biçim yanlışsa (ör. hata sayfası) yazılmaz
            atomic_write_text(path, text, newline="")
        except Exception:  # internet yok ya da dosya bozuk: programla gelen günler gösterilir
            pass


def load(name: str) -> pd.Series:
    """Programla gelen seri ve inmiş son günleri. Programla gelen dosya bozuksa ValueError."""
    return _join(daily_series.load(name), _read(local_path()).get(name))


# ---------- kaynaklar → dosya (GitHub'daki iş) ----------

def main(argv: list[str] | None = None, fetch: Callable[[str], str] = daily_series._fetch) -> int:
    parser = argparse.ArgumentParser(description="Günlük serilerin son günlerini kaynaklardan yeniler")
    parser.add_argument("--file", required=True, type=Path)
    path = parser.parse_args(argv).file
    known = _read(path)
    with tempfile.TemporaryDirectory() as folder:  # depodaki dosyalar değişmez; okunamayan kaynağın bilinen günleri kalır
        seed = macro.default_macro_dir() / daily_series.FOLDER
        if seed.is_dir():
            shutil.copytree(seed, Path(folder) / daily_series.FOLDER)
        report = daily_series.update_all(fetch, folder)
        found = {entry["name"]: _join(daily_series.load(entry["name"], folder), known.get(entry["name"])) for entry in report}
    for entry in report:
        print(f"{entry['name']}: {entry['status']} ({entry['message']})")
    atomic_write_text(path, to_csv({name: values for name, values in found.items() if not values.empty}), newline="")
    return 1 if any(entry["status"] == "hata" for entry in report) else 0


if __name__ == "__main__":
    raise SystemExit(main())
