"""G-1290 (7. hız turu, 10. parça, 3. bölüm): liste değerlendirmesi okunmayacak bölümleri hesaplamaz.

`evaluate_candidate` her çağrıda sonucun bütün bölümlerini hesaplıyordu. Toplu test `stats`, `windows` ve `cost`
bölümlerini okumaz; risk kuralı varken yaptığı kuralsız karşılaştırmadan sadece ölçüleri okur; azami düşüş sınırı
aşıldığında ilk değerlendirmeyi atıp yeniden yapıyordu. Atölye testinin öteki nakit varsayımıyla yaptığı karşılaştırma
hesabı `details`, `curves` ve `without_best` bölümlerini okumaz. `skip` ile bu bölümler hesaplanmaz ve sonuçta yer
almaz; toplu test portföyü bir kez, son pozisyonlarla değerlendirir.

Ölçülenler:

1. `skip` verilen sonuç, tam sonucun o bölümler çıkarılmış hâliyle bit bit aynı: uygulamanın yaptığı gerçek çağrılarla
   (düz liste, endeks üyeliği, açılışla işlem yapan strateji, gün içi emirli strateji, katmanlı strateji, sembol
   başına maliyet). Bölümlerin sırası sabittir.
2. Bilinmeyen bölüm adı reddedilir.
3. İş sayısı: atlanan bölümün işi yapılmaz (sembol kırılımı, iki kat maliyet koşuları, kayan pencereler, haftalık
   eğriler, en iyi işlemler raporu).
4. Uygulama üzerinden: toplu test (risk kuralıyla, kuralsız, emirli) ve atölye testi (düz, emirli, katmanlı) cevapları
   eski yolla aynı; toplu test kırılımı bir kez hesaplar (risk kuralıyla önce iki ya da üç), pencereleri ve iki kat
   maliyeti hiç; atölye testi kırılımı bir kez hesaplar (önce iki).
5. Yarım günlük adımlarla ölçülen stratejide ayrıntılar güne çevrilmiş kalır.
"""

import itertools
import struct

import pandas as pd
import pytest

from tests import test_layers_api, test_membership, test_orders_api, test_sessions
from tests.test_layers_api import HEDGED, PLAIN
from vela.research import evaluate
from vela.research.evaluate import SKIPPABLE, evaluate_candidate
from vela.strategies.python_strategy import compile_strategy
from vela.ui import watchlists
from vela.web import batch_api, portfolio_measure

OWN = test_membership.OWN
TREND = ('@strateji(ad="Ortalamanın üstü", parametreler={"gun": 20})\ndef t(f, g, p):\n'
         '    ortalama = f.close.rolling(p.gun).mean()\n    return f.close > ortalama, f.close < ortalama\n')
OPENING = ('@strateji(ad="Açılış", zaman="acilis", parametreler={})\ndef a(f, g, p):\n'
           '    return f.open > f.dun.close, f.open < f.dun.close\n')
ORDERS = test_orders_api.STOPPED  # koddaki emir(...): zarar kes ve kâr al gün içinde gerçekleşir
PART_ORDER = ["metrics", "without_best", "benchmark", "stats", "windows", "cost", "curves", "details", "first_date", "last_date"]
COUNTERS = ("history_id", "trials", "dsr_trials", "deflated_sharpe")  # deneme sayısına bağlı: her istekte değişir


@pytest.fixture
def index_client(tmp_path, monkeypatch):
    """Endeks listesi (üyelik geçmişiyle) olan uygulama: `tests.test_membership`in kurulumu."""
    return test_membership.client.__wrapped__(tmp_path, monkeypatch)


@pytest.fixture
def layer_client(tmp_path, monkeypatch):
    """Atölye testi çalıştıran uygulama: `tests.test_layers_api`nin kurulumu."""
    return test_layers_api.client.__wrapped__(tmp_path, monkeypatch)


@pytest.fixture
def order_client(tmp_path, monkeypatch):
    """Gün içi emirli stratejileri ölçen uygulama: `tests.test_orders_api`nin kurulumu ve iki hisselik listesi."""
    app = test_orders_api.client.__wrapped__(tmp_path, monkeypatch)
    watchlists.save_watchlist("İkili", ["AAPL", "MSFT"])
    return app


def exact(value):
    if isinstance(value, float):
        return ("float", struct.pack("<d", value))
    if isinstance(value, (list, tuple)):
        return [exact(item) for item in value]
    if isinstance(value, dict):
        return {key: exact(item) for key, item in value.items()}
    return (type(value).__name__, value)


