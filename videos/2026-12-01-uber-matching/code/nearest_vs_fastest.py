"""Nearest in metres vs nearest in minutes: how often is the straight-line nearest car NOT the fastest one to reach you?
Run: python3 nearest_vs_fastest.py   (prints the results and writes results-nearest-vs-fastest.json + run-nearest-vs-fastest.log next to this file)

A small made-up road map (not a real city): a 21 x 21 grid of junctions, 200 m apart (4 km x 4 km).
- A river runs east-west through the middle; only 3 bridges cross it.
- A main road with a divider runs north-south down the middle: you can't turn across it, except at 3 U-turn points.
- Every second side street is one-way (alternating directions).
- Each road stretch gets a random speed (traffic): 12-35 km/h, main road 25-45 km/h.
Each try: one rider at a random junction, the 8 nearest cars by straight line within 1.5 km (the "short list"),
then Dijkstra from every car to the rider by travel time.
"""
import heapq, json, math, random, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from machine import info  # noqa: E402

N, STEP = 21, 200            # junctions per side, metres between junctions
RIVER_Y = 10.5               # between rows 10 and 11
BRIDGES = {3, 10, 17}        # columns with a bridge
MAIN_X = 10                  # the divided main road is column 10 (two carriageways: 10 = northbound, side 10.5 = southbound)
UTURNS = {2, 10, 18}         # rows where you can cross the divider
CARS, SHORTLIST, RADIUS = 300, 8, 1500
TRIES, SEED = 5_000, 7


def build(rng):
    """Directed graph: node -> list of (node, seconds). Nodes are (x, y, side); side 0 = normal, side 1 = southbound carriageway."""
    g = {}
    def add(a, b, metres, kmh):
        g.setdefault(a, []).append((b, metres / (kmh / 3.6)))
        g.setdefault(b, g.get(b, []))
    speed = lambda main=False: rng.uniform(25, 45) if main else rng.uniform(12, 35)
    for x in range(N):
        for y in range(N):
            a = (x, y, 0)
            # east-west streets: one-way on odd rows (alternating), two-way on even rows
            if x + 1 < N:
                b = (x + 1, y, 0)
                if x == MAIN_X or x + 1 == MAIN_X:
                    pass  # handled below: you can't drive straight across the divider
                elif y % 2 == 0:
                    add(a, b, STEP, speed()); add(b, a, STEP, speed())
                elif y % 4 == 1:
                    add(a, b, STEP, speed())
                else:
                    add(b, a, STEP, speed())
            # north-south streets (cross the river only at bridges)
            if y + 1 < N and (y + 1 > RIVER_Y > y) and x not in BRIDGES:
                continue
            if y + 1 < N:
                b = (x, y + 1, 0)
                if x == MAIN_X:
                    add(a, b, STEP, speed(True))                       # northbound carriageway
                    add((x, y + 1, 1), (x, y, 1), STEP, speed(True))    # southbound carriageway
                elif x % 2 == 0:
                    add(a, b, STEP, speed()); add(b, a, STEP, speed())
                elif x % 4 == 1:
                    add(a, b, STEP, speed())
                else:
                    add(b, a, STEP, speed())
    # side streets join the main road: west side joins the northbound lane, east side the southbound lane (left-hand traffic)
    for y in range(N):
        w, m, s, e = (MAIN_X - 1, y, 0), (MAIN_X, y, 0), (MAIN_X, y, 1), (MAIN_X + 1, y, 0)
        add(w, m, STEP, speed()); add(m, w, STEP, speed())
        add(e, s, STEP, speed()); add(s, e, STEP, speed())
        if y in UTURNS:
            add(m, s, 30, 10); add(s, m, 30, 10)
    return g


def pos(node):
    x, y, side = node
    return x * STEP + side * 20, y * STEP


def dijkstra(g, src, dst):
    dist, pq = {src: 0.0}, [(0.0, src)]
    while pq:
        d, u = heapq.heappop(pq)
        if u == dst:
            return d
        if d > dist.get(u, math.inf):
            continue
        for v, w in g.get(u, ()):
            nd = d + w
            if nd < dist.get(v, math.inf):
                dist[v] = nd
                heapq.heappush(pq, (nd, v))
    return math.inf


def main():
    rng = random.Random(SEED)
    g = build(rng)
    nodes = [n for n in g if n[2] == 0]
    differ, extra, tries, worst = 0, [], 0, None
    while tries < TRIES:
        rider = rng.choice(nodes)
        cars = rng.sample(nodes, CARS)
        rx, ry = pos(rider)
        near = sorted((math.dist(pos(c), (rx, ry)), c) for c in cars if c != rider)
        near = [c for d, c in near if d <= RADIUS][:SHORTLIST]
        if len(near) < 2:
            continue
        times = [(dijkstra(g, c, rider), i) for i, c in enumerate(near)]
        if math.isinf(min(times)[0]):
            continue
        tries += 1
        straight_t = times[0][0]               # near[0] = nearest in a straight line
        best_t, best_i = min(times)
        if best_i != 0:
            differ += 1
            extra.append(straight_t - best_t)
            if worst is None or straight_t - best_t > worst["extra_s"]:
                worst = {"extra_s": round(straight_t - best_t, 1), "straight_line_car_min": round(straight_t / 60, 1),
                         "fastest_car_min": round(best_t / 60, 1)}
    extra.sort()
    res = {"tries": tries, "straight_line_nearest_not_fastest_pct": round(100 * differ / tries, 1),
           "median_extra_minutes_when_wrong": round(extra[len(extra) // 2] / 60, 2) if extra else 0,
           "wrong_by_over_1_min_pct": round(100 * sum(1 for e in extra if e > 60) / tries, 1),
           "wrong_by_over_2_min_pct": round(100 * sum(1 for e in extra if e > 120) / tries, 1),
           "worst_case": worst}
    lines = [f"road map {N}x{N} junctions, {STEP} m apart; river with {len(BRIDGES)} bridges; divided main road with {len(UTURNS)} U-turns; "
             f"{CARS} cars; short list = {SHORTLIST} nearest within {RADIUS} m; {TRIES} tries, seed {SEED}",
             f"straight-line nearest car was NOT the fastest in {res['straight_line_nearest_not_fastest_pct']}% of tries",
             f"slower by more than 1 min in {res['wrong_by_over_1_min_pct']}% of tries, more than 2 min in {res['wrong_by_over_2_min_pct']}%",
             f"when it was wrong, it was slower by a median of {res['median_extra_minutes_when_wrong']} min (worst: {worst})"]
    print("\n".join(lines))
    out = {"machine": info(), "settings": {"grid": N, "step_m": STEP, "bridges": sorted(BRIDGES), "uturn_rows": sorted(UTURNS),
           "cars": CARS, "shortlist": SHORTLIST, "radius_m": RADIUS, "tries": TRIES, "seed": SEED}, "results": res}
    (HERE / "results-nearest-vs-fastest.json").write_text(json.dumps(out, indent=2) + "\n")
    (HERE / "run-nearest-vs-fastest.log").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
