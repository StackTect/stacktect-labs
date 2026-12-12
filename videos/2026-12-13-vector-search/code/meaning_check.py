"""Does search by meaning work when no words match? Two small tests with the real all-MiniLM-L6-v2 model.

1. "haldi" test: 16 products, none contains the word "haldi". Which ones come back for haldi-style searches?
2. 22 products, 8 shopper sentences: top 3 by meaning. [WORD OVERLAP] marks a result that shares a real word with the search.
Score = cosine similarity (dot product of unit vectors): higher = closer in meaning.
Usage: python3 meaning_check.py   (a few seconds)
"""
import numpy as np

from model import load

emb = load(256)

# ---- 1. the haldi test
cat = ["Yellow cotton kurta for men", "Blue denim jeans", "Black leather office shoes", "Red silk saree with gold border",
       "White running sneakers", "Green printed kurti for women", "Wireless earbuds with mic", "Steel pressure cooker 5 litre",
       "Mustard yellow ethnic kurta pyjama set", "Formal grey blazer", "Woollen winter jacket", "Kids school bag",
       "Pink lehenga for wedding", "Cotton bedsheet double", "Sunglasses for men", "Floral summer dress"]
print("# 1. haldi test")
for q in ["kurta for a haldi function", "haldi kurta", "outfit for haldi ceremony", "something to wear at a haldi"]:
    s = emb(cat) @ emb([q])[0]; o = np.argsort(-s)[:4]
    kw = [c for c in cat if "haldi" in c.lower().split()]
    print(q, '| keyword "haldi" hits:', len(kw), "|", [(cat[i], round(float(s[i]), 2)) for i in o])

# ---- 2. 22 products, 8 shopper sentences
cat = cat + ["Umbrella, windproof, large", "Insulated steel water bottle", "Laptop backpack 30 L", "Electric kettle 1.5 L",
             "Wool gloves", "Raincoat with hood"]
qs = ["something warm for Shimla in December", "shoes for my first marathon", "keep my tea hot all day", "listen to music on the metro",
      "what to wear to my sister's wedding", "stay dry in the Mumbai monsoon", "carry my laptop to college", "make rice fast"]
stop = {"for", "my", "to", "the", "a", "with"}
print("\n# 2. 22 products")
for q in qs:
    s = emb(cat) @ emb([q])[0]; o = np.argsort(-s)[:3]
    qw = set(w.strip(",.'").lower() for w in q.split())
    print(f"{q!r:45} -> " + " | ".join(
        f"{cat[i]} {s[i]:.2f}" + (" [WORD OVERLAP]" if qw & set(w.strip(',.').lower() for w in cat[i].split()) - stop else "") for i in o))

# ---- what the 384 numbers look like (first 4 shown)
print("\n# 3. what a vector looks like")
for t in ["Umbrella, windproof, large", "stay dry in the Mumbai monsoon"]:
    v = emb([t])[0]
    print(t, len(v), [round(float(x), 3) for x in v[:4]])
