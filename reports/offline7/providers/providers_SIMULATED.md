# Cost per question by provider [SIMULATED]

Cache pattern chosen by each provider's cache lifetime; cost_best = cheaper of caching on/off.

| strategy                |   anthropic_sonnet55_1h |   anthropic_sonnet55_5m |   deepseek_v41_flash_offpeak |   deepseek_v4_flash_launch |   google_gemini38_flash |   openai_gpt56_terra |
|:------------------------|------------------------:|------------------------:|-----------------------------:|---------------------------:|------------------------:|---------------------:|
| bm25                    |                  2.9326 |                  2.843  |                       0.1696 |                     0.1594 |                  0.8856 |               2.9238 |
| bm25_tail               |                  2.9327 |                  2.9327 |                       0.189  |                     0.1742 |                  0.9745 |               2.9818 |
| dense                   |                  1.725  |                  1.5482 |                       0.0922 |                     0.0849 |                  0.4931 |               1.6201 |
| dense_tail              |                  1.725  |                  1.6495 |                       0.0984 |                     0.0897 |                  0.5216 |               1.7171 |
| full_history            |                 11.932  |                  7.9349 |                       0.4453 |                     0.6677 |                  2.8613 |               9.0116 |
| hybrid                  |                  2.6488 |                  2.4858 |                       0.1482 |                     0.1395 |                  0.7785 |               2.5667 |
| hybrid_tail             |                  2.6488 |                  2.6488 |                       0.1677 |                     0.1543 |                  0.868  |               2.6979 |
| periodic_summary        |                  2.3296 |                  1.6279 |                       0.094  |                     0.1088 |                  0.5681 |               1.8164 |
| rolling_window          |                  3.9767 |                  3.9767 |                       0.2411 |                     0.2273 |                  1.2458 |               4.0258 |
| rolling_window_periodic |                  3.0968 |                  2.1173 |                       0.1199 |                     0.1653 |                  0.7613 |               2.4058 |
| running_summary         |                  2      |                  1.5355 |                       0.091  |                     0.0742 |                  0.532  |               1.7182 |

## Rank (1 = cheapest)

| strategy                |   anthropic_sonnet55_1h |   anthropic_sonnet55_5m |   deepseek_v41_flash_offpeak |   deepseek_v4_flash_launch |   google_gemini38_flash |   openai_gpt56_terra |
|:------------------------|------------------------:|------------------------:|-----------------------------:|---------------------------:|------------------------:|---------------------:|
| bm25                    |                       7 |                       8 |                            8 |                          7 |                       8 |                    8 |
| bm25_tail               |                       8 |                       9 |                            9 |                          9 |                       9 |                    9 |
| dense                   |                       2 |                       2 |                            2 |                          2 |                       1 |                    1 |
| dense_tail              |                       1 |                       4 |                            4 |                          3 |                       2 |                    2 |
| full_history            |                      11 |                      11 |                           11 |                         11 |                      11 |                   11 |
| hybrid                  |                       5 |                       6 |                            6 |                          5 |                       6 |                    6 |
| hybrid_tail             |                       6 |                       7 |                            7 |                          6 |                       7 |                    7 |
| periodic_summary        |                       4 |                       3 |                            3 |                          4 |                       4 |                    4 |
| rolling_window          |                      10 |                      10 |                           10 |                         10 |                      10 |                   10 |
| rolling_window_periodic |                       9 |                       5 |                            5 |                          8 |                       5 |                    5 |
| running_summary         |                       3 |                       1 |                            1 |                          1 |                       3 |                    3 |
