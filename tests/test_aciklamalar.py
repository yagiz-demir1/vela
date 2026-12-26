"""G-1665: programdaki açıklamalar kısa ve maddeli; uzun paragraf yok."""

import ast
import json
import re
from html.parser import HTMLParser

from vela.web.app import STATIC_DIR

LIMIT = 160
APP_DIR = STATIC_DIR.parents[1]
BLOCKS = {"p", "li", "summary"}
VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}


class _Blocks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stack: list[tuple[str, bool]] = []  # (etiket, ayrı bir açıklama bloğu mu)
        self.open: list[list[str]] = []
        self.texts: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag in VOID_TAGS:
            return
        # "data-kaynak-notu": aynı paragrafta yalnız biri görünen seçenek metinleri; her biri ayrı ölçülür.
        block = tag in BLOCKS or "data-kaynak-notu" in dict(attrs)
        self.stack.append((tag, block))
        if block:
            self.open.append([])

    def handle_endtag(self, tag):
        if tag in VOID_TAGS or not self.stack:
            return
        _, block = self.stack.pop()
        if block and self.open:
            self.texts.append(" ".join("".join(self.open.pop()).split()))

    def handle_data(self, data):
        if self.open:
            self.open[-1].append(data)


def _html() -> str:
    return (STATIC_DIR / "index.html").read_text(encoding="utf-8")


def test_no_explanation_block_is_longer_than_the_limit():
    parser = _Blocks()
    parser.feed(_html())
    assert len(parser.texts) > 50  # denetim gerçekten metin buluyor
    assert [text for text in parser.texts if len(text) > LIMIT] == []


def test_asset_type_box_is_removed_from_financials():
    assert "Varlık türüne göre bu sekme" not in _html()


def test_assumption_window_has_no_text_lines_under_the_settings():
    dialog = _html().split('<dialog id="varsayim-penceresi"')[1].split("</dialog>")[0]
    assert "ayar-ipucu" not in dialog and dialog.count('class="soru"') == 7


def test_warnings_that_protect_the_user_stay_visible():
    visible = " ".join(part.split("</details>")[-1] for part in _html().split("<details"))
    assert "Getiri tahmini değildir; işe yaradığı kanıtlanmadı." in visible
    assert "Gerçek emir gönderilmez." in visible
    assert "final (ayrılmış) dönemine bakma" in visible


def _script_and_server_texts() -> str:
    """JS ve sunucu kaynağındaki metinler; parçalara bölünmüş olanlar birleşik. Nedensellik kapsam dışı."""
    parts = []
    for path in sorted(APP_DIR.rglob("*.py")):
        if "causal" not in str(path):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            parts += [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)]
    for path in sorted((STATIC_DIR / "js").glob("*.js")):
        if "causal" not in path.name:
            source = path.read_text(encoding="utf-8").replace("\\'", "'").replace('\\"', '"')
            parts.append(re.sub(r"['`]\s*\+\s*\n?\s*['`]", "", source))
    return "\n".join(parts)


def test_no_text_from_scripts_or_server_is_longer_than_the_limit():
    exact = json.loads((STATIC_DIR / "i18n" / "en.json").read_text(encoding="utf-8"))["exact"]
    texts = _script_and_server_texts()
    assert len(texts) > 100_000  # denetim gerçekten kaynak okuyor
    assert [key for key in exact if len(key) > LIMIT and key in texts] == []
