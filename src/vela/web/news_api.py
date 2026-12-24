"""Haberler → Başlıklar (11.12, Yağız: "yapılmış ama arayüzde olmayanlar").

Başlık arşivi bu bilgisayarda: `veri/nedensellik/haberler.csv` (`VELA_NEDENSELLIK_DIR`; nedensellik ekranındaki
"Başlıkları güncelle" ile aynı dosya, biçimi `vela.data.news`). Kaynaklar: merkez bankaları ve resmi kurumlar
(RSS), şirket bildirimleri (KAP, SEC EDGAR, FCA NSM). Sadece başlık, bağlantı ve zaman vardır; metin saklanmaz.

- `GET /api/news?symbol=&kind=&source=&q=&limit=`: en yeni üstte. `symbol` sadece o şirketin bildirimleri (başlığın
  ilk kelimesi şirket kodu: KAP "THYAO …", SEC "AAPL 8-K: …", NSM "AZN.L …"). `q` başlıkta arar (Türkçe harf ve
  büyük/küçük harf farkı yok). `total` süzgeçten geçen satır sayısı (limit'ten önce).
  `archive_key` (G-914): gizli arşive erişim (giriş ya da kayıtlı anahtar) var mı; yoksa saatlik gizli arşiv listeye eklenmez, sayfa bunu yazar.
  `stale` (G-1051): liste 4 saatten önce güncellenmiş; sayfa açılınca kendiliğinden güncellenir.
- `POST /api/news/refresh`: gizli arşiv (anahtar varsa) + resmi akışlar + KAP/NSM (30 dakikada bir), `news_sync`.

Haberler → Haber arşivi (G-784, Yağız 18.12: "haber kısmına arşiv ekleyelim ve kodu olan haberlerin içi açılmasın
şimdilik ama tarih sıralamayla orda dursun"): veri paketindeki sınıflanmış haber olay arşivi (`headline_archive`,
gizli depoda 4 saatte bir büyür, `pack_sync` indirir).

- `GET /api/news/archive?q=&type=&region=&source=&important=&since=&until=&limit=&offset=`: en yeni üstte (yayın zamanı,
  yoksa görülme zamanı). Her başlık kendi satırıdır: aynı olayın (`event`) başlıkları gruplanmaz, özet gönderilmez
  (satırın "içi" açılmaz). `missing`: arşiv yoksa nedeni (`pack_sync.why_missing`).
  `status` (G-803): içerik listesindeki tarama durumu (G-802, `scan_health.status`): `feeds` sorunlu kaynaklar, `gaps`
  kaydın eksik olduğu dönemler; anahtar yoksa ya da bozuksa ikisi de boş liste (tanınmayan alan geçmez).
  G-826: her satırda `orgs` (olayı yazan farklı kuruluş sayısı, G-819; olay kimliği yoksa ya da sütundan önce
  yazılmış dosyada 0). `wide=1` sadece olayı en az `wide_orgs` (`headline_log.IMPORTANT_ORGS`) kuruluşun yazdığı
  başlıkları döner; `important=1` ile birlikte ikisini de sağlayanları. Modelin "önemli" süzgeci ayrı kalır.
- `POST /api/news/archive/refresh`: veri paketini hemen eşitler (sadece değişen dosyalar iner). `auto=1` (G-1051,
  sayfa açılınca): arşiv 4 saatten eskiyse sadece haber dosyaları eşitlenir.
- `GET /api/news/archive/marks?symbol=` (Yağız 18.12, grafikte önemli olay işaretleri, varsayılan kapalı): gün başına
  önemli başlıklar; sembolün piyasasına göre başka ülkenin iç haberi atılır (`symbol_regions`). Aynı olay tek satır.
- `GET /api/news/archive/summary?period=day|week` (Yağız 18.12): önemli başlık sayıları, dönem × olay türü.
"""

from __future__ import annotations

import threading
from datetime import UTC, datetime, timedelta
from functools import partial
from pathlib import Path
from typing import Callable

import pandas as pd
from fastapi import FastAPI, Query, Request

from vela.causal import events, headline_archive, headline_log, prefilter, workspace
from vela.data import news, news_sync, pack_sync

