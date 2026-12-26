"""Atölye testinin mum boyu (G-1710, G-1711): koşullar haftalık ya da 1, 2, 4 saatlik mumlarda hesaplanır, ölçü günlük kalır.

- Haftalık: kod haftalık mumlarda çalışır; karar haftanın son işlem gününün kapanışında verilir ve sonraki haftanın
  son gününe kadar geçerlidir. Pozisyon günlere yazılır: maliyet, faiz, üyelik, al-tut ve şans testi günlük testinkidir.
- Saatlik (yalnız kripto, yalnız geliştirme dönemi): karar mumun kapanışında, işlem sonraki mumun açılışında. Motor
  her mumun açılışında ve gün sonunda adım atar; ölçüler gün sonu (UTC) sermayesinden (G-1472 ile aynı kural).

- Kayıtlı stratejinin mumu kodun başındaki yorum satırındadır (`# Mum: 1w`, G-1770): nerede çalışırsa çalışsın kendi
  mumunu kullanır. İstekte mum seçildiyse seçim geçerlidir. Bölüm o mumu ölçemiyorsa reddeder, günlüğe dönmez.

`weekly_runner` ve `hourly_runner` kodu çalıştıran işlevi sarar (`run_strategy_code_many` biçimi). Bu mumlarda ölçülemeyen
şey sessizce yok sayılmaz, nedeniyle reddedilir.
"""

import re
from typing import Callable

import numpy as np
import pandas as pd

from vela.data.store import resample_prices
from vela.engine.sessions import CLOSE_STEP
from vela.indicators.external_series import external_names_in
from vela.indicators.timeframe import BAR_SIZE

DAILY, WEEKLY = "1d", "1w"
HOURLY = ("1h", "2h", "4h")
TIMEFRAMES = (*HOURLY, DAILY, WEEKLY)
NAMES = {"1h": "1 saatlik", "2h": "2 saatlik", "4h": "4 saatlik", DAILY: "günlük", WEEKLY: "haftalık"}
UNITS = {**dict.fromkeys(HOURLY, "saat"), DAILY: "gün", WEEKLY: "hafta"}
HOURLY_TIMEOUT = (60.0, 10.0, 300.0)  # saniye: taban, sembol başına, en çok (takılan kod atölyeyi uzun süre kilitlemesin)
WEEKLY_NOTE = "Haftalık mum: karar haftanın son işlem gününün kapanışında verilir; ölçüler günlük sermayeden."
HOURLY_NOTE = ("{name} mum: karar mumun kapanışında, işlem sonraki mumun açılışında. Ölçüler gün sonu (UTC) sermayesinden; "
               "gün içindeki en derin düşüş görünmez.")


KNOWN_WEEKS = 8  # bundan kısa geçmişte haftanın son günü takvimden okunur
TRACKING_NOTE = ("Haftalık mum: pozisyon haftanın son işlem gününün kapanışında değişir; tatille kısalan haftada bir sonraki işlem "
                 "gününde.")
HOURLY_REFUSED = ('Bu strateji {name} mumla çalışıyor; burada yalnız günlük ve haftalık mum var. Aynı mumla "Geriye dönük test"te '
                  "ya da grafiğin altındaki testte dene.")
_BAR_LINE = re.compile(r"# Mum: (1h|2h|4h|1d|1w)\s*")


def bar_of(code: str) -> str | None:
    """Kodun başındaki yorum satırlarında yazan mum (`# Mum: 1w`); yoksa None. Sayfada `js/bar-line.js` yazar."""
    for line in code.splitlines():
        if not line.startswith("#"):
            return None
        if match := _BAR_LINE.fullmatch(line):
            return match[1]
    return None


def chosen(timeframe: str | None, code: str) -> str:
    """Testin mumu: istekteki seçim, yoksa kodun kendi mumu, o da yoksa günlük."""
    return timeframe or bar_of(code) or DAILY


def daily_or_weekly(timeframe: str | None, code: str) -> str:
    """`chosen`, saatlik mumu ölçemeyen bölümler için; saatlikse ValueError."""
    bar = chosen(timeframe, code)
    if bar in HOURLY:
        raise ValueError(HOURLY_REFUSED.format(name=NAMES[bar]))
    return bar


def notes(timeframe: str | None) -> list[str]:
    """Raporun mum notu; günlükte yok."""
    if timeframe == WEEKLY:
        return [WEEKLY_NOTE]
    return [HOURLY_NOTE.format(name=NAMES[timeframe])] if timeframe in HOURLY else []


def tracking_notes(code: str) -> list[str]:
    """Kâğıt takibin mum notu; günlükte yok."""
    return [TRACKING_NOTE] if bar_of(code) == WEEKLY else []


