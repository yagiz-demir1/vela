"""G-2126: gelecek değişince geçmiş değişmez. Fiyatı, tatili ve kesme gününü Hypothesis arar.

`test_no_lookahead.py` tek bir fiyat dizisini dört sabit günde keser; buradaki testler her göstergeyi rastgele örneklerle,
geleceği keserek ya da bambaşka bir gelecekle değiştirerek dener. Parametreler de rastgeledir: kısa pencereler hesabı
birkaç güne sığdırır, 200 günlük varsayılan pencere kısa örnekte hep boş kalırdı.
"""

import numpy as np
import pandas as pd
import pytest
from hypothesis import Phase, find, given, settings
from hypothesis import strategies as st

from fiyat_ornekleri import FIXED, two_futures
from test_no_lookahead import EXAMPLE_ARGS  # kayıt sistemlerini eklentilerle yükler
from vela.data.fundamentals_pit import RATIOS
from vela.indicators import registry, relative, timeframe
from vela.strategies import registry as strategy_registry

FEW = settings(FIXED, max_examples=10)

# Kısa rastgele örnekte değeri oluşmayanlar: genişlik üyelerin fiyat paketini (`test_piyasa_gostergeleri.py` dener), öbür ikisi
# bir yıldan uzun geçmiş ister (`test_no_lookahead.py` dener).
NEVER_FILLED = frozenset(("genislik", "yukselen_dusen", "mcclellan", "yeni_zirve_dip", "mevsimsellik", "trend_sablonu"))

# Bir yıllık geçmiş isteyenler: kısa örneklerde değer ancak rastlantıyla çıkıyordu (G-2289).
NEED_A_YEAR = frozenset(("fk_yuzdelik", "pddd_yuzdelik", "fd_favok_yuzdelik", "momentum_12_1"))


@pytest.fixture(autouse=True)
def own_rates(monkeypatch):
    """Faiz ve makro göstergeleri depodaki gerçek serileri okur (öbür testlerde klasör boştur)."""
    for name in ("VELA_FAIZ_DIR", "VELA_MAKRO_DIR"):
        monkeypatch.delenv(name)


def parameters(name: str) -> st.SearchStrategy[dict]:
    """Varsayılan parametreler ya da izin verilen en küçük değerden başlayan kısa pencereler."""
    specs = {key: spec for key, spec in registry.get(name).param_specs.items() if spec["type"] == "int" and "format" not in spec}
    short = {key: st.integers(spec["min"], max(spec["min"], min(spec["max"], 15))) for key, spec in specs.items()}
    return st.one_of(st.just({}), st.fixed_dictionaries(short)) if short else st.just({})


def outcome(compute, prices: pd.DataFrame, rows: int):
    """İlk `rows` günün sonucu; hesap bu girdiyi kabul etmiyorsa None."""
    try:
        return compute(prices).iloc[:rows]
    except ValueError:
        return None


def with_other_data(name: str, prices: pd.DataFrame) -> pd.DataFrame:
    """Başka veri okuyan göstergelere sembol ve finansal oran; değer yalnız güne bağlıdır, iki örnekte aynı gün aynıdır."""
    if name.removesuffix("_yuzdelik") in RATIOS:
        prices = prices.assign(**{f"fin_{ratio}": 10 + by_day(prices.index) for ratio in RATIOS})
    prices.attrs.update(symbol="AAPL", timeframe="1d")
    return prices


def by_day(days: pd.DatetimeIndex, salt: int = 0) -> np.ndarray:
    return np.sin(days.to_numpy().astype("datetime64[D]").astype(float) * (1 + salt / 7))


OTHER_DAYS = pd.bdate_range("2017-01-02", "2027-12-31")


def other_closes(symbol: str, timeframe: str) -> pd.DataFrame:
    return pd.DataFrame({"close": 100 + 10 * by_day(OTHER_DAYS, sum(symbol.encode()))}, index=OTHER_DAYS)


def same_past(compute, case) -> bool:
    first, second, cut = case
    one, two = outcome(compute, first, cut), outcome(compute, second, cut)
    return one is two if one is None or two is None else one.equals(two)


@pytest.mark.parametrize("name", registry.names())
def test_indicators_never_change_the_past(name):
    @FEW
    @given(two_futures(least=260) if name in NEED_A_YEAR else two_futures(), parameters(name), st.sampled_from((None, None, "1w", "1mo")))
    def check(case, params, higher):
        def compute(prices):
            prices = with_other_data(name, prices)
            if higher:
                return timeframe.higher_indicator(prices, higher, name, **params)
            return registry.compute(name, prices, **params)

        assert same_past(compute, case)
        values = outcome(compute, case[0], case[2])
        filled.append(values is not None and bool(values.notna().to_numpy().any()))

    filled = []
    with relative.use_loader(other_closes):
        check()
    assert any(filled) or name in NEVER_FILLED, "hiçbir örnekte değer yok: test bu göstergeyi denemiyor"


@pytest.mark.parametrize("name", strategy_registry.names())
def test_strategies_never_change_the_past(name):
    func, args = strategy_registry.get(name).func, EXAMPLE_ARGS.get(name, {})

    @FEW
    @given(two_futures())
    def check(case):
        first, second, cut = case  # örnek parametreler geçerli: bir örneği geri çeviren strateji burada hata verir
        assert func(first, **args).iloc[:cut].equals(func(second, **args).iloc[:cut])

    check()


@pytest.mark.parametrize("cheat", [
    pytest.param(lambda p: p["close"].shift(-1), id="yarin"),
    pytest.param(lambda p: p["close"].rolling(5, center=True).mean(), id="ortalanmis"),
    pytest.param(lambda p: p["close"] / p["close"].mean(), id="butun_serinin_ortalamasi"),
    pytest.param(lambda p: p["open"].bfill(), id="geriye_doldurma"),
    pytest.param(lambda p: p["close"].resample("W").last().reindex(p.index, method="bfill"), id="bitmemis_hafta"),
])
def test_calculations_that_read_the_future_are_caught(cheat):
    """Aramanın kendisi çalışıyor mu: kasten geleceğe bakan hesapta, göstergelerle aynı sayıda örnek karşı örneği bulmalı."""
    find(two_futures(), lambda case: not same_past(cheat, case), settings=settings(FEW, phases=[Phase.generate]))


def test_examples_are_rich_enough():
    """Testler boşuna geçmesin: örneklerde kısa pencereli göstergeler dolu değer veriyor ve girdiler hata vermeden hesaplanıyor."""
    filled = []

    @FEW
    @given(two_futures())
    def look(case):
        first, _, cut = case
        filled.append(registry.compute("sma", first, window=5)["sma"].iloc[:cut].notna().sum())

    look()
    assert len(filled) == 10 and sum(rows > 20 for rows in filled) >= 5
