"""G-2133: sürüm, aynı içerik (git tree) için yeşil "Testler" çalışması yoksa durur."""

import pytest
import test_edilmis as te

TREE = "a" * 40


def run(tree=TREE, status="completed", conclusion="success", number=1):
    return {"head_commit": {"tree_id": tree}, "status": status, "conclusion": conclusion, "html_url": f"https://x/{number}"}


RUNNING = run(status="in_progress", conclusion=None)


def decide(*answers, **options):
    """`answers`: her sorguda dönen çalışma listesi; sonuncusu tekrarlanır. Döner: (karar, açıklama, beklenen saniye)."""
    waited, asked = [], []

    def api(path):
        assert path.startswith("repos/ben/depo/actions/workflows/test.yml/runs?")
        asked.append(path)
        return {"workflow_runs": answers[min(len(waited), len(answers) - 1)]}

    allowed, text = te.check(api, "ben/depo", TREE, sleep=waited.append, **options)
    return allowed, text, sum(waited)


def test_green_run_of_the_same_content_allows_the_release():
    other = run("b" * 40, conclusion="failure")
    assert decide([other, run(number=7)]) == (True, "Bu içerik test edildi: https://x/7", 0)
    assert decide([run(conclusion="failure"), run(number=7)])[0]  # yeniden çalıştırılıp geçmiş


@pytest.mark.parametrize("conclusion", ["failure", "timed_out"])
def test_content_whose_tests_did_not_pass_stops_the_release(conclusion):
    allowed, text, waited = decide([run(conclusion=conclusion, number=3), run("b" * 40)])
    assert not allowed and "geçmedi: https://x/3" in text and waited == 120


@pytest.mark.parametrize("conclusion", ["cancelled", "skipped", "action_required"])
def test_a_run_that_was_cut_short_says_nothing_about_the_content(conclusion):
    allowed, text, waited = decide([run(conclusion=conclusion)])
    assert not allowed and "sonuç yok" in text and waited == 120


@pytest.mark.parametrize("conclusion", ["failure", "cancelled"])
def test_an_older_bad_run_does_not_hide_the_one_that_is_just_starting(conclusion):
    """Aynı içerik öneride düşmüş ya da iptal edilmiş; ana daldaki çalışma listede birkaç saniye sonra görünür."""
    old = run(conclusion=conclusion, number=3)
    assert decide([old], [old], [RUNNING, old], started=True) == (True, "Testler sürüyor: https://x/1", 60)
    assert decide([old], [RUNNING, old], [run(), old])[0]


def test_content_that_was_never_tested_stops_the_release():
    for options in ({}, {"started": True}):
        allowed, text, waited = decide([run("b" * 40), {"head_commit": None}], **options)
        assert not allowed and "sonuç yok" in text and waited == 120


def test_running_tests_are_awaited_before_publishing_but_not_before_building():
    assert decide([RUNNING], started=True) == (True, "Testler sürüyor: https://x/1", 0)
    assert decide([], [RUNNING], [RUNNING], [run()]) == (True, "Bu içerik test edildi: https://x/1", 90)
    assert not decide([RUNNING], [run(conclusion="failure")])[0]
    allowed, text, waited = decide([RUNNING], wait_minutes=5)
    assert not allowed and "5 dakikada bitmedi" in text and waited == 300
    assert "main dalında yeni" in text  # eski işi yeniden çalıştırmak eski kodu en yeni sürüm diye yayımlardı


def test_older_runs_are_found_on_the_next_pages():
    pages = {1: [run("b" * 40)] * 100, 2: [run(number=9)]}
    found = te.runs_of(lambda path: {"workflow_runs": pages[int(path.rsplit("=", 1)[1])]}, "ben/depo", TREE)
    assert [item["html_url"] for item in found] == ["https://x/9"]
