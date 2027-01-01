"""Gün içinde gerçekleşen emirler (G-1410): zarar kes, kâr al, takip eden stop ve limitli giriş.

Strateji yine bir sinyal üretir (alımda, nakitte, açığa satışta); emirler o sinyalin üstüne konur:

    return giris, cikis, emir(stop=5, kar_al=10, takip=8, limit=1)

Elimizde günün dört fiyatı var (açılış, en yüksek, en düşük, kapanış), gün içindeki sırası yok. Kurallar:
- **Boşluk:** fiyat stop seviyesinin ötesinde açılırsa çıkış seviyeden değil açılıştan olur (kayıp seçilenden büyük). Kâr
  al ve limitli giriş de açılıştan dolar; o zaman fiyat emirdekinden iyidir.
- **Aynı gün iki seviye:** günün en düşüğü stopa, en yükseği kâr al'a değdiyse hangisinin önce olduğu bilinmez: stop önce
  sayılır (kötü olan). `best_case=True` tersini hesaplar; aradaki fark sonucun belirsizliğidir ve ekranda yazılır.
- **Stop** seviyeye değince, **kâr al ve limit** ancak seviye geçilince dolar (tam değip dönen fiyat sırada bekletir).
- **Takip eden stop** düne kadarki en iyi fiyattan ölçülür. Bugünün en iyisi ancak kapanış o mesafe kadar geri gelmişse
  kullanılır: kapanış en yüksekten sonradır, çıkış kesindir.
- **Limitli giriş** sinyal gününün kapanışından (açılışta karar veren stratejide o açılıştan) `limit` kadar uzağa konur,
  `limit_gun` işlem günü bekler. Gün içinde dolduysa o günün kâr al'ı ancak kapanış seviyenin ötesindeyse sayılır.
- Emirle çıkıldıktan ya da limit dolmadan süresi bittikten sonra yeni sinyal beklenir: strateji nakde geçer, yön değiştirir
  ya da giriş koşulu yeniden oluşur (`fresh`).
- Açılışı güvenilmez günde (`sessions.usable_opens`) iyimser fiyat verilmez: stop seviyeden ya da daha kötüyse kapanıştan
  dolar, kâr al ve limit seviyeden daha iyi dolmaz.

Yeni bir getiri hesabı yoktur (G-970'teki yol): sadece emrin çalıştığı günler ek adımlara bölünür ve bilinen motorlar bu
adımlarda çalışır. Hiçbir emir çalışmazsa adımlar günlük kapanışlardır; sonuç eskisiyle aynıdır.
"""

from dataclasses import dataclass, field, replace

import numpy as np
import pandas as pd

from vela.data.fx_close import ROUND_THE_CLOCK, before_break
from vela.engine.market_rules import has_price_limits, locked_days
from vela.engine.risk import VOL_BAND
from vela.engine.sessions import CLOSE_STEP, is_close, usable_opens

DECISIONS = ("close", "next_open", "open", "day")  # kararın zamanı; "day": açılışta girer, gün sonunda çıkar
DECISION_OF = {"acilis": "open", "gun_ici": "day"}  # strateji kodundaki işlem zamanı → karar
STEP = CLOSE_STEP / 3  # açılış 0, limitli giriş 1, gün içi çıkış 2, kapanış 3
SIGNAL, STOP, TAKE, TRAIL, DAY_END, HALT = "sinyal", "zarar kes", "kâr al", "takip eden stop", "gün sonu", "düşüş sınırı"
LIMITS = {"stop": 99, "take": 1000, "trail": 99, "limit": 50}  # en büyük yüzde
NAMES = {"stop": "stop", "take": "kar_al", "trail": "takip", "limit": "limit"}
MIN_PCT = 0.1  # bundan küçük uzaklık kesir olarak yazılmıştır (0.05 = yüzde 5)
MAX_LIMIT_DAYS = 60


