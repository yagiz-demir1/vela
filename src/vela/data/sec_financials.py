"""ABD hisseleri için SEC'ten uzun finansal geçmiş, gerçek başvuru tarihiyle (G-286).

SEC'in XBRL "companyfacts" verisi (`data.sec.gov/api/xbrl/companyfacts/CIK##########.json`) her rakamı hangi
başvuruda (10-Q, 10-K) ve hangi gün (`filed`) verildiğiyle saklar; 2009'dan beri. Buradan nokta-zamanlı dönem
kayıtları (`fundamentals_pit` biçiminde) kurulur:

- Aynı dönemin rakamı sonraki başvurularda (karşılaştırma sütunu, düzeltme) yeniden geçer: **ilk başvurulan** rakam
  kullanılır (o gün bilinen buydu).
- Şirket etiket değiştirdiyse aynı dönem için **önce başvurulan** etiket kullanılır (G-943): yeni etiket eski dönemi
  ancak bir iki yıl sonraki karşılaştırma sütununda verir.
- Dönem, satış ya da net kârın ilk başvurusundan bir gün sonra görünür (başvuru kapanıştan sonra olabilir); daha geç
  verilen kalem kendi gününe kadar boştur (`late`).
- 10-Q'daki "son 12 ay" rakamları (Amazon) mali yıl değildir, kullanılmaz.
- Çeyrek akımları: 3 aylık rakam varsa o; yoksa yıl başından birikimli iki rakamın farkı (6 ay − 3 ay; Ç4 = yıl −
  9 ay). Nakit akış tablosu çoğunlukla birikimlidir.
- FAVÖK = esas faaliyet kârı + amortisman (SEC'te FAVÖK kalemi yok). Borç = uzun vadeli (kısa ve uzun kısmı) + kısa
  vadeli borçlanma + ticari senet + kiralama yükümlülükleri (G-1072); kiralama dışında hiçbiri yoksa boş.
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
from vela.data.fundamentals import OPERATING_LEASE_ROW

COMPANYFACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json"
MAX_BYTES = 80_000_000

FLOW_TAGS = {
    "revenue": ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet",
                "RevenueFromContractWithCustomerIncludingAssessedTax", "SalesRevenueGoodsNet"],
    "net_income": ["NetIncomeLoss"],
    # G-946 yedekleri: ana etiketi olmayan ya da onu ancak sonraki yılın karşılaştırmasında veren şirketler için
    "net_income_all": ["ProfitLoss"],  # azınlık payı dahil
    "net_income_minority": ["NetIncomeLossAttributableToNoncontrollingInterest"],
    # G-1094: gelir tablosunda NetIncomeLoss vermeyen şirketler (TGT 2013–2017, TMO 2014–2023, EW, PAYX, BKNG; 73
    # şirkette 594 çeyrek). Ana ortaklığın kârından imtiyazlı pay temettüsü düşülmüş tutardır; kendi etiketi aynı gün
    # ya da daha önce verildiyse o kullanılır.
    "net_income_common": ["NetIncomeLossAvailableToCommonStockholdersBasic"],
    "operating_income": ["OperatingIncomeLoss"],
    "dna": ["DepreciationDepletionAndAmortization", "DepreciationAndAmortization",
            "DepreciationAmortizationAndAccretionNet"],
    "depreciation": ["Depreciation"],
    "amortization": ["AmortizationOfIntangibleAssets"],
    # G-371/G-372 kalemleri (brüt marj, serbest nakit akışı, Piotroski)
    "gross_profit": ["GrossProfit"],
    "cost_of_revenue": ["CostOfRevenue", "CostOfGoodsAndServicesSold"],
    "cost_of_goods": ["CostOfGoodsSold"],
    "cost_of_services": ["CostOfServices"],
    "operating_cash_flow": ["NetCashProvidedByUsedInOperatingActivities",
                            "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations"],
    "capex": ["PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets"],
}
INSTANT_TAGS = {
    "equity": ["StockholdersEquity"],
    "equity_all": ["StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"],  # azınlık payı dahil
    "equity_minority": ["MinorityInterest"],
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
# aşağıda ayrıca eklenir.
LONG_DEBT_GROUPS = [
    ["LongTermDebt"],
    ["LongTermDebtNoncurrent", "LongTermDebtCurrent"],
    ["LongTermDebtAndCapitalLeaseObligations", "LongTermDebtAndCapitalLeaseObligationsCurrent"],
    ["LongTermDebtAndCapitalLeaseObligationsIncludingCurrentMaturities"],
]  # her grubun ilk etiketi asıl borçtur (toplam ya da uzun vadeli kısım); o yoksa grup kullanılmaz (G-1073)
CURRENT_DEBT_TAG = "LongTermDebtCurrent"
DEBT_WITH_FINANCE_LEASE = LONG_DEBT_GROUPS[2:]  # finansal kiralama zaten içinde
SHORT_DEBT_TAGS = ["ShortTermBorrowings", "CommercialPaper"]
# Kiralama yükümlülükleri (G-1072): UFRS'de (Avrupa, BIST) ve Yahoo'nun "Total Debt"ünde borcun içindedir; ABD'de de
# katılmazsa borç/özkaynak ülkeler arasında karşılaştırılamaz. Finansal kiralama 2019'dan önce "Capital Lease" adıyla;
# faaliyet kiralaması bilançoya 2019'da (ASC 842) girdi.
# Her satır: [toplam], [uzun vadeli, kısa vadeli].
FINANCE_LEASE_GROUPS = [
    ["FinanceLeaseLiability"],
    ["FinanceLeaseLiabilityNoncurrent", "FinanceLeaseLiabilityCurrent"],
    ["CapitalLeaseObligations"],
    ["CapitalLeaseObligationsNoncurrent", "CapitalLeaseObligationsCurrent"],
]
OPERATING_LEASE_GROUPS = [
    ["OperatingLeaseLiability"],
    ["OperatingLeaseLiabilityNoncurrent", "OperatingLeaseLiabilityCurrent"],
]
LEASE_CARRY_DAYS = 380  # kiralamayı sadece yıllık raporda veren şirkette çeyrekler son bilinen rakamı kullanır
DEBT_TAGS = sorted({tag for groups in (LONG_DEBT_GROUPS, FINANCE_LEASE_GROUPS, OPERATING_LEASE_GROUPS)
                    for group in groups for tag in group} | set(SHORT_DEBT_TAGS))
# Toplam yükümlülük etiketi ("Liabilities") çoğu şirkette yok: pasif toplamı − özkaynak (azınlık payı dahil) ile bulunur.
LIABILITY_FALLBACK = ("LiabilitiesAndStockholdersEquity",
                      ["StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest", "StockholdersEquity"])
QUARTER_DAYS = (80, 100)
YEAR_DAYS = (340, 380)
COVER_DAYS = 120  # kapak sayfasındaki pay sayısı dönem sonundan en çok bu kadar sonra

BASIS = "sec_basvuru"
# Kayıt kurma kuralı değişince artar: eski kuralla yazılmış SEC kayıtları yeniden indirilir (2: G-943, 3: G-946,
# 4: G-947, 5: G-949, 6: G-1072, 7: G-1073, 8: G-1094, 9: G-1201, 10: G-1074). BIST etkilenmez.
RECORDS_VERSION = 10

SMALL_MINORITY = 0.01  # azınlık payı özkaynağın en çok bu kadarıysa toplam kâr ana ortaklığın kârı sayılır (G-949)

Item = tuple[float, date]  # (değer, ilk başvuru günü)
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
            if start and YEAR_DAYS[0] <= (end - start).days <= YEAR_DAYS[1] and str(row.get("form")).startswith("10-Q"):
                continue  # son 12 ay
            key = (start, end)
            if key not in first or filed < first[key][3]:
                first[key] = (end, start, value, filed)
        if first:
            out[tag] = list(first.values())
    return out


def _quarterly(facts: list[Fact], cumulative_too: bool = True) -> dict[date, tuple[float, date]]:
    """Bitiş → (çeyrek değeri, en geç ilk başvuru): doğrudan 3 aylık ya da birikimli iki rakamın farkı; hangisi önce
    bilindiyse o (aynı günse doğrudan).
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
            known = max(filed, prev_filed)
            if QUARTER_DAYS[0] <= gap <= QUARTER_DAYS[1] and (end not in out or known < out[end][1]):
                out[end] = (value - prev_value, known)
    return out


