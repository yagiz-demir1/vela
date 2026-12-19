"""G-420: olay kütüphanesi. Hizalı tablodan geçmiş olay listesi (faiz kararı, makro açıklama, takvim, sert hareket)."""

import numpy as np
import pandas as pd
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from vela.causal import events, workspace
from vela.data import gdelt, polecat, ucdp
from vela.web.app import check_own_page
from vela.web.causal_api import register_causal_routes

DAYS = pd.bdate_range("2020-01-01", periods=800)


def _panel(seed=0):
    rng = np.random.default_rng(seed)
    n = len(DAYS)
    data = {column: 100 * np.cumprod(1 + rng.normal(0, 0.01, n))
            for column in ("close:BZ=F", "close:^VIX", "close:THYAO.IS")}
    panel = pd.DataFrame(data, index=DAYS)
    rate = np.full(n, 10.0)
    rate[100:] = 12.0   # artırım (100. gün)
    rate[300:] = 11.0   # indirim (300. gün)
    panel["faiz:TRY"] = rate
    flag = np.zeros(n)
    flag[[100, 200, 299]] = 1.0  # 200: sabit; 299: karar günü, faiz dosyasında ertesi gün (300) değişiyor
    panel["olay:tcmb_faiz"] = flag
    inflation = np.full(n, np.nan)
    inflation[50:] = 20.0
    inflation[70:] = 21.5  # yükseldi
    inflation[90:] = 21.5  # aynı değerle yeni yayın: görünmez (bilinen sınır)
    inflation[110:] = 19.0  # düştü
    panel["enflasyon:tufe_tr"] = inflation
    panel["reel:TRY"] = panel["faiz:TRY"] - panel["enflasyon:tufe_tr"]
    return panel


def _rows(library, kind):
    return library[library["type"] == kind]


def test_rate_decisions_hike_cut_and_hold():
    library = events.library(_panel())
    hike, cut, hold = (_rows(library, f"faiz_{k}:TRY") for k in ("artis", "indirim", "sabit"))
    assert list(hike["date"]) == [DAYS[100]] and hike["size"].iloc[0] == pytest.approx(2.0)
    assert list(cut["date"]) == [DAYS[300]] and cut["size"].iloc[0] == pytest.approx(-1.0)
    # Sabit: karar günü var, o gün de ertesi iş günü de faiz değişmedi (299'daki karar 300'de yürürlüğe girdi).
    assert list(hold["date"]) == [DAYS[200]]
    assert set(hike["group"]) == {"faiz"} and "Türkiye" in hike["title"].iloc[0]


def test_macro_release_direction_uses_publication_day():
    library = events.library(_panel())
    up, down = _rows(library, "enflasyon_yukari:tufe_tr"), _rows(library, "enflasyon_asagi:tufe_tr")
    assert list(up["date"]) == [DAYS[70]] and up["size"].iloc[0] == pytest.approx(1.5)
    assert list(down["date"]) == [DAYS[110]] and down["size"].iloc[0] == pytest.approx(-2.5)
    assert not library["type"].str.startswith("reel").any()  # türetilmiş seri ayrı olay sayılmaz


def test_calendar_flags_and_unknown_codes():
    panel = _panel()
    panel["olay:ozel_kod"] = 0.0
    panel.loc[DAYS[10], "olay:ozel_kod"] = 1.0
    library = events.library(panel)
    assert list(_rows(library, "takvim:tcmb_faiz")["date"]) == [DAYS[100], DAYS[200], DAYS[299]]
    assert _rows(library, "takvim:tcmb_faiz")["title"].iloc[0] == "TCMB faiz kararı (PPK)"
    assert _rows(library, "takvim:ozel_kod")["title"].iloc[0] == "ozel_kod"  # tanınmayan kod kendi adıyla


