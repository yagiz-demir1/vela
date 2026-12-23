"""Kod dosyası klasörleri (G-982): bir klasördeki `<ad>.py` dosyaları eşitlemeye `{ad: {"kod": metin}}` olarak açılır."""

import re
from pathlib import Path
from typing import Any, Callable

from vela.data.atomic import atomic_write_text
from vela.strategies.sandbox import check_code

MAX_CODE = 50_000
FILE_NAME = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}\Z")  # \Z: sondaki satır sonu da kabul edilmez


def read_folder(folder: Path) -> dict[str, Any] | None:
    """Klasördeki kodlar; klasör yoksa None. Kilitli dosya varsa ValueError (silinmiş sanılmasın).
    UTF-8 olmayan dosyayı program da açamaz: atlanır, öbürlerinin eşitlenmesini durdurmaz."""
    if not folder.is_dir():
        return None
    records = {}
    for path in sorted(folder.glob("*.py")):
        if not FILE_NAME.match(path.stem):
            continue
        try:
            records[path.stem] = {"kod": path.read_text(encoding="utf-8")}
        except UnicodeDecodeError:
            continue
        except OSError as exc:
            raise ValueError(f"Dosya okunamadı: {path.name}") from exc
    return records


def write_folder(folder: Path, records: dict[str, Any]) -> None:
    """Klasörü `records` ile aynı yapar; değişmeyen dosyaya ve kod olmayan dosyalara dokunulmaz."""
    before = read_folder(folder) or {}
    for name, value in records.items():
        if before.get(name) != value:
            folder.mkdir(parents=True, exist_ok=True)
            path = folder / f"{name}.py"
            if name not in before and path.exists():  # okunamayan dosya: üzerine yazılmaz, yanında saklanır
                path.replace(path.with_suffix(".py.bozuk"))
            atomic_write_text(path, value["kod"], newline="")
    for name in before.keys() - records.keys():
        (folder / f"{name}.py").unlink(missing_ok=True)


def check_record(name: str, value: Any, read_header: Callable[[str], Any]) -> dict[str, Any]:
    """Buluttan gelen kayıt; biçimi yanlışsa, kod kum havuzunun kurallarına uymuyorsa ya da başlığı okunamıyorsa ValueError."""
    if not FILE_NAME.match(name) or not isinstance(value, dict) or value.keys() != {"kod"} or not isinstance(value["kod"], str):
        raise ValueError(f"Geçersiz kod kaydı: {name!r}")
    if len(value["kod"]) > MAX_CODE:
        raise ValueError(f"Kod en fazla {MAX_CODE} karakter olabilir.")
    try:
        check_code(value["kod"])
        read_header(value["kod"])
    except (RecursionError, MemoryError, OverflowError) as exc:  # aşırı iç içe kod: bütün eşitlemeyi durdurmasın
        raise ValueError(f"Kod okunamadı: {name}") from exc
    return value
