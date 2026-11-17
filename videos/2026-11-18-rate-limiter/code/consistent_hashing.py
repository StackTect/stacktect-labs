"""Modulo hashing vs a consistent-hash ring: how many of 100,000 keys move when a 5th server joins.
Run: python3 consistent_hashing.py   (prints the results and writes results-consistent-hashing.json + run-consistent-hashing.log next to this file)"""
import bisect, hashlib, json, sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from machine import info  # noqa: E402

KEYS = [f"user:{i}" for i in range(100_000)]


def h(s: str) -> int:
    return int.from_bytes(hashlib.md5(s.encode()).digest()[:8], "big")


def modulo(n):
    return {k: f"server-{h(k) % n}" for k in KEYS}


def ring(servers, vnodes):
    points = sorted((h(f"{s}#{v}"), s) for s in servers for v in range(vnodes))
    hashes = [p[0] for p in points]
    def owner(k):
        i = bisect.bisect(hashes, h(k)) % len(points)
        return points[i][1]
    return {k: owner(k) for k in KEYS}


def stats(before, after, n):
    moved = sum(before[k] != after[k] for k in KEYS)
    load = Counter(after.values())
    pct = {s: round(100 * c / len(KEYS), 2) for s, c in sorted(load.items())}
    return {"moved": moved, "moved_pct": round(100 * moved / len(KEYS), 2), "ideal_moved_pct": round(100 / n, 2),
            "load_pct_after": pct, "min_load_pct": min(pct.values()), "max_load_pct": max(pct.values())}


def main():
    four = [f"server-{i}" for i in range(4)]
    five = four + ["server-4"]
    res = {"machine": info(), "keys": len(KEYS), "hash": "md5, first 8 bytes", "servers": "4 -> 5",
           "modulo": stats(modulo(4), modulo(5), 5)}
    for v in (1, 100):
        res[f"ring_{v}_vnodes"] = stats(ring(four, v), ring(five, v), 5)
    lines = [json.dumps(res, indent=2)]
    print(lines[0])
    (HERE / "results-consistent-hashing.json").write_text(json.dumps(res, indent=2) + "\n")
    (HERE / "run-consistent-hashing.log").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
