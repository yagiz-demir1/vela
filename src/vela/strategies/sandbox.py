"""Python stratejilerini güvenli alt süreçte çalıştırma modülü (G-093).

Kullanıcı stratejilerini ana süreçten yalıtılmış olarak ayrı bir süreçte,
zaman ve bellek sınırlarıyla ve kısıtlı içe aktarmalarla çalıştırır.
"""

import ast
import atexit
import multiprocessing
import os
import string
import sys
import threading
import types
from typing import Any, Callable, Dict, Optional

import pandas as pd

from vela.data.fx_close import ROUND_THE_CLOCK
from vela.engine.sessions import CLOSE_ONLY
from vela.indicators import companions, coverage, relative
from vela.indicators.external_series import refuse_smoothed
from vela.indicators.timeframe import BAR_SIZE
from vela.strategies import guard, transfer

ALLOWED_IMPORTS = ("math", "statistics", "numpy", "pandas")
FORBIDDEN_NAMES = ("__import__", "eval", "exec", "open", "compile", "importlib")
ALLOWED_ATTRIBUTES = ("open",)  # f.open (açılış fiyatı) bir nitelik; open() çağrısı yine yasak (G-103 düzeltmesi)

# G-907: kod dosya okuyamasın, yazamasın, kum havuzundan kaçamasın. Bu yerleşikler ad olarak da kullanılamaz.
FORBIDDEN_BUILTINS = ("getattr", "setattr", "delattr", "globals", "locals", "vars", "breakpoint", "input", "help",
                      "exit", "quit", "memoryview", "dir", "type", "object", "super", "classmethod", "staticmethod",
                      "property")
# pandas/numpy'nin dosyaya dokunan ya da modül içine açılan nitelikleri. `read_*` ve `to_*` (izinli `to_*` dışında)
# ayrıca reddedilir; `to_string` ve `to_markdown` dosya yolu da aldığı için izinli değildir.
FORBIDDEN_ATTRIBUTES = frozenset((
    "load", "loads", "save", "savez", "savez_compressed", "savetxt", "loadtxt", "genfromtxt", "fromfile", "tofile",
    "fromregex", "memmap", "open_memmap", "dump", "dumps", "DataSource", "HDFStore", "ExcelWriter", "ExcelFile",
    "ctypeslib", "f2py", "io", "lib", "testing", "os", "sys", "compat", "util", "_config", "builtins",
    # G-1310: metin olarak ifade çalıştıran, çalışan kodun çerçevesine ya da belleğe açılan nitelikler
    "query", "style", "mro", "ctypes", "format_map", "with_traceback",
    "gi_frame", "gi_code", "gi_yieldfrom", "cr_frame", "cr_code", "cr_await", "cr_origin", "ag_frame", "ag_code",
    "ag_await", "tb_frame", "tb_next", "f_back", "f_builtins", "f_code", "f_globals", "f_locals", "f_trace",
))
# Kodun tanımlayabileceği özel yöntemler (G-1310): ötekiler numpy'nin ve Python'un iç davranışını değiştirir.
ALLOWED_SPECIAL_METHODS = frozenset(f"__{name}__" for name in (
    "init", "post_init", "call", "len", "iter", "next", "getitem", "contains", "repr", "str", "bool", "hash", "eq", "ne",
    "lt", "le", "gt", "ge", "add", "radd", "sub", "rsub", "mul", "rmul", "truediv", "rtruediv", "neg", "abs", "and", "or",
    "invert", "enter", "exit",
))
ALLOWED_TO = frozenset(("to_numpy", "to_list", "to_frame", "to_dict", "to_series", "to_datetime", "to_numeric",
                        "to_timedelta", "to_period", "to_timestamp", "to_pydatetime", "to_offset", "to_flat_index"))


def _forbidden_attribute(attr: str) -> bool:
    """Nitelik adı yasak mı (G-907): alt çizgili adlar, dosya okuyan/yazan adlar, modül kapıları."""
    if attr in ALLOWED_ATTRIBUTES:
        return False
    if attr.startswith("_") or attr in FORBIDDEN_NAMES or attr in FORBIDDEN_ATTRIBUTES:
        return True
    if attr.startswith("read_"):
        return True
    return attr.startswith("to_") and attr not in ALLOWED_TO


def _forbidden_import_part(name: str) -> bool:
    """İçe aktarılan alt modül ya da ad yasak mı (G-907): `from pandas import read_csv`, `import numpy.f2py`,
    `from statistics import __builtins__`. Fiyat niteliği `open` istisnası burada geçerli değildir."""
    return name == "open" or name in FORBIDDEN_BUILTINS or _forbidden_attribute(name)


