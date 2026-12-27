"""G-842 (Yağız 19.12): "Strateji fikirleri" sekmesinin görünen adı "Geriye dönük test" (EN/DE "Backtest").

İç adlar (`#arastirma`, `sayfa-arastirma`, `/api/research`, `vela.arastirma.*`) değişmez; sadece görünen metin.
"""

import json
import re

from vela.web.app import STATIC_DIR

OLD = re.compile(r"strateji fikir", re.IGNORECASE)
COMMENT = re.compile(r"^\s*(//|/\*|\*|<!--)")


def _visible_lines(path):
    """Yorum satırları hariç satırlar; satır içi `//` yorumu da atılır (URL'lerdeki `://` hariç)."""
    for line in path.read_text(encoding="utf-8").splitlines():
        if COMMENT.match(line):
            continue
        yield re.sub(r"(?<!:)//.*$", "", line)


def test_eski_ad_arayuzde_kalmadi():
    files = [STATIC_DIR / "index.html", *sorted((STATIC_DIR / "js").glob("*.js"))]
    found = [f"{p.name}: {line.strip()}" for p in files for line in _visible_lines(p) if OLD.search(line)]
    assert found == []


def test_sekme_dugmesi_ve_bolum_adi():
    html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    assert re.search(r'id="sayfa-arastirma"[^>]*>Geriye dönük test</button>', html)
    assert 'id="arastirma" class="arastirma atolye-sayfasi" aria-label="Geriye dönük test"' in html


def test_ceviriler():
    en = json.loads((STATIC_DIR / "i18n" / "en.json").read_text(encoding="utf-8"))
    de = json.loads((STATIC_DIR / "i18n" / "de.json").read_text(encoding="utf-8"))
    en = {k: v for bolum in en.values() if isinstance(bolum, dict) for k, v in bolum.items()}
    de = {k: v for bolum in de.values() if isinstance(bolum, dict) for k, v in bolum.items()}
    assert en["Geriye dönük test"] == "Backtest"
    assert de["Geriye dönük test"] == "Backtest"
    for sozluk in (en, de):
        eski = [k for k in sozluk if OLD.search(k) and "ileri test" not in k]
        assert eski == []
