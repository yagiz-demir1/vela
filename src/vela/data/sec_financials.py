"""ABD hisseleri için SEC'ten uzun finansal geçmiş, gerçek başvuru tarihiyle (G-286).

SEC'in XBRL "companyfacts" verisi (`data.sec.gov/api/xbrl/companyfacts/CIK##########.json`) her rakamı hangi
başvuruda (10-Q, 10-K) ve hangi gün (`filed`) verildiğiyle saklar; 2009'dan beri. Buradan nokta-zamanlı dönem
kayıtları (`fundamentals_pit` biçiminde) kurulur:

- Aynı dönemin rakamı sonraki başvurularda (karşılaştırma sütunu, düzeltme) yeniden geçer: **ilk başvurulan** rakam
  kullanılır (o gün bilinen buydu).
- Dönem, kullandığı rakamların ilk başvuru günlerinin en geçinden bir gün sonra görünür (başvuru kapanıştan sonra
  olabilir).
- Çeyrek akımları: 3 aylık rakam varsa o; yoksa yıl başından birikimli iki rakamın farkı (6 ay − 3 ay; Ç4 = yıl −
  9 ay). Nakit akış tablosu çoğunlukla birikimlidir.
- FAVÖK = esas faaliyet kârı + amortisman (SEC'te FAVÖK kalemi yok). Borç = uzun vadeli (kısa ve uzun kısmı) + kısa
  vadeli borçlanma + ticari senet; hiçbiri yoksa boş.
- Sadece ABD şirketleri (us-gaap); yabancı şirketlerin IFRS raporları kullanılmaz.

SEC kuralı: istekte iletişim bilgisi (`VELA_SEC_KULLANICI`, ortamda ya da `anahtarlar.env`'de) ve saniyede sınırlı
istek (`sec_edgar.GATE`). Bilgi yoksa bu kaynak kullanılmaz (Yahoo'ya düşülür).
"""

from __future__ import annotations

import json
import threading
import urllib.request
from datetime import date, timedelta
from typing import Any, Callable

from vela.data import sec_edgar
from vela.data.financial_items import ITEMS as DETAIL_ITEMS

COMPANYFACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json"
MAX_BYTES = 80_000_000

FLOW_TAGS = {
    "revenue": ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet",
                "RevenueFromContractWithCustomerIncludingAssessedTax", "SalesRevenueGoodsNet"],
    "net_income": ["NetIncomeLoss"],
    "operating_income": ["OperatingIncomeLoss"],
    "dna": ["DepreciationDepletionAndAmortization", "DepreciationAndAmortization",
            "DepreciationAmortizationAndAccretionNet"],
    # G-371/G-372 kalemleri (brüt marj, serbest nakit akışı, Piotroski)
    "gross_profit": ["GrossProfit"],
    "cost_of_revenue": ["CostOfRevenue", "CostOfGoodsAndServicesSold"],
    "operating_cash_flow": ["NetCashProvidedByUsedInOperatingActivities"],
    "capex": ["PaymentsToAcquirePropertyPlantAndEquipment"],
}
INSTANT_TAGS = {
    "equity": ["StockholdersEquity"],
    "cash": ["CashAndCashEquivalentsAtCarryingValue", "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents"],
    "shares": ["CommonStockSharesOutstanding"],
    "total_assets": ["Assets"],
    "current_assets": ["AssetsCurrent"],
    "current_liabilities": ["LiabilitiesCurrent"],
    "total_liabilities": ["Liabilities"],
    "retained_earnings": ["RetainedEarningsAccumulatedDeficit"],
}
# Finansal borç = uzun vadeli borç (ilk dolu grup) + kısa vadeli borçlanma. Şirketler farklı etiketler kullanır
# (11.12 gerçek veri: KO "LongTermDebtNoncurrent" yerine "...AndCapitalLeaseObligations"). Kiralama yükümlülüğü
# (ASC 842) dahil değil; Yahoo'nun "Total Debt"ü kiralamayı da katar, bu yüzden SEC rakamı daha düşük olabilir.
LONG_DEBT_GROUPS = [
    ["LongTermDebt"],
    ["LongTermDebtNoncurrent", "LongTermDebtCurrent"],
    ["LongTermDebtAndCapitalLeaseObligations", "LongTermDebtAndCapitalLeaseObligationsCurrent"],
    ["LongTermDebtNoncurrent"],
]
SHORT_DEBT_TAGS = ["ShortTermBorrowings", "CommercialPaper"]
DEBT_TAGS = sorted({tag for group in LONG_DEBT_GROUPS for tag in group} | set(SHORT_DEBT_TAGS))
# Toplam yükümlülük etiketi ("Liabilities") çoğu şirkette yok: pasif toplamı − özkaynak (azınlık payı dahil) ile bulunur.
LIABILITY_FALLBACK = ("LiabilitiesAndStockholdersEquity",
                      ["StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest", "StockholdersEquity"])
