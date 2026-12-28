"""G-1985: pakette günü erken yazılan şirket haberlerinin doğru dakikası (`static/haber-saatleri.json`)."""

from datetime import date, datetime

from vela.causal import news_times


def row(title: str, day: str = "2024-08-02", time: str = "2024-08-01T09:00") -> dict:
    return {"day": day, "time": time, "title": title, "url": "https://example.com/a", "sites": 9}


def test_dosyadaki_saatler_haberin_gununde_ya_da_bir_onceki_gundedir():
    found = [(symbol, day, title, time) for symbol, rows in news_times.table().items() for day, title, time in rows]
    assert len(found) >= 400
    assert len({(symbol, day, title) for symbol, day, title, _ in found}) == len(found)
    assert {(date.fromisoformat(day) - datetime.fromisoformat(time).date()).days for _, day, _, time in found} == {0, 1}


def test_yalniz_bilinen_haberin_saati_degisir(monkeypatch):
    monkeypatch.setattr(news_times, "table", lambda: {"AAPL": [["2024-08-02", "Apple sued", "2024-08-02T12:46"]]})
    assert news_times.corrected("AAPL", [row("Apple sued"), row("Apple wins")]) == [row("Apple sued", time="2024-08-02T12:46"), row("Apple wins")]
    assert news_times.corrected("MSFT", [row("Apple sued")]) == [row("Apple sued")]


def test_yeniden_toplanan_haberin_saatine_dokunulmaz(monkeypatch):
    """Paketin yeni günleri dakikayı zaten doğru yazar: saat haberin kendi günündeyse o kalır."""
    monkeypatch.setattr(news_times, "table", lambda: {"AAPL": [["2024-08-02", "Apple sued", "2024-08-02T12:46"]]})
    fresh = row("Apple sued", time="2024-08-02T11:30")
    assert news_times.corrected("AAPL", [fresh]) == [fresh]


def test_onceki_gun_de_yazilan_haber_ilk_goruldugu_dakikayi_alir(monkeypatch):
    """Haber gün aşırı yazılınca kendi gününün ilk dakikası geç kalır: seans içinde duyulmuş haber ertesi seansa kayardı."""
    monkeypatch.setattr(news_times, "table", lambda: {"AMZN": [["2024-11-14", "Amazon opens store", "2024-11-13T19:16"]]})
    assert news_times.corrected("AMZN", [row("Amazon opens store", "2024-11-14", "2024-11-13T05:00")])[0]["time"] == "2024-11-13T19:16"
