#!/usr/bin/python3
"""Sunucunun kendi işleri (G-1351, G-1352). Kök kullanıcıyla, zamanlayıcılarla çalışır; kurulum: KURULUM.md.

- `paket`: veri paketini indirir (`veri-paketi.timer`, 3 saatte bir; değişmeyen dosya yeniden inmez). İndirme, programın imajında ve
  kutuların kullanıcısıyla (10001) çalışır: dosyalar yalnız sahibine açık yazılır.
- `guncelle`: son sürümün imajını hazırlar. Yeni imaj önce boş bir klasörle, ağsız denenir; açılmazsa eskisi kullanılmayı sürdürür.
- `bakim`: her gece `guncelle`, sonra kapıyı ve kutuları yeniler. Kutu tek tek durdurulur, yedeği alınır, yeni imajla açılır (~10 sn).
  Test çalıştıran kutuya dokunulmaz, biraz sonra yeniden bakılır. İlk açılamayan kutuda durulur: ötekiler eski sürümde kalır.

Kök yetkisiyle çalışan bu dosyalar kendiliğinden güncellenmez; değişmişse günlüğe yazılır ve kur.sh yeniden çalıştırılır.
"""

import argparse
import fcntl
import os
import re
import shutil
import sys
import time
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

SITE = Path(__file__).resolve().parent
sys.path.insert(0, str(SITE))  # `python3 -I` betiğin klasörünü aramaz; klasör yalnız köke aittir
from kutu_ac import GATE, OWNER, docker, existing_boxes, join_gate, run  # noqa: E402

IMAGE, CANDIDATE = "adiutorius", "adiutorius:aday"
ADDRESS = "https://app.velmast.com"
REF = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]*")
LONG = 3600
KEEP_DAYS = 7
MIN_FREE = 8 * 10**9
BUSY_PERCENT = 15.0
ROUNDS = 6
ASK = "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/robots.txt', timeout=8)"
SKIPPED = ("./depo", "./fiyatlar")  # yeniden inen fiyat verisi


def download_pack(root: Path) -> None:
    key = root / "gizli" / "veri_anahtari"
    if not key.is_file():
        raise RuntimeError("veri anahtarı yok: kur.sh anahtar veri")
    docker("rm", "--force", "veri-paketi")
    print(docker("run", "--rm", "--name", "veri-paketi", "--user", f"{OWNER}:{OWNER}", "--read-only", "--cap-drop", "ALL",
                 "--security-opt", "no-new-privileges:true", "--memory", "1g", "--pids-limit", "64", "--tmpfs", "/tmp:size=64m,mode=1777",
                 "--workdir", "/tmp", "--volume", f"{root / 'paket'}:/paket", "--volume", f"{key}:/run/secrets/veri_anahtari:ro", IMAGE,
                 "python", "-m", "vela.data.pack_sync", "--klasor", "/paket", "--anahtar-dosyasi", "/run/secrets/veri_anahtari",
                 timeout=LONG).strip())


def wait_ready(name: str, seconds: float = 120) -> None:
    deadline = time.monotonic() + seconds
    while True:
        try:
            docker("exec", name, "python", "-c", ASK, timeout=30)
            return
        except RuntimeError as error:
            if time.monotonic() > deadline:
                raise RuntimeError(f"{name} açılmadı: {error}") from None
            time.sleep(2)


def installed_commit() -> str:
    try:
        return docker("image", "inspect", IMAGE, "--format", '{{index .Config.Labels "surum"}}').strip()
    except RuntimeError:  # ilk kurulum
        return ""


def update(repo: Path) -> None:
    def git(*args: str) -> str:
        return run("git", "-C", str(repo), *args, timeout=LONG).strip()

    git("fetch", "--quiet", "--force", "--tags", "--prune", "origin")
    ref = os.environ.get("SURUM") or git("for-each-ref", "--sort=-creatordate", "--count=1", "--format=%(refname:short)", "refs/tags/v*")
    if not REF.fullmatch(ref):
        raise RuntimeError(f"sürüm adı geçersiz: {ref!r}")
    commit = git("rev-parse", "--verify", f"{ref}^{{commit}}")
    if commit == installed_commit():
        print(f"Program güncel: {ref}")
        return
    git("checkout", "--quiet", "--force", "--detach", commit)
    try:
        docker("build", "--quiet", "--pull", "--file", str(repo / "bulut" / "site" / "Dockerfile"), "--label", f"surum={commit}",
               "--build-arg", f"SURUM={commit} {git('log', '-1', '--format=%cs')}", "--tag", CANDIDATE, str(repo), timeout=LONG)
        try_candidate()
        docker("tag", CANDIDATE, IMAGE)
    finally:
        docker("rmi", "--force", CANDIDATE)
    print(f"Yeni imaj hazır: {ref}")
    changed = [path.name for path in sorted(SITE.glob("*.*"))
               if (new := repo / "bulut" / "site" / path.name).is_file() and new.read_bytes() != path.read_bytes()]
    if changed:
        print(f"Sunucu dosyaları değişti ({', '.join(changed)}): sudo bash {repo}/bulut/site/kur.sh")


def try_candidate() -> None:
    """Yeni imaj kutunun kısıtlarıyla, boş klasörle ve ağsız açılıyor mu; kapının kodu da yüklenebiliyor mu?"""
    name = "adiutorius-aday"
    docker("rm", "--force", name)
    try:
        docker("run", "--detach", "--name", name, "--network", "none", "--read-only", "--cap-drop", "ALL", "--security-opt",
               "no-new-privileges:true", "--memory", "2500m", "--tmpfs", "/tmp:size=256m,mode=1777", "--tmpfs",
               f"/kisi:size=256m,uid={OWNER},gid={OWNER},mode=700", "--env", f"VELA_WEB_ADRESI={os.environ.get('ADRES') or ADDRESS}", CANDIDATE)
        wait_ready(name)
        docker("exec", name, "python", "-c", "import vela.gate.app")
    finally:
        docker("rm", "--force", name)


