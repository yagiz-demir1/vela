"""G-149: haber kaynağı arayüzü. KAP ya da sosyal medya gibi yeni bir kaynak tek bir `news.register` çağrısıyla
eklenir; arşiv, kaynak sağlığı onu kendiliğinden kullanır."""

import json

import pytest

from vela.data import news

NOW = "2026-12-09T12:00:00Z"


@pytest.fixture(autouse=True)
def _own_registry(monkeypatch):
    monkeypatch.setattr(news, "SOURCES", dict(news.SOURCES))


def _kap_reader(fetch):
    """RSS olmayan bir kaynak: kendi biçimini (burada JSON) okur, başlık/bağlantı/zaman döndürür."""
    data = json.loads(fetch("https://kap.example/api/son"))
    return [{"title": f"  {row['sirket']}: {row['konu']} ", "url": row["link"], "published_utc": row["zaman"],
             "govde": "metin saklanmaz"} for row in data]


def test_builtin_sources_are_official_rss_sources():
    for code in news.default_sources():
        source = news.SOURCES[code]
        assert source.code == code and source.kind == "resmi" and source.url.startswith("https://")
        assert source.reader is None or code == "iea"  # RSS/Atom: adres yeter; IEA akış yayımlamıyor (G-1923)


def test_register_validates_the_source():
    with pytest.raises(ValueError):
        news.register(news.Source("fed", "Fed tekrar", "US", url="https://x/y"))  # aynı kod
    with pytest.raises(ValueError):
        news.register(news.Source("forum", "Forum", "TR", kind="forum", url="https://x/y"))  # bilinmeyen tür
    with pytest.raises(ValueError):
        news.register(news.Source("duz", "Düz", "TR", url="http://x/y"))  # https değil
    with pytest.raises(ValueError):
        news.register(news.Source("bos", "Boş", "TR"))  # ne adres ne okuyucu
    with pytest.raises(ValueError):
        news.register(news.Source("Kötü Kod", "x", "TR", url="https://x/y"))


def test_custom_reader_source_is_archived_cleaned_and_health_checked(tmp_path):
    news.register(news.Source("ornek_sirket", "KAP özel durum açıklamaları", "TR", kind="sirket", max_quiet_days=3,
                              reader=_kap_reader))
    payload = json.dumps([{"sirket": "THYAO", "konu": "Yeni uçak siparişi", "link": "https://kap.example/1",
                           "zaman": "2026-12-09T08:15:00+03:00"},
                          {"sirket": "ASELS", "konu": "Sözleşme", "link": "javascript:alert(1)", "zaman": ""}])

    def fetch(url):
        assert url == "https://kap.example/api/son"
        return payload

    summary = news.run(tmp_path / "h.csv", fetch=fetch, now=NOW, sources=["ornek_sirket"])
    rows = news.load(tmp_path / "h.csv")
    assert summary["new"] == 1 and summary["failed"] == {}
    assert rows[0]["title"] == "THYAO: Yeni uçak siparişi"  # boşluk temizlendi
    assert rows[0]["published_utc"] == "2026-12-09T05:15:00Z"  # UTC'ye çevrildi
    assert set(rows[0]) == set(news.COLUMNS)  # gövde metni saklanmaz; http(s) olmayan bağlantı atlanır
    assert summary["health"]["ornek_sirket"]["status"] == "tamam"


def test_failing_custom_reader_does_not_stop_other_sources(tmp_path):
    def broken(fetch):
        raise RuntimeError("biçim değişti")

    news.register(news.Source("ornek_sirket", "KAP", "TR", kind="sirket", reader=broken))
    summary = news.run(tmp_path / "h.csv", fetch=lambda url: "", now=NOW, sources=["ornek_sirket"])
    assert summary["failed"] == {"ornek_sirket": "RuntimeError: biçim değişti"}
