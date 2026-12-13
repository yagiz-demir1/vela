"""G-713 (13.12): toplu test, strateji karması ve faktör testinin ortak liste ve veri okuma adımı (`web.universe`)."""

import pandas as pd
import pytest
from fastapi import HTTPException

import vela.web.universe as universe_module
from vela.web.universe import read_frame, universe

LISTS = {"BIST30": ["AAA.IS", "BBB.IS"], "Benim": ["AAA.IS"], "Bos": []}


@pytest.fixture
def former(monkeypatch):
    calls = []
    monkeypatch.setattr(universe_module.membership, "load_events", lambda: calls.append(1) or "olaylar")
    monkeypatch.setattr(universe_module.membership, "former_members",
                        lambda index, events: ["ESKI.IS", "KATALOGDAYOK.IS", "BBB.IS"])
    monkeypatch.setattr(universe_module, "get_symbol",
                        lambda symbol: {} if symbol != "KATALOGDAYOK.IS" else (_ for _ in ()).throw(KeyError(symbol)))
    return calls


def test_index_list_adds_former_members_that_are_in_the_catalogue(former):
    members = universe("BIST30", LISTS)
    assert members.symbols == ["AAA.IS", "BBB.IS", "ESKI.IS"]
    assert (members.current, members.index, members.former, members.events) == ({"AAA.IS", "BBB.IS"}, "BIST30",
                                                                                ["ESKI.IS"], "olaylar")
    assert universe("BIST30", LISTS, events="hazir").events == "hazir" and len(former) == 1  # verilen olay yeniden okunmaz


def test_own_list_has_no_membership_rule(former):
    members = universe("Benim", LISTS)
    assert (members.symbols, members.index, members.events, members.former) == (["AAA.IS"], None, None, [])
    assert former == []


@pytest.mark.parametrize("name", ["Bos", "YokBoyle"])
def test_unknown_or_empty_list_is_400(name):
    with pytest.raises(HTTPException) as error:
        universe(name, LISTS)
    assert error.value.status_code == 400 and name in error.value.detail


def test_read_frame_reports_why_a_symbol_is_skipped():
    full = pd.DataFrame({"close": [1.0]})
    assert read_frame(lambda s: full, "A") == (full, None)
    frame, error = read_frame(lambda s: pd.DataFrame(), "A")
    assert frame.empty and error == "Veri yüklenemedi."

    def fails(symbol):
        raise HTTPException(502, "kaynak kapalı")

    assert read_frame(fails, "A") == (None, "Veri yüklenemedi: kaynak kapalı")


# ---------- G-716: veri okuma, geliştirme dönemi, hayatta kalma notu, ileriye bakma (üç test türü ortak) ----------

def _frame(first: str, last: str = "2025-12-31") -> pd.DataFrame:
    index = pd.bdate_range(first, last, name="date")
    return pd.DataFrame({"close": 1.0}, index=index)


def test_load_development_splits_failed_late_and_kept(monkeypatch):
    monkeypatch.setenv("VELA_HOLDOUT_START", "2024-01-01")
    noted = _frame("2020-01-01")
    noted.attrs["veri_uyarilari"] = ["birim kırılması düzeltildi"]
    data = {"A": noted, "B": _frame("2024-06-03"), "D": _frame("2021-01-01")}
    seen = []

    def read(symbol):
        if symbol == "C":
            raise ValueError("yok")
        return data[symbol]

    for workers in (1, 4):  # sıra ve sonuç paralel okumada da aynı
        loaded = universe_module.load_development(read, ["A", "B", "C", "D"], seen.append, "boş", workers=workers)
        assert list(loaded.frames) == ["A", "B", "D"] and list(loaded.development) == ["A", "D"]
        assert loaded.boundary == pd.Timestamp("2024-01-01")
        assert loaded.development["A"].index[-1] < loaded.boundary
        assert loaded.failed == {"C": "Veri yüklenemedi: yok"}
        assert loaded.late == {"B": "Verisi 2024-06-03 tarihinde başlıyor; geliştirme dönemi 2024-01-01 tarihinde bitti."}
        assert loaded.warnings == {"A": ["birim kırılması düzeltildi"]}
    assert seen == [["A", "B", "C", "D"]] * 2  # eskimiş semboller önce birlikte indirilir
    with pytest.raises(HTTPException) as caught:
        universe_module.load_development(read, ["C"], seen.append, "Liste boş kaldı.")
    assert (caught.value.status_code, caught.value.detail) == (502, "Liste boş kaldı.")


def test_survivorship_text_counts_former_members_without_prices(monkeypatch):
    membership = universe_module.membership
    monkeypatch.setattr(membership, "survivorship_note", lambda index, since: None)
    monkeypatch.setattr(membership, "former_members", lambda index, events, since: ["ESKI1", "ESKI2", "BUGUN"])
    monkeypatch.setattr(membership, "missing_former_note", lambda index, missing: f"{index}: {missing}")
    since = pd.Timestamp("2015-01-01")
    assert universe_module.survivorship_text("BIST30", since, None, {"ESKI1": 1}, {"BUGUN"}) == "BIST30: ['ESKI2']"
    monkeypatch.setattr(membership, "survivorship_note", lambda index, since: "geçmiş eksik")
    assert universe_module.survivorship_text("BIST30", since, None, {}, set()) == "geçmiş eksik"


@pytest.mark.parametrize("looked, found", [(None, False), ({}, False), ({"A": [], "B": []}, False),
                                           ({"A": [], "B": ["2020-01-02"]}, True), ([], False), (["2020-01-02"], True)])
def test_lookahead_found_reads_both_result_shapes(looked, found):
    assert universe_module.lookahead_found({"lookahead": looked}) is found


def test_multi_symbol_handlers_stay_short():
    """G-716: toplu test, karma ve faktör testi ortak adımları `web.universe` ve `web.portfolio_measure`'dan alır."""
    import ast
    from pathlib import Path

    web = Path(universe_module.__file__).parent
    limits = {"batch_api.py": ("strategy_batch", 130), "portfolio_api.py": ("portfolio_test", 225),
              "factor_api.py": ("strategy_factor", 175)}
    for name, (function, limit) in limits.items():
        tree = ast.parse((web / name).read_text(encoding="utf-8"))
        node = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == function)
        assert node.end_lineno - node.lineno + 1 <= limit, name
        assert "final_boundary" not in (web / name).read_text(encoding="utf-8")  # dönem sınırı tek yerden
