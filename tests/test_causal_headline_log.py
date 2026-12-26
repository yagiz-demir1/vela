"""G-780: haber olay kaydı. RSS başlıkları bir kez sınıflanır, önemliler kayda eklenir; model ve istem sürümü saklanır."""

import io
import json
import re

import pandas as pd
import pytest
from test_causal_headlines import FEEDS, NOW, _feed, _fetch

from vela.causal import events, headline_log, headlines
from vela.data import news


class Model:
    """Sahte Gemini: her başlığa bir satır döner. "Fed" geçen faiz artırımı, "Petrol" geçen petrol düşüşüdür (önemli);
    diğerleri önemsizdir. `skip`: başlığında bu kelime geçenlere satır dönmez; `answer`: sabit cevap; `cut_over`: bundan çok başlık
    sorulursa cevap yarıda kesilir; `kinds`: başlıktaki kelime → tür (önemli); `plain`: bu kelime geçen başlık önemsiz;
    `fail_on`: başlıklar arasında bu metin geçen çağrı hata verir; `events`: başlıktaki kelime → olay anahtarı (G-792)."""

    def __init__(self, fail: bool = False, skip: str = "", answer: str | None = None, cut_over: int = 0,
                 kinds: dict[str, str] | None = None, plain: str = "", fail_on: str = "",
                 events: dict[str, str] | None = None):
        self.prompts: list[str] = []
        self.fail, self.skip, self.answer, self.cut_over = fail, skip, answer, cut_over
        self.kinds, self.plain, self.fail_on, self.events = kinds or {}, plain, fail_on, events or {}

    def __call__(self, prompt: str, schema: dict | None = None) -> str:
        self.prompts.append(prompt)
        if self.fail or (self.fail_on and self.fail_on in prompt.partition("Olay türleri")[0]):
            raise RuntimeError("kota doldu")
        if self.answer is not None:
            return self.answer
        out = []
        for number, title in re.findall(r"^(\d+)\. \[[^\]]+\] (.+)$", prompt, re.M):
            if self.skip and self.skip in title.lower():
                continue
            kind = next((code for word, code in self.kinds.items() if word in title.lower()), "")
            if self.plain and self.plain in title.lower():
                out.append({"n": int(number), "type": "diger", "region": "dunya", "important": False, "summary": ""})
            elif kind:
                out.append({"n": int(number), "type": kind, "region": "avrupa", "important": True,
                            "summary": "Yeni listeyle özet."})
            elif "fed" in title.lower():
                out.append({"n": int(number), "type": "faiz_artis:USD", "region": "abd", "important": True,
                            "summary": "" if "özetsiz" in title.lower() else "Fed faizi artırdı."})
            elif "petrol" in title.lower():
                out.append({"n": int(number), "type": "sert_dusus:BZ=F", "region": "uzay", "important": True,
                            "summary": "Petrol düştü."})
            else:
                out.append({"n": int(number), "type": "diger", "region": "dunya", "important": False,
                            "summary": "Modelin yazdığı gereksiz özet."})
        titles = dict(re.findall(r"^(\d+)\. \[[^\]]+\] (.+)$", prompt, re.M))
        for item in out:  # olay anahtarı: sadece istenen başlıklarda (eski biçimli cevapta alan hiç yoktur)
            key = next((key for word, key in self.events.items() if word in titles[str(item["n"])].lower()), None)
            if key is not None:
                item["event"] = key
        if self.cut_over and len(out) > self.cut_over:  # çıktı sınırına takılan cevap: JSON yarıda kalır
            return json.dumps(out)[:-40]
        return json.dumps(out)


def _all(folder):
    """Genel kaydın bütün satırları."""
    return pd.concat([headline_log.load(path, headline_log.ALL_COLUMNS)
                      for path in sorted(folder.glob(headline_log.ALL_PREFIX + "*.csv"))], ignore_index=True)


def test_important_headlines_are_logged_with_model_and_prompt_version_and_each_headline_is_classified_once(tmp_path):
    model = Model()
    summary = headline_log.update(tmp_path, model, fetch=_fetch, today=NOW, feeds=FEEDS, model="gemini-test")
    log = headline_log.load(tmp_path / headline_log.FILE)
    assert list(log.columns) == list(headline_log.COLUMNS)
    assert sorted(log["type"]) == ["faiz_artis:USD", "sert_dusus:BZ=F"]  # önemsiz başlıklar kayda girmez
    fed = log[log["type"] == "faiz_artis:USD"].iloc[0]
    assert fed["title"] == "FED RAISES RATES BY 25 BP" and fed["url"] == "https://iki.example/fed"
    assert fed["source"] == "İkinci Ajans" and fed["region"] == "abd" and fed["date"] == "2026-12-12"
    assert fed["published_utc"].startswith("2026-12-12") and fed["seen_utc"].startswith("2026-12-12")
    assert set(log["model"]) == {"gemini-test"} and set(log["prompt_version"]) == {headline_log.PROMPT_VERSION}
    assert log[log["type"] == "sert_dusus:BZ=F"].iloc[0]["region"] == "diger"  # bilinmeyen bölge
    assert "uzun metin" not in (tmp_path / headline_log.FILE).read_text(encoding="utf-8")  # haber metni saklanmaz
    assert summary["scanned"] == 4 and summary["new"] == 4 and summary["added"] == 2 and "Bozuk Kaynak" in summary["failed"]
    assert len(model.prompts) == 1

    again = headline_log.update(tmp_path, model, fetch=_fetch, today=NOW + pd.Timedelta(hours=1), feeds=FEEDS)
    assert again["new"] == 0 and again["added"] == 0 and len(model.prompts) == 1  # aynı başlık modele ikinci kez gitmez
    assert len(headline_log.load(tmp_path / headline_log.FILE)) == 2


# ---------- G-786: iki katman: genel kayıt (bütün başlıklar) + önemli kayıt ----------


def test_every_headline_goes_to_the_general_log_and_only_important_ones_to_the_event_log(tmp_path):
    summary = headline_log.update(tmp_path, Model(), fetch=_fetch, today=NOW, feeds=FEEDS, model="gemini-test")
    assert summary["scanned"] == summary["stored"] == 4 and summary["added"] == 2 and summary["unlabelled"] == 0
    assert [path.name for path in tmp_path.glob(headline_log.ALL_PREFIX + "*.csv")] == ["haber-basliklar-2026-12.csv"]
    everything = _all(tmp_path)
    assert list(everything.columns) == list(headline_log.ALL_COLUMNS) and len(everything) == 4
    assert sorted(everything["important"]) == ["0", "0", "1", "1"]
    plain = everything[everything["important"] == "0"]
    assert set(plain["type"]) == {"diger"} and set(plain["summary"]) == {""}  # özet sadece önemli başlıkta saklanır
    assert set(plain["model"]) == {"gemini-test"} and (plain["url"] != "").all()
    assert len(headline_log.load(tmp_path / headline_log.FILE)) == 2  # önemli kayıt eskisi gibi
    later = NOW + pd.Timedelta(hours=4)
    assert headline_log.update(tmp_path, Model(), fetch=_fetch, today=later, feeds=FEEDS)["stored"] == 0
    assert len(_all(tmp_path)) == 4  # aynı başlık genel kayda da bir kez girer


def test_headline_the_model_skips_is_stored_unlabelled_and_not_asked_again(tmp_path):
    model = Model(skip="fed")
    summary = headline_log.update(tmp_path, model, fetch=_fetch, today=NOW, feeds=FEEDS, model="gemini-test")
    assert summary["stored"] == 4 and summary["unlabelled"] == 1 and summary["added"] == 1
    row = _all(tmp_path).query("type == ''").iloc[0]
    assert "FED" in row["title"] and row["important"] == "0" and row["model"] == "" and row["region"] == ""
    headline_log.update(tmp_path, model, fetch=_fetch, today=NOW + pd.Timedelta(hours=4), feeds=FEEDS)
    assert len(model.prompts) == 1


@pytest.mark.parametrize("answer", ["[]", "cevap kesildi [{\"n\": 1, \"type\": \"faiz", '[{"n": 99, "type": "diger"}]'])
def test_answer_without_any_valid_row_writes_nothing_and_headlines_are_retried(tmp_path, answer):
    with pytest.raises(ValueError, match=f"geçerli satır yok \\(cevap {len(answer)} karakter"):
        headline_log.update(tmp_path, Model(answer=answer), fetch=_fetch, today=NOW, feeds=FEEDS)
    assert not list(tmp_path.glob("haber-*"))  # önemli kayıt, genel kayıt, görülenler: hiçbiri yazılmadı
    assert headline_log.update(tmp_path, Model(), fetch=_fetch, today=NOW, feeds=FEEDS)["stored"] == 4


def test_important_headline_without_a_summary_uses_its_title(tmp_path):
    feeds = (news.Source("ozetsiz", "Ajans", "US", url="https://o.example/rss"),)
    page = _feed(("Fed kararı özetsiz geldi", "https://o.example/1", "2026-12-12 10:00"))
    headline_log.update(tmp_path, Model(), fetch=lambda url: page, today=NOW, feeds=feeds)
    assert list(headline_log.load(tmp_path / headline_log.FILE)["summary"]) == ["Fed kararı özetsiz geldi"]


def test_general_log_starts_by_reclassifying_feed_headlines_once_and_copies_old_event_rows(tmp_path):
    """G-786 öncesi kayıt: önemli satırlar var, genel kayıt yok, önemsizler sadece görülenler dosyasında."""
    headline_log.update(tmp_path, Model(), fetch=_fetch, today=NOW, feeds=FEEDS)
    for path in tmp_path.glob(headline_log.ALL_PREFIX + "*.csv"):
        path.unlink()
    model = Model()
    summary = headline_log.update(tmp_path, model, fetch=_fetch, today=NOW + pd.Timedelta(hours=4), feeds=FEEDS)
    assert len(model.prompts) == 1 and summary["new"] == 2 and summary["added"] == 0  # önemli kayıttakiler sorulmaz
    everything = _all(tmp_path)
    assert len(everything) == 4 and sorted(everything["important"]) == ["0", "0", "1", "1"]
    assert len(headline_log.load(tmp_path / headline_log.FILE)) == 2
    headline_log.update(tmp_path, model, fetch=_fetch, today=NOW + pd.Timedelta(hours=8), feeds=FEEDS)
    assert len(model.prompts) == 1 and len(_all(tmp_path)) == 4  # yeniden sınıflama bir kez olur


def test_archive_rows_are_the_last_two_months_of_the_general_log_plus_their_event_rows(tmp_path):
    headline_log.update(tmp_path, Model(), fetch=_fetch, today=NOW, feeds=FEEDS)
    rows = headline_log.archive_rows(tmp_path)
    assert list(rows.columns) == list(headline_log.ALL_COLUMNS)
    assert len(rows) == 6 and len(rows.drop_duplicates("title")) == 4  # önemliler iki kayıtta da var; arşiv teke indirir
    (tmp_path / "haber-basliklar-2026-12.csv").unlink()
    assert len(headline_log.archive_rows(tmp_path)) == 2  # genel kayıt yokken (G-786 öncesi) önemli kaydın tamamı


def test_older_months_keep_their_unimportant_headlines_when_only_the_manifest_is_on_the_machine(tmp_path):
    """GitHub makinesinde eski ayların arşiv dosyası yoktur: eksik satırla verilen ay yeniden yazılıp önemsizleri silmesin."""
    from vela.causal import headline_archive

    kayit, arsiv = tmp_path / "kayit", tmp_path / "arsiv"
    assert headline_log.RECENT_FILES == 3  # G-800: kayıttan son üç ay verilir (önce iki); daha eskisi verilmez
    for months in range(4):  # Aralık, Ocak, Şubat, Mart: her ay aynı akış, başlıklar unutulacak kadar arayla
        moment = NOW + pd.DateOffset(months=months)
        page = {source.url: _feed((f"Fed kararı {months}", f"{source.url}/f{months}", moment.strftime("%Y-%m-%d 10:00")),
                                  (f"Sıradan haber {months}", f"{source.url}/s{months}", moment.strftime("%Y-%m-%d 11:00")))
                for source in FEEDS[:1]}
        headline_log.update(kayit, Model(), fetch=lambda url, page=page: page[url], today=moment, feeds=FEEDS[:1])
        headline_archive.add(arsiv, headline_log.archive_rows(kayit))
    assert len(headline_archive.read(arsiv)) == 8
    before = headline_archive.read_manifest(arsiv)["files"]
    assert len(before) == 4
    for path in arsiv.glob("*.parquet"):  # yeni makine: sadece içerik listesi var
        path.unlink()
    rows = headline_log.archive_rows(kayit)
    assert set(rows["seen_utc"].str[:7]) == {"2027-01", "2027-02", "2027-03"}  # Aralık'ın önemli satırı tek başına verilmez
    assert headline_archive.add(arsiv, rows) == []  # hiçbir ay yeniden yazılmaz
    assert headline_archive.read_manifest(arsiv)["files"] == before


def test_event_row_with_an_unreadable_seen_time_does_not_create_a_general_file(tmp_path):
    headline_log.update(tmp_path, Model(), fetch=_fetch, today=NOW, feeds=FEEDS)
    log = headline_log.load(tmp_path / headline_log.FILE)
    log.loc[0, "seen_utc"] = ""
    log.to_csv(tmp_path / headline_log.FILE, index=False)
    (tmp_path / "haber-basliklar-2026-12.csv").unlink()
    headline_log.update(tmp_path, Model(), fetch=_fetch, today=NOW + pd.Timedelta(hours=4), feeds=FEEDS)
    assert [path.name for path in tmp_path.glob(headline_log.ALL_PREFIX + "*.csv")] == ["haber-basliklar-2026-12.csv"]


def test_log_titles_count_as_seen_even_if_the_seen_file_is_lost(tmp_path):
    model = Model()
    headline_log.update(tmp_path, model, fetch=_fetch, today=NOW, feeds=FEEDS)
    (tmp_path / headline_log.SEEN_FILE).unlink()
    headline_log.update(tmp_path, model, fetch=_fetch, today=NOW + pd.Timedelta(hours=1), feeds=FEEDS)
    assert len(headline_log.load(tmp_path / headline_log.FILE)) == 2  # kayıttaki başlıklar yeniden eklenmez


def test_seen_headlines_are_forgotten_after_seen_days(tmp_path):
    headline_log.update(tmp_path, Model(), fetch=_fetch, today=NOW, feeds=FEEDS)
    later = NOW + pd.Timedelta(days=headline_log.SEEN_DAYS + 1)
    headline_log.update(tmp_path, Model(), fetch=lambda url: _feed(("Eski", "https://bir.example/e", "2026-12-01 10:00")), today=later, feeds=FEEDS[:1])
    seen = pd.read_csv(tmp_path / headline_log.SEEN_FILE, dtype=str)
    assert seen.empty  # pencere dışındaki eski başlıklar dosyadan atılır


def test_undated_headline_still_in_the_feed_is_not_classified_again_after_seen_days(tmp_path):
    feeds = (news.Source("tarihsiz", "Tarihsiz Kurum", "TR", url="https://t.example/rss"),)
    listed = _feed(("Fed kararı eski liste", "https://t.example/0", None))
    model = Model()
    headline_log.update(tmp_path, model, fetch=lambda url: listed, today=NOW - pd.Timedelta(days=1), feeds=feeds)
    assert model.prompts == []  # G-791: tarihsiz kaynağın ilk listesi sadece hatırlanır
    page = _feed(("Fed kararı tarihsiz", "https://t.example/1", None), ("Fed kararı eski liste", "https://t.example/0", None))
    for day in range(headline_log.SEEN_DAYS + 3):
        headline_log.update(tmp_path, model, fetch=lambda url: page, today=NOW + pd.Timedelta(days=day), feeds=feeds)
    assert len(model.prompts) == 1 and len(headline_log.load(tmp_path / headline_log.FILE)) == 1
    assert "eski liste" not in model.prompts[0]  # ilk liste akışta durdukça hatırlanır


def _many(count=20, each=15):
    feeds = tuple(news.Source(f"a{k}", f"Ajans {k}", "US", url=f"https://a{k}.example/rss") for k in range(count))
    pages = {f"https://a{k}.example/rss": _feed(*((f"Fed haberi {k}-{j}", f"https://a{k}.example/{j}", "2026-12-12 10:00")
                                                  for j in range(each))) for k in range(count)}
    return feeds, pages


def test_cut_answer_is_asked_again_in_two_halves(tmp_path):
    feeds, pages = _many()
    model = Model(cut_over=60)  # 100 başlıklık cevap kesilir, 50'lik sığar
    summary = headline_log.update(tmp_path, model, fetch=lambda url: pages[url], today=NOW, feeds=feeds)
    assert len(model.prompts) == 3 * (1 + 2) and summary["split"] == 3
    assert summary["stored"] == 300 and summary["unlabelled"] == 0
    assert len(_all(tmp_path)) == 300 and not _all(tmp_path).duplicated("url").any()


def test_answer_that_stays_unusable_in_small_batches_is_an_error(tmp_path):
    feeds, pages = _many()
    model = Model(answer="[{")
    with pytest.raises(ValueError, match="geçerli satır yok"):
        headline_log.update(tmp_path, model, fetch=lambda url: pages[url], today=NOW, feeds=feeds)
    assert [len(re.findall(r"^\d+\. \[", prompt, re.M)) for prompt in model.prompts] == [100, 50, 25, 12]
    assert not list(tmp_path.glob("haber-*"))


def test_model_error_writes_nothing_and_headlines_are_retried(tmp_path):
    with pytest.raises(RuntimeError, match="kota"):
        headline_log.update(tmp_path, Model(fail=True), fetch=_fetch, today=NOW, feeds=FEEDS)
    assert not (tmp_path / headline_log.FILE).exists() and not (tmp_path / headline_log.SEEN_FILE).exists()
    assert headline_log.update(tmp_path, Model(), fetch=_fetch, today=NOW, feeds=FEEDS)["added"] == 2


def test_many_new_headlines_are_classified_in_batches(tmp_path):
    feeds = tuple(news.Source(f"a{k}", f"Ajans {k}", "US", url=f"https://a{k}.example/rss") for k in range(20))
    pages = {f"https://a{k}.example/rss": _feed(*((f"Fed haberi {k}-{j}", f"https://a{k}.example/{j}", "2026-12-12 10:00")
                                                  for j in range(15))) for k in range(20)}
    model = Model()
    summary = headline_log.update(tmp_path, model, fetch=lambda url: pages[url], today=NOW, feeds=feeds)
    assert summary["new"] == 300 > headlines.MAX_TITLES  # canlı taramanın 120 sınırı kayıtta yok
    assert len(model.prompts) == 300 // headline_log.BATCH == 3
    assert summary["added"] == 3 * headline_log.MAX_ITEMS  # çağrı başına en çok MAX_ITEMS başlık önemli sayılır
    assert summary["stored"] == 300 and len(_all(tmp_path)) == 300  # fazlası genel kayıtta, önemsiz olarak durur
    assert (_all(tmp_path)["important"] == "1").sum() == 3 * headline_log.MAX_ITEMS


