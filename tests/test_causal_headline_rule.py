"""G-1980…G-1982: haber arşivinde piyasayı oynatan ve geniş yazılan ekonomi, şirket haberi kalır; olay başına tek satır."""

import json

import numpy as np
import pandas as pd
import pytest
from test_causal_headline_log import Model, _all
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


def settle(rows, prices, *, state=None, moment=MOMENT, orgs=None):
    """→ (kalan başlıklar, durum, sayılar). `prices`: sembol → kapanışlar; `orgs` verilmezse satırlardan sayılır."""
    frame = pd.DataFrame(rows)
    count = headline_log.breadth(frame) if orgs is None else pd.Series(str(orgs), index=frame.index)
    asked = []

    def read(symbols):
        asked.extend(symbols)
        return {symbol: prices[symbol] for symbol in symbols if symbol in prices}

    drop, state, counts = headline_rule.settle(frame, count, state or {"since": SINCE, "kept": {}}, moment, read)
    return list(frame.drop(index=drop)["title"]), state, {**counts, "asked": asked}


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


# ---------- 2. adım: iki kapanış sonra ----------


def test_company_story_stays_only_when_its_stock_moved():
    story = [row("Boeing yöneticisinin skandalı büyüyor", event="20261215-boeing", kind="diger")]
    assert settle(story, {"BA": closes(0.03)})[0] == ["Boeing yöneticisinin skandalı büyüyor"]
    assert settle(story, {"BA": closes(-0.03)})[0] == ["Boeing yöneticisinin skandalı büyüyor"]
    left, _, counts = settle(story, {"BA": closes()})
    assert left == [] and counts["settled"] == counts["removed"] == 1 and counts["kept"] == 0


def test_market_move_keeps_only_stories_that_three_organisations_wrote():
    story = [row(f"Seçim sonucu {name}", event="20261215-secim", source=name) for name in "ABC"]
    assert len(settle(story, {"^GSPC": closes(0.03)})[0]) == 1
    assert settle(story[:2], {"^GSPC": closes(0.03)})[0] == []  # borsanın oynadığı gün her haber kalmasın
    assert settle(story, {"^GSPC": closes()})[0] == []


@pytest.mark.parametrize("kind, stays", [("enflasyon_yukari:us", True), ("enerji:arz", True), ("sirket:birlesme", True),
                                         ("ticaret:tarife", True), ("siyaset:secim", False), ("jeopolitik:catisma", False)])
def test_widely_written_economy_and_company_stories_stay_without_a_move(kind, stays):
    calm = {symbol: closes() for symbol in ("^GSPC", "BZ=F", "GC=F")}
    story = [row(f"Haber {name}", event="20261215-x", kind=kind, source=name) for name in "ABC"]
    assert len(settle(story, calm)[0]) == int(stays)
    assert settle(story[:2], calm)[0] == []


def test_commodity_body_and_official_economy_news_stay_when_their_market_moved():
    body = [row("IEA sees record oil surplus", kind="yorum:beklenti", important="0", region="dunya")]
    calm = {"^GSPC": closes(), "GC=F": closes()}
    assert settle(body, {**calm, "BZ=F": closes(0.03)})[0] and not settle(body, {**calm, "BZ=F": closes()})[0]
    fed = [row("FOMC statement", kind="politika:merkez_bankasi", source=news.SOURCES["fed"].title)]
    assert settle(fed, {"^GSPC": closes(0.03)})[0] and not settle(fed, {"^GSPC": closes()})[0]


def test_one_row_per_event_is_the_first_important_one_of_the_day_that_moved():
    story = [row("Boeing yarın", event="e", day="2026-12-14", seen="2026-12-14T09:00:00Z"),
             row("Boeing önemsiz", event="e", important="0", seen="2026-12-15T08:00:00Z"),
             row("Boeing geç", event="e", source="B", seen="2026-12-15T12:00:00Z"),
             row("Boeing ilk", event="e", source="C", seen="2026-12-15T09:00:00Z")]
    left, state, counts = settle(story, {"BA": closes(0.05, "2026-12-16")})  # yalnız 15'inin iki kapanışı içinde
    assert left == ["Boeing ilk"] and counts["removed"] == 3
    assert state["kept"] == {"2026-12-15T09:00:00Z boeing ilk": ["e", DAY]}


