"""Kök klasör ve eski ekran kuralları.

Kaynak koddan Windows kurulumu (kurulum betiği, başlatıcı, kaldırıcı) G-672'de silindi (Yağız 13.12); o dosyaların
testleri de onunla gitti. Program `Adiutorius.exe` olarak kurulur (testleri: test_masaustu*.py, test_adiutorius_windows.py).
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_old_streamlit_screen_and_batch_path_stay_removed():
    """Eski Streamlit ekranı (G-107) ve yerelde toplu sonuç hesaplama yolu (G-109) geri gelmez."""
    assert (ROOT / "src" / "vela" / "web" / "__main__.py").is_file()
    assert not (ROOT / "src" / "vela" / "ui" / "app.py").exists()
    assert "streamlit" not in (ROOT / "requirements.txt").read_text(encoding="utf-8")
    assert not (ROOT / "sonuclari_guncelle.bat").exists()
    assert not (ROOT / "masaustu_kisayolu_olustur.bat").exists()


def test_root_has_no_installer_scripts():
    """Kök klasörde çalıştırılabilir betik yok: kurulum Adiutorius.exe ile, geliştirme ortamı araçlarda (G-672)."""
    scripts = sorted(p.name for p in ROOT.iterdir() if p.is_file() and p.suffix.lower() in {".bat", ".cmd", ".ps1", ".sh", ".exe"})
    assert scripts == [], scripts
    assert (ROOT / "araclar" / "gelistirme_kurulum.sh").is_file()


def test_chart_attribution_stays_in_the_page_footer():
    """Lightweight Charts lisansı: atıf metni ve tradingview.com bağlantısı sayfada kalmalı (grafikte logo yok, 06.12)."""
    static = ROOT / "src" / "vela" / "web" / "static"
    html = (static / "index.html").read_text(encoding="utf-8")
    assert 'href="https://www.tradingview.com/"' in html and "Copyright © TradingView, Inc." in html
    assert (static / "vendor" / "NOTICE.txt").is_file() and (static / "vendor" / "LIGHTWEIGHT-CHARTS-LICENSE.txt").is_file()
