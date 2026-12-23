"""G-996: DAX'ın eski üyeleri ve Yahoo'da başka şirkete ait (ya da donuk) ilk günler."""

import pandas as pd
import pytest

from vela.data import membership, nightly
from vela.data.loader import load_prices
from vela.data.symbols import get_symbol


def linde(start="2018-10-01", end="2018-11-15"):
    """2018-10-29'a kadar Praxair'in donuk fiyatı, sonra Linde plc."""
    days = pd.bdate_range(start, end)
    close = pd.Series(75.96, index=days).where(days < "2018-10-29", 145.0)
    return pd.DataFrame({"open": close, "high": close, "low": close, "close": close, "volume": 1.0, "raw_close": close})


def source(ticker, start, end):
    df = linde()
    return df[(df.index >= start) & (df.index < end)]


def test_days_before_the_company_traded_under_this_code_are_dropped(tmp_path):
    df = load_prices("LIN.DE", "2018-10-01", "2018-11-15", source=source, cache_dir=str(tmp_path))
    assert df.index[0] == pd.Timestamp("2018-10-29") and (df["close"] == 145.0).all()
    other = load_prices("SAP.DE", "2018-10-01", "2018-11-15", source=source, cache_dir=str(tmp_path))
    assert other.index[0] == pd.Timestamp("2018-10-01")


def test_old_cache_is_cleaned_without_a_new_download(tmp_path):
    linde().to_csv(tmp_path / "LIN.DE.csv")
    (tmp_path / "LIN.DE.json").write_text('{"start": "2018-10-01", "end": "2018-11-15"}', encoding="utf-8")

    def closed(ticker, start, end):
        raise AssertionError("yeniden indirildi")

    df = load_prices("LIN.DE", "2018-10-01", "2018-11-15", source=closed, cache_dir=str(tmp_path))
    assert df.index[0] == pd.Timestamp("2018-10-29")


def test_nightly_file_loses_the_wrong_days_too(tmp_path):
    today = pd.Timestamp("2018-11-14")
    nightly.write_prices(tmp_path / nightly.PRICES_FILE, {"LIN.DE": linde(end="2018-11-13")})
    nightly.run(tmp_path, ["LIN.DE"], fetch=source, today=today)
    stored = nightly.read_prices(tmp_path / nightly.PRICES_FILE)["LIN.DE"]
    assert stored.index[0] == pd.Timestamp("2018-10-29") and stored.index[-1] == today


@pytest.mark.parametrize("symbol, before, member, after", [
    ("WDI.HM", "2018-09-21", "2020-06-18", "2020-08-24"),  # Wirecard: DAX'tayken battı
    ("1COV.HM", "2018-03-16", "2021-06-01", "2024-12-27"),
    ("CEC.DE", None, "2008-10-10", "2012-09-24"),  # eski Metro AG (bugün Ceconomy)
    ("ARO.HM", None, "2000-06-01", "2001-03-19"),  # KarstadtQuelle (sonra Arcandor)
    ("LIN.DE", "2018-10-30", "2018-10-31", "2023-02-27"),
])
def test_former_dax_members_have_a_price_symbol(symbol, before, member, after):
    days = [day for day in (before, member, after) if day]
    mask = membership.member_mask("DAX40", symbol, days, current=False)
    assert mask.tolist() == [day == member for day in days]
    row = get_symbol(symbol)
    assert (row["exchange"], row["currency"], row["indices"]) == ("XETRA", "EUR", [])


def test_dax_members_without_a_price_are_all_from_before_2019():
    events = membership.load_events()
    from vela.data.symbols import load_symbols

    known = set(load_symbols()["symbol"])
    missing = [s for s in membership.former_members("DAX40", events=events, since="2018-11-01") if s not in known]
    assert missing == ["VTSC.DE"]  # bir günlük teknik kayıt (Vitesco bölünmesi)


@pytest.mark.parametrize("symbol", ["WDI.HM", "1COV.HM", "ARO.HM"])
def test_small_hamburg_volume_does_not_raise_the_cost(symbol):
    from vela.engine.market_rules import trade_cost_bps
    from vela.web.assumptions import liquidity_cost

    days = pd.bdate_range("2018-01-01", periods=200)
    thin = pd.DataFrame({"close": [100.0, 101.0] * 100, "volume": 500.0}, index=days)
    fx = pd.DataFrame({"close": 1.1}, index=days)
    assert liquidity_cost(symbol, thin, "EUR", lambda _: fx) == trade_cost_bps(symbol) == 10.0
    assert liquidity_cost("SAP.DE", thin, "EUR", lambda _: fx).iloc[-1] > 50  # Xetra hacmi olan hissede model sürer
