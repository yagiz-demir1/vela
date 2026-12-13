"""G-630 (12.12, Yağız): ucuzlamış, hacmi artan, olağandışı hareketli ve sektörüne göre aşırı satılmış hisse taraması.

Sektöre göre fark göstergeleri (`sektor_rsi_fark`, `sektor_getiri_fark`) aynı pazar + sektördeki diğer hisselerin
mumlarını endeks okuyucusundan alır; hazır taramalar Tarayıcı menüsünde.
"""

import json

import numpy as np
import pandas as pd
import pytest

from vela.data import fundamentals_pit
from vela.indicators import registry, relative, sector
from vela.indicators.formula import evaluate
from vela.indicators.rsi import rsi
from vela.scan import presets, scan
from vela.web.app import STATIC_DIR

BANKS = ["GARAN.IS", "AKBNK.IS", "ISCTR.IS", "VAKBN.IS", "YKBNK.IS", "ALBRK.IS", "HALKB.IS", "TSKB.IS"]
NEW_PRESETS = ["sektor_rsi_alti", "sektor_getiri_alti", "hacim_artiyor", "olagandisi_hareket", "firsat_ucuz_satilmis"]


def _frame(close, volume=1e6, symbol=None, start="2023-01-02"):
    close = pd.Series(np.asarray(close, dtype=float), index=pd.bdate_range(start, periods=len(close), name="date"))
    frame = pd.DataFrame({"open": close, "high": close * 1.01, "low": close * 0.99, "close": close,
                          "volume": volume if np.ndim(volume) == 0 else np.asarray(volume, dtype=float)})
    frame.attrs.update(symbol=symbol, timeframe="1d")
    return frame


def _walk(seed, days=300, drift=0.0):
    rng = np.random.default_rng(seed)
    return 100 * np.exp(np.cumsum(rng.normal(drift, 0.015, days)))


@pytest.fixture
def banks():
    """Bankalar (diğer 7 hisse) yükseliyor; AKBNK son 30 günde düşüyor."""
    frames = {ticker: _frame(_walk(i, drift=0.003), symbol=ticker) for i, ticker in enumerate(BANKS)}
    own = _walk(99, drift=0.003)
    own[-30:] = own[-31] * np.exp(np.cumsum(np.full(30, -0.01)))
    frames["AKBNK.IS"] = _frame(own, symbol="AKBNK.IS")
    return frames


def _loader(frames):
    def load(ticker, timeframe):
        if ticker not in frames:
            raise KeyError(ticker)
        return frames[ticker]
    return load


def test_peers_are_same_market_and_sector_stocks():
    assert sorted(sector.peers("AKBNK.IS")) == sorted(b for b in BANKS if b != "AKBNK.IS")
    assert sector.peers("XU100.IS") == []  # hisse değil
    assert sector.peers("YOKBOYLE") == []


def test_return_gap_is_own_return_minus_peer_median(banks):
    window = 20
    own = banks["AKBNK.IS"]
    with relative.use_loader(_loader(banks)):
        gap = registry.compute("sektor_getiri_fark", own, window=window)["sektor_getiri_fark"]
    others = [banks[t]["close"] for t in BANKS if t != "AKBNK.IS"]
    expected_last = (100 * (own["close"].iloc[-1] / own["close"].iloc[-1 - window] - 1)
                     - np.median([100 * (c.iloc[-1] / c.iloc[-1 - window] - 1) for c in others]))
    assert gap.iloc[-1] == pytest.approx(expected_last)
    assert gap.iloc[-1] < -20  # sektörü yükselirken düştü


def test_rsi_gap_is_own_rsi_minus_peer_median(banks):
    own = banks["AKBNK.IS"]
    with relative.use_loader(_loader(banks)):
        gap = registry.compute("sektor_rsi_fark", own, window=14)["sektor_rsi_fark"]
    peers_rsi = [rsi(banks[t]["close"], 14).iloc[-1] for t in BANKS if t != "AKBNK.IS"]
    assert gap.iloc[-1] == pytest.approx(rsi(own["close"], 14).iloc[-1] - np.median(peers_rsi))
    assert gap.iloc[-1] < -10
    assert gap.iloc[:14].isna().all()


def test_empty_without_loader_or_with_too_few_peers(banks):
    own = banks["AKBNK.IS"]
    assert registry.compute("sektor_rsi_fark", own)["sektor_rsi_fark"].isna().all()  # okuyucu yok (strateji testi)
    few = {t: banks[t] for t in ["AKBNK.IS", "GARAN.IS", "ISCTR.IS"]}  # sektörde 7 banka var ama 2'si okunabiliyor
    with relative.use_loader(_loader(few)), pytest.raises(ValueError, match="okunamadı"):
        registry.compute("sektor_rsi_fark", own)  # taramada satır hatası olur, sessizce "sağlayan yok" denmez
    kords = _frame(_walk(5), symbol="KORDS.IS")  # BIST'te tek tekstil şirketi
    with relative.use_loader(_loader(banks)):
        assert registry.compute("sektor_getiri_fark", kords)["sektor_getiri_fark"].isna().all()


