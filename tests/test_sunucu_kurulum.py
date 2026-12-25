"""Kiralık sunucunun kurulumu (G-1350…G-1353, `bulut/site/`): kişi diskleri, gece bakımı, kurulum betiği. Docker ve disk komutları sahtedir;
gerçek Docker'la prova elle yapılır (KURULUM.md)."""

import json
import os
import re
import subprocess
import sys
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

from vela.data import pack, pack_sync

pytestmark = pytest.mark.skipif(os.name == "nt", reason="Sunucu Linux'tur")

BOX = Path(__file__).resolve().parents[1] / "bulut" / "site"
SETUP = (BOX / "kur.sh").read_text(encoding="utf-8")
# Her komut kendini cagrilar.jsonl'e yazar; `cevap.json`daki ilk uyan desenin çıktısını ya da hatasını verir.
FAKE = '''#!{python}
import json, os, re, sys
from pathlib import Path
folder, line = Path({folder!r}), " ".join([Path(sys.argv[0]).name, *sys.argv[1:]])
with open(folder / "cagrilar.jsonl", "a") as log:
    log.write(json.dumps([line, {{key: os.environ.get(key) for key in ("KISI", "ADRES", "GIZLI")}}]) + "\\n")
for pattern, answer in json.loads((folder / "cevap.json").read_text()):
    if re.search(pattern, line):
        if answer is None:
            sys.exit("bozuk")
        print(answer)
        break
if " .yeni-" in line.replace("/", " ") and line.startswith("mount"):
    (Path(sys.argv[-1]) / "lost+found").mkdir()
'''
FAKES = ("docker", "git", "mkfs.ext4", "mount", "umount", "e2fsck", "chattr")


def person(number: int) -> str:
    return f"{number:08x}-0000-4000-8000-00000000000a"


class Server:
    def __init__(self, folder: Path):
        self.folder, self.root, self.repo = folder, folder / "srv", folder / "depo"
        for path in (self.root / "kapi" / "istek", self.root / "kisiler", self.root / "gizli", self.repo, folder / "bin"):
            path.mkdir(parents=True)
        for name in FAKES:
            command = folder / "bin" / name
            command.write_text(FAKE.format(python=sys.executable, folder=str(folder)), encoding="utf-8")
            command.chmod(0o755)
        self.answers = []

    def run(self, script: str, *args: str, **env) -> subprocess.CompletedProcess:
        (self.folder / "cevap.json").write_text(json.dumps(self.answers))
        return subprocess.run([sys.executable, "-I", str(BOX / script), *args, "--kok", str(self.root)], capture_output=True, text=True,
                              env={"PATH": f"{self.folder / 'bin'}:/usr/bin:/bin", "GIZLI": "gizli-deger", **env}, timeout=60)

    @property
    def calls(self) -> list[str]:
        log = self.folder / "cagrilar.jsonl"
        return [json.loads(line)[0] for line in log.read_text().splitlines()] if log.exists() else []

    def index(self, pattern: str) -> int:
        found = [number for number, line in enumerate(self.calls) if re.search(pattern, line)]
        assert found, (pattern, self.calls)
        return found[0]


@pytest.fixture
def server(tmp_path):
    return Server(tmp_path)


# Kişinin diski


def open_box(server, number=1, size="1"):
    (server.root / "kapi" / "istek" / person(number)).touch()
    server.answers = server.answers or [["^docker inspect", "{}"]]
    return server.run("kutu_ac.py", "--sahip", str(os.getuid()), "--disk-gb", size)


@pytest.fixture
def small_disk(monkeypatch, tmp_path):
    """1 GB'lık disk dosyası testin klasöründe gerçekten ayrılır; yer yoksa test atlanır."""
    import shutil

    if shutil.disk_usage(tmp_path).free < 12 * 10**9:
        pytest.skip("diskte yer yok")


def test_new_person_gets_a_disk_of_fixed_size_before_the_box_opens(server, small_disk):
    result = open_box(server)
    assert result.returncode == 0, result.stderr
    image = server.root / "diskler" / f"{person(1)}.img"
    stat = image.stat()
    assert stat.st_size == 10**9 and stat.st_blocks * 512 >= 10**9  # yer baştan ayrılır: sunucunun diski sonradan dolamaz
    assert stat.st_mode & 0o777 == 0o600 and image.parent.stat().st_mode & 0o777 == 0o700
    assert [path.name for path in image.parent.iterdir() if path.name != ".hazirlik"] == [image.name]
    folder = str(server.root / "kisiler" / person(1))
    assert server.index(rf"^mkfs.ext4 .*nodiscard.*{person(1)}") < server.index(rf"^chattr \+i {folder}") \
        < server.index(rf"^mount -o loop,nodev,nosuid,noexec {image} {folder}") < server.index("^docker compose")


