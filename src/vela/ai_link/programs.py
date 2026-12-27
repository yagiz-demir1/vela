"""Yapay zekâ programlarını bulma ve bağlama (G-1780): bağlantı kaydı programın kendi ayar dosyasına yazılır.

Kullanıcı komut kopyalamaz. Dosyada yalnız `velmast` kaydı değişir; okunamayan ya da beklenmeyen biçimli dosyaya
dokunulmaz (`FileProblem`), kullanıcı kurulum metnini elle ekler. Yazılan biçimler programların kendi "mcp add"
komutlarının yazdığıdır.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import time
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from vela.data.atomic import BUSY_WAITS, atomic_write_text

NAME = "velmast"
CONNECTION = ("type", "url", "httpUrl", "headers", "http_headers", "command", "args", "env", "bearer_token_env_var")  # yeniden bağlanınca değişen alanlar


class FileProblem(Exception):
    """Programın ayar dosyası güvenle değiştirilemiyor; mesaj kullanıcıya gösterilir."""


def _home() -> Path:
    return Path(os.environ.get("VELA_YAPAY_ZEKA_EV") or Path.home())


def _folder(variable: str, name: str) -> Path:
    """Programın klasörü; kullanıcı ortam değişkeniyle taşıdıysa oradaki."""
    return Path(os.environ.get(variable) or _home() / name)


def _claude_file() -> Path:
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or _home()) / ".claude.json"


def _gemini_file() -> Path:
    return _home() / ".gemini" / "settings.json"


@dataclass(frozen=True)
class Program:
    file: Callable[[], Path]
    installed: Callable[[], bool]
    entry: Callable[[str, dict], dict]  # (adres, başlıklar) → dosyaya yazılan kayıt


def _typed(url: str, headers: dict) -> dict:
    return {"type": "http", "url": url, "headers": headers}


PROGRAMS = {
    "Claude Code": Program(_claude_file, lambda: _claude_file().exists() or _folder("CLAUDE_CONFIG_DIR", ".claude").is_dir(), _typed),
    # `.gemini` klasörünü başka programlar da kullanır: klasörün varlığı yetmez
    "Gemini CLI": Program(_gemini_file, lambda: _gemini_file().exists() or (_gemini_file().parent.is_dir() and shutil.which("gemini") is not None), _typed),
    "Codex": Program(lambda: _folder("CODEX_HOME", ".codex") / "config.toml", lambda: _folder("CODEX_HOME", ".codex").is_dir(),
                     lambda url, headers: {"url": url, "http_headers": headers}),
    "Cursor": Program(lambda: _home() / ".cursor" / "mcp.json", lambda: (_home() / ".cursor").is_dir(),
                      lambda url, headers: {"url": url, "headers": headers}),
}


def _problem(path: Path) -> FileProblem:
    return FileProblem(f"{path} dosyası değiştirilemedi. Aşağıdaki metni elle ekle.")


def _read(path: Path) -> tuple[str, dict]:
    """Dosyanın metni ve içeriği; dosya yoksa ya da boşsa ("", {})."""
    try:
        text = path.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        return "", {}
    except (OSError, ValueError) as error:
        raise _problem(path) from error
    if not text.strip():
        return "", {}
    try:
        data = tomllib.loads(text) if path.suffix == ".toml" else json.loads(text)
    except ValueError as error:  # bozuk ya da yorumlu dosya
        raise _problem(path) from error
    if not isinstance(data, dict) or not isinstance(data.get(_section(path), {}), dict):
        raise _problem(path)
    return text, data


def _section(path: Path) -> str:
    return "mcp_servers" if path.suffix == ".toml" else "mcpServers"


def _is_ours(line: str, table: str = "") -> bool:
    """Satır `[mcp_servers.velmast]` ya da alt tablosunun başlığı mı? `table`: yalnız o alt tablo."""
    return re.match(rf"\s*\[\s*mcp_servers\s*\.\s*{NAME}\s*" + (rf"\.\s*{table}\s*\]" if table else r"[.\]]"), line) is not None


def _without_tables(text: str, unwanted: Callable[[str], bool]) -> str:
    """TOML metninden başlığı `unwanted` olan tabloları çıkarır. Öteki satırlar aynen kalır; çıkan tablonun sonundaki
    yorumlar bir sonraki tabloya ait sayılır ve kalır."""
    kept, tail, inside = [], [], False
    for line in text.splitlines(keepends=True):
        if re.match(r"\s*\[", line):
            if inside:
                kept += tail
            tail, inside = [], unwanted(line)
        if not inside:
            kept.append(line)
        elif not line.strip() or line.lstrip().startswith("#"):
            tail.append(line)
        else:
            tail = []
    return "".join(kept + tail)


def _toml(text: str, entry: dict | None) -> str:
    """Yeni metin. Kayıt zaten varsa yalnız bağlantı satırları değişir; kullanıcının eklediği alanlar kalır."""
    if entry is None:
        return _without_tables(text, _is_ours)
    pairs = ", ".join(f"{json.dumps(key)} = {json.dumps(value)}" for key, value in entry["http_headers"].items())
    lines = f"url = {json.dumps(entry['url'])}\nhttp_headers = {{ {pairs} }}\n"
    header = f"[mcp_servers.{NAME}]"
    text = _without_tables(text, lambda line: _is_ours(line, "http_headers"))
    out, inside, found = [], False, False
    for line in text.splitlines(keepends=True):
        if re.match(r"\s*\[", line):
            inside = re.match(rf"\s*\[\s*mcp_servers\s*\.\s*{NAME}\s*\]", line) is not None
            if inside:
                found = True
                out.append(f"{header}\n{lines}")
                continue
        if not (inside and re.match(rf"\s*({'|'.join(CONNECTION)})\s*=", line)):
            out.append(line)
    if found:
        return "".join(out)
    return f"{text.rstrip()}\n\n{header}\n{lines}" if text.strip() else f"{header}\n{lines}"


def _merged(old: object, entry: dict) -> dict:
    """Eski kaydın bağlantıyla ilgisiz alanları (ör. araç sınırı) ve başlıkları kalır."""
    if not isinstance(old, dict):
        return entry
    field = "http_headers" if "http_headers" in entry else "headers"
    headers = old.get(field) if isinstance(old.get(field), dict) else {}
    return {**{key: value for key, value in old.items() if key not in CONNECTION}, **entry, field: {**headers, **entry[field]}}


def _new_text(path: Path, entry: dict | None) -> str | None:
    """Dosyanın yeni metni; değişiklik gerekmiyorsa None. Sonucun yalnız `velmast` kaydında farklı olduğu denetlenir."""
    text, data = _read(path)
    section = _section(path)
    old = data.get(section, {})
    if entry is None and NAME not in old:
        return None
    servers = {key: value for key, value in old.items() if key != NAME}
    if entry is not None:
        entry = servers[NAME] = _merged(old.get(NAME), entry)
    wanted = {**data, section: servers}
    if path.suffix != ".toml":
        new = json.dumps(wanted, indent=2, ensure_ascii=False) + "\n"
        try:
            new.encode()
        except UnicodeEncodeError:  # yarım emoji ("\\ud83d"): kaçışlı yazılır
            new = json.dumps(wanted, indent=2) + "\n"
        return new
    new = _toml(text, entry)
    try:
        result = tomllib.loads(new)
    except ValueError as error:
        raise _problem(path) from error
    if {section: {}, **result} != wanted:
        raise _problem(path)
    return new


def _change(name: str, entry: dict | None) -> None:
    """`velmast` kaydını yazar (`entry`) ya da siler (None). Dosyayı o an program tutuyorsa her denemede yeniden okunur:
    programın arada kaydettiği ayar eski metinle ezilmez."""
    path = PROGRAMS[name].file()
    for wait in (*BUSY_WAITS, None):
        new = _new_text(path, entry)
        if new is None:
            return
        try:
            atomic_write_text(path.resolve(), new, replace=os.replace)  # resolve: bağlantı (symlink) olan dosya bağlantı kalır
            return
        except OSError as error:
            if wait is None or not isinstance(error, PermissionError):
                raise _problem(path) from error
        time.sleep(wait)


def connect(name: str, url: str, key: str) -> None:
    program = PROGRAMS[name]
    if not program.installed():
        raise FileProblem("Bu program bu bilgisayarda bulunamadı.")
    _change(name, program.entry(url, {"Authorization": f"Bearer {key}"}))


def disconnect(name: str) -> None:
    try:
        _change(name, None)
    except FileProblem as error:
        raise FileProblem(f"{PROGRAMS[name].file()} dosyası değiştirilemedi. İçindeki velmast kaydını elle sil.") from error


def _holds(path: Path, key: str | None) -> bool:
    """Bizim okuyamadığımız dosyada (ör. yorumlu JSON) bugünkü anahtar yazıyor mu? Programın kendisi onu okuyabilir."""
    try:
        return key is not None and key in path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False


def _state(program: Program, url: str, key: str | None) -> str:
    if not program.installed():
        return "yok"
    path = program.file()
    try:
        entry = _read(path)[1].get(_section(path), {}).get(NAME)
    except FileProblem:
        return "bagli" if _holds(path, key) else "var"  # bağlamayı deneyince nedeni söylenir
    if entry is None or key is None:
        return "var"
    if not isinstance(entry, dict):
        return "eski"
    headers = entry.get("http_headers") or entry.get("headers")
    same = (entry.get("url") or entry.get("httpUrl")) == url and isinstance(headers, dict) and headers.get("Authorization") == f"Bearer {key}"
    return "bagli" if same else "eski"


def states(url: str, key: str | None) -> list[dict]:
    """Her programın durumu: "yok" (kurulu değil), "var", "bagli", "eski" (kaydın adresi ya da anahtarı artık geçmiyor)."""
    return [{"ad": name, "durum": _state(program, url, key)} for name, program in PROGRAMS.items()]
