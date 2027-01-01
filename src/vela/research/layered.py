"""Katmanlı stratejinin (G-1220, G-1221) evrendeki sonucu: her sembol ayrı hesap, portföy hesapların eşit ağırlıklı ortalaması.

`evaluate_candidate` ağırlıklarla çalışır; vadeli ve opsiyonun hesabı ağırlığa sığmaz (teminat, prim, vade). Bu modül
aynı rapor için gereken parçaları katman motorundan (`vela.engine.layers`) üretir.
"""

from dataclasses import dataclass, field
from typing import Callable

import numpy as np
import pandas as pd

from vela.engine.layers import SPOT, LayerRun, Leg, active_days, layer_report, run_layers, trade_days, trade_extremes, trade_gains
from vela.metrics import equity_metrics, finite_or_none
from vela.metrics.trades import BEST_TRADES, ZERO_RETURN
from vela.research.report_parts import MAX_TRADES


@dataclass(frozen=True)
class Account:
    """Bir sembolün hesabı: yerel kapanışlar ve motorun girdileri. `fx`: 1 birim yerel paranın ölçüm parası karşılığı."""
    close: pd.Series
    legs: list[Leg]
    cost_bps: "float | pd.Series" = 0.0
    cash_returns: pd.Series | None = None
    rate: pd.Series | None = None
    index_vol: pd.Series | None = None
    dividend: float = 0.0
    fx: pd.Series | None = None

    def run(self, cost_multiple: float) -> LayerRun:
        return run_layers(self.close, self.legs, self.cost_bps, self.cash_returns, self.rate, self.index_vol,
                          self.dividend, cost_multiple)


