"""Step 5: hand-check 10% of judge decisions.

  python scripts/manual_check.py --out experiments/main --export   # writes manual_check.csv
  (fill the human_correct column with 1/0 in Excel)
  python scripts/manual_check.py --out experiments/main --score    # agreement + Cohen's kappa
"""
import _path  # noqa: F401
import argparse
from pathlib import Path

import pandas as pd

from cor.config import load_config
from cor.data import load_dataset


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--config")
    ap.add_argument("--export", action="store_true")
    ap.add_argument("--score", action="store_true")
    ap.add_argument("--frac", type=float, default=0.10)
    args = ap.parse_args()
    cfg = load_config(args.config)
    out = Path(args.out)
    f = out / "manual_check.csv"

    if args.export:
        from analyze import load_labels
        ans = pd.read_json(out / "answers.jsonl", lines=True).drop_duplicates(["qid", "strategy", "run"])
        df = ans.merge(load_labels(out, ans, False, cfg["seed"]), on=["qid", "strategy", "run"])
        gold = {q["question_id"]: q for q in load_dataset(Path(cfg["_root"]) / cfg["data_file"])}
        df = df.groupby("question_type", group_keys=False).apply(
            lambda g: g.sample(frac=args.frac, random_state=cfg["seed"]))
        df["question"] = df.qid.map(lambda k: gold[k]["question"])
        df["gold_answer"] = df.qid.map(lambda k: str(gold[k]["answer"]))
        df["judge_correct"] = df.correct.astype(int)
        df["human_correct"] = ""
        df[["qid", "question_type", "strategy", "run", "question", "gold_answer", "hypothesis",
            "human_correct", "judge_correct"]].to_csv(f, index=False)
        print(f"{len(df)} rows -> {f}. Label human_correct BEFORE looking at judge_correct.")
    if args.score:
        df = pd.read_csv(f).dropna(subset=["human_correct"])
        h, j = df.human_correct.astype(int), df.judge_correct.astype(int)
        po = (h == j).mean()
        pe = h.mean() * j.mean() + (1 - h.mean()) * (1 - j.mean())
        print(f"n={len(df)}  agreement={po:.3f}  Cohen's kappa={(po - pe) / (1 - pe):.3f}")


if __name__ == "__main__":
    main()
