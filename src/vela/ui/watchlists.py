"""İzleme listeleri ve çoklu grafik yerleşimi (G-067).

Kullanıcının listeleri `veri/izleme_listeleri.json` dosyasında `{ad: [sembol, ...]}` olarak tutulur
(`VELA_IZLEME_DOSYASI` ile değişir). Hazır listeler (endeks listeleri ve Emtia) dosyada olmasa da görünür,
değiştirilemez ve silinemez. Listeleri yeni web arayüzünün sağ paneli kullanır.
"""

import json
import os
import threading
from pathlib import Path

from vela.data.symbols import load_symbols, select_symbols
from vela.data.atomic import atomic_write_text
from vela.data.deletions import update_deleted

DEFAULT_PATH = Path("veri") / "izleme_listeleri.json"
# Endeks listeleri `semboller.csv`'deki etiketlerdir (07.12: BIST100, MDAX, SP100, FTSE100, N225 eklendi).
# İlk dört listenin sırası G-083 kabul testiyle sabittir; yeniler arkaya eklenir.
BUILTIN = ("BIST30", "DAX40", "NASDAQ100", "Emtia", "BIST100", "MDAX", "SP100", "SP500", "FTSE100", "N225")


LOCK = threading.Lock()  # aynı anda iki kayıt dosyayı bozmasın (oku-değiştir-yaz)


def lists_path() -> Path:
    return Path(os.environ.get("VELA_IZLEME_DOSYASI") or DEFAULT_PATH)


def _builtin_lists() -> dict[str, list[str]]:
    return {name: select_symbols(group="emtia") if name == "Emtia" else select_symbols(index=name)
            for name in BUILTIN}


def _read_user_lists() -> dict[str, list[str]]:
    """Kullanıcı listeleri; dosya yoksa ya da okunamıyorsa boş sözlük."""
    path = lists_path()
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def _write_user_lists(lists: dict[str, list[str]]) -> None:
    """Atomik kayıt: geçici dosyaya yazılır, sonra adı değiştirilir (yarım dosya kalmaz)."""
    path = lists_path()
    atomic_write_text(path, json.dumps(lists, ensure_ascii=False, indent=2))


def load_watchlists() -> dict[str, list[str]]:
    """Hazır listeler (önce) ve kullanıcının listeleri."""
    return {**_builtin_lists(), **_read_user_lists()}


def save_watchlist(name: str, symbols: list[str]) -> None:
    """Listeyi kaydeder ya da günceller. Boş ad, hazır liste adı ya da listede (G-062) olmayan sembol → ValueError."""
    known = _check(name, symbols)
    with LOCK:
        lists = _read_user_lists()
        # Sembol tablosunda olmayan eski üyeler sayfada görünmez; kaydedince kaybolmasınlar (G-940: liste daha yeni
        # sembolleri tanıyan bir bilgisayardan gelmiş olabilir).
        hidden = [symbol for symbol in lists.get(name, []) if symbol not in known]
        _store(lists, name, [*symbols, *hidden])


def change_watchlist(name: str, added: list[str], removed: list[str]) -> list[str]:
    """Listeye sembol ekler, listeden çıkarır; liste yoksa oluşturur. Listenin yeni hâlini döndürür.

    Sayfa bunu kullanır (G-980): sayfa açıkken başka bir bilgisayardan gelen semboller silinmesin.
    """
    _check(name, added)
    with LOCK:
        lists = _read_user_lists()
        if name not in lists and removed and not added:
            return []  # başka yerde silinmiş liste, eski sayfadaki × yüzünden geri gelmesin
        symbols = [symbol for symbol in lists.get(name, []) if symbol not in removed]
        symbols += [symbol for symbol in dict.fromkeys(added) if symbol not in symbols]
        _store(lists, name, symbols)
    return symbols


def _check(name: str, symbols: list[str]) -> set[str]:
    """Ad ve sembolleri denetler; bilinen sembolleri döndürür."""
    if not name or not name.strip():
        raise ValueError("İzleme listesinin adı boş olamaz.")
    if name in BUILTIN:
        raise ValueError(f"{name} hazır bir liste; değiştirilemez.")
    known = set(load_symbols()["symbol"])
    unknown = [symbol for symbol in symbols if symbol not in known]
    if unknown:
        raise ValueError(f"Sembol listesinde olmayan semboller: {', '.join(unknown)}")
    return known


def _store(lists: dict[str, list[str]], name: str, symbols: list[str]) -> None:
    lists[name] = symbols
    update_deleted("liste", removed=[name])
    _write_user_lists(lists)


def delete_watchlist(name: str) -> None:
    """Kullanıcının listesini siler; hazır listeler silinemez (ValueError). Olmayan liste sessizce geçilir."""
    if name in BUILTIN:
        raise ValueError(f"{name} hazır bir liste; silinemez.")
    with LOCK:
        lists = _read_user_lists()
        if name in lists:
            del lists[name]
            update_deleted("liste", added=[name])
            _write_user_lists(lists)


