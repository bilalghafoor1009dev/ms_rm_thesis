"""The seven memory strategies. Each one only decides WHAT TEXT the model sees;
prompt layout, model and call schedule are identical for all of them.

  full_history      no management (baseline)
  rolling_window    sliding window
  running_summary   incremental summarisation (summary rewritten after every session)
  periodic_summary  periodic summarisation (summary rewritten every N sessions)
  bm25              sparse keyword retrieval
  dense             dense vector retrieval (local sentence embeddings, cosine similarity)
  hybrid            BM25 + dense, fused with reciprocal rank fusion
"""
import re

import numpy as np
from rank_bm25 import BM25Okapi

from .data import render_session, render_turn_groups
from .embed import get_embedder
from .prompts import summary_messages

_WORD = re.compile(r"\w+")


def _bm25_tokens(text):
    return _WORD.findall(text.lower())


class Strategy:
    name = "base"

    def __init__(self, cfg, tc):
        self.cfg, self.tc = cfg, tc

    def reset(self, sessions):
        self.sessions = sessions
        self.rendered = [render_session(s) for s in sessions]

    def context_for_session(self, i):           # i = 0-based index of the current session
        raise NotImplementedError

    def context_for_question(self, question):
        raise NotImplementedError

    def after_session(self, i, call, nonce):    # hook for strategies that make extra calls
        pass


class FullHistory(Strategy):
    """Everything, appended in order -> prompt prefix is stable (cache-friendly)."""
    name = "full_history"

    def context_for_session(self, i):
        return "\n\n".join(self.rendered[: i + 1])

    def context_for_question(self, question):
        return "\n\n".join(self.rendered)


class RollingWindow(Strategy):
    """Most recent turns that fit in window_tokens, cut at turn boundaries."""
    name = "rolling_window"

    def _window(self, upto):
        budget = self.cfg.get("window_tokens", 8000)
        groups, used = [], 0
        for s in reversed(self.sessions[: upto + 1]):
            kept = []
            for t in reversed(s.turns):
                n = self.tc.count(t.content) + 3
                if used + n > budget and (kept or groups):
                    break
                kept.append(t)
                used += n
            if kept:
                groups.append((s, list(reversed(kept))))
            if used >= budget or len(kept) < len(s.turns):
                break
        return render_turn_groups(list(reversed(groups)))

    def context_for_session(self, i):
        return self._window(i)

    def context_for_question(self, question):
        return self._window(len(self.sessions) - 1)


class PeriodicWindow(RollingWindow):
    """Cache-friendly sliding window: the window's starting point moves only every
    `every_sessions` sessions. At a move, the start is set exactly as the ordinary sliding window
    would set it (the most recent `window_tokens`); until the next move, newer turns are appended
    after it, so the start of the prompt stays the same for a whole period. The context therefore
    grows beyond `window_tokens` between two moves, as periodic summarisation does."""
    name = "rolling_window_periodic"

    def reset(self, sessions):
        super().reset(sessions)
        self.anchor = None                      # (session list index, turn index) where the window starts
        self.moved_at = None                    # session index of the last move

    def _every(self):
        return max(1, int(self.cfg.get("every_sessions", 5)))

    def _first_kept(self, upto):                # start of the ordinary window ending at session `upto`
        budget = self.cfg.get("window_tokens", 8000)
        start, used = (upto, len(self.sessions[upto].turns)), 0
        for si in range(upto, -1, -1):
            turns = self.sessions[si].turns
            for ti in range(len(turns) - 1, -1, -1):
                n = self.tc.count(turns[ti].content) + 3
                if used + n > budget and used > 0:
                    return start
                start, used = (si, ti), used + n
        return start

    def _context(self, upto):
        if self.moved_at is None or upto - self.moved_at >= self._every():
            self.anchor, self.moved_at = self._first_kept(upto), upto
        si, ti = self.anchor
        groups = [(self.sessions[si], self.sessions[si].turns[ti:])]
        groups += [(s, list(s.turns)) for s in self.sessions[si + 1: upto + 1]]
        return render_turn_groups([g for g in groups if g[1]])

    def context_for_session(self, i):
        return self._context(i)

    def context_for_question(self, question):
        return self._context(len(self.sessions) - 1)


