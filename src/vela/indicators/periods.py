"""Zaman dilimi adları (G-1500): başka gösterge modülü yüklemez, her yerden alınabilir."""

# Üst zaman dilimi kodu → pandas dönem kuralı. Etiket dönemin son takvim günüdür (pazar ya da ayın son günü).
PERIOD_RULES = {"1w": "W-SUN", "1mo": "ME"}
INTRADAY = ("1h", "2h", "4h")