def batch(client, code=TREND, universe="BIST30", **body) -> dict:
    response = client.post("/api/strategy/batch", json={"code": code, "universe": universe, "cost_bps": 10, **body}, headers=OWN)
    assert response.status_code == 200, response.text[:300]
    return {key: value for key, value in response.json().items() if key not in COUNTERS}


def workshop(client, **body) -> dict:
    result = test_layers_api.research(client, **body)["candidates"][0]["result"]
    assert result.get("error") is None, result
    return result


class Recorder:
    """Uygulamanın `evaluate_candidate` çağrılarını saklar (asıl işlev de çalışır)."""

    def __init__(self, monkeypatch, keep_skip: bool = True):
        self.calls: list[tuple[tuple, dict]] = []
        self.keep_skip = keep_skip
        for module in (batch_api, portfolio_measure):
            monkeypatch.setattr(module, "evaluate_candidate", self)

    def __call__(self, *args, **kwargs):
        self.calls.append((args, dict(kwargs)))
        if not self.keep_skip:
            kwargs.pop("skip", None)  # eski yol: her bölüm hesaplanır
        return evaluate_candidate(*args, **kwargs)


def work(run) -> dict[str, int]:
    """`run` çalışırken bölümlerin işi kaç kez yapıldı."""
    seen = dict.fromkeys(("symbol_breakdown", "run_portfolio", "walk_forward_splits", "weekly_points", "best_trades_report"), 0)
    with pytest.MonkeyPatch.context() as patch:
        for name in seen:
            real = getattr(evaluate, name)

            def counting(*args, _real=real, _name=name, **kwargs):
                seen[_name] += 1
                return _real(*args, **kwargs)

            patch.setattr(evaluate, name, counting)
        skews = []
        real_skew = pd.Series.skew
        patch.setattr(pd.Series, "skew", lambda self, *args, **kwargs: skews.append(1) or real_skew(self, *args, **kwargs))
        run()
    return {**seen, "skew": len(skews)}


# ---------- 1. Atlanan bölümler dışında sonuç aynı ----------

SUBSETS = [(), ("details",), ("stats", "windows", "cost", "details"), ("details", "curves", "without_best"),
           ("stats", "windows", "cost", "details", "curves", "without_best"), ("cost",), ("windows", "curves"), ("without_best", "stats")]


def app_calls(monkeypatch, index_client, layer_client, order_client) -> dict[str, tuple[tuple, dict]]:
    """Uygulamanın yaptığı gerçek değerlendirme çağrıları (ad → girdiler; `skip` çıkarılmış)."""
    recorder = Recorder(monkeypatch)
    found = {}

    def take(name, run):
        before = len(recorder.calls)
        run()
        assert len(recorder.calls) > before, name
        for number, (args, kwargs) in enumerate(recorder.calls[before:]):
            found[f"{name} {number}"] = (args, {key: value for key, value in kwargs.items() if key != "skip"})

    take("toplu uyelik", lambda: batch(index_client))
    take("toplu piyasa kosullari", lambda: batch(index_client, assumptions={"costs": "market", "limits": "market", "cash": "none"}))
    take("toplu risk", lambda: batch(index_client, risk={"max_drawdown_pct": 5}))
    take("toplu emirli", lambda: batch(order_client, code=ORDERS, universe="İkili", risk={"max_drawdown_pct": 5}))
    take("toplu pencereden emirli", lambda: batch(order_client, code=test_orders_api.PLAIN, universe="İkili",
                                                  risk={"stop_pct": 4, "stop_fill": "intraday", "take_pct": 9}))
    take("atolye duz", lambda: workshop(layer_client, code=PLAIN, symbols=["^NDX", "AAPL"]))
    take("atolye acilis", lambda: workshop(layer_client, code=OPENING, symbols=["^NDX", "AAPL"]))
    take("atolye emirli", lambda: test_orders_api.research(order_client, symbols=["AAPL", "MSFT"]))
    take("atolye katmanli", lambda: workshop(layer_client, code=HEDGED))
    return found


