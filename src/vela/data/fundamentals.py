"""Finansal tablo verisi ve temel oranlar (G-077).

Şirketlerin gelir tablosu, bilanço ve nakit akışı tablolarını Yahoo Finance
üzerinden çeker, yerelleştirir ve önbelleğe alır.

BIST hisseleri (08.12): Yahoo'da BIST tabloları eksik ya da eski (ör. THYAO'da son kayıt 2022). Bu yüzden `.IS`
sembollerinde tablolar İş Yatırım'ın mali tablo verisinden okunur (`_isyatirim_source`; anahtar istemez, KAP'a
gönderilen tabloların aynısı, TL). Okunamazsa Yahoo'ya düşülür. Sonuçta `source` alanı kaynağı yazar.
"""

import json
import math
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Callable

import pandas as pd

from vela.data.symbols import former_bist, get_symbol, is_financial, load_symbols
from vela.data.atomic import atomic_write_text
from vela.data.filenames import safe_stem
from vela.data.financial_items import ITEMS as DETAIL_ITEMS
from vela.data import money_month
from vela.data.financial_items import KIND_OF

# Sabit kalem tanımları (kod -> (Türkçe başlık, Yahoo satır adı))
ITEMS = {
    "income": [
        ("revenue", "Hasılat", "Total Revenue"),
        ("gross_profit", "Brüt kâr", "Gross Profit"),
        ("ebitda", "FAVÖK", ["EBITDA", "Normalized EBITDA"]),
        ("operating_income", "Esas faaliyet kârı", "Operating Income"),
        ("net_income", "Net kâr", "Net Income"),
        ("eps", "Hisse başı kâr", ["Diluted EPS", "Basic EPS"]),
    ],
    "balance": [
        ("total_assets", "Toplam varlıklar", "Total Assets"),
        ("total_liabilities", "Toplam yükümlülükler", "Total Liabilities Net Minority Interest"),
        ("equity", "Özkaynaklar", "Stockholders Equity"),
        ("cash", "Nakit ve benzerleri", "Cash And Cash Equivalents"),
        ("total_debt", "Toplam borç", "Total Debt"),
    ],
    "cashflow": [
        ("operating_cash_flow", "İşletme faaliyetlerinden nakit", "Operating Cash Flow"),
        ("capex", "Yatırım harcamaları", "Capital Expenditure"),
        ("free_cash_flow", "Serbest nakit akışı", "Free Cash Flow"),
    ],
}

# SEC tablosunda borcun içindeki faaliyet kiralaması (G-1072). ABD muhasebesinde bu kiralar FAVÖK'ten düşülmüştür: FAVÖK'le
# bölünen net borçtan çıkarılır (yoksa kira iki kez sayılır). UFRS'de kira FAVÖK'te yoktur, borçta kalır.
OPERATING_LEASE_ROW = "Operating Lease Liability In Debt"


def _yfinance_source(symbol: str) -> dict[str, Any]:
    """Varsayılan yfinance veri kaynağı."""
    import yfinance as yf
    ticker = yf.Ticker(symbol)
    return {
        "income_annual": ticker.income_stmt,
        "income_quarterly": ticker.quarterly_income_stmt,
        "balance_annual": ticker.balance_sheet,
        "balance_quarterly": ticker.quarterly_balance_sheet,
        "cashflow_annual": ticker.cashflow,
        "cashflow_quarterly": ticker.quarterly_cashflow,
        "info": ticker.info
    }

# ---------- İş Yatırım (BIST) ----------

ISYATIRIM_URL = "https://www.isyatirim.com.tr/_layouts/15/IsYatirim.Website/Common/Data.aspx/MaliTablo"
ISYATIRIM_HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; vela/1.0)", "Accept": "application/json"}
# Tablo biçimleri: sanayi/hizmet (konsolide), banka ve sigorta (önce konsolide, yoksa solo).
ISYATIRIM_GROUPS = ("XI_29", "UFRS_K", "UFRS")
# İş Yatırım her istekte tam 4 dönem ister (daha az dönemli istek boş döner): yıllıkta 2 × 4 yıl, çeyreklikte 3 × 4.
ANNUAL_YEARS = 8  # henüz açıklanmamış yıl boş gelir; ekranda en çok 5
QUARTER_YEARS = 3  # çeyreklikte 3 yıl × 4 çeyrek (ilk çeyreklerin farkı için önceki çeyrek de gerekir)
# G-360 (11.12 ölçüm, Yağız'ın bilgisayarı): bir istek ~10,5 sn sürüyor ya da 40 sn'de bile cevap gelmiyor. İstekler
# aynı anda gönderilir; cevapsız kalırsa 20 sn'de Yahoo'ya geçilir ve 10 dk boyunca İş Yatırım denenmez.
ISYATIRIM_TIMEOUT = 20
ISYATIRIM_WORKERS = 8
ISYATIRIM_PAUSE = 600  # sn
RATE_RETRY = timedelta(minutes=10)  # kuru okunamayan kart bu kadar sonra yenilenir (G-1242)
MARKET_RETRY = timedelta(hours=1)  # piyasa değeri gelmeyen kart bu kadar sonra yenilenir (G-1493)
MARKET_KEEP = timedelta(days=30)  # kaynak boş dönünce son piyasa değeri en çok bu kadar gösterilir (G-1493)
CARD_VERSION = 1  # özet oranların hesabı değişince artar: ekrandaki eski kayıt yenilenir (1: G-1242, G-1243)
PRICE_RATIOS = ("pe", "pb", "ev_to_ebitda", "fcf_yield", "dividend_yield")  # piyasa değeriyle hesaplanan özet oranlar
FOREIGN_RATIO = 3.0  # Yahoo PD/DD ile TL tablodaki PD/DD arasında bu kattan büyük fark: oran başka parayla (G-1191)
ISYATIRIM_VERSION = 7  # İş Yatırım rakamlarının hesabı değişince artar: ekrandaki eski kayıt yenilenir (7: G-1241)
_isyatirim_down_until = 0.0  # time.monotonic() değeri; bu ana kadar İş Yatırım atlanır
# G-375 (11.12 inceleme): site ~8 eş zamanlı istekten sonra cevap vermeyi kesiyor. Bütün program için aynı anda en çok
# `ISYATIRIM_SLOTS` istek (karşılaştırma ve arka plan yenilemeleri dahil); arka planda aynı anda en çok
# `REFRESH_SLOTS` şirket yenilenir.
ISYATIRIM_SLOTS = 6
_isyatirim_slots = threading.BoundedSemaphore(ISYATIRIM_SLOTS)
REFRESH_SLOTS = 2
_refresh_slots = threading.BoundedSemaphore(REFRESH_SLOTS)


def isyatirim_paused() -> bool:
    """İş Yatırım son bağlantı hatasından beri `ISYATIRIM_PAUSE` içinde mi (denenmez)."""
    return time.monotonic() < _isyatirim_down_until


def isyatirim_failed(exc: BaseException) -> None:
    """Bağlantı/zaman aşımı hatasında İş Yatırım'ı `ISYATIRIM_PAUSE` boyunca atla. HTTP hata kodu (404, 429, 500…)
    sitenin cevap verdiğini gösterir: sadece o istek düşer, diğer şirketler denenmeye devam eder."""
    global _isyatirim_down_until
    if isinstance(exc, OSError) and not isinstance(exc, urllib.error.HTTPError):
        _isyatirim_down_until = time.monotonic() + ISYATIRIM_PAUSE

