"""Step 4: cost per correct answer, cache vs no-cache, per-type results, McNemar + Holm,
bootstrap CIs, Pareto plot, and a filled-in Table 3 (results.md).

  python scripts/analyze.py --out experiments/main
  python scripts/analyze.py --out experiments/pilot_sim --fake-labels   # pipeline test only
"""
import _path  # noqa: F401
import argparse
import itertools
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from statsmodels.stats.contingency_tables import mcnemar  # noqa: E402
from statsmodels.stats.multitest import multipletests  # noqa: E402

from cor.config import load_config  # noqa: E402

FAKE_ACC = {"full_history": 0.80, "rolling_window": 0.45, "running_summary": 0.60,
            "periodic_summary": 0.60, "bm25": 0.70, "dense": 0.70, "hybrid": 0.72}


def load_labels(out, answers, fake, seed):
    if fake:
        rng = np.random.default_rng(seed)
        lab = answers[["qid", "strategy", "run"]].copy()
        lab["correct"] = [rng.random() < FAKE_ACC.get(s, 0.5) for s in lab.strategy]
        return lab
    rows = []
    for f in sorted((out / "judge").glob("*.eval-results-*")):
        strategy, run = f.name.split(".jsonl")[0].rsplit("__run", 1)
        for line in f.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            lab = r.get("autoeval_label")
            lab = lab.get("label") if isinstance(lab, dict) else lab
            rows.append({"qid": r["question_id"], "strategy": strategy, "run": int(run), "correct": bool(lab)})
    if not rows:
        raise SystemExit("No judge results in <out>/judge/*.eval-results-*. Run the judge first "
                         "(or --fake-labels to test the pipeline).")
    return pd.DataFrame(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--config")
    ap.add_argument("--fake-labels", action="store_true")
    ap.add_argument("--bootstrap", type=int, default=10000)
    ap.add_argument("--cost-from", help="take tokens and cost from ANOTHER run directory (e.g. a simulated "
                                        "run) and accuracy from --out. Use with an --accuracy-only run.")
    args = ap.parse_args()
    cfg = load_config(args.config)
    out = Path(args.out)
    res = out / "results"
    res.mkdir(exist_ok=True)
    p = cfg["prices_per_million"]
    tag = " [FAKE LABELS - PIPELINE TEST ONLY]" if args.fake_labels else ""
    if args.cost_from:
        tag += f" [ACCURACY MEASURED in {out}; COST AND CACHE FIGURES TAKEN FROM {args.cost_from}]"

    answers = pd.read_json(out / "answers.jsonl", lines=True).drop_duplicates(["qid", "strategy", "run"])
    calls = pd.read_json(out / "calls.jsonl", lines=True)
    wasted = calls[~calls.attempt.isin(answers.attempt)]
    calls = calls[calls.attempt.isin(answers.attempt)].copy()

    calls["cost_cache"] = (calls.hit * p["hit"] + calls.miss * p["miss"] + calls.out * p["output"]) / 1e6
    calls["cost_nocache"] = ((calls.hit + calls.miss) * p["miss"] + calls.out * p["output"]) / 1e6
    unit = calls.groupby(["qid", "strategy", "run"]).agg(
        hit=("hit", "sum"), miss=("miss", "sum"), out=("out", "sum"),
        cost_cache=("cost_cache", "sum"), cost_nocache=("cost_nocache", "sum"),
        latency=("latency", "sum"), n_calls=("kind", "size")).reset_index()
    if args.cost_from:      # cost per (question, strategy) from the other run, averaged over its runs
        cdir = Path(args.cost_from)
        c_ans = pd.read_json(cdir / "answers.jsonl", lines=True).drop_duplicates(["qid", "strategy", "run"])
        c = pd.read_json(cdir / "calls.jsonl", lines=True)
        c = c[c.attempt.isin(c_ans.attempt)].copy()
        c["cost_cache"] = (c.hit * p["hit"] + c.miss * p["miss"] + c.out * p["output"]) / 1e6
        c["cost_nocache"] = ((c.hit + c.miss) * p["miss"] + c.out * p["output"]) / 1e6
        cu = c.groupby(["qid", "strategy", "run"]).agg(
            hit=("hit", "sum"), miss=("miss", "sum"), out=("out", "sum"), cost_cache=("cost_cache", "sum"),
            cost_nocache=("cost_nocache", "sum"), latency=("latency", "sum"), n_calls=("kind", "size")).reset_index()
        cu = cu.groupby(["qid", "strategy"]).mean(numeric_only=True).drop(columns="run").reset_index()
        unit = answers[["qid", "strategy", "run"]].merge(cu, on=["qid", "strategy"])
        missing = len(answers) - len(unit)
        if missing:
            print(f"WARNING: {missing} answered units have no cost in {cdir} and are left out")
    unit = unit.merge(answers[["qid", "strategy", "run", "question_type"]], on=["qid", "strategy", "run"])
    unit = unit.merge(load_labels(out, answers, args.fake_labels, cfg["seed"]), on=["qid", "strategy", "run"])

    # ---- main table (Table 3) ----
    rows = []
    for s, g in unit.groupby("strategy"):
        per_run_acc = g.groupby("run").correct.mean()
        k = g.correct.sum()
        rows.append({
            "strategy": s, "n_units": len(g),
            "accuracy_%": 100 * g.correct.mean(), "acc_sd_runs_%": 100 * per_run_acc.std(ddof=0),
            "cost_cache_per_q_$": g.cost_cache.mean(), "cost_nocache_per_q_$": g.cost_nocache.mean(),
            "cache_hit_rate_%": 100 * g.hit.sum() / (g.hit.sum() + g.miss.sum()),
            "input_tokens_per_q": (g.hit + g.miss).mean(), "latency_per_q_s": g.latency.mean(),
            "cost_per_correct_cache_$": g.cost_cache.sum() / k if k else np.nan,
            "cost_per_correct_nocache_$": g.cost_nocache.sum() / k if k else np.nan})
    summary = pd.DataFrame(rows)
    summary["rank_cache"] = summary["cost_per_correct_cache_$"].rank().astype("Int64")
    summary["rank_nocache"] = summary["cost_per_correct_nocache_$"].rank().astype("Int64")
    summary.to_csv(res / "summary.csv", index=False)

    per_type = unit.groupby(["strategy", "question_type"]).agg(
        accuracy=("correct", "mean"), cost_cache=("cost_cache", "sum"), correct=("correct", "sum")).reset_index()
    per_type["accuracy_%"] = 100 * per_type.accuracy
    per_type["cost_per_correct_cache_$"] = per_type.cost_cache / per_type.correct.replace(0, np.nan)
    per_type.drop(columns=["accuracy"]).to_csv(res / "per_type.csv", index=False)

    # ---- McNemar on majority-vote correctness per question, Holm-corrected ----
    maj = unit.groupby(["qid", "strategy"]).correct.mean().unstack() >= 0.5
    maj = maj.dropna()
    tests = []
    for a, b in itertools.combinations(maj.columns, 2):
        t = [[int((maj[a] & maj[b]).sum()), int((maj[a] & ~maj[b]).sum())],
             [int((~maj[a] & maj[b]).sum()), int((~maj[a] & ~maj[b]).sum())]]
        tests.append({"a": a, "b": b, "a_only": t[0][1], "b_only": t[1][0],
                      "p": mcnemar(t, exact=True).pvalue})
    mc = pd.DataFrame(tests)
    if len(mc):
        mc["p_holm"] = multipletests(mc.p, method="holm")[1]
    mc.to_csv(res / "mcnemar.csv", index=False)

    # ---- bootstrap CIs for cost per correct (resample questions) ----
    rng = np.random.default_rng(cfg["seed"])
    qids = sorted(set.intersection(*[set(g.qid) for _, g in unit.groupby("strategy")]))
    idx = rng.integers(0, len(qids), (args.bootstrap, len(qids)))
    boot, draws = [], {}
    for s, g in unit.groupby("strategy"):
        agg = g.groupby("qid")[["cost_cache", "cost_nocache", "correct"]].sum().loc[qids]
        k = agg.correct.to_numpy()[idx].sum(1).astype(float)
        k[k == 0] = np.nan
        for col in ("cost_cache", "cost_nocache"):
            d = agg[col].to_numpy()[idx].sum(1) / k
            draws[(s, col)] = d
            lo, hi = np.nanpercentile(d, [2.5, 97.5])
            boot.append({"strategy": s, "billing": col, "cpc_ci_low_$": lo, "cpc_ci_high_$": hi})
    ref = "full_history"
    for (s, col), d in draws.items():
        if s != ref and (ref, col) in draws:
            ratio = d / draws[(ref, col)]
            lo, hi = np.nanpercentile(ratio, [2.5, 97.5])
            boot.append({"strategy": f"{s} / {ref}", "billing": col, "cpc_ci_low_$": lo, "cpc_ci_high_$": hi})
    pd.DataFrame(boot).to_csv(res / "bootstrap.csv", index=False)

    # ---- Pareto-style plot ----
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.5), sharey=True)
    for ax, col, title in [(axes[0], "cost_nocache_per_q_$", "Without caching"),
                           (axes[1], "cost_cache_per_q_$", "With real cache billing")]:
        ax.scatter(summary[col], summary["accuracy_%"])
        for _, r in summary.iterrows():
            ax.annotate(r.strategy, (r[col], r["accuracy_%"]), textcoords="offset points", xytext=(5, 5))
        ax.set_title(title)
        ax.set_xlabel("Cost per question (US$)")
        ax.grid(alpha=.3)
    axes[0].set_ylabel("Accuracy (%)")
    fig.suptitle("Accuracy vs cost" + tag)
    fig.tight_layout()
    fig.savefig(res / "pareto.png", dpi=200)

    # ---- markdown report ----
    t3 = summary[["strategy", "accuracy_%", "cost_cache_per_q_$", "cost_nocache_per_q_$",
                  "cache_hit_rate_%", "cost_per_correct_cache_$", "cost_per_correct_nocache_$",
                  "rank_cache", "rank_nocache"]]
    md = [f"# Results{tag}", "", f"Mode(s): {', '.join(sorted(answers['mode'].unique()))}; "
          f"units: {len(unit)}; prices/M: {p}", "", "## Table 3", "", t3.round(4).to_markdown(index=False),
          "", "## McNemar (majority vote over runs, Holm-corrected)", "", mc.round(4).to_markdown(index=False),
          "", f"Wasted cost from failed/incomplete attempts: ${wasted.assign(c=(wasted.hit*p['hit']+wasted.miss*p['miss']+wasted.out*p['output'])/1e6).c.sum():.4f}",
          f"Total operating cost (with caching): ${unit.cost_cache.sum():.4f}"]
    (res / "results.md").write_text("\n".join(md), encoding="utf-8")
    print("\n".join(md))
    print(f"\nAll outputs in {res}")


if __name__ == "__main__":
    main()
