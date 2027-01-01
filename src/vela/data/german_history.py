"""Alman şirketlerinin uzun yıllık mali geçmişi (G-997, Yağız 23.12: "DAX'a odaklanalım").

Yahoo sadece son 4–5 yılı verir; DAX'ta F/K, PD/DD, ROE gibi kurallar bu yüzden ancak son yıllarda denenebiliyordu.
Kaynak: ariva.de'nin açık "Bilanz/GuV" ve "Kennzahlen" sayfaları (veri sağlayıcısı Leeway); yıllık rakamlar şirkete göre
1996–2005'ten başlar. Gece işi (`finansal_gece --piyasa diger`) her şirketi bir kez, istekler arası `PAUSE` sn
bekleyerek okur; yeni yıllar Yahoo'dan birikir. Program bu sayfalara gitmez.

- Sadece Yahoo'nun ilk yılından önceki yıllar eklenir; Yahoo'nun rakamı değişmez.
- Kalem kalem denetim (`agreeing_items`): kalem, iki kaynağın ortak yıllarında tutmuyorsa (ör. FAVÖK ve faaliyet
  kârının tanımı farklı) o şirkette hiç alınmaz.
- Pay sayısı iki yoldan hesaplanır (`checked_shares`): sayfadaki sayı (bugünkü bölünmelere göre; geri çevrilir) ve
  sayfadaki piyasa değeri / dönem sonu ham kapanış. İkisi `SHARE_GAP`'ten çok ayrılırsa o yıl ve öncesi boş kalır:
  Lufthansa'da sayfanın sayısı bedelli artırım yüzünden 2021 öncesinde gerçeğin iki katıdır. Boş yıllarda F/K ve PD/DD
  hesaplanmaz; kârlılık ve büyüme oranları etkilenmez.
- Borç kalemi sayfada yoktur (`debt_unknown`): eski yıllarda FD/FAVÖK, borç/özkaynak ve Piotroski boştur.
- Sayfanın yanlış olduğu yıllar (P911.DE, DHL.DE, MLP.DE) alınmaz: `fundamentals_pit.without_wrong_years` (G-2135).
- Çeyrekler alınmaz: üçüncü çeyrekler bazı yıllarda dokuz aylık toplamdır.
- Açıklanma günü bilinmez: dönem sonundan 120 gün sonrası sayılır (`fundamentals_pit.GUESS_DAYS`).

Bilinen sınır: rakamların bir kısmı ilk açıklanan değil, sonraki raporda düzeltilmiş halidir (ör. satılan bölüm
çıkarılmış satış). Yahoo'nun ham kapanışı şirket bölünmesine göre de düzeltilmişse (Mercedes 2021 öncesi, ~%17) piyasa
değeri o kadar düşük çıkar; sayfanın piyasa değeri aynı fiyattan hesaplandığı için denetim bunu yakalamaz.
"""

from __future__ import annotations

import html
import re
import time
import urllib.request
from calendar import monthrange
from collections.abc import Callable, Iterable
from datetime import date, timedelta
from typing import Any

import pandas as pd

from vela.data import fundamentals_pit

VERSION = 1  # okuma kuralı değişince artırılır: şirketler yeniden okunur
KEY = "alman_gecmisi"  # şirketin kaydında: okunan sürüm; dönem kaydında: bu modülün eklediği yıl
SITE = "https://www.ariva.de/aktien/{page}/{part}"
PARTS = ("kennzahlen/fundamentale-kennzahlen", "unternehmen/bilanz-guv")
PAUSE, TIMEOUT = 2.0, 30
TOLERANCE, SHARE_TOLERANCE = 0.02, 0.10  # ortak yıllarda izin verilen fark
MIN_COMMON, MIN_AGREEING = 2, 0.6  # en az ortak yıl; bunların tutması gereken oranı
SHARE_GAP = 0.15  # iki yoldan hesaplanan pay sayısının izin verilen farkı
PRICE_DAYS = 10  # dönem sonu fiyatı en çok bu kadar gün eski olabilir

MARKET_CAP = "market_cap"  # sadece pay sayısını denetlemek için; kayda yazılmaz
ITEMS = {
    "Umsatz in Mio.": "revenue",
    "Bruttoertrag vom Umsatz in Mio.": "gross_profit",
    "Nettogewinn in Mio.": "net_income",
    "Operativer Cashflow in Mio.": "operating_cash_flow",
    "Free Cashflow in Mio.": "free_cash_flow",
    "Aktien im Umlauf in Mio.": "shares",
    "Marktkapitalisierung in Mio.": MARKET_CAP,
    "EBITDA in Mio.": "ebitda",
    "Operatives Ergebnis (EBIT) in Mio.": "operating_income",
    "Umlaufvermögen in Mio.": "current_assets",
    "Aktiva in Mio.": "total_assets",
    "kurzfristiges Fremdkapital in Mio.": "current_liabilities",
    "Fremdkapital in Mio.": "total_liabilities",
    "Eigenkapital in Mio.": "equity",
}
MONTHS = {name: number for number, name in enumerate(
    ("Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November",
     "Dezember"), start=1)}