def refresh_gate(boxes: set[str]) -> None:
    """Kapı yalnız imajı ya da ayarı değiştiyse yeniden kurulur; o zaman kutuların ağlarından kopar."""
    docker("compose", "-p", GATE, "-f", str(SITE / "kapi-compose.ornek.yml"), "up", "--detach", "--no-build", "--pull", "never",
           "--wait", "--wait-timeout", "120")
    for person in sorted(boxes):
        join_gate(f"kutu-{person}")


def is_running(name: str) -> bool:
    return name in docker("ps", "--format", "{{.Names}}").split()


def is_busy(name: str) -> bool:
    if not is_running(name):
        return False
    use = docker("stats", "--no-stream", "--format", "{{.CPUPerc}}", name).strip().rstrip("%")
    return float(use) > BUSY_PERCENT


def back_up(folder: Path, target: Path) -> None:
    """İçerik kişinindir: tar bağlantıları izlemez, dosya olarak saklar. Yedeği yalnız kök okur (içinde hesap jetonu da vardır)."""
    if not os.path.ismount(folder):
        raise RuntimeError("diski bağlı değil, yedek alınmadı")  # boş yedek, dolu yedeğin yerini tutar sanılmasın
    draft = target.with_name(f".{target.name}")
    try:
        run("tar", "--create", "--gzip", "--file", str(draft), "--one-file-system", "--numeric-owner", "--directory", str(folder),
            *(f"--exclude={name}" for name in SKIPPED), ".", timeout=LONG)
        draft.rename(target)
    finally:
        draft.unlink(missing_ok=True)


def clean_backups(folder: Path, today: date) -> None:
    """7 günden eskiler gider; disk doluyorsa en eskiden başlanır ama son gün hep kalır."""
    days = []
    for path in folder.iterdir():
        try:
            days.append((date.fromisoformat(path.name), path))
        except ValueError:
            continue
    days.sort()
    while len(days) > 1 and (days[0][0] <= today - timedelta(days=KEEP_DAYS) or shutil.disk_usage(folder).free < MIN_FREE):
        shutil.rmtree(days.pop(0)[1])


def renew_box(root: Path, person: str, day: Path, report: Callable[[str, Exception], None]) -> None:
    """Yedeği alınamayan kutu da açılır (yalnız yazılır). Açılamazsa hata çağırana gider."""
    name = f"kutu-{person}"
    running = is_running(name)  # elle durdurulmuş kutunun yedeği alınır, kendisi açılmaz
    if running:
        docker("stop", "-t", "30", name)
    try:
        back_up(root / "kisiler" / person, day / f"{person}.tar.gz")
    except (OSError, RuntimeError) as error:
        report(f"yedek {person}", error)
    if running:
        docker("compose", "-p", name, "-f", str(SITE / "docker-compose.ornek.yml"), "up", "--detach", "--no-build", "--pull", "never",
               "--force-recreate", KISI=person)
        join_gate(name)
        wait_ready(name)


def renew_boxes(root: Path, wait: float, report: Callable[[str, Exception], None]) -> None:
    today = datetime.now(UTC).date()
    backups = root / "yedekler"
    backups.mkdir(mode=0o700, exist_ok=True)
    clean_backups(backups, today)
    day = backups / today.isoformat()
    day.mkdir(mode=0o700, exist_ok=True)
    waiting = sorted(existing_boxes())
    for turn in range(ROUNDS):
        if turn and waiting:
            time.sleep(wait)
        for person in list(waiting):
            # Kutu açma görevi aynı kilidi kullanır: yedeği alınan kutuyu o sırada açmasın.
            with open(root / ".kutu-ac.kilit", "w") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX)
                try:
                    if is_busy(f"kutu-{person}"):
                        continue
                    waiting.remove(person)
                    renew_box(root, person, day, report)
                    print(f"Kutu yenilendi: {person}")
                except (OSError, ValueError, RuntimeError) as error:
                    report(f"kutu {person}", error)
                    return  # yeni sürüm bozuksa ötekiler eskisinde kalsın
    for person in waiting:
        print(f"Kutu gece boyunca çalıştı, yarına kaldı: {person}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Sunucunun veri, güncelleme ve yedek işleri")
    parser.add_argument("is_adi", choices=("paket", "guncelle", "bakim"))
    parser.add_argument("--kok", type=Path, default=Path("/srv/adiutorius"))
    parser.add_argument("--depo", type=Path, default=Path("/opt/adiutorius/depo"))
    parser.add_argument("--bekle", type=float, default=1200, help="çalışan kutuya yeniden bakmadan önceki saniye")
    args = parser.parse_args()
    os.umask(0o077)
    failed = []

    def report(step: str, error: Exception) -> None:
        failed.append(step)
        print(f"Olmadı: {step}: {error}", file=sys.stderr, flush=True)

    steps = {"paket": [("veri paketi", lambda: download_pack(args.kok))],
             "guncelle": [("güncelleme", lambda: update(args.depo))],
             "bakim": [("güncelleme", lambda: update(args.depo)),
                       ("kapı", lambda: refresh_gate(existing_boxes())),
                       ("kutular", lambda: renew_boxes(args.kok, args.bekle, report)),
                       ("temizlik", lambda: docker("image", "prune", "--force")),
                       ("temizlik", lambda: docker("builder", "prune", "--force", "--filter", "until=168h"))]}[args.is_adi]
    for step, work in steps:
        try:
            work()
        except (OSError, ValueError, RuntimeError) as error:
            report(step, error)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
