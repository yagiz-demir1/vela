"""G-1615: Nedensellik ekranının cevabı (`vela.causal.five_years`, `/api/causality/...`)."""

import json

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from test_influence import DAYS, level, world
from vela.causal import area_reasons, company_reasons, five_years, headline_archive, influence, market_reasons, news_times, news_verdicts
from vela.data import company_filings, news_files
from vela.web import causality_api
from vela.web.app import create_app

SHOCK = DAYS[1300]


@pytest.fixture(scope="module")
def closes():
    """Yapay ABD borsası; PLD `SHOCK` günü kendi başına %15 düşer."""
    found = world()[2]
    moves = found["PLD"].pct_change().fillna(0) * 100
    moves.loc[SHOCK] -= 15
    return found | {"PLD": level(moves)}


@pytest.fixture(scope="module")
def answer(closes):
    return five_years.answer("PLD", closes)


def test_period_is_about_five_calendar_years():
    assert [five_years.begins(pd.Timestamp(day)) for day in ("2026-12-27", "2027-01-04", "2027-06-30", "2027-07-02")] == [
        "2022-01-01", "2022-01-01", "2022-01-01", "2023-01-01"]


def test_parts_add_up_to_the_whole_move(answer, closes):
    assert sum(part["points"] for part in answer["parts"]) == pytest.approx(answer["move"])
    level_ = closes["PLD"]
    before = level_[level_.index < answer["since"]].iloc[-1]
    assert answer["move"] == pytest.approx((level_.iloc[-1] / before - 1) * 100)
    assert answer["change"][-1] == pytest.approx(answer["move"], abs=0.01) and len(answer["days"]) == len(answer["change"])


def test_yearly_moves_multiply_to_the_whole(answer):
    assert np.prod([1 + year["move"] / 100 for year in answer["years"]]) - 1 == pytest.approx(answer["move"] / 100)


def test_cause_without_a_measured_link_is_added_to_the_others(answer):
    names = [part["name"] for part in answer["parts"]]
    assert "gold" not in names and "other" in names  # altının bu sektörle bağı yok
    assert names[0] == "market" and names[-2:] == ["rest", "own"]


def test_company_shock_is_a_company_block_with_the_moves_of_the_day(answer):
    (block,) = [block for block in answer["blocks"] if block["start"] <= str(SHOCK.date()) <= block["end"]]
    assert block["kind"] == "company" and block["shares"]["own"] < -12
    assert set(block["moves"]) == set(influence.CAUSES) and block["known"]["market"] and not block["known"]["gold"]
    field = block["field"]
    assert field["move"] == pytest.approx(sum(field["shares"].values()))


def test_block_says_if_it_was_measured_against_the_sector(closes, monkeypatch):
    assert all(block["by_sector"] for block in five_years.answer("PLD", closes)["blocks"])
    monkeypatch.setattr(influence, "peers", lambda symbol: None)
    assert not any(block["by_sector"] for block in five_years.answer("PLD", closes)["blocks"])


def test_sector_has_no_company_share(closes):
    found = five_years.answer("PLD", closes, sector=True)
    assert found["sector"]["name"] == influence.peers("PLD").name
    assert "own" not in [part["name"] for part in found["parts"]] and all(block["kind"] == "sector" for block in found["blocks"])
    assert sum(part["points"] for part in found["parts"]) == pytest.approx(found["move"])


def test_short_history_is_refused(closes):
    with pytest.raises(five_years.TooShort):
        five_years.answer("PLD", closes | {"PLD": closes["PLD"].iloc[-150:]})


# --- Sunucu --------------------------------------------------------------------------------------------------------

@pytest.fixture(autouse=True)
def quiet_sources(monkeypatch):
    """Bildirim listesi ve haber arşivi açık, ama boş."""
    company_filings.save(company_filings.default_dir() / company_filings.FILE, [])
    monkeypatch.setattr(causality_api.news_api, "archive_table", lambda folder: pd.DataFrame(columns=[*headline_archive.COLUMNS]))
    monkeypatch.setattr(news_files, "read", lambda name: [])
    monkeypatch.setattr(news_files, "read_moves", lambda: [])
    monkeypatch.setattr(market_reasons, "records", lambda: [])
    monkeypatch.setattr(news_verdicts, "UNTIL", "")


@pytest.fixture(autouse=True)
def unread(monkeypatch):
    """Uydurma fiyatlara gerçek PLD'nin okunmuş sebepleri karışmasın."""
    monkeypatch.setattr(company_reasons, "of", lambda symbol: None)
    monkeypatch.setattr(area_reasons, "records", lambda: [])