QUARTER_DAYS = (80, 100)
YEAR_DAYS = (340, 380)
COVER_DAYS = 120  # kapak sayfasındaki pay sayısı dönem sonundan en çok bu kadar sonra

Fact = tuple[date, date | None, float, date]  # (bitiş, başlangıç, değer, ilk başvuru günü)


def _facts(company: dict, tags: list[str], unit_kind: str = "money") -> dict[str, list[Fact]]:
    """Etiket → [(bitiş, başlangıç, değer, ilk başvuru)]; aynı (başlangıç, bitiş) için ilk başvuru."""
    out = {}
    gaap = (company.get("facts") or {}).get("us-gaap") or {}
    for tag in tags:
        units = (gaap.get(tag) or {}).get("units") or {}
        rows = units.get({"shares": "shares", "per_share": "USD/shares"}.get(unit_kind, "USD")) or []
        first: dict[tuple, Fact] = {}
        for row in rows:
            try:
                end = date.fromisoformat(row["end"])
                start = date.fromisoformat(row["start"]) if row.get("start") else None
                filed = date.fromisoformat(row["filed"])
                value = float(row["val"])
            except (KeyError, TypeError, ValueError):
                continue
            key = (start, end)
            if key not in first or filed < first[key][3]:
                first[key] = (end, start, value, filed)
        if first:
            out[tag] = list(first.values())
    return out


def _quarterly(facts: list[Fact], cumulative_too: bool = True) -> dict[date, tuple[float, date]]:
    """Bitiş → (çeyrek değeri, en geç ilk başvuru): doğrudan 3 aylık ya da birikimli iki rakamın farkı.
    `cumulative_too=False`: sadece doğrudan rakamlar (hisse başı kâr ve ortalama pay sayısı toplanamaz)."""
    direct, cumulative = {}, {}
    for end, start, value, filed in facts:
        if start is None:
            continue
        days = (end - start).days
        if QUARTER_DAYS[0] <= days <= QUARTER_DAYS[1]:
            direct[end] = (value, filed)
        elif cumulative_too and days > QUARTER_DAYS[1]:
            cumulative.setdefault(start, []).append((end, value, filed))
    out = dict(direct)
    for start, rows in cumulative.items():
        rows.sort()
        # aynı başlangıçtan önceki birikim: 3 aylık doğrudan rakam ya da daha kısa birikim
        chain = [(e, v, f) for e, (v, f) in direct.items() if e > start and (e - start).days <= QUARTER_DAYS[1]]
        chain += rows
        chain.sort()
        for (prev_end, prev_value, prev_filed), (end, value, filed) in zip(chain, chain[1:]):
            gap = (end - prev_end).days
            if end not in out and QUARTER_DAYS[0] <= gap <= QUARTER_DAYS[1]:
                out[end] = (value - prev_value, max(filed, prev_filed))
    return out


def _annual(facts: list[Fact]) -> dict[date, tuple[float, date]]:
    out = {}
    for end, start, value, filed in facts:
        if start is not None and YEAR_DAYS[0] <= (end - start).days <= YEAR_DAYS[1]:
            out[end] = (value, filed)
    return out


def _merge_tags(by_tag: dict[str, list[Fact]], tags: list[str], pick: Callable) -> dict[date, tuple[float, date]]:
    """Etiketler sırayla: şirket zamanla etiket değiştirebilir (ör. Revenues → RevenueFromContract…)."""
    out: dict[date, tuple[float, date]] = {}
    for tag in tags:
        for end, item in pick(by_tag.get(tag, [])).items():
            out.setdefault(end, item)
    return out


def _instants(by_tag: dict[str, list[Fact]], tags: list[str]) -> dict[date, tuple[float, date]]:
    out: dict[date, tuple[float, date]] = {}
    for tag in tags:
        for end, start, value, filed in by_tag.get(tag, []):
            if start is None:
                out.setdefault(end, (value, filed))
    return out


def _debt(take: Callable, parts: dict) -> float | None:
    """Uzun vadeli borç (dönemde dolu ilk etiket grubu) + kısa vadeli borçlanma; hiçbiri yoksa None."""
    long_values: list[float] = []
    for group in LONG_DEBT_GROUPS:
        found = [v for v in (take(parts[tag]) for tag in group) if v is not None]
        if found:
            long_values = found
            break
    short = [v for v in (take(parts[tag]) for tag in SHORT_DEBT_TAGS) if v is not None]
    return sum(long_values + short) if long_values or short else None


