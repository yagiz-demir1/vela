#!/usr/bin/python3
"""Sunucunun kendi işleri (G-1351, G-1352). Kök kullanıcıyla, zamanlayıcılarla çalışır; kurulum: KURULUM.md.

- `paket`: veri paketini indirir (`veri-paketi.timer`, 3 saatte bir; değişmeyen dosya yeniden inmez). İndirme, programın imajında ve
  kutuların kullanıcısıyla (10001) çalışır: dosyalar yalnız sahibine açık yazılır.
- `guncelle`: son sürümün imajını hazırlar. Yeni imajın kutusu ve kapısı önce boş klasörle, ağsız denenir; açılmazsa eskisi kalır.
- `bakim`: her gece `guncelle`, sonra kapıyı ve kutuları yeniler. Kutu tek tek durdurulur, yedeği alınır, yeni imajla açılır (~10 sn).
  İşlemciyi kullanan kutuya dokunulmaz, biraz sonra yeniden bakılır. Yeni sürümle kapı ya da ilk iki kutu açılmazsa eski imaja
  dönülür. Tek kişinin bozuk kutusu ötekilerin yedeğini ve güncellemesini durdurmaz.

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

IMAGE, CANDIDATE, PREVIOUS = "adiutorius", "adiutorius:aday", "adiutorius:onceki"
GATE_USER = 10002  # kapi-compose.ornek.yml
ADDRESS = "https://app.velmast.com"
MAIN = "refs/remotes/origin/main"
REF = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]*")
LONG = 3600
KEEP_DAYS = REBUILD_DAYS = 7
MIN_FREE = 8 * 10**9
BACKUP_TIMEOUT = 900
BUSY_PERCENT = 5.0
SAMPLES, SAMPLE_WAIT = 5, 10.0  # veri bekleyen test tek bakışta boşta görünür
ROUNDS = 6
ASK = "import urllib.request; urllib.request.urlopen('http://127.0.0.1:{port}/robots.txt', timeout=8)"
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


def wait_ready(name: str, port: int = 8000, seconds: float = 120) -> None:
    deadline = time.monotonic() + seconds
    while True:
        try:
            docker("exec", name, "python", "-c", ASK.format(port=port), timeout=30)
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


def image_id(name: str) -> str:
    return docker("image", "inspect", name, "--format", "{{.Id}}").strip()


def is_old() -> bool:
    """Yeni sürüm çıkmasa da taban imajının güvenlik güncellemeleri alınsın."""
    made = docker("image", "inspect", IMAGE, "--format", "{{.Created}}").strip()
    return datetime.fromisoformat(made[:10]).date() <= datetime.now(UTC).date() - timedelta(days=REBUILD_DAYS)


def update(root: Path, repo: Path) -> bool:
    """Döner: imaj değişti mi (eskisi `PREVIOUS` adıyla durur)."""
    def git(*args: str) -> str:
        return run("git", "-C", str(repo), *args, timeout=LONG).strip()

    git("fetch", "--quiet", "--force", "--tags", "--prune", "origin")
    # Etiketin tarihine bakılmaz: sıra ana dalın kendi sırasıdır.
    ref = os.environ.get("SURUM") or git("describe", "--tags", "--abbrev=0", "--first-parent", "--match", "v*", MAIN)
    if not REF.fullmatch(ref):
        raise RuntimeError(f"sürüm adı geçersiz: {ref!r}")
    commit = git("rev-parse", "--verify", f"{ref}^{{commit}}")
    try:
        git("merge-base", "--is-ancestor", commit, MAIN)
    except RuntimeError:
        raise RuntimeError(f"{ref} ana dalda değil, kurulmadı") from None
    if commit == installed_commit() and not is_old():
        print(f"Program güncel: {ref}")
        return False
    git("checkout", "--quiet", "--force", "--detach", commit)
    try:
        docker("build", "--quiet", "--pull", "--file", str(repo / "bulut" / "site" / "Dockerfile"), "--label", f"surum={commit}",
               "--build-arg", f"SURUM={commit} {git('log', '-1', '--format=%cs')}", "--tag", CANDIDATE, str(repo), timeout=LONG)
        if commit == installed_commit() and image_id(CANDIDATE) == image_id(IMAGE):
            print(f"Program ve taban imajı güncel: {ref}")
            return False
        try_candidate(root)
        first = not installed_commit()
        if not first:
            docker("tag", IMAGE, PREVIOUS)
        docker("tag", CANDIDATE, IMAGE)
    finally:
        docker("rmi", "--force", CANDIDATE)
    print(f"Yeni imaj hazır: {ref}")
    changed = [path.name for path in sorted(SITE.glob("*.*"))
               if (new := repo / "bulut" / "site" / path.name).is_file() and new.read_bytes() != path.read_bytes()]
    if changed:
        print(f"Sunucu dosyaları değişti ({', '.join(changed)}): önce fark (diff -ru {SITE} {repo}/bulut/site), sonra "
              f"sudo bash {repo}/bulut/site/kur.sh")
    return not first


def try_candidate(root: Path) -> None:
    """Yeni imajın kutusu ve kapısı kendi kısıtlarıyla, boş klasörle ve ağsız açılıyor mu?"""
    address = f"VELA_WEB_ADRESI={os.environ.get('ADRES') or ADDRESS}"
    key = "/run/secrets/kapi_anahtari"
    trials = (("adiutorius-aday", 8000, ("--tmpfs", f"/kisi:size=256m,uid={OWNER},gid={OWNER},mode=700", CANDIDATE)),
              ("adiutorius-aday-kapi", 8080, (
                  "--user", f"{GATE_USER}:{GATE_USER}", "--tmpfs", f"/kapi:size=16m,uid={GATE_USER},gid={GATE_USER},mode=700",
                  "--tmpfs", "/yer-yok:size=1m", "--volume", f"{root / 'gizli' / 'kapi_anahtari'}:{key}:ro",
                  "--env", f"VELA_KAPI_ANAHTAR_DOSYASI={key}", "--env", "VELA_KAPI_KLASORU=/kapi", "--env", "VELA_KAPI_YER_YOK=/yer-yok",
                  "--env", "VELA_KAPI_TUNEL=127.0.0.1", CANDIDATE, "python", "-m", "vela.gate", "--adres", "0.0.0.0", "--port", "8080")))
    for name, port, options in trials:
        docker("rm", "--force", name)
        try:
            docker("run", "--detach", "--name", name, "--network", "none", "--read-only", "--cap-drop", "ALL", "--security-opt",
                   "no-new-privileges:true", "--memory", "2500m", "--tmpfs", "/tmp:size=256m,mode=1777", "--env", address, *options)
            wait_ready(name, port)
        finally:
            docker("rm", "--force", name)


def refresh_gate(boxes: set[str], updated: bool) -> bool:
    """Kapı yalnız imajı ya da ayarı değiştiyse yeniden kurulur; o zaman kutuların ağlarından kopar. Döner: yeni imaj kullanımda mı."""
    def start() -> None:
        docker("compose", "-p", GATE, "-f", str(SITE / "kapi-compose.ornek.yml"), "up", "--detach", "--no-build", "--pull", "never",
               "--wait", "--wait-timeout", "120")

    try:
        start()
    except RuntimeError as error:
        if not updated:
            raise
        docker("tag", PREVIOUS, IMAGE)
        start()
        updated = False
        raise RuntimeError(f"yeni sürümle açılmadı, eskisine dönüldü: {error}") from None
    finally:
        for person in sorted(boxes):
            try:
                join_gate(f"kutu-{person}")
            except RuntimeError as error:  # kişi siteyi açınca kutu açma görevi yeniden dener
                print(f"Kutu kapıya bağlanamadı: {person}: {error}", file=sys.stderr)
    return updated


def is_running(name: str) -> bool:
    return name in docker("ps", "--format", "{{.Names}}").split()


def is_busy(name: str) -> bool:
    if not is_running(name):
        return False
    for turn in range(SAMPLES):
        if turn:
            time.sleep(SAMPLE_WAIT)
        try:
            use = float(docker("stats", "--no-stream", "--format", "{{.CPUPerc}}", name).strip().rstrip("%"))
        except ValueError:  # durmadan yeniden başlayan kutu: "--"
            continue
        if use > BUSY_PERCENT:
            return True
    return False


def back_up(folder: Path, target: Path) -> None:
    """İçerik kişinindir: tar bağlantıları izlemez, dosya olarak saklar. Yedeği yalnız kök okur (içinde hesap jetonu da vardır)."""
    if not os.path.ismount(folder):
        raise RuntimeError("diski bağlı değil, yedek alınmadı")  # boş yedek, dolu yedeğin yerini tutar sanılmasın
    need = shutil.disk_usage(folder).used + MIN_FREE
    clean_backups(target.parent.parent, datetime.now(UTC).date(), need)
    if shutil.disk_usage(target.parent.parent).free < need:
        raise RuntimeError("sunucuda yedek için yer yok")
    target.parent.mkdir(mode=0o700, exist_ok=True)
    draft = target.with_name(f".{target.name}")
    try:
        # Seyrek dosya az yer tutup terabaytlarca görünebilir: delikler okunmaz.
        run("tar", "--create", "--gzip", "--sparse", "--file", str(draft), "--one-file-system", "--numeric-owner", "--directory",
            str(folder), *(f"--exclude={name}" for name in SKIPPED), ".", timeout=BACKUP_TIMEOUT)
        draft.chmod(0o600)
        draft.rename(target)
    finally:
        draft.unlink(missing_ok=True)


def clean_backups(folder: Path, today: date, need: int = MIN_FREE) -> None:
    """7 günden eski yedekler gider; yer `need`den azsa en eskiden başlanır. Her kişinin son yedeği hep kalır."""
    archives = []
    for path in folder.glob("*/*.tar.gz"):
        try:
            archives.append((date.fromisoformat(path.parent.name), path))
        except ValueError:
            continue
    archives.sort()
    newest = {path.name: path for _, path in archives}
    for day, path in archives:
        if path != newest[path.name] and (day <= today - timedelta(days=KEEP_DAYS) or shutil.disk_usage(folder).free < need):
            path.unlink()
            if not any(path.parent.iterdir()):
                path.parent.rmdir()


def start_box(name: str, person: str) -> None:
    docker("compose", "-p", name, "-f", str(SITE / "docker-compose.ornek.yml"), "up", "--detach", "--no-build", "--pull", "never",
           "--force-recreate", KISI=person)
    join_gate(name)
    wait_ready(name)


def renew_box(root: Path, person: str, day: Path, report: Callable[[str, Exception], None]) -> bool:
    """Yedeği alınamayan kutu da açılır (yalnız yazılır). Açılamazsa hata çağırana gider. Döner: kutu açıldı mı."""
    name = f"kutu-{person}"
    running = is_running(name)  # elle durdurulmuş kutunun yedeği alınır, kendisi açılmaz
    if running:
        docker("stop", "-t", "30", name)
    try:
        back_up(root / "kisiler" / person, day / f"{person}.tar.gz")
    except (OSError, RuntimeError) as error:
        report(f"yedek {person}", error)
    if running:
        start_box(name, person)
    return running


def renew_boxes(root: Path, wait: float, updated: bool, report: Callable[[str, Exception], None]) -> None:
    today = datetime.now(UTC).date()
    backups = root / "yedekler"
    backups.mkdir(mode=0o700, exist_ok=True)
    clean_backups(backups, today)
    waiting, broken = sorted(existing_boxes()), []
    unproven = updated  # yeni imajla henüz hiçbir kutu açılmadı
    for turn in range(ROUNDS):
        if turn and waiting:
            time.sleep(wait)
        for person in list(waiting):
            try:
                if is_busy(f"kutu-{person}"):
                    continue
            except RuntimeError as error:
                report(f"kutu {person}", error)
            waiting.remove(person)
            # Kutu açma görevi aynı kilidi kullanır: yedeği alınan kutuyu o sırada açmasın.
            with open(root / ".kutu-ac.kilit", "w") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX)
                try:
                    if renew_box(root, person, backups / today.isoformat(), report):
                        unproven = False
                        print(f"Kutu yenilendi: {person}")
                except (OSError, RuntimeError) as error:
                    report(f"kutu {person}", error)
                    broken.append(person)
                if unproven and broken and (len(broken) == 2 or not waiting):
                    unproven = False
                    report("yeni sürüm", RuntimeError("kutular açılmadı, eski imaja dönülüyor"))
                    docker("tag", PREVIOUS, IMAGE)
                    for again in broken:
                        try:
                            start_box(f"kutu-{again}", again)
                        except RuntimeError as error:
                            report(f"kutu {again}", error)
    for person in waiting:
        print(f"Kutu gece boyunca çalıştı, yarına kaldı: {person}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Sunucunun veri, güncelleme ve yedek işleri")
    parser.add_argument("is_adi", choices=("paket", "guncelle", "bakim"))
    parser.add_argument("--kok", type=Path, default=Path("/srv/adiutorius"))
    parser.add_argument("--depo", type=Path, default=Path("/opt/adiutorius/depo"))
    parser.add_argument("--bekle", type=float, default=1200, help="çalışan kutuya yeniden bakmadan önceki saniye")
    args = parser.parse_args()
    os.umask(0o022)  # güncellenen dosyaları imajın içinde 10001 okur
    failed, updated = [], False

    def report(name: str, error: Exception) -> None:
        failed.append(name)
        print(f"Olmadı: {name}: {error}", file=sys.stderr, flush=True)

    def step(name: str, work: Callable, *values):
        try:
            return work(*values)
        except (OSError, ValueError, RuntimeError) as error:
            report(name, error)
            return None

    if args.is_adi == "paket":
        step("veri paketi", download_pack, args.kok)
    else:
        updated = bool(step("güncelleme", update, args.kok, args.depo))
    if args.is_adi == "bakim":
        updated = bool(step("kapı", lambda: refresh_gate(existing_boxes(), updated)))
        step("kutular", renew_boxes, args.kok, args.bekle, updated, report)
        step("temizlik", docker, "image", "prune", "--force")
        step("temizlik", docker, "builder", "prune", "--force", "--filter", "until=168h")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
