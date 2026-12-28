"""Haber başlığında adı ya da işi geçen belirleyici kurum (G-1986). Kurumun sitesi okunmaz; basının onu anan başlığı tanınır.

- `name`: açık adı; büyük küçük harf ayırmaz. `code`: kısaltması; harfi harfine aranır ("Fed", "US" başka sözcüklerle karışmasın).
  İkisi de tek başına yeter.
- `loose`: başka anlama da gelen kısaltma ya da kurumun adını anmadan işini anlatan söz ("yıllık enflasyon"). `about` verildiyse ondan bir söz
  de geçmeli, `never` geçmemeli (EIA çevre raporu da olabilir, BOE ekran üreticisi, WGC başka bir kongre).
- `a_day`: günde en çok kaç başlığı saklanır.
- `language`: ad yalnız bu dilde o kurumdur (SPK Almancada tasarruf bankası).
"""

from __future__ import annotations

import re
from functools import lru_cache
from typing import NamedTuple


class Institution(NamedTuple):
    title: str
    name: str = ""
    code: str = ""
    loose: str = ""
    about: str = ""
    never: str = ""
    language: str = ""
    a_day: int = 30


# Türkçe başlıkta "Merkez Bankası"nın ya da enflasyonun Türkiye'nin olmadığını söyleyen ülke sözleri
_FOREIGN = (r"ABD|Amerika\w*|Avrupa|Avro|Euro|İngil\w+|Krallık|Japon\w*|İsviçre|Çin|Rus|Rusya|Azerbaycan|KKTC|Kıbrıs|Norveç|İsveç|Finlandiya|Kanada|Hindistan|Hint"
            r"|Avustralya|Avusturya|Zelanda|Kore|Brezilya|Mısır|Irak|İran|Ukrayna|Danimarka|Polonya|Macar\w*|Alman\w*|Fransa|Fransız|İtalya\w*|İspanya\w*|Portekiz"
            r"|Hollanda|Belçika|Yunan\w*|Lübnan|Suriye|Meksika|Endonezya|Arjantin|Şili|Kolombiya|Peru|İsrail|Pakistan|Afganistan|Afrika|Nijerya|Gana|Kenya|Etiyopya"
            r"|Venezuela|Tayland|Malezya|Filipinler|Vietnam|Singapur|Tayvan|Özbek\w*|Kazak\w*|Türkmenistan|Kırgız\w*|Gürcistan|Gürcü|Ermenistan|Bulgar\w*|Romanya"
            r"|Sırbistan|Çekya|Arabistan|Katar|Kuveyt|Libya|Tunus|Fas|Cezayir|Sudan|Yemen|Bangladeş|Lanka")
_NOT_TURKISH = rf"{_FOREIGN}|son|bir"  # "faizi artıran son merkez bankası"
_RATES = r"rates?\b|hik(?:e|es|ing)\b|\bcuts?\b|inflation|polic(?:y|ies)|zins|geldpolitik|faiz"
_US = r"\b(?:US|U\.S\.|USA|United States)"
_SANCTIONERS = r"(?:US|U\.S\.|USA|United States|Treasury|Washington|White House|Trump|Biden)"
_MONTHS = "ocak|şubat|mart|nisan|mayıs|haziran|temmuz|ağustos|eylül|ekim|kasım|aralık"

