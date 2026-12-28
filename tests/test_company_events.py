"""G-1944: şirkete özel olaylar: bilanço ve resmî bildirimler; önemsiz bildirim yalnız şirketin kendi başına oynadığı günde."""

import numpy as np
import pandas as pd

from vela.causal import company_events, news_effects

DAYS = pd.bdate_range("2024-01-01", periods=300)
SHARP, PLAIN = DAYS[290], DAYS[280]


def measured() -> pd.DataFrame:
    move = np.where(np.arange(300) % 2, 1.0, -1.0)
    table = pd.DataFrame({"move": move, "market": 0.7 * move, "rate": 0.0, "oil": 0.0, "gold": 0.0, "currency": 0.0, "rest": 0.0,
                          "own": 0.3 * move, "by_sector": True}, index=DAYS)
    table.loc[SHARP, ["move", "market", "own"]] = [-6.0, -1.0, -5.0]
    return table


def filing(day, *, code=None, title="", at=1.0, codes=None) -> dict:
    return {"kind": "filing", "rank": at, "date": str(day.date()), "code": code, "codes": codes or [code] * bool(code), "title": title, "url": f"https://example.com/{title or code}",
            "session": day, "late": False}


def report(day, **facts) -> dict:
    return {"kind": "earnings", "rank": 0, "date": str(day.date()), "url": "", "session": day, "late": False, "eps_estimate": None,
            "eps_actual": None, "surprise_pct": None} | facts


def names(rows):
    return [(row["session"], row["kind"], row.get("code"), row.get("title")) for row in company_events.choose(rows, measured())]


def test_onemli_bildirim_hareketsiz_gunde_de_vardir():
    assert names([filing(PLAIN, code="7.01"), filing(PLAIN + pd.offsets.BDay(1), title="Yeni İş İlişkisi: Sipariş")]) == [
        (PLAIN, "filing", "7.01", ""), (PLAIN + pd.offsets.BDay(1), "filing", None, "Yeni İş İlişkisi: Sipariş")]


def test_oteki_bildirim_yalniz_sirketin_kendi_oynadigi_gunde_vardir():
    rows = [filing(day, title="Özel Durum Açıklaması: Atama") for day in (PLAIN, SHARP)] + [filing(PLAIN, code="5.02")]
    assert names(rows) == [(SHARP, "filing", None, "Özel Durum Açıklaması: Atama")]


def test_borsayla_oynanan_gun_sirket_gunu_degildir():
    table = measured()
    table.loc[SHARP, ["market", "own"]] = [-5.0, -1.0]
    assert company_events.choose([filing(SHARP, title="Özel Durum Açıklaması: Atama")], table) == []


def test_hareketi_soran_bildirim_sebep_sayilmaz():
    assert names([filing(SHARP, title="Olağan Dışı Fiyat ve Miktar Hareketleri")]) == []


def test_bilanco_ile_bildirimi_tek_olaydir():
    rows = [report(PLAIN, eps_estimate=1.0, eps_actual=1.2), filing(PLAIN + pd.offsets.BDay(1), code="2.02"),
            filing(DAYS[200], title="Finansal Rapor"), filing(DAYS[200], title="Finansal Rapor")]
    second, first = company_events.choose(rows, measured())
    assert (first["kind"], first["session"], first["eps_actual"], first["url"]) == ("earnings", PLAIN + pd.offsets.BDay(1), 1.2, "https://example.com/2.02")
    assert (second["kind"], second["session"], second["eps_actual"]) == ("earnings", DAYS[200], None)


def test_bilanco_takviminde_olmayan_sonuc_bildirimi_ara_rakamdir():
    """Tesla teslimat adedini de 2.02 maddesiyle bildirir; takvim o dönemi kapsamıyorsa bildirim bilançodur."""
    rows = [filing(DAYS[250], code="2.02"), report(PLAIN, eps_estimate=1.0, eps_actual=1.2), filing(SHARP, code="2.02")]
    assert names(rows) == [(DAYS[250], "earnings", None, None), (PLAIN, "earnings", None, None), (SHARP, "filing", "2.02", "")]


