"""AL / SAT kuralları (G-2341) göstergenin gerçekten ürettiği sütunlara bakmalı; yoksa ayar açılır ama işaret çıkmaz."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from vela.indicators import registry

MODULE = Path(__file__).resolve().parents[1] / "src/vela/web/static/js/indicator-signals.js"


def test_signal_rules_use_indicator_output_columns():
    node = shutil.which("node")
    if node is None:
        pytest.skip("node yok")
    script = (f"import {{ signalRule }} from {json.dumps(MODULE.as_uri())};"
              f"console.log(JSON.stringify({json.dumps(registry.names())}.map((name) => [name, signalRule(name)])));")
    done = subprocess.run([node, "--input-type=module", "-e", script], check=True, capture_output=True, text=True,
                          encoding="utf-8")
    rules = {name: rule for name, rule in json.loads(done.stdout) if rule}
    assert len(rules) > 50
    wrong = {}
    for name, rule in rules.items():
        columns = registry.get(name).outputs or [name]
        missing = [rule[key] for key in ("line", "a", "b", "upper", "lower", "value") if rule.get(key) and rule[key] not in columns]
        if missing:
            wrong[name] = (missing, columns)
    assert wrong == {}
