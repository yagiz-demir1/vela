"""Haber arşivinde neyin kalacağı (G-1980…G-1982, Yağız 27.12: "her gün piyasayı etkileyecek 1-2 haber çıkar"; seçtiği kural:
"Oynatan + geniş ekonomi").

**1. Modelden önce (`worth_asking`).** Bir başlık ancak şunlardan biri varsa modele gider: ekonomi ya da şirket sözü
(`veri/haber/piyasa_sozleri.csv`; yazım kuralı `prefilter`'daki gibi), ön filtrenin koruma kalıbı, tanınan bir şirket adı,
resmî kurumun ya da emtiayı belirleyen kurumun haberi, benzerini son günlerde en az `ASK_ORGS` kuruluşun yazmış olması. Sonuncusu
söz listesinin bilemeyeceği büyük olay içindir (savaş, tutuklama, seçim). Öbürleri kaydedilmez, yalnız sayılır.
Söz listesi bozulup neredeyse her şeyi elerse (`ASK_FLOOR`) o taramada hepsi modele gider ve iş kırmızı biter.

**2. İki kapanış sonra (`settle`).** Bir olayın başlıkları şunlardan biri varsa kalır, yoksa kayıttan çıkar:
- adı geçen şirketin hissesi normalinin en az `daily_candidates.MOVED` katı oynadı;
- ilgili endeks ya da emtia o kadar oynadı ve olayı en az `headline_log.IMPORTANT_ORGS` kuruluş yazdı (ya da resmî kurumun faiz,
  büyüme gibi bir ekonomi duyurusu). Kuruluş şartı olmasaydı borsanın oynadığı gün her haber kalırdı;
- petrol ya da altın oynadı ve haber emtiayı belirleyen bir kurumun (IEA, OPEC…; G-1924);
- olay ekonomi, enerji, ticaret, finans ya da şirket türünde (`BROAD`) ve en az `IMPORTANT_ORGS` kuruluş yazdı.
Kalan olaydan tek satır tutulur. Çıkan satırların olay kimliği, kaynağı ve günü iz dosyasında durduğu için kuruluş sayısı doğru
kalır; modele gitmemiş benzer başlıkların kaynakları da sayılır (`echoes`). Olay kapandıktan sonra gelen başlığı yalnız fiyatın
sonraki günlerde yeniden oynaması kaydettirir. Modelin tür vermediği başlık, adında tanınan şirket yoksa ölçülemez ve çıkar.

Kural kayıtta duran satırlara da uygulanır (Yağız 27.12: "kalanları çıkaralım"): modelin önemsiz dediği ve kural başlamadan önce
(`since`) ön filtrenin işaretlediği eski satırlar da çıkar. Kayıttan çıkan satır kayıt dalının geçmişinde durur.
Silinmeyenler: sınıflanmayı bekleyen satırlar; fiyatı alınamayan ya da kapanışı bekleyen olaylar (sonraki tarama yeniden dener);
`JUDGE_DAYS`'ten önce görülen satırlar. Fiyatın oynaması haberin onu oynattığı anlamına gelmez: aynı günlerde başka
haber de vardır.
"""

from __future__ import annotations

import csv
import functools
import math
import os
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from vela.causal import common, daily_candidates, headline_log, headlines, prefilter
from vela.data import company_names, event_effect, news, nightly
from vela.data.symbols import get_symbol

FILE = Path(__file__).resolve().parents[3] / "veri" / "haber" / "piyasa_sozleri.csv"
ASK_ORGS = 3
ALIKE = 0.3  # iki başlığın benzerliği: ortak sözlerin ağırlığı (seyrek söz ağır)
SAME = 0.4  # kuruluş saymak için aranan benzerlik; ölçüm: böyle çiftlerin %73'üne model de aynı olayı yazmış
ECHO_DAYS = 2
COMMON_WORD = 400  # bundan çok başlıkta geçen söz benzerlik göstermez
ASK_FLOOR = 0.15  # yeni başlıkların bundan azı modele gidecekse söz listesi bozulmuş sayılır
BROAD = ("faiz", "enflasyon", "buyume", "issizlik", "tuketici", "is_guveni", "sert_", "finans", "enerji", "politika:merkez", "ticaret")
COMPANY = "sirket"
JUDGE_DAYS = 30  # fiyatı bu kadar günde gelmeyen olay olduğu gibi kalır
PRICE_DAYS = 200  # normal hareketi ölçecek geçmiş (`daily_candidates.NORMAL` işlem günü) + pay
PRICE_FAILURES = 0.5  # sembollerin bundan fazlasının fiyatı alınamazsa iş kırmızı biter
PRICE_MIN = 6  # bundan az sembolde pay söylenmez