# Sembol → sayfa adı. Linde plc yok: 2018'den önceki yıllar Praxair'indir, fiyat geçmişi de o tarihte başlar.
# RTL ve Ströer'in sayfası bulunamadı.
PAGES = {
    "8TRA.DE": "traton-se-aktie",
    "ADS.DE": "adidas-aktie",
    "AG1.DE": "auto1-group-se-aktie",
    "AIR.DE": "airbus-group-aktie",
    "AIXA.DE": "aixtron-se-aktie",
    "ALV.DE": "allianz-se-aktie",
    "AMV0.DE": "aumovio-se-aktie",
    "AT1.DE": "aroundtown-sa-aktie",
    "BAS.DE": "basf-se-aktie",
    "BAYN.DE": "bayer-ag-aktie",
    "BC8.DE": "bechtle-ag-aktie",
    "BEI.DE": "beiersdorf-ag-aktie",
    "BMW.DE": "bmw-ag-st-aktie",
    "BNR.DE": "brenntag-se-aktie",
    "CBK.DE": "commerzbank-ag-aktie",
    "CON.DE": "continental-aktie",
    "DB1.DE": "deutsche-boerse-ag-aktie",
    "DBK.DE": "deutsche-bank-aktie",
    "DEZ.DE": "deutz-ag-aktie",
    "DHER.DE": "delivery-hero-se-aktie",
    "DHL.DE": "dhl-ag-aktie",
    "DTE.DE": "deutsche-telekom-ag-aktie",
    "DTG.DE": "daimler-truck-holding-ag-aktie",
    "DWNI.DE": "deutsche-wohnen-se-aktie",
    "DWS.DE": "dws-group-gmbh-co-kgaa-aktie",
    "ELG.DE": "elmos-semiconductor-se-aktie",
    "ENR.DE": "siemens-energy-ag-aktie",
    "EOAN.DE": "e-on-se-aktie",
    "EVD.DE": "cts-eventim-kgaa-aktie",
    "EVK.DE": "evonik-industries-ag-aktie",
    "FME.DE": "fresenius-medical-care-ag-aktie",
    "FNTN.DE": "freenet-ag-aktie",
    "FPE3.DE": "fuchs-se-vz-aktie",
    "FRA.DE": "fraport-ag-aktie",
    "FRE.DE": "fresenius-se-co-kgaa-aktie",
    "FTK.DE": "flatexdegiro-se-aktie",
    "G1A.DE": "gea-group-ag-aktie",
    "G24.DE": "scout24-se-aktie",
    "GBF.DE": "bilfinger-se-aktie",
    "HAG.DE": "hensoldt-ag-aktie",
    "HEI.DE": "heidelberg-materials-ag-aktie",
    "HEN3.DE": "henkel-ag-co-kgaa-vz-aktie",
    "HFG.DE": "hellofresh-se-aktie",
    "HLE.DE": "hella-gmbh-co-kgaa-aktie",
    "HNR1.DE": "hannover-rueck-se-aktie",
    "HOT.DE": "hochtief-ag-aktie",
    "IFX.DE": "infineon-ag-aktie",
    "IOS.DE": "ionos-group-se-aktie",
    "JEN.DE": "jenoptik-ag-aktie",
    "KBX.DE": "knorr-bremse-ag-aktie",
    "KGX.DE": "kion-group-ag-aktie",
    "KRN.DE": "krones-ag-aktie",
    "LEG.DE": "leg-immobilien-se-aktie",
    "LHA.DE": "lufthansa-ag-aktie",
    "LXS.DE": "lanxess-ag-aktie",
    "MBG.DE": "mercedes-benz-group-ag-aktie",
    "MLP.DE": "mlp-se-aktie",
    "MRK.DE": "merck-kgaa-aktie",
    "MTX.DE": "mtu-aero-engines-ag-aktie",
    "MUV2.DE": "muenchner-rueckversicherungs-ag-aktie",
    "NDA.DE": "aurubis-ag-aktie",
    "NDX1.DE": "nordex-se-aktie",
    "NEM.DE": "nemetschek-se-aktie",
    "P911.DE": "porsche-ag-vz-aktie",
    "PAH3.DE": "porsche-automobil-holding-se-vz-aktie",
    "PSM.DE": "prosiebensat-1-media-se-aktie",
    "PUM.DE": "puma-se-aktie",
    "QIA.DE": "qiagen-nv-aktie",
    "R3NK.DE": "renk-group-ag-aktie",
    "RAA.DE": "rational-ag-aktie",
    "RHM.DE": "rheinmetall-aktie",
    "RWE.DE": "rwe-ag-aktie",
    "SAP.DE": "sap-se-aktie",
    "SDF.DE": "k-s-ag-aktie",
    "SHA0.DE": "schaeffler-ag-aktie",
    "SHL.DE": "siemens-healthineers-aktie",
    "SIE.DE": "siemens-aktie",
    "SMHN.DE": "suss-microtec-se-aktie",
    "SRT3.DE": "sartorius-ag-vz-aktie",
    "SY1.DE": "symrise-ag-aktie",
    "SZG.DE": "salzgitter-ag-aktie",
    "TEG.DE": "tag-immobilien-ag-aktie",
    "TKA.DE": "thyssenkrupp-ag-aktie",
    "TKMS.DE": "tkms-ag-co-kgaa-aktie",
    "TLX.DE": "talanx-se-aktie",
    "TUI1.DE": "tui-ag-aktie",
    "UTDI.DE": "united-internet-ag-aktie",
    "VNA.DE": "vonovia-se-aktie",
    "VOW.DE": "volkswagen-ag-st-aktie",
    "VOW3.DE": "volkswagen-ag-vz-aktie",
    "WAF.DE": "siltronic-ag-aktie",
    "WCH.DE": "wacker-chemie-ag-aktie",
    "ZAL.DE": "zalando-se-aktie",
}

