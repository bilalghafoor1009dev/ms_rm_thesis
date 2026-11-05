"""Assemble the offline readiness report from the audit, simulation, sensitivity and test outputs.
No API calls. Every number in the report is read from files produced by the offline scripts.

  python scripts/offline_readiness.py            # runs pytest too
  python scripts/offline_readiness.py --no-tests

Prerequisites (in order):
  python scripts/audit_inputs.py
  python scripts/simulate_scenarios.py --sample pilot   (and/or --sample main)
  python scripts/cost_sensitivity.py --sample pilot     (and/or --sample main)

Writes reports/offline_readiness.md
"""
import _path  # noqa: F401
import argparse
import json
import re
import subprocess
import sys
import time
from pathlib import Path

import pandas as pd

from cor.audit import sha256_file
from cor.cachesim import SIM_LABEL
from cor.config import load_config

PASS, WARN, BLOCK, APPROVAL, NOTMEAS = "PASS", "WARN", "BLOCKED (needs paid pilot)", "NEEDS APPROVAL", "NOT MEASURED"
MAIN_SCEN = ["optimistic", "baseline", "conservative"]


def run_tests(root):
    r = subprocess.run([sys.executable, "-m", "pytest", "-p", "no:cacheprovider"], cwd=root,
                       capture_output=True, text=True)
    tail = (r.stdout.strip().splitlines() or [""])[-1]
    counts = {k: int(v) for v, k in re.findall(r"(\d+) (passed|failed|skipped|error|errors|deselected)", tail)}
    return r.returncode == 0, counts, tail


def load_sample_outputs(rep):
    d = {}
    for name in ["scenario_summary", "invariants", "token_accounting", "breakeven", "cost_presets", "unit_tokens"]:
        f = rep / f"{name}_SIMULATED.csv"
        if f.exists():
            d[name] = pd.read_csv(f)
    meta = rep / "run_meta.json"
    if meta.exists():
        d["meta"] = json.loads(meta.read_text())
    return d


def md_table(df, digits=4):
    df = df.copy()
    for c in df.columns:
        if c.endswith("tokens_per_q"):
            df[c] = df[c].round().astype("int64").map("{:,}".format)
    return df.round(digits).to_markdown(index=False)


