"""G-1938: haber olayının o günkü hareketi ve payları (borsa, sektör, şirket)."""

import numpy as np
import pandas as pd
import pytest

from vela.causal import news_effects

DAYS = pd.bdate_range("2024-01-01", periods=300)
SYMBOL = "THYAO.IS"


def measured() -> pd.DataFrame:
    move = np.where(np.arange(300) % 2, 1.0, -1.0)
    table = pd.DataFrame({"move": move, "market": 0.5 * move, "rate": 0.0, "oil": 0.1 * move, "gold": 0.0, "currency": 0.0,
                          "rest": 0.1 * move, "own": 0.3 * move, "by_sector": True}, index=DAYS)
    table.iloc[290, :8] = [-6.0, -4.0, 0.0, -1.0, 0.0, 0.0, -0.5, -0.5]
    return table


def row(day: pd.Timestamp, title: str, sites: int, hour: str = "08:00") -> dict:
    return {"day": str(day.date()), "time": f"{day.date()}T{hour}", "title": title, "url": "https://example.com/a", "sites": sites}


def test_olay_gununun_hareketi_uc_paya_ayrilir():
    [event] = news_effects.events(DAYS, SYMBOL, measured(), {"market": [row(DAYS[290], "Büyük olay", 90)]})
    assert (event["layer"], event["day"], event["title"]) == ("market", str(DAYS[290].date()), "Büyük olay")
    assert event["move"] == -6.0
    assert event["shares"] == pytest.approx({"company": -0.5, "sector": -1.5, "market": -4.0})
    assert event["usual"] == pytest.approx([-1.0, 1.0])
    assert event["beyond"] is True


def test_kapanistan_sonraki_haber_ertesi_islem_gunune_yazilir():
    [event] = news_effects.events(DAYS, SYMBOL, measured(), {"company": [row(DAYS[289], "Akşam haberi", 9, "20:00")]})
    assert event["day"] == str(DAYS[290].date())


def test_tepkisiz_haber_de_listededir():
    [event] = news_effects.events(DAYS, SYMBOL, measured(), {"sector": [row(DAYS[200], "Sektör haberi", 30)]})
    assert event["beyond"] is False


def test_ayni_gun_katman_basina_en_cok_yazilan_iki_olay_kalir():
    rows = [row(DAYS[290], f"Olay {sites}", sites) for sites in (5, 50, 20)]
    found = news_effects.events(DAYS, SYMBOL, measured(), {"market": rows, "company": [row(DAYS[290], "Şirket", 3)]})
    assert [(event["layer"], event["sites"]) for event in found] == [("market", 50), ("market", 20), ("company", 3)]


def test_ayni_haber_iki_katmanda_yazilmaz():
    same = row(DAYS[290], "Aynı haber", 40)
    found = news_effects.events(DAYS, SYMBOL, measured(), {"market": [same], "sector": [same], "company": [same]})
    assert [event["layer"] for event in found] == ["market"]


def test_olculmeyen_gun_ve_son_gunden_sonrasi_atlanir():
    short = measured().iloc[:250]
    rows = [row(DAYS[260], "Ölçülmedi", 5), row(DAYS[-1] + pd.Timedelta(days=9), "Fiyatı yok", 5)]
    assert news_effects.events(DAYS, SYMBOL, short, {"market": rows}) == []


def test_sektoru_olculmeyen_gunde_sektor_payi_yoktur():
    table = measured().assign(by_sector=False)
    [event] = news_effects.events(DAYS, SYMBOL, table, {"market": [row(DAYS[290], "Büyük olay", 90)]})
    assert set(event["shares"]) == {"company", "market"}


def test_ayni_baslik_baska_gunde_ayri_olaydir():
    rows = [row(DAYS[200], "Stock market today", 9), row(DAYS[290], "Stock market today", 8)]
    assert len(news_effects.events(DAYS, SYMBOL, measured(), {"market": rows})) == 2


def test_dolu_gunde_borsaya_yazilmayan_haber_sirkete_yazilmaz():
    same = row(DAYS[290], "Borsa düştü", 40)
    reasons = {str(DAYS[290].date()): {"title": {"tr": "Olay"}, "why": {"tr": "Sebep"}, "sources": ["https://example.com/a"]}}
    found = news_effects.events(DAYS, SYMBOL, measured(), {"market": [same], "company": [same]}, reasons=reasons)
    assert [event["title"] for event in found] == [{"tr": "Olay"}]
