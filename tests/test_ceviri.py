"""G-160: İngilizce çeviri sözlüğü (`static/i18n/en.json`).

Arayüz metinleri kodda Türkçe kalır; English seçilince `js/i18n.js` sayfadaki yazıları bu sözlükle değiştirir.
Burada: index.html'deki her görünen metnin ve ipucunun sözlükte karşılığı var mı, sözlük düzgün mü.
"""

import ast
import itertools
import json
import re
import subprocess
from html.parser import HTMLParser
from pathlib import Path

import pandas as pd
import pytest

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
    allowed = ("anahtarlar.env", "GEMINI_UCRETLI_API_KEY", "VELA_VERI_ANAHTARI")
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
    assert 'id="ayarlar-dil" translate="no"' in html


def test_default_language_is_one_setting_shared_with_index_html():
    # Varsayılan dil tek yerde (i18n.js DEFAULT_LANGUAGE); index.html'deki ilk betik aynı değeri kullanır.
    script = (STATIC_DIR / "js" / "i18n.js").read_text(encoding="utf-8")
    default = re.search(r"export const DEFAULT_LANGUAGE = '(\w+)';", script).group(1)
    assert default == "en"  # G-1355 (Yağız 24.12)
    html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    assert f"(localStorage.getItem('vela.dil') || '{default}') !== 'tr'" in html  # G-450: her çeviri dili (Türkçe dışı)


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


# --- G-450: Almanca (Deutsch) sözlük `static/i18n/de.json` -----------------------------------------------------------

GERMAN = STATIC_DIR / "i18n" / "de.json"
# Almancada da olan ö, ü (ve Ö, Ü) hariç: sadece Türkçeye özgü harfler.
TURKISH_ONLY_LETTERS = re.compile(r"[çğışÇĞİŞ]")


def load_german() -> dict:
    def no_duplicates(pairs):
        keys = [key for key, _ in pairs]
        duplicates = {key for key in keys if keys.count(key) > 1}
        assert not duplicates, f"aynı anahtar iki kez: {sorted(duplicates)}"
        return dict(pairs)

    return json.loads(GERMAN.read_text(encoding="utf-8"), object_pairs_hook=no_duplicates)


def _german_values(dictionary: dict) -> list[str]:
    values = list(dictionary["exact"].values()) + list(dictionary["patterns"].values())
    return values + [german for entries in dictionary["scoped"].values() for german in entries.values()]


def test_german_dictionary_covers_exactly_the_english_keys():
    # İngilizcede çevrilen her metin Almancada da çevrilir; fazlası ya da eksiği yok.
    english, german = load_dictionary(), load_german()
    assert set(german) == {"exact", "patterns", "scoped"}
    for section in ("exact", "patterns"):
        assert sorted(set(english[section]) - set(german[section])) == [], section
        assert sorted(set(german[section]) - set(english[section])) == [], section
    assert set(german["scoped"]) == set(english["scoped"])
    for selector, entries in english["scoped"].items():
        assert set(german["scoped"][selector]) == set(entries), selector


def test_every_text_in_index_html_has_a_german_translation():
    exact = {normalize(key) for key in load_german()["exact"]}
    missing = sorted({text for text in index_texts() if text not in exact})
    assert missing == []


def test_server_error_messages_have_german_translations():
    german = load_german()
    missing = [f"{name}:{line} {key}" for name, line, key in _server_messages() if not _in_dictionary(key, german)]
    assert missing == []


def test_german_translations_are_filled_and_contain_no_turkish_letters():
    allowed = ("anahtarlar.env", "GEMINI_UCRETLI_API_KEY", "VELA_VERI_ANAHTARI")
    leftovers = []
    for value in _german_values(load_german()):
        assert value.strip(), "boş çeviri"
        for name in allowed:
            value = value.replace(name, "")
        if TURKISH_ONLY_LETTERS.search(value):
            leftovers.append(value)
    assert leftovers == []


def test_german_is_not_a_copy_of_english():
    # Uzun metinlerin çoğu İngilizceden farklı olmalı (kopyalanıp çevrilmemiş sözlük yakalanır).
    english, german = load_dictionary(), load_german()
    long_keys = [key for key, value in english["exact"].items() if len(value.split()) >= 4]
    same = [key for key in long_keys if german["exact"][key] == english["exact"][key]]
    assert len(long_keys) > 300
    assert len(same) <= len(long_keys) // 50, same[:20]


def test_german_pattern_placeholders_match():
    for turkish, german in load_german()["patterns"].items():
        count = turkish.count("{}") + turkish.count("{n}")
        used = sorted({int(n) for n in re.findall(r"\{(\d+)\}", german)})
        assert used == list(range(1, count + 1)), (turkish, german)


