"""G-2124: sonradan düzeltilen veriyle üretilmiş kayıt etiketlenir; kaydın kendisi, deneme sayısı ve rakamlar değişmez."""

import json
import sqlite3
from contextlib import closing

import pytest
from fastapi.testclient import TestClient

from vela.research import store
from vela.results import history, validity
from vela.results.db import count_trials
from vela.ui import watchlists
from vela.web.app import create_app

OLD = "2026-12-20T10:00:00+00:00"
STAMP = {"data_version": "2027-01-04 0a1b2c3d", "app_version": "abc1234 2027-01-04"}


def entry(target, code="# kod", start="2015-01-02", end="2024-11-28", created_at=OLD, **extra):
    return {"kind": "tek", "strategy": "S", "target": target, "period": "gelistirme", "cost_bps": 10, "assumptions": {}, "params": {},
            "metrics": {"total_return": 0.5, "sharpe": 1.2, "max_drawdown": -0.15, "trades": 12},
            "benchmark": {"total_return": 0.25, "sharpe": 0.7, "max_drawdown": -0.3},
            "stats": None, "start": start, "end": end, "code": code, "created_at": created_at, **extra}


@pytest.fixture
def db(tmp_path):
    return str(tmp_path / "sonuc.sqlite")


@pytest.fixture
def client(db, tmp_path):
    return TestClient(create_app(store_root=tmp_path / "depo", results_db=db), base_url="http://127.0.0.1:8000")


USD = {"assumptions": {"currency": "USD"}}
SIZED = {"assumptions": {"risk": {"vol_target_pct": 15}}}
RULES = [  # (neden, etiketlenen kayıt, aynı kuralın dışında kalan kayıt)
    (validity.FX, entry("EURUSD=X"), entry("EURUSD=X", created_at="2027-01-01T04:00:00+00:00")),
    (validity.FX, entry("SAP.DE", **USD), entry("AAPL", **USD)),
    (validity.BIST, entry("AKBNK.IS"), entry("AKBNK.IS", end="2022-12-30")),
    (validity.BIST, entry("BIST30", kind="capraz"), entry("SAP.DE")),
    (validity.MACRO, entry("AAPL", code="g.buyume_us()"), entry("AAPL", code="# g.buyume_us()\nx = 'enflasyon_us'")),
    (validity.REBALANCING, entry("ABD", kind="toplu", detail={"rows": [{"symbol": "AAPL"}, {"symbol": "KO"}]}),
     entry("ABD", kind="capraz", detail={"rows": [{"symbol": "AAPL"}, {"symbol": "KO"}]})),
    (validity.REBALANCING, entry("ABD", kind="toplu", detail={"rows": [{"symbol": "AAPL"}, {"symbol": "KO"}]}),
     {**entry("ABD", kind="toplu", detail={"rows": [{"symbol": "AAPL"}, {"symbol": "KO"}]}), "cost_bps": 0}),
    (validity.REBALANCING, {**entry("ABD", kind="toplu", detail={"rows": [{"symbol": "AAPL"}, {"symbol": "KO"}]}),
                            "cost_bps": 0, "assumptions": {"costs": "market"}}, entry("AAPL")),
    (validity.PARTIAL, entry("AAPL", **SIZED), entry("AAPL", assumptions={"risk": {"stop_pct": 5}})),
    (validity.PARTIAL, entry("ABD", kind="capraz", detail={"rows": [{"symbol": "AAPL"}, {"symbol": "KO"}]}, **SIZED),
     {**entry("AAPL", **SIZED), "cost_bps": 0}),
    (validity.MACRO, entry("AAPL", code="return g.enflasyon_us() < 3, None"), entry("AAPL", code="return g.enflasyon_tr() < 3, None")),
]