def records(company: dict) -> list[dict]:
    """companyfacts cevabı → dönem kayıtları ({"end", "kind", "available", "basis", "values"})."""
    flows = {key: _facts(company, tags) for key, tags in FLOW_TAGS.items()}
    instants = {key: _instants(_facts(company, tags, "shares" if key == "shares" else "money"), tags)
                for key, tags in INSTANT_TAGS.items()}
    debt_parts = {tag: _instants(_facts(company, [tag]), [tag]) for tag in DEBT_TAGS}
    liability_parts = {tag: _instants(_facts(company, [tag]), [tag]) for tag in LIABILITY_FALLBACK[1]}
    liability_parts["total"] = _instants(_facts(company, [LIABILITY_FALLBACK[0]]), [LIABILITY_FALLBACK[0]])
    cover = sorted(((end, value, filed) for end, _, value, filed in
                    _facts_dei(company)), key=lambda row: row[0])
    out = []
    for kind, pick in (("Q", _quarterly), ("A", _annual)):
        series = {key: _merge_tags(flows[key], FLOW_TAGS[key], pick) for key in FLOW_TAGS}
        ends = sorted(set(series["revenue"]) | set(series["net_income"]))
        for end in ends:
            used: list[date] = []

            def take(table: dict[date, tuple[float, date]]) -> float | None:
                item = table.get(end)
                if item is None:
                    return None
                used.append(item[1])
                return item[0]

            values: dict[str, Any] = {key: take(series[key]) for key in ("revenue", "net_income")}
            operating, dna = take(series["operating_income"]), take(series["dna"])
            values["ebitda"] = operating + dna if operating is not None and dna is not None else None
            for key in ("equity", "cash", "total_assets", "current_assets", "current_liabilities",
                        "total_liabilities", "retained_earnings"):
                values[key] = take(instants[key])
            values["operating_income"] = operating
            gross, cost = take(series["gross_profit"]), take(series["cost_of_revenue"])
            if gross is None and cost is not None and values["revenue"] is not None:
                gross = values["revenue"] - cost
            values["gross_profit"] = gross
            ocf, capex = take(series["operating_cash_flow"]), take(series["capex"])
            values["operating_cash_flow"] = ocf
            values["capex"] = -capex if capex is not None else None  # Yahoo gibi eksi (nakit çıkışı)
            values["free_cash_flow"] = ocf - capex if ocf is not None and capex is not None else None
            values["total_debt"] = _debt(take, debt_parts)
            if values["total_liabilities"] is None:
                total = take(liability_parts["total"])
                equity_all = next((v for v in (take(liability_parts[t]) for t in LIABILITY_FALLBACK[1])
                                   if v is not None), None)
                if total is not None and equity_all is not None:
                    values["total_liabilities"] = total - equity_all
            values["shares"] = take(instants["shares"])
            if values["shares"] is None:  # kapak sayfası: dönem sonundan sonraki ilk sayım
                later = [(e, v, f) for e, v, f in cover if end <= e <= end + timedelta(days=COVER_DAYS)]
                if later:
                    values["shares"] = later[0][1]
                    used.append(later[0][2])
            if not used:
                continue
            available = max(used) + timedelta(days=1)
            out.append({"end": end.isoformat(), "kind": kind, "available": available.isoformat(),
                        "basis": "sec_basvuru", "values": values})
    return out


def _facts_dei(company: dict) -> list[Fact]:
    rows = ((((company.get("facts") or {}).get("dei") or {}).get("EntityCommonStockSharesOutstanding") or {})
            .get("units") or {}).get("shares") or []
    first: dict[date, Fact] = {}
    for row in rows:
        try:
            end, filed, value = date.fromisoformat(row["end"]), date.fromisoformat(row["filed"]), float(row["val"])
        except (KeyError, TypeError, ValueError):
            continue
        if end not in first or filed < first[end][3]:
            first[end] = (end, None, value, filed)
    return list(first.values())


# ---------- İndirme ----------

_CIK: dict[str, int] = {}
_CIK_LOCK = threading.Lock()


def _get(url: str) -> bytes:
    sec_edgar.GATE.wait()
    request = urllib.request.Request(url, headers={"User-Agent": sec_edgar.user_agent(),
                                                   "Accept": "application/json"})
    with urllib.request.urlopen(request, timeout=60) as response:  # noqa: S310 (sabit SEC adresi)
        data = response.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("SEC cevabı çok büyük")
    return data


