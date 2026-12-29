"""Merge per-call logs of the same scenario file: strategies found in --new replace those in --old.

A setting that affects only some strategies (summary length, for example) needs only those strategies
to be simulated again, because every (question, strategy) unit has its own cache and prompts.
simulate_scenarios.py --from-calls (or simulate_turn_level.py) then builds the reports. NO API; SIMULATED.

  python scripts/merge_strategies.py --old A/calls_SIMULATED.csv --new B/calls_SIMULATED.csv --out C/calls_SIMULATED.csv
"""
import argparse
from pathlib import Path

import pandas as pd


def merge(old, new):
    keep = old[~old.strategy.isin(new.strategy.unique())]
    if set(keep.qid) != set(new.qid):
        raise ValueError("the two logs cover different questions")
    if set(old.columns) != set(new.columns):
        raise ValueError(f"different columns: {set(old.columns) ^ set(new.columns)}")
    return pd.concat([keep, new[old.columns]], ignore_index=True)


def main():
    ap = argparse.ArgumentParser()
    for a in ("--old", "--new", "--out"):
        ap.add_argument(a, required=True)
    args = ap.parse_args()
    m = merge(pd.read_csv(args.old), pd.read_csv(args.new))
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    m.to_csv(args.out, index=False)
    print(f"{args.out}: {len(m)} calls, {m.groupby('strategy').qid.nunique().to_dict()}")


if __name__ == "__main__":
    main()
