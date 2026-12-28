"""Tarayıcının hazır koşulları (G-520): menüden seçilip yan yana eklenen, sayıları değiştirilebilen koşullar.

Her koşul formül diline (G-065) bir kalıpla çevrilir: `{0}`, `{1}` yerine kullanıcının sayıları yazılır. Kalıplar
sadece geçmiş mumlara bakan fonksiyonlar kullanır (geleceğe bakmaz). Temel rasyolar `fk()` gibi oran adı içerdiği
için tarama o hisselerin finansal verisini indirir (fundamentals_pit.want).
"""

from __future__ import annotations

import math

from vela.scan.preset_names import NAMES, PURPOSES


def _p(name: str, default: float, low: float, high: float, step: float = 1) -> dict:
    return {"name": name, "default": default, "min": low, "max": high, "step": step}


DAYS = lambda default: _p("gün", default, 2, 500)  # noqa: E731
SHORT = lambda default: _p("kısa", default, 2, 500)  # noqa: E731
LONG = lambda default: _p("uzun", default, 2, 500)  # noqa: E731
LEVEL = lambda default, low, high, step=1: _p("eşik", default, low, high, step)  # noqa: E731
# G-521: geçmiş yüzdeliği (0–100)
PERCENT_RANK = lambda default: _p("yüzdelik", default, 1, 99)  # noqa: E731
PERCENT = lambda default, high=100: _p("%", default, 0.1, high, 0.1)  # noqa: E731

# G-630: günlük değişimin, önceki 60 günün günlük değişim standart sapmasına oranı (bugünkü hareket sapmaya girmez);
# son 5 günün en büyüğü. 2,5 kat: normal dağılımda bir günde ~%1,2, 5 günde ~%6 olasılık (gerçekte kalın kuyruk: daha sık).
RETURN = "change(close) / shift(close, 1)"
UNUSUAL_MOVE = f"highest(abs({RETURN}) / max(shift(stdev({RETURN}, 60), 1), 0.005), 5) > {{0}}"  # oynaklık en az %0,5: işlem görmeyen dönemden sonra küçük hareket olağandışı sayılmaz
# G-630 (12.12, Yağız): "ucuzlamış, hacmi artan, olağandışı hareket eden, sektörüne göre aşırı satılmış". Dördü birden:
# 1) F/K ya da PD/DD kendi 10 yıllık geçmişinin alt {0} yüzdeliğinde (ucuzluk analizindeki "ucuz" sınırı 25),
# 2) son 5 günün ortalama hacmi 50 günlüğün {1} katı, 3) son 5 günde önceki 60 günün oynaklığının {2} katı bir gün,
# 4) RSI(14), sektördeki diğer hisselerin RSI ortancasından en az {3} puan düşük (en az 3 şirket).
OPPORTUNITY = ("(fk_yuzdelik() < {0} or pddd_yuzdelik() < {0}) and sma(volume, 5) > {1} * sma(volume, 50) and "
               + UNUSUAL_MOVE.replace("{0}", "{2}") + " and sektor_rsi_fark(14) < -{3}")

