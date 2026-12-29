"""Cache lifetimes with coarser cache units (64, 1,024 and 2,112 tokens). NO API; SIMULATED.

One call per session uses the logs of the runs that simulated 1,024 and 2,112 tokens directly. One
call per user turn was logged at 64 tokens only, but the log holds the matched prefix of every call
before rounding, so the hits for another unit size are that length rounded down to whole units. This
rounding is checked against the direct runs (they differ on a few calls only, because every run has
its own identifier, which shifts prompts by a token or two). Lifetimes follow the gap rule of
lifetime_turn_level.py.

  python scripts/lifetime_units.py

Writes units_lifetimes, units_fh_vs_dense and units_crossings (all _SIMULATED.csv) to
reports/v14/lifetime.
"""
import _path  # noqa: F401
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from cor.cachesim import SIM_LABEL
from cor.config import load_config
from cor.costs import cost_with_cache
from cor.data import load_dataset
from lifetime_turn_level import INF, LIFETIMES, gap_column, hits, session_gaps

UNITS = [64, 1024, 2112]
GRID = list(range(1, 61))
KEY = ["qid", "strategy", "session", "prompt_tokens", "out"]


def rounded(matched, unit):
    return matched // unit * unit


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--experiments", default="experiments/v14")
    ap.add_argument("--report-dir", default="reports/v14/lifetime")
    ap.add_argument("--bootstrap", type=int, default=2000)
    args = ap.parse_args()
    cfg = load_config()
    root, exp, rep = Path(cfg["_root"]), Path(args.experiments), Path(args.report_dir)
    prices = cfg["prices_per_million"]
    ids = set(json.loads((root / cfg["sample_file"]).read_text())["main"])
    gaps = {q["question_id"]: session_gaps(q) for q in load_dataset(root / cfg["data_file"]) if q["question_id"] in ids}

    trn = pd.read_csv(exp / "turnlevel/calls_SIMULATED.csv",
                      usecols=KEY + ["matched__warm", "hit__warm", "matched__cold_sessions", "hit__cold_sessions"])
    main_run = pd.read_csv(exp / "main/calls_SIMULATED.csv", usecols=KEY + ["matched__baseline", "hit__baseline"])
    assert (rounded(main_run.matched__baseline, 64) == main_run.hit__baseline).all()
    for c in ("warm", "cold_sessions"):
        assert (rounded(trn[f"matched__{c}"], 64) == trn[f"hit__{c}"]).all()
    ses = {64: main_run.assign(w=main_run.hit__baseline, c=0)}
    by_strategy = main_run.assign(p=main_run.prompt_tokens).groupby("strategy").p.sum()
    for folder, col, unit in (("interval", "test_block_1024", 1024), ("block2112", "block_2112", 2112)):
        d = pd.read_csv(exp / folder / "calls_SIMULATED.csv", usecols=KEY + [f"hit__{col}"])
        assert set(d.qid) == ids and len(d) == len(main_run)
        rule = rounded(main_run.matched__baseline, unit).groupby(main_run.strategy).sum()
        direct = d[f"hit__{col}"].groupby(d.strategy).sum()
        worst = float(((rule - direct).abs() / by_strategy).max())
        assert worst < 1e-3, (folder, worst)
        print(f"{unit}-token units: rounding and direct simulation differ by at most {100 * worst:.4f}% of input tokens")
        ses[unit] = d.assign(w=d[f"hit__{col}"], c=0)
    turn = {u: trn.assign(w=rounded(trn.matched__warm, u), c=rounded(trn.matched__cold_sessions, u)) for u in UNITS}

    rng = np.random.default_rng(cfg["seed"])
    boot = rng.integers(0, len(ids), (args.bootstrap, len(ids)))
    table, comp, cross = [], [], []
    for design, logs in (("session", ses), ("turn", turn)):
        for unit, c in logs.items():
            g = gap_column(c, gaps)

            def cost(life):
                h = hits(c, g, life, "w", "c")
                return pd.Series(cost_with_cache(h, c.prompt_tokens - h, c.out, prices)).groupby([c.strategy, c.qid]).sum()

            for name, life in LIFETIMES.items():
                m = cost(life).groupby(level=0).mean()
                rk = m.rank(method="min").astype(int)
                table += [{"label": SIM_LABEL, "design": design, "unit_tokens": unit, "lifetime": name, "strategy": s,
                           "cost_$": m[s], "rank": rk[s]} for s in m.index]
            if design == "turn":
                continue
            rows = []
            for d in GRID + [INF]:
                a = cost(24 * d if d != INF else INF)
                diff = (a["full_history"] - a["dense"]).to_numpy()
                lo, hi = np.percentile(diff[boot].mean(1), [2.5, 97.5])
                rows.append({"label": SIM_LABEL, "unit_tokens": unit, "days": d, "fh_$": a["full_history"].mean(),
                             "dense_$": a["dense"].mean(), "mean_diff_$": diff.mean(), "ci95_low_$": lo, "ci95_high_$": hi,
                             "dense_cheaper_n": int((diff > 0).sum()), "n_questions": len(diff)})
            t = pd.DataFrame(rows)
            comp.append(t)
            f = t[t.days != INF]
            lower, clear = f[f["mean_diff_$"] < 0].days, f[f["ci95_high_$"] < 0].days
            cross.append({"label": SIM_LABEL, "unit_tokens": unit, "fh_lower_mean_from_days": lower.min() if len(lower) else None,
                          "fh_clearly_lower_from_days": clear.min() if len(clear) else None})
    tb = pd.DataFrame(table)
    tb.to_csv(rep / "units_lifetimes_SIMULATED.csv", index=False)
    pd.concat(comp).to_csv(rep / "units_fh_vs_dense_SIMULATED.csv", index=False)
    pd.DataFrame(cross).to_csv(rep / "units_crossings_SIMULATED.csv", index=False)
    print(pd.DataFrame(cross).to_string(index=False))
    best = tb[tb["rank"] == 1].pivot(index=["design", "unit_tokens"], columns="lifetime", values="strategy")[list(LIFETIMES)]
    print(best.to_string())


if __name__ == "__main__":
    main()
