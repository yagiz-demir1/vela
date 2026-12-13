"""G-672 (Yağız 13.12, "İkisini de sil"): beklemedeki Gemini kodlama ajanı ve kaynak koddan Windows kurulumu silindi.

Program artık sadece `Adiutorius.exe` olarak kurulur; geliştirme `araclar/gelistirme_kurulum.sh` ile yapılır.
Buradaki testler silinenlerin geri gelmediğini ve kalan dosyaların silinenleri göstermediğini ölçer.
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Silinen dosya ve klasörler (depo köküne göre).
REMOVED = (
    # Gemini kodlama ajanı (08.12'den beri beklemedeydi) ve onun ölçüm/yoklama işleri
    ".github/ajan", ".github/workflows/ajan.yml", ".github/workflows/model-olcum.yml",
    ".github/workflows/model-yoklama.yml", ".github/workflows/haftalik-olcum.yml",
    "OLCUM.md", "PLANLAYICI.md", "INCELEME.md",
    # Kaynak koddan Windows kurulumu
    "kur.bat", "baslat_web.bat", "kaldir.bat", "araclar/kur.ps1", "araclar/baslat.ps1",
    "araclar/kisayol_olustur.ps1", "araclar/guncelle.py", "araclar/kaldir.py",
    ".github/workflows/windows-kurulum.yml", "src/stratlab",
)

# Bu adlar kalan dosyalarda geçmemeli (iş akışları, rehberler, kod).
STALE_NAMES = (
    ".github/ajan", "ajan.yml", "model-olcum", "model-yoklama", "haftalik-olcum", "OLCUM.md", "PLANLAYICI.md",
    "INCELEME.md", "baslat_web", "baslat.ps1", "kaldir.bat", "kaldir.py", "kur.ps1", "kisayol_olustur",
    "guncelle.py", "windows-kurulum", "stratlab",
)
# `kur.bat` ayrı: Adiutorius.exe eski kaynak kurulum klasörünü (diskte duran) bu dosyadan tanır ve verisini taşır.
KUR_BAT_ALLOWED = {"src/vela/web/masaustu_guncelle.py", "tests/test_masaustu_guncelle.py"}
# Geçmiş kayıtları ve ajanın değiştiremediği dosyalar taranmaz.
NOT_SCANNED = {"BACKLOG.md", "BACKLOG_ARSIV.md", "ILERLEME.md", "KARARLAR.md", "YOL_HARITASI.md", "HEDEF.md",
               "AGENTS.md", "DERSLER.md", "tests/test_buyuk_silme_g672.py"}
SCANNED_SUFFIXES = {".py", ".js", ".json", ".html", ".css", ".md", ".yml", ".txt", ".sh", ".toml", ".ps1", ".bat"}
# Adı benzeyen ama silinmeyen dosyalar: endeks listeleri ve Adiutorius.exe'nin kendi güncellemesi.
OTHER_FILES = ("endeks_guncelle.py", "masaustu_guncelle.py")


def scanned_files() -> list[Path]:
    found = []
    for path in ROOT.rglob("*"):
        relative = path.relative_to(ROOT).as_posix()
        if (not path.is_file() or path.suffix not in SCANNED_SUFFIXES or relative in NOT_SCANNED
                or relative.startswith((".git/", ".cache/", "results/", "veri/", "node_modules/", "venv/", "htmlcov/", "build/", "dist/"))
                or "__pycache__" in relative or ".egg-info" in relative or "/.venv/" in f"/{relative}"):
            continue
        found.append(path)
    return found


def present(path: Path) -> bool:
    """Dosya var mı; klasörse içinde önbellek dışında dosya var mı (eski çalışma kopyalarında boş `__pycache__` kalır)."""
    if path.is_dir():
        return any(p.is_file() and not {"__pycache__", ".pytest_cache"} & set(p.parts) for p in path.rglob("*"))
    return path.exists()


def test_removed_blocks_are_gone():
    assert [name for name in REMOVED if present(ROOT / name)] == []


def test_nothing_points_to_a_removed_file():
    stale = []
    for path in scanned_files():
        relative = path.relative_to(ROOT).as_posix()
        text = path.read_text(encoding="utf-8", errors="replace")
        for other in OTHER_FILES:
            text = text.replace(other, "")
        stale += [f"{relative}: {name}" for name in STALE_NAMES if name in text]
        if "kur.bat" in text and relative not in KUR_BAT_ALLOWED:
            stale.append(f"{relative}: kur.bat")
    assert stale == []


def test_control_script_tests_still_run_on_github():
    """Ajanın testleri gitti; kontrol betiklerinin (`.github/kontrol`) testleri her öneride çalışmaya devam eder."""
    workflow = (ROOT / ".github" / "workflows" / "test.yml").read_text(encoding="utf-8")
    assert "python -m pytest .github/kontrol -q" in workflow
    assert (ROOT / ".github" / "kontrol" / "test_sembol_kontrol.py").is_file()


def test_readme_installs_the_windows_program():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert readme.count("## Kurulum") == 1 and "## Kaldırma" in readme
    install = readme.split("## Kurulum", 1)[1].split("\n## ", 1)[0]
    assert "Adiutorius.exe" in install and "releases/latest" in install
    assert "Python" not in install.replace("Python ya da başka bir şey kurmanız gerekmez", "")


def test_source_run_shows_the_git_version_and_ignores_the_old_zip_stamp(tmp_path):
    """ZIP kurulumunu güncelleyen betik silindi: onun bıraktığı `.cache/surum.json` artık sürüm sayılmaz."""
    from vela.web.version import installed_version

    (tmp_path / ".cache").mkdir()
    (tmp_path / ".cache" / "surum.json").write_text(json.dumps({"sha": "abcdef1234", "date": "2026-12-06"}),
                                                     encoding="utf-8")
    assert installed_version(tmp_path) == {"sha": None, "date": None, "source": None}
    assert installed_version(ROOT)["source"] in ("git", None)  # kaynak koddan çalışırken: son commit ya da bilinmiyor


def test_source_run_text_no_longer_names_the_launcher():
    settings = (ROOT / "src" / "vela" / "web" / "static" / "js" / "settings.js").read_text(encoding="utf-8")
    text = "Kaynak koddan çalışıyor: güncelleme git ile yapılır."
    assert text in settings
    for language in ("en", "de"):
        table = json.loads((ROOT / "src" / "vela" / "web" / "static" / "i18n" / f"{language}.json").read_text(encoding="utf-8"))
        assert table["exact"].get(text)
