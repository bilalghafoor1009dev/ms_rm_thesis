"""Periodic summarisation, dense retrieval and hybrid retrieval (the three strategies added to
the original four). Uses the test-only hash embedder: no model, no network."""
import numpy as np

from conftest import make_question
from cor.audit import HEADER_RE, audit_strategy_inputs
from cor.cachesim import CacheScenario, CharEncoder, NullLogger, RowCollector, ScenarioClient
from cor.client import LLMResult
from cor.data import build_sessions
from cor.embed import HashEmbedder, get_embedder
from cor.runner import run_unit
from cor.strategies import REGISTRY, make_strategy, rrf_order


def _cfg(cfg, **strategies):
    return {**cfg, "strategies": {**cfg["strategies"], **strategies}}


def _stub(kind, messages):
    return LLMResult("SUMMARY", 0, 0, 0, 0.0, "stub")


def test_registry_has_the_seven_strategies():
    assert list(REGISTRY) == ["full_history", "rolling_window", "running_summary", "periodic_summary",
                              "bm25", "dense", "hybrid"]


# ---------------------------------------------------------------- periodic summary
def test_periodic_summary_rewrites_only_every_n_sessions(cfg, approx_tc):
    c = _cfg(cfg, periodic_summary={"every_sessions": 3, "max_summary_tokens": 1500})
    strat = make_strategy("periodic_summary", c, approx_tc)
    sessions = build_sessions(make_question(n_sessions=8))
    strat.reset(sessions)
    calls, visible = [], []
    for i in range(8):
        visible.append([int(m) for m in HEADER_RE.findall(strat.context_for_session(i))])
        strat.after_session(i, lambda kind, msgs: calls.append((i + 1, msgs)) or _stub(kind, msgs), "n")
    assert [k for k, _ in calls] == [3, 6]
    # raw sessions shown = everything since the last rewrite, ending with the current session
    assert visible == [[1], [1, 2], [1, 2, 3], [4], [4, 5], [4, 5, 6], [7], [7, 8]]
    # each rewrite sees exactly the sessions of its period
    assert [[int(m) for m in HEADER_RE.findall(m[-1]["content"])] for _, m in calls] == [[1, 2, 3], [4, 5, 6]]
    # the question sees the summary plus the sessions never folded into it
    assert [int(m) for m in HEADER_RE.findall(strat.context_for_question("q"))] == [7, 8]


def test_periodic_summary_prefix_is_stable_within_a_period(cfg, approx_tc):
    c = _cfg(cfg, periodic_summary={"every_sessions": 4, "max_summary_tokens": 1500})
    strat = make_strategy("periodic_summary", c, approx_tc)
    strat.reset(build_sessions(make_question(n_sessions=8)))
    ctx = []
    for i in range(8):
        ctx.append(strat.context_for_session(i))
        strat.after_session(i, _stub, "n")
    for i in (1, 2, 3, 5, 6, 7):
        assert ctx[i].startswith(ctx[i - 1])            # only appends inside a period
    assert not ctx[4].startswith(ctx[3])                # the rewrite changes the start


def test_periodic_summary_caches_better_than_running_summary(cfg, approx_tc):
    c = _cfg(cfg, periodic_summary={"every_sessions": 4, "max_summary_tokens": 1500})
    c["sim"] = {**cfg["sim"], "cache_block_tokens": 8}
    q, rate = make_question(n_sessions=12), {}
    for s in ("running_summary", "periodic_summary", "full_history"):
        client = ScenarioClient(c, approx_tc, CharEncoder(), [CacheScenario("baseline", block_tokens=8)])
        col = RowCollector(client)
        run_unit(q, s, 1, client, c, approx_tc, col, NullLogger(), "sim_scenarios")
        rate[s] = sum(r["hit__baseline"] for r in col.rows) / sum(r["prompt_tokens"] for r in col.rows)
    assert rate["running_summary"] < rate["periodic_summary"] < rate["full_history"]


