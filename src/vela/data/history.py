"""Günlük fiyat geçmişinin başlangıcı (G-1033).

Semboller 2000'den indirilir. DAX, NASDAQ-100, S&P 500, FTSE 100 ve Nikkei 225 daha eskiden başlar: Yahoo'da gerçek günlük kapanışları var ve
şans testinin gücü uzun geçmişle artar (200 denemede yaklaşık %25 → %47; ölçüm 23.12.2026). DAX'ın ilk yıllarında gün içi
fiyat yoktur (açılış = yüksek = düşük = kapanış); açılışla işlem yapan strateji o çeyreklerde işlem yapmaz
(`engine.sessions.usable_opens`).

S&P 500, FTSE 100 ve Nikkei 225 (G-1161): göreli güç gibi göstergeler bunları okur; 2000'de başlarlarsa 1995'ten koşulan
strateji 5 yıl boyunca sessizce nakitte kalır. 23.12.2026 ölçümü: 1985-1999 yıl sonu kapanışları bilinen değerlerle aynı
(Nikkei 1985 ve 1986'nın son günü eksik), yılda 244-254 gün, fiyatsız ya da tekrarlı gün yok. Hepsi NASDAQ-100 ile aynı
günden başlar: ABD'nin faiz kararları da Eylül 1985'ten beri var. BIST 100 2000'de kalır: Yahoo'da Temmuz 1997'de başlıyor
ve TL'nin 2002 öncesi politika faizi yok.
"""

import time
from collections.abc import Callable, Iterable

import pandas as pd

DEFAULT_START = "2000-01-01"
EARLY_STARTS = {"^GDAXI": "1987-12-30", "^NDX": "1985-10-01",  # Yahoo'daki ilk gün
                "^GSPC": "1985-10-01", "^FTSE": "1985-10-01", "^N225": "1985-10-01"}
# G-1511: Yahoo'nun daha eski günleri bozuk olan kurlar; ilk güvenilir gün (ölçüm 24.12.2026). HKD ve BRL'de 2006'ya
# kadar 7–19 aylık boşluk var (son bilinen kur aylarca taşınırdı); TWD Ağustos 2016'ya kadar günaşırı %3–4 oynuyor ve iki
# gün 30 yerine 1,80 ve 3,67 yazıyor. Çevrilen test bu günde başlar ve sonuçta yazar (`web.assumptions.usd_window`).
RELIABLE_STARTS = {"HKD=X": "2003-12-01", "BRL=X": "2006-08-18", "TWD=X": "2016-08-02",
                   # G-1571: SEK ve NOK'ta 2003'te 7 aylık boşluk var; kronun euro kurları öncesinde %5–13 sıçrıyor
                   "SEK=X": "2003-12-01", "NOK=X": "2003-12-01", "EURSEK=X": "2003-12-01", "EURNOK=X": "2003-12-01",
                   # G-1570: fonun az işlem gördüğü ilk yıllar (altı aylık ortanca ciro 100 bin doların altında ya da
                   # mumların %5'inden çoğu düz): kapanış saatler öncesinin fiyatı olabilir (ölçüm 25.12.2026)
                   "EWM": "2001-11-14", "EWS": "2003-05-07", "EZA": "2004-02-04", "UUP": "2007-08-31",
                   "COPX": "2010-11-05", "EIDO": "2010-11-12", "BNO": "2011-05-23", "WEAT": "2012-10-26",
                   "KWEB": "2014-03-10", "SOYB": "2014-05-12", "ARGT": "2014-07-22", "KSA": "2017-06-07",
                   "CANE": "2017-07-07", "BTAL": "2019-03-13", "DBMF": "2021-06-22"}
TEST_START = "1995-01-01"  # G-1162: gün seçilmezse testin ilk günü (internetin yayılması); öncesi göstergeleri ısıtır
DEFAULT_START_NOTE = "Test varsayılan olarak 01.01.1995'te başladı; önceki fiyatlar sadece göstergeleri ısıttı."
SHARED_START_NOTE = ("Test varsayılan olarak 01.01.2000'de başladı: sembollerin ya da kurların hepsinde daha eski veri yok; "
                     "endekslerin önceki fiyatları sadece göstergeleri ısıttı.")
