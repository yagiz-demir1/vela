"""G-1949: okunmuş borsa ve sektör haberleri (`static/haber-yorumlari.json`): biçimi, elemesi ve ekrana gidişi."""

import re
from datetime import date, datetime

import pandas as pd
import pytest

from vela.causal import news_effects, news_verdicts
from vela.data import market_names

CLAIMS = re.compile(r"neden oldu|yüzünden düş|caused|verursacht", re.I)
AREAS = {*market_names.MARKETS, *market_names.SECTORS, *(f"TR/{name}" for name in market_names.SECTORS)}
SAMPLE = {"area": "US", "day": "2024-08-02", "time": "2024-08-02T12:46", "on": "2024-08-02", "title": "Jobs report", "sign": -1, "name": {"tr": "Zayıf istihdam", "en": "Weak jobs", "de": "Schwache Jobs"}, "why": {"tr": "Yorum.", "en": "Comment.", "de": "Kommentar."}}


def row(title: str, day: str = "2024-08-02") -> dict:
    return {"day": day, "time": f"{day}T01:00", "title": title, "url": "https://example.com/a", "sites": 90, "why": "Basının cümlesi.", "why_url": "https://example.com/b"}


@pytest.fixture
def sample(monkeypatch):
    monkeypatch.setattr(news_verdicts, "records", lambda: [SAMPLE, SAMPLE | {"area": "Banka", "title": "Bank rules"}])


def test_her_yorum_kisa_ve_uc_dildedir():
    records = news_verdicts.records()
    assert len(records) >= 200
    for record in records:
        assert set(record) == {"area", "day", "time", "on", "title", "sign", "name", "why"} and record["area"] in AREAS and record["sign"] in (1, -1), record
        assert (record["on"] is None) == (record["area"] not in market_names.MARKETS)
        assert record["on"] is None or 0 <= (date.fromisoformat(record["on"]) - date.fromisoformat(record["day"])).days <= 5, record
        assert (date.fromisoformat(record["day"]) - datetime.fromisoformat(record["time"]).date()).days in (0, 1), record  # önceki gün de yazılmış olabilir
        assert date.fromisoformat(record["day"]) <= date.fromisoformat(news_verdicts.UNTIL)
        assert set(record["why"]) == set(record["name"]) == {"tr", "en", "de"}
        assert all(0 < len(text) <= 60 and not CLAIMS.search(text) for text in record["name"].values()), record["title"]
        assert all(0 < len(text) <= 200 and not CLAIMS.search(text) for text in record["why"].values()), record["title"]
    assert [record["day"] for record in records] == sorted((record["day"] for record in records), reverse=True)


def test_okunmus_donemde_yalniz_aciklayan_haber_kalir(sample):
    """Başlık uygulamanın dilinde (G-2002); basının kendi başlığı `headline`da kalır."""
    [kept] = news_verdicts.kept("US", [row("Jobs report"), row("Thanksgiving weather"), row("Jobs report", "2024-09-06")])
    assert (kept["day"], kept["time"], kept["why"], kept["read"], kept["sign"]) == ("2024-08-02", "2024-08-02T12:46", SAMPLE["why"], True, -1)
    assert (kept["title"], kept["headline"]) == (SAMPLE["name"], "Jobs report")
    assert [found["headline"] for found in news_verdicts.kept("Banka", [row("Bank rules"), row("Bank stocks fall")])] == ["Bank rules"]


def test_okunmamis_gunun_haberi_kod_elemesiyle_gecer(sample):
    later = "2027-01-04"
    assert news_verdicts.kept("US", [row("Any headline", later)]) == [row("Any headline", later)]
    assert [found["title"] for found in news_verdicts.kept("Banka", [row("Bank stocks fall", later), row("Bank opens office", later)])] == ["Bank stocks fall"]


@pytest.mark.parametrize("sign, count", [(-1, 1), (1, 0)])
def test_haber_ters_yone_giden_payda_gosterilmez(sign, count):
    days = pd.bdate_range("2024-01-01", periods=300)
    columns = ("rate", "oil", "gold", "currency", "rest")
    table = pd.DataFrame({"move": -0.3, "market": -0.2, "own": -0.1, "by_sector": False} | dict.fromkeys(columns, 0.0), index=days)
    table.loc[days[290], ["move", "market"]] = [-3.0, -2.9]
    news = {**row("Jobs report", str(days[290].date())), "why": SAMPLE["why"], "read": True, "sign": sign}
    found = news_effects.events(days, "AAPL", table, {"market": [news]})
    assert len(found) == count and all(event["read"] and "sign" not in event for event in found)


def test_borsaya_ters_giden_hissede_yon_borsanindir():
    """Altın madencisi borsa düşerken artı pay alabilir: düşüşü açıklayan haber yine o günün haberidir."""
    days = pd.bdate_range("2024-01-01", periods=300)
    table = pd.DataFrame({"move": 0.3, "market": 0.2, "own": 0.1, "by_sector": False} | dict.fromkeys(("rate", "oil", "gold", "currency", "rest"), 0.0), index=days)
    table.loc[days[290], ["move", "market"]] = [1.0, 0.9]
    news = {**row("Jobs report", str(days[290].date())), "why": SAMPLE["why"], "read": True, "sign": -1}
    fell = pd.Series(-3.0, index=days)
    assert len(news_effects.events(days, "NEM", table, {"market": [news]}, market=fell)) == 1
    assert news_effects.events(days, "NEM", table, {"market": [news]}, market=-fell) == []


def test_kapanistan_sonra_yazilan_haber_acikladigi_gunde_kalir():
    """"Bugün düştü" haberi kapanıştan sonra yazılır; saati ertesi günü gösterir ama hareket o günündür."""
    days = pd.bdate_range("2024-01-01", periods=300)
    table = pd.DataFrame({"move": -0.3, "market": -0.2, "own": -0.1, "by_sector": False} | dict.fromkeys(("rate", "oil", "gold", "currency", "rest"), 0.0), index=days)
    table.loc[days[290:292], "market"] = [-2.9, -2.5]
    news = {**row("Stocks fell today", str(days[290].date())), "time": f"{days[290].date()}T22:00", "on": str(days[290].date())}
    assert [event["day"] for event in news_effects.events(days, "AAPL", table, {"market": [news]})] == [news["on"]]
    assert [event["day"] for event in news_effects.events(days, "AAPL", table, {"market": [news | {"on": None}]})] == [str(days[291].date())]