def _check_import(module: str, names=()) -> None:
    parts = module.split(".")
    if parts[0] not in ALLOWED_IMPORTS:
        raise ImportError(f"İzin verilmeyen içe aktarma: {parts[0]} (izinli: {', '.join(ALLOWED_IMPORTS)})")
    bad = next((part for part in (*parts[1:], *names) if part != "*" and _forbidden_import_part(part)), None)
    if bad is not None or "*" in names:
        raise ImportError(f"İzin verilmeyen içe aktarma: {module}.{bad or '*'}")
    if len(parts) > 1 and module not in guard.ALLOWED_SUBMODULES:
        raise ImportError(f"İzin verilmeyen içe aktarma: {module}")


def safe_import(name, globals=None, locals=None, fromlist=(), level=0):
    """Strateji/gösterge kodunun `import`u: sadece ALLOWED_IMPORTS ve alt modülleri (G-907, çalışma anı koruması)."""
    # numpy'nin C kodu `dizi.mean()` gibi çağrılarda kendi parçasını, çağıran kodun (stratejinin) `__import__`uyla ister ve
    # dönen değeri değil yüklü modülü kullanır (G-1401). Koda boş modül döner: iç modüle erişim açılmaz.
    if level == 0 and name.startswith("numpy._core.") and name in sys.modules:
        return types.ModuleType("strateji.numpy")
    if level != 0:
        raise ImportError("İzin verilmeyen içe aktarma: bağıl içe aktarma")
    _check_import(name, tuple(fromlist or ()))
    return guard.facade(name if fromlist else name.split(".")[0])  # kod gerçek modülü görmez (G-1310)


_SAFE_BUILTIN_NAMES = (
    "abs", "all", "any", "bool", "dict", "enumerate", "filter", "float", "frozenset", "int", "isinstance", "len",
    "list", "map", "max", "min", "pow", "print", "range", "reversed", "round", "set", "slice", "sorted", "str",
    "sum", "tuple", "zip", "divmod", "hasattr", "callable", "iter", "next", "repr", "format", "chr", "ord", "hash",
    "bytes", "complex", "issubclass",
    "True", "False", "None", "NotImplemented", "Ellipsis", "__build_class__",
    "Exception", "ValueError", "TypeError", "KeyError", "IndexError", "ZeroDivisionError", "ArithmeticError",
    "RuntimeError", "AttributeError", "StopIteration", "LookupError", "NameError", "ImportError",
    "NotImplementedError", "AssertionError", "OverflowError",
)


def safe_globals(**names) -> dict:
    """Strateji ve gösterge kodunun `exec` ortamı (G-907): kısıtlı yerleşikler + verilen adlar.

    AST denetimi (`check_code`) ilk korumadır (ikincisi: `vela.strategies.guard`); bu, denetim atlatılsa bile `open`, `eval`, `getattr` gibi
    yerleşiklerin ve izinsiz `import`un çalışma anında da olmamasını sağlar."""
    import builtins

    safe = {name: getattr(builtins, name) for name in _SAFE_BUILTIN_NAMES}
    safe["__import__"] = safe_import
    return {"__builtins__": safe, "__name__": "strateji", **names}


def _check_identifiers(node: ast.AST) -> None:
    """Metin olarak duran adlar (tanım, takma ad, desen, anahtar kelime): `__` ile başlayan ad bunlarla da verilemez
    (G-1310). Yöntem tanımında ALLOWED_SPECIAL_METHODS serbesttir."""
    names = [getattr(node, field, None) for field in ("name", "asname", "rest", "arg")]
    if isinstance(node, (ast.Global, ast.Nonlocal)):
        names += node.names
    for name in names:
        if isinstance(name, str) and name.startswith("__"):
            if not (isinstance(node, ast.FunctionDef) and name in ALLOWED_SPECIAL_METHODS):
                raise ValueError(f"İzin verilmeyen ad: {name}")


def _check_template(template: str) -> None:
    """`"...{p.n}...".format(...)` kalıbı nitelik okuyabilir: oradaki adlar da denetlenir (G-1310)."""
    try:
        fields = list(string.Formatter().parse(template))
    except ValueError:
        return  # bozuk kalıp çalışınca da hata verir
    for _, name, spec, _ in fields:
        parts = (name or "").replace("[", ".").replace("]", "").split(".")
        bad = next((part for part in parts[1:] if _forbidden_attribute(part)), None)
        if bad is not None:
            raise ValueError(f"İzin verilmeyen ad: {bad}")
        if spec:
            _check_template(spec)


