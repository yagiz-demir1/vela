"""Endekse göre göreli güç (11.12, Yağız, G-231).

Mansfield göreli gücü: 100 · (oran / oranın `window` mumluk ortalaması − 1), oran = hisse kapanışı / endeks kapanışı.
0'ın üstü: hisse son dönemde endeksten iyi gidiyor. `window` 0 ise ortalama alınmaz: ham oran × 100 çizilir.
Endeks sayı koduyla seçilir (parametreler sadece sayı).

Göstergeye sadece mumlar gelir; endeksin mumları `use_loader` ile verilen okuyucudan alınır (grafik isteği verir).
Okuyucu yoksa ya da endeks okunamazsa değerler boştur. Sembol ve zaman dilimi mumların `attrs`'ından okunur.

Geleceğe bakmama: her mumda o mumdan önce bilinen endeks değeri kullanılır. Endeks hisseyle aynı saat diliminde işlem
görüyorsa aynı günün kapanışı, başka bir piyasadaysa (ör. BIST hissesi ve S&P 500) bir önceki günün kapanışı (S&P aynı
gün BIST kapandıktan sonra kapanır). Haftalık ve aylık mumda da kural günle işler (G-1530): mumun son gününe kadar bilinen
son günlük kapanış alınır; eskiden bir hafta (ay) öncesinin kapanışı yazıyordu.
"""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar

import numpy as np
import pandas as pd

from vela.data.fx_close import is_rate
from vela.data.market_close import FALLBACK_CLOSE, MARKET_CLOSE
from vela.data.symbols import get_symbol
from vela.indicators import coverage
from vela.indicators.periods import INTRADAY, PERIOD_RULES

# Kod → (endeks sembolü, ekranda adı). 0: sembolün kendi piyasasının endeksi.
INDEXES = {
    0: (None, "Kendi piyasası"),
    1: ("XU100.IS", "BIST 100"),
    2: ("^GSPC", "S&P 500"),
    3: ("^NDX", "NASDAQ-100"),
    4: ("^GDAXI", "DAX"),
    5: ("^FTSE", "FTSE 100"),
    6: ("^N225", "Nikkei 225"),
}
MARKET_INDEX = {"BIST": "XU100.IS", "NYSE": "^GSPC", "NASDAQ": "^NDX", "XETRA": "^GDAXI", "LSE": "^FTSE",
                "TSE": "^N225"}
DEFAULT_INDEX = "^GSPC"

Loader = Callable[[str, str], pd.DataFrame]
_LOADER: ContextVar[Loader | None] = ContextVar("vela_relative_loader", default=None)


@contextmanager
def use_loader(loader: Loader) -> Iterator[None]:
    """Bu blok içinde endeks mumları `loader(sembol, zaman_dilimi)` ile okunur."""
    token = _LOADER.set(loader)
    try:
        yield
    finally:
        _LOADER.reset(token)


def _info(symbol: str) -> dict:
    try:
        return get_symbol(symbol)
    except KeyError:
        return {}


def index_for(symbol: str | None, code: int) -> str | None:
    """Kullanılacak endeks sembolü; kod 0 ise sembolün piyasasından (bilinmiyorsa S&P 500)."""
    if code != int(code) or int(code) not in INDEXES:
        raise ValueError(f"endeks 0 ile {max(INDEXES)} arasında bir tam sayı olmalıdır.")
    ticker = INDEXES[int(code)][0]
    if ticker is not None:
        return ticker
    if not symbol:
        return None
    return MARKET_INDEX.get(_info(symbol).get("exchange"), DEFAULT_INDEX)


def _empty(prices: pd.DataFrame) -> pd.Series:
    return pd.Series(np.nan, index=prices.index, dtype=float)


LATER = "sonrasi_var"  # G-1773: `attrs`: testin son gününde kesilen kapanışların daha yeni günü de okundu
FILL_LIMIT = 5  # endekste olmayan en çok 5 mum önceki değerle doldurulur (tatil); daha eski endeks verisi kullanılmaz


