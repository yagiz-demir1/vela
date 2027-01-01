"""Nokta-zamanlı finansal veri: her dönem sadece açıklandığı günden sonra görünür (G-284).

Strateji formülünde `fk() < 10` gibi kurallar için. Finansallar sekmesi (`fundamentals.py`) bugünkü tabloyu gösterir;
bu modül her dönem için "bu rakamlar hangi günden itibaren biliniyordu" tarihini de saklar ve her güne sadece o gün
bilinen dönemlerden hesaplanmış oranları yazar (geleceğe bakmaz).

Açıklanma günü (`available`, o günden itibaren kullanılır):
- BIST (`.IS`): yasal son gün (SPK II-14.1, konsolide: çeyrek 40, 6 ay 50 (sınırlı denetim), yıl 70 gün) + tatil payı
  + 1 gün. Bilinen ek süreler `BIST_EXTENSIONS`'ta. Şirket daha erken açıklamış olabilir: tarih geç tarafta kalır.
- Diğerleri: Yahoo'nun bilanço açıklama günlerinden (dönem sonundan sonraki ilk açıklama, en çok 120 gün içinde)
  + 1 gün (açıklama kapanıştan sonra olabilir). Açıklama günü yoksa tahmini: çeyrek 90, yıl 120 gün.

Günlük oranlar (`on_bars`): TTM (son 4 çeyreğin toplamı ya da son yıl, hangisi daha yeniyse), bilanço kalemleri son
dönemden. Piyasa değeri = dönem sonundaki ham fiyat × pay sayısı × (dönem sonundan bugüne düzeltilmiş getiri):
bölünme/bedelsiz sonrası pay sayısı açıklanmadan da doğru kalır; aradaki temettü değeri birkaç puan yukarı iter.

Kayıt önbellekte birikir: kaynakta artık görünmeyen eski dönemler silinmez, önceden kaydedilmiş dönemin rakamı
sonradan değişse de ilk görülen hali tutulur (o gün bilinen buydu).
"""

from __future__ import annotations

import copy
import hashlib
import json
import math
import pickle
import re
import threading
import contextvars
from collections import OrderedDict
from contextvars import ContextVar
from datetime import date, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable

import numpy as np
import pandas as pd

from vela.data.rates import currency_of
from vela.data import chart_currency, fundamentals, money_month, share_counts, statement_scale
from vela.data.atomic import atomic_write_text
from vela.data.filenames import safe_stem
from vela.data.symbols import is_financial
from vela.data.turn import acquire_patiently, out_of_turn

# Dönem kalemleri → kaynak tablo satırları (Yahoo adları; İş Yatırım tabloları da bu adlarla gelir).
ROWS = {
    "revenue": ("income", ["Total Revenue"]),
    "gross_profit": ("income", ["Gross Profit"]),
    "net_income": ("income", ["Net Income", "Net Income Common Stockholders"]),
    "ebitda": ("income", ["EBITDA", "Normalized EBITDA"]),
    "equity": ("balance", ["Stockholders Equity", "Common Stock Equity"]),
    "total_debt": ("balance", ["Total Debt"]),
    "cash": ("balance", ["Cash And Cash Equivalents"]),
    "total_assets": ("balance", ["Total Assets"]),
    "current_assets": ("balance", ["Current Assets"]),
    "current_liabilities": ("balance", ["Current Liabilities"]),
    "free_cash_flow": ("cashflow", ["Free Cash Flow"]),
    # G-372 (Piotroski F, Altman Z)
    "operating_income": ("income", ["Operating Income", "EBIT"]),
    "operating_cash_flow": ("cashflow", ["Operating Cash Flow"]),
    "total_liabilities": ("balance", ["Total Liabilities Net Minority Interest"]),
    "retained_earnings": ("balance", ["Retained Earnings"]),
    "shares": ("balance", [fundamentals.SHARES_ROW, "Share Issued"]),
}
FLOWS = ("revenue", "net_income", "ebitda", "gross_profit", "free_cash_flow", "operating_income", "operating_cash_flow")
BALANCES = ("equity", "total_debt", "cash", "shares", "total_assets", "current_assets", "current_liabilities",
            "total_liabilities", "retained_earnings")
# SEC kayıtlarında ayrıca `operating_lease`: `total_debt`in içindeki faaliyet kiralaması (G-1072, `_financial_debt`).
# Kalem listesi değişince sürüm artar: eski önbellek yeni kalemler için baştan (uzun geçmişle) indirilir.
# 4 (G-950): THYAO gibi şirketlerin yanlış büyütülmüş yıllıkları düzeltildi; eski kayıtlar yeniden indirilir.
# 5 (G-951): çeyrekler aynı ayın parasıyla çıkarılır, kayda rakamların para ayı (`money`) yazılır.
ROWS_VERSION = 5
# Bu dönemden itibaren BIST'te büyüme enflasyondan arındırılır: enflasyon muhasebeli ilk yıl (G-951, G-953).
REAL_GROWTH_FROM = f"{money_month.FIRST_ANNUAL}-12-01"
ROWS_RETRY = timedelta(hours=1)  # eski sürüm kayıt varken kaynağa ulaşılamadıysa yeniden deneme aralığı

# Formülde kullanılan oranlar: ad → (Türkçe başlık, birim). Sütun adı `fin_<ad>`.
RATIOS = {
    "fk": ("F/K (fiyat / kazanç)", "kat"),
    "pddd": ("PD/DD (piyasa değeri / defter değeri)", "kat"),
    "fd_favok": ("FD/FAVÖK", "kat"),
    "net_marj": ("Net kâr marjı", "%"),
    "favok_marj": ("FAVÖK marjı", "%"),
    "roe": ("Özkaynak kârlılığı (ROE)", "%"),
    "borc_ozk": ("Borç / özkaynak", "kat"),
    "satis_buyume": ("Satış büyümesi (yıllık)", "%"),
    "kar_buyume": ("Net kâr büyümesi (yıllık)", "%"),
    # G-371
    "roa": ("Aktif kârlılığı (ROA)", "%"),
    "brut_marj": ("Brüt kâr marjı", "%"),
    "brut_varlik": ("Brüt kâr / toplam varlık", "%"),  # G-1013
    "fcf_verim": ("Serbest nakit akışı verimi", "%"),
    "peg": ("PEG (F/K / kâr büyümesi)", "kat"),
    "cari_oran": ("Cari oran (dönen varlık / kısa vadeli borç)", "kat"),
    # G-372
    "piotroski": ("Piotroski F skoru (0–9)", "puan"),
    "altman_z": ("Altman Z skoru", "puan"),
}
# G-871 (Yağız 19.12, "girdileri de gösterelim"): her oranın hesaplandığı kalemler (güncel sıralamada gösterilir).
INPUT_TITLES = {
    "piyasa_degeri": "Piyasa değeri", "net_kar": "Net kâr (son 4 çeyrek)", "ozkaynak": "Defter değeri (özkaynak)",
    "net_borc": "Net borç", "favok": "FAVÖK (son 4 çeyrek)", "satis": "Satışlar (son 4 çeyrek)",
    "toplam_borc": "Finansal borç", "onceki_satis": "Satışlar (bir yıl önce)", "onceki_net_kar": "Net kâr (bir yıl önce)",
    "toplam_varlik": "Toplam varlık", "brut_kar": "Brüt kâr (son 4 çeyrek)", "serbest_nakit": "Serbest nakit akışı",
    "kar_buyume": "Net kâr büyümesi (%)", "donen_varlik": "Dönen varlık", "kisa_borc": "Kısa vadeli borç",
    "faaliyet_nakit": "Faaliyetlerden nakit", "faaliyet_kari": "Esas faaliyet kârı", "birikmis_kar": "Birikmiş kâr",
    "yukumluluk": "Toplam yükümlülük",
}
RATIO_INPUTS = {
    "fk": ("piyasa_degeri", "net_kar"), "pddd": ("piyasa_degeri", "ozkaynak"),
    "fd_favok": ("piyasa_degeri", "net_borc", "favok"), "net_marj": ("net_kar", "satis"),
    "favok_marj": ("favok", "satis"), "roe": ("net_kar", "ozkaynak"), "borc_ozk": ("toplam_borc", "ozkaynak"),
    "satis_buyume": ("satis", "onceki_satis"), "kar_buyume": ("net_kar", "onceki_net_kar"),
    "roa": ("net_kar", "toplam_varlik"), "brut_marj": ("brut_kar", "satis"), "fcf_verim": ("serbest_nakit", "piyasa_degeri"),
    "brut_varlik": ("brut_kar", "toplam_varlik"),
    "peg": ("piyasa_degeri", "net_kar", "kar_buyume"), "cari_oran": ("donen_varlik", "kisa_borc"),
    "piotroski": ("net_kar", "faaliyet_nakit", "toplam_varlik", "toplam_borc", "donen_varlik", "kisa_borc", "brut_kar",
                  "satis"),
    "altman_z": ("donen_varlik", "kisa_borc", "birikmis_kar", "faaliyet_kari", "piyasa_degeri", "yukumluluk", "satis",
                 "toplam_varlik"),
}
GROWTH_RATIOS = ("satis_buyume", "kar_buyume")
COLUMN_PREFIX = "fin_"
COLUMNS = [COLUMN_PREFIX + name for name in RATIOS]

# BIST yasal süreler (gün, dönem sonundan): konsolide tablo, 6 ayda sınırlı denetim payı dahil.
BIST_DAYS = {3: 40, 6: 50, 9: 40, 12: 70}
BIST_HOLIDAY_PAD = 10  # son gün tatile denk gelirse ilk iş gününe kayar (bayramlar 9 güne kadar)
# Bilinen ek süreler: dönem sonu → son gün (borsa şirketi, konsolide). 2024 ilk iki ara dönem: enflasyon muhasebesine
# geçiş (SPK, 2024 takvimi). 2019 yılı – 2020 6 ay: salgın ertelemeleri (MKK GM-884; kesin tarihler doğrulanamadı,
# 60 gün geç taraf payı).
BIST_EXTENSIONS = {
    date(2024, 3, 31): date(2024, 6, 21),
    date(2024, 6, 30): date(2024, 9, 30),
}
BIST_UNCERTAIN = (date(2019, 12, 31), date(2020, 6, 30), 60)
EARNINGS_WINDOW_DAYS = 120  # dönem sonundan sonra bu süre içindeki ilk açıklama o döneme aittir
GUESS_DAYS = {"Q": 90, "A": 120}
# İş Yatırım her istekte tam 4 dönem ister (azı boş döner): yıl sayıları 4'ün katı (son 4 yıl + 4'lü gruplar).
PIT_YEARS = 16  # ilk (uzun) indirmede istenen geçmiş (yıl)
REFRESH_YEARS = 4  # sonraki yenilemelerde sadece son yıllar
PENCE = {"GBp", "GBX", "GBx"}
LONG_SOURCES = ("İş Yatırım", "SEC")  # uzun, kendi tarihli geçmiş veren kaynaklar  # Londra fiyatları peni: tablolar sterlin
MAX_AGE_DAYS = 3