def _annual(facts: list[Fact]) -> dict[date, tuple[float, date]]:
    out = {}
    for end, start, value, filed in facts:
        if start is not None and YEAR_DAYS[0] <= (end - start).days <= YEAR_DAYS[1]:
            out[end] = (value, filed)
    return out


def _merge_tags(by_tag: dict[str, list[Fact]], tags: list[str], pick: Callable) -> dict[date, tuple[float, date]]:
    """Önce başvurulan etiket; aynı günse sıradaki ilk: şirket zamanla etiket değiştirebilir (ör. Revenues →
    RevenueFromContract…)."""
    out: dict[date, tuple[float, date]] = {}
    for tag in tags:
        for end, item in pick(by_tag.get(tag, [])).items():
            if end not in out or item[1] < out[end][1]:
                out[end] = item
    return out


def _instants(by_tag: dict[str, list[Fact]], tags: list[str]) -> dict[date, tuple[float, date]]:
    return _merge_tags(by_tag, tags, lambda facts: {end: (value, filed) for end, start, value, filed in facts
                                                    if start is None})


def _combine(func: Callable, *items: Item | None) -> Item | None:
    """Kalemlerden hesap; biri yoksa None. Sonuç en geç verilen kalemle birlikte bilinir."""
    if any(item is None for item in items):
        return None
    return func(*(item[0] for item in items)), max(item[1] for item in items)