def test_sharp_market_moves_use_past_only_threshold():
    panel = _panel()
    day = DAYS[600]
    panel.loc[day:, "close:BZ=F"] *= 0.85
    library = events.library(panel)
    drop = _rows(library, "sert_dusus:BZ=F")
    assert day in set(drop["date"]) and drop.set_index("date").loc[day, "size"] == pytest.approx(-0.15, abs=0.03)
    assert drop["date"].min() >= DAYS[252]  # eşik için bir yıllık geçmiş gerekir
    assert not library["type"].str.endswith(":THYAO.IS").any()  # sadece sabit sürücü listesi


def test_no_lookahead_prefix_gives_same_events():
    panel = _panel()
    panel.loc[DAYS[600]:, "close:^VIX"] *= 1.4
    full = events.library(panel)
    for cut in (150, 301, 650):
        part = events.library(panel.iloc[:cut])
        expected = full[full["date"] <= DAYS[cut - 1]]
        # Sabit kararı ertesi günü bekler: tablonun son günündeki karar henüz sınıflanmaz, başka fark olmaz.
        expected = expected[~((expected["type"].str.startswith("faiz_sabit")) & (expected["date"] == DAYS[cut - 1]))]
        pd.testing.assert_frame_equal(part.reset_index(drop=True), expected.reset_index(drop=True))


def test_missing_columns_and_empty_panel_are_not_errors():
    assert events.library(pd.DataFrame(index=pd.DatetimeIndex([]))).empty
    only_price = _panel()[["close:THYAO.IS"]]
    assert events.library(only_price).empty
    assert list(events.library(only_price).columns) == list(events.COLUMNS)


def test_summary_counts_and_marks_small_samples():
    panel = _panel()
    library = events.library(panel)
    rows = {row["type"]: row for row in events.summary(library)}
    hike = rows["faiz_artis:TRY"]
    assert hike["n"] == 1 and hike["enough"] is False and hike["first"] == hike["last"] == "2020-05-20"
    calendar = rows["takvim:tcmb_faiz"]
    assert calendar["n"] == 3 and calendar["group"] == "takvim"
    many = pd.concat([library] * 40, ignore_index=True)
    assert {row["type"]: row for row in events.summary(many)}["faiz_artis:TRY"]["enough"] is True  # n ≥ 30


def test_recent_returns_last_days_newest_first():
    panel = _panel()
    library = events.library(panel)
    recent = events.recent(library, as_of=DAYS[305], days=10)
    decisions = [row["type"] for row in recent if row["group"] != "piyasa"]  # rastgele seride sert günler de olur
    assert decisions == ["faiz_indirim:TRY", "takvim:tcmb_faiz"]
    assert [row["date"] for row in recent] == sorted((row["date"] for row in recent), reverse=True)
    assert all(pd.Timestamp(row["date"]) > DAYS[305] - pd.Timedelta(days=10) for row in recent)
    assert all(pd.Timestamp(row["date"]) <= DAYS[305] for row in recent)  # gelecekteki olay "şu an"a girmez


def test_api_returns_types_and_recent(tmp_path, monkeypatch):
    monkeypatch.setenv("VELA_NEDENSELLIK_DIR", str(tmp_path))
    symbols = pd.DataFrame({"symbol": ["BZ=F"], "exchange": ["ICE"], "sector": [""], "asset_class": ["emtia"],
                            "name": ["Brent"]})
    work = workspace.Workspace(symbols=symbols, read_daily=lambda symbol: pd.DataFrame(), root=tmp_path)
    app = FastAPI()
    register_causal_routes(app, work=work, check_own_page=check_own_page, ask_factory=lambda: (lambda prompt: ""))
    client = TestClient(app, base_url="http://127.0.0.1")
    assert client.get("/api/causal/events").status_code == 409  # tablo yok
    _panel().to_parquet(tmp_path / workspace.PANEL_FILE)
    body = client.get("/api/causal/events?days=4000").json()
    types = {row["type"]: row for row in body["types"]}
    assert types["faiz_artis:TRY"]["n"] == 1 and body["total"] == sum(row["n"] for row in body["types"])
    assert body["first"] <= body["last"] and body["as_of"] == DAYS[-1].strftime("%Y-%m-%d")
    assert any(row["type"] == "faiz_indirim:TRY" for row in body["recent"])
    assert client.get("/api/causal/events?days=0").status_code == 400


