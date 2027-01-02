"""Grafikteki çizimler (G-096): veri biçimi ve sembol başına kayıt.

Çizimler `veri/cizimler.json` dosyasında `{sembol: [çizim, ...]}` olarak tutulur (`VELA_CIZIM_DOSYASI` ile
değişir). Bir çizim:

    {"id": "a1", "type": "trend", "color": "#2962ff",
     "points": [{"time": <UNIX saniyesi>, "price": <fiyat>}, ...]}

Türler ve nokta sayıları: trend 2, yatay 1 (G-096); fib 2, olcum 2, dikdortgen 2, kanal 3, metin 1 (G-100).
Sadece `metin` bir `text` alanı taşır (1–200 karakter).
06.12 (Yağız): ışın (`isin`, 2), uzatılmış çizgi (`uzatilmis`, 2), yatay ışın (`yatay-isin`, 1), dikey çizgi
(`dikey`, 1); her çizimde isteğe bağlı çizgi kalınlığı `width` (1–4 piksel, yoksa aracın varsayılanı).
07.12 (Yağız): Fibonacci uzatma (`fib-uzatma`, 3), kanal (`fib-kanal`, 3), zaman bölgeleri (`fib-zaman`, 2),
yelpaze (`fib-yelpaze`, 2); hacim profili: sabit aralık (`hacim-aralik`, 2) ve çapalı (`hacim-capa`, 1: seçilen
mumdan son muma kadar). Profil kaydedilmez; tarayıcıda mumlardan hesaplanır.
08.12 (Yağız): isteğe bağlı çizgi türü `style` ("duz", "kesik", "noktali"; yoksa aracın varsayılanı) ve
saydamlık `opacity` (0.25, 0.5, 0.75, 1; yoksa 1).
12.12 (Yağız): hacim profillerinde isteğe bağlı satır (çubuk) sayısı `rows` (10–200 tam sayı; yoksa 24).
G-2181: hacim profilinin yeri `side` ("sol", "sag", G-2340: yalnız çapalıda "son", son mumun sağında; yoksa sol).
G-2355: Andrews çatalı (`catal`, 3: çıkış noktası ve iki uç), ok (`ok`, 2), serbest kalem (`kalem`, 2–400 nokta).

Noktalar mumun zamanına ve serbest fiyata bağlıdır; böylece çizim başka zaman diliminde de aynı yerde durur.
"""

import json
import math
import os
import re
import threading
from pathlib import Path
from vela.data.atomic import atomic_write_text
from vela.data.user_file import read_to_change, read_to_show
from vela.data.deletions import update_deleted

DEFAULT_PATH = Path("veri") / "cizimler.json"
POINT_COUNTS = {"trend": 2, "yatay": 1, "fib": 2, "olcum": 2, "dikdortgen": 2, "kanal": 3, "metin": 1,
                "isin": 2, "uzatilmis": 2, "yatay-isin": 1, "dikey": 1,
                "fib-uzatma": 3, "fib-kanal": 3, "fib-zaman": 2, "fib-yelpaze": 2,
                "hacim-aralik": 2, "hacim-capa": 1,
                "pozisyon": 3, "catal": 3, "ok": 2, "kalem": None}  # None: 2–MAX_PEN_POINTS
FIELDS = {"id", "type", "color", "points", "text", "width", "style", "opacity", "rows", "side"}
WIDTHS = (1, 2, 3, 4)
STYLES = ("duz", "kesik", "noktali")
OPACITIES = (0.25, 0.5, 0.75, 1)
VOLUME_TYPES = ("hacim-aralik", "hacim-capa")
SIDES = ("sol", "sag", "son")
MIN_ROWS, MAX_ROWS = 10, 200
MAX_TEXT = 200
MAX_PEN_POINTS = 400
MAX_DRAWINGS = 500
MAX_ID_LENGTH = 64
_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")
LOCK = threading.Lock()  # aynı anda iki kayıt dosyayı bozmasın (oku-değiştir-yaz)