Fetch = Callable[[str], str]


def _get(url: str) -> str:
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; vela/1.0)",
                                                   "Accept-Language": "de"})
    with urllib.request.urlopen(request, timeout=TIMEOUT) as response:  # noqa: S310 (sabit https adres)
        return response.read().decode("utf-8")


def _market(symbol: str) -> tuple[pd.Series, dict[date, float]]:
    """Yahoo'dan ham kapanışlar ve bölünmeler (gün → 1 payın kaç pay olduğu)."""
    import yfinance as yf

    from vela.data import loader

    prices = loader._fetch_yfinance(symbol, "1998-01-01", (date.today() + timedelta(days=1)).isoformat())
    prices.index = pd.DatetimeIndex(prices.index).tz_localize(None).normalize()
    splits = {day.date(): float(ratio) for day, ratio in yf.Ticker(symbol).splits.items() if ratio > 0}
    return prices[loader.RAW_CLOSE].dropna(), splits


def _rows(page: str) -> Iterable[list[str]]:
    for row in re.findall(r"<tr.*?</tr>", page, flags=re.S):
        cells = [" ".join(html.unescape(re.sub(r"<[^<>]*>", " ", re.sub(r'"[^"]*"', "", cell))).split())
                 for cell in re.findall(r"<t[dh]\b.*?</t[dh]>", row, flags=re.S)]
        if len(cells) > 2:  # dar ekranın tek hücreli başlık satırları atlanır
            yield cells


def _millions(text: str) -> float | None:
    found = re.fullmatch(r"(-?\d[\d.]*(?:,\d+)?)\s*[^\d\s%]?", text)
    return float(found[1].replace(".", "").replace(",", ".")) * 1e6 if found else None


def parse(page: str) -> dict[str, dict[str, float]]:
    """Sayfadaki yıllık tablolar: dönem sonu ("2005-12-31") → kalem → değer. "2004/2005" mali yılı 2005'te biter."""
    result: dict[str, dict[str, float]] = {}
    ends: list[str | None] = []
    for label, *cells in _rows(page):
        if heading := re.match(r"Fiskaljahr \(Ende: (\w+)\)", label):
            month = MONTHS[heading[1]]
            years = [re.search(r"(\d{4})$", cell) for cell in cells]
            ends = [f"{y[1]}-{month:02d}-{monthrange(int(y[1]), month)[1]}" if y else None for y in years]
        elif label in ITEMS:
            for end, cell in zip(ends, cells):
                if end and (value := _millions(cell)):  # 0: rakam yok demek
                    result.setdefault(end, {}).setdefault(ITEMS[label], value)
    return result


def agreeing_items(history: dict[str, dict[str, float]], annuals: list[dict]) -> set[str]:
    """İki kaynağın ortak yıllarında tutan kalemler (yıl, dönem sonunun yılı ve ayıyla eşlenir)."""
    by_month = {end[:7]: values for end, values in history.items()}
    agreeing = set()
    for item in fundamentals_pit.ROWS:
        limit = SHARE_TOLERANCE if item == "shares" else TOLERANCE
        pairs = [(by_month.get(r["end"][:7], {}).get(item), r["values"].get(item)) for r in annuals]
        same = [abs(ours / theirs - 1) <= limit for ours, theirs in pairs if ours is not None and theirs]
        if len(same) >= MIN_COMMON and sum(same) >= MIN_AGREEING * len(same):
            agreeing.add(item)
    return agreeing


