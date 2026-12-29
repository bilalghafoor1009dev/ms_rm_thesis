"""Offline test of two design assumptions. NO API CALLS; ALL OUTPUTS ARE SIMULATED.

The main design makes ONE call per session and never lets the cache expire. This script replays
the same questions with ONE CALL PER USER TURN and compares a cache that stays warm for the whole
conversation with a cache that is EMPTY at the start of every session. Lifetimes between these two
extremes are applied to the benchmark's timestamps by scripts/lifetime_turn_level.py.

  python scripts/simulate_turn_level.py --sample pilot              # slow: ~5x more calls
  python scripts/simulate_turn_level.py --sample pilot --limit 2

Writes reports/offline7/turnlevel/{turnlevel_summary_SIMULATED.csv, turnlevel_SIMULATED.md,
answer_context_SIMULATED.csv, run_meta.json} and a per-call log under experiments/.
"""
import os

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")

import _path  # noqa: E402,F401
import argparse  # noqa: E402
import json  # noqa: E402
import subprocess  # noqa: E402
import time  # noqa: E402
import gc  # noqa: E402
import multiprocessing as mp  # noqa: E402
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait  # noqa: E402
from pathlib import Path  # noqa: E402

import pandas as pd  # noqa: E402
from tqdm import tqdm  # noqa: E402

from cor.cachesim import SIM_LABEL, CacheScenario, ChatTemplateEncoder, RowCollector, ScenarioClient  # noqa: E402
from cor.config import load_config  # noqa: E402
from cor.costs import cost_with_cache, cost_without_cache  # noqa: E402
from cor.data import load_dataset  # noqa: E402
from cor.strategies import REGISTRY  # noqa: E402
from cor.tokens import TokenCounter  # noqa: E402
from cor.turnlevel import run_unit_turns  # noqa: E402

SCENARIOS = [
    CacheScenario("warm", lookback=4,
                  description="Cache never expires (sessions replayed back to back)."),
    CacheScenario("cold_sessions", lookback=4, expire_between_sessions=True,
                  description="Cache is empty at the start of every session; warm inside a session."),
    CacheScenario("cold_sessions_conservative", lookback=4, build_lag=1, p_lookup_fail=0.10,
                  expire_between_sessions=True,
                  description="As cold_sessions, plus construction delay and 10% failed lookups (placeholder)."),
]
LABELS = {"warm": "per turn, cache never expires",
          "cold_sessions": "per turn, cold cache at each session start",
          "cold_sessions_conservative": "per turn, cold start + conservative cache"}
_W = {}


def _init(cfg):
    tc = TokenCounter(cfg["tokenizer"])
    if not tc.exact:
        raise RuntimeError("Exact tokenizer not available offline; run once with network to cache it.")
    _W.update(cfg=cfg, tc=tc, client=ScenarioClient(cfg, tc, ChatTemplateEncoder(tc), SCENARIOS, primary="warm"))


