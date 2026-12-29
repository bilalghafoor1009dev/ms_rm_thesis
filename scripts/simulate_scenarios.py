"""Offline cache-scenario simulation. NO API CALLS; ALL OUTPUTS ARE SIMULATED.

Replays every (question, strategy, run) unit through the ORIGINAL run_unit with the
ScenarioClient, which wraps the ORIGINAL SimClient, and evaluates every cache scenario in
config/sim_scenarios.yaml on the identical prompt stream with exact chat-template tokens.

  python scripts/simulate_scenarios.py --sample pilot              # 10 questions, ~2-4 min
  python scripts/simulate_scenarios.py --sample main --workers 8   # 120 questions

Writes
  experiments/offline_<sample>/calls_SIMULATED.csv     per call, every scenario (not committed)
  reports/offline/<sample>/unit_tokens_SIMULATED.csv   per unit x scenario token totals
  reports/offline/<sample>/scenario_summary_SIMULATED.csv
  reports/offline/<sample>/token_accounting_SIMULATED.csv
  reports/offline/<sample>/invariants_SIMULATED.csv
  reports/offline/<sample>/run_meta.json
"""
import os

os.environ["HF_HUB_OFFLINE"] = "1"          # guarantee: tokenizer from local cache only, no network
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")

import _path  # noqa: E402,F401
import argparse  # noqa: E402
import json  # noqa: E402
import subprocess  # noqa: E402
import sys  # noqa: E402
import time  # noqa: E402
from concurrent.futures import ProcessPoolExecutor, as_completed  # noqa: E402
from pathlib import Path  # noqa: E402

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import yaml  # noqa: E402
from tqdm import tqdm  # noqa: E402

import cor.data as cor_data  # noqa: E402
from cor.audit import sha256_file  # noqa: E402
from cor.cachesim import (SIM_LABEL, ChatTemplateEncoder, NullLogger, RowCollector,  # noqa: E402
                          ScenarioClient, load_scenarios)
from cor.config import load_config  # noqa: E402
from cor.costs import cost_with_cache, cost_without_cache  # noqa: E402
from cor.data import load_dataset  # noqa: E402
from cor.runner import run_unit  # noqa: E402
from cor.strategies import REGISTRY  # noqa: E402
from cor.tokens import TokenCounter  # noqa: E402

MODE = "sim_scenarios"
_W = {}


def _init_worker(cfg, scen_cfg, layout="single"):
    cor_data.MARK_TURNS = layout == "chat"
    tc = TokenCounter(cfg["tokenizer"])
    if not tc.exact:
        raise RuntimeError("Exact tokenizer not available offline; run once with network to cache it.")
    scenarios = load_scenarios(scen_cfg)
    client = ScenarioClient(cfg, tc, ChatTemplateEncoder(tc), scenarios, primary=scen_cfg.get("primary", "baseline"),
                            layout=layout)
    _W.update(cfg=cfg, tc=tc, client=client)


def _run(q, strategy, run):
    client = _W["client"]
    col = RowCollector(client)
    run_unit(q, strategy, run, client, _W["cfg"], _W["tc"], col, NullLogger(), MODE)
    for r in col.rows:
        r["question_type"] = q["question_type"]
    return col.rows


def unit_table(calls, scenarios):
    keys = ["qid", "question_type", "strategy", "run"]
    g = calls.groupby(keys)
    base = g.agg(prompt_tokens=("prompt_tokens", "sum"), out=("out", "sum"), n_calls=("kind", "size"),
                 legacy_prompt=("legacy_prompt_tokens", "sum"), legacy_hit=("legacy_hit", "sum")).reset_index()
    frames = []
    for s in scenarios:
        h = g[[f"hit__{s.name}", f"matched__{s.name}"]].sum().reset_index()
        f = base.merge(h, on=keys)
        frames.append(pd.DataFrame({**{k: f[k] for k in keys}, "scenario": s.name, "role": s.role,
                                    "hit": f[f"hit__{s.name}"], "miss": f.prompt_tokens - f[f"hit__{s.name}"],
                                    "matched": f[f"matched__{s.name}"], "out": f.out, "n_calls": f.n_calls}))
    frames.append(pd.DataFrame({**{k: base[k] for k in keys}, "scenario": "legacy_original_simclient",
                                "role": "legacy", "hit": base.legacy_hit, "miss": base.legacy_prompt - base.legacy_hit,
                                "matched": base.legacy_hit, "out": base.out, "n_calls": base.n_calls}))
    u = pd.concat(frames, ignore_index=True)
    u.insert(0, "label", SIM_LABEL)
    return u


