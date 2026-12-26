"""Endeks üyelerinin güncel ağırlıkları (G-1621).

Kaynak sırası (`current`):
1. Dolar endeksi: sabit ağırlık (`index_info.DOLLAR_BASKET`).
2. BIST: endeks kuralının kendisi (piyasa değeri × halka açık pay oranı), İş Yatırım'ın tek tablosundan hesaplanır.
   Halka açıklık şarttır: Garanti'nin toplam değerle payı %7,3, halka açık değerle %2,8'dir (26.12.2026, BIST 30).
3. Nikkei 225: Nikkei'nin yayımladığı ağırlık dosyası.
4. Diğerleri: endeksi birebir izleyen iShares fonunun açıkladığı hisse ağırlıkları.
5. Kaynak okunamazsa saklanan son dosya, kendi tarihiyle. O da yoksa piyasa değerine göre tahmin: sayfa, ısı
   haritasının piyasa değerleriyle hesaplar ve tahmin olduğunu yazar. Fiyat ağırlıklı endekste (Nikkei) tahmin yapılmaz.

Ağırlık dosyası bu bilgisayara iner ve günde bir yenilenir; depoya ya da veri paketine konmaz (yeniden dağıtılmaz).
"""

from __future__ import annotations

import csv
import html
import io
import json
import re
import threading
import time
import urllib.request
from collections.abc import Callable, Iterable
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any, NamedTuple

from vela.data.atomic import atomic_write_text
from vela.data.index_info import BASKET, BY_PRICE, DOLLAR_BASKET, INFO
from vela.data.store import _get_root

ISYATIRIM_TABLE = "https://www.isyatirim.com.tr/tr-tr/analiz/hisse/Sayfalar/Temel-Degerler-Ve-Oranlar.aspx"
NIKKEI_WEIGHTS = "https://indexes.nikkei.co.jp/nkave/archives/file/nikkei_stock_average_weight_en.csv"
FUND_URL = ("https://www.ishares.com/varnish-api/{service}-product-data/product-data/api/v1/get-fund-document"
            "?appType=PRODUCT_PAGE&appSubType=ISHARES&targetSite={site}&locale={locale}&portfolioId={number}"
            "&component=holdings&userType=individual")  # ürün sayfasındaki "indir" düğmesinin adresi
REGIONS = {"us": ("blk-one01", "us-ishares", "en_US"), "uk": ("uk-retail01", "ishares-uk", "en_GB")}
FUNDS = {  # etiket → (fonun adı, iShares sitesinin bölgesi, ürün numarası)
    "SP500": ("iShares Core S&P 500 ETF", "us", 239726),
    "NASDAQ100": ("iShares NASDAQ 100 UCITS ETF", "uk", 253741),
    "DAX40": ("iShares Core DAX UCITS ETF", "uk", 251464),
    "MDAX": ("iShares MDAX UCITS ETF", "uk", 251845),
    "FTSE100": ("iShares Core FTSE 100 UCITS ETF", "uk", 251795),
}
WEIGHT_COLUMNS = ("Weight (%)", "Market Weight")  # İngiltere sitesi, ABD sitesi (26.12.2026)
MAX_AGE = 24 * 3600  # saniye; dosya bundan yeniyse yeniden indirilmez
RETRY_AFTER = 600  # okunamayan kaynak bu kadar saniye yeniden denenmez
MIN_COVERAGE = 0.9  # üyelerin ve ağırlığın en az bu kadarı eşleşmezse dosya bu endeksin dosyası sayılmaz
TIMEOUT = 30
MAX_BYTES = 20_000_000

Fetch = Callable[[str], str]


class Weights(NamedTuple):
    day: str  # ağırlıkların günü (ISO)
    values: dict[str, float]  # sembol → pay (0–1)


def _fetch(url: str) -> str:
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; vela/1.0)"})
    with urllib.request.urlopen(request, timeout=TIMEOUT) as response:  # noqa: S310 (sabit https adres)
        return response.read(MAX_BYTES).decode("utf-8-sig", errors="replace")


def fund_url(tag: str) -> str:
    _, region, number = FUNDS[tag]
    service, site, locale = REGIONS[region]
    return FUND_URL.format(service=service, site=site, locale=locale, number=number)


