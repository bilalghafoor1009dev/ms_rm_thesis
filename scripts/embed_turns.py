"""Step 1b (only needed for the dense and hybrid strategies): embed every turn of every sampled
question ONCE on this machine and store the vectors in data/.cache/embeddings.

  python scripts/embed_turns.py --sample pilot     # 10 questions
  python scripts/embed_turns.py --sample main      # 120 questions (slow the first time, resumable)

No API calls and no cost: the embedding model runs locally. Later runs (sim or real) only read
the stored vectors, so retrieval is identical across runs and adds no time to the experiment.
"""
import _path  # noqa: F401
import argparse
import json
import time
from pathlib import Path

from tqdm import tqdm

from cor.config import load_config
from cor.data import build_sessions, load_dataset
from cor.embed import get_embedder


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sample", choices=["pilot", "main"], required=True)
    ap.add_argument("--config")
    ap.add_argument("--limit", type=int)
    args = ap.parse_args()
    cfg = load_config(args.config)
    root = Path(cfg["_root"])
    data = {q["question_id"]: q for q in load_dataset(root / cfg["data_file"])}
    ids = json.loads((root / cfg["sample_file"]).read_text(encoding="utf-8"))[args.sample]
    if args.limit:
        ids = ids[: args.limit]
    emb = get_embedder(cfg.get("embedding"), root)
    print(f"Embedding model: {emb.name} | {len(ids)} questions | finished questions are skipped")
    t0, n_turns = time.time(), 0
    for qid in tqdm(ids):
        q = data[qid]
        texts = [t.content for s in build_sessions(q) for t in s.turns]   # same order as the strategies
        emb.passages(texts)
        emb.query(q["question"])
        n_turns += len(texts)
    print(f"Done: {n_turns} turns in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
