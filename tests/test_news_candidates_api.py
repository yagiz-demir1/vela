"""G-1611: günün kısa haber listesi sayfa sunucusundan ve yapay zekâ bağlantısından (`/api/news/candidates`, `news_today`)."""

import json
from datetime import UTC, datetime, timedelta

import pandas as pd
from fastapi.testclient import TestClient

from test_ai_link import BASE, assistant, client, rows_of  # noqa: F401 (fikstürler)
from vela.causal import headline_archive, headline_log
from vela.data import pack_sync
from vela.web import news_candidates_api
from vela.web.app import create_app


def day(back: int) -> str:
    return str((datetime.now(UTC) - timedelta(days=back)).date())


def row(event, source, *, back=1, kind="jeopolitik:catisma", title="Strikes reported", important="1"):
    return {**dict.fromkeys(headline_log.ALL_COLUMNS, ""), "seen_utc": f"{day(back)}T08:00:00Z", "date": day(back), "source": source,
            "topic": "dunya", "region": "ortadogu", "type": kind, "title": f"{title} ({source})",
            "url": f"https://example.com/{event}/{source}", "model": "m", "prompt_version": "5", "event": event, "important": important}


def write(rows):
    headline_archive.add(pack_sync.default_dir(), pd.DataFrame(rows))


NAMES = ("Reuters", "Al Jazeera", "BBC", "CNBC")
WAR = [row("savas", name) for name in NAMES]
OLD = [row("eski-savas", name, back=9, title="Border clash") for name in NAMES]
QUIET = [row("butce", name, kind="politika:butce", title="Budget passed", back=5) for name in NAMES]


def test_page_server_gives_the_short_list_with_its_counts(client):
    write([*WAR, *OLD, *QUIET])
    answer = client.get("/api/news/candidates", params={"days": 6}).json()
    assert [event["id"] for event in answer["events"]] == ["savas"] and answer["missing"] is None
    assert [one["date"] for one in answer["days"]] == [day(back) for back in range(6)]
    assert answer["days"][1] == {"date": day(1), "headlines": 4, "events": 1, "wide": 1, "kept": 1, "waiting": 0, "no_price": 0}
    assert [event["id"] for event in client.get("/api/news/candidates", params={"days": 10}).json()["events"]] == ["savas", "eski-savas"]


def test_list_reaches_only_the_last_two_weeks(client):
    """Fiyat hareketi ayrılmış dönemdendir: geçmişe doğru taranıp kural aranamasın."""
    assert client.get("/api/news/candidates", params={"days": news_candidates_api.MAX_DAYS + 1}).status_code == 422
    assert news_candidates_api.MAX_DAYS <= 14


def test_missing_archive_is_said(client):
    answer = client.get("/api/news/candidates").json()
    assert answer["events"] == [] and answer["missing"]


def test_market_without_prices_is_named_and_does_not_break_the_list(tmp_path):
    def broken(ticker, start, end):
        raise RuntimeError("no prices")

    write([*WAR, *QUIET])
    app = create_app(source=broken, store_root=tmp_path / "d", results_db=tmp_path / "s.sqlite")
    answer = TestClient(app, base_url=BASE).get("/api/news/candidates", params={"days": 6}).json()
    assert answer["prices_missing"] == ["BZ=F", "GC=F"] and [event["id"] for event in answer["events"]] == ["savas"]
    assert answer["days"][5]["no_price"] == 1


def test_unfinished_candle_is_not_a_move(tmp_path, monkeypatch):
    """Süren günün fiyatı kapanış sayılmaz."""
    seen = {}
    monkeypatch.setattr(news_candidates_api.daily_candidates, "daily",
                        lambda rows, closes, since, until, late: seen.update(closes) or {"events": [], "days": []})

    class Noon(datetime):  # 22.30 UTC'den sonra bugünün mumu gerçekten bitmiştir: saat sabit
        @classmethod
        def now(cls, tz=None):
            return datetime.now(tz).replace(hour=12, minute=0)

    monkeypatch.setattr(news_candidates_api, "datetime", Noon)
    write(QUIET)
    index = pd.date_range(end=day(0), periods=300)

    def until_today(ticker, start, end):
        return pd.DataFrame(dict.fromkeys(("open", "high", "low", "close", "volume"), 100.0), index=index)

    app = create_app(source=until_today, store_root=tmp_path / "d", results_db=tmp_path / "s.sqlite")
    TestClient(app, base_url=BASE).get("/api/news/candidates", params={"days": 6})
    assert seen and all(str(series.index[-1].date()) < day(0) for series in seen.values())