def _ticker(symbol: str) -> str:
    """Kaynaklar arası ortak kod: "BRK-B", "BRK.B" ve "BRKB" aynı; borsa eki (.DE, .L, .T, .IS) sayılmaz."""
    return re.sub(r"[^A-Z0-9]", "", re.sub(r"\.(IS|DE|L|T)$", "", symbol.upper()))


def _number(text: str) -> float | None:
    try:
        return float(text.replace(",", "").replace("%", "").strip())
    except ValueError:
        return None


def _day(text: str) -> str:
    """"Dec 24, 2026", "24/Dec/2026" ya da "2026/12/24" → "2026-12-24"."""
    for form in ("%b %d, %Y", "%d/%b/%Y", "%d-%b-%Y", "%Y/%m/%d", "%Y-%m-%d"):
        try:
            return datetime.strptime(text.strip(), form).date().isoformat()
        except ValueError:
            continue
    raise ValueError(f"Ağırlık dosyasının tarihi okunamadı: {text[:40]!r}")


def _table(text: str, columns: Iterable[str]) -> tuple[list[list[str]], list[dict[str, str]]]:
    """CSV'nin başlık satırından önceki satırları ve başlıktan sonraki kayıtları."""
    rows = list(csv.reader(io.StringIO(text)))
    for at, row in enumerate(rows):
        names = [name.strip() for name in row]
        if all(column in names for column in columns):
            return rows[:at], [dict(zip(names, values)) for values in rows[at + 1:] if len(values) == len(names)]
    raise ValueError("Ağırlık dosyasının sütunları tanınmadı.")


def parse_fund(text: str, symbols: list[str]) -> Weights:
    """iShares "holdings" dosyası. Nakit ve vadeli satırları sayılmaz: pay, fondaki hisselerin toplamına göredir."""
    head, rows = _table(text, ("Ticker", "Asset Class"))
    column = next((name for name in WEIGHT_COLUMNS if rows and name in rows[0]), None)
    if column is None:
        raise ValueError("Ağırlık dosyasının ağırlık sütunu tanınmadı.")
    day = next((_day(row[1]) for row in head if len(row) > 1 and row[0].strip().startswith("Fund Holdings as of")), None)
    if day is None:
        raise ValueError("Ağırlık dosyasında tarih yok.")
    found: dict[str, float] = {}
    for row in rows:
        weight = _number(row[column])
        if row["Asset Class"].strip() == "Equity" and weight is not None:
            found[_ticker(row["Ticker"])] = found.get(_ticker(row["Ticker"]), 0.0) + weight
    return Weights(day, _matched(found, symbols))


def parse_nikkei(text: str, symbols: list[str]) -> Weights:
    """Nikkei'nin ağırlık dosyası: Date of Data, Code, …, Weight ("1.23%")."""
    _, rows = _table(text, ("Date of Data", "Code", "Weight"))
    found = {_ticker(row["Code"]): weight for row in rows if (weight := _number(row["Weight"])) is not None}
    if not found:
        raise ValueError("Ağırlık dosyası boş.")
    return Weights(_day(rows[0]["Date of Data"]), _matched(found, symbols))


_ROW = re.compile(r"<tr>(.*?)</tr>", re.S)
_CELL = re.compile(r"<td[^>]*>(.*?)</td>", re.S)


def parse_isyatirim(text: str, symbols: list[str], today: date) -> Weights:
    """İş Yatırım "Temel Değerler" özeti: kod, ad, sektör, kapanış, piyasa değeri (TL, $), halka açıklık (%), sermaye."""
    start = text.find('id="temelTBody_Ozet"')
    if start < 0:
        raise ValueError("İş Yatırım tablosu bulunamadı.")
    found = {}
    for row in _ROW.findall(text[start:text.find("</tbody>", start)]):
        cells = [html.unescape(re.sub(r"<[^>]*>", "", cell)).strip() for cell in _CELL.findall(row)]
        if len(cells) != 8:
            continue
        value, share = (_number(cells[at].replace(".", "").replace(",", ".")) for at in (4, 6))
        if value and share and 0 < share <= 100:
            found[_ticker(cells[0])] = value * share / 100
    wanted = {_ticker(symbol) for symbol in symbols}  # tabloda bütün borsa var; pay yalnız üyelerin toplamına göre
    return Weights(today.isoformat(), _matched({code: v for code, v in found.items() if code in wanted}, symbols))


