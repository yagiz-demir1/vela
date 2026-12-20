"""Tema uyumlu buton durumları, açılır menü/sekme geçişleri ve açılış animasyonu (app.css)."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP_CSS = ROOT / "src" / "vela" / "web" / "static" / "css" / "app.css"


def _css() -> str:
    return APP_CSS.read_text(encoding="utf-8")


def _theme_block(selector: str) -> str:
    css = _css()
    match = re.search(rf"{re.escape(selector)}\s*\{{([^}}]*)\}}", css, flags=re.S)
    assert match is not None, f"{selector} bloğu bulunamadı"
    return match.group(1)


def test_both_themes_define_hover_and_shadow_tokens():
    dark = _theme_block(":root")
    light = _theme_block(':root[data-tema="acik"]')
    for token in ("--kontrol-ust:", "--golge:", "--golge-buyuk:"):
        assert token in dark, f"koyu temada {token} eksik"
        assert token in light, f"açık temada {token} eksik"


def test_buttons_define_hover_active_focus_visible_and_transition():
    css = _css()
    assert ".dugme:not(:disabled):hover" in css
    assert ".dugme:not(:disabled):active" in css
    assert ".dugme:focus-visible" in css
    assert ".dugme-grubu button:not(:disabled):hover" in css
    assert ".dugme-grubu button:not(:disabled):active" in css
    assert ".dugme-grubu button:focus-visible" in css
    dugme_rule = _theme_block(".dugme")
    assert "transition:" in dugme_rule


def test_hardcoded_confirm_colors_and_menu_shadows_use_theme_tokens():
    css = _css()
    assert "#6b1f1f" not in re.sub(r"--hata-kenar:\s*#6b1f1f;", "", css)
    assert "rgba(0, 0, 0, 0.5)" not in css
    assert "rgba(0,0,0,0.5)" not in css
    assert "rgba(0, 0, 0, 0.4)" not in css
    assert "rgba(0, 0, 0, 0.6)" not in css
    assert "var(--golge)" in css
    assert "var(--golge-buyuk)" in css


def test_opening_and_menu_animations_exist_with_reduced_motion_guard():
    css = _css()
    for name in ("@keyframes adiBarAc", "@keyframes adiPanelAc", "@keyframes adiMenuAc"):
        assert name in css, f"{name} eksik"
    assert "animation: adiBarAc" in css
    assert "animation: adiPanelAc" in css
    assert "animation: adiMenuAc" in css
    reduced = re.search(r"@media\s*\(prefers-reduced-motion:\s*reduce\)\s*\{(.*?)\}\s*$", css, flags=re.S)
    assert reduced is not None, "prefers-reduced-motion kuralı eksik"
    body = reduced.group(1)
    assert "animation:" in body and "transition:" in body
