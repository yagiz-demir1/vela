"""Sembol listesi gerçek veri kontrolü: her sembol yeni arayüzün API'sinden gerçekten açılıyor mu?

`veri/semboller.csv`'deki her sembol için `/api/candles` 1d, 1w ve 1mo zaman dilimleriyle istenir; veri
Yahoo Finance'ten indirilir (testlerden ayrı, internete çıkar). Yanlış ya da artık olmayan kodlar, boş
veri ve sunucu hataları (ör. JSON'a giremeyen NaN) burada görünür. Verisi diğerlerinden 7 günden fazla geride
kalan sembol de sorun sayılır (ör. kod değişmiş ya da bölünmeden sonra kaynak veri vermiyor).

Bilinen sorunlar (`bilinen_sorunlar.csv`: sembol, son tarih, neden) son tarihe kadar iş akışını kırmızı yapmaz;
böylece kalıcı kırmızı yeni sorunları gizlemez. Yeni sorun ya da son tarihi geçmiş bilinen sorun varsa çıkış kodu 1.
Sorunu kalmayan bilinen sembol özette "listeden çıkarılabilir" diye yazılır.
"""

import csv
import os
import sys
import tempfile
import time
from datetime import UTC, date, datetime
from pathlib import Path

from fastapi.testclient import TestClient

from vela.data.store import read_prices
from vela.data.symbols import is_delisted, load_symbols
from vela.web.app import create_app

TIMEFRAMES = ("1d", "1w", "1mo")
STALE_DAYS = 7
QUOTE_CHUNK = 60  # `/api/quotes` bir istekte en fazla 60 sembol kabul eder
KNOWN_FILE = Path(__file__).with_name("bilinen_sorunlar.csv")


def check(client, symbol: str) -> dict:
    row = {"symbol": symbol}
    for timeframe in TIMEFRAMES:
        for attempt in range(2):  # Yahoo ara sıra geçici hata veriyor; bir kez daha denenir
            response = client.get("/api/candles", params={"symbol": symbol, "timeframe": timeframe})
            if response.status_code == 200 or attempt == 1:
                break
            time.sleep(3)
        if response.status_code != 200:
            try:
                detail = response.json().get("detail", "")
            except ValueError:
                detail = response.text[:200]
            row[timeframe] = f"HATA {response.status_code}: {str(detail)[:160]}"
            continue
        candles = response.json()["candles"]
        if not candles:
            row[timeframe] = "BOŞ"
            continue
        first = time.strftime("%Y-%m-%d", time.gmtime(candles[0]["time"]))
        last = time.strftime("%Y-%m-%d", time.gmtime(candles[-1]["time"]))
        row[timeframe] = f"{len(candles)} mum ({first} … {last})"
        if timeframe == "1d":
            row["last_time"] = candles[-1]["time"]
    return row


def warm(client, symbols: list[str], chunk: int = QUOTE_CHUNK) -> None:
    """Sembolleri programın yaptığı gibi toplu ister (`/api/quotes`): eskimiş semboller aynı anda indirilir (08.12).

    Böylece aynı anda indirme gerçek veriyle de sınanır ve kontrol kısalır; sonuçlara tek tek `check` bakar
    (ön indirmede kaçan sembol orada yeniden denenir).
    """
    for start in range(0, len(symbols), chunk):
        client.get("/api/quotes", params={"symbols": ",".join(symbols[start:start + chunk])})


# Düzeltilmemiş kapanış (11.12): bilinen bölünmeden önceki gün ham kapanış / düzeltilmiş kapanış en az bu kadar olmalı
# (bölünme oranı; temettü düzeltmesi oranı biraz daha büyütür). Son gün ikisi aynı fiyata yakın olmalı.
RAW_SPLITS = {"AAPL": ("2020-08-28", 4.0), "NVDA": ("2024-06-07", 10.0)}


def raw_close_problems(read, splits: dict = RAW_SPLITS) -> list[str]:
    """read(sembol) → depodaki günlük tablo. Ham kapanışı bölünmeyi geri almayan sembollerin açıklamaları."""
    problems = []
    for symbol, (day, ratio) in splits.items():
        try:
            df = read(symbol)
            before = float(df.loc[day, "raw_close"]) / float(df.loc[day, "close"])
            last = float(df["raw_close"].iloc[-1]) / float(df["close"].iloc[-1])
        except Exception as exc:  # sütun ya da gün yok
            problems.append(f"{symbol}: ham kapanış okunamadı ({type(exc).__name__}: {exc})")
            continue
        print(f"ham kapanış {symbol}: {day} ham/düzeltilmiş {before:.3f} (beklenen ≥ {ratio * 0.97:g}); "
              f"son gün {last:.3f}", flush=True)
        if not (before >= ratio * 0.97 and 0.97 <= last <= 1.03):
            problems.append(f"{symbol}: {day} ham/düzeltilmiş {before:.3f} (beklenen ≥ {ratio * 0.97:g}), son gün {last:.3f}")
    return problems


