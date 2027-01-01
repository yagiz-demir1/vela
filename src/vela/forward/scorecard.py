"""İleri test karnesi (G-171): gerçek zamanlı kayıtların al-tut'a karşı sonucu, belirsizliğiyle birlikte.

Kaynaklar (hepsi sonradan değiştirilemeyen ileri kayıtlardır; geçmişe bakarak ayar yapılamaz):
- **Kağıt işlem takipleri** (`forward/paper.py`): kullanıcının kendi stratejileri, maliyet düşülmüş.
- **Sabit stratejiler** (`forward/journal.py`, G-053): GitHub'ın her gün kaydettiği beş klasik strateji, maliyetsiz.

Strateji satırının hesabı:
- Günlük fark = strateji getirisi − al-tut getirisi; aynı gün birden çok sembol varsa ortalaması (eşit ağırlık).
- Hüküm, günlük farkın ortalamasının güven aralığından: aralık 0'ın üstünde "iyi", altında "kötü", 0'ı içeriyorsa
  "belirsiz". `MIN_DAYS` iş gününden (≈3 ay) kısa kayıt hüküm almaz: "erken".
- Çok satır aynı anda değerlendirilince en az birinin şansla "iyi" çıkma ihtimali büyür; bu yüzden aralık hüküm alan
  satır sayısına göre genişler (Bonferroni: %95 yerine 1 − 0,05/K).
- Günler bağımsız sayılır (günlük getirilerde kayda değer otokorelasyon yok varsayımı); yıllık değer günlük × 252 (kriptoda 365).
- İsabet: pozisyonda geçen günlerde (önceki günün pozisyonu ≠ 0) kazandıran gün oranı, Wilson aralığıyla (çok
  sembolde örnek sayısı pozisyonlu gün sayısı: aynı günün hareketleri bağımsız değil).
- Gereken süre (G-1010, `evidence`): 3–6 ay beceriyi kanıtlamaz; iyi bir stratejinin %80 olasılıkla "iyi" çıkması
  yaklaşık 8 yıl ister, satır arttıkça uzar.
- Bilinen sınırlar: ilk günün giriş maliyeti toplam getiride var, günlük fark serisinde yok (ilk günün piyasa getirisi
  yok); kağıt takibi durdurulup açılırsa aradaki birkaç günlük hareket tek gün sayılır.
"""

from __future__ import annotations

import math
from pathlib import Path
from statistics import NormalDist
from typing import Any

import numpy as np
import pandas as pd

from vela.engine.market_rules import trade_cost_bps
from vela.forward import paper
from vela.forward.journal import final_rows
from vela.metrics import days_per_year, finite_or_none

MIN_DAYS = 63  # ≈ 3 ay iş günü: HEDEF.md Faz 6 "en az 3–6 ay"
GOAL_DAYS = 126  # ≈ 6 ay
ALPHA = 0.05
YEAR = 252
GOOD_RATIO = 1.0  # G-1010: "iyi strateji" = al-tut'a yıllık farkı, farkın yıllık oynaklığı kadar (bilgi oranı 1)
POWER = 0.8  # gereken süre: iyi stratejinin bu olasılıkla "iyi" hükmü aldığı kayıt uzunluğu

NOTES = [
    f"Hüküm için en az {MIN_DAYS} iş günü (≈3 ay) gerekir; daha kısa kayıtta getiriler şanstan ayırt edilemez.",
    "Fark: strateji − aynı sembolleri alıp tutmak. Aralık %95; aynı anda değerlendirilen satır arttıkça genişler "
    "(şans payı).",
    "İsabet: pozisyonda geçen günlerin kaçında kazandırdığı. Yarı yarıya civarı yazı turadan farksızdır.",
    "Kağıt işlemlerde maliyet düşülür; GitHub'daki sabit stratejilerde düşülmez.",
]


def wilson(hits: int, n: int, z: float = 1.959964) -> tuple[float, float]:
    """Oranın Wilson güven aralığı (varsayılan %95); örnek yoksa (0, 1)."""
    if n == 0:
        return (0.0, 1.0)
    p = hits / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return (max(0.0, centre - half), min(1.0, centre + half))


def _empty_line() -> dict[str, Any]:
    return {"days": 0, "symbols": 0, "first": None, "last": None, "strat_return": None, "bench_return": None,
            "excess_return": None, "excess_mean": None, "excess_se": None, "hit_days": 0, "hits": 0, "hit_dates": 0,
            "hit_rate": None, "hit_low": None, "hit_high": None}


