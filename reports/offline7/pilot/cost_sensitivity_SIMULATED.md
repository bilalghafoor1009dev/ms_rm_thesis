# Cost sensitivity (pilot sample) — SIMULATED

> **SIMULATED.** Token counts come from the offline cache simulator, not from provider billing. Prices are input assumptions. No accuracy was measured; break-even accuracy ratios are thresholds a future measured result would have to beat.

## Price presets (US$/1M tokens; all are assumptions)

| preset                      |    hit |   miss |   output |   r_hit |   r_out |
|:----------------------------|-------:|-------:|---------:|--------:|--------:|
| config_yaml                 | 0.0028 |   0.14 |     0.28 |  0.02   |  2      |
| ref_hit_10pct_unverified    | 0.028  |   0.28 |     0.42 |  0.1    |  1.5    |
| ref_v3_early2025_unverified | 0.07   |   0.27 |     1.1  |  0.2593 |  4.0741 |
| illustrative_hit_50pct      | 0.5    |   1    |     4    |  0.5    |  4      |
| no_cache_discount           | 0.28   |   0.28 |     0.42 |  1      |  1.5    |

## Cost per question with caching, by scenario and preset (US$)

**config_yaml**

| strategy         |   optimistic |   baseline |   conservative |   legacy_original_simclient |
|:-----------------|-------------:|-----------:|---------------:|----------------------------:|
| bm25             |       0.0435 |     0.0451 |         0.0456 |                      0.0451 |
| dense            |       0.0283 |     0.0289 |         0.029  |                      0.0288 |
| full_history     |       0.0233 |     0.0233 |         0.0702 |                      0.0233 |
| hybrid           |       0.0402 |     0.0416 |         0.042  |                      0.0415 |
| periodic_summary |       0.0361 |     0.0361 |         0.0511 |                      0.0361 |
| rolling_window   |       0.0488 |     0.0488 |         0.0518 |                      0.0488 |
| running_summary  |       0.058  |     0.058  |         0.058  |                      0.058  |

**ref_hit_10pct_unverified**

| strategy         |   optimistic |   baseline |   conservative |   legacy_original_simclient |
|:-----------------|-------------:|-----------:|---------------:|----------------------------:|
| bm25             |       0.0869 |     0.0898 |         0.0908 |                      0.0898 |
| dense            |       0.0562 |     0.0572 |         0.0575 |                      0.0571 |
| full_history     |       0.1014 |     0.1014 |         0.1876 |                      0.1014 |
| hybrid           |       0.0801 |     0.0827 |         0.0835 |                      0.0826 |
| periodic_summary |       0.0758 |     0.0758 |         0.1034 |                      0.0758 |
| rolling_window   |       0.0975 |     0.0975 |         0.103  |                      0.0976 |
| running_summary  |       0.1087 |     0.1087 |         0.1087 |                      0.1089 |

**ref_v3_early2025_unverified**

| strategy         |   optimistic |   baseline |   conservative |   legacy_original_simclient |
|:-----------------|-------------:|-----------:|---------------:|----------------------------:|
| bm25             |       0.0881 |     0.0904 |         0.0912 |                      0.0904 |
| dense            |       0.0578 |     0.0585 |         0.0588 |                      0.0585 |
| full_history     |       0.2074 |     0.2074 |         0.2758 |                      0.2074 |
| hybrid           |       0.0813 |     0.0834 |         0.0841 |                      0.0834 |
| periodic_summary |       0.093  |     0.093  |         0.1149 |                      0.093  |
| rolling_window   |       0.0984 |     0.0984 |         0.1027 |                      0.0984 |
| running_summary  |       0.1404 |     0.1404 |         0.1404 |                      0.1406 |

**illustrative_hit_50pct**

