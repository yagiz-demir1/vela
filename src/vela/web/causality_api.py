"""Strateji atölyesi → Nedensellik ekranının sunucu yolları (G-1615).

- `GET /api/causality/{symbol}?sector=`: hissenin (ya da `sector` ile sektörünün) son beş yılı ve kaynaklarıyla bloklar (`causal.five_years`,
  `causal.block_sources`). `sources_missing`: o an okunamayan kaynaklar; `prices_missing`: fiyatı alınamayan benzer şirketler.
  Nedenlerden birinin ya da hissenin kendi fiyatı yoksa 502, hissenin geçmişi kısaysa 422.
  `events`: hazır haber paketinin (`data.news_files`) borsa, sektör ve şirket olayları ve o günkü hareket; paket alınamazsa `sources_missing`de "pack".
  Endeks ve emtiada (`causal.assets`) aynı cevap bloksuzdur; `asset` alanı vardır, `sector` okunmaz. Aşağıdaki yollar yalnız hisseler içindir.
- `GET /api/causality/searchable`: hisseler dışında aranabilenler (G-2051). Sektörün `stock`u: `sector` ile sorulacak hisse.
- `GET /api/causality/{symbol}/notes?sector=`: bağlı yapay zekânın bloklara yazdığı notlar (`ui.block_notes`); ilk yolun cevabında da vardır.
- `GET /api/causality/{symbol}/linked?sector=&record=`: bağlı olduğu veriler ve ne kadarının yansıdığı (`causal.linked`, G-1619); hatalar ilk yoldaki gibi.
  Fiyatı alınamayan veri `prices_missing`dedir.
- `GET /api/causality/{symbol}/similar?day=&sector=&peers=&record=`: o güne benzeyen geçmiş günler (`causal.similar_days`); yalnız ayrılmış dönemden önce.

Her cevapta türü (`kind`) vardır; `linked`te her bağın her süresindedir. Tahmin yalnız `record` ile, yani ekranda açılınca kaydedilir (`causal.forecasts`;
yapay zekânın ve toplu sorguların baktığı girmez, G-2255), `track` o kaydın bugüne
kadarki isabetidir (G-2149).

Bloklar ayrılmış dönemin fiyatını da okur: ekran geçmişi açıklar, kural sınamaz (karar 26.12.2026). Yapay zekâ
bağlantısı o dönemin yalnız gün ve kaynaklarını verir (`ai_link.causes`).
"""

from __future__ import annotations

from contextlib import suppress
from datetime import UTC, date, datetime
from functools import lru_cache, partial
from pathlib import Path
from typing import Any, Callable

import pandas as pd
from fastapi import FastAPI, HTTPException

from vela.causal import area_reasons, assets, block_sources, company_reasons, five_years, forecasts, influence, institution_moves, linked, market_reasons, news_pack, news_times, news_verdicts, similar_days, weekly
from vela.data import calendar, company_filings, daily_series, event_effect, market_names, news, news_files, pack_sync, rates
from vela.data.corporate_actions import get_corporate_actions
from vela.data.symbols import get_symbol
from vela.ui import block_notes
from vela.validation.holdout import holdout_start
from vela.web import calendar_api, news_api, world_events_api


def _now() -> datetime:
    return datetime.now(UTC)


def _earnings(days: pd.DatetimeIndex, symbol: str, source: Callable | None, cache_dir: Path | None) -> list[dict]:
    found = get_corporate_actions(symbol, source=source, cache_dir=cache_dir)
    if found.get("warning"):
        raise OSError(found["warning"])
    return block_sources.earnings(days, symbol, found["events"])


def _headlines(days: pd.DatetimeIndex, symbol: str, blocks: list[dict]) -> list[dict]:
    folder = pack_sync.default_dir()
    news_api.auto_archive_refresh(folder)  # haber sayfası açılmamış olabilir: eski arşiv "haber yok" diye okunmasın
    table = news_api.archive_table(folder)
    if table is None:
        raise OSError("Haber arşivi inmemiş.")
    return block_sources.headlines(days, symbol, table, blocks)


def _layers(symbol: str, sector: bool) -> tuple[dict[str, list[dict]], list[str]]:
    """Hazır haber paketinden hissenin borsası, sektörü ve kendisi; paketten biri bile alınamadıysa ["pack"], alınanlar durur."""
    row = get_symbol(symbol)
    names = {"market": market_names.market(row["exchange"]), "sector": market_names.sector(symbol, row["exchange"], row["sector"])}
    return _read_layers(names, None if sector else symbol)


def _read_layers(names: dict[str, str | None], symbol: str | None) -> tuple[dict[str, list[dict]], list[str]]:
    files = {layer: news_pack.area_name(area) for layer, area in names.items() if area} | ({"company": news_pack.name(symbol)} if symbol else {})
    found = {}
    for layer, name in files.items():
        with suppress(OSError):
            found[layer] = news_files.read(name)
    found |= {layer: news_verdicts.kept(area, found[layer]) for layer, area in names.items() if layer in found}
    if "company" in found:
        found["company"] = news_times.corrected(symbol, found["company"])
    complete = len(found) == len(files)
    try:
        moves = news_files.read_moves()
    except OSError:
        moves, complete = [], False
    found |= {layer: found.get(layer, []) + institution_moves.kept(area, moves) for layer, area in names.items()}
    return found, [] if complete else ["pack"]