@dataclass(frozen=True)
class Orders:
    """Uzaklıklar giriş fiyatının yüzdesidir (limitte sinyal günü kapanışının); sayı ya da günlük seri, None: emir yok."""
    stop: object = None
    take: object = None
    trail: object = None
    limit: object = None
    limit_days: int = 5


def emir(stop=None, kar_al=None, takip=None, limit=None, limit_gun: int = 5) -> Orders:
    """Strateji kodundaki emirler: yüzde (5 = yüzde 5) ya da günlük seri (`200 * g.atr(14) / f.close` = 2 ATR)."""
    if isinstance(limit_gun, bool) or limit_gun != int(limit_gun) or not 1 <= limit_gun <= MAX_LIMIT_DAYS:
        raise ValueError(f"limit_gun 1 ile {MAX_LIMIT_DAYS} arasında bir tam sayı olmalı.")
    return Orders(stop, kar_al, takip, limit, int(limit_gun))


def distances(orders: Orders) -> dict[str, object]:
    """Kullanılan emirler: ad → uzaklık."""
    return {name: getattr(orders, name) for name in LIMITS if getattr(orders, name) is not None}


def prepared_orders(orders: Orders, index: pd.DatetimeIndex, check_units: bool = True) -> Orders:
    """Uzaklıklar günlük seri olarak; kural dışıysa ValueError. Seride 0 ve boş gün (ısınma) NaN'dır: o gün girilmez.
    `check_units=False`: birim denetlenmez (geleceğe bakma denetimi kesilmiş veriyle çalışır, `layers.prepared_legs`)."""
    if not distances(orders):
        raise ValueError("emir(...) boş: stop, kar_al, takip ya da limit yaz.")
    ready = {}
    for name, value in distances(orders).items():
        shown, high = NAMES[name], LIMITS[name]
        if isinstance(value, pd.Series):
            if not value.index.equals(index):
                raise ValueError(f"emir: {shown} serisinin tarihleri fiyatlarla aynı olmalıdır.")
            values = pd.to_numeric(value).to_numpy(dtype=float, na_value=np.nan).copy()
        elif isinstance(value, (int, float, np.integer, np.floating)) and not isinstance(value, bool):
            if not value > 0:
                raise ValueError(f"emir: {shown} 0'dan büyük bir yüzde olmalı.")
            values = np.full(len(index), float(value))
        else:
            raise ValueError(f"emir: {shown} bir sayı ya da pandas serisi olmalıdır.")
        if (values < 0).any() or (values > high).any():
            raise ValueError(f"emir: {shown} en çok yüzde {high} olabilir ve eksi olamaz; fiyat değil yüzde uzaklık yaz.")
        values[values == 0] = np.nan
        known = values[~np.isnan(values)]
        if check_units and len(known) and known.max() < MIN_PCT:
            raise ValueError(f"emir: {shown} yüzde olarak yazılır: yüzde 5 için 0.05 değil 5 yaz.")
        ready[name] = pd.Series(values, index=index)
    return replace(orders, **ready)


def orders_on(orders: Orders, index: pd.DatetimeIndex) -> Orders:
    """Aynı emirler, sadece verilen günler (test dönemi)."""
    return replace(orders, **{name: series.reindex(index) for name, series in distances(orders).items()})


# placed: konan limitli emir; unclear: aynı gün iki seviye, sırası bilinmeyen gün; gaps: stop seviyesinin ötesinde açılışta
# çıkılan işlem; postponed: tavan/taban yüzünden ertelenen işlem
EVENTS = ("placed", "unclear", "gaps", "postponed")


