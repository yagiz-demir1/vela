"""Tek sembolde strateji karşılaştırması: birkaç strateji ve al-tut aynı dönemde yan yana (07.12). Ağa çıkılmaz.

`POST /api/strategy/compare` her stratejiyi tek testle (`/api/strategy/test`) aynı yoldan geçirir; bu yüzden sayılar
tek testle birebir aynı olmalı. Al-tut'un Sharpe'ını geçemeyen strateji "elendi" olur.
"""

import pytest

from vela.web.compare_api import MAX_STRATEGIES, rank_rows, verdict
from test_assumptions_api import MA, OWN, make  # noqa: F401  (fikstür)

# Hiç pozisyon açmayan strateji: Sharpe'ı al-tut'u geçemez.
NEVER = '@strateji(ad="Hiç girme")\ndef h(f, g, p):\n    return f.close < 0, f.close > 0\n'
SLOW = '@strateji(ad="Ortalama üstü", parametreler={"n": 50})\ndef o(f, g, p):\n    return f.close > g.sma(p.n), f.close < g.sma(p.n)\n'
BROKEN = '@strateji(ad="Bozuk")\ndef b(f, g, p):\n    return olmayan_degisken, f.close > 0\n'


def compare(client, codes, symbol="GARAN.IS", headers=OWN, **extra):
    body = {"symbol": symbol, "strategies": [{"code": code} for code in codes], "cost_bps": 10,
            "period": "gelistirme", **extra}
    return client.post("/api/strategy/compare", json=body, headers=headers)


def single(client, code, symbol="GARAN.IS", **extra):
    body = {"symbol": symbol, "timeframe": "1d", "code": code, "cost_bps": 10, "period": "gelistirme", **extra}
    return client.post("/api/strategy/test", json=body, headers=OWN).json()


def test_each_row_matches_the_single_test_and_benchmark_is_shared(make):
    client = make()
    body = compare(client, [MA, SLOW]).json()
    assert body["symbol"] == "GARAN.IS" and body["period"] == "gelistirme"
    assert (body["start"], body["end"]) == ("2016-01-01", "2023-12-29")  # sahte verinin ilk ve son günü
    assert len(body["rows"]) == 2
    for code in (MA, SLOW):
        alone = single(client, code)
        row = next(row for row in body["rows"] if row["params"] == alone["params"])
        assert row["metrics"] == alone["metrics"]  # aynı yol: aynı sayı
        assert row["equity"] == alone["equity"]
        assert body["benchmark"] == alone["benchmark"]
        assert body["benchmark_equity"] == alone["benchmark_equity"]


def test_costs_assumptions_and_risk_reach_every_strategy(make):
    client = make()
    extra = {"cost_bps": 40, "assumptions": {"execution": "next_open"}, "risk": {"stop_pct": 3}}
    body = compare(client, [MA, SLOW], **extra).json()
    assert body["cost_bps"] == 40 and body["assumptions"]["execution"] == "next_open"
    for code, row in zip((MA, SLOW), sorted(body["rows"], key=lambda row: row["params"]["n"])):
        assert row["metrics"] == single(client, code, **extra)["metrics"]
        assert row["risk"]["stops"] >= 0


def test_strategy_below_buy_and_hold_is_eliminated(make):
    client = make()
    body = compare(client, [MA, NEVER]).json()
    never = next(row for row in body["rows"] if row["name"] == "Hiç girme")
    assert never["metrics"]["trades"] == 0
    assert never["verdict"] == "elendi"
    ma = next(row for row in body["rows"] if row["name"] == "Ortalama üstü")
    expected = "gecti" if ma["metrics"]["sharpe"] > body["benchmark"]["sharpe"] else "elendi"
    assert ma["verdict"] == expected
    assert body["passed"] == sum(row["verdict"] == "gecti" for row in body["rows"])


