"""BIST şirketlerinin KAP bildirim başlıkları, Ekim 2021'den beri (G-1950).

`kap.py` yalnız son günleri okur; geçmişi bu dosya taşır. Bir kez hazırlandı, devamı başlık arşivinden gelir
(`company_filings.read` ikisini birleştirir). Program KAP'a geçmiş için sormaz.

- Dosya: `kap-bildirimler.csv.gz` (`COLUMNS`): zaman UTC, KAP'ın konusu ve tek satırlık özeti ayrı sütunda; metin yok. Her gün gelen
  işlem bildirimleri (`company_filings.ROUTINE`) girmez.
- Yeri: gizli `vela-veri` deposunun `veri-paketi` sürümü; giriş yapmış hesap fiyat paketiyle birlikte indirir (`pack_sync`). KAP
  bildirimlerin yeniden dağıtımı için yazılı bir koşul yayımlamıyor: bu yüzden dosya herkese açık depoya ve programa konmaz.
- Yeniden hazırlama: `python -m vela.data.kap_history --out <klasör>` (~150 istek, `PAUSE` sn arayla). KAP geri çevirirse durur.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import json
import time
from collections.abc import Callable, Iterable
from pathlib import Path

import pandas as pd

from vela.data import kap
from vela.data.atomic import atomic_write_text, atomic_write_with

FILE = "kap-bildirimler.csv.gz"
MANIFEST = "kap-icerik.json"
COLUMNS = ("symbol", "at", "index", "subject", "summary")
FIRST_DAY = "2021-10-01"
CLASSES = {"ODA": 10, "FR": 30}  # özel durum açıklaması, finansal rapor → bir istekte kaç gün
ROW_LIMIT = 2000  # KAP bir cevapta en çok bu kadar satır verir
PAUSE = 6.0

Row = tuple[str, str, int, str, str]


def collect(first: pd.Timestamp, last: pd.Timestamp, kind: str, post: kap.Post, wait: Callable[[float], None] = time.sleep) -> list[dict]:
    """`first`–`last` arasının KAP satırları. Kesilmiş cevapta aralık ikiye bölünür."""
    query = {**kap.body(last), "fromDate": f"{first:%Y-%m-%d}", "toDate": f"{last:%Y-%m-%d}", "disclosureClass": kind}
    found = json.loads(post(kap.QUERY_URL, query))
    wait(PAUSE)
    if not isinstance(found, list):
        raise ValueError("KAP cevabı liste değil")
    if len(found) < ROW_LIMIT:
        return found
    if first >= last:
        raise ValueError(f"KAP {last:%Y-%m-%d} gününün cevabını kesti")
    middle = first + pd.Timedelta(days=(last - first).days // 2)
    return collect(first, middle, kind, post, wait) + collect(middle + pd.Timedelta(days=1), last, kind, post, wait)


def rows(found: Iterable[dict], symbols: set[str]) -> list[Row]:
    """KAP satırları → `COLUMNS`. Aynı bildirim bir şirkette bir kez; zamanı okunamayan ve `ROUTINE` olan atılır."""
    from vela.data.company_filings import ROUTINE

    out: dict[tuple[str, int], Row] = {}
    for row in found:
        subject, summary = (" ".join(str(row.get(name) or "").split()) for name in ("subject", "summary"))
        owners = {f"{code.strip().upper()}.IS" for code in str(row.get("stockCodes") or "").split(",")} & symbols
        if not owners or not subject or ROUTINE.match(subject):
            continue
        at = kap.published_utc(row.get("publishDate"))
        if at:
            index = int(row["disclosureIndex"])
            out |= {(symbol, index): (symbol, at, index, subject, summary) for symbol in owners}
    return sorted(out.values())


def write(folder: str | Path, table: list[Row], day: str) -> None:
    """Dosya ve içerik listesi (`pack_sync` sha256'yı denetler)."""
    text = io.StringIO()
    writer = csv.writer(text, lineterminator="\n")
    writer.writerow(COLUMNS)
    writer.writerows(table)
    data = gzip.compress(text.getvalue().encode("utf-8"), mtime=0)
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    atomic_write_with(folder / FILE, lambda temp: Path(temp).write_bytes(data))
    manifest = {"version": 1, "date": day, "symbols": len({row[0] for row in table}),
                "files": {FILE: {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data), "rows": len(table)}}}
    atomic_write_text(folder / MANIFEST, json.dumps(manifest, ensure_ascii=False, indent=1), newline="")


def read(folder: str | Path) -> dict[str, list[dict]]:
    """Sembol → `COLUMNS` sözlükleri, eskiden yeniye."""
    found: dict[str, list[dict]] = {}
    with gzip.open(Path(folder) / FILE, "rt", encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            found.setdefault(row["symbol"], []).append(row)
    return found


def bist_stocks() -> set[str]:
    from vela.data.symbols import load_symbols

    table = load_symbols()
    return set(table[(table["exchange"] == "BIST") & (table["asset_class"] == "hisse")]["symbol"])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="BIST şirketlerinin KAP bildirim geçmişini hazırlar")
    parser.add_argument("--out", required=True, type=Path)
    folder = parser.parse_args(argv).out
    today = pd.Timestamp.now(tz=kap.ZONE).tz_localize(None).normalize()
    found: list[dict] = []
    for kind, step in CLASSES.items():
        for first in pd.date_range(FIRST_DAY, today, freq=f"{step}D"):
            last = min(first + pd.Timedelta(days=step - 1), today)
            found += collect(first, last, kind, kap.default_post)
            print(f"{kind} {first:%Y-%m-%d} – {last:%Y-%m-%d}: {len(found)}", flush=True)
    table = rows(found, bist_stocks())
    write(folder, table, f"{today:%Y-%m-%d}")
    print(f"{len(table)} bildirim, {len({row[0] for row in table})} şirket")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
