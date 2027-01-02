"""G-096: Grafikteki çizimlerin veri biçimi, dosyaya kaydı ve API'si.

Çizim dosyası testlerde geçicidir (`VELA_CIZIM_DOSYASI`, tests/conftest.py).
"""

import json
import os

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from vela.ui.drawings import MAX_DRAWINGS, change_drawings, load_drawings, save_drawings
from vela.web.app import create_app

BASE = "http://127.0.0.1:8000"
OWN_PAGE = {"Origin": BASE}

TREND = {"id": "a1", "type": "trend", "color": "#2962ff",
         "points": [{"time": 1710201600, "price": 140.0}, {"time": 1718668800, "price": 150.5}]}
LEVEL = {"id": "b2", "type": "yatay", "color": "#f5d27a", "points": [{"time": 1710201600, "price": 145}]}


def drawings_file():
    return os.environ["VELA_CIZIM_DOSYASI"]


# --- Kayıt ---------------------------------------------------------------------------------------

def test_missing_file_means_no_drawings():
    assert load_drawings("THYAO.IS") == []


def test_save_and_load_round_trip_per_symbol():
    save_drawings("THYAO.IS", [TREND, LEVEL])
    save_drawings("AAPL", [LEVEL])
    assert load_drawings("THYAO.IS") == [TREND, {**LEVEL, "points": [{"time": 1710201600, "price": 145.0}]}]
    assert load_drawings("AAPL")[0]["id"] == "b2"
    with open(drawings_file(), encoding="utf-8") as handle:
        assert set(json.load(handle)) == {"THYAO.IS", "AAPL"}


def test_empty_list_removes_the_symbol_from_the_file():
    save_drawings("THYAO.IS", [TREND])
    save_drawings("AAPL", [LEVEL])
    save_drawings("THYAO.IS", [])
    with open(drawings_file(), encoding="utf-8") as handle:
        assert set(json.load(handle)) == {"AAPL"}
    assert load_drawings("THYAO.IS") == []


@pytest.mark.parametrize("bad", [
    {**TREND, "type": "daire"},                                              # bilinmeyen tür
    {**TREND, "points": TREND["points"][:1]},                                # trend tek nokta
    {**LEVEL, "points": LEVEL["points"] * 2},                                # yatay iki nokta
    {**TREND, "points": [{"time": "dün", "price": 1}, TREND["points"][1]]},  # zaman sayı değil
    {**TREND, "points": [{"time": 1, "price": float("nan")}, TREND["points"][1]]},  # fiyat NaN
    {**TREND, "points": [{"time": 1, "price": True}, TREND["points"][1]]},   # bool sayı sayılmaz
    {**TREND, "color": "mavi"},                                              # renk biçimi
    {**TREND, "id": ""},                                                     # boş kimlik
    {**TREND, "id": "x" * 65},                                               # çok uzun kimlik
    {**TREND, "kalinlik": 3},                                                # bilinmeyen alan
    "çizgi",                                                                 # sözlük değil
])
def test_invalid_drawing_raises(bad):
    with pytest.raises(ValueError):
        save_drawings("THYAO.IS", [bad])
    assert load_drawings("THYAO.IS") == []  # hiçbir şey yazılmadı


def test_duplicate_ids_and_too_many_drawings_raise():
    with pytest.raises(ValueError):
        save_drawings("THYAO.IS", [TREND, TREND])
    many = [{**LEVEL, "id": f"c{i}"} for i in range(MAX_DRAWINGS + 1)]
    with pytest.raises(ValueError):
        save_drawings("THYAO.IS", many)
    save_drawings("THYAO.IS", many[:MAX_DRAWINGS])  # sınırda kabul edilir
    assert len(load_drawings("THYAO.IS")) == MAX_DRAWINGS


# --- API -----------------------------------------------------------------------------------------

