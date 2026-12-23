**B.4 Faster but inadmissible searches return worse plans**

_Muhammad Bin Aaqil (000000466455) | BESE 29 C | CS-370 AI_

| search | cost | gap | gap_% | expanded | runtime_ms |
|---|---|---|---|---|---|
| A* PDT (admissible) | 222.8 | 0.0 | 0.0 | 92 | 0.29 |
| A* Sum-Manhattan (inadmissible) | 226.1 | 3.3 | 1.48 | 212 | 0.93 |
| Weighted A* 2 x Manhattan | 226.1 | 3.3 | 1.48 | 1353 | 3.82 |
| Weighted A* 3 x Manhattan | 229.4 | 6.6 | 2.96 | 1145 | 2.97 |
| Greedy PDT | 231.6 | 8.8 | 3.95 | 38 | 0.1 |
