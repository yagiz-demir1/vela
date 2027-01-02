"""G-2300, G-2301: ilk adlı sürüm "0.1". Ad ekranda, Windows listesinde ve sürüm başlığında; etiket tarihli kalır."""

from datetime import datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from vela import VERSION_NAME
from vela.web import masaustu, masaustu_guncelle as mg, masaustu_kaldirma
from vela.web.app import create_app

WORKFLOW = (Path(__file__).parents[1] / ".github" / "workflows" / "windows-exe.yml").read_text(encoding="utf-8")
# Yağız'ın bilgisayarındaki sürüm (02.01.2027): yayımlanan `surum.json`'daki etiket ve derlenme anı.
INSTALLED = ("v2027.01.02-9c754a2", "2027-01-02T00:31:09+00:00")
NEXT = "v2027.01.02-abcdef0"


def test_version_api_gives_the_version_name(tmp_path):
    answer = TestClient(create_app(store_root=tmp_path / "depo")).get("/api/surum").json()
    assert VERSION_NAME == "0.1.1" and answer["name"] == VERSION_NAME


def test_windows_app_list_shows_the_version_name(tmp_path, monkeypatch):
    seen = []
    monkeypatch.setattr(masaustu_kaldirma, "register", lambda target, version: seen.append(version))
    masaustu._list_in_windows(tmp_path / "Velmast.exe")
    assert seen == [VERSION_NAME]


def test_release_title_has_the_name_and_the_dated_tag_stays():
    assert '--title "Velmast $env:VELA_SURUM_ADI ($env:VELA_SURUM)"' in WORKFLOW
    assert "VELA_SURUM_ADI=" in WORKFLOW and "from vela import VERSION_NAME" in WORKFLOW
    assert "$etiket = \"v$(Get-Date -Format 'yyyy.MM.dd')-" in WORKFLOW


@pytest.mark.parametrize("api_open", [True, False])
def test_installed_9c754a2_updates_to_the_named_release(tmp_path, api_open):
    published, data = "2027-01-02T03:00:00Z", b"yeni program"

    def fetch(url):
        if url == mg.RELEASES_URL:
            if not api_open:
                raise OSError("HTTP Error 403: rate limit exceeded")
            return {"tag_name": NEXT, "name": f"Velmast {VERSION_NAME} ({NEXT})", "published_at": published, "assets": [
                {"name": "Velmast.exe", "browser_download_url": "https://x/Velmast.exe", "size": len(data)}]}
        return {"tag": NEXT, "built_at": published, "size": len(data),
                "sha256": "ab" * 32}

    assert datetime.fromisoformat(INSTALLED[1]) < datetime.fromisoformat(published.replace("Z", "+00:00"))
    found = mg.check_for_update(INSTALLED[0], fetch, INSTALLED[1])
    assert found and found["tag"] == NEXT and found["size"] == len(data)
    if api_open:
        exe = tmp_path / "Velmast.exe"
        exe.write_bytes(b"eski program")
        mg.apply_update(exe, found, lambda url, dest: dest.write_bytes(data))
        assert exe.read_bytes() == data
