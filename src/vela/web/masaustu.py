"""Masaüstü başlatıcısı: Windows programı `Velmast.exe` bunu çalıştırır (kaynak koddan da çalışır).

Python kurmaya gerek yok: program Python'u ve bütün kütüphaneleri içinde taşır (PyInstaller,
`.github/workflows/windows-exe.yml`). Çift tıklayınca:
1. Veri klasörünü hazırlar: `%LOCALAPPDATA%\\Velmast` (eski adları Adiutorius, Vela, StratejiLab: varsa taşınır) (fiyatlar, finansal tablolar, izleme listeleri).
   Programın yeni sürümü indirilse de veriler burada kalır.
2. Program zaten açıksa sadece tarayıcıyı açar; değilse 8000–8010 arasında boş bir port bulur.
3. Sunucuyu başlatır ve Chrome'da (yoksa Edge'de) uygulama penceresi olarak açar.
   Fiyatlar ilk açılışta Yahoo'dan indirilir (internet gerekir).
Siyah pencere kapatılınca program da kapanır.

Paketlenmiş Windows programında (06.12, Yağız: "uygulama gibi") siyah pencere yoktur; Vela kendi penceresinde
açılır (pywebview, Windows'un Edge WebView2'si). Açılış ekranında logo ve durum satırı görünür; her açılışta
GitHub'daki son sürüme bakılır, varsa indirilip program yeniden başlar (`masaustu_guncelle`). Pencere kapanınca
program kapanır. İlk açılışta kendini `%LOCALAPPDATA%\\Programs\\Velmast`'a kurar, masaüstüne kısayol ekler ve eski
kaynak kurulumun verilerini taşır. Kurulu program açılınca eski kopyaları kaldırır (`masaustu_kopyalar`).

Pencere açılamazsa (WebView2 ya da .NET yok) sayfa tarayıcıda açılır ve bir ileti kutusu nedeni yazar (G-913).

Vela zaten açıkken açılan pencere açık kopyanın sunucusunu kullanır; o kopya kapanırsa pencere bekçisi kendi
sunucusunu başlatır (11.12, "Failed to fetch"; `watch_server`).

Sunucu sadece 127.0.0.1'i dinler: aynı ağdaki başka bir cihaz bağlanamaz.
`--test`: sunucuyu başlatır, ana sayfayı ve sembol listesini dener, kapanır (GitHub'daki derlemede kullanılır).
"""

from __future__ import annotations

import argparse
import json
import faulthandler
import multiprocessing
import ntpath
import os
import socket
import subprocess
import sys
import tempfile
import threading
import traceback
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path
from typing import Callable, Iterable, MutableMapping

from vela import VERSION_NAME
from vela.data import closing
from vela.web import version as version_module
from vela.web import launcher_language, masaustu_kaldirma
from vela.web.launcher_language import say as msg
from vela.web.masaustu_kopyalar import keep_only_installed
from vela.web.version import bundle_root, installed_version

APP_NAME = "Velmast"
# Eski adlı veri klasörleri (24.12'ye kadar Adiutorius, 12.12'ye kadar Vela, 06.12'ye kadar StratejiLab): ilk var olan
# yenisine taşınır.
OLD_APP_NAMES = ("Adiutorius", "Vela", "StratejiLab")
HOST = "127.0.0.1"
PORTS = range(8000, 8011)
# Yerel sunucuya giden istekler sistemdeki proxy ayarından geçmesin.
_LOCAL = urllib.request.build_opener(urllib.request.ProxyHandler({}))
# Sıra: Chrome, sonra Edge (Windows 10/11'de hep var).
_WINDOWS_BROWSERS = (
    ("ProgramFiles", "Google", "Chrome", "Application", "chrome.exe"),
    ("ProgramFiles(x86)", "Google", "Chrome", "Application", "chrome.exe"),
    ("LOCALAPPDATA", "Google", "Chrome", "Application", "chrome.exe"),
    ("ProgramFiles(x86)", "Microsoft", "Edge", "Application", "msedge.exe"),
    ("ProgramFiles", "Microsoft", "Edge", "Application", "msedge.exe"),
)


def window_start_options(data: Path) -> dict:
    """`webview.start` ayarları (G-276). pywebview varsayılan olarak gizli modda açılır (`private_mode=True`):
    localStorage her kapanışta silinir; tema, dil, rehber gibi ayarlar her açılışta sıfırlanıyordu. Saklama
    veri klasöründe durur. Port değişirse (8000 doluysa) saklama o adrese ayrıdır: ayarların asıl kopyası yine de
    `veri/arayuz_ayarlari.json`'dadır (`ui_settings_api.py`)."""
    return {"private_mode": False, "storage_path": str(Path(data) / "pencere")}


def data_dir(env: MutableMapping[str, str] | None = None, home: Path | None = None) -> Path:
    """Verilerin klasörü: Windows'ta %LOCALAPPDATA%\\Velmast, diğerlerinde ~/.local/share/Velmast.
    Taşıma bu açılışta yapılamadıysa (eski program açık) eski klasör (`OLD_APP_NAMES` sırasıyla) kullanılır (G-414)."""
    base = _data_base(env, home)
    old = _old_data_dir(base)
    if not (base / APP_NAME).exists() and old is not None:
        return old
    return base / APP_NAME


