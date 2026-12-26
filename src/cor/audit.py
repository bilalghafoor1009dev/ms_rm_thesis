"""Offline audits: (1) the fixed research sample is intact and reproducible, (2) the
strategies receive comparable, chronological inputs with no future information.

Read-only: nothing here writes to data/ or modifies the sample.
"""
from __future__ import annotations

import hashlib
import re
from datetime import datetime

from .client import LLMResult
from .data import build_sessions, draw_samples, render_session, turn_line
from .prompts import continuation_messages, make_nonce, question_messages
from .strategies import REGISTRY, SUMMARY_STRATEGIES, make_strategy

DATE_RE = re.compile(r"^\d{4}/\d{2}/\d{2} \(\w{3}\) \d{2}:\d{2}$")
HEADER_RE = re.compile(r"### Session (\d+) \(")


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_date(s):
    return datetime.strptime(s[:10] + s[-6:], "%Y/%m/%d %H:%M")


# ------------------------------------------------------------------ sample integrity
def check_sample(data, samples, per_type, pilot_size, seed):
    """Returns a list of (check, passed: bool, detail). Never modifies `samples`."""
    ids = {q["question_id"] for q in data}
    qtype = {q["question_id"]: q["question_type"] for q in data}
    main, pilot = samples["main"], samples["pilot"]
    redraw = draw_samples(data, per_type, pilot_size, seed)
    by_type = {}
    for i in main:
        by_type[qtype.get(i)] = by_type.get(qtype.get(i), 0) + 1
    return [
        ("seed recorded in sample file matches config", samples.get("seed") == seed,
         f"file={samples.get('seed')} config={seed}"),
        ("main sample size", len(main) == per_type * len(redraw["types"]),
         f"{len(main)} (expected {per_type * len(redraw['types'])})"),
        ("pilot sample size", len(pilot) == pilot_size, f"{len(pilot)} (expected {pilot_size})"),
        ("no duplicate ids", len(set(main)) == len(main) and len(set(pilot)) == len(pilot), ""),
        ("main and pilot disjoint", not (set(main) & set(pilot)), f"overlap={len(set(main) & set(pilot))}"),
        ("all ids exist in dataset", set(main) | set(pilot) <= ids,
         f"missing={len((set(main) | set(pilot)) - ids)}"),
        ("main is balanced per question type", set(by_type.values()) == {per_type},
         ", ".join(f"{k}={v}" for k, v in sorted(by_type.items(), key=lambda kv: str(kv[0])))),
        ("main re-drawn from seed is identical (incl. order)", redraw["main"] == main, ""),
        ("pilot re-drawn from seed is identical (incl. order)", redraw["pilot"] == pilot, ""),
    ]


# ------------------------------------------------------------------ chronology facts
def chronology_facts(q):
    dates = q["haystack_dates"]
    qd = parse_date(q["question_date"])
    late = [(parse_date(d) - qd).total_seconds() / 86400 for d in dates if parse_date(d) > qd]
    sessions = build_sessions(q)
    return {
        "qid": q["question_id"], "question_type": q["question_type"], "n_sessions": len(dates),
        "all_dates_well_formed": all(DATE_RE.match(d) for d in dates) and bool(DATE_RE.match(q["question_date"])),
        "raw_order_unsorted": dates != sorted(dates),
        "n_tied_timestamps": len(dates) - len(set(dates)),
        "replay_order_nondecreasing": all(sessions[k].date <= sessions[k + 1].date for k in range(len(sessions) - 1)),
        "replay_indices_contiguous": [s.index for s in sessions] == list(range(1, len(sessions) + 1)),
        "n_sessions_after_question_date": len(late),
        "max_days_after_question_date": round(max(late), 3) if late else 0.0,
        # temporal cutoff: the question's calendar day. A session dated on a later DAY than the
        # question would be future information; later on the SAME day is a timestamp artefact
        # (the benchmark puts the evidence there), and the replay always asks the question last.
        "n_sessions_after_question_day": sum(d[:10] > q["question_date"][:10] for d in dates),
        "n_evidence_sessions_after_question_date": sum(
            1 for sid, d in zip(q.get("haystack_session_ids", []), dates)
            if parse_date(d) > qd and sid in set(q.get("answer_session_ids", []))),
    }


# ------------------------------------------------------------------ strategy input audit
class _StubCall:
    """Stands in for run_unit's `call` during the audit (no model, no API). Records the schedule
    and checks every summary prompt only contains the sessions it is allowed to show: the
    current session (running summary) or the sessions since the last rewrite (periodic)."""

    def __init__(self):
        self.schedule = []
        self.violations = []
        self.current = None
        self.allowed = None

    def __call__(self, kind, messages):
        self.schedule.append(kind)
        if kind == "summary":
            seen = {int(m) for m in HEADER_RE.findall(messages[-1]["content"])}
            if seen - (self.allowed or {self.current}):
                self.violations.append(f"summary prompt for session {self.current} contains sessions {sorted(seen)}")
            return LLMResult(f"(stub summary through session {self.current})", 0, 0, 0, 0.0, "audit-stub")
        return LLMResult("", 0, 0, 0, 0.0, "audit-stub")


