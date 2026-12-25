"""G-1298: açılışla işlem yapan stratejilerin (gün içi, gecelik, açılış) yarım günlük adımları daha az işle kurulur.

- `usable_opens` temiz mumlarda (düz float64 fiyat sütunları, boş günü olmayan ve çeyrekleri geri gitmeyen tarih
  dizini) gruplama ve seri adımı olmadan çalışır; kalan her girdi eski adımlardan geçer.
- `half_day_steps` açılış süzgecini sembol başına bir kez çalıştırır (eskiden iki kez): `half_days` kullandığı
  açılışları verilen `seen` sözlüğüne yazar.
- Engeli iki yönde aynı olan adımlarda (tavan/taban kilidi yok) pozisyon adım adım gezilmeden bulunur.

Sonuç bit bit aynıdır: eski kod bu dosyada `reference_*` adlarıyla durur ve rastgele ile alışılmadık girdilerde yeni
kodla karşılaştırılır. Hız testleri saniye değil iş sayar (çağrı, pandas adımı).
"""

import inspect
import sys
import warnings
from collections import Counter

import numpy as np
import pandas as pd
import pytest

from tests import test_orders_api, test_sessions, test_sessions_api
from tests.test_hiz_g1290_bolumler import COUNTERS, exact, order_client  # noqa: F401 (order_client: pytest kurulumu)
from vela.engine import sessions
from vela.engine.market_rules import has_price_limits, locked_days
from vela.engine.sessions import CLOSE_ONLY, CLOSE_STEP, COPIED_SHARE, MIN_QUARTER_DAYS, TIMINGS, _targets, half_days, usable_opens
from vela.metrics.year import CALENDAR_YEAR, days_per_year
from vela.strategies.python_strategy import compile_strategy
from vela.web.assumptions import Assumptions, HalfDays, half_day_steps
from vela.web.portfolio_measure import evaluate_universe

TIMED = ("gun_ici", "gecelik", "acilis")
CODES = {"gun_ici": test_sessions.GAP, "gecelik": test_sessions.NIGHT, "acilis": test_sessions.OPEN}


# ---------- Eski kod (G-1298'den önceki hâliyle, değiştirilmeden) ----------


def reference_usable_opens(prices: pd.DataFrame) -> pd.Series:
    opens = prices["open"].astype(float)
    close = prices["close"].astype(float)
    opens = opens.where(opens > 0)
    moved = (prices["high"].astype(float) > prices["low"].astype(float)) | (close != close.shift(1))

    def same(other: pd.Series) -> pd.Series:
        return ((opens / other - 1.0).abs() < 1e-6).where(moved)

    quarter = prices.index.year * 4 + prices.index.quarter
    copied = pd.Series(False, index=prices.index)
    suspects = [same(close)] + ([] if days_per_year(prices.index) == CALENDAR_YEAR else [same(close.shift(1))])
    for match in suspects:
        groups = match.astype(float).groupby(quarter)
        copied |= (groups.transform("mean") > COPIED_SHARE) & (groups.transform("count") >= MIN_QUARTER_DAYS)
    return opens.where(~copied)


def reference_reachable(wanted: np.ndarray, blocked_up: np.ndarray, blocked_down: np.ndarray,
                        locked: np.ndarray) -> tuple[np.ndarray, int]:
    if not (blocked_up | blocked_down).any():
        return wanted, 0
    out, current, postponed = wanted.tolist(), 0.0, 0
    for i, (target, up, down, lock) in enumerate(zip(out, blocked_up.tolist(), blocked_down.tolist(), locked.tolist())):
        if (target > current and up) or (target < current and down):
            postponed += lock
        else:
            current = target
        out[i] = current
    return np.array(out), postponed


def reference_half_days(prices: pd.DataFrame, signal: pd.Series, timing: str,
                        limits_of: str | None = None, history: pd.DataFrame | None = None) -> tuple[pd.DataFrame, pd.Series, int]:
    if timing not in TIMINGS or timing in CLOSE_ONLY:
        raise ValueError(f"Bilinmeyen işlem zamanı: {timing!r}")
    if not signal.index.equals(prices.index):
        raise ValueError("Sinyal ve fiyatlar aynı tarihlere sahip olmalıdır.")
    close = prices["close"].astype(float)
    history = prices if history is None else history
    opens = reference_usable_opens(history).reindex(prices.index)
    ok = opens.notna().to_numpy()
    target_open, target_close = _targets(signal.to_numpy(dtype=float), ok, timing)
    n = len(prices)
    wanted = np.column_stack([target_open, target_close]).ravel()
    blocked_up = np.column_stack([~ok, np.full(n, timing == "acilis")]).ravel()
    if n:
        blocked_up[0] = True
    blocked_down = blocked_up.copy()
    locked = np.zeros(2 * n, dtype=bool)
    if limits_of is not None and has_price_limits(limits_of):
        locks = [[side.reindex(prices.index, fill_value=False).to_numpy() for side in locked_days(history, kind)]
                 for kind in ("open", "close")]
        up = np.column_stack([side[0] for side in locks]).ravel()
        down = np.column_stack([side[1] for side in locks]).ravel()
        locked = up | down
        blocked_up, blocked_down = blocked_up | up, blocked_down | down
    held, postponed = reference_reachable(wanted, blocked_up, blocked_down, locked)

    open_price = opens.fillna(close.shift(1)).fillna(close)
    days = prices.index.normalize()
    index = pd.DatetimeIndex(np.column_stack([days, days + CLOSE_STEP]).ravel(), name=prices.index.name)
    steps = pd.DataFrame({"close": np.column_stack([open_price, close]).ravel()}, index=index)
    return steps, pd.Series(held, index=index), postponed


def reference_half_day_steps(prices: pd.DataFrame, close: pd.Series, signal: pd.Series, symbol: str, timing: str,
                             assumptions: Assumptions, history: pd.DataFrame) -> HalfDays:
    local, positions, postponed = reference_half_days(prices, signal, timing,
                                                      symbol if assumptions.limits == "market" else None, history)
    rate = np.repeat((close / prices["close"]).to_numpy(dtype=float), 2)
    note = (f"{symbol}: tavan/taban kuralı: {postponed} işlem kilitli açılışta ya da kapanışta yapılamadı; bir sonraki "
            "fırsata kaldı.") if postponed else None
    skipped = float(reference_usable_opens(history).reindex(prices.index).isna().mean())
    return HalfDays(local.mul(rate, axis=0), local, positions, note, skipped)


# ---------- Karşılaştırma yardımcıları ----------


def same_values(new: np.ndarray, old: np.ndarray) -> bool:
    if new.dtype != old.dtype or new.shape != old.shape:
        return False
    if new.dtype.kind in "fcbiuM":
        return new.tobytes() == old.tobytes()  # 0.0 ile -0.0 ve boş değerin türü de ayırt edilir
    return bool(pd.Series(new).equals(pd.Series(old)))


def same_index(new: pd.Index, old: pd.Index) -> bool:
    return type(new) is type(old) and new.dtype == old.dtype and new.name == old.name and bool(new.equals(old))


def same_series(new, old) -> bool:
    return (type(new) is type(old) and isinstance(old, pd.Series) and new.name == old.name and same_index(new.index, old.index)
            and same_values(new.to_numpy(), old.to_numpy()))


def same_frame(new, old) -> bool:
    return (type(new) is type(old) is pd.DataFrame and list(new.columns) == list(old.columns)
            and same_index(new.index, old.index) and all(same_series(new[name], old[name]) for name in old.columns))


