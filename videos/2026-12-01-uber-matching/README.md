# Uber System Design: Why the Nearest Driver Isn't Yours

Video: (link added after upload)

In this lab you run the two experiments behind the video on your own laptop:

1. **Hexagon grid vs scanning every driver**: 50,000 fake drivers in a 30 km city. Find the nearest driver for 2,000 riders,
   once by measuring the distance to every driver, once by looking only in the rider's hexagon and its 6 neighbours.
2. **Nearest in metres vs nearest in minutes**: a small made-up road map with a river, a divided main road and one-way streets.
   How often is the car that's nearest in a straight line *not* the one that reaches you first?

Everything uses only the Python standard library. Nothing to install. The hexagon grid is hand-written (about 40 lines);
Uber's real one is the open-source [H3](https://github.com/uber/h3) library, which does the same job on the whole globe.

## What's in `code/`

| File | What it does |
|---|---|
| `hex_grid_lookup.py` | Spreads 10,000 / 50,000 / 100,000 drivers at random over a 30 km x 30 km square, puts each one in a hexagon (edge 460 m, close to H3 resolution 8), then times "check every driver" against "check 7 hexagons" for 2,000 riders. Also checks that both ways find the same driver. |
| `nearest_vs_fastest.py` | Builds a 4 km x 4 km road map (21 x 21 junctions), places 300 cars, and for 5,000 random riders compares the straight-line nearest car with the fastest car by travel time (Dijkstra on the road map). |
| `machine.py` | Records CPU, OS and Python version next to every result, so numbers can be traced. |

Both scripts print their results and write `results-<name>.json` and `run-<name>.log` next to themselves.

## Setup

You need Python 3.8 or newer (we used 3.15). Linux, macOS or Windows.

```bash
git clone https://github.com/StackTect/stacktect-labs.git
cd stacktect-labs/videos/2026-12-01-uber-matching/code
python3 hex_grid_lookup.py       # ~1 min (the slow part is the full scan, on purpose)
python3 nearest_vs_fastest.py    # ~3 s
```

## What to look for

**1. Scan every driver vs look up 7 hexagons** (2,000 riders per size)

| Drivers | Scan: ms per request | 7 hexagons: ms per request | Faster | Distance checks (scan vs grid) | Same driver found |
|---|---|---|---|---|---|
| 10,000 | 3.29 | 0.026 | 124x | 10,000 vs 43 | 100% |
| 50,000 | **11.9** | **0.107** | **111x** | 50,000 vs 214 | 100% |
| 100,000 | 23.3 | 0.255 | 91x | 100,000 vs 428 | 100% |

The grid checks about 234 times fewer drivers at every size. The scan's time grows with every driver you add (3 ms to 23 ms);
the grid only looks at the drivers who are actually near you. Times change with your machine; the checks don't.

**2. Nearest in a straight line vs fastest by road** (5,000 tries, 8 cars on the short list)

- The straight-line nearest car was **not** the fastest one in **61.4%** of tries.
- Most of those misses are small: a median of 0.37 minutes (about 20 seconds).
- But it was more than 1 minute slower in 18.4% of tries, and more than 2 minutes slower in 5.3%.
- Worst case: the straight-line nearest car needed 10.8 minutes (wrong side of the river), the fastest car 0.5 minutes.

So "nearest" has to mean nearest in minutes, not in metres.

## Try this

- In `hex_grid_lookup.py`, change `EDGE` to 200 m or 1,000 m. Smaller hexagons mean fewer drivers to check, but more often
  an empty first ring. Where is the sweet spot?
- Drivers in a real city bunch up in busy areas. Make 70% of them start near 3 "hot spots" and see what happens to the grid time.
- In `nearest_vs_fastest.py`, add more bridges or U-turns. How does the 61% change? Then give every road the same speed.

## Our results

Measured on 2026-11-29 (AMD Ryzen 7 7735U, Linux, Python 3.15.2), in `results/`:
- `hex-grid-results.json` and `hex-grid-output.txt`
- `nearest-vs-fastest-results.json` and `nearest-vs-fastest-output.txt`

The road-map test and the distance-check counts are deterministic (fixed seeds), so you should get the same numbers.
Only the milliseconds change per machine.

## Not in this lab

The video also covers ideas we did not run here: keeping live locations in memory with a side log, Uber's DeepETA model,
batched matching (the "you and Meera" example uses our own numbers, not Uber data), and the atomic assign that stops two
servers from giving the same car to two riders. The city, the 50,000 drivers and the update rates are illustrative.
The road map is made up and much simpler than a real city.

This is teaching code, **not production code**.
