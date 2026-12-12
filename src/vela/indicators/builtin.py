"""Yerleşik teknik göstergelerin kayıt sistemine eklenmesi (G-064; 08.12: ek göstergeler)."""

import pandas as pd

from vela.indicators.atr import atr as atr_fn
from vela.indicators.bollinger import bollinger as bollinger_fn
from vela.indicators.channels import donchian as donchian_fn, keltner as keltner_fn
from vela.indicators.macd import macd as macd_fn
from vela.indicators.moving_averages import ema as ema_fn, sma as sma_fn
from vela.indicators.oscillators import cci as cci_fn, stochastic as stochastic_fn, williams_r as williams_r_fn
from vela.indicators import relative
from vela.indicators.registry import IndicatorDef, register
from vela.indicators.rsi import rsi as rsi_fn
from vela.indicators.trend import adx as adx_fn, ichimoku as ichimoku_fn
from vela.indicators.volume import obv as obv_fn

register(IndicatorDef(
    name="sma",
    func=lambda prices, window=20: pd.DataFrame({"sma": sma_fn(prices["close"], window=window)}),
    param_specs={"window": {"type": "int", "min": 1, "max": 500, "step": 1, "default": 20}},
    outputs=["sma"],
    display="fiyat",
    levels=(),
    title="Basit Hareketli Ortalama"
))

register(IndicatorDef(
    name="ema",
    func=lambda prices, window=20: pd.DataFrame({"ema": ema_fn(prices["close"], window=window)}),
    param_specs={"window": {"type": "int", "min": 1, "max": 500, "step": 1, "default": 20}},
    outputs=["ema"],
    display="fiyat",
    levels=(),
    title="Üstel Hareketli Ortalama"
))

register(IndicatorDef(
    name="rsi",
    func=lambda prices, window=14: pd.DataFrame({"rsi": rsi_fn(prices["close"], window=window)}),
    param_specs={"window": {"type": "int", "min": 2, "max": 200, "step": 1, "default": 14}},
    outputs=["rsi"],
    display="panel",
    levels=(30, 70),
    title="Göreceli Güç Endeksi"
))

register(IndicatorDef(
    name="macd",
    func=lambda prices, fast=12, slow=26, signal=9: macd_fn(prices["close"], fast=fast, slow=slow, signal=signal),
    param_specs={
        "fast": {"type": "int", "min": 1, "max": 200, "step": 1, "default": 12},
        "slow": {"type": "int", "min": 1, "max": 200, "step": 1, "default": 26},
        "signal": {"type": "int", "min": 1, "max": 200, "step": 1, "default": 9},
    },
    outputs=["macd", "signal", "hist"],
    display="panel",
    levels=(),
    title="MACD"
))

register(IndicatorDef(
    name="bollinger",
    func=lambda prices, window=20, k=2.0: bollinger_fn(prices["close"], window=window, k=k),
    param_specs={
        "window": {"type": "int", "min": 1, "max": 200, "step": 1, "default": 20},
        "k": {"type": "float", "min": 0.1, "max": 10.0, "step": 0.1, "default": 2.0},
    },
    outputs=["mid", "upper", "lower"],
    display="fiyat",
    levels=(),
    title="Bollinger Bantları"
))

register(IndicatorDef(
    name="atr",
    func=lambda prices, window=14: pd.DataFrame({"atr": atr_fn(prices["high"], prices["low"], prices["close"], window=window)}),
    param_specs={"window": {"type": "int", "min": 1, "max": 200, "step": 1, "default": 14}},
    outputs=["atr"],
    display="panel",
    levels=(),
    title="Ortalama Gerçek Aralık"
))

register(IndicatorDef(
    name="donchian",
    func=lambda prices, window=20: donchian_fn(prices["high"], prices["low"], window=window),
    param_specs={"window": {"type": "int", "min": 1, "max": 200, "step": 1, "default": 20}},
    outputs=["upper", "lower", "mid"],
    display="fiyat",
    levels=(),
    title="Donchian Kanalı"
))

register(IndicatorDef(
    name="keltner",
    func=lambda prices, window=20, atr_window=10, mult=2.0: keltner_fn(prices["high"], prices["low"], prices["close"], window=window, atr_window=atr_window, mult=mult),
    param_specs={
        "window": {"type": "int", "min": 1, "max": 200, "step": 1, "default": 20},
        "atr_window": {"type": "int", "min": 1, "max": 200, "step": 1, "default": 10},
        "mult": {"type": "float", "min": 0.1, "max": 10.0, "step": 0.1, "default": 2.0},
    },
    outputs=["mid", "upper", "lower"],
    display="fiyat",
    levels=(),
    title="Keltner Kanalı"
))

