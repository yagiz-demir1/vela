"""G-2060 (Yağız 28.12): rehber son değişen ekranları da anlatır."""

from vela.web.app import STATIC_DIR

GUIDE = (STATIC_DIR / "js" / "guide-topics.js").read_text(encoding="utf-8").replace("\\'", "'")

# ekranda bulunan ad → rehberde anılmalı
NAMES = (
    "Stratejiyi test et", "Şans, Parametre, Çapraz, Final", "0–100 puan", "Üstüne sembol ekle", "Sembolü sil",
    '"Bugün" satırı', "İşlemleri indir (CSV)", "Kazanç vergisi", "Kendi koşulların", '"Mum"', "Haberlere göre",
    "Yapay zekâ yorumu", "Sebep bulunamadı", "VIX", "Buz mavisi", "doğum tarihi", "Hesabımı sil",
    "Strateji atölyesi → Strateji testi",
    "Yapay zekayla ayrıntılı yazdır",
)


def test_the_guide_names_what_the_screens_show():
    assert [name for name in NAMES if name not in GUIDE] == []


def test_the_four_sources_of_the_backtest_page_are_told():
    assert "Aday dört yerden gelir" in GUIDE and "Aday üç yerden gelir: kendi kodun, 13" not in GUIDE