# Kalem → İş Yatırım kalem kodlarının toplamı. Kod listesi yerine fonksiyon: başka kalemlerden hesaplanır.
# Sanayi (XI_29): kodlar ve İngilizce adları 08.12.2026'da THYAO tablosundan.
ISYATIRIM_ITEMS: dict[str, dict[str, Any]] = {
    "sanayi": {
        "revenue": ["3C"],  # Net Sales
        "gross_profit": ["3D"],  # GROSS PROFIT (LOSS)
        # FAVÖK = brüt kâr − pazarlama − genel yönetim − Ar-Ge giderleri + amortisman (diğer faaliyet gelir/giderleri hariç)
        "ebitda": ["3D", "3DA", "3DB", "3DC", "4B"],
        "operating_income": ["3DF"],  # OPERATING PROFITS (esas faaliyet kârı)
        "net_income": ["3Z"],  # Parent Shares (ana ortaklık payı)
        "total_assets": ["1BL"],
        "total_liabilities": ["2A", "2B"],  # kısa + uzun vadeli yükümlülükler
        "equity": ["2O"],  # ana ortaklığa ait özkaynaklar
        "cash": ["1AA"],
        "total_debt": ["2AA", "2AAG", "2BA", "2BB"],  # kısa ve uzun vadeli finansal borçlar
        "operating_cash_flow": ["4C"],
        "capex": ["4CAI"],
        # G-1241: İş Yatırım'ın kendi "Serbest Nakit Akım" satırı (4CB) bütün yatırım faaliyetini sayar (vadeli mevduat,
        # finansal yatırım): THYAO 2025'te 41 yerine 109 milyar TL. Öteki kaynaklarla aynı tanım: işletme nakdi + harcama.
        "free_cash_flow": lambda v: None if v.get("4C") is None else v["4C"] + v.get("4CAI", 0.0),
        "shares": ["2OA"],  # ödenmiş sermaye (TL); BIST'te pay başına nominal 1 TL → pay sayısı
        "current_assets": ["1A"],  # dönen varlıklar (G-371, ekranda yok; cari oran için)
        "current_liabilities": ["2A"],  # kısa vadeli yükümlülükler
        "retained_earnings": ["2OCE", "2OCF"],  # geçmiş yıllar + dönem kârı (G-372, Altman Z)
    },
    "banka": {  # UFRS banka biçimi (GARAN, ISCTR)
        "revenue": ["3CE"],  # toplam faaliyet gelirleri
        "operating_income": ["3CH"],  # net faaliyet kârı
        "net_income": ["3Z"],
        "total_assets": ["1Z"],
        "total_liabilities": lambda v: _diff(v.get("1Z"), v.get("2O")),  # pasif toplamı − özkaynak
        "equity": ["2O"],
        "cash": ["1A"],  # nakit değerler ve merkez bankası
        "total_debt": ["2C", "2D", "2E", "2NBA"],  # alınan krediler, para piyasaları, ihraç edilen menkul, sermaye benzeri
        "shares": ["2OA"],
    },
    "katilim": {  # UFRS katılım bankası biçimi (ALBRK, 22.12.2026): bankayla aynı kalemler, başka kodlar
        "revenue": ["3ABH"],
        "operating_income": ["3ABK"],
        "net_income": ["3Z"],
        "total_assets": ["1Z"],
        "total_liabilities": lambda v: _diff(v.get("1Z"), v.get("2O")),
        "equity": ["2O"],
        "cash": ["1A"],
        "total_debt": ["2AAC", "2AAD", "2AAE", "2ABJ"],
        "shares": ["2NA"],
    },
    "sigorta": {  # UFRS sigorta biçimi (AKGRT)
        "revenue": ["3A", "3D", "3FA"],  # hayat dışı, hayat ve emeklilik teknik gelirleri
        "operating_income": ["3K"],  # genel teknik bölüm dengesi
        "net_income": ["3Z"],
        "total_assets": ["1Z"],
        "total_liabilities": ["2I", "2MDZ"],
        "equity": ["2O"],
        "cash": ["1A"],
        "total_debt": ["2A", "2J"],  # finansal borçlar
        # G-1174: nominal sermaye (İş Yatırım, TURSG 2026/9: 20 milyar TL). Yoktu; ANHYT, ANSGR ve TURSG'nin piyasa değeri,
        # F/K'sı ve ısı haritası kutusu boş kalıyordu.
        "shares": ["2MEB"],
    },
}
# Akım kalemleri: İş Yatırım çeyrek verisi yıl başından birikimlidir; çeyreklikte bir önceki çeyrekle farkı alınır.
FLOW_KEYS = {"revenue", "gross_profit", "ebitda", "operating_income", "net_income", "operating_cash_flow", "capex",
             "free_cash_flow"}
YAHOO_NAMES = {**{key: (yahoo if isinstance(yahoo, str) else yahoo[0])
                  for items in ITEMS.values() for key, _, yahoo in items}, "eps": "Basic EPS"}
TABLE_OF = {key: table for table, items in ITEMS.items() for key, _, _ in items}
SHARES_ROW = "Ordinary Shares Number"  # Yahoo bilançosundaki pay sayısı satırı
# Ekranda gösterilmeyen, sadece nokta-zamanlı oranlar için yazılan bilanço satırları (İş Yatırım anahtarı → Yahoo adı)
HIDDEN_BALANCE = {"shares": SHARES_ROW, "current_assets": "Current Assets",  # G-371
                  "current_liabilities": "Current Liabilities", "retained_earnings": "Retained Earnings"}


# G-900 "Ayrıntılı": İş Yatırım biçimi → kalem kataloğundaki kaynak harfi
DETAIL_SOURCE = {"sanayi": "i", "banka": "k", "sigorta": "r", "katilim": "a"}
OPENING_CASH, CLOSING_CASH = "4CBK", "4CBL"
STOCK_CODES = {"4BE", "4BEA", "4BEB", CLOSING_CASH}  # 4'lü kodlarda dönem sonu değerleri: çeyreklikte farkı alınmaz


def _isyatirim_detail(style: str, values: dict[tuple[int, int], dict[str, float]],
                      previous: dict[tuple[int, int], dict[str, float] | None] | None) -> dict[str, pd.DataFrame]:
    """Bütün dolu kalemler (G-900): tablo → satırlar Türkçe kalem adı, sütunlar dönem sonu.

    Çeyreklikte (`previous`: bir önceki çeyreğin birikimi, dönemin kendi parasıyla) birikimli kalemler çeyreğe
    çevrilir; hisse başı tutarlar çevrilmez (pay sayısı değişmiş olabilir)."""
    def value(item, year: int, month: int) -> float | None:
        code = item.keys[0]
        now = values[(year, month)].get(code)
        if previous is None or month == 3 or code[0] in "12" or code in STOCK_CODES:
            return now
        before = previous.get((year, month)) or {}
        if code == OPENING_CASH:
            return before.get(CLOSING_CASH)
        return None if item.kind == "per_share" else _diff(now, before.get(code))

    rows: dict[str, dict[str, dict]] = {table: {} for table in ITEMS}
    for year, month in sorted(p for p, raw in values.items() if raw):
        end = pd.Timestamp(year, month, 1) + pd.offsets.MonthEnd(0)
        for item in DETAIL_ITEMS[DETAIL_SOURCE[style]]:
            rows[item.table].setdefault(item.title, {})[end] = value(item, year, month)
    return {table: pd.DataFrame(data).T.astype(float) if data else pd.DataFrame() for table, data in rows.items()}


INFLATION_START = 2024  # İş Yatırım'ın büyüttüğü ilk yıl (22.12.2026 ölçümü: 2022 ve 2023 yıllıkları olduğu gibi)
MIN_SCALE, MAX_SCALE = 1.01, 3.0
SCALE_TOLERANCE = 0.03  # katsayının iki ölçüsü arasında izin verilen fark (KORDS 2025: %0,8)
UNSCALED_CODES = {"2OA", "2MEB"}  # ödenmiş sermaye büyütülmeden gelir (pay sayısı)
MONEY_KINDS = ("money", "per_share")  # para ayına göre çevrilen kalem türleri (pay sayısı ve oran çevrilmez)


