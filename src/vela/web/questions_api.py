"""Nedensellik → Soru sor, Sebepler birlikte ve Zincir'in sunucu yolları (G-1616, G-1617).

- `GET /api/questions/ask?cause=&size=&direction=&target=&ahead=&before=`: neden bir haftada bu kadar oynayınca hedef ne yaptı (`causal.questions`).
- `GET /api/questions/together?target=&cause=&cause=&period=`: hedefin oynamasını sebepler ne kadar açıklıyor (`causal.together`).
- `GET /api/questions/chain?link=&link=&link=`: ilk halkadan sonuca zincir.
  Bilinmeyen seçenek 422, fiyatı alınamayan seri 502.

Aynı haftaya bakan ölçümler ayrılmış dönemin fiyatını da okur: ekran geçmişi açıklar, kural sınamaz (karar 26.12.2026). Sonraki haftalara bakan
sorular o dönemden önce durur. Yapay zekâ bağlantısı yalnız ilk yolu, `before` ile (o günden önceki haftalar) kullanır.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from itertools import pairwise
from typing import Annotated, Callable, Literal

import pandas as pd
from fastapi import FastAPI, HTTPException, Query

from vela.causal import questions, weekly
from vela.causal import together as linked
from vela.data import rates
from vela.validation.holdout import holdout_start


def _now() -> datetime:
    return datetime.now(UTC)


def _refuse_overlap(one: str, other: str) -> None:
    if {one, other} == weekly.OVERLAP:
        raise HTTPException(422, "Riskli tahvil serisi ABD 5 yıllık faiziyle hesaplanıyor, ikisinin bağı ölçülmez.")


def _until() -> str:
    return holdout_start() or str(_now().date())


def register_question_routes(app: FastAPI, *, read_daily: Callable[[str], pd.DataFrame],
                             prefetch: Callable[[list[str]], None] = lambda symbols: None) -> None:
    def read_weeks(names: list[str]) -> tuple[pd.DataFrame, list[str]]:
        """Haftalık tablo ve fiyatı alınamayan sepet şirketleri."""
        if unknown := [name for name in names if name not in weekly.SERIES]:
            raise HTTPException(422, f"Bilinmeyen seri: {', '.join(unknown)}")
        now, closes = _now(), {}
        symbols = weekly.symbols_of(names)
        prefetch(symbols)
        for symbol in symbols:
            try:
                closes[symbol] = read_daily(symbol)["close"].dropna()  # bitmemiş hafta `last_week` ile atılır
            except Exception:  # sepette birkaç şirket eksik olabilir; yetmiyorsa aşağıda söylenir
                continue
        missing = [symbol for symbol in symbols if symbol not in closes]
        if not weekly.enough(names, closes):
            raise HTTPException(502, f"Fiyatı alınamadı: {', '.join(missing)}")
        policy = rates.load_history("TRY") if "tcmb" in names else None
        if policy is not None and policy.empty:
            raise HTTPException(502, "Faiz kararları okunamadı.")
        return weekly.table(names, closes, policy, weekly.last_week(symbols, now)), missing

    @app.get("/api/questions/ask")
    def ask_question(cause: str, target: str, size: Literal["any", "clear", "hard"] = "clear", direction: Literal["up", "down"] = "up",
                     ahead: Literal["0", "1", "4"] = "0", before: date | None = None) -> dict:  # async değil: indirme diğer istekleri bekletmesin
        if cause == target:
            raise HTTPException(422, "Neden ile sonuç aynı.")
        _refuse_overlap(cause, target)
        weeks, missing = read_weeks([cause, target])
        if before:
            weeks = weeks[weeks.index < pd.Timestamp(before)]
        return questions.ask(weeks, cause, target, size=size, up=direction == "up", ahead=int(ahead),
                             until=_until(), target_unit=weekly.SERIES[target].unit) | {"prices_missing": missing}

    @app.get("/api/questions/together")
    def explain_together(target: str, cause: Annotated[list[str], Query(min_length=1, max_length=linked.MOST_CAUSES)],
                         period: Literal["0", "1", "2"] = "1") -> dict:
        if len({target, *cause}) <= len(cause):
            raise HTTPException(422, "Aynı seri iki kez seçildi.")
        for one in cause:
            _refuse_overlap(one, target)
        weeks, missing = read_weeks([target, *cause])
        return linked.together(weeks, target, cause, period=int(period), until=_until()) | {"prices_missing": missing}

    @app.get("/api/questions/chain")
    def follow_chain(link: Annotated[list[str], Query(min_length=2, max_length=linked.MOST_LINKS)]) -> dict:
        if len(set(link)) < len(link):
            raise HTTPException(422, "Aynı halka iki kez var.")
        for one, after in pairwise(link):
            _refuse_overlap(one, after)
        weeks, missing = read_weeks(link)
        return linked.chain(weeks, link, first_unit=weekly.SERIES[link[0]].unit, until=_until()) | {"prices_missing": missing}
