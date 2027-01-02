"""G-2321, G-2322: Takip: elle yazılan gerçek alımlar, bugünkü değer, kâr ve hedeften sapma."""

import json
from datetime import date

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from vela.data.corporate_actions import get_corporate_actions
from vela.data.deletions import deleted_keys
from vela.engine import holdings
from vela.sync import records
from vela.sync.records import RemoteRecord, apply_remote, pending_changes
from vela.ui import baskets, trades
from vela.web import backup
from vela.web.app import create_app
from vela.web.holdings_api import HoldingsRequest, holdings_view

DAYS = pd.bdate_range("2022-01-03", "2024-01-02")


def _flat(*steps):
    """(gün, fiyat) basamaklarından günlük kapanış."""
    return pd.DataFrame({"close": pd.Series(dict((pd.Timestamp(day), price) for day, price in steps)).reindex(DAYS).ffill()})


FRAMES = {"AAPL": _flat(("2022-01-03", 100.0), ("2023-01-03", 150.0)), "SXR8.DE": _flat(("2022-01-03", 50.0)),
          "VOD.L": _flat(("2022-01-03", 200.0)),
          "EURUSD=X": _flat(("2022-01-03", 1.25), ("2023-01-03", 1.0)), "GBPUSD=X": _flat(("2022-01-03", 1.2))}


def _buy(day, symbol, units, price, side="al", fee=0.0):
    return trades.save_trade({"tarih": day, "sembol": symbol, "yon": side, "adet": units, "fiyat": price, "masraf": fee})


def _view(events=None, frames=FRAMES, **body):
    return holdings_view(HoldingsRequest(**body), frames.__getitem__, lambda symbol: (events or {}).get(symbol, []), date(2024, 1, 3))


def _row(view, symbol):
    return next(row for row in view["varliklar"] if row["sembol"] == symbol)


def test_profit_uses_the_exchange_rate_of_each_day():
    _buy("2022-06-01", "AAPL", 10, 100, fee=5)
    _buy("2023-06-01", "AAPL", 4, 150, "sat", fee=6)
    found = _view()
    row = _row(found, "AAPL")
    # Alım 1.005 $ / 1,25 = 804 €; satış 594 $ / 1 = 594 €; kalan 6 × 150 $ / 1 = 900 €
    assert (row["alim"], row["satis"], row["deger"]) == pytest.approx((804, 594, 900))
    assert found["toplam"]["kazanc"] == pytest.approx(900 + 594 - 804) and found["toplam"]["oran"] == pytest.approx(690 / 804)
    assert _view(para="USD")["toplam"]["kazanc"] == pytest.approx(900 + 594 - 1005)


def test_split_multiplies_units_bought_before_it_and_not_on_its_day():
    splits = {"AAPL": [{"date": "2023-01-03", "type": "bolunme", "ratio": 4.0}]}
    _buy("2022-06-01", "AAPL", 10, 400)
    _buy("2023-01-03", "AAPL", 1, 150)
    row = _row(_view(splits), "AAPL")
    assert row["adet"] == 41 and row["notlar"] == []  # 400 $ bölünmeden önceki fiyat: bugünkü 100 $


def test_dividend_counts_only_units_held_before_its_day():
    _buy("2022-06-01", "SXR8.DE", 10, 50)
    _buy("2022-09-01", "SXR8.DE", 5, 50)
    _buy("2023-03-01", "SXR8.DE", 15, 50, "sat")
    events = {"SXR8.DE": [{"date": day, "type": "temettu", "amount": 2.0} for day in ("2022-06-01", "2022-09-01", "2023-06-01")]
              + [{"date": "2022-12-01", "type": "temettu", "amount": 900.0, "suspect": True}]}
    row = _row(_view(events), "SXR8.DE")
    assert row["temettu"] == pytest.approx(20) and row["kazanc"] == pytest.approx(20) and row["adet"] == 0
    assert row["notlar"] == ["temettu"]  # kaynağın hatalı görünen temettüsü sayılmadı, ekranda yazar


def test_london_price_is_read_in_pence():
    _buy("2022-06-01", "VOD.L", 100, 200)
    assert _row(_view(para="USD"), "VOD.L")["deger"] == pytest.approx(100 * 2 * 1.2)


