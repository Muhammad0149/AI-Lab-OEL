**B.5 IDS with a bounded transposition table vs A* with the same node limit**

_Muhammad Bin Aaqil (000000466455) | BESE 29 C | CS-370 AI_

| memory_limit_nodes | IDS_status | IDS_expanded | IDS_max_stored | IDS_time_s | A*(Manh)_status | A*(Manh)_stored | A*(PDT)_status | A*(PDT)_stored |
|---|---|---|---|---|---|---|---|---|
| none | found | 176663 | 3517 | 0.28 | found | 2267 | found | 185 |
| 3000 | found | 179489 | 3037 | 0.28 | found | 2267 | found | 185 |
| 2000 | found | 1222695 | 2037 | 1.98 | memory_limit | 2001 | found | 185 |
| 1000 | node_limit | 3000000 | 1034 | 4.53 | memory_limit | 1002 | found | 185 |
| 500 | node_limit | 3000000 | 529 | 4.44 | memory_limit | 501 | found | 185 |
| 200 | node_limit | 3000000 | 225 | 4.27 | memory_limit | 204 | found | 185 |