def data_folders(env: MutableMapping[str, str] | None = None, home: Path | None = None) -> list[Path]:
    """Kaldırırken: programın kullandığı klasör ve yanında kalmış eski adlı kayıt klasörleri (G-1275). Eski ad başka
    bir programın da olabilir: sadece içinde bizim dosyalarımız olan sayılır."""
    base, current = _data_base(env, home), data_dir(env, home)
    older = [base / name for name in OLD_APP_NAMES if base / name != current]
    return [current] + [path for path in older if (path / "vela_gunluk.txt").is_file() or (path / "veri").is_dir()]


def _old_data_dir(base: Path) -> Path | None:
    """Taşınacak eski veri klasörü: OLD_APP_NAMES sırasıyla ilk var olan. Sadece günlüğü olan klasör, daha eski addaki
    gerçek kayıtların önüne geçmez."""
    folders = [base / name for name in OLD_APP_NAMES if (base / name).is_dir()]
    return next((folder for folder in folders if not _is_trivial(folder)), folders[0] if folders else None)


def _is_trivial(folder: Path) -> bool:
    try:
        return all(item.name in _TRIVIAL and item.is_file() for item in folder.iterdir())
    except OSError:
        return False


def _data_base(env: MutableMapping[str, str] | None, home: Path | None) -> Path:
    env = os.environ if env is None else env
    base = env.get("LOCALAPPDATA")
    return Path(base) if base else (home or Path.home()) / ".local" / "share"


def move_old_data(env: MutableMapping[str, str] | None = None, home: Path | None = None,
                  wait: Callable[[float], None] = time.sleep, tries: int = 5) -> bool:
    """Eski adlı veri klasörünü (`OLD_APP_NAMES` sırasıyla ilk var olan) bütün olarak yeni ada taşır (G-414). Döner: taşındı mı.

    Klasör tek parça yeniden adlandırılır, içi karıştırılmaz (veritabanı ve pencere profili bozulmasın).
    Yeni klasörde sadece günlük ya da kaynak kurulumun yer notu varsa bunlar eskisine aktarılıp yeni klasör kaldırılır;
    başka bir şey varsa hiçbir şeye dokunulmaz. Eski program hâlâ açıksa (dosya kilitli) birkaç kez beklenir; yine
    olmazsa bu açılışta eski klasör kullanılır (`data_dir`), sonraki açılışta yeniden denenir. Hiçbir şey silinmez."""
    base = _data_base(env, home)
    new = base / APP_NAME
    old = _old_data_dir(base)
    if old is None:
        return False
    if new.exists() and not _absorb_trivial(new, old):
        return False
    for attempt in range(tries):
        try:
            old.rename(new)
            return True
        except OSError:
            if attempt + 1 < tries:
                wait(1.0)
    return False


JUST_INSTALLED = "VELA_YENI_KURULDU"  # kurulumu yapan kopya kurulu kopyayı bununla açar
MOVE_TRIES = 20  # güncellemeden sonra eski programın penceresi (WebView2) klasörü bu kadar saniye tutabilir
# Yeni klasörü veri taşınmadan önce açabilen, kullanıcı verisi olmayan dosyalar.
_TRIVIAL = ("vela_gunluk.txt", "kaynak_klasoru.txt")


def _absorb_trivial(new: Path, old: Path) -> bool:
    """Yeni klasörde sadece günlük/yer notu varsa onları eski klasöre aktarır ve yeni klasörü kaldırır."""
    try:
        if not _is_trivial(new):
            return False
        for item in list(new.iterdir()):
            target = old / item.name
            if item.name == "vela_gunluk.txt" and target.is_file():
                with target.open("a", encoding="utf-8", errors="replace") as log:
                    log.write(item.read_text(encoding="utf-8", errors="replace"))
                item.unlink()
            else:
                item.replace(target)  # yer notu: yenisi geçerli
        new.rmdir()
        return True
    except OSError:
        return False


_DATA_FOLDERS = {"VELA_DEPO_DIR": "depo", "VELA_CACHE_DIR": "fiyatlar"}  # programın kendisinin koyduğu ayarlar


def prepare_environment(data: Path, bundle: Path | None, env: MutableMapping[str, str] | None = None) -> None:
    """Uygulamanın yazdığı her şeyi veri klasörüne yönlendirir. Kullanıcının kendi ayarları korunur."""
    env = os.environ if env is None else env
    data.mkdir(parents=True, exist_ok=True)
    forget_old_folders(data, env)
    os.chdir(data)  # göreli yollar: .cache/finansallar, veri/izleme_listeleri.json …
    for key, folder in _DATA_FOLDERS.items():
        env.setdefault(key, str(data / folder))
    if bundle is not None:
        # Başka bir Vela kopyasından kalmış (artık silinmiş geçici klasörü gösteren) ayar kullanılmaz (06.12).
        symbols = env.get("VELA_SEMBOL_DOSYASI")
        if not symbols or not Path(symbols).is_file():
            env["VELA_SEMBOL_DOSYASI"] = str(bundle / "veri" / "semboller.csv")
        # Endeks üyelik geçmişi (07.12, hayatta kalma yanılgısı): toplu test eski üyeleri bununla bulur.
        changes = env.get("VELA_UYELIK_DOSYASI")
        if not changes or not Path(changes).is_file():
            env["VELA_UYELIK_DOSYASI"] = str(bundle / "veri" / "endeks_degisiklikleri.csv")
        report_days = env.get("VELA_BILANCO_GUNLERI")  # BIST bilançolarının KAP günleri (G-1885)
        if not report_days or not Path(report_days).is_file():
            env["VELA_BILANCO_GUNLERI"] = str(bundle / "veri" / "bilanco_gunleri.csv")
        # Politika faizleri ve enflasyon serileri de pakette (06.12): yoksa exe'de nakit faizi ve reel getiri
        # hesaplanamıyordu (depo kökü aranıyor, pakette yok).
        # Jeopolitik risk endeksi (G-427): hizalı tablo (vela.data.panel) kurulurken okunur.
        for key, folder in (("VELA_FAIZ_DIR", "faiz"), ("VELA_MAKRO_DIR", "makro"),
                            ("VELA_JEOPOLITIK_DIR", "jeopolitik"), ("VELA_BILDIRIM_DIR", "bildirimler")):
            current = env.get(key)
            if (not current or not Path(current).is_dir()) and (bundle / "veri" / folder).is_dir():
                env[key] = str(bundle / "veri" / folder)