def audit_strategy_inputs(q, cfg, tc, strategies=None, window_tokens=False):
    """Replays one question for each strategy exactly as run_unit does (same sessions, same
    prompt builders) but with a stub model. Returns (per-strategy rows, comparability checks).

    Checks per strategy:
      * no context ever shows a session later than the current one (no future information)
      * the current session is visible in every continuation call (complete, except for the
        rolling window, which must end with the current session's last turn)
      * retrieved excerpts (BM25, dense, hybrid) come only from strictly earlier sessions
        (column name `bm25_excerpt_leaks` is kept from the four-strategy version)
      * summary prompts only contain the current session (running summary) or the sessions
        since the last rewrite (periodic summary)
      * the call schedule is identical across strategies apart from summary calls
    """
    strategies = strategies or list(REGISTRY)
    sessions_ref = build_sessions(q)
    n = len(sessions_ref)
    rows, schedules, answer_tails = [], {}, {}
    for name in strategies:
        strat = make_strategy(name, cfg, tc)
        sessions = build_sessions(q)                     # what run_unit does for every strategy
        strat.reset(sessions)
        nonce = make_nonce(q["question_id"], name, 1, "audit")
        stub = _StubCall()
        future, missing_current, bm25_leak, max_window = [], [], [], 0
        for i in range(n):
            stub.current = i + 1
            ctx = strat.context_for_session(i)
            seen = {int(m) for m in HEADER_RE.findall(ctx)}
            if seen and max(seen) > i + 1:
                future.append(i + 1)
            if name in ("rolling_window", "rolling_window_periodic"):
                last = sessions[i].turns[-1] if sessions[i].turns else None
                ok = last is None or ctx.rstrip().endswith(turn_line(last).rstrip())
                if window_tokens:
                    max_window = max(max_window, tc.count(ctx))
            else:
                ok = render_session(sessions[i]) in ctx
            if not ok:
                missing_current.append(i + 1)
            if getattr(strat, "is_retrieval", False):    # bm25, dense, hybrid
                past = ctx.split("Relevant past excerpts:\n", 1)[-1]   # works for both layouts
                past = past.split("\n\nCurrent session:\n", 1)[0]
                if any(int(m) >= i + 1 for m in HEADER_RE.findall(past)):
                    bm25_leak.append(i + 1)
            stub("continuation", continuation_messages(nonce, ctx))
            if hasattr(strat, "summary_input_sessions"):
                stub.allowed = strat.summary_input_sessions(i)
            strat.after_session(i, stub, nonce)
        actx = strat.context_for_question(q["question"])
        aseen = {int(m) for m in HEADER_RE.findall(actx)}
        amsg = question_messages(nonce, actx, q.get("question_date", ""), q["question"])
        stub("answer", amsg)
        answer_tails[name] = amsg[-1]["content"][len(actx):]
        schedules[name] = [k for k in stub.schedule if k != "summary"]
        rows.append({
            "qid": q["question_id"], "strategy": name, "n_sessions": n,
            "same_session_order": [(s.index, s.date) for s in sessions] == [(s.index, s.date) for s in sessions_ref],
            "n_continuation_calls": stub.schedule.count("continuation"),
            "n_summary_calls": stub.schedule.count("summary"),
            "n_answer_calls": stub.schedule.count("answer"),
            "future_leak_sessions": len(future),
            "current_session_missing": len(missing_current),
            "bm25_excerpt_leaks": len(bm25_leak),
            "summary_prompt_violations": len(stub.violations),
            "answer_context_max_session": max(aseen) if aseen else 0,
            "answer_context_n_sessions_visible": len(aseen),
            "rolling_window_max_rendered_tokens": max_window if (name == "rolling_window" and window_tokens) else None,
        })
    ref = strategies[0]
    checks = {
        "qid": q["question_id"],
        "identical_call_schedule_excl_summary": all(schedules[s] == schedules[ref] for s in strategies),
        "identical_question_and_date_in_answer_call": len(set(answer_tails.values())) == 1,
        # key name kept from the four-strategy version; it now covers both summary strategies
        "summary_calls_only_running_summary": all((r["n_summary_calls"] > 0) == (r["strategy"] in SUMMARY_STRATEGIES)
                                                  for r in rows),
    }
    return rows, checks