# ---------- Açıklanma günü ----------

def bist_available(end: date) -> date:
    """BIST döneminin kullanılabildiği ilk gün: yasal son gün (+ tatil payı) + 1."""
    deadline = BIST_EXTENSIONS.get(end) or end + timedelta(days=BIST_DAYS.get(end.month, 70))
    first, last, extra = BIST_UNCERTAIN
    if first <= end <= last:
        deadline += timedelta(days=extra)
    return deadline + timedelta(days=BIST_HOLIDAY_PAD + 1)


def market_available(end: date, kind: str, earnings: list[date] | None) -> tuple[date, str]:
    """BIST dışı: açıklama gününden bir gün sonra; açıklama günü yoksa tahmini gecikme."""
    for day in sorted(earnings or []):
        if end < day <= end + timedelta(days=EARNINGS_WINDOW_DAYS):
            return day + timedelta(days=1), "aciklama"
    return end + timedelta(days=GUESS_DAYS[kind]), "tahmini"


def availability(symbol: str, end: date, kind: str, earnings: list[date] | None = None) -> tuple[date, str]:
    if symbol.upper().endswith(".IS"):
        return bist_available(end), "yasal_sure"
    return market_available(end, kind, earnings)


# ---------- Kaynak tabloları → dönem kayıtları ----------

def _value(frame: pd.DataFrame | None, names: list[str], column) -> float | None:
    if frame is None or frame.empty or column not in frame.columns:
        return None
    for name in names:
        if name in frame.index:
            number = fundamentals._number(frame.at[name, column])
            if number is not None:
                return number
    return None


def records_from_tables(symbol: str, raw: dict[str, Any], earnings: list[date] | None = None) -> list[dict]:
    """`_yfinance_source` biçimindeki tablolar → dönem kayıtları (dönem sonu, tür, açıklanma günü, kalemler)."""
    out = []
    for kind, suffix in (("Q", "quarterly"), ("A", "annual")):
        frames = {}
        for table in ("income", "balance", "cashflow"):
            frame = raw.get(f"{table}_{suffix}")
            if isinstance(frame, pd.DataFrame) and not frame.empty:
                frame = frame.copy()
                frame.columns = pd.to_datetime(frame.columns)
                frames[table] = frame
        ends = sorted(set().union(*[set(f.columns) for f in frames.values()])) if frames else []
        for column in ends:
            values = {key: _value(frames.get(table), names, column) for key, (table, names) in ROWS.items()}
            if all(v is None for v in values.values()):
                continue
            end = pd.Timestamp(column).date()
            available, basis = availability(symbol, end, kind, earnings)
            record = {"end": end.isoformat(), "kind": kind, "available": available.isoformat(), "basis": basis,
                      "values": values}
            if months := (raw.get("money") or {}).get(end.isoformat()):
                record["money"] = dict(months)
            out.append(record)
    return out


def _in_money(record: dict, flow: str, balance: str) -> dict[str, float | None]:
    """Kaydın kalemleri verilen ayların parasıyla (G-951). Para ayı yazmayan kayıt kendi döneminin parası sayılır;
    pay sayısı çevrilmez."""
    own, months = record["end"][:7], record.get("money") or {}
    rates = {"flow": money_month.factor(months.get("flow") or own, flow),
             "balance": money_month.factor(months.get("balance") or own, balance)}

    def one(key: str, value: float | None) -> float | None:
        rate = 1.0 if key in ("shares", share_counts.LEVEL) else rates["flow" if key in FLOWS else "balance"]
        return value * rate if value is not None and rate is not None else None
    return {key: one(key, value) for key, value in record["values"].items()}


def merge_records(old: list[dict], new: list[dict]) -> list[dict]:
    """Önbellekteki kayıtlar korunur (ilk görülen rakam); yeni dönemler eklenir, eski kayıtta boş kalem doldurulur.
    Dönem takvim çeyreğiyle eşlenir (G-942): SEC 26 Eylül, Yahoo aynı çeyrek için 30 Eylül yazar. Doldurulan kalem,
    kalan kaydın para ayına çevrilir (G-951): sonraki yılın raporu aynı dönemi başka ayın parasıyla verir."""
    merged: dict[tuple[int, str], dict] = {}
    for record in [*old, *new]:
        key = (_quarter_number(record["end"]), record["kind"])
        if key not in merged:
            merged[key] = record
        else:
            kept = merged[key]
            values = record["values"]
            if kept.get("debt_unknown") and record.get("basis") == "sec_basvuru":  # G-1073: eski kural kısa kısmı yazmıştı
                values = {**values, "total_debt": None}
            if kept.get("money") or record.get("money"):
                own, months = kept["end"][:7], kept.get("money") or {}
                values = _in_money(record, months.get("flow") or own, months.get("balance") or own)
            filled = {k for k, v in values.items() if v is not None and kept["values"].get(k) is None}
            kept["values"] = {k: (kept["values"].get(k) if kept["values"].get(k) is not None else v)
                              for k, v in {**kept["values"], **values}.items()}
            if unsplit := kept.get("unsplit"):
                kept["unsplit"] = {k: v for k, v in unsplit.items() if k not in filled}
            days = {k: (record.get("late") or {}).get(k, record["available"]) for k in filled}  # G-943
            if late := {k: day for k, day in days.items() if day > kept["available"]}:
                kept["late"] = {**(kept.get("late") or {}), **late}
    return sorted(merged.values(), key=lambda r: (r["end"], r["kind"]))


def known_days(records: list[dict]) -> list[str]:
    """Bilinenin değiştiği günler: dönemlerin ve geç verilen kalemlerin (`late`, G-943) açıklanma günleri."""
    return sorted({r["available"] for r in records} | {day for r in records for day in (r.get("late") or {}).values()})


def _known_values(record: dict, day: date) -> dict[str, float | None]:
    waiting = {key for key, known in (record.get("late") or {}).items() if date.fromisoformat(known) > day}
    if "shares" in waiting:
        waiting.add(share_counts.LEVEL)
    return {key: None if key in waiting else value for key, value in record["values"].items()}


def _known_record(record: dict, day: date) -> dict:
    known = {**record, "values": _known_values(record, day)}
    if record["late"].get("debt_unknown", "") > day.isoformat():  # borcun kısa parçası henüz açıklanmadı (G-1073)
        known["debt_unknown"] = False
    if record["late"].get("shares", "") > day.isoformat() and record.get("unsplit"):
        # Henüz açıklanmamış pay sayısının belirsizliği de bilinmez: önceki dönemin sayısı kullanılır (G-1062)
        known["unsplit"] = {k: v for k, v in record["unsplit"].items() if k not in ("shares", share_counts.LEVEL)}
    return known


def _without_stale(new: list[dict], old: list[dict]) -> list[dict]:
    """SEC geçmişi baştan kurulunca eski kuralın ürettiği, artık olmayan SEC dönemleri atılır (G-943); ana ortaklık
    rakamı yerine yazılmış azınlık payı dahil toplam da boşaltılır (`unsplit`, G-947)."""
    kept = {(_quarter_number(r["end"]), r["kind"]): r.get("unsplit") or {} for r in new}
    out = []
    for record in old:
        if record.get("basis") == "sec_basvuru":
            totals = kept.get((_quarter_number(record["end"]), record["kind"]))
            if totals is None:
                continue
            record = {**record, "values": {key: None if key in totals and value == totals[key] else value
                                           for key, value in record["values"].items()}}
        out.append(record)
    return out


def _earnings_dates(symbol: str) -> list[date]:
    try:
        import yfinance as yf
        table = yf.Ticker(symbol).get_earnings_dates(limit=100)
    except Exception:  # açıklama günleri gelmezse tahmini gecikme kullanılır
        return []
    if table is None or table.empty:
        return []
    return sorted({pd.Timestamp(t).date() for t in table.index})


def _is_us(symbol: str) -> bool:
    from vela.data.sec_edgar import US_EXCHANGES
    from vela.data.symbols import get_symbol
    try:
        return get_symbol(symbol).get("exchange") in US_EXCHANGES
    except KeyError:
        return False


def _long_capable(symbol: str) -> bool:
    """Uzun geçmiş veren kaynak var mı: BIST (İş Yatırım), ABD (SEC, iletişim bilgisi girilmişse)."""
    if symbol.upper().endswith(".IS"):
        return True
    from vela.data import sec_financials
    return _is_us(symbol) and sec_financials.available()


def _default_source(symbol: str, first: bool) -> tuple[dict[str, Any], list[date]]:
    """BIST: İş Yatırım (`first`: uzun geçmiş henüz alınmadı), okunamazsa Yahoo. ABD: SEC (iletişim bilgisi varsa;
    G-286), okunamazsa Yahoo. Diğerleri: Yahoo + açıklama günleri."""
    if _is_us(symbol):
        from vela.data import sec_financials
        if sec_financials.available():
            try:
                return sec_financials.source(symbol), []
            except (OSError, ValueError, LookupError) as exc:
                if isinstance(exc, LookupError) or getattr(exc, "code", None) == 404:  # SEC'te tablosu yok (IFRS…)
                    return {**fundamentals._yfinance_source(symbol), "no_long": True}, _earnings_dates(symbol)
    if symbol.upper().endswith(".IS"):
        years = PIT_YEARS if first else REFRESH_YEARS
        if not fundamentals.isyatirim_paused():  # G-375: site cevap vermiyorsa her hissede beklenmez
            try:
                return fundamentals.isyatirim_tables(symbol.removesuffix(".IS"), annual_years=years,
                                                     quarter_years=years), []
            except (OSError, ValueError, LookupError) as exc:
                fundamentals.isyatirim_failed(exc)
        return fundamentals._yfinance_source(symbol), []
    return fundamentals._yfinance_source(symbol), _earnings_dates(symbol)


