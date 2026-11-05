# Cost sensitivity (main sample) — SIMULATED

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
| bm25            |       0.0442 |     0.0457 |         0.0462 |                      0.0457 |
| full_history    |       0.0236 |     0.0236 |         0.0716 |                      0.0236 |
| rolling_window  |       0.0501 |     0.0501 |         0.0531 |                      0.0501 |
| running_summary |       0.0587 |     0.0587 |         0.0587 |                      0.0587 |

**ref_hit_10pct_unverified**

| strategy        |   optimistic |   baseline |   conservative |   legacy_original_simclient |
|:----------------|-------------:|-----------:|---------------:|----------------------------:|
| bm25            |       0.0883 |     0.091  |         0.092  |                      0.091  |
| full_history    |       0.1038 |     0.1038 |         0.1921 |                      0.1038 |
| rolling_window  |       0.1001 |     0.1001 |         0.1056 |                      0.1002 |
| running_summary |       0.11   |     0.11   |         0.11   |                      0.1101 |

**ref_v3_early2025_unverified**

| strategy        |   optimistic |   baseline |   conservative |   legacy_original_simclient |
|:----------------|-------------:|-----------:|---------------:|----------------------------:|
| bm25            |       0.0895 |     0.0916 |         0.0925 |                      0.0917 |
| full_history    |       0.2136 |     0.2136 |         0.2837 |                      0.2136 |
| rolling_window  |       0.101  |     0.101  |         0.1053 |                      0.101  |
| running_summary |       0.1426 |     0.1426 |         0.1426 |                      0.1427 |

**illustrative_hit_50pct**

| strategy        |   optimistic |   baseline |   conservative |   legacy_original_simclient |
|:----------------|-------------:|-----------:|---------------:|----------------------------:|
| bm25            |       0.3369 |     0.3423 |         0.3443 |                      0.3424 |
| full_history    |       1.4073 |     1.4073 |         1.5825 |                      1.4074 |
| rolling_window  |       0.3798 |     0.3798 |         0.3907 |                      0.38   |
| running_summary |       0.5242 |     0.5242 |         0.5242 |                      0.5247 |

**no_cache_discount**

| strategy        |   optimistic |   baseline |   conservative |   legacy_original_simclient |
|:----------------|-------------:|-----------:|---------------:|----------------------------:|
| bm25            |       0.0943 |     0.0943 |         0.0943 |                      0.0944 |
| full_history    |       0.7493 |     0.7493 |         0.7493 |                      0.7493 |
| rolling_window  |       0.1066 |     0.1066 |         0.1066 |                      0.1066 |
| running_summary |       0.11   |     0.11   |         0.11   |                      0.1101 |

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
| optimistic                | 0.0781            | 0.0948            | 0.1086            |
| baseline                  | 0.0820            | 0.0948            | 0.1086            |
| conservative              | never (-0.062)    | never (-0.040)    | never (-0.033)    |
| test_build_lag_only       | 0.0439            | 0.0640            | 0.0706            |
| test_message_boundary     | n/a (no crossing) | n/a (no crossing) | n/a (no crossing) |
| test_request_prefix       | n/a (no crossing) | n/a (no crossing) | n/a (no crossing) |
| test_block_256            | 0.0812            | 0.0936            | 0.1070            |
| test_global_scope         | 0.0820            | 0.0948            | 0.1086            |
| legacy_original_simclient | 0.0820            | 0.0949            | 0.1088            |

## Break-even full_history cache hit rate (vs cheapest alternative)

full_history is cheaper iff its hit rate exceeds this value. 'unreachable' = would need > 100%.

| scenario                  |   config_yaml | illustrative_hit_50pct   | no_cache_discount   |   ref_hit_10pct_unverified | ref_v3_early2025_unverified   |
|:--------------------------|--------------:|:-------------------------|:--------------------|---------------------------:|:------------------------------|
| optimistic                |        0.9033 | unreachable (1.762)      | n/a (no crossing)   |                     0.9828 | unreachable (1.192)           |
| baseline                  |        0.8993 | unreachable (1.758)      | n/a (no crossing)   |                     0.9788 | unreachable (1.188)           |
| conservative              |        0.8978 | unreachable (1.756)      | n/a (no crossing)   |                     0.9773 | unreachable (1.187)           |
| test_build_lag_only       |        0.8982 | unreachable (1.757)      | n/a (no crossing)   |                     0.9777 | unreachable (1.187)           |
| test_message_boundary     |        0.8943 | unreachable (1.753)      | n/a (no crossing)   |                     0.9738 | unreachable (1.183)           |
| test_request_prefix       |        0.8943 | unreachable (1.753)      | n/a (no crossing)   |                     0.9738 | unreachable (1.183)           |
| test_block_256            |        0.8985 | unreachable (1.757)      | n/a (no crossing)   |                     0.978  | unreachable (1.187)           |
| test_global_scope         |        0.8993 | unreachable (1.758)      | n/a (no crossing)   |                     0.9788 | unreachable (1.188)           |
| legacy_original_simclient |        0.8994 | unreachable (1.758)      | n/a (no crossing)   |                     0.9789 | unreachable (1.188)           |

## Break-even best-effort lookup failure rate p* (baseline matching)

full_history is cheaper iff the share of failed cache lookups is below p*. 'never' = full_history loses even with a perfect cache.

| alt             |   config_yaml | illustrative_hit_50pct   | no_cache_discount   | ref_hit_10pct_unverified   | ref_v3_early2025_unverified   |
|:----------------|--------------:|:-------------------------|:--------------------|:---------------------------|:------------------------------|
| bm25            |        0.0633 | never (-0.836)           | n/a (no crossing)   | never (-0.020)             | never (-0.239)                |
| rolling_window  |        0.0763 | never (-0.810)           | n/a (no crossing)   | never (-0.006)             | never (-0.222)                |
| running_summary |        0.0999 | never (-0.690)           | n/a (no crossing)   | 0.0095                     | never (-0.139)                |
