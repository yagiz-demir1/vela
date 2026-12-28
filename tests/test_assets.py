"""G-2050: Nedensellik'te endeksin ve emtianın kendisi (`vela.causal.assets`, `/api/causality/...`)."""

import json

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from vela.causal import area_reasons, assets, company_reasons, influence, market_reasons, news_pack, news_verdicts
from vela.data import market_names, news_files
from vela.data.symbols import get_symbol
from vela.web import causality_api
from vela.web.app import create_app

DAYS = pd.bdate_range("2019-01-01", periods=1400)
SHOCK = DAYS[1300]
DAY = str(SHOCK.date())


def level(moves: np.ndarray) -> pd.Series:
    return pd.Series((1 + moves / 100).cumprod() * 100, DAYS)


@pytest.fixture(scope="module")
def closes():
    """Altın yarı yarıya dolara, gümüşe bağlıdır; `SHOCK` günü kendi başına %9 düşer. DAX S&P 500'ün yarısı kadar oynar, o gün %9 düşer."""
    names = sorted({name for symbol in assets.SYMBOLS for name in assets.symbols_needed(symbol)})
    moves = dict(zip(names, np.random.default_rng(3).normal(0, 1, (len(names), len(DAYS))), strict=True))
    moves["GC=F"] = 0.5 * moves["SI=F"] - moves["DX-Y.NYB"] + moves["GC=F"] * 0.2
    moves["^GDAXI"] = 0.5 * moves["^GSPC"] + moves["^GDAXI"] * 0.3
    for name in ("GC=F", "^GDAXI", "^GSPC"):
        moves[name][1300] -= 9
    moves["XLK"][1300], moves["XLE"][1300], moves["XLU"][1300] = -14, 11, -8
    return {name: level(row) for name, row in moves.items()}


def event_of(answer: dict, day: str = DAY) -> dict:
    [event] = [event for event in answer["events"] if event.get("from", event["day"]) <= day <= event.get("until", event["day"])]
    return event


def reason(**fields) -> dict:
    return {"first": DAY, "last": DAY, "sign": -1, "sure": True, "headline": "Gold slides as dollar jumps", "url": "https://example.com/a",
            "time": f"{DAY}T08:00", "title": {"tr": "Dolar güçlendi", "en": "Dollar jumps", "de": "Dollar steigt"}, **fields}


def test_every_asset_is_in_the_symbol_list():
    for symbol in assets.SYMBOLS:
        assert get_symbol(symbol)["asset_class"] == ("emtia" if symbol in assets.COMMODITIES else "endeks")
        assert symbol in assets.symbols_needed(symbol) and all(get_symbol(name) for name in assets.symbols_needed(symbol))
    assert {assets.INDEXES[symbol][0] for symbol in assets.INDEXES} == set(market_names.MARKETS)


def test_commodity_move_is_split_into_own_other_commodities_and_dollar(closes):
    answer = assets.answer("GC=F", closes, read=[reason()])
    event = event_of(answer)
    assert (event["layer"], event["title"]["tr"], event["sure"]) == ("commodity", "Dolar güçlendi", True)
    assert list(event["shares"]) == ["Kendine özel", "Öteki emtia", "Dolar"] and sum(event["shares"].values()) == pytest.approx(event["move"])
    assert event["shares"]["Kendine özel"] < -7
    assert answer["asset"] == "emtia" and answer["blocks"] == answer["parts"] == [] and answer["sector"] is None
    assert len(answer["days"]) == len(answer["change"]) == len(answer["close"]) and answer["years"]


def test_commodity_without_a_read_reason_says_so(closes):
    assert event_of(assets.answer("GC=F", closes))["kind"] == "unknown"


def test_index_of_the_us_shows_the_three_sectors_that_moved_most(closes):
    event = event_of(assets.answer("^GSPC", closes))
    assert (event["layer"], event["kind"], event["up"]) == ("market", "wide", False)
    assert list(event["shares"]) == ["Teknoloji", "Enerji", "Elektrik hizmetleri"] and event["shares"]["Teknoloji"] == pytest.approx(-14)


def test_other_index_is_split_into_the_world_and_its_own_country(closes):
    event = event_of(assets.answer("^GDAXI", closes, areas={"market": [reason()]}))
    assert event["title"]["tr"] == "Dolar güçlendi" and list(event["shares"]) == ["Dünya borsaları", "Ülkeye özel"]
    abroad = closes["^GSPC"].pct_change()[event["from"]:event["until"]].sum() * 100
    assert event["shares"]["Dünya borsaları"] == pytest.approx(abroad / 2, abs=1) and sum(event["shares"].values()) == pytest.approx(event["move"])


def test_sector_index_is_split_into_sector_and_market(closes):
    for symbol in ("^SOX", "XBANK.IS"):
        assert all(list(event["shares"]) == ["Sektör", "Borsa"] for event in assets.answer(symbol, closes)["events"] if event["day"] >= str(DAYS[260].date()))
        assert assets.INDEXES[symbol][1] in market_names.SECTORS


def test_missing_sector_fund_does_not_hide_the_others(closes):
    event = event_of(assets.answer("^GSPC", {name: close for name, close in closes.items() if name != "XLK"}))
    assert list(event["shares"])[:2] == ["Enerji", "Elektrik hizmetleri"]


