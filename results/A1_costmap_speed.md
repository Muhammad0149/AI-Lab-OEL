**A.1 Cost map: vectorised NumPy vs Python loop**

_Muhammad Bin Aaqil (000000466455) | BESE 29 C | CS-370 AI_

| grid | loop_ms | vectorised_ms | speedup | identical |
|---|---|---|---|---|
| 38x38 | 0.085 | 0.0032 | 26.5 | True |
| 100x100 | 0.617 | 0.0126 | 48.9 | True |
| 300x300 | 5.375 | 0.1069 | 50.3 | True |
| 1000x1000 | 65.346 | 3.571 | 18.3 | True |
