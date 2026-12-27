"""Haber başlığında adı geçen borsa ve sektör (G-1934). Yalnız ad vardır; olay adı ya da olay türü yazılmaz.

- Her borsa kendi basınından okunur: Borsa İstanbul Türkçe, DAX Almanca, ötekiler İngilizce başlıktan.
- Türkiye'nin sektörleri Türkçe başlıktan ("TR/Banka"), ötekiler İngilizce başlıktan ("Banka") okunur.
- `market` ve `sector`: hissenin borsa ve sektör alanı; ekran o alanın olaylarını gösterir.
"""

from __future__ import annotations

import re

_STOCKS = r"(?:stocks?|shares?|equities)"
_MOVES = r"(?:rise|fall|drop|rally|tumble|slide|slip|plunge|surge|climb|gain|sink|jump|soar|slump|close|end|open|edge|dip|rebound|retreat)s?"
MARKETS = {  # alan → (basının dili, başlıktaki adları)
    "TR": ("tr", r"borsa istanbul\w*|\bbist(?: ?(?:100|30))?\b|^borsa(?:da|dan|nın|ya|yı|mız)?\b(?!.*(?:avrupa|asya|new york|londra|abd|wall|kripto|milan|mısır|ticaret bors))"),
    "US": ("en", rf"wall street|\bs&p ?500\b|\bnasdaq\b|\bdow jones\b|\bdow\b(?! inc)|\bu\.?s\.? (?:stocks|equities|stock market|stock futures)|\bstock futures\b|^stocks\b"
                 rf"|(?:: |\b(?:why|as|us|global|asian) )stocks {_MOVES}\b|stock market (?:today|news|crash|rally|sell)"),
    "DE": ("de", r"\bm?dax\b|deutsche[rn]? aktien(?:markt)?|aktien frankfurt"),
    "UK": ("en", r"\bftse ?(?:100|250)?\b|\b(?:uk|london) (?:stocks|shares|markets)\b"),
    "JP": ("en", r"\bnikkei\b|\btopix\b|\bjapan(?:ese|'s)? (?:stocks|shares)\b|\btokyo stocks\b"),
}
_EXCHANGE = {"BIST": "TR", "NYSE": "US", "NASDAQ": "US", "XETRA": "DE", "LSE": "UK", "TSE": "JP"}


def _named(english: str) -> str:
    return rf"\b(?:{english}) (?:{_STOCKS}|sector|industry)\b"


