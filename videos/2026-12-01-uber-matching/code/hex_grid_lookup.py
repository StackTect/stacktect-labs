"""Find nearby drivers: scan every driver vs look up 7 hexagons (a hand-written hex grid, the idea behind Uber's H3).
Run: python3 hex_grid_lookup.py   (prints the results and writes results-hex-grid.json + run-hex-grid.log next to this file)

City: a 30 km x 30 km square (about the size of Bengaluru), positions in metres. Drivers are spread at random (uniform),
which is simpler than a real city (real drivers bunch up in busy areas). Hexagon edge = 460 m, close to H3 resolution 8.
"""
import json, math, random, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from machine import info  # noqa: E402

CITY = 30_000          # metres
EDGE = 460.0           # hexagon edge (and centre-to-corner) in metres
REQUESTS = 2_000       # rider taps per test
SEED = 42

# --- the hex grid: pointy-top hexagons in axial coordinates (q, r) ---------------------------------------------------------
SQ3 = math.sqrt(3)


def cell_of(x, y):
    """Which hexagon a point (metres) falls in."""
    q = (SQ3 / 3 * x - y / 3) / EDGE
    r = (2 / 3 * y) / EDGE
    # round fractional cube coordinates to the nearest hexagon
    cx, cz = q, r
    cy = -cx - cz
    rx, ry, rz = round(cx), round(cy), round(cz)
    dx, dy, dz = abs(rx - cx), abs(ry - cy), abs(rz - cz)
    if dx > dy and dx > dz:
        rx = -ry - rz
    elif dy > dz:
        ry = -rx - rz
    else:
        rz = -rx - ry
    return rx, rz


NEIGHBOURS = [(1, 0), (1, -1), (0, -1), (-1, 0), (-1, 1), (0, 1)]


def ring(cell, k):
    """The hexagons exactly k steps away (k=1: 6 cells, k=2: 12 cells)."""
    if k == 0:
        return [cell]
    q, r = cell[0] + NEIGHBOURS[4][0] * k, cell[1] + NEIGHBOURS[4][1] * k
    out = []
    for d in range(6):
        for _ in range(k):
            out.append((q, r))
            q, r = q + NEIGHBOURS[d][0], r + NEIGHBOURS[d][1]
    return out


def build_index(drivers):
    index = {}
    for i, (x, y) in enumerate(drivers):
        index.setdefault(cell_of(x, y), []).append(i)
    return index


def nearest_scan(drivers, px, py):
    """The naive way: measure the distance to every driver."""
    best, best_d = -1, float("inf")
    for i, (x, y) in enumerate(drivers):
        d = (x - px) ** 2 + (y - py) ** 2
        if d < best_d:
            best, best_d = i, d
    return best, len(drivers)


def nearest_grid(drivers, index, px, py):
    """The grid way: your hexagon + its 6 neighbours; add rings until someone is found."""
    c = cell_of(px, py)
    checked, best, best_d, k = 0, -1, float("inf"), 0
    cells = 0
    while best < 0 or k <= 1:
        for cell in ring(c, k):
            cells += 1
            for i in index.get(cell, ()):
                x, y = drivers[i]
                d = (x - px) ** 2 + (y - py) ** 2
                checked += 1
                if d < best_d:
                    best, best_d = i, d
        k += 1
        if k > 50:
            break
    return best, checked, cells


def run(n, rng, log):
    drivers = [(rng.uniform(0, CITY), rng.uniform(0, CITY)) for _ in range(n)]
    t0 = time.perf_counter()
    index = build_index(drivers)
    build_ms = (time.perf_counter() - t0) * 1000
    riders = [(rng.uniform(2_000, CITY - 2_000), rng.uniform(2_000, CITY - 2_000)) for _ in range(REQUESTS)]

    t0 = time.perf_counter()
    scan = [nearest_scan(drivers, x, y) for x, y in riders]
    scan_ms = (time.perf_counter() - t0) * 1000 / REQUESTS

    t0 = time.perf_counter()
    grid = [nearest_grid(drivers, index, x, y) for x, y in riders]
    grid_ms = (time.perf_counter() - t0) * 1000 / REQUESTS

    same = sum(1 for a, b in zip(scan, grid) if a[0] == b[0])
    checks_grid = sum(g[1] for g in grid) / REQUESTS
    seven = sum(1 for g in grid if g[2] == 7) / REQUESTS
    res = {"drivers": n, "requests": REQUESTS, "scan_ms_per_request": round(scan_ms, 4), "grid_ms_per_request": round(grid_ms, 4),
           "speedup": round(scan_ms / grid_ms, 1), "checks_scan": n, "checks_grid_avg": round(checks_grid, 1),
           "checks_ratio": round(n / checks_grid, 1), "same_nearest_driver_pct": round(100 * same / REQUESTS, 2),
           "answered_with_7_cells_pct": round(100 * seven, 2), "index_build_ms": round(build_ms, 1),
           "hexagons_with_drivers": len(index)}
    line = (f"{n:>7,} drivers | scan {scan_ms:8.3f} ms/request | 7 hexagons {grid_ms:6.3f} ms/request | {res['speedup']:6.1f}x faster | "
            f"checks {n:,} vs {checks_grid:,.0f} ({res['checks_ratio']}x fewer) | same driver {res['same_nearest_driver_pct']}%")
    print(line)
    log.append(line)
    return res


def main():
    rng = random.Random(SEED)
    log = [f"hex edge {EDGE} m, city {CITY / 1000:.0f} km x {CITY / 1000:.0f} km, {REQUESTS} requests per size, seed {SEED}"]
    print(log[0])
    results = [run(n, rng, log) for n in (10_000, 50_000, 100_000)]
    out = {"machine": info(), "settings": {"city_m": CITY, "hex_edge_m": EDGE, "requests": REQUESTS, "seed": SEED,
           "drivers_spread": "uniform random"}, "results": results}
    (HERE / "results-hex-grid.json").write_text(json.dumps(out, indent=2) + "\n")
    (HERE / "run-hex-grid.log").write_text("\n".join(log) + "\n")


if __name__ == "__main__":
    main()
