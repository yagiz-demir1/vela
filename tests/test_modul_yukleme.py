"""G-2244, G-2246: her modül tek başına yüklenir; strateji yolu Nedensellik'i yüklemez."""

import json
import subprocess
import sys

# Modüller tek süreçte yüklenir: her birinden önce yalnız vela'nın modülleri unutulur, pandas yeniden yüklenmez.
SCRIPT = """
import importlib, json, pkgutil, sys
import vela
names = [info.name for info in pkgutil.walk_packages(vela.__path__, "vela.") if not info.name.endswith("__main__")]
failed, causal = {}, []
for name in names:
    for loaded in [key for key in sys.modules if key == "vela" or key.startswith("vela.")]:
        del sys.modules[loaded]
    try:
        importlib.import_module(name)
    except ImportError as error:
        failed[name] = str(error)
    if any(key.startswith("vela.causal") for key in sys.modules):
        causal.append(name)
print(json.dumps({"count": len(names), "failed": failed, "causal": causal}))
"""
STRATEGY_PATH = ("vela.indicators", "vela.strategies", "vela.engine", "vela.metrics", "vela.research", "vela.validation",
                 "vela.forward", "vela.web.batch_api", "vela.web.strategy_test_api")


def test_modules_load_alone_and_strategies_do_not_read_the_causal_part():
    """Döngüsel içe aktarma yükleme sırasına göre gizlenir; tek başına çalıştırılan testi düşürüyordu."""
    done = subprocess.run([sys.executable, "-c", SCRIPT], capture_output=True, text=True, timeout=300)
    assert done.returncode == 0, done.stderr[-2000:]
    found = json.loads(done.stdout.splitlines()[-1])
    assert found["count"] > 300 and found["failed"] == {}
    assert [name for name in found["causal"] if name.startswith(STRATEGY_PATH)] == []
