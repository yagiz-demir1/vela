"""Faktör portföy testi API'si (G-390, Yağız 11.12): bir listenin hisselerini finansal orana göre sırala, en iyi ve en
kötü N hisseyi eşit ağırlıkla tut, dönem başında yeniden dengele; listenin eşit ağırlıklısı ve piyasa endeksiyle karşılaştır.

`GET /api/factor/ratios`: sıralanabilecek oranlar (`fundamentals_pit.RATIOS`; yeni oran eklenince burada da görünür).
`POST /api/strategy/factor` `{"universe", "factor", "direction"?, "n", "every", "cost_bps", "assumptions"}`.

- Oranlar nokta-zamanlıdır (açıklanma gününden sonra; G-284). Sıralama günü dönemin ilk işlem günüdür; işlem o günün
  kapanışında ("ertesi gün" varsayımında bir gün sonra). Zarar eden şirketin F/K'sı, FD/FAVÖK'ü yoktur: sıralamaya girmez.
- Endeks listesinde eski üyeler de okunur ve her hisse sadece üye olduğu günlerde sıralanır (`membership.py`). Üyelik
  geçmişi olmayan dönem ya da endeks olmayan liste için hayatta kalma uyarısı döner (`survivorship`).
- Sadece geliştirme dönemi (final dönemi açılmaz); her test bir deneme sayılır (kaynak "ekran"). G-841: `start`/`end`
  (isteğe bağlı) testi bu aralığa keser; final sınırını geçen bitiş sınıra kırpılır ve not yazılır.
- G-840 (Yağız 19.12, iki bilgisayarda aynı ayarla farklı sonuç): cevapta `veri` (hisselerin finansal veri kaynağı,
  Yahoo'ya düşenler, veri paketi/anahtar durumu) ve fiyat ile oran tablolarının kısa imzası döner. İki bilgisayarda
  imzalar aynıysa sonuç da aynıdır; değilse farkın nedeni kaynak satırında görünür.
- G-850 (Yağız 19.12, "güncel olana göre sonuç, geriye dönük olmasın"): `POST /api/factor/current`
  `{"universe", "factor", "direction"?, "n"}` listenin bugünkü üyelerini her hissenin son günündeki (bilinen son
  bilançoyla) orana göre sıralar. Test değildir: deneme sayılmaz, portföy hesabı yoktur. Son verisi listenin en
  yeni gününden `STALE_DAYS` günden eski olan hisse (ör. borsadan çıkmış) ve oranı olmayan hisse sıralanmaz.
- G-952: listede hem banka hem başka BIST hissesi varsa bankalar kendi aralarında sıralanır (`bank_groups`). Bankalar
  enflasyon muhasebesi yapmaz, diğer şirketlerin çoğu yapar: kârları, özkaynakları ve büyümeleri aynı ölçüde değildir.
- G-948: portföy testinde oran yerine 69 puan da seçilebilir (`SCORES`: toplam, temel, teknik; `engine/score.py`).
  Puan her dengeleme gününde o gün üye olan hisseler arasında yeniden hesaplanır; test en erken 2011'de başlar.
- Maliyet (sabit, piyasaya göre, hacme göre), ölçüm para birimi ve nakit faizi varsayımları portföy hesabındaki
  yardımcılarla; açığa satış, ödünç ve tavan/taban kuralı yok (sadece alım, ayda bir işlem).
"""

import hashlib
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime
from typing import Callable, Literal

import numpy as np
import pandas as pd
from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel, Field

import vela.data.fundamentals_pit as fundamentals_pit
from vela import site_mode
from vela.data import market_close, membership
from vela.data.history import shared_history
from vela.data.symbols import load_symbols
from vela.data.turn import taking_turns
from vela.engine.factor import (binomial_chance, equal_targets, ranked, rebalance_days, run_rebalanced, selections,
                                yearly_edge)
from vela.engine.mixed_cash import earned, with_slots
from vela.engine.portfolio import align_closes, equal_weight
from vela.engine.score import measures_on, score_history
from vela.metrics import finite_or_none
from vela.research.chance import screen_chance
from vela.research.evaluate import weekly_points
from vela.results.db import log_screen_trials, screen_trials
from vela.web.assumptions import Assumptions, cost_note, measured, native_currency, portfolio_cost
from vela.web.benchmarks import list_index, market_index
from vela.web.portfolio_measure import measured_frame, period_cash, period_inflation, portfolio_currencies, summary_metrics
from vela.web.real_returns import real_return
from vela.web.universe import load_development, read_frame, survivorship_text, universe