Prices = Callable[[list[str]], dict[str, pd.Series]]


def load(path: str | os.PathLike = FILE) -> tuple[str, ...]:
    """Söz listesi. Boş liste ya da biçime uymayan söz `ValueError`: yanlış yazılan söz sessizce etkisiz kalmasın."""
    with open(path, encoding="utf-8", newline="") as handle:
        words = [(row.get("kalip") or "").strip() for row in csv.DictReader(handle)]
    for number, word in enumerate(words, start=2):
        if not prefilter.PHRASE.fullmatch(word):
            raise ValueError(f"{Path(path).name} satır {number}: geçersiz söz ({word!r})")
    if not words:
        raise ValueError(f"{Path(path).name}: söz yok")
    return tuple(words)


@functools.cache
def _words():
    return prefilter.matcher(list(load()))


def _official() -> set[str]:
    return {news.SOURCES[code].title for code in headline_log.OFFICIAL}


def _tokens(title: str) -> set[str]:
    return {word for word in prefilter.fold(title).split() if len(word) > 2}


def _alike(titles: list[str], pool: Iterable[tuple[str, str]], least: float) -> list[set[str]]:
    """Başlık başına, benzerini (en az `least`) yazmış kaynaklar. `pool`: görülen (başlık, kaynak) çiftleri."""
    texts = [(_tokens(title), source) for title, source in pool]
    count = Counter(word for words, _ in texts for word in words)
    places = defaultdict(list)
    for position, (words, _) in enumerate(texts):
        for word in words:
            if count[word] <= COMMON_WORD:
                places[word].append(position)
    weight = {word: (math.log(len(texts) / n) + 1) ** 2 for word, n in count.items()}
    rare = math.log(max(len(texts), 1)) + 1

    def size(words: set[str]) -> float:
        return math.sqrt(sum(weight.get(word, rare ** 2) for word in words)) or 1.0

    sizes = [size(words) for words, _ in texts]
    out = []
    for title in titles:
        words, shared = _tokens(title), defaultdict(float)
        for word in words:
            for position in places.get(word, ()):
                shared[position] += weight[word]
        own = size(words)
        out.append({texts[position][1] for position, together in shared.items() if together / (own * sizes[position]) >= least})
    return out


def worth_asking(rows: list[dict], pool: Iterable[tuple[str, str]]) -> list[bool]:
    """Başlık başına: modele gitsin mi (1. adım). `pool`: bu taramada akışlarda duran ve son günlerde görülen (başlık, kaynak) çiftleri."""
    official = _official()
    wanted = [bool(row["source"] in official or _words().search(prefilter.fold(row["title"])) or prefilter.protected(row["title"])
                   or headline_log.names_commodity_body(row) or company_names.find(row["title"])) for row in rows]
    rest = [position for position, yes in enumerate(wanted) if not yes]
    if rest:
        owner = headlines.organisations()
        for position, sources in zip(rest, _alike([rows[p]["title"] for p in rest], pool, ALIKE), strict=True):
            wanted[position] = len({owner.get(source, source) for source in (*sources, rows[position]["source"])}) >= ASK_ORGS
    return wanted


