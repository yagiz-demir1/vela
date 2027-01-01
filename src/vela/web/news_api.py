"""Haberler → Başlıklar (11.12, Yağız: "yapılmış ama arayüzde olmayanlar").

Başlık arşivi bu bilgisayarda: `veri/nedensellik/haberler.csv` (`VELA_NEDENSELLIK_DIR`; biçimi
`vela.data.news`). Kaynaklar: merkez bankaları ve resmi kurumlar
(RSS), şirket bildirimleri (KAP, SEC EDGAR, FCA NSM). Sadece başlık, bağlantı ve zaman vardır; metin saklanmaz.

- `GET /api/news?symbol=&kind=&source=&q=&zone=&limit=&offset=`: en yeni üstte. `symbol` sadece o şirketin bildirimleri (başlığın
  ilk kelimesi şirket kodu: KAP "THYAO …", SEC "AAPL 8-K: …", NSM "AZN.L …"). `q` başlıkta arar (Türkçe harf ve
  büyük/küçük harf farkı yok). `total` süzgeçten geçen satır sayısı (limit'ten önce).
  `archive_key` (G-914): gizli arşive erişim (giriş ya da kayıtlı anahtar) var mı; yoksa saatlik gizli arşiv listeye eklenmez, sayfa bunu yazar.
  G-1991: `kind_counts` ve `source_counts` (seçeneklerin sayısı) öteki süzgeçlere uyar; `days` gönderilen satırların günlerinde
  süzgeçten geçen bütün başlıkların sayısı (`zone` saat diliminde), `updated` listenin son güncellendiği an.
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
  G-1900: `types`, `regions`, `sources` seçeneklerinin sayısı öteki süzgeçlere uyar; `zone` (IANA adı) verilirse
  `days` günleri o saat dilimindedir; `updated` arşivin son yazıldığı an.
- `GET /api/news/archive/summary?period=day|week&important=1&…`: başlık sayıları, dönem × olay türü (18.12). G-1900:
  listenin süzgeçlerini alır (tarih dışında); parametresiz çağrı eskisi gibi yalnız önemli başlıkları sayar.
"""

from __future__ import annotations

import threading
from collections import Counter
from datetime import UTC, datetime, timedelta
from functools import partial
from pathlib import Path
from typing import Callable
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import pandas as pd
from fastapi import FastAPI, Query, Request

from vela.causal import common, events, headline_archive, headline_log, prefilter
from vela.data import news, news_sync, pack_sync

MAX_LIMIT = 2000
_FOLD = str.maketrans("çğıöşüâîûÇĞIİÖŞÜ", "cgiosuaiucgiiosu")


def headlines_path() -> Path:
    return common.folder() / "haberler.csv"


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


DAY_AXIS = 90  # günlük çizimin en çok gün sayısı (G-1983); haftalık çizim bütün arşivdir
SUMMARY_TYPES = 6  # özet grafikte ayrı renkli en çok tür; kalanı "Diğer türler"
OTHER_TYPES = "_diger_turler"


def _shown_days(frame: pd.DataFrame, zone: str) -> pd.Series:
    """Satırların günü: `zone` (ekrandaki saat dilimi) verilirse `time`'ın o dilimdeki günü, yoksa arşivin UTC günü."""
    if not zone:
        return frame["date"]
    try:
        local = pd.to_datetime(frame["time"], errors="coerce", utc=True).dt.tz_convert(ZoneInfo(zone))
    except (ZoneInfoNotFoundError, ValueError, OSError):  # tanınmayan ad: UTC günü
        return frame["date"]
    return local.dt.strftime("%Y-%m-%d").fillna("")