def test_existing_disk_is_attached_again_not_formatted(server):
    disks = server.root / "diskler"
    disks.mkdir()
    (disks / f"{person(1)}.img").write_bytes(b"kayitlar")
    assert open_box(server).returncode == 0
    assert not [line for line in server.calls if line.startswith("mkfs")]
    assert server.index("^e2fsck -p") < server.index("^mount") < server.index("^docker compose")
    assert (disks / f"{person(1)}.img").read_bytes() == b"kayitlar"


def test_box_does_not_open_when_its_disk_cannot_be_attached(server):
    """Disksiz açılan kutu boş kayıtlarla başlar, kişi kayıtlarının silindiğini sanırdı."""
    (server.root / "diskler").mkdir()
    (server.root / "diskler" / f"{person(1)}.img").touch()
    server.answers = [["^mount", None]]
    result = open_box(server)
    assert result.returncode == 1 and "bozuk" in result.stderr
    assert not [line for line in server.calls if line.startswith("docker compose")]
    assert (server.root / "kapi" / "istek" / person(1)).exists()


def test_records_outside_the_disk_are_not_hidden(server):
    folder = server.root / "kisiler" / person(1)
    folder.mkdir()
    (folder / "kayit").touch()
    assert open_box(server).returncode == 1
    assert not [line for line in server.calls if line.startswith(("mount", "mkfs", "docker compose"))]


def test_person_is_told_when_the_servers_disk_is_full(server):
    assert open_box(server, size="1000000").returncode == 0
    assert (server.root / "yer-yok" / person(1)).exists()
    assert not (server.root / "kapi" / "istek" / person(1)).exists()
    assert not [line for line in server.calls if line.startswith(("mkfs", "docker compose"))]


def test_boot_attaches_every_disk_and_a_broken_one_does_not_stop_the_rest(server):
    (server.root / "diskler").mkdir()
    for name in (person(1), person(2), ".yeni-yarim", "baska"):
        (server.root / "diskler" / f"{name}.img").touch()
    server.answers = [[f"^mount .*{person(1)}", None]]
    result = server.run("kutu_ac.py", "--bagla")
    assert result.returncode == 1 and person(1) in result.stderr
    mounts = [line for line in server.calls if line.startswith("mount")]
    assert len(mounts) == 2 and person(2) in mounts[1]  # yarım kalan ve yabancı dosyaya dokunulmadı
    assert not [line for line in server.calls if line.startswith("docker")]


# Gece işi

COMMIT = "a" * 40


def night(server, job, *args, **env):
    return server.run("gece.py", job, "--depo", str(server.repo), "--bekle", "0", **env)


def answers(boxes=(), running=None, cpu="0.10%", installed="b" * 40, created=None, extra=()):
    running = boxes if running is None else running
    created = created or datetime.now(UTC).isoformat()
    return [*extra,
            ["^docker ps --all", "\n".join(f"kutu-{user}" for user in boxes)],
            ["^docker ps --format", "\n".join(f"kutu-{user}" for user in running)],
            ["^docker stats", cpu], ["^docker inspect", "{}"], ["^docker image inspect .*Created", created], ["^docker image inspect .*Id", "sha256:x"], ["^docker image inspect", installed],
            ["^git .*describe", "v2026.12.24-abc"], ["^git .*rev-parse", COMMIT], ["^git .* log ", "2026-12-24"]]


def test_pack_is_downloaded_as_the_boxes_user_with_the_key_only_in_a_file(server):
    (server.root / "gizli" / "veri_anahtari").write_text("cok-gizli")
    assert night(server, "paket").returncode == 0
    line = server.calls[server.index("^docker run")]
    assert "--user 10001:10001" in line and "--read-only" in line and "--cap-drop ALL" in line
    assert "cok-gizli" not in json.dumps(server.calls) and "VELA_WEB_ADRESI" not in line  # site kipinde indirme kapalıdır
    assert "python -m vela.data.pack_sync --klasor /paket --anahtar-dosyasi /run/secrets/veri_anahtari" in line