@pytest.fixture
def client(tmp_path):
    def source(ticker, start, end):
        index = pd.bdate_range("2024-01-01", periods=10, name="date")
        return pd.DataFrame({"open": 1.0, "high": 1.0, "low": 1.0, "close": 1.0, "volume": 1.0}, index=index)

    return TestClient(create_app(source=source, store_root=tmp_path / "depo"), base_url=BASE)


def test_api_get_put_round_trip(client):
    assert client.get("/api/drawings?symbol=THYAO.IS").json() == {"symbol": "THYAO.IS", "drawings": []}
    response = client.put("/api/drawings?symbol=THYAO.IS", json={"drawings": [TREND]}, headers=OWN_PAGE)
    assert response.status_code == 200
    assert client.get("/api/drawings?symbol=THYAO.IS").json()["drawings"] == [TREND]
    assert client.get("/api/drawings?symbol=AAPL").json()["drawings"] == []


def test_api_errors(client):
    assert client.get("/api/drawings?symbol=YOKBOYLE").status_code == 404
    assert client.put("/api/drawings?symbol=YOKBOYLE", json={"drawings": []}, headers=OWN_PAGE).status_code == 404
    bad = client.put("/api/drawings?symbol=THYAO.IS", json={"drawings": [{**TREND, "type": "daire"}]},
                     headers=OWN_PAGE)
    assert bad.status_code == 400 and "daire" in bad.json()["detail"]


@pytest.mark.parametrize("headers", [{"Origin": "https://kotu.example"}, {"Origin": "null"}])
def test_api_put_only_from_our_own_page(client, headers):
    response = client.put("/api/drawings?symbol=THYAO.IS", json={"drawings": [TREND]}, headers=headers)
    assert response.status_code == 403
    assert load_drawings("THYAO.IS") == []


# --- G-100: yeni çizim türleri --------------------------------------------------------------------

P1, P2, P3 = ({"time": 1710201600, "price": 140.0}, {"time": 1718668800, "price": 150.0},
              {"time": 1714521600, "price": 152.0})


@pytest.mark.parametrize("kind, points", [("fib", [P1, P2]), ("olcum", [P1, P2]), ("dikdortgen", [P1, P2]),
                                          ("kanal", [P1, P2, P3])])
def test_new_drawing_types_round_trip(kind, points):
    drawing = {"id": f"x-{kind}", "type": kind, "color": "#9c27b0", "points": points}
    save_drawings("THYAO.IS", [drawing])
    assert load_drawings("THYAO.IS") == [drawing]


def test_text_drawing_needs_text_and_only_text_drawings_have_text():
    text = {"id": "m1", "type": "metin", "color": "#d6d6d6", "points": [P1], "text": "  Destek bölgesi  "}
    save_drawings("THYAO.IS", [text])
    assert load_drawings("THYAO.IS")[0]["text"] == "Destek bölgesi"  # baştaki ve sondaki boşluk atılır
    for bad in ({**text, "text": "   "}, {**text, "text": "x" * 201}, {**text, "text": 5},
                {k: v for k, v in text.items() if k != "text"}, {**TREND, "text": "trende metin olmaz"}):
        with pytest.raises(ValueError):
            save_drawings("THYAO.IS", [bad])


@pytest.mark.parametrize("kind, count", [("fib", 1), ("olcum", 3), ("dikdortgen", 1), ("kanal", 2), ("metin", 2)])
def test_new_types_check_point_counts(kind, count):
    drawing = {"id": "y", "type": kind, "color": "#9c27b0", "points": [P1, P2, P3][:count] if count <= 3 else []}
    if kind == "metin":
        drawing["text"] = "not"
    with pytest.raises(ValueError):
        save_drawings("THYAO.IS", [drawing])


# --- 06.12: ışınlar, dikey çizgi, kalınlık ------------------------------------------------------------


@pytest.mark.parametrize("kind, points", [("isin", [P1, P2]), ("uzatilmis", [P1, P2]), ("yatay-isin", [P1]),
                                          ("dikey", [P1])])