@dataclass
class OrderRun:
    """Emirlerin sonucu. `steps`: adımların yerel fiyatı (`close`), `positions`: adımdan sonraki pozisyon.
    `reasons`, `entries`: işlem sırasıyla çıkış nedeni (açıksa None) ve girişin limitli olup olmadığı."""
    steps: pd.DataFrame
    positions: pd.Series
    reasons: list = field(default_factory=list)
    entries: list = field(default_factory=list)
    entry_days: list = field(default_factory=list)
    exit_days: list = field(default_factory=list)
    sizes: list = field(default_factory=list)
    sides: list = field(default_factory=list)  # 1 alım, -1 açığa satış
    decided: list = field(default_factory=list)  # girişin sinyal günü (limitte emrin konduğu gün)
    entry_prices: list = field(default_factory=list)
    exit_prices: list = field(default_factory=list)  # açık işlemde None
    levels: list = field(default_factory=list)  # girişte kurulan seviyeler: {"stop", "take", "trail"} → fiyat
    limit_log: list = field(default_factory=list)  # (gün, "placed" ya da "cancelled", yön, fiyat, dolarsa seviyeler)
    turns: dict = field(default_factory=dict)  # işlemin sırası → aynı gün ulaşılan ve takip eden stopu kuran en iyi fiyat
    events: dict = field(default_factory=lambda: {name: [] for name in EVENTS})  # olay → adımları
    close_locks: tuple | None = None  # kapanışta tavan/taban kilidi: (alım, satım) yapılamayan günler; kural yoksa None
    bad_opens: float = 0.0  # açılışı güvenilmez günlerin payı

    placed = property(lambda self: len(self.events["placed"]))
    filled = property(lambda self: sum(self.entries))
    unclear = property(lambda self: len(self.events["unclear"]))
    gaps = property(lambda self: len(self.events["gaps"]))
    postponed = property(lambda self: len(self.events["postponed"]))

    def count(self, reason: str) -> int:
        return self.reasons.count(reason)

    def summary(self) -> dict:
        return {"trades": len(self.reasons), "stops": self.count(STOP), "takes": self.count(TAKE),
                "trails": self.count(TRAIL), "placed": self.placed, "filled": self.filled, "unclear": self.unclear,
                "gaps": self.gaps}

    def risk_info(self) -> dict:
        """`risk.apply_trade_rules`'un bilgisi biçiminde: risk özetinin işlem, zarar kes ve boyut satırları."""
        stops = [day for day, reason in zip(self.exit_days, self.reasons) if reason in (STOP, TRAIL)]
        return {"trades": len(self.sizes), "stops": len(stops), "avg_size": float(np.mean(self.sizes)) if self.sizes else None,
                "entry_days": self.entry_days, "stop_days": stops, "entry_sizes": self.sizes}


def add_summaries(rows: list[dict]) -> dict:
    """Sembollerin sayıları toplanır."""
    return {key: sum(row[key] for row in rows) for key in OrderRun(None, None).summary()}


def _column(series: pd.Series | None, index: pd.DatetimeIndex, scale: float = 1.0) -> list | None:
    return None if series is None else (series.reindex(index).to_numpy(dtype=float) * scale).tolist()


def _seen_extremes(prices: pd.DataFrame, history: pd.DataFrame) -> tuple[list[float], list[float]]:
    """(en yüksek, en düşük), emirlerin gün içinde gördüğü. Kurda hafta sonu ve tatilden önceki günün kapanışı sonraki
    açılıştır ve mumun ucu onu kapsar (G-1750): uç kapanışın kendisiyse o fiyat gün içinde görülmemiş olabilir. Orada
    açılıştan ötesi sayılmaz; emir sonraki açılışta, açılış kurallarıyla çalışır."""
    first, high, low, close = (prices[name].astype(float) for name in ("open", "high", "low", "close"))
    if history.attrs.get(ROUND_THE_CLOCK):
        shut = before_break(pd.DatetimeIndex(prices.index))
        high, low = high.mask(shut & (high == close), first), low.mask(shut & (low == close), first)
    return high.tolist(), low.tolist()