def test_every_headline_of_a_busy_feed_is_taken_not_only_the_newest_15(tmp_path):
    feeds = (news.Source("yogun", "Yoğun Ajans", "US", url="https://y.example/rss"),)
    page = _feed(*((f"Fed haberi {j}", f"https://y.example/{j}", "2026-12-12 10:00") for j in range(60)))
    summary = headline_log.update(tmp_path, Model(), fetch=lambda url: page, today=NOW, feeds=feeds)
    assert summary["new"] == 60 > headlines.MAX_PER_FEED  # 4 saatte bir çalışınca akıştaki bütün başlıklar


def test_probe_reports_each_feed():
    rows = {row["code"]: row for row in headline_log.probe(_fetch, FEEDS)}
    assert rows["bir"]["ok"] and rows["bir"]["items"] == 3 and rows["bir"]["newest"].startswith("2026-12-12")
    assert not rows["bozuk"]["ok"] and "403" in rows["bozuk"]["error"]


def test_feed_list_has_official_turkish_asian_western_middle_east_and_russian_sources():
    codes = [source.code for source in (*headlines.FEEDS, *headlines.EXTRA_FEEDS)]
    assert len(codes) == len(set(codes))
    assert len(headlines.FEEDS) == 19  # ek akışlar canlı taramaya girmez: 120 başlık sınırında eski kaynakları itmesin
    assert {"dunya", "ekonomim", "cnbce", "nikkei_asia", "scmp_ekonomi", "wsj_dunya", "ft_dunya", "politico_avrupa",
            "euronews", "middle_east_eye", "haaretz", "the_national", "tass", "meduza", "kyiv_independent"} <= set(codes)
    logged = [source.code for source in headline_log.sources()]
    assert set(codes) | set(headline_log.OFFICIAL) == set(logged)  # kayıt: akışlar + resmi kurumlar (TCMB, Fed, ECB…)
    assert {"tcmb_ppk", "fed", "ecb"} <= set(logged)
    assert headlines.POLITICAL | headlines.EXTRA_POLITICAL <= set(codes)
    assert "devlet" in next(s.title for s in headlines.EXTRA_FEEDS if s.code == "tass")  # devlet medyası adıyla belirtilir


# ---------- G-791: onaylanan tür listesi, tarihsiz ilk liste, eski sürüm satırların yeniden sınıflanması ----------

UNDATED = (news.Source("resmi", "Tarihsiz Kurum", "TR", url="https://resmi.example/rss"),)


def _undated(*titles):
    return {"https://resmi.example/rss": _feed(*((title, f"https://resmi.example/{k}", None)
                                                for k, title in enumerate(titles)))}


def test_prompt_offers_the_news_types_without_proxy_only_codes():
    codes = [row["type"] for row in headline_log.events.news_catalog()]
    prompt = headline_log.build_prompt([{"n": 1, "date": "2026-12-12", "source": "x", "title": "y"}],
                                       headline_log.events.news_catalog(), NOW)
    assert "- siyaset:tutuklama: Tutuklama ya da siyasi dava" in prompt and "- afet:kaza:" in prompt
    assert "jeopolitik:risk" not in prompt and "jeopolitik:catisma_ortadogu" not in prompt
    assert "afet:kaza" in headline_log.schema(codes)["items"]["properties"]["type"]["enum"]
    assert int(headline_log.PROMPT_VERSION) >= 3


def test_prompt_states_the_rules_for_the_known_confusions():
    """G-823: test setinde görülen karışıklıklar başlık isteminde kural ve örnekle yazılıdır."""
    prompt = headline_log.build_prompt([{"n": 1, "date": "2026-12-12", "source": "x", "title": "y"}],
                                       headline_log.events.news_catalog(), NOW)
    rules = " ".join(prompt.split("Cevap biçimi")[0].split())
    assert "Olağanüstü hâlin KALKMASI darbe değildir" in rules  # Yağız'ın iki örneği
    assert 'veri sızıntısı "afet:siber"dir, "afet:kaza" değil' in rules
    assert 'bekleniyor"' in rules and '"yorum:beklenti"' in rules  # tahmin, konunun faiz ya da makro kodunu almaz
    assert "sadece O ülkenin" in rules and "en yakın ülkenin kodunu yazma" in rules
    # Japonya'nın faiz kodu vardır (JPY): kural BoJ kararını "diger"e itmemeli (kod incelemesi bulgusu)
    assert "faiz_artis:JPY" in prompt and "Japonya'da faiz dışındaki veriler" in rules and "(Japonya," not in rules
    assert '"finans:temerrut" ülke içindir' in rules and '"sirket:iflas"' in rules
    assert "{" not in rules  # doldurulmamış yer tutucu kalmadı
    assert "- afet:siber: Siber saldırı ya da veri sızıntısı" in prompt and "- yorum:beklenti:" in prompt
    assert int(headline_log.PROMPT_VERSION) >= 5


def test_update_asks_with_the_news_types(tmp_path):
    model = Model()
    headline_log.update(tmp_path, model, fetch=_fetch, today=NOW, feeds=FEEDS)
    assert "- siyaset:secim:" in model.prompts[0] and "jeopolitik:risk" not in model.prompts[0]
    assert "jeopolitik:protesto_tr" not in model.prompts[0]


def test_first_list_of_an_undated_source_is_remembered_but_not_logged(tmp_path):
    """TCMB duyuru listesinde tarih yok ve 2024'e kadar gider (13.12): ilk görüldüğünde hepsi o günün haberi
    sayılmamalı. Sonradan eklenen başlık görüldüğü günle kayda girer."""
    pages = _undated("Fed kararı 2024-01", "Fed kararı 2025-07")
    summary = headline_log.update(tmp_path, Model(), fetch=lambda url: pages[url], today=NOW, feeds=UNDATED)
    assert summary["scanned"] == 2 and summary["baseline"] == 2 and summary["stored"] == 0
    assert not list(tmp_path.glob(headline_log.ALL_PREFIX + "*")) and not (tmp_path / headline_log.FILE).exists()
    later = NOW + pd.Timedelta(hours=4)
    pages = _undated("Fed kararı 2026-12", "Fed kararı 2024-01", "Fed kararı 2025-07")
    model = Model()
    summary = headline_log.update(tmp_path, model, fetch=lambda url: pages[url], today=later, feeds=UNDATED)
    assert summary["baseline"] == 0 and summary["stored"] == 1 and len(model.prompts) == 1
    row = _all(tmp_path).iloc[0]
    assert row["title"] == "Fed kararı 2026-12" and row["date"] == "2026-12-12" and row["published_utc"] == ""
    assert "2024-01" not in model.prompts[0]  # eski liste modele de gitmez


def test_undated_headline_in_a_dated_feed_is_logged_as_before(tmp_path):
    headline_log.update(tmp_path, Model(), fetch=_fetch, today=NOW, feeds=FEEDS)
    assert "Tarihsiz başlık" in set(_all(tmp_path)["title"])  # tarihli akışın tek tük tarihsiz başlığı yenidir


def _legacy(tmp_path, monkeypatch, model=None, version="2"):
    """Eski istem sürümüyle yazılmış kayıt (4 başlık, 2'si önemli)."""
    monkeypatch.setattr(headline_log, "PROMPT_VERSION", version)
    headline_log.update(tmp_path, model or Model(), fetch=_fetch, today=NOW, feeds=FEEDS, model="eski-model")
    monkeypatch.undo()
    return _all(tmp_path)


def test_rows_of_an_older_prompt_version_are_classified_again_in_place(tmp_path, monkeypatch):
    before = _legacy(tmp_path, monkeypatch)
    assert set(before["prompt_version"]) == {"2"} and len(before) == 4
    model = Model(kinds={"petrol": "enerji:arz", "celebrity": "siyaset:tutuklama"}, plain="fed")
    later = NOW + pd.Timedelta(hours=4)
    summary = headline_log.update(tmp_path, model, fetch=_fetch, today=later, feeds=FEEDS, model="yeni-model")
    assert summary["new"] == 0 and summary["reclassified"] == 4 and summary["stale"] == 0 and len(model.prompts) == 1
    after = _all(tmp_path)
    assert list(after["title"]) == list(before["title"]) and list(after["seen_utc"]) == list(before["seen_utc"])
    assert list(after["date"]) == list(before["date"]) and list(after["url"]) == list(before["url"])
    assert set(after["prompt_version"]) == {headline_log.PROMPT_VERSION} and set(after["model"]) == {"yeni-model"}
    kinds = dict(zip(after["title"], after["type"]))
    assert kinds["Petrol sert düştü"] == "enerji:arz" and kinds["Celebrity news"] == "siyaset:tutuklama"
    assert kinds["FED RAISES RATES BY 25 BP"] == "diger"
    log = headline_log.load(tmp_path / headline_log.FILE)  # önemli kayıt genel kayıtla aynı şeyi söyler
    assert sorted(log["type"]) == ["enerji:arz", "siyaset:tutuklama"] and set(log["summary"]) == {"Yeni listeyle özet."}
    assert set(log["prompt_version"]) == {headline_log.PROMPT_VERSION} and not log.duplicated(["url"]).any()
    recent = headline_log.load(tmp_path / headline_log.RECENT_FILE)
    assert sorted(recent["type"]) == sorted(log["type"])
    again = headline_log.update(tmp_path, model, fetch=_fetch, today=later + pd.Timedelta(hours=4), feeds=FEEDS)
    assert again["reclassified"] == 0 and len(model.prompts) == 1  # bir kez


def test_reclassification_is_capped_per_run_and_skips_old_rows(tmp_path, monkeypatch):
    _legacy(tmp_path, monkeypatch)
    monkeypatch.setattr(headline_log, "RECLASSIFY_MAX", 3)
    later = NOW + pd.Timedelta(hours=4)
    summary = headline_log.update(tmp_path, Model(), fetch=_fetch, today=later, feeds=FEEDS)
    assert summary["reclassified"] == 3 and summary["stale"] == 1
    summary = headline_log.update(tmp_path, Model(), fetch=_fetch, today=later + pd.Timedelta(hours=4), feeds=FEEDS)
    assert summary["reclassified"] == 1 and summary["stale"] == 0
    # RECLASSIFY_DAYS'ten eski satır kendiliğinden yeniden sınıflanmaz (model çağrısı sınırsız büyümesin)
    old = tmp_path / "eski"
    _legacy(old, monkeypatch)
    far = NOW + pd.Timedelta(days=headline_log.RECLASSIFY_DAYS + 5)
    model = Model()
    page = _feed(("Yeni haber", "https://bir.example/yeni", far.strftime("%Y-%m-%d 10:00")))
    summary = headline_log.update(old, model, fetch=lambda url: page, today=far, feeds=FEEDS[:1])
    assert summary["reclassified"] == 0 and summary["stored"] == 1 and len(model.prompts) == 1
    assert "Celebrity" not in model.prompts[0]


def test_legacy_undated_rows_of_a_first_sight_are_dropped_at_reclassification(tmp_path, monkeypatch):
    """İlk taramalarda tarihsiz listeler (TCMB kararları, 2024'e kadar) tarama günüyle kayda girmişti: yeniden
    sınıflanmaz, kayıttan çıkarılır. Kaynağın ilk görülmesinden saatler sonra gelen tarihsiz satır gerçektir, kalır."""
    _legacy(tmp_path, monkeypatch)
    path = tmp_path / headline_log.all_file("2026-12")
    rows = headline_log.load(path, headline_log.ALL_COLUMNS)
    seen = rows["seen_utc"].iloc[0]
    late = (pd.Timestamp(seen).tz_localize(None) + pd.Timedelta(hours=8)).strftime("%Y-%m-%dT%H:%M:%SZ")
    base = {"published_utc": "", "date": "2026-12-12", "source": "TCMB PPK kararları", "topic": "ekonomi", "region": "tr",
            "type": "diger", "summary": "Eski karar.", "model": "eski-model", "prompt_version": "2", "important": "1",
            "event": ""}
    extra = pd.DataFrame([{**base, "seen_utc": seen, "title": "Faiz Duyurusu (2024-01)", "url": "https://tcmb.example/1"},
                          {**base, "seen_utc": seen, "title": "Faiz Duyurusu (2025-05)", "url": "https://tcmb.example/2"},
                          {**base, "seen_utc": late, "title": "Faiz Duyurusu (2026-53)", "url": "https://tcmb.example/3"}])
    pd.concat([rows, extra], ignore_index=True)[list(headline_log.ALL_COLUMNS)].to_csv(path, index=False)
    log = headline_log.load(tmp_path / headline_log.FILE)
    pd.concat([log, extra[list(headline_log.COLUMNS)]], ignore_index=True).to_csv(tmp_path / headline_log.FILE, index=False)
    model = Model()
    summary = headline_log.update(tmp_path, model, fetch=_fetch, today=NOW + pd.Timedelta(hours=12), feeds=FEEDS)
    assert summary["dropped"] == 2 and summary["reclassified"] == 5
    titles = set(_all(tmp_path)["title"])
    assert "Faiz Duyurusu (2026-53)" in titles and not {"Faiz Duyurusu (2024-01)", "Faiz Duyurusu (2025-05)"} & titles
    assert "Tarihsiz başlık" in titles  # tarihli akışın tarihsiz başlığı ilk liste sayılmaz
    assert not headline_log.load(tmp_path / headline_log.FILE)["title"].str.contains("2024-01|2025-05").any()
    assert "2024-01" not in model.prompts[0]


def test_failed_reclassification_does_not_block_new_headlines(tmp_path, monkeypatch):
    before = _legacy(tmp_path, monkeypatch)
    later = NOW + pd.Timedelta(hours=4)
    fresh = lambda url: _feed(("Yepyeni Fed haberi", "https://bir.example/yeni", "2026-12-12 19:00"))  # noqa: E731
    summary = headline_log.update(tmp_path, Model(fail_on="Celebrity news"), fetch=fresh, today=later, feeds=FEEDS[:1])
    assert summary["stored"] == 1 and summary["reclassified"] == 0 and "kota" in summary["reclassify_error"]
    after = _all(tmp_path)
    assert len(after) == len(before) + 1 and (after["prompt_version"] == "2").sum() == len(before)


def _tcmb(seen, *numbers, important="1"):
    base = {"published_utc": "", "date": "2026-12-12", "source": "TCMB PPK kararları", "topic": "ekonomi", "region": "tr",
            "type": "diger", "summary": "Eski karar.", "model": "eski-model", "prompt_version": "2", "important": important,
            "seen_utc": seen}
    return pd.DataFrame([{**base, "title": f"Faiz Duyurusu ({number})", "url": f"https://tcmb.example/{number}"}
                         for number in numbers], columns=list(headline_log.ALL_COLUMNS))


@pytest.mark.parametrize("old_type, kept", [("faiz_artis:USD", True), ("jeopolitik:secim", False)])
def test_row_the_model_skips_at_reclassification_keeps_its_label_if_the_type_still_exists(tmp_path, monkeypatch, old_type, kept):
    _legacy(tmp_path, monkeypatch)
    for name, columns in ((headline_log.all_file("2026-12"), headline_log.ALL_COLUMNS), (headline_log.FILE, headline_log.COLUMNS)):
        rows = headline_log.load(tmp_path / name, columns)
        rows.loc[rows["title"].str.contains("FED"), "type"] = old_type
        rows.to_csv(tmp_path / name, index=False)
    model = Model(skip="fed")
    summary = headline_log.update(tmp_path, model, fetch=_fetch, today=NOW + pd.Timedelta(hours=4), feeds=FEEDS)
    row = _all(tmp_path).query("title.str.contains('FED')").iloc[0]
    assert row["prompt_version"] == headline_log.PROMPT_VERSION and summary["stale"] == 0  # yeniden sorulmaz
    log = headline_log.load(tmp_path / headline_log.FILE)
    if kept:  # tür hâlâ listede: eski etiket, özet ve önem kalır
        assert row["type"] == old_type and row["important"] == "1" and row["model"] == "eski-model"
        assert log["title"].str.contains("FED").sum() == 1 and "Fed faizi artırdı." in set(log["summary"])
    else:  # tür listeden kalktı: türsüz, önemsiz
        assert row["type"] == "" and row["important"] == "0" and not log["title"].str.contains("FED").any()
    headline_log.update(tmp_path, model, fetch=_fetch, today=NOW + pd.Timedelta(hours=8), feeds=FEEDS)
    assert len(model.prompts) == 1


def test_a_failing_group_does_not_stop_the_other_groups(tmp_path, monkeypatch):
    _legacy(tmp_path, monkeypatch)
    monkeypatch.setattr(headline_log, "BATCH", 2)
    model = Model(fail_on="Celebrity news")
    summary = headline_log.update(tmp_path, model, fetch=_fetch, today=NOW + pd.Timedelta(hours=4), feeds=FEEDS)
    assert summary["reclassified"] == 2 and summary["stale"] == 2 and "kota" in summary["reclassify_error"]
    assert len(model.prompts) == 2
    versions = dict(zip(_all(tmp_path)["title"], _all(tmp_path)["prompt_version"]))
    assert versions["Celebrity news"] == "2" and versions["Petrol sert düştü"] == headline_log.PROMPT_VERSION


def test_reclassification_stops_after_consecutive_failing_groups(tmp_path, monkeypatch):
    """Kota ya da bağlantı sorunu: her grubu tek tek denemek çalışmayı uzatır, kalan sonraki çalışmaya kalır."""
    _legacy(tmp_path, monkeypatch)
    monkeypatch.setattr(headline_log, "BATCH", 1)
    model = Model(fail_on="[")  # her çağrı hata verir
    summary = headline_log.update(tmp_path, model, fetch=_fetch, today=NOW + pd.Timedelta(hours=4), feeds=FEEDS)
    assert len(model.prompts) == headline_log.RECLASSIFY_FAILURES < 4
    assert summary["reclassified"] == 0 and summary["stale"] == 4 and "kota" in summary["reclassify_error"]


def test_legacy_undated_rows_are_not_dropped_when_older_months_exist(tmp_path, monkeypatch):
    """Kaynağın ilk görülmesi ancak bütün genel kayıt yüklüyse bilinir: daha eski ay dosyaları varsa satır çıkarılmaz."""
    _legacy(tmp_path, monkeypatch)
    path = tmp_path / headline_log.all_file("2026-12")
    rows = headline_log.load(path, headline_log.ALL_COLUMNS)
    pd.concat([rows, _tcmb(rows["seen_utc"].iloc[0], "2024-01")], ignore_index=True).to_csv(path, index=False)
    for month in ("2026-10", "2026-11"):
        _tcmb(f"{month}-05T10:00:00Z", f"{month}-x", important="0").to_csv(tmp_path / headline_log.all_file(month), index=False)
    summary = headline_log.update(tmp_path, Model(), fetch=_fetch, today=NOW + pd.Timedelta(hours=4), feeds=FEEDS)
    assert summary["dropped"] == 0 and "Faiz Duyurusu (2024-01)" in set(_all(tmp_path)["title"])