# (teknik grup, [(kimlik, teknik ad, kalıp, [sayılar], kaynak notu)]). Ekrandaki ad ve amaç grubu: `preset_names` (G-2010).
GROUPS: list[tuple[str, list[tuple[str, str, str, list[dict]]]]] = [
    ("Ortalamalar", [
        ("fiyat_sma_ustu", "Fiyat ortalamanın üstünde", "close > sma(close, {0})", [DAYS(200)]),
        ("fiyat_sma_alti", "Fiyat ortalamanın altında", "close < sma(close, {0})", [DAYS(200)]),
        ("fiyat_ema_ustu", "Fiyat üssel ortalamanın üstünde", "close > ema(close, {0})", [DAYS(50)]),
        ("fiyat_ema_alti", "Fiyat üssel ortalamanın altında", "close < ema(close, {0})", [DAYS(50)]),
        ("sma_sirali", "Kısa ortalama uzun ortalamanın üstünde", "sma(close, {0}) > sma(close, {1})",
         [SHORT(50), LONG(200)]),
        ("sma_kesisim_yukari", "Kısa ortalama uzunu yukarı kesti (son mum)",
         "crosses_above(sma(close, {0}), sma(close, {1}))", [SHORT(50), LONG(200)]),
        ("sma_kesisim_asagi", "Kısa ortalama uzunu aşağı kesti (son mum)",
         "crosses_below(sma(close, {0}), sma(close, {1}))", [SHORT(50), LONG(200)]),
        ("fiyat_sma_kesti", "Fiyat ortalamayı yukarı kesti (son mum)", "crosses_above(close, sma(close, {0}))",
         [DAYS(20)]),
        ("fiyat_sma_yakin", "Fiyat ortalamaya yakın", "abs(close / sma(close, {0}) - 1) < {1} / 100",
         [DAYS(200), PERCENT(3, 50)]),
        ("sma_yukseliyor", "Ortalama yükseliyor (10 gün önceye göre)", "sma(close, {0}) > shift(sma(close, {0}), 10)",
         [DAYS(50)]),
    ]),
    ("Göstergeler", [
        ("rsi_alti", "RSI eşiğin altında (aşırı satım)", "rsi(close, {0}) < {1}", [DAYS(14), LEVEL(30, 1, 99)]),
        ("rsi_ustu", "RSI eşiğin üstünde (aşırı alım)", "rsi(close, {0}) > {1}", [DAYS(14), LEVEL(70, 1, 99)]),
        ("rsi_yukari_kesti", "RSI eşiği yukarı kesti (son mum)", "rsi(close, {0}) > {1} and shift(rsi(close, {0}), 1) <= {1}",
         [DAYS(14), LEVEL(30, 1, 99)]),
        ("macd_sinyal_ustu", "MACD sinyal çizgisinin üstünde", 'macd(12, 26, 9) > macd(12, 26, 9, column="signal")',
         []),
        ("macd_yukari_kesti", "MACD sinyali yukarı kesti (son mum)",
         'crosses_above(macd(12, 26, 9), macd(12, 26, 9, column="signal"))', []),
        ("bollinger_alt", "Fiyat Bollinger alt bandının altında", 'close < bollinger({0}, 2, column="lower")',
         [DAYS(20)]),
        ("bollinger_ust", "Fiyat Bollinger üst bandının üstünde", 'close > bollinger({0}, 2, column="upper")',
         [DAYS(20)]),
        ("adx_guclu", "ADX güçlü trend", "adx({0}) > {1}", [DAYS(14), LEVEL(25, 1, 100)]),
        ("stokastik_alti", "Stokastik %K eşiğin altında", "stochastic({0}, 3) < {1}", [DAYS(14), LEVEL(20, 1, 99)]),
        ("mfi_alti", "Para akışı (MFI) eşiğin altında", "mfi({0}) < {1}", [DAYS(14), LEVEL(20, 1, 99)]),
        ("cci_alti", "CCI eşiğin altında", "cci({0}) < {1}", [DAYS(20), LEVEL(-100, -500, 500)]),
        ("supertrend_ustu", "Fiyat Supertrend'in üstünde", "close > supertrend({0}, 3)", [DAYS(10)]),
        ("zscore_alti", "Fiyat ortalamadan çok aşağıda (z-skor)", "zscore({0}) < {1}",
         [DAYS(20), LEVEL(-2, -10, 10, 0.1)]),
        # G-630: aynı pazar + sektördeki diğer hisselerin ortancasına göre (en az 3 şirket; yoksa sağlamaz)
        ("sektor_rsi_alti", "RSI sektörünün çok altında (sektöre göre aşırı satım)", "sektor_rsi_fark({0}) < -{1}",
         [DAYS(14), _p("fark", 10, 1, 100)]),
        ("sektor_getiri_alti", "Getirisi sektörünün gerisinde", "sektor_getiri_fark({0}) < -{1}",
         [DAYS(20), PERCENT(10, 1000)]),
    ]),
    ("Temel rasyolar", [
        ("fk_alti", "F/K eşiğin altında (kârlı)", "fk() > 0 and fk() < {0}", [LEVEL(10, 0.1, 1000, 0.1)]),
        ("pddd_alti", "PD/DD eşiğin altında", "pddd() > 0 and pddd() < {0}", [LEVEL(1.5, 0.1, 100, 0.1)]),
        ("fd_favok_alti", "FD/FAVÖK eşiğin altında", "fd_favok() > 0 and fd_favok() < {0}",
         [LEVEL(8, 0.1, 500, 0.1)]),
        ("peg_alti", "PEG eşiğin altında", "peg() > 0 and peg() < {0}", [LEVEL(1, 0.1, 50, 0.1)]),
        ("roe_ustu", "Özkaynak kârlılığı (ROE) eşiğin üstünde", "roe() > {0}", [_p("%", 15, -100, 500)]),
        ("roa_ustu", "Aktif kârlılığı (ROA) eşiğin üstünde", "roa() > {0}", [_p("%", 5, -100, 500)]),
        ("net_marj_ustu", "Net kâr marjı eşiğin üstünde", "net_marj() > {0}", [_p("%", 10, -100, 100)]),
        ("favok_marj_ustu", "FAVÖK marjı eşiğin üstünde", "favok_marj() > {0}", [_p("%", 15, -100, 100)]),
        ("borc_ozk_alti", "Borç / özkaynak eşiğin altında", "borc_ozk() < {0}", [LEVEL(1, 0.1, 100, 0.1)]),
        ("cari_oran_ustu", "Cari oran eşiğin üstünde", "cari_oran() > {0}", [LEVEL(1.5, 0.1, 100, 0.1)]),
        ("satis_buyume_ustu", "Satış büyümesi eşiğin üstünde", "satis_buyume() > {0}", [_p("%", 20, -100, 10000)]),
        ("kar_buyume_ustu", "Net kâr büyümesi eşiğin üstünde", "kar_buyume() > {0}", [_p("%", 20, -100, 10000)]),
        ("fcf_verim_ustu", "Serbest nakit akışı verimi eşiğin üstünde", "fcf_verim() > {0}", [_p("%", 5, -100, 100)]),
        ("fk_gecmis_alt", "F/K kendi geçmişinin alt diliminde", "fk_yuzdelik() < {0}", [PERCENT_RANK(20)]),
        ("pddd_gecmis_alt", "PD/DD kendi geçmişinin alt diliminde", "pddd_yuzdelik() < {0}", [PERCENT_RANK(20)]),
        ("fd_favok_gecmis_alt", "FD/FAVÖK kendi geçmişinin alt diliminde", "fd_favok_yuzdelik() < {0}",
         [PERCENT_RANK(20)]),
        ("fk_gecmis_ust", "F/K kendi geçmişinin üst diliminde", "fk_yuzdelik() > {0}", [PERCENT_RANK(80)]),
        ("pddd_gecmis_ust", "PD/DD kendi geçmişinin üst diliminde", "pddd_yuzdelik() > {0}", [PERCENT_RANK(80)]),
        ("fd_favok_gecmis_ust", "FD/FAVÖK kendi geçmişinin üst diliminde", "fd_favok_yuzdelik() > {0}",
         [PERCENT_RANK(80)]),
        ("fk_ustu", "F/K eşiğin üstünde (pahalı)", "fk() > {0}", [LEVEL(30, 0.1, 1000, 0.1)]),
        ("pddd_ustu", "PD/DD eşiğin üstünde (pahalı)", "pddd() > {0}", [LEVEL(5, 0.1, 100, 0.1)]),
        ("fd_favok_ustu", "FD/FAVÖK eşiğin üstünde (pahalı)", "fd_favok() > {0}", [LEVEL(20, 0.1, 500, 0.1)]),
        ("piotroski_ustu", "Piotroski F skoru en az", "piotroski() >= {0}", [LEVEL(7, 0, 9)]),
        ("altman_ustu", "Altman Z skoru eşiğin üstünde (güvenli bölge)", "altman_z() > {0}",
         [LEVEL(2.99, -50, 50, 0.01)]),
    ]),
    ("Fiyat ve hacim", [
        # G-630: dört koşul birden (grubun başında: Yağız'ın istediği tarama)
        ("firsat_ucuz_satilmis", "Ucuzlamış, hacmi artan, olağandışı hareketli, sektörüne göre aşırı satılmış",
         OPPORTUNITY,
         [PERCENT_RANK(25), _p("kat", 1.5, 0.1, 100, 0.1), _p("kat", 2.5, 0.5, 20, 0.1), _p("fark", 10, 1, 100)],
         "F/K ya da PD/DD kendi geçmişinin alt diliminde · Sektörde en az 3 şirket gerekir (BIST'te birçok sektörde yok)"),
        ("hacim_kat", "Hacim ortalamanın katı", "volume > {0} * sma(volume, {1})",
         [_p("kat", 2, 0.1, 100, 0.1), DAYS(20)]),
        ("zirve", "Son günlerin zirvesinde", "close >= highest(high, {0})", [DAYS(20)]),
        ("dip", "Son günlerin dibinde", "close <= lowest(low, {0})", [DAYS(20)]),
        ("zirveye_yakin", "52 haftalık zirveye yakın", "close >= highest(high, 252) * (1 - {0} / 100)",
         [PERCENT(5, 90)]),
        ("gunluk_artis", "Günlük artış eşiğin üstünde", "change(close) / shift(close, 1) > {0} / 100",
         [PERCENT(3)]),
        ("gunluk_dusus", "Günlük düşüş eşiğin üstünde", "change(close) / shift(close, 1) < -{0} / 100",
         [PERCENT(3)]),
        ("getiri_ustu", "Son günlerdeki getiri eşiğin üstünde", "close / shift(close, {0}) - 1 > {1} / 100",
         [DAYS(60), _p("%", 10, -100, 10000)]),
        ("bosluk_yukari", "Yukarı boşlukla açıldı (son mum)", "open > shift(high, 1)", []),
        # G-630: son 5 günün ortalama hacmi son 50 günün ortalamasının katı
        ("hacim_artiyor", "Hacim artıyor (5 günlük ortalama 50 günlüğün katı)", "sma(volume, 5) > {0} * sma(volume, 50)",
         [_p("kat", 1.5, 0.1, 100, 0.1)]),
        # G-630: son 5 günde en az bir günün değişimi, önceki 60 günün günlük oynaklığının {0} katından büyük
        ("olagandisi_hareket", "Olağandışı fiyat hareketi (son 5 gün)", UNUSUAL_MOVE, [_p("kat", 2.5, 0.5, 20, 0.1)]),
    ]),
]

