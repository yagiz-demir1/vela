"""G-160: İngilizce çeviri sözlüğü (`static/i18n/en.json`).

Arayüz metinleri kodda Türkçe kalır; English seçilince `js/i18n.js` sayfadaki yazıları bu sözlükle değiştirir.
Burada: index.html'deki her görünen metnin ve ipucunun sözlükte karşılığı var mı, sözlük düzgün mü.
"""

import ast
import itertools
import json
import re
from html.parser import HTMLParser
from pathlib import Path

from vela.web.app import STATIC_DIR

DICTIONARY = STATIC_DIR / "i18n" / "en.json"
ATTRIBUTES = {"title", "placeholder", "aria-label", "alt", "label"}
SKIP_TAGS = {"script", "style", "textarea", "code", "kbd", "samp"}
VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
TURKISH_LETTERS = re.compile(r"[çğıöşüÇĞİÖŞÜ]")
LETTER = re.compile(r"[^\W\d_]")


def normalize(text: str) -> str:
    return " ".join(text.split())


class _Texts(HTMLParser):
    """index.html'deki çevrilecek metinler: `translate="no"` ve kod öğelerinin içi hariç."""

    def __init__(self):
        super().__init__()
        self.stack: list[bool] = []  # her açık öğe için: içi atlanıyor mu
        self.texts: list[str] = []

    def skipping(self) -> bool:
        return bool(self.stack) and self.stack[-1]

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        skip = self.skipping() or tag in SKIP_TAGS or values.get("translate") == "no"
        if not skip:
            for name, value in attrs:
                if name in ATTRIBUTES and value and LETTER.search(value):
                    self.texts.append(normalize(value))
        if tag not in VOID_TAGS:
            self.stack.append(skip)

    def handle_endtag(self, tag):
        if tag not in VOID_TAGS and self.stack:
            self.stack.pop()

    def handle_data(self, data):
        text = normalize(data)
        if text and not self.skipping() and LETTER.search(text):
            self.texts.append(text)


def load_dictionary() -> dict:
    def no_duplicates(pairs):
        keys = [key for key, _ in pairs]
        duplicates = {key for key in keys if keys.count(key) > 1}
        assert not duplicates, f"aynı anahtar iki kez: {sorted(duplicates)}"
        return dict(pairs)

    return json.loads(DICTIONARY.read_text(encoding="utf-8"), object_pairs_hook=no_duplicates)


def index_texts() -> list[str]:
    parser = _Texts()
    parser.feed((STATIC_DIR / "index.html").read_text(encoding="utf-8"))
    return parser.texts


def test_dictionary_is_valid_json_without_duplicate_keys():
    dictionary = load_dictionary()
    assert set(dictionary) <= {"exact", "patterns", "scoped"}
    assert len(dictionary["exact"]) > 500


def test_every_text_in_index_html_has_an_english_translation():
    exact = {normalize(key) for key in load_dictionary()["exact"]}
    missing = sorted({text for text in index_texts() if text not in exact})
    assert missing == []


def test_translations_contain_no_turkish_letters():
    dictionary = load_dictionary()
    values = list(dictionary["exact"].values()) + list(dictionary["patterns"].values())
    values += [english for entries in dictionary["scoped"].values() for english in entries.values()]
    # Türkçe özel adlar (anahtar dosyası, değişken adları, KAP) çeviride kalabilir; harf denetiminden önce çıkarılır.
    allowed = ("anahtarlar.env", "GEMINI_UCRETLI_API_KEY", "VELA_VERI_ANAHTARI", "baslat.ps1")
    leftovers = []
    for value in values:
        for name in allowed:
            value = value.replace(name, "")
        if TURKISH_LETTERS.search(value):
            leftovers.append(value)
    assert leftovers == []


def test_pattern_placeholders_match():
    for turkish, english in load_dictionary()["patterns"].items():
        count = turkish.count("{}") + turkish.count("{n}")  # {n}: sayıyla başlayan parça
        assert count > 0, turkish
        used = sorted({int(n) for n in re.findall(r"\{(\d+)\}", english)})
        assert used == list(range(1, count + 1)), (turkish, english)


def test_language_names_are_not_translated():
    # Dil menüsü ve satırdaki değer her dilde kendi adıyla görünür (Türkçe / English).
    html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    assert '<select id="ayarlar-dil" translate="no">' in html
    assert 'id="ayarlar-deger-dil" translate="no"' in html


def test_default_language_is_one_setting_shared_with_index_html():
    # Varsayılan dil tek yerde (i18n.js DEFAULT_LANGUAGE); index.html'deki ilk betik aynı değeri kullanır.
    script = (STATIC_DIR / "js" / "i18n.js").read_text(encoding="utf-8")
    default = re.search(r"export const DEFAULT_LANGUAGE = '(\w+)';", script).group(1)
    assert default == "tr"
    html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    assert f"(localStorage.getItem('vela.dil') || '{default}') === 'en'" in html


# --- G-160d: sunucunun kullanıcıya dönen hata mesajları -----------------------------------------------------------------

WEB_DIR = Path(STATIC_DIR).parent


def _message_key(node) -> str | None:
    """HTTPException mesajının sözlük biçimi: f-string'in değişken parçaları "{}"."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(part.value if isinstance(part, ast.Constant) else "{}" for part in node.values)
    return None


def _server_messages() -> list[tuple[str, int, str]]:
    found = []
    for path in sorted(WEB_DIR.glob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "HTTPException":
                values = list(node.args[1:]) + [k.value for k in node.keywords if k.arg == "detail"]
                for value in values:
                    key = _message_key(value)
                    if key and re.search(r"[^\W\d_]{3}", key):
                        found.append((path.name, node.lineno, normalize(key)))
    return found


def _in_dictionary(key: str, dictionary: dict) -> bool:
    known = set(dictionary["exact"]) | set(dictionary["patterns"])
    parts = key.split("{}")
    for slots in itertools.product(["{}", "{n}"], repeat=len(parts) - 1):
        candidate = parts[0] + "".join(slot + part for slot, part in zip(slots, parts[1:]))
        if candidate in known:
            return True
    return False


def test_server_error_messages_have_translations():
    dictionary = json.loads(DICTIONARY.read_text(encoding="utf-8"))
    messages = _server_messages()
    assert len(messages) > 50  # denetim gerçekten mesaj buluyor
    missing = [f"{name}:{line} {key}" for name, line, key in messages if not _in_dictionary(key, dictionary)]
    assert missing == []


def test_every_news_source_name_has_an_english_translation():
    """Denetim 12.12 (G-530): Başlıklar sayfasındaki kaynak adları sunucudan gelir; yeni kaynak eklenince sözlüğe de
    girmeli, yoksa İngilizce arayüzde Türkçe kalır."""
    from vela.data import news

    exact = load_dictionary()["exact"]
    assert sorted(s.title for s in news.SOURCES.values() if s.title not in exact) == []
