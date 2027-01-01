"""Pencere kapanınca süren toplu indirme durur (G-1393): süreç görünmeden arkada çalışmaya devam etmez."""

import time
from pathlib import Path

import pandas as pd
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from vela.data import closing, yahoo_errors
from vela.data.store import write_prices
from vela.data.symbols import load_symbols
from vela.web import masaustu
from vela.web.app import create_app
from vela.web.universe import read_frame

INDEX = pd.bdate_range("2025-01-01", "2026-12-07", name="date")
FRAME = pd.DataFrame({name: 100.0 for name in ("open", "high", "low", "close", "volume")}, index=INDEX)


def test_refresh_leaves_the_queue_when_the_program_closes(tmp_path):
    symbols = list(load_symbols()["symbol"].head(40))
    for symbol in symbols:
        write_prices(symbol, FRAME, root=tmp_path / "depo")
    calls = []

    def source(ticker, start, end):
        calls.append(ticker)
        if len(calls) == 3:
            closing.begin()
        time.sleep(0.02)
        return FRAME

    client = TestClient(create_app(source=source, store_root=tmp_path / "depo"), base_url="http://127.0.0.1:8000")
    client.post("/api/veri-guncelleme")
    for _ in range(300):
        state = client.get("/api/veri-guncelleme").json()["is"]
        if not state["calisiyor"]:
            break
        time.sleep(0.02)
    assert not state["calisiyor"]
    assert len(calls) < 20  # başlamış olanlar biter, sıradakiler indirilmez


def test_waiting_for_the_yahoo_limit_ends_when_the_program_closes():
    gate = yahoo_errors.LimitGate()
    gate.hit(gate.now())
    assert gate.remaining() > 5
    closing.begin()
    began = time.monotonic()
    assert gate.wait(gate.now() + 1000) is False
    assert time.monotonic() - began < 1


def test_a_test_does_not_continue_with_the_symbols_read_so_far():
    assert read_frame(lambda symbol: FRAME, "A")[1] is None
    closing.begin()
    with pytest.raises(HTTPException):  # yarım listeyle hesaplanan sonuç denemelere yazılmasın
        read_frame(lambda symbol: FRAME, "A")


def test_closing_the_window_marks_the_program_as_closing():
    """Pencere kapanınca (webview.start dönünce) işaret konur."""
    source = Path(masaustu.__file__).read_text(encoding="utf-8")
    after_window = source.split("webview.start(background", 1)[1]
    assert "closing.begin()" in after_window.split("return 0", 1)[0]