def test_missing_data_key_is_reported(server):
    result = night(server, "paket")
    assert result.returncode == 1 and "kur.sh anahtar veri" in result.stderr


def test_new_release_is_tried_before_it_replaces_the_old_one(server):
    server.answers = answers()
    result = night(server, "guncelle")
    assert result.returncode == 0, result.stderr
    assert server.index(f"^docker build .*--label surum={COMMIT}.*--build-arg SURUM={COMMIT} 2026-12-24") \
        < server.index("^docker run .*--network none .*adiutorius:aday$") \
        < server.index("^docker run .*--network none .*adiutorius:aday python -m vela.gate") \
        < server.index("^docker tag adiutorius adiutorius:onceki$") < server.index("^docker tag adiutorius:aday adiutorius$")


def test_release_whose_gate_does_not_start_is_dropped(server):
    server.answers = answers(extra=[["^docker run .*vela.gate", None]])
    assert night(server, "guncelle").returncode == 1
    assert not [line for line in server.calls if line.startswith("docker tag")]
    server.index("^docker rmi --force adiutorius:aday")


def test_same_release_is_not_built_again_and_a_pinned_one_is_used(server):
    server.answers = answers(installed=COMMIT)
    assert night(server, "guncelle", SURUM="v2026.12.20-old").returncode == 0
    assert not [line for line in server.calls if line.startswith("docker build")]
    server.index(r"rev-parse --verify v2026\.12\.20-old")
    assert night(server, "guncelle", SURUM="--upload-pack=x").returncode == 1


def test_only_releases_on_the_main_branch_are_installed(server):
    """Gerçek git ile: ana dal dışındaki etiket, tarihi ileride de olsa, adı elle yazılsa da kurulmaz."""
    (server.folder / "bin" / "git").unlink()
    source = server.folder / "kaynak"

    def git(*args, folder=source, day="2026-12-20"):
        env = {"PATH": "/usr/bin:/bin", "HOME": str(server.folder), "GIT_COMMITTER_DATE": f"{day}T00:00:00Z"}
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-C", str(folder), *args], env=env,
                              capture_output=True, text=True, check=True).stdout.strip()

    source.mkdir()
    git("init", "-q", "-b", "main")
    for name in ("v1", "v2"):  # ikincinin tarihi daha eski: sıra tarihten değil ana daldan
        git("commit", "-q", "--allow-empty", "-m", name, day="2026-12-20" if name == "v1" else "2026-12-10")
        git("tag", name)
    good = git("rev-parse", "v2")
    git("checkout", "-q", "-b", "yan")
    git("commit", "-q", "--allow-empty", "-m", "yan", day="2030-01-01")
    git("tag", "v9999")
    git("checkout", "-q", "main")
    server.repo.rmdir()
    git("clone", "-q", str(source), str(server.repo), folder=server.folder)
    server.answers = [["^docker image inspect", "b" * 40]]
    result = night(server, "guncelle")
    assert result.returncode == 0, result.stderr
    assert f"surum={good}" in server.calls[server.index("^docker build")]
    for pinned in ("v9999", "origin/yan"):
        result = night(server, "guncelle", SURUM=pinned)
        assert result.returncode == 1 and "ana dalda değil" in result.stderr
    assert len([line for line in server.calls if line.startswith("docker build")]) == 1


def test_base_image_is_refreshed_every_week_without_a_new_release(server):
    server.answers = answers(installed=COMMIT, created="2026-01-01T00:00:00.123456789Z")
    assert night(server, "guncelle").returncode == 0  # taban değişmemişse imaj aynıdır, denenmez ve etiketlenmez
    server.index("^docker build .*--pull")
    assert not [line for line in server.calls if line.startswith(("docker run", "docker tag"))]


