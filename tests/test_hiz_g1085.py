"""G-1085 (7. hız turu, 6. parça): tavan/taban kuralı sayı dizileriyle hesaplanır, günler yalnız engel varsa yürünür.

Ölçüm (23.12.2026): BIST listesinde toplu test (90 hisse, 25 yıl, sıcak istek 3,3 sn) her hisse için kilitli günleri
dört kez hesaplıyordu: `market_rules.locked_days` çağrı başına 3,2 ms (yirmi kadar tablo işlemi), toplam 0,8 sn;
ardından hiçbir işlem kilitli güne denk gelmese de bütün günler Python döngüsüyle yürünüyordu.

Ölçülenler:

1. Kilitli günler eski yolla aynı: dört işlem yöntemi, 2015 ve 2020 sınır değişikliklerinin iki yanı, eksik ve sıfır
   fiyatlar, tek günlük ve boş tablo.
2. Hesap tablo işlemleriyle yapılmaz: Python işi eski yolun beşte birinden az (ölçüm: onda biri).
3. Gerçekleşen pozisyonlar ve engellenen gün sayısı eski yolla aynı; hiçbir alım ya da satım kilitli güne denk
   gelmiyorsa günler hiç yürünmez, geliyorsa yalnız ilk engelden sonrası yürünür.

Eski yol bu dosyada referans olarak durur (`reference_locked_days`, `reference_block_locked_trades`: G-1085 öncesi
kodun kopyası).
"""

import numpy as np
import pandas as pd
import pytest

from tests.test_hiz_g670 import python_calls
from vela.engine import market_rules as rules

EXECUTIONS = ("close", "next_open", "next_close", "open")


def reference_locked_days(prices: pd.DataFrame, execution: str = "close") -> tuple[pd.Series, pd.Series]:
    """G-1085 öncesi `locked_days`."""
    if execution not in ("close", "next_open", "next_close", "open"):
        raise ValueError(f"Bilinmeyen execution yöntemi: {execution}")
    close = prices["close"].astype(float)
    prev_close = close.shift(1)
    price = prices["open"].astype(float) if execution in ("next_open", "open") else close
    top, bottom = prices["high"].astype(float), prices["low"].astype(float)
    price = price.where(price > 0)
    move = price / prev_close - 1.0
    at_top = (price - top).abs() <= 1e-9 * price.abs().clip(lower=1.0)
    at_bottom = (price - bottom).abs() <= 1e-9 * price.abs().clip(lower=1.0)
    limit = rules.limit_moves(prices.index)
    up = ((move >= limit) & at_top).fillna(False)
    down = ((move <= -limit) & at_bottom).fillna(False)
    if execution in ("next_open", "next_close"):
        up = up.shift(-1, fill_value=False)
        down = down.shift(-1, fill_value=False)
    return up.astype(bool), down.astype(bool)


def reference_block_locked_trades(positions, buy_locked, sell_locked):
    """G-1085 öncesi `block_locked_trades`: bütün günler yürünür."""
    target = positions.to_numpy(dtype=float)
    up = buy_locked.reindex(positions.index, fill_value=False).to_numpy(dtype=bool)
    down = sell_locked.reindex(positions.index, fill_value=False).to_numpy(dtype=bool)
    out = target.copy()
    current, blocked = 0.0, 0
    for i, wanted in enumerate(target):
        if (wanted > current and up[i]) or (wanted < current and down[i]):
            blocked += 1
        else:
            current = wanted
        out[i] = current
    return pd.Series(out, index=positions.index, name=positions.name), blocked


def reference_restrict(positions, prices, symbol, execution="close"):
    """G-1085 öncesi `restrict_price_limits`in hesabı: (pozisyonlar, engellenen gün sayısı)."""
    if not rules.has_price_limits(symbol) or positions.empty:
        return positions, 0
    up, down = reference_locked_days(prices, execution)
    limited, blocked = reference_block_locked_trades(positions, up, down)
    return (positions if blocked == 0 else limited), blocked


