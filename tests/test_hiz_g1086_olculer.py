"""G-1086 (7. hız turu, 9. parça): sermaye eğrisinin beş ölçüsü tek geçişte hesaplanır.

Ölçüm (23.12.2026, 6.300 günlük eğri): `metrics.equity_metrics` çağrı başına 1,0 ms sürüyordu. Günlük getiri ve
standart sapma iki kez hesaplanıyor (oynaklık ve Sharpe için ayrı ayrı), nakit getirisi günlere etiketle
hizalanıyor, her adım yeni bir pandas serisi kuruyordu. Toplu testte sembol başına iki çağrı vardır (strateji ve
al-tut); tek sembol testi, portföy ölçümü ve araştırma da aynı işlevi kullanır.

Ölçülenler:

1. Beş ölçü eski yolla bit bit aynı: rastgele eğriler (3–6.300 gün), nakit getirisiz / aynı günlü / eşit günlü
   nakit getirisiyle.
2. Olağan dışı girdiler eski yolla aynı sonucu ya da aynı hatayı verir: kısa, sabit, boş değerli, sıfıra inen,
   eksiye düşen, sonsuz değerli eğri; tam sayı ve nesne tipli eğri; tekrarlı ya da sırasız günler; günleri farklı,
   eksik, boş değerli ya da sonsuz değerli nakit getirisi; seri olmayan girdi.
3. Temiz eğride hiçbir pandas adımı çalışmaz (önce en az 12).
4. Verilen eğri ve nakit serisi değişmez.
5. Uygulama üzerinden: endeks listesinde toplu test ve tek sembol testi cevapları eski yolla aynı.

Eski yol bu dosyada referans olarak durur (`reference_equity_metrics`: G-1086 öncesi beş ayrı hesap).
"""

import math
import struct
import sys
import warnings
from collections import Counter

import numpy as np
import pandas as pd
import pytest

from tests.test_membership import ALWAYS, OWN, client  # noqa: F401 (client: pytest fixture)
from vela import metrics
from vela.metrics import equity_metrics

KEYS = ["total_return", "annual_return", "annual_volatility", "sharpe", "max_drawdown"]
MA = '@strateji(ad="Ortalama üstü", parametreler={"n": 20})\ndef o(f, g, p):\n    return f.close > g.sma(p.n), f.close < g.sma(p.n)\n'


def reference_equity_metrics(equity, cash_returns=None) -> dict[str, float]:
    """G-1086 öncesi: beş ölçü ayrı ayrı; günlük getiri ve standart sapma iki kez."""

    def total_return(equity):
        if len(equity) < 2:
            return 0.0
        return float((equity.iloc[-1] / equity.iloc[0]) - 1.0)

    def annual_return(equity):
        if len(equity) < 2:
            return 0.0
        total_days = len(equity) - 1
        if total_days == 0:
            return 0.0
        ratio = equity.iloc[-1] / equity.iloc[0]
        if not ratio > 0:
            return -1.0
        return float(ratio ** (252 / total_days) - 1.0)

    def annual_volatility(equity):
        if len(equity) < 2:
            return 0.0
        returns = equity.pct_change().dropna()
        if returns.empty:
            return 0.0
        return float(returns.std() * np.sqrt(252))

    def sharpe(equity, risk_free=0.0, cash_returns=None):
        returns = equity.pct_change().dropna()
        if len(returns) < 2:
            return np.nan
        std = returns.std()
        if std == 0 or np.isnan(std):
            return np.nan
        if cash_returns is not None:
            aligned_cash = cash_returns.reindex(returns.index)
            if aligned_cash.isna().any():
                raise ValueError("cash_returns sermaye eğrisinin bütün günlerini kapsamalı ve NaN içermemelidir.")
            excess_mean = (returns - aligned_cash).mean()
        else:
            excess_mean = returns.mean() - risk_free / 252
        return float(excess_mean / std * np.sqrt(252))

    def max_drawdown(equity):
        if len(equity) < 1:
            return 0.0
        rolling_max = equity.cummax()
        drawdown = (equity / rolling_max) - 1.0
        return float(drawdown.min())

    return {
        "total_return": total_return(equity),
        "annual_return": annual_return(equity),
        "annual_volatility": annual_volatility(equity),
        "sharpe": sharpe(equity, cash_returns=cash_returns),
        "max_drawdown": max_drawdown(equity),
    }


def days(count: int, tz: str | None = "UTC") -> pd.DatetimeIndex:
    return pd.bdate_range("2000-01-03", periods=count, tz=tz)


