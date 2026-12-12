"""Make a SIMULATED product catalogue and embed it with all-MiniLM-L6-v2 (real model, made-up product names).

Names are built from parts (no brands): "<colour> <material> <item> for <who>, <extra>", only from combinations that make
sense inside a category (no "steel dupatta"), so similar products really do sit close together like in a real catalogue.
3.39 million possible names; 1,000,000 are sampled (seed 42).
Output in data/: catalogue-v2-<n>.txt + embeddings-v2-<n>.npy (n x 384, float32, about 1.5 GB for 1M).
Usage: python3 make_catalogue.py [--n 1000000] [--bench]   (1M took 2,314 s = ~39 min on our laptop, 432 names/s)
"""
import argparse, os, random, time
import numpy as np

p = argparse.ArgumentParser()
p.add_argument("--n", type=int, default=1_000_000)
p.add_argument("--bench", action="store_true", help="only time 5,000 names")
p.add_argument("--outdir", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "data"))
a = p.parse_args()

colours = "black white grey navy blue sky-blue red maroon pink green olive yellow mustard orange brown beige cream purple gold silver".split()
# category -> (items, materials/types, who, category extras): only combinations that make sense
CATS = {
 "clothes": ("kurta kurti saree lehenga dupatta sherwani shirt t-shirt jeans trousers shorts jacket sweater hoodie blazer dress skirt pyjama nightsuit scarf".split(),
             ["cotton", "linen", "silk", "wool", "denim", "polyester", "rayon", "khadi"],
             ["men", "women", "boys", "girls", "kids", "wedding", "festivals", "office", "college", "winter", "summer", "party"],
             ["slim fit", "regular fit", "printed", "plain", "embroidered", "with pockets", "handloom", "pack of 2"]),
 "footwear": ("sneakers sandals slippers boots heels loafers running-shoes flip-flops".split(),
             ["leather", "canvas", "rubber", "mesh", "suede", "synthetic"],
             ["men", "women", "kids", "gym", "office", "college", "monsoon", "running", "trekking", "wedding"],
             ["anti-slip", "lightweight", "waterproof", "cushioned", "size 8", "size 10"]),
 "rain": ("umbrella raincoat rain-jacket rain-boots".split(),
             ["nylon", "polyester", "PVC", "rubber"],
             ["men", "women", "kids", "monsoon", "travel", "bike riders", "college"],
             ["windproof", "foldable", "waterproof", "large", "with hood", "quick dry"]),
 "bags": ("backpack handbag wallet laptop-sleeve school-bag duffel-bag trolley-bag sling-bag".split(),
             ["leather", "nylon", "canvas", "polyester", "vegan leather"],
             ["men", "women", "kids", "office", "college", "travel", "gym", "trekking"],
             ["30 L", "with laptop pocket", "waterproof", "anti-theft", "lightweight", "expandable"]),
 "electronics": ("earbuds headphones bluetooth-speaker charger power-bank phone-cover keyboard mouse smartwatch".split(),
             ["wireless", "wired", "fast-charging", "rugged", "slim", "gaming"],
             ["phone", "laptop", "office", "gym", "travel", "students", "kids"],
             ["1 year warranty", "with mic", "noise cancelling", "long battery", "type-C", "compact"]),
 "kitchen": ("pressure-cooker kadai tawa kettle mixer-grinder toaster plate bowl mug flask water-bottle tiffin lunchbox frying-pan".split(),
             ["steel", "aluminium", "ceramic", "glass", "copper", "cast iron", "non-stick"],
             ["home", "office", "kids", "travel", "induction", "gas stove", "college"],
             ["5 litre", "1.5 L", "set of 4", "BPA free", "insulated", "dishwasher safe", "ISI marked"]),
 "home": ("bedsheet pillow blanket quilt curtain towel cushion-cover doormat table-lamp wall-clock bookshelf chair study-table stool".split(),
             ["cotton", "wool", "microfibre", "wooden", "steel", "plastic", "bamboo"],
             ["bedroom", "living room", "kids room", "office", "hostel", "winter", "summer"],
             ["double", "single", "set of 2", "foldable", "handmade", "easy to clean"]),
 "sports": ("yoga-mat dumbbell cricket-bat football badminton-racket helmet bicycle tent skipping-rope".split(),
             ["rubber", "willow", "steel", "nylon", "carbon", "PVC"],
             ["men", "women", "kids", "gym", "home workout", "beginners", "trekking"],
             ["anti-slip", "lightweight", "adjustable", "with cover", "pro grade"]),
}
styles = ["", "Premium ", "Classic ", "Everyday ", "Trendy "]
pool = []
for cname, (its, mats, whos, ex) in CATS.items():
    for c in colours:
        for m in mats:
            for it in its:
                for w in whos:
                    for e in ex:
                        for st in styles:
                            col = c if st else c.capitalize()
                            pool.append(f"{st}{col} {m} {it.replace('-', ' ')} for {w}, {e}")
total = len(pool)
random.seed(42)
names = random.sample(pool, min(a.n if not a.bench else 5000, total))
print(f"{len(names):,} names from {total:,} possible; e.g. {names[0]!r}, {names[len(names)//2]!r}")

from model import load

emb = load(64)


os.makedirs(a.outdir, exist_ok=True)
n = len(names)
tag = "v2-bench" if a.bench else f"v2-{n}"
out = np.lib.format.open_memmap(os.path.join(a.outdir, f"embeddings-{tag}.npy"), "w+", np.float32, (n, 384))
t = time.perf_counter()
for i in range(0, n, 512):
    out[i:i + 512] = emb(names[i:i + 512])
    if (i // 512) % 100 == 0 and i:
        r = i / (time.perf_counter() - t)
        print(f"{i:,}/{n:,}  {r:,.0f} names/s, ~{(n - i) / r / 60:.1f} min left", flush=True)
out.flush()
r = n / (time.perf_counter() - t)
print(f"embedded {n:,} in {time.perf_counter() - t:.1f} s ({r:,.0f} names/s)")
open(os.path.join(a.outdir, f"catalogue-{tag}.txt"), "w").write("\n".join(names) + "\n")