# G-1987: kurum anmadan emtia arzını ya da savaşı anlatan başlık. Tek tek olay ya da yer adı değil, her yıl yinelenen türler yazılır.
_GOODS = (r"\boil\b|crude|natural gas|natgas|\blng\b|\bgas (?:suppl|export|import|pipeline|field|flow|plant|deliver|transit|hub|output|production|shipment)|(?:halt|cut|stop|suspend|shut)\w* (?:off )?gas (?:to|for)\b|\bgas (?:für|nach|an)\b|\bgazı kes|diesel|gasoline|jet fuel|fuel (?:export|import|suppl)"
          r"|pipeline|refiner(?:y|ies)|\btankers?\b|nuclear plant|uranium|\bcoal\b|copper|alumini?um|bauxite|alumina|nickel|\bzinc\b|cobalt|lithium|gallium|germanium|antimony|graphite"
          r"|tungsten|rare.?earth|platinum|palladium|iron ore|fertili[sz]er|potash|wheat|\bcorn\b|soybean|\brice\b|\bsugar\b|cocoa|coffee|cotton|palm oil|\bgrains?\b|dockworker|port workers?"
          r"|\bports? (?:strike|closure)|red sea|suez|panama canal|hormuz|\bmetals\b|\b(?:gold|silver|tin|coal|diamond) (?:mines?|miners?)\b|(?:altın|gümüş|kömür|kalay) (?:maden|ocağ|ihrac)|kohle(?:mine|bergwerk|grube)|goldmine|\b(?:erd|roh)öl|\böl(?:s|es|preis\w*|markt|förder\w*|export\w*|liefer\w*|feld\w*|tanker\w*|pipeline\w*|raffinerie\w*|embargo|konzern\w*)?\b|erdgas|\bgas(?:lieferung|pipeline|leitung|export|speicher)|raffinerie|kupfer|weizen|getreide|seltene erden"
          r"|\bpetrol(?:ü|ün|e|de|den|cü\w*)?\b|pirinç|nikel|doğal ?gaz|boru hattı|rafineri|\bbakır(?!köy)|buğday|tahıl|nadir toprak|hürmüz|kızıldeniz|\bhormus")
_SUPPLY = (r"\bhalt(?:s|ed|ing)?\b|shut ?down|\bshuts?\b|shutter|suspen|outage|disrupt|force majeure|\bstrikes?\b|walkout|explosion|\bblasts?\b|\bfire at|\bfire (?:cuts|hits|halts|shuts)|attack"
           r"|sabotage|\bleaks?\b|spill|\bcollapse|flood|drought|\bfrost|hurricane|\bban(?:s|ned|ning)?\b|embargo|blockade|\bseiz|rerout|(?:ships?|shipping|tankers?|vessels?|carriers?)\b.{0,30}\bavoid|shortage|(?:cuts?|stops?|stopped) (?:off )?gas (?:to|for)\b"
           r"|supply (?:cut|crunch|squeeze|risk|concern|fear|warn|threat)|(?:output|production) cut|cuts? (?:oil |gas )?(?:output|production|suppl)"
           r"|\bclosures?\b|(?:mine|port|refinery|pipeline|plant|strait|field|terminal|canal|hormuz|red sea)s?\b.{0,30}\bclos(?:es?|ed|ing)\b|\bclos(?:es?|ed|ing)\b.{0,30}\b(?:mine|port|refinery|pipeline|plant|strait|field|terminal|canal|hormuz)"
           r"|(?:curb|restrict|limit|block|control)\w* .{0,40}(?:export|trade)|export (?:curb|control|restrict|quota|limit|tax)|stopp|ausfall|streik|angriff|geschlossen|exportverbot|verbiet\w* .{0,40}export|knappheit|verknapp|engpass|wird knapp|wildfire|waldbr[aä]nd"
           r"|durdu|kesinti|\bkes(?:ti|iyor|ildi|ecek)\b|\bgrev|saldırı|patlama|ihracat\w* (?:yasa|kısıt|durdur)|orman yangın|kapat|kapandı")
_STATES = (r"(?:the )?(?:israel|iran|iraq|syria|lebanon|yemen|gaza|qatar|saudi|ukrain|russia|kyiv|moscow|tehran|belarus|poland|taiwan|china|chinese|korea|india|pakistan|afghan|venezuel"
           r"|sudan|ethiopia|eritrea|congo|rwanda|libya|egypt|turkey|türkiye|azerbaijan|armenia|georgia|serbia|kosovo|japan|cuba|panama|greenland|nato|u\.?s\.? (?:base|troops|forces|navy))")
