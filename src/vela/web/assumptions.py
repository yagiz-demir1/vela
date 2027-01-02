"""Test varsayımları (G-111): geçmiş veride varsayılan alım satımın nasıl hesaplanacağı.

Gerçek emir gönderilmez; bunlar strateji testinin hesap seçenekleridir (çekirdek: G-056 … G-058).

- `execution`: "close" (sinyal günü kapanışında işlem; eski varsayılan) ya da "next_open" (sinyal kapanışta oluşur,
  işlem ertesi günün açılışında; daha gerçekçi).
- `borrow_bps`: açığa satışta ödünç maliyeti (yıllık, baz puan). Sadece açık pozisyon taşınan günlerde düşülür.
- `currency`: "local" (varlığın kendi para birimi), "USD", "TRY" ya da "EUR" (sonuç o para biriminde ölçülür;
  G-341, Yağız 11.12: TL ve EUR eklendi). Her gün o günün kuruyla çevrilir.
  Strateji kodu her zaman yerel fiyatı görür; para birimi sadece ölçümü değiştirir.
- `cash` (G-122): "none" (boştaki para getiri kazanmaz, Sharpe faiz düşülmeden ölçülür; eski davranış) ya da
  "rate" (boştaki para varlığın para biriminin faizini kazanır; Sharpe ölçüm para biriminin faizine göre ölçülür).
- `costs` (07.12): "fixed" (istekteki `cost_bps` her sembolde; eski davranış) ya da "market" (sembolün piyasasına göre
  komisyon + kayma [+ vergi], `vela.engine.market_rules`) ya da "liquidity" (G-310: "market" gibi, ama hisselerde
  kayma her gün önceki günlerin oynaklığı ve dolar hacminden; az işlem gören hissede yüksek, `liquidity_slippage`).
- `shorts` (07.12): "allow" (her yerde açığa satış; eski davranış) ya da "market" (BIST hisselerinde kısa pozisyon 0).
- `limits` (G-169, 11.12): "none" (tavan/taban yok sayılır; eski davranış) ya da "market" (BIST hisselerinde kapanışı
  tavanda olan günde alım, tabanda olan günde satım yapılamaz; işlem ertesi güne kalır, `market_rules`).
"""

from typing import Callable, Iterable, Literal, NamedTuple

import numpy as np
import pandas as pd
from pydantic import BaseModel, ConfigDict, Field

from vela.data.binance import HINDSIGHT
from vela.data.cash import cash_series
from vela.data.chart_currency import FX_SYMBOLS, price_scale
from vela.data.old_prices import CUTOVER
from vela.data.rates import currency_of
from vela.data.share_counts import split_steps
from vela.data.symbols import VOLATILITY_INDEXES, earns_short_interest, get_symbol, is_delisted
from vela.engine.sessions import TIMING_TEXTS, half_days
from vela.engine.market_rules import (cost_profile, describe_cost, liquidity_slippage, restrict_price_limits,
                                     restrict_shorts, trade_cost_bps, uses_liquidity)


class Assumptions(BaseModel):
    """İstekle gelen test varsayımları; verilmeyen alan eski davranıştır."""
    model_config = ConfigDict(extra="forbid")

    execution: Literal["close", "next_open"] = "close"
    borrow_bps: float = Field(default=0.0, ge=0, le=5000)
    currency: Literal["local", "USD", "TRY", "EUR"] = "local"
    cash: Literal["none", "rate"] = "none"
    costs: Literal["fixed", "market", "liquidity"] = "fixed"
    shorts: Literal["allow", "market"] = "allow"
    limits: Literal["none", "market"] = "none"


class Measure(NamedTuple):
    """Ölçüm serileri: kapanış, `run_backtest` seçenekleri, Sharpe'ın ölçüleceği risksiz getiri (yoksa None), notlar."""
    close: pd.Series
    options: dict
    risk_free: pd.Series | None
    notes: list[str]


# %15'ten küçük bedelsizlerin katı: 1,125 gibi yuvarlak ya da 8/7 gibi küçük sayıların oranı; nakit temettününki nadiren denk gelir
SMALL_BONUS = np.unique([n / d for d in (*range(7, 26), 200) for n in range(d + 1, 2 * d) if 1.02 <= n / d <= 1.15])
EXACT = 1e-5