def test_decision_days_before_rate_history_are_not_holds():
    panel = _panel()
    panel.loc[:DAYS[149], "faiz:TRY"] = np.nan  # faiz dosyası 150. günde başlıyor
    library = events.library(panel)
    assert list(_rows(library, "faiz_sabit:TRY")["date"]) == [DAYS[200]]  # 100. gündeki karar sınıflanmaz
    assert _rows(library, "faiz_artis:TRY").empty  # ilk bilinen değer değişim değildir


def test_boe_and_boj_decisions_become_events_and_catalog_lists_each_type_once():
    """G-426: `faiz:GBP` / `faiz:JPY` sütunları ve BoE / BoJ karar günleri artırım, indirim ve sabit türlerini verir."""
    panel = _panel()
    n = len(DAYS)
    for currency, code in (("GBP", "boe_faiz"), ("JPY", "boj_faiz")):
        rate = np.full(n, 0.5)
        rate[150:] = 0.75
        rate[400:] = 0.25
        panel[f"faiz:{currency}"] = rate
        flag = np.zeros(n)
        flag[[150, 250, 400]] = 1.0
        panel[f"olay:{code}"] = flag
    library = events.library(panel)
    for currency, country in (("GBP", "Birleşik Krallık"), ("JPY", "Japonya")):
        assert list(_rows(library, f"faiz_artis:{currency}")["date"]) == [DAYS[150]]
        assert list(_rows(library, f"faiz_indirim:{currency}")["date"]) == [DAYS[400]]
        hold = _rows(library, f"faiz_sabit:{currency}")
        assert list(hold["date"]) == [DAYS[250]] and hold["title"].iloc[0] == f"Politika faizi – {country}: sabit"
    types = [row["type"] for row in events.catalog()]
    assert len(types) == len(set(types))
    assert {"faiz_artis:GBP", "faiz_indirim:GBP", "faiz_sabit:GBP", "faiz_artis:JPY", "faiz_sabit:JPY"} <= set(types)


def _with_gpr(panel, seed=3):
    rng = np.random.default_rng(seed)
    for name, scale in (("gpr", 1.0), ("gpr_eylem", 0.5), ("gpr_tehdit", 1.5)):
        panel[f"jeopolitik:{name}"] = scale * (100 + rng.normal(0, 5, len(panel)))
    return panel


def test_geopolitical_risk_jumps_become_events_with_past_only_threshold():
    """G-427: GPR endeksinin kendi son bir yılının en uç günlük sıçraması olaydır (toplam, eylem, tehdit ayrı)."""
    panel = _with_gpr(_panel())
    panel.loc[DAYS[600], "jeopolitik:gpr"] += 80         # tek günlük sıçrama: toplam endeks
    panel.loc[DAYS[610], "jeopolitik:gpr_eylem"] += 60   # eylem (savaş, saldırı) endeksi
    panel.loc[DAYS[620], "jeopolitik:gpr_tehdit"] += 90  # tehdit endeksi
    library = events.library(panel)
    risk, act, threat = (_rows(library, f"jeopolitik:{k}") for k in ("risk", "catisma", "tehdit"))
    assert DAYS[600] in set(risk["date"]) and DAYS[601] not in set(risk["date"])  # ertesi günkü düşüş olay değil
    assert DAYS[610] in set(act["date"]) and DAYS[620] in set(threat["date"])
    assert risk["date"].min() >= DAYS[252] and set(risk["group"]) == {"jeopolitik"} and set(risk["direction"]) == {"up"}
    assert risk.set_index("date").loc[DAYS[600], "size"] == pytest.approx(80, abs=20)  # endeks puanı farkı
    assert act["title"].iloc[0] == "Savaş ya da silahlı çatışma" and risk["title"].iloc[0] == "Jeopolitik risk sıçraması"
    assert 3 <= len(risk) <= 25  # 548 günde %2'lik uç: yaklaşık 11 gün
    for cut in (605, 615, 700):  # geleceğe bakmaz: tablonun başı tek başına aynı olayları verir
        part = events.library(panel.iloc[:cut])
        for kind in ("risk", "catisma", "tehdit"):
            full = _rows(library, f"jeopolitik:{kind}")
            assert list(_rows(part, f"jeopolitik:{kind}")["date"]) == list(full[full["date"] <= DAYS[cut - 1]]["date"])


