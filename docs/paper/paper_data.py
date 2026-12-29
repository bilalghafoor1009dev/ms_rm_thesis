"""Collect every number the paper cites from the SIMULATED reports, and draw the figures.

usage: python paper_data.py <rep_dir> <turnlevel_dir> <audit_dir> <calls_csv> <out_dir>
"""
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.patches import FancyBboxPatch  # noqa: E402

rep, tl, aud, calls_csv, out = (Path(a) for a in sys.argv[1:6])
sens = Path(sys.argv[6]) if len(sys.argv) > 6 else None   # optional: reports/offline7/sensitivity
variants = Path(sys.argv[7]) if len(sys.argv) > 7 else None   # optional: reports/offline7/variants
providers = Path(sys.argv[8]) if len(sys.argv) > 8 else None  # optional: reports/offline7/providers
evid = Path(sys.argv[9]) if len(sys.argv) > 9 else None       # optional: reports/offline7/evidence
accp = Path(sys.argv[10]) if len(sys.argv) > 10 else None     # optional: reports/offline7/accuracy_pilot_free
nvv = Path(sys.argv[11]) if len(sys.argv) > 11 else None      # optional: reports/offline7/nvidia_validation
fig_dir = out / "fig"
fig_dir.mkdir(parents=True, exist_ok=True)

NAME = {"full_history": "Full history", "rolling_window": "Sliding window",
        "periodic_summary": "Periodic summarisation", "running_summary": "Incremental summarisation",
        "bm25": "BM25 retrieval", "dense": "Dense retrieval", "hybrid": "Hybrid retrieval"}
SHORT = {**NAME, "periodic_summary": "Periodic summary", "running_summary": "Incremental summary"}

BLUE, ORANGE, LIGHT, GREY, INK, MUTED, GRID = "#2A78D6", "#E8693A", "#B8D4F5", "#B9B7B1", "#1F1F1F", "#5A5A5A", "#E4E4E4"
plt.rcParams.update({"font.family": "Helvetica", "font.size": 10, "axes.edgecolor": GRID, "axes.labelcolor": MUTED,
                     "xtick.color": MUTED, "ytick.color": MUTED, "axes.spines.top": False,
                     "axes.spines.right": False, "axes.spines.left": False, "savefig.dpi": 220,
                     "savefig.bbox": "tight", "savefig.facecolor": "white"})

N = {}
# prices come from the run itself, never from constants here
P = json.loads((rep / "run_meta.json").read_text(encoding="utf-8"))["prices_per_million"]
R_OUT = P["output"] / P["miss"]
N["prices"] = P
ss = pd.read_csv(rep / "scenario_summary_SIMULATED.csv")
base = ss[ss.scenario == "baseline"].set_index("strategy")
order = list(base.sort_values("cost_cache_per_q_$").index)
N["order"] = order
N["n_questions"] = int(base.n_questions.iloc[0])
N["scen"] = {}
for sc, g in ss.groupby("scenario"):
    g = g.set_index("strategy")
    N["scen"][sc] = {s: {"input": float(g.loc[s, "input_tokens_per_q"]), "hit_rate": float(g.loc[s, "cache_hit_rate_%"]),
                         "cost": float(g.loc[s, "cost_cache_per_q_$"]), "lo": float(g.loc[s, "cost_cache_ci95_low_$"]),
                         "hi": float(g.loc[s, "cost_cache_ci95_high_$"]),
                         "nocache": float(g.loc[s, "cost_nocache_per_q_$"]), "rank": int(g.loc[s, "rank_cache"]),
                         "out": float(g.loc[s, "output_tokens_per_q"])} for s in g.index}

# per question type, baseline
ut = pd.read_csv(rep / "unit_tokens_SIMULATED.csv")
ub = ut[ut.scenario == "baseline"].copy()
ub["cost"] = (ub.hit * P["hit"] + ub.miss * P["miss"] + ub.out * P["output"]) / 1e6
pt = ub.groupby(["question_type", "strategy"]).cost.mean().unstack()
N["per_type"] = {qt: {s: float(pt.loc[qt, s]) for s in pt.columns} for qt in pt.index}
N["per_type_cheapest"] = {qt: pt.loc[qt].idxmin() for qt in pt.index}
_overall = ub.groupby("strategy").cost.mean()
for _s in _overall.index:   # per-type costs must average back to the headline costs (Table 5)
    assert abs(_overall[_s] - base.loc[_s, "cost_cache_per_q_$"]) < 1e-6, f"per-type cost of {_s} disagrees with Table 5"

# presets
cp = pd.read_csv(rep / "cost_presets_SIMULATED.csv")
cpb = cp[cp.scenario == "baseline"]
N["presets"] = {}
for pr, g in cpb.groupby("preset"):
    g = g.set_index("strategy")
    N["presets"][pr] = {"hit": float(g.price_hit.iloc[0]), "miss": float(g.price_miss.iloc[0]),
                        "output": float(g.price_output.iloc[0]), "r_hit": float(g.r_hit.iloc[0]),
                        "cost": {s: float(g.loc[s, "cost_cache_per_q_$"]) for s in g.index},
                        "rank": {s: int(g.loc[s, "rank_cache"]) for s in g.index},
                        "cheapest": g["cost_cache_per_q_$"].idxmin()}