def test_result_without_skipped_parts_is_the_same_for_real_app_calls(monkeypatch, index_client, layer_client, order_client):
    calls = app_calls(monkeypatch, index_client, layer_client, order_client)
    assert sum(kwargs.get("daily") is not None for _, kwargs in calls.values()) >= 5      # toplu testte ve atölyede
    assert any(kwargs.get("member") is not None for _, kwargs in calls.values())          # endeks üyeliği
    assert any(kwargs.get("steps") is not None and kwargs.get("daily") is None for _, kwargs in calls.values())  # yarım günlük adımlar
    assert any(kwargs.get("daily") is not None for _, kwargs in calls.values())           # gün içi emirli adımlar
    assert any(kwargs.get("book") is not None for _, kwargs in calls.values())            # katmanlı strateji
    assert any(isinstance(args[2], dict) for args, _ in calls.values())                   # sembol başına maliyet
    assert any(kwargs.get("cash_returns") is None for _, kwargs in calls.values())        # faizsiz
    for name, (args, kwargs) in calls.items():
        full = evaluate_candidate(*args, **kwargs)
        assert [key for key in full if key != "layers"] == PART_ORDER and list(full)[0] in ("layers", "metrics"), name
        for skipped in SUBSETS:
            part = evaluate_candidate(*args, **kwargs, skip=skipped)
            assert list(part) == [key for key in full if key not in skipped], (name, skipped)  # sıra da aynı
            assert exact(part) == exact({key: value for key, value in full.items() if key not in skipped}), (name, skipped)


def test_every_single_part_can_be_skipped_alone_and_in_pairs(monkeypatch, layer_client):
    recorder = Recorder(monkeypatch)
    workshop(layer_client, code=PLAIN, symbols=["^NDX", "AAPL"])
    args, kwargs = recorder.calls[0]
    kwargs = {key: value for key, value in kwargs.items() if key != "skip"}
    full = evaluate_candidate(*args, **kwargs)
    for count in (1, 2):
        for skipped in itertools.combinations(SKIPPABLE, count):
            part = evaluate_candidate(*args, **kwargs, skip=skipped)
            assert exact(part) == exact({key: value for key, value in full.items() if key not in skipped}), skipped
    assert exact(evaluate_candidate(*args, **kwargs, skip=list(SKIPPABLE))) == exact(
        {key: value for key, value in full.items() if key not in SKIPPABLE})
    assert sorted(set(full) - set(SKIPPABLE)) == ["benchmark", "first_date", "last_date", "metrics"]


# ---------- 2. Bilinmeyen bölüm ----------

@pytest.mark.parametrize("skipped", [("metrics",), ("detail",), ("details", "benchmark"), ("",)])
def test_unknown_part_name_is_refused(monkeypatch, layer_client, skipped):
    recorder = Recorder(monkeypatch)
    workshop(layer_client, code=PLAIN, symbols=["^NDX", "AAPL"])
    args, kwargs = recorder.calls[0]
    with pytest.raises(ValueError, match="Atlanamayan bölüm"):
        evaluate_candidate(*args, **{key: value for key, value in kwargs.items() if key != "skip"}, skip=skipped)


# ---------- 3. İş sayısı ----------

def test_skipped_parts_do_no_work(monkeypatch, layer_client):
    recorder = Recorder(monkeypatch)
    workshop(layer_client, code=PLAIN, symbols=["^NDX", "AAPL"])
    args, kwargs = recorder.calls[0]
    kwargs = {key: value for key, value in kwargs.items() if key != "skip"}
    full = work(lambda: evaluate_candidate(*args, **kwargs))
    assert full["symbol_breakdown"] == 1 and full["walk_forward_splits"] == 1 and full["best_trades_report"] == 1
    assert full["weekly_points"] >= 2 and full["skew"] == 1 and full["run_portfolio"] >= 4

    def saved(*skipped) -> dict[str, int]:
        now = work(lambda: evaluate_candidate(*args, **kwargs, skip=skipped))
        return {name: full[name] - count for name, count in now.items() if full[name] != count}

    assert saved("details") == {"symbol_breakdown": 1}
    assert saved("windows") == {"walk_forward_splits": 1}
    assert saved("cost") == {"run_portfolio": 2}  # iki kat maliyetle strateji ve al-tut
    assert saved("curves") == {"weekly_points": full["weekly_points"]}
    assert saved("stats") == {"skew": 1}
    without = saved("without_best")
    assert without["best_trades_report"] == 1 and set(without) <= {"best_trades_report", "run_portfolio"}
    everything = work(lambda: evaluate_candidate(*args, **kwargs, skip=SKIPPABLE))
    assert everything == {"symbol_breakdown": 0, "run_portfolio": 2, "walk_forward_splits": 0, "weekly_points": 0,
                          "best_trades_report": 0, "skew": 0}  # kalan: stratejinin ve al-tut'un birer koşusu