def aligned_index_close(prices: pd.DataFrame, code: int = 0, strict: bool = False) -> pd.Series:
    """Her mumda o mumda bilinen endeks kapanışı (yukarıdaki kurallarla); okunamazsa boş seri.

    strict (G-601): okuyucu verilmiş ama endeks okunamıyorsa ValueError (taramada o sembolün satır hatası olur;
    sessizce "hiçbiri sağlamıyor" denmez). Okuyucu hiç yoksa yine boş seri. Strateji testinin okuyucusu hep strict'tir
    (G-1071, `companions.StrictLoader`)."""
    symbol = prices.attrs.get("symbol")
    ticker = index_for(symbol, code)
    if ticker is None:
        return _empty(prices)
    if getattr(_LOADER.get(), "strict", False) and ticker == symbol and not prices.empty:
        raise ValueError(f"{INDEXES[int(code)][1] if code else ticker} kendisiyle karşılaştırılıyor, fark hep 0 olur; "
                         "endeks parametresinden başka bir endeks seç.")
    name = next((title for index, title in INDEXES.values() if index == ticker), ticker)
    aligned = aligned_close(prices, ticker, name, strict)
    return aligned.where(aligned > 0)


def aligned_close(prices: pd.DataFrame, ticker: str, name: str, strict: bool = False, daily: bool = False,
                  late: bool = False) -> pd.Series:
    """Her mumda o mumda bilinen `ticker` kapanışı; okunamazsa boş seri (strict: ValueError, yukarıdaki kural).

    `daily`: gün içi mumlarda da serinin günlük kapanışı okunur (bir önceki gün). VIX ve tahvil günde birkaç saat işlem
    görür; saatlik mumlarıyla başka saatlerde açık olan piyasada değerlerin çoğu boş kalırdı.

    `late` (G-1692): serinin günlük değeri aynı şehirdeki borsa kapandıktan sonra belli olur (vadeli altın ve bakır, dolar
    endeksi 17.00'de, New York borsası 16.00'da); hep bir önceki günün değeri okunur."""
    loader = _LOADER.get()
    if loader is None or prices.empty:
        return _empty(prices)
    strict = strict or getattr(loader, "strict", False)
    timeframe = prices.attrs.get("timeframe", "1d")
    by_day, period = daily and timeframe in INTRADAY, timeframe in PERIOD_RULES
    try:
        bench = loader(ticker, "1d" if by_day or period else timeframe)
    except Exception as exc:  # endeks indirilemedi: gösterge boş kalır, grafik bozulmaz
        if strict:
            raise ValueError(f"Endeks verisi okunamadı: {ticker}") from exc
        return _empty(prices)
    if bench is None or bench.empty or "close" not in bench:
        if strict:
            raise ValueError(f"Endeks verisi okunamadı: {ticker}")
        return _empty(prices)
    known = bench["close"].astype(float).dropna().sort_index()
    known = known[~known.index.duplicated(keep="last")]
    fresh = getattr(loader, "fresh", False)
    if by_day:
        return on_days(prices, next_day(known), name)
    same_day = not late and same_zone(prices.attrs.get("symbol"), ticker, timeframe)
    if period:
        if fresh:
            need_finished_period(prices, known, ticker, same_day, getattr(loader, "own_bars", False), bench.attrs.get(LATER, False))
        return on_bars(prices, known if same_day else next_day(known), name)
    if same_day:
        return on_bars(prices, known, name, last_day=ticker if fresh else None)
    if timeframe != "1d":
        return on_bars(prices, known.shift(1).dropna(), name)  # başka piyasa, gün içi: aynı mumun kapanışı henüz bilinmiyor
    if fresh:
        need_previous_day(prices, known, ticker)
    return on_bars(prices, next_day(known), name)


def next_day(known: pd.Series) -> pd.Series:
    """Günlük değerler ertesi günden itibaren bilinir."""
    return known.set_axis(pd.DatetimeIndex(known.index) + pd.Timedelta(days=1))


