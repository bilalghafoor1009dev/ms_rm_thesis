# Cost sensitivity (main sample) — SIMULATED

> **SIMULATED.** Token counts come from the offline cache simulator, not from provider billing. Prices are input assumptions. No accuracy was measured; break-even accuracy ratios are thresholds a future measured result would have to beat.

## Price presets (US$/1M tokens; all are assumptions)

| preset                            |   hit |   miss |   output |   r_hit |   r_out |
|:----------------------------------|------:|-------:|---------:|--------:|--------:|
| config_yaml                       | 0.003 |   0.15 |     0.6  |  0.02   |  4      |
| ref_hit_10pct_unverified          | 0.028 |   0.28 |     0.42 |  0.1    |  1.5    |
| ref_v3_early2025_unverified       | 0.07  |   0.27 |     1.1  |  0.2593 |  4.0741 |
| v4_flash_peak_official_nov2026    | 0.006 |   0.3  |     1.2  |  0.02   |  4      |
| v4_flash_offpeak_official_nov2026 | 0.003 |   0.15 |     0.6  |  0.02   |  4      |
| v4_pro_peak_official_nov2026      | 0.044 |   1.32 |     3.96 |  0.0333 |  3      |
| v4_pro_offpeak_official_nov2026   | 0.022 |   0.66 |     1.98 |  0.0333 |  3      |
| v4_flash_launch_official_apr2026  | 0.028 |   0.14 |     0.28 |  0.2    |  2      |
| illustrative_hit_50pct            | 0.5   |   1    |     4    |  0.5    |  4      |
| no_cache_discount                 | 0.28  |   0.28 |     0.42 |  1      |  1.5    |

## Cost per question with caching, by scenario and preset (US$)

**config_yaml**

| strategy         |   optimistic |   baseline |   conservative |   legacy_original_simclient |
|:-----------------|-------------:|-----------:|---------------:|----------------------------:|
| bm25             |       0.0488 |     0.0504 |         0.051  |                      0.0504 |
| dense            |       0.032  |     0.0326 |         0.0328 |                      0.0326 |
| full_history     |       0.0267 |     0.0267 |         0.0782 |                      0.0267 |
| hybrid           |       0.0455 |     0.0469 |         0.0474 |                      0.0469 |
| periodic_summary |       0.0431 |     0.0431 |         0.0592 |                      0.0432 |
| rolling_window   |       0.0551 |     0.0551 |         0.0583 |                      0.0552 |
| running_summary  |       0.0786 |     0.0786 |         0.0786 |                      0.0787 |

**ref_hit_10pct_unverified**

| strategy         |   optimistic |   baseline |   conservative |   legacy_original_simclient |
|:-----------------|-------------:|-----------:|---------------:|----------------------------:|
| bm25             |       0.0883 |     0.091  |         0.092  |                      0.091  |
| dense            |       0.0565 |     0.0576 |         0.0579 |                      0.0576 |
| full_history     |       0.1038 |     0.1038 |         0.1921 |                      0.1038 |
| hybrid           |       0.0819 |     0.0845 |         0.0852 |                      0.0845 |
| periodic_summary |       0.0762 |     0.0762 |         0.1038 |                      0.0763 |
| rolling_window   |       0.1001 |     0.1001 |         0.1056 |                      0.1002 |
| running_summary  |       0.1099 |     0.11   |         0.11   |                      0.1101 |

**ref_v3_early2025_unverified**

| strategy         |   optimistic |   baseline |   conservative |   legacy_original_simclient |
|:-----------------|-------------:|-----------:|---------------:|----------------------------:|
| bm25             |       0.0895 |     0.0916 |         0.0925 |                      0.0916 |
| dense            |       0.0582 |     0.0591 |         0.0593 |                      0.0591 |
| full_history     |       0.2136 |     0.2136 |         0.2837 |                      0.2136 |
| hybrid           |       0.0832 |     0.0852 |         0.0858 |                      0.0852 |
| periodic_summary |       0.0938 |     0.0938 |         0.1156 |                      0.0938 |
| rolling_window   |       0.101  |     0.101  |         0.1053 |                      0.101  |
| running_summary  |       0.1426 |     0.1426 |         0.1426 |                      0.1427 |