MAX_SYMBOLS = 700  # S&P 500 ve eski üyeleri sığsın
MAX_N = 100  # S&P 500'ün beşte biri
READ_WORKERS = 8  # finansal tablolar sembol başına ayrı istek: aynı anda beklenir (hesap sırayla, `data/turn.py`)
LOWER_IS_BETTER = {"fk", "pddd", "fd_favok", "borc_ozk"}  # ucuzluk ve borç: küçük olan iyi sayılır
LOSS_EMPTY = {"fk", "fd_favok"}  # zarar (ya da negatif FAVÖK) varken oran yok
FEW_PERIODS = 24
PER_YEAR = {"ay": 12, "ceyrek": 4, "yil": 1}
SCORES = {"puan_toplam": "69 puan: toplam", "puan_temel": "69 puan: temel (46)", "puan_teknik": "69 puan: teknik (23)"}
# Puan testi 2011'den başlar: SEC'te 2009-2010 dönemlerinin %22-55'i ancak sonraki yılın raporuyla görünür (G-943 ölçümü),
# BIST'te çeyreklik tablolar 2010'da başlar. Getiriye bakılmadan seçildi.
SCORE_START = pd.Timestamp("2011-01-01")
STALE_DAYS = 10  # G-850: son verisi bundan eski hisse güncel sıralamaya girmez


BANK = "Banka"  # sembol listesindeki sektör adı
BANK_NOTE = ("Bankalar enflasyon muhasebesi yapmadığı için kendi aralarında sıralandı ({banks} banka, {others} diğer hisse); "
             "iki grup yüzdelik yerle birleştirildi.")


def bist_banks(symbols) -> set[str]:
    catalog = load_symbols()
    banks = catalog[(catalog["sector"] == BANK) & catalog["symbol"].str.upper().str.endswith(".IS")]
    return set(banks["symbol"]) & set(symbols)


def bank_groups(symbols) -> dict[str, str] | None:
    """BIST bankaları → "Banka"; iki tarafta da en az iki hisse yoksa None (ayrı sıra kurulamaz)."""
    banks = bist_banks(symbols)
    others = [s for s in symbols if s.upper().endswith(".IS") and s not in banks]
    return dict.fromkeys(sorted(banks), BANK) if min(len(banks), len(others)) >= 2 else None


def bank_note(groups: dict[str, str] | None, symbols) -> list[str]:
    symbols = set(symbols)
    banks = len(symbols & set(groups or {}))
    return [BANK_NOTE.format(banks=banks, others=len(symbols) - banks)] if banks and banks < len(symbols) else []


def _score_values(part: str, history: dict[str, pd.DataFrame], members: pd.DataFrame, notes: list[str]) -> pd.DataFrame:
    """Sıralama günlerinin 69 puanı (G-948). `history`: aralığa kesilmemiş geliştirme verisi (momentum bir yıl geriye bakar)."""
    measures = {s: measures_on(history[s], members.index, fundamentals_pit.COLUMN_PREFIX) for s in members.columns}
    catalog = load_symbols().set_index("symbol")
    groups = bank_groups(members.columns)
    if groups:
        notes.append("Bankalar enflasyon muhasebesi yapmadığı için temel ölçülerde kendi aralarında puanlandı.")
    apart = pd.Series(members.columns.isin(groups), index=members.columns) if groups else None
    notes.append("Puan her dengeleme gününde o gün listede olan hisseler arasında, o gün bilinen bilançolarla yeniden "
                 "hesaplandı. Sektörler bugünkü sınıflamadır.")
    return score_history(measures, members, catalog["sector"].reindex(members.columns), apart)[part]


def _ratio_values(column: str, development: dict[str, pd.DataFrame], members: pd.DataFrame) -> pd.DataFrame:
    """Sıralama günlerinde bilinen oran: son işlem gününün değeri (o gün boşsa boş kalır: zarar eden şirketin eski
    F/K'sı taşınmaz)."""
    values = pd.DataFrame(index=members.index, columns=members.columns, dtype=float)
    for symbol in members.columns:
        if column in development[symbol]:
            series = development[symbol][column].astype(float)
            values[symbol] = series.sort_index().reindex(members.index, method="ffill").to_numpy()
    return values


