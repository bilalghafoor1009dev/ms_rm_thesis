# Offline validation plan

**Status:** active while there is no budget for paid APIs. Results: `reports/offline_readiness.md`.

## 1. Constraints

| Constraint | How it is enforced |
| --- | --- |
| No paid API calls | Offline scripts never construct `DeepSeekClient`; they set `HF_HUB_OFFLINE=1`; a unit test blocks sockets during simulation and another greps the offline code for the paid client. |
| Original implementation preserved | `src/cor/{client,runner,strategies,prompts,data,tokens,config}.py` and `scripts/{run,analyze,…}.py` are unchanged. New code *wraps* them: `ScenarioClient` delegates to the original `SimClient`, and simulation drives the original `run_unit`. |
| Fixed research sample untouched | `data/sample_ids.json` is opened read-only; its SHA-256 is pinned in a test and checked before/after the audit. Any change needs explicit approval. |
| No fabricated accuracy | Offline outputs contain no accuracy column. `analyze.py --fake-labels` stays a pipeline test (its outputs are stamped `FAKE LABELS`). Only break-even accuracy **ratios** (thresholds) are derived. |
| Simulated outputs are labelled | Every simulated CSV has `label = SIMULATED` and a `_SIMULATED` file suffix; every report has a banner. |

## 2. Claims and the evidence each needs

| Claim in the thesis | Offline evidence possible? | Where |
| --- | --- | --- |
| Strategies are compared on identical, chronological inputs | **Yes, fully** | V2 |
| Token counts and cost formula are correct | **Yes**, up to the server-side tokenizer/template | V3 |
| Full history gets ~96% cache hits | **Conditional**: true *if* the provider reuses partial token prefixes | V4, V5 |
| Full history is cheapest per question with caching | **Conditional** on V5 and on the hit/miss price ratio | V6 |
| Cost per correct answer ranking | **No**: needs real answers and the judge | paid pilot |

## 3. Offline validation components

| ID | Component | Method | Acceptance criterion | Script |
| --- | --- | --- | --- | --- |
| V1 | Sample integrity | Re-draw main/pilot from seed 2026 with the original `draw_samples`; check sizes, balance, disjointness, existence, file hash | Identical ids **and order**; hash unchanged | `audit_inputs.py`, `tests/test_sample_integrity.py` |
| V2 | Input comparability & chronology | Replay all 130 sampled questions through the original strategies with a stub model; parse session headers in every context | 0 future leaks; current session in every continuation call; BM25 excerpts strictly earlier; summary prompts contain only the current session; identical session order, call schedule, question & date for all strategies | `audit_inputs.py`, `tests/test_chronology.py` |
| V3 | Exact token accounting | Render each prompt with the tokenizer's chat template, count token ids; compare with the original simulator per call; run the original `analyze.py` on a synthetic log with known costs | Differences explained and < 1%; analyze.py costs equal the hand formula | `simulate_scenarios.py` → `token_accounting_SIMULATED.csv`, `tests/test_token_accounting.py` |
| V4 | Scenario cache simulator | Evaluate optimistic / baseline / conservative cache assumptions on the identical prompt stream | All invariants hold (hit ≤ matched ≤ prompt, whole blocks, cold start, optimistic ≥ baseline ≥ conservative); baseline reproduces the original simulator | `simulate_scenarios.py`, `tests/test_cachesim.py` |
| V5 | Prefix-matching & persistence assumption tests | message-boundary reuse, whole-request reuse, construction lag, 256-token blocks, a shared global cache | Reported, not "passed": they show which assumptions the headline depends on. Global cache must equal per-unit cache (nonce works) | same |
| V6 | Cost sensitivity | Price presets + ratio grid; break-even r_hit*, break-even hit rate, break-even lookup-failure rate | Reported with the scenario band | `cost_sensitivity.py` |
| V7 | Regression | 70+ unit tests, incl. power checks (a deliberately leaky strategy and a constant nonce must be detected) | All pass | `pytest` |

### Scenario definitions (`config/sim_scenarios.yaml`)

