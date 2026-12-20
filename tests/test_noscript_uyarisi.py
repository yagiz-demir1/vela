"""G-888: JavaScript kapalı tarayıcı için `<noscript>` uyarısı.

JavaScript kapalıyken çeviri betiği çalışmayacağı için uyarı metni üç dilde (Türkçe, English, Deutsch)
statik olarak `index.html` içinde bulunur; her satır `translate="no"` taşır ki sözlük değişmesin.
"""

import re
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INDEX_HTML = ROOT / "src" / "vela" / "web" / "static" / "index.html"


class _NoscriptParser(HTMLParser):
    """`<noscript>` içindeki `<p>` öğelerini ve sınıf özniteliklerini toplar."""

    def __init__(self):
        super().__init__()
        self.paragraphs: list[tuple[dict[str, str | None], str]] = []
        self.classes: list[str] = []
        self._current_attrs: dict[str, str | None] | None = None
        self._chunks: list[str] = []

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if "class" in values and values["class"]:
            self.classes.append(values["class"])
        if tag == "p":
            self._current_attrs = values
            self._chunks = []

    def handle_data(self, data):
        if self._current_attrs is not None:
            self._chunks.append(data)

    def handle_endtag(self, tag):
        if tag == "p" and self._current_attrs is not None:
            text = " ".join("".join(self._chunks).split())
            self.paragraphs.append((self._current_attrs, text))
            self._current_attrs = None
            self._chunks = []


def _body_noscript_blocks() -> tuple[int, list[str]]:
    html = INDEX_HTML.read_text(encoding="utf-8")
    all_blocks = re.findall(r"<noscript\b[^>]*>(.*?)</noscript>", html, flags=re.I | re.S)
    body = re.search(r"<body\b[^>]*>(.*)</body>", html, flags=re.I | re.S)
    assert body is not None, "<body> bulunamadı"
    body_blocks = re.findall(r"<noscript\b[^>]*>(.*?)</noscript>", body.group(1), flags=re.I | re.S)
    return len(all_blocks), body_blocks


def _parse_noscript() -> _NoscriptParser:
    _, body_blocks = _body_noscript_blocks()
    assert len(body_blocks) == 1
    parser = _NoscriptParser()
    parser.feed(body_blocks[0])
    return parser


def test_body_has_single_noscript_block():
    total, body_blocks = _body_noscript_blocks()
    assert total == 1
    assert len(body_blocks) == 1


def test_noscript_contains_static_messages_in_three_languages():
    parser = _parse_noscript()
    assert len(parser.paragraphs) == 3
    texts = []
    for attrs, text in parser.paragraphs:
        assert attrs.get("translate") == "no"
        assert "Adiutorius" in text
        assert "JavaScript" in text
        assert "Vela" not in text
        texts.append(text)
    assert any("açık olmalıdır" in text for text in texts), "Türkçe satır eksik"
    assert any("enabled" in text for text in texts), "English satır eksik"
    assert any("aktiviertes" in text for text in texts), "Deutsch satır eksik"


def test_noscript_adds_no_css_classes():
    parser = _parse_noscript()
    assert parser.classes == []
