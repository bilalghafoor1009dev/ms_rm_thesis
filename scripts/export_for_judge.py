"""Step 3: write one hypothesis file per (strategy, run) in LongMemEval's format,
then print the commands for the official judge."""
import _path  # noqa: F401
import argparse
from pathlib import Path

import pandas as pd

from cor.config import load_config


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--config")
    args = ap.parse_args()
    cfg = load_config(args.config)
    out = Path(args.out)
    ans = pd.read_json(out / "answers.jsonl", lines=True).drop_duplicates(["qid", "strategy", "run"])
    jdir = out / "judge"
    jdir.mkdir(exist_ok=True)
    ref = Path(cfg["_root"]) / cfg["data_file"]
    print("Run these from inside your LongMemEval clone (src/evaluation), with OPENAI_API_KEY set:\n")
    for (s, r), g in ans.groupby(["strategy", "run"]):
        f = jdir / f"{s}__run{r}.jsonl"
        g.rename(columns={"qid": "question_id"})[["question_id", "hypothesis"]].to_json(
            f, orient="records", lines=True, force_ascii=False)
        print(f"python3 evaluate_qa.py gpt-4o {f.resolve()} {ref.resolve()}")


if __name__ == "__main__":
    main()