MAX_LIMIT = 2000
_FOLD = str.maketrans("çğıöşüâîûÇĞIİÖŞÜ", "cgiosuaiucgiiosu")


def headlines_path() -> Path:
    return workspace.folder() / "haberler.csv"


def fold(text: str) -> str:
    return str(text or "").translate(_FOLD).lower()


def matches_symbol(source: str, title: str, symbol: str) -> bool:
    """Başlık bu sembolün şirket bildirimi mi? Sadece şirket kaynakları; ilk kelime sembolün kendisi. KAP ".IS" eki
    olmadan ve sadece BIST için yazar; öteki kaynaklarda ek atılmaz (G-1381: MRK.DE'ye ABD'deki MRK çıkıyordu)."""
    return news.kind_of(source) == "sirket" and bool(symbol) and news.company_of(source, title) == symbol.upper()


ARCHIVE_LIMIT = 500
NOT_SIGNED_IN = "giriş yapılmadı (Ayarlar → Hesap)."
OTHER_TITLE = "Diğer (listede yok)"
UNLABELLED = "sinifsiz"  # türü boş satır (model etiketlemedi ya da sınıflama bekliyor): süzgeçte seçilebilsin diye kod
UNLABELLED_TITLE = "Sınıflanmadı"
FILTERED = "elendi"  # G-1052: ön filtrenin elediği (modele gitmeyen) satır
FILTERED_TITLE = "Elendi (spor, magazin vb.)"
PENDING = "bekliyor"  # G-1052: henüz sınıflanmamış satır
PENDING_TITLE = "Bekliyor (henüz sınıflanmadı)"
AUTO_AGE = timedelta(hours=4)  # G-1051: tarama 4 saatte bir; bundan eski arşiv sayfa açılınca eşitlenir
AUTO_RETRY = timedelta(minutes=30)
_AUTO_TRIED: dict[str, datetime] = {}  # klasör → son kendiliğinden deneme
UNSURE_TITLE = "Belirsiz (iki cevap uyuşmadı)"  # G-818: nadir türde modelin iki cevabı farklı çıkan satır
_ARCHIVE_MEMO: dict[str, tuple[str, pd.DataFrame]] = {}  # klasör → (içerik listesinin özetleri, tablo)
_ARCHIVE_LOCK = threading.Lock()


def type_titles() -> dict[str, str]:
    titles = {row["type"]: row["title"] for row in events.news_catalog()}
    return {**titles, events.OTHER: OTHER_TITLE, events.UNSURE: UNSURE_TITLE, UNLABELLED: UNLABELLED_TITLE,
            FILTERED: FILTERED_TITLE, PENDING: PENDING_TITLE}


def archive_table(folder: Path) -> pd.DataFrame | None:
    """Arşivin bütün satırları, en yeni üstte ve `time`, `folded` sütunlarıyla; arşiv yoksa None. İçerik listesi
    değişmedikçe dosyalar yeniden okunmaz."""
    files = headline_archive.read_manifest(folder)["files"]
    if not files:
        return None
    stamp = "|".join(f"{name}:{entry.get('sha256')}" for name, entry in sorted(files.items()))
    with _ARCHIVE_LOCK:
        memo = _ARCHIVE_MEMO.get(str(folder))
        if memo and memo[0] == stamp:
            return memo[1]
        frame = headline_archive.read(folder)
        empty = frame["type"] == ""
        kinds = frame["type"].mask(empty, UNLABELLED)
        kinds = kinds.mask(empty & (frame["model"] == prefilter.MARK), FILTERED)
        frame = frame.assign(type=kinds.mask(empty & (frame["prompt_version"] == headline_log.WAITING), PENDING))
        told = [news.published({"source": source, "published_utc": at}) or seen for source, at, seen in
                zip(frame["source"], frame["published_utc"], frame["seen_utc"], strict=True)]  # G-1386
        frame = frame.assign(time=told)
        frame = frame.assign(folded=[fold(title) for title in frame["title"]],
                             orgs_n=pd.to_numeric(frame[headline_archive.BREADTH], errors="coerce").fillna(0).astype(int))
        frame = frame.sort_values(["time", "seen_utc"], ascending=False, kind="stable").reset_index(drop=True)
        _ARCHIVE_MEMO[str(folder)] = (stamp, frame)
        return frame


