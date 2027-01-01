"""G-1345: sitede tünelin süre sınırından uzun süren testin sonucu sayfaya sonradan gelir."""

import threading

import pytest
from test_site_kipi_sayfasi import site  # noqa: F401  (fikstür)
from test_strateji_paneli import BATCH_ROWS

from vela.web import batch_api, late_answer


@pytest.fixture
def held_batch(monkeypatch):
    """Toplu test, test izin verene kadar sürer; sunucu cevabı 0,3 saniyeden sonra sonraya bırakır."""
    monkeypatch.setattr(late_answer, "WAIT", 0.3)
    gate, runs = threading.Event(), []
    original = batch_api.run_strategy_code_many

    def held(*args, **kwargs):
        runs.append(1)
        gate.wait(30)
        return original(*args, **kwargs)

    monkeypatch.setattr(batch_api, "run_strategy_code_many", held)
    yield gate, runs
    gate.set()


def test_long_batch_test_shows_time_and_then_the_result(held_batch, site):  # noqa: F811
    gate, runs = held_batch
    site.open()
    site.strategy_tab("toplu")
    site.page.wait_for_selector("#uzun-is", state="hidden")  # açılışın yavaş istekleri bitti
    lost = []

    def drop_one(route):  # bağlantı bir kez kopar: iş ve sonucu kaybolmaz
        if lost:
            route.continue_()
        else:
            lost.append(1)
            route.abort()

    site.page.route("**/api/bekleyen/*", drop_one)
    site.page.wait_for_function("() => document.querySelectorAll('#toplu-evren option').length > 1")
    site.page.select_option("#toplu-evren", "Emtia")
    site.page.click("#toplu-test-et")
    site.page.wait_for_selector("#uzun-is", state="visible")
    assert "Uzun işlem sürüyor" in site.page.inner_text("#uzun-is")
    site.page.wait_for_function("() => document.getElementById('uzun-is-sure').textContent >= '0:03'")
    assert site.page.get_attribute("#toplu-durum", "data-durum") == "calisiyor" and lost
    gate.set()
    site.page.wait_for_selector(BATCH_ROWS)
    site.page.wait_for_selector("#uzun-is", state="hidden")
    assert site.page.get_attribute("#toplu-durum", "data-durum") == "tamam" and runs == [1]
    assert all("ERR_FAILED" in problem for problem in site.problems), site.problems  # yalnız bizim kopardığımız istek
