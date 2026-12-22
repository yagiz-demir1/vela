"""Kullanıcının sildiği kayıtların listesi (G-923): `veri/silinenler.json`, `{tür: [anahtar, …]}`.

Neden: eşitleme, bir kaydın dosyada olmamasından silindiğini çıkaramaz. Dosya kaybolduysa ya da bozulup yeniden
oluştuysa öbür kayıtlar da yoktur; silinmiş sayılsalar buluttan ve diğer bilgisayarlardan da silinirlerdi. Bu yüzden
silen kod burada açıkça bildirir.
"""

import json
import os
import threading
from pathlib import Path

from vela.data.atomic import atomic_write_text

DEFAULT_PATH = Path("veri") / "silinenler.json"
_LOCK = threading.Lock()


def _path() -> Path:
    return Path(os.environ.get("VELA_SILINENLER_DOSYASI") or DEFAULT_PATH)


def deleted_keys(kind: str) -> set[str]:
    try:
        return set(json.loads(_path().read_text(encoding="utf-8")).get(kind, []))
    except (OSError, ValueError, AttributeError, TypeError):
        return set()  # okunamıyorsa hiçbir kayıt silinmiş sayılmaz


def update_deleted(kind: str, *, added=(), removed=()) -> None:
    """`added`: silinen kayıtlar; `removed`: yeniden oluşturulan ya da silmesi buluta ulaşan kayıtlar."""
    with _LOCK:
        old = deleted_keys(kind)
        new = (old | set(added)) - set(removed)
        if new == old:
            return
        try:
            data = json.loads(_path().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        data = data if isinstance(data, dict) else {}
        atomic_write_text(_path(), json.dumps({**data, kind: sorted(new)}, ensure_ascii=False))
