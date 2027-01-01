"""G-1980…G-1982: haber arşivinde piyasayı oynatan ve geniş yazılan ekonomi, şirket haberi kalır; olay başına tek satır."""

import json

import numpy as np
import pandas as pd
import pytest
from test_causal_headline_log import Model
from test_causal_headlines import _feed

from vela.causal import headline_archive, headline_log, headline_rule, prefilter, scan_health
from vela.data import news

DAYS = pd.bdate_range("2026-08-03", periods=100)  # son gün 18.12.2026
DAY = "2026-12-15"  # salı
SINCE = "2026-12-14T00:00:00Z"
MOMENT = pd.Timestamp("2026-12-17 12:00")  # iki kapanış (salı, çarşamba) oluştu


def closes(jump: float = 0.0, day: str = DAY, days=DAYS) -> pd.Series:
    """Her gün %1 yukarı ya da aşağı (normali %1); `day` günü `jump`."""
    moves = np.where(np.arange(len(days)) % 2, 0.01, -0.01)
    moves[days == day] = jump or moves[days == day]
    return pd.Series(100 * np.exp(np.cumsum(moves)), days)


def row(title, *, event="", kind="siyaset:secim", region="abd", important="1", day=DAY, source="A", seen=None, **more):
    return {**dict.fromkeys(headline_log.ALL_COLUMNS, ""), "title": title, "event": event, "type": kind, "region": region,
            "important": important, "date": day, "source": source, "url": f"https://ornek.test/{title}",
            "seen_utc": seen or f"{day}T10:00:00Z", "model": "m", "prompt_version": headline_log.PROMPT_VERSION, **more}


def judge(rows, prices=None, *, state=None, moment=MOMENT, orgs=None):
    """→ (arşive giren başlıklar, listede kalan başlıklar, durum, sayılar). `orgs`: olay → kuruluş sayısı; verilmezse satırlardan."""
    frame = pd.DataFrame(rows)
    count = dict(zip(frame["event"], headline_log.breadth(frame).astype(int), strict=True)) | (orgs or {})
    asked = []

    def read(symbols):
        asked.extend(symbols)
        return {symbol: prices[symbol] for symbol in symbols if symbol in (prices or {})}

    new, gone, state, counts = headline_rule.judge(frame, count, state, moment, read)
    assert not set(new) & set(gone)
    json.dumps(state)  # durum dosyaya yazılır
    return list(frame.loc[new, "title"]), list(frame.drop(index=[*new, *gone])["title"]), state, {**counts, "asked": asked}


def story(event, n, *, kind="sirket:sozlesme", title="Haber", day=DAY, first=0, **more):
    """`n` kuruluşun aynı olayı yazması."""
    return [row(f"{title} {k}", event=event, kind=kind, source=f"K{k}", day=day, **more) for k in range(first, first + n)]


NOW = pd.Timestamp(f"{DAY} 20:00")  # haber günü: kapanış beklenmez


# ---------- 1. adım: modelden önce ----------


@pytest.mark.parametrize("title", [
    "Merkez Bankası faizi sabit tuttu", "Çin ihracatı kasımda arttı", "Oil slides after surprise stockpile build",
    "Aselsan yeni sözleşme imzaladı",  # tanınan şirket
    "Ünlü markaya boykot çağrısı büyüyor",  # şirket magazini: Yağız'ın isteğiyle elenmez
    "OPEC toplantısı ertelendi"])
def test_economy_company_gossip_and_commodity_body_headlines_are_asked(title):
    assert headline_rule.worth_asking([{"title": title, "source": "A"}], []) == [True]


@pytest.mark.parametrize("title", ["Kayıp çocuk ormanda bulundu", "Village celebrates its oldest resident", "Kararı mahkeme verecek"])
def test_headline_without_any_market_sign_is_not_asked(title):
    assert headline_rule.worth_asking([{"title": title, "source": "A"}], []) == [False]


def test_official_announcement_is_always_asked():
    source = news.SOURCES["fed"].title
    assert headline_rule.worth_asking([{"title": "Statement on the meeting", "source": source}], []) == [True]


