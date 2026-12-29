"""Loading LongMemEval_S (cleaned), sampling, and rendering sessions as text."""
import json
import random
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class Turn:
    role: str
    content: str


@dataclass
class Session:
    index: int          # 1-based, chronological
    date: str
    turns: list = field(default_factory=list)


def load_dataset(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def draw_samples(data, per_type, pilot_size, seed):
    """Category-balanced main sample + a separate, non-overlapping pilot sample."""
    rng = random.Random(seed)
    by_type = defaultdict(list)
    for q in data:
        by_type[q["question_type"]].append(q["question_id"])
    main = []
    for qtype in sorted(by_type):
        ids = sorted(by_type[qtype])
        rng.shuffle(ids)
        if len(ids) < per_type:
            raise ValueError(f"type {qtype} has only {len(ids)} questions")
        main += ids[:per_type]
    rest = sorted({q["question_id"] for q in data} - set(main))
    rng.shuffle(rest)
    return {"seed": seed, "main": main, "pilot": rest[:pilot_size],
            "types": {t: len(v) for t, v in sorted(by_type.items())}}


def build_sessions(q):
    """Sessions sorted by timestamp, so replay never sees the future.
    LongMemEval dates look like '2023/05/20 (Sat) 02:21' and sort correctly as strings."""
    items = list(zip(q["haystack_dates"], q["haystack_sessions"]))
    order = sorted(range(len(items)), key=lambda k: items[k][0])  # stable sort
    sessions = []
    for n, k in enumerate(order, start=1):
        date, turns = items[k]
        sessions.append(Session(n, date, [Turn(t["role"], t["content"]) for t in turns]))
    return sessions


def hours_since_epoch(date):
    """'2023/05/20 (Sat) 02:21' -> hours, for measuring the real gap between two sessions."""
    return (datetime.strptime(f"{date[:10]} {date[-5:]}", "%Y/%m/%d %H:%M") - datetime(1970, 1, 1)).total_seconds() / 3600


MARK_TURNS = False      # native chat layout only (see chatlayout.py): mark where every turn starts and ends


def turn_line(t):
    if MARK_TURNS:
        return f"\x1e{'User' if t.role == 'user' else 'Assistant'}\x1f{t.content}\x1d"
    return f"{'User' if t.role == 'user' else 'Assistant'}: {t.content}"


def session_header(s):
    return f"### Session {s.index} ({s.date})"


def render_session(s):
    return session_header(s) + "\n" + "\n".join(turn_line(t) for t in s.turns)


def render_turn_groups(groups):
    """groups: list of (session, [turns]) in chronological order."""
    return "\n\n".join(session_header(s) + "\n" + "\n".join(turn_line(t) for t in ts)
                       for s, ts in groups)