@pytest.mark.parametrize("reason, touched, untouched", RULES)
def test_each_rule_labels_only_what_the_correction_touches(client, db, reason, touched, untouched):
    first, second = history.record_result(db, touched), history.record_result(db, untouched)
    rows = {row["id"]: row for row in client.get("/api/history").json()}
    assert rows[first]["validity"] == {"state": "eski", "reasons": [reason]}
    assert rows[second]["validity"] == {"state": "bilinmiyor", "reasons": []}  # damgası yok, bilinen düzeltme de yok
    assert client.get(f"/api/history/{first}").json()["validity"] == rows[first]["validity"]


def test_partial_position_measured_by_the_last_release_before_the_fix_is_labelled(client, db):
    """G-2249: 9d93054 sürümü damga yazıyordu, ama tek sembolde kısmi pozisyonun dengelenmesini maliyetsiz sayıyordu."""
    before, after = ({"data_version": STAMP["data_version"], "app_version": version} for version in ("9d93054 2027-01-01", "abc1234 2027-01-04"))
    source = {**before, "app_version": "e57c595 2027-01-01"}  # kaynak koddan çalışan program
    numbers = [history.record_result(db, row) for row in (entry("AAPL", **SIZED, **before), entry("AAPL", **SIZED, **after), entry("AAPL", **before), entry("AAPL", **SIZED, **source),
                                                       entry("ABD", kind="toplu", detail={"rows": [{"symbol": "AAPL"}, {"symbol": "KO"}]}, **SIZED, **before))]
    labelled = {"state": "eski", "reasons": [validity.PARTIAL]}
    rows = {row["id"]: row.get("validity") for row in client.get("/api/history").json()}
    assert [rows[number] for number in numbers] == [labelled, None, None, labelled, labelled]


OPENS = {"execution": "next_open", "cash": "rate"}
WEEKLY = {"assumptions": {"timeframe": "1w"}}
RUIN = {"kind": "capraz", "detail": {"rows": [{"symbol": "AAPL", "total_return": -1.0}, {"symbol": "KO", "total_return": 0.2}]}}
CALM = {"kind": "capraz", "detail": {"rows": [{"symbol": "AAPL", "total_return": -0.9}, {"symbol": "KO", "total_return": 0.2}]}}
CALCULATED = [  # G-2271: (neden, etiketlenen, aynı kuralın dışında kalan, düzeltmeyi içeren ilk ana dal kaydı)
    (validity.RUINED, entry("ABD", **RUIN), entry("ABD", **CALM), "e57c595"),
    (validity.LAYERED, entry("AAPL", code="return [spot(f.close > 1)]"), {**entry("AAPL", code="return [spot(f.close > 1)]"), "cost_bps": 0}, "e57c595"),
    (validity.WINDOWS, entry("AAPL", code="return g.trend_sablonu() > 6, None", **WEEKLY), entry("AAPL", code="return g.trend_sablonu() > 6, None"), "abc1234"),
    (validity.WINDOWS, entry("AAPL", code="return g.haftalik.momentum_12_1() > 6, None"), entry("AAPL", code="return f.haftalik.close > g.momentum_12_1(), None"), "abc1234"),
    (validity.WINDOWS, entry("AAPL", code="return g.aylik.trend_sablonu() > 6, None"),
     entry("AAPL", code="return g.haftalik.momentum_12_1(100, 10) > g.momentum_12_1(), None"), "abc1234"),
]


def test_converted_result_at_the_next_open_with_interest_is_labelled():
    row = {**entry("AAPL", assumptions={**OPENS, "currency": "TRY"}), "data_version": STAMP["data_version"], "app_version": "9d93054 2027-01-01"}
    assert validity.label(row, ["AAPL"], True, ())["reasons"] == [validity.TURNS]
    assert validity.label(row, ["AAPL"], False, ()) is None
    for change in ({"execution": "close"}, {"cash": "none"}):
        assert validity.label({**row, "assumptions": {**row["assumptions"], **change}}, ["AAPL"], True, ()) is None
    assert validity.label({**row, "app_version": "abc1234 2027-01-02"}, ["AAPL"], True, ()) is None