def same_positions(new: tuple, old: tuple) -> bool:
    """`_reachable` çıktısı: pozisyonlar bit bit, ertelenen işlem sayısı türüyle."""
    return same_values(new[0], old[0]) and type(new[1]) is type(old[1]) and new[1] == old[1]


def same_half_days(new: tuple, old: tuple) -> bool:
    return (len(new) == len(old) == 3 and same_frame(new[0], old[0]) and same_series(new[1], old[1])
            and type(new[2]) is type(old[2]) and new[2] == old[2])


def same_steps(new: HalfDays, old: HalfDays) -> bool:
    return (type(new) is type(old) is HalfDays and same_frame(new.measured, old.measured) and same_frame(new.local, old.local)
            and same_series(new.positions, old.positions) and new.note == old.note
            and type(new.skipped) is float and exact(new.skipped) == exact(old.skipped))


def result_of(run) -> tuple:
    """Sonuç ya da hatanın türü ve metni; uyarılar gösterilmez (ayrı testte karşılaştırılır)."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            return "sonuc", run()
        except Exception as error:  # noqa: BLE001 (eski yol hangi hatayı verdiyse yeni yol da onu vermeli)
            return "hata", type(error), str(error)


def warnings_from(run) -> list[tuple]:
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            run()
        except Exception:  # noqa: BLE001, S110 (hata `result_of` ile karşılaştırılır)
            pass
    return sorted({(item.category.__name__, str(item.message)) for item in caught})


def same_result(new: tuple, old: tuple, same) -> bool:
    if new[0] != old[0]:
        return False
    return new[1:] == old[1:] if old[0] == "hata" else bool(same(new[1], old[1]))


SERIES_STEPS = ("groupby", "where", "shift", "astype", "abs", "reindex", "fillna", "isna", "notna")


def series_steps(run) -> Counter:
    """`run` çalışırken hangi pandas seri adımı kaç kez çalıştı."""
    seen: Counter = Counter()
    with pytest.MonkeyPatch.context() as patch:
        for name in SERIES_STEPS:
            real = getattr(pd.Series, name)

            def counting(self, *args, _real=real, _name=name, **kwargs):
                seen[_name] += 1
                return _real(self, *args, **kwargs)

            patch.setattr(pd.Series, name, counting)
        run()
    return seen


# ---------- Rastgele mumlar ----------

ZONES = [None, None, None, None, "Europe/Istanbul", None, "America/New_York"]
LENGTHS = [1, 2, 3, 11, 40, 130, 400, 900]


def candles(seed: int, days: int | None = None) -> pd.DataFrame:
    """Rastgele mumlar: açılışı kapanışın ya da dünkü kapanışın kopyası olan dönemler, sadece kapanışı olan dönemler,
    oynamayan günler, eksik açılışlar, eşiğin hemen altında ve üstünde farklar, tavan/taban günleri."""
    rng = np.random.default_rng(seed)
    n = days or int(rng.choice(LENGTHS))
    start = pd.Timestamp("2014-06-02") + pd.Timedelta(days=int(rng.integers(0, 3200)))
    index = pd.date_range(start, periods=n, name="date") if seed % 5 == 0 else pd.bdate_range(start, periods=n, name="date")
    if ZONES[seed % len(ZONES)]:
        index = index.tz_localize(ZONES[seed % len(ZONES)])
    if seed % 11 == 4:
        index = index.as_unit("s")
    moves = rng.normal(0.0003, 0.02, n)
    jump = rng.random(n) < (0.03 if seed % 3 == 1 else 0.0)  # tavan / taban: en az %19 hareket, fiyat günün ucunda
    moves = np.where(jump, np.log(rng.choice([1.21, 0.79], n)), moves)
    moves = np.where(rng.random(n) < 0.04, 0.0, moves)  # oynamayan gün
    close = 50 * np.exp(np.cumsum(moves))
    previous = np.concatenate([[50.0], close[:-1]])
    still = close == previous
    opens = previous * (1 + rng.normal(0, 0.01, n))
    gap = rng.random(n) < (0.03 if seed % 3 == 1 else 0.0)  # açılışta tavan / taban
    opens = np.where(gap, previous * rng.choice([1.21, 0.79], n), opens)
    period = rng.integers(0, 7, n // 40 + 1).repeat(40)[:n]  # 40 günlük dönemler: 4 ve 5 kopya, 6 sadece kapanış
    hit = rng.random(n) < rng.choice([0.3, 0.45, 0.7, 1.0])
    opens = np.where((period == 4) & hit, close, opens)
    opens = np.where((period == 5) & hit, previous, opens)
    opens = np.where(rng.random(n) < 0.03, close * (1 + rng.choice([5e-7, 2e-6], n)), opens)  # eşik 1e-6
    wide = np.where(jump | gap, 0.0, np.abs(rng.normal(0, 0.004, n)))
    high, low = np.maximum(opens, close) * (1 + wide), np.minimum(opens, close) * (1 - wide)
    flat = (period == 6) | still
    opens, high, low = (np.where(flat, close, column) for column in (opens, high, low))
    opens = np.where(rng.random(n) < 0.02, rng.choice([0.0, np.nan, -1.0], n), opens)
    if seed % 13 == 5 and n > 3:
        close = close.copy()
        close[n // 2] = np.nan
    return pd.DataFrame({"open": opens, "high": high, "low": low, "close": close, "volume": 1000.0}, index=index)


def plain(days: pd.DatetimeIndex, seed: int = 0) -> pd.DataFrame:
    """Kopyası, eksiği ve oynamayan günü olmayan mumlar; sınır durumları bunun üstüne kurulur."""
    rng = np.random.default_rng(seed)
    close = 50 * np.exp(np.cumsum(rng.normal(0.0003, 0.02, len(days))))
    opens = np.concatenate([[50.0], close[:-1]]) * (1 + rng.normal(0, 0.01, len(days)))
    return pd.DataFrame({"open": opens, "high": np.maximum(opens, close) * 1.004, "low": np.minimum(opens, close) * 0.996,
                         "close": close, "volume": 1000.0}, index=days.rename("date"))


def edge_candles() -> dict[str, pd.DataFrame]:
    """Kuralın sınırları: tam 10 günlük çeyrek, tam %40 pay, eşiğin iki yanı, çeyreğin saat dilimine göre değişen ilk günü."""
    spring = pd.bdate_range("2021-04-05", periods=30)  # tek çeyrek
    copy = plain(spring)
    copy["open"] = copy["close"]
    tokyo = plain(pd.bdate_range("2021-01-04", "2021-04-14", tz="Asia/Tokyo"))  # ikinci çeyrekte tam 10 gün
    second = tokyo.index.quarter == 2
    assert second.sum() == 10
    tokyo.loc[second, "open"] = tokyo.loc[second, "close"]
    march = plain(pd.bdate_range("2021-03-18", "2021-05-31"))  # ilk çeyrekte tam 10 gün; ilki dört fiyatı aynı
    first = march.index.quarter == 1
    assert first.sum() == 10
    march.loc[first, "open"] = march.loc[first, "close"]
    march.iloc[0, :3] = march["close"].iloc[0]
    still = plain(spring)
    still["close"] = 50.0
    still["open"], still["high"], still["low"] = 50.0, 51.0, 49.0
    share = plain(spring[:25], 3)  # 20 oynayan günün 8'i kopya (tam %40) ve 5 oynamayan gün
    for day in (5, 10, 15, 20, 24):
        share.iloc[day, :4] = share["close"].iloc[day - 1]
    for day in (1, 2, 3, 4, 6, 7, 8, 9):
        share.iloc[day, 0] = share["close"].iloc[day]
    missing = plain(spring, 4)
    lost = pd.DatetimeIndex([pd.NaT] * 15 + list(spring[15:]), name="date")
    return {
        "on gun kopya": copy.iloc[:10],
        "dokuz gun kopya": copy.iloc[:9],
        "dilimli ceyrekte on gun kopya": tokyo,
        "ilk gunu duz ceyrekte on gun kopya": march,
        "kapanisi hic degismeyen": still,
        "tam yuzde kirk kopya ve oynamayan gunler": share,
        "esigin hemen altinda fark": copy.assign(open=copy["close"] * (1 + 5e-7)),
        "esigin hemen ustunde fark": copy.assign(open=copy["close"] * (1 + 2e-6)),
        "basta bos gunler": missing.assign(open=np.where(np.arange(30) < 15, missing["close"], missing["open"])).set_axis(lost),
    }


def suspects_of(prices: pd.DataFrame) -> int:
    """Eski yolun gruplama sayısı: her gün açık piyasada (kripto) yalnız kapanışın kopyası aranır."""
    return 1 if days_per_year(prices.index) == CALENDAR_YEAR else 2


# ---------- 1. Kullanılabilir açılışlar ----------


@pytest.mark.parametrize("seed", range(240))
def test_random_candles_get_bit_identical_usable_opens(seed):
    prices = candles(seed)
    assert same_series(usable_opens(prices), reference_usable_opens(prices))


def test_random_candles_cover_copied_quarters_both_calendars_and_missing_opens():
    seen: Counter = Counter()
    for seed in range(240):
        prices = candles(seed)
        raw = prices["open"].where(prices["open"] > 0)
        opens = reference_usable_opens(prices)
        dropped = int((raw.notna() & opens.isna()).sum())
        seen["kopya ceyrek"] += dropped > 0
        seen["kopyasi olmayan"] += dropped == 0 and len(prices) >= 130
        seen["kalan acilis"] += dropped > 0 and bool(opens.notna().any())
        seen["eksik acilis"] += bool(raw.isna().any())
        seen["her gun"] += suspects_of(prices) == 1
        seen["hafta ici"] += suspects_of(prices) == 2 and len(prices) >= 130
        seen["saat dilimli"] += prices.index.tz is not None
        seen["saniye birimli"] += prices.index.unit == "s"
        seen["bos kapanis"] += bool(prices["close"].isna().any())
    assert all(seen[name] >= 5 for name in ("kopya ceyrek", "kopyasi olmayan", "kalan acilis", "eksik acilis", "her gun",
                                            "hafta ici", "saat dilimli", "saniye birimli", "bos kapanis")), seen


def odd_candles() -> dict[str, pd.DataFrame]:
    base = candles(2, 200)
    assert base.index.tz is None and base.index.unit != "s" and suspects_of(base) == 2
    assert reference_usable_opens(base).isna().sum() > base["open"].where(base["open"] > 0).isna().sum()  # kopya çeyrek var
    one = np.ones(len(base))
    shuffled = np.random.default_rng(1).permutation(len(base))
    gapped = base.index.to_series().reset_index(drop=True)
    gapped[5] = pd.NaT
    quarter = np.asarray(base.index.year * 4 + base.index.quarter)
    inside = np.flatnonzero(quarter == quarter[100])  # tek çeyreğin günleri: sırası karışsa da çeyrek geri gitmez
    every_day = pd.date_range("2021-01-01", periods=200, name="date")
    stale = base.assign(open=base["close"].shift(1).fillna(50.0))  # açılış hep dünkü kapanış
    return {
        "bos": base.iloc[:0],
        "tek gun": base.iloc[:1],
        "iki gun": base.iloc[:2],
        "tamsayi fiyat": (base[["open", "high", "low", "close"]] * 100).round().fillna(0).astype("int64"),
        "float32": base.astype({"open": "float32"}),
        "float32 kapanis": base.astype({"close": "float32"}),
        "nesne sutun": base.astype({"open": object}),
        "nesne en yuksek": base.astype({"high": object}),
        "metin fiyat": base.assign(open="x"),
        "maskeli": base.astype({"low": "Float64"}),
        "maskeli bos": base.assign(open=base["open"].astype("Float64").mask(base.index.day == 7)),
        "sonsuz": base.assign(open=np.where(base.index.day == 3, np.inf, base["open"])),
        "sifir kapanis": base.assign(close=np.where(base.index.day == 9, 0.0, base["close"])),
        "eksi kapanis": base.assign(close=np.where(base.index.day == 9, -5.0, base["close"])),
        "bos en yuksek": base.assign(high=np.where(base.index.day < 12, np.nan, base["high"])),
        "hep bos acilis": base.assign(open=np.nan),
        "hep sifir": base.assign(open=0.0, high=0.0, low=0.0, close=0.0),
        "bos gun": base.set_axis(pd.DatetimeIndex(gapped, name="date")),
        "ters sira": base.iloc[::-1],
        "karisik sira": base.iloc[shuffled],
        "tekrarli gun": base.set_axis(base.index[(np.arange(len(base)) // 2) * 2]),
        "ayni ceyrekte karisik": base.iloc[np.random.default_rng(2).permutation(inside)],
        "saat dilimli": base.tz_localize("Asia/Tokyo"),
        "saatli": base.set_axis(base.index + pd.Timedelta(hours=17, minutes=30)),
        "milisaniye birimli": base.set_axis(base.index.as_unit("ms")),
        "adsiz dizin": base.rename_axis(None),
        "tarihsiz": base.reset_index(drop=True),
        "metin dizin": base.set_axis(base.index.strftime("%Y-%m-%d")),
        "donem dizinli": base.set_axis(base.index.to_period("D")),
        "acilis yok": base.drop(columns="open"),
        "en dusuk yok": base.drop(columns="low"),
        "cift acilis": pd.concat([base, base[["open"]]], axis=1),
        "fazla sutun": base.assign(ek=one),
        "yalniz dort fiyat": base[["close", "low", "high", "open"]],
        "sadece kapanis": base.assign(open=base["close"], high=base["close"], low=base["close"]),
        "her gun": candles(10, 200),
        "hafta ici dunku kapanisin kopyasi": stale,
        "her gun dunku kapanisin kopyasi": stale.set_axis(every_day),  # kriptoda gerçektir (G-1471): açılışlar kalır
        "nesne hacim": base.astype({"volume": object}).assign(ek="x"),  # kural yalnız dört fiyat sütununa bakar
        "bool sutun": base.assign(high=True),
        **edge_candles(),
    }


@pytest.mark.parametrize("name", list(odd_candles()))
def test_odd_candles_give_the_same_usable_opens_or_the_same_error(name):
    prices = odd_candles()[name]
    assert same_result(result_of(lambda: usable_opens(prices)), result_of(lambda: reference_usable_opens(prices)), same_series)


@pytest.mark.parametrize("name", list(odd_candles()))
def test_odd_candles_raise_the_same_warnings(name):
    prices = odd_candles()[name]
    assert warnings_from(lambda: usable_opens(prices)) == warnings_from(lambda: reference_usable_opens(prices))


def test_odd_candles_cover_results_and_errors():
    kinds = Counter(result_of(lambda prices=prices: reference_usable_opens(prices))[0] for prices in odd_candles().values())
    assert kinds["sonuc"] >= 20 and kinds["hata"] >= 5, kinds


CLEAN = [seed for seed in range(80) if len(candles(seed)) >= 130 and not candles(seed)["close"].isna().any()][:16]


@pytest.mark.parametrize("seed", CLEAN)
def test_clean_candles_get_their_usable_opens_without_a_grouping_or_series_step(seed):
    prices = candles(seed)
    assert series_steps(lambda: usable_opens(prices)) == {}
    old = series_steps(lambda: reference_usable_opens(prices))
    assert old["groupby"] == suspects_of(prices) and old["where"] >= 3 and old["astype"] >= 5, old


def test_clean_candles_cover_every_zone_unit_and_calendar():
    frames = [candles(seed) for seed in CLEAN]
    assert len(frames) == 16
    assert {frame.index.tz is None for frame in frames} == {True, False}
    assert {frame.index.unit for frame in frames} >= {"s"} and {suspects_of(frame) for frame in frames} == {1, 2}


@pytest.mark.parametrize("name", ["tek gun", "nesne hacim", "saat dilimli", "saatli", "milisaniye birimli", "adsiz dizin",
                                  "fazla sutun", "yalniz dort fiyat", "sonsuz", "sifir kapanis", "bos en yuksek",
                                  "hep bos acilis", "sadece kapanis", "her gun", "tekrarli gun", "ayni ceyrekte karisik",
                                  "hafta ici dunku kapanisin kopyasi", "her gun dunku kapanisin kopyasi",
                                  *[name for name in edge_candles() if name != "basta bos gunler"]])
def test_candles_inside_the_rule_take_the_short_path(name):
    prices = odd_candles()[name]
    assert "groupby" not in series_steps(lambda: usable_opens(prices))


@pytest.mark.parametrize("name", ["tamsayi fiyat", "float32", "float32 kapanis", "nesne sutun", "nesne en yuksek", "maskeli",
                                  "maskeli bos", "bos gun", "ters sira", "karisik sira", "donem dizinli", "bool sutun",
                                  "basta bos gunler"])
def test_candles_outside_the_rule_still_take_the_old_steps(name):
    prices = odd_candles()[name]
    assert series_steps(lambda: usable_opens(prices))["groupby"] == suspects_of(prices)


@pytest.mark.parametrize("name", ["fazla sutun", "bos gun", "tamsayi fiyat", "karisik sira", "saat dilimli"])
def test_usable_opens_leave_the_candles_untouched(name):
    prices = odd_candles()[name]
    before = prices.copy(deep=True)
    opens = usable_opens(prices)
    opens.iloc[:] = -1.0  # dönen seri çağıranındır: mumlara ya da sonraki çağrıya dokunmaz
    assert same_frame(prices, before) and same_series(usable_opens(prices), reference_usable_opens(before))


# ---------- 2. Engelli adımlar ----------

LEVELS = np.array([-1.0, -0.5, -0.0, 0.0, 0.5, 1.0])


def random_blocks(seed: int) -> tuple[np.ndarray, np.ndarray]:
    """Hedef pozisyonlar ve iki yönde aynı engeller (açılışı kullanılamayan gün, yalnız açılışta işlem)."""
    rng = np.random.default_rng(seed)
    n = int(rng.integers(1, 300))
    wanted = rng.choice(LEVELS, n, p=[0.15, 0.05, 0.2, 0.3, 0.05, 0.25])
    if seed % 3 == 0:
        wanted = np.repeat(rng.choice(LEVELS, n // 5 + 1), 5)[:n]
    blocked = rng.random(n) < rng.choice([0.05, 0.3, 0.6, 0.95])
    blocked[0] = blocked[0] or bool(seed % 2)
    return wanted, blocked


def filled_forward(wanted: np.ndarray, blocked: np.ndarray) -> np.ndarray:
    """Akla ilk gelen kısa yol: engelli adımda son engelsiz adımın hedefi. 0.0 ile -0.0'ı karıştırır."""
    free = np.maximum.accumulate(np.where(blocked, -1, np.arange(len(wanted))))
    return np.where(free >= 0, wanted[free], 0.0)