MARK_ITEMS = 12  # işaretin kutusunda en çok olay
SUMMARY_TYPES = 6  # özet grafikte ayrı renkli en çok tür; kalanı "Diğer türler"
OTHER_TYPES = "_diger_turler"
HOME_REGIONS = ("tr", "abd", "avrupa", "asya")  # bir piyasanın "iç" bölgesi olabilenler


def symbol_regions(symbol: str) -> set[str] | None:
    """Sembolün grafiğinde gösterilecek bölgeler: kendi piyasasının bölgesi + ülke dışı bölgeler (dünya geneli, Orta
    Doğu, Rusya–Ukrayna, diğer); başka piyasanın iç haberi atılır. Emtia, döviz, kripto ya da bilinmeyen sembol: None
    (bütün bölgeler)."""
    from vela.data.symbols import get_symbol

    try:
        info = get_symbol(symbol)
    except (KeyError, ValueError):
        return None
    zone = str(info.get("timezone") or "")
    if info.get("asset_class") not in ("hisse", "endeks", "tahvil") or not zone:
        return None
    home = ("tr" if zone == "Europe/Istanbul" else "abd" if zone.startswith("America/")
            else "avrupa" if zone.startswith("Europe/") else "asya" if zone.startswith("Asia/") else None)
    if home is None:
        return None
    return set(headline_log.REGIONS) - (set(HOME_REGIONS) - {home})


def archive_marks(folder: Path, symbol: str) -> dict:
    frame = archive_table(folder)
    if frame is None:
        return {"days": [], "missing": pack_sync.why_missing()}
    part = frame[(frame["important"] == "1") & (frame["date"] != "")]
    regions = symbol_regions(symbol) if symbol else None
    if regions is not None:
        part = part[part["region"].isin(regions)]
    types, days = type_titles(), []
    for date, day in part.groupby("date", sort=True):
        keys = day["event"].where(day["event"] != "", day["folded"])  # olay kimliği yoksa başlığın kendisi
        unique = day[~keys.duplicated()]
        items = [{"title": raw.title, "url": _safe_url(raw.url), "source": raw.source,
                  "type_title": types.get(raw.type, raw.type),
                  "region_title": headline_log.REGIONS.get(raw.region, raw.region)}
                 for raw in unique.head(MARK_ITEMS).itertuples(index=False)]
        days.append({"date": date, "count": int(len(day)), "events": int(len(unique)), "items": items})
    return {"days": days, "missing": None}


def archive_summary(folder: Path, period: str = "day") -> dict:
    frame = archive_table(folder)
    empty = {"periods": [], "series": [], "totals": [], "period": period}
    if frame is None:
        return {**empty, "missing": pack_sync.why_missing()}
    part = frame[(frame["important"] == "1") & (frame["date"] != "")]
    days = pd.to_datetime(part["date"], errors="coerce")
    part, days = part[days.notna().to_numpy()], days[days.notna()]
    if part.empty:
        return {**empty, "missing": None}
    keys = (days - pd.to_timedelta(days.dt.weekday, unit="D")) if period == "week" else days
    keys = keys.dt.strftime("%Y-%m-%d").to_numpy()
    table = pd.crosstab(keys, part["type"].to_numpy())
    order = table.sum().sort_values(ascending=False, kind="stable")
    order = order.reindex(sorted(order.index, key=lambda code: (-order[code], code)))
    types = type_titles()
    series = [{"code": code, "title": types.get(code, code), "counts": table[code].astype(int).tolist()}
              for code in order.index[:SUMMARY_TYPES]]
    rest = order.index[SUMMARY_TYPES:]
    if len(rest):
        series.append({"code": OTHER_TYPES, "title": "Diğer türler",
                       "counts": table[list(rest)].sum(axis=1).astype(int).tolist()})
    return {"periods": table.index.tolist(), "series": series, "totals": table.sum(axis=1).astype(int).tolist(),
            "period": period, "missing": None}