@pytest.fixture
def mounted(server, monkeypatch):
    """Disk bağlı sayılsın diye gece.py bu süreçte çalıştırılır (bağlamak kök yetkisi ister)."""
    import importlib

    monkeypatch.syspath_prepend(str(BOX))
    monkeypatch.setattr(sys, "dont_write_bytecode", True)
    module = importlib.import_module("gece")
    monkeypatch.setattr(module.os.path, "ismount", lambda path: True)
    monkeypatch.setenv("PATH", f"{server.folder / 'bin'}:/usr/bin:/bin")
    monkeypatch.setattr(module, "wait_ready", lambda name, port=8000: module.docker("exec", name, "hazir"))
    monkeypatch.setattr(module, "SAMPLE_WAIT", 0)
    server.usage = {}  # klasör -> (dolu, boş)
    real = module.shutil.disk_usage
    monkeypatch.setattr(module.shutil, "disk_usage", lambda path: real(path)._replace(
        used=server.usage.get("dolu", 0), free=server.usage.get("bos", 10**12)))

    def start(job="bakim") -> int:
        (server.folder / "cevap.json").write_text(json.dumps(server.answers))
        monkeypatch.setattr(sys, "argv", ["gece.py", job, "--kok", str(server.root), "--depo", str(server.repo), "--bekle", "0"])
        mask = os.umask(0o022)
        try:
            return module.main()
        finally:
            os.umask(mask)

    yield start
    for name in ("gece", "kutu_ac"):
        sys.modules.pop(name, None)


def add_person(server, number: int) -> Path:
    folder = server.root / "kisiler" / person(number)
    for path in (folder / "veri", folder / "depo", folder / "fiyatlar"):
        path.mkdir(parents=True)
        (path / "dosya").write_text(person(number))
    return folder


def test_each_box_is_stopped_backed_up_and_opened_with_the_new_image(server, mounted):
    folder = add_person(server, 1)
    (folder / "veri" / "baglanti").symlink_to("/etc/passwd")
    server.answers = answers([person(1)])
    assert mounted() == 0
    name = f"kutu-{person(1)}"
    assert server.index(f"^docker stop .*{name}") < server.index(f"^docker compose -p {name} .*--force-recreate") \
        < server.index(f"^docker exec {name} hazir")
    joins = [number for number, line in enumerate(server.calls) if line == f"docker network connect {name} kapi"]
    assert joins[-1] > server.index("--force-recreate")
    archive, = (server.root / "yedekler").rglob("*.tar.gz")
    assert archive.parent.name == datetime.now(UTC).date().isoformat() and archive.name == f"{person(1)}.tar.gz"
    assert archive.stat().st_mode & 0o077 == 0  # içinde hesap jetonu da vardır
    listed = subprocess.run(["tar", "-tvzf", archive], capture_output=True, text=True, check=True).stdout
    assert "veri/dosya" in listed and "baglanti -> /etc/passwd" in listed
    assert "fiyatlar" not in listed and "depo" not in listed


def test_box_that_is_running_a_test_is_left_alone(server, mounted, capsys):
    add_person(server, 1)
    server.answers = answers([person(1)], cpu="187.20%")
    assert mounted() == 0
    assert not [line for line in server.calls if line.startswith("docker stop")]
    assert len([line for line in server.calls if line.startswith("docker stats")]) == 6 and "yarına kaldı" in capsys.readouterr().out


def test_box_opens_again_even_if_its_backup_fails(server, mounted, monkeypatch):
    add_person(server, 1)
    add_person(server, 2)
    server.answers = answers([person(1), person(2)])
    monkeypatch.setattr(sys.modules["gece"].os.path, "ismount", lambda path: person(1) not in str(path))
    assert mounted() == 1
    assert len([line for line in server.calls if "--force-recreate" in line]) == 2
    assert [path.name for path in (server.root / "yedekler").rglob("*.tar.gz")] == [f"{person(2)}.tar.gz"]


def opened(server) -> list[str]:
    return [line.split()[2][5:] for line in server.calls if re.search("^docker exec kutu-.* hazir", line)]


def test_release_that_breaks_the_first_two_boxes_is_taken_back(server, mounted):
    people = [person(number) for number in (1, 2, 3)]
    for number in (1, 2, 3):
        add_person(server, number)
    server.answers = answers(people, extra=[["^docker exec kutu-.* hazir", None]])
    assert mounted() == 1
    assert opened(server) == [people[0], people[1], people[0], people[1], people[2]]  # ilk ikisi eski imajla yeniden açıldı
    back = server.index("^docker tag adiutorius:onceki adiutorius$")
    assert back > server.index(f"^docker compose -p kutu-{people[1]}")
    assert len(list(server.root.rglob("*.tar.gz"))) == 3


def test_one_persons_broken_box_does_not_stop_the_others(server, mounted):
    people = [person(number) for number in (1, 2, 3)]
    for number in (1, 2, 3):
        add_person(server, number)
    server.answers = answers(people, extra=[[f"^docker exec kutu-{people[0]} hazir", None], [f"^docker stats .*{people[0]}", "--"]])
    assert mounted() == 1
    assert opened(server) == people and len(list(server.root.rglob("*.tar.gz"))) == 3
    assert not [line for line in server.calls if line == "docker tag adiutorius:onceki adiutorius"]