def check_code(code: str) -> None:
    """Strateji kodunu ast ile denetler; izin verilmeyen içe aktarma veya ad varsa ValueError fırlatır."""
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        raise ValueError(f"Sözdizimi hatası: satır {exc.lineno}") from exc

    for node in ast.walk(tree):
        _check_identifiers(node)
        if isinstance(node, ast.MatchClass):  # sınıf deseni niteliği adıyla, metin olarak okur
            raise ValueError("İzin verilmeyen desen: case Sınıf(...); yerine isinstance kullan.")
        if isinstance(node, ast.Import):
            for alias in node.names:
                try:
                    _check_import(alias.name)
                except ImportError as exc:
                    raise ValueError(str(exc)) from None
        elif isinstance(node, ast.ImportFrom):
            if node.module is None or node.level:
                raise ValueError(
                    f"İzin verilmeyen içe aktarma: bağıl içe aktarma (izinli: {', '.join(ALLOWED_IMPORTS)})"
                )
            try:
                _check_import(node.module, tuple(alias.name for alias in node.names))
            except ImportError as exc:
                raise ValueError(str(exc)) from None
        elif isinstance(node, ast.Name):
            if node.id in FORBIDDEN_NAMES or node.id in FORBIDDEN_BUILTINS or node.id.startswith("__"):
                raise ValueError(f"İzin verilmeyen ad: {node.id}")
        elif isinstance(node, ast.Attribute):
            # f.open açılış fiyatıdır (G-085): nitelik olarak serbest; dosya açan open(...) çağrısı yukarıda yasak.
            if node.attr == "format":
                if not (isinstance(node.value, ast.Constant) and isinstance(node.value.value, str)):
                    raise ValueError('İzin verilmeyen ad: format; metni f"..." ile yaz.')
                _check_template(node.value.value)
            if _forbidden_attribute(node.attr):
                raise ValueError(f"İzin verilmeyen ad: {node.attr}")


def _worker(
    conn,
    code: str,
    prices: pd.DataFrame,
    params: Optional[Dict[str, Any]],
    memory_mb: Optional[int],
    loader: Optional[companions.StrictLoader] = None,
) -> None:
    """Ayrı süreçte çalışan strateji yürütücüsü."""
    try:
        import numpy as np  # noqa: F401
        import pandas as pd  # noqa: F401
        import vela.indicators.builtin  # noqa: F401
        from vela.strategies.python_strategy import compile_strategy, lookahead_dates

        guard.prepare()
        _apply_memory_limit(memory_mb)
        guard.arm()
        strat = compile_strategy(code)
        user_params = params or {}
        eff_params = {**strat.params, **user_params}
        prices = strat.prepared(prices)
        relative._LOADER.set(loader or companions.StrictLoader({}))  # süreç tek kullanımlık: geri almak gerekmez
        late = coverage.start_recording()  # G-1161
        outcome = strat.outcome(prices, **user_params)
        late = dict(late)  # geleceğe bakma denetimi kısaltılmış fiyatlarla çalışır, sayılmaz
        la = lookahead_dates(strat, prices, **user_params)

        conn.send(
            {
                "ok": True,
                "name": str(strat.name),
                "direction": strat.direction,
                "timing": strat.timing,
                "params": {name: transfer.plain(value) for name, value in eff_params.items()},
                "positions": transfer.pack_series(outcome.positions),
                "legs": transfer.pack_legs(outcome.legs),
                "orders": transfer.pack_orders(outcome.orders),
                "fresh": transfer.pack_optional(outcome.fresh),
                "lookahead": transfer.pack_days(la, prices.index),
                "late_series": late,
            }
        )
    except BaseException as exc:
        is_mem = False
        cur = exc
        while cur is not None:
            if isinstance(cur, MemoryError):
                is_mem = True
                break
            cur = getattr(cur, "__cause__", None) or getattr(cur, "__context__", None)

        if is_mem:
            err_msg = "bellek sınırı aşıldı"
        else:
            err_msg = str(exc)

        try:
            conn.send({"ok": False, "error": err_msg, "is_memory": is_mem})
        except Exception:
            pass
    finally:
        try:
            conn.close()
        except Exception:
            pass


LAYERS_REFUSED = ("Bu katmanlı strateji (spot, vadeli, opsiyon) burada ölçülemez. Kendi stratejini yaz, Parametre "
                  "arama ya da tek sembol testinde dene.")


ORDERS_REFUSED = ("Bu strateji gün içi emir kullanıyor, burada ölçülemez. Kendi stratejini yaz, Parametre arama, "
                  "toplu test ya da tek sembol testinde dene.")


def _check_timing(msg: dict, timings: tuple, layers: bool, orders: bool) -> None:
    """G-970: pozisyonu kapanış pozisyonu sanan bölümler (karma, takip, alarm…) açılışla işlem yapan stratejiyi
    çalıştırmaz: sonuç sessizce yanlış çıkardı. Bu zamanları ölçebilen çağıran `timings` ile izin verir. Katmanlı
    strateji (vadeli, opsiyon; G-1220) için aynı izin `layers`, gün içi emirler (G-1411) için `orders`'tır."""
    if msg["orders"] and not orders:
        raise ValueError(ORDERS_REFUSED)
    if msg["legs"] is not None and not layers:
        raise ValueError(LAYERS_REFUSED)
    if msg["timing"] not in timings:
        raise ValueError(timing_refused(msg["timing"]))


def timing_refused(timing: str) -> str:
    """Açılışla işlem yapan stratejinin (G-970) reddedilme metni."""
    return (f'Bu strateji açılış fiyatıyla işlem yapıyor (zaman="{timing}"), burada ölçülemez. Kendi stratejini yaz, '
            "Parametre arama ya da tek sembol testinde dene.")