def test_recent_file_is_rewritten_when_every_event_row_is_removed(tmp_path):
    seen = "2026-12-12T12:00:00Z"
    rows = _tcmb(seen, "2024-01", "2025-05")
    rows.to_csv(tmp_path / headline_log.all_file("2026-12"), index=False)
    for name in (headline_log.FILE, headline_log.RECENT_FILE):
        rows[list(headline_log.COLUMNS)].to_csv(tmp_path / name, index=False)
    summary = headline_log.update(tmp_path, Model(), fetch=_fetch, today=NOW, feeds=())
    assert summary["dropped"] == 2 and summary["total"] == 0
    assert headline_log.load(tmp_path / headline_log.FILE).empty and headline_log.load(tmp_path / headline_log.RECENT_FILE).empty


def test_archive_follows_reclassified_and_dropped_rows(tmp_path, monkeypatch):
    from vela.causal import headline_archive

    kayit, arsiv = tmp_path / "kayit", tmp_path / "arsiv"
    _legacy(kayit, monkeypatch)
    assert headline_log.archive(kayit, arsiv)
    assert set(headline_archive.read(arsiv)["prompt_version"]) == {"2"}
    model = Model(kinds={"petrol": "enerji:arz"}, plain="fed")
    headline_log.update(kayit, model, fetch=_fetch, today=NOW + pd.Timedelta(hours=4), feeds=FEEDS)
    assert headline_log.archive(kayit, arsiv)
    frame = headline_archive.read(arsiv)
    assert len(frame) == 4 and set(frame["prompt_version"]) == {headline_log.PROMPT_VERSION}
    assert list(frame[frame["important"] == "1"]["type"]) == ["enerji:arz"]
    assert headline_log.archive(kayit, arsiv) == []


def test_main_writes_why_the_model_answer_was_unusable(tmp_path, monkeypatch):
    class Proposer:
        model, last = "gemini-test", {"finish": "MAX_TOKENS", "tokens": 1200, "thoughts": 6992}

        def __init__(self, keys, **options):
            Proposer.options = options

        def ask(self, prompt, schema=None):
            return "[{"

    def broken(folder, ask, **options):
        raise ValueError("model cevabında hiçbir geçerli satır yok")

    monkeypatch.setattr("vela.research.gemini.GeminiProposer", Proposer)
    monkeypatch.setattr(headline_log, "update", broken)
    assert headline_log.main(["--klasor", str(tmp_path)]) == 1
    summary = json.loads((tmp_path / headline_log.SUMMARY_FILE).read_text(encoding="utf-8"))
    assert "geçerli satır" in summary["error"] and summary["answer"] == Proposer.last
    # 100 başlığın cevabı düşünme belirteçleriyle 8192 sınırına sığmadı (13.12): sınır yüksek, düşünme düşük istenir
    assert Proposer.options == {"paid_fallback": False, "output_tokens": headline_log.OUTPUT_TOKENS, "thinking": "low"}
    assert headline_log.OUTPUT_TOKENS >= 32768


def test_main_without_key_exits_2(tmp_path, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("VELA_ANAHTAR_DOSYASI", str(tmp_path / "yok.env"))
    monkeypatch.setattr(news, "default_fetch", _fetch)  # G-813: anahtar yokken de akışlar okunur; test ağa çıkmasın
    assert headline_log.main(["--klasor", str(tmp_path)]) == 2


def test_extra_feed_sites_include_page_hosts_and_extra_world_feeds_count_as_politics():
    sites = headlines.sites(headlines.EXTRA_FEEDS)
    assert {"dunya.com", "asia.nikkei.com", "wsj.com", "ft.com", "haaretz.com", "tass.com", "meduza.io"} <= sites
    rows, _ = headlines.collect(lambda url: _feed(("Ateşkes görüşmesi", "https://tass.com/1", "2026-12-12 15:00")), NOW,
                                feeds=tuple(s for s in headlines.EXTRA_FEEDS if s.code == "tass"))
    assert rows[0]["topic"] == "siyaset"


# ---------- G-781: program kaydı indirir ve güncel durumda kullanır ----------

import urllib.error  # noqa: E402

from test_causal_ask import FakeAsk  # noqa: E402
from test_causal_stock_view import _panel  # noqa: E402

from vela.causal import situation  # noqa: E402

SUMMARY = {"time": "2026-12-12T15:30:00Z", "scanned": 300, "new": 40, "added": 3, "failed": {"BoJ": "bozuk"},
           "model": "gemini-test"}


def _log_csv(rows):
    frame = pd.DataFrame([{**dict.fromkeys(headline_log.COLUMNS, ""), **row} for row in rows], columns=list(headline_log.COLUMNS))
    return frame.to_csv(index=False)


ROWS = [
    {"seen_utc": "2026-12-12T15:30:00Z", "published_utc": "2026-12-12T15:00:00Z", "date": "2026-12-12", "source": "Dünya gazetesi",
     "topic": "ekonomi", "region": "tr", "type": "faiz_artis:TRY", "summary": "TCMB faizi artırdı.", "title": "TCMB faizi artırdı",
     "url": "https://www.dunya.com/1", "model": "gemini-test", "prompt_version": "1"},
    {"seen_utc": "2026-12-12T14:30:00Z", "published_utc": "", "date": "2026-12-12", "source": "TASS (Rus devlet ajansı)",
     "topic": "siyaset", "region": "rusya_ukrayna", "type": "jeopolitik:catisma", "summary": "Çatışma haberi.",
     "title": "Clashes reported", "url": "https://tass.com/2", "model": "gemini-test", "prompt_version": "1"},
    {"seen_utc": "2026-12-01T10:00:00Z", "published_utc": "2026-12-01T09:00:00Z", "date": "2026-12-01", "source": "FT",
     "topic": "ekonomi", "region": "abd", "type": "faiz_artis:USD", "summary": "Eski haber.", "title": "Old", "url": "https://ft.com/3",
     "model": "gemini-test", "prompt_version": "1"},
    {"seen_utc": "2026-12-12T15:30:00Z", "published_utc": "2026-12-12T15:10:00Z", "date": "2026-12-12", "source": "FT",
     "topic": "ekonomi", "region": "abd", "type": "artik_yok:kod", "summary": "Eski istem kodu.", "title": "Gone", "url": "https://ft.com/4",
     "model": "eski", "prompt_version": "0"},
]


class Remote:
    def __init__(self, files):
        self.files, self.calls = files, []

    def __call__(self, url, secret):
        self.calls.append(url)
        assert secret == "anahtar"
        for name, body in self.files.items():
            if f"/{name}?" in url:
                if isinstance(body, Exception):
                    raise body
                return body.encode("utf-8")
        raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)


def test_download_saves_the_log_and_summary_and_an_empty_log_is_404(tmp_path):
    remote = Remote({headline_log.SUMMARY_FILE: json.dumps(SUMMARY), headline_log.FILE: _log_csv(ROWS)})
    assert headline_log.download(tmp_path, get=remote, secret="anahtar", now="2026-12-12T16:00:00Z") == {"status": "indirildi", "rows": 4}
    assert "ref=kayit/haber-olaylari" in remote.calls[0] and len(headline_log.load(tmp_path / headline_log.FILE)) == 4
    empty = Remote({headline_log.SUMMARY_FILE: json.dumps(SUMMARY)})
    assert headline_log.download(tmp_path / "bos", get=empty, secret="anahtar")["rows"] == 0
    assert headline_log.download(tmp_path / "yok", get=remote, secret=None)["status"] == "anahtar yok"


def test_broken_download_keeps_the_old_files(tmp_path):
    good = Remote({headline_log.SUMMARY_FILE: json.dumps(SUMMARY), headline_log.FILE: _log_csv(ROWS)})
    headline_log.download(tmp_path, get=good, secret="anahtar")
    bad = Remote({headline_log.SUMMARY_FILE: json.dumps(SUMMARY), headline_log.FILE: "a,b\n1,2\n"})
    result = headline_log.download(tmp_path, get=bad, secret="anahtar")
    assert result["status"] == "hata" and "sütunları eksik" in result["error"]
    assert len(headline_log.load(tmp_path / headline_log.FILE)) == 4
    down = Remote({headline_log.SUMMARY_FILE: urllib.error.HTTPError("u", 401, "Unauthorized", {}, None)})
    assert headline_log.download(tmp_path, get=down, secret="anahtar")["status"] == "hata"


def test_download_prefers_the_small_recent_file_and_falls_back_to_the_full_log(tmp_path):
    both = Remote({headline_log.SUMMARY_FILE: json.dumps(SUMMARY), headline_log.RECENT_FILE: _log_csv(ROWS[:2]),
                   headline_log.FILE: _log_csv(ROWS)})
    assert headline_log.download(tmp_path, get=both, secret="anahtar")["rows"] == 2  # G-783: son günlerin dosyası
    assert not any(f"/{headline_log.FILE}?" in url for url in both.calls)
    old = Remote({headline_log.SUMMARY_FILE: json.dumps(SUMMARY), headline_log.FILE: _log_csv(ROWS)})
    assert headline_log.download(tmp_path, get=old, secret="anahtar")["rows"] == 4  # eski iş akışı: kaydın tamamı


def test_stored_downloads_at_most_once_an_hour(tmp_path):
    remote = Remote({headline_log.SUMMARY_FILE: json.dumps(SUMMARY), headline_log.RECENT_FILE: _log_csv(ROWS)})
    got = headline_log.stored(tmp_path, get=remote, secret="anahtar", now=NOW)
    assert got["time"] == SUMMARY["time"] and len(got["rows"]) == 4 and got["failed"] == {"BoJ": "bozuk"}
    headline_log.stored(tmp_path, get=remote, secret="anahtar", now=NOW + pd.Timedelta(minutes=30))
    assert len(remote.calls) == 2  # özet + kayıt, ikinci çağrıda indirilmedi
    headline_log.stored(tmp_path, get=remote, secret="anahtar", now=NOW + pd.Timedelta(minutes=61))
    assert len(remote.calls) == 4
    failed = Remote({headline_log.SUMMARY_FILE: json.dumps({"time": "2026-12-12T15:30:00Z", "error": "kota"})})
    assert headline_log.stored(tmp_path / "hata", get=failed, secret="anahtar", now=NOW) is None  # son çalışma hatalı


def _stored(time="2026-12-12T15:30:00Z"):
    frame = pd.read_csv(io.StringIO(_log_csv(ROWS)), dtype=str, keep_default_na=False)
    return lambda: {"rows": frame, "time": time, "failed": {"BoJ": "bozuk"}, "model": "gemini-test"}


def _ask_run(tmp_path, model, **kwargs):
    return headlines.run(_panel(hike_effect=0.03), model, cache=situation.Cache(tmp_path / situation.CACHE_FILE),
                         fetch=_fetch, today=NOW, feeds=FEEDS, **kwargs)


def test_fresh_stored_log_is_used_without_calling_the_model(tmp_path):
    model = FakeAsk(RuntimeError("model çağrılmamalı"))
    log = situation.NewsLog(tmp_path / situation.LOG_FILE)
    result = _ask_run(tmp_path, model, stored=_stored(), log=log)
    assert result["search"] == {"status": "kayit"} and result["searched_at"] == "2026-12-12T15:30:00Z"
    assert [item["headline"] for item in result["inferred"]] == ["TCMB faizi artırdı", "Clashes reported"]  # 48 saat, bilinen tür
    assert {item["basis_why"] for item in result["inferred"]} == {"kayit"} and result["read"] == {"tried": 0, "ok": 0}
    assert result["topics"] == {"ekonomi": 1, "siyaset": 1} and result["failed"] == {"BoJ": "bozuk"}
    assert "haber olay kaydından" in result["note"] and log.items()  # ileri puanlama için kayda yazılır


def test_stale_or_missing_log_and_refresh_fall_back_to_the_live_scan(tmp_path):
    good = [{"n": 2, "type": "faiz_artis:TRY", "summary": "Merkez bankası faiz artırdı."}]
    stale = _ask_run(tmp_path / "a", FakeAsk(good), stored=_stored("2026-12-12T09:45:00Z"))  # 6 saatten eski (G-1382)
    assert stale["search"] == {"status": "ok"}
    between = _ask_run(tmp_path / "d", FakeAsk(RuntimeError("model çağrılmamalı")), stored=_stored("2026-12-12T11:00:00Z"))
    assert between["search"] == {"status": "kayit"}  # iki tarama arası 4–6 saat: anahtar harcanmaz
    assert between["newest_at"] == max(item["at"] for item in between["inferred"]) <= "2026-12-12T16:00:00Z"
    missing = _ask_run(tmp_path / "b", FakeAsk(good), stored=lambda: None)
    assert missing["search"] == {"status": "ok"}
    forced = _ask_run(tmp_path / "c", FakeAsk(good), stored=_stored(), refresh=True)
    assert forced["search"] == {"status": "ok"}


# ---------- G-792: aynı olayın başlıkları tek olay kimliği alır (model anahtarı) ----------

BLAST = (news.Source("patlama", "Ajans", "US", url="https://p.example/rss"),)
KINDS = {"serbian": "afet:kaza", "sırbistan": "afet:kaza"}
KEYS = {"serbian": "serbia-factory-blast", "sırbistan": "serbia-factory-blast"}
FIRST = ("Blast at Serbian factory kills 11", "https://p.example/1", "2026-12-12 10:00")
NEXT = ("Sırbistan'daki patlamada ölü sayısı 13'e çıktı", "https://p.example/4", "2026-12-13 09:00")


def _pages(*items):
    page = _feed(*items)
    return lambda url: page


def _events(folder):
    rows = _all(folder)
    return dict(zip(rows["title"], rows["event"]))


def test_prompt_asks_for_an_event_key_and_lists_the_open_events():
    rows = [{"n": 1, "title": "Blast", "date": "2026-12-12", "source": "Ajans"}]
    prompt = headline_log.build_prompt(rows, events.news_catalog(), NOW,
                                       {"serbia-factory-blast": {"text": "Blast at Serbian factory", "count": 3, "important": 2}})
    assert '"event"' in prompt and "- serbia-factory-blast: Blast at Serbian factory" in prompt
    assert "(yok)" in headline_log.build_prompt(rows, events.news_catalog(), NOW)
    schema = headline_log.schema(["faiz_artis:USD"])["items"]
    assert schema["properties"]["event"] == {"type": "string"} and "event" in schema["required"]


def test_headlines_of_the_same_event_get_one_event_id(tmp_path):
    fetch = _pages(FIRST, ("Sırbistan'da patlama: 11 ölü", "https://p.example/2", "2026-12-11 23:00"),
                   ("Celebrity news", "https://p.example/3", "2026-12-12 15:00"))
    summary = headline_log.update(tmp_path, Model(kinds=KINDS, events=KEYS), fetch=fetch, today=NOW, feeds=BLAST)
    assert _events(tmp_path) == {"Blast at Serbian factory kills 11": "20261211-serbia-factory-blast",  # ilk üyenin günü
                                 "Sırbistan'da patlama: 11 ölü": "20261211-serbia-factory-blast", "Celebrity news": ""}
    log = headline_log.load(tmp_path / headline_log.FILE)
    assert list(log["event"]) == ["20261211-serbia-factory-blast"] * 2 and summary["events"] == 1


@pytest.mark.parametrize("key", ["Serbia Blast!", "patlama", "a-" * 40 + "b", "serbia--blast", 7])
def test_event_key_that_is_not_a_short_slug_is_not_stored(tmp_path, key):
    headline_log.update(tmp_path, Model(kinds=KINDS, events={"serbian": key}), fetch=_pages(FIRST), today=NOW, feeds=BLAST)
    assert _events(tmp_path) == {"Blast at Serbian factory kills 11": ""}
    assert headline_log.load(tmp_path / headline_log.FILE)["type"].tolist() == ["afet:kaza"]  # satırın geri kalanı durur


def test_later_headline_joins_the_open_event_listed_in_the_prompt(tmp_path):
    headline_log.update(tmp_path, Model(kinds=KINDS, events=KEYS), fetch=_pages(FIRST), today=NOW, feeds=BLAST)
    model = Model(kinds=KINDS, events=KEYS)
    summary = headline_log.update(tmp_path, model, fetch=_pages(FIRST, NEXT), today=NOW + pd.Timedelta(hours=20), feeds=BLAST)
    assert "- serbia-factory-blast: Blast at Serbian factory kills 11" in model.prompts[0]
    assert set(_events(tmp_path).values()) == {"20261212-serbia-factory-blast"}  # yeni günle ikinci kimlik açılmaz
    assert summary["events"] == 1


def test_event_not_seen_for_days_is_closed_and_the_same_key_opens_a_new_event(tmp_path):
    headline_log.update(tmp_path, Model(kinds=KINDS, events=KEYS), fetch=_pages(FIRST), today=NOW, feeds=BLAST)
    model = Model(kinds=KINDS, events=KEYS)
    later = NOW + pd.Timedelta(days=headline_log.EVENT_DAYS + 2)
    again = ("Second blast at Serbian factory", "https://p.example/9", str(later - pd.Timedelta(hours=3)))
    headline_log.update(tmp_path, model, fetch=_pages(again), today=later, feeds=BLAST)
    assert "serbia-factory-blast" not in model.prompts[0]
    assert set(_events(tmp_path).values()) == {"20261212-serbia-factory-blast", "20261217-serbia-factory-blast"}


def test_event_older_than_its_lifetime_is_not_offered_even_if_still_in_the_news(tmp_path):
    """Konu kayması: haftalarca süren hikâye tek olay olarak büyümez; ömrü dolan anahtar yeni olay açar."""
    base = {"published_utc": "", "source": "Ajans", "topic": "siyaset", "region": "avrupa", "type": "afet:kaza",
            "summary": "", "model": "m", "prompt_version": headline_log.PROMPT_VERSION, "important": "1",
            "event": "20261201-serbia-factory-blast"}
    old = NOW - pd.Timedelta(days=headline_log.EVENT_LIFE + 1)
    rows = [{**base, "seen_utc": f"{stamp:%Y-%m-%dT%H:%M:%SZ}", "date": f"{stamp:%Y-%m-%d}", "title": f"Blast {number}",
             "url": f"https://p.example/eski{number}"} for number, stamp in enumerate((old, NOW - pd.Timedelta(hours=5)))]
    pd.DataFrame(rows, columns=list(headline_log.ALL_COLUMNS)).to_csv(tmp_path / headline_log.all_file("2026-12"), index=False)
    model = Model(kinds=KINDS, events=KEYS)
    headline_log.update(tmp_path, model, fetch=_pages(FIRST), today=NOW, feeds=BLAST)
    assert "serbia-factory-blast" not in model.prompts[0]
    assert _events(tmp_path)["Blast at Serbian factory kills 11"] == "20261212-serbia-factory-blast"


