"""Gün içi, gecelik ve açılış stratejileri (G-970): günün iki yarısında ayrı pozisyon.

Strateji kodu işlem zamanını kendisi söyler (`@strateji(..., zaman="gun_ici")`, `TIMINGS`):
- "kapanis" (varsayılan): eski davranış; bu modül kullanılmaz.
- "gun_ici": koşul sağlanan gün açılışta girer, aynı günün kapanışında çıkar.
- "gecelik": koşul sağlanan gün kapanışta girer, ertesi işlem gününün açılışında çıkar.
- "acilis": giriş ve çıkış koşulu açılışta değerlendirilir, işlem o açılışta yapılır; arada pozisyon taşınır.

Yeni bir hesap motoru yoktur: her gün iki adıma bölünür (açılış, kapanış) ve bilinen motorlar (`run_backtest`,
`run_portfolio`) bu adımlarda "kapanışta işlem" kuralıyla çalışır. Adım i'nin pozisyonu bir sonraki adımın fiyat
hareketini kazanır: açılıştaki pozisyon gün içini, kapanıştaki pozisyon geceyi.

Açılış fiyatı güvenilmezse işlem yapılmaz (`usable_opens`). Gerçek veride ölçüldü (22.12): Yahoo'nun BIST verisinde
2000–2005 ve 2010–2013'te günlerin %60–96'sında "açılış" o günün KAPANIŞININ kopyası. Bu günlerde "açılış düşükse al"
kuralı kapanışı önceden bilmiş olur ve sonuç sahte çıkar. FTSE 100 endeksinde açılışların %95'i dünkü kapanışın kopyası.
"""

from dataclasses import replace

import numpy as np
import pandas as pd

from vela.data.fx_close import ROUND_THE_CLOCK
from vela.engine.market_rules import has_price_limits, locked_days
from vela.engine.mixed_cash import MixedCash
from vela.metrics.year import CALENDAR_YEAR, days_per_year

CLOSE_ONLY = ("kapanis",)
TIMINGS = ("kapanis", "gun_ici", "gecelik", "acilis")
OPEN_DECISION = ("gun_ici", "acilis")  # karar açılışta: kod o günün en yüksek, en düşük, kapanış ve hacmini göremez
TIMING_TEXTS = {"gun_ici": "açılışta al, aynı gün kapanışta sat", "gecelik": "kapanışta al, ertesi gün açılışta sat",
                "acilis": "karar ve işlem günün açılışında"}
CLOSE_STEP = pd.Timedelta(hours=12)  # açılış adımı günün 00:00'ı, kapanış adımı 12:00'si (sadece sıra için)
# Bir çeyrekte günlerin bu payından fazlasında açılış kapanışın ya da dünkü kapanışın aynısıysa o çeyreğin açılışları
# kopya sayılır. Sağlam yıllarda pay en çok ~%25 (eski BIST'in büyük fiyat adımları), kopya dönemlerde %60 ve üstü.
COPIED_SHARE = 0.4
MIN_QUARTER_DAYS = 10


def unknown_timing(timing: str) -> str:
    return f'zaman şunlardan biri olmalı: {", ".join(TIMINGS)}; "{timing}" yazılmış.'


def _round_the_clock(prices: pd.DataFrame) -> bool:
    """Piyasa iki gün arasında kapanmıyor mu: açılışın dünkü kapanışla aynı olması kopya değil, gerçektir. Kripto her gün
    işlem görür (G-1471); kurda kapanış sonraki açılıştan okunur (G-1596), okuyan `ROUND_THE_CLOCK` ile işaretler."""
    return bool(prices.attrs.get(ROUND_THE_CLOCK)) or days_per_year(prices.index) == CALENDAR_YEAR


