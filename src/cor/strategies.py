"""The four memory strategies. Each one only decides WHAT TEXT the model sees;
prompt layout, model and call schedule are identical for all of them."""
import re

from rank_bm25 import BM25Okapi

from .data import render_session, render_turn_groups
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


class RunningSummary(Strategy):
    """Summary of earlier sessions (rewritten after every session) + the current session."""
    name = "running_summary"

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


class BM25Retrieval(Strategy):
    """Top-k most similar PAST turns (chronological order) + the current session."""
    name = "bm25"

    def reset(self, sessions):
        super().reset(sessions)
        self.turns = [(s, t) for s in sessions for t in s.turns]
        self.turn_session_idx = [s.index - 1 for s, _ in self.turns]
        self.tok = [_bm25_tokens(t.content) for _, t in self.turns]

    def _retrieve(self, query, before_session):
        n = sum(1 for k in self.turn_session_idx if k < before_session)
        if n == 0:
            return "(none yet)"
        bm = BM25Okapi(self.tok[:n])
        scores = bm.get_scores(_bm25_tokens(query))
        top = sorted(sorted(range(n), key=lambda k: -scores[k])[: self.cfg.get("top_k", 10)])
        groups = []
        for k in top:
            s, t = self.turns[k]
            if groups and groups[-1][0] is s:
                groups[-1][1].append(t)
            else:
                groups.append((s, [t]))
        return render_turn_groups(groups)

    def context_for_session(self, i):
        past = self._retrieve(self.rendered[i], before_session=i)
        return f"Relevant past excerpts:\n{past}\n\nCurrent session:\n{self.rendered[i]}"

    def context_for_question(self, question):
        return "Relevant past excerpts:\n" + self._retrieve(question, before_session=len(self.sessions))


REGISTRY = {c.name: c for c in (FullHistory, RollingWindow, RunningSummary, BM25Retrieval)}


def make_strategy(name, cfg, tc):
    return REGISTRY[name](cfg["strategies"].get(name, {}) or {}, tc)