def test_yearly_return_is_the_rate_of_an_account_with_withdrawals():
    flows = [("2020-01-01", 1000.0), ("2021-01-01", 500.0), ("2022-01-01", -400.0)]
    years = [holdings.years_between(day, "2024-01-01") for day, _ in flows]
    for rate in (-0.3, 0.0, 0.08, 0.9):
        final = sum(money * (1 + rate) ** left for (_, money), left in zip(flows, years))
        assert holdings.yearly_return(flows, final, "2024-01-01") == pytest.approx(rate, abs=1e-6)
    assert holdings.yearly_return(flows, 1200, "2020-10-01") is None  # bir yıldan kısa
    # Para girip çıkıp yeniden girdi: denklemi iki oran da sağlıyor, hiçbiri yazılmaz
    assert holdings.yearly_return([("2020-01-01", 100.0), ("2021-01-01", -230.0), ("2022-01-01", 132.0)], 0, "2022-01-01") is None


def test_new_money_goes_only_to_the_ones_below_target():
    values, targets = pd.Series({"a": 700.0, "b": 200.0, "c": 100.0}), pd.Series({"a": 0.5, "b": 0.3, "c": 0.2})
    found = holdings.new_money(values, targets, 100)
    assert found["a"] == 0 and found.sum() == pytest.approx(100) and found["b"] == pytest.approx(100 * 130 / 250)
    exact = holdings.new_money(values, targets, 1000)  # para yeterse tam hedefe gelinir
    assert ((values + exact) / 2000).tolist() == pytest.approx(targets.tolist())


def test_target_basket_shows_missing_and_extra_assets():
    baskets.save_basket("Dengeli", "kendi", [{"sembol": "SXR8.DE", "pay": 60}, {"sembol": "MSFT", "pay": 40}])
    _buy("2022-06-01", "AAPL", 1, 100)
    _buy("2022-06-01", "SXR8.DE", 7, 50)
    found = _view(sepet="Dengeli", yeni_para=100)
    shares = {row["sembol"]: (row["pay"], row["hedef"]) for row in found["varliklar"]}
    assert shares == {"AAPL": (pytest.approx(0.3), 0), "SXR8.DE": (pytest.approx(0.7), 0.6), "MSFT": (0, 0.4)}
    assert _row(found, "MSFT")["yeni"] == pytest.approx(100 * 240 / 250) and _row(found, "AAPL")["fark"] == pytest.approx(0.3)
    frames = {**FRAMES, "MSFT": FRAMES["AAPL"]}
    wanted = _row(_view(frames=frames, sepet="Dengeli", yeni_para=100), "MSFT")
    assert (wanted["adet"], wanted["birim_deger"], wanted["kazanc"]) == (0, pytest.approx(150), 0)  # kaç adet edeceği yazılsın
    assert [(row["sembol"], row["hedef"]) for row in _view(sepet="Yok")["varliklar"]] == [("AAPL", None), ("SXR8.DE", None)]


def test_unreadable_price_is_named_and_stops_the_shares():
    baskets.save_basket("Dengeli", "esit", [{"sembol": "AAPL", "pay": 0}, {"sembol": "MSFT", "pay": 0}])
    _buy("2022-06-01", "AAPL", 1, 100)
    _buy("2022-06-01", "MSFT", 1, 100)
    found = _view(sepet="Dengeli", yeni_para=100)
    assert [row["sembol"] for row in found["okunamayan"]] == ["MSFT"] and found["toplam"]["yillik"] is None
    assert [(row["pay"], row["yeni"]) for row in found["varliklar"]] == [(None, None)]


def test_strange_situations_are_marked_on_the_row():
    _buy("2022-06-01", "AAPL", 1, 1000)  # o günkü kapanış 100
    _buy("2022-06-01", "SXR8.DE", 1, 50)
    _buy("2022-07-01", "SXR8.DE", 2, 50, "sat")
    old = {**FRAMES, "VOD.L": FRAMES["VOD.L"].iloc[:-60]}
    _buy("2022-06-01", "VOD.L", 1, 200)

    def events(symbol):
        if symbol == "VOD.L":
            raise ConnectionError("kaynak yok")
        return []

    found = holdings_view(HoldingsRequest(), old.__getitem__, events, date(2024, 1, 3))
    assert {row["sembol"]: row["notlar"] for row in found["varliklar"]} == {"AAPL": ["fiyat"], "SXR8.DE": ["eksi"], "VOD.L": ["olay", "bayat"]}
    assert _row(found, "SXR8.DE")["deger"] == 0