def _compare_periods(runs: dict[str, pd.DataFrame], edges: list, every: str) -> dict:
    """En iyi N, dönemlerin kaçında listenin eşit ağırlıklısını geçti (şans testi: yazı-tura) ve yıllık fark (`edge`).

    Yıllık farka sondaki yarım dönem girmez (son dengelemeden verinin sonuna). Dönem getirisi: bir dengelemenin sonrasından sonraki dengelemenin maliyetinden öncesine; kazanma sayısında eşit sonuç
    (iki portföy aynıysa) sayılmaz. Yıllık fark maliyet dahildir: dengeleme sonrası sermayeler karşılaştırılır."""
    wins = total = ties = 0
    differences = []
    for a, b in zip(edges[:-1], edges[1:]):
        if b <= a:
            continue
        best = runs["best"]["before_trade"][b] / runs["best"]["equity"][a]
        plain = runs["all"]["before_trade"][b] / runs["all"]["equity"][a]
        if b != edges[-1]:
            differences.append(np.log(runs["best"]["equity"][b] / runs["best"]["equity"][a])
                               - np.log(runs["all"]["equity"][b] / runs["all"]["equity"][a]))
        if np.isclose(best, plain, rtol=0, atol=1e-12):
            ties += 1
            continue
        total += 1
        wins += int(best > plain)
    return {"count": total, "best_wins": wins, "ties": ties, "chance": binomial_chance(wins, total),
            "edge": yearly_edge(differences, PER_YEAR[every])}


def _bank_aware_selections(values: pd.DataFrame, members: pd.DataFrame, n: int, lower_better: bool,
                           notes: list[str]) -> pd.DataFrame:
    """Portföy testinin seçimleri: karışık BIST listesinde bankalar ayrı sıralanır ve `notes`a not eklenir."""
    groups = bank_groups(values.columns)
    notes += bank_note(groups, values.columns)
    return selections(values, members, n, lower_better, groups)


class FactorCurrent(BaseModel):
    """Güncel sıralama isteği (G-850)."""
    universe: str = Field(min_length=1, max_length=80)
    factor: str = Field(min_length=1, max_length=40)
    direction: Literal["dusuk", "yuksek"] | None = None
    n: int = Field(default=10, ge=1, le=MAX_N)


class FactorTest(BaseModel):
    """Faktör portföy testi isteği."""
    universe: str = Field(min_length=1, max_length=80)
    factor: str = Field(min_length=1, max_length=40)
    direction: Literal["dusuk", "yuksek"] | None = None  # boşsa oranın varsayılanı
    n: int = Field(default=10, ge=1, le=MAX_N)
    every: Literal["ay", "ceyrek", "yil"] = "ay"
    cost_bps: float = Field(default=10.0, ge=0, le=500)
    assumptions: Assumptions = Assumptions()
    start: date | None = None  # G-841: boşsa verinin başı
    end: date | None = None  # G-841: boşsa final sınırından önceki son gün


def _cut_to_range(development: dict[str, pd.DataFrame], start: date | None, end: date | None,
                  boundary: pd.Timestamp) -> tuple[dict[str, pd.DataFrame], str | None]:
    """G-841: geliştirme verisini seçilen aralığa keser. Bitiş final sınırını geçerse sınıra kırpılır (not döner)."""
    if start is not None and end is not None and start >= end:
        raise HTTPException(400, "Başlangıç tarihi bitişten önce olmalı.")
    note = None
    if end is not None and pd.Timestamp(end) >= boundary:
        note = (f"Bitiş final dönemi sınırına kırpıldı: test en geç {_day(boundary - pd.Timedelta(days=1))} gününde "
                "biter; final dönemi bu testte açılmaz.")
    if start is None and end is None:
        return development, note
    low = pd.Timestamp(start) if start is not None else None
    high = pd.Timestamp(end) if end is not None else None
    cut = {symbol: frame.loc[low:high] for symbol, frame in development.items()}
    cut = {symbol: frame for symbol, frame in cut.items() if not frame.empty}
    if not cut:
        raise HTTPException(400, f"Seçilen aralıkta geliştirme döneminde veri yok (final dönemi {_day(boundary)} "
                                 "gününde başlar).")
    return cut, note


SOURCE_NOTE = re.compile(r"^Finansal veri \((?P<source>.+)\): \d{4}-\d{2}-\d{2} gününden")
MISSING_NOTE = "için finansal veri bulunamadı"


def _signature(frame: pd.DataFrame) -> str:
    """Tablonun kısa imzası (8 harf): aynı semboller, günler ve değerler (6 basamak) → aynı imza, her bilgisayarda."""
    frame = frame.reindex(columns=sorted(frame.columns)).astype(float).round(6)
    hashed = pd.util.hash_pandas_object(frame.T.reset_index(drop=True).T, index=True).to_numpy()
    names = "|".join(frame.columns).encode("utf-8")
    return hashlib.sha256(names + hashed.tobytes()).hexdigest()[:8]


