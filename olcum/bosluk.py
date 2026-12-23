"""Geçici ölçüm (birleştirilmez): Yahoo'nun ham günlük cevabında son biten günün satırı var mı, kapanışı boş mu?

Fiyat yazılmaz: yalnız var/yok, saat ve sonradan dolan kapanışla yüzde fark.
"""
import sys
import time
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from yfinance.data import YfData

SYMBOLS = ["THYAO.IS", "GARAN.IS", "KCHOL.IS", "XU100.IS", "SAP.DE", "SIE.DE", "DHL.DE", "^GDAXI", "AZN.L", "HSBA.L",
           "^FTSE", "7203.T", "6758.T", "^N225", "AAPL", "JPM", "GM", "^GSPC", "^NDX"]
kept: dict[tuple[str, str], float] = {}


def chart(symbol, **params):
    r = YfData().get(url=f"https://query2.finance.yahoo.com/v8/finance/chart/{symbol}", params=params)
    return r.json()["chart"]["result"][0]


def look(symbol):
    now = int(time.time())
    res = chart(symbol, period1=now - 12 * 86400, period2=now + 86400, interval="1d", events="div,splits")
    meta = res["meta"]
    zone = ZoneInfo(meta["exchangeTimezoneName"])
    day = lambda t: datetime.fromtimestamp(t, zone).strftime("%m-%d")  # noqa: E731
    closes = res["indicators"]["quote"][0].get("close") or []
    rows = [(day(t), c) for t, c in zip(res.get("timestamp") or [], closes)]
    price, at = meta.get("regularMarketPrice"), meta.get("regularMarketTime")
    last = day(at)
    found = [c for d, c in rows if d == last]
    state = "YOK" if not found else "BOŞ" if found[-1] is None else "var"
    diff = ""
    if state == "var" and price:
        diff = f" satır/meta {100 * (found[-1] / price - 1):+.3f}%"
    if state != "var" and price:
        kept[(symbol, last)] = price
    for (s, d), old in list(kept.items()):
        now_there = [c for x, c in rows if x == d and c is not None]
        if s == symbol and now_there:
            diff += f" | {d} doldu, saklanan meta fiyatından farkı {100 * (now_there[-1] / old - 1):+.3f}%"
            del kept[(s, d)]
    hours = chart(symbol, range="5d", interval="1h")
    hq = hours["indicators"]["quote"][0].get("close") or []
    hourly = sum(1 for t, c in zip(hours.get("timestamp") or [], hq) if day(t) == last and c is not None)
    tail = " ".join(f"{d}{'' if c is not None else '(boş)'}" for d, c in rows[-3:])
    return (f"{symbol:9} meta günü {last} {datetime.fromtimestamp(at, zone):%H:%M} durum={state} son satırlar: {tail} "
            f"saatlik={hourly}{diff}")


end = time.time() + float(sys.argv[1]) * 60
while True:
    print(f"--- {datetime.now(UTC):%m-%d %H:%M} UTC", flush=True)
    for s in SYMBOLS:
        try:
            print(look(s), flush=True)
        except Exception as error:  # noqa: BLE001
            print(f"{s:9} HATA {type(error).__name__} {str(error)[:100]}", flush=True)
        time.sleep(0.5)
    if time.time() + 1200 > end:
        break
    time.sleep(1200)
