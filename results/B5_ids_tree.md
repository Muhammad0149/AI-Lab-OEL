**B.5 Pure tree IDS (memory O(depth)) vs A* on sub-goals along the route**

_Muhammad Bin Aaqil (000000466455) | BESE 29 C | CS-370 AI_

| route_step | goal_depth(BFS) | IDS-tree_status | IDS-tree_expanded | IDS-tree_max_stored | IDS-tree_time_s | IDS-table_expanded | IDS-table_max_stored | A*_expanded | A*_max_stored |
|---|---|---|---|---|---|---|---|---|---|
| 8 | 4 | found | 23 | 4 | 0.0 | 22 | 17 | 4 | 16 |
| 12 | 8 | found | 190 | 8 | 0.0 | 145 | 67 | 9 | 29 |
| 16 | 6 | found | 69 | 6 | 0.0 | 59 | 29 | 6 | 24 |
| 20 | 8 | found | 209 | 8 | 0.0 | 157 | 80 | 8 | 28 |
| 24 | 10 | found | 679 | 10 | 0.001 | 368 | 131 | 11 | 29 |
| 28 | 14 | found | 10196 | 14 | 0.015 | 1526 | 249 | 15 | 45 |
| 32 | 18 | found | 154176 | 18 | 0.199 | 4313 | 379 | 19 | 59 |
