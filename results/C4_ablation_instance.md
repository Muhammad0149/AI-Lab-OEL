**C.4 Ablation of the own heuristic (instance)**

_Muhammad Bin Aaqil (000000466455) | BESE 29 C | CS-370 AI_

| variant | h(start)/C* | expanded | cost | consistency_violations |
|---|---|---|---|---|
| PDT full | 0.924 | 92 | 222.8 | 0 |
| - payload weighting | 0.803 | 149 | 222.8 | 0 |
| - tour (next stop only) | 0.152 | 1091 | 222.8 | 0 |
| - Dijkstra legs (Manhattan) | 0.451 | 919 | 222.8 | 0 |
| - tolls in legs | 0.901 | 116 | 222.8 | 0 |
