"""Hazır haber paketinin dosyalarını indirme (G-1939). Paketi `haber-paketi.yml` herkese açık `kayit/haber-konu` dalında tutar.

Program yalnız baktığı sembolün ve alanın dosyasını indirir (birkaç KB). İnen dosya `STALE_HOURS` saat yeniden sorulmaz; indirilemezse eldeki
okunur. Ulaşılamayan kaynak `PAUSE` saniye yeniden denenmez: her dosya ayrı ayrı beklenmesin. Paketin kendisine ulaşılamıyorsa ve elde dosya yoksa OSError: ekran "haber yok" değil, kaynağın kapalı olduğunu yazar.
Klasör: `<mum deposu>/haber-konu`.
"""

from __future__ import annotations

import gzip
import http.client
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
MOVES_URL, MOVES = BASE_URL.replace("haber-konu", "haber-kurum"), "alan-hareketi.json.gz"  # `causal.institution_moves`
STATE = "durum.json.gz"
STALE_HOURS = 12
PAUSE = 300
_EMPTY = gzip.compress(b"[]", mtime=0)
_down: dict[Path, float] = {}  # klasör → kaynağa son ulaşılamadığı an


def _fetch(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "Vela"})
    with urllib.request.urlopen(request, timeout=8) as response:  # noqa: S310 (sabit https adresi)
        return response.read()


def read_moves(*, folder: str | Path | None = None, fetch: Callable[[str], bytes] = _fetch) -> list[dict]:
    """Borsayı ya da sektörü oynattığını söyleyen kurum haberleri; `haber-kurum.yml` her gün yazar."""
    return read(MOVES, folder=folder or default_dir().parent / "haber-kurum", fetch=fetch, base=MOVES_URL)


def read(name: str, *, folder: str | Path | None = None, fetch: Callable[[str], bytes] = _fetch, base: str = BASE_URL) -> list[dict]:
    """`name`: `news_pack.name` ya da `area_name`. Paketi olup dosyası olmayan sembolde boş liste."""
    folder = Path(folder or default_dir().parent / "haber-konu")

    def ask(url: str) -> bytes:
        if time.monotonic() - _down.get(folder, -PAUSE) < PAUSE:
            raise OSError("az önce ulaşılamadı")
        try:
            return fetch(url)
        except (OSError, http.client.HTTPException) as error:
            if not _absent(error):
                _down[folder] = time.monotonic()
            raise

    _file(folder / STATE, base + STATE, ask, required=True)
    return _file(folder / name, base + name, ask)


def _absent(error: Exception) -> bool:
    return isinstance(error, urllib.error.HTTPError) and error.code == 404


def _file(path: Path, url: str, fetch: Callable[[str], bytes], required: bool = False) -> list[dict]:
    if path.is_file() and time.time() - path.stat().st_mtime < STALE_HOURS * 3600:
        return _rows(path.read_bytes())
    try:
        body = fetch(url)
        rows = _rows(body)
    except (OSError, http.client.HTTPException, ValueError, EOFError, zlib.error) as error:
        if path.is_file():
            return _rows(path.read_bytes())
        if required or not _absent(error):
            raise OSError(f"Haber paketi alınamadı: {error}") from error
        body, rows = _EMPTY, []
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_with(path, lambda temp: Path(temp).write_bytes(body))
    return rows


def _rows(body: bytes) -> list[dict]:
    return json.loads(gzip.decompress(body))
