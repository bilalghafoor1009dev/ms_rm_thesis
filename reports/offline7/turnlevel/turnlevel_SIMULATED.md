# Turn-level and cold-session test (pilot sample, 10 questions) — SIMULATED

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
| running_summary  |         0.058  |         0.058  | 0.0638 |          0.0638 |                       0.0829 |
| periodic_summary |         0.0361 |         0.0696 | 0.0461 |          0.0778 |                       0.1323 |
| dense            |         0.0289 |         0.0293 | 0.0786 |          0.079  |                       0.0958 |
| hybrid           |         0.0416 |         0.0428 | 0.1278 |          0.1286 |                       0.1522 |
| bm25             |         0.0451 |         0.0469 | 0.1476 |          0.1491 |                       0.1748 |
| rolling_window   |         0.0488 |         0.0523 | 0.2039 |          0.2168 |                       0.2511 |
| full_history     |         0.0233 |         0.3628 | 0.0587 |          0.3961 |                       0.8185 |

## Cache-hit rate (%)

| strategy         |   session_warm |   session_cold |   warm |   cold_sessions |   cold_sessions_conservative |
|:-----------------|---------------:|---------------:|-------:|----------------:|-----------------------------:|
| running_summary  |            0   |              0 |   55   |            55   |                         34.5 |
| periodic_summary |           51.9 |              0 |   86.2 |            72.6 |                         49.2 |
| dense            |            1.7 |              0 |   30.4 |            30   |                         13.2 |
| hybrid           |            3.2 |              0 |   26.9 |            26.3 |                         11.7 |
| bm25             |            4   |              0 |   24.8 |            24   |                          9.9 |
| rolling_window   |            6.9 |              0 |   23.7 |            18.5 |                          4.9 |
| full_history     |           95.8 |              0 |   99.1 |            79.7 |                         55.6 |

## Cost rank (1 = cheapest)

| strategy         |   session_warm |   session_cold |   warm |   cold_sessions |   cold_sessions_conservative |
|:-----------------|---------------:|---------------:|-------:|----------------:|-----------------------------:|
| running_summary  |              7 |              5 |      3 |               1 |                            1 |
| periodic_summary |              3 |              6 |      1 |               2 |                            3 |
| dense            |              2 |              1 |      4 |               3 |                            2 |
| hybrid           |              4 |              2 |      5 |               4 |                            4 |
| bm25             |              5 |              3 |      6 |               5 |                            5 |
| rolling_window   |              6 |              4 |      7 |               6 |                            6 |
| full_history     |              1 |              7 |      2 |               7 |                            7 |

## Calls and input tokens per question, one call per user turn

| strategy         |   calls_per_q |   input_tokens_per_q |
|:-----------------|--------------:|---------------------:|
| running_summary  |           288 |     681613           |
| periodic_summary |           250 |          1.69841e+06 |
| dense            |           242 |     730933           |
| hybrid           |           242 |          1.1735e+06  |
| bm25             |           242 |          1.32954e+06 |
| rolling_window   |           242 |          1.83314e+06 |
| full_history     |           242 |          1.27264e+07 |

## Context size when the question is answered (prompt tokens of the answer call)

| strategy         |   answer_prompt_tokens_mean |    min |    max |   share_of_full_history_% |
|:-----------------|----------------------------:|-------:|-------:|--------------------------:|
| full_history     |                      105082 | 103706 | 105956 |                     100   |
| rolling_window   |                        7918 |   7614 |   8120 |                       7.5 |
| periodic_summary |                        6190 |   1100 |  12045 |                       5.9 |
| bm25             |                        2584 |   1240 |   3922 |                       2.5 |
| hybrid           |                        2319 |   1562 |   3447 |                       2.2 |
| dense            |                        2200 |   1400 |   3130 |                       2.1 |
| running_summary  |                        1108 |   1096 |   1137 |                       1.1 |
