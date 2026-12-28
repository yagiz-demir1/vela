"""G-1990: Başlıklar → Kaynaklar (`/api/news/sources`): her haber kaynağının durumu ve son taramalar."""

import json
import os
from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from vela.causal import headline_archive, headline_log
from vela.data import news, news_sync, pack_sync
from vela.web.app import create_app

BASE = "http://127.0.0.1:8000"


def _source(code, title, status="tamam", reads="1111", **more):
    return {"code": code, "title": title, "status": status, "reads": reads, "last_ok": "2026-12-20T08:00:00Z",
            "fresh": "2026-12-20T07:00:00Z", "since": "", "detail": "", **more}


STATUS = {"feeds": [], "gaps": [],
          "sources": [_source("fed", "Fed"), _source("mee", "Middle East Eye", "aksak", "0101", detail="2/4")],
          "runs": [{"time": "2026-12-20T04:00:00Z", "scanned": 900, "new": 12}, {"time": "2026-12-20T08:00:00Z", "scanned": 910, "new": 7}]}


@pytest.fixture
def client(tmp_path):
    folder = Path(os.environ["VELA_NEDENSELLIK_DIR"])
    folder.mkdir(parents=True, exist_ok=True)
    news.save([{"id": "1", "source": "kap", "title": "THYAO Özel Durum", "url": "https://kap.org.tr/1",
                "published_utc": "2026-12-20T09:00:00Z", "first_seen_utc": "2026-12-20T09:05:00Z"},
               {"id": "2", "source": "nsm", "title": "AZN.L Result", "url": "https://nsm.example/2",
                "published_utc": "2026-11-20T09:00:00Z", "first_seen_utc": "2026-11-20T09:05:00Z"}], folder / "haberler.csv")
    (folder / news_sync.STATE_FILE).write_text(json.dumps({
        "read_utc": "2026-12-20T10:00:00Z",
        "reads": {"kap": {"time": "2026-12-20T10:00:00Z", "ok": True}, "boe": {"time": "2026-12-20T10:00:00Z", "ok": False}}}),
        encoding="utf-8")
    yield TestClient(create_app(source=lambda t, s, e: pd.DataFrame(), store_root=tmp_path / "depo",
                                results_db=tmp_path / "s.sqlite"), base_url=BASE)
    (folder / news_sync.STATE_FILE).unlink()


def _archive(status):
    item = dict.fromkeys(headline_log.ALL_COLUMNS, "")
    item.update(seen_utc="2026-12-20T08:00:00Z", published_utc="2026-12-20T08:00:00Z", date="2026-12-20", source="Reuters",
                region="dunya", type="diger", title="Bir haber", url="https://example.com/a")
    headline_archive.add(pack_sync.default_dir(), pd.DataFrame([item]), status=status)


def _read(client):
    body = client.get("/api/news/sources").json()
    return body, {row["code"]: row for row in body["sources"]}


def test_every_source_has_a_state_from_the_scan_or_from_this_computer(client):
    _archive(STATUS)
    body, rows = _read(client)
    assert set(news.SOURCES) <= set(rows) and rows["mee"]["group"] == "arsiv" and rows["mee"]["detail"] == "2/4"
    assert rows["fed"]["group"] == "basliklar" and rows["fed"]["reads"] == "1111" and rows["fed"]["status"] == "tamam"
    assert rows["fed"]["title"] == news.SOURCES["fed"].title  # iki listede aynı adla
    assert rows["kap"]["status"] == "tamam" and rows["kap"]["last_ok"] == "2026-12-20T10:00:00Z"
    assert rows["kap"]["fresh"] == "2026-12-20T09:00:00Z"
    assert rows["nsm"]["status"] == "sessiz" and rows["nsm"]["since"] == "2026-11-20T09:00:00Z"
    assert rows["boe"]["status"] == "hata"  # taramanın bilgisi yok, bu bilgisayar da okuyamadı
    assert rows["ecb"]["status"] == "yok"
    assert [run["new"] for run in body["runs"]] == [12, 7] and body["updated"] == "2026-12-20T10:00:00Z"


def test_old_or_broken_scan_status_does_not_break_the_page(client):
    body, rows = _read(client)
    assert set(rows) == set(news.SOURCES) and body["runs"] == []  # arşiv hiç inmedi
    old = {"feeds": [{"code": "abc", "title": "ABC", "status": "hata", "since": "2026-12-17T08:00:00Z", "days": 2}], "gaps": []}
    _archive(old)
    assert _read(client)[1]["abc"]["since"] == "2026-12-17T08:00:00Z"  # G-1990'dan eski liste: yalnız sorunlular
    path = pack_sync.default_dir() / headline_archive.MANIFEST
    manifest = json.loads(path.read_text(encoding="utf-8"))
    for broken in ("metin", {"sources": "x", "runs": 5}, {"sources": [3, {"code": "a", "status": "?"}], "runs": [{"new": "x"}, None]}):
        path.write_text(json.dumps({**manifest, "status": broken}), encoding="utf-8")
        body, rows = _read(client)
        assert set(rows) == set(news.SOURCES) and body["runs"] == []


def test_refresh_remembers_which_source_was_read(tmp_path, monkeypatch):
    def run(path, *, sources, now, **_):
        return {"time": now, "new": 0, "total": 0, "items": {}, "failed": {"fed": "OSError: ağ yok"}, "sources": len(sources), "health": {}}

    monkeypatch.setattr(news_sync.news, "run", run)
    path = tmp_path / "haberler.csv"
    news_sync.refresh(path, secret=None, now="2026-12-20T10:00:00Z")
    reads = news_sync.last_reads(path)
    assert reads["sources"]["fed"] == {"time": "2026-12-20T10:00:00Z", "ok": False} and reads["archive"] == ""
    news_sync.refresh(path, get=lambda *_: ",".join(news.COLUMNS) + "\n", secret="x", now="2026-12-20T10:05:00Z")
    reads = news_sync.last_reads(path)
    assert reads["archive"] == reads["list"] == "2026-12-20T10:05:00Z"
    assert reads["sources"]["kap"] == {"time": "2026-12-20T10:00:00Z", "ok": True}  # 30 dakika dolmadan yeniden okunmaz


def test_an_old_archive_download_does_not_hide_a_failed_read(client):
    """G-1990: arşiv bir kez inmiş olsa da sonradan okunamayan kaynak hatalıdır; hatadan sonra inen arşiv yerini tutar."""
    path = Path(os.environ["VELA_NEDENSELLIK_DIR"]) / news_sync.STATE_FILE
    state = json.loads(path.read_text(encoding="utf-8"))
    state["reads"]["kap"]["ok"] = False
    for archive, expected in (("2026-12-19T10:00:00Z", "hata"), ("2026-12-20T10:00:00Z", "tamam")):
        path.write_text(json.dumps({**state, "archive_read_utc": archive}), encoding="utf-8")
        assert _read(client)[1]["kap"]["status"] == expected
