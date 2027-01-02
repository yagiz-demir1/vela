"""G-2310: Uzun Vade sepetleri: kayıt dosyası, API, eşitleme ve yedek."""

import json

import pytest
from fastapi.testclient import TestClient

from vela.data.deletions import deleted_keys
from vela.sync import records
from vela.sync.records import RemoteRecord, apply_remote, pending_changes
from vela.ui import baskets
from vela.web import backup
from vela.web.app import create_app

OWN = [{"sembol": "AAPL", "pay": 60}, {"sembol": "MSFT", "pay": 40}]


def saved() -> dict:
    return json.loads(baskets.baskets_path().read_text(encoding="utf-8"))


def test_saved_basket_is_read_back_in_order():
    baskets.save_basket("Dengeli", "kendi", OWN)
    assert baskets.load_baskets() == {"Dengeli": {"yontem": "kendi", "varliklar": OWN}}


def test_equal_method_splits_the_money_whatever_was_typed():
    three = [{"sembol": symbol, "pay": 90} for symbol in ("AAPL", "MSFT", "SPY")]
    basket = baskets.save_basket("Eşit", "esit", three)
    assert [row["pay"] for row in basket["varliklar"]] == [33.3333] * 3


@pytest.mark.parametrize(("name", "method", "assets", "message"), [
    (" ", "kendi", OWN, "adı boş"),
    ("a/b", "kendi", OWN, '"/"'),
    ("..", "kendi", OWN, "yalnız nokta"),
    ("x" * 41, "kendi", OWN, "40 karakter"),
    ("Sepet", "karma", OWN, "yöntem"),
    ("Sepet", "kendi", [], "en az bir"),
    ("Sepet", "kendi", [*OWN, {"sembol": "AAPL", "pay": 0}], "iki kez"),
    ("Sepet", "kendi", [{"sembol": "AAPL", "pay": 70}, {"sembol": "MSFT", "pay": 40}], "%110"),
    ("Sepet", "kendi", [{"sembol": "AAPL", "pay": 120}, {"sembol": "MSFT", "pay": -20}], "0 ile 100"),
    ("Sepet", "kendi", [{"sembol": "AAPL", "pay": float("nan")}], "0 ile 100"),
    ("Sepet", "kendi", [{"sembol": "YOK.XX", "pay": 100}], "YOK.XX"),
    ("Sepet", "kendi", [{"sembol": "^GSPC", "pay": 100}], "hisse ya da fon"),
])
def test_wrong_basket_is_refused_and_nothing_is_written(name, method, assets, message):
    with pytest.raises(ValueError, match=message):
        baskets.save_basket(name, method, assets)
    assert not baskets.baskets_path().exists()


def test_new_basket_does_not_overwrite_one_with_the_same_name():
    baskets.save_basket("Dengeli", "kendi", OWN)
    with pytest.raises(ValueError, match="Bu adla bir sepet var"):
        baskets.save_basket("dengeli", "esit", OWN)
    assert saved()["Dengeli"]["yontem"] == "kendi"


def test_rename_keeps_the_place_and_marks_the_old_name_deleted():
    baskets.save_basket("Bir", "kendi", OWN)
    baskets.save_basket("İki", "kendi", OWN)
    baskets.save_basket("Yeni ad", "esit", OWN, old_name="Bir")
    assert list(saved()) == ["Yeni ad", "İki"]
    assert deleted_keys("sepet") == {"Bir"}


def test_asset_from_a_newer_version_stays_when_the_basket_is_edited():
    newer = {"yontem": "kendi", "varliklar": [{"sembol": "YENI.DE", "pay": 50}, {"sembol": "AAPL", "pay": 50}]}
    apply_remote([RemoteRecord("sepet", "Gelen", newer, False, 1)])
    changed = [{"sembol": "YENI.DE", "pay": 30}, {"sembol": "AAPL", "pay": 70}]
    assert baskets.save_basket("Gelen", "kendi", changed, old_name="Gelen")["varliklar"] == changed


def test_api_saves_lists_and_deletes(tmp_path):
    client = TestClient(create_app(store_root=tmp_path), base_url="http://127.0.0.1")
    answer = client.put("/api/baskets/Dengeli", json={"yontem": "kendi", "varliklar": OWN})
    assert answer.status_code == 200 and answer.json() == {"ad": "Dengeli", "yontem": "kendi", "varliklar": OWN}
    assert client.get("/api/baskets").json() == [answer.json()]
    wrong = client.put("/api/baskets/Bozuk", json={"yontem": "kendi", "varliklar": OWN[:1]})
    assert wrong.status_code == 400 and "%60" in wrong.json()["detail"]
    assert client.delete("/api/baskets/Dengeli").status_code == 200
    assert client.delete("/api/baskets/Dengeli").status_code == 404
    assert client.get("/api/baskets").json() == []


def test_change_and_deletion_reach_the_account():
    baskets.save_basket("Dengeli", "kendi", OWN)
    change = next(item for item in pending_changes().changes if item.kind == "sepet")
    assert (change.key, change.value["varliklar"], change.deleted) == ("Dengeli", OWN, False)
    records.mark_synced([(change, 1)])
    baskets.delete_basket("Dengeli")
    assert [(item.key, item.deleted) for item in pending_changes().changes if item.kind == "sepet"] == [("Dengeli", True)]


@pytest.mark.parametrize("value", [["AAPL"], {"yontem": "kendi"}, {"yontem": 1, "varliklar": []},
                                   {"yontem": "kendi", "varliklar": [{"sembol": "AAPL", "pay": "çok"}]}])
def test_broken_remote_basket_waits_and_is_not_written(value):
    result = apply_remote([RemoteRecord("sepet", "Bozuk", value, False, 1)])
    assert result["bekleyen"] == [("sepet", "Bozuk")] and baskets.load_baskets() == {}


def test_broken_rows_in_the_file_are_not_shown():
    path = baskets.baskets_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"Bozuk": 3, "İyi": {"yontem": "kendi", "varliklar": OWN}}), encoding="utf-8")
    assert list(baskets.load_baskets()) == ["İyi"]


def test_baskets_are_in_the_backup():
    assert backup.ITEMS["sepetler.json"][:2] == ("dosya", "VELA_SEPET_DOSYASI")


def test_a_basket_that_differs_only_in_letter_case_can_still_be_edited():
    """İki bilgisayarda ayrı açılıp eşitlenmiş sepetler."""
    baskets.baskets_path().write_text(json.dumps({name: {"yontem": "kendi", "varliklar": OWN} for name in ("Dengeli", "dengeli")}), encoding="utf-8")
    baskets.save_basket("dengeli", "esit", OWN, "dengeli")
    assert saved()["dengeli"]["yontem"] == "esit" and saved()["Dengeli"]["yontem"] == "kendi"
    with pytest.raises(ValueError, match="Bu adla"):
        baskets.save_basket("DENGELI", "kendi", OWN, "dengeli")