def for_model(timeframe: str | None) -> list[str]:
    """Yapay zekâya verilen istemde mum boyu satırı; günlükte yok."""
    if timeframe in (None, DAILY):
        return []
    name = NAMES[timeframe]
    lines = [f'- Mumlar: kod {name} mumlarda çalışır. Bu istemde "günlük" ya da "gün" geçen yerde {name} mum anla; '
             "gösterge uzunlukları bu mumların sayısıdır."]
    if timeframe in HOURLY:
        lines.append("- Faiz, makro, endeks ve sektör göstergeleri kullanılamaz.")
    return lines


def refusal(timing: str, layered: bool, ordered: bool) -> str | None:
    """Günlük olmayan mumda ölçülemeyen stratejinin nedeni; ölçülebiliyorsa None."""
    if timing != "kapanis":
        return f'zaman="{timing}" yalnız günlük mumda kullanılabilir; kodda zaman=... kısmını sil.'
    if layered:
        return "Katmanlı strateji (spot, vadeli, opsiyon) yalnız günlük mumda ölçülür."
    if ordered:
        return "emir(...) yalnız günlük mumda ölçülür; günlük mum seç ya da çıkışı koşulla yaz."
    return None


def _refuse(result: dict) -> None:
    if reason := refusal(result.get("timing", "kapanis"), result.get("legs") is not None, result.get("orders") is not None):
        raise ValueError(reason)


def _usual_last_day(weeks: pd.DatetimeIndex, days: pd.DatetimeIndex) -> int:
    """Haftanın olağan son günü (cuma; kriptoda pazar). Yeni sembolün ilk haftası tatille kısaldıysa ona uyulmaz."""
    if len(weeks) > KNOWN_WEEKS:
        return int(weeks[:-1].dayofweek.to_series().mode().iloc[-1])
    return 6 if (days.dayofweek == 6).any() else 4


def weekly_bars(prices: pd.DataFrame) -> pd.DataFrame:
    """Haftalık mumlar; tarih haftanın son işlem günü. Sonda yarım kalan hafta atılır: kararı hafta bitmeden verilmiş olurdu."""
    bars = resample_prices(prices, WEEKLY).dropna(subset=["close"])
    if len(bars) > 1 and bars.index[-1].dayofweek < _usual_last_day(bars.index, prices.index):
        bars = bars.iloc[:-1]
    bars.attrs = {**prices.attrs, BAR_SIZE: WEEKLY}
    return bars


def _known_days(weeks: pd.DatetimeIndex, days: pd.DatetimeIndex) -> pd.DatetimeIndex:
    """Haftanın bittiği verinin kendisinden ne zaman belli olur: tatille kısalan hafta ancak sonraki işlem gününde
    (`weekly_bars` o hafta sondayken onu yarım sayar). Takip ve alarm kararı o gün görür, o güne yazar."""
    usual = _usual_last_day(weeks, days)
    later = days.searchsorted(weeks, side="right")
    return pd.DatetimeIndex([days[after] if week.dayofweek < usual and after < len(days) else week
                             for week, after in zip(weeks, later)])


def on_days(values: pd.Series, days: pd.DatetimeIndex, live: bool = False) -> pd.Series:
    """Haftalık kararı günlere yazar; sonraki karara kadar geçerlidir. `live`: `_known_days`."""
    if live and len(values):
        values = values.set_axis(_known_days(values.index, days))
        values = values[~values.index.duplicated(keep="last")]
    return values.reindex(days).ffill().fillna(0.0)


def _renewed(fresh: pd.Series, days: pd.DatetimeIndex) -> pd.Series:
    """Giriş koşulunun yenilendiği günler: yalnız haftanın karar günü."""
    return fresh.reindex(days, fill_value=False)


def weekly_runner(run: Callable, live: bool = False) -> Callable:
    """Kodu haftalık mumlarda çalıştırır; pozisyonlar günlük mumlara yazılmış döner. `live`: takip kaydı."""
    def runner(code: str, frames: dict[str, pd.DataFrame], **options) -> dict:
        result = run(code, {symbol: weekly_bars(frame) for symbol, frame in frames.items()}, **options)
        _refuse(result)
        days = {symbol: frame.index for symbol, frame in frames.items()}
        return {**result, "positions": {symbol: on_days(held, days[symbol], live) for symbol, held in result["positions"].items()},
                "fresh": {symbol: _renewed(fresh, days[symbol]) for symbol, fresh in (result.get("fresh") or {}).items()}}
    return runner