def price_table(seed: int, days: int = 900, start: str = "2014-06-02", jumps: float = 0.08) -> pd.DataFrame:
    """Rastgele günlük fiyatlar: sınır günleri (±%9,5, ±%10, ±%19, ±%20; günün ucunda ya da ortasında kapanış),
    sıfır ve boş açılışlar, boş kapanışlar. Tarihler 2015 ve 2020 sınır değişikliklerini kapsar."""
    rng = np.random.default_rng(seed)
    index = pd.bdate_range(start, periods=days, name="date")
    change = rng.normal(0, 0.02, days)
    hit = rng.random(days) < jumps
    change[hit] = rng.choice([0.095, 0.1, 0.19, 0.2, -0.095, -0.1, -0.19, -0.2, 0.0949, -0.1899], hit.sum())
    close = 10 * np.cumprod(1 + change)
    open_ = close * (1 + rng.normal(0, 0.01, days))
    gap = rng.random(days) < jumps  # açılışı sınırda olan günler
    previous = np.r_[close[0], close[:-1]]
    open_[gap] = previous[gap] * (1 + rng.choice([0.095, 0.1, 0.2, -0.1, -0.2], gap.sum()))
    high = np.maximum(open_, close) * (1 + np.abs(rng.normal(0, 0.005, days)))
    low = np.minimum(open_, close) * (1 - np.abs(rng.normal(0, 0.005, days)))
    edge = rng.random(days) < 0.6  # sınır günlerinin çoğunda fiyat günün ucunda
    high = np.where(edge, np.maximum(open_, close), high)
    low = np.where(edge, np.minimum(open_, close), low)
    table = pd.DataFrame({"open": open_, "high": high, "low": low, "close": close, "volume": 1e6}, index=index)
    table.loc[table.index[rng.random(days) < 0.02], "open"] = 0.0
    table.loc[table.index[rng.random(days) < 0.02], "open"] = np.nan
    table.loc[table.index[rng.random(days) < 0.01], "close"] = np.nan
    return table


def assert_same_locks(new: tuple[pd.Series, pd.Series], old: tuple[pd.Series, pd.Series]) -> None:
    for fresh, before in zip(new, old, strict=True):
        assert fresh.dtype == bool
        pd.testing.assert_series_equal(fresh, before, check_names=False)


# ---------- 1. Kilitli günler aynı ----------

@pytest.mark.parametrize("execution", EXECUTIONS)
@pytest.mark.parametrize("seed", range(12))
def test_locked_days_equal_the_old_calculation(seed, execution):
    prices = price_table(seed, start=["2014-06-02", "2018-09-03", "2019-01-01", "2001-01-01"][seed % 4])
    old = reference_locked_days(prices, execution)
    assert_same_locks(rules.locked_days(prices, execution), old)
    assert seed or (old[0].any() and old[1].any())  # karşılaştırma boş değil: iki yönde de kilitli gün var


def edge_tables() -> dict[str, pd.DataFrame]:
    table = price_table(99, days=40, start="2020-03-02")  # 13.03.2020 değişikliği tablonun içinde
    whole = table.round(0).astype("int64", errors="ignore").fillna(0)
    return {
        "bos tablo": table.iloc[:0],
        "tek gun": table.iloc[:1],
        "iki gun": table.iloc[:2],
        "tam sayi fiyat": whole.astype({"open": "int64", "high": "int64", "low": "int64", "close": "int64"}),
        "hepsi bos": table.assign(open=np.nan, close=np.nan),
        "sifir kapanis": table.assign(close=np.where(np.arange(len(table)) % 7 == 3, 0.0, table["close"])),
        "ek sutunlar": table.assign(raw_close=table["close"], fin_fk=1.0)[["volume", "close", "low", "high", "open",
                                                                         "raw_close", "fin_fk"]],
        "duz fiyat": table.assign(open=5.0, high=5.0, low=5.0, close=5.0),
        # açılışı ve en düşüğü 0 olan gün (eksik veri): tabanda açılış sayılmaz
        "sifir acilis ve en dusuk": table.assign(open=np.where(np.arange(len(table)) % 5 == 2, 0.0, table["open"]),
                                                  low=lambda t: np.minimum(t["low"], t["open"])),
        "her gun tavan": table.assign(open=lambda t: t["close"], high=lambda t: t["close"],
                                      close=10 * 1.1 ** np.arange(len(table))),
        "her gun taban": table.assign(open=lambda t: t["close"], low=lambda t: t["close"],
                                      close=10 * 0.9 ** np.arange(len(table))),
    }


