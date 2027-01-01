"""G-1614: blokların kaynakları (`vela.causal.block_sources`, `vela.data.company_filings`)."""

from pathlib import Path

import pandas as pd
import pytest

from vela.causal import block_sources
from vela.data import calendar, company_filings, rates

REPO = Path(__file__).resolve().parents[1]
DAYS = pd.bdate_range("2023-01-02", "2026-12-24")


def block(start, end=None):
    return {"start": start, "end": end or start}


def attached(rows, start, end=None):
    return block_sources.attach(DAYS, [block(start, end)], rows)[0]


# --- Haberin düştüğü işlem günü ------------------------------------------------------------------------------------

@pytest.mark.parametrize(("symbol", "at", "day"), [
    ("TSLA", "2024-10-23T20:05:00Z", "2024-10-24"),  # New York 16.05: kapanıştan sonra
    ("TSLA", "2024-10-23T12:00:00Z", "2024-10-23"),
    ("GARAN.IS", "2024-10-25T15:30:00Z", "2024-10-28"),  # cuma 18.30: pazartesi
    ("7203.T", "2024-05-08T06:00:00Z", "2024-05-09"),  # Tokyo 2024 kasımına kadar 15.00'te kapanırdı
    ("7203.T", "2025-05-08T06:00:00Z", "2025-05-08"),  # artık 15.30'da
    ("SAP.DE", "2024-10-21T20:05:00Z", "2024-10-22"),
])
def test_news_after_the_close_belongs_to_the_next_session(symbol, at, day):
    assert block_sources.session(DAYS, symbol, at) == pd.Timestamp(day)


def test_news_after_the_last_price_has_no_session():
    assert block_sources.session(DAYS, "TSLA", "2026-12-24T22:00:00Z") is None


def test_news_before_the_first_price_has_no_session():
    assert block_sources.session(DAYS, "TSLA", "2022-11-01T14:00:00Z") is None
    assert block_sources.rate_decisions(DAYS, "us", [], rate_file(("2022-11-03", 3.875), ("2022-12-15", 4.375))) == []


# --- Bilanço -------------------------------------------------------------------------------------------------------

ACTIONS = [{"date": "2024-10-23", "at": "2024-10-23T20:00:00Z", "type": "bilanco", "eps_estimate": 0.58, "eps_actual": 0.72, "surprise_pct": 23.8},
           {"date": "2024-08-01", "type": "temettu", "amount": 1.0}]


@pytest.mark.parametrize("symbol", ["TSLA", "GARAN.IS", "SAP.DE", "AZN.L", "7203.T"])
def test_earnings_day_is_a_source_in_every_country(symbol):
    rows = block_sources.earnings(DAYS, symbol, ACTIONS)
    assert len(rows) == 1
    (source,) = attached(rows, str(rows[0]["session"].date()))
    assert source["kind"] == "earnings" and source["surprise_pct"] == 23.8 and source["date"] == "2024-10-23"


def test_earnings_without_an_hour_may_move_the_next_day():
    rows = block_sources.earnings(DAYS, "GARAN.IS", [{"date": "2024-10-23", "type": "bilanco"}])
    assert attached(rows, "2024-10-23") and attached(rows, "2024-10-24") and not attached(rows, "2024-10-25")


def test_earnings_before_a_holiday_may_move_the_first_day_after_it():
    open_days = DAYS.drop(pd.date_range("2024-04-09", "2024-04-12"))  # bayram: 8 Nisan pazartesiden sonra 15 Nisan pazartesi
    rows = block_sources.earnings(open_days, "GARAN.IS", [{"date": "2024-04-08", "type": "bilanco"}])
    assert block_sources.attach(open_days, [block("2024-04-15"), block("2024-04-16")], rows)[0]
    assert not block_sources.attach(open_days, [block("2024-04-16")], rows)[0]


# --- Bildirimler ---------------------------------------------------------------------------------------------------

