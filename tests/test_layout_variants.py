"""Cache-friendly layout variants added after review: retrieval with the retrieved turns at the end
(bm25_tail, dense_tail, hybrid_tail) and a sliding window that moves every N sessions
(rolling_window_periodic). Uses the test-only hash embedder: no model, no network."""
from conftest import make_question
from cor.audit import HEADER_RE, audit_strategy_inputs
from cor.data import build_sessions
from cor.strategies import REGISTRY, VARIANTS, make_strategy
from cor.turnlevel import call_points, context_for_turn


def _cfg(cfg, **strategies):
    return {**cfg, "strategies": {**cfg["strategies"], **strategies}}


def _hash_cfg(cfg):
    return {**cfg, "embedding": {"backend": "hash"}}


def test_variants_do_not_change_the_seven_strategies():
    assert list(REGISTRY) == ["full_history", "rolling_window", "running_summary", "periodic_summary",
                              "bm25", "dense", "hybrid"]
    assert list(VARIANTS) == ["rolling_window_periodic", "bm25_tail", "dense_tail", "hybrid_tail"]


def test_tail_layout_shows_the_same_text_reordered(cfg, approx_tc):
    c = _hash_cfg(cfg)
    for base in ("bm25", "dense", "hybrid"):
        a, b = make_strategy(base, c, approx_tc), make_strategy(base + "_tail", c, approx_tc)
        q = make_question(n_sessions=6)
        a.reset(build_sessions(q))
        b.reset(build_sessions(q))
        for i in range(6):
            ca, cb = a.context_for_session(i), b.context_for_session(i)
            past, cur = ca.split("\n\nCurrent session:\n", 1)
            assert cb == f"Current session:\n{cur}\n\n{past}"          # same parts, swapped
        assert a.context_for_question("q") == b.context_for_question("q")


def test_tail_layout_keeps_the_prompt_start_stable_within_a_session(cfg, approx_tc):
    strat = make_strategy("bm25_tail", _hash_cfg(cfg), approx_tc)
    strat.reset(build_sessions(make_question(n_sessions=5, turns=6)))
    i = 3
    ctxs = [context_for_turn(strat, i, upto) for upto in call_points(strat.sessions[i])]
    heads = [c.split("\n\nRelevant past excerpts:\n", 1)[0] for c in ctxs]
    for prev, nxt in zip(heads, heads[1:]):
        assert nxt.startswith(prev)                                   # the current session only grows


def test_periodic_window_moves_only_every_n_sessions(cfg, approx_tc):
    c = _cfg(cfg, rolling_window={"window_tokens": 60, "every_sessions": 3})
    win = make_strategy("rolling_window", c, approx_tc)
    per = make_strategy("rolling_window_periodic", c, approx_tc)
    q = make_question(n_sessions=9)
    win.reset(build_sessions(q))
    per.reset(build_sessions(q))
    ctx = [per.context_for_session(i) for i in range(9)]
    for i in range(9):
        if i % 3 == 0:                                                 # a move: same as the ordinary window
            assert ctx[i] == win.context_for_session(i)
        else:                                                          # between moves: only appends
            assert ctx[i].startswith(ctx[i - 1].rstrip())
        assert max(int(m) for m in HEADER_RE.findall(ctx[i])) == i + 1


def test_periodic_window_never_drops_below_the_ordinary_window(cfg, approx_tc):
    c = _cfg(cfg, rolling_window={"window_tokens": 60, "every_sessions": 4})
    win = make_strategy("rolling_window", c, approx_tc)
    per = make_strategy("rolling_window_periodic", c, approx_tc)
    q = make_question(n_sessions=10)
    win.reset(build_sessions(q))
    per.reset(build_sessions(q))
    for i in range(10):
        assert win.context_for_session(i) in per.context_for_session(i) or \
            win.context_for_session(i).split("\n", 1)[1] in per.context_for_session(i)


def test_audit_passes_for_all_variants(cfg, approx_tc):
    c = _hash_cfg(_cfg(cfg, rolling_window={"window_tokens": 80, "every_sessions": 3}))
    rows, checks = audit_strategy_inputs(make_question(n_sessions=7), c, approx_tc,
                                         strategies=list(REGISTRY) + list(VARIANTS))
    for r in rows:
        assert r["future_leak_sessions"] == 0, r
        assert r["current_session_missing"] == 0, r
        assert r["bm25_excerpt_leaks"] == 0, r
    assert checks["identical_call_schedule_excl_summary"]
    assert checks["identical_question_and_date_in_answer_call"]
