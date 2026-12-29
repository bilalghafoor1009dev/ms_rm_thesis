"""Cache lifetimes from the logged calls and the benchmark's own timestamps. NO API; SIMULATED.

The per-turn run logged, for every call, the hits with a cache that never expires (warm) and with
a cache emptied at every session start (cold_sessions). With a lifetime L, a session that starts
within L of the previous session keeps the warm hits, and any other session has the cold ones,
because then every earlier entry is older than L. Within a session calls are taken as immediate.
With one call per session a cold session has no hits at all. For full history this is exact (the
best match is always the previous prompt). For the other strategies a hit may come from a prompt
older than the previous session, so the rule is an upper bound on their hits. --check compares it
with the simulator's own lifetimes (config/sim_scenarios_lifetime.yaml).

  python scripts/lifetime_turn_level.py --session-calls experiments/v14/main/calls_SIMULATED.csv \
      --turn-calls experiments/v14/turnlevel/calls_SIMULATED.csv --report-dir reports/v14/lifetime \
      --check-calls experiments/v14/lifetime/calls_SIMULATED.csv

Writes session_gaps.json, session_lifetimes, turnlevel_lifetimes, provider_lifetimes and
fh_vs_dense_by_lifetime (paired bootstrap over conversations).
"""
import _path  # noqa: F401
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from cor.cachesim import SIM_LABEL, load_scenarios
from cor.config import load_config
from cor.costs import cost_with_cache, cost_without_cache
from cor.data import hours_since_epoch, load_dataset

INF = float("inf")
# 5 minutes is 0.083333 h, as in config/sim_scenarios_lifetime.yaml: a gap of exactly 5 minutes has expired
LIFETIMES = {"ttl_5m": 0.083333, "ttl_1h": 1, "ttl_6h": 6, "ttl_12h": 12, "ttl_24h": 24, "ttl_48h": 48,
             "ttl_72h": 72, "ttl_168h": 168, "ttl_336h": 336, "never": INF}
# documented lifetimes (config/provider_prices.yaml); DeepSeek documents "a few hours to a few days"
PROVIDER_LIFETIMES = {"deepseek_v41_flash_offpeak": [6, 72], "deepseek_v4_flash_launch": [6, 72],
                      "anthropic_sonnet55_5m": [0.083333], "anthropic_sonnet55_1h": [1],
                      "openai_gpt56_terra": [0.5], "google_gemini38_flash": [24]}
DAYS = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 14, 21]


def session_gaps(q):
    """Hours before session n (1-based) since the previous one; the question is the last 'session'."""
    t = sorted(hours_since_epoch(d) for d in q["haystack_dates"])
    t.append(max(t[-1], hours_since_epoch(q["question_date"])))
    return [INF] + list(np.diff(t))


def gap_column(calls, gaps):
    return np.array([gaps[q][s - 1] for q, s in zip(calls.qid, calls.session)])


def hits(calls, g, life, warm, cold):
    # only the first session has no predecessor: it is cold even when the cache never expires
    return np.where((g <= life + 1e-9) | (life == INF), calls[warm], calls[cold] if cold else 0.0)


def tokens(calls, g, life, warm, cold):
    a = pd.DataFrame({"strategy": calls.strategy, "hit": hits(calls, g, life, warm, cold),
                      "prompt": calls.prompt_tokens, "out": calls.out})
    return a.groupby("strategy").sum() / calls.qid.nunique()


def price(calls, gaps, warm, cold, prices, lifetimes=None):
    g = gap_column(calls, gaps)
    rows = []
    for name, life in (lifetimes or LIFETIMES).items():
        for s, r in tokens(calls, g, life, warm, cold).iterrows():
            rows.append({"label": SIM_LABEL, "lifetime": name, "strategy": s, "cache_hit_rate_%": 100 * r.hit / r.prompt,
                         "cost_cache_per_q_$": cost_with_cache(r.hit, r.prompt - r.hit, r.out, prices)})
    d = pd.DataFrame(rows)
    d["rank_cache"] = d.groupby("lifetime")["cost_cache_per_q_$"].rank(method="min").astype(int)
    return d


def fh_vs_dense(calls, gaps, prices, n_boot, seed):
    c = calls[calls.strategy.isin(["full_history", "dense"])]
    g = gap_column(c, gaps)
    rng = np.random.default_rng(seed)
    boot = None
    rows = []
    for name, life in [(f"{d}d", 24 * d) for d in DAYS] + [("never", INF)]:
        h = hits(c, g, life, "hit__baseline", None)
        cost = pd.Series(cost_with_cache(h, c.prompt_tokens - h, c.out, prices), index=c.index)
        a = cost.groupby([c.strategy, c.qid]).sum()
        d = (a["full_history"] - a["dense"]).to_numpy()
        boot = rng.integers(0, len(d), (n_boot, len(d))) if boot is None else boot
        lo, hi = np.percentile(d[boot].mean(1), [2.5, 97.5])
        rows.append({"label": SIM_LABEL, "lifetime": name, "days": life / 24, "fh_$": a["full_history"].mean(),
                     "dense_$": a["dense"].mean(), "mean_diff_$": d.mean(), "ci95_low_$": lo, "ci95_high_$": hi,
                     "fh_cheaper_share_%": 100 * (d < 0).mean(), "n_questions": len(d)})
    return pd.DataFrame(rows)


