"""Tek varlıkta strateji çalıştırma mantığı; toplu çalıştırma ve deney motoru kullanır (G-019, G-025, G-030, G-036, G-038, G-042, G-045, G-049, G-052, G-056, G-057, G-058)."""

import os
from vela.data.loader import load_prices
from vela.data.cleaning import clean_prices
from vela.data.symbols import earns_short_interest
from vela.data.rates import currency_of, load_history, daily_cash_returns
from vela.data.fx import to_usd
from vela.strategies import STRATEGIES
from vela.strategies.registry import get as get_strategy
from vela.ui.params import build_strategy
from vela.ui.workshop import next_open_fill
from vela.strategies.rules import rule_positions
from vela.engine.backtest import run_backtest, run_buy_and_hold
from vela.metrics import (
    total_return,
    annual_return,
    annual_volatility,
    sharpe,
    max_drawdown,
)
from vela.metrics.trades import trade_count, hit_rate
from vela.reports.comparison import comparison_table
from vela.validation.holdout import split_holdout


def run_selected(
    ticker: str,
    strategy: str,
    start: str,
    end: str,
    cost_bps: float,
    source=None,
    cache_dir: str | None = None,
    period: str | None = None,
    params: dict | None = None,
    rules: tuple | None = None,
    cutoff: str | None = None,
    cash: bool = True,
    execution: str = "close",
    borrow_bps: float = 0.0,
    base_currency: str = "local",
) -> dict:
    """Seçilen varlık ve strateji için backtest çalıştırır.

    Sermaye eğrilerini, metrikleri, karşılaştırma tablosunu, temizlenmiş fiyatları ("prices") ve
    strateji pozisyonlarını ("positions") döndürür. period parametresi 'gelistirme' veya 'final' ise
    veriler split_holdout ile o döneme kesilir. params verilirse strateji build_strategy (G-038) ile
    bu parametrelerle kurulur; verilmezse STRATEGIES'teki varsayılan sürüm kullanılır. rules = (giriş, çıkış)
    verilirse strateji yerine kural kurucu (G-042) kullanılır; dönem kesmesi aynı biçimde uygulanır.
    cutoff verilirse dönem sınırı bu tarihtir (G-045); verilmezse kayan 2 yıl (G-030).
    cash=True ise varlığın para birimine göre faiz verisi yüklenir ve nakit getirisi hesaplanır (G-052).
    execution parametresi işlemin kapanışta mı ("close") yoksa ertesi açılışta mı ("next_open")
    yapılacağını belirler (G-056). borrow_bps ise açığa satış ödünç maliyetidir (G-057).
    base_currency="USD" seçildiğinde backtest ve nakit getirileri USD bazında hesaplanır (G-058).
    """
    if base_currency not in ("local", "USD"):
        raise ValueError(f"base_currency 'local' ya da 'USD' olmalı: {base_currency!r}")
    if cache_dir is None:
        cache_dir = os.environ.get("VELA_CACHE_DIR", ".cache/prices")

    df = load_prices(ticker, start, end, source=source, cache_dir=cache_dir)
    
    # G-023: Veri temizliği
    df, notes = clean_prices(df)
    
    if df.empty:
        raise ValueError("Temizlik sonrası veri boş kaldı.")

    close = df["close"]
    if rules is not None:
        positions = rule_positions(df, rules[0], rules[1])
    elif strategy in STRATEGIES:
        strat_func = build_strategy(strategy, params) if params is not None else STRATEGIES[strategy]
        positions = strat_func(close)
    else:
        # G-049: kayıt sistemindeki diğer stratejiler (kombinasyon, kural, eklentiler) fiyat tablosuyla çalışır;
        # bilinmeyen ad -> ValueError (registry.get).
        positions = get_strategy(strategy).func(df, **(params or {}))

    # G-030: Eğer period belirtilmişse veriyi ve pozisyonları ayrılmış döneme kes
    if period is not None:
        dev_df, hold_df = split_holdout(df, years=2, cutoff=cutoff)
        if period == "gelistirme":
            target_df = dev_df
        elif period == "final":
            target_df = hold_df
        else:
            raise ValueError(f"Bilinmeyen period: {period}")
        
        if target_df.empty:
            # Ayrılmış dönem korunur: geliştirme dönemi boşsa bütün veriye geri dönülmez.
            raise ValueError(f"'{period}' dönemi için veri yok (veri 2 yıldan uzun olmalı).")

        close = target_df["close"]
        positions = positions.loc[target_df.index]
        df = df.loc[target_df.index]

    # G-058: Para birimi ve nakit getirisi seçimi
    asset_curr = currency_of(ticker)
    if base_currency == "USD":
        cash_curr = "USD"
    else:
        cash_curr = asset_curr

    rates = load_history(cash_curr)
    rates_found = not rates.empty
    cash_returns = None
    if cash:
        cash_returns = daily_cash_returns(df.index, rates)

    # G-056: açılış fiyatı sadece next_open'da kullanılır. Gerçek veride ara sıra açılış boş ya da 0 olur
    # (özellikle eski BIST verisi); o günlerde önceki kapanış (yoksa aynı günün kapanışı) kullanılır ve not düşülür.
    open_prices = df["open"]
    if execution == "next_open":
        bad_open = ~(open_prices > 0)
        if bad_open.any():
            open_prices = open_prices.where(~bad_open).fillna(df["close"].shift(1)).fillna(df["close"])
            notes = [*notes, f"{int(bad_open.sum())} günde açılış fiyatı yoktu; önceki kapanış kullanıldı"]

    close_for_bt = close
    open_for_bt = open_prices
    if base_currency == "USD":
        close_for_bt = to_usd(close, asset_curr, start, end, source=source, cache_dir=cache_dir)
        if execution == "next_open":
            open_for_bt = to_usd(open_prices, asset_curr, start, end, source=source, cache_dir=cache_dir)

    strat_bt = run_backtest(
        close_for_bt, 
        positions, 
        cost_bps=cost_bps, 
        cash_returns=cash_returns, 
        open_prices=open_for_bt, 
        execution=execution,
        borrow_bps=borrow_bps,
        short_interest=earns_short_interest(ticker),
    )
    bench_bt = run_buy_and_hold(
        close_for_bt,
        cost_bps=cost_bps,
        cash_returns=cash_returns,
        open_prices=open_for_bt,
        execution=execution,
        borrow_bps=borrow_bps,
    )

    t_count = trade_count(positions)
    # İsabet oranı da ölçüm para biriminde: TL'de kârlı bir işlem USD'de zararlı olabilir (G-058 incelemesi).
    filled = next_open_fill(open_for_bt, close_for_bt) if execution == "next_open" else close_for_bt  # G-1065
    h_rate = hit_rate(filled, positions)

    metrics = {
        "Toplam Getiri": total_return(strat_bt["equity"]),
        "Al-tut Toplam Getiri": total_return(bench_bt["equity"]),
        "Yıllık Getiri": annual_return(strat_bt["equity"]),
        "Yıllık Volatilite": annual_volatility(strat_bt["equity"]),
        "Sharpe Oranı": sharpe(strat_bt["equity"], cash_returns=cash_returns),
        "Al-tut Sharpe Oranı": sharpe(bench_bt["equity"], cash_returns=cash_returns),
        "En Büyük Düşüş": max_drawdown(strat_bt["equity"]),
        "İşlem Sayısı": t_count,
        "İsabet Oranı": h_rate,
    }

    comp_df = comparison_table(strat_bt["equity"], bench_bt["equity"], cash_returns=cash_returns)

    return {
        "strat_equity": strat_bt["equity"],
        "bench_equity": bench_bt["equity"],
        "metrics": metrics,
        "comparison": comp_df,
        "notes": notes,
        "prices": df,
        "positions": positions,
        "cash_currency": cash_curr,
        "cash_rates_found": rates_found,
        "cash_returns": cash_returns,
        "execution": execution,
        "borrow_bps": borrow_bps,
        "base_currency": base_currency,
    }
