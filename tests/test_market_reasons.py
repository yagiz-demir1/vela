"""G-1943: borsayı sarsan günlerin elle yazılan sebepleri (`static/piyasa-sebepleri.json`): biçimi, kaynağı ve ekrana gidişi."""

import re
from datetime import date

import pandas as pd
import pytest

from vela.causal import market_reasons, news_effects
from vela.data.market_names import MARKETS

LANGUAGES = {"tr", "en", "de"}
CLAIMS = re.compile(r"neden oldu|yüzünden düş|caused|verursacht", re.I)


def test_her_gun_borsasi_uc_dili_ve_kaynagiyla_yazilir():
    records = market_reasons.records()
    assert len(records) >= 60
    for record in records:
        assert set(record) == {"day", "markets", "title", "why", "sources"}, record["day"]
        assert date.fromisoformat(record["day"]).weekday() < 5, record["day"]
        assert record["markets"] and set(record["markets"]) <= set(MARKETS), record["day"]
        assert set(record["title"]) == set(record["why"]) == LANGUAGES, record["day"]
        assert record["sources"] and all(re.fullmatch(r"https://[^\s]+", url) for url in record["sources"]), record["day"]


def test_metin_kisadir_ve_neden_oldu_demez():
    for record in market_reasons.records():
        assert all(len(title) <= 60 for title in record["title"].values()), record["day"]
        assert all(len(why) <= 200 for why in record["why"].values()), record["day"]
        assert not any(CLAIMS.search(text) for text in (*record["title"].values(), *record["why"].values())), record["day"]


def test_bir_borsanin_bir_gunu_bir_kez_yazilir_ve_liste_yeniden_eskiyedir():
    records = market_reasons.records()
    days = [(record["day"], market) for record in records for market in record["markets"]]
    assert len(days) == len(set(days))
    assert [record["day"] for record in records] == sorted((record["day"] for record in records), reverse=True)


def test_onun_ornekleri_listededir():
    assert market_reasons.of("TR")["2025-03-19"]["title"]["tr"] == "Ekrem İmamoğlu gözaltına alındı"
    assert "belirsizliği kalktı" in market_reasons.of("US")["2026-11-04"]["why"]["tr"]
    assert "2025-03-19" not in market_reasons.of("US") and market_reasons.of(None) == {}


DAYS = pd.bdate_range("2024-01-01", periods=300)


def measured() -> pd.DataFrame:
    columns = ("rate", "oil", "gold", "currency", "rest")
    table = pd.DataFrame({"move": -0.3, "market": -0.2, "own": -0.1, "by_sector": False} | dict.fromkeys(columns, 0.0), index=DAYS)
    table.loc[DAYS[290], ["move", "market", "own"]] = [-3.0, -2.0, -1.0]  # payı oynamayan günün basın haberi listede olmaz (G-1947)
    return table


def press(title: str) -> dict:
    return {"time": f"{DAYS[290].date()}T08:00", "title": title, "url": "https://example.com/a", "sites": 90, "why": "Basının cümlesi."}


REASON = {"title": {"tr": "Olay"}, "why": {"tr": "Sebep."}, "sources": ["https://example.com/k", "https://example.com/l"]}


def test_yazilan_sebep_o_gunun_borsa_haberinin_yerine_gecer():
    layers = {"market": [press("Basının başlığı")], "company": [press("Şirketin haberi")]}
    found = news_effects.events(DAYS, "AAPL", measured(), layers, reasons={str(DAYS[290].date()): REASON})
    assert [(event["layer"], event["title"]) for event in found] == [("market", {"tr": "Olay"}), ("company", "Şirketin haberi")]
    assert found[0]["why"] == {"tr": "Sebep."} and (found[0]["url"], found[0]["why_url"]) == ("https://example.com/k", "https://example.com/l")
    assert found[0]["move"] == -3.0 and found[0]["shares"] == pytest.approx({"company": -1.0, "market": -2.0})
    assert "sites" not in found[0]


def test_haber_paketi_yokken_de_yazilan_sebep_gorunur_olculmeyen_gun_atlanir():
    reasons = {str(DAYS[290].date()): REASON, "2030-01-07": REASON}
    assert [event["day"] for event in news_effects.events(DAYS, "AAPL", measured(), {}, reasons=reasons)] == [str(DAYS[290].date())]