def test_story_three_organisations_write_is_asked_even_if_no_word_matches():
    new = [{"title": "Mayor of Istanbul arrested in dawn raid", "source": "A"}, {"title": "Kayıp çocuk ormanda bulundu", "source": "A"}]
    noise = [(f"unrelated story number{k} about topic{k}", "Z") for k in range(50)]
    two = [*noise, ("istanbul mayor arrested in raid", "B")]
    assert headline_rule.worth_asking(new, two) == [False, False]
    assert headline_rule.worth_asking(new, [*two, ("police arrested istanbul mayor in dawn raid", "C")]) == [True, False]
    copies = [*noise, ("mayor of istanbul arrested in dawn raid", "B"), ("mayor of istanbul arrested in dawn raid", "C")]
    assert headline_rule.worth_asking(new, copies) == [True, False]  # ajans haberi: birebir aynı başlık
    same = [*two, ("police arrested istanbul mayor in dawn raid", "B")]  # aynı kuruluşun iki başlığı tek sayılır
    assert headline_rule.worth_asking(new, same) == [False, False]


def test_broken_word_file_is_refused(tmp_path):
    path = tmp_path / "s.csv"
    for text in ("kalip\nFaiz\n", "kalip\n\n", "kalip\n"):
        path.write_text(text, encoding="utf-8")
        with pytest.raises(ValueError):
            headline_rule.load(path)
    assert len(headline_rule.load()) > 100


# ---------- 2. adım: kayıt anında ----------


@pytest.mark.parametrize("kind, needed", [
    ("ticaret:tarife", 5), ("sirket:birlesme", 5), ("enflasyon_yukari:us", 5), ("enerji:arz", 5),
    ("sert_yukselis:BZ=F", 3), ("jeopolitik:catisma", 10), ("jeopolitik:yaptirim", 10)])
def test_event_enters_with_one_row_once_enough_organisations_wrote_it(kind, needed):
    few, enough = (story("20261215-x-event", n, kind=kind) for n in (needed - 1, needed))
    assert judge(few, moment=NOW)[:2] == ([], [item["title"] for item in few])  # bekleme listesinde durur
    new, left, _, counts = judge(enough, moment=NOW)
    assert new == ["Haber 0"] and counts["added"] == 1 and counts["asked"] == []
    assert left == ([item["title"] for item in enough[1:]] if kind.startswith("sert_") else [])


@pytest.mark.parametrize("kind", ["afet:dogal", "afet:kaza", "siyaset:protesto", "siyaset:diplomasi", "politika:duzenleme", "diger"])
def test_news_without_an_economic_side_never_enters_however_many_wrote_it(kind):
    assert judge(story("20261215-x-event", 30, kind=kind), moment=NOW)[0] == []


def test_official_economy_announcement_enters_alone_but_other_official_news_does_not():
    fed = news.SOURCES["fed"].title
    assert judge([row("FOMC statement", kind="politika:merkez_bankasi", source=fed)], moment=NOW)[0] == ["FOMC statement"]
    assert judge([row("Speech on history", kind="diger", source=fed)], moment=NOW)[0] == []


def test_later_headlines_of_an_event_that_entered_are_dropped():
    state = judge(story("20261215-x-event", 5), moment=NOW)[2]
    new, left, again, counts = judge(story("20261215-x-event", 4, first=5, day="2026-12-16"), state=state,
                                     orgs={"20261215-x-event": 9}, moment=NOW + pd.Timedelta(days=1))
    assert new == left == [] and counts["removed"] == 4 and again["done"] == ["20261215-x-event"]


