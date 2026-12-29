"""Native chat layout (reviewer request): the same memory text, sent the way chat APIs are used.

Main design ("single"): system message + ONE user message holding the whole context, closed by a
fixed instruction. No request is then a full prefix of the next one, because the instruction moves.

Native layout ("chat"): every remembered turn is its own user or assistant message, the fixed
instruction sits in the system message, and a continuation call is made at the last user turn of
the session, i.e. the call that produces the session's final assistant reply. For full history a
request is then an exact prefix of the next one. Text that is not a turn (session headers, a
summary, retrieved excerpts) is put at the start of the next message. Summary calls are not chat
calls and keep their single-message layout.

Strategies are not changed: data.turn_line marks the turns (MARK_TURNS) with control characters
that never occur in the dataset, and the markers are removed here before anything is tokenized.
"""
import re

from .prompts import CONTINUE_INSTR

START, MID, END = "\x1e", "\x1f", "\x1d"
_TURN = re.compile(f"{START}(User|Assistant){MID}(.*?){END}", re.S)
_CURRENT = "\n\nCurrent session:\n"


def plain_text(text):
    """Marked text -> exactly the text of the single-message layout."""
    return _TURN.sub(lambda m: f"{m.group(1)}: {m.group(2)}", text)


def plain(messages):
    return [{**m, "content": plain_text(m["content"])} for m in messages]


def split_turns(text):
    """Marked text -> (messages, trailing text). Text between turns opens the next message."""
    out, pos, lead = [], 0, ""
    for m in _TURN.finditer(text):
        lead = text[pos: m.start()].strip("\n")
        body = f"{lead}\n{m.group(2)}" if lead else m.group(2)
        out.append({"role": m.group(1).lower(), "content": body})
        pos = m.end()
    return out, text[pos:].strip("\n")


def to_chat(messages, kind):
    if kind == "summary":
        return plain(messages)
    system, user = messages[0], messages[-1]["content"]
    system = {"role": "system", "content": f"{system['content']}\n{CONTINUE_INSTR}"}
    if user.startswith("Relevant past excerpts:"):       # excerpts are quoted text, not chat turns
        k = user.find(_CURRENT)
        while k > 0 and START in user[k:] and user[:k].count(START) != user[:k].count(END):
            k = user.find(_CURRENT, k + 1)               # the phrase occurred inside a turn
        user = plain_text(user) if k < 0 else plain_text(user[:k]) + user[k:]
    if kind == "continuation":
        tail = f"\n\n{CONTINUE_INSTR}"
        if not user.endswith(tail):
            raise ValueError("unexpected continuation prompt")
        user = user[: -len(tail)]
    msgs, rest = split_turns(user)
    if kind == "continuation":
        if len(msgs) > 1 and msgs[-1]["role"] == "assistant":
            msgs.pop()                                   # the reply this call would generate
        if rest:
            raise ValueError("text after the last turn")
    else:                                                # answer call: date and question come last
        msgs.append({"role": "user", "content": rest})
    return [system] + msgs