cpc = cp[cp.scenario == "conservative"]
N["presets_conservative"] = {pr: {"cheapest": g.set_index("strategy")["cost_cache_per_q_$"].idxmin(),
                                  "fh_rank": int(g.set_index("strategy").loc["full_history", "rank_cache"])}
                             for pr, g in cpc.groupby("preset")}

# break-even
be = pd.read_csv(rep / "breakeven_SIMULATED.csv")
r = be[(be.scenario == "baseline") & (be.kind == "r_hit_star") & (np.isclose(be.r_out, R_OUT))]
assert len(r), f"breakeven_SIMULATED.csv has no r_out = {R_OUT} (add it to the grid in price_scenarios.yaml)"
N["r_hit_star"] = {a: float(v) for a, v in zip(r.alt, r.value)}
r = be[(be.scenario == "conservative") & (be.kind == "r_hit_star") & (np.isclose(be.r_out, R_OUT))]
N["r_hit_star_conservative"] = {a: float(v) for a, v in zip(r.alt, r.value)}
r = be[(be.scenario == "baseline") & (be.kind == "p_fail_star") & (be.preset == "config_yaml")]
N["p_fail_star"] = {a: float(v) for a, v in zip(r.alt, r.value)}
r = be[(be.scenario == "baseline") & (be.kind == "ref_hit_rate_star") & (be.preset == "config_yaml")]
N["ref_hit_rate_star"] = float(r.value.iloc[0]) if len(r) else None

# turn level
ts = pd.read_csv(tl / "turnlevel_summary_SIMULATED.csv")
N["turn"] = {}
for sc, g in ts.groupby("scenario"):
    g = g.set_index("strategy")
    N["turn"][sc] = {s: {"cost": float(g.loc[s, "cost_cache_per_q_$"]), "rank": int(g.loc[s, "rank_cache"]),
                         "hit_rate": float(g.loc[s, "cache_hit_rate_%"]),
                         "calls": None if pd.isna(g.loc[s, "calls_per_q"]) else float(g.loc[s, "calls_per_q"])}
                     for s in g.index}
N["turn_n_questions"] = int(ts.n_questions.max())

# calls: summary calls and sessions per question
calls = pd.read_csv(calls_csv, usecols=["qid", "strategy", "kind", "prompt_tokens"])
k = calls.groupby(["strategy", "kind"]).size().unstack(fill_value=0) / calls.qid.nunique()
ans = calls[calls.kind == "answer"].groupby("strategy").prompt_tokens.agg(["mean", "min", "max"])
fh_mean = ans.loc["full_history", "mean"]
N["answer_ctx"] = {s: {"mean": int(round(r["mean"])), "min": int(r["min"]), "max": int(r["max"]),
                       "share": float(100 * r["mean"] / fh_mean)} for s, r in ans.iterrows()}
N["calls_per_q"] = {s: {kk: float(k.loc[s, kk]) for kk in k.columns} for s in k.index}

N["audit"] = json.loads((aud / "audit_summary.json").read_text())

# paired bootstrap comparisons and the same-day chronology check (scripts/paired_tests.py)
pdir = rep.parent / "paired"
if pdir.exists():
    pm = json.loads((pdir / "run_meta.json").read_text(encoding="utf-8"))
    assert pm["prices_per_million"] == P and pm["n_questions"] == N["n_questions"], "paired run does not match"
    pmain = pd.read_csv(pdir / "pairs_main_SIMULATED.csv")
    psens = pd.read_csv(pdir / "pairs_sensitivity_SIMULATED.csv")
    chx = pd.read_csv(pdir / "chronology_exclusion_SIMULATED.csv")
    N["paired"] = {
        "n_pairs": {sc: int(len(g)) for sc, g in pmain.groupby("scenario")},
        "n_ties": {sc: int(g.tie.sum()) for sc, g in pmain.groupby("scenario")},
        "sens_ties": {run: {s: sorted(gg[gg.tie].other) for s, gg in g.groupby("strategy")}
                      for run, g in psens.groupby("run")},
        "fh_vs_next": {sc: {"other": str(g.iloc[0].dearer), "diff": float(g.iloc[0]["mean_diff_$"]),
                            "lo": float(g.iloc[0]["ci95_low_$"]), "hi": float(g.iloc[0]["ci95_high_$"])}
                       for sc, g in pmain[pmain.cheaper == "full_history"].groupby("scenario")},
    }
    N["chrono_excl"] = {
        "n_kept": int(pm["n_questions_after_exclusion"]), "n_excluded": len(pm["same_day_late_questions"]),
        "ranks_unchanged": bool((chx.rank_all == chx.rank_excluded).all()),
        "baseline": {s: {"cost_all": float(r.cost_all_), "cost_excl": float(r.cost_excluded_), "rank": int(r.rank_excluded)}
                     for s, r in chx[chx.scenario == "baseline"].rename(columns=lambda c: c.replace("$", "")).set_index("strategy").iterrows()},
    }
