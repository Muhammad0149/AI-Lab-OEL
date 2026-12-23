**B.3 Own heuristic vs baselines (A*, instance)**

_Muhammad Bin Aaqil (000000466455) | BESE 29 C | CS-370 AI_

| heuristic | h(start) | h(start)/C* | cost | expanded | max_stored | runtime_ms | peak_kb |
|---|---|---|---|---|---|---|---|
| PDT (own) | 205.8 | 0.924 | 222.8 | 92 | 185 | 0.3 | 20.9 |
| Manhattan-nearest x cmin | 12.0 | 0.054 | 222.8 | 1946 | 2267 | 5.14 | 354.9 |
| Manhattan-farthest x cmin | 63.0 | 0.283 | 222.8 | 1418 | 1741 | 3.42 | 343.3 |
