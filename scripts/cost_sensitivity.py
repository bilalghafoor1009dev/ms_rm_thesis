"""Cost sensitivity of SIMULATED token counts under configurable API prices. No API calls.
No accuracy is produced; break-even accuracy RATIOS are thresholds, not measurements.

  python scripts/cost_sensitivity.py --sample pilot
  python scripts/cost_sensitivity.py --sample pilot --hit 0.03 --miss 0.30 --output 0.45   # add custom prices

Reads   reports/offline/<sample>/unit_tokens_SIMULATED.csv   (from simulate_scenarios.py)
Writes  reports/offline/<sample>/cost_presets_SIMULATED.csv     $/question per price preset
        reports/offline/<sample>/cost_grid_SIMULATED.csv        cheapest strategy per (r_hit, r_out)
        reports/offline/<sample>/breakeven_SIMULATED.csv        r_hit*, hit-rate* and p_fail* thresholds
        reports/offline/<sample>/failure_curve_SIMULATED.csv    cost vs best-effort lookup failure rate
        reports/offline/<sample>/cost_sensitivity_SIMULATED.md
"""
import _path  # noqa: F401
import argparse
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from cor.cachesim import SIM_LABEL
from cor.config import load_config
from cor.costs import (breakeven_accuracy_ratio, breakeven_hit_ratio, cost_with_cache,
                       cost_without_cache, normalized_cost, validate_prices)

BANNER = (f"> **{SIM_LABEL}.** Token counts come from the offline cache simulator, not from provider "
          "billing. Prices are input assumptions. No accuracy was measured; break-even accuracy ratios "
          "are thresholds a future measured result would have to beat.")


def fmt_threshold(v, below="never", above="always"):
    """Thresholds live in [0, 1]; outside it one strategy wins at every valid value."""
    if v is None or pd.isna(v):
        return "n/a (no crossing)"
    if v < 0:
        return f"{below} ({v:.3f})"
    if v > 1:
        return f"{above} ({v:.3f})"
    return f"{v:.4f}"


def threshold_table(df, index, columns, order=None, **kw):
    t = df.pivot_table(index=index, columns=columns, values="value", aggfunc="first", dropna=False)
    if order is not None:
        t = t.reindex([o for o in order if o in t.index])
    return t.apply(lambda col: col.map(lambda v: fmt_threshold(v, **kw))).to_markdown()


def per_question(units):
    """Mean tokens per question (runs averaged within question first)."""
    q = units.groupby(["scenario", "role", "strategy", "qid"])[["hit", "miss", "matched", "out"]].mean()
    return q.groupby(["scenario", "role", "strategy"]).mean().reset_index()


