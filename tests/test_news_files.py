"""G-1939: hazır haber paketinin dosyalarını indirme."""

import gzip
import http.client
import json
import os
import urllib.error

import pytest

from vela.data import news_files

ROWS = [{"day": "2026-12-01", "title": "Haber", "sites": 5}]


def packed(rows) -> bytes:
    return gzip.compress(json.dumps(rows).encode())


class Remote:
    def __init__(self, files):
        self.files, self.asked, self.down = files, [], False

    def __call__(self, url):
        name = url.removeprefix(news_files.BASE_URL)
        self.asked.append(name)
        if self.down:
            raise OSError("internet yok")
        if name not in self.files:
            raise urllib.error.HTTPError(url, 404, "yok", {}, None)
        return self.files[name]


@pytest.fixture
def remote():
    return Remote({"durum.json.gz": packed([{"last": "2026-12-26"}]), "sembol/THYAO.IS.json.gz": packed(ROWS)})


def test_dosya_bir_kez_iner(tmp_path, remote):
    for _ in range(2):
        assert news_files.read("sembol/THYAO.IS.json.gz", folder=tmp_path, fetch=remote) == ROWS
    assert remote.asked == ["durum.json.gz", "sembol/THYAO.IS.json.gz"]


def test_haberi_olmayan_sembol_bos_doner_ve_yeniden_sorulmaz(tmp_path, remote):
    for _ in range(2):
        assert news_files.read("sembol/YOK.IS.json.gz", folder=tmp_path, fetch=remote) == []
    assert remote.asked.count("sembol/YOK.IS.json.gz") == 1


def test_eskiyen_dosya_yenilenir_indirilemezse_eldeki_kalir(tmp_path, remote):
    news_files.read("sembol/THYAO.IS.json.gz", folder=tmp_path, fetch=remote)
    for path in tmp_path.rglob("*.gz"):
        os.utime(path, (0, 0))
    remote.down = True
    assert news_files.read("sembol/THYAO.IS.json.gz", folder=tmp_path, fetch=remote) == ROWS


def test_paket_yoksa_haberi_yok_denmez(tmp_path):
    with pytest.raises(OSError):
        news_files.read("sembol/THYAO.IS.json.gz", folder=tmp_path, fetch=Remote({}))
    assert not list(tmp_path.rglob("*.gz"))


def test_bozuk_dosya_eldekinin_yerine_gecmez(tmp_path, remote):
    news_files.read("sembol/THYAO.IS.json.gz", folder=tmp_path, fetch=remote)
    os.utime(tmp_path / "sembol" / "THYAO.IS.json.gz", (0, 0))
    remote.files["sembol/THYAO.IS.json.gz"] = b"<html>"
    assert news_files.read("sembol/THYAO.IS.json.gz", folder=tmp_path, fetch=remote) == ROWS


def test_yarida_kesilen_indirme_eldekini_verir(tmp_path, remote):
    news_files.read("sembol/THYAO.IS.json.gz", folder=tmp_path, fetch=remote)
    os.utime(tmp_path / "sembol" / "THYAO.IS.json.gz", (0, 0))

    def cut(url):
        raise http.client.IncompleteRead(b"yar")

    assert news_files.read("sembol/THYAO.IS.json.gz", folder=tmp_path, fetch=cut) == ROWS
    with pytest.raises(OSError):
        news_files.read("sembol/THYAO.IS.json.gz", folder=tmp_path / "bos", fetch=cut)


def test_kapali_kaynak_bir_sure_yeniden_beklenmez(tmp_path, remote, monkeypatch):
    remote.down = True
    for name in ("sembol/THYAO.IS.json.gz", "sembol/AAPL.json.gz"):
        with pytest.raises(OSError):
            news_files.read(name, folder=tmp_path, fetch=remote)
    assert len(remote.asked) == 1
    remote.down = False
    monkeypatch.setattr(news_files, "PAUSE", 0)
    assert news_files.read("sembol/THYAO.IS.json.gz", folder=tmp_path, fetch=remote) == ROWS


def test_institution_moves_come_from_their_own_branch(tmp_path):
    """G-2041: kurum haberleri başka daldadır; dosyası daha yazılmamışsa boştur, dala ulaşılamıyorsa söylenir."""
    asked = []

    def fetch(url):
        asked.append(url.removeprefix("https://raw.githubusercontent.com/yagiz-demir1/vela/kayit/haber-kurum/"))
        return packed(ROWS)

    assert news_files.read_moves(folder=tmp_path, fetch=fetch) == ROWS and asked == ["durum.json.gz", "alan-hareketi.json.gz"]
    assert news_files.read_moves(folder=tmp_path / "yeni", fetch=lambda url: Remote({"https": b""})(url) if "alan" in url else packed([])) == []
    with pytest.raises(OSError):
        news_files.read_moves(folder=tmp_path / "bos", fetch=Remote({}))