COMPANION_MEMORY_MB = 2048


def companion_options(code: str, symbol: str, read_daily: Callable[[str], pd.DataFrame]) -> dict:
    """`run_strategy_code`'a verilecek ek seçenekler: kod endeks ya da sektör göstergesi kullanmıyorsa boş (G-1071)."""
    return {"symbol": symbol, "read_daily": read_daily} if companions.uses_companions(code) else {}


def _with_companions(code: str, frames: dict, read_daily: Optional[Callable],
                     fresh: bool = False) -> tuple[dict, Optional[companions.StrictLoader]]:
    """G-1071: kod endeks ya da sektör göstergesi kullanıyorsa fiyatlara sembol adı yazılır ve gereken kapanışlar okunur.
    Anahtar "SEMBOL" ya da "SEMBOL|gün" (kağıt işlem) olabilir."""
    if not companions.uses_companions(code):
        return frames, None
    named = {}
    for key, prices in frames.items():
        named[key] = prices.copy(deep=False)
        named[key].attrs = {"symbol": key.split("|")[0] if key else None, "timeframe": prices.attrs.get(BAR_SIZE, "1d"),
                            ROUND_THE_CLOCK: bool(prices.attrs.get(ROUND_THE_CLOCK))}
    ends = [prices.index[-1] for prices in frames.values() if len(prices)]
    if read_daily is None or not ends:
        return named, None
    symbols = dict.fromkeys(prices.attrs["symbol"] for prices in named.values())
    return named, companions.StrictLoader(companions.collect(code, symbols, max(ends), read_daily), fresh,
                                          companions.collect_breadth(code, max(ends)),
                                          own_bars=any(BAR_SIZE in prices.attrs for prices in frames.values()))


def run_strategy_code(
    code: str,
    prices: pd.DataFrame,
    params: Optional[Dict[str, Any]] = None,
    timeout: float = 10.0,
    memory_mb: int = 1024,
    timings: tuple = CLOSE_ONLY,
    live: bool = False,
    symbol: Optional[str] = None,
    read_daily: Optional[Callable[[str], pd.DataFrame]] = None,
    layers: bool = False,
    orders: bool = False,
) -> dict[str, Any]:
    """Strateji kodunu ayrı süreçte, zaman ve bellek sınırlarıyla çalıştırır. `timings`, `layers`, `orders`: `_check_timing`; `live`: sadece
    bugünün sinyali okunur, geçmiş ölçülmez (alarm); o zaman testte yasak seriler serbesttir (G-1030). `symbol`, `read_daily`:
    endekse ve sektöre göre göstergeler için (G-1071); verilmezse o göstergeler hata verir."""
    check_code(code)
    if not live:
        refuse_smoothed(code)

    prices, loader = _with_companions(code, {symbol: prices}, read_daily, fresh=live)
    if loader is not None:  # sektördeki 30 hissenin 25 yıllık kapanışları 1024 MB'a sığmaz
        memory_mb = max(memory_mb, COMPANION_MEMORY_MB)
    msg = _run_in_subprocess(_worker, (code, prices[symbol], params, memory_mb, loader), timeout)
    if not msg.get("ok"):
        raise ValueError(msg.get("error", "Bilinmeyen strateji hatası"))

    _check_timing(msg, timings, layers, orders)
    index = prices[symbol].index
    return {
        "name": msg["name"],
        "params": msg["params"],
        "direction": msg["direction"],
        "timing": msg["timing"],
        "positions": transfer.unpack_series(msg["positions"], index),
        "legs": transfer.unpack_legs(msg["legs"], index),
        "orders": transfer.unpack_orders(msg["orders"], index),
        "fresh": transfer.unpack_optional(msg["fresh"], index),
        "lookahead": transfer.unpack_days(msg["lookahead"], index),
        "late_series": msg["late_series"],
    }


# --- Hazır bekleyen süreç (11.12, G-182) ------------------------------------------------------------------------
# Her çalıştırma yeni bir süreçte olur (kullanıcı kodu yalıtılır, bellek sınırı o sürece konur, iş bitince süreç
# kapanır). Yeni sürecin açılması ve pandas/numpy/göstergelerin yüklenmesi her denemede ~0,4 sn (Linux) – ~0,8 sn
# (Yağız'ın bilgisayarı) sürüyordu. Artık bir sonraki süreç önceden açılıp bu yüklemeyi yapar ve iş bekler; iş
# gelince hemen başlar, onun yerine yenisi açılır. Süreç yine tek kullanımlık: bir kullanıcının kodu bir sonrakinin
# sürecinde çalışmaz.

