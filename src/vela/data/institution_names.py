"""Haber başlığında adı geçen belirleyici kurum (G-1985). Kurumun sitesi okunmaz; basının onu anan başlığı tanınır.

- `full`: tek başına yeten ad. `short`: başka anlama da gelen kısaltma; yalnız `about` sözlerinden biri de geçerse sayılır
  (EIA çevre raporu da olabilir, BOE ekran üreticisi, WGC başka bir kongre).
- `never`: kurumla ilgisiz, kalıp başlık. `language`: kısaltma yalnız bu dilde o kurumdur (SPK Almancada tasarruf bankası).
- Kurumun adı değil işi haber olunca da tanınır: "Trump levies new sanctions", "US inflation", "enflasyon rakamları".
"""

from __future__ import annotations

import re
from functools import lru_cache
from typing import NamedTuple


class Institution(NamedTuple):
    name: str
    full: str
    short: str = ""
    about: str = ""
    never: str = ""
    language: str = ""


_FOREIGN = "".join(rf"(?<!{country} )" for country in (
    "ABD", "Amerikan", "Avrupa", "İngiltere", "Japonya", "İsviçre", "Çin", "Rusya", "Azerbaycan", "KKTC", "Norveç", "İsveç", "Kanada", "Hindistan", "Avustralya",
    "Zelanda", "Kore", "Brezilya", "Mısır", "Irak", "İran", "Ukrayna", "Danimarka", "Polonya", "Macaristan", "Almanya", "Arjantin", "Lübnan", "Suriye", "Meksika", "Endonezya"))
_RATES = r"rates?\b|hik(?:e|es|ing)\b|\bcuts?\b|inflation|polic(?:y|ies)|zins|geldpolitik|faiz"

