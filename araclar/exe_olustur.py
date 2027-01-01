"""Velmast.exe'yi oluşturur (PyInstaller): Python ve kütüphaneler programın içinde, kurulum gerekmez.

GitHub'da `.github/workflows/windows-exe.yml` çalıştırır. Elle (Windows'ta, depo kökünden):
    pip install -r requirements.txt -r requirements-exe.txt
    python araclar/exe_olustur.py
Çıktı: dist/Velmast.exe. Deneme: dist/Velmast.exe --test

Web arayüzünün kullanmadığı ağır paketler (Streamlit, plotly …) programa alınmaz.

Uygulama gibi (06.12, Yağız): siyah pencere yok (--windowed), açılırken logolu açılış ekranı (--splash), program
kendi sürümünü bilir (`surum.json`: `VELA_SURUM` etiketi, commit, tarih); her açılışta GitHub'daki son sürümle
karşılaştırır (`vela.web.masaustu_guncelle`).
"""

import importlib.util
import json
import os
import subprocess
import sys
from datetime import UTC, date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAME = "Velmast"
SPLASH_TEXT = "VELMAST"  # açılış görüntüsündeki yazı (vela_acilis.png; G-1336'da yeniden çizildi)
ICON = ROOT / "araclar" / "vela.ico"
SPLASH = ROOT / "araclar" / "vela_acilis.png"
VERSION_FILE = ROOT / "build" / "surum.json"


def write_version(env=os.environ) -> dict:
    """Programa konacak sürüm bilgisi. Etiket `VELA_SURUM` (GitHub iş akışı); yoksa yerel derleme (güncelleme yok)."""
    sha = env.get("GITHUB_SHA") or ""
    if not sha:
        try:
            sha = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True,
                                 timeout=10).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            sha = ""
    # built_at: güncelleme denetimi, yayımlanan sürümün bu derlemeden yeni olup olmadığına bununla bakar.
    info = {"tag": env.get("VELA_SURUM", ""), "sha": sha, "date": date.today().isoformat(),
            "built_at": datetime.now(UTC).isoformat(timespec="seconds")}
    VERSION_FILE.parent.mkdir(parents=True, exist_ok=True)
    VERSION_FILE.write_text(json.dumps(info), encoding="utf-8")
    return info


def pyinstaller_args() -> list[str]:
    sep = os.pathsep  # --add-data "kaynak<ayraç>hedef": Windows'ta ";" , diğerlerinde ":"
    args = [
        str(ROOT / "src" / "vela" / "web" / "masaustu.py"),
        "--name", NAME, "--icon", str(ICON), "--onefile", "--windowed", "--splash", str(SPLASH),
        "--noconfirm", "--clean",
        "--paths", str(ROOT / "src"),
        "--add-data", f"{ROOT / 'src' / 'vela' / 'web' / 'static'}{sep}vela/web/static",
        "--add-data", f"{ROOT / 'veri' / 'semboller.csv'}{sep}veri",
        "--add-data", f"{ROOT / 'veri' / 'endeks_degisiklikleri.csv'}{sep}veri",  # endeks üyelik geçmişi
        "--add-data", f"{ROOT / 'veri' / 'bilanco_gunleri.csv'}{sep}veri",  # BIST bilançolarının KAP günleri (G-1885)
        "--add-data", f"{ROOT / 'veri' / 'faiz'}{sep}veri/faiz",  # politika faizleri (nakit faizi, piyasa özeti)
        "--add-data", f"{ROOT / 'veri' / 'makro'}{sep}veri/makro",  # enflasyon serileri (reel getiri)
        "--add-data", f"{ROOT / 'veri' / 'jeopolitik'}{sep}veri/jeopolitik",  # jeopolitik risk endeksi (G-427)
        "--add-data", f"{ROOT / 'veri' / 'bildirimler'}{sep}veri/bildirimler",  # ABD şirket bildirimleri (G-1614)
        "--add-data", f"{VERSION_FILE}{sep}.",
        # pyarrow'un sadece Parquet için gereken parçaları (G-181): Flight, S3, ORC, başlık dosyaları vb. girmez.
        "--additional-hooks-dir", str(ROOT / "araclar" / "pyinstaller_hooks"),
        "--distpath", str(ROOT / "dist"), "--workpath", str(ROOT / "build"), "--specpath", str(ROOT / "build"),
    ]
    # Kayıt sistemleri ve eklentiler içe aktarmayla dolduğu için bu paketlerin bütün modülleri alınır.
    for package in ("vela.web", "vela.data", "vela.indicators", "vela.strategies", "uvicorn"):
        args += ["--collect-submodules", package]
    args += ["--collect-data", "webview"]  # uygulama penceresi (pywebview): JS ve yerel kütüphaneleri
    for package in ("certifi", "curl_cffi", "yfinance"):  # sertifikalar ve yerel kütüphaneler
        if importlib.util.find_spec(package):
            args += ["--collect-all", package]
    # vela.ui dışarıda bırakılmaz: web uygulaması oradaki ortak modülleri (izleme listeleri, atölye) kullanır.
    # Streamlit ve plotly artık kullanılmıyor (G-107); eski bir kurulumda yüklü kalmışlarsa da programa alınmaz.
    # duckdb (G-181) artık kullanılmıyor; eski kurulumda yüklü kalmışsa programa 45 MB eklemesin.
    for module in ("streamlit", "plotly", "matplotlib", "tkinter", "pytest", "IPython", "duckdb"):
        args += ["--exclude-module", module]
    return args


def main() -> int:
    import PyInstaller.__main__

    for stream in (sys.stdout, sys.stderr):  # Windows günlüğü (cp1252) Türkçe harfte çökmesin
        stream.reconfigure(errors="replace")

    print("Sürüm:", write_version())
    PyInstaller.__main__.run(pyinstaller_args())
    exe = ROOT / "dist" / (NAME + (".exe" if sys.platform == "win32" else ""))
    print(f"Oluşturuldu: {exe} ({exe.stat().st_size / 1e6:.0f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