@pytest.mark.parametrize("seed", range(240))
def test_random_blocks_that_are_the_same_in_both_directions_give_bit_identical_positions(seed):
    wanted, blocked = random_blocks(seed)
    none = np.zeros(len(wanted), dtype=bool)
    new = sessions._reachable(wanted.copy(), blocked.copy(), blocked.copy(), none)
    assert same_positions(new, reference_reachable(wanted, blocked, blocked.copy(), none))


def test_random_blocks_cover_signed_zeros_that_a_plain_forward_fill_gets_wrong():
    seen: Counter = Counter()
    for seed in range(240):
        wanted, blocked = random_blocks(seed)
        old = reference_reachable(wanted, blocked, blocked.copy(), np.zeros(len(wanted), dtype=bool))[0]
        seen["engelsiz"] += not blocked.any()
        seen["engelli"] += bool(blocked.any())
        seen["tasinan"] += bool((old != wanted).any())
        seen["isaretli sifir"] += old.tobytes() != filled_forward(wanted, blocked).tobytes()
        assert np.array_equal(old, filled_forward(wanted, blocked))  # sayı olarak aynı; fark yalnız sıfırın işaretinde
    assert seen["engelli"] >= 200 and seen["engelsiz"] >= 1 and seen["tasinan"] >= 150 and seen["isaretli sifir"] >= 60, seen


