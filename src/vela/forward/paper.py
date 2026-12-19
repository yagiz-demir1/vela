"""Kağıt işlem kaydı (07.12, Yağız): kendi stratejilerinin sinyali gerçek zamanlı kaydedilir, backtestle karşılaştırılır.

İleri test günlüğünden (`journal.py`, G-053) farkı: GitHub'da sabit beş strateji yerine kullanıcının seçtiği kayıtlı
strateji, seçtiği sembol ya da listede, bu bilgisayarda izlenir.

- **Takip** (`veri/kagit/takipler.json`): strateji kodunun takibe alındığı andaki kopyası (sonradan dosya değişse de
  takip aynı kodla sürer; değiştiyse ekranda not), semboller ve başlangıç anı.
- **Günlük** (`veri/kagit/gunluk.csv`): her (takip, sembol, gün) için o gün kapanışındaki pozisyon ve kapanış. Sadece
  sona eklenir. Bir günün sinyali sadece o güne kadarki veriyle hesaplanır (veri o günde kesilir).
- **Kesinleşmiş mum:** gün içinde Yahoo'nun günlük mumu yarımdır. Bir gün ancak piyasanın kapanışından `BUFFER`
  sonra kaydedilir (`MARKET_CLOSE`). Takipten önce kapanmış günler kaydedilmez: sinyal o kapanışta bilinemezdi.
- **Geç kayıt:** uygulama kapalı kaldıysa kaçan günler sonradan, yine o güne kadarki veriyle kaydedilir ama
  kapanıştan `LATE_AFTER` sonra yazılan satır "geç" işaretlenir (o anda bu sinyalle işlem yapılamazdı).
- **İşlem:** pozisyonun değiştiği gün, o günün kapanışından (programın varsayılan işlem fiyatı). Hesap ve sabit
  kurallar backtestle aynıdır: BIST hisselerinde kısa pozisyon 0'a çekilir, maliyet piyasa profilinden düşülür.
- **Backtest karşılaştırması** (`compare`): aynı kod bugünkü veriyle baştan çalıştırılır; aynı günlerde pozisyon ve
  getiri karşılaştırılır. Fark iki yerden gelir: sinyalin sonradan değişmesi (geleceğe bakan kod ya da sonradan
  düzelen veri) ve fiyatların sonradan düzeltilmesi (temettü, bölünme). Uyuşmayan günler listelenir.
"""

import csv
import hashlib
import json
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Callable
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from vela.data.symbols import display_name, get_symbol
from vela.engine.market_rules import restrict_shorts, trade_cost_bps
from vela.data.atomic import atomic_write_text

DEFAULT_DIR = Path("veri") / "kagit"
MAX_SYMBOLS = 100
MAX_JOBS = 400  # bir kontrolde en çok bu kadar (sembol, gün) hesaplanır; kalan sonraki kontrolde
BUFFER = timedelta(minutes=30)  # kapanıştan sonra Yahoo'nun günlük mumu kesinleşsin
LATE_AFTER = timedelta(hours=24)
COLUMNS = ["takip", "symbol", "date", "position", "close", "prev_date", "prev_close", "recorded_at", "late"]

# Borsa → (saat dilimi, kapanış saati). Vadeli emtia ve ICE: CME günlük oturum sonu 17:00 New York.
# Döviz: Yahoo'nun günlük mumu Londra gününü kapsar; gün bitmeden kesin sayılmaz.
MARKET_CLOSE = {
    "BIST": ("Europe/Istanbul", "18:10"),
    "XETRA": ("Europe/Berlin", "17:35"),
    "STOXX": ("Europe/Berlin", "17:30"),
    "LSE": ("Europe/London", "16:35"),
    "TSE": ("Asia/Tokyo", "15:30"),
    "NASDAQ": ("America/New_York", "16:00"),
    "NYSE": ("America/New_York", "16:00"),
    "SNP": ("America/New_York", "16:00"),
    "DJI": ("America/New_York", "16:00"),
    "RUSSELL": ("America/New_York", "16:00"),
    "CBOE": ("America/New_York", "16:15"),
    "COMEX": ("America/New_York", "17:00"),
    "NYMEX": ("America/New_York", "17:00"),
    "CBOT": ("America/New_York", "17:00"),
    "ICE": ("America/New_York", "17:00"),
    "FX": ("Europe/London", "23:59"),
}
FALLBACK_CLOSE = ("UTC", "23:59")


def _folder() -> Path:
    return Path(os.environ.get("VELA_KAGIT_DIR") or DEFAULT_DIR)