@pytest.mark.parametrize("execution", EXECUTIONS)
@pytest.mark.parametrize("name", list(edge_tables()))
def test_locked_days_equal_the_old_calculation_at_the_edges(name, execution):
    prices = edge_tables()[name]
    new = rules.locked_days(prices, execution)
    assert_same_locks(new, reference_locked_days(prices, execution))
    assert new[0].index.equals(prices.index) and new[1].index.equals(prices.index)


def test_unknown_execution_is_still_refused():
    with pytest.raises(ValueError, match="Bilinmeyen execution"):
        rules.locked_days(price_table(1, days=5), "yarin")


def test_limit_by_day_is_unchanged():
    index = pd.bdate_range("2015-11-20", "2015-12-04").append(pd.bdate_range("2020-03-09", "2020-03-18"))
    moves = rules.limit_moves(index)
    assert moves.index.equals(index)
    assert moves[pd.Timestamp("2015-11-27")] == 0.095 and moves[pd.Timestamp("2015-11-30")] == 0.19
    assert moves[pd.Timestamp("2020-03-12")] == 0.19 and moves[pd.Timestamp("2020-03-13")] == 0.095


# ---------- 2. Yapılan iş ----------

def test_locked_days_are_not_computed_with_table_operations():
    prices = price_table(3, days=2500, start="2012-01-02")
    new = python_calls(rules.locked_days, prices, "next_open")
    old = python_calls(reference_locked_days, prices, "next_open")
    assert new * 5 < old  # ölçüm: 4.149 yerine 417 Python çağrısı


# ---------- 3. Pozisyonlar aynı; günler yalnız engel varsa yürünür ----------

def calm_table(days: int = 300) -> pd.DataFrame:
    """Hiç sınır günü olmayan fiyatlar (günlük değişim en çok %2)."""
    index = pd.bdate_range("2021-01-04", periods=days, name="date")
    close = 10 * np.cumprod(1 + 0.02 * np.sin(np.arange(days)))
    return pd.DataFrame({"open": close * 0.999, "high": close * 1.01, "low": close * 0.99, "close": close,
                         "volume": 1e6}, index=index)


def walks(monkeypatch) -> list[int]:
    """Gün gün yürüyüşleri kaydeder: her yürüyüşün başladığı gün sırası."""
    starts = []
    real = rules._walk_days

    def counting(target, up, down, first):
        starts.append(first)
        return real(target, up, down, first)
    monkeypatch.setattr(rules, "_walk_days", counting)
    return starts


def random_case(seed: int, days: int = 400):
    """Rastgele hedef pozisyonlar (boş değerler dahil) ve kilitli günler."""
    rng = np.random.default_rng(seed)
    index = pd.bdate_range("2019-01-01", periods=days, name="date")
    target = rng.choice([0.0, 1.0, 0.5, -1.0, 2.0], days)
    held = np.repeat(target[::8], 8)[:days]  # çoğu gün pozisyon sekiz gün aynı kalır
    target = np.where(rng.random(days) < 0.7, held, target)
    if seed % 3 == 0:
        target[rng.random(days) < 0.03] = np.nan
    positions = pd.Series(target, index=index, name="pozisyon")
    share = [0.0, 0.02, 0.1, 0.5][seed % 4]
    up = pd.Series(rng.random(days) < share, index=index)
    down = pd.Series(rng.random(days) < share, index=index)
    return positions, up, down


@pytest.mark.parametrize("seed", range(40))
def test_blocked_positions_equal_the_old_day_by_day_walk(seed):
    positions, up, down = random_case(seed)
    old, old_blocked = reference_block_locked_trades(positions, up, down)
    new, blocked = rules.block_locked_trades(positions, up, down)
    pd.testing.assert_series_equal(new, old, check_exact=True)
    assert blocked == old_blocked and new.name == "pozisyon"
    assert seed != 2 or blocked > 0  # karşılaştırma boş değil


