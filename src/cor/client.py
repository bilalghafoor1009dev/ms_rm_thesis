"""Two interchangeable clients with the same .chat() interface:
  DeepSeekClient  - real API, logs provider-reported cache hit/miss tokens
  SimClient       - FREE, no network: simulates prefix caching so the whole pipeline
                    (and your Table 2 projection) can be checked before paying anything."""
import os
import threading
import time
from dataclasses import dataclass


@dataclass
class LLMResult:
    text: str
    hit: int
    miss: int
    out: int
    latency: float
    model: str


class DeepSeekClient:
    def __init__(self, cfg):
        from openai import OpenAI
        self.cfg = cfg
        env = cfg.get("api_key_env", "DEEPSEEK_API_KEY")   # any OpenAI-compatible provider
        key = os.environ.get(env)
        if not key:
            raise RuntimeError(f"{env} is not set (put it in .env)")
        self.client = OpenAI(api_key=key, base_url=cfg["base_url"], timeout=180, max_retries=0)
        self._gap = float(cfg.get("min_seconds_between_calls", 0) or 0)   # for rate-limited free tiers
        self._gap_lock = threading.Lock()
        self._next_ok = 0.0

    def _throttle(self):
        if self._gap <= 0:
            return
        with self._gap_lock:
            wait = self._next_ok - time.time()
            self._next_ok = max(time.time(), self._next_ok) + self._gap
        if wait > 0:
            time.sleep(wait)

    def chat(self, messages, max_tokens, unit_key, kind):
        from openai import APIConnectionError, APITimeoutError, InternalServerError, RateLimitError
        from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

        @retry(retry=retry_if_exception_type((APIConnectionError, APITimeoutError,
                                              InternalServerError, RateLimitError)),
               wait=wait_exponential(min=2, max=float(self.cfg.get("retry_max_wait", 60))),
               stop=stop_after_attempt(int(self.cfg.get("retry_attempts", 6))), reraise=True)
        def _call():
            self._throttle()
            t0 = time.time()
            r = self.client.chat.completions.create(
                model=self.cfg["model"], messages=messages,
                temperature=self.cfg.get("temperature", 0), max_tokens=max_tokens,
                extra_body=self.cfg.get("extra_body") or None)   # provider options, e.g. thinking off
            return r, time.time() - t0

        r, latency = _call()
        u = r.usage
        hit = getattr(u, "prompt_cache_hit_tokens", None)
        if hit is None:  # fallback for OpenAI-style usage objects
            details = getattr(u, "prompt_tokens_details", None)
            hit = getattr(details, "cached_tokens", 0) or 0
        miss = getattr(u, "prompt_cache_miss_tokens", None)
        if miss is None:
            miss = u.prompt_tokens - hit
        return LLMResult(r.choices[0].message.content or "", int(hit), int(miss),
                         int(u.completion_tokens), latency, r.model)


class SimClient:
    """Prefix-cache simulator: hit tokens = longest common prefix with an earlier prompt
    of the same unit, rounded down to whole cache blocks. Everything else is a miss."""

    def __init__(self, cfg, tc):
        self.cfg, self.tc = cfg, tc
        self.sim = cfg["sim"]
        self.cache = {}

    @staticmethod
    def _serialize(messages):
        return "".join(f"<|{m['role']}|>{m['content']}" for m in messages)

    @staticmethod
    def _lcp(a, b):
        lo, hi = 0, min(len(a), len(b))
        while lo < hi:                       # binary search on slice equality (fast, C-level)
            mid = (lo + hi + 1) // 2
            if a[:mid] == b[:mid]:
                lo = mid
            else:
                hi = mid - 1
        return lo

    def chat(self, messages, max_tokens, unit_key, kind):
        prompt = self._serialize(messages)
        total = self.tc.count(prompt)
        prev = self.cache.setdefault(unit_key, [])
        best = max((self._lcp(prompt, p) for p in prev[-4:]), default=0)
        block = self.sim["cache_block_tokens"]
        hit = min(total, (self.tc.count(prompt[:best]) // block) * block) if best else 0
        prev.append(prompt)
        del prev[:-4]           # only the last 4 prompts are ever compared; bound memory
        out = min(max_tokens, self.sim["output_tokens"][kind])
        if kind == "summary":   # fake summary of realistic length: tail of old summary + session
            text = self.tc.truncate(messages[-1]["content"][-out * 8:], out)
        elif kind == "answer":
            text = "SIMULATED ANSWER"
        else:
            text = "OK."
        time.sleep(self.sim.get("latency_s", 0))
        return LLMResult(text, hit, total - hit, out, self.sim.get("latency_s", 0), "simulator")

    def drop(self, unit_key):
        self.cache.pop(unit_key, None)
