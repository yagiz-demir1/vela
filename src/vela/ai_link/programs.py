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
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from vela.data.atomic import atomic_write_text

NAME = "velmast"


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


def _without_block(text: str) -> str:
    """TOML metninden `[mcp_servers.velmast]` ve alt tabloları çıkar; öteki satırlar ve yorumlar aynen kalır."""
    kept, inside = [], False
    for line in text.splitlines(keepends=True):
        if re.match(r"\s*\[", line):
            inside = re.match(rf"\s*\[\s*mcp_servers\s*\.\s*{NAME}\s*[.\]]", line) is not None
        if not inside:
            kept.append(line)
    return "".join(kept)


def _change(name: str, entry: dict | None) -> None:
    """`velmast` kaydını yazar (`entry`) ya da siler (None); sonucun yalnız bu kayıtta farklı olduğu yazmadan önce denetlenir."""
    path = PROGRAMS[name].file()
    text, data = _read(path)
    section = _section(path)
    if entry is None and NAME not in data.get(section, {}):
        return
    wanted = dict(data)
    servers = {key: value for key, value in data.get(section, {}).items() if key != NAME}
    if entry is not None:
        servers[NAME] = entry
    wanted[section] = servers
    if path.suffix == ".toml":
        new = _without_block(text)
        if entry is not None:
            pairs = ", ".join(f"{json.dumps(key)} = {json.dumps(value)}" for key, value in entry["http_headers"].items())
            block = f"[{section}.{NAME}]\nurl = {json.dumps(entry['url'])}\nhttp_headers = {{ {pairs} }}\n"
            new = f"{new.rstrip()}\n\n{block}" if new.strip() else block
        try:
            result = tomllib.loads(new)
        except ValueError as error:
            raise _problem(path) from error
        if {section: {}, **result} != wanted:
            raise _problem(path)
    else:
        new = json.dumps(wanted, indent=2, ensure_ascii=False) + "\n"
    try:
        atomic_write_text(path.resolve(), new)  # resolve: bağlantı (symlink) olan dosya bağlantı kalır
    except OSError as error:
        raise _problem(path) from error


def connect(name: str, url: str, key: str) -> None:
    program = PROGRAMS[name]
    if not program.installed():
        raise FileProblem("Bu program bu bilgisayarda bulunamadı.")
    _change(name, program.entry(url, {"Authorization": f"Bearer {key}"}))


def disconnect(name: str) -> None:
    _change(name, None)


def _state(program: Program, url: str, key: str | None) -> str:
    if not program.installed():
        return "yok"
    path = program.file()
    try:
        entry = _read(path)[1].get(_section(path), {}).get(NAME)
    except FileProblem:
        return "var"  # bağlamayı deneyince nedeni söylenir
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