def test_verdict_rules():
    bench = {"sharpe": 0.5}
    assert verdict({"sharpe": 0.8}, bench, []) == "gecti"
    assert verdict({"sharpe": 0.5}, bench, []) == "elendi"  # eşit: geçemedi
    assert verdict({"sharpe": 0.2}, bench, []) == "elendi"
    assert verdict({"sharpe": None}, bench, []) == "elendi"  # hesaplanamayan Sharpe geçemez
    assert verdict({"sharpe": 0.8}, {"sharpe": None}, []) == "belirsiz"
    assert verdict({"sharpe": 2.0}, bench, ["2020-01-02"]) == "gecersiz"  # geleceğe bakan strateji


def test_rows_are_ranked_by_sharpe_and_errors_last():
    rows = [{"name": "a", "metrics": {"sharpe": 0.1}}, {"name": "hata", "error": "x"},
            {"name": "b", "metrics": {"sharpe": None}}, {"name": "c", "metrics": {"sharpe": 0.9}}]
    assert [row["name"] for row in rank_rows(rows)] == ["c", "a", "b", "hata"]


def test_broken_strategy_is_reported_and_others_still_run(make):
    client = make()
    response = compare(client, [MA, BROKEN])
    assert response.status_code == 200
    body = response.json()
    broken = body["rows"][-1]
    assert broken["verdict"] == "hata" and "olmayan_degisken" in broken["error"]
    assert body["rows"][0]["metrics"]["trades"] > 0


def test_all_broken_is_an_error(make):
    client = make()
    response = compare(client, [BROKEN, BROKEN])
    assert response.status_code == 400
    assert "olmayan_degisken" in response.json()["detail"]


def test_needs_two_to_max_strategies(make):
    client = make()
    assert compare(client, [MA]).status_code == 422
    assert compare(client, [MA] * (MAX_STRATEGIES + 1)).status_code == 422


def test_each_strategy_counts_as_a_trial(make):
    client = make()
    before = single(client, MA)["trials"]
    body = compare(client, [MA, SLOW, NEVER]).json()
    assert body["trials"] == before + 3


def test_only_own_page_can_compare(make):
    client = make()
    assert compare(client, [MA, SLOW], headers={"Origin": "https://kotu.example"}).status_code == 403


def test_unknown_symbol_and_period_are_refused(make):
    client = make()
    assert compare(client, [MA, SLOW], symbol="YOK.XX").status_code == 404
    assert compare(client, [MA, SLOW], period="baska").status_code == 400


def test_compare_warms_a_process_for_each_remaining_strategy_and_releases_them(make, monkeypatch):
    """G-246: her strateji ayrı süreçte çalışır; istek, kalan strateji sayısı kadar süreci önceden açtırır (ikinci
    ve sonraki stratejiler yeni sürecin yüklenmesini beklemesin) ve bitince kullanılmayanları kapatır."""
    from vela.strategies import sandbox

    calls, real = [], sandbox.prewarm
    monkeypatch.setattr(sandbox, "prewarm", lambda count: (calls.append(count), real(count))[1])
    client = make()
    assert compare(client, [MA, SLOW, NEVER]).status_code == 200
    assert calls == [3, 2, 1]
    assert sandbox._extra == []
    calls.clear()
    assert compare(client, [MA, SLOW], symbol="YOK.XX").status_code == 404  # yarıda kesilen istek de bırakır
    assert calls == [2] and sandbox._extra == []


def test_shared_header_does_not_take_the_time_of_one_strategy(make):
    """G-1365: gün içi strateji ilk sıradaysa da ortak başlık onun işlem zamanını bütün tabloya yazmaz."""
    gap = '@strateji(ad="Boşluk", zaman="gun_ici")\ndef k(f, g, p):\n    return f.open < f.dun.close\n'
    client = make()
    assert "execution_label" not in compare(client, [gap, MA]).json()["assumptions"]
    assert "execution_label" not in compare(client, [MA, gap]).json()["assumptions"]
    label = compare(client, [gap, gap.replace("<", ">")]).json()["assumptions"]["execution_label"]
    assert label == single(client, gap)["assumptions"]["execution_label"]