def checked_shares(history: dict[str, dict[str, float]], raw_close: pd.Series,
                   splits: dict[date, float]) -> dict[str, float]:
    """Dönem sonu → o günkü pay sayısı. Piyasa değeri yazmayan yıl, iki yanındaki yıllar tutuyorsa alınır."""
    result: dict[str, float] = {}
    waiting: dict[str, float] = {}
    for end in sorted(history, reverse=True):
        day, shares, cap = date.fromisoformat(end), history[end].get("shares"), history[end].get(MARKET_CAP)
        if day > date.today() or not shares:
            continue
        for split_day, ratio in splits.items():
            if split_day > day:
                shares /= ratio
        near = raw_close[pd.Timestamp(day - timedelta(days=PRICE_DAYS)):pd.Timestamp(day)]
        if not cap or near.empty:
            waiting[end] = shares
            continue
        by_price = cap / float(near.iloc[-1])
        if abs(by_price / shares - 1) > SHARE_GAP:
            break
        result |= {**waiting, end: by_price}
        waiting = {}
    return result


def _full_annuals(records: list[dict]) -> list[dict]:
    """Net kârı olan yıllar. Yahoo'nun en eski yılında bazen tek kalem vardır (Fraport 2021: sadece birikmiş kâr);
    öyle yılın boş kalemlerini sayfa doldurur."""
    return sorted((r for r in records if r["kind"] == "A" and r["values"].get("net_income") is not None),
                  key=lambda r: r["end"])


def older_records(history: dict[str, dict[str, float]], records: list[dict],
                  shares: dict[str, float]) -> list[dict]:
    """`records`'un ilk dolu yılından önceki yılların kayıtları (`fundamentals_pit` biçiminde)."""
    annuals = _full_annuals(records)
    items = agreeing_items(history, annuals)
    result = []
    for end in sorted(end for end in history if end[:7] < annuals[0]["end"][:7]):
        known = {**history[end], "shares": shares.get(end)}
        values = {key: known.get(key) if key in items else None for key in fundamentals_pit.ROWS}
        if any(value is not None for key, value in values.items() if key != "shares"):
            available = date.fromisoformat(end) + timedelta(days=fundamentals_pit.GUESS_DAYS["A"])
            result.append({"end": end, "kind": "A", "available": available.isoformat(), "basis": "tahmini",
                           "values": values, "debt_unknown": True, KEY: VERSION})
    return result


def _unread(symbol: str, item: dict[str, Any]) -> bool:
    return symbol in PAGES and item.get(KEY) != VERSION


def _corrected(symbol: str, item: dict[str, Any]) -> dict[str, Any]:
    before = item.get("records") or []
    records = fundamentals_pit.without_wrong_years(symbol, before)
    return item if records is before else {**item, "records": records}


def missing(symbol: str, item: dict[str, Any]) -> bool:
    """Sayfası okunmamış ya da kaydında bilinen yanlış yıl duran şirket: gece işinde sıraya girer."""
    return _unread(symbol, item) or _corrected(symbol, item) is not item


def extend(symbol: str, item: dict[str, Any], get: Fetch = _get, market: Callable[[str], tuple] = _market,
           wait: Callable[[float], None] = time.sleep) -> dict[str, Any]:
    """Kayda eski yılları ekler (şirket başına bir kez); bilinen yanlış yılları siler (sayfa yeniden okunmaz).
    Listede olmayan sembolün kaydı aynen döner."""
    if not _unread(symbol, item):
        return _corrected(symbol, item)
    records = [r for r in item["records"] if KEY not in r]  # eski sürümün eklediği yıllar yeniden kurulur
    if len(_full_annuals(records)) < MIN_COMMON:  # denetlenemez: işaretlenmez, sonra yeniden denenir
        raise ValueError(f"Yahoo'da karşılaştıracak {MIN_COMMON} yıl yok")
    history: dict[str, dict[str, float]] = {}
    for part in PARTS:
        wait(PAUSE)
        found = parse(get(SITE.format(page=PAGES[symbol], part=part)))
        if not found:
            raise ValueError(f"{part}: sayfada yıllık tablo bulunamadı")
        for end, values in found.items():
            history.setdefault(end, {}).update(values)
    older = older_records(history, records, checked_shares(history, *market(symbol)))
    return _corrected(symbol, {**item, "records": fundamentals_pit.merge_records(records, older), KEY: VERSION})
