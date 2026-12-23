"""Isı haritası (G-1110, Yağız 23.12): bir endeksin hisseleri kutu kutu; boy piyasa değeri, renk dönem değişimi.

Burada hesap var, ağ yok:
- `SECTOR_GROUPS`: sembol listesindeki 100'den fazla ince sektör, haritada okunacak kadar az gruba toplanır.
- `heat_row`: bir hissenin son fiyatı, dönem değişimleri (`market_summary.period_changes`) ve piyasa değeri.
- Kapanışı o günün en yüksek/en düşük aralığının dışında olan mum kaynak hatasıdır (ör. PSH.L 21.12.2026: kapanış 6113,
  en yüksek 4000) ve atılır; yanındaki günlerin 1 günlük değişimi hesaplanmaz (iki günlük hareket 1 gün diye görünmesin).
- Aynı şirketin iki pay sınıfı (GOOGL ve GOOG) kaynakta şirketin bütün paylarını taşır: `classes` kutuyu böler.
"""

from __future__ import annotations

from typing import Any

import pandas as pd

from vela.data.fundamentals_pit import PENCE, inputs_on_last_bar
from vela.data.market_summary import period_changes
from vela.data.quality import clean_prices

OTHER = "Diğer"
_GROUPS = {
    "Finans": ("Finansal hizmetler", "Banka", "Sigorta", "Yatırım ortaklığı", "Aracı kurum", "Borsa ve finansal hizmetler",
               "Finansal teknoloji", "Ödeme sistemleri"),
    "Holding": ("Holding",),
    "Gayrimenkul": ("Gayrimenkul",),
    "Teknoloji": ("Yazılım", "Yarı iletken", "Teknoloji donanım", "İnternet", "Yarı iletken ekipmanı", "Bilişim hizmetleri",
                  "Elektronik parça", "Ağ ekipmanı", "Siber güvenlik", "Teknoloji", "Veri depolama", "Bilgi hizmetleri",
                  "Elektronik", "Bulut altyapısı", "Bilişim", "Yazılım ve bitcoin", "Hassas cihazlar"),
    "Sağlık": ("İlaç", "Tıbbi cihaz", "Biyoteknoloji", "Sağlık hizmetleri", "Sağlık", "Laboratuvar ekipmanı",
               "İlaç ve tarım", "İlaç ve kimya"),
    "Tüketim": ("Perakende", "Tüketim", "Gıda", "İçecek", "Turizm", "Tüketim ürünleri", "Restoran", "Giyim", "E-ticaret",
                "Tütün", "Temel tüketim", "Tekstil", "Dayanıklı tüketim", "Spor", "Perakende ve bulut", "Gıda ve içecek",
                "Konut inşaatı", "Tüketici hizmetleri", "Mobilya", "Tarım"),
    "Otomotiv": ("Otomotiv", "Otomotiv parçaları", "Lastik", "Otomotiv hizmetleri", "Ticari araç"),
    "Medya ve iletişim": ("Telekomünikasyon", "Medya", "Medya ve eğlence", "Eğlence", "Oyun",
                          "Medya ve telekomünikasyon", "İletişim hizmetleri"),
    "Enerji": ("Enerji", "Enerji ekipmanı", "Petrokimya", "Rafineri", "Enerji hizmetleri", "Enerji ve metal"),
    "Elektrik, gaz, su": ("Elektrik hizmetleri", "Elektrik ve gaz dağıtımı", "Elektrik üretimi", "Su hizmetleri",
                          "Gaz dağıtımı"),
    "Hammadde": ("Kimya", "Metal sanayi", "Demir çelik", "Madencilik", "Çimento, cam ve seramik", "Çimento", "Hammadde",
                 "Değerli metal", "Cam", "Kimya dağıtımı", "İnşaat malzemeleri", "Yapı malzemeleri", "Kağıt",
                 "Kağıt ve ambalaj"),
    "Ulaştırma": ("Ulaştırma", "Lojistik", "Havayolu", "Denizcilik"),
    "Savunma ve havacılık": ("Savunma", "Havacılık ve savunma", "Havacılık ve uzay", "Savunma ve güvenlik"),
    "Sanayi": ("Sanayi", "Makine", "İş hizmetleri", "İnşaat", "Sanayi otomasyonu", "Elektrik ekipmanı",
               "Makine ve ekipman", "Toptan ticaret", "Sanayi dağıtımı", "İnşaat ve altyapı", "Hizmet",
               "Güvenlik hizmetleri"),
}
SECTOR_GROUPS = {sector: group for group, sectors in _GROUPS.items() for sector in sectors}

