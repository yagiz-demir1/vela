"""Tahmini opsiyon primi (G-1221): oynaklık endeksi ve faizden, Black-Scholes-Merton (Avrupa tipi, nakit uzlaşma).

Ücretsiz geçmiş opsiyon fiyatı yoktur; prim hesaplanır. Oynaklık endeksi (VIX) opsiyonun kendi oynaklığı değildir:
bütün kullanım fiyatlarını kapsadığı için başa baş opsiyonunkinden yüksektir, düşük kullanım fiyatlı opsiyonlar da
başa baştan pahalıdır. İkisi iki sayıyla düzeltilir:

    oynaklık = ATM_SHARE · endeks + SKEW · ln(K / S) / √T

Sayılar 23.12.2026'da Cboe'nin gerçek opsiyon fiyatıyla hesapladığı S&P 500 endekslerine göre bulundu (aylık, 1990 –
11.2024, son dönem dışarıda). Yıllık getiri farkı (hesap − gerçek): %5 aşağıdan satım opsiyonu alma (PPUT, 416 ay)
+0,1 puan; %2 yukarıdan alım opsiyonu satma (BXY, 416 ay) −0,1; başa baş alım satma (BXM, 269 ay) +0,8; başa baş satım
satma (PUT, 214 ay) −0,2. Düzeltmesiz VIX ile fark 1,2 – 5,8 puandı. Aynı sayılar hiç ayarlanmadan NASDAQ-100'de
(BXN, 180 ay, VXN ile) −0,5 puan verdi. Tek bir ayın hatası yaklaşık %0,5–0,8, VIX 35'in üstündeyken %1,5–2'dir.
"""

import math

ATM_SHARE = 0.85
SKEW = -0.25
MIN_VOL = 0.03
DAYS = 365.0

# Endeks fiyatı temettüyü içermiyorsa opsiyonun dayandığı vadeli fiyatı temettü kadar düşüktür (yıllık, yaklaşık uzun
# dönem ortalaması). DAX temettüyü içerir; hissede fiyat zaten temettüye göre düzeltilmiştir.
DIVIDEND_YIELD = {"^GSPC": 0.02, "ES=F": 0.02, "^NDX": 0.008, "NQ=F": 0.008}


def _normal(x: float) -> float:
    return 0.5 * math.erfc(-x / math.sqrt(2.0))


def intrinsic(call: bool, spot: float, strike: float) -> float:
    """Vade sonunda opsiyonun değeri."""
    return max(spot - strike, 0.0) if call else max(strike - spot, 0.0)


def option_price(call: bool, spot: float, strike: float, days: float, vol: float, rate: float, dividend: float = 0.0) -> float:
    """Prim (dayanak varlığın para biriminde). `vol` ve oranlar yıllık kesir; `days`: vadeye kalan takvim günü."""
    if days <= 0 or vol <= 0:
        return intrinsic(call, spot, strike)
    years = days / DAYS
    spread = vol * math.sqrt(years)
    forward = spot * math.exp((rate - dividend) * years)
    d1 = math.log(forward / strike) / spread + spread / 2.0
    sign = 1.0 if call else -1.0
    value = sign * (forward * _normal(sign * d1) - strike * _normal(sign * (d1 - spread)))
    return max(math.exp(-rate * years) * value, 0.0)


def strike_vol(index_vol: float, spot: float, strike: float, days: float) -> float:
    """Oynaklık endeksinden (kesir) bu kullanım fiyatının tahmini oynaklığı; vadeye bir haftadan az kalınca eğim büyümez."""
    years = max(days, 7.0) / DAYS
    return max(ATM_SHARE * index_vol + SKEW * math.log(strike / spot) / math.sqrt(years), MIN_VOL)
