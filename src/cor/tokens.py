"""Token counting. Uses the DeepSeek tokenizer if it can be loaded, else a ~4 chars/token estimate."""
import os
import threading
import warnings

# We only need the tokenizer, not PyTorch. Hide transformers' info notices
# ("PyTorch was not found", "tokenizer_class ...") so they don't clutter the output.
# Real errors are still shown. Set TRANSFORMERS_VERBOSITY=info to see the notices again.
os.environ.setdefault("TRANSFORMERS_VERBOSITY", "error")


class TokenCounter:
    def __init__(self, name=None):
        self._tok = None
        self._lock = threading.Lock()   # HF fast tokenizers are not safe to share across threads
        self._cache = {}
        self.exact = False
        if name:
            try:
                from transformers import AutoTokenizer
                self._tok = AutoTokenizer.from_pretrained(name)
                self.exact = True
            except Exception as e:  # noqa: BLE001
                warnings.warn(
                    f"Could not load tokenizer {name!r} ({type(e).__name__}). Using ~4 chars/token "
                    "estimate. OK for simulation, NOT OK for the real experiment.")

    def _encode(self, text):
        with self._lock:
            return self._tok.encode(text, add_special_tokens=False)

    def count(self, text):
        if not text:
            return 0
        if self._tok is None:
            return max(1, len(text) // 4)
        if len(text) <= 20000:  # cache short strings (turns, sessions)
            n = self._cache.get(text)
            if n is None:
                n = len(self._encode(text))
                self._cache[text] = n
            return n
        return len(self._encode(text))

    def truncate(self, text, max_tokens):
        if self.count(text) <= max_tokens:
            return text
        if self._tok is None:
            return text[: max_tokens * 4]
        ids = self._encode(text)[:max_tokens]
        with self._lock:
            return self._tok.decode(ids)
