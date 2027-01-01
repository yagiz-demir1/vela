"""Haber arşivine neyin gireceği (G-1980, G-2220).

**1. Modelden önce (`worth_asking`).** Bir başlık ancak şunlardan biri varsa modele gider: ekonomi ya da şirket sözü
(`veri/haber/piyasa_sozleri.csv`; yazım kuralı `prefilter`'daki gibi), ön filtrenin koruma kalıbı, tanınan bir şirket adı,
resmî kurumun ya da emtiayı belirleyen kurumun haberi, benzerini son günlerde en az `ASK_ORGS` kuruluşun yazmış olması. Sonuncusu
söz listesinin bilemeyeceği büyük olay içindir (savaş, tutuklama, seçim). Öbürleri kaydedilmez, yalnız sayılır.
Söz listesi bozulup neredeyse her şeyi elerse (`ASK_FLOOR`) o taramada hepsi modele gider ve iş kırmızı biter.

**2. Kayıt anında (`judge`, G-2220).** Sınıflanan önemli başlık
arşive değil bekleme listesine girer. Kayıt anında fiyatın ne yapacağı bilinmez; ölçü haberin türü ve onu yazan kuruluş sayısıdır.
Olay şunlardan biri olunca tek satırla arşive geçer, öbür başlıklarından yalnız iz kalır:
- en az `MOVE_ORGS` kuruluş o gün bir piyasanın sert oynadığını yazdı (fiyat haberin içinde);
- ekonomi ya da şirket haberi (`ECONOMY`) ve en az `ECONOMY_ORGS` kuruluş yazdı;
- resmî kurumun ekonomi duyurusu;
- savaş, gerilim, yaptırım (`WAR`) ve en az `WAR_ORGS` kuruluş yazdı (konusundan böyle bir haber girdiyse `AGAIN_ORGS`).
Yakın olaylar bir konuda toplanır (`event_topics`); bir konudan günde en çok bir satır girer.

**3. İki kapanış sonra.** Girmemiş olay, en az `MOVE_ORGS` kuruluş yazdıysa ve doğrudan söz ettiği piyasa (`_direct`) normalinin
en az `daily_candidates.MOVED` katı oynadıysa arşive eklenir; emtiayı belirleyen kurumun (IEA, OPEC…; G-1924) haberinde kuruluş
sayısı aranmaz. Bir hareket tek haber kaydettirir. Oynamadıysa listeden çıkar. Yani fiyat arşivden haber silmez, kaçanı ekler.
Fiyatın oynaması haberin onu oynattığı anlamına gelmez: aynı günlerde başka haber de vardır.

Sayılar 11.12.2026–01.01.2027 kaydına bakılarak seçildi. G-1981'in kuralı (iki kapanış sonra silme) bununla değişti: o zamana
kadar her önemli başlık arşivde ayrı satırdı.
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

from vela.causal import common, daily_candidates, event_topics, headline_log, headlines, prefilter
from vela.data import company_names, event_effect, news, nightly
from vela.data.symbols import get_symbol

FILE = Path(__file__).resolve().parents[3] / "veri" / "haber" / "piyasa_sozleri.csv"
ASK_ORGS = 3
ALIKE = 0.3  # iki başlığın benzerliği: ortak sözlerin ağırlığı (seyrek söz ağır)
SAME = 0.4  # kuruluş saymak için aranan benzerlik; ölçüm: böyle çiftlerin %73'üne model de aynı olayı yazmış
ECHO_DAYS = 2
COMMON_WORD = 400  # bundan çok başlıkta geçen söz benzerlik göstermez
ASK_FLOOR = 0.15  # yeni başlıkların bundan azı modele gidecekse söz listesi bozulmuş sayılır
COMPANY = "sirket"
MOVES = ("sert_yukselis:", "sert_dusus:")  # başlığın kendisi piyasanın sert oynadığını söylüyor
ECONOMY = ("faiz", "enflasyon", "buyume", "issizlik", "tuketici", "is_guveni", "sert_", "finans", "enerji", "politika:merkez", "ticaret", COMPANY)
WAR = "jeopolitik"
POLITICS = (WAR, "siyaset", "afet")
ECONOMY_ORGS = 5
MOVE_ORGS = 3
WAR_ORGS = 10
AGAIN_ORGS = 15  # konusundan siyasi haber zaten girdiyse
NEAR_DAYS = 2  # bir piyasa hareketi bu kadar gün içinde tek haber kaydettirir
JUDGE_DAYS = 30  # fiyatı bu kadar günde gelmeyen olay listeden çıkar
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


def movers(frame: pd.DataFrame, pool: Iterable[tuple[str, str]], moment: pd.Timestamp) -> dict[tuple[str, str], set[str]]:
    """(olay, gün) → piyasanın sert oynadığını yazan başlığın aynısını ya da benzerini taşıyan öbür kaynaklar. `collect` aynı
    başlığı bir kez verir; üç kuruluşun yazdığı hareket tek kuruluş sayılmasın."""
    found = defaultdict(set)
    for row in echoes(frame[frame["type"].str.startswith(MOVES).to_numpy(dtype=bool)], pool, moment):
        found[row["event"], row["date"]].add(row["source"])
    return dict(found)


def _is_market(symbol: str) -> bool:
    """Endeks, emtia, döviz… mi (hisse değil)?"""
    try:
        return get_symbol(symbol)["asset_class"] != "hisse"
    except KeyError:
        return True


def _direct(kind: str, region: str, titles: list[str], body: bool) -> list[str]:
    """Haberin doğrudan söz ettiği piyasalar: kendi hareketi yazılan sembol, petrol ya da altın kurumu, enerjide petrol, adı geçen
    şirket. Bölgenin endeksi sayılmaz: her dokuz piyasadan biri zaten rastlantıyla oynar ve o günün her haberini kaydettirirdi."""
    if kind.startswith(MOVES):
        return [kind.split(":", 1)[1]]
    found = [symbol for symbol in daily_candidates._related(kind, region, titles)
             if not _is_market(symbol) and not kind.startswith(POLITICS)]  # "USS Gerald R. Ford" bir şirket haberi değildir
    return list(dict.fromkeys((*(daily_candidates.OIL_AND_GOLD if body else ("BZ=F",) if kind.startswith("enerji") else ()), *found)))


def _due(day: str, today) -> bool:
    """`day` gününün haberinden sonraki iki kapanış bütün piyasalarda oluşmuş olmalı mı (tatil hariç)?"""
    return str(np.busday_offset(np.datetime64(day, "D"), daily_candidates.SESSIONS, roll="forward")) <= str(today)


def _moves(symbols: list[str], day: str, closes: dict[str, pd.Series]) -> tuple[list[tuple[float, str]], bool]:
    """([(normalin katı, sembol)] sınırı aşanlar; karar için eksik fiyat var mı)."""
    moved, missing = [], False
    for symbol in symbols:
        times, complete = (daily_candidates._move(closes[symbol], day) if symbol in closes else None) or (None, False)
        missing |= times is None or not complete
        if times is not None and times >= daily_candidates.MOVED:
            moved.append((times, symbol))
    return sorted(moved, reverse=True), missing


def judge(waiting: pd.DataFrame, orgs: dict[str, int], state: dict | None, moment: pd.Timestamp,
          prices: Prices, movers: dict[tuple[str, str], set[str]] | None = None) -> tuple[list, list, dict, dict]:
    """2. adım: arşive ne girer. `waiting`: bekleme listesinin satırları (`headline_log.WAITING_FILE`); `orgs`: olay → onu yazan
    kuruluş sayısı (kaydedilmeyen başlıklar dahil); `state`: önceki taramanın durumu ({"topics", "moves", "done"}); `movers`: aynı adlı
    fonksiyonun sonucu.
    Döner: (arşive giren satırların etiketleri, listeden çıkan satırların etiketleri, yeni durum, sayılar {added, by_price, removed,
    waiting, no_price, error?}). Sınıflanmamış satır yerinde kalır."""
    topics = event_topics.Topics((state or {}).get("topics"), moment)
    today = str(moment.date())
    oldest = str((moment - pd.Timedelta(days=JUDGE_DAYS)).date())
    moves = {tuple(move) for move in (state or {}).get("moves", []) if move[1] >= oldest}
    known = waiting["prompt_version"].map(headline_log._current).astype(bool) & waiting["date"].str.fullmatch(r"\d{4}-\d\d-\d\d")
    rows = waiting[known.to_numpy(dtype=bool)]
    keys = rows["seen_utc"] + " " + rows["title"].map(headlines._key)
    rows = rows.assign(_event=rows["event"].where(rows["event"] != "", "\x00" + keys),
                       _economy=rows["type"].str.startswith(ECONOMY), _official=rows["source"].isin(_official()))
    groups = dict(list(rows.groupby("_event", sort=False)))
    important = rows[(rows["important"] == "1") & (rows["event"] != "")].groupby("event")
    spans = list(zip(important["date"].min().index, important["date"].min(), important["date"].max(), important["title"].agg(list), strict=True))
    topics.add(sorted(spans, key=lambda item: (item[1], -orgs.get(item[0], 0), item[0])))
    added, gone, found = [], [], []

    def count(event: str) -> int:
        return orgs.get(event, 1)

    def topic_of(event: str) -> dict:
        return topics.where.get(event) or {"rows": []}  # olay anahtarı olmayan resmî duyuru: konusu yok

    done = {event for event in (state or {}).get("done", []) if event in topics.where}  # karara bağlanmış olaylar
    official = set(rows.loc[rows["_official"], "_event"])
    for event, part in groups.items():
        if count(event) < MOVE_ORGS and event not in official:  # hiçbir koşulu sağlayamaz
            continue
        marked = part[part["important"] == "1"]
        if marked.empty:
            continue
        told = None  # piyasanın sert oynadığını yeterince kuruluşun yazdığı, konusunda henüz satırı olmayan son gün
        moving = marked[marked["type"].str.startswith(MOVES)]
        for day in sorted(set(moving["date"]) - {saved for saved, _ in topic_of(event)["rows"]}, reverse=True):
            of_day = moving[moving["date"] == day]
            sources = (*of_day["source"], *(movers or {}).get((event, day), ()))
            if len({headlines.organisations().get(source, source) for source in sources}) >= MOVE_ORGS:
                told = of_day
                break
        economy = marked["_economy"].mean() >= 0.5
        politics = daily_candidates._main_type(marked["type"]).startswith(WAR)
        if told is not None:
            found.append((3, count(event), event, "move", told))
        elif event in done:
            continue
        elif economy and count(event) >= ECONOMY_ORGS:
            found.append((2, count(event), event, "economy", marked[marked["_economy"]]))
        elif economy and (marked["_official"] & ~marked["type"].str.startswith(COMPANY)).any():
            found.append((2, count(event), event, "official", marked[marked["_official"]]))
        elif politics and count(event) >= WAR_ORGS:
            found.append((1, count(event), event, "politics", marked))
    for _, _, event, why, part in sorted(found, key=lambda item: (-item[0], -item[1], item[2])):
        day = part["date"].min()  # olayın ilk günü (piyasa hareketinde yalnız o günün başlıkları verilir)
        topic = topic_of(event)
        if why == "politics" and count(event) < AGAIN_ORGS and any(saved == "politics" for _, saved in topic["rows"]):
            continue  # konusundan (belki bu taramada) siyasi haber girdi: daha çok kuruluş gerekir
        done.add(event)
        if any(saved == day for saved, _ in topic["rows"]):  # konudan günde bir satır
            continue
        topic["rows"].append([day, why])
        added.append(part[part["date"] == day].sort_values("seen_utc", kind="stable").index[0])
    # karar verilen olayın öbür başlıkları: piyasa hareketini yazanlar o gün dursun (kuruluşları sayılacak), gerisi çıkar
    for event in done & set(groups):
        part = groups[event]
        recent = part["type"].str.startswith(MOVES) & (part["date"] >= today)
        gone += list(part.index[~recent.to_numpy()].difference(added))
    counts = {"added": len(added), "by_price": 0, "no_price": 0}
    # iki kapanışı geçen, girmemiş olaylar: doğrudan söz ettiği piyasa oynadıysa girer, oynamadıysa listeden çıkar
    due = {}
    for event, part in groups.items():
        if event in done or not _due(part["date"].max(), today):
            continue
        marked = part[part["important"] == "1"]
        base = marked if len(marked) else part
        kind = daily_candidates._main_type(base["type"])
        body = any(map(headline_log.names_commodity_body, part.to_dict("records")))
        symbols = _direct(kind, base["region"].mode().iloc[0], part["title"].tolist(), body) if body or count(event) >= MOVE_ORGS else []
        due[event] = (base, symbols)
    needed = sorted({symbol for _, symbols in due.values() for symbol in symbols})
    closes = prices(needed) if needed else {}
    for event in sorted(due, key=lambda item: (-count(item), item)):  # aynı hareketi en çok yazılan haber temsil eder
        base, symbols = due[event]
        seen = [(day, *_moves(symbols, day, closes)) for day in sorted(set(base["date"]))]
        fresh = [(times, day, symbol) for day, moved, _ in seen for times, symbol in moved if (symbol, day) not in moves]
        if not fresh and any(missing for _, _, missing in seen) and base["date"].max() >= oldest:
            counts["no_price"] += 1  # fiyatı alınamadı ya da kapanış henüz yok: sonraki taramada yeniden denenir
            continue
        if fresh:
            _, day, symbol = max(fresh)
            topic = topic_of(event)
            done.add(event)  # kuruluş sayısı sonradan artınca ikinci satırla girmesin (G-2276)
            if not any(saved == day for saved, _ in topic["rows"]):
                topic["rows"].append([day, "price"])
                added.append(base[base["date"] == day].sort_values("seen_utc", kind="stable").index[0])
                counts["by_price"] += 1
            # aynı iki kapanış: komşu günün haberi aynı hareketi ikinci kez saydırmasın
            moves |= {(symbol, str((pd.Timestamp(day) + pd.Timedelta(days=step)).date())) for step in range(-NEAR_DAYS, NEAR_DAYS + 1)}
        gone += list(groups[event].index.difference(added))
    counts.update(removed=len(gone), waiting=len(waiting) - len(gone) - len(added))
    failed = [symbol for symbol in needed if symbol not in closes]
    if len(needed) >= PRICE_MIN and len(failed) > PRICE_FAILURES * len(needed):
        counts["error"] = f"{len(needed)} sembolün {len(failed)} tanesinin fiyatı alınamadı; o olaylar bekliyor"
    return added, gone, {"topics": topics.state(), "moves": sorted(moves),
                         "done": sorted(event for event in done if event in topics.where)}, counts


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
