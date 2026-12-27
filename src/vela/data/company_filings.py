"""Şirket bildirimleri, geçmişiyle (G-1614): bir hissenin resmî açıklamalarının zamanı, türü ve bağlantısı.

- ABD: `veri/bildirimler/abd-8k.csv.gz`, 2021 ekiminden 2026 aralığına kadarki 8-K'lar (SEC EDGAR, kamu malı; metin yok). Dosya bir kez
  hazırlandı: SEC iletişim adresi olmayan program isteğini istemez, program çalışırken SEC'e gitmez.
- Sonrası, Türkiye (KAP) ve İngiltere (NSM): bu bilgisayardaki başlık arşivi (`vela.data.news`). KAP ve NSM 2026 aralığında başlar;
  her gün gelen işlem bildirimleri (`ROUTINE`) atılır.
"""

from __future__ import annotations

import csv
import gzip
import io
import os
import re
from collections.abc import Iterable
from functools import lru_cache
from pathlib import Path

FILE = "abd-8k.csv.gz"
COLUMNS = ("symbol", "cik", "accepted", "items", "accession")
PAGE = "https://www.sec.gov/Archives/edgar/data/{cik}/{folder}/{accession}-index.htm"
_REPO_DIR = Path(__file__).resolve().parents[3] / "veri" / "bildirimler"
_SEC_TITLE = re.compile(r"^8-K(?:/A)?: ")
_CODE = re.compile(r"\((\d\.\d\d)\)")
_ACCESSION = re.compile(r"/data/\d+/(\d{18})/")
ROUTINE = re.compile(
    r"^(Pay Dışında Sermaye Piyasası Aracı|Şirket Genel Bilgi Formu|Piyasa Yapıcılığı|Yatırım Kuruluşu Varant|Payların Geri Alınmasına|"
    r"Kurumsal Yönetim|İhraç Tavanına|Pay Alım Satım Bildirimi|Kredi Derecelendirmesi|Hak Kullanım|"
    r"(Irish ?)?Form ?\d|Transactions? in Own Shares|Director/PDMR|Holding\(s\) in Company|TR-1|Total Voting Rights|Notice of Redemption|"
    r"Net Asset Value|Block listing)", re.IGNORECASE)


def default_dir() -> Path:
    """`VELA_BILDIRIM_DIR` ortam değişkeni, yoksa depo kökündeki `veri/bildirimler`."""
    env = os.environ.get("VELA_BILDIRIM_DIR")
    if env:
        return Path(env)
    return _REPO_DIR if _REPO_DIR.is_dir() else Path("veri") / "bildirimler"


def save(path: str | os.PathLike, rows: Iterable[tuple]) -> None:
    """`rows`: `COLUMNS` sırasıyla; `accepted` UTC, dakikaya kadar."""
    text = io.StringIO()
    writer = csv.writer(text, lineterminator="\n")
    writer.writerow(COLUMNS)
    writer.writerows(sorted(rows))
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_bytes(gzip.compress(text.getvalue().encode("utf-8"), mtime=0))


@lru_cache(maxsize=2)
def _stored(path: Path) -> dict[str, list[dict]]:
    found: dict[str, list[dict]] = {}
    with gzip.open(path, "rt", encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            found.setdefault(row["symbol"], []).append(row)
    return found


def read(symbol: str, archive: Iterable[dict], folder: str | os.PathLike | None = None) -> list[dict]:
    """Eskiden yeniye: `at` (UTC), `codes` (SEC maddeleri; öbür ülkelerde boş), `title` (SEC'te boş: başlığı ekran maddeden yazar), `url`.

    `archive`: `news.load` satırları. ABD hissesinde dosya yoksa OSError: ekran kaynağın kapalı olduğunu yazar."""
    stored = [] if "." in symbol else _stored(Path(folder or default_dir()) / FILE).get(symbol, [])  # yalnız ABD kodunda nokta yoktur
    found = [{"at": f"{row['accepted']}:00Z", "codes": row["items"].split(",") if row["items"] else [], "title": "",
              "url": PAGE.format(cik=row["cik"], folder=row["accession"].replace("-", ""), accession=row["accession"])} for row in stored]
    known = {row["accession"].replace("-", "") for row in stored}
    names = {"sec_edgar": symbol, "kap": symbol.removesuffix(".IS"), "nsm": symbol}
    for row in archive:
        name = names.get(row["source"])
        if not name or not row["published_utc"] or not row["title"].startswith(f"{name} "):
            continue
        title = row["title"][len(name) + 1:]
        if row["source"] == "sec_edgar":
            number = _ACCESSION.search(row["url"])
            if _SEC_TITLE.match(title) and not (number and number[1] in known):
                found.append({"at": row["published_utc"], "codes": _CODE.findall(title), "title": "", "url": row["url"]})
        elif not ROUTINE.match(title):
            found.append({"at": row["published_utc"], "codes": [], "title": title, "url": row["url"]})
    return sorted(found, key=lambda row: row["at"])
