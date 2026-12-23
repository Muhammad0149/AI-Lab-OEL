"""Reproduces every table and figure of the OEL report.

    python run_all.py                     # full run (instance + 20 scenarios)
    python run_all.py --quick             # 5 scenarios, for a fast check
    python run_all.py --set terrain.mud=4 --set stop:1=5,6   # viva: change a parameter and rerun
"""
import argparse
import csv
import json
import sys
import time
from pathlib import Path

import numpy as np
from scipy import stats

from agents import simple_reflex_run
from city import STAMP, STAMP_LONG, City, load_instance, loop_cost_map, random_scenario, vectorised_cost_map
from cli import parse_overrides
from heuristics import (check_admissibility, check_consistency, make_manhattan_farthest, make_manhattan_nearest,
                        make_pdr, make_sum_inadmissible, weighted)
from search import DeliveryProblem, astar, bfs, dls, greedy, ids, measure, ucs

OUT = Path("results")


class Log:
    def __init__(self, path):
        self.f = open(path, "w", encoding="utf-8")

    def __call__(self, *a):
        s = " ".join(str(x) for x in a)
        print(s)
        self.f.write(s + "\n")
        self.f.flush()


def ci95(xs):
    xs = np.asarray([x for x in xs if x is not None and np.isfinite(x)], dtype=float)
    if len(xs) == 0:
        return float("nan"), float("nan"), 0
    m = float(xs.mean())
    if len(xs) < 2:
        return m, 0.0, len(xs)
    half = float(stats.t.ppf(0.975, len(xs) - 1) * xs.std(ddof=1) / np.sqrt(len(xs)))
    return m, half, len(xs)


def fmt_ci(xs, d=2):
    m, h, k = ci95(xs)
    return "n/a" if k == 0 else f"{m:.{d}f} ± {h:.{d}f}"