def test_split_events_of_one_story_give_one_row_a_day():
    """Model aynı gelişmeye iki anahtar yazdı (31.12.2026, bakır vergisi)."""
    rows = [*story("20261215-trump-refined-copper-tariff-reaction", 6, kind="ticaret:tarife", title="US copper tariff jolts refined copper"),
            *story("20261215-us-copper-tariffs-trump", 5, kind="ticaret:tarife", title="Copper jumps after refined copper tariff"),
            *story("20261215-japan-rate-decision", 5, kind="politika:merkez_bankasi", title="Japonya faiz kararı")]
    rows += [row(f"Topic{k} town{k} council{k}", event=f"20261215-topic{k}-town{k}", source="A") for k in range(40)]  # günün öbür olayları
    new, _, state, _ = judge(rows, moment=NOW)
    assert new == ["US copper tariff jolts refined copper 0", "Japonya faiz kararı 0"]
    assert sorted(len(topic["events"]) for topic in state["topics"]["topics"])[-2:] == [1, 2]


def test_ongoing_story_enters_again_only_when_a_market_moved_or_far_more_organisations_wrote():
    state = judge(story("20261215-iran-hormuz-blockade", 10, kind="jeopolitik:tehdit", title="Iran Hormuz blockade"), moment=NOW)[2]
    later = {"state": state, "moment": NOW + pd.Timedelta(days=1)}
    second = {"kind": "jeopolitik:tehdit", "title": "Iran Hormuz blockade", "day": "2026-12-16"}
    assert judge(story("20261216-iran-hormuz-blockade-talks", 14, **second), **later)[0] == []
    assert len(judge(story("20261216-iran-hormuz-blockade-talks", 15, **second), **later)[0]) == 1
    oil = [row(f"Oil jumps {k}", event="20261215-iran-hormuz-blockade", kind="sert_yukselis:BZ=F", source=f"K{k}", day="2026-12-16") for k in range(3)]
    assert judge(oil, **later)[0] == ["Oil jumps 0"]
    assert judge([{**item, "source": "K0"} for item in oil], **later)[0] == []  # tek kuruluşun üç başlığı


def test_row_is_the_first_economic_headline_of_the_first_day():
    event = "20261214-x-event"
    rows = [*story(event, 3, day="2026-12-15"), row("Siyasi yanı", event=event, day="2026-12-14", seen="2026-12-14T08:00:00Z"),
            row("Önemsiz", event=event, important="0", kind="sirket:sozlesme", day="2026-12-14", seen="2026-12-14T07:00:00Z"),
            row("Geç", event=event, kind="sirket:sozlesme", source="B", day="2026-12-14", seen="2026-12-14T12:00:00Z"),
            row("İlk", event=event, kind="sirket:sozlesme", source="C", day="2026-12-14", seen="2026-12-14T09:00:00Z")]
    assert judge(rows, moment=NOW)[0] == ["İlk"]


def test_unclassified_rows_stay_in_the_list_and_filtered_ones_leave():
    rows = [row("Boeing bekleyen", prompt_version=headline_log.WAITING, type=""), row("Boeing elenen", model=prefilter.MARK, type="", important="0")]
    assert judge(rows)[:2] == ([], ["Boeing bekleyen"])
    assert judge(rows, moment=NOW)[1] == ["Boeing bekleyen", "Boeing elenen"]  # filtre bozulduysa saklanan satır aynı taramada kaybolmaz


# ---------- 3. adım: iki kapanış sonra kaçanı ekler ----------


def boeing(n=3, name="20261215-boeing-layoffs", title="Boeing işten çıkarıyor", **more):
    return story(name, n, title=title, kind="diger", **more)


def test_missed_company_story_is_added_when_its_stock_moved_and_leaves_the_list_otherwise():
    for jump in (0.03, -0.03):
        new, left, _, counts = judge(boeing(), {"BA": closes(jump)})
        assert new == ["Boeing işten çıkarıyor 0"] and left == [] and counts["by_price"] == 1
    new, left, _, counts = judge(boeing(), {"BA": closes()})
    assert new == left == [] and counts["removed"] == 3
    assert judge(boeing(2), {"BA": closes(0.05)})[:2] == ([], [])  # iki kuruluş yetmez


