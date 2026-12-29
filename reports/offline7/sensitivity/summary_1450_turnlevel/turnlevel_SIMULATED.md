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
| periodic_summary |         0.0431 |         0.0792 | 0.0638 |          0.1003 |                       0.1613 |
| running_summary  |         0.0786 |         0.0786 | 0.1105 |          0.1105 |                       0.135  |

## Cache-hit rate (%)

| strategy         |   session_warm |   session_cold |   warm |   cold_sessions |   cold_sessions_conservative |
|:-----------------|---------------:|---------------:|-------:|----------------:|-----------------------------:|
| periodic_summary |           51.9 |              0 |   86.4 |            72.4 |                         49.1 |
| running_summary  |            0   |              0 |   57   |            57   |                         36.6 |

## Cost rank (1 = cheapest)

| strategy         |   session_warm |   session_cold |   warm |   cold_sessions |   cold_sessions_conservative |
|:-----------------|---------------:|---------------:|-------:|----------------:|-----------------------------:|
| periodic_summary |              1 |              2 |      1 |               1 |                            2 |
| running_summary  |              2 |              1 |      2 |               2 |                            1 |

## Calls and input tokens per question, one call per user turn

| strategy         |   calls_per_q |   input_tokens_per_q |
|:-----------------|--------------:|---------------------:|
| periodic_summary |           255 |          1.78161e+06 |
| running_summary  |           294 |     818241           |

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
