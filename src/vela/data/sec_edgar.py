"""ABD şirket bildirimleri: SEC EDGAR'dan 8-K, 10-Q, 10-K, 6-K başlıkları (KAP'ın ABD karşılığı; Yağız 09.12).

Haber arşivine (`data/news.py`) `sec_edgar` kaynağı olarak girer (tür: `sirket`). Kurallar:
- Sadece başlık, bağlantı ve zaman saklanır; başlık bizim kurduğumuz kısa etikettir ("AAPL 8-K: Faaliyet sonuçları
  (2.02)"), bildirimin metni indirilmez.
- İzlenen şirketler: `veri/semboller.csv`'deki NYSE/NASDAQ hisseleri. SEC'in şirket listesinden (`company_tickers.json`)
  sembol → CIK eşlenir; karşılığı olmayan sembol sorulmaz.
- SEC kuralları: istekte ad ve iletişim e-postası olan User-Agent (`VELA_SEC_KULLANICI` ortam değişkeni; yoksa istek
  atılmaz) ve saniyede en çok 10 istek (burada 5).
- Zaman: SEC'in `acceptanceDateTime` alanı UTC'dir (sonundaki "Z"). G-1053'e kadar New York saati sayılıyordu ve
  başlıklar 4–5 saat ileride görünüyordu; eski satırlar yeniden okununca düzelir (`news.RETIMED`).
- Sadece son `LOOKBACK_DAYS` gün (geçici olarak `REPAIR_FROM`'dan beri) alınır (arşiv zaten tekrarı atar). Şirketlerin yarısı ya da fazlası okunamazsa hata.
"""

from __future__ import annotations

import json
import os
import threading
import time
from collections.abc import Callable

import pandas as pd

TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik:010d}.json"
ARCHIVE_URL = "https://www.sec.gov/Archives/edgar/data/{cik}/{accession}/{document}"
ENV_AGENT = "VELA_SEC_KULLANICI"
PER_SECOND = 5
LOOKBACK_DAYS = 30
# G-1053: yanlış saatle yazılan satırların hepsi (arşivin SEC'i ilk okuduğu 22.12'den 30 gün geriye) yeniden okunup
# düzelsin diye `REPAIR_UNTIL` gününe kadar en az bu tarihe dönülür. Aynı bildirim ikinci kez satır olmaz.
REPAIR_FROM, REPAIR_UNTIL = pd.Timestamp("2026-11-22"), pd.Timestamp("2027-01-22")
US_EXCHANGES = ("NYSE", "NASDAQ")

FORMS = {
    "8-K": None,  # 8-K başlığı maddelerden kurulur
    "8-K/A": None,
    "6-K": "Yabancı şirket duyurusu",
    "10-Q": "Çeyrek raporu",
    "10-K": "Yıllık rapor",
    "20-F": "Yıllık rapor (yabancı şirket)",
    "40-F": "Yıllık rapor (Kanada)",
}
ITEMS = {
    "1.01": "Önemli anlaşma", "1.02": "Önemli anlaşmanın sona ermesi", "1.03": "İflas ya da kayyum",
    "1.05": "Siber güvenlik olayı", "2.01": "Varlık alımı ya da satışı", "2.02": "Faaliyet sonuçları",
    "2.03": "Yeni borç yükümlülüğü", "2.04": "Borcun hızlanması", "2.05": "Yeniden yapılanma maliyeti",
    "2.06": "Değer düşüklüğü", "3.01": "Borsa kotu bildirimi", "3.02": "Kayıtsız pay satışı",
    "3.03": "Pay sahibi haklarında değişiklik", "4.01": "Denetçi değişikliği",
    "4.02": "Geçmiş mali tablolara güvenilmemeli", "5.01": "Kontrol değişikliği", "5.02": "Yönetici değişikliği",
    "5.03": "Esas sözleşme değişikliği", "5.07": "Genel kurul oylaması", "7.01": "Kamuya açıklama (Reg FD)",
    "8.01": "Diğer önemli olay", "9.01": "Mali tablolar ve ekler",
}

Fetch = Callable[[str], bytes | str]