def test_catalog_lists_geopolitical_types_and_names_their_proxy():
    rows = {row["type"]: row for row in events.catalog()}
    assert rows["jeopolitik:risk"]["title"] == "Jeopolitik risk sıçraması"
    assert rows["jeopolitik:tehdit"]["title"] == "Savaş ya da çatışma tehdidi"
    assert {"jeopolitik:catisma", "jeopolitik:yaptirim", "jeopolitik:teror"} <= set(rows)
    # Geçmişi GPR endeksinden gelen türler vekil ölçüdür: açıklaması vardır; geçmişi olmayanlarda yoktur.
    assert "GPR" in events.proxy_note("jeopolitik:risk") and "GPR" in events.proxy_note("jeopolitik:catisma")
    assert events.proxy_note("jeopolitik:teror") == events.NEWS_NOTE  # G-782: geçmişi haber olaylarından
    assert events.proxy_note("faiz_artis:TRY") == ""
    # G-428: yaptırımın geçmişi GDELT olay kayıtlarından gelir (o da vekil ölçü).
    assert "GDELT" in events.proxy_note("jeopolitik:yaptirim")


def _with_gdelt(panel):
    rng = np.random.default_rng(11)
    panel = panel.copy()
    for column in gdelt.PANEL_COLUMNS:
        panel[column] = 5 + rng.normal(0, 1, len(panel))
    return panel


def test_gdelt_spikes_become_regional_political_events():
    """G-428: GDELT olay payının (Türkiye, Orta Doğu, Rusya–Ukrayna) kendi son bir yılının uç günlük sıçraması olaydır;
    dünya geneli sadece yaptırım; eşik sadece geçmişten."""
    panel = _with_gdelt(_panel())
    panel.loc[DAYS[600], gdelt.panel_column("catisma", "tr")] += 30
    panel.loc[DAYS[610], gdelt.panel_column("yaptirim", "dunya")] += 30
    panel.loc[DAYS[620], gdelt.panel_column("protesto", "ortadogu")] += 30
    library = events.library(panel)
    conflict = _rows(library, "jeopolitik:catisma_tr")
    assert DAYS[600] in set(conflict["date"]) and DAYS[601] not in set(conflict["date"])
    assert DAYS[610] in set(_rows(library, "jeopolitik:yaptirim")["date"])
    assert DAYS[620] in set(_rows(library, "jeopolitik:protesto_ortadogu")["date"])
    assert conflict["date"].min() >= DAYS[252] and set(conflict["direction"]) == {"up"}
    assert conflict["title"].iloc[0] == "Silahlı çatışma ve saldırı – Türkiye (GDELT)"
    assert _rows(library, "jeopolitik:catisma_dunya").empty  # dünya geneli çatışma GPR'de kalır
    assert 3 <= len(conflict) <= 25
    for cut in (605, 700):  # geleceğe bakmaz
        part = _rows(events.library(panel.iloc[:cut]), "jeopolitik:catisma_tr")
        assert list(part["date"]) == list(conflict[conflict["date"] <= DAYS[cut - 1]]["date"])
    rows = {row["type"]: row for row in events.catalog()}
    regional = {f"jeopolitik:{name}_{scope}" for name in gdelt.CLASSES for scope in events.GDELT_SCOPES}
    assert regional <= set(rows) and len(regional) == 15
    assert rows["jeopolitik:yumusama_ortadogu"]["title"] == "Ateşkes ve gerilimi azaltma – Orta Doğu (GDELT)"
    assert all("GDELT" in events.proxy_note(kind) for kind in regional)


