"""G-1934: başlıkta borsa ve sektör adı (`vela.data.market_names`); olay adı yoktur."""

import csv
from pathlib import Path

import pytest

from vela.data import market_names


@pytest.mark.parametrize(("language", "title", "areas"), [
    ("tr", "Mutlak butlan kararı çıktı: Borsa İstanbul devre kesti", ["TR"]),
    ("tr", "BIST 100 günü düşüşle kapattı", ["TR"]),
    ("tr", "Asya borsaları karışık seyirde", []),
    ("tr", "ABD borsaları günü ekside tamamladı", []),
    ("en", "Wall Street rises ahead of Fed announcement", ["US"]),
    ("en", "Stocks tumble as tariffs hit", ["US"]),
    ("en", "Farm stocks grain for winter", []),
    ("de", "Dax fällt nach Zinsentscheid", ["DE"]),
    ("de", "Wall Street schließt fester", []),  # her borsa kendi basınından okunur
    ("en", "Japan's Nikkei plunges on yen", ["JP"]),
    ("en", "FTSE 100 slips as gilt yields jump", ["UK"]),
    ("en", "Airline stocks drop after airspace closure", ["Havayolu"]),
    ("en", "Chipmakers slide on export curbs", ["Yarı iletken"]),
    ("tr", "Bankacılık endeksinde büyük kayıp", ["TR/Banka"]),
    ("tr", "Yağmur yarın geliyor", []),
])
def test_areas_named_in_the_headline(language, title, areas):
    assert market_names.find(language, title) == areas


def test_every_stock_has_a_market_and_known_sector_areas():
    with (Path("veri") / "semboller.csv").open(encoding="utf-8", newline="") as file:
        stocks = [row for row in csv.DictReader(file) if row["asset_class"] == "hisse"]
    sectors = {row["sector"] for row in stocks}
    assert set(market_names.SECTOR_OF) <= sectors  # listede olmayan sektör adı yazılmasın
    assert set(market_names.SECTOR_OF.values()) <= set(market_names.SECTORS)
    assert set(market_names.SYMBOLS) <= {row["symbol"] for row in stocks}
    assert set(market_names.SYMBOLS.values()) <= set(market_names.SECTORS)
    assert {market_names.market(row["exchange"]) for row in stocks} == {"TR", "US", "DE", "UK", "JP"}


def test_sector_of_a_turkish_stock_is_read_from_the_turkish_press():
    assert market_names.sector("AKBNK.IS", "BIST", "Banka") == "TR/Banka"
    assert market_names.sector("THYAO.IS", "BIST", "Ulaştırma") == "TR/Havayolu"
    assert market_names.sector("KLAC", "NASDAQ", "Yarı iletken ekipmanı") == "Yarı iletken"
    assert market_names.sector("9020.T", "TSE", "Ulaştırma") is None


def test_turkish_capital_i_is_read():
    assert market_names.find("tr", "BİST 100 güne yükselişle başladı") == ["TR"]
    assert market_names.find("tr", "BANKA HİSSELERİ yükseldi") == ["TR/Banka"]


@pytest.mark.parametrize("area, title, named", [
    ("Yarı iletken", "Chip stocks slide on export curbs", True),
    ("Yarı iletken", "Chipmakers tumble on new export curbs", True),
    ("Banka", "Banking sector sinks after SVB collapse", True),
    ("Havayolu", "Airlines slump as fuel costs soar", True),
    ("Yarı iletken", "Micron fuels chip stock rally", True),
    ("Perakende", "Dyson offered at a lower price than most retailers", False),
    ("İlaç", "Healthcare industry: surgeons and tankers on new routes", False),
    ("TR/Banka", "Bankacılık sektörü sert düştü", True),
    ("TR/Enerji", "Enerji hisseleri değer kazandı", True),
    ("TR/Gayrimenkul", "GYO'lar günü yükselişle kapattı", True),
    ("Yarı iletken", "Chipmaker opens a new office", False),
    ("Yarı iletken", "Chipmaker shares roadmap for new plant", False),
    ("Perakende", "Retailers share holiday hours", False),
    ("Yarı iletken", "Airline stocks drop after airspace closure", False),
])
def test_sector_headline_must_tell_how_the_sector_moved(area, title, named):
    assert market_names.tells_move(area, title) is named