STANDBY_ENV = "VELA_HAZIR_SUREC"  # "0": hazır süreç kullanılmaz (her çalıştırma yeni süreç açar)
_standby_lock = threading.Lock()
_standby: Optional[tuple] = None  # (süreç, bağlantı, açıldığı andaki ortam: değişkenler, klasör, sys.path)
last_pid: Optional[int] = None  # son işi çalıştıran sürecin kimliği (hazır süreç kullanıldı mı: tanı ve test)

# Art arda birkaç iş çalıştıran istekler (strateji karşılaştırma, strateji karması) için ek hazır süreçler (G-246).
# Tek hazır süreçle ikinci ve sonraki her iş, yeni açılan sürecin yüklenmesini (~0,4–0,8 sn) bekliyordu. İstek başında
# `prewarm(iş sayısı)` gereken süreçleri aynı anda açar; her iş yine kendi tek kullanımlık sürecinde çalışır.
MAX_WARM = 4  # aynı anda en fazla bu kadar süreç bekler (her biri ~100 MB bellek; 4 çekirdekte yükleme yarışmasın)
_extra: list = []  # `_standby` ile aynı biçimde kayıtlar; sıradaki iş `_standby`'ı alır, yerine buradan geçer


def _context_snapshot() -> tuple:
    """Alt sürecin aldığı ortam: bunlar değişirse bekleyen süreç eskimiş sayılır."""
    return dict(os.environ), os.getcwd(), list(sys.path)


def _preload() -> None:
    """Her işte gereken modüller: hazır süreç bunları iş gelmeden yükler."""
    import numpy  # noqa: F401
    import pandas  # noqa: F401
    import vela.indicators.builtin  # noqa: F401
    import vela.indicators.custom  # noqa: F401
    import vela.strategies.python_strategy  # noqa: F401

    guard.prepare()


def _standby_main(conn) -> None:
    """Hazır süreç: modülleri yükler, tek bir iş (`(fonksiyon adı, argümanlar)`) bekler, onu çalıştırıp kapanır."""
    import signal

    try:  # konsolda Ctrl+C'yi ana süreç karşılar; bekleyen süreç iz basmasın (ana süreç kapanınca o da kapanır)
        signal.signal(signal.SIGINT, signal.SIG_IGN)
    except (ValueError, OSError):
        pass
    try:
        _preload()
    except BaseException:
        pass  # iş fonksiyonu modülleri yine içe aktarır; hata orada kullanıcıya gider
    try:
        job = conn.recv()
    except (EOFError, OSError):
        return  # ana süreç kapandı ya da hazır süreci bıraktı
    name, args = job
    target = _JOBS.get(name)
    if target is None:
        conn.send({"ok": False, "error": f"Bilinmeyen iş: {name}", "is_memory": False})
        conn.close()
        return
    target(conn, *args)


def _start_standby():
    ctx = multiprocessing.get_context("spawn")
    parent_conn, child_conn = ctx.Pipe()
    process = ctx.Process(target=_standby_main, args=(child_conn,), daemon=True)
    process.start()
    child_conn.close()
    return process, parent_conn, _context_snapshot()


def _discard(entry) -> None:
    process, conn, _ = entry
    if process.is_alive():
        process.kill()  # önce öldür: bağlantı önce kapanırsa süreç "iş yok" deyip kendisi çıkar
    try:
        conn.close()
    except OSError:
        pass
    process.join(timeout=2.0)


def _standby_enabled() -> bool:
    return os.environ.get(STANDBY_ENV, "1") != "0"


def _take_standby():
    """Hazır süreci alır. Hazır süreç yoksa ya da kullanılamıyorsa None (yeni süreç açılır).

    Ortam (değişkenler, çalışma klasörü, sys.path) hazır süreç açıldıktan sonra değiştiyse (ör. testlerde klasör
    yolları) o süreç bırakılır: çalıştırma her zaman o anki ortamla olur.
    """
    global _standby
    if not _standby_enabled():
        stop_standby()
        return None
    snapshot = _context_snapshot()
    while True:
        with _standby_lock:
            entry, _standby = _standby, (_extra.pop(0) if _extra else None)
        if entry is None or (entry[0].is_alive() and entry[2] == snapshot):
            return entry
        _discard(entry)  # eskimiş: sıradaki bekleyene bak


def _refill_standby() -> None:
    """Bir sonraki iş için hazır süreç açar (iş bittikten sonra: işle aynı anda işlemci için yarışmasın)."""
    global _standby
    if not _standby_enabled():
        return
    with _standby_lock:
        if _standby is not None:
            return
        try:
            _standby = _start_standby()
        except Exception:
            _standby = None


def prewarm(count: int) -> None:
    """Art arda `count` iş çalıştıracak isteğin başında çağrılır: bekleyen süreç sayısını `count`'a (en çok
    `MAX_WARM`) tamamlar. Süreçler aynı anda yüklenir; açılamazsa sessizce geçilir (iş yeni süreçle yine çalışır)."""
    global _standby
    if not _standby_enabled():
        return
    wanted = min(int(count), MAX_WARM)
    with _standby_lock:
        try:
            if _standby is None and wanted >= 1:
                _standby = _start_standby()
            while 1 + len(_extra) < wanted:
                _extra.append(_start_standby())
        except Exception:
            pass