def resolve_presets(pcfg, cfg, cli):
    presets = {}
    for name, v in (pcfg.get("presets") or {}).items():
        presets[name] = dict(cfg["prices_per_million"]) if v == "from_config" else dict(v)
    if cli:
        presets["custom_cli"] = cli
    for name, p in presets.items():
        try:
            validate_prices(p)
        except ValueError as e:
            raise SystemExit(f"price preset {name!r}: {e}")
    return presets


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sample", choices=["pilot", "main"], default="pilot")
    ap.add_argument("--config")
    ap.add_argument("--prices", help="default: config/price_scenarios.yaml")
    ap.add_argument("--report-dir")
    ap.add_argument("--hit", type=float)
    ap.add_argument("--miss", type=float)
    ap.add_argument("--output", type=float)
    args = ap.parse_args()

    cfg = load_config(args.config)
    root = Path(cfg["_root"])
    rep = Path(args.report_dir or root / "reports" / "offline" / args.sample)
    pcfg = yaml.safe_load(Path(args.prices or root / "config" / "price_scenarios.yaml").read_text(encoding="utf-8"))
    cli = None
    if any(v is not None for v in (args.hit, args.miss, args.output)):
        if None in (args.hit, args.miss, args.output):
            raise SystemExit("--hit, --miss and --output must be given together")
        cli = {"hit": args.hit, "miss": args.miss, "output": args.output}
    presets = resolve_presets(pcfg, cfg, cli)
    ref = pcfg.get("reference_strategy", "full_history")

    units = pd.read_csv(rep / "unit_tokens_SIMULATED.csv")
    pq = per_question(units)
    scen_order = list(dict.fromkeys(units.scenario))

    # ---- 1. dollar cost per question under each preset ---------------------------------
    rows = []
    for _, r in pq.iterrows():
        for pname, p in presets.items():
            rows.append({"label": SIM_LABEL, "scenario": r.scenario, "role": r.role, "strategy": r.strategy,
                         "preset": pname, "price_hit": p["hit"], "price_miss": p["miss"], "price_output": p["output"],
                         "r_hit": p["hit"] / p["miss"], "r_out": p["output"] / p["miss"],
                         "cost_cache_per_q_$": cost_with_cache(r.hit, r.miss, r.out, p),
                         "cost_nocache_per_q_$": cost_without_cache(r.hit, r.miss, r.out, p)})
    pres = pd.DataFrame(rows)
    pres["rank_cache"] = pres.groupby(["scenario", "preset"])["cost_cache_per_q_$"].rank(method="min").astype(int)
    refc = pres[pres.strategy == ref].set_index(["scenario", "preset"])["cost_cache_per_q_$"]
    pres["min_acc_ratio_for_ref_to_win"] = [
        np.nan if s == ref else breakeven_accuracy_ratio(refc[(sc, pr)], c)
        for s, sc, pr, c in zip(pres.strategy, pres.scenario, pres.preset, pres["cost_cache_per_q_$"])]
    pres.to_csv(rep / "cost_presets_SIMULATED.csv", index=False)

    # ---- 2. ratio grid: which strategy is cheapest per question --------------------------
    grid = []
    for scen, g in pq.groupby("scenario", sort=False):
        for ro in pcfg["grid"]["r_out"]:
            for rh in pcfg["grid"]["r_hit"]:
                c = {r.strategy: normalized_cost(r.hit, r.miss, r.out, rh, ro) for _, r in g.iterrows()}
                best = min(c, key=c.get)
                grid.append({"label": SIM_LABEL, "scenario": scen, "r_out": ro, "r_hit": rh, "cheapest": best,
                             **{f"norm_cost__{k}": v for k, v in c.items()}})
    grid = pd.DataFrame(grid)
    grid.to_csv(rep / "cost_grid_SIMULATED.csv", index=False)

    # ---- 3. break-even thresholds --------------------------------------------------------
    be = []
    for scen, g in pq.groupby("scenario", sort=False):
        g = g.set_index("strategy")
        if ref not in g.index:
            continue
        R = g.loc[ref]
        for alt in [s for s in g.index if s != ref]:
            A = g.loc[alt]
            for ro in pcfg["grid"]["r_out"]:
                rstar = breakeven_hit_ratio(R, A, ro)
                be.append({"label": SIM_LABEL, "scenario": scen, "kind": "r_hit_star", "alt": alt, "r_out": ro,
                           "preset": None, "value": rstar,
                           "meaning": f"{ref} cheaper per question than {alt} iff hit/miss price ratio < value"})
        inp = R.hit + R.miss
        for pname, p in presets.items():
            alts = {a: cost_with_cache(g.loc[a].hit, g.loc[a].miss, g.loc[a].out, p) for a in g.index if a != ref}
            alt_best = min(alts, key=alts.get)
            if p["miss"] > p["hit"]:
                hstar = (inp * p["miss"] + R.out * p["output"] - alts[alt_best] * 1e6) / (inp * (p["miss"] - p["hit"]))
            else:
                hstar = np.nan
            be.append({"label": SIM_LABEL, "scenario": scen, "kind": "ref_hit_rate_star", "alt": alt_best,
                       "r_out": p["output"] / p["miss"], "preset": pname, "value": hstar,
                       "meaning": f"{ref} cheaper than the cheapest alternative iff its cache hit rate > value "
                                  f"(simulated: {R.hit / inp:.4f})"})
    be = pd.DataFrame(be)
    be.to_csv(rep / "breakeven_SIMULATED.csv", index=False)

    # ---- 4. best-effort failure curve (baseline matching) ----------------------------------
    fc = []
    base = pq[pq.scenario == "baseline"].set_index("strategy")
    if len(base):
        for pname, p in presets.items():
            for pf in pcfg.get("p_lookup_fail", [0.0]):
                for s, r in base.iterrows():
                    prompt = r.hit + r.miss
                    hit = (1 - pf) * r.matched
                    fc.append({"label": SIM_LABEL, "preset": pname, "p_lookup_fail": pf, "strategy": s,
                               "hit_rate_%": 100 * hit / prompt,
                               "cost_cache_per_q_$": cost_with_cache(hit, prompt - hit, r.out, p)})
            # p* where ref and its cheapest competitor cross (both costs are linear in p)
            c0 = {s: cost_with_cache(r.matched, r.hit + r.miss - r.matched, r.out, p) for s, r in base.iterrows()}
            slope = {s: r.matched * (p["miss"] - p["hit"]) / 1e6 for s, r in base.iterrows()}
            if ref in c0:
                for alt in [s for s in c0 if s != ref]:
                    ds = slope[ref] - slope[alt]
                    pstar = (c0[alt] - c0[ref]) / ds if ds > 0 else np.nan
                    be = pd.concat([be, pd.DataFrame([{
                        "label": SIM_LABEL, "scenario": "baseline", "kind": "p_fail_star", "alt": alt,
                        "r_out": p["output"] / p["miss"], "preset": pname, "value": pstar,
                        "meaning": f"{ref} cheaper than {alt} iff best-effort lookup failure rate < value"}])])
        be.to_csv(rep / "breakeven_SIMULATED.csv", index=False)
    fc = pd.DataFrame(fc)
    fc.to_csv(rep / "failure_curve_SIMULATED.csv", index=False)

    # ---- markdown --------------------------------------------------------------------------
    md = [f"# Cost sensitivity ({args.sample} sample) — {SIM_LABEL}", "", BANNER, "",
          "## Price presets (US$/1M tokens; all are assumptions)", "",
          pd.DataFrame([{"preset": k, **v, "r_hit": v["hit"] / v["miss"], "r_out": v["output"] / v["miss"]}
                        for k, v in presets.items()]).round(4).to_markdown(index=False), "",
          "## Cost per question with caching, by scenario and preset (US$)", ""]
    main_scen = [s for s in scen_order if s in set(pres[pres.role != "assumption_test"].scenario)]
    for pname in presets:
        t = pres[(pres.preset == pname) & pres.scenario.isin(main_scen)].pivot_table(
            index="strategy", columns="scenario", values="cost_cache_per_q_$")[main_scen]
        md += [f"**{pname}**", "", t.round(4).to_markdown(), ""]
    md += ["## Cheapest strategy per question across price ratios (r_out = 1.5)", "",
           "Rows: scenario. Columns: r_hit = hit price / miss price.", ""]
    sub = grid[grid.r_out == 1.5] if (grid.r_out == 1.5).any() else grid[grid.r_out == grid.r_out.min()]
    md += [sub.pivot_table(index="scenario", columns="r_hit", values="cheapest", aggfunc="first")
           .reindex(scen_order).to_markdown(), ""]
    rs = be[(be.kind == "r_hit_star") & (be.r_out == 1.5)]
    if len(rs):
        md += [f"## Break-even hit/miss price ratio r_hit* ({ref} vs each alternative, r_out = 1.5)", "",
               f"{ref} is cheaper per question than the alternative iff r_hit < r_hit*. "
               f"'never' = {ref} loses even if cached tokens were free; 'n/a' = equal hit tokens (lines never cross).", "",
               threshold_table(rs, "scenario", "alt", scen_order, below="never", above="always"), ""]
    hs = be[be.kind == "ref_hit_rate_star"]
    if len(hs):
        md += [f"## Break-even {ref} cache hit rate (vs cheapest alternative)", "",
               f"{ref} is cheaper iff its hit rate exceeds this value. 'unreachable' = would need > 100%.", "",
               threshold_table(hs, "scenario", "preset", scen_order, below="always", above="unreachable"), ""]
    ps = be[be.kind == "p_fail_star"]
    if len(ps):
        md += ["## Break-even best-effort lookup failure rate p* (baseline matching)", "",
               f"{ref} is cheaper iff the share of failed cache lookups is below p*. "
               f"'never' = {ref} loses even with a perfect cache.", "",
               threshold_table(ps, "alt", "preset", below="never", above="always"), ""]
    (rep / "cost_sensitivity_SIMULATED.md").write_text("\n".join(md), encoding="utf-8")
    print("\n".join(md))


if __name__ == "__main__":
    main()
