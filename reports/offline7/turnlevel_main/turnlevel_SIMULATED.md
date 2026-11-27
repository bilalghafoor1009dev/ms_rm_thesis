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
| running_summary  |         0.0786 |         0.0786 | 0.091  |          0.091  |                       0.1117 |
| dense            |         0.0326 |         0.0332 | 0.0918 |          0.0922 |                       0.1113 |
| periodic_summary |         0.0431 |         0.0792 | 0.0598 |          0.094  |                       0.1515 |
| hybrid           |         0.0469 |         0.0484 | 0.1472 |          0.1482 |                       0.1743 |
| bm25             |         0.0504 |         0.0523 | 0.1679 |          0.1696 |                       0.1959 |
| rolling_window   |         0.0551 |         0.0589 | 0.2267 |          0.2411 |                       0.279  |
| full_history     |         0.0267 |         0.4032 | 0.071  |          0.4453 |                       0.9048 |

## Cache-hit rate (%)

| strategy         |   session_warm |   session_cold |   warm |   cold_sessions |   cold_sessions_conservative |
|:-----------------|---------------:|---------------:|-------:|----------------:|-----------------------------:|
| running_summary  |            0   |              0 |   55.1 |            55.1 |                         34.7 |
| dense            |            2   |              0 |   31.2 |            30.8 |                         13.2 |
| periodic_summary |           51.9 |              0 |   86   |            72.1 |                         48.8 |
| hybrid           |            3.2 |              0 |   27.1 |            26.5 |                         11.7 |
| bm25             |            4   |              0 |   24.5 |            23.6 |                         10.3 |
| rolling_window   |            6.9 |              0 |   24.8 |            19.5 |                          5.7 |
| full_history     |           96   |              0 |   99.1 |            79.4 |                         55.3 |

## Cost rank (1 = cheapest)

| strategy         |   session_warm |   session_cold |   warm |   cold_sessions |   cold_sessions_conservative |
|:-----------------|---------------:|---------------:|-------:|----------------:|-----------------------------:|
| running_summary  |              7 |              5 |      3 |               1 |                            2 |
| dense            |              2 |              1 |      4 |               2 |                            1 |
| periodic_summary |              3 |              6 |      1 |               3 |                            3 |
| hybrid           |              4 |              2 |      5 |               4 |                            4 |
| bm25             |              5 |              3 |      6 |               5 |                            5 |
| rolling_window   |              6 |              4 |      7 |               6 |                            6 |
| full_history     |              1 |              7 |      2 |               7 |                            7 |

## Calls and input tokens per question, one call per user turn

| strategy         |   calls_per_q |   input_tokens_per_q |
|:-----------------|--------------:|---------------------:|
| running_summary  |           294 |     689423           |
| dense            |           246 |     739779           |
| periodic_summary |           255 |          1.67867e+06 |
| hybrid           |           246 |          1.20167e+06 |
| bm25             |           246 |          1.34357e+06 |
| rolling_window   |           246 |          1.86562e+06 |
| full_history     |           246 |          1.29407e+07 |

## Context size when the question is answered (prompt tokens of the answer call)

| strategy         |   answer_prompt_tokens_mean |    min |    max |   share_of_full_history_% |
|:-----------------|----------------------------:|-------:|-------:|--------------------------:|
| full_history     |                      104762 | 102184 | 106724 |                     100   |
| rolling_window   |                        7935 |   6686 |   8193 |                       7.6 |
| periodic_summary |                        5203 |   1095 |  15843 |                       5   |
| bm25             |                        2342 |    917 |   7978 |                       2.2 |
| hybrid           |                        2167 |    893 |   4728 |                       2.1 |
| dense            |                        1858 |    595 |   3735 |                       1.8 |
| running_summary  |                        1106 |   1094 |   1151 |                       1.1 |