def test_nothing_is_taken_back_when_the_release_did_not_change(server, mounted):
    add_person(server, 1)
    server.answers = answers([person(1)], installed=COMMIT, extra=[["^docker exec kutu-.* hazir", None]])
    assert mounted() == 1
    assert not [line for line in server.calls if line.startswith("docker tag")]


def test_gate_that_does_not_start_goes_back_to_the_old_release(server, mounted):
    add_person(server, 1)
    server.answers = answers([person(1)], extra=[["^docker compose -p kapi", None]])
    assert mounted() == 1
    assert server.index("^docker compose -p kapi") < server.index("^docker tag adiutorius:onceki adiutorius$")
    assert len([line for line in server.calls if line.startswith("docker compose -p kapi")]) == 2 and opened(server) == [person(1)]


def test_updated_files_stay_readable_for_the_boxes_user(server, mounted, monkeypatch):
    """Dar umask ile alınan sürümün dosyaları imaja 0600 girer, 10001 programı açamazdı."""
    module, seen = sys.modules["gece"], []
    monkeypatch.setattr(module, "update", lambda *a: seen.append(os.umask(0o022)))
    mounted("guncelle")
    assert seen == [0o022]


def test_backup_is_skipped_when_it_would_fill_the_server(server, mounted, capsys):
    add_person(server, 1)
    server.answers = answers([person(1)])
    server.usage.update(dolu=5 * 10**9, bos=12 * 10**9)
    assert mounted() == 1
    assert "yedek için yer yok" in capsys.readouterr().err
    assert not list(server.root.rglob("*.tar.gz")) and opened(server) == [person(1)]


def test_huge_sparse_file_does_not_hold_the_night(server, mounted):
    folder = add_person(server, 1)
    with open(folder / "veri" / "seyrek", "wb") as file:
        file.truncate(4 * 10**12)
    server.answers = answers([person(1)])
    assert mounted() == 0
    archive, = server.root.rglob("*.tar.gz")
    assert archive.stat().st_size < 10**6


def test_box_stopped_by_hand_is_backed_up_but_not_opened(server, mounted):
    add_person(server, 1)
    server.answers = answers([person(1)], running=[])
    assert mounted() == 0
    assert not [line for line in server.calls if "--force-recreate" in line] and len(list(server.root.rglob("*.tar.gz"))) == 1


def test_failed_update_still_leaves_a_backup_of_the_night(server, mounted):
    add_person(server, 1)
    server.answers = answers([person(1)], extra=[["^docker build", None]])
    assert mounted() == 1
    assert len(list((server.root / "yedekler").rglob("*.tar.gz"))) == 1


def test_old_backups_go_but_everyones_last_one_stays(server, mounted):
    module, folder, today = sys.modules["gece"], server.root / "yedekler", date(2026, 12, 24)

    def left() -> list[str]:
        return sorted(f"{path.parent.name} {int(path.name[:8], 16)}" for path in folder.glob("*/*.gz"))

    for number, ages in ((1, (0, 1, 6, 7, 30)), (2, (9, 20))):  # ikinci kişinin son geceleri alınamamış
        for days in ages:
            day = folder / (today - timedelta(days=days)).isoformat()
            day.mkdir(parents=True, exist_ok=True)
            (day / f"{person(number)}.tar.gz").touch()
    (folder / "elle-alinan").mkdir()
    module.clean_backups(folder, today)
    assert left() == ["2026-12-15 2", "2026-12-18 1", "2026-12-23 1", "2026-12-24 1"]
    assert not (folder / "2026-12-04").exists() and (folder / "elle-alinan").exists()
    server.usage["bos"] = 0
    module.clean_backups(folder, today)
    assert left() == ["2026-12-15 2", "2026-12-24 1"]


# Paket komutu