def traded_close(symbol: str, prices: pd.DataFrame, whole: pd.DataFrame) -> pd.Series:
    """`volume` ile çarpılınca o günün gerçek işlem tutarını veren kapanış (G-2130).

    Hacim yalnız bölünmeye göre düzeltilmiştir, `close` temettüye göre de: sonraki her temettü eski günlerin tutarını küçültür,
    kaymayı büyütürdü. Burada ham kapanış yalnız bölünmelere bölünür. Bölünme, ham/düzeltilmiş oranındaki büyük basamaktır
    (`share_counts.split_steps`) ya da tam `SMALL_BONUS` katındaki küçük basamak.

    `whole`: sembolün bugüne uzanan tablosu. `prices` daha önce bitiyorsa sonraki bölünmeler yalnız buradan bilinir: hacim
    onlara göre de düzeltilmiştir. Aynı günün tutarı, testin dönemi nerede biterse bitsin aynı kalır.

    BIST'in İş Yatırım'dan gelen günlerinde (`CUTOVER` öncesi, borsadan çıkan hissede hepsi) hacim temettüye göre de
    düzeltilmiştir, çarpım zaten sabit ölçektedir: birleşme günündeki kat kullanılır."""
    close = prices["close"].astype(float)
    turkish = symbol.upper().endswith(".IS")
    if "raw_close" not in whole or whole.empty or (turkish and is_delisted(symbol)):
        return close
    ratio = whole["raw_close"].astype(float) / whole["close"].astype(float)
    ratio = ratio.where(np.isfinite(ratio) & (ratio > 0)).ffill().bfill()
    if ratio.isna().any():
        return close
    level = ratio / _later_splits(ratio.to_numpy())
    if turkish and (old := ratio.index < CUTOVER).any():
        level = level.mask(old, 1.0 if old.all() else level[~old].iloc[0])
    return close * level.reindex(level.index.union(close.index)).ffill().bfill().reindex(close.index)


def _later_splits(ratio: np.ndarray) -> np.ndarray:
    """Her günden sonraki bölünmelerin katı; `ratio`: ham / düzeltilmiş kapanış."""
    at, steps = split_steps(ratio, np.ones(len(ratio)), True)
    step = ratio[:-1] / ratio[1:]
    small = np.flatnonzero((np.abs(step[:, None] / SMALL_BONUS - 1) < EXACT).any(axis=1))
    factor = np.ones(len(ratio))
    factor[at] *= steps
    small = np.setdiff1d(small, at)  # sınırdaki kat (1,15) iki listede birden olabilir
    factor[small] *= step[small]
    return np.cumprod(factor[::-1])[::-1]


def liquidity_cost(symbol: str, prices: pd.DataFrame, currency: str,
                   read_daily: Callable[[str], pd.DataFrame] | None) -> "float | pd.Series":
    """Hacme göre maliyet (G-310): hissede ve fonda günlük seri (komisyon + hacme göre kayma [+ vergi]), diğerlerinde sabit.

    `prices`: `close` ve `volume` sütunları; kapanış `currency` cinsinden (dolar hacmi için kur çevrilir).
    Kur okunamazsa ya da hacim yoksa piyasanın sabit değeri (seri değil).
    """
    if not uses_liquidity(symbol) or "volume" not in prices or prices.empty:
        return trade_cost_bps(symbol)
    profile = cost_profile(symbol)
    rate = None
    if currency != "USD":
        if currency not in FX_SYMBOLS or read_daily is None:
            return trade_cost_bps(symbol)
        fx_symbol, inverse = FX_SYMBOLS[currency]
        try:
            fx = read_daily(fx_symbol)["close"].astype(float)
        except Exception:
            return trade_cost_bps(symbol)
        if fx.empty:
            return trade_cost_bps(symbol)
        fx = 1.0 / fx if inverse else fx
        rate = fx.reindex(fx.index.union(prices.index)).ffill().reindex(prices.index)  # o güne kadarki son kur
        if currency == "GBP" and symbol.upper().endswith(".L"):  # Yahoo sterlinli Londra hisselerini peni (GBp) ile verir
            rate = rate / 100.0
    traded = prices["close"]
    if "raw_close" in prices and read_daily is not None:
        try:  # dönemden sonraki bölünmeler ancak bütün tablodan bilinir; okunamazsa düzeltilmiş kapanış (kaymayı büyük gösterir)
            traded = traded_close(symbol, prices, read_daily(symbol))
        except Exception:
            pass
    slip = liquidity_slippage(prices["close"], prices["volume"], rate, float(profile["slippage"]), traded)
    return slip + float(profile["commission"]) + float(profile.get("tax", 0.0))


