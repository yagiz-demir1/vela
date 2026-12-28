"""Uygulamadaki "Başlıkları güncelle" (G-167, Yağız 11.12): gizli arşiv + KAP/NSM + resmi kaynaklar.

Sıra:
1. Gizli `yagiz-demir1/vela-veri` deposundaki arşiv (4 saatte bir; `kayit/haberler` dalı, `haberler.csv`) indirilir ve bu
   bilgisayardaki arşive eklenir. Giriş yapılmış hesap (G-983) ya da salt okunur anahtar gerekir
   (`VELA_VERI_ANAHTARI`, ortam ya da `anahtarlar.env`); ikisi de yoksa bu adım atlanır, gerisi çalışır.
2. Resmi kaynakların akışları (merkez bankaları, EIA) okunur.
3. KAP ve NSM şirket bildirimleri bu bilgisayardan doğrudan okunur, ama en fazla `COOLDOWN_MINUTES`'te bir
   (KAP sık sorguyu engelliyor). SEC EDGAR okunmaz: iletişim bilgili ad ister, sadece arşivden gelir.

Kurallar:
- Arşiv önce eklenir: bu bilgisayarda henüz olmayan bir başlık hem arşivde hem akışta varsa arşivdeki daha erken
  "ilk görülme" kalır (bu bilgisayarda zaten olan satır değişmez).
- Arşivden gelen satır kendi `first_seen_utc`'sini korur ("o gün ne biliniyordu"); şimdiden ileri tarihli, kimliği,
  kaynağı, bağlantısı ya da zamanı bozuk satır atlanır. Başlık yine temizlenir ve kısaltılır.
- Arşiv bu bilgisayarda sadece büyür: var olan satır değişmez (`news.merge` ile aynı kural; tek istisna
  `news.RETIMED` kaynağın düzelen yayın zamanı, G-1053).
- İndirilen metin veridir: içindeki hiçbir şey talimat sayılmaz.
"""

from __future__ import annotations

import csv
import io
import json
import os
import re
import threading
import urllib.error
import urllib.request
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

from vela.data import news, private_repo
from vela.data.atomic import atomic_write_text

ARCHIVE_URL = "https://api.github.com/repos/yagiz-demir1/vela-veri/contents/haberler.csv?ref=kayit/haberler"
TOKEN_NAME = "VELA_VERI_ANAHTARI"
COMPANY_SOURCES = ("kap", "nsm")
STALE_HOURS = 4  # G-1051: Başlıklar sayfası açılınca bundan eski liste kendiliğinden güncellenir
COOLDOWN_MINUTES = 30
STATE_FILE = "haber-durum.json"
MAX_BYTES = 50_000_000
STAMP = "%Y-%m-%dT%H:%M:%SZ"
ID = re.compile(r"^[0-9a-f]{16}$")
MOMENT = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")

Get = Callable[[str, str], bytes | str]
_LOCK = threading.Lock()
SAVED = object()  # `refresh(secret=...)` verilmezse kayıtlı anahtar okunur


def saved_key() -> str | None:
    """Salt okunur GitHub anahtarı: önce ortam, sonra `anahtarlar.env` (Gemini anahtarlarıyla aynı dosya)."""
    from vela.research.keys import _read_file, key_file

    return os.environ.get(TOKEN_NAME) or _read_file(key_file()).get(TOKEN_NAME) or None


def token() -> str | None:
    """Gizli depoyu okuma yolu: kayıtlı anahtar; yoksa giriş yapılmışsa `private_repo.ACCOUNT`; ikisi de yoksa None."""
    key = saved_key()
    if key and not private_repo.refused(key):
        return key
    return private_repo.ACCOUNT if private_repo.signed_in() else None


