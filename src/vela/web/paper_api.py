"""Kağıt işlem API'si (07.12; kayıt ve hesap `vela.forward.paper`).

- `GET /api/paper`: takipler ve günlükten özetleri (veri okumaz); `evidence`: sonucun kanıt sayılması için gereken
  süre; açık takipler ve günü kaydedilmiş durdurulanlar sayılır (G-1010).
- `POST /api/paper` `{"strategy": dosya, "symbol"?: str, "universe"?: liste adı, "discovery"?: bool, "assumptions"?, "cost_bps"?}`:
  takip başlar (kod kopyalanır). `assumptions`: testin varsayımları (G-2153); takip işlemi hep kapanışta ve yerel parada yapar,
  başka seçim `not_followed`da adıyla döner; verilmezse piyasa maliyeti ve faizsiz nakit. `discovery`: kodun başındaki keşif listesiyle (G-807). Aynı strateji aynı listede açık takipteyse 409.
- `POST /api/paper/check`: açık takiplerin kesinleşmiş yeni günleri kaydedilir. Ekran açılışta ve saatte bir çağırır.
- `GET /api/paper/{id}`: ayrıntı ve aynı kodun bugünkü veriyle backtesti (aynı günlerde), işlemler, uyuşmayan günler.
- `POST /api/paper/{id}/active` `{"active": bool}`, `DELETE /api/paper/{id}`.
Kayıt bu bilgisayarda kalır (`veri/kagit/`, .gitignore'da). Değiştiren istekler sadece kendi sayfamızdan.
"""

from datetime import UTC, datetime
from functools import partial
from typing import Callable

import pandas as pd
from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel, Field

import vela.ui.watchlists as watchlists
from vela.web.assumptions import Assumptions, effective_cost, native_currency
from vela.web.candles import known_symbol
from vela.forward import paper
from vela.forward.scorecard import evidence
from vela.indicators.external_series import refuse_smoothed
from vela.research import bars
from vela.strategies.sandbox import LAYERS_REFUSED, run_strategy_code_many
from vela.ui import saved_strategies
import vela.data.fundamentals_pit as fundamentals_pit

NOTES = [
    "Sinyal günün kapanışında kaydedilir, sonradan değişmez. Gün, kapanıştan yarım saat sonra kesinleşir; kaçan "
    "günler 'geç' yazılır.",
    "İşlem fiyatı o günün kapanışıdır; maliyet ve nakit faizi takibin başladığı testteki gibidir.",
    "Backtest sütunu: aynı kod, aynı günler, bugünkü veri. Uyuşmayan gün: kod geleceğe bakıyor ya da veri "
    "düzeltilmiş. Kısa süre anlamsız.",
]
ORDER_NOTE = ("Emirler takibin ilk gününden başlar (alım o kapanışta). Stop, kâr al, limit günün uç fiyatına "
              "bakar; aynı gün ikisi olursa stop önce.")


class PaperSpec(BaseModel):
    strategy: str = Field(min_length=1, max_length=120)
    symbol: str | None = Field(default=None, max_length=40)
    universe: str | None = Field(default=None, max_length=120)
    discovery: bool = False  # G-807: Strateji fikirlerindeki keşif listesiyle
    assumptions: Assumptions | None = None
    cost_bps: float = Field(default=10.0, ge=0, le=500)


class Active(BaseModel):
    active: bool


def _with_code_note(item: dict) -> dict:
    """Kayıtlı dosya takipten sonra değiştiyse ya da silindiyse not (takip eski kodla sürer)."""
    try:
        current = saved_strategies.load_strategy(item["strategy_file"])["code"]
        changed = paper.code_hash(current) != item["code_hash"]
        note = "Kayıtlı strateji takipten sonra değişti; takip başladığı andaki kodla sürüyor." if changed else None
    except (KeyError, OSError, ValueError):
        note = "Kayıtlı strateji dosyası silinmiş; takip başladığı andaki kodla sürüyor."
    return {**item, "code_note": note}


def _tested_with(body: PaperSpec, symbols: list[str]) -> dict:
    """Takibin saklayacağı varsayımlar ve uyamadığı seçimler (`paper.add_tracking`)."""
    chosen = body.assumptions
    if chosen is None:
        return {}
    missed = {"execution": chosen.execution != "close", "currency": not native_currency(symbols, chosen.currency)}
    return {"assumptions": {**chosen.model_dump(exclude=set(missed)), "cost_bps": body.cost_bps}, "not_followed": [name for name, one in missed.items() if one]}


