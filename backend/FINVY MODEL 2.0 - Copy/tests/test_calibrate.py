import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from calibrate import apply_offset, cqr_offset, final_split  # noqa: E402


def test_cqr_hits_target_coverage_on_overwide_bands():
    rng = np.random.default_rng(0)
    y = rng.normal(size=20_000)
    lo, hi = np.full_like(y, -2.0), np.full_like(y, 2.0)      # ~95% coverage
    off = cqr_offset(lo, hi, y, 0.80)
    assert off < 0
    cov = np.mean((y >= lo - off) & (y <= hi + off))
    assert abs(cov - 0.80) < 0.01


def test_apply_offset_never_crosses_quartiles():
    q = np.array([[-2.0, -0.5, 0.0, 0.5, 2.0]])
    lo, hi = apply_offset(q, -5.0)
    assert lo[0] == -0.5 and hi[0] == 0.5


def test_final_split_keeps_calibration_before_test_per_ticker():
    tids = np.repeat(np.arange(3), 200)
    cal, test = final_split(tids, embargo=20)
    for t in range(3):
        c = cal[tids[cal] == t]
        s = test[tids[test] == t]
        assert c.max() + 20 < s.min()
