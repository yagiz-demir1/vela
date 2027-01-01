"""Haber olayının o günkü hareketi (G-1938): önce borsayı, sonra sektörü, en son şirketi ilgilendiren olaylar.

Adayı haber seçer (`news_pack`); yalnız katmanının payı o gün olağan aralığından çıktıysa olaydır (G-1947): en çok yazılan haberlerin çoğu bayram,
spor ve tanıtımdır. Elle yazılan sebep ve şirketin bildirimi bu elemeye girmez. Bir haber en geniş katmanında bir kez yazılır.

- Borsayı sarsan günün sebebi elle yazılmışsa (`market_reasons`) o gün borsa katmanında yalnız o durur; adı ve sebebi dile göre sözlüktür.
- Okunmuş haber (`news_verdicts`) yalnız borsa ya da sektör açıkladığı yönde (`sign`) gittiyse olaydır; `read`: sebebi yapay zekânın yorumudur.
- Şirketin bilançosu ve resmî bildirimi (`company_events`) şirket katmanındadır: `kind` "earnings" ya da "filing"; adını ekran yazar.
- Aynı gün aynı katmanda bir olay vardır (G-2003); günün öbür haberi onun `more`undadır (`MORE`).
- Sert hareketin (`sharp_moves`) bütün günleri tek olaydır: `from`, `until`; `day` en sert günüdür, `move` ve `shares` dönemindir. Şirketinkinin
  sebebi okunmuş haberdir (`company_reasons`), yoksa en sert gününün (ya da hareketin yarısının) bilançosu ya da önemli bildirimi, o da yoksa
  `kind` "unknown". Borsanın ya da sektörün haberi olmayan hareketinin sebebi de okunmuştur (`area_reasons`), o da yoksa `kind` "wide"dır;
  `up` borsanın ya da sektörün kendi yönüdür.
- `title`: basının başlığı ya da dile göre sözlük; sözlükse basının kendi başlığı `headline`dadır (G-2002).
- `day`: haberin yansıyabileceği ilk işlem günü (`block_sources.session`); okunmuş borsa haberinde açıkladığı gün (`on`).
- `shares`: o günün hareketi, yüzde puan; toplamı `move`dur. Sektörü ölçülemeyen günde yalnız "company" ve "market" vardır.
- `usual`: önceki `WINDOW` günün %5–%95 aralığı; `beyond`: hareket onun dışında mı.

Aynı gün olması, hareketin o haberden geldiğini kanıtlamaz.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable

import pandas as pd

from vela.causal import area_reasons, blocks, company_events, company_reasons
from vela.causal.block_sources import session
from vela.causal.influence import WINDOW
from vela.causal.sharp_moves import SharpMove

LAYERS = ("market", "sector", "company")
FILED = ("kind", "code", "codes", "again", "title", "url", "eps_estimate", "eps_actual", "surprise_pct")
A_DAY = 2  # katman başına günde en çok
MIN_DAYS = 60  # ekranda yazan olağan aralık için
FEWEST = 20  # payın oynayıp oynamadığına bakmak için: yeni hissenin ilk aylarında da olay görünsün
MORE = ("kind", "code", "title", "headline", "url", "why", "why_url", "read", "eps_estimate", "eps_actual", "surprise_pct")
BY_SECTOR = ["rate", "oil", "gold", "currency", "rest"]
KEPT = ("time", "title", "headline", "url", "sites", "named", "of", "said", "why", "why_url", "up", "down", "read")


def events(days: pd.DatetimeIndex, symbol: str, measured: pd.DataFrame, layers: dict[str, list[dict]], *, company: bool = True,
           reasons: dict[str, dict] | None = None, own: Iterable[dict] = (), market: pd.Series | None = None,
           sharp: Iterable[SharpMove] = (), read: list[dict] | None = None, unfiled: bool = False,
           areas: dict[str, list[dict]] | None = None) -> list[dict]:
    """`days`: işlem günleri; `measured`: `influence.Influence.days`; `layers`: katman → `news_pack` satırları; `company=False`: sektörün
    kendisi ölçülüyor, şirket payı yok; `reasons`: `market_reasons.of`; `own`: `company_events.choose`; `market`: borsanın kendi günlük hareketi;
    `sharp`: `sharp_moves.find`; `read`: `company_reasons.of`; `unfiled`: şirketin bilançosu ya da bildirimleri okunamadı, sebep yine de vardır
    belki: "bulunamadı" denmez; `areas`: `area_reasons.of`. Eskiden yeniye."""
    seen, taken, found = set(), defaultdict(int), []
    low, high = _usual(measured["move"])
    parts = {"market": measured["market"], "sector": measured[BY_SECTOR].sum(axis=1).where(measured["by_sector"]), "company": measured["own"]}
    went = parts | ({} if market is None else {"market": market.reindex(measured.index)})  # borsaya ters giden hissede payın yönü borsanınki değildir
    moved = {layer: _outside(part) for layer, part in parts.items()}

    def add(layer: str, day: pd.Timestamp, row: dict) -> None:
        move = float(measured.at[day, "move"])
        usual = None if pd.isna(low[day]) else [float(low[day]), float(high[day])]
        found.append({"layer": layer, "day": str(day.date()), **row, "move": move, "shares": _shares(measured.loc[day], company),
                      "usual": usual, "beyond": bool(usual and not usual[0] <= move <= usual[1])})

    for name, reason in (reasons or {}).items():
        day = pd.Timestamp(name)
        if day in measured.index:
            taken["market", day] = A_DAY
            links = dict(zip(("url", "why_url"), reason["sources"], strict=False))
            add("market", day, {"title": reason["title"], "why": reason["why"], **links})
    for row in own:
        taken["company", row["session"]] += 1
        add("company", row["session"], {name: row[name] for name in FILED if name in row})
    for layer in LAYERS:
        for row in sorted(layers.get(layer, ()), key=lambda row: -row["sites"]):
            day = pd.Timestamp(row["on"]) if row.get("on") else session(days, symbol, f"{row['time']}+00:00")
            headline = row.get("headline", row["title"])
            if day not in measured.index or (headline, day) in seen:
                continue
            if layer == "company" and read is not None and str(day.date()) <= company_reasons.UNTIL:
                continue  # okunmuş gün: hareketi açıklayan haber `read`dedir
            if not moved[layer][day] or row.get("sign", 0) * went[layer][day] < 0:
                continue  # `seen`e girmez: borsa sakin, şirket oynadıysa aynı haber şirket olayıdır
            seen.add((headline, day))  # günü dolu katmana sığmayan haber de: dar katmanda şirketin haberi gibi görünmesin
            if taken[layer, day] == A_DAY:
                continue
            taken[layer, day] += 1
            add(layer, day, {name: row[name] for name in KEPT if name in row})
    left = list(read or [])
    for period in sharp:
        if event := _sharp(found, measured, period, went, left, searched=read is not None and not unfiled, company=company, areas=areas or {}):
            found.insert(0, event)  # aynı günün öbür olayı bunun içine girer
    return _together(sorted(found, key=lambda event: (event["day"], LAYERS.index(event["layer"]), -event.get("sites", 10**6))))


def _sharp(found: list[dict], measured: pd.DataFrame, period: SharpMove, went: dict[str, pd.Series], left: list[dict], *, searched: bool,
           company: bool, areas: dict[str, list[dict]]) -> dict | None:
    """Sert dönemin yeni olayı. Dönemi anlatan bir olay varsa dönem onun olur, yenisi eklenmez. `left`: henüz kullanılmamış okunmuş sebepler;
    `searched`: şirketin haberleri ve bildirimleri tam, yoksa sebep "bulunamadı" denmez."""
    days = measured.loc[period.first:period.last]
    share = {"company": days["own"], "market": days["market"], "sector": days[BY_SECTOR].sum(axis=1)}[period.layer]
    whole = float(share.sum())
    toward = share if whole > 0 else -share
    parts = {"company": days["own"]} if company else {}
    if days["by_sector"].any():
        parts["sector"] = days[BY_SECTOR].sum(axis=1)
    parts["market"] = days["market"]
    move, points = blocks.together(days["move"].to_numpy(), pd.DataFrame(parts).to_numpy())
    of_period = {"from": str(period.first.date()), "until": str(period.last.date()), "move": move,
                 "shares": dict(zip(parts, points.tolist(), strict=True)), "usual": None, "beyond": True}
    names = {str(day.date()): float(size) for day, size in toward.items()}  # günün hareketi, dönemin yönünde
    sharpest = max(names, key=names.get)
    telling = [event for event in found if event["layer"] == period.layer and names.get(event["day"], 0) > 0
               and (period.layer != "company" or company_events.tells(event))]
    if period.layer == "company" and (row := company_reasons.match(measured.index, period, whole, left)):
        left.remove(row)
        return {"layer": period.layer, "day": telling[0]["day"] if telling else sharpest, **_told(row), **of_period}
    main = max(telling, key=lambda event: names[event["day"]], default=None)
    if main and (main["day"] == sharpest or sum(names[day] for day in {event["day"] for event in telling}) >= abs(whole) / 2):
        main |= of_period
        return None
    if period.layer == "company":
        return {"layer": period.layer, "day": sharpest, "kind": "unknown", **of_period} if searched and of_period["until"] <= company_reasons.UNTIL else None
    own = went[period.layer].reindex(days.index).sum()
    if row := area_reasons.match(toward, own, areas.get(period.layer, [])):
        if same := next((event for event in found if event.get("title") == row["title"] and event["layer"] != "company"
                         and event.get("from", event["day"]) <= of_period["until"] and of_period["from"] <= event.get("until", event["day"])), None):
            return _once(same, period, of_period)
        return {"layer": period.layer, "day": sharpest, **_told(row), **of_period}
    return {"layer": period.layer, "day": sharpest, "kind": "wide", "up": bool(own > 0), **of_period}


def _once(event: dict, period: SharpMove, of_period: dict) -> None:
    """Haberi listede olan dönem: olay geniş katmanında kalır, iki dönemin uzunu onun olur."""
    if "from" not in event or period.last - period.first > pd.Timestamp(event["until"]) - pd.Timestamp(event["from"]):
        event |= of_period
    event["layer"] = min(event["layer"], period.layer, key=LAYERS.index)


def _told(row: dict) -> dict:
    """Okunmuş sebebin ekrana giden alanları."""
    return {name: row[name] for name in ("title", "headline", "url", "time", "sure")} | {"read": True}


def _together(events: list[dict]) -> list[dict]:
    """Aynı gün ve katmanın olayları tek olay: ilki kalır, ötekiler onun `more`una girer."""
    kept: dict[tuple, dict] = {}
    for event in events:
        first = kept.setdefault((event["day"], event["layer"]), event)
        if first is not event:
            first.setdefault("more", []).append({name: event[name] for name in MORE if name in event})
    return list(kept.values())


def _usual(moves: pd.Series, least: int = MIN_DAYS) -> tuple[pd.Series, pd.Series]:
    ranges = moves.rolling(WINDOW, min_periods=least).quantile
    return ranges(0.05).shift(1), ranges(0.95).shift(1)


def _outside(moves: pd.Series) -> pd.Series:
    low, high = _usual(moves, FEWEST)
    return (moves < low) | (moves > high)


def _shares(day: pd.Series, company: bool) -> dict[str, float]:
    shares = {"company": float(day["own"])} if company else {}
    if day["by_sector"]:
        shares["sector"] = float(day[BY_SECTOR].sum())
    return shares | {"market": float(day["market"])}