def forget_old_folders(data: Path, env: MutableMapping[str, str]) -> None:
    """Eski programın kendi koyduğu, eski adlı kayıt klasörünü gösteren ayarları siler (G-1335). Güncellemeyi yapan eski program bu kopyayı kendi
    ortamıyla açar (`VELA_DEPO_DIR=…\\Adiutorius\\depo`); klasör taşındıktan sonra kalırsa sonuçlar yeniden açılan boş
    eski klasöre yazılırdı. Kullanıcının başka yeri gösteren ayarına dokunulmaz."""
    old = [data.parent / name for name in OLD_APP_NAMES if data.parent / name != data]
    for key, folder in _DATA_FOLDERS.items():
        if env.get(key) and Path(env[key]) in [path / folder for path in old]:
            del env[key]


def independent_env(env: MutableMapping[str, str] | None = None, bundle: Path | None = None) -> dict[str, str]:
    """Bu programdan sonra da çalışacak yeni bir Velmast kopyasının ortamı (kurulum sonrası açılış, güncelleme).

    Tek dosyalı exe açılırken dosyalarını geçici bir klasöre (_MEI…) açar ve kapanınca siler. Ortam
    sıfırlanmazsa yeni kopya bu klasörü kullanmaya devam eder; klasör silinince sembol listesi gibi dosyalar
    kaybolur (06.12 hatası: "Vela başlatılamadı"). PyInstaller'ın resmi çözümü PYINSTALLER_RESET_ENVIRONMENT=1.
    Bu kopyanın geçici klasörünü gösteren Vela ayarları da çıkarılır.
    """
    env = dict(os.environ if env is None else env)
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    if bundle is not None:
        for key in [k for k, v in env.items() if k.startswith("VELA_") and v.startswith(str(bundle))]:
            del env[key]
    return env


def is_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        try:
            sock.bind((HOST, port))
        except OSError:
            return False
    return True


def is_ours(port: int) -> bool:
    """Bu portta Vela mı çalışıyor? (sembol listesi JSON liste döndürüyorsa)"""
    try:
        with _LOCAL.open(f"http://{HOST}:{port}/api/symbols", timeout=1) as response:
            return response.status == 200 and isinstance(json.loads(response.read()), list)
    except Exception:
        return False


def can_join(port: int, own: dict | None, older: list[int]) -> bool:
    """Bu portta bağlanılacak bir kopya var mı? Daha eski kopyaya bağlanılmaz, portu `older`e yazılır (G-1271):
    güncellenen program açık kalmış eski kopyanın sayfasını gösteriyordu. `own`: bu programın sürümü."""
    if not is_ours(port):
        return False
    try:
        with _LOCAL.open(f"http://{HOST}:{port}/api/surum", timeout=1) as response:
            if own is not None and serves_older(json.loads(response.read()), own):
                older.append(port)
                return False
    except Exception:  # sürüm okunamadı: eski davranış
        pass
    return True


def wait_for_older(ports: list[int], status: Callable[[str], None], gone: Callable[[int], bool] | None = None,
                   wait: Callable[[float], None] = time.sleep, seconds: int = 120) -> None:
    """Eski sürüm açıkken ikinci sunucu aynı verilere yazmasın: kapatılması istenir ve beklenir. Penceresi olmayan,
    kapanmayan kopya programı sonsuza dek durdurmasın diye `seconds` sonra yine açılır."""
    gone = gone or server_gone
    for _ in range(seconds):
        ports = [port for port in ports if not gone(port)]
        if not ports:
            return
        status(msg("Velmast'ın eski sürümü hâlâ açık. Onu kapatın; yeni sürüm kendiliğinden açılacak…"))
        wait(1.0)


def serves_older(running: dict, own: dict) -> bool:
    """Açık kopya bu programdan eski mi? Derlenme anını bildirmeyen programlar G-1271'den eskidir."""
    if own.get("source") != "exe" or running.get("source") != "exe" or running.get("sha") == own.get("sha"):
        return False
    return not running.get("built_at") or running["built_at"] < (own.get("built_at") or "")


def choose_port(ports: Iterable[int], is_free: Callable[[int], bool] = is_free,
                is_ours: Callable[[int], bool] = is_ours) -> tuple[int, bool]:
    """Döner: (port, zaten çalışıyor mu). Önce açık bir kopya aranır, sonra ilk boş port."""
    ports = list(ports)
    for port in ports:
        if is_ours(port):
            return port, True
    for port in ports:
        if is_free(port):
            return port, False
    raise RuntimeError(f"{ports[0]}–{ports[-1]} arasında boş port yok; başka bir program kullanıyor olabilir.")


