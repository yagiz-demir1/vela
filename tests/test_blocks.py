"""G-1613: hisseyi en çok oynatan günler blok blok (`vela.causal.blocks`) ve benzer geçmiş günler (`vela.causal.similar_days`)."""

import numpy as np
import pandas as pd
import pytest

from vela.causal import blocks, influence, similar_days

DAYS = pd.bdate_range("2019-01-01", periods=1500)
SINCE = str(DAYS[600].date())


def table(shocks=None, seed=1):
    """Sakin günler: her gün yaklaşık %1, işareti gün aşırı değişir. `shocks`: {satır: (borsa, faiz, sektörün kendisi, şirket)}."""
    sign = np.where(np.arange(len(DAYS)) % 2, 1.0, -1.0)
    size = np.random.default_rng(seed).uniform(0.8, 1.2, len(DAYS))
    days = pd.DataFrame({name: 0.0 for name in (*influence.CAUSES, "rest", "own")}, DAYS)
    days["market"], days["own"] = 0.6 * sign * size, 0.4 * sign * size
    for row, (market, rate, rest, own) in (shocks or {}).items():
        days.iloc[row, days.columns.get_indexer(["market", "rate", "rest", "own"])] = market, rate, rest, own
    days["sector"] = days[[*influence.CAUSES, "rest"]].sum(axis=1)
    days["move"], days["beta"] = days["sector"] + days["own"], 1.0
    for name in influence.CAUSES:
        days[f"{name}_known"] = name in ("market", "rate")
    return days


def factors(days):
    return pd.DataFrame({name: days[name] * (-10 if name == "rate" else 1) for name in influence.CAUSES})


def found(shocks, **more):
    days = table(shocks)
    return blocks.find(influence.Influence(days, None, factors(days)), level(days), SINCE, **more)


def level(days):
    return 100 * (1 + days["move"] / 100).cumprod()


def test_calm_days_give_no_block():
    assert found({}) == []


def test_sharp_day_is_a_block_with_its_shares():
    (block,) = found({900: (-1.0, -4.0, -0.5, -0.5)})
    day = str(DAYS[900].date())
    assert (block["start"], block["end"], block["peak"]) == (day, day, day)
    assert block["move"] == pytest.approx(-6.0) and block["shares"]["rate"] == pytest.approx(-4.0)
    assert block["kind"] == "sector" and block["cause"] == "rate" and block["cause_move"] == pytest.approx(40.0)


def test_company_share_decides_the_kind():
    assert found({900: (-1.0, 0, 0, -5.0)})[0]["kind"] == "company"
    assert found({900: (-4.0, 0, 0, 2.5)})[0]["kind"] == "against"  # sektör düştü, şirket ayakta kaldı
    assert found({900: (-4.0, 0, 0, 0.5)})[0]["kind"] == "sector"


def test_unproven_cause_is_not_named():
    days = table({900: (0.0, -6.0, 0, 0)}).assign(rate_known=False)
    (block,) = blocks.find(influence.Influence(days, None, factors(days)), level(days), SINCE)
    assert block["cause"] is None
    assert found({900: (-0.5, -0.5, -6.0, 0)})[0]["cause"] is None  # hareket sektörün kendisinden
    assert found({900: (0, -2.0, -3.9, 0)})[0]["cause"] is None  # çoğu sektörün kendisinden
    assert found({900: (-4.0, 0, 0, 10.0)})[0]["cause"] is None  # şirketin hareketine borsa neden yazılmaz


def test_link_seen_only_after_the_shock_does_not_name_it():
    days = table({900: (0, -6.0, 0, 0), 902: (0, -6.0, 0, 0)})
    days.loc[days.index <= DAYS[900], "rate_known"] = False
    (block,) = blocks.find(influence.Influence(days, None, factors(days)), level(days), SINCE)
    assert block["start"] == str(DAYS[900].date()) and block["cause"] is None


def test_company_shock_hidden_by_the_sector_survives_a_busy_year():
    year = [row for row in range(700, 1400) if DAYS[row].year == 2022][5::12][:12]
    shocks = {row: (-4.0, 0, 0, 0) for row in year} | {year[6]: (-12.0, 0, 0, 12.0)}
    (hidden,) = [block for block in found(shocks) if block["peak"] == str(DAYS[year[6]].date())]
    assert hidden["shares"]["own"] == pytest.approx(12.0)