**v4_flash_peak_official_nov2026**

| strategy         |   optimistic |   baseline |   conservative |   legacy_original_simclient |
|:-----------------|-------------:|-----------:|---------------:|----------------------------:|
| bm25             |       0.0976 |     0.1008 |         0.102  |                      0.1007 |
| dense            |       0.064  |     0.0653 |         0.0656 |                      0.0653 |
| full_history     |       0.0534 |     0.0534 |         0.1564 |                      0.0534 |
| hybrid           |       0.0909 |     0.0939 |         0.0947 |                      0.0939 |
| periodic_summary |       0.0863 |     0.0863 |         0.1184 |                      0.0863 |
| rolling_window   |       0.1103 |     0.1103 |         0.1166 |                      0.1103 |
| running_summary  |       0.1573 |     0.1573 |         0.1573 |                      0.1574 |

**v4_flash_offpeak_official_nov2026**

| strategy         |   optimistic |   baseline |   conservative |   legacy_original_simclient |
|:-----------------|-------------:|-----------:|---------------:|----------------------------:|
| bm25             |       0.0488 |     0.0504 |         0.051  |                      0.0504 |
| dense            |       0.032  |     0.0326 |         0.0328 |                      0.0326 |
| full_history     |       0.0267 |     0.0267 |         0.0782 |                      0.0267 |
| hybrid           |       0.0455 |     0.0469 |         0.0474 |                      0.0469 |
| periodic_summary |       0.0431 |     0.0431 |         0.0592 |                      0.0432 |
| rolling_window   |       0.0551 |     0.0551 |         0.0583 |                      0.0552 |
| running_summary  |       0.0786 |     0.0786 |         0.0786 |                      0.0787 |

**v4_pro_peak_official_nov2026**

| strategy         |   optimistic |   baseline |   conservative |   legacy_original_simclient |
|:-----------------|-------------:|-----------:|---------------:|----------------------------:|
| bm25             |       0.4236 |     0.4372 |         0.4424 |                      0.4371 |
| dense            |       0.2753 |     0.2808 |         0.2824 |                      0.2809 |
| full_history     |       0.2736 |     0.2736 |         0.7206 |                      0.2735 |
| hybrid           |       0.394  |     0.4069 |         0.4107 |                      0.4069 |
| periodic_summary |       0.3655 |     0.3655 |         0.5049 |                      0.3656 |
| rolling_window   |       0.4792 |     0.4792 |         0.507  |                      0.4795 |
| running_summary  |       0.6225 |     0.6225 |         0.6225 |                      0.6232 |

**v4_pro_offpeak_official_nov2026**

| strategy         |   optimistic |   baseline |   conservative |   legacy_original_simclient |
|:-----------------|-------------:|-----------:|---------------:|----------------------------:|
| bm25             |       0.2118 |     0.2186 |         0.2212 |                      0.2186 |
| dense            |       0.1377 |     0.1404 |         0.1412 |                      0.1404 |
| full_history     |       0.1368 |     0.1368 |         0.3603 |                      0.1368 |
| hybrid           |       0.197  |     0.2034 |         0.2053 |                      0.2034 |
| periodic_summary |       0.1828 |     0.1828 |         0.2525 |                      0.1828 |
| rolling_window   |       0.2396 |     0.2396 |         0.2535 |                      0.2398 |
| running_summary  |       0.3112 |     0.3113 |         0.3113 |                      0.3116 |

**v4_flash_launch_official_apr2026**

| strategy         |   optimistic |   baseline |   conservative |   legacy_original_simclient |
|:-----------------|-------------:|-----------:|---------------:|----------------------------:|
| bm25             |       0.0448 |     0.046  |         0.0465 |                      0.046  |
| dense            |       0.0287 |     0.0292 |         0.0293 |                      0.0292 |
| full_history     |       0.0881 |     0.0881 |         0.1273 |                      0.0881 |
| hybrid           |       0.0416 |     0.0427 |         0.043  |                      0.0427 |
| periodic_summary |       0.0425 |     0.0425 |         0.0548 |                      0.0425 |
| rolling_window   |       0.0508 |     0.0508 |         0.0532 |                      0.0508 |
| running_summary  |       0.0587 |     0.0587 |         0.0587 |                      0.0587 |

