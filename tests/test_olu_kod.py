"""Ölü kod bekçisi (G-180): programın hiçbir yerinden kullanılmayan modül ve fonksiyon kalmasın.

"Kullanılıyor" = adı `src/`, `araclar/`, `.github/` (iş akışları, kontrol betikleri), `README.md` ya da `*.bat` içinde
geçiyor. Sadece testlerin çağırdığı kod ölü sayılır: uygulamaya bir şey katmaz, bakım yükü ve yanlış ipucu olur.

- Modül: başlangıç noktalarından (`vela.web`, iş akışlarının `python -m` ile çalıştırdığı modüller…)
  içe aktarmayla ulaşılamayan her `src/vela` modülü hatadır.
- Fonksiyon/sınıf: modülün en üst düzeyinde tanımlı, süsleyicisiz (`@app.get` gibi kayıtlar hariç) ve adı
  `src/` kodunda (çağrı, öznitelik, içe aktarma, `getattr` metni) ya da yukarıdaki dosyalarda hiç geçmeyen her ad
  hatadır. Başka bir şeyin aynı adı taşıması kullanılıyor sayılır (kaba ama yanlış alarm vermez).

Gerçekten gerekli bir istisna varsa `IZINLI`'ye nedeniyle eklenir.
"""

import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"

# Modül adı ya da "modül:ad" → neden. Boş kalması hedeflenir.
IZINLI = {
    # Nedensellik motoru başka bir çalışmada geliştiriliyor; bağlanınca kullanılacak.
    "vela.causal.step:run_step": "nedensellik adım adım çalıştırıcı (geliştiriliyor)",
    "vela.causal.sharp:known_causes": "nedensellik bilinen nedenler (geliştiriliyor)",
    # Gece veri hazırlığı: iş akışı gizli vela-veri deposunda (python -m vela.data.nightly).
    "vela.data.nightly": "gece veri hazırlığı (iş akışı vela-veri'de)",
    # G-882: veri karnesi; gece veri hazırlığı (`nightly.prepare`) yazar, komut satırından da okunur.
    "vela.data.readiness": "veri karnesi (gece veri hazırlığından, iş akışı vela-veri'de)",
    # G-780: haber olay kaydı; iş akışı gizli vela-veri deposunda (python -m vela.causal.headline_log).
    "vela.causal.headline_log": "haber olay kaydı (iş akışı vela-veri'de)",
    # G-785: olay kütüphanesi paketi; gece iş akışının son adımı (python -m vela.causal.event_pack).
    "vela.causal.event_pack": "olay kütüphanesi paketi (iş akışı vela-veri'de)",
    # G-787: önceden hesaplanmış olay etkileri; haftalık iş akışı (python -m vela.causal.effect_pack).
    "vela.causal.effect_pack": "olay etkileri tablosu (iş akışı vela-veri'de)",
    # G-798: Wikipedia güncel olaylar kaydı; iş akışı gizli vela-veri deposunda (python -m vela.causal.wiki_log).
    "vela.causal.wiki_log": "Wikipedia olay kaydı (iş akışı vela-veri'de)",
    # G-1602: Olaylar listesine yeni olay önerisi; aynı iş akışının son adımı (python -m vela.causal.event_suggestions).
    "vela.causal.event_suggestions": "yeni olay önerisi (iş akışı vela-veri'de)",
    # G-817: tür doğruluğu ölçümü; elle başlatılan iş akışı gizli vela-veri deposunda (python -m vela.causal.accuracy).
    "vela.causal.accuracy": "tür doğruluğu ölçümü (iş akışı vela-veri'de)",
    # Hizalı tablo (nedensellik altyapısı): doldurulmuş kapanış, nedensellik testleri bağlanınca kullanılacak.
    "vela.data.panel:asof_close": "hizalı tablo yardımcısı (nedensellik altyapısı)",
    # Komut satırı aracı: README ve testler belgeliyor (python -m vela.experiments.run).
    "vela.experiments.run": "deney komut satırı aracı",
    # Sabitler (G-242): testlerin sözleşme olarak okuduğu listeler.
    "vela.research.session:DECISIONS": "aday kararlarının geçerli değerleri (testler bununla denetler)",
    "vela.strategies.rules:INDICATOR_NAMES": "içe aktarma anındaki gösterge listesi (kabul testi G-064)",
    # Hazır koşul → formül metni (G-520): arayüz aynı kuralı kendi yapar (scan-presets.js `formulaOf`); testler her hazır
    # koşulu bununla formüle çevirip çalıştırır. G-672'ye kadar silinen ajan dosyasındaki aynı adlı fonksiyon bunu gizliyordu.
    "vela.scan.presets:render": "hazır koşulların formül sözleşmesi (testler her koşulu bununla doğrular)",
}
# G-1001: sayfanın çağırmadığı ama bilerek duran sunucu yolları → neden.
IZINLI_YOLLAR = {
    "/api/hesap/oturum": "sitenin kapısı çağırır (vela.gate.link, G-1326)",
    "/api/karne": "ileri test karnesi: ekranı G-540'ta kalktı (Yağız: veriyi sakla), biriken kayıtlar bununla ölçülür",
    "/api/karne/zincirler": "ileri test karnesi (G-540)",
    "/api/forward": "ileri test günlüğünün özeti (G-540)",
    "/api/causal/events": "ilişki istatistiği; 25.12'deki çalışmada ele alınacak",
    "/api/causal/effect": "ilişki istatistiği; 25.12'deki çalışmada ele alınacak",
    "/api/causal/stock-view": "ilişki istatistiği; 25.12'deki çalışmada ele alınacak",
    "/api/causal/analog": "ilişki istatistiği; 25.12'deki çalışmada ele alınacak",
}
JS = SRC / "vela" / "web" / "static" / "js"