def _store_path() -> Path:
    return _folder() / "takipler.json"


def _journal_path() -> Path:
    return _folder() / "gunluk.csv"


def _now(now: datetime | None) -> datetime:
    return (now or datetime.now(UTC)).astimezone(UTC)


# --- kapanış saati -------------------------------------------------------------------------------------------


def close_time(symbol: str, day) -> datetime:
    """Sembolün piyasasının `day` günündeki kapanış anı (UTC)."""
    try:
        exchange = str(get_symbol(symbol)["exchange"])
    except KeyError:
        exchange = ""
    zone, hour = MARKET_CLOSE.get(exchange, FALLBACK_CLOSE)
    hh, mm = (int(part) for part in hour.split(":"))
    day = pd.Timestamp(day)
    local = datetime(day.year, day.month, day.day, hh, mm, tzinfo=ZoneInfo(zone))
    return local.astimezone(UTC)


# --- takipler -------------------------------------------------------------------------------------------------


def _read_store() -> dict[str, Any]:
    path = _store_path()
    if not path.is_file():
        return {"next_id": 1, "takipler": []}
    data = json.loads(path.read_text(encoding="utf-8"))  # bozuk dosya sessizce boş sayılmaz (kayıt kaybolmasın)
    data.setdefault("next_id", 1)
    data.setdefault("takipler", [])
    return data


def _write_store(data: dict[str, Any]) -> None:
    atomic_write_text(_store_path(), json.dumps(data, ensure_ascii=False, indent=2), newline="")


def code_hash(code: str) -> str:
    return hashlib.sha256(code.encode("utf-8")).hexdigest()[:12]


class AlreadyTracked(ValueError):
    """Aynı strateji aynı sembollerde zaten açık takipte (G-810)."""


def add_tracking(*, strategy_file: str, name: str, code: str, symbols: list[str], source: str,
                 now: datetime | None = None) -> dict[str, Any]:
    """Yeni takip: kodun kopyası ve semboller saklanır. `source`: sembol ya da liste adı (ekranda gösterilir).

    G-810: aynı strateji (aynı dosya ya da aynı kod) aynı sembol kümesinde açık takipteyse `AlreadyTracked`;
    durdurulmuş takip engel değildir (yeniden başlatılabilir, kayıtları ayrı tutulur)."""
    symbols = list(dict.fromkeys(s.strip() for s in symbols if s and s.strip()))
    if not symbols:
        raise ValueError("Takip için en az bir sembol gerekir.")
    if len(symbols) > MAX_SYMBOLS:
        raise ValueError(f"Bir takipte en fazla {MAX_SYMBOLS} sembol olabilir ({source}: {len(symbols)}).")
    data = _read_store()
    digest = code_hash(code)
    for other in data["takipler"]:
        same_strategy = other["strategy_file"] == strategy_file or other["code_hash"] == digest
        if other.get("active") and same_strategy and set(other["symbols"]) == set(symbols):
            raise AlreadyTracked(f"{name} bu listede zaten takipte ({other['source']}, "
                                 f"{other['created_at'][:10]} başladı).")
    tracking = {
        "id": int(data["next_id"]), "strategy_file": strategy_file, "name": name, "code": code,
        "code_hash": digest, "symbols": symbols, "source": source,
        "created_at": _now(now).isoformat(timespec="seconds"), "active": True, "stopped_at": None,
    }
    data["next_id"] = tracking["id"] + 1
    data["takipler"].append(tracking)
    _write_store(data)
    return tracking


def list_trackings() -> list[dict[str, Any]]:
    return list(_read_store()["takipler"])


def get_tracking(tracking_id: int) -> dict[str, Any]:
    for tracking in list_trackings():
        if tracking["id"] == tracking_id:
            return tracking
    raise KeyError(tracking_id)


def set_active(tracking_id: int, active: bool, now: datetime | None = None) -> dict[str, Any]:
    """Durdurulan takip yeni gün kaydetmez; yeniden başlatılınca aradaki günler de kaydedilmez (durdurulmuştu)."""
    data = _read_store()
    for tracking in data["takipler"]:
        if tracking["id"] == tracking_id:
            tracking["active"] = bool(active)
            tracking["stopped_at"] = None if active else _now(now).isoformat(timespec="seconds")
            if active:
                tracking["resumed_at"] = _now(now).isoformat(timespec="seconds")
            _write_store(data)
            return tracking
    raise KeyError(tracking_id)


