"""G-780: haber olay kaydı. RSS başlıkları bir kez sınıflanır, önemliler kayda eklenir; model ve istem sürümü saklanır."""

import json
import re

import pandas as pd
import pytest
from test_causal_headlines import FEEDS, NOW, _feed, _fetch

from vela.causal import headline_log, headlines
from vela.data import news


class Model:
    """Sahte Gemini: istemdeki başlıklardan "Fed" geçeni faiz artırımı, "Petrol" geçeni petrol düşüşü sayar."""

    def __init__(self, fail: bool = False):
        self.prompts: list[str] = []
        self.fail = fail

    def __call__(self, prompt: str, schema: dict | None = None) -> str:
        self.prompts.append(prompt)
        if self.fail:
            raise RuntimeError("kota doldu")
        out = []
        for number, title in re.findall(r"^(\d+)\. \[[^\]]+\] (.+)$", prompt, re.M):
            if "fed" in title.lower():
                out.append({"n": int(number), "type": "faiz_artis:USD", "region": "abd", "summary": "Fed faizi artırdı."})
            elif "petrol" in title.lower():
                out.append({"n": int(number), "type": "sert_dusus:BZ=F", "region": "uzay", "summary": "Petrol düştü."})
        return json.dumps(out)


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
    page = _feed(("Fed kararı tarihsiz", "https://t.example/1", None))
    model = Model()
    for day in range(headline_log.SEEN_DAYS + 3):
        headline_log.update(tmp_path, model, fetch=lambda url: page, today=NOW + pd.Timedelta(days=day), feeds=feeds)
    assert len(model.prompts) == 1 and len(headline_log.load(tmp_path / headline_log.FILE)) == 1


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
    assert len(model.prompts) == 2  # BATCH = 150
    assert summary["added"] == 2 * headline_log.MAX_ITEMS  # çağrı başına en çok MAX_ITEMS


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


def test_main_without_key_exits_2(tmp_path, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("VELA_ANAHTAR_DOSYASI", str(tmp_path / "yok.env"))
    assert headline_log.main(["--klasor", str(tmp_path)]) == 2


def test_extra_feed_sites_include_page_hosts_and_extra_world_feeds_count_as_politics():
    sites = headlines.sites(headlines.EXTRA_FEEDS)
    assert {"dunya.com", "asia.nikkei.com", "wsj.com", "ft.com", "haaretz.com", "tass.com", "meduza.io"} <= sites
    rows, _ = headlines.collect(lambda url: _feed(("Ateşkes görüşmesi", "https://tass.com/1", "2026-12-12 15:00")), NOW,
                                feeds=tuple(s for s in headlines.EXTRA_FEEDS if s.code == "tass"))
    assert rows[0]["topic"] == "siyaset"