register(IndicatorDef(
    name="stochastic",
    func=lambda prices, k=14, d=3: stochastic_fn(prices["high"], prices["low"], prices["close"], k=k, d=d),
    param_specs={
        "k": {"type": "int", "min": 1, "max": 200, "step": 1, "default": 14},
        "d": {"type": "int", "min": 1, "max": 200, "step": 1, "default": 3},
    },
    outputs=["k", "d"],
    display="panel",
    levels=(20, 80),
    title="Stokastik Osilatör"
))

register(IndicatorDef(
    name="williams_r",
    func=lambda prices, window=14: pd.DataFrame({"williams_r": williams_r_fn(prices["high"], prices["low"], prices["close"], window=window)}),
    param_specs={"window": {"type": "int", "min": 1, "max": 200, "step": 1, "default": 14}},
    outputs=["williams_r"],
    display="panel",
    levels=(-20, -80),
    title="Williams %R"
))

register(IndicatorDef(
    name="cci",
    func=lambda prices, window=20: pd.DataFrame({"cci": cci_fn(prices["high"], prices["low"], prices["close"], window=window)}),
    param_specs={"window": {"type": "int", "min": 1, "max": 200, "step": 1, "default": 20}},
    outputs=["cci"],
    display="panel",
    levels=(-100, 100),
    title="Emtia Kanalı Endeksi"
))

register(IndicatorDef(
    name="adx",
    # İlk çıktı "adx": sütun verilmeyen eski kurallar (G-042) ADX çizgisini kullanıyordu.
    func=lambda prices, window=14: adx_fn(prices["high"], prices["low"], prices["close"], window=window)[
        ["adx", "plus_di", "minus_di"]],
    param_specs={"window": {"type": "int", "min": 1, "max": 200, "step": 1, "default": 14}},
    outputs=["adx", "plus_di", "minus_di"],
    display="panel",
    levels=(25,),
    title="Ortalama Yönsel Endeks"
))

register(IndicatorDef(
    name="ichimoku",
    func=lambda prices: ichimoku_fn(prices["high"], prices["low"], prices["close"]),
    param_specs={},
    outputs=["tenkan", "kijun", "senkou_a", "senkou_b"],
    display="fiyat",
    levels=(),
    title="Ichimoku Cloud"
))

register(IndicatorDef(
    name="obv",
    func=lambda prices: pd.DataFrame({"obv": obv_fn(prices["close"], prices["volume"])}),
    param_specs={},
    outputs=["obv"],
    display="panel",
    levels=(),
    title="On-Balance Volume"
))


# --- 08.12 (Yağız): ek göstergeler (vela.indicators.extra) ---------------------------------------------

from vela.indicators import extra  # noqa: E402

_WINDOW = lambda default, least=1, most=500: {  # noqa: E731
    "type": "int", "min": least, "max": most, "step": 1, "default": default}

register(IndicatorDef(
    name="wma",
    func=lambda prices, window=20: pd.DataFrame({"wma": extra.wma(prices["close"], window)}),
    param_specs={"window": _WINDOW(20)}, outputs=["wma"], display="fiyat",
    title="Ağırlıklı Hareketli Ortalama"))

register(IndicatorDef(
    name="hma",
    func=lambda prices, window=20: pd.DataFrame({"hma": extra.hma(prices["close"], window)}),
    param_specs={"window": _WINDOW(20, 2)}, outputs=["hma"], display="fiyat",
    title="Hull Hareketli Ortalaması"))

register(IndicatorDef(
    name="dema",
    func=lambda prices, window=20: pd.DataFrame({"dema": extra.dema(prices["close"], window)}),
    param_specs={"window": _WINDOW(20)}, outputs=["dema"], display="fiyat",
    title="Çift Üstel Hareketli Ortalama (DEMA)"))

register(IndicatorDef(
    name="tema",
    func=lambda prices, window=20: pd.DataFrame({"tema": extra.tema(prices["close"], window)}),
    param_specs={"window": _WINDOW(20)}, outputs=["tema"], display="fiyat",
    title="Üçlü Üstel Hareketli Ortalama (TEMA)"))

