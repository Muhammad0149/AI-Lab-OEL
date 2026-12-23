**C.4 Ablation over 21 cities, mean ± 95% CI**

_Muhammad Bin Aaqil (000000466455) | BESE 29 C | CS-370 AI_

| variant | nodes_expanded | h(start)/C* |
|---|---|---|
| PDT full | 49 ± 12 | 0.986 ± 0.011 |
| - payload weighting | 155 ± 53 | 0.804 ± 0.017 |
| - tour (next stop only) | 1362 ± 794 | 0.243 ± 0.055 |
| - Dijkstra legs (Manhattan) | 882 ± 414 | 0.474 ± 0.047 |
| - tolls in legs | 63 ± 20 | 0.971 ± 0.018 |