def delete_tracking(tracking_id: int) -> None:
    """Takibi ve günlükteki satırlarını siler."""
    data = _read_store()
    kept = [t for t in data["takipler"] if t["id"] != tracking_id]
    if len(kept) == len(data["takipler"]):
        raise KeyError(tracking_id)
    data["takipler"] = kept
    _write_store(data)
    journal = read_journal()
    if not journal.empty:
        journal = journal[journal["takip"] != tracking_id]
        atomic_write_text(_journal_path(), journal.to_csv(index=False, columns=COLUMNS), newline="")


# --- günlük ---------------------------------------------------------------------------------------------------


def read_journal(tracking_id: int | None = None) -> pd.DataFrame:
    path = _journal_path()
    if not path.is_file() or path.stat().st_size == 0:
        return pd.DataFrame(columns=COLUMNS)
    journal = pd.read_csv(path, dtype={"symbol": str, "date": str, "prev_date": str, "recorded_at": str})
    journal["prev_date"] = journal["prev_date"].fillna("")
    journal["late"] = journal["late"].astype(str).str.lower().isin(["true", "1"])
    if tracking_id is not None:
        journal = journal[journal["takip"] == tracking_id]
    return journal.sort_values(["takip", "symbol", "date"]).reset_index(drop=True)


def _append_rows(rows: list[dict[str, Any]]) -> None:
    if not rows:
        return
    path = _journal_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    header = not path.is_file() or path.stat().st_size == 0
    with path.open("a", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS)
        if header:
            writer.writeheader()
        writer.writerows(rows)


def _start_time(tracking: dict[str, Any]) -> datetime:
    """Kaydın başladığı an: takip anı ya da (durdurulup açıldıysa) son açılış anı."""
    return datetime.fromisoformat(tracking.get("resumed_at") or tracking["created_at"]).astimezone(UTC)


def pending_days(tracking: dict[str, Any], symbol: str, index: pd.DatetimeIndex, last_recorded: str | None,
                 now: datetime | None = None) -> list[pd.Timestamp]:
    """Kaydedilecek günler: takipten sonra kapanan, kesinleşmiş ve henüz kaydedilmemiş günler (eskiden yeniye)."""
    start = _start_time(tracking)
    days = []
    for day in index:
        if last_recorded and day.strftime("%Y-%m-%d") <= last_recorded:
            continue
        closes_at = close_time(symbol, day)
        if closes_at < start:
            continue
        if closes_at + BUFFER > _now(now):
            break
        days.append(day)
    return days


def _clean_position(value: Any) -> float:
    value = float(value)
    return 0.0 if not np.isfinite(value) else value


def record_tracking(tracking: dict[str, Any], read_daily: Callable[[str], pd.DataFrame], runner: Callable,
                    now: datetime | None = None, budget: int = MAX_JOBS) -> dict[str, Any]:
    """Bir takibin kesinleşmiş yeni günlerini kaydeder. Döner: {"recorded", "errors", "jobs", "remaining"}.

    `runner(code, frames)` → {"positions": {anahtar: seri}, "errors": {anahtar: mesaj}} (`run_strategy_code_many`).
    Her (sembol, gün) için veri o günde kesilir; böylece geç yazılan gün de sadece o güne kadarki veriyi görür.
    """
    now = _now(now)
    journal = read_journal(tracking["id"])
    last = journal.groupby("symbol")["date"].max().to_dict() if not journal.empty else {}
    frames: dict[str, pd.DataFrame] = {}
    meta: dict[str, tuple[str, pd.Timestamp, pd.DataFrame]] = {}
    errors: dict[str, str] = {}
    remaining = 0
    for symbol in tracking["symbols"]:
        try:
            prices = read_daily(symbol)
        except Exception as exc:  # bir sembolün hatası ötekileri durdurmaz
            errors[symbol] = f"{getattr(exc, 'detail', None) or exc}"
            continue
        if prices is None or prices.empty:
            errors[symbol] = "Veri yüklenemedi."
            continue
        for day in pending_days(tracking, symbol, prices.index, last.get(symbol), now):
            if len(frames) >= budget:
                remaining += 1
                continue
            key = f"{symbol}|{day.strftime('%Y-%m-%d')}"
            frames[key] = prices.loc[:day]
            meta[key] = (symbol, day, prices)
    if not frames:
        return {"recorded": 0, "errors": errors, "jobs": 0, "remaining": remaining}
    result = runner(tracking["code"], frames)
    for key, message in (result.get("errors") or {}).items():
        errors[key.split("|")[0]] = str(message)
    rows = []
    recorded_at = now.isoformat(timespec="seconds")
    for key in frames:  # eskiden yeniye; bir sembolde hata olan günden sonrası yazılmaz (sıra bozulmasın)
        symbol, day, prices = meta[key]
        if symbol in errors:
            continue
        positions = result["positions"].get(key)
        if positions is None or len(positions) == 0:
            errors[symbol] = "Strateji bu günde pozisyon vermedi."
            continue
        positions, _ = restrict_shorts(pd.Series(positions, dtype=float), symbol)
        earlier = prices.index[prices.index < day]
        rows.append({
            "takip": tracking["id"], "symbol": symbol, "date": day.strftime("%Y-%m-%d"),
            "position": _clean_position(positions.iloc[-1]), "close": float(prices.at[day, "close"]),
            "prev_date": earlier[-1].strftime("%Y-%m-%d") if len(earlier) else "",
            "prev_close": float(prices.at[earlier[-1], "close"]) if len(earlier) else "",
            "recorded_at": recorded_at, "late": now - close_time(symbol, day) > LATE_AFTER,
        })
    _append_rows(rows)
    return {"recorded": len(rows), "errors": errors, "jobs": len(frames), "remaining": remaining}


