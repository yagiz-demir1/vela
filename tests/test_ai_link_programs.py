"""G-1780: "Yapay zekânı bağla": Velmast bağlantı kaydını yapay zekâ programlarının kendi ayar dosyasına yazar ve siler.

Kullanıcının başka ayarı değişmez; okunamayan dosyaya dokunulmaz. Gerçek ev klasörüne gidilmez (`VELA_YAPAY_ZEKA_EV`).
"""

import json
import tomllib
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from test_layers_api import BASE, OWN, frame
from vela.ai_link import access, programs
from vela.web.app import create_app

SWITCH = "/api/yapay-zeka-baglantisi"
PROGRAMS = f"{SWITCH}/programlar"
URL = "http://127.0.0.1:8000/mcp"


@pytest.fixture
def home(tmp_path, monkeypatch):
    home = tmp_path / "ev"
    home.mkdir()
    monkeypatch.setenv("VELA_YAPAY_ZEKA_EV", str(home))
    for name in ("CLAUDE_CONFIG_DIR", "CODEX_HOME"):
        monkeypatch.delenv(name, raising=False)
    return home


@pytest.fixture
def client(home, tmp_path):
    app = create_app(source=lambda ticker, start, end: frame(ticker, "2012-01-02"), store_root=tmp_path / "d", results_db=tmp_path / "s.sqlite")
    with TestClient(app, base_url=BASE) as client:
        yield client


def states(client) -> dict:
    return {item["ad"]: item["durum"] for item in client.get(PROGRAMS).json()["programlar"]}


def change(client, name, connect=True, **headers):
    return client.post(PROGRAMS, headers={**OWN, **headers}, json={"ad": name, "bagla": connect})


