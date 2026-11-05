# Offline readiness report

> **No paid API was called to produce this report.** Cost and cache figures are **SIMULATED** (offline prefix-cache simulator, exact local token counts, assumed prices). **No accuracy was measured**; the only accuracy-related quantities are break-even *thresholds*. Generated 2026-11-05 15:49 from commit `11e7adf` by `scripts/offline_readiness.py`.

Primary simulation sample: **main** (120 questions × 4 strategies × 1 run). Prices in `config/config.yaml`: {'hit': 0.0028, 'miss': 0.14, 'output': 0.28} US$/1M tokens.

## 1. Readiness checklist

| Item                                                      | Status                                       | Evidence                                                                                                              |
|:----------------------------------------------------------|:---------------------------------------------|:----------------------------------------------------------------------------------------------------------------------|
| Fixed research sample intact & reproducible from seed     | PASS                                         | 9/9 checks; SHA-256 `ea4203d2be9854ba…`; never modified                                                               |
| Strategies receive comparable chronological inputs        | PASS                                         | 130 questions × 4 strategies; 0 future leaks; identical session order & call schedule                                 |
| Exact token accounting (chat template, token-id prefixes) | PASS                                         | legacy simulator differs by -0.033% (-5 tokens/call); hit counts differ by ≤1 block in 3.8% of calls                  |
| Cache-simulator invariants                                | PASS                                         | 54/54 passed                                                                                                          |
| Run nonce isolates units (persistence across runs)        | PASS                                         | shared global cache gives exactly the per-unit hits                                                                   |
| Unit tests                                                | PASS                                         | 72 passed in 28.59s                                                                                                   |
| Headline 'full history is cheapest with caching'          | WARN                                         | holds in baseline (rank 1) but rank 4 in conservative; needs r_hit < 0.082 (config: 0.020) and partial-prefix caching |
| API prices current                                        | BLOCKED (needs manual check of pricing page) | config hit:miss = 1:50; verify — this ratio decides the ranking                                                       |
| Provider prefix-matching & persistence behaviour          | BLOCKED (needs paid pilot)                   | cache probe protocol in docs/offline_validation_plan.md                                                               |
| Served model ↔ local tokenizer/template match             | BLOCKED (needs paid pilot)                   | compare logged prompt_tokens with offline counts on pilot                                                             |
| Accuracy / cost per correct answer                        | NOT MEASURED                                 | requires paid generation + GPT-4o judge; no accuracy is reported here                                                 |
| Any paid run / change to sample                           | NEEDS APPROVAL                               | nothing was billed; sample untouched                                                                                  |

**Verdict.** The pipeline, sample and accounting pass every offline check and are ready for a paid *pilot* once approved. The thesis headline is NOT yet supported: under plausible but unverified cache and price assumptions the cost ranking reverses, so the pilot must measure cache behaviour before the full run is worth paying for (§7).

## 2. Simulated cost per question — SIMULATED

Scenarios differ only in cache assumptions (`config/sim_scenarios.yaml`); output tokens are the original simulator's fixed values in every scenario. CI = 95% bootstrap over questions (sampling variation of the simulated cost only).

