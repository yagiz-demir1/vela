"""Hazır stratejiler (G-129, G-200): klasik stratejiler Python koduyla, editöre açılmak için.

Web ekranında strateji Python koduyla yazılır. İlk beş şablon eski çekirdekteki yerleşik stratejilerin (G-014 … G-016,
G-038) kurallarını ve varsayılan parametrelerini (`vela.forward.journal.DEFAULT_PARAMS`) taşır; testler aynı
pozisyonları verdiklerini sınar (`tests/test_templates.py`).

G-200: şablonlar türe göre gruplanır ve her şablon parametrelerini tanımlar (ad, etiket, varsayılan, sınırlar).
Arayüz bu tanımlarla bir form çizer; `render_code` formdaki sayıları koddaki `parametreler={...}` sözlüğüne yazar.
Böylece kullanıcı kod yazmadan sayıları değiştirip test eder. Metinler kuralı anlatır; yatırım tavsiyesi değildir.
Parametreler koddaki sözlükte durduğu için "Parametre arama" onları ızgarada da dener.

G-1642: her şablonun `rules` alanı aynı stratejinin kural kurucudaki koşullarıdır (varsayılan sayılarla). "Kalıplarla
backtest" onları forma yazar, kullanıcı koşul ekler ya da değiştirir; koddaki stratejiyle aynı pozisyonu verdikleri
testle sınanır.
"""

import re

GROUPS = ("Trend takibi", "Ortalamaya dönüş", "Momentum", "Kırılım")  # menüdeki sıra: ilk görünüş


def _p(key: str, label: str, default, low, high) -> dict:
    """Bir parametre tanımı: koddaki ad, formdaki etiket, varsayılan, en küçük ve en büyük değer."""
    return {"key": key, "label": label, "default": default, "min": low, "max": high}


def _s(name: str, column: str | None = None, lag: int = 0, **params) -> dict:
    """Kural kurucudaki bir seri (`rules_to_code` biçimi)."""
    return {"name": name, "params": params, "column": column, "lag": lag}


def _r(left: dict, op: str, right) -> dict:
    return {"left": left, "op": op, "right": right}


def _above(left: dict, right) -> dict:
    """Üstündeyken içeride, değilken nakitte (ayrı çıkış koşulu yok)."""
    return {"entry": [_r(left, ">", right)], "exit": None}


_CLOSE = _s("close")