def test_single_old_price_is_marked_by_todays_date():
    _buy("2022-06-01", "AAPL", 1, 100)
    found = holdings_view(HoldingsRequest(), FRAMES.__getitem__, lambda symbol: [], date(2024, 2, 1))
    assert _row(found, "AAPL")["notlar"] == ["bayat"]  # kıyaslanacak daha yeni varlık yok


def test_value_and_price_check_use_the_traded_price_not_the_dividend_adjusted_one():
    adjusted = _flat(("2022-01-03", 30.0), ("2024-01-02", 90.0))  # eski gün temettülerle 100 → 30'a düşmüş; yarınki temettü 10
    frames = {**FRAMES, "AAPL": adjusted.assign(raw_close=_flat(("2022-01-03", 100.0))["close"])}
    _buy("2022-06-01", "AAPL", 1, 100)
    row = _row(_view(frames=frames, para="USD"), "AAPL")
    assert row["fiyat"] == 100 and row["kazanc"] == 0 and row["notlar"] == []
    split = {"AAPL": [{"date": "2024-01-03", "type": "bolunme", "ratio": 2.0}]}  # son kapanıştan sonra
    row = _row(_view(split, frames, para="USD"), "AAPL")
    assert (row["adet"], row["fiyat"], row["deger"]) == (2, 50, 100)
    _buy("2024-01-03", "AAPL", 1, 25)  # 4:1 bölünme günü, o günün kapanışı yokken
    split["AAPL"][0]["ratio"] = 4.0
    assert _row(_view(split, frames, para="USD"), "AAPL")["notlar"] == []


def test_price_of_a_target_not_bought_yet_is_on_todays_split_scale():
    baskets.save_basket("B", "kendi", [{"sembol": "AAPL", "pay": 50}, {"sembol": "SXR8.DE", "pay": 50}])
    _buy("2022-06-01", "SXR8.DE", 1, 50)
    frames = {**FRAMES, "AAPL": _flat(("2022-01-03", 25.0)).assign(raw_close=100.0)}  # son kapanıştan sonra 4:1 bölünme
    assert _row(_view(frames=frames, sepet="B", para="USD"), "AAPL")["birim_deger"] == 25


def test_empty_answer_of_the_source_is_not_stored_as_no_events(tmp_path):
    answers = [pd.DataFrame(), pd.DataFrame({"Close": [1.0], "Dividends": [0.0], "Stock Splits": [2.0]}, index=pd.DatetimeIndex(["2023-01-03"]))]

    def source(symbol):
        return {"history": answers.pop(0), "earnings": None}

    first = get_corporate_actions("AAPL", source=source, cache_dir=tmp_path / "olaylar")
    assert first["complete"] is False and not (tmp_path / "olaylar").exists()
    second = get_corporate_actions("AAPL", source=source, cache_dir=tmp_path / "olaylar")
    assert [event["type"] for event in second["events"]] == ["bolunme"] and "complete" not in second


@pytest.mark.parametrize(("change", "message"), [
    ({"tarih": "2999-01-01"}, "bugünden sonra"), ({"tarih": "01.02.2024"}, "Geçerli bir tarih"), ({"tarih": "20240102"}, "Geçerli bir tarih"),
    ({"sembol": "^GSPC"}, "hisse ya da fon"), ({"yon": "tut"}, "yön"), ({"adet": 0}, "Adet"), ({"fiyat": -1}, "Fiyat"),
    ({"adet": float("nan")}, "Adet"), ({"masraf": -1}, "Masraf")])
def test_wrong_trades_are_refused_with_the_reason(change, message):
    with pytest.raises(ValueError, match=message):
        trades.save_trade({"tarih": "2024-01-02", "sembol": "AAPL", "yon": "al", "adet": 1, "fiyat": 1, "masraf": 0, **change})
    assert not trades.trades_path().exists()


