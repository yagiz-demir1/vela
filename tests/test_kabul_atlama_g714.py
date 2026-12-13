"""G-714 (13.12): görevi biten kabul testi kendini atlamaz.

Kabul testi görevden önce yazılır ve kod yokken kendini atlar (`GOREV_SABLONU.md`). Görev bitince atlama kalırsa
ileride modül bozulduğunda (ör. içe aktarma hatası) test sessizce atlanır, hata görünmez.
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKIPS = re.compile(r"importorskip|pytest\.skip\(")


def finished_tasks() -> set[str]:
    text = "".join((ROOT / name).read_text(encoding="utf-8") for name in ("BACKLOG.md", "BACKLOG_ARSIV.md"))
    return set(re.findall(r"(?m)^## \[x\] (G-\d+)", text))


def test_finished_acceptance_tests_do_not_skip():
    done = finished_tasks()
    files = sorted((ROOT / "tests" / "kabul").glob("test_kabul_g*.py"))
    assert files
    skipping = [path.name for path in files
                if f"G-{re.search(r'g(\d+)', path.name).group(1)}" in done and SKIPS.search(path.read_text(encoding="utf-8"))]
    assert skipping == []
