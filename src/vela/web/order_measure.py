"""Gün içi emirlerin (G-1410) test ekranlarında ölçümü: strateji kodundaki `emir(...)` ya da Risk penceresindeki seçim.

Hesap `vela.engine.orders` içinde. Burada testin varsayımlarına (işlem zamanı, tavan/taban, ölçüm parası) bağlanır ve
kuralların ekranda görünen notları yazılır.
"""

from dataclasses import dataclass, replace

import pandas as pd

from vela.engine.backtest import run_backtest
from vela.engine.mixed_cash import spread_fx
from vela.engine.orders import DECISION_OF, OrderRun, Orders, distances, halted_run, held_by_day, orders_on, run_orders
from vela.engine.risk import vol_scale
from vela.engine.sessions import day_trades, spread_cash
from vela.ui.workshop import add_excursions, measured_bars, trade_list, with_local_prices
from vela.web.assumptions import Assumptions, HalfDays
from vela.web.risk_settings import RiskSettings

IN_CODE_AND_WINDOW = ("Kodda emir(...) var; Risk penceresindeki zarar kes, kâr al, takip eden stop ve limit onunla birlikte "
                      "kullanılamaz. Birini kaldırıp yeniden dene.")
NO_OVERNIGHT = "Gün içi emirler gecelik stratejide kullanılamaz: pozisyon gün içinde taşınmaz."
NO_ORDERS = "Strateji bu sembolde emir döndürmedi."


@dataclass(frozen=True)
class OrderSteps:
    """Bir sembolün emirli sonucu: adım fiyatları ölçüm parasında (`measured`) ve yerel (`local`), pozisyonlar."""
    run: OrderRun
    measured: pd.DataFrame
    best: OrderRun | None  # sırası bilinmeyen günler lehte sayılsaydı (öyle gün yoksa None)
    rate: pd.Series  # günlük çevrim oranı

    @property
    def local(self) -> pd.DataFrame:
        return self.run.steps

    @property
    def positions(self) -> pd.Series:
        return self.run.positions

    @property
    def skipped(self) -> float:
        return self.run.bad_opens

    @property
    def daily(self) -> pd.Series:
        return held_by_day(self.positions)

    def halted(self, day: pd.Timestamp) -> "OrderSteps":
        return replace(self, run=halted_run(self.run, day), best=None)

    def best_steps(self) -> "OrderSteps":
        return replace(self, run=self.best, measured=_converted(self.best, self.rate), best=None)

    def trades(self, prices: pd.DataFrame, fx: pd.Series | None = None) -> pd.DataFrame:
        """İşlem listesi; en kötü / en iyi nokta, çıkış nedeni (`neden`) ve limitli giriş (`giris_turu`) ile. `prices`:
        dönemin yerel günlük mumları. Getiri ve uçlar ölçüm parasında, fiyatlar yereldir (G-2259). `fx`: `measured_bars`."""
        bars = measured_bars(prices, prices["close"] * self.rate, fx=fx)
        table = add_excursions(trade_list(with_fx(self.measured, fx), self.positions), bars, self.positions, "steps")
        turns = {i: price * self.rate.at[table["cikis_tarihi"].iloc[i].normalize()] for i, price in self.run.turns.items()}
        table = with_local_prices(_with_known_prices(table, bars, turns), self.local, self.positions)
        return day_trades(table, prices.index).assign(neden=[reason or "" for reason in self.run.reasons],
                            giris_turu=["limit" if by_limit else "" for by_limit in self.run.entries])


def with_fx(steps: pd.DataFrame, fx: pd.Series | None) -> pd.DataFrame:
    """Adım fiyatları, günün kuruyla (`fx` sütunu; `trade_list` açığa satışta okur, G-2279)."""
    return steps if fx is None else steps.assign(fx=spread_fx(fx, steps.index))


def _with_known_prices(trades: pd.DataFrame, prices: pd.DataFrame, turns: dict) -> pd.DataFrame:
    """En kötü / en iyi noktaya gün içinde girilen ve çıkılan günün pozisyondayken görüldüğü kesin fiyatları eklenir.
    Limitle girilen günde: kapanış ve emrin yönündeki uç (fiyat emre oradan geçerek geldi). Emirle çıkılan günde: açılış.
    Stoptan sonraki ya da sırası bilinmeyen fiyat sayılmaz."""
    entry, leave = pd.DatetimeIndex(trades["giris_tarihi"]), pd.DatetimeIndex(trades["cikis_tarihi"])
    worst, best = trades["en_kotu"].tolist(), trades["en_iyi"].tolist()
    for i, (price, side) in enumerate(zip(trades["giris_fiyati"], trades["yon"])):
        way = 1.0 if side == "uzun" else -1.0
        same_day = leave[i] is not pd.NaT and entry[i].normalize() == leave[i].normalize()
        day, out = entry[i].normalize(), leave[i].normalize() if leave[i] is not pd.NaT else None
        seen = [(turns[i], out)] if i in turns else []
        if entry[i].hour not in (0, 12) and (not same_day or leave[i].hour == 12):
            seen += [(value, day) for value in prices.loc[day, ["low" if way > 0 else "high", "close"]].tolist()]
        if leave[i] is not pd.NaT and leave[i].hour not in (0, 12) and not same_day:
            seen.append((prices.at[out, "open"], out))
        # açığa satışta teminatın kur farkı da (G-2279, `trade_list`)
        gained = {at: 2.0 * (prices.at[at, "fx"] / prices.at[day, "fx"] - 1.0) if way < 0 and "fx" in prices else 0.0 for _, at in seen}
        moves = [way * (value / price - 1.0) + gained[at] for value, at in seen if value > 0]
        worst[i], best[i] = min([worst[i], *moves]), max([best[i], *moves])
    return trades.assign(en_kotu=worst, en_iyi=best)


