"""Pure cost arithmetic (no I/O). Prices are US$ per 1M tokens: {"hit", "miss", "output"}.

The formulas are the same as in scripts/analyze.py (which is left unchanged):
    with cache     = (hit * p_hit + miss * p_miss + out * p_out) / 1e6
    without cache  = ((hit + miss) * p_miss + out * p_out) / 1e6     (counterfactual)

Because every price can be divided by p_miss without changing which strategy is cheaper,
rankings depend only on two ratios:  r_hit = p_hit / p_miss  and  r_out = p_out / p_miss.
"""
from __future__ import annotations

import math


def validate_prices(p):
    for k in ("hit", "miss", "output"):
        if k not in p:
            raise ValueError(f"price {k!r} missing")
        if not (isinstance(p[k], (int, float)) and math.isfinite(p[k]) and p[k] >= 0):
            raise ValueError(f"price {k!r} must be a finite number >= 0, got {p[k]!r}")
    if p["miss"] == 0:
        raise ValueError("miss price must be > 0")
    return p


def cost_with_cache(hit, miss, out, p):
    """p may carry "write": a multiplier on the miss price for tokens written to the cache
    (1.25 = Anthropic 5-minute cache). Every missed prompt token is assumed to be written,
    which is what happens when the cache breakpoint is placed at the end of each prompt."""
    return (hit * p["hit"] + miss * p["miss"] * p.get("write", 1.0) + out * p["output"]) / 1e6


def cost_without_cache(hit, miss, out, p):
    return ((hit + miss) * p["miss"] + out * p["output"]) / 1e6


def normalized_cost(hit, miss, out, r_hit, r_out):
    """Cost in units of 'one million miss tokens' given price ratios."""
    return (hit * r_hit + miss + out * r_out) / 1e6


def breakeven_hit_ratio(ref, alt, r_out, write=1.0):
    """r_hit* at which ref and alt cost the same per question (ref, alt: dicts hit/miss/out).

    ref is cheaper iff r_hit < r* when ref has more hit tokens than alt (the usual case for
    full_history). write = cache-write multiplier on missed tokens (1 = none, as at DeepSeek).
    Returns None when the lines never cross (equal hit tokens), and the raw
    value otherwise (may be outside [0, 1]: then one strategy wins at every valid ratio)."""
    dh = ref["hit"] - alt["hit"]
    if dh == 0:
        return None
    return (write * (alt["miss"] - ref["miss"]) + (alt["out"] - ref["out"]) * r_out) / dh


def breakeven_accuracy_ratio(cost_ref, cost_alt):
    """Minimum acc_ref / acc_alt for ref to have the LOWER cost per correct answer.

    cost_per_correct = cost / accuracy, so ref wins iff acc_ref/acc_alt > cost_ref/cost_alt.
    This is a THRESHOLD derived from simulated costs, not an accuracy measurement."""
    if cost_alt <= 0:
        return math.nan
    return cost_ref / cost_alt