def scenario_summary(units, prices, n_boot, seed):
    u = units.copy()
    u["cost_cache"] = cost_with_cache(u.hit, u.miss, u.out, prices)
    u["cost_nocache"] = cost_without_cache(u.hit, u.miss, u.out, prices)
    rng = np.random.default_rng(seed)
    rows = []
    for (scen, role, strat), g in u.groupby(["scenario", "role", "strategy"], sort=False):
        perq = g.groupby("qid")[["hit", "miss", "out", "cost_cache", "cost_nocache"]].mean()  # runs -> question
        boot = rng.integers(0, len(perq), (n_boot, len(perq)))
        cc = perq.cost_cache.to_numpy()[boot].mean(1)
        lo, hi = np.percentile(cc, [2.5, 97.5])
        inp = perq.hit + perq.miss
        rows.append({"label": SIM_LABEL, "scenario": scen, "role": role, "strategy": strat,
                     "n_questions": len(perq), "n_units": len(g),
                     "input_tokens_per_q": inp.mean(), "hit_tokens_per_q": perq.hit.mean(),
                     "miss_tokens_per_q": perq.miss.mean(), "output_tokens_per_q": perq.out.mean(),
                     "cache_hit_rate_%": 100 * perq.hit.sum() / inp.sum(),
                     "cost_cache_per_q_$": perq.cost_cache.mean(), "cost_cache_ci95_low_$": lo,
                     "cost_cache_ci95_high_$": hi, "cost_nocache_per_q_$": perq.cost_nocache.mean()})
    s = pd.DataFrame(rows)
    s["rank_cache"] = s.groupby("scenario")["cost_cache_per_q_$"].rank(method="min").astype(int)
    return s


def token_accounting(calls):
    c = calls.assign(diff=calls.prompt_tokens - calls.legacy_prompt_tokens,
                     hit_diff=calls.hit__baseline - calls.legacy_hit)
    rows = []
    for (strat, kind), g in c.groupby(["strategy", "kind"]):
        rows.append({"label": SIM_LABEL, "strategy": strat, "kind": kind, "n_calls": len(g),
                     "exact_prompt_tokens": int(g.prompt_tokens.sum()),
                     "legacy_prompt_tokens": int(g.legacy_prompt_tokens.sum()),
                     "mean_diff_per_call": g["diff"].mean(), "min_diff": int(g["diff"].min()),
                     "max_diff": int(g["diff"].max()),
                     "rel_diff_%": 100 * g["diff"].sum() / g.legacy_prompt_tokens.sum(),
                     "baseline_hit_tokens": float(g.hit__baseline.sum()), "legacy_hit_tokens": int(g.legacy_hit.sum()),
                     "calls_with_hit_diff": int((g.hit_diff != 0).sum()),
                     "max_abs_hit_diff": float(g.hit_diff.abs().max())})
    return pd.DataFrame(rows)


