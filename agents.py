"""Part A.4: a simple reflex agent, used to show why it fails in this city."""


def simple_reflex_run(city, max_steps=400):
    """Percept: current cell, the legal moves from it, positions of stops that still show a parcel,
    and whether a toll gate ahead is affordable.  Rule: take the legal move that most reduces the
    Manhattan distance to the nearest remaining stop (ties N, S, W, E); if none reduces it, take the first
    legal move.  The agent has no memory, so it cannot notice it is going round in circles."""
    remaining = list(city.stops)
    pos = city.start
    budget = city.budget or 0
    trace = [pos]
    seen = {}
    for step in range(max_steps):
        if pos in remaining:
            remaining = [s for s in remaining if s != pos]
        if not remaining:
            return {"outcome": "delivered", "steps": step, "trace": trace}
        key = (pos, tuple(remaining), budget)
        if key in seen:
            loop = trace[seen[key]:]
            return {"outcome": "loop", "steps": step, "trace": trace, "loop": loop,
                    "loop_start": seen[key], "remaining": remaining}
        seen[key] = step

        def dist(p):
            return min(abs(p[0] - s[0]) + abs(p[1] - s[1]) for s in remaining)

        here = dist(pos)
        moves = []
        for j, base, toll, a in city.adj[city.cid(pos)]:
            if toll > budget:
                continue
            moves.append((dist(city.rc(j)), a, city.rc(j), toll))
        if not moves:
            return {"outcome": "stuck", "steps": step, "trace": trace}
        better = [m for m in moves if m[0] < here]
        choice = min(better, key=lambda m: m[0]) if better else moves[0]
        budget -= choice[3]
        pos = choice[2]
        trace.append(pos)
    return {"outcome": "timeout", "steps": max_steps, "trace": trace}
