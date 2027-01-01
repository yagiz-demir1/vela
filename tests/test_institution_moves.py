"""G-2041: kurum, emtia arzı ve savaş haberlerinden borsayı ya da sektörü oynattığını kendisi söyleyenler."""

import pytest

from vela.causal import institution_moves, institution_news


@pytest.mark.parametrize(("area", "key", "title", "sign"), [
    ("Enerji", "opec", "Oil jumps more than 3% as OPEC+ mulls cuts of up to 1 million bpd", 1),
    ("Enerji", "opec", "Oil prices slide 3% on prospect of more OPEC+ oil", -1),
    ("Enerji", "savas", "Oil prices fall on reports Israel will not strike Iran supply facilities", -1),
    ("Gayrimenkul", "fed", "Treasury Yields Slide as Soft CPI Boosts View Fed Is Done Hiking Rates", 1),  # faiz düşünce gayrimenkul yükselir
    ("Elektrik hizmetleri", "fed", "U.S. Treasury yields jump after hawkish Fed", -1),
    ("Madencilik", "fed", "Gold drops over 2% as dollar strengthens; investors await Fed policy cues", -1),
    ("Banka", "boj", "Japan yields scale 15-year peaks, bank shares surge as BOJ hikes rates", 1),
    ("US", "fed", "U.S. stocks in sharp retreat after Fed raises rates 75 basis points", -1),
    ("US", "fed", "Stocks soar on hopes that Fed will slow rate hikes", 1),
    ("US", "fed", "Asian stocks fall, US stocks rise after Fed", 1),  # yön, o borsanın adından sonraki sözdür
    ("JP", "fed", "Asian markets fall sharply on likely US Fed action to rein inflation", -1),
    ("DE", "fed", "Dax fällt nach Fed-Entscheidung nur leicht", -1),
    ("UK", "gumruk", "FTSE 100 surges and global markets rise after Trump's tech tariff reprieve", 1),
    ("TR", "tcmb", "Merkez Bankası kararı sonrası borsa sert düştü", -1),
    ("JP", "abd_verileri", "Tokyo stocks end higher as cooling U.S. CPI eases rate hike concerns", 1),
    ("Gayrimenkul", "fed", "Bond yields hold near highs; 10-year yield falls after Fed", 1),  # ikinci söz kendi adından sonra
    ("Enerji", "savas", "Oil edges up on Hormuz attacks as US emergency crude falls to lowest on record", 1),  # G-2151: düşen, depodaki miktar
    ("Enerji", "savas", "Oil jumps as US emergency crude oil falls", 1),
    ("Madencilik", "abd_verileri", "Gold ticks down as traders weigh U.S. jobs report", -1),
    ("Gayrimenkul", "boj", "JGB yields inch down as investors await further BOJ policy clues", 1),
])
def test_the_headline_itself_tells_the_move(area, key, title, sign):
    assert institution_moves.sign(area, key, title) == sign


@pytest.mark.parametrize(("area", "key", "title"), [
    ("Enerji", "opec", "Nigeria's crude oil production rose in January - OPEC"),  # üretim, fiyat değil
    ("Enerji", "eia", "U.S. crude stocks fell last week, gasoline and distillate inventories rose: EIA"),
    ("Enerji", "emtia_arzi", "Oil spill in Kerch Strait after two Russian oil tankers seriously damaged in storm"),
    ("US", "fed", "Investing legend says the S&P 500 could plunge 44% despite Fed"),  # olasılık, olmuş değil
    ("US", "fed", "Why the Fed's Interest Rate Hike Probably Won't Stop Stocks From Rising"),
    ("US", "imf", "Stocks gain 259 points on IMF deal progress"),  # ülkesini yazmayan başlık: Pakistan
    ("US", "savas", "Asian shares advance and oil slips back despite a barrage of attacks by Iran"),
    ("TR", "abd_verileri", "ABD'de enflasyon verileri sonrası New York borsası yükselişle açıldı"),
    ("Banka", "kredi_notu", "Yes Bank soars after Moody's revises outlook to positive"),  # tek şirket
    ("Banka", "fed", "First Republic Bank shares climb ahead of Fed decision"),
    ("UK", "ecb", "European shares recover after rout; focus on ECB policy meeting"),  # iki yön
    ("Enerji", "eia", "Crude Oil Prices Erase Early Gains on a Bearish EIA Inventory Report"),  # yönü tersine çeviren söz
    ("US", "savas", "Wall Street halts a global sell-off after oil prices drop"),
    ("Enerji", "opec", "Oil rally fades as OPEC+ weighs output"),
    ("Enerji", "savas", "Trump says Iran war will end soon, oil prices will drop fast"),  # olmuş değil
    ("UK", "fed", "FTSE 100 seen higher ahead of Fed"),
    ("Madencilik", "fed", "Gold steady as dollar gains ahead of Fed"),  # yön başka bir adın
    ("Gayrimenkul", "fed", "Treasury yields steady, gold rises after Fed"),
    ("Enerji", "savas", "Oil tops $100, stocks fall on Iran war"),
    ("US", "abd_verileri", "Stocks rally chokes more than key jobs report"),  # G-2151: yükseliş boğuldu
    ("Madencilik", "opec", "Oil loses OPEC+ gains, gold rally falters"),
    ("Enerji", "savas", "Oil ticks up after selloff as talks to end US-Iran war remain uncertain"),  # iki yön
    ("Otomotiv", "gumruk", "Trump tariffs hit carmakers"),  # kuralı olmayan sektör
])
def test_other_headlines_tell_nothing(area, key, title):
    assert institution_moves.sign(area, key, title) == 0