def _converted(run: OrderRun, rate: pd.Series) -> pd.DataFrame:
    return run.steps.mul(rate.reindex(run.steps.index.normalize()).to_numpy(dtype=float), axis=0)


def order_steps(prices: pd.DataFrame, close: pd.Series, signal: pd.Series, symbol: str, orders: Orders,
                fresh: pd.Series | None, timing: str, assumptions: Assumptions, history: pd.DataFrame,
                risk: RiskSettings | None = None) -> OrderSteps:
    """`prices`: dönemin yerel mumları, `close`: ölçülen kapanış, `history`: kesilmemiş yerel mumlar. İşlem zamanı koddan
    gelmiyorsa varsayımlardaki seçim geçerlidir. Gün içi fiyatlar o günün kuruyla çevrilir."""
    risk = risk or RiskSettings()
    decide = DECISION_OF.get(timing) or ("next_open" if assumptions.execution == "next_open" else "close")
    vol = None if risk.vol_target_pct is None else vol_scale(history["close"], risk.vol_target_pct, risk.vol_window or 20)
    if vol is not None and decide in ("open", "day"):
        vol = vol.shift(1)  # açılışta karar verilirken bugünün kapanışı bilinmez
    options = {"fresh": fresh, "risk_pct": risk.risk_pct, "history": history,
               "limits_of": symbol if assumptions.limits == "market" else None,
               "vol": vol}
    orders = orders_on(orders, prices.index)
    run = run_orders(prices, signal, orders, decide, **options)
    best = run_orders(prices, signal, orders, decide, best_case=True, **options) if run.unclear else None
    rate = close / prices["close"].astype(float)
    return OrderSteps(run, _converted(run, rate), best, rate)


def _percent(value: float) -> str:
    return f"%{100 * value:.1f}" if abs(value) < 10 else f"%{100 * value:.0f}"


def order_notes(summary: dict, used: set[str], returns: tuple[float, float] | None = None, symbols: int = 1,
                bad_opens: float = 0.0) -> list[str]:
    """Sonucun altındaki notlar. `used`: kullanılan emirler; `returns`: (sonuç, sırası bilinmeyen günler lehte olsaydı)."""
    notes = ["Emirler gün içinde gerçekleşti sayıldı; fiyat stopun ötesinde açılırsa çıkış açılıştan, kayıp büyük "
             "olabilir. Sonra yeni sinyal beklenir."]
    if used & {"take"}:
        notes.append("Günlük veride gün içi sıra yoktur: aynı gün hem stop hem kâr al seviyesi görüldüyse stop önce çalıştı "
                     "sayılır (kötü olan).")
    if summary["unclear"]:
        text = f"Sırası bilinmeyen {summary['unclear']} gün var"
        notes.append(f"{text}; hepsi lehte olsaydı toplam getiri {_percent(returns[0])} yerine {_percent(returns[1])} olurdu."
                     if returns else f"{text}; hepsi aleyhte sayıldı.")
    if used & {"limit"}:
        notes.append(f"Limitli giriş: {summary['placed']} emrin {summary['filled']} tanesi doldu; dolmayan emirde işlem yapılmadı.")
    if summary["gaps"]:
        notes.append(f"{summary['gaps']} işlemde fiyat stop seviyesinin ötesinde açıldı.")
    if bad_opens > 0.01:
        notes.append(f"Açılış fiyatı günlerin yüzde {100 * bad_opens:.0f} kadarında eksik ya da kopya"
                     + (" (en kötü sembolde)" if symbols > 1 else "")
                     + "; o günlerde boşluk görülemez, stop daha kötü olan fiyattan (seviye ya da kapanış) doldu sayıldı; kayıp böyle bir stopta ortalama yarım puan fazla görünür.")
    return notes


def used_orders(orders: Orders) -> set[str]:
    return set(distances(orders))


def step_result(halves: HalfDays | OrderSteps, cost_bps: "float | pd.Series", options: dict,
                positions: pd.Series | None = None) -> pd.DataFrame:
    """G-970: yarım günlük adımlarda (açılış, kapanış) motor sonucu; `options`: `measured` seçenekleri. `positions`:
    adımların pozisyonları (verilmezse stratejininkiler)."""
    positions = halves.positions if positions is None else positions
    index = halves.positions.index
    if isinstance(cost_bps, pd.Series):  # günün maliyeti açılıştaki işleme de uygulanır
        cost_bps = cost_bps.reindex(index, method="ffill")
    return run_backtest(halves.measured["close"], positions, cost_bps=cost_bps, borrow_bps=options["borrow_bps"],
                        cash_returns=spread_cash(options.get("cash_returns"), index),
                        short_interest=options.get("short_interest", False), fx=spread_fx(options.get("fx"), index))