def drawings_path() -> Path:
    return Path(os.environ.get("VELA_CIZIM_DOSYASI") or DEFAULT_PATH)


def _read_all() -> dict[str, list[dict]]:
    return read_to_show(drawings_path()) or {}


def _write_all(data: dict[str, list[dict]]) -> None:
    """Atomik kayıt: geçici dosyaya yazılır, sonra adı değiştirilir (yarım dosya kalmaz)."""
    path = drawings_path()
    atomic_write_text(path, json.dumps(data, ensure_ascii=False, indent=1))


def _number(value, what: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"{what} sonlu bir sayı olmalı: {value!r}")
    return value


def validate_drawing(drawing) -> dict:
    """Çizimi denetler ve tek biçime getirir (zaman tam sayı, fiyat ondalık). Hatalıysa ValueError."""
    if not isinstance(drawing, dict):
        raise ValueError("Çizim bir sözlük olmalı.")
    unknown = set(drawing) - FIELDS
    if unknown:
        raise ValueError(f"Çizimde bilinmeyen alan: {', '.join(sorted(unknown))}")
    kind = drawing.get("type")
    if kind not in POINT_COUNTS:
        raise ValueError(f"Bilinmeyen çizim türü: {kind!r} (seçenekler: {', '.join(POINT_COUNTS)})")
    identifier = drawing.get("id")
    if not isinstance(identifier, str) or not 0 < len(identifier) <= MAX_ID_LENGTH:
        raise ValueError(f"Çizim kimliği 1–{MAX_ID_LENGTH} karakterlik bir metin olmalı.")
    color = drawing.get("color", "#2962ff")
    if not isinstance(color, str) or not _COLOR.match(color):
        raise ValueError(f"Renk #rrggbb biçiminde olmalı: {color!r}")
    points = drawing.get("points")
    if kind == "kalem":
        if not isinstance(points, list) or not 2 <= len(points) <= MAX_PEN_POINTS:
            raise ValueError(f"Serbest kalem çizimi 2–{MAX_PEN_POINTS} nokta ister.")
    elif not isinstance(points, list) or len(points) != POINT_COUNTS[kind]:
        raise ValueError(f"{kind} çizimi {POINT_COUNTS[kind]} nokta ister.")
    clean_points = []
    for point in points:
        if not isinstance(point, dict) or set(point) != {"time", "price"}:
            raise ValueError("Her nokta {'time', 'price'} alanlarını içermeli.")
        time = _number(point["time"], "Noktanın zamanı")
        if time != int(time):
            raise ValueError(f"Noktanın zamanı tam sayı (UNIX saniyesi) olmalı: {time!r}")
        clean_points.append({"time": int(time), "price": float(_number(point["price"], "Noktanın fiyatı"))})
    clean = {"id": identifier, "type": kind, "color": color, "points": clean_points}
    if "width" in drawing:
        width = drawing["width"]
        if isinstance(width, bool) or width not in WIDTHS:
            raise ValueError(f"Çizgi kalınlığı {WIDTHS[0]}–{WIDTHS[-1]} arasında bir tam sayı olmalı: {width!r}")
        clean["width"] = int(width)
    if "style" in drawing:
        if drawing["style"] not in STYLES:
            raise ValueError(f"Çizgi türü {', '.join(STYLES)} olmalı: {drawing['style']!r}")
        clean["style"] = drawing["style"]
    if "opacity" in drawing:
        opacity = drawing["opacity"]
        if isinstance(opacity, bool) or not isinstance(opacity, (int, float)) or opacity not in OPACITIES:
            raise ValueError(f"Saydamlık {', '.join(map(str, OPACITIES))} olmalı: {opacity!r}")
        clean["opacity"] = opacity
    if "rows" in drawing:
        rows = drawing["rows"]
        if kind not in VOLUME_TYPES:
            raise ValueError(f"{kind} çiziminde satır sayısı (rows) olamaz.")
        if isinstance(rows, bool) or not isinstance(rows, int) or not MIN_ROWS <= rows <= MAX_ROWS:
            raise ValueError(f"Satır sayısı {MIN_ROWS}–{MAX_ROWS} arasında bir tam sayı olmalı: {rows!r}")
        clean["rows"] = rows
    if "side" in drawing:
        if kind not in VOLUME_TYPES:
            raise ValueError(f"{kind} çiziminde kenar (side) olamaz.")
        if drawing["side"] not in SIDES:
            raise ValueError(f"Kenar {', '.join(SIDES)} olmalı: {drawing['side']!r}")
        if drawing["side"] == "son" and kind != "hacim-capa":
            raise ValueError("Son mumun sağı (side: son) yalnız çapalı hacim profilinde olur.")
        clean["side"] = drawing["side"]
    if kind == "metin":
        text = drawing.get("text")
        if not isinstance(text, str) or not 0 < len(text.strip()) <= MAX_TEXT:
            raise ValueError(f"Metin çiziminin yazısı 1–{MAX_TEXT} karakter olmalı.")
        clean["text"] = text.strip()
    elif "text" in drawing:
        raise ValueError(f"{kind} çiziminde yazı (text) olamaz.")
    return clean


