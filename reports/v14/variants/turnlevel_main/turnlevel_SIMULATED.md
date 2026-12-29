# Turn-level and cold-session test (main sample, 120 questions) — SIMULATED

> **SIMULATED.** No API calls, no accuracy. Token counts are exact; cache hits follow stated assumptions.

Scenarios:

- `session_warm`: one call per session, cache never expires (the main design, baseline scenario)
- `session_cold`: one call per session, cache empty at each session start (no call can hit)
- `warm`: one call per user turn. Cache never expires (sessions replayed back to back).
- `cold_sessions`: one call per user turn. Cache is empty at the start of every session; warm inside a session.
- `cold_sessions_conservative`: one call per user turn. As cold_sessions, plus construction delay and 10% failed lookups (placeholder).

## Cost per question with caching (US$)

| strategy                |   session_warm |   session_cold |   warm |   cold_sessions |   cold_sessions_conservative |
|:------------------------|---------------:|---------------:|-------:|----------------:|-----------------------------:|
| dense_tail              |         0.0332 |         0.0332 | 0.0984 |          0.0984 |                       0.1105 |
| rolling_window_periodic |         0.0278 |         0.0879 | 0.051  |          0.1199 |                       0.2297 |
| hybrid_tail             |         0.0484 |         0.0484 | 0.1677 |          0.1677 |                       0.1798 |
| bm25_tail               |         0.0523 |         0.0523 | 0.189  |          0.189  |                       0.2011 |

## Cache-hit rate (%)

| strategy                |   session_warm |   session_cold |   warm |   cold_sessions |   cold_sessions_conservative |
|:------------------------|---------------:|---------------:|-------:|----------------:|-----------------------------:|
| dense_tail              |            0   |              0 |   25.1 |            25.1 |                         14   |
| rolling_window_periodic |           72.1 |              0 |   94   |            78.6 |                         54   |
| hybrid_tail             |            0   |              0 |   15.4 |            15.4 |                          8.6 |
| bm25_tail               |            0   |              0 |   13.8 |            13.8 |                          7.7 |

## Cost rank (1 = cheapest)

| strategy                |   session_warm |   session_cold |   warm |   cold_sessions |   cold_sessions_conservative |
|:------------------------|---------------:|---------------:|-------:|----------------:|-----------------------------:|
| dense_tail              |              2 |              1 |      2 |               1 |                            1 |
| rolling_window_periodic |              1 |              4 |      1 |               2 |                            4 |
| hybrid_tail             |              3 |              2 |      3 |               3 |                            2 |
| bm25_tail               |              4 |              3 |      4 |               4 |                            3 |

## Calls and input tokens per question, one call per user turn

| strategy                |   calls_per_q |   input_tokens_per_q |
|:------------------------|--------------:|---------------------:|
| dense_tail              |           246 |     739772           |
| rolling_window_periodic |           246 |          3.04706e+06 |
| hybrid_tail             |           246 |          1.20168e+06 |
| bm25_tail               |           246 |          1.34363e+06 |

## Context size when the question is answered (prompt tokens of the answer call)

| strategy                |   answer_prompt_tokens_mean |   min |   max |
|:------------------------|----------------------------:|------:|------:|
| rolling_window_periodic |                       12116 |  7562 | 21116 |
| bm25_tail               |                        2342 |   917 |  7978 |
| hybrid_tail             |                        2167 |   890 |  4728 |
| dense_tail              |                        1858 |   594 |  3736 |