def test_unmeasured_day_splits_a_block():
    days = table({900: (-6.0, 0, 0, 0), 901: (-7.0, 0, 0, 0), 902: (-6.0, 0, 0, 0)})
    pieces = blocks.find(influence.Influence(days.drop(DAYS[901]), None, factors(days)), level(days), SINCE)
    assert [(block["start"], block["end"]) for block in pieces] == [(str(DAYS[row].date()),) * 2 for row in (900, 902)]


def test_zero_price_is_not_a_price():
    days = table({900: (6.0, 0, 0, 0)} | {row: (6.0, 0, 0, 0) for row in range(320, 890, 45)})
    bad = level(days)
    bad.iloc[[322, 500, 903]] = 0.0
    measured = influence.Influence(days, None, factors(days))
    good, zero = (blocks.find(measured, close, SINCE)[-1] for close in (level(days), bad))
    assert zero["back_after"] != 3 and (good["back_after"] is None) == (zero["back_after"] is None)
    after = similar_days.similar([("X", days, bad)], str(DAYS[900].date()), until=HOLDOUT)["after"]
    assert all(np.isfinite(row["best"]) and row["worst"] > -50 for row in after)


def test_near_days_become_one_block_and_far_days_do_not():
    joined = found({900: (-6.0, 0, 0, 0), 902: (-6.0, 0, 0, 0)})
    assert len(joined) == 1 and joined[0]["start"] == str(DAYS[900].date()) and joined[0]["end"] == str(DAYS[902].date())
    span = table({900: (-6.0, 0, 0, 0), 902: (-6.0, 0, 0, 0)})["move"].iloc[900:903]
    assert joined[0]["move"] == pytest.approx(((1 + span / 100).prod() - 1) * 100)
    assert sum(joined[0]["shares"].values()) == pytest.approx(joined[0]["move"])
    assert len(found({900: (-6.0, 0, 0, 0), 905: (-6.0, 0, 0, 0)})) == 2


def test_only_the_sharpest_ten_of_a_year_stay():
    year = [row for row in range(700, 1400) if DAYS[row].year == 2022][5::12][:14]
    shocks = {row: (-12.0 if i % 4 else -3.0, 0, 0, 0) for i, row in enumerate(year)}
    kept = [block["peak"] for block in found(shocks)]
    assert len(year) > blocks.PER_YEAR == len(kept) and kept == sorted(kept)
    assert {str(DAYS[row].date()) for row, shock in shocks.items() if shock[0] == -12.0} <= set(kept)


def test_later_days_do_not_change_a_block():
    days = table({900: (-6.0, 0, 0, 0), 1200: (-15.0, 0, 0, 0)})
    cut = days.iloc[:1000]
    early = blocks.find(influence.Influence(cut, None, factors(cut)), level(days), SINCE)
    late = blocks.find(influence.Influence(days, None, factors(days)), level(days), SINCE)
    assert early[0] == late[0]


def test_days_until_the_price_is_back():
    days = table({900: (-6.0, 0, 0, 0), 910: (0, 0, 0, 9.0)})
    block = blocks.find(influence.Influence(days, None, factors(days)), level(days), SINCE)[0]
    assert block["back_after"] == 10
    lost = blocks.find(influence.Influence(days, None, factors(days)), level(days).iloc[:905], SINCE)[0]
    assert lost["back_after"] is None and lost["waited"] == 4


HOLDOUT = "2024-01-01"


def similar(shocks, day, **more):
    days = table(shocks)
    return similar_days.similar([("X", days, level(days))], str(DAYS[day].date()), until=HOLDOUT, **more)


def test_similar_days_share_direction_source_and_size():
    base = {row: (-6.0, 0, 0, 0) for row in range(320, 890, 45)}
    other = {510: (6.0, 0, 0, 0), 600: (0, 0, 0, -6.0), 735: (-20.0, 0, 0, 0)}  # yönü, kaynağı, boyu başka
    answer = similar({**base, **other, 900: (-6.0, 0, 0, 0)}, 900)
    assert {row["date"] for row in answer["days"]} <= {str(DAYS[row].date()) for row in base}
    assert answer["n"] >= 8 and not answer["few"]