def effective_cost(symbol: str, cost_bps: float, assumptions: Assumptions, prices: pd.DataFrame | None = None,
                   read_daily: Callable[[str], pd.DataFrame] | None = None) -> "float | pd.Series":
    """Sembolde kullanılan işlem maliyeti: "market"te piyasanın profili, "liquidity"de (G-310) hisselerde günlük
    seri (`prices` yerel fiyatlar, hacim dahil), yoksa istekteki sabit değer."""
    if assumptions.costs == "liquidity" and prices is not None:
        return liquidity_cost(symbol, prices, symbol_currency(symbol), read_daily)
    return trade_cost_bps(symbol) if assumptions.costs in ("market", "liquidity") else float(cost_bps)


def portfolio_cost(symbols, cost_bps: float, assumptions: Assumptions,
                   read_daily: Callable[[str], pd.DataFrame] | None = None,
                   local: dict[str, pd.DataFrame] | None = None) -> float | dict:
    """Portföy hesabının maliyeti: "market"te sembol başına sözlük, yoksa tek sayı (eski hesap).

    "liquidity"de (G-310) hisselerin değeri günlük seridir; `local` sembolün yerel fiyatlarıdır (bütün geçmiş: ilk
    günlerin de oynaklık ve hacim geçmişi olsun; USD ölçümünde de σ yerel fiyattan, sadece hacim dolara çevrilir).
    """
    if assumptions.costs == "fixed":
        return float(cost_bps)
    if assumptions.costs == "liquidity" and local is not None:
        return {symbol: liquidity_cost(symbol, local[symbol], symbol_currency(symbol), read_daily)
                for symbol in symbols}
    return {symbol: trade_cost_bps(symbol) for symbol in symbols}


def shown_cost(cost: "float | pd.Series") -> float:
    """Sonuçta ve geçmişte görünen tek değer: günlük seride dönemin ortalaması."""
    return round(float(cost.mean()), 2) if isinstance(cost, pd.Series) else float(cost)


def cost_note(symbols, assumptions: Assumptions, costs: dict | None = None) -> str | None:
    """Piyasaya göre maliyetin açıklaması (notlar): tek sembolde ayrıntılı, çok sembolde aralık.

    "liquidity"de `costs` (sembol → değer) verilirse hacme göre kaymanın dönem ortalaması yazılır.
    """
    if assumptions.costs == "fixed":
        return None
    symbols = list(symbols)
    if assumptions.costs == "liquidity":
        values = {symbol: (costs or {}).get(symbol, trade_cost_bps(symbol)) for symbol in symbols}
        if len(symbols) == 1:
            symbol = symbols[0]
            value = values[symbol]
            if not isinstance(value, pd.Series):
                return f"İşlem maliyeti piyasaya göre: {describe_cost(symbol)}; hacme göre kayma sadece hisselerde."
            return (f"İşlem maliyeti piyasaya ve hacme göre: {cost_profile(symbol)['label']}, ortalama "
                    f"{value.mean():.0f} bps (en az {value.min():.0f}, en çok {value.max():.0f}); az işlem gören "
                    "günlerde kayma yüksek.")
        means = sorted(shown_cost(value) for value in values.values())
        dear = sum(1 for symbol, value in values.items() if shown_cost(value) > trade_cost_bps(symbol) + 0.5)
        return (f"İşlem maliyeti piyasaya ve hacme göre: sembol başına ortalama {means[0]:.0f}–{means[-1]:.0f} bps; "
                f"{dear} sembolde düşük hacim yüzünden kayma piyasa değerinin üstünde.")
    costs = sorted({trade_cost_bps(symbol) for symbol in symbols})
    span = f"{costs[0]:g}" if len(costs) == 1 else f"{costs[0]:g}–{costs[-1]:g}"
    return f"İşlem maliyeti piyasaya göre (komisyon + kayma): sembol başına {span} bps."


