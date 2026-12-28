"""G-1950, G-1951: KAP bildirim başlıklarının beş yıllık geçmişi (`vela.data.kap_history`, `vela.data.company_filings`)."""

import json

import pandas as pd
import pytest

from vela.data import company_filings, kap, kap_history, pack_sync


def disclosure(index, when, codes="THYAO", subject="Özel Durum Açıklaması", summary="Uçak siparişi"):
    return {"disclosureIndex": index, "publishDate": when, "stockCodes": codes, "subject": subject, "summary": summary}


ROWS = [disclosure(3, "05.03.2024 18:30:05", summary="Uçak  siparişi\n"),
        disclosure(1, "04.03.2024 00:10:00", "YKB, YKBNK", "Finansal Rapor", None),
        disclosure(2, "04.03.2024 09:00:00", "IZLENMEYEN"),
        disclosure(4, "05.03.2024 19:00:00", subject="Payların Geri Alınmasına İlişkin Bildirim"),
        disclosure(5, "okunamaz")]
SYMBOLS = {"THYAO.IS", "YKBNK.IS"}


@pytest.fixture
def folder(tmp_path):
    kap_history.write(tmp_path, kap_history.rows(ROWS, SYMBOLS), "2026-12-27")
    return tmp_path


def test_history_keeps_subject_and_summary_apart_in_utc_without_routine_ones():
    assert kap_history.rows(ROWS, SYMBOLS) == [("THYAO.IS", "2024-03-05T15:30:05Z", 3, "Özel Durum Açıklaması", "Uçak siparişi"),
                                               ("YKBNK.IS", "2024-03-03T21:10:00Z", 1, "Finansal Rapor", "")]


def test_disclosure_seen_twice_is_stored_once():
    assert kap_history.rows([*ROWS, *ROWS], SYMBOLS) == kap_history.rows(ROWS, SYMBOLS)


def test_turkish_company_reads_its_history_before_the_archive(folder):
    archive = [{"source": "kap", "title": "THYAO Özel Durum Açıklaması: Uçak siparişi", "url": kap.DETAIL_URL.format(index=3),
                "published_utc": "2024-03-05T15:30:05Z"},  # dosyada da var
               {"source": "kap", "title": "THYAO Yeni İş İlişkisi", "url": kap.DETAIL_URL.format(index=9), "published_utc": "2026-12-28T07:00:00Z"}]
    assert company_filings.read("THYAO.IS", archive, folder=folder) == [
        {"at": "2024-03-05T15:30:05Z", "codes": [], "title": "Özel Durum Açıklaması: Uçak siparişi", "url": "https://www.kap.org.tr/tr/Bildirim/3"},
        {"at": "2026-12-28T07:00:00Z", "codes": [], "title": "Yeni İş İlişkisi", "url": "https://www.kap.org.tr/tr/Bildirim/9"}]


def test_summary_that_repeats_the_subject_is_written_once(tmp_path):
    kap_history.write(tmp_path, kap_history.rows([disclosure(7, "05.03.2024 18:30:05", subject="Yeni İş İlişkisi", summary="Yeni İş İlişkisi")], SYMBOLS), "2026-12-27")
    assert [row["title"] for row in company_filings.read("THYAO.IS", [], folder=tmp_path)] == ["Yeni İş İlişkisi"]


def test_history_is_read_from_the_private_pack_folder(folder, monkeypatch):
    monkeypatch.setattr(pack_sync, "default_dir", lambda: folder)
    assert [row["title"] for row in company_filings.read("YKBNK.IS", [])] == ["Finansal Rapor"]


def test_new_pack_file_replaces_the_one_in_memory(folder):
    assert company_filings.complete("THYAO.IS", folder=folder) and len(company_filings.read("THYAO.IS", [], folder=folder)) == 1
    kap_history.write(folder, kap_history.rows([*ROWS, disclosure(6, "06.03.2024 10:00:00")], SYMBOLS), "2026-12-28")
    assert len(company_filings.read("THYAO.IS", [], folder=folder)) == 2


def test_missing_or_broken_history_leaves_the_archive(tmp_path):
    assert company_filings.read("THYAO.IS", [], folder=tmp_path) == []
    (tmp_path / kap_history.FILE).write_bytes(b"bozuk")
    assert company_filings.read("THYAO.IS", [], folder=tmp_path) == []
    assert not company_filings.complete("THYAO.IS", folder=tmp_path) and company_filings.complete("AAPL", folder=tmp_path)


def test_program_downloads_the_history_with_the_pack(folder, tmp_path):
    remote = {name: (folder / name).read_bytes() for name in (kap_history.FILE, kap_history.MANIFEST)}

    def get(url, secret, accept):
        if url == pack_sync.RELEASE_URL:
            return json.dumps({"assets": [{"name": name, "url": name} for name in remote]}).encode()
        return remote[url]
    target = tmp_path / "paket"
    assert pack_sync.sync_only(kap_history.MANIFEST, target, get=get, secret="x")["error"] == ""
    assert len(company_filings.read("THYAO.IS", [], folder=target)) == 1
    assert kap_history.MANIFEST.endswith("-icerik.json")  # `pack_sync.sync` bu adları kendiliğinden indirir


def test_reports_filed_next_to_the_results_are_routine():
    for subject in ("Faaliyet Raporu (Konsolide)", "Sorumluluk Beyanı (Konsolide)", "Bağımsız Denetim Kuruluşunun Belirlenmesi"):
        assert company_filings.ROUTINE.match(subject)
    for subject in ("Finansal Rapor", "Yeni İş İlişkisi", "Özel Durum Açıklaması (Genel)"):
        assert not company_filings.ROUTINE.match(subject)


def test_collection_splits_a_cut_answer_and_waits_between_requests():
    asked, waits = [], []

    def post(url, body):
        asked.append((body["fromDate"], body["toDate"], body["disclosureClass"]))
        cut = body["fromDate"] == "2024-03-01" and body["toDate"] == "2024-03-04"
        return json.dumps([disclosure(len(asked), "04.03.2024 09:00:00")] * (kap_history.ROW_LIMIT if cut else 1)).encode()
    found = kap_history.collect(pd.Timestamp("2024-03-01"), pd.Timestamp("2024-03-04"), "ODA", post, waits.append)
    assert asked == [("2024-03-01", "2024-03-04", "ODA"), ("2024-03-01", "2024-03-02", "ODA"), ("2024-03-03", "2024-03-04", "ODA")]
    assert len(found) == 2 and waits == [kap_history.PAUSE] * 3


def test_a_single_day_that_is_cut_is_an_error_not_a_silent_gap():
    def post(url, body):
        return json.dumps([disclosure(1, "04.03.2024 09:00:00")] * kap_history.ROW_LIMIT).encode()
    with pytest.raises(ValueError, match="2024-03-04"):
        kap_history.collect(pd.Timestamp("2024-03-04"), pd.Timestamp("2024-03-04"), "ODA", post, lambda seconds: None)
