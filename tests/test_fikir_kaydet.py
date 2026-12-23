"""G-771: Strateji fikirlerinden aday adlandırılıp kaydedilir; keşif listesi kodla birlikte saklanır (çapraz test
o sembolleri sayıma katmaz)."""

import pytest
from fastapi.testclient import TestClient

from vela.ui.saved_strategies import (list_strategies, load_strategy, rename_strategy,
                                      save_strategy, strategy_name)
from tests.test_saved_strategies import BASE, CODE, OWN, POSITIONAL, client  # noqa: F401 (fixture)


def test_rename_changes_only_the_decorator_name():
    renamed = rename_strategy(CODE, 'Benim "fikrim" ş')
    assert strategy_name(renamed) == 'Benim "fikrim" ş'
    assert renamed.split("\n")[1:] == CODE.split("\n")[1:]
    assert strategy_name(rename_strategy(POSITIONAL, "Yeni ad")) == "Yeni ad"
    with pytest.raises(ValueError):
        rename_strategy(CODE, "   ")


def test_save_with_name_and_discovery_is_listed_with_its_symbols():
    code = "# Keşif listesi: BIST30 | THYAO.IS, ASELS.IS\n" + CODE  # js/research-saved.js biçimi
    saved = save_strategy(code, name="Ortalama fikri")
    assert saved == {"file": "ortalama-fikri", "name": "Ortalama fikri"}
    item = list_strategies()[0]
    assert item["discovery"] == ["THYAO.IS", "ASELS.IS"] and item["discovery_name"] == "BIST30"
    loaded = load_strategy("ortalama-fikri")
    assert loaded["discovery"] == ["THYAO.IS", "ASELS.IS"] and loaded["name"] == "Ortalama fikri"


def test_former_members_are_kept_apart_from_the_discovery_list():
    """G-1032: eski üyeler çapraz testte görülmüş sayılır; kâğıt işlem takibi bugünkü üyelerle kalır."""
    code = "# Keşif listesi: DAX40 | SAP.DE\n# Keşifteki eski üyeler: LHA.DE, TKA.DE\n" + CODE
    save_strategy(code, name="Eski üyeli")
    item = list_strategies()[0]
    assert item["discovery"] == ["SAP.DE"] and item["discovery_former"] == ["LHA.DE", "TKA.DE"]
    assert load_strategy("eski-uyeli")["discovery_former"] == ["LHA.DE", "TKA.DE"]


def test_strategy_without_header_has_no_discovery():
    save_strategy(CODE)
    item = list_strategies()[0]
    assert item["discovery"] == [] and item["discovery_name"] is None


def test_api_saves_with_a_new_name(client):  # noqa: F811
    response = client.post("/api/strategies", json={"code": CODE, "name": "Fikir 1"}, headers=OWN)
    assert response.status_code == 200 and response.json() == {"file": "fikir-1", "name": "Fikir 1"}
    assert client.post("/api/strategies", json={"code": CODE, "name": "Fikir 1"}, headers=OWN).status_code == 409
    assert client.post("/api/strategies", json={"code": CODE, "name": "!!!"}, headers=OWN).status_code == 400


def test_discovery_line_counts_only_at_the_top_and_rename_uses_the_real_name():
    save_strategy(CODE.replace("def o", "# Keşif listesi: deneme | THYAO.IS\ndef o"))
    assert list_strategies()[0]["discovery"] == []
    renamed = rename_strategy('@strateji("Gerçek ad", ad=" ")\ndef o(f, g, p):\n    return 1, 1\n', "Yeni")
    assert renamed.startswith("@strateji('Yeni', ad=\" \")")
