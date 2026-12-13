"""G-710 (13.12): depo kalıntıları temizliği. Silinenler geri gelmez, biten görevler arşivde kalır."""

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def tracked(path: str) -> bool:
    return bool(subprocess.run(["git", "ls-files", path], cwd=ROOT, capture_output=True, text=True).stdout.strip())


def test_error_log_of_a_run_is_not_in_the_repo():
    """Programın hata kaydı (`veri/hatalar.jsonl`) kullanıcı verisidir: depoya girmez."""
    assert not tracked("veri/hatalar.jsonl")
    assert "/veri/hatalar.jsonl" in (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()


def test_one_off_converter_is_gone():
    assert not (ROOT / "araclar" / "gecmis_uyelik.py").exists()


def test_backlog_holds_only_open_tasks():
    """Biten (`[x]`) görevler `BACKLOG_ARSIV.md`'ye taşınır; ajan bölümleri kalmaz."""
    text = (ROOT / "BACKLOG.md").read_text(encoding="utf-8")
    assert not re.search(r"(?m)^## \[x\]", text)
    assert "Durma noktası" not in text
    assert re.search(r"(?m)^## \[x\] G-160", (ROOT / "BACKLOG_ARSIV.md").read_text(encoding="utf-8"))


def test_roadmap_keeps_only_the_principles():
    """`YOL_HARITASI.md` sadece mimari ilkeleri tutar; kaynak koddaki "ilke 2/3" göndermeleri geçerli kalır."""
    text = (ROOT / "YOL_HARITASI.md").read_text(encoding="utf-8")
    assert "Gemini mi, Cursor mu" not in text
    assert "**Eklentiler kayıt sistemiyle eklenir**" in text and "**Deneyler veridir.**" in text