def usable_opens(prices: pd.DataFrame) -> pd.Series:
    """Açılış fiyatı; eksik (≤ 0, boş) ya da kopya olduğu anlaşılan çeyreklerde NaN.

    Pay, o çeyrekte fiyatı oynayan günler üzerindendir; sadece kapanışı olan veri (dört fiyat aynı, dünden farklı) de
    kopya sayılır. Çeyreğin tamamı gerekir: `prices` kesilmemiş geçmiş olmalıdır. Bu bir veri kalitesi süzgecidir: çeyreğin tamamına bakar ama
    fiyatın yönü hakkında bilgi taşımaz.
    """
    fast = _clean_opens(prices)
    if fast is not None:
        return fast
    opens = prices["open"].astype(float)
    close = prices["close"].astype(float)
    opens = opens.where(opens > 0)
    moved = (prices["high"].astype(float) > prices["low"].astype(float)) | (close != close.shift(1))

    def same(other: pd.Series) -> pd.Series:
        return ((opens / other - 1.0).abs() < 1e-6).where(moved)

    quarter = prices.index.year * 4 + prices.index.quarter
    copied = pd.Series(False, index=prices.index)
    # Bütün gün açık piyasada açılış dünkü kapanıştır (`_round_the_clock`); Binance'te günlerin %35-59'u böyledir.
    suspects = [same(close)] + ([] if _round_the_clock(prices) else [same(close.shift(1))])
    for match in suspects:
        groups = match.astype(float).groupby(quarter)
        copied |= (groups.transform("mean") > COPIED_SHARE) & (groups.transform("count") >= MIN_QUARTER_DAYS)
    return opens.where(~copied)


def _clean_opens(prices: pd.DataFrame) -> pd.Series | None:
    """Aynı süzgeç, gruplama ve seri adımı olmadan (G-1298; 25 yıllık veride 3 ms yerine 0,3 ms). Kısa yolun kuralına
    uymayan mumlarda `None`: `usable_opens`'ın adımları çalışır. Kural: dört fiyat sütunu düz float64, tarih dizininde boş
    gün yok ve çeyrekler geri gitmiyor (aynı çeyreğin günleri yan yana)."""
    if type(prices) is not pd.DataFrame:
        return None
    index = prices.index
    columns = [prices.get(name) for name in ("open", "high", "low", "close")]
    if not (type(index) is pd.DatetimeIndex and len(index) and not index.hasnans
            and all(isinstance(column, pd.Series) and column.dtype == np.float64 for column in columns)):
        return None
    # Çeyrek numarası: 1970'ten beri geçen ay // 3, günün kendi saat dilimindeki tarihinden (`yıl * 4 + çeyrek` ile aynı
    # gruplar; tarih alanlarını tek tek çıkarmaktan üç kat hızlı).
    months = (index if index.tz is None else index.tz_localize(None)).to_numpy().astype("datetime64[M]")
    quarter = months.astype(np.int64) // 3
    if (quarter[1:] < quarter[:-1]).any():
        return None  # çeyrekler karışık sırada: gruplama gerekir
    starts = np.flatnonzero(np.concatenate([[True], quarter[1:] != quarter[:-1]]))  # her çeyreğin ilk günü
    opens, high, low, close = (column.to_numpy() for column in columns)
    with np.errstate(all="ignore"):  # pandas'ın seri işlemleri gibi uyarı vermez
        opens = np.where(opens > 0, opens, np.nan)
        previous = np.concatenate([[np.nan], close[:-1]])
        moved = (high > low) | (close != previous)
        days = np.add.reduceat(moved.astype(np.int64), starts)  # çeyrekte fiyatı oynayan gün sayısı
        copied = np.zeros(len(starts), dtype=bool)
        for other in (close,) if _round_the_clock(prices) else (close, previous):
            same = (np.abs(opens / other - 1.0) < 1e-6) & moved
            copied |= (np.add.reduceat(same.astype(np.int64), starts) / days > COPIED_SHARE) & (days >= MIN_QUARTER_DAYS)
    lengths = np.diff(np.append(starts, len(quarter)))
    return pd.Series(np.where(np.repeat(copied, lengths), np.nan, opens), index=index, name=columns[0].name)


def _targets(signal: np.ndarray, opens_ok: np.ndarray, timing: str) -> tuple[np.ndarray, np.ndarray]:
    """Sinyalden her günün (açılıştan sonraki, kapanıştan sonraki) hedef pozisyonu."""
    zero = np.zeros(len(signal))
    if timing == "gun_ici":
        return signal, zero
    if timing == "gecelik":  # çıkılacak açılışın fiyatı yoksa hiç girilmez
        exit_ok = np.append(opens_ok[1:], True)
        return zero, np.where(opens_ok & exit_ok, signal, 0.0)
    return signal, signal


