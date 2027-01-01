"""G-1830…1832: bankaların kendi faiz kaynakları, 2027 tarihleri, dönem istisnaları ve eksik veri uyarısı.

Sayfalar 27.12.2026'daki hâlleriyle (tests/fixtures/takvim/, kısaltılmış). O gün BIS 503 veriyordu: BIS dosyaları
bu testlerde yalnız "yedek" için kullanılır.
"""

import pytest

from takvim_kaynaklari import FOLDER, fake_fetch, fixture_map
from vela.data import calendar, calendar_dates, calendar_fetch as cf

TODAY = "2026-12-27"
ECB_LINK = "/press/pr/date/2026/html/ecb.mp261217~97b834c192.en.html"
OWN = {
    cf.URLS["fed_faiz"].format(code="DFEDTARU"): "fred_dfedtaru.csv",
    cf.URLS["fed_faiz"].format(code="DFEDTARL"): "fred_dfedtarl.csv",
    cf.URLS["boe_faiz"]: "boe_faiz.csv", cf.URLS["ecb_faiz"]: "ecb_dfr.csv",
    cf.URLS["ecb_karar"].format(path=ECB_LINK): "ecb_karar_2026-12-17.html",
    cf.URLS["tcmb_faiz"]: "tcmb_repo.html", cf.URLS["boj_faiz"]: "boj_ana.html",
}
DECEMBER_LINK = (f'<dt isoDate="2026-12-17"><div class="date">17 December 2026</div></dt><dd><div class="title">'
                 f'<a href="{ECB_LINK}"  >Monetary policy decisions</a></div></dd>')


def page(name):
    return (FOLDER / name).read_text(encoding="utf-8")


def december_fetch(missing=()):
    """27.12.2026: bankaların kendi sayfaları açık, BIS kapalı."""
    old = fake_fetch(frozenset(name for name in fixture_map().values() if name.startswith("bis_")))

    def fetch(url):
        name = OWN.get(url)
        if name in missing:
            raise OSError("503")
        if name:
            return page(name)
        text = old(url)
        return text.replace('<dt isoDate="2026-10-29">', DECEMBER_LINK + '<dt isoDate="2026-10-29">', 1) \
            if url == cf.URLS["ecb_kararlar"].format(year=2026) else text
    return fetch


def collected(fetch, today=TODAY, log=lambda _: None):
    rows, refreshed = cf.collect(fetch, today, log=log)
    assert refreshed == set(calendar.EVENTS)
    return {row["id"]: row for row in rows}


def test_december_decisions_come_from_the_banks_while_bis_is_down():
    rows = collected(december_fetch())
    assert (rows["fed_faiz:2026-12-09"]["actual"], rows["fed_faiz:2026-12-09"]["previous"]) == ("4.125", "3.875")
    assert (rows["tcmb_faiz:2026-12-10"]["actual"], rows["tcmb_faiz:2026-12-10"]["previous"]) == ("36", "36")
    assert (rows["tcmb_faiz:2026-10-22"]["actual"], rows["tcmb_faiz:2026-10-22"]["previous"]) == ("36", "37")
    assert (rows["ecb_faiz:2026-12-17"]["actual"], rows["ecb_faiz:2026-12-17"]["previous"]) == ("2.75", "2.5")
    assert (rows["boe_faiz:2026-12-17"]["actual"], rows["boe_faiz:2026-12-17"]["previous"]) == ("4", "4")
    assert rows["boe_faiz:2026-11-05"]["actual"] == "4" and rows["boe_faiz:2026-11-05"]["previous"] == "3.75"
    assert rows["boj_faiz:2026-12-18"]["actual"] == "1.5"
    assert {rows[key]["previous"] for key in ("fed_faiz:2027-01-27", "ecb_faiz:2027-02-04", "boj_faiz:2027-01-22")} == {
        "4.125", "2.75", "1.5"}


