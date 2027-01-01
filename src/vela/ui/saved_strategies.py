"""Kayıtlı Python stratejileri (G-103): strateji panelinde yazılan kod dosya olarak saklanır.

Dosyalar `veri/stratejiler/<dosya>.py` (`VELA_STRATEJI_DIR` ile değişir; G-070 formül kartları da bu klasörde,
`.json` olarak). Kod kaydedilirken çalıştırılmaz: geçerliliği `check_code` (G-093) ile, adı `@strateji(...)`
dekoratöründen AST ile okunur. Dosya adı stratejinin adından üretilir ("Ortalama üstü" → `ortalama-ustu`).
G-771: Strateji fikirlerinden kaydedilen adayın keşif listesi kodun başındaki yorum satırında saklanır
(`# Keşif listesi: <liste> | <A, B, …>`; sayfada `js/research-saved.js` yazar); çapraz test o sembolleri sayıma katmaz.
Endeks listesinde ikinci satır (`# Keşifteki eski üyeler: <A, B, …>`, G-1032) da sayılmaz ama takibe girmez. Kayıtta yeni
ad verilirse dekoratördeki ad değişir. Günlük olmayan strateji mumunu da baştaki bir yorum satırında taşır (`# Mum: 1w`,
G-1770, `research/bars.bar_of`).
"""

import ast
import os
import re
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from vela.engine.layers import FUTURES, OPTION, SPOT
from vela.research.bars import bar_of
from vela.strategies.sandbox import check_code
from vela.data.atomic import atomic_write_text
from vela.data.deletions import update_deleted
from vela.ui import alarms, code_files
from vela.ui.code_files import FILE_NAME as _FILE, MAX_CODE

LAYER_CALLS = {SPOT, FUTURES, OPTION}  # katman kuran işlevler, stratejide yazıldığı adla
ORDER_CALLS = {"emir"}  # gün içi emir (G-1410)
DEFAULT_DIR = Path("veri") / "stratejiler"
LOCK = threading.Lock()  # kaydetme, silme ve eşitleme sırayla
_DISCOVERY = re.compile(r"# Keşif listesi: (?P<name>.+?) \| (?P<symbols>[^\n]+)")  # sadece ilk satır (`re.match`)
_FORMER = re.compile(r"# Keşif listesi: [^\n]+\n# Keşifteki eski üyeler: (?P<symbols>[^\n]+)")
_TURKISH = str.maketrans({"ç": "c", "ğ": "g", "ı": "i", "ö": "o", "ş": "s", "ü": "u",
                          "Ç": "c", "Ğ": "g", "İ": "i", "I": "i", "Ö": "o", "Ş": "s", "Ü": "u",
                          "â": "a", "î": "i", "û": "u"})


def _folder() -> Path:
    return Path(os.environ.get("VELA_STRATEJI_DIR") or DEFAULT_DIR)


def slugify(name: str) -> str:
    """Stratejinin adından dosya adı: küçük harf, Türkçe harfler sadeleşir, harf ve rakam dışı tire olur."""
    text = name.translate(_TURKISH).lower()
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")[:64].strip("-")


def decorator_calls(code: str, name: str) -> list[ast.Call]:
    """Koddaki fonksiyonların `@name(...)` biçimindeki dekoratörleri (kod çalıştırılmaz). Sözdizimi hatası → ValueError."""
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        raise ValueError(f"Sözdizimi hatası: satır {exc.lineno}") from None
    return [decorator for node in ast.walk(tree) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            for decorator in node.decorator_list
            if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Name) and decorator.func.id == name]


def strategy_name(code: str) -> str:
    """`@strateji(ad="...")` ya da `@strateji("...")` dekoratöründeki ad (kod çalıştırılmaz). Yoksa ValueError."""
    for decorator in decorator_calls(code, "strateji"):
        values = [kw.value for kw in decorator.keywords if kw.arg == "ad"] + decorator.args[:1]
        for value in values:
            if isinstance(value, ast.Constant) and isinstance(value.value, str) and value.value.strip():
                return value.value.strip()
        raise ValueError('@strateji dekoratöründe ad metin olarak yazılmalı: @strateji(ad="Stratejinin adı")')
    raise ValueError('Kodda @strateji(ad="...") ile işaretli bir fonksiyon yok.')


