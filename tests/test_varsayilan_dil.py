"""G-1355…G-1357 (Yağız 24.12: "herseyin default hali ingilzce"): program, kurulum/güncelleme/kaldırma ekranları ve
indirilen metinler varsayılan olarak İngilizcedir; seçilmiş ya da eskiden beri kullanılan dil korunur."""

import json
from pathlib import Path

import pytest

from vela.web import launcher_language as dil
from vela.web import masaustu, masaustu_guncelle as mg, masaustu_kaldirma

ROOT = Path(__file__).parents[1]
TURKISH = set("çğışöüİĞŞÇÖÜ")


def settings(tmp_path, values) -> Path:
    (tmp_path / "veri").mkdir(parents=True, exist_ok=True)
    (tmp_path / "veri" / "arayuz_ayarlari.json").write_text(json.dumps(values), encoding="utf-8")
    return tmp_path


def test_new_install_is_english(tmp_path):
    assert dil.of(tmp_path) == "en"
    assert dil.of(settings(tmp_path, {})) == "en"


@pytest.mark.parametrize("chosen", ["tr", "en", "de"])
def test_chosen_language_is_kept(tmp_path, chosen):
    assert dil.of(settings(tmp_path, {"vela.dil": chosen})) == chosen


def test_existing_install_that_never_chose_stays_turkish(tmp_path):
    assert dil.of(settings(tmp_path, {"vela.rehber": "goruldu"})) == "tr"


def test_launcher_texts_follow_the_language(monkeypatch):
    for language, expected in (("en", "Checking for updates…"), ("tr", "Güncelleme kontrol ediliyor…"),
                               ("de", "Suche nach Updates…")):
        monkeypatch.setattr(dil, "_current", language)
        assert dil.say("Güncelleme kontrol ediliyor…") == expected


def test_every_launcher_text_has_english_and_german_with_the_same_slots():
    for turkish, (english, german) in dil.TEXTS.items():
        assert english and german, turkish
        assert not TURKISH & set(english.replace("Velmast", "")), english
        assert english.count("{}") == turkish.count("{}") == german.count("{}"), turkish


def test_every_say_call_in_the_launcher_has_a_translation():
    import ast

    for module in (masaustu, mg, masaustu_kaldirma):
        for node in ast.walk(ast.parse(Path(module.__file__).read_text(encoding="utf-8"))):
            if (isinstance(node, ast.Call) and getattr(node.func, "id", None) == "msg" and node.args
                    and isinstance(node.args[0], ast.Constant)):
                assert node.args[0].value in dil.TEXTS, node.args[0].value


def test_loading_and_uninstall_screens_are_english(monkeypatch, tmp_path):
    monkeypatch.setattr(dil, "_current", "en")
    page = mg.loading_html()
    assert "Opening…" in page and "lang='en'" in page
    seen = []
    masaustu_kaldirma.ask(lambda text, flags: seen.append(text) or 0, [tmp_path])
    assert "will be removed from this computer" in seen[0]


def test_download_and_install_texts_are_english_first():
    guide = (ROOT / "araclar" / "windows_benioku.txt").read_text(encoding="utf-8-sig")
    assert guide.startswith("Velmast - Windows program") and guide.index("Opening") < guide.index("Açmak")
    workflow = (ROOT / ".github" / "workflows" / "windows-exe.yml").read_text(encoding="utf-8")
    assert "Download Velmast.exe and double-click it." in workflow
    script = (ROOT / "araclar" / "mac_linux.sh").read_text(encoding="utf-8")
    echoed = [line for line in script.splitlines() if "echo " in line and not line.lstrip().startswith("#")]
    assert echoed and not any(TURKISH & set(line) for line in echoed)


@pytest.mark.parametrize("language", ["en", "de"])
def test_every_ready_strategy_name_has_a_translation(language):
    import re

    dictionary = json.loads((ROOT / "src/vela/web/static/i18n" / f"{language}.json").read_text(encoding="utf-8"))
    sources = [ROOT / "src/vela/strategies/templates.py", *(ROOT / "src/vela/web/static/js").glob("*.js")]
    names = {name for path in sources if path.name != "custom-indicators.js"
             for name in re.findall(r'@strateji\(ad="([^"]+)"', path.read_text(encoding="utf-8"))}
    code = (ROOT / "src/vela/web/static/js/i18n.js").read_text(encoding="utf-8")
    listed = set(re.findall(r"'([^']+)'", code.split("readyNames = new Set([", 1)[1].split("]);", 1)[0]))
    assert len(names) > 20 and not names - (listed & set(dictionary["exact"])) - {"Stratejinin adı", "Kısa açıklayıcı ad", "..."}