**illustrative_hit_50pct**

| strategy         |   optimistic |   baseline |   conservative |   legacy_original_simclient |
|:-----------------|-------------:|-----------:|---------------:|----------------------------:|
| bm25             |       0.3369 |     0.3423 |         0.3443 |                      0.3423 |
| dense            |       0.2173 |     0.2194 |         0.22   |                      0.2196 |
| full_history     |       1.4073 |     1.4073 |         1.5825 |                      1.4074 |
| hybrid           |       0.3125 |     0.3176 |         0.3191 |                      0.3177 |
| periodic_summary |       0.4053 |     0.4053 |         0.4599 |                      0.4054 |
| rolling_window   |       0.3798 |     0.3798 |         0.3907 |                      0.38   |
| running_summary  |       0.5242 |     0.5242 |         0.5242 |                      0.5247 |

**no_cache_discount**

| strategy         |   optimistic |   baseline |   conservative |   legacy_original_simclient |
|:-----------------|-------------:|-----------:|---------------:|----------------------------:|
| bm25             |       0.0943 |     0.0943 |         0.0943 |                      0.0944 |
| dense            |       0.0586 |     0.0586 |         0.0586 |                      0.0587 |
| full_history     |       0.7493 |     0.7493 |         0.7493 |                      0.7493 |
| hybrid           |       0.0869 |     0.0869 |         0.0869 |                      0.087  |
| periodic_summary |       0.138  |     0.138  |         0.138  |                      0.1381 |
| rolling_window   |       0.1066 |     0.1066 |         0.1066 |                      0.1066 |
| running_summary  |       0.11   |     0.11   |         0.11   |                      0.1101 |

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
| optimistic                | 0.0781            | 0.0339            | 0.0692            | 0.0575             | 0.0948            | 0.1085            |
| baseline                  | 0.0820            | 0.0355            | 0.0729            | 0.0575             | 0.0948            | 0.1086            |
| conservative              | never (-0.062)    | never (-0.117)    | never (-0.073)    | never (-0.052)     | never (-0.040)    | never (-0.033)    |
| test_build_lag_only       | 0.0439            | never (-0.005)    | 0.0341            | 0.0532             | 0.0640            | 0.0706            |
| test_message_boundary     | n/a (no crossing) | n/a (no crossing) | n/a (no crossing) | n/a (no crossing)  | n/a (no crossing) | n/a (no crossing) |
| test_request_prefix       | n/a (no crossing) | n/a (no crossing) | n/a (no crossing) | n/a (no crossing)  | n/a (no crossing) | n/a (no crossing) |
| test_block_256            | 0.0812            | 0.0344            | 0.0720            | 0.0572             | 0.0936            | 0.1070            |
| test_global_scope         | 0.0820            | 0.0355            | 0.0729            | 0.0575             | 0.0948            | 0.1086            |
| legacy_original_simclient | 0.0820            | 0.0355            | 0.0729            | 0.0575             | 0.0949            | 0.1088            |

## Break-even full_history cache hit rate (vs cheapest alternative)

full_history is cheaper iff its hit rate exceeds this value. 'unreachable' = would need > 100%.