# Endekste birlikte duran pay sınıfları; kaynaktaki pay sayısı ikisinde de şirketin toplamıdır.
SHARE_CLASSES = (("GOOGL", "GOOG"), ("FOXA", "FOX"), ("NWSA", "NWS"))
_CLASS_COUNT = {symbol: len(pair) for pair in SHARE_CLASSES for symbol in pair}

# ABD'de makbuzla işlem gören hissede bir makbuzun taşıdığı pay; kaynaktaki pay sayısı makbuzu değil payı sayar.
# Endekslerdeki öteki makbuzlar (ASML, ARM) bire birdir.
SHARES_PER_RECEIPT = {"PDD": 4}

RANGE_TOLERANCE = 0.01  # kapanış günün aralığını bu kadar aşabilir (kapanış seansı, yuvarlama)


def sector_group(sector: str) -> str:
    return SECTOR_GROUPS.get(sector, OTHER)


def bad_closes(prices: pd.DataFrame) -> pd.Series:
    """Kapanışı günün en yüksek/en düşük aralığının dışında olan mumlar (aralığı olmayan eski günlere dokunulmaz)."""
    close, high, low = (prices[name].astype(float) for name in ("close", "high", "low"))
    known = (low > 0) & (high >= low)
    return known & ((close > high * (1 + RANGE_TOLERANCE)) | (close < low * (1 - RANGE_TOLERANCE)))


def market_value(record: dict[str, Any] | None, prices: pd.DataFrame, currency: str) -> float | None:
    """Piyasa değeri, hissenin listedeki para biriminde. Fiyat başka para birimindeyse ya da pay sayısı yoksa None."""
    if not record or not record.get("records"):
        return None
    pence = currency == "GBP"
    price_currency = (record.get("currency") or {}).get("price") or ("GBp" if pence else currency)
    if price_currency in PENCE:
        scale = 0.01
    elif price_currency.upper() == currency.upper():
        scale = 1.0
    else:
        return None
    value = inputs_on_last_bar(record["records"], prices, scale, real_growth=False).get("piyasa_degeri")
    return value if value and value > 0 else None


def heat_row(symbol: str, stored: pd.DataFrame, record: dict[str, Any] | None, currency: str) -> dict[str, Any]:
    """Haritadaki bir kutu. `stored`: depodaki temizlenmemiş günlük mumlar (temizlik günün aralığını genişletir,
    hatalı kapanış ondan önce ayıklanır). Mum yoksa ValueError."""
    bad = bad_closes(stored) if not stored.empty else pd.Series(dtype=bool)
    prices, _ = clean_prices(stored[~bad] if bad.any() else stored)
    if prices.empty or prices["close"].dropna().empty:
        raise ValueError("Veri yok.")
    value = market_value(record, prices, currency)
    row = {"symbol": symbol, "currency": currency, **period_changes(prices["close"]),
           "market_value": value / SHARES_PER_RECEIPT.get(symbol, 1) if value else None,
           "classes": _CLASS_COUNT.get(symbol, 1)}
    days = prices["close"].dropna().index
    if len(days) > 1 and bad[bad].index.max() > days[-2]:
        row["1g"] = None  # aradaki ya da en sondaki gün atıldı: elde bir günlük hareket yok
    return row
