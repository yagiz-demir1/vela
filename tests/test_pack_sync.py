"""Veri paketini indirme ve fiyatı önce paketten okuma (G-621, `vela.data.pack_sync`)."""

import hashlib
import json
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from vela.data import loader, pack, pack_sync

NOW = datetime(2026, 12, 9, 8, 0)


def adjusted(start, end, close=100.0):
    index = pd.bdate_range(start, end)
    raw = np.array([close + 0.5 * i for i in range(len(index))])
    return pd.DataFrame({"open": raw - 0.5, "high": raw + 1, "low": raw - 1, "close": raw,
                         "volume": 1000.0, "raw_close": raw}, index=index)


class Remote:
    """Sahte `veri-paketi` sürümü: bir klasörde yazılmış paketi sunar ve istekleri sayar."""

    def __init__(self, root: Path):
        self.root = root
        self.calls = []
        self.broken = set()

    def publish(self, prices, today):
        pack.write(self.root, prices, pd.Timestamp(today))

    def __call__(self, url, secret, accept):
        self.calls.append(url)
        assert secret == "anahtar"
        if url == pack_sync.RELEASE_URL:
            names = [p.name for p in self.root.iterdir() if p.name != pack_sync.STATE_FILE]
            return json.dumps({"assets": [{"name": n, "url": f"asset://{n}"} for n in names]}).encode()
        name = url.removeprefix("asset://")
        data = (self.root / name).read_bytes()
        return data[:-1] + b"x" if name in self.broken else data


@pytest.fixture
def remote(tmp_path):
    remote = Remote(tmp_path / "uzak")
    remote.publish({"AAA": adjusted("2025-06-02", "2026-12-08")}, "2026-12-08")
    return remote


def test_sync_downloads_the_pack_and_verifies_it(tmp_path, remote):
    local = tmp_path / "paket"
    state = pack_sync.sync(local, get=remote, secret="anahtar", now=NOW)
    assert state["error"] == "" and state["date"] == "2026-12-08" and state["symbols"] == 1
    manifest = pack.read_manifest(local)
    assert sorted(manifest["files"]) == ["duzeltme.parquet", "fiyat-2025.parquet", "fiyat-2026.parquet"]
    assert state["downloaded"] == state["bytes"] == sum(e["bytes"] for e in manifest["files"].values())
    np.testing.assert_allclose(pack.read_symbol(local, "AAA")["close"], adjusted("2025-06-02", "2026-12-08")["close"],
                               rtol=2e-5)


def test_sync_waits_twelve_hours_then_downloads_only_changed_files(tmp_path, remote):
    local = tmp_path / "paket"
    pack_sync.sync(local, get=remote, secret="anahtar", now=NOW)
    remote.calls.clear()
    pack_sync.sync(local, get=remote, secret="anahtar", now=NOW + timedelta(hours=11))
    assert remote.calls == []
    remote.publish({"AAA": adjusted("2025-06-02", "2026-12-09")}, "2026-12-09")
    state = pack_sync.sync(local, get=remote, secret="anahtar", now=NOW + timedelta(hours=12))
    assert sorted(remote.calls) == sorted([pack_sync.RELEASE_URL, "asset://icerik.json", "asset://fiyat-2026.parquet"])
    assert state["date"] == "2026-12-09"
    assert pack.read_symbol(local, "AAA").index[-1] == pd.Timestamp("2026-12-09")


def test_file_with_wrong_sha256_is_not_used_and_old_file_stays(tmp_path, remote):
    local = tmp_path / "paket"
    pack_sync.sync(local, get=remote, secret="anahtar", now=NOW)
    remote.publish({"AAA": adjusted("2025-06-02", "2026-12-09")}, "2026-12-09")
    remote.broken.add("fiyat-2026.parquet")
    state = pack_sync.sync(local, get=remote, secret="anahtar", now=NOW, force=True)
    assert "sha256" in state["error"]
    assert pack.read_symbol(local, "AAA").index[-1] == pd.Timestamp("2026-12-08")  # eski dosya ve eski kaydı


def test_sync_without_token_does_not_touch_the_network(tmp_path, remote):
    state = pack_sync.sync(tmp_path / "paket", get=remote, secret=None, now=NOW)
    assert state["error"] == "anahtar yok"
    assert remote.calls == []


def test_network_error_is_recorded_and_retried_after_an_hour(tmp_path):
    calls = []

    def offline(url, secret, accept):
        calls.append(url)
        raise OSError("bağlantı yok")

    local = tmp_path / "paket"
    assert "bağlantı yok" in pack_sync.sync(local, get=offline, secret="anahtar", now=NOW)["error"]
    pack_sync.sync(local, get=offline, secret="anahtar", now=NOW + timedelta(minutes=30))
    assert len(calls) == 1
    pack_sync.sync(local, get=offline, secret="anahtar", now=NOW + timedelta(minutes=61))
    assert len(calls) == 2