FILED = [{"at": "2024-10-23T20:05:00Z", "codes": ["2.02", "9.01"], "title": "", "url": "https://www.sec.gov/a"},
         {"at": "2024-11-04T13:00:00Z", "codes": ["5.02"], "title": "", "url": "https://www.sec.gov/b"},
         {"at": "2024-11-05T13:00:00Z", "codes": ["9.01"], "title": "", "url": "https://www.sec.gov/c"}]


def test_manager_change_is_a_source_and_attachments_alone_are_not():
    rows = block_sources.filings(DAYS, "TSLA", FILED)
    assert [(source["kind"], source["code"]) for source in attached(rows, "2024-11-04", "2024-11-05")] == [("filing", "5.02")]


def test_company_filing_the_same_item_almost_daily_is_routine():
    """News Corp yılda ~240 kez 8.01 verir (pay geri alımı)."""
    daily = [{"at": f"{day.date()}T13:00:00Z", "codes": ["8.01", "9.01"], "title": "", "url": ""} for day in DAYS[:60]]
    manager = {"at": f"{DAYS[59].date()}T14:00:00Z", "codes": ["5.02", "8.01"], "title": "", "url": ""}
    found = [row["code"] for row in block_sources.filings(DAYS, "NWSA", [*daily, manager])]
    assert found.count("5.02") == 1 and found.count("8.01") <= block_sources.ROUTINE_A_YEAR
    monthly = [{"at": f"2024-{month:02d}-15T13:00:00Z", "codes": ["8.01"], "title": "", "url": ""} for month in range(1, 13)]
    assert len(block_sources.filings(DAYS, "TSLA", monthly)) == 12


def test_earnings_and_its_filing_are_one_source_with_the_link():
    rows = block_sources.earnings(DAYS, "TSLA", ACTIONS) + block_sources.filings(DAYS, "TSLA", FILED)
    (source,) = attached(rows, "2024-10-24")
    assert source["kind"] == "earnings" and source["url"] == "https://www.sec.gov/a"


def test_stored_filings_continue_with_the_news_archive(tmp_path):
    company_filings.save(tmp_path / company_filings.FILE, [("TSLA", 1318605, "2024-10-23T20:05", "2.02,9.01", "0001628280-24-043432")])
    archive = [{"source": "sec_edgar", "title": "TSLA 8-K: Yönetici değişikliği (5.02)", "url": "https://www.sec.gov/x", "published_utc": "2026-12-01T21:30:00Z"},
               {"source": "sec_edgar", "title": "TSLA 8-K: Faaliyet sonuçları (2.02)", "published_utc": "2024-10-23T20:05:11Z",
                "url": "https://www.sec.gov/Archives/edgar/data/1318605/000162828024043432/tsla.htm"},  # dosyada da var
               {"source": "sec_edgar", "title": "TSLA 10-Q: Çeyrek raporu", "url": "https://www.sec.gov/q", "published_utc": "2026-12-01T21:30:00Z"},
               {"source": "sec_edgar", "title": "TSL 8-K: Diğer önemli olay (8.01)", "url": "https://www.sec.gov/y", "published_utc": "2026-12-01T21:30:00Z"}]
    found = company_filings.read("TSLA", archive, folder=tmp_path)
    assert [(row["at"][:10], row["codes"]) for row in found] == [("2024-10-23", ["2.02", "9.01"]), ("2026-12-01", ["5.02"])]
    assert found[0]["url"] == "https://www.sec.gov/Archives/edgar/data/1318605/000162828024043432/0001628280-24-043432-index.htm"


def test_turkish_and_british_announcements_come_from_the_archive_without_routine_ones(tmp_path):
    archive = [{"source": "kap", "title": "THYAO Özel Durum Açıklaması (Genel): Uçak siparişi", "url": "https://www.kap.org.tr/tr/Bildirim/1", "published_utc": "2026-12-15T07:00:00Z"},
               {"source": "kap", "title": "THYAO Payların Geri Alınmasına İlişkin Bildirim: Günlük Pay Geri Alım İşlemleri", "url": "https://www.kap.org.tr/tr/Bildirim/2", "published_utc": "2026-12-15T07:00:00Z"},
               {"source": "nsm", "title": "SHEL.L Transaction in Own Shares", "url": "https://data.fca.org.uk/", "published_utc": "2026-12-15T07:00:00Z"},
               {"source": "nsm", "title": "SHEL.L Trading Statement", "url": "https://data.fca.org.uk/", "published_utc": "2026-12-15T07:00:00Z"}]
    assert [row["title"] for row in company_filings.read("THYAO.IS", archive, folder=tmp_path)] == ["Özel Durum Açıklaması (Genel): Uçak siparişi"]
    rows = company_filings.read("SHEL.L", archive, folder=tmp_path)
    assert [row["title"] for row in rows] == ["Trading Statement"]
    (source,) = attached(block_sources.filings(DAYS, "SHEL.L", rows), "2026-12-15")
    assert source["kind"] == "filing" and source["title"] == "Trading Statement" and source["code"] is None and "codes" not in source


