"""Turn-level replay (OFFLINE SIMULATION ONLY): one model call per USER TURN instead of one per
session, with the option of a cold cache at the start of every session.

Why: the main design makes one call per session and replays sessions back to back, so the cache
never expires. In real use an assistant answers every user turn, and sessions are hours or days
apart, so the provider cache is empty when a new session starts. This module replays that
pattern so the two assumptions can be tested without changing the main experiment.

For user turn j of session i the model sees the strategy's memory of earlier sessions plus the
current session up to and including that user turn. Nothing later is visible. Summary calls and
the final answer call are unchanged. The answer call also starts cold (it is asked later).
"""
import time
import uuid

from .data import build_sessions, render_session
from .prompts import continuation_messages, make_nonce, question_messages
from .strategies import make_strategy


def context_for_turn(strat, i, upto):
    """The strategy's context for session i when only its first `upto` turns have happened."""
    s = strat.sessions[i]
    full_turns, full_rendered = s.turns, strat.rendered[i]
    s.turns = full_turns[:upto]
    strat.rendered[i] = render_session(s)
    strat.turn_limit = upto
    try:
        return strat.context_for_session(i)
    finally:
        s.turns, strat.rendered[i], strat.turn_limit = full_turns, full_rendered, None


def call_points(session):
    """Number of visible turns at each call: one call right after every user turn."""
    pts = [j + 1 for j, t in enumerate(session.turns) if t.role == "user"]
    return pts or [len(session.turns)]


def run_unit_turns(q, strategy_name, run, client, cfg, tc, calls_log, mode="sim_turns"):
    attempt = uuid.uuid4().hex[:8]
    nonce = make_nonce(q["question_id"], strategy_name, run, attempt)
    unit_key = f"{q['question_id']}|{strategy_name}|{run}|{attempt}"
    strat = make_strategy(strategy_name, cfg, tc)
    sessions = build_sessions(q)
    strat.reset(sessions)
    mt = cfg["max_tokens"]
    state = {"session": 0}

    def call(kind, messages):
        res = client.chat(messages, mt[kind], unit_key, kind)
        calls_log.write({"qid": q["question_id"], "strategy": strategy_name, "run": run, "attempt": attempt,
                         "mode": mode, "kind": kind, "session": state["session"], "hit": res.hit,
                         "miss": res.miss, "out": res.out, "latency": 0.0, "model": res.model, "ts": time.time()})
        return res

    def new_session():
        if hasattr(client, "new_session"):
            client.new_session(unit_key)

    for i, s in enumerate(sessions):
        state["session"] = i + 1
        new_session()
        for upto in call_points(s):
            call("continuation", continuation_messages(nonce, context_for_turn(strat, i, upto)))
        strat.after_session(i, call, nonce)

    state["session"] = len(sessions) + 1
    new_session()
    call("answer", question_messages(nonce, strat.context_for_question(q["question"]),
                                     q.get("question_date", ""), q["question"]))
    if hasattr(client, "drop"):
        client.drop(unit_key)
