"""Sanal portföy günlüğü (forward journal) modülü testleri (G-053)."""

from pathlib import Path

import numpy as np
import pandas as pd

from vela.forward import FORWARD_SET
from vela.forward.journal import forward_equity, record_signals
from vela.forward.run import main as forward_run_main


def _create_dummy_df(dates: list[str], price_mult: float = 1.0) -> pd.DataFrame:
    """Test için basit OHLCV veri tablosu oluşturur."""
    idx = pd.DatetimeIndex(dates)
    base = 100.0 * price_mult
    n = len(dates)
    prices = [base + i * 1.5 for i in range(n)]
    df = pd.DataFrame(
        {
            "open": prices,
            "high": [p + 2.0 for p in prices],
            "low": [p - 2.0 for p in prices],
            "close": prices,
            "volume": [1000.0] * n,
        },
        index=idx,
    )
    return df


def test_forward_set_structure():
    """FORWARD_SET tanımının 21 varlık x 5 klasik strateji içerdiğini ve yapısını doğrular."""
    assert isinstance(FORWARD_SET, list)
    # 21 çekirdek evren varlığı x 5 klasik strateji = 105 girdi
    assert len(FORWARD_SET) == 105
    for item in FORWARD_SET:
        assert "ticker" in item
        assert "strategy" in item
        assert "params" in item
        assert isinstance(item["params"], dict)


def test_record_signals_first_call_and_idempotency(tmp_path):
    """İlk çağrıda kayıtların eklendiğini, ikinci çağrıda 0 eklenip dosyanın bayt bayt aynı kaldığını test eder."""
    journal_path = tmp_path / "journal.csv"
    asof = "2023-01-02"
    dates = ["2023-01-01", "2023-01-02"]
    df = _create_dummy_df(dates)

    def source(ticker, start, end):
        return df

    # Sadece 2 girdi ile deneyelim (hız için)
    entries = FORWARD_SET[:2]

    added = record_signals(asof, journal_path, source=source, entries=entries)
    assert added == 2
    assert journal_path.exists()

    content_first = journal_path.read_bytes()

    # İkinci çağrı (aynı gün)
    added2 = record_signals(asof, journal_path, source=source, entries=entries)
    assert added2 == 0
    content_second = journal_path.read_bytes()
    assert content_first == content_second


def test_record_signals_different_days(tmp_path):
    """Ertesi gün eklenen satırların eskileri değiştirmediğini doğrular."""
    journal_path = tmp_path / "journal.csv"
    dates = ["2023-01-01", "2023-01-02", "2023-01-03"]
    df = _create_dummy_df(dates)

    def source(ticker, start, end):
        return df

    entries = FORWARD_SET[:1]

    record_signals("2023-01-02", journal_path, source=source, entries=entries)
    record_signals("2023-01-03", journal_path, source=source, entries=entries)

    res = pd.read_csv(journal_path)
    assert len(res) == 2
    assert res.iloc[0]["asof"] == "2023-01-02"
    assert res.iloc[1]["asof"] == "2023-01-03"


def test_record_signals_holiday_skip(tmp_path):
    """Tatil günlerinde (verisi olmayan) varlığın atlandığını doğrular."""
    journal_path = tmp_path / "journal.csv"
    asof = "2023-01-02"
    df = _create_dummy_df(["2023-01-01"])

    def source(ticker, start, end):
        return df

    entries = FORWARD_SET[:1]
    added = record_signals(asof, journal_path, source=source, entries=entries)
    assert added == 0
    assert not journal_path.exists()


def test_forward_equity_calculation(tmp_path):
    """forward_equity'nin ardışık kayıtlardan doğru getiri hesapladığını doğrular."""
    journal_path = tmp_path / "journal.csv"
    # Elle veri hazırlayalım
    # D1: Pos 1, Close 100
    # D2: Pos 0.5, Close 110 -> Getiri = 1 * (110/100 - 1) = 0.1. Equity = 1.1
    # D3: Pos 1, Close 121 -> Getiri = 0.5 * (121/110 - 1) = 0.05. Equity = 1.1 * 1.05 = 1.155
    data = [
        {
            "asof": "2023-01-01",
            "ticker": "T1",
            "strategy": "S1",
            "params": "{}",
            "position": 1.0,
            "close": 100.0,
            "code_version": "v1",
            "recorded_at": "now",
        },
        {
            "asof": "2023-01-02",
            "ticker": "T1",
            "strategy": "S1",
            "params": "{}",
            "position": 0.5,
            "close": 110.0,
            "code_version": "v1",
            "recorded_at": "now",
        },
        {
            "asof": "2023-01-03",
            "ticker": "T1",
            "strategy": "S1",
            "params": "{}",
            "position": 1.0,
            "close": 121.0,
            "code_version": "v1",
            "recorded_at": "now",
        },
    ]
    pd.DataFrame(data).to_csv(journal_path, index=False)

    eq = forward_equity(journal_path)
    t1 = eq[eq["ticker"] == "T1"].sort_values("asof")
    assert len(t1) == 3

    # Bench Equity (Al-tut): 1.0, 1.1, 1.21
    np.testing.assert_allclose(t1["bench_equity"].values, [1.0, 1.1, 1.21])
    # Strat Equity: 1.0, 1.1, 1.155
    np.testing.assert_allclose(t1["strat_equity"].values, [1.0, 1.1, 1.155])


