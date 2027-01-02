"""Uzun Vade → Takip'in API'si (G-2321, G-2322): gerçek alımlar `vela.ui.trades`, hesap `vela.engine.holdings`."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from typing import Any, Callable, Literal

import pandas as pd
from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel

from vela.data.chart_currency import rate_on
from vela.data.corporate_actions import get_corporate_actions
from vela.engine import holdings
from vela.research.basket_history import ENDED_DAYS, closes_of
from vela.ui import baskets, trades

Events = Callable[[str], list[dict[str, Any]]]
EVENTS_MAX_AGE = 1 / 8  # gün: fiyat yeni bölünmeye göre yenilenirken bölünme bilgisi bir gün eski kalmasın
ODD_PRICE = 2.5  # yazılan fiyat o günkü kapanışın bu katından uzaksa yazım hatası ya da bilinmeyen bölünme olabilir


class Trade(BaseModel):
    tarih: str
    sembol: str
    yon: str = "al"
    adet: float
    fiyat: float
    masraf: float = 0


class HoldingsRequest(BaseModel):
    """`sepet`: hedef payların okunduğu sepet; `yeni_para`: bu ay yatırılacak tutar, `para` ile."""
    para: Literal["TRY", "USD", "EUR"] = "EUR"
    sepet: str | None = None
    yeni_para: float = 0


def _splits(events: list[dict[str, Any]]) -> list[tuple[str, float]]:
    return [(event["date"], event["ratio"]) for event in events if event["type"] == "bolunme"]


def _asset(symbol: str, rows: list[dict], currency: str, read_daily: Callable[[str], pd.DataFrame], events_of: Events) -> dict:
    """Tek varlık: bugünkü adet ve değer, para giriş çıkışları (`currency` ile)."""
    notes = []
    try:
        events = events_of(symbol) if rows else []
    except Exception:  # kaynağa ulaşılamadı: fiyatla hesap sürer, ekranda yazar
        events = []
        notes.append("olay")
    splits = _splits(events)
    moves = holdings.signed_units(rows, splits)
    units = sum(change for _, change in moves)
    units = 0.0 if abs(units) < 1e-9 * max([1.0, *(abs(change) for _, change in moves)]) else units
    frames: dict[str, pd.DataFrame] = {}

    def read(name: str) -> pd.DataFrame:
        frames[name] = read_daily(name)
        return frames[name]

    closes, factor = closes_of(symbol, currency, read)
    # `close` sonraki temettülere göre düşürülmüştür; değer ve fiyat denetimi o gün işlem gören fiyatla yapılır
    traded = frames[symbol]["raw_close"].reindex(closes.index) if "raw_close" in frames[symbol] else pd.Series(float("nan"), index=closes.index)

    def rates(days: list[str]) -> list[float]:
        return [1.0] * len(days) if factor is None or not days else list(rate_on(factor, pd.DatetimeIndex(days)))

    last_day = closes.index[-1]
    today = rates([last_day.date().isoformat()])[0]
    flows, bought, sold, paid = [], 0.0, 0.0, 0.0
    for row, rate in zip(rows, rates([row["tarih"] for row in rows])):
        if pd.isna(rate):
            raise ValueError(f"{symbol}: {row['tarih']} günü için kur yok.")
        buy = row["yon"] == "al"
        money = (row["adet"] * row["fiyat"] + (row["masraf"] if buy else -row["masraf"])) * rate
        bought, sold = (bought + money, sold) if buy else (bought, sold + money)
        flows.append((row["tarih"], money if buy else -money))
        known = closes.index[closes.index <= row["tarih"]]
        if len(known):
            # ikisi de kendi gününden bugünkü bölünme ölçeğine çevrilir: bölünme günü yapılan işlem önceki kapanışla karşılaştırılır
            price = row["fiyat"] / holdings.todays_units(row["tarih"], 1.0, splits)
            usual = traded[known[-1]] / holdings.todays_units(known[-1].date().isoformat(), 1.0, splits)
            usual = closes[known[-1]] if pd.isna(usual) else usual
            if not 1 / ODD_PRICE <= price / usual <= ODD_PRICE:
                notes.append("fiyat")
    gains = [event for event in events if event["type"] == "temettu" and event["date"] <= last_day.date().isoformat()
             and holdings.held_before(moves, event["date"]) > 0]
    if any(event.get("suspect") for event in gains):
        notes.append("temettu")
    gains = [event for event in gains if not event.get("suspect")]
    for event, rate in zip(gains, rates([event["date"] for event in gains])):
        money = holdings.held_before(moves, event["date"]) * event["amount"] * rate
        paid += money
        flows.append((event["date"], -money))
    if holdings.first_oversold(moves):
        notes.append("eksi")
    last = float(closes.iloc[-1])
    if rows and pd.notna(traded.iloc[-1]):  # alınmamış hedefte olaylar okunmaz, `close` zaten bölünmeye göre; son günden sonraki bölünme adede girdi: fiyat da ona göre
        last = float(traded.iloc[-1]) / holdings.todays_units(last_day.date().isoformat(), 1.0, splits)
    price = last * today
    return {"sembol": symbol, "adet": units, "fiyat": last, "gun": last_day.date().isoformat(), "birim_deger": price,
            "deger": max(units, 0.0) * price, "alim": bought, "satis": sold, "temettu": paid,
            "kazanc": max(units, 0.0) * price + sold + paid - bought, "notlar": sorted(set(notes)), "akis": flows}


def _targets(name: str | None) -> dict[str, float]:
    basket = baskets.load_baskets().get(name) if name else None
    if basket is None:
        return {}
    total = sum(row["pay"] for row in basket["varliklar"])
    return {row["sembol"]: row["pay"] / total for row in basket["varliklar"] if row["pay"] > 0} if total > 0 else {}


def holdings_view(body: HoldingsRequest, read_daily: Callable[[str], pd.DataFrame], events_of: Events,
                  today: date | None = None) -> dict:
    """Takip sayfası. Fiyatı okunamayan varlık `okunamayan` içinde döner ve hiçbir toplama girmez; o zaman hedeften sapma da
    yazılmaz: eksik toplamla paylar yanlış çıkardı."""
    stored = trades.load_trades()
    by_symbol: dict[str, list[dict]] = {}
    for row in stored.values():
        by_symbol.setdefault(row["sembol"], []).append(row)
    targets = _targets(body.sepet)
    wanted = [*by_symbol, *(symbol for symbol in targets if by_symbol and symbol not in by_symbol)]  # alınmamış hedefin yalnız fiyatı

    def one(symbol: str) -> dict | str:
        try:
            return _asset(symbol, by_symbol.get(symbol, []), body.para, read_daily, events_of)
        except Exception as error:
            return str(error) if isinstance(error, ValueError) else f"{symbol}: fiyat okunamadı."

    with ThreadPoolExecutor(4) as pool:
        answers = dict(zip(wanted, pool.map(one, wanted)))
    found = [answer for answer in answers.values() if isinstance(answer, dict)]
    failed = [{"sembol": symbol, "neden": answer} for symbol, answer in answers.items() if isinstance(answer, str) and symbol in by_symbol]
    rows = {row["sembol"]: row for row in found}
    now = pd.Timestamp(today or date.today())  # bütün fiyatlar birlikte eskise de yazar
    newest = max((row["gun"] for row in found), default=None)
    for row in found:
        if row["adet"] > 0 and (now - pd.Timestamp(row["gun"])).days > ENDED_DAYS:
            row["notlar"].append("bayat")
    total = sum(row["deger"] for row in found)
    flows = sorted(flow for row in found for flow in row.pop("akis"))
    compared = bool(targets and by_symbol) and not failed and total + max(body.yeni_para, 0) > 0
    if compared:
        names = [*targets, *(symbol for symbol in rows if symbol not in targets and rows[symbol]["deger"] > 0)]
        values = pd.Series({symbol: rows[symbol]["deger"] if symbol in rows else 0.0 for symbol in names})
        plan = pd.Series({symbol: targets.get(symbol, 0.0) for symbol in names})
        extra = holdings.new_money(values, plan, max(body.yeni_para, 0.0))
        for symbol in names:
            if symbol not in rows:
                rows[symbol] = {"sembol": symbol, "adet": 0.0, "fiyat": None, "gun": None, "birim_deger": None, "deger": 0.0, "alim": 0.0,
                                "satis": 0.0, "temettu": 0.0, "kazanc": 0.0, "notlar": []}
            rows[symbol].update(hedef=float(plan[symbol]), yeni=float(extra[symbol]))
    for row in rows.values():
        row["pay"] = row["deger"] / total if total > 0 and not failed else None
        row.setdefault("hedef", None)
        row.setdefault("yeni", None)
        row["fark"] = row["pay"] - row["hedef"] if row["pay"] is not None and row["hedef"] is not None else None
    bought, gain = sum(row["alim"] for row in found), sum(row["kazanc"] for row in found)
    return {"para": body.para, "gun": newest, "sinir": holdings.LIMIT, "varliklar": list(rows.values()), "okunamayan": failed,
            "toplam": {"deger": total, "alim": bought, "satis": sum(row["satis"] for row in found),
                       "temettu": sum(row["temettu"] for row in found), "kazanc": gain, "oran": gain / bought if bought > 0 else None,
                       "yillik": holdings.yearly_return(flows, total, newest) if flows and not failed else None},
            "islemler": [{"kimlik": key, **row} for key, row in reversed(stored.items())]}


def register_holdings_routes(app: FastAPI, *, read_daily: Callable[[str], pd.DataFrame], check_own_page: Callable, store_root=None,
                             events_source: Callable[[str], dict[str, Any]] | None = None,
                             prefetch: Callable[[list[str]], None] = lambda symbols: None) -> None:
    own_page = [Depends(check_own_page)]
    cache_dir = Path(store_root) / "olaylar" if store_root is not None else None  # grafikteki olaylarla ortak kayıt

    def events_of(symbol: str) -> list[dict[str, Any]]:
        found = get_corporate_actions(symbol, source=events_source, cache_dir=cache_dir, kinds=("hisse", "fon"), max_age_days=EVENTS_MAX_AGE)
        if not found.get("complete", True):
            raise ValueError(f"{symbol}: temettü ve bölünme bilgisi alınamadı.")
        return found["events"]

    @app.post("/api/holdings", dependencies=own_page)
    def get_holdings(body: HoldingsRequest) -> dict:
        prefetch([*{*(row["sembol"] for row in trades.load_trades().values()), *_targets(body.sepet)}, "EURUSD=X", "USDTRY=X"])
        return holdings_view(body, read_daily, events_of)

    def held_check(trade: dict[str, Any], key: str | None) -> Callable[[dict[str, dict]], None]:
        """Elde olandan çok satış yazılmaz; denetim kayıtla aynı kilit içinde çalışır. Bölünme bilgisi okunamazsa
        denetlenmez; sayfa durumu ayrıca gösterir."""
        try:
            splits = _splits(events_of(trade["sembol"])) if trade["yon"] == "sat" else []
        except Exception:
            return lambda stored: None

        def check(stored: dict[str, dict]) -> None:
            kept = stored.get(key) if key else None
            if trade["yon"] != "sat" or (kept and (kept["yon"], kept["sembol"]) == ("sat", trade["sembol"])
                                         and trade["adet"] <= kept["adet"] and trade["tarih"] == kept["tarih"]):
                return  # alım, ya da satışı büyütmeyen düzeltme (fiyat, masraf)
            rows = [row for other, row in stored.items() if other != key and row["sembol"] == trade["sembol"]]
            day = holdings.first_oversold(holdings.signed_units([*rows, trade], splits))
            if day and not holdings.first_oversold(holdings.signed_units(rows, splits)):
                raise ValueError(f"{date.fromisoformat(day):%d.%m.%Y} günü elde bu kadar {trade['sembol']} yok.")
        return check

    def store(body: Trade, key: str | None) -> dict:
        row = body.model_dump()
        try:
            checked = trades.checked(row, trades.load_trades().get(key) if key else None)
            return {"kimlik": trades.save_trade(checked, key, held_check(checked, key))}
        except KeyError as error:
            raise HTTPException(404, "Bu kayıt artık yok.") from error
        except ValueError as error:
            raise HTTPException(400, str(error)) from error

    @app.post("/api/trades", dependencies=own_page)
    def add_trade(body: Trade) -> dict:
        return store(body, None)

    @app.put("/api/trades/{key}", dependencies=own_page)
    def change_trade(key: str, body: Trade) -> dict:
        return store(body, key)

    @app.delete("/api/trades/{key}", dependencies=own_page)
    def remove_trade(key: str) -> dict:
        if not trades.delete_trade(key):
            raise HTTPException(404, "Bu kayıt artık yok.")
        return {"status": "ok"}