INSTITUTIONS = {
    # enerji, emtia
    "iea": Institution("Uluslararası Enerji Ajansı (IEA)", r"\bIEA\b|International Energy Agency|Internationalen? Energie-?agentur|Uluslararası Enerji Ajansı",
                       never=r"\bIPC\b|\bCrPC\b|Evidence Act"),
    "opec": Institution("OPEC", r"\bOPEC|\bOpec\b"),
    "eia": Institution("ABD Enerji Bilgi İdaresi (EIA)", r"Energy Information Administration|Enerji Bilgi (?:İdaresi|Dairesi)", r"\bEIA\b",
                       r"\boil\b|crude|\bgas\b|natgas|gasoline|fuel|petrol|diesel|\blng\b|inventor(?:y|ies)|stocks|stockpile|energy outlook|electricity|coal|ethanol|biodiesel|solar|henry hub|\bstok|erdgas|rohöl|energieausblick",
                       r"environment|horse|infectious|airport|cayman|assessment|\bapproval\b|clearance"),
    "wgc": Institution("Dünya Altın Konseyi", r"World Gold Council|Dünya Altın Konseyi|Weltgoldrat|World-Gold-Council", r"\bWGC\b", r"\bgold|bullion|jewel|altın|central banks"),
    "usda": Institution("ABD Tarım Bakanlığı (USDA)", r"\bWASDE\b", r"\bUSDA\b|(?:US|U\.S\.) Department of Agriculture|ABD Tarım Bakanlığı",
                        r"\bcrops?\b|\bcorn\b|soy|wheat|cotton|grains?\b|\brice\b|acreage|\bacres\b|harvest|supply and demand|export sales|cattle|\bhogs?\b|weizen|\bmais\b|buğday|mısır|hububat",
                       r"\bloans?\b|recall|grants?\b|awards?\b|insurance|disaster|stamps"),
    "lme": Institution("Londra Metal Borsası (LME)", r"London Metal Exchange|Londra Metal Borsası", r"\bLME\b", r"nickel|copper|alumini?um|\bzinc\b|\btin\b|\blead\b|metals?\b|kupfer|bakır|nikel",
                       r"LME\. Prices for|inventory (?:reduced|increased) by"),
    "fao": Institution("BM Gıda ve Tarım Örgütü (FAO)", r"\bFAO\b.{0,80}(?:price|index|cereal|fiyat|endeks|preis)|(?:[Pp]rices?|[Ii]ndex|[Cc]ereal|[Pp]reis\w*|fiyat\w*).{0,80}\bFAO\b"),
    # merkez bankaları
    "fed": Institution("Fed", r"\bFed\b|\bFED\b|Federal Reserve|\bFOMC\b|\bUS-Notenbank|(?:ABD|Amerikan) Merkez Bankası", never=r"\b(?i:fed up)\b|\bFed Cup\b|\b(?:Grass|Spoon|Corn|Well|Force|Breast|Bottle|Milk)[- ]Fed\b"),
    "ecb": Institution("Avrupa Merkez Bankası (ECB)", r"European Central Bank|Europäische[nr]? Zentralbank|Avrupa Merkez Bankası|\bEZB\b|\bLagarde\b|\bECB\b",
                       never=r"[Cc]ricket|\bAshes\b|Stokes|McCullum|\b[Cc]ount(?:y|ies)\b|The Hundred"),
    "tcmb": Institution("TCMB", rf"\bTCMB\b|{_FOREIGN}\bMerkez Bankası|(?i:\b(?:turkish|turkey.s|türkiye.s|turkiye.s) central bank)|[Tt]ürkische[nr]? (?:Zentral|Noten)bank"),
    "boe": Institution("İngiltere Merkez Bankası", r"Bank of England|İngiltere Merkez Bankası|\bBoE\b", r"\bBOE\b", rf"{_RATES}|sterling|\bpound\b|gilts?\b|bailey",
                       never=r"\b[Ss]chool|\b[Dd]istrict|[Tt]eacher"),
    "boj": Institution("Japonya Merkez Bankası", r"Bank of Japan|Japonya Merkez Bankası|Bank von Japan|\bBO[Jj]\b|\bBoJ\b|Japan(?:'s|ese)? central bank"),
    "snb": Institution("İsviçre Merkez Bankası", r"Swiss (?:National|central) [Bb]ank|Schweizerische[nr]? Nationalbank|İsviçre Merkez Bankası", r"\bSNB\b",
                       rf"{_RATES}|franc\b|franken|jordan|schlegel|devisen|credit suisse|\bubs\b|gewinn|verlust|\bloss\b|\bprofit\b",
                       r"\$[A-Z]{1,5}\b|(?:NYSE|NASDAQ|OTC\w*):|AKTIEN News|sight deposits|(?:[Ss]hares|[Ss]takes?|[Pp]osition|[Hh]oldings?) (?:in|of) "),
    "pboc": Institution("Çin Merkez Bankası", r"\bPBO[Cc]\b|\bPBoC\b|People.s Bank of China|China.s central bank|Chinas (?:Zentral|Noten)bank|Çin Merkez Bankası|Chinese central bank",
                        never=r"reference rate|central rate|mid-?point|\bfix(?:ing)?\b|bills in Hong Kong|commemorative"),
    "bis": Institution("Uluslararası Ödemeler Bankası (BIS)", r"Bank for International Settlements|Bank für Internationalen Zahlungsausgleich|Uluslararası Ödemeler Bankası"),
    # dünya ekonomisi
    "imf": Institution("IMF", r"\bIMF\b|International Monetary Fund|\bIWF\b", never=r"[Ww]eightlift|Gewichtheb|[Hh]alter"),
    "dunya_bankasi": Institution("Dünya Bankası", r"\bWorld Bank\b|\bWeltbank\b|Dünya Bankası"),
    "oecd": Institution("OECD", r"\bOECD\b"),
    "wto": Institution("Dünya Ticaret Örgütü (WTO)", r"\bWTO\b|World Trade Organi[sz]ation|Welthandelsorganisation|Dünya Ticaret Örgütü", never=r"NASDAQ:"),
    "kredi_notu": Institution("Moody's, Fitch, S&P (ülke ve kredi notu)", r"\b[Kk]redi [Nn]otu\w*", r"\bMoody.?s\b|\bFitch\b|\bS&P Global\b|Standard & Poor",
                              r"credit rating|sovereign|downgrad|upgrad|outlook|\brating|bonität|kreditwürdigkeit|derecelendirme|not (?:artır|indir)|notunu|görünüm|büyüme|\bgdp\b|econom|default",
                              r"Abercrombie|(?:NYSE|NASDAQ):"),
    # ABD
    "abd_verileri": Institution("ABD enflasyon ve istihdam verisi (BLS)",
                                r"Bureau of Labor Statistics|\bBLS\b|\bU\.?S\.? (?:(?:consumer|annual|core|headline) )*(?:inflation|CPI|consumer prices?)\b|\bnon-?farm payrolls?\b|\bpayrolls\b|\b[Jj]obs report\b|\bUS-(?:Inflation|Verbraucherpreise|Arbeitsmarkt)"
                                r"|\bABD(?:'de)? (?:yıllık |tüketici )?(?:enflasyon|tarım dışı|TÜFE|istihdam)",
                                never=r"\b(?:NI|UK|AUD|Australian?|Canad\w+|Kanada)\b.{0,30}(?:jobs|payrolls)|(?:jobs|payrolls).{0,30}\b(?:NI|UK)\b"),
    "abd_yaptirim": Institution("ABD yaptırımları (Hazine, OFAC)",
                                r"\bOFAC\b|\b(?:US|U\.S\.|Treasury|Washington|Trump|Biden|White House|United States)\b.{0,60}\b(?:sanctions?|sanctioned|sanctioning|blacklists?)\b|\b(?:US|Trump|Biden)\S* .{0,50}Sanktionen|\bUS-Sanktionen|\bABD\b.{0,60}yaptırım"),
    "abd_gumruk": Institution("ABD gümrük vergileri (Beyaz Saray, USTR)", r"\bUSTR\b|U\.?S\.? Trade Representative|\b[Tt]ariffs?\b|\b(?:US-|Trump-|Straf)?[Zz]ölle\b|[Gg]ümrük vergi",
                              never=r"\b(?i:power|electricity|water|energy|feed-in|mobile|telecom|prepaid|smart|gas|tax[ie]|bus) tariffs?\b|\bNEPRA\b|\bDISCOs?\b"),
    "abd_ihracat": Institution("ABD ihracat kısıtları (Ticaret Bakanlığı)", r"Bureau of Industry and Security|(?:(?:US|U\.S\.) Commerce Department|US-Handelsministerium|ABD Ticaret Bakanlığı)|\b[Ee]xport (?:controls?|curbs?|restrictions?)\b|Exportkontrollen|ihracat (?:kısıt|kontrol)"),
    "ftc": Institution("ABD Rekabet Kurumu (FTC)", r"\bFTC\b|Federal Trade Commission", never=r"FTC Solar|FTCI"),
    # Avrupa
    "ab_komisyon": Institution("Avrupa Komisyonu", r"European Commission|EU-Kommission|Avrupa Komisyonu|\bEU (?:leaders |countries |to )?(?:agrees?|bans?|sanctions|embargo)\b"),
    # Türkiye
    "tuik": Institution("TÜİK", r"\bTÜİK\b|\bTUİK\b|Türkiye İstatistik Kurumu|(?i:\benflasyon (?:rakam|oran|veri)\w*)|(?i:\b(?:yıllık|aylık) enflasyon)|\bTÜFE\b|(?i:\b(?:turkey|türkiye|turkiye|turkish)(?:.s)? (?:\w+ ){0,2}inflation)",
                        never=r"\bABD\b|\bAvro\b|\b[Ee]uro [Bb]ölgesi|\bAlmanya|\bİngiltere|\bJaponya|\bÇin\b"),
    "bddk": Institution("BDDK", r"\bBDDK\b|Bankacılık Düzenleme ve Denetleme"),
    "spk": Institution("SPK", r"Sermaye Piyasası Kurulu|\bSPK\b", language="tr"),
    "rekabet": Institution("Rekabet Kurumu", r"\bRekabet Kur(?:umu|ulu)", never="KKTC", language="tr"),
    "epdk": Institution("EPDK", r"\bEPDK\b|Enerji Piyasası Düzenleme Kurumu"),
}


@lru_cache(maxsize=1)
def _patterns() -> tuple[re.Pattern[str], dict[str, tuple[re.Pattern[str] | None, ...]]]:
    each = {key: tuple(re.compile(part, flags) if part else None for part, flags in ((it.full, 0), (it.short, 0), (it.about, re.IGNORECASE), (it.never, 0)))
            for key, it in INSTITUTIONS.items()}
    return re.compile("|".join(f"(?:{part})" for it in INSTITUTIONS.values() for part in (it.full, it.short) if part)), each


def find(title: str, language: str) -> list[str]:
    """Başlığın andığı kurumlar (`INSTITUTIONS` anahtarları)."""
    any_name, each = _patterns()
    if not any_name.search(title):
        return []
    return [key for key, (full, short, about, never) in each.items()
            if INSTITUTIONS[key].language in ("", language) and (full.search(title) or short and short.search(title) and about.search(title))
            and not (never and never.search(title))]
