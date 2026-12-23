"""G-1030: geçmiş değerleri sonradan değişen OECD güven serileri strateji testinde kullanılamaz; grafikte kalır."""

import re
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from vela.indicators import formula
from vela.indicators.external_series import MACRO_INDICATORS, SMOOTHED_SERIES, smoothed_series_in
from vela.research import store
from vela.research.gemini import indicator_guide
from vela.research.param_map import average_settings, param_map
from vela.research.session import final_test, session_summary
from vela.strategies.formula_strategy import formula_positions
from vela.strategies.rules import IndicatorSpec, Rule, rule_positions
from vela.strategies.sandbox import run_strategy_code, run_strategy_code_many

CODE = '''@strateji(ad="Güven")
def kurallar(f, g, p):
    guven = g.tuketici_guveni_de()
    return guven > 100, guven < 100
'''
STATIC = Path(__file__).resolve().parents[1] / "src" / "vela" / "web" / "static"


def prices(periods=300):
    days = pd.bdate_range("2020-01-01", periods=periods)
    close = pd.Series(100 + np.sin(np.arange(periods) / 9), index=days)
    return pd.DataFrame({"open": close, "high": close, "low": close, "close": close, "volume": 1.0})


def test_the_eight_confidence_series_are_marked():
    assert SMOOTHED_SERIES == {name for name in MACRO_INDICATORS if "guveni" in name} and len(SMOOTHED_SERIES) == 8


def test_series_are_found_in_code_but_not_in_comments():
    assert smoothed_series_in(CODE) == ["tuketici_guveni_de"]
    assert smoothed_series_in("x = g.haftalik.is_guveni_us() + g.dun.tuketici_guveni_de()") == \
        ["is_guveni_us", "tuketici_guveni_de"]
    assert smoothed_series_in("tuketici_guveni_de() > 100 and close > 5") == ["tuketici_guveni_de"]
    assert smoothed_series_in("# tuketici_guveni_de yerine\nx = g.issizlik_de()") == []
    assert smoothed_series_in("bozuk kod tuketici_guveni_de(") == []


def test_strategy_code_with_the_series_is_refused():
    with pytest.raises(ValueError, match="tuketici_guveni_de.*sonradan değiş"):
        run_strategy_code(CODE, prices())
    with pytest.raises(ValueError, match="tuketici_guveni_de.*sonradan değiş"):
        run_strategy_code_many(CODE, {"A": prices(), "B": prices()})


def test_formula_and_rule_strategies_are_refused():
    with pytest.raises(ValueError, match="is_guveni_de.*sonradan değiş"):
        formula_positions(prices(), "is_guveni_de() > 100", "close < 5")
    with pytest.raises(ValueError, match="is_guveni_de.*sonradan değiş"):
        formula_positions(prices(), "close > 5", "is_guveni_de() < 100")
    rule = Rule(IndicatorSpec("close"), ">", 5)
    with pytest.raises(ValueError, match="is_guveni_de.*sonradan değiş"):
        rule_positions(prices(), rule, Rule(IndicatorSpec("close"), "<", IndicatorSpec("is_guveni_de")))


def test_chart_formula_still_reads_the_series():
    assert formula.evaluate("is_guveni_de()", prices(5)).shape == (5,)


def test_old_candidate_is_marked_and_cannot_open_the_final_period(tmp_path):
    from tests.test_research_chance import result_of

    db = str(tmp_path / "sonuc.sqlite")
    session = store.create_session(db, "istek", ["AAA"], "Deneme", 10, 0.0)
    store.update_session(db, session, "bitti")
    result = result_of(0, skill=0.002)
    bad = store.add_candidate(db, session, "Güven", CODE, result=result)
    good = store.add_candidate(db, session, "Fiyat", "kod", result=result)
    rows = {c["id"]: c for c in session_summary(db, session)["candidates"]}
    assert rows[bad]["decision"] == "geleceğe bakıyor" and rows[bad]["smoothed"] == ["tuketici_guveni_de"]
    assert rows[good]["decision"] == "final testine hazır" and rows[good]["smoothed"] == []

    def runner(*_):
        raise AssertionError("final dönemi çalıştırılmamalı")

    with pytest.raises(ValueError, match="sonradan değiş"):
        final_test(db, bad, {"AAA": prices()}, "2020-12-01", runner=runner)
    assert store.get_candidate(db, bad)["final"] is None


def test_model_and_rule_builder_do_not_offer_the_series():
    guide = indicator_guide()
    assert "g.issizlik_de(" in guide and "guveni" not in guide
    source = (STATIC / "js" / "indicators.js").read_text(encoding="utf-8")
    hidden = re.search(r"CHART_ONLY_INDICATORS = new Set\(\[(.*?)\]\)", source, re.S).group(1)
    assert SMOOTHED_SERIES <= set(re.findall(r"'(\w+)'", hidden))


def test_live_signal_paths_keep_working():
    """Alarm, takip ve bugünkü durum geçmişi ölçmez: eski takiplerin kaydı kesilmez."""
    assert len(run_strategy_code(CODE, prices(), live=True)["positions"]) == 300
    assert run_strategy_code_many(CODE, {"A": prices()}, lookahead_symbols=0)["errors"] == {}


def test_parameter_map_ignores_marked_candidates():
    rows = [{"code_params": {"n": n}, "error": None, "smoothed": ["is_guveni_us"],
             "result": {"metrics": {"sharpe": 1.0, "total_return": 1.0, "trades": 50},
                        "benchmark": {"sharpe": 0.4, "total_return": 0.5}}} for n in (1, 2, 3)]
    valid = [{**row, "smoothed": []} for row in rows]
    assert param_map(rows) is None and average_settings(rows) is None
    assert param_map(valid) is not None and average_settings(valid)["count"] == 3
