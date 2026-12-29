"""Mini Tatkal rush: the same 10 AM crowd against five designs. Standard library only, seeded, well under a minute.
A simulation on a laptop. NOT IRCTC's code, traffic or capacity: every number under SETTINGS is made up.

  python3 tatkal_sim.py      # seed 1 + the range over 20 seeds -> ../results/results.json

A  open door       every tap goes straight to the booking database; check the berth count, then write
B  atomic berth    A, but check + write is one step
C  sold-out sign   B, plus a cached "this train is sold out" answer that never touches the database
D  waiting room    C, plus a line: joined before 10 = shuffled, later = in order; let in only as fast as the database works
E  bot filter      D, but most bot accounts are stopped before the line
"""
import heapq, json, random, statistics as st
from collections import deque
from multiprocessing import Pool
from pathlib import Path

# SETTINGS (illustrative)
TRAINS, BERTHS = 40, 250     # 10,000 Tatkal berths in total; some trains are far more popular than others
PEOPLE, BOTS = 30_000, 10_000
EARLY = 0.5                  # share of people already on the page before 10:00
CONNECTIONS = 25             # database connections = bookings worked on at the same time
WORK = (0.03, 0.07)          # seconds one attempt keeps a connection (average 0.05 -> about 500 attempts a second)
TIMEOUT = 10.0               # the app gives up and shows "High load, try again"
RETRY = (1.0, 3.0)           # the person taps again after this long
MAX_TRIES = 5
BOT_CAUGHT = 0.95            # share of bot accounts the filter stops (E)


def crowd(r):
    """(tap time, is bot, was early, train)"""
    pop = [1 / (i + 1) ** 0.7 for i in range(TRAINS)]
    kinds = [False] * PEOPLE + [True] * BOTS
    trains = r.choices(range(TRAINS), pop, k=len(kinds))
    out = []
    for bot, tr in zip(kinds, trains):
        early = bot or r.random() < EARLY
        t = r.uniform(0, 0.2) if bot else max(0.2, r.gauss(0.8, 0.4)) if early else r.expovariate(1 / 20)
        out.append((t, bot, early, tr))
    return out


def open_door(seed, atomic, sign):
    r = random.Random(seed); users = crowd(r); N = len(users)
    ev, n = [], 0
    def push(t, kind, u, k):
        nonlocal n; n += 1; heapq.heappush(ev, (t, n, kind, u, k))
    for u, x in enumerate(users): push(x[0], "tap", u, 1)
    q, free, left, sold = deque(), CONNECTIONS, [BERTHS] * TRAINS, []
    done, current, saw, answered = [False] * N, [1] * N, [False] * N, [0.0] * N
    work = wasted = 0
    def start(t):
        nonlocal free
        while free and q:
            u, k = q.popleft(); tr = users[u][3]
            if sign and left[tr] <= 0:                     # cheap answer, no connection used
                if not done[u] and current[u] == k: done[u] = True; answered[u] = t
                continue
            got = left[tr] > 0                             # the check
            if atomic and got: left[tr] -= 1               # check + write together
            free -= 1; push(t + r.uniform(*WORK), "got" if got else "none", u, k)
    while ev:
        t, _, kind, u, k = heapq.heappop(ev)
        if kind == "tap":
            if done[u]: continue
            current[u] = k; q.append((u, k)); push(t + TIMEOUT, "timeout", u, k); start(t)
        elif kind == "timeout":
            if not done[u] and current[u] == k:
                saw[u] = True; current[u] = -k
                if k < MAX_TRIES: push(t + r.uniform(*RETRY), "tap", u, k + 1)
                else: done[u] = True; answered[u] = t
        else:
            free += 1; work += 1; tr = users[u][3]
            listening = not done[u] and current[u] == k
            wasted += not listening
            if kind == "got" and listening:
                if not atomic: left[tr] -= 1               # the write, after the gap
                sold.append((t, u)); done[u] = True; answered[u] = t
            elif kind == "got" and atomic: left[tr] += 1   # nobody is waiting for it any more: release the berth
            elif listening: done[u] = True; answered[u] = t
            start(t)
    return report(users, sold, saw, answered, work, wasted)


def waiting_room(seed, filt):
    r = random.Random(seed); users = crowd(r); N = len(users)
    ok = [not (filt and x[1] and r.random() < BOT_CAUGHT) for x in users]
    early = [u for u in range(N) if ok[u] and users[u][2]]; r.shuffle(early)
    late = sorted((u for u in range(N) if ok[u] and not users[u][2]), key=lambda u: users[u][0])
    conn = [0.0] * CONNECTIONS; left, gone = [BERTHS] * TRAINS, [None] * TRAINS
    sold, answered, work = [], [0.0] * N, 0
    for u in early + late:
        joined, tr = (0.0 if users[u][2] else users[u][0]), users[u][3]
        if left[tr] == 0: answered[u] = max(joined, gone[tr]); continue      # told the moment the last berth went
        t = max(heapq.heappop(conn), joined) + r.uniform(*WORK); heapq.heappush(conn, t)
        work += 1; left[tr] -= 1; sold.append((t, u)); answered[u] = t
        if left[tr] == 0: gone[tr] = t
    return report(users, sold, [False] * N, answered, work, 0)


def report(users, sold, saw, answered, work, wasted):
    ppl = [u for u, x in enumerate(users) if not x[1]]
    wait = [answered[u] - (0 if users[u][2] else users[u][0]) for u in ppl]
    per = [0] * TRAINS
    for _, u in sold: per[users[u][3]] += 1
    return {"tickets_sold": len(sold), "berths_sold_twice": sum(max(0, p - BERTHS) for p in per),
            "berths_to_people": sum(not users[u][1] for _, u in sold), "berths_to_bots": sum(users[u][1] for _, u in sold),
            "people_who_saw_high_load": sum(saw[u] for u in ppl),
            "typical_wait_for_answer_s": round(st.median(wait), 1), "longest_wait_for_answer_s": round(max(wait), 1),
            "last_ticket_sold_s": round(max(t for t, _ in sold), 1),
            "database_attempts": work, "attempts_nobody_was_waiting_for": wasted}


DESIGNS = ["A open door", "B atomic berth", "C + sold-out sign", "D + waiting room", "E + bot filter"]
def job(a):
    d, s = a
    return waiting_room(s, d == 4) if d > 2 else open_door(s, d > 0, d > 1)

if __name__ == "__main__":
    jobs = [(d, s) for d in range(5) for s in range(1, 21)]
    with Pool(6) as p: res = p.map(job, jobs, chunksize=2)
    out = {}
    for d, name in enumerate(DESIGNS):
        runs = res[d * 20:d * 20 + 20]
        out[name] = {"seed_1": runs[0], "range_20_seeds": {k: [min(x[k] for x in runs), max(x[k] for x in runs)] for k in runs[0]}}
        print(name)
        for k, v in runs[0].items(): print(f"   {k:34} {v:>8}   range {out[name]['range_20_seeds'][k]}")
    p = Path(__file__).resolve().parent.parent / "results"; p.mkdir(exist_ok=True)
    (p / "results.json").write_text(json.dumps(out, indent=1) + "\n")
