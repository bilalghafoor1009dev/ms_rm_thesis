"""Cache-simulator mechanics: prefix matching, block rounding, persistence, scope, scenarios."""
import random
import socket
from dataclasses import replace
import numpy as np
import pytest
import yaml

from conftest import ROOT, make_question
from cor.cachesim import (SIM_LABEL, CacheScenario, CharEncoder, NullLogger, PrefixCache, RowCollector,
                          ScenarioClient, lcp, load_scenarios)
from cor.client import SimClient
from cor.runner import run_unit


def ids(n, start=0):
    return np.arange(start, start + n)


# ---------------------------------------------------------------- lcp
@pytest.mark.parametrize("a,b,expected", [
    ([], [], 0), ([1, 2], [], 0), ([1, 2, 3], [1, 2, 3], 3), ([1, 2, 3], [1, 2], 2),
    ([1, 2, 3], [1, 9, 3], 1), ([9], [1], 0)])
def test_lcp(a, b, expected):
    assert lcp(a, b) == expected
    assert lcp(b, a) == expected


# ---------------------------------------------------------------- validation
@pytest.mark.parametrize("kw", [{"match": "fuzzy"}, {"scope": "team"}, {"block_tokens": 0},
                                {"lookback": 0}, {"build_lag": -1}, {"p_lookup_fail": 1.5}])
def test_scenario_validation(kw):
    with pytest.raises(ValueError):
        CacheScenario(name="x", **kw)


# ---------------------------------------------------------------- matching + blocks
@pytest.mark.parametrize("shared,expected", [(0, 0), (63, 0), (64, 64), (130, 128), (300, 256)])
def test_token_prefix_block_rounding(shared, expected):
    c = PrefixCache(CacheScenario("s", block_tokens=64))
    first = np.concatenate([ids(shared), ids(50, 10_000)])
    second = np.concatenate([ids(shared), ids(50, 20_000)])
    assert c.lookup_and_store("u", first) == (0, 0.0)          # cold start
    matched, hit = c.lookup_and_store("u", second)
    assert matched == expected and hit == expected


def test_identical_prompt_never_exceeds_prompt_length():
    c = PrefixCache(CacheScenario("s", block_tokens=64))
    c.lookup_and_store("u", ids(100))
    matched, _ = c.lookup_and_store("u", ids(100))
    assert matched == 64 <= 100


def test_request_prefix_requires_whole_earlier_request():
    c = PrefixCache(CacheScenario("s", match="request_prefix", block_tokens=8))
    c.lookup_and_store("u", ids(40))
    assert c.lookup_and_store("u", np.concatenate([ids(40), ids(10, 500)]))[0] == 40   # extension: hit
    c2 = PrefixCache(CacheScenario("s", match="request_prefix", block_tokens=8))
    c2.lookup_and_store("u", np.concatenate([ids(40), [999]]))                          # earlier request ends differently
    assert c2.lookup_and_store("u", np.concatenate([ids(40), ids(10, 500)]))[0] == 0