register(IndicatorDef(
    name="vwma",
    func=lambda prices, window=20: pd.DataFrame({"vwma": extra.vwma(prices["close"], prices["volume"], window)}),
    param_specs={"window": _WINDOW(20)}, outputs=["vwma"], display="fiyat",
    title="Hacim Ağırlıklı Hareketli Ortalama"))

register(IndicatorDef(
    name="psar",
    func=lambda prices, step=0.02, max_step=0.2: pd.DataFrame(
        {"psar": extra.psar(prices["high"], prices["low"], step, max_step)}),
    param_specs={
        "step": {"type": "float", "min": 0.001, "max": 0.5, "step": 0.001, "default": 0.02},
        "max_step": {"type": "float", "min": 0.01, "max": 1.0, "step": 0.01, "default": 0.2},
    },
    outputs=["psar"], display="fiyat", title="Parabolik SAR"))

register(IndicatorDef(
    name="supertrend",
    func=lambda prices, window=10, mult=3.0: pd.DataFrame(
        {"supertrend": extra.supertrend(prices["high"], prices["low"], prices["close"], window, mult)}),
    param_specs={"window": _WINDOW(10, 1, 200),
                 "mult": {"type": "float", "min": 0.1, "max": 10.0, "step": 0.1, "default": 3.0}},
    outputs=["supertrend"], display="fiyat", title="Supertrend"))

register(IndicatorDef(
    name="mfi",
    func=lambda prices, window=14: pd.DataFrame(
        {"mfi": extra.mfi(prices["high"], prices["low"], prices["close"], prices["volume"], window)}),
    param_specs={"window": _WINDOW(14, 1, 200)}, outputs=["mfi"], display="panel", levels=(20, 80),
    title="Para Akışı Endeksi (MFI)"))

register(IndicatorDef(
    name="cmf",
    func=lambda prices, window=20: pd.DataFrame(
        {"cmf": extra.cmf(prices["high"], prices["low"], prices["close"], prices["volume"], window)}),
    param_specs={"window": _WINDOW(20, 1, 200)}, outputs=["cmf"], display="panel", levels=(0,),
    title="Chaikin Para Akışı"))

register(IndicatorDef(
    name="roc",
    func=lambda prices, window=12: pd.DataFrame({"roc": extra.roc(prices["close"], window)}),
    param_specs={"window": _WINDOW(12, 1, 200)}, outputs=["roc"], display="panel", levels=(0,),
    title="Değişim Oranı (ROC)"))

register(IndicatorDef(
    name="momentum",
    func=lambda prices, window=10: pd.DataFrame({"momentum": extra.momentum(prices["close"], window)}),
    param_specs={"window": _WINDOW(10, 1, 200)}, outputs=["momentum"], display="panel", levels=(0,),
    title="Momentum"))

register(IndicatorDef(
    name="stoch_rsi",
    func=lambda prices, window=14, stoch_window=14, k=3, d=3: extra.stoch_rsi(prices["close"], window, stoch_window, k, d),
    param_specs={"window": _WINDOW(14, 2, 200), "stoch_window": _WINDOW(14, 1, 200),
                 "k": _WINDOW(3, 1, 50), "d": _WINDOW(3, 1, 50)},
    outputs=["k", "d"], display="panel", levels=(20, 80), title="Stokastik RSI"))

register(IndicatorDef(
    name="aroon",
    func=lambda prices, window=25: extra.aroon(prices["high"], prices["low"], window),
    param_specs={"window": _WINDOW(25, 1, 200)}, outputs=["aroon_up", "aroon_down"], display="panel",
    levels=(30, 70), title="Aroon"))

register(IndicatorDef(
    name="awesome",
    func=lambda prices, fast=5, slow=34: pd.DataFrame({"hist": extra.awesome(prices["high"], prices["low"], fast, slow)}),
    param_specs={"fast": _WINDOW(5, 1, 200), "slow": _WINDOW(34, 1, 200)}, outputs=["hist"], display="panel",
    levels=(0,), title="Awesome Oscillator"))

register(IndicatorDef(
    name="stddev",
    func=lambda prices, window=20: pd.DataFrame({"stddev": extra.stddev(prices["close"], window)}),
    param_specs={"window": _WINDOW(20, 2, 500)}, outputs=["stddev"], display="panel",
    title="Standart Sapma"))


# --- 11.12 (Yağız, G-200): ikinci paket -----------------------------------------------------------------

_PERIOD = {"type": "int", "min": 0, "max": 3, "step": 1, "default": 1}  # 0 gün, 1 hafta, 2 ay, 3 yıl
_FLOAT = lambda default, least=0.1, most=10.0: {  # noqa: E731
    "type": "float", "min": least, "max": most, "step": 0.1, "default": default}