# --- G-600 (12.12, Yağız): topluluk taramaları -----------------------------------------------------------------
# Yağız'ın Matriks tarama dosyalarından (.mex/.mib) çevrildi. Not: kaynak dosya, yazar ve çeviri farkı (" · " ile
# ayrılır; arayüz her parçayı ayrı çevirir).
# Not "Kaynak:" ile başlamaz ve dosya adları Türkçe harfsiz yazılır: yoksa İngilizce/Almanca arayüzde Türkçe kalır. Ichimoku bulutu (senkou A/B) Matriks'teki gibi 26 mum ileri çizilmiş
# hâliyle karşılaştırılır: bugünkü bulut = 26 mum önce hesaplanan değer (geleceğe bakmaz).
TK = 'ichimoku(column="tenkan")'
KJ = 'ichimoku(column="kijun")'
SA = 'shift(ichimoku(column="senkou_a"), 26)'
SB = 'shift(ichimoku(column="senkou_b"), 26)'
SA_NOW = 'ichimoku(column="senkou_a")'
SB_NOW = 'ichimoku(column="senkou_b")'
KIVANC = "Yazar: @fr3762 Kivanc"

# KARMA taramalarının 6 göstergesi: (al çizgisi, sat çizgisi); "al" = birincisi ikincisinin üstünde.
KARMA_PAIRS = [
    ("fisher(10)", 'fisher(10, column="trigger")'),
    ("macd_dema(12, 26, 9)", 'macd_dema(12, 26, 9, column="signal")'),
    ('vortex(10, column="vi_plus")', 'vortex(10, column="vi_minus")'),
    ("rvi(10)", 'rvi(10, column="signal")'),
    ("sma(close, 50)", "sma(close, 200)"),
    ("close", "mavilim(3, 5)"),
]
KARMA_ALL = " and ".join(f"{a} > {b}" for a, b in KARMA_PAIRS)
KARMA_SHARP = " + ".join(f"crosses_above({a}, {b}) - crosses_below({a}, {b})" for a, b in KARMA_PAIRS) + " > {0}"
KARMA_RECENT = " + ".join(
    f"iff(bars_since(crosses_above({a}, {b})) <= {{0}}, 1, -(bars_since(crosses_below({a}, {b})) <= {{0}}))"
    for a, b in KARMA_PAIRS) + " > {1} and volume > 50000"
