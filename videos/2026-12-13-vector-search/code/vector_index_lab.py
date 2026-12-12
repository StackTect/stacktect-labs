"""Vector search lab: how slow is "check every vector" for 10k / 100k / 1M products, and what does an index buy (speed)
and cost (missed answers = recall, build time, memory)?

- Data (--data): REAL all-MiniLM-L6-v2 embeddings of the SIMULATED catalogue from make_catalogue.py.
  Without --data it makes random clustered vectors instead (quick test only: recall looks too good there, not used in the video).
- Check every vector: one query vs all vectors (dot product = cosine on unit vectors), top 10.
- Index: IVF (inverted file) in plain numpy: k-means into 1,000 lists ("aisles"); a search only opens the `nprobe` closest lists.
  HNSW (what most vector databases use) needs a library, so it is not measured here; IVF shows the same trade-off:
  check far fewer vectors, sometimes miss the true best match.
- Recall@10 = share of the true top 10 (check every vector) that the index also returns.
Usage: python3 vector_index_lab.py --data data/embeddings-v2-1000000.npy --out ../results/my-run.txt
"""
import argparse, os, platform, time
import numpy as np

p = argparse.ArgumentParser()
p.add_argument("--n", type=int, default=1_000_000)
p.add_argument("--dim", type=int, default=384)
p.add_argument("--centres", type=int, default=2000)
p.add_argument("--noise", type=float, default=1.0, help="spread around a centre, relative to the centre's length")
p.add_argument("--lists", type=int, default=1000)
p.add_argument("--queries", type=int, default=200)
p.add_argument("--out", default=None)
p.add_argument("--data", default=None, help="embeddings-<n>.npy from make_catalogue.py (then --n/--centres/--noise unused)")
a = p.parse_args()
rng = np.random.default_rng(42)
lines = []


def log(s=""):
    print(s, flush=True)
    lines.append(s)


def unit(x):
    return x / np.linalg.norm(x, axis=1, keepdims=True)


def make(n, centres):
    out = np.empty((n, a.dim), np.float32)
    for i in range(0, n, 100_000):
        m = min(100_000, n - i)
        c = centres[rng.integers(0, len(centres), m)]
        out[i:i + m] = unit(c + a.noise * rng.standard_normal((m, a.dim), dtype=np.float32) / np.sqrt(a.dim))
    return out


def topk(scores, k=10):
    idx = np.argpartition(-scores, k)[:k]
    return idx[np.argsort(-scores[idx])]


def ms(fn, reps):
    t = []
    for q in reps:
        s = time.perf_counter(); fn(q); t.append((time.perf_counter() - s) * 1000)
    return float(np.median(t))


log(f"# vector_index_lab  run {time.strftime('%Y-%m-%d %H:%M')}")
log(f"machine: {platform.processor() or platform.machine()}, {os.cpu_count()} threads, numpy {np.__version__}")
if not a.data:
    log(f"data: SIMULATED, n={a.n:,} unit vectors, dim={a.dim}, {a.centres} topic centres, noise={a.noise}, seed 42")

t = time.perf_counter()
names = None
if a.data:
    X = np.load(a.data)
    a.n, a.dim = X.shape
    names = open(a.data.replace("embeddings-", "catalogue-").replace(".npy", ".txt")).read().split("\n")
    log(f"data: REAL all-MiniLM-L6-v2 embeddings of a SIMULATED catalogue: {a.data} ({a.n:,} x {a.dim})")
    from model import load
    emb = load(64)
    # queries = shopper-style sentences built from the same parts (not copies of catalogue names) + a few human ones
    import random as _r
    _r.seed(7)
    cols = "black white blue red pink green yellow brown grey navy".split()
    things = "kurta saree jacket raincoat sneakers umbrella backpack bottle kettle pressure cooker bedsheet lamp watch earbuds helmet".split()
    things = ["pressure cooker" if t == "cooker" else t for t in things if t != "pressure"]
    whos = "men women kids college office gym wedding monsoon winter travel".split()
    tmpl = ["{c} {t} for {w}", "cheap {c} {t} for {w}", "best {t} for {w} in {c}", "{t} {w} {c}", "i need a {c} {t} for {w}"]
    qtext = [_r.choice(tmpl).format(c=_r.choice(cols), t=_r.choice(things), w=_r.choice(whos)) for _ in range(a.queries)]
    human = ["stay dry in the Mumbai monsoon", "something warm for Shimla in December", "make rice fast",
             "carry my laptop to college", "keep my tea hot all day", "haldi kurta"]
    Q = emb(qtext); QH = emb(human)