def make_client(tmp_path, monkeypatch, closes, *, events=None, broken=()):
    def source(ticker, start, end):
        if ticker in broken or ticker not in closes:
            raise RuntimeError("bağlantı yok")
        close = closes[ticker]
        frame = pd.DataFrame({name: close for name in ("open", "high", "low", "close")}).assign(volume=1.0)
        frame.index.name = "date"
        return frame[(frame.index >= pd.Timestamp(start)) & (frame.index < pd.Timestamp(end))]

    monkeypatch.setattr(causality_api, "_now", lambda: (DAYS[-1] + pd.Timedelta(days=1)).tz_localize("UTC").to_pydatetime())
    app = create_app(source=source, store_root=tmp_path / "depo", results_db=tmp_path / "sonuc.db", events_source=events)
    return TestClient(app)


def earnings(symbol):
    index = pd.DatetimeIndex([pd.Timestamp(SHOCK) - pd.Timedelta(days=1) + pd.Timedelta(hours=16)]).tz_localize("America/New_York")
    return {"history": None, "earnings": pd.DataFrame({"EPS Estimate": [1.0], "Reported EPS": [0.5], "Surprise(%)": [-50.0]}, index)}


def shocked(answer):
    return next(block for block in answer["blocks"] if block["start"] <= str(SHOCK.date()) <= block["end"])


def test_api_attaches_the_sources_to_the_blocks(tmp_path, monkeypatch, closes):
    answer = make_client(tmp_path, monkeypatch, closes, events=earnings).get("/api/causality/PLD").json()
    assert answer["sources_missing"] == [] and answer["prices_missing"] == []
    assert shocked(answer)["sources"][0]["kind"] == "earnings"
    assert answer["name"] and answer["country"] == "us"
    json.dumps(answer, allow_nan=False)


def stormy(closes):
    """`SHOCK` günü borsa %8, sektörün hisseleri %16 düşer: üç katmanın üçü de oynar."""
    def fall(symbol):
        moves = closes[symbol].pct_change().fillna(0) * 100
        moves.loc[SHOCK] -= 8 if symbol == influence.MARKET["us"] else 16
        return level(moves)

    return closes | {symbol: fall(symbol) for symbol in (influence.MARKET["us"], *influence.peers("PLD").members) if symbol in closes}


def told(answer: dict) -> list[dict]:
    """Haberi ya da bildirimi olan olaylar; yapay fiyatların habersiz sert günleri (`kind` "wide") dışarıda."""
    return [event for event in answer["events"] if event.get("kind") != "wide"]


def test_api_measures_the_news_of_market_sector_and_company(tmp_path, monkeypatch, closes):
    row = {"day": str(SHOCK.date()), "time": f"{SHOCK.date()}T14:00", "url": "https://example.com/a", "sites": 9}
    titles = {"alan/gayrimenkul.json.gz": "REIT stocks slide", "alan/us.json.gz": "Borsa", "sembol/PLD.json.gz": "Şirket"}
    monkeypatch.setattr(news_files, "read", lambda name: [row | {"title": titles[name]}])
    answer = make_client(tmp_path, monkeypatch, stormy(closes), events=earnings).get("/api/causality/PLD").json()
    assert [(event["layer"], event.get("kind") or event["title"]) for event in told(answer)] == [
        ("market", "Borsa"), ("sector", "REIT stocks slide"), ("company", "earnings")]
    assert told(answer)[2]["more"] == [{"title": "Şirket", "url": "https://example.com/a"}]  # bilanço günündeki haber aynı olayda (G-2003)
    assert told(answer)[2]["eps_actual"] == 0.5
    assert told(answer)[0]["shares"]["company"] < -11
    sector = make_client(tmp_path / "2", monkeypatch, stormy(closes), events=earnings).get("/api/causality/PLD?sector=true").json()
    assert [event["layer"] for event in told(sector)] == ["market", "sector"] and set(told(sector)[0]["shares"]) == {"sector", "market"}


def test_sector_news_must_name_the_shares_of_the_sector(tmp_path, monkeypatch, closes):
    row = {"day": str(SHOCK.date()), "time": f"{SHOCK.date()}T14:00", "url": "https://example.com/a"}
    news = [row | {"title": title, "sites": sites} for sites, title in ((90, "Property tax explained"), (50, "Real estate firm opens an office"), (9, "Real estate stocks slump"))]
    monkeypatch.setattr(news_files, "read", lambda name: news if name.startswith("alan/gayrimenkul") else [])
    answer = make_client(tmp_path, monkeypatch, stormy(closes), events=earnings).get("/api/causality/PLD").json()
    assert [event["title"] for event in told(answer) if event["layer"] == "sector"] == ["Real estate stocks slump"]