def strategy_timing(code: str) -> str:
    """`@strateji(..., zaman="...")` değeri (G-970; kod çalıştırılmaz); yazılmamışsa "kapanis"."""
    for decorator in decorator_calls(code, "strateji"):
        for keyword in decorator.keywords:
            if keyword.arg == "zaman" and isinstance(keyword.value, ast.Constant):
                return str(keyword.value.value)
    return "kapanis"


def uses_layers(code: str) -> bool:
    """Kod katman kuruyor mu: `spot(...)`, `vadeli(...)` ya da `opsiyon(...)` çağrısı var mı (G-1220; kod çalıştırılmaz)?"""
    return _calls(code, LAYER_CALLS)


def uses_orders(code: str) -> bool:
    """Kod gün içi emir kuruyor mu: `emir(...)` çağrısı var mı (G-1412; kod çalıştırılmaz)?"""
    return _calls(code, ORDER_CALLS)


def _calls(code: str, names: set[str]) -> bool:
    """Kodda bu adlardan birinin çağrısı var mı? Aynı adla kendi işlevini tanımlayan kod sayılmaz."""
    nodes = list(ast.walk(ast.parse(code)))
    own = {node.name for node in nodes if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}
    return any(isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in names - own
               for node in nodes)


def discovery_of(code: str) -> tuple[str | None, list[str]]:
    """Koddaki keşif satırı: (liste adı, semboller); yoksa (None, [])."""
    match = _DISCOVERY.match(code)
    if not match:
        return None, []
    symbols = [symbol.strip() for symbol in match["symbols"].split(",") if symbol.strip()]
    return match["name"].strip(), symbols


def former_of(code: str) -> list[str]:
    """Keşifte denenen, endeksten çıkmış semboller (G-1032); satır yoksa []."""
    match = _FORMER.match(code)
    return [symbol.strip() for symbol in match["symbols"].split(",") if symbol.strip()] if match else []


def rename_strategy(code: str, name: str) -> str:
    """`@strateji` dekoratöründeki adı değiştirir; kodun geri kalanı aynı kalır. Boş ad ya da adsız kod → ValueError."""
    name = name.strip()
    if not name:
        raise ValueError("Strateji adı boş olamaz.")
    strategy_name(code)  # dekoratör ve metin ad var mı
    decorator = decorator_calls(code, "strateji")[0]
    # strategy_name ile aynı seçim: boş olmayan ilk metin ad
    value = next((v for v in [kw.value for kw in decorator.keywords if kw.arg == "ad"] + decorator.args[:1]
                  if isinstance(v, ast.Constant) and isinstance(v.value, str) and v.value.strip()), None)
    if value is None:
        raise ValueError('@strateji dekoratöründe ad metin olarak yazılmalı: @strateji(ad="Stratejinin adı")')
    lines = code.split("\n")
    line = lines[value.lineno - 1].encode("utf-8")  # sütunlar UTF-8 bayt olarak verilir
    if value.end_lineno != value.lineno:
        raise ValueError("Strateji adı tek satırda yazılmalı.")
    lines[value.lineno - 1] = (line[:value.col_offset] + repr(name).encode("utf-8")
                               + line[value.end_col_offset:]).decode("utf-8")
    return "\n".join(lines)


def _path(file: str) -> Path:
    """Dosya adını doğrular (klasör dışına çıkılamaz); geçersiz ya da olmayan dosya → KeyError."""
    if not isinstance(file, str) or not _FILE.match(file):
        raise KeyError(f"Geçersiz strateji dosyası: {file!r}")
    path = _folder() / f"{file}.py"
    if not path.is_file():
        raise KeyError(f"Kayıtlı strateji yok: {file}")
    return path


