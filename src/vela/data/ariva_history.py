"""Alman, İngiliz ve Japon şirketlerinin uzun yıllık mali geçmişi (G-997, Yağız 23.12: "DAX'a odaklanalım"; G-998).

Yahoo sadece son 4–5 yılı verir; F/K, PD/DD, ROE gibi kurallar bu yüzden ancak son yıllarda denenebiliyordu.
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
- Raporu borsa fiyatından başka para biriminde olan şirkette (ör. Shell: dolar, peni) pay sayısı alınmaz: program orada
  F/K ve PD/DD'yi zaten hesaplamaz. Sayfa, rapor para biriminin değiştiği yılı işaretlemez (bütün rakamlarda "GBX" yazar);
  o şirketlerde ancak listedeki `first_year`dan sonrası alınır.
- Çeyrekler alınmaz: üçüncü çeyrekler bazı yıllarda dokuz aylık toplamdır.
- Açıklanma günü bilinmez: dönem sonundan 120 gün sonrası sayılır (`fundamentals_pit.GUESS_DAYS`).

Bilinen sınır: rakamların bir kısmı ilk açıklanan değil, sonraki raporda düzeltilmiş halidir (ör. satılan bölüm
çıkarılmış satış). Yahoo'nun ham kapanışı şirket bölünmesine göre de düzeltilmişse (Mercedes 2021 öncesi, ~%17) piyasa
değeri o kadar düşük çıkar; sayfanın piyasa değeri aynı fiyattan hesaplandığı için denetim bunu yakalamaz.
"""

from __future__ import annotations

import csv
import html
import re
import time
import urllib.request
from calendar import monthrange
from collections.abc import Callable, Iterable
from datetime import date, timedelta
from functools import cache
from pathlib import Path
from typing import Any, NamedTuple

import pandas as pd

from vela.data import fundamentals_pit
from vela.data.symbols import get_symbol

VERSION = 2  # okuma kuralı değişince artırılır: şirketler yeniden okunur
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
LOST_REVENUE = 20  # hem önce hem sonra bu kadar kat büyük cirosu olan yılın cirosu yanlış satırdan okunmuştur
MONTHS = {name: number for number, name in enumerate(
    ("Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November",
     "Dezember"), start=1)}

PAGES_FILE = Path(__file__).resolve().parents[3] / "veri" / "ariva_sayfalari.csv"


class Page(NamedTuple):
    name: str
    first_year: int  # daha eski yıllar alınmaz (başka para birimi, başka şirket ya da bozuk ölçek); 0: sınır yok


@cache
def pages() -> dict[str, Page]:
    """Sembol → sayfa (sadece gece işi kullanır; dosya programın paketinde yoktur)."""
    with PAGES_FILE.open(encoding="utf-8", newline="") as file:
        return {row["symbol"]: Page(row["page"], int(row["first_year"] or 0)) for row in csv.DictReader(file)}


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
    found = re.fullmatch(r"(-?\d[\d.]*(?:,\d+)?)\s*[^\d\s%]{0,3}", text)  # birim: "€", "¥", "GBX"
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


def joined(history: dict[str, dict[str, float]], found: dict[str, dict[str, float]]) -> dict[str, dict[str, float]]:
    """İki sayfanın kalemleri yıla göre birleşir. Mali yılı değişmiş şirkette "Bilanz" sayfası ilk yılın ayını, "Kennzahlen"
    (`history`) bugünküyü yazar; bugünkü geçerlidir. Değişiklikten önceki yıllar böylece geç bilinmiş sayılır; ay geriye
    gittiyse (ör. Aralık → Haziran) erken bilinmiş olurdu: o şirketin eski yılları listede `first_year` ile kesilir."""
    ends = {end[:4]: end for end in history}
    result = {end: dict(values) for end, values in history.items()}
    for end, values in found.items():
        result.setdefault(ends.get(end[:4], end), {}).update(values)
    return result


def without_lost_revenue(history: dict[str, dict[str, float]]) -> dict[str, dict[str, float]]:
    """Sayfa bazı yıllarda cironun yerine küçük bir alt kalemi yazar (MLP 2009–2010: 598 milyondan 8 milyona): o ciro boş kalır."""
    years = sorted(end for end, values in history.items() if values.get("revenue"))
    amounts = [abs(history[end]["revenue"]) for end in years]
    lost = {end for i, end in enumerate(years) if 0 < i < len(years) - 1
            and LOST_REVENUE * amounts[i] < min(max(amounts[:i]), max(amounts[i + 1:]))}
    return {end: {key: value for key, value in values.items() if key != "revenue" or end not in lost}
            for end, values in history.items()}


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


def missing(symbol: str, item: dict[str, Any]) -> bool:
    return symbol in pages() and item.get(KEY) != VERSION


def extend(symbol: str, item: dict[str, Any], get: Fetch = _get, market: Callable[[str], tuple] = _market,
           wait: Callable[[float], None] = time.sleep) -> dict[str, Any]:
    """Kayda eski yılları ekler (şirket başına bir kez). Listede olmayan sembolün kaydı aynen döner."""
    if not missing(symbol, item):
        return item
    records = [r for r in item["records"] if KEY not in r]  # eski sürümün eklediği yıllar yeniden kurulur
    if len(_full_annuals(records)) < MIN_COMMON:  # denetlenemez: işaretlenmez, sonra yeniden denenir
        raise ValueError(f"Yahoo'da karşılaştıracak {MIN_COMMON} yıl yok")
    page = pages()[symbol]
    history: dict[str, dict[str, float]] = {}
    for part in PARTS:
        wait(PAUSE)
        found = parse(get(SITE.format(page=page.name, part=part)))
        if not found:
            raise ValueError(f"{part}: sayfada yıllık tablo bulunamadı")
        history = joined(history, found)
    history = without_lost_revenue({end: values for end, values in history.items() if int(end[:4]) >= page.first_year})
    scale = fundamentals_pit.price_scale(symbol, item.get("currency"), get_symbol(symbol)["currency"])
    shares: dict[str, float] = {}
    if scale is not None:  # rapor ve borsa para birimi farklıysa fiyat oranları zaten hesaplanmaz
        closes, splits = market(symbol)
        shares = checked_shares(history, closes * scale, splits)
    older = older_records(history, records, shares)
    return {**item, "records": fundamentals_pit.merge_records(records, older), KEY: VERSION}