def test_no_lookahead(tmp_path):
    """Sinyalin sadece asof tarihine kadarki veriyle hesaplandığını doğrular."""
    journal_path = tmp_path / "journal.csv"
    asof = "2023-01-02"

    # 01-01 -> 100, 01-02 -> 101.5, 01-03 -> 103.
    df_full = _create_dummy_df(["2023-01-01", "2023-01-02", "2023-01-03"])

    def source(ticker, start, end):
        return df_full

    # ma_crossover ile test edelim (fast=1, slow=2 için 2 gün yeterli).
    entries = [{"ticker": "AAPL", "strategy": "ma_crossover", "params": {"fast": 1, "slow": 2}}]

    record_signals(asof, journal_path, source=source, entries=entries)
    assert journal_path.exists()
    res1 = pd.read_csv(journal_path)
    pos1 = res1.iloc[0]["position"]

    # 01-03 verisini aşırı değiştirsek bile (gelecek), 01-02 sinyali değişmemeli.
    df_full.loc["2023-01-03", "close"] = 0.01
    journal_path2 = tmp_path / "journal2.csv"
    record_signals(asof, journal_path2, source=source, entries=entries)
    assert journal_path2.exists()
    res2 = pd.read_csv(journal_path2)
    pos2 = res2.iloc[0]["position"]

    assert pos1 == pos2


def test_forward_run_main(tmp_path, monkeypatch):
    """CLI arayüzünün (main) çalıştığını doğrular. Gün verilmezse eksik günler yazılır (G-1069), verilirse o gün."""
    journal_path = tmp_path / "cli_journal.csv"

    import vela.forward.journal as journal_mod

    calls = []

    def mock_record(asof, journal_path, **kwargs):
        calls.append(asof)
        Path(journal_path).write_text("dummy")
        return 42

    monkeypatch.setattr(journal_mod, "record_signals", mock_record)
    monkeypatch.setattr(journal_mod, "record_pending", lambda path, **kwargs: mock_record("eksikler", path))

    assert forward_run_main(["--journal", str(journal_path)]) == 0
    assert forward_run_main(["--asof", "2026-12-18", "--journal", str(journal_path)]) == 0
    assert calls == ["eksikler", "2026-12-18"]  # sahte fonksiyonlar gerçekten çağrıldı (internete çıkılmadı)



# --- İnceleme ekleri (Claude, G-053) ---


def test_split_between_days_does_not_create_fake_loss(tmp_path):
    """İki kayıt arasında 2'ye 1 bölünme: geçmiş yarıya ölçeklenir, getiri aynı indirmeden hesaplanır."""
    journal_path = tmp_path / "journal.csv"
    entries = [{"ticker": "T1", "strategy": "ma_crossover", "params": {"fast": 1, "slow": 2}}]
    day1 = _create_dummy_df(["2023-01-02", "2023-01-03"])  # kapanış 100, 101.5
    record_signals("2023-01-03", journal_path, source=lambda *a, **k: day1, entries=entries,
                   cache_dir=str(tmp_path / "c1"))
    # Ertesi gün bölünme: sağlayıcı geçmişi yarıya indirir (101.5 → 50.75); bugünkü kapanış 51.0
    day2 = pd.DataFrame({"open": [50.0, 50.75, 51.0], "high": [50.0, 50.75, 51.0], "low": [50.0, 50.75, 51.0],
                         "close": [50.0, 50.75, 51.0], "volume": 1000.0},
                        index=pd.DatetimeIndex(["2023-01-02", "2023-01-03", "2023-01-04"]))
    record_signals("2023-01-04", journal_path, source=lambda *a, **k: day2, entries=entries,
                   cache_dir=str(tmp_path / "c2"))
    eq = forward_equity(journal_path).sort_values("asof")
    np.testing.assert_allclose(eq["bench_equity"].to_numpy(), [1.0, 51.0 / 50.75])  # +%0,5, −%50 değil


def test_gap_in_journal_falls_back_to_previous_close(tmp_path):
    """Arada kayıt yoksa (iş çalışmadı) getiri önceki kaydın kapanışından hesaplanır."""
    journal_path = tmp_path / "journal.csv"
    rows = [
        {"asof": "2023-01-02", "ticker": "T", "strategy": "S", "params": "{}", "position": 1.0, "close": 100.0,
         "prev_date": "", "prev_close": float("nan"), "code_version": "v", "recorded_at": "x"},
        {"asof": "2023-01-04", "ticker": "T", "strategy": "S", "params": "{}", "position": 1.0, "close": 110.0,
         "prev_date": "2023-01-03", "prev_close": 105.0, "code_version": "v", "recorded_at": "x"},
    ]
    pd.DataFrame(rows).to_csv(journal_path, index=False)
    eq = forward_equity(journal_path).sort_values("asof")
    np.testing.assert_allclose(eq["strat_equity"].to_numpy(), [1.0, 1.1])


def test_errors_are_collected_and_cli_reports_them(tmp_path, monkeypatch, capsys):
    """Kaynak hata verirse girdi atlanır ama hata listesine yazılır; komut satırı 1 döner."""
    def broken(*args, **kwargs):
        raise ConnectionError("ağ yok")

    errors = []
    added = record_signals("2023-01-03", tmp_path / "j.csv", source=broken,
                           entries=[{"ticker": "T1", "strategy": "macd", "params": {}}], errors=errors,
                           cache_dir=str(tmp_path / "c"))
    assert added == 0
    assert errors and errors[0][0] == "T1" and "ağ yok" in errors[0][2]

    import vela.forward.journal as journal_mod

    def failing_record(asof, journal_path, errors=None, **kwargs):
        errors.append(("AAPL", "macd", "ConnectionError: ağ yok"))
        return 0

    monkeypatch.setattr(journal_mod, "record_signals", failing_record)
    assert forward_run_main(["--asof", "2023-01-03", "--journal", str(tmp_path / "j.csv")]) == 1
    assert "AAPL / macd" in capsys.readouterr().err
