"""Ekonomik takvimin elle tutulan küçük tabloları (G-1831, G-1832): kaynak sayfada henüz olmayan resmi tarihler ve
dönemi "bir önceki ay" kuralına uymayan açıklamalar.

Tarihler yalnızca kaynağın kendi takviminde o yıl hiç yoksa kullanılır; kaynak yayımlanınca onunki geçerlidir.
Yıl sonunda yenilenir: bir olayın ileri tarihi kalmazsa takvim iş akışı kırmızı olur (`calendar_fetch.problems`).
"""

from __future__ import annotations

# BLS 2027 yayın takvimi, hepsi 08:30 New York. BLS sitesi GitHub makinelerine kapalı (403) olduğu için elle yazıldı.
# https://www.bls.gov/schedule/news_release/cpi.htm · https://www.bls.gov/schedule/news_release/empsit.htm
US_TIME = ("08:30", "America/New_York")
_US_PERIODS = ("2026-12", *(f"2027-{month:02d}" for month in range(1, 12)))
US_DATES = {
    "tufe": dict(zip(_US_PERIODS, (
        "2027-01-13", "2027-02-11", "2027-03-10", "2027-04-13", "2027-05-12", "2027-06-10",
        "2027-07-14", "2027-08-11", "2027-09-14", "2027-10-14", "2027-11-10", "2027-12-10"), strict=True)),
    "istihdam": dict(zip(_US_PERIODS, (
        "2027-01-08", "2027-02-05", "2027-03-05", "2027-04-02", "2027-05-07", "2027-06-04",
        "2027-07-02", "2027-08-06", "2027-09-03", "2027-10-08", "2027-11-05", "2027-12-03"), strict=True)),
}
# TÜİK'in 2027 listesi Aralık 2026'da boştu. (dönem → gün, İstanbul saati)
TR_CPI_DATES = {"2026-12": ("2027-01-04", "10:00")}

# ABD hükümetinin kapandığı 2025 sonbaharında istihdam raporu gecikti: 20.11.2025'te açıklanan veri Eylül'ündür.
US_JOBS_PERIODS = {"2025-11-20": "2025-09"}
# O raporda ilk açıklanan değerler (kaynağın bugünkü serisi revize edilmiş).
FIRST_VALUES = {"us_istihdam:2025-09": "119", "us_issizlik:2025-09": "4.4"}
