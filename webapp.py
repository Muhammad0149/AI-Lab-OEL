"""OEL web frontend: a local server with a top-down map and a parameter panel.

    python webapp.py              # starts http://127.0.0.1:8000 and opens it in the browser
    python webapp.py --port 8050 --no-browser

Everything shown comes from this repo's own instance (oel_instance.py with our CMS ID) and search code.
The browser only draws; every plan, replan and comparison runs here in Python.
"""
import argparse
import json
import mimetypes
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import numpy as np

from agents import simple_reflex_run
from city import CMS_IDS, STAMP_LONG, City, generate_twists, seed_from
from heuristics import make_manhattan_nearest, make_pdr
from oel_instance import make_instance
from search import DeliveryProblem, best_first, bfs, calibrate_budget, greedy, ids, ucs

ROOT = Path(__file__).resolve().parent
WEB = ROOT / "web"
ALGOS = {"astar_pdt": "A* + own heuristic (PDT)", "astar_manhattan": "A* + Manhattan-nearest",
         "weighted_astar": "Weighted A* (w x PDT)", "greedy": "Greedy best-first (PDT)", "ucs": "UCS",
         "bfs": "BFS", "ids": "IDS", "reflex": "Simple reflex agent"}


# ------------------------------------------------------------------ instance and city
def instance_defaults():
    inst, _ = make_instance(CMS_IDS)
    return {
        "instance_id": inst["instance_id"], "slip_instance": inst["slip_probability"],
        "start": list(inst["start"]), "stops": [list(s) for s in inst["delivery_stops"]],
        "terrain": {k: float(v) for k, v in inst["terrain_cost"].items()},
        "oneway": True, "tolls": True, "drag": True, "seed": str(seed_from("twists", inst["instance_id"])),
        "timer": 0.3, "slip": inst["slip_probability"], "exec_seed": 1, "oneway_frac": 0.20, "toll_frac": 0.03,
        "alpha": 0.10, "weight": 1.8, "budget": "", "node_limit": 500_000, "algo": "astar_pdt",
    }


def build_city(prm):
    """Same steps as city.load_instance, with every value taken from the panel."""
    inst, grid = make_instance(CMS_IDS)
    grid = np.array(grid, dtype=int)
    n = grid.shape[0]
    start = tuple(int(x) for x in prm["start"])
    stops = [tuple(int(x) for x in s) for s in prm["stops"]]
    if not stops:
        raise ValueError("give at least one delivery stop")
    for p in [start] + stops:
        if not (0 <= p[0] < n and 0 <= p[1] < n):
            raise ValueError(f"cell {p} is outside the {n} x {n} grid (rows and columns 0 to {n - 1})")
        if grid[p] < 0:
            grid[p] = 0          # a depot or stop placed on a blocked cell becomes a road cell
    terrain = {k: float(prm["terrain"][k]) for k in ("road", "grass", "mud", "ford")}
    if min(terrain.values()) <= 0:
        raise ValueError("terrain costs must be above 0")
    alpha = float(prm["alpha"]) if prm["drag"] else 0.0
    ow_r, ow_c, tolls = generate_twists(grid, terrain, start, stops, int(prm["seed"]), float(prm["oneway_frac"]),
                                        float(prm["toll_frac"]), alpha)
    if not prm["oneway"]:
        ow_r, ow_c = {}, {}
    if not prm["tolls"]:
        tolls = {}
    city = City(grid, terrain, start, stops, oneway_rows=ow_r, oneway_cols=ow_c, tolls=tolls, alpha=alpha,
                name=f"instance {inst['instance_id']}")
    budget = str(prm.get("budget", "")).strip()
    if not prm["tolls"]:
        city.budget = None
    elif budget:
        if int(budget) < 0:
            raise ValueError("toll budget cannot be negative")
        city.budget = int(budget)
    else:
        city.budget = calibrate_budget(city)
    return city


