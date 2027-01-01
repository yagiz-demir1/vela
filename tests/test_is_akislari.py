"""GitHub iş akışları (.github/workflows) için ortak kurallar."""

import re
from pathlib import Path

import pytest

WORKFLOWS = sorted((Path(__file__).resolve().parents[1] / ".github" / "workflows").glob("*.yml"))
REPO_GUARD = "github.repository_owner == 'yagiz-demir1' && !endsWith(github.repository, '-yedek')"


def job_conditions(text: str) -> dict:
    """İş adı → işin `if:` koşulu (çok satırlıysa tek satıra birleştirilmiş; yoksa None)."""
    lines = text.splitlines()
    jobs: dict = {}
    current = None
    i = lines.index("jobs:") + 1
    while i < len(lines):
        line = lines[i]
        header = re.match(r"^  ([A-Za-z0-9_-]+):\s*(#.*)?$", line)
        if header:
            current = header.group(1)
            jobs[current] = None
        elif current and line.startswith("    if:"):
            expression = line.split("if:", 1)[1].strip()
            if expression in (">-", ">", "|-", "|"):
                parts = []
                while i + 1 < len(lines) and (lines[i + 1].startswith("      ") or not lines[i + 1].strip()):
                    i += 1
                    parts.append(lines[i].strip())
                expression = " ".join(part for part in parts if part)
            jobs[current] = expression
        elif line and not line.startswith(" ") and not line.startswith("#"):
            break
        i += 1
    return jobs


def test_workflow_files_are_found():
    assert len(WORKFLOWS) >= 10


@pytest.mark.parametrize("workflow", WORKFLOWS, ids=lambda p: p.name)
def test_every_job_runs_only_in_the_main_repository(workflow):
    """Yedek deposu (vela-yedek) projenin birebir kopyası; iş akışlarını orada da çalıştırırsa zamanlanmış
    işler (ileri günlük, arşiv …) kendi kayıtlarını yazar ve yedek kopyalama reddedilir (01.12'de oldu)."""
    jobs = job_conditions(workflow.read_text(encoding="utf-8"))
    assert jobs, workflow.name
    for name, condition in jobs.items():
        assert condition and condition.startswith(REPO_GUARD), f"{workflow.name}: {name} -> {condition!r}"


def test_condition_reader_joins_multi_line_conditions():
    text = "on: push\njobs:\n  a:\n    if: >-\n      x == 1 &&\n      y == 2\n    runs-on: ubuntu-latest\n  b:\n    runs-on: ubuntu-latest\n"
    assert job_conditions(text) == {"a": "x == 1 && y == 2", "b": None}


ROOT = Path(__file__).resolve().parents[1]
SETUP_ACTION = ROOT / ".github" / "actions" / "kurulum" / "action.yml"
# Haftalık endeks işi paketleri sadece bir değişiklik bulursa (koşullu) kurar; ortak adım her seferinde kurardı.
CONDITIONAL_SETUP = {"endeks-guncelle.yml"}


def test_package_setup_is_in_one_shared_step_with_pip_cache():
    """Paket kurulumu tek yerde (.github/actions/kurulum, kurulu paketler önbellekte); iş akışları bunu çağırır (01.12)."""
    action = SETUP_ACTION.read_text(encoding="utf-8")
    assert "bash araclar/gelistirme_kurulum.sh" in action and 'python-version: "3.12"' in action
    # Kurulu paketlerin tamamı önbellekte; anahtar paket listelerine bağlı (liste değişince yeniden kurulur).
    assert "actions/cache@" in action and "path: ${{ env.pythonLocation }}" in action
    for name in ("requirements.txt", "requirements-test.txt", "pyproject.toml", "araclar/gelistirme_kurulum.sh"):
        assert f"'{name}'" in action
    assert "--no-deps -e ." in action  # önbellekten gelince sadece proje kaydı
    users = []
    for workflow in WORKFLOWS:
        text = workflow.read_text(encoding="utf-8")
        if workflow.name not in CONDITIONAL_SETUP:
            assert "bash araclar/gelistirme_kurulum.sh" not in text, f"{workflow.name}: kurulum ortak adımdan (./.github/actions/kurulum)"
        if "uses: ./.github/actions/kurulum" in text:
            users.append(workflow.name)
            assert text.index("actions/checkout") < text.index("./.github/actions/kurulum"), workflow.name
    assert {"test.yml", "makro-veri.yml", "ileri-gunluk.yml"} <= set(users)


