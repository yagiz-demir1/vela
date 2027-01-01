"""Kullanıcının sildiği kayıtların listesi (G-940): `veri/silinenler.json`, `{tür: [anahtar, …]}`.

Neden: eşitleme, bir kaydın dosyada olmamasından silindiğini çıkaramaz. Dosya kaybolduysa ya da bozulup yeniden
oluştuysa öbür kayıtlar da yoktur; silinmiş sayılsalar buluttan ve diğer bilgisayarlardan da silinirlerdi. Bu yüzden
silen kod burada açıkça bildirir.
"""

import json
import os
import threading
from pathlib import Path

from vela.data.atomic import atomic_write_text
from vela.data.user_file import TRIES, FileBusy, read_to_change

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
    added = set(added)
    with _LOCK:
        try:
            data = read_to_change(_path(), TRIES if added else 1) or {}
        except FileBusy:
            if added:
                raise
            return  # sadece işaret kaldırılıyordu: kalan işaret zararsız, sonraki eşitleme temizler
        old = {key for key in data[kind] if isinstance(key, str)} if isinstance(data.get(kind), list) else set()
        new = (old | added) - set(removed)
        if new != old:
            atomic_write_text(_path(), json.dumps({**data, kind: sorted(new)}, ensure_ascii=False))
