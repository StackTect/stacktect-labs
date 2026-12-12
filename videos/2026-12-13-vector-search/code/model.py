"""Find and load all-MiniLM-L6-v2 (ONNX) and turn sentences into 384 numbers (unit vectors).

Looks in $MINILM_DIR first, else in the Hugging Face cache (~/.cache/huggingface/hub). See README "Setup".
"""
import glob
import os

import numpy as np


def model_dir():
    d = os.environ.get("MINILM_DIR")
    if d:
        return d.rstrip("/") + "/"
    hits = glob.glob(os.path.expanduser("~/.cache/huggingface/hub/models--sentence-transformers--all-MiniLM-L6-v2/snapshots/*/"))
    if not hits:
        raise SystemExit("all-MiniLM-L6-v2 not found: run the download line in README 'Setup', or set MINILM_DIR")
    return hits[0]


def load(max_tokens=256):
    """Returns emb(list_of_texts) -> float32 array (n, 384), each row of length 1 (mean pooling, like sentence-transformers)."""
    import onnxruntime as ort
    from tokenizers import Tokenizer
    d = model_dir()
    tok = Tokenizer.from_file(d + "tokenizer.json"); tok.enable_padding(); tok.enable_truncation(max_tokens)
    sess = ort.InferenceSession(d + "onnx/model.onnx")
    inp = [i.name for i in sess.get_inputs()]

    def emb(texts):
        enc = tok.encode_batch(texts)
        ids = np.array([e.ids for e in enc]); m = np.array([e.attention_mask for e in enc])
        feed = {"input_ids": ids, "attention_mask": m}
        if "token_type_ids" in inp:
            feed["token_type_ids"] = np.zeros_like(ids)
        out = sess.run(None, feed)[0]
        v = (out * m[..., None]).sum(1) / m.sum(1, keepdims=True)
        return (v / np.linalg.norm(v, axis=1, keepdims=True)).astype(np.float32)
    return emb