def test_message_boundary_reuses_only_whole_messages():
    enc = CharEncoder()
    sys_msg = {"role": "system", "content": "s" * 70}
    a, ba = enc.encode([sys_msg, {"role": "user", "content": "x" * 200}])
    b, bb = enc.encode([sys_msg, {"role": "user", "content": "x" * 200 + "y" * 50}])
    tok = PrefixCache(CacheScenario("t", match="token_prefix", block_tokens=8))
    msg = PrefixCache(CacheScenario("m", match="message_boundary", block_tokens=8))
    for c in (tok, msg):
        c.lookup_and_store("u", a, ba)
    assert tok.lookup_and_store("u", b, bb)[0] == ((1 + 70 + 1 + 200) // 8) * 8   # shares the user prefix
    assert msg.lookup_and_store("u", b, bb)[0] == ((1 + 70) // 8) * 8             # BOS + system only


# ---------------------------------------------------------------- persistence
def test_lookback_limits_which_prompts_persist():
    target = np.concatenate([ids(128), ids(10, 9000)])
    c = PrefixCache(CacheScenario("s", lookback=1, block_tokens=64))
    c.lookup_and_store("u", ids(128))                  # matches target
    c.lookup_and_store("u", ids(128, 5000))            # unrelated; evicts the first
    assert c.lookup_and_store("u", target)[0] == 0
    c_all = PrefixCache(CacheScenario("s", lookback=None, block_tokens=64))
    c_all.lookup_and_store("u", ids(128))
    c_all.lookup_and_store("u", ids(128, 5000))
    assert c_all.lookup_and_store("u", target)[0] == 128


def test_build_lag_hides_most_recent_prompt():
    c = PrefixCache(CacheScenario("s", build_lag=1, block_tokens=64))
    c.lookup_and_store("u", ids(128))
    assert c.lookup_and_store("u", np.concatenate([ids(128), [1]]))[0] == 0    # previous not ready yet
    assert c.lookup_and_store("u", np.concatenate([ids(128), [2]]))[0] == 128  # two back is ready


def test_lagged_candidates_are_subset_of_unlagged():
    """Property: with the same lookback, a lagged cache never matches more than an unlagged one."""
    rng = random.Random(1)
    base = PrefixCache(CacheScenario("b", lookback=4, block_tokens=4))
    lag = PrefixCache(CacheScenario("c", lookback=4, build_lag=1, block_tokens=4))
    stem = [rng.randrange(3) for _ in range(30)]
    for _ in range(300):
        p = np.asarray(stem[: rng.randrange(31)] + [rng.randrange(1000) for _ in range(rng.randrange(20))])
        assert lag.lookup_and_store("u", p)[0] <= base.lookup_and_store("u", p)[0]


def test_lookup_failure_uses_expected_value():
    c = PrefixCache(CacheScenario("s", p_lookup_fail=0.25, block_tokens=64))
    c.lookup_and_store("u", ids(256))
    matched, hit = c.lookup_and_store("u", np.concatenate([ids(256), [7]]))
    assert matched == 256 and hit == pytest.approx(192.0)


def test_unit_scope_isolates_and_global_scope_shares():
    unit = PrefixCache(CacheScenario("u", scope="unit"))
    glob = PrefixCache(CacheScenario("g", scope="global"))
    for c in (unit, glob):
        c.lookup_and_store("A", ids(256))
    assert unit.lookup_and_store("B", ids(256))[0] == 0
    assert glob.lookup_and_store("B", ids(256))[0] > 0
    unit.drop("A")
    assert "A" not in unit.store


# ---------------------------------------------------------------- scenario file
def test_repo_scenarios_load_and_baseline_matches_original_simulator(cfg):
    scen_cfg = yaml.safe_load((ROOT / "config" / "sim_scenarios.yaml").read_text())
    sc = {s.name: s for s in load_scenarios(scen_cfg)}
    assert {"optimistic", "baseline", "conservative"} <= sc.keys()
    assert scen_cfg["primary"] in sc
    b = sc["baseline"]
    # original SimClient: token prefix over the last 4 prompts of the unit, cfg block size, no failures
    assert (b.match, b.lookback, b.build_lag, b.p_lookup_fail, b.scope) == ("token_prefix", 4, 0, 0.0, "unit")
    assert b.block_tokens == cfg["sim"]["cache_block_tokens"]
    o, c = sc["optimistic"], sc["conservative"]
    assert o.lookback is None and c.build_lag >= b.build_lag and c.p_lookup_fail >= b.p_lookup_fail


# ---------------------------------------------------------------- end-to-end via ORIGINAL run_unit
SCEN = [CacheScenario("optimistic", lookback=None), CacheScenario("baseline"),
        CacheScenario("conservative", build_lag=1, p_lookup_fail=0.1),
        CacheScenario("test_global_scope", scope="global")]


def _run(client, q, strategy, run, cfg, tc):
    col = RowCollector(client)
    run_unit(q, strategy, run, client, cfg, tc, col, NullLogger(), "sim_scenarios")
    return col.rows


@pytest.fixture
def small_cfg(cfg):
    c = dict(cfg)
    c["sim"] = {**cfg["sim"], "cache_block_tokens": 8, "latency_s": 0.0}
    c["strategies"] = {**cfg["strategies"], "rolling_window": {"window_tokens": 300}, "bm25": {"top_k": 3}}
    return c


@pytest.mark.parametrize("strategy", ["full_history", "rolling_window", "running_summary", "periodic_summary",
                                      "bm25", "dense", "hybrid"])
def test_end_to_end_rows_are_consistent(small_cfg, approx_tc, strategy):
    q = make_question(n_sessions=5)
    scen = [replace(s, block_tokens=8) for s in SCEN]
    client = ScenarioClient(small_cfg, approx_tc, CharEncoder(), scen)
    rows = _run(client, q, strategy, 1, small_cfg, approx_tc)
    n = len(q["haystack_sessions"])
    every = small_cfg["strategies"]["periodic_summary"]["every_sessions"]
    n_summary = {"running_summary": n, "periodic_summary": n // every}.get(strategy, 0)
    assert len(rows) == n + 1 + n_summary
    for r in rows:
        assert r["label"] == SIM_LABEL
        assert not any("acc" in k or "correct" in k for k in r)                 # never any accuracy
        for s in scen:
            assert 0 <= r[f"hit__{s.name}"] <= r[f"matched__{s.name}"] <= r["prompt_tokens"]
            assert r[f"matched__{s.name}"] % 8 == 0
        assert r["matched__optimistic"] >= r["matched__baseline"]
        assert r["hit__baseline"] >= r["hit__conservative"]
    assert all(rows[0][f"matched__{s.name}"] == 0 for s in scen)               # cold start


def test_full_history_caches_far_better_than_others(small_cfg, approx_tc):
    q = make_question(n_sessions=8)
    rate = {}
    for s in ["full_history", "rolling_window", "running_summary", "bm25"]:
        client = ScenarioClient(small_cfg, approx_tc, CharEncoder(), [CacheScenario("baseline", block_tokens=8)])
        rows = _run(client, q, s, 1, small_cfg, approx_tc)
        rate[s] = sum(r["hit__baseline"] for r in rows) / sum(r["prompt_tokens"] for r in rows)
    assert rate["full_history"] > 0.6
    assert all(rate["full_history"] > 2 * rate[s] for s in rate if s != "full_history")


def test_nonce_isolates_runs_under_a_shared_cache(small_cfg, approx_tc):
    """Run the same (question, strategy) twice through ONE client with a global cache: if the
    nonce works, run 2 gets exactly the per-unit hits, i.e. nothing from run 1."""
    q = make_question(n_sessions=5)
    # block must exceed BOS + "[session-id " + shared hex prefix (<= 24 chars), as 64 tokens does for real
    scen = [CacheScenario("baseline", block_tokens=32), CacheScenario("test_global_scope", scope="global", block_tokens=32)]
    client = ScenarioClient(small_cfg, approx_tc, CharEncoder(), scen)
    rows = _run(client, q, "full_history", 1, small_cfg, approx_tc) + _run(client, q, "full_history", 2, small_cfg, approx_tc)
    assert all(r["matched__test_global_scope"] == r["matched__baseline"] for r in rows)


def test_without_nonce_a_shared_cache_would_leak(small_cfg, approx_tc, monkeypatch):
    """Power check for the test above: with a constant nonce, run 2 DOES reuse run 1's cache."""
    import cor.runner as runner
    monkeypatch.setattr(runner, "make_nonce", lambda *a: "constant")
    q = make_question(n_sessions=5)
    # block must exceed BOS + "[session-id " + shared hex prefix (<= 24 chars), as 64 tokens does for real
    scen = [CacheScenario("baseline", block_tokens=32), CacheScenario("test_global_scope", scope="global", block_tokens=32)]
    client = ScenarioClient(small_cfg, approx_tc, CharEncoder(), scen)
    _run(client, q, "full_history", 1, small_cfg, approx_tc)
    rows2 = _run(client, q, "full_history", 2, small_cfg, approx_tc)
    assert rows2[0]["matched__test_global_scope"] > rows2[0]["matched__baseline"] == 0


def test_scenario_client_preserves_original_simclient_outputs(small_cfg, approx_tc):
    q = make_question(n_sessions=4)
    client = ScenarioClient(small_cfg, approx_tc, CharEncoder(), [CacheScenario("baseline", block_tokens=8)])
    texts = []
    orig_chat = client.legacy.chat

    def spy(*a, **k):
        r = orig_chat(*a, **k)
        texts.append((a, r.text, r.hit, r.miss))
        return r
    client.legacy.chat = spy
    rows = _run(client, q, "running_summary", 1, small_cfg, approx_tc)
    ref = SimClient(small_cfg, approx_tc)
    for (args, text, hit, miss), row in zip(texts, rows):
        r = ref.chat(*args)
        assert (r.text, r.hit, r.miss) == (text, hit, miss)
        assert row["legacy_hit"] == hit and row["legacy_prompt_tokens"] == hit + miss


def test_simulation_makes_no_network_connections(small_cfg, approx_tc, monkeypatch):
    def refuse(*a, **k):
        raise AssertionError("network access attempted")
    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    client = ScenarioClient(small_cfg, approx_tc, CharEncoder(), SCEN[:2])
    _run(client, make_question(n_sessions=3), "bm25", 1, small_cfg, approx_tc)


def test_offline_scripts_never_reference_the_paid_client():
    for f in ["simulate_scenarios.py", "cost_sensitivity.py", "audit_inputs.py", "offline_readiness.py"]:
        src = (ROOT / "scripts" / f).read_text()
        assert "DeepSeekClient" not in src and "OPENAI_API_KEY" not in src and "openai" not in src.lower(), f
    for f in ["cachesim.py", "costs.py", "audit.py"]:
        src = (ROOT / "src" / "cor" / f).read_text()
        assert "DeepSeekClient" not in src and "import openai" not in src, f
