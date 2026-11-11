import os
import random
from pathlib import Path

import pytest

os.environ.setdefault("HF_HUB_OFFLINE", "1")         # tests never touch the network
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")

from cor.config import load_config  # noqa: E402
from cor.tokens import TokenCounter  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def cfg():
    c = load_config()
    c["embedding"] = {"backend": "hash"}   # tests never load or download an embedding model
    return c


@pytest.fixture(scope="session")
def approx_tc():
    """~4 chars/token fallback: deterministic, no download, fast."""
    return TokenCounter(None)


@pytest.fixture(scope="session")
def real_tc(cfg):
    tc = TokenCounter(cfg["tokenizer"])
    if not tc.exact:
        pytest.skip("DeepSeek tokenizer not in local cache")
    return tc


@pytest.fixture(scope="session")
def dataset(cfg):
    p = ROOT / cfg["data_file"]
    if not p.exists():
        pytest.skip("dataset not downloaded")
    from cor.data import load_dataset
    return load_dataset(p)


def make_question(qid="q1", n_sessions=6, turns=4, words=40, seed=0, shuffle=True, tie=True,
                  qtype="multi-session", late_session=False):
    """Synthetic LongMemEval-shaped question with out-of-order (and optionally tied) dates."""
    rng = random.Random(seed)
    vocab = [f"w{i}" for i in range(400)]
    dates = [f"2023/0{1 + s // 28}/{1 + s % 28:02d} (Mon) 10:{s:02d}" for s in range(n_sessions)]
    if tie and n_sessions > 2:
        dates[2] = dates[1]
    sessions = [[{"role": "user" if j % 2 == 0 else "assistant",
                  "content": f"S{s}T{j} " + " ".join(rng.choices(vocab, k=words))} for j in range(turns)]
                for s in range(n_sessions)]
    order = list(range(n_sessions))
    if shuffle:
        rng.shuffle(order)
    qdate = "2023/06/01 (Thu) 09:00"
    if late_session:
        dates[-1] = "2023/06/01 (Thu) 15:00"
    return {"question_id": qid, "question_type": qtype, "question": "What did I say about w42?",
            "answer": "w42", "question_date": qdate,
            "haystack_dates": [dates[k] for k in order], "haystack_sessions": [sessions[k] for k in order],
            "haystack_session_ids": [f"s{k}" for k in order]}


@pytest.fixture
def question():
    return make_question()