def load_drawings(symbol: str) -> list[dict]:
    """Sembolün çizimleri (yoksa boş liste)."""
    drawings = _read_all().get(symbol, [])
    return drawings if isinstance(drawings, list) else []


def validate_drawings(drawings) -> list[dict]:
    """Bir sembolün çizimleri. Hatalı çizim, tekrar eden kimlik ya da MAX_DRAWINGS'ten fazla çizim → ValueError."""
    if not isinstance(drawings, list):
        raise ValueError("Çizimler bir liste olmalı.")
    if len(drawings) > MAX_DRAWINGS:
        raise ValueError(f"Bir sembolde en fazla {MAX_DRAWINGS} çizim olabilir.")
    clean = [validate_drawing(drawing) for drawing in drawings]
    ids = [drawing["id"] for drawing in clean]
    if len(set(ids)) != len(ids):
        raise ValueError("Çizim kimlikleri tekrar edemez.")
    return clean


def save_drawings(symbol: str, drawings: list) -> list[dict]:
    """Sembolün bütün çizimlerini yazar ve kaydedilen hâlini döndürür; boş liste sembolü dosyadan siler.

    Hatalı çizim (`validate_drawings`) → ValueError (hiçbir şey yazılmaz).
    """
    clean = validate_drawings(drawings)
    with LOCK:
        _store(read_to_change(drawings_path()) or {}, symbol, clean)
    return clean


def change_drawings(symbol: str, changed: list, removed: list) -> list[dict]:
    """Sadece değişen çizimleri yazar (kimliği bilinen yerinde değişir, yenisi sona eklenir), kaydedilen hâli döner.

    Grafik bunu kullanır (G-980): sayfa açıkken başka bir bilgisayardan gelen çizim, sayfa onu bilmediği için
    silinmesin. Hatalı çizim → ValueError (hiçbir şey yazılmaz).
    """
    new = {drawing["id"]: drawing for drawing in validate_drawings(changed)}
    gone = set(removed) - new.keys()
    with LOCK:
        data = read_to_change(drawings_path()) or {}
        stored = data.get(symbol)
        old = [item for item in (stored if isinstance(stored, list) else [])
               if isinstance(item, dict) and item.get("id") not in gone]
        merged = [new.pop(item.get("id"), item) for item in old] + list(new.values())
        if len(merged) > MAX_DRAWINGS:
            raise ValueError(f"Bir sembolde en fazla {MAX_DRAWINGS} çizim olabilir.")
        _store(data, symbol, merged)
    return merged


def _store(data: dict[str, list[dict]], symbol: str, drawings: list[dict]) -> None:
    if drawings:
        data[symbol] = drawings
        update_deleted("cizim", removed=[symbol])
    elif data.pop(symbol, None) is not None:
        update_deleted("cizim", added=[symbol])
    _write_all(data)