def test_olculmeyen_eski_bilanco_sonraki_bilancoyla_karismaz():
    """Yeni halka açılan şirket: ilk bilançonun günü ölçülmüyor (`days` dışında), sonraki ölçülen 100. güne denk geliyor."""
    rows = [report(DAYS[50], eps_actual=0.1), report(DAYS[199], eps_actual=2.0), filing(DAYS[199], code="2.02")]
    found = company_events.choose(rows, measured().iloc[100:])
    assert [(row["session"], row["eps_actual"]) for row in found] == [(DAYS[199], 2.0)]


def test_takvimden_uc_gun_sonraki_bildirim_ayni_bilancodur():
    """SEC'e dört iş günü içinde bildirilir: hareket takvimin gününde. KAP ise ilk duyurudur: gün bildirimin."""
    late = PLAIN + pd.offsets.BDay(3)
    us, = company_events.choose([report(PLAIN, eps_actual=1.2), filing(late, code="2.02")], measured())
    tr, = company_events.choose([report(PLAIN, eps_actual=1.2), filing(late, title="Finansal Rapor")], measured())
    assert (us["session"], us["eps_actual"], us["url"]) == (PLAIN, 1.2, "https://example.com/2.02")
    assert (tr["session"], tr["eps_actual"], tr["url"]) == (late, 1.2, "https://example.com/Finansal Rapor")


def test_bilancodan_sonra_gelen_bildirim_hareketin_gununu_degistirmez():
    """8-K kapanıştan sonra kabul edildi, bilanço sabah açıklanmıştı; tersinde takvimin saati yanlıştı: şirketin oynadığı gün kalır."""
    before, after = SHARP - pd.offsets.BDay(1), SHARP + pd.offsets.BDay(1)
    assert [day for day, *_ in names([report(SHARP), filing(after, code="2.02")])] == [SHARP]
    assert [day for day, *_ in names([report(before), filing(SHARP, code="2.02")])] == [SHARP]


def test_gec_bildirim_saati_bilinmeyen_bilancoyu_sakin_gunde_birakmaz():
    before = SHARP - pd.offsets.BDay(1)
    assert [day for day, *_ in names([report(before, late=True), filing(before + pd.offsets.BDay(3), code="2.02")])] == [SHARP]


def test_duzeltilen_finansal_rapor_ikinci_bilanco_degildir():
    again = [filing(DAYS[i], title="Finansal Rapor") for i in (200, 206, 262)]
    assert names(again) == [(DAYS[200], "earnings", None, None), (DAYS[262], "earnings", None, None)]
    assert names([again[0], filing(DAYS[284], title="Finansal Rapor"), filing(SHARP, title="Finansal Rapor")])[-1][:2] == (SHARP, "filing")


def test_onemli_madde_baska_maddeyle_gelince_de_olaydir():
    assert names([filing(PLAIN, code="5.02", codes=["5.02", "7.01", "9.01"])]) == [(PLAIN, "filing", "5.02", "")]


def test_saati_bilinmeyen_bilanco_iki_gunden_sirketin_oynadigina_yazilir():
    before = SHARP - pd.offsets.BDay(1)
    assert [day for day, *_ in names([report(before, late=True)])] == [SHARP]
    assert [day for day, *_ in names([report(before)])] == [before]
    assert [day for day, *_ in names([report(DAYS[-1], late=True)])] == [DAYS[-1]]


def test_gunde_tek_sirket_kaydi_kalir_onemli_olan():
    rows = [filing(SHARP, title="Özel Durum Açıklaması: Atama"), filing(SHARP, title="İhale Süreci / Sonucu: Kazanıldı")]
    assert [name for *_, name in names(rows)] == ["İhale Süreci / Sonucu: Kazanıldı"]


def test_gunun_haberi_sirket_kaydinin_kutusundadir():
    press = {"day": str(SHARP.date()), "time": f"{SHARP.date()}T08:00", "title": "Haber", "url": "https://example.com/h", "sites": 4}
    own = company_events.choose([report(SHARP, eps_estimate=1.0, eps_actual=0.5)], measured())
    [first] = news_effects.events(DAYS, "THYAO.IS", measured(), {"company": [press]}, own=own)
    assert (first["layer"], first["kind"], first["eps_actual"], first["day"], first["move"]) == ("company", "earnings", 0.5, str(SHARP.date()), -6.0)
    assert [row["title"] for row in first["more"]] == ["Haber"] and "session" not in first
