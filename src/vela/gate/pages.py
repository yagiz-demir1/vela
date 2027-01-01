"""Kapının sayfaları: giriş, üye olma, onay bekleme, kutu hazırlanıyor. Betik yoktur; dış kaynak yüklenmez.

Metinler kodda Türkçedir, programın sözlüğüyle (`web/static/i18n`) çevrilir. Sayfa İngilizce açılır; Türkçe ve Almanca sayfanın
altındaki bağlantıyla seçilir, seçim çerezde kalır.
"""

from __future__ import annotations

import base64
import hashlib
import json
from functools import cache
from html import escape
from pathlib import Path

DICTIONARIES = Path(__file__).resolve().parents[1] / "web" / "static" / "i18n"
LOGIN, SIGN_UP, LOGOUT = "/kapi/giris", "/kapi/uye-ol", "/kapi/cikis"
LANGUAGES = {"en": "English", "tr": "Türkçe", "de": "Deutsch"}
DEFAULT_LANGUAGE = "en"
PREPARING_REFRESH, FULL_REFRESH = 10, 60  # saniye
STYLE = """
:root { color-scheme: dark; }
* { box-sizing: border-box; }
body { margin: 0; min-height: 100vh; display: grid; place-items: center; padding: 24px; background: #0b0b0c; color: #d6d6d8;
  font: 15px/1.5 system-ui, -apple-system, "Segoe UI", sans-serif; }
main { width: 100%; max-width: 360px; }
h1 { margin: 0 0 20px; font-size: 22px; font-weight: 600; color: #fff; }
p { margin: 0 0 16px; }
label { display: block; margin-bottom: 14px; color: #a2a2a8; font-size: 13px; }
input { display: block; width: 100%; margin-top: 6px; padding: 10px 12px; font: inherit; font-size: 16px; color: #fff;
  background: #17171a; border: 1px solid #3a3a40; border-radius: 6px; }
button { width: 100%; padding: 11px; font: inherit; font-weight: 600; color: #0b0b0c; background: #e8e8ea; border: 0;
  border-radius: 6px; cursor: pointer; }
input:focus-visible, button:focus-visible, a:focus-visible { outline: 2px solid #fff; outline-offset: 2px; }
.hata { padding: 10px 12px; color: #ffc9c4; background: #2a1514; border-radius: 6px; }
.kod { font: 600 26px/1.2 ui-monospace, Consolas, monospace; letter-spacing: 3px; color: #fff; }
.not { font-size: 13px; color: #a2a2a8; }
.alt { margin-top: 18px; font-size: 14px; color: #a2a2a8; }
a { color: #fff; }
nav { display: flex; gap: 16px; margin-top: 28px; font-size: 13px; }
nav a { padding: 4px 0; color: #a2a2a8; text-decoration: none; }
nav a[aria-current] { color: #fff; text-decoration: underline; text-underline-offset: 4px; }
"""
_STYLE_HASH = base64.b64encode(hashlib.sha256(STYLE.encode()).digest()).decode()
HEADERS = {
    "Content-Security-Policy": f"default-src 'none'; style-src 'sha256-{_STYLE_HASH}'; form-action 'self'; "
                               "frame-ancestors 'none'; base-uri 'none'",
    "X-Frame-Options": "DENY",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "same-origin",  # "no-referrer" formun Origin başlığını "null" yapar
}


@cache
def _dictionary(language: str) -> dict[str, str]:
    if language == "tr":
        return {}
    return json.loads((DICTIONARIES / f"{language}.json").read_text(encoding="utf-8"))["exact"]


class Texts:
    """Sayfanın dili: kişinin seçtiği dil, seçmediyse İngilizce (tarayıcının diline bakılmaz)."""

    def __init__(self, language: str = ""):
        self.language = language if language in LANGUAGES else DEFAULT_LANGUAGE

    def __call__(self, text: str) -> str:
        return escape(_dictionary(self.language).get(text, text))