class RunningSummary(Strategy):
    """Incremental summarisation: summary of earlier sessions (rewritten after every session)
    + the current session."""
    name = "running_summary"

    def summary_input_sessions(self, i):        # 1-based sessions a summary call after session i may show
        return {i + 1}

    def reset(self, sessions):
        super().reset(sessions)
        self.summary = ""

    def _summary_block(self):
        return "Summary of earlier sessions:\n" + (self.summary or "(none yet)")

    def context_for_session(self, i):
        return f"{self._summary_block()}\n\nCurrent session:\n{self.rendered[i]}"

    def context_for_question(self, question):
        return self._summary_block()

    def after_session(self, i, call, nonce):
        max_t = self.cfg.get("max_summary_tokens", 1500)
        res = call("summary", summary_messages(nonce, self.summary, self.rendered[i]))
        self.summary = self.tc.truncate(res.text.strip(), max_t)


class PeriodicSummary(Strategy):
    """Periodic summarisation: the summary is rewritten only every `every_sessions` sessions.
    In between, the sessions since the last rewrite are appended verbatim after the summary, so
    the start of the prompt stays the same for a whole period (cache-friendly within a period)."""
    name = "periodic_summary"

    def reset(self, sessions):
        super().reset(sessions)
        self.summary = ""
        self.done = 0                           # number of sessions already folded into the summary

    def _every(self):
        return max(1, int(self.cfg.get("every_sessions", 5)))

    def _context(self, upto):                   # summary + every not-yet-summarised session < upto
        block = "Summary of earlier sessions:\n" + (self.summary or "(none yet)")
        recent = self.rendered[self.done: upto]
        if not recent:
            return block
        return block + "\n\nSessions since the last summary:\n" + "\n\n".join(recent)

    def context_for_session(self, i):
        return self._context(i + 1)

    def context_for_question(self, question):
        return self._context(len(self.sessions))

    def summary_input_sessions(self, i):
        return set(range(self.done + 1, i + 2))

    def after_session(self, i, call, nonce):
        if i + 1 - self.done < self._every():
            return
        max_t = self.cfg.get("max_summary_tokens", 1500)
        text = "\n\n".join(self.rendered[self.done: i + 1])
        res = call("summary", summary_messages(nonce, self.summary, text, plural=True))
        self.summary = self.tc.truncate(res.text.strip(), max_t)
        self.done = i + 1


class _Retrieval(Strategy):
    """Top-k most relevant PAST turns (shown in chronological order) + the current session.
    Subclasses only decide how past turns are ranked."""
    is_retrieval = True

    def reset(self, sessions):
        super().reset(sessions)
        self.turns = [(s, t) for s in sessions for t in s.turns]
        self.turn_session_idx = [s.index - 1 for s, _ in self.turns]

    def _order(self, n, query, session):        # indices of the first n turns, best first
        raise NotImplementedError

    def _retrieve(self, query, before_session, session=None):
        n = sum(1 for k in self.turn_session_idx if k < before_session)
        if n == 0:
            return "(none yet)"
        top = sorted(self._order(n, query, session)[: self.cfg.get("top_k", 10)])
        groups = []
        for k in top:
            s, t = self.turns[k]
            if groups and groups[-1][0] is s:
                groups[-1][1].append(t)
            else:
                groups.append((s, [t]))
        return render_turn_groups(groups)

    tail = False                                # True: current session first, retrieved turns last

    def context_for_session(self, i):
        past = self._retrieve(self.rendered[i], before_session=i, session=i)
        if self.tail:                           # the stable part (current session) leads the prompt
            return f"Current session:\n{self.rendered[i]}\n\nRelevant past excerpts:\n{past}"
        return f"Relevant past excerpts:\n{past}\n\nCurrent session:\n{self.rendered[i]}"

    def context_for_question(self, question):
        return "Relevant past excerpts:\n" + self._retrieve(question, before_session=len(self.sessions))


class _BM25Mixin:
    def _bm25_reset(self):
        self.tok = [_bm25_tokens(t.content) for _, t in self.turns]

    def _bm25_order(self, n, query):            # index is rebuilt on past turns only: no future IDF
        scores = BM25Okapi(self.tok[:n]).get_scores(_bm25_tokens(query))
        return sorted(range(n), key=lambda k: -scores[k])