def data_summary(warnings: dict[str, list[str]], symbols, closes: pd.DataFrame, values: pd.DataFrame) -> dict:
    """Testin hangi veriyle yapıldığı (G-840): finansal kaynak sayıları, Yahoo'ya düşen ve finansalı olmayan hisseler,
    veri paketi durumu ve imzalar."""
    from vela.data import pack_sync

    sources: dict[str, int] = {}
    yahoo, missing = [], []
    for symbol in sorted(symbols):
        notes = warnings.get(symbol, [])
        found = next((m.group("source") for m in map(SOURCE_NOTE.match, notes) if m), None)
        if found is None:
            if any(MISSING_NOTE in note for note in notes):
                missing.append(symbol)
            continue
        sources[found] = sources.get(found, 0) + 1
        if found.startswith("Yahoo"):  # Yahoo yaklaşık son 4 yılı verir (uzun kaynak: İş Yatırım, SEC)
            yahoo.append(symbol)
    try:
        status = pack_sync.status()
    except Exception:  # noqa: BLE001 (bozuk paket dosyası: durum bilinmiyor)
        status = {}
    return {"finansal": dict(sorted(sources.items())), "yahoo": yahoo, "eksik": missing,
            "paket": {"anahtar": bool(status.get("anahtar")), "tarih": status.get("tarih")},
            "imza": {"fiyat": _signature(closes), "finansal": _signature(values)}}


def data_notes(data: dict) -> list[str]:
    notes = []
    if not data["paket"]["anahtar"] and site_mode.address() is not None:
        notes.append("Veri paketi sunucuda okunamıyor; canlı kaynaklar kullanıldı, sonuç farklı olabilir. Programı "
                     "yöneten kişiye haber ver.")
    elif not data["paket"]["anahtar"]:
        notes.append("Bilgisayar veri paketine bağlı değil (giriş ya da onay yok); canlı kaynaklar kullanıldı, "
                     "sonuç paketliden farklı olabilir.")
    if data["yahoo"]:
        shown = ", ".join(data["yahoo"][:10]) + (" …" if len(data["yahoo"]) > 10 else "")
        notes.append(f"{len(data['yahoo'])} hissenin finansalları Yahoo'dan geldi (yaklaşık son 4 yıl; öncesinde "
                     f"sıralamaya girmedi): {shown}.")
    sources = ", ".join(f"{name}: {count}" for name, count in data["finansal"].items()) or "–"
    notes.append(f"Finansal veri kaynağı: {sources}.")
    notes.append(f"Veri imzası: fiyat {data['imza']['fiyat']}, finansal {data['imza']['finansal']}. İki bilgisayarda "
                 "aynı ayarla imzalar aynıysa sonuç da aynıdır.")
    return notes


def _day(value) -> str:
    return pd.Timestamp(value).date().isoformat()


def load_current(symbols: list[str], read_daily: Callable[[str], pd.DataFrame], prefetch: Callable[[list[str]], None],
                 last_bars: int | None = None) -> tuple[dict[str, pd.DataFrame], dict[str, str], pd.Timestamp]:
    """Bugünkü sıralamalar için (veri, sıralanmayan → neden, listenin en yeni günü); mumlar `fin_*` sütunlarıyla gelir.
    Okunamayan ve son verisi `STALE_DAYS` günden eski hisse veriye girmez. Hiçbiri okunamazsa 502.
    `last_bars`: oranlar bütün geçmişle hesaplanır, bellekte yalnız son bu kadar mum kalır (G-2328: 500 hissenin 40 yıllık
    geçmişi birlikte ~1 GB tutuyordu)."""
    def read(symbol: str) -> pd.DataFrame:
        frame = fundamentals_pit.run_with(True, read_daily, symbol)
        return frame if last_bars is None else frame.tail(last_bars).copy()

    prefetch(symbols)
    with ThreadPoolExecutor(max_workers=READ_WORKERS) as pool:
        results = list(pool.map(taking_turns(lambda s: read_frame(read, s)), symbols))  # G-1082: hesap sırayla, kaynak beklemesi birlikte
    frames = {s: f for s, (f, reason) in zip(symbols, results) if not reason}
    missing = {s: reason for s, (f, reason) in zip(symbols, results) if reason}
    if not frames:
        raise HTTPException(502, "Hiçbir sembolün verisi yüklenemedi.")
    newest = max(f.index[-1] for f in frames.values())
    for symbol in [s for s, f in frames.items() if (newest - f.index[-1]).days > STALE_DAYS]:
        missing[symbol] = f"Son verisi {_day(frames.pop(symbol).index[-1])} tarihinde: güncel değil."
    return frames, missing, newest