def _page(t: Texts, title: str, body: str, refresh: int | None = None) -> str:
    again = f'<meta http-equiv="refresh" content="{refresh}">' if refresh else ""
    return (f'<!doctype html><html lang="{t.language}"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width, initial-scale=1"><meta name="robots" content="noindex, nofollow">'
            f"{again}<title>{t(title)}</title><style>{STYLE}</style></head>"
            f"<body><main><h1>{t(title)}</h1>{body}</main></body></html>")


def _field(t: Texts, label: str, name: str, kind: str, fill: str, value: str = "") -> str:
    filled = f' value="{escape(value)}"' if value else ""
    return f'<label>{t(label)}<input name="{name}" type="{kind}" autocomplete="{fill}" required{filled}></label>'


def _error(t: Texts, text: str) -> str:
    return f'<p class="hata" role="alert">{t(text)}</p>' if text else ""


def _languages(t: Texts, path: str) -> str:
    links = "".join(f'<a href="{path}?dil={code}" lang="{code}" hreflang="{code}"{" aria-current=true" if code == t.language else ""}>'
                    f"{name}</a>" for code, name in LANGUAGES.items())
    return f'<nav aria-label="{t("Dil")}" translate="no">{links}</nav>'


def login(t: Texts, error: str = "", email: str = "") -> str:
    return _page(t, "Giriş yap", f"""{_error(t, error)}<form method="post" action="{LOGIN}">
{_field(t, "E-posta", "eposta", "email", "username", email)}{_field(t, "Şifre", "sifre", "password", "current-password")}
<button>{t("Giriş yap")}</button></form><p class="alt">{t("Hesabın yok mu?")} <a href="{SIGN_UP}">{t("Üye ol")}</a></p>{_languages(t, LOGIN)}""")


BIRTHDAY_NOTE = "Doğum tarihin üyelik kaydın için istenir; yalnız sen ve programı yöneten kişi görür."


def sign_up(t: Texts, error: str = "", email: str = "", birthday: str = "") -> str:
    return _page(t, "Hesap aç", f"""{_error(t, error)}<form method="post" action="{SIGN_UP}">
{_field(t, "E-posta", "eposta", "email", "username", email)}{_field(t, "Şifre", "sifre", "password", "new-password")}
{_field(t, "Şifre (yeniden)", "sifre2", "password", "new-password")}
{_field(t, "Doğum tarihi", "dogum", "date", "bday", birthday)}<p class="not">{t(BIRTHDAY_NOTE)}</p>
<button>{t("Hesap aç")}</button></form><p class="alt">{t("Hesabın var mı?")} <a href="{LOGIN}">{t("Giriş yap")}</a></p>{_languages(t, SIGN_UP)}""")


def waiting(t: Texts, code: str) -> str:
    return _page(t, "Hesabın onay bekliyor", f"""<p>{t("Bu kodu programı sana veren kişiye gönder:")}</p>
<p class="kod" translate="no">{escape(code)}</p>
<p>{t("Onay verilince yeniden giriş yap.")}</p><p class="alt"><a href="{LOGIN}">{t("Giriş yap")}</a></p>""")


PREPARING = "Kutun hazırlanıyor. Bu 1–2 dakika sürebilir; sayfa kendiliğinden yenilenir."


def preparing(t: Texts) -> str:
    return _page(t, "Hazırlanıyor", f"<p>{t(PREPARING)}</p>{_leave(t)}", PREPARING_REFRESH)


FULL = "Şu an boş yer yok. Yer açılınca kutun kendiliğinden hazırlanır; programı sana veren kişiye haber ver."


def full(t: Texts) -> str:
    return _page(t, "Yer yok", f"<p>{t(FULL)}</p>{_leave(t)}", FULL_REFRESH)


def problem(t: Texts, text: str) -> str:
    return _page(t, "Şu an açılamıyor", f'<p>{t(text)}</p><p class="alt"><a href="/">{t("Yeniden dene")}</a></p>')


def _leave(t: Texts) -> str:
    return f'<form method="post" action="{LOGOUT}"><button>{t("Çıkış yap")}</button></form>'