def allowed_positions(positions: pd.Series, symbol: str, assumptions: Assumptions) -> tuple[pd.Series, str | None]:
    """"market"te açığa satışın kapalı olduğu piyasada kısa pozisyonlar 0'a çekilir (not döner)."""
    if assumptions.shorts != "market":
        return positions, None
    return restrict_shorts(positions, symbol)


def limited_positions(positions: pd.Series, prices: pd.DataFrame, symbol: str, assumptions: Assumptions, *,
                      portfolio: bool = False, locks: dict | None = None) -> tuple[pd.Series, str | None]:
    """"market"te tavan/taban kilitli günlerdeki alım ya da satım ertesi güne kalır (not döner; G-169).

    `prices`: sembolün yerel fiyatları (USD'ye çevrilmeden; sınır yerel fiyatın günlük değişimine göredir).
    `portfolio`: portföy hesabı "ertesi gün açılışı"nda pozisyonu bir gün geciktirip kapanıştan doldurur; kilit de
    ertesi günün kapanışına bakar.
    `locks`: aynı `prices` ile art arda çağrılar aynı sözlüğü verirse kilitli günler bir kez hesaplanır (G-1290).
    """
    if assumptions.limits != "market":
        return positions, None
    execution = assumptions.execution
    if portfolio and execution == "next_open":
        execution = "next_close"
    return restrict_price_limits(positions, prices, symbol, execution, locks)


def symbol_currency(symbol: str) -> str:
    try:
        return str(get_symbol(symbol)["currency"])
    except KeyError:
        return currency_of(symbol)


def price_unit(symbol: str) -> str:
    """Yerel fiyatın yazıldığı birim: para birimi; Londra hisselerinde peni (GBp)."""
    try:
        return "GBp" if price_scale(get_symbol(symbol)) != 1 else symbol_currency(symbol)
    except KeyError:
        return symbol_currency(symbol)


def usd_per_unit(symbol: str, index: pd.DatetimeIndex, read_daily: Callable[[str], pd.DataFrame]) -> pd.Series | None:
    """Verilen günlerde sembolün 1 birim parasının USD değeri; para birimi zaten USD ise None.

    Kur, o güne kadarki son kapanışla hizalanır (ileri doldurma: geleceğe bakmaz). Kur verisi yoksa ya da ilk
    günleri kapsamıyorsa ValueError.
    """
    return currency_usd_value(symbol_currency(symbol), index, read_daily, symbol)


def measure_per_unit(symbol: str, index: pd.DatetimeIndex, target: str,
                     read_daily: Callable[[str], pd.DataFrame]) -> pd.Series | None:
    """G-341: sembolün 1 birim parasının `target` karşılığı (her gün o günün kuru, USD üzerinden); aynıysa None."""
    if target == symbol_currency(symbol):
        return None
    local = usd_per_unit(symbol, index, read_daily)
    target_usd = currency_usd_value(target, index, read_daily, symbol)
    if target_usd is None:
        return local
    return (1.0 if local is None else local) / target_usd


def currency_usd_value(currency: str, index: pd.DatetimeIndex, read_daily: Callable[[str], pd.DataFrame],
                       symbol: str) -> pd.Series | None:
    """1 birim `currency`nin USD değeri (o güne kadarki son kur); USD ise None. Kur yoksa ValueError."""
    if currency == "USD":
        return None
    if currency not in FX_SYMBOLS:
        raise ValueError(f"{symbol}: {currency} için USD kuru tanımlı değil.")
    fx_symbol, inverse = FX_SYMBOLS[currency]
    try:
        fx = read_daily(fx_symbol)
    except Exception:
        fx = pd.DataFrame()
    if fx.empty:
        raise ValueError(f"{symbol}: {currency} çevrimi için kur verisi ({fx_symbol}) yüklenemedi.")
    rate = fx["close"].astype(float)
    rate = 1.0 / rate if inverse else rate
    aligned = rate.reindex(rate.index.union(index)).ffill().reindex(index)
    if aligned.isna().any():
        first = rate.index[0].date().isoformat()
        raise ValueError(f"{symbol}: kur verisi ({fx_symbol}) {first} tarihinde başlıyor; daha eski günler çevrilemez.")
    return aligned