# --- hesap ----------------------------------------------------------------------------------------------------


def _chain(positions: np.ndarray, returns: np.ndarray, cost: float) -> float:
    """Pozisyonlar günlerin kapanışında alınır: i. günün getirisi (i-1). günün pozisyonuyla; maliyet değişim kadar."""
    equity = 1.0
    previous = 0.0
    for i, position in enumerate(positions):
        if i > 0:
            equity *= 1.0 + previous * returns[i]
        equity *= 1.0 - cost * abs(position - previous)
        previous = position
    return equity - 1.0


def paper_series(rows: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    """Bir sembolün günlük satırlarından (tarih sırası) pozisyonlar ve günlük fiyat getirileri.

    Getirinin tabanı: satırdaki önceki kapanış önceki kayıtlı günle aynı günse onun (aynı indirmeden, temettü ve
    bölünme ölçeği tutarlı), değilse önceki kaydın kapanışı (`journal.forward_equity` ile aynı kural).
    """
    closes = rows["close"].to_numpy(dtype=float)
    positions = rows["position"].to_numpy(dtype=float)
    returns = np.zeros(len(rows))
    if len(rows) > 1:
        base = closes[:-1].copy()
        prev_close = pd.to_numeric(rows["prev_close"], errors="coerce").to_numpy(dtype=float)[1:]
        same_day = (rows["prev_date"].to_numpy()[1:] == rows["date"].to_numpy()[:-1]) & np.isfinite(prev_close) \
            & (prev_close > 0)
        base = np.where(same_day, prev_close, base)
        returns[1:] = closes[1:] / base - 1.0
    return positions, returns


def trades(rows: pd.DataFrame) -> list[dict[str, Any]]:
    """Pozisyonun değiştiği günler (kağıt işlemler); ilk gün nakitten başlanır."""
    items = []
    for symbol, group in rows.groupby("symbol", sort=False):
        previous = 0.0
        for record in group.itertuples(index=False):
            position = float(record.position)
            if abs(position - previous) > 1e-9:
                items.append({"symbol": symbol, "date": record.date, "from": previous, "to": position,
                              "price": float(record.close), "recorded_at": record.recorded_at,
                              "late": bool(record.late)})
            previous = position
    return sorted(items, key=lambda item: (item["date"], item["symbol"]), reverse=True)


def summary(tracking: dict[str, Any], rows: pd.DataFrame | None = None) -> dict[str, Any]:
    """Veri okumadan, sadece günlükten: gün sayısı, kağıt getiri (sembol ortalaması), pozisyondakiler, işlem sayısı.

    `bench_return` (G-810): al-tut, ilk kayıtlı kapanıştan son kayıtlıya, kağıt getiriyle aynı günlük zincirle
    (maliyetsiz), sembol ortalaması."""
    if rows is None:
        rows = read_journal(tracking["id"])
    base = {key: tracking[key] for key in ("id", "name", "strategy_file", "symbols", "source", "created_at",
                                           "active", "stopped_at", "code_hash")}
    if rows.empty:
        return {**base, "days": 0, "first": None, "last": None, "paper_return": None, "bench_return": None,
                "in_position": 0, "trades": 0, "late_days": 0}
    returns, bench, in_position = [], [], 0
    for symbol, group in rows.groupby("symbol", sort=False):
        positions, price_returns = paper_series(group)
        returns.append(_chain(positions, price_returns, trade_cost_bps(symbol) / 10_000))
        bench.append(float(np.prod(1.0 + price_returns[1:]) - 1.0))
        in_position += int(positions[-1] != 0)
    return {**base, "days": int(rows["date"].nunique()), "first": rows["date"].min(), "last": rows["date"].max(),
            "paper_return": float(np.mean(returns)), "bench_return": float(np.mean(bench)), "in_position": in_position, "trades": len(trades(rows)),
            "late_days": int(rows.loc[rows["late"], "date"].nunique())}


def compare(tracking: dict[str, Any], read_daily: Callable[[str], pd.DataFrame], runner: Callable,
            max_mismatches: int = 200) -> dict[str, Any]:
    """Kağıt kayıtları ile aynı kodun bugünkü veriyle backtesti, aynı günlerde.

    Sembol başına: kağıt getiri, backtest getirisi, al-tut (ilk kayıtlı kapanıştan), uyuşmayan gün sayısı.
    Toplam: sembol ortalaması. Maliyet iki tarafta da aynı (piyasa profili).
    """
    rows = read_journal(tracking["id"])
    result = {**summary(tracking, rows), "symbols_detail": [], "mismatches": [], "trades": trades(rows),
              "backtest_return": None, "bench_return": None, "paper_return_compared": None, "mismatch_days": 0,
              "errors": {}}
    if rows.empty:
        return result
    frames, groups = {}, {}
    for symbol, group in rows.groupby("symbol", sort=False):
        groups[symbol] = group
        try:
            prices = read_daily(symbol)
        except Exception as exc:
            result["errors"][symbol] = f"{getattr(exc, 'detail', None) or exc}"
            continue
        if prices is None or prices.empty:
            result["errors"][symbol] = "Veri yüklenemedi."
            continue
        frames[symbol] = prices.loc[:pd.Timestamp(group["date"].max())]
    run = runner(tracking["code"], frames) if frames else {"positions": {}, "errors": {}}
    result["errors"].update({k: str(v) for k, v in (run.get("errors") or {}).items()})
    paper_compared, backtest_all, bench_all = [], [], []
    for symbol, group in groups.items():
        positions, price_returns = paper_series(group)
        cost = trade_cost_bps(symbol) / 10_000
        paper = _chain(positions, price_returns, cost)
        detail = {"symbol": symbol, "name": display_name(symbol), "days": len(group), "position": float(positions[-1]),
                  "paper_return": paper, "backtest_return": None, "bench_return": None, "mismatch_days": None}
        bt = run["positions"].get(symbol)
        if symbol in frames and bt is not None and symbol not in result["errors"]:
            bt, _ = restrict_shorts(pd.Series(bt, dtype=float).fillna(0.0), symbol)
            days = pd.to_datetime(group["date"])
            closes = frames[symbol]["close"].reindex(days)
            bt_positions = bt.reindex(days)
            if closes.isna().any() or bt_positions.isna().any():
                result["errors"][symbol] = "Kayıtlı bazı günler bugünkü veride yok; karşılaştırılamadı."
            else:
                close_values = closes.to_numpy(dtype=float)
                bt_returns = np.zeros(len(close_values))
                bt_returns[1:] = close_values[1:] / close_values[:-1] - 1.0
                bt_values = bt_positions.to_numpy(dtype=float)
                detail["backtest_return"] = _chain(bt_values, bt_returns, cost)
                detail["bench_return"] = float(close_values[-1] / close_values[0] - 1.0)
                differ = np.abs(bt_values - positions) > 1e-9
                detail["mismatch_days"] = int(differ.sum())
                for day, paper_pos, bt_pos in zip(group["date"].to_numpy()[differ], positions[differ],
                                                  bt_values[differ]):
                    result["mismatches"].append({"symbol": symbol, "date": day, "paper": float(paper_pos),
                                                 "backtest": float(bt_pos)})
                paper_compared.append(paper)
                backtest_all.append(detail["backtest_return"])
                bench_all.append(detail["bench_return"])
        result["symbols_detail"].append(detail)
    if backtest_all:
        result["backtest_return"] = float(np.mean(backtest_all))
        result["bench_return"] = float(np.mean(bench_all))
        result["paper_return_compared"] = float(np.mean(paper_compared))  # aynı semboller üzerinden
    result["mismatch_days"] = len(result["mismatches"])
    result["mismatches"] = sorted(result["mismatches"], key=lambda m: (m["date"], m["symbol"]),
                                  reverse=True)[:max_mismatches]
    return result