def release_extra() -> None:
    """İstek bitince: kullanılmayan ek süreçleri kapatır (bellek); bir hazır süreç beklemeye devam eder."""
    with _standby_lock:
        entries = list(_extra)
        _extra.clear()
    for entry in entries:
        _discard(entry)


def stop_standby() -> None:
    """Bekleyen hazır süreçleri kapatır (program kapanırken)."""
    global _standby
    with _standby_lock:
        entries = [entry for entry in (_standby, *_extra) if entry is not None]
        _standby = None
        _extra.clear()
    for entry in entries:
        _discard(entry)


atexit.register(stop_standby)


def _run_in_subprocess(target, args: tuple, timeout: float) -> dict:
    """`target(conn, *args)`'ı ayrı süreçte çalıştırır ve gönderdiği mesajı döndürür.

    Süreç önceden açılmış hazır süreçtir (yoksa `spawn` ile yeni açılır). Zaman sınırında süreç öldürülür; süreç
    mesaj göndermeden kapanırsa çıkış koduyla ValueError.
    """
    use_standby = target.__name__ in _JOBS
    entry = _take_standby() if use_standby else None
    if entry is not None:
        process, parent_conn, _ = entry
        try:
            parent_conn.send((target.__name__, args))
        except (OSError, ValueError):  # hazır süreç bu arada kapanmış: yeni süreçle devam
            _discard(entry)
            entry = None
    if entry is None:
        ctx = multiprocessing.get_context("spawn")
        parent_conn, child_conn = ctx.Pipe()
        process = ctx.Process(target=target, args=(child_conn, *args))
        process.start()
        child_conn.close()

    global last_pid
    last_pid = process.pid
    msg = None
    timed_out = False
    try:
        if parent_conn.poll(timeout):
            try:
                msg = transfer.receive(parent_conn)
            except EOFError:
                msg = None
        else:
            timed_out = True
            process.kill()
            process.join(timeout=1.0)
    finally:
        parent_conn.close()
        if process.is_alive():
            process.kill()
        process.join(timeout=2.0)
        if use_standby:
            _refill_standby()

    if timed_out:
        raise ValueError(f"Strateji {timeout} saniyede bitmedi (zaman sınırı).")

    if msg is None:
        exitcode = process.exitcode
        if exitcode in (-9, -11, 137):
            raise ValueError(f"Alt süreç bellek sınırı ya da sinyalle kapandı (çıkış kodu: {exitcode}).")
        raise ValueError(f"Alt süreç beklenmedik kapandı (çıkış kodu: {exitcode}).")
    return msg


def _error_text(exc: BaseException) -> tuple[str, bool]:
    """Hata mesajı ve bellek hatası olup olmadığı (zincirdeki MemoryError da sayılır)."""
    cur = exc
    while cur is not None:
        if isinstance(cur, MemoryError):
            return "bellek sınırı aşıldı", True
        cur = getattr(cur, "__cause__", None) or getattr(cur, "__context__", None)
    return str(exc), False


def _limit_windows_memory(limit_bytes: int) -> None:
    """Windows'ta bu sürecin ayırabileceği bellek (G-908): süreç, bellek sınırlı bir iş nesnesine (Job Object) girer.
    Sınır aşılınca ayırma başarısız olur ve Python `MemoryError` verir. Olmazsa OSError."""
    import ctypes
    from ctypes import wintypes

    class BasicLimits(ctypes.Structure):
        _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                    ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                    ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                    ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD),
                    ("SchedulingClass", wintypes.DWORD)]

    class ExtendedLimits(ctypes.Structure):
        _fields_ = [("BasicLimitInformation", BasicLimits), ("IoInfo", ctypes.c_uint64 * 6),
                    ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
                    ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]

    extended_limit_information = 9  # JobObjectExtendedLimitInformation
    limit_process_memory = 0x100  # JOB_OBJECT_LIMIT_PROCESS_MEMORY
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateJobObjectW.restype = wintypes.HANDLE
    kernel32.CreateJobObjectW.argtypes = (wintypes.LPVOID, wintypes.LPCWSTR)
    kernel32.SetInformationJobObject.argtypes = (wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD)
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    kernel32.AssignProcessToJobObject.argtypes = (wintypes.HANDLE, wintypes.HANDLE)
    limits = ExtendedLimits()
    limits.BasicLimitInformation.LimitFlags = limit_process_memory
    limits.ProcessMemoryLimit = limit_bytes
    job = kernel32.CreateJobObjectW(None, None)  # tutamaç süreç kapanınca kapanır
    if not job:
        raise ctypes.WinError(ctypes.get_last_error())
    if not kernel32.SetInformationJobObject(job, extended_limit_information, ctypes.byref(limits), ctypes.sizeof(limits)):
        raise ctypes.WinError(ctypes.get_last_error())
    if not kernel32.AssignProcessToJobObject(job, kernel32.GetCurrentProcess()):
        raise ctypes.WinError(ctypes.get_last_error())