# prefix-unit interval tests (config/sim_scenarios_interval.yaml)
idir = rep.parent / "interval"
if (idir / "scenario_summary_SIMULATED.csv").exists():
    im = json.loads((idir / "run_meta.json").read_text(encoding="utf-8"))
    assert im["prices_per_million"] == P and im["n_questions"] == N["n_questions"], "interval run does not match"
    iv = pd.read_csv(idir / "scenario_summary_SIMULATED.csv")
    N["interval"] = {sc: {s: {"cost": float(r["cost_cache_per_q_$"]), "hit_rate": float(r["cache_hit_rate_%"]),
                              "rank": int(r["rank_cache"])} for s, r in g.set_index("strategy").iterrows()}
                     for sc, g in iv.groupby("scenario") if sc != "legacy_original_simclient"}
inv = pd.read_csv(rep / "invariants_SIMULATED.csv")
N["invariants"] = {"n": int(len(inv)), "passed": int(inv.passed.sum()),
                   "isolation": bool(inv[inv.check.str.contains("nonce isolation")].passed.all())}
# sensitivity runs (summary length, window size): baseline scenario, same prices as the main run
N["sens"] = {}
if sens and sens.exists():
    for d in sorted(p for p in sens.iterdir() if (p / "scenario_summary_SIMULATED.csv").exists()):
        meta = json.loads((d / "run_meta.json").read_text(encoding="utf-8"))
        assert meta["prices_per_million"] == P, f"{d.name} was priced differently from the main run"
        assert meta["n_questions"] == N["n_questions"], f"{d.name} does not cover the full sample"
        g = pd.read_csv(d / "scenario_summary_SIMULATED.csv")
        N["sens"][d.name] = {sc: {s: {"cost": float(r["cost_cache_per_q_$"]), "hit_rate": float(r["cache_hit_rate_%"]),
                                      "input": float(r["input_tokens_per_q"])}
                                  for s, r in gg.set_index("strategy").iterrows()}
                             for sc, gg in g.groupby("scenario") if sc in ("baseline", "conservative")}
# cache-friendly layout variants (same sample, same prices)
N["variants"] = {}
if variants and variants.exists():
    vm = json.loads((variants / "main" / "run_meta.json").read_text(encoding="utf-8"))
    assert vm["prices_per_million"] == P and vm["n_questions"] == N["n_questions"], "variant run does not match"
    v = pd.read_csv(variants / "main" / "scenario_summary_SIMULATED.csv")
    N["variants"]["session"] = {sc: {s: {"cost": float(r["cost_cache_per_q_$"]), "hit_rate": float(r["cache_hit_rate_%"]),
                                         "input": float(r["input_tokens_per_q"]),
                                         "lo": float(r["cost_cache_ci95_low_$"]), "hi": float(r["cost_cache_ci95_high_$"])}
                                     for s, r in g.set_index("strategy").iterrows()}
                                for sc, g in v.groupby("scenario") if sc in ("baseline", "conservative")}
    vt = pd.read_csv(variants / "turnlevel_main" / "turnlevel_summary_SIMULATED.csv")
    assert int(vt.n_questions.max()) == N["n_questions"]
    N["variants"]["turn"] = {sc: {s: {"cost": float(r["cost_cache_per_q_$"]), "hit_rate": float(r["cache_hit_rate_%"])}
                                  for s, r in g.set_index("strategy").iterrows()} for sc, g in vt.groupby("scenario")}
# provider billing models (write premium, cache lifetime)
N["providers"] = {}
if providers and providers.exists():
    pm = json.loads((providers / "run_meta.json").read_text(encoding="utf-8"))
    pc = pd.read_csv(providers / "provider_costs_SIMULATED.csv")
    pb = pd.read_csv(providers / "provider_breakeven_SIMULATED.csv")
    for name, spec in pm["providers"].items():
        g = pc[pc.provider == name]
        N["providers"][name] = {**spec, "cost": {pat: {s: {"on": float(r["cost_cache_on_$"]), "off": float(r["cost_cache_off_$"]),
                                                          "best": float(r["cost_best_$"]), "rank": int(r["rank"]),
                                                          "hit_rate": float(r["hit_rate_%"])}
                                                      for s, r in gg.set_index("strategy").iterrows()}
                                                for pat, gg in g.groupby("pattern")},
                                "r_hit_star": {pat: {a: (None if pd.isna(x) else float(x)) for a, x in zip(gg.alt, gg.r_hit_star)}
                                               for pat, gg in pb[pb.provider == name].groupby("pattern")}}
# evidence check: is the answer still in the prompt at question time (free, no model)
N["evidence"] = {}
if evid and evid.exists():
    em = json.loads((evid / "run_meta.json").read_text(encoding="utf-8"))
    es = pd.read_csv(evid / "evidence_summary_SIMULATED.csv").set_index("strategy")
    et = pd.read_csv(evid / "evidence_by_type_SIMULATED.csv").set_index("question_type")
    N["evidence"] = {"n_questions": int(em["n_questions"]), "excluded": int(em["excluded_abstention"]),
                     "all": {s: float(r.all_turns_found_pct) for s, r in es.iterrows()},
                     "any": {s: float(r.any_turn_found_pct) for s, r in es.iterrows()},
                     "by_type": {qt: {s: float(v) for s, v in r.items()} for qt, r in et.iterrows()}}