def test_only_earlier_days_before_the_holdout_are_used():
    shocks = {row: (-6.0, 0, 0, 0) for row in range(300, 1500, 40)}
    whole = similar(shocks, 1460)
    assert all(row["date"] < HOLDOUT for row in whole["days"])
    assert similar(shocks, 700)["n"] < whole["n"]
    days = table(shocks)
    wild = level(days)
    wild[wild.index >= HOLDOUT] *= 5
    assert similar_days.similar([("X", days, wild)], str(DAYS[1460].date()), until=HOLDOUT) == whole


def test_after_numbers_and_their_chance():
    rows = 300 + np.cumsum(np.random.default_rng(2).integers(25, 55, 22))  # eşit aralık kaydırınca üst üste binerdi
    shocks = {int(row): (-6.0, 0, 0, 0) for row in rows} | {int(row) + 1: (3.0, 0, 0, 0) for row in rows}
    after = {row["days"]: row for row in similar({**shocks, 1220: (-6.0, 0, 0, 0)}, 1220)["after"]}
    assert set(after) == set(similar_days.SPANS) and after[1]["median"] > 2 and after[1]["chance"] < 0.01
    assert after[1]["low"] <= after[1]["median"] <= after[1]["high"] and after[1]["n"] >= 8


def test_few_days_are_listed_without_a_range():
    answer = similar({500: (-6.0, 0, 0, 0), 700: (-6.0, 0, 0, 0), 900: (-6.0, 0, 0, 0)}, 900)
    assert answer["few"] and answer["after"] == [] and len(answer["days"]) == 2


def test_place_of_the_day_among_its_examples():
    moves = [-5.0, -5.2, -5.4, -5.6, -5.8, -6.2, -6.4, -6.6, -6.8]
    answer = similar({300 + 60 * i: (move, 0, 0, 0) for i, move in enumerate(moves)} | {900: (-6.0, 0, 0, 0)}, 900)
    assert answer["n"] == 9 and answer["milder"] == 5 and answer["down"]
    assert answer["typical"]["median"] == pytest.approx(-5.8, abs=0.3)
    assert answer["typical"]["low"] < answer["typical"]["median"] < answer["typical"]["high"] < 0


def test_ranges_have_a_wide_band_and_back_a_month():
    answer = similar({row: (-6.0, 0, 0, 0) for row in range(300, 1240, 40)}, 1220)
    assert all(row["worst"] <= row["wide_low"] <= row["low"] <= row["high"] <= row["wide_high"] <= row["best"] for row in answer["after"])
    assert 0 <= answer["back"]["month"] <= answer["back"]["within"] <= 1


def test_listed_days_have_their_own_next_days():
    days = table({500: (-6.0, 0, 0, 0), 700: (-6.0, 0, 0, 0), 706: (0, 0, 0, 0), 712: (-6.0, 0, 0, 0)})
    prices = level(days)
    listed = similar_days.similar([("X", days, prices)], str(DAYS[712].date()), until=HOLDOUT)["days"]
    assert [row["date"] for row in listed] == [str(DAYS[row].date()) for row in (700, 500)]
    assert listed[1]["after"] == {"5": pytest.approx((prices.iloc[505] / prices.iloc[500] - 1) * 100), "20": pytest.approx((prices.iloc[520] / prices.iloc[500] - 1) * 100)}
    assert listed[0]["after"]["5"] is not None and listed[0]["after"]["20"] is None  # 20 gün sonrası, ölçülen günden sonraya düşer


def test_same_day_of_two_companies_counts_once():
    days = table({row: (-6.0, 0, 0, 0) for row in range(300, 1000, 40)})
    one = similar_days.similar([("X", days, level(days))], str(DAYS[980].date()), until=HOLDOUT)
    two = similar_days.similar([("X", days, level(days)), ("Y", days, level(days))], str(DAYS[980].date()), until=HOLDOUT)
    assert one["n"] == two["n"] and two["days"][0]["count"] == 2