def cik_of(ticker: str, get: Callable[[str], bytes | str] = _get) -> int:
    """Sembol → SEC şirket numarası (CIK). Liste uygulama açıkken bir kez iner. Yoksa `LookupError`."""
    with _CIK_LOCK:
        if not _CIK:
            table = json.loads(get(sec_edgar.TICKERS_URL))
            _CIK.update({str(row["ticker"]).upper(): int(row["cik_str"]) for row in table.values()})
    try:
        return _CIK[ticker.upper()]
    except KeyError:
        raise LookupError(f"SEC listesinde yok: {ticker}") from None


def available() -> bool:
    """SEC iletişim bilgisi var mı (yoksa SEC'e istek atılmaz)."""
    try:
        sec_edgar.user_agent()
    except RuntimeError:
        return False
    return True


def _company(ticker: str, get: Callable[[str], bytes | str]) -> tuple[dict, list[dict]]:
    """(companyfacts cevabı, dönem kayıtları). us-gaap tablosu yoksa `LookupError`."""
    company = json.loads(get(COMPANYFACTS_URL.format(cik=cik_of(ticker, get))))
    found = records(company)
    if not found:
        raise LookupError(f"SEC'te {ticker} için us-gaap finansal tablo yok.")
    return company, found


def source(ticker: str, get: Callable[[str], bytes | str] = _get) -> dict[str, Any]:
    """`fundamentals_pit` kaynağı: {"records", "source": "SEC", "info"}."""
    _, found = _company(ticker, get)
    return {"records": found, "source": "SEC", "info": {"currency": "USD", "financialCurrency": "USD"}}


# Finansallar sekmesi (G-287): kayıt kalemi → (tablo, Yahoo satır adı)
TABLE_ROWS = {
    "revenue": ("income", "Total Revenue"), "gross_profit": ("income", "Gross Profit"),
    "ebitda": ("income", "EBITDA"), "operating_income": ("income", "Operating Income"),
    "net_income": ("income", "Net Income"),
    "total_assets": ("balance", "Total Assets"),
    "total_liabilities": ("balance", "Total Liabilities Net Minority Interest"),
    "equity": ("balance", "Stockholders Equity"), "cash": ("balance", "Cash And Cash Equivalents"),
    "total_debt": ("balance", "Total Debt"), "shares": ("balance", "Ordinary Shares Number"),
    "current_assets": ("balance", "Current Assets"), "current_liabilities": ("balance", "Current Liabilities"),
    "operating_cash_flow": ("cashflow", "Operating Cash Flow"), "capex": ("cashflow", "Capital Expenditure"),
    "free_cash_flow": ("cashflow", "Free Cash Flow"),
}


def details(company: dict, kind: str) -> dict[str, dict[str, dict]]:
    """G-900 "Ayrıntılı": tablo → Türkçe kalem adı → {dönem sonu: değer}. Şirketin hiç vermediği kalem yok."""
    import pandas as pd

    out: dict[str, dict[str, dict]] = {"income": {}, "balance": {}, "cashflow": {}}
    for item in DETAIL_ITEMS["s"]:
        by_tag = _facts(company, list(item.keys), item.kind)
        if item.table == "balance":
            series = _instants(by_tag, list(item.keys))
        elif kind == "A":
            series = _merge_tags(by_tag, list(item.keys), _annual)
        else:
            series = _merge_tags(by_tag, list(item.keys), lambda facts: _quarterly(facts, item.kind == "money"))
        if series:
            out[item.table][item.title] = {pd.Timestamp(end): value for end, (value, _) in series.items()}
    return out


def tables(ticker: str, get: Callable[[str], bytes | str] = _get) -> dict[str, Any]:
    """`fundamentals._yfinance_source` biçiminde tablolar (Finansallar sekmesi): bütün dönemler, şirketin ilk beyanı.
    Hisse başı kâr = net kâr / pay sayısı (sulandırılmış değil)."""
    import pandas as pd

    company, found = _company(ticker, get)
    out: dict[str, Any] = {"source": "SEC"}
    for kind, suffix in (("A", "annual"), ("Q", "quarterly")):
        rows: dict[str, dict[str, dict]] = {"income": {}, "balance": {}, "cashflow": {}}
        for record in (r for r in found if r["kind"] == kind):
            end, values = pd.Timestamp(record["end"]), record["values"]
            for key, (table, name) in TABLE_ROWS.items():
                rows[table].setdefault(name, {})[end] = values.get(key)
            shares, income = values.get("shares"), values.get("net_income")
            rows["income"].setdefault("Diluted EPS", {})[end] = income / shares if income is not None and shares else None
        for table, data in rows.items():
            out[f"{table}_{suffix}"] = pd.DataFrame(data).T.astype(float) if data else pd.DataFrame()
        for table, data in details(company, kind).items():
            out[f"detail_{table}_{suffix}"] = pd.DataFrame(data).T.astype(float) if data else pd.DataFrame()
    return out