def put(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def header() -> dict:
    return {"Authorization": f"Bearer {access.link_key()}"}


def test_only_installed_programs_can_be_connected(client, home):
    assert states(client) == {"Claude Code": "yok", "Gemini CLI": "yok", "Codex": "yok", "Cursor": "yok"}
    (home / ".claude").mkdir()
    (home / ".codex").mkdir()
    put(home / ".gemini" / "antigravity" / "x.json", "{}")  # aynı klasörü kullanan başka bir program
    assert states(client) == {"Claude Code": "var", "Gemini CLI": "yok", "Codex": "var", "Cursor": "yok"}
    assert change(client, "Cursor").status_code == 409
    assert not (home / ".cursor").exists() and access.link_key() is None


@pytest.mark.parametrize("name, file, expected", [
    ("Claude Code", ".claude.json", {"type": "http", "url": URL}),
    ("Gemini CLI", ".gemini/settings.json", {"type": "http", "url": URL}),
    ("Cursor", ".cursor/mcp.json", {"url": URL}),
])
def test_json_program_is_connected_and_other_settings_stay(client, home, name, file, expected):
    before = {"tema": "koyu", "ad": "Çağrı", "mcpServers": {"baska": {"command": "x"}}}
    path = put(home / file, json.dumps(before))
    assert change(client, name).status_code == 200
    assert states(client)[name] == "bagli"
    after = json.loads(path.read_text(encoding="utf-8"))
    assert after["mcpServers"].pop("velmast") == {**expected, "headers": header()}
    assert after == before and list(after) == list(before)
    answer = client.post("/mcp", headers=header(), json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    assert answer.status_code == 200  # yazılan anahtar gerçekten geçer
    assert change(client, name, connect=False).status_code == 200
    assert json.loads(path.read_text(encoding="utf-8")) == before


def test_codex_file_keeps_its_comments_and_order(client, home):
    text = ('# benim ayarım\nmodel = "x"\n\n[mcp_servers.velmast]\nurl = "http://eski"\n\n[mcp_servers.velmast.http_headers]\nA = "b"\n\n'
            '[mcp_servers.baska]\ncommand = "y" # kalsın\n')
    path = put(home / ".codex" / "config.toml", text)
    assert change(client, "Codex").status_code == 200
    after = path.read_text(encoding="utf-8")
    assert tomllib.loads(after)["mcp_servers"]["velmast"] == {"url": URL, "http_headers": {"A": "b", **header()}}
    assert "# benim ayarım" in after and 'command = "y" # kalsın' in after and "http://eski" not in after
    change(client, "Codex", connect=False)
    left = path.read_text(encoding="utf-8")
    assert "velmast" not in left and "# benim ayarım" in left and 'command = "y" # kalsın' in left


@pytest.mark.parametrize("name, file, text", [
    ("Claude Code", ".claude.json", "{ bozuk"),
    ("Gemini CLI", ".gemini/settings.json", '{\n  // yorum\n  "a": 1\n}'),
    ("Cursor", ".cursor/mcp.json", '{"mcpServers": []}'),
    ("Codex", ".codex/config.toml", "= bozuk"),
    ("Codex", ".codex/config.toml", '[mcp_servers]\nvelmast = { url = "http://eski" }\n'),  # blok değil: elle düzeltilir
])
def test_file_that_cannot_be_edited_safely_is_left_alone(client, home, name, file, text):
    path = put(home / file, text)
    answer = change(client, name)
    assert answer.status_code == 409 and "elle ekle" in answer.json()["detail"]
    assert path.read_text(encoding="utf-8") == text
    assert access.link_key() is None  # başarısız bağlama kapıyı açık bırakmaz


def test_empty_or_missing_file_is_created(client, home):
    put(home / ".cursor" / "mcp.json", "")
    (home / ".codex").mkdir()
    for name in ("Cursor", "Codex"):
        assert change(client, name).status_code == 200
        assert states(client)[name] == "bagli"


def test_link_closes_with_the_last_program_but_not_before(client, home):
    (home / ".cursor").mkdir()
    (home / ".codex").mkdir()
    change(client, "Cursor")
    change(client, "Codex")
    change(client, "Cursor", connect=False)
    assert access.link_key() is not None and states(client) == {"Claude Code": "yok", "Gemini CLI": "yok", "Codex": "bagli", "Cursor": "var"}
    change(client, "Codex", connect=False)
    assert access.link_key() is None


def test_program_added_by_hand_keeps_the_link_open(client, home):
    (home / ".cursor").mkdir()
    client.post(SWITCH, headers=OWN, json={"acik": True})  # "Metni göster"
    assert client.get(PROGRAMS).json()["elle"] is True
    change(client, "Cursor")
    key = access.link_key()
    change(client, "Cursor", connect=False)
    assert access.link_key() == key


def test_key_from_an_older_version_is_deleted_only_on_request(client, home):
    """Eski sürüm metnin nereye eklendiğini yazmazdı: tanımadığımız program habersiz kopmasın."""
    (home / ".cursor").mkdir()
    Path(access._path()).write_text(json.dumps({"anahtar": "a" * 40}), encoding="utf-8")
    assert client.get(PROGRAMS).json()["elle"] is True
    change(client, "Cursor")
    assert client.get(PROGRAMS).json()["elle"] is False  # bağlı program görünür, fazladan satır yok
    assert change(client, "Cursor", connect=False).json()["elle"] is True  # bağlantı açık: kapatma düğmesi görünür
    assert access.link_key() == "a" * 40


def test_open_link_without_any_entry_can_still_be_closed(client, home):
    path = put(home / ".cursor" / "mcp.json", "{}")
    change(client, "Cursor")
    path.write_text("{}", encoding="utf-8")  # kullanıcı kaydı programdan kendisi sildi
    assert client.get(PROGRAMS).json()["elle"] is True


def test_program_whose_file_got_a_comment_stays_connected(client, home):
    path = put(home / ".cursor" / "mcp.json", "{}")
    (home / ".codex").mkdir()
    change(client, "Cursor")
    change(client, "Codex")
    path.write_text("// yorum\n" + path.read_text(encoding="utf-8"), encoding="utf-8")
    assert states(client)["Cursor"] == "bagli"
    change(client, "Codex", connect=False)
    assert access.link_key() is not None
    answer = change(client, "Cursor", connect=False)
    assert answer.status_code == 409 and "elle sil" in answer.json()["detail"]


def test_half_an_emoji_in_the_file_does_not_stop_the_connection(client, home):
    path = put(home / ".claude.json", '{"son": "\\ud83d"}')
    assert change(client, "Claude Code").status_code == 200
    assert json.loads(path.read_text(encoding="utf-8"))["son"] == "\ud83d"


def test_comments_of_the_next_table_stay(client, home):
    text = '[mcp_servers.velmast]\nurl = "http://eski"\n\n# notum\n# [mcp_servers.eski]\n[mcp_servers.b]\ncommand = "y"\n'
    path = put(home / ".codex" / "config.toml", text)
    change(client, "Codex", connect=False)
    assert path.read_text(encoding="utf-8").strip() == '# notum\n# [mcp_servers.eski]\n[mcp_servers.b]\ncommand = "y"'


def test_reconnecting_keeps_the_users_own_fields(client, home):
    cursor = put(home / ".cursor" / "mcp.json", json.dumps({"mcpServers": {"velmast": {"url": "x", "disabled": False, "headers": {"X": "1"}}}}))
    codex = put(home / ".codex" / "config.toml", '[mcp_servers.velmast]\nurl = "x"\nstartup_timeout_sec = 5\n\n[mcp_servers.velmast.http_headers]\n'
                'Authorization = "eski"\n\n[mcp_servers.velmast.tools.a]\nenabled = false\n')
    change(client, "Cursor")
    change(client, "Codex")
    assert json.loads(cursor.read_text(encoding="utf-8"))["mcpServers"]["velmast"] == {"disabled": False, "url": URL, "headers": {"X": "1", **header()}}
    assert tomllib.loads(codex.read_text(encoding="utf-8"))["mcp_servers"]["velmast"] == {
        "url": URL, "http_headers": header(), "startup_timeout_sec": 5, "tools": {"a": {"enabled": False}}}


def test_setting_saved_while_the_file_was_held_is_not_lost(home, monkeypatch):
    path = put(home / ".claude.json", '{"a": 1}')
    replace = programs.os.replace
    held = [True]

    def busy(source, target):  # ilk denemede dosyayı program tutuyor ve o arada kendi ayarını kaydediyor
        if held.pop() if held else False:
            path.write_text('{"a": 2}', encoding="utf-8")
            raise PermissionError(13, "tutuluyor")
        replace(source, target)

    monkeypatch.setattr(programs.os, "replace", busy)
    programs.connect("Claude Code", URL, "k" * 40)
    after = json.loads(path.read_text(encoding="utf-8"))
    assert after["a"] == 2 and "velmast" in after["mcpServers"]


def test_closing_the_link_removes_every_entry(client, home):
    path = put(home / ".cursor" / "mcp.json", "{}")
    broken = put(home / ".gemini" / "settings.json", "{ bozuk")
    change(client, "Cursor")
    assert client.post(SWITCH, headers=OWN, json={"acik": False}).json()["acik"] is False
    assert "velmast" not in path.read_text(encoding="utf-8") and broken.read_text(encoding="utf-8") == "{ bozuk"


def test_entry_with_an_old_address_or_key_is_shown_as_stale(client, home):
    path = put(home / ".cursor" / "mcp.json", "{}")
    change(client, "Cursor")
    path.write_text(path.read_text(encoding="utf-8").replace(":8000/", ":8001/"), encoding="utf-8")
    assert states(client)["Cursor"] == "eski"
    change(client, "Cursor")
    assert states(client)["Cursor"] == "bagli"


def test_linked_settings_file_stays_a_link(client, home):
    real = put(home / "ayarlarim" / "mcp.json", "{}")
    (home / ".cursor").mkdir()
    (home / ".cursor" / "mcp.json").symlink_to(real)
    change(client, "Cursor")
    assert (home / ".cursor" / "mcp.json").is_symlink() and "velmast" in real.read_text(encoding="utf-8")


def test_other_pages_cannot_read_or_change_programs(client, home):
    (home / ".cursor").mkdir()
    for headers in ({"Origin": "https://example.com"}, {"Host": "kotu.example:8000"}):
        assert client.get(PROGRAMS, headers=headers).status_code == 403
        assert change(client, "Cursor", **headers).status_code == 403
    assert change(client, "Bilinmeyen").status_code == 404
    assert not (home / ".cursor" / "mcp.json").exists()


def test_program_folders_moved_by_environment_are_followed(home, tmp_path, monkeypatch):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "c"))
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / "x"))
    for folder, name in (("c", "Claude Code"), ("x", "Codex")):
        (tmp_path / folder).mkdir()
        programs.connect(name, URL, "k" * 40)
    assert (tmp_path / "c" / ".claude.json").exists() and (tmp_path / "x" / "config.toml").exists()


def test_last_use_is_forgotten_when_a_program_is_disconnected(client, home):
    """G-1783: kesilen programın kullanımı, sonradan elle eklenen programın kullanımı gibi görünmez."""
    for name in (".cursor", ".codex"):
        (home / name).mkdir()

    def use():
        call = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "scan_presets"}}
        assert client.post("/mcp", headers=header(), json=call).status_code == 200
        assert client.get(SWITCH).json()["son"]["arac"] == "scan_presets"

    change(client, "Cursor")
    change(client, "Codex")
    use()
    change(client, "Cursor", connect=False)  # bağlantı Codex için açık kalır
    assert client.get(SWITCH).json()["acik"] is True and client.get(SWITCH).json()["son"] is None
    use()
    client.post(SWITCH, headers=OWN, json={"acik": False})
    assert client.post(SWITCH, headers=OWN, json={"acik": True}).json()["son"] is None
