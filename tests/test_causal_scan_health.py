"""G-802: tarama sağlığı. Kaynak başına okuma geçmişi (bozuk, aksak, sessiz, taşan akış), boşluk kaydı, tarama günlüğü."""

import pandas as pd

from vela.causal import scan_health

T0 = pd.Timestamp("2026-12-12 16:00")
FEEDS = (("bir", "Birinci Ajans", 7), ("iki", "İkinci Ajans", 7))


def _ok(newest=None, oldest=None, items=20, mark="a"):
    return {"items": items, "newest": None if newest is None else pd.Timestamp(newest),
            "oldest": None if oldest is None else pd.Timestamp(oldest), "mark": mark}


def _bad(error="OSError: HTTP 403"):
    return {"error": error}


def _scans(readings, state=None, start=T0, hours=4, feeds=FEEDS):
    """Her eleman bir tarama: {kod: okuma}. Taramalar `hours` saat arayla; her biri bir öncekini "önceki tarama" sayar."""
    state, previous = state or {}, None
    for number, report in enumerate(readings):
        now = start + pd.Timedelta(hours=hours * number)
        state = scan_health.step(state, feeds, report, now, previous)
        previous = now
    return state


def _status(state):
    return {code: entry["status"] for code, entry in state["feeds"].items()}


def test_feed_unreadable_for_a_day_is_down_and_a_single_failure_is_not():
    fresh = _ok(newest=T0)
    state = _scans([{"bir": fresh, "iki": fresh}, {"bir": fresh, "iki": _bad()}])
    assert _status(state) == {"bir": "tamam", "iki": "tamam"}  # tek hata gürültüdür (France 24, CNBC: birer kez)
    state = _scans([{"bir": fresh, "iki": _bad()}] * 4, state, start=T0 + pd.Timedelta(hours=8))
    assert _status(state)["iki"] == "tamam"  # son başarılı okumadan 20 saat geçti: 24 saat dolmadı
    state = _scans([{"bir": fresh, "iki": _bad("ValueError: akış okunamadı")}], state, start=T0 + pd.Timedelta(hours=28))
    assert _status(state) == {"bir": "tamam", "iki": "hata"}
    (problem,) = scan_health.problems(state)
    assert problem == {"code": "iki", "title": "İkinci Ajans", "status": "hata", "since": "2026-12-12T20:00:00Z",
                       "days": 1, "error": "ValueError: akış okunamadı", "detail": ""}
    state = _scans([{"bir": fresh, "iki": fresh}], state, start=T0 + pd.Timedelta(hours=32))
    assert _status(state)["iki"] == "tamam" and state["feeds"]["iki"]["fail_since"] == ""


def test_feed_that_never_answered_is_down_a_day_after_it_was_first_tried():
    state = _scans([{"bir": _bad(), "iki": _ok(newest=T0)}] * 6)
    assert _status(state)["bir"] == "tamam"  # 20 saat
    state = _scans([{"bir": _bad(), "iki": _ok(newest=T0)}], state, start=T0 + pd.Timedelta(hours=24))
    assert _status(state)["bir"] == "hata" and scan_health.problems(state)[0]["since"] == "2026-12-12T16:00:00Z"


def test_feed_failing_in_a_third_of_recent_reads_is_flaky_and_history_is_bounded():
    fresh = _ok(newest=T0 + pd.Timedelta(days=30))
    pattern = [{"bir": fresh, "iki": _bad() if number % 3 == 0 else fresh} for number in range(11)]
    assert _status(_scans(pattern))["iki"] == "tamam"  # 12 okumadan az: oran henüz söylenmez
    state = _scans(pattern + [{"bir": fresh, "iki": fresh}])
    assert _status(state)["iki"] == "aksak"  # 12 okumanın 4'ü hatalı; arada okunduğu için "hata" değil
    (problem,) = scan_health.problems(state)
    assert problem["detail"] == "4/12" and "403" in problem["error"] and problem["since"] == ""  # hatalı / okuma
    state = _scans([{"bir": fresh, "iki": fresh}] * 40, state, start=T0 + pd.Timedelta(days=3))
    assert _status(state)["iki"] == "tamam" and len(state["feeds"]["iki"]["reads"]) == scan_health.HISTORY