def test_ray_and_vertical_types_round_trip_with_width(kind, points):
    drawing = {"id": f"r-{kind}", "type": kind, "color": "#ff9800", "points": points, "width": 3}
    save_drawings("THYAO.IS", [drawing])
    assert load_drawings("THYAO.IS") == [drawing]


@pytest.mark.parametrize("width", [0, 5, 2.5, "2", True, None])
def test_width_must_be_one_to_four(width):
    with pytest.raises(ValueError):
        save_drawings("THYAO.IS", [{**TREND, "width": width}])


def test_width_is_optional():
    save_drawings("THYAO.IS", [TREND])
    assert "width" not in load_drawings("THYAO.IS")[0]


# --- 07.12: Fibonacci türleri ve hacim profili ---------------------------------------------------------

FIB_AND_VOLUME = [("fib-uzatma", 3), ("fib-kanal", 3), ("fib-zaman", 2), ("fib-yelpaze", 2),
                  ("hacim-aralik", 2), ("hacim-capa", 1), ("pozisyon", 3),
                  ("catal", 3), ("ok", 2)]


@pytest.mark.parametrize("kind, count", FIB_AND_VOLUME)
def test_fib_and_volume_types_round_trip(kind, count):
    drawing = {"id": f"f-{kind}", "type": kind, "color": "#f5d27a", "points": [P1, P2, P3][:count], "width": 2}
    save_drawings("THYAO.IS", [drawing])
    assert load_drawings("THYAO.IS") == [drawing]


@pytest.mark.parametrize("kind, count", FIB_AND_VOLUME)
def test_fib_and_volume_types_check_point_counts(kind, count):
    wrong = [P1, P2, P3][:count - 1] if count > 1 else [P1, P2]
    with pytest.raises(ValueError):
        save_drawings("THYAO.IS", [{"id": "w", "type": kind, "color": "#f5d27a", "points": wrong}])


# --- 08.12 (Yağız): çizgi türü (düz / kesik / noktalı) ve saydamlık ---------------------------------------


@pytest.mark.parametrize("style", ["duz", "kesik", "noktali"])
@pytest.mark.parametrize("opacity", [0.25, 0.5, 0.75, 1])
def test_line_style_and_opacity_round_trip(style, opacity):
    drawing = {"id": "s1", "type": "dikdortgen", "color": "#9c27b0", "points": [P1, P2], "style": style,
               "opacity": opacity}
    save_drawings("THYAO.IS", [drawing])
    [stored] = load_drawings("THYAO.IS")
    assert stored["style"] == style and stored["opacity"] == opacity


@pytest.mark.parametrize("change", [{"style": "dalgali"}, {"style": 1}, {"opacity": 0}, {"opacity": 1.5},
                                    {"opacity": 0.3}, {"opacity": "0.5"}, {"opacity": True}])
def test_line_style_and_opacity_are_checked(change):
    with pytest.raises(ValueError):
        save_drawings("THYAO.IS", [{**TREND, **change}])


def test_line_style_and_opacity_are_optional():
    save_drawings("THYAO.IS", [TREND])
    stored = load_drawings("THYAO.IS")[0]
    assert "style" not in stored and "opacity" not in stored


# --- 12.12 (Yağız): hacim profilinde satır (çubuk) sayısı ----------------------------------------------


@pytest.mark.parametrize("kind, count", [("hacim-aralik", 2), ("hacim-capa", 1)])
@pytest.mark.parametrize("rows", [10, 24, 100, 200])
def test_volume_profile_rows_round_trip(kind, count, rows):
    drawing = {"id": "v1", "type": kind, "color": "#f5d27a", "points": [P1, P2][:count], "rows": rows}
    save_drawings("THYAO.IS", [drawing])
    assert load_drawings("THYAO.IS") == [drawing]


