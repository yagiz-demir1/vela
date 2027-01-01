"""Veri paketini indirme ve fiyatı önce paketten okuma (G-621, Yağız 12.12: "hep çekmektense indirme tarafına geçelim").

Paketi gece iş akışı gizli `vela-veri` deposunun `veri-paketi` sürümüne yazar (`vela.data.pack`, G-620). Bu modül:

- `sync`: en çok `CHECK_HOURS` saatte bir (hata olursa `RETRY_MINUTES` dakika sonra) içerik listesini indirir; sadece
  sha256'sı yereldekinden farklı dosyaları alır, her dosyanın sha256'sını denetler (tutmazsa yazılmaz, eskisi kalır).
  Fiyat dosyaları birlikte geçerli olur (G-1390): biri inmezse paketin tamamı eski hâlinde kalır, inenler `.yeni`
  adıyla bekler ve sonraki denemede yeniden indirilmez.
  Giriş yapılmış hesap (G-983) ya da salt okunur anahtar gerekir (`VELA_VERI_ANAHTARI`, haber arşiviyle aynı). İlk iniş ~90 MB, sonraki günler birkaç MB.
- Aynı sürümdeki her içerik listesi (`*icerik.json`) böyle işlenir: fiyat paketi (`icerik.json`) ve gece hazırlanan
  mali tablolar (`finansal-<piyasa>-icerik.json`, G-622). `financials` hazır kaydı verir (`fundamentals_pit.load`).
- `pack_first`: fiyat kaynağını sarar. Pakette olan sembolde istenen günler paketten gelir; paketin son gününden sonraki
  günler (bugünün henüz pakette olmayan mumu) kaynaktan istenir. Kaynağa paketin son günü de sorulur: kapanışı paketten
  `SEAM_RTOL`'den fazla farklıysa (bugün temettü ya da bölünme) bütün aralık eskisi gibi kaynaktan gelir. Kaynak
  okunamazsa paketteki günler döner (internet yokken de grafik açılır). Pakette olmayan sembol: eski yol.

Paket klasörü mum deposunun içindedir (`<VELA_DEPO_DIR ya da .cache/depo>/paket`). İleride sunucuya geçişte sadece
indirme adresi değişir; içerik listesi ve dosyalar aynıdır. Site kipinde (G-1300) paketi sunucu indirir, kutular ortak
kopyayı salt okunur görür: buradaki eşitlemelerin hiçbiri çalışmaz. Sunucunun kendisi `python -m vela.data.pack_sync` ile indirir
(G-1351, `bulut/site/gece.py`).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import OrderedDict
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd

from vela import site_mode
from vela.data import old_prices, pack, private_repo
from vela.data.quality import without_stray_closes
from vela.data.atomic import atomic_write_text, atomic_write_with, replace_patiently
from vela.data.history import DEFAULT_START, lacks_early_years
from vela.data.symbols import is_delisted

RELEASE_URL = "https://api.github.com/repos/yagiz-demir1/vela-veri/releases/tags/veri-paketi"
CHECK_HOURS = 12
RETRY_MINUTES = 60
SEAM_RTOL = 1e-4  # paket ile kaynağın aynı gün kapanışı; paketin geri kurma hatası ≤ 2e-5
STATE_FILE = "durum.json"
STAGED = ".yeni"  # inmiş ama öbür fiyat dosyalarını bekleyen dosya (G-1390)
FILE_RETRY_WAITS = (1.0, 3.0)  # saniye; tek dosya ağ hatasıyla inmezse aynı eşitlemede yeniden denenir
MEMO_SIZE = 64

Get = Callable[[str, str, str], bytes]  # (adres, anahtar, Accept) → baytlar
_SYNC_LOCK = threading.Lock()
_SWAP_LOCK = threading.Lock()  # fiyat dosyaları yerine konurken (çok kısa) okuyan bekler
_MEMO: OrderedDict[tuple, pd.DataFrame] = OrderedDict()
_MEMO_LOCK = threading.Lock()
_BACKGROUND: dict[str, threading.Thread] = {}


def default_dir() -> Path:
    return Path(os.environ.get("VELA_DEPO_DIR", ".cache/depo")) / pack.PACK_DIR


class _DropAuthOnRedirect(urllib.request.HTTPRedirectHandler):
    """Sürüm eki başka bir sunucuya (imzalı adres) yönlenir; anahtar oraya gönderilmez (iki kimlik reddedilir)."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new is not None and urllib.parse.urlsplit(newurl).netloc != urllib.parse.urlsplit(req.full_url).netloc:
            new.remove_header("Authorization")
        return new