def test_only_the_news_that_was_read_and_explains_the_day_is_kept(tmp_path, monkeypatch, closes):
    row = {"day": str(SHOCK.date()), "time": f"{SHOCK.date()}T14:00", "url": "https://example.com/a", "why": "Press sentence.", "why_url": "https://example.com/b"}
    news = [row | {"title": "Weather", "sites": 90}, row | {"title": "Bank failure", "sites": 9}]
    record = {"area": "US", "day": str(SHOCK.date()), "time": f"{SHOCK.date()}T14:00", "on": str(SHOCK.date()), "title": "Bank failure", "sign": -1,
              "name": {"tr": "Banka battı", "en": "Bank fails", "de": "Bankpleite"}, "why": {"tr": "Yorum.", "en": "Comment.", "de": "Kommentar."}}
    monkeypatch.setattr(news_files, "read", lambda name: news if name.startswith("alan/us") else [])
    monkeypatch.setattr(news_verdicts, "UNTIL", str(SHOCK.date()))
    monkeypatch.setattr(news_verdicts, "records", lambda: [record])
    answer = make_client(tmp_path, monkeypatch, stormy(closes), events=earnings).get("/api/causality/PLD").json()
    [event] = [event for event in told(answer) if event["layer"] == "market"]
    assert (event["title"], event["headline"], event["why"], event["read"], event["why_url"]) == (record["name"], "Bank failure", record["why"], True, None)


def test_company_news_dated_a_day_early_moves_to_the_minute_it_was_seen(tmp_path, monkeypatch, closes):
    row = {"day": str(SHOCK.date()), "time": f"{SHOCK.date() - pd.Timedelta(days=1)}T14:00", "url": "https://example.com/a", "sites": 9, "title": "Şirket"}
    monkeypatch.setattr(news_files, "read", lambda name: [row] if name.startswith("sembol/") else [])

    def times(folder: str) -> list[str]:
        answer = make_client(tmp_path / folder, monkeypatch, stormy(closes), events=lambda symbol: {"history": None, "earnings": None}).get("/api/causality/PLD").json()
        return [event["time"] for event in told(answer) if event.get("title") == "Şirket"]

    assert f"{SHOCK.date()}T14:00" not in times("1")
    monkeypatch.setattr(news_times, "table", lambda: {"PLD": [[row["day"], "Şirket", f"{SHOCK.date()}T14:00"]]})
    assert times("2") == [f"{SHOCK.date()}T14:00"]


def test_closed_news_pack_is_named(tmp_path, monkeypatch, closes):
    def closed(name):
        raise OSError("bağlantı yok")

    monkeypatch.setattr(news_files, "read", closed)
    answer = make_client(tmp_path, monkeypatch, closes, events=earnings).get("/api/causality/PLD").json()
    assert answer["sources_missing"] == ["pack"] and [event["kind"] for event in told(answer)] == ["earnings"] and answer["blocks"]


def test_one_closed_news_file_does_not_hide_the_others(tmp_path, monkeypatch, closes):
    row = {"day": str(SHOCK.date()), "time": f"{SHOCK.date()}T14:00", "title": "Bank failure", "url": "https://example.com/a", "sites": 9}

    def read(name):
        if name.startswith("sembol/"):
            raise OSError("bağlantı yok")
        return [row] if name.startswith("alan/us") else []

    monkeypatch.setattr(news_files, "read", read)
    answer = make_client(tmp_path, monkeypatch, stormy(closes), events=earnings).get("/api/causality/PLD").json()
    assert answer["sources_missing"] == ["pack"] and [event["title"] for event in told(answer) if event["layer"] == "market"] == ["Bank failure"]


def test_written_market_reasons_come_even_when_the_pack_is_closed(tmp_path, monkeypatch, closes):
    def closed(name):
        raise OSError("bağlantı yok")

    record = {"day": str(SHOCK.date()), "title": {"tr": "Olay"}, "why": {"tr": "Sebep."}, "sources": ["https://example.com/k"]}
    monkeypatch.setattr(news_files, "read", closed)
    monkeypatch.setattr(market_reasons, "records", lambda: [record | {"markets": ["US"]}, record | {"markets": ["TR"], "title": {"tr": "Öteki"}}])
    answer = make_client(tmp_path, monkeypatch, closes, events=earnings).get("/api/causality/PLD").json()
    assert [(event["layer"], event["title"]) for event in told(answer) if event["layer"] == "market"] == [("market", {"tr": "Olay"})]
    assert answer["sources_missing"] == ["pack"]