def _modules() -> dict[str, Path]:
    mods = {}
    for path in SRC.rglob("*.py"):
        name = ".".join(path.relative_to(SRC).with_suffix("").parts)
        mods[name.removesuffix(".__init__")] = path
    return mods


def _imports(name: str, path: Path, mods: dict[str, Path]) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    package = name if path.name == "__init__.py" else name.rsplit(".", 1)[0]
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level:
                parts = package.split(".")[: len(package.split(".")) - (node.level - 1)]
                base = ".".join(parts + ([base] if base else []))
            found.add(base)
            found.update(f"{base}.{alias.name}" for alias in node.names)
    found.update(re.findall(r"[\"'](vela\.[\w.]+)[\"']", path.read_text(encoding="utf-8")))
    result = set()
    for item in found:
        while item:
            if item in mods:
                result.add(item)
            item = item.rsplit(".", 1)[0] if "." in item else ""
    return result


def _outside_texts() -> list[str]:
    paths = [ROOT / "README.md", *ROOT.glob("*.bat"), *(ROOT / "araclar").rglob("*.*"), *(ROOT / ".github").rglob("*.*"),
             *(ROOT / "bulut").rglob("*.*")]  # sunucuda çalıştırılan komutlar (G-1315)
    texts = []
    for path in paths:
        if path.is_file() and path.suffix in {".md", ".bat", ".py", ".ps1", ".sh", ".yml", ".yaml", ".txt"}:
            texts.append(path.read_text(encoding="utf-8", errors="replace"))
    return texts


def test_every_module_is_reachable_from_an_entry_point():
    mods = _modules()
    outside = "\n".join(_outside_texts())
    entries = {name for name in mods if re.search(rf"\b{re.escape(name)}\b", outside)}
    entries |= {"vela", "vela.web.masaustu"}  # paket kökleri ve exe giriş dosyası
    entries |= {f"{name}.__main__" for name in entries}  # `python -m paket`
    seen, stack = set(), [name for name in entries if name in mods]
    while stack:
        name = stack.pop()
        if name not in seen:
            seen.add(name)
            stack.extend(_imports(name, mods[name], mods))
    dead = sorted(name for name in set(mods) - seen if name not in IZINLI and not name.endswith("__main__"))
    assert dead == [], f"Hiçbir giriş noktasından ulaşılamayan modüller: {dead}"