def register_paper_routes(app: FastAPI, *, read_daily: Callable[[str], pd.DataFrame],
                          check_own_page: Callable[[Request], None], runner: Callable | None = None,
                          clock: Callable[[], datetime] | None = None) -> None:
    """`runner`: strateji çalıştırıcısı (testlerde sahte); `clock`: şimdiki an (testlerde sabit)."""
    now = clock or (lambda: datetime.now(UTC))
    if runner is None:
        # geleceğe bakma denetimi burada gerekmez; karşılaştırma bunu zaten gösterir
        run = partial(run_strategy_code_many, lookahead_symbols=0, read_daily=read_daily, orders=True)
        record = partial(run, fresh=True)  # G-1071: yazılan gün değişmez; endeksin o günü gelmediyse sonra yazılır
    else:
        def run(code, frames):
            return runner(code, frames)
        record = run

    def daily_cost(rules: dict, symbol: str, prices: pd.DataFrame) -> float | pd.Series:
        return effective_cost(symbol, rules["cost_bps"], Assumptions(costs=rules["costs"]), prices, read_daily)

    run, record = bars.tracking_runner(run), bars.tracking_runner(record)  # G-1773: kod kendi mumunda

    @app.get("/api/paper")
    def paper_list() -> dict:
        try:
            items = [_with_code_note(paper.summary(t)) for t in paper.list_trackings()]
        except ValueError as exc:  # bozuk takip dosyası
            raise HTTPException(500, f"Kağıt işlem kaydı okunamadı: {exc}") from None
        # Durdurulan takip de denenmiştir: sayılmazsa kötüleri durdurmak kalanın süresini kısaltırdı.
        tried = sum(1 for item in items if item["active"] or item["days"])
        return {"trackings": items, "notes": NOTES, "evidence": evidence(tried)}

    @app.post("/api/paper")
    def paper_add(request: Request, body: PaperSpec) -> dict:
        check_own_page(request)
        try:
            saved = saved_strategies.load_strategy(body.strategy)
        except (KeyError, OSError, ValueError):
            raise HTTPException(404, f"Kayıtlı strateji bulunamadı: {body.strategy}") from None
        if saved_strategies.strategy_timing(saved["code"]) != "kapanis":  # G-970: takip kapanış fiyatıyla kaydeder
            raise HTTPException(400, "Takip yalnız kapanışta işlem yapan stratejilerle çalışır; bu strateji açılışta, gün "
                                     "içinde ya da gecelik işlem yapıyor.")
        if saved_strategies.uses_layers(saved["code"]):  # G-1283: çalıştırıcı katmanlı kodu reddeder, takip hiç gün yazmazdı
            raise HTTPException(400, LAYERS_REFUSED)
        try:
            weekly = bars.daily_or_weekly(None, saved["code"]) == bars.WEEKLY  # saatlik strateji günlük kaydedilmez
            if weekly and saved_strategies.uses_orders(saved["code"]):
                raise ValueError(bars.refusal("kapanis", False, True))
            refuse_smoothed(saved["code"])  # G-1030: eski takip sürer, yenisi başlamaz
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None
        if body.discovery:
            source, symbols = saved_strategies.discovery_of(saved["code"])
            if not symbols:
                raise HTTPException(400, "Bu stratejinin keşif listesi yok; takip için bir liste seçin.")
        elif body.universe:
            symbols = watchlists.load_watchlists().get(body.universe)
            if not symbols:
                raise HTTPException(400, f"Bilinmeyen ya da boş liste: {body.universe}")
            source = body.universe
        elif body.symbol:
            known_symbol(body.symbol)
            symbols, source = [body.symbol], body.symbol
        else:
            raise HTTPException(400, "Sembol ya da liste seçin.")
        try:
            tracking = paper.add_tracking(strategy_file=saved["file"], name=saved["name"], code=saved["code"],
                                          symbols=symbols, source=source, now=now(), **_tested_with(body, symbols))
        except paper.AlreadyTracking as exc:
            raise HTTPException(409, str(exc)) from None
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None
        return _with_code_note(paper.summary(tracking))

    @app.post("/api/paper/check")
    def paper_check(request: Request) -> dict:  # async değil: veri okuma ve hesap sunucuyu bekletmesin
        check_own_page(request)
        recorded, remaining, errors = 0, 0, {}
        for tracking in paper.list_trackings():
            if not tracking.get("active"):
                continue
            try:
                # G-285: fk() gibi oran varsa finansal veri; bayrak sadece bu takibin bağlamında
                result = fundamentals_pit.run_with(fundamentals_pit.mentions(tracking.get("code")),
                                                   paper.record_tracking, tracking, read_daily, record, now=now(), daily_cost=daily_cost)
            except Exception as exc:  # bir takibin hatası ötekileri durdurmaz
                errors[str(tracking["id"])] = {"*": f"{getattr(exc, 'detail', None) or exc}"}
                continue
            recorded += result["recorded"]
            remaining += result["remaining"]
            if result["errors"]:
                errors[str(tracking["id"])] = result["errors"]
        return {"recorded": recorded, "remaining": remaining, "errors": errors}

    @app.get("/api/paper/{tracking_id}")
    def paper_detail(tracking_id: int) -> dict:
        try:
            tracking = paper.get_tracking(tracking_id)
        except KeyError:
            raise HTTPException(404, f"Takip bulunamadı: {tracking_id}") from None
        try:
            fundamentals_pit.want(tracking.get("code"))  # G-285
            detail = paper.compare(tracking, read_daily, run, daily_cost=daily_cost)
        except ValueError as exc:  # strateji kodu artık çalışmıyor
            raise HTTPException(400, str(exc)) from None
        return {**_with_code_note(detail), "notes": NOTES + bars.tracking_notes(tracking["code"]),
                "order_note": ORDER_NOTE if saved_strategies.uses_orders(tracking["code"]) else None}

    @app.post("/api/paper/{tracking_id}/active")
    def paper_active(request: Request, tracking_id: int, body: Active) -> dict:
        check_own_page(request)
        try:
            return _with_code_note(paper.summary(paper.set_active(tracking_id, body.active, now=now())))
        except KeyError:
            raise HTTPException(404, f"Takip bulunamadı: {tracking_id}") from None

    @app.delete("/api/paper/{tracking_id}")
    def paper_delete(request: Request, tracking_id: int) -> dict:
        check_own_page(request)
        try:
            paper.delete_tracking(tracking_id)
        except KeyError:
            raise HTTPException(404, f"Takip bulunamadı: {tracking_id}") from None
        return {"deleted": tracking_id}
