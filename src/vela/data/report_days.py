"""BIST bilançolarının KAP'ta açıklandığı gün (G-1885): Finansallar sekmesi her dönemi o günün kuruyla dolara çevirir.

Dosya: `symbol,period,day` (ör. `THYAO.IS,2026-09,2026-11-04`; `period` dönem sonu ayı, `day` İstanbul tarihi). Depodaki
`veri/bilanco_gunleri.csv` bütün geçmişi taşır; GitHub her gün son bildirimleri ekler (`ekonomik-takvim.yml`,
`kayit/takvim` dalı) ve program yeni dosyayı oradan indirir. Program KAP'a kendisi sormaz: KAP sık sorguyu engelliyor.

Dosyada olmayan dönemde yasal son gün kullanılır ve "tahmini" işaretlenir. Strateji testleri bu günleri kullanmaz:
`fundamentals_pit` yasal son günle geç tarafta kalmayı sürdürür.

Yenileme: `python -m vela.data.report_days --file <dosya>` (son `LOOKBACK_DAYS` gün, tek istek).
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import os
import threading
import time
import urllib.request
from collections.abc import Callable
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from vela.data import kap
from vela.data.atomic import atomic_write_text

COLUMNS = ("symbol", "period", "day")
SUBJECT = "Finansal Rapor"
MONTHS = {"3 Aylık": 3, "6 Aylık": 6, "9 Aylık": 9, "Yıllık": 12}
LATEST_DAYS = 300  # dönem sonundan bu kadar sonrası o dönemin ilk bildirimi olamaz (yanlış yazılmış yıl)
LOOKBACK_DAYS = 14  # günlük çalışma birkaç gün aksasa da boşluk kalmaz
ROW_LIMIT = 2000  # KAP bir cevapta en çok bu kadar satır verir
URL = "https://raw.githubusercontent.com/yagiz-demir1/vela/kayit/takvim/bilanco_gunleri.csv"
STALE_HOURS = 12
RETRY_SECONDS = 1800  # indirilemeyen dosya bu kadar sonra yeniden denenir

Days = dict[tuple[str, str], str]  # (sembol, dönem) → açıklandığı gün

_REPO_FILE = Path(__file__).resolve().parents[3] / "veri" / "bilanco_gunleri.csv"
_memory: dict[str, tuple[float, Days]] = {}
_refresh_lock = threading.Lock()
_last_try = 0.0


def seed_path() -> Path:
    """Programla gelen dosya."""
    return Path(os.environ.get("VELA_BILANCO_GUNLERI") or _REPO_FILE)


def local_path() -> Path:
    """GitHub'dan indirilen güncel dosya."""
    return Path(os.environ.get("VELA_BILANCO_GUNLERI_GUNCEL") or Path("veri") / "takvim" / "bilanco_gunleri.csv")


def parse(text: str) -> Days:
    reader = csv.DictReader(io.StringIO(text))
    if tuple(reader.fieldnames or ()) != COLUMNS:
        raise ValueError("Bilanço günleri dosyası beklenen biçimde değil.")
    out: Days = {}
    for row in reader:
        date.fromisoformat(row["day"])
        date.fromisoformat(f"{row['period']}-01")
        out[(row["symbol"], row["period"])] = row["day"]
    return out


def to_csv(days: Days) -> str:
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(COLUMNS)
    writer.writerows([symbol, period, day] for (symbol, period), day in sorted(days.items()))
    return out.getvalue()


def _read(path: Path) -> Days:
    """Dosyadaki günler; dosya değişmedikçe bellekten. Yoksa ya da bozuksa boş."""
    try:
        stamp = path.stat().st_mtime
        known = _memory.get(str(path))
        if known is None or known[0] != stamp:
            known = _memory[str(path)] = (stamp, parse(path.read_text(encoding="utf-8")))
        return known[1]
    except (OSError, ValueError, TypeError):
        return {}


def announced(symbol: str, end: date) -> date | None:
    """Dönemin KAP'ta ilk açıklandığı gün; bilinmiyorsa None."""
    key = (symbol.upper(), f"{end:%Y-%m}")
    day = _read(local_path()).get(key) or _read(seed_path()).get(key)
    return date.fromisoformat(day) if day else None