def test_story_added_by_price_is_not_added_again_when_more_organisations_write_it():
    """G-2276"""
    event = "20261215-aselsan-deal"
    first = story(event, 3, title="Aselsan sözleşme imzaladı")
    new, _, state, _ = judge(first, {"ASELS.IS": closes(0.08)})
    assert len(new) == 1 and state["done"] == [event]
    later = story(event, 2, title="Aselsan sözleşme imzaladı", day="2026-12-18", first=3)
    new, left, state, counts = judge(later, {"ASELS.IS": closes(0.08)}, state=state, moment=pd.Timestamp("2026-12-18 12:00"), orgs={event: 5})
    assert new == left == [] and counts["removed"] == 2 and state["done"] == [event]


def test_move_of_a_regional_index_or_of_oil_does_not_add_political_news():
    moved = {symbol: closes(0.05) for symbol in ("^GSPC", "BZ=F", "GC=F")}
    for kind in ("siyaset:secim", "jeopolitik:catisma"):
        new, left, _, counts = judge(story("20261215-x-event", 4, kind=kind), moved)
        assert new == left == counts["asked"] == []
    assert judge(story("20261215-x-event", 3, kind="enerji:arz"), moved)[0] == ["Haber 0"]


def test_commodity_body_news_is_added_when_oil_or_gold_moved():
    body = [row("IEA sees record oil surplus", kind="yorum:beklenti", important="0", region="dunya")]
    assert judge(body, {"GC=F": closes(), "BZ=F": closes(0.03)})[0] and not judge(body, {"GC=F": closes(), "BZ=F": closes()})[0]


def test_one_price_move_adds_only_the_story_most_organisations_wrote():
    rows = [*boeing(), *boeing(4, "20261215-lufthansa-order", "Boeing siparişi")]
    new, left, state, _ = judge(rows, {"BA": closes(0.05)})
    assert new == ["Boeing siparişi 0"] and left == []
    next_day = boeing(4, "20261216-faa-inspection", "Boeing denetimi", day="2026-12-16")
    days = pd.Timestamp("2026-12-18 12:00")
    assert judge(next_day, {"BA": closes(0.05, "2026-12-16")}, state=state, moment=days)[0] == []
    assert judge(next_day, {"BA": closes(0.05, "2026-12-16")}, moment=days)[0] == ["Boeing denetimi 0"]


def test_event_waits_for_two_closes_and_for_a_missing_price():
    new, left, _, counts = judge(boeing(), {"BA": closes()}, moment=pd.Timestamp("2026-12-16 23:00"))
    assert len(left) == 3 and counts["asked"] == []  # ikinci kapanış henüz yok
    for prices in ({}, {"BA": closes(days=DAYS[DAYS <= DAY])}, {"BA": closes(days=DAYS[-40:])}):  # alınamadı; tatil; geçmişi kısa
        new, left, _, counts = judge(boeing(), prices)
        assert new == [] and len(left) == 3 and counts["no_price"] == 1
    late = MOMENT + pd.Timedelta(days=headline_rule.JUDGE_DAYS + 1)
    assert judge(boeing(), {}, moment=late)[1] == []  # liste sonsuza dek büyümez
    friday = boeing(name="20261218-boeing", day="2026-12-18")  # cuma ve pazartesi kapanışı beklenir
    assert judge(friday, {}, moment=pd.Timestamp("2026-12-21 23:00"))[3]["asked"] == []
    assert judge(friday, {}, moment=pd.Timestamp("2026-12-22 01:00"))[3]["asked"] == ["BA"]


def test_most_prices_unreadable_is_reported():
    names = ("Boeing", "Oracle", "Nike", "Tesla", "Netflix", "Pfizer")
    rows = [row(f"{name} haberi", event=f"20261215-{name}", kind="diger", source=source) for name in names for source in "ABC"]
    assert "6 sembolün 6" in judge(rows, {})[3]["error"]
    assert "error" not in judge(rows[:9], {})[3]


def test_price_reader_returns_finished_closes_and_skips_failing_symbols():
    from datetime import UTC, datetime

    frame = pd.DataFrame({name: [1.0, 2.0, 3.0] for name in ("open", "high", "low", "close", "volume")},
                         index=pd.to_datetime(["2026-12-15", "2026-12-16", "2026-12-17"]))

    def fetch(symbol, first, last):
        if symbol == "NKE":
            raise OSError("yok")
        assert first < "2026-07-01" and last == "2026-12-18"
        return frame if symbol == "BA" else frame.iloc[:0]

    found = headline_rule.read_prices(["BA", "NKE", "ORCL"], fetch=fetch, now=datetime(2026, 12, 17, 15, tzinfo=UTC))
    assert list(found) == ["BA"] and list(found["BA"]) == [1.0, 2.0]  # 17'si henüz kapanmadı