def curve(count: int, seed: int = 1, volatility: float = 0.012, tz: str | None = "UTC") -> pd.Series:
    rng = np.random.default_rng(seed)
    return pd.Series(100 * np.cumprod(1 + rng.normal(0.0004, volatility, count)), index=days(count, tz))


def cash_for(equity: pd.Series, seed: int = 2, how: str = "esit") -> pd.Series:
    """Eğrinin günlerinde günlük nakit getirisi. `how`: "ayni" (aynı gün dizini nesnesi) ya da "esit" (ayrı ama eşit)."""
    values = np.random.default_rng(seed).uniform(0.0, 0.0006, len(equity))
    return pd.Series(values, index=equity.index if how == "ayni" else equity.index.copy())


def bits(value: float) -> bytes:
    return struct.pack("<d", value)


def assert_same_metrics(new: dict, old: dict) -> None:
    assert list(new) == list(old) == KEYS
    for key in KEYS:
        assert type(new[key]) is float and type(old[key]) is float, key
        if math.isnan(old[key]):
            assert math.isnan(new[key]), (key, new[key])
        else:
            assert bits(new[key]) == bits(old[key]), (key, new[key], old[key])  # yuvarlama farkı bile yok


# ---------- 1. Ölçüler bit bit aynı ----------

def random_case(seed: int) -> tuple[pd.Series, pd.Series | None]:
    rng = np.random.default_rng(seed)
    count = int(rng.choice([3, 4, 5, 7, 20, 64, 129, 252, 1000, 2520, 6300]))
    equity = curve(count, seed=seed, volatility=float(rng.choice([0.0005, 0.012, 0.04, 0.15])),
                   tz=[None, "UTC", "Europe/Istanbul"][seed % 3])
    if seed % 7 == 0:  # arada işlem yok: eğri günlerce yerinde sayar
        values = equity.to_numpy().copy()
        start = int(rng.integers(0, max(count - 2, 1)))
        values[start:start + count // 3 + 1] = values[start]
        equity = pd.Series(values, index=equity.index)
    cash = [None, cash_for(equity, seed, "ayni"), cash_for(equity, seed, "esit")][seed % 4 % 3]
    return equity, cash


@pytest.mark.parametrize("seed", range(240))
def test_random_curves_get_bit_identical_metrics(seed):
    equity, cash = random_case(seed)
    assert_same_metrics(equity_metrics(equity, cash), reference_equity_metrics(equity, cash))


@pytest.mark.parametrize("count", [3, 252, 6300])
def test_cash_returns_move_only_the_sharpe_ratio(count):
    equity = curve(count)
    plain, with_cash = equity_metrics(equity), equity_metrics(equity, cash_for(equity))
    assert_same_metrics(with_cash, reference_equity_metrics(equity, cash_for(equity)))
    assert with_cash["sharpe"] < plain["sharpe"]  # faiz düşülünce fazla getiri küçülür
    assert {key: with_cash[key] for key in KEYS if key != "sharpe"} == {key: plain[key] for key in KEYS if key != "sharpe"}


def test_first_day_of_cash_is_not_used():
    """İlk günün getirisi yoktur: o günün nakit getirisi boş olsa da Sharpe hesaplanır (önce de böyleydi)."""
    equity = curve(300)
    cash = cash_for(equity)
    cash.iloc[0] = np.nan
    assert_same_metrics(equity_metrics(equity, cash), reference_equity_metrics(equity, cash))
    assert math.isfinite(equity_metrics(equity, cash)["sharpe"])


# ---------- 2. Olağan dışı girdiler ----------

def with_values(equity: pd.Series, where, value) -> pd.Series:
    values = equity.to_numpy().copy()
    values[where] = value
    return pd.Series(values, index=equity.index)


def odd_cases() -> dict[str, tuple]:
    base = curve(400)
    cash = cash_for(base)
    shuffled = np.random.default_rng(5).permutation(len(base))
    repeated = base.index[:200].append(base.index[:200])
    return {
        "bos egri": (base.iloc[:0], None),
        "tek gun": (base.iloc[:1], None),
        "iki gun": (base.iloc[:2], None),
        "iki gun nakitli": (base.iloc[:2], cash.iloc[:2]),
        "uc gun": (base.iloc[:3], cash.iloc[:3]),
        "sabit egri": (with_values(base, slice(None), 100.0), cash),
        "sabit egri nakitsiz": (with_values(base, slice(None), 100.0), None),
        "ilk gun bos": (with_values(base, 0, np.nan), cash),
        "ortada bos": (with_values(base, 150, np.nan), cash),
        "son gun bos": (with_values(base, -1, np.nan), None),
        "hepsi bos": (with_values(base, slice(None), np.nan), None),
        "ortada sifir": (with_values(base, 150, 0.0), cash),
        "ilk gun sifir": (with_values(base, 0, 0.0), None),
        "sifirda biter": (with_values(base, slice(300, None), 0.0), cash),
        "eksiye duser": (with_values(base, slice(300, None), -5.0), None),
        "hep eksi": (-base, cash),
        "eksiden sifira cikar": (with_values(-base, -1, 0.0), cash),  # son gün 0/0: eski yol o günü düşüşte atlar
        "eksi uc gun sifirda biter": (pd.Series([-2.0, -1.0, 0.0], index=base.index[:3]), None),
        "ortada sonsuz": (with_values(base, 150, np.inf), None),
        "tasan oran": (with_values(with_values(base, 100, 1e-300), 101, 1e300), cash),
        "cok kucuk degerler": (base * 1e-300, cash),
        "tam sayi egri": (pd.Series(np.arange(100, 500), index=base.index), cash),
        "float32 egri": (base.astype("float32"), None),
        "nesne tipli egri": (base.astype(object), None),
        "bos deger tutabilen tip": (base.astype("Float64"), None),
        "sira numarali gunler": (base.reset_index(drop=True), cash.reset_index(drop=True)),
        "adli seri": (base.rename("equity"), cash.rename("cash")),
        "tekrarli gunler nakitsiz": (pd.Series(base.to_numpy(), index=repeated), None),
        "tekrarli gunler nakitli": (pd.Series(base.to_numpy(), index=repeated), pd.Series(cash.to_numpy(), index=repeated)),
        "sirasiz gunler": (base.iloc[shuffled], cash.iloc[shuffled]),
        "nakit baska sirada": (base, cash.iloc[shuffled]),
        "nakit daha uzun": (base.iloc[50:350], cash),
        "nakit eksik gunlu": (base, cash.iloc[::2]),
        "nakit bir gun kisa": (base, cash.iloc[:-1]),
        "nakit ayni uzunlukta baska gunler": (base, pd.Series(cash.to_numpy(), index=base.index + pd.Timedelta(days=1))),
        "nakit saat dilimsiz": (base, pd.Series(cash.to_numpy(), index=base.index.tz_localize(None))),
        "nakit baska saat diliminde": (base, pd.Series(cash.to_numpy(), index=base.index.tz_convert("Europe/Istanbul"))),
        "nakit saniye birimli": (base, pd.Series(cash.to_numpy(), index=base.index.as_unit("s"))),
        "oran sifira iner": (with_values(with_values(base, 0, 1e300), -1, 1e-300), None),
        "oran tasar": (with_values(with_values(base, 0, 1e-300), -1, 1e300), None),
        "sabit egri nakitte bos gun": (with_values(base, slice(None), 100.0), with_values(cash, 200, np.nan)),
        "sabit egri nakit eksik gunlu": (with_values(base, slice(None), 100.0), cash.iloc[::2]),
        "nakitte bos gun": (base, with_values(cash, 200, np.nan)),
        "nakitte sonsuz": (base, with_values(cash, 200, np.inf)),
        "nakit tam sayi": (base, pd.Series(0, index=base.index)),
        "nakit float32": (base, cash.astype("float32")),
        "nakit nesne tipli": (base, cash.astype(object)),
        "nakit dizi": (base, cash.to_numpy()),
        "egri liste": (base.tolist(), None),
        "egri dizi": (base.to_numpy(), None),
        "egri tablo": (base.to_frame("equity"), None),
    }


def outcome(measure, equity, cash):
    try:
        return "sonuc", measure(equity, cash)
    except Exception as error:  # noqa: BLE001 (eski yol hangi hatayı verdiyse yeni yol da onu vermeli)
        return "hata", type(error), str(error)


@pytest.mark.parametrize("name", list(odd_cases()))
def test_odd_inputs_give_the_same_result_or_the_same_error_as_before(name):
    equity, cash = odd_cases()[name]
    new, old = outcome(equity_metrics, equity, cash), outcome(reference_equity_metrics, equity, cash)
    assert new[0] == old[0], (new, old)
    if old[0] == "hata":
        assert new[1:] == old[1:]
    elif all(type(value) is float for value in old[1].values()):
        assert_same_metrics(new[1], old[1])
    else:  # tablo gibi seri olmayan girdi: sonuç sayı değildir, yine de aynı olmalı
        assert str(new[1]) == str(old[1])


def warnings_of(measure, equity, cash) -> list[tuple]:
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        outcome(measure, equity, cash)
    return sorted({(item.category.__name__, str(item.message)) for item in caught})


@pytest.mark.parametrize("name", list(odd_cases()))
def test_odd_inputs_raise_the_same_warnings_as_before(name):
    """Kısa yol denenip bırakılsa da yeni bir uyarı çıkmaz (taşan oran, sıfıra bölme)."""
    equity, cash = odd_cases()[name]
    assert warnings_of(equity_metrics, equity, cash) == warnings_of(reference_equity_metrics, equity, cash)


def test_missing_cash_day_is_still_refused():
    equity = curve(300)
    with pytest.raises(ValueError, match="bütün günlerini kapsamalı"):
        equity_metrics(equity, cash_for(equity).iloc[:-1])
    with pytest.raises(ValueError, match="bütün günlerini kapsamalı"):
        equity_metrics(equity, with_values(cash_for(equity), 100, np.nan))


# ---------- 3. Yapılan iş ----------

STEPS = ("pct_change", "dropna", "std", "mean", "reindex", "isna", "cummax", "min", "__truediv__", "__sub__")


def pandas_steps(run) -> Counter:
    """`run` çalışırken hangi pandas seri adımı kaç kez çalıştı."""
    seen: Counter = Counter()
    with pytest.MonkeyPatch.context() as patch:
        for name in STEPS:
            real = getattr(pd.Series, name)

            def counting(self, *args, _real=real, _name=name, **kwargs):
                seen[_name] += 1
                return _real(self, *args, **kwargs)

            patch.setattr(pd.Series, name, counting)
        run()
    return seen


@pytest.mark.parametrize("how", ["nakitsiz", "ayni", "esit"])
def test_clean_curve_runs_no_pandas_step(how):
    equity = curve(6300)
    cash = None if how == "nakitsiz" else cash_for(equity, how=how)
    new = pandas_steps(lambda: equity_metrics(equity, cash))
    old = pandas_steps(lambda: reference_equity_metrics(equity, cash))
    assert sum(new.values()) == 0, new
    assert sum(old.values()) >= 12 and old["pct_change"] == 2 and old["std"] == 2, old  # önce: getiri ve sapma iki kez


def test_odd_curve_still_takes_the_old_careful_steps():
    """Boş değerli eğride kısa yol kullanılmaz: boş günleri atlayan eski adımlar çalışır."""
    equity = with_values(curve(400), 150, np.nan)
    assert pandas_steps(lambda: equity_metrics(equity))["dropna"] >= 1


# ---------- 4. Girdiler değişmez ----------

@pytest.mark.parametrize("name", ["temiz", "ortada bos", "nakit baska sirada"])
def test_given_series_are_left_untouched(name):
    equity, cash = (curve(400), cash_for(curve(400))) if name == "temiz" else odd_cases()[name]
    before = equity.copy(deep=True), None if cash is None else cash.copy(deep=True)
    equity_metrics(equity, cash)
    pd.testing.assert_series_equal(equity, before[0], check_exact=True)
    if cash is not None:
        pd.testing.assert_series_equal(cash, before[1], check_exact=True)


# ---------- 5. Uygulama üzerinden ----------

def use_old_path(monkeypatch) -> None:
    """Uygulamanın bütün yolları eski hesabı kullansın (ad, onu alan her modülde değişir)."""
    for name, module in list(sys.modules.items()):
        if name.startswith("vela.") and getattr(module, "equity_metrics", None) is metrics.equity_metrics:
            monkeypatch.setattr(module, "equity_metrics", reference_equity_metrics)


@pytest.mark.parametrize("assumptions", [{}, {"cash": "none"}, {"execution": "next_open"}])
def test_batch_and_single_test_answers_are_the_same_as_with_the_old_path(client, monkeypatch, assumptions):  # noqa: F811
    def answers():
        batch = client.post("/api/strategy/batch", json={
            "code": MA, "universe": "BIST30", "cost_bps": 10, "cross": True, "assumptions": assumptions}, headers=OWN)
        held = client.post("/api/strategy/batch", json={
            "code": ALWAYS, "universe": "BIST30", "cost_bps": 0, "assumptions": assumptions}, headers=OWN)
        assert batch.status_code == held.status_code == 200, (batch.text[:300], held.text[:300])
        counters = ("history_id", "trials")  # her istekte artan sayaçlar: hesabın parçası değil
        return [{key: value for key, value in answer.json().items() if key not in counters} for answer in (batch, held)]

    new = answers()
    use_old_path(monkeypatch)
    old = answers()
    assert len(new[0]["rows"]) >= 2 and any(row["sharpe"] is not None for row in new[0]["rows"])
    assert new == old