def _has_long(symbol: str, item: dict[str, Any] | None) -> bool:
    """Kayıtta uzun kaynağın geçmişi var mı. `long` sonradan Yahoo'ya düşülse de kalır. Alanı olmayan eski kayıtta
    kaynağın adına bakılır; BIST'te `full` sadece İş Yatırım geldiyse yazılıyordu."""
    item = item or {}
    if "long" in item:
        return bool(item["long"])
    return (str(item.get("source") or "").startswith(LONG_SOURCES)
            or (symbol.upper().endswith(".IS") and bool(item.get("full"))))


def _old_sec(symbol: str, item: dict[str, Any] | None) -> bool:
    """SEC geçmişi eski kayıt kuralıyla mı yazılmış (`sec_financials.RECORDS_VERSION`)."""
    from vela.data import sec_financials
    return (not symbol.upper().endswith(".IS") and _has_long(symbol, item)
            and (item or {}).get("sec_version", 1) != sec_financials.RECORDS_VERSION)


SHARE_RULE = 1  # sigorta biçimine pay sayısı kalemi eklendi (G-1174)


def _no_shares(symbol: str, item: dict[str, Any] | None) -> bool:
    """BIST'te uzun geçmişli kayıtta hiç pay sayısı yok mu (G-1174). Sigorta biçiminde pay sayısı kalemi sonradan eklendi;
    böyle kayıt eksik sayılır ki eski yıllar da pay sayısıyla baştan insin (22.12 dosyasında yalnız ANHYT, ANSGR, TURSG)."""
    if not symbol.upper().endswith(".IS") or not _has_long(symbol, item) or (item or {}).get("share_rule") == SHARE_RULE:
        return False  # bu kuralla bir kez baştan indi: kaynakta gerçekten yoksa her gece yeniden denenmez
    return not any((record.get("values") or {}).get("shares") for record in (item or {}).get("records", []))


CASH_RULE = 1  # İş Yatırım'da serbest nakit = işletme nakdi + yatırım harcaması (G-1241; öncesi: bütün yatırım faaliyeti)


def _old_cash(symbol: str, item: dict[str, Any] | None) -> bool:
    """BIST'in uzun geçmişi eski serbest nakit tanımıyla mı yazılmış (G-1241)? Böyle kayıt eksik sayılır: gece işi bir kez
    baştan indirir, yeni rakam eskisinin önüne geçer. Kayıtta yatırım harcaması olmadığı için okurken onarılamaz."""
    return (symbol.upper().endswith(".IS") and _has_long(symbol, item) and (item or {}).get("cash_rule") != CASH_RULE
            and any((r.get("values") or {}).get("free_cash_flow") is not None for r in (item or {}).get("records", [])))


def complete(symbol: str, item: dict[str, Any] | None) -> bool:
    """Uzun geçmiş alındı mı. Yahoo kaydı, uzun kaynak yokken "full" yazılmış olsa da o kaynak açılınca (SEC iletişim
    bilgisi sonradan eklendi, G-942) eksik sayılır; kaynakta şirketin tablosu yoksa (`no_long`) sayılmaz."""
    return (bool(item and item.get("full")) and item.get("rows", 1) == ROWS_VERSION and not _old_sec(symbol, item)
            and not _no_shares(symbol, item) and not _old_cash(symbol, item)
            and (_has_long(symbol, item) or bool(item.get("no_long")) or not _long_capable(symbol)))


def _new_first(long_done: bool, had_long: bool, is_long: bool) -> bool:
    """Yeni gelen kayıt eskisinin önüne geçer mi: uzun geçmiş tamamsa ilk görülen rakam kalır; uzun geçmişi olan
    kaydın önüne kısa kaynak (Yahoo) geçmez."""
    return is_long if long_done != had_long else not long_done


_load_locks: dict[str, threading.Lock] = {}
_load_locks_guard = threading.Lock()


def load(symbol: str, cache_dir: str | Path | None = None, source: Callable | None = None,
         max_age_days: float = MAX_AGE_DAYS, refresh: bool = True, as_published: bool = False) -> dict[str, Any]:
    """Sembolün nokta-zamanlı dönem kayıtları: {"symbol", "records", "source", "updated"}.

    Kayıtlar yanlış ölçekli dönemleri onarılmış gelir (G-1090). `as_published=True` kaynağın yazdığı sayıları verir:
    gece işi veri paketine bunu yazar, yoksa onarım kalıcı olur ve kural değişince geri alınamaz.

    `refresh=False` sadece önbelleği okur (ağ yok; yoksa boş kayıt). `source(symbol, first) -> (tablolar, açıklama
    günleri)` testlerde sahte kaynak içindir. Kaynak hata verirse önbellekteki kayıt (varsa) döner.
    """
    cache_dir = Path(cache_dir) if cache_dir is not None else Path(".cache/finansallar")
    if not refresh:
        return _listed_class(symbol, _load(symbol, cache_dir, source, max_age_days, refresh), as_published)
    # G-923: aynı şirket için aynı anda gelen iki istek kaydı birlikte yenileyip eski dönemleri silmesin.
    with _load_locks_guard:
        lock = _load_locks.setdefault(str(cache_dir / safe_stem(symbol)), threading.Lock())
    acquire_patiently(lock)  # başka istek aynı kaydı kaynaktan yeniliyor olabilir: toplu okumada sıra tutularak beklenmez
    try:
        return _listed_class(symbol, _load(symbol, cache_dir, source, max_age_days, refresh), as_published)
    finally:
        lock.release()


def on_hand(symbol: str, cache_dir: str | Path | None = None, source: Callable | None = None) -> dict[str, Any]:
    """Şirket başına ağa çıkmadan eldeki kayıt (G-1110): gece hazırlanan, yoksa önbellekteki."""
    if source is not None:
        return load(symbol, cache_dir=cache_dir, source=source)
    ready = _night_record(symbol, Path(cache_dir) if cache_dir is not None else Path(".cache/finansallar"))
    return _listed_class(symbol, ready) if ready is not None else load(symbol, cache_dir=cache_dir, refresh=False)


def _night_record(symbol: str, cache_dir: Path) -> dict[str, Any] | None:
    from vela.data import finansal_gece, pack_sync
    if symbol.upper().endswith(".IS"):
        return finansal_gece.prepared(symbol, cache_dir)
    return pack_sync.financials(symbol, "abd" if _is_us(symbol) else "diger")


FOREIGN_RATIO, FOREIGN_NEAR_DAYS = 4.5, 800
# Kaynağın aynı aralıkta iki ayrı şirket kapsamını karıştırdığı dönemler (ilk ve son dönem sonu dahil); okurken atılır.
# OYAKC (G-1093): 2020'deki birleşmeden sonra İş Yatırım 2018 ve 2019 yıl sonlarını birleşmiş şirketle (varlık 3,9
# milyar TL, 785 milyon pay) yeniden yazdı, aradaki çeyrekler eski Mardin Çimento (0,35 milyar TL, 110 milyon pay)
# kaldı; 2019'un çeyrek ciroları da yarı yarıya karışık. Yeniden yazılan sayılar o gün bilinmiyordu da.
MIXED_SCOPE = {"OYAKC.IS": ("2018-12-31", "2020-03-31")}


def _one_scope(symbol: str, records: list[dict]) -> list[dict]:
    """Karışık aralıktaki dönemler boş kalemlerle kalır: silinseydi oranlar yıllar önceki döneme dönerdi (yeni bilanço,
    2017'nin kârı). Boş dönem `unsplit` ile işaretlenir, `_newest_value` ondan geriye gitmez."""
    span = MIXED_SCOPE.get(symbol.upper())
    if not span:
        return records
    return [{**r, "values": dict.fromkeys(r["values"]), "unsplit": {**(r.get("unsplit") or {}), **r["values"]}}
            if span[0] <= r["end"] <= span[1] else r for r in records]


# G-2135: Alman bilanço sayfasının (`german_history`) yanlış yılları. İlk doğru yıl: daha eski dönemler atılır. P911.DE'de
# 2018 öncesi Porsche SE'nin rakamlarıdır, DHL.DE'de 1997–1998 bin kat küçüktür. MLP.DE'de 2009 ve 2010'un cirosu yerine
# küçük bir alt kalem yazılıdır (598 → 8, 6 → 535 milyon €): yalnız o kalem boş kalır.
FIRST_RIGHT_YEAR = {"P911.DE": 2018, "DHL.DE": 1999}
WRONG_ITEMS = {"MLP.DE": {("2009-12-31", "revenue"), ("2010-12-31", "revenue")}}


def without_wrong_years(symbol: str, records: list[dict]) -> list[dict]:
    """Listedeki yanlış yıl ve kalemler olmadan; değişiklik yoksa verilen listenin kendisi. Gece işi paketi, `load` da
    bilgisayarda kalmış eski kaydı böyle düzeltir. Boşaltılan kalem `unsplit` ile işaretlenir: önceki yılın rakamı
    onun yerine geçmez."""
    first, wrong = FIRST_RIGHT_YEAR.get(symbol.upper()), WRONG_ITEMS.get(symbol.upper(), ())
    if not first and not wrong:
        return records
    out, changed = [], False
    for record in records:
        if first and int(record["end"][:4]) < first:
            changed = True
            continue
        if empty := {key for end, key in wrong if end == record["end"] and record["values"].get(key) is not None}:
            record = {**record, "values": {**record["values"], **dict.fromkeys(empty)},
                      "unsplit": {**(record.get("unsplit") or {}), **dict.fromkeys(empty)}}
            changed = True
        out.append(record)
    return out if changed else records


# Yahoo'nun tabloları başka para biriminde verdiği, SEC'e dolarla bildiren şirketler: Yahoo kaydı hiç kullanılmaz.
YAHOO_OTHER_MONEY = {"PDD"}