def test_sharp_moves_carry_their_read_reason(tmp_path, monkeypatch, closes):
    """G-2000: okunmuş hissenin her sert hareketi listededir; okunmamış hisseye "sebep bulunamadı" denmez."""
    day = str(SHOCK.date())
    reason = {"first": day, "last": day, "sign": -1, "type": "od", "name": None, "sure": True, "headline": "PLD cuts outlook", "url": "https://example.com/a",
              "time": f"{day}T08:00", "title": {"tr": "Beklenti düştü"}}

    def shock(folder: str, read, source=lambda symbol: {"history": None, "earnings": None}) -> list[tuple]:
        monkeypatch.setattr(company_reasons, "of", lambda symbol: read)
        client = make_client(tmp_path / folder, monkeypatch, closes, events=source)
        return [(event["day"], event.get("kind") or event["title"]) for event in client.get("/api/causality/PLD").json()["events"]
                if event["layer"] == "company" and event["from"] <= day <= event["until"]]

    assert shock("1", [reason]) == [(day, {"tr": "Beklenti düştü"})]
    assert shock("2", []) == [(day, "unknown")]
    assert shock("3", None) == []

    def closed(symbol):
        raise OSError("bağlantı yok")

    assert shock("5", [], closed) == [] and shock("6", [reason], closed) == [(day, {"tr": "Beklenti düştü"})]  # bilanço okunamadı: sebep onda olabilir
    monkeypatch.setattr(company_reasons, "UNTIL", str(DAYS[1290].date()))  # bu günden sonrası okunmadı
    assert shock("4", []) == []


def test_a_sector_move_carries_its_read_reason(tmp_path, monkeypatch, closes):
    """G-2040: haberi olmayan sektör hareketi okunmuş sebebiyle, yoksa "sektör geneli" diye çıkar; sektörün kendi ekranında da."""
    group = influence.peers("PLD")
    date = DAYS[1270]
    moved = {name: close.where(close.index < date, close * 1.2) if name in ("PLD", *group.members, *group.stand_ins) else close for name, close in closes.items()}
    day = str(date.date())
    reason = {"market": "US", "area": "Gayrimenkul", "first": day, "last": day, "sign": 1, "sure": True, "headline": "REITs jump as yields sink",
              "url": "https://example.com/a", "time": f"{day}T08:00", "title": {"tr": "Faiz düştü"}}

    def told(folder: str, rows: list[dict], query: str = "") -> set:
        monkeypatch.setattr(area_reasons, "records", lambda: rows)
        found = make_client(tmp_path / folder, monkeypatch, moved).get(f"/api/causality/PLD{query}").json()["events"]
        return {event.get("kind") or event["title"]["tr"] for event in found if event["layer"] == "sector" and event["from"] <= day <= event["until"]}

    assert told("1", []) == {"wide"} and told("2", [reason]) == {"Faiz düştü"} and told("3", [reason], "?sector=true") == {"Faiz düştü"}
    assert told("4", [reason | {"market": "DE"}, reason | {"area": "Banka"}]) == {"wide"}


def test_institution_news_of_an_unread_day_is_the_event_of_its_layer(tmp_path, monkeypatch, closes):
    """G-2041: başlığı yönü söyleyen kurum haberi, sektör o yönde oynadıysa olaydır; ters yönde ya da başka sektörde değildir."""
    group, date = influence.peers("PLD"), DAYS[1270]
    moved = {name: close.where(close.index < date, close * 1.2) if name in ("PLD", *group.members, *group.stand_ins) else close for name, close in closes.items()}
    row = {"area": "Gayrimenkul", "day": str(date.date()), "time": f"{date.date()}T15:00", "title": "Treasury yields slide after Fed", "url": "https://example.com/a", "sites": 3, "sign": 1}

    def told(folder: str, rows: list[dict]) -> list:
        monkeypatch.setattr(news_files, "read_moves", lambda: rows)
        found = make_client(tmp_path / folder, monkeypatch, moved).get("/api/causality/PLD").json()["events"]
        return [event.get("kind") or event["title"] for event in found if event["layer"] == "sector" and event["day"] == row["day"]]

    assert told("1", [row]) == ["Treasury yields slide after Fed"]
    assert told("2", [row | {"sign": -1}, row | {"area": "Enerji"}]) == ["wide"]

    def closed():
        raise OSError("bağlantı yok")

    monkeypatch.setattr(news_files, "read_moves", closed)
    assert make_client(tmp_path / "3", monkeypatch, moved, events=earnings).get("/api/causality/PLD").json()["sources_missing"] == ["pack"]