TEMPLATES = [
    {
        "key": "ortalama-kesisimi",
        "title": "Ortalama kesişimi (50/200)",
        "group": "Trend takibi",
        "description": "Kısa ortalama uzun ortalamanın üstündeyken içeride, altına inince nakitte.",
        "how": "Kısa vadeli ortalama uzun vadeli ortalamanın üstüne çıkınca pozisyon açılır, altına inince kapanır.",
        "weak": "Yatay piyasada sık yön değiştirir; geç girer, geç çıkar.",
        "params": [_p("hizli", "Kısa ortalama (gün)", 50, 2, 400), _p("yavas", "Uzun ortalama (gün)", 200, 3, 500)],
        "order": [("hizli", "yavas", "Kısa ortalama uzun ortalamadan kısa olmalı.")],
        "rules": _above(_s("sma", window=50), _s("sma", window=200)),
        "code": '''# Hazır strateji: ortalama kesişimi (altın kesişim / ölüm kesişimi).
# Kısa ortalama uzun ortalamanın üstündeyken içeride, altına inince nakitte.

@strateji(ad="Ortalama kesişimi", parametreler={"hizli": 50, "yavas": 200})
def ortalama_kesisimi(f, g, p):
    yukarida = g.sma(p.hizli) > g.sma(p.yavas)
    return yukarida, ~yukarida
''',
    },
    {
        "key": "rsi-donusu",
        "title": "RSI dönüşü (30/70)",
        "group": "Ortalamaya dönüş",
        "description": "RSI 30'un altına inince pozisyon açılır, 70'in üstüne çıkınca kapanır.",
        "how": "RSI fiyatın son dönemdeki yükseliş ve düşüş gücünü 0–100 arasında ölçer. Düşük değer sert düşüşten sonra toparlanma beklentisiyle kullanılır.",
        "weak": "Güçlü düşüş trendinde RSI uzun süre düşük kalır; pozisyon zararla taşınabilir.",
        "params": [_p("pencere", "RSI penceresi (gün)", 14, 2, 100), _p("alt", "Alt eşik", 30, 1, 50),
                   _p("ust", "Üst eşik", 70, 50, 99)],
        "order": [("alt", "ust", "Alt eşik üst eşikten küçük olmalı.")],
        "rules": {"entry": [_r(_s("rsi", window=14), "<", 30)], "exit": [_r(_s("rsi", window=14), ">", 70)]},
        "code": '''# Hazır strateji: RSI dönüşü (ortalamaya dönüş).
# RSI aşırı satım bölgesine inince pozisyon açılır, aşırı alım bölgesine çıkınca kapanır; arada pozisyon korunur.

@strateji(ad="RSI dönüşü", parametreler={"pencere": 14, "alt": 30, "ust": 70})
def rsi_donusu(f, g, p):
    r = g.rsi(p.pencere)
    return r < p.alt, r > p.ust
''',
    },
    {
        "key": "momentum-12-1",
        "title": "Momentum 12-1",
        "group": "Momentum",
        "description": "Son bir yılın getirisi (son ay hariç) pozitifse içeride, değilse nakitte.",
        "how": "Son 12 ayın getirisine bakar; en son ay kısa vadeli geri dönüşler yüzünden hesaba katılmaz.",
        "weak": "Ani trend dönüşlerinde (kriz sonrası toparlanma gibi) geç kalır.",
        "params": [_p("geriye", "Geriye bakış (gün)", 252, 20, 756), _p("atla", "Atlanan son günler", 21, 0, 126)],
        "order": [("atla", "geriye", "Atlanan günler geriye bakıştan az olmalı.")],
        "rules": _above(_s("momentum_12_1", long=252, short=21), 0),
        "code": '''# Hazır strateji: momentum 12-1 (zaman serisi momentumu).
# Son 252 işlem gününün getirisi, son 21 gün hariç tutularak ölçülür; pozitifse içeride, değilse nakitte.

@strateji(ad="Momentum 12-1", parametreler={"geriye": 252, "atla": 21})
def momentum_12_1(f, g, p):
    getiri = f.close.shift(p.atla) / f.close.shift(p.geriye) - 1
    pozitif = getiri > 0
    return pozitif, ~pozitif
''',
    },
    {
        "key": "bollinger-kirilimi",
        "title": "Bollinger kırılımı (20, 2)",
        "group": "Kırılım",
        "description": "Fiyat üst bandı aşınca pozisyon açılır, orta bandın altına inince kapanır.",
        "how": "Bollinger bantları ortalamanın iki standart sapma üstü ve altıdır. Üst bandın aşılması yeni bir trendin başlangıcı olarak okunur.",
        "weak": "Yalancı kırılımlarda (fiyat bandı aşıp hemen geri döner) küçük zararlar birikir.",
        "params": [_p("pencere", "Pencere (gün)", 20, 5, 200), _p("k", "Bant genişliği (sapma)", 2.0, 0.5, 4.0)],
        "order": [],
        "rules": {"entry": [_r(_CLOSE, ">", _s("bollinger", "upper", window=20, k=2.0))],
                  "exit": [_r(_CLOSE, "<", _s("bollinger", "mid", window=20, k=2.0))]},
        "code": '''# Hazır strateji: Bollinger kırılımı (trend başlangıcı).
# Kapanış üst bandın üstüne çıkınca pozisyon açılır, orta bandın (ortalama) altına inince kapanır.

@strateji(ad="Bollinger kırılımı", parametreler={"pencere": 20, "k": 2.0})
def bollinger_kirilimi(f, g, p):
    bant = g.bollinger(p.pencere, p.k)
    return f.close > bant["upper"], f.close < bant["mid"]
''',
    },
    {
        "key": "macd",
        "title": "MACD (12, 26, 9)",
        "group": "Trend takibi",
        "description": "MACD çizgisi sinyal çizgisinin üstündeyken içeride, altındayken nakitte.",
        "how": "MACD iki üstel ortalamanın farkıdır; sinyal çizgisi bu farkın ortalamasıdır. Fark hızlanınca pozisyon açılır.",
        "weak": "Yatay piyasada çok sık işlem yapar; maliyetler sonucu aşındırır.",
        "params": [_p("hizli", "Hızlı ortalama (gün)", 12, 2, 100), _p("yavas", "Yavaş ortalama (gün)", 26, 3, 200),
                   _p("sinyal", "Sinyal ortalaması (gün)", 9, 2, 50)],
        "order": [("hizli", "yavas", "Hızlı ortalama yavaş ortalamadan kısa olmalı.")],
        "rules": _above(_s("macd", "macd", fast=12, slow=26, signal=9), _s("macd", "signal", fast=12, slow=26, signal=9)),
        "code": '''# Hazır strateji: MACD.
# MACD çizgisi sinyal çizgisinin üstündeyken içeride, altına inince nakitte.

@strateji(ad="MACD", parametreler={"hizli": 12, "yavas": 26, "sinyal": 9})
def macd(f, g, p):
    m = g.macd(p.hizli, p.yavas, p.sinyal)
    yukarida = m["macd"] > m["signal"]
    return yukarida, ~yukarida
''',
    },
    # --- G-200: yeni şablonlar ---------------------------------------------------------------
    {
        "key": "ema-kesisimi",
        "title": "Üstel ortalama kesişimi (20/50)",
        "group": "Trend takibi",
        "description": "Kısa üstel ortalama uzun üstel ortalamanın üstündeyken içeride, altına inince nakitte.",
        "how": "Basit ortalama kesişimiyle aynı fikir; üstel ortalama son günlere daha çok ağırlık verdiği için daha erken döner.",
        "weak": "Erken dönmenin bedeli daha çok yanlış dönüştür; yatay piyasada işlem sayısı artar.",
        "params": [_p("hizli", "Kısa ortalama (gün)", 20, 2, 200), _p("yavas", "Uzun ortalama (gün)", 50, 3, 400)],
        "order": [("hizli", "yavas", "Kısa ortalama uzun ortalamadan kısa olmalı.")],
        "rules": _above(_s("ema", window=20), _s("ema", window=50)),
        "code": '''# Hazır strateji: üstel ortalama kesişimi.
# Kısa üstel ortalama uzunun üstündeyken içeride, altına inince nakitte.

@strateji(ad="Üstel ortalama kesişimi", parametreler={"hizli": 20, "yavas": 50})
def ema_kesisimi(f, g, p):
    yukarida = g.ema(p.hizli) > g.ema(p.yavas)
    return yukarida, ~yukarida
''',
    },
    {
        "key": "supertrend",
        "title": "Supertrend (10, 3)",
        "group": "Trend takibi",
        "description": "Kapanış Supertrend çizgisinin üstündeyken içeride, altına inince nakitte.",
        "how": "Supertrend, fiyatın oynaklığına (ATR) göre fiyatın altında ya da üstünde ilerleyen bir izleyen durdurma çizgisidir.",
        "weak": "Çarpan küçükse sık çıkar; büyükse düşüşün büyük kısmını taşır.",
        "params": [_p("pencere", "ATR penceresi (gün)", 10, 2, 100), _p("carpan", "ATR çarpanı", 3.0, 0.5, 10.0)],
        "order": [],
        "rules": _above(_CLOSE, _s("supertrend", window=10, mult=3.0)),
        "code": '''# Hazır strateji: Supertrend takibi.
# Kapanış Supertrend çizgisinin üstündeyken içeride, altına inince nakitte.

@strateji(ad="Supertrend", parametreler={"pencere": 10, "carpan": 3.0})
def supertrend_takibi(f, g, p):
    cizgi = g.supertrend(p.pencere, p.carpan)
    return f.close > cizgi, f.close < cizgi
''',
    },
    {
        "key": "adx-trend",
        "title": "ADX trend filtresi (14, 25)",
        "group": "Trend takibi",
        "description": "Trend güçlü (ADX eşiğin üstünde) ve yukarı yönlüyse pozisyon açılır, yön aşağı dönünce kapanır.",
        "how": "ADX trendin gücünü ölçer, yönünü değil. Yönü +DI ve −DI karşılaştırması verir. Zayıf trendde işlem açılmaz.",
        "weak": "ADX gecikmeli bir göstergedir; trendin ilk kısmını kaçırır.",
        "params": [_p("pencere", "Pencere (gün)", 14, 2, 100), _p("esik", "ADX eşiği", 25, 5, 60)],
        "order": [],
        "rules": {"entry": [_r(_s("adx", "adx", window=14), ">", 25),
                            _r(_s("adx", "plus_di", window=14), ">", _s("adx", "minus_di", window=14))],
                  "exit": [_r(_s("adx", "plus_di", window=14), "<", _s("adx", "minus_di", window=14))]},
        "code": '''# Hazır strateji: ADX trend filtresi.
# ADX eşiğin üstünde (güçlü trend) ve +DI −DI'nin üstündeyse pozisyon açılır; +DI −DI'nin altına inince kapanır.

@strateji(ad="ADX trend filtresi", parametreler={"pencere": 14, "esik": 25})
def adx_trend(f, g, p):
    a = g.adx(p.pencere)
    yukari = a["plus_di"] > a["minus_di"]
    return (a["adx"] > p.esik) & yukari, a["plus_di"] < a["minus_di"]
''',
    },
    {
        "key": "parabolik-sar",
        "title": "Parabolik SAR (0,02 / 0,2)",
        "group": "Trend takibi",
        "description": "Kapanış SAR noktalarının üstündeyken içeride, altına inince nakitte.",
        "how": "Parabolik SAR, trend sürdükçe fiyata hızlanarak yaklaşan bir durdurma noktasıdır.",
        "weak": "Yatay piyasada noktalar sık yer değiştirir; çok işlem yapar.",
        "params": [_p("adim", "Hızlanma adımı", 0.02, 0.005, 0.1), _p("azami", "En büyük hızlanma", 0.2, 0.05, 0.5)],
        "order": [("adim", "azami", "Hızlanma adımı en büyük hızlanmadan küçük olmalı.")],
        "rules": _above(_CLOSE, _s("psar", step=0.02, max_step=0.2)),
        "code": '''# Hazır strateji: Parabolik SAR takibi.
# Kapanış SAR'ın üstündeyken içeride, altına inince nakitte.

@strateji(ad="Parabolik SAR", parametreler={"adim": 0.02, "azami": 0.2})
def parabolik_sar(f, g, p):
    sar = g.psar(p.adim, p.azami)
    return f.close > sar, f.close < sar
''',
    },
    {
        "key": "bollinger-donusu",
        "title": "Bollinger dönüşü (20, 2)",
        "group": "Ortalamaya dönüş",
        "description": "Kapanış alt bandın altına inince pozisyon açılır, orta banda dönünce kapanır.",
        "how": "Fiyatın ortalamadan iki standart sapma uzaklaşmasının çoğu zaman geçici olduğu varsayımına dayanır.",
        "weak": "Sert düşüşte fiyat bandın altında kalmaya devam edebilir; zarar kesme ile birlikte denenmeli.",
        "params": [_p("pencere", "Pencere (gün)", 20, 5, 200), _p("k", "Bant genişliği (sapma)", 2.0, 0.5, 4.0)],
        "order": [],
        "rules": {"entry": [_r(_CLOSE, "<", _s("bollinger", "lower", window=20, k=2.0))],
                  "exit": [_r(_CLOSE, ">", _s("bollinger", "mid", window=20, k=2.0))]},
        "code": '''# Hazır strateji: Bollinger dönüşü (ortalamaya dönüş).
# Kapanış alt bandın altına inince pozisyon açılır, orta bandın (ortalama) üstüne çıkınca kapanır.

@strateji(ad="Bollinger dönüşü", parametreler={"pencere": 20, "k": 2.0})
def bollinger_donusu(f, g, p):
    bant = g.bollinger(p.pencere, p.k)
    return f.close < bant["lower"], f.close > bant["mid"]
''',
    },
    {
        "key": "stokastik-donusu",
        "title": "Stokastik dönüşü (14, 3, 20/80)",
        "group": "Ortalamaya dönüş",
        "description": "Stokastik %K 20'nin altına inince pozisyon açılır, 80'in üstüne çıkınca kapanır.",
        "how": "Stokastik, kapanışın son günlerin en düşük ile en yüksek fiyatı arasında nerede durduğunu 0–100 arasında gösterir.",
        "weak": "Trendli piyasada uzun süre uç bölgede kalır; RSI dönüşüyle aynı zayıflığı taşır.",
        "params": [_p("pencere", "%K penceresi (gün)", 14, 2, 100), _p("yumusatma", "%D yumuşatma (gün)", 3, 1, 20),
                   _p("alt", "Alt eşik", 20, 1, 50), _p("ust", "Üst eşik", 80, 50, 99)],
        "order": [("alt", "ust", "Alt eşik üst eşikten küçük olmalı.")],
        "rules": {"entry": [_r(_s("stochastic", "k", k=14, d=3), "<", 20)],
                  "exit": [_r(_s("stochastic", "k", k=14, d=3), ">", 80)]},
        "code": '''# Hazır strateji: Stokastik dönüşü (ortalamaya dönüş).
# %K alt eşiğin altına inince pozisyon açılır, üst eşiğin üstüne çıkınca kapanır; arada pozisyon korunur.

@strateji(ad="Stokastik dönüşü", parametreler={"pencere": 14, "yumusatma": 3, "alt": 20, "ust": 80})
def stokastik_donusu(f, g, p):
    s = g.stochastic(p.pencere, p.yumusatma)
    return s["k"] < p.alt, s["k"] > p.ust
''',
    },
    {
        "key": "donchian-kirilimi",
        "title": "Donchian kırılımı (20/10)",
        "group": "Kırılım",
        "description": "Kapanış son 20 günün en yükseğini aşınca pozisyon açılır, son 10 günün en düşüğünün altına inince kapanır.",
        "how": "Kanal, önceki günlerin en yüksek ve en düşük fiyatıdır (bugün hariç). Yeni zirve trendin sürdüğü şeklinde okunur.",
        "weak": "Yalancı kırılımlarda küçük zararlar birikir; kazancın çoğu az sayıdaki uzun trendden gelir.",
        "params": [_p("giris", "Giriş kanalı (gün)", 20, 2, 250), _p("cikis", "Çıkış kanalı (gün)", 10, 2, 250)],
        "order": [],
        "rules": {"entry": [_r(_CLOSE, ">", _s("donchian", "upper", lag=1, window=20))],
                  "exit": [_r(_CLOSE, "<", _s("donchian", "lower", lag=1, window=10))]},
        "code": '''# Hazır strateji: Donchian kırılımı (kanal kırılımı).
# Kapanış önceki 20 günün en yükseğini aşınca pozisyon açılır, önceki 10 günün en düşüğünün altına inince kapanır.
# shift(1): kanal bugünü içermez, sadece önceki günlerden hesaplanır.

@strateji(ad="Donchian kırılımı", parametreler={"giris": 20, "cikis": 10})
def donchian_kirilimi(f, g, p):
    ust = g.donchian(p.giris)["upper"].shift(1)
    alt = g.donchian(p.cikis)["lower"].shift(1)
    return f.close > ust, f.close < alt
''',
    },
    {
        "key": "keltner-kirilimi",
        "title": "Keltner kırılımı (20, 2)",
        "group": "Kırılım",
        "description": "Kapanış Keltner kanalının üstüne çıkınca pozisyon açılır, orta çizginin altına inince kapanır.",
        "how": "Keltner kanalı üstel ortalamanın iki ATR üstü ve altıdır. Bollinger'e benzer ama genişliği oynaklıkla (ATR) ölçer.",
        "weak": "Yalancı kırılımlarda küçük zararlar birikir.",
        "params": [_p("pencere", "Ortalama (gün)", 20, 5, 200), _p("carpan", "ATR çarpanı", 2.0, 0.5, 5.0)],
        "order": [],
        "rules": {"entry": [_r(_CLOSE, ">", _s("keltner", "upper", window=20, atr_window=10, mult=2.0))],
                  "exit": [_r(_CLOSE, "<", _s("keltner", "mid", window=20, atr_window=10, mult=2.0))]},
        "code": '''# Hazır strateji: Keltner kırılımı.
# Kapanış üst kanalın üstüne çıkınca pozisyon açılır, orta çizginin altına inince kapanır. ATR penceresi 10 gün.

@strateji(ad="Keltner kırılımı", parametreler={"pencere": 20, "carpan": 2.0})
def keltner_kirilimi(f, g, p):
    kanal = g.keltner(p.pencere, 10, p.carpan)
    return f.close > kanal["upper"], f.close < kanal["mid"]
''',
    },
]