_TURKISH_STATES = r"(?:israil|iran|irak|suriye|lübnan|yemen|gazze|rusya|rus|ukrayna|kiev|moskova|tahran|abd|hamas|hizbullah|husi|çin|tayvan|hindistan|pakistan)"
_WAR = (rf"\b(?:{_STATES}\w*|u\.?s\.?)(?:'s)? (?:\w+ )?(?:strikes?|drones?|attacks?|missiles?|rockets?|forces|jets) .{{0,25}}\b(?:kill|hit|wound|injur|target|destroy|damag)|\battacks? on {_STATES}|\b{_STATES}\w*[ -]war\b|"
        rf"\b{_TURKISH_STATES}(?!l[ıiuü])\S* .{{0,40}}\b(?:saldırdı|vurdu|bombaladı|bombalıyor)|bombardier|\b(?:angriffe?|attacken?) auf (?:die )?(?:israel|iran|ukrain|kiew|russland|gaza|jemen|syrien|libanon)|"
        rf"\b(?:attacks?|strikes?|bombs?|bombed|bombards?|invades?|struck) {_STATES}|"
        r"missiles?\b|air ?strikes?\b|(?<!lightning )\bstrikes? on (?!(?:mon|tues|wednes|thurs|fri|satur|sun)day|(?:january|february|march|april|may|june|july|august|september|october|november|december)\b|\d|pay\b|the horizon)|drone (?:strike|attack)|\binva(?:sion|de[sd]?)\b|\btroops\b|ceasefire|cease-fire|\btruce\b|\bpeace (?:deal|talks|plan|agreement)|\bmutin|\bcoup\b"
        r"|martial law|mobili[sz]ation|\b(?:deadly|killed in|suicide) (?:blasts?|bombing)|naval blockade|warships?\b|shelling|state of emergency|declares? war|(?<!trade )(?<!price )(?<!tariff )\bwar\b.{0,30}(?:\bends?\b|\bended\b|\bending\b|\bover\b|\bbegins?\b|\bstarts?\b|\bescalat)"
        r"|nuclear (?:sites?|deal|test|weapons?|talks)|\bannex(?:es|ed|ation|ing)\b|separatist|raketen(?:angriff|beschuss)|\bkrieg(?:es|s)?\b|greift .{0,30}\ban\b|luftangriff|waffenruhe|waffenstillstand|einmarsch|putsch|mobilmachung|friedens(?:gespräch|abkommen|plan)"
        r"|\bfüze|hava saldırısı|ateşkes|\bişgal|askeri darbe|darbe (?:girişimi|yap|teşebbüs)|(?<!ticaret )(?<!fiyat )(?<!kanserle )(?<!karşı )\bsavaş(?:ı|a|ta|tan|ın)?\b|seferberlik|barış (?:görüşme|anlaşma|planı)|sıkıyönetim|nükleer (?:tesis|anlaşma|deneme|silah)")

