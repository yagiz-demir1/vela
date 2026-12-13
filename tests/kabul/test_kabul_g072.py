"""G-072 kabul testi: kartlar ve eklentiler toplu çalıştırmada ve deneylerde (Claude yazdı, 29.11).

Görevin "Bitme şartı" bölümünden önceden yazıldı. Görev bittiği için artık sıradan bir testtir.
"""

import json

import numpy as np
import pandas as pd
import pytest

import vela.strategies.card_strategies as card_strategies

import vela.strategies  # noqa: E402,F401
from vela.strategies import registry  # noqa: E402

BUILTIN = ["ma_crossover", "rsi_reversion", "momentum_12_1", "bollinger_breakout", "macd"]
CARD = {"name": "rsi_dip", "giris": "rsi(close, 14) < 40", "cikis": "rsi(close, 14) > 55", "yon": "uzun",
        "hypothesis": "Aşırı satımdan dönüş"}


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    """Kart klasörü geçici; strateji kaydı test sonunda eski hâline döner (başka testler kirlenmesin)."""
    monkeypatch.setattr(registry, "_REGISTRY", dict(registry._REGISTRY))
    folder = tmp_path / "kartlar"
    folder.mkdir()
    monkeypatch.setenv("VELA_STRATEJI_DIR", str(folder))
    return folder


def write_card(folder, filename, card):
    (folder / filename).write_text(json.dumps(card, ensure_ascii=False), encoding="utf-8")


def prices(seed=72, n=1700, start="2016-01-01"):
    rng = np.random.default_rng(seed)
    close = pd.Series(100 * np.exp(np.cumsum(rng.normal(0, 0.015, n))),
                      index=pd.bdate_range(start, periods=n, name="date"))
    return pd.DataFrame({"open": close, "high": close, "low": close, "close": close, "volume": 1000.0})


def fake_source(ticker, start, end):
    data = prices(seed=sum(map(ord, ticker)))
    return data[(data.index >= pd.Timestamp(start)) & (data.index < pd.Timestamp(end))]


def test_card_is_registered_and_matches_formula_strategy(isolated):
    write_card(isolated, "rsi_dip.json", CARD)
    assert card_strategies.load_card_strategies() == ["kart:rsi_dip"]
    defn = registry.get("kart:rsi_dip")
    assert defn.param_specs == {}
    data = prices()
    expected = registry.get("formul").func(data, giris=CARD["giris"], cikis=CARD["cikis"], yon="uzun")
    assert defn.func(data).astype(float).tolist() == expected.astype(float).tolist()
    assert CARD["hypothesis"] in defn.card.hypothesis


def test_loading_twice_is_harmless(isolated):
    write_card(isolated, "rsi_dip.json", CARD)
    card_strategies.load_card_strategies()
    card_strategies.load_card_strategies()
    assert registry.names().count("kart:rsi_dip") == 1


@pytest.mark.parametrize("bad", [
    {**CARD, "giris": "close[0] > 1"},       # hatalı formül
    {**CARD, "yon": "yukari"},
])
def test_bad_card_raises_with_file_name(bad, isolated):
    write_card(isolated, "bozuk_kart.json", bad)
    with pytest.raises(ValueError, match="bozuk_kart"):
        card_strategies.load_card_strategies()


def test_two_files_with_same_card_name_raise(isolated):
    write_card(isolated, "a.json", CARD)
    write_card(isolated, "b.json", {**CARD, "giris": "rsi(close, 14) < 30"})
    with pytest.raises(ValueError):
        card_strategies.load_card_strategies()


def test_runnable_strategies(isolated):
    write_card(isolated, "rsi_dip.json", CARD)
    card_strategies.load_card_strategies()
    names = card_strategies.runnable_strategies()
    assert set(BUILTIN) <= set(names)
    assert "kart:rsi_dip" in names
    assert not {"kural", "kombinasyon", "formul"} & set(names)
    assert names == [n for n in registry.names() if n in names]  # kayıt sırası


def test_batch_all_runs_cards_but_not_parameter_strategies(tmp_path, isolated):
    from vela.batch import run_batch
    from vela.results.db import load_runs

    write_card(isolated, "rsi_dip.json", CARD)
    db = str(tmp_path / "sonuclar.sqlite")
    run_batch(["DENEME"], "all", "2016-01-01", "2022-07-01", 10.0, db, source=fake_source,
              cache_dir=str(tmp_path / "cache"))
    runs = load_runs(db)
    assert "kart:rsi_dip" in set(runs["strategy"])
    assert set(BUILTIN) <= set(runs["strategy"])
    assert not {"kural", "kombinasyon", "formul"} & set(runs["strategy"])
    assert runs.loc[runs["strategy"] == "kart:rsi_dip", "error"].isna().all()


def test_experiment_with_card(tmp_path, isolated):
    from vela.experiments.runner import run_experiment

    write_card(isolated, "rsi_dip.json", CARD)
    spec = {"asset": "DENEME", "strategy": {"name": "kart:rsi_dip"}, "start": "2016-01-01", "end": "2022-07-01"}
    result = run_experiment(spec, str(tmp_path / "sonuclar.sqlite"), source=fake_source,
                            cache_dir=str(tmp_path / "cache"))
    assert result["spec"]["strategy"]["name"] == "kart:rsi_dip"
    assert "Sharpe Oranı" in result["metrics"]
