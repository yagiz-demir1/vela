"""G-809 (Yağız 18.12): yapay zekâsız aday kaynağı: hazır şablonların parametre varyasyonları. Ağa çıkılmaz.

Bitme şartı:
- `TemplateProposer` `Proposer` arayüzünü uygular; her parametre için en çok 3 değer (alt sınırla varsayılanın ortası,
  varsayılan, varsayılanla üst sınırın ortası), hepsi sınırların içinde.
- Sıra kuralını bozan kombinasyon (kısa ortalama ≥ uzun ortalama vb.) ve tekrar üretilmez; geçmişte olan kod yeniden
  önerilmez.
- Değerlendirme, deneme sayımı (`source` "sablon") ve final kuralı mevcut sistemle aynı.
- 40 adaylık oturum hiç ağ isteği yapmadan biter.
"""

import re
import socket

import pytest

from vela.research import store
from vela.research.session import run_session, session_summary
from vela.research.template_scan import TemplateProposer, all_candidates, param_values
from vela.results.db import count_trials
from vela.strategies.python_strategy import compile_strategy
from vela.strategies.templates import TEMPLATES
from test_research import frames as _frames_fixture, in_process  # noqa: F401  (fixture)

frames = _frames_fixture


def params_of(code):
    return compile_strategy(code).params


def test_each_parameter_gets_at_most_three_values_inside_its_bounds():
    for template in TEMPLATES:
        for spec in template["params"]:
            values = param_values(spec)
            assert 1 <= len(values) <= 3 and spec["default"] in values, (template["key"], spec, values)
            assert all(spec["min"] <= v <= spec["max"] for v in values)
            assert len(set(values)) == len(values)
    assert param_values({"key": "n", "default": 50, "min": 2, "max": 400}) == [26, 50, 225]


def test_proposals_are_valid_unique_and_respect_order_rules():
    proposer = TemplateProposer()
    codes = proposer.propose("", [], 500)
    assert len(codes) == len(set(codes)) > 100
    by_title = {}
    for code in codes:
        strategy = compile_strategy(code)
        by_title.setdefault(strategy.name, []).append(strategy.params)
    for template in TEMPLATES:
        name = re.search(r'ad="([^"]+)"', template["code"]).group(1)
        assert name in by_title, name
        for params in by_title[name]:
            for small, big, _ in template["order"]:
                assert params[small] < params[big], (name, params)
    first = [compile_strategy(code).name for code in codes[:len(TEMPLATES)]]
    assert len(set(first)) == len(TEMPLATES)  # önce her şablonun varsayılanı: aday listesi tek şablona yığılmaz


def test_history_is_not_proposed_again_and_the_end_is_an_empty_list():
    proposer = TemplateProposer()
    first = proposer.propose("", [], 5)
    second = proposer.propose("", [{"code": code} for code in first], 5)
    assert not set(first) & set(second)
    every = proposer.propose("", [], 10_000)
    assert proposer.propose("", [{"code": code} for code in every], 5) == []


@pytest.fixture
def no_network(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("Şablon taraması ağa çıkmamalı.")
    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)


def test_forty_candidate_session_finishes_without_network_and_counts_trials_as_sablon(tmp_path, frames, no_network):
    db = str(tmp_path / "sonuc.sqlite")
    session = store.create_session(db, "Hazır şablonlar", list(frames), "Deneme", 40, 10.0, source="sablon")
    run_session(db, session, TemplateProposer(), frames, runner=in_process)
    data = session_summary(db, session)
    assert data["session"]["status"] == "bitti" and data["session"]["source"] == "sablon"
    assert data["evaluated"] == 40 and data["trials"] == 40
    assert count_trials(db, "gelistirme", source="sablon") == 40
    assert count_trials(db, "gelistirme", source="arastirma") == 0
    assert {c["decision"] for c in data["candidates"]} <= {"final testine hazır", "zayıf", "geleceğe bakıyor", "hata"}
    assert data["session"]["usage"] == {"requests": 0, "usd": 0.0, "unknown": [], "models": {}}


def test_final_test_of_a_template_candidate_counts_as_sablon(tmp_path, frames):
    from vela.research.session import final_test
    db = str(tmp_path / "sonuc.sqlite")
    session = store.create_session(db, "Hazır şablonlar", list(frames), "Deneme", 2, 10.0, source="sablon")
    run_session(db, session, TemplateProposer(), frames, runner=in_process)
    candidate = store.list_candidates(db, session)[0]
    final_test(db, candidate["id"], frames, "2019-01-01", runner=in_process)
    assert count_trials(db, "final", source="sablon") == 1
    with pytest.raises(ValueError):  # final kuralı aynı: aday başına bir kez
        final_test(db, candidate["id"], frames, "2019-01-01", runner=in_process)