@pytest.mark.parametrize("rows", [9, 201, 50.5, True, "50", None])
def test_volume_profile_rows_must_be_whole_number_in_range(rows):
    with pytest.raises(ValueError):
        save_drawings("THYAO.IS", [{"id": "v1", "type": "hacim-aralik", "color": "#f5d27a", "points": [P1, P2],
                                    "rows": rows}])


def test_rows_only_on_volume_profiles():
    with pytest.raises(ValueError):
        save_drawings("THYAO.IS", [{**TREND, "rows": 50}])


# --- Sadece değişikliği yazma (G-980) ---------------------------------------------------------------

def test_change_replaces_in_place_appends_and_removes():
    save_drawings("AAPL", [TREND, LEVEL])
    red = {**TREND, "color": "#ff0000"}
    new = {**LEVEL, "id": "c3"}
    assert [d["id"] for d in change_drawings("AAPL", [red, new], ["b2", "bilinmeyen"])] == ["a1", "c3"]
    assert load_drawings("AAPL")[0]["color"] == "#ff0000"
    assert change_drawings("AAPL", [], ["a1", "c3"]) == []
    with open(drawings_file(), encoding="utf-8") as handle:
        assert json.load(handle) == {}


def test_bad_or_too_many_changes_write_nothing():
    save_drawings("AAPL", [{**LEVEL, "id": f"d{number}"} for number in range(MAX_DRAWINGS)])
    for changed in ([TREND], [{"id": "x"}]):
        with pytest.raises(ValueError):
            change_drawings("AAPL", changed, [])
    assert len(load_drawings("AAPL")) == MAX_DRAWINGS


def test_api_accepts_only_the_change():
    save_drawings("AAPL", [LEVEL])
    client = TestClient(create_app(), base_url=BASE)
    reply = client.put("/api/drawings?symbol=AAPL", json={"degisen": [TREND], "silinen": []}, headers=OWN_PAGE)
    assert reply.status_code == 200 and [d["id"] for d in reply.json()["drawings"]] == ["b2", "a1"]
    assert client.put("/api/drawings?symbol=AAPL", json={"cizimler": []}, headers=OWN_PAGE).status_code == 422


# --- G-2181: hacim profilinin yaslandığı kenar -------------------------------------------------------

@pytest.mark.parametrize("kind, count, side", [
    ("hacim-aralik", 2, "sol"), ("hacim-aralik", 2, "sag"),
    ("hacim-capa", 1, "sol"), ("hacim-capa", 1, "sag"), ("hacim-capa", 1, "son"),
])
def test_volume_profile_side_round_trip(kind, count, side):
    drawing = {"id": "v1", "type": kind, "color": "#f5d27a", "points": [P1, P2][:count], "side": side}
    save_drawings("THYAO.IS", [drawing])
    assert load_drawings("THYAO.IS") == [drawing]


@pytest.mark.parametrize("drawing", [
    {"id": "v1", "type": "hacim-aralik", "color": "#f5d27a", "points": [P1, P2], "side": "orta"},
    {"id": "v1", "type": "hacim-aralik", "color": "#f5d27a", "points": [P1, P2], "side": "son"},
    {**TREND, "side": "sag"},
])
def test_side_is_known_and_only_on_volume_profiles(drawing):
    with pytest.raises(ValueError):
        save_drawings("THYAO.IS", [drawing])


def test_free_pen_takes_two_to_four_hundred_points():
    """G-2355: serbest kalemin nokta sayısı değişir; tek nokta ve aşırı uzun iz kaydedilmez."""
    path = [{"time": 1_700_000_000 + 600 * i, "price": 10.0 + i % 7} for i in range(401)]
    drawing = {"id": "k1", "type": "kalem", "color": "#f5d27a", "points": path[:400]}
    save_drawings("THYAO.IS", [drawing])
    assert load_drawings("THYAO.IS") == [drawing]
    for wrong in (path[:1], path):
        with pytest.raises(ValueError):
            save_drawings("THYAO.IS", [{**drawing, "points": wrong}])
