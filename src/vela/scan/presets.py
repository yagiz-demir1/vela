"""Tarayıcının hazır koşulları (G-520): menüden seçilip yan yana eklenen, sayıları değiştirilebilen koşullar.

Her koşul formül diline (G-065) bir kalıpla çevrilir: `{0}`, `{1}` yerine kullanıcının sayıları yazılır. Kalıplar
sadece geçmiş mumlara bakan fonksiyonlar kullanır (geleceğe bakmaz). Temel rasyolar `fk()` gibi oran adı içerdiği
için tarama o hisselerin finansal verisini indirir (fundamentals_pit.want).
"""

from __future__ import annotations

import math


def _p(name: str, default: float, low: float, high: float, step: float = 1) -> dict:
    return {"name": name, "default": default, "min": low, "max": high, "step": step}


DAYS = lambda default: _p("gün", default, 2, 500)  # noqa: E731
SHORT = lambda default: _p("kısa", default, 2, 500)  # noqa: E731
LONG = lambda default: _p("uzun", default, 2, 500)  # noqa: E731
LEVEL = lambda default, low, high, step=1: _p("eşik", default, low, high, step)  # noqa: E731
# G-521: geçmiş yüzdeliği (0–100)
PERCENT_RANK = lambda default: _p("yüzdelik", default, 1, 99)  # noqa: E731
PERCENT = lambda default, high=100: _p("%", default, 0.1, high, 0.1)  # noqa: E731

# (grup, [(kimlik, başlık, kalıp, [sayılar])])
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
    ]),
]

_BY_ID = {item[0]: item for _, items in GROUPS for item in items}


def catalog() -> list[dict]:
    """Menü için gruplar: [{"name", "items": [{"id", "label", "formula", "params"}]}]."""
    return [{"name": name, "items": [{"id": key, "label": label, "formula": formula, "params": [dict(p) for p in params]}
                                     for key, label, formula, params in items]}
            for name, items in GROUPS]


def _number_text(value: float) -> str:
    return str(int(value)) if float(value).is_integer() else f"{value:.6g}"


def render(key: str, values: list) -> str:
    """Hazır koşulu verilen sayılarla formül metnine çevirir; sayı eksik ya da aralık dışıysa ValueError."""
    if key not in _BY_ID:
        raise ValueError(f"Bilinmeyen hazır koşul: {key}")
    _, label, formula, params = _BY_ID[key]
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