def odd_blocks() -> dict[str, tuple]:
    wanted = np.array([0.0, 1.0, 1.0, 0.0, -1.0, -1.0, 1.0, 0.0, 0.0, 1.0, -1.0, 0.0])
    same = np.array([1, 0, 1, 1, 0, 1, 1, 1, 0, 1, 1, 0], dtype=bool)
    none, every = np.zeros(len(wanted), dtype=bool), np.ones(len(wanted), dtype=bool)
    empty = np.zeros(0, dtype=bool)
    gaps = wanted.copy()
    gaps[[2, 6]] = np.nan
    zeros = np.array([-0.0, 0.0, -0.0, 1.0, -0.0, -0.0, 0.0, 0.0, -0.0, 1.0, 0.0, -0.0])
    return {
        "engel yok": (wanted, none, none, none),
        "bos": (np.zeros(0), empty, empty, empty),
        "tek adim engelli": (np.array([1.0]), every[:1], every[:1], none[:1]),
        "tek adim engelsiz": (np.array([1.0]), none[:1], none[:1], none[:1]),
        "hepsi engelli": (wanted, every, every, none),
        "hepsi engelli sifir hedef": (np.zeros(12), every, every, none),
        "ayni engel": (wanted, same, same.copy(), none),
        "ayni engel kilit sayilir": (wanted, same, same.copy(), same & (np.arange(len(wanted)) % 2 == 0)),
        "ayni engel kilit baska adimda": (wanted, same, same.copy(), ~same),
        "yalniz alim engelli": (wanted, same, none, none),
        "yalniz satim engelli": (wanted, none, same, same),
        "tek adimda fark": (wanted, same, same ^ (np.arange(len(wanted)) == 7), none),
        "farkli engeller": (wanted, same, np.roll(same, 1), np.roll(same, 2)),
        "bos hedef": (gaps, same, same.copy(), none),
        "bos hedef engelsiz adimda": (gaps, ~same, ~same, none),
        "eksi sifir": (zeros, same, same.copy(), none),
        "eksi sifir ters engel": (zeros, ~same, ~same, none),
        "yarim boyut": (wanted * 0.5, same, same.copy(), none),
        "sonsuz hedef": (np.where(wanted > 0, np.inf, wanted), same, same.copy(), none),
        "tamsayi hedef": (wanted.astype(int), same, same.copy(), none),
        "tamsayi hedef hepsi engelli": (wanted.astype(int), every, every, none),
        "float32 hedef": (wanted.astype(np.float32), same, same.copy(), none),
    }