# ---------- tarama ----------


def _stored(folder):
    """Genel kaydın satırları (bekleme listesi hariç)."""
    return pd.concat([pd.DataFrame(columns=list(headline_log.ALL_COLUMNS)),
                      *(headline_log.load(path, headline_log.ALL_COLUMNS) for path in headline_log._all_files(folder))], ignore_index=True)


def _scan(folder, pages, when, prices, model=None, **options):
    feeds = tuple(news.Source(code, title, "US", url=f"https://{code}.example/rss") for code, title in (("bir", "Bir"), ("iki", "İki"), ("uc", "Üç")))
    return headline_log.update(folder, model or Model(kinds={"boeing": "sirket:sozlesme"}), today=when, feeds=feeds, discard=True, prices=prices, **options,
                               fetch=lambda url: _feed(*pages.get(url.split("/")[2].split(".")[0], ())))


def _list(folder):
    return list(headline_log.load(folder / headline_log.WAITING_FILE, headline_log.ALL_COLUMNS)["title"])


DEAL = ("Boeing yeni anlaşma imzaladı", "Boeing dev anlaşmayı duyurdu", "Boeing anlaşması tamam")


def _deal(*, day="2026-12-15 09:00", codes=("bir", "iki", "uc")):
    return {code: [(title, f"https://{code}.example/1", day)] for code, title in zip(codes, DEAL, strict=False)}


def _model(**more):
    return Model(kinds={"boeing": "sirket:sozlesme"}, events={"boeing": "boeing-new-deal", "fed": "fed-rate-hike"}, **more)


def test_scan_stores_only_what_passes_the_rule_and_the_archive_never_sees_the_list(tmp_path, monkeypatch):
    monkeypatch.setattr(headline_rule, "ECONOMY_ORGS", 3)
    kayit, arsiv = tmp_path / "kayit", tmp_path / "arsiv"
    pages = _deal(codes=("bir", "iki"))
    pages["bir"] += [("Fed faizi artırdı", "https://bir.example/2", "2026-12-15 09:00"),
                     ("Kayıp çocuk ormanda bulundu", "https://bir.example/3", "2026-12-15 09:00")]
    model, start = _model(), pd.Timestamp("2026-12-15 12:00")
    first = _scan(kayit, pages, start, lambda symbols: {}, model)
    assert first["not_asked"] == 1 and "Kayıp" not in model.prompts[-1]
    assert first["added"] == first["rule"]["added"] == 0 and first["rule"]["waiting"] == 3
    assert len(_list(kayit)) == 3 and not headline_log._all_files(kayit)
    headline_log.archive(kayit, arsiv, allow_shrink=0)
    assert headline_archive.read(arsiv).empty
    pages["uc"] = _deal()["uc"]
    second = _scan(kayit, pages, start + pd.Timedelta(hours=4), lambda symbols: {}, model)
    assert second["new"] == second["added"] == second["total"] == 1 and _list(kayit) == ["Fed faizi artırdı"]
    assert list(_stored(kayit)["title"]) == [DEAL[0]] == list(headline_log.load(kayit / headline_log.FILE)["title"])
    assert list(headline_log.load(kayit / headline_log.RECENT_FILE)["title"]) == [DEAL[0]]
    headline_log.archive(kayit, arsiv, allow_shrink=0)
    stored = headline_archive.read(arsiv)
    assert list(stored["title"]) == [DEAL[0]] and list(stored["orgs"]) == ["3"] and scan_health.load(kayit)["drops"] == 0
    traces = (kayit / headline_log.TRACE_FILE).read_text(encoding="utf-8")
    assert "boeing-new-deal" in traces and "duyurdu" not in traces
    asked = len(model.prompts)
    assert _scan(kayit, pages, start + pd.Timedelta(hours=8), lambda symbols: {}, model)["new"] == 0 and len(model.prompts) == asked