else:
    centres = unit(rng.standard_normal((a.centres, a.dim), dtype=np.float32))
    X = make(a.n, centres)
    Q = make(a.queries, centres)
log(f"loaded/made data in {time.perf_counter() - t:.1f} s, size {X.nbytes / 2**20:,.0f} MB")

# ---------- 1. brute force: check every vector ----------
log("\n## 1. Brute force (check every vector), one query at a time, median of queries")
for n in sorted({10_000, 100_000, a.n}):
    if n > a.n:
        continue
    sub = X[:n]
    log(f"{n:>9,} vectors: {ms(lambda q: topk(sub @ q), Q[:50]):8.2f} ms per search")
truth = [topk(X @ q) for q in Q]

# ---------- 2. build the IVF index ----------
log(f"\n## 2. Build IVF index ({a.lists} lists, k-means on a 100k sample, 10 rounds)")
t = time.perf_counter()
sample = X[rng.choice(a.n, min(100_000, a.n), replace=False)]
C = sample[rng.choice(len(sample), a.lists, replace=False)].copy()
for _ in range(10):
    assign = np.argmax(sample @ C.T, axis=1)
    for j in range(a.lists):
        m = assign == j
        if m.any():
            C[j] = sample[m].mean(0)
    C = unit(C)
train_s = time.perf_counter() - t
assign = np.concatenate([np.argmax(X[i:i + 50_000] @ C.T, axis=1) for i in range(0, a.n, 50_000)])
order = np.argsort(assign, kind="stable")
Xs = X[order]  # vectors stored list by list (contiguous)
starts = np.searchsorted(assign[order], np.arange(a.lists + 1))
build_s = time.perf_counter() - t
sizes = np.diff(starts)
log(f"build time: {build_s:.1f} s (k-means {train_s:.1f} s + putting {a.n:,} vectors in lists {build_s - train_s:.1f} s)")
log(f"list sizes: median {int(np.median(sizes)):,}, min {sizes.min():,}, max {sizes.max():,}")
extra = C.nbytes + starts.nbytes + order.nbytes
log(f"extra memory for the index: {extra / 2**20:.1f} MB on top of the {X.nbytes / 2**20:,.0f} MB of vectors")


def ivf_search(q, nprobe, k=10):
    lists = topk(C @ q, nprobe) if nprobe < a.lists else np.arange(a.lists)
    cand = np.concatenate([np.arange(starts[j], starts[j + 1]) for j in lists])
    s = Xs[cand] @ q
    best = cand[topk(s, k)] if len(cand) > k else cand
    return order[best], len(cand)


# ---------- 3. search with the index ----------
log(f"\n## 3. IVF search: speed vs recall@10 ({len(Q)} queries)")
log("nprobe | vectors checked (median) | % of all | ms per search | recall@10 | top-1 correct")
for nprobe in [1, 4, 8, 16, 32, 64]:
    rec, top1, checked = [], [], []
    for q, tr in zip(Q, truth):
        got, c = ivf_search(q, nprobe)
        rec.append(len(set(got) & set(tr)) / 10); top1.append(got[0] == tr[0]); checked.append(c)
    t_ms = ms(lambda q: ivf_search(q, nprobe), Q[:50])
    log(f"{nprobe:>6} | {int(np.median(checked)):>23,} | {np.median(checked) / a.n * 100:7.2f}% | {t_ms:13.2f} | "
        f"{np.mean(rec) * 100:8.1f}% | {np.mean(top1) * 100:6.1f}%")

if names is not None:
    log("\n## 4. Human queries: true top-3 (check all) vs IVF nprobe 1 / 8")
    for h, q in zip(human, QH):
        tr = topk(X @ q, 3)
        log(f"\n'{h}'")
        log("  check all : " + " | ".join(f"{names[i]} {float(X[i] @ q):.2f}" for i in tr))
        for npb in (1, 8):
            got, c = ivf_search(q, npb, 3)
            miss = "" if got[0] == tr[0] else "   <-- best match MISSED"
            log(f"  nprobe {npb:<2} : " + " | ".join(f"{names[i]} {float(X[i] @ q):.2f}" for i in got) + f"  ({c:,} checked){miss}")

if a.out:
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    open(a.out, "w").write("\n".join(lines) + "\n")
    print("saved", a.out)
