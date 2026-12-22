"""Gemini anahtarlarını okur (G-098). Anahtarlar Yağız'ın bilgisayarındadır; koda ve depoya yazılmaz.

Önce ortam değişkenleri (`GEMINI_API_KEY`, `GEMINI_UCRETLI_API_KEY`), yoksa `anahtarlar.env` dosyası
(`VELA_ANAHTAR_DOSYASI` ile değişir). Dosya biçimi:

    # yorum
    GEMINI_API_KEY=...
    GEMINI_UCRETLI_API_KEY=...

Ücretli anahtar sadece ücretsiz anahtarın kotası dolunca kullanılır (Yağız, 05.12); ücretsiz anahtar yoksa
ücretli de kullanılmaz.
"""

import os
import re
import threading
import urllib.error
import urllib.request
from pathlib import Path

DEFAULT_FILE = Path("anahtarlar.env")
FREE_NAME = "GEMINI_API_KEY"
PAID_NAME = "GEMINI_UCRETLI_API_KEY"
_WRITE = threading.Lock()  # veri ve Gemini anahtarı aynı dosyada: oku-değiştir-yaz bölünmesin


def key_file() -> Path:
    return Path(os.environ.get("VELA_ANAHTAR_DOSYASI") or DEFAULT_FILE)


def _read_file(path: Path) -> dict[str, str]:
    values = {}
    try:
        text = path.read_text(encoding="utf-8-sig")
    except OSError:
        return values
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, value = line.split("=", 1)
        values[name.strip()] = value.strip().strip('"').strip("'")
    return values


def load_keys() -> dict[str, str | None]:
    """{"free": ücretsiz anahtar ya da None, "paid": ücretli anahtar ya da None}."""
    from_file = _read_file(key_file())
    free = os.environ.get(FREE_NAME) or from_file.get(FREE_NAME) or None
    paid = os.environ.get(PAID_NAME) or from_file.get(PAID_NAME) or None
    return {"free": free, "paid": paid if free else None}


def save_value(name: str, value: str | None) -> None:
    """G-880: `anahtarlar.env`'de tek satırı yazar ya da (value None) siler; öbür satırlar ve yorumlar kalır."""
    from vela.data.atomic import atomic_write_text

    path = key_file()
    with _WRITE:
        try:
            lines = path.read_text(encoding="utf-8-sig").splitlines()
        except OSError:
            lines = []
        kept = [line for line in lines if line.split("=", 1)[0].strip() != name or line.lstrip().startswith("#")]
        if value is not None:
            kept.append(f"{name}={value}")
        atomic_write_text(path, "".join(line + "\n" for line in kept), newline="")


MODELS_URL = "https://generativelanguage.googleapis.com/v1beta/models?pageSize=1"  # kota harcamaz
KEY_SHAPE = re.compile(r"[A-Za-z0-9_.\-]{30,200}")  # Google'ın iki biçimi de geçer: "AIza…" ve "AQ.…"


def default_get(url: str, secret: str) -> bytes:
    request = urllib.request.Request(url, headers={"x-goog-api-key": secret})
    with urllib.request.urlopen(request, timeout=20) as response:
        return response.read()


def check_gemini_key(secret: str) -> str:
    """G-920: anahtarı biçim ve Google'a sorarak denetler. Dönen temizlenmiş anahtardır; geçmezse nedenle `ValueError`."""
    secret = (secret or "").strip()
    if not KEY_SHAPE.fullmatch(secret):
        raise ValueError("Bu bir Gemini anahtarı gibi görünmüyor. Google AI Studio'daki anahtarın tamamını yapıştır.")
    try:
        default_get(MODELS_URL, secret)
    except urllib.error.HTTPError as error:
        if error.code == 429:  # istek sınırı: anahtar tanındı
            return secret
        body = error.read().decode("utf-8", "replace")
        if error.code in (401, 403) or "API_KEY_INVALID" in body:
            raise ValueError("Google bu anahtarı kabul etmedi (geçersiz, silinmiş ya da Gemini API'ye izni yok).") from None
        raise ValueError(f"Google anahtarı denetleyemedi (HTTP {error.code}); biraz sonra yeniden dene.") from None
    except OSError:
        raise ValueError("Google'a ulaşılamadı; internet bağlantısını denetleyip yeniden dene.") from None
    return secret


def key_state() -> dict:
    """Ayarlar → Yapay zeka için: anahtar var mı, ücretli de var mı, nereden okunuyor. Değerler dönmez."""
    found = load_keys()
    place = None if not found["free"] else "ortam" if os.environ.get(FREE_NAME) else "dosya"
    return {"var": bool(found["free"]), "ucretli": bool(found["paid"]), "yer": place}