def half_days(prices: pd.DataFrame, signal: pd.Series, timing: str, limits_of: str | None = None,
              history: pd.DataFrame | None = None, seen: dict | None = None) -> tuple[pd.DataFrame, pd.Series, int]:
    """Günleri iki adıma böler: (adımların fiyatı `close` sütununda, adımların pozisyonu, ertelenen işlem sayısı).

    `signal`: sinyalin günlük pozisyonu (-1, 0, 1; `PythonStrategy.positions`), `prices` ile aynı tarihlerde.
    `history`: `prices` seçilen döneme kesilmişse sembolün bütün geçmişi; açılışların güvenilirliği ve tavan/taban ondan
    anlaşılır (yarım çeyrek ve ilk gün yanlış sonuç vermesin). Verilmezse `prices`.
    `limits_of`: verilirse o sembolün tavan/taban kuralı (G-169) uygulanır: kilitli açılışta ya da kapanışta işlem olmaz,
    bir sonraki adımda ("acilis"te ertesi açılışta) hedefe yeniden gidilir. Fiyatı güvenilmez açılışta da işlem olmaz; o adımda önceki kapanış yazar ve
    taşınan pozisyon günün hareketini kapanışta alır. İlk günün açılışında pozisyon yoktur (sermaye ilk kapanışta başlar).
    `seen` (G-1298): verilen sözlüğe kullanılan açılışlar yazılır (`"opens"`: `prices` günlerinde, güvenilmez açılış boş);
    açılışı kullanılamayan günlerin payını ölçen çağıran (`web.assumptions.half_day_steps`) süzgeci yeniden çalıştırmaz.
    """
    if timing not in TIMINGS or timing in CLOSE_ONLY:
        raise ValueError(f"Bilinmeyen işlem zamanı: {timing!r}")
    if not signal.index.equals(prices.index):
        raise ValueError("Sinyal ve fiyatlar aynı tarihlere sahip olmalıdır.")
    close = prices["close"].astype(float)
    history = prices if history is None else history
    opens = usable_opens(history).reindex(prices.index)
    if seen is not None:
        seen["opens"] = opens
    ok = opens.notna().to_numpy()
    target_open, target_close = _targets(signal.to_numpy(dtype=float), ok, timing)
    n = len(prices)
    wanted = np.column_stack([target_open, target_close]).ravel()
    # "acilis" yalnız açılışta işlem yapar: açılışta yapılamayan işlem ertesi günün açılışına kalır.
    blocked_up = np.column_stack([~ok, np.full(n, timing == "acilis")]).ravel()
    if n:
        blocked_up[0] = True
    blocked_down = blocked_up.copy()
    locked = np.zeros(2 * n, dtype=bool)
    if limits_of is not None and has_price_limits(limits_of):
        locks = [[side.reindex(prices.index, fill_value=False).to_numpy() for side in locked_days(history, kind)]
                 for kind in ("open", "close")]
        up = np.column_stack([side[0] for side in locks]).ravel()
        down = np.column_stack([side[1] for side in locks]).ravel()
        locked = up | down
        blocked_up, blocked_down = blocked_up | up, blocked_down | down
    held, postponed = _reachable(wanted, blocked_up, blocked_down, locked)

    open_price = opens.fillna(close.shift(1)).fillna(close)
    # Günler çoğunlukla zaten gece yarısındadır: yuvarlama 25 yıllık veride 0,3 ms sürer, gerekmiyorsa yapılmaz (G-1298).
    days = prices.index if getattr(prices.index, "is_normalized", False) else prices.index.normalize()
    index = pd.DatetimeIndex(np.column_stack([days, days + CLOSE_STEP]).ravel(), name=prices.index.name)
    steps = pd.DataFrame({"close": np.column_stack([open_price, close]).ravel()}, index=index)
    return steps, pd.Series(held, index=index), postponed


def next_open_steps(close: pd.Series, opens: pd.Series, positions: pd.Series) -> tuple[pd.DataFrame, pd.Series]:
    """Kapanışta oluşan pozisyonun ertesi günün açılışında işlem gördüğü yarım günlük adımlar: (fiyat `close` sütununda, pozisyon).
    `opens`: motorun açılışları (`web.assumptions.measured`, eksiği yok)."""
    days = close.index.normalize()
    index = pd.DatetimeIndex(np.column_stack([days, days + CLOSE_STEP]).ravel(), name=close.index.name)
    steps = pd.DataFrame({"close": np.column_stack([opens, close]).ravel()}, index=index)
    return steps, pd.Series(np.repeat(positions.shift(1).fillna(0.0).to_numpy(dtype=float), 2), index=index)


