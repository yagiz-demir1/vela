"""Tarama sağlığı (G-802, Yağız 18.12: "arşivde ... eklememiz gereken bir şey varsa yapalım").

Haber olay kaydının (`headline_log`) tek taramasının özeti sadece o anı gösterir: bir akışın günlerdir okunamadığı, ara
ara düştüğü ya da hiç yeni başlık vermediği, taramanın günlerce durduğu özetten anlaşılmaz ve veri sessizce eksilir.
Bu modül üç küçük dosyayı kayıt klasöründe (gizli deponun `kayit/haber-olaylari` dalı) tutar:

- `haber-kaynak-sagligi.json`: kaynak başına okuma geçmişi ve durum (`step`). Durumlar, önem sırasıyla:
  - `hata`: son okuma hatalı ve son başarılı okumadan (hiç okunamadıysa ilk denemeden) beri `DOWN_HOURS` saat geçti.
    Tek hatalı okuma gürültüdür (13-15.12: France 24, CNBC ve dört Türk akışı birer kez düştü).
  - `aksak`: son `HISTORY` okumanın en az üçte biri hatalı (en az `FLAKY_READS` okuma). Middle East Eye 13-18.12'de 21
    taramanın 13'ünde okunamadı ama arada okunduğu için hiçbir zaman 24 saat kesintisiz düşmedi.
  - `sessiz`: akış okunuyor ama sınırından (kaynağın `max_quiet_days`'i; basında `PRESS_QUIET_DAYS`) uzun süredir yeni
    başlık yok: adres terk edilmiş ya da yayın durmuş olabilir. Tarihli akışta en yeni başlığın zamanına, tarihsiz
    akışta listenin en son değiştiği taramaya bakılır.
  - `tasma`: dolu akış listesinin en eski başlığı önceki tamamlanan taramadan yeni; liste iki tarama arasında tümüyle
    yenilenmiş, aradaki başlıklar kaçmış olabilir (tarama aralığı o akışa yetmiyor). Ölçülen son okumaların en az
    yarısında (en az `OVERFLOW_READS` ölçüm) görülürse.
  Dosyadaki `drops`: kayıttan bilerek çıkarılan (`headline_log._reclassify`) ve henüz arşive işlenmemiş satır sayısı;
  arşivin küçülme koruması (`headline_archive.Shrunk`) bu kadarına izin verir, arşiv yazılınca sıfırlanır. `sent`
  (G-1656): son yazılan içerik listesinin özeti ve kullanılan izin; o arşiv sürüme yüklenememişse izin geri gelir.
  `rule` (G-1981): dar kayıt kuralının başladığı an ve kalmasına karar verilen satırlar (`headline_rule.settle`).
- `haber-bosluklar.csv`: kaydın eksik olduğu dönemler (`note_gap`). İki tamamlanan tarama arası `GAP_HOURS`'u aşarsa
  satır eklenir. O dönemin başlıkları kayıtta eksiktir (akış listesinden düşenler geri gelmez): olay sayan
  istatistik bu günleri ayırmalı ya da işaretlemelidir. 15-18.12.2026 kesintisi (`KNOWN_GAPS`) dosyaya elle yazılır.
- `haber-tarama-gunlugu.csv`: tarama başına bir satır (`log_run`); hata veren tarama da iz bırakır.

Programın gösterebileceği özet `status`: sorunlu kaynaklar, boşluklar, bütün kaynakların okuma geçmişi ve son taramaların
sayıları (G-1990, Başlıklar → Kaynaklar). `headline_log.archive` bunu arşivin içerik
listesine (`haber-olaylari-icerik.json`, `status` anahtarı) yazar; program listeyi veri paketiyle zaten indirir.
"""

from __future__ import annotations

import csv
import io
import json
import os
from pathlib import Path

import pandas as pd

from vela.causal import common
from vela.data.atomic import atomic_write_text