LATE_DAYS = 365  # saklanan veri başlangıçtan bu kadar geç başlıyorsa eski yıllar eksiktir


def history_start(symbol: str) -> str:
    """Sembolün indirileceği ilk gün."""
    return EARLY_STARTS.get(symbol) or RELIABLE_STARTS.get(symbol, DEFAULT_START)


def default_test_start(symbols: Iterable[str], native: bool = True) -> str | None:
    """Gün seçilmeyen testin ilk günü (G-1162). Bütün semboller eskiden başlamıyorsa ya da ölçüm başka paradaysa veri
    zaten 2000'den başlar (`shared_history`): None."""
    symbols = list(symbols)
    return TEST_START if native and symbols and all(symbol in EARLY_STARTS for symbol in symbols) else None


def warm_start(frames: dict[str, pd.DataFrame], symbols: Iterable[str], native: bool = True) -> tuple[pd.Timestamp | None, str | None]:
    """Toplu test ve karmada ölçümün ilk günü ve notu (G-1531); önceki fiyatlar atılmaz, göstergeleri ısıtır. `symbols`ün
    hepsi eskiden başlıyorsa 1995, yoksa 2000: daha eskiden ölçülseydi sepetin ilk yılları tek endeks olurdu. `frames`te
    eski fiyat yoksa None."""
    first = pd.Timestamp(default_test_start(symbols, native) or DEFAULT_START)
    if not any(symbol in EARLY_STARTS and frame.index[0] < first <= frame.index[-1] for symbol, frame in frames.items()):
        return None, None
    return first, DEFAULT_START_NOTE if first == pd.Timestamp(TEST_START) else SHARED_START_NOTE


def lacks_early_years(symbol: str, first_day: pd.Timestamp) -> bool:
    """Eski yılları olması gereken sembolün verisi daha geç mi başlıyor?"""
    return symbol in EARLY_STARTS and first_day > pd.Timestamp(EARLY_STARTS[symbol]) + pd.Timedelta(days=LATE_DAYS)


RETRY_SECONDS = 600  # eski yılları alınamayan endeks en erken bu kadar saniye sonra yeniden denenir (EARLY_MISSING)
EARLY_MISSING = ("2000 öncesi fiyatlar henüz indirilemedi, veri 2000'den başlıyor; en erken 10 dakika sonra "
                 "yeniden denenir.")


class EarlyYears:
    """G-1035: 2000 öncesi olması gereken ama olmayan kayıtları (eski sürümden kalan dosya, yarım kalan indirme) bulur.
    `read(sembol)`: saklanan günlük fiyatlar."""

    def __init__(self, read: Callable[[str], pd.DataFrame]) -> None:
        self._read = read
        self._tried: dict[str, float] = {}

    def trying(self, symbol: str) -> None:
        """Sembol şimdi indiriliyor; `RETRY_SECONDS` dolmadan yeniden istenmez."""
        self._tried[symbol] = time.monotonic()

    def due(self, symbol: str) -> bool:
        """Dosya yeni yazılmış olsa bile yeniden indirilmeli mi?"""
        tried = self._tried.get(symbol)
        if symbol not in EARLY_STARTS or (tried is not None and time.monotonic() - tried < RETRY_SECONDS):
            return False
        try:
            daily = self._read(symbol)
        except Exception:  # bozuk ya da kilitli dosya: ön indirmeyi durdurmasın, yeniden indirilsin
            return True
        return not daily.empty and lacks_early_years(symbol, daily.index[0])


def without_early_years(frames: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    """2000 öncesi atılmış fiyatlar (öteki semboller zaten 2000'den başlar)."""
    return {symbol: frame[frame.index >= pd.Timestamp(DEFAULT_START)] if symbol in EARLY_STARTS else frame
            for symbol, frame in frames.items()}


def shared_history(frames: dict[str, pd.DataFrame], native: bool = True) -> dict[str, pd.DataFrame]:
    """2000 öncesi yalnız bütün semboller eskiden başlıyorsa ve kendi parasında ölçülüyorsa (`native`) kullanılır: kurlar
    2000'de başlar; yoksa sepetin ilk 15 yılı tek endeks olurdu."""
    return frames if native and all(symbol in EARLY_STARTS for symbol in frames) else without_early_years(frames)