def wait_until_up(url: str, timeout: float = 60, errors: list[str] | None = None) -> bool:
    """Sunucu cevap verene kadar bekler. Sunucu açık ama hata veriyorsa (ör. 500) beklemez: False döner ve
    hata `errors`'a yazılır (06.12: hata varken 2 dakika "Başlatılıyor…" bekleniyordu)."""
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        try:
            with _LOCAL.open(url, timeout=2) as response:
                if response.status == 200:
                    return True
        except urllib.error.HTTPError as error:
            if errors is not None:
                errors.append(f"sunucu hata verdi ({error.code})")
            return False
        except Exception:
            time.sleep(0.3)
    return False


def server_gone(port: int, timeout: float = 5) -> bool:
    """Bu portta hiç sunucu yok mu? Sadece bağlantı reddedilince True: meşgul (yavaş) ya da hata veren sunucu
    "gitmiş" sayılmaz; yoksa yoğun bir anda gereksiz ikinci sunucu açılırdı."""
    try:
        with _LOCAL.open(f"http://{HOST}:{port}/api/surum", timeout=timeout) as response:
            response.read()
    except urllib.error.HTTPError:
        return False
    except urllib.error.URLError as error:
        return isinstance(error.reason, (ConnectionRefusedError, ConnectionResetError))
    except (ConnectionRefusedError, ConnectionResetError):
        return True
    except Exception:  # zaman aşımı vb.: sunucu var ama meşgul
        return False
    return False


def watch_server(state: dict, gone: Callable[[int], bool], own_alive: Callable[[], bool],
                 start_own: Callable[[], int | None], reload: Callable[[int], None], stop: threading.Event,
                 interval: float = 3.0, misses: int = 2) -> None:
    """Pencere bekçisi (11.12, "Failed to fetch"). Vela zaten açıkken ikinci kez açılınca yeni pencere ilk kopyanın
    sunucusunu kullanır (`choose_port`); ilk kopya kapanınca bu pencerede her istek "Failed to fetch" veriyordu.
    Aynı şey iki kopya aynı anda açılıp ikincinin sunucusu portu alamayınca da olur. Bekçi pencerenin bağlı olduğu
    portu yoklar: art arda `misses` kez kimse dinlemiyorsa ve bu programın kendi sunucusu çalışmıyorsa kendi sunucusunu
    başlatır (`start_own`, yeni portu döndürür) ve pencereyi ona bağlar (`reload`). Başlatamazsa sonra yeniden dener."""
    failures = 0
    while not stop.wait(interval):
        if not gone(state["port"]) or own_alive():
            failures = 0
            continue
        failures += 1
        if failures < misses:
            continue
        failures = 0
        port = start_own()
        if port is not None:
            state["port"] = port
            reload(port)


