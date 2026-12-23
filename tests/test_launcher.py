"""Kök klasör ve eski ekran kuralları.

Kaynak koddan Windows kurulumu (kurulum betiği, başlatıcı, kaldırıcı) G-672'de silindi (Yağız 13.12); o dosyaların
testleri de onunla gitti. Program `Adiutorius.exe` olarak kurulur (testleri: test_masaustu*.py, test_adiutorius_windows.py).
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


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
