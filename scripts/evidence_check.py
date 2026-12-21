"""Evidence check (FREE, no API, no model): is the answer still in the prompt when the question
is asked?

LongMemEval marks the turns that hold the answer (`has_answer`) and the sessions that contain
them (`answer_session_ids`). For each question and strategy, the strategy is replayed exactly as
in the experiment (summary calls are stubbed) and the answer-time context is searched for those
turns, verbatim. A strategy cannot answer from evidence it no longer shows, so the share of
questions whose evidence is fully present is an UPPER BOUND on its accuracy (given a model that
reads perfectly). Summaries are simulator placeholders, so for the two summary strategies the
check only sees evidence kept verbatim: a real summary may still carry the fact (lower bound on
availability, not an upper bound on accuracy).

Abstention questions (`_abs`) have no evidence and are left out.

  python scripts/evidence_check.py --sample main --workers 8
Writes reports/offline7/evidence/{evidence_by_question,evidence_summary,evidence_by_type}_SIMULATED.csv
"""
import os

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")

import _path  # noqa: E402,F401
import argparse  # noqa: E402
import json  # noqa: E402
from concurrent.futures import ProcessPoolExecutor, as_completed  # noqa: E402
from pathlib import Path  # noqa: E402

import pandas as pd  # noqa: E402
from tqdm import tqdm  # noqa: E402

from cor.audit import HEADER_RE, _StubCall  # noqa: E402
from cor.cachesim import SIM_LABEL  # noqa: E402
from cor.config import load_config  # noqa: E402
from cor.data import Turn, build_sessions, load_dataset, turn_line  # noqa: E402
from cor.strategies import REGISTRY, VARIANTS, make_strategy  # noqa: E402
from cor.tokens import TokenCounter  # noqa: E402

_W = {}


def evidence(q):
    """Evidence turns as (1-based session index after date sort, rendered line) and the
    1-based indices of the evidence sessions."""
    items = list(zip(q["haystack_dates"], q["haystack_session_ids"], q["haystack_sessions"]))
    order = sorted(range(len(items)), key=lambda k: items[k][0])      # same sort as build_sessions
    pos = {k: n for n, k in enumerate(order, start=1)}
    turns = [(pos[k], turn_line(Turn(t["role"], t["content"])))
             for k, (_, _, sess) in enumerate(items) for t in sess if t.get("has_answer")]
    sids = {pos[k] for k, (_, sid, _) in enumerate(items) if sid in set(q["answer_session_ids"])}
    return turns, sids


def answer_context(q, name):
    strat = make_strategy(name, _W["cfg"], _W["tc"])
    sessions = build_sessions(q)
    strat.reset(sessions)
    stub = _StubCall()
    for i in range(len(sessions)):                 # same order of calls as run_unit
        stub.current = i + 1
        strat.context_for_session(i)
        if hasattr(strat, "summary_input_sessions"):
            stub.allowed = strat.summary_input_sessions(i)
        strat.after_session(i, stub, "evidence")
    return strat.context_for_question(q["question"])


def _init(cfg):
    _W.update(cfg=cfg, tc=TokenCounter(cfg["tokenizer"]))


def _run(q, strategies):
    turns, sids = evidence(q)
    rows = []
    for name in strategies:
        ctx = answer_context(q, name)
        seen = {int(m) for m in HEADER_RE.findall(ctx)}
        found = [line in ctx for _, line in turns]
        rows.append({"label": SIM_LABEL, "qid": q["question_id"], "question_type": q["question_type"],
                     "strategy": name, "n_evidence_turns": len(turns), "n_found": sum(found),
                     "all_turns_found": bool(turns) and all(found),
                     "any_turn_found": any(found),
                     "n_evidence_sessions": len(sids),
                     "all_sessions_visible": sids <= seen if sids else False,
                     "context_tokens": _W["tc"].count(ctx)})
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sample", choices=["pilot", "main"], default="main")
    ap.add_argument("--config")
    ap.add_argument("--strategies", nargs="+", default=list(REGISTRY) + list(VARIANTS))
    ap.add_argument("--workers", type=int, default=max(1, min(8, (os.cpu_count() or 2) - 2)))
    ap.add_argument("--report-dir")
    args = ap.parse_args()
    cfg = load_config(args.config)
    root = Path(cfg["_root"])
    rep = Path(args.report_dir or root / "reports" / "offline7" / "evidence")
    rep.mkdir(parents=True, exist_ok=True)
    ids = json.loads((root / cfg["sample_file"]).read_text(encoding="utf-8"))[args.sample]
    data = {q["question_id"]: q for q in load_dataset(root / cfg["data_file"])}
    qs = [data[i] for i in ids if not i.endswith("_abs")]
    rows = []
    with ProcessPoolExecutor(max_workers=args.workers, initializer=_init, initargs=(cfg,)) as ex:
        futs = [ex.submit(_run, q, args.strategies) for q in qs]
        for f in tqdm(as_completed(futs), total=len(futs)):
            rows.extend(f.result())
    df = pd.DataFrame(rows).sort_values(["strategy", "qid"])
    df.to_csv(rep / "evidence_by_question_SIMULATED.csv", index=False)
    labelled = df[df.n_evidence_turns > 0]
    summ = df.groupby("strategy").agg(
        n_questions=("qid", "size"),
        all_sessions_visible_pct=("all_sessions_visible", lambda s: 100 * s.mean()),
        n_with_turn_labels=("n_evidence_turns", lambda s: int((s > 0).sum())),
        context_tokens_mean=("context_tokens", "mean")).reset_index()
    t = labelled.groupby("strategy").agg(all_turns_found_pct=("all_turns_found", lambda s: 100 * s.mean()),
                                         any_turn_found_pct=("any_turn_found", lambda s: 100 * s.mean()),
                                         turn_recall_pct=("n_found", "sum")).reset_index()
    tot = labelled.groupby("strategy").n_evidence_turns.sum()
    t["turn_recall_pct"] = 100 * t.turn_recall_pct / t.strategy.map(tot)
    summ = summ.merge(t, on="strategy", how="left")
    summ.insert(0, "label", SIM_LABEL)
    summ.to_csv(rep / "evidence_summary_SIMULATED.csv", index=False)
    bt = labelled.pivot_table(index="question_type", columns="strategy", values="all_turns_found", aggfunc="mean") * 100
    bt.round(1).to_csv(rep / "evidence_by_type_SIMULATED.csv")
    (rep / "run_meta.json").write_text(json.dumps({"label": SIM_LABEL, "sample": args.sample, "n_questions": len(qs),
                                                   "excluded_abstention": len(ids) - len(qs),
                                                   "strategies": args.strategies,
                                                   "strategy_params": cfg["strategies"]}, indent=2))
    print(summ.round(1).to_string(index=False))
    print(bt.round(0).to_string())


if __name__ == "__main__":
    main()
