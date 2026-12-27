"""Günün kısa haber listesi (G-1611, Yağız 27.12): günde yaklaşık 1.500 başlıktan, bağlı yapay zekânın okuyacağı birkaç olay.

Haber arşivindeki olay (`event`; aynı haberin başlıkları) şu üçünü sağlarsa listeye girer:

1. Model önemli dedi (başlıklarından en az biri `important`).
2. En az `headline_log.IMPORTANT_ORGS` farklı kuruluş yazdı (`orgs`) ya da önemli başlık resmî kurumun kendi duyurusu
   (`headline_log.OFFICIAL`, G-1922): haberin kaynağı kurumdur, gazetelerin yazması beklenmez.
3. İlgili piyasa oynadı: olayın ilk gününden sonraki ilk iki kapanıştan birinde günlük değişim, önceki `NORMAL` günün günlük
   değişimlerinin standart sapmasının en az `MOVED` katı.

`always` türler (savaş, faiz kararı, darbe, ülke temerrüdü, banka batması, hükümet değişikliği) üçüncü koşulu beklemez: fiyata
henüz yansımamış olabilirler. İki kapanış henüz yoksa olay elenmiş değil, bekliyor sayılır (`waiting`).

İlgili piyasa (`_related`): başlıklarda adı geçen şirketin hissesi; şirket yoksa türün emtiası ve bölgenin endeksi. Magazin
haberi de şirket adı taşıyorsa hissesiyle ölçülür. Hareketin yönü verilmez ve habere bağlanmaz: aynı gün başka haber de vardır,
haber olmasa da yaklaşık her dokuz piyasadan biri iki kapanışta bu sınırı aşar (ölçüm: 21 sembol, 2024–2026).
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Collection
from datetime import date, timedelta

import numpy as np
import pandas as pd

from vela.causal import events, headline_log, headlines
from vela.data import company_names, news

NORMAL = 60
MOVED = 2.0
SESSIONS = 2  # haber kapanıştan sonra gelmiş olabilir
REPORTS = 5
MAX_COMPANIES = 4
COMPANY_SHARE = 1 / 3  # şirket, olayın başlıklarının en az bu payında geçmeli
REGION_INDEX = {"tr": ("XU100.IS",), "abd": ("^GSPC",), "avrupa": ("^STOXX50E",), "asya": ("^N225", "^HSI"), "dunya": ("^GSPC",),
                "diger": ("^GSPC",)}
OIL_AND_GOLD = ("BZ=F", "GC=F")
TYPE_MARKETS = {"jeopolitik": OIL_AND_GOLD, "enerji": OIL_AND_GOLD, **{kind: ("GC=F",) for kind in events.RATE_LABELS}}
REGION_MARKETS = {"ortadogu": OIL_AND_GOLD, "rusya_ukrayna": OIL_AND_GOLD}  # bölgenin listede endeksi yok
ALWAYS = frozenset({"jeopolitik:catisma", events.UNSURE, *events.RARE})  # UNSURE: nadir türde iki cevap uyuşmadı


def always(kind: str) -> bool:
    return kind in ALWAYS or kind.split(":")[0] in events.RATE_LABELS


def _main_type(kinds: pd.Series) -> str:
    """Olayın en sık türü; eşitlikte `always` tür, sonra "diger" olmayan. "Belirsiz" ancak başka tür yoksa."""
    counts = (kinds[kinds != events.UNSURE] if (kinds != events.UNSURE).any() else kinds).value_counts()
    return max(counts.index, key=lambda kind: (counts[kind], always(kind), kind not in ("", "diger"), kind))


def _related(kind: str, region: str, titles: list[str]) -> list[str]:
    if kind.startswith(("sert_yukselis:", "sert_dusus:")):
        return [kind.split(":", 1)[1]]  # haber o piyasanın kendi hareketi
    named = Counter(symbol for title in titles for symbol in company_names.find(title))
    companies = [symbol for symbol, count in named.most_common(MAX_COMPANIES) if count >= COMPANY_SHARE * len(titles)]
    markets = TYPE_MARKETS.get(kind.split(":")[0], ())
    if companies and not markets:
        return companies
    # savaş ya da enerji haberindeki şirket adı rastlantı olabilir ("USS Gerald R. Ford"): emtia da ölçülür
    return list(dict.fromkeys((*companies, *markets, *REGION_INDEX.get(region, ()), *REGION_MARKETS.get(region, ()))))


def _reports(rows: pd.DataFrame) -> list[dict]:
    """Önce önemli başlıklar, kuruluş başına bir tane."""
    owner = headlines.organisations()
    ordered = rows.sort_values(["important", "seen_utc"], ascending=[False, True], kind="stable")
    first = ordered[~ordered["source"].map(lambda source: owner.get(source, source)).duplicated()]
    return first[["source", "title", "url"]].head(REPORTS).to_dict("records")


def _events(rows: pd.DataFrame, since: str, until: str) -> list[dict]:
    """İlk haberi `since`–`until` içinde olan olaylar; önemli ve geniş (`wide`; ya da resmî) olanların türü, piyasaları ve haberleri de."""
    named = rows[rows["event"] != ""]
    opened = named.groupby("event")["date"].min()
    chosen = opened[(opened >= since) & (opened <= until)]
    named = named[named["event"].isin(chosen.index)]
    count = pd.to_numeric(named["orgs"], errors="coerce").fillna(0).astype(int).groupby(named["event"]).max()
    marked = named[named["important"] == "1"]
    official = marked["source"].isin({news.SOURCES[code].title for code in headline_log.OFFICIAL})
    wide = (set(count.index[count >= headline_log.IMPORTANT_ORGS]) & set(marked["event"])) | set(marked.loc[official, "event"])
    parts = dict(list(named[named["event"].isin(wide)].groupby("event")))  # yalnız kalanlar tek tek okunur: günde binden çok olay var
    found = []
    for key, day in chosen.items():
        event = {"id": key, "date": day, "orgs": int(count[key]), "wide": key in wide}
        if event["wide"]:
            part = parts[key]
            marked = part[part["important"] == "1"]
            kind, region = _main_type(marked["type"]), marked["region"].mode().iloc[0]
            reports = _reports(part)
            event |= {"type": kind, "region": region, "title": reports[0]["title"], "reports": reports,
                      "symbols": _related(kind, region, part["title"].tolist())}
        found.append(event)
    return found


def symbols_needed(rows: pd.DataFrame, since: str, until: str) -> list[str]:
    """Listeyi kurmak için fiyatı gereken semboller."""
    return sorted({symbol for event in _events(rows, since, until) if event["wide"] for symbol in event["symbols"]})


def _move(close: pd.Series, day: str) -> tuple[float | None, bool] | None:
    """(ilk iki kapanıştaki en büyük hareket, normalin katı; iki kapanış da oluştu mu); normali ölçecek geçmiş yoksa None."""
    first = int(close.index.searchsorted(pd.Timestamp(day)))
    last = min(first + SESSIONS, len(close))
    if first < NORMAL + 1:
        return None
    logs = np.log(close.to_numpy(dtype=float)[first - NORMAL - 1: last])
    changes = np.diff(logs)
    usual = float(changes[:NORMAL].std(ddof=1))
    after = np.abs(changes[NORMAL:])
    return (round(float(after.max()) / usual, 1) if len(after) and usual > 0 else None), last - first == SESSIONS


def _judge(event: dict, closes: dict[str, pd.Series], late: Collection[str]) -> dict:
    """Olaya `moved` ve `reason` ekler: "moved", "always", "waiting", "no_price" ya da "quiet" (elendi)."""
    measured = {symbol: move for symbol in event["symbols"] if symbol in closes and (move := _move(closes[symbol], event["date"]))}
    moved = [{"symbol": symbol, "times": times} for symbol, (times, _) in measured.items() if times is not None and times >= MOVED]
    if moved:
        reason = "moved"
    elif always(event["type"]):
        reason = "always"
    elif len(measured) < len(event["symbols"]):
        reason = "no_price"
    else:
        open_ones = {symbol for symbol, (_, complete) in measured.items() if not complete}
        reason = "no_price" if open_ones & set(late) else "waiting" if open_ones else "quiet"
    return {**event, "moved": sorted(moved, key=lambda row: -row["times"]), "reason": reason}


def daily(rows: pd.DataFrame, closes: dict[str, pd.Series], since: str, until: str, late: Collection[str] = ()) -> dict:
    """`rows`: arşiv satırları (`headline_archive.COLUMNS`; olayların ilk günü görülsün diye `since`ten birkaç gün öncesi de).

    `late`: fiyatı gecikmiş semboller; onların beklenen kapanışı "bekliyor" değil "fiyatı yok" sayılır.
    `events`: listeye giren olaylar, yeni gün ve çok kuruluş önce. `days`: her gün kaç başlık, olay, önemli ve geniş olay vardı,
    kaçı kaldı, kaçı kapanış bekliyor, kaçının fiyatı yok."""
    found = _events(rows, since, until)
    judged = [_judge(event, closes, late) for event in found if event["wide"]]
    kept = sorted((event for event in judged if event["reason"] in ("moved", "always")),
                  key=lambda event: (event["date"], event["reason"] == "moved", event["orgs"]), reverse=True)
    days, day = [], date.fromisoformat(until)
    while (name := day.isoformat()) >= since:
        reasons = Counter(event["reason"] for event in judged if event["date"] == name)
        days.append({"date": name, "headlines": int((rows["date"] == name).sum()),
                     "events": sum(event["date"] == name for event in found), "wide": sum(reasons.values()),
                     "kept": reasons["moved"] + reasons["always"], "waiting": reasons["waiting"], "no_price": reasons["no_price"]})
        day -= timedelta(days=1)
    return {"events": [{name: value for name, value in event.items() if name != "wide"} for event in kept], "days": days}