def batch_runner(run: Callable, timeframe: str) -> Callable:
    """Kodun mumuna göre çalıştırıcı: haftalıkta `weekly_runner`, günlükte `run`."""
    return weekly_runner(run) if timeframe == WEEKLY else run


def tag(key: str, timeframe: str) -> dict[str, str]:
    """Kayda yazılan mum; günlükte boş."""
    return {} if timeframe == DAILY else {key: timeframe}


def weekly_single(run: Callable, live: bool = False) -> Callable:
    """`weekly_runner`, tek sembolün çalıştırıcısı için (`run_strategy_code` biçimi). `live`: alarm."""
    def runner(code: str, prices: pd.DataFrame, **options) -> dict:
        result = run(code, weekly_bars(prices), **options)
        _refuse(result)
        fresh = result.get("fresh")
        return {**result, "positions": on_days(result["positions"], prices.index, live),
                "fresh": None if fresh is None else _renewed(fresh, prices.index)}
    return runner


def tracking_runner(run: Callable) -> Callable:
    """Takibin çalıştırıcısı: strateji kendi mumunda çalışır (`bar_of`)."""
    def runner(code: str, frames: dict[str, pd.DataFrame]) -> dict:
        return (weekly_runner(run, live=True) if daily_or_weekly(None, code) == WEEKLY else run)(code, frames)
    return runner


def day_candles(hours: pd.DataFrame) -> pd.DataFrame:
    """Saatlik mumlardan UTC günleri."""
    return hours.groupby(hours.index.normalize()).agg(
        {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"})


def refuse_hourly_code(code: str) -> None:
    if used := external_names_in(code):
        raise ValueError(f"{', '.join(used)} saatlik mumda kullanılamaz: günde bir değeri var ve günün ilk saatinde henüz "
                         "bilinmiyor; test geleceğe bakardı.")


def hourly_runner(run: Callable, hours: dict[str, pd.DataFrame], timeframe: str) -> Callable:
    """Kodu saatlik mumlarda çalıştırır. Sonuçta `hours`: {sembol: (mumlar, kararlar)}; `positions` gün sonundaki karar.

    `hours`: bütün saatler; kod yalnız kendisine verilen günlerin (geliştirme dönemi) saatlerini görür."""
    def runner(code: str, frames: dict[str, pd.DataFrame]) -> dict:
        refuse_hourly_code(code)
        seen = {symbol: hours[symbol][hours[symbol].index.normalize().isin(frame.index)] for symbol, frame in frames.items()}
        base, each, most = HOURLY_TIMEOUT
        result = run(code, seen, timeout=min(base + each * len(seen), most))
        _refuse(result)
        decided = {symbol: held.astype(float) for symbol, held in result["positions"].items()}
        return {**result, "hours": {symbol: (seen[symbol], held) for symbol, held in decided.items()},
                "positions": {symbol: held.groupby(held.index.normalize()).last().reindex(frames[symbol].index).ffill().fillna(0.0)
                              for symbol, held in decided.items()}}
    return runner


def hour_steps(bars: pd.DataFrame, decided: pd.Series, days: pd.DatetimeIndex) -> tuple[pd.DataFrame, pd.Series, pd.Series]:
    """(adımların fiyatı `close` sütununda, adımlarda tutulan pozisyon, mumda pozisyon var mı).

    Adımlar her mumun açılışı ve gün sonu kapanışıdır; mumun kararı sonraki mumun açılışında uygulanır. Zaman damgası
    yalnız sıra içindir: günün saatleri 00:00–12:00 arasına sıkıştırılır, gün sonu `CLOSE_STEP`'tedir (`sessions.is_close`).
    İlk gün ölçünün başlangıcıdır (sermaye gün sonunda 1): ilk karar o günün son mumunda verilir, önceki pozisyon sayılmaz.
    """
    inside = bars.index.normalize().isin(days)
    bars, decided = bars[inside], decided[inside]
    day = bars.index.normalize()
    last = np.append(day[1:] != day[:-1], True)
    wanted = decided.to_numpy(dtype=float).copy()
    wanted[(day == day[0]) & ~last] = 0.0
    held = np.append(0.0, wanted[:-1])
    opens = pd.Series(bars["open"].to_numpy(dtype=float), index=day + (bars.index - day) / 2)
    ends = pd.Series(bars["close"].to_numpy(dtype=float)[last], index=day[last] + CLOSE_STEP)
    price = pd.concat([opens, ends]).sort_index()
    positions = pd.concat([pd.Series(held, index=opens.index), pd.Series(held[last], index=ends.index)]).sort_index()
    return price.to_frame("close"), positions, pd.Series(held != 0, index=bars.index)