KARMA_NOTE = "6 gösterge: Fisher, MACD-DEMA, Vortex, RVI, golden cross, MavilimW"

IDEAL_KIJUN_GAP = f"(close - {KJ}) * 100 / {KJ}"
IDEAL_CLOUD_GAP = f"iff({SA} >= {SB}, (close - {SA}) * 100 / {SA}, (close - {SB}) * 100 / {SB})"
TRENDSTOP = ('value_when(macd(12, 26, 9) > 0 and adx(14, column="plus_di") > adx(14, column="minus_di"), '
             "sum(close * volume, 21) / sum(volume, 21)) * 0.975")
HL = lambda default=10: _p("uzunluk", default, 1, 500)  # noqa: E731
BARS = lambda default: _p("mum", default, 1, 500)  # noqa: E731

COMMUNITY = ("Topluluk taramaları", [
    ("tt_golden_cross", "Golden cross (50 / 200)", "crosses_above(sma(close, {0}), sma(close, {1}))",
     [SHORT(50), LONG(200)], "GOLDENCROSS.mex"),
    ("tt_golden_erken", "Golden cross erken uyarı",
     "sma(close, {0}) > shift(sma(close, {0}), 1) and sma(close, {1}) * (1 - {2} / 100) < sma(close, {0}) "
     "and sma(close, {1}) > sma(close, {0})",
     [SHORT(50), LONG(200), PERCENT(0.5, 10)], "GOLDEN ERKEN UYARI.mex"),
    ("tt_golden_istatistik", "Golden cross son mumlarda oldu",
     "bars_since(crosses_above(sma(close, 50), sma(close, 200))) <= {0} and volume > 10000",
     [BARS(20)], "GOLDENISTATISTIK.mex · Dosyadaki sütunlar (geçen mum, kesişim fiyatı) tabloda yok"),
    ("tt_mov10_50", "Üssel 10 ortalama 50'yi yukarı kesti", "crosses_above(ema(close, {0}), ema(close, {1}))",
     [SHORT(10), LONG(50)], "MOV10-50.mex"),
    ("tt_100_yukari", "Fiyat 100 ortalamayı yukarı kesti", "crosses_above(close, sma(close, {0}))", [DAYS(100)],
     "100HAFTAYUKARIKESEN.mex · Haftalık mumda 100 hafta"),
    ("tt_macd_erken", "MACD erken uyarı (sıfırın altında dönüş)",
     'macd(12, 26, 9, column="signal") <= shift(macd(12, 26, 9, column="signal"), 1) '
     "and macd(12, 26, 9) > shift(macd(12, 26, 9), 1) "
     'and macd(12, 26, 9, column="signal") <= 0 and macd(12, 26, 9) <= 0 '
     "and rsi(close, 14) > shift(rsi(close, 14), 1) and rsi(close, 14) < {0}",
     [LEVEL(65, 1, 99)], "MACDERKENUYARI.mex · Yazar: Kenya"),
    ("tt_ichimoku_kivanc", "Ichimoku: tenkan kijun'u bulutun üstünde kesti",
     f"crosses_above({TK}, {KJ}) and {TK} > {SA} and {TK} > {SB}", [], f"ICHIMOKUKIVANC.mex · {KIVANC}"),
    ("tt_ichimoku_ideal", "Ichimoku ideal yükseliş senaryosu",
     f"close > {SA} and close > {SB} and {TK} > {KJ} and {SA_NOW} > {SB_NOW} and close > {TK} "
     f"and {IDEAL_KIJUN_GAP} < {IDEAL_CLOUD_GAP} - {IDEAL_KIJUN_GAP} "
     f"and close > shift(close, 26) and close > shift({SA_NOW}, 52) and close > shift({SB_NOW}, 52) "
     f"and close > shift({TK}, 26) and close > shift({KJ}, 26) and {KJ} > {SA} and {KJ} > {SB}",
     [], f"ideal ichimoku yukselis senaryosu.mex · {KIVANC}"),
    ("tt_day_trade", "Day trade: 13 koşul birden",
     "close >= ema(close, 20) and close >= ema(close, 50) and close >= ema(close, 200) "
     'and adx(14, column="plus_di") > adx(14, column="minus_di") and psar() < close and mfi(14) > 50 '
     f"and adx(14) > 25 and rsi(close, 14) > 50 and {TK} < close and cmf(20) > 0.2 "
     'and macd(12, 26, 9) > macd(12, 26, 9, column="signal") '
     'and stoch_rsi(14, 14, 3, 3) > stoch_rsi(14, 14, 3, 3, column="d") and close > hma(9) '
     "and volume > 1.4 * shift(volume, 1)",
     [], "day tarde.mex · Dosyada tanımsız olan sayılar: stokastik RSI 3/3, HMA 9"),
    ("tt_hott_yukari", "HOTT'yi yukarı kesti (al)", "crosses_above(close, hott({0}, 2, 0.6))", [HL()],
     f"HOTTV YUKARI KIRAN AL.mex · {KIVANC}"),
    ("tt_hott_asagi", "HOTT'yi aşağı kesti (sat)", "crosses_below(close, hott({0}, 2, 0.6))", [HL()],
     f"HOTTV ASAGI KIRAN SAT.mex · {KIVANC}"),
    ("tt_lott_yukari", "LOTT'yi yukarı kesti (al)", "crosses_above(close, lott({0}, 2, 0.6))", [HL()],
     f"LOTTV YUKARI KIRAN AL.mex · {KIVANC}"),
    ("tt_lott_asagi", "LOTT'yi aşağı kesti (sat)", "crosses_below(close, lott({0}, 2, 0.6))", [HL()],
     f"LOTTV ASAGI KIRAN SAT.mex · {KIVANC} · Dosyanın içi YUKARI ile aynıydı; aşağı kesişim olarak yazıldı"),
    ("tt_supertrend_yukari", "Fiyat Supertrend'i yukarı kesti", "crosses_above(close, supertrend({0}, 3))",
     [DAYS(10)], "SUPERTREND INDIKATORU.mib"),
    ("tt_t3_mum_surucu", "Fiyat Tillson T3'ü yukarı kesti (mum sürücü)", "crosses_above(close, t3({0}, 0.7))",
     [DAYS(8)], "OZKAN FILIZ TARAMA.docx · TillsonT3-TrendStop.txt"),
    ("tt_t3_yukari_dondu", "Tillson T3 yukarı döndü", "t3({0}, 0.7) > shift(t3({0}, 0.7), 1) "
     "and shift(t3({0}, 0.7), 1) <= shift(t3({0}, 0.7), 2)", [DAYS(8)], f"TillsonT3-TrendStop.txt · {KIVANC}"),
    ("tt_trendstop_asagi", "Fiyat TrendStop çizgisinin altına indi", f"crosses_below(close, {TRENDSTOP})", [],
     f"TillsonT3-TrendStop.txt · {KIVANC}"),
    ("tt_karma", "KARMA: 6 göstergenin hepsi al durumunda", KARMA_ALL, [],
     f"KARMA COKLU TARAMA.mex · {KIVANC} · {KARMA_NOTE}"),
    ("tt_karma_keskin", "KARMA keskin: bugün kesişen gösterge sayısı", KARMA_SHARP, [LEVEL(2, -6, 5)],
     f"KARMA KESKiN COKLU TARAMA.mex · {KIVANC} · {KARMA_NOTE}"),
    ("tt_karma_duzenlenmis", "KARMA düzenlenmiş: son mumlarda kesişenler", KARMA_RECENT,
     [BARS(5), LEVEL(3, -6, 5)], f"KARMA DUZENLENMIS COKLU TARAMA.mex · {KIVANC} · {KARMA_NOTE}"),
])