def test_first_scan_with_the_rule_judges_the_rows_already_stored(tmp_path, monkeypatch):
    """G-2222: birikmiş satırlar da aynı kuraldan geçer."""
    monkeypatch.setattr(headline_rule, "ECONOMY_ORGS", 3)
    kayit, arsiv, pages = tmp_path / "kayit", tmp_path / "arsiv", _deal()
    pages["bir"].append(("Fed faizi artırdı", "https://bir.example/2", "2026-12-15 09:00"))
    start = pd.Timestamp("2026-12-15 12:00")
    _scan(kayit, pages, start, None, _model())
    headline_log.archive(kayit, arsiv, allow_shrink=0)
    assert len(_stored(kayit)) == headline_archive.read_manifest(arsiv)["rows"] == 4
    past = tmp_path / "arsiv" / "haber-olaylari-2022-01.parquet"  # elle onaylanan eski aylar kayıtta yoktur, dokunulmaz
    headline_archive.add(arsiv, pd.DataFrame([row("Eski onaylı haber", day="2022-01-10")]))
    before = past.read_bytes()
    done = _scan(kayit, pages, start + pd.Timedelta(hours=4), lambda symbols: {}, _model())
    assert done["added"] == done["total"] == 1 and list(_stored(kayit)["title"]) == [DEAL[0]] and _list(kayit) == ["Fed faizi artırdı"]
    headline_log.archive(kayit, arsiv, allow_shrink=scan_health.load(kayit)["drops"])
    assert sorted(headline_archive.read(arsiv)["title"]) == [DEAL[0], "Eski onaylı haber"] and past.read_bytes() == before


def test_archive_follows_the_first_scan_with_the_rule_and_leaves_older_months_alone(tmp_path, monkeypatch):
    """Arşivde hiçbir satırı kalmayan ay içerik listesinden çıkar; kaydın bilmediği eski aylara dokunulmaz; koruma takılmaz."""
    kayit, arsiv = tmp_path / "kayit", tmp_path / "arsiv"
    old = pd.DataFrame([row("Eski onaylı haber", seen="2024-03-05T10:00:00Z", day="2024-03-05")])
    headline_archive.add(arsiv, old)
    _scan(kayit, _deal(), pd.Timestamp("2026-12-15 08:00"), None, _model())
    headline_log.archive(kayit, arsiv)
    assert headline_archive.read_manifest(arsiv)["rows"] == 4
    _scan(kayit, _deal(), pd.Timestamp("2026-12-15 12:00"), lambda symbols: {}, _model())
    with pytest.raises(headline_archive.Shrunk, match="3 satır yerine 0"):
        headline_log.archive(kayit, arsiv, allow_shrink=2)
    headline_log.archive(kayit, arsiv, allow_shrink=scan_health.load(kayit)["drops"])
    assert list(headline_archive.read_manifest(arsiv)["files"]) == ["haber-olaylari-2024-03.parquet"]
    assert list(headline_archive.read(arsiv)["title"]) == ["Eski onaylı haber"] and headline_archive.verify(arsiv) == []


def test_failure_at_the_first_scan_leaves_the_record_in_place_and_is_retried(tmp_path, monkeypatch):
    start = pd.Timestamp("2026-12-15 08:00")
    _scan(tmp_path, _deal(), start, None, _model())
    before = _stored(tmp_path)
    with monkeypatch.context() as patch:
        patch.setattr(headline_rule, "judge", lambda *args: 1 / 0)
        assert "ZeroDivisionError" in _scan(tmp_path, _deal(), start + pd.Timedelta(hours=4), lambda symbols: {}, _model())["rule"]["error"]
    assert _stored(tmp_path).equals(before) and not (tmp_path / headline_log.WAITING_FILE).exists()
    assert not scan_health.load(tmp_path)["drops"] and len(headline_log.load(tmp_path / headline_log.FILE)) == 3
    _scan(tmp_path, _deal(), start + pd.Timedelta(hours=8), lambda symbols: {}, _model())
    assert _stored(tmp_path).empty and len(_list(tmp_path)) == 3