# free accuracy pilot: measured accuracy (free Gemini models) x simulated cost on the same questions
N["acc_pilot"] = {}
if accp and accp.exists():
    am = json.loads((accp / "run_meta.json").read_text(encoding="utf-8"))
    at = pd.read_csv(accp / "accuracy_cost_per_correct.csv").set_index("strategy")
    aj = pd.read_csv(accp / "judged_answers.csv")
    nonabs = aj[~aj.abstention]
    # simulated cost of the same ten conversations, from the pilot run with the current settings
    _pp = pd.read_csv(rep.parent / "pilot" / "scenario_summary_SIMULATED.csv")
    _pp = _pp[_pp.scenario == "baseline"].set_index("strategy")["cost_cache_per_q_$"]
    _pc = {s: float(_pp[s]) for s in at.index}
    N["acc_pilot"] = {"meta": am,
                      "correct": {s: int(r.correct) for s, r in at.iterrows()},
                      "n": {s: int(r.n) for s, r in at.iterrows()},
                      "cost": _pc,
                      "cpc": {s: _pc[s] * int(r.n) / int(r.correct) for s, r in at.iterrows()},
                      "correct_nonabs": {s: int(g.correct.sum()) for s, g in nonabs.groupby("strategy")},
                      "n_nonabs": int(nonabs.qid.nunique()),
                      "temporal_correct": int(aj[aj.question_type == "temporal-reasoning"].correct.sum())}


# cache lifetimes on the real session gaps, chat layout, coarse units, retrieval depth, rewrite interval
def scen_table(folder, layout="single"):
    m = json.loads((folder / "run_meta.json").read_text(encoding="utf-8"))
    assert m["prices_per_million"] == P and m["n_questions"] == N["n_questions"] and m["layout"] == layout, folder
    d = pd.read_csv(folder / "scenario_summary_SIMULATED.csv")
    i = pd.read_csv(folder / "invariants_SIMULATED.csv")
    assert i.passed.all(), f"{folder}: invariant violated"
    return {sc: {s: {"cost": float(r["cost_cache_per_q_$"]), "hit_rate": float(r["cache_hit_rate_%"]),
                     "input": float(r["input_tokens_per_q"]), "rank": int(r["rank_cache"])}
                 for s, r in g.set_index("strategy").iterrows()}
            for sc, g in d.groupby("scenario") if sc != "legacy_original_simclient"}


root_ = rep.parent
N["gaps"] = json.loads((root_ / "lifetime" / "session_gaps.json").read_text())
N["life"] = {}
for k in ("session", "turnlevel"):
    d = pd.read_csv(root_ / "lifetime" / f"{k}_lifetimes_SIMULATED.csv")
    N["life"][k] = {l: {s: {"cost": float(r["cost_cache_per_q_$"]), "rank": int(r["rank_cache"]), "hit_rate": float(r["cache_hit_rate_%"])}
                        for s, r in g.set_index("strategy").iterrows()} for l, g in d.groupby("lifetime")}
_fd = pd.read_csv(root_ / "lifetime" / "fh_vs_dense_by_lifetime_SIMULATED.csv").set_index("lifetime")
N["fh_dense"] = {k: {"diff": float(r["mean_diff_$"]), "lo": float(r["ci95_low_$"]), "hi": float(r["ci95_high_$"]),
                     "share": float(r["fh_cheaper_share_%"])} for k, r in _fd.iterrows()}
_pl = pd.read_csv(root_ / "lifetime" / "provider_lifetimes_SIMULATED.csv")
_pl["life"] = _pl.lifetime_h.map(lambda v: "never" if pd.isna(v) else f"{v:g}")
N["prov_life"] = {dn: {pv: {l: {s: {"best": float(r["cost_best_$"]), "on": float(r["cost_cache_on_$"]), "off": float(r["cost_cache_off_$"]), "rank": int(r["rank"])}
                                for s, r in g3.set_index("strategy").iterrows()} for l, g3 in g2.groupby("life")}
                       for pv, g2 in g1.groupby("provider")} for dn, g1 in _pl.groupby("design")}
_ac = pd.read_csv(root_ / "lifetime" / "alternatives_crossings_SIMULATED.csv").set_index("alternative")
N["cross"] = {a: {"mean": None if pd.isna(r.fh_lower_mean_from_days) else int(r.fh_lower_mean_from_days),
                  "clear": None if pd.isna(r.fh_clearly_lower_from_days) else int(r.fh_clearly_lower_from_days)} for a, r in _ac.iterrows()}
_ol = pd.read_csv(root_ / "lifetime" / "other_settings_lifetimes_SIMULATED.csv")
N["other_life"] = {d: {s: dict(zip(g2.lifetime, g2["cost_$"])) for s, g2 in g.groupby("strategy")} for d, g in _ol.groupby("design")}
N["answerable"] = {int(r.days): {"lo": float(r["ci95_low_$"]), "hi": float(r["ci95_high_$"]), "fh": float(r["fh_$"]), "dense": float(r["dense_$"])}
                   for _, r in pd.read_csv(root_ / "lifetime" / "answerable_by_lifetime_SIMULATED.csv").iterrows()}
