"""G-520: Tarayıcının hazır koşul menüsü (ortalamalar, göstergeler, temel rasyolar, fiyat/hacim).

Her hazır koşul varsayılan sayılarıyla formül diline çevrilir, ayrıştırılır ve fiyat tablosunda mantıksal sonuç verir.
"""

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from vela.data import fundamentals_pit
from vela.indicators.formula import evaluate, parse_formula
from vela.scan import presets
from vela.web.app import create_app


def prices(days=400):
    index = pd.bdate_range("2023-01-02", periods=days, name="date")
    rng = np.random.default_rng(1)
    close = pd.Series(100 * np.exp(np.cumsum(rng.normal(0, 0.02, days))), index=index)
    frame = pd.DataFrame({"open": close.shift(1).fillna(close), "high": close * 1.01, "low": close * 0.99,
                          "close": close, "volume": rng.uniform(1e5, 1e6, days)})
    for column in fundamentals_pit.COLUMNS:  # finansal oranlar: sabit, uydurma değerler
        frame[column] = 5.0
    return frame


def test_technical_groups_with_unique_ids():
    groups = [group["name"] for group in presets.catalog() if group["advanced"]]
    assert groups == ["Ortalamalar", "Göstergeler", "Temel rasyolar", "Fiyat ve hacim", "Topluluk taramaları"]  # G-600
    ids = [item["id"] for group in presets.catalog() for item in group["items"]]
    assert len(ids) == len(set(ids)) and len(ids) >= 30
    assert all(len(group["items"]) >= 5 for group in presets.catalog() if group["advanced"])


@pytest.mark.parametrize("item", [item for group in presets.catalog() for item in group["items"]],
                         ids=lambda item: item["id"])
def test_every_preset_parses_and_gives_true_or_false(item):
    formula = presets.render(item["id"], [p["default"] for p in item["params"]])
    parse_formula(formula)
    result = evaluate(formula, prices())
    assert result.dtype == bool and len(result) == 400


def test_render_puts_numbers_in_place():
    assert presets.render("fiyat_sma_ustu", [50]) == "close > sma(close, 50)"
    assert presets.render("sma_kesisim_yukari", [20, 100]) == "crosses_above(sma(close, 20), sma(close, 100))"
    assert presets.render("fk_alti", [8.5]) == "fk() > 0 and fk() < 8.5"
    assert presets.render("gunluk_artis", [3]) == "change(close) / shift(close, 1) > 3 / 100"


@pytest.mark.parametrize("values", [[0], [-5], [100000], ["abc"], []])
def test_render_rejects_bad_numbers(values):
    with pytest.raises(ValueError):
        presets.render("fiyat_sma_ustu", values)


def test_render_rejects_unknown_id():
    with pytest.raises(ValueError):
        presets.render("yok", [])


def test_fundamental_presets_mention_ratios_so_data_is_fetched():
    group = next(g for g in presets.catalog() if g["name"] == "Temel rasyolar")
    for item in group["items"]:
        formula = presets.render(item["id"], [p["default"] for p in item["params"]])
        assert fundamentals_pit.mentions(formula), item["id"]


def test_presets_api(tmp_path):
    client = TestClient(create_app(source=lambda *a: pd.DataFrame(), store_root=tmp_path / "depo"))
    data = client.get("/api/scan/presets").json()
    assert [g["name"] for g in data["groups"] if g["advanced"]] == ["Ortalamalar", "Göstergeler", "Temel rasyolar", "Fiyat ve hacim",
                                                                    "Topluluk taramaları"]
    item = data["groups"][0]["items"][0]
    assert set(item) == {"id", "label", "hint", "term", "formula", "params", "note"}  # G-600: not (kaynak), G-2010: açıklama, teknik ad
    assert set(item["params"][0]) == {"name", "default", "min", "max", "step"}
