"""Scenario-based prefix-cache simulator (offline; never calls any API).

EVERYTHING THIS MODULE PRODUCES IS SIMULATED. Hit/miss counts are what a cache *would*
bill under stated assumptions; they are not provider measurements. Accuracy is never
produced here: the model's answers are placeholders from the original SimClient.

Design
------
* The ORIGINAL `SimClient` (src/cor/client.py) is left unchanged. `ScenarioClient` wraps it:
  the original client still produces the output text (so running-summary prompts are exactly
  what the original simulator produced) and its own hit/miss numbers are kept as the
  "legacy" accounting for comparison.
* Prompts come from the ORIGINAL `run_unit` (src/cor/runner.py), so every strategy receives
  byte-identical inputs to those the real experiment would send.
* Exact token accounting: prompts are rendered with the model's chat template and tokenized
  to ids; prefix matches are measured on token ids, not on characters.
* Every scenario is evaluated on the same prompt stream in one pass, so differences between
  scenarios are caused only by the cache assumptions.

Cache assumptions (one `CacheScenario` per combination)
--------------------------------------------------------
match          token_prefix      any shared token prefix is reusable (DeepSeek's documented
                                 behaviour: prefix reuse inside a user message counts)
               message_boundary  reuse only up to the start of a role marker (whole messages)
               request_prefix    reuse only if an ENTIRE earlier request is a prefix
block_tokens   hits are counted in whole blocks (DeepSeek documents 64-token units)
lookback       how many earlier prompts of the unit the cache holds (None = all)
build_lag      of those, the N most recent are not yet usable (cache construction delay)
p_lookup_fail  probability that a lookup returns nothing (best-effort cache). The EXPECTED
               value is used, so results are deterministic: hit = (1 - p) * matched_blocks
scope          unit: one cache per (question, strategy, run, attempt) - what the run nonce
               enforces; global: one shared cache, used to test that the nonce isolates units
expire_between_sessions
               True: the cache is emptied whenever a new session starts. Models real use, where
               sessions are hours or days apart and a provider cache has long expired. Only has
               an effect when the caller announces session starts (ScenarioClient.new_session).
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np

from .chatlayout import plain, to_chat
from .client import LLMResult, SimClient

SIM_LABEL = "SIMULATED"
MATCH_MODES = ("token_prefix", "message_boundary", "request_prefix")
SCOPES = ("unit", "global")


@dataclass(frozen=True)
class CacheScenario:
    name: str
    match: str = "token_prefix"
    block_tokens: int = 64
    lookback: int | None = 4
    build_lag: int = 0
    p_lookup_fail: float = 0.0
    scope: str = "unit"
    expire_between_sessions: bool = False   # cache is empty at the start of every session (TTL expired)
    ttl_hours: float | None = None  # entry lifetime since last use, on the sessions' real timestamps (None = never)
    role: str = "scenario"          # scenario | assumption_test
    description: str = ""

    def __post_init__(self):
        if self.match not in MATCH_MODES:
            raise ValueError(f"{self.name}: match must be one of {MATCH_MODES}")
        if self.scope not in SCOPES:
            raise ValueError(f"{self.name}: scope must be one of {SCOPES}")
        if self.block_tokens < 1:
            raise ValueError(f"{self.name}: block_tokens must be >= 1")
        if self.lookback is not None and self.lookback < 1:
            raise ValueError(f"{self.name}: lookback must be >= 1 or null")
        if self.build_lag < 0:
            raise ValueError(f"{self.name}: build_lag must be >= 0")
        if self.ttl_hours is not None and self.ttl_hours <= 0:
            raise ValueError(f"{self.name}: ttl_hours must be > 0 or null")
        if not 0.0 <= self.p_lookup_fail <= 1.0:
            raise ValueError(f"{self.name}: p_lookup_fail must be in [0, 1]")

    def as_dict(self):
        return asdict(self)


def load_scenarios(cfg_scen):
    """cfg_scen: the parsed sim_scenarios.yaml -> list[CacheScenario] (order preserved)."""
    defaults = cfg_scen.get("defaults", {}) or {}
    out = []
    for name, spec in (cfg_scen.get("scenarios") or {}).items():
        out.append(CacheScenario(name=name, **{**defaults, **(spec or {})}))
    names = [s.name for s in out]
    if len(set(names)) != len(names):
        raise ValueError("duplicate scenario names")
    return out


def lcp(a, b) -> int:
    """Length of the longest common prefix of two token-id sequences."""
    a = np.asarray(a)
    b = np.asarray(b)
    n = min(len(a), len(b))
    if n == 0:
        return 0
    neq = np.flatnonzero(a[:n] != b[:n])
    return int(neq[0]) if len(neq) else n


class PrefixCache:
    """One scenario's cache state. `lookup_and_store` returns (matched_blocks_tokens, expected_hit)."""

    def __init__(self, scenario: CacheScenario):
        self.s = scenario
        self.store: dict[str, list[np.ndarray]] = {}
        self.times: dict[str, list[float]] = {}     # when each stored prompt was sent (hours)
        self.now = 0.0

    def _key(self, unit_key):
        return unit_key if self.s.scope == "unit" else "*"

    def matched_tokens(self, prev_ids, ids, boundaries):
        L = lcp(prev_ids, ids)
        if self.s.match == "token_prefix":
            return L
        if self.s.match == "request_prefix":
            return len(prev_ids) if L == len(prev_ids) else 0
        # message_boundary: largest boundary b with b <= L (tokens [0:b] are whole messages)
        return max((b for b in boundaries if b <= L), default=0)

    def candidates(self, unit_key):
        """The cache holds the last `lookback` prompts; the newest `build_lag` of those are not
        usable yet. So a lagged scenario's candidates are always a subset of the unlagged ones."""
        prev = self.store.get(self._key(unit_key), [])
        if self.s.ttl_hours is not None:
            # a prefix is refreshed by every prompt that contains it, and each such prompt is stored
            # with its own time, so an entry's age is simply the time since it was sent
            times = self.times.get(self._key(unit_key), [])
            prev = [p for p, t in zip(prev, times) if self.now - t <= self.s.ttl_hours + 1e-9]
        if self.s.lookback is not None:
            prev = prev[-self.s.lookback:]
        return prev[: len(prev) - self.s.build_lag] if self.s.build_lag else prev

    def lookup_and_store(self, unit_key, ids, boundaries=()):
        ids = np.asarray(ids)
        best = max((self.matched_tokens(p, ids, boundaries) for p in self.candidates(unit_key)), default=0)
        block = self.s.block_tokens
        matched = min(len(ids), (best // block) * block)
        hit = matched * (1.0 - self.s.p_lookup_fail)
        prev = self.store.setdefault(self._key(unit_key), [])
        prev.append(ids)
        times = self.times.setdefault(self._key(unit_key), [])
        times.append(self.now)
        if self.s.lookback is not None and len(prev) > self.s.lookback:   # bound memory
            del prev[: len(prev) - self.s.lookback]
            del times[: len(times) - self.s.lookback]
        return matched, hit

    def drop(self, unit_key):
        if self.s.scope == "unit":
            self.store.pop(unit_key, None)
            self.times.pop(unit_key, None)

    def new_session(self, unit_key):
        if self.s.expire_between_sessions:
            self.store.pop(self._key(unit_key), None)
            self.times.pop(self._key(unit_key), None)


# ---------------------------------------------------------------- prompt encoders
class ChatTemplateEncoder:
    """Exact prompt tokens: render messages with the tokenizer's chat template (as the serving
    stack does) and tokenize. Boundaries = positions of role-marker special tokens + end."""

    def __init__(self, tc):
        if tc._tok is None:
            raise RuntimeError("Exact token accounting needs the real tokenizer (TokenCounter.exact).")
        self.tc = tc
        self.tok = tc._tok
        if not getattr(self.tok, "chat_template", None):
            raise RuntimeError("Tokenizer has no chat template; exact prompt accounting impossible.")
        added = set(self.tok.get_added_vocab().values())
        probe = self._ids([{"role": "system", "content": "a"}, {"role": "user", "content": "b"}])
        bos = getattr(self.tok, "bos_token_id", None)
        self.role_ids = {i for i in probe if i in added and i != bos}
        if not self.role_ids:
            raise RuntimeError("Could not identify role-marker tokens in the chat template.")
        self.name = getattr(self.tok, "name_or_path", "unknown")

    def render(self, messages):
        return self.tok.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)

    def _ids(self, messages):
        text = self.render(messages)
        with self.tc._lock:
            return self.tok(text, add_special_tokens=False)["input_ids"]

    def encode(self, messages):
        ids = np.asarray(self._ids(messages), dtype=np.int64)
        bounds = [int(k) for k in np.flatnonzero(np.isin(ids, list(self.role_ids)))]
        return ids, bounds + [len(ids)]


class CharEncoder:
    """Deterministic test encoder: one token per character; role markers are negative ids.
    Layout mirrors a chat template: <BOS> then, per message, <role> content; then <assistant>."""

    ROLE = {"system": -2, "user": -3, "assistant": -4}

    def __init__(self):
        self.name = "char-test-encoder"

    def encode(self, messages):
        ids, bounds = [-1], []
        for m in messages:
            if m["role"] != "system":
                bounds.append(len(ids))
                ids.append(self.ROLE[m["role"]])
            ids.extend(ord(c) for c in m["content"])
        bounds.append(len(ids))
        ids.append(self.ROLE["assistant"])
        return np.asarray(ids, dtype=np.int64), bounds + [len(ids)]


# ---------------------------------------------------------------- client used by run_unit
class ScenarioClient:
    """Drop-in replacement for SimClient in the ORIGINAL run_unit.

    For every call: (1) the original SimClient runs unchanged -> output text + legacy hit/miss;
    (2) the prompt is encoded exactly; (3) every scenario cache is queried on the same ids.
    The per-call record is left in `self.pending` for `RowCollector` to merge with run_unit's
    own log record (which carries qid / strategy / run / kind / session)."""

    model_name = "simulator-scenarios"

    def __init__(self, cfg, tc, encoder, scenarios, primary="baseline", layout="single"):
        if layout not in ("single", "chat"):
            raise ValueError("layout must be 'single' or 'chat'")
        if primary not in {s.name for s in scenarios}:
            raise ValueError(f"primary scenario {primary!r} not in scenarios")
        sim_cfg = {**cfg, "sim": {**cfg["sim"], "latency_s": 0.0}}
        self.legacy = SimClient(sim_cfg, tc)
        self.encoder = encoder
        self.scenarios = list(scenarios)
        self.caches = {s.name: PrefixCache(s) for s in scenarios}
        self.primary = primary
        self.pending = None
        self.layout = layout

    def set_clock(self, hours):
        """Time of the session about to be replayed, from the benchmark's timestamps."""
        for c in self.caches.values():
            c.now = hours

    def chat(self, messages, max_tokens, unit_key, kind):
        if self.pending is not None:
            raise RuntimeError("previous call record was not collected")
        sent = messages
        if self.layout == "chat":
            sent = to_chat(messages, kind)       # what the provider would receive
            messages = plain(messages)           # the original simulator still sees the original text
        leg = self.legacy.chat(messages, max_tokens, unit_key, kind)
        ids, bounds = self.encoder.encode(sent)
        row = {"label": SIM_LABEL, "kind": kind, "prompt_tokens": int(len(ids)),
               "legacy_prompt_tokens": int(leg.hit + leg.miss), "legacy_hit": int(leg.hit),
               "out": int(leg.out)}
        for name, cache in self.caches.items():
            matched, hit = cache.lookup_and_store(unit_key, ids, bounds)
            row[f"matched__{name}"] = int(matched)
            row[f"hit__{name}"] = float(hit)
        self.pending = row
        hit = int(round(row[f"hit__{self.primary}"]))
        return LLMResult(leg.text, hit, int(len(ids)) - hit, leg.out, 0.0, self.model_name)

    def drop(self, unit_key):
        self.legacy.drop(unit_key)
        for c in self.caches.values():
            c.drop(unit_key)

    def new_session(self, unit_key):
        """A new session starts: scenarios with expire_between_sessions lose their cache."""
        for c in self.caches.values():
            c.new_session(unit_key)


class RowCollector:
    """Plays the role of run_unit's calls_log: merges its record with the client's pending row."""

    KEYS = ("qid", "strategy", "run", "kind", "session", "mode")

    def __init__(self, client):
        self.client = client
        self.rows = []

    def write(self, rec):
        row = self.client.pending
        if row is None or row["kind"] != rec["kind"]:
            raise RuntimeError("call log out of sync with ScenarioClient")
        self.client.pending = None
        row.update({k: rec[k] for k in self.KEYS})
        self.rows.append(row)


class NullLogger:
    def write(self, rec):
        pass