INSTITUTIONS = {
    "emtia_arzi": Institution("Emtia arzı: kesinti, saldırı, grev, yasak, hava", loose=_GOODS, about=_SUPPLY, a_day=60,
                              never=r"petrol station|gas station|gas leak at|closing prices?|(?:house|home|apartment|school) (?:fire|explosion|blast)|(?:explosion|blast|fire|leak)\w* (?:at|in|near|outside) .{0,25}\b(?:house|homes?|apartments?|schools?)\b|(?:homes?|schools?) evacuated|(?:heart|panic|shark|asthma) attack|recipe|rice (?:university|cooker)|\bhair\b|cooking oil|gas main|coffee shop|energy drink|(?:petrol|akaryakıt|benzin) istasyon|tankstelle"),
    "savas": Institution("Savaş, ateşkes, darbe", loose=_WAR, a_day=40, never=r"world war (?:i|ii|1|2|one|two)\b|zweite[nr]? weltkrieg|war (?:film|movie|drama)|video game|star wars|\bnfl\b|\bnba\b"),
    # enerji, emtia
    "iea": Institution("Uluslararası Enerji Ajansı (IEA)", r"International Energy Agency|Internationalen? Energie-?agentur|Uluslararası Enerji Ajansı",
                       loose=r"\bIEA\b", never=r"\bIPC\b|\bCrPC\b|Evidence Act"),
    "opec": Institution("OPEC", r"\bOPEC"),
    "eia": Institution("ABD Enerji Bilgi İdaresi (EIA)", r"Energy Information Administration|Enerji Bilgi (?:İdaresi|Dairesi)", loose=r"\bEIA\b",
                       about=r"\boil\b|crude|\bgas\b|natgas|gasoline|fuel|petrol|diesel|\blng\b|inventor(?:y|ies)|stocks|stockpile|energy outlook|electricity|coal|ethanol|solar|henry hub|\bstok|erdgas|rohöl|energieausblick",
                       never=r"environment|horse|infectious|airport|cayman|assessment|\bapproval\b|clearance"),
    "wgc": Institution("Dünya Altın Konseyi", r"World[ -]Gold[ -]Council|Dünya Altın Konseyi|Weltgoldrat", loose=r"\bWGC\b",
                       about=r"\bgold|bullion|jewel|altın|central banks"),
    "usda": Institution("ABD Tarım Bakanlığı (USDA)", code=r"\bWASDE\b", loose=r"\bUSDA\b|(?:US|U\.S\.) Department of Agriculture|ABD Tarım Bakanlığı",
                        about=r"\bcrops?\b|\bcorn\b|soy|wheat|cotton|grains?\b|\brice\b|acreage|\bacres\b|harvest|supply and demand|export sales|cattle|\bhogs?\b|weizen|\bmais\b|buğday|mısır|hububat",
                        never=r"\bloans?\b|recall|grants?\b|awards?\b|insurance|disaster|stamps"),
    "lme": Institution("Londra Metal Borsası (LME)", r"London Metal Exchange|Londra Metal Borsası", loose=r"\bLME\b",
                       about=r"nickel|copper|alumini?um|\bzinc\b|\btin\b|\blead\b|metals?\b|kupfer|bakır|nikel", never=r"LME\. Prices for|inventory (?:reduced|increased) by"),
    "fao": Institution("BM Gıda ve Tarım Örgütü (FAO)", loose=r"\bFAO\b", about=r"price|\bindex|cereal|fiyat|endeks|preis"),
    # merkez bankaları
    "fed": Institution("Fed", r"Federal Reserve|\bUS-Notenbank|\b(?:ABD|Amerikan?) Merkez Bankası", r"\bFOMC\b", loose=r"\bF(?:ed|ED)\b",
                       never=r"\bfed up\b|\bFed Cup\b|\b(?:grass|spoon|corn|well|force|breast|bottle|milk)[- ]fed\b"),
    "ecb": Institution("Avrupa Merkez Bankası (ECB)", r"European Central Bank\b|Europäische[nr]? Zentralbank|Avrupa Merkez Bankası|\bLagarde\b", r"\bEZB\b", loose=r"\bECB\b",
                       never=r"cricket|\bAshes\b|\bStokes\b|McCullum|The Hundred"),
    "tcmb": Institution("TCMB", rf"(?:^|[^\w\s']\s*|(?<![\w'])(?!(?:{_NOT_TURKISH})\b)[\w']+ )Merkez Bankası|\b(?:turkish|turkey's|türkiye's|turkiye's) central bank|türkische[nr]? (?:Zentral|Noten)bank",
                        r"\bTCMB\b"),
    "boe": Institution("İngiltere Merkez Bankası", r"Bank of England|\bİngil(?:tere|iz) Merkez Bankası",
                       r"^(?!.*(?i:school|district|teacher|education|superintendent|meal)).*\bBoE\b", loose=r"\bBOE\b", about=rf"{_RATES}|sterling|\bpound\b|gilts?\b|bailey",
                       never=r"\bschool|\bdistrict|teacher"),
    "boj": Institution("Japonya Merkez Bankası", r"Bank of Japan|\bJapon(?:ya)? Merkez Bankası|Bank von Japan|\bJapan(?:'s|ese)? central bank", r"\bB[Oo]J\b"),
    "snb": Institution("İsviçre Merkez Bankası", r"^(?!.*(?:NYSE|NASDAQ|\$[A-Z]{1,5}\b|(?:shares|stakes?|position|holdings?) (?:in|of)\b)).*(?:Swiss (?:National|central) Bank|Schweizerische[nr]? Nationalbank)|İsviçre Merkez Bankası",
                       loose=r"\bSNB\b",
                       about=rf"{_RATES}|franc\b|franken|jordan|schlegel|devisen|credit suisse|\bubs\b|gewinn|verlust|\bloss\b|\bprofit\b",
                       never=r"\$[A-Z]{1,5}\b|(?:NYSE|NASDAQ|OTC\w*):|AKTIEN News|sight deposits|(?:shares|stakes?|position|holdings?) (?:in|of) "),
    "pboc": Institution("Çin Merkez Bankası", loose=r"\bPB[Oo]C\b|People's Bank of China|(?:China's|Chinese) central bank|Chinas (?:Zentral|Noten)bank|Çin Merkez Bankası",
                        never=r"reference rate|central rate|mid-?point|yuan fix|\bfixing\b|bills in Hong Kong|commemorative"),
    "bis": Institution("Uluslararası Ödemeler Bankası (BIS)", r"Bank for International Settlements|Bank für Internationalen Zahlungsausgleich|Uluslararası Ödemeler Bankası"),
    # dünya ekonomisi
    "imf": Institution("IMF", r"International Monetary Fund", r"\bIMF\b", loose=r"\bIWF\b", never=r"weightlift|gewichtheb|halter|grand prix"),
    "dunya_bankasi": Institution("Dünya Bankası", r"\bWorld Bank\b|\bWeltbank\b|Dünya Bankası"),
    "oecd": Institution("OECD", code=r"\bOECD\b"),
    "wto": Institution("Dünya Ticaret Örgütü (WTO)", r"World Trade Organi[sz]ation|Welthandelsorganisation|Dünya Ticaret Örgütü", loose=r"\bWTO\b", never=r"NASDAQ:"),
    "kredi_notu": Institution("Moody's, Fitch, S&P (ülke ve kredi notu)", loose=r"\bMoody'?s\b|\bFitch\b|\bS&P Global\b|Standard & Poor|\b(?:[Kk]redi|KREDİ) (?:[Nn]ot|NOT)\w*",
                              about=r"credit rating|sovereign|downgrad|upgrad|outlook|\brating|bonität|kreditwürdigkeit|derecelendirme|not artır|not indir|notu|görünüm|büyüme|\bgdp\b|econom|default",
                              never=r"Abercrombie|(?:NYSE|NASDAQ):|findeks|kredi notu (?:nasıl|nedir|sorgula|kaç)|bankadan kredi|kredi çek"),
    # ABD
    "abd_verileri": Institution("ABD enflasyon ve istihdam verisi (BLS)", r"Bureau of Labor Statistics|\bnon-?farm payrolls?\b",
                                r"\bBLS\b"
                                rf"|{_US}(?i:(?:'s)? (?:[\w-]+ ){{0,3}}(?:inflation|CPI|consumer prices?|unemployment|jobless|payrolls?|jobs report|job growth)\b)"
                                rf"|{_US}(?i: (?:economy |employers )?(?:adds?|added|gain(?:s|ed)?|los(?:t|es)) .{{0,20}}jobs\b)"
                                r"|\bUS-(?:Inflation|Verbraucherpreis|Arbeitsmarkt|Arbeitslosen|Job)"
                                r"|\bABD(?i:(?:'\w+)? (?:\w+ ){0,3}(?:enflasyon|tarım dışı|tüfe|istihdam|işsizlik))",
                                loose=r"\b[Jj]obs report\b|\b[Pp]ayrolls\b", never=r"\b(?:NI|UK|AUD|Australia\w*|Canad\w+|Northern Ireland)\b"),
    "abd_yaptirim": Institution("ABD yaptırımları (Hazine, OFAC)", code=(
        rf"\bOFAC\b|\b{_SANCTIONERS}(?i:\b.{{0,60}}\b(?:sanction(?:s|ed|ing)?|blacklists?|sanktion\w*)\b)|(?i:\bsanctions?\b.{{0,60}}\b(?:by|from) (?:the )?){_SANCTIONERS}"
        rf"|(?i:\bsanctions?\b.{{0,60}} )(?:US|U\.S\.) Treasury|\bSanktionen .{{0,40}}(?:\bUSA\b|Trump)|\bUS-Sanktion|\bABD\b(?i:.{{0,60}}yaptırım)")),
    # başka ülkelerin karşı adımları da buradadır: fiyatı aynı biçimde oynatır
    "gumruk": Institution("Gümrük vergileri (ABD ve karşılıkları)", r"\bU\.?S\.? trade representative|\b(?:Trump\S*|import|retaliatory|reciprocal)\b.{0,60}\btariffs?\b|\w*zölle[n]?\b|\bzoll(?:streit|krieg|politik)|gümrük vergi",
                          r"\bUSTR\b", loose=r"\b(?:[Tt]ariffs?|TARIFFS?)\b",
                          never=r"\b(?:power|electricity|water|energy|feed-in|mobile|telecom|prepaid|smart|gas|taxi|bus) tariffs?\b|\bNEPRA\b|\bDISCOs?\b"),
    "ihracat_kisiti": Institution("İhracat kısıtları (ABD, Çin ve ötekiler)",
                                  r"Bureau of Industry and Security|US-Handelsministerium|ABD Ticaret Bakanlığı|\bexport (?:controls?|curbs?|restrictions?)\b|Exportkontrollen|ihracat (?:kısıt|kontrol)",
                                  r"\b(?:US|U\.S\.) Commerce Department"),
    "ftc": Institution("ABD Rekabet Kurumu (FTC)", r"Federal Trade Commission", loose=r"\bFTC\b", never=r"FTC Solar|FTCI"),
    # Avrupa
    "ab_komisyon": Institution("Avrupa Komisyonu ve AB kararları", r"European Commission|EU-Kommission|Europäische[nr]? Kommission|Avrupa Komisyonu|\bEU-Sanktion",
                               r"\bEU\b(?i:.{0,40}\bsanctions?\b)|\bEU (?:leaders |countries |to )?(?:agrees?|bans?|embargo)\b|\bAB\b(?i:.{0,40}yaptırım)"),
    # Türkiye
    "tuik": Institution("TÜİK", r"Türkiye İstatistik Kurumu|\b(?:turkey|türkiye|turkiye|turkish)(?:'s)? (?:\w+ ){0,2}inflation|\binflation in (?:turkey|türkiye|turkiye|der türkei)|türkische inflation",
                        r"\bTÜİK\b|\bTUİK\b",
                        loose=r"\bTÜFE\b|(?i:\benflasyon (?:rakam|oran|veri)\w*|\b(?:yıllık|aylık) enflasyon|\benflasyon\w* (?:açıkland|belli)"
                              rf"|\b(?:{_MONTHS})(?: ayı)? enflasyon\w*|\benflasyon\w* (?:{_MONTHS}))",
                        never=rf"\b(?:{_FOREIGN})\b"),
    "bddk": Institution("BDDK", r"Bankacılık Düzenleme ve Denetleme", r"\bBDDK\b"),
    "spk": Institution("SPK", r"Sermaye Piyasası Kurulu", r"\bSPK\b", language="tr"),
    "rekabet": Institution("Rekabet Kurumu", loose=r"\b(?i:Rekabet Kur(?:umu|ulu))", never=rf"\b(?:{_FOREIGN}) Rekabet", language="tr"),
    "epdk": Institution("EPDK", r"Enerji Piyasası Düzenleme Kurumu", r"\bEPDK\b"),
}


