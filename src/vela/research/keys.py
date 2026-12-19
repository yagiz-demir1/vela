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
from pathlib import Path

DEFAULT_FILE = Path("anahtarlar.env")
FREE_NAME = "GEMINI_API_KEY"
PAID_NAME = "GEMINI_UCRETLI_API_KEY"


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
    try:
        lines = path.read_text(encoding="utf-8-sig").splitlines()
    except OSError:
        lines = []
    kept = [line for line in lines if line.split("=", 1)[0].strip() != name or line.lstrip().startswith("#")]
    if value is not None:
        kept.append(f"{name}={value}")
    atomic_write_text(path, "".join(line + "\n" for line in kept), newline="")