FILE = "haber-kaynak-sagligi.json"
GAP_FILE = "haber-bosluklar.csv"
RUN_FILE = "haber-tarama-gunlugu.csv"
RUNS_SHOWN = 60  # programa giden son tarama sayısı (4 saatte bir: 10 gün)
HISTORY = 30  # kaynak başına saklanan son okuma sonucu (4 saatte bir tarama: 5 gün)
DOWN_HOURS = 24
FLAKY_READS = 12  # bundan az okumada hata oranı söylenmez
OVERFLOW_READS = 6
CAPACITY_SHARE = 0.9  # liste, görülen en uzun halinin bu kadarı doluysa "dolu" sayılır
PRESS_QUIET_DAYS = 7  # haber sitesi akışı: bir hafta yeni başlık yoksa sessiz (The Economist haftalık yayımlar)
GAP_HOURS = 12  # iki tamamlanan tarama arası bundan uzunsa boşluk (4 saatlik düzende art arda üç tarama kaçtı)
SEVERITY = ("hata", "aksak", "sessiz", "tasma")
GAP_COLUMNS = ("start_utc", "end_utc", "kind", "note")
# Günlük 18.12.2026'da başladı; öncesinin tek bilinen kesintisi. Gemini projesinin harcama sınırı dolunca tarama
# 16.12 01:32'den 18.12 11:37'ye kadar 16 kez hata verdi ve başlık saklamadı (G-800 öncesi). 18.12 12:23 taraması 48
# saat geriye okudu: 15.12 23:01 - 16.12 12:23 arası yayımlanan başlıklar hiç yok, kalanı kısmen var (1.453 başlık;
# günde ~1.900 başlık hızıyla beklenen ~4.860'ın yaklaşık %30'u).
KNOWN_GAPS = (("2026-12-15T23:01:32Z", "2026-12-18T12:23:51Z", "eksik",
               "Gemini harcama sınırı kesintisi: tarama başlık saklamadı; başlıkların yaklaşık %30'u sonradan yakalandı"),)
RUN_COLUMNS = ("time", "status", "window_hours", "scanned", "new", "stored", "waiting", "added", "reclassified", "failed",
               "error", "tier", "model_seconds",  # bu ikisi G-814: isteklerin katmanı ve modelde geçen saniye
               "filtered", "unimportant",  # G-1655, G-1656: kaydedilmeyen başlık sayısı (ön filtre; model önemsiz dedi)
               "not_asked", "removed")  # G-1980, G-1981: modele gitmeyen; iki kapanış sonra kayıttan çıkan


def _stamp(moment) -> str:
    return pd.Timestamp(moment).strftime(common.STAMP)


def _moment(text) -> pd.Timestamp | None:
    moment = pd.to_datetime(text or None, errors="coerce", utc=True)
    return None if pd.isna(moment) else moment.tz_localize(None)