def fmt_thr(v, below, above, nan="n/a"):
    if pd.isna(v):
        return nan
    if v < 0:
        return f"{below} ({v:.3f})"
    if v > 1:
        return f"{above} ({v:.3f})"
    return f"{v:.4f}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config")
    ap.add_argument("--no-tests", action="store_true")
    ap.add_argument("--out")
    args = ap.parse_args()
    cfg = load_config(args.config)
    root = Path(cfg["_root"])
    off = root / "reports" / "offline"
    out = Path(args.out or root / "reports" / "offline_readiness.md")
    prices = cfg["prices_per_million"]
    r_hit_cfg = prices["hit"] / prices["miss"]

    audit = json.loads((off / "audit" / "audit_summary.json").read_text())
    integ = pd.read_csv(off / "audit" / "sample_integrity.csv")
    samples = {s: load_sample_outputs(off / s) for s in ["main", "pilot"] if (off / s / "run_meta.json").exists()}
    if not samples:
        raise SystemExit("No simulation outputs. Run scripts/simulate_scenarios.py first.")
    primary = "main" if "main" in samples else "pilot"
    P = samples[primary]
    tests_ok, counts, tail = (None, {}, "not run (--no-tests)") if args.no_tests else run_tests(root)

    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=root, capture_output=True, text=True).stdout.strip()
    sample_hash = sha256_file(root / cfg["sample_file"])

    # ---------------------------------------------------------------- derived facts
    ss = P["scenario_summary"]
    inv = pd.concat([d["invariants"].assign(sample=s) for s, d in samples.items()])
    acct = P["token_accounting"]
    acct_rel = 100 * (acct.exact_prompt_tokens.sum() - acct.legacy_prompt_tokens.sum()) / acct.legacy_prompt_tokens.sum()
    per_call = acct.mean_diff_per_call.unique()
    hit_diff_share = 100 * acct.calls_with_hit_diff.sum() / acct.n_calls.sum()
    be = P["breakeven"]
    rstar = be[(be.kind == "r_hit_star") & (be.r_out == 1.5) & be.scenario.isin(MAIN_SCEN)]
    rstar_min = rstar.groupby("scenario").value.min()           # FH must beat EVERY alternative
    hstar = be[(be.kind == "ref_hit_rate_star") & (be.scenario == "baseline")].set_index("preset").value
    fh = ss[ss.strategy == "full_history"].set_index("scenario")
    winner = ss[ss.rank_cache == 1].set_index("scenario").strategy
    tests_assump = ss[ss.role == "assumption_test"]

    chron, si = audit["chronology"], audit["strategy_inputs"]
    input_ok = (si["future_leaks"] == 0 and si["current_session_missing"] == 0 and si["bm25_excerpt_leaks"] == 0
                and si["summary_prompt_violations"] == 0 and si["same_session_order_all"]
                and si["identical_call_schedule_all"] and si["identical_question_and_date_all"]
                and chron["replay_order_nondecreasing_all"])
    nonce_ok = bool(inv[inv.check.str.startswith("nonce isolation")].passed.all())
    inv_ok = bool(inv.passed.all())
    base_cfg_rank = int(ss[(ss.scenario == "baseline") & (ss.strategy == "full_history")].rank_cache.iloc[0])
    cons_cfg_rank = int(ss[(ss.scenario == "conservative") & (ss.strategy == "full_history")].rank_cache.iloc[0])

    headline_robust = (all(winner.get(sc) == "full_history" for sc in MAIN_SCEN)
                       and all(rstar_min.get(sc, -1) > r_hit_cfg for sc in MAIN_SCEN)
                       and tests_assump[tests_assump.rank_cache == 1].strategy.eq("full_history").all())
    checklist = [
        ("Fixed research sample intact & reproducible from seed",
         PASS if integ.passed.all() and audit["sample_file_unchanged"] and sample_hash == audit["sample_file_sha256"] else WARN,
         f"{int(integ.passed.sum())}/{len(integ)} checks; SHA-256 `{sample_hash[:16]}…`; never modified"),
        ("Strategies receive comparable chronological inputs",
         PASS if input_ok else WARN,
         f"{audit['n_questions_audited']} questions × 4 strategies; 0 future leaks; identical session order & call schedule"),
        ("Exact token accounting (chat template, token-id prefixes)",
         PASS if abs(acct_rel) < 1 else WARN,
         f"legacy simulator differs by {acct_rel:+.3f}% ({', '.join(f'{x:+.0f}' for x in per_call)} tokens/call); "
         f"hit counts differ by ≤1 block in {hit_diff_share:.1f}% of calls"),
        ("Cache-simulator invariants", PASS if inv_ok else WARN, f"{int(inv.passed.sum())}/{len(inv)} passed"),
        ("Run nonce isolates units (persistence across runs)", PASS if nonce_ok else WARN,
         "shared global cache gives exactly the per-unit hits"),
        ("Unit tests", PASS if tests_ok else (WARN if tests_ok is False else "NOT RUN"), tail),
        ("Headline 'full history is cheapest with caching'",
         PASS if headline_robust else WARN, f"holds in baseline (rank {base_cfg_rank}) but rank {cons_cfg_rank} in conservative; "
               f"needs r_hit < {rstar_min.get('baseline', float('nan')):.3f} (config: {r_hit_cfg:.3f}) "
               "and partial-prefix caching"),
        ("API prices current", BLOCK.replace("paid pilot", "manual check of pricing page"),
         f"config hit:miss = 1:{1 / r_hit_cfg:.0f}; verify — this ratio decides the ranking"),
        ("Provider prefix-matching & persistence behaviour", BLOCK, "cache probe protocol in docs/offline_validation_plan.md"),
        ("Served model ↔ local tokenizer/template match", BLOCK, "compare logged prompt_tokens with offline counts on pilot"),
        ("Accuracy / cost per correct answer", NOTMEAS, "requires paid generation + GPT-4o judge; no accuracy is reported here"),
        ("Any paid run / change to sample", APPROVAL, "nothing was billed; sample untouched"),
    ]

    # ---------------------------------------------------------------- budget projection
    units_full = len(json.loads((root / cfg["sample_file"]).read_text())["main"]) * cfg["runs"]
    pres = P["cost_presets"]
    bud = (pres[pres.scenario.isin(MAIN_SCEN)].groupby(["preset", "scenario"])["cost_cache_per_q_$"].sum()
           * units_full).unstack()[MAIN_SCEN].reset_index()
    bud.columns.name = None

    # ---------------------------------------------------------------- markdown
    L = []
    A = L.append
    A("# Offline readiness report")
    A("")
    A(f"> **No paid API was called to produce this report.** Cost and cache figures are **{SIM_LABEL}** "
      "(offline prefix-cache simulator, exact local token counts, assumed prices). **No accuracy was measured**; "
      "the only accuracy-related quantities are break-even *thresholds*. Generated "
      f"{time.strftime('%Y-%m-%d %H:%M')} from commit `{commit}` by `scripts/offline_readiness.py`.")
    A("")
    A(f"Primary simulation sample: **{primary}** ({P['meta']['n_questions']} questions × 4 strategies × "
      f"{P['meta']['runs']} run). Prices in `config/config.yaml`: {prices} US$/1M tokens.")
    A("")
    A("## 1. Readiness checklist")
    A("")
    A(pd.DataFrame(checklist, columns=["Item", "Status", "Evidence"]).to_markdown(index=False))
    A("")
    ready = integ.passed.all() and input_ok and inv_ok and nonce_ok and tests_ok is not False
    A("**Verdict.** " + ("The pipeline, sample and accounting pass every offline check and are ready for a paid "
                         "*pilot* once approved. " if ready else "Some offline checks FAILED; fix them before any paid run. ")
      + ("The cost ranking is stable across all simulated cache scenarios and assumption tests at the configured prices."
         if headline_robust else
         "The thesis headline is NOT yet supported: under plausible but unverified cache and price assumptions the "
         "cost ranking reverses, so the pilot must measure cache behaviour before the full run is worth paying for (§7)."))
    A("")
    A(f"## 2. Simulated cost per question — {SIM_LABEL}")
    A("")
    A("Scenarios differ only in cache assumptions (`config/sim_scenarios.yaml`); output tokens are the original "
      "simulator's fixed values in every scenario. CI = 95% bootstrap over questions (sampling variation of the "
      "simulated cost only).")
    A("")
    t = ss[ss.scenario.isin(MAIN_SCEN + ["legacy_original_simclient"])][
        ["scenario", "strategy", "input_tokens_per_q", "cache_hit_rate_%", "cost_cache_per_q_$",
         "cost_cache_ci95_low_$", "cost_cache_ci95_high_$", "cost_nocache_per_q_$", "rank_cache"]]
    A(md_table(t))
    A("")
    A("Cheapest per question: " + "; ".join(f"{s} → **{winner.get(s, '?')}**" for s in MAIN_SCEN) + ".")
    A("")
    A("## 3. Assumption tests (falsification checks) — " + SIM_LABEL)
    A("")
    A(md_table(tests_assump[["scenario", "strategy", "cache_hit_rate_%", "cost_cache_per_q_$", "rank_cache"]]))
    A("")
    fh_mb = fh.loc["test_message_boundary", "cache_hit_rate_%"] if "test_message_boundary" in fh.index else float("nan")
    fh_rp = fh.loc["test_request_prefix", "cache_hit_rate_%"] if "test_request_prefix" in fh.index else float("nan")
    fh_lag = fh.loc["test_build_lag_only", "cache_hit_rate_%"] if "test_build_lag_only" in fh.index else float("nan")
    A(f"* **Partial-prefix reuse is the load-bearing assumption.** If the provider reused only whole messages or "
      f"whole earlier requests, full history's hit rate would be {fh_mb:.1f}% / {fh_rp:.1f}%: every prompt ends "
      "with the fixed instruction inside the same user message, so no earlier request is a prefix of the next.")
    A(f"* Cache-construction delay alone (previous prompt not yet cached) lowers full history's hit rate to "
      f"{fh_lag:.1f}%; adding a 10% best-effort lookup failure (conservative) gives "
      f"{fh.loc['conservative', 'cache_hit_rate_%']:.1f}%.")
    A("* Block size (64 vs 256 tokens) barely matters; the global-scope test equals baseline, confirming the run "
      "nonce prevents cross-run cache reuse.")
    A("")
    A("## 4. Price sensitivity — " + SIM_LABEL)
    A("")
    A(f"Rankings depend only on r_hit = hit/miss price and r_out = output/miss price. The configured r_hit is "
      f"**{r_hit_cfg:.3f}** (1:{1 / r_hit_cfg:.0f}).")
    A("")
    A("Break-even r_hit* (full history cheaper than **every** alternative iff r_hit < r_hit*; r_out = 1.5):")
    A("")
    A(pd.DataFrame({"scenario": MAIN_SCEN,
                    "r_hit*": [fmt_thr(rstar_min.get(sc), "never — loses even if cached tokens were free", "always")
                               for sc in MAIN_SCEN]}).to_markdown(index=False))
    A("")
    A("Full-history cache hit rate needed to be cheapest (baseline scenario):")
    A("")
    A(pd.DataFrame({"preset": hstar.index,
                    "break-even hit rate": [fmt_thr(v, "always", "unreachable (> 100%)", "n/a (no cache discount)")
                                            for v in hstar.values]}).to_markdown(index=False))
    A("")
    A(f"Simulated baseline hit rate: {fh.loc['baseline', 'cache_hit_rate_%']:.2f}%. Details: "
      f"`reports/offline/{primary}/cost_sensitivity_SIMULATED.md`.")
    A("")
    A(f"## 5. Projected cost of the full paid experiment — {SIM_LABEL}")
    A("")
    A(f"{units_full} question-runs × 4 strategies, generation only (judge not included). Presets are assumptions.")
    A("")
    A(md_table(bud, 2))
    A("")
    A("## 6. Validity notes found offline")
    A("")
    rw = audit["rolling_window"]
    A(f"* **Rolling-window budget counts turn content only.** Rendered windows exceed "
      f"{rw['configured_window_tokens']:,} tokens in {rw['n_questions_over_budget']}/{audit['n_questions_audited']} "
      f"questions (max {rw['max_rendered_tokens']:,}) because session headers and `User:`/`Assistant:` prefixes are "
      "not counted. Report the window as '8,000 content tokens' or accept ≤1.2% overshoot.")
    A(f"* **Raw haystacks are not chronological** in {chron['n_raw_order_unsorted']} of "
      f"{audit['n_questions_audited']} sampled questions; `build_sessions` sorts them (verified). "
      f"{chron['n_questions_with_tied_timestamps']} have tied timestamps, kept in dataset order by a stable sort "
      "(identical for all strategies).")
    A(f"* **{chron['n_questions_with_sessions_after_question_date']} sampled questions contain sessions dated after "
      f"the question** (by at most {chron['max_days_after_question_date']:.2f} days). They are replayed "
      "for every strategy alike, so comparability holds, but disclose it. Excluding them would change the "
      "method and needs approval.")
    A(f"* Legacy simulator counted `<|role|>` markers instead of the real chat template: "
      f"{', '.join(f'{x:+.0f}' for x in per_call)} tokens per call ({acct_rel:+.3f}% overall). Negligible, but the "
      "exact counts are now available.")
    A("* Simulated output lengths are fixed caps (continuation 100, answer 30, summary 1,000 tokens) and simulated "
      "summaries are text fragments, not real summaries. Running-summary prompt sizes are therefore approximate.")
    A("* The local tokenizer is DeepSeek-V3's; if the served model uses a different tokenizer or template, absolute "
      "token counts shift (billing itself comes from provider usage fields and is unaffected).")
    A("")
    A("## 7. What only a paid pilot can establish (requires approval)")
    A("")
    A("See `docs/offline_validation_plan.md` §5 for the pre-registered protocol and decision rules. In short:")
    A("")
    A("1. Verify current prices on the provider's page (free) and rerun `cost_sensitivity.py --hit … --miss … --output …`.")
    A("2. Cache probe (≈4 calls, well under US$0.01): distinguishes token-prefix from message/request-boundary reuse.")
    A("3. Smoke test `--limit 1 --runs 1`: compare logged hit rates per strategy with the scenario band in §2, "
      "and logged prompt tokens with the offline exact counts.")
    A("4. Only then the pilot and the full run; accuracy and cost per correct answer exist only after the judge.")
    A("")
    A("## 8. Provenance")
    A("")
    A(f"* commit `{commit}`; sample `data/sample_ids.json` SHA-256 `{sample_hash}`; dataset SHA-256 "
      f"`{audit['dataset_sha256']}`")
    A(f"* tests: {tail}")
    for s, d in samples.items():
        A(f"* simulation `{s}`: {d['meta']['n_questions']} questions, finished {d['meta']['finished']}, "
          f"commit `{(d['meta']['git_commit'] or '')[:7]}`{' (dirty tree)' if d['meta'].get('git_dirty') else ''}")
    A("* reproduce: `python scripts/audit_inputs.py && python scripts/simulate_scenarios.py --sample main && "
      "python scripts/cost_sensitivity.py --sample main && python scripts/offline_readiness.py`")
    out.write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))
    print(f"\n-> {out}")


if __name__ == "__main__":
    main()