class Source:
    def __init__(self, data, fail=False):
        self.data, self.fail, self.calls = data, fail, []

    def __call__(self, ticker, start, end):
        self.calls.append((ticker, start, end))
        if self.fail:
            raise OSError("Yahoo kapalı")
        df = self.data
        return df[(df.index >= pd.Timestamp(start)) & (df.index < pd.Timestamp(end))]


@pytest.fixture
def local_pack(tmp_path):
    folder = tmp_path / "yerel"
    pack.write(folder, {"AAA": adjusted("2025-06-02", "2026-12-08")}, pd.Timestamp("2026-12-08"))
    return folder


def test_symbol_in_the_pack_is_read_without_the_source(local_pack):
    source = Source(adjusted("2025-06-02", "2026-12-08"))
    df = pack_sync.pack_first(source, local_pack)("AAA", "2026-01-01", "2026-12-09")
    assert source.calls == []
    assert df.index[0] == pd.Timestamp("2026-01-01") and df.index[-1] == pd.Timestamp("2026-12-08")


def test_days_after_the_pack_come_from_the_source(local_pack):
    source = Source(adjusted("2025-06-02", "2026-12-10"))
    df = pack_sync.pack_first(source, local_pack)("AAA", "2026-01-01", "2026-12-11")
    assert source.calls == [("AAA", "2026-12-08", "2026-12-11")]
    assert list(df.index[-3:]) == list(pd.to_datetime(["2026-12-08", "2026-12-09", "2026-12-10"]))


def test_changed_adjustment_after_the_pack_reads_everything_from_the_source(local_pack):
    fresh = adjusted("2025-06-02", "2026-12-10")
    fresh.loc[fresh.index < "2026-12-10", ["open", "high", "low", "close"]] *= 0.98  # bugün temettü
    source = Source(fresh)
    df = pack_sync.pack_first(source, local_pack)("AAA", "2026-01-01", "2026-12-11")
    assert source.calls[-1] == ("AAA", "2026-01-01", "2026-12-11")
    pd.testing.assert_frame_equal(df, fresh[fresh.index >= "2026-01-01"])


def test_pack_days_are_returned_when_the_source_is_down(local_pack):
    df = pack_sync.pack_first(Source(None, fail=True), local_pack)("AAA", "2026-01-01", "2026-12-11")
    assert df.index[-1] == pd.Timestamp("2026-12-08")


def test_symbol_missing_from_the_pack_uses_the_source(local_pack):
    source = Source(adjusted("2026-01-01", "2026-12-10"))
    pack_sync.pack_first(source, local_pack)("BBB", "2026-01-01", "2026-12-11")
    assert source.calls == [("BBB", "2026-01-01", "2026-12-11")]


def test_load_prices_reads_the_pack_before_yahoo(tmp_path, monkeypatch):
    """Gerçek kaynakta (source verilmez) paket önce okunur; Yahoo'ya sadece paketten sonraki günler sorulur."""
    pack.write(pack_sync.default_dir(), {"AAA": adjusted("2025-06-02", "2026-12-08")}, pd.Timestamp("2026-12-08"))
    calls = []

    def yahoo(ticker, start, end):
        calls.append((ticker, start, end))
        return pd.DataFrame()

    monkeypatch.setattr("vela.data.loader._fetch_yfinance", yahoo)
    df = loader.load_prices("AAA", "2000-01-01", "2026-12-10")
    assert calls == [("AAA", "2026-12-08", "2026-12-10")]
    assert df.index[0] == pd.Timestamp("2025-06-02") and df.index[-1] == pd.Timestamp("2026-12-08")
    assert "raw_close" in df.columns


def test_redirect_to_another_host_drops_the_token():
    handler = pack_sync._DropAuthOnRedirect()
    request = urllib.request.Request("https://api.github.com/x", headers={"Authorization": "Bearer a"})
    same = handler.redirect_request(request, None, 302, "Found", {}, "https://api.github.com/y")
    other = handler.redirect_request(request, None, 302, "Found", {}, "https://objects.githubusercontent.com/z")
    assert same.get_header("Authorization") == "Bearer a"
    assert other.get_header("Authorization") is None


def test_status_reports_date_size_and_token(tmp_path, remote, monkeypatch):
    local = tmp_path / "paket"
    pack_sync.sync(local, get=remote, secret="anahtar", now=NOW)
    monkeypatch.setenv("VELA_VERI_ANAHTARI", "anahtar")
    info = pack_sync.status(local)
    assert info["tarih"] == "2026-12-08" and info["sembol"] == 1 and info["anahtar"] is True
    assert info["bayt"] > 0 and info["hata"] == "" and info["denetim"] == NOW.isoformat(timespec="seconds")


