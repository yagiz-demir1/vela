"""Türkiye şirket bildirimleri: KAP'tan (Kamuyu Aydınlatma Platformu) bildirim başlıkları (Yağız 10.12).

Haber arşivine (`data/news.py`) `kap` kaynağı olarak girer (tür: `sirket`). Kurallar:
- KAP sık sorguyu engelliyor: bir çalışma **tek istek** atar (son `LOOKBACK_DAYS` günün bütün şirket bildirimleri,
  `disclosure/members/byCriteria`). Ayrı ve seyrek çalışır (`--kaynak kap`, varsayılan okumada yok). 429 gelirse
  tekrar denenmez: bir sonraki çalışma aynı günleri yine kapsar (arşiv tekrarı atar).
- Sadece başlık, bağlantı ve zaman saklanır: başlık "SEMBOL Konu: KAP özeti" (özet KAP'ın kendi tek satırıdır,
  `SUMMARY_CHARS` ile kısaltılır); bildirimin metni ve ekleri indirilmez.
- Sadece izlenen BIST hisseleri (`veri/semboller.csv`, borsa BIST, sınıf hisse). Birden çok sembollü bildirimde
  izlenen ilk sembol başlığa yazılır (sert hareket açıklamasında o şirkete aday olur).
- Zaman: `publishDate` İstanbul saatidir ("GG.AA.YYYY SS:DD:ss") → UTC.
"""

from __future__ import annotations

import json
import re
import urllib.request
from collections.abc import Callable
from zoneinfo import ZoneInfo

import pandas as pd

QUERY_URL = "https://www.kap.org.tr/tr/api/disclosure/members/byCriteria"
DETAIL_URL = "https://www.kap.org.tr/tr/Bildirim/{index}"
REFERER = "https://www.kap.org.tr/tr/bildirim-sorgu"
LOOKBACK_DAYS = 2
SUMMARY_CHARS = 160
MAX_BYTES = 20_000_000
ZONE = ZoneInfo("Europe/Istanbul")
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; vela/1.0; +https://github.com/yagiz-demir1/vela)",
           "Accept": "application/json, text/plain, */*", "Accept-Language": "tr-TR,tr;q=0.9",
           "Content-Type": "application/json", "Referer": REFERER}

Post = Callable[[str, dict], bytes | str]


def default_post(url: str, body: dict) -> bytes:
    request = urllib.request.Request(url, data=json.dumps(body).encode(), headers=HEADERS, method="POST")
    with urllib.request.urlopen(request, timeout=60) as response:  # noqa: S310 (sabit resmi adres)
        data = response.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("KAP cevabı çok büyük")
    return data


def bist_tickers(symbols: pd.DataFrame) -> list[str]:
    """İzlenen BIST hisseleri, ".IS" olmadan (KAP kodu). Endekslerden çıkmış hisseler (G-995) haber akışına girmez."""
    rows = symbols[(symbols["exchange"] == "BIST") & (symbols["asset_class"] == "hisse")]
    if "indices" in rows:
        rows = rows[rows["indices"].map(len) > 0]
    return [s[:-3] if s.endswith(".IS") else s for s in dict.fromkeys(rows["symbol"])]


def published_utc(value: str) -> str:
    """'28.11.2026 18:30:05' (İstanbul) → '2026-11-28T15:30:05Z'; okunamazsa boş."""
    text = str(value or "").strip()
    clock = None
    for pattern in ("%d.%m.%Y %H:%M:%S", "%d.%m.%Y %H:%M"):
        try:
            clock = pd.to_datetime(text, format=pattern)
            break
        except (ValueError, TypeError):
            continue
    if clock is None:
        if not re.match(r"^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}", text):
            return ""
        try:  # ISO: saat dilimi varsa o, yoksa İstanbul
            clock = pd.Timestamp(text)
        except (ValueError, TypeError):
            return ""
    if clock.tzinfo is None:
        clock = clock.tz_localize(ZONE)
    return clock.tz_convert("UTC").strftime("%Y-%m-%dT%H:%M:%SZ")


def title(code: str, subject: str, summary: str) -> str:
    subject = " ".join(str(subject or "Bildirim").split())
    summary = " ".join(str(summary or "").split())
    if len(summary) > SUMMARY_CHARS:
        summary = summary[:SUMMARY_CHARS - 1].rstrip() + "…"
    return f"{code} {subject}" + (f": {summary}" if summary else "")


def body(today: pd.Timestamp) -> dict:
    start = (today - pd.Timedelta(days=LOOKBACK_DAYS - 1)).strftime("%Y-%m-%d")
    return {"fromDate": start, "toDate": today.strftime("%Y-%m-%d"), "memberType": "", "mkkMemberOidList": [],
            "inactiveMkkMemberOidList": [], "disclosureClass": "", "subjectList": [], "isLate": "",
            "mainSector": "", "sector": "", "subSector": "", "marketOid": "", "index": "", "bdkReview": "",
            "bdkMemberOidList": [], "year": "", "term": "", "ruleType": "", "period": "", "fromSrc": False,
            "srcCategory": "", "disclosureIndexList": []}


def read(post: Post | None = None, *, tickers: list[str] | None = None, today: pd.Timestamp | None = None) -> list[dict]:
    """Son günlerin izlenen şirket bildirimleri → [{"title", "url", "published_utc"}]. Tek istek."""
    if tickers is None:
        from vela.data.symbols import load_symbols

        tickers = bist_tickers(load_symbols())
    tracked = {t.upper() for t in tickers}
    today = (pd.Timestamp.now(tz=ZONE).tz_localize(None) if today is None else pd.Timestamp(today)).normalize()
    rows = json.loads((post or default_post)(QUERY_URL, body(today)))
    if not isinstance(rows, list):
        raise ValueError("KAP cevabı liste değil")
    items = []
    for row in rows:
        if not isinstance(row, dict) or row.get("disclosureIndex") in (None, ""):
            continue
        codes = [c.strip().upper() for c in str(row.get("stockCodes") or "").split(",") if c.strip()]
        code = next((c for c in codes if c in tracked), None)
        if code is None:
            continue
        try:
            index = int(row["disclosureIndex"])
        except (TypeError, ValueError):
            continue
        items.append({"title": title(code, row.get("subject"), row.get("summary")),
                      "url": DETAIL_URL.format(index=index), "published_utc": published_utc(row.get("publishDate"))})
    return items
