"""Uzun Vade sepetlerinin API'si (G-2310); kurallar `vela.ui.baskets` içinde. Hesaplar (G-2316): `engine.long_term`."""

from datetime import date
from typing import Callable, Literal

import numpy as np
import pandas as pd

from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel

from vela.data.symbols import get_symbol
from vela.engine import future_range, long_term, weighting
from vela.engine.market_rules import trade_cost_bps
from vela.research import basket_history
from vela.research.report_parts import largest_drawdowns, monthly_returns
from vela.ui import baskets

WORLD = "EUNL.DE"  # karşılaştırılan dünya fonu: MSCI World, 2013'ten beri avroyla


class Asset(BaseModel):
    sembol: str
    pay: float = 0


class BasketUpdate(BaseModel):
    """`eski_ad`: düzenlenen sepetin adı; yeni sepette boş."""
    yontem: str
    varliklar: list[Asset]
    eski_ad: str | None = None
    hesap: dict[str, str] | None = None  # paylar Hesapla'dan geldiyse yöntemi ve günü


class RiskRequest(BaseModel):
    yontem: str
    varliklar: list[Asset]
    para: Literal["TRY", "USD", "EUR"] = "EUR"


class HistoryRequest(RiskRequest):
    """`bas`: seçilen başlangıç; boşsa en genç varlığın ilk günü."""
    baslangic: float = 0
    aylik: float = 0
    dengeleme: Literal["ay", "ceyrek", "yil"] = "ceyrek"
    bas: date | None = None


class FutureRequest(RiskRequest):
    """TL yoktur: TL'de sonuç, yılların enflasyonunu tahmin etmeyi gerektirir."""
    para: Literal["USD", "EUR"] = "EUR"
    baslangic: float = 0
    aylik: float = 0
    dengeleme: Literal["ay", "ceyrek", "yil"] = "ceyrek"
    yil: Literal[5, 10, 15, 20] = 15
    hedef: float = 0


class View(BaseModel):
    """Kullanıcının görüşü: bu varlık yılda yüzde `getiri` kazandırır."""
    sembol: str
    getiri: float
    guven: Literal["az", "orta", "cok"] = "orta"


class WeightRequest(RiskRequest):
    hesap: Literal["risk", "ortalama", "gorus"]
    gorusler: list[View] = []


def _weights(body: RiskRequest) -> dict[str, float]:
    """Payı 0'dan büyük varlıklar, toplamı 1. Payı 0 olan varlık dönemi kısaltmasın diye hesaba girmez."""
    rows = baskets.checked_assets(body.yontem, [row.model_dump() for row in body.varliklar], set())
    total = sum(row["pay"] for row in rows)
    return {row["sembol"]: row["pay"] / total for row in rows if row["pay"] > 0}


def _day(moment: pd.Timestamp) -> str:
    return moment.date().isoformat()


def _period(prices: basket_history.Prices) -> dict:
    return {"ilk": _day(prices.closes.index[0]), "son": _day(prices.closes.index[-1]), "bitti": prices.ended,
            "en_genc": {"sembol": prices.youngest, "gun": _day(prices.starts[prices.youngest])}}


def risk_view(body: RiskRequest, read_daily: Callable[[str], pd.DataFrame]) -> dict:
    """Sepet sayfası: beklenen oynaklık, risk payları, birlikte hareket. Geçmiş kısaysa `risk` None."""
    weights = _weights(body)
    prices = basket_history.load(weights, body.para, read_daily)
    found = long_term.risk(prices.closes, weights)
    if found is None:
        return {**_period(prices), "risk": None}
    return {**_period(prices), "risk": {
        "oynaklik": found["volatility"], "hafta": found["weeks"], "ilk": _day(found["first"]),
        "varliklar": [{"sembol": symbol, "pay": weights[symbol], "risk": float(found["share"][symbol]),
                       "oynaklik": float(found["own"][symbol])} for symbol in weights],
        "birlikte": [[None if pd.isna(value) else round(float(value), 4) for value in row]
                     for row in found["related"].to_numpy()]}}