def test_sync_only_downloads_one_manifest_and_leaves_prices_and_the_check_time_alone(tmp_path, remote):
    """G-1051: haber sayfası sadece haber dosyalarını indirir; fiyat paketi (süren bir aramanın verisi) değişmez."""
    (remote.root / "haber.parquet").write_bytes(b"haber-1")
    (remote.root / "haber-icerik.json").write_text(json.dumps(
        {"updated": "x", "files": {"haber.parquet": {"sha256": hashlib.sha256(b"haber-1").hexdigest(), "bytes": 7}}}))
    local = tmp_path / "paket"
    pack_sync.sync(local, get=remote, secret="anahtar", now=NOW)
    state = pack_sync.read_state(local)
    remote.publish({"AAA": adjusted("2025-06-02", "2026-12-09")}, "2026-12-09")
    (remote.root / "haber.parquet").write_bytes(b"haber-22")
    (remote.root / "haber-icerik.json").write_text(json.dumps(
        {"updated": "y", "files": {"haber.parquet": {"sha256": hashlib.sha256(b"haber-22").hexdigest(), "bytes": 8}}}))
    remote.calls.clear()
    result = pack_sync.sync_only("haber-icerik.json", local, get=remote, secret="anahtar")
    assert result == {"error": "", "downloaded": 8}
    assert sorted(remote.calls) == sorted([pack_sync.RELEASE_URL, "asset://haber-icerik.json", "asset://haber.parquet"])
    assert (local / "haber.parquet").read_bytes() == b"haber-22" and pack_sync.read_state(local) == state
    assert pack.read_symbol(local, "AAA").index[-1] == pd.Timestamp("2026-12-08")
    assert pack_sync.sync_only("yok-icerik.json", local, get=remote, secret="anahtar")["error"]
    assert pack_sync.sync_only("haber-icerik.json", local, get=remote, secret=None)["error"] == "anahtar yok"


def test_a_partly_failed_sync_only_keeps_the_old_stamp_so_it_is_tried_again(tmp_path, remote):
    """G-1051: bir dosya inemezse içerik listesi eski tarihinde kalır; kendiliğinden eşitleme yeniden dener."""
    (remote.root / "haber.parquet").write_bytes(b"haber-1")
    (remote.root / "haber-icerik.json").write_text(json.dumps(
        {"updated": "x", "files": {"haber.parquet": {"sha256": hashlib.sha256(b"haber-1").hexdigest(), "bytes": 7}}}))
    local = tmp_path / "paket"
    pack_sync.sync(local, get=remote, secret="anahtar", now=NOW)
    (remote.root / "haber-icerik.json").write_text(json.dumps(
        {"updated": "y", "files": {"haber.parquet": {"sha256": hashlib.sha256(b"haber-22").hexdigest(), "bytes": 8}}}))
    result = pack_sync.sync_only("haber-icerik.json", local, get=remote, secret="anahtar")  # dosya hâlâ eski: tutmaz
    assert result["error"] and result["downloaded"] == 0
    assert pack.read_manifest(local, "haber-icerik.json")["updated"] == "x"
    assert (local / "haber.parquet").read_bytes() == b"haber-1"


def test_early_years_missing_in_the_pack_come_from_the_source(tmp_path):
    """G-1033: paket 2000'den başlarken 2000 öncesi kaynaktan gelir; kaynak kapalıysa hata yutulmaz (önbellek o yılları
    "indirildi" saymasın). Paket eski yılları taşıyınca kaynağa gidilmez."""
    full = adjusted("1987-12-30", "2026-12-08")
    pack.write(tmp_path / "yeni", {"^GDAXI": full[full.index >= "2000-01-01"], "AAA": full[full.index >= "2000-01-01"]},
               pd.Timestamp("2026-12-08"))
    calls = []

    def source(ticker, start, end):
        calls.append((ticker, start, end))
        return full[(full.index >= start) & (full.index < end)]

    def closed(ticker, start, end):
        raise RuntimeError("kaynak kapalı")

    df = pack_sync.pack_first(source, tmp_path / "yeni")("^GDAXI", "1987-12-30", "2026-12-09")
    assert calls == [("^GDAXI", "1987-12-30", "2000-01-03")]
    assert df.index.equals(full.index) and df["close"].to_numpy() == pytest.approx(full["close"].to_numpy(), rel=2e-5)
    with pytest.raises(RuntimeError):
        pack_sync.pack_first(closed, tmp_path / "yeni")("^GDAXI", "1987-12-30", "2026-12-09")
    with pytest.raises(ValueError, match="eksik"):  # kısa cevap da "tamam" sayılmaz
        pack_sync.pack_first(lambda t, start, end: full[(full.index >= "1996-01-01") & (full.index < end)],
                             tmp_path / "yeni")("^GDAXI", "1987-12-30", "2026-12-09")
    since_2000 = pack_sync.pack_first(closed, tmp_path / "yeni")("^GDAXI", "2000-01-01", "2026-12-09")
    assert since_2000.index[0].year == 2000  # eski yıllar istenmediyse kaynak kapalıyken de paket yeter
    assert pack_sync.pack_first(closed, tmp_path / "yeni")("AAA", "1987-12-30", "2026-12-09").index[0].year == 2000
    pack.write(tmp_path / "tam", {"^GDAXI": full}, pd.Timestamp("2026-12-08"))
    assert len(pack_sync.pack_first(closed, tmp_path / "tam")("^GDAXI", "1987-12-30", "2026-12-09")) == len(full)
