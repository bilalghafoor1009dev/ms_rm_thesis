"""The strategies receive comparable, chronological inputs with no future information."""
import pytest

from conftest import make_question
from cor.audit import audit_strategy_inputs, chronology_facts
from cor.data import build_sessions
from cor.strategies import REGISTRY, FullHistory


def test_build_sessions_sorts_chronologically_and_keeps_ties_stable():
    q = make_question(n_sessions=8, shuffle=True, tie=True)
    s = build_sessions(q)
    assert [x.date for x in s] == sorted(q["haystack_dates"])
    assert [x.index for x in s] == list(range(1, 9))
    # tied dates keep their original relative order (stable sort)
    tied = [k for k, d in enumerate(q["haystack_dates"]) if d == s[1].date]
    assert [x.turns[0].content for x in s if x.date == s[1].date] == \
           [q["haystack_sessions"][k][0]["content"] for k in tied]


def test_every_strategy_sees_the_same_session_order(cfg, approx_tc):
    q = make_question(n_sessions=7)
    rows, checks = audit_strategy_inputs(q, cfg, approx_tc)
    assert {r["strategy"] for r in rows} == set(REGISTRY)
    assert all(r["same_session_order"] for r in rows)
    assert checks["identical_call_schedule_excl_summary"]
    assert checks["identical_question_and_date_in_answer_call"]
    assert checks["summary_calls_only_running_summary"]


@pytest.mark.parametrize("window", [60, 300, 8000])
def test_no_future_information_and_current_session_present(cfg, approx_tc, window):
    c = {**cfg, "strategies": {**cfg["strategies"], "rolling_window": {"window_tokens": window},
                               "bm25": {"top_k": 3}}}
    q = make_question(n_sessions=9, turns=6)
    rows, _ = audit_strategy_inputs(q, c, approx_tc)
    for r in rows:
        assert r["future_leak_sessions"] == 0, r
        assert r["current_session_missing"] == 0, r
        assert r["bm25_excerpt_leaks"] == 0, r
        assert r["summary_prompt_violations"] == 0, r
        assert r["n_continuation_calls"] == r["n_sessions"] and r["n_answer_calls"] == 1
        assert r["answer_context_max_session"] <= r["n_sessions"]
    n_sum = {r["strategy"]: r["n_summary_calls"] for r in rows}
    assert n_sum == {"full_history": 0, "rolling_window": 0, "running_summary": 9,
                     "periodic_summary": 9 // c["strategies"]["periodic_summary"]["every_sessions"],
                     "bm25": 0, "dense": 0, "hybrid": 0}


def test_full_history_answer_sees_every_session(cfg, approx_tc):
    q = make_question(n_sessions=6)
    rows, _ = audit_strategy_inputs(q, cfg, approx_tc)
    fh = next(r for r in rows if r["strategy"] == "full_history")
    assert fh["answer_context_n_sessions_visible"] == 6


def test_audit_detects_a_leaky_strategy(cfg, approx_tc, monkeypatch):
    """Power check: a strategy that shows the NEXT session must be flagged."""
    def leaky(self, i):
        return "\n\n".join(self.rendered[: i + 2])
    monkeypatch.setattr(FullHistory, "context_for_session", leaky)
    rows, _ = audit_strategy_inputs(make_question(n_sessions=5), cfg, approx_tc, strategies=["full_history"])
    assert rows[0]["future_leak_sessions"] == 4      # every session except the last


def test_audit_detects_missing_current_session(cfg, approx_tc, monkeypatch):
    monkeypatch.setattr(FullHistory, "context_for_session", lambda self, i: "\n\n".join(self.rendered[:i]))
    rows, _ = audit_strategy_inputs(make_question(n_sessions=4), cfg, approx_tc, strategies=["full_history"])
    assert rows[0]["current_session_missing"] == 4


def test_chronology_facts():
    q = make_question(n_sessions=6, shuffle=True, tie=True, late_session=True)
    f = chronology_facts(q)
    assert f["all_dates_well_formed"] and f["replay_order_nondecreasing"] and f["replay_indices_contiguous"]
    assert f["raw_order_unsorted"] and f["n_tied_timestamps"] == 1
    assert f["n_sessions_after_question_date"] == 1 and f["max_days_after_question_date"] == pytest.approx(0.25)
    assert not chronology_facts(make_question(shuffle=False, tie=False))["raw_order_unsorted"]


def test_temporal_cutoff_is_the_question_day():
    # a session later on the question's own day is not future information; one on a later day is
    q = make_question(n_sessions=6, late_session=True)
    q["answer_session_ids"] = [q["haystack_session_ids"][q["haystack_dates"].index("2023/06/01 (Thu) 15:00")]]
    f = chronology_facts(q)
    assert f["n_sessions_after_question_day"] == 0
    assert f["n_evidence_sessions_after_question_date"] == 1
    q["haystack_dates"] = [d.replace("2023/06/01 (Thu) 15:00", "2023/06/02 (Fri) 08:00") for d in q["haystack_dates"]]
    assert chronology_facts(q)["n_sessions_after_question_day"] == 1


@pytest.mark.data
def test_real_sample_strategies_get_comparable_inputs(cfg, approx_tc, dataset):
    """Spot check on two real pilot questions (fast tokenizer fallback; the full audit with the
    exact tokenizer is scripts/audit_inputs.py)."""
    import json
    from conftest import ROOT
    ids = json.loads((ROOT / cfg["sample_file"]).read_text())["pilot"][:2]
    byid = {q["question_id"]: q for q in dataset}
    for qid in ids:
        rows, checks = audit_strategy_inputs(byid[qid], cfg, approx_tc)
        assert all(v for k, v in checks.items() if k != "qid")
        assert sum(r["future_leak_sessions"] + r["current_session_missing"] + r["bm25_excerpt_leaks"] for r in rows) == 0
