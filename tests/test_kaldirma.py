"""G-1275: programı kaldırma. Kayıtlar ancak iki kez istenirse silinir; başka dosyaya dokunulmaz."""

import os
import tempfile
from pathlib import Path

import pytest

from vela.web import masaustu_kaldirma as remove
from vela.web.masaustu import data_folders, uninstall_function

YES, NO, CANCEL, RETRY = 6, 7, 2, 4


class Started:
    def __init__(self, commands, command):
        commands.append(command[-1])

    def wait(self, timeout):
        return 0


@pytest.fixture
def pc(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)  # `uninstall` çalışma klasörünü değiştirir; test sonunda geri gelir
    target = tmp_path / "Programs" / "Velmast" / "Velmast.exe"
    data = tmp_path / "Velmast"
    (data / "veri").mkdir(parents=True)
    (data / "veri" / "cizimler.json").write_text("{}", encoding="utf-8")
    return target, data


def go(pc, answers=(), silent=False, closed=True):
    target, data = pc
    commands, said, answers = [], [], iter(answers)

    def box(text, flags):
        said.append(text)
        return next(answers, 1)
    code = remove.uninstall(target, [data], lambda command: Started(commands, command), silent=silent, box=box,
                            close=lambda asker: closed)
    return code, commands, said


def test_no_keeps_the_records_and_removes_the_program(pc):
    code, commands, said = go(pc, [NO])
    assert code == 0 and len(commands) == 2 and str(pc[0]) in commands[1]
    assert (pc[1] / "veri" / "cizimler.json").is_file() and str(pc[1]) in said[-1]


def test_records_are_deleted_only_after_a_second_yes(pc):
    code, commands, said = go(pc, [YES, NO])
    assert code == 1 and commands == [] and pc[1].is_dir()
    code, _, said = go(pc, [YES, YES])
    assert code == 0 and not pc[1].exists() and "silindi" in said[-1] and str(pc[1]) in said[1]


def test_cancel_or_an_open_program_changes_nothing(pc):
    for answers, closed in (([CANCEL], True), ([NO], False), ([YES, YES], False)):
        code, commands, _ = go(pc, answers, closed=closed)
        assert code == 1 and commands == [] and pc[1].is_dir()


def test_silent_removal_asks_nothing_and_keeps_the_records(pc):
    code, commands, said = go(pc, silent=True)
    assert code == 0 and said == [] and len(commands) == 2 and pc[1].is_dir()


def test_only_our_own_data_folder_can_be_deleted(tmp_path):
    other = tmp_path / "Belgeler"
    other.mkdir()
    assert remove.remove_data(other, wait=pytest.fail) is False and other.is_dir()


def test_running_copy_is_closed_first_and_asked_for_when_it_stays():
    alive, closing, asked = [[11], [11], []], [], []
    assert remove.close_others(None, running=lambda: alive.pop(0), close=closing.append, wait=lambda s: None) is True
    assert closing == [[11]]

    def box(text, flags):
        asked.append(text)
        return RETRY if len(asked) == 1 else CANCEL
    assert remove.close_others(box, running=lambda: [11], close=lambda pids: None, wait=lambda s: None) is False
    assert len(asked) == 2 and "hâlâ açık" in asked[0]
    assert remove.close_others(None, running=lambda: [11], close=lambda pids: None, wait=lambda s: None) is False


def test_backups_inside_the_records_folder_survive(pc):
    backup = pc[1] / "veri" / "yedekler" / "yedek.zip"
    backup.parent.mkdir()
    backup.write_bytes(b"zip")
    (pc[1] / "anahtarlar.env").write_text("x", encoding="utf-8")
    code, _, said = go(pc, [YES, YES])
    assert code == 0 and [path for path in pc[1].rglob("*") if path.is_file()] == [backup]
    assert "Kayıtlar da silindi" in said[-1] and str(backup.parent) in said[-1]


def test_a_copy_under_any_name_counts_as_running(monkeypatch):
    ours, other = Path("C:/Downloads/Velmast (1).exe"), Path("C:/Vela/Vela.exe")
    monkeypatch.setattr(remove, "is_our_program", lambda path: path == ours)
    found = remove.other_copies(lambda: [(11, ours), (12, other), (os.getpid(), ours), (os.getppid(), ours)])
    assert found == [11]


def test_records_left_under_an_old_name_are_listed_too(tmp_path):
    env = {"LOCALAPPDATA": str(tmp_path)}
    (tmp_path / "Velmast").mkdir()
    (tmp_path / "Vela" / "veri").mkdir(parents=True)
    (tmp_path / "StratejiLab").mkdir()  # içinde bizim dosyamız yok
    assert data_folders(env) == [tmp_path / "Velmast", tmp_path / "Vela"]


def test_windows_entry_goes_only_after_the_program_file(tmp_path):
    script = remove.program_command(tmp_path / "Velmast.exe")[-1]
    entry = script.index("HKCU:\\Software")
    assert script.index("Wait-Process") < script.index("Remove-Item -Path") < script.rindex("Test-Path") < entry


def test_program_folder_command_names_only_our_files(tmp_path):
    script = remove.program_command(tmp_path / "Ali'nin" / "Velmast.exe")[-1]
    assert "Ali''nin" in script and "-Recurse" not in script
    assert all(name in script for name in ("Velmast.exe", "kurulu_surum.json", "Velmast*.eski.exe", "Velmast.yeni.exe"))


def test_settings_button_opens_the_uninstaller():
    started = []
    kaldir = uninstall_function(Path("C:/P/Velmast.exe"), lambda command, cwd: started.append((command, cwd)))
    assert kaldir.__name__ == "kaldir"  # JavaScript'te window.pywebview.api.kaldir
    kaldir()
    # Kayıt klasöründe açılsaydı onu silemezdi
    assert started == [([str(Path("C:/P/Velmast.exe")), "--kaldir"], tempfile.gettempdir())]


def test_real_windows_step_runs_the_uninstaller():
    workflow = (Path(__file__).parents[1] / ".github" / "workflows" / "windows-exe.yml").read_text(encoding="utf-8")
    assert "'--kaldir','--sessiz'" in workflow and '"src/vela/web/masaustu_kaldirma.py"' in workflow


def test_enter_key_cancels_the_uninstall():  # G-1371: hazır seçili düğme üçüncüsü, "İptal"
    asked = []
    assert remove.ask(lambda text, flags: asked.append(flags) or 2, []) is None
    assert asked[0] & 0xF00 == 0x200