def test_reclassification_gives_old_rows_their_event_and_shares_it_with_new_headlines(tmp_path, monkeypatch):
    monkeypatch.setattr(headline_log, "PROMPT_VERSION", "3")
    headline_log.update(tmp_path, Model(kinds=KINDS), fetch=_pages(FIRST), today=NOW, feeds=BLAST)
    monkeypatch.undo()
    assert _events(tmp_path) == {"Blast at Serbian factory kills 11": ""}
    model = Model(kinds=KINDS, events=KEYS)
    summary = headline_log.update(tmp_path, model, fetch=_pages(FIRST, NEXT), today=NOW + pd.Timedelta(hours=20), feeds=BLAST)
    assert summary["reclassified"] == 1 and len(model.prompts) == 2 and "- serbia-factory-blast:" in model.prompts[1]
    found = _events(tmp_path)
    assert len(found) == 2 and len(set(found.values())) == 1 and "" not in found.values()
    assert headline_log.load(tmp_path / headline_log.FILE)["event"].nunique() == 1  # önemli kayıt da aynı kimliği taşır


def test_row_kept_at_reclassification_keeps_its_event(tmp_path, monkeypatch):
    pages = _pages(FIRST, ("Celebrity news", "https://p.example/3", "2026-12-12 15:00"))
    headline_log.update(tmp_path, Model(kinds=KINDS, events=KEYS), fetch=pages, today=NOW, feeds=BLAST)
    monkeypatch.setattr(headline_log, "PROMPT_VERSION", "99")
    headline_log.update(tmp_path, Model(skip="serbian"), fetch=pages, today=NOW + pd.Timedelta(hours=4), feeds=BLAST)
    row = _all(tmp_path).query("title.str.contains('Serbian')").iloc[0]
    assert row["prompt_version"] == "99" and row["event"] == "20261212-serbia-factory-blast"


def test_rows_weeks_apart_do_not_share_an_event_even_if_the_model_reuses_the_key(tmp_path, monkeypatch):
    """Yeniden sınıflama haftalar öncesinin satırlarını tek çalışmada sorar: kapanma kuralı satırın kendi haber gününe
    göre işler (çalışma anına göre değil); yoksa aynı anahtarı alan iki ayrı olay tek olaya bağlanırdı."""
    base = {"published_utc": "", "source": "Ajans", "topic": "siyaset", "region": "avrupa", "type": "afet:kaza",
            "summary": "", "model": "m", "prompt_version": "3", "important": "1", "event": ""}
    days = ("2026-11-20", "2026-11-21", "2026-12-11")
    rows = [{**base, "seen_utc": f"{day}T10:00:00Z", "date": day, "title": f"Blast at Serbian factory, report {number}",
             "url": f"https://p.example/eski{number}"} for number, day in enumerate(days)]
    for month in ("2026-11", "2026-12"):
        part = [row for row in rows if row["date"].startswith(month)]
        pd.DataFrame(part, columns=list(headline_log.ALL_COLUMNS)).to_csv(tmp_path / headline_log.all_file(month), index=False)
    pd.DataFrame(rows, columns=list(headline_log.COLUMNS)).to_csv(tmp_path / headline_log.FILE, index=False)
    model = Model(kinds=KINDS, events=KEYS)
    summary = headline_log.update(tmp_path, model, fetch=_pages(FIRST), today=NOW, feeds=BLAST)
    assert summary["reclassified"] == 3 and summary["events"] == 1  # bugün açık olan tek olay: aralıktaki
    found = _events(tmp_path)
    assert found["Blast at Serbian factory, report 0"] == found["Blast at Serbian factory, report 1"] == "20261120-serbia-factory-blast"
    # yeni başlık önce sınıflandığı için kimlik onun gününü taşır; bir gün öncesinin eski satırı aynı olaya katılır
    assert found["Blast at Serbian factory, report 2"] == found["Blast at Serbian factory kills 11"] == "20261212-serbia-factory-blast"



# ---------- G-800: model kullanılamıyorken (harcama sınırı, kota) başlıklar kaybolmaz ----------


class Down(RuntimeError):
    """Model kullanılamıyor (gerçek çalışmada `QuotaExhausted`)."""


class Tired(Model):
    """`left` çağrıdan sonra kullanılamaz olur."""

    def __init__(self, left: int = 0):
        super().__init__()
        self.left = left

    def __call__(self, prompt: str, schema: dict | None = None) -> str:
        if len(self.prompts) >= self.left:
            self.prompts.append(prompt)
            raise Down("Gemini projesinin aylık harcama sınırı doldu")
        return super().__call__(prompt, schema)


def test_headlines_wait_in_the_general_log_while_the_model_is_unavailable_and_are_classified_later(tmp_path):
    summary = headline_log.update(tmp_path, Tired(), fetch=_fetch, today=NOW, feeds=FEEDS, unavailable=(Down,))
    assert summary["waiting"] == 4 and summary["stored"] == 0 and summary["added"] == 0 and summary["unlabelled"] == 0
    assert summary["model_error"].startswith("Down: ") and "harcama sınırı" in summary["model_error"]
    waiting = _all(tmp_path)
    assert len(waiting) == 4 and set(waiting["prompt_version"]) == {headline_log.WAITING}
    assert set(waiting["type"]) == {""} and set(waiting["important"]) == {"0"} and set(waiting["model"]) == {""}
    assert (waiting["date"] != "").all() and (waiting["url"] != "").all()
    assert not (tmp_path / headline_log.FILE).exists()  # sınıflanmamış başlık önemli kayda girmez
    # 4 saat sonra başlıklar akıştan düşmüş, model çalışıyor: bekleyenler ilk görüldükleri zamanla sınıflanır
    model, later = Model(), NOW + pd.Timedelta(hours=4)
    gone = lambda url: _feed(("Yepyeni haber", "https://bir.example/yeni", "2026-12-12 19:00"))  # noqa: E731
    summary = headline_log.update(tmp_path, model, fetch=gone, today=later, feeds=FEEDS[:1], model="gemini-test",
                                  unavailable=(Down,))
    assert summary["new"] == 1 and summary["waiting"] == 0 and summary["reclassified"] == 4 and summary["stale"] == 0
    assert "model_error" not in summary and len(model.prompts) == 2
    rows = _all(tmp_path)
    assert len(rows) == 5 and set(rows["prompt_version"]) == {headline_log.PROMPT_VERSION}
    old = rows[rows["title"] != "Yepyeni haber"]
    assert set(old["seen_utc"]) == set(waiting["seen_utc"]) and set(old["model"]) == {"gemini-test"}
    assert sorted(headline_log.load(tmp_path / headline_log.FILE)["type"]) == ["faiz_artis:USD", "sert_dusus:BZ=F"]


def test_unavailable_model_is_asked_once_per_run_and_waiting_headlines_are_stored_once(tmp_path):
    feeds, pages = _many()  # 300 başlık: üç çağrılık iş
    model = Tired()
    summary = headline_log.update(tmp_path, model, fetch=lambda url: pages[url], today=NOW, feeds=feeds,
                                  unavailable=(Down,))
    assert len(model.prompts) == 1 and summary["waiting"] == 300 and summary["new"] == 300
    # sınır sürerken sonraki çalışma: akıştaki aynı başlıklar yeniden yazılmaz, bekleyenler için model bir kez denenir
    again = headline_log.update(tmp_path, model, fetch=lambda url: pages[url], today=NOW + pd.Timedelta(hours=4),
                                feeds=feeds, unavailable=(Down,))
    assert len(model.prompts) == 2 and again["new"] == 0 and again["waiting"] == 0 and again["stale"] == 300
    assert "harcama sınırı" in again["model_error"]  # iş kırmızı kalır: yeni başlık olmasa da model hâlâ yok
    assert len(_all(tmp_path)) == 300 and not _all(tmp_path).duplicated("url").any()


def test_groups_classified_before_the_model_became_unavailable_are_kept(tmp_path):
    feeds, pages = _many()
    model = Tired(left=1)
    summary = headline_log.update(tmp_path, model, fetch=lambda url: pages[url], today=NOW, feeds=feeds,
                                  model="gemini-test", unavailable=(Down,))
    assert len(model.prompts) == 2 and summary["stored"] == 100 and summary["waiting"] == 200
    rows = _all(tmp_path)
    assert len(rows) == 300 and not rows.duplicated("url").any()
    assert (rows["prompt_version"] == headline_log.PROMPT_VERSION).sum() == 100
    assert set(rows[rows["prompt_version"] == headline_log.WAITING]["model"]) == {""}
    assert len(headline_log.load(tmp_path / headline_log.FILE)) == summary["added"] > 0


def test_waiting_headlines_in_a_third_calendar_month_are_still_classified(tmp_path):
    """45 günlük pencere üç takvim ayına yayılabilir (28.11 → 02.01): bekleyen satır o ayın dosyasından da sınıflanır."""
    def at(day):
        return lambda url: _feed((f"Fed haberi {day}", f"https://bir.example/{day}", f"{day} 10:00"))

    down = Tired()
    for day in ("2026-11-28", "2026-12-15", "2027-01-02"):
        summary = headline_log.update(tmp_path, down, fetch=at(day), today=pd.Timestamp(f"{day} 12:00"),
                                      feeds=FEEDS[:1], unavailable=(Down,))
        assert summary["waiting"] == 1
    assert len(list(tmp_path.glob(headline_log.ALL_PREFIX + "*.csv"))) == 3
    summary = headline_log.update(tmp_path, Model(), fetch=at("2027-01-02"), today=pd.Timestamp("2027-01-02 16:00"),
                                  feeds=FEEDS[:1], unavailable=(Down,))
    assert summary["reclassified"] == 3 and summary["stale"] == 0
    assert set(_all(tmp_path)["prompt_version"]) == {headline_log.PROMPT_VERSION}
    months = headline_log.archive_rows(tmp_path)["seen_utc"].str[:7]
    assert sorted(set(months)) == ["2026-11", "2026-12", "2027-01"]  # arşiv de aynı ayları yeniden kurar


def test_other_model_errors_still_write_nothing(tmp_path):
    """Geçici hata (bağlantı, bozuk cevap) eski kuralda kalır: hiçbir şey yazılmaz, sonraki çalışma akıştan yeniden dener."""
    with pytest.raises(RuntimeError, match="kota"):
        headline_log.update(tmp_path, Model(fail=True), fetch=_fetch, today=NOW, feeds=FEEDS, unavailable=(Down,))
    assert not list(tmp_path.glob("haber-*"))


def test_capped_project_costs_one_request_and_the_headlines_wait_and_reach_the_archive(tmp_path):
    """İki yarı birlikte: gerçek istemci 18.12'deki harcama sınırı cevabında beklemeden durur, tarama başlıkları saklar."""
    from test_research_gemini import CAP, FREE, FakeHttp, http_error

    from vela.research.gemini import GeminiProposer, QuotaExhausted

    http, waits = FakeHttp([http_error(429, CAP)]), []
    proposer = GeminiProposer({"free": FREE, "paid": None}, models=["m1", "m2"], opener=http, sleep=waits.append)
    summary = headline_log.update(tmp_path, proposer.ask, fetch=_fetch, today=NOW, feeds=FEEDS,
                                  model=lambda: proposer.model, unavailable=(QuotaExhausted,))
    assert len(http.requests) == 1 and waits == []
    assert summary["waiting"] == 4 and "harcama sınırı" in summary["model_error"] and summary["model"] == ""
    written = headline_log.archive(tmp_path, tmp_path / "arsiv")
    frame = pd.read_parquet(tmp_path / "arsiv" / next(name for name in written if name.endswith(".parquet")))
    assert len(frame) == 4 and set(frame["prompt_version"]) == {headline_log.WAITING} and set(frame["type"]) == {""}


def test_main_names_the_unavailable_error_and_stays_red_while_headlines_wait(tmp_path, monkeypatch):
    from vela.research.gemini import QuotaExhausted, Unreachable

    class Proposer:
        model, last = "gemini-test", {}

        def __init__(self, keys, **options):
            pass

        def ask(self, prompt, schema=None):
            raise QuotaExhausted("harcama sınırı doldu")

    given = {}

    def waited(folder, ask, **options):
        given.update(options)
        return {"time": "2026-12-18T05:00:00", "waiting": 12, "model_error": "QuotaExhausted: harcama sınırı doldu"}

    monkeypatch.setattr("vela.research.gemini.GeminiProposer", Proposer)
    monkeypatch.setattr(headline_log, "update", waited)
    assert headline_log.main(["--klasor", str(tmp_path)]) == 1  # veri yazıldı ama iş kırmızı: sorun görünür kalsın
    # sınır ve kota (`QuotaExhausted`), art arda cevapsız denemeler (`Unreachable`): başlıklar bekler. Tek isteğe özgü
    # `ModelError` (engellenen istem, reddedilen istek) buraya girmez: yoksa o grup her çalışmada kalanları da durdururdu.
    assert given["unavailable"] == (QuotaExhausted, Unreachable)
    summary = json.loads((tmp_path / headline_log.SUMMARY_FILE).read_text(encoding="utf-8"))
    assert summary["waiting"] == 12 and "error" not in summary  # program özeti geçerli sayar (`stored`)


# ---------- G-802: kaynak sağlığı, boşluk kaydı, kesinti sonrası geri okuma, tarama günlüğü ----------


def test_update_keeps_feed_health_and_reports_a_feed_that_stays_unreadable(tmp_path):
    from vela.causal import scan_health

    summary = headline_log.update(tmp_path, Model(), fetch=_fetch, today=NOW, feeds=FEEDS)
    assert summary["health"] == [] and summary["window_hours"] == 48  # tek hatalı okuma sorun sayılmaz
    state = scan_health.load(tmp_path)
    assert list(state["feeds"]) == ["bir", "iki", "bozuk"] and state["feeds"]["bir"]["items"] == 3
    for hours in range(4, 28, 4):
        summary = headline_log.update(tmp_path, Model(), fetch=_fetch, today=NOW + pd.Timedelta(hours=hours), feeds=FEEDS)
    (problem,) = summary["health"]
    assert (problem["code"], problem["status"], problem["since"]) == ("bozuk", "hata", "2026-12-12T16:00:00Z")
    assert "403" in problem["error"] and summary["gaps"] == scan_health.gaps(tmp_path)
    assert scan_health.status(tmp_path)["feeds"] == [problem]


def test_press_feeds_are_quiet_after_a_week_and_official_sources_after_their_own_limit(tmp_path):
    official = news.SOURCES["tcmb_ppk"]  # ayda bir karar: 60 gün
    press = news.Source("ajans", "Ajans", "US", url="https://ajans.example/rss")
    pages = {press.url: _feed(("Fed raises rates", "https://ajans.example/1", NOW - pd.Timedelta(days=9))),
             official.url: _feed(("Faiz kararı", "https://www.tcmb.gov.tr/1", NOW - pd.Timedelta(days=9)))}
    summary = headline_log.update(tmp_path, Model(), fetch=lambda url: pages[url], today=NOW, feeds=(press, official))
    assert [(row["code"], row["status"], row["days"]) for row in summary["health"]] == [("ajans", "sessiz", 9)]


def test_scan_after_a_long_pause_reads_back_records_the_gap_and_stores_nothing_twice(tmp_path):
    from vela.causal import scan_health

    feeds = (news.Source("bir", "Birinci Ajans", "US", url="https://bir.example/rss"),)
    fed = ("Fed raises rates by 25 bp", "https://bir.example/fed", "2026-12-12 14:00")
    first = headline_log.update(tmp_path, Model(), fetch=lambda url: _feed(fed), today=NOW, feeds=feeds)
    assert first["new"] == 1 and "gap" not in first
    later = NOW + pd.Timedelta(days=5)  # beş gün tarama yok: görülenler dosyası (SEEN_DAYS) Fed başlığını unuttu
    page = _feed(fed, ("Petrol sert düştü", "https://bir.example/petrol", "2026-12-13 02:00"))
    summary = headline_log.update(tmp_path, Model(), fetch=lambda url: page, today=later, feeds=feeds)
    # 48 saatlik pencere 110 saatlik petrol başlığını atardı; pencere kesinti + 24 saat kadar genişler
    assert summary["window_hours"] == 144 and summary["new"] == 1
    assert list(_all(tmp_path)["title"]) == ["Fed raises rates by 25 bp", "Petrol sert düştü"]  # Fed ikinci kez yazılmadı
    assert summary["gap"] == {"start_utc": "2026-12-12T16:00:00Z", "end_utc": "2026-12-17T16:00:00Z", "kind": "eksik",
                              "note": "120 saat tarama yapılmadı; sonraki tarama 144 saat geriye okudu"}
    assert scan_health.gaps(tmp_path)[-1] == summary["gap"] and len(summary["gaps"]) == len(scan_health.KNOWN_GAPS) + 1
    again = headline_log.update(tmp_path, Model(), fetch=lambda url: page, today=later + pd.Timedelta(hours=4), feeds=feeds)
    assert again["window_hours"] == 48 and again["new"] == 0 and "gap" not in again
    # geri okuma sınırlıdır: aylar süren aradan sonra akışta ne kaldıysa en çok MAX_WINDOW_HOURS geriye bakılır
    far = headline_log.update(tmp_path, Model(), fetch=lambda url: page, today=later + pd.Timedelta(days=90), feeds=feeds)
    assert far["window_hours"] == headline_log.MAX_WINDOW_HOURS


def test_manual_window_reads_older_headlines_once(tmp_path):
    """Kesinti fark edilmeden tarama tamamlandıysa (18.12 12:23) eksik aralık elle verilen pencereyle geri okunur."""
    assert headline_log.update(tmp_path, Model(), fetch=_fetch, today=NOW, feeds=FEEDS)["new"] == 4
    summary = headline_log.update(tmp_path, Model(), fetch=_fetch, today=NOW + pd.Timedelta(hours=1), feeds=FEEDS, window=96)
    assert summary["window_hours"] == 96 and summary["new"] == 1 and "Old story" in set(_all(tmp_path)["title"])
    again = headline_log.update(tmp_path, Model(), fetch=_fetch, today=NOW + pd.Timedelta(hours=2), feeds=FEEDS, window=96)
    assert again["new"] == 0 and len(_all(tmp_path)) == 5


