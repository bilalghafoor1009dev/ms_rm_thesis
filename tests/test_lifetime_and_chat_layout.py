"""Cache lifetimes on real timestamps, and the native chat layout."""
import numpy as np
import pytest
from conftest import make_question

import cor.data as cor_data
from cor.cachesim import CacheScenario, CharEncoder, NullLogger, PrefixCache, RowCollector, ScenarioClient
from cor.chatlayout import END, MID, START, plain_text, to_chat
from cor.data import hours_since_epoch
from cor.runner import run_unit
from cor.strategies import REGISTRY

SC = [CacheScenario("baseline", block_tokens=1), CacheScenario("req", match="request_prefix", block_tokens=1),
      CacheScenario("ttl_long", block_tokens=1, ttl_hours=1e6), CacheScenario("ttl_short", block_tokens=1, ttl_hours=1e-3)]


def replay(q, strat, cfg, tc, layout="single"):
    client = ScenarioClient(cfg, tc, CharEncoder(), SC, layout=layout)
    seen, enc = [], client.encoder.encode
    client.encoder.encode = lambda m: (seen.append(m), enc(m))[1]
    col = RowCollector(client)
    run_unit(q, strat, 1, client, cfg, tc, col, NullLogger(), "t")
    return col.rows, seen


@pytest.fixture
def marked(monkeypatch):
    monkeypatch.setattr(cor_data, "MARK_TURNS", True)


def test_timestamp_gap():
    a, b = "2023/05/20 (Sat) 23:30", "2023/05/21 (Sun) 01:00"
    assert hours_since_epoch(b) - hours_since_epoch(a) == pytest.approx(1.5)


def test_entry_expires_after_its_lifetime_and_use_refreshes_it():
    c = PrefixCache(CacheScenario("t", block_tokens=1, ttl_hours=2))
    ids = np.arange(10)
    hits = []
    for now in (0, 2, 4, 6.5):          # 2 h after last use: still cached; 2.5 h: gone
        c.now = now
        hits.append(c.lookup_and_store("u", ids)[0])
    assert hits == [0, 10, 10, 0]


@pytest.mark.parametrize("strat", list(REGISTRY))
def test_lifetime_limits(strat, question, cfg, approx_tc):
    q = {**question}
    rows, _ = replay(q, strat, cfg, approx_tc)
    assert all(r["hit__ttl_long"] == r["hit__baseline"] for r in rows)
    assert all(r["hit__ttl_short"] <= r["hit__baseline"] for r in rows)
    if strat == "full_history":         # tied dates share a cache; every other session starts cold
        cold = [r for r in rows if r["hit__ttl_short"] == 0]
        assert len(cold) == len(rows) - 1


@pytest.mark.parametrize("strat", list(REGISTRY))
def test_chat_layout_keeps_the_text(strat, question, cfg, approx_tc, monkeypatch):
    _, single = replay(question, strat, cfg, approx_tc)
    monkeypatch.setattr(cor_data, "MARK_TURNS", True)
    _, chat = replay(question, strat, cfg, approx_tc, "chat")
    assert len(single) == len(chat)
    for s, c in zip(single, chat):
        text = "\n".join(m["content"] for m in c)
        assert not any(ch in text for ch in (START, MID, END))
        words = [w for w in s[-1]["content"].split() if w[0] == "S" and "T" in w]    # turn ids
        got = [w for w in text.split() if w[0] == "S" and "T" in w]
        assert got == words or got == words[:-1]    # continuation: without the reply being generated


def test_full_history_request_is_a_prefix_of_the_next(question, cfg, approx_tc, marked):
    rows, _ = replay(question, "full_history", cfg, approx_tc, "chat")
    cont = [r for r in rows if r["kind"] == "continuation"]
    assert cont[0]["hit__req"] == 0 and all(r["hit__req"] > 0 for r in cont[1:])
    assert rows[-1]["hit__req"] > 0
    assert all(r["hit__req"] <= r["hit__baseline"] for r in rows)


def test_single_layout_never_repeats_a_whole_request(question, cfg, approx_tc):
    rows, _ = replay(question, "full_history", cfg, approx_tc)
    assert all(r["hit__req"] == 0 for r in rows)


def test_marks_are_removed_exactly():
    assert plain_text(f"### S\n{START}User{MID}a: b{END}\n{START}Assistant{MID}c{END}") == "### S\nUser: a: b\nAssistant: c"


def test_summary_calls_are_not_reformatted():
    m = [{"role": "system", "content": "s"}, {"role": "user", "content": f"{START}User{MID}a{END}"}]
    assert to_chat(m, "summary") == [m[0], {"role": "user", "content": "User: a"}]
