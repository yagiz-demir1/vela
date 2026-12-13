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
