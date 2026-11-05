# The Cost of Remembering

**Cost-aware evaluation of memory strategies for long-horizon LLM agents**

MSCS thesis experiment code · Bilal Ghafoor · UET Lahore

LLM agents resend their growing conversation history on every call. Memory strategies such as
truncation, summarisation and retrieval are usually judged by how many *tokens* they save — but
providers bill in *dollars*, and cached input tokens cost a small fraction of uncached ones. This
repository measures four memory strategies on the LongMemEval benchmark under DeepSeek's real
prompt-cache billing, using **cost per correct answer** as the primary metric.

> **Headline (simulated, free dry run):** full history sends ~8× more input tokens than any other
> strategy, yet with prefix caching it is the *cheapest* per question — and without caching it is
> the most expensive. Token savings and dollar savings point in opposite directions.
>
> **Caveat (offline validation):** this ranking depends on partial-prefix caching and on the
> hit/miss price ratio; it reverses under the conservative cache scenario and at a 1:10 price ratio.
> See [Offline validation](#offline-validation-no-api-budget) and `reports/offline_readiness.md`.

---

## Contents

- [Research question](#research-question)
- [The four strategies](#the-four-strategies)
- [How the experiment works](#how-the-experiment-works)
- [Quick start (free, ~1 minute)](#quick-start-free-1-minute)
- [Offline validation (no API budget)](#offline-validation-no-api-budget)
- [Full pipeline](#full-pipeline)
- [Budget](#budget)
- [Outputs](#outputs)
- [Simulator results](#simulator-results)
- [Design decisions](#design-decisions)
- [Repository layout](#repository-layout)
- [Configuration](#configuration)
- [Reproducibility](#reproducibility)
- [Limitations](#limitations)
- [Data and citation](#data-and-citation)

---

## Research question

Do memory strategies that reduce the number of tokens sent to an LLM also reduce what it actually
costs to get a correct answer, once real provider caching is billed?

## The four strategies

Each strategy only decides **what text the model sees**. Model, prompt layout, call schedule and
settings are identical for all four (`src/cor/strategies.py`).

| Strategy | Family | Context the model sees | Prefix-cache behaviour |
| --- | --- | --- | --- |
| `full_history` | No management (baseline) | Every session so far, in date order | Only appends → ~96% cache hits |
| `rolling_window` | Truncation | Most recent turns that fit in 8,000 tokens | Window slides → start changes → ~0 hits |
| `running_summary` | Compression | Summary rewritten after each session + current session | Summary changes → ~0 hits |
| `bm25` | Retrieval | Top-10 most similar earlier turns + current session | Different turns each call → ~0 hits |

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

### 2. Free dry run

```bash
python scripts/run.py --mode sim --sample pilot --out experiments/pilot_sim
python scripts/analyze.py --out experiments/pilot_sim --fake-labels
```

10 questions × 4 strategies × 3 runs, ~11 minutes, no API calls.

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
| Smoke test (`--limit 1 --runs 1`) | 4 | 0.05 |
| Pilot, 1 run | 40 | 1.75 |
| Pilot, 3 runs | 120 | 5.30 |
| Full experiment (120 × 4 × 3) | 1,440 | 63 |
| GPT-4o judge | ~1,500 judgments | a few dollars |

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

Free dry run: 10 pilot questions × 3 runs, simulated prefix caching. **Not final results** —
these validate the pipeline and the cost projection before the paid run.

| Strategy | Input tokens / question | Cache hit rate | Cost with cache (US$) | Cost without cache (US$) |
| --- | --- | --- | --- | --- |
| `full_history` | 2,582,000 | 95.8% | 0.023 | 0.363 |
| `bm25` | 325,700 | 4.1% | 0.045 | 0.047 |
| `rolling_window` | 364,200 | 6.9% | 0.049 | 0.052 |
| `running_summary` | 312,100 | ~0% | 0.058 | 0.058 |

Measured dataset size: ~48.8 sessions and ~105,000 history tokens per question (from 20 sampled
questions).

**Sensitivity check:** halving the rolling window from 8,000 to 4,000 tokens cut its cost by
~46% (1 question, simulator), confirming that without cache hits cost scales with tokens sent.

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
  strategies.py        the four memory strategies
  client.py            DeepSeek client + free prefix-cache simulator
  runner.py            chronological replay of one unit, JSONL logging
  cachesim.py          offline: scenario cache simulator, exact chat-template tokens (wraps SimClient)
  costs.py             offline: cost formulas and break-even thresholds
  audit.py             offline: sample-integrity and input-comparability audits
scripts/
  prepare_data.py      step 1: data + samples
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
| `model` | `deepseek-chat` | DeepSeek model name — verify before paid runs |
| `prices_per_million` | hit 0.0028, miss 0.14, output 0.28 | US$ per 1M tokens |
| `tokenizer` | `deepseek-ai/DeepSeek-V3` | Used only for window and summary limits |
| `seed` | 2026 | Sampling seed |
| `sample.per_type` / `pilot_size` | 20 / 10 | 120 main questions, 10 pilot |
| `runs` | 3 | Repeats per (question, strategy) |
| `workers` | 6 | Parallel units |
| `temperature` | 0 | Sampling temperature |
| `strategies.rolling_window.window_tokens` | 8000 | Window size |
| `strategies.running_summary.max_summary_tokens` | 1500 | Summary cap |
| `strategies.bm25.top_k` | 10 | Retrieved turns |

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

- One provider and model: results reflect DeepSeek's prices and cache policy.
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

---

**Author:** Bilal Ghafoor — MSCS, University of Engineering and Technology (UET), Lahore.