def _first(*items: Item | None) -> Item | None:
    """Önce bilinen; aynı günse sıradaki ilk."""
    return min((item for item in items if item), key=lambda item: item[1], default=None)


def _lease(groups: list[list[str]], end: date, known: date, parts: dict[str, dict[date, Item]]) -> float:
    """`known` günü bilinen kiralama yükümlülüğü: `end` dönemindeki rakam, yoksa en çok `LEASE_CARRY_DAYS` önceki son
    rakam (yoksa borç her yıllık raporda artıp sonraki çeyrekte düşerdi). Parçalardan biri o dönemde yoksa o da öyle."""
    def last(tag: str) -> tuple[date, float] | None:
        days = [day for day, item in parts[tag].items()
                if timedelta(0) <= end - day <= timedelta(days=LEASE_CARRY_DAYS) and item[1] <= known]
        return (max(days), parts[tag][max(days)][0]) if days else None

    best: tuple[date, float] | None = None
    for group in groups:
        found = [item for item in map(last, group) if item]
        if found and (best is None or max(day for day, _ in found) > best[0]):
            best = max(day for day, _ in found), sum(value for _, value in found)
    return best[1] if best else 0.0


def _known_day(items: list[Item]) -> date:
    return max(day for _, day in items)


def _amount(items: list[Item]) -> float:
    return sum(value for value, _ in items)


