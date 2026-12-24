"""Kutu açma görevi (G-1327, `bulut/site/kutu_ac.py`): kapının istek dosyalarını okur, sahte Docker'la kutuyu açar."""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from vela.gate.session import USER

pytestmark = pytest.mark.skipif(os.name == "nt", reason="Görev Linux sunucuda çalışır")

BOX = Path(__file__).resolve().parents[1] / "bulut" / "site"
SCRIPT = BOX / "kutu_ac.py"
DOCKER = '''#!{python}
"""Sahte Docker: durum.json'daki kutular; her çağrı cagrilar.jsonl'e yazılır."""
import json, os, sys
from pathlib import Path
folder, args = Path({folder!r}), sys.argv[1:]
with open(folder / "cagrilar.jsonl", "a") as log:
    log.write(json.dumps([args, {{key: os.environ.get(key) for key in ("KISI", "ADRES", "GIZLI")}}]) + "\\n")
state = json.loads((folder / "durum.json").read_text())
if args[0] == "ps":
    print("\\n".join(state["kutular"]))
elif args[0] == "inspect":
    print(json.dumps({{name: {{}} for name in state["aglar"]}}))
elif args[0] == "compose":
    name = "kutu-" + os.environ["KISI"]
    if name in state["bozuk"]:
        sys.exit("imaj yok")
    if name not in state["kutular"]:
        state["kutular"].append(name)
elif args[:2] == ["network", "connect"]:
    state["aglar"].append(args[2])
else:
    sys.exit("bilinmeyen komut")
(folder / "durum.json").write_text(json.dumps(state))
'''


def person(number: int) -> str:
    return f"{number:08x}-0000-4000-8000-00000000000a"


class Server:
    def __init__(self, folder: Path):
        self.folder, self.root = folder, folder / "srv"
        self.requests, self.full, self.people = self.root / "kapi" / "istek", self.root / "yer-yok", self.root / "kisiler"
        self.requests.mkdir(parents=True)
        (folder / "bin").mkdir()
        docker = folder / "bin" / "docker"
        docker.write_text(DOCKER.format(python=sys.executable, folder=str(folder)), encoding="utf-8")
        docker.chmod(0o755)
        self.set()

    def set(self, boxes=(), networks=("kapi",), broken=()):
        (self.folder / "durum.json").write_text(json.dumps(
            {"kutular": [f"kutu-{user}" for user in boxes], "aglar": list(networks), "bozuk": [f"kutu-{user}" for user in broken]}))

    @property
    def state(self) -> dict:
        return json.loads((self.folder / "durum.json").read_text())

    @property
    def calls(self) -> list:
        log = self.folder / "cagrilar.jsonl"
        return [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []

    def ask(self, *users):
        for user in users:
            (self.requests / user).touch()

    def run(self, **env) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, "-I", str(SCRIPT), "--kok", str(self.root), "--sahip", str(os.getuid()), "--disk-gb", "0"], capture_output=True, text=True,
            env={"PATH": f"{self.folder / 'bin'}:/usr/bin:/bin", "GIZLI": "gizli-deger", **env}, timeout=60)

    def waiting(self) -> list[str]:
        return sorted(os.listdir(self.requests))


@pytest.fixture
def server(tmp_path):
    return Server(tmp_path)


def test_request_opens_the_persons_box_with_its_limits_and_joins_the_gate(server):
    server.ask(person(1))
    result = server.run(ADRES="https://deneme.example")
    assert result.returncode == 0, result.stderr
    assert server.waiting() == []
    assert server.state["kutular"] == [f"kutu-{person(1)}"] and f"kutu-{person(1)}" in server.state["aglar"]
    (args, env), = [call for call in server.calls if call[0][0] == "compose"]
    assert args[args.index("-f") + 1] == str(BOX / "docker-compose.ornek.yml")  # sınırlar burada (test_site_kutusu.py)
    assert args[args.index("-p") + 1] == f"kutu-{person(1)}" and args[args.index("--pull") + 1] == "never"
    assert "--no-recreate" in args  # çalışan test, yeni sürüm kuruldu diye yarıda kesilmez
    assert env == {"KISI": person(1), "ADRES": "https://deneme.example", "GIZLI": None}
    assert ["network", "connect", f"kutu-{person(1)}", "kapi"] in [call[0] for call in server.calls]


def test_persons_folder_is_private_and_ready_for_the_data_pack(server):
    server.ask(person(1))
    server.run()
    folder = server.people / person(1)
    assert folder.stat().st_mode & 0o777 == 0o700 and (folder / "depo" / "paket").is_dir()
    assert [path.name for path in server.people.iterdir()] == [person(1)]  # yarım klasör kalmaz


def test_nothing_is_done_without_a_request(server):
    assert server.run().returncode == 0
    assert server.calls == []


