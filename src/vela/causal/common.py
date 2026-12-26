"""Haber kaydı modüllerinin ortak parçaları: klasör, saat, harf eşitleme ve modele şemalı soru (G-1604)."""

from __future__ import annotations

import inspect
import json
import os
import re
from collections.abc import Callable
from pathlib import Path

import pandas as pd

# Klasörün ve ortam değişkeninin eski adı bilerek duruyor: başlık kaydı ve kullanıcının eski kayıtları orada.
DEFAULT_DIR = Path("veri") / "nedensellik"
STAMP = "%Y-%m-%dT%H:%M:%SZ"  # zamanlar UTC
OTHER_TITLE = "Diğer (listede karşılığı yok)"
MAX_SUMMARY = 300  # karakter
JSON_BLOCK = re.compile(r"```[ \t]*(?:json)?[ \t]*\n?(.*?)```", re.S | re.I)


def folder() -> Path:
    return Path(os.environ.get("VELA_NEDENSELLIK_DIR") or DEFAULT_DIR)


def now() -> pd.Timestamp:
    """Şu an (UTC, saniyesiyle; saat dilimsiz); testlerde değiştirilir. Gün gereken yer `normalize` eder."""
    return pd.Timestamp.now(tz="UTC").tz_localize(None).floor("s")


def fold(text: str) -> str:
    """Türkçe harf farkını yok sayan küçük harf: İ/I/ı/i aynı sayılır ("Türk Hava Yolları" = "TURK HAVA YOLLARI")."""
    text = text.replace("İ", "i").replace("I", "i").lower().replace("ı", "i").replace("\u0307", "")
    return text.translate(str.maketrans("çğöşü", "cgosu"))


def accepts_schema(ask: Callable[..., str]) -> bool:
    """Model işlevi JSON şeması alıyor mu (`GeminiProposer.ask` alır; testlerin sahte modeli almayabilir)."""
    try:
        return "schema" in inspect.signature(ask).parameters
    except (TypeError, ValueError):
        return False


def call(ask: Callable[..., str], prompt: str, schema: dict) -> str:
    """`ask` şema kabul ediyorsa şemayla, etmiyorsa düz istemle çağırır."""
    return ask(prompt, schema=schema) if accepts_schema(ask) else ask(prompt)


def _blocks(text: str) -> list[str]:
    """Cevaptaki JSON metinleri: kod blokları; yoksa ilk "[" ile son "]" (ya da "{"…"}") arası."""
    blocks = [b for b in JSON_BLOCK.findall(text or "") if b.strip()]
    if blocks:
        return blocks
    for left, right in (("[", "]"), ("{", "}")):
        start, end = (text or "").find(left), (text or "").rfind(right)
        if 0 <= start < end:
            return [text[start:end + 1]]
    return []


def items(text: str) -> list:
    """Model cevabındaki ilk okunabilen JSON listesi; tek nesne tek elemanlı liste olur."""
    for block in _blocks(text):
        try:
            data = json.loads(block)
        except ValueError:
            continue
        return data if isinstance(data, list) else [data]
    return []