def test_the_shipped_reasons_are_complete():
    rows = [row for symbol in assets.COMMODITIES for row in assets.reasons(symbol)]
    assert len(rows) > 100
    for row in rows:
        assert set(row["title"]) == {"tr", "en", "de"} and all(0 < len(text) <= 70 for text in row["title"].values())
        assert row["url"].startswith("http") and row["headline"] and row["sign"] in (1, -1)
        assert 0 <= (pd.Timestamp(row["last"]) - pd.Timestamp(row["first"])).days <= 20
        told, first, last = (pd.Timestamp(day) for day in (row["time"][:10], row["first"], row["last"]))
        assert max((first - told).days, (told - last).days) <= 3, row  # haber dönemin içinde ya da en çok hafta sonu kadar yanında


# --- Sunucu --------------------------------------------------------------------------------------------------------

@pytest.fixture(autouse=True)
def quiet(monkeypatch):
    monkeypatch.setattr(news_files, "read", lambda name: [])
    monkeypatch.setattr(news_files, "read_moves", lambda: [])
    monkeypatch.setattr(market_reasons, "records", lambda: [])
    monkeypatch.setattr(area_reasons, "records", lambda: [])


def client(tmp_path, monkeypatch, closes, broken=()):
    def source(ticker, start, end):
        if ticker in broken or ticker not in closes:
            raise RuntimeError("bağlantı yok")
        frame = pd.DataFrame({name: closes[ticker] for name in ("open", "high", "low", "close")}).assign(volume=1.0)
        frame.index.name = "date"
        return frame[(frame.index >= pd.Timestamp(start)) & (frame.index < pd.Timestamp(end))]

    monkeypatch.setattr(causality_api, "_now", lambda: (DAYS[-1] + pd.Timedelta(days=1)).tz_localize("UTC").to_pydatetime())
    return TestClient(create_app(source=source, store_root=tmp_path / "depo", results_db=tmp_path / "sonuc.db"))


def test_api_answers_for_a_commodity_and_an_index(tmp_path, monkeypatch, closes):
    monkeypatch.setattr(assets, "reasons", lambda symbol: [reason()])
    monkeypatch.setattr(area_reasons, "records", lambda: [reason(market="DE", area="")])
    web = client(tmp_path, monkeypatch, closes)
    for symbol in ("GC=F", "^GDAXI"):
        answer = web.get(f"/api/causality/{symbol}").json()
        assert event_of(answer)["title"]["tr"] == "Dolar güçlendi"
        assert answer["sources_missing"] == answer["prices_missing"] == answer["notes"] == [] and answer["name"]
        json.dumps(answer, allow_nan=False)


def test_api_reads_the_daily_news_of_unread_days(tmp_path, monkeypatch, closes):
    row = {"day": DAY, "time": f"{DAY}T14:00", "title": "Gold slides", "url": "https://example.com/a", "sites": 9}
    asked = []
    monkeypatch.setattr(news_files, "read", lambda name: asked.append(name) or [row])
    monkeypatch.setattr(news_verdicts, "UNTIL", "")
    monkeypatch.setattr(company_reasons, "UNTIL", "")
    web = client(tmp_path, monkeypatch, closes)
    assert event_of(web.get("/api/causality/GC=F").json())["title"] == "Gold slides" and asked == [news_pack.name("GC=F")]
    assert event_of(web.get("/api/causality/^GDAXI").json())["title"] == "Gold slides" and asked[1:] == [news_pack.area_name("DE")]


def test_api_names_what_is_missing(tmp_path, monkeypatch, closes):
    def closed(name):
        raise OSError("bağlantı yok")

    monkeypatch.setattr(news_files, "read", closed)
    answer = client(tmp_path, monkeypatch, closes, broken=["XLK"]).get("/api/causality/^GSPC").json()
    assert answer["sources_missing"] == ["pack"] and answer["prices_missing"] == ["XLK"]


def test_api_needs_the_price_of_the_dollar(tmp_path, monkeypatch, closes):
    failed = client(tmp_path, monkeypatch, closes, broken=["DX-Y.NYB"]).get("/api/causality/GC=F")
    assert failed.status_code == 502 and "DX-Y.NYB" in failed.json()["detail"]


def test_api_refuses_a_short_history(tmp_path, monkeypatch, closes):
    short = client(tmp_path, monkeypatch, closes | {"GC=F": closes["GC=F"].iloc[-200:]}).get("/api/causality/GC=F")
    assert short.status_code == 422


def test_searchable_names_every_sector_with_a_stock_that_has_its_news(tmp_path, monkeypatch, closes):
    found = client(tmp_path, monkeypatch, closes).get("/api/causality/searchable").json()
    assert set(found["assets"]) == set(assets.SYMBOLS)
    keys = [(row["country"], row["name"]) for row in found["sectors"]]
    assert len(keys) == len(set(keys)) and {home for home, _ in keys} == {"us", "tr", "de", "uk", "jp"}
    for row in found["sectors"]:
        assert influence.country(row["stock"]) == row["country"] and influence.peers(row["stock"]).name == row["name"]
    stock = next(row["stock"] for row in found["sectors"] if (row["country"], row["name"]) == ("us", "Teknoloji"))
    listed = get_symbol(stock)
    assert market_names.sector(stock, listed["exchange"], listed["sector"]) == "Teknoloji"  # yarı iletken ya da haberi olmayan üye değil
