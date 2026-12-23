"""Kum havuzunun çalışma anı koruması (G-1310).

`check_code` (vela.strategies.sandbox) kodun metnine bakar; pandas ve numpy ise bazı işleri ada göre, çalışırken seçer
ve bunlar metinde görünmez. Burada üç ek katman var:

- `facade`: kodun gördüğü `pd`, `np`, `math`, `statistics` gerçek modül değil, sadece izinli adları taşıyan kopyadır.
- `harden_pandas`: metin olarak ifade çalıştıran pandas işlevleri kapanır, adla çağrılan yöntemler ad denetiminden geçer.
- `arm`: kullanıcı kodunun süreci dosya, ağ ve işletim sistemi isteklerini reddeder. Göstergelerin okuduğu, programla gelen
  herkese açık veri (faiz, makro seriler, sembol listesi) salt okunur açıktır.

Sonuç ana sürece düz veri olarak döner (`vela.strategies.transfer`). `prepare` ve `arm` geri alınamaz: sadece tek kullanımlık alt süreçte çağrılır. Bunlar işletim sistemi düzeyinde
yalıtım değildir; yabancı kullanıcılara açık bir sunucuda her kullanıcı ayrıca kendi kutusunda çalışmalıdır.
"""

import functools
import importlib
import os
import sys
import types
from typing import Callable

import numpy as np

REFUSED = "Strateji kodu dosyaya, ağa ve işletim sistemine erişemez."
PLAIN_TYPES = frozenset((int, float, str, bool, type(None), *np.sctypeDict.values()))

ALLOWED_SUBMODULES = frozenset((
    "numpy.random", "numpy.linalg", "numpy.fft", "numpy.ma", "numpy.strings", "numpy.emath",
    "numpy.exceptions", "numpy.dtypes", "numpy.typing", "numpy.polynomial", "numpy.polynomial.polynomial", "numpy.polynomial.chebyshev",
    "numpy.polynomial.legendre", "numpy.polynomial.laguerre", "numpy.polynomial.hermite", "numpy.polynomial.hermite_e",
    "pandas.api", "pandas.api.types", "pandas.api.indexers", "pandas.arrays", "pandas.errors", "pandas.tseries",
    "pandas.tseries.offsets", "pandas.offsets",
))
# Modülün hesapla ilgisi olmayan, dosyaya ya da ayarlara dokunan adları (bir parametre adı da olabildikleri için
# `check_code` bunları yasaklamaz)
HIDDEN_NAMES = frozenset(("test", "show_versions", "show_config", "show_runtime", "options", "set_option", "get_option",
                          "reset_option", "describe_option", "option_context", "get_include", "info", "plotting", "recarray",
                          "chararray"))


def _plain(value) -> bool:
    return type(value) in PLAIN_TYPES


def check_params(params: dict, label: str = "parametreler") -> dict:
    """Kodun verdiği varsayılan parametreler: adları düz ad, değerleri sayı, metin ya da bunların listesi olmalı. Kopyası döner: kod
    sözlüğü sonradan değiştirse de denetlenmiş değerler kalır."""
    if type(params) is not dict:
        raise ValueError(f"{label} bir sözlük olmalıdır.")
    for name, value in params.items():
        if type(name) is not str or not name.isidentifier() or name.startswith("_"):
            raise ValueError(f"Geçersiz parametre adı: {name}")
        if not (_plain(value) or (type(value) in (list, tuple) and all(map(_plain, value)))):
            raise ValueError(f"'{name}' parametresi sayı ya da metin olmalıdır.")
    return {name: type(value)(value) if type(value) in (list, tuple) else value for name, value in params.items()}


# --- İzinli adlar -----------------------------------------------------------------------------------------------

class _ArrayType(type):
    """`np.ndarray` tür denetiminde ve açıklamada kullanılır; doğrudan kurulamaz: ham bellekten dizi kurabilir."""

    def __instancecheck__(cls, value) -> bool:
        return isinstance(value, np.ndarray)

    def __call__(cls, *args, **kwargs):
        raise ValueError("np.ndarray(...) yerine np.array, np.zeros ya da np.empty kullan.")


class ArrayType(metaclass=_ArrayType):
    pass