| scenario                  |   config_yaml | illustrative_hit_50pct   | no_cache_discount   | ref_hit_10pct_unverified   | ref_v3_early2025_unverified   | v4_flash_launch_official_apr2026   |   v4_flash_offpeak_official_nov2026 |   v4_flash_peak_official_nov2026 |   v4_pro_offpeak_official_nov2026 |   v4_pro_peak_official_nov2026 |
|:--------------------------|--------------:|:-------------------------|:--------------------|:---------------------------|:------------------------------|:-----------------------------------|------------------------------------:|---------------------------------:|----------------------------------:|-------------------------------:|
| optimistic                |        0.9462 | unreachable (1.852)      | n/a (no crossing)   | unreachable (1.030)        | unreachable (1.251)           | unreachable (1.158)                |                              0.9462 |                           0.9462 |                            0.9592 |                         0.9592 |
| baseline                  |        0.9446 | unreachable (1.850)      | n/a (no crossing)   | unreachable (1.028)        | unreachable (1.249)           | unreachable (1.157)                |                              0.9446 |                           0.9446 |                            0.9576 |                         0.9576 |
| conservative              |        0.9441 | unreachable (1.850)      | n/a (no crossing)   | unreachable (1.028)        | unreachable (1.249)           | unreachable (1.156)                |                              0.9441 |                           0.9441 |                            0.9571 |                         0.9571 |
| test_build_lag_only       |        0.9442 | unreachable (1.850)      | n/a (no crossing)   | unreachable (1.028)        | unreachable (1.249)           | unreachable (1.156)                |                              0.9442 |                           0.9442 |                            0.9573 |                         0.9573 |
| test_message_boundary     |        0.9431 | unreachable (1.848)      | n/a (no crossing)   | unreachable (1.027)        | unreachable (1.248)           | unreachable (1.155)                |                              0.9431 |                           0.9431 |                            0.9561 |                         0.9561 |
| test_request_prefix       |        0.9431 | unreachable (1.848)      | n/a (no crossing)   | unreachable (1.027)        | unreachable (1.248)           | unreachable (1.155)                |                              0.9431 |                           0.9431 |                            0.9561 |                         0.9561 |
| test_block_256            |        0.9439 | unreachable (1.849)      | n/a (no crossing)   | unreachable (1.028)        | unreachable (1.249)           | unreachable (1.156)                |                              0.9439 |                           0.9439 |                            0.957  |                         0.957  |
| test_global_scope         |        0.9446 | unreachable (1.850)      | n/a (no crossing)   | unreachable (1.028)        | unreachable (1.249)           | unreachable (1.157)                |                              0.9446 |                           0.9446 |                            0.9576 |                         0.9576 |
| legacy_original_simclient |        0.9446 | unreachable (1.850)      | n/a (no crossing)   | unreachable (1.028)        | unreachable (1.249)           | unreachable (1.157)                |                              0.9446 |                           0.9446 |                            0.9576 |                         0.9576 |

## Break-even best-effort lookup failure rate p* (baseline matching)

full_history is cheaper iff the share of failed cache lookups is below p*. 'never' = full_history loses even with a perfect cache.

| alt              |   config_yaml | illustrative_hit_50pct   | no_cache_discount   | ref_hit_10pct_unverified   | ref_v3_early2025_unverified   | v4_flash_launch_official_apr2026   |   v4_flash_offpeak_official_nov2026 |   v4_flash_peak_official_nov2026 |   v4_pro_offpeak_official_nov2026 |   v4_pro_peak_official_nov2026 |
|:-----------------|--------------:|:-------------------------|:--------------------|:---------------------------|:------------------------------|:-----------------------------------|------------------------------------:|---------------------------------:|----------------------------------:|-------------------------------:|
| bm25             |        0.0633 | never (-0.836)           | n/a (no crossing)   | never (-0.020)             | never (-0.239)                | never (-0.148)                     |                              0.0633 |                           0.0633 |                            0.0503 |                         0.0503 |
| dense            |        0.0158 | never (-0.929)           | n/a (no crossing)   | never (-0.072)             | never (-0.302)                | never (-0.206)                     |                              0.0158 |                           0.0158 |                            0.0022 |                         0.0022 |
| hybrid           |        0.054  | never (-0.854)           | n/a (no crossing)   | never (-0.030)             | never (-0.252)                | never (-0.159)                     |                              0.054  |                           0.054  |                            0.0409 |                         0.0409 |
| periodic_summary |        0.0484 | never (-0.865)           | n/a (no crossing)   | never (-0.047)             | never (-0.259)                | never (-0.176)                     |                              0.0484 |                           0.0484 |                            0.0311 |                         0.0311 |
| rolling_window   |        0.0763 | never (-0.810)           | n/a (no crossing)   | never (-0.006)             | never (-0.222)                | never (-0.132)                     |                              0.0763 |                           0.0763 |                            0.0636 |                         0.0636 |
| running_summary  |        0.138  | never (-0.690)           | n/a (no crossing)   | 0.0095                     | never (-0.139)                | never (-0.103)                     |                              0.138  |                           0.138  |                            0.1068 |                         0.1068 |