class _DenseMixin:
    """Each turn is embedded on its own, so a turn's vector never depends on later turns.
    Query for a session = mean of that session's turn vectors (no text is cut to fit the
    embedding model); query for the final question = the embedded question."""
    embedder = None                             # set by make_strategy
    turn_limit = None                           # turn-level replay: only the first N turns of the session

    def _dense_reset(self):
        self.vecs = self.embedder.passages([t.content for _, t in self.turns])

    def _dense_order(self, n, query, session):
        if session is None:
            qv = self.embedder.query(query)
        else:
            rows = [k for k, si in enumerate(self.turn_session_idx) if si == session][: self.turn_limit]
            if not rows:
                return list(range(n))
            qv = self.vecs[rows].mean(axis=0)
        sims = self.vecs[:n] @ qv
        return [int(k) for k in np.argsort(-sims, kind="stable")]


class BM25Retrieval(_BM25Mixin, _Retrieval):
    """Sparse retrieval: top-k past turns by BM25 keyword score."""
    name = "bm25"

    def reset(self, sessions):
        super().reset(sessions)
        self._bm25_reset()

    def _order(self, n, query, session):
        return self._bm25_order(n, query)


class DenseRetrieval(_DenseMixin, _Retrieval):
    """Dense retrieval: top-k past turns by cosine similarity of sentence embeddings."""
    name = "dense"
    needs_embedder = True

    def reset(self, sessions):
        super().reset(sessions)
        self._dense_reset()

    def _order(self, n, query, session):
        return self._dense_order(n, query, session)


def rrf_order(rankings, k=60):
    """Reciprocal rank fusion: score(d) = sum over rankings of 1 / (k + rank of d), rank from 1.
    Ties are broken by the lower index, so the result is deterministic."""
    score = {}
    for order in rankings:
        for rank, d in enumerate(order, start=1):
            score[d] = score.get(d, 0.0) + 1.0 / (k + rank)
    return sorted(score, key=lambda d: (-score[d], d))


class HybridRetrieval(_BM25Mixin, _DenseMixin, _Retrieval):
    """Hybrid retrieval: BM25 and dense rankings of the same past turns, fused with RRF."""
    name = "hybrid"
    needs_embedder = True

    def reset(self, sessions):
        super().reset(sessions)
        self._bm25_reset()
        self._dense_reset()

    def _order(self, n, query, session):
        return rrf_order([self._bm25_order(n, query), self._dense_order(n, query, session)],
                         self.cfg.get("rrf_k", 60))


class BM25Tail(BM25Retrieval):
    """BM25 retrieval with the cache-friendly layout (retrieved turns after the current session)."""
    name, tail = "bm25_tail", True


class DenseTail(DenseRetrieval):
    """Dense retrieval with the cache-friendly layout."""
    name, tail = "dense_tail", True


class HybridTail(HybridRetrieval):
    """Hybrid retrieval with the cache-friendly layout."""
    name, tail = "hybrid_tail", True


REGISTRY = {c.name: c for c in (FullHistory, RollingWindow, RunningSummary, PeriodicSummary,
                                BM25Retrieval, DenseRetrieval, HybridRetrieval)}
# cache-friendly layout variants (reviewer request): same text as their base strategy, reordered
# or moved less often so that the start of the prompt stays stable. Kept out of the default list
# so that the seven-strategy runs are unchanged; select them with --strategies.
VARIANTS = {c.name: c for c in (PeriodicWindow, BM25Tail, DenseTail, HybridTail)}
ALL_STRATEGIES = {**REGISTRY, **VARIANTS}
SUMMARY_STRATEGIES = ("running_summary", "periodic_summary")


def make_strategy(name, cfg, tc):
    params = cfg["strategies"].get(name)
    if params is None and name in VARIANTS:     # a variant uses its base strategy's settings
        base = {"rolling_window_periodic": "rolling_window"}.get(name, name.replace("_tail", ""))
        params = cfg["strategies"].get(base, {})
    strat = ALL_STRATEGIES[name](params or {}, tc)
    if getattr(strat, "needs_embedder", False):
        strat.embedder = get_embedder(cfg.get("embedding"), cfg.get("_root", "."))
    return strat