def _apply_memory_limit(memory_mb: Optional[int]) -> None:
    """Alt süreçte bellek sınırı: Linux'ta adres alanı, Windows'ta iş nesnesi (G-908). Konulamazsa (ör. macOS) kod
    sınırsız çalışır; zaman sınırı geçerlidir."""
    if memory_mb is None:
        return
    limit_bytes = int(memory_mb * 1024 * 1024)
    try:
        if sys.platform == "win32":
            _limit_windows_memory(limit_bytes)
            return
        import resource

        resource.setrlimit(resource.RLIMIT_AS, (limit_bytes, limit_bytes))
    except (ImportError, AttributeError, ValueError, OSError):
        pass


def _worker_many(conn, code: str, frames: dict, params: Optional[Dict[str, Any]], memory_mb: Optional[int],
                 lookahead_symbols: int, loader: Optional[companions.StrictLoader] = None) -> None:
    """Ayrı süreçte: kod bir kez derlenir, her sembolde pozisyon hesaplanır (G-097)."""
    try:
        import numpy as np  # noqa: F401
        import pandas as pd  # noqa: F401
        import vela.indicators.builtin  # noqa: F401
        from vela.strategies.python_strategy import compile_strategy, lookahead_dates

        guard.prepare()
        _apply_memory_limit(memory_mb)
        guard.arm()
        strat = compile_strategy(code)
        user_params = params or {}
        frames = {symbol: strat.prepared(prices) if len(prices) else prices for symbol, prices in frames.items()}
        positions, legs, orders, renewed, errors = {}, {}, {}, {}, {}
        relative._LOADER.set(loader or companions.StrictLoader({}))  # süreç tek kullanımlık: geri almak gerekmez
        late = coverage.start_recording()  # G-1161
        for symbol, prices in frames.items():
            if len(prices) == 0:
                errors[symbol] = "Veri yok."
                continue
            try:
                outcome = strat.outcome(prices, **user_params)
                positions[symbol] = transfer.pack_series(outcome.positions)
                if outcome.legs is not None:
                    legs[symbol] = transfer.pack_legs(outcome.legs)
                if outcome.orders is not None:
                    orders[symbol] = transfer.pack_orders(outcome.orders)
                if outcome.fresh is not None:
                    renewed[symbol] = transfer.pack_series(outcome.fresh)
            except MemoryError:
                raise
            except Exception as exc:  # stratejinin o semboldeki hatası; diğer semboller sürer
                if _error_text(exc)[1]:  # G-908: strateji hatasına sarılmış bellek hatası
                    raise
                errors[symbol] = str(exc)
        if not positions:
            first = next(iter(errors.values()), "sembol yok")
            raise ValueError(f"Strateji hiçbir sembolde çalışmadı: {first}")
        late = dict(late)
        lookahead = {symbol: transfer.pack_days(lookahead_dates(strat, frames[symbol], **user_params), frames[symbol].index)
                     for symbol in list(positions)[:lookahead_symbols]}
        conn.send({"ok": True, "name": str(strat.name), "direction": strat.direction, "timing": strat.timing,
                   "params": {name: transfer.plain(value) for name, value in {**strat.params, **user_params}.items()}, "positions": positions, "legs": legs or None,
                   "orders": orders or None, "fresh": renewed, "errors": errors,
                   "lookahead": lookahead, "late_series": late})
    except BaseException as exc:
        message, is_memory = _error_text(exc)
        try:
            conn.send({"ok": False, "error": message, "is_memory": is_memory})
        except Exception:
            pass
    finally:
        try:
            conn.close()
        except Exception:
            pass


