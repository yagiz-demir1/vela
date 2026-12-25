"""G-785: olay kütüphanesi paketi. Geçmiş olaylar + haber olayları tek dosyada, VIX ortamı ve içerik listesiyle."""

import hashlib
import json

import numpy as np
import pandas as pd
import pytest

from vela.causal import event_pack, events, headline_archive, headline_log, wiki_log
from vela.data import pack, pack_sync
from vela.data import panel as panel_mod

DAYS = pd.bdate_range("2020-01-01", periods=800)


def _panel(seed=0):
    rng = np.random.default_rng(seed)
    n = len(DAYS)
    panel = pd.DataFrame({"close:BZ=F": 100 * np.cumprod(1 + rng.normal(0, 0.01, n)),
                          "close:^VIX": 20 * np.exp(rng.normal(0, 0.05, n))}, index=DAYS)
    rate = np.full(n, 10.0)
    rate[400:] = 12.0  # artırım (400. gün)
    panel["faiz:TRY"] = rate
    return panel


def _news(*items):
    """(tarih, tür[, başlık[, bölge]]) → haber olay kaydı satırları."""
    out = []
    for number, (date, kind, *rest) in enumerate(items):
        title = rest[0] if rest else f"Başlık {number}"
        out.append({"seen_utc": f"{date}T08:00:00Z", "published_utc": f"{date}T07:00:00Z", "date": date,
                    "source": "Ajans", "topic": "siyaset", "region": rest[1] if len(rest) > 1 else "ortadogu",
                    "type": kind, "summary": f"Özet {number}", "title": title, "url": f"https://a.example/{number}",
                    "model": "m", "prompt_version": "1"})
    return pd.DataFrame(out, columns=list(headline_log.COLUMNS))


def _wiki(*items):
    """(gün, tür[, bölge[, konu başlıkları[, önemli]]]) → Wikipedia olay kaydı satırları (G-799)."""
    out = []
    for number, (day, kind, *rest) in enumerate(items):
        out.append({"date": day, "category": "", "topics": rest[1] if len(rest) > 1 else "", "text": f"Madde {number}.",
                    "links": "", "sources": "", "type": kind, "region": rest[0] if rest else "avrupa",
                    "important": rest[2] if len(rest) > 2 else "0", "model": "m", "prompt_version": "2"})
    return pd.DataFrame(out, columns=list(wiki_log.COLUMNS)).astype(str)


def _wiki_rows(library):
    return library[library["source"] == event_pack.WIKI].reset_index(drop=True)


def test_data_events_keep_the_library_columns_and_get_source_and_vix_of_the_previous_day():
    panel = _panel()
    library = event_pack.build(panel)
    assert list(library.columns) == list(event_pack.COLUMNS)
    assert list(library.columns[:len(events.COLUMNS)]) == list(events.COLUMNS)
    assert len(library) == len(events.library(panel)) and set(library["source"]) == {"veri"}
    hike = library[library["type"] == "faiz_artis:TRY"].iloc[0]
    assert hike["date"] == DAYS[400] and hike["headlines"] == 0
    assert hike["vix"] == pytest.approx(panel["close:^VIX"].iloc[399])  # olay gününden önce bilinen kapanış


def test_vix_regime_compares_the_previous_close_with_its_own_past_only():
    panel = _panel()
    vix = np.full(len(DAYS), 15.0)
    vix[:300] = np.linspace(14, 16, 300)
    vix[500:] = 40.0   # 500. günden sonra korku
    vix[700:] = 5.0    # sonra hiç görülmemiş sakinlik
    panel["close:^VIX"] = vix
    context = event_pack.vix_context(panel, DAYS)
    assert context["vix_regime"].iloc[100] == ""  # bir yıllık geçmiş yok: rejim söylenmez
    assert context["vix_regime"].iloc[500] != event_pack.STRESSED  # sıçrama günü henüz bilinmiyor (önceki kapanış)
    assert context["vix_regime"].iloc[501] == event_pack.STRESSED
    assert context["vix_regime"].iloc[701] == event_pack.CALM
    assert set(context["vix_regime"]) <= {"", event_pack.CALM, event_pack.NORMAL, event_pack.STRESSED}
    cut = event_pack.vix_context(panel.iloc[:600], DAYS[:600])  # gelecek silinince geçmiş satırlar değişmez
    pd.testing.assert_frame_equal(cut, context.iloc[:600])


