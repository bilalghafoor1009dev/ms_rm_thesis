"""Local text embeddings for the dense and hybrid retrieval strategies.

  FastEmbedder  - a small ONNX sentence-embedding model run on this machine (no PyTorch, no API,
                  no per-token cost). Vectors are cached on disk, so each turn is embedded once
                  and every later run / strategy / simulation reuses the same vectors.
  HashEmbedder  - deterministic hashed bag-of-words. No model, no download. Used by the unit
                  tests only; it is NOT a semantic embedding and must not be used for results.

Every vector is L2-normalised, so a dot product is the cosine similarity.
"""
import hashlib
import os
import re
import threading
import zlib
from pathlib import Path

import numpy as np

_WORD = re.compile(r"\w+")
_LOCK = threading.Lock()
_INSTANCES = {}

DEFAULTS = {"backend": "fastembed", "model": "BAAI/bge-small-en-v1.5",
            "cache_dir": "data/.cache/embeddings", "batch_size": 16}


def _normalise(v):
    n = np.linalg.norm(v, axis=-1, keepdims=True)
    return (v / np.where(n == 0, 1.0, n)).astype(np.float32)


class HashEmbedder:
    name = "hash"

    def __init__(self, dim=256):
        self.dim = dim

    def _one(self, text):
        v = np.zeros(self.dim, dtype=np.float32)
        for w in _WORD.findall(text.lower()):
            h = zlib.crc32(w.encode("utf-8"))
            v[h % self.dim] += 1.0 if (h >> 16) & 1 else -1.0
        return v

    def passages(self, texts):
        if not texts:
            return np.zeros((0, self.dim), dtype=np.float32)
        return _normalise(np.stack([self._one(t) for t in texts]))

    def query(self, text):
        return self.passages([text])[0]


class FastEmbedder:
    def __init__(self, model, cache_dir, batch_size=16):
        self.name = model
        self.cache_dir = Path(cache_dir)
        self.batch_size = batch_size
        self._model = None
        self._lock = threading.Lock()   # one model, shared by all worker threads

    def _load(self):
        if self._model is None:
            from fastembed import TextEmbedding
            self._model = TextEmbedding(self.name, cache_dir=str(self.cache_dir / "models"))
        return self._model

    def _cached(self, kind, texts, compute):
        h = hashlib.sha1(f"{self.name}|{kind}".encode("utf-8"))
        for t in texts:
            h.update(b"\x00" + hashlib.sha1(t.encode("utf-8")).digest())
        path = self.cache_dir / "vectors" / self.name.replace("/", "__") / f"{h.hexdigest()}.npy"
        if path.exists():
            return np.load(path)
        with self._lock:
            if path.exists():           # another thread finished it while we waited
                return np.load(path)
            vecs = _normalise(np.asarray(compute(self._load()), dtype=np.float32))
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(f".{os.getpid()}.{threading.get_ident()}.tmp.npy")
            np.save(tmp, vecs)
            os.replace(tmp, path)       # atomic: a crash never leaves a half-written cache file
        return vecs

    def passages(self, texts):
        """One vector per text, in the given order. Texts longer than the model's limit
        (512 tokens for bge-small) are truncated by the model's tokenizer."""
        if not texts:
            return np.zeros((0, 1), dtype=np.float32)

        def compute(model):
            order = sorted(range(len(texts)), key=lambda k: len(texts[k]))   # similar lengths per batch
            out = list(model.embed([texts[k] for k in order], batch_size=self.batch_size))
            vecs = [None] * len(texts)
            for k, v in zip(order, out):
                vecs[k] = v
            return np.stack(vecs)

        return self._cached("passage", texts, compute)

    def query(self, text):
        return self._cached("query", [text], lambda m: np.stack(list(m.query_embed([text]))))[0]


def get_embedder(ecfg=None, root="."):
    """One shared embedder per (backend, model): the model is loaded once per process."""
    c = {**DEFAULTS, **(ecfg or {})}
    key = (c["backend"], c["model"], str(root))
    with _LOCK:
        if key not in _INSTANCES:
            if c["backend"] == "hash":
                _INSTANCES[key] = HashEmbedder()
            elif c["backend"] == "fastembed":
                _INSTANCES[key] = FastEmbedder(c["model"], Path(root) / c["cache_dir"], c["batch_size"])
            else:
                raise ValueError(f"unknown embedding backend {c['backend']!r}")
        return _INSTANCES[key]