def archive(folder):
    def day(name, **institutions):
        rows = {key: {"titles": len(lines), "rows": [{"time": f"{name}T{hour}", "title": title, "url": "https://a.test", "language": "en", "sites": sites}
                                                    for hour, title, sites in lines]} for key, lines in institutions.items()}
        return {"day": name, "institutions": rows}

    institution_news.write(folder, [
        day("2026-12-26", opec=[("10:00", "Oil jumps as OPEC+ cuts output", 9)]),
        day("2026-12-28", opec=[("10:00", "Oil jumps as OPEC+ cuts output again", 4), ("11:00", "OPEC meets", 90)],
            emtia_arzi=[("09:00", "Oil jumps as OPEC+ cuts output again", 4)], fed=[("20:00", "Stocks soar on hopes that Fed will slow rate hikes", 3)])])


def test_the_file_holds_only_unread_days_once_per_headline(tmp_path):
    archive(tmp_path)
    institution_moves.write(tmp_path)
    rows = institution_moves.read(tmp_path)
    assert [(row["area"], row["day"], row["title"], row["sign"], row["sites"]) for row in rows] == [
        ("Enerji", "2026-12-28", "Oil jumps as OPEC+ cuts output again", 1, 4), ("US", "2026-12-28", "Stocks soar on hopes that Fed will slow rate hikes", 1, 3)]
    assert institution_moves.kept("US", rows) == [{name: rows[1][name] for name in ("day", "time", "title", "url", "sites", "sign")}]
    assert institution_moves.kept(None, rows) == []


def test_a_republished_headline_belongs_to_its_first_day(tmp_path):
    """G-2151: aynı eski haber (digbycourier.ca) üç ayrı güne yazılmıştı."""
    def day(name, *lines):
        rows = [{"time": f"{name}T10:00", "title": title, "url": f"https://a.test/{place}", "language": "en", "sites": 1} for place, title in enumerate(lines)]
        return {"day": name, "institutions": {"opec": {"titles": len(rows), "rows": rows}}}

    sites = [f"{subject} meets - {site}" for site in ("Economic Times", "Gulf Daily") for subject in ("IMF", "ECB", "BoE", "BoJ", "OPEC")]
    institution_news.write(tmp_path, [day("2025-01-02", *sites, *(f"{subject} meets | Peak Oil News" for subject in ("IMF", "ECB", "BoE", "BoJ")))])
    old, syndicated, fresh = "Asian markets mostly rose as inflation data came in softer", "Oil edges up as attacks stoke concern", "Oil slips on talks"
    institution_news.write(tmp_path, [day("2025-03-01", old), day("2026-12-28", old, f"{syndicated} - Economic Times"),
                                      day("2026-12-30", old, f"{syndicated} - Gulf Daily", f"{syndicated} | Peak Oil News", fresh), day("2026-12-31", old.upper(), fresh, f"{syndicated} - ECONOMIC TIMES")])
    institution_moves.write(tmp_path)
    assert [(row["day"], row["title"]) for row in institution_moves.read(tmp_path)] == [
        ("2026-12-28", f"{syndicated} - Economic Times"), ("2026-12-30", fresh)]


def test_a_common_headline_about_a_new_event_is_kept(tmp_path):
    def day(name, url, title):
        row = {"time": f"{name}T10:00", "title": title, "url": url, "language": "en", "sites": 1}
        return {"day": name, "institutions": {"opec": {"titles": 1, "rows": [row]}}}

    common = "Oil prices climb on supply concerns"
    institution_news.write(tmp_path, [
        day("2025-09-02", "https://a.test/1", common), day("2026-12-28", "https://b.test/2", common),  # yıllar sonra, başka adres
        day("2026-12-29", "https://b.test/3", "OPEC keeps cuts - oil falls"), day("2026-12-30", "https://b.test/4", "OPEC keeps cuts - oil rises"),
        day("2026-12-31", "https://b.test/6", "Oil slips - OPEC cuts output"), day("2027-01-02", "https://b.test/7", "Oil slips - OPEC raises output"),
        day("2027-01-05", "https://c.test/5", common), day("2027-02-01", "https://b.test/2", common)])  # 8 gün sonra; eski adres
    institution_moves.write(tmp_path)
    assert [(row["day"], row["sign"]) for row in institution_moves.read(tmp_path)] == [
        ("2026-12-28", 1), ("2026-12-29", -1), ("2026-12-30", 1), ("2026-12-31", -1), ("2027-01-02", -1)]


def test_the_daily_job_renews_the_file(tmp_path, monkeypatch):
    archive(tmp_path)
    monkeypatch.setattr(institution_news, "build", lambda days: [])
    institution_news.main(["guncelle", str(tmp_path)])
    assert len(institution_moves.read(tmp_path)) == 2