def _gap_days(folder: Path, zone: str, first: str) -> pd.DatetimeIndex:
    """Kaydın eksik olduğu dönemlerin günleri (G-802), arşivin ilk gününden sonrası; süren boşluk bugüne kadardır."""
    found = pd.DatetimeIndex([])
    for gap in scan_status(folder)["gaps"]:
        ends = pd.DataFrame({"time": [gap.get("start_utc") or "", gap.get("end_utc") or pd.Timestamp.now("UTC").isoformat()]})
        start, end = _shown_days(ends.assign(date=ends["time"].str[:10]), zone)
        start, end = pd.to_datetime([max(start, first) if start else "", end], errors="coerce")
        if pd.notna(start) and pd.notna(end):
            found = found.union(pd.date_range(start, end))
    return found


def archive_summary(folder: Path, period: str = "day", *, kind: str = "", region: str = "", source: str = "",
                    important: bool = True, wide: bool = False, q: str = "", zone: str = "") -> dict:
    """Dönem × olay türü sayıları. Ayrı renkli türler süzgeçten bağımsız sabittir (arşivin en çok görülen önemli türleri);
    `colored` onların sayısı. `kind` onların dışındaysa kendi serisi olur, satır elemez (sayfa seçili türü kendi çizer). Dönemler de öteki
    süzgeçlerle azalmaz: çizimin ekseni yerinde kalır; kaydın eksik olduğu günler başlıksız da olsa eksendedir. Günlük çizim
    arşivin son `DAY_AXIS` günüdür."""
    frame = archive_table(folder)
    empty = {"periods": [], "series": [], "totals": [], "colored": 0, "period": period}
    if frame is None:
        return {**empty, "missing": pack_sync.why_missing()}
    marked = frame["important"] == "1"
    shown = _shown_days(frame, zone)
    base = (marked if important else pd.Series(True, index=frame.index)) & (shown != "")
    days = pd.to_datetime(shown[base], errors="coerce").dropna()
    if days.empty:
        return {**empty, "missing": None}
    if period == "day":
        days = days[days > days.max() - pd.Timedelta(days=DAY_AXIS)]
    part = frame.loc[days.index]

    def period_of(moments: pd.Series) -> pd.Series:
        starts = (moments - pd.to_timedelta(moments.dt.weekday, unit="D")) if period == "week" else moments
        return starts.dt.strftime("%Y-%m-%d")

    keys = period_of(days)
    missed = _gap_days(folder, zone, days.min().strftime("%Y-%m-%d"))
    periods = sorted({*keys, *(period_of(missed.to_series()) if len(missed) else [])})
    seen = frame["type"][marked & (frame["date"] != "")].value_counts()
    top = sorted(seen.index, key=lambda code: (-seen[code], code))[:SUMMARY_TYPES]
    named = top + ([kind] if kind and kind not in top else [])
    keep = _all(_masks(part, q=q, region=region, source=source, wide=wide), part)
    table = pd.crosstab(keys[keep], part["type"][keep]).reindex(index=periods, fill_value=0)
    types = type_titles()

    def series_of(code: str, title: str, counts: pd.Series) -> dict:
        return {"code": code, "title": title, "counts": counts.astype(int).tolist()}

    zero = pd.Series(0, index=periods)
    series = [series_of(code, types.get(code, code), table[code] if code in table else zero) for code in named]
    rest = [code for code in table.columns if code not in named]
    if rest:
        series.append(series_of(OTHER_TYPES, "Diğer türler", table[rest].sum(axis=1)))
    return {"periods": periods, "series": series, "totals": table.sum(axis=1).astype(int).tolist(),
            "colored": len(top), "period": period, "missing": None}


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


def _archive_row(raw, types: dict[str, str]) -> dict:
    return {"time": raw.time, "date": raw.date, "type": raw.type, "type_title": types.get(raw.type, raw.type),
            "region": raw.region, "region_title": headline_log.REGIONS.get(raw.region, raw.region),
            "source": raw.source, "title": raw.title, "url": news.safe_url(raw.url), "important": raw.important == "1",
            "orgs": int(raw.orgs_n), "day_only": raw.model == headline_archive.PAST}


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