SECTORS = {  # sektör → (İngilizce adları, Türkçe adları)
    "Banka": (_named("banks?|banking|lenders?|regional banks?|financials?"), r"bankacılık (?:hisse|endeks|sektör)\w*|\bbanka hisse\w*"),
    "Havayolu": (_named("airlines?|aviation") + rf"|\bairlines (?:{_MOVES}|cancel|cut|warn|suspend|raise|halt|reroute|ground|avoid|resume)s?\b",
                 r"\bhavayolu (?:hisse|şirket|sektör)\w*|\bhavacılık (?:hisse|sektör)\w*"),
    "Yarı iletken": (_named("chips?|chipmakers?|semiconductors?|memory chips?") + r"|\bchipmakers?\b", r"\bçip (?:hisse|üretici|şirket|sektör)\w*|yarı iletken (?:hisse|sektör)\w*"),
    "Teknoloji": (_named("tech|technology|software|big tech|ai|megacap|cloud") + r"|\bmagnificent seven\b", r"teknoloji (?:hisse|endeks)\w*|yazılım hisse\w*"),
    "Savunma": (_named("defen[cs]e|aerospace|arms"), r"savunma (?:hisse|sektör)\w*|savunma sanayii (?:hisse|endeks)\w*"),
    "Otomotiv": (_named("auto|automotive|cars?|ev") + r"|\b(?:carmakers?|automakers?)\b", r"otomotiv (?:hisse|sektör|sanayi|üretici)\w*"),
    "Enerji": (_named("oil|oil and gas|energy") + r"|\boil majors\b|\brefiners\b", r"(?:petrol|enerji|rafineri) (?:hisse|sektör)\w*"),
    "Gayrimenkul": (_named("real estate|reits?|property|homebuilders?|homebuilding") + r"|\bhomebuilders?\b|\breits\b|\bhousing market\b",
                    r"\bgyo\b|gayrimenkul (?:hisse|sektör|endeks)\w*|konut (?:hisse|sektör|satış|kredi)\w*"),
    "İlaç": (_named("pharma|pharmaceuticals?|drug|biotech|healthcare") + r"|\bdrugmakers\b", r"ilaç (?:hisse|şirket|sektör)\w*|sağlık hisse\w*"),
    "Demir çelik": (_named("steel|aluminum|aluminium") + r"|\bsteelmakers?\b", r"(?:demir[- ]?çelik|çelik) (?:hisse|sektör|üretici|ihracat)\w*"),
    "Madencilik": (_named("mining|miners?|gold miners?|uranium|lithium|rare earths?") + r"|\bgold miners\b", r"maden(?:cilik)? (?:hisse|sektör)\w*"),
    "Perakende": (_named("retail|retailers?|luxury|grocery") + r"|\bretailers\b", r"perakende (?:hisse|sektör)\w*|market zincir\w*"),
    "Sigorta": (_named("insurance|insurers?") + r"|\binsurers\b", r"sigorta (?:hisse|şirket|sektör)\w*"),
    "Elektrik hizmetleri": (_named("utilit(?:y|ies)|power|nuclear|solar|renewables?|clean energy"), r"(?:elektrik|yenilenebilir enerji|güneş enerjisi) (?:hisse|üretici|dağıtım)\w*"),
    "Telekomünikasyon": (_named("telecoms?|telco") + r"|\btelecom operators\b", r"telekom(?:ünikasyon)? (?:hisse|sektör)\w*"),
    "Turizm": (_named("travel|hotels?|cruise|casino|tourism|leisure") + r"|\bcruise lines\b", r"turizm (?:hisse|sektör|gelir)\w*"),
    "Lojistik": (_named("shipping|freight|logistics|railroads?|trucking") + r"|\b(?:shipping lines|freight rates|shipping giants?)\b", r"(?:lojistik|denizcilik|nakliye) (?:hisse|sektör)\w*|\bnavlun\w*"),
    "Çimento": (_named("cement|construction|building materials?") + r"|\bcement makers\b", r"(?:çimento|inşaat) (?:hisse|sektör|maliyet)\w*"),
}
SECTOR_OF = {  # sembol listesindeki sektör adı → alan; yazılmayanın sektör haberi okunmaz
    **{name: name for name in SECTORS},
    "Finansal hizmetler": "Banka", "Aracı kurum": "Banka", "Borsa ve finansal hizmetler": "Banka", "Yarı iletken ekipmanı": "Yarı iletken", "Yazılım": "Teknoloji",
    "Teknoloji donanım": "Teknoloji", "Bilişim": "Teknoloji", "Bilişim hizmetleri": "Teknoloji", "İnternet": "Teknoloji", "Siber güvenlik": "Teknoloji",
    "Bulut altyapısı": "Teknoloji", "Veri depolama": "Teknoloji", "Havacılık ve savunma": "Savunma", "Havacılık ve uzay": "Savunma", "Savunma ve güvenlik": "Savunma",
    "Otomotiv parçaları": "Otomotiv", "Ticari araç": "Otomotiv", "Rafineri": "Enerji", "Petrokimya": "Enerji", "Enerji hizmetleri": "Enerji", "Konut inşaatı": "Gayrimenkul",
    "Biyoteknoloji": "İlaç", "Sağlık hizmetleri": "İlaç", "Tıbbi cihaz": "İlaç", "Metal sanayi": "Demir çelik", "Değerli metal": "Madencilik", "E-ticaret": "Perakende",
    "Giyim": "Perakende", "Elektrik üretimi": "Elektrik hizmetleri", "Elektrik ve gaz dağıtımı": "Elektrik hizmetleri", "Gaz dağıtımı": "Elektrik hizmetleri",
    "Denizcilik": "Lojistik", "İnşaat": "Çimento", "Yapı malzemeleri": "Çimento", "Çimento, cam ve seramik": "Çimento", "İnşaat malzemeleri": "Çimento",
    "İnşaat ve altyapı": "Çimento"}