def test_event_waits_for_two_closes_and_for_a_missing_price():
    story = [row("Boeing haberi", event="e")]
    left, _, counts = settle(story, {"BA": closes()}, moment=pd.Timestamp("2026-12-16 23:00"))
    assert left and counts["settled"] == 0 and counts["asked"] == []  # ikinci kapanış henüz yok
    left, _, counts = settle(story, {})
    assert left and counts["no_price"] == 1 and counts["settled"] == 0  # fiyat alınamadı: silinmez
    left, _, counts = settle(story, {"BA": closes(days=DAYS[DAYS <= DAY])})  # tatil: ikinci kapanış yok
    assert left and counts["no_price"] == 1
    friday = [row("Boeing cuma", event="f", day="2026-12-18")]  # cuma ve pazartesi kapanışı beklenir
    assert settle(friday, {}, moment=pd.Timestamp("2026-12-21 23:00"))[2]["asked"] == []
    assert settle(friday, {}, moment=pd.Timestamp("2026-12-22 01:00"))[2]["asked"] == ["BA"]


def test_waiting_marked_and_very_old_rows_are_never_removed():
    rows = [row("Boeing bekleyen", prompt_version=headline_log.WAITING, type=""), row("Boeing elenen", model=prefilter.MARK), row("Boeing yeni")]
    assert settle(rows, {"BA": closes()})[0] == ["Boeing bekleyen", "Boeing elenen"]
    late = MOMENT + pd.Timedelta(days=headline_rule.JUDGE_DAYS + 1)  # bu kadar bekleyen satır artık karara bağlanmaz
    assert settle([rows[-1]], {"BA": closes()}, moment=late)[0] == ["Boeing yeni"]


def test_stored_rows_from_before_the_rule_are_cleaned_by_the_same_rule():
    """Yağız 27.12: arşivde duranlardan kurala uymayanlar da çıksın."""
    old = {"day": "2026-12-11", "seen": "2026-12-11T10:00:00Z"}
    rows = [row("Boeing oynattı", event="a", **old), row("Boeing'in ikinci başlığı", event="a", source="B", **old),
            row("Oracle durgun", event="b", **old), row("Nike önemsiz", important="0", **old),
            row("Nike elenen", model=prefilter.MARK, type="", important="0", **old),
            row("Oracle yeni önemsiz", important="0", event="c")]
    prices = {"BA": closes(0.05, "2026-12-11"), "ORCL": closes(), "NKE": closes(0.05, "2026-12-11")}
    left, state, counts = settle(rows, prices)
    assert left == ["Boeing oynattı"] and counts["removed"] == 5 and "NKE" not in counts["asked"]


def test_later_headlines_of_a_settled_event_stay_only_if_the_price_moved_again():
    first = [row(f"Boeing anlaşması {name}", event="e", kind="sirket:sozlesme", source=name) for name in "ABC"]
    left, state, _ = settle(first, {"BA": closes()})
    assert left == ["Boeing anlaşması A"]
    calm, days = {"BA": closes(days=pd.bdate_range("2026-08-03", periods=105))}, pd.Timestamp("2026-12-22 12:00")
    moved = {"BA": closes(0.05, "2026-12-18", pd.bdate_range("2026-08-03", periods=105))}
    late = [first[0], row("Boeing geç toplanan", event="e", source="D"),  # ölçülen iki kapanışın içindeki başlıklar
            row("Boeing ertesi gün", event="e", day="2026-12-16", kind="sirket:sozlesme", source="E"),
            row("Boeing iki gün sonra", event="e", day="2026-12-17", kind="sirket:sozlesme", source="F")]
    assert settle(late, calm, state=state, orgs=6, moment=days)[0] == ["Boeing anlaşması A"]
    left, again, _ = settle(late, moved, state=state, orgs=6, moment=days)
    assert left == ["Boeing anlaşması A", "Boeing iki gün sonra"] and len(again["kept"]) == 2
    assert settle([late[0], late[3]], calm, state=again, orgs=6, moment=days)[0] == left  # verilen karar geri alınmaz


