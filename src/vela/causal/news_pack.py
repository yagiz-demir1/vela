"""Beş yıllık hazır haber paketi ve her gün eklenen günler (G-1936).

Paketi biz hazırlarız, program yalnız okur. Kaynak GDELT'tir (`gdelt_titles`); paylaşmaya izin verir, bağlantıyla anılmak ister. Gizli
veri deposundan ve KAP'tan hiçbir şey girmez.

- `build`: günlerin konuları (`news_day.record`). Olağan gün ölçüsü için ilk günden önceki `WARM_UP` gün de okunur; saklanmaz.
- `write`: sembol ve alan başına bir dosya (`sembol/BA.json.gz`, `alan/tr-banka.json.gz`). Yeniden yazılan gün eskisinin yerine geçer.
  Şirket haberleri yılda en çok yazılan `A_YEAR` ile sınırlıdır; borsa, sektör ve emtia sınırsızdır.
- `next_day`: günlük işin ilk günü. Paket eski kuralla (`RULE`) yazılmışsa son günler de yeniden seçilir: yanlış haber ekranda kalmasın (G-2230).
- `missing`: kaynağın haber dosyası olmayan günler.
- `read`, `read_area`: bir sembolün ya da alanın haberleri, eskiden yeniye.

`python -m vela.causal.news_pack parca 2022-01-01 2022-03-31 parca.jsonl.gz`, `birlestir <klasör> <parça>…`, `guncelle <klasör>`,
`ceyrekler <ilk gün> <son gün>` (iş akışının parçaları).
"""

from __future__ import annotations

import gzip
import json
import pickle
import re
import sys
import tempfile
from collections import defaultdict
from collections.abc import Callable, Iterable, Iterator
from concurrent.futures import ProcessPoolExecutor
from datetime import date, datetime, timedelta, timezone
from functools import partial
from pathlib import Path

from vela.causal import market_day, news_day, news_verdicts
from vela.data import company_names, gdelt_titles, market_names
from vela.data.atomic import atomic_write_with
from vela.data.filenames import safe_stem
from vela.data.gdelt_titles import Headline

WARM_UP = news_day.WINDOW
FARTHEST = 60  # olağan gün aranırken en çok bu kadar geri gidilir
A_YEAR = 40
RULE = 3  # borsa ve sektör olayının seçim kuralı; değişince okunmamış günler (`news_verdicts.UNTIL` sonrası) yeniden seçilir
REREAD = 30  # en çok bu kadar gün geriden
WORKERS = 4
_SYMBOL = re.compile(r"\^?[A-Za-z0-9=_-]+(?:\.[A-Za-z0-9=_-]+)*")
Get = Callable[[date], list[Headline]]


def build(first: date, last: date, get: Get = gdelt_titles.day, workers: int = WORKERS) -> Iterator[dict]:
    """`first`–`last` günlerinin kayıtları, sırayla. Haber dosyası olmayan gün atlanır; ağ hatası (OSError) işi durdurur, gün sessizce kaybolmaz."""
    start = first - timedelta(days=WARM_UP)
    days = [start + timedelta(days=number) for number in range((last - start).days + 1)]
    with tempfile.TemporaryDirectory() as folder, _pool(workers) as run:
        counts = [found for found in run(partial(_count, folder, get), days) if found]
        while (short := WARM_UP - sum(found[0] < first for found in counts)) > 0 and (first - start).days < FARTHEST:
            start -= timedelta(days=short)  # kaynağın boş günleri olağan gün ölçüsünü küçültmesin
            counts = [found for found in run(partial(_count, folder, get), [start + timedelta(days=number) for number in range(short)]) if found] + counts
        jobs = [(found, counts[max(0, place - WARM_UP):place]) for place, found in enumerate(counts) if found[0] >= first]
        yield from run(partial(_record, folder), jobs)


class _pool:
    """`workers=0`: aynı süreçte (testler)."""

    def __init__(self, workers: int):
        self._pool = ProcessPoolExecutor(workers) if workers else None

    def __enter__(self):
        return self._pool.map if self._pool else map

    def __exit__(self, *_):
        if self._pool:
            self._pool.shutdown(cancel_futures=True)


def _count(folder: str, get: Get, when: date) -> tuple[date, market_day.Counts, dict] | None:
    try:
        headlines = get(when)
    except ValueError as error:
        print(f"{when}: okunamadı ({error})", file=sys.stderr, flush=True)
        return None
    with gzip.open(Path(folder) / f"{when}.gz", "wb", compresslevel=1) as file:
        pickle.dump(headlines, file)
    return when, market_day.count(headlines), news_day.company_counts(headlines)


def _record(folder: str, job: tuple) -> dict:
    (when, today, _), before = job
    with gzip.open(Path(folder) / f"{when}.gz", "rb") as file:
        headlines = pickle.load(file)  # noqa: S301 (az önce kendi yazdığımız geçici dosya)
    usual = news_day.Usual([companies for _, _, companies in before])
    return {"day": f"{when}", **news_day.record(headlines, news_day.rarity(), usual, [counts for _, counts, _ in before], today)}


