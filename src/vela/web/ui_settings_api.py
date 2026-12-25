"""Arayüz ayarlarının bilgisayardaki kopyası (G-276, Yağız 11.12).

Sayfa ayarlarını tarayıcı saklamasında (`localStorage`, `vela.` ile başlayan anahtarlar: tema, dil, saat,
göstergeler, çizim ayarları…) tutar. Vela.exe'nin penceresi gizli moddaydı: bunlar her kapanışta siliniyordu.
`js/kalici.js` bütün `vela.*` anahtarlarını buraya eşitler, açılışta eksikleri buradan doldurur; yeni bir ayar
için ayrıca kod gerekmez. Dosya: `veri/arayuz_ayarlari.json` (masaüstünde `%LOCALAPPDATA%\\Vela\\veri`).

- `GET /api/arayuz-ayarlari` → `{"ayarlar": {anahtar: metin}}`; dosya yoksa ya da bozuksa boş. Site kipinde `kutu`: kutunun kimliği.
- `PUT` (ya da sayfa kapanırken `navigator.sendBeacon` için `POST`) `{"degisen": {anahtar: metin ya da null}}`: sadece
  değişen anahtarları yazar (null: siler). Sayfa bunu kullanır (G-940): eski değerlerle açık kalmış ikinci bir pencere ya
  da eşitlemeyle gelen ayar, başka bir ayar değişince ezilmesin. Dosya yoksa ya da okunamıyorsa hiçbir şey yazılmaz, yanıtta
  `"eksik": true` döner ve sayfa tam listeyi gönderir. `{"ayarlar": {...}}` tam listeyi yazar;
  listede olmayan anahtar silinir. Sadece kendi sayfamızdan; `vela.` dışı ve metin olmayan değerler atlanır.
"""

import json
import os
import threading
from pathlib import Path
from typing import Callable

from fastapi import FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool

from vela import site_mode
from vela.data.atomic import atomic_write_text
from vela.data.deletions import update_deleted

DEFAULT_PATH = Path("veri") / "arayuz_ayarlari.json"
PREFIX = "vela."
FAVORITES_KEY = "vela.gecmis.listeler"  # G-1261: sayfadaki `js/history-favorites.js` ile aynı anahtar
MAX_BYTES = 2_000_000  # strateji kodu da burada (vela.strateji.kod); bundan büyüğü sayfanın hatasıdır
LOCK = threading.Lock()  # dosyayı sayfa da eşitleme de yazar (oku-değiştir-yaz)


def settings_path() -> Path:
    return Path(os.environ.get("VELA_ARAYUZ_AYAR_DOSYASI") or DEFAULT_PATH)


def clean(values) -> dict[str, str]:
    if not isinstance(values, dict):
        return {}
    return {key: value for key, value in values.items()
            if isinstance(key, str) and key.startswith(PREFIX) and isinstance(value, str)}


def _read_file() -> dict[str, str] | None:
    """None: dosya yok ya da okunamıyor (boş ayar listesinden farklıdır)."""
    try:
        data = json.loads(settings_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return clean(data) if isinstance(data, dict) else None


def read_settings() -> dict[str, str]:
    return _read_file() or {}


def write_settings(values: dict[str, str]) -> None:
    atomic_write_text(settings_path(), json.dumps(values, ensure_ascii=False, indent=1, sort_keys=True))


def _save_page(body: dict) -> dict:
    with LOCK:
        before = _read_file()
        if isinstance(body.get("degisen"), dict):
            if before is None:
                return {"ayarlar": {}, "eksik": True}
            changed = body["degisen"]
            values = {**before, **clean(changed)}
            for key in [key for key, value in changed.items() if value is None]:
                values.pop(key, None)
        else:
            values = clean(body.get("ayarlar"))
        if sum(len(key) + len(value) for key, value in values.items()) > MAX_BYTES:
            raise HTTPException(413, "Arayüz ayarları çok büyük.")
        update_deleted("ayar", added=(before or {}).keys() - values.keys(), removed=values.keys())
        write_settings(values)
    return {"ayarlar": values}


def favorite_lists(text: str | None = None) -> list[dict]:
    """Sonuç geçmişinin favori listeleri: `[{"name", "items"}]`; adı boş olan ilk liste hazır "Favoriler" (G-1261;
    sayfadaki `readLists`, `js/history-lists.js`)."""
    try:
        saved = json.loads(read_settings().get(FAVORITES_KEY, "[]") if text is None else text)
    except ValueError:
        saved = []
    lists = [{"name": item["name"], "items": [key for key in item["items"] if isinstance(key, str)]}
             for item in (saved if isinstance(saved, list) else [])
             if isinstance(item, dict) and isinstance(item.get("name"), str) and isinstance(item.get("items"), list)]
    main = next((item for item in lists if not item["name"]), {"name": "", "items": []})
    return [main, *(item for item in lists if item["name"])]


def add_favorite(record: str, name: str = "") -> str:
    """G-1554: kaydı (sayfadaki `recordKey`) favori listesine ekler, liste yoksa oluşturur; döner: listenin adı.
    Kayıt zaten oradaysa bir şey değişmez. Ad kuralları sayfadakiyle aynı (`listNameError`)."""
    name = name.strip()
    if name.casefold() == "favoriler":
        name = ""
    if len(name) > 40 or "/" in name:
        raise ValueError('Listenin adı en fazla 40 karakter olabilir ve "/" içeremez.')
    with LOCK:
        values = _read_file()
        if values is None:  # sayfa dosyayı ilk açılışta tarayıcıdaki ayarlarla kurar; yarım dosya onları siler
            raise ValueError("Ayar dosyası henüz yok; önce programı bir kez aç.")
        lists = favorite_lists(values.get(FAVORITES_KEY, "[]"))
        target = next((item for item in lists if item["name"].casefold() == name.casefold()), None)
        if target is None:
            target = {"name": name, "items": []}
            lists.append(target)
        if record not in target["items"]:
            target["items"].append(record)
            write_settings({**values, FAVORITES_KEY: json.dumps(lists, ensure_ascii=False)})
    return target["name"] or "Favoriler"


def register_ui_settings_routes(app: FastAPI, *, check_own_page: Callable[[Request], None]) -> None:
    @app.get("/api/arayuz-ayarlari")
    def get_settings():
        answer = {"ayarlar": read_settings()}
        return answer if site_mode.address() is None else {**answer, "kutu": site_mode.box_id()}

    async def save(request: Request):
        check_own_page(request)
        raw = await request.body()
        if len(raw) > MAX_BYTES:
            raise HTTPException(413, "Arayüz ayarları çok büyük.")
        try:
            body = json.loads(raw or b"{}")
        except ValueError as exc:
            raise HTTPException(400, "Arayüz ayarları okunamadı.") from exc
        # Kilitli dosyayı beklemek sunucudaki öteki istekleri durdurmasın
        return await run_in_threadpool(_save_page, body if isinstance(body, dict) else {})

    app.add_api_route("/api/arayuz-ayarlari", save, methods=["PUT", "POST"])