def test_conflict_death_spikes_become_events_with_their_own_proxy_note():
    """G-797: UCDP günlük can kaybının (dünya, Orta Doğu, Rusya–Ukrayna) kendi son bir yılının uç günlük sıçraması
    olaydır; eşik sadece geçmişten. Sakin dönemde birkaç can kayıplı gün de uç dilime girer: günlük can kaybı
    `ucdp.MIN_DEATHS`'ten azsa olay sayılmaz. Haber sınıflamasının türü değildir (vekil ölçü)."""
    rng = np.random.default_rng(5)
    panel = _panel()
    for column in ucdp.PANEL_COLUMNS:
        panel[column] = 20 + rng.normal(0, 3, len(panel))
    panel.loc[DAYS[600], ucdp.panel_column("ortadogu")] += 400
    quiet = ucdp.panel_column("rusya_ukrayna")
    panel[quiet] = np.abs(rng.normal(0, 0.3, len(panel)))
    panel.loc[DAYS[640], quiet] = 6.0  # sakin dönemde tek küçük olay: uç dilimde ama 10'dan az
    panel.loc[DAYS[660], quiet] = 40.0
    library = events.library(panel)
    small = _rows(library, "jeopolitik:can_kaybi_rusya_ukrayna")
    assert DAYS[660] in set(small["date"]) and DAYS[640] not in set(small["date"])
    assert (panel.loc[list(small["date"]), quiet] >= ucdp.MIN_DEATHS).all()
    rows = _rows(library, "jeopolitik:can_kaybi_ortadogu")
    assert DAYS[600] in set(rows["date"]) and DAYS[601] not in set(rows["date"])
    assert rows["date"].min() >= DAYS[252] and set(rows["direction"]) == {"up"} and 3 <= len(rows) <= 25
    assert rows["title"].iloc[0] == "Çatışmada can kaybı – Orta Doğu (UCDP)"
    assert DAYS[600] not in set(_rows(library, "jeopolitik:can_kaybi_dunya")["date"])
    for cut in (605, 700):  # geleceğe bakmaz
        part = _rows(events.library(panel.iloc[:cut]), "jeopolitik:can_kaybi_ortadogu")
        assert list(part["date"]) == list(rows[rows["date"] <= DAYS[cut - 1]]["date"])
    kinds = {f"jeopolitik:can_kaybi_{scope}" for scope in ("dunya", "ortadogu", "rusya_ukrayna")}
    types = {row["type"] for row in events.catalog()}
    assert kinds <= types and "jeopolitik:can_kaybi_tr" not in types
    assert all("UCDP" in events.proxy_note(kind) for kind in kinds)
    assert not kinds & {row["type"] for row in events.news_catalog()}