# ---------- 4. Uygulama üzerinden ----------

IN_ORDERS = {"client": "emirli", "universe": "İkili"}  # emir uygulamasının iki hisselik listesi


@pytest.mark.parametrize("body", [{}, {"assumptions": {"execution": "next_open", "cash": "none"}},
                                  {"risk": {"max_drawdown_pct": 5}}, {"risk": {"stop_pct": 8}}, {"cross": True},
                                  {"code": ORDERS, **IN_ORDERS}, {"code": ORDERS, "risk": {"max_drawdown_pct": 5}, **IN_ORDERS},
                                  {"code": test_orders_api.PLAIN, "risk": {"stop_pct": 4, "stop_fill": "intraday"}, **IN_ORDERS}])
def test_batch_answer_is_the_same_and_unread_parts_are_not_computed(monkeypatch, index_client, order_client, body):
    body = dict(body)
    client = order_client if body.pop("client", None) else index_client
    answers, counts = [], []
    counts.append(work(lambda: answers.append(batch(client, **body))))
    recorder = Recorder(monkeypatch, keep_skip=False)
    counts.append(work(lambda: answers.append(batch(client, **body))))
    assert all(("daily" in kwargs) == (client is order_client) for _, kwargs in recorder.calls)  # emirli: adımlarla ölçülür
    assert answers[0] == answers[1] and answers[0]["summary"]["portfolio"]["total_return"] is not None
    assert answers[0]["summary"]["portfolio"]["hit_rate"] is not None  # ayrıntılardan okunur (G-1460): atlanmaz
    evaluations = len(recorder.calls)
    assert evaluations == (2 if body.get("risk") else 1)  # risk kuralıyla: kuralsız karşılaştırma ve asıl sonuç
    skipped = [set(kwargs["skip"]) for _, kwargs in recorder.calls]
    assert skipped[-1] == {"stats", "windows", "cost"} and skipped[:-1] == [set(SKIPPABLE)] * (evaluations - 1)
    assert counts[0]["symbol_breakdown"] == 1 and counts[1]["symbol_breakdown"] == evaluations
    assert counts[0]["best_trades_report"] == 1 and counts[1]["best_trades_report"] == evaluations
    assert counts[0]["walk_forward_splits"] == 0 and counts[1]["walk_forward_splits"] == evaluations
    assert counts[0]["skew"] == 0 and counts[1]["skew"] == evaluations
    assert counts[0]["run_portfolio"] <= counts[1]["run_portfolio"] - 2 * evaluations


@pytest.mark.parametrize("code", [TREND, ORDERS])
def test_batch_with_a_drawdown_limit_evaluates_the_final_portfolio_once(monkeypatch, index_client, order_client, code):
    """Sınır aşıldığında portföy önce sınırsız, sonra sınırlı pozisyonlarla iki kez değerlendiriliyordu; ilki atılıyordu."""
    client, universe = (order_client, "İkili") if code is ORDERS else (index_client, "BIST30")
    recorder = Recorder(monkeypatch)
    answer = batch(client, code=code, universe=universe, risk={"max_drawdown_pct": 5})
    assert any("tarihinde aşıldı" in note for note in answer["notes"])  # sınır gerçekten aşıldı
    assert len(recorder.calls) == 2
    (_, plain), (final_args, final) = recorder.calls
    assert set(plain["skip"]) == set(SKIPPABLE) and set(final["skip"]) == {"stats", "windows", "cost"}
    assert ("steps" in final and "daily" in final) == (code is ORDERS)  # emirli stratejide son hesap da adımlarla
    halted = pd.Timestamp(next(note for note in answer["notes"] if "tarihinde aşıldı" in note).split(" tarihinde")[0].split()[-1])
    days = pd.DatetimeIndex(sorted(set().union(*(series.index.normalize() for series in final_args[1].values()))))
    after = days[days >= halted]
    assert len(after) > 20  # asıl değerlendirme sınırdan sonra nakitte kalan pozisyonlarla yapılır
    assert all((series[series.index.normalize() >= halted] == 0).all() for series in final_args[1].values())
    assert answer["summary"]["portfolio"]["max_drawdown"] > -0.20  # sınırdan sonra düşüş büyümez (sınır %5)