def test_pack_command_reads_the_key_from_a_file_and_reports_failure(tmp_path, monkeypatch, capsys):
    key, folder, asked = tmp_path / "anahtar", tmp_path / "paket", []
    key.write_text("cok-gizli\n")
    args = ["--klasor", str(folder), "--anahtar-dosyasi", str(key)]
    monkeypatch.delenv("VELA_WEB_ADRESI", raising=False)

    def fake(pack_dir, *, secret, force):
        asked.append((secret, force))
        return {"date": "2026-12-23", "symbols": 1, "downloaded": 0, "error": ""}

    monkeypatch.setattr(pack_sync, "sync", fake)
    assert pack_sync.main(args) == 1  # hata yok ama klasörde paket de yok
    monkeypatch.setattr(pack, "read_manifest", lambda folder: {"date": "2026-12-23", "files": {}})
    assert pack_sync.main(args) == 0 and asked == [("cok-gizli", True)] * 2
    monkeypatch.setattr(pack_sync, "sync", lambda *a, **k: {"error": "401"})
    assert pack_sync.main(args) == 1
    key.unlink()
    assert pack_sync.main(args) == 1
    monkeypatch.setenv("VELA_WEB_ADRESI", "https://app.velmast.com")
    assert pack_sync.main(args) == 1
    assert "cok-gizli" not in "".join(capsys.readouterr())


# Dosyalar


def test_setup_script_is_valid_and_holds_no_secret():
    assert subprocess.run(["bash", "-n", str(BOX / "kur.sh")], capture_output=True).returncode == 0
    assert "\nset -euo pipefail\n" in SETUP and SETUP.rstrip().endswith('ana "$@"; exit')
    for path in filter(Path.is_file, BOX.iterdir()):
        text = path.read_text(encoding="utf-8")
        assert not re.search(r"eyJ[\w-]{20,}|gh[pousr]_\w{20,}|github_pat_\w{20,}|-----BEGIN|\b[0-9a-f]{64}\b", text), path.name
    assert "read -r -s -p" in SETUP  # anahtar ekranda görünmez, komut satırına yazılmaz


def test_password_login_is_closed_only_when_a_key_exists():
    body = re.search(r"^ssh_girisi\(\) \{\n(.*?)^\}", SETUP, re.M | re.S).group(1)
    assert body.index("authorized_keys") < body.index("return") < body.index("PasswordAuthentication no") < body.index("sshd -t")


def test_firewall_block_is_ascii_and_lets_ssh_in_before_it_closes():
    """ufw kural dosyasını ASCII olarak yeniden yazar; Türkçe harf kurulumu yarıda keser."""
    re.search(r"<<'KURALLAR'\n(.*?)^KURALLAR$", SETUP, re.M | re.S).group(1).encode("ascii")
    body = re.search(r"^duvar\(\) \{\n(.*?)^\}", SETUP, re.M | re.S).group(1)
    assert body.index("ufw allow") < body.index("prepend deny from") < body.index("ufw --force enable")
    assert "172.16.0.0/12 " not in re.sub(r"#.*", "", body)  # sağlayıcının iç ağından gelen yönetici dışarıda kalmasın
    assert body.index("--dport 53 -j RETURN") < body.index("-d 169.254.0.0/16 -j DROP")


def test_every_unit_runs_an_installed_file_and_is_enabled():
    for path in BOX.glob("*.service"):
        text = path.read_text(encoding="utf-8")
        script = re.search(r"^ExecStart=/usr/bin/python3 -I /opt/adiutorius/site/(\w+\.py)\b", text, re.M).group(1)
        assert (BOX / script).is_file()
        # Ayrı dosya sistemi görünümünde bağlanan disk Docker'a görünmez.
        assert not re.search(r"^(Private|Protect|ReadOnly|ReadWrite|Mount)\w*=", text, re.M), path.name
    for path in BOX.glob("*.timer"):
        assert path.name in re.search(r"^ZAMANLAYICILAR=\((.*)\)$", SETUP, re.M).group(1)
    disks = (BOX / "kisi-diskleri.service").read_text(encoding="utf-8")
    assert "Before=docker.service" in disks and "WantedBy=docker.service" in disks and "systemctl enable --now kisi-diskleri.service || uyar" in SETUP


def test_tunnel_has_the_address_the_gate_accepts_and_no_open_port():
    tunnel, gate = ((BOX / name).read_text(encoding="utf-8") for name in ("tunel-compose.ornek.yml", "kapi-compose.ornek.yml"))
    address = re.search(r"ipv4_address: (\S+)", tunnel).group(1)
    assert re.search(r"VELA_KAPI_TUNEL: (\S+)", gate).group(1) == address
    assert "ports:" not in tunnel and "TUNNEL_TOKEN" not in tunnel and "--token-file" in tunnel
    assert re.search(r"image: cloudflare/cloudflared:\d{4}\.\d+\.\d+$", tunnel, re.M) and "cap_drop: [ALL]" in tunnel