def test_routes_add_change_delete_and_refuse_selling_too_much(tmp_path):
    splits = pd.DataFrame({"Close": [1.0], "Dividends": [0.0], "Stock Splits": [2.0]}, index=pd.DatetimeIndex(["2023-01-03"]))
    client = TestClient(create_app(store_root=tmp_path, results_db=str(tmp_path / "s.sqlite"),
                                   events_source=lambda symbol: {"history": splits, "earnings": None}), base_url="http://localhost")
    row = {"tarih": "2022-06-01", "sembol": "AAPL", "adet": 10, "fiyat": 100}
    key = client.post("/api/trades", json=row).json()["kimlik"]
    sell = {**row, "tarih": "2023-06-01", "yon": "sat", "adet": 20}  # bölünmeden sonra elde 20 var
    assert client.post("/api/trades", json={**sell, "adet": 21}).json()["detail"] == "01.06.2023 günü elde bu kadar AAPL yok."
    assert client.post("/api/trades", json=sell).status_code == 200
    assert client.put(f"/api/trades/{key}", json={**row, "adet": 11}).status_code == 200
    assert trades.load_trades()[key]["adet"] == 11
    assert client.delete(f"/api/trades/{key}").status_code == 200 and client.delete(f"/api/trades/{key}").status_code == 404
    assert client.put(f"/api/trades/{key}", json=row).status_code == 404
    assert client.post("/api/trades", json=row, headers={"origin": "http://kotu.example"}).status_code == 403


def test_price_of_a_sale_can_be_corrected_after_its_purchase_was_deleted(tmp_path):
    history = pd.DataFrame({"Close": [1.0]}, index=pd.DatetimeIndex(["2023-01-03"]))
    client = TestClient(create_app(store_root=tmp_path, results_db=str(tmp_path / "s.sqlite"),
                                   events_source=lambda symbol: {"history": history, "earnings": None}), base_url="http://localhost")
    bought = _buy("2022-06-01", "AAPL", 5, 100)
    sale = {"tarih": "2023-06-01", "sembol": "AAPL", "yon": "sat", "adet": 5, "fiyat": 100}
    key = client.post("/api/trades", json=sale).json()["kimlik"]
    trades.delete_trade(bought)
    assert client.put(f"/api/trades/{key}", json={**sale, "fiyat": 110}).status_code == 200
    assert client.put(f"/api/trades/{key}", json={**sale, "adet": 6}).status_code == 400


def test_broken_synced_records_do_not_stop_the_page_or_new_records():
    good = {"tarih": "2022-06-01", "sembol": "AAPL", "yon": "al", "adet": 1, "fiyat": 1, "masraf": 0}
    for value in (10**309, float("inf"), float("nan")):
        with pytest.raises(ValueError, match="Geçersiz"):
            trades.check_synced("k", {**good, "adet": value})
    trades.trades_path().parent.mkdir(parents=True, exist_ok=True)
    trades.trades_path().write_text(json.dumps({"bozuk": {**good, "sembol": "\ud83d"}}), encoding="utf-8")
    key = trades.save_trade(good)
    assert key in trades.load_trades() and trades.delete_trade(key)


def test_sale_check_sees_the_records_written_meanwhile():
    _buy("2022-06-01", "AAPL", 10, 100)
    seen = []
    with pytest.raises(ValueError, match="çok"):
        def refuse(stored):
            assert trades.LOCK.locked()  # denetim ve yazma arasına başka kayıt giremez
            seen.extend(stored)
            raise ValueError("çok")
        trades.save_trade({"tarih": "2022-07-01", "sembol": "AAPL", "yon": "sat", "adet": 6, "fiyat": 1, "masraf": 0}, None, refuse)
    assert len(seen) == 1 and len(trades.load_trades()) == 1


def test_trades_are_synced_backed_up_and_broken_ones_stay_in_the_file():
    key = _buy("2022-06-01", "AAPL", 1, 100)
    assert [(change.kind, change.key) for change in pending_changes().changes if change.kind == "alim"] == [("alim", key)]
    other = {"tarih": "2023-01-02", "sembol": "YENI.X", "yon": "al", "adet": 2, "fiyat": 3, "masraf": 0}
    apply_remote([RemoteRecord("alim", "uzak", other, False, 1), RemoteRecord("alim", "bozuk", {"adet": 1}, False, 2)])
    assert trades.load_trades()["uzak"] == other and "bozuk" not in trades.load_trades()
    assert records.label("alim", key) == "2022-06-01 AAPL al 1"
    path = trades.trades_path()
    path.write_text(json.dumps({**json.loads(path.read_text(encoding="utf-8")), "elle": {"adet": "çok"}}), encoding="utf-8")
    assert trades.delete_trade(key) and "elle" in json.loads(path.read_text(encoding="utf-8")) and key in deleted_keys("alim")
    assert "alimlar.json" in backup.ITEMS