def _merged(*tables: dict[tuple[int, int], dict[str, float]]) -> dict[tuple[int, int], dict[str, float]]:
    return {period: raw for values in tables for period, raw in values.items() if raw}


def _openings(merged: dict[tuple[int, int], dict[str, float]], year: int) -> list[float]:
    """Yılın ara dönemlerinde yazan dönem başı nakitler."""
    return [v for month in (3, 6, 9) if (v := merged.get((year, month), {}).get(OPENING_CASH))]


def _undo_annual_scale(*tables: dict[tuple[int, int], dict[str, float]]) -> dict[int, float]:
    """Yanlış büyütülmüş yıllıkları yerinde düzeltir (G-950); yıl → geri alınan katsayı.

    İş Yatırım son yılların 12 aylık rakamlarını tüketici enflasyonuyla bugüne taşıyor. Enflasyon muhasebesi
    kullanmayan (parası dolar/avro olan) şirkette ara dönemler taşınmadığı için yıl ve 4. çeyrek yanlış çıkıyordu:
    THYAO 2025 satışı 955 yerine 1.188 milyar. Böyle şirket, dönem başı nakdinin (4CBK) 3, 6 ve 9 ayda aynı
    kalmasından tanınır; enflasyon muhasebesinde bu sayı her çeyrek büyür. Katsayı, yıl sonu nakdinin (4CBL) sonraki
    raporun dönem başı nakdine oranıdır (22.12.2026 ölçümü: 100 hissenin 9'u, 2024 ve 2025).
    """
    merged = _merged(*tables)

    def cash(year: int, month: int, code: str) -> float | None:
        return merged.get((year, month), {}).get(code) or None

    years = sorted({year for year, _ in merged}, reverse=True)
    flat = money_month.flat_years({year: _openings(merged, year) for year in years})
    scales: dict[int, float] = {}
    for year in years:
        if year < INFLATION_START or not money_month.is_flat(flat, year):
            continue
        closing, following = cash(year, 12, CLOSING_CASH), _openings(merged, year + 1)
        annual_opening, within = cash(year, 12, OPENING_CASH), _openings(merged, year)
        next_opening = cash(year + 1, 12, OPENING_CASH)
        by_closing = closing / following[0] if closing and following else None
        by_opening = annual_opening / within[-1] if annual_opening and within else None
        if by_closing and by_opening and abs(by_closing / by_opening - 1) > SCALE_TOLERANCE:
            continue  # iki ölçü tutmuyor: nakit yeniden sınıflanmış olabilir, rakam olduğu gibi kalır
        scale = by_closing or by_opening
        if scale is None and closing and next_opening:  # çeyreği istenmeyen eski yıl: sonraki yılın düzeltilmiş nakdi
            scale = closing / (next_opening / scales.get(year + 1, 1.0))
        if scale and MIN_SCALE < scale < MAX_SCALE:
            scales[year] = scale
    for values in tables:
        for year, scale in scales.items():
            raw = values.get((year, 12))
            if raw:
                values[(year, 12)] = {code: v if code in UNSCALED_CODES else v / scale for code, v in raw.items()}
    return scales


def _yahoo_detail(table: str, frame: pd.DataFrame) -> pd.DataFrame:
    """Yahoo tablosunun bütün satırları Türkçe adla, katalog sırasında; katalogda olmayan satır kendi adıyla sonda."""
    if frame.empty:
        return frame
    titles = {item.keys[0]: item.title for item in DETAIL_ITEMS["y"] if item.table == table}
    known = [name for name in titles if name in frame.index]
    return frame.loc[known + [name for name in frame.index if name not in titles]].rename(index=titles)


def _diff(a: float | None, b: float | None) -> float | None:
    return a - b if a is not None and b is not None else None


def _isyatirim_number(text: Any) -> float | None:
    try:
        number = float(text)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(number) else number


def _isyatirim_fetch(params: dict[str, Any]) -> dict[str, Any]:
    url = ISYATIRIM_URL + "?" + urllib.parse.urlencode(params)
    request = urllib.request.Request(url, headers=ISYATIRIM_HEADERS)
    with _isyatirim_slots, urllib.request.urlopen(request, timeout=ISYATIRIM_TIMEOUT) as response:  # noqa: S310
        return json.loads(response.read().decode("utf-8-sig"))


def _isyatirim_format(codes: set[str]) -> str:
    if "1BL" in codes:
        return "sanayi"
    if "3CE" in codes:
        return "banka"
    if "3K" in codes:
        return "sigorta"
    if "3ABH" in codes:
        return "katilim"
    raise ValueError("İş Yatırım: tablo biçimi tanınmadı.")


def _period_end(period: tuple[int, int]) -> str:
    return (pd.Timestamp(*period, 1) + pd.offsets.MonthEnd(0)).date().isoformat()


