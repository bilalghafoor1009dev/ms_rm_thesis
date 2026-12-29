"""Chronological replay of one (question, strategy, run) unit."""
import json
import threading
import time
import uuid

from .data import build_sessions, hours_since_epoch
from .prompts import continuation_messages, make_nonce, question_messages
from .strategies import make_strategy


class JsonlLogger:
    def __init__(self, path):
        self.path = path
        self.lock = threading.Lock()

    def write(self, rec):
        line = json.dumps(rec, ensure_ascii=False)
        with self.lock, open(self.path, "a", encoding="utf-8") as f:
            f.write(line + "\n")


def run_unit(q, strategy_name, run, client, cfg, tc, calls_log, answers_log, mode, accuracy_only=False):
    """accuracy_only=True skips the per-session continuation calls. Their replies are never added
    to the history, so the summaries and the final answer prompt are exactly the same without
    them; only the cost of carrying memory on every turn is no longer measured."""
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
        calls_log.write({
            "qid": q["question_id"], "strategy": strategy_name, "run": run, "attempt": attempt,
            "mode": mode, "kind": kind, "session": state["session"],
            "hit": res.hit, "miss": res.miss, "out": res.out,
            "latency": round(res.latency, 3), "model": res.model, "ts": time.time()})
        return res

    def clock(hours):                    # simulator only: lets a cache lifetime use the real timestamps
        if hasattr(client, "set_clock"):
            client.set_clock(hours)

    last = 0.0
    for i in range(len(sessions)):
        state["session"] = i + 1
        if hasattr(client, "set_clock"):
            last = hours_since_epoch(sessions[i].date)
            clock(last)
        if not accuracy_only:
            call("continuation", continuation_messages(nonce, strat.context_for_session(i)))
        strat.after_session(i, call, nonce)

    state["session"] = len(sessions) + 1
    if hasattr(client, "set_clock") and q.get("question_date"):
        clock(max(last, hours_since_epoch(q["question_date"])))   # the question is asked after the last session
    ans = call("answer", question_messages(nonce, strat.context_for_question(q["question"]),
                                           q.get("question_date", ""), q["question"]))
    answers_log.write({
        "qid": q["question_id"], "question_type": q["question_type"], "strategy": strategy_name,
        "run": run, "attempt": attempt, "mode": mode, "hypothesis": ans.text.strip(),
        "n_sessions": len(sessions), "ts": time.time()})
    if hasattr(client, "drop"):
        client.drop(unit_key)