def test_research_of_one_symbol_at_the_next_open_is_labelled():
    row = {**entry("AAPL", assumptions=OPENS, kind="atolye"), "data_version": STAMP["data_version"], "app_version": "9d93054 2027-01-01"}
    assert validity.label(row, ["AAPL"], False, ())["reasons"] == [validity.OPENING]
    assert validity.label(row, ["AAPL", "KO"], False, ()) is None and validity.label({**row, "kind": "tek"}, ["AAPL"], False, ()) is None
    assert validity.label({**row, "app_version": "abc1234 2027-01-02"}, ["AAPL"], False, ()) is None


STEPPED = ('@strateji(ad="A", zaman="acilis")\ndef k(f, g, p):\n    return f.close > 1, None', "return f.close > 1, None, emir(stop=5)", "return [spot(f.close > 1)]")


@pytest.mark.parametrize("kind, currency, reason", [("tek", "TRY", validity.TURNS), ("atolye", "local", validity.OPENING)])
def test_results_measured_in_steps_of_the_day_are_not_labelled(kind, currency, reason):
    """Koddaki işlem zamanı, emir ve katman kendi adımlarında ölçülür: seçilen "ertesi açılış" hesabından geçmez."""
    def found(code="", **assumed):
        row = {**entry("AAPL", assumptions={**OPENS, "currency": currency, **assumed}, kind=kind), "data_version": STAMP["data_version"], "app_version": "9d93054 2027-01-01"}
        row["cost_bps"] = 0
        label = validity.label(row, ["AAPL"], currency != "local", validity.code_reasons(code))
        return label and label["reasons"]
    plain = '@strateji(ad="A", zaman="kapanis")\ndef k(f, g, p):\n    return f.close > 1, None  # emir'
    assert found(plain) == found(plain, risk={"stop_pct": 5, "stop_fill": "close"}) == found(plain, timeframe="1w") == [reason]
    assert [found(code) for code in STEPPED] == [None] * 3
    assert found(plain, risk={"take_pct": 5}) is found(plain, risk={"stop_pct": 5, "stop_fill": "intraday"}) is None
    assert found(plain, timeframe="1h") == ([reason] if kind == "tek" else None)  # saatlik tek test de ertesi mumun açılışındadır


@pytest.mark.parametrize("code, stepped", [
    ("unused = emir(stop=5)\nreturn f.close > 1, None", False), ("spot = f.close\nreturn spot > 1, None", False),
    ("config = dict(zaman='acilis')\nreturn f.close > 1, None", False), ("orders = emir(stop=5)\nreturn f.close > 1, None, orders", True),
    ("first = emir(stop=5)\nsecond = first\nreturn f.close > 1, None, second", True), ("return [vadeli(f.close > 1)]", True),
    ("make = vadeli\nreturn [make(f.close > 1)]", True),
    ("first = emir(stop=5)\nsecond = first\nsecond = f.close > 1\nreturn second, None", False),
    ("orders = None\nif p.n:\n    orders = emir(stop=5)\nelse:\n    orders = None\nreturn f.close > 1, None, orders", True),
    ("orders = emir(stop=5)\norders = orders if p.n else None\nreturn f.close > 1, None, orders", True),
    ("def orders_of():\n    return orders\norders = emir(stop=5)\nreturn f.close > 1, None, orders_of()", True),
    ("orders = result = None\nfor i in range(2):\n    result = orders\n    orders = emir(stop=5)\nreturn f.close > 1, None, result", True),
    ("orders = emir(stop=5)\norders = None\nreturn f.close > 1, None", False),
    ("first = emir(stop=5)\nsecond = None\nsecond = first\nreturn f.close > 1, None, second", True),
    # iç fonksiyon, kullanıldığı andaki adı okur; kendi parametresi ve komşusunun adı karışmaz; `if` gövdesi tekrarlanmaz
    ("orders = emir(stop=5)\norders = f.close < 1\ndef closing():\n    return orders\nreturn f.close > 1, closing()", False),
    ("def made():\n    return orders\norders = emir(stop=5)\nresult = made()\norders = None\nreturn f.close > 1, None, result", True),
    ("def closing(orders):\n    return orders\norders = emir(stop=5)\nreturn f.close > 1, closing(f.close < 1)", False),
    ("orders = f.close < 1\ndef closing():\n    def read():\n        return orders\n    return read()\n"
     "def unused():\n    orders = emir(stop=5)\n    return None\nreturn f.close > 1, closing()", False),
    ("def read():\n    return orders\ndef made():\n    return read()\norders = emir(stop=5)\nreturn f.close > 1, None, made()", True),
    ("orders = result = None\nif p.n:\n    result = orders\n    orders = emir(stop=5)\nreturn f.close > 1, f.close < 1 if result is None else result", False),
    ("orders = result = None\nif p.n:\n    orders = emir(stop=5)\nelse:\n    result = orders\nreturn f.close > 1, result", False)])