_BY_KEY = {item["key"]: item for item in TEMPLATES}
_PARAMS_LITERAL = re.compile(r"parametreler=\{[^}]*\}")


def template_list() -> list[dict]:
    """API için: her şablonun anahtarı, başlığı, grubu, açıklamaları, parametre tanımları ve kodu."""
    return [{k: v for k, v in item.items() if k != "order"} for item in TEMPLATES]


def render_code(key: str, values: dict) -> str:
    """Şablonun kodunu verilen parametrelerle döndürür; verilmeyen parametre varsayılanında kalır.

    Değerler sınırların dışındaysa, bilinmeyen bir parametre verilirse ya da sıra kuralı (ör. kısa ortalama
    uzundan kısa) bozulursa Türkçe ValueError. Tam sayı parametresine verilen kesirli sayı yuvarlanır.
    """
    item = _BY_KEY.get(key)
    if item is None:
        raise ValueError(f"Bilinmeyen hazır strateji: {key}")
    known = {p["key"]: p for p in item["params"]}
    unknown = sorted(set(values) - set(known))
    if unknown:
        raise ValueError(f"Bilinmeyen parametre: {', '.join(unknown)}")
    final = {}
    for key_, spec in known.items():
        raw = values.get(key_, spec["default"])
        try:
            number = float(raw)
        except (TypeError, ValueError):
            raise ValueError(f'"{spec["label"]}" sayı olmalı.') from None
        if number != number:  # NaN
            raise ValueError(f'"{spec["label"]}" sayı olmalı.')
        value = int(round(number)) if isinstance(spec["default"], int) else number
        if value < spec["min"]:
            raise ValueError(f'"{spec["label"]}" en az {spec["min"]} olmalı.')
        if value > spec["max"]:
            raise ValueError(f'"{spec["label"]}" en çok {spec["max"]} olmalı.')
        final[key_] = value
    for small, big, message in item["order"]:
        if final[small] >= final[big]:
            raise ValueError(message)
    literal = ", ".join(f'"{k}": {v!r}' for k, v in final.items())
    return _PARAMS_LITERAL.sub(lambda _: f"parametreler={{{literal}}}", item["code"], count=1)