def usd_window(prices: pd.DataFrame, symbol: str, assumptions: Assumptions,
               read_daily: Callable[[str], pd.DataFrame]) -> tuple[pd.DataFrame, str | None]:
    """Çevrilen ölçümde fiyatları gereken kurların ilk gününden başlatır (gerçek veri 06.12: BIST 2000, USDTRY 2005).

    Adı eski (ilk hâli sadece USD içindi; G-341'den beri TRY ve EUR ölçümü de). Dönem kısaldıysa (fiyatlar, not) döner;
    kısalmadıysa not None. Sembol çevrimde kullanılan kurun kendisiyse (ör. USD ölçümünde USDTRY=X) ValueError:
    çevrilince sabit 1 olur. Kur hiç yoksa fiyatlar aynen döner (hatayı `measured` verir).
    """
    target = measure_currency(symbol, assumptions)
    local = symbol_currency(symbol)
    if target == local or prices.empty:
        return prices, None
    needed = [FX_SYMBOLS[c][0] for c in (local, target) if c != "USD" and c in FX_SYMBOLS]
    # Sabit 1 olan tek durum: kur çifti tam yerel para ile ölçüm parası arasında (ör. USDTRY=X USD'de, EURUSD=X EUR'da,
    # çapraz kurda EURJPY=X EUR'da).
    # Üçüncü parada (USDTRY=X EUR'da) çevrilen seri öbür kur gibi oynar; anlamlıdır (inceleme 11.12).
    if ("USD" in (local, target) and symbol in needed) or symbol == f"{target}{local}=X":
        raise ValueError(f"{symbol} kurunun kendisi; {target} bazında ölçülünce sabit 1 olur (anlamsız). "
                         "Para birimi olarak 'yerel'i seçin.")
    starts = []
    for fx_symbol in needed:
        try:
            fx = read_daily(fx_symbol)
        except Exception:
            return prices, None
        if fx.empty:
            return prices, None
        starts.append((fx.index[0], fx_symbol))
    if not starts:
        return prices, None
    first, fx_symbol = max(starts)
    if prices.index[0] >= first:
        return prices, None
    trimmed = prices[prices.index >= first]
    if trimmed.empty:
        raise ValueError(f"{symbol}: kur verisi ({fx_symbol}) {first.date().isoformat()} tarihinde başlıyor; "
                         f"bu tarihten sonra fiyat yok, {target}'ye çevrilemez.")
    trimmed.attrs = {**prices.attrs, "kur_sembolu": fx_symbol}  # dönemi kısaltan kur (toplu test notu)
    note = (f"{target} ölçümü {first.date().isoformat()} tarihinde başladı: kur verisi ({fx_symbol}) o gün başlıyor, "
            f"önceki {len(prices) - len(trimmed)} gün çevrilemez.")
    return trimmed, note


def native_currency(symbols, currency: str) -> bool:
    """Bütün semboller kendi parasında mı ölçülüyor (kur çevrimi yok)?"""
    return currency == "local" or all(symbol_currency(symbol) == currency for symbol in symbols)


def measure_currency(symbol: str, assumptions: Assumptions) -> str:
    """Sonucun ölçüldüğü para birimi: seçilen para (USD, TRY, EUR) ya da "local"de varlığın parası."""
    return symbol_currency(symbol) if assumptions.currency == "local" else assumptions.currency