def test_german_uses_consistent_finance_terms():
    # Aynı kavram her yerde aynı Almanca terimle (Yağız 12.12 isteği; koordinatör notundaki terimler).
    german = load_german()
    english = load_dictionary()
    pairs = [(key, english["exact"][key], value) for key, value in german["exact"].items()]
    def uses(word):
        return [g for _, e, g in pairs if word in e]
    assert all("Kurs-Gewinn-Verhältnis" in g or "KGV" in g for g in uses("P/E")), "F/K → KGV"
    assert all("Drawdown" in g for g in uses("drawdown") + uses("Drawdown"))
    assert all("Sharpe" in g for g in uses("Sharpe"))
    assert all("Walk-Forward" in g for g in uses("Walk-forward") + uses("walk-forward"))
    assert all("Kausalität" in g or "kausal" in g.lower() for g in uses("Causality"))
    assert german["exact"]["Ayarlar"] == "Einstellungen"
    assert german["exact"]["Grafik"] == "Chart"


def test_every_news_source_name_has_an_english_translation():
    """Denetim 12.12 (G-530): Başlıklar sayfasındaki kaynak adları sunucudan gelir; yeni kaynak eklenince sözlüğe de
    girmeli, yoksa İngilizce arayüzde Türkçe kalır."""
    from vela.data import news

    exact = load_dictionary()["exact"]
    assert sorted(s.title for s in news.SOURCES.values() if s.title not in exact) == []


def test_every_news_event_type_title_is_translated():
    """G-791: olay türü başlıkları sunucudan gelir; yeni tür eklenince iki sözlüğe de girmeli."""
    from vela.causal import events

    fixed = {"sirket", "jeopolitik", *events.NEWS}  # başlığı sabit metin olan gruplar (diğerleri seri adından kurulur)
    titles = sorted(row["title"] for row in events.news_catalog() if row["group"] in fixed)
    assert len(titles) >= 30
    for dictionary in (load_dictionary()["exact"], load_german()["exact"]):
        assert [title for title in titles if title not in dictionary] == []


def test_news_history_titles_of_proxy_types_are_translated():
    """G-881: vekilli türlerin haber geçmişi ayrı türdür; başlıkları da iki sözlükte olmalı."""
    from vela.causal import events

    titles = [events.GEOPOLITICS[f"{code}{events.NEWS_TWIN_SUFFIX}"] for code in events.NEWS_TWINS]
    for dictionary in (load_dictionary()["exact"], load_german()["exact"]):
        assert [title for title in titles if title not in dictionary] == []


def test_exact_keys_have_no_placeholder():  # G-1368: "{}" içeren cümle "exact"te durursa hiçbir metne uymaz
    for dictionary in (load_dictionary(), load_german()):
        assert [key for key in dictionary["exact"] if "{}" in key or "{n}" in key] == []


def _untranslated(texts: list[str]) -> list[str]:
    """Sayfadaki çevirmenden (i18n.js) geçince İngilizce ya da Almancada Türkçe parçası kalan metinler."""
    left = []
    script = """
import { readFileSync } from 'node:fs';
const [language, root] = process.argv.slice(1);
globalThis.localStorage = { getItem: (key) => (key === 'vela.dil' ? language : null), setItem() {} };
const { loadDictionary, t } = await import(`file://${root}/js/i18n.js`);
loadDictionary(JSON.parse(readFileSync(`${root}/i18n/${language}.json`, 'utf8')));
console.log(JSON.stringify(JSON.parse(readFileSync(0, 'utf8')).map((text) => t(text))));
"""
    for language, letters in (("en", "çğıöşüÇĞİÖŞÜ"), ("de", "çğışÇĞİŞ")):
        answer = subprocess.run(["node", "--input-type=module", "-e", script, language, STATIC_DIR.as_posix()], check=True,
                                input=json.dumps(texts), capture_output=True, text=True, encoding="utf-8")
        translated = json.loads(answer.stdout)
        left += [text for text, new in zip(texts, translated, strict=True)
                if text == new or any(letter in new for letter in letters)]
    return left