def _shown(name: str, module: types.ModuleType) -> types.ModuleType:
    from vela.strategies.sandbox import _forbidden_attribute

    # Ad gerçek modülünki olamaz: `from x import y`, bulamadığı alt modülü `x.__name__` ile yüklü modüllerde arar.
    shown = types.ModuleType(f"strateji.{name}")
    children = {full.rpartition(".")[2] for full in ALLOWED_SUBMODULES if full.rpartition(".")[0] == name}
    names = module.__all__ if name == "statistics" else dir(module)  # statistics yardımcı işlevlerini de açıkta bırakıyor
    for attr in {*names, *children}:
        if _forbidden_attribute(attr) or attr in HIDDEN_NAMES:
            continue
        value = getattr(module, attr, None)
        if attr in children:
            value = _shown(f"{name}.{attr}", value or importlib.import_module(f"{name}.{attr}"))
        elif isinstance(value, types.ModuleType):
            continue
        setattr(shown, attr, ArrayType if value is np.ndarray else value)
    return shown


@functools.lru_cache(maxsize=None)
def _top(name: str) -> types.ModuleType:
    return _shown(name, importlib.import_module(name))


def facade(name: str) -> types.ModuleType:
    """`name` modülünün izinli adlarını taşıyan kopyası: alt modüllerden sadece ALLOWED_SUBMODULES görünür."""
    top, *rest = name.split(".")
    shown = _top(top)
    for part in rest:
        shown = getattr(shown, part)
    return shown


# --- pandas -----------------------------------------------------------------------------------------------------

def _refuse(name: str) -> Callable:
    def refused(*args, **kwargs):
        raise ValueError(f"İzin verilmeyen ad: {name}")

    return refused


def _checked_name(name: str) -> str:
    from vela.strategies.sandbox import _forbidden_attribute

    name = str.__str__(name)  # alt sınıf denetime başka, çağrıya başka görünemesin
    if _forbidden_attribute(name) or name in HIDDEN_NAMES or name in _CLOSED_METHODS:
        raise ValueError(f"İzin verilmeyen ad: {name}")
    return name


def _checking(original: Callable, position: int) -> Callable:
    """`position`. girdisi (ya da `func`) metinse, adı denetleyip asıl yöntemi çağıran sarmalayıcı."""
    @functools.wraps(original)
    def call(*args, **kwargs):
        if len(args) > position and isinstance(args[position], str):
            args = (*args[:position], _checked_name(args[position]), *args[position + 1:])
        elif isinstance(kwargs.get("func"), str):
            kwargs["func"] = _checked_name(kwargs["func"])
        return original(*args, **kwargs)

    return call


# pyarrow dosyayı kendi C++ koduyla açar: `arm` bunları göremez
_ARROW_FILES = {"pandas.io.parquet": ("read_parquet", "to_parquet"), "pandas.io.orc": ("read_orc", "to_orc"),
                "pandas.io.feather_format": ("read_feather", "to_feather"), "pandas.io.iceberg": ("read_iceberg", "to_iceberg")}
_CLOSED_METHODS = ("query", "eval", "style", "plot", "hist", "boxplot")


def harden_pandas() -> None:
    """Metin ifadesi çalıştıran ve çizim yapan pandas işlevlerini kapatır; adla yöntem çağıran yerlere denetim koyar."""
    import pandas as pd
    from pandas.core.apply import Apply
    from pandas.core.computation import eval as computation
    from pandas.core.groupby.generic import DataFrameGroupBy, SeriesGroupBy
    from pandas.core.groupby.groupby import GroupBy

    for owner in (pd.DataFrame, pd.Series, SeriesGroupBy, DataFrameGroupBy):
        for name in _CLOSED_METHODS:
            if hasattr(owner, name):
                setattr(owner, name, property(_refuse(name)) if name in ("style", "plot") else _refuse(name))
    for module_name, names in _ARROW_FILES.items():
        module = importlib.import_module(module_name)
        for name in names:
            for owner in (module, pd, pd.DataFrame):
                if hasattr(owner, name):
                    setattr(owner, name, _refuse(name))
    computation.eval = pd.eval = _refuse("eval")

    Apply._apply_str = _checking(Apply._apply_str, 2)  # (self, obj, func, ...)
    GroupBy.apply = _checking(GroupBy.apply, 1)
    for owner in (SeriesGroupBy, DataFrameGroupBy):
        owner.aggregate = owner.agg = _checking(owner.aggregate, 1)
        owner.apply = _checking(owner.apply, 1)
        owner.filter = _checking(owner.filter, 1)