def measured(prices: pd.DataFrame, symbol: str, assumptions: Assumptions,
             read_daily: Callable[[str], pd.DataFrame]) -> Measure:
    """Ölçüm serileri (`Measure`): kapanış, `run_backtest` seçenekleri, risksiz getiri, notlar.

    `prices` yerel para birimindedir (strateji bunu görür). Dönen kapanış ve açılış ölçüm para birimindedir.
    `cash="rate"` ise seçeneklere `cash_returns` (boştaki nakdin günlük getirisi) ve çevrildiyse `fx` (kur) eklenir ve `risk_free` dolar.
    """
    notes: list[str] = []
    close, open_prices = prices["close"], prices["open"]
    bad_close = ~(close > 0)
    if bad_close.any():  # ör. CL=F 20.04.2020 (-37,63 $): günlük getiri tanımsız, sonuçlar anlamsız olurdu
        first = close.index[bad_close.to_numpy()][0]
        raise ValueError(f"{int(bad_close.sum())} günde kapanış fiyatı sıfır ya da negatif "
                         f"(ilki {first.date().isoformat()}); getiri hesaplanamaz. Daha sonraki bir dönemi deneyin.")
    if assumptions.execution == "next_open":
        # Gerçek veride açılış ara sıra boş ya da 0 gelir (özellikle eski BIST verisi): önceki kapanış kullanılır.
        bad_open = ~(open_prices > 0)
        if bad_open.any():
            open_prices = open_prices.where(~bad_open).fillna(close.shift(1)).fillna(close)
            notes.append(f"{int(bad_open.sum())} günde açılış fiyatı yoktu; önceki kapanış kullanıldı.")
    rate = None
    target = measure_currency(symbol, assumptions)
    if assumptions.currency != "local":
        rate = measure_per_unit(symbol, prices.index, target, read_daily)
        if rate is None:
            notes.append(f"Varlık zaten {target} ile fiyatlanıyor; çevrim yapılmadı.")
        else:
            close, open_prices = close * rate, open_prices * rate
            notes.append(f"Sonuçlar {target} bazında ({symbol_currency(symbol)} → {target}); sinyaller yerel fiyattan "
                         "hesaplandı.")
    options = {"execution": assumptions.execution, "borrow_bps": assumptions.borrow_bps}
    if assumptions.execution == "next_open":
        options["open_prices"] = open_prices
    risk_free = None
    if assumptions.cash == "rate":
        cash = cash_series(prices.index, symbol_currency(symbol), target, usd_per_unit=rate)
        options["cash_returns"], risk_free = cash["idle"], cash["risk_free"]
        options["short_interest"] = earns_short_interest(symbol)  # G-1038
        if rate is not None:
            options["fx"] = rate  # G-2279: açığa satışın teminatı da boştaki nakit gibi varlığın parasında durur
        notes += cash["notes"]
    return Measure(close, options, risk_free, notes)


TOTAL_RETURN_INDEXES = {"^GDAXI", "^MDAXI", "^SDAXI", "^TECDAX", "^BVSP", "OSEBX.OL", "^NZ50"}  # temettüyü içeren endeksler; öbürleri sadece fiyat


def short_interest_notes(positions: dict[str, pd.Series], assumptions: Assumptions) -> list[str]:
    """G-1038: açığa satışı vadeliyle yapılmış sayılan sembol varsa sonucun notları (faiz kapalıysa yok)."""
    if assumptions.cash != "rate":
        return []
    shorted = [symbol for symbol, series in positions.items() if earns_short_interest(symbol) and (series < 0).any()]
    if not shorted:
        return []
    notes = ["Endeks ve emtiada açığa satış vadeliyle yapılmış sayıldı: teminat ve satış tutarı da faiz kazandı."]
    if any(get_symbol(symbol)["asset_class"] == "endeks" and symbol not in TOTAL_RETURN_INDEXES for symbol in shorted):
        notes.append("Fiyat endeksinde temettü hesapta yok: açığa satış yılda yaklaşık temettü oranı kadar olduğundan iyi görünür.")
    return notes