def write(folder: str | Path, records: Iterable[dict]) -> None:
    fresh: dict[Path, dict[str, list[dict]]] = defaultdict(lambda: defaultdict(list))
    days = set()
    for record in records:
        days.add(record["day"])
        for layer in ("areas", "assets", "companies"):
            for key, topics in record[layer].items():
                fresh[Path(folder) / (area_name(key) if layer == "areas" else name(key))][record["day"]] += [_row(record["day"], topic) for topic in topics]
    known = set((Path(folder) / "sembol").glob("*.json.gz")) | set((Path(folder) / "alan").glob("*.json.gz"))
    for path in sorted(known | fresh.keys()):
        rows = [row for row in _load(path) if row["day"] not in days] + [row for found in fresh.get(path, {}).values() for row in found]
        capped = rows if path.parent.name == "alan" or any("up" in row for row in rows) else _most_written(rows)
        _save(path, sorted(capped, key=lambda row: (row["day"], -row["sites"], row["title"])))
    written = sorted(days.union(_written(folder)))
    _save(Path(folder) / "durum.json.gz", [{"days": written, "rule": RULE}])


def _row(day: str, topic: dict) -> dict:
    """Ekranın okuduğu alanlar. Emtiada başlık, fiyatı anan başlığın arkasındaki asıl haberdir; fiyatı anan `said`de kalır."""
    news = topic.get("news")
    row = {"day": day, **{name: (news or topic)[name] for name in ("time", "title", "url", "sites")}}
    if news:
        row["said"] = topic["title"]
    row |= {name: topic[name] for name in ("up", "down", "named", "of") if name in topic}
    why = topic.get("why")
    return row | ({"why": why["text"], "why_url": why["url"]} if why else {})


def _most_written(rows: list[dict]) -> list[dict]:
    years = defaultdict(list)
    for row in rows:
        years[row["day"][:4]].append(row)
    return [row for found in years.values() for row in sorted(found, key=lambda row: (-row["sites"], row["day"], row["title"]))[:A_YEAR]]


def read(folder: str | Path, symbol: str) -> list[dict]:
    """Hissenin ya da emtianın haberleri, eskiden yeniye."""
    return _load(Path(folder) / name(symbol))


def read_area(folder: str | Path, area: str) -> list[dict]:
    """Borsanın ya da sektörün (`market_names`) olayları, eskiden yeniye."""
    return _load(Path(folder) / area_name(area))


def last_day(folder: str | Path) -> str | None:
    return max(_written(folder), default=None)


def next_day(folder: str | Path, yesterday: date) -> date:
    """Günlük işin okumaya başlayacağı gün."""
    after = date.fromisoformat(last_day(folder)) + timedelta(days=1)
    if _load(Path(folder) / "durum.json.gz")[0].get("rule", 1) == RULE:
        return after
    unread = date.fromisoformat(news_verdicts.UNTIL) + timedelta(days=1)
    return min(after, max(unread, yesterday - timedelta(days=REREAD)))


def missing(folder: str | Path) -> list[str]:
    """İlk ile son gün arasında kaynağın haber dosyası olmayan günler: o gün haber yok sanılmasın."""
    written = _written(folder)
    if not written:
        return []
    first, last = date.fromisoformat(written[0]), date.fromisoformat(written[-1])
    return sorted({f"{first + timedelta(days=number)}" for number in range((last - first).days)} - set(written))


def _written(folder: str | Path) -> list[str]:
    state = _load(Path(folder) / "durum.json.gz")
    return state[0]["days"] if state else []


def name(symbol: str) -> str:
    if not _SYMBOL.fullmatch(symbol):
        raise ValueError(f"geçersiz sembol: {symbol[:40]}")
    return f"sembol/{safe_stem(symbol)}.json.gz"


def area_name(area: str) -> str:
    """Alanlar ayrı klasördedir: "DE" hem borsadır hem Deere hissesi."""
    if area not in market_names.MARKETS and area.removeprefix("TR/") not in market_names.SECTORS:
        raise ValueError(f"bilinmeyen alan: {area[:40]}")
    return f"alan/{re.sub('[^a-z0-9]+', '-', company_names.fold(area))}.json.gz"


def _load(path: Path) -> list[dict]:
    return json.loads(gzip.decompress(path.read_bytes())) if path.is_file() else []


def _save(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    body = gzip.compress(json.dumps(rows, ensure_ascii=False, separators=(",", ":")).encode(), mtime=0)
    atomic_write_with(path, lambda temp: Path(temp).write_bytes(body))


def save_records(path: str | Path, records: Iterable[dict]) -> None:
    with gzip.open(path, "wt", encoding="utf-8") as file:
        for record in records:
            print(f"{record['day']}: {len(record['companies'])} şirket", flush=True)
            file.write(json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n")


def load_records(paths: Iterable[str | Path]) -> Iterator[dict]:
    for path in paths:
        with gzip.open(path, "rt", encoding="utf-8") as file:
            yield from map(json.loads, file)


def quarters(first: date, last: date) -> list[tuple[str, str]]:
    out = []
    while first <= last:
        month = (first.month - 1) // 3 * 3 + 4
        end = min(last, date(first.year + month // 12, month % 12, 1) - timedelta(days=1))
        out.append((f"{first}", f"{end}"))
        first = end + timedelta(days=1)
    return out


def main(argv: list[str]) -> None:
    command, *rest = argv
    if command == "parca":
        save_records(rest[2], build(date.fromisoformat(rest[0]), date.fromisoformat(rest[1])))
    elif command == "birlestir":
        write(rest[0], load_records(rest[1:]))
    elif command == "guncelle":
        yesterday = datetime.now(timezone.utc).date() - timedelta(days=1)
        first = next_day(rest[0], yesterday)
        if first <= yesterday:
            write(rest[0], build(first, yesterday))
    elif command == "ceyrekler":
        print(json.dumps([" ".join(part) for part in quarters(*map(date.fromisoformat, rest))]))
    else:
        raise SystemExit(f"bilinmeyen komut: {command}")


if __name__ == "__main__":
    main(sys.argv[1:])
