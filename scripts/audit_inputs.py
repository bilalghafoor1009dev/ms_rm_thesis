"""Offline audit of (1) the fixed research sample and (2) strategy input comparability.
No API calls; read-only on data/ and the sample file.

  python scripts/audit_inputs.py                 # main + pilot (130 questions)
  python scripts/audit_inputs.py --no-window-tokens   # skip exact rolling-window size measurement

Writes reports/offline/audit/{sample_integrity,chronology,strategy_inputs,comparability}.csv
       reports/offline/audit/audit_summary.json
"""
import os

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")

import _path  # noqa: E402,F401
import argparse  # noqa: E402
import json  # noqa: E402
import time  # noqa: E402
from concurrent.futures import ProcessPoolExecutor, as_completed  # noqa: E402
from pathlib import Path  # noqa: E402

import pandas as pd  # noqa: E402
from tqdm import tqdm  # noqa: E402

from cor.audit import audit_strategy_inputs, check_sample, chronology_facts, sha256_file  # noqa: E402
from cor.config import load_config  # noqa: E402
from cor.data import load_dataset  # noqa: E402
from cor.tokens import TokenCounter  # noqa: E402

_W = {}


def _init(cfg):
    _W["cfg"], _W["tc"] = cfg, TokenCounter(cfg["tokenizer"])


def _audit(q, window_tokens):
    rows, checks = audit_strategy_inputs(q, _W["cfg"], _W["tc"], window_tokens=window_tokens)
    return rows, checks, _W["tc"].exact


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config")
    ap.add_argument("--samples", nargs="+", default=["main", "pilot"])
    ap.add_argument("--limit", type=int)
    ap.add_argument("--workers", type=int, default=max(1, min(8, (os.cpu_count() or 2) - 2)))
    ap.add_argument("--no-window-tokens", action="store_true")
    ap.add_argument("--report-dir")
    args = ap.parse_args()

    cfg = load_config(args.config)
    root = Path(cfg["_root"])
    rep = Path(args.report_dir or root / "reports" / "offline" / "audit")
    rep.mkdir(parents=True, exist_ok=True)
    sample_file, data_file = root / cfg["sample_file"], root / cfg["data_file"]
    sample_hash_before = sha256_file(sample_file)
    samples = json.loads(sample_file.read_text(encoding="utf-8"))
    print("Loading dataset ...", flush=True)
    data = load_dataset(data_file)
    byid = {q["question_id"]: q for q in data}

    integ = check_sample(data, samples, cfg["sample"]["per_type"], cfg["sample"]["pilot_size"], cfg["seed"])
    integ = pd.DataFrame(integ, columns=["check", "passed", "detail"])
    integ.to_csv(rep / "sample_integrity.csv", index=False)

    qids = [(s, i) for s in args.samples for i in samples[s][: args.limit or None]]
    chrono = pd.DataFrame([{"sample": s, **chronology_facts(byid[i])} for s, i in qids])
    chrono.to_csv(rep / "chronology.csv", index=False)

    t0 = time.time()
    srows, crows, exact = [], [], set()
    with ProcessPoolExecutor(max_workers=args.workers, initializer=_init, initargs=(cfg,)) as ex:
        futs = {ex.submit(_audit, byid[i], not args.no_window_tokens): s for s, i in qids}
        for f in tqdm(as_completed(futs), total=len(futs)):
            rows, checks, ex_ = f.result()
            srows += [{"sample": futs[f], **r} for r in rows]
            crows.append({"sample": futs[f], **checks})
            exact.add(ex_)
    sdf, cdf = pd.DataFrame(srows), pd.DataFrame(crows)
    sdf.to_csv(rep / "strategy_inputs.csv", index=False)
    cdf.to_csv(rep / "comparability.csv", index=False)

    sample_hash_after = sha256_file(sample_file)
    rw = sdf[sdf.strategy == "rolling_window"].rolling_window_max_rendered_tokens.dropna()
    summary = {
        "finished": time.strftime("%Y-%m-%d %H:%M:%S"), "seconds": round(time.time() - t0, 1),
        "exact_tokenizer": exact == {True},
        "sample_file_sha256": sample_hash_after, "sample_file_unchanged": sample_hash_before == sample_hash_after,
        "dataset_sha256": sha256_file(data_file),
        "sample_integrity_all_passed": bool(integ.passed.all()),
        "n_questions_audited": len(qids),
        "chronology": {
            "all_dates_well_formed": bool(chrono.all_dates_well_formed.all()),
            "replay_order_nondecreasing_all": bool(chrono.replay_order_nondecreasing.all()),
            "replay_indices_contiguous_all": bool(chrono.replay_indices_contiguous.all()),
            "n_raw_order_unsorted": int(chrono.raw_order_unsorted.sum()),
            "n_questions_with_tied_timestamps": int((chrono.n_tied_timestamps > 0).sum()),
            "n_questions_with_sessions_after_question_date": int((chrono.n_sessions_after_question_date > 0).sum()),
            "max_days_after_question_date": float(chrono.max_days_after_question_date.max()),
            "n_sessions_after_question_day": int(chrono.n_sessions_after_question_day.sum()),
            "n_questions_with_evidence_after_question_date": int((chrono.n_evidence_sessions_after_question_date > 0).sum()),
            "by_sample": chrono.groupby("sample")[["raw_order_unsorted"]].sum().astype(int)["raw_order_unsorted"].to_dict(),
        },
        "strategy_inputs": {
            "future_leaks": int(sdf.future_leak_sessions.sum()),
            "current_session_missing": int(sdf.current_session_missing.sum()),
            "bm25_excerpt_leaks": int(sdf.bm25_excerpt_leaks.sum()),
            "summary_prompt_violations": int(sdf.summary_prompt_violations.sum()),
            "same_session_order_all": bool(sdf.same_session_order.all()),
            "continuation_calls_equal_n_sessions": bool((sdf.n_continuation_calls == sdf.n_sessions).all()),
            "one_answer_call_each": bool((sdf.n_answer_calls == 1).all()),
            "identical_call_schedule_all": bool(cdf.identical_call_schedule_excl_summary.all()),
            "identical_question_and_date_all": bool(cdf.identical_question_and_date_in_answer_call.all()),
            "summary_calls_only_running_summary_all": bool(cdf.summary_calls_only_running_summary.all()),
            "answer_context_sessions_visible_mean": sdf.groupby("strategy").answer_context_n_sessions_visible.mean().round(2).to_dict(),
        },
        "rolling_window": {
            "configured_window_tokens": cfg["strategies"]["rolling_window"].get("window_tokens"),
            "max_rendered_tokens": None if rw.empty else int(rw.max()),
            "mean_of_per_question_max": None if rw.empty else round(float(rw.mean()), 1),
            "n_questions_over_budget": None if rw.empty else int((rw > cfg["strategies"]["rolling_window"]["window_tokens"]).sum()),
        },
    }
    (rep / "audit_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(integ.to_string(index=False))
    print(json.dumps(summary, indent=2))
    if not summary["sample_file_unchanged"]:
        raise SystemExit("SAMPLE FILE CHANGED DURING AUDIT - investigate")


if __name__ == "__main__":
    main()