@dataclass
class LayeredBook:
    """Sembollerin hesapları. `cash`: hiçbir sembolün sayılmadığı günlerin getirisi (yoksa 0)."""
    accounts: dict[str, Account]
    cash: pd.Series | None = None
    runs: dict[float, dict[str, LayerRun]] = field(default_factory=dict)

    def symbol_runs(self, cost_multiple: float = 1.0) -> dict[str, LayerRun]:
        if cost_multiple not in self.runs:
            self.runs[cost_multiple] = {symbol: account.run(cost_multiple) for symbol, account in self.accounts.items()}
        return self.runs[cost_multiple]

    def _shares(self, inside: pd.DataFrame) -> pd.DataFrame:
        """Günün getirisinde sembollerin payı: dün sayılanlar arasında eşit; ilk gününde sembol alım maliyetiyle girer."""
        before = inside.shift(1, fill_value=False)
        entering = inside & ~before
        return (before.div(before.sum(axis=1).replace(0, np.nan), axis=0).fillna(0.0)
                + entering.div(inside.sum(axis=1).replace(0, np.nan), axis=0).fillna(0.0))

    def portfolio(self, inside: pd.DataFrame, cost_multiple: float = 1.0,
                  removed: dict[str, tuple[np.ndarray, np.ndarray]] | None = None) -> pd.DataFrame:
        """Portföyün `returns` ve `equity` serisi. `inside`: gün × sembol, o gün sayılıyor mu (fiyatı var, listenin üyesi).
        `removed`: en iyi işlemler olmasaydı; sembol → (hesaptan çıkarılacak günlük getiri, gün × katman o pozisyon yok mu)."""
        runs, table = self.symbol_runs(cost_multiple), self._daily(inside, cost_multiple, removed)
        returns = (table * self._shares(inside)).sum(axis=1)
        resize = {symbol: run.resize if symbol not in (removed or {}) else np.where(removed[symbol][1], 0.0, run.resize)
                  for symbol, run in runs.items()}
        # Borsası kapalı günde de pay eşitlenir (portföy motorundaki gibi): son bilinen maliyet
        rates = pd.DataFrame({symbol: pd.Series(resize[symbol].sum(axis=1), run.returns.index) for symbol, run in runs.items()})
        rates = rates.reindex(index=inside.index, columns=inside.columns).ffill().fillna(0.0)
        moved, _ = self._equalised(inside, table)
        returns = (1.0 + returns) * (1.0 - (moved * rates).sum(axis=1)) - 1.0
        if self.cash is not None:
            empty = ~inside.shift(1, fill_value=False).any(axis=1)
            returns = returns.where(~empty | inside.any(axis=1), self.cash)
        return pd.DataFrame({"returns": returns, "equity": (1.0 + returns).cumprod()})

    def _daily(self, inside: pd.DataFrame, cost_multiple: float = 1.0,
               removed: dict[str, tuple[np.ndarray, np.ndarray]] | None = None) -> pd.DataFrame:
        """Hesapların günlük getirisi `inside`ın günlerinde, ölçüm parasında."""
        daily = {symbol: self._measured(symbol, run, (removed or {}).get(symbol, (None, None))[0])
                 for symbol, run in self.symbol_runs(cost_multiple).items()}
        return pd.DataFrame(daily).reindex(index=inside.index, columns=inside.columns).fillna(0.0)

    @staticmethod
    def _equalised(inside: pd.DataFrame, table: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
        """Kayan payları kapanışta yeniden eşitlemek için hesaplara giren ya da çıkan para (G-2129, portföy motorundaki
        gibi) ve hesapların eşitlenmiş payı; ikisi de portföyün sermayesine oran. `table`: hesapların günlük getirisi.
        Listeye o gün giren ya da çıkan sembolün alım satımı kendi hesabındadır."""
        before = inside.shift(1, fill_value=False)
        held = before.div(before.sum(axis=1).replace(0, np.nan), axis=0).fillna(0.0)
        drifted = held * (1.0 + table)
        drifted = drifted.div(drifted.sum(axis=1).where(lambda total: total > 0), axis=0).fillna(0.0)
        target = inside.div(inside.sum(axis=1).replace(0, np.nan), axis=0).fillna(0.0)
        return (target - drifted).abs().where(inside & before, 0.0), target

    def _trade_costs(self, inside: pd.DataFrame | None) -> dict[str, np.ndarray]:
        """Sembol → gün × katman: eşitlemenin maliyeti, hesabın o günkü sermayesine oran (G-2242). Borsası kapalı günün
        maliyeti son işlem gününe yazılır. Tek hesap ya da `inside` yoksa eşitleme olmaz: boş."""
        if inside is None or len(self.accounts) < 2:
            return {}
        moved, target = self._equalised(inside, self._daily(inside))
        part = moved.div(target.where(target > 0)).fillna(0.0)
        costs = {}
        for symbol, run in self.symbol_runs().items():
            days = run.returns.index
            at = days.searchsorted(inside.index, side="right") - 1
            own = np.bincount(at[at >= 0], weights=part[symbol].to_numpy()[at >= 0], minlength=len(days))
            costs[symbol] = own[:, None] * run.resize
        return costs

    def _measured(self, symbol: str, run: LayerRun, removed: np.ndarray | None = None) -> pd.Series:
        """Sembolün hesabının günlük getirisi ölçüm parasında; `removed`: çıkarılacak günlük getiri (yerel parada)."""
        own = run.returns.copy()
        own.iloc[0] = run.equity.iloc[0] - 1.0  # ilk günün maliyeti
        if removed is not None:
            own = own - removed
        fx = self.accounts[symbol].fx
        return own if fx is None else (1.0 + own) * (fx / fx.shift(1)).fillna(1.0) - 1.0

    def _symbol_return(self, symbol: str, run: LayerRun, inside: pd.DataFrame | None) -> float:
        """Sembolün tek başına getirisi: al-tut sütunuyla aynı parada ve sembolün sayıldığı günlerde (G-1402)."""
        own = self._measured(symbol, run)
        if inside is not None:
            counted = inside[symbol].reindex(own.index).eq(True)
            own = own.where(counted | counted.shift(1, fill_value=False), 0.0)
        return float((1.0 + own).prod() - 1.0)

    def trade_count(self) -> int:
        return sum(len(run.trades) for run in self.symbol_runs().values())

    def trade_returns(self, inside: pd.DataFrame | None = None) -> list[float]:
        """Bütün işlemlerin getirisi (`trade_gains`: maliyet ve büyüklük dahil; `inside` verilirse payları eşitlemenin de)."""
        costs = self._trade_costs(inside)
        return [gain for symbol, run in self.symbol_runs().items() for gain in trade_gains(run, costs.get(symbol))]

    def trade_list(self, inside: pd.DataFrame | None = None) -> dict:
        """Rapordaki işlem listesi (G-1820, `report_parts.trade_rows` biçiminde); getiri maliyet ve büyüklük dahildir.
        Son gün hâlâ süren işlem açıktır (çıkışı None); son gün kapanan değildir (G-1765)."""
        rows, costs = [], self._trade_costs(inside)
        for symbol, run in self.symbol_runs().items():
            days, paid = run.returns.index, costs.get(symbol)
            for (at, start, end), gain, (worst, _) in zip(run.trades, trade_gains(run, paid), trade_extremes(run, paid)):
                open_ = end == len(days) - 1 and (at, start) in run.stats["open"]
                rows.append([symbol, days[start].date().isoformat(), None if open_ else days[end].date().isoformat(),
                             int(end - start), finite_or_none(round(float(gain), 6)), finite_or_none(round(worst, 6))])
        newest = sorted(rows, key=lambda row: row[1], reverse=True)[:MAX_TRADES]
        return {"total": len(rows), "net": True, "rows": newest}

    def win_rate(self) -> float | None:
        return _won(self.trade_returns())

    def without_best(self, inside: pd.DataFrame) -> dict:
        """G-1012'nin karşılığı: en çok kazandıran işlemlerin katkısı çıkarılınca getiri. Spotta kaçırılan faiz geri eklenir;
        nakitten az kazandıran işlem çıkarılmaz. Dönemin yarısından uzun süren pozisyon (ör. hep elde tutulan spot)
        sayılmaz: o tek bir isabet değil, stratejinin kendisidir."""
        found = []
        for symbol, run in self.symbol_runs().items():
            still_open, last = set(run.stats["open"]), len(run.returns) - 1
            gains = self._net_contributions(symbol, run)
            totals = np.vstack([np.zeros(gains.shape[1]), np.cumsum(gains, axis=0)])
            # Elde tutulan kapanışlar: açılıştan kapanıştan önceki güne; son gün hâlâ açıksa son gün de (o gün de eşitlenir)
            found += [(totals[end + 1, at] - totals[first, at], symbol, at, first, end,
                       slice(start, end + (end == last and (at, start) in still_open)))
                      for (at, first, end), (_, start, _) in zip(trade_days(run), run.trades) if 2 * (end - first) <= len(run.returns)]
        best = [row for row in sorted(found, key=lambda row: -row[0])[:BEST_TRADES] if row[0] > 0]
        report = {"count": BEST_TRADES, "trades": len(found), "total_return": None, "annual_return": None}
        if len(found) <= BEST_TRADES:
            return report
        removed: dict[str, tuple[np.ndarray, np.ndarray]] = {}
        for _, symbol, at, first, end, held in best:
            run = self.symbol_runs()[symbol]
            out, gone = removed.setdefault(symbol, (np.zeros(len(run.returns)), np.zeros(run.resize.shape, dtype=bool)))
            gone[held, at] = True
            out[first:end + 1] += self._net_contributions(symbol, run)[first:end + 1, at]
        metrics = equity_metrics(self.portfolio(inside, removed=removed)["equity"])
        return {**report, **{key: finite_or_none(metrics[key]) for key in ("total_return", "annual_return")}}

    def _net_contributions(self, symbol: str, run: LayerRun) -> np.ndarray:
        """Gün × katman katkı; spotta o parayla kazanılacak faiz düşülmüş."""
        account = self.accounts[symbol]
        gains = run.contributions[:, :-1].copy()
        if account.cash_returns is not None:
            for at, leg in enumerate(account.legs):
                if leg.kind == SPOT:
                    gains[1:, at] -= (leg.target.to_numpy()[:-1] * account.cash_returns.to_numpy()[1:])
        return gains

    def _counted(self, symbol: str, inside: pd.DataFrame | None) -> np.ndarray:
        """Sembolün sayıldığı günler: `inside` (listenin üyesi) ya da pozisyonda; `inside` yoksa bütün günler."""
        held = active_days(self.accounts[symbol].legs)
        if inside is None:
            return np.ones(len(held), dtype=bool)
        return held | inside[symbol].reindex(self.accounts[symbol].close.index).eq(True).to_numpy()

    def details(self, closes: pd.DataFrame, buy_hold: Callable[[str, pd.Series], float | None],
                inside: pd.DataFrame | None = None) -> dict:
        """`report_details`in işlem ve sembol alanları. Sembol satırında getiri sembolün kendi hesabıdır (faiz ve maliyet
        dahil; ölçüm parasında, sembolün sayıldığı günlerde); piyasada kalma: en az bir katmanın hedefi olan günler, sembolün sayıldığı günlere oranla."""
        rows, lengths, active, returns, costs = [], [], {}, [], self._trade_costs(inside)
        for symbol, run in self.symbol_runs().items():
            gains = trade_gains(run, costs.get(symbol))
            returns += gains.tolist()
            held = active_days(self.accounts[symbol].legs)
            active[symbol] = pd.Series(held, index=run.returns.index)
            lengths += [end - start for _, start, end in run.trades]
            rows.append({"symbol": symbol, "trades": len(gains), "win_rate": _won(gains),
                         "strategy": finite_or_none(self._symbol_return(symbol, run, inside)),
                         "buy_hold": buy_hold(symbol, closes[symbol].dropna()),
                         "exposure": float(held.sum() / max(self._counted(symbol, inside).sum(), 1)), "days_held": int(held.sum())})
        return {"exposure": float(pd.DataFrame(active).reindex(closes.index).eq(True).any(axis=1).mean()),
                "win_rate": _won(returns),
                "avg_hold_days": float(np.mean(lengths)) if lengths else None, "symbols": rows}

    def report(self, inside: pd.DataFrame | None = None) -> dict:
        """`layers` alanı: katman satırları (sembollerin ortalaması), teminat çağrıları, en yüksek kaldıraç, opsiyonsuz günler."""
        runs = self.symbol_runs()
        costs = self._trade_costs(inside)
        tables = [layer_report(run, self.accounts[symbol].legs, self._counted(symbol, inside), costs.get(symbol))
                  for symbol, run in runs.items()]
        rows = tables[0] if len({tuple(row["kind"] for row in table) for table in tables}) == 1 else []
        rows = [{key: _mean([table[at].get(key) for table in tables]) for key in row} for at, row in enumerate(rows)]
        calls = sorted((day, symbol) for symbol, run in runs.items() for day in run.stats["margin_calls"])
        return {"rows": rows, "symbols": len(runs), "margin_calls": len(calls),
                "first_calls": [{"date": day, "symbol": symbol} for day, symbol in calls[:5]],
                "peak_leverage": max(run.stats["peak_leverage"] for run in runs.values()),
                "waiting_days": sum(run.stats["waiting"] for run in runs.values()),
                "ruined": [{"date": run.stats["ruined"], "symbol": symbol} for symbol, run in runs.items() if run.stats["ruined"]]}


def _won(gains) -> float | None:
    """Kazanan işlemlerin payı; işlem yoksa None."""
    return sum(gain > ZERO_RETURN for gain in gains) / len(gains) if len(gains) else None


def _mean(values: list):
    """Sayıların ortalaması; mantıksal değerde "en az birinde", yazıda ilk değer."""
    if isinstance(values[0], bool):
        return any(values)
    numbers = [value for value in values if isinstance(value, (int, float))]
    if not numbers:
        return next((value for value in values if value is not None), None)
    return float(np.mean(numbers))