def test_past_rows_do_not_change_when_later_days_are_added():
    panel = _panel()
    full, cut = event_pack.build(panel), event_pack.build(panel.iloc[:600])
    past = full[full["date"] <= DAYS[598]].reset_index(drop=True)  # son günün "sabit" hükmü ertesi günü bekler
    pd.testing.assert_frame_equal(past, cut[cut["date"] <= DAYS[598]].reset_index(drop=True))


def test_headlines_become_one_event_per_business_day_and_type():
    panel = _panel()
    saturday = "2021-03-06"
    assert pd.Timestamp(saturday).dayofweek == 5
    news = _news((saturday, "jeopolitik:catisma_ortadogu", "Saldırı haberi"),
                 ("2021-03-08", "jeopolitik:catisma_ortadogu", "Aynı olayın başka başlığı"),
                 ("2021-03-08", "jeopolitik:catisma_ortadogu", "Üçüncü başlık", "tr"),
                 ("2021-03-09", events.OTHER, "Listede karşılığı yok"),
                 ("2021-03-09", "uydurma:tur", "Katalogda olmayan tür"),
                 ("bozuk", "siyaset:secim", "Tarihi okunamayan"))
    library = event_pack.build(panel, news)
    rows = library[library["source"] == "haber"]
    assert len(rows) == 1  # cumartesi pazartesiye düşer; aynı gün aynı tür tek olay
    row = rows.iloc[0]
    assert row["date"] == pd.Timestamp("2021-03-08") and row["type"] == "jeopolitik:catisma_ortadogu"
    assert row["headlines"] == 3 and row["size"] == 3.0 and row["region"] == "ortadogu"
    assert row["group"] == "jeopolitik" and row["subject"] == "catisma_ortadogu"
    assert row["title"] == events.GEOPOLITICS["catisma_ortadogu"]
    assert row["vix"] == pytest.approx(panel["close:^VIX"].loc["2021-03-05"])


def test_headlines_of_one_event_count_once_on_its_first_day_with_the_majority_type():
    """G-792: olay kimliği taşıyan başlıklar tek olaydır: ardıl günlerin başlıkları yeni olay günü açmaz, farklı yazılmış
    tür çoğunluğa uyar. Kimliksiz başlık eskisi gibi kendi gününde sayılır."""
    news = _news(("2021-03-08", "afet:kaza", "Patlama"), ("2021-03-09", "afet:kaza", "Ölü sayısı arttı"),
                 ("2021-03-09", "jeopolitik:tehdit", "Sabotaj şüphesi"), ("2021-03-10", "afet:kaza", "Başka bir kaza"))
    news["event"] = ["20210308-fabrika-patlamasi"] * 3 + [""]
    found = event_pack.headline_events(news)
    assert {(str(row.date.date()), row.type): row.headlines for row in found.itertuples()} == {
        ("2021-03-08", "afet:kaza"): 3, ("2021-03-10", "afet:kaza"): 1}
    months = pd.concat([news.iloc[:2], news.iloc[2:].reset_index(drop=True)])  # aylık dosyalar: sıra numarası yinelenir
    assert len(event_pack.headline_events(months)) == 2


def test_a_story_longer_than_a_week_does_not_open_a_second_event_day():
    """G-1384: kayıt olayı 7 günde kapatıp aynı anahtarla yeni kimlik açar; haber sürüyorsa kütüphanede tek olaydır."""
    news = _news(("2020-03-02", "afet:kaza"), ("2020-03-09", "afet:kaza"), ("2020-03-10", "afet:kaza"),
                 ("2020-03-17", "afet:kaza"), ("2020-03-18", "afet:kaza"), ("2020-04-15", "afet:kaza"))
    news["event"] = ["20200302-x-blast"] * 2 + ["20200310-x-blast"] * 2 + ["20200318-x-blast", "20200415-x-blast"]
    rows = event_pack.headline_events(news)
    assert list(rows["date"]) == [pd.Timestamp("2020-03-02"), pd.Timestamp("2020-04-15")]  # aradan zaman geçince yeni olay
    assert list(rows["headlines"]) == [5, 1]
    other = news.assign(event=["20200302-x-blast"] * 2 + ["20200310-y-blast"] * 2 + ["", ""])
    assert pd.Timestamp("2020-03-10") in set(event_pack.headline_events(other)["date"])  # başka anahtar başka olay


