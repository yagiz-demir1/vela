"""Kağıt işlem kaydı (07.12, Yağız): kendi stratejilerinin sinyali gerçek zamanlı kaydedilir, backtestle karşılaştırılır.

İleri test günlüğünden (`journal.py`, G-053) farkı: GitHub'da sabit beş strateji yerine kullanıcının seçtiği kayıtlı
strateji, seçtiği sembol ya da listede, bu bilgisayarda izlenir.

- **Takip** (`veri/kagit/takipler.json`): strateji kodunun takibe alındığı andaki kopyası (sonradan dosya değişse de
  takip aynı kodla sürer; değiştiyse ekranda not), semboller ve başlangıç anı.
- **Günlük** (`veri/kagit/gunluk.csv`): her (takip, sembol, gün) için o gün kapanışındaki pozisyon ve kapanış. Sadece
  sona eklenir. Bir günün sinyali sadece o güne kadarki veriyle hesaplanır (veri o günde kesilir).
- **Kesinleşmiş mum:** gün içinde Yahoo'nun günlük mumu yarımdır. Bir gün ancak piyasanın kapanışından `BUFFER`
  sonra kaydedilir (`data/market_close.py`); mum gün içinde inip sonra yenilenemediyse gün bekler (G-1061). Takipten önce kapanmış günler kaydedilmez: sinyal o kapanışta bilinemezdi.
- **Geç kayıt:** uygulama kapalı kaldıysa kaçan günler sonradan, yine o güne kadarki veriyle kaydedilir ama
  kapanıştan `LATE_AFTER` sonra yazılan satır "geç" işaretlenir (o anda bu sinyalle işlem yapılamazdı).
- **İşlem:** pozisyonun değiştiği gün, o günün kapanışından (programın varsayılan işlem fiyatı). Hesap ve sabit
  kurallar backtestle aynıdır: BIST hisselerinde kısa pozisyon 0'a çekilir, maliyet piyasa profilinden düşülür.
- **Gün içi emirler** (G-1451, kodda `emir(...)`): stop, kâr al ve limit seviyeleri bir önceki kapanışta bellidir; o günün
  en yüksek ve en düşüğüyle çalışıp çalışmadığı gün kesinleşince hesaplanır ve satırın `fills` sütununa kendi fiyatıyla
  yazılır. Emirler takibin (ya da yeniden başlatmanın) ilk gününden yürütülür: ilk alım o günün kapanışındadır, stop o
  alımın fiyatından ölçülür. Tavan/taban kilitli günde emir de işlem yapamaz. Sonradan düzelen veri önceki kayıtla
  çelişirse gün içi dolum yazılmaz, değişiklik o günün kapanışında yapılmış sayılır.
- **Varsayımlar** (G-2153): takip, başlatıldığı testin maliyet, nakit faizi, ödünç, açığa satış ve tavan/taban seçimini saklar;
  sonuç ve geçmiş test bunlarla hesaplanır. Günün maliyeti kayıt anında satıra yazılır. Daha eski takipte varsayım yoktur: piyasa
  maliyeti, faizsiz nakit, tavan/taban kuralı yalnız gün içi emirlerde.
- **Backtest karşılaştırması** (`compare`): aynı kod bugünkü veriyle baştan çalıştırılır; aynı günlerde pozisyon ve
  getiri karşılaştırılır. Fark iki yerden gelir: sinyalin sonradan değişmesi (geleceğe bakan kod ya da sonradan
  düzelen veri) ve fiyatların sonradan düzeltilmesi (temettü, bölünme). Uyuşmayan günler listelenir.
"""

import csv
import hashlib
import json
import os
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Callable, NamedTuple

import numpy as np
import pandas as pd

from vela.data.cash import cash_series
from vela.data.loader import unfinished_days
from vela.data.market_close import BUFFER, FALLBACK_CLOSE, MARKET_CLOSE, close_time, is_final  # noqa: F401 (saatleri causal/sharp.py de buradan okur)
from vela.data.rates import currency_of
from vela.data.symbols import display_name, earns_short_interest, get_symbol
from vela.engine.orders import Orders, fills_by_day, orders_on, run_orders
from vela.engine.market_rules import block_locked_trades, has_price_limits, locked_days, restrict_shorts, trade_cost_bps
from vela.engine.rebalancing import single_before_trade
from vela.engine.shorting import carried_weights, price_factors
from vela.data.atomic import atomic_write_text

DEFAULT_DIR = Path("veri") / "kagit"
MAX_SYMBOLS = 100
MAX_JOBS = 400  # bir kontrolde en çok bu kadar (sembol, gün) hesaplanır; kalan sonraki kontrolde
LATE_AFTER = timedelta(hours=24)
COLUMNS = ["takip", "symbol", "date", "position", "close", "prev_date", "prev_close", "recorded_at", "late", "fills", "cost_bps", "before_close"]
UNTESTED = {"costs": "market", "cost_bps": 0.0, "cash": "none", "borrow_bps": 0.0, "shorts": "market", "limits": "none"}  # varsayımsız eski takip