def write_table(log, name, rows, title):
    """CSV + Markdown, both stamped, and echo to the console."""
    if not rows:
        return
    cols = list(rows[0].keys())
    with open(OUT / f"{name}.csv", "w", newline="", encoding="utf-8") as f:
        f.write(f"# {STAMP_LONG}\n")
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
    lines = [f"**{title}**", "", f"_{STAMP_LONG}_", "", "| " + " | ".join(cols) + " |",
             "|" + "---|" * len(cols)]
    for r in rows:
        lines.append("| " + " | ".join("" if r[c] is None else str(r[c]) for c in cols) + " |")
    (OUT / f"{name}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    log("")
    log(f"== {title} ==   [{STAMP}]")
    widths = [max(len(str(c)), *(len(str(r[c])) for r in rows)) for c in cols]
    log("  ".join(str(c).ljust(w) for c, w in zip(cols, widths)))
    for r in rows:
        log("  ".join(str(r[c]).ljust(w) for c, w in zip(cols, widths)))


def algorithms(p, city, node_limit):
    """The six required algorithms. A* and Greedy use the group's own heuristic (PDT)."""
    h = make_pdr(p)
    return [("BFS", lambda: bfs(p)),
            ("UCS", lambda: ucs(p)),
            ("DLS", lambda: dls(p, 3 * city.n, node_limit=node_limit)),
            ("IDS", lambda: ids(p, node_limit=node_limit)),
            ("Greedy (PDT)", lambda: greedy(p, h)),
            ("A* (PDT)", lambda: astar(p, h))]


def heuristic_set(p):
    return [("PDT (own)", make_pdr(p)), ("Manhattan-nearest x cmin", make_manhattan_nearest(p)),
            ("Manhattan-farthest x cmin", make_manhattan_farthest(p))]


def ablation_set(p):
    return [("PDT full", make_pdr(p)),
            ("- payload weighting", make_pdr(p, payload=False)),
            ("- tour (next stop only)", make_pdr(p, tour=False)),
            ("- Dijkstra legs (Manhattan)", make_pdr(p, true_dist=False)),
            ("- tolls in legs", make_pdr(p, toll=False))]


# ====================================================================== Part A
def part_a(log, city, R):
    import matplotlib.pyplot as plt
    from viz import draw_city, draw_route, save
    rows = []
    grid = city.grid
    for size in [city.n, 100, 300, 1000]:
        reps = int(np.ceil(size / city.n))
        g = np.tile(grid, (reps, reps))[:size, :size]
        gl = g.tolist()
        tv = min(_time(lambda: vectorised_cost_map(g, city.terrain_cost)) for _ in range(7))
        tl = min(_time(lambda: loop_cost_map(gl, city.terrain_cost)) for _ in range(3))
        same = np.array_equal(vectorised_cost_map(g, city.terrain_cost), np.array(loop_cost_map(gl, city.terrain_cost)))
        rows.append({"grid": f"{size}x{size}", "loop_ms": round(tl * 1e3, 3), "vectorised_ms": round(tv * 1e3, 4),
                     "speedup": round(tl / tv, 1), "identical": same})
    write_table(log, "A1_costmap_speed", rows, "A.1 Cost map: vectorised NumPy vs Python loop")
    R["costmap_speed"] = rows
    fig, ax = plt.subplots(figsize=(4.2, 3.2))
    sizes = [int(r["grid"].split("x")[0]) for r in rows]
    ax.loglog(sizes, [r["loop_ms"] for r in rows], "o-", label="Python loop")
    ax.loglog(sizes, [r["vectorised_ms"] for r in rows], "s-", label="NumPy vectorised")
    ax.set_xlabel("grid side length")
    ax.set_ylabel("time (ms)")
    ax.set_title("Cost-map construction time", fontsize=9)
    ax.legend(fontsize=8)
    ax.grid(alpha=0.3)
    save(fig, OUT / "fig_costmap_speed.png")

    # A.4 simple reflex agent
    rr = simple_reflex_run(city)
    info = {"outcome": rr["outcome"], "steps_before_failure": rr["steps"]}
    if rr["outcome"] == "loop":
        info["loop_cells"] = [list(c) for c in rr["loop"]]
        info["remaining_stops"] = [list(c) for c in rr["remaining"]]
    R["reflex"] = info
    log(f"\n== A.4 Simple reflex agent ==   [{STAMP}]")
    log(json.dumps(info))
    fig, ax = plt.subplots(figsize=(5.2, 5.2))
    draw_city(ax, city, title="Simple reflex agent (no memory) in the instance city")
    draw_route(ax, rr["trace"], "#ff7f0e", "reflex agent trace", lw=2.2)
    if rr["outcome"] == "loop":
        draw_route(ax, rr["loop"] + [rr["loop"][0]], "#d62728", "repeating loop", lw=3.0)
    ax.legend(fontsize=7, loc="lower left")
    save(fig, OUT / "fig_reflex_agent.png")


def _time(fn):
    t0 = time.perf_counter()
    fn()
    return time.perf_counter() - t0


# ====================================================================== Part B
def part_b(log, city, R, node_limit):
    import matplotlib.pyplot as plt
    from viz import draw_city, draw_route, legend_items, save
    p = DeliveryProblem(city)
    res = {}
    rows = []
    for name, fn in algorithms(p, city, node_limit):
        r = measure(fn)
        r.algo = name
        res[name] = r
        rows.append(r.row())
    opt = res["UCS"].cost
    for row in rows:
        row["gap_to_opt_%"] = None if row["cost"] is None else round(100 * (row["cost"] - opt) / opt, 2) + 0.0
    write_table(log, "B1_instance_algorithms", rows, "B.1 All algorithms on the instance")
    R["instance_algorithms"] = rows
    R["optimal_cost"] = opt

    # heuristic comparison
    hrows = []
    s0 = p.initial()
    for name, h in heuristic_set(p):
        r = measure(lambda: astar(p, h))
        hrows.append({"heuristic": name, "h(start)": round(h(s0), 2), "h(start)/C*": round(h(s0) / opt, 3),
                      "cost": round(r.cost, 2), "expanded": r.expanded, "max_stored": r.max_stored,
                      "runtime_ms": round(r.runtime * 1e3, 2), "peak_kb": round(r.peak_kb, 1)})
    write_table(log, "B3_heuristics_instance", hrows, "B.3 Own heuristic vs baselines (A*, instance)")
    R["heuristics_instance"] = hrows

    # consistency / admissibility
    crow = []
    for name, h in heuristic_set(p) + [("Sum-Manhattan x mean (inadmissible)", make_sum_inadmissible(p))]:
        c = check_consistency(p, h)
        a = check_admissibility(p, h, n_samples=40)
        crow.append({"heuristic": name, "edges_checked": c["edges_checked"], "consistency_violations": c["violations"],
                     "admissibility_samples": a["samples"], "h>h*_cases": a["violations"],
                     "mean_h/h*": round(a["mean_h_over_hstar"], 3)})
    write_table(log, "B3_consistency", crow, "B.3 Consistency (exhaustive) and admissibility (sampled h*) tests")
    R["consistency"] = crow

    # inadmissible heuristic -> worse plan
    irows = []
    hp = make_pdr(p)
    cand = [("A* PDT (admissible)", lambda: astar(p, hp)),
            ("A* Sum-Manhattan (inadmissible)", lambda: astar(p, make_sum_inadmissible(p))),
            ("Weighted A* 2 x Manhattan", lambda: astar(p, weighted(make_manhattan_nearest(p), 2.0))),
            ("Weighted A* 3 x Manhattan", lambda: astar(p, weighted(make_manhattan_nearest(p), 3.0))),
            ("Greedy PDT", lambda: greedy(p, hp))]
    for name, fn in cand:
        r = measure(fn, memory=False)
        irows.append({"search": name, "cost": round(r.cost, 2), "gap": round(r.cost - opt, 2),
                      "gap_%": round(100 * (r.cost - opt) / opt, 2), "expanded": r.expanded,
                      "runtime_ms": round(r.runtime * 1e3, 2)})
    write_table(log, "B4_inadmissible", irows, "B.4 Faster but inadmissible searches return worse plans")
    R["inadmissible"] = irows

    # IDS under a memory limit vs A*
    mrows = []
    hm = make_manhattan_nearest(p)
    for lim in [None, 3000, 2000, 1000, 500, 200]:
        t0 = time.perf_counter()
        ri = ids(p, table_limit=lim, node_limit=node_limit)
        ti = time.perf_counter() - t0
        ra = astar(p, hm, mem_limit=lim)
        rp = astar(p, hp, mem_limit=lim)
        mrows.append({"memory_limit_nodes": "none" if lim is None else lim,
                      "IDS_status": ri.status, "IDS_expanded": ri.expanded, "IDS_max_stored": ri.max_stored,
                      "IDS_time_s": round(ti, 2), "A*(Manh)_status": ra.status, "A*(Manh)_stored": ra.max_stored,
                      "A*(PDT)_status": rp.status, "A*(PDT)_stored": rp.max_stored})
    write_table(log, "B5_ids_memory", mrows, "B.5 IDS with a bounded transposition table vs A* with the same node limit")
    R["ids_memory"] = mrows

    # pure tree IDS (O(depth) memory) on growing sub-problems along the optimal route
    trows = []
    path = res["A* (PDT)"].path
    cells = [city.rc(s[0]) for s in path]
    for d in [8, 12, 16, 20, 24, 28, 32]:
        if d >= len(cells):
            break
        sub = DeliveryProblem(city, stops=[cells[d]])
        rb = bfs(sub)
        t0 = time.perf_counter()
        rt = ids(sub, use_table=False, node_limit=node_limit)
        tt = time.perf_counter() - t0
        rg = ids(sub, use_table=True, node_limit=node_limit)
        ra = astar(sub, make_pdr(sub))
        trows.append({"route_step": d, "goal_depth(BFS)": len(rb.path) - 1, "IDS-tree_status": rt.status,
                      "IDS-tree_expanded": rt.expanded, "IDS-tree_max_stored": rt.max_stored,
                      "IDS-tree_time_s": round(tt, 3), "IDS-table_expanded": rg.expanded,
                      "IDS-table_max_stored": rg.max_stored, "A*_expanded": ra.expanded, "A*_max_stored": ra.max_stored})
    write_table(log, "B5_ids_tree", trows, "B.5 Pure tree IDS (memory O(depth)) vs A* on sub-goals along the route")
    R["ids_tree"] = trows

    # ablation on the instance
    arows = []
    for name, h in ablation_set(p):
        r = astar(p, h)
        arows.append({"variant": name, "h(start)/C*": round(h(s0) / opt, 3), "expanded": r.expanded,
                      "cost": round(r.cost, 2), "consistency_violations": check_consistency(p, h)["violations"]})
    write_table(log, "C4_ablation_instance", arows, "C.4 Ablation of the own heuristic (instance)")
    R["ablation_instance"] = arows

    # effect of each twist on the optimal plan
    trw = []
    variants = [("no twists", dict(oneway_rows={}, oneway_cols={}, tolls={}, alpha=0.0), False),
                ("one-way only", dict(tolls={}, alpha=0.0), False),
                ("tolls, no budget", dict(oneway_rows={}, oneway_cols={}, alpha=0.0), False),
                ("tolls + budget only", dict(oneway_rows={}, oneway_cols={}, alpha=0.0), True),
                ("payload drag only", dict(oneway_rows={}, oneway_cols={}, tolls={}), False),
                ("all three twists", {}, True)]
    for name, kw, use_b in variants:
        c2 = city.with_changes(**kw)
        p2 = DeliveryProblem(c2, use_budget=use_b)
        r = astar(p2, make_pdr(p2))
        tolls = sum(c2.toll_arr[s[0]] for s in r.path[1:])
        trw.append({"variant": name, "cost": round(r.cost, 2), "steps": len(r.path) - 1, "tolls_paid": tolls,
                    "states_expanded": r.expanded, "stop_order": _order(p2, r.path)})
    write_table(log, "B2_twist_effect", trw, "B.2 How each twist changes the optimal plan (A* PDT)")
    R["twist_effect"] = trw

    # route figure
    fig, axes = plt.subplots(2, 2, figsize=(10, 10))
    show = [("A* (PDT)", "#d62728"), ("BFS", "#1f77b4"), ("Greedy (PDT)", "#2ca02c"), ("DLS", "#9467bd")]
    for ax, (name, col) in zip(axes.ravel(), show):
        r = res[name]
        draw_city(ax, city, title=f"{name}: cost {r.cost:.1f}, {len(r.path) - 1} moves, {r.expanded} expanded")
        draw_route(ax, p.cells(r.path), col, name, lw=2.2)
    axes[0, 0].legend(handles=legend_items(), fontsize=6, loc="lower left", ncol=2)
    fig.suptitle(f"Routes on the instance city ({city.name})", fontsize=11)
    save(fig, OUT / "fig_routes.png")
    fig, ax = plt.subplots(figsize=(6, 6))
    draw_city(ax, city, title="A* (PDT) vs BFS vs Greedy on one map")
    for (name, col), off in zip(show[:3], (-0.15, 0.0, 0.15)):
        draw_route(ax, p.cells(res[name].path), col, f"{name} ({res[name].cost:.1f})", offset=off)
    ax.legend(fontsize=7, loc="lower left")
    save(fig, OUT / "fig_routes_overlay.png")

    fig, ax = plt.subplots(figsize=(5, 3.4))
    lims = [str(r["memory_limit_nodes"]) for r in mrows]
    ax.bar(lims, [r["IDS_expanded"] for r in mrows], color="#9467bd")
    ax.set_yscale("log")
    ax.set_xlabel("memory limit (stored nodes)")
    ax.set_ylabel("IDS nodes expanded (log)")
    for i, r in enumerate(mrows):
        ax.text(i, r["IDS_expanded"], "A* ok" if r["A*(Manh)_status"] == "found" else "A* fails",
                ha="center", va="bottom", fontsize=7)
    ax.set_title("IDS under a memory limit (A* with Manhattan for comparison)", fontsize=9)
    save(fig, OUT / "fig_ids_memory.png")
    return res


def _order(p, path):
    order, mask = [], 0
    for s in path:
        new = s[1] & ~mask
        for i in range(p.K):
            if (new >> i) & 1:
                order.append(i)
        mask = s[1]
    return "-".join(map(str, order))


# ====================================================================== Part C
def part_c(log, city, R, n_scen, node_limit):
    import matplotlib.pyplot as plt
    from viz import save
    algos = ["BFS", "UCS", "DLS", "IDS", "Greedy (PDT)", "A* (PDT)"]
    data = {a: {"cost": [], "ratio": [], "expanded": [], "runtime": [], "peak_kb": [], "found": 0} for a in algos}
    hnames = [n for n, _ in heuristic_set(DeliveryProblem(city))] + ["Sum-Manhattan (inadmissible)"]
    hdata = {n: {"expanded": [], "gap%": [], "runtime": []} for n in hnames}
    abl = {}
    scen_rows = []
    cities = [("instance", city)] + [(f"s{k:02d}", random_scenario(k, city.terrain_cost)) for k in range(1, n_scen + 1)]
    for label, c in cities:
        p = DeliveryProblem(c)
        res = {}
        for name, fn in algorithms(p, c, node_limit):
            r = measure(fn)
            res[name] = r
        opt = res["UCS"].cost
        for name in algos:
            r = res[name]
            d = data[name]
            d["expanded"].append(r.expanded)
            d["runtime"].append(r.runtime * 1e3)
            d["peak_kb"].append(r.peak_kb)
            if r.found:
                d["found"] += 1
                d["cost"].append(r.cost)
                d["ratio"].append(r.cost / opt)
        for name, h in heuristic_set(p) + [("Sum-Manhattan (inadmissible)", make_sum_inadmissible(p))]:
            r = measure(lambda: astar(p, h), memory=False)
            hdata[name]["expanded"].append(r.expanded)
            hdata[name]["gap%"].append(100 * (r.cost - opt) / opt)
            hdata[name]["runtime"].append(r.runtime * 1e3)
        for name, h in ablation_set(p):
            r = astar(p, h)
            abl.setdefault(name, {"expanded": [], "h0": []})
            abl[name]["expanded"].append(r.expanded)
            abl[name]["h0"].append(h(p.initial()) / opt)
        scen_rows.append({"scenario": label, "n": c.n, "stops": len(c.stops), "budget": c.budget,
                          "optimal_cost": round(opt, 2), "A*_expanded": res["A* (PDT)"].expanded,
                          "UCS_expanded": res["UCS"].expanded, "IDS_status": res["IDS"].status})
        log(f"  scenario {label}: n={c.n} stops={len(c.stops)} C*={opt:.1f}  [{STAMP}]")
    write_table(log, "C2_scenarios_list", scen_rows, f"C.2 Instance + {n_scen} random scenarios")
    rows = []
    for a in algos:
        d = data[a]
        rows.append({"algorithm": a, "solved": f"{d['found']}/{len(cities)}", "path_cost": fmt_ci(d["cost"], 1),
                     "cost/optimal": fmt_ci(d["ratio"], 3), "nodes_expanded": fmt_ci(d["expanded"], 0),
                     "runtime_ms": fmt_ci(d["runtime"], 2), "peak_memory_kb": fmt_ci(d["peak_kb"], 1)})
    write_table(log, "C2_algorithms_ci", rows, f"C.2 Mean ± 95% CI over {len(cities)} cities (instance + {n_scen})")
    R["scenario_algorithms"] = rows
    hrows = [{"heuristic (A*)": n, "nodes_expanded": fmt_ci(hdata[n]["expanded"], 0),
              "cost_gap_%": fmt_ci(hdata[n]["gap%"], 2), "runtime_ms": fmt_ci(hdata[n]["runtime"], 2)}
             for n in hnames]
    write_table(log, "C2_heuristics_ci", hrows, f"B.3/C.2 Heuristics over {len(cities)} cities, mean ± 95% CI")
    R["scenario_heuristics"] = hrows
    arows = [{"variant": n, "nodes_expanded": fmt_ci(v["expanded"], 0), "h(start)/C*": fmt_ci(v["h0"], 3)}
             for n, v in abl.items()]
    write_table(log, "C4_ablation_ci", arows, f"C.4 Ablation over {len(cities)} cities, mean ± 95% CI")
    R["scenario_ablation"] = arows
    R["n_cities"] = len(cities)

    fig, axes = plt.subplots(1, 4, figsize=(14, 3.4))
    metrics = [("expanded", "nodes expanded (log)", True), ("runtime", "runtime ms (log)", True),
               ("peak_kb", "peak memory KB (log)", True), ("ratio", "path cost / optimal", False)]
    cols = ["#1f77b4", "#ff7f0e", "#9467bd", "#8c564b", "#2ca02c", "#d62728"]
    for ax, (k, lab, logy) in zip(axes, metrics):
        ms = [ci95(data[a][k]) for a in algos]
        ax.bar(range(len(algos)), [m[0] for m in ms], yerr=[m[1] for m in ms], color=cols, capsize=3)
        ax.set_xticks(range(len(algos)))
        ax.set_xticklabels([a.replace(" (PDT)", "") for a in algos], rotation=40, fontsize=7)
        ax.set_title(lab, fontsize=9)
        if logy:
            ax.set_yscale("log")
        if k == "ratio":
            ax.set_ylim(0.9, max(1.1, max(m[0] + m[1] for m in ms) * 1.05))
    fig.suptitle(f"Algorithms over {len(cities)} cities (mean, 95% CI)", fontsize=10)
    fig.tight_layout(rect=(0, 0.04, 1, 0.95))
    save(fig, OUT / "fig_scenarios.png")

    fig, ax = plt.subplots(figsize=(6, 3.2))
    names = list(abl.keys()) + ["Manhattan-nearest", "Manhattan-farthest"]
    vals = [ci95(abl[n]["expanded"]) for n in abl] + [ci95(hdata[hnames[1]]["expanded"]), ci95(hdata[hnames[2]]["expanded"])]
    ax.barh(range(len(names)), [v[0] for v in vals], xerr=[v[1] for v in vals], color="#d62728", capsize=3)
    ax.set_yticks(range(len(names)))
    ax.set_yticklabels(names, fontsize=8)
    ax.invert_yaxis()
    ax.set_xscale("log")
    ax.set_xlabel("A* nodes expanded (mean, 95% CI, log)")
    ax.set_title("Ablation of the own heuristic and baselines", fontsize=9)
    save(fig, OUT / "fig_ablation.png")


def main():
    global OUT
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true", help="5 scenarios instead of 20")
    ap.add_argument("--scenarios", type=int, default=20)
    ap.add_argument("--node-limit", type=int, default=3_000_000)
    ap.add_argument("--set", action="append", default=[], help="instance override, e.g. terrain.mud=4")
    ap.add_argument("--out", default="results")
    a = ap.parse_args()
    OUT = Path(a.out)
    OUT.mkdir(exist_ok=True)
    log = Log(OUT / "console_log.txt")
    t0 = time.time()
    log("=" * 78)
    log(f"CS-370 OEL - Autonomous Delivery Agent   |   {STAMP_LONG}")
    log("=" * 78)
    ov = parse_overrides(a.set)
    inst, city = load_instance(ov)
    R = {"stamp": STAMP_LONG, "overrides": {k: str(v) for k, v in ov.items()}, "instance": inst,
         "city": {k: (list(v) if isinstance(v, tuple) else v) for k, v in city.summary().items()}}
    R["city"]["stops"] = [list(s) for s in city.stops]
    log("Instance:", json.dumps(inst))
    log("City with twists:", json.dumps(R["city"]))
    part_a(log, city, R)
    part_b(log, city, R, a.node_limit)
    part_c(log, city, R, 5 if a.quick else a.scenarios, a.node_limit)
    R["total_runtime_s"] = round(time.time() - t0, 1)
    (OUT / "results.json").write_text(json.dumps(R, indent=2, default=str), encoding="utf-8")
    log(f"\nDone in {R['total_runtime_s']} s. Tables and figures are in {OUT}/   [{STAMP}]")


if __name__ == "__main__":
    sys.exit(main())
