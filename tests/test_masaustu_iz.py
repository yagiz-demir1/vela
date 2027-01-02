"""G-2328: program kendiliğinden biterse günlükte iz kalır: pencere kapandı mı, kütüphane mi çöktü."""

import subprocess
import sys
import types

from vela.web import masaustu

CRASH = """
import sys
from pathlib import Path
from vela.web import masaustu
masaustu.data_dir = lambda: Path(sys.argv[1])
sys.stdout = sys.stderr = None
masaustu._log_to_file_when_windowed()
import faulthandler
faulthandler._sigsegv()
"""


def test_a_library_crash_leaves_its_place_in_the_log(tmp_path):
    done = subprocess.run([sys.executable, "-c", CRASH, str(tmp_path)], timeout=60, check=False)
    assert done.returncode != 0
    log = (tmp_path / "vela_gunluk.txt").read_text(encoding="utf-8")
    assert "Fatal Python error" in log or "Windows fatal exception" in log
    assert masaustu.WINDOW_CLOSED not in log


def test_closing_the_window_is_written_to_the_log(tmp_path, monkeypatch, capsys):
    window = types.SimpleNamespace(expose=lambda *functions: None)
    monkeypatch.setitem(sys.modules, "webview", types.SimpleNamespace(
        settings={}, create_window=lambda *args, **options: window, start=lambda *args, **options: None,
        WebViewException=RuntimeError))
    monkeypatch.setattr(masaustu, "window_problem", lambda: None)
    monkeypatch.setattr(masaustu, "window_start_options", lambda data: {})
    monkeypatch.setattr(masaustu.closing, "begin", lambda: None)
    monkeypatch.delenv("VELA_PENCERE_TEST", raising=False)
    assert masaustu.run_app(tmp_path, None, "http://127.0.0.1:1/", 1, False) == 0
    assert masaustu.WINDOW_CLOSED in capsys.readouterr().out
