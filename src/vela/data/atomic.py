"""Atomik metin kaydı: önce geçici dosyaya yazılır, sonra asıl dosyanın yerine konur (yarım dosya kalmaz).

Program kapanırken ya da disk dolunca yarım yazılmış bir liste, alarm ya da günlük dosyası kalmasın diye
kullanıcının verisini yazan her yer bunu kullanır (08.12: aynı on satır dokuz modülde ayrı ayrı duruyordu).
"""

from __future__ import annotations

import os
import stat
import tempfile
import time
from pathlib import Path

from vela.data.turn import out_of_turn

# Windows'ta hedef dosyayı başka bir program (virüs tarayıcı, yedekleme, klasörü okuyan başka bir süreç) açık tutarken
# yerine yazılamaz: "dosya kullanımda" (32, 33) ya da "erişim engellendi" (5). Tutma çoğunlukla çok kısadır.
BUSY_WAITS = (0.05, 0.1, 0.2, 0.4, 0.8)  # saniye; toplam 1,55
BUSY_WINERRORS = (32, 33)
ACCESS_DENIED = 5  # hedef başka programda açıkken de gelir, salt okunurken de


def _held_elsewhere(error: PermissionError, path: str | os.PathLike) -> bool:
    """Hata, hedefi başka bir programın tutmasından mı? "Erişim engellendi" yalnız hedef varsa ve salt okunur değilse
    öyle sayılır: salt okunur ya da olmayan hedefte beklemek çözmez (geçici dosya aynı klasöre yazılabildi)."""
    code = getattr(error, "winerror", None)
    if code in BUSY_WINERRORS:
        return True
    if code != ACCESS_DENIED:
        return False
    try:
        return bool(os.stat(path).st_mode & stat.S_IWRITE)
    except OSError:
        return False


def replace_patiently(temp: str | os.PathLike, path: str | os.PathLike) -> None:
    """`os.replace(temp, path)`; hedef dosya Windows'ta başka bir programca tutuluyorsa kısa aralıklarla yeniden dener
    (G-1081: 23.12.2026'da "Şimdi güncelle" 27 sembolde bu yüzden hata verdi). Süre dolunca hata aynen yükselir. Başka
    hatalar (gerçek izin sorunu, öteki işletim sistemleri) beklenmez. Toplu işte beklerken hesap sırası bırakılır
    (`data/turn.py`): tutulan tek dosya öbür işçileri durdurmaz."""
    for wait in (*BUSY_WAITS, None):
        try:
            os.replace(temp, path)
            return
        except PermissionError as error:
            if wait is None or not _held_elsewhere(error, path):
                raise
            with out_of_turn():
                time.sleep(wait)


def atomic_write_text(path: str | os.PathLike, text: str, *, newline: str | None = None, replace=replace_patiently) -> None:
    """`text`'i `path`'e UTF-8 olarak yazar; klasör yoksa oluşturur.

    Geçici dosya aynı klasörde açılır (ad değiştirme aynı diskte atomiktir). Hata olursa geçici dosya silinir ve
    eski dosya olduğu gibi kalır. newline: `open`'daki gibi (None: işletim sisteminin satır sonu; "": olduğu gibi).
    replace: başka programın da yazdığı dosyada `os.replace` verilir; beklerken eskiyen metin yazılmaz, çağıran yeniden okur.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline=newline) as handle:
            handle.write(text)
        replace(temp, path)
    except BaseException:
        Path(temp).unlink(missing_ok=True)
        raise


def atomic_write_with(path: str | os.PathLike, write) -> None:
    """`write(geçici_yol)` dosyayı yazar (ör. Parquet), sonra asıl dosyanın yerine konur; hata olursa eski dosya kalır.

    Metin olmayan dosyalar için (08.12: gece veri hazırlamanın fiyat dosyası, `data/nightly.py`).
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    os.close(fd)
    try:
        write(Path(temp))
        replace_patiently(temp, path)
    except BaseException:
        Path(temp).unlink(missing_ok=True)
        raise
