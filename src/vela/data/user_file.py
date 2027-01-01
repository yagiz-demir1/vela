"""Kullanıcının JSON dosyalarını (alarm, izleme listesi, çizim, silinenler) okur (G-1063).

Okunamayan dosya boş sayılıp üzerine yazılırsa bütün kayıtlar gider. Bu yüzden iki okuma vardır:
- `read_to_show`: ekran için; okunamazsa None (sayfa boş gösterir, dosyaya dokunulmaz).
- `read_to_change`: üzerine yazmadan önce; dosya başka programca kilitliyse (Windows'ta virüs tarayıcısı, OneDrive)
  `FileBusy`, yani kayıt reddedilir; içeriği bozuksa kopyası yanında saklanır, sonra boştan devam edilir.
"""

from __future__ import annotations

import json
import time
from datetime import datetime
from pathlib import Path

TRIES, WAIT = 4, 0.1  # kilit çoğunlukla bir saniyeden kısa sürer


class FileBusy(OSError):
    """Dosya şu an okunamıyor; üzerine yazılmadı."""


def _read_bytes(path: Path, tries: int = TRIES) -> bytes | None:
    """Dosyanın içeriği; dosya yoksa None. Okunamıyorsa birkaç kez denenir, sonra `FileBusy`."""
    for attempt in range(tries):
        try:
            return path.read_bytes()
        except FileNotFoundError:
            return None
        except OSError as error:
            if attempt == tries - 1:
                raise FileBusy(f"{path.name} şu an okunamıyor (başka bir program kullanıyor olabilir). "
                               "Değişiklik kaydedilmedi; biraz sonra yeniden dene.") from error
            time.sleep(WAIT)
    return None


def _parse(content: bytes | None) -> dict | None:
    if content is None:
        return None
    try:
        data = json.loads(content.decode("utf-8"))
    except ValueError:  # JSON hatası ve UTF-8 olmayan içerik
        return None
    return data if isinstance(data, dict) else None


def read_to_show(path: Path) -> dict | None:
    """Kayıtlar; dosya yoksa, okunamıyorsa ya da bozuksa None."""
    try:
        return _parse(_read_bytes(path))
    except FileBusy:
        return None


def read_to_change(path: Path, tries: int = TRIES) -> dict | None:
    """Kayıtlar; dosya yoksa ya da bozuksa None (bozuk dosyanın kopyası `ad.bozuk-<zaman>.json` olur).
    Okunamıyorsa `FileBusy`."""
    content = _read_bytes(path, tries)
    data = _parse(content)
    if data is None and content:
        _keep_copy(path, content)
    return data


def _keep_copy(path: Path, content: bytes) -> None:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    try:
        # Okuyan iş vazgeçip dosyayı bozuk bırakabilir: aynı içerik ikinci kez kopyalanmaz
        if any(copy.read_bytes() == content for copy in path.parent.glob(f"{path.stem}.bozuk-*{path.suffix}")):
            return
        path.with_name(f"{path.stem}.bozuk-{stamp}{path.suffix}").write_bytes(content)
    except OSError as error:
        raise FileBusy(f"{path.name} bozuk ve yedeklenemedi. Değişiklik kaydedilmedi.") from error
