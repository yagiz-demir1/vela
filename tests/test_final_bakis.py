"""G-912: final dönemine kaç kez bakıldığı sayılır ve test öncesi gösterilir. Ağa çıkılmaz."""

from vela.results.db import log_trial
from vela.web.strategy_test_api import FINAL_LOOK_LIMIT

from test_test_araligi import MA, OWN, client, run  # noqa: F401  (aynı sahte veri ve uygulama)


def looks(client):
    response = client.get("/api/strategy/final-looks")
    assert response.status_code == 200
    return response.json()


def test_empty_history_counts_zero(client):
    assert looks(client) == {"count": 0, "limit": FINAL_LOOK_LIMIT}


def test_final_runs_count_and_development_runs_do_not(client):
    assert run(client).status_code == 200
    assert looks(client)["count"] == 0
    assert run(client, period="final").status_code == 200
    assert run(client, period="final").status_code == 200
    assert looks(client)["count"] == 2


def test_final_looks_from_research_and_batch_also_count(client, tmp_path):
    for source in ("arastirma", "toplu"):
        log_trial(str(tmp_path / "sonuc.sqlite"), {"ticker": "GARAN.IS", "strategy": "x", "params": {},
                                                   "start": "2022-01-03", "end": "2023-12-29", "period": "final",
                                                   "source": source})
    assert looks(client)["count"] == 2


def test_warning_limit_is_ten():
    assert FINAL_LOOK_LIMIT == 10


def test_single_test_and_comparison_do_not_open_the_reserved_period(client):
    """G-2292: finali yalnız strateji testi açar (karar G-2021); adresten istenen final çalışmaz, bakış da sayılmaz."""
    body = {"symbol": "GARAN.IS", "period": "final", "cost_bps": 10}
    for path, asked in (("test", {"code": MA}), ("compare", {"strategies": [{"code": MA, "params": {}}] * 2})):
        response = client.post(f"/api/strategy/{path}", json={**body, **asked}, headers=OWN)
        assert response.status_code == 400 and "Stratejiyi test et" in response.json()["detail"], response.text
    assert looks(client)["count"] == 0 and client.get("/api/history").json() == []