def save_strategy(code: str, overwrite: bool = False, name: str | None = None) -> dict:
    """Kodu adından türetilen dosyaya yazar; {"file", "name"} döndürür. `name` verilirse önce ad değişir (G-771).

    Hatalı kod (sözdizimi, izin verilmeyen içe aktarma ya da ad, adsız strateji, çok uzun) → ValueError.
    Aynı dosya varsa ve overwrite yoksa → FileExistsError.
    """
    if not isinstance(code, str) or len(code) > MAX_CODE:
        raise ValueError(f"Kod en fazla {MAX_CODE} karakter olabilir.")
    if name is not None:
        code = rename_strategy(code, name)
    check_code(code)
    name = strategy_name(code)
    file = slugify(name)
    if not _FILE.match(file):
        raise ValueError(f"Stratejinin adından dosya adı üretilemedi: {name!r} (harf ya da rakam içermeli)")
    folder = _folder()
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{file}.py"
    with LOCK:
        if path.exists() and not overwrite:
            raise FileExistsError(f"Bu adla kayıtlı bir strateji var: {name}")
        update_deleted("strateji", removed=[file])
        atomic_write_text(path, code, newline="")
    return {"file": file, "name": name}


def list_strategies() -> list[dict]:
    """Kayıtlı stratejiler (en yeni önce): {"file", "name", "updated_at", "discovery", "discovery_name", "timeframe"}. Adı okunamayan
    dosya adıyla listelenir; keşif satırı yoksa `discovery` boş."""
    folder = _folder()
    if not folder.is_dir():
        return []
    items = []
    for path in folder.glob("*.py"):
        if not _FILE.match(path.stem):
            continue
        try:
            code = path.read_text(encoding="utf-8")
        except OSError:
            code = ""
        try:
            name = strategy_name(code)
        except ValueError:
            name = path.stem
        discovery_name, discovery = discovery_of(code)
        modified = datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc)
        items.append({"file": path.stem, "name": name, "updated_at": modified.isoformat(),
                      "discovery": discovery, "discovery_name": discovery_name,
                      "discovery_former": former_of(code), "timeframe": bar_of(code)})
    return sorted(items, key=lambda item: item["updated_at"], reverse=True)


def load_strategy(file: str) -> dict:
    """{"file", "name", "code"} (keşif satırı varsa "discovery", "discovery_name" de); olmayan dosya → KeyError."""
    code = _path(file).read_text(encoding="utf-8")
    try:
        name = strategy_name(code)
    except ValueError:
        name = file
    item = {"file": file, "name": name, "code": code}
    discovery_name, discovery = discovery_of(code)
    if discovery:
        item.update(discovery=discovery, discovery_name=discovery_name, discovery_former=former_of(code))
    return item


def delete_strategy(file: str) -> None:
    """Dosyayı siler; geçersiz ya da olmayan dosya → KeyError."""
    with LOCK:
        path = _path(file)
        update_deleted("strateji", added=[file])  # önce: silme yarıda kalırsa dosya durur, işaret sonraki eşitlemede kalkar
        path.unlink()


# --- Hesapla eşitleme (G-982): çağıran LOCK'u tutar. Gelen kod kullanıcı eklemeden bu klasöre yazılmaz. ---
# Eski formül kartları (.json) eşitlenmez.


def read_synced() -> dict[str, Any] | None:
    return code_files.read_folder(_folder())


def store_synced(records: dict[str, Any]) -> None:
    folder = _folder()
    if arrived := records.keys() - (code_files.read_folder(folder) or {}).keys():
        alarms.strategies_arrived(arrived)  # önce: alarm dosyası kilitliyse strateji de yazılmaz, onay beklemeye devam eder
    code_files.write_folder(folder, records)


def check_synced(file: str, value: Any) -> dict[str, Any]:
    """Buluttan gelen strateji (`{"kod": …}`); izin verilmeyen ya da adsız kod → ValueError."""
    return code_files.check_record(file, value, strategy_name)
