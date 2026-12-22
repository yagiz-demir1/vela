"""Yahoo'dan indirme hatalarının nedeni (G-909).

`yfinance.download` ağ hatasını fırlatmaz: günlüğe yazar ve boş tablo döndürür. Boş tablo "böyle bir sembol yok" ile
aynı görünüyordu. Buradaki `download` günlüğe yazılan nedeni okur ve sembolün olmaması dışındaki nedenleri hata yapar.
"""

import logging
import re
import threading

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


class _Collector(logging.Handler):
    """Sadece bu iş parçacığının yazdığı hataları toplar (sunucu sembolleri aynı anda indirir)."""

    def __init__(self):
        super().__init__(logging.ERROR)
        self.owner = threading.get_ident()
        self.lines: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        if threading.get_ident() == self.owner:
            self.lines.append(record.getMessage())


def download(ticker: str, **options) -> pd.DataFrame:
    """`yfinance.download`, ama boş cevabın nedeni ağ ya da kaynak hatasıysa `SourceError`."""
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
