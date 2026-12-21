"""Price the simulated token counts under several providers' billing models (reviewer point A-4).
NO API CALLS; ALL TOKEN COUNTS ARE SIMULATED.

Each provider has hit / miss / output prices, a cache-write multiplier (on the miss price) and a
cache lifetime that decides which simulated cache pattern applies (config/provider_prices.yaml).
For each provider the cost per question is reported with caching on (write charge included) and
with caching off; a deployer would pick the cheaper of the two, so both are kept.

  python scripts/provider_pricing.py \
      --turnlevel reports/offline7/turnlevel_main/turnlevel_summary_SIMULATED.csv \
                  reports/offline7/variants/turnlevel_main/turnlevel_summary_SIMULATED.csv \
      --report-dir reports/offline7/providers
"""
import _path  # noqa: F401
import argparse
import json
from pathlib import Path

import pandas as pd
import yaml

from cor.cachesim import SIM_LABEL
from cor.config import load_config
from cor.costs import breakeven_hit_ratio, cost_with_cache, cost_without_cache, validate_prices


def token_table(paths, sim_prices):
    """hit / miss / output tokens per question, per (pattern, strategy). Output tokens are not
    stored in the summary, so they are recovered exactly from the simulated cost."""
    t = pd.concat([pd.read_csv(p) for p in paths], ignore_index=True).drop_duplicates(["scenario", "strategy"])
    hit = t["input_tokens_per_q"] * t["cache_hit_rate_%"] / 100
    miss = t["input_tokens_per_q"] - hit
    out = (t["cost_cache_per_q_$"] * 1e6 - hit * sim_prices["hit"] - miss * sim_prices["miss"]) / sim_prices["output"]
    return pd.DataFrame({"pattern": t.scenario, "strategy": t.strategy, "hit": hit, "miss": miss,
                         "out": out.round(3)})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config")
    ap.add_argument("--providers", default=None, help="default: config/provider_prices.yaml")
    ap.add_argument("--turnlevel", nargs="+", required=True)
    ap.add_argument("--report-dir", required=True)
    ap.add_argument("--reference", default="full_history")
    args = ap.parse_args()

    cfg = load_config(args.config)
    root = Path(cfg["_root"])
    prov = yaml.safe_load(Path(args.providers or root / "config" / "provider_prices.yaml").read_text())["providers"]
    for k, p in prov.items():
        validate_prices(p)
    rep = Path(args.report_dir)
    rep.mkdir(parents=True, exist_ok=True)
    tok = token_table(args.turnlevel, cfg["prices_per_million"])
    tok.to_csv(rep / "tokens_per_q_SIMULATED.csv", index=False)

    rows, be = [], []
    for name, p in prov.items():
        for pattern in ("session_warm", "session_cold", "warm", "cold_sessions"):   # per session / per user turn
            g = tok[tok.pattern == pattern].set_index("strategy")
            for s, r in g.iterrows():
                on = cost_with_cache(r.hit, r.miss, r.out, p)
                off = cost_without_cache(r.hit, r.miss, r.out, p)
                rows.append({"label": SIM_LABEL, "provider": name, "provider_label": p["label"],
                             "pattern": pattern, "ttl_pattern": pattern == p["pattern"], "strategy": s,
                             "hit_rate_%": 100 * r.hit / (r.hit + r.miss), "cost_cache_on_$": on,
                             "cost_cache_off_$": off, "cost_best_$": min(on, off),
                             "cache_pays": on < off})
            if args.reference in g.index:
                R = g.loc[args.reference]
                for alt in [a for a in g.index if a != args.reference]:
                    A = g.loc[alt]
                    be.append({"label": SIM_LABEL, "provider": name, "pattern": pattern, "alt": alt,
                               "r_out": p["output"] / p["miss"], "write": p.get("write", 1.0),
                               "r_hit_provider": p["hit"] / p["miss"],
                               "r_hit_star": breakeven_hit_ratio(R, A, p["output"] / p["miss"], p.get("write", 1.0))})
    res = pd.DataFrame(rows)
    res["rank"] = res.groupby(["provider", "pattern"])["cost_best_$"].rank(method="min").astype(int)
    res.to_csv(rep / "provider_costs_SIMULATED.csv", index=False)
    be = pd.DataFrame(be)
    be.to_csv(rep / "provider_breakeven_SIMULATED.csv", index=False)

    main_rows = res[res.ttl_pattern]
    lines = [f"# Cost per question by provider [{SIM_LABEL}]", "",
             "Cache pattern chosen by each provider's cache lifetime; cost_best = cheaper of caching on/off.", ""]
    piv = main_rows.pivot(index="strategy", columns="provider", values="cost_best_$")
    lines += [piv.round(4).to_markdown(), "", "## Rank (1 = cheapest)", "",
              main_rows.pivot(index="strategy", columns="provider", values="rank").to_markdown(), ""]
    (rep / "providers_SIMULATED.md").write_text("\n".join(lines), encoding="utf-8")
    (rep / "run_meta.json").write_text(json.dumps({"label": SIM_LABEL, "providers": prov,
                                                   "inputs": args.turnlevel}, indent=2), encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
