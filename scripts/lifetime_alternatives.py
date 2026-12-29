"""Cache lifetimes for the configurations outside the main seven. NO API; SIMULATED.

Applies the gap rule of lifetime_turn_level.py to the logs of the cache-friendly window, the
4,000-token window and the other numbers of retrieved turns, and finds the lifetime from which full
history has the lower mean cost, with a paired bootstrap over conversations.

  python scripts/lifetime_alternatives.py

Writes alternatives_by_lifetime, alternatives_crossings, other_settings_lifetimes and
answerable_by_lifetime (all _SIMULATED.csv) to reports/v14/lifetime.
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

COLS = ["qid", "strategy", "session", "prompt_tokens", "out"]
# name -> (log, strategy)
ALTERNATIVES = {"dense": ("v14/main", "dense"), "dense_k5": ("sens_topk_5", "dense"), "dense_k20": ("sens_topk_20", "dense"),
                "dense_k50": ("sens_topk_50", "dense"), "window_4000": ("sens_window_4000", "rolling_window"),
                "window_periodic": ("offline_main7_variants", "rolling_window_periodic")}
GRID = list(range(1, 36))


def per_question(calls, gaps, life, prices, warm="hit__baseline", cold=None):
    h = hits(calls, gap_column(calls, gaps), life, warm, cold)
    return pd.Series(cost_with_cache(h, calls.prompt_tokens - h, calls.out, prices), index=calls.index).groupby(calls.qid).sum().sort_index()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--experiments", default="experiments")
    ap.add_argument("--report-dir", default="reports/v14/lifetime")
    ap.add_argument("--evidence", default="reports/v14/evidence/evidence_by_question_SIMULATED.csv")
    ap.add_argument("--bootstrap", type=int, default=2000)
    args = ap.parse_args()
    cfg = load_config()
    root, exp, rep = Path(cfg["_root"]), Path(args.experiments), Path(args.report_dir)
    prices = cfg["prices_per_million"]
    ids = set(json.loads((root / cfg["sample_file"]).read_text())["main"])
    data = [q for q in load_dataset(root / cfg["data_file"]) if q["question_id"] in ids]
    gaps = {q["question_id"]: session_gaps(q) for q in data}
    one_day = {q["question_id"] for q in data if all(d[:10] == q["question_date"][:10] for d in q["haystack_dates"])}

    def load(folder, strategy, extra=("hit__baseline",)):
        c = pd.read_csv(exp / folder / "calls_SIMULATED.csv", usecols=COLS + list(extra))
        c = c[c.strategy == strategy].reset_index(drop=True)
        assert set(c.qid) == ids, (folder, strategy)
        return c

    fh = load("v14/main", "full_history")
    rng = np.random.default_rng(cfg["seed"])
    boot = rng.integers(0, len(ids), (args.bootstrap, len(ids)))

    n_rest = len(ids - one_day)
    sub = {n_rest: rng.integers(0, n_rest, (args.bootstrap, n_rest))}

    def compare(f, a, days, keep=None):
        rows = []
        for d in days:
            life = INF if d == INF else 24 * d
            x, y = per_question(f, gaps, life, prices), per_question(a, gaps, life, prices)
            assert list(x.index) == list(y.index)
            if keep is not None:
                x, y = x[x.index.isin(keep)], y[y.index.isin(keep)]
            diff = (x - y).to_numpy()
            b = diff[boot if len(diff) == len(ids) else sub[len(diff)]].mean(1)
            lo, hi = np.percentile(b, [2.5, 97.5])
            rows.append({"days": d, "fh_$": x.mean(), "alternative_$": y.mean(), "mean_diff_$": diff.mean(), "ci95_low_$": lo, "ci95_high_$": hi})
        return pd.DataFrame(rows)

    def crossing(t):
        t = t[t.days != INF]
        lower = t[t["mean_diff_$"] < 0].days
        clear = t[t["ci95_high_$"] < 0].days
        return (lower.min() if len(lower) else None), (clear.min() if len(clear) else None)

    tables, cross = [], []
    pairs = {k: (fh, load(*v), None) for k, v in ALTERNATIVES.items()}
    pairs["dense_without_one_day_histories"] = (fh, pairs["dense"][1], ids - one_day)
    pairs["dense_native_chat_layout"] = (load("v14/chat_layout", "full_history"), load("v14/chat_layout", "dense"), None)
    for name, (f, a, keep) in pairs.items():
        t = compare(f, a, GRID + [INF], keep)
        t.insert(0, "alternative", name)
        t.insert(0, "label", SIM_LABEL)
        tables.append(t)
        lo, cl = crossing(t)
        cross.append({"label": SIM_LABEL, "alternative": name, "fh_lower_mean_from_days": lo, "fh_clearly_lower_from_days": cl,
                      "fh_never_expires_$": t["fh_$"].iloc[-1], "alternative_never_expires_$": t["alternative_$"].iloc[-1]})
    pd.concat(tables).to_csv(rep / "alternatives_by_lifetime_SIMULATED.csv", index=False)
    cr = pd.DataFrame(cross)
    cr.to_csv(rep / "alternatives_crossings_SIMULATED.csv", index=False)
    print(cr.to_string(index=False))

    rows = []
    turn = {"full_history": "v14/turnlevel", "periodic_summary": "v14/turnlevel", "dense": "v14/turnlevel",
            "rolling_window_periodic": "offline_main7_turnlevel_variants"}
    session = {k: v for k, v in ALTERNATIVES.items() if k != "dense"}
    turn = {k: (v, k) for k, v in turn.items()}
    for d, src in (("session", session), ("turn", turn)):
        for s, (folder, strat) in src.items():
            warm, cold = ("hit__baseline", None) if d == "session" else ("hit__warm", "hit__cold_sessions")
            c = load(folder, strat, [x for x in (warm, cold) if x])
            for n, life in LIFETIMES.items():
                rows.append({"label": SIM_LABEL, "design": d, "strategy": s, "lifetime": n,
                             "cost_$": per_question(c, gaps, life, prices, warm, cold).mean()})
    tl = pd.DataFrame(rows)
    tl.to_csv(rep / "other_settings_lifetimes_SIMULATED.csv", index=False)
    print(tl.pivot(index=["design", "strategy"], columns="lifetime", values="cost_$")[list(LIFETIMES)].round(4).to_string())

    # cost per answerable question: cost over all conversations / share with all evidence, both resampled
    ev = pd.read_csv(args.evidence)
    ev = ev[ev.strategy == "dense"].set_index("qid")["all_turns_found"].astype(float)
    dense = pairs["dense"][1]
    rows = []
    for d in range(1, 15):
        x, y = per_question(fh, gaps, 24 * d, prices), per_question(dense, gaps, 24 * d, prices)
        e = ev.reindex(x.index).to_numpy()
        r = x.to_numpy()[boot].mean(1) - y.to_numpy()[boot].mean(1) / np.nanmean(e[boot], axis=1)
        lo, hi = np.percentile(r, [2.5, 97.5])
        rows.append({"label": SIM_LABEL, "days": d, "fh_$": x.mean(), "dense_$": y.mean() / np.nanmean(e),
                     "ci95_low_$": lo, "ci95_high_$": hi})
    an = pd.DataFrame(rows)
    an.to_csv(rep / "answerable_by_lifetime_SIMULATED.csv", index=False)
    print(an.round(4).to_string(index=False))


if __name__ == "__main__":
    main()
