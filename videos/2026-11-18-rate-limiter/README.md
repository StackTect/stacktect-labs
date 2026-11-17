# Design a Rate Limiter: Why 20 Requests Got Past a Limit of 10

Video: https://youtu.be/XMZQIOnD1r0

In this lab you run the two experiments behind the video on your own laptop:

1. **Rate limiter**: a fixed window and a token bucket side by side on a simulated clock (the window boundary trick included),
   then a real token-bucket server on `127.0.0.1` that answers `200 OK` or `429 Too Many Requests` with a `Retry-After` header.
2. **Consistent hashing**: 100,000 keys spread over 4 servers, then a 5th server joins. How many keys have to move with plain
   modulo hashing, and how many with a hash ring?

Everything uses only the Python standard library. Nothing to install, and each script finishes in a few seconds.

## What's in `code/`

| File | What it does |
|---|---|
| `rate_limiter.py` | `TokenBucket` (10 tokens, +5 per second) and `FixedWindow` (10 per 1 s window). Runs the simulation, then starts a tiny HTTP server on a random local port and sends it 30 requests back to back, waits 1 s and sends 7 more. |
| `consistent_hashing.py` | Hashes `user:0` ... `user:99999` (md5, first 8 bytes) onto 4 servers, adds a 5th, and counts the keys that moved: modulo, a ring with 1 point per server, and a ring with 100 virtual nodes per server. |
| `machine.py` | Records CPU, OS and Python version next to every result, so numbers can be traced. |

Both scripts print their results and write `results-<name>.json` and `run-<name>.log` next to themselves.

## Setup

You need Python 3.8 or newer (we used 3.14). Linux, macOS or Windows.

```bash
git clone https://github.com/StackTect/stacktect-labs.git
cd stacktect-labs/videos/2026-11-18-rate-limiter/code
python3 rate_limiter.py          # ~2 s
python3 consistent_hashing.py    # ~3 s
```

## What to look for

**1. A burst of 30 requests in one second** (evenly spaced, simulated clock)

| | allowed | 429 |
|---|---|---|
| Fixed window (10 / s) | 10 | 20 |
| Token bucket (10 tokens, +5 / s) | 14 | 16 |

The token bucket lets the first 11 through (10 saved tokens plus one that dripped back), then one more each time a token drips back.
A short burst, then the steady rate.

**2. A normal user**: 4 requests per second for 3 seconds. Both allow all 12. Normal users never notice the limiter.

**3. The window boundary problem**: 10 requests between 0.90 and 0.99 s, then 10 more between 1.00 and 1.09 s.

| | allowed |
|---|---|
| Fixed window | **20** (the counter resets at 1.00 s, so every window still says 10) |
| Token bucket | 10 |

That's 2x the limit in 0.19 s, and no rule is broken. This is the bug from the video's flash sale.

**4. A real server** (token bucket, 10 tokens, +5 per second): one client sends 30 requests back to back.
- The first 10 get `200 OK`, the other 20 get `429 Too Many Requests`. The first 429 is request number 11.
- Every 429 has the header `Retry-After: 1`. The real wait is shorter, but the header counts in whole seconds, so the server rounds up.
- After waiting 1 second, 7 more requests: 5 pass and 2 get 429, because only 5 tokens came back.

**5. Consistent hashing** (100,000 keys, 4 to 5 servers; ideal = 1 key in 5 = 20% move)

| Method | Keys that moved | Load per server after |
|---|---|---|
| Modulo (`hash % n`) | 79.94% | even (19.9% to 20.1%) |
| Hash ring, 1 point per server | 19.73% | very uneven (3.9% to 34.4%) |
| Hash ring, 100 virtual nodes per server | **19.41%** | fairly even (16.8% to 23.3%) |

Virtual nodes are why the ring moves few keys *and* keeps the load fair.

## Try this

- Change `CAPACITY` and `REFILL` at the top of `rate_limiter.py` and run again. What happens to the burst?
- The video's question: a bucket of 10 tokens, +5 per second, quiet for one hour. How many requests in the next second?
  Make the simulation wait an hour (the bucket never holds more than `CAPACITY`) and check your answer.
- In `consistent_hashing.py`, try 10 or 1,000 virtual nodes and compare the load spread.

## Our results

Measured on 2026-10-24 (AMD Ryzen 7 7735U, Linux, Python 3.14.8), in `results/`:
- `rate-limiter-results.json` and `rate-limiter-output.txt` (every simulated request with its tokens left)
- `consistent-hashing-results.json` and `consistent-hashing-output.txt`

The counts are deterministic (simulated clock, fixed keys), so you should get the same ones. Only the real server's timing
changes per run and machine: the 30 requests took 49.3 ms in our recorded run (and about 17 ms on a rerun).

## Not in this lab

The video also shows ideas we did not run here: sliding window log and counter, Redis with `INCR` or a Lua script for shared
counters across servers, the race condition between two servers, and fail open vs fail closed. The flash sale, the phones, the
log file and the traffic/memory estimates in the video are illustrative, not measured.

This is teaching code, **not production code**: the limiter keeps one bucket in memory for one client and has no persistence.