def test_polecat_share_spikes_become_events_with_their_own_proxy_note():
    """G-801: POLECAT olay payının (seçilmiş altı seri) kendi son bir yılının uç günlük sıçraması olaydır; eşik sadece
    geçmişten. GDELT'in aynı adlı türlerinden ayrı türlerdir (bağımsız ikinci ölçü) ve haber sınıflamasının türü
    değildir. Kayıt 2024 ortasında biter: boş günlerde olay çıkmaz."""
    rng = np.random.default_rng(6)
    panel = _panel()
    for column in polecat.PANEL_COLUMNS:
        panel[column] = 20 + rng.normal(0, 2, len(panel))
        panel.loc[DAYS[700]:, column] = np.nan  # kaydın bittiği gün
    east = polecat.panel_column("catisma", "ortadogu")
    panel.loc[DAYS[600], east] += 90
    library = events.library(panel)
    rows = _rows(library, "jeopolitik:polecat_catisma_ortadogu")
    assert DAYS[600] in set(rows["date"]) and DAYS[601] not in set(rows["date"])
    assert rows["date"].min() >= DAYS[252] and rows["date"].max() < DAYS[700] and set(rows["direction"]) == {"up"}
    assert 3 <= len(rows) <= 25 and rows["title"].iloc[0] == "Silahlı çatışma ve saldırı – Orta Doğu (POLECAT)"
    assert DAYS[600] not in set(_rows(library, "jeopolitik:polecat_catisma_dunya")["date"])
    for cut in (605, 690):  # geleceğe bakmaz
        part = _rows(events.library(panel.iloc[:cut]), "jeopolitik:polecat_catisma_ortadogu")
        assert list(part["date"]) == list(rows[rows["date"] <= DAYS[cut - 1]]["date"])
    titles = {row["type"]: row["title"] for row in events.catalog()}
    kinds = {"jeopolitik:polecat_catisma_dunya", "jeopolitik:polecat_catisma_ortadogu",
             "jeopolitik:polecat_catisma_rusya_ukrayna", "jeopolitik:polecat_protesto_dunya",
             "jeopolitik:polecat_protesto_ortadogu", "jeopolitik:polecat_baski_rusya_ukrayna"}
    assert {kind for kind in titles if "polecat" in kind} == kinds
    assert titles["jeopolitik:polecat_protesto_dunya"] == "Protesto ve gösteri – Dünya (POLECAT)"
    assert titles["jeopolitik:polecat_baski_rusya_ukrayna"] == "Tutuklama ve baskı – Rusya–Ukrayna (POLECAT)"
    assert all("POLECAT" in events.proxy_note(kind) and "2024" in events.proxy_note(kind) for kind in kinds)
    assert not kinds & {row["type"] for row in events.news_catalog()}


def test_geopolitical_calm_is_a_sharp_decline_that_is_not_just_a_fading_spike():
    """G-474: "gerilim yatışıyor" adımının ölçülebilmesi için GPR'nin sert günlük düşüşü de olaydır. Bir sıçramanın
    hemen ardından gelen düşüş (haber yoğunluğunun sönmesi) yatışma sayılmaz."""
    panel = _with_gpr(_panel())
    panel.loc[DAYS[600], "jeopolitik:gpr"] += 80       # tek günlük sıçrama: ertesi günkü düşüş sönmedir
    panel.loc[DAYS[640]:, "jeopolitik:gpr"] -= 40      # kalıcı düşüş: yatışma
    library = events.library(panel)
    calm = _rows(library, "jeopolitik:yumusama")
    assert DAYS[640] in set(calm["date"]) and DAYS[601] not in set(calm["date"])
    assert set(calm["direction"]) == {"down"} and set(calm["group"]) == {"jeopolitik"}
    assert calm.set_index("date").loc[DAYS[640], "size"] == pytest.approx(-40, abs=20)
    assert calm["title"].iloc[0] == "Jeopolitik gerilimin yatışması"
    jumps = set(_rows(library, "jeopolitik:risk")["date"])
    for day in calm["date"]:  # sıçramadan sonraki üç iş günü içindeki düşüşler dışarıda
        position = DAYS.get_loc(day)
        assert not jumps & set(DAYS[position - events.FADE_DAYS:position])
    for cut in (605, 645, 700):  # geleceğe bakmaz
        part = _rows(events.library(panel.iloc[:cut]), "jeopolitik:yumusama")
        assert list(part["date"]) == list(calm[calm["date"] <= DAYS[cut - 1]]["date"])
    rows = {row["type"]: row for row in events.catalog()}
    assert rows["jeopolitik:yumusama"]["title"] == "Jeopolitik gerilimin yatışması"
    note = events.proxy_note("jeopolitik:yumusama")
    assert "GPR" in note and "barış" in note  # vekil ölçü: gerçek bir barış haberini ayırt etmez