def run_orders(prices: pd.DataFrame, signal: pd.Series, orders: Orders, decide: str = "close", *,
               fresh: pd.Series | None = None, risk_pct: float | None = None, vol: pd.Series | None = None,
               limits_of: str | None = None, history: pd.DataFrame | None = None, best_case: bool = False) -> OrderRun:
    """Sinyali emirlerle birlikte gün gün yürütür.

    `prices`: dönemin yerel mumları; `signal`: günlük pozisyon (yalnız yönü kullanılır); `orders`: `prepared_orders`ten.
    `decide`: "close" sinyal günü kapanışında, "next_open" ertesi açılışta işlem; "open" ve "day" kararı ve işlemi o
    günün açılışında ("day" gün sonunda çıkar). `fresh`: giriş koşulunun yeniden oluştuğu günler.
    `risk_pct`: boyut = risk / stop uzaklığı (en çok 1). `vol`: oynaklık hedefinin günlük boyutu (`risk.vol_scale`);
    ikisi birlikteyse küçüğü. `limits_of`: tavan/taban kuralı uygulanacak sembol. `history`: kesilmemiş mumlar.
    """
    if decide not in DECISIONS:
        raise ValueError(f"Bilinmeyen karar zamanı: {decide!r}")
    if not signal.index.equals(prices.index):
        raise ValueError("Sinyal ve fiyatlar aynı tarihlere sahip olmalıdır.")
    index = prices.index
    history = prices if history is None else history
    n = len(index)
    high, low, close = (prices[name].astype(float).tolist() for name in ("high", "low", "close"))
    seen_high, seen_low = _seen_extremes(prices, history)
    good = usable_opens(history).reindex(index)
    usable = good.notna().tolist()
    raw = prices["open"].astype(float)
    opens = raw.where(raw > 0).fillna(prices["close"].astype(float).shift(1)).fillna(prices["close"]).tolist()
    want = np.sign(signal.to_numpy(dtype=float)).tolist()
    renewed = [False] * n if fresh is None else fresh.reindex(index, fill_value=False).astype(bool).tolist()
    stop_d, take_d, trail_d, limit_d = (_column(getattr(orders, name), index, 0.01) for name in LIMITS)
    sizing = _column(vol, index)
    nothing = [False] * n
    locks = {"open": (nothing, nothing), "close": (nothing, nothing)}
    if limits_of is not None and has_price_limits(limits_of):
        locks = {kind: tuple(side.reindex(index, fill_value=False).tolist() for side in locked_days(history, kind))
                 for kind in locks}

    out = OrderRun(steps=None, positions=None, bad_opens=1.0 - float(np.mean(usable)) if n else 0.0,
                   close_locks=tuple(index[np.array(side, dtype=bool)] for side in locks["close"]))
    rows: list[list] = []  # [gün, adım, fiyat, pozisyon]
    side = 0.0  # tutulan yön
    base = scale = 0.0  # girişteki boyut (risk) ve oynaklık boyutu
    entry = stop_level = fixed_level = take_level = peak = 0.0
    trail = None
    blocked = 0.0  # emirle çıkılan yön: yeni sinyale kadar girilmez
    pending = None  # (yön, fiyat, son gün, sinyal günü)
    owed = None  # çalışan ama taban/tavan kilidi yüzünden satılamayan çıkış emrinin nedeni: ilk fırsatta satılır
    left = None  # son çıkış: (gün, adım, yön)
    at_open = decide != "close"

    def mark(event: str, i: int, step: int) -> None:
        out.events[event].append(index[i].normalize() + STEP * step)

    def locked(kind: str, i: int, direction: float) -> bool:
        """O adımda bu yönde işlem (1 alım, -1 satım) tavan/taban yüzünden yapılamıyor mu?"""
        if locks[kind][0 if direction > 0 else 1][i]:
            mark("postponed", i, 0 if kind == "open" else 3)
            return True
        return False

    def held() -> float:
        return side * min(base, scale) if side else 0.0

    def record(i: int, step: int, price: float) -> None:
        if rows and rows[-1][0] == i and rows[-1][1] == step:
            rows[-1][3] = held()
        else:
            rows.append([i, step, price, held()])

    def ready(k: int) -> bool:
        """Girişte gereken bütün uzaklıklar ve boyut biliniyor mu (ısınma bitti mi)?"""
        return all(column is None or column[k] == column[k] for column in (stop_d, take_d, trail_d, sizing))

    def set_levels(price: float, direction: float, k: int) -> dict:
        """`price`tan girilirse konacak seviyeler (G-1450: alarm bunları yazar)."""
        found = {"stop": stop_d and price * (1 - direction * stop_d[k]), "take": take_d and price * (1 + direction * take_d[k]),
                 "trail": trail_d and price * (1 - direction * trail_d[k])}
        return {name: level for name, level in found.items() if level is not None}

    def enter(i: int, step: int, price: float, direction: float, k: int, by_limit: bool) -> None:
        nonlocal side, base, scale, entry, stop_level, fixed_level, take_level, trail, peak
        side, entry, peak = direction, price, price
        trail = trail_d[k] if trail_d else None
        reach = [column[k] for column in (stop_d, trail_d) if column]
        fixed_level = price * (1 - side * stop_d[k]) if stop_d else -side * np.inf
        stop_level = max(fixed_level * side, price * (1 - side * trail) * side) * side if trail else fixed_level
        take_level = price * (1 + side * take_d[k]) if take_d else side * np.inf
        base = min(1.0, risk_pct / 100.0 / min(reach)) if risk_pct is not None and reach else 1.0
        scale = sizing[k] if sizing else 1.0
        out.reasons.append(None)
        out.entries.append(by_limit)
        out.entry_days.append(index[i])
        out.exit_days.append(None)
        out.sizes.append(min(base, scale))
        out.sides.append(direction)
        out.decided.append(index[k])
        out.entry_prices.append(price)
        out.exit_prices.append(None)
        out.levels.append(set_levels(price, direction, k))
        record(i, step, price)

    def leave(i: int, step: int, price: float, reason: str) -> None:
        nonlocal side, blocked, owed, left
        owed, left = None, (i, step, side)
        if reason in (STOP, TAKE, TRAIL):
            blocked = side
        side = 0.0
        out.reasons[-1] = reason
        out.exit_days[-1] = index[i]
        out.exit_prices[-1] = price
        record(i, step, price)

    def resize(i: int, k: int, step: int, kind: str, price: float) -> None:
        """Oynaklık hedefi: boyut `k` gününün oynaklığından yeterince uzaklaştıysa bu adımda güncellenir."""
        nonlocal scale
        if not side or not sizing or sizing[k] != sizing[k] or abs(sizing[k] - scale) < VOL_BAND - 1e-12:
            return
        change = min(base, sizing[k]) - min(base, scale)
        if not change or not locked(kind, i, side * change):
            scale = sizing[k]
            record(i, step, price)

    def stop_reason() -> str:
        return TRAIL if trail and stop_level != fixed_level else STOP

    def decision(i: int, k: int, step: int, kind: str, price: float, tradable: bool) -> bool:
        """`k` gününün sinyaline göre bu adımdaki işlem; girildiyse True."""
        nonlocal blocked, pending
        target = want[k]
        if blocked and (target != blocked or renewed[k]):
            blocked = 0.0
        if side and side != target and tradable and not locked(kind, i, -side):
            leave(i, step, price, SIGNAL)
        if pending and (pending[0] != target or renewed[k]):
            out.limit_log.append((index[i], "cancelled", pending[0], pending[1], {}))
            pending = None
        if left == (i, step, target):
            return False  # ertelenen çıkış bu adımda yapıldı; aynı fiyattan geri alınmaz
        if side or not target or blocked or pending or not ready(k):
            return False
        if limit_d:
            if limit_d[k] == limit_d[k] and tradable:
                reference = price if decide in ("open", "day") else close[k]
                first = i if at_open else i + 1
                pending = (target, reference * (1 - target * limit_d[k]), first + orders.limit_days - 1, k)
                out.limit_log.append((index[i], "placed", target, pending[1], set_levels(pending[1], target, k)))
                mark("placed", i, step)
            return False
        if not tradable or locked(kind, i, target):
            return False
        enter(i, step, price, target, k, False)
        return True

    for i in range(n):
        first, c, ok = opens[i], close[i], usable[i]
        before = side
        inside = False  # bugün gün içinde (limitle) girildi: önceki fiyat hareketi pozisyonun değildi
        watch = True
        if at_open and i:
            k = i - 1 if decide == "next_open" else i
            if decision(i, k, 0, "open", first, ok or decide == "next_open") and not ok:
                watch = False  # açılış fiyatı güvenilmez: o gün içinde ne olduğu bilinmez
        if side and owed:
            if ok and not locked("open", i, -side):
                leave(i, 0, first, owed)
        elif side and side == before and ok:
            through_stop = side * (first - stop_level) <= 0
            if through_stop or side * (first - take_level) > 0:
                if locked("open", i, -side):
                    owed = stop_reason() if through_stop else TAKE
                else:
                    if through_stop:
                        mark("gaps", i, 0)
                    leave(i, 0, first, stop_reason() if through_stop else TAKE)
        if at_open and i and side and side == before:
            resize(i, i - 1 if decide == "next_open" else i, 0, "open", first)
            if abs(held()) < 1:  # kısmi boyut emirsiz motorda açılışta da korunur; aynı hesap
                record(i, 0, first)
        if pending and not side:
            way, price, _, k = pending
            if ok and way * (first - price) <= 0:
                if not locked("open", i, way):
                    enter(i, 0, first, way, k, True)
            elif way * ((seen_low[i] if way > 0 else seen_high[i]) - price) < 0:
                enter(i, 1, price, way, k, True)
                inside = True
            if side:
                pending = None
        if side and watch and not owed:
            worst, best = (seen_low[i], seen_high[i]) if side > 0 else (seen_high[i], seen_low[i])
            stopped = side * (worst - stop_level) <= 0
            maybe = side * (best - take_level) > 0
            sure = maybe and (not inside or side * (c - take_level) > 0)
            unclear = maybe and (stopped or not sure)
            if unclear:
                mark("unclear", i, 2)
            turned = False
            if trail and not inside and side * (best - peak) > 0:
                peak_level = best * (1 - side * trail)
                turned = side * (c - peak_level) <= 0 and side * (peak_level - stop_level) > 0
            if (unclear and best_case) or (sure and not stopped):
                leave(i, 2, take_level, TAKE)
            elif stopped:
                price = stop_level if ok or side * (c - stop_level) >= 0 else c
                leave(i, 2, price, stop_reason())
            elif turned:
                out.turns[len(out.reasons) - 1] = best
                leave(i, 2, peak_level, TRAIL)
        # Kapanış
        if side and owed and not locked("close", i, -side):
            leave(i, 3, c, owed)
        if decide == "day":
            if side and not locked("close", i, -side):
                leave(i, 3, c, DAY_END)
            blocked, pending = 0.0, None  # her gün yeni bir karardır
        if pending and i >= pending[2]:
            blocked, pending = pending[0], None
        entered = decide == "close" and decision(i, i, 3, "close", c, True)
        if side and not entered:
            if not at_open:
                resize(i, i, 3, "close", c)
            if trail:
                reached = c if inside else (high[i] if side > 0 else low[i])
                peak = max(peak * side, reached * side) * side
                stop_level = max(stop_level * side, peak * (1 - side * trail) * side) * side
        record(i, 3, c)

    days = index.normalize()
    where = np.array([row[0] for row in rows], dtype=int)
    stamps = days[where] + STEP * np.array([row[1] for row in rows], dtype=int) if n else days
    stamps = pd.DatetimeIndex(stamps, name=index.name)
    out.steps = pd.DataFrame({"close": [row[2] for row in rows]}, index=stamps, dtype=float)
    out.positions = pd.Series([row[3] for row in rows], index=stamps, dtype=float)
    return out