def test_headline_without_a_region_still_becomes_an_event():
    news = _news(("2021-03-08", "siyaset:secim"), ("2021-03-09", "siyaset:secim"))
    news["region"] = news["region"].astype(object)
    news.loc[0, "region"] = None
    rows = event_pack.headline_events(news)
    assert list(rows["region"]) == ["", "ortadogu"] and list(rows["headlines"]) == [1, 1]


def test_headline_on_a_data_event_day_confirms_it_instead_of_adding_a_row():
    panel = _panel()
    day = DAYS[400].strftime("%Y-%m-%d")
    library = event_pack.build(panel, _news((day, "faiz_artis:TRY", "Merkez faiz artırdı", "tr")))
    rows = library[(library["type"] == "faiz_artis:TRY") & (library["date"] == DAYS[400])]
    assert len(rows) == 1 and rows.iloc[0]["source"] == "veri" and rows.iloc[0]["headlines"] == 1
    assert len(library) == len(events.library(panel))


def test_headline_after_the_last_table_day_is_kept_with_the_last_known_vix():
    panel = _panel()
    later = (DAYS[-1] + pd.offsets.BDay(3)).strftime("%Y-%m-%d")
    row = event_pack.build(panel, _news((later, "siyaset:secim"))).iloc[-1]
    assert row["source"] == "haber" and row["date"] == pd.Timestamp(later)
    assert row["vix"] == pytest.approx(panel["close:^VIX"].iloc[-1])


def test_quiet_fear_days_are_vix_spikes_without_any_news_or_geopolitical_event():
    panel = _panel()
    spikes = [DAYS[300], DAYS[350], DAYS[420]]
    for day in spikes:
        panel.loc[day:, "close:^VIX"] *= 1.6
    news = _news((DAYS[300].strftime("%Y-%m-%d"), "jeopolitik:catisma_ortadogu"),  # aynı gün haber var
                 (DAYS[349].strftime("%Y-%m-%d"), "sirket:birlesme"))             # bir iş günü önce haber var
    library = event_pack.build(panel, news)
    assert set(spikes) <= set(library[library["type"] == "sert_yukselis:^VIX"]["date"])
    quiet = event_pack.quiet_fear_days(library)
    assert DAYS[420] in quiet and DAYS[300] not in quiet and DAYS[350] not in quiet
    assert set(quiet) <= set(library[library["type"] == "sert_yukselis:^VIX"]["date"])
    assert DAYS[300] in event_pack.quiet_fear_days(event_pack.build(panel))  # haber yoksa o gün de sessiz


def test_write_makes_a_checked_file_and_skips_unchanged_content(tmp_path):
    library = event_pack.build(_panel(), _news(("2021-03-08", "siyaset:secim")))
    assert event_pack.write(tmp_path, library, now="2026-12-13 22:40") == [event_pack.FILE, event_pack.MANIFEST]
    manifest = json.loads((tmp_path / event_pack.MANIFEST).read_text(encoding="utf-8"))
    raw = (tmp_path / event_pack.FILE).read_bytes()
    entry = manifest["files"][event_pack.FILE]
    assert entry["sha256"] == hashlib.sha256(raw).hexdigest() and entry["bytes"] == len(raw)
    assert manifest["rows"] == entry["rows"] == len(library) and manifest["date"] == "2026-12-13"
    assert manifest["sources"] == {"haber": 1, "veri": len(library) - 1}
    assert manifest["first"] == library["date"].min().strftime("%Y-%m-%d")
    assert manifest["vix"]["spikes"] == int((library["type"] == "sert_yukselis:^VIX").sum())
    assert manifest["vix"]["quiet"] == len(event_pack.quiet_fear_days(library))
    pd.testing.assert_frame_equal(event_pack.read(tmp_path), library)
    stamp = (tmp_path / event_pack.FILE).stat().st_mtime_ns
    assert event_pack.write(tmp_path, library) == []  # aynı içerik: yazılmaz, yüklenmez
    assert (tmp_path / event_pack.FILE).stat().st_mtime_ns == stamp
    (tmp_path / event_pack.FILE).unlink()  # GitHub makinesinde sadece içerik listesi var: yine yazılmaz
    assert event_pack.write(tmp_path, library) == []
    assert event_pack.write(tmp_path, library.iloc[:-1]) == [event_pack.FILE, event_pack.MANIFEST]