register(IndicatorDef(
    name="vwap",
    func=lambda prices, period=1: pd.DataFrame({"vwap": extra.vwap(
        prices["high"], prices["low"], prices["close"], prices["volume"], period)}),
    param_specs={"period": _PERIOD}, outputs=["vwap"], display="fiyat",
    title="VWAP (dönem başından)"))

register(IndicatorDef(
    name="pivot",
    func=lambda prices, period=1: extra.pivot(prices["high"], prices["low"], prices["close"], period),
    param_specs={"period": _PERIOD}, outputs=["p", "r1", "s1", "r2", "s2"], display="fiyat",
    title="Pivot noktaları"))

register(IndicatorDef(
    name="bollinger_b",
    func=lambda prices, window=20, k=2.0: pd.DataFrame({"b": extra.bollinger_b(prices["close"], window, k)}),
    param_specs={"window": _WINDOW(20, 2, 500), "k": _FLOAT(2.0)}, outputs=["b"], display="panel",
    levels=(0, 1), title="Bollinger %B"))

register(IndicatorDef(
    name="bollinger_width",
    func=lambda prices, window=20, k=2.0: pd.DataFrame(
        {"genislik": extra.bollinger_width(prices["close"], window, k)}),
    param_specs={"window": _WINDOW(20, 2, 500), "k": _FLOAT(2.0)}, outputs=["genislik"], display="panel",
    title="Bollinger bant genişliği"))

register(IndicatorDef(
    name="chandelier",
    func=lambda prices, window=22, mult=3.0: extra.chandelier(
        prices["high"], prices["low"], prices["close"], window, mult),
    param_specs={"window": _WINDOW(22, 1, 200), "mult": _FLOAT(3.0)}, outputs=["long", "short"], display="fiyat",
    title="Chandelier çıkışı"))

register(IndicatorDef(
    name="squeeze",
    func=lambda prices, window=20, k=2.0, mult=1.5: extra.squeeze(
        prices["high"], prices["low"], prices["close"], window, k, mult),
    param_specs={"window": _WINDOW(20, 2, 200), "k": _FLOAT(2.0), "mult": _FLOAT(1.5)},
    outputs=["hist", "sikisma"], display="panel", levels=(0,), title="Sıkışma (Bollinger–Keltner)"))

register(IndicatorDef(
    name="hv",
    func=lambda prices, window=20, annual=0: pd.DataFrame({"hv": extra.hist_vol(prices["close"], window, annual)}),
    param_specs={"window": _WINDOW(20, 2, 500), "annual": _WINDOW(0, 0, 10000)}, outputs=["hv"], display="panel",
    title="Tarihsel oynaklık (yıllık %)"))

register(IndicatorDef(
    name="kama",
    func=lambda prices, window=10, fast=2, slow=30: pd.DataFrame(
        {"kama": extra.kama(prices["close"], window, fast, slow)}),
    param_specs={"window": _WINDOW(10, 1, 200), "fast": _WINDOW(2, 1, 100), "slow": _WINDOW(30, 1, 500)},
    outputs=["kama"], display="fiyat", title="Kaufman Uyarlanabilir Ortalama (KAMA)"))

register(IndicatorDef(
    name="zscore",
    func=lambda prices, window=20: pd.DataFrame({"zscore": extra.zscore(prices["close"], window)}),
    param_specs={"window": _WINDOW(20, 2, 500)}, outputs=["zscore"], display="panel", levels=(-2, 0, 2),
    title="Z-skor"))

register(IndicatorDef(
    name="linreg",
    func=lambda prices, window=50, mult=2.0: extra.linreg(prices["close"], window, mult),
    param_specs={"window": _WINDOW(50, 2, 500), "mult": _FLOAT(2.0)}, outputs=["mid", "upper", "lower"],
    display="fiyat", title="Doğrusal regresyon kanalı"))

register(IndicatorDef(
    name="ad",
    func=lambda prices: pd.DataFrame({"ad": extra.ad_line(prices["high"], prices["low"], prices["close"],
                                                          prices["volume"])}),
    param_specs={}, outputs=["ad"], display="panel", title="Birikim/Dağıtım (A/D) çizgisi"))


# --- 11.12 (Yağız, G-230): üçüncü paket -----------------------------------------------------------------