def _run(q, strategy):
    col = RowCollector(_W["client"])
    run_unit_turns(q, strategy, 1, _W["client"], _W["cfg"], _W["tc"], col)
    return col.rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sample", choices=["pilot", "main"], default="pilot")
    ap.add_argument("--config")
    ap.add_argument("--strategies", nargs="+", default=list(REGISTRY))
    ap.add_argument("--limit", type=int)
    ap.add_argument("--workers", type=int, default=max(1, min(8, (os.cpu_count() or 2) - 2)))
    ap.add_argument("--report-dir")
    ap.add_argument("--tasks-per-worker", type=int, default=20,
                    help="restart each worker process after this many units (releases memory)")
    ap.add_argument("--out", help="per-call output folder (default experiments/offline_<sample>7_turnlevel)")
    ap.add_argument("--fresh", action="store_true", help="ignore a previous partial run and start over")
    ap.add_argument("--session-level", help="scenario_summary_SIMULATED.csv of the one-call-per-session run "
                                            "(default: reports/offline7/<sample>/)")
    ap.add_argument("--session-calls", help="calls_SIMULATED.csv of the one-call-per-session run "
                                            "(default: experiments/offline_<sample>7/)")
    args = ap.parse_args()
    cfg = load_config(args.config)
    root = Path(cfg["_root"])
    rep = Path(args.report_dir or root / "reports" / "offline7" / "turnlevel")
    out = Path(args.out or root / "experiments" / f"offline_{args.sample}7_turnlevel")
    rep.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)
    prices = cfg["prices_per_million"]

    ids = json.loads((root / cfg["sample_file"]).read_text(encoding="utf-8"))[args.sample]
    if args.limit:
        ids = ids[: args.limit]
    print("Loading dataset ...", flush=True)
    wanted = set(ids)
    data = {q["question_id"]: q for q in load_dataset(root / cfg["data_file"]) if q["question_id"] in wanted}
    gc.collect()                                              # keep only the sampled questions in memory
    units = [(qid, s) for qid in ids for s in args.strategies]
    units.sort(key=lambda u: u[1] != "full_history")          # longest units first

    # Checkpointing: every finished unit is appended to calls_partial.csv at once, so an interrupted
    # run resumes where it stopped (re-run the same command) and never holds all rows in memory.
    part = out / "calls_partial.csv"
    if args.fresh and part.exists():
        part.unlink()
    done = set()
    if part.exists():
        prev = pd.read_csv(part, usecols=["qid", "strategy"])
        done = set(zip(prev.qid, prev.strategy))
        del prev
    todo = [u for u in units if u not in done]
    print(f"[{SIM_LABEL}] {len(units)} units ({len(done)} already done), one call per user turn | "
          f"workers={args.workers} | no API calls", flush=True)
    t0 = time.time()
    cols = list(pd.read_csv(part, nrows=0).columns) if part.exists() else None
    ctx = mp.get_context("spawn")
    with ProcessPoolExecutor(max_workers=args.workers, initializer=_init, initargs=(cfg,), mp_context=ctx,
                             max_tasks_per_child=args.tasks_per_worker) as ex:
        pending, it = set(), iter(todo)
        bar = tqdm(total=len(todo))

        def fill():
            for qid, s in it:
                pending.add(ex.submit(_run, data[qid], s))
                if len(pending) >= 2 * args.workers:          # bounded queue: little data in flight
                    return

        fill()
        while pending:
            finished, _ = wait(pending, return_when=FIRST_COMPLETED)
            for f in finished:
                pending.discard(f)
                df = pd.DataFrame(f.result())
                if cols is None:
                    cols = list(df.columns)
                df[cols].to_csv(part, mode="a", header=not part.exists(), index=False)
                bar.update(1)
            fill()
        bar.close()
    del data
    gc.collect()
    calls = pd.read_csv(part)
    calls.to_csv(out / "calls_SIMULATED.csv", index=False)

    nq = calls.qid.nunique()
    recs = []
    for s in SCENARIOS:
        g = calls.groupby("strategy").agg(prompt=("prompt_tokens", "sum"), hit=(f"hit__{s.name}", "sum"),
                                          out=("out", "sum"), n_calls=("kind", "size")) / nq
        for strat, r in g.iterrows():
            miss = r.prompt - r.hit
            recs.append({"label": SIM_LABEL, "schedule": LABELS[s.name], "scenario": s.name, "strategy": strat,
                         "n_questions": nq, "calls_per_q": r.n_calls, "input_tokens_per_q": r.prompt,
                         "cache_hit_rate_%": 100 * r.hit / r.prompt,
                         "cost_cache_per_q_$": cost_with_cache(r.hit, miss, r.out, prices),
                         "cost_nocache_per_q_$": cost_without_cache(r.hit, miss, r.out, prices)})
    # the main design (one call per session), for comparison
    sl = Path(args.session_level or root / "reports" / "offline7" / args.sample / "scenario_summary_SIMULATED.csv")
    if sl.exists() and not args.limit:
        ss = pd.read_csv(sl)
        b = ss[(ss.scenario == "baseline") & ss.strategy.isin(args.strategies)]
        for _, r in b.iterrows():
            common = {"label": SIM_LABEL, "strategy": r.strategy, "n_questions": int(r.n_questions),
                      "calls_per_q": float("nan"), "input_tokens_per_q": r.input_tokens_per_q,
                      "cost_nocache_per_q_$": r["cost_nocache_per_q_$"]}
            recs.append({**common, "schedule": "per session, cache never expires (main design)",
                         "scenario": "session_warm", "cache_hit_rate_%": r["cache_hit_rate_%"],
                         "cost_cache_per_q_$": r["cost_cache_per_q_$"]})
            # one call per session + cold start at every session = no call ever finds a cache entry
            recs.append({**common, "schedule": "per session, cold cache at each session start",
                         "scenario": "session_cold", "cache_hit_rate_%": 0.0,
                         "cost_cache_per_q_$": r["cost_nocache_per_q_$"]})
    summ = pd.DataFrame(recs)
    summ["rank_cache"] = summ.groupby("scenario")["cost_cache_per_q_$"].rank(method="min").astype(int)
    summ.to_csv(rep / "turnlevel_summary_SIMULATED.csv", index=False)

    # context the model sees when it answers the question (identical in every schedule)
    sc = Path(args.session_calls or root / "experiments" / f"offline_{args.sample}7" / "calls_SIMULATED.csv")
    src = pd.read_csv(sc) if sc.exists() else calls
    a = src[src.kind == "answer"].groupby("strategy").prompt_tokens.agg(["mean", "min", "max"]).round(0).astype(int)
    a.columns = ["answer_prompt_tokens_mean", "min", "max"]
    full = a.loc["full_history", "answer_prompt_tokens_mean"] if "full_history" in a.index else None
    if full:
        a["share_of_full_history_%"] = (100 * a.answer_prompt_tokens_mean / full).round(1)
    a = a.sort_values("answer_prompt_tokens_mean", ascending=False)
    a.to_csv(rep / "answer_context_SIMULATED.csv")

    order = ["session_warm", "session_cold", "warm", "cold_sessions", "cold_sessions_conservative"]
    order = [o for o in order if o in set(summ.scenario)]
    cost = summ.pivot(index="strategy", columns="scenario", values="cost_cache_per_q_$")[order]
    hit = summ.pivot(index="strategy", columns="scenario", values="cache_hit_rate_%")[order]
    rank = summ.pivot(index="strategy", columns="scenario", values="rank_cache")[order]
    sort_col = "cold_sessions"
    md = [f"# Turn-level and cold-session test ({args.sample} sample, {nq} questions) — SIMULATED", "",
          "> **SIMULATED.** No API calls, no accuracy. Token counts are exact; cache hits follow stated assumptions.", "",
          "Scenarios:", ""] + [f"- `{k}`: {v}" for k, v in
                               {"session_warm": "one call per session, cache never expires (the main design, baseline scenario)",
                                "session_cold": "one call per session, cache empty at each session start (no call can hit)",
                                **{s.name: "one call per user turn. " + s.description for s in SCENARIOS}}.items() if k in order]
    md += ["", "## Cost per question with caching (US$)", "", cost.sort_values(sort_col).round(4).to_markdown(),
           "", "## Cache-hit rate (%)", "", hit.loc[cost.sort_values(sort_col).index].round(1).to_markdown(),
           "", "## Cost rank (1 = cheapest)", "", rank.loc[cost.sort_values(sort_col).index].to_markdown(),
           "", "## Calls and input tokens per question, one call per user turn", "",
           summ[summ.scenario == "warm"].set_index("strategy")[["calls_per_q", "input_tokens_per_q"]]
           .loc[cost.sort_values(sort_col).index].round(0).to_markdown(),
           "", "## Context size when the question is answered (prompt tokens of the answer call)", "",
           a.to_markdown(), ""]
    (rep / "turnlevel_SIMULATED.md").write_text("\n".join(md), encoding="utf-8")
    try:
        commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
    except Exception:  # noqa: BLE001
        commit = None
    (rep / "run_meta.json").write_text(json.dumps({
        "label": SIM_LABEL, "finished": time.strftime("%Y-%m-%d %H:%M:%S"), "seconds": round(time.time() - t0, 1),
        "sample": args.sample, "n_questions": nq, "strategies": args.strategies, "git_commit": commit,
        "prices_per_million": prices, "scenarios": [s.as_dict() for s in SCENARIOS],
        "strategy_params": cfg["strategies"]}, indent=2), encoding="utf-8")
    print("\n".join(md))
    print(f"\nOutputs: {rep}  [{time.time() - t0:.0f}s]")


if __name__ == "__main__":
    main()
