"""G-1665: programdaki açıklamalar kısa ve maddeli; uzun paragraf yok."""

from html.parser import HTMLParser

from vela.web.app import STATIC_DIR

LIMIT = 160
BLOCKS = {"p", "li", "summary"}
# Ayarlar penceresi ve geriye dönük test sayfası başka işlerde değişiyor; onlar ayrı kısaltılacak.
SKIPPED_IDS = {"ayarlar-penceresi", "arastirma"}
VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}


class _Blocks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stack: list[tuple[str, bool]] = []  # (etiket, içi atlanıyor mu)
        self.open: list[list[str]] = []
        self.texts: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag in VOID_TAGS:
            return
        skip = bool(self.stack and self.stack[-1][1]) or dict(attrs).get("id") in SKIPPED_IDS
        self.stack.append((tag, skip))
        if tag in BLOCKS and not skip:
            self.open.append([])

    def handle_endtag(self, tag):
        if tag in VOID_TAGS or not self.stack:
            return
        _, skip = self.stack.pop()
        if tag in BLOCKS and not skip and self.open:
            self.texts.append(" ".join("".join(self.open.pop()).split()))

    def handle_data(self, data):
        if self.open and not (self.stack and self.stack[-1][1]):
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


def test_warnings_that_protect_the_user_stay_visible():
    visible = " ".join(part.split("</details>")[-1] for part in _html().split("<details"))
    assert "Getiri tahmini değildir; işe yaradığı kanıtlanmadı." in visible
    assert "Gerçek emir gönderilmez; bunlar testin hesap varsayımlarıdır." in visible
    assert "final (ayrılmış) dönemine bakma" in visible
