"""19.12: Claude Code proje ayarları (`.claude/settings.json`): geçerli JSON olmalı ve önbellek ile gizli
anahtar dosyalarını okuma yasağını içermeli (token tasarrufu ve `.env` koruması)."""

import json
from pathlib import Path

AYARLAR = Path(__file__).resolve().parents[1] / ".claude" / "settings.json"


def test_claude_ayarlari_onbellegi_ve_gizli_dosyalari_okumayi_yasaklar():
    yasaklar = json.loads(AYARLAR.read_text(encoding="utf-8"))["permissions"]["deny"]
    assert "Read(./.cache/**/*)" in yasaklar
    assert "Read(./**/*.env)" in yasaklar