def _folder() -> Path:
    return Path(os.environ.get("VELA_KAGIT_DIR") or DEFAULT_DIR)


def _store_path() -> Path:
    return _folder() / "takipler.json"


def _journal_path() -> Path:
    return _folder() / "gunluk.csv"


def _now(now: datetime | None) -> datetime:
    return (now or datetime.now(UTC)).astimezone(UTC)


# --- takipler -------------------------------------------------------------------------------------------------


_store_lock = threading.Lock()  # takipler.json'ı okuyup yazan işler sırayla (G-1395: aynı anda iki ekleme birini siliyordu)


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


class AlreadyTracking(ValueError):
    """Aynı strateji aynı listede zaten açık takipte (G-807)."""


def code_hash(code: str) -> str:
    return hashlib.sha256(code.encode("utf-8")).hexdigest()[:12]


def add_tracking(*, strategy_file: str, name: str, code: str, symbols: list[str], source: str,
                 now: datetime | None = None, assumptions: dict[str, Any] | None = None, not_followed: list[str] | tuple = ()) -> dict[str, Any]:
    """Yeni takip: kodun kopyası, semboller ve varsayımlar (`UNTESTED`in alanları) saklanır. `source`: sembol ya da liste adı
    (ekranda gösterilir). `not_followed`: testte seçili olup takibin hesaplayamadığı varsayımlar."""
    symbols = list(dict.fromkeys(s.strip() for s in symbols if s and s.strip()))
    if not symbols:
        raise ValueError("Takip için en az bir sembol gerekir.")
    if len(symbols) > MAX_SYMBOLS:
        raise ValueError(f"Bir takipte en fazla {MAX_SYMBOLS} sembol olabilir ({source}: {len(symbols)}).")
    with _store_lock:
        data = _read_store()
        if any(t.get("active") and t["strategy_file"] == strategy_file and t["source"] == source
               for t in data["takipler"]):
            raise AlreadyTracking(f"{name} bu listede ({source}) zaten takipte.")
        tracking = {
            "id": int(data["next_id"]), "strategy_file": strategy_file, "name": name, "code": code,
            "code_hash": code_hash(code), "symbols": symbols, "source": source,
            "created_at": _now(now).isoformat(timespec="seconds"), "active": True, "stopped_at": None,
        }
        if assumptions is not None:
            tracking |= {"assumptions": dict(assumptions), "not_followed": list(not_followed)}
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
    """Durdurulan takip yeni gün kaydetmez; yeniden başlatılınca aradaki günler de kaydedilmez (durdurulmuştu);
    aradaki fiyat hareketi getiriye yazılmaz (`paper_series`, G-1092).
    Yeniden başlatma anları `resumes` listesinde tutulur."""
    with _store_lock:
        data = _read_store()
        for tracking in data["takipler"]:
            if tracking["id"] == tracking_id:
                tracking["active"] = bool(active)
                tracking["stopped_at"] = None if active else _now(now).isoformat(timespec="seconds")
                if active:
                    earlier = resume_times(tracking)  # eski kayıtta yalnız son yeniden başlatma bilinir
                    tracking["resumed_at"] = _now(now).isoformat(timespec="seconds")
                    tracking["resumes"] = [*earlier, tracking["resumed_at"]]
                _write_store(data)
                return tracking
    raise KeyError(tracking_id)


def resume_times(tracking: dict[str, Any]) -> list[str]:
    """Takibin yeniden başlatıldığı anlar (eski kayıtta yalnız sonuncusu bilinir)."""
    known = tracking.get("resumes")
    return list(known) if known is not None else [t for t in [tracking.get("resumed_at")] if t]


def delete_tracking(tracking_id: int) -> None:
    """Takibi ve günlükteki satırlarını siler."""
    with _store_lock:
        data = _read_store()
        kept = [t for t in data["takipler"] if t["id"] != tracking_id]
        if len(kept) == len(data["takipler"]):
            raise KeyError(tracking_id)
        data["takipler"] = kept
        _write_store(data)
    with _journal_lock:  # araya giren kontrolün yeni satırları silinmesin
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
    journal["fills"] = journal["fills"].fillna("").astype(str) if "fills" in journal else ""  # G-1451'den önceki dosyada yok
    journal["cost_bps"] = pd.to_numeric(journal["cost_bps"]) if "cost_bps" in journal else np.nan  # G-2153'ten önceki dosyada yok
    journal["before_close"] = pd.to_numeric(journal["before_close"]) if "before_close" in journal else np.nan  # G-2253'ten önceki dosyada yok
    if tracking_id is not None:
        journal = journal[journal["takip"] == tracking_id]
    return journal.sort_values(["takip", "symbol", "date"]).reset_index(drop=True)