def test_feed_without_a_new_headline_past_its_limit_is_quiet():
    """Akış okunuyor ama yeni başlık gelmiyor: adres terk edilmiş ya da yayın durmuş olabilir (hata vermeden)."""
    state = _scans([{"bir": _ok(newest=T0 - pd.Timedelta(hours=2)), "iki": _ok(newest=T0 + pd.Timedelta(days=number))}
                    for number in range(8)], hours=24)
    assert _status(state) == {"bir": "tamam", "iki": "tamam"}  # 7 gün 2 saat: sınır 7 tam gün
    state = _scans([{"bir": _ok(newest=T0 - pd.Timedelta(hours=2)), "iki": _ok(newest=T0 + pd.Timedelta(days=8))}], state,
                   start=T0 + pd.Timedelta(days=8))
    assert _status(state)["bir"] == "sessiz"
    (problem,) = scan_health.problems(state)
    assert (problem["since"], problem["days"]) == ("2026-12-12T14:00:00Z", 8)
    state = _scans([{"bir": _ok(newest=T0 + pd.Timedelta(days=9)), "iki": _ok(newest=T0 + pd.Timedelta(days=9))}], state,
                   start=T0 + pd.Timedelta(days=9))
    assert _status(state)["bir"] == "tamam"
    # sınır kaynağa göredir: ayda bir karar yayımlayan resmi kurum 8 günde sessiz sayılmaz
    slow = _scans([{"bir": _ok(newest=T0)}, {"bir": _ok(newest=T0)}], hours=8 * 24, feeds=(("bir", "Birinci Ajans", 60),))
    assert _status(slow) == {"bir": "tamam"}


def test_undated_feed_is_quiet_when_its_list_stops_changing_and_a_future_date_is_not_trusted():
    state = _scans([{"bir": _ok(mark="a"), "iki": _ok(newest=T0 + pd.Timedelta(days=400))}] * 9, hours=24)
    assert _status(state)["bir"] == "sessiz"  # liste ilk görüldüğü andan beri aynı: 8 gün
    assert state["feeds"]["iki"]["fresh"] == "2026-12-20T16:00:00Z"  # ileri tarihli başlık "şimdi" sayılır
    state = _scans([{"bir": _ok(mark="b"), "iki": _ok(newest=T0)}], state, start=T0 + pd.Timedelta(days=9))
    assert _status(state)["bir"] == "tamam"


def test_feed_whose_full_list_is_newer_than_the_previous_scan_overflows():
    """Akış listesi iki tarama arasında tümüyle yenilendiyse aradaki başlıklar kaçmış olabilir (4 saat yetmiyor)."""
    def reading(number, items=20):
        now = T0 + pd.Timedelta(hours=4 * number)
        return {"bir": _ok(newest=now, oldest=now - pd.Timedelta(hours=1), items=items),  # liste son 1 saati tutuyor
                "iki": _ok(newest=now, oldest=now - pd.Timedelta(hours=30), items=items)}

    state = _scans([reading(number) for number in range(6)])
    assert _status(state) == {"bir": "tamam", "iki": "tamam"}  # ilk taramanın öncesi yok: 5 ölçüm, en az 6 gerekir
    state = _scans([reading(number) for number in range(7)])
    assert _status(state) == {"bir": "tasma", "iki": "tamam"}
    assert scan_health.problems(state)[0]["detail"] == "6/6"  # listenin tümüyle yenilendiği okuma / ölçülen okuma
    # dolu olmayan liste (bu okumada daha az başlık) taşma sayılmaz: akış sadece o kadar yayımlamıştır
    state = _scans([reading(0)] + [reading(number, items=5) for number in range(1, 7)])
    assert _status(state)["bir"] == "tamam"


def test_problems_are_listed_worst_first_and_a_removed_feed_is_forgotten():
    feeds = (*FEEDS, ("uc", "Üçüncü Ajans", 7))
    old = _ok(newest=T0 - pd.Timedelta(days=30))
    state = _scans([{"bir": old, "iki": _bad(), "uc": _ok(newest=T0 + pd.Timedelta(days=9))}] * 7, feeds=feeds)
    assert [(row["code"], row["status"]) for row in scan_health.problems(state)] == [("iki", "hata"), ("bir", "sessiz")]
    state = _scans([{"bir": old}], state, start=T0 + pd.Timedelta(days=2), feeds=FEEDS[:1])
    assert list(state["feeds"]) == ["bir"]
    # bu taramada okunmayan kaynak (ör. listede ama cevap sırası gelmedi) olduğu gibi kalır
    state = _scans([{}], state, start=T0 + pd.Timedelta(days=3), feeds=FEEDS[:1])
    assert state["feeds"]["bir"]["status"] == "sessiz" and state["time"] == "2026-12-15T16:00:00Z"


def test_state_file_round_trips_and_a_broken_file_starts_empty(tmp_path):
    state = _scans([{"bir": _ok(newest=T0), "iki": _bad()}])
    scan_health.save(tmp_path, state)
    assert scan_health.load(tmp_path) == state and scan_health.previous(tmp_path) == T0
    (tmp_path / scan_health.FILE).write_text("{", encoding="utf-8")
    assert scan_health.load(tmp_path) == {} and scan_health.previous(tmp_path) is None