def _naive(index: pd.Index) -> pd.DatetimeIndex:
    index = pd.DatetimeIndex(index)
    return index.tz_localize(None) if index.tz is not None else index


def bar_days(prices: pd.DataFrame) -> pd.DatetimeIndex:
    """Her mumun günü (saat dilimsiz)."""
    return _naive(prices.index).normalize()


def need_previous_day(prices: pd.DataFrame, known: pd.Series, name: str) -> None:
    """Takip kaydı ve alarm: bir önceki işlem gününün değeri gelmiş olmalı, yoksa ValueError (daha eski değerle karar
    verilip kaydedilmesin). Hafta sonu işlem gören sembolde hafta içi son gün aranır."""
    bars = bar_days(prices)
    wanted = bars[-1] - pd.offsets.BDay(1)
    if len(bars) > 1:
        wanted = min(wanted, bars[-2])
    if known.empty or _naive(known.index)[-1] < wanted:
        raise ValueError(f"{name} için {wanted:%d.%m.%Y} kapanışı henüz gelmedi.")


def need_finished_period(prices: pd.DataFrame, known: pd.Series, name: str, same_day: bool, own_bars: bool = False,
                         later: bool = False) -> None:
    """Takip kaydı, haftalık ve aylık mum (G-1530): son biten dönemin okunan son günü gelmiş olmalı, yoksa ValueError.
    Mumların tarihi dönemin son takvim günüdür; içinde bulunulan dönemin (son mum) değeri bitmeden kullanılmaz.
    `own_bars` (G-1773): testin kendi mumları haftalık; son mum da bitmiştir. `later`: serinin bu mumdan sonraki günü de
    gelmiş; aradaki eksik gün o piyasanın tatilidir, beklenmez."""
    bars = bar_days(prices)
    if len(bars) < 2:
        return
    last = bars[-1] if own_bars and not later else bars[-2]
    wanted = pd.offsets.BDay().rollback(last) if same_day else last - pd.offsets.BDay(1)
    if known.empty or _naive(known.index)[-1] < wanted:
        raise ValueError(f"{name} için {wanted:%d.%m.%Y} kapanışı henüz gelmedi.")


def on_days(prices: pd.DataFrame, known: pd.Series, name: str) -> pd.Series:
    """Günlük değerleri gün içi mumlara yazar; doldurma sınırı mumla değil günle sayılır."""
    days = bar_days(prices)
    known = known.set_axis(_naive(known.index).normalize())
    daily = on_bars(pd.DataFrame(index=days.unique()), known, name)
    return pd.Series(daily.reindex(days).to_numpy(), index=prices.index)


def same_zone(symbol: str | None, ticker: str, timeframe: str = "1d") -> bool:
    """İkisi aynı saat diliminde mi işlem görüyor ve `ticker` daha geç kapanmıyor mu (aynı günün kapanışı kullanılabilir)?
    Kur gece yarısı kapanır (G-1596): Londra hissesiyle aynı günü paylaşmaz. STOXX endeksi 17.30'da, DAX 17.35'te biter (G-2125);
    gün içinde aynı saatin mumları birlikte biter."""
    if symbol and is_rate(symbol) != is_rate(ticker):
        return False
    zone = _info(symbol).get("timezone") if symbol else None
    if zone is None or zone != _info(ticker).get("timezone"):
        return False
    return timeframe in INTRADAY or _close_hour(ticker) <= _close_hour(symbol)


def _close_hour(symbol: str) -> str:
    return MARKET_CLOSE.get(_info(symbol).get("exchange"), FALLBACK_CLOSE)[1]


