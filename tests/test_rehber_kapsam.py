"""G-1140 (Yağız 23.12): rehberde her pencere anlatılır: her sayfa, alt sekme, açılır pencere ve ayar bölümü.

Arayüze yeni bir pencere eklenince bu test, `js/guide-topics.js`'e anlatımı eklenene kadar düşer.
"""

import json
import re

import pytest

from vela.web.app import STATIC_DIR

HTML = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
PAGES_JS = (STATIC_DIR / "js" / "pages.js").read_text(encoding="utf-8")


def windows() -> set[str]:
    pages = re.search(r"const PAGES = \{(.*?)\n\};", PAGES_JS, re.S).group(1)
    found = {f"sayfa:{name}" for name in re.findall(r"section: '([^']+)'", pages)}
    found.add("sayfa:finansallar")  # sembol sekmesi, PAGES'te değil
    found |= {f"sekme:{name}" for name in re.findall(r'data-alt-sekme="([^"]+)"', HTML)}
    found |= {f"pencere:{name}" for name in re.findall(r'<dialog id="([^"]+)"', HTML)}
    found |= {f"ayar:{name}" for name in re.findall(r'class="ayar-icerik" data-bolum="([^"]+)"', HTML)}
    found |= {f"faktor:{name}" for name in re.findall(r'data-faktor-sekme="([^"]+)"', HTML)}
    found |= {f"nd:{name}" for name in re.findall(r'class="nd-bolum" data-bolum="([^"]+)"', HTML)}
    return found


def covered() -> set[str]:
    source = (STATIC_DIR / "js" / "guide-topics.js").read_text(encoding="utf-8")
    return {key for group in re.findall(r"covers: \[([^\]]*)\]", source) for key in re.findall(r"'([^']+)'", group)}


def test_every_window_is_in_the_guide():
    found = windows()
    assert len(found) > 45, sorted(found)
    assert sorted(found - covered()) == []


def test_the_guide_covers_no_window_that_is_gone():
    assert sorted(covered() - windows()) == []


@pytest.mark.parametrize("language", ["en", "de"])
def test_every_topic_line_is_translated(language):
    source = (STATIC_DIR / "js" / "guide-topics.js").read_text(encoding="utf-8")
    dictionary = json.loads((STATIC_DIR / "i18n" / f"{language}.json").read_text(encoding="utf-8"))["exact"]
    strings = [s.replace("\\'", "'") for s in re.findall(r"^\s+(?:title: |group: )?'((?:[^'\\]|\\.)*)',$", source, re.M)]
    assert len(strings) > 100
    assert [s for s in strings if s not in dictionary] == []
