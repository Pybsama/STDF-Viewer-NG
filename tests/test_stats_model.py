"""Stats-table model tests (issue #70).

Task 1 pins the extended ``calc_cpk`` (mean, sdev, CP, Cpk) that feeds the
new Cp column; later tasks pin the identity column, sorting and delegates.
"""

import os

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from deps.SharedSrc import calc_cpk


def test_calc_cpk_returns_cp():
    data = np.array([1.0, 2.0, 3.0, 4.0, 5.0])  # sdev ~1.5811, limits 0..100
    mean, sdev, cp, cpk = calc_cpk(0.0, 100.0, data)
    assert cp == pytest.approx(100.0 / (6 * np.nanstd(data)))
    assert cpk < cp  # Cpk = Cp - |mean - U| / (3 * sdev), so Cpk <= Cp always


def test_calc_cpk_cp_nan_one_sided_or_nan_limits():
    _m, _s, cp, _c = calc_cpk(0.0, np.nan, np.array([1.0, 2.0]))
    assert np.isnan(cp)
    _m, _s, cp, _c = calc_cpk(np.nan, 5.0, np.array([1.0, 2.0]))
    assert np.isnan(cp)


def test_calc_cpk_cp_inf_zero_sigma():
    _m, _s, cp, _c = calc_cpk(0.0, 10.0, np.array([5.0, 5.0, 5.0]))
    assert np.isinf(cp)
