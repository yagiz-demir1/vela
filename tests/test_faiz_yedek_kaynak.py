"""G-1875, G-1876: BIS API'si kapalıyken toplu dosya; TRY, GBP ve JPY kararları bankanın kendi kaynağından."""

import io
import zipfile
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from vela.data import calendar_fetch, download, rates_fetch

TODAY = date(2026, 12, 27)
BULK = ("STRUCTURE,FREQ:Frequency,REF_AREA:Reference area,UNIT_MEASURE:Unit,TIME_PERIOD:Time period or range,OBS_VALUE:Observation Value\n"
        + "".join(f'dataflow,{freq},{area},"368: Per cent, per year",{day},{value}\n' for freq, area, day, value in [
            ("D: Daily", "CH: Switzerland", "1998-12-31", "9"), ("D: Daily", "CH: Switzerland", "1999-01-04", "1.0"),
            ("D: Daily", "CH: Switzerland", "2026-12-15", "0.25"), ("D: Daily", "CH: Switzerland", "2026-12-16", "NaN"),
            ("M: Monthly", "CH: Switzerland", "2026-11", "7"), ("D: Daily", "JP: Japan", "2026-09-24", "1.25"),
            ("D: Daily", "JP: Japan", "2026-12-22", "1.25"), ("D: Daily", "GB: United Kingdom", "2026-11-05", "4"),
            ("D: Daily", "GB: United Kingdom", "2026-12-15", "4"), ("D: Daily", "TR: Türkiye", "2026-12-15", "36")]))
BOJ = ("<p>Guideline: encourage the uncollateralized overnight call rate to remain at around 1.5 percent.</p>"
       "<p>Complementary Deposit Facility 1.5 % since December 21, 2026</p>")
BOE = "DATE,IUDBEDR\n05 Nov 2026,4\n16 Dec 2026,4\n17 Dec 2026,4.25\n24 Dec 2026,4.25\n"
TCMB = ("<tr><td>23.10.2026</td><td>-</td><td>36.00</td></tr><tr><td>11.12.2026</td><td>-</td><td>35,00</td></tr>"
        "<tr><td>28.12.2026</td><td>-</td><td>34,00</td></tr>")
PAGES = {"boj_faiz": BOJ, "boe_faiz": BOE, "tcmb_faiz": TCMB}


def source(seen=None, bulk=BULK, pages=PAGES):
    own = {calendar_fetch.URLS[event]: text for event, text in pages.items()}

    def fetch(url):
        if seen is not None:
            seen.append(url)
        if url == rates_fetch.BULK_URL and bulk is not None:
            return bulk
        if url in own:
            return own[url]
        raise OSError(f"503: {url}")
    return fetch


def bulk_row(area, day, value):
    return f'dataflow,D: Daily,{area},"368: Per cent, per year",{day},{value}\n'


@pytest.fixture
def folder(tmp_path):
    for currency, row in {"JPY": "2026-09-24,1.25", "GBP": "2026-11-05,4.00", "TRY": "2026-10-23,36.00"}.items():
        (tmp_path / f"{currency}.csv").write_text(f"date,annual_pct\n{row}\n", encoding="utf-8")
    return tmp_path


def run(folder, fetch):
    return {entry["currency"]: entry for entry in rates_fetch.update_rates(fetch, folder, today=TODAY)}


def test_a_missing_file_is_built_from_the_bulk_file_when_the_api_is_down(folder):
    seen = []
    by = run(folder, source(seen))
    assert by["CHF"]["status"] == "guncellendi"
    assert (folder / "CHF.csv").read_text(encoding="utf-8") == "date,annual_pct\n1999-01-04,1.00\n2026-12-15,0.25\n"
    assert sum("stats.bis.org" in url for url in seen) == 2 and seen.count(rates_fetch.BULK_URL) == 1
    assert by["NOK"]["status"] == "hata" and "boş" in by["NOK"]["message"]  # dosyada olmayan ülke yazılmaz


def test_new_decisions_come_from_the_banks_own_pages(folder):
    """BIS 22 Aralık'ta hâlâ 1,25 dese de BoJ'un 21 Aralık'ta yürürlüğe giren 1,50'si yazılır, geri dönüş yazılmaz."""
    by = run(folder, source())
    assert (folder / "JPY.csv").read_text(encoding="utf-8").endswith("2026-09-24,1.25\n2026-12-21,1.50\n")
    assert (folder / "GBP.csv").read_text(encoding="utf-8").endswith("2026-11-05,4.00\n2026-12-17,4.25\n")
    assert (folder / "TRY.csv").read_text(encoding="utf-8").endswith("2026-12-11,35.00\n")  # 28.12 henüz yürürlükte değil
    assert [by[c]["notes"] for c in ("JPY", "GBP", "TRY")] == [[], [], []]


