"""G-067 kabul testi: izleme listeleri (Claude yazdı, 29.11).

Görevin "Bitme şartı" bölümünden önceden yazıldı. Görev bittiği için artık sıradan bir testtir.
(Çoklu grafik sayfasının AppTest'i ajanın testlerinde.)
"""

import json

import pytest

import vela.ui.watchlists as watchlists

from vela.data.symbols import select_symbols  # noqa: E402


@pytest.fixture(autouse=True)
def watchlist_file(tmp_path, monkeypatch):
    path = tmp_path / "izleme" / "izleme_listeleri.json"  # kendi klasöründe (conftest tmp_path'e başka dosya koyar)
    monkeypatch.setenv("VELA_IZLEME_DOSYASI", str(path))
    return path


def test_save_load_delete(watchlist_file):
    watchlists.save_watchlist("Bankalar", ["GARAN.IS"])
    assert watchlists.load_watchlists()["Bankalar"] == ["GARAN.IS"]
    assert json.loads(watchlist_file.read_text(encoding="utf-8")) == {"Bankalar": ["GARAN.IS"]}
    watchlists.save_watchlist("Bankalar", ["GARAN.IS", "THYAO.IS"])  # aynı adla kaydetmek günceller
    assert watchlists.load_watchlists()["Bankalar"] == ["GARAN.IS", "THYAO.IS"]
    watchlists.delete_watchlist("Bankalar")
    assert "Bankalar" not in watchlists.load_watchlists()
    assert "Bankalar" not in json.loads(watchlist_file.read_text(encoding="utf-8"))


def test_missing_file_gives_only_builtin_lists(watchlist_file):
    assert not watchlist_file.exists()
    lists = watchlists.load_watchlists()
    assert {"BIST30", "DAX40", "NASDAQ100", "Emtia"} <= set(lists)


def test_builtin_lists_come_from_symbol_list_and_cannot_be_deleted():
    lists = watchlists.load_watchlists()
    assert lists["BIST30"] == select_symbols(index="BIST30")
    assert lists["DAX40"] == select_symbols(index="DAX40")
    assert lists["NASDAQ100"] == select_symbols(index="NASDAQ100")
    assert lists["Emtia"] and set(lists["Emtia"]) == set(select_symbols(group="emtia"))
    for name in ("BIST30", "DAX40", "NASDAQ100", "Emtia"):
        with pytest.raises(ValueError):
            watchlists.delete_watchlist(name)
    assert {"BIST30", "DAX40", "NASDAQ100", "Emtia"} <= set(watchlists.load_watchlists())


@pytest.mark.parametrize(("name", "symbols"), [
    ("Bilinmeyen", ["YOKBOYLE"]),
    ("Karışık", ["GARAN.IS", "YOKBOYLE"]),
    ("", ["GARAN.IS"]),
    ("   ", ["GARAN.IS"]),
])
def test_invalid_lists_raise_and_save_nothing(name, symbols, watchlist_file):
    with pytest.raises(ValueError):
        watchlists.save_watchlist(name, symbols)
    assert not watchlist_file.exists() or name.strip() not in json.loads(watchlist_file.read_text(encoding="utf-8"))


def test_save_leaves_no_temporary_files(watchlist_file):
    watchlists.save_watchlist("A", ["AAPL"])
    watchlists.save_watchlist("B", ["MSFT"])
    assert sorted(p.name for p in watchlist_file.parent.iterdir()) == [watchlist_file.name]