def _used_names(tree: ast.AST) -> list[str]:
    """Koddaki ad kullanımları (çağrı, öznitelik, içe aktarma); metin içindeki geçişler sayılmaz."""
    names = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            names.append(node.id)
        elif isinstance(node, ast.Attribute):
            names.append(node.attr)
        elif isinstance(node, ast.alias):
            names.append(node.name.rsplit(".", 1)[-1])
        elif isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value.isidentifier():
            names.append(node.value)  # getattr(modül, "ad") ve __all__
    return names


def test_every_top_level_function_and_class_is_used():
    mods = _modules()
    trees = {name: ast.parse(path.read_text(encoding="utf-8")) for name, path in mods.items()}
    used = {}
    for tree in trees.values():
        for word in _used_names(tree):
            used[word] = used.get(word, 0) + 1
    outside = "\n".join(_outside_texts())
    dead = []
    for name, tree in sorted(trees.items()):
        for node in tree.body:
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) or node.decorator_list:
                continue
            if used.get(node.name) or re.search(rf"\b{re.escape(node.name)}\b", outside):
                continue
            if f"{name}:{node.name}" not in IZINLI:
                dead.append(f"{name}:{node.name}")
    assert dead == [], f"Sadece testlerin kullandığı (ya da hiç kullanılmayan) fonksiyon/sınıflar: {dead}"


def test_allowlist_has_no_stale_entries():
    mods = _modules()
    for key in IZINLI:
        module, _, attr = key.partition(":")
        assert module in mods, f"IZINLI'deki modül artık yok: {key}"
        if attr:
            assert re.search(rf"^((def|class) )?{attr}\b", mods[module].read_text(encoding="utf-8"), re.M), \
                f"IZINLI'deki ad artık yok: {key}"


def test_every_module_constant_is_used():
    """Modülün en üst düzeyindeki BÜYÜK_HARFLİ sabit ve sınıf içindeki süsleyicili özellik (`@property`) de kodda
    kullanılmalı (G-242): tanımı dışında hiçbir yerde geçmeyen ad ölüdür."""
    mods = _modules()
    trees = {name: ast.parse(path.read_text(encoding="utf-8")) for name, path in mods.items()}
    used = {}
    for tree in trees.values():
        for node in ast.walk(tree):
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
                used[node.id] = used.get(node.id, 0) + 1
            elif isinstance(node, ast.Attribute):
                used[node.attr] = used.get(node.attr, 0) + 1
            elif isinstance(node, ast.alias):
                used[node.name.rsplit(".", 1)[-1]] = 1
            elif isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value.isidentifier():
                used[node.value] = 1
    outside = "\n".join(_outside_texts())
    dead = []
    for name, tree in sorted(trees.items()):
        defined = []
        for node in tree.body:
            targets = node.targets if isinstance(node, ast.Assign) else [node.target] if isinstance(node, ast.AnnAssign) else []
            defined += [target.id for target in targets if isinstance(target, ast.Name) and target.id.isupper()]
            if isinstance(node, ast.ClassDef):
                defined += [item.name for item in node.body if isinstance(item, ast.FunctionDef) and any(
                    isinstance(d, ast.Name) and d.id == "property" for d in item.decorator_list)]
        for word in defined:
            if word.startswith("__") or used.get(word) or re.search(rf"\b{re.escape(word)}\b", outside):
                continue
            if f"{name}:{word}" not in IZINLI:
                dead.append(f"{name}:{word}")
    assert dead == [], f"Tanımı dışında kullanılmayan sabit/özellikler: {dead}"


