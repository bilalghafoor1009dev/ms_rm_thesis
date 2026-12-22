"""Step 2: run the experiment (resumable).

  python scripts/run.py --mode sim  --sample pilot --out experiments/pilot_sim
  python scripts/run.py --mode real --sample pilot --out experiments/pilot_real --runs 1
  python scripts/run.py --mode real --sample main  --out experiments/main
"""
import _path  # noqa: F401
import argparse
import json
import platform
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from dotenv import load_dotenv
from tqdm import tqdm

from cor.client import DeepSeekClient, SimClient
from cor.config import load_config
from cor.data import load_dataset
from cor.runner import JsonlLogger, run_unit
from cor.strategies import REGISTRY
from cor.tokens import TokenCounter


def done_units(path):
    done = set()
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            done.add((r["qid"], r["strategy"], r["run"]))
    return done


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["sim", "real"], required=True)
    ap.add_argument("--sample", choices=["pilot", "main"], required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--config")
    ap.add_argument("--strategies", nargs="+", default=list(REGISTRY))
    ap.add_argument("--runs", type=int)
    ap.add_argument("--limit", type=int, help="only the first N questions (debugging)")
    ap.add_argument("--per-type", type=int, help="only the first N questions of each question type (balanced subset)")
    ap.add_argument("--workers", type=int)
    ap.add_argument("--yes", action="store_true", help="skip the confirmation prompt in real mode")
    ap.add_argument("--accuracy-only", action="store_true",
                    help="skip the per-session continuation calls: measures ACCURACY only (far fewer "
                         "calls and tokens). Costs and cache hits from such a run are NOT the experiment's.")
    args = ap.parse_args()

    load_dotenv()
    cfg = load_config(args.config)
    root = Path(cfg["_root"])
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    data = {q["question_id"]: q for q in load_dataset(root / cfg["data_file"])}
    ids = json.loads((root / cfg["sample_file"]).read_text(encoding="utf-8"))[args.sample]
    if args.per_type:   # sample order within each type is already random (fixed seed), so take the first N
        seen = {}
        ids = [i for i in ids if seen.setdefault(data[i]["question_type"], []).append(i) or len(seen[data[i]["question_type"]]) <= args.per_type]
    if args.limit:
        ids = ids[: args.limit]
    runs = args.runs or cfg["runs"]
    tc = TokenCounter(cfg["tokenizer"])
    if args.mode == "real" and not tc.exact:
        sys.exit("Real mode needs the exact tokenizer (window/summary limits). Fix tokenizer loading first.")

    answers_path = out / "answers.jsonl"
    done = done_units(answers_path)
    units = [(data[qid], s, r) for r in range(1, runs + 1) for qid in ids for s in args.strategies
             if (qid, s, r) not in done]
    mode = args.mode + ("_acc" if args.accuracy_only else "")
    print(f"{len(units)} units to run ({len(done)} already done) | mode={mode} | out={out}")
    if not units:
        return
    if args.mode == "real" and not args.yes:
        if input(f"REAL API calls to {cfg['base_url']} ({cfg['model']}). Type 'yes' to continue: ").strip() != "yes":
            sys.exit("aborted")

    client = DeepSeekClient(cfg) if args.mode == "real" else SimClient(cfg, tc)
    meta = {"started": time.strftime("%Y-%m-%d %H:%M:%S"), "mode": mode, "accuracy_only": args.accuracy_only, "sample": args.sample,
            "runs": runs, "strategies": args.strategies, "config": {k: v for k, v in cfg.items() if k != "_root"},
            "python": platform.python_version()}
    try:
        meta["git_commit"] = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
    except Exception:  # noqa: BLE001
        meta["git_commit"] = None
    with open(out / "meta.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(meta) + "\n")

    calls_log, answers_log = JsonlLogger(out / "calls.jsonl"), JsonlLogger(answers_path)
    errors_log = JsonlLogger(out / "errors.jsonl")
    workers = args.workers or cfg.get("workers", 4)
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = {ex.submit(run_unit, q, s, r, client, cfg, tc, calls_log, answers_log, mode, args.accuracy_only): (q["question_id"], s, r)
                for q, s, r in units}
        for fut in tqdm(as_completed(futs), total=len(futs)):
            try:
                fut.result()
            except Exception as e:  # noqa: BLE001
                qid, s, r = futs[fut]
                errors_log.write({"qid": qid, "strategy": s, "run": r, "error": repr(e), "ts": time.time()})
                tqdm.write(f"ERROR {qid} {s} run{r}: {e!r}")
    print("Finished. Re-run the same command to retry any failed units.")


if __name__ == "__main__":
    main()
