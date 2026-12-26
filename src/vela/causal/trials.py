"""Nedensellik denemeleri: kayıt, Benjamini-Hochberg düzeltmesi, bulma / doğrulama dönemi ve hüküm (G-142).

Neden: bir zincir ne kadar çok denemeyle bulunduysa p-değeri o kadar az şey söyler. Bu yüzden:
1. **Her deneme kaydedilir** (`Register`, JSON satırları): kim önerdi (`hipotez`, `arama`, `gemini`), tarif, bulma ve
   doğrulama p-değerleri, hüküm. Aramada ve yapay zeka önerisinde her aday bir denemedir.
2. **Bulma dönemi** 2000'den ayrım tarihinin önceki gününe, **doğrulama dönemi** ayrım tarihinden bugüne (`periods`).
   Zincir önce bulma döneminde ölçülür; sonra aynı tarif, hiç değiştirilmeden, doğrulama döneminde tekrar ölçülür.
   Ayrım tarihi ayardır (G-740, Yağız 13.12): varsayılanı stratejilerin sabit final sınırı `config.HOLDOUT_START`
   (2024-11-29), böylece iki araç aynı görülmemiş dönemi kullanır. Kayıt satırı kendi ayrımını (`split`) saklar;
   alanı olmayan eski satırlar 2018-01-01 ayrımıyla ölçülmüştür (`LEGACY_SPLIT`). Hükümler yeniden hesaplanmaz: eski
   doğrulama dönemi yeni ayrımda bulma dönemine girer, aynı zinciri yeniden ölçmek yeni bir denemedir.
3. **Benjamini-Hochberg:** kayıttaki bütün denemelerin bulma p-değerleri birlikte düzeltilir (yanlış keşif oranı
   `q`, varsayılan 0,05). Düzeltmeye giren p, kümelenme düzeltmeli normal yaklaşımı (`p_analytic`, G-147): kaydırma testi 1/1001'den küçük p
   veremez ve büyük ailede hiçbir şey geçemezdi. Kaydırma p'si ayrıca < 0,05 olmalı (kümelenme kontrolü). Yeni deneme eklendikçe eskilerin düzeltilmiş değeri de değişir; `fdr_table` güncel hâli verir.

Hüküm (`verdict`):
- `destekleniyor`: bulma döneminde FDR'den geçti ve doğrulama döneminde aynı yönde p < 0,05 (doğrudan yol okuması).
- `desteklenmiyor`: bulmada geçemedi, ya da doğrulamada tutmadı.
- `ters`: bulmada şans sınırının dışında ama yazıldığı yönün tersine (yol beklenenden **az** gerçekleşiyor).
- `belirsiz`: bir dönemde örnek yetersiz (n < 30) ya da doğrulama dönemi boş.
Aileler (G-370): geniş (derin) arama binlerce aday tarar; bu adaylar ana aileye girseydi elle yazılan her zincirin
düzeltilmiş değeri bozulurdu. Kayıt satırındaki `family` alanı aileyi ayırır (yoksa ana aile); düzeltme her ailede
ayrı yapılır. Adlı ailede ikinci bir süzgeç vardır: doğrulama dönemi de aramanın finalistleri arasında paylaşılır,
bu yüzden ailenin doğrulamaya çıkan **bütün** zincirlerinin doğrulama p-değerleri (`p_confirmation_fdr`) birlikte
Benjamini-Hochberg'den geçer; geçemeyen zincir "desteklenmiyor"dur. Aramayla bulunan zincirde doğrulama p'si bütün
yolun p'si ile her adımın yolda kalanlar arasındaki koşullu p'sinin (`direct.step_p`) **en büyüğüdür**: bütün yol tek
güçlü adım sayesinde anlamlı çıkabilir, araya şansla girmiş bir halka ancak böyle elenir (doğrulama dönemi seçimde
kullanılmadığı için adım testleri yansızdır).

Doğrulama dönemi tek kullanımlıktır: bir tarif doğrulamada tutmadı diye değiştirilip yeniden denenirse bu yeni bir
denemedir ve kayda girer. Öngörü gücü nedensellik değildir.
"""