@pytest.mark.parametrize("name", list(odd_blocks()))
def test_odd_blocks_give_the_same_positions_and_postponed_count(name):
    wanted, up, down, locked = odd_blocks()[name]
    new = sessions._reachable(wanted.copy(), up.copy(), down.copy(), locked.copy())
    assert same_positions(new, reference_reachable(wanted, up, down, locked))


@pytest.mark.parametrize("seed", range(60))
def test_random_blocks_with_price_limits_give_the_same_positions_and_postponed_count(seed):
    wanted, blocked = random_blocks(seed)
    rng = np.random.default_rng(seed + 500)
    up, down = (rng.random(len(wanted)) < 0.1 for _ in range(2))
    if seed % 4 == 0:
        down = up.copy()  # iki yönde de kilitli adımlar: engel aynı ama ertelenen işlem sayılır
    new = sessions._reachable(wanted.copy(), blocked | up, blocked | down, up | down)
    assert same_positions(new, reference_reachable(wanted, blocked | up, blocked | down, up | down))


def walked(run) -> int:
    """`run` çalışırken pozisyonlar kaç kez adım adım gezildi."""
    real = getattr(sessions, "_stepwise", None)
    assert real is not None, "adım adım gezen döngü `sessions._stepwise` adında ayrı bir işlev olmalı"
    calls = []
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(sessions, "_stepwise", lambda *args: calls.append(1) or real(*args))
        run()
    return len(calls)


@pytest.mark.parametrize("name", ["hepsi engelli", "hepsi engelli sifir hedef", "ayni engel", "eksi sifir", "eksi sifir ters engel",
                                  "yarim boyut", "sonsuz hedef", "tek adim engelli", "engel yok", "bos"])
def test_blocks_that_are_the_same_in_both_directions_are_not_walked_step_by_step(name):
    wanted, up, down, locked = odd_blocks()[name]
    assert walked(lambda: sessions._reachable(wanted, up, down, locked)) == 0


@pytest.mark.parametrize("name", ["ayni engel kilit sayilir", "ayni engel kilit baska adimda", "yalniz alim engelli",
                                  "yalniz satim engelli", "tek adimda fark", "farkli engeller", "bos hedef",
                                  "bos hedef engelsiz adimda", "tamsayi hedef", "tamsayi hedef hepsi engelli", "float32 hedef"])
def test_blocks_outside_the_rule_are_still_walked_step_by_step(name):
    wanted, up, down, locked = odd_blocks()[name]
    assert walked(lambda: sessions._reachable(wanted, up, down, locked)) == 1


def test_unblocked_targets_are_still_handed_back_as_they_are():
    wanted, up, down, locked = odd_blocks()["engel yok"]
    held, postponed = sessions._reachable(wanted, up, down, locked)
    assert held is wanted and postponed == 0 and type(postponed) is int


@pytest.mark.parametrize("name", ["ayni engel", "eksi sifir", "farkli engeller", "bos hedef"])
def test_positions_are_a_new_array_and_the_inputs_stay_untouched(name):
    wanted, up, down, locked = odd_blocks()[name]
    before = tuple(item.copy() for item in (wanted, up, down, locked))
    held, _ = sessions._reachable(wanted, up, down, locked)
    assert held is not wanted and not np.shares_memory(held, wanted)
    assert all(same_values(now, old) for now, old in zip((wanted, up, down, locked), before))


# ---------- 3. Yarım günlük adımlar ----------

SYMBOLS = [None, "GARAN.IS", "AAPL"]  # tavan/taban kuralı: yok, BIST hissesi (kilitli adımlar), kuralı olmayan piyasa


