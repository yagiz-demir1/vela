"""G-119 kabul testi: nakit getirisi serileri (Claude yazdı, 06.12).

Görevin "Bitme şartı" bölümünden önceden yazıldı. Görev bittiği için artık sıradan bir testtir.
"""

import numpy as np
import pandas as pd
import pytest

import vela.data.cash as cash

from vela.data.rates import daily_cash_returns, load_rates  # noqa: E402

INDEX = pd.bdate_range("2024-02-26", "2024-03-08")  # 10 işlem günü; 1 Mart Cuma, 4 Mart Pazartesi


@pytest.fixture
def rates_dir(tmp_path):
    folder = tmp_path / "faiz"
    folder.mkdir()
    (folder / "TRY.csv").write_text("date,annual_pct\n2024-01-01,45.0\n2024-03-01,50.0\n", encoding="utf-8")
    (folder / "USD.csv").write_text("date,annual_pct\n2010-01-01,5.0\n", encoding="utf-8")
    return folder


def test_same_currency_idle_and_risk_free_are_the_local_cash_return(rates_dir):
    out = cash.cash_series(INDEX, "TRY", rates_dir=rates_dir)
    assert set(out) == {"idle", "risk_free", "notes"}
    expected = daily_cash_returns(INDEX, load_rates("TRY", rates_dir))
    pd.testing.assert_series_equal(out["idle"], expected, check_names=False)
    pd.testing.assert_series_equal(out["risk_free"], expected, check_names=False)
    assert out["notes"] == []
    assert out["idle"].iloc[0] == 0.0
    assert out["idle"].iloc[1] == pytest.approx(1.45 ** (1 / 365) - 1)                    # Salı: Pazartesi geçerli oran %45
    assert out["idle"].loc["2024-03-04"] == pytest.approx(1.50 ** (3 / 365) - 1)          # Pazartesi: Cuma'dan beri 3 gün, %50
    same = cash.cash_series(INDEX, "TRY", "TRY", rates_dir=rates_dir)
    pd.testing.assert_series_equal(same["idle"], out["idle"])
    usd = cash.cash_series(INDEX, "USD", "USD", rates_dir=rates_dir)  # USD varlık: kur gerekmez
    pd.testing.assert_series_equal(usd["idle"], usd["risk_free"], check_names=False)
    assert usd["idle"].iloc[1] == pytest.approx(1.05 ** (1 / 365) - 1)


def test_usd_measure_converts_idle_cash_and_uses_usd_risk_free(rates_dir):
    fx = pd.Series(np.linspace(0.0320, 0.0300, len(INDEX)), index=INDEX)  # 1 TL'nin dolar değeri (TL değer kaybediyor)
    out = cash.cash_series(INDEX, "TRY", "USD", usd_per_unit=fx, rates_dir=rates_dir)
    local = daily_cash_returns(INDEX, load_rates("TRY", rates_dir))
    expected = (1 + local) * (fx / fx.shift(1)).fillna(1.0) - 1
    np.testing.assert_allclose(out["idle"].to_numpy(), expected.to_numpy(), rtol=0, atol=1e-15)
    assert out["idle"].iloc[0] == 0.0 and out["idle"].index.equals(INDEX)
    assert out["idle"].iloc[1] < 0  # TL faizi kur kaybını karşılamıyor: dolar bazında nakit eksi
    pd.testing.assert_series_equal(out["risk_free"], daily_cash_returns(INDEX, load_rates("USD", rates_dir)),
                                   check_names=False)
    assert out["notes"] == []
    assert not out["idle"].isna().any() and not out["risk_free"].isna().any()


def test_invalid_inputs(rates_dir):
    fx = pd.Series(0.03, index=INDEX)
    with pytest.raises(ValueError, match="usd_per_unit"):
        cash.cash_series(INDEX, "TRY", "USD", rates_dir=rates_dir)                       # kur verilmedi
    with pytest.raises(ValueError, match="usd_per_unit"):
        cash.cash_series(INDEX, "TRY", "USD", usd_per_unit=fx.iloc[:-1], rates_dir=rates_dir)  # farklı tarihler
    with pytest.raises(ValueError, match="usd_per_unit"):
        cash.cash_series(INDEX, "TRY", "USD", usd_per_unit=fx.where(fx.index != INDEX[3]), rates_dir=rates_dir)  # NaN
    with pytest.raises(ValueError, match="usd_per_unit"):
        cash.cash_series(INDEX, "TRY", "USD", usd_per_unit=fx * 0, rates_dir=rates_dir)  # pozitif değil
    # G-341 (Yağız 11.12): TRY ve EUR ölçümü de var; kur verilmeden çevrilmez.
    with pytest.raises(ValueError, match="EUR"):
        cash.cash_series(INDEX, "TRY", "EUR", rates_dir=rates_dir)


def test_notes_for_missing_or_late_rate_data(rates_dir):
    out = cash.cash_series(INDEX, "GBP", rates_dir=rates_dir)
    assert out["notes"] == ["GBP için faiz verisi yok; nakit getirisi 0 sayıldı."]
    assert (out["idle"] == 0).all() and (out["risk_free"] == 0).all() and out["idle"].index.equals(INDEX)

    early = pd.bdate_range("2023-12-25", "2024-01-05")
    out = cash.cash_series(early, "TRY", rates_dir=rates_dir)
    assert out["notes"] == ["TRY faiz verisi 2024-01-01 tarihinde başlıyor; daha eski günlerde nakit getirisi 0 sayıldı."]
    assert (out["idle"].loc[:"2024-01-01"] == 0).all() and out["idle"].loc["2024-01-02"] > 0

    fx = pd.Series(1.25, index=INDEX)
    out = cash.cash_series(INDEX, "GBP", "USD", usd_per_unit=fx, rates_dir=rates_dir)
    assert out["notes"] == ["GBP için faiz verisi yok; nakit getirisi 0 sayıldı."]   # USD verisi var: tek not
    assert (out["idle"] == 0).all() and out["risk_free"].iloc[1] > 0

    exact = cash.cash_series(pd.bdate_range("2024-01-01", "2024-01-05"), "TRY", rates_dir=rates_dir)
    assert exact["notes"] == []  # ilk gün ilk faiz tarihine eşit: not yok


def test_empty_index_and_default_folder(rates_dir, monkeypatch):
    out = cash.cash_series(pd.DatetimeIndex([]), "TRY", rates_dir=rates_dir)
    assert len(out["idle"]) == 0 and len(out["risk_free"]) == 0 and out["notes"] == []
    monkeypatch.setenv("VELA_FAIZ_DIR", str(rates_dir))  # rates_dir verilmezse varsayılan klasör
    assert cash.cash_series(INDEX, "TRY")["idle"].iloc[1] == pytest.approx(1.45 ** (1 / 365) - 1)