def _one_currency(symbol: str, records: list[dict]) -> list[dict]:
    """SEC kayıtlarına başka para birimiyle karışmış Yahoo kayıtları olmadan (G-1093).

    PDD gibi yabancı şirket SEC'e yıllık raporunu dolar karşılığıyla verir; SEC'e ulaşılamayan gece Yahoo'dan gelen
    çeyrekler yuan cinsindendi ve aynı kayda "USD" etiketiyle karışmıştı. Yeni karışma `_load`'da önlenir; eski kayıtta
    para birimi yazmadığı için büyüklükten tanınır: bir Yahoo kaydının toplam varlığı VE özkaynağı, 800 gün içindeki
    SEC kayıtlarının en büyüğünün 4,5 katını geçiyorsa şirketin bütün Yahoo kayıtları atılır. Hızlı büyüyen ya da
    birleşen şirkette oran 3 dolayında kalır (NBIS 3,1; VMRK 3,2), yuan/dolar 7'dir. En büyüğe bakılır: tek bir SEC
    dönemi bin kat küçük yazılmışsa (G-1090'ın onaramadığı uç dönem) Yahoo kaydı yabancı görünmez."""
    sec = [r for r in records if r.get("basis") == "sec_basvuru" and r["values"].get("total_assets") and r["values"].get("equity")]
    other = [r for r in records if r.get("basis") in share_counts.YAHOO_BASES]
    if not sec or not other:
        return records

    def foreign(record: dict) -> bool:
        values, end = record["values"], date.fromisoformat(record["end"])
        near = [r["values"] for r in sec if abs((date.fromisoformat(r["end"]) - end).days) <= FOREIGN_NEAR_DAYS]
        return bool(near) and all((values.get(key) or 0.0) > FOREIGN_RATIO * max(r[key] for r in near) > 0
                                  for key in ("total_assets", "equity"))

    if symbol.upper() in YAHOO_OTHER_MONEY or any(map(foreign, other)):
        return [r for r in records if r.get("basis") not in share_counts.YAHOO_BASES]
    return records


STUB_NEEDS = ("net_income", "equity", "total_assets")


def _without_stubs(records: list[dict]) -> list[dict]:
    """Yahoo'nun yalnız ciroyla (kâr ve bilanço olmadan) verdiği yarım dönem kaydı olmadan (G-1094). ROST 2026-10-31:
    tek dolu kalem ciroydu; en yeni çeyrek olduğu için son 4 çeyreğin kârı, F/K ve marj bir ay boş kaldı. Yarım kayıt
    atılınca önceki tam çeyrek geçerli kalır; SEC'in tam kaydı gelince yerini alır. Yalnız SEC kaydı olan şirkette."""
    if not any(r.get("basis") == "sec_basvuru" for r in records):
        return records  # tek kaynağı Yahoo olan şirkette (Japonya) yarım kaydın cirosu da kaybedilmez
    kept = [r for r in records if r.get("basis") not in share_counts.YAHOO_BASES
            or any(r["values"].get(key) is not None for key in STUB_NEEDS)]
    return records if len(kept) == len(records) else kept


CASH_RATIO = 1.5  # serbest nakit akışı işletme nakit akışının en çok bu katı olabilir (aslında hiç geçemez)


def _plausible_cash(symbol: str, records: list[dict]) -> list[dict]:
    """G-1201: SEC kayıtlarında tutarsız serbest nakit akışı onarılır (23.12 paketi; diskteki kayıt değişmez).

    - Yatırım harcaması artı yazılmış (eski kural, etiketi eksi yazan şirketler: 190 kayıt, WMB 2007, CCI 2019):
      yıllık kayıtta işaret çevrilir ve serbest nakit akışı = işletme nakit akışı − harcama olur. Çeyreklik kayıtta
      rakam karışık işaretli birikimlerin farkı olabilir (CCI 2019 4. çeyrek), ikisi de boş bırakılır; yeni indirilen
      kayıtta `sec_financials` doğrusunu yazar.
    - Serbest nakit akışı işletme nakit akışının `CASH_RATIO` katını geçiyor: boş kaleme Yahoo'nun yuan rakamı dolmuş
      (PDD 2022–2025, verim %83). Kalem boş bırakılır. `YAHOO_OTHER_MONEY` şirketlerinin SEC kaydında bu iki kalem
      hep Yahoo'dan dolmuştur (SEC verisinde yatırım harcaması yok): büyüklüğe bakılmadan boş bırakılır.
    Yahoo'nun kendi kayıtlarına dokunulmaz (Japon çeyreklerinde birikimli rakam oynaması)."""
    out, changed = [], False
    other_money = symbol.upper() in YAHOO_OTHER_MONEY
    for record in records:
        values = record["values"]
        operating, free, capex = values.get("operating_cash_flow"), values.get("free_cash_flow"), values.get("capex")
        if record.get("basis") == "sec_basvuru":
            fixed = None
            if other_money and (capex is not None or free is not None):
                fixed = {"capex": None, "free_cash_flow": None}
            elif capex is not None and capex > 0:
                exact = record["kind"] == "A" and operating is not None
                fixed = {"capex": -capex, "free_cash_flow": operating - capex} if exact else {"capex": None, "free_cash_flow": None}
            elif operating is not None and free is not None and operating > 0 and free > CASH_RATIO * operating:
                fixed = {"capex": None, "free_cash_flow": None}
            if fixed:
                record, changed = {**record, "values": {**values, **fixed}}, True
        out.append(record)
    return out if changed else records


def _listed_class(symbol: str, data: dict[str, Any], as_published: bool = False) -> dict[str, Any]:
    """G-1062: pay sayısı başka sınıfın payıyla gelen hissede (BRK-B) çevrilmiş kayıtlar; G-1090: yanlış ölçekli ve
    kuruluş bilançosu dönemleri onarılmış kayıtlar. Diskteki kayıt değişmez."""
    if as_published:
        return data
    # Para birimi onarımdan sonra karşılaştırılır: 1000 kat küçük yazılmış SEC bilançosu Yahoo'yu yabancı göstermesin.
    known = without_wrong_years(symbol, _one_scope(symbol, data["records"]))
    records = statement_scale.repair(share_counts.in_listed_class(symbol, known))
    records = _plausible_cash(symbol, _without_stubs(_one_currency(symbol, records)))
    return data if records is data["records"] else {**data, "records": records}


def _new_cash_ready(symbol: str, cache_dir: Path) -> bool:
    """Gece dosyası yeni serbest nakit tanımına geçti mi: geçtiyse bilgisayardaki eski kayıt süresi dolmadan yenilenir."""
    ready = _night_record(symbol, cache_dir)
    return ready is not None and not _old_cash(symbol, ready)


def _load(symbol: str, cache_dir: Path, source: Callable | None, max_age_days: float, refresh: bool) -> dict[str, Any]:
    path = cache_dir / f"{safe_stem(symbol)}_pit.json"
    cached = None
    if path.is_file():
        try:
            cached = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            cached = None
    old_rows = cached is not None and cached.get("rows", 1) != ROWS_VERSION  # yeni kalemler eksik
    if cached is not None:
        age = datetime.now() - datetime.fromtimestamp(path.stat().st_mtime)
        waiting = bool(old_rows and cached.get("rows_waiting"))
        limit = min(timedelta(days=max_age_days), ROWS_RETRY) if waiting else timedelta(days=max_age_days)
        renewed = refresh and source is None and _old_cash(symbol, cached) and _new_cash_ready(symbol, cache_dir)
        if not refresh or (age < limit and (waiting or not old_rows) and not renewed):
            return cached
    if not refresh:
        return {"symbol": symbol, "records": [], "source": None, "updated": None}
    long_done, had_long = complete(symbol, cached), _has_long(symbol, cached)
    is_bist = symbol.upper().endswith(".IS")
    if source is None:  # G-374 / G-622: gece hazırlanmış kayıt varsa kaynağa (İş Yatırım, SEC, Yahoo) gidilmez
        ready = _night_record(symbol, cache_dir)
        if ready is not None:
            old = cached["records"] if cached else []
            ready_long = _has_long(symbol, ready)
            ready_first = _new_first(long_done, had_long, ready_long)
            records = (merge_records(ready["records"], _without_stale(ready["records"], old)) if ready_first
                       else merge_records(old, ready["records"]))
            label = "İş Yatırım (gece)" if is_bist else f"{ready.get('source') or 'Yahoo'} (gece)"
            result = {"symbol": symbol, "records": records, "source": label,
                      "updated": datetime.now().isoformat(timespec="seconds"),
                      "full": True if is_bist else bool(ready.get("full")), "rows": ready.get("rows", 1), "currency": ready.get("currency") or {},
                      "long": had_long or ready_long, "no_long": bool(ready.get("no_long")),
                      "sec_version": (ready if ready_first and ready_long else cached or {}).get("sec_version", 1),
                      "cash_rule": (ready if ready_first else cached or {}).get("cash_rule")}
            cache_dir.mkdir(parents=True, exist_ok=True)
            atomic_write_text(path, json.dumps(result, ensure_ascii=False))
            return result
    try:
        with out_of_turn():  # G-1082: kaynak (ağ) beklenirken toplu okumanın hesap sırası bırakılır
            raw, earnings = (source or _default_source)(symbol, not long_done)
    except Exception:
        if cached is not None:
            return cached
        raise
    is_long, no_long = raw.get("source") in LONG_SOURCES, bool(raw.get("no_long"))
    info = raw.get("info") if isinstance(raw.get("info"), dict) else {}
    if cached is not None and had_long and not is_long:
        # G-1093: uzun kaynağa (SEC) ulaşılamadı. Yahoo başka para birimiyle veriyorsa (PDD: yuan) ya da para birimini
        # söylemiyorsa uzun kaynağın kaydına karıştırılmaz. Kayıttaki para birimi eski bir Yahoo yazımından kalmış
        # olabilir: SEC kaydı her zaman dolardır.
        money = info.get("financialCurrency")
        from_sec = any(r.get("basis") == "sec_basvuru" for r in cached["records"])
        expected = "USD" if from_sec else (cached.get("currency") or {}).get("financial")
        if symbol.upper() in YAHOO_OTHER_MONEY or (expected and money != expected):
            return cached
    full = is_long or no_long or not _long_capable(symbol)
    new = raw["records"] if "records" in raw else records_from_tables(symbol, raw, earnings)
    old = cached["records"] if cached else []
    # Uzun geçmiş ilk kez geldiyse (önceki kayıt Yahoo'ya düşmüştü) tutarlılık için yeni kaynak öne geçer; BIST'te
    # açıklanma günü yasal süreden geldiği için bu geçmişi değiştirmez.
    new_first = full and _new_first(long_done, had_long, is_long)
    records = merge_records(new, _without_stale(new, old)) if new_first else merge_records(old, new)
    # G-950: uzun kaynağa ulaşılamadıysa eski sürümün uzun kayıtları düzelmemiştir; sürüm eski kalır, 1 saat sonra denenir.
    waiting = old_rows and _has_long(symbol, cached) and not is_long
    result = {"symbol": symbol, "records": records, "source": raw.get("source", "Yahoo"),
              "updated": datetime.now().isoformat(timespec="seconds"), "full": full or long_done,
              "rows": cached.get("rows", 1) if waiting else ROWS_VERSION, "rows_waiting": waiting,
              "long": is_long or had_long, "no_long": no_long,
              "share_rule": SHARE_RULE if full else (cached or {}).get("share_rule"),
              "cash_rule": CASH_RULE if is_long and new_first else (cached or {}).get("cash_rule"),
              "sec_version": raw.get("sec_version", 1) if is_long else (cached or {}).get("sec_version", 1),
              "currency": {"price": info.get("currency"), "financial": info.get("financialCurrency")}}
    cache_dir.mkdir(parents=True, exist_ok=True)
    atomic_write_text(path, json.dumps(result, ensure_ascii=False))
    return result