def isyatirim_tables(
    company: str,
    fetch: Callable[[dict[str, Any]], dict[str, Any]] = _isyatirim_fetch,
    today: date | None = None,
    annual_years: int | None = None,
    quarter_years: int | None = None,
) -> dict[str, Any]:
    """İş Yatırım mali tabloları → `_yfinance_source` biçiminde tablolar (satırlar Yahoo adlarıyla, sütunlar dönem sonu).

    Her istek en çok 4 dönem alır. Çeyrek akım kalemleri birikimden çeyreğe çevrilir (Ç2 = 6 ay − 3 ay); önceki
    çeyrek yoksa boş kalır. Hisse başı kâr = net kâr / ödenmiş sermaye (pay başı nominal 1 TL).
    Şirket hiçbir biçimde bulunamazsa `LookupError`.
    """
    today = today or date.today()
    annual_years = annual_years or ANNUAL_YEARS  # nokta-zamanlı geçmiş (G-284) daha uzun ister
    quarter_years = quarter_years or QUARTER_YEARS
    annual = [(year, 12) for year in range(today.year - annual_years + 1, today.year + 1)]
    quarterly = [(year, month) for year in range(today.year - quarter_years + 1, today.year + 1)
                 for month in (3, 6, 9, 12)]

    def request(group: str, periods: list[tuple[int, int]]) -> list[dict[str, Any]]:
        params: dict[str, Any] = {"companyCode": company, "exchange": "TRY", "financialGroup": group}
        for i, (year, month) in enumerate(periods, start=1):
            params[f"year{i}"], params[f"period{i}"] = year, month
        answer = fetch(params)
        if not isinstance(answer, dict) or answer.get("ok") is False:
            raise ValueError(f"İş Yatırım: cevap beklenen biçimde değil ({company}).")
        return answer.get("value") or []

    def collect(parts: list[tuple[list[tuple[int, int]], list[dict]]]) -> dict:
        values: dict[tuple[int, int], dict[str, float]] = {}
        for chunk, rows in parts:
            for p in chunk:
                values.setdefault(p, {})
            for row in rows:
                for i, p in enumerate(chunk, start=1):
                    number = _isyatirim_number(row.get(f"value{i}"))
                    if number is not None:
                        values[p][str(row.get("itemCode"))] = number
        return values

    older = annual[:-4]
    rest = [("annual", older[i:i + 4]) for i in range(0, len(older), 4)]
    rest += [("quarterly", quarterly[i:i + 4]) for i in range(0, len(quarterly), 4)]
    latest = annual[-4:][::-1]  # bu yıl, geçen yıl, ...

    # G-360: biçim yoklamaları ve en olası biçimin (sanayi) kalan istekleri aynı anda gider; şirket başka biçimdeyse
    # o biçimin kalanı ikinci turda istenir.
    from concurrent.futures import ThreadPoolExecutor
    pool = ThreadPoolExecutor(max_workers=ISYATIRIM_WORKERS)
    try:
        probes = {candidate: pool.submit(request, candidate, latest) for candidate in ISYATIRIM_GROUPS}

        def submit_rest(name: str) -> list:
            return [(kind, chunk, pool.submit(request, name, chunk)) for kind, chunk in rest]
        guessed = submit_rest(ISYATIRIM_GROUPS[0])

        # Grup seçimi: en yeni yılı dolu olan grup (ör. AKGRT'de konsolide tablo 2023'te kalmış, solo güncel).
        # Eşitlikte sıradaki ilk grup (sanayi, sonra konsolide).
        group = first_rows = None
        best = len(latest)
        for candidate in ISYATIRIM_GROUPS:
            rows = probes[candidate].result()
            filled = [i for i in range(len(latest))
                      if any(_isyatirim_number(row.get(f"value{i + 1}")) is not None for row in rows)]
            if filled and filled[0] < best:
                group, first_rows, best = candidate, rows, filled[0]
        if group is None:
            raise LookupError(f"İş Yatırım'da {company} için mali tablo yok.")
        if group != ISYATIRIM_GROUPS[0]:
            for _, _, job in guessed:
                job.cancel()  # henüz gönderilmemiş tahmin istekleri gitmesin
        jobs = guessed if group == ISYATIRIM_GROUPS[0] else submit_rest(group)
        answers = [(kind, chunk, job.result()) for kind, chunk, job in jobs]
    finally:  # hata olursa sıradaki istekler gönderilmez; gönderilmiş olanlar beklenmez
        pool.shutdown(wait=False, cancel_futures=True)
    style = _isyatirim_format({str(row.get("itemCode")) for row in first_rows})
    items = ISYATIRIM_ITEMS[style]

    def item_values(raw: dict[str, float]) -> dict[str, float | None]:
        out: dict[str, float | None] = {}
        for key, rule in items.items():
            if callable(rule):
                out[key] = rule(raw)
            else:
                found = [raw[code] for code in rule if code in raw]
                out[key] = sum(found) if found else None
        return out

    def frames(values: dict[tuple[int, int], dict[str, float]], before: dict | None) -> dict[str, pd.DataFrame]:
        per_period = {p: item_values(raw) for p, raw in values.items() if raw}
        if before is not None:  # birikimli akımlar → çeyrek
            discrete = {}
            for (year, month), row in per_period.items():
                previous = item_values(before[(year, month)]) if before.get((year, month)) else None
                fixed = dict(row)
                for key in FLOW_KEYS:
                    if month > 3:
                        fixed[key] = _diff(row.get(key), previous.get(key)) if previous else None
                discrete[(year, month)] = fixed
            per_period = discrete
        for row in per_period.values():
            shares = row.get("shares")
            row["eps"] = row["net_income"] / shares if row.get("net_income") is not None and shares else None
        tables: dict[str, dict[str, dict[pd.Timestamp, float | None]]] = {t: {} for t in ITEMS}
        for (year, month), row in sorted(per_period.items()):
            end = pd.Timestamp(year, month, 1) + pd.offsets.MonthEnd(0)
            for key, yahoo in YAHOO_NAMES.items():
                tables[TABLE_OF[key]].setdefault(yahoo, {})[end] = row.get(key)
            # Pay sayısı (ödenmiş sermaye) ve dönen kalemler ekranda gösterilmez; nokta-zamanlı oranlar için (G-284, G-371)
            for key, yahoo in HIDDEN_BALANCE.items():
                tables["balance"].setdefault(yahoo, {})[end] = row.get(key)
        out = {}
        for table, rows in tables.items():
            frame = pd.DataFrame(rows).T if rows else pd.DataFrame()
            if not frame.empty:
                frame = frame.astype(float).dropna(axis=1, how="all")
            out[table] = frame
        return out

    annual_values = collect([(latest, first_rows)] + [(c, r) for k, c, r in answers if k == "annual"])
    quarter_values = collect([(c, r) for k, c, r in answers if k == "quarterly"])
    if style == "sanayi":
        _undo_annual_scale(annual_values, quarter_values)
    # G-951: hangi rakam hangi ayın parasıyla; çeyrek, önceki birikim aynı paraya çevrilerek bulunur.
    merged = _merged(annual_values, quarter_values)
    flat = money_month.flat_years({year: _openings(merged, year) for year in {y for y, _ in merged}})
    months = money_month.flow_months(set(merged), flat if style == "sanayi" else {})
    before = money_month.previous_totals(quarter_values, months, STOCK_CODES)
    annual_frames, quarter_frames = frames(annual_values, None), frames(quarter_values, before)
    detail = {f"detail_{table}_{suffix}": frame for suffix, values in (("annual", annual_values), ("quarterly", quarter_values))
              for table, frame in _isyatirim_detail(style, values, before if suffix == "quarterly" else None).items()}
    return {
        **detail,
        "money": {_period_end(p): {"flow": flow, "balance": money_month.balance_month(p, flow)}
                  for p, flow in sorted(months.items()) if flow},
        "income_annual": annual_frames["income"], "balance_annual": annual_frames["balance"],
        "cashflow_annual": annual_frames["cashflow"], "income_quarterly": quarter_frames["income"],
        "balance_quarterly": quarter_frames["balance"], "cashflow_quarterly": quarter_frames["cashflow"],
        "info": {"financialCurrency": "TRY"}, "source": "İş Yatırım", "group": group,
    }


def _yahoo_info(symbol: str) -> dict[str, Any]:
    try:
        import yfinance as yf
        info = yf.Ticker(symbol).info
        return info if isinstance(info, dict) else {}
    except Exception:  # oranlar gelmese de tablolar gösterilsin
        return {}


def _bist_source(symbol: str) -> dict[str, Any]:
    """BIST hissesi: tablolar İş Yatırım'dan, piyasa oranları (piyasa değeri, F/K, PD/DD) Yahoo'dan (aynı anda).
    İş Yatırım okunamazsa bütün veri Yahoo'dan gelir. Bağlantı/zaman aşımı hatasında `ISYATIRIM_PAUSE` boyunca
    İş Yatırım hiç denenmez (G-360: her şirkette 20 sn beklenmesin)."""
    if isyatirim_paused():
        return {**_yfinance_source(symbol), "source": "Yahoo"}
    from concurrent.futures import ThreadPoolExecutor
    pool = ThreadPoolExecutor(max_workers=1)
    info = pool.submit(_yahoo_info, symbol)
    try:
        raw = isyatirim_tables(symbol.removesuffix(".IS"))
        yahoo = info.result()
        # `reportedCurrency` (G-1191): şirketin kendi rapor parası (THYAO dolar, PGSUS avro); Yahoo'nun hazır oranları onunla
        raw["info"] = {**yahoo, "financialCurrency": "TRY", "reportedCurrency": yahoo.get("financialCurrency")}
        return raw
    except (ValueError, LookupError, OSError) as exc:  # zaman aşımı (TimeoutError) ve HTTP hataları dahil
        isyatirim_failed(exc)
        info.cancel()  # Yahoo tablosu şirket bilgisini kendisi alır; yarım kalan istek beklenmez
    finally:
        pool.shutdown(wait=False)
    return {**_yfinance_source(symbol), "source": "Yahoo"}


# ---------- Özet oranlar (G-203) ----------

GROWTH_KEYS = ("revenue", "net_income")


