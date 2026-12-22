"""G-909: Yahoo'ya ulaşılamaması "sembol bulunamadı"dan ayrılır; başarısız indirme önbelleğe "tamam" diye yazılmaz."""

import json
import logging
import threading

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from vela.data import intraday, yahoo_errors
from vela.data.loader import _fetch_yfinance as real_fetch
from vela.data.loader import load_prices
from vela.web.app import create_app

NETWORK = "ConnectionError('Failed to perform, curl: (6) Could not resolve host: query1.finance.yahoo.com')"
LIMITED = "YFRateLimitError('Too Many Requests. Rate limited. Try after a while.')"
MISSING = "possibly delisted; no timezone found"


def frame(start="2024-01-01", days=5):
    index = pd.bdate_range(start, periods=days, name="date")
    return pd.DataFrame({"open": 10.0, "high": 11.0, "low": 9.0, "close": 10.0, "volume": 5.0}, index=index)


def failing_download(reason, table=None):
    """yfinance.download gibi davranır: hatayı fırlatmaz, günlüğe yazar ve boş tablo döndürür."""
    def download(ticker, **kwargs):
        logging.getLogger("yfinance").error("['%s']: %s", ticker, reason)
        return pd.DataFrame() if table is None else table
    return download


@pytest.mark.parametrize("reason, kind, words", [
    (NETWORK, "network", "ulaşılamadı"),
    ("Timeout('Operation timed out after 10001 milliseconds')", "network", "ulaşılamadı"),
    (LIMITED, "limit", "sınır"),
    ("KeyError('chart')", "other", "beklenmeyen"),
])
def test_swallowed_yahoo_error_is_raised_with_its_reason(monkeypatch, reason, kind, words):
    monkeypatch.setattr("yfinance.download", failing_download(reason))
    with pytest.raises(yahoo_errors.SourceError) as caught:
        yahoo_errors.download("AAPL", start="2024-01-01")
    assert caught.value.kind == kind
    assert words in str(caught.value)
    assert "AAPL" not in str(caught.value)  # sembolü çağıran yazar: iki kez görünmesin


@pytest.mark.parametrize("reason", [MISSING, "possibly delisted; no price data found  (1d 2024-01-01 -> 2024-01-06)",
                                    "Data doesn't exist for startDate = 1, endDate = 2", "Yahoo'nun başka bir açıklaması"])
def test_unknown_symbol_is_an_empty_answer_not_a_network_error(monkeypatch, reason):
    monkeypatch.setattr("yfinance.download", failing_download(reason))
    assert yahoo_errors.download("YOKBOYLE", start="2024-01-01").empty


def test_network_error_behind_a_missing_timezone_is_found(monkeypatch):
    """yfinance 1.8: ağ kesikken son satır "no timezone found"dur, asıl neden bir önceki satırdadır."""
    def download(ticker, threads=True, **kwargs):
        def work():
            logging.getLogger("yfinance").error("Failed to get ticker '%s' reason: Could not resolve host", ticker)
        if threads:  # varsayılan: ayrı iş parçacığı
            worker = threading.Thread(target=work)
            worker.start()
            worker.join()
        else:
            work()
        return failing_download(MISSING)(ticker)
    monkeypatch.setattr("yfinance.download", download)
    with pytest.raises(yahoo_errors.SourceError) as caught:
        yahoo_errors.download("AAPL")
    assert caught.value.kind == "network"


def test_cached_negative_price_is_not_an_empty_cache(tmp_path):
    asked = []

    def oil(*args):
        asked.append(args)
        return frame("2020-04-20", 1).assign(open=-20.0, high=-10.0, low=-40.0, close=-37.63)

    for _ in range(2):
        assert load_prices("CL=F", "2020-04-20", "2020-04-21", source=oil, cache_dir=str(tmp_path))["close"].iloc[0] == -37.63
    assert len(asked) == 1


def test_logged_error_with_data_is_ignored(monkeypatch):
    monkeypatch.setattr("yfinance.download", failing_download(NETWORK, frame()))
    assert len(yahoo_errors.download("AAPL")) == 5