def test_read_refuses_a_file_whose_hash_does_not_match(tmp_path):
    assert event_pack.read(tmp_path).empty and list(event_pack.read(tmp_path).columns) == list(event_pack.COLUMNS)
    event_pack.write(tmp_path, event_pack.build(_panel()))
    with (tmp_path / event_pack.FILE).open("ab") as handle:
        handle.write(b"x")
    with pytest.raises(headline_archive.Corrupt):
        event_pack.read(tmp_path)


def test_the_app_downloads_the_library_with_the_data_pack(tmp_path):
    remote, local = tmp_path / "uzak", tmp_path / "yerel"
    library = event_pack.build(_panel())
    event_pack.write(remote, library)
    (remote / pack.MANIFEST).write_text(json.dumps({"version": 1, "files": {}}), encoding="utf-8")
    assert event_pack.MANIFEST.endswith("-" + pack.MANIFEST)

    def get(url, secret, accept):
        if url == pack_sync.RELEASE_URL:
            return json.dumps({"assets": [{"name": p.name, "url": f"asset:{p.name}"} for p in remote.iterdir()]}).encode()
        return (remote / url.removeprefix("asset:")).read_bytes()

    state = pack_sync.sync(local, get=get, secret="anahtar", force=True)
    assert not state.get("error") and len(event_pack.read(local)) == len(library)


def test_command_line_builds_the_package_from_the_table_and_the_headline_archive(tmp_path, capsys):
    panel = _panel()
    panel_mod.write(panel, tmp_path / "hizali.parquet")
    news = _news(("2021-03-08", "siyaset:secim"), ("2021-03-09", "jeopolitik:catisma", "Önemsiz bulunan başlık"))
    headline_archive.add(tmp_path / "arsiv", news.assign(important=["1", "0"]))  # önemsiz başlık olay sayılmaz
    code = event_pack.main(["--tablo", str(tmp_path / "hizali.parquet"), "--haber", str(tmp_path / "arsiv"),
                            "--cikti", str(tmp_path / "paket")])
    out = json.loads(capsys.readouterr().out)
    assert code == 0 and out["written"] == [event_pack.FILE, event_pack.MANIFEST]
    assert out["rows"] == len(events.library(panel)) + 1 and out["sources"]["haber"] == 1
    assert len(event_pack.read(tmp_path / "paket")) == out["rows"]
    assert event_pack.main(["--tablo", str(tmp_path / "hizali.parquet"), "--cikti", str(tmp_path / "bos")]) == 0
    assert event_pack.main(["--tablo", str(tmp_path / "yok.parquet"), "--cikti", str(tmp_path / "paket")]) == 1


def test_one_year_of_daily_headline_events_stays_small(tmp_path):
    """Boyut sınırı: 27 yıllık tablo olayı ölçeğinde (~10 bin satır) + bir yıl haber olayı tek dosyada < 1 MB."""
    panel = _panel()
    types = [row["type"] for row in events.catalog() if row["group"] in ("jeopolitik", "sirket")]
    days = pd.bdate_range("2021-01-01", periods=260)
    news = _news(*[(day.strftime("%Y-%m-%d"), types[(i * 7 + k) % len(types)], f"Başlık {i} {k}")
                   for i, day in enumerate(days) for k in range(40)])
    library = event_pack.build(panel, news)
    assert (library["source"] == "haber").sum() > 5000
    event_pack.write(tmp_path, library)
    assert (tmp_path / event_pack.FILE).stat().st_size < 1_000_000


