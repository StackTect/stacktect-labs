# Why IRCTC Tatkal Jams at 10 AM: a small simulation

Video: https://youtu.be/En5q8oy4kig

The same 10 AM crowd (30,000 people, 10,000 bots, 10,000 berths on 40 trains) against five designs: open door, atomic berth, sold-out sign,
waiting room, bot filter.

**This is a made-up world, not IRCTC's code, traffic or capacity.** Every setting is at the top of `code/tatkal_sim.py`.

```bash
cd code
python3 tatkal_sim.py      # about 20 s, Python 3.8+, nothing to install; writes ../results/results.json
```

It prints seed 1 (used in the video) and the lowest and highest value over 20 seeds.

## What it simplifies
- The server never drops a request whose user has already left. Dropping those would soften the collapse.
- Every person retries up to 5 times, 1-3 s after an error. Payment time is not modelled.
- The bot filter is assumed to stop 95% of bot accounts. The waiting room itself never fails.
