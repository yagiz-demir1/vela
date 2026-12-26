"""Atölye testinin mum boyu (G-1710, G-1711): koşullar haftalık ya da 1, 2, 4 saatlik mumlarda hesaplanır, ölçü günlük kalır.

- Haftalık: kod haftalık mumlarda çalışır; karar haftanın son işlem gününün kapanışında verilir ve sonraki haftanın
  son gününe kadar geçerlidir. Pozisyon günlere yazılır: maliyet, faiz, üyelik, al-tut ve şans testi günlük testinkidir.
- Saatlik (yalnız kripto, yalnız geliştirme dönemi): karar mumun kapanışında, işlem sonraki mumun açılışında. Motor
  her mumun açılışında ve gün sonunda adım atar; ölçüler gün sonu (UTC) sermayesinden (G-1472 ile aynı kural).

`weekly_runner` ve `hourly_runner` kodu çalıştıran işlevi sarar (`run_strategy_code_many` biçimi). Bu mumlarda ölçülemeyen
şey sessizce yok sayılmaz, nedeniyle reddedilir.
"""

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


def notes(timeframe: str | None) -> list[str]:
    """Raporun mum notu; günlükte yok."""
    if timeframe == WEEKLY:
        return [WEEKLY_NOTE]
    return [HOURLY_NOTE.format(name=NAMES[timeframe])] if timeframe in HOURLY else []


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


def _refuse(result: dict) -> None:
    reason = None
    if result.get("timing", "kapanis") != "kapanis":
        reason = f'zaman="{result["timing"]}" yalnız günlük mumda kullanılabilir; kodda zaman=... kısmını sil.'
    elif result.get("legs"):
        reason = "Katmanlı strateji (spot, vadeli, opsiyon) yalnız günlük mumda ölçülür."
    elif result.get("orders"):
        reason = "emir(...) yalnız günlük mumda ölçülür; günlük mum seç ya da çıkışı koşulla yaz."
    if reason:
        raise ValueError(reason)


def weekly_bars(prices: pd.DataFrame) -> pd.DataFrame:
    """Haftalık mumlar; tarih haftanın son işlem günü. Sonda yarım kalan hafta atılır: kararı hafta bitmeden verilmiş olurdu."""
    bars = resample_prices(prices, WEEKLY).dropna(subset=["close"])
    if len(bars) > 1:
        usual = bars.index[:-1].dayofweek.to_series().mode().iloc[-1]  # haftanın olağan son günü (cuma; kriptoda pazar)
        if bars.index[-1].dayofweek < usual:
            bars = bars.iloc[:-1]
    bars.attrs = {**prices.attrs, BAR_SIZE: WEEKLY}
    return bars


def weekly_runner(run: Callable) -> Callable:
    """Kodu haftalık mumlarda çalıştırır; pozisyonlar günlük mumlara yazılmış döner."""
    def runner(code: str, frames: dict[str, pd.DataFrame]) -> dict:
        result = run(code, {symbol: weekly_bars(frame) for symbol, frame in frames.items()})
        _refuse(result)
        positions = {symbol: held.reindex(frames[symbol].index).ffill().fillna(0.0)
                     for symbol, held in result["positions"].items()}
        return {**result, "positions": positions}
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
