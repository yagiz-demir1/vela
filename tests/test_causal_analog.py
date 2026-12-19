"""G-422: benzer olay (olay türü → hedef, üç pencere) ve benzer durum (bugüne benzeyen geçmiş günler) motoru."""

import numpy as np
import pandas as pd
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from vela.causal import analog, events, workspace
from vela.web.app import check_own_page
from vela.web.causal_api import register_causal_routes

DAYS = pd.bdate_range("2012-01-02", periods=3600)
TARGET = "close:XYZ"
KIND = "faiz_artis:TRY"


def _panel(seed=0, effect=0.0, hikes=60):
    """Rastgele hedef; her faiz artırımı gününde hedefe `effect` kadar ek getiri."""
    rng = np.random.default_rng(seed)
    n = len(DAYS)
    ret = rng.normal(0.0003, 0.012, n)
    hike_days = np.sort(rng.choice(np.arange(300, n - 60), size=hikes, replace=False))
    ret[hike_days] += effect
    rate = np.full(n, 10.0)
    for day in hike_days:
        rate[day:] += 0.5
    panel = pd.DataFrame({TARGET: 100 * np.cumprod(1 + ret)}, index=DAYS)
    panel["faiz:TRY"] = rate
    return panel, hike_days


# --- olay → hedef ------------------------------------------------------------------------------------------------------

def test_windows_start_at_the_close_before_the_event():
    days = pd.bdate_range("2024-01-01", periods=8)
    panel = pd.DataFrame({TARGET: [100, 100, 110, 121, 121, 121, 121, 121.0]}, index=days)
    ret = analog.window_returns(panel, TARGET, 1)  # D−1 kapanışından D+1 kapanışına
    assert ret[days[2]] == pytest.approx(0.21) and ret[days[1]] == pytest.approx(0.10)
    assert np.isnan(ret[days[0]]) and np.isnan(ret[days[-1]])  # öncesi ya da sonrası yoksa boş


def test_embedded_reaction_is_found_and_fades_into_noise_at_longer_windows():
    panel, _ = _panel(effect=0.03)
    result = analog.event_effect(panel, events.library(panel), KIND, TARGET)
    reaction, week, month = result["windows"]
    assert [w["days"] for w in result["windows"]] == [1, 5, 20]
    assert reaction["verdict"] == "yukari" and reaction["n"] >= 50 and reaction["p_adjusted"] < 0.05
    assert reaction["p_up"] > reaction["base_rate"] + 0.2 and reaction["median_event"] > reaction["median_base"] + 0.02
    assert reaction["p_adjusted"] == pytest.approx(min(1.0, 3 * reaction["p_raw"]))  # üç pencere birlikte düzeltilir
    assert month["n"] <= week["n"] <= reaction["n"]  # çakışan pencereler seyreltilir
    assert result["title"] == "Politika faizi – Türkiye: artırım" and result["target"] == TARGET


def test_negative_effect_gives_down_verdict():
    panel, _ = _panel(effect=-0.03)
    reaction = analog.event_effect(panel, events.library(panel), KIND, TARGET)["windows"][0]
    assert reaction["verdict"] == "asagi" and reaction["p_up"] < reaction["base_rate"]


def test_medians_ignore_outlier_returns_from_adjusted_old_prices():
    panel, _ = _panel(effect=0.0)
    panel.iloc[:5, 0] = 1e-6  # düzeltilmiş eski fiyat sıfıra yakın: ilk pencerelerin getirisi milyonlarca kat
    reaction = analog.event_effect(panel, events.library(panel), KIND, TARGET, permutations=0)["windows"][0]
    assert abs(reaction["median_base"]) < 0.01 and abs(reaction["median_event"]) < 0.02


def test_few_events_are_insufficient_whatever_the_size():
    panel, _ = _panel(effect=0.05, hikes=12)
    result = analog.event_effect(panel, events.library(panel), KIND, TARGET)
    assert all(w["verdict"] == "yetersiz" and w["n"] < 30 for w in result["windows"])


def test_no_effect_rarely_gives_a_verdict():
    alarms = 0
    for seed in range(20):
        panel, _ = _panel(seed=seed, effect=0.0)
        windows = analog.event_effect(panel, events.library(panel), KIND, TARGET, permutations=200)["windows"]
        alarms += any(w["verdict"] in ("yukari", "asagi") for w in windows)
    assert alarms <= 2  # yanlış alarm ≤ %10 (üç pencere birlikte)