def start_server(port: int, state: dict) -> None:
    """Bu programın kendi sunucusunu arka planda başlatır; `state`e sunucu ve iş parçacığı yazılır."""
    import uvicorn

    from vela.web.app import create_app

    server = uvicorn.Server(uvicorn.Config(create_app(), host=HOST, port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True, name="vela-sunucu")
    state["server"], state["thread"] = server, thread
    thread.start()


def own_server_alive(state: dict) -> bool:
    thread = state.get("thread")
    return bool(thread and thread.is_alive())


def self_test(url: str, live_symbol: str | None = None) -> bool:
    """Ana sayfa, sayfanın kodu ve stili, sembol listesi geliyor mu? live_symbol: gerçek mumlar da gelsin mi?"""
    try:
        with _LOCAL.open(url, timeout=10) as response:
            page = response.read().decode("utf-8", errors="replace")
        for asset in ("static/js/app.js", "static/css/app.css"):
            with _LOCAL.open(url + asset, timeout=10) as response:
                response.read()
        with _LOCAL.open(url + "api/symbols", timeout=10) as response:
            symbols = json.loads(response.read())
        with _LOCAL.open(url + "api/market-summary/rates", timeout=10) as response:
            rates = [row for row in json.loads(response.read()) if row.get("rate") is not None]
        candles = None
        if live_symbol:
            query = urllib.parse.urlencode({"symbol": live_symbol})
            with _LOCAL.open(f"{url}api/candles?{query}", timeout=120) as response:
                candles = len(json.loads(response.read())["candles"])
    except Exception as error:
        print(f"TEST: istek başarısız: {error}")
        return False
    has_chart = 'id="grafik"' in page
    parquet = parquet_works()
    strategy = strategy_works()
    print(f"TEST: sayfa {'var' if has_chart else 'YOK'}, js+css var, {len(symbols)} sembol, {len(rates)} faiz serisi, "
          f"Parquet {'var' if parquet else 'YOK'}, strateji kodu {'çalışıyor' if strategy else 'ÇALIŞMIYOR'}")
    if live_symbol:
        print(f"TEST: {live_symbol} için {candles} günlük mum")
    # Faiz serileri pakette olmalı (06.12): yoksa nakit faizi ve piyasa özeti boş kalır.
    # Parquet (11.12, G-181): exe'ye pyarrow'un sadece bir kısmı girer; eksik parça burada yakalanır.
    # Strateji kodu (G-1310): alt sürecin dosya kilidi exe'nin kendi modüllerini yüklemesini engellememeli.
    return (has_chart and parquet and strategy and len(symbols) >= 100 and len(rates) >= 3
            and (not live_symbol or candles >= 100))


def parquet_works() -> bool:
    """Geçici klasöre küçük bir Parquet tablosu yazıp geri okur (veri paketi bu biçimde)."""
    import tempfile

    import pandas as pd

    from vela.data import parquet_file

    try:
        frame = pd.DataFrame({"close": [1.0, 2.0]}, index=pd.date_range("2024-01-01", periods=2, name="date"))
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "deneme.parquet"
            frame.to_parquet(path, compression="zstd")
            return parquet_file.read(path).equals(frame)
    except Exception as error:  # eksik DLL ya da modül
        print(f"TEST: Parquet çalışmıyor: {error}")
        return False


STRATEGY_TRIAL = """@strateji(ad="Deneme")
def deneme(f, g, p):
    hafta = f.close.resample("W-FRI").last().reindex(f.close.index).ffill()
    f.close.tz_localize("Europe/Istanbul").tz_convert("America/New_York")
    return (f.close > hafta.shift(5)) & (g.faiz_usd() > -5), f.close < g.sma(5)
"""


def strategy_works() -> bool:
    """Strateji kodu ayrı süreçte çalışıyor; sonradan yüklenen modüller, saat dilimi ve faiz dosyaları okunuyor mu?"""
    import pandas as pd

    from vela.strategies.sandbox import run_strategy_code

    try:
        index = pd.bdate_range("2024-01-01", periods=60, name="date")
        close = pd.Series(range(100, 160), index=index, dtype=float)
        prices = pd.DataFrame({"open": close, "high": close + 1, "low": close - 1, "close": close, "volume": 1e6})
        return bool(run_strategy_code(STRATEGY_TRIAL, prices, timeout=120)["positions"].any())
    except Exception as error:
        print(f"TEST: strateji kodu çalışmıyor: {error}")
        return False


def app_window_command(url: str, platform: str = sys.platform, env: MutableMapping[str, str] | None = None,
                       exists: Callable[[str], bool] = os.path.exists) -> list[str] | None:
    """Windows'ta Chrome/Edge'i adres çubuğu olmayan uygulama penceresi olarak açan komut; yoksa None."""
    if platform != "win32":
        return None
    env = os.environ if env is None else env
    for base, *parts in _WINDOWS_BROWSERS:
        if env.get(base):
            path = ntpath.join(env[base], *parts)
            if exists(path):
                return [path, f"--app={url}"]
    return None


def open_window(url: str) -> None:
    command = app_window_command(url)
    try:
        if command:
            subprocess.Popen(command)
            return
    except OSError:
        pass
    webbrowser.open(url)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Vela masaüstü başlatıcısı")
    parser.add_argument("--test", action="store_true", help="sunucuyu başlat, dene ve kapat")
    parser.add_argument("--canli", metavar="SEMBOL", help="--test ile: bu sembolün gerçek fiyatlarını da indir")
    parser.add_argument("--tarayici-acma", action="store_true", help="tarayıcıyı kendiliğinden açma")
    parser.add_argument("--pencere", action="store_true", help="kaynak koddan da uygulama penceresiyle aç (pywebview)")
    args = parser.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):  # Windows konsolu/CI günlüğü Türkçe harfte çökmesin
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")

    if args.test:
        close_splash()
    data = data_dir()
    bundle = bundle_root()  # paketlenmiş programın dosyaları; kaynak koddan çalışırken None
    prepare_environment(data, bundle)
    own = installed_version() if bundle is not None else None
    older: list[int] = []
    port, running = choose_port(PORTS, is_ours=lambda candidate: can_join(candidate, own, older))
    url = f"http://{HOST}:{port}/"
    if not args.test and (args.pencere or (bundle is not None and sys.platform == "win32")):
        return run_app(data, bundle, url, port, running, older)
    if running and not args.test:
        print(msg("Velmast zaten açık: {}", url))
        open_window(url)
        return 0

    import uvicorn  # ağır içe aktarmalar burada: "zaten açık" durumunda pencere hemen kapansın

    from vela.web.app import create_app

    server = uvicorn.Server(uvicorn.Config(create_app(), host=HOST, port=port, log_level="warning"))
    if args.test:
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()
        ok = wait_until_up(url + "api/symbols") and self_test(url, args.canli)
        server.should_exit = True
        thread.join(15)
        print("TEST: tamam" if ok else "TEST: BAŞARISIZ")
        return 0 if ok else 1

    if not args.tarayici_acma:
        threading.Thread(target=lambda: wait_until_up(url + "api/symbols") and open_window(url),
                         daemon=True).start()
    print(msg("Velmast çalışıyor"))
    print("  " + msg("Adres: {}", url))
    print("  " + msg("Veriler: {}", data))
    print("  " + msg("Kapatmak için bu pencereyi kapatın."))
    server.run()
    closing.begin()
    return 0


def close_splash() -> None:
    """PyInstaller'ın açılış resmini kapatır (exe açılırken görünür); kaynak koddan çalışırken bir şey yapmaz."""
    try:
        import pyi_splash  # type: ignore[import-not-found]

        pyi_splash.close()
    except Exception:
        pass


