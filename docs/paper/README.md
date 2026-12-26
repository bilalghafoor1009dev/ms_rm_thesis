# Building the paper

The thesis paper is generated from the SIMULATED reports, so every number in the text comes from the data.

```bash
# 0. inputs added after review (free, no API): cache-friendly layout variants and provider prices
python scripts/simulate_scenarios.py --sample main --strategies rolling_window_periodic bm25_tail dense_tail hybrid_tail \
    --out experiments/offline_main7_variants --report-dir reports/offline7/variants/main
python scripts/simulate_turn_level.py --sample main --strategies rolling_window_periodic bm25_tail dense_tail hybrid_tail \
    --out experiments/offline_main7_turnlevel_variants --report-dir reports/offline7/variants/turnlevel_main \
    --session-level reports/offline7/variants/main/scenario_summary_SIMULATED.csv \
    --session-calls experiments/offline_main7_variants/calls_SIMULATED.csv
python scripts/cost_sensitivity.py --sample main --report-dir reports/offline7/main
python scripts/evidence_check.py --sample main          # is the answer still in the prompt? (no model)
python scripts/simulate_scenarios.py --sample main --scenarios config/sim_scenarios_interval.yaml \
    --out experiments/offline_main7_interval --report-dir reports/offline7/interval
python scripts/paired_tests.py                          # read by paper_data.py from reports/offline7/paired
python scripts/provider_pricing.py --report-dir reports/offline7/providers --turnlevel \
    reports/offline7/turnlevel_main/turnlevel_summary_SIMULATED.csv reports/offline7/variants/turnlevel_main/turnlevel_summary_SIMULATED.csv
# 1. figures + numbers.json (project venv)
python docs/paper/paper_data.py reports/offline7/main reports/offline7/turnlevel_main reports/offline7/audit \
    experiments/offline_main7/calls_SIMULATED.csv build/paper reports/offline7/sensitivity \
    reports/offline7/variants reports/offline7/providers reports/offline7/evidence
# 2. the .docx (needs `npm install docx@9` in docs/paper or a parent folder)
node docs/paper/build.js build/paper docs/Bilal_Ghafoor_Thesis_Paper_Cost_of_Remembering.docx \
    docs/paper/fig1_caching.png <number of passing tests> <embedding minutes>
# 3. PDF
soffice --headless --convert-to pdf --outdir docs docs/Bilal_Ghafoor_Thesis_Paper_Cost_of_Remembering.docx
```

`build.js` checks every claim written in prose against the data and exits with code 2 ("CLAIM CHECK FAILED") if the data disagree.

## Citations

Cite with keys, e.g. `[@lme]` or `[@gautam,@mishra]`; the keys are defined in `REFS` at the top of
`build.js`. Numbers are assigned in order of first citation and the reference list is printed in that
order. The build fails on an unknown key or on a reference that is never cited.