# --- G-471: hareketin büyüklüğü (yön değil) --------------------------------------------------------------------------

def _shock_panel(seed=0, shock=0.0, hikes=60, calm=False, late_regime=False):
    """Faiz artırımı gününde hedef **rastgele yönde** `shock` kadar ek hareket eder (yön etkisi yok, büyüklük var).
    `calm`: o gün ve ertesi gün hedef hiç oynamaz. `late_regime`: tablonun ikinci yarısı üç kat oynaktır ve bütün artırımlar
    o yarıdadır; artırım günlerinin kendine özgü bir etkisi yoktur."""
    rng = np.random.default_rng(seed)
    n = len(DAYS)
    ret = rng.normal(0.0003, 0.012, n)
    low = 300
    if late_regime:
        ret[n // 2:] *= 3
        low = n // 2 + 300
    hike_days = np.sort(rng.choice(np.arange(low, n - 60), size=hikes, replace=False))
    ret[hike_days] += shock * rng.choice([-1.0, 1.0], size=hikes)
    if calm:
        ret[hike_days] = 0.0
        ret[hike_days + 1] = 0.0  # tepki penceresi olay gününü ve ertesi günü kapsar
    rate = np.full(n, 10.0)
    for day in hike_days:
        rate[day:] += 0.5
    panel = pd.DataFrame({TARGET: 100 * np.cumprod(1 + ret)}, index=DAYS)
    panel["faiz:TRY"] = rate
    return panel


def test_big_move_is_judged_against_the_targets_own_last_year_and_never_reads_ahead():
    panel = _shock_panel()
    big = analog.big_moves(panel, TARGET, 1)
    known = big.dropna()
    assert set(known.unique()) <= {0.0, 1.0} and 0.07 < known.mean() < 0.14  # tanım gereği yaklaşık %10
    assert known.index.min() >= DAYS[analog.sharp.WINDOW]  # ilk bir yılda eşik yok
    for cut in (900, 1500, 2600):  # tablonun başı tek başına aynı sonucu verir: eşik geleceği okumaz
        part = analog.big_moves(panel.iloc[:cut], TARGET, 1).dropna()
        assert part.equals(known.reindex(part.index))
    week = analog.big_moves(panel, TARGET, 5)
    size = analog.window_returns(panel, TARGET, 5).abs()
    day = week.dropna().index[400]
    position = DAYS.get_loc(day)
    finished = size.iloc[position - 6 - analog.sharp.WINDOW + 1:position - 6 + 1]  # D'den önce bitmiş son 252 pencere
    assert week[day] == float(size[day] >= finished.quantile(1 - analog.BIG_TAIL))


def test_shock_in_a_random_direction_is_found_as_big_moves_not_as_direction():
    panel = _shock_panel(shock=0.04)
    result = analog.event_effect(panel, events.library(panel), KIND, TARGET)
    reaction = result["magnitude"][0]
    assert [w["days"] for w in result["magnitude"]] == [1, 5, 20]
    assert reaction["verdict"] == "buyuk" and reaction["n"] >= 50 and reaction["p_adjusted"] < 0.05
    assert reaction["rate"] > reaction["base_rate"] + 0.3 and 0.07 < reaction["base_rate"] < 0.14
    assert reaction["median_event"] > 2 * reaction["median_base"] > 0  # hareketin boyu (mutlak değer)
    assert reaction["p_adjusted"] == pytest.approx(min(1.0, 3 * reaction["p_raw"]))
    assert result["windows"][0]["verdict"] == "fark yok"  # yön rastgele: yükselme sıklığı değişmez


def test_days_on_which_the_target_does_not_move_give_fewer_big_moves():
    panel = _shock_panel(calm=True, hikes=120)
    reaction = analog.event_effect(panel, events.library(panel), KIND, TARGET)["magnitude"][0]
    assert reaction["verdict"] == "kucuk" and reaction["rate"] < reaction["base_rate"]


def test_events_inside_a_volatile_period_are_not_called_big_just_because_of_the_period():
    alarms = 0
    for seed in range(20):
        panel = _shock_panel(seed=seed, late_regime=True)
        rows = analog.event_effect(panel, events.library(panel), KIND, TARGET, permutations=200)["magnitude"]
        alarms += any(w["verdict"] in ("buyuk", "kucuk") for w in rows)
    assert alarms <= 2  # eşik son bir yıla göre: oynak dönemin kendisi "büyük hareket" sayılmaz


def test_few_events_give_no_size_verdict_either():
    panel = _shock_panel(shock=0.05, hikes=12)
    rows = analog.event_effect(panel, events.library(panel), KIND, TARGET)["magnitude"]
    assert all(w["verdict"] == "yetersiz" and w["n"] < 30 for w in rows)


def _aftermath_panel(seed=0, shock=0.0, later=0.0, drift=0.0, hikes=60):
    """Faiz artırımı günü D'de hedef rastgele yönde `shock` kadar oynar (ilk tepki). `later`: D+2, D+3 ve D+4'te de
    rastgele yönde bu kadar oynar (sonraki günlerin oynaklığı). `drift`: D+2…D+6'da her gün bu kadar ek getiri."""
    rng = np.random.default_rng(seed)
    n = len(DAYS)
    ret = rng.normal(0.0003, 0.012, n)
    hike_days = np.sort(rng.choice(np.arange(300, n - 60), size=hikes, replace=False))
    ret[hike_days] += shock * rng.choice([-1.0, 1.0], size=hikes)
    for step_ in (2, 3, 4):
        ret[hike_days + step_] += later * rng.choice([-1.0, 1.0], size=hikes)
    for step_ in (2, 3, 4, 5, 6):
        ret[hike_days + step_] += drift
    rate = np.full(n, 10.0)
    for day in hike_days:
        rate[day:] += 0.5
    panel = pd.DataFrame({TARGET: 100 * np.cumprod(1 + ret)}, index=DAYS)
    panel["faiz:TRY"] = rate
    return panel


def test_after_window_starts_when_the_event_day_and_the_next_day_are_over():
    """G-472: "sonraki günler" penceresi D+1 kapanışında başlar: tepki penceresinin (D−1 → D+1) bittiği yerde."""
    panel, _ = _panel()
    close = panel[TARGET]
    for days in (1, 5, 20):
        after = analog.window_returns(panel, TARGET, days, after=True)
        day = 1000
        assert after.iloc[day] == pytest.approx(close.iloc[day + 1 + days] / close.iloc[day + 1] - 1)
        assert after.iloc[-(days + 1):].isna().all() and after.iloc[:-(days + 1)].notna().all()
    reaction = analog.window_returns(panel, TARGET, 1)
    assert reaction.iloc[1000] == pytest.approx(close.iloc[1001] / close.iloc[999] - 1)  # eski pencere değişmedi


def test_big_move_after_the_event_uses_a_threshold_known_at_the_start_of_its_window():
    panel = _aftermath_panel()
    for days in (1, 5):
        big = analog.big_moves(panel, TARGET, days, after=True)
        known = big.dropna()
        assert 0.07 < known.mean() < 0.14
        for cut in (900, 1500, 2600):  # tablonun başı tek başına aynı sonucu verir
            part = analog.big_moves(panel.iloc[:cut], TARGET, days, after=True).dropna()
            assert part.equals(known.reindex(part.index))
        size = analog.window_returns(panel, TARGET, days, after=True).abs()
        position = DAYS.get_loc(known.index[400])
        # D'nin penceresi D+1'de başlar; ondan önce bitmiş son pencere D+1−days gününde başlayan, yani D−days'inki
        finished = size.iloc[position - days - analog.sharp.WINDOW + 1:position - days + 1]
        assert big.iloc[position] == float(size.iloc[position] >= finished.quantile(1 - analog.BIG_TAIL))


def test_shock_on_the_event_day_alone_is_a_reaction_and_leaves_the_following_days_ordinary():
    panel = _aftermath_panel(seed=1, shock=0.05)  # 0 tohumunda sonraki gün şans eseri "yukari" çıkar (p = 0,005);
    result = analog.event_effect(panel, events.library(panel), KIND, TARGET)  # yanlış alarm oranı aşağıda 20 tohumla sınanır
    assert result["magnitude"][0]["verdict"] == "buyuk"
    after = result["after"]
    assert [w["days"] for w in after["windows"]] == [1, 5, 20] == [w["days"] for w in after["magnitude"]]
    assert all(w["verdict"] == "fark yok" and w["n"] >= 30 for w in [*after["windows"][:2], *after["magnitude"][:2]])
    assert all(w["verdict"] in ("fark yok", "yetersiz") for w in [after["windows"][2], after["magnitude"][2]])


def test_volatility_that_continues_after_the_event_is_found_in_the_following_days():
    panel = _aftermath_panel(later=0.04)
    after = analog.event_effect(panel, events.library(panel), KIND, TARGET)["after"]
    week = after["magnitude"][1]
    assert week["verdict"] == "buyuk" and week["rate"] > week["base_rate"] + 0.2
    assert all(w["verdict"] == "fark yok" for w in after["windows"])  # yön rastgele


def test_drift_after_the_event_is_found_as_direction_in_the_following_days():
    panel = _aftermath_panel(drift=0.006)
    result = analog.event_effect(panel, events.library(panel), KIND, TARGET)
    week = result["after"]["windows"][1]
    assert week["verdict"] == "yukari" and week["p_up"] > week["base_rate"] + 0.2
    assert result["windows"][0]["verdict"] == "fark yok"  # tepki penceresi (D−1 → D+1) sürüklenmeden önce biter


def test_following_days_are_corrected_as_one_family_of_six_and_rarely_give_a_verdict_on_noise():
    panel = _aftermath_panel(later=0.04)
    after = analog.event_effect(panel, events.library(panel), KIND, TARGET)["after"]
    for w in [*after["windows"], *after["magnitude"]]:
        assert w["p_adjusted"] == pytest.approx(min(1.0, 6 * w["p_raw"]))
    alarms = 0
    for seed in range(20):
        panel = _aftermath_panel(seed=seed, shock=0.05)  # ilk tepki var, sonrası sıradan
        after = analog.event_effect(panel, events.library(panel), KIND, TARGET, permutations=200)["after"]
        alarms += any(w["verdict"] not in ("fark yok", "yetersiz") for w in [*after["windows"], *after["magnitude"]])
    assert alarms <= 2


def test_unknown_type_or_target_is_an_error_and_missing_history_is_empty():
    panel, _ = _panel()
    library = events.library(panel)
    with pytest.raises(ValueError, match="tür"):
        analog.event_effect(panel, library, "uydurma:kod", TARGET)
    with pytest.raises(ValueError, match="Hedef"):
        analog.event_effect(panel, library, KIND, "close:YOK")
    empty = analog.event_effect(panel, library, "sirket:bilanco_iyi", TARGET)  # katalogda var, geçmişi yok
    assert all(w["n"] == 0 and w["verdict"] == "yetersiz" for w in empty["windows"])


# --- benzer durum ------------------------------------------------------------------------------------------------------

def _regime_panel(seed=0, strength=0.004):
    """VIX yüksekken hedef sonraki günlerde yükselir (strength > 0); VIX yavaş değişen bir seridir."""
    rng = np.random.default_rng(seed)
    n = len(DAYS)
    level = np.zeros(n)
    for i in range(1, n):
        level[i] = 0.98 * level[i - 1] + rng.normal(0, 0.2)
    vix = 20 * np.exp(0.3 * level)
    ret = rng.normal(0, 0.01, n)
    ret[1:] += strength * np.sign(level[:-1]) * (np.abs(level[:-1]) > 0.5)
    panel = pd.DataFrame({TARGET: 100 * np.cumprod(1 + ret), "close:^VIX": vix}, index=DAYS)
    panel.loc[DAYS[rng.choice(n - 200, size=80, replace=False)], TARGET] = np.nan  # hedefin tatil günleri
    return panel, level


def _high_vix_day(level, after=3000):
    return int(after + np.argmax(level[after:-30]))


def test_similar_days_are_spaced_past_only_and_exclude_recent_days():
    panel, level = _regime_panel()
    as_of = DAYS[_high_vix_day(level)]
    result = analog.similar(panel, TARGET, as_of=as_of)
    days = pd.DatetimeIndex([row["date"] for row in result["neighbors"]]).sort_values()
    position = DAYS.get_indexer(days)
    assert len(days) == analog.NEIGHBORS and (np.diff(position) >= analog.GAP).all()
    assert position.max() <= DAYS.get_loc(as_of) - analog.GAP  # son günler komşu olamaz, sonuçları bilinmeli
    assert result["as_of"] == as_of.strftime("%Y-%m-%d") and "vix" in result["state"]
    assert panel.loc[days, TARGET].notna().all()  # komşu, hedefin işlem günüdür
    assert all(row["returns"]["20"] is not None for row in result["neighbors"])  # sonucu bilinen gün
    assert all(w["n"] == analog.NEIGHBORS for w in result["windows"])


def test_forward_windows_count_trading_days_and_know_where_they_end():
    days = pd.bdate_range("2024-01-01", periods=10)
    close = [100, 110, np.nan, np.nan, 121, 133.1, np.nan, 146.41, 150, 160.0]
    returns, ends = analog._forward(pd.DataFrame({TARGET: close}, index=days), TARGET, 2)
    assert returns[0] == pytest.approx(0.21) and ends[0] == 4  # 2 işlem günü sonrası 4. satır (arada 2 tatil satırı)
    assert returns[1] == pytest.approx(0.21) and ends[1] == 5
    assert np.isnan(returns[2]) and ends[2] == 10  # tatil satırı: sonuç yok, bitiş tablonun dışında
    assert np.isnan(returns[8]) and ends[8] == 10  # sonrası henüz yok


def test_method_check_never_uses_a_window_that_ends_after_the_anchor():
    panel, level = _regime_panel()
    anchor = 2000
    panel.iloc[anchor - 25: anchor - 5, 0] = np.nan  # hedef 20 satır kapalı: önceki pencereler anchor'dan sonra biter
    forward, ends = analog._forward(panel, TARGET, 20)
    values = analog.features(panel, TARGET).to_numpy()
    by_rows = np.flatnonzero((np.arange(len(panel)) <= anchor - 20) & ~np.isnan(forward))
    assert (ends[by_rows] > anchor).any()  # satır sayarak seçilseydi sonucu henüz bilinmeyen pencere girerdi
    picked = analog._neighbors(values, anchor, ends <= anchor, anchor - analog.GAP)
    assert len(picked) == analog.NEIGHBORS and (ends[picked] <= anchor).all()


def test_similar_days_find_the_embedded_regime_effect():
    panel, level = _regime_panel(strength=0.006)
    result = analog.similar(panel, TARGET, as_of=DAYS[_high_vix_day(level)])
    month = result["windows"][-1]
    assert month["days"] == 20 and month["verdict"] == "yukari"
    assert month["p_up"] > month["base_rate"] + 0.15 and month["n"] == analog.NEIGHBORS
    assert result["reliable"] is (result["check"]["verdict"] == "işe yarıyor")  # hüküm yöntem karnesiyle okunur


def test_similar_days_do_not_look_ahead():
    panel, level = _regime_panel()
    cut = _high_vix_day(level) + 1
    whole = analog.similar(panel, TARGET, as_of=DAYS[cut - 1], check=False)
    prefix = analog.similar(panel.iloc[:cut], TARGET, check=False)
    assert whole == prefix


def test_method_check_reports_walk_forward_hit_rate_against_naive():
    panel, level = _regime_panel(strength=0.006)
    check = analog.similar(panel, TARGET, as_of=DAYS[_high_vix_day(level)])["check"]
    assert check["n"] >= 30 and check["enough"] is True
    assert 0 <= check["naive_rate"] <= 1 and check["hit_rate"] > check["naive_rate"]  # gömülü rejim etkisi yakalanır
    assert check["verdict"] in ("işe yarıyor", "kanıt yok")
    noise, _ = _regime_panel(strength=0.0)
    quiet = analog.similar(noise, TARGET)
    assert quiet["check"]["verdict"] == "kanıt yok" and quiet["reliable"] is False


def test_short_history_is_insufficient_not_an_error():
    panel, _ = _regime_panel()
    result = analog.similar(panel.iloc[:400], TARGET)
    assert all(w["verdict"] == "yetersiz" for w in result["windows"]) and result["check"]["enough"] is False


# --- API ---------------------------------------------------------------------------------------------------------------

def test_api_effect_and_analog(tmp_path, monkeypatch):
    monkeypatch.setenv("VELA_NEDENSELLIK_DIR", str(tmp_path))
    symbols = pd.DataFrame({"symbol": ["XYZ"], "exchange": ["BIST"], "sector": ["Banka"], "asset_class": ["hisse"],
                            "name": ["Örnek Şirket"]})
    work = workspace.Workspace(symbols=symbols, read_daily=lambda symbol: pd.DataFrame(), root=tmp_path)
    app = FastAPI()
    register_causal_routes(app, work=work, check_own_page=check_own_page, ask_factory=lambda: (lambda prompt: ""))
    client = TestClient(app, base_url="http://127.0.0.1")
    panel, _ = _panel(effect=0.03)
    panel.to_parquet(tmp_path / workspace.PANEL_FILE)
    effect = client.post("/api/causal/effect", json={"type": KIND, "target": TARGET}).json()
    assert effect["windows"][0]["verdict"] == "yukari" and "Örnek Şirket" in effect["label"]
    assert client.post("/api/causal/effect", json={"type": "uydurma:kod", "target": TARGET}).status_code == 400
    similar = client.post("/api/causal/analog", json={"target": TARGET}).json()
    assert len(similar["windows"]) == 2 and "check" in similar and "Örnek Şirket" in similar["label"]
    assert client.post("/api/causal/analog", json={"target": "close:YOK"}).status_code == 400


# --- G-883: dönem tabanı (olay günleri belli yıllarda yoğunsa) ----------------------------------------------------------

def _era_panel():
    """İlk yarı yatay rastgele, ikinci yarı her gün yükselen hedef; faiz artırımları sadece ikinci yarıda (etkisiz)."""
    rng = np.random.default_rng(3)
    n = len(DAYS)
    ret = rng.normal(0.0, 0.012, n)
    half = n // 2
    ret[half:] = np.abs(ret[half:]) + 0.001  # ikinci yarıda hep yükselir: olaydan bağımsız
    hike_days = np.sort(rng.choice(np.arange(half + 20, n - 60), size=60, replace=False))
    rate = np.full(n, 10.0)
    for day in hike_days:
        rate[day:] += 0.5
    panel = pd.DataFrame({TARGET: 100 * np.cumprod(1 + ret)}, index=DAYS)
    panel["faiz:TRY"] = rate
    return panel


def test_year_matched_base_flags_events_crowded_into_one_era():
    panel = _era_panel()
    for part in ("windows", "magnitude"):
        window = analog.event_effect(panel, events.library(panel), KIND, TARGET, permutations=0)[part][0]
        assert {"base_year", "era_shift", "era_warning"} <= set(window)
    week = analog.event_effect(panel, events.library(panel), KIND, TARGET, permutations=0)["windows"][1]
    # olaylar yükselen yıllarda: aynı yılların olağan günleri neredeyse hep yükselir, bütün günlerin tabanı çok daha düşük
    assert week["base_year"] > week["base_rate"] + 0.2
    assert week["era_shift"] == pytest.approx(week["base_year"] - week["base_rate"])
    assert week["era_warning"] is True


def test_evenly_spread_events_rarely_get_an_era_warning():
    """Rastgele hedef, yıllara dağılmış olay: yıllık tabanların gürültüsü çoğunlukla uyarı sayılmaz. Eşik örnek hatasının
    iki katı olduğundan beklenen yanlış alarm ~%5; 60 pencerede en çok 6 (%10)."""
    warned = total = 0
    for seed in range(20):
        panel, _ = _panel(seed=seed)
        for window in analog.event_effect(panel, events.library(panel), KIND, TARGET, permutations=0)["windows"]:
            warned += window["era_warning"]
            total += 1
    assert total == 60 and warned <= 6


def test_year_matched_base_weights_each_event_by_its_year():
    """Elle hesap: 2 yıl, taban 0,2 ve 0,8; olayların 3'ü 2. yılda 1'i 1. yılda → (0,2 + 3 × 0,8) / 4 = 0,65."""
    days = pd.bdate_range("2020-01-01", "2021-12-31")
    outcome = pd.Series(0.0, index=days)
    first, second = days.year == 2020, days.year == 2021
    outcome.iloc[np.flatnonzero(first)[: int(first.sum() * 0.2)]] = 1.0
    outcome.iloc[np.flatnonzero(second)[: int(second.sum() * 0.8)]] = 1.0
    chosen = np.array([10, np.flatnonzero(second)[100], np.flatnonzero(second)[110], np.flatnonzero(second)[120]])
    expected = (outcome[first].mean() + 3 * outcome[second].mean()) / 4
    assert analog.year_matched_base(outcome, chosen) == pytest.approx(expected)
    base, error = analog.year_matched_base(outcome, chosen, with_error=True)
    assert base == pytest.approx(expected) and 0 < error < 0.05