def provider_table(logs, gaps, providers):
    rows = []
    for design, (calls, warm, cold) in logs.items():
        g = gap_column(calls, gaps)
        for name, p in providers.items():
            for life in PROVIDER_LIFETIMES[name] + [INF]:
                t = tokens(calls, g, life, warm, cold)
                on = cost_with_cache(t.hit, t.prompt - t.hit, t.out, p)
                off = cost_without_cache(t.hit, t.prompt - t.hit, t.out, p)
                best = np.minimum(on, off)
                rk = best.rank(method="min").astype(int)
                rows += [{"label": SIM_LABEL, "design": design, "provider": name,
                          "lifetime_h": None if life == INF else life, "strategy": s, "cost_cache_on_$": on[s],
                          "cost_cache_off_$": off[s], "cost_best_$": best[s], "rank": rk[s]} for s in t.index]
    return pd.DataFrame(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--session-calls", required=True)
    ap.add_argument("--turn-calls", required=True)
    ap.add_argument("--report-dir", required=True)
    ap.add_argument("--check-calls", help="log of a run with config/sim_scenarios_lifetime.yaml")
    ap.add_argument("--bootstrap", type=int, default=2000)
    args = ap.parse_args()
    cfg = load_config()
    root = Path(cfg["_root"])
    rep = Path(args.report_dir)
    rep.mkdir(parents=True, exist_ok=True)
    ids = set(json.loads((root / cfg["sample_file"]).read_text())["main"])
    data = [q for q in load_dataset(root / cfg["data_file"]) if q["question_id"] in ids]
    gaps = {q["question_id"]: session_gaps(q) for q in data}
    same_day = {q["question_id"] for q in data if all(d[:10] == q["question_date"][:10] for d in q["haystack_dates"])}
    allg = np.array([x for g in gaps.values() for x in g[1:-1]])
    stats = {"label": "DATA", "n_gaps": len(allg), "median_h": float(np.median(allg)),
             "p90_h": float(np.percentile(allg, 90)), "max_h": float(allg.max()),
             **{f"share_within_{k[4:]}_%": float(100 * (allg <= v).mean()) for k, v in LIFETIMES.items() if v < 1e9}}
    # histories that fall on a single day (mostly temporal questions) have short gaps by construction
    one_day = {q for q, g in gaps.items() if sum(g[1:]) < 24 and q in same_day}
    rest = np.array([x for q, g in gaps.items() if q not in one_day for x in g[1:-1]])
    stats.update(n_one_day_histories=len(one_day), median_h_without_one_day=float(np.median(rest)),
                 median_span_days=float(np.median([sum(g[1:-1]) / 24 for g in gaps.values()])))
    prices = cfg["prices_per_million"]
    cols = ["qid", "strategy", "session", "prompt_tokens", "out"]
    ses = pd.read_csv(args.session_calls, usecols=cols + ["hit__baseline"])
    trn = pd.read_csv(args.turn_calls, usecols=cols + ["hit__warm", "hit__cold_sessions"])
    for c in (ses, trn):
        assert set(c.qid) == ids, "log does not cover the main sample"
    d = {"session": price(ses, gaps, "hit__baseline", None, prices),
         "turnlevel": price(trn, gaps, "hit__warm", "hit__cold_sessions", prices)}
    for k, v in d.items():
        v.to_csv(rep / f"{k}_lifetimes_SIMULATED.csv", index=False)
        print(k, "\n", v.pivot(index="strategy", columns="lifetime", values="cost_cache_per_q_$")[list(LIFETIMES)].round(4).to_string())
    fd = fh_vs_dense(ses, gaps, prices, args.bootstrap, cfg["seed"])
    fd.to_csv(rep / "fh_vs_dense_by_lifetime_SIMULATED.csv", index=False)
    print(fd.round(4).to_string(index=False))
    prov = yaml.safe_load((root / "config" / "provider_prices.yaml").read_text())["providers"]
    pt = provider_table({"session": (ses, "hit__baseline", None), "turn": (trn, "hit__warm", "hit__cold_sessions")}, gaps, prov)
    pt.to_csv(rep / "provider_lifetimes_SIMULATED.csv", index=False)
    if args.check_calls:
        sc = {s.name: s.ttl_hours for s in load_scenarios(yaml.safe_load(
            (root / "config" / "sim_scenarios_lifetime.yaml").read_text())) if s.ttl_hours}
        c = pd.read_csv(args.check_calls)
        rule = price(c, gaps, "hit__baseline", None, prices, sc).set_index(["lifetime", "strategy"])["cost_cache_per_q_$"]
        exact = {}
        for name in sc:
            h = c[f"hit__{name}"]
            exact.update({(name, s): v / len(ids) for s, v in cost_with_cache(h, c.prompt_tokens - h, c.out, prices)
                          .groupby(c.strategy).sum().items()})
        diff = pd.Series({k: abs(rule[k] / v - 1) for k, v in exact.items()}).groupby(level=1).max()
        print("largest relative difference between the rule and the simulator, one call per session:")
        print((100 * diff).round(3).astype(str).add("%").to_string())
        assert diff["full_history"] < 1e-6, "the rule must be exact for full history"
        stats["rule_vs_simulator_max_rel_diff"] = float(diff.max())
    (rep / "session_gaps.json").write_text(json.dumps(stats, indent=2))


if __name__ == "__main__":
    main()
