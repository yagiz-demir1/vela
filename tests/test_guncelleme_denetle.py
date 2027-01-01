"""Ayarlar → Hakkında → "Güncellemeleri denetle" (10.12): yeni Velmast.exe sürümü var mı?"""

import json

import pytest

from vela.web import version

RELEASE = {"tag_name": "v2026.12.11", "published_at": "2026-12-11T09:00:00Z",
           "assets": [{"name": "Velmast.exe", "browser_download_url": "https://x/Velmast.exe", "size": 10}]}


@pytest.fixture
def bundle(tmp_path, monkeypatch):
    def write(tag="v2026.12.10", built_at="2026-12-10T09:00:00Z"):
        (tmp_path / "surum.json").write_text(json.dumps({"sha": "abcdef1", "tag": tag, "built_at": built_at}),
                                             encoding="utf-8")
        monkeypatch.setattr(version, "bundle_root", lambda: tmp_path)
    return write


def test_newer_release_is_reported(bundle):
    bundle()
    assert version.update_status(lambda url: RELEASE) == {"durum": "yeni", "surum": "v2026.12.11"}


def test_same_or_older_release_is_up_to_date(bundle):
    bundle(tag="v2026.12.11")
    assert version.update_status(lambda url: RELEASE)["durum"] == "guncel"
    bundle(tag="v2026.12.12", built_at="2026-12-12T09:00:00Z")  # GitHub'daki sürüm bu programdan eski
    assert version.update_status(lambda url: RELEASE)["durum"] == "guncel"


def test_unreachable_github_is_not_called_up_to_date(bundle):
    bundle()

    def fail(url):
        raise OSError("ağ yok")
    assert version.update_status(fail) == {"durum": "ulasilamadi"}


def test_source_install_does_not_ask_github(monkeypatch):
    monkeypatch.setattr(version, "bundle_root", lambda: None)

    def never(url):
        raise AssertionError("kaynak kurulumda GitHub'a sorulmaz")
    assert version.update_status(never) == {"durum": "kaynak"}


def test_endpoint(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient

    from vela.web.app import create_app

    monkeypatch.setattr(version, "bundle_root", lambda: None)
    client = TestClient(create_app(store_root=tmp_path / "depo"))
    assert client.get("/api/guncelleme").json() == {"durum": "kaynak"}
