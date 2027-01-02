"""Velmast tanıtım sayfası (tanitim/): arama motorlarına kapalı, İngilizce açılır, üç dil tam, görselleri yerinde."""

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SOURCE = Path(__file__).resolve().parents[1] / "tanitim"
SITE: Path


@pytest.fixture(scope="module", autouse=True)
def built(tmp_path_factory):
    """Sayfa geçici bir klasöre üretilir: depoya üretilmiş dosya yazılmaz."""
    global SITE
    work = tmp_path_factory.mktemp("tanitim") / "tanitim"
    shutil.copytree(SOURCE, work)
    subprocess.run([sys.executable, str(work / "build.py")], check=True)
    SITE = work / "site"


def page() -> str:
    return (SITE / "index.html").read_text(encoding="utf-8")


def markup() -> str:
    return page().split("<script>")[0]


def words() -> dict:
    line = next(row for row in page().splitlines() if row.lstrip().startswith("const I18N"))
    return {lang: json.loads(re.search(lang + r": (\{.*?\})(?=, [a-z]{2}: \{| \};)", line).group(1)) for lang in ("tr", "de")}


def test_search_engines_are_told_not_to_index():
    assert re.search(r'<meta name="robots" content="noindex[^"]*">', page())
    assert "X-Robots-Tag: noindex" in (SITE / "_headers").read_text(encoding="utf-8")
    # Tarama engellenirse arama motoru noindex'i göremez: robots.txt taramaya izin verir.
    assert "Disallow: /" not in (SITE / "robots.txt").read_text(encoding="utf-8")


def test_nothing_in_the_site_carries_the_owner_name():
    for path in SITE.rglob("*"):
        if path.is_file():
            assert not re.search(rb"yagiz|demir1|poyraz|github\.com", path.read_bytes(), flags=re.I), path.name


def test_download_button_goes_through_our_own_address():
    assert '<a class="btn primary" href="/download">' in markup()
    code = (SITE.parent / "functions" / "download.js").read_text(encoding="utf-8")
    assert "/releases/latest/download/Velmast.exe" in code and "Response.redirect" not in code
    assert not (SITE / "_redirects").exists()


def test_every_local_file_exists():
    local = [ref for ref in re.findall(r'(?:src|href)="([^"#]+)"', page()) if "://" not in ref and ref != "/download"]
    assert local and [ref for ref in local if not (SITE / ref.split("?")[0]).is_file()] == []


def test_english_is_the_default_and_the_menu_offers_three_languages():
    assert '<html lang="en">' in page()
    assert re.findall(r'data-lang="(\w+)"[^>]*>([^<]+)<', markup()) == [("en", "English"), ("tr", "Türkçe"), ("de", "Deutsch")]
    assert "localStorage.getItem('velmast.lang') || 'en'" in page()


def test_language_menu_is_drawn_by_the_site_not_by_the_browser():
    assert "<select" not in page()
    assert 'aria-haspopup="menu"' in markup() and markup().count('role="menuitemradio"') == 3


def test_past_events_are_shown_without_claiming_causes_and_details_sit_in_tabs():
    assert "img/olaylar.jpg" in markup() and "not proof of what caused it" in markup()
    panels = re.findall(r'role="tab" id="tab-\w+" aria-controls="(\w+)"', markup())
    assert panels == ["features", "allsec", "setup"]
    assert all(f'role="tabpanel" id="{name}"' in markup() for name in panels)
    for kept in ('id="paths"', 'class="how"', 'class="all"', 'class="honest"', "img/sans-testi.jpg", "img/piyasa.jpg"):
        assert kept in markup()


def test_motion_stops_when_the_visitor_asks_for_less_motion():
    css = page().split("<style>")[1].split("</style>")[0]
    assert "/* Hareketler (26.12)" in css and "@media (prefers-reduced-motion:no-preference)" in css.split("/* Hareketler (26.12)")[1]
    assert "prefers-reduced-motion: reduce" in page().split("startViewTransition")[0].rsplit("<script>", 1)[1]


def test_event_ruler_shows_one_event_at_a_time_and_every_figure_is_translated():
    assert markup().count('class="readout"') == 5 and markup().count('class="readout" hidden') == 4
    assert len(re.findall(r'data-i="\d" aria-pressed="true"', markup())) == 1
    tables = words()
    assert tables["tr"]["evv_iran"] == "+%27,9" and tables["de"]["evv_tariff"] == "-12,2 %"


def test_every_text_has_turkish_and_german():
    keys = set(re.findall(r'data-t="(\w+)"', markup()))
    keys |= {pair.split(":")[1] for value in re.findall(r'data-ta="([^"]+)"', markup()) for pair in value.split(";")}
    assert len(keys) > 60
    for lang, table in words().items():
        assert keys - set(table) == set(), lang
        assert all(table[key].strip() for key in keys), lang


def test_only_the_new_name_is_used():
    assert "Velmast" in page() and "Adiutorius" not in page()


def test_one_download_button_and_one_line_for_the_other_versions():
    assert markup().count('class="btn primary"') == 2 and 'class="btn soon' not in markup()
    assert markup().count("Phone and browser versions coming soon.") == 2
    assert 'href="https://app.velmast.com"' not in page()


def test_product_tabs_keep_every_text_and_picture_and_show_all_without_script():
    names = re.findall(r'role="tab" id="pt-(\w+)" aria-controls="p-\1"', markup())
    assert names == ["chart", "luck", "scan", "market"]
    assert all(f'id="p-{name}"' in markup() for name in names) and 'id="ptabs" role="tablist" aria-label="What is inside" hidden' in markup()
    for picture in ("grafik", "sans-testi", "tarayici", "isi-haritasi", "piyasa", "olaylar"):
        assert f"img/{picture}.jpg" in markup()


def test_only_opened_social_accounts_are_linked():
    links = re.findall(r'href="(https://(?:www\.)?(?:instagram|x|tiktok|youtube|linkedin)\.com/[^"]*)"', page())
    assert links == ["https://www.instagram.com/velmastapp/", "https://x.com/velmastapp"]


def test_sade_menu_ve_ikincil_renk():
    css = (Path(__file__).resolve().parents[1] / "tanitim" / "signature.css").read_text(encoding="utf-8")
    assert "nav.top { border-color:transparent; background:transparent" in css  # sayfa başında kutusuz
    assert "nav.top.stuck { background:rgba(4,18,26,.9)" in css  # kaydırınca yazı okunur
    for secici in (".how li::before", ".all .card svg", '.tabs button[aria-selected="true"]'):
        assert any(s.strip().startswith(secici) and "var(--amber)" in s for s in css.splitlines())