def fills_by_day(run: OrderRun) -> dict[pd.Timestamp, list[tuple[int, float, float, str]]]:
    """Gün içinde (kapanıştan önce) olan pozisyon değişimleri: gün → [(adım, fiyat, yeni pozisyon, neden)]. Neden girişte
    "limit", çıkışta `reasons`. Kapanıştaki değişim burada yoktur; o günün son pozisyonundan anlaşılır."""
    fills: dict[pd.Timestamp, list] = {}
    before, trade = 0.0, -1
    for at, price, after in zip(run.positions.index, run.steps["close"].tolist(), run.positions.tolist()):
        opened = after != 0 and np.sign(after) != np.sign(before)
        trade += opened
        day = at.normalize()
        if after != before and at - day != CLOSE_STEP:
            reason = "limit" if opened else run.reasons[trade] if after == 0 else ""
            fills.setdefault(day, []).append((round((at - day) / STEP), price, after, reason or ""))
        before = after
    return fills


def held_by_day(positions: pd.Series) -> pd.Series:
    """Günlük pozisyon (rejim tablosu, piyasada kalma): bu kapanıştan sonrakine kadar tutulan; kapanışta yoksa ertesi gün
    içinde girilip çıkılan."""
    days = positions.index.normalize()
    at_close = is_close(positions.index)
    night = positions[at_close]
    night.index = night.index.normalize()
    inside = positions[~at_close]
    inside = inside[inside != 0].groupby(days[~at_close][inside.ne(0).to_numpy()]).first() if len(inside) else inside
    later = inside.reindex(night.index).shift(-1).fillna(0.0) if len(inside) else pd.Series(0.0, index=night.index)
    return night.where(night != 0, later)