def has_problem(row: dict) -> bool:
    return any(not str(row[tf]).split(" ")[0].isdigit() for tf in TIMEFRAMES) or "eski" in row


def load_known(path: Path) -> dict[str, tuple[date, str]]:
    """Bilinen sorunlar: sembol → (son tarih, neden). Dosya yoksa boş."""
    if not Path(path).is_file():
        return {}
    with open(path, encoding="utf-8", newline="") as f:
        return {r["sembol"].strip(): (date.fromisoformat(r["son_tarih"].strip()), r["neden"].strip())
                for r in csv.DictReader(f) if r.get("sembol", "").strip()}


def classify(rows: list[dict], known: dict[str, tuple[date, str]], today: date) -> dict:
    """Sorunlu satırları yeni, bilinen (süresi dolmamış) ve süresi dolmuş diye ayırır."""
    bad = [r for r in rows if has_problem(r)]
    new = [r for r in bad if r["symbol"] not in known]
    active = [r for r in bad if r["symbol"] in known and today <= known[r["symbol"]][0]]
    expired = [r for r in bad if r["symbol"] in known and today > known[r["symbol"]][0]]
    bad_symbols = {r["symbol"] for r in bad}
    resolved = [s for s in known if s not in bad_symbols and any(r["symbol"] == s for r in rows)]
    return {"new": new, "known": active, "expired": expired, "resolved": resolved, "known_info": known,
            "failed": bool(new or expired)}


def summary(rows: list[dict], result: dict) -> str:
    bad = result["new"] + result["expired"] + result["known"]
    lines = [f"## Sembol kontrolü: {len(rows) - len(bad)}/{len(rows)} sorunsuz", ""]
    table = ["| Sembol | 1d | 1w | 1mo |", "|---|---|---|---|"]
    for title, group in (("Yeni sorunlar", result["new"]), ("Son tarihi geçmiş bilinen sorunlar", result["expired"]),
                         ("Bilinen sorunlar (iş akışını kırmızı yapmaz)", result["known"])):
        if group:
            lines += [f"### {title}", *table]
            lines += [f"| {r['symbol']} | {r['1d']} | {r['1w']} | {r['1mo']} |" for r in group]
            lines.append("")
    for r in result["known"] + result["expired"]:
        until, reason = result["known_info"][r["symbol"]]
        lines.append(f"- {r['symbol']}: {reason} (son tarih {until.isoformat()})")
    if result["resolved"]:
        lines += ["", "Sorunu kalmayan bilinen semboller (`bilinen_sorunlar.csv`'den çıkarılabilir): "
                  + ", ".join(result["resolved"])]
    return "\n".join(lines) + "\n"


def main() -> int:
    symbols = load_symbols()
    symbols = symbols[~symbols["symbol"].map(is_delisted)]  # G-995: borsadan çıkmış hisse Yahoo'da yoktur
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["VELA_CACHE_DIR"] = str(Path(tmp) / "onbellek")
        client = TestClient(create_app(store_root=Path(tmp) / "depo"), raise_server_exceptions=False)
        rows = []
        started = time.monotonic()
        warm(client, list(symbols["symbol"]))
        print(f"Toplu indirme: {len(symbols)} sembol, {time.monotonic() - started:.0f} sn", flush=True)
        for symbol in symbols["symbol"]:
            row = check(client, symbol)
            rows.append(row)
            print(("SORUN " if has_problem(row) else "tamam ") + " | ".join(str(row[k]) for k in ("symbol", *TIMEFRAMES)), flush=True)
            if has_problem(row):  # sorunsuz sembol depodan okundu; Yahoo'ya gidilmedi, beklemeye gerek yok
                time.sleep(0.3)
        raw_problems = raw_close_problems(lambda symbol: read_prices(symbol, root=Path(tmp) / "depo"))

    # Eski veri: en yeni sembole göre STALE_DAYS günden fazla geride kalanlar.
    latest = max((r["last_time"] for r in rows if "last_time" in r), default=None)
    for row in rows:
        if latest is not None and "last_time" in row and latest - row["last_time"] > STALE_DAYS * 86400:
            row["eski"] = True
            row["1d"] = f"ESKİ VERİ: {row['1d']}"
            print(f"SORUN {row['symbol']} | {row['1d']}", flush=True)

    result = classify(rows, load_known(KNOWN_FILE), datetime.now(UTC).date())
    text = summary(rows, result)
    if raw_problems:
        text += "\n\n**Ham kapanış sorunları:**\n" + "\n".join(f"- {problem}" for problem in raw_problems) + "\n"
    print(text)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(text)
    for problem in raw_problems:
        print(f"SORUN ham kapanış: {problem}")
    return 1 if result["failed"] or raw_problems else 0


if __name__ == "__main__":
    sys.exit(main())