| strategy         |   optimistic |   baseline |   conservative |   legacy_original_simclient |
|:-----------------|-------------:|-----------:|---------------:|----------------------------:|
| bm25             |       0.3319 |     0.3377 |         0.3395 |                      0.3378 |
| dense            |       0.2153 |     0.2172 |         0.2178 |                      0.2172 |
| full_history     |       1.3637 |     1.3637 |         1.5346 |                      1.3638 |
| hybrid           |       0.3056 |     0.3107 |         0.3124 |                      0.3107 |
| periodic_summary |       0.4022 |     0.4022 |         0.457  |                      0.4023 |
| rolling_window   |       0.3701 |     0.3701 |         0.381  |                      0.3703 |
| running_summary  |       0.5163 |     0.5163 |         0.5163 |                      0.5168 |

**no_cache_discount**

| strategy         |   optimistic |   baseline |   conservative |   legacy_original_simclient |
|:-----------------|-------------:|-----------:|---------------:|----------------------------:|
| bm25             |       0.0931 |     0.0931 |         0.0931 |                      0.0932 |
| dense            |       0.058  |     0.058  |         0.058  |                      0.0581 |
| full_history     |       0.725  |     0.725  |         0.725  |                      0.7251 |
| hybrid           |       0.085  |     0.085  |         0.085  |                      0.0851 |
| periodic_summary |       0.1373 |     0.1373 |         0.1373 |                      0.1373 |
| rolling_window   |       0.1039 |     0.1039 |         0.1039 |                      0.1039 |
| running_summary  |       0.1087 |     0.1087 |         0.1087 |                      0.1089 |

## Cheapest strategy per question across price ratios (r_out = 1.5)

Rows: scenario. Columns: r_hit = hit price / miss price.

| scenario                  | 0.0          | 0.01         | 0.02         | 0.05   | 0.1   | 0.15   | 0.2   | 0.25   | 0.5   | 1.0   |
|:--------------------------|:-------------|:-------------|:-------------|:-------|:------|:-------|:------|:-------|:------|:------|
| optimistic                | full_history | full_history | full_history | dense  | dense | dense  | dense | dense  | dense | dense |
| baseline                  | full_history | full_history | full_history | dense  | dense | dense  | dense | dense  | dense | dense |
| conservative              | dense        | dense        | dense        | dense  | dense | dense  | dense | dense  | dense | dense |
| test_build_lag_only       | dense        | dense        | dense        | dense  | dense | dense  | dense | dense  | dense | dense |
| test_message_boundary     | dense        | dense        | dense        | dense  | dense | dense  | dense | dense  | dense | dense |
| test_request_prefix       | dense        | dense        | dense        | dense  | dense | dense  | dense | dense  | dense | dense |
| test_block_256            | full_history | full_history | full_history | dense  | dense | dense  | dense | dense  | dense | dense |
| test_global_scope         | full_history | full_history | full_history | dense  | dense | dense  | dense | dense  | dense | dense |
| legacy_original_simclient | full_history | full_history | full_history | dense  | dense | dense  | dense | dense  | dense | dense |

## Break-even hit/miss price ratio r_hit* (full_history vs each alternative, r_out = 1.5)

full_history is cheaper per question than the alternative iff r_hit < r_hit*. 'never' = full_history loses even if cached tokens were free; 'n/a' = equal hit tokens (lines never cross).

