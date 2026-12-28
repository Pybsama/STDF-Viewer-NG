"""Stats-table model tests (issue #70).

Task 1 pins the extended ``calc_cpk`` (mean, sdev, CP, Cpk) that feeds the
new Cp column; later tasks pin the identity column, sorting and delegates.
"""

import os

import numpy as np
import pytest
from PyQt5 import QtGui
from PyQt5.QtCore import Qt

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from deps.SharedSrc import calc_cpk
from deps.customizedQtClass import (
    IDENTITY_LINE2_ROLE,
    TestStatisticTableModel,
    parse_identity,
    prettify_segments,
)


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


# ---------------------------------------------------------------------------
# Task 2: identity parsing + synthesized Test column 0
# ---------------------------------------------------------------------------


def test_parse_identity_matches():
    assert parse_identity("1136 / Head1 / All Sites / File0") == (
        1136,
        ["Head1", "All Sites", "File0"],
    )
    assert parse_identity("1136 / Head2 / Site3 / File1 / 125°C")[1] == [
        "Head2",
        "Site3",
        "File1",
        "125°C",
    ]


def test_parse_identity_rejects_non_stats_labels():
    assert parse_identity("fid0 vs fid1") is None
    assert parse_identity("Bin 1 - functional") is None
    assert parse_identity("") is None


def test_prettify_segments():
    assert prettify_segments(["Head1", "All Sites", "File0", "125°C"]) == [
        "Head 1",
        "All Sites",
        "File 0",
        "125°C",
    ]


def _identity_model():
    m = TestStatisticTableModel()
    m.setContent([["sim3 ref", "V", "1", "2"], ["other test", "A", "3", "4"]])
    m.setColumnCount(4)
    m.setHHeader(["Test Name", "Unit", "Low Limit", "High Limit"])
    m.setVHeader(["1136 / Head1 / All Sites / File0", "1137 / Head2 / Site3 / File1"])
    return m


def test_identity_mode_adds_column_zero():
    m = _identity_model()
    assert m.has_identity
    assert m.columnCount() == 5


def test_identity_col0_display_and_tooltip():
    m = _identity_model()
    i = m.index(0, 0)
    assert m.data(i, Qt.ItemDataRole.DisplayRole) == "1136 · sim3 ref"
    assert m.data(i, IDENTITY_LINE2_ROLE) == "Head 1 · All Sites · File 0"
    assert m.data(i, Qt.ItemDataRole.ToolTipRole) == "1136 / Head1 / All Sites / File0"


def test_identity_header_and_passthrough():
    m = _identity_model()
    assert m.headerData(0, Qt.Orientation.Horizontal, Qt.ItemDataRole.DisplayRole) == "TEST"
    assert m.headerData(1, Qt.Orientation.Horizontal, Qt.ItemDataRole.DisplayRole) == "TEST NAME"
    assert m.headerData(2, Qt.Orientation.Horizontal, Qt.ItemDataRole.DisplayRole) == "UNIT"
    # data columns shifted by one: view col 1 carries Test Name (data col 0),
    # view col 2 carries Unit (data col 1)
    assert m.data(m.index(0, 1), Qt.ItemDataRole.DisplayRole) == "sim3 ref"
    assert m.data(m.index(0, 2), Qt.ItemDataRole.DisplayRole) == "V"


def test_no_identity_keeps_legacy_shape():
    m = TestStatisticTableModel()
    m.setContent([["a", "b"]])
    m.setColumnCount(2)
    m.setHHeader(["Test Name", "Unit"])
    m.setVHeader(["fid0 vs fid1"])
    assert not m.has_identity
    assert m.columnCount() == 2
    assert m.data(m.index(0, 0), Qt.ItemDataRole.DisplayRole) == "a"
    assert m.headerData(0, Qt.Orientation.Horizontal, Qt.ItemDataRole.DisplayRole) == "TEST NAME"


def test_fail_num_branch_survives_cpk_branch_retired():
    m = TestStatisticTableModel()
    m.setContent([["t", "V", "3", "1.2"]])
    m.setColumnCount(4)
    m.setHHeader(["Test Name", "Unit", "Fail Num", "Cpk"])
    m.setVHeader(["1 / Head1 / All Sites"])  # parses -> identity mode, data columns shift by 1
    m.setFailIndex(2)
    assert m.columnCount() == 5
    assert m.data(m.index(0, 3), Qt.ItemDataRole.BackgroundRole) == QtGui.QColor("#CC0000")
    assert m.data(m.index(0, 4), Qt.ItemDataRole.BackgroundRole) is None


# ---------------------------------------------------------------------------
# Task 3: numeric-aware sort + alignment roles
# ---------------------------------------------------------------------------


def _sort_model():
    m = _identity_model()
    m.setNumericColumns({2, 3})  # Low Limit, High Limit (data-col indexes)
    return m


def test_sort_identity_by_num_then_name():
    m = TestStatisticTableModel()
    m.setContent([["b test", "V"], ["a test", "V"]])
    m.setColumnCount(2)
    m.setHHeader(["Test Name", "Unit"])
    m.setVHeader(["200 / Head1 / All Sites", "100 / Head1 / All Sites"])
    m.sort(0, Qt.SortOrder.AscendingOrder)
    assert [r[0] for r in m.content] == ["a test", "b test"]  # rows reordered...
    # ...WITH their identity cells
    assert m.data(m.index(0, 0), Qt.ItemDataRole.DisplayRole) == "100 · a test"


def test_sort_numeric_na_last_both_directions():
    m = TestStatisticTableModel()
    m.setContent([["t1", "1.5"], ["t2", "N/A"], ["t3", "0.5"], ["t4", "∞"]])
    m.setColumnCount(2)
    m.setHHeader(["Test Name", "Cpk"])
    m.setVHeader(
        [
            "1 / Head1 / All Sites",
            "2 / Head1 / All Sites",
            "3 / Head1 / All Sites",
            "4 / Head1 / All Sites",
        ]
    )
    m.setNumericColumns({1})
    m.sort(2, Qt.SortOrder.AscendingOrder)  # Cpk sits at VIEW col 2 (identity shifts by 1)
    assert [r[1] for r in m.content] == ["0.5", "1.5", "N/A", "∞"]
    m.sort(2, Qt.SortOrder.DescendingOrder)
    assert [r[1] for r in m.content] == ["1.5", "0.5", "N/A", "∞"]


def test_sort_text_case_insensitive():
    m = TestStatisticTableModel()
    m.setContent([["Beta", "V"], ["alpha", "V"]])
    m.setColumnCount(2)
    m.setHHeader(["Test Name", "Unit"])
    m.setVHeader(["1 / Head1 / All Sites", "2 / Head1 / All Sites"])
    m.sort(1, Qt.SortOrder.AscendingOrder)  # view col 1 = data col 0 (Test Name)
    assert [r[0] for r in m.content] == ["alpha", "Beta"]


def test_alignment_role_numeric_vs_text():
    m = _sort_model()
    right = int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    left = int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    assert m.data(m.index(0, 3), Qt.ItemDataRole.TextAlignmentRole) == right
    assert m.data(m.index(0, 1), Qt.ItemDataRole.TextAlignmentRole) == left
    assert m.headerData(3, Qt.Orientation.Horizontal, Qt.ItemDataRole.TextAlignmentRole) == right