# ---------------------------------------------------------------- dense / hybrid
def test_hash_embedder_is_deterministic_and_normalised():
    e = HashEmbedder()
    a, b = e.passages(["alpha beta gamma", "delta"]), e.passages(["alpha beta gamma", "delta"])
    assert np.array_equal(a, b) and np.allclose(np.linalg.norm(a, axis=1), 1.0)
    assert e.query("alpha beta gamma") @ a[0] > e.query("alpha beta gamma") @ a[1]


def test_test_config_never_uses_a_real_embedding_model(cfg):
    assert isinstance(get_embedder(cfg["embedding"], cfg["_root"]), HashEmbedder)


def test_rrf_order():
    assert rrf_order([[0, 1, 2], [0, 1, 2]]) == [0, 1, 2]
    assert rrf_order([[0, 1, 2], [2, 1, 0]]) == [0, 2, 1]        # 0 and 2 tie -> lower index first
    assert rrf_order([[3, 1, 2], [3, 2, 1]], k=1)[0] == 3


def test_dense_retrieves_the_most_similar_past_turn(cfg, approx_tc):
    c = _cfg(cfg, dense={"top_k": 1})
    q = make_question(n_sessions=4, turns=2)
    strat = make_strategy("dense", c, approx_tc)
    sessions = build_sessions(q)
    strat.reset(sessions)
    target = sessions[1].turns[0]
    out = strat.context_for_question(target.content)            # query = an exact past turn
    assert target.content in out and out.count("User:") + out.count("Assistant:") == 1


def test_retrieval_strategies_never_show_current_or_future_turns_as_excerpts(cfg, approx_tc):
    c = _cfg(cfg, bm25={"top_k": 3}, dense={"top_k": 3}, hybrid={"top_k": 3, "rrf_k": 60})
    rows, _ = audit_strategy_inputs(make_question(n_sessions=9, turns=6), c, approx_tc,
                                    strategies=["bm25", "dense", "hybrid"])
    for r in rows:
        assert r["bm25_excerpt_leaks"] == 0 and r["future_leak_sessions"] == 0, r
        assert r["current_session_missing"] == 0, r


def test_hybrid_returns_top_k_turns_from_the_fused_ranking(cfg, approx_tc):
    c = _cfg(cfg, hybrid={"top_k": 4, "rrf_k": 60})
    strat = make_strategy("hybrid", c, approx_tc)
    strat.reset(build_sessions(make_question(n_sessions=6, turns=4)))
    n = 5 * 4                                                    # turns before the last session
    order = strat._order(n, strat.rendered[5], 5)
    assert sorted(order) == list(range(n))                       # a full ranking of past turns only
    assert order == rrf_order([strat._bm25_order(n, strat.rendered[5]),
                               strat._dense_order(n, strat.rendered[5], 5)], 60)
    ctx = strat.context_for_session(5)
    past = ctx.split("\n\nCurrent session:\n", 1)[0]
    assert past.count("User:") + past.count("Assistant:") == 4


# ---------------------------------------------------------------- accuracy-only mode
class _Recorder:
    """Stands in for the model: records every prompt, returns a summary that depends on its input."""

    def __init__(self):
        self.calls = []

    def chat(self, messages, max_tokens, unit_key, kind):
        self.calls.append((kind, messages[-1]["content"]))
        return LLMResult(f"summary of {len(messages[-1]['content'])} chars", 0, 0, 0, 0.0, "rec")


def test_accuracy_only_skips_continuations_but_keeps_summaries_and_the_answer_prompt(cfg, approx_tc):
    q = make_question(n_sessions=11)
    for s in REGISTRY:
        full, acc = _Recorder(), _Recorder()
        run_unit(q, s, 1, full, cfg, approx_tc, NullLogger(), NullLogger(), "t")
        run_unit(q, s, 1, acc, cfg, approx_tc, NullLogger(), NullLogger(), "t", accuracy_only=True)
        assert [k for k, _ in acc.calls].count("continuation") == 0
        assert [k for k, _ in full.calls].count("continuation") == 11
        # everything that can influence the answer is unchanged
        assert [c for c in full.calls if c[0] != "continuation"] == acc.calls, s
        assert acc.calls[-1][0] == "answer"
