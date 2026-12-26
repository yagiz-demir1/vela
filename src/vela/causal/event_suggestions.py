"""Olaylar listesine yeni olay önerisi (G-1602): Wikipedia olay kaydında (`wiki_log`) birden yaygınlaşan konular.

Konu, maddelerin bağlantı verdiği makale adı ya da sayfadaki konu başlığıdır. Her pazartesi önceki `WINDOW` güne bakılır;
konu şu üçü birden doğruysa adaydır: en az `MIN_REPORTS` haber, en az `MIN_REGIONS` bölge, önceki `BASE` günün ortalama
hızının en az `BURST` katı. Aynı haberleri paylaşan adlar tek öneride birleşir (`_merge`); `QUIET` gündür sürekli aday olan
konu yeniden önerilmez; listedeki olaylar (`known_names`) atlanır.

Öneri listeye kendiliğinden GİRMEZ: insan onaylarsa `static/olaylar.json`a kaynaklarıyla elle yazılır. Ölçülen başarı ve
sınırları iş notunda (`notlar/2026-12-26-g1602-…`). Metin CC BY-SA 4.0'dır (Wikipedia katkıcıları): öneri, günün
sayfasına bağlantı verir.

Kullanım (iş akışı vela-veri'de): `python -m vela.causal.event_suggestions --klasor <kayıt> --cikti <json>`; çıktı
`[{title, body}]`, son `RECENT` günün önerileri. Hafta sonucu sorulan aralığa bağlı değildir: aynı öneri sonraki
çalışmada aynı başlıkla gelir, iş akışı başlığa bakıp ikinci kez açmaz.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Iterable, Mapping
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import quote, unquote

import numpy as np
import pandas as pd

from vela.causal import headline_log, wiki_log
from vela.data import wiki_events
from vela.data.atomic import atomic_write_text

WINDOW = 14  # gün
MIN_REPORTS = 10
MIN_REGIONS = 2
BURST = 5.0
BASE = 360  # gün; karşılaştırılan önceki dönem
MIN_BASE = 76  # gün; kaydın başında bundan kısa geçmişle "birden arttı" denemez
QUIET = 120  # gün
MERGE_DAYS = 60  # bu kadar gün içindeki aday, haberleri örtüşüyorsa önceki öneriye katılır
MERGE_SHARE = 0.4  # yeni adın haberlerinden önceki öneride de olması gereken pay
KNOWN_SHARE = 0.5  # haberlerinin bu payı listedeki bir olayı anan öneri o olayın parçasıdır
LEAD = 730  # gün; sorulan aralıktan önce de hesaplanır, sonuç aralığa bağlı olmasın
KNOWN_AFTER = 180  # gün; biten olayın adı bu süre daha yeni öneri sayılmaz
RECENT = 35  # gün; atlanan haftalık çalışma öneri kaybettirmesin
SAMPLES = 5
EVENTS_FILE = Path(__file__).parents[1] / "web" / "static" / "olaylar.json"
WIKI = "https://en.wikipedia.org/wiki/"
FOREVER = "9999-12-31"


def listed_events() -> list[dict]:
    """Programın Olaylar listesi (`static/olaylar.json`)."""
    return json.loads(EVENTS_FILE.read_text(encoding="utf-8"))["records"]


def known_names(records: Iterable[dict]) -> dict[str, str]:
    """Listedeki olayların Wikipedia makale adları → adın yeni öneri sayılmadığı son gün (süren olayda sınırsız).

    Seçim kaydı görev süresince "sürüyor" görünür ve kaynağı liderin sayfasıdır: o ad yalnız seçim çevresinde sayılır."""
    known: dict[str, str] = {}
    for record in records:
        election = record["kind"] == "election"
        if record["status"] == "ongoing" and not election:
            until = FOREVER
        else:
            end = record["date"] if election else record.get("end") or record["date"]
            until = (date.fromisoformat(end) + timedelta(days=KNOWN_AFTER)).isoformat()
        for source in record["sources"]:
            if source.startswith(WIKI):
                name = unquote(source.removeprefix(WIKI).split("#")[0]).replace("_", " ")
                known[name] = max(known.get(name, ""), until)
    return known


def _topic_names(links: str, topics: str) -> set[str]:
    """Maddenin makale adları ve konu başlıkları; ilk harf büyütülür (Wikipedia'da aynı sayfadır). Hiç büyük harfi ve
    rakamı olmayan sözcük ("tear gas") ve para birimi olay adı değildir."""
    names = {*links.split("|"), *(name for heading in topics.split(" > ") for name in heading.split("|"))}
    return {name[0].upper() + name[1:] for name in names
            if any(letter.isupper() or letter.isdigit() for letter in name) and "$" not in name}


def _hits(rows: pd.DataFrame, weeks: np.ndarray, start: int) -> list[dict]:
    """Ölçütü geçen (hafta, konu) çiftleri; hafta sırasıyla, aynı haftada çok haberli önce."""
    pairs = pd.DataFrame({"name": rows["names"], "row": np.arange(len(rows))}).explode("name").dropna()
    days, regions = rows["day"].to_numpy(), rows["region"].to_numpy()
    base = np.minimum(weeks - WINDOW - start, BASE)
    found = []
    for name, group in pairs.groupby("name", sort=True)["row"]:
        if len(group) < MIN_REPORTS:
            continue
        index = group.to_numpy()  # satırlar gün sırasında
        end, begin, before = (np.searchsorted(days[index], weeks - back) for back in (0, WINDOW, WINDOW + BASE))
        count = end - begin
        usual = (begin - before) / np.maximum(base, 1) * WINDOW
        last = None
        for i in np.flatnonzero((count >= MIN_REPORTS) & (count >= BURST * usual) & (base >= MIN_BASE)):
            inside = index[begin[i]:end[i]]
            if len(set(regions[inside]) - {""}) < MIN_REGIONS:
                continue
            if last is None or weeks[i] - last > QUIET:
                found.append({"week": int(weeks[i]), "name": name, "rows": set(inside.tolist())})
            last = weeks[i]
    return sorted(found, key=lambda one: (one["week"], -len(one["rows"]), one["name"]))


def _merge(hits: list[dict]) -> list[dict]:
    """Aynı haberleri paylaşan adları tek öneride toplar; önerinin adı ve sayıları ilk (en çok haberli) adınkidir."""
    groups: list[dict] = []
    for hit in hits:
        for group in groups:
            if hit["week"] - group["week"] <= MERGE_DAYS and \
                    len(hit["rows"] & group["all"]) >= MERGE_SHARE * len(hit["rows"]):
                group["all"] |= hit["rows"]
                if hit["name"] not in group["names"]:
                    group["names"].append(hit["name"])
                break
        else:
            groups.append({**hit, "names": [hit["name"]], "all": set(hit["rows"])})
    return groups


def suggest(rows: pd.DataFrame, first: date, last: date, known: Mapping[str, str] | None = None) -> list[dict]:
    """`first`–`last` arasındaki pazartesilerde ilk kez ölçütü geçen konular. `last`: kayıttaki son tam gün.

    Öneri: `seen` (fark edildiği pazartesi), `first` (penceredeki ilk haberin günü), `name`, `names`, `count`,
    `regions`, `important` (önemli işaretli haber payı) ve `reports` (haberler: gün, cümle, önemli mi)."""
    known = known or {}
    if rows.empty:
        return []
    start = date.fromisoformat(min(rows["date"])).toordinal()
    begin = max(start, first.toordinal() - LEAD)
    rows = rows[rows["date"] >= date.fromordinal(max(start, begin - WINDOW - BASE)).isoformat()]
    rows = rows.assign(day=[date.fromisoformat(day).toordinal() for day in rows["date"]],
                       names=[_topic_names(links, topics) for links, topics
                              in zip(rows["links"], rows["topics"], strict=True)])
    rows = rows.sort_values("day", kind="stable").reset_index(drop=True)
    weeks = np.array([day for day in range(begin, last.toordinal() + 2) if date.fromordinal(day).weekday() == 0], dtype=int)
    result = []
    for group in _merge(_hits(rows, weeks, start)):
        reports = rows.loc[sorted(group["rows"])]
        opened = reports["date"].iloc[0]
        listed = [any(opened <= known.get(name, "") for name in names) for names in reports["names"]]
        if group["week"] < first.toordinal() or np.mean(listed) >= KNOWN_SHARE:
            continue
        important = reports["important"] == "1"
        result.append({"seen": date.fromordinal(group["week"]).isoformat(), "first": opened, "name": group["name"],
                       "names": group["names"], "count": len(reports),
                       "regions": sorted(set(reports["region"]) - {""}), "important": round(float(important.mean()), 2),
                       "reports": [{"date": day, "text": text, "important": bool(mark)} for day, text, mark
                                   in zip(reports["date"], reports["text"], important, strict=True)]})
    return result


def _plain(text: str) -> str:
    """Herkesin düzenleyebildiği sayfadan gelen metin GitHub'da düz yazı kalsın: bildirim, bağlantı ve biçim üretmesin."""
    return re.sub(r"([\\`*_\[\]<>|~])", r"\\\1", re.sub("[@#]", "", " ".join(text.split())))


def issue(suggestion: dict) -> dict:
    """Önerinin GitHub kaydı (`title`, `body`)."""
    regions = ", ".join(headline_log.REGIONS.get(code, code) for code in suggestion["regions"])
    lines = [f"{suggestion['first']} gününden sonraki iki haftada **{suggestion['count']} haber**, "
             f"{len(suggestion['regions'])} bölge ({regions}). Piyasa için önemli işaretli pay: "
             f"%{suggestion['important'] * 100:.0f}.", "",
             "Konu: " + ", ".join(f"[{_plain(name)}]({WIKI}{quote(name.replace(' ', '_'))})" for name in suggestion["names"]), ""]
    samples = sorted(suggestion["reports"], key=lambda one: (not one["important"], one["date"]))[:SAMPLES]
    for report in sorted(samples, key=lambda one: one["date"]):
        page = wiki_events.title(date.fromisoformat(report["date"])).replace(" ", "_")
        lines.append(f"- [{report['date']}]({WIKI}{page}): {_plain(report['text'])}")
    lines += ["", "Bu olay Olaylar listesine kendiliğinden girmez. Eklensin istiyorsan projede yaz; istemiyorsan bu kaydı "
              "kapat.", "", "Kaynak: Wikipedia katkıcıları, CC BY-SA 4.0."]
    return {"title": f"Olay önerisi: {suggestion['name']} ({suggestion['first']})", "body": "\n".join(lines)}


def last_complete(days: Iterable[str]) -> date:
    """Kaydın kesintisiz son günü. Model çağrısı düşen gün sonraki çalışmada yazılır: beklenmezse öneri iki ayrı başlıkla
    açılır. `RECENT` günden eski boşluk beklenmez, öneriler durmasın."""
    present = {date.fromisoformat(day) for day in days}
    last = max(present)
    gaps = [day for back in range(RECENT) if (day := last - timedelta(days=back)) not in present]
    return min(gaps) - timedelta(days=1) if gaps else last


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Olay kaydından Olaylar listesine yeni olay önerir.")
    parser.add_argument("--klasor", required=True, help="kayıt klasörü (wiki-olaylar-*.parquet ve liste burada)")
    parser.add_argument("--cikti", required=True, help="önerilerin yazılacağı json dosyası")
    args = parser.parse_args(argv)
    rows = wiki_log.read(args.klasor)
    found = []
    if len(rows):
        last = last_complete(set(rows["date"]))
        found = suggest(rows, last - timedelta(days=RECENT), last, known_names(listed_events()))
    atomic_write_text(Path(args.cikti), json.dumps([issue(one) for one in found], ensure_ascii=False, indent=1))
    print(f"{len(found)} öneri" + "".join(f"\n- {one['name']} ({one['first']}, {one['count']} haber)" for one in found))
    return 0


if __name__ == "__main__":
    sys.exit(main())
