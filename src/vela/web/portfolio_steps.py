"""Strateji karmasının hesap günleri (G-1450): emirsiz karmada günlük kapanışlar, gün içi emir varsa günün adımları.

`DayGrid` eski hesaptır: her şey günlük kapanışta. `StepGrid`'te emirlerin çalıştığı günler ek adımlara bölünür
(`engine/orders.py`; toplu testin portföy özeti de böyle ölçülür); kapanıştaki fiyatlar aynı kalır:

- Kol tek başına kendi adımlarında ölçülür: sonuç tek testle ya da toplu testle aynıdır.
- Hesapta bütün kolların adımları birleşir. İki kol aynı sembolde aynı adımda farklı fiyattan işlem yaptıysa (biri 95'te,
  öteki 93'te stop) adımlar art arda dizilir; her kol kendi fiyatından işlem görür. Aynı fiyattaki işlemler netleşir.
- Emirsiz kol kapanışlarda işlem yapmaya devam eder.
"""

import pandas as pd

from vela.engine.mixed_cash import fill_gaps
from vela.engine.sessions import CLOSE_STEP, daily_result, is_close, spread_cash
from vela.web.order_measure import OrderSteps

APART = pd.Timedelta(milliseconds=1)  # aynı adımdaki farklı fiyatlar arasındaki sıra farkı


class DayGrid:
    """Emirsiz karma: hesabın günleri kapanışlardır."""

    def __init__(self, closes: pd.DataFrame):
        self.closes = self.account = closes

    def account_positions(self, index: int, positions: dict[str, pd.Series], halted: pd.Timestamp | None = None) -> dict:
        return positions if halted is None else {symbol: series.where(series.index < halted, 0.0)
                                                 for symbol, series in positions.items()}

    def sleeve(self, index: int, positions: dict[str, pd.Series], own: list[str]) -> tuple[pd.DataFrame, dict]:
        return self.closes[own], positions

    def cash(self, cash_returns, index: pd.DatetimeIndex):
        return cash_returns

    def daily(self, result: pd.DataFrame) -> pd.DataFrame:
        return result

    def at_close(self, table: pd.DataFrame) -> pd.DataFrame:
        return table


class StepGrid:
    """En az bir kolu emirli karma. `stepped`: kol başına sembol → `OrderSteps` (emirsiz kolda boş). `fx`: `fill_gaps`."""

    def __init__(self, closes: pd.DataFrame, stepped: list[dict[str, OrderSteps]], fx: dict[str, pd.Series] | None = None):
        self.closes, self.stepped, self.fx = closes, stepped, fx
        self._moved: list[dict[str, dict]] = []  # kol → sembol → {adım: hesaptaki adım}, yalnız yeri değişenler
        points: dict[str, dict] = {}
        for sleeve in stepped:
            moved = {}
            for symbol, item in sleeve.items():
                taken, moved[symbol] = points.setdefault(symbol, {}), {}
                for at, price in _inside(item).items():
                    slot = at
                    while slot in taken and taken[slot] != price:
                        slot += APART
                    taken[slot] = price
                    if slot != at:
                        moved[symbol][at] = slot
            self._moved.append(moved)
        self.account = self._prices(points, list(closes.columns))

    def _prices(self, points: dict[str, dict], columns: list[str]) -> pd.DataFrame:
        """Kapanışlar ve gün içi adımlar tek tabloda; adımı olmayan sembolün kendi parasındaki fiyatı değişmez."""
        table = self.closes[columns].set_axis(self.closes.index.normalize() + CLOSE_STEP)
        index = table.index.union(pd.DatetimeIndex(sorted({at for taken in points.values() for at in taken})))
        table = table.reindex(index)
        for symbol, taken in points.items():
            if taken:
                table.loc[list(taken), symbol] = list(taken.values())
        return fill_gaps(table, self.fx)

    def _positions(self, index: int, positions: dict[str, pd.Series], halted: pd.Timestamp | None) -> dict[str, pd.Series]:
        sleeve, out = self.stepped[index], {}
        for symbol, series in positions.items():
            if symbol in sleeve:
                item = sleeve[symbol]
                out[symbol] = item.positions if halted is None else item.halted(halted).positions
            else:  # emirsiz kol, ya da emirli kolda dönemde fiyatı olmayan sembol (pozisyonu da yok)
                series = series if halted is None else series.where(series.index < halted, 0.0)
                out[symbol] = series.set_axis(series.index.normalize() + CLOSE_STEP)
        return out

    def account_positions(self, index: int, positions: dict[str, pd.Series], halted: pd.Timestamp | None = None) -> dict:
        """Kolun pozisyonları hesabın adımlarında. `halted`: azami düşüş sınırının aşıldığı gün (o kapanışta çıkılır)."""
        out = self._positions(index, positions, halted)
        for symbol, moved in self._moved[index].items():
            if moved:
                series = out[symbol]
                out[symbol] = series.set_axis(pd.DatetimeIndex([moved.get(at, at) for at in series.index])).sort_index()
        return out

    def sleeve(self, index: int, positions: dict[str, pd.Series], own: list[str]) -> tuple[pd.DataFrame, dict]:
        """Kolun tek başına ölçüleceği fiyatlar (sadece kendi adımları) ve pozisyonları."""
        points = {symbol: _inside(item).to_dict() for symbol, item in self.stepped[index].items()}
        return self._prices(points, own), self._positions(index, positions, None)

    def cash(self, cash_returns, index: pd.DatetimeIndex):
        return spread_cash(cash_returns, index)

    def daily(self, result: pd.DataFrame) -> pd.DataFrame:
        return daily_result(result)

    def at_close(self, table: pd.DataFrame) -> pd.DataFrame:
        table = table[is_close(table.index)]
        return table.set_axis(table.index.normalize())


def _inside(item: OrderSteps) -> pd.Series:
    """Kapanıştan önceki adımların ölçüm parasındaki fiyatı."""
    prices = item.measured["close"]
    return prices[~is_close(prices.index)]