def test_move_told_by_three_organisations_enters_even_if_a_later_headline_followed():
    event = "20261214-boeing-plunge"
    rows = [row(f"Boeing plunges {k}", event=event, kind="sert_dusus:^GSPC", source=source, day="2026-12-14") for k, source in enumerate("ABC")]
    rows.append(row("Boeing explains", event=event, kind="diger", source="D", day="2026-12-15"))
    assert judge(rows, moment=NOW)[0] == ["Boeing plunges 0"]


def test_second_war_story_of_a_topic_needs_more_organisations_also_within_one_scan():
    rows = [line for day in ("14", "15") for line in story(f"202612{day}-iran-hormuz-blockade", 10, kind="jeopolitik:tehdit",
                                                           title="Iran Hormuz blockade", day=f"2026-12-{day}")]
    assert len(judge(rows, moment=NOW)[0]) == 1


def test_same_move_headline_carried_by_three_organisations_counts_as_three(tmp_path):
    """Ajans haberi: `collect` aynı başlığı bir kez verir, öbür kuruluşlar yalnız kopyalardan bilinir."""
    title = "Boeing shares plunge 12% after order cancellation"
    _scan(tmp_path, {code: [(title, url, day)] for code, [(_, url, day)] in _deal().items()}, pd.Timestamp("2026-12-15 12:00"), lambda symbols: {}, Model(kinds={"boeing": "sert_dusus:^GSPC"}, events={"boeing": "boeing-shares-plunge"}))
    assert list(_stored(tmp_path)["title"]) == [title]


def test_batch_answers_are_judged_from_the_list(tmp_path, monkeypatch):
    """Gerçek taramadaki yol: yeni başlık listede cevabını bekler, cevap gelince karar verilir."""
    from test_causal_wiki_log import Jobs

    monkeypatch.setattr(headline_rule, "ECONOMY_ORGS", 3)
    jobs, live, start = Jobs(), Model(), pd.Timestamp("2026-12-15 12:00")
    first = _scan(tmp_path, _deal(), start, lambda symbols: {}, live, batch=jobs, defer=True)
    assert first["waiting"] == first["batch"]["sent"] == 3 and first["stale"] == 0 and len(_list(tmp_path)) == 3
    jobs.finish("batches/is-1", model=_model())
    done = _scan(tmp_path, _deal(), start + pd.Timedelta(hours=4), lambda symbols: {}, live, batch=jobs, defer=True)
    assert done["batch"]["collected"] == 3 and done["added"] == 1 and live.prompts == []
    assert list(_stored(tmp_path)["title"]) == [DEAL[0]] and _list(tmp_path) == []


def test_sources_whose_headline_was_not_asked_still_count_for_the_event(tmp_path):
    """Ön eleme ilk iki kuruluşun başlığını geçirmez; üçüncüsü gelince olayın kuruluş sayısı üç olmalı."""
    model = Model(kinds={"istanbul": "siyaset:tutuklama"}, events={"istanbul": "istanbul-mayor-arrest"})
    title = "Mayor of Istanbul arrested in dawn raid"
    noise = [(f"Village number{k} celebrates resident{k}", f"https://bir.example/n{k}", "2026-12-15 08:00") for k in range(30)]
    pages = {"bir": [*noise, (title, "https://bir.example/1", "2026-12-15 08:00")], "iki": [(title, "https://iki.example/1", "2026-12-15 08:00")]}
    _scan(tmp_path, pages, pd.Timestamp("2026-12-15 12:00"), lambda symbols: {}, model)
    assert model.prompts == []
    pages["uc"] = [("Istanbul mayor arrested in dawn raid", "https://uc.example/1", "2026-12-15 13:00")]
    _scan(tmp_path, pages, pd.Timestamp("2026-12-15 16:00"), lambda symbols: {}, model)
    _scan(tmp_path, pages, pd.Timestamp("2026-12-15 20:00"), lambda symbols: {}, model)
    rows = headline_log.load(tmp_path / headline_log.WAITING_FILE, headline_log.ALL_COLUMNS)
    assert list(headline_log.breadth(rows, headline_log._traces(tmp_path))) == ["3"] and len(rows) == 1


