"""Grade answers with LongMemEval's OFFICIAL judge prompts, using any OpenAI-compatible model.

  python scripts/judge.py --out experiments/pilot_acc --config config/free_tier.yaml

The official script (evaluate_qa.py) is fixed to GPT-4o, which is paid. This script imports the
official prompt builder from your LongMemEval clone, so the wording and the yes/no rule are the
official ones; only the judge MODEL differs (the `judge:` block of the config). Report the judge
model in the thesis and hand-check a sample with manual_check.py.

Writes <out>/judge/<strategy>__run<r>.jsonl.eval-results-<model> in the official format, which
analyze.py reads. Resumable: already-graded answers are skipped.
"""
import _path  # noqa: F401
import argparse
import json
import sys
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv
from tqdm import tqdm

from cor.client import DeepSeekClient
from cor.config import load_config
from cor.data import load_dataset


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--config")
    ap.add_argument("--longmemeval", default=None, help="path to the LongMemEval clone (default ../LongMemEval)")
    args = ap.parse_args()
    load_dotenv()
    cfg = load_config(args.config)
    root = Path(cfg["_root"])
    lme = Path(args.longmemeval) if args.longmemeval else root.parent / "LongMemEval"
    if not (lme / "src" / "evaluation" / "evaluate_qa.py").exists():
        sys.exit(f"LongMemEval clone not found at {lme} (git clone https://github.com/xiaowu0162/LongMemEval)")
    sys.path.insert(0, str(lme / "src" / "evaluation"))
    from evaluate_qa import get_anscheck_prompt   # the official prompts, unchanged

    jcfg = {**{k: cfg[k] for k in ("model", "base_url") if k in cfg},
            "api_key_env": cfg.get("api_key_env", "DEEPSEEK_API_KEY"),
            "min_seconds_between_calls": cfg.get("min_seconds_between_calls", 0),
            **(cfg.get("judge") or {}), "temperature": 0}
    client = DeepSeekClient(jcfg)
    max_tokens = int(jcfg.get("max_tokens", 10))   # 10 is the official value
    tag = jcfg["model"].replace("/", "_")

    out = Path(args.out)
    ref = {q["question_id"]: q for q in load_dataset(root / cfg["data_file"])}
    ans = pd.read_json(out / "answers.jsonl", lines=True).drop_duplicates(["qid", "strategy", "run"])
    jdir = out / "judge"
    jdir.mkdir(exist_ok=True)
    print(f"Judge model: {jcfg['model']} at {jcfg['base_url']} | {len(ans)} answers")
    for (s, r), g in ans.groupby(["strategy", "run"]):
        f = jdir / f"{s}__run{r}.jsonl.eval-results-{tag}"
        done = set()
        if f.exists():
            done = {json.loads(line)["question_id"] for line in f.read_text(encoding="utf-8").splitlines()}
        todo = g[~g.qid.isin(done)]
        with open(f, "a", encoding="utf-8") as fh:
            for row in tqdm(todo.itertuples(), total=len(todo), desc=f"{s} run{r}"):
                q = ref[row.qid]
                prompt = get_anscheck_prompt(q["question_type"], q["question"], q["answer"], row.hypothesis,
                                             abstention="_abs" in row.qid)
                res = client.chat([{"role": "user", "content": prompt}], max_tokens, "judge", "judge")
                label = "yes" in res.text.strip().lower()          # the official rule
                fh.write(json.dumps({"question_id": row.qid, "hypothesis": row.hypothesis,
                                     "autoeval_label": {"model": res.model, "label": label},
                                     "judge_raw": res.text.strip()}, ensure_ascii=False) + "\n")
                fh.flush()
    print(f"Done. Next: python scripts/analyze.py --out {out} --cost-from <simulated or paid run dir>")


if __name__ == "__main__":
    main()