def _debt(end: date, parts: dict[str, dict[date, Item]]) -> tuple[Item | None, Item | None, date | None]:
    """(borç, içindeki faaliyet kiralaması, eksikse o gün). Borç: uzun vadeli borç (ilk verilen etiket grubu; aynı günse
    sıradaki ilk) + o gün bilinen kısa vadeli borçlanma ve kiralama yükümlülükleri. Uzun vadeli borç bulunamazsa boş:
    şirketin borcu başka bir etikette olabilir. Eksik (G-1073): kısa vadeli kısmı var ama uzun vadelisi yok; eskiden o parça
    bütün borç sanılıyordu (gerçek veri: Chevron 33,5 yerine 0,7 milyar $). Gün, o parçanın ilk verildiği gündür."""
    def found(tags: list[str]) -> list[Item]:
        return [parts[tag][end] for tag in tags if end in parts[tag]]

    def long_debt(group: list[str]) -> list[Item]:
        if end not in parts[group[0]]:
            return []
        main, rest = parts[group[0]][end], found(group[1:])
        if group is LONG_DEBT_GROUPS[2] and not rest:  # kısa kısmı öteki etiketle verilmiş olabilir
            rest = found([CURRENT_DEBT_TAG])
        return [main, *(item for item in rest if item[1] <= main[1])]  # sonradan verilen parça borcu geciktirmez

    groups = [items for items in map(long_debt, LONG_DEBT_GROUPS) if items]
    items, short = min(groups, key=_known_day, default=[]), found(SHORT_DEBT_TAGS)
    # Aynı raporda çok daha büyük bir uzun vadeli borç varsa seçilen, borcun küçük bir parçasıdır (G-1074: Marriott)
    largest = max((g for g in groups if _known_day(g) == _known_day(items)), key=_amount, default=[])
    if _amount(largest) > 2 * _amount(items):
        items = largest
    if not items:
        rest = [item for item in short + found([tag for group in LONG_DEBT_GROUPS for tag in group[1:]]) if item[0]]
        if not rest:  # hiç parça yok ya da hepsi 0
            return None, None, None
        known = min(day for _, day in rest)
        lease = _lease(OPERATING_LEASE_GROUPS, end, known, parts)  # borç Yahoo'dan dolarsa içindeki kiralama bilinsin
        return None, (lease, known) if lease else None, known
    # Seçilen uzun vadeli borç, finansal kiralamayı içeren etiketle aynı tutardaysa kiralama zaten içindedir.
    inside = any(sum(v for v, _ in items) == sum(v for v, _ in with_lease)
                 for with_lease in map(long_debt, DEBT_WITH_FINANCE_LEASE) if with_lease)
    known = max(day for _, day in items)
    items = items + [item for item in short if item[1] <= known]
    finance = 0.0 if inside else _lease(FINANCE_LEASE_GROUPS, end, known, parts)
    operating = _lease(OPERATING_LEASE_GROUPS, end, known, parts)
    total = sum(value for value, _ in items) + finance + operating
    return (total, known), (operating, known) if operating else None, None


def _less_minority(own: Item | None, total: Item | None, minority: Item | None, has_minority: bool) -> Item | None:
    """Ana ortaklığa düşen tutar: kendi etiketi ya da toplam − azınlık payı (önce bilinen). Toplam ancak bunlar yoksa
    ya da aynı rakamı (azınlık payı yok) daha önce verdiyse kullanılır. Azınlık payı var ama tutarı bilinmiyorsa
    (`has_minority`) boş kalır (G-947)."""
    parent = _first(own, _combine(lambda a, b: a - b, total, minority))
    if parent is None and has_minority:
        return None
    if parent is None or (total and total[0] == parent[0]):
        return _first(parent, total)
    return parent


COMMON_SAME = 0.005  # iki etiket bu kadar yakınsa aynı tutardır (imtiyazlı pay temettüsü yok)


def _own_or_common(own: Item | None, common: Item | None) -> Item | None:
    """Net kâr: kendi etiketi; yoksa adi pay sahiplerine düşen kâr (G-1094). İkisi de varsa ve aynı tutarsa önce
    bilinen gün geçerlidir; farklıysa (imtiyazlı pay temettüsü) kendi etiketi, kendi gününde."""
    if own is None or common is None:
        return own or common
    same = abs(own[0] - common[0]) <= COMMON_SAME * abs(own[0])
    return (own[0], min(own[1], common[1])) if same else own


