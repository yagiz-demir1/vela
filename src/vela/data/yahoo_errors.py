"""Yahoo'dan indirme hatalarının nedeni (G-909).

`yfinance.download` ağ hatasını fırlatmaz: günlüğe yazar ve boş tablo döndürür. Boş tablo "böyle bir sembol yok" ile
aynı görünüyordu. Buradaki `download` günlüğe yazılan nedeni okur ve sembolün olmaması dışındaki nedenleri hata yapar.

İstek sınırı (G-915): veri paketi olmayan bilgisayar bütün sembolleri Yahoo'dan indirir ve sınıra takılabilir. Sınır
dolunca `gate` bütün indirmeleri birlikte durdurur: sormaya devam etmek sınırı uzatır. Ekrandaki tek istek beklemeden
"sınır doldu" hatası alır; `patient` içindeki toplu iş bekler ve aynı sembolü yeniden ister.
"""

import logging
import re
import threading
import time
from contextlib import contextmanager

import pandas as pd

MESSAGES = {
    "network": "Yahoo'ya ulaşılamadı. İnternet bağlantısını kontrol edip yeniden deneyin.",
    "limit": "Yahoo istek sınırı doldu. Birkaç dakika sonra yeniden deneyin.",
    "other": "Yahoo beklenmeyen bir cevap verdi. Biraz sonra yeniden deneyin.",
}
_MISSING = ("delisted", "no price data", "no timezone", "yftzmissing", "yfpricesmissing", "yftickermissing", "yfinvalidperiod",
            "data doesn't exist")
_LIMIT = ("ratelimit", "rate limit", "too many requests")
_NETWORK = ("connection", "timeout", "timed out", "resolve host", "curl:", "ssl", "proxy", "dnserror", "network")


class SourceError(ValueError):
    """Fiyat kaynağı cevap vermedi. `kind`: "network", "limit" ya da "other". Mesajda sembol yazmaz; onu çağıran ekler."""

    def __init__(self, kind: str):
        super().__init__(MESSAGES[kind])
        self.kind = kind


def error_kind(text: str) -> str | None:
    """yfinance'ın yazdığı neden → hata türü; sembol ya da o aralıkta fiyat yoksa None."""
    lowered = text.lower()
    for kind, words in ((None, _MISSING), ("limit", _LIMIT), ("network", _NETWORK)):
        if any(word in lowered for word in words):
            return kind
    # Kalanlar: "KeyError('chart')" gibi bir istisna kaynak hatasıdır; düz cümle Yahoo'nun "veri yok" açıklamasıdır.
    return "other" if re.search(r"\]: \w+\(", text) else None


def failure_text(symbol: str, error: object) -> str:
    """Kullanıcının göreceği cümle: sembol bir kez yazar (hata metni zaten "SEMBOL için …" ise aynen döner)."""
    text = str(error)
    return text if text.startswith(f"{symbol} için ") else f"{symbol} için veri alınamadı: {text}"


FIRST_PAUSE = 30  # saniye; ara vermeden yeniden sınıra takılınca iki katına çıkar
LONGEST_PAUSE = 300


class LimitGate:
    """Yahoo istek sınırının ortak bekleme süresi (bütün iş parçacıkları)."""

    def __init__(self, clock=time.monotonic, sleep=time.sleep):
        self._clock, self._sleep, self._guard = clock, sleep, threading.Lock()
        self._until, self._pause = float("-inf"), 0

    def now(self) -> float:
        return self._clock()

    def remaining(self) -> float:
        with self._guard:
            return max(0.0, self._until - self._clock())

    def hit(self, started: float) -> None:
        """`started` anında başlayan istek sınıra takıldı. Önceki beklemeden önce başlamışsa aynı sınırdır, sayılmaz."""
        with self._guard:
            if started >= self._until:
                self._pause = min(self._pause * 2, LONGEST_PAUSE) if self._pause else FIRST_PAUSE
                self._until = self._clock() + self._pause

    def passed(self) -> None:
        with self._guard:
            if self._clock() >= self._until:
                self._pause = 0

    def wait(self, deadline: float) -> bool:
        """Beklemenin bitmesini bekler; süre `deadline`'a sığmıyorsa hiç beklemeden False."""
        while (left := self.remaining()) > 0:
            if self._clock() + left > deadline:
                return False
            self._sleep(left)
        return True