def test_gap_file_starts_with_the_known_gap_and_a_long_pause_adds_one(tmp_path):
    assert scan_health.note_gap(tmp_path, T0 - pd.Timedelta(hours=11), T0, window=48) is None  # 12 saate kadar: boşluk değil
    first = scan_health.gaps(tmp_path)
    assert [(row["start_utc"], row["end_utc"], row["kind"]) for row in first] == [
        ("2026-12-15T23:01:32Z", "2026-12-18T12:23:51Z", "eksik")]  # 16-18.12 harcama sınırı kesintisi (elle yazıldı)
    row = scan_health.note_gap(tmp_path, T0 + pd.Timedelta(days=10), T0 + pd.Timedelta(days=13), window=96)
    assert row == {"start_utc": "2026-12-22T16:00:00Z", "end_utc": "2026-12-25T16:00:00Z", "kind": "eksik",
                   "note": "72 saat tarama yapılmadı; sonraki tarama 96 saat geriye okudu"}
    assert scan_health.gaps(tmp_path) == [*first, row]
    assert scan_health.note_gap(tmp_path, None, T0, window=48) is None  # ilk tarama: öncesi bilinmez


def test_each_run_adds_one_row_to_the_run_log(tmp_path):
    scan_health.log_run(tmp_path, {"time": "2026-12-12T16:00:00Z", "scanned": 900, "new": 40, "stored": 40, "added": 3,
                                   "waiting": 0, "reclassified": 0, "failed": {"Bozuk Kaynak": "HTTP 403"},
                                   "window_hours": 48})
    scan_health.log_run(tmp_path, {"time": "2026-12-12T20:00:00Z", "scanned": 910, "new": 12, "stored": 0, "waiting": 12,
                                   "model_error": "QuotaExhausted: harcama sınırı doldu", "failed": {}, "window_hours": 96})
    scan_health.log_run(tmp_path, {"time": "2026-12-13T00:00:00Z", "error": "Unreadable: Hiçbir haber kaynağı okunamadı"})
    frame = pd.read_csv(tmp_path / scan_health.RUN_FILE, dtype=str, keep_default_na=False)
    assert list(frame.columns) == list(scan_health.RUN_COLUMNS) and len(frame) == 3
    assert list(frame["status"]) == ["tamam", "bekliyor", "hata"]
    assert frame.loc[0, ["scanned", "new", "stored", "failed", "window_hours"]].tolist() == ["900", "40", "40", "1", "48"]
    assert frame.loc[1, "window_hours"] == "96" and "harcama" in frame.loc[1, "error"]
    assert frame.loc[2, "scanned"] == "" and "Hiçbir" in frame.loc[2, "error"]


def test_status_for_the_app_holds_troubled_feeds_and_gaps(tmp_path):
    assert scan_health.status(tmp_path) == {"feeds": [], "gaps": []}  # tarama sağlığı henüz yazılmadı: boş, hata değil
    scan_health.save(tmp_path, _scans([{"bir": _ok(newest=T0), "iki": _bad()}] * 7))
    scan_health.note_gap(tmp_path, T0, T0 + pd.Timedelta(days=1), window=48)
    status = scan_health.status(tmp_path)
    assert [row["code"] for row in status["feeds"]] == ["iki"] and len(status["gaps"]) == 2


def test_a_refused_batch_job_is_written_in_the_run_log(tmp_path):
    """G-1050: yeni başlıklar batch işiyle gittiği için reddedilen gönderim günlükte "tamam" görünmemeli."""
    scan_health.log_run(tmp_path, {"time": "2026-12-12T16:00:00Z", "new": 12, "waiting": 12, "failed": {},
                                   "batch": {"error": "QuotaExhausted: kota doldu"}})
    frame = pd.read_csv(tmp_path / scan_health.RUN_FILE, dtype=str, keep_default_na=False)
    assert frame.loc[0, "status"] == "bekliyor" and "kota" in frame.loc[0, "error"]


def test_status_lists_every_feed_and_the_last_runs(tmp_path):
    """G-1990: sorunsuz kaynak da okuma geçmişiyle listededir; günlüğe henüz yazılmamış süren tarama da sayılır."""
    state = _scans([{"bir": _ok(newest=T0), "iki": _bad()}] * 7)
    scan_health.save(tmp_path, {**state, "last": {"time": "2026-12-13T04:00:00Z", "scanned": 80, "new": 3}})
    scan_health.log_run(tmp_path, {"time": "2026-12-12T20:00:00Z", "scanned": 90, "new": 4})
    scan_health.log_run(tmp_path, {"time": "2026-12-13T00:00:00Z", "error": "Unreadable: ağ yok"})
    status = scan_health.status(tmp_path)
    good, bad = status["sources"]
    assert good["code"] == "bir" and good["status"] == "tamam" and good["reads"] == "1" * 7 and good["last_ok"]
    assert bad["status"] == "hata" and bad["reads"] == "0" * 7 and bad["since"]
    assert status["runs"] == [{"time": "2026-12-12T20:00:00Z", "scanned": 90, "new": 4},
                              {"time": "2026-12-13T04:00:00Z", "scanned": 80, "new": 3}]
    scan_health.log_run(tmp_path, {"time": "2026-12-13T04:00:00Z", "scanned": 80, "new": 3})
    assert len(scan_health.status(tmp_path)["runs"]) == 2  # günlüğe yazılınca iki kez sayılmaz
