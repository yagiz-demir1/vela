"""Sektör gezgini (G-380, Yağız 11.12): ülke → endeks/sektör → şirket.

Hepsi sembol listesinden (`veri/semboller.csv`): ağ yok, anında. Ülke borsadan, endeks üyeliği `indices` sütunundan,
sektör `sector` sütunundan gelir. Alt endeks bağı `PARENTS`'ta elle yazılı (ör. BIST 30 BIST 100'ün içinde; üye kümesinden
çıkarılmaz: liste yarım etiketlenmişken büyük endeks küçüğün altına düşebilirdi). Üye listesi olmayan ülke endeksleri (S&P 500, Dow Jones, Russell 2000) sadece grafik için
listelenir; sektör endeksi olan sektörün (BIST Banka) grafiği sektörün yanından açılır.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from vela.data.heatmap import sector_group
from vela.data.symbols import load_symbols

# (anahtar, ad, borsalar): şirketler ve ülke endeksleri borsaya göre ülkeye bağlanır.
COUNTRIES = (
    ("tr", "Türkiye", ("BIST",)),
    ("us", "ABD", ("NASDAQ", "NYSE", "SNP", "DJI", "RUSSELL")),
    ("de", "Almanya", ("XETRA",)),
    ("uk", "İngiltere", ("LSE",)),
    ("jp", "Japonya", ("TSE",)),
)
# Endeks etiketi (`indices`) → (ekranda ad, endeksin kendi sembolü; listede yoksa None). Burada olmayan yeni bir etiket
# de gösterilir (ad = etiket, grafik yok).
INDEX_NAMES = {
    "SP500": ("S&P 500", "^GSPC"),
    "BIST100": ("BIST 100", "XU100.IS"),
    "BIST30": ("BIST 30", "XU030.IS"),
    "SP100": ("S&P 100", None),
    "NASDAQ100": ("NASDAQ-100", "^NDX"),
    "DAX40": ("DAX 40", "^GDAXI"),
    "MDAX": ("MDAX", "^MDAXI"),
    "FTSE100": ("FTSE 100", "^FTSE"),
    "N225": ("Nikkei 225", "^N225"),
}
# Alt endeks → üst endeks (üst endeks o ülkede varsa).
PARENTS = {"BIST30": "BIST100", "SP100": "SP500"}
# (ülke, sektör) → sektör endeksinin sembolü.
SECTOR_INDICES = {("tr", "Banka"): "XBANK.IS"}


def explorer_tree(symbols_path: str | Path | None = None) -> dict[str, Any]:
    """Ülkeler; her ülkede endeksler (üye sayısı, alt endeks bağı), sektör endeksleri ve şirketler (ada göre)."""
    table = load_symbols(symbols_path)
    countries = []
    for key, name, exchanges in COUNTRIES:
        rows = table[table["exchange"].isin(exchanges)]
        stocks = rows[rows["asset_class"] == "hisse"]
        companies = sorted(
            ({"symbol": r["symbol"], "name": r["name"], "sector": r["sector"] or "Diğer",
              "group": sector_group(r["sector"]),  # G-1110: ısı haritasındaki geniş sektör
              "indices": [tag for tag in r["indices"] if tag]}
             for r in stocks.to_dict("records")),
            key=lambda item: item["name"].casefold())
        members: dict[str, set[str]] = {}
        for company in companies:
            for tag in company["indices"]:
                members.setdefault(tag, set()).add(company["symbol"])
        indices = [{"key": tag, "name": INDEX_NAMES.get(tag, (tag, None))[0], "symbol": INDEX_NAMES.get(tag, (tag, None))[1],
                    "count": len(items), "parent": PARENTS.get(tag) if PARENTS.get(tag) in members else None}
                   for tag, items in members.items()]
        indices.sort(key=lambda item: (-item["count"], item["name"]))
        known = {item["symbol"] for item in indices} | set(SECTOR_INDICES.values())
        chart_only = [{"key": r["symbol"], "name": r["name"].replace(" endeksi", ""), "symbol": r["symbol"], "count": 0,
                       "parent": None}
                      for r in rows[rows["asset_class"] == "endeks"].to_dict("records") if r["symbol"] not in known]
        sector_indices = {sector: symbol for (country, sector), symbol in SECTOR_INDICES.items() if country == key}
        countries.append({"key": key, "name": name, "count": len(companies), "indices": indices + chart_only,
                          "sector_indices": sector_indices, "companies": companies})
    return {"countries": countries}
