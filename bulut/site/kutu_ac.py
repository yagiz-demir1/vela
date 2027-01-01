#!/usr/bin/python3
"""Kutu açma görevi (G-1327): kapının yazdığı istek dosyaları için kişinin klasörünü ve kutusunu açar.

Sunucuda kök kullanıcıyla, `kutu-ac.timer` ile çalışır; kurulum: KURULUM.md. Yalnız standart kütüphaneyi kullanır.

- Girdisi yalnız istek dosyalarının ADIDIR (hesabın kimliği); içleri okunmaz. İnternete bakan kapı bu klasöre yazabildiği için
  ad burada yeniden denetlenir ve klasörün yerine konmuş bir bağlantı izlenmez.
- Kişinin klasörü bir kez, boşken hazırlanır. Sonra içi kişinindir: kök kullanıcı orada hiçbir şey açmaz, sahibini değiştirmez.
- Klasör, kişiye ait `DISK_GB` büyüklüğünde bir disk dosyasıdır (`diskler/<kimlik>.img`, G-1350): dolduran yalnız kendi kutusunu
  doldurur. Yeri baştan ayrılır. Sunucu açılırken Docker'dan önce `--bagla` ile bağlanır (`kisi-diskleri.service`).
- Sınırlar (bellek, işlemci, yetki, ağ) `docker-compose.ornek.yml`dedir. Kapalı kutu ya da ağı kopmuş kutu da böyle açılır.
- En çok `MAX_BOXES` kutu açılır. Kutu ya da disk için yer yoksa `yer-yok/<kimlik>` dosyası yazılır; kapı kişiye "yer yok" sayfasını gösterir.
"""

import argparse
import fcntl
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

MAX_BOXES = 8
PERSON = re.compile(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}")  # kapıdaki kuralla aynı (`vela.gate.session.USER`)
COMPOSE = Path(__file__).resolve().with_name("docker-compose.ornek.yml")
GATE = "kapi"
OWNER = 10001  # kutunun kullanıcısı (Dockerfile)
TIMEOUT = 300
DISK_GB = 5
RESERVE_GB = 10  # yeni disk açıldıktan sonra sunucuda en az bu kadar boş yer kalır (imaj, günlük, yedek)


class NoRoom(RuntimeError):
    """Yeni kişinin diski sunucuya sığmıyor."""


