"""Gece veri hazırlama: BIST mali tabloları, nokta-zamanlı kayıtlar olarak (G-373, Yağız 11.12: "gece indirme").

İş Yatırım'ın mali tablo servisi yavaş ve dalgalı (11.12 ölçüm, GitHub'dan: istek başı 4–44 sn; bir turda isteklerin
yaklaşık yarısı 60 sn'de cevapsız). Program açıkken beklemek yerine tablolar gece gizli `vela-veri` deposunda sabırla
indirilir; program hazır dosyayı okur (G-374).

- Kaynak sadece İş Yatırım (Yahoo'ya düşülmez: Yahoo'nun 4–5 yılı uzun geçmişin yerini tutmaz). Her istek
  `TIMEOUT` sn bekler, `TRIES` kez denenir.
- İlk indirmede `LONG_YEARS` yıl (veri 2008'den beri; öncesi boş gelir), sonra son `fundamentals_pit.REFRESH_YEARS`
  yıl. Kayıtlar `fundamentals_pit.load` ile birikir: önceden görülen dönemin rakamı değişmez, açıklanma günü yasal
  son günden (geç tarafta).
- Her gece en eski güncellenen semboller önce; `REFRESH_DAYS` günden yeni olanlar atlanır. Süre sınırı
  (`--dakika`) dolunca durulur, kalanı sonraki gece yapılır. Okunamayan sembolün eski kaydı kalır.

Çıktı: `bist-finansallar.json` = {"updated", "symbols": {sembol: fundamentals_pit.load sonucu}}. İş akışı dosyayı
vela-veri'nin `kayit/finansallar` dalına işler (birkaç MB; sürüm eki gibi yönlendirme gerektirmez).

G-622 (Yağız 12.12, veri paketi 3. parça): aynı iş `--piyasa abd` (NYSE/NASDAQ: SEC, okunamazsa Yahoo) ve
`--piyasa diger` (Londra, Frankfurt, Tokyo…: Yahoo + açıklama günleri) için de çalışır; kaynak programdakiyle aynıdır
(`fundamentals_pit._default_source`). Çıktı `finansal-<piyasa>.json.gz` + içerik listesi `finansal-<piyasa>-icerik.json`
(sha256); iş akışı ikisini `veri-paketi` sürümüne yükler, program fiyat paketiyle birlikte indirir (`pack_sync`).

G-997: `diger` işinde Alman şirketlerine Yahoo'dan önceki yıllar bir kez eklenir (`german_history`).

Program (G-374, `prepared`): BIST hissesinde önce bu dosyaya bakar. Salt okunur anahtar (`VELA_VERI_ANAHTARI`,
haber arşiviyle aynı) varsa dosya en çok `PREPARED_HOURS` saatte bir indirilir (hata olursa `RETRY_MINUTES` dakika
denenmez). Sembol dosyada varsa İş Yatırım'a gündüz hiç gidilmez; yoksa ya da anahtar yoksa eski yol (İş Yatırım,
okunamazsa Yahoo).
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import http.client
import json
import sys
import tempfile
import threading
import time
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterable
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from vela.data import fundamentals, fundamentals_pit, german_history
from vela.data.atomic import atomic_write_text, atomic_write_with
from vela.data.filenames import safe_stem
from vela.data.turn import acquire_patiently, out_of_turn

FILE = "bist-finansallar.json"
MARKETS = ("bist", "abd", "diger")
TIMEOUT = 90  # sn; gündüz programda 20 sn (fundamentals.ISYATIRIM_TIMEOUT)
TRIES = 4  # 11.12 deneme: zaman aşımı ve yarım cevap (IncompleteRead) sık
LONG_YEARS = 20  # 4'ün katı (İş Yatırım her istekte 4 dönem ister); 2007'den bugüne
REFRESH_DAYS = 7
MINUTES = 45
PREPARED_URL = ("https://api.github.com/repos/yagiz-demir1/vela-veri/contents/bist-finansallar.json"
                "?ref=kayit/finansallar")
PREPARED_HOURS = 12
RETRY_MINUTES = 60
ATTEMPT_FILE = "bist-finansallar-deneme.txt"
_LOCK = threading.Lock()

Source = Callable[[str, bool], tuple[dict[str, Any], list]]


def patient_fetch(params: dict[str, Any], *, tries: int = TRIES, timeout: float = TIMEOUT,
                  wait: Callable[[float], None] = time.sleep) -> dict[str, Any]:
    """İş Yatırım isteği: uzun bekleme ve tekrar deneme (hata sonuncusundan)."""
    url = fundamentals.ISYATIRIM_URL + "?" + urllib.parse.urlencode(params)
    for attempt in range(1, tries + 1):
        try:
            request = urllib.request.Request(url, headers=fundamentals.ISYATIRIM_HEADERS)
            with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310 (sabit https adres)
                return json.loads(response.read().decode("utf-8-sig"))
        except (OSError, ValueError, http.client.HTTPException):  # yarım cevap (IncompleteRead) dahil
            if attempt == tries:
                raise
            wait(5 * attempt)
    raise AssertionError("ulaşılmaz")


def isyatirim_source(fetch: Callable[[dict[str, Any]], dict[str, Any]] = patient_fetch) -> Source:
    def source(symbol: str, first: bool) -> tuple[dict[str, Any], list]:
        years = LONG_YEARS if first else fundamentals_pit.REFRESH_YEARS
        return fundamentals.isyatirim_tables(symbol.removesuffix(".IS"), fetch=fetch, annual_years=years,
                                             quarter_years=years), []
    return source


def market_file(market: str) -> str:
    return FILE if market == "bist" else f"finansal-{market}.json.gz"


def market_manifest(market: str) -> str:
    return f"finansal-{market}-icerik.json"


def market_stocks(table, market: str) -> list[str]:
    """Sembol listesindeki o piyasanın hisseleri: bist (.IS), abd (NYSE/NASDAQ), diger (kalan hisseler)."""
    from vela.data.sec_edgar import US_EXCHANGES

    if market == "bist":
        return bist_stocks(table)
    rows = table[(table["asset_class"] == "hisse") & ~table["symbol"].str.upper().str.endswith(".IS")]
    us = rows["exchange"].isin(US_EXCHANGES)
    return rows[us if market == "abd" else ~us]["symbol"].tolist()


def pit_source() -> Source:
    """ABD ve diğer piyasalar: programdaki kaynak (SEC ya da Yahoo, açıklama günleriyle)."""
    return lambda symbol, first: fundamentals_pit._default_source(symbol, first)


def bist_stocks(table, stored: Iterable[str] = ()) -> list[str]:
    """Sembol listesindeki BIST hisseleri: bugün bir endekste olanlar ve kaydı zaten birikmiş olanlar (`stored`).

    G-995: endeksten çıkmış ~190 hisse eklenmez. İş Yatırım'ın servisi yavaştır; hepsi gece işini (özel depoda sınırlı
    dakika) birkaç katına çıkarırdı. Program onların tablosunu istenince kendisi indirir."""
    from vela.data.symbols import former_bist, is_delisted

    skipped = former_bist(table) - set(stored)
    rows = table[(table["asset_class"] == "hisse") & table["symbol"].str.upper().str.endswith(".IS")]
    return [symbol for symbol in rows["symbol"] if symbol not in skipped and not is_delisted(symbol)]


def read(path: str | Path) -> dict[str, Any]:
    path = Path(path)
    if not path.is_file():
        return {"updated": None, "symbols": {}}
    try:
        raw = path.read_bytes()
        data = json.loads(gzip.decompress(raw) if path.suffix == ".gz" else raw.decode("utf-8"))
    except (json.JSONDecodeError, OSError, EOFError, UnicodeDecodeError):
        return {"updated": None, "symbols": {}}
    return data if isinstance(data.get("symbols"), dict) else {"updated": None, "symbols": {}}


def _order(symbols: list[str], stored: dict[str, Any], now: datetime,
           waiting: Callable[[str, dict], bool] = lambda symbol, item: False) -> list[str]:
    """Güncellenecekler: kaydı olmayan ya da uzun geçmişi gelmemiş olanlar önce, sonra en eski güncellenen.
    `waiting`: ek geçmişi bekleyen (G-997) sembol yeni güncellenmiş olsa da sıraya girer."""
    def key(symbol: str):
        item = stored.get(symbol) or {}
        return fundamentals_pit.complete(symbol, item), item.get("updated") or ""
    due = []
    for symbol in symbols:
        item = stored.get(symbol) or {}
        fresh = item.get("updated") and now - datetime.fromisoformat(item["updated"]) < timedelta(days=REFRESH_DAYS)
        if not (fresh and fundamentals_pit.complete(symbol, item)) or waiting(symbol, item):
            due.append(symbol)
    return sorted(due, key=key)


def run(path: str | Path, symbols: Iterable[str], *, source: Source | None = None, minutes: float = MINUTES,
        now: datetime | None = None, clock: Callable[[], float] = time.monotonic,
        expected_source: str | None = "İş Yatırım",
        extend: Callable[[str, dict], dict] | None = None) -> dict[str, Any]:
    """Dosyayı günceller; özet döndürür: {"done", "failed", "skipped", "left", "total"}.
    `expected_source`: kayıt bu kaynaktan gelmediyse hata sayılır (BIST: İş Yatırım); None: her kaynak kabul.
    `extend`: kayda ikinci kaynaktan eski yılları ekler (G-997); hatası kaydı bozmaz, sonraki çalışmada yeniden denenir."""
    now = now or datetime.now()
    source = source or isyatirim_source()
    symbols = list(dict.fromkeys(symbols))
    data = read(path)
    stored = {s: v for s, v in data["symbols"].items() if s in symbols}  # listeden çıkan sembol dosyadan da çıkar
    due = _order(symbols, stored, now, german_history.missing) if extend else _order(symbols, stored, now)
    stop_at = clock() + minutes * 60
    done, failed, short = [], [], []
    with tempfile.TemporaryDirectory() as work:
        for i, symbol in enumerate(due):
            if clock() >= stop_at:
                break
            if symbol in stored:
                (Path(work) / f"{safe_stem(symbol)}_pit.json").write_text(json.dumps(stored[symbol]), encoding="utf-8")
            errors: list[Exception] = []

            def watched(name: str, first: bool) -> tuple[dict[str, Any], list]:
                try:
                    return source(name, first)
                except Exception as exc:  # load önbellekteki eski kaydı döndürür; hata yine sayılır
                    errors.append(exc)
                    raise
            try:
                result = fundamentals_pit.load(symbol, cache_dir=work, source=watched, max_age_days=0,
                                               as_published=True)  # paket kaynağın sayısını taşır (G-1090)
            except Exception as exc:  # noqa: BLE001 (kaynak hatası, eski kayıt yok)
                errors.append(exc)
            if errors:  # eski kayıt (varsa) olduğu gibi kalır
                failed.append((symbol, f"{type(errors[0]).__name__}: {str(errors[0])[:80]}"))
                continue
            if (expected_source and result.get("source") != expected_source) or not result.get("records"):
                failed.append((symbol, "kayıt gelmedi"))
                continue
            # Güncelleme zamanı bu çalışmanın saatidir (`now`): `load` gerçek saati yazar; verilen saatle çalışan
            # testler 18.12.2026'dan beri "yeni güncellenmiş" sanıp sembolü atlıyordu (G-800).
            result = {**result, "updated": now.isoformat(timespec="seconds")}
            if extend:
                if german_history.KEY in stored.get(symbol, {}):  # `load` kaydı baştan kurar, işaret taşınır
                    result[german_history.KEY] = stored[symbol][german_history.KEY]
                try:
                    result = extend(symbol, result)
                except Exception as exc:  # noqa: BLE001 (ikinci kaynağın hatası Yahoo'nun kaydını düşürmez)
                    short.append((symbol, f"{type(exc).__name__}: {str(exc)[:80]}"))
            stored[symbol] = result
            done.append(symbol)
    left = [s for s in due if s not in done and s not in {f for f, _ in failed}]
    data = {"updated": now.isoformat(timespec="seconds"), "symbols": dict(sorted(stored.items()))}
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, ensure_ascii=False)
    if Path(path).suffix == ".gz":  # mtime=0: aynı içerik aynı bayt (sha256 değişmez)
        atomic_write_with(Path(path), lambda temp: Path(temp).write_bytes(gzip.compress(text.encode("utf-8"), mtime=0)))
    else:
        atomic_write_text(Path(path), text)
    return {"done": done, "failed": failed, "left": left, "skipped": len(symbols) - len(due), "total": len(symbols),
            "stored": len(stored), "short": short}


def _older_than(path: Path, delta: timedelta, now: datetime) -> bool:
    return not path.is_file() or now - datetime.fromtimestamp(path.stat().st_mtime) >= delta


_PREPARED: dict[str, tuple[tuple[int, int], dict[str, Any]]] = {}  # dosya → (zaman ve boyut, semboller)


def _prepared_symbols(path: Path) -> dict[str, Any]:
    """Dosyadaki kayıtlar; dosya değişmedikçe bellekten (G-1110: endeksin her hissesinde 4 MB yeniden okunmasın)."""
    try:
        stat = path.stat()
    except OSError:
        return {}
    stamp = (stat.st_mtime_ns, stat.st_size)
    hit = _PREPARED.get(str(path))
    if hit is None or hit[0] != stamp:
        hit = _PREPARED[str(path)] = (stamp, read(path)["symbols"])
    return hit[1]


def prepared(symbol: str, cache_dir: str | Path, *, get: Callable[[str, str], bytes] | None = None,
             secret: str | None = None, now: datetime | None = None) -> dict[str, Any] | None:
    """Gece hazırlanmış kayıt (fundamentals_pit.load biçiminde) ya da None (dosya/anahtar/sembol yok)."""
    from vela.data import news_sync

    cache_dir, now = Path(cache_dir), now or datetime.now()
    path, attempt = cache_dir / FILE, cache_dir / ATTEMPT_FILE
    # G-1082: toplu okumada indirme (ağ) ve onu bekleyen kilit hesap sırasını tutmaz; yoksa bütün işçiler dururdu.
    acquire_patiently(_LOCK)
    try:
        if _older_than(path, timedelta(hours=PREPARED_HOURS), now) and \
                _older_than(attempt, timedelta(minutes=RETRY_MINUTES), now):
            secret = secret or news_sync.token()
            if secret:
                cache_dir.mkdir(parents=True, exist_ok=True)
                attempt.write_text(now.isoformat(timespec="seconds"), encoding="utf-8")
                try:
                    with out_of_turn():
                        raw = (get or news_sync.default_get)(PREPARED_URL, secret)
                    data = json.loads(raw)
                    if isinstance(data.get("symbols"), dict):
                        atomic_write_text(path, json.dumps(data, ensure_ascii=False))
                except Exception:  # noqa: BLE001 (ağ/biçim hatası: eski dosya ya da eski yol)
                    pass
        item = _prepared_symbols(path).get(symbol)
    finally:
        _LOCK.release()
    return item if isinstance(item, dict) and item.get("records") else None


def write_manifest(path: str | Path, market: str, now: datetime) -> dict[str, Any]:
    """`finansal-<piyasa>-icerik.json`: veri paketinin içerik listesiyle aynı biçim (program sha256'yı denetler)."""
    path = Path(path)
    data = path.read_bytes()
    manifest = {"version": 1, "date": now.strftime("%Y-%m-%d"), "symbols": len(read(path)["symbols"]),
                "files": {path.name: {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data),
                                      "rows": len(read(path)["symbols"])}}}
    atomic_write_text(path.parent / market_manifest(market), json.dumps(manifest, ensure_ascii=False, indent=1),
                      newline="")
    return manifest