# --- Dosya, ağ, işletim sistemi ---------------------------------------------------------------------------------

_DENIED_EVENTS = ("os.", "socket.", "subprocess.", "shutil.", "ctypes.", "winreg.", "urllib.", "http.", "ftplib.",
                  "smtplib.", "poplib.", "imaplib.", "sqlite3.", "tempfile.", "webbrowser.", "mmap.", "msvcrt.",
                  "_winapi.", "pty.", "signal.", "gc.", "fcntl.", "resource.", "cpython.run_", "pickle.find_class",
                  "sys.settrace", "sys.setprofile", "sys._current_")
_LISTING_EVENTS = ("os.listdir", "os.scandir")
_CODE_SUFFIXES = (".py", ".pyc", ".so", ".pyd", ".dll")
_WRITE_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND


def _folder(path: str) -> str:
    return os.path.join(os.path.normcase(os.path.abspath(path)), "")


def _is_inside(path: str, folders: tuple) -> bool:
    return os.path.join(path, "").startswith(folders)


def arm() -> None:
    """Bu süreçte bundan sonra dosya, ağ ve işletim sistemi isteklerini reddeder (geri alınamaz). Serbest kalanlar,
    sadece okuma: gerektikçe yüklenen Python modülleri, saat dilimi dosyaları ve göstergelerin okuduğu program verisi."""
    import importlib.util
    import zoneinfo

    from vela.data import macro, rates, symbols

    sys.dont_write_bytecode = True
    code_folders = tuple(_folder(entry or os.getcwd()) for entry in {*sys.path, os.path.dirname(os.__file__)})
    zones = list(zoneinfo.TZPATH)
    tzdata = importlib.util.find_spec("tzdata")
    if tzdata is not None and tzdata.origin:
        zones.append(os.path.dirname(tzdata.origin))
    zone_folders = tuple(map(_folder, zones))
    data_folders = (_folder(rates.default_rates_dir()), _folder(macro.default_macro_dir()))
    try:
        symbol_file = os.path.normcase(os.path.abspath(symbols._resolve_path(None)))
    except FileNotFoundError:
        symbol_file = None
    # Vela.exe modüllerini kendi dosyasının içinden yükler
    program = os.path.normcase(os.path.abspath(sys.executable)) if getattr(sys, "frozen", False) else None

    def may_read(path) -> bool:
        if isinstance(path, bytes):
            path = os.fsdecode(path)
        if not isinstance(path, str):
            return False
        path = os.path.normcase(os.path.abspath(path))
        if path == symbol_file or (path.endswith(".csv") and _is_inside(path, data_folders)):
            return True
        if path == program or _folder(path) in code_folders or _is_inside(path, zone_folders):  # ikincisi: base_library.zip
            return True
        return path.endswith(_CODE_SUFFIXES) and _is_inside(path, code_folders)

    def hook(event: str, args: tuple) -> None:
        if event == "open":
            path, mode, flags = args
            writes = (isinstance(mode, str) and any(c in mode for c in "wax+")) or (flags or 0) & _WRITE_FLAGS
            if writes or not may_read(path):
                raise PermissionError(REFUSED)
        elif event.startswith(_DENIED_EVENTS):
            if event == "os.add_dll_directory":  # Windows: gerektikçe yüklenen paketlerin kitaplıkları
                return
            if event in _LISTING_EVENTS and isinstance(args[0], str):  # modül arayıcı klasörleri listeler
                folder = os.path.normcase(os.path.abspath(args[0]))
                if _is_inside(folder, code_folders + zone_folders):
                    return
            raise PermissionError(REFUSED)

    sys.addaudithook(hook)


@functools.lru_cache(maxsize=None)
def prepare() -> None:
    """Alt süreçte bir kez, bellek sınırından önce: kodun göreceği modüller yüklenir, pandas'ın metin çalıştıran işlevleri
    kapanır."""
    for name in ("pandas", "numpy", "math", "statistics"):
        facade(name)
    harden_pandas()
