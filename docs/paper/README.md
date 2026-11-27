# Building the paper

The thesis paper is generated from the SIMULATED reports, so every number in the text comes from the data.

```bash
# 1. figures + numbers.json (project venv)
python docs/paper/paper_data.py reports/offline7/main reports/offline7/turnlevel_main reports/offline7/audit \
    experiments/offline_main7/calls_SIMULATED.csv build/paper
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