def _number(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(number) or math.isinf(number) else number


def _ratio(a: float | None, b: float | None) -> float | None:
    return a / b if a is not None and b not in (None, 0) else None


def _positive_ratio(a: float | None, b: float | None) -> float | None:
    """Payda eksiyse (zarar, eksi FAVÖK) kat anlamsız: boş."""
    return a / b if a is not None and b is not None and b > 0 else None


def _dividend_yield(symbol: str, info: dict[str, Any]) -> float | None:
    """Yahoo'nun temettü verimi; güvenilmediği yerde None ve sayfa `/api/events`'teki verimi yazar (G-1244).

    Londra'da sterlin temettü peni fiyata bölünüyor (100 kat küçük); ALV, BIMAS, FROTO, GARAN temettü öderken 0 geliyor."""
    value = _number(info.get("trailingAnnualDividendYield"))
    return None if symbol.upper().endswith(".L") else value or None


def _in_table_money(market_cap: float | None, info: dict[str, Any], table: str | None,
                    read_fx: Callable[[str], pd.DataFrame] | None) -> float | None:
    """Piyasa değeri tablonun para biriminde, son kurla (G-1242). SHEL.L'de sterlin piyasa değeri dolar nakit akışına
    bölünüyor, verim %8 yerine %11 çıkıyordu. Yahoo'nun piyasa değeri Londra'da peni değil sterlindir. Bu para biriminin kuru tanımlı
    değilse None; kur o an okunamadıysa ValueError."""
    from vela.data import chart_currency

    price = info.get("currency")
    price = "GBP" if price in ("GBp", "GBX", "GBx") else price
    if market_cap is None or not price or not table or price == table:
        return market_cap
    if read_fx is None or any(c != "USD" and c not in chart_currency.FX_SYMBOLS for c in (price, table)):
        return None
    rate = chart_currency.daily_factor({"currency": price}, table, read_fx)
    return market_cap * float(rate.iloc[-1]) if rate is not None and len(rate) else None


def _change(new: float | None, old: float | None) -> float | None:
    """Yüzde değişim; eski değer sıfır ya da eksiyse (zarardan çıkış) anlamsız: boş."""
    return new / old - 1 if new is not None and old is not None and old > 0 else None


def _quarter_index(ts: Any) -> int:
    ts = pd.Timestamp(ts)
    return ts.year * 4 + (ts.month - 1) // 3


def _latest_values(rows: dict[str, list], dates: list, period: str, columns: list[str]):
    """Oranların dayanağı: (akış kalemleri, bilanço kalemleri, dayanak). Yıllıkta son yıl; çeyreklikte son 4 çeyreğin
    toplamı ve son çeyreğin bilançosu. Art arda 4 çeyrek yoksa (ya da sütun yoksa) hepsi boş, dayanak None."""
    if not dates:
        return {}, {}, None
    if period == "annual":
        flows = {key: rows[key][-1] for key in FLOW_KEYS if key in rows}
        basis = {"kind": "annual", "from": columns[-1], "to": columns[-1]}
    else:
        last = [_quarter_index(d) for d in dates[-4:]]
        if len(last) < 4 or last != list(range(last[0], last[0] + 4)):
            return {}, {}, None
        flows = {}
        for key in FLOW_KEYS:
            values = rows.get(key, [None])[-4:]
            flows[key] = sum(values) if len(values) == 4 and all(v is not None for v in values) else None
        basis = {"kind": "ttm", "from": columns[-4], "to": columns[-1]}
    balances = {key: rows[key][-1] for table, items in ITEMS.items() if table == "balance" for key, _, _ in items}
    return flows, balances, basis


def _table_ratios(flows: dict, balances: dict, market_cap: float | None,
                  operating_lease: float | None = None) -> dict[str, float | None]:
    revenue, ebitda = flows.get("revenue"), flows.get("ebitda")
    net_income = flows.get("net_income")
    equity, debt, cash = balances.get("equity"), balances.get("total_debt"), balances.get("cash")
    net_debt = debt - (operating_lease or 0.0) - cash if debt is not None and cash is not None else None
    enterprise = market_cap + net_debt if market_cap is not None and net_debt is not None else None
    return {
        "gross_margin": _ratio(flows.get("gross_profit"), revenue),
        "ebitda_margin": _ratio(ebitda, revenue),
        "operating_margin": _ratio(flows.get("operating_income"), revenue),
        "net_margin": _ratio(net_income, revenue),
        "roe": _ratio(net_income, equity),
        "debt_to_equity": _ratio(debt, equity),
        "net_debt_to_ebitda": _positive_ratio(net_debt, ebitda),
        "ev_to_ebitda": _positive_ratio(enterprise, ebitda),
        "fcf_yield": _ratio(flows.get("free_cash_flow"), market_cap),
    }


def _growth_series(values: list, dates: list, period: str) -> list[float | None]:
    """Her sütunun bir yıl önceki dönemine göre değişimi (yıllıkta önceki yıl, çeyreklikte geçen yılın aynı çeyreği)."""
    if period == "annual":
        index = {pd.Timestamp(d).year: i for i, d in enumerate(dates)}
        previous = [index.get(pd.Timestamp(d).year - 1) for d in dates]
    else:
        index = {_quarter_index(d): i for i, d in enumerate(dates)}
        previous = [index.get(_quarter_index(d) - 4) for d in dates]
    return [None if j is None else _change(values[i], values[j]) for i, j in enumerate(previous)]


def _format_col(ts: Any, period: str) -> str:
    """Tarihi dönem etiketine çevirir."""
    ts = pd.Timestamp(ts)
    if period == "annual":
        return str(ts.year)
    q = (ts.month - 1) // 3 + 1
    return f"{ts.year} Ç{q}"

_fetch_locks: dict[str, threading.Lock] = {}
_fetch_locks_guard = threading.Lock()
_refreshing: set[str] = set()  # arka planda yenilenen şirketler (iki dönem tek indirmede yazılır)


def _sec_version() -> int:
    from vela.data import sec_financials  # o modül buradan içe aktarır
    return sec_financials.RECORDS_VERSION


def _cache_state(path: Path, symbol: str, max_age_days: float) -> tuple[dict | None, bool]:
    """(kayıt, taze mi). Biçimi eski kayıt yok sayılır: 08.12 öncesi kayıtlarda kaynak yok (BIST için eski Yahoo
    tablosu), G-203 öncesi kayıtlarda büyüme yok. G-900 öncesi kayıtta ayrıntı yok: taze sayılmaz ama özeti geçerlidir. İş Yatırım'a ulaşılamadığında Yahoo'dan gelen BIST kaydı 1 gün
    taze sayılır (G-360): ertesi gün İş Yatırım yeniden denenir."""
    if not path.is_file():
        return None, False
    try:
        mtime = datetime.fromtimestamp(path.stat().st_mtime)
        cached = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None, False
    if not isinstance(cached, dict) or any(field not in cached for field in ("source", "growth")):
        return None, False
    if cached.get("card_version") != CARD_VERSION:
        return cached, False  # G-1242: oranlar karışık para birimiyle hesaplanmış olabilir
    if cached.get("columns") and "ends" not in cached:
        return cached, False  # G-1886: dönem sonu günleri yok; aralıkta bitmeyen mali yıl yanlış günün kuruyla çevrilirdi
    if symbol.upper().endswith(".IS") and cached.get("source") == "Yahoo":
        max_age_days = min(max_age_days, 1)
    if cached.get("source") == "İş Yatırım" and cached.get("isyatirim_version") != ISYATIRIM_VERSION:
        return cached, False  # G-950: yanlış büyütülmüş yıllık olabilir; süresi dolmadan yenilenir
    if cached.get("source") == "SEC" and cached.get("sec_version") != _sec_version():
        return cached, False  # G-1072: borç eski tanımla
    limit = timedelta(days=max_age_days)
    if cached.get("rate_failed"):
        limit = min(limit, RATE_RETRY)
    elif cached.get("market_from") or (cached.get("stats") or {}).get("market_cap") is None:
        limit = min(limit, MARKET_RETRY)  # G-1493: Yahoo o an boş dönmüş; eski sürümün boş kartı da böyle toparlanır
    return cached, "detail" in cached and datetime.now() - mtime < limit


def get_financials(
    symbol: str,
    period: str = "annual",
    source: Callable[[str], dict[str, Any]] | None = None,
    cache_dir: str | Path | None = None,
    max_age_days: int = 7,
    symbols_path: str | Path | None = None,
    stale_ok: bool = False,
    full_history: bool = False,
    read_fx: Callable[[str], pd.DataFrame] | None = None,
) -> dict[str, Any]:
    """Hissenin finansal tablolarını ve özet oranlarını döndürür.

    `read_fx`: kur mumları; tablosu fiyatından başka para biriminde olan şirkette piyasa değeri çevrilir.
    `full_history`: kaynaktaki bütün dönemler (G-287; ABD'de SEC ile 2009'dan beri). Varsayılan görünüm son 5 yıl /
    8 çeyrek.

    Hisse olmayan varlıklar için 'available: False' döner. Sonuçlar yerel dosya sisteminde önbelleğe alınır; bir
    indirme iki dönemin (yıllık ve çeyreklik) kaydını birden yazar. `stale_ok`: süresi geçmiş kayıt beklemeden
    (`stale: True` ile) döner, yenisi arka planda indirilir (G-360). Aynı şirket aynı anda bir kez indirilir.
    """
    if period not in ("annual", "quarterly"):
        raise ValueError(f"Geçersiz dönem: {period}")

    info_dict = get_symbol(symbol, symbols_path)
    if info_dict["asset_class"] != "hisse":
        class_name = info_dict["asset_class"].capitalize()
        msg = f"{class_name} için finansal tablo yok."
        return {
            "symbol": symbol,
            "available": False,
            "asset_class": info_dict["asset_class"],
            "message": msg
        }

    cache_dir = Path(".cache/finansallar") if cache_dir is None else Path(cache_dir)
    cache_path = cache_dir / _cache_name(symbol, period, full_history)
    cached, fresh = _cache_state(cache_path, symbol, max_age_days)
    if fresh:
        return cached
    if cached is not None and "detail" not in cached:
        # G-900: ayrıntı ilk açılışta görünsün diye beklenir; kaynağa ulaşılamazsa kayıtlı özet gösterilir.
        try:
            return _download(symbol, info_dict, source, cache_dir, period, max_age_days, full_history, read_fx)
        except Exception:
            if stale_ok:
                return _stale_copy(cached)
            raise
    if cached is not None and stale_ok:
        key = str(cache_dir.resolve() / safe_stem(symbol))
        queued = cache_path.stat().st_mtime
        with _fetch_locks_guard:
            start = key not in _refreshing
            _refreshing.add(key)
        if start:
            def refresh() -> None:
                try:
                    with _refresh_slots:
                        # Sırada beklerken başka istek (ör. öbür dönem, ön plan) yenilediyse tekrar indirilmez.
                        if cache_path.is_file() and cache_path.stat().st_mtime != queued:
                            return
                        _download(symbol, info_dict, source, cache_dir, period, 0, full_history, read_fx)
                except Exception:  # eski kayıt gösterilmeye devam eder; sonraki açılışta yeniden denenir
                    pass
                finally:
                    with _fetch_locks_guard:
                        _refreshing.discard(key)
            threading.Thread(target=refresh, name=f"finansal-{symbol}", daemon=True).start()
        return _stale_copy(cached)
    return _download(symbol, info_dict, source, cache_dir, period, max_age_days, full_history, read_fx)


def _stale_copy(cached: dict) -> dict:
    """Yenisi inene kadar gösterilen eski kayıt. Oran hesabı o günden beri değiştiyse fiyatlı oranlar yanlış olabilir:
    boş döner (G-1369)."""
    old = {**cached, "stale": True}
    if cached.get("card_version") != CARD_VERSION:
        old["stats"] = {**cached.get("stats", {}), **dict.fromkeys(PRICE_RATIOS)}
    return old


def _cache_name(symbol: str, period: str, full_history: bool = False) -> str:
    return f"{safe_stem(symbol)}_{period}{'_tum' if full_history else ''}.json"


def _us_source(symbol: str) -> dict[str, Any]:
    """ABD hissesi (G-287): tablolar SEC'ten (iletişim bilgisi girilmişse; 2009'dan beri, şirketin ilk beyanı),
    piyasa oranları Yahoo'dan. SEC okunamazsa ya da bilgi yoksa bütün veri Yahoo'dan."""
    from vela.data import sec_financials
    if sec_financials.available():
        try:
            raw = sec_financials.tables(symbol)
            raw["info"] = {**_yahoo_info(symbol), "financialCurrency": "USD"}
            return raw
        except (OSError, ValueError, LookupError):
            pass
    return _yfinance_source(symbol)


def _default_fetch(symbol: str) -> Callable[[str], dict[str, Any]]:
    if symbol.upper().endswith(".IS"):
        return _bist_source
    from vela.data.sec_edgar import US_EXCHANGES
    try:
        exchange = get_symbol(symbol).get("exchange")
    except KeyError:
        exchange = None
    return _us_source if exchange in US_EXCHANGES else _yfinance_source


def _download(symbol: str, info_dict: dict, source: Callable | None, cache_dir: Path, period: str,
              max_age_days: float, full_history: bool = False,
              read_fx: Callable[[str], pd.DataFrame] | None = None) -> dict[str, Any]:
    """Kaynaktan bir kez okur, iki dönemin sonucunu yazar. Aynı şirketi bekleyen ikinci istek önbellekten alır."""
    with _fetch_locks_guard:
        lock = _fetch_locks.setdefault(str(cache_dir.resolve() / safe_stem(symbol)), threading.Lock())
    with lock:
        cached, fresh = _cache_state(cache_dir / _cache_name(symbol, period, full_history), symbol, max_age_days)
        if fresh:  # beklerken başka istek indirdi
            return cached
        fetch = source or _default_fetch(symbol)
        raw = fetch(symbol)
        if not isinstance(raw.get("info"), dict):  # Yahoo şirket bilgisini bazen boş (None) döndürüyor
            raw = {**raw, "info": {}}
        # Varsayılan görünüm iki dönemi yazar; "Tüm geçmiş" istenince aynı indirmeden bütün dönemli kayıtlar da yazılır.
        views = (False, True) if full_history else (False,)
        last = {name: _last_market(cache_dir, symbol, name, raw.get("source", "Yahoo")) for name in ("annual", "quarterly")}
        results = {(name, full): _keep_market(_build(symbol, info_dict, raw, name, full, read_fx), last[name], raw["info"])
                   for name in ("annual", "quarterly") for full in views}
        cache_dir.mkdir(parents=True, exist_ok=True)
        for (name, full), result in results.items():
            atomic_write_text(cache_dir / _cache_name(symbol, name, full), json.dumps(result, ensure_ascii=False))
        return results[(period, full_history)]


def _last_market(cache_dir: Path, symbol: str, period: str, source: str) -> dict | None:
    """Bu dönemin piyasa değeri dolu en yeni kaydı ("Tüm geçmiş" kaydı ile varsayılan kayıt aynı değerleri taşır);
    `market_from` o değerin alındığı gün. Tabloları başka kaynaktan gelen kayıt sayılmaz: para birimi farklı olabilir."""
    found = []
    for full in (False, True):
        path = cache_dir / _cache_name(symbol, period, full)
        old, _ = _cache_state(path, symbol, 0)
        if (old is None or old.get("card_version") != CARD_VERSION or old["source"] != source
                or (old.get("stats") or {}).get("market_cap") is None):
            continue
        taken = old.get("market_from") or datetime.fromtimestamp(path.stat().st_mtime).date().isoformat()
        found.append({**old, "market_from": taken})
    return max(found, key=lambda old: old["market_from"], default=None)


def _keep_market(result: dict[str, Any], old: dict | None, info: dict) -> dict[str, Any]:
    """Kaynak piyasa değerini boş döndürdüyse önceki kaydın değeri ve fiyatlı oranları kalır; `MARKET_KEEP`'ten
    eskiyse kart boş kalır (G-1493)."""
    if result["stats"]["market_cap"] is not None or old is None:
        return result
    if datetime.now() - datetime.fromisoformat(old["market_from"]) > MARKET_KEEP:
        return result
    kept = {key: old["stats"].get(key) for key in ("market_cap", *PRICE_RATIOS) if result["stats"].get(key) is None}
    # Boş cevapta tablonun para birimi de gelmez (AZN.L sterlin sanılırdı): önceki kayıttaki kalır.
    currency = info.get("financialCurrency") or old["currency"]
    return {**result, "currency": currency, "stats": {**result["stats"], **kept}, "market_from": old["market_from"]}


def _newest_equity(raw: dict[str, Any]) -> float | None:
    """Yıllık ve çeyreklik bilançoların en yenisindeki özkaynak (o bilançonun kendi parasıyla)."""
    found: dict[pd.Timestamp, float] = {}
    for table in (raw.get("balance_annual"), raw.get("balance_quarterly")):
        if isinstance(table, pd.DataFrame) and "Stockholders Equity" in table.index:
            values = pd.to_numeric(table.loc["Stockholders Equity"], errors="coerce").dropna()
            found.update({pd.Timestamp(day): float(value) for day, value in values.items()})
    return found[max(found)] if found else None


def _drop_empty_periods(result: dict[str, Any]) -> None:
    """Hiçbir tablosunda değeri olmayan dönemin sütununu çıkarır (G-1497: SAP'de 2021 sütunu bütünüyle boştu)."""
    tables = [row for name in ITEMS for row in result[name]] + [row for rows in result["detail"].values() for row in rows]
    kept = [i for i in range(len(result["columns"])) if any(row["values"][i] is not None for row in tables)]
    if len(kept) == len(result["columns"]):
        return
    for row in tables:
        row["values"] = [row["values"][i] for i in kept]
    result["columns"] = [result["columns"][i] for i in kept]
    result["ends"] = [result["ends"][i] for i in kept]
    result["growth"] = {key: [values[i] for i in kept] if values else values for key, values in result["growth"].items()}


def _build(symbol: str, info_dict: dict, raw: dict[str, Any], period: str, full_history: bool = False,
           read_fx: Callable[[str], pd.DataFrame] | None = None) -> dict[str, Any]:
    """Kaynağın tablolarından bir dönemin (yıllık/çeyreklik) sonucunu kurar."""
    def get_df(key: str) -> pd.DataFrame:
        df = raw.get(f"{key}_{period}")
        if df is None or (isinstance(df, pd.DataFrame) and df.empty):
            return pd.DataFrame()
        # Sütunları tarihe çevir, sırala (eskiden yeniye) ve sınırla
        df.columns = pd.to_datetime(df.columns)
        df = df.sort_index(axis=1)
        if full_history:
            return df
        limit = 5 if period == "annual" else 8
        return df.iloc[:, -limit:]

    dfs = {
        "income": get_df("income"),
        "balance": get_df("balance"),
        "cashflow": get_df("cashflow")
    }

    # Ortak sütun etiketleri
    all_dates = pd.DatetimeIndex([])
    for df in dfs.values():
        if not df.empty:
            all_dates = all_dates.union(df.columns)
    # Tablolar farklı yılları kapsayabilir (ör. bilanço bir yıl eski): birleşim de 5/8 sütunla sınırlı.
    all_dates = sorted(all_dates) if full_history else sorted(all_dates)[-(5 if period == "annual" else 8):]
    columns = [_format_col(d, period) for d in all_dates]

    def get_row_values(df: pd.DataFrame, yahoo_key: str | list[str]) -> list[float | None]:
        if df.empty:
            return [None] * len(all_dates)
        keys = [k for k in ([yahoo_key] if isinstance(yahoo_key, str) else yahoo_key) if k in df.index]
        if not keys:
            return [None] * len(all_dates)
        row = df.loc[keys[0]]
        for k in keys[1:]:  # dönem dönem: ilk satırın boş kaldığı dönemde sıradaki (G-1244: Yahoo'da FAVÖK hep "–" idi)
            row = pd.to_numeric(row, errors="coerce").combine_first(pd.to_numeric(df.loc[k], errors="coerce"))

        res = []
        for d in all_dates:
            if d in row.index:
                val = row[d]
                if val is None or (isinstance(val, float) and math.isnan(val)):
                    res.append(None)
                else:
                    res.append(float(val))
            else:
                res.append(None)
        return res

    # G-951: enflasyon muhasebesinde sütunlar farklı ayların parasıyla gelir; hepsi son sütunun kendi ayına çevrilir
    # (son dönem açıklandığı gibi kalır, toplam ve büyüme aynı parayla hesaplanır).
    money = raw.get("money") or {}
    ends = [pd.Timestamp(d).date().isoformat() for d in all_dates]
    money_of = ends[-1][:7] if any(end in money for end in ends) else None

    unscaled = {item.title for item in DETAIL_ITEMS["i"] if item.keys[0] in UNSCALED_CODES}

    def in_one_money(values: list[float | None], table: str, title: str = "") -> list[float | None]:
        if money_of is None or KIND_OF.get((table, title), "money") not in MONEY_KINDS or title in unscaled:
            return values
        side = "balance" if table == "balance" else "flow"
        return [money_month.convert(value, (money.get(end) or {}).get(side) or end[:7], money_of)
                for value, end in zip(values, ends, strict=True)]

    # G-953: enflasyon muhasebesi yapmayan BIST şirketinde (THYAO, banka) rakam nominal kalır, büyüme arındırılır.
    deflate = bool(raw.get("source") == "İş Yatırım" and money_of is None and ends
                   and ends[-1] >= f"{money_month.FIRST_ANNUAL}-12-01")

    result: dict[str, Any] = {
        "symbol": symbol,
        "available": True,
        "money_month": money_of,
        "real_growth": deflate,  # rakamlar nominal, büyüme enflasyondan arındırılmış
        "currency": raw.get("info", {}).get("financialCurrency", info_dict["currency"]),
        "source": raw.get("source", "Yahoo"),
        "sec_version": _sec_version() if raw.get("source") == "SEC" else None,
        "isyatirim_version": ISYATIRIM_VERSION if raw.get("source") == "İş Yatırım" else None,
        "card_version": CARD_VERSION,
        "period": period,
        "columns": columns,
        "ends": ends,
        "income": [],
        "balance": [],
        "cashflow": [],
        "stats": {}
    }

    for table_name, items in ITEMS.items():
        for key, title, yahoo_key in items:
            result[table_name].append({
                "key": key,
                "title": title,
                "values": in_one_money(get_row_values(dfs[table_name], yahoo_key), table_name)
            })

    # G-900 "Ayrıntılı": kaynakta dolu olan bütün kalemler; hiç değeri olmayan (ya da hep 0) kalem satır olmaz.
    result["detail"] = {}
    for table_name, df in dfs.items():
        details = raw.get(f"detail_{table_name}_{period}")
        details = _yahoo_detail(table_name, df) if details is None else details
        if not details.empty:
            details.columns = pd.to_datetime(details.columns)
        found = ((str(title), in_one_money(get_row_values(details, title), table_name, str(title)))
                 for title in details.index)
        result["detail"][table_name] = [
            {"title": title, "kind": KIND_OF.get((table_name, title), "money"), "values": values}
            for title, values in found if any(values)]

    # Özet oranlar (G-203): piyasa oranları kaynaktan; diğerleri tablolardan. Yıllıkta son yıl, çeyreklikte son 4
    # çeyreğin toplamı (TTM; bilanço kalemleri son çeyrek). Dönem dayanağı `stats_basis`'te.
    info = raw.get("info", {})
    rows = {r["key"]: r["values"] for table_name in ITEMS for r in result[table_name]}
    flows, balances, basis = _latest_values(rows, all_dates, period, columns)
    stats = {
        "market_cap": _number(info.get("marketCap")),
        "pe": _number(info.get("trailingPE")),
        "pb": _number(info.get("priceToBook")),
        "dividend_yield": _dividend_yield(symbol, info),
    }
    lease = get_row_values(dfs["balance"], OPERATING_LEASE_ROW)
    try:
        value = _in_table_money(stats["market_cap"], info, result["currency"], read_fx)
    except ValueError:  # kur indirilemedi: oranlar boş, kart kısa süre sonra yeniden hazırlanır
        value, result["rate_failed"] = None, True
    stats.update(_table_ratios(flows, balances, value, lease[-1] if lease else None))
    if is_financial(symbol):
        stats["fcf_yield"] = None  # G-1243: nakit akışı müşteri parasını içerir
    if raw.get("source") == "İş Yatırım":
        # G-1191: Yahoo'nun hazır oranı şirketin kendi rapor parasıyla (THYAO dolar, PGSUS avro) TL fiyatı böler:
        # THYAO PD/DD 20,27, PGSUS F/K 495,59 çıkıyordu. Tablolar TL olduğundan oranlar onlardan hesaplanır.
        # TL raporlayan şirkette Yahoo'nun oranı doğrudur ve kalır. Rapor parası bilinmiyorsa Yahoo'nun PD/DD'si
        # tablodakinden `FOREIGN_RATIO` kat uzaksa dövizli sayılır. Özkaynak yıllık görünümde de son bilançodan (çeyrek
        # dahil) alınır: grafikteki PD/DD ile aynı (G-1497).
        equity = _newest_equity(raw) or balances.get("equity") or next((v for v in reversed(rows.get("equity") or []) if v), None)
        own = _positive_ratio(stats["market_cap"], equity)
        reported = info.get("reportedCurrency")
        far = bool(own and stats["pb"] and not 1 / FOREIGN_RATIO < stats["pb"] / own < FOREIGN_RATIO)
        if reported not in (None, "TRY") or (reported is None and far):
            stats["pe"] = None
            stats["pb"] = own
            result["ratios_from_tables"] = True  # sayfadaki açıklama buna göre yazılır (G-1497)
    if stats["pe"] is None:
        stats["pe"] = _positive_ratio(value, flows.get("net_income"))
    growing = {key: rows[key] if not deflate else
               [money_month.convert(value, end[:7], ends[-1][:7]) for value, end in zip(rows[key], ends, strict=True)]
               for key in GROWTH_KEYS}
    growth = {key: _growth_series(growing[key], all_dates, period) for key in GROWTH_KEYS}
    stats["revenue_growth"] = growth["revenue"][-1] if basis and growth["revenue"] else None
    stats["net_income_growth"] = growth["net_income"][-1] if basis and growth["net_income"] else None
    result["stats"] = stats
    result["stats_basis"] = basis
    result["growth"] = growth
    _drop_empty_periods(result)
    return result


# ---------- Benzer şirketlerle karşılaştırma (G-204) ----------

# Karşılaştırma tablosundaki oranlar (sırası ekrandaki sütun sırası).
COMPARE_KEYS = ("market_cap", "pe", "pb", "ev_to_ebitda", "net_margin", "roe", "revenue_growth", "debt_to_equity")
PEER_LIMIT = 10  # sektör benzeri en çok; elle eklenenlerle birlikte en çok 15 şirket
EXTRA_LIMIT = 5
COMPARE_WORKERS = 4
# Pazar: sembol listesindeki grup; ABD'nin iki borsası tek pazar.
MARKET_OF_GROUP = {"nasdaq": "abd", "nyse": "abd"}


def peer_symbols(symbol: str, limit: int = PEER_LIMIT, symbols_path: str | Path | None = None) -> list[str]:
    """Aynı pazar ve sektördeki diğer hisseler (sembol listesindeki sırayla, en çok `limit`)."""
    table = load_symbols(symbols_path)
    row = get_symbol(symbol, symbols_path)
    if not row.get("sector"):
        return []
    market = MARKET_OF_GROUP.get(row["group"], row["group"])
    markets = table["group"].map(lambda g: MARKET_OF_GROUP.get(g, g))
    same = table[(markets == market) & (table["sector"] == row["sector"]) & (table["asset_class"] == "hisse")
                 & (table["symbol"] != symbol) & ~table["symbol"].isin(former_bist(table))]
    return same["symbol"].head(limit).tolist()


def median_stats(rows: list[dict]) -> dict[str, float | None]:
    """Her oranın ortancası; eksik değerler sayılmaz."""
    result = {}
    for key in COMPARE_KEYS:
        values = sorted(v for row in rows if (v := row["stats"].get(key)) is not None)
        if not values:
            result[key] = None
            continue
        middle = len(values) // 2
        result[key] = values[middle] if len(values) % 2 else (values[middle - 1] + values[middle]) / 2
    return result


def compare_financials(
    symbol: str,
    period: str = "annual",
    extra: list[str] | None = None,
    source: Callable[[str], dict[str, Any]] | None = None,
    cache_dir: str | Path | None = None,
    symbols_path: str | Path | None = None,
    stale_ok: bool = False,
    read_fx: Callable[[str], pd.DataFrame] | None = None,
    extend: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Şirketi aynı pazar ve sektördeki hisselerle (ve elle eklenenlerle) aynı oranlarda karşılaştırır.

    Satırlar: önce şirketin kendisi, sonra sektör benzerleri, sonra eklenenler. Okunamayan şirketler `failed`'da;
    ortanca şirketin kendisi hariç benzerlerden. Oranlar `get_financials`'ınkiyle aynı (aynı önbellek).
    `extend`: şirketin tablolarından satıra eklenecek alanlar (ör. dolar karşılığı).
    """
    info = get_symbol(symbol, symbols_path)
    if info["asset_class"] != "hisse":
        return {"symbol": symbol, "available": False, "message": "Karşılaştırma sadece hisselerde var."}
    order = [symbol] + peer_symbols(symbol, symbols_path=symbols_path)
    for item in (extra or [])[:EXTRA_LIMIT]:
        if item not in order:
            order.append(item)

    def one(item: str) -> dict[str, Any]:
        try:
            row = get_symbol(item, symbols_path)
        except KeyError:
            return {"symbol": item, "error": "Bilinmeyen sembol"}
        if row["asset_class"] != "hisse":
            return {"symbol": item, "error": "Hisse değil"}
        try:
            data = get_financials(item, period=period, source=source, cache_dir=cache_dir, symbols_path=symbols_path,
                                  stale_ok=stale_ok, read_fx=read_fx)
        except Exception as exc:  # bir şirket okunamazsa diğerleri yine gösterilir
            return {"symbol": item, "error": str(exc) or type(exc).__name__}
        return {"symbol": item, "name": row["name"], "currency": data.get("currency"), "selected": item == symbol,
                "stats": {key: data["stats"].get(key) for key in COMPARE_KEYS},
                "stats_basis": data.get("stats_basis"), "stale": bool(data.get("stale")), **(extend(data) if extend else {})}

    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=COMPARE_WORKERS) as pool:
        results = list(pool.map(one, order))
    rows = [r for r in results if "error" not in r]
    failed = [{"symbol": r["symbol"], "message": r["error"]} for r in results if "error" in r]
    if "error" in results[0]:  # şirketin kendisi okunamadıysa hata: karşılaştırmanın anlamı yok
        raise LookupError(f"{symbol}: {results[0]['error']}")
    return {
        "symbol": symbol,
        "available": True,
        "sector": info.get("sector") or None,
        "period": period,
        "rows": rows,
        "failed": failed,
        "median": median_stats([r for r in rows if not r["selected"]]),
    }