def test_second_session_on_the_same_universe_skips_codes_already_tried(tmp_path, frames):
    """İkinci şablon oturumu aynı evrende aynı adayları yeniden denemez (deneme sayısı boşuna artmasın)."""
    db = str(tmp_path / "sonuc.sqlite")
    first = store.create_session(db, "Hazır şablonlar", list(frames), "Deneme", 3, 10.0, source="sablon")
    run_session(db, first, TemplateProposer(), frames, runner=in_process)
    tried = store.tried_codes(db, list(frames), "sablon")
    assert len(tried) == 3 and store.tried_codes(db, ["BAŞKA"], "sablon") == set()
    second = store.create_session(db, "Hazır şablonlar", list(frames), "Deneme", 3, 10.0, source="sablon")
    run_session(db, second, TemplateProposer(tried), frames, runner=in_process)
    assert not tried & {c["code"] for c in store.list_candidates(db, second)}

    every = set(all_candidates())
    done = store.create_session(db, "Hazır şablonlar", list(frames), "Deneme", 3, 10.0, source="sablon")
    run_session(db, done, TemplateProposer(every), frames, runner=in_process)
    assert store.get_session(db, done)["message"] == "Bu evrende denenmemiş şablon varyasyonu kalmadı."


def test_codes_are_tried_again_when_the_conditions_change(tmp_path, frames):  # G-1404
    from vela.web.assumptions import Assumptions
    from vela.web.research_api import same_conditions
    db = str(tmp_path / "sonuc.sqlite")
    fixed = Assumptions(costs="fixed", cash="none")
    session = store.create_session(db, "Hazır şablonlar", list(frames), "Deneme", 3, 10.0, source="sablon",
                                   assumptions=fixed.model_dump())
    run_session(db, session, TemplateProposer(), frames, runner=in_process)

    def tried(assumptions, cost):
        return store.tried_codes(db, list(frames), "sablon",
                                 same_conditions=lambda bps, stored: same_conditions(assumptions, cost, stored, bps))

    assert len(tried(fixed, 10.0)) == 3
    assert tried(fixed, 25.0) == set()
    assert tried(fixed.model_copy(update={"cash": "rate"}), 10.0) == set()
    assert tried(fixed.model_copy(update={"currency": "USD"}), 10.0) == set()

    failed = store.create_session(db, "Hazır şablonlar", list(frames), "Deneme", 1, 10.0, source="sablon",
                                  assumptions=fixed.model_dump())

    def broken(code, frames):
        raise ValueError("süre doldu")
    run_session(db, failed, TemplateProposer(tried(fixed, 10.0)), frames, runner=broken)
    error = store.list_candidates(db, failed)[0]
    assert error["error"] and error["code"] not in tried(fixed, 10.0)  # hatayla biten yeniden denenir


def test_typed_cost_matters_only_with_fixed_cost():  # G-1404
    from vela.web.assumptions import Assumptions
    from vela.web.research_api import same_conditions
    market, fixed = Assumptions(costs="market"), Assumptions(costs="fixed")
    assert same_conditions(market, 10.0, market.model_dump(), 25.0)
    assert not same_conditions(fixed, 10.0, fixed.model_dump(), 25.0)
    assert not same_conditions(fixed, 10.0, None, 10.0)  # varsayımı bilinmeyen eski oturum


def test_mixed_currency_results_of_the_old_interest_rule_are_measured_again(tmp_path):  # G-1400
    db = str(tmp_path / "sonuc.sqlite")
    session = store.create_session(db, "Hazır şablonlar", ["^NDX", "XU100.IS"], "Deneme", 2, 10.0, source="sablon")
    store.add_candidate(db, session, "eski", "ESKİ", result={"details": {"symbols": []}})
    store.add_candidate(db, session, "yeni", "YENİ", result={"details": {"symbols": [], "symbols_cash": True}})

    def tried(own_interest):
        return store.tried_codes(db, ["^NDX", "XU100.IS"], "sablon", same_conditions=lambda cost, stored: True, own_interest=own_interest)

    assert tried(True) == {"YENİ"} and tried(False) == {"ESKİ", "YENİ"}
