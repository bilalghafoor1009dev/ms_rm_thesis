# Turn-level and cold-session test (main sample, 120 questions) — SIMULATED

> **SIMULATED.** No API calls, no accuracy. Token counts are exact; cache hits follow stated assumptions.

Scenarios:

- `session_warm`: one call per session, cache never expires (the main design, baseline scenario)
- `session_cold`: one call per session, cache empty at each session start (no call can hit)
- `warm`: one call per user turn. Cache never expires (sessions replayed back to back).
- `cold_sessions`: one call per user turn. Cache is empty at the start of every session; warm inside a session.
- `cold_sessions_conservative`: one call per user turn. As cold_sessions, plus construction delay and 10% failed lookups (placeholder).

## Cost per question with caching (US$)

| strategy         |   session_warm |   session_cold |   warm |   cold_sessions |   cold_sessions_conservative |
|:-----------------|---------------:|---------------:|-------:|----------------:|-----------------------------:|
| dense            |         0.0326 |         0.0332 | 0.0918 |          0.0922 |                       0.1113 |
| periodic_summary |         0.0468 |         0.0852 | 0.0638 |          0.1003 |                       0.1613 |
| running_summary  |         0.0979 |         0.0979 | 0.1105 |          0.1105 |                       0.135  |
| hybrid           |         0.0469 |         0.0484 | 0.1472 |          0.1482 |                       0.1743 |
| bm25             |         0.0504 |         0.0523 | 0.1679 |          0.1696 |                       0.1959 |
| rolling_window   |         0.0551 |         0.0589 | 0.2267 |          0.2411 |                       0.279  |
| full_history     |         0.0267 |         0.4032 | 0.071  |          0.4453 |                       0.9048 |

## Cache-hit rate (%)

| strategy         |   session_warm |   session_cold |   warm |   cold_sessions |   cold_sessions_conservative |
|:-----------------|---------------:|---------------:|-------:|----------------:|-----------------------------:|
| dense            |            2   |              0 |   31.2 |            30.8 |                         13.2 |
| periodic_summary |           52.6 |              0 |   86.4 |            72.4 |                         49.1 |
| running_summary  |            0   |              0 |   57   |            57   |                         36.6 |
| hybrid           |            3.2 |              0 |   27.1 |            26.5 |                         11.7 |
| bm25             |            4   |              0 |   24.5 |            23.6 |                         10.3 |
| rolling_window   |            6.9 |              0 |   24.8 |            19.5 |                          5.7 |
| full_history     |           96   |              0 |   99.1 |            79.4 |                         55.3 |

## Cost rank (1 = cheapest)

| strategy         |   session_warm |   session_cold |   warm |   cold_sessions |   cold_sessions_conservative |
|:-----------------|---------------:|---------------:|-------:|----------------:|-----------------------------:|
| dense            |              2 |              1 |      3 |               1 |                            1 |
| periodic_summary |              3 |              5 |      1 |               2 |                            3 |
| running_summary  |              7 |              6 |      4 |               3 |                            2 |
| hybrid           |              4 |              2 |      5 |               4 |                            4 |
| bm25             |              5 |              3 |      6 |               5 |                            5 |
| rolling_window   |              6 |              4 |      7 |               6 |                            6 |
| full_history     |              1 |              7 |      2 |               7 |                            7 |

## Calls and input tokens per question, one call per user turn

| strategy         |   calls_per_q |   input_tokens_per_q |
|:-----------------|--------------:|---------------------:|
| dense            |           246 |     739779           |
| periodic_summary |           255 |          1.78161e+06 |
| running_summary  |           294 |     818241           |
| hybrid           |           246 |          1.20167e+06 |
| bm25             |           246 |          1.34357e+06 |
| rolling_window   |           246 |          1.86562e+06 |
| full_history     |           246 |          1.29407e+07 |

## Context size when the question is answered (prompt tokens of the answer call)

| strategy         |   answer_prompt_tokens_mean |    min |    max |   share_of_full_history_% |
|:-----------------|----------------------------:|-------:|-------:|--------------------------:|
| full_history     |                      104762 | 102184 | 106724 |                     100   |
| rolling_window   |                        7935 |   6686 |   8193 |                       7.6 |
| periodic_summary |                        5653 |   1543 |  16296 |                       5.4 |
| bm25             |                        2342 |    917 |   7978 |                       2.2 |
| hybrid           |                        2167 |    893 |   4728 |                       2.1 |
| dense            |                        1858 |    595 |   3735 |                       1.8 |
| running_summary  |                        1556 |   1543 |   1601 |                       1.5 |