# --- G-601: 2. parça ---------------------------------------------------------------------------------------------
CANDLES = [("sabah_yildizi", "Mum: sabah yıldızı"), ("cekic", "Mum: çekiç"), ("harami", "Mum: boğa harami"),
           ("harami_doji", "Mum: harami doji"), ("beyaz_asker", "Mum: beyaz asker"), ("yutan_boga", "Mum: yutan boğa")]
CANDLE_NOTE = f"BOGA MUM FORMASYONLARI.mex · {KIVANC}"
MORNING_FIX = "Dosyadaki orta nokta koşulu hep doğruydu; ilk gövdenin ortası olarak düzeltildi"
OF_MUM = "crosses_above(close, t3(8, 0.7))"
OF_41 = ("close * volume > 200000 and close * volume < 50000000 and close > " + TK
         + ' and rsi(close, 7) < 70 and stoch_rsi(14, 14, 3, 3) >= stoch_rsi(14, 14, 3, 3, column="d") '
         "and close > open and cmf(20) > -0.2 and cmf(20) < 0.3 and rsi(close, 14) > 45 and rsi(close, 14) < 60 "
         "and close > hma(9)")
_X = {name: f"shift(highest(high, {n}), 1)" for name, n in (("x1", 120), ("x2", 210), ("x2y", 90), ("x3", 15))}
OF_X4 = (f"({_X['x2']} > {_X['x3']} and close > {_X['x2']}) or ({_X['x1']} > {_X['x3']} and close > {_X['x1']}) "
         f"or ({_X['x2y']} > {_X['x3']} and close > {_X['x2y']})")