def user_agent() -> str:
    value = os.environ.get(ENV_AGENT, "").strip()
    if not value:  # uygulamada anahtarlar.env'de de durabilir (Gemini anahtarlarıyla aynı dosya; G-286)
        from vela.research.keys import _read_file, key_file
        value = _read_file(key_file()).get(ENV_AGENT, "").strip()
    if "@" not in value:
        raise RuntimeError(f"SEC iletişim bilgisi yok: {ENV_AGENT} ortam değişkenine 'Ad e-posta' yazılmalı "
                           "(SEC, iletişim adresi olmayan otomatik istekleri engelliyor)")
    return value


class Throttle:
    """İstekler arasında en az 1/`per_second` saniye bırakır (iş parçacıkları arasında da)."""

    def __init__(self, per_second: float = PER_SECOND):
        self.gap = 1.0 / per_second
        self._last: float | None = None
        self._lock = threading.Lock()

    def wait(self) -> None:
        with self._lock:
            now = time.monotonic()
            if self._last is not None and now - self._last < self.gap:
                time.sleep(self.gap - (now - self._last))
                now = time.monotonic()
            self._last = now


GATE = Throttle()


def us_tickers(symbols: pd.DataFrame) -> list[str]:
    rows = symbols[symbols["exchange"].isin(US_EXCHANGES) & (symbols["asset_class"] == "hisse")]
    return [s for s in dict.fromkeys(rows["symbol"]) if not s.startswith("^")]


def accepted_utc(value: str) -> str:
    """'2026-11-28T16:30:05.000Z' (UTC) → '2026-11-28T16:30:05Z'; okunamazsa boş."""
    try:
        moment = pd.Timestamp(str(value))
        moment = moment.tz_localize("UTC") if moment.tzinfo is None else moment.tz_convert("UTC")
        return moment.strftime("%Y-%m-%dT%H:%M:%SZ")
    except (ValueError, TypeError):
        return ""


def title(ticker: str, form: str, items: str) -> str:
    label = FORMS.get(form)
    if label is None:
        codes = [code.strip() for code in str(items or "").split(",") if code.strip()]
        label = "; ".join(f"{ITEMS.get(code, 'Madde')} ({code})" for code in codes) or "Önemli olay"
    return f"{ticker} {form}: {label}"


def _company(fetch: Fetch, ticker: str, cik: int, since: pd.Timestamp) -> list[dict]:
    data = json.loads(fetch(SUBMISSIONS_URL.format(cik=cik)))
    recent = data["filings"]["recent"]
    items = []
    for i, form in enumerate(recent["form"]):
        if form not in FORMS or pd.Timestamp(recent["filingDate"][i]) < since:
            continue
        accession = str(recent["accessionNumber"][i])
        items.append({"title": title(ticker, form, (recent.get("items") or [""] * (i + 1))[i]),
                      "url": ARCHIVE_URL.format(cik=cik, accession=accession.replace("-", ""),
                                                document=recent["primaryDocument"][i]),
                      "published_utc": accepted_utc(recent["acceptanceDateTime"][i])})
    return items


def read(fetch: Fetch, *, tickers: list[str] | None = None, today: pd.Timestamp | None = None) -> list[dict]:
    """İzlenen şirketlerin son bildirimleri → [{"title", "url", "published_utc"}]."""
    if tickers is None:
        from vela.data.symbols import load_symbols

        tickers = us_tickers(load_symbols())
    day = (pd.Timestamp.now() if today is None else pd.Timestamp(today)).normalize()
    since = day - pd.Timedelta(days=LOOKBACK_DAYS)
    if day < REPAIR_UNTIL:
        since = min(since, REPAIR_FROM)
    mapping = {str(row["ticker"]).upper(): int(row["cik_str"]) for row in json.loads(fetch(TICKERS_URL)).values()}
    known = [(t, mapping[t.upper()]) for t in tickers if t.upper() in mapping]
    found, failed = [], []
    for ticker, cik in known:
        try:
            found.extend(_company(fetch, ticker, cik, since))
        except (OSError, ValueError, KeyError, IndexError, TypeError) as error:
            failed.append(f"{ticker}: {type(error).__name__}")
    if known and len(failed) * 2 >= len(known) and failed:
        raise RuntimeError(f"{len(failed)}/{len(known)} şirket okunamadı (ör. {', '.join(failed[:3])})")
    return found