register(IndicatorDef(
    name="ppo",
    func=lambda prices, fast=12, slow=26, signal=9: extra.ppo(prices["close"], fast, slow, signal),
    param_specs={"fast": _WINDOW(12, 1, 200), "slow": _WINDOW(26, 2, 500), "signal": _WINDOW(9, 1, 200)},
    outputs=["ppo", "signal", "hist"], display="panel", levels=(0,), title="Yüzde Fiyat Osilatörü (PPO)"))

register(IndicatorDef(
    name="trix",
    func=lambda prices, window=15, signal=9: extra.trix(prices["close"], window, signal),
    param_specs={"window": _WINDOW(15, 1, 200), "signal": _WINDOW(9, 1, 200)},
    outputs=["trix", "signal"], display="panel", levels=(0,), title="TRIX"))

register(IndicatorDef(
    name="ultimate",
    func=lambda prices, short=7, mid=14, long=28: pd.DataFrame({"ultimate": extra.ultimate(
        prices["high"], prices["low"], prices["close"], short, mid, long)}),
    param_specs={"short": _WINDOW(7, 1, 200), "mid": _WINDOW(14, 1, 200), "long": _WINDOW(28, 1, 500)},
    outputs=["ultimate"], display="panel", levels=(30, 70), title="Ultimate osilatör"))

register(IndicatorDef(
    name="vortex",
    func=lambda prices, window=14: extra.vortex(prices["high"], prices["low"], prices["close"], window),
    param_specs={"window": _WINDOW(14, 1, 200)}, outputs=["vi_plus", "vi_minus"], display="panel", levels=(1,),
    title="Vortex"))

register(IndicatorDef(
    name="chaikin_osc",
    func=lambda prices, fast=3, slow=10: pd.DataFrame({"chaikin_osc": extra.chaikin_osc(
        prices["high"], prices["low"], prices["close"], prices["volume"], fast, slow)}),
    param_specs={"fast": _WINDOW(3, 1, 100), "slow": _WINDOW(10, 2, 200)}, outputs=["chaikin_osc"], display="panel",
    levels=(0,), title="Chaikin osilatörü"))

register(IndicatorDef(
    name="force",
    func=lambda prices, window=13: pd.DataFrame({"force": extra.force_index(prices["close"], prices["volume"],
                                                                            window)}),
    param_specs={"window": _WINDOW(13, 1, 200)}, outputs=["force"], display="panel", levels=(0,),
    title="Force endeksi"))

register(IndicatorDef(
    name="chop",
    func=lambda prices, window=14: pd.DataFrame({"chop": extra.choppiness(
        prices["high"], prices["low"], prices["close"], window)}),
    param_specs={"window": _WINDOW(14, 2, 200)}, outputs=["chop"], display="panel", levels=(38.2, 61.8),
    title="Choppiness (yataylık) endeksi"))

register(IndicatorDef(
    name="ulcer",
    func=lambda prices, window=14: pd.DataFrame({"ulcer": extra.ulcer(prices["close"], window)}),
    param_specs={"window": _WINDOW(14, 1, 500)}, outputs=["ulcer"], display="panel", title="Ulcer endeksi"))

register(IndicatorDef(
    name="coppock",
    func=lambda prices, long=14, short=11, window=10: pd.DataFrame({"coppock": extra.coppock(
        prices["close"], long, short, window)}),
    param_specs={"long": _WINDOW(14, 1, 200), "short": _WINDOW(11, 1, 200), "window": _WINDOW(10, 1, 200)},
    outputs=["coppock"], display="panel", levels=(0,), title="Coppock eğrisi"))

register(IndicatorDef(
    name="fisher",
    func=lambda prices, window=9: extra.fisher(prices["high"], prices["low"], window),
    param_specs={"window": _WINDOW(9, 1, 200)}, outputs=["fisher", "trigger"], display="panel", levels=(0,),
    title="Fisher dönüşümü"))

register(IndicatorDef(
    name="elder",
    func=lambda prices, window=13: extra.elder_ray(prices["high"], prices["low"], prices["close"], window),
    param_specs={"window": _WINDOW(13, 1, 200)}, outputs=["bull", "bear"], display="panel", levels=(0,),
    title="Elder Ray (boğa/ayı gücü)"))

register(IndicatorDef(
    name="crsi",
    func=lambda prices, window=3, streak=2, rank=100: pd.DataFrame({"crsi": extra.connors_rsi(
        prices["close"], window, streak, rank)}),
    param_specs={"window": _WINDOW(3, 2, 100), "streak": _WINDOW(2, 2, 100), "rank": _WINDOW(100, 1, 500)},
    outputs=["crsi"], display="panel", levels=(10, 90), title="Connors RSI"))

