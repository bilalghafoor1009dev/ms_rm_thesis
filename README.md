# The Cost of Remembering

**How prompt-cache billing changes the cost ranking of memory strategies in LLM agents**

Code, data pipeline and results for an MSCS thesis study by Bilal Abdul Ghafoor, University of
Engineering and Technology (UET), Lahore.

LLM agents resend their growing conversation history on every call. Memory strategies such as
sliding windows, summarisation and retrieval are usually judged by how many *tokens* they save,
but providers bill in *dollars*, and with prompt caching a reused prompt prefix costs a small
fraction of new input. This repository replays seven memory strategies over 120 multi-session
histories from the LongMemEval benchmark and estimates what each would cost under DeepSeek's
prefix caching, other price levels and the billing models of four providers.

> **Status: simulation study.** All costs come from a token-exact simulation of prefix caching,
> not from measured bills, and no answer accuracy is measured yet. Model replies in the simulator
> are placeholders. See [What is and isn't measured](#what-is-and-isnt-measured).

### Main findings (simulated)

- At DeepSeek's current prices (a cached token costs 2% of an uncached one), full history sends
  5–13× more tokens than any other strategy yet is the **cheapest** per conversation
  (US$0.027) when the cache persists between sessions.
- That advantage is fragile. It is lost when more than about 1.6% of cache lookups fail, when the
  hit/miss price ratio is above about 3.5%, or when every session starts with a cold cache.
- On the benchmark's own session gaps, with one call per session, the cache must last about 8 days
  with 64-token cache units and about 12 days with 1,024-token units. With 2,112-token units, the
  size measured on a real endpoint, full history is never the cheapest.
- At DeepSeek's earlier launch price, and under the Anthropic, OpenAI and Google billing models,
  full history is never the cheapest strategy.
- A sliding window that moves only every five sessions roughly halves the window's cost.
- Only full history keeps the answer in the prompt for every question. Retrieval keeps it for
  68–78% of questions and an 8,000-token sliding window for 6% (evidence check below).

---

## Contents

- [Research question](#research-question)
- [The seven strategies](#the-seven-strategies)
- [How the experiment works](#how-the-experiment-works)
- [Getting the data](#getting-the-data)
- [Quick start (free, ~1 minute)](#quick-start-free-1-minute)
- [Reproducing the paper's results (free)](#reproducing-the-papers-results-free)
- [Offline validation (no API budget)](#offline-validation-no-api-budget)
- [Full pipeline](#full-pipeline)
- [Budget](#budget)
- [Outputs](#outputs)
- [Simulator results](#simulator-results)
- [What is and isn't measured](#what-is-and-isnt-measured)
- [Design decisions](#design-decisions)
- [Repository layout](#repository-layout)
- [Configuration](#configuration)
- [Reproducibility](#reproducibility)
- [Limitations](#limitations)
- [Data and citation](#data-and-citation)
- [Licence](#licence)

---

## Research question

Do memory strategies that reduce the number of tokens sent to an LLM also reduce what it actually
costs to get a correct answer, once real provider caching is billed?

## The seven strategies

Each strategy only decides **what text the model sees**. Model, prompt layout, call schedule and
settings are identical for all seven (`src/cor/strategies.py`).

| Strategy | Family | Context the model sees | Prefix-cache behaviour |
| --- | --- | --- | --- |
| `full_history` | No management (baseline) | Every session so far, in date order | Only appends → ~96% cache hits |
| `rolling_window` | Sliding window | Most recent turns that fit in 8,000 tokens | Window slides → start changes → ~7% hits |
| `periodic_summary` | Periodic summarisation | Summary rewritten every 5 sessions + the sessions since that rewrite | Start is stable for 5 sessions → ~52% hits |
| `running_summary` | Incremental summarisation | Summary rewritten after each session + current session | Summary changes → ~0 hits |
| `bm25` | Sparse retrieval | Top-10 past turns by BM25 keyword score + current session | Different turns each call → ~4% hits |
| `dense` | Dense vector retrieval | Top-10 past turns by embedding cosine similarity + current session | Different turns each call → ~2% hits |
| `hybrid` | Hybrid retrieval | Top-10 past turns from BM25 and dense rankings fused with reciprocal rank fusion (k = 60) + current session | Different turns each call → ~3% hits |

Hit rates are from the simulated pilot (baseline cache scenario), not measurements.

The first four to be built (`full_history`, `rolling_window`, `running_summary`, `bm25`) are the
ones in the research proposal; `periodic_summary`, `dense` and `hybrid` were added later so that
every major family has both of its common variants. The original four produce byte-identical
prompts before and after that change.

**Dense and hybrid use a local embedding model** (`BAAI/bge-small-en-v1.5`, run with ONNX through
`fastembed`; no PyTorch, no API, no per-token cost). Each turn is embedded once and stored in
`data/.cache/embeddings`. The query for a session is the mean of that session's turn vectors; the
query for the final question is the embedded question. Turns longer than the model's 512-token
limit are truncated for embedding only (the full turn is still shown to the LLM when retrieved).
Embedding compute is not part of the billed LLM cost and is reported separately.

## How the experiment works

Each LongMemEval_S question comes with ~49 earlier chat sessions (~105k tokens) and one final
question. The runner replays the sessions in chronological order, as an agent living through
them would:

```
for each (question, strategy, run):                 # one "unit"
    for each session, oldest first:
        context = strategy.context_for_session(i)
        call model: "write the next reply"            # kind = continuation
        running_summary only: call model to update the summary   # kind = summary
    call model with the final question → save answer  # kind = answer
every call logs provider-reported cache-hit, cache-miss and output tokens
```

Answers are graded by LongMemEval's official GPT-4o judge, with a 10% hand-checked sample
(Cohen's κ). Costs are computed in analysis from the logged token counts.

---

## Getting the data

The benchmark data is **not** included in this repository. It is the cleaned LongMemEval_S
release by Wu et al., published on Hugging Face as
[`xiaowu0162/longmemeval-cleaned`](https://huggingface.co/datasets/xiaowu0162/longmemeval-cleaned)
(about 280 MB).

**Automatic (recommended):**

```bash
python scripts/prepare_data.py
```

This downloads `longmemeval_s_cleaned.json` into `data/`, prints dataset statistics and checks
the committed sample in `data/sample_ids.json`.

**Manual:** download `longmemeval_s_cleaned.json` from the Hugging Face page above and save it as
`data/longmemeval_s_cleaned.json`. With the Hugging Face CLI:

```bash
huggingface-cli download xiaowu0162/longmemeval-cleaned longmemeval_s_cleaned.json \
  --repo-type dataset --local-dir data
```

The first run also downloads the DeepSeek tokenizer (`deepseek-ai/DeepSeek-V3`, a few MB) and,
for dense and hybrid retrieval, the local embedding model `BAAI/bge-small-en-v1.5` (about 130 MB).
Both are cached after the first use. No API key is needed for any of the free steps.

The 120 main questions (20 per question type) and 10 pilot questions were drawn once with seed
2026. Their IDs are committed in `data/sample_ids.json`, so everyone uses the same sample.

---

## Quick start (free, ~1 minute)

Requires Python 3.11+ (tested on 3.13.2, macOS Intel). No API key and no GPU needed.

```bash
git clone https://github.com/bilalghafoor1009dev/ms_rm_thesis.git cost-of-remembering
cd cost-of-remembering
python3 -m venv .venv
source .venv/bin/activate              # Windows: .venv\Scripts\Activate.ps1
pip install -r requirements.txt

python scripts/prepare_data.py         # downloads LongMemEval_S (cleaned) into data/
python scripts/run.py --mode sim --sample pilot --out experiments/demo --limit 1 --runs 1
python scripts/analyze.py --out experiments/demo --fake-labels
```

`--mode sim` uses a built-in simulator that reproduces DeepSeek's prefix caching locally, so the
whole pipeline runs for free. `--fake-labels` stands in for the judge; **ignore accuracy** in
simulator output — only cost and cache figures are meaningful.

---

## Reproducing the paper's results (free)

All simulated results reported in the paper are in `reports/v14/` and can be regenerated without any
API key. The measurements on free endpoints (`nvidia_validation/`, `accuracy_pilot_free/`) need free
keys; their raw call logs are not in the repository. (`reports/offline7/` holds the results of earlier
versions of the paper, with 1,000-token summaries.) After [getting the data](#getting-the-data) and
`pip install -r requirements.txt -r requirements-dev.txt`:

```bash
pytest
python scripts/audit_inputs.py --samples main pilot --report-dir reports/v14/audit
python scripts/embed_turns.py --sample main              # once, for dense / hybrid (~2 h on a laptop CPU)
python scripts/simulate_scenarios.py --sample main --out experiments/v14/main --report-dir reports/v14/main
python scripts/cost_sensitivity.py --sample main --report-dir reports/v14/main
# the same command with --scenarios config/sim_scenarios_{interval,block2112,lifetime}.yaml, and
python scripts/simulate_scenarios.py --sample main --layout chat --scenarios config/sim_scenarios_layout.yaml \
  --out experiments/v14/chat_layout --report-dir reports/v14/chat_layout
python scripts/simulate_turn_level.py --sample main --out experiments/v14/turnlevel --report-dir reports/v14/turnlevel_main \
  --session-level reports/v14/main/scenario_summary_SIMULATED.csv --session-calls experiments/v14/main/calls_SIMULATED.csv
python scripts/lifetime_turn_level.py --session-calls experiments/v14/main/calls_SIMULATED.csv \
  --turn-calls experiments/v14/turnlevel/calls_SIMULATED.csv --check-calls experiments/v14/lifetime/calls_SIMULATED.csv \
  --report-dir reports/v14/lifetime
python scripts/evidence_check.py --sample main --report-dir reports/v14/evidence
python scripts/paired_tests.py --reports reports/v14
python scripts/lifetime_alternatives.py   # other settings (top-k, windows) by cache lifetime
python scripts/lifetime_units.py          # the same lifetimes with 64, 1,024 and 2,112-token cache units
```

A change that affects only some strategies needs only those to be simulated again;
`scripts/merge_strategies.py` then merges the call logs. The v14 summary strategies were rerun this way.

| Folder in `reports/v14/` | Contents |
| --- | --- |
| `main/` | Main design: cost, cache-hit rate and break-even thresholds per strategy and cache scenario |
| `lifetime/` | Cache lifetimes from 5 minutes to 14 days on the benchmark's timestamps, both call patterns, and provider prices at their documented lifetimes |
| `chat_layout/` | Main design with every past turn as its own chat message |
| `interval/`, `block2112/` | Cache units every 1,024, 4,096 and 2,112 tokens instead of 64 |
| `turnlevel_main/` | One call per user turn, with a warm cache and with an empty cache at each session |
| `sensitivity/` | Summary length, window size, rewrite interval, number of retrieved turns |
| `evidence/`, `evidence_topk_*/`, `evidence_pilot/` | Share of questions whose evidence turns are still in the answer-time prompt |
| `variants/` | Cache-friendly layouts: window moved every 5 sessions, retrieved turns placed last |
| `audit/`, `paired/` | Input audits, paired bootstrap comparisons, same-day chronology check |
| `nvidia_validation/`, `accuracy_pilot_free/` | Measured on free endpoints, 10 pilot questions |

Every file whose numbers come from the simulator is labelled `SIMULATED`. The paper itself is
built from these reports by `docs/paper/build.js` (see `docs/paper/README.md`); the paper text is
not included in this repository.

---

## Offline validation (no API budget)

Everything here is free and offline. It wraps the original code without changing it. Outputs are
labelled **SIMULATED** and contain **no accuracy**. Plan, acceptance criteria and the pre-registered
paid-pilot protocol: [`docs/offline_validation_plan.md`](docs/offline_validation_plan.md).
Current results: [`reports/offline_readiness.md`](reports/offline_readiness.md).

```bash
pip install -r requirements-dev.txt                    # adds pytest + jinja2 (chat template)
pytest                                                  # unit tests
python scripts/audit_inputs.py                          # sample integrity + chronology/comparability audit
python scripts/simulate_scenarios.py --sample main      # conservative / baseline / optimistic cache + assumption tests
python scripts/simulate_scenarios.py --sample main --out experiments/offline_main7 --report-dir reports/offline7/main --from-calls   # re-price after a price change (no re-simulation)
python scripts/cost_sensitivity.py --sample main        # price presets, ratio grid, break-even thresholds
python scripts/cost_sensitivity.py --sample main --hit 0.028 --miss 0.28 --output 0.42   # your own prices
python scripts/offline_readiness.py                     # writes reports/offline_readiness.md
```

| Scenario file | Purpose |
| --- | --- |
| `config/sim_scenarios.yaml` | Cache assumptions: prefix-matching mode, lookback, construction lag, best-effort failure, block size, scope |
| `config/price_scenarios.yaml` | Price presets (all assumptions, verify before quoting) and the hit/miss and output/miss ratio grid |

---

## Full pipeline

### 0. One-time setup

```bash
cp .env.example .env                   # Windows: copy .env.example .env
# edit .env: DEEPSEEK_API_KEY=...  and  OPENAI_API_KEY=... (for the judge)
git clone https://github.com/xiaowu0162/LongMemEval ../LongMemEval   # official judge
```

### 1. Data (free)

```bash
python scripts/prepare_data.py
```

Downloads `longmemeval_s_cleaned.json`, prints dataset statistics and writes
`data/sample_ids.json`: 120 main questions (20 × 6 question types) and 10 separate pilot
questions, drawn with fixed seed 2026. `sample_ids.json` is committed — it is part of the method.

### 1b. Embeddings for dense / hybrid (free, local, one time)

```bash
python scripts/embed_turns.py --sample pilot     # ~10 min on a laptop CPU
python scripts/embed_turns.py --sample main      # ~2 hours the first time; resumable
```

Skip this if you run without `dense` and `hybrid`. If you skip it and run them anyway, the vectors
are computed during the run instead (same result, slower first run).

### 2. Free dry run

```bash
python scripts/run.py --mode sim --sample pilot --out experiments/pilot_sim
python scripts/analyze.py --out experiments/pilot_sim --fake-labels
```

10 questions × 7 strategies × 3 runs, no API calls.

### 2b. Accuracy on a free tier (optional)

Accuracy can be measured separately from cost. The per-session continuation calls exist only to
measure what memory costs on every turn; their replies are never added to the history, so the
summaries and the final answer prompt are identical without them (enforced by a unit test).
`--accuracy-only` skips them: about 64 requests and ~0.4M input tokens per question for all seven
strategies, instead of ~390 requests and ~4.5M tokens.

```bash
# .env: FREE_API_KEY=...   and check model / base_url / rate limit in config/free_tier.yaml
python scripts/run.py --mode real --accuracy-only --sample pilot --config config/free_tier.yaml \
  --out experiments/pilot_acc
python scripts/judge.py --out experiments/pilot_acc --config config/free_tier.yaml
python scripts/analyze.py --out experiments/pilot_acc --cost-from experiments/pilot_sim7
```

`judge.py` uses the official LongMemEval judge prompts with the configured model instead of
GPT-4o. `--cost-from` joins the measured accuracy with cost from another run (here the simulated
one), and the report is labelled accordingly. Both runs are resumable, so a daily request cap only
means re-running the same command the next day.

**What this does and does not give you:** accuracy measured on a free model is real accuracy for
that model, not for `deepseek-chat`; and cost per correct answer built from it mixes a measured
numerator from one model with simulated cost for another. Report it as such.

### 3. Paid pilot

Before paying, confirm on [DeepSeek's pricing page](https://platform.deepseek.com/api-docs/quick_start/pricing)
the exact model name, prices and context window (full history needs ≥ ~110k tokens), and update
`config/config.yaml` if needed.

```bash
python scripts/run.py --mode real --sample pilot --out experiments/pilot_real --limit 1 --runs 1   # ~$0.05 smoke test
python scripts/run.py --mode real --sample pilot --out experiments/pilot_real --runs 1             # ~$1.75
python scripts/export_for_judge.py --out experiments/pilot_real   # prints the judge commands
# run the printed commands inside ../LongMemEval/src/evaluation
python scripts/analyze.py --out experiments/pilot_real
```

Check: full-history hit rate near the simulated ~95%, `errors.jsonl` empty, sensible answers in
`answers.jsonl`.

### 4. Full experiment

```bash
python scripts/run.py --mode real --sample main --out experiments/main
```

The runner asks you to type `yes` before any billed call. It is **resumable**: if it stops, run the
same command again — finished units are skipped, and partial attempts are excluded from analysis
(their cost is reported separately as "wasted").

### 5. Judge, manual check, analysis

```bash
python scripts/export_for_judge.py --out experiments/main
# run the printed judge commands
python scripts/manual_check.py --out experiments/main --export   # label human_correct (1/0)
python scripts/manual_check.py --out experiments/main --score    # agreement + Cohen's kappa
python scripts/analyze.py --out experiments/main
```

### Useful `run.py` options

| Option | Purpose |
| --- | --- |
| `--mode sim` / `real` | Free simulator, or the paid DeepSeek API |
| `--sample pilot` / `main` | 10 pilot questions, or 120 main questions |
| `--limit N` | Only the first N questions |
| `--runs N` | Repeats per question (default 3) |
| `--strategies a b` | Run only the named strategies |
| `--config path.yaml` | Use another settings file (e.g. `config/window_4000.yaml`) |
| `--workers N` | Units in parallel (default 6) |
| `--yes` | Skip the billing confirmation |

---

## Budget

Estimated from the simulator at the prices in `config/config.yaml`.

| Run | Units | Approx. cost (US$) |
| --- | --- | --- |
| Smoke test (`--limit 1 --runs 1`) | 7 | 0.30 |
| Pilot, 1 run | 70 | 2.80 |
| Pilot, 3 runs | 210 | 8.50 |
| Full experiment (120 × 7 × 3) | 2,520 | ~101 (baseline cache) to ~125 (conservative cache) |
| Full experiment, original four strategies only | 1,440 | ~64 |
| GPT-4o judge | ~2,600 judgments | a few dollars |

---

## Outputs

Each run folder `experiments/<name>/` contains:

| File | Contents |
| --- | --- |
| `calls.jsonl` | One line per model call: strategy, kind, session, hit / miss / output tokens, latency, model |
| `answers.jsonl` | Final answer per (question, strategy, run) |
| `meta.jsonl` | Start time, full config, Python version, git commit |
| `errors.jsonl` | Failed units, if any |
| `judge/` | Judge input and output files |
| `results/results.md` | Table 3 and McNemar tests |
| `results/summary.csv` | Per-strategy accuracy, cost with / without cache, hit rate, cost per correct, ranks |
| `results/per_type.csv` | The same, split by the 6 question types |
| `results/mcnemar.csv` | Pairwise exact McNemar tests, Holm-corrected |
| `results/bootstrap.csv` | 95% bootstrap CIs for cost per correct, and ratios to full history |
| `results/pareto.png` | Accuracy vs cost, without and with caching |

---

## Simulator results

Free simulation: 120 main questions × 7 strategies, simulated prefix caching, baseline cache
scenario (`reports/offline7/main/scenario_summary_SIMULATED.csv`). These are the results reported
in the paper. Prices: DeepSeek V4.1-Flash off-peak list price (US$0.003 hit /
0.15 miss / 0.60 output per 1M tokens, api-docs.deepseek.com, checked 2026-11-27). No accuracy is measured here.

| Strategy | Input tokens / question | Cache hit rate | Cost with cache (US$) | Cost without cache (US$) |
| --- | --- | --- | --- | --- |
| `full_history` | 2,668,700 | 96.0% | 0.027 | 0.403 |
| `dense` | 202,200 | 2.0% | 0.033 | 0.033 |
| `periodic_summary` | 471,800 | 51.9% | 0.043 | 0.079 |
| `hybrid` | 303,200 | 3.2% | 0.047 | 0.048 |
| `bm25` | 329,700 | 4.0% | 0.050 | 0.052 |
| `rolling_window` | 373,400 | 6.9% | 0.055 | 0.059 |
| `running_summary` | 313,800 | ~0% | 0.079 | 0.079 |

Under the conservative cache scenario the order changes: `dense` is cheapest (0.033) and
`full_history` is second most expensive (0.078, just below `running_summary`); `periodic_summary` drops to a 28.8% hit rate.
Dense is cheaper than BM25 because the turns it retrieves are shorter, not because of caching.
Per-turn calls with a cold cache at each session are in `reports/offline7/turnlevel_main/`.

Measured dataset size: ~48.8 sessions and ~105,000 history tokens per question (from 20 sampled
questions).

**Sensitivity checks (120 questions):** summary length 500 / 1,500 tokens and window size 4,000 / 16,000
tokens, configs in `config/sensitivity/`, results in `reports/offline7/sensitivity/` (paper Section 4.11).

---

## What is and isn't measured

| Measured exactly | Simulated | Not measured |
| --- | --- | --- |
| Tokens each strategy sends (DeepSeek tokenizer and chat template) | Cache hits and misses (64-token prefix blocks, with conservative / baseline / optimistic assumptions) | Answer accuracy |
| Whether the evidence turns are still in the prompt | Cost under each provider's prices | Real provider bills and cache behaviour |

The scripts for a real run (`--mode real`), the free-tier accuracy run and the LongMemEval judge
are included and tested, but have not been run for the paper. Because the strategies differ in
accuracy, **no strategy is recommended overall**: the paper reports the accuracy ratio each
strategy would need to win on cost per correct answer.

---

## Design decisions

These are deliberate and should be reported in the methodology.

- **Run nonce.** A unique ID is the first line of every unit's system prompt
  (`src/cor/prompts.py`). DeepSeek's cache lasts hours, so without it run 2 would hit run 1's
  cache and strategies could share prefixes, inflating hit rates. Every unit starts cold; caching
  within a unit works normally.
- **One shared prompt layout** for all strategies: `[system: nonce + instructions]
  [user: strategy context + fixed instruction]`.
- **Provider-billed tokens.** Hit and miss counts come from DeepSeek's `usage` fields
  (`prompt_cache_hit_tokens`, `prompt_cache_miss_tokens`), not from local estimates.
- **Raw tokens logged, prices applied in analysis**, so costs can be recomputed if prices change.
  The no-cache cost is a counterfactual from the same calls (all input billed at the miss price).
- **Continuation replies are discarded.** They reproduce an agent's per-turn calls (where cost
  arises) but are never added to history, so every strategy sees identical history.
- **Running summary and BM25 also see the current session** in continuation calls; the final
  answer call sees only memory. Summary updates are separate calls (`kind=summary`) and count
  toward cost.
- **BM25 indexes only earlier sessions** (no future information); retrieved turns are shown in
  chronological order with their session headers.
- **Statistics.** McNemar on per-question majority vote over runs, Holm-corrected across the six
  pairs. Bootstrap (10,000 resamples) over questions, keeping each question's runs together and
  using the same resample for every strategy. A strategy with zero correct answers has undefined
  cost per correct and is reported as NA.
- **Temperature 0, 3 runs**: repeats measure API and cache variation, not sampling randomness.

---

## Repository layout

```
config/
  config.yaml          all settings: model, prices, strategies, sample sizes, simulator
  window_4000.yaml     sensitivity variant: rolling window 4,000 tokens
data/
  sample_ids.json      fixed 120 main + 10 pilot question IDs (committed)
  longmemeval_s_cleaned.json   downloaded by prepare_data.py (not committed)
src/cor/
  data.py              load dataset, draw samples, order and render sessions
  tokens.py            DeepSeek tokenizer for window / summary limits
  prompts.py           shared prompt layout and run nonce
  strategies.py        the seven memory strategies
  embed.py             local embeddings for dense / hybrid, cached on disk
  client.py            DeepSeek client + free prefix-cache simulator
  runner.py            chronological replay of one unit, JSONL logging
  cachesim.py          offline: scenario cache simulator, exact chat-template tokens (wraps SimClient)
  costs.py             offline: cost formulas and break-even thresholds
  audit.py             offline: sample-integrity and input-comparability audits
scripts/
  prepare_data.py      step 1: data + samples
  embed_turns.py       step 1b: embed turns once for dense / hybrid (local, free)
  run.py               step 2: run the experiment (resumable, parallel)
  export_for_judge.py  step 3: answers in LongMemEval judge format
  manual_check.py      step 4: 10% hand check, Cohen's kappa
  analyze.py           step 5: tables, statistics, plot
  audit_inputs.py      offline: sample + chronology audit
  simulate_scenarios.py  offline: cache scenarios on the real prompt stream
  cost_sensitivity.py  offline: price sensitivity
  offline_readiness.py offline: builds reports/offline_readiness.md
config/sim_scenarios.yaml, config/price_scenarios.yaml   offline scenario definitions
docs/offline_validation_plan.md   validation plan + paid-pilot protocol
reports/               offline readiness report and SIMULATED summaries (committed)
tests/                 unit tests (pytest)
experiments/           run outputs (not committed by default)
```

## Configuration

All settings live in `config/config.yaml`:

| Key | Default | Meaning |
| --- | --- | --- |
| `model` | `deepseek-chat` | DeepSeek model name. DeepSeek retired `deepseek-chat` in July 2026; set the current name (e.g. `deepseek-flash`) before any real run |
| `prices_per_million` | hit 0.003, miss 0.15, output 0.60 | US$ per 1M tokens (DeepSeek V4.1-Flash off-peak, checked 2026-11-27) |
| `tokenizer` | `deepseek-ai/DeepSeek-V3` | Used only for window and summary limits |
| `seed` | 2026 | Sampling seed |
| `sample.per_type` / `pilot_size` | 20 / 10 | 120 main questions, 10 pilot |
| `runs` | 3 | Repeats per (question, strategy) |
| `workers` | 6 | Parallel units |
| `temperature` | 0 | Sampling temperature |
| `strategies.rolling_window.window_tokens` | 8000 | Window size |
| `strategies.running_summary.max_summary_tokens` | 1500 | Summary cap |
| `strategies.periodic_summary.every_sessions` | 5 | Sessions between summary rewrites |
| `strategies.bm25.top_k` / `dense.top_k` / `hybrid.top_k` | 10 | Retrieved turns |
| `strategies.hybrid.rrf_k` | 60 | Reciprocal rank fusion constant |
| `embedding.model` | `BAAI/bge-small-en-v1.5` | Local embedding model for dense / hybrid |

For a sensitivity test, copy the file and change one value — never edit `config.yaml` for tests:

```bash
cp config/config.yaml config/window_4000.yaml
sed -i '' 's/window_tokens: 8000/window_tokens: 4000/' config/window_4000.yaml   # macOS
python scripts/run.py --mode sim --sample pilot --out experiments/window_4000 \
  --strategies rolling_window --config config/window_4000.yaml
```

---

## Reproducibility

- Public benchmark, fixed seed, committed sample IDs.
- Every run records its full config and git commit in `meta.jsonl`.
- The free simulator lets anyone check the pipeline and cost projection without an API key.
- PyTorch is **not** required: the model runs on DeepSeek's servers; locally only the tokenizer
  is used. `tokens.py` silences the related `transformers` notices.

## Limitations

- Costs are simulated. The cache model follows DeepSeek's documented prefix caching; other providers are re-priced from the same token counts, not simulated with their own cache rules.
- No accuracy is measured; the evidence check gives only an upper bound and cannot judge summaries.
- One benchmark (LongMemEval_S, ~105k tokens per question).
- Replayed sessions, not a live agent with tools.
- Provider caching is best-effort; hit rates may vary between runs.
- Fixed strategy parameters (window 8,000, summary 1,500, top-k 10), partly addressed by
  sensitivity tests.
- If the served model is DeepSeek V4, the V3 tokenizer may shift window and summary cut points
  slightly (billing is unaffected).
- Summaries longer than 1,500 tokens are truncated.

## Data and citation

Benchmark: **LongMemEval** — Wu et al., *LongMemEval: Benchmarking Chat Assistants on Long-Term
Interactive Memory* (ICLR 2025). Data: the cleaned LongMemEval_S release on Hugging Face
(`xiaowu0162/longmemeval-cleaned`). Judge: the official `evaluate_qa.py` from
[github.com/xiaowu0162/LongMemEval](https://github.com/xiaowu0162/LongMemEval).

If you use this code, please cite it (see `CITATION.cff`):

```
Bilal Abdul Ghafoor. The Cost of Remembering: When Does Full History Become the Cheapest
Memory Strategy for LLM Agents? MSCS thesis code, UET Lahore, 2026.
https://github.com/bilalghafoor1009dev/ms_rm_thesis
```

## Licence

The code is released under the [MIT Licence](LICENSE). The LongMemEval data is not part of this
repository and keeps its own licence; see the dataset page.

---

**Author:** Bilal Abdul Ghafoor (bilalghafoor1010@gmail.com), MSCS, University of Engineering and Technology (UET), Lahore.
