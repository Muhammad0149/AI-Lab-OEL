"""Builds the OEL report (IEEE format) from the tables and figures in ../results.

    pip install python-docx
    python run_all.py              # first, from the repository root
    python report/make_report.py   # writes report/OEL_Report_000000466455.docx (+ .pdf if MS Word is installed)
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from ieee import IEEEDoc, read_csv, to_pdf  # noqa: E402

RES = HERE.parent / "results"
STAMP = "Muhammad Bin Aaqil (000000466455) | BESE 29 C | CS-370 AI"
OUT = HERE / "OEL_Report_000000466455.docx"

d = IEEEDoc(STAMP)
d.title("Autonomous Delivery Agent on a Twisted Grid City:\nSearch, Heuristics and Memory Limits",
        ["Muhammad Bin Aaqil", "CMS ID 000000466455, BESE 29 C",
         "CS-370 Artificial Intelligence, Open Ended Lab"])

d.abstract(
    "A delivery vehicle must visit three stops on a 38×38 grid city generated from our CMS ID. The city has "
    "four terrain types, blocked cells and two assigned twists: one-way streets and toll gates with a budget. "
    "We add a third twist, payload drag, where every step costs more while parcels are still on board. We "
    "formulate the task as a search problem whose state holds the position, the set of delivered stops and "
    "the remaining toll budget, and implement BFS, UCS, DLS, IDS, Greedy best-first and A* from scratch. Our "
    "heuristic PDT (payload-weighted Dijkstra tour) solves a relaxed problem exactly, so it is admissible "
    "and consistent; an exhaustive test finds zero consistency violations. On the instance A*+PDT finds the "
    "optimal plan (cost 222.8) after 92 expansions, against 3,058 for UCS and 176,663 for IDS. Over the "
    "instance and 20 seeded cities it expands 49 ± 12 states (UCS: 2,519 ± 1,312). An inadmissible "
    "heuristic returns plans 7.7 ± 4.4% more expensive, and IDS needs about 1.2 million expansions when "
    "memory is capped at 2,000 states.",
    "uninformed search, A*, admissible heuristic, iterative deepening, route planning, NumPy")

# ---------------------------------------------------------------------------------------------- I
d.section("Introduction")
d.para("The lab asks for an agent that plans a delivery route in a grid city. Our instance (id `94656f99`) "
       "is produced by the course generator from CMS ID 000000466455: a 38×38 grid with 23.4% blocked "
       "cells, terrain costs road 3, grass 6, mud 8 and ford 9, a depot at (19, 27) and stops at (17, 25), "
       "(23, 10) and (23, 27). Two twists are assigned: *one-way streets* and *toll gates with a budget*. "
       "Section II covers Part A (cost map, PEAS, environment and agent type). Section III formulates the "
       "search problem, the algorithms and our heuristic. Section IV gives the experiments of Part C on "
       "the instance and 20 seeded scenarios. Every number in this report is produced by one command, "
       "`python run_all.py`, and every table, figure and log line carries the stamp in the footer.")
d.para("**Twists as implemented.** One-way streets: 20% of the rows and of the columns (8 + 8) get a fixed "
       "direction, chosen with a seed derived from the instance, and the generator checks that the depot "
       "and all stops stay strongly connected. Toll gates: 3% of the free cells (33 gates), placed on road "
       "cells, each charging 2–6 when entered. The budget is half the tolls the unconstrained optimum "
       "would pay, raised one unit at a time until the city is solvable; for the instance it is 2. "
       "**Own twist, payload drag:** all parcels are loaded at the depot, and a move into a cell costs "
       "base × (1 + α·k) + toll, where k is the number of parcels still on board and α = 0.10. The order "
       "of stops now matters even when the leg lengths are equal.")

# ---------------------------------------------------------------------------------------------- II
d.section("Part A: Environment and Agent")
d.sub("Cost map with NumPy")
h_cm, rows_cm = read_csv(RES / "A1_costmap_speed.csv")
sp = [float(r[3]) for r in rows_cm]
d.para("The grid holds terrain codes. The cost map is one fancy-indexing step through a lookup table "
       "(`lut[grid]`, with blocked cells mapped to ∞), compared with a double Python loop. Both give "
       "identical maps (Table I). The vectorised version is "
       f"{min(sp):.0f}–{max(sp):.0f} times faster. The gain is largest at 300×300 and falls at "
       "1000×1000, where both versions are limited by memory traffic rather than by the interpreter.")
d.table(["grid", "loop (ms)", "NumPy (ms)", "speed-up", "identical"], rows_cm,
        "Cost map: Python loop vs NumPy", widths=[1.1, 1, 1, 0.9, 0.9])

d.sub("PEAS description (with both twists)")
d.table(["", "Description"], [
    ["Performance", "Minimise total cost Σ base·(1+α·k) + tolls; deliver all 3 stops; toll spending ≤ budget; "
                    "never drive against a one-way street"],
    ["Environment", "38×38 grid; road / grass / mud / ford and blocked cells; 8 one-way rows and 8 one-way "
                    "columns; 33 toll gates (fee 2–6), budget 2; depot and 3 stops"],
    ["Actuators", "Move N, S, E or W to a free neighbour where the one-way rule allows; pay a toll on entering "
                  "a gate; hand over a parcel on reaching a stop"],
    ["Sensors", "Own cell (GPS), the map with terrain, one-way directions and gates, the set of delivered "
                "stops, remaining budget, parcels on board"]],
    "PEAS of the delivery agent", widths=[0.9, 2.6], size=7.5)

d.sub("Environment classification")
d.para("For the planning task of this lab the environment is *fully observable* (the whole map, the "
       "twists and the stops are known), *deterministic* (a move always lands where intended), "
       "*sequential*, *static* while the agent plans, *discrete* (cells and four moves), *known* and "
       "*single-agent*. The instance also names an interceptor adversary and a slip probability of 0.1; "
       "once those are switched on (as in the semester project) the environment becomes stochastic, "
       "multi-agent and dynamic, and the agent has to replan. The planner in this lab is the component "
       "that replanning calls.")

d.sub("Agent type and a failing simple reflex agent")
d.para("Costs, a budget and an order-dependent payload penalty mean the agent must compare whole futures, "
       "so it is a *model-based, utility-based (goal-based with cost) problem-solving agent*: it keeps the "
       "state (cell, delivered set, budget) and searches its model for the cheapest plan. To show why "
       "less is not enough we ran a *simple reflex agent* whose rule is: take the legal move that most "
       "reduces the Manhattan distance to the nearest undelivered stop, otherwise the first legal move. "
       "It has no memory. On the instance it is stuck after four steps, oscillating between (17, 27) and "
       "(16, 27) because a one-way column and blocked cells sit between it and stop 0 (Fig. 1); all three "
       "stops stay undelivered. A memoryless rule cannot detect the loop, let alone plan around the "
       "one-way street or the budget.")
d.figure(RES / "fig_reflex_agent.png", "The simple reflex agent on the instance: after four moves it "
         "oscillates between two cells next to a one-way column and never reaches a stop.", width=3.0)

# ---------------------------------------------------------------------------------------------- III
d.section("Part B: Search")
d.sub("Problem formulation")
d.bullets([
    "**State** s = (cell, mask, b): the current cell, a bit mask of delivered stops (stop i delivered when "
    "bit i is set) and the toll budget b still available. For the instance there are 1,104 free cells × "
    "8 masks × 3 budget values.",
    "**Initial state** (depot, 0, B). **Goal test** mask = 111 (all stops delivered; no return to the depot).",
    "**Actions** moves to the four neighbours that are free, inside the grid, allowed by the one-way rule, "
    "and whose toll t satisfies t ≤ b. Entering a stop sets its bit.",
    "**Step cost** c(s, s′) = base(cell′)·(1 + α·(K − |mask|)) + toll(cell′), with K = 3."])
d.para("Because the budget is part of the state, two visits to the same cell with different budgets are "
       "different states, which is what makes the toll twist correct for graph search.")

d.sub("Algorithms")
d.para("All six algorithms are written from scratch on the same `DeliveryProblem` interface. *BFS* is a "
       "graph search with a FIFO queue and goal test on generation; it minimises the number of moves, not "
       "cost. *UCS*, *Greedy* and *A\\** share one best-first routine with a binary heap and lazy deletion, "
       "ordered by g, h and g + h. *DLS* is an iterative depth-first search with an explicit stack; a "
       "transposition table keeps the smallest depth at which each state was reached and prunes repeats "
       "at an equal or greater depth. *IDS* runs DLS with limits 0, 1, 2, … and returns the first "
       "(shallowest) solution. DLS alone uses limit 3n = 114, so it finds a long and expensive path. "
       "Nodes expanded and generated, the largest number of stored states, wall time and peak memory "
       "(`tracemalloc`, in a second run so tracing does not distort the time) are recorded for each run.")
h, rows = read_csv(RES / "B1_instance_algorithms.csv",
                   ["algo", "cost", "steps", "expanded", "generated", "max_stored", "runtime_s", "peak_kb",
                    "gap_to_opt_%"])
d.table(["Algorithm", "Cost", "Moves", "Expanded", "Generated", "Max stored", "Time (s)", "Peak KB",
         "Gap %"], rows, "All algorithms on the instance", wide=True,
        widths=[1.3, 0.8, 0.7, 0.9, 0.9, 0.9, 0.8, 0.8, 0.7])
d.para("Table III shows the expected pattern. UCS and A* are optimal; BFS and IDS return the fewest-move "
       "plan, which is 2.5% more expensive because it crosses mud and grass. A* expands 33 times fewer "
       "states than UCS and IDS repeats its shallow levels so often that it expands 1,900 times more than "
       "A*. Greedy is the fastest but 4% from optimal.")

d.sub("Own heuristic: Payload-weighted Dijkstra Tour (PDT)")
d.para("PDT is built in two steps before the search starts. (1) For every stop j and every load level k "
       "it runs one reverse Dijkstra on the directed city graph with edge weight base·(1 + α·k) + toll, "
       "giving D_k[j][x], the cheapest cost from cell x to stop j while carrying k parcels. One-way streets "
       "and blocked cells are respected; only the budget is ignored. (2) A dynamic program over subsets "
       "gives T[m][i], the cheapest way to finish all stops not in m after delivering stop i, pricing each "
       "leg with the load really on board. Then")
d.equation("h(x, m) = min_{j ∉ m} ( D_{K−|m|}[j][x] + T[m ∪ {j}][j] ),   h(x, full) = 0", 1)
d.para("With K = 3 there are 4 load levels × 3 stops = 12 Dijkstra runs and 24 tour entries, computed once "
       "in milliseconds; during search h is a table lookup.")
d.para("**Admissibility.** Let P′ be the problem P with the budget constraint removed (tolls are still "
       "paid as costs). Every plan feasible in P is feasible in P′ with the same cost, so the optimal "
       "cost-to-go in P′ is a lower bound on the optimal cost-to-go h\\*(s) in P. In P′ the load on board "
       "depends only on the mask, so an optimal plan from (x, m) is a choice of next stop j, a cheapest "
       "path to j at load K − |m| (exactly D), and an optimal completion from j (exactly T by the DP). "
       "Hence h(x, m) equals the optimal cost-to-go in P′, and h(s) ≤ h\\*(s).")
d.para("**Consistency.** h is the exact cost-to-go function of P′, so it satisfies the Bellman equation "
       "of P′: h(s) ≤ c(s, s′) + h(s′) for every edge of P′. Each edge of P is also an edge of P′ with the "
       "same cost (dropping the budget only adds edges), so the inequality holds for every edge of P, and "
       "h(goal) = 0. We also tested it: the checker enumerates every reachable (cell, mask) pair and every "
       "legal move, 23,320 edges on the instance, and finds no violation (Table IV). On 40 sampled "
       "states h/h\\* is 0.95 on average and never above 1.")
d.para("**Baselines.** Manhattan distance to the nearest (or farthest) undelivered stop times the cheapest "
       "terrain cost 3. Both are admissible and consistent but weak: they ignore blocked cells, one-way "
       "streets, terrain, payload and the remaining tour.")
h1, r1 = read_csv(RES / "B3_heuristics_instance.csv", ["heuristic", "h(start)/C*", "expanded", "max_stored",
                                                        "runtime_ms", "peak_kb"])
h2, r2 = read_csv(RES / "B3_consistency.csv", ["heuristic", "consistency_violations", "h>h*_cases"])
viol = {r[0]: (r[1], r[2]) for r in r2}
rows = [[r[0].replace(" x cmin", ""), r[1], r[2], r[3], r[4], r[5], viol[r[0]][0]] for r in r1]
sumrow = [r for r in r2 if r[0].startswith("Sum")][0]
rows.append(["Sum-Manhattan (inadm.)", "-", "-", "-", "-", "-", sumrow[1]])
d.table(["Heuristic", "h0/C*", "Exp.", "Stored", "ms", "KB", "Viol."], rows,
        "A* heuristics on the instance (C* = 222.8)", widths=[1.35, 0.5, 0.45, 0.55, 0.4, 0.45, 0.45], size=7)
d.para("PDT starts at 92% of the optimal cost and expands 15 times fewer states than the best baseline, "
       "with 16 times less peak memory.")

d.sub("An inadmissible heuristic gives a worse plan")
d.para("Summing the Manhattan distances to *all* remaining stops and multiplying by the mean terrain cost "
       "with full load overestimates: on 22 of 40 sampled states h > h\\*, and it breaks consistency on "
       "6,227 edges. A* with it stops at a plan of cost 226.1 instead of 222.8, a gap of 3.3 (1.5%). "
       "Weighted A* (w·h, w = 2, 3) and Greedy show the same trade of optimality for speed (Table V). "
       "Over the 21 cities the inadmissible heuristic is 7.7 ± 4.4% above optimal (Table IX).")
h, rows = read_csv(RES / "B4_inadmissible.csv", ["search", "cost", "gap", "gap_%", "expanded"])
d.table(["Search", "Cost", "Gap", "Gap %", "Exp."], rows, "Inadmissible and weighted searches",
        widths=[1.7, 0.5, 0.45, 0.5, 0.45])

d.sub("IDS under a memory limit")
d.para("We cap the number of states a search may store. For IDS the cap is the size of its transposition "
       "table (its stack is at most the depth); for A* it is the frontier plus the closed set, and A* "
       "stops with *memory_limit* when the cap is passed. Table VI shows the trade-off. With 2,000 stored "
       "states IDS still finds the plan by re-expanding states it had to forget (1.2 M expansions, 7 times "
       "more than unlimited), while A* with a Manhattan heuristic fails. Below 1,000 IDS exhausts the "
       "3-million node budget. A* with PDT never stores more than 185 states, so a good heuristic beats "
       "the memory problem better than iterative deepening does.")
h, rows = read_csv(RES / "B5_ids_memory.csv")
d.table(["Mem. cap", "IDS status", "IDS exp.", "IDS stored", "IDS s", "A*(Manh)", "stored", "A*(PDT)",
         "stored"], rows, "IDS and A* with a cap on stored states (instance)", wide=True,
        widths=[0.8, 0.9, 0.9, 0.8, 0.6, 1.0, 0.7, 0.8, 0.7])
d.para("Without any table IDS is a pure tree search with memory equal to the depth. Table VII runs it to "
       "intermediate goals along the optimal route: memory stays at the depth (18 states), but expansions "
       "grow by about 15× for every four extra moves (154,176 at depth 18, against 19 for A*).")
h, rows = read_csv(RES / "B5_ids_tree.csv", ["goal_depth(BFS)", "IDS-tree_expanded", "IDS-tree_max_stored",
                                              "IDS-table_expanded", "A*_expanded"])
d.table(["Depth", "Tree IDS exp.", "Stored", "IDS+table exp.", "A* exp."], rows,
        "Tree IDS vs IDS with table vs A*", widths=[0.5, 0.85, 0.55, 0.9, 0.6])

# ---------------------------------------------------------------------------------------------- IV
d.section("Part C: Experiments")
d.sub("Set-up")
d.para("Besides the instance we generate 20 scenarios with seeds derived from the CMS ID: grids of 14–19 "
       "cells, 3–5 stops, the instance's terrain costs and the same twist procedure (one-way streets, "
       "tolls, calibrated budget, payload drag). Each algorithm runs on all 21 cities with a limit of 3 "
       "million expansions. We report the mean and a 95% confidence interval from the t-distribution "
       "(20 degrees of freedom). Runs were made on a Windows 11 laptop with Python 3.13; the full "
       "pipeline takes about one minute.")
d.sub("Algorithms across 21 cities")
h, rows = read_csv(RES / "C2_algorithms_ci.csv")
d.table(["Algorithm", "Solved", "Path cost", "Cost / opt.", "Expanded", "Time (ms)", "Peak KB"], rows,
        "Algorithms over the instance and 20 scenarios (mean ± 95% CI)", wide=True,
        widths=[1.1, 0.6, 1.0, 1.0, 1.2, 1.0, 1.0])
d.figure(RES / "fig_scenarios.png", "Nodes expanded, runtime, peak memory (log scales) and cost relative "
         "to the optimum over 21 cities, mean with 95% CI.", wide=True, width=6.9)
d.para("The ranking from the instance holds on every scenario family (Table VIII, Fig. 2). A* with PDT is "
       "optimal on all 21 cities and expands 49 ± 12 states, about 50 times fewer than UCS. DLS fails on "
       "3 of 21 cities where the depth limit is too small and costs 1.86 times the optimum where it "
       "succeeds. BFS and IDS give identical fewest-move plans, 7.4% above optimal. Fig. 3 draws the "
       "routes of A*, BFS and Greedy on the instance; the per-algorithm panels, including the 114-move "
       "DLS route, are in `results/fig_routes.png`.")
d.figure(RES / "fig_routes_overlay.png", "Routes of A* (PDT), BFS and Greedy (PDT) on the instance. Triangles "
         "mark one-way rows and columns, yellow squares toll gates, the star the depot; numbers are stops.",
         width=3.2)
h, rows = read_csv(RES / "C2_heuristics_ci.csv")
d.table(["Heuristic (A*)", "Expanded", "Gap %", "ms"], [[r[0].replace(" x cmin", ""), *r[1:]] for r in rows],
        "Heuristics over 21 cities", widths=[1.3, 0.8, 0.8, 0.7], size=7)

d.sub("Ablation of PDT")
d.para("We remove one component of PDT at a time (Table X). Dropping the tour term (next stop only) "
       "costs the most: 28 times more expansions, because h then ignores the stops that come after the "
       "next one. Replacing the Dijkstra legs with Manhattan distance costs 18×, dropping the payload "
       "weighting 3×, and dropping tolls from the legs 1.3×. Every variant stays admissible (all plans "
       "optimal), so the differences are only in effort.")
h1, r1 = read_csv(RES / "C4_ablation_instance.csv", ["variant", "h(start)/C*", "expanded"])
h2, r2 = read_csv(RES / "C4_ablation_ci.csv", ["variant", "nodes_expanded", "h(start)/C*"])
rows = [[a[0].replace("- ", "− "), a[1], a[2], b[2], b[1]] for a, b in zip(r1, r2)]
d.table(["Variant", "h0/C*", "Exp.", "h0/C* (21)", "Exp. (21)"], rows,
        "PDT ablation: instance and 21 cities", widths=[1.15, 0.45, 0.4, 0.85, 0.75], size=7)

d.sub("Effect of each twist")
d.para("Table XI switches twists on one at a time on the instance. One-way streets add 7 to the cost. "
       "Tolls without a budget are paid five times because they sit on short road links; with the budget "
       "of 2 the plan avoids them all and takes four extra moves (cost 189). Payload drag alone adds 25 "
       "to the cost, since every early move is carried with a full load. Together the twists raise the "
       "optimum from 167 to 222.8 (+33%) and the A* effort from 42 to 92 expansions. The visiting order "
       "0 → 2 → 1 stays the same here, because stop 1 is far to the west.")
h, rows = read_csv(RES / "B2_twist_effect.csv", ["variant", "cost", "steps", "tolls_paid", "states_expanded"])
d.table(["Variant", "Cost", "Moves", "Tolls", "A* exp."], rows, "Optimal plan as twists are added",
        widths=[1.45, 0.5, 0.5, 0.45, 0.55])

# ---------------------------------------------------------------------------------------------- V
d.section("Reproducibility")
d.para("`python run_all.py` rebuilds every table (CSV and Markdown) and figure in `results/` and writes "
       "`results.json` and a console log, all stamped. For the viva a parameter is changed on the command "
       "line, for example `--set terrain.mud=4`, `--set stop:1=5,6`, `--set budget=6` or "
       "`--set alpha=0.2`; the whole pipeline reruns in about one minute, well inside five. Seeds come from "
       "the CMS ID, so two runs give the same plans and counts; only times vary slightly.")

d.section("Conclusion")
d.para("A relaxed-problem heuristic that keeps the structure of the twists (directed Dijkstra legs, "
       "load-dependent costs and the tour over the remaining stops) makes A* optimal and roughly 50 times "
       "cheaper than UCS on this family of cities, while staying provably admissible and consistent. "
       "Uninformed searches are correct but expensive: IDS saves memory only by repeating work, and under "
       "a tight memory cap it runs out of time. The main limitation of PDT is its table of K + 1 Dijkstra "
       "maps per stop and 2^K tour entries, which is cheap for the 3–5 stops used here but grows "
       "exponentially with the number of stops.")

d.references([
    "S. Russell and P. Norvig, *Artificial Intelligence: A Modern Approach*, 4th ed. Pearson, 2021, ch. 2–3.",
    "P. E. Hart, N. J. Nilsson and B. Raphael, \"A formal basis for the heuristic determination of minimum "
    "cost paths,\" *IEEE Trans. Syst. Sci. Cybern.*, vol. 4, no. 2, pp. 100–107, 1968.",
    "R. E. Korf, \"Depth-first iterative-deepening: An optimal admissible tree search,\" *Artificial "
    "Intelligence*, vol. 27, no. 1, pp. 97–109, 1985.",
    "E. W. Dijkstra, \"A note on two problems in connexion with graphs,\" *Numerische Mathematik*, vol. 1, "
    "pp. 269–271, 1959.",
    "C. R. Harris et al., \"Array programming with NumPy,\" *Nature*, vol. 585, pp. 357–362, 2020.",
])

d.save(OUT)
print("wrote", OUT)
pdf, pages = to_pdf(OUT)
if pdf:
    print("wrote", pdf, "-", pages, "pages")
