"""Cache-expiry test on a real endpoint: does a cached prefix survive a gap of minutes or hours?

One prompt per gap, each with its own session id (so each has its own prefix). All prompts are
sent once at the start (this writes them to the cache). Each prompt is then sent again once, after
its own gap, and the reported cached_tokens show whether the prefix was still cached. Right after
that probe the same prompt is sent a third time as a control: if the control hits but the probe
did not, the cache entry had expired (rather than the request reaching a server without it).

    python scripts/cache_expiry.py --config config/nvidia_free.yaml --out experiments/nvidia_expiry
"""
import argparse
import json
import time
from pathlib import Path

import _path  # noqa: F401
from dotenv import load_dotenv

from cor.client import DeepSeekClient
from cor.config import load_config
from cor.data import build_sessions, load_dataset, render_session
from cor.prompts import continuation_messages, make_nonce

GAPS_MIN = [0, 5, 15, 30, 60, 120, 180]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config/nvidia_free.yaml")
    ap.add_argument("--out", default="experiments/nvidia_expiry")
    ap.add_argument("--qid", default="6456829e_abs")
    ap.add_argument("--sessions", type=int, default=12, help="history sessions in the prompt")
    ap.add_argument("--tag", default="main", help="changes every prompt prefix")
    ap.add_argument("--gaps", default=",".join(map(str, GAPS_MIN)), help="gaps in minutes")
    a = ap.parse_args()
    load_dotenv()
    cfg = load_config(a.config)
    gaps = [float(g) for g in a.gaps.split(",")]
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    log = (out / "expiry_calls.jsonl").open("a")

    q = next(x for x in load_dataset(cfg["data_file"]) if x["question_id"] == a.qid)
    context = "\n\n".join(render_session(s) for s in build_sessions(q)[: a.sessions])
    client = DeepSeekClient(cfg)

    def call(gap, phase):
        nonce = make_nonce(a.qid, f"expiry_{gap:g}min_{a.tag}", 1, 1)
        msgs = continuation_messages(nonce, context)
        r = client.chat(msgs, 20, unit_key=nonce, kind="expiry")
        rec = {"ts": time.time(), "gap_min": gap, "phase": phase, "hit": r.hit,
               "miss": r.miss, "prompt": r.hit + r.miss, "model": r.model}
        log.write(json.dumps(rec) + "\n")
        log.flush()
        print(json.dumps(rec), flush=True)
        return rec

    primed = {}
    for g in gaps:                      # write every prompt to the cache
        primed[g] = call(g, "prime")["ts"]
    for g in sorted(gaps):              # probe each prompt once, after its own gap
        wait = primed[g] + 60 * g - time.time()
        if wait > 0:
            time.sleep(wait)
        call(g, "probe")
        call(g, "control")
    log.close()


if __name__ == "__main__":
    main()