def test_ecb_decision_is_known_the_same_day_from_the_statement():
    """Yürürlük 23.12: seride henüz 2,50 görünürken karar metnindeki 2,75 yazılır."""
    rows = collected(december_fetch(), today="2026-12-18")
    assert rows["ecb_faiz:2026-12-17"]["actual"] == "2.75" and rows["ecb_faiz:2027-02-04"]["previous"] == "2.75"
    logs = []
    late = collected(december_fetch(missing={"ecb_karar_2026-12-17.html"}), today="2026-12-18", log=logs.append)
    assert late["ecb_faiz:2026-12-17"]["actual"] == "2.75"  # seri kaydı 23.12'yi içeriyor: metin olmadan da bulunur
    assert any("karar metni okunamadı" in line for line in logs)


def test_ecb_statement_reads_raise_cut_and_hold():
    text = ("<p>The interest rates on the deposit facility, the main refinancing operations and the marginal lending "
            "facility will {} 2.50%, 2.65% and 2.90% respectively.</p>")
    for phrase in ("be increased to", "be decreased to", "remain unchanged at"):
        assert cf.parse_ecb_statement(text.format(phrase)) == 2.5
    with pytest.raises(ValueError):
        cf.parse_ecb_statement("<p>bakım</p>")


def test_bis_is_the_backup_when_a_bank_page_fails():
    logs = []
    rows, _ = cf.collect(fake_fetch(), "2026-12-07", log=logs.append)  # yalnız BIS kayıtlı
    assert next(r for r in rows if r["id"] == "boj_faiz:2026-09-18")["actual"] == "1.25"
    assert sum("BIS deneniyor" in line for line in logs) == 5


def test_bank_page_parsers_reject_changed_pages():
    for parser in (cf.parse_tcmb_repo, cf.parse_boj_rate, cf.parse_boe_rate, cf.parse_fred_daily):
        with pytest.raises(ValueError):
            parser("<html>bakım</html>")
    # BoJ: iki yer farklı faiz gösteriyorsa (biri henüz güncellenmemiş) yazılmaz
    with pytest.raises(ValueError, match="farklı"):
        cf.parse_boj_rate(page("boj_ana.html").replace("at around 1.5 percent", "at around 1.25 percent"))
    assert cf.parse_boj_rate(page("boj_ana.html")) == ("2026-12-21", 1.5)


def test_hold_is_not_written_before_the_source_can_show_a_change():
    """TCMB ve BoJ sayfası yalnız değişiklikleri yazar: karar gününde "sabit" denmez."""
    assert collected(december_fetch(), today="2026-12-10")["tcmb_faiz:2026-12-10"]["actual"] == ""
    assert collected(december_fetch(), today="2026-12-12")["tcmb_faiz:2026-12-10"]["actual"] == "36"


def test_2027_dates_from_the_tables_until_the_source_publishes_them():
    rows = collected(december_fetch())
    cpi, jobs, turkey = rows["us_tufe:2026-12"], rows["us_istihdam:2026-12"], rows["tr_tufe:2026-12"]
    assert (cpi["date"], cpi["time_utc"]) == ("2027-01-13", "13:30")
    assert rows["us_tufe:2027-06"]["time_utc"] == "12:30"  # yaz saati
    assert (jobs["date"], rows["us_issizlik:2026-12"]["date"]) == ("2027-01-08", "2027-01-08")
    assert (turkey["date"], turkey["time_utc"]) == ("2027-01-04", "07:00")
    # FRED 2027 takvimini yayımlayınca yalnız onun günleri kullanılır.
    published = page("fred_tufe_2026.html").replace("2026", "2027")
    fetch = december_fetch()
    url = cf.URLS["fred_takvim"].format(rid=10, year=2027)
    rows = collected(lambda u: published if u == url else fetch(u))
    assert rows["us_tufe:2027-01"]["date"] == "2027-02-13" and rows["us_istihdam:2026-12"]["date"] == "2027-01-08"


def test_date_tables_are_whole_and_ordered():
    for table in calendar_dates.US_DATES.values():
        days = list(table.values())
        assert len(days) == 12 and days == sorted(days)
        assert all(cf._previous_month(day) == period for period, day in table.items())