def test_main_logs_every_run_passes_the_manual_window_and_guards_the_archive(tmp_path, monkeypatch):
    from vela.causal import headline_archive, scan_health

    class Proposer:
        model, last = "gemini-test", {}

        def __init__(self, keys, **options):
            pass

        def ask(self, prompt, schema=None):
            return "[]"

    given, answers = {}, [{"time": "2026-12-18T16:00:00Z", "scanned": 5, "new": 2, "stored": 2, "failed": {},
                           "window_hours": 96, "dropped": 0}]

    def scanned(folder, ask, **options):
        given.update(options)
        if not answers:
            raise ValueError("model cevabında hiçbir geçerli satır yok")
        return answers.pop()

    monkeypatch.setattr("vela.research.gemini.GeminiProposer", Proposer)
    monkeypatch.setattr(headline_log, "update", scanned)
    assert headline_log.main(["--klasor", str(tmp_path), "--pencere", "96"]) == 0 and given["window"] == 96
    assert headline_log.main(["--klasor", str(tmp_path)]) == 1 and given["window"] is None
    frame = pd.read_csv(tmp_path / scan_health.RUN_FILE, dtype=str, keep_default_na=False)
    assert list(frame["status"]) == ["tamam", "hata"] and frame.loc[0, "window_hours"] == "96"
    # arşiv ayı daha az satırla üzerine yazılmaz: sürümdeki dosyanın geçmişi yok, küçülen kayıt görünür kalmalı
    kayit, arsiv = tmp_path / "kayit", tmp_path / "arsiv"
    monkeypatch.undo()
    monkeypatch.setattr("vela.research.gemini.GeminiProposer", Proposer)
    headline_log.update(kayit, Model(), fetch=_fetch, today=NOW, feeds=FEEDS)
    assert headline_log.archive(kayit, arsiv)
    before = headline_archive.read_manifest(arsiv)
    path = kayit / headline_log.all_file("2026-12")
    headline_log.load(path, headline_log.ALL_COLUMNS).iloc[:1].to_csv(path, index=False)  # kayıt dosyası kırpıldı
    monkeypatch.setattr(headline_log, "update", lambda folder, ask, **options: {"time": "2026-12-12T20:00:00Z", "dropped": 0})
    assert headline_log.main(["--klasor", str(kayit), "--arsiv", str(arsiv)]) == 1
    summary = json.loads((kayit / headline_log.SUMMARY_FILE).read_text(encoding="utf-8"))
    assert "2026-12" in summary["archive_error"] and "4" in summary["archive_error"] and "archive" not in summary
    assert headline_archive.read_manifest(arsiv) == before and headline_archive.verify(arsiv) == []
    assert headline_log.main(["--klasor", str(kayit), "--arsiv", str(arsiv), "--kucult"]) == 0  # bilerek küçültme
    assert headline_archive.read_manifest(arsiv)["rows"] == 3  # kalan genel satır + önemli kaydın iki satırı


def test_rows_dropped_in_a_run_without_an_archive_do_not_trip_the_shrink_guard_later(tmp_path, monkeypatch):
    """Bilerek çıkarılan satırlar o çalışmada arşive işlenemezse (arşivsiz çalışma, yazma hatası) izin sonraki
    çalışmaya taşınır; yoksa koruma her taramada yanlış alarm verirdi."""
    from vela.causal import headline_archive, scan_health

    class Proposer:
        model, last = "gemini-test", {}

        def __init__(self, keys, **options):
            pass

        def ask(self, prompt, schema=None):
            return "[]"

    kayit, arsiv = tmp_path / "kayit", tmp_path / "arsiv"
    kayit.mkdir()
    rows = _tcmb("2026-12-12T12:00:00Z", "2024-01", "2025-05", "2025-06")
    rows.to_csv(kayit / headline_log.all_file("2026-12"), index=False)
    for name in (headline_log.FILE, headline_log.RECENT_FILE):
        rows[list(headline_log.COLUMNS)].to_csv(kayit / name, index=False)
    assert headline_log.archive(kayit, arsiv) and headline_archive.read_manifest(arsiv)["rows"] == 3
    summary = headline_log.update(kayit, Model(), fetch=_fetch, today=NOW, feeds=FEEDS[:1])  # arşiv adımı yok
    assert summary["dropped"] == 3 and len(_all(kayit)) == 2 and scan_health.load(kayit)["drops"] == 3
    monkeypatch.setattr("vela.research.gemini.GeminiProposer", Proposer)
    monkeypatch.setattr(headline_log, "update", lambda folder, ask, **options: {"time": "2026-12-12T20:00:00Z", "dropped": 0})
    assert headline_log.main(["--klasor", str(kayit), "--arsiv", str(arsiv)]) == 0
    assert headline_archive.read_manifest(arsiv)["rows"] == 2 and scan_health.load(kayit)["drops"] == 0  # izin kullanıldı


# ---------- G-813: ayrı anahtar, harcama defteri, sınırın %80'inde uyarı ----------


def test_main_without_a_key_still_reads_the_feeds_and_keeps_the_headlines_waiting(tmp_path, monkeypatch):
    """Tarama kendi anahtarını bekler (ayrı Google projesi): anahtar eklenene kadar başlıklar akıştan düşüp kaybolmasın."""
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("VELA_ANAHTAR_DOSYASI", str(tmp_path / "yok.env"))
    monkeypatch.setattr(news, "default_fetch", _fetch)
    monkeypatch.setattr(headline_log, "sources", lambda: FEEDS)
    monkeypatch.setattr(headline_log.situation, "now", lambda: NOW)
    kayit = tmp_path / "kayit"
    assert headline_log.main(["--klasor", str(kayit)]) == 2  # iş kırmızı kalır: anahtarın eksik olduğu görünsün
    rows = _all(kayit)
    assert len(rows) == 4 and set(rows["prompt_version"]) == {headline_log.WAITING} and set(rows["type"]) == {""}
    summary = json.loads((kayit / headline_log.SUMMARY_FILE).read_text(encoding="utf-8"))
    assert summary["waiting"] == 4 and "anahtarı yok" in summary["model_error"] and "error" not in summary
    assert summary["tokens"]["requests"] == 0 and summary["spend"]["usd"] == 0.0  # istek gitmedi: harcama yok


def test_main_records_the_tokens_of_the_run_and_turns_red_at_80_percent_of_the_cap(tmp_path, monkeypatch):
    from vela.research import cost, spend

    class Proposer:
        model, last = "gemini-test", {}
        tokens = {"gemini-test": {"model": "gemini-test", "paid": False, "requests": 3, "input": 1_000_000,
                                  "output": 200_000, "thoughts": 50_000}}

        def __init__(self, keys, **options):
            pass

        def ask(self, prompt, schema=None):
            return "[]"

    monkeypatch.setattr(cost, "PRICES", {"gemini-test": [(None, 1.0, 4.0)]})  # çalışma başına 1 $ + 1 $
    monkeypatch.setattr("vela.research.gemini.GeminiProposer", Proposer)
    monkeypatch.setattr(headline_log, "update",
                        lambda folder, ask, **options: {"time": "2026-12-19T08:00:00Z", "dropped": 0})
    kayit, wiki = tmp_path / "kayit", tmp_path / spend.WIKI_FILE
    spend.record(wiki, spend.rows([Proposer.tokens], "wikipedia", "2026-12-05T06:41:00Z"))  # öteki işin bu ayki 2 $'ı
    args = ["--klasor", str(kayit), "--sinir", "10", "--harcama", str(wiki)]
    assert headline_log.main(args) == 0
    summary = json.loads((kayit / headline_log.SUMMARY_FILE).read_text(encoding="utf-8"))
    assert summary["tokens"] == {"requests": 3, "input": 1_000_000, "output": 200_000, "thoughts": 50_000, "usd": 2.0}
    assert summary["spend"]["usd"] == 4.0 and summary["spend"]["cap"] == 10 and "warning" not in summary["spend"]
    assert headline_log.main(args) == 0  # 6 $: sınırın %60'ı
    assert headline_log.main(args) == 1  # 8 $: %80; dosyalar yazıldı ama iş kırmızı
    summary = json.loads((kayit / headline_log.SUMMARY_FILE).read_text(encoding="utf-8"))
    assert summary["spend"]["usd"] == 8.0 and "%80" in summary["spend"]["warning"] and "error" not in summary
    ledger = pd.read_csv(kayit / spend.NEWS_FILE)
    assert list(ledger["job"]) == ["haber"] * 3 and list(ledger["usd"]) == [2.0] * 3
    assert headline_log.main(["--klasor", str(kayit)]) == 0  # sınır verilmezse uyarı yok; defter yine tutulur
    assert len(pd.read_csv(kayit / spend.NEWS_FILE)) == 4


def test_main_still_writes_the_run_log_and_summary_when_the_ledger_cannot_be_written(tmp_path, monkeypatch):
    from vela.causal import scan_health
    from vela.research import spend

    class Proposer:
        model, last, tokens = "gemini-test", {}, {}

        def __init__(self, keys, **options):
            pass

        def ask(self, prompt, schema=None):
            return "[]"

    monkeypatch.setattr("vela.research.gemini.GeminiProposer", Proposer)
    monkeypatch.setattr(headline_log, "update",
                        lambda folder, ask, **options: {"time": "2026-12-19T08:00:00Z", "dropped": 0})
    Proposer.tokens = {"gemini-test": {"model": "gemini-test", "paid": False, "requests": 1, "input": 10, "output": 1,
                                       "thoughts": 0}}
    (tmp_path / spend.NEWS_FILE).mkdir()  # defterin yerinde klasör var: yazılamaz
    assert headline_log.main(["--klasor", str(tmp_path)]) == 1  # sorun görünür kalır
    summary = json.loads((tmp_path / headline_log.SUMMARY_FILE).read_text(encoding="utf-8"))
    assert "işlenemedi" in summary["spend"]["warning"] and summary["tokens"]["requests"] == 1
    assert len(pd.read_csv(tmp_path / scan_health.RUN_FILE)) == 1  # tarama günlüğü yine yazıldı


# ---------- G-814 (Yağız 18.12): tarama Flex katmanında; reddedilen istek tam fiyata düşmez, başlıklar bekler ----------


def test_refused_flex_scan_sends_no_full_price_request_and_the_headlines_wait(tmp_path):
    from test_research_gemini import flex, http_error

    from vela.research.gemini import QuotaExhausted, Unreachable

    proposer, http, _ = flex([http_error(503, {"error": {"code": 503, "message": "The model is overloaded."}})
                              for _ in range(3)])
    summary = headline_log.update(tmp_path, proposer.ask, fetch=_fetch, today=NOW, feeds=FEEDS,
                                  model=lambda: proposer.model, unavailable=(QuotaExhausted, Unreachable))
    assert http.requests and all(request["body"].get("service_tier") == "flex" for request in http.requests)
    assert summary["waiting"] == 4 and summary["stored"] == 0 and "Flex" in summary["model_error"]  # neden özette
    assert set(_all(tmp_path)["prompt_version"]) == {headline_log.WAITING}


def test_main_runs_the_scan_on_the_asked_tier_with_a_time_budget_and_reports_both(tmp_path, monkeypatch):
    from vela.causal import scan_health
    from vela.research import cost, spend

    class Proposer:
        model, last, waited = "gemini-test", {}, 83.6
        tokens = {"gemini-test": {"model": "gemini-test", "paid": False, "requests": 2, "input": 1_000_000,
                                  "output": 200_000, "thoughts": 50_000, "tier": "flex"}}

        def __init__(self, keys, **options):
            Proposer.options = options

        def ask(self, prompt, schema=None):
            return "[]"

    monkeypatch.setattr(cost, "PRICES", {"gemini-test": [(None, 1.0, 4.0)]})  # standart katmanda 2 $
    monkeypatch.setattr("vela.research.gemini.GeminiProposer", Proposer)
    monkeypatch.setattr(headline_log, "update",
                        lambda folder, ask, **options: {"time": "2026-12-19T08:00:00Z", "dropped": 0})
    assert headline_log.main(["--klasor", str(tmp_path), "--katman", "flex"]) == 0
    assert Proposer.options["tier"] == "flex" and Proposer.options["budget"] == headline_log.MODEL_MINUTES * 60
    assert Proposer.options["paid_fallback"] is False  # tek anahtar: başka (tam fiyatlı) yola düşülmez
    summary = json.loads((tmp_path / headline_log.SUMMARY_FILE).read_text(encoding="utf-8"))
    assert summary["tier"] == "flex" and summary["model_seconds"] == 84
    assert summary["tokens"] == {"requests": 2, "input": 1_000_000, "output": 200_000, "thoughts": 50_000, "usd": 1.0}
    ledger = pd.read_csv(tmp_path / spend.NEWS_FILE)
    assert list(ledger["tier"]) == ["flex"] and list(ledger["usd"]) == [1.0]  # yarı fiyat
    runs = pd.read_csv(tmp_path / scan_health.RUN_FILE)
    assert list(runs["tier"]) == ["flex"] and list(runs["model_seconds"]) == [84]  # Flex'in gecikmesi günlükten izlenir
    assert headline_log.main(["--klasor", str(tmp_path), "--katman", "flex", "--butce", "1.5"]) == 0
    assert Proposer.options["budget"] == 90
    assert headline_log.main(["--klasor", str(tmp_path)]) == 0  # katman verilmezse eski davranış (standart, süre sınırı yok)
    assert "tier" not in Proposer.options and "budget" not in Proposer.options
    summary = json.loads((tmp_path / headline_log.SUMMARY_FILE).read_text(encoding="utf-8"))
    assert summary["tier"] == "standart"


# ---------- G-821 (Yağız 18.12): bekleyen ve eski sürüm başlıklar canlı istekle değil Batch API ile sınıflanır ----------


def _backlog(tmp_path):
    """Model yokken görülen 4 başlık bekliyor; dönen: 4 saat sonraki taramanın ortak seçenekleri (akışta tek yeni başlık)."""
    headline_log.update(tmp_path, Tired(), fetch=_fetch, today=NOW, feeds=FEEDS, unavailable=(Down,))
    gone = lambda url: _feed(("Yepyeni haber", "https://bir.example/yeni", "2026-12-12 19:00"))  # noqa: E731
    return {"fetch": gone, "feeds": FEEDS[:1], "model": "gemini-canli", "unavailable": (Down,)}


def _later(hours):
    return NOW + pd.Timedelta(hours=hours)


def _batch_file(folder):
    return json.loads((folder / headline_log.BATCH_FILE).read_text(encoding="utf-8"))


def test_waiting_headlines_go_to_a_batch_job_and_are_asked_neither_live_nor_twice(tmp_path):
    from test_causal_wiki_log import Jobs

    options, jobs, live = _backlog(tmp_path), Jobs(), Model()
    summary = headline_log.update(tmp_path, live, today=_later(4), batch=jobs, **options)
    assert len(live.prompts) == 1 and "Yepyeni haber" in live.prompts[0]  # canlı istek sadece yeni başlık için
    assert summary["batch"]["sent"] == 4 and summary["batch"]["jobs"] == 1 and summary["batch"]["error"] == ""
    assert summary["reclassified"] == 0 and summary["stale"] == 4 and "model_error" not in summary
    (requests,) = jobs.sent.values()
    assert len(requests) == 1 and requests[0][1].count("bir.example") == 0  # istemde bağlantı yok, numaralı başlık var
    assert len(re.findall(r"^\d+\. \[", requests[0][1], re.M)) == 4 and "Yepyeni haber" not in requests[0][1]
    state = _batch_file(tmp_path)
    assert state["jobs"][0]["name"] == "batches/is-1" and state["jobs"][0]["prompt_version"] == headline_log.PROMPT_VERSION
    assert len(state["jobs"][0]["groups"][0]["rows"]) == 4
    rows = _all(tmp_path)
    assert (rows["prompt_version"] == headline_log.WAITING).sum() == 4  # cevap gelene kadar bekleyen olarak durur
    again = headline_log.update(tmp_path, live, today=_later(8), batch=jobs, **options)  # cevap henüz yok
    assert len(jobs.sent) == 1 and len(live.prompts) == 1  # ne batch'e ne canlı isteğe ikinci kez gider
    assert again["batch"]["sent"] == 0 and again["batch"]["pending"] == 4 and again["stale"] == 4


def test_batch_answers_are_written_by_the_live_rules_and_counted_once(tmp_path):
    from test_causal_wiki_log import Jobs

    options, jobs, live, used = _backlog(tmp_path), Jobs(), Model(), []
    waiting = _all(tmp_path)
    headline_log.update(tmp_path, live, today=_later(4), batch=jobs, used=used, **options)
    assert used == []
    jobs.finish("batches/is-1", model=Model(events={"fed": "fed-faiz-karari"}))
    summary = headline_log.update(tmp_path, live, today=_later(8), batch=jobs, used=used, **options)
    assert summary["reclassified"] == 4 and summary["stale"] == 0 and summary["batch"]["collected"] == 4
    assert summary["batch"]["jobs"] == 0 and summary["batch"]["pending"] == 0 and len(jobs.sent) == 1
    rows = _all(tmp_path)
    old = rows[rows["title"] != "Yepyeni haber"]
    assert set(old["prompt_version"]) == {headline_log.PROMPT_VERSION} and set(old["model"]) == {"gemini-test"}
    assert set(old["seen_utc"]) == set(waiting["seen_utc"])  # ilk görüldükleri zaman değişmez
    assert sorted(headline_log.load(tmp_path / headline_log.FILE)["type"]) == ["faiz_artis:USD", "sert_dusus:BZ=F"]
    fed = old[old["type"] == "faiz_artis:USD"].iloc[0]
    assert fed["event"].endswith("-fed-faiz-karari")  # olay anahtarı canlı yoldaki gibi kimliğe çevrilir
    assert _batch_file(tmp_path)["jobs"] == [] and len(used) == 1 and used[0]["counts"]["promptTokenCount"] == 1000
    headline_log.update(tmp_path, live, today=_later(12), batch=jobs, used=used, **options)
    assert len(used) == 1 and len(jobs.sent) == 1 and len(live.prompts) == 1  # toplanan iş bir daha sorulmaz


def test_dead_batch_job_leaves_the_rows_waiting_and_they_are_sent_again(tmp_path):
    from test_causal_wiki_log import Jobs

    options, jobs, live = _backlog(tmp_path), Jobs(), Model()
    headline_log.update(tmp_path, live, today=_later(4), batch=jobs, **options)
    jobs.finish("batches/is-1", state="JOB_STATE_EXPIRED", skip={"g0"})
    summary = headline_log.update(tmp_path, live, today=_later(8), batch=jobs, **options)
    assert summary["batch"]["dead"] == ["batches/is-1 (JOB_STATE_EXPIRED)"] and summary["batch"]["collected"] == 0
    assert summary["batch"]["sent"] == 4 and list(jobs.sent) == ["batches/is-1", "batches/is-2"]  # aynı taramada yeniden
    assert (_all(tmp_path)["prompt_version"] == headline_log.WAITING).sum() == 4 and len(live.prompts) == 1
    assert _batch_file(tmp_path)["tries"] == {}  # ölen iş satırın kusuru değildir


def test_refused_batch_submission_sends_no_live_request_and_says_why(tmp_path):
    from test_causal_wiki_log import Jobs
    from vela.research.gemini import QuotaExhausted

    options, live = _backlog(tmp_path), Model()
    jobs = Jobs(refuse=QuotaExhausted("Batch işi kabul edilmedi: sıra dolu"))
    summary = headline_log.update(tmp_path, live, today=_later(4), batch=jobs, **options)
    assert "sıra dolu" in summary["batch"]["error"] and summary["batch"]["sent"] == 0 and summary["stale"] == 4
    assert len(live.prompts) == 1 and summary["stored"] == 1  # yeni başlık yine sınıflandı; bekleyenler canlı sorulmadı
    assert (_all(tmp_path)["prompt_version"] == headline_log.WAITING).sum() == 4