def run(*args: str, ok: tuple[int, ...] = (0,), timeout: float = TIMEOUT, **settings: str) -> str:
    """Komutun çıktısı. Kabuk yoktur; komut yalnız gereken ortam ayarlarını görür."""
    env = {name: os.environ[name] for name in ("PATH", "HOME", "ADRES") if name in os.environ} | settings
    label = " ".join(args[:2])
    try:
        result = subprocess.run(args, env=env, capture_output=True, text=True, errors="replace", timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise RuntimeError(f"{label}: {error}") from None
    if result.returncode not in ok:
        raise RuntimeError(f"{label}: {(result.stderr.strip() or result.stdout.strip())[-500:]}")
    return result.stdout


def docker(*args: str, timeout: float = TIMEOUT, **settings: str) -> str:
    return run("docker", *args, timeout=timeout, **settings)


def existing_boxes() -> set[str]:
    """Kutusu olanlar; duran kutular da yer tutar."""
    names = docker("ps", "--all", "--format", "{{.Names}}").split()
    return {name.removeprefix("kutu-") for name in names if name.startswith("kutu-") and PERSON.fullmatch(name[5:])}


def prepare_folder(people: Path, person: str, owner: int) -> None:
    folder = people / person
    if folder.is_symlink():
        raise RuntimeError("kişinin klasörü bir bağlantı")
    if folder.exists():
        return
    # Önce yan adda hazırlanır: görev yarıda kesilirse eksik klasör kişinin klasörü sanılmasın.
    draft = people / f".yeni-{person}"
    if draft.exists():
        shutil.rmtree(draft)  # kutu bunu hiç görmedi, içi görevindir
    draft.mkdir()
    fill(draft, owner)
    draft.rename(folder)


def fill(folder: Path, owner: int) -> None:
    """Boş klasörü kişinin yapar; `depo/paket` önceden açılmazsa Docker onu kök kullanıcıyla açar."""
    for path in (folder / "depo", folder / "depo" / "paket"):
        path.mkdir()
    for path in (folder, folder / "depo", folder / "depo" / "paket"):
        os.chown(path, owner, owner if os.geteuid() == 0 else -1)
        path.chmod(0o700)


def make_disk(image: Path, owner: int, size_gb: int) -> None:
    if shutil.disk_usage(image.parent).free < (size_gb + RESERVE_GB) * 10**9:
        raise NoRoom("sunucuda yeni disk için yer yok")
    draft, mount = image.with_name(f".yeni-{image.name}"), image.with_name(".hazirlik")
    if os.path.ismount(mount):  # önceki çalışma yarıda kesilmiş
        run("umount", str(mount))
    mount.mkdir(exist_ok=True)
    draft.unlink(missing_ok=True)
    try:
        with open(draft, "xb") as file:
            os.fchmod(file.fileno(), 0o600)
            os.posix_fallocate(file.fileno(), 0, size_gb * 10**9)
        run("mkfs.ext4", "-q", "-F", "-m", "0", "-E", "nodiscard", str(draft))  # discard, ayrılan yeri geri verirdi
        run("mount", "-o", "loop,nodev,nosuid,noexec", str(draft), str(mount))
        try:
            (mount / "lost+found").rmdir()
            fill(mount, owner)
        finally:
            run("umount", str(mount))
        draft.rename(image)
    finally:
        draft.unlink(missing_ok=True)


def attach_disk(root: Path, person: str, owner: int, size_gb: int) -> None:
    """Kişinin diskini klasörüne bağlar; yoksa önce açar."""
    folder, disks = root / "kisiler" / person, root / "diskler"
    if folder.is_symlink():
        raise RuntimeError("kişinin klasörü bir bağlantı")
    if os.path.ismount(folder):
        return
    if folder.exists() and any(folder.iterdir()):
        raise RuntimeError("kişinin klasörü disk dosyasında değil")  # üstüne bağlanırsa kayıtları görünmez olur
    disks.mkdir(mode=0o700, exist_ok=True)
    image = disks / f"{person}.img"
    if not image.exists():
        make_disk(image, owner, size_gb)
    folder.mkdir(mode=0o700, exist_ok=True)
    # Disk bağlı değilken Docker bu klasöre bir şey açamaz: kutu boş kayıtlarla başlamak yerine hiç başlamaz.
    run("chattr", "+i", str(folder))
    run("e2fsck", "-p", str(image), ok=(0, 1))  # 1: küçük bir bozukluk düzeltildi
    run("mount", "-o", "loop,nodev,nosuid,noexec", str(image), str(folder))


def attach_all(root: Path, owner: int, size_gb: int) -> bool:
    """Sunucu açılırken: var olan diskler. Bozuk bir disk ötekileri durdurmaz."""
    done = True
    for image in sorted((root / "diskler").glob("*.img")):
        if PERSON.fullmatch(image.stem):
            try:
                attach_disk(root, image.stem, owner, size_gb)
            except (OSError, RuntimeError) as error:
                done = False
                print(f"Disk bağlanamadı: {image.stem}: {error}", file=sys.stderr)
    return done


def join_gate(name: str) -> None:
    networks = json.loads(docker("inspect", "--type", "container", "--format", "{{json .NetworkSettings.Networks}}", GATE))
    if name not in networks:  # yeni kutu ya da kapı yeniden kurulmuş
        docker("network", "connect", name, GATE)


def open_box(root: Path, person: str, owner: int, disk_gb: int) -> None:
    if disk_gb:
        attach_disk(root, person, owner, disk_gb)
    else:
        prepare_folder(root / "kisiler", person, owner)
    name = f"kutu-{person}"
    docker("compose", "-p", name, "-f", str(COMPOSE), "up", "--detach", "--no-build", "--pull", "never",
           "--no-recreate", KISI=person)  # çalışan kutu yeni sürüm için yarıda kesilmez
    join_gate(name)


def handle(root: Path, requests: int, owner: int, disk_gb: int) -> bool:
    """`requests`: istek klasörünün açık tanıtıcısı. Döner: hepsi işlendi mi."""
    asked = sorted(name for name in os.listdir(requests) if PERSON.fullmatch(name))
    if not asked:
        return True
    people, full = root / "kisiler", root / "yer-yok"
    for folder in (people, full):
        folder.mkdir(exist_ok=True)
    boxes, done = existing_boxes(), True
    for person in asked:
        try:
            try:
                if person not in boxes and len(boxes) >= MAX_BOXES:
                    raise NoRoom(f"{MAX_BOXES} kutu")
                boxes.add(person)  # açılması yarıda kalan da yer tutar
                open_box(root, person, owner, disk_gb)
                (full / person).unlink(missing_ok=True)
                print(f"Kutu açık: {person}")
            except NoRoom as reason:
                (full / person).touch()
                print(f"Yer yok ({reason}): {person}")
            os.unlink(person, dir_fd=requests)
        except (OSError, ValueError, RuntimeError) as error:  # istek durur, sonraki çalışmada yeniden denenir
            done = False
            print(f"Kutu açılamadı: {person}: {error}", file=sys.stderr)
    return done


def main() -> int:
    parser = argparse.ArgumentParser(description="Bekleyen kişilerin kutularını açar")
    parser.add_argument("--kok", type=Path, default=Path("/srv/adiutorius"))
    parser.add_argument("--sahip", type=int, default=OWNER)
    parser.add_argument("--disk-gb", type=int, default=DISK_GB, help="0: disk dosyası açılmaz, klasör sınırsızdır")
    parser.add_argument("--bagla", action="store_true", help="yalnız var olan diskleri bağlar (sunucu açılırken)")
    args = parser.parse_args()
    os.umask(0o022)
    try:
        with open(args.kok / ".kutu-ac.kilit", "w") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)  # elle çalıştırılan ikinci kopya sınırı aşmasın
            except BlockingIOError:  # gece bakımı bir kutuyu yeniliyor; istek sonraki çalışmada işlenir
                print("Başka bir kopya çalışıyor")
                return 0
            if args.bagla:
                return 0 if attach_all(args.kok, args.sahip, args.disk_gb) else 1
            requests = os.open(args.kok / "kapi" / "istek", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            try:
                return 0 if handle(args.kok, requests, args.sahip, args.disk_gb) else 1
            finally:
                os.close(requests)
    except (OSError, RuntimeError) as error:
        print(f"Kutu açma görevi çalışamadı: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