def test_details_of_a_strategy_measured_in_half_day_steps_stay_in_days():
    """Adımlı ölçümde ayrıntılar güne çevrilir (G-970); bölümlere ayrılan hesapta da: süreler gün, al-tut ilk kapanıştan."""
    frames = {"A": test_sessions.noisy(seed=1), "B": test_sessions.noisy(seed=2)}
    positions, steps = {}, {}
    for symbol, prices in frames.items():
        signal = compile_strategy(test_sessions.GAP).positions(prices, d=0.005)
        _, positions[symbol], steps[symbol] = test_sessions.equity(prices, signal.to_numpy(), "gun_ici", cost_bps=10)
    full = evaluate_candidate(frames, positions, 10.0, steps=steps)
    part = evaluate_candidate(frames, positions, 10.0, steps=steps, skip=("stats", "windows", "curves", "without_best"))
    assert exact(part["details"]) == exact(full["details"]) and exact(part["cost"]) == exact(full["cost"])
    half_days = {symbol: int((series != 0).sum()) for symbol, series in positions.items()}
    assert min(half_days.values()) > 0
    for row in part["details"]["symbols"]:
        close = frames[row["symbol"]]["close"]
        assert row["days_held"] == half_days[row["symbol"]] / 2
        assert row["buy_hold"] == pytest.approx(close.iloc[-1] / close.iloc[0] - 1)
    assert part["details"]["avg_hold_days"] == pytest.approx(0.5)
    assert part["cost"]["free_return"] > part["metrics"]["total_return"]  # maliyetsiz getiri maliyet bölümündedir
    assert "cost" not in evaluate_candidate(frames, positions, 10.0, steps=steps, skip=("cost",))


@pytest.mark.parametrize("code,symbols,old_breakdowns", [(PLAIN, ["^NDX", "AAPL"], 2), (OPENING, ["^NDX", "AAPL"], 2), (HEDGED, ["^NDX"], 0)])
def test_workshop_result_is_the_same_and_the_comparison_run_skips_what_it_does_not_keep(monkeypatch, layer_client, code,
                                                                                         symbols, old_breakdowns):
    answers, counts = [], []
    counts.append(work(lambda: answers.append(workshop(layer_client, code=code, symbols=symbols))))
    recorder = Recorder(monkeypatch, keep_skip=False)
    counts.append(work(lambda: answers.append(workshop(layer_client, code=code, symbols=symbols))))
    assert exact(answers[0]) == exact(answers[1])
    assert "details" in answers[0] and "without_best" in answers[0] and "curves" in answers[0]
    if old_breakdowns:  # düz strateji: ikinci (karşılaştırma) hesabı ayrıntıları, eğrileri ve en iyi işlemleri atıyordu
        assert set(answers[0]["alt"]) == {"cash", *portfolio_measure.ALT_KEYS} and len(recorder.calls) == 2
        assert counts[0]["symbol_breakdown"] == 1 and counts[1]["symbol_breakdown"] == old_breakdowns
        assert counts[0]["best_trades_report"] == 1 and counts[1]["best_trades_report"] == 2
        assert counts[0]["weekly_points"] < counts[1]["weekly_points"]
    else:  # katmanlı stratejide karşılaştırma hesabı yok
        assert len(recorder.calls) == 1 and counts[0] == counts[1]


def test_workshop_result_with_orders_in_code_is_the_same_and_the_comparison_run_skips_the_breakdown(monkeypatch, order_client):
    """Gün içi emirli strateji (adımlarla ölçülür; ayrıntılar günlük pozisyondan): atölye sonucu eski yolla aynı."""
    def result() -> dict:
        candidate = test_orders_api.research(order_client, symbols=["AAPL", "MSFT"])[0]
        assert candidate["error"] is None, candidate["error"]
        return candidate["result"]

    answers, counts = [], []
    counts.append(work(lambda: answers.append(result())))
    recorder = Recorder(monkeypatch, keep_skip=False)
    counts.append(work(lambda: answers.append(result())))
    assert exact(answers[0]) == exact(answers[1]) and answers[0]["details"]["symbols"][0]["days_held"] > 0
    assert len(recorder.calls) == 2 and all(kwargs.get("daily") is not None for _, kwargs in recorder.calls)
    assert [set(kwargs.get("skip", ())) for _, kwargs in recorder.calls] == [set(), {"details", "curves", "without_best"}]
    assert counts[0]["symbol_breakdown"] == 1 and counts[1]["symbol_breakdown"] == 2
    assert counts[0]["best_trades_report"] == 1 and counts[1]["best_trades_report"] == 2