from __future__ import annotations

import json
import math
import os
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from vela import config
from vela.causal import chain, clock
from vela.data.atomic import atomic_write_text

START = "2000-01-01"
DEFAULT_SPLIT = config.HOLDOUT_START  # G-740: stratejilerin final sınırıyla aynı gün
LEGACY_SPLIT = "2018-01-01"  # 13.12'ye kadar sabitti; `split` alanı olmayan kayıt satırları bununla ölçüldü
MIN_SPLIT = "2005-01-01"  # bulma dönemi en az 5 yıl
MIN_CONFIRMATION_DAYS = 365  # doğrulama dönemi en az 1 yıl
SETTINGS = "ayarlar.json"
Q = 0.05
ALPHA = 0.05
KEPT_P = 0.2  # geniş aramada kayda tek tek yazılan en büyük tarama p'si; üstü sadece sayılır (`screened_more`)
DEFAULT_DIR = Path("veri") / "nedensellik"
NOTE = ("Öngörü gücü nedensellik değildir: ortak bir üçüncü neden aynı sırayı üretebilir. Bulma p-değeri kayıttaki "
        "{n} denemeyle birlikte Benjamini-Hochberg ile düzeltildi. Doğrulama dönemi tek kullanımlıktır: tarif "
        "değişirse yeni denemedir.")
FILE = "denemeler.jsonl"


def periods(split: str) -> tuple[tuple[str, str], tuple[str, None]]:
    """(bulma, doğrulama) dönemi: bulma ayrımın önceki gününde biter, doğrulama ayrım gününde başlar."""
    day = pd.Timestamp(split)
    return (START, (day - pd.Timedelta(days=1)).strftime("%Y-%m-%d")), (day.strftime("%Y-%m-%d"), None)


def _day_text(text: str, edge: str) -> str:
    """Yıl başı / yıl sonu gün sadece yılla yazılır (2018-01-01 → "2018"), öbürü gün.ay.yıl."""
    day = pd.Timestamp(text)
    return str(day.year) if day.strftime("%m-%d") == edge else day.strftime("%d.%m.%Y")


def period_text(period) -> str:
    """Dönem etiketi: ("2000-01-01", "2024-11-28") → "2000–28.11.2024"; ("2024-11-29", None) → "29.11.2024–"."""
    start, end = (list(period) + [None, None])[:2] if period else (None, None)
    return (f"{_day_text(start, '01-01') if start else ''}–{_day_text(end, '12-31') if end else ''}")


def split_bounds(today: str | None = None) -> tuple[str, str]:
    """Seçilebilen en erken ve en geç ayrım (doğrulama en az `MIN_CONFIRMATION_DAYS` gün sürsün)."""
    latest = pd.Timestamp(today or pd.Timestamp.today().normalize()) - pd.Timedelta(days=MIN_CONFIRMATION_DAYS)
    return MIN_SPLIT, latest.strftime("%Y-%m-%d")


def _valid_split(value, today: str | None = None) -> str:
    try:
        day = pd.Timestamp(str(value))
    except ValueError as exc:
        raise ValueError(f"Ayrım tarihi okunamadı: {value}") from exc
    text = day.strftime("%Y-%m-%d")
    low, high = split_bounds(today)
    if not low <= text <= high:
        raise ValueError(f"Ayrım tarihi {low} ile {high} arasında olmalı (bulma en az 5 yıl, doğrulama en az 1 yıl).")
    return text


def default_split() -> str:
    """Ayar kaydedilmemişse kullanılan ayrım: `VELA_NEDENSELLIK_AYRIM` (testler) ya da `DEFAULT_SPLIT`."""
    return os.environ.get("VELA_NEDENSELLIK_AYRIM") or DEFAULT_SPLIT


# Windows'ta okunmakta olan dosyanın yerine yenisi konamaz (PermissionError): okuma ve yazma sıraya girer.
_SETTINGS_LOCK = threading.Lock()


def _settings_path(folder) -> Path:
    return Path(folder if folder is not None else (os.environ.get("VELA_NEDENSELLIK_DIR") or DEFAULT_DIR)) / SETTINGS