def history_view(body: HistoryRequest, read_daily: Callable[[str], pd.DataFrame]) -> dict:
    """Geçmiş sayfası: sepet, aynı para girişiyle eşit ağırlık ve dünya fonu. Dünya fonu sepetten geç başlıyorsa yoktur."""
    weights = _weights(body)
    prices = basket_history.load(weights, body.para, read_daily)
    if body.bas is not None:
        prices = prices.since(pd.Timestamp(body.bas))
    plan = {"initial": body.baslangic, "monthly": body.aylik, "rebalance": body.dengeleme}

    def run(shares: dict[str, float], closes: pd.DataFrame) -> long_term.History:
        return long_term.simulate(closes, shares, cost_bps={symbol: trade_cost_bps(symbol) for symbol in shares},
                                  open_days=prices.open_days, **plan)

    own = run(weights, prices.closes)
    found = {"sepet": own}
    equal = {symbol: 1 / len(weights) for symbol in weights}
    if any(abs(weights[symbol] - share) > 1e-6 for symbol, share in equal.items()):
        found["esit"] = run(equal, prices.closes)
    world, world_first, failed = None, None, False
    if set(weights) != {WORLD}:
        try:
            world, world_first = basket_history.beside(WORLD, body.para, read_daily, prices.closes.index)
        except Exception:  # karşılaştırma yüklenemedi diye sepetin kendi sonucu kaybolmasın; ekranda yazar
            failed = True
    if world is not None:  # ödemeler aynı günlerde: fonun borsası o gün kapalıysa son kapanışından alınır
        found["dunya"] = run({WORLD: 1.0}, world.to_frame(WORLD))
    table = own.table
    # Tabloların başı 1: ilk alımın maliyeti de ilk ayın getirisine ve düşüşe sayılır (`summary` ile aynı).
    curve = pd.concat([pd.Series([1.0], index=table.index[:1]), table["index"]])
    return {**_period(prices), "para": body.para, "gunler": [_day(day) for day in table.index],
            "yatirilan": table["paid"].round(2).tolist(),
            "degerler": {key: history.table["value"].round(2).tolist() for key, history in found.items()},
            "endeksler": {key: history.table["index"].round(6).tolist() for key, history in found.items()},
            "ozet": {key: long_term.summary(history) for key, history in found.items()},
            "dunya": {"sembol": WORLD, "ad": get_symbol(WORLD)["name"],
                      "ilk": None if world_first is None else _day(world_first), "hata": failed},
            "dususler": largest_drawdowns(curve), "aylar": monthly_returns(curve),
            "varliklar": [{"sembol": symbol, "hedef": weights[symbol], "son": float(own.held[symbol] / own.held.sum()),
                           "ilk": _day(prices.starts[symbol])} for symbol in weights]}


def future_view(body: FutureRequest, read_daily: Callable[[str], pd.DataFrame]) -> dict:
    """Gelecek sayfası (G-2330): olası sonuç aralığı. Geçmiş, Geçmiş sayfasının dengelemesi ve maliyetiyle kurulur."""
    weights = _weights(body)
    prices = basket_history.load(weights, body.para, read_daily)
    costs = {symbol: trade_cost_bps(symbol) for symbol in weights}
    past = long_term.simulate(prices.closes, weights, initial=1.0, monthly=0.0, rebalance=body.dengeleme, cost_bps=costs,
                              open_days=prices.open_days)
    returns = future_range.whole_months(past.table["index"])
    if len(returns) < future_range.MIN_MONTHS:
        raise ValueError(f"Gelecek hesabı en az {future_range.MIN_MONTHS // 12} yıllık ortak geçmiş ister. "
                         f"En genç varlık: {prices.youngest}, ilk günü {prices.closes.index[0]:%d.%m.%Y}.")
    found = future_range.outlook(returns, initial=body.baslangic, monthly=body.aylik, years=body.yil,
                                 cost=sum(share * costs[symbol] for symbol, share in weights.items()) / 10_000)
    today = prices.closes.index[-1]
    middle = float(found.bands[-1, 2])
    return {**_period(prices), "para": body.para, "gunler": [_day(today + pd.DateOffset(months=i)) for i in range(len(found.paid))],
            "bantlar": {f"p{round(level * 100)}": found.bands[:, i].round(2).tolist() for i, level in enumerate(future_range.LEVELS)},
            "yatirilan": found.paid.round(2).tolist(), "hedef": found.reach(body.hedef) if body.hedef > 0 else None,
            "az_kalma": found.below_paid(), "bugunun_parasi": round(middle / (1 + future_range.INFLATION) ** body.yil, 2),
            "sakin": found.volatility < future_range.LOW_VOLATILITY, "gecmis_ay": found.months,
            "varliklar": [{"sembol": symbol} for symbol in weights]}


def _percents(shares) -> list[float]:
    """Onda bir puana yuvarlanmış yüzdeler; yuvarlama artığı en büyük paya gider, toplam 100 kalır."""
    found = [round(float(share) * 100, 1) for share in shares]
    largest = found.index(max(found))
    found[largest] = round(100 - sum(found[:largest] + found[largest + 1:]), 1)
    return found


