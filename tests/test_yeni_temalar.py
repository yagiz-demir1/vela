"""G-1810, G-1811: beş yeni tema ve açık temanın yeşili/kırmızısı. Renkler app.css'te; üç yerdeki tema listesi aynı olmalı."""

import re
from pathlib import Path

import pytest

STATIC = Path(__file__).resolve().parents[1] / "src" / "vela" / "web" / "static"
CSS = (STATIC / "css" / "app.css").read_text(encoding="utf-8")
NEW = ["gece", "grafit", "kahve", "krem", "buz"]
LIGHT = {"acik", "krem", "buz"}


def declared(selector: str) -> dict[str, str]:
    """Seçicinin geçtiği `:root` kurallarındaki değişkenler; sonraki kural öncekini ezer."""
    values = {}
    for selectors, body in re.findall(r"^(:root[^{]*)\{([^}]*)\}", CSS, flags=re.M):
        if selector in [part.strip() for part in selectors.split(",")]:
            values |= dict(re.findall(r"(--[\w-]+):\s*([^;]+);", re.sub(r"/\*.*?\*/", "", body)))
    return values


def tokens(theme: str) -> dict[str, str]:
    return declared(":root") | declared(f':root[data-tema="{theme}"]')


def luminance(color: str) -> float:
    parts = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    red, green, blue = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in parts]
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def contrast(one: str, two: str) -> float:
    low, high = sorted([luminance(one), luminance(two)])
    return (high + 0.05) / (low + 0.05)


def test_theme_lists_in_script_and_page_match():
    script = (STATIC / "js" / "theme.js").read_text(encoding="utf-8")
    listed = re.findall(r"\['(\w+)', '", re.search(r"THEMES = \[(.*?)\];", script, flags=re.S).group(1))
    assert listed == ["koyu", "acik", *NEW, "sistem"]
    first_paint = re.search(r"\[([^\]]*)\]\.includes\(t\)", (STATIC / "index.html").read_text(encoding="utf-8")).group(1)
    assert re.findall(r"\w+", first_paint) == ["acik", *NEW]


@pytest.mark.parametrize("theme", ["koyu", "acik", *NEW])
def test_text_is_readable_on_every_surface(theme):
    colors = tokens(theme)
    pairs = [(text, surface) for text in ("--yazi", "--soluk", "--ikincil", "--parlak", "--yukari", "--asagi", "--baglanti")
             for surface in ("--zemin", "--panel", "--kontrol")]
    pairs += [(f"--{kind}-yazi", f"--{kind}-zemin") for kind in ("uyari", "hata", "iyi", "suren", "secim")]
    pairs += [("--vurgu-yazi", "--vurgu"), ("--yazi", "--secili-satir"), ("--yukari", "--secili-satir"),
              ("--asagi", "--secili-satir")]
    weak = {pair: round(contrast(colors[pair[0]], colors[pair[1]]), 2) for pair in pairs
            if contrast(colors[pair[0]], colors[pair[1]]) < 4.5}
    assert weak == {}


@pytest.mark.parametrize("theme", NEW)
def test_new_theme_uses_the_right_base(theme):
    """Açık temadan türeyen temada tarayıcının kendi parçaları (takvim, açılır liste) da açık çizilir."""
    own = [selectors for selectors, body in re.findall(r"^(:root[^{]*)\{([^}]*)\}", CSS, flags=re.M)
           if f'"{theme}"' in selectors and "color-scheme: light" in body]
    assert bool(own) == (theme in LIGHT)