| scenario                  | strategy        |   input_tokens_per_q |   cache_hit_rate_% |   cost_cache_per_q_$ |   cost_cache_ci95_low_$ |   cost_cache_ci95_high_$ |   cost_nocache_per_q_$ |   rank_cache |
|:--------------------------|:----------------|---------------------:|-------------------:|---------------------:|------------------------:|-------------------------:|-----------------------:|-------------:|
| optimistic                | bm25            |              329,686 |             7.2708 |               0.0442 |                  0.0435 |                   0.045  |                 0.0475 |            2 |
| optimistic                | full_history    |            2,668,694 |            95.9743 |               0.0236 |                  0.0234 |                   0.0237 |                 0.375  |            1 |
| optimistic                | rolling_window  |              373,376 |             6.8551 |               0.0501 |                  0.0494 |                   0.0508 |                 0.0536 |            3 |
| optimistic                | running_summary |              313,811 |             0.0163 |               0.0587 |                  0.0582 |                   0.0591 |                 0.0587 |            4 |
| baseline                  | bm25            |              329,686 |             4.0438 |               0.0457 |                  0.0449 |                   0.0465 |                 0.0475 |            2 |
| baseline                  | full_history    |            2,668,694 |            95.9743 |               0.0236 |                  0.0234 |                   0.0237 |                 0.375  |            1 |
| baseline                  | rolling_window  |              373,376 |             6.8551 |               0.0501 |                  0.0494 |                   0.0508 |                 0.0536 |            3 |
| baseline                  | running_summary |              313,811 |             0.0054 |               0.0587 |                  0.0582 |                   0.0591 |                 0.0587 |            4 |
| conservative              | bm25            |              329,686 |             2.8002 |               0.0462 |                  0.0456 |                   0.0471 |                 0.0475 |            1 |
| conservative              | full_history    |            2,668,694 |            82.8467 |               0.0716 |                  0.0709 |                   0.0723 |                 0.375  |            4 |
| conservative              | rolling_window  |              373,376 |             1.0351 |               0.0531 |                  0.0523 |                   0.0538 |                 0.0536 |            2 |
| conservative              | running_summary |              313,811 |             0.0049 |               0.0587 |                  0.0582 |                   0.0591 |                 0.0587 |            3 |
| legacy_original_simclient | bm25            |              329,930 |             4.121  |               0.0457 |                  0.045  |                   0.0465 |                 0.0475 |            2 |
| legacy_original_simclient | full_history    |            2,668,938 |            95.9764 |               0.0236 |                  0.0234 |                   0.0237 |                 0.375  |            1 |
| legacy_original_simclient | rolling_window  |              373,620 |             6.8583 |               0.0501 |                  0.0494 |                   0.0509 |                 0.0537 |            3 |
| legacy_original_simclient | running_summary |              314,294 |             0.0081 |               0.0587 |                  0.0583 |                   0.0591 |                 0.0587 |            4 |

Cheapest per question: optimistic → **full_history**; baseline → **full_history**; conservative → **bm25**.

## 3. Assumption tests (falsification checks) — SIMULATED

| scenario              | strategy        |   cache_hit_rate_% |   cost_cache_per_q_$ |   rank_cache |
|:----------------------|:----------------|-------------------:|---------------------:|-------------:|
| test_build_lag_only   | bm25            |             3.1113 |               0.0461 |            2 |
| test_build_lag_only   | full_history    |            92.0519 |               0.0379 |            1 |
| test_build_lag_only   | rolling_window  |             1.1502 |               0.053  |            3 |
| test_build_lag_only   | running_summary |             0.0054 |               0.0587 |            4 |
| test_message_boundary | bm25            |             0      |               0.0475 |            1 |
| test_message_boundary | full_history    |             0      |               0.375  |            4 |
| test_message_boundary | rolling_window  |             0      |               0.0536 |            2 |
| test_message_boundary | running_summary |             0      |               0.0587 |            3 |
| test_request_prefix   | bm25            |             0      |               0.0475 |            1 |
| test_request_prefix   | full_history    |             0      |               0.375  |            4 |
| test_request_prefix   | rolling_window  |             0      |               0.0536 |            2 |
| test_request_prefix   | running_summary |             0      |               0.0587 |            3 |
| test_block_256        | bm25            |             3.3564 |               0.046  |            2 |
| test_block_256        | full_history    |            95.8027 |               0.0242 |            1 |
| test_block_256        | rolling_window  |             6.5381 |               0.0503 |            3 |
| test_block_256        | running_summary |             0.0054 |               0.0587 |            4 |
| test_global_scope     | bm25            |             4.0438 |               0.0457 |            2 |
| test_global_scope     | full_history    |            95.9743 |               0.0236 |            1 |
| test_global_scope     | rolling_window  |             6.8551 |               0.0501 |            3 |
| test_global_scope     | running_summary |             0.0054 |               0.0587 |            4 |

* **Partial-prefix reuse is the load-bearing assumption.** If the provider reused only whole messages or whole earlier requests, full history's hit rate would be 0.0% / 0.0%: every prompt ends with the fixed instruction inside the same user message, so no earlier request is a prefix of the next.
* Cache-construction delay alone (previous prompt not yet cached) lowers full history's hit rate to 92.1%; adding a 10% best-effort lookup failure (conservative) gives 82.8%.
* Block size (64 vs 256 tokens) barely matters; the global-scope test equals baseline, confirming the run nonce prevents cross-run cache reuse.

## 4. Price sensitivity — SIMULATED