def test_only_orders_and_layers_in_use_count_as_steps(code, stepped):
    body = "@strateji(ad='A')\ndef k(f, g, p):\n    " + code.replace("\n", "\n    ")
    assert (validity.STEPPED in validity.code_reasons(body)) == stepped
    assert validity.LAYERED not in validity.code_reasons(body) or "vadeli" in code


@pytest.mark.parametrize("timing, stepped", [("'kapan' + 'is'", False), ("'kapanis'", False), ("'acilis'", True)])
def test_only_the_timing_written_on_the_strategy_counts(timing, stepped):
    assert (validity.STEPPED in validity.code_reasons(f"@strateji(ad='A', zaman={timing})\ndef k(f, g, p):\n    return f.close > 1, None")) == stepped


SHORT = '@strateji(ad="A", yon="kisa")\ndef k(f, g, p):\n    return f.close > 1, None'


def test_converted_short_result_with_interest_is_labelled(client, db):
    row = {**entry("AAPL", assumptions={"execution": "close", "cash": "rate", "currency": "TRY"}), **STAMP, "app_version": "c99f66d 2027-01-02", "code": SHORT}
    untouched = ({"code": SHORT.replace("kisa", "uzun")}, {"assumptions": {**row["assumptions"], "cash": "none"}},
                 {"assumptions": {**row["assumptions"], "currency": "local"}}, {"app_version": "abc1234 2027-01-03"},
                 {"target": "AKBNK.IS", "assumptions": {**row["assumptions"], "currency": "USD", "shorts": "market"}})  # BIST hissesinde açığa satış yapılmamıştı
    positional = {"code": SHORT.replace('ad="A", yon="kisa"', '"A", {}, "kisa"')}
    numbers = [history.record_result(db, {**row, **change}) for change in ({}, positional, *untouched)]
    rows = {item["id"]: item.get("validity") for item in client.get("/api/history").json()}
    assert [rows[number] and rows[number]["reasons"] for number in numbers] == [[validity.SHORTS]] * 2 + [*[None] * len(untouched)]


def test_history_list_knows_the_steps_of_the_code(client, db):
    row = {**entry("AAPL", assumptions={**OPENS, "currency": "TRY"}), **STAMP, "app_version": "9d93054 2027-01-01", "cost_bps": 0}
    numbers = [history.record_result(db, {**row, "code": code}) for code in ("return f.close > 1, None", *STEPPED)]
    rows = {row["id"]: row.get("validity") for row in client.get("/api/history").json()}
    assert [rows[number] and rows[number]["reasons"] for number in numbers] == [[validity.TURNS], None, None, None]


