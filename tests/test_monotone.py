"""v0.9.2: a fitted cell's resistance falls as it warms."""

import itertools

import numpy as np
import pytest

from packtherm.cells import CELLS
from packtherm.fitting.circuit import MONOTONE_RISE, _isotonic
from packtherm.profile import _resistance

FITTED = [k for k, c in CELLS.items() if c.validity and c.model_label == "circuit (fitted)"]


def test_isotonic_is_the_closest_one_way_sequence():
    y = np.log([5.0, 4.0, 6.0, 3.0])
    z = _isotonic(y, np.ones(4), -1)
    assert np.all(np.diff(z) <= 1e-12)
    assert z[0] == pytest.approx(y[0]) and z[3] == pytest.approx(y[3])
    assert z[1] == pytest.approx(z[2]) == pytest.approx((y[1] + y[2]) / 2)  # the pair that broke it, pooled
    # an untrustworthy value (weight 0.1) gives way
    assert _isotonic(np.array([1.0, 3.0, 2.0, 4.0]), np.array([1, 1, 0.1, 1]), 1)[1] < 3.0
    assert np.array_equal(_isotonic(np.array([3.0, 2.0, 1.0]), np.ones(3), -1), [3.0, 2.0, 1.0])  # already one way


@pytest.mark.parametrize("key", FITTED)
def test_fitted_cells_resistance_falls_as_they_warm(key):
    c = CELLS[key]
    lo, hi = c.validity["temperature_C"]
    r = _resistance(c)
    R = [v for T, v in zip(r["T_C"], r["R_10min_mOhm"]) if lo - 2.5 <= T <= hi + 2.5 and v is not None]
    assert len(R) >= 2
    assert all(b <= a * MONOTONE_RISE for a, b in itertools.pairwise(R)), f"{key}: {R}"  # as the fit allows