def test_new_row_with_the_title_of_a_kept_row_is_judged_on_its_own():
    old = row("FOMC statement", kind="politika:merkez_bankasi", source=news.SOURCES["fed"].title, day="2026-12-10")
    state = settle([old], {"^GSPC": closes(0.05, "2026-12-10")}, state={"since": "2026-12-01T00:00:00Z", "kept": {}})[1]
    assert len(state["kept"]) == 1
    again = {**old, "date": DAY, "seen_utc": f"{DAY}T19:00:00Z"}
    assert settle([again], {"^GSPC": closes()}, state=state)[0] == []


def test_important_headline_over_the_cap_is_judged_by_its_price_after_the_rule_started():
    over = [row("Boeing sınıra takılan", kind="sirket:sozlesme", important="0")]
    assert settle(over, {"BA": closes(0.05)})[0] == ["Boeing sınıra takılan"] and settle(over, {"BA": closes()})[0] == []


def test_dollar_index_counts_as_a_market_and_a_share_without_history_is_not_removed():
    story = [row(f"Dolar endeksi sert düştü {name}", event="d", kind="sert_dusus:DX-Y.NYB", source=name) for name in "ABC"]
    assert settle(story[:1], {"DX-Y.NYB": closes(0.05)})[0] == [] and settle(story, {"DX-Y.NYB": closes(0.05)})[0]
    left, _, counts = settle([row("Boeing haberi")], {"BA": closes(days=DAYS[-40:])})  # normali ölçecek geçmişi yok
    assert left and counts["no_price"] == 1


def test_most_prices_unreadable_is_reported():
    names = ("Boeing", "Oracle", "Nike", "Tesla", "Netflix", "Pfizer")
    rows = [row(f"{name} haberi", event=name) for name in names]
    assert "6 sembolün 6" in settle(rows, {})[2]["error"]
    assert "error" not in settle(rows[:3], {})[2]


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


def _scan(folder, pages, when, prices, model=None):
    feeds = tuple(news.Source(code, title, "US", url=f"https://{code}.example/rss") for code, title in (("bir", "Bir"), ("iki", "İki"), ("uc", "Üç")))
    return headline_log.update(folder, model or Model(kinds={"boeing": "sirket:sozlesme"}), today=when, feeds=feeds, discard=True, prices=prices,
                               fetch=lambda url: _feed(*pages.get(url.split("/")[2].split(".")[0], ())))


def test_scan_does_not_ask_or_store_unrelated_headlines_and_removes_quiet_events_after_two_closes(tmp_path):
    kayit, arsiv = tmp_path / "kayit", tmp_path / "arsiv"
    start = pd.Timestamp("2026-12-15 12:00")
    pages = {"bir": [("Boeing yeni anlaşma imzaladı", "https://bir.example/1", "2026-12-15 09:00"),
                     ("Fed faizi artırdı", "https://bir.example/2", "2026-12-15 09:00"),
                     ("Kayıp çocuk ormanda bulundu", "https://bir.example/3", "2026-12-15 09:00")]}
    model = Model(kinds={"boeing": "sirket:sozlesme"}, events={"boeing": "boeing-new-deal", "fed": "fed-rate-hike"})
    before = headline_log.update(kayit, model, today=start - pd.Timedelta(hours=8), feeds=(news.Source("bir", "Bir", "US", url="https://bir.example/rss"),),
                                 fetch=lambda url: _feed(("Boeing hissesi sert düştü", "https://bir.example/0", "2026-12-14 20:00")), discard=True)
    assert "rule" not in before and "not_asked" not in before  # kural kapalıyken eski davranış
    first = _scan(kayit, pages, start, lambda symbols: {}, model)
    assert first["not_asked"] == 1 and first["stored"] == 2 and "Kayıp" not in model.prompts[-1]
    assert first["rule"] == {"settled": 0, "kept": 0, "removed": 0, "no_price": 0}
    assert _scan(kayit, pages, start + pd.Timedelta(hours=4), lambda symbols: {}, model)["new"] == 0  # yeniden sorulmaz
    headline_log.archive(kayit, arsiv, allow_shrink=0)
    prices = {"BA": closes(0.05, "2026-12-14"), "^GSPC": closes(), "GC=F": closes()}
    done = _scan(kayit, pages, pd.Timestamp("2026-12-17 12:00"), lambda symbols: prices, model)
    assert done["rule"]["removed"] == 2 and list(_all(kayit)["title"]) == ["Boeing hissesi sert düştü"]
    assert list(headline_log.load(kayit / headline_log.FILE)["title"]) == ["Boeing hissesi sert düştü"]
    assert list(headline_log.load(kayit / headline_log.RECENT_FILE)["title"]) == ["Boeing hissesi sert düştü"]
    traces = (kayit / headline_log.TRACE_FILE).read_text(encoding="utf-8")
    assert "boeing-new-deal" in traces and "imzaladı" not in traces
    drops = scan_health.load(kayit)["drops"]
    assert drops == 2 and headline_log.archive(kayit, arsiv, allow_shrink=drops)
    assert headline_archive.read_manifest(arsiv)["rows"] == 1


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
    rows = _all(tmp_path)
    assert list(headline_log.breadth(rows, headline_log._traces(tmp_path))) == ["3"] and len(rows) == 1