def fetch_json(url: str) -> dict:
    request = urllib.request.Request(url, headers={"User-Agent": "Vela", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(request, timeout=10) as response:
        return json.loads(response.read())


def download(url: str, dest: Path, progress: Callable[[int], None]) -> None:
    request = urllib.request.Request(url, headers={"User-Agent": "Vela"})
    with urllib.request.urlopen(request, timeout=60) as response, open(dest, "wb") as out:
        while chunk := response.read(1 << 20):
            out.write(chunk)
            progress(out.tell())


def _hidden(command: list[str], **kwargs) -> subprocess.Popen:  # siyah pencere açmadan
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return subprocess.Popen(command, creationflags=flags, **kwargs)


def exit_function(window, state: dict):
    """Ayarlar penceresindeki "Çıkış" düğmesinin çağırdığı işlev (`window.pywebview.api.cikis`): sunucuyu durdurur,
    pencereyi kapatır; pencere kapanınca program biter (pencerenin X'iyle aynı)."""
    def cikis() -> None:
        if state.get("server"):
            state["server"].should_exit = True
        window.destroy()
    return cikis


def uninstall_function(target: Path, start: Callable[..., object]):
    """Ayarlar → Hakkında → "Programı kaldır" (`window.pywebview.api.kaldir`, G-1275): kaldırıcıyı açar; soruyu o sorar,
    onaylanınca bu pencereyi de o kapatır."""
    def kaldir() -> None:
        # Çalışma klasörü kayıt klasörü kalırsa kaldırıcı onu silemez (Windows).
        start([str(target), masaustu_kaldirma.ARGUMENT], cwd=tempfile.gettempdir())
    return kaldir


WINDOW_CLOSED = "Pencere kapandı, program bitiyor."  # G-2328: günlükte yoksa program kapatılmadı, çöktü ya da sonlandırıldı

WEBVIEW2_PAGE = "https://developer.microsoft.com/microsoft-edge/webview2"


def window_problem(platform: str = sys.platform) -> str | None:
    """Program kendi penceresini açabilir mi (G-913)? Açabiliyorsa None, açamıyorsa neden.

    WebView2 yoksa pywebview hata vermez: Internet Explorer motoruyla (mshtml) pencere açar; sayfanın kodu orada
    çalışmaz ve pencere boş kalır. Bu yüzden pencereden önce hangi motorun seçildiğine bakılır.
    """
    if platform != "win32":
        return None
    try:
        from webview.platforms import winforms
    except Exception as error:  # .NET ya da pythonnet yüklenemedi
        return msg("pencere bileşeni yüklenemedi ({})", type(error).__name__)
    return None if winforms.renderer == "edgechromium" else msg("Microsoft Edge WebView2 kurulu değil")


def show_message(text: str) -> None:
    """Windows ileti kutusu; kapatılana kadar bekler. Windows dışında yazıp Enter bekler."""
    print(text)
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, text, APP_NAME, 0x40 | 0x10000)  # bilgi simgesi, öne getir


def get_ready(data: Path, bundle: Path | None, exe: Path, url: str, port: int, running: bool, state: dict,
              status: Callable[[str], None], update: bool, older: Iterable[int] = ()) -> str:
    """Açılış adımları: güncelleme → veri taşıma → sunucu. Döner: "hazir", "yeniden" (yeni sürüm açıldı, bu kopya
    kapanmalı) ya da "hata" (nedeni `status`e yazıldı)."""
    from vela.web import masaustu_guncelle as mg

    if update:
        status(msg("Güncelleme kontrol ediliyor…"))
        release = mg.check_for_update(mg.bundle_version(bundle), fetch_json, mg.bundle_built_at(bundle))
        if release:
            status(msg("Yeni sürüm indiriliyor ({})…", release["tag"]))
            try:
                mg.apply_update(exe, release, mg.with_percent(download, release["size"], release["tag"], status))
            except Exception as error:
                version_module.save_update_problem(release["tag"], str(error))
                status(msg("Güncelleme yapılamadı ({}); bu sürümle açılıyor…", msg(str(error))))
            else:
                status(msg("Yeni sürüm açılıyor…"))
                _hidden([str(exe)], env=independent_env(os.environ, bundle), cwd=exe.parent)
                return "yeniden"
    copied = mg.migrate_data(data, mg.source_candidates(data))
    if copied:
        status(msg("Eski kurulumdan {} dosya taşındı.", len(copied)))
    if not running and not own_server_alive(state):
        wait_for_older(list(older), status)
        status(msg("Başlatılıyor…"))
        start_server(port, state)
        errors: list[str] = []
        if not wait_until_up(url + "api/symbols", timeout=120, errors=errors):
            reason = errors[0] if errors else msg("sunucu 2 dakikada açılmadı")
            status(msg("Velmast başlatılamadı: {}. Ayrıntı: {}", reason, data / "vela_gunluk.txt"))
            return "hata"
    return "hazir"


def run_in_browser(reason: str, data: Path, url: str, running: bool, state: dict, ready: Callable[[Callable[[str], None]], str],
                   open_page: Callable[[str], None] = open_window, message: Callable[[str], None] = show_message) -> int:
    """Kendi penceresi açılamayınca sayfa tarayıcıda açılır (G-913). Siyah pencere de olmadığı için ileti kutusu
    programın kapatma düğmesidir: kutu kapanınca sunucu durur. Program zaten açıksa sadece sayfa açılır."""
    print(f"Pencere açılamadı: {reason}; tarayıcı kullanılıyor.")
    close_splash()
    last = [""]

    def status(text: str) -> None:
        last[0] = text
        print(text)

    result = ready(status)
    if result == "yeniden":
        return 0
    if result == "hata":
        message(last[0])
        return 1
    open_page(url)
    if running:
        return 0
    message(msg("Velmast tarayıcınızda açıldı: {}\n\nKendi penceresinde açılamadı: {}. Kendi penceresi için WebView2'yi "
              "kurun:\n{}\n\nVelmast bu kutu açıkken çalışır. Kapatmak için Tamam'a basın.", url, reason, WEBVIEW2_PAGE))
    closing.begin()
    if state.get("server"):
        state["server"].should_exit = True
        state["thread"].join(15)
    return 0


def _list_in_windows(target: Path) -> None:
    try:
        masaustu_kaldirma.register(target, VERSION_NAME)
    except OSError as error:
        print(f"Yüklü uygulamalar kaydı yazılamadı: {error}")


def run_app(data: Path, bundle: Path | None, url: str, port: int, running: bool, older: Iterable[int] = ()) -> int:
    """Uygulama penceresi: açılış ekranı → güncelleme → veri taşıma → sunucu → Vela. Pencere kapanınca biter."""
    from vela.web import masaustu_guncelle as mg

    exe = Path(sys.executable)
    # GitHub'daki deneme (windows-exe.yml): pencere açılır, Vela yüklenince kapanır; kurulum ve kısayol yapılmaz.
    window_test = bool(os.environ.get("VELA_PENCERE_TEST"))
    # GitHub'daki kurulum denemesi: kurulur, kurulu kopya pencere testiyle açılıp kapanır.
    install_test = bool(os.environ.get("VELA_KURULUM_TESTI"))
    if bundle is not None and sys.platform == "win32" and not window_test:
        mg.cleanup_old(exe)
        target = mg.install_target(os.environ)
        built_at = mg.bundle_built_at(bundle)
        mg.remember_installed(exe, target, built_at)
        if exe == target:
            _list_in_windows(target)
        newer = mg.newer_installed(target, built_at)
        if not running:
            threading.Thread(target=mg.remove_left_folders, args=(bundle,), daemon=True).start()
        try:
            installed = newer or mg.install_self(exe, target)
        except OSError as error:  # ör. kurulu kopya şu an açık: buradan çalışmaya devam
            print(f"Kurulum yapılamadı: {error}")
            installed = False
        if newer:
            print("Kurulu program bu dosyadan yeni; o açılıyor.")
        if installed:
            _list_in_windows(target)
            try:
                _hidden(mg.shortcut_command(target)).wait(60)
            except (OSError, subprocess.SubprocessError) as error:
                print(f"Kısayol eklenemedi: {error}")
            child_env = independent_env(os.environ, bundle)
            child_env[JUST_INSTALLED] = "1"
            if install_test:
                child_env["VELA_PENCERE_TEST"] = "1"
            # Çalışma klasörü kayıt klasörü kalırsa yeni kopya onu yeni ada taşıyamaz (Windows, G-1335).
            _hidden([str(target)], env=child_env, cwd=target.parent)
            return 0

    state: dict = {}

    def ready(status: Callable[[str], None]) -> str:
        # GitHub'daki pencere denemesinde güncelleme yapılmaz: denenen, yeni derlenen programın kendisidir.
        update = False
        if bundle is not None and not window_test:
            update = True
        result = get_ready(data, bundle, exe, url, port, running, state, status, update, older)
        if result == "hazir" and update and sys.platform == "win32" and exe == mg.install_target(os.environ):
            # G-1274: bu sürüm açıldı; İndirilenler'de ve masaüstünde kalan eski kopyalar artık gereksiz
            threading.Thread(target=keep_only_installed, daemon=True, name="tek-kopya", args=(
                exe, mg.bundle_built_at(bundle), lambda command: _hidden(command).wait(60))).start()
        return result

    if os.environ.get("VELA_PENCERE_TEST") == "tarayici":  # GitHub denemesi: WebView2 yokmuş gibi (G-913)
        code = run_in_browser("deneme", data, url, running, state, ready, message=lambda text: print(text),
                              open_page=lambda page: state.update(ok=self_test(page)))
        print("TARAYICI TESTİ: tamam" if state.get("ok") else "TARAYICI TESTİ: BAŞARISIZ")
        return code if state.get("ok") else 1
    problem = window_problem()
    if problem:
        return run_in_browser(problem, data, url, running, state, ready)

    import webview  # sadece pencere modunda (requirements-exe.txt)

    webview.settings["ALLOW_DOWNLOADS"] = True  # 11.12: "Raporu indir" (pywebview indirmeyi varsayılan olarak kapatır)

    window = webview.create_window("Velmast", html=mg.loading_html(), width=1440, height=900, min_size=(960, 600),
                                   background_color="#0B0B0B", text_select=True, zoomable=True)
    window.expose(exit_function(window, state))  # 10.12: Ayarlar → Çıkış
    if bundle is not None and sys.platform == "win32" and exe == mg.install_target(os.environ):
        clean_env = independent_env(os.environ, bundle)
        window.expose(uninstall_function(exe, lambda command, **options: _hidden(command, env=clean_env, **options)))

    def status(text: str) -> None:
        print(text)
        try:
            window.evaluate_js(f"document.getElementById('durum').textContent = {json.dumps(text)}")
        except Exception:
            pass

    watch = {"port": port}  # pencerenin bağlı olduğu port (bekçi değiştirebilir)
    stopped = threading.Event()

    def take_over() -> int | None:
        """Bağlı olunan sunucu kapandı: bu programın kendi sunucusunu boş bir portta başlatır."""
        try:
            new_port = next(p for p in PORTS if is_free(p))
        except StopIteration:
            print("Bekçi: boş port yok; sonra yeniden denenecek.")
            return None
        print(f"Bekçi: bağlı olunan Velmast sunucusu kapandı; kendi sunucusu {new_port} portunda başlatılıyor.")
        start_server(new_port, state)
        new_url = f"http://{HOST}:{new_port}/"
        errors: list[str] = []
        if wait_until_up(new_url + "api/symbols", timeout=120, errors=errors):
            return new_port
        print(f"Bekçi: sunucu açılamadı ({errors[0] if errors else 'zaman aşımı'}).")
        state["server"].should_exit = True  # yarım kalan sunucu durur; bekçi sonra yeniden dener
        state["thread"].join(15)
        return None

    def background() -> None:
        close_splash()  # pencere açıldı: logo artık pencerede
        try:
            result = ready(status)
            if result == "yeniden":
                window.destroy()
            if result != "hazir":
                return
            window.load_url(url)
            threading.Thread(target=watch_server, daemon=True, name="vela-bekci", kwargs=dict(
                state=watch, gone=server_gone, own_alive=lambda: own_server_alive(state), start_own=take_over,
                reload=lambda new_port: window.load_url(f"http://{HOST}:{new_port}/"), stop=stopped)).start()
            if window_test:
                time.sleep(8)
                loaded = window.evaluate_js("document.getElementById('grafik') !== null")
                print(f"PENCERE TESTİ: adres {window.get_current_url()}, grafik {'var' if loaded else 'YOK'}")
                state["ok"] = bool(loaded)
                window.destroy()
        except Exception:
            traceback.print_exc()
            status(msg("Bir hata oldu. Ayrıntı: {}", data / "vela_gunluk.txt"))

    try:
        webview.start(background, **window_start_options(data))
    except webview.WebViewException as error:  # pencere sistemi hiç başlamadı
        return run_in_browser(str(error), data, url, running, state, ready)
    print(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {WINDOW_CLOSED}")
    stopped.set()
    closing.begin()  # G-1393: süren toplu indirme sıradaki sembole geçmez
    if state.get("server"):
        state["server"].should_exit = True
    if window_test:
        print("PENCERE TESTİ: tamam" if state.get("ok") else "PENCERE TESTİ: BAŞARISIZ")
        return 0 if state.get("ok") else 1
    return 0


def _log_to_file_when_windowed() -> None:
    """Pencereli programda konsol yok (sys.stdout None): çıktı ve hatalar veri klasöründeki günlüğe yazılır."""
    if sys.stdout is not None and sys.stderr is not None:
        return
    try:
        folder = data_dir()
        folder.mkdir(parents=True, exist_ok=True)
        log = open(folder / "vela_gunluk.txt", "a", encoding="utf-8", errors="replace", buffering=1)
    except OSError:
        return
    log.write(f"\n--- {time.strftime('%Y-%m-%d %H:%M:%S')} ---\n")
    sys.stdout = sys.stdout or log
    sys.stderr = sys.stderr or log
    faulthandler.enable(log)  # G-2328: kütüphane çökmesi Python hatası bırakmaz; nerede olduğu da günlüğe yazılsın


def _open_copy_uses_old_data() -> bool:
    """Mac ve Linux açık programın klasörünün adını değiştirtir, açık program da kayıtlarını bulamaz: o kapanana kadar
    taşınmaz. Windows kilitli klasörü zaten taşımaz."""
    return (sys.platform != "win32" and _old_data_dir(_data_base(None, None)) is not None
            and any(is_ours(port) for port in PORTS))


def _remove_old_installs(exe: Path, wait: Callable[[float], None] = time.sleep, seconds: int = 60) -> None:
    """Eski adlı program klasörlerini kaldırır; oradan açılmış kopya kapanana kadar bekler."""
    from vela.web import masaustu_guncelle as mg

    for _ in range(seconds):
        for folder in mg.remove_old_installs(os.environ, exe):
            print(f"Eski program klasörü kaldırıldı: {folder}")
        if not mg.old_installs(os.environ):
            return
        wait(1.0)


def run() -> int:
    """Çift tıklamayla açılan pencerede hata olursa pencere hemen kapanmasın, hata okunabilsin."""
    multiprocessing.freeze_support()
    if masaustu_kaldirma.ARGUMENT in sys.argv and getattr(sys, "frozen", False) and sys.platform == "win32":
        from vela.web import masaustu_guncelle as mg

        close_splash()  # günlük açılmaz: kayıt klasörü silinecek olabilir
        launcher_language.use(launcher_language.of(data_dir()))
        return masaustu_kaldirma.uninstall(mg.install_target(os.environ), data_folders(), _hidden,
                                         silent=masaustu_kaldirma.SILENT in sys.argv)
    frozen = getattr(sys, "frozen", False) and sys.platform == "win32"
    exe, at_target = Path(sys.executable), True
    if frozen:
        from vela.web import masaustu_guncelle as mg

        at_target = exe == mg.install_target(os.environ)
        os.chdir(exe.parent)  # kısayol kayıt klasöründen açılmışsa klasör kendi kendini kilitlemesin
    # Önce taşıma (G-414): günlük dosyası yeni klasörü açmadan eski veri yerine geçsin. Güncellemeden sonra eski
    # programın penceresi birkaç saniyede kapanır: kurulu kopya onu bekler, kurulumu yapan ara kopya beklemez.
    just_installed = os.environ.pop(JUST_INSTALLED, None)
    try:
        moved = not _open_copy_uses_old_data() and move_old_data(
            tries=1 if not at_target else MOVE_TRIES if just_installed else 5)
    except OSError:
        moved = False
    launcher_language.use(launcher_language.of(data_dir()))  # G-1356: açılış ve kurulum yazılarının dili
    _log_to_file_when_windowed()
    if moved:
        print(f"Eski veri klasörü {APP_NAME} adıyla taşındı.")
    if frozen and at_target and mg.old_installs(os.environ):
        threading.Thread(target=_remove_old_installs, args=(exe,), daemon=True, name="eski-program").start()
    try:
        return main()
    except KeyboardInterrupt:
        return 0
    except Exception:
        traceback.print_exc()
        if "--test" not in sys.argv and sys.stdin and sys.stdin.isatty():
            input("\n" + msg("Bir hata oldu. Kapatmak için Enter'a basın…"))
        return 1


if __name__ == "__main__":
    sys.exit(run())