def test_every_javascript_export_is_used():
    """Arayüz modüllerinin dışa açtığı (`export`) her ad kendi dosyasında, başka bir modülde, index.html'de ya da
    JS testlerinde (`tests/js`) kullanılmalı (G-242)."""
    files = {path.name: path.read_text(encoding="utf-8") for path in sorted(JS.glob("*.js"))}
    others = (JS.parent / "index.html").read_text(encoding="utf-8") + "\n".join(
        path.read_text(encoding="utf-8") for path in sorted((ROOT / "tests" / "js").glob("*.mjs")))
    dead = []
    for name, text in files.items():
        rest = others + "\n".join(body for other, body in files.items() if other != name)
        for match in re.finditer(r"^export\s+(?:async\s+)?(?:function\*?|const|let|class)\s+([A-Za-z_$][\w$]*)", text, re.M):
            word = re.escape(match.group(1))
            pattern = rf"(?<![\w$]){word}(?![\w$])"
            if len(re.findall(pattern, text)) < 2 and not re.search(pattern, rest):
                dead.append(f"{name}:{match.group(1)}")
    assert dead == [], f"Hiçbir yerde kullanılmayan dışa açık adlar: {dead}"


def test_every_server_route_is_called_by_the_page():
    """Sayfanın (`js/`, `index.html`) hiç çağırmadığı `/api` yolu ölüdür; bilerek duranlar `IZINLI_YOLLAR`'da (G-1001)."""
    page = "\n".join(path.read_text(encoding="utf-8") for path in [*sorted(JS.glob("*.js")), JS.parent / "index.html"])
    routes = set()
    for path in sorted((SRC / "vela" / "web").glob("*.py")):
        routes.update(re.findall(r'@app\.(?:get|post|put|delete|patch)\(\s*"(/api/[^"]+)"', path.read_text(encoding="utf-8")))
    assert len(routes) > 100
    dead = {route for route in routes if not re.search(re.escape(route.split("{")[0].rstrip("/")) + r"(?![\w-])", page)}
    assert dead == set(IZINLI_YOLLAR), "Sayfanın çağırmadığı yollar (ya da artık çağrılan / silinen istisnalar)"


def test_every_import_is_used():
    """Modülün içe aktarıp kendisi hiç kullanmadığı ad kalmasın (G-1293).

    Başka bir modül ya da test adı bu modül üzerinden okuyorsa (`modül.AD`, `from modül import AD`, "vela.x.modül.AD")
    ya da satırda `# noqa: F401` varsa içe aktarma kalır. Paket kökleri (`__init__.py`) dışarıya ad sunar: bakılmaz."""
    mods = _modules()
    sources = {name: path.read_text(encoding="utf-8") for name, path in mods.items()}
    tests = [path.read_text(encoding="utf-8") for path in sorted((ROOT / "tests").rglob("*.py"))]
    everything = "\n".join([*sources.values(), *_outside_texts(), *tests])
    dead = []
    for name, text in sorted(sources.items()):
        if mods[name].name == "__init__.py":
            continue
        tree, lines = ast.parse(text), text.splitlines()
        used = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
        used |= {node.value for node in ast.walk(tree)  # __all__, getattr(modül, "ad")
                 if isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value.isidentifier()}
        for node in ast.walk(tree):  # tırnak içinde yazılmış tür: "pd.Series | MixedCash"
            for quoted in (getattr(node, "annotation", None), getattr(node, "returns", None)):
                if isinstance(quoted, ast.Constant) and isinstance(quoted.value, str):
                    used |= {inner.id for inner in ast.walk(ast.parse(quoted.value, mode="eval")) if isinstance(inner, ast.Name)}
        short = name.rsplit(".", 1)[-1]
        for node in tree.body:
            if not isinstance(node, (ast.Import, ast.ImportFrom)) or getattr(node, "module", None) == "__future__":
                continue
            if "noqa: F401" in "\n".join(lines[node.lineno - 1:node.end_lineno]):
                continue
            for alias in node.names:
                bound = alias.asname or alias.name.split(".")[0]
                if bound in used or (isinstance(node, ast.Import) and "." in alias.name and not alias.asname):
                    continue  # `import paket.modül`: modülü yüklemek için yazılır (ör. göstergeleri kaydeder)
                if not re.search(rf"\b{re.escape(short)}\.{re.escape(bound)}\b"
                                 rf"|from {re.escape(name)} import [^\n]*\b{re.escape(bound)}\b", everything):
                    dead.append(f"{name}:{bound} (satır {node.lineno})")
    assert dead == [], f"İçe aktarılıp kullanılmayan adlar: {dead}"