def line_stats(daily: pd.DataFrame) -> dict[str, Any]:
    """Uzun biçimli günlük satırlardan (symbol, date, prev_position, price_return, strat_return) satır özeti.

    Her sembolün ilk satırı getirisiz başlangıçtır (sadece giriş maliyeti strateji getirisine girer).
    """
    if daily.empty:
        return _empty_line()
    daily = daily.sort_values(["symbol", "date"])
    first = daily.groupby("symbol", sort=False).cumcount() == 0
    strat, bench = [], []
    for _, group in daily.groupby("symbol", sort=False):
        strat.append(float(np.prod(1 + group["strat_return"].to_numpy(dtype=float)) - 1))
        bench.append(float(np.prod(1 + group["price_return"].to_numpy(dtype=float)[1:]) - 1))
    moves = daily[~first]
    result = _empty_line()
    result.update({"symbols": len(strat), "first": str(daily["date"].min()), "last": str(daily["date"].max()),
                   "strat_return": float(np.mean(strat)), "bench_return": float(np.mean(bench))})
    result["excess_return"] = result["strat_return"] - result["bench_return"]
    if moves.empty:
        return result
    excess = (moves["strat_return"] - moves["price_return"]).groupby(moves["date"]).mean()
    n = len(excess)
    result["days"] = n
    result["excess_mean"] = float(excess.mean())
    result["year"] = days_per_year(pd.DatetimeIndex(excess.index))  # G-1471: kripto her gün işlem görür
    result["excess_se"] = float(excess.std(ddof=1) / math.sqrt(n)) if n > 1 else None
    held = moves[moves["prev_position"] != 0]
    gain = held["gain"] if "gain" in held else held["prev_position"] * held["price_return"]
    hits = int((gain > 0).sum())
    result.update({"hit_days": len(held), "hits": hits})
    if len(held):
        # Aynı gün sembollerin hareketi birbirine bağlı (piyasa birlikte oynar): aralık sembol × gün sayısıyla değil,
        # pozisyonlu gün sayısıyla kurulur. Tek sembolde ikisi aynıdır; çok sembolde aralık daralmaz (temkinli).
        rate = hits / len(held)
        effective = int(held["date"].nunique())
        low, high = wilson(round(rate * effective), effective) if effective < len(held) else wilson(hits, len(held))
        result.update({"hit_rate": rate, "hit_low": low, "hit_high": high, "hit_dates": effective})
    return result


def _z(family: int) -> float:
    """Aynı anda `family` satır değerlendirilirken güven aralığının genişliği (Bonferroni)."""
    return NormalDist().inv_cdf(1 - ALPHA / (2 * max(1, family)))


def evidence(family: int) -> dict[str, Any]:
    """Sonucun kanıt sayılması için gereken süre (G-1010); `family`: birlikte değerlendirilen satır sayısı.

    Günlük farkın ortalaması, `judge`'ın aralığıyla: bilgi oranı r olan stratejinin t yılda "iyi" çıkma olasılığı
    Φ(r·√t − z). `needed_years`: bu olasılığın `POWER` olduğu süre; `chance_6m`: 6 ayda olasılık.
    """
    z = _z(family)
    normal = NormalDist()
    return {"good_ratio": GOOD_RATIO, "power": POWER, "family": max(1, family), "year_days": YEAR,
            "needed_years": ((z + normal.inv_cdf(POWER)) / GOOD_RATIO) ** 2,
            "chance_6m": normal.cdf(GOOD_RATIO * math.sqrt(GOAL_DAYS / YEAR) - z)}


def judge(line: dict[str, Any], family: int) -> dict[str, Any]:
    """Satıra hüküm ve yıllık fark aralığı ekler. `family`: aynı anda hüküm alan satır sayısı (Bonferroni)."""
    z = _z(family)
    mean, se = line.get("excess_mean"), line.get("excess_se")
    low = high = None
    year = line.get("year", YEAR)
    if mean is not None and se is not None:
        low, high = (mean - z * se) * year, (mean + z * se) * year
    days = line.get("days") or 0
    if days < MIN_DAYS or low is None:
        verdict = "erken"
    elif low > 0:
        verdict = "iyi"
    elif high < 0:
        verdict = "kötü"
    else:
        verdict = "belirsiz"
    return {**line, "verdict": verdict, "excess_annual": None if mean is None else mean * year,
            "excess_low": low, "excess_high": high, "progress_3m": min(1.0, days / MIN_DAYS),
            "progress_6m": min(1.0, days / GOAL_DAYS)}


# --- kaynaklar --------------------------------------------------------------------------------------------------