def test_existing_folder_is_never_touched_as_root(server):
    """Klasörün içi kişinindir: oraya konan bir bağlantı görevi başka bir klasöre yazdırmamalı."""
    victim = server.folder / "baskasi"
    victim.mkdir()
    (server.people / person(1)).mkdir(parents=True)
    (server.people / person(1) / "depo").symlink_to(victim)
    server.ask(person(1))
    assert server.run().returncode == 0
    assert list(victim.iterdir()) == []


def test_folder_that_is_a_link_is_refused(server):
    server.people.mkdir(parents=True)
    (server.people / person(1)).symlink_to(server.folder)
    server.ask(person(1))
    assert server.run().returncode == 1 and server.state["kutular"] == []


def test_ninth_person_gets_no_box_and_the_gate_is_told(server):
    server.set(boxes=[person(n) for n in range(8)])
    server.ask(person(8), person(9))
    assert server.run().returncode == 0
    assert len(server.state["kutular"]) == 8 and server.waiting() == []
    assert sorted(os.listdir(server.full)) == [person(8), person(9)]
    assert not (server.people / person(8)).exists()


def test_room_that_opens_goes_to_the_next_request_and_the_mark_ends(server):
    server.set(boxes=[person(n) for n in range(8)])
    server.ask(person(8))
    server.run()
    server.set(boxes=[person(n) for n in range(7)])
    server.ask(person(8), person(9))
    server.run()
    assert f"kutu-{person(8)}" in server.state["kutular"] and len(server.state["kutular"]) == 8
    assert os.listdir(server.full) == [person(9)]


def test_stopped_box_of_a_member_opens_even_when_full(server):
    server.set(boxes=[person(n) for n in range(8)])
    server.ask(person(3))
    server.run()
    assert [call[1]["KISI"] for call in server.calls if call[0][0] == "compose"] == [person(3)]
    assert server.waiting() == [] and not list(server.full.glob("*"))


def test_other_projects_containers_do_not_take_a_place(server):
    server.set()
    state = server.state
    state["kutular"] = ["kapi", "is-arama", "kutu-deneme"] + [f"proje-{n}" for n in range(9)]
    (server.folder / "durum.json").write_text(json.dumps(state))
    server.ask(person(1))
    server.run()
    assert f"kutu-{person(1)}" in server.state["kutular"]


def test_box_already_on_the_gates_network_is_not_joined_again(server):
    server.set(boxes=[person(1)], networks=["kapi", f"kutu-{person(1)}"])
    server.ask(person(1))
    assert server.run().returncode == 0
    assert not [call for call in server.calls if call[0][0] == "network"]


@pytest.mark.parametrize("name", ["AAAAAAAA-0000-4000-8000-000000000001", "x", "--privileged", "aaaaaaaa-0000-4000-8000-000000000001\n",
                                  "$(id)", "aaaaaaaa-0000-4000-8000-00000000000g"])
def test_name_that_is_not_an_account_id_is_ignored(server, name):
    server.ask(name)
    assert server.run().returncode == 0
    assert server.calls == [] and server.waiting() == [name]


def test_requests_folder_replaced_by_a_link_is_refused(server):
    """Klasörün sahibi kapıdır: ele geçirilmiş bir kapı görevi başka bir klasörde dosya silmeye yöneltememeli."""
    victim = server.folder / "baskasi"
    victim.mkdir()
    (victim / person(1)).touch()
    server.requests.rmdir()
    server.requests.symlink_to(victim)
    assert server.run().returncode == 1
    assert (victim / person(1)).exists() and server.calls == []


def test_failed_box_keeps_its_request_and_does_not_stop_the_others(server):
    server.set(broken=[person(1)])
    server.ask(person(1), person(2))
    result = server.run()
    assert result.returncode == 1 and "imaj yok" in result.stderr
    assert server.waiting() == [person(1)] and f"kutu-{person(2)}" in server.state["kutular"]
    server.set()
    assert server.run().returncode == 0 and server.waiting() == []


def test_limit_and_name_rule_match_the_gate():
    text = SCRIPT.read_text(encoding="utf-8")
    assert re.search(r"^MAX_BOXES = 8$", text, re.M) and USER.pattern in text
    assert "shell=True" not in text


def test_timer_runs_the_installed_script_isolated():
    service = (BOX / "kutu-ac.service").read_text(encoding="utf-8")
    assert "ExecStart=/usr/bin/python3 -I /opt/adiutorius/site/kutu_ac.py\n" in service and "Type=oneshot" in service
    assert "EnvironmentFile=-/etc/adiutorius.env\n" in service  # site adresi (ADRES) kapıyla aynı olmalı
    assert "OnUnitInactiveSec=" in (BOX / "kutu-ac.timer").read_text(encoding="utf-8")