register(IndicatorDef(
    name="alma",
    func=lambda prices, window=9, offset=0.85, sigma=6.0: pd.DataFrame({"alma": extra.alma(
        prices["close"], window, offset, sigma)}),
    param_specs={"window": _WINDOW(9, 1, 500),
                 "offset": {"type": "float", "min": 0.0, "max": 1.0, "step": 0.05, "default": 0.85},
                 "sigma": _FLOAT(6.0, 0.5, 20.0)},
    outputs=["alma"], display="fiyat", title="Arnaud Legoux Ortalaması (ALMA)"))

register(IndicatorDef(
    name="zlema",
    func=lambda prices, window=20: pd.DataFrame({"zlema": extra.zlema(prices["close"], window)}),
    param_specs={"window": _WINDOW(20, 1, 500)}, outputs=["zlema"], display="fiyat",
    title="Sıfır Gecikmeli Üstel Ortalama (ZLEMA)"))

register(IndicatorDef(
    name="mcginley",
    func=lambda prices, window=14: pd.DataFrame({"mcginley": extra.mcginley(prices["close"], window)}),
    param_specs={"window": _WINDOW(14, 1, 500)}, outputs=["mcginley"], display="fiyat", title="McGinley Dinamik"))


# --- 11.12 (Yağız, G-231): endekse göre göreli güç (endeks mumları grafik isteğinde okunur) ---------------

register(IndicatorDef(
    name="goreli_guc",
    func=lambda prices, endeks=0, window=50: pd.DataFrame(
        {"goreli_guc": relative.relative_strength(prices, endeks, window)}),
    param_specs={"endeks": {"type": "int", "min": 0, "max": max(relative.INDEXES), "step": 1, "default": 0},
                 "window": _WINDOW(50, 0, 500)},
    outputs=["goreli_guc"], display="panel", levels=(0,), title="Endekse göre göreli güç (Mansfield)"))


# --- 12.12 (Yağız, G-600): topluluk taramalarının göstergeleri (Matriks dosyalarından) -------------------
from vela.indicators import topluluk  # noqa: E402

register(IndicatorDef(
    name="ott",
    func=lambda prices, window=2, percent=1.4: topluluk.ott(prices["close"], window, percent),
    param_specs={"window": _WINDOW(2, 1, 200), "percent": _FLOAT(1.4, 0.1, 50.0)}, outputs=["ott", "mavg"],
    display="fiyat", title="OTT (Optimize trend takipçisi)"))

register(IndicatorDef(
    name="hott",
    func=lambda prices, hl=10, window=2, percent=0.6: pd.DataFrame({"hott": topluluk.ott(
        prices["high"].rolling(int(hl)).max(), window, percent)["ott"]}),
    param_specs={"hl": _WINDOW(10, 1, 500), "window": _WINDOW(2, 1, 200), "percent": _FLOAT(0.6, 0.1, 50.0)},
    outputs=["hott"], display="fiyat", title="HOTT (en yüksekler üstünde OTT)"))

register(IndicatorDef(
    name="lott",
    func=lambda prices, hl=10, window=2, percent=0.6: pd.DataFrame({"lott": topluluk.ott(
        prices["low"].rolling(int(hl)).min(), window, percent)["ott"]}),
    param_specs={"hl": _WINDOW(10, 1, 500), "window": _WINDOW(2, 1, 200), "percent": _FLOAT(0.6, 0.1, 50.0)},
    outputs=["lott"], display="fiyat", title="LOTT (en düşükler üstünde OTT)"))

register(IndicatorDef(
    name="t3",
    func=lambda prices, window=8, vfactor=0.7: pd.DataFrame({"t3": topluluk.t3(
        prices["high"], prices["low"], prices["close"], int(window), vfactor)}),
    param_specs={"window": _WINDOW(8, 1, 200), "vfactor": _FLOAT(0.7, 0.1, 1.0)}, outputs=["t3"],
    display="fiyat", title="Tillson T3"))

register(IndicatorDef(
    name="mavilim",
    func=lambda prices, fast=3, slow=5: pd.DataFrame({"mavilim": topluluk.mavilim(
        prices["close"], int(fast), int(slow))}),
    param_specs={"fast": _WINDOW(3, 1, 50), "slow": _WINDOW(5, 1, 50)}, outputs=["mavilim"], display="fiyat",
    title="MavilimW"))