_SUBJECTS = ("emtia_arzi", "savas")  # kısaltma değil düz söz: büyük küçük harf ayırmaz


@lru_cache(maxsize=1)
def _patterns() -> tuple[re.Pattern[str], dict[str, tuple[re.Pattern[str] | None, ...]]]:
    each, every = {}, []
    for key, it in INSTITUTIONS.items():
        sure = [part for part in (it.name and f"(?i:{it.name})", it.code) if part]
        every += [*sure, *filter(None, [f"(?i:{it.loose})" if key in _SUBJECTS else it.loose])]
        each[key] = tuple(re.compile(part, flags) if part else None
                          for part, flags in (("|".join(sure), 0), (it.loose, re.IGNORECASE if key in _SUBJECTS else 0), (it.about, re.IGNORECASE), (it.never, re.IGNORECASE)))
    return re.compile("|".join(f"(?:{part})" for part in every)), each


def find(title: str, language: str) -> list[str]:
    """Başlığın andığı kurumlar (`INSTITUTIONS` anahtarları)."""
    any_name, each = _patterns()
    title = title.replace("’", "'").replace("‘", "'")
    if not any_name.search(title):
        return []
    return [key for key, (sure, loose, about, never) in each.items()
            if INSTITUTIONS[key].language in ("", language)
            and (sure and sure.search(title)
                 or loose and loose.search(title) and (not about or about.search(title)) and not (never and never.search(title)))]