def test_random_moves_rarely_look_special():
    """Rastgele yürüyüşte %5 sınırı gerçekten yaklaşık %5'tir."""
    low = total = 0
    for seed in range(60):
        g = np.random.default_rng(seed)
        days = table(seed=seed)
        days["market"], days["own"] = g.normal(0, 1, len(DAYS)), g.normal(0, 0.5, len(DAYS))
        days["sector"] = days["market"]
        days["move"] = days["sector"] + days["own"]
        sharp = days.index[(days["move"].abs() > 2) & (days.index > DAYS[1000]) & (days.index < HOLDOUT)][0]
        answer = similar_days.similar([("X", days, level(days))], str(sharp.date()), until=HOLDOUT)
        total += len(answer["after"])
        low += sum(row["chance"] < 0.05 for row in answer["after"])
    assert total > 150 and low / total < 0.1


def sharp_falls(seed, cluster, drift=0.0):
    """Sert düşüş günleri ve fiyat; sonraki 5 günün yönü rastgeledir, `drift` varsa olağan gününün bu katı kadar yükselir."""
    g = np.random.default_rng(seed)
    level = g.normal(0, cluster, 3000)
    for i in range(1, len(level)):
        level[i] += 0.98 * level[i - 1]
    size = 1.2 * np.exp(level - level.mean())
    moves = size * g.normal(size=len(level))
    usual = pd.Series(moves).rolling(250, min_periods=200).std().shift(1).to_numpy()
    rows, last = [], -similar_days.APART
    for row in np.flatnonzero(moves < -2 * usual):
        if row - last >= similar_days.APART:
            rows.append(row)
            last = row
    for row in rows:
        moves[row + 1:row + 6] += drift * size[row + 1:row + 6]
    return 100 * np.cumprod(1 + moves / 100), np.array(rows)


def chances(seeds, cluster, **more):
    found = {span: [] for span in similar_days.SPANS}
    for seed in range(seeds):
        levels, rows = sharp_falls(seed, cluster, **more)
        for after in similar_days._after(levels[:, None], rows, np.ones((len(rows), 1), dtype=bool), len(levels)):
            found[after["days"]].append(after["chance"] < 0.05)
    return {span: np.mean(rare) for span, rare in found.items()}


@pytest.mark.parametrize("cluster", [0, 0.09, 0.15], ids=["sabit", "orta", "güçlü"])
def test_volatile_times_alone_do_not_look_special(monkeypatch, cluster):
    """G-2148: düzeltmeden önce kümelenen dünyalarda oran %20–%47'ydi."""
    monkeypatch.setattr(similar_days, "SPANS", (5, 20))
    assert max(chances(600, cluster).values()) <= 0.09  # 4.000 dünyada ölçülen oran %5; az dünyada rastgele sapar


@pytest.mark.parametrize("cluster", [0, 0.09, 0.15], ids=["sabit", "orta", "güçlü"])
def test_a_planted_rise_is_found(monkeypatch, cluster):
    monkeypatch.setattr(similar_days, "SPANS", (5,))
    assert chances(60, cluster, drift=0.4)[5] >= 0.8


def test_day_of_the_same_event_is_not_a_similar_day():
    shocks = {row: (-6.0, 0, 0, 0) for row in range(320, 890, 45)} | {897: (-6.0, 0, 0, 0), 900: (-6.0, 0, 0, 0)}
    assert str(DAYS[897].date()) not in {row["date"] for row in similar(shocks, 900)["days"]}


def test_return_after_a_long_halt_is_counted():
    """Duraklamadan önceki son fiyat bilinir; dönüş "hiç olmadı" sayılmaz."""
    rows = range(320, 1100, 50)
    days = table({row: (-6.0, 0, 0, 0) for row in rows} | {row + 2: (9.0, 0, 0, 0) for row in rows})
    halted = level(days).drop([DAYS[row - back] for row in list(rows)[:-1] for back in range(1, 9)])
    back = similar_days.similar([("X", days, halted)], str(DAYS[rows[-1]].date()), until="2030-01-01")["back"]
    assert back["within"] == 1.0 and back["median"] <= 3