def test_rows_left_unanswered_twice_by_batch_are_asked_live(tmp_path):
    from test_causal_wiki_log import Jobs

    options, jobs, live = _backlog(tmp_path), Jobs(), Model()
    headline_log.update(tmp_path, live, today=_later(4), batch=jobs, **options)
    for number, hours in ((1, 8), (2, 12)):  # cevap iki kez kullanılamaz geldi (kesilmiş ya da boş)
        jobs.finish(f"batches/is-{number}", spoil={"g0"})
        summary = headline_log.update(tmp_path, live, today=_later(hours), batch=jobs, **options)
        assert summary["batch"]["failed_groups"] == 1 and summary["batch"]["collected"] == 0
    assert len(jobs.sent) == 2 and headline_log.BATCH_TRIES == 2
    # ikinci başarısızlıkla aynı taramada canlı yol devralır (o yol grubu ikiye bölebilir): satırlar sonsuza dek beklemez
    assert summary["reclassified"] == 4 and summary["stale"] == 0 and len(live.prompts) == 2
    assert set(_all(tmp_path)["prompt_version"]) == {headline_log.PROMPT_VERSION}


def test_answer_to_an_older_prompt_version_is_dropped_and_the_rows_are_sent_again(tmp_path, monkeypatch):
    from test_causal_wiki_log import Jobs

    options, jobs, live = _backlog(tmp_path), Jobs(), Model()
    headline_log.update(tmp_path, live, today=_later(4), batch=jobs, **options)
    jobs.finish("batches/is-1")
    monkeypatch.setattr(headline_log, "PROMPT_VERSION", "99")  # istem iş beklerken değişti: cevap eski isteme ait
    summary = headline_log.update(tmp_path, live, today=_later(8), batch=jobs, **options)
    assert summary["batch"]["dead"] == ["batches/is-1 (eski istem sürümü)"] and summary["batch"]["collected"] == 0
    assert summary["batch"]["sent"] == 5 and len(jobs.sent) == 2  # 4 bekleyen + 4 saat önce eski sürümle sınıflanan 1
    assert _batch_file(tmp_path)["jobs"][0]["prompt_version"] == "99" and _batch_file(tmp_path)["tries"] == {}


def test_large_backlog_is_split_into_jobs_and_a_scan_sends_a_limited_number(tmp_path, monkeypatch):
    from test_causal_wiki_log import Jobs

    feeds, pages = _many()  # 300 başlık: üç istek
    scan = {"fetch": lambda url: pages[url], "feeds": feeds, "unavailable": (Down,)}
    headline_log.update(tmp_path, Tired(), today=NOW, **scan)
    monkeypatch.setattr(headline_log, "BATCH_REQUESTS", 2)
    monkeypatch.setattr(headline_log, "BATCH_JOBS", 1)
    jobs, live = Jobs(), Model()
    first = headline_log.update(tmp_path, live, today=_later(4), batch=jobs, **scan)
    assert first["batch"] == {**first["batch"], "sent": 200, "pending": 200, "jobs": 1} and first["stale"] == 300
    assert [len(requests) for requests in jobs.sent.values()] == [2]
    second = headline_log.update(tmp_path, live, today=_later(8), batch=jobs, **scan)  # kalan 100 satır ayrı işte
    assert second["batch"] == {**second["batch"], "sent": 100, "pending": 300, "jobs": 2} and live.prompts == []
    sent = [row for job in _batch_file(tmp_path)["jobs"] for group in job["groups"] for row in group["rows"]]
    assert len(sent) == len(set(sent)) == 300  # hiçbir satır iki işte değil
    jobs.finish("batches/is-1")
    jobs.finish("batches/is-2")
    done = headline_log.update(tmp_path, live, today=_later(12), batch=jobs, **scan)
    assert done["reclassified"] == 300 and done["stale"] == 0 and done["batch"]["jobs"] == 0 and live.prompts == []


def test_job_with_a_name_that_can_never_be_read_is_dropped_and_its_rows_are_sent_again(tmp_path):
    from test_causal_wiki_log import Jobs

    from vela.research import batch

    options, jobs, live = _backlog(tmp_path), Jobs(), Model()
    headline_log.update(tmp_path, live, today=_later(4), batch=jobs, **options)
    jobs.status["batches/is-1"] = batch.BadName("geçersiz batch iş adı")  # dosyadaki ad bozulmuş: her taramada aynı hata
    summary = headline_log.update(tmp_path, live, today=_later(8), batch=jobs, **options)
    assert summary["batch"]["dead"] == ["batches/is-1 (geçersiz iş adı)"] and summary["batch"]["unread"] == 0
    assert summary["batch"]["sent"] == 4 and len(jobs.sent) == 2  # satırlar sonsuza dek işte beklemez


def test_job_whose_rows_were_classified_meanwhile_is_dropped_quietly(tmp_path):
    from test_causal_wiki_log import Jobs

    options, jobs, live = _backlog(tmp_path), Jobs(), Model()
    headline_log.update(tmp_path, live, today=_later(4), batch=jobs, **options)
    headline_log.update(tmp_path, live, today=_later(8), **options)  # batch'siz tarama (HABER_BEKLEYEN=canli): canlı sınıflar
    assert set(_all(tmp_path)["prompt_version"]) == {headline_log.PROMPT_VERSION}
    jobs.finish("batches/is-1")
    summary = headline_log.update(tmp_path, live, today=_later(12), batch=jobs, **options)
    assert summary["batch"] == {**summary["batch"], "collected": 0, "failed_groups": 0, "jobs": 0, "sent": 0, "error": ""}
    assert _batch_file(tmp_path) == {"jobs": [], "tries": {}} and summary["reclassified"] == 0


def test_unreachable_batch_service_is_asked_once_per_scan_and_nothing_is_sent(tmp_path, monkeypatch):
    from test_causal_wiki_log import Jobs

    feeds, pages = _many()
    scan = {"fetch": lambda url: pages[url], "feeds": feeds, "unavailable": (Down,)}
    headline_log.update(tmp_path, Tired(), today=NOW, **scan)
    monkeypatch.setattr(headline_log, "BATCH_REQUESTS", 1)
    monkeypatch.setattr(headline_log, "BATCH_JOBS", 2)
    jobs, live, looked = Jobs(), Model(), []
    headline_log.update(tmp_path, live, today=_later(4), batch=jobs, **scan)  # iki iş gönderildi, 100 satır boşta
    jobs.status = {name: Down("Gemini batch isteği ulaşmadı") for name in jobs.sent}
    look = jobs.look
    monkeypatch.setattr(jobs, "look", lambda name, keys: (looked.append(name), look(name, keys))[1], raising=False)
    summary = headline_log.update(tmp_path, live, today=_later(8), batch=jobs, **scan)
    # her deneme istemcinin zaman aşımı kadar bekler: tarama dakikalarca kilitlenmesin, yeni başlıklar yazılsın
    assert len(looked) == 1 and len(jobs.sent) == 2 and summary["batch"]["sent"] == 0
    assert summary["batch"]["unread"] == 1 and "ulaşmadı" in summary["batch"]["error"] and summary["batch"]["jobs"] == 2


def test_unreadable_batch_list_stops_reclassification_but_not_the_scan(tmp_path):
    from test_causal_wiki_log import Jobs

    options, jobs, live = _backlog(tmp_path), Jobs(), Model()
    (tmp_path / headline_log.BATCH_FILE).write_text("{bozuk", encoding="utf-8")
    summary = headline_log.update(tmp_path, live, today=_later(4), batch=jobs, **options)
    assert summary["stored"] == 1 and "okunamıyor" in summary["batch"]["error"]  # yeni başlık kaybolmaz
    assert jobs.sent == {} and len(live.prompts) == 1 and summary["stale"] == 4  # liste bilinmeden iş gönderilmez
    assert (tmp_path / headline_log.BATCH_FILE).read_text(encoding="utf-8") == "{bozuk"  # elle bakılsın diye durur


def test_main_sends_waiting_headlines_to_batch_when_asked_and_bills_them_at_the_batch_price(tmp_path, monkeypatch):
    from vela.research import cost, gemini, spend

    class Proposer:
        model, last, tokens = "gemini-test", {}, {}

        def __init__(self, keys, **options):
            pass

        def ask(self, prompt, schema=None):
            return "[]"

    class Client:
        def __init__(self, key, model, **options):
            Client.given = (key, model, options)
            self.model = model

    given = {}

    def scanned(folder, ask, **options):
        given.update(options)
        if options.get("used") is not None:
            options["used"].append({"text": "[]", "finish": "", "counts": {"promptTokenCount": 2_000_000}})
        return {"time": "2026-12-19T08:00:00Z", "batch": dict(scanned.batch)}

    scanned.batch = {"sent": 300, "collected": 100, "pending": 300, "jobs": 1, "failed_groups": 1, "dead": [],
                     "unread": 0, "error": ""}
    monkeypatch.setattr(cost, "PRICES", {gemini.DEFAULT_PAID_MODEL: [(None, 1.0, 4.0)]})
    monkeypatch.setattr("vela.research.gemini.GeminiProposer", Proposer)
    monkeypatch.setattr("vela.research.batch.Client", Client)
    monkeypatch.setattr("vela.research.keys.load_keys", lambda *a, **k: {"free": "anahtar", "paid": ""})
    monkeypatch.setattr(headline_log, "update", scanned)
    assert headline_log.main(["--klasor", str(tmp_path)]) == 0
    assert given.get("batch") is None  # istenmedikçe batch yok (kod varsayılanı canlı yol)
    assert headline_log.main(["--klasor", str(tmp_path), "--bekleyen", "batch"]) == 0  # yeniden gönderilen grup kırmızı değil
    assert Client.given[:2] == ("anahtar", gemini.DEFAULT_PAID_MODEL) and Client.given[2] == {
        "output_tokens": headline_log.OUTPUT_TOKENS, "thinking": headline_log.THINKING}
    assert isinstance(given["batch"], Client)
    summary = json.loads((tmp_path / headline_log.SUMMARY_FILE).read_text(encoding="utf-8"))
    assert summary["batch"]["sent"] == 300 and summary["tokens"]["usd"] == 1.0  # 2 M girdi belirteci, yarı fiyat
    ledger = pd.read_csv(tmp_path / spend.NEWS_FILE)
    assert list(ledger["tier"].dropna()) == ["batch"] and list(ledger["usd"].dropna())[-1] == 1.0
    for change in ({"error": "QuotaExhausted: sıra dolu"}, {"dead": ["batches/x (JOB_STATE_EXPIRED)"]}, {"unread": 1}):
        scanned.batch = {**scanned.batch, "error": "", "dead": [], "unread": 0, **change}
        assert headline_log.main(["--klasor", str(tmp_path), "--bekleyen", "batch"]) == 1  # veri yazıldı, sorun görünür


# ---------- G-816 (Yağız 18.12): açıkça ilgisiz başlık modele gitmez; kayıtta türsüz ve "elendi (filtre)" işaretiyle durur ----------


def _magazine(title, url=""):
    """Sahte ön filtre: `prefilter.category` gibi konu adı ya da boş döner."""
    return "magazin" if "celebrity" in title.lower() else ""


def test_filtered_headline_is_stored_untyped_with_the_mark_and_never_reaches_the_model(tmp_path):
    from vela.causal import prefilter

    model = Model()
    summary = headline_log.update(tmp_path, model, fetch=_fetch, today=NOW, feeds=FEEDS, model="gemini-test",
                                  skip=_magazine)
    assert len(model.prompts) == 1 and "Celebrity news" not in model.prompts[0] and "Petrol sert" in model.prompts[0]
    assert summary["filtered"] == 1 and summary["new"] == 4 and summary["stored"] == 4 and summary["unlabelled"] == 0
    rows = _all(tmp_path)
    gone = rows[rows["title"] == "Celebrity news"].iloc[0]
    assert prefilter.MARK == "elendi (filtre)"
    assert (gone["type"], gone["model"], gone["prompt_version"]) == ("", prefilter.MARK, headline_log.PROMPT_VERSION)
    assert (gone["important"], gone["region"], gone["summary"], gone["event"]) == ("0", "", "", "")
    assert gone["url"] == "https://bir.example/celeb" and gone["seen_utc"] == summary["time"]  # silinmez: genel kayıtta
    assert "Celebrity news" not in set(headline_log.load(tmp_path / headline_log.FILE)["title"])  # önemli kayıtta yok
    again = headline_log.update(tmp_path, model, fetch=_fetch, today=_later(4), feeds=FEEDS, skip=_magazine)
    assert again["new"] == 0 and again["filtered"] == 0 and len(_all(tmp_path)) == 4  # görülmüş sayılır: bir kez yazılır
    plain = Model()
    headline_log.update(tmp_path / "filtresiz", plain, fetch=_fetch, today=NOW, feeds=FEEDS)
    assert "Celebrity news" in plain.prompts[0]  # filtre verilmezse her başlık sorulur


def test_waiting_and_old_version_rows_are_filtered_before_they_are_asked_again(tmp_path):
    from test_causal_wiki_log import Jobs
    from vela.causal import prefilter

    options, jobs, live = _backlog(tmp_path), Jobs(), Model()  # bekleyen 4 başlıktan biri "Celebrity news"
    summary = headline_log.update(tmp_path, live, today=_later(4), batch=jobs, skip=_magazine, **options)
    assert summary["filtered"] == 1 and summary["batch"]["sent"] == 3 and summary["stale"] == 3
    (requests,) = jobs.sent.values()
    assert "Celebrity news" not in requests[0][1] and "Celebrity news" not in "".join(live.prompts)
    gone = _all(tmp_path).set_index("title").loc["Celebrity news"]
    assert (gone["type"], gone["model"], gone["prompt_version"]) == ("", prefilter.MARK, headline_log.PROMPT_VERSION)
    assert gone["seen_utc"] == NOW.strftime("%Y-%m-%dT%H:%M:%SZ")  # ilk görülme zamanı değişmez
    live_only, other = Model(), tmp_path / "canli"
    options = _backlog(other)
    summary = headline_log.update(other, live_only, today=_later(4), skip=_magazine, **options)  # batch'siz: canlı yol
    assert summary["filtered"] == 1 and summary["reclassified"] == 3 and summary["stale"] == 0
    assert "Celebrity news" not in "".join(live_only.prompts)
    assert _all(other).set_index("title").loc["Celebrity news", "model"] == prefilter.MARK


def test_main_filters_with_the_repo_rules_and_can_measure_them_on_the_record(tmp_path, monkeypatch, capsys):
    from vela.causal import prefilter

    class Proposer:
        model, last, tokens = "gemini-test", {}, {}

        def __init__(self, keys, **options):
            pass

        def ask(self, prompt, schema=None):
            return "[]"

    given = {}
    monkeypatch.setattr("vela.research.gemini.GeminiProposer", Proposer)
    monkeypatch.setattr(headline_log, "update",
                        lambda folder, ask, **options: given.update(options) or {"time": "2026-12-19T08:00:00Z"})
    assert headline_log.main(["--klasor", str(tmp_path)]) == 0
    assert given["skip"] is prefilter.category  # gerçek taramada filtre hep açık
    rows = [{"title": f"Haber {k}", "url": f"https://x.example/ekonomi/{k}", "important": "1" if k < 150 else "0"}
            for k in range(198)]
    rows += [{"title": "Derbi", "url": "https://x.example/spor/1", "important": "0"},
             {"title": "Kulüp başkanı tutuklandı", "url": "https://x.example/spor/2", "important": "1"}]
    record = tmp_path / "kayit"
    record.mkdir()
    pd.DataFrame(rows).reindex(columns=list(headline_log.ALL_COLUMNS), fill_value="").to_csv(
        record / headline_log.all_file("2026-12"), index=False)
    capsys.readouterr()
    assert headline_log.main(["--klasor", str(record), "--filtre-olc"]) == 0  # 151 önemlinin 1'i: %0,66 ≤ %1
    got = json.loads(capsys.readouterr().out)
    assert (got["rows"], got["filtered"], got["important"], got["important_filtered"]) == (200, 2, 151, 1)
    assert got["share"] == 0.01 and got["ok"] is True and got["lost"] == ["Kulüp başkanı tutuklandı"]
    assert sorted(path.name for path in record.iterdir()) == [headline_log.all_file("2026-12")]  # ölçüm dosya yazmaz
    monkeypatch.setattr(prefilter, "LIMIT", 0.005)
    assert headline_log.main(["--klasor", str(record), "--filtre-olc"]) == 1  # sınırın üstünde: kırmızı


def test_main_scans_without_the_filter_and_turns_red_when_the_rule_file_cannot_be_read(tmp_path, monkeypatch):
    from vela.causal import prefilter

    class Proposer:
        model, last, tokens = "gemini-test", {}, {}

        def __init__(self, keys, **options):
            pass

        def ask(self, prompt, schema=None):
            return "[]"

    def broken(path=None):
        raise FileNotFoundError("on_filtre.csv yok")

    given = {}
    monkeypatch.setattr("vela.research.gemini.GeminiProposer", Proposer)
    monkeypatch.setattr(prefilter, "load", broken)
    monkeypatch.setattr(headline_log, "update",
                        lambda folder, ask, **options: given.update(options) or {"time": "2026-12-19T08:00:00Z"})
    # kural dosyası yüzünden tarama durmaz (akıştan düşen başlık geri gelmez): filtresiz sürer, sorun görünür kalır
    assert headline_log.main(["--klasor", str(tmp_path)]) == 1
    assert given["skip"] is None
    summary = json.loads((tmp_path / headline_log.SUMMARY_FILE).read_text(encoding="utf-8"))
    assert "on_filtre.csv" in summary["filter_error"] and summary["time"] == "2026-12-19T08:00:00Z"


# ---------- G-818 (Yağız 18.12): nadir türler ikinci kez sorulur; iki cevap uyuşmazsa tür "belirsiz" ----------


class Rounds:
    """Sahte model: her çağrıda sıradaki sözlüğü kullanır (başlıktaki kelime → tür; yoksa "diger"; tür None ise o başlığa
    satır dönmez); sözlük yerine hata verilmişse o çağrı hata verir. Son sözlük sonraki çağrılarda da geçerlidir."""

    def __init__(self, *rounds):
        self.prompts, self.rounds = [], rounds

    def __call__(self, prompt, schema=None):
        self.prompts.append(prompt)
        kinds = self.rounds[min(len(self.prompts), len(self.rounds)) - 1]
        if isinstance(kinds, Exception):
            raise kinds
        found = [(number, next((kind for word, kind in kinds.items() if word in title.lower()), "diger"))
                 for number, title in enumerate(_asked_titles(prompt), start=1)]
        return json.dumps([{"n": number, "region": "dunya", "important": True, "summary": "Özet.", "event": "",
                            "type": kind} for number, kind in found if kind is not None])


def _asked_titles(prompt):
    return [title for _, title in re.findall(r"^(\d+)\. \[[^\]]+\] (.+)$", prompt, re.M)]