@pytest.mark.parametrize("reason, touched, untouched, fixed", CALCULATED)
def test_result_of_a_program_before_a_calculation_fix_is_labelled(client, db, reason, touched, untouched, fixed):
    released, later = ({"data_version": STAMP["data_version"], "app_version": f"{version} 2027-01-01"} for version in ("9d93054", fixed))
    numbers = [history.record_result(db, row) for row in (touched, {**touched, **released}, {**untouched, **released}, {**touched, **later})]
    rows = {row["id"]: row.get("validity") for row in client.get("/api/history").json()}
    labelled = {"state": "eski", "reasons": [reason]}
    assert [rows[number] for number in numbers] == [labelled, labelled, None, None]


@pytest.mark.parametrize("call, labelled", [
    ("g.momentum_12_1(long=100, short=10)", False), ("g.momentum_12_1(100, 10)", False), ("g.momentum_12_1()", True),
    ("g.momentum_12_1(long=100)", True), ("g.momentum_12_1(long=0, short=10)", True), ("g.momentum_12_1(p.uzun, 10)", True),
    ("g.momentum_12_1(100, 10) + g.momentum_12_1()", True), ("g.momentum_12_1(100, 10) + g.trend_sablonu()", True),
    ("g.momentum_12_1(long=100, price_source='open')", True), ("g.momentum_12_1(100, 10, price_source='open')", False)])
def test_momentum_with_both_lengths_written_was_always_right(call, labelled):
    assert (validity.WINDOWS in validity.code_reasons(f"def s(f, g, p):\n    return {call} > 0, None")) == labelled


def test_stamped_record_has_no_label_and_nothing_else_changes(client, db):
    touched = entry("AKBNK.IS", code="g.issizlik_tr()")
    first = history.record_result(db, touched)
    second = history.record_result(db, {**touched, **STAMP})
    final = history.record_result(db, {**touched, "period": "final"})
    trials = count_trials(db, "gelistirme")
    before = [history.get_result(db, number) for number in (first, second, final)]
    rows = {row["id"]: row for row in client.get("/api/history").json()}
    assert "validity" not in rows[second] and rows[second]["app_version"] == STAMP["app_version"]
    assert rows[first]["validity"]["reasons"] == rows[final]["validity"]["reasons"] == [validity.BIST, validity.MACRO]
    assert rows[first]["metrics"] == touched["metrics"]
    assert [history.get_result(db, number) for number in (first, second, final)] == before  # etiket dosyaya yazılmaz
    assert count_trials(db, "gelistirme") == trials


def test_workshop_trial_is_labelled_by_its_session(client, db):
    result = {"metrics": {"total_return": 0.1, "sharpe": 0.5, "trades": 7}, "benchmark": {"total_return": 0.1, "sharpe": 0.4},
              "first_date": "2015-01-02", "last_date": "2024-11-28"}
    for stamp in ({}, STAMP):
        session = store.create_session(db, "x", ["AAPL"], "AAPL", 1, 10.0, source="kendi", **stamp)
        store.add_candidate(db, session, "Y", "g.buyume_us()", result=json.loads(json.dumps(result)))
    stamped, old = client.get("/api/history").json()
    assert "validity" not in stamped and old["validity"] == {"state": "eski", "reasons": [validity.MACRO]}


@pytest.mark.parametrize("universe, name, currency, reasons", [
    (["XU100.IS"], "BIST100 endeksi (XU100.IS)", "USD", [validity.FX, validity.BIST]),
    (["XU100.IS"], "BIST100 endeksi (XU100.IS)", "TRY", [validity.BIST]),
    (["EURUSD=X", "USDTRY=X"], "Kur (2 sembol)", "local", [validity.FX, validity.REBALANCING]),
    (["AAPL", "MSFT", "KO", "SAP.DE"], "", "USD", [validity.FX, validity.REBALANCING]),
])
def test_workshop_trial_is_labelled_by_its_symbols_not_by_its_shown_name(client, db, universe, name, currency, reasons):
    result = {"metrics": {"total_return": 0.1, "sharpe": 0.5, "trades": 7}, "benchmark": {"total_return": 0.1, "sharpe": 0.4},
              "first_date": "2015-01-02", "last_date": "2024-11-28"}
    session = store.create_session(db, "x", universe, name, 1, 10.0, source="kendi", assumptions={"currency": currency})
    store.add_candidate(db, session, "Y", "kod", result=result)
    with closing(sqlite3.connect(db)) as conn:
        conn.execute("UPDATE research_candidates SET created_at = ?", (OLD,))
        conn.commit()
    row, = client.get("/api/history").json()
    assert row["validity"]["reasons"] == reasons and "symbols" not in row