def load(folder: str | os.PathLike) -> dict:
    """Durum dosyası; yoksa ya da bozuksa boş (geçmiş baştan birikir)."""
    try:
        state = json.loads((Path(folder) / FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return state if isinstance(state, dict) and isinstance(state.get("feeds"), dict) else {}


def save(folder: str | os.PathLike, state: dict) -> None:
    atomic_write_text(Path(folder) / FILE, json.dumps(state, ensure_ascii=False, indent=1), newline="")


def previous(folder: str | os.PathLike) -> pd.Timestamp | None:
    """Önceki tamamlanan taramanın zamanı (durum dosyası her tamamlanan taramada yazılır); bilinmiyorsa None."""
    return _moment(load(folder).get("time"))


def _judge(entry: dict, now: pd.Timestamp, quiet_days: int) -> str:
    reads = entry["reads"]
    reference = _moment(entry["last_ok"]) or _moment(entry["first"])
    if reads.endswith("0") and reference is not None and now - reference >= pd.Timedelta(hours=DOWN_HOURS):
        return "hata"
    if len(reads) >= FLAKY_READS and reads.count("0") * 3 >= len(reads):
        return "aksak"
    fresh = _moment(entry["fresh"])
    if fresh is not None and (now - fresh).days > quiet_days:
        return "sessiz"
    over = entry["over"]
    if len(over) >= OVERFLOW_READS and over.count("1") * 2 >= len(over):
        return "tasma"
    return "tamam"


def step(state: dict, feeds, report: dict[str, dict], now, previous: pd.Timestamp | None = None) -> dict:
    """Bir taramanın okuma sonuçlarını duruma işler; yeni durumu döner (verilen değişmez).

    `feeds`: (kod, ad, sessizlik sınırı gün) üçlüleri; listede olmayan kaynak durumdan çıkar. `report`: kod →
    {"error"} ya da {"items", "newest", "oldest", "mark"} (`headlines.collect`); bu taramada okunmayan kaynak olduğu gibi
    kalır. `previous`: önceki tamamlanan taramanın zamanı (taşma ölçümü için; yoksa ölçülmez)."""
    now = pd.Timestamp(now)
    old = state.get("feeds") if isinstance(state.get("feeds"), dict) else {}
    out = {}
    for code, title, quiet_days in feeds:
        entry = {"title": title, "status": "tamam", "first": _stamp(now), "reads": "", "last_ok": "", "fail_since": "",
                 "error": "", "items": 0, "cap": 0, "fresh": "", "mark": "", "over": "", **(old.get(code) or {})}
        entry["title"] = title
        got = report.get(code)
        if got is None:
            out[code] = entry
            continue
        if "error" in got:
            entry["reads"] = (entry["reads"] + "0")[-HISTORY:]
            entry["fail_since"] = entry["fail_since"] or _stamp(now)
            entry["error"] = str(got["error"])[:200]
        else:
            entry["reads"] = (entry["reads"] + "1")[-HISTORY:]
            entry.update(last_ok=_stamp(now), fail_since="", items=int(got.get("items") or 0))
            entry["cap"] = max(entry["cap"], entry["items"])
            newest, oldest, mark = got.get("newest"), got.get("oldest"), str(got.get("mark") or "")
            if newest is not None:  # ileri tarihli başlık (saat dilimi hatası, planlı yayın) "şimdi" sayılır
                seen = min(pd.Timestamp(newest), now)
                before = _moment(entry["fresh"])
                entry["fresh"] = _stamp(seen if before is None else max(seen, before))
            elif mark != entry["mark"] or not entry["fresh"]:  # tarihsiz akış: liste değiştiyse yeni başlık gelmiştir
                entry["fresh"] = _stamp(now)
            entry["mark"] = mark
            if previous is not None and oldest is not None:
                full = entry["items"] >= CAPACITY_SHARE * entry["cap"]
                entry["over"] = (entry["over"] + ("1" if full and pd.Timestamp(oldest) > previous else "0"))[-HISTORY:]
        entry["status"] = _judge(entry, now, int(quiet_days))
        out[code] = entry
    return {"time": _stamp(now), "drops": int(state.get("drops") or 0),
            **{key: state[key] for key in ("sent", "rule") if state.get(key)}, "feeds": out}


def problems(state: dict) -> list[dict]:
    """Durumu `tamam` olmayan kaynaklar, en ağır sorun üstte: {code, title, status, since, days, error, detail}.
    `since`: `hata`da ilk hatalı okuma, `sessiz`de son yeni başlık; diğerlerinde boş. `detail`: `aksak`ta "hatalı /
    okuma", `tasma`da "listenin tümüyle yenilendiği okuma / ölçülen okuma"."""
    now = _moment(state.get("time"))
    out = []
    for code, entry in (state.get("feeds") or {}).items():
        status = entry.get("status")
        if status not in SEVERITY or now is None:
            continue
        since = {"hata": entry["fail_since"], "sessiz": entry["fresh"]}.get(status, "")
        started = _moment(since)
        detail = {"aksak": f"{entry['reads'].count('0')}/{len(entry['reads'])}",
                  "tasma": f"{entry['over'].count('1')}/{len(entry['over'])}"}.get(status, "")
        out.append({"code": code, "title": entry["title"], "status": status, "since": since,
                    "days": 0 if started is None else (now - started).days,
                    "error": entry["error"] if status in ("hata", "aksak") else "", "detail": detail})
    return sorted(out, key=lambda row: (SEVERITY.index(row["status"]), row["title"]))


def gaps(folder: str | os.PathLike) -> list[dict]:
    """Boşluk kaydının satırları (dosya yoksa boş liste)."""
    try:
        text = (Path(folder) / GAP_FILE).read_text(encoding="utf-8")
    except OSError:
        return []
    return [{column: row.get(column) or "" for column in GAP_COLUMNS} for row in csv.DictReader(io.StringIO(text))]


def _write_rows(path: Path, columns: tuple[str, ...], rows: list[dict]) -> None:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=list(columns), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    atomic_write_text(path, buffer.getvalue(), newline="")


def note_gap(folder: str | os.PathLike, previous: pd.Timestamp | None, now, *, window: float) -> dict | None:
    """Tamamlanan taramadan çağrılır: boşluk dosyası yoksa bilinen kesintiyle başlatır; önceki tamamlanan taramadan beri
    `GAP_HOURS`'tan uzun süre geçtiyse o aralığı ekler ve satırı döner (`window`: bu taramanın geriye okuduğu saat)."""
    path = Path(folder) / GAP_FILE
    rows = gaps(folder) if path.is_file() else [dict(zip(GAP_COLUMNS, known, strict=True)) for known in KNOWN_GAPS]
    row = None
    now = pd.Timestamp(now)
    if previous is not None and now - previous > pd.Timedelta(hours=GAP_HOURS):
        hours = (now - previous) / pd.Timedelta(hours=1)
        row = {"start_utc": _stamp(previous), "end_utc": _stamp(now), "kind": "eksik",
               "note": f"{hours:.0f} saat tarama yapılmadı; sonraki tarama {window:.0f} saat geriye okudu"}
        rows.append(row)
    if row is not None or not path.is_file():
        _write_rows(path, GAP_COLUMNS, rows)
    return row


def log_run(folder: str | os.PathLike, summary: dict) -> None:
    """Tarama özetinden günlüğe bir satır. Durum: `hata` (tarama yarıda kaldı, dosyalar değişmedi), `bekliyor` (model
    kullanılamadı ya da batch gönderimi reddedildi; başlıklar sınıflanmadan saklandı, G-800, G-1050), `tamam`.
    `error`: tarama, model, batch, arşiv ya da ön filtre hatası."""
    path = Path(folder) / RUN_FILE
    try:
        rows = list(csv.DictReader(io.StringIO(path.read_text(encoding="utf-8"))))
    except OSError:
        rows = []
    refused = summary.get("model_error") or (summary.get("batch") or {}).get("error")
    error = str(summary.get("error") or refused or summary.get("archive_error")
                or summary.get("filter_error") or (summary.get("rule") or {}).get("error") or "")
    failed = summary.get("failed")
    row = {column: summary.get(column, "") for column in RUN_COLUMNS}
    row["removed"] = (summary.get("rule") or {}).get("removed", "")
    row.update(status="hata" if summary.get("error") else "bekliyor" if refused else "tamam",
               failed=len(failed) if isinstance(failed, dict) else "", error=" ".join(error.split())[:200])
    _write_rows(path, RUN_COLUMNS, [*({column: old.get(column) or "" for column in RUN_COLUMNS} for old in rows), row])


def feeds(state: dict) -> list[dict]:
    """Bütün kaynaklar, listedeki sırayla: {code, title, status, reads, last_ok, fresh, since, detail}. `reads`: son
    `HISTORY` okuma, eskiden yeniye ("1" okundu, "0" hatalı); `since` ve `detail` `problems` ile aynıdır."""
    trouble = {row["code"]: row for row in problems(state)}
    return [{"code": code, **{key: entry[key] for key in ("title", "status", "reads", "last_ok", "fresh")},
             **{key: trouble.get(code, {}).get(key, "") for key in ("since", "detail")}}
            for code, entry in (state.get("feeds") or {}).items()]


def runs(folder: str | os.PathLike, state: dict) -> list[dict]:
    """Tamamlanan son `RUNS_SHOWN` tarama, eskiden yeniye: {time, scanned, new}. Süren tarama günlüğe en sonda yazıldığı
    için durum dosyasındaki sayısı (`last`) eklenir."""
    try:
        rows = list(csv.DictReader(io.StringIO((Path(folder) / RUN_FILE).read_text(encoding="utf-8"))))
    except OSError:
        rows = []
    done = [{"time": row["time"], **{key: int(row.get(key) or 0) for key in ("scanned", "new")}}
            for row in rows if row.get("time") and row.get("status") != "hata"]
    last = state.get("last")
    if last and all(row["time"] != last["time"] for row in done):
        done.append(last)
    return done[-RUNS_SHOWN:]


def status(folder: str | os.PathLike) -> dict:
    """Programın gösterebileceği özet: {"feeds": sorunlu kaynaklar (`problems`), "gaps": boşluklar}; tarama sağlığı
    yazılmışsa ayrıca "sources" (`feeds`) ve "runs" (`runs`)."""
    state = load(folder)
    out = {"feeds": problems(state), "gaps": gaps(folder)}
    return {**out, "sources": feeds(state), "runs": runs(folder, state)} if state.get("feeds") else out