def records(company: dict) -> list[dict]:
    """companyfacts cevabı → dönem kayıtları ({"end", "kind", "available", "basis", "values"[, "late"]}).
    `late`: dönemden sonra bilinen kalemler → bilindikleri gün (G-943). `unsplit`: azınlık payı ayrılamadığı için boş
    bırakılan kalemler → azınlık payı dahil toplam (G-947). `debt_unknown`: borcun sadece kısa vadeli kısmı bulundu (G-1073)."""
    flows = {key: _facts(company, tags) for key, tags in FLOW_TAGS.items()}
    # G-1201: yatırım harcaması etiketi ödemeyi artı sayıyla verir; bazı şirketler eksi yazmış (23.12 paketi: 69 şirket,
    # 175 kayıt; WMB 2007, CCI 2019, INTU 2009–2025). İşaret, birikimli rakamlardan fark alınmadan önce düzeltilir.
    flows["capex"] = {tag: [(end, start, abs(value), filed) for end, start, value, filed in facts]
                      for tag, facts in flows["capex"].items()}
    instants = {key: _instants(_facts(company, tags, "shares" if key == "shares" else "money"), tags)
                for key, tags in INSTANT_TAGS.items()}
    debt_parts = {tag: _instants(_facts(company, [tag]), [tag]) for tag in DEBT_TAGS}
    liability_total = _instants(_facts(company, [LIABILITY_FALLBACK[0]]), [LIABILITY_FALLBACK[0]])
    equity_all = _instants(_facts(company, LIABILITY_FALLBACK[1]), LIABILITY_FALLBACK[1])
    cover = sorted(((end, value, filed) for end, _, value, filed in
                    _facts_dei(company)), key=lambda row: row[0])
    by_kind = {kind: {key: _merge_tags(flows[key], FLOW_TAGS[key], pick) for key in FLOW_TAGS}
               for kind, pick in (("Q", _quarterly), ("A", _annual))}
    # Yıllık rapor harcamayı çeyrekliklerden dar tanımlarsa (INTU: 10-K'da yazılım ayrı satır) yıl − 9 ay eksi çıkar.
    # Ödeme eksi olamaz: son çeyrek, ilk 9 ayın çeyrek ortalaması sayılır (9 ay = yıl − fark). Boş bırakılsaydı son 12 ayın
    # serbest nakit akışı her yıl 9 ay hesaplanamazdı. Yıllık rakam yoksa çeyrek boş kalır.
    for end, (value, filed) in list(by_kind["Q"]["capex"].items()):
        if value < 0:
            year = by_kind["A"]["capex"].get(end)
            if year is None:
                del by_kind["Q"]["capex"][end]
            else:
                by_kind["Q"]["capex"][end] = ((year[0] - value) / 3, filed)
    # Azınlık payı olan dönem sonları: sıfır olmayan azınlık kârı ya da bakiyesi, ana ortaklıktan farklı toplam kâr
    minority_ends = {end for end, item in instants["equity_minority"].items() if item[0]}
    for series in by_kind.values():
        minority_ends |= {end for end, item in series["net_income_minority"].items() if item[0]}
        minority_ends |= {end for end, item in series["net_income_all"].items()
                          if end in series["net_income"] and series["net_income"][end][0] != item[0]}
    # Payı ihmal edilecek kadar küçük olanlar (gerçek veri: ITW, PH, VNT; kâr farkı %0): kâr boş bırakılmaz
    small = {end for end, item in instants["equity_minority"].items()
             if end in instants["equity_all"] and abs(item[0]) <= SMALL_MINORITY * abs(instants["equity_all"][end][0])}
    for series in by_kind.values():  # bakiyesi küçük ama kârdan büyük pay almış (yıl içinde satın alınmış) olanlar hariç
        for end, (total, _) in series["net_income_all"].items():
            own, share = series["net_income"].get(end), series["net_income_minority"].get(end)
            gap = max(abs(total - own[0]) if own else 0.0, abs(share[0]) if share else 0.0)
            if gap > SMALL_MINORITY * abs(total):
                small.discard(end)
    out = []
    for kind, series in by_kind.items():
        ends = sorted(set(series["revenue"]) | set(series["net_income"]) | set(series["net_income_all"])
                      | set(series["net_income_common"]))
        for end in ends:
            flow = {key: series[key].get(end) for key in FLOW_TAGS}
            items: dict[str, Item | None] = {"revenue": flow["revenue"], "net_income": _less_minority(
                flow["net_income"], flow["net_income_all"], flow["net_income_minority"],
                end in minority_ends - small)}
            items["net_income"] = _own_or_common(items["net_income"], flow["net_income_common"])
            dna = flow["dna"] or _combine(lambda a, b: a + b, flow["depreciation"], flow["amortization"])
            items["ebitda"] = _combine(lambda a, b: a + b, flow["operating_income"], dna)
            for key in ("equity", "cash", "total_assets", "current_assets", "current_liabilities",
                        "total_liabilities", "retained_earnings"):
                items[key] = instants[key].get(end)
            items["equity"] = _less_minority(items["equity"], instants["equity_all"].get(end),
                                             instants["equity_minority"].get(end), end in minority_ends)
            items["operating_income"] = flow["operating_income"]
            goods, services = flow["cost_of_goods"], flow["cost_of_services"]
            cost = _first(flow["cost_of_revenue"], _combine(lambda a, b: a + b, goods, services) if services else goods)
            items["gross_profit"] = _first(flow["gross_profit"], _combine(lambda a, b: a - b, flow["revenue"], cost))
            items["operating_cash_flow"] = flow["operating_cash_flow"]
            items["capex"] = _combine(lambda a: -a, flow["capex"])  # Yahoo gibi eksi (nakit çıkışı)
            items["free_cash_flow"] = _combine(lambda a, b: a - b, flow["operating_cash_flow"], flow["capex"])
            items["total_debt"], items["operating_lease"], partial_debt = _debt(end, debt_parts)
            items["total_liabilities"] = _first(items["total_liabilities"], _combine(
                lambda a, b: a - b, liability_total.get(end), equity_all.get(end)))
            # kapak sayfası: dönem sonundan sonraki ilk sayım
            on_cover = next(((v, f) for e, v, f in cover if end <= e <= end + timedelta(days=COVER_DAYS)), None)
            items["shares"] = _first(instants["shares"].get(end), on_cover)
            # Dönem, satış ya da net kâr ilk verildiğinde görünür; sonra verilen kalem kendi gününü bekler (G-943).
            shown = [items[key] for key in ("revenue", "net_income") if items[key]] or [flow["net_income_all"]]
            known = min(day for _, day in shown)
            record = {"end": end.isoformat(), "kind": kind, "available": _visible_from(known), "basis": BASIS,
                      "values": {key: item[0] if item else None for key, item in items.items()}}
            late = {key: _visible_from(item[1]) for key, item in items.items() if item and item[1] > known}
            if partial_debt and partial_debt > known:
                late["debt_unknown"] = _visible_from(partial_debt)
            totals = {"net_income": flow["net_income_all"], "equity": instants["equity_all"].get(end)}
            unsplit = {key: total[0] for key, total in totals.items() if total and items[key] is None}
            out.append({**record, **({"late": late} if late else {}), **({"unsplit": unsplit} if unsplit else {}),
                        **({"debt_unknown": True} if partial_debt else {})})
    return out


def _visible_from(filed: date) -> str:
    return (filed + timedelta(days=1)).isoformat()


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
    return {"records": found, "source": "SEC", "sec_version": RECORDS_VERSION, "info": {"currency": "USD", "financialCurrency": "USD"}}


# Finansallar sekmesi (G-287): kayıt kalemi → (tablo, Yahoo satır adı)
TABLE_ROWS = {
    "revenue": ("income", "Total Revenue"), "gross_profit": ("income", "Gross Profit"),
    "ebitda": ("income", "EBITDA"), "operating_income": ("income", "Operating Income"),
    "net_income": ("income", "Net Income"),
    "total_assets": ("balance", "Total Assets"),
    "total_liabilities": ("balance", "Total Liabilities Net Minority Interest"),
    "equity": ("balance", "Stockholders Equity"), "cash": ("balance", "Cash And Cash Equivalents"),
    "total_debt": ("balance", "Total Debt"), "operating_lease": ("balance", OPERATING_LEASE_ROW),
    "shares": ("balance", "Ordinary Shares Number"),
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