def test_missing_list_of_us_filings_is_an_error_not_silence(tmp_path):
    with pytest.raises(OSError):
        company_filings.read("TSLA", [], folder=tmp_path)
    assert company_filings.read("THYAO.IS", [], folder=tmp_path) == []


def test_repository_list_covers_five_years_of_us_companies():
    found = company_filings.read("TSLA", [], folder=REPO / "veri" / "bildirimler")
    assert found[0]["at"] < "2021-12-01" and found[-1]["at"] > "2026-10-01"
    assert any("2.02" in row["codes"] for row in found)


# --- Faiz kararı ---------------------------------------------------------------------------------------------------

def rate_file(*rows):
    return pd.Series([value for _, value in rows], pd.to_datetime([day for day, _ in rows]))


def test_rate_change_is_dated_to_the_decision_not_to_its_effect():
    """Dosya yürürlük gününü tutar: ECB'nin kararı 6 gün, Fed ve TCMB'ninki 1 iş günü önce açıklanır."""
    one = block_sources.rate_decisions(DAYS, "de", [], rate_file(("2023-02-08", 2.5), ("2023-03-22", 3.0)))
    assert [(str(row["session"].date()), row["points"], row["level"]) for row in one] == [("2023-03-16", 50, 3.0)]
    assert [str(row["session"].date()) for row in block_sources.rate_decisions(DAYS, "us", [], rate_file(("2023-02-02", 4.625), ("2023-03-23", 4.875)))] == ["2023-03-22"]
    assert [str(row["session"].date()) for row in block_sources.rate_decisions(DAYS, "tr", [], rate_file(("2023-05-01", 8.5), ("2023-06-23", 15)))] == ["2023-06-22"]


def test_calendar_dates_replace_the_file_where_they_begin():
    held = calendar.make_row("fed_faiz", "2024-07-31", time_utc="18:00", actual="5.375", previous="5.375")
    cut = calendar.make_row("fed_faiz", "2024-09-18", time_utc="18:00", actual="4.875", previous="5.375")
    coming = calendar.make_row("fed_faiz", "2027-01-27", time_utc="19:00", previous="4.125")
    other = calendar.make_row("ecb_faiz", "2024-09-12", time_utc="12:15", actual="3.5", previous="4.25")
    rows = block_sources.rate_decisions(DAYS, "us", [held, cut, coming, other], rate_file(("2023-07-27", 5.375), ("2024-09-19", 4.875)))
    assert [(row["date"], row["points"]) for row in rows] == [("2024-09-18", -50)]
    (source,) = attached(rows, "2024-09-18")
    assert source["kind"] == "rate" and source["bank"] == "fed_faiz"


def test_repository_rates_agree_with_known_decisions():
    rows = block_sources.rate_decisions(DAYS, "tr", [], rates.load_history("TRY", REPO / "veri" / "faiz"))
    assert {"2023-06-22", "2023-08-24", "2024-03-21"} <= {row["date"] for row in rows}


# --- Dünya olayları ------------------------------------------------------------------------------------------------

WORLD = [{"id": "us-2024", "kind": "election", "country": "US", "date": "2024-11-05", "known": "2024-11-06T05:00Z"},
         {"id": "france-2024", "kind": "election", "country": "FR", "date": "2024-11-06"},
         {"id": "attack", "kind": "event", "date": "2024-11-02"}]