def test_new_program_with_an_older_price_pack_still_has_the_wrong_currency_closes(client, db):
    older, changed = {**STAMP, "data_version": "2026-12-31 0a1b2c3d"}, {**STAMP, "data_version": "2026-12-31 0a1b2c3d → 2027-01-04 11112222"}
    arrived = {**STAMP, "data_version": "yok → 2026-12-31 0a1b2c3d"}
    wrong = [history.record_result(db, {**entry(target, **more), **stamp})
             for target, more, stamp in (("EURUSD=X", {}, older), ("SAP.DE", USD, older), ("EURUSD=X", {}, changed),
                                         ("EURUSD=X", {}, arrived))]
    right = [history.record_result(db, {**entry(target, code="g.reel_usd()", **more), **stamp})
             for target, more, stamp in (("AKBNK.IS", {}, older), ("AAPL", USD, older), ("EURUSD=X", {}, STAMP),
                                         )]
    unsure = history.record_result(db, {**entry("EURUSD=X"), **STAMP, "data_version": "yok"})
    rows = {row["id"]: row for row in client.get("/api/history").json()}
    assert [rows[number].get("validity") for number in wrong] == [{"state": "eski", "reasons": [validity.FX]}] * 4
    assert [rows[number].get("validity") for number in right] == [None] * 3
    assert rows[unsure]["validity"] == {"state": "bilinmiyor", "reasons": []}  # paket yok: diskteki eski kur okunmuş olabilir


def test_list_test_is_labelled_by_the_symbols_it_measured_not_by_the_list_today(client, db):
    watchlists.save_watchlist("Liste", ["AAPL"])
    rows = [{"symbol": "GARAN.IS"}, {"symbol": "AAPL"}]
    measured = history.record_result(db, entry("Liste", kind="toplu", detail={"rows": rows}))
    single = history.record_result(db, entry("AAPL", detail={"rows": []}))
    found = {row["id"]: row["validity"] for row in client.get("/api/history").json()}
    assert found[measured] == {"state": "eski", "reasons": [validity.BIST, validity.REBALANCING]} and found[single]["reasons"] == []
    assert client.get(f"/api/history/{measured}").json()["validity"] == found[measured]


def test_database_without_workshop_tables_is_read(db):
    number = history.record_result(db, entry("AAPL", code="g.reel_usd()"))
    with closing(sqlite3.connect(db)) as conn:
        assert not conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'research_candidates'").fetchone()
    assert validity.code_users(db) == {number: {validity.MACRO}}


@pytest.mark.parametrize(("reasons", "old_currency", "again"), [
    ([validity.PARTIAL], False, False), ([validity.PARTIAL, validity.REBALANCING], False, False), ([validity.BIST, validity.PARTIAL], False, True),
    ([validity.FX], False, True), ([validity.FX], True, False), ([], False, False)])
def test_small_cost_correction_is_no_reason_to_try_a_template_again(reasons, old_currency, again):
    """G-2257: her yeniden ölçüm bir denemedir; yalnız dengeleme maliyeti düzelen şablon denenmiş sayılır."""
    assert validity.try_again({"state": "eski", "reasons": reasons}, old_currency) is again
    assert validity.try_again(None, old_currency) is False
