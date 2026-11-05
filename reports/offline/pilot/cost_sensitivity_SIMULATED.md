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

| strategy        |   optimistic |   baseline |   conservative |   legacy_original_simclient |
|:----------------|-------------:|-----------:|---------------:|----------------------------:|
| bm25            |       0.0435 |     0.0451 |         0.0456 |                      0.0451 |
| full_history    |       0.0233 |     0.0233 |         0.0702 |                      0.0233 |
| rolling_window  |       0.0488 |     0.0488 |         0.0518 |                      0.0488 |
| running_summary |       0.058  |     0.058  |         0.058  |                      0.058  |

**ref_hit_10pct_unverified**

| strategy        |   optimistic |   baseline |   conservative |   legacy_original_simclient |
|:----------------|-------------:|-----------:|---------------:|----------------------------:|
| bm25            |       0.0869 |     0.0898 |         0.0907 |                      0.0898 |
| full_history    |       0.1014 |     0.1014 |         0.1876 |                      0.1014 |
| rolling_window  |       0.0975 |     0.0975 |         0.103  |                      0.0976 |
| running_summary |       0.1087 |     0.1087 |         0.1087 |                      0.1089 |

**ref_v3_early2025_unverified**

| strategy        |   optimistic |   baseline |   conservative |   legacy_original_simclient |
|:----------------|-------------:|-----------:|---------------:|----------------------------:|
| bm25            |       0.0881 |     0.0904 |         0.0912 |                      0.0904 |
| full_history    |       0.2074 |     0.2074 |         0.2758 |                      0.2074 |
| rolling_window  |       0.0984 |     0.0984 |         0.1027 |                      0.0984 |
| running_summary |       0.1404 |     0.1404 |         0.1404 |                      0.1406 |

**illustrative_hit_50pct**

| strategy        |   optimistic |   baseline |   conservative |   legacy_original_simclient |
|:----------------|-------------:|-----------:|---------------:|----------------------------:|
| bm25            |       0.3319 |     0.3377 |         0.3395 |                      0.3378 |
| full_history    |       1.3637 |     1.3637 |         1.5347 |                      1.3638 |
| rolling_window  |       0.3701 |     0.3701 |         0.381  |                      0.3703 |
| running_summary |       0.5163 |     0.5163 |         0.5163 |                      0.5168 |

**no_cache_discount**

| strategy        |   optimistic |   baseline |   conservative |   legacy_original_simclient |
|:----------------|-------------:|-----------:|---------------:|----------------------------:|
| bm25            |       0.0931 |     0.0931 |         0.0931 |                      0.0932 |
| full_history    |       0.725  |     0.725  |         0.725  |                      0.7251 |
| rolling_window  |       0.1039 |     0.1039 |         0.1039 |                      0.1039 |
| running_summary |       0.1087 |     0.1087 |         0.1087 |                      0.1089 |

## Cheapest strategy per question across price ratios (r_out = 1.5)

Rows: scenario. Columns: r_hit = hit price / miss price.

| scenario                  | 0.0          | 0.01         | 0.02         | 0.05         | 0.1   | 0.15   | 0.2   | 0.25   | 0.5   | 1.0   |
|:--------------------------|:-------------|:-------------|:-------------|:-------------|:------|:-------|:------|:-------|:------|:------|
| optimistic                | full_history | full_history | full_history | full_history | bm25  | bm25   | bm25  | bm25   | bm25  | bm25  |
| baseline                  | full_history | full_history | full_history | full_history | bm25  | bm25   | bm25  | bm25   | bm25  | bm25  |
| conservative              | bm25         | bm25         | bm25         | bm25         | bm25  | bm25   | bm25  | bm25   | bm25  | bm25  |
| test_build_lag_only       | full_history | full_history | full_history | bm25         | bm25  | bm25   | bm25  | bm25   | bm25  | bm25  |
| test_message_boundary     | bm25         | bm25         | bm25         | bm25         | bm25  | bm25   | bm25  | bm25   | bm25  | bm25  |
| test_request_prefix       | bm25         | bm25         | bm25         | bm25         | bm25  | bm25   | bm25  | bm25   | bm25  | bm25  |
| test_block_256            | full_history | full_history | full_history | full_history | bm25  | bm25   | bm25  | bm25   | bm25  | bm25  |
| test_global_scope         | full_history | full_history | full_history | full_history | bm25  | bm25   | bm25  | bm25   | bm25  | bm25  |
| legacy_original_simclient | full_history | full_history | full_history | full_history | bm25  | bm25   | bm25  | bm25   | bm25  | bm25  |