def test_state_survives_a_scan_without_the_rule(tmp_path):
    _scan(tmp_path, _deal(), pd.Timestamp("2026-12-15 12:00"), lambda symbols: {}, _model())
    state = json.loads((tmp_path / scan_health.FILE).read_text(encoding="utf-8"))["rule"]
    assert [topic["events"] for topic in state["topics"]["topics"]] == [["20261215-boeing-new-deal"]]
    _scan(tmp_path, _deal(), pd.Timestamp("2026-12-15 16:00"), None)
    assert scan_health.load(tmp_path)["rule"] == state


def test_failure_while_judging_keeps_the_new_headlines_and_is_reported(tmp_path, monkeypatch):
    def broken(*args):
        raise RuntimeError("karar yolu bozuk")

    monkeypatch.setattr(headline_rule, "judge", broken)
    summary = _scan(tmp_path, _deal(), pd.Timestamp("2026-12-15 12:00"), lambda symbols: {}, _model())
    assert "karar yolu bozuk" in summary["rule"]["error"] and len(_list(tmp_path)) == 3 and _stored(tmp_path).empty


def test_word_list_that_selects_almost_nothing_sends_every_headline_and_reports_it(tmp_path, monkeypatch):
    monkeypatch.setattr(headline_rule, "worth_asking", lambda rows, pool: [k < 2 for k in range(len(rows))])
    pages = {"bir": [(f"Petrol haberi {k}", f"https://bir.example/{k}", "2026-12-15 09:00") for k in range(50)]}
    summary = _scan(tmp_path, pages, pd.Timestamp("2026-12-15 12:00"), lambda symbols: {})
    assert "yalnız 2" in summary["filter_error"] and summary["not_asked"] == 0 and summary["rule"]["waiting"] == 50


def test_unreadable_word_list_asks_every_headline_and_is_reported(tmp_path, monkeypatch):
    def broken(rows, pool):
        raise ValueError("söz yok")

    monkeypatch.setattr(headline_rule, "worth_asking", broken)
    summary = _scan(tmp_path, _deal(), pd.Timestamp("2026-12-15 12:00"), lambda symbols: {}, _model())
    assert "söz yok" in summary["filter_error"] and len(_list(tmp_path)) == 3


def test_main_turns_the_rule_on_logs_its_counts_and_goes_red_when_it_cannot_run(tmp_path, monkeypatch):
    class Proposer:
        model, last, tokens = "gemini-test", {}, {}

        def __init__(self, keys, **options):
            pass

        def ask(self, prompt, schema=None):
            return "[]"

    given, answers = [], [{"time": "3"}, {"time": "2", "rule": {"removed": 0, "error": "fiyat yok"}},
                          {"time": "1", "not_asked": 70, "rule": {"removed": 9}}]
    monkeypatch.setattr("vela.research.gemini.GeminiProposer", Proposer)
    monkeypatch.setattr(headline_log, "update", lambda folder, ask, **options: given.append(options) or answers.pop())
    assert headline_log.main(["--klasor", str(tmp_path)]) == 0 and given[-1]["prices"] is headline_rule.read_prices
    assert headline_log.main(["--klasor", str(tmp_path)]) == 1

    def broken():
        raise ValueError("söz yok")

    monkeypatch.setattr(headline_rule, "load", broken)
    assert headline_log.main(["--klasor", str(tmp_path)]) == 1 and given[-1]["prices"] is headline_rule.read_prices  # söz listesi bozukken de süzülür
    frame = pd.read_csv(tmp_path / scan_health.RUN_FILE, dtype=str, keep_default_na=False)
    assert list(frame["not_asked"]) == ["70", "", ""] and list(frame["removed"]) == ["9", "0", ""]
    assert list(frame["error"]) == ["", "fiyat yok", "ValueError: söz yok"]
