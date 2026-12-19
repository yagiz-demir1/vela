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


def test_agents_reads_recent_decisions_in_full_and_old_ones_by_title():
    """08.12 Yağız onayı: KARARLAR.md 108 KB; her çalışmada son kararlar tam, eskilerin başlıkları okunur.
    19.12 Yağız onayı: tam okunan son karar sayısı 15 → 5 (token tasarrufu)."""
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert "son 5 kararın tamamını" in agents and "sadece başlıklarını" in agents


def test_agents_reads_backlog_top_task_and_short_progress():
    """19.12 Yağız onayı (token tasarrufu): BACKLOG.md'den sadece ilk açık göreve kadar olan kısım tam, gerisi başlık;
    ILERLEME.md'nin son 10 satırı."""
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert "işaretlenmemiş ilk görevin sonuna kadar" in agents
    assert "`ILERLEME.md`'nin son 10 satırını" in agents


def test_old_decisions_live_in_the_archive_and_decisions_stay_short():
    """19.12 Yağız onayı: eski kararlar KARARLAR_ARSIV.md'de (her çalışmada okunmaz, Grep ile aranır).
    KARARLAR.md 60 kararı geçerse en eskiler arşive taşınır, 40 karar kalır (AGENTS.md 7. adım)."""
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert "KARARLAR_ARSIV.md" in agents
    archive = (ROOT / "KARARLAR_ARSIV.md").read_text(encoding="utf-8")
    assert archive.count("\n## ") > 0
    count = sum(line.startswith("## ") for line in (ROOT / "KARARLAR.md").read_text(encoding="utf-8").splitlines())
    assert count <= 60, f"KARARLAR.md {count} karar: en eskileri KARARLAR_ARSIV.md'nin sonuna taşı, 40 kalsın"