def test_uk_dates_beyond_the_next_release():
    rows = collected(december_fetch())
    assert rows["uk_tufe:2026-12"]["date"] == "2027-01-20" and rows["uk_tufe:2027-01"]["date"] == "2027-02-17"
    assert "uk_tufe:2027-02" not in rows  # iptal edilmiş


def test_uk_future_rows_stay_when_the_release_search_fails(tmp_path):
    path = tmp_path / "takvim.csv"
    calendar.save([calendar.make_row("uk_tufe", "2027-02-17", period="2027-01")], path)
    fetch = december_fetch()

    def broken(url):
        if "api.beta.ons" in url:
            raise OSError("503")
        return fetch(url)
    assert cf.update(str(path), fetch=broken, today=TODAY, log=lambda _: None) == 1  # sessiz kalmaz
    assert "uk_tufe:2027-01" in {row["id"] for row in calendar.load(path)}


def test_partly_published_year_keeps_the_other_hand_kept_dates():
    html = ('<tbody><tr><td><span>Wednesday January 13, 2027</span></td></tr><tr><td>7:30 am</td></tr></tbody>')
    fetch, url = december_fetch(), cf.URLS["fred_takvim"].format(rid=10, year=2027)
    rows = collected(lambda u: html if u == url else fetch(u))
    assert rows["us_tufe:2026-12"]["date"] == "2027-01-13" and rows["us_tufe:2027-01"]["date"] == "2027-02-11"


def test_old_ecb_rows_carry_the_deposit_rate():
    """BIS 2024'te ana refinansman faizini veriyordu: 4,5 → yeni seride 4 olunca sabit kararlar indirim görünürdü."""
    old = [calendar.make_row("ecb_faiz", "2024-03-07", actual="4.5", previous="4.5"),
           calendar.make_row("ecb_faiz", "2024-07-18", actual="4.25", previous="4.25"),
           calendar.make_row("ecb_faiz", "2024-10-17", actual="3.25", previous="3.5")]
    series = {"2024-01-01": 4.0, "2024-06-12": 3.75, "2024-09-18": 3.5, "2024-10-23": 3.25, "2024-12-01": 3.25}
    new = cf.meeting_rows("ecb_faiz", ["2024-03-07", "2024-07-18", "2024-10-17"], series, TODAY)
    for fresh in (new, []):  # kaynak okunamasa da eski satır düzelir
        merged = calendar.merge(old, fresh, refreshed=set(), today=TODAY)
        assert [(row["actual"], row["previous"]) for row in merged] == [("4", "4"), ("3.75", "3.75"), ("3.25", "3.5")]


def test_september_2025_jobs_report_has_its_own_month():
    """20.11.2025 raporu Eylül verisiydi (+119 bin, işsizlik %4,4); eski dosyada Ekim yazıyordu."""
    html = page("fred_istihdam_2026.html").replace("Friday January 09, 2026", "Thursday November 20, 2025")
    fetch = december_fetch()
    levels = {"PAYEMS": "observation_date,PAYEMS\n2025-08-01,100\n2025-09-01,176\n",
              "UNRATE": "observation_date,UNRATE\n2025-09-01,4.4\n"}

    def patched(url):
        if url == cf.URLS["fred_takvim"].format(rid=50, year=2025):
            return html
        for code, text in levels.items():
            if url == cf.URLS["fred_seri"].format(code=code):
                return text
        return fetch(url)
    rows = collected(patched)
    assert (rows["us_istihdam:2025-09"]["date"], rows["us_istihdam:2025-09"]["actual"]) == ("2025-11-20", "119")
    assert rows["us_issizlik:2025-09"]["actual"] == "4.4" and "us_istihdam:2025-10" not in rows
    old = [calendar.make_row("us_istihdam", "2025-11-20", period="2025-10", actual="-14")]
    merged = calendar.merge(old, list(rows.values()), refreshed=set(), today=TODAY)
    assert "us_istihdam:2025-10" not in {row["id"] for row in merged}