_journal_lock = threading.RLock()  # günlüğü okuyup yazan işler sırayla (G-1092: aynı anda iki kontrol çift satır yazıyordu)


def _append_rows(rows: list[dict[str, Any]]) -> int:
    """Günlükte olmayan (takip, sembol, gün) satırlarını ekler; var olan ikinci kez yazılmaz. Döner: eklenen satır."""
    with _journal_lock:
        journal = read_journal()
        written = set(zip(journal["takip"].astype(int), journal["symbol"], journal["date"]))
        rows = [row for row in rows if (int(row["takip"]), row["symbol"], row["date"]) not in written]
        _write_new_rows(rows)
        return len(rows)


def _write_new_rows(rows: list[dict[str, Any]]) -> None:
    if not rows:
        return
    path = _journal_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    header = not path.is_file() or path.stat().st_size == 0
    if not header:
        _add_new_columns(path)
    with path.open("a", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS)
        if header:
            writer.writeheader()
        writer.writerows(rows)


def _add_new_columns(path: Path) -> None:
    """Eski sürümün günlüğünde son sütunlar yoktur: başlığa eklenir, eski satırlarda boş okunur (satırlara dokunulmaz)."""
    text = path.read_text(encoding="utf-8")
    first, newline, rest = text.partition("\n")
    known = first.strip().split(",")
    if len(known) < len(COLUMNS) and known == COLUMNS[:len(known)]:
        atomic_write_text(path, ",".join(COLUMNS) + newline + rest, newline="")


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
        if not is_final(symbol, day, _now(now)):
            break
        days.append(day)
    return days


def _clean_position(value: Any) -> float:
    value = float(value)
    return 0.0 if not np.isfinite(value) else value


def first_day(symbol: str, index: pd.DatetimeIndex, moment: str) -> pd.Timestamp | None:
    """`moment`ten (takibin başladığı ya da yeniden başlatıldığı an) sonra kapanan ilk gün; henüz yoksa None."""
    start = datetime.fromisoformat(moment).astimezone(UTC)
    near = index[index >= pd.Timestamp(start.date()) - pd.Timedelta(days=2)]
    return next((day for day in near if close_time(symbol, day) >= start), None)


def order_starts(tracking: dict[str, Any], symbol: str, index: pd.DatetimeIndex, recorded: set[str]) -> list[pd.Timestamp]:
    """Emirlerin yürütülmeye başladığı günler. Yeniden başlatma ancak arada işlem günü atlandıysa yeni başlangıçtır; iki
    kapanış arasında durdurulup açılan takipte önceki pozisyonun stopu sürer. `recorded`: sembolün kayıtlı günleri."""
    starts = {first_day(symbol, index, tracking["created_at"])}
    for moment in resume_times(tracking):
        first = first_day(symbol, index, moment)
        if first is not None and not {f"{day:%Y-%m-%d}" for day in index[index < first][-1:]} & recorded:
            starts.add(first)
    return sorted(starts - {None})


def rules_of(tracking: dict[str, Any]) -> dict[str, Any]:
    return tracking.get("assumptions") or UNTESTED


def _allowed(positions: pd.Series, symbol: str, tracking: dict[str, Any]) -> pd.Series:
    return positions if rules_of(tracking)["shorts"] == "allow" else restrict_shorts(positions, symbol)[0]


def _order_limits(tracking: dict[str, Any], symbol: str) -> str | None:
    """Gün içi emirlerde tavan/taban kuralı; eski takipte hep açıktı."""
    return symbol if "assumptions" not in tracking or rules_of(tracking)["limits"] == "market" else None


def _locks(tracking: dict[str, Any], symbol: str, prices: pd.DataFrame) -> tuple[pd.Series, pd.Series] | None:
    """Kapanışta (alım, satım) yapılamayan günler; kural yoksa None."""
    return locked_days(prices) if rules_of(tracking)["limits"] == "market" and has_price_limits(symbol) else None


def order_days(prices: pd.DataFrame, positions: pd.Series, orders: Orders, fresh: pd.Series | None, limits_of: str | None,
               first: pd.Timestamp) -> tuple[pd.Series, dict[pd.Timestamp, list]]:
    """Emirli strateji `first` gününden yürütülür: (kapanış pozisyonları, gün → gün içi dolumlar)."""
    window = prices.loc[first:]
    run = run_orders(window, positions.loc[window.index], orders_on(orders, window.index), fresh=fresh, limits_of=limits_of,
                     history=prices)
    return run.positions.groupby(run.positions.index.normalize()).last(), fills_by_day(run)