def split_date(folder=None) -> str:
    """Kayıt klasöründeki ayardan ayrım tarihi; dosya yoksa ya da bozuksa `default_split()`."""
    try:
        with _SETTINGS_LOCK:
            text = _settings_path(folder).read_text(encoding="utf-8")
        return _valid_split(json.loads(text)["ayrim"])
    except (OSError, ValueError, KeyError, TypeError):
        return default_split()


def save_split(value: str | None, folder=None, *, today: str | None = None) -> str:
    """Ayrımı kaydeder (boş: ayarı siler, varsayılana döner). Geçersiz tarih → ValueError. Döner: geçerli ayrım."""
    path = _settings_path(folder)
    if value in (None, ""):
        with _SETTINGS_LOCK:
            path.unlink(missing_ok=True)
        return default_split()
    text = _valid_split(value, today)
    with _SETTINGS_LOCK:
        atomic_write_text(path, json.dumps({"ayrim": text}))  # okuyan boş ya da yarım dosya görmez (G-1121)
    return text


def benjamini_hochberg(pvalues: list[float], q: float = Q) -> tuple[list[bool], list[float]]:
    """Verilen sıradaki p-değerleri için (geçti mi, düzeltilmiş değer). NaN olanlar sayılmaz ve geçmez."""
    valid = [(p, i) for i, p in enumerate(pvalues) if p is not None and not math.isnan(p)]
    m = len(valid)
    passed = [False] * len(pvalues)
    adjusted = [float("nan")] * len(pvalues)
    if m == 0:
        return passed, adjusted
    ordered = sorted(valid)
    largest = 0
    for rank, (p, _) in enumerate(ordered, 1):
        if p <= rank / m * q:
            largest = rank
    running = 1.0
    for rank in range(m, 0, -1):
        p, index = ordered[rank - 1]
        running = min(running, p * m / rank)
        adjusted[index] = running
        passed[index] = rank <= largest
    return passed, adjusted


def _clean(value):
    """JSON'a uygun: NaN → None, demet → liste, pandas sayıları → Python."""
    if isinstance(value, dict):
        return {k: _clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_clean(v) for v in value]
    if isinstance(value, float) and math.isnan(value):
        return None
    if hasattr(value, "item"):
        return _clean(value.item())
    return value


_THREAD_LOCKS: dict[str, threading.Lock] = {}
_THREAD_LOCKS_GUARD = threading.Lock()


@contextmanager
def _locked(path: Path):
    """Dosya başına kilit (G-151): aynı süreçte iş parçacığı kilidi, süreçler arasında yanındaki `.kilit` dosyasında
    işletim sistemi kilidi (Windows'ta msvcrt, diğerlerinde fcntl). Kilit dosyası silinmez; boştur."""
    key = str(Path(path).resolve())
    with _THREAD_LOCKS_GUARD:
        thread_lock = _THREAD_LOCKS.setdefault(key, threading.Lock())
    with thread_lock, open(f"{key}.kilit", "a+b") as handle:
        if os.name == "nt":
            import msvcrt

            handle.seek(0)
            for attempt in range(6):  # her deneme ~10 sn bekler; bir dakikada alınamazsa hata
                try:
                    msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
                    break
                except OSError:
                    if attempt == 5:
                        raise
            try:
                yield
            finally:
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


