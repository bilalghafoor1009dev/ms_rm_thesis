"""Turn-level replay and the cold-cache-between-sessions scenario (offline simulation only)."""
import numpy as np

from conftest import make_question
from cor.audit import HEADER_RE
from cor.cachesim import CacheScenario, CharEncoder, PrefixCache, RowCollector, ScenarioClient
from cor.data import build_sessions
from cor.strategies import REGISTRY, make_strategy
from cor.turnlevel import call_points, context_for_turn, run_unit_turns

SCEN = [CacheScenario("warm", block_tokens=8), CacheScenario("cold", block_tokens=8, expire_between_sessions=True)]


def _run(q, strategy, cfg, tc):
    client = ScenarioClient(cfg, tc, CharEncoder(), SCEN, primary="warm")
    col = RowCollector(client)
    run_unit_turns(q, strategy, 1, client, cfg, tc, col)
    return col.rows


def test_expire_between_sessions_only_clears_flagged_caches():
    a, b = PrefixCache(SCEN[0]), PrefixCache(SCEN[1])
    ids = np.arange(64)
    for c in (a, b):
        c.lookup_and_store("u", ids)
        c.new_session("u")
    assert a.lookup_and_store("u", ids)[0] == 64
    assert b.lookup_and_store("u", ids)[0] == 0


def test_call_points_are_one_per_user_turn():
    s = build_sessions(make_question(n_sessions=2, turns=6))[0]
    assert call_points(s) == [1, 3, 5]


def test_context_for_turn_shows_no_later_turn_and_restores_state(cfg, approx_tc):
    q = make_question(n_sessions=5, turns=6)
    for name in REGISTRY:
        strat = make_strategy(name, cfg, approx_tc)
        sessions = build_sessions(q)
        strat.reset(sessions)
        before = (list(strat.rendered), [len(s.turns) for s in sessions])
        i = 3
        hidden = [t.content for t in sessions[i].turns[3:]] + [t.content for t in sessions[4].turns]
        ctx = context_for_turn(strat, i, 3)
        assert not any(h in ctx for h in hidden), name
        assert sessions[i].turns[2].content in ctx, name          # the latest visible turn is there
        assert max(int(m) for m in HEADER_RE.findall(ctx)) == i + 1, name
        assert (list(strat.rendered), [len(s.turns) for s in sessions]) == before, name
        assert getattr(strat, "turn_limit", None) is None


def test_turn_level_call_counts_and_cold_never_beats_warm(cfg, approx_tc):
    c = {**cfg, "sim": {**cfg["sim"], "cache_block_tokens": 8}}
    q = make_question(n_sessions=6, turns=6)
    every = c["strategies"]["periodic_summary"]["every_sessions"]
    for name in REGISTRY:
        rows = _run(q, name, c, approx_tc)
        kinds = [r["kind"] for r in rows]
        assert kinds.count("continuation") == 6 * 3 and kinds.count("answer") == 1
        assert kinds.count("summary") == {"running_summary": 6, "periodic_summary": 6 // every}.get(name, 0)
        assert all(r["hit__cold"] <= r["hit__warm"] for r in rows)
        first_of_session = {}
        for r in rows:
            first_of_session.setdefault(r["session"], r)
        assert all(r["matched__cold"] == 0 for r in first_of_session.values()), name   # cold start


def test_full_history_keeps_hits_inside_a_session_but_loses_them_across_sessions(cfg, approx_tc):
    c = {**cfg, "sim": {**cfg["sim"], "cache_block_tokens": 8}}
    rows = _run(make_question(n_sessions=6, turns=6), "full_history", c, approx_tc)
    cont = [r for r in rows if r["kind"] == "continuation"]
    tot = sum(r["prompt_tokens"] for r in cont)
    warm, cold = sum(r["hit__warm"] for r in cont) / tot, sum(r["hit__cold"] for r in cont) / tot
    assert warm > 0.8 and 0.3 < cold < warm