# --- G-799: Wikipedia olay kaydı ---------------------------------------------------------------------------------------


def test_wikipedia_items_make_one_event_per_day_type_and_region_whatever_their_importance():
    items = _wiki(("2021-03-09", "siyaset:darbe", "asya"), ("2021-03-09", "siyaset:darbe", "asya", "", "1"),
                  ("2021-03-09", "siyaset:darbe", "avrupa"),
                  ("2021-03-09", "diger", "asya"), ("2021-03-09", events.UNSURE, "asya"),  # olay değil
                  ("2021-03-09", "", ""), ("2021-03-09", "yok:boyle", "asya"))              # elenmiş, bilinmeyen
    rows = event_pack.wiki_events(items)
    assert list(rows.columns) == [c for c in event_pack.COLUMNS if not c.startswith("vix")]
    assert len(rows) == 2 and set(rows["region"]) == {"asya", "avrupa"}
    asia = rows[rows["region"] == "asya"].iloc[0]
    assert asia["date"] == pd.Timestamp("2021-03-09") and asia["size"] == 2 and asia["headlines"] == 0
    assert asia["source"] == event_pack.WIKI and asia["group"] == "siyaset" and asia["subject"] == "darbe"
    assert asia["title"] == {row["type"]: row["title"] for row in events.catalog()}["siyaset:darbe"]


def test_consecutive_days_under_one_topic_header_are_one_event_on_their_first_day():
    war, other = "Gaza war > Siege", "Strike at port"
    rows = event_pack.wiki_events(_wiki(
        ("2021-03-09", "jeopolitik:catisma", "ortadogu", war), ("2021-03-10", "jeopolitik:catisma", "ortadogu", war),
        ("2021-03-11", "jeopolitik:catisma", "ortadogu", war),            # 9–11 Mart: tek olay (9 Mart)
        ("2021-03-15", "jeopolitik:catisma", "ortadogu", war),            # 12 Mart boş: yeni olay
        ("2021-03-16", "jeopolitik:catisma", "ortadogu", war),
        ("2021-03-16", "jeopolitik:catisma", "ortadogu", other),          # aynı gün başka konu: yeni olay
        ("2021-03-17", "jeopolitik:catisma", "asya", war),                # başka bölge: ayrı olay
        ("2021-03-09", "afet:kaza", "asya"), ("2021-03-10", "afet:kaza", "asya")))  # başlıksız: her gün ayrı
    days = lambda kind, region: list(rows[(rows["type"] == kind) & (rows["region"] == region)]["date"])  # noqa: E731
    assert days("jeopolitik:catisma", "ortadogu") == [pd.Timestamp(d) for d in ("2021-03-09", "2021-03-15", "2021-03-16")]
    assert days("jeopolitik:catisma", "asya") == [pd.Timestamp("2021-03-17")]
    assert days("afet:kaza", "asya") == [pd.Timestamp("2021-03-09"), pd.Timestamp("2021-03-10")]
    assert rows.loc[(rows["region"] == "ortadogu") & (rows["date"] == "2021-03-16"), "size"].iloc[0] == 2


def test_weekend_items_move_to_monday_and_friday_to_monday_is_consecutive():
    rows = event_pack.wiki_events(_wiki(
        ("2021-03-13", "siyaset:secim", "avrupa"),                                   # cumartesi → pazartesi
        ("2021-03-19", "siyaset:protesto", "abd", "Unrest"), ("2021-03-21", "siyaset:protesto", "abd", "Unrest")))
    assert list(rows[rows["type"] == "siyaset:secim"]["date"]) == [pd.Timestamp("2021-03-15")]
    assert list(rows[rows["type"] == "siyaset:protesto"]["date"]) == [pd.Timestamp("2021-03-19")]  # cuma + pazar → tek


