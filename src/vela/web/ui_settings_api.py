"""Arayüz ayarlarının bilgisayardaki kopyası (G-276, Yağız 11.12).

Sayfa ayarlarını tarayıcı saklamasında (`localStorage`, `vela.` ile başlayan anahtarlar: tema, dil, saat,
göstergeler, çizim ayarları…) tutar. Vela.exe'nin penceresi gizli moddaydı: bunlar her kapanışta siliniyordu.
`js/kalici.js` bütün `vela.*` anahtarlarını buraya eşitler, açılışta eksikleri buradan doldurur; yeni bir ayar
için ayrıca kod gerekmez. Dosya: `veri/arayuz_ayarlari.json` (masaüstünde `%LOCALAPPDATA%\\Vela\\veri`).

- `GET /api/arayuz-ayarlari` → `{"ayarlar": {anahtar: metin}}`; dosya yoksa ya da bozuksa boş.
- `PUT` (ya da sayfa kapanırken `navigator.sendBeacon` için `POST`) `{"ayarlar": {...}}`: tam listeyi yazar;
  listede olmayan anahtar silinir. Sadece kendi sayfamızdan; `vela.` dışı ve metin olmayan değerler atlanır.
- Dışarıdan (eşitlemeden) gelen değerler (G-923): normalde tarayıcıdaki değer dosyayı yener. `announce` ile bildirilen
  değerler tersine tarayıcıdakini yener: `GET` bunları `gelen` (null: silindi) ve `gelen_no` ile verir, sayfa saklamasına
  yazar ve kaydederken aynı `gelen_no`'yu gönderir. O numarayı bilmeyen (daha önce açılmış) sayfanın kaydı gelen
  değerleri ezemez.
"""

import json
import os
import threading
import uuid
from pathlib import Path
from typing import Callable

from fastapi import FastAPI, HTTPException, Request

from vela.data.atomic import atomic_write_text

DEFAULT_PATH = Path("veri") / "arayuz_ayarlari.json"
PREFIX = "vela."
MAX_BYTES = 2_000_000  # strateji kodu da burada (vela.strateji.kod); bundan büyüğü sayfanın hatasıdır
LOCK = threading.Lock()  # dosyayı sayfa da eşitleme de yazar (oku-değiştir-yaz)


def settings_path() -> Path:
    return Path(os.environ.get("VELA_ARAYUZ_AYAR_DOSYASI") or DEFAULT_PATH)


def clean(values) -> dict[str, str]:
    if not isinstance(values, dict):
        return {}
    return {key: value for key, value in values.items()
            if isinstance(key, str) and key.startswith(PREFIX) and isinstance(value, str)}


def read_settings() -> dict[str, str]:
    try:
        return clean(json.loads(settings_path().read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return {}


def write_settings(values: dict[str, str]) -> None:
    atomic_write_text(settings_path(), json.dumps(values, ensure_ascii=False, indent=1, sort_keys=True))


def _incoming_path() -> Path:
    return settings_path().with_name("arayuz_ayarlari_gelen.json")


def _incoming() -> dict:
    """Sayfanın henüz almadığı değerler: {"no": metin, "degerler": {anahtar: metin ya da None}}; yoksa boş."""
    try:
        data = json.loads(_incoming_path().read_text(encoding="utf-8"))
        return {"no": str(data["no"]), "degerler": dict(data["degerler"])}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def announce(values: dict[str, str | None]) -> None:
    """Dışarıdan gelen ayarları sayfaya bildirir (None: silindi). Çağıran `LOCK`'u tutar ve dosyayı kendi yazar."""
    waiting = {**_incoming().get("degerler", {}), **values}
    atomic_write_text(_incoming_path(), json.dumps({"no": uuid.uuid4().hex, "degerler": waiting}, ensure_ascii=False))


def _save_page(values: dict[str, str], seen: str | None) -> dict[str, str]:
    with LOCK:
        incoming = _incoming()
        if incoming and incoming["no"] != seen:
            merged = {**values, **incoming["degerler"]}
            values = {key: value for key, value in merged.items() if value is not None}
        write_settings(values)
        if incoming and incoming["no"] == seen:
            _incoming_path().unlink(missing_ok=True)
    return values


def register_ui_settings_routes(app: FastAPI, *, check_own_page: Callable[[Request], None]) -> None:
    @app.get("/api/arayuz-ayarlari")
    def get_settings():
        with LOCK:
            incoming = _incoming()
            answer = {"ayarlar": read_settings()}
        return {**answer, "gelen": incoming["degerler"], "gelen_no": incoming["no"]} if incoming else answer

    async def save(request: Request):
        check_own_page(request)
        raw = await request.body()
        if len(raw) > MAX_BYTES:
            raise HTTPException(413, "Arayüz ayarları çok büyük.")
        try:
            body = json.loads(raw or b"{}")
        except ValueError as exc:
            raise HTTPException(400, "Arayüz ayarları okunamadı.") from exc
        body = body if isinstance(body, dict) else {}
        return {"ayarlar": _save_page(clean(body.get("ayarlar")), body.get("gelen_no"))}

    app.add_api_route("/api/arayuz-ayarlari", save, methods=["PUT", "POST"])
