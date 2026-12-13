# Vector Databases: How They Skip 99% and Still Find It

Video: https://youtu.be/gdXbjAYr0Hw

In this lab you check the two claims from the video on your own laptop:

1. **Search by meaning works even when no words match.** A real embedding model turns product names and a shopper's sentence
   into 384 numbers each. "stay dry in the Mumbai monsoon" lands closest to "Umbrella, windproof, large", with 0 shared words.
2. **An index skips 99% of the shop and still usually finds the answer.** Checking all 1,000,000 product vectors takes about
   90 ms per search. An IVF index (1,000 groups, open only the 8 closest) checks 0.87% of them in about 4 ms, and still
   returns 94% of the true top 10. Sometimes it misses the best match, and you can see exactly when.

**What is real and what is made up:**
- The model is real: [all-MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) (Apache-2.0), run with ONNX.
- The 1,000,000 products are **simulated names** (no brands), built from sensible parts like
  "Brown nylon rain jacket for monsoon, quick dry". So the 1M test is about **speed and recall**, not about zero shared words:
  in the 1M catalogue the monsoon search finds rain jackets that do contain the word "monsoon".
  The "0 words matched" claim comes from the small 22-product test.
- Timings are from one laptop (AMD Ryzen 7 7735U, 16 threads). Yours will differ; the ratios should look similar.
- HNSW (the index most vector databases use) is **not measured** here, because it needs an extra library. IVF is written in
  plain numpy so you can read every line, and it shows the same trade-off: check far fewer vectors, sometimes miss.

## What's in `code/`

| File | What it does |
|---|---|
| `model.py` | Finds the model on disk and turns sentences into 384 numbers (unit vectors). |
| `meaning_check.py` | The small tests: the "haldi" search (16 products) and 8 shopper sentences against 22 products. A few seconds. |
| `make_catalogue.py` | Makes 1,000,000 simulated product names (seed 42) and embeds them with the model. Slow: ~39 min here, ~1.5 GB on disk. |
| `vector_index_lab.py` | Check every vector at 10k / 100k / 1M, build the IVF index, sweep `nprobe` (speed vs recall), and show 6 human searches. |

## Setup

You need Python 3.9 or newer and about 2 GB of free disk for the 1M test. Linux, macOS or Windows.

```bash
git clone https://github.com/StackTect/stacktect-labs.git
cd stacktect-labs/videos/2026-12-13-vector-search/code
python3 -m venv .venv && source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install numpy onnxruntime tokenizers huggingface_hub
# the model (about 90 MB), into the normal Hugging Face cache:
huggingface-cli download sentence-transformers/all-MiniLM-L6-v2 tokenizer.json onnx/model.onnx
```

If you keep the model somewhere else, set `MINILM_DIR` to the folder that holds `tokenizer.json` and `onnx/model.onnx`.

```bash
python3 meaning_check.py                                   # the meaning tests, a few seconds
python3 make_catalogue.py --bench                          # quick check: 5,000 products
python3 make_catalogue.py                                  # the full 1,000,000 (slow, see above)
python3 vector_index_lab.py --data data/embeddings-v2-1000000.npy --out run-1m.txt
```

For a fast try of the index on the 5,000-product sample:
`python3 vector_index_lab.py --data data/embeddings-v2-bench.npy --lists 50 --queries 50`

## What to look for

**Meaning test** (`results/meaning-check-2026-12-04.txt`):
- "stay dry in the Mumbai monsoon" -> Umbrella 0.24, Raincoat 0.21, no shared words.
- "haldi kurta": no product contains "haldi", yet the kurtas come back. Note the honest oddity: the top result is a *green* kurti,
  not the yellow kurta (haldi outfits are usually yellow). The model knows "kurta-like", not every cultural detail.
- Not every search works: "listen to music on the metro" returns jeans, not earbuds. Small models miss things.

**1M test** (`results/vector-index-1m-2026-12-05.txt`):

| Search | Vectors checked | Time per search | Recall@10 | Top-1 correct |
|---|---|---|---|---|
| Check every vector | 1,000,000 (100%) | 89.8 ms | 100% | 100% |
| IVF, open 1 group | 1,207 (0.12%) | 0.55 ms | 57.8% | 65.5% |
| **IVF, open 8 groups** | **8,653 (0.87%)** | **3.71 ms (24x faster)** | **94.0%** | **95.0%** |
| IVF, open 32 groups | 33,003 (3.3%) | 20.4 ms | 98.9% | 98.5% |

- Building the index took 13.4 s once and needs 9.1 MB on top of the 1,465 MB of vectors.
- Opening more groups = slower but fewer misses. That is the speed vs recall dial every vector database has.
- The misses are real: with 1 group open, "keep my tea hot all day" returns mugs and misses the kettles in the next group;
  "something warm for Shimla in December" returns blankets and misses the winter khadi. With 8 groups, both are found.
- "make rice fast" gives junk at 1M (wall clocks): the simulated catalogue has no good answer. We left it in.

## Results

- `results/meaning-check-2026-12-04.txt`: the meaning tests (run 2026-12-04).
- `results/vector-numbers-2026-12-08.txt`: the first numbers of two vectors, as shown in the video.
- `results/vector-index-1m-2026-12-05.txt`: the 1M run (2026-12-05, AMD Ryzen 7 7735U, numpy 2.5.4).

The scripts here are the ones that made these results, tidied for sharing: the model loading moved into `model.py` and the
comments were rewritten. The search code is unchanged, and the meaning test gives the same numbers again.

## Licence

Code: MIT. This guide and the results: CC BY 4.0. The model (not included here) is Apache-2.0 by its authors.