"Optimistic" / "conservative" mean favourable / unfavourable **to caching**. All scenarios share the
original simulator's output-token values, so they differ only in cache mechanics.

| Scenario | Matching | Lookback | Build lag | Lookup failure | Rationale |
| --- | --- | --- | --- | --- | --- |
| optimistic | token prefix | all earlier prompts | 0 | 0 | upper bound on reuse within a unit |
| baseline | token prefix | last 4 | 0 | 0 | original simulator assumptions, exact tokens |
| conservative | token prefix | last 4 | 1 | 10% (placeholder) | construction delay + best-effort cache |

The 10% failure rate is a placeholder and is **not** an estimate. `failure_curve_SIMULATED.csv` shows
cost as a function of the failure rate, and the break-even failure rate p*, so no single value has to be trusted.

## 4. How to run (≈15 min on 8 cores, no API key)

```bash
pip install -r requirements-dev.txt
pytest                                                  # V1–V7 unit tests
python scripts/audit_inputs.py                          # V1, V2 (130 questions)
python scripts/simulate_scenarios.py --sample main      # V3–V5 (or --sample pilot, ~2 min)
python scripts/cost_sensitivity.py  --sample main       # V6; add --hit/--miss/--output for custom prices
python scripts/offline_readiness.py                     # assembles reports/offline_readiness.md
```

## 5. Paid-pilot protocol (each step needs explicit approval and budget)

Pre-registered here, before any paid data exists, so that results cannot steer the rules.

**Step 0: verify prices (free).** Read the provider's pricing page on the day. Update
`config/config.yaml` only with approval. Rerun `cost_sensitivity.py --hit … --miss … --output …`.
If r_hit ≥ the conservative-scenario r_hit* in the readiness report, the cost headline is already
expected to fail, whatever the cache does.

**Step 1: cache probe (4 calls, < US$0.01).** One fresh nonce, prompts built with the real `prompts.py` layout:

| Call | Prompt | token-prefix predicts | message/request-boundary predicts |
| --- | --- | --- | --- |
| A | `continuation_messages(nonce, X)`, X ≈ 3k tokens | 0 hit | 0 hit |
| B | `continuation_messages(nonce, X + "\n\n" + Y)` | ≈ ⌊len(BOS+system+X)/64⌋·64 | 0 |
| C | B repeated verbatim | ≈ all of B | ≈ all of B |
| D | `continuation_messages(nonce, X + "\n\n" + Y + "\n\n" + Z)`, sent ≥ 10 s after C | ≈ B's prefix | 0 |

Decision rule: if B's hit is < 50% of the token-prefix prediction, the 96% full-history hit rate is
not achievable with the current prompt layout. **Stop**, and do not run the main experiment until the
supervisor approves either reporting this as a finding or a layout change (which would be a method change).

**Step 2: smoke test (`--limit 1 --runs 1`, ≈ US$0.05).** Accept if, per strategy:
(a) the logged hit rate lies within [conservative − 5 pp, optimistic + 5 pp];
(b) the logged `hit + miss` differs from the offline exact count by a constant within ±10 tokens per call
(otherwise the served tokenizer/template differs: record it and rerun the offline simulation with the
right tokenizer); (c) `errors.jsonl` is empty.

**Step 3: pilot, then full run.** Recompute the budget projection with the measured hit rates and
verified prices before approving the full run.

## 6. Threats to validity identified offline

1. **Partial-prefix caching is load-bearing.** Every prompt ends with the instruction inside the same
   user message, so under whole-message or whole-request caching full history gets 0% hits.
2. **The price ratio decides the ranking.** It is cheapest only when r_hit is below a threshold
   that is close to commonly published cache discounts.
3. Rolling-window budget excludes headers and role prefixes (≤ 1.2% overshoot).
4. Some sampled questions contain sessions timestamped after the question (by less than one day). They are
   identical for every strategy. Excluding them would change the method and needs approval.
5. Simulated output lengths and summaries are synthetic, so running-summary prompt sizes are approximate.
6. The local tokenizer (DeepSeek-V3) may differ from the served model's.
