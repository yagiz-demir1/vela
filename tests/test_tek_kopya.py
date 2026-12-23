"""G-1274: güncellemeden sonra bilgisayarda tek program kalır; eski kopyalar içeriğinden tanınır."""

import json
import struct
import zlib
from pathlib import Path

import pytest

from vela.web import masaustu_kopyalar as copies

PAGE = "vela\\web\\static\\index.html"  # Windows'ta paketlenen adlar ters bölülü
OLD, NOW, NEW = ("2026-12-11T09:00:00+00:00", "2026-12-23T09:00:00+00:00", "2026-12-24T09:00:00+00:00")


def program(path: Path, built_at=OLD, page=PAGE, version=True) -> Path:
    """PyInstaller'ın tek dosyalı exe'sinin sonu gibi: dosyalar, içerik listesi, imza."""
    note = {"tag": "v1", **({"built_at": built_at} if built_at else {})}
    files = {page: b"<html>", **({"surum.json": json.dumps(note).encode()} if version else {})}
    body, toc = b"", b""
    for name, data in files.items():
        packed, label = zlib.compress(data), name.encode() + b"\0"
        toc += struct.pack("!IIIIBc", 18 + len(label), len(body), len(packed), len(data), 1, b"x") + label
        body += packed
    length = len(body) + len(toc) + 88
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"MZ" + b"\0" * 500 + body + toc + struct.pack(
        "!8sIIII64s", b"MEI\014\013\012\013\016", length, len(body), len(toc), 312, b"python312.dll") + b"son" * 10)
    return path


@pytest.fixture(autouse=True)
def small_files(monkeypatch):
    monkeypatch.setattr(copies, "_SIZES", range(1, 10_000))


def test_program_is_recognised_by_its_content(tmp_path):
    assert copies.embedded_version(program(tmp_path / "herhangi-bir-ad.exe"))["built_at"] == OLD
    assert copies.embedded_version(program(tmp_path / "a.exe", page="baska\\sayfa.html")) is None  # başka PyInstaller programı
    assert copies.embedded_version(program(tmp_path / "b.exe", version=False)) is None
    fake = tmp_path / "Adiutorius.exe"  # adı aynı, içi başka
    fake.write_bytes(b"MZ baska program")
    assert copies.embedded_version(fake) is None
    broken = program(tmp_path / "c.exe")
    broken.write_bytes(broken.read_bytes()[:-60])  # yarım inmiş
    assert copies.embedded_version(broken) is None
    assert copies.embedded_version(tmp_path / "yok.exe") is None


def test_only_old_copies_leave_and_everything_else_stays(tmp_path):
    installed = program(tmp_path / "Programs" / "Adiutorius.exe", NOW)
    downloads, desktop = tmp_path / "Downloads", tmp_path / "Desktop"
    gone = [program(downloads / "Adiutorius (1).exe"), program(downloads / "Vela.exe", None),
            program(downloads / "Adiutorius-windows" / "Adiutorius.exe", NOW), program(desktop / "Adiutorius.exe")]
    kept = [program(downloads / "yeni.exe", NEW), program(downloads / "baska.exe", page="x"),
            program(downloads / "a" / "b" / "derin.exe"), program(tmp_path / "Belgeler" / "Adiutorius.exe")]
    (downloads / "notlar.txt").write_text("kalsın", encoding="utf-8")
    commands = []
    moved = copies.keep_only_installed(installed, NOW, commands.append, folders=[downloads, desktop, tmp_path / "yok"],
                                       remove=lambda path: path.unlink() or True)
    assert sorted(moved) == sorted(gone) and not any(path.exists() for path in gone)
    assert installed.exists() and all(path.exists() for path in kept) and (downloads / "notlar.txt").exists()
    script = commands[0][3]
    assert all(str(path) in script for path in gone) and str(kept[0]) not in script
    assert "TaskBar" in script and f"$new = '{installed}'" in script


def test_installed_program_is_never_its_own_old_copy(tmp_path):
    installed = program(tmp_path / "Adiutorius.exe", NOW)
    assert copies.keep_only_installed(installed, NOW, pytest.fail, folders=[tmp_path], remove=pytest.fail) == []
    program(tmp_path / "eski.exe")
    assert copies.keep_only_installed(installed, None, pytest.fail, folders=[tmp_path], remove=pytest.fail) == []


def test_locked_copy_or_failed_shortcut_does_not_stop_the_rest(tmp_path):
    installed = program(tmp_path / "Programs" / "Adiutorius.exe", NOW)
    locked, free = program(tmp_path / "Downloads" / "a.exe"), program(tmp_path / "Downloads" / "b.exe")

    def no_powershell(command):
        raise OSError("powershell yok")
    moved = copies.keep_only_installed(installed, NOW, no_powershell, folders=[tmp_path / "Downloads"],
                                       remove=lambda path: path != locked)
    assert moved == [free]


def test_quotes_in_a_folder_name_cannot_break_the_command(tmp_path):
    script = copies.shortcuts_command([Path("C:/Ali'nin/a.exe")], Path("C:/P/Adiutorius.exe"))[3]
    assert "Ali''nin" in script


def test_real_windows_step_tries_the_recycle_bin():
    workflow = (Path(__file__).parents[1] / ".github" / "workflows" / "windows-exe.yml").read_text(encoding="utf-8")
    assert "keep_only_installed(" in workflow and '"src/vela/web/masaustu_kopyalar.py"' in workflow


def test_shortcuts_are_matched_by_both_spellings_of_a_path(tmp_path):
    (tmp_path / "Uzun klasör").mkdir()
    (tmp_path / "UZUN~1").symlink_to(tmp_path / "Uzun klasör")
    listed = copies.targets([tmp_path / "UZUN~1" / "Adiutorius.exe"])
    assert "UZUN~1" in listed and str(tmp_path / "Uzun klasör" / "Adiutorius.exe") in listed
