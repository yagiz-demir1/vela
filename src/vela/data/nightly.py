"""Gece veri hazırlama 1: sembol listesindeki her sembolün günlük fiyatı (08.12, Yağız isteği).

GitHub her iş günü gece çalıştırır; iş akışı ve veri gizli `yagiz-demir1/vela-veri` deposundadır (Yağız: veri gizli
kalsın; bu depo herkese açık ve Yahoo verisini açıkça dağıtmak kullanım şartlarıyla çelişebilir). Önceki gecenin
dosyası oradaki `gece-veri` sürüm ekinden indirilir, her sembol için sadece son günler Yahoo'dan alınıp eklenir,
sonuç yine oraya yüklenir.
Nedensellik testleri ("petrol düşerse THY ne yaptı") bütün sembollerin hazır ve aynı gün güncellenmiş fiyatına
dayanır; program tek tek indirmek zorunda kalmaz.

Çıktı klasöründe üç dosya:
- `fiyatlar.parquet`: uzun tablo (`symbol`, `date`, `open`, `high`, `low`, `close`, `volume`); temettü ve bölünme
  düzeltilmiş fiyatlar (programdaki `loader` ile aynı kaynak ve ayar). Temizlenmemiş: temizliği okuyan yapar.
- `paket/`: programın indireceği veri paketi (`vela.data.pack`, G-620): yıl yıl ham fiyatlar, düzeltme çarpanları ve
  içerik listesi. Sadece içeriği değişen dosyalar yazılır.
- `eski-fiyat.parquet` (varsa okunur, G-990): paket ve hizalı tablodaki BIST hisselerinin eski günleri buradandır.
- `ozet.json`: her sembolün durumu, satır sayısı, ilk ve son günü, eskiyip eskimediği ve veri kalitesi notları
  (`vela.data.quality.clean_prices`). Veri uyarı paneli ve iş akışı özeti bunu okur.
- `hizali.parquet`: her iş günü için o gün bilinen değerler (`vela.data.panel`, 2. parça).

Kurallar:
- Kaynak okunamaz ya da boş dönerse o sembolün eski satırları olduğu gibi kalır (durum "hata").
- Düzeltilmiş fiyatlar her temettü ve bölünmede geriye doğru değişir: son günlerle birlikte önceki
  `OVERLAP_DAYS` gün de indirilir; ortak günlerin kapanışı değişmişse sembolün bütün geçmişi yeniden indirilir.
  Saklanan son gün karşılaştırılmaz (vadeli işlemler gece de işlem görür; o gün kaynakta bitmemiş olabilir).
- Piyasası henüz kapanmamış gün saklanmaz ve pakete girmez (G-1061): Yahoo gün içinde o anki fiyatı "kapanış" diye
  verir, akşam satırı boş verirse eldeki yarım mum kalıyordu (22.12: 100 BIST hissesinin 94'ü). Kapanınca sonraki
  çalışma ekler; o arada program paketten sonraki günleri zaten kaynaktan ister.
- Hafta sonu tarihli satır cumaya taşınır, cuma zaten varsa atılır (`_weekdays_only`, G-790); saklananlar da.
- Listeden çıkan sembol dosyadan da çıkar (endeksten çıkan hisseler listede kaldığı için bu sadece silinen satırdır).
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from vela.data import fx_close, health, market_close, old_prices, pack, parquet_file
from vela.data.loader import own_days, real_sessions
from vela.data.atomic import atomic_write_text, atomic_write_with
from vela.data.history import DEFAULT_START as START, history_start, lacks_early_years
from vela.data.quality import clean_prices, stray_days, without_stray_closes
from vela.data.symbols import get_symbol, is_delisted, panel_skip

COLUMNS = ["open", "high", "low", "close", "volume"]
RAW_CLOSE = "raw_close"  # düzeltilmemiş kapanış (G-620: veri paketi ham fiyatı bundan kurar); kaynak vermezse yok
OVERLAP_DAYS = 10
ADJUST_TOLERANCE = 1e-4  # ortak günlerde kapanış farkı (oran) bundan büyükse geçmiş yeniden ölçeklenmiştir (%0,15'lik temettü de)
SHORT_HISTORY_DAYS = 365  # tam indirme saklanandan bu kadar geç başlıyorsa kısa dönmüştür; eski geçmiş korunur
STALE_DAYS = 7  # son günü bundan eski sembol "eski" sayılır (takvim günü; hafta sonu ve tatil sığar)
MAX_FAIL_SHARE = 0.10  # indirilemeyen sembol payı bunu aşarsa iş akışı kırmızı olur
WORKERS = 6  # programdaki toplu indirme ile aynı (`web/app.py` PREFETCH_WORKERS)
PRICES_FILE = "fiyatlar.parquet"
SUMMARY_FILE = "ozet.json"

Fetch = Callable[[str, str, str], pd.DataFrame]


def empty_prices() -> pd.DataFrame:
    return pd.DataFrame({col: pd.Series(dtype="float64") for col in COLUMNS}, index=pd.DatetimeIndex([]))


def _normalize(raw: pd.DataFrame | None) -> pd.DataFrame:
    """Kaynağın tablosunu küçük harfli OHLCV, float ve sıralı, tekrarsız tarih indeksine çevirir."""
    if raw is None or raw.empty:
        return empty_prices()
    df = raw.copy()
    df.columns = [str(col).lower() for col in df.columns]
    missing = [col for col in COLUMNS if col not in df.columns]
    if missing:
        raise ValueError(f"Veride gerekli sütunlar eksik: {missing}")
    df = df[COLUMNS + ([RAW_CLOSE] if RAW_CLOSE in df.columns else [])].astype("float64")
    index = pd.to_datetime(df.index)
    if index.tz is not None:
        index = index.tz_localize(None)
    df.index = index.normalize()
    df.index.name = None
    df = df[~df["close"].isna()]
    return _weekdays_only(df[~df.index.duplicated(keep="last")].sort_index())


def _weekdays_only(df: pd.DataFrame) -> pd.DataFrame:
    """Hafta sonu tarihli satırlar (G-790: Yahoo döviz kurlarına ara sıra cumartesi koyar) önceki cumaya taşınır;
    cumanın kendi satırı varsa atılır. Hizalanmış tablo ve veri paketi sadece iş günlerini tanır."""
    weekend = df.index.dayofweek >= 5
    if not weekend.any():
        return df
    moved = df[weekend].copy()
    moved.index = moved.index - pd.to_timedelta(moved.index.dayofweek - 4, unit="D")
    moved = moved[~moved.index.isin(df.index[~weekend]) & ~moved.index.duplicated(keep="last")]
    return pd.concat([df[~weekend], moved]).sort_index()


def _default_fetch(symbol: str, start: str, end: str) -> pd.DataFrame:
    from vela.data.loader import _fetch_yfinance

    return _fetch_yfinance(symbol, start, end)


def _rescaled(old: pd.DataFrame, fresh: pd.DataFrame) -> bool:
    """Saklanan son gün hariç ortak günlerde kapanış değişmiş mi? Ortak gün yoksa bilinemez: değişmiş sayılır
    (ör. 10 günden uzun işlem durdurmasından sonra bedelsiz bölünme)."""
    common = old.index[:-1].intersection(fresh.index)
    if common.empty:
        return True
    before = old.loc[common, "close"]
    after = fresh.loc[common, "close"]
    change = ((after - before).abs() / before.abs().where(before != 0)).fillna(0)
    return bool((change > ADJUST_TOLERANCE).any())


KEPT_TAIL_DAYS = 5  # baştan indirme en çok bu kadar saklı son günü korur; daha uzunu kaynağın sildiği bir dönemdir


def update_symbol(symbol: str, old: pd.DataFrame, fetch: Fetch, today: pd.Timestamp) -> tuple[pd.DataFrame, str, str]:
    """(yeni tablo, durum, not). Durum: "yeni" (ilk indirme), "guncel" (son günler eklendi),
    "yeniden" (geçmiş değişmiş, baştan indirildi), "degismedi" (kaynakta yeni gün yok: işlem durmuş ya da
    kaynak gecikmiş; eskilik `stale` ile görünür), "hata" (eski tablo değişmeden döner)."""
    end = (pd.Timestamp(today).normalize() + pd.Timedelta(days=1)).strftime("%Y-%m-%d")

    def full(status: str, note: str):
        try:
            fresh = own_days(symbol, _normalize(fetch(symbol, history_start(symbol), end)))
        except Exception as error:  # kaynak hatası tek sembolü durdurur, geceyi değil
            return old, "hata", f"indirilemedi: {error}"
        if fresh.empty:
            return old, "hata", "kaynak boş döndü"
        if not old.empty and fresh.index.min() > old.index.min() + pd.Timedelta(days=SHORT_HISTORY_DAYS):
            return old, "hata", (f"tam indirme kısa döndü ({fresh.index.min():%Y-%m-%d} başlıyor, saklanan "
                                 f"{old.index.min():%Y-%m-%d}); eski geçmiş korundu")
        # G-1094: kaynağın baştan indirmede vermediği saklı son günler korunur (^GDAXI ve ^NDX 22.12'yi böyle
        # kaybetti). Yalnız saklı günler yeni geçmişle aynı ölçekteyse: kaynağın son gününde iki kapanış aynı olmalı
        # (temettü ya da bölünme o günden sonraysa saklı günler eski ölçektedir) ve ham kapanışları eksik olmamalı.
        tail = old[old.index > fresh.index.max()] if not old.empty else old
        last = fresh.index.max()
        same_scale = last in old.index and abs(fresh.loc[last, "close"] / old.loc[last, "close"] - 1) <= ADJUST_TOLERANCE
        if 0 < len(tail) <= KEPT_TAIL_DAYS and same_scale and (not _has_raw(fresh) or _has_raw(tail)):
            fresh = pd.concat([fresh, tail]).sort_index()
        return fresh, status, note

    old = own_days(symbol, _weekdays_only(old))  # 13.12 öncesi saklanan hafta sonu satırları da temizlenir
    if old.empty:
        return full("yeni", "")
    if lacks_early_years(symbol, old.index.min()):  # G-1033
        longer, status, note = full("yeniden", "2000 öncesi yıllar eksikti; baştan yeniden indirildi")
        if status != "hata" and not lacks_early_years(symbol, longer.index.min()):
            return longer, status, note  # olmadıysa bu gece son günler eklenir, eski yıllar yarın yeniden denenir
    if fx_close.clipped(symbol, old):  # G-1750; olmadıysa bu gece son günler eklenir, geçmiş yarın yeniden denenir
        whole, status, note = full("yeniden", "kurun hafta sonu öncesi kapanışları eski düzeltmeyleydi; baştan yeniden indirildi")
        if status != "hata":
            return whole, status, note
    since = (old.index.max() - pd.Timedelta(days=OVERLAP_DAYS)).strftime("%Y-%m-%d")
    try:
        fresh = own_days(symbol, _normalize(fetch(symbol, since, end)))
    except Exception as error:
        return old, "hata", f"indirilemedi: {error}"
    if fresh.empty:
        return old, "degismedi", "kaynakta yeni gün yok"
    if _rescaled(old, fresh):
        return full("yeniden", "fiyat geçmişi değişmiş (temettü ya da bölünme); baştan yeniden indirildi")
    if _has_raw(fresh) and not _has_raw(old):
        # G-620: 12.12 öncesi dosyada ham kapanış yok; veri paketi için sembolün bütün geçmişi bir kez yeniden iner.
        return full("yeniden", "ham (düzeltilmemiş) kapanış eksikti; baştan yeniden indirildi")
    # Kaynağın verdiği günler yenisiyle değişir; vermediği saklı günler (aradaki ya da sondaki eksik) kalır.
    combined = pd.concat([old[~old.index.isin(fresh.index)], fresh]).sort_index()
    return combined, "guncel", ""


def _closed_days(symbol: str, df: pd.DataFrame, now: datetime) -> pd.DataFrame:
    """Sondaki bitmemiş günler (piyasası `now` anında kapanmamış) olmadan tablo (G-1061)."""
    while len(df) and not market_close.is_final(symbol, df.index[-1], now):
        df = df.iloc[:-1]
    return df


def _has_raw(df: pd.DataFrame) -> bool:
    return RAW_CLOSE in df.columns and bool(df[RAW_CLOSE].notna().any())


def read_prices(path: str | Path, raw: bool = False) -> dict[str, pd.DataFrame]:
    """`fiyatlar.parquet` → {sembol: OHLCV tablosu}; dosya yoksa boş sözlük.
    `raw=True`: dosyada varsa ham kapanış sütunu da gelir (sembolde hiç yoksa sütun eklenmez)."""
    path = Path(path)
    if not path.exists():
        return {}
    long = parquet_file.read(path)
    keep = raw and RAW_CLOSE in long.columns
    result = {}
    for symbol, part in long.groupby("symbol", sort=True):
        df = part.set_index("date")[COLUMNS + ([RAW_CLOSE] if keep else [])].astype("float64")
        if keep and not df[RAW_CLOSE].notna().any():
            df = df.drop(columns=RAW_CLOSE)
        df.index = pd.DatetimeIndex(df.index)
        df.index.name = None
        result[str(symbol)] = df.sort_index()
    return result


def write_prices(path: str | Path, prices: dict[str, pd.DataFrame]) -> None:
    """Sözlüğü uzun tablo olarak atomik yazar (yarım dosya kalmaz)."""
    parts = []
    columns = COLUMNS + ([RAW_CLOSE] if any(RAW_CLOSE in df.columns for df in prices.values()) else [])
    for symbol in sorted(prices):
        df = prices[symbol]
        if df.empty:
            continue
        part = df.reindex(columns=columns).copy()
        part.insert(0, "date", part.index)
        part.insert(0, "symbol", symbol)
        parts.append(part.reset_index(drop=True))
    long = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(
        {"symbol": pd.Series(dtype="object"), "date": pd.Series(dtype="datetime64[ns]"),
         **{col: pd.Series(dtype="float64") for col in COLUMNS}})
    atomic_write_with(path, lambda temp: long.to_parquet(temp, index=False, compression="zstd"))


def _symbol_summary(df: pd.DataFrame, status: str, note: str, today: pd.Timestamp) -> dict:
    last = df.index.max() if not df.empty else None
    stale = last is None or (pd.Timestamp(today).normalize() - last).days > STALE_DAYS
    return {
        "status": status,
        "note": note,
        "rows": int(len(df)),
        "first": df.index.min().strftime("%Y-%m-%d") if last is not None else None,
        "last": last.strftime("%Y-%m-%d") if last is not None else None,
        "stale": bool(stale),
        "quality": clean_prices(df)[1] if not df.empty else [],
    }


def run(out_dir: str | Path, symbols: Iterable[str], fetch: Fetch | None = None,
        today: pd.Timestamp | None = None, workers: int = WORKERS, now: datetime | None = None) -> dict:
    """Klasördeki fiyat dosyasını günceller, özeti yazar ve döndürür. `now`: bitmemiş günü ayıran an; `today` elle
    verilip `now` verilmezse o gün bitmiş sayılır (testler, geçmiş gün için çalıştırma)."""
    out_dir = Path(out_dir)
    fetch = fetch or _default_fetch
    if now is None and today is None:
        now = datetime.now(UTC)
    if today is None and now is not None:
        today = pd.Timestamp(now.astimezone(UTC).date())
    today = pd.Timestamp(today).normalize()
    symbols = list(dict.fromkeys(symbols))
    if not symbols:  # sembol listesi okunamadı: saklanan dosyalara dokunulmaz
        return {"date": today.strftime("%Y-%m-%d"), "counts": {}, "failed": [], "stale": [], "symbols": {}}
    stored = read_prices(out_dir / PRICES_FILE, raw=True)

    def one(symbol: str):
        if is_delisted(symbol):  # G-995: Yahoo'da yok; geçmişi aşağıda `old_prices`'tan gelir
            return symbol, empty_prices(), "kapandi", ""
        df, status, note = update_symbol(symbol, stored.get(symbol, empty_prices()), fetch, today)
        return symbol, df if now is None else _closed_days(symbol, df, now), status, note

    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        results = list(pool.map(one, symbols))

    prices = {symbol: df for symbol, df, _, _ in results}
    write_prices(out_dir / PRICES_FILE, prices)
    # G-990: saklanan dosya Yahoo'nun verdiği gibi kalır (geçmiş değişti mi karşılaştırması ona dayanır).
    used, spliced, old_error = _with_old_prices(out_dir, prices)
    pack_info = _write_pack(out_dir / pack.PACK_DIR, used, today, spliced)
    per_symbol = {symbol: _symbol_summary(used[symbol], status, note, today) for symbol, _, status, note in results}
    summary = {
        "date": today.strftime("%Y-%m-%d"),
        "counts": dict(Counter(info["status"] for info in per_symbol.values())),
        "failed": [s for s, info in per_symbol.items() if info["status"] == "hata"],
        "stale": [s for s, info in per_symbol.items() if info["stale"] and info["status"] != "kapandi"],
        "symbols": per_symbol,
        "paket": pack_info,
        "eski_fiyat": {"symbols": sorted(spliced), "error": old_error},
        "duzeltilen_kapanis": {symbol: len(days) for symbol, df in prices.items() if (days := stray_days(symbol, df))},
        "supheli": _market_checks({symbol: used[symbol] for symbol, _, status, _ in results if status != "kapandi"}),
    }
    atomic_write_text(out_dir / SUMMARY_FILE, json.dumps(summary, ensure_ascii=False, indent=1), newline="")
    return summary


def _market_checks(prices: dict[str, pd.DataFrame]) -> dict:
    """G-2132: borsa genelinde imkânsız fiyat hareketi olan günler ve uzun süredir işlem görmeyen hisseler (`health`)."""
    stocks: dict[str, dict[str, pd.DataFrame]] = {}
    for symbol, df in prices.items():
        try:
            info = get_symbol(symbol)
        except KeyError:
            continue
        if info["asset_class"] == "hisse" and not df.empty:
            stocks.setdefault(info["exchange"], {})[symbol] = df
    halted = {symbol: count for frames in stocks.values() for symbol, count in health.halted(frames).items()}
    return {"gunler": health.impossible_days(stocks.get("BIST", {})), "duran": halted}


def _with_old_prices(out_dir: str | Path, prices: dict[str, pd.DataFrame]
                     ) -> tuple[dict[str, pd.DataFrame], dict[str, str], str]:
    """(ikinci kaynakla düzeltilmiş fiyatlar, düzeltilen sembol → sürüm, hata). Dosya bozuksa Yahoo fiyatıyla sürer;
    hata özette görünür ve iş akışını kırmızı yapar. Başıboş kapanışlar da düzelir (G-1067)."""
    prices = {symbol: without_stray_closes(symbol, df) for symbol, df in prices.items()}
    try:
        used, spliced = old_prices.apply(prices, old_prices.read(Path(out_dir) / old_prices.HISTORY_FILE))
        return {symbol: real_sessions(symbol, df) for symbol, df in used.items()}, spliced, ""  # G-2120: ikinci kaynakta da var
    except Exception as error:
        return prices, {}, f"{type(error).__name__}: {error}"


def _write_pack(pack_dir: Path, prices: dict[str, pd.DataFrame], today: pd.Timestamp, spliced: dict[str, str]) -> dict:
    """Veri paketini yazar (G-620); hata fiyat dosyasını bekletmez, özette görünür ve iş akışını kırmızı yapar."""
    try:
        manifest, written = pack.write(pack_dir, prices, today, spliced)
    except Exception as error:
        return {"error": f"{type(error).__name__}: {error}", "files": 0, "written": []}
    return {"error": "", "files": len(manifest["files"]), "written": written,
            "bytes": sum(entry["bytes"] for entry in manifest["files"].values())}


def exit_code(summary: dict) -> int:
    """0: tamam; 1: hiç sembol yok, hizalanmış tablo kurulamadı ya da eksik kuruldu (uyarı) ya da indirilemeyen sembol payı `MAX_FAIL_SHARE`'i
    aşıyor."""
    total = len(summary["symbols"])
    info = summary.get("panel", {})
    if total == 0 or info.get("error") or info.get("warning") or summary.get("paket", {}).get("error") \
            or summary.get("eski_fiyat", {}).get("error"):
        return 1
    return 1 if len(summary["failed"]) / total > MAX_FAIL_SHARE else 0


def report(summary: dict) -> str:
    """İş akışı özeti için kısa metin."""
    lines = [f"Gün: {summary['date']} · sembol: {len(summary['symbols'])} · "
             + ", ".join(f"{k}: {v}" for k, v in sorted(summary["counts"].items()))]
    rows = sum(info["rows"] for info in summary["symbols"].values())
    lines.append(f"Toplam satır: {rows}")
    for title, key in (("İndirilemeyen", "failed"), ("Eski (son günü bir haftadan eski)", "stale")):
        names = summary[key]
        lines.append(f"{title} ({len(names)}): " + (", ".join(names[:40]) + (" …" if len(names) > 40 else "")
                                                     if names else "yok"))
    for symbol, info in summary["symbols"].items():
        if info["status"] in ("hata", "yeniden") and info["note"]:
            lines.append(f"- {symbol}: {info['note']}")
    if "paket" in summary:
        info = summary["paket"]
        lines.append(f"Veri paketi: HATA {info['error']}" if info["error"] else
                     f"Veri paketi: {info['files']} dosya, {info['bytes'] / 1e6:.1f} MB; bu gece değişen: "
                     + (", ".join(info["written"]) or "yok"))
    if any((info := summary.get("eski_fiyat", {})).values()):
        lines.append(f"Eski fiyat (G-990): HATA {info['error']}" if info["error"] else
                     f"Eski fiyat ikinci kaynaktan (G-990): {len(info['symbols'])} sembol")
    if "duzeltilen_kapanis" in summary:  # G-2128
        mended = sorted(summary["duzeltilen_kapanis"].items(), key=lambda item: -item[1])
        lines.append(f"Aralık dışı kapanış düzeltildi: {sum(count for _, count in mended)} gün, {len(mended)} sembol"
                     + (": " + ", ".join(f"{symbol} {count}" for symbol, count in mended[:10]) if mended else ""))
    if "supheli" in summary:  # G-2132
        days, halted = summary["supheli"]["gunler"], summary["supheli"]["duran"]
        if days:
            lines.append("UYARI: imkânsız fiyat hareketi (BIST hisseleri fiyat sınırını aşmış; iptal edilen seans ya da eksik gün): "
                         + ", ".join(f"{day} {count} hisse" for day, count in days.items()))
        lines.append(f"{health.HALT_SESSIONS} seanstan uzun işlem görmeyen hisse: "
                     + (", ".join(f"{symbol} {count}" for symbol, count in sorted(halted.items())) or "yok"))
    noted = [s for s, info in summary["symbols"].items() if info["quality"]]
    lines.append(f"Kalite notu olan sembol: {len(noted)}")
    if "panel" in summary:
        info = summary["panel"]
        lines.append(f"Hizalanmış tablo: HATA {info['error']}" if info["error"] else
                     f"Hizalanmış tablo: {info['rows']} gün × {info['columns']} sütun ({info['events']} takvim olayı)")
        if info.get("blanked"):  # G-884: hatalı kapanışlar tabloda boş
            lines.append(f"Hatalı kapanış (tabloda boş): {sum(info['blanked'].values())} gün, "
                         + ", ".join(f"{s} {n}" for s, n in sorted(info["blanked"].items(), key=lambda x: -x[1])[:10]))
        if info.get("warning"):
            lines.append(f"Hizalanmış tablo uyarısı: {info['warning']}")
    if "karne" in summary:  # G-882: bilgi amaçlı; iş akışını kırmızı yapmaz
        info = summary["karne"]
        lines.append(f"Veri karnesi: HATA {info['error']}" if info.get("error") else
                     f"Veri karnesi: {info['columns']} sütun · "
                     + ", ".join(f"{k}: {v}" for k, v in info["levels"].items()))
        lines += [f"- {row['column']}: {'; '.join(row['notes'])}" for row in info.get("worst", [])]
    return "\n".join(lines)


def _write_card(table: pd.DataFrame, out_dir: Path) -> dict:
    """G-882: veri karnesini yazar, özet için seviye sayılarını döndürür. Karne kurulamazsa tablo yine yazılmış olur."""
    from vela.data import readiness

    try:
        rows = readiness.card(table)
        atomic_write_text(out_dir / readiness.CARD_FILE, json.dumps(rows, ensure_ascii=False), newline="")
        return readiness.summary(rows)
    except Exception as error:  # karne ölçümdür; kırılması gece işini durdurmasın
        return {"columns": 0, "levels": {}, "worst": [], "error": f"{type(error).__name__}: {error}"}


def prepare(out_dir: str | Path, symbols: Iterable[str], *, fetch: Fetch | None = None,
            today: pd.Timestamp | None = None, calendar_path: str | Path | None = None,
            rates_dir=None, macro_dir=None, panel_skip: Iterable[str] = ()) -> dict:
    """Bütün gece: fiyatları günceller (`run`), sonra hizalanmış tabloyu (`panel.PANEL_FILE`) yazar.

    `panel_skip`: hizalanmış tabloya girmeyen semboller (tablo ilişki istatistiğinindir; `symbols.panel_skip`).

    Tablo kurulamazsa fiyat dosyası yine de yazılmış olur, eski tablo silinir (fiyatlarla uyuşmayan tablo kalmasın);
    özette `panel.error` hatayı söyler. Verilen takvim dosyası yoksa ya da bütün dış seriler boşsa (faiz ve makro
    klasörü bulunamadı) tablo yazılır ama `panel.warning` dolar; ikisi de iş akışını kırmızı yapar.
    """
    from vela.data import calendar, external, panel

    summary = run(out_dir, symbols, fetch=fetch, today=today)
    if not summary["symbols"]:
        return summary
    target = Path(out_dir) / panel.PANEL_FILE
    warnings = []
    try:
        rows = []
        if calendar_path is not None:
            if Path(calendar_path).is_file():
                rows = calendar.load(calendar_path)
            else:
                warnings.append(f"takvim dosyası yok ({calendar_path}); olay sütunu yok")
        prices, _, _ = _with_old_prices(out_dir, read_prices(Path(out_dir) / PRICES_FILE))
        prices = {symbol: df for symbol, df in prices.items() if symbol not in set(panel_skip)}
        table = panel.build(prices, calendar_rows=rows, rates_dir=rates_dir, macro_dir=macro_dir)
        names = [item["name"] for item in external.available()]
        if len(table) and table[names].isna().all().all():
            warnings.append("bütün faiz ve enflasyon sütunları boş (veri/faiz ve veri/makro bulunamadı mı?)")
        weekend = panel.weekend_closes(prices)
        if weekend:
            warnings.append(f"{weekend} hafta sonu tarihli kapanış tabloya girmedi")
        panel.write(table, target)
        summary["karne"] = _write_card(table, Path(out_dir))
        summary["panel"] = {"rows": int(len(table)), "columns": int(len(table.columns)),
                            "events": int(sum(c.startswith("olay:") for c in table.columns)), "error": "",
                            "warning": "; ".join(warnings),
                            "blanked": {symbol: count for symbol, df in sorted(prices.items())
                                        if symbol not in panel.YIELD_SYMBOLS
                                        and (count := len(panel.bad_days(df["close"])))}}
    except Exception as error:  # tablo hatası fiyatları bekletmesin; iş akışı kırmızı olur
        target.unlink(missing_ok=True)
        summary["panel"] = {"rows": 0, "columns": 0, "events": 0, "error": f"{type(error).__name__}: {error}",
                            "warning": "; ".join(warnings)}
    atomic_write_text(Path(out_dir) / SUMMARY_FILE, json.dumps(summary, ensure_ascii=False, indent=1), newline="")
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Bütün sembollerin günlük fiyatlarını günceller (gece veri hazırlama).")
    parser.add_argument("--dir", default="gece", help="fiyatlar.parquet, hizali.parquet ve ozet.json klasörü")
    parser.add_argument("--takvim", default=None, help="ekonomik takvim (takvim.csv); yoksa tabloda olay sütunu olmaz")
    parser.add_argument("--faiz", default=None, help="politika faizi klasörü (varsayılan: depodaki veri/faiz)")
    parser.add_argument("--makro", default=None, help="enflasyon serileri klasörü (varsayılan: depodaki veri/makro)")
    args = parser.parse_args(argv)
    from vela.data.symbols import load_symbols

    listed = load_symbols()
    listed = listed[listed["asset_class"] != "kripto"]  # G-1471: Binance verisi dağıtılamaz, pakete girmez
    summary = prepare(args.dir, listed["symbol"].tolist(), calendar_path=args.takvim,
                      rates_dir=args.faiz, macro_dir=args.makro, panel_skip=panel_skip(listed))
    print(report(summary))
    return exit_code(summary)


if __name__ == "__main__":
    sys.exit(main())