def test_weekend_event_is_a_source_of_monday_and_tuesday():
    rows = block_sources.world(DAYS, "GARAN.IS", "tr", WORLD[2:])
    assert [bool(attached(rows, day)) for day in ("2024-11-01", "2024-11-04", "2024-11-05", "2024-11-06")] == [False, True, True, False]


def test_own_and_us_elections_come_before_other_world_events():
    rows = block_sources.world(DAYS, "GARAN.IS", "tr", WORLD)
    assert [source["id"] for source in attached(rows, "2024-11-04", "2024-11-08")] == ["us-2024", "attack", "france-2024"]


# --- Haber arşivi --------------------------------------------------------------------------------------------------

def headline(title, when="2026-12-16T09:00:00Z", source="A", event="20261216-x", orgs="1"):
    return {"published_utc": when, "seen_utc": when, "date": when[:10], "title": title, "url": f"https://{source}.com/1", "source": source, "event": event, "orgs": orgs}


def test_archive_headline_naming_the_company_is_a_source():
    table = pd.DataFrame([headline("Tesla recalls cars", orgs="2"), headline("Tesla geri çağırıyor", source="B", orgs="2"),
                          headline("Tesla opens a store", source="C", event="", orgs="1"), headline("Nissan recalls cars", source="D")])
    rows = block_sources.headlines(DAYS, "TSLA", table, [block("2026-12-16")])
    found = attached(rows, "2026-12-16")
    assert [(source["kind"], source["title"], source["orgs"]) for source in found] == [("news", "Tesla recalls cars", 2), ("news", "Tesla opens a store", 1)]
    assert not attached(rows, "2026-12-18")


def test_followed_event_is_a_source_of_the_day_it_broke_and_of_a_later_block():
    newest_first = pd.DataFrame([headline("Tesla recall grows", when="2026-12-17T09:00:00Z"), headline("Tesla recalls cars", when="2026-12-15T09:00:00Z")])
    rows = block_sources.headlines(DAYS, "TSLA", newest_first, [block("2026-12-15"), block("2026-12-17")])
    assert [source["title"] for day in ("2026-12-15", "2026-12-17") for source in attached(rows, day)] == ["Tesla recalls cars", "Tesla recall grows"]
    assert [source["title"] for source in attached(rows, "2026-12-15", "2026-12-17")] == ["Tesla recalls cars"]


def test_late_headline_belongs_to_the_next_session():
    table = pd.DataFrame([headline("Tesla recalls cars", when="2026-12-18T22:00:00Z")])  # cuma akşamı
    rows = block_sources.headlines(DAYS, "TSLA", table, [block("2026-12-18"), block("2026-12-21")])
    assert [bool(sources) for sources in block_sources.attach(DAYS, [block("2026-12-18"), block("2026-12-21")], rows)] == [False, True]


def test_unsafe_link_is_dropped():
    table = pd.DataFrame([headline("Tesla recalls cars") | {"url": "javascript:alert(1)"}])
    (source,) = attached(block_sources.headlines(DAYS, "TSLA", table, [block("2026-12-16")]), "2026-12-16")
    assert source["url"] == ""


# --- Hepsi birlikte ------------------------------------------------------------------------------------------------

def test_company_news_comes_first_and_the_list_is_short():
    rows = [*block_sources.world(DAYS, "TSLA", "us", WORLD), *block_sources.filings(DAYS, "TSLA", FILED),
            *(row | {"code": "8.01"} for row in block_sources.filings(DAYS, "TSLA", FILED[1:2]) * 6)]
    found = attached(rows, "2024-11-04", "2024-11-08")
    assert found[0]["kind"] == "filing" and found[0]["code"] == "5.02" and len(found) == block_sources.MOST


def test_closed_source_is_named_and_the_others_still_come():
    def closed():
        raise OSError("bağlantı yok")

    rows, missing = block_sources.gather({"earnings": closed, "world": lambda: block_sources.world(DAYS, "TSLA", "us", WORLD)})
    assert missing == ["earnings"] and len(rows) == 3


def test_block_without_a_source_has_an_empty_list():
    assert attached([], "2024-11-04") == []