def _reachable(wanted: np.ndarray, blocked_up: np.ndarray, blocked_down: np.ndarray,
               locked: np.ndarray) -> tuple[np.ndarray, int]:
    """Engelli adımda alım (artış) ya da satım (azalış) yapılmaz, önceki pozisyon kalır. `locked`: sayılan engeller."""
    if not (blocked_up | blocked_down).any():
        return wanted, 0
    if wanted.dtype == np.float64 and not ((blocked_up != blocked_down).any() or locked.any() or np.isnan(wanted).any()):
        return _carried(wanted, blocked_up), 0
    return _stepwise(wanted, blocked_up, blocked_down, locked)


def _carried(wanted: np.ndarray, blocked: np.ndarray) -> np.ndarray:
    """`_stepwise`'ın pozisyonları, döngüsüz (G-1298): engel iki yönde aynıyken engelli adımda önceki pozisyon kalır.

    Engelli adımın hedefi tutulan pozisyona eşitse döngü hedefin kendisini yazar (0.0 ile -0.0 böyle ayrışır). Bu yüzden
    önce tutulan pozisyonun değeri, sonra her adımda hangi adımın hedefinin yazılı olduğu bulunur."""
    steps = np.arange(len(wanted))
    free = np.maximum.accumulate(np.where(blocked, -1, steps))  # son engelsiz adım; yoksa -1
    value = np.where(free >= 0, wanted[free], 0.0)
    written = np.maximum.accumulate(np.where(blocked & (wanted != value), -1, steps))
    return np.where(written >= 0, wanted[written], 0.0)


def _stepwise(wanted: np.ndarray, blocked_up: np.ndarray, blocked_down: np.ndarray,
              locked: np.ndarray) -> tuple[np.ndarray, int]:
    """Adım adım: yönüne göre değişen engeller (tavan/taban kilidi), sayılan kilitler ve boş hedefler için."""
    out, current, postponed = wanted.tolist(), 0.0, 0
    for i, (target, up, down, lock) in enumerate(zip(out, blocked_up.tolist(), blocked_down.tolist(), locked.tolist())):
        if (target > current and up) or (target < current and down):
            postponed += lock
        else:
            current = target
        out[i] = current
    return np.array(out), postponed


def is_close(index: pd.DatetimeIndex) -> np.ndarray:
    """Adım dizininde kapanış adımları."""
    return index == index.normalize() + CLOSE_STEP


def daily_result(steps: pd.DataFrame) -> pd.DataFrame:
    """Adım adım motor sonucundan (`returns`, `equity`) günlük sonuç: her günün kapanışındaki sermaye."""
    equity = steps["equity"][is_close(steps.index)]
    equity.index = equity.index.normalize()
    return pd.DataFrame({"returns": equity.pct_change().fillna(0.0), "equity": equity})


def spread_cash(cash_returns, index: pd.DatetimeIndex):
    """Günlük nakit faizi geceye yazılır (günün ilk adımı): gece boşta duran para faizin tamamını kazanır, gün içi 0."""
    if cash_returns is None:
        return None
    days = index.normalize()
    later = days.duplicated()
    if isinstance(cash_returns, MixedCash):
        table = cash_returns.on(days).table.set_axis(index)
        table[later] = 0.0
        return replace(cash_returns, table=table)
    daily = cash_returns.reindex(days).fillna(0.0).to_numpy(dtype=float)
    return pd.Series(np.where(later, 0.0, daily), index=index, name=cash_returns.name)


def day_trades(trades: pd.DataFrame, days: pd.DatetimeIndex) -> pd.DataFrame:
    """Adımlardaki işlem listesi (`trade_list`) → tarihler gün, süre işlem günü (aynı gün çıkan işlem 0)."""
    out = trades.copy()
    for key in ("giris_tarihi", "cikis_tarihi"):
        out[key] = pd.to_datetime(out[key]).dt.normalize()
    last = out["cikis_tarihi"].fillna(days[-1])
    out["gun"] = days.get_indexer(last) - days.get_indexer(out["giris_tarihi"])
    return out


def held_days(positions: pd.Series) -> pd.Series:
    """Günlük pozisyon (piyasa rejimi tablosu için): bu kapanıştan sonrakine kadar tutulan (gece, yoksa ertesi gün içi)."""
    values = positions.to_numpy(dtype=float)
    days = positions.index[::2].normalize()
    night, day = values[1::2], np.append(values[2::2], 0.0)
    return pd.Series(np.where(night != 0, night, day), index=days)