def test_only_headlines_with_a_rare_type_are_asked_a_second_time(tmp_path):
    assert set(events.RARE) == {"siyaset:darbe", "finans:temerrut", "finans:banka", "siyaset:hukumet"}
    model = Rounds({"fed": "siyaset:hukumet", "petrol": "enerji:arz"})
    summary = headline_log.update(tmp_path, model, fetch=_fetch, today=NOW, feeds=FEEDS, model="gemini-test")
    assert len(model.prompts) == 2 and len(_asked_titles(model.prompts[0])) == 4
    assert _asked_titles(model.prompts[1]) == ["FED RAISES RATES BY 25 BP"]  # ikinci istek sadece nadir tür alan başlık
    rows = _all(tmp_path).set_index("title")
    assert rows.loc["FED RAISES RATES BY 25 BP", "type"] == "siyaset:hukumet"  # iki cevap aynı: tür kalır
    assert summary["unsure"] == 0 and summary["stored"] == 4
    plain = Rounds({"petrol": "enerji:arz"})  # nadir tür alan başlık yok: ek istek gitmez
    headline_log.update(tmp_path / "ikinci", plain, fetch=_fetch, today=NOW, feeds=FEEDS)
    assert len(plain.prompts) == 1


def test_headline_whose_two_answers_differ_is_stored_as_unsure_and_is_not_an_event(tmp_path):
    model = Rounds({"fed": "siyaset:darbe", "petrol": "finans:banka"}, {"fed": "siyaset:darbe"})
    summary = headline_log.update(tmp_path, model, fetch=_fetch, today=NOW, feeds=FEEDS, model="gemini-test")
    assert sorted(_asked_titles(model.prompts[1])) == ["FED RAISES RATES BY 25 BP", "Petrol sert düştü"]
    rows = _all(tmp_path).set_index("title")
    assert rows.loc["FED RAISES RATES BY 25 BP", "type"] == "siyaset:darbe"
    oil = rows.loc["Petrol sert düştü"]
    assert oil["type"] == events.UNSURE == "belirsiz"  # ikinci cevap "diger": banka batması yazılmaz
    assert oil["prompt_version"] == headline_log.PROMPT_VERSION and oil["model"] == "gemini-test"  # yeniden sorulmaz
    assert oil["important"] == "1" and oil["region"] == "dunya"  # belirsiz olan türdür: önem ve bölge ilk cevaptan kalır
    assert summary["unsure"] == 1
    assert events.UNSURE not in {row["type"] for row in events.catalog()}  # katalogda yok: model veremez, olay sayılmaz
    stored = {"rows": headline_log.load(tmp_path / headline_log.FILE)}
    shown = {item["headline"] for item in headlines.from_stored(stored, NOW, events.news_catalog())}
    assert "FED RAISES RATES BY 25 BP" in shown and "Petrol sert düştü" not in shown
    again = headline_log.update(tmp_path, model, fetch=_fetch, today=NOW + pd.Timedelta(hours=4), feeds=FEEDS)
    assert again["new"] == 0 and len(model.prompts) == 2


def test_rare_headline_missing_from_the_second_answer_waits_instead_of_becoming_unsure(tmp_path):
    model = Rounds({"fed": "siyaset:darbe", "petrol": "finans:banka"}, {"fed": "siyaset:darbe", "petrol": None})
    summary = headline_log.update(tmp_path, model, fetch=_fetch, today=NOW, feeds=FEEDS, model="gemini-test")
    rows = _all(tmp_path).set_index("title")
    assert rows.loc["FED RAISES RATES BY 25 BP", "type"] == "siyaset:darbe"  # ikinci cevabı gelen satır yazılır
    oil = rows.loc["Petrol sert düştü"]
    assert (oil["type"], oil["prompt_version"]) == ("", headline_log.WAITING)  # cevap yok: çelişki de yok, bekler
    assert summary["unsure"] == 0 and summary["waiting"] == 1 and "ikinci" in summary["model_error"]


def test_rare_headlines_wait_when_the_second_question_fails_and_the_other_answers_are_kept(tmp_path):
    model = Rounds({"fed": "siyaset:hukumet", "petrol": "enerji:arz"}, RuntimeError("Flex süresi doldu"))
    summary = headline_log.update(tmp_path, model, fetch=_fetch, today=NOW, feeds=FEEDS, model="gemini-test")
    assert summary["model_error"].startswith("RuntimeError: Flex süresi doldu")
    assert summary["waiting"] == 1 and summary["stored"] == 3  # parası ödenmiş öteki cevaplar yazılır
    rows = _all(tmp_path).set_index("title")
    fed = rows.loc["FED RAISES RATES BY 25 BP"]
    assert (fed["type"], fed["prompt_version"], fed["model"]) == ("", headline_log.WAITING, "")
    assert rows.loc["Petrol sert düştü", "type"] == "enerji:arz"
    assert "FED RAISES RATES BY 25 BP" not in set(headline_log.load(tmp_path / headline_log.FILE)["title"])
    # sonraki tarama: bekleyen başlık yeniden sınıflanır ve nadir tür aldığı için yine iki kez sorulur
    later = Rounds({"fed": "siyaset:hukumet"}, {"fed": "finans:banka"})
    summary = headline_log.update(tmp_path, later, fetch=_fetch, today=NOW + pd.Timedelta(hours=4), feeds=FEEDS,
                                  model="gemini-test")
    assert summary["reclassified"] == 1 and "model_error" not in summary and len(later.prompts) == 2
    fed = _all(tmp_path).set_index("title").loc["FED RAISES RATES BY 25 BP"]
    assert (fed["type"], fed["prompt_version"]) == (events.UNSURE, headline_log.PROMPT_VERSION)


def test_old_row_keeps_its_state_when_the_second_question_fails_during_reclassification(tmp_path, monkeypatch):
    headline_log.update(tmp_path, Rounds({"petrol": "enerji:arz"}), fetch=_fetch, today=NOW, feeds=FEEDS, model="eski")
    before = _all(tmp_path).set_index("title")
    monkeypatch.setattr(headline_log, "PROMPT_VERSION", "99")
    model = Rounds({"fed": "finans:temerrut", "petrol": "enerji:arz"}, RuntimeError("model yok"))
    summary = headline_log.update(tmp_path, model, fetch=_fetch, today=NOW + pd.Timedelta(hours=4), feeds=FEEDS,
                                  model="yeni")
    rows = _all(tmp_path).set_index("title")
    fed = rows.loc["FED RAISES RATES BY 25 BP"]
    assert fed.to_dict() == before.loc["FED RAISES RATES BY 25 BP"].to_dict()  # eski sürümde kalır: sonraki tarama sorar
    assert rows.loc["Petrol sert düştü", "prompt_version"] == "99" and rows.loc["Petrol sert düştü", "model"] == "yeni"
    assert summary["reclassified"] == 3 and summary["stale"] == 1 and summary["model_error"].startswith("RuntimeError")


# ---------- G-824 (Yağız 18.12): batch yolunda da nadir tür ikinci kez sorulur; iki cevap uyuşmazsa "belirsiz" ----------

FED = "FED RAISES RATES BY 25 BP"
COUP = {"fed": "siyaset:darbe"}  # sahte modelde bu başlık nadir tür alır


def _held(tmp_path):
    """Bekleyen 4 başlığın ilk batch cevabı geldi ve `FED`'e nadir tür verdi: o satır yazılmadı, ikinci işe gitti."""
    from test_causal_wiki_log import Jobs

    options, jobs, live = _backlog(tmp_path), Jobs(), Model()
    headline_log.update(tmp_path, live, today=_later(4), batch=jobs, **options)
    jobs.finish("batches/is-1", model=Model(kinds=COUP))
    summary = headline_log.update(tmp_path, live, today=_later(8), batch=jobs, **options)
    return options, jobs, live, summary


def test_batch_answer_with_a_rare_type_is_held_and_only_that_row_is_asked_again(tmp_path):
    _, jobs, live, summary = _held(tmp_path)
    rows = _all(tmp_path).set_index("title")
    assert rows.loc[FED, "prompt_version"] == headline_log.WAITING and rows.loc[FED, "type"] == ""  # henüz yazılmadı
    assert rows.loc["Petrol sert düştü", "type"] == "sert_dusus:BZ=F"  # öteki satırlar ilk cevapla yazıldı
    assert rows.loc["Petrol sert düştü", "prompt_version"] == headline_log.PROMPT_VERSION
    assert summary["batch"]["collected"] == 3 and summary["reclassified"] == 3 and summary["stale"] == 1
    assert summary["batch"]["second"] == 1 and summary["batch"]["sent"] == 1 and summary["batch"]["unsure"] == 0
    state = _batch_file(tmp_path)
    assert [first["type"] for first in state["second"].values()] == ["siyaset:darbe"] and state["tries"] == {}
    (request,) = jobs.sent["batches/is-2"]
    assert _asked_titles(request[1]) == [FED]  # ikinci iş sadece o satırı taşır; parası ödenmiş satır yeniden sorulmaz
    assert len(live.prompts) == 1  # canlı istek gitmez (tek canlı istek, taramanın yeni başlığıydı)


@pytest.mark.parametrize("second, kind, unsure", [(COUP, "siyaset:darbe", 0), ({}, "belirsiz", 1)])
def test_second_batch_answer_confirms_the_rare_type_or_the_row_is_stored_as_unsure(tmp_path, second, kind, unsure):
    options, jobs, live, _ = _held(tmp_path)
    jobs.finish("batches/is-2", model=Model(kinds=second))  # `kinds` boşken sahte model faiz artırımı der
    summary = headline_log.update(tmp_path, live, today=_later(12), batch=jobs, **options)
    fed = _all(tmp_path).set_index("title").loc[FED]
    assert (fed["type"], fed["prompt_version"], fed["model"]) == (kind, headline_log.PROMPT_VERSION, "gemini-test")
    assert summary["batch"]["collected"] == 1 and summary["batch"]["unsure"] == unsure and summary["stale"] == 0
    assert summary["batch"]["second"] == 0 and "second" not in _batch_file(tmp_path)
    headline_log.update(tmp_path, live, today=_later(16), batch=jobs, **options)
    assert len(jobs.sent) == 2 and len(live.prompts) == 1  # üçüncü kez sorulmaz


def test_first_answer_read_again_after_an_interrupted_scan_does_not_count_as_the_second_answer(tmp_path):
    options, jobs, live, _ = _held(tmp_path)
    state = _batch_file(tmp_path)
    first = dict(next(iter(state["second"].values())))
    assert first["job"] == "batches/is-1" and first["prompt_version"] == headline_log.PROMPT_VERSION
    # tarama kayıt yazılmadan kesilmiş gibi: ilk iş listede duruyor ve yeniden okunacak
    state["jobs"].insert(0, {"name": "batches/is-1", "model": "gemini-test", "sent": "2026-12-12T20:00:00Z",
                             "prompt_version": headline_log.PROMPT_VERSION,
                             "groups": [{"key": "g0", "rows": list(state["second"])}]})
    (tmp_path / headline_log.BATCH_FILE).write_text(json.dumps(state), encoding="utf-8")
    jobs.status["batches/is-1"]["answers"]["g0"]["text"] = json.dumps(
        [{"n": 1, "type": "siyaset:darbe", "region": "abd", "important": True, "summary": "Darbe."}])
    summary = headline_log.update(tmp_path, live, today=_later(12), batch=jobs, **options)
    fed = _all(tmp_path).set_index("title").loc[FED]
    assert fed["prompt_version"] == headline_log.WAITING and summary["batch"]["collected"] == 0  # tek cevapla yazılmaz
    assert summary["batch"]["second"] == 1 and len(jobs.sent) == 2  # ikinci iş zaten yolda: yeniden gönderilmez


def test_row_whose_second_batch_answer_never_comes_is_asked_live_by_the_live_rule(tmp_path):
    options, jobs, live, _ = _held(tmp_path)
    for number, hours in ((2, 12), (3, 16)):  # ikinci sorunun cevabı iki kez kullanılamaz geldi
        jobs.finish(f"batches/is-{number}", spoil={"g0"})
        summary = headline_log.update(tmp_path, live, today=_later(hours), batch=jobs, **options)
    assert len(jobs.sent) == 3 and len(live.prompts) == 2 and _asked_titles(live.prompts[1]) == [FED]
    fed = _all(tmp_path).set_index("title").loc[FED]
    assert (fed["type"], fed["model"]) == ("faiz_artis:USD", "gemini-canli")  # canlı yolun kendi cevabı (G-818 kuralıyla)
    assert summary["stale"] == 0 and summary["batch"]["second"] == 0
    summary = headline_log.update(tmp_path, live, today=_later(20), batch=jobs, **options)
    assert "second" not in _batch_file(tmp_path) and _batch_file(tmp_path)["tries"] == {}


def test_second_batch_answer_without_that_row_is_not_a_contradiction_and_the_row_is_asked_again(tmp_path):
    options, jobs, live, _ = _held(tmp_path)
    jobs.status["batches/is-2"] = {"state": "JOB_STATE_SUCCEEDED", "done": True, "error": "", "answers": {"g0": {
        "text": json.dumps([{"n": 7, "type": "diger", "region": "dunya", "important": False, "summary": ""}]),
        "finish": "", "counts": {}}}}  # cevapta bu başlığın satırı yok (başka numara)
    summary = headline_log.update(tmp_path, live, today=_later(12), batch=jobs, **options)
    fed = _all(tmp_path).set_index("title").loc[FED]
    assert fed["prompt_version"] == headline_log.WAITING and summary["batch"]["unsure"] == 0
    assert summary["batch"]["second"] == 1 and summary["batch"]["sent"] == 1 and len(jobs.sent) == 3  # yeniden soruldu
    assert list(_batch_file(tmp_path)["tries"].values()) == [1]


def test_first_answer_of_an_older_prompt_version_is_forgotten(tmp_path, monkeypatch):
    options, jobs, live, _ = _held(tmp_path)
    jobs.finish("batches/is-2", model=Model(kinds=COUP))
    monkeypatch.setattr(headline_log, "PROMPT_VERSION", "99")  # istem değişti: eski istemin iki cevabı da sayılmaz
    summary = headline_log.update(tmp_path, live, today=_later(12), batch=jobs, **options)
    assert summary["batch"]["second"] == 0 and "second" not in _batch_file(tmp_path)
    assert summary["batch"]["dead"] == ["batches/is-2 (eski istem sürümü)"] and len(jobs.sent) == 3
    jobs.finish("batches/is-3", model=Model())  # yeni istemin ilk cevabı nadir tür değil: doğrudan yazılır
    headline_log.update(tmp_path, live, today=_later(16), batch=jobs, **options)
    fed = _all(tmp_path).set_index("title").loc[FED]
    assert (fed["type"], fed["prompt_version"]) == ("faiz_artis:USD", "99")


# --- G-819: önem kuralı. Olayı en az N farklı kuruluş yazdıysa olay önemlidir; modelin işareti ayrı kalır. ---


def _breadth_record():
    """Uydurma kayıt: A olayını 4 kuruluş (AA'nın iki akışı tek kuruluş), B'yi 3, C'yi 2, D'yi 1 kuruluş yazdı."""
    rows = [("Anadolu Ajansı Ekonomi", "a", "1"), ("Anadolu Ajansı Güncel", "a", "1"), ("BBC World", "a", "1"),
            ("DW News", "a", "1"), ("Al Jazeera", "a", "0"),
            ("BBC World", "b", "1"), ("DW News", "b", "0"), ("Euronews", "b", "0"),
            ("BBC World", "c", "0"), ("DW News", "c", "0"),
            ("Anadolu Ajansı Ekonomi", "d", "1"), ("Anadolu Ajansı Dünya", "d", "1"),
            ("BBC World", "", "1"), ("BBC World", "", "0")]
    frame = pd.DataFrame([{"source": source, "event": f"20261214-olay-{event}" if event else "", "important": mark,
                           "type": "diger", "title": f"Başlık {number}", "seen_utc": "2026-12-14T10:00:00Z"}
                          for number, (source, event, mark) in enumerate(rows)])
    waiting = {"source": "BBC World", "event": "", "important": "0", "type": "", "title": "Bekleyen başlık",
               "seen_utc": "2026-12-14T10:00:00Z"}  # sınıflanmamış satır: model bakmadı, ölçüme girmez
    return pd.concat([frame, pd.DataFrame([waiting])], ignore_index=True).reindex(
        columns=list(headline_log.ALL_COLUMNS), fill_value="")


def test_event_breadth_counts_distinct_organisations_not_feeds():
    frame = _breadth_record()
    assert list(headline_log.breadth(frame)) == [*["4"] * 5, *["3"] * 3, "2", "2", "1", "1", "0", "0", "0"]
    assert list(headline_log.breadth(frame.iloc[:0])) == []


def test_importance_measure_gives_event_counts_and_agreement_with_the_model_mark_for_each_level():
    got = headline_log.measure_breadth(_breadth_record())
    assert (got["rows"], got["events"], got["model_rows"]) == (14, 4, 8)  # bekleyen satır sayılmaz
    # elle: N=2 → A, B, C (10 başlık; 5'ini model de işaretledi; 14 başlığın 6'sında iki yöntem aynı şeyi söylüyor);
    # C olayında modelin işaretlediği başlık yok (`unmarked`)
    assert got["levels"]["2"] == {"events": 3, "rows": 10, "both": 5, "agreement": 0.429, "unmarked": 1}
    assert got["levels"]["3"] == {"events": 2, "rows": 8, "both": 5, "agreement": 0.571, "unmarked": 0}
    assert got["levels"]["4"] == {"events": 1, "rows": 5, "both": 4, "agreement": 0.643, "unmarked": 0}
    assert got["chosen"] == headline_log.IMPORTANT_ORGS == 3  # seçilen N: KARARLAR.md (19.12, G-819)


def test_measure_command_prints_the_levels_from_the_record_and_writes_nothing(tmp_path, capsys):
    record = tmp_path / "kayit"
    record.mkdir()
    _breadth_record().to_csv(record / headline_log.all_file("2026-12"), index=False)
    capsys.readouterr()
    assert headline_log.main(["--klasor", str(record), "--onem-olc"]) == 0
    got = json.loads(capsys.readouterr().out)
    assert sorted(got["levels"]) == ["2", "3", "4"] and got["levels"]["3"]["events"] == 2
    assert [path.name for path in record.iterdir()] == [headline_log.all_file("2026-12")]  # ölçüm dosya yazmaz


def test_scheduled_archive_carries_the_organisation_count_and_the_log_keeps_only_the_model_mark(tmp_path):
    from vela.causal import headline_archive

    feeds = (news.Source("aa_ekonomi", "Anadolu Ajansı Ekonomi", "TR", url="https://aa.example/ekonomi"),
             news.Source("aa_dunya", "Anadolu Ajansı Dünya", "TR", url="https://aa.example/dunya"),
             news.Source("bbc_dunya", "BBC World", "UK", url="https://bbc.example/rss"))
    pages = {"https://aa.example/ekonomi": _feed(("Fed faizi artırdı", "https://aa.example/1", "2026-12-12 14:00")),
             "https://aa.example/dunya": _feed(("Fed kararı piyasaları sarstı", "https://aa.example/2", "2026-12-12 14:10")),
             "https://bbc.example/rss": _feed(("Fed raises rates", "https://bbc.example/1", "2026-12-12 14:20"),
                                              ("Sıradan haber", "https://bbc.example/2", "2026-12-12 14:30"))}
    headline_log.update(tmp_path / "kayit", Model(events={"fed": "fed-faiz-karari"}), fetch=lambda url: pages[url],
                        today=NOW, feeds=feeds)
    record = headline_log.load(tmp_path / "kayit" / headline_log.all_file("2026-12"), headline_log.ALL_COLUMNS)
    assert "orgs" not in record.columns and sorted(record["important"]) == ["0", "1", "1", "1"]  # kayıt: modelin işareti
    headline_log.archive(tmp_path / "kayit", tmp_path / "arsiv")
    rows = headline_archive.read(tmp_path / "arsiv").set_index("title")
    assert rows.loc["Fed faizi artırdı", "orgs"] == rows.loc["Fed raises rates", "orgs"] == "2"  # AA iki akışla tek kuruluş
    assert rows.loc["Sıradan haber", "orgs"] == "0" and rows.loc["Sıradan haber", "important"] == "0"