register(IndicatorDef(
    name="rvi",
    func=lambda prices, window=10: topluluk.rvi(prices["open"], prices["high"], prices["low"], prices["close"],
                                                int(window)),
    param_specs={"window": _WINDOW(10, 1, 200)}, outputs=["rvi", "signal"], display="panel", levels=(0,),
    title="Relative Vigor (RVI)"))

register(IndicatorDef(
    name="macd_dema",
    func=lambda prices, fast=12, slow=26, signal=9: topluluk.macd_dema(
        prices["close"], int(fast), int(slow), int(signal)),
    param_specs={"fast": _WINDOW(12, 1, 200), "slow": _WINDOW(26, 2, 500), "signal": _WINDOW(9, 1, 200)},
    outputs=["macd", "signal"], display="panel", levels=(0,), title="MACD-DEMA"))

# G-601: MOST, boğa mum formasyonları, Ekosistem puanı, endekse göre getiri farkı
register(IndicatorDef(
    name="most",
    func=lambda prices, window=3, percent=2.0, kaynak=0: topluluk.most(
        prices["close"] if int(kaynak) == 0 else (prices["high"] + prices["low"] + 2 * prices["close"]) / 4,
        int(window), percent),
    param_specs={"window": _WINDOW(3, 1, 200), "percent": _FLOAT(2.0, 0.1, 50.0),
                 "kaynak": {"type": "int", "min": 0, "max": 1, "step": 1, "default": 0}},
    outputs=["most", "exmov"], display="fiyat", title="MOST (hareketli stop)"))

register(IndicatorDef(
    name="boga_mum",
    func=lambda prices: topluluk.bull_candles(prices["open"], prices["high"], prices["low"], prices["close"]),
    param_specs={}, outputs=["toplam", "sabah_yildizi", "cekic", "harami", "harami_doji", "beyaz_asker", "yutan_boga"],
    display="panel", title="Boğa mum formasyonları"))

register(IndicatorDef(
    name="ekosistem",
    func=lambda prices: topluluk.ecosystem(prices["close"], prices["high"], prices["low"], prices["volume"]),
    param_specs={}, outputs=["toplam", "ortalama", "hacim", "macd_mom", "rsi", "bollinger"], display="panel",
    title="Ekosistem puanı"))

register(IndicatorDef(
    name="endeks_fark",
    func=lambda prices, endeks=0, window=50: pd.DataFrame(
        {"endeks_fark": relative.return_gap(prices, endeks, int(window))}),
    param_specs={"endeks": {"type": "int", "min": 0, "max": max(relative.INDEXES), "step": 1, "default": 0},
                 "window": _WINDOW(50, 1, 500)},
    outputs=["endeks_fark"], display="panel", levels=(0,), title="Endekse göre getiri farkı"))

# G-630 (12.12, Yağız): sektörüne göre fark (aynı pazar + sektördeki diğer hisselerin ortancası; okuyucudan okunur)
from vela.indicators import sector  # noqa: E402

register(IndicatorDef(
    name="sektor_rsi_fark",
    func=lambda prices, window=14: pd.DataFrame({"sektor_rsi_fark": sector.sector_gap(prices, "rsi", int(window))}),
    param_specs={"window": _WINDOW(14, 2, 500)},
    outputs=["sektor_rsi_fark"], display="panel", levels=(-10, 0, 10), title="Sektörüne göre RSI farkı"))

register(IndicatorDef(
    name="sektor_getiri_fark",
    func=lambda prices, window=20: pd.DataFrame(
        {"sektor_getiri_fark": sector.sector_gap(prices, "getiri", int(window))}),
    param_specs={"window": _WINDOW(20, 1, 500)},
    outputs=["sektor_getiri_fark"], display="panel", levels=(0,), title="Sektörüne göre getiri farkı"))

# G-602: yaklaşık topluluk göstergeleri (TREND/DataTrend/LASTVALUE kullanan Matriks taramalarının geleceğe bakmayanı)
from vela.indicators import topluluk_yaklasik  # noqa: E402

_TL_PARAMS = {"window": _WINDOW(200, 20, 1000), "pivot": _WINDOW(5, 1, 50)}
_OT_PARAMS = {"window": _WINDOW(144, 3, 1000), "lag": _WINDOW(5, 1, 50)}


def _trend_lines(prices, window, pivot, columns):
    table = topluluk_yaklasik.trend_lines(prices["high"], prices["low"], prices["close"], int(window), int(pivot))
    return table[columns]


