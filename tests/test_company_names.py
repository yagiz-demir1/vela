"""G-1611: haber başlığında adı geçen şirketler (`vela.data.company_names`)."""

import pytest

from vela.data import company_names


@pytest.mark.parametrize(("title", "symbols"), [
    ("Ford Otosan da listede", ["FROTO.IS"]),
    ("THY yeni uçak siparişini duyurdu", ["THYAO.IS"]),
    ("Tüpraş, Aselsan ve SASA... En çok hisse alınan devler", ["TUPRS.IS", "ASELS.IS", "SASA.IS"]),
    ("Meta'dan ilk açıklama geldi", ["META"]),
    ("Broadcom’s stock is this analyst’s top chip pick", ["AVGO"]),
    ("Imperial Brands receives fourth takeover offer", ["IMB.L"]),
    ("BMW ve Mercedes-Benz araçları geri çağırıyor", ["BMW.DE", "MBG.DE"]),
    ("General Motors to idle plant", ["GM"]),
    ("Johnson & Johnson recalls product", ["JNJ"]),
    ("The Goodyear Tire & Rubber Comp cuts jobs", ["GT"]),
    ("McDonald’s shares slump after outbreak", ["MCD"]),
    ("McDonald's shares slump after outbreak", ["MCD"]),
    ("Visa Inc shares plunge after antitrust suit", ["V"]),
    ("Next plc raises outlook", ["NXT.L"]),
    ("SoftBank to sell stake", ["9984.T"]),
    ("Bank of America raises guidance", ["BAC"]),
    ("United Airlines cuts flights", ["UAL"]),
    ("American Airlines halts flights", ["AAL"]),
    ("Boeing-Airbus tariff truce ends", ["BA", "AIR.DE"]),
    ("Microsoft-backed startup files for IPO", ["MSFT"]),
    ("Mercedes-Benz recalls cars", ["MBG.DE"]),
    ("Girişim Elektrik ihaleyi kazandı", ["GESAN.IS"]),
    ("Apple cuts iPhone price", ["AAPL"]),
    ("RTX wins Patriot missile contract", ["RTX"]),
    ("MSCI shares fall", ["MSCI"]),
])
def test_company_in_the_headline_is_found(title, symbols):
    assert company_names.find(title) == symbols


@pytest.mark.parametrize("title", [
    "Japan Sets Big Uplift in Defense Spending", "RSF Drones Target Sudan City", "Kyiv Car Bomb Kills General",
    "The Iran war is costing American families", "BAE Devlet Başkanı ile görüştü", "Mescid-i Aksa'ya baskın",
    "BM Genel Kurulu'nda ana gündem", "Eisenkot hints at next steps, new block on aid", "Fenerbahçe derbiyi kazandı",
    "S&P 500 rekor kırdı", "US halts Visa interviews", "Eaton Fire victims sue", "CMS finalizes Medicare rule", "AR-GE merkezi sayısı arttı", "Next step for Target group", "Serena Williams'a köpek saldırısı davası", "meta analiz sonuçları açıklandı", "RE-PIE PORTFÖY YÖNETİMİ A.Ş. GİRİŞİM SERMAYESİ YATIRIM FONU",
    "Apple Butter festival returns", "Apple Bowl final on Saturday",
    "Schwarzwaldmilch: Über 230 Millionen Euro Umsatz", "Doug Ford could benefit from merger", "Pat Cummins wants to play on", "Abbott Elementary wins award",
    "GeForce RTX 5080 review", "Laptop with RTX 4090", "MSCI Turkey ETF", "'Deva' trailer drops", "Amundi MSCI World ETF", ""])
def test_common_word_is_not_a_company(title):
    assert company_names.find(title) == []


def test_left_listing_is_skipped():
    assert "MEMSA.IS" not in company_names.find("Mensa Sınai Yatırımlar iflas etti")


def test_shortened_name_of_two_companies_belongs_to_neither():
    """Siemens haberi Siemens Energy hissesiyle ölçülmesin."""
    assert company_names.find("Siemens wins rail contract") == ["SIE.DE"]
    assert company_names.find("Siemens Energy raises outlook") == ["ENR.DE"]
    assert company_names.find("Mitsubishi wins contract") == []
    assert company_names.find("Mitsubishi Motors cuts jobs") == ["7211.T"]
    assert company_names.find("Alphabet beats estimates") == ["GOOGL", "GOOG"]  # aynı şirketin iki payı


@pytest.mark.parametrize(("name", "symbol"), [
    ("AMD", "AMD"), ("Disney", "DIS"), ("Exxon", "XOM"), ("Goldman", "GS"), ("Lockheed", "LMT"), ("Lilly", "LLY"), ("UPS", "UPS"),
    ("Citi", "C"), ("BofA", "BAC"), ("P&G", "PG"), ("J&J", "JNJ"), ("VW", "VOW3.DE"), ("Mercedes", "MBG.DE"), ("Berkshire", "BRK-B"),
    ("Lloyds", "LLOY.L"), ("Munich Re", "MUV2.DE"), ("GE", "GE"), ("Raytheon", "RTX"), ("Northrop", "NOC"), ("T-Mobile", "TMUS"),
    ("CVS", "CVS"), ("Super Micro", "SMCI"), ("Robinhood", "HOOD"), ("Erdemir", "EREGL.IS"), ("BİM", "BIMAS.IS"), ("THY", "THYAO.IS")])
def test_name_used_by_the_press_is_found(name, symbol):
    assert company_names.find(f"{name} shares plunge after outlook") == [symbol]
