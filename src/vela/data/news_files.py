"""Hazır haber paketinin dosyalarını indirme (G-1939). Paketi `haber-paketi.yml` herkese açık `kayit/haber-konu` dalında tutar.

Program yalnız baktığı sembolün ve alanın dosyasını indirir (birkaç KB). İnen dosya `STALE_HOURS` saat yeniden sorulmaz; indirilemezse eldeki
okunur. Paketin kendisine ulaşılamıyorsa ve elde dosya yoksa OSError: ekran "haber yok" değil, kaynağın kapalı olduğunu yazar.
Klasör: `<mum deposu>/haber-konu`.
"""

from __future__ import annotations

import gzip
import json
import time
import urllib.error
import urllib.request
import zlib
from collections.abc import Callable
from pathlib import Path

from vela.data.atomic import atomic_write_with
from vela.data.pack_sync import default_dir

BASE_URL = "https://raw.githubusercontent.com/yagiz-demir1/vela/kayit/haber-konu/"
STATE = "durum.json.gz"
STALE_HOURS = 12
_EMPTY = gzip.compress(b"[]", mtime=0)


def _fetch(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "Vela"})
    with urllib.request.urlopen(request, timeout=20) as response:  # noqa: S310 (sabit https adresi)
        return response.read()


def read(name: str, *, folder: str | Path | None = None, fetch: Callable[[str], bytes] = _fetch) -> list[dict]:
    """`name`: `news_pack.name` ya da `area_name`. Paketi olup dosyası olmayan sembolde boş liste."""
    folder = Path(folder or default_dir().parent / "haber-konu")
    _file(folder / STATE, STATE, fetch, required=True)
    return _file(folder / name, name, fetch)


def _file(path: Path, name: str, fetch: Callable[[str], bytes], required: bool = False) -> list[dict]:
    if path.is_file() and time.time() - path.stat().st_mtime < STALE_HOURS * 3600:
        return _rows(path.read_bytes())
    try:
        body = fetch(BASE_URL + name)
        rows = _rows(body)
    except (OSError, ValueError, EOFError, zlib.error) as error:
        if path.is_file():
            return _rows(path.read_bytes())
        if required or not (isinstance(error, urllib.error.HTTPError) and error.code == 404):
            raise OSError(f"Haber paketi alınamadı: {error}") from error
        body, rows = _EMPTY, []
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_with(path, lambda temp: Path(temp).write_bytes(body))
    return rows


def _rows(body: bytes) -> list[dict]:
    return json.loads(gzip.decompress(body))