# listedeki sektör adı fazla geniş ("Ulaştırma" hem havayolu hem demiryolu)
SYMBOLS = {**dict.fromkeys(("THYAO.IS", "PGSUS.IS", "TAVHL.IS", "CLEBI.IS", "FRA.DE", "AAL", "DAL", "LUV", "UAL"), "Havayolu"), **dict.fromkeys(("CCL", "NCLH", "RCL", "EXPE"), "Turizm"),
           **dict.fromkeys(("CSX", "UNP", "JBHT", "NSC", "ODFL", "PASEU.IS"), "Lojistik"), "HII": "Savunma"}
_MARKET = {area: (language, re.compile(names, re.I)) for area, (language, names) in MARKETS.items()}
_SECTOR = {language: {f"{prefix}{name}": re.compile(names[place], re.I) for name, names in SECTORS.items()}
           for language, prefix, place in (("en", "", 0), ("tr", "TR/", 1))}
# ucuz ön eleme: günde 200 bin başlığın onda dokuzu bu sözlerden hiçbirini taşımaz
_GATE = {"en": ("stock", "share", "equit", "sector", "industry", "market", "nasdaq", "s&p", "dow", "wall st", "ftse", "nikkei", "topix", "makers", "maker", "airlines",
                "refiners", "majors", "reits", "homebuilder", "retailers", "insurers", "operators", "lines", "freight", "shipping", "miners", "magnificent"),
         "tr": ("borsa", "bist", "hisse", "endeks", "sektör", "şirket", "üretici", "gyo", "konut", "zincir", "gelir", "ihracat", "sanayi", "dağıtım", "navlun", "maliyet"),
         "de": ("dax", "aktien")}


def find(language: str, title: str) -> list[str]:
    """Başlıkta adı geçen alanlar: önce borsa, sonra sektör."""
    title = title.replace("İ", "i")  # "BİST": küçük harfe çevrilince noktası ayrılır, söz tanınmaz
    low = title.lower()
    if not any(word in low for word in _GATE.get(language, ())):
        return []
    found = [area for area, (press, names) in _MARKET.items() if press == language and names.search(title)]
    return found + [area for area, names in _SECTOR.get(language, {}).items() if names.search(title)]


_MOVED = (r"\b(?:(?:drop|slip|dip|jump|climb|gain|surge|tumble|slide|plunge|soar|slump|sink|rebound|retreat|crash|rise|fall|rally|tank)(?:s|ped|ed|d|ping|ing)?|surging|tumbling|sliding"
          r"|plunging|rising|rallies|rallied|rose|fell|sank|slid|rout|sell-?offs?|lower|higher|(?:düş|yüksel|geril|çakıl)\w*|ralli\w*|değer ka(?:y|zan)\w*|kazandır\w*|kayıp\w*)\b")
_STOCKS_MOVED = re.compile(rf"(?=.*\b(?:stocks?|equities|hisse\w*|endeks\w*)\b).*{_MOVED}", re.I)
_SOON = re.compile(rf"(?:['’]\w+)?\W+(?:\w+\W+)?{_MOVED}", re.I)


def tells_move(area: str, title: str) -> bool:
    """Başlık sektörün fiyat hareketini anlatıyor mu: hisse sözü ile hareket, ya da sektörün adından hemen sonra hareket. "Emlak vergisi" ya da
    "bir çip şirketi ofis açtı" sektör olayı değildir."""
    if area not in find(language(area), title):
        return False
    return bool(_STOCKS_MOVED.search(title)) or any(
        re.search(_MOVED, name[0], re.I) or _SOON.match(title, name.end()) for name in _SECTOR[language(area)][area].finditer(title))


def language(area: str) -> str:
    return MARKETS[area][0] if area in MARKETS else "tr" if area.startswith("TR/") else "en"


def market(exchange: str) -> str | None:
    return _EXCHANGE.get(exchange)


def sector(symbol: str, exchange: str, name: str) -> str | None:
    area = SYMBOLS.get(symbol) or SECTOR_OF.get(name)
    return area and (f"TR/{area}" if market(exchange) == "TR" else area)