# --- G-791: onaylanan haber olay türleri (Yağız 13.12) -----------------------------------------------------------------

APPROVED = {"siyaset:secim", "siyaset:hukumet", "siyaset:darbe", "siyaset:tutuklama", "siyaset:protesto",
            "siyaset:diplomasi", "jeopolitik:teror", "ticaret:tarife", "ticaret:anlasma", "politika:butce",
            "politika:duzenleme", "politika:merkez_bankasi", "finans:kredi_notu", "finans:temerrut", "finans:banka",
            "enerji:arz", "afet:dogal", "afet:kaza", "afet:salgin", "sirket:iflas", "sirket:halka_arz"}


def test_catalog_has_the_approved_news_event_types():
    rows = {row["type"]: row for row in events.catalog()}
    assert len(APPROVED) == 21 and APPROVED <= set(rows)
    assert all(rows[code]["group"] == code.partition(":")[0] and rows[code]["title"] for code in APPROVED)
    assert len({row["title"] for row in rows.values()}) == len(rows)  # iki türün başlığı aynı olamaz
    assert "jeopolitik:secim" not in rows  # seçim ile hükümet değişikliği ayrı türler oldu
    assert "ticaret" not in rows["jeopolitik:yaptirim"]["title"].lower()  # ticaret kısıtı artık `ticaret:tarife`


def test_catalog_has_the_cyber_attack_and_expectation_types():
    """G-823 (Yağız 19.12, kartla): siber saldırı kazadan ayrı türdür; tahmin, beklenti ve yorum ayrı türdür."""
    rows = {row["type"]: row for row in events.news_catalog()}
    assert (rows["afet:siber"]["group"], rows["afet:siber"]["title"]) == ("afet", "Siber saldırı ya da veri sızıntısı")
    assert (rows["yorum:beklenti"]["group"], rows["yorum:beklenti"]["title"]) == ("yorum", "Beklenti, tahmin ya da yorum")
    assert "siber" not in rows["afet:kaza"]["title"].lower()
    # geçmişleri vekil ölçüden gelmiyor; G-782'den beri haber olaylarından gelir (not bunu söyler)
    assert all(events.proxy_note(code) in ("", events.NEWS_NOTE) for code in APPROVED)
    library = events.library(_panel())
    assert not set(library["type"]) & APPROVED  # tablodan olay üretilmez: geçmiş haber kaydından ve arşivlerden gelecek


def test_news_catalog_leaves_out_types_that_only_measure_a_proxy():
    codes = [row["type"] for row in events.news_catalog()]
    full = {row["type"] for row in events.catalog()}
    assert len(codes) == len(set(codes)) and set(codes) < full
    assert "jeopolitik:risk" not in codes  # endeks sıçraması bir haber türü değil
    regional = {f"jeopolitik:{name}_{scope}" for name in events.gdelt.CLASSES for scope in events.GDELT_SCOPES}
    assert regional <= full and not regional & set(codes)  # haberde bölge ayrı alandır
    assert APPROVED | {"jeopolitik:catisma", "jeopolitik:tehdit", "jeopolitik:yaptirim", "jeopolitik:yumusama",
                       "faiz_artis:TRY", "enflasyon_yukari:tufe_tr", "sert_dusus:BZ=F", "sirket:temettu"} <= set(codes)


# --- G-782: haber olay türleri neden olur ------------------------------------------------------------------------------