def _key_opener() -> urllib.request.OpenerDirector:
    return urllib.request.build_opener(_DropAuthOnRedirect)


def default_get(url: str, secret: str, accept: str) -> bytes:
    if secret == private_repo.ACCOUNT:
        return private_repo.get(url, timeout=120)
    request = urllib.request.Request(url, headers={"Authorization": f"Bearer {secret}", "Accept": accept,
                                                   "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "vela"})
    try:
        with _key_opener().open(request, timeout=120) as response:
            return response.read()
    except urllib.error.HTTPError as error:
        from vela.data import news_sync

        if secret != news_sync.saved_key():
            raise
        return private_repo.after_key_error(error, url, secret, timeout=120, missing_means_refused=url == RELEASE_URL)


def read_state(pack_dir: str | Path | None = None) -> dict:
    try:
        state = json.loads((Path(pack_dir or default_dir()) / STATE_FILE).read_text(encoding="utf-8"))
        return state if isinstance(state, dict) else {}
    except (OSError, ValueError):
        return {}


def _due(stamp: str | None, delta: timedelta, now: datetime) -> bool:
    try:
        return stamp is None or now - datetime.fromisoformat(stamp) >= delta
    except ValueError:
        return True


def _sync_due(state: dict, now: datetime) -> bool:
    """Yeni eşitleme zamanı geldi mi? Son denemede inmeyen dosya varsa ya da fiyat paketi hiç bütün olarak
    doğrulanmadıysa (G-1390 öncesi iniş) 12 saat beklenmez."""
    if not _due(state.get("attempt"), timedelta(minutes=RETRY_MINUTES), now):
        return False
    return bool(state.get("missing")) or not state.get("verified") \
        or _due(state.get("checked"), timedelta(hours=CHECK_HOURS), now)


def sync(pack_dir: str | Path | None = None, *, get: Get | None = None, secret: str | None = None,
         now: datetime | None = None, force: bool = False) -> dict:
    """Paketi gerekiyorsa günceller; durum sözlüğünü döner (`STATE_FILE`)."""
    from vela.data import news_sync

    pack_dir, now = Path(pack_dir or default_dir()), now or datetime.now()
    if site_mode.address() is not None:
        return read_state(pack_dir)
    with _SYNC_LOCK:
        state = read_state(pack_dir)
        if not force and not _sync_due(state, now):
            return state
        secret = secret or news_sync.token()
        if not secret:
            return {**state, "error": "anahtar yok"}
        pack_dir.mkdir(parents=True, exist_ok=True)
        state = {**state, "attempt": now.isoformat(timespec="seconds")}
        atomic_write_text(pack_dir / STATE_FILE, json.dumps(state), newline="")
        get = get or default_get
        try:
            release = json.loads(get(RELEASE_URL, secret, "application/vnd.github+json"))
            assets = {item["name"]: item["url"] for item in release.get("assets", [])}
            remote = json.loads(get(assets[pack.MANIFEST], secret, "application/octet-stream"))
            remote["files"]
        except Exception as error:  # noqa: BLE001 (ağ ya da biçim: eski paket kalır, sonra yeniden denenir)
            state["error"] = str(error) if isinstance(error, private_repo.Unavailable) else f"{type(error).__name__}: {error}"
            atomic_write_text(pack_dir / STATE_FILE, json.dumps(state), newline="")
            return state
        failed, downloaded = [], 0
        kept, got = _sync_prices(pack_dir, remote, assets, get, secret, failed, verified=bool(state.get("verified")))
        downloaded += got
        if not failed:  # yoksa eldeki paket (tarihi, sembolleri) eskisi gibi durur
            state.update(verified=True, date=remote.get("date"), symbols=remote.get("symbols"))
        for name in sorted(n for n in assets if n.endswith("-" + pack.MANIFEST)):  # mali tablolar (G-622)
            try:
                extra = json.loads(get(assets[name], secret, "application/octet-stream"))
                extra["files"]
            except Exception as error:  # noqa: BLE001
                failed.append(f"{name}: {error}")
                continue
            _, got = _sync_manifest(pack_dir, name, extra, assets, get, secret, failed)
            downloaded += got
        state.update(checked=now.isoformat(timespec="seconds"), error="; ".join(failed[:3]),
                     missing=len(failed), downloaded=downloaded,
                     bytes=sum(entry["bytes"] for entry in kept.values()))
        atomic_write_text(pack_dir / STATE_FILE, json.dumps(state), newline="")
        return state


def _digest(path: Path) -> str | None:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None


def _get_file(url: str, get: Get, secret: str) -> bytes:
    """Tek dosya; ağ hatasında `FILE_RETRY_WAITS` aralarla yeniden denenir. Sunucunun kesin reddi (4xx) denenmez."""
    for wait in (*FILE_RETRY_WAITS, None):
        try:
            return get(url, secret, "application/octet-stream")
        except private_repo.Unavailable:
            raise
        except OSError as error:
            if wait is None or 400 <= getattr(error, "code", 0) < 500:
                raise
            time.sleep(wait)
    raise AssertionError("ulaşılmaz")


def _sync_prices(pack_dir: Path, remote: dict, assets: dict, get: Get, secret: str, failed: list[str], *,
                 verified: bool = False) -> tuple[dict, int]:
    """Fiyat paketini bütün olarak eşitler (G-1390): (yereldeki geçerli kayıtlar, indirilen bayt).

    Yıl dosyaları ile düzeltme çarpanları birbirine bağlıdır: bir yıl eksikse geçmişte boşluk, çarpan eskiyse bölünme
    gününde sahte düşüş olur ve ikisi de fiyat önbelleğine geçer. Bu yüzden inenler önce `.yeni` adıyla durur, hepsi
    tamamsa birlikte yerine konur. `verified`: eldeki dosyalar böyle konmuştu; değilse sha256'ları diskten hesaplanır
    (eski sürüm, inmeyen dosyanın yerine eskisini bırakabiliyordu)."""
    local = pack.read_manifest(pack_dir)["files"]
    ready, downloaded = [], 0
    for name, entry in remote["files"].items():
        path, staged = pack_dir / name, pack_dir / (name + STAGED)
        known = local.get(name, {}).get("sha256") if verified and path.is_file() else None
        if (known or _digest(path)) == entry["sha256"]:
            continue
        if _digest(staged) != entry["sha256"]:
            try:
                data = _get_file(assets[name], get, secret)
                if hashlib.sha256(data).hexdigest() != entry["sha256"]:
                    raise ValueError("sha256 tutmadı")
                atomic_write_with(staged, lambda temp, data=data: Path(temp).write_bytes(data))
                downloaded += len(data)
            except Exception as error:  # noqa: BLE001
                failed.append(f"{name}: {error}")
                continue
        ready.append(name)
    if failed:
        return local, downloaded
    text = json.dumps(remote, ensure_ascii=False, indent=1)
    with _SWAP_LOCK:
        try:
            if ready:  # liste yokken paket okunmaz: yarıda kalırsa karışık dosyalar kullanılmaz, sonraki deneme tamamlar
                (pack_dir / pack.MANIFEST).unlink(missing_ok=True)
            for name in ready:
                replace_patiently(pack_dir / (name + STAGED), pack_dir / name)
            atomic_write_text(pack_dir / pack.MANIFEST, text, newline="")
        except OSError as error:
            failed.append(f"{pack.MANIFEST}: {error}")
            return pack.read_manifest(pack_dir)["files"], downloaded
    for path in [*pack_dir.glob("*" + STAGED), *(pack_dir / name for name in set(local) - set(remote["files"]))]:
        path.unlink(missing_ok=True)
    return remote["files"], downloaded


def _sync_manifest(pack_dir: Path, manifest_name: str, remote: dict, assets: dict, get: Get, secret: str,
                   failed: list[str]) -> tuple[dict, int]:
    """Bir içerik listesinin dosyalarını eşitler: (yereldeki geçerli kayıtlar, indirilen bayt). Dosyaları birbirinden
    bağımsız listeler içindir (mali tablolar, haberler); fiyat listesi `_sync_prices`'a gider."""
    if manifest_name == pack.MANIFEST:
        return _sync_prices(pack_dir, remote, assets, get, secret, failed)
    local = pack.read_manifest(pack_dir, manifest_name)["files"]
    kept, downloaded = {}, 0
    for name, entry in remote["files"].items():
        path = pack_dir / name
        if local.get(name, {}).get("sha256") == entry["sha256"] and path.is_file():
            kept[name] = entry
            continue
        try:
            data = get(assets[name], secret, "application/octet-stream")
            if hashlib.sha256(data).hexdigest() != entry["sha256"]:
                raise ValueError("sha256 tutmadı")
            atomic_write_with(path, lambda temp, data=data: Path(temp).write_bytes(data))
            kept[name], downloaded = entry, downloaded + len(data)
        except Exception as error:  # noqa: BLE001
            failed.append(f"{name}: {error}")
            if name in local and path.is_file():
                kept[name] = local[name]  # eski dosya kalır
    atomic_write_text(pack_dir / manifest_name, json.dumps({**remote, "files": kept}, ensure_ascii=False, indent=1), newline="")
    for name in set(local) - set(kept):
        (pack_dir / name).unlink(missing_ok=True)
    return kept, downloaded


def sync_only(manifest_name: str, pack_dir: str | Path | None = None, *, get: Get | None = None,
              secret: str | None = None) -> dict:
    """Sürümden tek bir içerik listesini ve dosyalarını eşitler (G-1051: haber sayfası). Fiyat ve mali tablo dosyalarına
    ve paketin son bakış zamanına dokunmaz. Döner: {"error", "downloaded"}."""
    from vela.data import news_sync

    if site_mode.address() is not None:
        return {"error": "", "downloaded": 0}
    pack_dir = Path(pack_dir or default_dir())
    secret = secret or news_sync.token()
    if not secret:
        return {"error": "anahtar yok", "downloaded": 0}
    get = get or default_get
    with _SYNC_LOCK:
        failed: list[str] = []
        try:
            release = json.loads(get(RELEASE_URL, secret, "application/vnd.github+json"))
            assets = {item["name"]: item["url"] for item in release.get("assets", [])}
            remote = json.loads(get(assets[manifest_name], secret, "application/octet-stream"))
            remote["files"]
        except Exception as error:  # noqa: BLE001 (ağ ya da biçim: eski dosyalar kalır)
            return {"error": f"{type(error).__name__}: {error}", "downloaded": 0}
        pack_dir.mkdir(parents=True, exist_ok=True)
        before = pack.read_manifest(pack_dir, manifest_name)
        _, downloaded = _sync_manifest(pack_dir, manifest_name, remote, assets, get, secret, failed)
        if failed:  # eksik iniş güncel sayılmasın: eski tarih kalır, kendiliğinden eşitleme yeniden dener
            manifest = {**pack.read_manifest(pack_dir, manifest_name), "updated": before.get("updated")}
            atomic_write_text(pack_dir / manifest_name, json.dumps(manifest, ensure_ascii=False, indent=1), newline="")
        return {"error": "; ".join(failed[:3]), "downloaded": downloaded}


def sync_in_background(pack_dir: str | Path | None = None) -> None:
    """Zamanı geldiyse `sync`'i arka planda başlatır (bekletmez; aynı klasör için tek iş)."""
    from vela.data import news_sync

    if site_mode.address() is not None:
        return
    pack_dir = Path(pack_dir or default_dir())
    state = read_state(pack_dir)
    if not _sync_due(state, datetime.now()) or not news_sync.token():
        return
    key = str(pack_dir.resolve())
    with _MEMO_LOCK:
        running = _BACKGROUND.get(key)
        if running is not None and running.is_alive():
            return
        thread = threading.Thread(target=sync, args=(pack_dir,), daemon=True, name="veri-paketi")
        _BACKGROUND[key] = thread
    thread.start()


def first_sync_bytes(pack_dir: str | Path | None = None) -> int | None:
    """Paket bu bilgisayara ilk kez iniyorsa şimdiye kadar inen bayt, yoksa None (G-1273; bütünü ~110 MB).

    Sayfa bunu bekler: yüzlerce hisse isteyen ekran beklemezse hepsi tek tek Yahoo'dan iner, istek sınırına takılır.
    Fiyat listesi mali tablolardan önce yazılır; bu yüzden bitiş `checked` ile anlaşılır."""
    pack_dir = Path(pack_dir or default_dir())
    if not _SYNC_LOCK.locked() or read_state(pack_dir).get("checked"):
        return None
    try:
        return sum(path.stat().st_size for path in pack_dir.iterdir())
    except OSError:
        return 0


def _stamp(pack_dir: Path) -> int | None:
    """İçerik listesinin değişme anı; liste yoksa None. Dosyalar o an yerine konuyorsa bitmesi beklenir."""
    for _ in range(2):
        try:
            return (pack_dir / pack.MANIFEST).stat().st_mtime_ns
        except OSError:
            with _SWAP_LOCK:
                pass
    return None


def stored(symbol: str, pack_dir: str | Path | None = None, since: int | None = None) -> pd.DataFrame:
    """Paketteki sembol (düzeltilmiş OHLCV + raw_close); paket ya da sembol yoksa boş. Aynı paket sürümü bellekte.

    `since`: sadece bu yıl ve sonrası (G-1081, `pack.read_symbol`); bütün geçmiş bellekteyse ondan kesilir.
    Eksik dosyalı paket okunmaz; okurken paket değiştiyse yeniden okunur (G-1390)."""
    pack_dir = Path(pack_dir or default_dir())
    for _ in range(3):
        stamp = _stamp(pack_dir)
        if stamp is None:
            return pd.DataFrame()
        whole = (str(pack_dir), stamp, symbol)
        first = since
        if first is not None:
            years = pack.price_years(pack_dir)
            first = first if years and first > years[0] else None  # paketin ilk yılı ya da öncesi: bütün geçmiş
        key = whole if first is None else (*whole, first)
        with _MEMO_LOCK:
            if key in _MEMO:
                _MEMO.move_to_end(key)
                return _MEMO[key].copy()
            if whole in _MEMO:
                df = _MEMO[whole]
                return df[df.index >= pd.Timestamp(year=first, month=1, day=1)].copy()
        try:
            df = pack.read_symbol(pack_dir, symbol, since=first) if pack.is_whole(pack_dir) else None
        except Exception:  # noqa: BLE001 (yarım ya da bozuk dosya: eski yol)
            df = None
        if _stamp(pack_dir) != stamp:
            continue
        if df is None:
            return pd.DataFrame()
        with _MEMO_LOCK:
            _MEMO[key] = df
            while len(_MEMO) > MEMO_SIZE:
                _MEMO.popitem(last=False)
        return df.copy()
    return pd.DataFrame()


def version(pack_dir: str | Path | None = None) -> tuple[str, int] | None:
    """Diskteki paketin kimliği (klasör, değişme anı); paket yoksa None."""
    pack_dir = Path(pack_dir or default_dir())
    stamp = _stamp(pack_dir)
    return None if stamp is None else (str(pack_dir), stamp)


def data_version(pack_dir: str | Path | None = None) -> str:
    """G-2123: sonuç kaydına yazılan veri sürümü, "<paket günü> <fiyat içeriğinin özeti>"; paket yoksa "yok"."""
    manifest = pack.read_manifest(pack_dir or default_dir())
    if not manifest["files"]:
        with _SWAP_LOCK:  # dosyalar yerine konurken liste kısa süre yoktur
            manifest = pack.read_manifest(pack_dir or default_dir())
    if not manifest["files"]:
        return "yok"
    contents = sorted((name, str(entry.get("content"))) for name, entry in manifest["files"].items())
    return f"{manifest.get('date') or '?'} {hashlib.sha256(repr(contents).encode()).hexdigest()[:8]}"


def closes(symbols, pack_dir: str | Path | None = None) -> pd.DataFrame | None:
    """Birçok sembolün düzeltilmiş kapanışları (`pack.read_closes`); paket yoksa, eksikse ya da bozuksa None. Okurken paket
    değiştiyse yeniden okunur (`stored` gibi)."""
    pack_dir = Path(pack_dir or default_dir())
    for _ in range(3):
        stamp = _stamp(pack_dir)
        if stamp is None:
            return None
        try:
            table = pack.read_closes(pack_dir, symbols) if pack.is_whole(pack_dir) else None
        except Exception:  # noqa: BLE001 (yarım ya da bozuk dosya)
            table = None
        if _stamp(pack_dir) == stamp:
            return table
    return None


def verified(pack_dir: str | Path | None = None) -> bool:
    """Eldeki fiyat paketi bütün olarak indi ve denetlendi mi (G-1390)?"""
    return bool(read_state(pack_dir).get("verified"))


def spliced_version(symbol: str, pack_dir: str | Path | None = None) -> str | None:
    """Pakette ikinci kaynakla düzeltilen sembolün düzeltme sürümü (G-990); düzeltilmediyse None."""
    return (pack.read_manifest(pack_dir or default_dir()).get("spliced") or {}).get(symbol)


def pack_first(fetch: Callable[[str, str, str], pd.DataFrame], pack_dir: str | Path | None = None
               ) -> Callable[[str, str, str], pd.DataFrame]:
    """`load_prices` biçiminde kaynak: önce paket, paketten sonraki günler `fetch`'ten."""

    def wrapped(ticker: str, start: str, end: str) -> pd.DataFrame:
        from vela.data.loader import _normalize

        sync_in_background(pack_dir)
        first, last = pd.Timestamp(start), pd.Timestamp(end)
        # G-1081: son günler istenirken ("Şimdi güncelle", günlük yenileme) paketin 27 yılı değil, isteğin başladığı
        # yıl ve sonrası okunur. Aşağıdaki kullanımlar (aralık, son gün, dikiş için son iki gün) en az üç günü olan
        # böyle bir parçayla aynı sonucu verir. Üç gün yoksa (yılın ilk günleri) önceki yıl da, yine yoksa (işlemi
        # durmuş ya da yeni girmiş sembol) bütün geçmiş okunur; 2000 öncesi istek ve yeniden ölçekleme (aşağıda) de
        # bütün geçmişi ister.
        recent = first >= pd.Timestamp(DEFAULT_START)
        data = stored(ticker, pack_dir, since=first.year) if recent else stored(ticker, pack_dir)
        if recent and len(data) < 3:
            data = stored(ticker, pack_dir, since=first.year - 1)
        if recent and len(data) < 3:
            recent, data = False, stored(ticker, pack_dir)
        if data.empty:
            return fetch(ticker, start, end)
        if first < pd.Timestamp(DEFAULT_START) and lacks_early_years(ticker, data.index[0]):
            # G-1033: paket henüz eski yılları taşımıyor. Hata yutulmaz: yutulsaydı önbellek o yılları "indirildi" sayardı.
            head = _normalize(fetch(ticker, start, data.index[0].strftime("%Y-%m-%d")))
            if head.empty or lacks_early_years(ticker, pd.DatetimeIndex(head.index).tz_localize(None)[0]):
                raise ValueError(f"{ticker}: 2000 öncesi fiyatlar eksik geldi")
            head.index = pd.DatetimeIndex(head.index).tz_localize(None).normalize()
            data = pd.concat([head[head.index < data.index[0]], data])
        part = data[(data.index >= first) & (data.index < last)]
        final = data.index[-1]
        if last <= final + pd.Timedelta(days=1) or is_delisted(ticker):
            return part
        try:
            tail = _normalize(fetch(ticker, final.strftime("%Y-%m-%d"), end))
        except Exception:  # noqa: BLE001 (kaynak yok: paketteki günler yeter)
            return part
        tail.index = pd.DatetimeIndex(tail.index).tz_localize(None) if pd.DatetimeIndex(tail.index).tz else tail.index
        tail.index = pd.DatetimeIndex(tail.index).normalize()
        if final in tail.index and ticker in old_prices.RATES:
            part = part[part.index < final]  # kur ölçeklenmez: fark günün kapanmamış olmasından; düzeltilmiş günler kalır
            final -= pd.Timedelta(days=1)
        elif final in tail.index:
            # G-1067: paketin son günü başıboş kapanışsa pakette düzeltilmiştir; kaynağınki de aynı kuralla okunur.
            seam = without_stray_closes(ticker, pd.concat([data[data.index < final].iloc[-2:], tail.loc[[final]]]))
            old, new = float(data.at[final, "close"]), float(seam.at[final, "close"])
            if abs(new - old) > SEAM_RTOL * abs(old):
                fresh = fetch(ticker, start, end)  # paketten sonra düzeltme değişmiş: hepsi kaynaktan
                if fresh is None or fresh.empty or not spliced_version(ticker, pack_dir):
                    return fresh
                # G-990: Yahoo'nun eski günleri ve ham kapanışı paketteki düzeltilmiş hâliyle, yeni ölçekte kalır.
                fresh = _normalize(fresh)
                data = stored(ticker, pack_dir) if recent else data  # birleştirme paketin bütün geçmişini ister
                joined = old_prices.splice(old_prices.fix_close(old_prices.fix_raw(fresh, data), data), data)
                return joined[joined.index >= first]
        newer = tail[(tail.index > final) & (tail.index >= first) & (tail.index < last)]
        return pd.concat([part, newer]) if not newer.empty else part

    return wrapped


_FIN_MEMO: dict[str, tuple[int, dict]] = {}


def financials(symbol: str, market: str, pack_dir: str | Path | None = None) -> dict | None:
    """Gece hazırlanmış mali tablo kaydı (`fundamentals_pit.load` biçiminde) ya da None (G-622).

    `market`: "abd" ya da "diger" (`finansal_gece.market_file`). Dosya değişmedikçe bellekten okunur.
    """
    from vela.data import finansal_gece

    pack_dir = Path(pack_dir or default_dir())
    sync_in_background(pack_dir)
    path = pack_dir / finansal_gece.market_file(market)
    try:
        stamp = path.stat().st_mtime_ns
    except OSError:
        return None
    key = str(path)
    with _MEMO_LOCK:
        hit = _FIN_MEMO.get(key)
    if hit is None or hit[0] != stamp:
        hit = (stamp, finansal_gece.read(path)["symbols"])
        with _MEMO_LOCK:
            _FIN_MEMO[key] = hit
    item = hit[1].get(symbol)
    return item if isinstance(item, dict) and item.get("records") else None


def waiting(pack_dir: str | Path | None = None) -> bool:
    """Hesap onay bekliyor (G-1130): giriş var ama son deneme bu yüzden geri çevrildi."""
    from vela.data import news_sync

    return site_mode.address() is None and news_sync.token() == private_repo.ACCOUNT and read_state(pack_dir).get("error") == private_repo.NOT_APPROVED


def why_missing() -> str:
    """İnmemiş veri dosyasının nedeni: "giris" (giriş yapılmadı), "onay" (hesap onay bekliyor), "inmedi",
    "site" (site kipinde sunucudaki paket eksik)."""
    from vela.data import news_sync

    if site_mode.address() is not None:
        return "site"
    return "giris" if not news_sync.token() else "onay" if waiting() else "inmedi"


def status(pack_dir: str | Path | None = None) -> dict:
    """Ayarlar → Veri için: paket tarihi, sembol sayısı, boyut, son denetim, hata, erişim var mı ve nereden (ortam, dosya, hesap, site);
    `onay`: hesap onay bekliyor, erişim yok; `ilk_inis`: paket ilk kez iniyorsa inen bayt."""
    from vela.data import news_sync

    pack_dir = Path(pack_dir or default_dir())
    state = read_state(pack_dir)
    manifest = pack.read_manifest(pack_dir)
    secret = news_sync.token()
    place = "dosya" if secret else None
    if secret == private_repo.ACCOUNT:
        place = "hesap"
    elif os.environ.get(news_sync.TOKEN_NAME):
        place = "ortam"
    if site_mode.address() is not None:  # ortak paket kutuya bağlıdır, okunabiliyorsa erişim vardır, giriş gerekmez
        secret, place = manifest.get("date"), "site"
    unapproved = waiting(pack_dir)
    return {"tarih": manifest.get("date"), "sembol": manifest.get("symbols"),
            "bayt": sum(entry.get("bytes", 0) for entry in manifest["files"].values()),
            "denetim": state.get("checked"), "hata": state.get("error", ""), "anahtar": bool(secret) and not unapproved,
            "anahtar_yeri": place, "onay": unapproved, "ilk_inis": first_sync_bytes(pack_dir)}


def main(argv: list[str] | None = None) -> int:
    """Sunucunun indirme işi (G-1351). Anahtar komut satırında görünmesin diye dosyadan okunur."""
    parser = argparse.ArgumentParser(description="Veri paketini indirir")
    parser.add_argument("--klasor", type=Path, required=True)
    parser.add_argument("--anahtar-dosyasi", type=Path, required=True)
    args = parser.parse_args(argv)
    if site_mode.address() is not None:  # `sync` hiçbir şey yapmadan eski durumu dönerdi
        print("VELA_WEB_ADRESI açıkken paket indirilmez", file=sys.stderr)
        return 1
    try:
        secret = args.anahtar_dosyasi.read_text(encoding="utf-8").strip()
    except OSError as error:
        print(f"Anahtar okunamadı: {error.strerror}", file=sys.stderr)
        return 1
    state = sync(args.klasor, secret=secret, force=True)
    error = state.get("error") or ("" if pack.read_manifest(args.klasor).get("date") else "paket inmedi")
    if error:
        print(f"Paket güncellenemedi: {error}", file=sys.stderr)
        return 1
    print(f"Paket: {state.get('date')}, {state.get('symbols')} sembol, inen {state.get('downloaded', 0) / 1e6:.1f} MB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