def _masks(frame: pd.DataFrame, *, q: str = "", kind: str = "", region: str = "", source: str = "",
           important: bool = False, wide: bool = False, since: str = "", until: str = "") -> dict[str, pd.Series]:
    """Seçili süzgeçlerin her biri için satır maskesi (seçilmeyen süzgeç sözlükte yoktur)."""
    masks = {}
    for name, value in (("type", kind), ("region", region), ("source", source)):
        if value:
            masks[name] = frame[name] == value
    if important:
        masks["important"] = frame["important"] == "1"
    if wide:
        masks["wide"] = frame["orgs_n"] >= headline_log.IMPORTANT_ORGS
    if since:  # G-1385: "T" taşıyan sınır andır (ekrandaki saat dilimine göre günün başı); yoksa UTC günü
        masks["since"] = frame["time" if "T" in since else "date"] >= since
    if until:  # an verilirse o an girmez (ertesi günün başı)
        masks["until"] = frame["time"] < until if "T" in until else frame["date"] <= until
    needle = fold(q).strip()
    if needle:
        masks["q"] = frame["folded"].str.contains(needle, regex=False)
    return masks


def _all(masks: dict[str, pd.Series], frame: pd.DataFrame, skip: str = "") -> pd.Series:
    """Bütün süzgeçlerden geçen satırlar; `skip` hesaba katılmaz (bir süzgecin kendi seçeneklerinin sayısı için)."""
    keep = pd.Series(True, index=frame.index)
    for name, mask in masks.items():
        if name != skip:
            keep &= mask
    return keep


def archive_list(folder: Path, *, limit: int = ARCHIVE_LIMIT, offset: int = 0, zone: str = "", **filters) -> dict:
    """Süzgeçler `_masks`'ın adlarıyla. Tür, bölge ve kaynak seçeneklerinin sayısı öteki süzgeçlere uyar; `days`
    gönderilen satırların günlerinde süzgeçten geçen bütün başlıkların sayısıdır."""
    frame = archive_table(folder)
    manifest = headline_archive.read_manifest(folder)
    common_fields = {"wide_orgs": headline_log.IMPORTANT_ORGS, "status": scan_status(folder),
                     "updated": str(manifest.get("updated") or "")}
    if frame is None:
        return {"rows": [], "total": 0, "types": [], "regions": [], "sources": [], "days": {}, "first": None,
                "last": None, **common_fields, "missing": pack_sync.why_missing()}
    types = type_titles()
    masks = _masks(frame, **filters)
    part = frame[_all(masks, frame)]
    page = part.iloc[offset:offset + limit]
    counts = _shown_days(part, zone).value_counts()
    dates = frame["date"][frame["date"] != ""]

    def options(name: str, titles: dict[str, str]) -> list[dict]:
        column = frame[name][_all(masks, frame, skip=name)]
        return _counts(column[column != ""], titles)

    return {"rows": [_archive_row(raw, types) for raw in page.itertuples(index=False)],
            "total": int(len(part)), "types": options("type", types),
            "regions": options("region", headline_log.REGIONS), "sources": options("source", {}),
            "days": {day: int(counts[day]) for day in _shown_days(page, zone).unique()},
            "first": dates.min() if len(dates) else None, "last": dates.max() if len(dates) else None,
            **common_fields, "missing": None}


def _row(raw: dict) -> dict:
    code = raw.get("source", "")
    known = news.SOURCES.get(code)
    return {"id": raw.get("id", ""), "source": code, "source_title": known.title if known else code,
            "kind": news.kind_of(code), "title": raw.get("title", ""), "url": raw.get("url", ""),
            "time": news.published(raw) or raw.get("first_seen_utc") or "",
            "time_is_first_seen": not news.published(raw)}  # G-1244: kaynak saat vermedi, ilk okuma anı