def _matched(found: dict[str, float], symbols: list[str]) -> dict[str, float]:
    """Üyelerin payı (0–1). Dosya bu endeksinkine benzemiyorsa ValueError: yanlış ağırlık göstermektense tahmin."""
    total = sum(found.values())
    if total <= 0:
        raise ValueError("Ağırlık dosyası boş.")
    values = {symbol: found[_ticker(symbol)] / total for symbol in symbols if _ticker(symbol) in found}
    if len(values) < MIN_COVERAGE * len(symbols) or sum(values.values()) < MIN_COVERAGE:
        raise ValueError(f"Ağırlık dosyası üye listesiyle uyuşmuyor ({len(values)}/{len(symbols)} hisse).")
    return values


def _read(tag: str, symbols: list[str], fetch: Fetch) -> Weights:
    if tag.startswith("BIST"):
        return parse_isyatirim(fetch(ISYATIRIM_TABLE), symbols, datetime.now(UTC).date())
    if tag == "N225":
        return parse_nikkei(fetch(NIKKEI_WEIGHTS), symbols)
    return parse_fund(fetch(fund_url(tag)), symbols)


def _source(tag: str) -> tuple[str, str]:
    """(ağırlığın türü, kaynağın adı)"""
    if tag.startswith("BIST"):
        return "halka_acik", "İş Yatırım"
    return ("resmi", "Nikkei") if tag == "N225" else ("fon", FUNDS[tag][0])


_guard = threading.Lock()
_locks: dict[str, threading.Lock] = {}
_unsaved: dict[str, tuple[float, Weights]] = {}  # indi ama yazılamadı (disk dolu, klasör salt okunur): (indiği an, ağırlıklar)
_failed: dict[str, float] = {}  # dosya yolu → son başarısız denemenin anı (time.monotonic)


def _saved(path: Path) -> Weights | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return Weights(str(data["day"]), {str(symbol): float(value) for symbol, value in data["values"].items()})
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def current(index: str, symbols: list[str], *, store_root=None, fetch: Fetch | None = None) -> dict[str, Any]:
    """Endeksin ağırlıkları: `kind` (sabit, halka_acik, resmi, fon, tahmin ya da None), `source`, `day`, `values`."""
    info = INFO.get(index)
    empty = {"kind": None, "source": None, "day": None, "values": {}}
    if info is None or not symbols:
        return empty
    if info.kind == BASKET:
        return {**empty, "kind": "sabit", "source": info.provider,
                "values": {pair: weight / 100 for pair, weight in DOLLAR_BASKET}}
    path = _get_root(store_root) / "endeks-agirlik" / f"{info.tag}.json"
    key = str(path.resolve())
    with _guard:
        lock = _locks.setdefault(key, threading.Lock())
    with lock:  # aynı endeks iki kez açılırsa dosya bir kez iner
        weights = _saved(path)
        fresh = weights is not None and time.time() - path.stat().st_mtime < MAX_AGE
        if not fresh and key in _unsaved and time.monotonic() - _unsaved[key][0] < MAX_AGE:
            weights, fresh = _unsaved[key][1], True
        waiting = key in _failed and time.monotonic() - _failed[key] < RETRY_AFTER
        if not fresh and not waiting:
            try:
                weights = _read(info.tag, symbols, fetch or _fetch)
            except Exception:  # noqa: BLE001 (kaynak kapalı ya da biçimi değişmiş: eldeki dosya ya da tahmin)
                _failed[key] = time.monotonic()
            else:
                _failed.pop(key, None)
                _unsaved.pop(key, None)
                try:
                    atomic_write_text(path, json.dumps({"day": weights.day, "values": weights.values}))
                except OSError:
                    _unsaved[key] = (time.monotonic(), weights)
    if weights is None:
        return {**empty, "kind": None if info.method == BY_PRICE else "tahmin"}
    kind, source = _source(info.tag)
    return {"kind": kind, "source": source, "day": weights.day,
            "values": {symbol: weights.values[symbol] for symbol in symbols if symbol in weights.values}}