# the same lifetimes with coarser cache units (scripts/lifetime_units.py)
_ul = pd.read_csv(root_ / "lifetime" / "units_lifetimes_SIMULATED.csv")
_uc = pd.read_csv(root_ / "lifetime" / "units_crossings_SIMULATED.csv").set_index("unit_tokens")
_ud = pd.read_csv(root_ / "lifetime" / "units_fh_vs_dense_SIMULATED.csv")
N["units"] = {str(u): {
    "mean": None if pd.isna(_uc.loc[u, "fh_lower_mean_from_days"]) else int(_uc.loc[u, "fh_lower_mean_from_days"]),
    "clear": None if pd.isna(_uc.loc[u, "fh_clearly_lower_from_days"]) else int(_uc.loc[u, "fh_clearly_lower_from_days"]),
    "never": {k: float(r[c]) for r in [_ud[(_ud.unit_tokens == u) & np.isinf(_ud.days)].iloc[0]]
              for k, c in (("diff", "mean_diff_$"), ("lo", "ci95_low_$"), ("hi", "ci95_high_$"), ("dense_cheaper", "dense_cheaper_n"))},
    **{d: {l: {r.strategy: {"cost": float(r["cost_$"]), "rank": int(r["rank"])} for _, r in g2.iterrows()}
           for l, g2 in g[g.design == d].groupby("lifetime")} for d in ("session", "turn")}} for u, g in _ul.groupby("unit_tokens")}
N["evidence_w4000"] = float(pd.read_csv(root_ / "evidence_window_4000" / "evidence_summary_SIMULATED.csv")["all_turns_found_pct"].iloc[0])
N["chat2112"] = scen_table(root_ / "chat_layout_block2112", "chat")["block_2112"]
N["chat"] = scen_table(root_ / "chat_layout", "chat")
N["b2112"] = scen_table(root_ / "block2112")
N["topk"] = {}
for k in (5, 20, 50):
    c = scen_table(root_ / "sensitivity" / f"topk_{k}")["baseline"]
    e = pd.read_csv(root_ / f"evidence_topk_{k}" / "evidence_summary_SIMULATED.csv").set_index("strategy")
    u_ = pd.read_csv(root_ / "sensitivity" / f"topk_{k}" / "unit_tokens_SIMULATED.csv")
    u_ = u_[u_.scenario == "baseline"].groupby("strategy")[["hit", "miss", "out", "matched"]].mean()
    f_ = ut[ut.scenario == "baseline"].groupby("strategy")[["hit", "miss", "out", "matched"]].mean().loc["full_history"]
    N["topk"][str(k)] = {s: {**c[s], "all": float(e.loc[s, "all_turns_found_pct"]),
                             "r_star": float(((u_.loc[s, "miss"] - f_.miss) + (u_.loc[s, "out"] - f_.out) * R_OUT) / (f_.hit - u_.loc[s, "hit"])),
                             "p_star": float((c[s]["cost"] - N["scen"]["baseline"]["full_history"]["cost"]) * 1e6
                                             / ((f_.matched - u_.loc[s, "matched"]) * (P["miss"] - P["hit"])))}
                         for s in ("bm25", "dense", "hybrid")}
N["rewrite"] = {str(k): {sc: v["periodic_summary"]["cost"] for sc, v in scen_table(root_ / "sensitivity" / f"rewrite_{k}").items()} for k in (3, 10)}

# real cache hits on NVIDIA's free endpoint vs the simulator, same units (free, measured)
N["nv"] = {}
if nvv and nvv.exists():
    nm = json.loads((nvv / "run_meta.json").read_text(encoding="utf-8"))
    ns = pd.read_csv(nvv / "real_vs_sim_summary.csv").set_index("strategy")
    N["nv"] = {"meta": nm, "s": {k: {c: (None if pd.isna(v) else float(v)) for c, v in r.items()}
                                 for k, r in ns.iterrows()}}
    if (nvv / "accuracy.csv").exists():
        na = pd.read_csv(nvv / "accuracy.csv").set_index("strategy")
        N["nv"]["acc"] = {k: {"correct": int(r.correct), "n": int(r.n), "correct_abs": int(r.correct_abs)} for k, r in na.iterrows()}
        N["nv"]["acc_common"] = {k: int(r.correct_common) for k, r in na.iterrows()}
    # dense retrieval minus full history, per question, with the measured hit shares
    nu = pd.read_csv(nvv / "real_vs_sim_by_unit.csv").pivot(index="qid", columns="strategy", values="cost_measured_share")
    nd = (nu["full_history"] - nu["dense"]).to_numpy()
    nb = nd[np.random.default_rng(0).integers(0, len(nd), (10000, len(nd)))].mean(axis=1)
    N["nv"]["fh_minus_dense"] = {"mean": float(nd.mean()), "lo": float(np.percentile(nb, 2.5)), "hi": float(np.percentile(nb, 97.5)),
                                 "n_dense_cheaper": int((nd > 0).sum()), "n": int(len(nd))}
    if (nvv / "expiry.csv").exists():
        N["nv"]["ex"] = pd.read_csv(nvv / "expiry.csv").to_dict("records")
(out / "numbers.json").write_text(json.dumps(N, indent=1, default=str))

# ---------------------------------------------------------------- figures
B = N["scen"]["baseline"]
C = N["scen"]["conservative"]
labels = [SHORT[s] for s in order]
y = np.arange(len(order))[::-1]