def test_missing_data_turns_the_job_red():
    full = [calendar.make_row(code, "2027-01-20", period="2026-12") for code in calendar.EVENTS]
    assert cf.problems(full, TODAY) == []
    no_date = [row for row in full if row["event"] != "us_tufe"]
    assert cf.problems(no_date, TODAY) == ["us_tufe: ileri tarih yok"]
    empty = calendar.make_row("boe_faiz", "2026-12-17")
    assert cf.problems([*full, empty], TODAY) == ["boe_faiz: 2026-12-17 açıklamasının değeri hâlâ boş"]
    assert cf.problems([*full, empty], "2026-12-20") == []  # kaynağa birkaç gün tanınır
    unpublished = calendar.make_row("us_tufe", "2026-11-10", period="2026-10")  # BLS yıllık değer vermedi
    assert cf.problems([*full, unpublished], TODAY) == []


def test_update_is_red_when_a_decision_stays_empty(tmp_path):
    path, logs = tmp_path / "takvim.csv", []
    fetch = december_fetch(missing={"boe_faiz.csv"})
    assert cf.update(str(path), fetch=fetch, today=TODAY, log=logs.append) == 1
    assert "eksik boe_faiz: 2026-12-17 açıklamasının değeri hâlâ boş" in logs


def test_unreachable_tuik_site_is_tried_once_not_for_every_year():
    asked, fetch = [], december_fetch()

    def blocked(url):
        if "tuik.gov.tr" in url:
            asked.append(url)
            raise OSError("zaman aşımı")
        return fetch(url)
    _, refreshed = cf.collect(blocked, TODAY, log=lambda _: None)
    assert "tr_tufe" not in refreshed and len(asked) == 1  # eski satırlar kalır, iş kırmızı olur


def test_waiting_decisions_are_filled_after_the_page_moves_to_the_next_year(tmp_path):
    """27.12.2026: TCMB ve BoE takvimi yalnız 2027'yi gösteriyordu; Aralık kararları dosyada boş duruyordu."""
    path, fetch = tmp_path / "takvim.csv", december_fetch()
    calendar.save([calendar.make_row("tcmb_faiz", "2026-12-10", previous="36"),
                   calendar.make_row("boe_faiz", "2026-12-17", previous="4")], path)
    boe = page("boe_mpc.html")
    boe_2027 = boe[boe.index("2027"):]
    next_year = {
        cf.URLS["tcmb"]: '<table id="midTable">' + "".join(
            f"<tr><td>{day} 2027</td></tr>" for day in ("21 Ocak", "18 Mart", "22 Nisan", "10 Haziran")) + "</table>",
        cf.URLS["boe"]: "<h2>" + boe_2027,
    }
    assert cf.parse_boe(next_year[cf.URLS["boe"]])[0].startswith("2027")
    cf.update(str(path), fetch=lambda url: next_year.get(url) or fetch(url), today=TODAY, log=lambda _: None)
    rows = {row["id"]: row for row in calendar.load(path)}
    assert rows["tcmb_faiz:2026-12-10"]["actual"] == "36" and rows["boe_faiz:2026-12-17"]["actual"] == "4"


def test_new_year_has_no_decision_list_until_the_first_decision():
    """G-2232: ECB yılın sayfasını ilk karardan sonra açar; 1.01.2027'de 404 bütün ECB satırlarını durduruyordu."""
    page_of_2027 = cf.URLS["ecb_kararlar"].format(year=2027)

    def refreshed(error, today, old=()):
        def fetch(url):
            if url == page_of_2027:
                raise OSError(error)
            return december_fetch()(url)
        return "ecb_faiz" in cf.collect(fetch, today, log=lambda _: None, old=old)[1]

    last_year = [{"id": "ecb_faiz:2026-12-17", "event": "ecb_faiz", "date": "2026-12-17", "actual": "2.75"}]
    decided = last_year + [{"id": "ecb_faiz:2027-02-04", "event": "ecb_faiz", "date": "2027-02-04", "actual": "2.75"}]
    assert refreshed("HTTP Error 404: Not Found", "2027-01-01", decided)
    assert not refreshed("HTTP Error 503", "2027-01-01", decided)
    assert not refreshed("HTTP Error 404: Not Found", "2027-02-10")  # eski dosya yoksa ilk karar geçti mi bilinmez
    assert not refreshed("HTTP Error 404: Not Found", "2027-02-10", decided)