OF_ARIF = (f"(crosses_above(close, {KJ}) or crosses_above(close, {SB}) "
           f"or (({OF_X4}) and sma(volume, 21) * 0.01 * sma(close, 5) > 5000) "
           "or crosses_above(close, most(20, 3, 1))) and close / shift(close, 1) < 1.06 and volume > 100000")
OF_NOTE = "OZKAN FILIZ TARAMA.docx"
COMMUNITY[1].extend([
    ("tt_boga_mum", "Boğa mum formasyonu (6'dan biri)", "boga_mum() > 0", [], CANDLE_NOTE),
    *[(f"tt_mum_{column}", label, f'boga_mum(column="{column}") > 0', [],
       CANDLE_NOTE + (" · " + MORNING_FIX if column == "sabah_yildizi" else "")) for column, label in CANDLES],
    ("tt_endekse_gore_ucuz", "Endeksin gerisinde kalan hisseler", "endeks_fark(0, {0}) < -{1}",
     [BARS(50), PERCENT(5)], f"ENDEKSEGOREUCUZHISSELER.mex · {KIVANC} · Kendi piyasasının endeksiyle (BIST'te BIST 100)"),
    ("tt_ekosistem", "Ekosistem puanı en az", "ekosistem() >= {0}", [LEVEL(60, 5, 95, 5)],
     "EKOSISTEM.mex · Piyasa değeri (PD) parçası yok: en çok 95 puan"),
    ("tt_ozkan_41", "Özkan Filiz: 41 burda", OF_41, [],
     f"{OF_NOTE} · Dosyada tanımsız W kapanış fiyatı sayıldı (TL hacim)"),
    ("tt_ozkan_arif", "Özkan Filiz: Arif", OF_ARIF, [], OF_NOTE),
    ("tt_ozkan_ikisi", "Özkan Filiz: 3 taramadan en az 2'si",
     f"iff({OF_MUM}, 1, 0) + iff({OF_41}, 1, 0) + iff({OF_ARIF}, 1, 0) >= 2", [],
     f"{OF_NOTE} · Mum sürücü, 41 burda ve Arif"),
])
# --- G-602: 3. parça (yaklaşık: Matriks'in TREND/DataTrend/LASTVALUE'su yerine geleceğe bakmayan karşılık) -------
APPROX = "Yaklaşık: Matriks'teki TREND() çizgisi yerine son iki doğrulanmış tepe/dip"
TL = 'trend_cizgisi(200, 5, column="{}")'
TKR = 'trend_kirilimi(200, 5, column="{}")'
OT_BARS = _p("mum", 144, 3, 500)  # oto_trend penceresi en az 3
COMMUNITY[1].extend([
    ("tt_duseni_kiranlar", "Düşen trendi yukarı kırdı (son mumlarda)", f"sum({TKR.format('dusen_kirdi')}, {{0}}) > 0",
     [BARS(1)], f"DUSENI KIRANLAR.mex · {APPROX}"),
    ("tt_yukseleni_kiranlar", "Yükselen trendi aşağı kırdı (son mumlarda)",
     f"sum({TKR.format('yukselen_kirdi')}, {{0}}) > 0", [BARS(1)], f"YUKSELENI KIRANLAR.mex · {APPROX}"),
    ("tt_ucgen", "Üçgen: iki trend çizgisi arasında, %3'ten dar",
     f"close > {TL.format('yukselen')} and close < {TL.format('dusen')} "
     f"and {TL.format('dusen')} - {TL.format('yukselen')} < {TL.format('yukselen')} * {{0}} / 100",
     [PERCENT(3, 50)], f"UCGENTARAMA.mex · {APPROX}"),
    ("tt_oto_trend_yukari", "Oto Trend üst çizgisini yukarı kırdı", 'oto_trend_kirilimi({0}, 5, column="yukari_kirdi") > 0',
     [OT_BARS], "OTO TRENDi YUKARI KIRANLAR TARAMASI.mex · Yazar: Ufuk"),
    ("tt_oto_trend_asagi", "Oto Trend alt çizgisini aşağı kırdı", 'oto_trend_kirilimi({0}, 5, column="asagi_kirdi") > 0',
     [OT_BARS], "OTO TRENDi ASAGI KIRANLAR TARAMASI.mex · Yazar: Ufuk"),
    ("tt_pozitif_uyumsuzluk", "Pozitif uyumsuzluk (9 göstergeden en az)", "pozitif_uyumsuzluk() >= {0}",
     [LEVEL(1, 1, 9)], "Pozitif Uyumsuzluk COMBO @fr3762 KIVANC.mex · " + KIVANC
     + " · Yaklaşık: Matriks'teki DataTrend yerine göstergenin son iki doğrulanmış dibi"),
])
from vela.indicators.puan import MAX_SCORE  # noqa: E402

