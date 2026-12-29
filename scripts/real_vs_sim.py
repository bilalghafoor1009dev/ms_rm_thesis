"""Real vs simulated cache hits (FREE run on NVIDIA's endpoint, which reports cached_tokens).

For every finished unit (question x strategy) of a real run, the provider-reported hit share of
input tokens is compared with the simulator's for the same unit (baseline scenario). Only the
calls of the attempt that produced the answer are counted, so retried units are not double
counted. The real model (Nemotron) has its own tokenizer, so token COUNTS differ from the
simulator's DeepSeek tokenizer; the comparison is therefore made on the hit SHARE, and a cost
"with the measured hit share" applies that share to the simulator's token totals at DeepSeek prices.

  python scripts/real_vs_sim.py --run experiments/nvidia_pilot --repeat experiments/nvidia_smoke
Writes reports/offline7/nvidia_validation/{real_vs_sim_by_unit,real_vs_sim_summary,repeatability}.csv
and run_meta.json.
"""
import _path  # noqa: F401
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from cor.config import load_config

ORDER = ["full_history", "rolling_window", "running_summary", "periodic_summary", "bm25", "dense", "hybrid"]


def real_units(run_dir, block=64):
    run_dir = Path(run_dir)
    ans = [json.loads(line) for line in open(run_dir / "answers.jsonl")]
    keep = {(a["qid"], a["strategy"], str(a["run"]), a["attempt"]) for a in ans}
    calls = pd.DataFrame([json.loads(line) for line in open(run_dir / "calls.jsonl")])
    calls["run"] = calls["run"].astype(str)
    calls = calls[[(q, s, r, t) in keep for q, s, r, t in
                   zip(calls.qid, calls.strategy, calls.run, calls.attempt)]]
    calls = calls.sort_values("ts")
    calls["gap_s"] = calls.groupby(["qid", "strategy"]).ts.diff()   # seconds since the unit's previous call
    calls["lost"] = (calls.hit == 0) & calls.duplicated(["qid", "strategy"])   # no hit, not the first call
    # a hit was possible only if the previous prompt filled at least one cache block
    prev = calls.assign(n=calls.hit + calls.miss).groupby(["qid", "strategy"]).n.shift()
    calls["possible"] = prev >= block
    calls["lost_possible"] = calls.lost & calls.possible
    g = calls.groupby(["qid", "strategy"]).agg(real_lost=("lost", "sum"), real_possible=("possible", "sum"),
                                               real_lost_possible=("lost_possible", "sum"), real_hit=("hit", "sum"), real_miss=("miss", "sum"),
                                               real_out=("out", "sum"), real_calls=("hit", "size"),
                                               max_gap_s=("gap_s", "max"),
                                               lost_max_gap_s=("gap_s", lambda x: x[calls.loc[x.index, "lost"]].max()),
                                               model=("model", "first")).reset_index()
    g["real_share"] = g.real_hit / (g.real_hit + g.real_miss)
    return g


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--repeat", help="a second real run of some of the same units (repeatability)")
    ap.add_argument("--sim", default="reports/offline7/pilot/unit_tokens_SIMULATED.csv")
    ap.add_argument("--scenario", default="baseline")
    ap.add_argument("--config", default="config/nvidia_free.yaml")
    ap.add_argument("--out", default="reports/offline7/nvidia_validation")
    ap.add_argument("--expiry", help="a cache-expiry run (scripts/cache_expiry.py)")
    args = ap.parse_args()
    cfg = load_config(args.config)
    p = cfg["prices_per_million"]
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    allc = pd.DataFrame([json.loads(line) for line in open(Path(args.run) / "calls.jsonl")])
    pos = allc.hit[allc.hit > 0].astype(int)
    block = int(np.gcd.reduce(pos.to_numpy()))     # the endpoint's cache block, from its own counts
    real = real_units(args.run, block)
    sim = pd.read_csv(args.sim)
    sim = sim[sim.scenario == args.scenario]
    sim = sim[["qid", "question_type", "strategy", "hit", "miss", "out", "n_calls"]].rename(
        columns={"hit": "sim_hit", "miss": "sim_miss", "out": "sim_out", "n_calls": "sim_calls"})
    u = real.merge(sim, on=["qid", "strategy"], how="inner")
    u["sim_share"] = u.sim_hit / (u.sim_hit + u.sim_miss)
    tot = u.sim_hit + u.sim_miss
    u["cost_sim"] = (u.sim_hit * p["hit"] + u.sim_miss * p["miss"] + u.sim_out * p["output"]) / 1e6
    u["cost_measured_share"] = (tot * (u.real_share * p["hit"] + (1 - u.real_share) * p["miss"])
                                + u.sim_out * p["output"]) / 1e6
    u.to_csv(out / "real_vs_sim_by_unit.csv", index=False)

    rows = []
    for s, d in u.groupby("strategy"):
        rh, rm = d.real_hit.sum(), d.real_miss.sum()
        sh, sm = d.sim_hit.sum(), d.sim_miss.sum()
        rows.append({"strategy": s, "n_questions": len(d),
                     "real_hit_share": rh / (rh + rm), "sim_hit_share": sh / (sh + sm),
                     "diff_pp": 100 * (rh / (rh + rm) - sh / (sh + sm)),
                     "max_abs_unit_diff_pp": 100 * (d.real_share - d.sim_share).abs().max(),
                     "cost_sim": d.cost_sim.mean(), "cost_measured_share": d.cost_measured_share.mean(),
                     "real_calls": d.real_calls.sum(), "sim_calls": d.sim_calls.sum(),
                     "calls_no_hit_after_first": d.real_lost.sum(),
                     "calls_hit_possible": d.real_possible.sum(),
                     "calls_no_hit_though_possible": d.real_lost_possible.sum()})
    sm = pd.DataFrame(rows)
    sm["order"] = sm.strategy.map({s: i for i, s in enumerate(ORDER)})
    sm = sm.sort_values("order").drop(columns="order")
    # cost rankings, only over questions that every strategy has finished (else not comparable)
    full_q = u.groupby("qid").strategy.nunique()
    full_q = full_q[full_q == len(ORDER)].index
    common = u[u.qid.isin(full_q)].groupby("strategy")[["cost_sim", "cost_measured_share"]].mean()
    sm["cost_sim_common"] = sm.strategy.map(common.cost_sim.to_dict())
    sm["cost_measured_common"] = sm.strategy.map(common.cost_measured_share.to_dict())
    sm["rank_sim_common"] = sm.strategy.map(common.cost_sim.rank().to_dict())
    sm["rank_measured_common"] = sm.strategy.map(common.cost_measured_share.rank().to_dict())
    sm.to_csv(out / "real_vs_sim_summary.csv", index=False)

    meta = {"run": args.run, "model": sorted(real.model.unique().tolist()),
            "cache_block_tokens": block, "n_nonzero_cached_counts": int(len(pos)),
            "max_prompt_tokens": int((allc.hit + allc.miss).max()),
            "sim_file": args.sim, "scenario": args.scenario, "prices": p,
            "n_units": int(len(u)), "n_questions": int(u.qid.nunique()),
            "n_questions_all_strategies": int(len(full_q)),
            "real_calls": int(u.real_calls.sum()),
            "max_gap_s_by_strategy": {k: float(v) for k, v in u.groupby("strategy").max_gap_s.max().items()},
            "lost_max_gap_s_by_strategy": {k: (None if pd.isna(v) else float(v))
                                           for k, v in u.groupby("strategy").lost_max_gap_s.max().items()}}
    if args.expiry:     # one prompt per gap: probe after the gap, then an immediate control call
        e = pd.DataFrame([json.loads(line) for line in open(Path(args.expiry) / "expiry_calls.jsonl")])
        pv = e[e.phase != "prime"].pivot_table(index="gap_min", columns="phase", values=["hit", "prompt"])
        ex = pd.DataFrame({"gap_min": pv.index, "prompt_tokens": pv["prompt"]["probe"].astype(int).values,
                           "probe_hit_share": (pv["hit"]["probe"] / pv["prompt"]["probe"]).values,
                           "control_hit_share": (pv["hit"]["control"] / pv["prompt"]["control"]).values})
        ex.to_csv(out / "expiry.csv", index=False)
        alive = ex[ex.probe_hit_share > 0.5].gap_min
        gone = ex[ex.probe_hit_share == 0].gap_min
        meta["expiry"] = {"run": args.expiry, "gaps_min": ex.gap_min.tolist(),
                          "prompt_tokens": int(ex.prompt_tokens.median()),
                          "survived_max_min": float(alive.max()), "expired_min_min": float(gone.min()),
                          "controls_all_hit": bool((ex.control_hit_share > 0.5).all()),
                          "monotone": bool(alive.max() < gone.min())}
    if args.repeat:
        r2 = real_units(args.repeat, block)
        rep = real.merge(r2, on=["qid", "strategy"], suffixes=("_a", "_b"))
        rep["diff_pp"] = 100 * (rep.real_share_a - rep.real_share_b)
        rep[["qid", "strategy", "real_share_a", "real_share_b", "diff_pp"]].to_csv(
            out / "repeatability.csv", index=False)
        meta["repeat_run"] = args.repeat
        meta["repeat_units"] = int(len(rep))
        meta["repeat_max_abs_diff_pp"] = float(rep.diff_pp.abs().max()) if len(rep) else None
    jdir = Path(args.run) / "judge"     # accuracy, if the run has been judged (scripts/judge.py)
    acc = []
    for f in sorted(jdir.glob("*__run1.jsonl.eval-results-*")) if jdir.exists() else []:
        lab = [json.loads(line) for line in open(f)]
        acc.append({"strategy": f.name.split("__")[0], "n": len(lab),
                    "correct": sum(bool(x["autoeval_label"]["label"]) for x in lab),
                    "correct_abs": sum(bool(x["autoeval_label"]["label"]) for x in lab
                                       if x["question_id"].endswith("_abs")),
                    "correct_common": sum(bool(x["autoeval_label"]["label"]) for x in lab if x["question_id"] in set(full_q)),
                    "judge": lab[0]["autoeval_label"]["model"] if lab else None})
    if acc:
        pd.DataFrame(acc).to_csv(out / "accuracy.csv", index=False)
        meta["judge"] = acc[0]["judge"]
    (out / "run_meta.json").write_text(json.dumps(meta, indent=2))
    pd.set_option("display.width", 200)
    print(sm.round(4).to_string(index=False))
    print(json.dumps(meta, indent=2))


if __name__ == "__main__":
    main()