class Register:
    """Deneme kaydı: her satır bir JSON nesnesi; sadece eklenir.

    Dosya her okuma ve ekleme öncesi yeniden okunur: aynı dosyaya iki yerden (program ve arama) yazılsa da numaralar
    çakışmaz ve FDR ailesi eksik kalmaz. Yarım kalmış (okunamayan) satır atlanır ve `skipped` ile sayılır.
    """

    def __init__(self, path: str | os.PathLike | None = None):
        self.path = Path(path) if path else Path((os.environ.get("VELA_NEDENSELLIK_DIR") or DEFAULT_DIR)) / FILE
        self.skipped = 0
        self._rows: list[dict] = []
        self._load()

    def _load(self) -> None:
        rows, skipped = [], 0
        if self.path.exists():
            with open(self.path, encoding="utf-8") as handle:
                for line in handle:
                    if not line.strip():
                        continue
                    try:
                        rows.append(json.loads(line))
                    except ValueError:
                        skipped += 1
        self._rows, self.skipped = rows, skipped

    def all(self) -> list[dict]:
        self._load()
        return list(self._rows)

    def count(self) -> int:
        return len(self.all())

    def add(self, record: dict) -> dict:
        """Satır ekler. Okuma, numara verme ve yazma tek kilit altında (G-151): aynı anda yazan iş parçacıkları ve
        süreçler aynı numarayı almaz. Dosya satır sonu olmadan bitiyorsa (yazarken kapanmış) önce satır sonu eklenir;
        yoksa yeni satır yarım satıra yapışır, ikisi birden okunamazdı."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with _locked(self.path):
            self._load()
            row = _clean(dict(record))
            row.setdefault("id", max([r.get("id") or 0 for r in self._rows] + [0]) + 1)
            row.setdefault("created_at", datetime.now(timezone.utc).isoformat(timespec="seconds"))
            with open(self.path, "ab+") as handle:
                handle.seek(0, os.SEEK_END)
                prefix = b""
                if handle.tell():
                    handle.seek(-1, os.SEEK_END)
                    if handle.read(1) != b"\n":
                        prefix = b"\n"
                handle.seek(0, os.SEEK_END)
                handle.write(prefix + (json.dumps(row, ensure_ascii=False) + "\n").encode("utf-8"))
                handle.flush()
                os.fsync(handle.fileno())
            self._rows.append(row)
        return row


def _family(rows: list[dict], family: str | None = None) -> tuple[list[float], list[int | None]]:
    """Ailedeki bütün p-değerleri: her satırın `p_discovery`'si ve arama satırlarının taradığı adayların p'leri.

    Döner: (p listesi, her p için satır sırası). Taranan adaylar sonuçta tek tek görünmez ama düzeltmede sayılır.
    `family`: sadece bu ailenin satırları (None: ana aile, `family` alanı olmayan satırlar).
    """
    pvalues, owners = [], []
    for i, row in enumerate(rows):
        if (row.get("family") or None) != family:
            continue
        if row.get("p_discovery") is not None:
            pvalues.append(float(row["p_discovery"]))
            owners.append(i)
        for p in row.get("screened_p") or []:
            pvalues.append(float("nan") if p is None else float(p))  # None: yetersiz örnek, sayılmaz
            owners.append(None)
        more = int(row.get("screened_more") or 0)  # tek tek yazılmayan (p > KEPT_P) adaylar: aileyi büyütür, geçemez
        pvalues.extend([1.0] * more)
        owners.extend([None] * more)
    return pvalues, owners


def family_size(register: Register, family: str | None = None) -> int:
    return len(_family(register.all(), family)[0])


def _holdout(rows: list[dict], family: str) -> tuple[list[float], list[int]]:
    """Adlı ailenin doğrulamaya çıkan zincirleri: (doğrulama p'leri, satır sıraları)."""
    picked = [(float(row["p_confirmation_fdr"]), i) for i, row in enumerate(rows)
              if (row.get("family") or None) == family and row.get("spec") and row.get("p_confirmation_fdr") is not None]
    return [p for p, _ in picked], [i for _, i in picked]


def _ends(spec: dict | None) -> dict:
    """Zincirin nedeni ve hedefi (sütun adları): kayıt tablosunda hangi zincir olduğu okunsun (G-1495)."""
    cause, steps = (spec or {}).get("cause") or {}, (spec or {}).get("steps") or []
    return {"cause": cause.get("column"), "target": steps[-1].get("column") if steps else None}


def _before_clock(row: dict) -> bool:
    """G-1597 öncesi ölçülmüş ve saat kuralının değiştirdiği zincir: bir düğüm, öncekinden sonra değil önce kapanıyor. O
    ölçümde ilk günün tepkisi öngörü sayılmıştı."""
    if row.get("clock") or not row.get("spec"):
        return False
    spec = row["spec"]
    return any(item["timing"].wait for item in chain.timed(spec["cause"]["column"], spec["steps"]))


def fdr_table(register: Register, q: float = Q) -> list[dict]:
    """Kayıttaki bütün denemeler için güncel FDR sonucu (kayıt sırasıyla).

    `verdict` deneme anındaki hüküm, `verdict_now` bugünkü aileyle: sonraki denemeler bir zincirin düzeltilmiş değerini
    eşiğin üstüne ittiyse "destekleniyor" artık "desteklenmiyor" okunur. Saat kuralından önce ölçülmüş ve o kuralın
    değiştirdiği zincir "belirsiz" okunur (`_before_clock`): yeniden ölçülmeli.
    """
    rows = register.all()
    by_row: dict[int, tuple] = {}
    for name in dict.fromkeys((row.get("family") or None) for row in rows):  # her aile kendi içinde düzeltilir
        pvalues, owners = _family(rows, name)
        passed, adjusted = benjamini_hochberg(pvalues, q)
        held = set(range(len(rows)))  # ana ailede ikinci süzgeç yok
        if name is not None:
            conf_p, conf_rows = _holdout(rows, name)
            held = {i for i, ok in zip(conf_rows, benjamini_hochberg(conf_p, q)[0]) if ok}
        for k, owner in enumerate(owners):
            if owner is not None:
                by_row[owner] = (passed[k], adjusted[k], len(pvalues), name, owner in held)
    table = []
    for i, row in enumerate(rows):
        if i not in by_row:
            continue  # arama satırı: kendi p'si yok, taradıkları aileye girdi
        ok, q_value, size, name, held = by_row[i]
        original = row.get("verdict")
        now, old_clock = original, False
        if original == "destekleniyor" and not (ok and held):
            now = "desteklenmiyor"  # sonraki denemeler düzeltilmiş değeri eşiğin üstüne itti
        elif original == "destekleniyor" and _before_clock(row):
            now, old_clock = "belirsiz", True
        table.append({"id": row.get("id"), "source": row.get("source"), "label": row.get("label"),
                      "p_discovery": row.get("p_discovery"), "q_value": q_value, "passed": ok,
                      "verdict": original, "verdict_now": now, "old_clock": old_clock, "suspicious": row.get("suspicious"),
                      "family": size, "family_name": name, "split": row.get("split") or LEGACY_SPLIT,
                      "n_confirmation": row.get("n_confirmation"), **_ends(row.get("spec"))})
    return table


def _direct_p(result: dict, key: str = "p_value") -> float:
    value = result["direct"][key]
    return float("nan") if value is None else float(value)


def verdict(discovery: dict, confirmation: dict, fdr_passed: bool, alpha: float = ALPHA,
            holdout_passed: bool = True, holdout_reason: str | None = None) -> tuple[str, str]:
    """(hüküm, kısa neden). Zincir ancak yazıldığı yönde (fark > 0) olursa desteklenir; ters giden zincir "ters".
    `holdout_passed=False` (adlı aile): doğrulamada tutsa da finalistler arası düzeltmeden geçemedi."""
    if discovery["yetersiz"]:
        return "belirsiz", "bulma döneminde örnek yetersiz (n < 30)"
    if not fdr_passed:
        return "desteklenmiyor", "bulma döneminde çoklu deneme düzeltmesinden geçemedi"
    p_disc = _direct_p(discovery)
    if math.isnan(p_disc) or p_disc >= alpha:
        return "desteklenmiyor", "bulma döneminde kaydırma testi şans sınırının içinde (kümelenme)"
    if discovery["direct"]["lift"] <= 0:
        return "ters", "bulma döneminde yol, yazıldığı yönün tersine daha az gerçekleşiyor (fark ≤ 0)"
    if confirmation["yetersiz"] or confirmation["direct"]["n"] == 0:
        return "belirsiz", "doğrulama döneminde örnek yetersiz"
    p_conf = _direct_p(confirmation)
    if math.isnan(p_conf):
        return "belirsiz", "doğrulama döneminde şans testi yapılamadı (dönem çok kısa)"
    if confirmation["direct"]["lift"] > 0 and p_conf < alpha:
        if not holdout_passed:
            return "desteklenmiyor", (holdout_reason or
                                      "doğrulama döneminde finalistler arası düzeltmeden geçemedi (geniş arama)")
        reason = "bulma ve doğrulama dönemlerinde aynı yönde ve şans sınırının dışında"
        if discovery["suspicious"] or confirmation["suspicious"]:
            reason += "; ama okumalar tutarsız (ara adım gerçek aracı olmayabilir)"
        return "destekleniyor", reason
    return "desteklenmiyor", "doğrulama döneminde tutmadı (fark ≤ 0 ya da p ≥ %s)" % alpha


def evaluate(panel: pd.DataFrame, spec: dict, register: Register, *, source: str = "hipotez", q: float = Q,
             label: str | None = None, family: str | None = None, split: str | None = None) -> dict:
    """Zinciri bulma ve doğrulama döneminde ölçer, denemeyi kaydeder, FDR'yi ailesindeki herkesle birlikte uygular.

    `family` (G-370): adlı aile (ör. "derin"); bulma düzeltmesi o ailenin içinde, doğrulama p'si ailenin bütün
    finalistleriyle birlikte düzeltilir (`holdout`). `split`: ayrım tarihi (yoksa kayıt klasöründeki ayar)."""
    split = split or split_date(register.path.parent)
    found_period, later_period = periods(split)
    discovery = chain.run_chain(panel, spec, period=found_period)
    confirmation = chain.run_chain(panel, spec, period=later_period)
    p_discovery = _direct_p(discovery, "p_analytic")  # FDR için çözünürlüğü sınırsız olan; kaydırma p'si ayrıca saklanır
    rows = register.all()
    pvalues = _family(rows, family)[0] + [p_discovery]
    passed, adjusted = benjamini_hochberg(pvalues, q)
    fdr = {"passed": passed[-1], "q_value": adjusted[-1], "q": q, "family": len(pvalues)}
    holdout, p_holdout, holdout_reason = None, None, None
    if family is not None:
        direct = confirmation["direct"]
        parts = [_direct_p(confirmation, "p_analytic")]
        for number, (p, lift) in enumerate(zip(direct["step_p"], direct["step_lift"]), 1):
            weak = p is None or math.isnan(p) or not lift > 0  # olması gerekenden az gerçekleşen adım kanıt değildir
            parts.append(1.0 if weak else float(p))
            if (weak or p >= ALPHA) and holdout_reason is None:
                holdout_reason = f"doğrulama döneminde {number}. adım tek başına tutmadı (araya şansla girmiş olabilir)"
        p_holdout = 1.0 if any(math.isnan(p) for p in parts) else max(parts)
        conf_p = _holdout(rows, family)[0] + [p_holdout]
        conf_passed, conf_adjusted = benjamini_hochberg(conf_p, q)
        holdout = {"passed": conf_passed[-1], "q_value": conf_adjusted[-1], "p_value": p_holdout, "family": len(conf_p)}
    decision, reason = verdict(discovery, confirmation, fdr["passed"],
                               holdout_passed=holdout is None or holdout["passed"], holdout_reason=holdout_reason)
    record = register.add({"clock": clock.VERSION, "spec": spec, "source": source, "label": label,
                           "p_discovery": p_discovery, "split": split,
                           **({"family": family, "p_confirmation_fdr": p_holdout} if family is not None else {}),
                           "p_discovery_shift": _direct_p(discovery), "p_confirmation": _direct_p(confirmation),
                           "verdict": decision, "reason": reason,
                           "n_discovery": discovery["direct"]["n"], "n_confirmation": confirmation["direct"]["n"],
                           "suspicious": bool(discovery["suspicious"] or confirmation["suspicious"])})
    return _clean({
        "id": record["id"], "spec": spec, "source": source, "label": label,
        "discovery": discovery, "confirmation": confirmation, "fdr": fdr, "trials": len(pvalues), "holdout": holdout,
        "verdict": decision, "reason": reason, "split": split,
        "note": NOTE.format(n=len(pvalues)),
    })