def _oto_trend(prices, window, lag, columns):
    return topluluk_yaklasik.oto_trend(prices["close"], int(window), int(lag))[columns]


# Çizgiler fiyatın üstünde, 0/1 kırılım işaretleri ayrı panelde (fiyat ölçeğini bozmasın).
register(IndicatorDef(
    name="trend_cizgisi",
    func=lambda prices, window=200, pivot=5: _trend_lines(prices, window, pivot, ["dusen", "yukselen"]),
    param_specs=_TL_PARAMS, outputs=["dusen", "yukselen"], display="fiyat",
    title="Otomatik trend çizgileri (yaklaşık)"))

register(IndicatorDef(
    name="trend_kirilimi",
    func=lambda prices, window=200, pivot=5: _trend_lines(prices, window, pivot, ["dusen_kirdi", "yukselen_kirdi"]),
    param_specs=_TL_PARAMS, outputs=["dusen_kirdi", "yukselen_kirdi"], display="panel",
    title="Trend çizgisi kırılımı (yaklaşık)"))

register(IndicatorDef(
    name="oto_trend",
    func=lambda prices, window=144, lag=5: _oto_trend(prices, window, lag, ["ust", "orta", "alt"]),
    param_specs=_OT_PARAMS, outputs=["ust", "orta", "alt"], display="fiyat", title="Oto Trend kanalı"))

register(IndicatorDef(
    name="oto_trend_kirilimi",
    func=lambda prices, window=144, lag=5: _oto_trend(prices, window, lag, ["yukari_kirdi", "asagi_kirdi"]),
    param_specs=_OT_PARAMS, outputs=["yukari_kirdi", "asagi_kirdi"], display="panel",
    title="Oto Trend kırılımı"))

register(IndicatorDef(
    name="pozitif_uyumsuzluk",
    func=lambda prices: topluluk_yaklasik.divergence_table(prices),
    param_specs={}, outputs=["toplam", "rsi", "cci", "mfi", "macd", "di", "karma", "obv", "ult", "mo"],
    display="panel", title="Pozitif uyumsuzluk (9 gösterge)"))

# G-603: puan sistemi (Kıvanç, 70 koşul) ve eksik göstergeleri
from vela.indicators import puan  # noqa: E402

register(IndicatorDef(
    name="oscp",
    func=lambda prices, fast=5, slow=22: pd.DataFrame({"oscp": puan.oscp(prices["close"], int(fast), int(slow))}),
    param_specs={"fast": _WINDOW(5, 1, 200), "slow": _WINDOW(22, 2, 500)}, outputs=["oscp"], display="panel",
    levels=(0,), title="Fiyat osilatörü (puan)"))

register(IndicatorDef(
    name="stoch_yavas",
    func=lambda prices, window=5, slowing=5, d=3: puan.slow_stochastic(
        prices["high"], prices["low"], prices["close"], int(window), int(slowing), int(d)),
    param_specs={"window": _WINDOW(5, 1, 200), "slowing": _WINDOW(5, 1, 50), "d": _WINDOW(3, 1, 50)},
    outputs=["k", "d"], display="panel", levels=(20, 80), title="Yavaş stokastik"))

register(IndicatorDef(
    name="smi",
    func=lambda prices, window=5, smooth=3, double=3: pd.DataFrame({"smi": puan.smi(
        prices["high"], prices["low"], prices["close"], int(window), int(smooth), int(double))}),
    param_specs={"window": _WINDOW(5, 1, 200), "smooth": _WINDOW(3, 1, 50), "double": _WINDOW(3, 1, 50)},
    outputs=["smi"], display="panel", levels=(-40, 40), title="Stokastik Momentum Endeksi (SMI)"))

register(IndicatorDef(
    name="pmo",
    func=lambda prices, first=35, second=20, signal=10: puan.pmo(prices["close"], int(first), int(second), int(signal)),
    param_specs={"first": _WINDOW(35, 2, 200), "second": _WINDOW(20, 2, 200), "signal": _WINDOW(10, 1, 100)},
    outputs=["pmo", "sinyal"], display="panel", levels=(0,), title="Fiyat Momentum Osilatörü (PMO)"))

register(IndicatorDef(
    name="puan_sistemi",
    func=lambda prices: puan.score(prices),
    param_specs={}, outputs=["puan", "osilator", "ortalama", "ichimoku", "hacim", "mum"], display="panel",
    title="Puan sistemi (Kıvanç, 69 koşul)"))
