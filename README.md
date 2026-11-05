# The Cost of Remembering — experiment code

Bilal Ghafoor, MSCS UET Lahore. Compares four memory strategies (full history, rolling
window, running summary, BM25) on LongMemEval_S (cleaned) with real DeepSeek prompt-cache billing.
Primary metric: cost per correct answer.

## 0. Setup (once)

```bash
# Windows (PowerShell)                       # macOS / Linux
py -3.11 -m venv .venv                       python3.11 -m venv .venv
.venv\Scripts\Activate.ps1                   source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env                       cp .env.example .env     # then add your keys
git init && git add . && git commit -m "baseline"
```
Also clone the official benchmark next to this folder (for the judge):
`git clone https://github.com/xiaowu0162/LongMemEval` and `pip install -r` its requirements if the judge needs them.

## 1. Data (free)
```bash
python scripts/prepare_data.py
```
Downloads `longmemeval_s_cleaned.json` into `data/`, prints stats (should be ~40 sessions and
~115k tokens per question; check this) and writes `data/sample_ids.json`
(120 main questions = 20 x 6 types, 10 separate pilot questions, fixed seed).
If the Hugging Face download fails, download the file manually into `data/`.
**Commit `sample_ids.json` — it is part of your method.**

## 2. Free dry run with the simulator
```bash
python scripts/run.py --mode sim --sample pilot --out experiments/pilot_sim
python scripts/analyze.py --out experiments/pilot_sim --fake-labels
```
No API calls. The simulator reproduces prefix caching, so `results/results.md` is an automatic
version of your Table 2. Compare it with your hand projection; differences = a bug or a design decision to write down.

## 3. Paid pilot (~US$1-2)
Check model name + prices in `config/config.yaml` against DeepSeek's pricing page today.
```bash
python scripts/run.py --mode real --sample pilot --out experiments/pilot_real --runs 1
python scripts/export_for_judge.py --out experiments/pilot_real   # prints judge commands
# run the printed commands inside LongMemEval/src/evaluation, writing results next to the hypothesis files
python scripts/analyze.py --out experiments/pilot_real
```
Check: full-history cache-hit rate (projected ~95%), no rows in `errors.jsonl`, sensible answers in `answers.jsonl`.

## 4. Full experiment (~US$47 + judge)
```bash
python scripts/run.py --mode real --sample main --out experiments/main
```
Resumable: if it stops, run the same command again; completed units are skipped and
partial attempts are excluded from analysis (their cost is reported as "wasted").

## 5. Judge, manual check, analysis
```bash
python scripts/export_for_judge.py --out experiments/main
# run the official judge commands it prints
python scripts/manual_check.py --out experiments/main --export   # label human_correct in Excel
python scripts/manual_check.py --out experiments/main --score
python scripts/analyze.py --out experiments/main
```
Outputs in `experiments/main/results/`: `results.md` (Table 3), `summary.csv`, `per_type.csv`,
`mcnemar.csv` (Holm-corrected), `bootstrap.csv` (95% CIs), `pareto.png`.

## Design decisions to report in the methodology chapter
- **Run nonce:** each (question, strategy, run) gets a unique ID as the first line of the system
  prompt, so runs and strategies never share cache entries. Caching within a run works normally.
- **Same prompt layout for all strategies:** `[system] [strategy context + fixed instruction]` (src/cor/prompts.py).
- **Running summary and BM25 also see the current session** in continuation calls; the final answer call sees only memory.
- **Summary updates** are separate calls, logged as `kind=summary` and counted in operating cost.
- **BM25** indexes only turns from earlier sessions (no future info); retrieved turns are shown in chronological order.
- **Correctness for McNemar** = majority vote over 3 runs; accuracy is also reported per run.
- Raw token counts are logged, prices applied only in analysis -> costs can be recomputed if prices change.

## Layout
```
config/config.yaml      all settings (model, prices, strategies, sample sizes)
src/cor/                data.py, tokens.py, prompts.py, strategies.py, client.py, runner.py
scripts/                prepare_data.py, run.py, export_for_judge.py, manual_check.py, analyze.py
experiments/<name>/     calls.jsonl (every API call), answers.jsonl, errors.jsonl, meta.jsonl, judge/, results/
```
# ms_rm_thesis