def city_json(city):
    return {"n": city.n, "grid": city.grid.tolist(), "start": list(city.start), "stops": [list(s) for s in city.stops],
            "oneway_rows": city.oneway_rows, "oneway_cols": city.oneway_cols,
            "tolls": [[r, c, f] for (r, c), f in city.tolls.items()], "budget": city.budget, "alpha": city.alpha,
            "terrain": city.terrain_cost, "name": city.name}


# ------------------------------------------------------------------ search
def search(key, city, weight, node_limit, start=None, stops=None, budget=None):
    """Run one algorithm from (start, remaining stops, budget left). Returns (Result-like dict, problem)."""
    t0 = time.perf_counter()
    if key == "reflex":
        out = simple_reflex_run(city)
        return {"algo": ALGOS[key], "status": out["outcome"], "cells": [list(c) for c in out["trace"]],
                "cost": None, "steps": out["steps"], "expanded": None, "generated": None, "max_stored": None,
                "runtime_ms": round(1000 * (time.perf_counter() - t0), 2), "order": None, "tolls": None,
                "budget_left": None,
                "note": f"stuck in a loop of {len(out.get('loop', [])) - 1} moves" if out["outcome"] == "loop" else ""}
    p = DeliveryProblem(city, start=start, stops=stops, budget=budget)
    pdt = make_pdr(p)
    nl = int(node_limit) if node_limit else None
    if key == "astar_pdt":
        r = best_first(p, pdt, name="A* PDT", node_limit=nl)
    elif key == "astar_manhattan":
        r = best_first(p, make_manhattan_nearest(p), name="A* Manhattan", node_limit=nl)
    elif key == "weighted_astar":
        r = best_first(p, pdt, w_h=float(weight), name="Weighted A*", node_limit=nl)
    elif key == "greedy":
        r = greedy(p, pdt, node_limit=nl)
    elif key == "ucs":
        r = ucs(p, node_limit=nl)
    elif key == "bfs":
        r = bfs(p, node_limit=nl)
    elif key == "ids":
        r = ids(p, node_limit=nl)
    else:
        raise ValueError(f"unknown algorithm {key}")
    res = {"algo": ALGOS[key], "status": r.status, "cells": [], "cost": None, "steps": None, "expanded": r.expanded,
           "generated": r.generated, "max_stored": r.max_stored,
           "runtime_ms": round(1000 * (time.perf_counter() - t0), 2), "order": None, "tolls": None,
           "budget_left": None, "note": ""}
    if r.found:
        order, mask = [], p.initial()[1]
        for s in r.path[1:]:
            new = s[1] & ~mask
            order += [k for k in range(p.K) if new >> k & 1]
            mask = s[1]
        res.update(cells=[list(c) for c in p.cells(r.path)], cost=round(r.cost, 2), steps=len(r.path) - 1,
                   order=order, tolls=sum(city.toll_arr[s[0]] for s in r.path[1:]),
                   budget_left=r.path[-1][2] if p.use_budget else None)
    return res