Rankings depend only on r_hit = hit/miss price and r_out = output/miss price. The configured r_hit is **0.020** (1:50).

Break-even r_hit* (full history cheaper than **every** alternative iff r_hit < r_hit*; r_out = 1.5):

| scenario     | r_hit*                                                 |
|:-------------|:-------------------------------------------------------|
| optimistic   | 0.0781                                                 |
| baseline     | 0.0820                                                 |
| conservative | never — loses even if cached tokens were free (-0.062) |

Full-history cache hit rate needed to be cheapest (baseline scenario):

| preset                      | break-even hit rate          |
|:----------------------------|:-----------------------------|
| config_yaml                 | 0.8993                       |
| ref_hit_10pct_unverified    | 0.9788                       |
| ref_v3_early2025_unverified | unreachable (> 100%) (1.188) |
| illustrative_hit_50pct      | unreachable (> 100%) (1.758) |
| no_cache_discount           | n/a (no cache discount)      |

Simulated baseline hit rate: 95.97%. Details: `reports/offline/main/cost_sensitivity_SIMULATED.md`.

## 5. Projected cost of the full paid experiment — SIMULATED

360 question-runs × 4 strategies, generation only (judge not included). Presets are assumptions.

| preset                      |   optimistic |   baseline |   conservative |
|:----------------------------|-------------:|-----------:|---------------:|
| config_yaml                 |        63.55 |      64.08 |          82.66 |
| illustrative_hit_50pct      |       953.38 |     955.31 |        1023.02 |
| no_cache_discount           |       381.64 |     381.64 |         381.64 |
| ref_hit_10pct_unverified    |       144.78 |     145.75 |         179.88 |
| ref_v3_early2025_unverified |       196.8  |     197.57 |         224.65 |

## 6. Validity notes found offline

* **Rolling-window budget counts turn content only.** Rendered windows exceed 8,000 tokens in 130/130 questions (max 8,094) because session headers and `User:`/`Assistant:` prefixes are not counted. Report the window as '8,000 content tokens' or accept ≤1.2% overshoot.
* **Raw haystacks are not chronological** in 44 of 130 sampled questions; `build_sessions` sorts them (verified). 21 have tied timestamps, kept in dataset order by a stable sort (identical for all strategies).
* **15 sampled questions contain sessions dated after the question** (by at most 0.90 days). They are replayed for every strategy alike, so comparability holds, but disclose it. Excluding them would change the method and needs approval.
* Legacy simulator counted `<|role|>` markers instead of the real chat template: -5 tokens per call (-0.033% overall). Negligible, but the exact counts are now available.
* Simulated output lengths are fixed caps (continuation 100, answer 30, summary 1,000 tokens) and simulated summaries are text fragments, not real summaries. Running-summary prompt sizes are therefore approximate.
* The local tokenizer is DeepSeek-V3's; if the served model uses a different tokenizer or template, absolute token counts shift (billing itself comes from provider usage fields and is unaffected).

## 7. What only a paid pilot can establish (requires approval)

See `docs/offline_validation_plan.md` §5 for the pre-registered protocol and decision rules. In short:

1. Verify current prices on the provider's page (free) and rerun `cost_sensitivity.py --hit … --miss … --output …`.
2. Cache probe (≈4 calls, well under US$0.01): distinguishes token-prefix from message/request-boundary reuse.
3. Smoke test `--limit 1 --runs 1`: compare logged hit rates per strategy with the scenario band in §2, and logged prompt tokens with the offline exact counts.
4. Only then the pilot and the full run; accuracy and cost per correct answer exist only after the judge.

## 8. Provenance

* commit `11e7adf`; sample `data/sample_ids.json` SHA-256 `ea4203d2be9854ba6940ec0a9bc2ccffe6db7fe73993a4d264e6a6fa41038d78`; dataset SHA-256 `d6f21ea9d60a0d56f34a05b609c79c88a451d2ae03597821ea3d5a9678c3a442`
* tests: 72 passed in 28.59s
* simulation `main`: 120 questions, finished 2026-11-05 15:48:03, commit `11e7adf` (dirty tree)
* simulation `pilot`: 10 questions, finished 2026-11-05 15:25:49, commit `11e7adf` (dirty tree)
* reproduce: `python scripts/audit_inputs.py && python scripts/simulate_scenarios.py --sample main && python scripts/cost_sensitivity.py --sample main && python scripts/offline_readiness.py`