# --- G-603: 4. parça: puan sistemi (Kıvanç, 70 koşul; TEMV yok → en çok 69) ----------------------------------------
PUAN_NOTE = "puan sistemi.mex · " + KIVANC + " · TEMV() yok (en çok 69 puan); LASTVALUE yerine o günün değeri"
# Varsayılan eşik 18 (Yağız 12.12): BIST 100 testinde puan günlerin %99'unda ≤ 21.
COMMUNITY[1].append(("tt_puan", "Puan sistemi: puan en az", "puan_sistemi() >= {0}", [LEVEL(18, 1, MAX_SCORE)], PUAN_NOTE))
GROUPS.append(COMMUNITY)

_BY_ID = {item[0]: item for _, items in GROUPS for item in items}


def _entry(item: tuple) -> dict:
    name, hint = NAMES[item[0]]
    return {"id": item[0], "label": name, "hint": hint, "term": item[1], "formula": item[2],
            "params": [dict(p) for p in item[3]], "note": item[4] if len(item) > 4 else ""}


def catalog() -> list[dict]:
    """Taramalar: önce ilk ekranın amaç grupları, sonra kalanlar teknik gruplarıyla (`advanced`); her koşul bir kez."""
    first = {key for _, keys in PURPOSES for key in keys}
    return ([{"name": name, "advanced": False, "items": [_entry(_BY_ID[key]) for key in keys]} for name, keys in PURPOSES]
            + [{"name": name, "advanced": True, "items": [_entry(item) for item in items if item[0] not in first]}
               for name, items in GROUPS])


def _number_text(value: float) -> str:
    return str(int(value)) if float(value).is_integer() else f"{value:.6g}"


def render(key: str, values: list) -> str:
    """Hazır koşulu verilen sayılarla formül metnine çevirir; sayı eksik ya da aralık dışıysa ValueError."""
    if key not in _BY_ID:
        raise ValueError(f"Bilinmeyen hazır koşul: {key}")
    _, _, formula, params = _BY_ID[key][:4]
    label = NAMES[key][0]
    if len(values) != len(params):
        raise ValueError(f"{label}: {len(params)} sayı gerekir")
    texts = []
    for spec, value in zip(params, values):
        try:
            number = float(value)
        except (TypeError, ValueError):
            raise ValueError(f"{label}: {spec['name']} bir sayı olmalı") from None
        if not math.isfinite(number) or not spec["min"] <= number <= spec["max"]:
            raise ValueError(f"{label}: {spec['name']} {spec['min']}–{spec['max']} arasında olmalı")
        texts.append(_number_text(number))
    return formula.format(*texts)