def echoes(frame: pd.DataFrame, pool: Iterable[tuple[str, str]], moment: pd.Timestamp) -> list[dict]:
    """Son iki günün önemli olaylarının başlığını yazmış ama modele gitmediği (ya da birebir aynı başlığı taşıdığı) için olaya
    bağlanmamış kaynaklar, iz satırı olarak: olayın kuruluş sayısı ön eleme yüzünden eksik kalmasın."""
    seen = pd.to_datetime(frame["seen_utc"], errors="coerce", utc=True).dt.tz_localize(None)
    recent = frame[((seen >= moment - pd.Timedelta(days=ECHO_DAYS)) & (frame["important"] == "1") & (frame["event"] != "")).to_numpy()]
    if recent.empty:
        return []
    found = _alike(recent["title"].tolist(), pool, SAME)
    return [{"seen_utc": moment.strftime(common.STAMP), "date": day, "source": source, "event": event}
            for day, own, event, sources in zip(recent["date"], recent["source"], recent["event"], found, strict=True)
            for source in sorted(sources - {own, ""})]


def _is_market(symbol: str) -> bool:
    """Endeks, emtia, döviz… mi (hisse değil)?"""
    try:
        return get_symbol(symbol)["asset_class"] != "hisse"
    except KeyError:
        return True


def _group(part: pd.DataFrame, orgs: int, reopened: bool) -> dict:
    """Karar için gerekenler: tür, ilgili semboller, günler. `reopened`: olay daha önce kapandı, bunlar sonradan gelen başlıklar."""
    marked = part[part["important"] == "1"]
    base = marked if len(marked) else part
    kind, region = daily_candidates._main_type(base["type"]), base["region"].mode().iloc[0]
    economy = kind.startswith(BROAD)
    body = any(map(headline_log.names_commodity_body, part.to_dict("records")))
    symbols = daily_candidates._related(kind, region, part["title"].tolist())
    return {"kind": kind, "days": sorted(set(part["date"])), "body": body, "wide": orgs >= headline_log.IMPORTANT_ORGS,
            "official": economy and bool(set(base["source"]) & _official()),
            "broad": not reopened and orgs >= headline_log.IMPORTANT_ORGS and (economy or kind.startswith(COMPANY)),
            "symbols": list(dict.fromkeys((*symbols, *(daily_candidates.OIL_AND_GOLD if body else ()))))}


def _after(day: str) -> str:
    """`day` gününün haberinden sonraki iki kapanışın ertesi iş günü."""
    return str(np.busday_offset(np.datetime64(day, "D"), daily_candidates.SESSIONS, roll="forward"))


def _due(day: str, today) -> bool:
    """`day` gününün haberinden sonraki iki kapanış bütün piyasalarda oluşmuş olmalı mı (tatil hariç)?"""
    return _after(day) <= str(today)


def _verdict(group: dict, closes: dict[str, pd.Series]) -> tuple[bool | None, str]:
    """(kalsın mı, fiyatın en çok oynadığı gün); karar için fiyat eksikse None."""
    moves, missing = [], False
    for symbol in group["symbols"]:
        for day in group["days"]:
            move = daily_candidates._move(closes[symbol], day) if symbol in closes else (None, False)
            times, complete = move or (None, False)  # normali ölçecek geçmişi yok (yeni halka arz): ölçülemez, silinmez
            missing |= times is None or not complete
            counts = (not _is_market(symbol) or group["wide"] or group["official"]
                      or (group["body"] and symbol in daily_candidates.OIL_AND_GOLD))
            if times is not None and times >= daily_candidates.MOVED and counts:
                moves.append((times, day))
    if moves:
        return True, max(moves)[1]
    if group["broad"]:
        return True, ""
    return (None if missing else False), ""