def test_blocks_come_when_a_source_is_closed(tmp_path, monkeypatch, closes):
    def closed(symbol):
        raise OSError("bağlantı yok")

    answer = make_client(tmp_path, monkeypatch, closes, events=closed).get("/api/causality/PLD").json()
    assert answer["sources_missing"] == ["earnings"] and shocked(answer)["shares"]["own"] < -12


def test_missing_price_of_a_peer_is_named(tmp_path, monkeypatch, closes):
    peer = next(symbol for symbol in influence.peers("PLD").members if symbol != "PLD")
    client = make_client(tmp_path, monkeypatch, closes, events=earnings, broken=[peer])
    assert client.get("/api/causality/PLD").json()["prices_missing"] == [peer]


def test_missing_price_of_a_cause_is_an_error(tmp_path, monkeypatch, closes):
    client = make_client(tmp_path, monkeypatch, closes, events=earnings, broken=["GC=F"])
    failed = client.get("/api/causality/PLD")
    assert failed.status_code == 502 and "GC=F" in failed.json()["detail"]


def test_unmeasurable_symbol_and_short_history_say_why(tmp_path, monkeypatch, closes):
    client = make_client(tmp_path, monkeypatch, closes | {"PLD": closes["PLD"].iloc[-150:]}, events=earnings)
    assert client.get("/api/causality/BTC-USD").status_code == 404
    short = client.get("/api/causality/PLD")
    assert short.status_code == 422 and "250" in short.json()["detail"]


def test_similar_days_stop_before_the_reserved_period(tmp_path, monkeypatch, closes):
    monkeypatch.setenv("VELA_HOLDOUT_START", str(DAYS[1100].date()))
    client = make_client(tmp_path, monkeypatch, closes, events=earnings)
    peak = shocked(client.get("/api/causality/PLD").json())["peak"]
    for peers in ("false", "true"):
        found = client.get(f"/api/causality/PLD/similar?day={peak}&peers={peers}").json()
        assert all(row["date"] < str(DAYS[1100].date()) for row in found["days"])
    assert client.get("/api/causality/PLD/similar?day=2001-01-01").status_code == 404



def test_similar_days_of_a_shared_basket_need_the_other_country_too(tmp_path, monkeypatch):
    """Almanya ile İngiltere ortak sepette ise benzer şirketin kendi borsası ve kuru da okunur."""
    german = next(symbol for symbol in influence._stocks().query("country == 'de'").index if (found := influence.peers(symbol)) and found.shared
                  and any(influence.country(name) == "uk" for name in found.members))
    g = np.random.default_rng(5)
    field = pd.Series(g.normal(0, 1, len(DAYS)), DAYS)
    needed = {*influence.symbols_needed(german), *influence.MARKET.values(), *influence.CURRENCY.values()}
    prices = {name: level(field + pd.Series(g.normal(0, 1, len(DAYS)), DAYS)) for name in needed}
    client = make_client(tmp_path, monkeypatch, prices)
    day = client.get(f"/api/causality/{german}").json()["blocks"][-1]["peak"]
    assert client.get(f"/api/causality/{german}/similar?day={day}&peers=true").status_code == 200
    without = make_client(tmp_path / "2", monkeypatch, prices, broken=[influence.MARKET["uk"]])
    assert without.get(f"/api/causality/{german}/similar?day={day}&peers=true").status_code == 200


def test_sector_of_a_stock_without_peers_says_why(tmp_path, monkeypatch, closes):
    monkeypatch.setattr(influence, "peers", lambda symbol: None)
    client = make_client(tmp_path, monkeypatch, closes, events=earnings)
    for path in ("?sector=true", "/similar?day=2024-01-02&sector=true"):
        failed = client.get(f"/api/causality/PLD{path}")
        assert failed.status_code == 422 and "Sektörü ölçülemiyor" in failed.json()["detail"]


def test_missing_or_changing_news_archive_is_a_closed_source(tmp_path, monkeypatch, closes):
    refreshed = []
    monkeypatch.setattr(causality_api.news_api, "auto_archive_refresh", refreshed.append)
    monkeypatch.setattr(causality_api.news_api, "archive_table", lambda folder: None)
    client = make_client(tmp_path, monkeypatch, closes, events=earnings)
    assert client.get("/api/causality/PLD").json()["sources_missing"] == ["news"] and len(refreshed) == 1