def invariants(calls, scenarios):
    by = {s.name: s for s in scenarios}
    checks = []

    def add(name, mask, detail=""):
        checks.append({"label": SIM_LABEL, "check": name, "n_rows": len(calls),
                       "n_violations": int(mask.sum()), "passed": bool(mask.sum() == 0), "detail": detail})

    for s in scenarios:
        h, m = calls[f"hit__{s.name}"], calls[f"matched__{s.name}"]
        add(f"{s.name}: 0 <= hit <= matched <= prompt_tokens",
            (h < 0) | (h > m + 1e-9) | (m > calls.prompt_tokens))
        add(f"{s.name}: matched is a whole number of {s.block_tokens}-token blocks", m % s.block_tokens != 0)
    first = calls.groupby(["qid", "strategy", "run"]).head(1)
    for s in scenarios:
        if s.scope == "unit":
            add(f"{s.name}: first call of every unit is a full miss (cold start)", first[f"matched__{s.name}"] != 0)
    if {"optimistic", "baseline"} <= by.keys():
        add("optimistic matched >= baseline matched", calls.matched__optimistic < calls.matched__baseline)
    if {"baseline", "conservative"} <= by.keys():
        add("baseline hit >= conservative hit", calls.hit__baseline + 1e-9 < calls.hit__conservative)
    if {"baseline", "test_global_scope"} <= by.keys():
        add("nonce isolation: global-scope cache == per-unit cache",
            calls.matched__test_global_scope != calls.matched__baseline,
            "a shared cache gives no extra hits, so units cannot reuse each other's prefixes")
    add("legacy hit + miss accounting: hit <= prompt", calls.legacy_hit > calls.legacy_prompt_tokens)
    return pd.DataFrame(checks)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sample", choices=["pilot", "main"], default="pilot")
    ap.add_argument("--config")
    ap.add_argument("--scenarios", default=None, help="default: config/sim_scenarios.yaml")
    ap.add_argument("--strategies", nargs="+", default=list(REGISTRY))
    ap.add_argument("--runs", type=int, default=1,
                    help="simulator is deterministic apart from the nonce; 1 run is enough")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--workers", type=int, default=max(1, min(8, (os.cpu_count() or 2) - 2)))
    ap.add_argument("--bootstrap", type=int, default=2000)
    ap.add_argument("--layout", choices=["single", "chat"], default="single",
                    help="chat: every turn is its own message (src/cor/chatlayout.py)")
    ap.add_argument("--out")
    ap.add_argument("--report-dir")
    ap.add_argument("--from-calls", action="store_true",
                    help="re-price an existing <out>/calls_SIMULATED.csv instead of simulating again "
                         "(token counts and cache hits do not depend on prices)")
    args = ap.parse_args()

    cfg = load_config(args.config)
    root = Path(cfg["_root"])
    scen_path = Path(args.scenarios) if args.scenarios else root / "config" / "sim_scenarios.yaml"
    scen_cfg = yaml.safe_load(scen_path.read_text(encoding="utf-8"))
    scenarios = load_scenarios(scen_cfg)
    out = Path(args.out or root / "experiments" / f"offline_{args.sample}")
    rep = Path(args.report_dir or root / "reports" / "offline" / args.sample)
    out.mkdir(parents=True, exist_ok=True)
    rep.mkdir(parents=True, exist_ok=True)

    sample_file = root / cfg["sample_file"]
    ids = json.loads(sample_file.read_text(encoding="utf-8"))[args.sample]   # read-only
    if args.limit:
        ids = ids[: args.limit]
    t0 = time.time()
    if args.from_calls:
        calls = pd.read_csv(out / "calls_SIMULATED.csv")
        if set(calls.qid) != set(ids):
            raise SystemExit(f"{out / 'calls_SIMULATED.csv'} does not match the {args.sample} sample")
        print(f"[{SIM_LABEL}] re-pricing {len(calls)} logged calls | no simulation, no API calls")
    else:
        print("Loading dataset ...", flush=True)
        data = {q["question_id"]: q for q in load_dataset(root / cfg["data_file"])}
        units = [(data[qid], s, r) for r in range(1, args.runs + 1) for qid in ids for s in args.strategies]
        print(f"[{SIM_LABEL}] {len(units)} units x {len(scenarios)} scenarios | workers={args.workers} | no API calls")
        rows = []
        with ProcessPoolExecutor(max_workers=args.workers, initializer=_init_worker,
                                 initargs=(cfg, scen_cfg, args.layout)) as ex:
            futs = [ex.submit(_run, q, s, r) for q, s, r in units]
            for f in tqdm(as_completed(futs), total=len(futs)):
                rows.extend(f.result())
        calls = pd.DataFrame(rows)
        calls.to_csv(out / "calls_SIMULATED.csv", index=False)

    u = unit_table(calls, scenarios)
    u.to_csv(rep / "unit_tokens_SIMULATED.csv", index=False)
    summ = scenario_summary(u, cfg["prices_per_million"], args.bootstrap, cfg["seed"])
    summ.to_csv(rep / "scenario_summary_SIMULATED.csv", index=False)
    acct = token_accounting(calls)
    acct.to_csv(rep / "token_accounting_SIMULATED.csv", index=False)
    inv = invariants(calls, scenarios)
    inv.to_csv(rep / "invariants_SIMULATED.csv", index=False)

    try:
        commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
        dirty = bool(subprocess.check_output(["git", "status", "--porcelain", "--", ".", ":(exclude)reports"], cwd=root, text=True).strip())
    except Exception:  # noqa: BLE001
        commit, dirty = None, None
    meta = {"label": SIM_LABEL, "note": "Simulated cache billing; no API calls; no accuracy measured.",
            "finished": time.strftime("%Y-%m-%d %H:%M:%S"), "seconds": round(time.time() - t0, 1),
            "sample": args.sample, "layout": args.layout, "n_questions": len(ids), "runs": args.runs,
            "repriced_from_calls": args.from_calls, "strategies": args.strategies,
            "git_commit": commit, "git_dirty": dirty, "python": sys.version.split()[0],
            "tokenizer": cfg["tokenizer"], "prices_per_million": cfg["prices_per_million"],
            "sample_file_sha256": sha256_file(sample_file),
            "scenarios": [s.as_dict() for s in scenarios], "primary": scen_cfg.get("primary", "baseline"),
            "sim_output_tokens": cfg["sim"]["output_tokens"], "max_tokens": cfg["max_tokens"],
            "strategy_params": cfg["strategies"]}
    (rep / "run_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")

    show = summ[summ.role != "assumption_test"][["scenario", "strategy", "input_tokens_per_q", "cache_hit_rate_%",
                                                  "cost_cache_per_q_$", "cost_nocache_per_q_$", "rank_cache"]]
    print(f"\n[{SIM_LABEL}] prices/M {cfg['prices_per_million']}\n" + show.round(4).to_string(index=False))
    print(f"\nInvariant checks: {int(inv.passed.sum())}/{len(inv)} passed")
    if not inv.passed.all():
        print(inv[~inv.passed].to_string(index=False))
    print(f"Outputs: {rep}  (per-call log: {out / 'calls_SIMULATED.csv'})  [{time.time() - t0:.0f}s]")


if __name__ == "__main__":
    main()
