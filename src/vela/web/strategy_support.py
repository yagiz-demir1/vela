"""Strateji bu bölümde ölçülebilir mi (G-1700)? Kod çalıştırılmadan, veri indirilmeden cevaplanır.

Çapraz test ve toplu test katmanlı stratejiyi (G-1701) ve gün içi emirleri ölçer; açılışla işlem yapanı ölçemez. Karma ve
bugünkü durum katmanlıyı da ölçemez. Çalıştırıcı da reddeder (`sandbox._check_timing`), ama ancak bütün listenin verisi
okunduktan sonra. `POST /api/strategy/support` `{code, section, risk?}` → `{refused: mesaj ya da null}`.
"""

from typing import Literal

from fastapi import FastAPI
from pydantic import BaseModel, Field

from vela.engine.sessions import CLOSE_ONLY, TIMINGS, unknown_timing
from vela.strategies.sandbox import LAYERS_REFUSED, ORDERS_REFUSED, check_code, timing_refused
from vela.ui.saved_strategies import MAX_CODE, strategy_timing, uses_layers, uses_orders
from vela.web.layered_measure import RISK_WITH_LAYERS
from vela.web.risk_settings import RiskSettings

ORDER_SECTIONS = ("capraz", "toplu", "karma")  # gün içi emirleri ölçebilenler (G-1412, G-1450)
LAYER_SECTIONS = ("capraz", "toplu")  # katmanları sembol sembol ölçebilenler (G-1701)
Section = Literal["capraz", "toplu", "karma", "durum"]


class SupportCheck(BaseModel):
    code: str = Field(min_length=1, max_length=MAX_CODE)
    section: Section
    risk: RiskSettings = RiskSettings()


def refusal_reason(code: str, section: Section, risk: RiskSettings = RiskSettings()) -> str | None:
    """Bölümün bu kodu ölçememe nedeni; ölçebiliyorsa None. Çalıştırıcının sırası ve metinleriyle aynıdır."""
    if section not in ORDER_SECTIONS and uses_orders(code):
        return ORDERS_REFUSED
    if uses_layers(code):
        if section not in LAYER_SECTIONS:
            return LAYERS_REFUSED
        if risk.active:
            return RISK_WITH_LAYERS
    timing = strategy_timing(code)
    if timing not in TIMINGS:
        return unknown_timing(timing)
    return None if timing in CLOSE_ONLY else timing_refused(timing)


def check_supported(code: str, section: Section, risk: RiskSettings = RiskSettings()) -> None:
    """Kod izinli ve bölümde ölçülebilir mi; değilse ValueError. Veri indirilmeden önce çağrılır."""
    check_code(code)
    if (reason := refusal_reason(code, section, risk)) is not None:
        raise ValueError(reason)


def register_support_routes(app: FastAPI) -> None:
    @app.post("/api/strategy/support")
    def strategy_support(body: SupportCheck) -> dict:
        """Kod çalıştırılmaz. Bozuk ya da izinsiz kodun nedeni de `refused`'dadır."""
        try:
            check_supported(body.code, body.section, body.risk)
        except ValueError as exc:
            return {"refused": str(exc)}
        return {"refused": None}