def test_texts_made_by_the_server_are_fully_translated():  # G-1368
    """Veri ve hata metinleri sayfadaki çevirmenden (i18n.js) geçince hiç Türkçe parça kalmamalı."""
    from vela.causal import headlines, propose, scan_health
    from vela.data import external
    from vela.engine.layers import opsiyon, prepared_legs, spot, vadeli
    from vela.engine.sessions import TIMING_TEXTS
    from vela.web.layered_measure import LAYERED_EXECUTIONS
    from vela.web.portfolio_measure import MIXED_NOTE

    def error(make):
        with pytest.raises(ValueError) as caught:
            prepared_legs(make(), pd.bdate_range("2020-01-01", periods=5))
        return str(caught.value)

    texts = [*propose.POLITICAL.values(), scan_health.KNOWN_GAPS[0][3], *TIMING_TEXTS.values(), *LAYERED_EXECUTIONS.values(), MIXED_NOTE,
             *(item["title"] for item in external.available()),
             *(source.title for source in headlines.EXTRA_FEEDS if "(" in source.title),
             "Reel getiri: sonuç ABD TÜFE (mevsimsellikten arındırılmış) ile enflasyondan arındırıldı (her gün, o gün yayımlanmış "
             "son değerle; veri 01.10.2026 dönemine kadar).",
             "Varlık zaten USD ile fiyatlanıyor; çevrim yapılmadı.", "Sonuçlar USD bazında; sinyaller yerel fiyattan hesaplandı.",
             "Haber olay kaydı kullanıldı: son 48 saatte 12 önemli başlık (GitHub'da dört saatte bir sınıflanır).",
             "Russell 2000 endeksi (ABD küçük şirketler)", "Kayan pencere: al-tut'tan iyi 8 / 22 pencere (10 eşit)",
             error(lambda: vadeli(30)), error(lambda: spot(1.5)), error(lambda: opsiyon("put2")), error(lambda: vadeli(float("nan"))),
             error(lambda: opsiyon("satim", kullanim=0.95)), error(lambda: opsiyon("satim", oynaklik=0.2))]
    assert _untranslated(texts) == []


def test_errors_of_the_users_code_are_fully_translated():  # G-1407
    """Atölyede kodun verdiği hatalar ve katman notları: iç içe cümleler dahil hiç Türkçe parça kalmamalı."""
    from vela.engine.layers import prepared_legs, spot, vadeli
    from vela.research.param_grid import range_values
    from vela.strategies import guard
    from vela.strategies.python_strategy import _WHOLE_NEEDED, compile_strategy

    def error(run):
        with pytest.raises(ValueError) as caught:
            run()
        return str(caught.value)

    days = pd.bdate_range("2020-01-01", periods=5)
    head, tail = "@strateji(ad='A'", ")\ndef a(f, g, p):\n    return f.close > 0, f.close < 0"
    other_days = pd.Series(1.0, index=days + pd.Timedelta(days=60))
    texts = [error(lambda: prepared_legs([spot(0.6), spot(0.6)], days)), error(lambda: prepared_legs([spot(0.1)] * 7, days)),
             error(lambda: prepared_legs([spot(0.1), 3], days)), error(lambda: prepared_legs(vadeli("x"), days)),
             error(lambda: prepared_legs(spot(float("inf")), days)), error(lambda: prepared_legs(vadeli(other_days), days)),
             error(lambda: range_values(1, 5, 0)), "n: " + error(lambda: range_values(5, 1, 1)),
             error(lambda: guard.check_params({"a b": 1})), error(lambda: guard.check_params({"a": {}})),
             error(lambda: compile_strategy(f"{head}, parametreler=[1]{tail}")),
             error(lambda: compile_strategy(f"{head}, zaman='x'{tail}")),
             f"Strateji çalışırken hata: {_WHOLE_NEEDED}",
             "Hiçbir sembol ölçülemedi: THYAO.IS için oynaklık endeksi yok; opsiyonun oynaklığını kodda ver: "
             "opsiyon(..., oynaklik=g.hv(30)). (ve 2 hata daha)",
             "Tavan/taban kuralı katmanlı stratejide uygulanmadı: kilitli günde de işlem yapılmış sayıldı.",
             "BIST'te açığa satış yasağı hissenin kendisi içindir; vadeliyle açığa satış serbest sayıldı.",
             "Her sembol tek başına; işlem maliyeti hariç, nakit faizi dahil. Al-tut'tan iyi sembol: 3 / 7"]
    assert _untranslated(texts) == []


def test_notes_and_errors_of_intraday_orders_are_fully_translated():  # G-1412
    from vela.engine.orders import emir, prepared_orders
    from vela.web.order_measure import IN_CODE_AND_WINDOW, NO_ORDERS, NO_OVERNIGHT, order_notes

    def error(make):
        with pytest.raises(ValueError) as caught:
            prepared_orders(make(), pd.bdate_range("2020-01-01", periods=5))
        return str(caught.value)

    summary = {"trades": 9, "stops": 3, "takes": 2, "trails": 1, "placed": 12, "filled": 7, "unclear": 4, "gaps": 2}
    texts = [*order_notes(summary, {"stop", "take", "limit"}, (0.123, -0.05), 1, 0.4), *order_notes(summary, {"take"}, None, 5, 0.4),
             IN_CODE_AND_WINDOW, NO_ORDERS, NO_OVERNIGHT, error(emir), error(lambda: emir(stop=0.05)), error(lambda: emir(stop=0)),
             error(lambda: emir(takip=200)), error(lambda: emir(limit="x")), error(lambda: emir(limit=1, limit_gun=0)),
             error(lambda: emir(stop=pd.Series([5.0])))]
    assert _untranslated(texts) == []