# ---------- G-1050 (Yağız 23.12): yeni başlıklar da Batch API ile (Flex cevap vermiyor, taramalar kırmızı bitiyordu) ----------


def test_deferred_new_headlines_go_to_the_batch_job_of_the_same_scan_without_a_live_request(tmp_path):
    from test_causal_wiki_log import Jobs

    options, jobs, live = _backlog(tmp_path), Jobs(), Model()
    summary = headline_log.update(tmp_path, live, today=_later(4), batch=jobs, defer=True, **options)
    assert live.prompts == [] and "model_error" not in summary
    assert summary["new"] == 1 and summary["waiting"] == 1 and summary["stored"] == 0 and summary["stale"] == 4
    assert summary["batch"]["sent"] == 5 and summary["batch"]["jobs"] == 1
    (requests,) = jobs.sent.values()
    assert "Yepyeni haber" in requests[0][1]
    rows = _all(tmp_path)
    assert len(rows) == 5 and set(rows["prompt_version"]) == {headline_log.WAITING}
    jobs.finish("batches/is-1", model=Model())
    done = headline_log.update(tmp_path, live, today=_later(8), batch=jobs, defer=True, **options)
    assert done["batch"]["collected"] == 5 and done["waiting"] == 0 and done["stale"] == 0 and live.prompts == []
    rows = _all(tmp_path)
    assert len(rows) == 5 and set(rows["prompt_version"]) == {headline_log.PROMPT_VERSION}
    assert sorted(headline_log.load(tmp_path / headline_log.FILE)["type"]) == ["faiz_artis:USD", "sert_dusus:BZ=F"]


def test_deferred_first_scan_sends_every_headline_and_filtered_ones_are_not_sent(tmp_path):
    from test_causal_wiki_log import Jobs

    jobs, live = Jobs(), Model()
    pages = lambda url: _feed(("Fed faizi artırdı", "https://bir.example/fed", "2026-12-12 14:00"),  # noqa: E731
                              ("Celebrity wedding photos", "https://bir.example/magazin", "2026-12-12 14:05"))
    summary = headline_log.update(tmp_path, live, fetch=pages, today=NOW, feeds=FEEDS[:1], batch=jobs, defer=True,
                                  skip=_magazine)
    assert live.prompts == [] and summary["filtered"] == 1 and summary["waiting"] == 1 and summary["batch"]["sent"] == 1
    (requests,) = jobs.sent.values()
    assert "Fed faizi" in requests[0][1] and "Celebrity" not in requests[0][1]
    rows = _all(tmp_path).set_index("title")
    assert rows.loc["Celebrity wedding photos", "model"] == headline_log.prefilter.MARK
    assert rows.loc["Fed faizi artırdı", "prompt_version"] == headline_log.WAITING


def test_deferred_headlines_are_kept_when_the_batch_job_is_refused_or_the_job_list_is_broken(tmp_path):
    from test_causal_wiki_log import Jobs
    from vela.research.gemini import QuotaExhausted

    live = Model()
    options = {"fetch": _fetch, "feeds": FEEDS, "defer": True, "unavailable": (QuotaExhausted,)}
    refused = Jobs(refuse=QuotaExhausted("sıra dolu"))
    summary = headline_log.update(tmp_path, live, today=NOW, batch=refused, **options)
    assert "sıra dolu" in summary["batch"]["error"] and summary["waiting"] == 4 and live.prompts == []
    assert len(_all(tmp_path)) == 4
    jobs = Jobs()
    again = headline_log.update(tmp_path, live, today=_later(4), batch=jobs, **options)
    assert again["batch"]["sent"] == 4 and again["new"] == 0 and again["stale"] == 4
    broken = tmp_path / "bozuk"
    broken.mkdir()
    (broken / headline_log.BATCH_FILE).write_text("{bozuk", encoding="utf-8")
    summary = headline_log.update(broken, live, today=NOW, batch=Jobs(), **options)
    assert "okunamıyor" in summary["batch"]["error"] and len(_all(broken)) == 4 and live.prompts == []


def test_main_defers_new_headlines_with_batch_unless_told_to_ask_them_live(tmp_path, monkeypatch):
    from vela.research import gemini

    class Proposer:
        model, last, tokens = gemini.DEFAULT_PAID_MODEL, {}, {}

        def __init__(self, keys, **options):
            pass

        def ask(self, prompt, schema=None):
            return "[]"

    given = []
    monkeypatch.setattr("vela.research.gemini.GeminiProposer", Proposer)
    monkeypatch.setattr("vela.research.keys.load_keys", lambda *a, **k: {"free": "anahtar", "paid": ""})
    monkeypatch.setattr(headline_log, "update", lambda folder, ask, **options: given.append(options) or {
        "time": "2026-12-23T08:00:00Z"})
    base = ["--klasor", str(tmp_path)]
    assert headline_log.main([*base, "--bekleyen", "batch"]) == 0
    assert headline_log.main([*base, "--bekleyen", "batch", "--yeni", "canli"]) == 0
    assert headline_log.main(base) == 0
    assert [bool(options.get("defer")) for options in given] == [True, False, False]


# ---------- G-1655, G-1656 (26.12.2026): gereksiz başlık (filtreye takılan, modelin önemsiz dediği) kaydedilmez ----------


def test_filtered_and_unimportant_headlines_are_not_stored_but_are_counted_and_not_asked_again(tmp_path):
    model = Model()
    options = {"fetch": _fetch, "feeds": FEEDS, "model": "gemini-test", "skip": _magazine, "discard": True}
    summary = headline_log.update(tmp_path, model, today=NOW, **options)
    assert summary["new"] == 4 and summary["filtered"] == 1 and summary["unimportant"] == 1 and summary["unlabelled"] == 0
    assert summary["stored"] == summary["added"] == 2 and "filter_error" not in summary
    assert set(_all(tmp_path)["important"]) == {"1"} and len(_all(tmp_path)) == 2
    assert len(headline_log.load(tmp_path / headline_log.FILE)) == 2  # önemli kayıt eskisi gibi
    for hours in (4, 8):  # başlıklar akışta duruyor: kayıtta olmasalar da yeniden sorulmaz ve sayılmazlar
        again = headline_log.update(tmp_path, model, today=_later(hours), **options)
        assert again["new"] == again["filtered"] == again["unimportant"] == 0 and len(model.prompts) == 1


def test_unstored_headline_still_in_the_feed_is_not_asked_again_after_a_long_pause(tmp_path):
    feeds = (news.Source("bir", "Birinci Ajans", "US", url="https://bir.example/rss"),)
    old = _feed(("Sıradan haber", "https://bir.example/1", "2026-12-12 14:00"))
    model = Model()
    options = {"fetch": lambda url: old, "feeds": feeds, "discard": True}
    assert headline_log.update(tmp_path, model, today=NOW, **options)["unimportant"] == 1 and len(_all_or_none(tmp_path)) == 0
    pause = NOW + pd.Timedelta(days=headline_log.SEEN_DAYS + 2)  # tarama 6 gün durdu; pencere o kadar geriye okur
    summary = headline_log.update(tmp_path, model, today=pause, **options)
    assert summary["scanned"] == 1 and summary["new"] == 0 and len(model.prompts) == 1


def _all_or_none(folder):
    return _all(folder) if list(folder.glob(headline_log.ALL_PREFIX + "*.csv")) else []


def test_headline_the_model_did_not_answer_or_marked_important_over_the_cap_is_kept(tmp_path, monkeypatch):
    monkeypatch.setattr(headline_log, "MAX_ITEMS", 1)  # iki önemli başlıktan biri sınıra takılır
    summary = headline_log.update(tmp_path, Model(skip="celebrity"), fetch=_fetch, today=NOW, feeds=FEEDS, discard=True)
    rows = _all(tmp_path)
    assert summary["unimportant"] == 1 and summary["unlabelled"] == 1 and summary["added"] == 1 and len(rows) == 3
    assert sorted(zip(rows["type"], rows["important"], strict=True))[0] == ("", "0")  # cevapsız kalan başlık
    assert set(rows[rows["type"] != ""]["type"]) == {"faiz_artis:USD", "sert_dusus:BZ=F"}


def test_waiting_headline_leaves_the_log_when_its_batch_answer_says_unimportant(tmp_path):
    from test_causal_wiki_log import Jobs
    from vela.causal import headline_archive, scan_health

    jobs, live, kayit, arsiv = Jobs(), Model(), tmp_path / "kayit", tmp_path / "arsiv"
    options = {"fetch": _fetch, "feeds": FEEDS, "batch": jobs, "defer": True, "discard": True}
    first = headline_log.update(kayit, live, today=NOW, **options)
    assert first["waiting"] == 4 and first["unimportant"] == 0 and len(_all(kayit)) == 4  # cevap gelene kadar bekler
    assert headline_log.archive(kayit, arsiv, allow_shrink=0)
    jobs.finish("batches/is-1", model=Model())
    done = headline_log.update(kayit, live, today=_later(4), **options)
    assert done["batch"]["collected"] == done["reclassified"] == 4 and done["unimportant"] == 2 and done["stale"] == 0
    assert len(_all(kayit)) == 2 and set(_all(kayit)["important"]) == {"1"}
    # çıkarılan satırlar arşivin küçülme korumasına takılmaz
    drops = scan_health.load(kayit)["drops"]
    assert drops == 2 and headline_log.archive(kayit, arsiv, allow_shrink=drops)
    assert headline_archive.read_manifest(arsiv)["rows"] == 2
    after = headline_log.update(kayit, live, today=_later(8), **options)
    assert after["new"] == 0 and len(jobs.sent) == 1 and live.prompts == []  # ikinci kez gönderilmez


def test_waiting_headline_leaves_the_log_when_the_live_answer_says_unimportant(tmp_path):
    options = _backlog(tmp_path)
    summary = headline_log.update(tmp_path, Model(), today=_later(4), discard=True, **options)
    assert summary["reclassified"] == 4 and summary["unimportant"] == 3  # bekleyen ikisi + yeni gelen
    assert set(_all(tmp_path)["important"]) == {"1"} and len(_all(tmp_path)) == 2


def test_rows_classified_before_the_rule_stay_even_when_asked_again(tmp_path, monkeypatch):
    headline_log.update(tmp_path, Model(), fetch=_fetch, today=NOW, feeds=FEEDS)  # eski düzen: 4 satır, 2'si önemsiz
    monkeypatch.setattr(headline_log, "PROMPT_VERSION", "99")
    summary = headline_log.update(tmp_path, Model(), fetch=_fetch, today=_later(4), feeds=FEEDS, discard=True)
    assert summary["reclassified"] == 4 and summary["unimportant"] == 0 and len(_all(tmp_path)) == 4


def test_unstored_headline_still_counts_as_an_organisation_of_its_event_and_keeps_the_event_open(tmp_path):
    from vela.causal import headline_archive

    kayit, arsiv = tmp_path / "kayit", tmp_path / "arsiv"
    feeds = tuple(news.Source(code, title, "US", url=f"https://{code}.example/rss")
                  for code, title in (("bir", "Birinci Ajans"), ("iki", "İkinci Ajans")))
    pages = {"https://bir.example/rss": _feed(("Banka toplantısı", "https://bir.example/1", "2026-12-12 14:00"))}
    model = Model(events={"toplant": "bank-emergency-meeting", "fed": "bank-emergency-meeting"})
    options = {"fetch": lambda url: pages.get(url) or _feed(), "feeds": feeds, "discard": True}
    headline_log.update(kayit, model, today=NOW, **options)
    text = (kayit / headline_log.TRACE_FILE).read_text(encoding="utf-8")
    assert "20261212-bank-emergency-meeting" in text and "Banka" not in text and "https" not in text  # başlık saklanmaz
    pages["https://iki.example/rss"] = _feed(("Fed acil toplandı", "https://iki.example/2", "2026-12-13 10:00"))
    headline_log.update(kayit, model, today=NOW + pd.Timedelta(days=1), **options)
    assert "- bank-emergency-meeting: bank emergency meeting" in model.prompts[-1]  # açık olay istemde görünür
    headline_log.archive(kayit, arsiv)
    (row,) = headline_archive.read(arsiv).to_dict("records")
    assert row["event"] == "20261212-bank-emergency-meeting" and row["orgs"] == "2"  # aynı olay, iki kuruluş
    headline_log.update(kayit, model, today=NOW + pd.Timedelta(days=headline_log.TRACE_DAYS + 5), **{
        **options, "fetch": lambda url: _feed(("Yeni toplantı", "https://bir.example/9", "2027-03-27 10:00"))})
    assert "20261212" not in (kayit / headline_log.TRACE_FILE).read_text(encoding="utf-8")  # eski izler birikmez


def _busy(filtered, total):
    return lambda url: _feed(*((f"{'Celebrity' if k < filtered else 'Petrol'} haberi {k}", f"https://bir.example/{k}",
                                "2026-12-12 14:00") for k in range(total)))


def test_scan_that_filters_too_many_headlines_keeps_them_marked_and_reports_it(tmp_path):
    from vela.causal import prefilter

    options = {"today": NOW, "feeds": FEEDS[:1], "skip": _magazine, "discard": True}
    summary = headline_log.update(tmp_path / "bozuk", Model(), fetch=_busy(30, 50), **options)
    assert summary["filtered"] == 30 and "30" in summary["filter_error"] and summary["unlabelled"] == 0
    assert (_all(tmp_path / "bozuk")["model"] == prefilter.MARK).sum() == 30  # akıştan düşen başlık geri gelmez
    summary = headline_log.update(tmp_path / "olagan", Model(), fetch=_busy(10, 50), **options)
    assert summary["filtered"] == 10 and "filter_error" not in summary
    assert (_all(tmp_path / "olagan")["model"] == prefilter.MARK).sum() == 0
    small = headline_log.update(tmp_path / "az", Model(), fetch=_busy(3, 5), **options)  # az başlıkta pay söylenmez
    assert "filter_error" not in small


def test_main_discards_useless_headlines_logs_the_counts_and_turns_red_on_a_filter_flood(tmp_path, monkeypatch):
    from vela.causal import scan_health

    class Proposer:
        model, last, tokens = "gemini-test", {}, {}

        def __init__(self, keys, **options):
            pass

        def ask(self, prompt, schema=None):
            return "[]"

    # günlük dosyası bu sütunlardan önce başlamış: eski satır durur, yeni sütunları boştur
    old = [column for column in scan_health.RUN_COLUMNS if column not in ("filtered", "unimportant")]
    (tmp_path / scan_health.RUN_FILE).write_text(",".join(old) + "\n2026-12-25T08:00:00Z" + "," * (len(old) - 1) + "\n",
                                                 encoding="utf-8")
    given, answers = {}, [{"time": "2026-12-26T12:00:00Z", "filtered": 40, "filter_error": "ön filtre çok eledi"},
                          {"time": "2026-12-26T08:00:00Z", "filtered": 3, "unimportant": 70}]
    monkeypatch.setattr("vela.research.gemini.GeminiProposer", Proposer)
    monkeypatch.setattr(headline_log, "update", lambda folder, ask, **options: given.update(options) or answers.pop())
    assert headline_log.main(["--klasor", str(tmp_path)]) == 0 and given["discard"] is True
    assert headline_log.main(["--klasor", str(tmp_path)]) == 1
    frame = pd.read_csv(tmp_path / scan_health.RUN_FILE, dtype=str, keep_default_na=False)
    assert list(frame["filtered"]) == ["", "3", "40"] and list(frame["unimportant"]) == ["", "70", ""]
    assert frame["error"].iloc[-1] == "ön filtre çok eledi"


def test_failed_archive_upload_does_not_trip_the_shrink_guard_at_the_next_scan(tmp_path, monkeypatch):
    """Kayıt gönderildi ama arşiv sürüme yüklenemedi: sonraki tarama eski içerik listesini indirir."""
    import shutil

    from vela.causal import headline_archive

    class Proposer:
        model, last, tokens = "gemini-test", {}, {}

        def __init__(self, keys, **options):
            self.ask = Model()

    kayit, surum = tmp_path / "kayit", tmp_path / "surum"
    headline_log.update(kayit, Tired(), fetch=_fetch, today=NOW, feeds=FEEDS, unavailable=(Down,))  # 4 bekleyen başlık
    headline_log.archive(kayit, surum)
    real, hours = headline_log.update, iter((4, 8, 12))
    monkeypatch.setattr("vela.research.gemini.GeminiProposer", Proposer)
    monkeypatch.setattr(headline_log, "update", lambda folder, ask, **options: real(folder, ask, **{
        **options, "fetch": _fetch, "feeds": FEEDS, "today": _later(next(hours))}))

    def scan(name):
        shutil.copytree(surum, tmp_path / name)  # sürümden indirilen
        code = headline_log.main(["--klasor", str(kayit), "--arsiv", str(tmp_path / name)])
        return code, json.loads((kayit / headline_log.SUMMARY_FILE).read_text(encoding="utf-8")), tmp_path / name

    code, summary, _ = scan("bir")  # yükleme düştü: `surum` eski kaldı
    assert code == 0 and summary["unimportant"] == 2
    code, summary, written = scan("iki")
    assert code == 0 and "archive_error" not in summary and headline_archive.read_manifest(written)["rows"] == 2
    shutil.rmtree(surum)
    shutil.copytree(written, surum)  # bu kez yüklendi: izin bitti, kırpılan kayıt yine yakalanır
    path = kayit / headline_log.all_file("2026-12")
    for file in (path, kayit / headline_log.FILE):
        columns = headline_log.ALL_COLUMNS if file == path else headline_log.COLUMNS
        headline_log.load(file, columns).iloc[:1].to_csv(file, index=False)
    code, summary, _ = scan("uc")
    assert code == 1 and "2 satır yerine 1" in summary["archive_error"]


def test_waiting_headline_whose_two_batch_answers_differ_is_kept_even_if_the_second_says_unimportant(tmp_path):
    """İlk cevap nadir bir tür ve "önemli" dedi, ikincisi önemsiz: kesin gereksiz değildir, kaydı silinmez."""
    options, jobs, live, _ = _held(tmp_path)
    jobs.finish("batches/is-2", model=Model(plain="fed"))
    summary = headline_log.update(tmp_path, live, today=_later(12), batch=jobs, discard=True, **options)
    assert _all(tmp_path).set_index("title").loc[FED, "type"] == events.UNSURE and summary["unimportant"] == 0
