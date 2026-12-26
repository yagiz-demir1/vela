"""Tekrar eden kod bekçisi (G-440): aynı gövdeli fonksiyon iki yerde yazılmasın.

Kopyalanan yardımcı bir yerde düzeltilince diğerinde eski hali kalır; bakım yükü olur. 12.12 taramasında 17 sayfada (18 kez)
aynı 4 satırlık durum satırı fonksiyonu, 5 sayfada aynı tablo mesaj satırı ve Python'da iki kopya bulunmuştu; hepsi
ortak bir yere taşındı (`static/js/dom.js`, `vela.web.portfolio_measure`, `vela.web.version`).

- Python (`src/`): gövdesi (belge metni hariç) ve parametreleri aynı, en az `MIN_NODES` sözdizimi düğümlü fonksiyonlar.
- JavaScript (`static/js`): en üst düzeyde `function ad(...) { ... }` gövdesi aynı ve en az `MIN_JS_CHARS` karakter
  olanlar. Karşılaştırmadan önce boşluklar atılır, metinler (ör. `'alarm-durum'`) ve parametre adları eşitlenir: sadece
  hangi öğeye yazdığı farklı olan kopyalar da yakalanır (adı farklı olsa da).

Gerçekten gerekli bir istisna `IZINLI`'ye nedeniyle eklenir.
"""

import ast
import hashlib
import re
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
JS = SRC / "vela" / "web" / "static" / "js"
MIN_NODES = 25
MIN_JS_CHARS = 60

# "dosya:fonksiyon" kümeleri → neden. Boş kalması hedeflenir.
IZINLI: dict[frozenset, str] = {}


def _python_groups() -> list[set[str]]:
    groups = defaultdict(set)
    for path in sorted(SRC.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            body = node.body
            if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
                body = body[1:]  # belge metni sayılmaz
            module = ast.Module(body=body, type_ignores=[])
            if sum(1 for _ in ast.walk(module)) < MIN_NODES:
                continue
            key = hashlib.sha256((ast.dump(node.args) + ast.dump(module)).encode()).hexdigest()
            groups[key].add(f"{path.relative_to(ROOT).as_posix()}:{node.name}")
    return [names for names in groups.values() if len(names) > 1]


STRING = re.compile(r"'(?:[^'\\\n]|\\.)*'|\"(?:[^\"\\\n]|\\.)*\"")


def _javascript_groups() -> list[set[str]]:
    groups = defaultdict(set)
    pattern = re.compile(r"^(?:export )?(?:async )?function (\w+)\s*\(([^)]*)\)\s*\{(.*?)^\}", re.M | re.S)
    for path in sorted(JS.glob("*.js")):
        for match in pattern.finditer(path.read_text(encoding="utf-8")):
            params = [part.split("=")[0].strip() for part in match.group(2).split(",") if part.strip()]
            body = STRING.sub("M", match.group(3))
            for number, param in enumerate(params):
                body = re.sub(rf"\b{re.escape(param)}\b", f"P{number}", body)
            body = f"{len(params)}:" + re.sub(r"\s+", "", body)
            if len(body) >= MIN_JS_CHARS:
                groups[body].add(f"js/{path.name}:{match.group(1)}")
    return [names for names in groups.values() if len(names) > 1]


def _report(groups: list[set[str]]) -> list[str]:
    allowed = set(IZINLI)
    return [", ".join(sorted(names)) for names in groups if frozenset(names) not in allowed]


def test_no_duplicate_python_functions():
    duplicates = _report(_python_groups())
    assert not duplicates, "Aynı gövdeli fonksiyonlar (birini ortak yere taşı):\n" + "\n".join(duplicates)


def test_no_duplicate_javascript_functions():
    duplicates = _report(_javascript_groups())
    assert not duplicates, "Aynı gövdeli JS fonksiyonları (dom.js gibi ortak modüle taşı):\n" + "\n".join(duplicates)


def test_allowlist_has_no_stale_entries():
    found = {frozenset(names) for names in _python_groups() + _javascript_groups()}
    stale = [", ".join(sorted(names)) for names in IZINLI if names not in found]
    assert not stale, "IZINLI'de artık tekrar etmeyen kayıt var (sil):\n" + "\n".join(stale)
