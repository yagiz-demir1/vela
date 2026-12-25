"""Depo düzeni koruma testleri: temizlik turlarında silinenler geri gelmez, görev listesi kısa kalır, bölünen
modüller tek yerde kayıtlıdır (G-671, G-672, G-710, G-711, G-712, G-714, G-715, G-717).

Program artık sadece `Velmast.exe` olarak kurulur; geliştirme `araclar/gelistirme_kurulum.sh` ile yapılır.
"""

from __future__ import annotations

import ast
import json
import re
import subprocess
from collections import Counter
from pathlib import Path

import pytest

from vela.web.app import create_app

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src" / "vela" / "web"


# ---------- G-672 (Yağız 13.12, "İkisini de sil"): Gemini kodlama ajanı ve kaynak koddan kurulum silindi ----------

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
    # G-710: tek seferlik üyelik dönüştürücüsü
    "araclar/gecmis_uyelik.py",
    # G-717 (Yağız 13.12, "Sadece vela.run'ı sil"): eski tek sembol komut satırı aracı ve Markdown raporu
    "src/vela/run.py", "src/vela/reports/markdown.py",
)

# Bu adlar kalan dosyalarda geçmemeli (iş akışları, rehberler, kod).
STALE_NAMES = (
    ".github/ajan", "ajan.yml", "model-olcum", "model-yoklama", "haftalik-olcum", "OLCUM.md", "PLANLAYICI.md",
    "INCELEME.md", "baslat_web", "baslat.ps1", "kaldir.bat", "kaldir.py", "kur.ps1", "kisayol_olustur",
    "guncelle.py", "windows-kurulum", "stratlab", "python -m vela.run ", "vela.run import", "make_report",
)
# `kur.bat` ayrı: Velmast.exe eski kaynak kurulum klasörünü (diskte duran) bu dosyadan tanır ve verisini taşır.
KUR_BAT_ALLOWED = {"src/vela/web/masaustu_guncelle.py", "tests/test_masaustu_guncelle.py"}
# Geçmiş kayıtları (`arsiv/`, `notlar/`) ve bu dosya taranmaz.
NOT_SCANNED = {"tests/test_depo_duzeni.py"}
SCANNED_SUFFIXES = {".py", ".js", ".json", ".html", ".css", ".md", ".yml", ".txt", ".sh", ".toml", ".ps1", ".bat"}
# Adı benzeyen ama silinmeyen dosyalar: endeks listeleri ve Velmast.exe'nin kendi güncellemesi.
OTHER_FILES = ("endeks_guncelle.py", "masaustu_guncelle.py")


