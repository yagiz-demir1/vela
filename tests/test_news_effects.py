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


@pytest.mark.parametrize("layer", ["market", "sector", "company"])
def test_katmaninin_oynamadigi_gunun_haberi_listede_yoktur(layer):
    """G-1947: haberin katmanı (borsa, sektör ya da şirket payı) olağan aralığındaysa olay değildir; başka katmanın oynaması yetmez."""
    share = {"market": "market", "sector": "rest", "company": "own"}
    table = measured()
    table.iloc[290, :8] = [-1.0, -0.5, 0.0, -0.1, 0.0, 0.0, -0.1, -0.3]
    news = {layer: [row(DAYS[200], "Sakin gün", 90), row(DAYS[290], "Oynayan gün", 30)]}
    assert news_effects.events(DAYS, SYMBOL, table, news) == []
    for name in {"market", "rest", "own"} - {share[layer]}:
        table.loc[DAYS[290], name] = -4.0
    assert news_effects.events(DAYS, SYMBOL, table, news) == []
    table.loc[DAYS[290], share[layer]] = -4.0
    assert [event["title"] for event in news_effects.events(DAYS, SYMBOL, table, news)] == ["Oynayan gün"]


def test_elle_yazilan_sebep_ve_sirket_bildirimi_sakin_gunde_de_vardir():
    day = DAYS[200]
    reasons = {str(day.date()): {"title": {"tr": "Olay"}, "why": {"tr": "Sebep"}, "sources": ["https://example.com/a"]}}
    own = [{"kind": "filing", "code": "7.01", "title": "", "url": "", "session": day}]
    assert [event["layer"] for event in news_effects.events(DAYS, SYMBOL, measured(), {}, reasons=reasons, own=own)] == ["market", "company"]


def test_ayni_gunun_ayni_katmandaki_haberleri_tek_olaydir():
    """G-2003: aynı hareket iki kutuda yazılmaz; en çok yazılan olaydır, ikincisi içindedir, üçüncüsü yazılmaz."""
    rows = [row(DAYS[290], f"Olay {sites}", sites) for sites in (5, 50, 20)]
    found = news_effects.events(DAYS, SYMBOL, measured(), {"market": rows, "company": [row(DAYS[290], "Şirket", 3)]})
    assert [(event["layer"], event["sites"]) for event in found] == [("market", 50), ("company", 3)]
    assert found[0]["more"] == [{"title": "Olay 20", "url": "https://example.com/a"}] and "more" not in found[1]


def test_gunun_ikinci_haberinin_sebebi_kaybolmaz():
    second = row(DAYS[290], "Sebebi yazan", 20) | {"why": "Basının cümlesi.", "why_url": "https://example.com/b"}
    [event] = news_effects.events(DAYS, SYMBOL, measured(), {"market": [row(DAYS[290], "Çok yazılan", 50), second]})
    assert "why" not in event and event["more"][0]["why"] == "Basının cümlesi."


def test_bilanco_gunundeki_haber_bilancoyla_ayni_olaydadir():
    """Commerzbank 6 Ağustos 2026: "Bilanço beklentinin altında" ve "Mit Rekordgewinn in Gespräche mit der Unicredit" iki ayrı kutuydu."""
    table = measured()
    table.loc[DAYS[290], "own"] = -4.0
    own = [{"kind": "earnings", "eps_actual": 1.0, "eps_estimate": 1.2, "url": "", "session": DAYS[290]}]
    [event] = news_effects.events(DAYS, SYMBOL, table, {"company": [row(DAYS[290], "Rekordgewinn", 45)]}, own=own)
    assert event["kind"] == "earnings" and [other["title"] for other in event["more"]] == ["Rekordgewinn"]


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
    [event] = news_effects.events(DAYS, SYMBOL, table, {"market": [row(DAYS[290], "Büyük olay", 90)], "sector": [row(DAYS[290], "Sektör", 90)]})
    assert set(event["shares"]) == {"company", "market"}


def test_ayni_baslik_baska_gunde_ayri_olaydir():
    table = measured()
    table.loc[DAYS[200], "market"] = 5.0
    rows = [row(DAYS[200], "Stock market today", 9), row(DAYS[290], "Stock market today", 8)]
    assert len(news_effects.events(DAYS, SYMBOL, table, {"market": rows})) == 2


def test_dolu_gunde_borsaya_yazilmayan_haber_sirkete_yazilmaz():
    same = row(DAYS[290], "Borsa düştü", 40)
    reasons = {str(DAYS[290].date()): {"title": {"tr": "Olay"}, "why": {"tr": "Sebep"}, "sources": ["https://example.com/a"]}}
    found = news_effects.events(DAYS, SYMBOL, measured(), {"market": [same], "company": [same]}, reasons=reasons)
    assert [event["title"] for event in found] == [{"tr": "Olay"}]


def test_borsa_sakinken_oynayan_sirketin_haberi_sirkete_yazilir():
    table = measured()
    table.loc[DAYS[290], ["market", "own"]] = [-0.5, -5.0]
    both = [row(DAYS[290], "Borsada şirket haberi", 90)]
    assert [event["layer"] for event in news_effects.events(DAYS, SYMBOL, table, {"market": both, "company": both})] == ["company"]


def test_yeni_hissenin_ilk_aylarinda_da_olay_gorunur():
    table = measured()
    table.loc[DAYS[30], "own"] = -9.0
    [event] = news_effects.events(DAYS, SYMBOL, table, {"company": [row(DAYS[30], "Sert düşüş", 30)]})
    assert event["usual"] is None