def headline_list(path: Path, *, symbol: str, kind: str, source: str, q: str, zone: str, limit: int, offset: int) -> dict:
    needle = fold(q).strip()
    rows = [row for row in map(_row, news.load(path)) if (not symbol or matches_symbol(row["source"], row["title"], symbol))
            and (not needle or needle in fold(row["title"]))]
    kinds = Counter(row["kind"] for row in rows if not source or row["source"] == source)
    sources = Counter(row["source"] for row in rows if not kind or row["kind"] == kind)
    rows = sorted((row for row in rows if (not kind or row["kind"] == kind) and (not source or row["source"] == source)),
                  key=lambda row: row["time"], reverse=True)
    page = rows[offset:offset + limit]
    days = _shown_days(pd.DataFrame({"time": [row["time"] for row in rows], "date": [row["time"][:10] for row in rows]}), zone)
    counts = days.value_counts()
    return {"rows": page, "total": len(rows),
            "kinds": news.KINDS, "kind_counts": kinds,
            "sources": [{"code": code, "title": item.title, "kind": item.kind} for code, item in news.SOURCES.items()],
            "source_counts": sources,
            "days": {day: int(counts[day]) for day in days.iloc[offset:offset + limit].unique()},
            "updated": news_sync.last_reads(path)["list"],
            "archive_key": bool(news_sync.token()), "stale": news_sync.stale(path)}


def register_news_routes(app: FastAPI, *, check_own_page: Callable[[Request], None],
                         news_fetch=None, news_refresh: Callable[[Path], dict] | None = None) -> None:
    @app.get("/api/news")
    def news_list(symbol: str = "", kind: str = "", source: str = "", q: str = "", zone: str = "",
                  limit: int = Query(300, ge=1, le=MAX_LIMIT), offset: int = Query(0, ge=0)) -> dict:
        return headline_list(headlines_path(), symbol=symbol, kind=kind, source=source, q=q, zone=zone, limit=limit, offset=offset)

    @app.post("/api/news/refresh")
    def news_refresh_route(request: Request) -> dict:
        check_own_page(request)
        try:
            summary = (news_refresh or partial(news_sync.refresh, fetch=news_fetch))(headlines_path())
        except OSError as error:
            return {"note": "", "warning": f"Başlıklar güncellenemedi: {error}"}
        failed = {code: reason for code, reason in summary["failed"].items() if code not in news_sync.COMPANY_SOURCES}
        if summary["archive"]["status"] == "indirildi":
            failed = {}  # o kaynakların başlıkları arşivle geldi; arşivin okuyamadığı Kaynaklar tablosunda yazar
        warning = f"Okunamayan başlık kaynakları: {', '.join(news.SOURCES[code].title for code in failed)}" if failed else None
        return {"note": news_sync.note(summary), "warning": warning}

    @app.get("/api/news/archive")
    def news_archive(q: str = "", type: str = "", region: str = "", source: str = "",  # noqa: A002
                     important: bool = False, wide: bool = False, since: str = "", until: str = "",
                     zone: str = "", limit: int = Query(ARCHIVE_LIMIT, ge=1, le=MAX_LIMIT), offset: int = Query(0, ge=0)) -> dict:
        return archive_list(pack_sync.default_dir(), q=q, kind=type, region=region, source=source,
                            important=important, wide=wide, since=since, until=until, zone=zone,
                            limit=limit, offset=offset)

    @app.post("/api/news/archive/refresh")
    def news_archive_refresh(request: Request, auto: bool = False) -> dict:
        check_own_page(request)
        if auto:
            return auto_archive_refresh(pack_sync.default_dir())
        state = pack_sync.sync(force=True)
        error = state.get("error") or ""
        return {"error": NOT_SIGNED_IN if error and not news_sync.token() else error}

    @app.get("/api/news/archive/summary")
    def news_archive_summary(period: str = Query("day", pattern="^(day|week)$"), q: str = "", type: str = "",  # noqa: A002
                             region: str = "", source: str = "", important: bool = True, wide: bool = False,
                             zone: str = "") -> dict:
        return archive_summary(pack_sync.default_dir(), period, q=q, kind=type, region=region, source=source,
                               important=important, wide=wide, zone=zone)