def run_strategy_code_many(
    code: str,
    frames: Dict[str, pd.DataFrame],
    params: Optional[Dict[str, Any]] = None,
    timeout: Optional[float] = None,
    memory_mb: int = 2048,
    lookahead_symbols: int = 2,
    timings: tuple = CLOSE_ONLY,
    read_daily: Optional[Callable[[str], pd.DataFrame]] = None,
    fresh: bool = False,
    layers: bool = False,
    orders: bool = False,
) -> dict[str, Any]:
    """Strateji kodunu tek alt süreçte bütün sembollerde çalıştırır (G-097, araştırma ajanı).

    Döner: `name`, `params`, `direction`, `positions` ({sembol: seri}), `errors` ({sembol: mesaj}, çalışmayan
    semboller), `lookahead` (ilk `lookahead_symbols` sembolde geleceğe bakan günler). Zaman sınırı verilmezse
    10 sn + sembol başına 2 sn. Derleme hatası, izin verilmeyen kod ya da hiçbir sembolde çalışmama → ValueError.
    `lookahead_symbols=0`: geçmiş ölçülmüyor (takip, bugünkü durum); testte yasak seriler o zaman serbesttir (G-1030).
    `read_daily`: endekse ve sektöre göre göstergeler için (G-1071); verilmezse o göstergeler hata verir. `fresh`:
    endeksin ve sektörün son gün kapanışı da gelmiş olmalı (takip kaydı). `layers`: katmanlı strateji kabul edilir;
    `legs` o zaman {sembol: katmanlar}, öteki stratejilerde None (`_check_timing`). `orders`:
    gün içi emirler kabul edilir; `orders` {sembol: emirler} ya da None, `fresh` {sembol: giriş koşulunun yenilendiği günler}.
    """
    check_code(code)
    if lookahead_symbols:
        refuse_smoothed(code)
    if timeout is None:
        timeout = 10.0 + 2.0 * len(frames)
    frames, loader = _with_companions(code, frames, read_daily, fresh)
    msg = _run_in_subprocess(_worker_many, (code, frames, params, memory_mb, lookahead_symbols, loader), timeout)
    if not msg.get("ok"):
        raise ValueError(msg.get("error", "Bilinmeyen strateji hatası"))
    _check_timing(msg, timings, layers, orders)
    result = {key: msg[key] for key in ("name", "params", "direction", "timing", "errors", "late_series")}
    result["positions"] = {symbol: transfer.unpack_series(packed, frames[symbol].index)
                           for symbol, packed in msg["positions"].items()}
    result["legs"] = msg["legs"] and {symbol: transfer.unpack_legs(packed, frames[symbol].index)
                                      for symbol, packed in msg["legs"].items()}
    result["orders"] = msg["orders"] and {symbol: transfer.unpack_orders(packed, frames[symbol].index)
                                          for symbol, packed in msg["orders"].items()}
    result["fresh"] = {symbol: transfer.unpack_series(packed, frames[symbol].index) for symbol, packed in msg["fresh"].items()}
    result["lookahead"] = {symbol: transfer.unpack_days(packed, frames[symbol].index)
                           for symbol, packed in msg["lookahead"].items()}
    return result


def _worker_indicator(conn, code: str, prices: pd.DataFrame, params: Optional[Dict[str, Any]],
                      memory_mb: Optional[int], check_lookahead: bool) -> None:
    """Ayrı süreçte: kullanıcının göstergesi (G-132 `compile_indicator`) derlenir ve hesaplanır (06.12)."""
    try:
        import vela.indicators.builtin  # noqa: F401
        from vela.indicators.custom import compile_indicator, lookahead_dates

        guard.prepare()
        _apply_memory_limit(memory_mb)
        guard.arm()
        indicator = compile_indicator(code)
        user_params = params or {}
        values = indicator.compute(prices, **user_params)
        lookahead = lookahead_dates(indicator, prices, **user_params) if check_lookahead else []
        conn.send({"ok": True, "name": str(indicator.name), "panel": indicator.panel, "levels": list(indicator.levels),
                   "params": {name: transfer.plain(value) for name, value in {**indicator.params, **user_params}.items()},
                   "param_specs": indicator.param_specs(),
                   "values": transfer.pack_frame(values), "lookahead": transfer.pack_days(lookahead, prices.index)})
    except BaseException as exc:
        message, is_memory = _error_text(exc)
        try:
            conn.send({"ok": False, "error": message, "is_memory": is_memory})
        except Exception:
            pass
    finally:
        try:
            conn.close()
        except Exception:
            pass


def run_indicator_code(
    code: str,
    prices: pd.DataFrame,
    params: Optional[Dict[str, Any]] = None,
    timeout: float = 10.0,
    memory_mb: int = 1024,
    check_lookahead: bool = True,
) -> dict[str, Any]:
    """Kullanıcının gösterge kodunu ayrı süreçte, zaman ve bellek sınırlarıyla çalıştırır (06.12).

    Döner: `name`, `panel` ("alt" | "fiyat"), `levels`, `params` (geçerli değerler), `param_specs`,
    `values` (DataFrame: fiyat indeksiyle, her çıktı bir sütun), `lookahead` (geleceğe bakan günler).
    İzin verilmeyen kod, derleme ya da hesap hatası → ValueError (Türkçe mesaj).
    """
    check_code(code)
    msg = _run_in_subprocess(_worker_indicator, (code, prices, params, memory_mb, check_lookahead), timeout)
    if not msg.get("ok"):
        raise ValueError(msg.get("error", "Bilinmeyen gösterge hatası"))
    result = {key: msg[key] for key in ("name", "panel", "levels", "params", "param_specs")}
    return {**result, "values": transfer.unpack_frame(msg["values"], prices.index),
            "lookahead": transfer.unpack_days(msg["lookahead"], prices.index)}


# Hazır sürecin çalıştırabileceği işler (adla gönderilir; süreç kendi modülünden bulur).
_JOBS = {job.__name__: job for job in (_worker, _worker_many, _worker_indicator)}
