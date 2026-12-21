"""Cost arithmetic, price validation and break-even thresholds."""
import math

import pytest

from cor.costs import (breakeven_accuracy_ratio, breakeven_hit_ratio, cost_with_cache, cost_without_cache,
                       normalized_cost, validate_prices)

P = {"hit": 0.0028, "miss": 0.14, "output": 0.28}


def test_cost_formulas_match_hand_computation():
    # 1M hit, 2M miss, 0.5M out
    assert cost_with_cache(1e6, 2e6, 5e5, P) == pytest.approx(0.0028 + 0.28 + 0.14)
    assert cost_without_cache(1e6, 2e6, 5e5, P) == pytest.approx(0.42 + 0.14)


def test_no_cache_is_never_cheaper_when_hit_price_le_miss_price():
    for h, m, o in [(0, 10, 1), (100, 0, 0), (123, 456, 789)]:
        assert cost_with_cache(h, m, o, P) <= cost_without_cache(h, m, o, P)


def test_cache_discount_equals_hit_tokens_times_price_gap():
    h, m, o = 777, 333, 55
    assert cost_without_cache(h, m, o, P) - cost_with_cache(h, m, o, P) == pytest.approx(h * (P["miss"] - P["hit"]) / 1e6)


@pytest.mark.parametrize("bad", [{"hit": 1, "miss": 1}, {"hit": -1, "miss": 1, "output": 1},
                                 {"hit": 1, "miss": 0, "output": 1}, {"hit": float("nan"), "miss": 1, "output": 1},
                                 {"hit": "1", "miss": 1, "output": 1}])
def test_validate_prices_rejects_bad_input(bad):
    with pytest.raises(ValueError):
        validate_prices(bad)


def test_normalized_cost_preserves_dollar_ranking():
    a, b = (2_000_000, 100_000, 5_000), (10_000, 300_000, 5_000)
    for p in [P, {"hit": 0.028, "miss": 0.28, "output": 0.42}, {"hit": 0.5, "miss": 1, "output": 4}]:
        rh, ro = p["hit"] / p["miss"], p["output"] / p["miss"]
        dollar = cost_with_cache(*a, p) < cost_with_cache(*b, p)
        norm = normalized_cost(*a, rh, ro) < normalized_cost(*b, rh, ro)
        assert dollar == norm
        assert normalized_cost(*a, rh, ro) * p["miss"] == pytest.approx(cost_with_cache(*a, p))


def test_breakeven_hit_ratio_makes_costs_equal():
    ref = {"hit": 2_400_000, "miss": 110_000, "out": 9_000}
    alt = {"hit": 13_000, "miss": 312_000, "out": 9_500}
    for ro in [1.0, 1.5, 4.0]:
        r = breakeven_hit_ratio(ref, alt, ro)
        assert 0 < r < 1
        assert normalized_cost(ref["hit"], ref["miss"], ref["out"], r, ro) == pytest.approx(
            normalized_cost(alt["hit"], alt["miss"], alt["out"], r, ro))
        # below r* ref is cheaper, above it alt is cheaper
        assert normalized_cost(ref["hit"], ref["miss"], ref["out"], r * 0.9, ro) < normalized_cost(
            alt["hit"], alt["miss"], alt["out"], r * 0.9, ro)


def test_breakeven_hit_ratio_without_crossing():
    assert breakeven_hit_ratio({"hit": 5, "miss": 1, "out": 0}, {"hit": 5, "miss": 2, "out": 0}, 1.0) is None


def test_breakeven_accuracy_ratio():
    assert breakeven_accuracy_ratio(0.02, 0.04) == pytest.approx(0.5)
    assert math.isnan(breakeven_accuracy_ratio(0.02, 0.0))


def test_write_premium_only_scales_missed_tokens():
    from cor.costs import cost_with_cache
    p = {"hit": 0.1, "miss": 2.0, "output": 10.0}
    base = cost_with_cache(1e6, 1e6, 1e6, p)
    assert cost_with_cache(1e6, 1e6, 1e6, {**p, "write": 1.25}) - base == pytest.approx(0.25 * 2.0)


def test_breakeven_with_write_premium_matches_cost_equality():
    from cor.costs import breakeven_hit_ratio, normalized_cost
    ref = {"hit": 900.0, "miss": 100.0, "out": 10.0}
    alt = {"hit": 0.0, "miss": 300.0, "out": 10.0}
    for w in (1.0, 1.25, 2.0):
        r = breakeven_hit_ratio(ref, alt, 4.0, w)
        c_ref = ref["hit"] * r + w * ref["miss"] + 4.0 * ref["out"]
        c_alt = alt["hit"] * r + w * alt["miss"] + 4.0 * alt["out"]
        assert c_ref == pytest.approx(c_alt)
    assert breakeven_hit_ratio(ref, alt, 4.0, 2.0) > breakeven_hit_ratio(ref, alt, 4.0, 1.0)