def signal_for(prices: pd.DataFrame, seed: int) -> pd.Series:
    rng = np.random.default_rng(seed + 1000)
    n = len(prices)
    kind = seed % 6
    values = rng.choice([-1.0, 0.0, 1.0], n, p=[0.2, 0.4, 0.4])
    if kind == 1:
        values = np.repeat(rng.choice([-1.0, 0.0, 1.0], n // 7 + 1), 7)[:n]  # günlerce taşınan pozisyon
    if kind == 2:
        return pd.Series(rng.random(n) < 0.5, index=prices.index)  # koşul: doğru / yanlış
    if kind == 3:
        values = rng.choice([-1.0, -0.0, 0.0, 0.5, 1.0], n)
    if kind == 4:
        return pd.Series(rng.integers(-1, 2, n), index=prices.index)  # tamsayı
    if kind == 5 and seed % 4 == 1:
        values[rng.random(n) < 0.05] = np.nan
    return pd.Series(values, index=prices.index)


def case(seed: int) -> dict:
    """Mumlar, sinyal, tavan/taban sembolü ve (bazı tohumlarda) dönemi kesilmiş mumların bütün geçmişi."""
    history = candles(seed)
    prices, whole = history, None
    if len(history) >= 130 and seed % 4 >= 2:
        prices, whole = history.iloc[len(history) // 3 + seed % 50:], history
    return {"prices": prices, "signal": signal_for(prices, seed), "limits_of": SYMBOLS[seed % 3], "history": whole}


def with_opens(*args) -> tuple:
    """`half_days`'in üç çıktısı ve `seen` sözlüğüne yazdığı açılışlar."""
    assert "seen" in inspect.signature(half_days).parameters, "`half_days` kullandığı açılışları `seen` sözlüğüne yazmalı"
    seen: dict = {}
    out = half_days(*args, *(None,) * (5 - len(args)), seen)
    assert list(seen) == ["opens"]
    return (*out, seen["opens"])


@pytest.mark.parametrize("timing", TIMED)
@pytest.mark.parametrize("seed", range(120))
def test_random_half_days_equal_the_old_steps(seed, timing):
    given = case(seed)
    args = (given["prices"], given["signal"], timing, given["limits_of"], given["history"])
    new, old = result_of(lambda: half_days(*args)), result_of(lambda: reference_half_days(*args))
    assert same_result(new, old, same_half_days)


def test_random_half_days_cover_locks_cut_periods_unusable_opens_and_errors():
    seen: Counter = Counter()
    for seed in range(120):
        given = case(seed)
        for timing in TIMED:
            old = result_of(lambda: reference_half_days(given["prices"], given["signal"], timing, given["limits_of"], given["history"]))
            seen[old[0]] += 1
            if old[0] == "sonuc":
                steps, positions, postponed = old[1]
                seen["ertelenen"] += postponed > 0
                seen["kesik donem"] += given["history"] is not None
                seen["pozisyonlu"] += bool((positions != 0).any())
                seen["kilit kuralli"] += given["limits_of"] == "GARAN.IS"
                seen[f"pozisyonlu {timing}"] += bool((positions != 0).any())
        opens = reference_usable_opens(given["prices"] if given["history"] is None else given["history"])
        seen["acilisi kullanilamayan"] += bool(opens.reindex(given["prices"].index).isna().any())
    assert seen["sonuc"] >= 300 and seen["hata"] >= 5, seen
    assert all(seen[name] >= 12 for name in ("ertelenen", "kesik donem", "kilit kuralli", "acilisi kullanilamayan")), seen
    assert all(seen[f"pozisyonlu {timing}"] >= 60 for timing in TIMED), seen


@pytest.mark.parametrize("timing", TIMED)
@pytest.mark.parametrize("seed", range(0, 120, 3))
def test_half_days_also_hand_out_the_opens_they_used(seed, timing):
    given = case(seed)
    args = (given["prices"], given["signal"], timing, given["limits_of"], given["history"])
    new, old = result_of(lambda: with_opens(*args)), result_of(lambda: reference_half_days(*args))
    if old[0] == "hata":
        assert new == old
        return
    history = given["prices"] if given["history"] is None else given["history"]
    assert len(new[1]) == 4 and same_half_days(new[1][:3], old[1])
    assert same_series(new[1][3], reference_usable_opens(history).reindex(given["prices"].index))


@pytest.mark.parametrize("timing,message", [("kapanis", "Bilinmeyen işlem zamanı: 'kapanis'"), ("sabah", "Bilinmeyen işlem zamanı: 'sabah'"),
                                            (None, "Bilinmeyen işlem zamanı: None")])
def test_unknown_timing_is_refused_before_any_price_is_read(timing, message):
    prices = candles(8, 200).drop(columns="open")  # açılış sütunu yok: süzgeç çalışsaydı başka hata verirdi
    signal = pd.Series(1.0, index=prices.index)
    for run in (half_days, with_opens, reference_half_days):
        with pytest.raises(ValueError, match=message):
            run(prices, signal, timing)


@pytest.mark.parametrize("timing", TIMED)
def test_signal_on_other_days_is_refused_before_any_price_is_read(timing):
    prices = candles(8, 200).drop(columns="open")
    signal = pd.Series(1.0, index=prices.index[:-1])
    for run in (half_days, with_opens, reference_half_days):
        with pytest.raises(ValueError, match="Sinyal ve fiyatlar aynı tarihlere sahip olmalıdır."):
            run(prices, signal, timing)


def measured_close(prices: pd.DataFrame, seed: int) -> pd.Series:
    """Ölçülen kapanış: yerel kapanışın kendisi ya da günlük kurla çevrilmişi."""
    if seed % 3 == 0:
        return prices["close"]
    rate = 2.0 * np.exp(np.cumsum(np.random.default_rng(seed + 2000).normal(0.0004, 0.006, len(prices))))
    return prices["close"] * rate


@pytest.mark.parametrize("timing", TIMED)
@pytest.mark.parametrize("seed", range(120))
def test_random_half_day_steps_equal_the_old_ones(seed, timing):
    given = case(seed)
    prices, history = given["prices"], given["prices"] if given["history"] is None else given["history"]
    symbol = given["limits_of"] or "MSFT"
    assumptions = Assumptions(limits="market" if seed % 4 else "none")
    args = (prices, measured_close(prices, seed), given["signal"], symbol, timing, assumptions, history)
    new, old = result_of(lambda: half_day_steps(*args)), result_of(lambda: reference_half_day_steps(*args))
    assert same_result(new, old, same_steps)


def test_random_half_day_steps_cover_notes_skipped_days_and_other_currencies():
    seen: Counter = Counter()
    for seed in range(120):
        given = case(seed)
        prices, history = given["prices"], given["prices"] if given["history"] is None else given["history"]
        args = (prices, measured_close(prices, seed), given["signal"], given["limits_of"] or "MSFT", "acilis",
                Assumptions(limits="market" if seed % 4 else "none"), history)
        old = result_of(lambda: reference_half_day_steps(*args))
        seen[old[0]] += 1
        if old[0] == "sonuc":
            seen["notlu"] += old[1].note is not None
            seen["atlanan gunlu"] += 0 < old[1].skipped < 1
            seen["hepsi atlanan"] += old[1].skipped == 1
            seen["atlanan gunsuz"] += old[1].skipped == 0
            seen["kurla cevrilen"] += not same_frame(old[1].measured, old[1].local)
    assert seen["sonuc"] >= 100 and all(seen[name] >= 5 for name in ("notlu", "atlanan gunlu", "hepsi atlanan", "atlanan gunsuz",
                                                                    "kurla cevrilen")), seen


def filter_runs(run) -> int:
    """`run` çalışırken açılış süzgeci (`usable_opens`) bu süreçte kaç kez çalıştı."""
    calls = []
    current = sessions.usable_opens

    def counting(prices):
        calls.append(len(prices))
        return current(prices)

    with pytest.MonkeyPatch.context() as patch:
        for name, module in list(sys.modules.items()):
            if name.startswith("vela.") and getattr(module, "usable_opens", None) is current:
                patch.setattr(module, "usable_opens", counting)
        run()
    return len(calls)


@pytest.mark.parametrize("timing", TIMED)
@pytest.mark.parametrize("seed", [2, 7, 10, 22, 34])
def test_half_day_steps_run_the_open_filter_once(seed, timing):
    given = case(seed)
    prices, history = given["prices"], given["prices"] if given["history"] is None else given["history"]
    args = (prices, measured_close(prices, seed), given["signal"], given["limits_of"] or "MSFT", timing, Assumptions(), history)
    assert result_of(lambda: reference_half_day_steps(*args))[0] == "sonuc"
    assert filter_runs(lambda: half_day_steps(*args)) == 1
    assert filter_runs(lambda: half_days(*args[:1], given["signal"], timing, None, history)) == 1


@pytest.mark.parametrize("timing", TIMED)
def test_half_day_steps_of_clean_candles_never_walk_step_by_step_without_price_limits(timing):
    prices = candles(8, 400)
    signal = signal_for(prices, 0)
    assert walked(lambda: half_day_steps(prices, prices["close"], signal, "AAPL", timing, Assumptions(limits="market"), prices)) == 0
    assert walked(lambda: half_day_steps(prices, prices["close"], signal, "GARAN.IS", timing, Assumptions(), prices)) == 0


@pytest.mark.parametrize("timing", TIMED)
@pytest.mark.parametrize("seed", [2, 7, 10, 22])
def test_half_day_steps_leave_their_inputs_untouched(seed, timing):
    given = case(seed)
    prices, history = given["prices"], given["prices"] if given["history"] is None else given["history"]
    close, signal = measured_close(prices, seed).copy(), given["signal"]
    before = (prices.copy(deep=True), history.copy(deep=True), close.copy(deep=True), signal.copy(deep=True))
    half_day_steps(prices, close, signal, "GARAN.IS", timing, Assumptions(limits="market"), history)
    assert same_frame(prices, before[0]) and same_frame(history, before[1])
    assert same_series(close, before[2]) and same_series(signal, before[3])


# ---------- 4. Uygulama: eski kodla aynı cevap ----------


def use_old_code(monkeypatch) -> Counter:
    """Uygulamanın bütün yolları eski işlevleri kullansın (ad, onu alan her modülde değişir); çağrıları sayar."""
    calls: Counter = Counter()

    def counting(name, function):
        def run(*args, **kwargs):
            calls[name] += 1
            return function(*args, **kwargs)
        return run

    olds = {"usable_opens": (sessions.usable_opens, counting("usable_opens", reference_usable_opens)),
            "half_days": (sessions.half_days, counting("half_days", reference_half_days)),
            "half_day_steps": (half_day_steps, counting("half_day_steps", reference_half_day_steps)),
            "_reachable": (sessions._reachable, counting("_reachable", reference_reachable))}
    for module_name, module in list(sys.modules.items()):
        if module_name.startswith("vela."):
            for name, (current, old) in olds.items():
                if getattr(module, name, None) is current:
                    monkeypatch.setattr(module, name, old)
    return calls


def test_the_switch_to_the_old_code_reaches_every_module(monkeypatch):
    news = {"usable_opens": sessions.usable_opens, "half_days": sessions.half_days, "half_day_steps": half_day_steps,
            "_reachable": sessions._reachable}
    use_old_code(monkeypatch)
    holders = [(module_name, name) for module_name, module in sys.modules.items() if module_name.startswith("vela.")
               for name, new in news.items() if getattr(module, name, None) is new]
    assert holders == [] and sessions.usable_opens is not news["usable_opens"], holders


@pytest.fixture
def session_client(tmp_path, monkeypatch):
    """Açılışla işlem yapan kodu tek testte ve araştırmada ölçen uygulama: `tests.test_sessions_api`nin kurulumu."""
    return test_sessions_api.client.__wrapped__(tmp_path, monkeypatch)


def workshop_result(client, **body) -> dict:
    candidate = test_sessions_api.research(client, source="kendi", **body)[0]
    assert candidate["error"] is None, candidate["error"]
    return candidate["result"]


def single_result(client, **body) -> dict:
    answer = test_sessions_api.single(client, **body)
    assert answer.status_code == 200, answer.text
    return {key: value for key, value in answer.json().items() if key not in COUNTERS}


@pytest.mark.parametrize("seed", [8, 21, 30, 43])
@pytest.mark.parametrize("timing", TIMED)
def test_strategy_code_sees_the_same_prepared_opens_and_gives_the_same_positions(monkeypatch, seed, timing):
    prices = candles(seed, 400)
    strategy = compile_strategy(CODES[timing].replace('"d": 0.02', '"d": 0.0'))
    new = strategy.prepared(prices)
    calls = use_old_code(monkeypatch)
    old = strategy.prepared(prices)
    assert calls["usable_opens"] == 1 and same_frame(new, old) and same_series(strategy.positions(new), strategy.positions(old))
    assert new["open"].isna().any() and (strategy.positions(new) != 0).any()


@pytest.mark.parametrize("assumptions", [{}, {"cash": "rate"}, {"currency": "USD"},
                                         {"limits": "market", "shorts": "market", "costs": "market"}])
@pytest.mark.parametrize("timing", TIMED)
def test_workshop_answer_of_a_timed_strategy_equals_the_one_with_the_old_code(monkeypatch, session_client, timing, assumptions):
    body = {"code": CODES[timing].replace('"d": 0.02', '"d": 0.0'), "symbols": ["AAPL", "GARAN.IS"], "assumptions": assumptions}
    new = workshop_result(session_client, **body)
    calls = use_old_code(monkeypatch)
    old = workshop_result(session_client, **body)
    assert calls["half_day_steps"] == 2 and exact(new) == exact(old)  # sembol başına bir kez
    assert new["timing"] == timing and new["metrics"]["trades"] > 0


@pytest.mark.parametrize("options", [{}, {"cash": "rate"}, {"currency": "USD"}, {"costs": "liquidity"}, {"execution": "next_open"},
                                     {"limits": "market", "shorts": "market", "costs": "market"}])
@pytest.mark.parametrize("timing", TIMED)
def test_single_test_of_a_timed_strategy_equals_the_one_with_the_old_code(monkeypatch, session_client, timing, options):
    body = {"code": CODES[timing].replace('"d": 0.02', '"d": 0.0'), "symbol": "GARAN.IS", "assumptions": options}
    new = single_result(session_client, **body)
    calls = use_old_code(monkeypatch)
    old = single_result(session_client, **body)
    assert calls["half_day_steps"] >= 1 and exact(new) == exact(old)
    assert new["timing"] == timing and new["metrics"]["trades"] > 0 and len(new["trades"]) > 0


@pytest.mark.parametrize("body", [{}, {"assumptions": {"execution": "next_open"}}, {"assumptions": {"limits": "market"}, "symbol": "GARAN.IS"}])
def test_single_test_with_orders_equals_the_one_with_the_old_code(monkeypatch, order_client, body):  # noqa: F811
    def result() -> dict:
        return {key: value for key, value in test_orders_api.result_of(order_client, **body).items() if key not in COUNTERS}

    new = result()
    calls = use_old_code(monkeypatch)
    assert exact(new) == exact(result()) and calls["usable_opens"] >= 1  # emirler açılışın güvenilirliğine bakar


def test_workshop_answer_with_orders_in_code_equals_the_one_with_the_old_code(monkeypatch, order_client):  # noqa: F811
    def result() -> dict:
        candidate = test_orders_api.research(order_client, symbols=["AAPL", "MSFT"])[0]
        assert candidate["error"] is None, candidate["error"]
        return candidate["result"]

    new = result()
    calls = use_old_code(monkeypatch)
    assert exact(new) == exact(result()) and calls["usable_opens"] >= 2


@pytest.mark.parametrize("timing", TIMED)
def test_universe_evaluation_runs_the_open_filter_once_per_symbol(timing):
    frames = {symbol: test_sessions.noisy(700, seed) for seed, symbol in enumerate(("AAPL", "MSFT", "GARAN.IS"), 3)}
    strategy = compile_strategy(CODES[timing].replace('"d": 0.02', '"d": 0.0'))
    positions = {symbol: strategy.positions(frame) for symbol, frame in frames.items()}
    answers = []
    runs = filter_runs(lambda: answers.append(evaluate_universe(frames, positions, 5.0, Assumptions(), None, timing=timing)))
    assert runs == len(frames) and answers[0]["metrics"]["trades"] > 0


@pytest.mark.parametrize("timing", TIMED)
def test_universe_evaluation_equals_the_one_with_the_old_code(monkeypatch, timing):
    frames = {symbol: candles(seed, 700) for seed, symbol in ((8, "AAPL"), (22, "MSFT"), (43, "GARAN.IS"))}
    strategy = compile_strategy(CODES[timing].replace('"d": 0.02', '"d": 0.0'))
    positions = {symbol: strategy.positions(frame) for symbol, frame in frames.items()}

    def answers() -> list:
        return [evaluate_universe(frames, positions, 5.0, Assumptions(**kw), lambda symbol: frames[symbol], compare_cash=True,
                                  timing=timing) for kw in ({}, {"cash": "rate"}, {"limits": "market"})]

    new = answers()
    calls = use_old_code(monkeypatch)
    old = answers()
    assert calls["half_day_steps"] == 9 and exact(new) == exact(old)  # üç değerlendirme, üçer sembol
    assert all(answer["metrics"]["trades"] > 0 for answer in new)


def test_a_market_open_every_day_keeps_opens_that_repeat_the_previous_close():
    weekdays, every_day = odd_candles()["hafta ici dunku kapanisin kopyasi"], odd_candles()["her gun dunku kapanisin kopyasi"]
    assert usable_opens(weekdays).isna().mean() > 0.9 and usable_opens(every_day).notna().all()  # son çeyrek 10 günden kısa
    assert suspects_of(weekdays) == 2 and suspects_of(every_day) == 1


@pytest.mark.parametrize("timing", ["sabah", "gun_ici"])
def test_a_refused_call_writes_no_opens(timing):
    prices = candles(2, 200)
    seen: dict = {}
    with pytest.raises(ValueError):
        half_days(prices, pd.Series(1.0, index=prices.index[:-1]), timing, None, None, seen)
    assert seen == {}


# ---------- 5. Alışılmadık mumlarda adımlar; gece yarısındaki günler yeniden yuvarlanmaz ----------


def odd_half_days() -> dict[str, tuple]:
    """Ad → (dönemin mumları, bütün geçmiş ya da None)."""
    frames = odd_candles()
    base = frames["fazla sutun"]
    late = frames["saatli"]
    cases = {name: (frames[name], None) for name in (
        "bos", "tek gun", "iki gun", "saatli", "saat dilimli", "milisaniye birimli", "adsiz dizin", "tekrarli gun", "ters sira",
        "karisik sira", "tamsayi fiyat", "float32 kapanis", "maskeli", "her gun", "bos gun", "donem dizinli", "tarihsiz",
        "sadece kapanis", "hep bos acilis", "acilis yok", "sifir kapanis", "metin dizin")}
    cases["tarihsiz donem tarihli gecmis"] = (base.reset_index(drop=True), base)
    cases["donem dizinli donem tarihli gecmis"] = (frames["donem dizinli"], base)
    cases["saatli donem gunluk gecmis"] = (late, base)
    cases["gunluk donem saatli gecmis"] = (base, late)
    cases["gecmis baska gunlerde"] = (base.iloc[50:], base.iloc[:120])
    cases["gecmis saat dilimli"] = (base, frames["saat dilimli"])
    cases["saat dilimli donem ve gecmis"] = (frames["saat dilimli"].iloc[40:], frames["saat dilimli"])
    cases["saatli donem ve gecmis"] = (late.iloc[40:], late)
    cases["son gunu saatli"] = (base.set_axis(base.index[:-1].append(base.index[-1:] + pd.Timedelta(hours=9))), None)
    return cases


def steady_signal(prices: pd.DataFrame) -> pd.Series:
    return pd.Series(np.resize([0.0, 1.0, 1.0, -1.0, -1.0, 0.0, 1.0], len(prices)), index=prices.index)


@pytest.mark.parametrize("limits_of", [None, "GARAN.IS"])
@pytest.mark.parametrize("timing", TIMED)
@pytest.mark.parametrize("name", list(odd_half_days()))
def test_odd_candles_give_the_same_half_days_or_the_same_error(name, timing, limits_of):
    prices, history = odd_half_days()[name]
    args = (prices, steady_signal(prices), timing, limits_of, history)
    assert same_result(result_of(lambda: half_days(*args)), result_of(lambda: reference_half_days(*args)), same_half_days)
    assert warnings_from(lambda: half_days(*args)) == warnings_from(lambda: reference_half_days(*args))


def test_odd_half_days_cover_results_errors_and_days_with_hours():
    kinds: Counter = Counter()
    for name, (prices, history) in odd_half_days().items():
        old = result_of(lambda: reference_half_days(prices, steady_signal(prices), "acilis", None, history))
        kinds[old[0]] += 1
        if old[0] == "sonuc" and len(prices):
            kinds["saati atilan"] += isinstance(prices.index, pd.DatetimeIndex) and not prices.index.is_normalized
    assert kinds["sonuc"] >= 15 and kinds["hata"] >= 5 and kinds["saati atilan"] >= 4, kinds


def roundings(run) -> int:
    """`run` çalışırken tarih dizini kaç kez gece yarısına yuvarlandı (`normalize`)."""
    calls = []
    real = pd.DatetimeIndex.normalize
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(pd.DatetimeIndex, "normalize", lambda self, *args, **kwargs: calls.append(1) or real(self, *args, **kwargs))
        run()
    return len(calls)


@pytest.mark.parametrize("timing", TIMED)
@pytest.mark.parametrize("name", ["fazla sutun", "saat dilimli", "milisaniye birimli", "her gun", "tekrarli gun"])
def test_days_already_at_midnight_are_not_rounded_again(name, timing):
    prices = odd_candles()[name]
    assert roundings(lambda: reference_half_days(prices, steady_signal(prices), timing)) == 1
    assert roundings(lambda: half_days(prices, steady_signal(prices), timing)) == 0


@pytest.mark.parametrize("timing", TIMED)
@pytest.mark.parametrize("name", ["saatli", "son gunu saatli", "saatli donem ve gecmis"])
def test_days_with_hours_are_still_rounded_to_midnight(name, timing):
    prices, history = odd_half_days()[name]
    steps = half_days(prices, steady_signal(prices), timing, None, history)[0]
    assert roundings(lambda: half_days(prices, steady_signal(prices), timing, None, history)) == 1
    assert (steps.index[::2] == prices.index.normalize()).all() and not prices.index.equals(steps.index[::2])


# ---------- 6. Kuralın sınırları ve tablo olmayan girdiler ----------


def test_edges_of_the_rule_are_decided_like_before():
    """Beklenen sonuçlar elle: 10 günlük çeyrek atılır, 9 günlük atılmaz; pay tam %40 ise atılmaz; fark 1e-6'dan küçükse kopya."""
    edges = edge_candles()
    dropped = {name: bool(usable_opens(prices).isna().any()) for name, prices in edges.items()}
    assert dropped == {"on gun kopya": True, "dokuz gun kopya": False, "dilimli ceyrekte on gun kopya": True,
                       "ilk gunu duz ceyrekte on gun kopya": True, "kapanisi hic degismeyen": True,
                       "tam yuzde kirk kopya ve oynamayan gunler": False, "esigin hemen altinda fark": True,
                       "esigin hemen ustunde fark": False, "basta bos gunler": False}
    tokyo = edges["dilimli ceyrekte on gun kopya"]
    assert usable_opens(tokyo).isna().sum() == 10 and usable_opens(tokyo)[tokyo.index.quarter == 1].notna().all()
    march = edges["ilk gunu duz ceyrekte on gun kopya"]
    assert usable_opens(march).isna().sum() == 10 and usable_opens(edges["kapanisi hic degismeyen"]).isna().all()


class TaggedSeries(pd.Series):
    @property
    def _constructor(self):
        return TaggedSeries


class TaggedFrame(pd.DataFrame):
    """Kendi seri türünü veren tablo: eski yol o türü döndürür."""

    @property
    def _constructor(self):
        return TaggedFrame

    _constructor_sliced = TaggedSeries


def not_plain_tables() -> dict[str, object]:
    base = odd_candles()["fazla sutun"]
    return {"yok": None, "sozluk": {name: base[name] for name in base.columns}, "seri": base["open"], "liste": [1.0, 2.0],
            "alt sinif": TaggedFrame(base)}


@pytest.mark.parametrize("name", list(not_plain_tables()))
def test_inputs_that_are_not_a_plain_table_give_the_same_result_or_error(name):
    prices = not_plain_tables()[name]
    new, old = result_of(lambda: usable_opens(prices)), result_of(lambda: reference_usable_opens(prices))
    assert same_result(new, old, same_series)
    assert name != "alt sinif" or (old[0] == "sonuc" and type(new[1]) is TaggedSeries)
