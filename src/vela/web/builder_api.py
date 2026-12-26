"""Strateji kurma yardımcıları (G-129). `create_app` bu yolları bağlar.

- `GET /api/strategy/templates`: hazır stratejiler (klasik stratejiler Python koduyla, grupları ve parametreleriyle).
- `POST /api/strategy/template-code` (G-200): hazır stratejinin kodu, formdaki parametrelerle (kod yazmadan).
- `POST /api/strategy/rules-code`: kural kurucunun kurallarından Python kodu (G-126 `rules_to_code`). Kod
  çalıştırılmaz, sadece üretilir; editöre yazılır ya da "Kalıplarla backtest"te (G-1642) test edilir. Kuralda geçen kendi
  göstergesinin (`ozel:<dosya>`) kayıtlı kodu stratejinin içine yazılır.
"""

from typing import Literal

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

import vela.ui.saved_indicators as saved
from vela.strategies.rule_code import MAX_LAG, rules_to_code
from vela.strategies.templates import render_code, template_list

MAX_RULES = 8  # giriş ve çıkışta en çok bu kadar koşul


class IndicatorPart(BaseModel):
    name: str = Field(min_length=1, max_length=len(saved.PREFIX) + 64)  # kendi göstergesinin dosya adı 64 harfe kadar
    params: dict[str, float | int] = Field(default_factory=dict)
    column: str | None = None
    timeframe: Literal["1w", "1mo"] | None = None  # 08.12: haftalık/aylık değer (boş: stratejinin kendi mumları)
    lag: int = Field(default=0, ge=0, le=MAX_LAG)  # G-1640: kaç mum önceki değer


class RulePart(BaseModel):
    left: IndicatorPart
    op: str
    right: IndicatorPart | float


class TemplateCodeRequest(BaseModel):
    key: str = Field(min_length=1, max_length=40)
    params: dict[str, float | int] = Field(default_factory=dict)


class RulesRequest(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    entry: list[RulePart] = Field(min_length=1, max_length=MAX_RULES)
    exit: list[RulePart] | None = Field(default=None, min_length=1, max_length=MAX_RULES)  # None: giriş bozulunca (G-1643)
    entry_join: Literal["ve", "veya"] = "ve"
    exit_join: Literal["ve", "veya"] = "veya"
    direction: Literal["uzun", "kisa"] = "uzun"


def _own_indicators(rules: list[RulePart]) -> dict[str, dict]:
    """Kurallarda geçen kendi göstergeleri, adıyla; silinmiş ya da bozuksa ValueError."""
    names = {part.name for rule in rules for part in (rule.left, rule.right) if isinstance(part, IndicatorPart)}
    found = {}
    for name in sorted(n for n in names if n.startswith(saved.PREFIX)):
        try:
            found[name] = saved.load_indicator(name[len(saved.PREFIX):])
        except KeyError:
            raise ValueError(f"Kendi göstergen bulunamadı (silinmiş olabilir): {name[len(saved.PREFIX):]}") from None
    return found


def register_builder_routes(app: FastAPI) -> None:
    @app.get("/api/strategy/templates")
    def templates() -> list[dict]:
        return template_list()

    @app.post("/api/strategy/template-code")
    def template_code(body: TemplateCodeRequest) -> dict:
        try:
            return {"code": render_code(body.key, body.params)}
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None

    @app.post("/api/strategy/rules-code")
    def rules_code(body: RulesRequest) -> dict:
        def plain(rule: RulePart) -> dict:
            right = rule.right.model_dump() if isinstance(rule.right, IndicatorPart) else rule.right
            return {"left": rule.left.model_dump(), "op": rule.op, "right": right}
        try:
            code = rules_to_code(body.name, [plain(r) for r in body.entry], None if body.exit is None else [plain(r) for r in body.exit],
                                 entry_join=body.entry_join, exit_join=body.exit_join, direction=body.direction,
                                 custom=_own_indicators(body.entry + (body.exit or [])))
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None
        return {"code": code}