def auto_archive_refresh(folder: Path) -> dict:
    """G-1051: inmiş arşiv `AUTO_AGE`'den eskiyse sadece haber dosyaları eşitlenir (`pack_sync.sync_only`). Hiç inmemiş
    arşiv paketin ilk indirmesini bekler; hata sayfaya yazılmaz (düğme yazar). Döner: {"error", "updated"}."""
    before = headline_archive.read_manifest(folder)
    now = datetime.now(UTC)
    try:
        stamp = datetime.fromisoformat(str(before.get("updated") or "").replace("Z", "+00:00"))
    except ValueError:
        stamp = None
    tried = _AUTO_TRIED.get(str(folder))
    if (not before["files"] or not news_sync.token() or (stamp and now - stamp < AUTO_AGE)
            or (tried and now - tried < AUTO_RETRY)):
        return {"error": "", "updated": False}
    _AUTO_TRIED[str(folder)] = now
    result = pack_sync.sync_only(headline_archive.MANIFEST, folder)
    return {"error": "", "updated": result["downloaded"] > 0}


def _counts(column: pd.Series, titles: dict[str, str]) -> list[dict]:
    counts = column.value_counts()
    return [{"code": code, "title": titles.get(code, code), "n": int(n)} for code, n in counts.items()]


def _safe_url(url: str) -> str:
    """Sadece http(s) bağlantısı geçer: akıştan gelen `javascript:` gibi adres sayfada çalışmasın."""
    return url if str(url).lower().startswith(("http://", "https://")) else ""


def _archive_row(raw, types: dict[str, str]) -> dict:
    return {"time": raw.time, "date": raw.date, "type": raw.type, "type_title": types.get(raw.type, raw.type),
            "region": raw.region, "region_title": headline_log.REGIONS.get(raw.region, raw.region),
            "source": raw.source, "title": raw.title, "url": _safe_url(raw.url), "important": raw.important == "1",
            "orgs": int(raw.orgs_n)}


FEED_FIELDS = ("code", "title", "status", "since", "days", "error", "detail")  # `scan_health.problems`
GAP_FIELDS = ("start_utc", "end_utc", "kind", "note")  # `scan_health.GAP_COLUMNS`


def _records(value, fields: tuple[str, ...]) -> list[dict]:
    """Listedeki sözlüklerin sadece bilinen alanları (`days` tam sayı, diğerleri metin); başka biçim atlanır."""
    if not isinstance(value, list):
        return []
    out = []
    for item in value:
        if isinstance(item, dict):
            row = {field: str(item.get(field) or "") for field in fields}
            if "days" in row:
                row["days"] = int(item["days"]) if isinstance(item.get("days"), int) else 0
            out.append(row)
    return out


def scan_status(folder: Path) -> dict:
    """Arşivin içerik listesindeki tarama durumu (G-802): {"feeds": sorunlu kaynaklar, "gaps": boşluklar}."""
    status = headline_archive.read_manifest(folder).get("status")
    status = status if isinstance(status, dict) else {}
    return {"feeds": _records(status.get("feeds"), FEED_FIELDS), "gaps": _records(status.get("gaps"), GAP_FIELDS)}


def archive_list(folder: Path, *, q: str = "", kind: str = "", region: str = "", source: str = "",
                 important: bool = False, wide: bool = False, since: str = "", until: str = "",
                 limit: int = ARCHIVE_LIMIT, offset: int = 0) -> dict:
    frame = archive_table(folder)
    if frame is None:
        return {"rows": [], "total": 0, "types": [], "regions": [], "sources": [], "first": None, "last": None,
                "wide_orgs": headline_log.IMPORTANT_ORGS, "status": scan_status(folder), "missing": pack_sync.why_missing()}
    types = type_titles()
    part = frame
    if kind:
        part = part[part["type"] == kind]
    if region:
        part = part[part["region"] == region]
    if source:
        part = part[part["source"] == source]
    if important:
        part = part[part["important"] == "1"]
    if wide:
        part = part[part["orgs_n"] >= headline_log.IMPORTANT_ORGS]
    if since:  # G-1385: "T" taşıyan sınır andır (ekrandaki saat dilimine göre günün başı); yoksa UTC günü
        part = part[part["time" if "T" in since else "date"] >= since]
    if until:  # an verilirse o an girmez (ertesi günün başı)
        part = part[part["time"] < until] if "T" in until else part[part["date"] <= until]
    needle = fold(q).strip()
    if needle:
        part = part[part["folded"].str.contains(needle, regex=False)]
    dates = frame["date"][frame["date"] != ""]
    return {"rows": [_archive_row(raw, types) for raw in part.iloc[offset:offset + limit].itertuples(index=False)],
            "total": int(len(part)), "types": _counts(frame["type"], types),
            "regions": _counts(frame["region"][frame["region"] != ""], headline_log.REGIONS),
            "sources": sorted(frame["source"].unique().tolist()),
            "first": dates.min() if len(dates) else None, "last": dates.max() if len(dates) else None,
            "wide_orgs": headline_log.IMPORTANT_ORGS, "status": scan_status(folder), "missing": None}


