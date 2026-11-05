"""Token accounting: the original SimClient's invariants, analyze.py's cost formula, and exact
chat-template token counts with the real tokenizer (skipped if it is not cached locally)."""
import json
import subprocess
import sys

import pandas as pd
import pytest

from conftest import ROOT, make_question
from cor.cachesim import ChatTemplateEncoder, lcp
from cor.client import SimClient
from cor.costs import cost_with_cache, cost_without_cache
from cor.data import build_sessions, render_session
from cor.prompts import continuation_messages, make_nonce


# ---------------------------------------------------------------- original SimClient (unchanged)
def test_original_simclient_invariants(cfg, approx_tc):
    c = SimClient({**cfg, "sim": {**cfg["sim"], "latency_s": 0}}, approx_tc)
    block = cfg["sim"]["cache_block_tokens"]
    q = make_question(n_sessions=6, words=120)
    rendered = [render_session(s) for s in build_sessions(q)]
    nonce = make_nonce("q", "full_history", 1, "a")
    prev_hit = -1
    for i in range(len(rendered)):
        msgs = continuation_messages(nonce, "\n\n".join(rendered[: i + 1]))
        r = c.chat(msgs, 100, "unit", "continuation")
        total = approx_tc.count(SimClient._serialize(msgs))
        assert r.hit + r.miss == total and r.hit % block == 0 and 0 <= r.hit <= total
        assert (r.hit == 0) if i == 0 else (r.hit > prev_hit)
        prev_hit = r.hit
    r = c.chat(msgs, 100, "other-unit", "continuation")
    assert r.hit == 0                                         # cache is per unit
    c.drop("unit")
    assert "unit" not in c.cache


# ---------------------------------------------------------------- analyze.py cost formula
def test_analyze_cost_columns_match_formula(tmp_path, cfg):
    """Run the ORIGINAL analyze.py on a tiny synthetic log and check its cost columns."""
    calls, answers = [], []
    tok = {"full_history": (900_000, 40_000, 3_000), "bm25": (10_000, 300_000, 3_000)}
    for qid, qt in [("q1", "multi-session"), ("q2", "temporal-reasoning")]:
        for s, (h, m, o) in tok.items():
            att = f"{qid}{s}"
            for kind, frac in [("continuation", 0.75), ("answer", 0.25)]:
                calls.append({"qid": qid, "strategy": s, "run": 1, "attempt": att, "mode": "sim", "kind": kind,
                              "session": 1, "hit": int(h * frac), "miss": int(m * frac), "out": int(o * frac),
                              "latency": 0.0, "model": "x", "ts": 0})
            answers.append({"qid": qid, "question_type": qt, "strategy": s, "run": 1, "attempt": att,
                            "mode": "sim", "hypothesis": "SIMULATED ANSWER", "n_sessions": 1, "ts": 0})
    # an abandoned attempt that must be excluded from the per-question cost
    calls.append({**calls[0], "attempt": "dead", "hit": 10**9})
    for name, rows in [("calls", calls), ("answers", answers)]:
        (tmp_path / f"{name}.jsonl").write_text("\n".join(json.dumps(r) for r in rows))
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "analyze.py"), "--out", str(tmp_path),
                        "--fake-labels", "--bootstrap", "20"], capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == 0, r.stderr
    summ = pd.read_csv(tmp_path / "results" / "summary.csv").set_index("strategy")
    p = cfg["prices_per_million"]
    for s, (h, m, o) in tok.items():
        assert summ.loc[s, "cost_cache_per_q_$"] == pytest.approx(cost_with_cache(h, m, o, p), rel=1e-6)
        assert summ.loc[s, "cost_nocache_per_q_$"] == pytest.approx(cost_without_cache(h, m, o, p), rel=1e-6)
        assert summ.loc[s, "input_tokens_per_q"] == pytest.approx(h + m)
    assert "FAKE LABELS" in (tmp_path / "results" / "results.md").read_text()


# ---------------------------------------------------------------- exact tokens (real tokenizer)
@pytest.fixture(scope="module")
def enc(real_tc):
    return ChatTemplateEncoder(real_tc)


@pytest.mark.tokenizer
def test_chat_template_encoding_is_exact(enc, real_tc):
    msgs = continuation_messages("abc123def456", "### Session 1 (2023/01/01 (Sun) 10:00)\nUser: hello")
    ids, bounds = enc.encode(msgs)
    ref = real_tc._tok.apply_chat_template(msgs, tokenize=True, add_generation_prompt=True)
    if isinstance(ref, dict) or hasattr(ref, "keys"):
        ref = ref["input_ids"]
    assert list(ids) == list(ref)
    assert ids[0] == real_tc._tok.bos_token_id
    assert len(bounds) == 3 and bounds[-1] == len(ids)      # <User>, <Assistant>, end


@pytest.mark.tokenizer
def test_full_history_prompts_share_a_token_prefix(enc):
    """The cache-friendliness of full_history rests on prompt i being (almost) a token prefix
    of prompt i+1. Check on token ids: the shared prefix covers everything except a few
    tokens around the boundary where the instruction used to start."""
    q = make_question(n_sessions=5, words=80)
    rendered = [render_session(s) for s in build_sessions(q)]
    nonce = make_nonce("q", "full_history", 1, "a")
    for i in range(len(rendered) - 1):
        a, _ = enc.encode(continuation_messages(nonce, "\n\n".join(rendered[: i + 1])))
        b, _ = enc.encode(continuation_messages(nonce, "\n\n".join(rendered[: i + 2])))
        instr_tail = len(enc.encode(continuation_messages(nonce, ""))[0])   # template + instruction only
        assert lcp(a, b) >= len(a) - instr_tail - 3


@pytest.mark.tokenizer
def test_nonce_breaks_cross_unit_prefix_sharing(enc):
    ctx = "### Session 1 (2023/01/01 (Sun) 10:00)\nUser: " + "same text " * 300
    worst = 0
    for k in range(20):
        a, _ = enc.encode(continuation_messages(make_nonce("q", "full_history", 1, f"x{k}"), ctx))
        b, _ = enc.encode(continuation_messages(make_nonce("q", "full_history", 2, f"y{k}"), ctx))
        worst = max(worst, lcp(a, b))
    assert worst < 64                                       # never a single shared cache block


@pytest.mark.tokenizer
def test_legacy_serialization_overhead_is_small_and_constant(enc, real_tc):
    diffs = []
    for words in [5, 200, 2000]:
        msgs = continuation_messages("abc123def456", "User: " + "hello world " * words)
        diffs.append(real_tc.count(SimClient._serialize(msgs)) - len(enc.encode(msgs)[0]))
    assert len(set(diffs)) == 1 and 0 < diffs[0] < 20
