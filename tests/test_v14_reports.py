"""Lifetime rule, provider pricing by lifetime and log merging used for the v14 reports."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import lifetime_turn_level as L  # noqa: E402
from merge_strategies import merge  # noqa: E402

P = {"hit": 0.003, "miss": 0.15, "output": 0.6}
INF = float("inf")


def calls(strategy="full_history"):
    return pd.DataFrame({"qid": "q", "strategy": strategy, "session": [1, 2, 3], "prompt_tokens": [100, 200, 300],
                         "out": [10, 10, 10], "warm": [0, 64, 192], "cold": [0, 0, 64]})


def test_lifetime_rule_uses_the_gap_before_each_session():
    c, gaps = calls(), {"q": [INF, 2.0, 30.0]}
    g = L.gap_column(c, gaps)
    assert list(L.hits(c, g, 1, "warm", None)) == [0, 0, 0]
    assert list(L.hits(c, g, 24, "warm", None)) == [0, 64, 0]
    assert list(L.hits(c, g, 24, "warm", "cold")) == [0, 64, 64]
    assert list(L.hits(c, g, INF, "warm", None)) == [0, 64, 192]


def test_cost_never_rises_with_a_longer_lifetime():
    d = L.price(calls(), {"q": [INF, 2.0, 30.0]}, "warm", "cold", P).set_index("lifetime")["cost_cache_per_q_$"]
    v = [d[k] for k in L.LIFETIMES]
    assert all(a >= b - 1e-15 for a, b in zip(v, v[1:]))


def test_provider_table_takes_the_cheaper_of_cache_on_and_off():
    p = {"openai_gpt56_terra": {"hit": 0.2, "miss": 2.0, "output": 12.0, "write": 1.25}}
    t = L.provider_table({"session": (calls(), "warm", None)}, {"q": [INF, 2.0, 30.0]}, p)
    assert np.allclose(t["cost_best_$"], t[["cost_cache_on_$", "cost_cache_off_$"]].min(axis=1))
    short = t[t.lifetime_h == 0.5].iloc[0]
    assert short["cost_cache_on_$"] > short["cost_cache_off_$"]      # no hits: the write premium only adds cost


def test_merge_replaces_only_the_rerun_strategies():
    old = pd.concat([calls("full_history"), calls("periodic_summary")])
    new = calls("periodic_summary").assign(out=99)
    m = merge(old, new)
    assert len(m) == 6
    assert set(m[m.strategy == "periodic_summary"].out) == {99} and set(m[m.strategy == "full_history"].out) == {10}
    with pytest.raises(ValueError):
        merge(old, new.assign(qid="other"))
