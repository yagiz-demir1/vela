"""Tahmini opsiyon primi için sembolün oynaklık endeksi (G-1221).

- S&P 500: ^VIX. NASDAQ-100: ^VXN (Yahoo'da 23.01.2001'den). Aynı günün kapanışı: prim o günün fiyatıyla hesaplanır.
- DAX: VDAX-NEW Yahoo'da yok. Yerine 0,76 · dünkü VIX + 0,33 · DAX'ın son 20 gündeki oynaklığı kullanılır (dünkü VIX:
  XETRA kapanırken o günün VIX'i belli değildir). 02.2005 – 11.2024'te STOXX'un VDAX dosyasıyla kıyaslandı: ortalama
  mutlak fark ~2,2 puan, korelasyon 0,93. Aynı dönemde opsiyonlu dört stratejinin yıllık getirisi gerçek VDAX ile en çok
  0,6 puan farklı (G-1282). 2000–2004 denetlenemedi: DAX o yıllarda VIX'in gösterdiğinden çok oynadı, prim olasılıkla düşük.
Öteki sembollerde kod gerçekleşen oynaklığı verir: `opsiyon(..., oynaklik=g.hv(30))`; `engine/options.py` endeks
karşılığına çevirir (G-1280).
"""

from typing import Callable

import numpy as np
import pandas as pd

VOL_INDEX = {"^GSPC": "^VIX", "ES=F": "^VIX", "^NDX": "^VXN", "NQ=F": "^VXN"}
DAX_VIX, DAX_OWN, OWN_DAYS = 0.76, 0.33, 20
FILL_LIMIT = 5  # tatil: en çok 5 gün önceki değer


def source_name(symbol: str) -> str | None:
    """Notlarda görünen kaynak adı; sembolün oynaklık endeksi yoksa None."""
    if symbol == "^GDAXI":
        return f"VIX + HV{OWN_DAYS}"
    return VOL_INDEX[symbol].lstrip("^") if symbol in VOL_INDEX else None


def option_vol(symbol: str, close: pd.Series, read_daily: Callable[[str], pd.DataFrame]) -> pd.Series | None:
    """`close` günlerinde oynaklık (yıllık yüzde); veri başlamadan önce boş. Sembolün endeksi yoksa None, okunamazsa ValueError."""
    ticker = "^VIX" if symbol == "^GDAXI" else VOL_INDEX.get(symbol)
    if ticker is None:
        return None
    try:
        series = read_daily(ticker)["close"].astype(float).dropna()
    except Exception as exc:
        raise ValueError(f"Opsiyon primi için oynaklık endeksi okunamadı: {ticker}") from exc
    if symbol == "^GDAXI":
        series = series.shift(1).dropna()
    together = series.reindex(series.index.union(close.index)).ffill(limit=FILL_LIMIT).reindex(close.index)
    if symbol == "^GDAXI":
        own = 100 * np.log(close).diff().rolling(OWN_DAYS).std() * np.sqrt(252)
        return DAX_VIX * together + DAX_OWN * own
    return together