def test_error_of_another_thread_is_not_taken(monkeypatch):
    def download(ticker, **kwargs):
        other = threading.Thread(target=failing_download(NETWORK), args=("MSFT",))
        other.start()
        other.join()
        return pd.DataFrame()
    monkeypatch.setattr("yfinance.download", download)
    assert yahoo_errors.download("AAPL").empty


def test_failed_first_download_is_not_remembered_as_done(monkeypatch, tmp_path):
    monkeypatch.setattr("vela.data.loader._fetch_yfinance", real_fetch)
    monkeypatch.setattr("yfinance.download", failing_download(NETWORK))
    with pytest.raises(yahoo_errors.SourceError):
        load_prices("AAPL", "2024-01-01", "2024-01-08", cache_dir=str(tmp_path / "bos"))
    assert not (tmp_path / "bos").exists()


def test_empty_answer_does_not_hide_the_history_later(tmp_path):
    with pytest.raises(ValueError):
        load_prices("AAPL", "2024-01-01", "2024-01-08", source=lambda *a: pd.DataFrame(), cache_dir=str(tmp_path))
    asked = []

    def source(ticker, start, end):
        asked.append(start)
        return frame()

    assert len(load_prices("AAPL", "2024-01-01", "2024-01-09", source=source, cache_dir=str(tmp_path))) == 5
    assert asked == ["2024-01-01"]


def test_empty_cache_written_by_old_version_is_downloaded_again(tmp_path):
    pd.DataFrame(columns=["open", "high", "low", "close", "volume", "raw_close"]).to_csv(tmp_path / "AAPL.csv")
    (tmp_path / "AAPL.json").write_text(json.dumps({"start": "2024-01-01", "end": "2024-01-08"}), encoding="utf-8")
    df = load_prices("AAPL", "2024-01-01", "2024-01-08", source=lambda *a: frame(), cache_dir=str(tmp_path))
    assert len(df) == 5


def test_failed_update_keeps_missing_days_open(tmp_path):
    load_prices("AAPL", "2024-01-01", "2024-01-08", source=lambda *a: frame(), cache_dir=str(tmp_path))

    def broken(*args):
        raise yahoo_errors.SourceError("network")

    with pytest.raises(yahoo_errors.SourceError):
        load_prices("AAPL", "2024-01-01", "2024-01-15", source=broken, cache_dir=str(tmp_path))
    df = load_prices("AAPL", "2024-01-01", "2024-01-15", source=lambda *a: frame("2024-01-05", 6), cache_dir=str(tmp_path))
    assert df.index.max() == pd.Timestamp("2024-01-12")


def test_hourly_download_reports_the_network_error(monkeypatch, tmp_path):
    monkeypatch.setattr("yfinance.download", failing_download(NETWORK))
    result = intraday.update_hourly_store(["AAPL"], root=tmp_path)
    assert "ulaşılamadı" in result["hatalar"]["AAPL"]


def candles_error(tmp_path, source, timeframe="1d"):
    client = TestClient(create_app(source=source, hourly_source=source, store_root=tmp_path / "depo"))
    answer = client.get(f"/api/candles?symbol=AAPL&timeframe={timeframe}")
    assert answer.status_code == 502
    return answer.json()["detail"]


@pytest.fixture(autouse=True)
def own_cache(monkeypatch, tmp_path):
    monkeypatch.setenv("VELA_CACHE_DIR", str(tmp_path / "onbellek"))


def test_message_names_the_symbol_once(tmp_path):
    def unreachable(*args):
        raise yahoo_errors.SourceError("network")

    network = candles_error(tmp_path, unreachable)
    assert network.startswith("AAPL için veri alınamadı: Yahoo'ya ulaşılamadı")
    missing = candles_error(tmp_path, lambda *a: pd.DataFrame())
    assert "bulunamadı" in missing
    assert (network.count("AAPL"), missing.count("AAPL")) == (1, 1)


def test_reasons_are_translated():
    from pathlib import Path

    import vela.web

    folder = Path(vela.web.__file__).parent / "static" / "i18n"
    for language in ("en", "de"):
        exact = json.loads((folder / f"{language}.json").read_text(encoding="utf-8"))["exact"]
        assert set(yahoo_errors.MESSAGES.values()) <= set(exact)
