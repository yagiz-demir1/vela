"""Belirleyici kurumları anan basın başlıkları, fiyat şartı olmadan (G-1986); emtia arzı ve savaş konuları da (G-1987).

`news_pack` emtia haberini ancak başlık fiyat hareketini de anlatıyorsa alır; "IEA rekor fazla bekliyor" bu yüzden dışarıda kalır. Burada
kurumun adını (`institution_names`) taşıyan her başlık saklanır. Kaynak yalnız GDELT'tir (`gdelt_titles`); dağıtmaya izin verir, bağlantıyla
anılmak ister. Kurumun kendi sitesinden, gizli depodan ve KAP'tan hiçbir şey girmez.

- Aynı başlık bir satırdır; `sites` onu yazan ayrı site sayısı, `time` ilk görüldüğü dakikadır (UTC).
- Kurum başına günde en çok yazılan 30 başlık (`institution_names`: `a_day`) kalır; `titles` o günkü ayrı başlık sayısıdır: kesildiyse görünür.
- Klasör: `<kurum>-<yıl>.json.gz` (günlük iş yalnız içinde bulunulan yılı yeniden yazar) ve `durum.json.gz` (okunan günler: listede
  olmayan günün haber dosyası yoktur, habersiz gün değildir).
- GDELT'in dosyası olmayan ya da yarım olan günlerde (15.06–01.07.2025; 10–11.11.2022, 22.03.2023, 14.06.2025; `half_days` yenilerini kendisi bulur) `bosluk-wikipedia.json.gz`: Wikipedia'nın o günkü
  olayları (`vela.data.wiki_events`). Metni CC BY-SA 4.0'dır, ayrı dosyada durur ve kaynağıyla anılır; başlık değil, gönüllü özetidir.

`python -m vela.causal.institution_news parca 2022-01-01 2022-03-31 parca.jsonl.gz`, `birlestir <klasör> <parça>…`, `guncelle <klasör>`, `bosluk <klasör>`.
"""

from __future__ import annotations

import gzip
import json
import re
import sys
from collections import Counter, defaultdict
from collections.abc import Callable, Collection, Iterable, Iterator
from concurrent.futures import ProcessPoolExecutor
from datetime import UTC, date, datetime, timedelta
from functools import partial
from itertools import pairwise
from pathlib import Path
from statistics import median

from vela.causal import news_pack
from vela.data import gdelt_titles, institution_names, wiki_events
from vela.data.atomic import atomic_write_with
from vela.data.gdelt_titles import Headline

RETRY = 14  # gün: geç yayımlanan günün dosyası bu kadar süre yeniden aranır
WORKERS = 4
STATE = "durum"
GAPS = "bosluk-wikipedia"
PARTIAL = (date(2022, 11, 10), date(2022, 11, 11))  # GDELT 10.11 22:00 – 11.11 18:00 UTC arasını yayımlamamış
SILENT = 3  # saat: bu kadar aralıksız başlıksızlık kaynağın kesintisidir (beş yılda ölçüldü: sağlam günde 1 saati geçmez)
BUSY = 100  # başlık: olağan günü bundan az satırlı arşivde sessiz saat bir şey söylemez
_ENDING = re.compile(r"\s+[|–—-]\s+([^|–—]{2,45})$")  # başlığın sonuna eklenen site adı: "… - BNN Bloomberg"
Get = Callable[[date], list[Headline]]


def record(when: date, get: Get = gdelt_titles.day) -> dict | None:
    """Günün kurum başlıkları; kaynağın o gün haber dosyası yoksa None. Ağ hatası (OSError) işi durdurur."""
    try:
        headlines = get(when)
    except ValueError as error:
        print(f"{when}: okunamadı ({error})", file=sys.stderr, flush=True)
        return None
    return {"day": f"{when}", "institutions": rows(headlines)}


def rows(headlines: Collection[Headline]) -> dict[str, dict]:
    endings = Counter((line.site, found[1]) for line in headlines if (found := _ENDING.search(line.title)))
    same: dict[str, dict[str, list[Headline]]] = defaultdict(lambda: defaultdict(list))
    for line in sorted(headlines):  # saat sırasıyla: grubun ilki ilk görülendir
        for key in institution_names.find(line.title, line.language):
            same[key][_same(line, endings)].append(line)
    out = {}
    for key, found in sorted(same.items()):
        kept = sorted(({"time": lines[0].time, "title": lines[0].title, "url": lines[0].url, "language": lines[0].language,
                        "sites": len({line.site for line in lines})} for lines in found.values()), key=lambda row: (-row["sites"], row["time"], row["title"]))
        out[key] = {"titles": len(kept), "rows": kept[:institution_names.INSTITUTIONS[key].a_day]}
    return out


def _same(line: Headline, endings: Counter[tuple[str, str]]) -> str:
    """Aynı başlığın sitelerdeki ortak yazımı: sondaki site adı atılır. Son bölüm, sitenin o gün başka başlığında da varsa ya da sitenin adresine
    benziyorsa site adıdır; değilse başlığın kendi sözüdür ("Fed keeps rates - Dow falls")."""
    found = _ENDING.search(line.title)
    if found:
        name = re.sub(r"\W", "", found[1]).casefold()
        if endings[line.site, found[1]] > 1 or len(name) > 2 and name in re.sub(r"\W", "", line.site):
            return line.title[:found.start()].casefold()
    return line.title.casefold()