def halted_run(run: OrderRun, day: pd.Timestamp) -> OrderRun:
    """Azami düşüş sınırı `day` kapanışında aşıldı: pozisyon o kapanışta kapanır, sonraki işlemler yapılmaz. Kapanış kilitliyse
    (tavan/taban) ilk kilitsiz kapanışta ya da ondan önce kendi emriyle ya da sinyaliyle çıkılır."""
    start = day.normalize() + CLOSE_STEP
    signs = np.sign(run.positions)
    side = signs[signs.index < start].iloc[-1] if (signs.index < start).any() else 0.0
    stuck = set() if run.close_locks is None else set(run.close_locks[1 if side > 0 else 0].normalize())
    events, cut = {name: [at for at in stamps if at < start] for name, stamps in run.events.items()}, None
    for at, sign in signs[signs.index >= start].items():
        if not side or sign != side or (at - at.normalize() == CLOSE_STEP and at.normalize() not in stuck):
            cut = at
            break
        if at - at.normalize() == CLOSE_STEP:
            events["postponed"].append(at)
    if cut is None:  # dönem kilitliyken bitti: pozisyon açık kalır
        return replace(run, events=events)
    positions = run.positions.where(run.positions.index < cut, 0.0)
    signs = np.sign(positions.to_numpy())
    kept = int(np.count_nonzero((signs != 0) & (signs != np.concatenate([[0.0], signs[:-1]]))))
    reasons, exits, prices = run.reasons[:kept], run.exit_days[:kept], run.exit_prices[:kept]
    turns = {number: price for number, price in run.turns.items() if number < kept}
    if kept and (exits[-1] is None or exits[-1].normalize() > cut.normalize()):
        reasons[-1], exits[-1], prices[-1] = HALT, cut.normalize(), float(run.steps.at[cut, "close"])
        turns.pop(kept - 1, None)  # dönüş günü artık işlemin içinde değil
    return replace(run, positions=positions, reasons=reasons, exit_days=exits, entries=run.entries[:kept],
                   entry_days=run.entry_days[:kept], sizes=run.sizes[:kept], events=events, sides=run.sides[:kept],
                   decided=run.decided[:kept], entry_prices=run.entry_prices[:kept], exit_prices=prices, levels=run.levels[:kept], turns=turns,
                   limit_log=[item for item in run.limit_log if item[0] < cut])
