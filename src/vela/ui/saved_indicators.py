"""Kayıtlı kendi göstergeleri (06.12): gösterge editöründe yazılan Python kodu dosya olarak saklanır.

Dosyalar `veri/gostergeler/<dosya>.py` (`VELA_GOSTERGE_DIR` ile değişir; depo herkese açık olduğu için
.gitignore'da). Kod kaydedilirken çalıştırılmaz: geçerliliği `check_code` (G-093) ile, adı, paneli, parametreleri
ve seviyeleri `@gosterge(...)` dekoratöründen AST ile okunur (sadece sabit değerler). Dosya adı göstergenin
adından üretilir ("Yumuşak RSI" → `yumusak-rsi`; stratejilerdeki `slugify`).
"""

import ast
import os
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from vela.strategies.sandbox import check_code
from vela.ui import code_files
from vela.ui.code_files import FILE_NAME as _FILE, MAX_CODE
from vela.ui.saved_strategies import decorator_calls, slugify
from vela.data.atomic import atomic_write_text
from vela.data.deletions import update_deleted

DEFAULT_DIR = Path("veri") / "gostergeler"
PREFIX = "ozel:"  # grafikteki gösterge adı: "ozel:<dosya>" (yerleşik göstergelerle karışmaz)
LOCK = threading.Lock()  # kaydetme, silme ve eşitleme sırayla


def _folder() -> Path:
    return Path(os.environ.get("VELA_GOSTERGE_DIR") or DEFAULT_DIR)


def read_header(code: str) -> dict[str, Any]:
    """`@gosterge(...)` dekoratöründeki sabitler (kod çalıştırılmaz): {"name", "panel", "params", "levels"}.

    Ad yoksa, değerler sabit değilse ya da biçim yanlışsa ValueError.
    """
    for decorator in decorator_calls(code, "gosterge"):
        values: dict[str, Any] = {}
        names = ["ad", "parametreler", "panel", "seviyeler"]
        for key, value in [*zip(names, decorator.args), *((kw.arg, kw.value) for kw in decorator.keywords)]:
            try:
                values[key] = ast.literal_eval(value)
            except ValueError:
                raise ValueError(f"@gosterge içindeki {key} sabit bir değer olmalı.") from None
        name = values.get("ad")
        if not isinstance(name, str) or not name.strip():
            raise ValueError('@gosterge dekoratöründe ad metin olarak yazılmalı: @gosterge(ad="Göstergenin adı")')
        panel = values.get("panel", "alt")
        if panel not in ("alt", "fiyat"):
            raise ValueError(f"Geçersiz panel: {panel} ('alt' veya 'fiyat' olmalı)")
        params = values.get("parametreler") or {}
        if not isinstance(params, dict) or any(
                not isinstance(v, (int, float)) or isinstance(v, bool) for v in params.values()):
            raise ValueError("parametreler {'ad': sayı} biçiminde olmalı.")
        levels = values.get("seviyeler") or []
        if not isinstance(levels, (list, tuple)) or any(
                not isinstance(v, (int, float)) or isinstance(v, bool) for v in levels):
            raise ValueError("seviyeler sayı listesi olmalı.")
        return {"name": name.strip(), "panel": panel, "params": params, "levels": [float(v) for v in levels]}
    raise ValueError('Kodda @gosterge(ad="...") ile işaretli bir fonksiyon yok.')


def param_specs(params: dict[str, Any]) -> dict[str, dict]:
    """Ayar penceresi için sınırlar (`CustomIndicator.param_specs` ile aynı kural, kod çalıştırılmadan)."""
    specs = {}
    for name, value in params.items():
        if isinstance(value, int):
            specs[name] = {"type": "int", "default": value, "min": value - 100, "max": value + 100, "step": 1}
        else:
            value = float(value)
            specs[name] = {"type": "float", "default": value, "min": value - 10.0, "max": value + 10.0, "step": 0.1}
    return specs


def _path(file: str) -> Path:
    if not isinstance(file, str) or not _FILE.match(file):
        raise KeyError(f"Geçersiz gösterge dosyası: {file!r}")
    path = _folder() / f"{file}.py"
    if not path.is_file():
        raise KeyError(f"Kayıtlı gösterge yok: {file}")
    return path


def save_indicator(code: str, overwrite: bool = False) -> dict:
    """Kodu adından türetilen dosyaya yazar; {"file", "name"}. Hatalı kod → ValueError; aynı ad → FileExistsError."""
    if not isinstance(code, str) or len(code) > MAX_CODE:
        raise ValueError(f"Kod en fazla {MAX_CODE} karakter olabilir.")
    check_code(code)
    name = read_header(code)["name"]
    file = slugify(name)
    if not _FILE.match(file):
        raise ValueError(f"Göstergenin adından dosya adı üretilemedi: {name!r} (harf ya da rakam içermeli)")
    folder = _folder()
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{file}.py"
    with LOCK:
        if path.exists() and not overwrite:
            raise FileExistsError(f"Bu adla kayıtlı bir gösterge var: {name}")
        update_deleted("gosterge", removed=[file])
        atomic_write_text(path, code, newline="")
    return {"file": file, "name": name}


def list_indicators() -> list[dict]:
    """Kayıtlı göstergeler (ada göre): {"file", "name", "panel", "params", "levels", "updated_at"}.
    Başlığı okunamayan dosya atlanır."""
    folder = _folder()
    if not folder.is_dir():
        return []
    items = []
    for path in folder.glob("*.py"):
        if not _FILE.match(path.stem):
            continue
        try:
            header = read_header(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        modified = datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc)
        items.append({"file": path.stem, **header, "updated_at": modified.isoformat()})
    return sorted(items, key=lambda item: item["name"].lower())


def load_indicator(file: str) -> dict:
    """{"file", "name", "code", ...başlık}; geçersiz ya da olmayan dosya → KeyError, bozuk başlık → ValueError."""
    code = _path(file).read_text(encoding="utf-8")
    return {"file": file, "code": code, **read_header(code)}


def delete_indicator(file: str) -> None:
    with LOCK:
        path = _path(file)
        update_deleted("gosterge", added=[file])  # önce: silme yarıda kalırsa dosya durur, işaret sonraki eşitlemede kalkar
        path.unlink()


# --- Hesapla eşitleme (G-982): çağıran LOCK'u tutar. Gelen kod kullanıcı eklemeden bu klasöre yazılmaz. ---


def read_synced() -> dict[str, Any] | None:
    return code_files.read_folder(_folder())


def store_synced(records: dict[str, Any]) -> None:
    code_files.write_folder(_folder(), records)


def check_synced(file: str, value: Any) -> dict[str, Any]:
    """Buluttan gelen gösterge (`{"kod": …}`); izin verilmeyen kod ya da okunamayan başlık → ValueError."""
    code = code_files.check_record(file, value)
    try:
        check_code(code)
        read_header(code)
    except (RecursionError, MemoryError, OverflowError) as exc:  # aşırı iç içe kod: bütün eşitlemeyi durdurmasın
        raise ValueError(f"Kod okunamadı: {file}") from exc
    return value