def test_claude_guide_exists_and_matches_the_test_workflow():
    """08.12: Claude'a özel çalışma düzeni bir beceride; CLAUDE.md onu gösterir. Test komutu GitHub'dakiyle aynı kalmalı."""
    skill = (ROOT / ".claude" / "skills" / "vela-calisma" / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---\nname: vela-calisma\ndescription: ")
    assert ".claude/skills/vela-calisma/SKILL.md" in (ROOT / "CLAUDE.md").read_text(encoding="utf-8")
    workflow = (ROOT / ".github" / "workflows" / "test.yml").read_text(encoding="utf-8")
    assert "-n auto --dist worksteal" in skill and "-n auto --dist worksteal" in workflow
    assert "[skip ci]" in skill


def test_agents_reads_little_and_writes_one_note_per_job():
    """25.12: her çalışmada yalnız son notların adlarına bakılır, kararlar Grep ile aranır; her iş `notlar/` altına bir
    yeni dosya ekler (eskiden KARARLAR.md ve ILERLEME.md'nin sonu okunur, sonuna yazılırdı)."""
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert "`ls notlar | tail -15`" in agents and "grep -rniE '^#.*<konu>' notlar arsiv/KARARLAR.md" in agents
    assert "notlar/README.md" in agents and "ILERLEME" not in agents
    skill = (ROOT / ".claude" / "skills" / "vela-calisma" / "SKILL.md").read_text(encoding="utf-8")
    assert "notlar/README.md" in skill and "ILERLEME" not in skill


def test_release_is_published_only_from_tested_content():
    """G-2133: yayımlama adımından hemen önce aynı içeriğin testleri yeşil olmalı; kütüphane listesi sürümde."""
    text = (ROOT / ".github" / "workflows" / "windows-exe.yml").read_text(encoding="utf-8")
    steps = re.split(r"\n      - ", text)
    publish = next(i for i, step in enumerate(steps) if "gh release create" in step)
    condition = "if: github.event_name != 'pull_request' && github.ref == 'refs/heads/main'"
    assert steps[publish - 1].rstrip().endswith("run: python .github/kontrol/test_edilmis.py")
    assert condition in steps[publish - 1] and condition in steps[publish]
    assert "continue-on-error" not in text and re.search(r"^  actions: read", text, re.M)
    early = next(i for i, step in enumerate(steps) if "test_edilmis.py --basladi" in step)
    assert early < next(i for i, step in enumerate(steps) if "exe_olustur.py" in step and "run:" in step)
    assert "pip freeze > paketler.txt" in text and "dist\\paketler.txt --repo" in steps[publish]


def test_one_lowest_python_version_and_test_tools_apart():
    """G-2134: denenen en düşük sürüm 3.12; programın paket listesinde test aracı yok."""
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert 'requires-python = ">=3.12"' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert "Python 3.12 or newer" in readme and "3.11" not in readme
    assert "sys.version_info < (3, 12)" in (ROOT / "araclar" / "mac_linux.sh").read_text(encoding="utf-8")
    listed = {name: re.findall(r"^([a-z0-9-]+)[~>=]", (ROOT / name).read_text(encoding="utf-8"), re.M)
              for name in ("requirements.txt", "requirements-exe.txt", "requirements-test.txt")}
    assert "pytest" in listed["requirements-test.txt"]
    assert not {"pytest", "pytest-xdist", "playwright", "hypothesis"} & {*listed["requirements.txt"], *listed["requirements-exe.txt"]}
