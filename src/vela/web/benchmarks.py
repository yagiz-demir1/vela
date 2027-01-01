"""Karşılaştırma ölçütü (G-341, Yağız 11.12): strateji al-tut yerine endekse ya da mevduat faizine karşı.

- "hold": varlığın kendi al-tut'u (eski davranış).
- "index": sembolün piyasasının ana endeksinde al-tut (BIST → BIST 100, ABD → S&P 500, XETRA → DAX, LSE → FTSE 100,
  Tokyo → Nikkei 225). Endeks ölçüm para birimine o günün kuruyla çevrilir. Endeksin olmadığı gün son kapanış kullanılır
  (sadece geçmiş). Sembol endeksin kendisiyse ya da piyasanın endeksi yoksa al-tut kalır ve not düşülür.
- "cash": ölçüm para biriminin politika faizi (mevduata yakın, risksiz getiri; `veri/faiz`). Faiz verisi yoksa al-tut.

Hepsi stratejiyle aynı günlerde ve aynı ölçüm para biriminde; geleceğe bakmaz.
"""

from typing import Callable

import pandas as pd

from vela.data.cash import cash_series
from vela.data.rates import load_history
from vela.data.symbols import get_symbol
from vela.engine.backtest import run_buy_and_hold
from vela.web.assumptions import Assumptions, measure_currency, measure_per_unit, symbol_currency

MARKET_INDEX = {"BIST": "XU100.IS", "NASDAQ": "^GSPC", "NYSE": "^GSPC", "XETRA": "^GDAXI", "LSE": "^FTSE",
                "TSE": "^N225"}
# G-805: hazır listenin endeksi (veri kaynağında olanlar). "Endeksin kendisi" seçilince sadece bu sembol test edilir;
# al-tut da endeksi alıp tutmak olur. S&P 100'ün endeksi (^OEX) sembol listesinde yok.
LIST_INDEX = {"BIST30": "XU030.IS", "BIST100": "XU100.IS", "DAX40": "^GDAXI", "MDAX": "^MDAXI", "NASDAQ100": "^NDX",
              "SP500": "^GSPC", "FTSE100": "^FTSE", "N225": "^N225"}
HOLD_LABEL = "Al-tut"
CASH_LABEL = "Mevduat (politika faizi)"


def market_index(symbol: str) -> str | None:
    """Sembolün piyasasının ana endeksi; yoksa None."""
    try:
        return MARKET_INDEX.get(get_symbol(symbol)["exchange"])
    except KeyError:
        return None


def list_index(universe: str, sample: str) -> str | None:
    """Listenin kendi endeksi (NASDAQ 100 → ^NDX); hazır endeks listesi değilse örnek sembolün piyasasının ana endeksi.
    G-1170: faktör testi NASDAQ 100'ü ^GSPC ile karşılaştırıyordu."""
    return LIST_INDEX.get(universe) or market_index(sample)


def benchmark_equity(close: pd.Series, symbol: str, assumptions: Assumptions, kind: str, cost_bps: float,
                     options: dict, read_daily: Callable[[str], pd.DataFrame]) -> tuple[pd.Series, str, str | None]:
    """(karşılaştırma sermaye eğrisi, etiket, not). `close` ölçüm para birimindeki kapanış (stratejinin günleri)."""
    hold = run_buy_and_hold(close, cost_bps=cost_bps, **options)["equity"]
    if kind == "hold":
        return hold, HOLD_LABEL, None
    currency = measure_currency(symbol, assumptions)
    if kind == "cash":
        rates = load_history(currency)
        if rates.empty or close.index[0] < rates.index[0]:
            return hold, HOLD_LABEL, (f"Karşılaştırma al-tut kaldı: {currency} faiz verisi bu dönemi kapsamıyor.")
        returns = cash_series(close.index, currency, currency)["risk_free"]
        equity = (1 + returns).cumprod()
        return equity / equity.iloc[0], CASH_LABEL, (
            f"Karşılaştırma: {currency} politika faizi (boştaki paranın mevduatta kazanacağına yakın; vergi ve "
            "banka farkı yok).")
    index_symbol = market_index(symbol)
    if index_symbol is None or index_symbol == symbol:
        reason = "sembol endeksin kendisi" if index_symbol == symbol else "bu piyasa için endeks tanımlı değil"
        return hold, HOLD_LABEL, f"Karşılaştırma al-tut kaldı: {reason}."
    name = get_symbol(index_symbol)["name"]
    try:
        data = read_daily(index_symbol)
    except Exception:
        data = pd.DataFrame()
    if data.empty:
        return hold, HOLD_LABEL, f"Karşılaştırma al-tut kaldı: {name} verisi yüklenemedi."
    index_close = data["close"].astype(float)
    aligned = index_close.reindex(index_close.index.union(close.index)).ffill().reindex(close.index)
    if aligned.isna().any():
        return hold, HOLD_LABEL, (f"Karşılaştırma al-tut kaldı: {name} verisi "
                                  f"{index_close.index[0].date().isoformat()} tarihinde başlıyor.")
    if symbol_currency(index_symbol) != currency:
        try:
            rate = measure_per_unit(index_symbol, close.index, currency, read_daily)
        except ValueError as exc:
            return hold, HOLD_LABEL, f"Karşılaştırma al-tut kaldı: {exc}"
        if rate is not None:
            aligned = aligned * rate
    equity = run_buy_and_hold(aligned, cost_bps=cost_bps)["equity"]
    return equity, name, f"Karşılaştırma: {name} al-tut ({currency}; aynı günler, aynı işlem maliyeti)."