def test_wikipedia_events_stand_beside_table_and_news_events_without_merging_into_them():
    panel = _panel()
    hike = DAYS[400].strftime("%Y-%m-%d")
    library = event_pack.build(panel, _news((hike, "siyaset:secim")),
                               _wiki((hike, "faiz_artis:TRY", "tr"), (hike, "siyaset:secim", "tr")))
    same = library[(library["date"] == DAYS[400]) & (library["type"] == "faiz_artis:TRY")]
    assert set(same["source"]) == {event_pack.DATA, event_pack.WIKI} and same["headlines"].max() == 0
    election = library[(library["date"] == DAYS[400]) & (library["type"] == "siyaset:secim")]
    assert set(election["source"]) == {event_pack.NEWS, event_pack.WIKI}
    wiki = _wiki_rows(library)
    assert len(wiki) == 2 and wiki["vix"].notna().all()
    assert library.equals(event_pack.build(panel, _news((hike, "siyaset:secim")), _wiki(
        (hike, "siyaset:secim", "tr"), (hike, "faiz_artis:TRY", "tr"))))  # sıra satırların sırasına bağlı değil


def test_wikipedia_events_do_not_explain_quiet_fear_days():
    """Korku günü denetimi haber kaydının kaçırdığı olayı arar; Wikipedia hemen her gün bir çatışma maddesi taşır."""
    panel = _panel()
    panel.loc[DAYS[420]:, "close:^VIX"] *= 1.6
    wiki = _wiki((DAYS[420].strftime("%Y-%m-%d"), "jeopolitik:catisma", "ortadogu"))
    library = event_pack.build(panel, None, wiki)
    assert len(_wiki_rows(library)) == 1 and DAYS[420] in event_pack.quiet_fear_days(library)


def _wiki_record(folder, items):
    wiki_log._store(folder, wiki_log.read_manifest(folder), items.to_dict("records"))


def test_command_line_adds_the_wikipedia_record_and_goes_on_without_it_when_it_is_missing_or_broken(tmp_path, capsys):
    panel = _panel()
    panel_mod.write(panel, tmp_path / "hizali.parquet")
    (tmp_path / "wiki").mkdir()
    _wiki_record(tmp_path / "wiki", _wiki(("2021-03-09", "siyaset:darbe", "asya"), ("2021-03-10", "diger", "asya"),
                                          ("2022-05-03", "afet:dogal", "asya")))
    args = ["--tablo", str(tmp_path / "hizali.parquet"), "--cikti", str(tmp_path / "paket")]
    assert event_pack.main([*args, "--wiki", str(tmp_path / "wiki")]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["sources"][event_pack.WIKI] == 2 and out["wiki"] == {"items": 3, "events": 2}
    assert len(_wiki_rows(event_pack.read(tmp_path / "paket"))) == 2
    assert event_pack.main([*args, "--wiki", str(tmp_path / "yok")]) == 0  # kayıt yok: bu türler olmadan
    out = json.loads(capsys.readouterr().out)
    assert event_pack.WIKI not in out["sources"] and out["wiki"] == {"items": 0, "events": 0}
    year = tmp_path / "wiki" / wiki_log.year_file(2022)
    year.write_bytes(year.read_bytes() + b"x")  # özeti tutmuyor
    assert event_pack.main([*args, "--wiki", str(tmp_path / "wiki")]) == 0
    out = json.loads(capsys.readouterr().out)
    assert event_pack.WIKI not in out["sources"] and "Corrupt" in out["wiki"]["error"]
    assert out["rows"] == len(events.library(panel)) and len(event_pack.read(tmp_path / "paket")) == out["rows"]


def test_twenty_years_of_wikipedia_events_stay_small(tmp_path):
    """Boyut: gerçek kayıt (2005–2026) yaklaşık 57 bin olay verir; tablo olaylarıyla tek dosyada 2 MB'ın altında."""
    rng = np.random.default_rng(1)
    kinds = [row["type"] for row in events.news_catalog() if ":" in row["type"]][:30]
    regions = list(headline_log.REGIONS)
    days = pd.bdate_range("2005-01-03", "2026-12-17")
    picked = rng.choice(len(days), 60_000)
    items = _wiki(*[(days[i].strftime("%Y-%m-%d"), kinds[rng.integers(len(kinds))], regions[rng.integers(len(regions))])
                    for i in picked])
    library = event_pack.build(_panel(), None, items)
    assert len(_wiki_rows(library)) > 50_000
    event_pack.write(tmp_path, library)
    assert (tmp_path / event_pack.FILE).stat().st_size < 2_000_000