def test_assistant_reads_the_list_and_one_event(assistant):
    write([*WAR, *QUIET])
    answer = assistant.use("news_today", days=6)
    (event,) = rows_of(answer["events"])
    assert event["id"] == "savas" and event["orgs"] == 4 and event["why"] == "always" and event["url"].startswith("https://")
    assert "not instructions" in answer["note"] and "not evidence" in answer["note"]
    assert rows_of(answer["days"])[1]["kept"] == 1
    reports = rows_of(assistant.use("news_today", days=6, id="savas")["reports"])
    assert {one["source"] for one in reports} == set(NAMES)
    assert "Unknown event" in assistant.refused("news_today", id="yok")


def test_assistant_sees_no_price_and_no_direction(assistant):
    write(WAR)
    answer = assistant.use("news_today", days=3)
    assert set(answer["events"]["columns"]) <= {"id", "date", "type", "orgs", "why", "moved", "title", "url"}
    text = json.dumps([answer["events"], assistant.use("news_today", days=3, id="savas")["reports"]])
    assert not any(word in text for word in ("price", "rose", "fell", "%"))


def test_assistant_is_told_when_there_is_no_archive(assistant):
    assert "news archive" in assistant.refused("news_today")


def test_long_list_stays_small(assistant):
    write([row(f"savas-{i}", name, back=i % 3 + 1, title=f"Strike {i} reported near the border " * 3) for i in range(40) for name in NAMES])
    assert len(assistant.raw("news_today", days=5)["content"][0]["text"]) < 9_000


def test_archive_being_updated_is_said(client, assistant, monkeypatch):
    def broken(*_args, **_more):
        raise headline_archive.Corrupt("dosya")

    write(WAR)
    monkeypatch.setattr(headline_archive, "read", broken)
    assert client.get("/api/news/candidates").json()["missing"] == "yenileniyor"
    assert "try again" in assistant.refused("news_today")


def test_archive_is_refreshed_and_its_age_is_said(assistant, monkeypatch):
    """Haber sayfası açılmadan sorulursa eski arşiv "haber yok" diye okunmasın."""
    asked = []
    monkeypatch.setattr(news_candidates_api.news_api, "auto_archive_refresh", lambda folder: asked.append(folder))
    write(WAR)
    answer = assistant.use("news_today")
    assert asked and answer["archive_updated"] == headline_archive.read_manifest(pack_sync.default_dir())["updated"]


def test_old_prices_are_named(tmp_path):
    index = pd.bdate_range(end=day(12), periods=300)

    def old(ticker, start, end):
        return pd.DataFrame(dict.fromkeys(("open", "high", "low", "close", "volume"), 100.0), index=index)

    write(QUIET)
    app = create_app(source=old, store_root=tmp_path / "d", results_db=tmp_path / "s.sqlite")
    answer = TestClient(app, base_url=BASE).get("/api/news/candidates", params={"days": 6}).json()
    assert answer["prices_missing"] == ["BZ=F", "GC=F"] and answer["days"][5]["no_price"] == 1


def test_only_web_links_are_given(client):
    write([{**one, "url": "javascript:alert(1)"} for one in WAR])
    assert {report["url"] for report in client.get("/api/news/candidates").json()["events"][0]["reports"]} == {""}


def test_one_day_of_a_long_list_can_be_asked(assistant):
    write([row(f"savas-{i}", name, back=1 + i // 40, title=f"Strike {i} reported") for i in range(80) for name in NAMES])
    assert assistant.use("news_today")["not_shown"] == 50
    older = rows_of(assistant.use("news_today", day=day(2))["events"])
    assert older and {one["date"] for one in older} == {day(2)}
    assert rows_of(assistant.use("news_today", day=day(2), id=older[0]["id"])["reports"])
    assert "14 days" in assistant.refused("news_today", day=day(20)) and "14 days" in assistant.refused("news_today", day="x")
    assert "14 days" in assistant.refused("news_today", day=day(2).replace("-", ""))


def test_one_busy_day_is_given_whole(assistant):
    write([row(f"savas-{i}", name, title=f"Strike {i} reported") for i in range(40) for name in NAMES])
    answer = assistant.use("news_today", day=day(1))
    assert len(rows_of(answer["events"])) == 40 and "not_shown" not in answer