@pytest.mark.parametrize("cut", ["kilitler kısa", "kilitler uzun", "pozisyonlar tam sayı", "boş", "tek gün"])
def test_blocked_positions_equal_the_old_walk_when_the_days_differ(cut):
    positions, up, down = random_case(7)
    if cut == "kilitler kısa":  # eksik günler kilitli sayılmaz
        up, down = up.iloc[50:300], down.iloc[100:]
    elif cut == "kilitler uzun":
        positions = positions.iloc[120:260]
    elif cut == "pozisyonlar tam sayı":
        positions = positions.fillna(0).round().astype("int64")
    elif cut == "boş":
        positions = positions.iloc[:0]
    else:
        positions, up = positions.iloc[5:6] + 1.0, up | True
    old, old_blocked = reference_block_locked_trades(positions, up, down)
    new, blocked = rules.block_locked_trades(positions, up, down)
    pd.testing.assert_series_equal(new, old, check_exact=True)
    assert blocked == old_blocked


def test_result_does_not_share_memory_with_the_given_positions():
    positions, up, down = random_case(1)
    before = positions.copy()
    result, _ = rules.block_locked_trades(positions, up & False, down & False)
    result.iloc[0] = 99.0
    pd.testing.assert_series_equal(positions, before, check_exact=True)


@pytest.mark.parametrize("execution", EXECUTIONS)
def test_days_are_not_walked_when_no_day_is_locked(execution, monkeypatch):
    prices = calm_table()
    positions = pd.Series((np.arange(len(prices)) // 20 % 2).astype(float), index=prices.index)
    starts = walks(monkeypatch)
    result, note = rules.restrict_price_limits(positions, prices, "THYAO.IS", execution)
    assert result is positions and note is None and starts == []  # önce: her çağrıda bütün günler
    assert reference_restrict(positions, prices, "THYAO.IS", execution)[1] == 0


def test_days_are_not_walked_when_no_trade_falls_on_a_locked_day(monkeypatch):
    positions = random_case(4)[0]
    changes = positions.diff().fillna(positions).ne(0).to_numpy()
    quiet = pd.Series(~changes, index=positions.index)  # pozisyonun değişmediği her gün iki yönde de kilitli
    assert quiet.sum() > 100
    starts = walks(monkeypatch)
    new, blocked = rules.block_locked_trades(positions, quiet, quiet)
    assert starts == [] and blocked == 0
    pd.testing.assert_series_equal(new, reference_block_locked_trades(positions, quiet, quiet)[0], check_exact=True)


def test_days_are_walked_only_from_the_first_blocked_trade(monkeypatch):
    index = pd.bdate_range("2022-01-03", periods=300)
    target = np.zeros(300)
    target[100:200] = 1.0  # 100. gün alım, 200. gün satım
    positions = pd.Series(target, index=index)
    up = pd.Series(np.arange(300) == 100, index=index)  # alım günü tavan
    starts = walks(monkeypatch)
    new, blocked = rules.block_locked_trades(positions, up, up & False)
    assert starts == [100] and blocked == 1  # önce: 300 günün hepsi
    assert new.iloc[100] == 0.0 and new.iloc[101] == 1.0
    pd.testing.assert_series_equal(new, reference_block_locked_trades(positions, up, up & False)[0], check_exact=True)


@pytest.mark.parametrize("execution", EXECUTIONS)
@pytest.mark.parametrize("seed", range(8))
def test_limited_positions_equal_the_old_calculation(seed, execution):
    prices = price_table(seed + 40, days=600, start="2019-06-03")
    rng = np.random.default_rng(seed)
    positions = pd.Series(rng.choice([0.0, 1.0, 0.5, -1.0], len(prices)), index=prices.index).iloc[30:]
    old, blocked = reference_restrict(positions, prices, "THYAO.IS", execution)
    new, note = rules.restrict_price_limits(positions, prices, "THYAO.IS", execution)
    pd.testing.assert_series_equal(new, old, check_exact=True)
    assert (note is None) == (blocked == 0) and (blocked == 0 or f"({blocked} gün)" in note)
    assert seed or blocked > 0  # karşılaştırma boş değil


def test_symbols_without_price_limits_are_left_alone(monkeypatch):
    prices = price_table(5, days=200)
    positions = pd.Series(1.0, index=prices.index)
    starts = walks(monkeypatch)
    assert rules.restrict_price_limits(positions, prices, "AAPL", "close") == (positions, None) and starts == []
