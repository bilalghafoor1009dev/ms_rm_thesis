"""ONE shared prompt layout for every strategy (the 'same cache protocol').

Layout:  [system: run nonce + fixed instructions] [user: <strategy context> + fixed instruction]

The run nonce at the very start of the system prompt makes every
(question, strategy, run, attempt) a separate cache namespace. Without it, run 2 would
get cache hits from run 1, and strategies could share early prefixes with each other,
which would inflate hit rates. Inside one unit, caching works normally.
"""
import hashlib

SYSTEM = ("You are a helpful personal assistant in a long-running conversation with one user. "
          "Use the conversation memory you are given to stay consistent with what the user has "
          "told you before.")

CONTINUE_INSTR = ("Write the assistant's next brief reply (at most two sentences), continuing "
                  "naturally from the end of the conversation above.")

SUMMARY_INSTR = ("Rewrite the running summary of this user's conversation history so it also covers "
                 "the new session. Keep every fact about the user (preferences, plans, events, dates, "
                 "numbers, names). When a new fact replaces an older one, keep the newest and note "
                 "that it changed. Write at most about 1,000 words. Output only the summary.")


def make_nonce(qid, strategy, run, attempt):
    return hashlib.sha1(f"{qid}|{strategy}|{run}|{attempt}".encode()).hexdigest()[:12]


def system_message(nonce):
    return {"role": "system", "content": f"[session-id {nonce}]\n{SYSTEM}"}


def continuation_messages(nonce, context):
    return [system_message(nonce),
            {"role": "user", "content": f"{context}\n\n{CONTINUE_INSTR}"}]


def question_messages(nonce, context, question_date, question):
    return [system_message(nonce),
            {"role": "user", "content": (f"{context}\n\nCurrent date: {question_date}\n"
                                         f"Question: {question}\n"
                                         "Answer concisely, based on the conversation history above.")}]


def summary_messages(nonce, summary, session_text, plural=False):
    """plural=True is used by periodic summarisation, which folds several sessions in at once."""
    label, instr = "New session", SUMMARY_INSTR
    if plural:
        label, instr = "New sessions", SUMMARY_INSTR.replace("the new session.", "the new sessions.")
    return [system_message(nonce),
            {"role": "user", "content": (f"Existing summary:\n{summary or '(empty)'}\n\n"
                                         f"{label}:\n{session_text}\n\n{instr}")}]
