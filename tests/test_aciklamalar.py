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
    """JS ve sunucu kaynağındaki metinler; parçalara bölünmüş olanlar birleşik."""
    parts = []
    for path in sorted(APP_DIR.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        parts += [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)]
    for path in sorted((STATIC_DIR / "js").glob("*.js")):
        source = path.read_text(encoding="utf-8").replace("\\'", "'").replace('\\"', '"')
        parts.append(re.sub(r"['`]\s*\+\s*\n?\s*['`]", "", source))
    return "\n".join(parts)


def test_no_text_from_scripts_or_server_is_longer_than_the_limit():
    exact = json.loads((STATIC_DIR / "i18n" / "en.json").read_text(encoding="utf-8"))["exact"]
    texts = _script_and_server_texts()
    assert len(texts) > 100_000  # denetim gerçekten kaynak okuyor
    assert [key for key in exact if len(key) > LIMIT and key in texts] == []


# G-1795 (Yağız 27.12): sayfalarda açıklama notu yok; anlatım rehberde.
MOVED_TO_GUIDE = (
    "Her test ve atölye denemesi kendiliğinden burada görünür.",
    "Atölyeden yalnız umut veren denemeler listelenir; kayıtlar silinmez.",
    "Umut veren: Sharpe'ı al-tut'tan yüksek, en az 3 işlemli, geleceğe bakmayan.",
    "Kesikli çizgi: ortanca (en çok son 10 yıl).",
    "Testler bir bilançoyu ancak açıklandığı günden sonra kullanır.",
    "Sadece geliştirme dönemi; her sembol bir deneme sayılır.",
    "Sık al-sat pahalıdır: her gün işlem yılda yaklaşık 250 alım ve 250 satım demektir.",
    "Fiyat stopun ötesinde açılırsa açılıştan çıkılır.",
    "Teminat her kapanışta denetlenir; yetmezse pozisyon küçülür.",
    "Kendi göstergelerin (★) hep testin mumuyla hesaplanır.",
    "Bütün kombinasyonlar yalnız geliştirme döneminde test edilir ve iyiden kötüye sıralanır.",
    "Tek sembolde iyi görünen strateji oraya şansla uymuş olabilir.",
    "Finansal oranlar açıklandığı günden sonra kullanılır.",
    "Kutu boyu: piyasa değeri. Renk: seçilen dönemdeki değişim.",
    "Temel 46 puan: ucuzluk 23 (F/K, PD/DD, FD/FAVÖK).",
    "Kaynaklar: Fed, ECB, BoE, BoJ, TCMB, BLS, Eurostat, ONS.",
    "Yalnız başlık, kaynak ve zaman saklanır; arşiv bu bilgisayardadır.",
    "Her başlık bir kez sınıflanır: olay türü, bölge, önem.",
    "Stratejiler, göstergeler, kağıt işlemler, alarmlar, çizimler ve listeler.",
    "Örnek: risk %1, zarar kes %4 → pozisyon %25.",
    "Kayma, 60 günlük oynaklık ve dolar hacminden tahmin edilir.",
    "Örnek: haftalık kapanış > haftalık 10'luk ortalama = trend yukarı.",
)


def test_pages_have_no_explanation_notes():
    html = _html()
    for mark in ("aciklama-ayrinti", "arastirma-zaman-notu", "arastirma-amac-notu", "formul-yardimi",
                 'id="toplu-aciklama"', 'id="saglik-not"', "kod-ipucu", "hesap-bilgi"):
        assert mark not in html, mark


def test_removed_notes_are_told_in_the_guide():
    html = _html()
    guide = (STATIC_DIR / "js" / "guide-topics.js").read_text(encoding="utf-8").replace("\\'", "'")
    for text in MOVED_TO_GUIDE:
        assert text not in html, text
        assert text in guide, text


def test_data_sources_of_the_financials_are_in_about_not_beside_the_statements():
    html = _html()
    assert 'aria-label="Finansallar hakkında"' not in html
    about = html.split('data-bolum="hakkinda"')[1].split("</section>")[0]
    assert all(name in about for name in ("İş Yatırım", "SEC", "Yahoo Finance"))