def day_closed(frames: dict[str, pd.DataFrame], newest: pd.Timestamp, now: datetime | None = None) -> bool:
    """Listenin en yeni gününün kapanışı kesinleşti mi; seans sürerken gelen son fiyat kapanış değildir (G-2114)."""
    now = now or datetime.now(UTC)
    return all(market_close.is_final(symbol, newest, now) for symbol, frame in frames.items() if frame.index[-1] == newest)


def register_factor_routes(app: FastAPI, *, read_daily: Callable[[str], pd.DataFrame], results_db: str,
                           check_own_page: Callable[[Request], None],
                           prefetch: Callable[[list[str]], None] = lambda symbols: None,
                           last_period: Callable[[str, date], str | None] = lambda symbol, day: None,
                           ratio_inputs: Callable[[str, pd.DataFrame, str], list[dict]] = lambda s, f, r: []) -> None:
    """Faktör testi yollarını ekler. read_daily(sembol): günlük mumlar (finansal veri istenmişse `fin_*` sütunlarıyla)."""

    @app.get("/api/factor/ratios")
    def factor_ratios() -> list[dict]:
        ratios = [{"key": key, "title": title, "unit": unit, "lower_better": key in LOWER_IS_BETTER}
                  for key, (title, unit) in fundamentals_pit.RATIOS.items()]
        # `only_test`: bugünkü puanın kendi sekmesi var, tek oranlı sıralamada seçilemez
        return ratios + [{"key": key, "title": title, "unit": "", "lower_better": False, "only_test": True}
                         for key, title in SCORES.items()]

    @app.post("/api/factor/current")
    def factor_current(request: Request, body: FactorCurrent) -> dict:  # async değil: veri indirme bekletmesin
        check_own_page(request)
        if body.factor not in fundamentals_pit.RATIOS:
            raise HTTPException(400, f"Bilinmeyen finansal oran: {body.factor}")
        column = fundamentals_pit.COLUMN_PREFIX + body.factor
        direction = body.direction or ("dusuk" if body.factor in LOWER_IS_BETTER else "yuksek")
        symbols = sorted(universe(body.universe).current)  # bugünkü üyeler
        if len(symbols) > MAX_SYMBOLS:
            raise HTTPException(400, f"Güncel sıralama en fazla {MAX_SYMBOLS} sembolle yapılır ({len(symbols)}).")
        frames, missing, newest = load_current(symbols, read_daily, prefetch)
        titles = load_symbols().set_index("symbol")["name"]
        rows, warnings = [], {}
        for symbol, frame in frames.items():
            warnings[symbol] = list(frame.attrs.get("veri_uyarilari", []))
            last = frame.index[-1]
            value = frame[column].iloc[-1] if column in frame else np.nan
            if not np.isfinite(value):
                missing[symbol] = fundamentals_pit.why_missing(symbol, frame, body.factor)
                continue
            rows.append({"symbol": symbol, "name": str(titles.get(symbol, symbol)), "value": float(value), "day": _day(last),
                         "close": finite_or_none(frame["close"].iloc[-1]),
                         "period": last_period(symbol, last.date()),  # oranın dayandığı son bilanço dönemi
                         "inputs": ratio_inputs(symbol, frame, body.factor)})  # G-871: oranın girdileri
        lower_better = direction == "dusuk"
        ratio = pd.Series({row["symbol"]: row["value"] for row in rows}, dtype=float)
        groups = bank_groups(ratio.index)
        names = ranked(ratio, lower_better, groups)
        by_symbol = {row["symbol"]: row for row in rows}
        rows = [{**by_symbol[name], "rank": rank, "group": (groups or {}).get(name)} for rank, name in enumerate(names, 1)]
        values = pd.DataFrame({row["symbol"]: [row["value"]] for row in rows}, index=[newest])
        closes = pd.DataFrame({row["symbol"]: [row["close"]] for row in rows}, index=[newest], dtype=float)
        data = data_summary(warnings, frames.keys(), closes, values)
        return {"factor": body.factor, "title": fundamentals_pit.RATIOS[body.factor][0],
                "unit": fundamentals_pit.RATIOS[body.factor][1], "direction": direction, "n": body.n,
                "universe": body.universe, "day": _day(newest), "closed": day_closed(frames, newest), "rows": rows,
                "best": names[:body.n], "worst": ranked(ratio, not lower_better, groups)[:body.n] if groups else names[::-1][:body.n],
                "missing": dict(sorted(missing.items())), "veri": data, "notes": bank_note(groups, names) + data_notes(data)}

    @app.post("/api/strategy/factor")
    def strategy_factor(request: Request, body: FactorTest) -> dict:  # async değil: test sunucuyu bekletmesin
        check_own_page(request)
        if body.factor not in fundamentals_pit.RATIOS and body.factor not in SCORES:
            raise HTTPException(400, f"Bilinmeyen finansal oran: {body.factor}")
        column = fundamentals_pit.COLUMN_PREFIX + body.factor
        direction = body.direction or ("dusuk" if body.factor in LOWER_IS_BETTER else "yuksek")
        lower_better = direction == "dusuk"

        # 1) Semboller: endeks listesinde eski üyeler de (toplu test ve karmadaki gibi).
        members = universe(body.universe)
        symbols, current, index, events = members.symbols, members.current, members.index, members.events
        if len(symbols) > MAX_SYMBOLS:
            raise HTTPException(400, f"Faktör testi en fazla {MAX_SYMBOLS} sembolle yapılır ({len(symbols)}).")

        # 2) Veri: fiyatlar ve nokta-zamanlı finansal oranlar, aynı anda; sadece geliştirme dönemi.
        loaded = load_development(lambda symbol: fundamentals_pit.run_with(True, read_daily, symbol), symbols, prefetch,
                                  "Hiçbir sembolün verisi yüklenemedi.", workers=READ_WORKERS,
                                  currency=body.assumptions.currency)
        development, range_note = _cut_to_range(shared_history(
            loaded.development, native_currency(loaded.frames, body.assumptions.currency)), body.start, body.end, loaded.boundary)

        # 3) Ölçüm para birimindeki kapanışlar.
        notes: list[str] = [range_note] if range_note else []
        errors: dict[str, str] = {}
        measured_frames: dict[str, pd.DataFrame] = {}
        for symbol, frame in development.items():
            try:
                measured_frames[symbol] = measured_frame(frame, symbol, body.assumptions, read_daily)
            except ValueError as exc:
                errors[symbol] = str(exc)
        if not measured_frames:
            raise HTTPException(400, "Hiçbir sembol seçilen para biriminde ölçülemedi.")
        closes = align_closes(measured_frames)

        # 4) Sıralama günleri, o gün üye ve hayatta olanlar, o gün bilinen oranlar.
        days = rebalance_days(closes.index, body.every)
        if body.factor in SCORES and days[0] < SCORE_START:
            days = days[days >= SCORE_START]
            notes.append("Puan testi 2011'den önce başlamaz: daha eski bilançolar eksik ya da geç görünüyor.")
        if body.assumptions.execution == "next_open":  # işlem bir gün sonra (portföy hesabı kapanışla çalışır)
            position = closes.index.get_indexer(days) + 1
            keep = position < len(closes.index)
            days, trade_days = days[keep], closes.index[position[keep]]
            notes.append("İşlemler sıralama gününden bir gün sonraki kapanışta varsayıldı.")
        else:
            trade_days = days
        # Sıralama günü verisi başlamış, işlem günü verisi bitmemiş olmalı (borsadan çıktıktan sonra alınmaz).
        alive = pd.DataFrame({s: (days >= f.index[0]) & (trade_days <= f.index[-1])
                              for s, f in measured_frames.items()}, index=days)[closes.columns]
        if index:
            records = membership.records_of(events, index)  # tablo bir kez süzülür (G-1086)
            members = pd.DataFrame({s: membership.member_mask(index, s, days, current=s in current,
                                                              records=records).to_numpy() for s in closes.columns},
                                   index=days)
        else:
            members = pd.DataFrame(True, index=days, columns=closes.columns)
        members &= alive
        if body.factor in SCORES:
            values = _score_values(body.factor.removeprefix("puan_"), loaded.development, members, notes)
            picks = selections(values, members, body.n, lower_better)  # bankalar puanın içinde ayrıldı
            enough = (picks["eligible"] >= body.n) & (picks["eligible"] >= picks["members"] / 2)
        else:
            values = _ratio_values(column, development, members)
            picks = _bank_aware_selections(values, members, body.n, lower_better, notes)
            enough = picks["eligible"] >= body.n
        no_ratio = sorted(values.columns[values.isna().all() & members.any()])  # sıralama gününde hiç üye olmayan sayılmaz
        ready = picks.index[enough]
        if ready.empty:
            most = int(picks["eligible"].max()) if len(picks) else 0
            raise HTTPException(400, f"Hiçbir dengeleme gününde {body.n} hissenin oranı yok (en çok {most}). "
                                     "N'yi küçült ya da finansal verisi olan bir liste seç.")
        trade_days = trade_days[days.get_loc(ready[0]):]
        picks = picks.loc[ready[0]:]
        if len(picks) < 2:
            raise HTTPException(400, "En az iki dengeleme günü gerekiyor: dönem çok kısa.")
        start = trade_days[0]
        window = closes.loc[start:]
        everyone = {day: [s for s in members.columns if members.at[rank, s] and not np.isnan(window.at[day, s])]
                    for rank, day in zip(picks.index, trade_days)}
        targets = {
            "best": equal_targets(dict(zip(trade_days, picks["best"])), window.columns),
            "worst": equal_targets(dict(zip(trade_days, picks["worst"])), window.columns),
            "all": equal_targets(everyone, window.columns),
        }

        # 5) Maliyet, nakit, hesap.
        costs = portfolio_cost(list(window.columns), body.cost_bps, body.assumptions, read_daily,
                               {s: development[s] for s in window.columns})
        cash_returns, risk_free, cash_notes, cash_frames = period_cash(measured_frames, window.index, body.assumptions,
                                                                       read_daily)
        notes += cash_notes
        slots = equal_weight(window)
        cash_returns, risk_free = earned(with_slots(cash_returns, slots)), earned(with_slots(risk_free, slots))
        sharpe_base = risk_free if risk_free is not None else cash_returns
        runs = {key: run_rebalanced(window, weights, cost_bps=costs, cash_returns=cash_returns)
                for key, weights in targets.items()}
        parts = {}
        for key, result in runs.items():
            turnover = result.attrs["turnover"][1:]  # ilk alım ciro sayılmaz
            parts[key] = {"metrics": summary_metrics(result["equity"], sharpe_base),
                          "turnover": float(np.mean(turnover)) / 2 if turnover else 0.0,  # tek yön, dengeleme başına
                          "curve": weekly_points(result["equity"])}
        bench = _index_curve(window, measured_frames, body.assumptions, read_daily, sharpe_base, notes, body.universe)
        if bench is not None:
            parts["index"] = bench

        # 6) Dönem dönem: en iyi N eşit ağırlıklıyı geçti mi.
        periods = _compare_periods(runs, list(trade_days) + [window.index[-1]], body.every)
        total, ties = periods["count"], periods["ties"]

        # 7) Notlar ve uyarılar.
        survivorship = survivorship_text(index, start, events, closes.columns, current) if index else (
            f"{body.universe} bir endeks listesi değil: üyelik geçmişi yok, bütün dönemde bugünkü liste kullanıldı. "
            "Sonradan eklenen başarılı şirketler baştan beri listede olduğu için sonuç yukarı sapabilir "
            "(hayatta kalma yanılgısı).")
        coverage = [int(count) for count in picks["eligible"]]
        notes.append(f"Finansal veri {_day(start)} gününden itibaren yeterli ({body.n} hisse); test bu günde başladı. "
                     f"Sıralanan hisse sayısı dengeleme başına {min(coverage)}–{max(coverage)}.")
        if no_ratio:
            notes.append(f"{len(no_ratio)} hissede bu oran hiç yok (finansal veri bulunamadı ya da hisse değil); "
                         "sıralamaya girmedi.")
        if body.factor in LOSS_EMPTY:
            notes.append("Zarar eden (ya da FAVÖK'ü negatif) şirketlerin bu oranı yok: o dönemde sıralamaya girmedi.")
        if any(count < 2 * body.n for count in coverage):
            notes.append(f"Bazı dengelemelerde hisse sayısı 2×{body.n}'den az: en iyi ve en kötü listeler kesişti.")
        if ties:
            notes.append(f"{ties} dönemde en iyi {body.n} ile listenin eşit ağırlıklısı aynı sonucu verdi (aynı hisseler); "
                         "kazanma sayısına katılmadı.")
        if total < FEW_PERIODS:
            notes.append(f"Sadece {total} dönem var: farkın şans olup olmadığını söylemek için az (en az {FEW_PERIODS} "
                         "önerilir). Finansal geçmiş çoğu hissede 4–5 yıl.")
        if (text := cost_note(list(window.columns), body.assumptions, costs if isinstance(costs, dict) else None)):
            notes.append(text)
        if body.assumptions.currency != "local":
            notes.append(f"Sonuçlar {body.assumptions.currency} bazında; oranlar yerel tablolardan.")
        notes.append("Pozisyonlar dengelemeler arasında kendi fiyatıyla büyür; çıkan hisse sonraki dengelemede "
                     "satılır. Açığa satış ve tavan/taban yok.")
        real_info, real_note = period_inflation(window.index, cash_frames or measured_frames, body.assumptions)
        inflation = real_info["inflation"] if real_info else None
        for part in parts.values():
            part["metrics"]["real_total_return"] = real_return(part["metrics"]["total_return"], inflation)
        if real_info is None:
            notes.append(real_note)

        data = data_summary(loaded.warnings, closes.columns, window, values.loc[picks.index])
        notes += data_notes(data)

        first_day, last_day = _day(window.index[0]), _day(window.index[-1])
        notes += log_screen_trials(results_db, [{
            "ticker": body.universe, "strategy": f"faktor:{body.factor}",
            "params": {"yon": direction, "n": body.n, "siklik": body.every},
            "start": first_day, "end": last_day, "period": "gelistirme", "source": "ekran"}])
        chance = screen_chance(results_db, {**body.model_dump(), "direction": direction, "symbols": sorted(symbols)}, parts["best"]["curve"],
                               parts["all"]["curve"], cash_returns)  # G-960
        last = picks.index[-1]
        latest_names = sorted(set(picks.at[last, "best"]) | set(picks.at[last, "worst"]))
        history = [{"day": _day(day), "best": row["best"], "worst": row["worst"], "eligible": int(row["eligible"])}
                   for day, row in picks.iterrows()]
        return {
            **parts,
            "factor": body.factor, "title": SCORES.get(body.factor) or fundamentals_pit.RATIOS[body.factor][0], "direction": direction,
            "n": body.n, "every": body.every, "universe": body.universe,
            "symbols": len(closes.columns), "rebalances": len(picks), "periods": periods,
            "latest": {"day": _day(last), "best": picks.at[last, "best"], "worst": picks.at[last, "worst"],
                       "values": {s: finite_or_none(values.at[last, s]) for s in latest_names}},
            "history": history,
            "survivorship": survivorship,
            "period": "gelistirme", "cutoff": _day(loaded.boundary), "start": first_day, "end": last_day,
            "range": {"start": body.start and body.start.isoformat(), "end": body.end and body.end.isoformat()},
            "cost_bps": body.cost_bps, "assumptions": body.assumptions.model_dump(),
            "notes": notes, "errors": errors, "failed": loaded.failed, "veri": data,
            "chance": chance,
            "trials": screen_trials(results_db, "gelistirme"),
        }