# ---------- Bir güne kadar bilinen dönemlerden durum ----------

@lru_cache(maxsize=4096)  # G-670: aynı dönem sonu her açıklama gününde yeniden çözülüyordu (on_bars'ın yarısı)
def _quarter_number(end: str) -> int:
    """Takvim çeyreği; 52/53 haftalık mali yıllarda dönem ay başına taşabilir (Apple: 1 Temmuz = Haziran çeyreği):
    bir hafta geri alınarak sayılır."""
    day = date.fromisoformat(end) - timedelta(days=7)
    return day.year * 4 + (day.month - 1) // 3


def _ttm(quarters: list[dict], last: int) -> dict[str, float | None] | None:
    """`last` çeyreğiyle biten art arda 4 çeyreğin toplamı; eksik çeyrek varsa None."""
    by_number = {_quarter_number(q["end"]): q for q in quarters}
    window = [by_number.get(last - i) for i in range(4)]
    if any(q is None for q in window):
        return None
    return {key: (sum(q["values"][key] for q in window)
                  if all(q["values"].get(key) is not None for q in window) else None) for key in FLOWS}


def _growth(new: float | None, old: float | None) -> float | None:
    return (new / old - 1) * 100 if new is not None and old is not None and old > 0 else None


def _flow_window(known: list[dict]) -> tuple[dict | None, str | None, dict | None]:
    """Bilinen dönemlerden (akımlar, akım döneminin sonu, bir yıl önceki akımlar): son 4 çeyrek ya da daha yeniyse yıl."""
    quarters = sorted((r for r in known if r["kind"] == "Q"), key=lambda r: r["end"])
    annuals = sorted((r for r in known if r["kind"] == "A"), key=lambda r: r["end"])
    flows = growth_base = None
    flow_end = None
    if quarters:
        last = _quarter_number(quarters[-1]["end"])
        ttm = _ttm(quarters, last)
        if ttm is not None:
            flows, flow_end, growth_base = ttm, quarters[-1]["end"], _ttm(quarters, last - 4)
    if annuals and (flow_end is None or annuals[-1]["end"] >= flow_end):
        flows = {key: annuals[-1]["values"].get(key) for key in FLOWS}
        flow_end = annuals[-1]["end"]
        previous = [a for a in annuals[:-1] if _quarter_number(a["end"]) == _quarter_number(flow_end) - 4]
        growth_base = {key: previous[-1]["values"].get(key) for key in FLOWS} if previous else None
    return flows, flow_end, growth_base


CASH_CARRY_QUARTERS = 3  # nakit akışı kârdan en çok bu kadar çeyrek geride olabilir (son yıllık rapora kadar)


def _late_cash(known: list[dict], flow_end: str | None) -> float | None:
    """Serbest nakit akışı son dönemde henüz yoksa, onu taşıyan en yeni 4 çeyreğin toplamı ya da yıl (G-1243).

    Yahoo yeni çeyreğin kârını nakit akışından haftalar önce veriyor (ADS ve IFX 23.12), bazı şirketler çeyreklik nakit
    akışını hiç vermiyor (G24): verim, son yıllık rapora rağmen boş kalıyordu. Yalnız `known` (o gün bilinen) dönemler
    kullanılır; `CASH_CARRY_QUARTERS`'tan eski dönem kullanılmaz."""
    if flow_end is None:
        return None
    last, quarters = _quarter_number(flow_end), [r for r in known if r["kind"] == "Q"]
    years = {_quarter_number(r["end"]): r["values"].get("free_cash_flow") for r in known if r["kind"] == "A"}
    for number in range(last, last - CASH_CARRY_QUARTERS - 1, -1):
        value = years.get(number)
        if value is None:
            value = (_ttm(quarters, number) or {}).get("free_cash_flow")
        if value is not None:
            return value
    return None


ESTIMATE_QUARTERS = 4  # yıllık amortisman en çok bu kadar çeyrek sonrasının tahmininde kullanılır


def _year_before(day: str) -> str:
    return f"{int(day[:4]) - 1}{day[4:]}"


def _estimated_ebitda(known: list[dict], flows: dict | None, flow_end: str | None) -> float | None:
    """G-1195: FAVÖK tahmini = son 12 ayın faaliyet kârı + son yıllık rapordaki amortisman (yıllık FAVÖK − faaliyet kârı).

    Bazı ABD şirketleri amortismanı çeyreklik raporda standart etiketle vermez (23.12 SEC verisi: MSFT, CSCO, LMT, AVGO;
    608 şirketin 43'ü): FAVÖK yalnız yıl sonlarında bilinir, aradaki 9 ay FD/FAVÖK ve FAVÖK marjı boş kalırdı. Amortisman
    yavaş değişir: çeyreklik verisi olan şirketlerde 18.941 dönemde tahminin sapması ortanca %0,9, %90'ında %6,4'ün altında.
    Yıllık amortisman da yoksa ya da `ESTIMATE_QUARTERS`'tan eskiyse tahmin yok (boş kalır)."""
    if not flows or flow_end is None or flows.get("ebitda") is not None or flows.get("operating_income") is None:
        return None
    # Yalnız SEC kayıtları: orada FAVÖK = faaliyet kârı + amortisman. Yahoo'nun FAVÖK'ünde faaliyet dışı kalemler de var.
    if any(r.get("basis") != "sec_basvuru" for r in known if r["end"] <= flow_end and r["end"] > _year_before(flow_end)):
        return None
    annuals = sorted((r for r in known if r["kind"] == "A" and r["end"] <= flow_end and r.get("basis") == "sec_basvuru"
                      and r["values"].get("ebitda") is not None and r["values"].get("operating_income") is not None),
                     key=lambda r: r["end"])
    if not annuals or _quarter_number(flow_end) - _quarter_number(annuals[-1]["end"]) > ESTIMATE_QUARTERS:
        return None
    depreciation = annuals[-1]["values"]["ebitda"] - annuals[-1]["values"]["operating_income"]
    return flows["operating_income"] + depreciation if depreciation >= 0 else None


def _newest_value(newest_first: list[dict], key: str) -> float | None:
    """Kalemi taşıyan en yeni dönemdeki değer. Azınlık payı ayrılamadığı için boş bırakılmış döneme (`unsplit`, G-947)
    gelinirse None: yıllar önceki rakam bugünküymüş gibi kullanılmaz. Doğruluğu belirsiz son pay sayısı da öyle (G-1062)."""
    for record in newest_first:
        if (value := record["values"].get(key)) is not None:
            return value
        if key in (record.get("unsplit") or {}):
            return None
    return None


DEBT_CARRY = timedelta(days=380)


def _debt_values(newest_first: list[dict]) -> dict[str, float | None]:
    """Borcu taşıyan en yeni dönemin kalemleri. SEC kaydında en yeni dönemden en çok `DEBT_CARRY` öncesi (G-1073): borcunu
    ödeyen ya da borcu artık okunamayan şirkette yıllar önceki borç bugünkü sayılmaz."""
    for record in newest_first:
        if record["values"].get("total_debt") is not None:
            old = record.get("basis") == "sec_basvuru" and _days_before(newest_first, record) > DEBT_CARRY
            return {} if old else record["values"]
    return {}


def _days_before(newest_first: list[dict], record: dict) -> timedelta:
    return date.fromisoformat(newest_first[0]["end"]) - date.fromisoformat(record["end"])


def _debt_unreadable(newest_first: list[dict]) -> bool:
    """Son bir yılın dönemlerinden birinde borç kalemi okunamamış mı (`debt_unknown`): borç sıfır sayılmaz."""
    flagged = [r for r in newest_first if r.get("debt_unknown")]
    return bool(flagged) and _days_before(newest_first, flagged[0]) <= DEBT_CARRY


def _financial_debt(newest_first: list[dict]) -> float | None:
    """Borç − içindeki faaliyet kiralaması (ikisi aynı dönemden). FD/FAVÖK'te kullanılır: ABD muhasebesinde kira FAVÖK'ten
    düşülmüştür, borca da katılırsa iki kez sayılır. Piotroski'de de: kiralama bilançoya 2019'da girdi, borç artmış
    görünürdü. Kalemi olmayan kaynakta borcun kendisi."""
    values = _debt_values(newest_first)
    return values["total_debt"] - (values.get("operating_lease") or 0.0) if values else None


