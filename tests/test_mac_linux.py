"""G-921: Mac ve Linux'ta program tek komutla (`araclar/mac_linux.sh`) kaynak koddan açılır.

Gerçek kurulum `mac-linux.yml` iş akışında iki makinede denenir; burada betiğin kararları sahte Python ile sınanır.
"""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
SCRIPT = ROOT / "araclar" / "mac_linux.sh"
pytestmark = pytest.mark.skipif(os.name == "nt", reason="Mac/Linux betiği")

FAKE_PYTHON = """#!/usr/bin/env bash
echo "$*" >> "$KAYIT"
case "$1 $2" in
  "-c import sys"*) exit "${ESKI_PYTHON:-0}" ;;
  "-m venv") mkdir -p "$3/bin"; cp "$0" "$3/bin/python" ;;
esac
"""


@pytest.fixture
def copy(tmp_path):
    root = tmp_path / "depo klasörü"  # boşluklu yol da çalışır
    (root / "araclar").mkdir(parents=True)
    shutil.copy(SCRIPT, root / "araclar")
    (root / "requirements.txt").write_text("pandas\n")
    (root / "pyproject.toml").write_text("[project]\n")
    python = tmp_path / "python"
    python.write_text(FAKE_PYTHON)
    python.chmod(0o755)
    log = tmp_path / "kayit.txt"

    def run(*arguments, **env):
        log.write_text("")
        result = subprocess.run(["bash", str(root / "araclar" / "mac_linux.sh"), *arguments], cwd=tmp_path, text=True,
                                capture_output=True, env={**os.environ, "ADIUTORIUS_PYTHON": str(python),
                                                          "KAYIT": str(log), **env})
        return result, log.read_text().splitlines()
    return root, run


def test_first_start_installs_and_later_starts_do_not(copy):
    root, run = copy
    first, calls = run("--test")
    assert first.returncode == 0, first.stderr
    assert any(call.startswith("-m pip install") for call in calls)
    assert calls[-1] == "-m vela.web.masaustu --test"  # seçenekler programa geçer
    second, calls = run()
    assert second.returncode == 0 and calls[-1] == "-m vela.web.masaustu"
    assert not any("pip" in call or "venv" in call for call in calls)


def test_changed_package_list_is_installed_again(copy):
    root, run = copy
    run()
    (root / "requirements.txt").write_text("pandas\nnumpy\n")
    _, calls = run()
    assert any(call.startswith("-m pip install") for call in calls)
    assert not any("venv" in call for call in calls)


def test_old_python_is_refused_with_a_way_out(copy, tmp_path):
    _, run = copy
    empty = tmp_path / "yol"  # başka python bulunmasın
    empty.mkdir()
    for name in ("bash", "dirname", "git", "cat", "cksum"):
        (empty / name).symlink_to(shutil.which(name))
    result, calls = run(ESKI_PYTHON="1", PATH=str(empty))
    assert result.returncode == 1 and "Python 3.12" in result.stderr
    assert not any("vela.web" in call for call in calls)


def test_readme_shows_the_command_and_both_systems_are_tried_on_github():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "bash vela/araclar/mac_linux.sh" in readme and "~/.local/share/Adiutorius" in readme
    workflow = (ROOT / ".github" / "workflows" / "mac-linux.yml").read_text(encoding="utf-8")
    assert "macos-latest" in workflow and "ubuntu-latest" in workflow and "araclar/mac_linux.sh --test" in workflow
