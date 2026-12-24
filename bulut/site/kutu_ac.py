#!/usr/bin/python3
"""Kutu açma görevi (G-1327): kapının yazdığı istek dosyaları için kişinin klasörünü ve kutusunu açar.

Sunucuda kök kullanıcıyla, `kutu-ac.timer` ile çalışır; kurulum: KURULUM.md. Yalnız standart kütüphaneyi kullanır.

- Girdisi yalnız istek dosyalarının ADIDIR (hesabın kimliği); içleri okunmaz. İnternete bakan kapı bu klasöre yazabildiği için
  ad burada yeniden denetlenir ve klasörün yerine konmuş bir bağlantı izlenmez.
- Kişinin klasörü bir kez, boşken hazırlanır. Sonra içi kişinindir: kök kullanıcı orada hiçbir şey açmaz, sahibini değiştirmez.
- Sınırlar (bellek, işlemci, yetki, ağ) `docker-compose.ornek.yml`dedir. Kapalı kutu ya da ağı kopmuş kutu da böyle açılır.
- En çok `MAX_BOXES` kutu açılır. Yer yoksa `yer-yok/<kimlik>` dosyası yazılır; kapı kişiye "yer yok" sayfasını gösterir.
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


def docker(*args: str, **settings: str) -> str:
    """Docker komutunun çıktısı. Kabuk yoktur; komut yalnız gereken ortam ayarlarını görür."""
    env = {name: os.environ[name] for name in ("PATH", "HOME", "ADRES") if name in os.environ} | settings
    try:
        result = subprocess.run(["docker", *args], env=env, capture_output=True, text=True, timeout=TIMEOUT)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise RuntimeError(f"docker {args[0]}: {error}") from None
    if result.returncode:
        raise RuntimeError(f"docker {args[0]}: {result.stderr.strip()[-500:]}")
    return result.stdout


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
    for path in (draft, draft / "depo", draft / "depo" / "paket"):
        path.mkdir(mode=0o700)
        os.chown(path, owner, owner if os.geteuid() == 0 else -1)
    draft.rename(folder)


def open_box(people: Path, person: str, owner: int) -> None:
    prepare_folder(people, person, owner)
    name = f"kutu-{person}"
    docker("compose", "-p", name, "-f", str(COMPOSE), "up", "--detach", "--no-build", "--pull", "never",
           "--no-recreate", KISI=person)  # çalışan kutu yeni sürüm için yarıda kesilmez
    networks = json.loads(docker("inspect", "--type", "container", "--format", "{{json .NetworkSettings.Networks}}", GATE))
    if name not in networks:  # yeni kutu ya da kapı yeniden kurulmuş
        docker("network", "connect", name, GATE)


def handle(root: Path, requests: int, owner: int) -> bool:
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
            if person in boxes or len(boxes) < MAX_BOXES:
                boxes.add(person)  # açılması yarıda kalan da yer tutar
                open_box(people, person, owner)
                (full / person).unlink(missing_ok=True)
                print(f"Kutu açık: {person}")
            else:
                (full / person).touch()
                print(f"Yer yok ({MAX_BOXES} kutu): {person}")
            os.unlink(person, dir_fd=requests)
        except (OSError, ValueError, RuntimeError) as error:  # istek durur, sonraki çalışmada yeniden denenir
            done = False
            print(f"Kutu açılamadı: {person}: {error}", file=sys.stderr)
    return done


def main() -> int:
    parser = argparse.ArgumentParser(description="Bekleyen kişilerin kutularını açar")
    parser.add_argument("--kok", type=Path, default=Path("/srv/adiutorius"))
    parser.add_argument("--sahip", type=int, default=OWNER)
    args = parser.parse_args()
    os.umask(0o022)
    try:
        with open(args.kok / ".kutu-ac.kilit", "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)  # elle çalıştırılan ikinci kopya sınırı aşmasın
            requests = os.open(args.kok / "kapi" / "istek", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            try:
                return 0 if handle(args.kok, requests, args.sahip) else 1
            finally:
                os.close(requests)
    except (OSError, RuntimeError) as error:
        print(f"Kutu açma görevi çalışamadı: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