def report(summary: dict[str, Any], data: dict[str, Any], market: str = "bist") -> str:
    lines = [f"{'BIST' if market == 'bist' else market.upper()} hisse: {summary['total']} · güncellendi: {len(summary['done'])} · hata: {len(summary['failed'])}"
             f" · güncel olduğu için atlandı: {summary['skipped']} · süre dolduğu için kaldı: {len(summary['left'])}"
             f" · dosyada: {summary['stored']}"]
    for symbol, reason in summary["failed"]:
        lines.append(f"  hata {symbol}: {reason}")
    for symbol, reason in summary["short"]:
        lines.append(f"  eski yıllar eklenemedi {symbol}: {reason}")
    for symbol in summary["done"]:
        cover = fundamentals_pit.coverage(data["symbols"][symbol]["records"])
        lines.append(f"  {symbol}: {cover['years']} yıllık, {cover['quarters']} çeyrek; ilk açıklanma {cover['first']}")
    return "\n".join(lines)


def exit_code(summary: dict[str, Any]) -> int:
    """Denenen sembollerin hiçbiri gelmediyse ve en az biri bağlantı/servis hatasıysa kırmızı (servis kapalı olabilir).
    Sadece biçim hataları (ValueError, örn. ALBRK.IS "tablo biçimi tanınmadı") servis cevap verdiği için kesinti
    sayılmaz: 13.12'de diğer 99 hisse güncelken tek bu hisse yüzünden iş her çalışmada kırmızıydı."""
    outage = [r for _, r in summary["failed"] if not r.startswith("ValueError:")]
    return 1 if outage and not summary["done"] else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Mali tabloları gece indirir (nokta-zamanlı): BIST İş Yatırım'dan, "
                                                 "ABD SEC'ten, diğerleri Yahoo'dan.")
    parser.add_argument("--dir", default="gece", help=f"{FILE} klasörü")
    parser.add_argument("--piyasa", choices=MARKETS, default="bist", help="bist (varsayılan), abd ya da diger")
    parser.add_argument("--dakika", type=float, default=MINUTES, help="süre sınırı (kalan semboller sonraki gece)")
    args = parser.parse_args(argv)
    from vela.data.symbols import load_symbols

    path = Path(args.dir) / market_file(args.piyasa)
    if args.piyasa == "bist":
        summary = run(path, bist_stocks(load_symbols(), read(path)["symbols"]), minutes=args.dakika)
    else:
        summary = run(path, market_stocks(load_symbols(), args.piyasa), source=pit_source(), minutes=args.dakika,
                      expected_source=None, extend=german_history.extend if args.piyasa == "diger" else None)
        write_manifest(path, args.piyasa, datetime.now())
    print(report(summary, read(path), args.piyasa))
    return exit_code(summary)


if __name__ == "__main__":
    sys.exit(main())