def state_at(records: list[dict], day: date, real_growth: bool = True) -> dict[str, Any] | None:
    """`day` günü bilinen (açıklanma günü ≤ day) dönemlerden akım (TTM), bilanço ve büyüme değerleri.

    `real_growth`: enflasyon muhasebesi yapmayan BIST şirketinin (THYAO, banka) büyümesi de TÜFE ile arındırılır (G-953);
    akım ve bilanço rakamları açıklandığı gibi kalır. Tablosu lira olmayan şirkette kapatılır."""
    known = [_known_record(r, day) if r.get("late") else r
             for r in records if date.fromisoformat(r["available"]) <= day]
    if not known:
        return None
    newest = max(r["end"] for r in known)
    month = newest[:7]
    in_month = None
    if any(r.get("money") for r in known):  # G-951: bütün dönemler en yeni dönemin kendi ayının parasına
        known = [{**r, "values": _in_money(r, month, month)} for r in known]
    elif real_growth and newest >= REAL_GROWTH_FROM and all(r.get("basis") == "yasal_sure" for r in known):
        in_month = [{**r, "values": _in_money(r, month, month)} for r in known]
    flows, flow_end, growth_base = _flow_window(known)
    estimate = _estimated_ebitda(known, flows, flow_end)
    if estimate is not None:
        flows = {**flows, "ebitda": estimate}
    if flows and flows.get("free_cash_flow") is None:
        flows = {**flows, "free_cash_flow": _late_cash(known, flow_end)}
    real_flows, _, real_base = _flow_window(in_month) if in_month else (flows, None, growth_base)
    # Bilanço: her kalem, onu taşıyan en yeni dönemden (ör. gelir tablosu bilançodan bir çeyrek yeni olabilir).
    newest_first = sorted(known, key=lambda r: (r["end"], r["kind"] == "Q"), reverse=True)
    balance = {key: _newest_value(newest_first, key) for key in (*BALANCES, share_counts.LEVEL)}
    balance["total_debt"], balance["financial_debt"] = _debt_values(newest_first).get("total_debt"), _financial_debt(newest_first)
    shares_record = next((r for r in newest_first if r["values"].get("shares") is not None), newest_first[0])
    # Bir yıl önceki bilanço (G-372): akım döneminin sonundan 4 çeyrek önce ya da daha eski en yeni değer
    before = [r for r in newest_first
              if flow_end is not None and _quarter_number(r["end"]) <= _quarter_number(flow_end) - 4]
    balance_before = {key: _newest_value(before, key) for key in (*BALANCES, share_counts.LEVEL)}
    balance_before["total_debt"], balance_before["financial_debt"] = _debt_values(before).get("total_debt"), _financial_debt(before)
    return {
        "flows": flows or {key: None for key in FLOWS}, "flow_end": flow_end,
        "balance": balance, "balance_end": shares_record["end"],
        "growth": {key: _growth((real_flows or {}).get(key), (real_base or {}).get(key)) for key in ("revenue", "net_income")},
        # Büyümenin iki yanı: arındırılmışsa ikisi de son dönemin parasıyla, değilse açıklanan rakamlar
        "growth_of": (real_flows or {}, real_base or {}), "deflated": in_month is not None,
        "before": {"flows": growth_base or {}, "balance": balance_before},
        "debt_unknown": _debt_unreadable(newest_first) or _debt_unreadable(before),
        "estimated": ("ebitda",) if estimate is not None else (),  # G-1195: tahmini kalemler
    }


def _positive(a, b):
    return a / b if a is not None and b is not None and b > 0 else math.nan


def gross_to_assets(gross, revenue, assets) -> float:
    """Brüt kâr / toplam varlık (%). Brüt kâr satıştan büyükse boş (G-1013): SAHOL ve IBKR'de finans gelirleri brüt kâra
    girip satışa girmiyor, oran şirketi olduğundan verimli gösterirdi."""
    if gross is None or (revenue is not None and gross > revenue):
        return math.nan
    return _positive(gross, assets) * 100


def piotroski(flows: dict, balance: dict, before: dict, debt_unknown: bool = False) -> float:
    """Piotroski F (0–9): kârlılık 4, borçluluk/likidite 3, verimlilik 2 ölçüt; her biri 1 puan. Bir yıl önceki
    dönemle karşılaştırılır. Kalemlerden biri eksikse (banka, sigorta, kısa geçmiş) boş. Uzun vadeli borç yerine toplam
    finansal borç / varlık kullanılır (faaliyet kiralaması hariç, `_financial_debt`). `debt_unknown`: borç kalemi kaynakta hiç yok
    (G-997); borç sıfır sayılmaz, puan boş kalır."""
    prev_flows, prev_balance = before.get("flows") or {}, dict(before.get("balance") or {})
    balance = dict(balance)
    if balance.get("financial_debt") is None and prev_balance.get("financial_debt") is None and not debt_unknown:
        # İki yılda da borç kalemi yok (11.12 gerçek veri: AAPL 2012, NVDA 2012 borçsuz): borç sıfır sayılır; borç
        # oranı düşmediği için o ölçüt puan almaz.
        balance["financial_debt"] = prev_balance["financial_debt"] = 0.0
    for side in (balance, prev_balance):  # G-1062: piyasa değerine yetmeyen sayı yıllar arası karşılaştırmaya yeter
        if side.get("shares") is None:
            side["shares"] = side.get(share_counts.LEVEL)
    need = [flows.get(k) for k in ("net_income", "operating_cash_flow", "revenue", "gross_profit")]
    need += [balance.get(k) for k in ("total_assets", "financial_debt", "current_assets", "current_liabilities", "shares")]
    need += [prev_flows.get(k) for k in ("net_income", "revenue", "gross_profit")]
    need += [prev_balance.get(k) for k in ("total_assets", "financial_debt", "current_assets", "current_liabilities",
                                           "shares")]
    if any(v is None for v in need) or min(balance["total_assets"], prev_balance["total_assets"],
                                           balance["current_liabilities"], prev_balance["current_liabilities"],
                                           flows["revenue"], prev_flows["revenue"]) <= 0:
        return math.nan
    ta, pta = balance["total_assets"], prev_balance["total_assets"]
    roa, proa = flows["net_income"] / ta, prev_flows["net_income"] / pta
    tests = [
        roa > 0,
        flows["operating_cash_flow"] > 0,
        roa > proa,
        flows["operating_cash_flow"] > flows["net_income"],
        balance["financial_debt"] / ta < prev_balance["financial_debt"] / pta,
        balance["current_assets"] / balance["current_liabilities"]
        > prev_balance["current_assets"] / prev_balance["current_liabilities"],
        not share_counts.diluted(balance["shares"], prev_balance["shares"], balance.get(share_counts.LEVEL),
                                 prev_balance.get(share_counts.LEVEL)),
        flows["gross_profit"] / flows["revenue"] > prev_flows["gross_profit"] / prev_flows["revenue"],
        flows["revenue"] / ta > prev_flows["revenue"] / pta,
    ]
    return float(sum(tests))


def altman_z(flows: dict, balance: dict, mcap):
    """Altman Z (1968, halka açık sanayi şirketi): 1,2·işletme sermayesi/V + 1,4·birikmiş kâr/V + 3,3·esas faaliyet
    kârı/V + 0,6·piyasa değeri/yükümlülük + 1,0·satış/V (V = toplam varlık). Kalem eksikse boş."""
    ta, liabilities = balance.get("total_assets"), balance.get("total_liabilities")
    parts = [balance.get("current_assets"), balance.get("current_liabilities"), balance.get("retained_earnings"),
             flows.get("operating_income"), flows.get("revenue")]
    if any(v is None for v in parts) or not ta or ta <= 0 or not liabilities or liabilities <= 0:
        return np.nan
    ca, cl, retained, ebit, sales = parts
    return (1.2 * (ca - cl) / ta + 1.4 * retained / ta + 3.3 * ebit / ta + 0.6 * mcap / liabilities
            + 1.0 * sales / ta)


def current_rows(data: dict[str, Any]) -> bool:
    """Kayıt bugünkü sürümle mi kuruldu? Eskisinde para ayı yazmaz ama geçen yılın rakamı zaten çevrilmiş olabilir:
    onda büyüme arındırılmaz (G-953)."""
    return data.get("rows", 1) == ROWS_VERSION


# Dönem özetleri bellekte (G-1002): kayıtların içeriği → {açıklanma günü: `state_at` sonucu}. Her istek (puanlama, faktör
# ve toplu test) hisse başına ~90 özeti baştan hesaplıyordu; bu, `on_bars` süresinin %90'ından fazlasıydı. Anahtar
# içerikten çıktığı için düzeltilen kayıt ya da yeni TÜFE dosyası eski özeti kullanamaz. Özetler sadece okunur.
STATE_MEMORY_MAX = 300  # hisse, en son kullanılanlar; hisse başına ~190 KB (BIST100 ve eski üyeleri sığar)
_states: OrderedDict[tuple, dict[date, dict | None]] = OrderedDict()
_states_guard = threading.Lock()


def _remembered_states(records: list[dict], real_growth: bool) -> dict[date, dict | None]:
    """Bu kayıtların şimdiye kadar hesaplanan dönem özetleri; çağıran eksik günü ekler."""
    index = money_month.version()
    if index is None:  # TÜFE dosyası şu an okunamıyor: eksik büyüme saklanmasın
        return {}
    key = (hashlib.blake2b(pickle.dumps(records), digest_size=16).digest(), real_growth, index)
    with _states_guard:
        states = _states.setdefault(key, {})
        _states.move_to_end(key)
        while len(_states) > STATE_MEMORY_MAX:
            _states.popitem(last=False)
        return states


def _per_bar(price_scale: "float | np.ndarray | None") -> tuple[float | None, np.ndarray | None]:
    """`price_scale` → (ham kapanışın sabit çarpanı, gün gün çarpan). Kur serisinde sabit çarpan 1'dir."""
    return (1.0, price_scale) if isinstance(price_scale, np.ndarray) else (price_scale, None)


def _utc_dates(index) -> np.ndarray:
    """Mumların UTC günü (`datetime64[D]`)."""
    index = pd.DatetimeIndex(index)
    return (index.tz_convert("UTC").tz_localize(None) if index.tz is not None else index).to_numpy().astype("datetime64[D]")


