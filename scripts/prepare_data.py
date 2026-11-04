"""Step 1: download LongMemEval_S (cleaned), print stats, draw the fixed samples.

  python scripts/prepare_data.py            # real data from Hugging Face
  python scripts/prepare_data.py --fake     # synthetic data for testing the pipeline offline
"""
import _path  # noqa: F401
import argparse
import json
import random
import statistics
from pathlib import Path

from cor.config import load_config
from cor.data import build_sessions, draw_samples, load_dataset, render_session
from cor.tokens import TokenCounter

TYPES = ["single-session-user", "single-session-assistant", "single-session-preference",
         "multi-session", "temporal-reasoning", "knowledge-update"]


def make_fake(path, per_type=25, n_sessions=40, turns=8, words=260, seed=0):
    rng = random.Random(seed)
    vocab = [f"w{i}" for i in range(3000)]
    data = []
    for t in TYPES:
        for k in range(per_type):
            sessions, dates = [], []
            for s in range(n_sessions):
                dates.append(f"2023/{1 + s // 28:02d}/{1 + s % 28:02d} (Mon) 10:00")
                sessions.append([{"role": "user" if j % 2 == 0 else "assistant",
                                  "content": " ".join(rng.choices(vocab, k=words))}
                                 for j in range(turns)])
            data.append({"question_id": f"fake_{t}_{k}", "question_type": t,
                         "question": "What did I say about w42?", "answer": "w42",
                         "question_date": "2023/03/01 (Wed) 09:00",
                         "haystack_dates": dates, "haystack_sessions": sessions,
                         "haystack_session_ids": [f"s{s}" for s in range(n_sessions)]})
    path.write_text(json.dumps(data), encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fake", action="store_true")
    args = ap.parse_args()
    cfg = load_config()
    root = Path(cfg["_root"])
    data_path = root / cfg["data_file"]
    data_path.parent.mkdir(exist_ok=True)

    if args.fake:
        data_path = data_path.with_name("fake_longmemeval.json")
        make_fake(data_path)
        print(f"Wrote synthetic data -> {data_path}  (set data_file to it in config for testing)")
    elif not data_path.exists():
        from huggingface_hub import hf_hub_download
        p = hf_hub_download(repo_id="xiaowu0162/longmemeval-cleaned",
                            filename="longmemeval_s_cleaned.json", repo_type="dataset",
                            local_dir=str(data_path.parent))
        print("Downloaded", p)

    data = load_dataset(data_path)
    tc = TokenCounter(None if args.fake else cfg["tokenizer"])
    print(f"{len(data)} questions; exact tokenizer: {tc.exact}")
    probe = data[:: max(1, len(data) // 20)]
    sess = [len(q["haystack_sessions"]) for q in probe]
    toks = [sum(tc.count(render_session(s)) for s in build_sessions(q)) for q in probe]
    print(f"sessions/question ~ {statistics.mean(sess):.1f}; history tokens ~ {statistics.mean(toks):,.0f}"
          f" (min {min(toks):,}, max {max(toks):,})  [from {len(probe)} questions]")

    samples = draw_samples(data, cfg["sample"]["per_type"], cfg["sample"]["pilot_size"], cfg["seed"])
    out = data_path.with_name("fake_sample_ids.json") if args.fake else root / cfg["sample_file"]
    out.write_text(json.dumps(samples, indent=2), encoding="utf-8")
    print("Question types:", samples["types"])
    print(f"main={len(samples['main'])} pilot={len(samples['pilot'])} -> {out}")


if __name__ == "__main__":
    main()