def settle(frame: pd.DataFrame, orgs: pd.Series, state: dict, moment: pd.Timestamp, prices: Prices) -> tuple[list, dict, dict]:
    """2. adım. `frame`: genel kaydın satırları; `orgs`: satırın olayını yazan kuruluş sayısı (`headline_log.breadth`).
    `state`: {"since": kuralın başladığı an, "kept": kalan satır ("görülme zamanı başlık") → [olay, kapanan son günü]}.
    Döner: çıkacak satırların etiketleri, yeni durum, sayılar {settled (karara bağlanan olay), kept, removed, no_price, error?}."""
    seen = pd.to_datetime(frame["seen_utc"], errors="coerce", utc=True).dt.tz_localize(None)
    recent = (seen >= moment - pd.Timedelta(days=JUDGE_DAYS)) & frame["prompt_version"].map(headline_log._current).astype(bool)
    marked = frame["model"] == prefilter.MARK
    useless = pd.Series([headline_log._useless(row) for row in frame.to_dict("records")], index=frame.index, dtype=bool)
    # kuraldan sonra saklanan önemsiz satır (`MAX_ITEMS`'e takılan önemli başlık, emtia kurumu) olağan karardan geçer
    old = recent & (seen < pd.Timestamp(state["since"]).tz_localize(None)) & (marked | useless)
    kept = {title: value for title, value in state.get("kept", {}).items()
            if value[1] >= str((moment - pd.Timedelta(days=2 * JUDGE_DAYS)).date())}
    titles = frame["seen_utc"] + " " + frame["title"].map(headlines._key)
    ready = (recent & ~marked & ~old & frame["date"].str.fullmatch(r"\d{4}-\d\d-\d\d") & ~titles.isin(kept))
    part = frame[ready.to_numpy()].assign(_key=titles[ready.to_numpy()])
    part = part.assign(_event=part["event"].where(part["event"] != "", "\x00" + part["_key"]))
    closed = defaultdict(str)  # olay → kapanan son günü
    for event, day in kept.values():
        closed[event] = max(closed[event], day)
    drop, groups = list(frame.index[old.to_numpy()]), {}
    for event, rows in part.groupby("_event", sort=False):
        # olay kapandı ve satırı var: ölçülen iki kapanışın içindeki başlık, aynı hareketi ikinci kez saydırmasın
        late = rows["date"] < (_after(closed[event]) if closed[event] else "")
        drop += list(rows.index[late.to_numpy()])
        rows = rows[~late.to_numpy()]
        if len(rows) and _due(rows["date"].max(), moment.date()):
            groups[event] = (rows, _group(rows, int(orgs[rows.index].astype(int).max()), event in closed and bool(closed[event])))
    needed = sorted({symbol for _, group in groups.values() for symbol in group["symbols"]})
    closes = prices(needed) if needed else {}
    counts = {"settled": 0, "kept": 0, "removed": 0, "no_price": 0}
    for event, (rows, group) in groups.items():
        stays, day = _verdict(group, closes)
        if stays is None:
            counts["no_price"] += 1
            continue
        counts["settled"] += 1
        best = None
        if stays:
            counts["kept"] += 1
            chosen = rows[rows["date"] == day] if day else rows
            best = chosen.assign(_main=chosen["type"] == group["kind"]).sort_values(
                ["important", "_main", "seen_utc"], ascending=[False, False, True], kind="stable").index[0]
            kept[rows.at[best, "_key"]] = [rows.at[best, "event"], rows["date"].max()]
        drop += [label for label in rows.index if label != best]
    counts["removed"] = len(drop)
    failed = [symbol for symbol in needed if symbol not in closes]
    if len(needed) >= PRICE_MIN and len(failed) > PRICE_FAILURES * len(needed):
        counts["error"] = f"{len(needed)} sembolün {len(failed)} tanesinin fiyatı alınamadı; o olaylar bekliyor"
    return drop, {"since": state["since"], "kept": kept}, counts


def read_prices(symbols: list[str], *, fetch: nightly.Fetch | None = None, now: datetime | None = None) -> dict[str, pd.Series]:
    """Sembol → bitmiş günlerin kapanışı (Yahoo; önbelleksiz). Alınamayan sembol sonuçta yoktur."""
    now = now or datetime.now(UTC)
    fetch = fetch or nightly._default_fetch
    first, last = (str((now + timedelta(days=days)).date()) for days in (-PRICE_DAYS, 1))

    def one(symbol: str) -> pd.Series | None:
        try:
            close = nightly._normalize(fetch(symbol, first, last))["close"]
        except Exception:  # noqa: BLE001 — bir sembol öbürlerini durdurmaz; olayı sonraki taramada yeniden denenir
            return None
        close = event_effect.finished(close[close > 0], symbol, now)
        return close if len(close) else None

    with ThreadPoolExecutor(4) as pool:
        return {symbol: close for symbol, close in zip(symbols, pool.map(one, symbols), strict=True) if close is not None}