def style(ax):
    ax.grid(axis="x", color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    ax.tick_params(axis="y", length=0)


# Fig 3: tokens vs cost
fig, (a1, a2) = plt.subplots(1, 2, figsize=(7.2, 3.6), gridspec_kw={"width_ratios": [1.45, 1], "wspace": 0.06})
for i, s in zip(y, order):
    inp, hr = B[s]["input"] / 1e6, B[s]["hit_rate"] / 100
    a1.barh(i, inp * (1 - hr), color=ORANGE, height=0.6, edgecolor="white", lw=1)
    a1.barh(i, inp * hr, left=inp * (1 - hr), color=LIGHT, height=0.6, edgecolor="white", lw=1)
    a1.text(inp + 0.04, i, f"{inp:.2f}M", va="center", fontsize=9, color=INK)
    a2.barh(i, B[s]["cost"], color=BLUE if s == "full_history" else GREY, height=0.6)
    a2.text(B[s]["cost"] + 0.001, i, f"${B[s]['cost']:.3f}", va="center", fontsize=9, color=INK)
a1.set_yticks(y, labels)
a2.set_yticks(y, [""] * len(y))
a1.set_xlabel("Input tokens sent per conversation (millions)")
a2.set_xlabel("Simulated cost per conversation (US$)")
a1.set_xlim(0, max(B[s]["input"] for s in order) / 1e6 * 1.22)
a2.set_xlim(0, max(B[s]["cost"] for s in order) * 1.3)
for a in (a1, a2):
    style(a)
a1.legend(handles=[plt.Rectangle((0, 0), 1, 1, color=ORANGE), plt.Rectangle((0, 0), 1, 1, color=LIGHT)],
          labels=["Uncached (full price)", "Cached (1/50 of the price)"], loc="lower right", frameon=False, fontsize=9)
fig.savefig(fig_dir / "fig3_tokens_vs_cost.png")
plt.close(fig)

# Fig 4: baseline vs conservative (dumbbell)
fig, ax = plt.subplots(figsize=(6.6, 3.4))
for i, s in zip(y, order):
    b, c = B[s]["cost"], C[s]["cost"]
    ax.plot([b, c], [i, i], color=GREY, lw=2, zorder=1)
    ax.scatter(b, i, s=46, color=BLUE, zorder=3, edgecolor="white", lw=1.5)
    ax.scatter(c, i, s=70, color=ORANGE, zorder=2, edgecolor="white", lw=1.5, marker="D")
ax.set_yticks(y, labels)
ax.set_xlabel("Simulated cost per conversation (US$)")
ax.set_xlim(0, max(C[s]["cost"] for s in order) * 1.12)
style(ax)
ax.legend(handles=[plt.Line2D([], [], marker="o", ls="", color=BLUE, ms=8),
                   plt.Line2D([], [], marker="D", ls="", color=ORANGE, ms=7)],
          labels=["Baseline cache (assumed)", "Conservative cache"], loc="lower center", bbox_to_anchor=(0.45, 1.0), ncol=2, frameon=False, fontsize=9)
fh = order.index("full_history")
ax.annotate("full history moves from\ncheapest to " + {7: "most expensive", 6: "second most expensive"}.get(C["full_history"]["rank"], f"rank {C['full_history']['rank']} of 7"), xy=(C["full_history"]["cost"], y[fh]),
            xytext=(C["full_history"]["cost"] * 0.50, y[fh] - 1.6), fontsize=8.5, color=MUTED,
            arrowprops=dict(arrowstyle="->", color=MUTED, lw=0.8))
fig.savefig(fig_dir / "fig4_scenarios.png")
plt.close(fig)

# Fig 5: cost vs hit/miss price ratio (miss and output prices fixed at config values)
u = ut[ut.scenario == "baseline"].groupby("strategy")[["hit", "miss", "out"]].mean()
rr = np.linspace(0, 0.22, 441)   # up to V4-Flash launch ratio 0.2
ends = []
fig, ax = plt.subplots(figsize=(6.6, 3.6))
for s in order:
    h, m, o = u.loc[s]
    cst = (h * rr * P["miss"] + m * P["miss"] + o * P["output"]) / 1e6
    _at = (h * P["hit"] + m * P["miss"] + o * P["output"]) / 1e6   # the curve at the configured ratio
    assert abs(_at - N["scen"]["baseline"][s]["cost"]) < 1e-6, f"Figure 5 curve of {s} disagrees with Table 5"
    ax.plot(rr * 100, cst, color=BLUE if s == "full_history" else GREY, lw=2.2 if s == "full_history" else 1.3,
            zorder=3 if s == "full_history" else 2)
    ends.append([cst[-1], s])
ends.sort()
gap = max(e[0] for e in ends) * 0.055
lab = [[v, s] for v, s in ends]
for i in range(1, len(lab)):                       # spread labels upward so they never overlap
    lab[i][0] = max(lab[i][0], lab[i - 1][0] + gap)
shift = (sum(v for v, _ in lab) - sum(v for v, _ in ends)) / len(lab)   # re-centre on the line ends
for i in range(len(lab)):
    lab[i][0] -= shift
for i in range(1, len(lab)):
    lab[i][0] = max(lab[i][0], lab[i - 1][0] + gap)
for (v, s), (y0, _) in zip(lab, ends):             # leader line from each line's end to its label
    col = INK if s == "full_history" else MUTED
    ax.plot([22.0, 22.4, 22.9], [y0, y0, v], color=col, lw=0.7, clip_on=False)
    ax.plot([22.0], [y0], marker="o", ms=3, color=BLUE if s == "full_history" else GREY, clip_on=False, zorder=4)
    ax.text(23.1, v, SHORT[s], va="center", fontsize=8.5, color=col, clip_on=False)
ax.axvline(2, color=MUTED, lw=0.8, ls="--")
ax.text(2.2, ax.get_ylim()[1] * 0.97, "configured\nprice (2%)", fontsize=8, color=MUTED, va="top", zorder=6,
        bbox={"facecolor": "white", "edgecolor": "none", "pad": 0.8})
rd = N["r_hit_star"].get("dense")
if rd and 0 < rd < 0.15:
    ax.axvline(rd * 100, color=ORANGE, lw=0.8, ls=":")
    ax.text(rd * 100 + 0.2, ax.get_ylim()[1] * 0.75, f"dense retrieval\ncheaper above {rd*100:.1f}%", fontsize=8,
            color=MUTED, va="top")
ax.set_xlim(0, 22)
ax.set_ylim(0, None)
for key, lab in [("v4_pro_peak_official_nov2026", "V4-Pro"), ("v4_flash_launch_official_apr2026", "V4-Flash\nat launch")]:
    if key in N["presets"]:
        rx = N["presets"][key]["r_hit"] * 100
        ax.plot([rx], [0], marker="^", color=INK, ms=7, clip_on=False, zorder=5)
        ax.text(rx, ax.get_ylim()[1] * 0.04, lab, ha="center", va="bottom", fontsize=7.5, color=MUTED)
ax.set_xlabel("Price of a cached token as a share of an uncached token (%)")
ax.set_ylabel("Simulated cost per conversation (US$)")
ax.grid(axis="y", color=GRID, lw=0.8)
ax.spines["left"].set_visible(False)
fig.savefig(fig_dir / "fig5_price_ratio.png")
plt.close(fig)

# Fig 6: cost against cache lifetime, both call patterns
LT = [("ttl_5m", "5 min"), ("ttl_1h", "1 h"), ("ttl_6h", "6 h"), ("ttl_12h", "12 h"), ("ttl_24h", "1 d"), ("ttl_48h", "2 d"),
      ("ttl_72h", "3 d"), ("ttl_168h", "7 d"), ("ttl_336h", "14 d"), ("never", "never")]
COL = {"full_history": BLUE, "dense": "#1F1F1F", "periodic_summary": ORANGE}
fig, axs = plt.subplots(1, 2, figsize=(7.6, 3.7), sharey=True, gridspec_kw={"wspace": 0.62})
for ax, (k, title) in zip(axs, [("session", "One call per session"), ("turnlevel", "One call per user turn")]):
    ends = []
    for s in order:
        v = [N["life"][k][l][s]["cost"] for l, _ in LT]
        hl = s in COL
        ax.plot(range(len(LT)), v, color=COL.get(s, GREY), lw=2.2 if s == "full_history" else (1.7 if hl else 1.1), zorder=3 if hl else 2,
                marker="o" if hl else None, ms=3.5)
        ends.append([np.log(v[-1]), s])
    ends.sort()
    lab = [e[0] for e in ends]
    step = 0.17
    for q_ in range(1, len(lab)):
        lab[q_] = max(lab[q_], lab[q_ - 1] + step)
    sh = (sum(lab) - sum(e[0] for e in ends)) / len(lab)
    for v_, (y0, s) in zip(lab, ends):
        ax.plot([len(LT) - 1, len(LT) - 0.55], [np.exp(y0), np.exp(v_ - sh)], color=MUTED, lw=0.6, clip_on=False)
        ax.text(len(LT) - 0.45, np.exp(v_ - sh), SHORT[s].replace(" retrieval", ""), va="center", fontsize=7.8, color=INK if s in COL else MUTED)
    ax.set_yscale("log")
    ax.set_ylim(0.02, 0.6)
    ax.set_yticks([0.02, 0.05, 0.1, 0.2, 0.5], ["0.02", "0.05", "0.10", "0.20", "0.50"])
    ax.minorticks_off()
    ax.set_xticks(range(len(LT)), [t for _, t in LT], rotation=45, ha="right", fontsize=8)
    ax.set_title(title, fontsize=9.5, color=INK, loc="left")
    ax.grid(axis="y", color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    ax.set_xlabel("Cache lifetime", fontsize=9)
axs[0].set_ylabel("Simulated cost per conversation\n(US$, log scale)", fontsize=9)
axs[1].tick_params(axis="y", labelleft=True)
fig.savefig(fig_dir / "fig6_lifetimes.png")
plt.close(fig)

# Fig 2: methodology diagram (four stages left to right, validation checks underneath)
fig, ax = plt.subplots(figsize=(10.0, 5.6))
ax.set_xlim(0, 100)
ax.set_ylim(0, 60)
ax.axis("off")


def box(x, yy, w_, h_, text, hl=False, fs=8.2, dashed=False, bold_first=True):
    ax.add_patch(FancyBboxPatch((x, yy), w_, h_, boxstyle="round,pad=0.25,rounding_size=0.8",
                                fc="#E8F0FB" if hl else "white", ec=BLUE if hl else "#555555",
                                lw=1.5 if hl else 1.0, ls=(0, (4, 2)) if dashed else "-"))
    lines = text.split("\n")
    ax.text(x + w_ / 2, yy + h_ / 2, "\n".join(lines), ha="center", va="center", fontsize=fs, color=INK,
            linespacing=1.35)


def arrow(x1, y1, x2, y2, dashed=False):
    ax.annotate("", xy=(x2, y2), xytext=(x1, y1),
                arrowprops=dict(arrowstyle="-|>", color="#555555", lw=1.0, ls="--" if dashed else "-"))


COLS = [(1, 19, "1  Data"), (25.5, 23.5, "2  Replay"), (57, 20, "3  Cache and cost"), (81, 18.5, "4  Analysis")]
for x, w_, t in COLS:
    ax.text(x + w_ / 2, 58, t, ha="center", va="center", fontsize=9.5, fontweight="bold", color=BLUE)
# 1 Data
x, w_ = COLS[0][:2]
box(x, 47, w_, 7.5, "LongMemEval_S\n500 questions, each with\nabout 48 sessions")
box(x, 35.5, w_, 7.5, "Fixed sample (seed 2026)\n120 questions, 20 per type\n+ 10 pilot questions")
box(x, 24, w_, 7.5, "Sessions sorted by date,\ncutoff = question's day,\nquestion asked last")
arrow(x + w_ / 2, 46.6, x + w_ / 2, 43.4)
arrow(x + w_ / 2, 35.1, x + w_ / 2, 31.9)
# 2 Replay
x, w_ = COLS[1][:2]
LX = 23.0                                   # loop line between Data and Replay
box(x, 36, w_, 18.5, "Memory strategy builds the context\n\nfull history  ·  sliding window (8,000)\nincremental summary\nperiodic summary (every 5 sessions)\nBM25  ·  dense  ·  hybrid retrieval\n(10 past turns)", hl=True, fs=7.9)
box(x, 24, w_, 8, "Same prompt for every strategy\nrun ID + instructions + context\nDeepSeek-V3 tokenizer (proxy)")
box(x, 12, w_, 8, "Simulated model call per session,\nplaceholder reply, then one\nanswer call for the question")
arrow(x + w_ / 2, 35.6, x + w_ / 2, 32.4)
arrow(x + w_ / 2, 23.6, x + w_ / 2, 20.4)
ax.plot([x - 0.4, LX, LX], [16, 16, 45], color="#555555", lw=1.0)
arrow(LX, 45, x - 0.4, 45)
ax.plot([COLS[0][0] + COLS[0][1] + 0.4, LX], [27.75, 27.75], color="#555555", lw=1.0)
ax.text(LX - 1.1, 21.5, "next session", rotation=90, fontsize=7.4, color=MUTED, va="center", ha="center")
# 3 Cache and cost
x, w_ = COLS[2][:2]
RX = 53.0                                   # route from the model call up to the simulator
ax.plot([COLS[1][0] + COLS[1][1] + 0.4, RX, RX], [16, 16, 45], color="#555555", lw=1.0)
arrow(RX, 45, x - 0.4, 45)
box(x, 36, w_, 18.5, "Prefix-cache simulator\nlongest shared prefix,\n64-token units (assumed)\n\n3 scenarios, 8 assumption\ntests, 10 cache lifetimes,\n2 message layouts", hl=True)
box(x, 17, w_, 15, "Cost per call\nhits × p_hit\n+ misses × p_miss\n+ output × p_out\n\nDeepSeek prices,\nre-priced for 4 providers", fs=7.9)
arrow(x + w_ / 2, 35.6, x + w_ / 2, 32.4)
# 4 Analysis
x, w_ = COLS[3][:2]
items = ["Cost ranking of the seven\nstrategies (paired bootstrap)",
         "Break-even points: failed\nlookups, cached price ratio",
         "Call patterns and cache\nlifetimes (benchmark dates)",
         "Sensitivity: summaries,\nwindow, top-k, layouts, units"]
ys = [47.5, 38.5, 29.5, 20.5]
for yy, t in zip(ys, items):
    box(x, yy, w_, 6.5, t, fs=7.7)
AX = 79.0
ax.plot([COLS[2][0] + COLS[2][1] + 0.4, AX], [24.5, 24.5], color="#555555", lw=1.0)
ax.plot([AX, AX], [23.75, 50.75], color="#555555", lw=1.0)
for yy in ys:
    arrow(AX, yy + 3.25, x - 0.4, yy + 3.25)
# validation band
ax.add_patch(FancyBboxPatch((1, 0.6), 98, 8.4, boxstyle="round,pad=0.2,rounding_size=0.8", fc="#F6F6F4", ec="none"))
ax.text(2.2, 7.9, "Validation", fontsize=9, fontweight="bold", color=ORANGE, va="center")
vals = [(1.5, "Input audit\nchronology, leaks, schedules"),
        (26, "Evidence check\nis the answer still in the prompt?"),
        (54.5, "Real endpoint (NVIDIA)\nmeasured cache hits, expiry"),
        (77.5, "Accuracy pilots (Appendix C)\n10 questions, LLM judge")]
for vx, t in vals:
    box(vx, 1.3, 21, 5.2, t, fs=7.5, dashed=True)
arrow(10.5, 23.6, 11, 6.9, dashed=True)
arrow(37.25, 11.6, 36.5, 6.9, dashed=True)
arrow(67, 16.6, 65, 6.9, dashed=True)
arrow(90.25, 20.1, 88, 6.9, dashed=True)
fig.savefig(fig_dir / "fig2_pipeline.png")
plt.close(fig)
print("ok", fig_dir)