## Break-even hit/miss price ratio r_hit* (full_history vs each alternative, r_out = 1.5)

full_history is cheaper per question than the alternative iff r_hit < r_hit*. 'never' = full_history loses even if cached tokens were free; 'n/a' = equal hit tokens (lines never cross).

| scenario                  | bm25              | rolling_window    | running_summary   |
|:--------------------------|:------------------|:------------------|:------------------|
| optimistic                | 0.0789            | 0.0943            | 0.1106            |
| baseline                  | 0.0832            | 0.0943            | 0.1106            |
| conservative              | never (-0.063)    | never (-0.042)    | never (-0.032)    |
| test_build_lag_only       | 0.0434            | 0.0624            | 0.0712            |
| test_message_boundary     | n/a (no crossing) | n/a (no crossing) | n/a (no crossing) |
| test_request_prefix       | n/a (no crossing) | n/a (no crossing) | n/a (no crossing) |
| test_block_256            | 0.0823            | 0.0931            | 0.1090            |
| test_global_scope         | 0.0832            | 0.0943            | 0.1106            |
| legacy_original_simclient | 0.0832            | 0.0945            | 0.1108            |

## Break-even full_history cache hit rate (vs cheapest alternative)

full_history is cheaper iff its hit rate exceeds this value. 'unreachable' = would need > 100%.

| scenario                  |   config_yaml | illustrative_hit_50pct   | no_cache_discount   |   ref_hit_10pct_unverified | ref_v3_early2025_unverified   |
|:--------------------------|--------------:|:-------------------------|:--------------------|---------------------------:|:------------------------------|
| optimistic                |        0.9013 | unreachable (1.757)      | n/a (no crossing)   |                     0.9806 | unreachable (1.189)           |
| baseline                  |        0.8968 | unreachable (1.753)      | n/a (no crossing)   |                     0.9761 | unreachable (1.185)           |
| conservative              |        0.8954 | unreachable (1.752)      | n/a (no crossing)   |                     0.9747 | unreachable (1.183)           |
| test_build_lag_only       |        0.8958 | unreachable (1.752)      | n/a (no crossing)   |                     0.9751 | unreachable (1.184)           |
| test_message_boundary     |        0.8918 | unreachable (1.748)      | n/a (no crossing)   |                     0.9711 | unreachable (1.180)           |
| test_request_prefix       |        0.8918 | unreachable (1.748)      | n/a (no crossing)   |                     0.9711 | unreachable (1.180)           |
| test_block_256            |        0.896  | unreachable (1.752)      | n/a (no crossing)   |                     0.9753 | unreachable (1.184)           |
| test_global_scope         |        0.8968 | unreachable (1.753)      | n/a (no crossing)   |                     0.9761 | unreachable (1.185)           |
| legacy_original_simclient |        0.8968 | unreachable (1.753)      | n/a (no crossing)   |                     0.9761 | unreachable (1.185)           |

## Break-even best-effort lookup failure rate p* (baseline matching)

full_history is cheaper iff the share of failed cache lookups is below p*. 'never' = full_history loses even with a perfect cache.

| alt             |   config_yaml | illustrative_hit_50pct   | no_cache_discount   | ref_hit_10pct_unverified   | ref_v3_early2025_unverified   |
|:----------------|--------------:|:-------------------------|:--------------------|:---------------------------|:------------------------------|
| bm25            |        0.0645 | never (-0.834)           | n/a (no crossing)   | never (-0.019)             | never (-0.238)                |
| rolling_window  |        0.0759 | never (-0.811)           | n/a (no crossing)   | never (-0.006)             | never (-0.223)                |
| running_summary |        0.102  | never (-0.685)           | n/a (no crossing)   | 0.0118                     | never (-0.135)                |