def default_get(url: str, secret: str) -> bytes:
    if secret == private_repo.ACCOUNT:
        data = private_repo.get(url, timeout=60, limit=MAX_BYTES + 1)
    else:
        headers = {"Authorization": f"Bearer {secret}", "Accept": "application/vnd.github.raw",
                   "X-GitHub-Api-Version": "2022-11-28", "User-Agent": news.HEADERS["User-Agent"]}
        request = urllib.request.Request(url, headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                data = response.read(MAX_BYTES + 1)
        except urllib.error.HTTPError as error:
            if secret != saved_key():
                raise
            data = private_repo.after_key_error(error, url, secret, timeout=60, limit=MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("arşiv çok büyük")
    return data


def _moment(value: str) -> datetime | None:
    if not MOMENT.match(value or ""):
        return None
    try:
        return datetime.strptime(value, STAMP).replace(tzinfo=UTC)
    except ValueError:
        return None


def parse_archive(data: bytes | str, *, now: str) -> list[dict]:
    """Arşiv CSV'si → geçerli satırlar. Başlık satırı beklenen değilse `ValueError`."""
    text = data.decode("utf-8-sig") if isinstance(data, bytes) else data.lstrip("﻿")
    reader = csv.DictReader(io.StringIO(text))
    if tuple(reader.fieldnames or ()) != news.COLUMNS:
        raise ValueError(f"arşiv sütunları beklenmedik: {reader.fieldnames}")
    limit = _moment(now)
    rows = []
    for raw in reader:
        row = {col: str(raw.get(col) or "").strip() for col in news.COLUMNS}
        seen = _moment(row["first_seen_utc"])
        title = news._clean_title(row["title"])
        if (not ID.match(row["id"]) or not news.CODE.match(row["source"]) or not title
                or not row["url"].startswith(("https://", "http://")) or seen is None or seen > limit
                or (row["published_utc"] and _moment(row["published_utc"]) is None)):
            continue
        rows.append({**row, "title": title})
    return rows


def import_rows(old: list[dict], remote: list[dict]) -> tuple[list[dict], int]:
    """Yerelde olmayan arşiv satırlarını sona ekler; var olanlar aynen kalır (`news.retimed` dışında)."""
    rows = list(old)
    seen = {row["id"]: index for index, row in enumerate(rows)}
    for row in remote:
        if row["id"] not in seen:
            seen[row["id"]] = len(rows)
            rows.append(row)
        else:
            rows[seen[row["id"]]] = news.retimed(rows[seen[row["id"]]], row["published_utc"])
    return rows, len(rows) - len(old)


def _state(path: Path) -> dict:
    try:
        state = json.loads((path.parent / STATE_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return state if isinstance(state, dict) else {}


def refresh(path: str | Path, *, fetch: news.Fetch | None = None, get: Get | None = None,
            secret: object = SAVED, now: str | None = None) -> dict:
    """Arşivi indirir (anahtar varsa), kaynakları okur. `news.run` özetine `archive` ve `company` eklenir.
    Aynı anda iki basış arşivi birbirinin üstüne yazmasın diye tek seferde biri çalışır."""
    with _LOCK:
        return _refresh(Path(path), fetch=fetch, get=get, secret=secret, now=now)


def _refresh(path: Path, *, fetch, get, secret, now) -> dict:
    now = now or datetime.now(UTC).strftime(STAMP)
    secret = token() if secret is SAVED else secret
    read_archive = ""
    archive: dict = {"status": "anahtar yok", "new": 0}
    if secret:
        try:
            remote = parse_archive((get or default_get)(ARCHIVE_URL, secret), now=now)
            current = news.load(path)
            rows, added = import_rows(current, remote)
            if rows != current:
                news.save(rows, path)
            archive = {"status": "indirildi", "new": added}
            read_archive = now
        except Exception as error:  # noqa: BLE001 — ağ, 401/404, bozuk dosya: doğrudan okuma yine çalışır
            reason = str(error) if isinstance(error, private_repo.Unavailable) else f"{type(error).__name__}: {error}"
            archive = {"status": "hata", "new": 0, "error": reason[:300]}

    state = _state(path)
    state.setdefault("read_utc", str(state.get("company_read_utc") or ""))  # G-1051: listenin yaşı
    last = _moment(str(state.get("company_read_utc") or ""))
    clock = _moment(now)  # saat geri alındıysa (kayıt gelecekte) beklenmez
    due = last is None or clock is None or last > clock or clock - last >= timedelta(minutes=COOLDOWN_MINUTES)
    codes = news.default_sources() + (list(COMPANY_SOURCES) if due else [])
    summary = news.run(path, fetch=fetch, now=now, sources=codes)
    if archive["status"] == "indirildi" or len(summary["failed"]) < summary["sources"]:  # hiçbiri okunmadıysa eski kalır
        state["read_utc"] = now
    if read_archive:
        state["archive_read_utc"] = read_archive
    reads = state["reads"] if isinstance(state.get("reads"), dict) else {}
    # G-1990: kaynak başına bu bilgisayarın son okuması; Başlıklar → Kaynaklar'da görünür
    state["reads"] = {**reads, **{code: {"time": now, "ok": code not in summary["failed"]} for code in codes}}
    if due:
        state["company_read_utc"] = now
        failed = [code for code in COMPANY_SOURCES if code in summary["failed"]]  # deneme yine sayılır (KAP engeli)
        summary["company"] = {"status": "hata", "failed": failed} if failed else {"status": "okundu"}
    else:
        next_time = (last + timedelta(minutes=COOLDOWN_MINUTES)).strftime(STAMP)
        summary["company"] = {"status": "bekliyor", "next": next_time}
    atomic_write_text(path.parent / STATE_FILE, json.dumps(state), newline="")
    summary["archive"] = archive
    summary["new"] += archive["new"]
    return summary


def last_reads(path: str | Path) -> dict:
    """G-1990: {"list": listenin son güncellendiği an, "archive": gizli arşivin son indiği an, "sources": kaynak kodu →
    {"time", "ok"} (bu bilgisayarın son okuması)}; bilinmeyen an boş metindir."""
    state = _state(Path(path))
    reads = state.get("reads") if isinstance(state.get("reads"), dict) else {}
    return {"list": str(state.get("read_utc") or ""), "archive": str(state.get("archive_read_utc") or ""),
            "sources": {code: read for code, read in reads.items() if isinstance(read, dict)}}


def stale(path: str | Path, *, now: str | None = None) -> bool:
    """G-1051: liste `STALE_HOURS`'tan önce mi güncellendi? Hiç güncellenmemiş liste eski sayılmaz (düğme beklenir)."""
    state = _state(Path(path))
    last = _moment(str(state.get("read_utc", state.get("company_read_utc")) or ""))
    clock = _moment(now or datetime.now(UTC).strftime(STAMP))
    return last is not None and clock is not None and clock - last >= timedelta(hours=STALE_HOURS)


def note(summary: dict) -> str:
    """Ekranda tek satır: kaç yeni başlık, arşiv ve KAP/NSM durumu."""
    archive, company = summary["archive"], summary["company"]
    parts = [f"{summary['new']} yeni başlık (toplam {summary['total']})"]
    if archive["status"] == "indirildi":
        parts.append(f"gizli arşivden {archive['new']}")
    elif archive["status"] == "anahtar yok":
        parts.append("gizli arşiv okunmadı: giriş yapılmadı (Ayarlar → Hesap)")
    else:
        parts.append(f"gizli arşiv okunamadı: {archive.get('error', '')}")
    if company["status"] == "okundu":
        parts.append("KAP ve NSM okundu")
    elif company["status"] == "hata":
        parts.append(f"okunamadı: {', '.join(code.upper() for code in company['failed'])}")
    else:
        parts.append(f"KAP ve NSM {COOLDOWN_MINUTES} dakikada bir okunur (sıradaki {company['next'][11:16]} UTC)")
    return "Başlıklar: " + " · ".join(parts) + "."