def span(first: date, last: date) -> list[date]:
    return [first + timedelta(days=number) for number in range((last - first).days + 1)]


def build(days: Iterable[date], get: Get = gdelt_titles.day) -> Iterator[dict]:
    with ProcessPoolExecutor(WORKERS) as pool:
        yield from filter(None, pool.map(partial(record, get=get), days))


def write(folder: str | Path, records: Iterable[dict]) -> None:
    """Günleri klasöre ekler; yeniden yazılan gün eskisinin yerine geçer."""
    folder = Path(folder)
    fresh: dict[tuple[str, str], list[dict]] = defaultdict(list)
    days = set()
    for found in records:
        days.add(found["day"])
        for key, news in found["institutions"].items():
            fresh[key, found["day"][:4]] += [{"day": found["day"], "titles": news["titles"], **row} for row in news["rows"]]
    for key in institution_names.INSTITUTIONS:
        for year in sorted({day[:4] for day in days}):
            kept = [row for row in load(folder, f"{key}-{year}") if row["day"] not in days] + fresh[key, year]
            save(folder, f"{key}-{year}", sorted(kept, key=lambda row: (row["day"], -row["sites"], row["time"], row["title"])))
    save(folder, STATE, sorted(days.union(written_days(folder))))


def read(folder: str | Path, key: str) -> list[dict]:
    """Kurumun bütün yılları, gün sırasıyla."""
    return [row for path in sorted(Path(folder).glob(f"{key}-*.json.gz")) for row in load(Path(folder), path.name.removesuffix(".json.gz"))]


def written_days(folder: str | Path) -> list[str]:
    return load(Path(folder), STATE)


def half_days(folder: str | Path) -> set[str]:
    """Haber dosyaları saatlerce kesilmiş günler; gece yarısını aşan kesinti dokunduğu her günü yarım bırakır."""
    seen = [row["time"][:13] for key in institution_names.INSTITUTIONS for row in read(folder, key)]
    if not seen or median(Counter(hour[:10] for hour in seen).values()) < BUSY:
        return set()
    known = sorted(map(datetime.fromisoformat, set(seen)))
    hour = timedelta(hours=1)
    return {f"{when}" for before, after in pairwise(known) if after - before > SILENT * hour for when in span((before + hour).date(), (after - hour).date())}


def fill_gaps(folder: str | Path, text: Callable[[str], str] | None = None) -> int:
    """Haber dosyası olmayan ya da yarım kalan günlere Wikipedia'nın olaylarını yazar; eklenen gün sayısı. Geç yayımlanabilecek son günler beklenir."""
    folder = Path(folder)
    written, filled = written_days(folder), load(folder, GAPS)
    if not written:
        return 0
    last = date.fromisoformat(max(written)) - timedelta(days=RETRY)
    known = {row["day"] for row in filled}
    half = {*map(str, PARTIAL), *half_days(folder)}
    asked = [when for when in span(date.fromisoformat(min(written)), last) if (f"{when}" not in written or f"{when}" in half) and f"{when}" not in known]
    pages = wiki_events.fetch_pages(asked, text) if asked else {}
    fresh = [{"day": f"{when}", **{key: item[key] for key in ("category", "topics", "text", "sources")}} for when, page in pages.items() for item in wiki_events.parse(page, when)]
    if fresh:
        save(folder, GAPS, sorted([*filled, *fresh], key=lambda row: row["day"]))
    return len(pages)


def load(folder: Path, name: str) -> list:
    path = folder / f"{name}.json.gz"
    return json.loads(gzip.decompress(path.read_bytes())) if path.is_file() else []


def save(folder: Path, name: str, content: list) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    body = gzip.compress(json.dumps(content, ensure_ascii=False, separators=(",", ":")).encode(), mtime=0)
    atomic_write_with(folder / f"{name}.json.gz", lambda temp: Path(temp).write_bytes(body))


def main(argv: list[str]) -> None:
    from vela.causal import institution_moves  # o da bu modülü okur

    command, *rest = argv
    if command == "parca":
        with gzip.open(rest[2], "wt", encoding="utf-8") as file:
            for found in build(span(date.fromisoformat(rest[0]), date.fromisoformat(rest[1]))):
                print(f"{found['day']}: {sum(news['titles'] for news in found['institutions'].values())} başlık", flush=True)
                file.write(json.dumps(found, ensure_ascii=False, separators=(",", ":")) + "\n")
    elif command == "birlestir":
        write(rest[0], news_pack.load_records(rest[1:]))
        institution_moves.write(rest[0])
    elif command == "guncelle":
        yesterday = datetime.now(UTC).date() - timedelta(days=1)
        written = written_days(rest[0])
        first = date.fromisoformat(max(written)) - timedelta(days=RETRY)
        write(rest[0], build([when for when in span(first, yesterday) if f"{when}" not in written]))
        institution_moves.write(rest[0])
    elif command == "bosluk":
        print(f"Wikipedia'dan doldurulan gün: {fill_gaps(rest[0])}")
    else:
        raise SystemExit(f"bilinmeyen komut: {command}")


if __name__ == "__main__":
    main(sys.argv[1:])