def test_news_types_with_enough_days_are_causes_and_others_stay_short():
    panel = _panel()
    many = np.zeros(len(DAYS))
    many[::20] = 2.0  # 40 gün
    few = np.zeros(len(DAYS))
    few[[5, 50, 500]] = 1.0
    panel = panel.assign(**{"haber:siyaset:secim": many, "haber:finans:temerrut": few,
                            "haber:jeopolitik:catisma": many, "haber:yorum:beklenti": many,
                            "haber:yok:boyle": many})
    library = events.library(panel)
    summary = {row["type"]: row for row in events.summary(library)}
    assert summary["siyaset:secim"]["enough"] and summary["siyaset:secim"]["n"] == 40
    assert summary["siyaset:secim"]["group"] == "siyaset"
    assert not summary["finans:temerrut"]["enough"] and summary["finans:temerrut"]["n"] == 3
    assert "yorum:beklenti" not in summary and "yok:boyle" not in summary  # yorum olay değil; bilinmeyen tür yok
    gpr = summary.get("jeopolitik:catisma", {"n": 0})["n"]  # vekil ölçünün türü haber sütunuyla şişmez
    assert gpr == len(events.library(_panel()).query("type == 'jeopolitik:catisma'"))
    rows = library[library["type"] == "siyaset:secim"]
    assert list(rows["date"]) == list(DAYS[::20]) and set(rows["size"]) == {2.0}
    assert events.proxy_note("siyaset:secim") and events.proxy_note("finans:temerrut")
    assert library.iloc[: len(library) // 2].equals(  # geleceğe bakmama: önek tablo aynı olayları verir
        events.library(panel.iloc[: 1 + DAYS.get_loc(library.iloc[len(library) // 2 - 1]["date"])]).iloc[: len(library) // 2])


# --- G-881: vekilli türlerin haber geçmişi ayrı türdür -------------------------------------------------------------


def test_news_history_of_proxy_types_is_a_separate_type_and_does_not_mix():
    """G-881 (Yağız 19.12): çatışma, tehdit, yumuşama ve yaptırımda vekil tür (GPR/GDELT) olduğu gibi kalır; haber ve
    Wikipedia olayları `<kod>_haber` türüne yazılır, ikisi de seçilebilir."""
    base = events.library(_panel())
    many = np.zeros(len(DAYS))
    many[::25] = 3.0
    columns = {f"haber:jeopolitik:{code}": many for code in events.NEWS_TWINS}
    library = events.library(_panel().assign(**columns))
    titles = {row["type"]: row["title"] for row in events.catalog()}
    for code in events.NEWS_TWINS:
        twin = _rows(library, f"jeopolitik:{code}_haber")
        assert list(twin["date"]) == list(DAYS[::25]) and set(twin["size"]) == {3.0}
        assert set(twin["group"]) == {"jeopolitik"} and set(twin["subject"]) == {f"{code}_haber"}
        assert titles[f"jeopolitik:{code}_haber"] == f"{events.GEOPOLITICS[code]} (Wikipedia ve haber)"
        assert set(twin["title"]) == {titles[f"jeopolitik:{code}_haber"]}
        assert _rows(library, f"jeopolitik:{code}").equals(_rows(base, f"jeopolitik:{code}"))  # vekil aynen kalır
        assert events.proxy_note(f"jeopolitik:{code}_haber") == events.NEWS_NOTE
        assert events.proxy_note(f"jeopolitik:{code}") not in ("", events.NEWS_NOTE)  # vekilin notu değişmez
    summary = {row["type"]: row for row in events.summary(library)}
    assert summary["jeopolitik:catisma_haber"]["n"] == len(DAYS[::25]) and summary["jeopolitik:catisma_haber"]["enough"]
    codes = {row["type"] for row in events.news_catalog()}
    assert {f"jeopolitik:{c}" for c in events.NEWS_TWINS} <= codes  # haber temel kodla sınıflanır
    assert not {f"jeopolitik:{c}_haber" for c in events.NEWS_TWINS} & codes
