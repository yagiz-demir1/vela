"""Veri tetikleyicisi (10.12): vela-veri'nin zamanlanmış işleri GitHub'ın zamanlayıcısına bırakılmaz; herkese açık
depodaki sık çalışan bu betik, vadesi gelmiş ve çalışmamış işi başlatır (kaçırılan çalışma bir sonrakinde telafi olur)."""

from datetime import datetime, timedelta, timezone

import veri_tetik as vt


def t(text):
    return datetime.fromisoformat(text).replace(tzinfo=timezone.utc)


def test_interval_jobs_run_when_their_last_start_is_old_enough():
    rule = {"every_minutes": 50}
    now = t("2026-12-10T12:00:00")
    assert vt.due(rule, now, None)  # hiç çalışmamış
    assert vt.due(rule, now, now - timedelta(minutes=51))
    assert not vt.due(rule, now, now - timedelta(minutes=20))


def test_daily_slot_runs_once_after_the_slot_on_weekdays_and_catches_up_late():
    rule = {"slot": "22:37", "weekdays": [0, 1, 2, 3, 4]}
    wednesday_night = t("2026-12-09T23:10:00")  # çarşamba
    assert vt.due(rule, wednesday_night, t("2026-12-09T07:06:00"))  # bu geceki çalışma henüz yok
    assert not vt.due(rule, wednesday_night, t("2026-12-09T22:40:00"))  # bu gece çalıştı
    thursday_morning = t("2026-12-10T09:00:00")
    assert vt.due(rule, thursday_morning, t("2026-12-09T07:06:00"))  # gece kaçtı: sabah telafi
    assert not vt.due(rule, thursday_morning, t("2026-12-09T22:50:00"))
    saturday = t("2026-12-12T23:00:00")  # cumartesi slotu yok; son slot cuma gecesi
    assert vt.due(rule, saturday, t("2026-12-11T10:00:00"))
    assert not vt.due(rule, saturday, t("2026-12-11T22:45:00"))


def test_bist_financials_run_after_each_of_two_nightly_slots():
    """12.12: bist-finansal.yml GitHub zamanlayıcısında hiç başlamadı (00:23 ve 05:47); tetikleyici iki slotu da izler."""
    rule = vt.JOBS["bist-finansal.yml"]
    assert vt.due(rule, t("2026-12-12T00:30:00"), t("2026-12-11T15:40:00"))  # 00:23 slotu kaçtı
    assert not vt.due(rule, t("2026-12-12T03:00:00"), t("2026-12-12T00:33:00"))  # 00:23'te çalıştı
    assert vt.due(rule, t("2026-12-12T05:53:00"), t("2026-12-12T00:33:00"))  # 05:47 slotu sırada
    assert not vt.due(rule, t("2026-12-12T12:00:00"), t("2026-12-12T05:50:00"))
    assert vt.due(rule, t("2026-12-12T07:10:00"), t("2026-12-11T15:40:00"))  # gece tamamen kaçtı: sabah telafi


def test_plan_dispatches_only_due_jobs_and_reports_why(monkeypatch):
    now = t("2026-12-10T12:00:00")
    last = {"sirket-bildirimleri.yml": None, "haber-olaylari.yml": t("2026-12-10T10:30:00"),
            "gece-veri.yml": t("2026-12-09T22:45:00"), "bist-finansal.yml": t("2026-12-10T05:50:00")}
    plan = vt.plan(now, last)
    assert [item["workflow"] for item in plan if item["due"]] == ["sirket-bildirimleri.yml"]
    assert all(item["reason"] for item in plan)


def test_run_uses_the_api_and_dispatches_on_the_default_branch():
    calls = []

    def api(method, path, body=None):
        calls.append((method, path, body))
        if path == "repos/o/veri":
            return {"default_branch": "ana"}
        if path.endswith("/runs?per_page=1"):
            return {"workflow_runs": []}  # hiç çalışmamış: hepsi vadeli
        return {}

    result = vt.run(api, "o/veri", now=t("2026-12-10T23:00:00"))
    dispatched = [path for method, path, body in calls if method == "POST"]
    assert dispatched == [f"repos/o/veri/actions/workflows/{name}/dispatches" for name in vt.JOBS]
    assert all(body == {"ref": "ana"} for method, path, body in calls if method == "POST")
    assert len(result) == len(vt.JOBS)


def test_missing_token_is_a_warning_not_a_failure(monkeypatch, capsys):
    monkeypatch.delenv(vt.ENV_TOKEN, raising=False)
    assert vt.main([]) == 0
    assert "::warning::" in capsys.readouterr().out


def test_one_failing_workflow_does_not_stop_the_others():
    posted = []

    def api(method, path, body=None):
        if path == "repos/o/veri":
            return {"default_branch": "ana"}
        if "gece-veri" in path:
            raise OSError("502")
        if method == "POST":
            posted.append(path)
        return {"workflow_runs": []}

    result = vt.run(api, "o/veri", now=t("2026-12-10T23:00:00"))
    assert len(posted) == len(vt.JOBS) - 1
    assert "okunamadı" in next(item["reason"] for item in result if item["workflow"] == "gece-veri.yml")


def test_headline_archive_rides_on_the_four_hourly_news_job():
    """13.12 (Yağız, G-795): saatlik başlık arşivi ayrı iş olarak başlatılmaz; vela-veri'de 4 saatlik haber olay kaydı
    işinin (haber-olaylari.yml) bir adımıdır. Gizli depoda ayda ~500 dk kazanç (2.000 dk ücretsiz sınır)."""
    assert "haber-arsivi.yml" not in vt.JOBS


def test_news_scan_is_started_every_four_hours():
    """13.12 (G-796): haber-olaylari.yml kendi zamanlamasına bırakılmıştı; GitHub zamanlayıcısı ilk 5,5 saatte onu hiç
    başlatmadı (17:53 ve 20:23 UTC atlandı, bütün çalışmalar elle başlatıldı). Tetikleyici son başlangıçtan 230 dk
    sonra başlatır; zamanlayıcının ya da elle başlatılan çalışma da son başlangıç sayılır (hemen ardından ikincisi
    başlamaz)."""
    rule = vt.JOBS["haber-olaylari.yml"]
    now = t("2026-12-13T21:45:00")
    assert vt.due(rule, now, None)
    assert vt.due(rule, now, t("2026-12-13T17:50:00"))  # 3 sa 55 dk önce: vadesi geldi
    assert not vt.due(rule, now, t("2026-12-13T18:37:00"))  # 3 sa 8 dk önce başlamış: beklenir