def record_tracking(tracking: dict[str, Any], read_daily: Callable[[str], pd.DataFrame], runner: Callable,
                    now: datetime | None = None, budget: int = MAX_JOBS, daily_cost: Callable | None = None) -> dict[str, Any]:
    """Bir takibin kesinleşmiş yeni günlerini kaydeder. Döner: {"recorded", "errors", "jobs", "remaining"}.

    `runner(code, frames)` → {"positions": {anahtar: seri}, "errors": {anahtar: mesaj}} (`run_strategy_code_many`).
    `daily_cost(varsayımlar, symbol, prices)`: günlerin işlem maliyeti, bps (tek sayı ya da seri); verilmezse piyasanınki.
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
        # G-1061: gün içinde inmiş ve kapanıştan sonra yenilenememiş mum kapanış değildir; o gün bekler.
        waiting = unfinished_days(prices)
        for day in pending_days(tracking, symbol, prices.index, last.get(symbol), now):
            if day in waiting:
                break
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
    held = journal.groupby("symbol")["position"].last().to_dict() if not journal.empty else {}
    recorded_at = now.isoformat(timespec="seconds")
    day_rules: dict[str, tuple] = {}  # sembol → (günlerin maliyeti, kilitli günler)
    for key in frames:  # eskiden yeniye; bir sembolde hata olan günden sonrası yazılmaz (sıra bozulmasın)
        symbol, day, prices = meta[key]
        if symbol in errors:
            continue
        positions = result["positions"].get(key)
        if positions is None or len(positions) == 0:
            errors[symbol] = "Strateji bu günde pozisyon vermedi."
            continue
        if symbol not in day_rules:
            day_rules[symbol] = (_day_costs(tracking, symbol, prices, daily_cost), _locks(tracking, symbol, prices))
        costs, locks = day_rules[symbol]
        positions = _allowed(pd.Series(positions, dtype=float), symbol, tracking)
        earlier = prices.index[prices.index < day]
        fills = []
        if (orders := (result.get("orders") or {}).get(key)) is not None:
            recorded = set(journal.loc[journal["symbol"] == symbol, "date"].astype(str))
            start = order_starts(tracking, symbol, frames[key].index, recorded)[-1]
            positions, by_day = order_days(frames[key], positions, orders, (result.get("fresh") or {}).get(key), _order_limits(tracking, symbol), start)
            if len(positions) > 1 and positions.iloc[-2] == held.get(symbol, 0.0):  # önceki kayıtla çelişmiyorsa
                fills = by_day.get(day, [])
        elif locks is not None:  # kilitli günde alım ya da satım yapılamaz: önceki kaydın pozisyonu sürer
            wanted = pd.Series([held.get(symbol, 0.0), _clean_position(positions.iloc[-1])], [pd.NaT, day])
            positions, _ = block_locked_trades(wanted, *locks)
        held[symbol] = _clean_position(positions.iloc[-1])
        rows.append({
            "takip": tracking["id"], "symbol": symbol, "date": day.strftime("%Y-%m-%d"),
            "position": _clean_position(positions.iloc[-1]), "close": float(prices.at[day, "close"]),
            "prev_date": earlier[-1].strftime("%Y-%m-%d") if len(earlier) else "",
            "prev_close": float(prices.at[earlier[-1], "close"]) if len(earlier) else "",
            "recorded_at": recorded_at, "late": now - close_time(symbol, day) > LATE_AFTER,
            "fills": json.dumps(fills, ensure_ascii=False) if fills else "", "cost_bps": "" if costs is None else float(costs[day]),
            "before_close": float(prices.at[earlier[-2], "close"]) if len(earlier) > 1 else "",  # önceki günün kesinleşmiş değişimi için
        })
    return {"recorded": _append_rows(rows), "errors": errors, "jobs": len(frames), "remaining": remaining}


def _day_costs(tracking: dict[str, Any], symbol: str, prices: pd.DataFrame, daily_cost: Callable | None) -> pd.Series | None:
    """Günlerin işlem maliyeti (bps); varsayımsız eski takipte None: maliyet okunurken piyasadan gelir."""
    if "assumptions" not in tracking:
        return None
    rules = rules_of(tracking)
    fixed = rules["cost_bps"] if rules["costs"] == "fixed" else trade_cost_bps(symbol)
    return pd.Series(daily_cost(rules, symbol, prices) if daily_cost else fixed, prices.index, dtype=float)


# --- hesap ----------------------------------------------------------------------------------------------------


class Carry(NamedTuple):
    """Pozisyon taşırken işleyen günlük oranlar: boştaki nakdin faizi ve ödünç maliyeti. `short_interest`: `run_backtest`teki gibi."""
    idle: np.ndarray
    borrow: np.ndarray
    short_interest: bool


def daily_growth(positions: np.ndarray, returns: np.ndarray, cost: float | np.ndarray, carry: Carry | None = None,
                 ends: np.ndarray | None = None) -> np.ndarray:
    """Gün gün sermaye çarpanı. Pozisyonlar günlerin kapanışında alınır: i. günün getirisi (i-1). günün pozisyonuyla;
    maliyet değişim kadar. Açığa satışta adet motordaki gibi sabittir (G-1070); kısmi alım pozisyonunun dengelenmesi (G-2249), nakit ve
    ödünç de motordaki gibi (G-2153). `ends`: satırlar gün parçalarıysa günün son parçası mı (`rebalancing.day_ends`)."""
    before, held = carried_weights(np.cumprod(1.0 + returns), positions)
    taken = np.concatenate(([0.0], held[:-1]))
    growth = price_factors(taken, returns)
    if carry is not None:
        used = taken if carry.short_interest else np.abs(np.concatenate(([0.0], positions[:-1])))
        growth = np.where(growth > 0, growth + (1.0 - used) * carry.idle, 0.0)
    before = single_before_trade(np.asarray(positions, dtype=float), returns[1:], growth[1:], before, ends)
    if carry is not None:
        growth = growth * np.maximum(1.0 - np.maximum(-taken, 0.0) * carry.borrow, 0.0)
    return growth * np.maximum(1.0 - cost * np.abs(held - before), 0.0)


def order_growth(positions: np.ndarray, returns: np.ndarray, closes: np.ndarray, fills: list[list], cost: float | np.ndarray,
                 carry: Carry | None = None) -> np.ndarray:
    """`daily_growth`, gün içi dolumlar kendi fiyatından (G-1451): dolumlu gün parçalara bölünür, çarpanı parçaların çarpımıdır.
    İlk günde ve durdurulmuş arayı kapatan günde (getirisi sayılmayan satır) dolum olmaz: emirler o günün kapanışında başlar.
    Gecenin faizi ve ödüncü günün ilk parçasındadır (`sessions.spread_cash` gibi)."""
    if not any(fills):
        return daily_growth(positions, returns, cost, carry)
    held, moves, starts = [], [], []
    for position, change, close, inside in zip(positions, returns, closes, fills):
        starts.append(len(held))
        last = base = close / (1.0 + change)
        for _, price, after, _ in inside:
            moves.append(price / last - 1.0)
            held.append(after)
            last = price
        moves.append(close / last - 1.0 if last != base else change)
        held.append(position)
    if np.ndim(cost):
        cost = np.repeat(cost, np.diff([*starts, len(held)]))
    if carry is not None:
        idle, borrow = np.zeros(len(held)), np.zeros(len(held))
        idle[starts], borrow[starts] = carry.idle, carry.borrow
        carry = carry._replace(idle=idle, borrow=borrow)
    ends = np.isin(np.arange(1, len(held) + 1), [*starts, len(held)])
    return np.multiply.reduceat(daily_growth(np.array(held), np.array(moves), cost, carry, ends), starts)


def row_fills(rows: pd.DataFrame) -> list[list]:
    """Satırların gün içi dolumları: [adım, fiyat, yeni pozisyon, neden] listeleri."""
    if "fills" not in rows:
        return [[]] * len(rows)
    return [json.loads(text) if text else [] for text in rows["fills"]]


def row_growth(rows: pd.DataFrame, resumes: list[str] | tuple, cost: float | np.ndarray, carry: Carry | None = None) -> np.ndarray:
    """Bir sembolün günlük satırlarının sermaye çarpanı (`paper_series`, gün içi dolumlarla)."""
    positions, returns = paper_series(rows, resumes)
    return order_growth(positions, returns, rows["close"].to_numpy(dtype=float) * corrections(rows), row_fills(rows), cost, carry)


def row_costs(rows: pd.DataFrame, symbol: str) -> float | np.ndarray:
    """Satırların işlem maliyeti (oran): kayıt anında yazılan, yazılmamışsa piyasanınki."""
    usual = trade_cost_bps(symbol)
    if "cost_bps" not in rows or rows["cost_bps"].isna().all():
        return usual / 10_000
    return rows["cost_bps"].fillna(usual).to_numpy(dtype=float) / 10_000


def carry_of(tracking: dict[str, Any], symbol: str, rows: pd.DataFrame) -> Carry | None:
    """Kayıtlı günlerin nakit faizi ve ödünç maliyeti; durdurulmuş arada ikisi de işlemez. Takipte ikisi de yoksa None."""
    rules = rules_of(tracking)
    if rules["cash"] != "rate" and not rules["borrow_bps"]:
        return None
    days = pd.DatetimeIndex(pd.to_datetime(rows["date"]))
    idle = cash_series(days, _currency(symbol))["idle"].to_numpy(dtype=float) if rules["cash"] == "rate" else np.zeros(len(days))
    nights = np.concatenate(([0.0], np.diff(days.to_numpy()) / np.timedelta64(1, "D")))
    open_ = ~resumed_rows(rows, resume_times(tracking))
    return Carry(idle * open_, rules["borrow_bps"] / 10_000 / 365 * nights * open_, rules["cash"] == "rate" and earns_short_interest(symbol))


def _currency(symbol: str) -> str:
    try:
        return str(get_symbol(symbol)["currency"])
    except KeyError:
        return currency_of(symbol)


def symbol_growth(tracking: dict[str, Any], symbol: str, rows: pd.DataFrame) -> np.ndarray:
    """Takibin bir semboldeki günlük sermaye çarpanı, kendi varsayımlarıyla."""
    return row_growth(rows, resume_times(tracking), row_costs(rows, symbol), carry_of(tracking, symbol, rows))


def _chain(positions: np.ndarray, returns: np.ndarray, cost: float) -> float:
    """Kağıt getiri: `daily_growth` çarpanlarının bileşiği."""
    return float(np.prod(daily_growth(positions, returns, cost)) - 1.0)


def corrections(rows: pd.DataFrame) -> np.ndarray:
    """Günün kesinleşen kapanışı / o akşam yazılan kapanış (G-2253); düzeltme yoksa ya da bilinmiyorsa 1.

    Borsa kapandıktan hemen sonra okunan kapanış ertesi gün değişebilir (BIST kapanış seansı). Ertesi günün satırı aynı indirmeden
    önceki iki günün kapanışını da taşır (`prev_close`, `before_close`). Yalnız yakın olan değiştiyse o kapanış düzeltilmiştir. Uzak
    olan da değiştiyse nedeni temettü, bölünme, sonradan gelen bir gün ya da geç düzeltme olabilir: düzeltme sayılmaz. Satırlar değişmez."""
    found = np.ones(len(rows))
    if len(rows) < 2 or "before_close" not in rows:
        return found
    close, before, earlier = (pd.to_numeric(rows[name], errors="coerce").to_numpy(dtype=float) for name in ("close", "prev_close", "before_close"))
    follows = rows["prev_date"].fillna("").astype(str).to_numpy()[1:] == rows["date"].astype(str).to_numpy()[:-1]
    same = np.isclose(earlier[1:], before[:-1], rtol=1e-6, atol=0.0)
    with np.errstate(all="ignore"):
        ratio = before[1:] / close[:-1]
    found[:-1] = np.where(follows & same & np.isfinite(ratio) & (ratio > 0), ratio, 1.0)
    return found


def paper_series(rows: pd.DataFrame, resumes: list[str] | tuple = ()) -> tuple[np.ndarray, np.ndarray]:
    """Bir sembolün günlük satırlarından (tarih sırası) pozisyonlar ve günlük fiyat getirileri.

    Getirinin tabanı: satırdaki önceki kapanış önceki kayıtlı günle aynı günse onun (aynı indirmeden, temettü ve
    bölünme ölçeği tutarlı), değilse önceki kaydın kapanışı (`journal.forward_equity` ile aynı kural).
    Ertesi gün düzeltilen kapanışın farkı o günün getirisindedir (`corrections`).

    `resumes` (sanal portföy, G-1092): takibin yeniden başlatıldığı anlar (`resume_times`). Durdurulmuş arayı kapatan
    satırın (önceki kayıttan sonra, kendi gününde ya da öncesinde bir yeniden başlatma var ve arada kayıtsız gün
    kalmış) getirisi 0 sayılır: o arada pozisyon taşınmamıştır. Eskiden aradaki bütün hareket eski pozisyona yazılıyordu.
    """
    closes = rows["close"].to_numpy(dtype=float)
    positions = rows["position"].to_numpy(dtype=float)
    returns = np.zeros(len(rows))
    if len(rows) > 1:
        base = closes[:-1].copy()
        prev_close = pd.to_numeric(rows["prev_close"], errors="coerce").to_numpy(dtype=float)[1:]
        follows = rows["prev_date"].fillna("").astype(str).to_numpy()[1:] == rows["date"].to_numpy()[:-1]
        base = np.where(follows & np.isfinite(prev_close) & (prev_close > 0), prev_close, base)
        returns[1:] = closes[1:] * corrections(rows)[1:] / base - 1.0
        returns[1:][resumed_rows(rows, resumes)[1:]] = 0.0
    return positions, returns


def resumed_rows(rows: pd.DataFrame, resumes: list[str] | tuple) -> np.ndarray:
    """Gün başına: bu satır durdurulmuş bir arayı mı kapatıyor (bkz. `paper_series`)."""
    out = np.zeros(len(rows), dtype=bool)
    if len(rows) > 1 and len(resumes):
        dates = rows["date"].astype(str).to_numpy()
        follows = rows["prev_date"].fillna("").astype(str).to_numpy()[1:] == dates[:-1]
        days = [datetime.fromisoformat(moment).astimezone(UTC).date().isoformat() for moment in resumes]
        out[1:] = ~follows & np.array([any(before < day <= own for day in days) for before, own in zip(dates[:-1], dates[1:])])
    return out


def trades(rows: pd.DataFrame) -> list[dict[str, Any]]:
    """Pozisyonun değiştiği günler (kağıt işlemler); ilk gün nakitten başlanır. `reason`: gün içi emirle olduysa hangisi
    ("limit", "zarar kes", "kâr al", "takip eden stop"), kapanıştaki işlemde boş."""
    items = []
    for symbol, group in rows.groupby("symbol", sort=False):
        previous = 0.0
        for record, fills in zip(group.itertuples(index=False), row_fills(group)):
            changes = [(price, after, reason) for _, price, after, reason in fills]
            for order, (price, position, reason) in enumerate([*changes, (float(record.close), float(record.position), "")]):
                if abs(position - previous) > 1e-9:
                    items.append({"symbol": symbol, "date": record.date, "from": previous, "to": position,
                                  "price": price, "recorded_at": record.recorded_at,
                                  "late": bool(record.late), "reason": reason, "order": order})
                previous = position
    items.sort(key=lambda item: (item["date"], item["symbol"], item["order"]), reverse=True)
    return [{key: value for key, value in item.items() if key != "order"} for item in items]


def summary(tracking: dict[str, Any], rows: pd.DataFrame | None = None) -> dict[str, Any]:
    """Veri okumadan, sadece günlükten: gün sayısı, kağıt getiri ve aynı günlerde al-tut (sembol ortalaması),
    pozisyondakiler, işlem sayısı."""
    if rows is None:
        rows = read_journal(tracking["id"])
    base = {key: tracking[key] for key in ("id", "name", "strategy_file", "symbols", "source", "created_at",
                                           "active", "stopped_at", "code_hash")}
    base |= {"assumptions": None, "not_followed": tracking.get("not_followed", [])}
    if "assumptions" in tracking:
        base["assumptions"] = {**tracking["assumptions"], "execution": "close", "currency": "local"}
    if rows.empty:
        return {**base, "days": 0, "first": None, "last": None, "paper_return": None, "bench_return": None,
                "in_position": 0, "trades": 0, "late_days": 0}
    returns, bench, in_position = [], [], 0
    for symbol, group in rows.groupby("symbol", sort=False):
        positions, price_returns = paper_series(group, resume_times(tracking))
        returns.append(float(np.prod(symbol_growth(tracking, symbol, group)) - 1.0))
        bench.append(_chain(np.ones(len(positions)), price_returns, 0.0))  # G-807: aynı günlerde al-tut
        in_position += int(positions[-1] != 0)
    return {**base, "days": int(rows["date"].nunique()), "first": rows["date"].min(), "last": rows["date"].max(),
            "paper_return": float(np.mean(returns)), "bench_return": float(np.mean(bench)), "in_position": in_position, "trades": len(trades(rows)),
            "late_days": int(rows.loc[rows["late"], "date"].nunique())}


def _fill_names(fills: list) -> list[str]:
    return [reason for *_, reason in fills]


def _orders_today(tracking: dict[str, Any], prices: pd.DataFrame, positions: pd.Series, orders: Orders, fresh: pd.Series | None,
                  symbol: str, days: pd.Series) -> tuple[pd.Series, list[list]]:
    """Emirli stratejinin bugünkü veriyle sonucu, kayıtlı günlerde: takibin her açık dönemi kaydedildiği gibi kendi ilk
    gününden yürütülür. Döner: (kapanış pozisyonları, günlerin dolumları)."""
    firsts = order_starts(tracking, symbol, prices.index, {f"{day:%Y-%m-%d}" for day in days})
    closing, fills = pd.Series(dtype=float), {}
    for number, first in enumerate(firsts):
        until = prices if number + 1 == len(firsts) else prices.loc[prices.index < firsts[number + 1]]
        cut = {name: series.loc[until.index] for name, series in (("positions", positions), ("fresh", fresh)) if series is not None}
        held, inside = order_days(until, cut["positions"], orders, cut.get("fresh"), _order_limits(tracking, symbol), first)
        closing = held if closing.empty else pd.concat([closing, held])
        fills.update(inside)
    return closing, [fills.get(day, []) for day in days]


def compare(tracking: dict[str, Any], read_daily: Callable[[str], pd.DataFrame], runner: Callable,
            max_mismatches: int = 200, daily_cost: Callable | None = None) -> dict[str, Any]:
    """Kağıt kayıtları ile aynı kodun bugünkü veriyle backtesti, aynı günlerde.

    Sembol başına: kağıt getiri, backtest getirisi, al-tut (kayıtlı kapanışlarla; bugünkü veriyle olanı `bench_today`), uyuşmayan gün sayısı.
    Toplam: sembol ortalaması. İki taraf da takibin varsayımlarıyla hesaplanır; `daily_cost`: `record_tracking` gibi.
    """
    rows = read_journal(tracking["id"])
    result = {**summary(tracking, rows), "symbols_detail": [], "mismatches": [], "trades": trades(rows),
              "backtest_return": None, "bench_today": None, "paper_return_compared": None, "mismatch_days": 0,
              "errors": {}}
    if rows.empty:
        return result
    frames, full, groups = {}, {}, {}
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
        full[symbol], frames[symbol] = prices, prices.loc[:pd.Timestamp(group["date"].max())]
    run = runner(tracking["code"], frames) if frames else {"positions": {}, "errors": {}}
    result["errors"].update({k: str(v) for k, v in (run.get("errors") or {}).items()})
    paper_compared, backtest_all, bench_all, bench_recorded = [], [], [], []
    for symbol, group in groups.items():
        positions, price_returns = paper_series(group, resume_times(tracking))
        paper = float(np.prod(symbol_growth(tracking, symbol, group)) - 1.0)
        detail = {"symbol": symbol, "name": display_name(symbol), "days": len(group), "position": float(positions[-1]),
                  "paper_return": paper, "backtest_return": None, "mismatch_days": None, "bench_today": None,
                  # G-1198: al-tut listedekiyle aynı hesap (kayıtlı kapanışlar); bugünkü veriyle olan `bench_today`
                  "bench_return": _chain(np.ones(len(positions)), price_returns, 0.0)}
        bt = run["positions"].get(symbol)
        if symbol in frames and bt is not None and symbol not in result["errors"]:
            bt = _allowed(pd.Series(bt, dtype=float).fillna(0.0), symbol, tracking)
            days = pd.to_datetime(group["date"])
            bt_fills: list[list] = [[]] * len(group)
            if (orders := (run.get("orders") or {}).get(symbol)) is not None:
                bt, bt_fills = _orders_today(tracking, frames[symbol], bt, orders, (run.get("fresh") or {}).get(symbol), symbol, days)
            elif (locks := _locks(tracking, symbol, frames[symbol])) is not None:
                bt, _ = block_locked_trades(bt.reindex(days), *locks)
            closes = frames[symbol]["close"].reindex(days)
            bt_positions = bt.reindex(days)
            if closes.isna().any() or bt_positions.isna().any():
                result["errors"][symbol] = "Kayıtlı bazı günler bugünkü veride yok; karşılaştırılamadı."
            else:
                close_values = closes.to_numpy(dtype=float)
                bt_returns = np.zeros(len(close_values))
                bt_returns[1:] = close_values[1:] / close_values[:-1] - 1.0
                bt_returns[resumed_rows(group, resume_times(tracking))] = 0.0  # durdurulmuş ara üçünde de sayılmaz
                bt_values = bt_positions.to_numpy(dtype=float)
                today = _day_costs(tracking, symbol, full[symbol], daily_cost)  # kaydın maliyeti değil, bugünkü veriyle hesaplanan
                cost = row_costs(group, symbol) if today is None else today.reindex(days).to_numpy(dtype=float) / 10_000
                detail["backtest_return"] = float(np.prod(order_growth(bt_values, bt_returns, close_values, bt_fills, cost,
                                                                       carry_of(tracking, symbol, group))) - 1.0)
                detail["bench_today"] = float(np.prod(1.0 + bt_returns) - 1.0)
                differ = np.abs(bt_values - positions) > 1e-9
                written = row_fills(group)
                differ |= np.array([_fill_names(a) != _fill_names(b) for a, b in zip(written, bt_fills)], dtype=bool)
                detail["mismatch_days"] = int(differ.sum())
                for i in np.flatnonzero(differ):
                    result["mismatches"].append({"symbol": symbol, "date": group["date"].iloc[i], "paper": float(positions[i]),
                                                 "backtest": float(bt_values[i]), "paper_fills": _fill_names(written[i]),
                                                 "backtest_fills": _fill_names(bt_fills[i])})
                paper_compared.append(paper)
                backtest_all.append(detail["backtest_return"])
                bench_all.append(detail["bench_today"])
                bench_recorded.append(detail["bench_return"])
        result["symbols_detail"].append(detail)
    if backtest_all:
        result["backtest_return"] = float(np.mean(backtest_all))
        result["bench_today"] = float(np.mean(bench_all))
        result["bench_return"] = float(np.mean(bench_recorded))  # kartlar aynı semboller üzerinden
        result["paper_return_compared"] = float(np.mean(paper_compared))  # aynı semboller üzerinden
    result["mismatch_days"] = len(result["mismatches"])
    result["mismatches"] = sorted(result["mismatches"], key=lambda m: (m["date"], m["symbol"]),
                                  reverse=True)[:max_mismatches]
    return result


