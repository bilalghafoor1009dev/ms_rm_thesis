"""Coarser cache units (scripts/lifetime_units.py)."""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from lifetime_units import rounded  # noqa: E402


def test_hits_are_whole_units_and_never_exceed_the_matched_prefix():
    m = np.array([0, 63, 64, 1023, 1024, 2111, 2112, 105000])
    assert list(rounded(m, 1024)) == [0, 0, 0, 0, 1024, 2048, 2048, 104448]
    for u in (64, 1024, 2112):
        h = rounded(m, u)
        assert (h % u == 0).all() and (h <= m).all() and (m - h < u).all()
