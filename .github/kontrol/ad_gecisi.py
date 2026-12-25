"""Gerçek geçiş denemesi (G-1335, G-1542): yayımlanmış Adiutorius.exe'den bu derlemeye (Velmast) elle indirerek geçilir.

Sadece GitHub'ın Windows makinesinde çalışır (`windows-exe.yml`, öneride): hosts dosyasını ve sertifika deposunu
değiştirir. Eski programın koduna dokunulmaz; o `api.github.com`'a sorduğunu sanır, cevabı buradaki sunucu verir:
"son sürüm"de gerçek sürümdeki gibi yalnız `Velmast.exe` vardır. Önce bakılır: eski program bir şey indirmez, olduğu gibi
çalışır ve kendini güncel sanır. Sonra kullanıcı gibi indirilen `Velmast.exe` açılır ve bakılır: yalnız Velmast açık ve
kurulu, kayıtlar yeni klasörde, eski klasör yok, kısayollar ve Windows listesi yeni programda.
"""

from __future__ import annotations

import hashlib
import http.server
import json
import os
import shutil
import ssl
import subprocess
import tempfile
import threading
import time
import urllib.request
import winreg
from datetime import UTC, datetime
from pathlib import Path

import psutil

OLD_URL = "https://github.com/yagiz-demir1/vela/releases/download/v2026.12.23-eb8d546/Adiutorius.exe"
NEW_EXE = Path("dist/Velmast.exe").resolve()
LOCAL = Path(os.environ["LOCALAPPDATA"])
START_MENU = Path(os.environ["APPDATA"]) / "Microsoft/Windows/Start Menu/Programs"
PINNED = Path(os.environ["APPDATA"]) / "Microsoft/Internet Explorer/Quick Launch/User Pinned/TaskBar"
HOSTS = Path(os.environ["SystemRoot"]) / "System32/drivers/etc/hosts"
UNINSTALL = r"Software\Microsoft\Windows\CurrentVersion\Uninstall"
HOST = "api.github.com"


def shell(script: str) -> str:
    return subprocess.run(["powershell", "-NoProfile", "-Command", script], check=True, capture_output=True,
                          text=True).stdout.strip()


def link_target(link: Path) -> str:
    return shell(f"(New-Object -ComObject WScript.Shell).CreateShortcut('{link}').TargetPath")


def running(name: str) -> list[psutil.Process]:
    return [process for process in psutil.process_iter(["name"]) if process.info["name"] == name]


def wait_for(what: str, condition, seconds: int):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if result := condition():
            print(f"tamam: {what}", flush=True)
            return result
        time.sleep(1)
    raise AssertionError(f"olmadı ({seconds} sn): {what}")


def server_port() -> int | None:
    for port in range(8000, 8011):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/surum", timeout=2) as response:
                json.loads(response.read())
                return port
        except (OSError, ValueError):
            continue
    return None


