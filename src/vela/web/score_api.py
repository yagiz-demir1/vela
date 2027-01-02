"""Teknik temel puanlama API'si (G-931, Yağız 22.12): listenin bugünkü hisseleri 69 üzerinden puanlanır.

`POST /api/factor/score` `{"universe"}`: her hisse için temel (46), teknik (23) ve toplam puan ayrı döner; hesap ve
kurallar `engine/score.py`de. Bugünkü üyeler, bilinen son bilanço ve son fiyat kullanılır (veri okuma bugünkü tek oranlı
sıralamayla ortak: `factor_api.load_current`). Test değildir: portföy hesabı yok, deneme sayılmaz.
"""

from typing import Callable

import numpy as np
import pandas as pd
from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel, Field

import vela.data.fundamentals_pit as fundamentals_pit
from vela.data.symbols import load_symbols
from vela.engine.score import (COLUMNS, FINANCIAL_SECTORS, GROUP_POINTS, HEALTH_SERVICES, LOSS_MARGIN, METRICS, MIN_PEERS,
                               NO_GROSS_SECTORS, momentum_12_1, score_table)
from vela.metrics import finite_or_none
from vela.web.factor_api import MAX_SYMBOLS, bank_groups, data_notes, data_summary, day_closed, load_current
from vela.web.universe import universe

SHORT = {"fk": "F/K", "pddd": "PD/DD", "fd_favok": "FD/FAVÖK", "piotroski": "Piotroski", "net_marj": "Net marj",
         "brut_varlik": "Brüt kâr/varlık",
         "borc_ozk": "Borç/özk.", "momentum": "12-1 ay getiri"}  # tabloda yer az: kısa adlar
REASONS = {"ucuzluk": "ucuzluk ölçülerinden en az ikisi yok", "kalite": "kalite ölçülerinin hiçbiri yok",
           "teknik": "bir yıllık fiyat geçmişi yok"}


BANK_NOTE = ("Bankalar enflasyon muhasebesi yapmadığı için temel ölçülerde diğer BIST hisseleriyle değil kendi "
             "aralarında karşılaştırıldı.")
FINANCIAL_NOTE = ("Banka, sigorta ve diğer finans şirketlerinde Brüt kâr/varlık kullanılmadı: varlıklarının çoğu müşteri "
                  "parasıdır. Kalite puanları kalan ölçülerden hesaplandı.")
HEALTH_NOTE = ("Hastane, sağlık sigortası ve laboratuvar şirketlerinde Brüt kâr/varlık kullanılmadı: personel "
               "giderini maliyete yazmazlar, yüksek görünür.")

KEPT_BARS = 500  # puan son günün oranlarına ve 12 aylık getiriye bakar


class ScoreRequest(BaseModel):
    """Puanlama isteği."""
    universe: str = Field(min_length=1, max_length=80)


def _measures(frame: pd.DataFrame) -> dict[str, float]:
    """Hissenin son gündeki ölçüleri (`COLUMNS`)."""
    values = {}
    for name in COLUMNS:
        column = fundamentals_pit.COLUMN_PREFIX + name
        values[name] = float(frame[column].iloc[-1]) if column in frame else np.nan
    return {**values, "momentum": momentum_12_1(frame["close"])}


def register_score_routes(app: FastAPI, *, read_daily: Callable[[str], pd.DataFrame],
                          check_own_page: Callable[[Request], None],
                          prefetch: Callable[[list[str]], None] = lambda symbols: None) -> None:
    """Puanlama yolunu ekler. `read_daily` faktör testindekiyle aynı."""

    @app.post("/api/factor/score")
    def factor_score(request: Request, body: ScoreRequest) -> dict:  # async değil: veri indirme bekletmesin
        check_own_page(request)
        symbols = sorted(universe(body.universe).current)  # bugünkü üyeler
        if len(symbols) > MAX_SYMBOLS:
            raise HTTPException(400, f"Puanlama en fazla {MAX_SYMBOLS} sembolle yapılır ({len(symbols)}).")
        frames, missing, newest = load_current(symbols, read_daily, prefetch, last_bars=KEPT_BARS)
        catalog = load_symbols().set_index("symbol")
        values = pd.DataFrame({s: _measures(f) for s, f in frames.items()}).T.reindex(columns=COLUMNS)
        sectors = catalog["sector"].reindex(values.index)
        unfit = sectors.isin(NO_GROSS_SECTORS)
        values.loc[unfit, "brut_varlik"] = np.nan  # tabloda da boş görünsün
        groups = bank_groups(values.index)
        scores = score_table(values, sectors, values.index.to_series().isin(groups) if groups else None)
        for symbol, row in scores[scores["toplam"].isna()].iterrows():
            reasons = [text for group, text in REASONS.items() if np.isnan(row[group])]
            missing[symbol] = f"Puanlanamadı: {'; '.join(reasons)}."
        scores = scores.dropna(subset="toplam")
        if len(scores) < MIN_PEERS:
            raise HTTPException(400, f"Puanlanabilen {len(scores)} hisse var; karşılaştırma için en az {MIN_PEERS} gerekir.")
        rows = [{"symbol": symbol, "sector": sectors[symbol] if isinstance(sectors[symbol], str) else None,
                 **{key: round(float(row[key]), 1) for key in ("toplam", "temel", "teknik", "ucuzluk", "kalite")},
                 "sektor_ici": float(row["sektor_ici"]), "close": finite_or_none(frames[symbol]["close"].iloc[-1]),
                 "measures": [{"key": key, "title": SHORT[key], "group": group,
                               "value": finite_or_none(values.at[symbol, key])}
                              for key, (group, _) in METRICS.items()]}
                for symbol, row in scores.iterrows()]
        rows.sort(key=lambda row: (-row["toplam"], row["symbol"]))
        warnings = {s: list(f.attrs.get("veri_uyarilari", [])) for s, f in frames.items()}
        closes = pd.DataFrame({s: [f["close"].iloc[-1]] for s, f in frames.items()}, index=[newest], dtype=float)
        data = data_summary(warnings, frames.keys(), closes, scores[["toplam"]].T.set_axis([newest]))
        notes = [BANK_NOTE] if groups else []
        scored = sectors[scores.index]
        if scored.isin(FINANCIAL_SECTORS).any():
            notes.append(FINANCIAL_NOTE)
        if (scored == HEALTH_SERVICES).any():
            notes.append(HEALTH_NOTE)
        currencies = sorted(set(catalog["currency"].reindex(scores.index).dropna()))
        if len(currencies) > 1:
            notes.append(f"Listede farklı para birimleri var ({', '.join(currencies)}): 12 aylık getiriler kendi parasında "
                         "ölçüldü, enflasyonu yüksek ülkenin hissesi teknik puanda öne geçebilir.")
        for key in METRICS:  # ölçü listenin yarısından çoğunda yoksa puan kalanlara dayanır
            wanted = [s for s in scores.index if key != "brut_varlik" or not unfit[s]]
            empty = int(values.loc[wanted, key].isna().sum())
            if key not in LOSS_MARGIN and empty > len(wanted) / 2:
                notes.append(f"{SHORT[key]}: puanlanan {len(wanted)} hissenin {empty} tanesinde veri yok; grubun puanı "
                             "kalan ölçülerden hesaplandı.")
        return {"universe": body.universe, "day": newest.date().isoformat(), "closed": day_closed(frames, newest), "rows": rows,
                "max": {"toplam": 3 * GROUP_POINTS, "temel": 2 * GROUP_POINTS, "teknik": GROUP_POINTS},
                "missing": dict(sorted(missing.items())), "veri": data, "notes": notes + data_notes(data)}