def test_scan_remembers_when_the_rule_started_and_what_it_kept(tmp_path):
    pages = {"bir": [("Boeing yeni anlaşma imzaladı", "https://bir.example/1", "2026-12-15 09:00")]}
    start = pd.Timestamp("2026-12-15 12:00")
    _scan(tmp_path, pages, start, lambda symbols: {})
    assert scan_health.load(tmp_path)["rule"] == {"since": "2026-12-15T12:00:00Z", "kept": {}}
    assert _scan(tmp_path, pages, pd.Timestamp("2026-12-17 12:00"), lambda symbols: {"BA": closes(0.05)})["rule"]["kept"] == 1
    state = json.loads((tmp_path / scan_health.FILE).read_text(encoding="utf-8"))["rule"]
    assert state["since"] == "2026-12-15T12:00:00Z" and list(state["kept"]) == ["2026-12-15T12:00:00Z boeing yeni anlasma imzaladi"]
    headline_log.update(tmp_path, Model(), today=pd.Timestamp("2026-12-17 16:00"), fetch=lambda url: _feed(*pages["bir"]),
                        feeds=(news.Source("bir", "Bir", "US", url="https://bir.example/rss"),))  # kuralsız tarama durumu silmez
    assert scan_health.load(tmp_path)["rule"] == state


def test_failure_while_judging_keeps_the_new_headlines_and_is_reported(tmp_path):
    pages = {"bir": [("Boeing yeni anlaşma imzaladı", "https://bir.example/1", "2026-12-15 09:00")]}
    _scan(tmp_path, pages, pd.Timestamp("2026-12-15 12:00"), lambda symbols: {})
    pages["bir"].append(("Fed faizi artırdı", "https://bir.example/2", "2026-12-17 09:00"))

    def broken(symbols):
        raise RuntimeError("fiyat yolu bozuk")

    summary = _scan(tmp_path, pages, pd.Timestamp("2026-12-17 12:00"), broken)
    assert "fiyat yolu bozuk" in summary["rule"]["error"] and summary["stored"] == 1 and len(_all(tmp_path)) == 2


def test_word_list_that_selects_almost_nothing_sends_every_headline_and_reports_it(tmp_path, monkeypatch):
    monkeypatch.setattr(headline_rule, "worth_asking", lambda rows, pool: [k < 2 for k in range(len(rows))])
    pages = {"bir": [(f"Petrol haberi {k}", f"https://bir.example/{k}", "2026-12-15 09:00") for k in range(50)]}
    summary = _scan(tmp_path, pages, pd.Timestamp("2026-12-15 12:00"), lambda symbols: {})
    assert "yalnız 2" in summary["filter_error"] and summary["not_asked"] == 0 and summary["stored"] == 50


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
    assert headline_log.main(["--klasor", str(tmp_path)]) == 1 and given[-1]["prices"] is None
    frame = pd.read_csv(tmp_path / scan_health.RUN_FILE, dtype=str, keep_default_na=False)
    assert list(frame["not_asked"]) == ["70", "", ""] and list(frame["removed"]) == ["9", "0", ""]
    assert list(frame["error"]) == ["", "fiyat yok", "ValueError: söz yok"]