def weight_view(body: WeightRequest, read_daily: Callable[[str], pd.DataFrame]) -> dict:
    """Sepet → Hesapla (G-2333): yöntemin önerdiği paylar ve geçmişte eşit payla karşılaştırması.

    Karşılaştırmada her gün yalnız o güne kadarki fiyatlar bilinir. Black-Litterman geçmişte denenemez: görüş bugünündür."""
    from_own = body.hesap == "gorus"
    rows = baskets.checked_assets(body.yontem if from_own else "esit", [row.model_dump() for row in body.varliklar], set())
    symbols = [row["sembol"] for row in rows]
    if len(symbols) < 2:
        raise ValueError("Pay hesabı için sepette en az iki varlık olmalı.")
    if body.para == "TRY" and body.hesap != "risk":
        raise ValueError("Bu yöntem TL ile hesaplanmaz: beklenen getiri enflasyon tahmini ister. Avro ya da dolar seç.")
    prices = basket_history.load(symbols, body.para, read_daily)
    weekly = long_term.week_returns(prices.closes)
    implied, past = None, None
    if from_own:
        views = {}
        for view in body.gorusler:
            if view.sembol not in symbols:
                raise ValueError(f"Sepette olmayan varlık: {view.sembol}")
            if not abs(view.getiri) <= weighting.VIEW_LIMIT * 100:
                raise ValueError(f"Görüş yılda en çok %{weighting.VIEW_LIMIT * 100:.0f} olabilir.")
            views[symbols.index(view.sembol)] = (view.getiri / 100, weighting.CONFIDENCE[view.guven])
        total = sum(row["pay"] for row in rows)
        shares, implied, _ = weighting.with_views(weighting.checked_covariance(weekly), np.array([row["pay"] / total for row in rows]), views)
    else:
        shares = weighting.suggest(body.hesap, weekly)
        curves = weighting.tried_in_the_past(prices.closes, body.hesap, {symbol: trade_cost_bps(symbol) for symbol in symbols})
        if curves:
            own = curves[body.hesap]
            past = {"ilk": _day(own.index[0]), **{("yontem" if name == body.hesap else name): {
                "yillik": float((curve.iloc[-1] / curve.iloc[0]) ** (1 / long_term.years_between(curve.index[0], curve.index[-1])) - 1),
                "dusus": float((curve / curve.cummax()).min() - 1)} for name, curve in curves.items()}}
    return {**_period(prices), "gecmis": past,
            "varliklar": [{"sembol": symbol, "oneri": share, "varsayilan": None if implied is None else round(float(implied[i]) * 100, 1)}
                          for i, (symbol, share) in enumerate(zip(symbols, _percents(shares)))]}


def register_basket_routes(app: FastAPI, *, read_daily: Callable[[str], pd.DataFrame], check_own_page: Callable,
                           prefetch: Callable[[list[str]], None] = lambda symbols: None) -> None:
    own_page = [Depends(check_own_page)]

    @app.get("/api/baskets")
    def get_baskets() -> list[dict]:
        return [{"ad": name, **basket} for name, basket in baskets.load_baskets().items()]

    @app.put("/api/baskets/{name}", dependencies=own_page)
    def put_basket(name: str, body: BasketUpdate) -> dict:
        try:
            basket = baskets.save_basket(name, body.yontem, [row.model_dump() for row in body.varliklar], body.eski_ad, body.hesap)
        except ValueError as error:
            raise HTTPException(400, str(error)) from error
        return {"ad": name.strip(), **basket}

    def answer(view: Callable, body: RiskRequest) -> dict:
        prefetch([row.sembol for row in body.varliklar] + [WORLD, "EURUSD=X", "USDTRY=X"])
        try:
            return view(body, read_daily)
        except ValueError as error:
            raise HTTPException(400, str(error)) from error

    @app.post("/api/baskets/risk", dependencies=own_page)
    def basket_risk(body: RiskRequest) -> dict:
        return answer(risk_view, body)

    @app.post("/api/baskets/history", dependencies=own_page)
    def basket_past(body: HistoryRequest) -> dict:
        return answer(history_view, body)

    @app.post("/api/baskets/future", dependencies=own_page)
    def basket_future(body: FutureRequest) -> dict:
        return answer(future_view, body)

    @app.post("/api/baskets/weights", dependencies=own_page)
    def basket_weights(body: WeightRequest) -> dict:
        return answer(weight_view, body)

    @app.delete("/api/baskets/{name}", dependencies=own_page)
    def delete_basket(name: str) -> dict:
        if not baskets.delete_basket(name):
            raise HTTPException(404, f"Sepet bulunamadı: {name}")
        return {"status": "ok"}
