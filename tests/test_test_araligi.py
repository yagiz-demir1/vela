"""G-395: kullanıcı strateji testinin tarih aralığını seçer; varsayılan dönemler ayrı uçtan okunur. Ağa çıkılmaz."""

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from final_period import single_url
from vela.strategies.python_strategy import compile_strategy, lookahead_dates
from vela.web.app import create_app

BASE = "http://127.0.0.1:8000"
OWN = {"Origin": BASE}
MA = '@strateji(ad="Ortalama üstü", parametreler={"n": 20})\ndef o(f, g, p):\n    return f.close > g.sma(p.n), f.close < g.sma(p.n)\n'
INDEX = pd.bdate_range("2016-01-01", "2023-12-29", name="date")
CUTOFF = "2022-01-03"


def source(ticker, start, end):
    rng = np.random.default_rng(sum(map(ord, ticker)))
    close = 100 * np.exp(np.cumsum(rng.normal(0.0003, 0.012, len(INDEX))))
    return pd.DataFrame({"open": close, "high": close * 1.004, "low": close * 0.996, "close": close,
                         "volume": 1000.0}, index=INDEX)


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("VELA_HOLDOUT_START", CUTOFF)

    def runner(code, frames, params=None, **kwargs):
        strategy = compile_strategy(code)
        return {"name": strategy.name, "params": strategy.params, "direction": strategy.direction,
                "positions": {s: strategy.positions(df) for s, df in frames.items()}, "errors": {},
                "lookahead": {s: lookahead_dates(strategy, frames[s]) for s in list(frames)[:1]}}

    app = create_app(source=source, store_root=tmp_path / "depo", results_db=tmp_path / "sonuc.sqlite",
                     research_runner=runner)
    return TestClient(app, base_url=BASE)


def run(client, period="gelistirme", **dates):
    body = {"symbol": "GARAN.IS", "timeframe": "1d", "code": MA, "cost_bps": 10, "period": period, **dates}
    return client.post(single_url(client, period), json=body, headers=OWN)


def days(result):
    return pd.to_datetime([point["time"] for point in result["equity"]], unit="s")


def test_tarih_verilmezse_eski_davranis(client):
    result = run(client).json()
    assert days(result)[0] == INDEX[0]
    assert days(result)[-1] < pd.Timestamp(CUTOFF)
    assert result["range"] == {"start": None, "end": None}


def test_gelistirmede_secilen_aralik(client):
    result = run(client, start="2018-01-01", end="2019-12-31").json()
    assert days(result)[0] == pd.Timestamp("2018-01-01")
    assert days(result)[-1] == pd.Timestamp("2019-12-31")
    assert result["range"] == {"start": "2018-01-01", "end": "2019-12-31"}


def test_gelistirmede_bitis_sinira_kirpilir(client):
    result = run(client, start="2020-01-01", end="2023-06-30").json()
    assert days(result)[-1] < pd.Timestamp(CUTOFF)
    assert any("ayrılmış" in text for text in result["notes"])


def test_finalde_baslangic_sinira_kirpilir(client):
    result = run(client, period="final", start="2019-01-01").json()
    assert days(result)[0] == pd.Timestamp(CUTOFF)
    assert any("ayrılmış" in text for text in result["notes"])


def test_finalde_secilen_bitis(client):
    result = run(client, period="final", end="2022-12-30").json()
    assert days(result)[0] == pd.Timestamp(CUTOFF)
    assert days(result)[-1] == pd.Timestamp("2022-12-30")


def test_ters_aralik_reddedilir(client):
    assert run(client, start="2019-01-01", end="2018-01-01").status_code == 400


def test_bos_aralik_reddedilir(client):
    assert run(client, start="2010-01-01", end="2012-01-01").status_code == 400


def test_varsayilan_donemler(client):
    response = client.get("/api/strategy/periods", params={"symbol": "GARAN.IS"})
    assert response.status_code == 200
    assert response.json() == {"symbol": "GARAN.IS", "development": {"start": "2016-01-01", "end": "2021-12-31"},
                               "final": {"start": "2022-01-03", "end": "2023-12-29"}, "cutoff": CUTOFF, "first_day": "2016-01-01"}


def test_varsayilan_donemler_bilinmeyen_sembol(client):
    assert client.get("/api/strategy/periods", params={"symbol": "YOK.IS"}).status_code == 404


def test_sinir_kullanici_tarafindan_tasinir(client):
    """Yağız 11.12 (kart): final sınırı da ayarlanabilir; varsayılandan sonraya alınınca uyarı yazar."""
    result = run(client, cutoff="2023-06-01").json()
    assert days(result)[-1] < pd.Timestamp("2023-06-01")
    assert days(result)[-1] > pd.Timestamp(CUTOFF)
    assert result["cutoff"] == "2023-06-01"
    assert any("saklanan" in text and "aşırı uyum" in text for text in result["notes"])
    final = run(client, period="final", cutoff="2023-06-01").json()
    assert days(final)[0] >= pd.Timestamp("2023-06-01")


def test_sinir_one_alininca_uyari_yok(client):
    result = run(client, cutoff="2020-01-02").json()
    assert days(result)[-1] < pd.Timestamp("2020-01-02")
    assert not any("aşırı uyum" in text for text in result["notes"])


def test_sinir_verinin_disinda_reddedilir(client):
    assert run(client, cutoff="2010-01-01").status_code == 400
    assert run(client, period="final", cutoff="2030-01-01").status_code == 400
