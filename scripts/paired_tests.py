"""Paired comparisons and the same-day chronology check. NO API CALLS; ALL OUTPUTS ARE SIMULATED.

Reads the per-question token totals written by simulate_scenarios.py and

  1. compares strategies with a PAIRED bootstrap: for every pair of strategies the per-question
     cost difference is resampled over questions, and two strategies tie only if the 95%
     interval of their mean difference contains zero (instead of checking whether one
     strategy's mean lies inside the other's interval);
  2. does the same for every summary-length / window-size run against the main design,
     pairing the changed strategy with each unchanged strategy on the same questions;
  3. re-computes the main results without the questions whose histories contain sessions
     dated later on the same day as the question (temporal cutoff check).

  python scripts/paired_tests.py

Writes reports/offline7/paired/{pairs_main,pairs_sensitivity,chronology_exclusion}_SIMULATED.csv
and run_meta.json.
"""
import _path  # noqa: F401
import argparse
import json
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

from cor.costs import cost_with_cache

LABEL = "SIMULATED"
SCENARIOS = ("baseline", "conservative", "optimistic")


def parse_date(s):
    day, rest = s.split(" (")
    return datetime.strptime(f"{day} {rest.split(') ')[1]}", "%Y/%m/%d %H:%M")


def per_question(units_csv, prices):
    u = pd.read_csv(units_csv)
    u = u[u.role == "scenario"].copy()
    u["cost"] = cost_with_cache(u.hit, u.miss, u.out, prices)
    # mean over runs -> one cost per (scenario, strategy, question)
    return u.groupby(["scenario", "strategy", "qid"]).cost.mean().unstack("qid")


def paired(a, b, boot_idx):
    """a, b: per-question costs on the same questions (same order). Returns mean diff and 95% CI."""
    d = a - b
    bd = d[boot_idx].mean(axis=1)
    lo, hi = np.percentile(bd, [2.5, 97.5])
    return d.mean(), lo, hi


def same_day_late_questions(data, qids):
    out = {}
    for q in data:
        if q["question_id"] not in qids:
            continue
        qd = parse_date(q["question_date"])
        late = [d for d in q["haystack_dates"] if parse_date(d) > qd]
        if late:
            assert all(d[:10] == q["question_date"][:10] for d in late), q["question_id"]
            out[q["question_id"]] = len(late)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--reports", default="reports/offline7")
    ap.add_argument("--data", default="data/longmemeval_s_cleaned.json")
    ap.add_argument("--bootstrap", type=int, default=2000)
    ap.add_argument("--seed", type=int, default=2026)
    args = ap.parse_args()
    rep = Path(args.reports)
    out = rep / "paired"
    out.mkdir(parents=True, exist_ok=True)

    meta = json.loads((rep / "main" / "run_meta.json").read_text(encoding="utf-8"))
    prices = meta["prices_per_million"]
    main = per_question(rep / "main" / "unit_tokens_SIMULATED.csv", prices)
    qids = list(main.columns)
    rng = np.random.default_rng(args.seed)
    boot = rng.integers(0, len(qids), (args.bootstrap, len(qids)))   # same resamples for every pair

    # 1. all strategy pairs in the main design
    rows = []
    for scen in SCENARIOS:
        m = main.loc[scen]
        strats = sorted(m.index, key=lambda s: m.loc[s].mean())
        for i, a in enumerate(strats):
            for b in strats[i + 1:]:
                diff, lo, hi = paired(m.loc[a, qids].to_numpy(), m.loc[b, qids].to_numpy(), boot)
                rows.append({"label": LABEL, "scenario": scen, "cheaper": a, "dearer": b,
                             "cost_cheaper_$": m.loc[a].mean(), "cost_dearer_$": m.loc[b].mean(),
                             "mean_diff_$": diff, "ci95_low_$": lo, "ci95_high_$": hi,
                             "tie": bool(lo <= 0 <= hi), "n_questions": len(qids)})
    pd.DataFrame(rows).to_csv(out / "pairs_main_SIMULATED.csv", index=False)

    # 2. sensitivity runs: changed strategy vs every unchanged strategy, paired on the same questions
    changed = {"summary_500": ["periodic_summary", "running_summary"],
               "summary_1000": ["periodic_summary", "running_summary"],
               "summary_1500": ["periodic_summary", "running_summary"],
               "topk_5": ["bm25", "dense", "hybrid"], "topk_20": ["bm25", "dense", "hybrid"],
               "topk_50": ["bm25", "dense", "hybrid"], "rewrite_3": ["periodic_summary"], "rewrite_10": ["periodic_summary"],
               "window_4000": ["rolling_window"], "window_16000": ["rolling_window"]}
    rows = []
    for run, strats in changed.items():
        f = rep / "sensitivity" / run / "unit_tokens_SIMULATED.csv"
        if not f.exists():
            continue
        sm = json.loads((f.parent / "run_meta.json").read_text(encoding="utf-8"))
        assert sm["prices_per_million"] == prices, run
        sens = per_question(f, prices).loc["baseline"]
        base = main.loc["baseline"]
        for s in strats:
            a = sens.loc[s, qids].to_numpy()
            for o in base.index:
                if o in strats:
                    continue
                diff, lo, hi = paired(a, base.loc[o, qids].to_numpy(), boot)
                rows.append({"label": LABEL, "run": run, "strategy": s, "other": o,
                             "cost_$": a.mean(), "cost_other_$": base.loc[o].mean(),
                             "mean_diff_$": diff, "ci95_low_$": lo, "ci95_high_$": hi,
                             "tie": bool(lo <= 0 <= hi), "n_questions": len(qids)})
    pd.DataFrame(rows).to_csv(out / "pairs_sensitivity_SIMULATED.csv", index=False)

    # 3. main results without questions that have sessions later on the question's day
    data = json.loads(Path(args.data).read_text(encoding="utf-8"))
    late = same_day_late_questions(data, set(qids))
    keep = [q for q in qids if q not in late]
    rows = []
    for scen in SCENARIOS:
        m = main.loc[scen]
        full = m[qids].mean(axis=1).rank(method="min")
        kept = m[keep].mean(axis=1)
        kr = kept.rank(method="min")
        for s in m.index:
            rows.append({"label": LABEL, "scenario": scen, "strategy": s,
                         "cost_all_$": m.loc[s, qids].mean(), "rank_all": int(full[s]),
                         "cost_excluded_$": kept[s], "rank_excluded": int(kr[s]),
                         "n_all": len(qids), "n_excluded_sample": len(keep)})
    pd.DataFrame(rows).to_csv(out / "chronology_exclusion_SIMULATED.csv", index=False)

    (out / "run_meta.json").write_text(json.dumps({
        "label": LABEL, "note": "Paired bootstrap over questions; no API calls.",
        "finished": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "bootstrap": args.bootstrap,
        "seed": args.seed, "prices_per_million": prices, "n_questions": len(qids),
        "same_day_late_questions": late, "n_questions_after_exclusion": len(keep),
        "max_sessions_dropped_per_question": max(late.values()) if late else 0,
    }, indent=2), encoding="utf-8")
    print(f"wrote {out}  ({len(late)} questions with same-day later sessions excluded in check 3)")


if __name__ == "__main__":
    main()