def on_bars(records: list[dict], prices: pd.DataFrame, price_scale: "float | np.ndarray | None" = 1.0,
            real_growth: bool = True, bars: pd.DataFrame | None = None) -> pd.DataFrame:
    """Her muma o gün bilinen dönemlerden oranlar (`fin_fk`, `fin_pddd`, …). Bilinmeyen günde NaN.

    Mumun günü (UTC tarih) açıklanma gününe eşit ya da sonraysa dönem görünür. Piyasa değeri, pay sayısının geldiği
    dönemin sonundaki (ya da önceki son) mumun ham kapanışı × pay sayısı × o mumdan bugüne düzeltilmiş getiri.
    `price_scale`: fiyat birimini tablo para birimine çevirir (Londra peni → sterlin 0,01; para birimi farklıysa
    `money_scale`'in gün gün kuru, piyasa değeri o günün kuruyla çevrilir); None (kur yok) ya da ham kapanış sütunu yoksa (bölünme sonrası pay sayısı yanlış olur) piyasa değerli oranlar boş.
    `bars` (G-2265): oranların yazılacağı saatlik mumlar, `prices` ile aynı düzeltmede; ham kapanış ve dönem sonu fiyatı
    günlük `prices`'tan, oranın fiyatı mumun kendi kapanışından gelir. Gün gün çarpan `bars`'ın mumlarına göredir.
    """
    bars = prices if bars is None else bars
    # Oranlar önce sayı dizisine yazılır, tablo en sonda bir kez kurulur (G-670: tabloya hücre hücre yazmak
    # 115 dönemde 100 ms sürüyordu; şimdi ~25 ms).
    out = np.full((len(bars), len(COLUMNS)), np.nan)
    if prices.empty or bars.empty or not records:
        return pd.DataFrame(out, index=bars.index, columns=COLUMNS)
    records = share_counts.repair_for(records, prices)  # G-1062
    price_dates = _utc_dates(prices.index)
    bar_dates = price_dates if bars is prices else _utc_dates(bars.index)
    close = prices["close"].astype(float).to_numpy()
    bar_close = close if bars is prices else bars["close"].astype(float).to_numpy()
    price_scale, rates = _per_bar(price_scale)
    has_raw = "raw_close" in prices.columns and price_scale is not None
    raw = prices["raw_close"].astype(float).to_numpy() * price_scale if has_raw else close
    change_days = [date.fromisoformat(day) for day in known_days(records)]
    real_growth = real_growth and price_scale is not None and rates is None
    states = _remembered_states(records, real_growth)
    for i, start in enumerate(change_days):
        stop = change_days[i + 1] if i + 1 < len(change_days) else None
        mask = (bar_dates >= np.datetime64(start)) & ((bar_dates < np.datetime64(stop)) if stop is not None else True)
        if not mask.any():
            continue
        if start not in states:
            states[start] = state_at(records, start, real_growth=real_growth)
        state = states[start]
        flows, balance = state["flows"], state["balance"]
        rows = np.flatnonzero(mask)
        # Piyasa değeri dayanağı: bilanço dönemi sonundaki son mum (geçmişte; açıklanma ondan sonra)
        anchor = np.flatnonzero(price_dates <= np.datetime64(state["balance_end"]))
        shares = balance.get("shares")
        if has_raw and len(anchor) and shares and not math.isnan(raw[anchor[-1]]) and close[anchor[-1]] > 0:
            a = anchor[-1]
            mcap = raw[a] * shares * bar_close[rows] / close[a]
            if rates is not None:
                mcap = mcap * rates[rows]
        else:
            mcap = np.full(len(rows), np.nan)
        ni, revenue, ebitda = flows.get("net_income"), flows.get("revenue"), flows.get("ebitda")
        gross, fcf, growth = flows.get("gross_profit"), flows.get("free_cash_flow"), state["growth"]["net_income"]
        equity, debt, cash = balance.get("equity"), balance.get("total_debt"), balance.get("cash")
        net_debt = balance["financial_debt"] - (cash or 0.0) if debt is not None else math.nan
        values = {
            "fk": mcap / ni if ni and ni > 0 else np.nan,
            "pddd": mcap / equity if equity and equity > 0 else np.nan,
            "fd_favok": (mcap + net_debt) / ebitda if ebitda and ebitda > 0 else np.nan,
            "net_marj": _positive(ni, revenue) * 100 if ni is not None else np.nan,
            "favok_marj": _positive(ebitda, revenue) * 100 if ebitda is not None else np.nan,
            "roe": _positive(ni, equity) * 100 if ni is not None else np.nan,
            "borc_ozk": _positive(debt, equity) if debt is not None else np.nan,
            "satis_buyume": state["growth"]["revenue"] if state["growth"]["revenue"] is not None else np.nan,
            "kar_buyume": state["growth"]["net_income"] if state["growth"]["net_income"] is not None else np.nan,
            "roa": _positive(ni, balance.get("total_assets")) * 100 if ni is not None else np.nan,
            "brut_marj": _positive(gross, revenue) * 100 if gross is not None else np.nan,
            "brut_varlik": gross_to_assets(gross, revenue, balance.get("total_assets")),
            "fcf_verim": fcf / mcap * 100 if fcf is not None else np.nan,
            "peg": (mcap / ni / growth if ni and ni > 0 and growth is not None and growth > 0
                    else np.nan),
            "cari_oran": _positive(balance.get("current_assets"), balance.get("current_liabilities"))
            if balance.get("current_assets") is not None else np.nan,
            "piotroski": piotroski(flows, balance, state["before"], state["debt_unknown"]),
            "altman_z": altman_z(flows, balance, mcap),
        }
        for column, name in enumerate(RATIOS):
            out[rows, column] = values[name]
    return pd.DataFrame(out, index=bars.index, columns=COLUMNS)


def coverage(records: list[dict]) -> dict[str, Any]:
    """Kapsam özeti: ilk/son açıklanma günü, dönem sayıları ve tarih dayanağı (test uyarısı için)."""
    if not records:
        return {"first": None, "last": None, "quarters": 0, "years": 0, "basis": []}
    available = sorted(r["available"] for r in records)
    return {"first": available[0], "last": available[-1],
            "quarters": sum(r["kind"] == "Q" for r in records), "years": sum(r["kind"] == "A" for r in records),
            "basis": sorted({r["basis"] for r in records})}


def inputs_on_last_bar(records: list[dict], prices: pd.DataFrame, price_scale: "float | np.ndarray | None" = 1.0,
                       ratio: str | None = None, real_growth: bool = True) -> dict[str, float | None]:
    """G-871: son mumun günü bilinen kalemler (`INPUT_TITLES` adlarıyla); piyasa değeri `on_bars`'taki gibi. Ağa çıkmaz."""
    if prices.empty or not records:
        return {}
    records = share_counts.repair_for(records, prices)  # G-1062
    index = pd.DatetimeIndex(prices.index)
    days = (index.tz_convert("UTC").tz_localize(None) if index.tz is not None else index).normalize()
    last_day = days[-1].date()
    price_scale, rates = _per_bar(price_scale)
    state = state_at(records, last_day, real_growth=real_growth and price_scale is not None and rates is None)
    if state is None:
        return {}
    flows, balance = state["flows"], state["balance"]
    current, before = state["growth_of"]
    shown = current if ratio in GROWTH_RATIOS else flows  # büyüme, ekrandaki iki girdiden çıksın (G-953)
    close = prices["close"].astype(float).to_numpy()
    mcap = None
    shares = balance.get("shares")
    if "raw_close" in prices.columns and price_scale is not None and shares:
        raw = prices["raw_close"].astype(float).to_numpy() * price_scale
        anchor = np.flatnonzero(days.to_numpy().astype("datetime64[D]") <= np.datetime64(state["balance_end"]))
        if len(anchor) and not math.isnan(raw[anchor[-1]]) and close[anchor[-1]] > 0:
            mcap = float(raw[anchor[-1]] * shares * close[-1] / close[anchor[-1]])
            if rates is not None:
                mcap = fundamentals._number(mcap * rates[-1])
    debt, plain_debt, cash = balance.get("total_debt"), balance["financial_debt"], balance.get("cash")
    return {
        "piyasa_degeri": mcap, "net_kar": shown.get("net_income"), "ozkaynak": balance.get("equity"),
        "net_borc": plain_debt - (cash or 0.0) if plain_debt is not None else None, "favok": flows.get("ebitda"),
        "satis": shown.get("revenue"), "toplam_borc": plain_debt if ratio == "piotroski" else debt,
        "onceki_satis": before.get("revenue"),
        "onceki_net_kar": before.get("net_income"), "toplam_varlik": balance.get("total_assets"),
        "brut_kar": flows.get("gross_profit"), "serbest_nakit": flows.get("free_cash_flow"),
        "kar_buyume": state["growth"]["net_income"], "donen_varlik": balance.get("current_assets"),
        "kisa_borc": balance.get("current_liabilities"), "faaliyet_nakit": flows.get("operating_cash_flow"),
        "faaliyet_kari": flows.get("operating_income"), "birikmis_kar": balance.get("retained_earnings"),
        "yukumluluk": balance.get("total_liabilities"),
    }


def ratio_inputs(symbol: str, prices: pd.DataFrame, ratio: str, cache_dir: str | Path | None = None,
                 catalog_currency: str | None = None, read_fx: "ReadFx | None" = None) -> list[dict]:
    """G-871: oranın girdileri [{key, title, value}] (önbellekteki kayıttan, son mumda). Kayıt yoksa boş liste."""
    data = load(symbol, cache_dir=cache_dir, refresh=False)
    values = inputs_on_last_bar(data.get("records") or [], prices,
                                money_scale(symbol, data.get("currency"), catalog_currency, prices, read_fx), ratio,
                                current_rows(data))
    return [{"key": key, "title": INPUT_TITLES[key], "value": values.get(key)} for key in RATIO_INPUTS[ratio]] \
        if values else []


# ---------- Fiyat tablosuna ekleme (G-285) ----------

# İstekte (strateji kodu, formül, gösterge adı) finansal oran geçiyorsa veri ağdan indirilir; geçmiyorsa sadece
# önbellekteki kayıt eklenir (ağ isteği yok). Bayrak isteğin kendi bağlamında durur (ContextVar).
_WANTED: ContextVar[bool] = ContextVar("vela_finansal_istendi", default=False)
_NAME = re.compile(r"\b(?:" + "|".join(RATIOS) + r")(?:_yuzdelik)?\b")  # G-521: fk_yuzdelik()
CURRENCY_TEXT = "fiyat ve tablo para birimi farklı, kur yok: F/K, PD/DD, FD/FAVÖK hesaplanmadı"
CONVERTED_TEXT = "tablo para birimi farklı: piyasa değeri her günün kuruyla çevrildi"
BASIS_TEXT = {
    "yasal_sure": "dönemler yasal son başvuru gününden sonra kullanıldı (geç tarafta)",
    "aciklama": "dönemler açıklama gününden bir gün sonra kullanıldı",
    "sec_basvuru": "dönemler SEC'e ilk başvuru gününden bir gün sonra, ilk başvurulan rakamla kullanıldı",
    "tahmini": "açıklama günü bilinmeyen dönemlerde tahmini gecikme kullanıldı (çeyrek 90, yıl 120 gün)",
}


def want(*texts: str | None) -> bool:
    """Metinlerden biri finansal oran adı içeriyorsa (ör. `fk() < 10`, `g.pddd()`) bu istek için indirme açılır."""
    if mentions(*texts):
        _WANTED.set(True)
        return True
    return False


def wanted() -> bool:
    return _WANTED.get()


def last_period(symbol: str, day, cache_dir: str | Path | None = None) -> str | None:
    """G-850: `day` günü bilinen (açıklanmış) son dönemin sonu ("2025-09-30"); kayıt yoksa None. Ağa çıkmaz."""
    records = load(symbol, cache_dir=cache_dir, refresh=False).get("records") or []
    known = [r["end"] for r in records if date.fromisoformat(r["available"]) <= day]
    return max(known) if known else None