def download() -> str:
    request = urllib.request.Request(URL, headers={"User-Agent": "Vela"})
    with urllib.request.urlopen(request, timeout=20) as response:  # noqa: S310 (sabit https adresi)
        return response.read().decode("utf-8")


def refresh_later(fetch: Callable[[], str] = download) -> threading.Thread | None:
    """Eldeki dosya eskidiyse yenisini arka planda indirir; sayfa beklemez. İnternet yoksa eldeki dosya kalır."""
    global _last_try
    path = local_path()
    with _refresh_lock:
        now = time.time()
        if (path.is_file() and now - path.stat().st_mtime < STALE_HOURS * 3600) or now - _last_try < RETRY_SECONDS:
            return None
        _last_try = now

    def work() -> None:
        try:
            text = fetch()
            parse(text)  # biçim yanlışsa (ör. hata sayfası) yazılmaz
            atomic_write_text(path, text, newline="")
        except Exception:  # sonraki açılışta yeniden denenir
            pass
    thread = threading.Thread(target=work, name="bilanco-gunleri", daemon=True)
    thread.start()
    return thread


# ---------- KAP bildirimleri → günler (GitHub'daki iş) ----------

def from_kap(rows: list[dict], symbols: set[str]) -> Days:
    """"Finansal Rapor" bildirimleri → günler. Bir dönemin birden çok bildirimi varsa (düzeltme) ilki."""
    out: Days = {}
    for row in rows:
        month = MONTHS.get(str(row.get("ruleType") or "").strip())
        if not str(row.get("subject") or "").startswith(SUBJECT) or month is None:
            continue
        try:
            end = (pd.Timestamp(int(row["year"]), month, 1) + pd.offsets.MonthEnd(0)).date()
            day = pd.to_datetime(str(row["publishDate"]).split()[0], format="%d.%m.%Y").date()
        except (KeyError, ValueError, TypeError, IndexError):
            continue
        if not end < day <= end + timedelta(days=LATEST_DAYS):
            continue
        for code in str(row.get("stockCodes") or "").split(","):
            symbol = f"{code.strip().upper()}.IS"
            key = (symbol, f"{end:%Y-%m}")
            if symbol in symbols and day.isoformat() < out.get(key, "9"):
                out[key] = day.isoformat()
    return out


def merge(old: Days, new: Days) -> Days:
    """Var olan gün değişmez; yalnız yeni dönemler eklenir."""
    return {**new, **old}


def read_kap(first: date, last: date, symbols: set[str], post: kap.Post | None = None) -> Days:
    query = {**kap.body(pd.Timestamp(last)), "fromDate": first.isoformat(), "toDate": last.isoformat(),
             "disclosureClass": "FR"}
    send = post or kap.default_post
    rows = json.loads(send(kap.QUERY_URL, query))
    if not isinstance(rows, list):
        raise ValueError("KAP cevabı liste değil")
    if len(rows) >= ROW_LIMIT and first < last:  # cevap kesilmiş: aralık ikiye bölünür
        middle = first + (last - first) // 2
        return merge(read_kap(first, middle, symbols, post), read_kap(middle + timedelta(days=1), last, symbols, post))
    return from_kap(rows, symbols)


def bist_stocks() -> set[str]:
    from vela.data.symbols import load_symbols
    table = load_symbols()
    return set(table[(table["exchange"] == "BIST") & (table["asset_class"] == "hisse")]["symbol"])


def main(argv: list[str] | None = None, post: kap.Post | None = None) -> int:
    parser = argparse.ArgumentParser(description="BIST bilanço günlerini KAP'tan yeniler")
    parser.add_argument("--file", required=True, type=Path)
    path = parser.parse_args(argv).file
    known = merge(_read(path), _read(seed_path()))
    if not known:
        print("Eldeki bilanço günleri okunamadı; yazılmadı.")
        return 1
    today = pd.Timestamp.now(tz=kap.ZONE).date()
    try:
        fresh = read_kap(today - timedelta(days=LOOKBACK_DAYS - 1), today, bist_stocks(), post)
    except (OSError, ValueError) as exc:  # tekrar denenmez: yarınki çalışma aynı günleri yine kapsar
        print(f"KAP okunamadı: {exc}")
        return 1
    result = merge(known, fresh)
    atomic_write_text(path, to_csv(result), newline="")
    print(f"Bilanço günleri: {len(result)} dönem, yeni {len(result) - len(known)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