def symbol_notes(symbols: Iterable[str], fx_note: bool = True) -> list[str]:
    """G-1572: sembolün kendisinden gelen, sonucu okurken bilinmesi gereken sınırlar. `fx_note=False`: vadeli testte kurun
    faizi kendi notunda yazar (`layered_measure`)."""
    symbols = list(symbols)
    notes = []
    fx = [symbol for symbol in symbols if fx_note and symbol.endswith("=X")]
    if fx:
        notes.append(f"Döviz: tutulan paranın faizi hesapta yok; {', '.join(fx[:3])} testinde yüksek faizli parayı almak "
                     "olduğundan kötü, satmak iyi görünür.")
    if gauges := [symbol for symbol in symbols if symbol in VOLATILITY_INDEXES]:
        notes.append(f"{', '.join(gauges)} bir oynaklık ölçüsüdür, alınıp satılamaz: bu getiri gerçekte elde edilemez "
                     "(vadelisi ve fonu, ör. VIXY, çok farklı davranır). Göstergede kullanılabilir.")
    if chosen := [symbol for symbol in symbols if symbol in HINDSIGHT]:
        notes.append(f"{', '.join(chosen)} bugün büyük olduğu bilinen paralardan seçildi; geçmiş al-tut getirisi bu yüzden "
                     "olduğundan parlak görünür.")
    return notes


def cost_free_note(free: float, paid: float) -> str:
    """G-970: sık işlem yapan stratejide maliyetin payı görünsün: maliyetsiz ve maliyetli toplam getiri."""
    def text(value: float) -> str:  # yıllarca bileşik büyüyen getiri yüzdeyle okunmaz: "×19"
        return f"%{100 * value:.0f}" if value < 10 else f"×{1 + value:.0f}"

    return f"İşlem maliyeti olmasaydı toplam getiri {text(free)} olurdu; maliyetle {text(paid)}."


class HalfDays(NamedTuple):
    """G-970: açılışla işlem yapan stratejinin yarım günlük adımları (`vela.engine.sessions.half_days`)."""
    measured: pd.DataFrame  # adım fiyatları ölçüm para biriminde
    local: pd.DataFrame  # adım fiyatları yerel para biriminde (işlem listesi grafikteki fiyatları gösterir)
    positions: pd.Series
    note: str | None  # tavan/taban yüzünden ertelenen işlemler
    skipped: float  # açılışı kullanılamayan günlerin payı


def half_day_steps(prices: pd.DataFrame, close: pd.Series, signal: pd.Series, symbol: str, timing: str,
                   assumptions: Assumptions, history: pd.DataFrame) -> HalfDays:
    """`prices`: dönemin yerel mumları, `history`: sembolün kesilmemiş yerel mumları, `close`: ölçülen kapanış. Adımlar o
    günün çevrim oranıyla çarpılır (gün içi kur değişimi ölçülmez)."""
    seen: dict = {}  # adımlar kurulurken süzgeçten geçen açılışlar (G-1298): pay için süzgeç yeniden çalışmaz
    local, positions, postponed = half_days(prices, signal, timing,
                                            symbol if assumptions.limits == "market" else None, history, seen)
    rate = np.repeat((close / prices["close"]).to_numpy(dtype=float), 2)
    note = (f"{symbol}: tavan/taban kuralı: {postponed} işlem kilitli açılışta ya da kapanışta yapılamadı; bir sonraki "
            "fırsata kaldı.") if postponed else None
    skipped = float(seen["opens"].isna().mean())
    return HalfDays(local.mul(rate, axis=0), local, positions, note, skipped)


def timing_notes(timing: str, assumptions: Assumptions, skipped: dict[str, float]) -> list[str]:
    """G-970: işlem zamanı koddan geldiğinde sonuçla birlikte gösterilen notlar. `skipped`: sembol → açılışı
    kullanılamayan günlerin payı."""
    notes = [f"İşlem zamanı koddan: {TIMING_TEXTS[timing]}. Açılış ve kapanış fiyatından işlem yapıldığı varsayıldı; "
             "gerçekte açılıştaki fiyat farkı daha büyük olabilir."]
    if assumptions.execution == "next_open":
        notes.append("Varsayımlardaki işlem zamanı (ertesi gün açılışı) bu stratejide kullanılmadı.")
    poor = {symbol: share for symbol, share in skipped.items() if share > 0.01}
    if poor:
        worst = max(poor, key=poor.get)
        notes.append(f"Açılış fiyatı eksik ya da kopya olan günlerde işlem yapılmadı: {len(poor)} sembol; en çok {worst} "
                     f"(günlerin yüzde {100 * poor[worst]:.0f} kadarı).")
    return notes