def run_with(need: bool, func: Callable, *args, **kwargs):
    """`func`'ı ayrı bağlamda çalıştırır; `need` ise bu bağlamda finansal veri istenmiş sayılır. Bir istekte birden çok
    iş (alarm, kağıt takip) varken bayrak birinden ötekine geçmesin diye."""
    def inner():
        if need:
            _WANTED.set(True)
        return func(*args, **kwargs)
    return contextvars.copy_context().run(inner)


def price_scale(symbol: str, currency: dict | None, catalog_currency: str | None) -> float | None:
    """Fiyat → tablo para birimi çarpanı: aynıysa 1, Londra peni/sterlin 0,01, farklıysa None (kur gerekir)."""
    price, financial = _moneys(symbol, currency, catalog_currency)
    if price in PENCE and financial == "GBP":
        return 0.01
    if price and financial and price.upper() == financial.upper() and price not in PENCE:
        return 1.0
    return None


def _moneys(symbol: str, currency: dict | None, catalog_currency: str | None) -> tuple[str | None, str | None]:
    """(fiyatın, tablonun) para birimi."""
    currency = currency or {}
    if catalog_currency is None:  # G-1068: CPG.L, IHG.L dolar, MTLN.L euro; para birimi verilmediyse listeden
        catalog_currency = currency_of(symbol) if symbol.upper().endswith(".L") else None
    pence = symbol.upper().endswith(".L") and catalog_currency == "GBP"
    price = currency.get("price") or ("GBp" if pence else catalog_currency)
    return price, currency.get("financial") or catalog_currency


ReadFx = Callable[[str], pd.DataFrame]  # kur sembolü (ör. "GBPUSD=X") → günlük mumlar


def money_scale(symbol: str, currency: dict | None, catalog_currency: str | None, prices: pd.DataFrame,
                read_fx: ReadFx | None, previous_day: bool = False) -> "float | np.ndarray | None":
    """`price_scale`; para birimi farklıysa her muma o günün kuru (G-1242): Londra'da tablosunu dolar ya da euro ile
    açıklayan şirketler (SHEL, AZN, HSBA…) oranlardan düşüyordu. Her gün yalnız o güne kadarki son kur kullanılır;
    saatlik mumda (`previous_day`) bir önceki günün kuru: günün kapanış kuru gün içinde bilinmez (G-2265).
    Kurun okunamadığı ya da tanımlı olmadığı para biriminde (BGEO: lari) None; kur başlamadan önceki günler NaN."""
    scale = price_scale(symbol, currency, catalog_currency)
    if scale is not None or read_fx is None or prices.empty:
        return scale
    price, financial = _moneys(symbol, currency, catalog_currency)
    if not price or not financial:
        return None
    pence, source = price in PENCE, "GBP" if price in PENCE else price.upper()
    if any(money != "USD" and money not in chart_currency.FX_SYMBOLS for money in (source, financial.upper())):
        return None
    try:
        rate = chart_currency.daily_factor({"currency": source}, financial.upper(), read_fx)
    except ValueError:
        return None
    if rate is None or rate.empty:
        return None
    return chart_currency.rate_on(rate, prices.index, previous_day) * (0.01 if pence else 1.0)


def mentions(*texts: str | None) -> bool:
    """Metinlerden biri finansal oran adı içeriyor mu (bayrağı değiştirmez)."""
    return any(text and _NAME.search(text) for text in texts)


COMPARABLE_FROM = "fin_karsilastirma_basi"  # tablo `attrs` anahtarı: oran geçmişi bu günden itibaren karşılaştırılabilir


def comparable_from(records: list[dict]) -> str | None:
    """Enflasyon muhasebesi yapan BIST şirketinde oran geçmişinin karşılaştırılabilir olduğu ilk gün (G-1202).

    Enflasyon muhasebesiyle özkaynak ve FAVÖK basamak yaptı (TCELL özkaynağı 2022 sonu 25,5 → 109 mr; PD/DD 2008–2024
    1,0–3,9, sonrası 0,5–1,2): bugünkü oran eski nominal dönemle karşılaştırılınca hemen her hisse "tarihinin en
    ucuzu" çıkar. İlk tutarlı bilanço, kendi ayının parasıyla gelen ilk ara dönemdir (`FIRST_INTERIM`'den sonraki yıl):
    onun açıklandığı gün döner. Enflasyon muhasebesi yapmayan şirkette (banka, ABD) None."""
    first = f"{money_month.FIRST_INTERIM + 1}-01-01"
    days = [r["available"] for r in records if r.get("money") and r["end"] >= first]
    return min(days) if days else None


NO_RATE = "fin_kur_yok"  # tablo `attrs` anahtarı: fiyat ile tablo para birimi farklı ve kur yok
NEEDS_VALUE = tuple(name for name, items in RATIO_INPUTS.items() if "piyasa_degeri" in items)
NEEDS_PROFIT = {"fk": "net_marj", "peg": "net_marj", "fd_favok": "favok_marj"}  # eksiyse oranın olmadığı marj


def _without_financial_cash(symbol: str, ratios: pd.DataFrame) -> pd.DataFrame:
    """Finans şirketinde serbest nakit akışı verimi boş (G-1243): nakit akışı müşteri parasını (prim, mevduat, fon) içerir,
    FTSE 100 sıralamasının başına LGEN %27, DAX'ta HNR1 %19 geliyordu. Bankaların tablosunda bu satır zaten yok."""
    if is_financial(symbol):
        ratios.loc[:, COLUMN_PREFIX + "fcf_verim"] = np.nan
    return ratios


def why_missing(symbol: str, frame: pd.DataFrame, ratio: str) -> str:
    """Son günde oranı olmayan hissede neden (G-1242)."""
    if ratio == "fcf_verim" and is_financial(symbol):
        return "Finans şirketi: nakit akışı müşteri parasını içerdiği için bu oran hesaplanmaz."
    last = frame.iloc[-1]
    known = [name for name in COLUMNS if name in frame and np.isfinite(last[name])]
    if not known:
        return "Finansal veri yok."
    if ratio in NEEDS_VALUE and frame.attrs.get(NO_RATE):
        return "Tablo başka para biriminde ve kuru yok: oran hesaplanamadı."
    if ratio in NEEDS_PROFIT and last.get(COLUMN_PREFIX + NEEDS_PROFIT[ratio], np.nan) < 0:
        return "Zarar açıkladı: oran hesaplanamaz."
    return "Bu oran bugün yok (kaynakta bir kalem eksik ya da sonuç anlamsız)."


def _with_ratios(daily: pd.DataFrame, ratios: pd.DataFrame) -> pd.DataFrame:
    """`daily`'nin kopyası + oran sütunları (`COLUMNS`), tek seferde (G-1084: sütunları tek tek eklemek 25 yıllık
    günlük tabloda sembol başına 4,7 ms sürüyordu; böyle 0,6 ms). Verilen tablo değişmez. Tabloda oran sütunu zaten
    varsa (uygulamada olmaz) eski yolla yerinde güncellenir."""
    if daily.columns.isin(COLUMNS).any():
        daily = daily.copy()
        for column in COLUMNS:
            daily[column] = ratios[column].to_numpy()
        return daily
    out = pd.concat([daily, pd.DataFrame(ratios[COLUMNS].to_numpy(), index=daily.index, columns=COLUMNS)], axis=1)
    out.attrs = copy.deepcopy(daily.attrs)  # `copy()` gibi: notlar (ör. veri uyarıları) yeni tabloya kopyalanır
    return out


def attach(symbol: str, daily: pd.DataFrame, is_stock: bool, cache_dir: str | Path | None = None,
           source: Callable | None = None, currency: str | None = None,
           read_fx: ReadFx | None = None, hourly: pd.DataFrame | None = None) -> tuple[pd.DataFrame, str | None]:
    """Günlük tabloya `fin_*` sütunları ve (istenmişse) kapsam notu. Hisse değilse ya da kayıt yoksa sütun eklenmez.
    `read_fx`: tablosu başka para biriminde olan şirkette kur mumlarını okur (`money_scale`). `hourly` verilirse sütunlar
    bu saatlik mumlara eklenir ve o tablo döner (G-2265); `daily` ham kapanışı ve eski fiyatları verir."""
    ask, prices = wanted(), daily
    daily = daily if hourly is None else hourly
    if not is_stock:
        return daily, (f"{symbol} bir hisse değil: finansal oranlar (fk() …) boş, koşul sağlanmaz." if ask else None)
    error = None
    try:
        data = load(symbol, cache_dir=cache_dir, source=source, refresh=ask)
    except Exception as exc:  # kaynak okunamadı: varsa önbellek, yoksa boş
        error = str(exc)
        data = load(symbol, cache_dir=cache_dir, refresh=False)
    records = data.get("records") or []
    scale = (money_scale(symbol, data.get("currency"), currency, daily, read_fx, previous_day=hourly is not None)
             if records else None)
    if records and not daily.empty:
        ratios = on_bars(records, prices, scale, current_rows(data), hourly)
        daily = _with_ratios(daily, _without_financial_cash(symbol, ratios))
        if scale is None and all(_moneys(symbol, data.get("currency"), currency)):
            daily.attrs[NO_RATE] = True
        if since := comparable_from(records):
            daily.attrs[COMPARABLE_FROM] = since
    if not ask:
        return daily, None
    if not records or daily.empty or all(daily[c].isna().all() for c in COLUMNS if c in daily.columns):
        reason = f" ({error})" if error else ""
        return daily, f"{symbol} için finansal veri bulunamadı{reason}: fk() gibi değerler boş, koşul sağlanmaz."
    first = daily["fin_fk"].first_valid_index()
    if first is None:
        first = min(daily[c].first_valid_index() for c in COLUMNS if daily[c].first_valid_index() is not None)
    summary = coverage(records)
    basis = "; ".join([BASIS_TEXT[b] for b in summary["basis"] if b in BASIS_TEXT]
                      + ([CURRENCY_TEXT] if scale is None else [CONVERTED_TEXT] if isinstance(scale, np.ndarray) else []))
    return daily, (f"Finansal veri ({data.get('source') or 'Yahoo'}): {pd.Timestamp(first).date().isoformat()} "
                   f"gününden itibaren, {summary['quarters']} çeyrek ve {summary['years']} yıllık dönem; {basis}. "
                   "Öncesinde finansal oranlar boş, koşul sağlanmaz.")
