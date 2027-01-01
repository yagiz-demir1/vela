"""G-1359: hazır kodların her yorum satırının İngilizcesi ve Almancası vardır; çevrilen kodda sadece yorumlar değişir."""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from vela.strategies.rule_code import rules_to_code
from vela.strategies.templates import TEMPLATES

ROOT = Path(__file__).parents[1]
JS = ROOT / "src" / "vela" / "web" / "static" / "js"


def ready_codes() -> list[str]:
    examples = (JS / "own-code-examples.js").read_text(encoding="utf-8")
    research = (JS / "research.js").read_text(encoding="utf-8")
    custom = (JS / "custom-indicators.js").read_text(encoding="utf-8")
    first = re.search(r"const OWN_CODE_EXAMPLE = '(# [^']*)\\n'", research).group(1)
    return [t["code"] for t in TEMPLATES] + re.findall(r"code: `(.*?)`", examples, re.S) + [
        first, re.search(r"const TEMPLATE = `(.*?)`;", custom, re.S).group(1),
        rules_to_code("x", [{"left": {"name": "close"}, "op": ">", "right": 1}],
                      [{"left": {"name": "close"}, "op": "<", "right": 1}]),
    ]


def localized(codes: list[str], language: str) -> list[str]:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node yok")
    script = (f"import {{ localCode }} from {json.dumps((JS / 'code-notes.js').as_uri())};"
              "let text=''; for await (const part of process.stdin) text += part;"
              f"console.log(JSON.stringify(JSON.parse(text).map((c) => localCode(c, {json.dumps(language)}))));")
    done = subprocess.run([node, "--input-type=module", "-e", script], input=json.dumps(codes), capture_output=True,
                          text=True, encoding="utf-8", check=True)
    return json.loads(done.stdout)


@pytest.mark.parametrize("language", ["en", "de"])
def test_every_comment_is_translated_and_code_lines_do_not_change(language):
    codes = ready_codes()
    assert len(codes) > 25
    for before, after in zip(codes, localized(codes, language)):
        old, new = before.splitlines(), after.splitlines()
        assert len(old) == len(new)
        for a, b in zip(old, new):
            if a.lstrip().startswith("#"):
                assert b.lstrip().startswith("#") and a != b, a
            else:
                assert a == b


def test_turkish_keeps_the_code_as_written():
    codes = ready_codes()
    assert localized(codes, "tr") == codes


def test_server_templates_stay_turkish_so_tried_codes_still_match():
    """Denenmiş kod metniyle eşleşir (`TemplateProposer.tried`): sunucunun ürettiği kod değişmez."""
    from vela.research.template_scan import TemplateProposer, all_candidates

    first = all_candidates()[0]
    assert "# Hazır strateji" in first and first not in TemplateProposer(tried={first}).propose("", [], 5)


@pytest.mark.parametrize("language", ["en", "de"])
def test_rule_builder_lines_leave_no_turkish_words(language):
    cross = {"left": {"name": "sma", "params": {"window": 20}, "timeframe": "1w"}, "op": "crosses_above",
             "right": {"name": "sma", "params": {"window": 50}, "timeframe": "1mo"}}
    under = {"left": {"name": "close"}, "op": "crosses_below", "right": 1}
    codes = [rules_to_code("x", [cross, under], [under, cross], "ve", "veya"),
             rules_to_code("x", [cross, under], [under, cross], "veya", "ve")]
    for code in localized(codes, language):
        notes = " ".join(line for line in code.splitlines() if line.startswith("#"))
        for word in ("Giriş", "Çıkış", "Kural", "keser", "haftalık", "aylık", "(ve)", "(veya)"):
            assert word not in notes, notes
