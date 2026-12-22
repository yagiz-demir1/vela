"""G-913: WebView2 yoksa program boş pencere yerine tarayıcıda açılır, nedenini yazar ve kapatılabilir."""

import sys
import types

import pytest

from vela.web import masaustu


class FakeServer:
    should_exit = False


class FakeThread:
    joined = False

    def join(self, timeout=None):
        self.joined = True


@pytest.fixture
def calls():
    return {"pages": [], "messages": []}


def run(calls, tmp_path, result="hazir", running=False, said=""):
    state = {"server": FakeServer(), "thread": FakeThread()} if not running else {}

    def ready(status):
        if said:
            status(said)
        return result

    code = masaustu.run_in_browser("Microsoft Edge WebView2 kurulu değil", tmp_path, "http://127.0.0.1:8000/", running,
                                   state, ready, open_page=calls["pages"].append, message=calls["messages"].append)
    return code, state


def fake_winforms(monkeypatch, renderer):
    platforms = types.ModuleType("webview.platforms")
    platforms.winforms = types.SimpleNamespace(renderer=renderer)
    monkeypatch.setitem(sys.modules, "webview", types.ModuleType("webview"))
    monkeypatch.setitem(sys.modules, "webview.platforms", platforms)


def test_old_engine_counts_as_missing_webview2(monkeypatch):
    fake_winforms(monkeypatch, "mshtml")
    assert "WebView2" in masaustu.window_problem("win32")
    fake_winforms(monkeypatch, "edgechromium")
    assert masaustu.window_problem("win32") is None


def test_broken_window_library_is_reported(monkeypatch):
    monkeypatch.setitem(sys.modules, "webview", None)
    monkeypatch.setitem(sys.modules, "webview.platforms", None)
    assert "yüklenemedi" in masaustu.window_problem("win32")
    assert masaustu.window_problem("linux") is None


def test_page_opens_in_browser_and_closing_the_box_stops_the_server(calls, tmp_path):
    code, state = run(calls, tmp_path)
    assert code == 0 and calls["pages"] == ["http://127.0.0.1:8000/"]
    text = calls["messages"][0]
    assert "WebView2 kurulu değil" in text and masaustu.WEBVIEW2_PAGE in text and "Kapatmak için" in text
    assert state["server"].should_exit and state["thread"].joined


def test_second_copy_only_opens_the_page(calls, tmp_path):
    assert run(calls, tmp_path, running=True)[0] == 0
    assert calls == {"pages": ["http://127.0.0.1:8000/"], "messages": []}


def test_start_failure_is_shown_instead_of_a_dead_page(calls, tmp_path):
    code, _ = run(calls, tmp_path, result="hata", said="Adiutorius başlatılamadı: sunucu hata verdi (500).")
    assert code == 1 and calls["pages"] == [] and "başlatılamadı" in calls["messages"][0]


def test_update_restart_opens_nothing(calls, tmp_path):
    assert run(calls, tmp_path, result="yeniden")[0] == 0
    assert calls == {"pages": [], "messages": []}


def test_program_without_webview2_works_end_to_end(monkeypatch, tmp_path):
    """Gerçek sunucuyla: pencere kitaplığı hiç yokken `run_app` sayfayı açar, kutu kapanınca sunucu durur."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("VELA_DEPO_DIR", str(tmp_path / "depo"))
    monkeypatch.delenv("VELA_FAIZ_DIR", raising=False)  # depodaki gerçek veri/faiz
    monkeypatch.setattr("vela.web.masaustu_guncelle.source_candidates", lambda data: [])
    monkeypatch.setattr(masaustu, "window_problem", lambda: "deneme")
    opened = []
    monkeypatch.setattr(masaustu.run_in_browser, "__defaults__", (lambda url: opened.append(masaustu.self_test(url)), lambda text: None))
    port = next(p for p in range(8400, 8500) if masaustu.is_free(p))
    assert masaustu.run_app(tmp_path, None, f"http://127.0.0.1:{port}/", port, False) == 0
    assert opened == [True]
    assert masaustu.server_gone(port)