def scanned_files() -> list[Path]:
    found = []
    for path in ROOT.rglob("*"):
        relative = path.relative_to(ROOT).as_posix()
        if (not path.is_file() or path.suffix not in SCANNED_SUFFIXES or relative in NOT_SCANNED
                or relative.startswith(("arsiv/", "notlar/", ".git/", ".cache/", "results/", "veri/", "node_modules/", "venv/", "htmlcov/", "build/", "dist/"))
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
    assert readme.count("## Installation") == 1 and "## Uninstall" in readme
    install = readme.split("## Installation", 1)[1].split("\n## ", 1)[0]
    assert "Velmast.exe" in install and "releases/latest" in install
    assert "Python" not in install.replace("You do not need to install Python or anything else", "")


def test_source_run_shows_the_git_version_and_ignores_the_old_zip_stamp(tmp_path):
    """ZIP kurulumunu güncelleyen betik silindi: onun bıraktığı `.cache/surum.json` artık sürüm sayılmaz."""
    from vela.web.version import installed_version

    (tmp_path / ".cache").mkdir()
    (tmp_path / ".cache" / "surum.json").write_text(json.dumps({"sha": "abcdef1234", "date": "2026-12-06"}),
                                                     encoding="utf-8")
    assert installed_version(tmp_path) == {"sha": None, "date": None, "source": None}
    assert installed_version(ROOT)["source"] in ("git", None)  # kaynak koddan çalışırken: son commit ya da bilinmiyor


def test_source_run_text_no_longer_names_the_launcher():
    settings = (WEB / "static" / "js" / "settings.js").read_text(encoding="utf-8")
    text = "Kaynak koddan çalışıyor: güncelleme git ile yapılır."
    assert text in settings
    for language in ("en", "de"):
        table = json.loads((WEB / "static" / "i18n" / f"{language}.json").read_text(encoding="utf-8"))
        assert table["exact"].get(text)


# ---------- G-710: depo kalıntıları ----------

def test_error_log_of_a_run_is_not_in_the_repo():
    """Programın hata kaydı (`veri/hatalar.jsonl`) kullanıcı verisidir: depoya girmez."""
    tracked = subprocess.run(["git", "ls-files", "veri/hatalar.jsonl"], cwd=ROOT, capture_output=True, text=True)
    assert not tracked.stdout.strip()
    assert "/veri/hatalar.jsonl" in (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()


def test_roadmap_keeps_only_the_principles():
    """`YOL_HARITASI.md` sadece mimari ilkeleri tutar; kaynak koddaki "ilke 2/3" göndermeleri geçerli kalır."""
    text = (ROOT / "YOL_HARITASI.md").read_text(encoding="utf-8")
    assert "Gemini mi, Cursor mu" not in text
    assert "**Eklentiler kayıt sistemiyle eklenir**" in text and "**Deneyler veridir.**" in text


# ---------- Görev listesi (G-671, G-710) ----------

# G-671'de BACKLOG.md'den arşive taşınan görevlerin numaraları (G-360 iki ayrı görevde kullanılmış).
MOVED = """
    G-286 G-310 G-340 G-341 G-360 G-361 G-362 G-370 G-371 G-372 G-380 G-390 G-391 G-395 G-397 G-398 G-412
    G-413 G-414 G-420 G-421 G-422 G-423 G-424 G-425 G-426 G-427 G-428 G-430 G-431 G-440 G-450 G-470 G-471
    G-472 G-473 G-474 G-475 G-476 G-477 G-478 G-479 G-480 G-481 G-520 G-521 G-531 G-540 G-560 G-570 G-600
    G-601 G-602 G-603 G-620 G-621 G-622 G-630 G-640 G-650
""".split()


def headings(name: str) -> list[tuple[str, str]]:
    return re.findall(r"(?m)^## \[x\] (G-\d+[a-z]?): (.+)$", (ROOT / name).read_text(encoding="utf-8"))


def test_backlog_holds_only_open_tasks():
    """Biten görev `BACKLOG.md`'den silinir, metni iş notuna taşınır (`notlar/README.md`): `BACKLOG.md` kısa kalır."""
    text = (ROOT / "BACKLOG.md").read_text(encoding="utf-8")
    assert re.findall(r"(?m)^(?:## |- )\[x\].*", text) == []
    assert "Durma noktası" not in text


def test_archive_keeps_every_moved_task_once():
    titles = headings("arsiv/BACKLOG.md")
    numbers = [number for number, _ in titles]
    assert len(MOVED) == 60 and set(MOVED) <= set(numbers)  # taşınan hiçbir görev kaybolmadı
    assert "G-160" in numbers and numbers.count("G-360") == 2
    assert len(titles) >= 275  # önceki taşımalarla birlikte
    assert len(set(titles)) == len(titles)  # aynı görev iki kez taşınmamış


# ---------- 25.12: her iş kendi not dosyasını ekler; ortak dosyaya satır eklenmez (açık öneriler çakışmasın) ----------

NOTE_NAME = re.compile(r"\d{4}-\d{2}-\d{2}(-[a-z0-9]+)+\.md")
NOTE_LIMIT = 4000  # karakter; test listesi ve ayrıntılı ölçüm öneri açıklamasına yazılır
# Her çalışmada okunan dosyaların üst sınırı (karakter). Sınır aşılırsa metni kısalt, sınırı büyütme.
GUIDE_LIMITS = {"AGENTS.md": 5000, "CLAUDE.md": 1500, "HEDEF.md": 11000, "DERSLER.md": 4000, "KARARLAR.md": 1500,
                "notlar/README.md": 2500, ".claude/skills/vela-calisma/SKILL.md": 6500}


def job_notes() -> list[Path]:
    return sorted(path for path in (ROOT / "notlar").iterdir() if path.name != "README.md")


def note_numbers(text: str) -> set[str]:
    """Notun ilk satırındaki (`# G-1536, G-1537 · …`) görev numaraları."""
    return set(re.findall(r"G-\d+", text.split("\n", 1)[0]))


def test_job_notes_follow_the_format():
    notes = job_notes()
    assert notes
    wrong = []
    for path in notes:
        text = path.read_text(encoding="utf-8")
        if not NOTE_NAME.fullmatch(path.name):
            wrong.append(f"{path.name}: ad `YYYY-AA-GG-g1536-kisa-konu.md` biçiminde değil")
        if not text.startswith("# "):
            wrong.append(f"{path.name}: ilk satır `# ` başlığı değil")
        if re.search(r"G-\d+\s*…", text.split("\n", 1)[0]):
            wrong.append(f"{path.name}: başlıkta numara aralığı var; her numarayı yaz")
        if len(text) > NOTE_LIMIT:
            wrong.append(f"{path.name}: {len(text)} karakter, en çok {NOTE_LIMIT}")
    assert wrong == []


def test_shared_logs_do_not_come_back():
    """Bütün işlerin aynı dosyanın sonuna satır eklediği düzen, her birleştirmede öteki önerileri çakıştırıyordu."""
    assert [name for name in ("ILERLEME.md", "KARARLAR_ARSIV.md", "BACKLOG_ARSIV.md") if (ROOT / name).exists()] == []
    decisions = (ROOT / "KARARLAR.md").read_text(encoding="utf-8")
    assert "\n## " not in decisions, "Karar KARARLAR.md'ye değil, işin notuna yazılır (notlar/README.md)"
    assert "notlar/" in decisions and "arsiv/KARARLAR.md" in decisions


def test_archive_is_frozen():
    """Arşive ekleme yapılmaz: 25.12.2026'dan sonraki kayıt `notlar/` altındadır."""
    counts = {name: len(re.findall(pattern, (ROOT / "arsiv" / name).read_text(encoding="utf-8")))
              for name, pattern in (("KARARLAR.md", r"(?m)^## "), ("ILERLEME.md", r"(?m)^- "), ("BACKLOG.md", r"(?m)^## \[x\] "))}
    assert counts == {"KARARLAR.md": 359, "ILERLEME.md": 698, "BACKLOG.md": 465}


@pytest.mark.parametrize("name, limit", GUIDE_LIMITS.items())
def test_guides_stay_short(name, limit):
    size = len((ROOT / name).read_text(encoding="utf-8"))
    assert size <= limit, f"{name}: {size} karakter (sınır {limit}); bu dosya her çalışmada okunur, kısalt"


# ---------- G-714: görevi biten kabul testi kendini atlamaz ----------

def test_finished_acceptance_tests_do_not_skip():
    """Kabul testi görevden önce yazılır ve kod yokken kendini atlar (`GOREV_SABLONU.md`). Görev bitince atlama
    kalırsa ileride modül bozulduğunda (ör. içe aktarma hatası) test sessizce atlanır, hata görünmez."""
    archive = (ROOT / "arsiv" / "BACKLOG.md").read_text(encoding="utf-8")
    done = set(re.findall(r"(?m)^## \[x\] (G-\d+)", archive))
    done.update(*(note_numbers(path.read_text(encoding="utf-8")) for path in job_notes()))
    files = sorted((ROOT / "tests" / "kabul").glob("test_kabul_g*.py"))
    assert files
    skipping = [path.name for path in files
                if f"G-{re.search(r'g(\d+)', path.name).group(1)}" in done
                and re.search(r"importorskip|pytest\.skip\(", path.read_text(encoding="utf-8"))]
    assert skipping == []


# ---------- G-711, G-712: bölünen web modülleri ----------

# `create_app` dışına taşınan yollar.
SPLIT_ROUTES = {
    ("GET", "/api/indicators"), ("GET", "/api/indicator"),  # indicator_api
    ("GET", "/api/financials"), ("GET", "/api/financials/peers"), ("GET", "/api/events"),  # company_api
    ("GET", "/api/watchlists"), ("PUT", "/api/watchlists/{name}"), ("DELETE", "/api/watchlists/{name}"),
    ("GET", "/api/drawings"), ("PUT", "/api/drawings"),  # chart_data_api
    ("GET", "/api/strategy/periods"), ("POST", "/api/strategy/test"),  # strategy_test_api
    # causal_event_api
    ("GET", "/api/causal/events"), ("POST", "/api/causal/effect"), ("POST", "/api/causal/stock-view"),
    ("POST", "/api/causal/ask"), ("GET", "/api/causal/sections"), ("POST", "/api/causal/sections"),
    ("POST", "/api/causal/analog"), ("GET", "/api/causal/news-log"), ("POST", "/api/causal/situation"),
    ("GET", "/api/causal/situation/budget"), ("POST", "/api/causal/situation/budget"),
}


def test_split_routes_are_registered_once(tmp_path):
    app = create_app(store_root=tmp_path / "depo", results_db=tmp_path / "sonuclar.sqlite")
    routes = Counter((method, route.path) for route in app.routes for method in getattr(route, "methods", None) or ())
    assert {key: routes[key] for key in SPLIT_ROUTES} == dict.fromkeys(SPLIT_ROUTES, 1)
    assert max(routes.values()) == 1  # aynı yol iki modülde tanımlanmadı


@pytest.mark.parametrize("name, limit", [("app.py", 400), ("causal_api.py", 400), ("causal_event_api.py", 250)])
def test_register_functions_stay_short(name, limit):
    """Yeni yollar `register_*_routes` modüllerine eklenir; tek bir fonksiyon bütün uygulamayı taşımaz."""
    tree = ast.parse((WEB / name).read_text(encoding="utf-8"))
    longest = max(node.end_lineno - node.lineno + 1 for node in tree.body if isinstance(node, ast.FunctionDef))
    assert longest < limit


# ---------- 23.12: aynı adlı iki test dosyası bütün testleri birlikte çalıştırmayı düşürür ----------


def test_test_file_names_are_unique():
    """Test klasörlerinde `__init__.py` yok: pytest aynı adlı ikinci dosyayı toplayamaz ve hiçbir test çalışmaz.

    Önerilerde görünmez (tarayıcı testleri ayrı makinede çalışır); günlük endeks iş akışı hepsini birlikte çalıştırır.
    """
    names = Counter(path.name for path in (ROOT / "tests").rglob("test_*.py"))
    assert [name for name, count in names.items() if count > 1] == []