def test_either_source_is_enough_and_both_missing_is_an_error(folder):
    by = run(folder, source(bulk=None))  # BIS bütünüyle kapalı
    assert by["JPY"]["status"] == "guncellendi" and "BIS okunamadı" in by["JPY"]["notes"][0]
    by = run(folder, source(pages={"boe_faiz": BOE, "tcmb_faiz": TCMB}))
    assert by["JPY"]["status"] == "ayni" and "kendi kaynağı okunamadı" in by["JPY"]["notes"][-1]
    by = run(folder, source(bulk=None, pages={}))
    assert by["JPY"]["status"] == "hata" and "toplu dosya" in by["JPY"]["message"]


def test_dead_servers_are_not_asked_for_every_currency(folder):
    seen = []
    run(folder, source(seen, bulk=None))
    assert sum("stats.bis.org" in url for url in seen) == 2 and seen.count(rates_fetch.BULK_URL) == 1


def test_one_failed_area_does_not_turn_the_api_off(folder):
    def fetch(url):
        if url.startswith(rates_fetch.BIS_PREFIX) and "D.TR" not in url:
            return "TIME_PERIOD,OBS_VALUE\n2026-12-15,2\n"
        return source(bulk=None, pages={})(url)

    by = run(folder, fetch)
    assert by["TRY"]["status"] == "hata" and by["CHF"]["status"] == by["NZD"]["status"] == "guncellendi"


def test_a_decision_only_bis_knows_is_not_lost(folder):
    """TCMB sayfası eski kalmışsa BIS'teki yeni karar yazılır."""
    late = BULK + bulk_row("TR: Türkiye", "2026-12-16", 36) + bulk_row("TR: Türkiye", "2026-12-17", 34.5)
    page = "<tr><td>23.10.2026</td><td>-</td><td>36.00</td></tr>"
    by = run(folder, source(bulk=late, pages=PAGES | {"tcmb_faiz": page}))
    assert (folder / "TRY.csv").read_text(encoding="utf-8").endswith("2026-10-23,36.00\n2026-12-17,34.50\n")
    assert "geride" in by["TRY"]["notes"][0]


def test_a_missing_file_is_never_started_from_the_banks_short_history(tmp_path):
    by = run(tmp_path, source(bulk=None))
    assert by["JPY"]["status"] == "hata" and not (tmp_path / "JPY.csv").exists()


def test_india_may_lag_but_only_so_far(folder):
    """BIS Hindistan'ı aylar geriden yayımlar: dosya yine kurulur, elle girilen yeni karar korunur; öteki paralar 45 gün."""
    late = BULK + bulk_row("IN: India", "2026-10-07", 5.5) + bulk_row("SE: Sweden", "2026-10-07", 1.75)
    by = run(folder, source(bulk=late))
    assert by["INR"]["status"] == "guncellendi" and by["SEK"]["status"] == "hata"
    with (folder / "INR.csv").open("a", encoding="utf-8") as file:
        file.write("2026-12-04,6.00\n")
    again = run(folder, source(bulk=late))["INR"]
    assert again["status"] == "ayni" and again["notes"] == []
    old = BULK + bulk_row("IN: India", "2026-08-07", 5.25)
    assert "güncel değil" in run(folder, source(bulk=old))["INR"]["message"]


def test_the_api_is_preferred_while_it_works(folder):
    seen = []

    def fetch(url):
        if url.startswith(rates_fetch.BIS_PREFIX):
            return "TIME_PERIOD,OBS_VALUE\n2026-12-15,2\n"
        return source(seen)(url)

    assert run(folder, fetch)["CHF"]["status"] == "guncellendi" and rates_fetch.BULK_URL not in seen


def test_the_repository_files_hold_the_known_december_2026_rates():
    folder = Path(__file__).parents[1] / "veri" / "faiz"
    known = {"JPY": ("2026-12-21", 1.5), "INR": ("2026-12-04", 6.0), "CAD": ("2026-12-10", 2.75), "AUD": ("2026-11-04", 4.85),
             "NZD": ("2026-12-10", 3.0), "CHF": ("2025-06-20", 0.0), "NOK": ("2026-09-25", 4.5), "SEK": ("2026-11-11", 2.0)}
    for currency, (day, rate) in known.items():
        table = pd.read_csv(folder / f"{currency}.csv", dtype={"date": str}).set_index("date")["annual_pct"]
        assert table[day] == rate, currency
    for currency in rates_fetch.SOURCES:
        table = pd.read_csv(folder / f"{currency}.csv", dtype={"date": str})
        assert table["date"].is_monotonic_increasing and table["date"].is_unique, currency


def test_zip_content_is_unpacked_and_a_changed_layout_is_refused(monkeypatch):
    packed = io.BytesIO()
    with zipfile.ZipFile(packed, "w") as archive:
        archive.writestr("WS_CBPOL_csv_flat.csv", BULK)
    monkeypatch.setattr(download, "fetch_bytes", lambda url, headers: packed.getvalue())
    rows = rates_fetch.parse_bulk(rates_fetch.fetch_text(rates_fetch.BULK_URL))
    assert set(rows["area"]) == {"CH", "JP", "GB", "TR"} and len(rows) == 9
    with pytest.raises(ValueError, match="OBS_VALUE"):
        rates_fetch.parse_bulk("FREQ,REF_AREA,TIME_PERIOD\nD,CH,2026-12-01\n")
    assert isinstance(rows, pd.DataFrame)