def _row(raw: dict) -> dict:
    code = raw.get("source", "")
    known = news.SOURCES.get(code)
    return {"id": raw.get("id", ""), "source": code, "source_title": known.title if known else code,
            "kind": news.kind_of(code), "title": raw.get("title", ""), "url": raw.get("url", ""),
            "time": news.published(raw) or raw.get("first_seen_utc") or "",
            "time_is_first_seen": not news.published(raw)}  # G-1244: kaynak saat vermedi, ilk okuma anı


def register_news_routes(app: FastAPI, *, check_own_page: Callable[[Request], None],
                         news_fetch=None, news_refresh: Callable[[Path], dict] | None = None) -> None:
    @app.get("/api/news")
    def news_list(symbol: str = "", kind: str = "", source: str = "", q: str = "",
                  limit: int = Query(300, ge=1, le=MAX_LIMIT)) -> dict:
        rows = [_row(raw) for raw in news.load(headlines_path())]
        if kind:
            rows = [row for row in rows if row["kind"] == kind]
        if source:
            rows = [row for row in rows if row["source"] == source]
        if symbol:
            rows = [row for row in rows if matches_symbol(row["source"], row["title"], symbol)]
        needle = fold(q).strip()
        if needle:
            rows = [row for row in rows if needle in fold(row["title"])]
        rows.sort(key=lambda row: row["time"], reverse=True)
        return {"rows": rows[:limit], "total": len(rows), "kinds": news.KINDS,
                "sources": [{"code": code, "title": item.title, "kind": item.kind}
                            for code, item in news.SOURCES.items()],
                "archive_key": bool(news_sync.token()), "stale": news_sync.stale(headlines_path())}

    @app.post("/api/news/refresh")
    def news_refresh_route(request: Request) -> dict:
        check_own_page(request)
        try:
            summary = (news_refresh or partial(news_sync.refresh, fetch=news_fetch))(headlines_path())
        except OSError as error:
            return {"note": "", "warning": f"Başlıklar güncellenemedi: {error}"}
        failed = {code: reason for code, reason in summary["failed"].items() if code not in news_sync.COMPANY_SOURCES}
        warning = ("Okunamayan başlık kaynakları: " + "; ".join(f"{code} ({reason})" for code, reason in failed.items())
                   if failed else None)
        return {"note": news_sync.note(summary), "warning": warning}

    @app.get("/api/news/archive")
    def news_archive(q: str = "", type: str = "", region: str = "", source: str = "",  # noqa: A002
                     important: bool = False, wide: bool = False, since: str = "", until: str = "",
                     limit: int = Query(ARCHIVE_LIMIT, ge=1, le=MAX_LIMIT), offset: int = Query(0, ge=0)) -> dict:
        return archive_list(pack_sync.default_dir(), q=q, kind=type, region=region, source=source,
                            important=important, wide=wide, since=since, until=until, limit=limit, offset=offset)

    @app.post("/api/news/archive/refresh")
    def news_archive_refresh(request: Request, auto: bool = False) -> dict:
        check_own_page(request)
        if auto:
            return auto_archive_refresh(pack_sync.default_dir())
        state = pack_sync.sync(force=True)
        error = state.get("error") or ""
        return {"error": NOT_SIGNED_IN if error and not news_sync.token() else error}

    @app.get("/api/news/archive/marks")
    def news_archive_marks(symbol: str = "") -> dict:
        return archive_marks(pack_sync.default_dir(), symbol)

    @app.get("/api/news/archive/summary")
    def news_archive_summary(period: str = Query("day", pattern="^(day|week)$")) -> dict:
        return archive_summary(pack_sync.default_dir(), period)
