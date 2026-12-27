"""Nedensellik → Soru sor'un sunucu yolu (G-1616).

- `GET /api/questions/ask?cause=&size=&direction=&target=&ahead=`: neden bir haftada bu kadar oynayınca hedef ne yaptı (`causal.questions`).
  Bilinmeyen seçenek 422, fiyatı alınamayan seri 502.

Aynı hafta soruları ayrılmış dönemin fiyatını da okur: ekran geçmişi açıklar, kural sınamaz (karar 26.12.2026). Sonraki haftalara bakan
sorular o dönemden önce durur. Yapay zekâ bağlantısı bu yolu sunmaz.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Callable, Literal

import pandas as pd
from fastapi import FastAPI, HTTPException

from vela.causal import questions, weekly
from vela.data import rates
from vela.validation.holdout import holdout_start


def _now() -> datetime:
    return datetime.now(UTC)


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
                     ahead: Literal["0", "1", "4"] = "0") -> dict:  # async değil: indirme diğer istekleri bekletmesin
        if cause == target:
            raise HTTPException(422, "Neden ile sonuç aynı.")
        weeks, missing = read_weeks([cause, target])
        return questions.ask(weeks, cause, target, size=size, up=direction == "up", ahead=int(ahead),
                             until=holdout_start() or str(_now().date()), target_unit=weekly.SERIES[target].unit) | {"prices_missing": missing}
