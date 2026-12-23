"""Geçici (G-1210): NASDAQ-100 için ikinci yedek adaylarını dener; birleştirmeden önce silinir."""
import re

import endeks_guncelle as eg

NEW = {"ANT", "GM", "HLT", "KMB", "MDLN"}
OLD = {"ALNY", "CRWV", "DXCM", "MCHP", "ODFL"}


def show(url: str) -> str:
    try:
        text = eg.fetch_url(url)
    except Exception as error:
        print(f"== {url}\n   HATA {str(error)[:200]}")
        return ""
    print(f"== {url}\n   {len(text)} karakter")
    return text


text = show("https://en.wikipedia.org/wiki/Nasdaq-100")
print("   bağlantılar:", sorted({h for h in re.findall(r'href="(/wiki/[^"#:]*)"', text) if re.search(r"100|List_of|omponent", h)})[:40])
print("   bölümler:", re.findall(r'<h[23][^>]*id="([^"]+)"', text)[:40])
i = text.find("Components")
print("   metin:", re.sub(r"<[^>]*>|\s+", " ", text[text.find('id="Components"'):][:2500])[:900] if 'id="Components"' in text else i)
for url in ("https://de.wikipedia.org/wiki/NASDAQ-100", "https://en.wikipedia.org/wiki/List_of_NASDAQ-100_companies",
            "https://fr.wikipedia.org/wiki/NASDAQ-100", "https://indexes.nasdaqomx.com/robots.txt",
            "https://indexes.nasdaqomx.com/Index/Weighting/NDX"):
    text = show(url)
    if "robots" in url:
        print(text[:600])
        continue
    parser = eg._Tables()
    parser.feed(text)
    for table in parser.tables:
        if len(table) > 80:
            cells = {c for row in table for c in row}
            print("   tablo", len(table), table[0][:6], table[1][:4], "yeni:", sorted(NEW & cells), "eski:", sorted(OLD & cells))