| scenario                  | bm25              | dense             | hybrid            | periodic_summary   | rolling_window    | running_summary   |
|:--------------------------|:------------------|:------------------|:------------------|:-------------------|:------------------|:------------------|
| optimistic                | 0.0789            | 0.0346            | 0.0690            | 0.0590             | 0.0943            | 0.1106            |
| baseline                  | 0.0832            | 0.0361            | 0.0729            | 0.0590             | 0.0943            | 0.1106            |
| conservative              | never (-0.063)    | never (-0.118)    | never (-0.075)    | never (-0.050)     | never (-0.042)    | never (-0.032)    |
| test_build_lag_only       | 0.0434            | never (-0.006)    | 0.0328            | 0.0546             | 0.0624            | 0.0712            |
| test_message_boundary     | n/a (no crossing) | n/a (no crossing) | n/a (no crossing) | n/a (no crossing)  | n/a (no crossing) | n/a (no crossing) |
| test_request_prefix       | n/a (no crossing) | n/a (no crossing) | n/a (no crossing) | n/a (no crossing)  | n/a (no crossing) | n/a (no crossing) |
| test_block_256            | 0.0823            | 0.0350            | 0.0719            | 0.0586             | 0.0931            | 0.1090            |
| test_global_scope         | 0.0832            | 0.0361            | 0.0729            | 0.0590             | 0.0943            | 0.1106            |
| legacy_original_simclient | 0.0832            | 0.0360            | 0.0728            | 0.0590             | 0.0945            | 0.1108            |

## Break-even full_history cache hit rate (vs cheapest alternative)

full_history is cheaper iff its hit rate exceeds this value. 'unreachable' = would need > 100%.

| scenario                  |   config_yaml | illustrative_hit_50pct   | no_cache_discount   | ref_hit_10pct_unverified   | ref_v3_early2025_unverified   |
|:--------------------------|--------------:|:-------------------------|:--------------------|:---------------------------|:------------------------------|
| optimistic                |        0.9441 | unreachable (1.848)      | n/a (no crossing)   | unreachable (1.028)        | unreachable (1.248)           |
| baseline                  |        0.9426 | unreachable (1.846)      | n/a (no crossing)   | unreachable (1.026)        | unreachable (1.247)           |
| conservative              |        0.9421 | unreachable (1.846)      | n/a (no crossing)   | unreachable (1.026)        | unreachable (1.246)           |
| test_build_lag_only       |        0.9422 | unreachable (1.846)      | n/a (no crossing)   | unreachable (1.026)        | unreachable (1.246)           |
| test_message_boundary     |        0.9413 | unreachable (1.845)      | n/a (no crossing)   | unreachable (1.025)        | unreachable (1.245)           |
| test_request_prefix       |        0.9413 | unreachable (1.845)      | n/a (no crossing)   | unreachable (1.025)        | unreachable (1.245)           |
| test_block_256            |        0.942  | unreachable (1.846)      | n/a (no crossing)   | unreachable (1.026)        | unreachable (1.246)           |
| test_global_scope         |        0.9426 | unreachable (1.846)      | n/a (no crossing)   | unreachable (1.026)        | unreachable (1.247)           |
| legacy_original_simclient |        0.9427 | unreachable (1.846)      | n/a (no crossing)   | unreachable (1.026)        | unreachable (1.247)           |

## Break-even best-effort lookup failure rate p* (baseline matching)

full_history is cheaper iff the share of failed cache lookups is below p*. 'never' = full_history loses even with a perfect cache.

| alt              |   config_yaml | illustrative_hit_50pct   | no_cache_discount   | ref_hit_10pct_unverified   | ref_v3_early2025_unverified   |
|:-----------------|--------------:|:-------------------------|:--------------------|:---------------------------|:------------------------------|
| bm25             |        0.0645 | never (-0.834)           | n/a (no crossing)   | never (-0.019)             | never (-0.238)                |
| dense            |        0.0164 | never (-0.928)           | n/a (no crossing)   | never (-0.071)             | never (-0.301)                |
| hybrid           |        0.0539 | never (-0.854)           | n/a (no crossing)   | never (-0.030)             | never (-0.252)                |
| periodic_summary |        0.0418 | never (-0.862)           | n/a (no crossing)   | never (-0.046)             | never (-0.257)                |
| rolling_window   |        0.0759 | never (-0.811)           | n/a (no crossing)   | never (-0.006)             | never (-0.223)                |
| running_summary  |        0.102  | never (-0.685)           | n/a (no crossing)   | 0.0118                     | never (-0.135)                |