def _index_curve(window: pd.DataFrame, measured_frames: dict, assumptions: Assumptions,
                 read_daily: Callable[[str], pd.DataFrame], sharpe_base, notes: list[str],
                 universe_name: str = "") -> dict | None:
    """Listenin endeksi, yoksa piyasasının ana endeksi (al-tut, maliyetsiz), aynı günlerde ve aynı ölçüm parasında."""
    sample = portfolio_currencies(measured_frames, assumptions)[2]
    # Listenin kendi endeksi okunamaz ya da geç başlarsa piyasanın ana endeksine dönülür (G-1170 öncesindeki kıyas).
    candidates = list(dict.fromkeys(s for s in (list_index(universe_name, sample), market_index(sample)) if s))
    close, symbol, failed = None, None, []
    for symbol in candidates:
        try:
            frame = read_daily(symbol)
            frame = frame[frame.index <= window.index[-1]]
            series = measured(frame, symbol, assumptions, read_daily).close
        except Exception as exc:
            failed.append(f"Endeks ({symbol}) karşılaştırması yapılamadı: {getattr(exc, 'detail', None) or exc}")
            continue
        series = series.reindex(series.index.union(window.index)).ffill().reindex(window.index)
        if series.isna().iloc[0]:
            failed.append(f"Endeks ({symbol}) verisi test başlangıcını kapsamıyor; karşılaştırılmadı.")
            continue
        close = series
        break
    notes.extend(failed)
    if close is None:
        return None
    if failed:
        notes.append(f"Karşılaştırma {symbol} ile yapıldı.")
    equity = close / close.iloc[0]
    return {"symbol": symbol, "metrics": summary_metrics(equity, sharpe_base), "curve": weekly_points(equity)}