def _paper_daily(rows: pd.DataFrame, resumes: list[str] | tuple = ()) -> pd.DataFrame:
    """Kağıt günlüğünden uzun biçim: maliyet backtestle aynı (değişen pozisyon kadar)."""
    parts = []
    for symbol, group in rows.groupby("symbol", sort=False):
        positions, returns = paper.paper_series(group, resumes)
        previous = np.concatenate([[0.0], positions[:-1]])
        cost = trade_cost_bps(symbol) / 10_000
        strat = paper.row_growth(group, resumes, cost) - 1
        # G-1451: gün içi emirle çıkılan günde kazanç, çıkış fiyatına kadar olandır (maliyetsiz); günün gerisi pozisyonun değildi
        inside = np.array([bool(fills) for fills in paper.row_fills(group)])
        gain = np.where(inside, paper.row_growth(group, resumes, 0.0) - 1, previous * returns)
        parts.append(pd.DataFrame({"symbol": symbol, "date": group["date"].to_numpy(), "prev_position": previous,
                                   "price_return": returns, "strat_return": strat, "gain": gain}))
    return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(
        columns=["symbol", "date", "prev_position", "price_return", "strat_return"])


def paper_lines(trackings: list[dict[str, Any]], journal: pd.DataFrame) -> list[dict[str, Any]]:
    lines = []
    for tracking in trackings:
        rows = journal[journal["takip"] == tracking["id"]] if not journal.empty else journal
        line = line_stats(_paper_daily(rows, paper.resume_times(tracking))) if not rows.empty else _empty_line()
        lines.append({"kind": "kagit", "id": tracking["id"], "name": tracking["name"], "source": tracking["source"],
                      "active": bool(tracking.get("active")), **line})
    return lines


def journal_lines(path: Path) -> list[dict[str, Any]]:
    """GitHub günlüğünden strateji başına satır (`forward_equity` ile aynı getiri tabanı, maliyetsiz)."""
    from vela.web.forward_api import TITLES

    path = Path(path)
    if not path.is_file() or path.stat().st_size == 0:
        return []
    journal = final_rows(pd.read_csv(path, dtype={"params": str, "asof": str, "prev_date": str}))
    if journal.empty:
        return []
    for column in ("prev_date", "prev_close"):
        if column not in journal.columns:
            journal[column] = ""
    journal["prev_date"] = journal["prev_date"].fillna("").astype(str).str[:10]
    journal["date"] = journal["asof"].astype(str).str[:10]
    lines = []
    for strategy, group in journal.groupby("strategy", sort=False):
        parts = []
        for (ticker, _params), rows in group.groupby(["ticker", "params"], sort=False):
            rows = rows.sort_values("date")
            positions, returns = paper.paper_series(rows)
            previous = np.concatenate([[0.0], positions[:-1]])
            parts.append(pd.DataFrame({"symbol": f"{ticker}|{_params}", "date": rows["date"].to_numpy(),
                                       "prev_position": previous, "price_return": returns,
                                       "strat_return": paper.daily_growth(positions, returns, 0.0) - 1}))
        frame = pd.concat(parts, ignore_index=True)
        line = line_stats(frame)
        # Getiri ve al-tut `/api/forward` ile aynı: günlük ortalama sermaye eğrisinin son günü (son günü henüz
        # yazılmamış varlık son bilinen değeriyle sayılır; ekrandaki iki tablo aynı sayıyı gösterir).
        frame = frame.sort_values(["symbol", "date"])
        for column, key in (("strat_return", "strat_return"), ("price_return", "bench_return")):
            growth = frame[column].where(frame.groupby("symbol").cumcount() > 0, 0.0) + 1
            levels = frame.assign(level=growth.groupby(frame["symbol"]).cumprod())
            curve = levels.pivot_table(index="date", columns="symbol", values="level").sort_index().ffill().mean(axis=1)
            line[key] = float(curve.iloc[-1] - 1)
        line["excess_return"] = line["strat_return"] - line["bench_return"]
        lines.append({"kind": "sabit", "id": strategy, "name": TITLES.get(strategy, strategy), "source": "GitHub",
                      "active": True, **line})
    return lines


def scorecard(trackings: list[dict[str, Any]], paper_journal: pd.DataFrame, journal_path: Path) -> dict[str, Any]:
    """Bütün strateji satırları, hükümleriyle. Hüküm alan satır sayısı Bonferroni ailesidir."""
    lines = paper_lines(trackings, paper_journal) + journal_lines(journal_path)
    family = sum(1 for line in lines if line["days"] >= MIN_DAYS) or 1
    judged = [judge(line, family) for line in lines]
    clean = [{key: finite_or_none(value) if isinstance(value, float) else value for key, value in line.items()}
             for line in judged]
    return {"lines": clean, "family": family, "min_days": MIN_DAYS, "goal_days": GOAL_DAYS, "notes": NOTES,
            "evidence": evidence(family)}