def serve_release(folder: Path, requests: list[str]) -> http.server.ThreadingHTTPServer:
    """`https://api.github.com`: son sürümün bilgisi ve dosyası. Gelen istekler `requests`e yazılır."""
    data = NEW_EXE.read_bytes()
    release = json.dumps({"tag_name": "v9999.01.01-deneme", "published_at": datetime.now(UTC).isoformat(), "assets": [
        {"name": "Velmast.exe", "browser_download_url": f"https://{HOST}/dosya/Velmast.exe", "size": len(data),
         "digest": f"sha256:{hashlib.sha256(data).hexdigest()}"}]})

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            print("istek:", self.path, flush=True)
            requests.append(self.path)
            body = data if self.path.startswith("/dosya/") else release.encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 443), Handler)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(folder / "sertifika.pem", folder / "anahtar.pem")
    server.socket = context.wrap_socket(server.socket, server_side=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def make_certificate(folder: Path) -> None:
    openssl = shutil.which("openssl") or r"C:\Program Files\Git\usr\bin\openssl.exe"
    settings = folder / "openssl.cnf"
    settings.write_text(f"[req]\ndistinguished_name=dn\nx509_extensions=ext\nprompt=no\n[dn]\nCN={HOST}\n"
                        f"[ext]\nsubjectAltName=DNS:{HOST}\nbasicConstraints=critical,CA:TRUE\n", encoding="ascii")
    subprocess.run([openssl, "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-config", str(settings),
                    "-keyout", str(folder / "anahtar.pem"), "-out", str(folder / "sertifika.pem")], check=True)


def install_old_program(folder: Path) -> Path:
    """Eski program kullanıcıdaki gibi kurulur: İndirilenler'den açılır, kendini kurar, penceresini açıp kapanır."""
    for path in ("Programs/Velmast", "Programs/Adiutorius", "Programs/Vela", "Velmast", "Adiutorius", "Vela"):
        shutil.rmtree(LOCAL / path, ignore_errors=True)
    (START_MENU / "Velmast.lnk").unlink(missing_ok=True)
    downloaded = folder / "Adiutorius.exe"
    urllib.request.urlretrieve(OLD_URL, downloaded)
    subprocess.run([str(downloaded)], check=True, env={**os.environ, "VELA_KURULUM_TESTI": "1"}, timeout=240)
    installed = LOCAL / "Programs/Adiutorius/Adiutorius.exe"
    log = LOCAL / "Adiutorius/vela_gunluk.txt"
    wait_for("eski program kuruldu ve penceresi açıldı", lambda: installed.is_file() and log.is_file()
             and "PENCERE TESTİ: tamam" in log.read_text(encoding="utf-8", errors="replace"), 240)
    wait_for("eski program kapandı", lambda: not running("Adiutorius.exe"), 60)
    assert (START_MENU / "Adiutorius.lnk").is_file(), "eski kısayol yok: deneme bir şey ölçmez"
    return installed


def close(name: str) -> None:
    for process in running(name):
        subprocess.run(["taskkill", "/PID", str(process.pid)], capture_output=True)
    wait_for(f"{name} kapandı", lambda: not running(name), 60)


def only_from(new: Path) -> bool:
    try:
        return all(Path(process.exe()) == new for process in running("Velmast.exe"))
    except psutil.Error:  # süreç tam o an kapandı
        return False


def check_old_stays(old: Path, new: Path, requests: list[str]) -> None:
    """Sürümde kendi adındaki dosya olmayan eski program: hata vermez, indirmez, "güncel" der (G-1540'ın bilinen sonucu)."""
    subprocess.Popen([str(old)], cwd=old.parent)
    port = wait_for("eski program yeni sürümle de açılıyor", server_port, 240)
    with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/guncelleme", timeout=30) as response:
        answer = json.loads(response.read())
    assert answer == {"durum": "guncel"}, answer
    assert any(path.endswith("/releases/latest") for path in requests), requests  # gerçekten bu sürüme baktı
    assert not any(path.startswith("/dosya/") for path in requests), requests
    assert running("Adiutorius.exe") and old.is_file() and not new.exists()
    close("Adiutorius.exe")
    wait_for("eski programın sunucusu durdu", lambda: not server_port(), 60)


def check(new: Path, marker: Path) -> None:
    processes = running("Velmast.exe")
    assert processes and all(Path(process.exe()) == new for process in processes), processes
    assert not running("Adiutorius.exe")
    for process in processes:  # sonuçlar eski klasöre yazılmasın
        wrong = {key: value for key, value in process.environ().items()
                 if key.startswith("VELA_") and "\\Adiutorius\\" in value}
        # Tek dosyalı exe'nin dış süreci eski ortamı taşır; programı çalıştıran iç süreçte kalmamalı.
        inner = any(parent.pid == process.ppid() for parent in processes)
        assert not (inner and wrong), wrong
    assert (LOCAL / "Velmast" / marker).read_text(encoding="utf-8") == "kayit"
    assert not (LOCAL / "Adiutorius").exists(), list((LOCAL / "Adiutorius").rglob("*"))[:20]


def main() -> None:
    folder = Path(tempfile.mkdtemp())
    old = install_old_program(folder)
    new = LOCAL / "Programs/Velmast/Velmast.exe"
    marker = Path("depo/gecis_isareti.txt")
    (LOCAL / "Adiutorius" / marker).parent.mkdir(parents=True, exist_ok=True)
    (LOCAL / "Adiutorius" / marker).write_text("kayit", encoding="utf-8")
    window_profile = sorted(path.name for path in (LOCAL / "Adiutorius/pencere").iterdir())
    documents = Path(shell("[Environment]::GetFolderPath('MyDocuments')"))
    (documents / "Adiutorius yedekleri").mkdir(parents=True, exist_ok=True)
    (documents / "Adiutorius yedekleri/deneme.zip").write_bytes(b"yedek")
    PINNED.mkdir(parents=True, exist_ok=True)
    pinned = PINNED / "Adiutorius.lnk"
    shell(f"$l = (New-Object -ComObject WScript.Shell).CreateShortcut('{pinned}'); $l.TargetPath = '{old}'; $l.Save()")

    make_certificate(folder)
    subprocess.run(["certutil", "-addstore", "-f", "Root", str(folder / "sertifika.pem")], check=True)
    hosts = HOSTS.read_text(encoding="utf-8")
    requests: list[str] = []
    server = serve_release(folder, requests)
    try:
        HOSTS.write_text(f"{hosts}\n127.0.0.1 {HOST}\n", encoding="utf-8")
        print("Eski program açılıyor; güncellenmemeli ama çalışmalı.", flush=True)
        check_old_stays(old, new, requests)
        print("Kullanıcı indirdiği Velmast.exe'yi açıyor; gerisini program yapmalı.", flush=True)
        downloaded = folder / "Velmast.exe"
        shutil.copy2(NEW_EXE, downloaded)
        subprocess.Popen([str(downloaded)], cwd=folder)
        wait_for("Velmast kuruldu", new.is_file, 240)
        wait_for("Velmast'ın sunucusu çalışıyor", lambda: running("Velmast.exe") and not running("Adiutorius.exe")
                 and server_port(), 240)
        wait_for("indirilen kopya kapandı, kurulu olan açık", lambda: only_from(new), 90)
        wait_for("eski program klasörü kalktı", lambda: not old.parent.exists(), 90)
        port = server_port()
        urllib.request.urlopen(f"http://127.0.0.1:{port}/api/symbols", timeout=30).read()
        time.sleep(10)
        check(new, marker)
        assert window_profile and set(window_profile) <= {path.name for path in (LOCAL / "Velmast/pencere").iterdir()}

        desktop = Path(shell("[Environment]::GetFolderPath('Desktop')"))
        for place in (START_MENU, desktop):
            assert Path(link_target(place / "Velmast.lnk")).name == "Velmast.exe", place
            assert not (place / "Adiutorius.lnk").exists(), place
        assert Path(link_target(pinned)).name == "Velmast.exe", link_target(pinned)
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, UNINSTALL) as key:
            names = [winreg.EnumKey(key, index) for index in range(winreg.QueryInfoKey(key)[0])]
        assert "Velmast" in names and "Adiutorius" not in names, names

        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/yedek", timeout=30) as response:
            backups = json.loads(response.read())
        assert Path(backups["klasor"]).name == "Velmast yedekleri", backups
        assert (documents / "Velmast yedekleri/deneme.zip").read_bytes() == b"yedek"
        close("Velmast.exe")

        print("İkinci açılış (kısayoldaki gibi)", flush=True)
        subprocess.Popen([str(new)], cwd=new.parent)
        wait_for("ikinci açılışta sunucu çalışıyor", server_port, 120)
        check(new, marker)
        close("Velmast.exe")
        print("Ad gecisi calisiyor")
    finally:
        HOSTS.write_text(hosts, encoding="utf-8")
        server.shutdown()
        for name in ("Velmast", "Adiutorius"):
            log = LOCAL / name / "vela_gunluk.txt"
            if log.is_file():
                print(f"--- {log}\n" + "\n".join(log.read_text(encoding="utf-8", errors="replace").splitlines()[-60:]))
        for name in ("Velmast.exe", "Adiutorius.exe"):
            for process in running(name):
                process.kill()
        pinned.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