def on_bars(prices: pd.DataFrame, known: pd.Series, name: str, last_day: str | None = None) -> pd.Series:
    """Tarihli değerleri mumlara yazar: her mum en son bilinen değeri alır, FILL_LIMIT mumdan eskiyse boştur.

    `last_day`: verilirse fiyatın son günü `known`'da da olmalıdır, yoksa bu adla ValueError (takip kaydı)."""
    stock_index, bench_index = pd.DatetimeIndex(prices.index), pd.DatetimeIndex(known.index)
    if (stock_index.tz is None) != (bench_index.tz is None):  # biri saat dilimli, biri değil: ikisini de yerel tarih yap
        stock_index = stock_index.tz_localize(None) if stock_index.tz is not None else stock_index
        bench_index = bench_index.tz_localize(None) if bench_index.tz is not None else bench_index
    known = pd.Series(known.to_numpy(), index=bench_index)
    known = known[~known.index.duplicated(keep="last")]
    if last_day is not None and (known.empty or known.index[-1] < stock_index[-1]):
        raise ValueError(f"{last_day} için {stock_index[-1]:%d.%m.%Y} kapanışı henüz gelmedi.")
    # Her mumda en son bilinen değer; veri FILL_LIMIT mumdan eskiyse boş (indirme yarım kalmışsa).
    together = known.reindex(known.index.union(stock_index))
    last_seen = pd.Series(np.where(together.notna(), np.arange(len(together)), np.nan), index=together.index).ffill()
    position = pd.Series(np.arange(len(together)), index=together.index)
    filled = together.ffill().where(position - last_seen <= FILL_LIMIT)
    aligned = filled.reindex(stock_index)
    if len(known) and known.index[0] > stock_index[0]:  # G-1161
        coverage.record(name, aligned, known.index[0])
    return pd.Series(aligned.to_numpy(), index=prices.index)


def relative_strength(prices: pd.DataFrame, code: int = 0, window: int = 50) -> pd.Series:
    """Mansfield göreli gücü (%); `window` 0 ise ham oran × 100. Endeks okunamazsa boş seri."""
    if window < 0:
        raise ValueError("window değeri 0'dan küçük olamaz.")
    aligned = aligned_index_close(prices, code)
    ratio = prices["close"].to_numpy(dtype=float) / aligned.to_numpy()
    ratio = pd.Series(ratio, index=prices.index)
    if window == 0:
        return 100 * ratio
    return 100 * (ratio / ratio.rolling(window).mean() - 1)


def return_gap(prices: pd.DataFrame, code: int = 0, window: int = 50) -> pd.Series:
    """G-601: son `window` mumdaki hisse getirisi − endeks getirisi (yüzde puan). Eksi: hisse endeksin gerisinde."""
    if window < 1:
        raise ValueError("window değeri 1'den küçük olamaz.")
    bench = aligned_index_close(prices, code, strict=True)
    close = prices["close"].astype(float)
    return 100 * (close / close.shift(window) - 1) - 100 * (bench / bench.shift(window) - 1)


def _returns(prices: pd.DataFrame, code: int, window: int) -> tuple[pd.Series, pd.Series]:
    if window < 2:
        raise ValueError("window değeri 2'den küçük olamaz.")
    bench = aligned_index_close(prices, code, strict=True)
    return prices["close"].astype(float).pct_change(fill_method=None), bench.pct_change(fill_method=None)


def beta(prices: pd.DataFrame, code: int = 0, window: int = 120) -> pd.Series:
    """G-1502: son `window` mumda endeks %1 oynayınca hisse ortalama yüzde kaç oynadı (kovaryans / endeksin varyansı)."""
    own, bench = _returns(prices, code, window)
    spread = bench.where(own.notna()).rolling(window).var()
    return own.rolling(window).cov(bench) / spread.where(spread > 1e-14)


def correlation(prices: pd.DataFrame, code: int = 0, window: int = 60) -> pd.Series:
    """G-1502: hissenin ve endeksin günlük (mumluk) getirilerinin korelasyonu, −1…1."""
    own, bench = _returns(prices, code, window)
    both = own.notna() & bench.notna()
    flat = (own.where(both).rolling(window).var() <= 1e-14) | (bench.where(both).rolling(window).var() <= 1e-14)
    return own.rolling(window).corr(bench).where(~flat).clip(-1, 1)