@lru_cache(maxsize=1)
def _sectors() -> list[dict]:
    """Sektör, adına ölçüldüğü hisseyle: haberi en çok üyesininki olan ilk hisse (sektörün haberi hissesinden okunur)."""
    found = []
    for (home, name), members in influence.sectors().items():
        rows = [get_symbol(symbol) for symbol in members]
        areas = [market_names.sector(row["symbol"], row["exchange"], row["sector"]) for row in rows]
        most = max(areas, key=lambda area: (areas.count(area), area is not None))
        found.append({"country": home, "name": name, "stock": members[areas.index(most)]})
    return found


def register_causality_routes(app: FastAPI, *, read_daily: Callable[[str], pd.DataFrame], events_source: Callable[[str], dict[str, Any]] | None = None,
                              store_root: Path | str | None = None, prefetch: Callable[[list[str]], None] = lambda symbols: None) -> dict[str, Callable[[dict], tuple[str, str, float] | None]]:
    """Kaydedilen tahminin sonucunu okuyan işlevleri döndürür: kaynak → işlev (`forecasts_api`)."""
    cache_dir = Path(store_root) / "olaylar" if store_root is not None else None

    def group_of(symbol: str, sector: bool) -> influence.Peers | None:
        try:
            group = influence.peers(symbol)
        except ValueError as error:
            raise HTTPException(404, "Yalnız listedeki hisseler ölçülür.") from error
        if sector and group is None:
            raise HTTPException(422, "Sektörü ölçülemiyor: yeterli benzer şirket yok.")
        return group

    def read(symbols: list[str]) -> tuple[dict[str, pd.Series], list[str]]:
        """Kapanışlar ve alınamayanlar: alınamayan benzer şirket ötekileri düşürmez, ekran eksik olduğunu yazar."""
        closes, missing, now = {}, [], _now()
        prefetch(symbols)
        for name in symbols:
            try:
                closes[name] = event_effect.finished(read_daily(name)["close"].dropna(), name, now)
            except Exception:
                missing.append(name)
        return closes, missing

    def refuse(needed: list[str]) -> None:
        if needed:
            raise HTTPException(502, f"Fiyatı alınamadı: {', '.join(needed)}")

    def read_closes(symbol: str, sector: bool, peers: bool = False) -> tuple[dict[str, pd.Series], list[str]]:
        group = group_of(symbol, sector)
        others = {influence.country(name) for name in group.members} - {influence.country(symbol)} if peers and group else ()
        abroad = [name for home in others for name in (influence.MARKET[home], influence.CURRENCY[home])]  # ortak sepetteki öbür ülke
        closes, missing = read([*influence.symbols_needed(symbol), *abroad])
        refuse([name for name in missing if name == symbol or not (name in abroad or (group and name in (*group.members, *group.stand_ins)))])
        return closes, missing

    def sources(symbol: str, home: str, days: pd.DatetimeIndex, blocks: list[dict], sector: bool) -> tuple[list[dict], list[str]]:
        readers = {
            "rates": lambda: block_sources.rate_decisions(days, home, calendar.load(calendar_api.calendar_path()),
                                                          rates.load_history(block_sources.BANK[home][1])),
            "world": lambda: block_sources.world(days, symbol, home, world_events_api.world_events()),
        }
        return block_sources.gather(readers | ({} if sector else {"news": partial(_headlines, days, symbol, blocks)}))

    def filed(symbol: str, days: pd.DatetimeIndex) -> tuple[list[dict], list[str]]:
        """Şirketin bilançoları ve resmî bildirimleri: hem blokların kaynağı hem Etkiler'in şirket olayı."""
        return block_sources.gather({
            "earnings": partial(_earnings, days, symbol, events_source, cache_dir),
            "filings": lambda: block_sources.filings(days, symbol, company_filings.read(symbol, news.load(news_api.headlines_path()))),
        })

    def asset(symbol: str) -> dict:
        closes, missing = read(assets.symbols_needed(symbol))
        refuse([name for name in missing if name in assets.required(symbol)])
        market, area = assets.INDEXES.get(symbol, (None, None))
        layers, no_pack = _read_layers({"market": market} if market else {}, None if market else symbol)
        try:
            found = assets.answer(symbol, closes, layers=layers, read=assets.reasons(symbol),
                                  reasons=market_reasons.of(market), areas=area_reasons.of_index(market, area))
        except five_years.TooShort as error:
            raise short(error) from error
        return {**found, "kind": forecasts.EXPLANATION, "name": get_symbol(symbol)["name"], "sources_missing": no_pack, "prices_missing": missing, "notes": []}

    def short(error: Exception) -> HTTPException:
        return HTTPException(422, "Geçmişi 250 günden kısa, ölçülemez.")

    @app.get("/api/causality/searchable")
    def searchable() -> dict:
        return {"sectors": _sectors(), "assets": assets.SYMBOLS}

    @app.get("/api/causality/{symbol}")
    def causality(symbol: str, sector: bool = False) -> dict:  # async değil: indirme diğer istekleri bekletmesin
        if symbol in assets.SYMBOLS:
            return asset(symbol)
        closes, missing = read_closes(symbol, sector)
        layers, no_pack = _layers(symbol, sector)
        own, unread = ([], []) if sector else filed(symbol, closes[symbol].index)
        listed = get_symbol(symbol)
        try:
            found = five_years.answer(symbol, closes, sector=sector, layers=layers, filed=own, read=None if sector else company_reasons.of(symbol),
                                      unfiled=bool(unread) or not company_filings.complete(symbol),
                                      areas=area_reasons.of(symbol, listed["exchange"], listed["sector"]),
                                      reasons=market_reasons.of(market_names.market(listed["exchange"])))
        except five_years.TooShort as error:
            raise short(error) from error
        blocks = found["blocks"]
        rows, closed = sources(symbol, found["country"], closes[symbol].index, blocks, sector)
        rows, closed = own + rows, unread + closed
        for block, attached in zip(blocks, block_sources.attach(closes[symbol].index, blocks, rows), strict=True):
            block["sources"] = attached
        return {**found, "kind": forecasts.EXPLANATION, "name": listed["name"], "sources_missing": closed + no_pack, "prices_missing": missing,
                "notes": block_notes.notes(symbol, sector=sector)}

    @app.get("/api/causality/{symbol}/notes")
    def causality_notes(symbol: str, sector: bool = False) -> list[dict]:
        return block_notes.notes(symbol, sector=sector)

    @app.get("/api/causality/{symbol}/linked")
    def causality_linked(symbol: str, sector: bool = False, record: bool = False) -> dict:
        group, home = group_of(symbol, sector), influence.country(symbol)
        series = linked.symbols_of(home)
        closes, missing = read(list(dict.fromkeys((symbol, *series, *(group.members if group else ())))))
        refuse([name for name in missing if name in (symbol, influence.MARKET[home])])
        policy = rates.load_history("TRY") if home == "tr" else None
        last = weekly.last_week([symbol, *(name for name in series if name in closes)], _now())
        try:
            found = linked.answer(symbol, closes, {name: daily_series.load(name) for name in linked.yields_of(home)}, policy, last, sector=sector)
        except five_years.TooShort as error:
            raise HTTPException(422, "Geçmişi 2 yıldan kısa, ölçülemez.") from error
        now = _now()
        if record:
            forecasts.record(linked.forecasts(symbol, found, last, closes, str(now.date()), sector=sector), now)
        return {**found, "track": forecasts.track("linked", now), "name": get_symbol(symbol)["name"], "prices_missing": missing}

    @app.get("/api/causality/{symbol}/similar")
    def causality_similar(symbol: str, day: date, sector: bool = False, peers: bool = False, record: bool = False) -> dict:
        closes, _ = read_closes(symbol, sector, peers)
        members = [symbol]
        if peers and not sector and (group := influence.peers(symbol)):
            members += [name for name in group.others(symbol)
                        if {name, influence.MARKET[influence.country(name)], influence.CURRENCY[influence.country(name)]} <= set(closes)]
        companies = []
        for name in members:
            try:
                measured, level = five_years.measure(name, closes, sector=sector)
            except five_years.TooShort as error:
                if name == symbol:
                    raise short(error) from error
                continue
            companies.append((name, measured.days, level))
        if pd.Timestamp(day) not in companies[0][1].index:
            raise HTTPException(404, "Bu gün ölçülemedi.")
        now = _now()
        found = similar_days.similar(companies, str(day), until=holdout_start() or str(now.date()))
        if record and day == companies[0][1].index[-1].date() == closes[symbol].index[-1].date():  # kuru geç kesinleşen hissenin son kapanışı daha yeni olabilir
            forecasts.record(similar_days.forecasts(symbol, found, str(day), sector=sector, peers=peers), now)
        return found | {"track": forecasts.track("similar", now)}

    def after_linked(one: dict) -> tuple[str, str, float] | None:
        symbol = one["symbol"]
        group, home = group_of(symbol, one["sector"]), influence.country(symbol)
        closes, _ = read([influence.MARKET[home], *(group.members if one["sector"] else (symbol,))])
        return linked.after(one, closes, weekly.last_week([symbol, influence.MARKET[home]], _now()))

    def after_similar(one: dict) -> tuple[str, str, float] | None:
        if not one["sector"]:
            return similar_days.after(one, read([one["symbol"]])[0][one["symbol"]])
        closes, _ = read_closes(one["symbol"], True)
        return similar_days.after(one, five_years.measure(one["symbol"], closes, sector=True)[1])

    return {"linked": after_linked, "similar": after_similar}