def test_does_not_look_ahead_into_peer_prices(banks):
    own = banks["AKBNK.IS"]
    cut = 250
    with relative.use_loader(_loader(banks)):
        full = registry.compute("sektor_rsi_fark", own)["sektor_rsi_fark"]
    short = {t: f.iloc[:cut] for t, f in banks.items()}
    short_own = own.iloc[:cut].copy()
    short_own.attrs.update(own.attrs)
    with relative.use_loader(_loader(short)):
        part = registry.compute("sektor_rsi_fark", short_own)["sektor_rsi_fark"]
    np.testing.assert_allclose(part.to_numpy(), full.iloc[:cut].to_numpy())


def test_new_presets_render_and_give_true_or_false():
    frame = _frame(_walk(3, 400))
    for column in fundamentals_pit.COLUMNS:
        frame[column] = 5.0
    for key in NEW_PRESETS:
        item = next(i for g in presets.catalog() for i in g["items"] if i["id"] == key)
        result = evaluate(presets.render(key, [p["default"] for p in item["params"]]), frame)
        assert result.dtype == bool and len(result) == 400


def test_volume_and_unusual_move_presets():
    close = np.full(120, 100.0) * np.exp(np.cumsum(np.random.default_rng(2).normal(0, 0.01, 120)))
    volume = np.full(120, 1e6)
    calm = _frame(close, volume)
    assert not evaluate(presets.render("hacim_artiyor", [1.5]), calm).iloc[-1]
    assert not evaluate(presets.render("olagandisi_hareket", [2.5]), calm).iloc[-1]
    flat = _frame(np.r_[np.full(119, 100.0), 100.5], volume)  # 60+ gün işlem görmedi, sonra %0,5: olağandışı değil
    assert not evaluate(presets.render("olagandisi_hareket", [2.5]), flat).iloc[-1]
    close[-3] = close[-4] * 0.9  # %10 düşüş (günlük oynaklık ~%1)
    close[-2:] = close[-3]
    volume[-5:] = 3e6
    busy = _frame(close, volume)
    assert evaluate(presets.render("hacim_artiyor", [1.5]), busy).iloc[-1]
    assert evaluate(presets.render("olagandisi_hareket", [2.5]), busy).iloc[-1]


def test_combined_scan_finds_cheap_oversold_stock_with_volume_and_move(banks):
    """AKBNK: F/K kendi geçmişinin en düşük diliminde, hacim artıyor, büyük düşüş günü, sektörünün RSI'ının çok altında."""
    own = banks["AKBNK.IS"].copy()
    own.attrs.update(banks["AKBNK.IS"].attrs)
    own.loc[own.index[-5:], "volume"] = 3e6
    own.loc[own.index[-2], "close"] = own["close"].iloc[-3] * 0.9
    own.loc[own.index[-1], "close"] = own["close"].iloc[-2]
    for column in fundamentals_pit.COLUMNS:
        own[column] = np.nan
    own["fin_fk"] = np.linspace(20, 5, len(own))  # F/K hep düştü: bugün geçmişinin en düşüğü
    item = next(i for g in presets.catalog() for i in g["items"] if i["id"] == "firsat_ucuz_satilmis")
    formula = presets.render("firsat_ucuz_satilmis", [p["default"] for p in item["params"]])
    with relative.use_loader(_loader({**banks, "AKBNK.IS": own})):
        assert evaluate(formula, own).iloc[-1]
        expensive = own.copy()
        expensive.attrs.update(own.attrs)
        expensive["fin_fk"] = np.linspace(5, 20, len(own))  # bugün geçmişinin en pahalısı
        assert not evaluate(formula, expensive).iloc[-1]
    assert not evaluate(formula, own).iloc[-1]  # sektör verisi yoksa sağlamaz


def test_scan_uses_peer_prices_through_loader(tmp_path, banks, monkeypatch):
    from vela.data.store import write_prices
    for ticker, frame in banks.items():
        write_prices(ticker, frame[["open", "high", "low", "close", "volume"]], timeframe="1d", root=tmp_path)
    load = _loader(banks)
    with relative.use_loader(load):
        table = scan(BANKS, "sektor_getiri_fark(20) < -20", root=tmp_path)
    assert table["symbol"].tolist() == ["AKBNK.IS"]


def test_texts_have_english_and_german_translations():
    texts = {"fark"}
    for group in presets.catalog():
        for item in group["items"]:
            if item["id"] in NEW_PRESETS:
                texts.add(item["label"])
                if item["note"]:
                    texts.add(item["note"])
                texts.update(p["name"] for p in item["params"])
    texts.update(registry.get(name).title for name in ("sektor_rsi_fark", "sektor_getiri_fark"))
    for language in ("en", "de"):
        dictionary = json.loads((STATIC_DIR / "i18n" / f"{language}.json").read_text(encoding="utf-8"))
        assert sorted(t for t in texts - {"%"} if t not in dictionary["exact"]) == [], language  # "%" her dilde aynı