gate = LimitGate()
_bulk = threading.local()


def deadline() -> float | None:
    """Bu iş parçacığındaki toplu işin bekleme sonu; toplu iş değilse None."""
    return getattr(_bulk, "deadline", None)


@contextmanager
def patient(seconds: float | None = None, *, until: float | None = None):
    """Bu iş parçacığındaki indirmeler sınırda en çok `seconds` saniye bekleyip yeniden dener (toplu işler). `until`:
    işi başka iş parçacıklarına bölen, kendi `deadline()` değerini onlara böyle verir (None: beklenmez)."""
    before = deadline()
    _bulk.deadline = until if seconds is None else gate.now() + seconds
    try:
        yield
    finally:
        _bulk.deadline = before


class _Collector(logging.Handler):
    """Sadece bu iş parçacığının yazdığı hataları toplar (sunucu sembolleri aynı anda indirir)."""

    def __init__(self):
        super().__init__(logging.ERROR)
        self.owner = threading.get_ident()
        self.lines: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        if threading.get_ident() == self.owner:
            self.lines.append(record.getMessage())


_turn = threading.local()


@contextmanager
def in_turn(lock: threading.Lock):
    """Toplu işte bu iş parçacığının hesabını sıraya sokar (G-1081): `lock` hesap yaparken tutulur, Yahoo beklenirken
    (`download`: cevap ya da istek sınırı) bırakılır.

    Ölçüm (23.12.2026): dört iş parçacığı aynı anda pandas işi yapınca birbirini bekletiyor; sembol başına 88 ms'lik
    iş 231 ms sürüyordu. Beklemeler yine birlikte geçer, hesap tek tek yapılır."""
    lock.acquire()
    _turn.lock = lock
    try:
        yield
    finally:
        _turn.lock = None
        lock.release()


@contextmanager
def _out_of_turn():
    lock = getattr(_turn, "lock", None)
    if lock is not None:
        lock.release()
    try:
        yield
    finally:
        if lock is not None:
            lock.acquire()


def download(ticker: str, **options) -> pd.DataFrame:
    """`yfinance.download`, ama boş cevabın nedeni ağ ya da kaynak hatasıysa `SourceError`. İstek sınırında `gate`."""
    with _out_of_turn():
        return _download_patiently(ticker, **options)


def _download_patiently(ticker: str, **options) -> pd.DataFrame:
    end = deadline()
    while True:
        if gate.remaining() and (end is None or not gate.wait(end)):
            raise SourceError("limit")
        started = gate.now()
        try:
            table = _download(ticker, **options)
        except SourceError as error:
            if error.kind != "limit":
                raise
            gate.hit(started)
            if end is None:
                raise
            continue
        gate.passed()
        return table


def _download(ticker: str, **options) -> pd.DataFrame:
    import yfinance as yf

    logger = logging.getLogger("yfinance")
    collector = _Collector()
    logger.addHandler(collector)
    try:
        # threads=False: nedenler bu iş parçacığında yazılır, başka indirmelerinkiyle karışmaz (tek sembol, hız aynı).
        table = yf.download(ticker, progress=False, threads=False, **options)
    finally:
        logger.removeHandler(collector)
    if table is not None and not table.empty:
        return table
    # Son satırlar sembolün nedenidir: "['AAPL']: ConnectionError(…)". Başlık ("1 Failed download:") neden değildir.
    # Bazı yfinance sürümleri saat dilimini ağ yüzünden okuyamayınca sonda "no timezone found" der; asıl neden
    # önceki "Failed to get ticker 'AAPL' reason: …" satırındadır.
    reasons = [line for line in collector.lines if line.lstrip().startswith(("[", "Failed to get ticker"))]
    kinds = [error_kind(line) for line in reasons]
    kind = next((k for k in kinds if k), None)
    if kind:
        raise SourceError(kind)
    return pd.DataFrame() if table is None else table