def execute(city, prm):
    """Drive the plan move by move. With probability `slip` a wheel slip sends the vehicle to another
    legal neighbour; the agent then replans from where it is (cell, parcels left, budget left)."""
    rng = np.random.default_rng(int(prm.get("exec_seed", 1)))
    slip = float(prm["slip"])
    key = prm["algo"] if prm["algo"] != "reflex" else "astar_pdt"
    stops = [tuple(s) for s in city.stops]
    pos = tuple(city.start)
    left = [s for s in stops if s != pos]
    budget = city.budget
    use_budget = budget is not None
    plan = search(key, city, prm["weight"], prm["node_limit"], start=pos, stops=left, budget=budget)
    first = plan
    if not plan["cells"]:
        return {"plan": first, "frames": [], "summary": {"status": plan["status"]}}
    route = [tuple(c) for c in plan["cells"]]
    i = 0
    cost = 0.0
    tolls = 0
    replans = slips = 0
    expanded_total = plan["expanded"] or 0
    frames = [{"pos": list(pos), "cost": 0.0, "delivered": [], "budget": budget, "slip": False,
               "replan": False, "plan": [list(c) for c in route], "event": "start: plan ready"}]
    delivered = []
    for _ in range(4 * max(60, len(route))):
        if not left:
            break
        nxt = route[i + 1]
        moves = [(city.rc(j), base, toll) for j, base, toll, _a in city.adj[city.cid(pos)]
                 if not use_budget or toll <= budget]
        slipped = False
        if slip > 0 and rng.random() < slip:
            alts = [m for m in moves if m[0] != nxt]
            if alts:
                nxt = alts[int(rng.integers(len(alts)))][0]
                slipped = True
        base, toll = next((b, t) for c, b, t in moves if c == nxt)
        cost += base * (1.0 + city.alpha * len(left)) + toll
        tolls += toll
        if use_budget:
            budget -= toll
        pos = nxt
        event = ""
        if pos in left:
            left.remove(pos)
            delivered.append(stops.index(pos))
            event = f"delivered stop {stops.index(pos)}"
        replanned = False
        if slipped:
            slips += 1
            event = (event + "; " if event else "") + f"slip to {pos}"
            if left:
                plan = search(key, city, prm["weight"], prm["node_limit"], start=pos, stops=left, budget=budget)
                expanded_total += plan["expanded"] or 0
                replans += 1
                replanned = True
                if not plan["cells"]:
                    frames.append({"pos": list(pos), "cost": round(cost, 2), "delivered": list(delivered),
                                   "budget": budget, "slip": True, "replan": True, "plan": [],
                                   "event": event + f"; replan failed ({plan['status']})"})
                    break
                route, i = [tuple(c) for c in plan["cells"]], 0
                event += f"; replanned ({plan['expanded']} expanded)"
        else:
            i += 1
        frames.append({"pos": list(pos), "cost": round(cost, 2), "delivered": list(delivered), "budget": budget,
                       "slip": slipped, "replan": replanned, "plan": [list(c) for c in route[i:]], "event": event})
    status = "all delivered" if not left else "not finished"
    return {"plan": first, "frames": frames,
            "summary": {"status": status, "moves": len(frames) - 1, "cost": round(cost, 2), "slips": slips,
                        "replans": replans, "tolls": tolls, "expanded_total": expanded_total}}


# ------------------------------------------------------------------ HTTP
class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send_json(self, obj, status=200):
        data = json.dumps(obj, default=lambda o: o.item() if hasattr(o, "item") else str(o)).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/api/defaults":
            d = instance_defaults()
            self.send_json({"defaults": d, "algos": ALGOS, "stamp": STAMP_LONG, "city": city_json(build_city(d))})
            return
        if path == "/api/summary":
            f = ROOT / "results" / "results.json"
            self.send_json(json.loads(f.read_text(encoding="utf-8")) if f.exists() else {})
            return
        rel = "index.html" if path in ("/", "") else path.lstrip("/")
        f = (WEB / rel).resolve()
        if WEB not in f.parents or not f.is_file():
            self.send_error(404)
            return
        data = f.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", mimetypes.guess_type(str(f))[0] or "application/octet-stream")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        try:
            n = int(self.headers.get("Content-Length", 0))
            prm = json.loads(self.rfile.read(n) or b"{}")
            city = build_city(prm)
            if self.path == "/api/plan":
                res = search(prm["algo"], city, prm["weight"], prm["node_limit"])
                out = {"city": city_json(city), "result": res}
                if prm["algo"] != "reflex":
                    out["run"] = execute(city, prm)
                self.send_json(out)
            elif self.path == "/api/compare":
                rows = [search(k, city, prm["weight"], prm["node_limit"]) for k in ALGOS]
                self.send_json({"city": city_json(city), "results": rows})
            else:
                self.send_error(404)
        except Exception as e:  # shown in the page, the server keeps running
            self.send_json({"error": str(e)}, status=400)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args()
    server = ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
    url = f"http://127.0.0.1:{a.port}"
    print(f"OEL frontend running at {url}  (Ctrl+C to stop)")
    if not a.no_browser:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
