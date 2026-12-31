"""Offscreen tests for the per-tab stats-table wiring (issue #70, Task 7).

Drives ``StatsPanelMixin.updateStatTableContent`` through a duck-typed
host — real ``dataTable``/``tabControl``/controller, stubbed
``data_interface`` — asserting what each tab installs on the shared view:
identity + chip delegates, sorting enablement, vertical-header visibility,
title/badge and the button enablement matrix (Review Focus 1: the FTR
selection's inserted Pattern Name column must shift every name-derived
index and still chip Cp/Cpk at their NAME positions).
"""

import os

import pytest
from PyQt5 import QtWidgets
from PyQt5.QtCore import Qt

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from deps.customizedQtClass import (
    BinWaferTableModel,
    StatsCpkDelegate,
    StatsIdentityDelegate,
    TestStatisticTableModel,
)
from deps.panel.stats_panel import StatsPanelMixin
from deps.panel.stats_toolbar import StatsToolbarController
from deps.SharedSrc import tab

HHEADER_PTR = [
    "Test Name", "Unit", "Low Limit", "High Limit", "Fail Num", "Cp", "Cpk",
    "Average", "Median", "St. Dev.", "Min", "Max",
]


def _ptr_rows():
    return [
        ["sim3 ref", "V", "3.160", "3.600", "0", "4.29", "4.14", "3.320", "3.320", "0.0128", "3.295", "3.348"],
        ["other test", "A", "0.000", "0.050", "3", "2.69", "0.87", "0.0241", "0.0239", "0.0031", "0.018", "0.031"],
        ["third test", "V", "1.140", "1.260", "0", "1.27", "1.21", "1.198", "1.197", "0.0084", "1.172", "1.221"],
    ]


def _ptr_dict():
    return {
        "HHeader": list(HHEADER_PTR),
        "Rows": _ptr_rows(),
        "VHeader": [
            "1136 / Head1 / All Sites / File0",
            "1137 / Head2 / Site3 / File1",
            "1138 / Head1 / All Sites / File0",
        ],
    }


def _ftr_dict():
    hh = ["Test Name", "Pattern Name"] + list(HHEADER_PTR[1:])
    rows = [r[:1] + ["VEC_A"] + r[1:] for r in _ptr_rows()]
    return {"HHeader": hh, "Rows": rows, "VHeader": _ptr_dict()["VHeader"]}


class FakeDataInterface:
    def hasTemperatureSplit(self):
        return False

    def getTestStatistics(self, *args, **kwargs):
        return self.stats_dict

    def getBinStatistics(self, *args, **kwargs):
        return {
            "Rows": [
                [
                    ("Yield: 92.2%", 1, False),
                    ("Total: 1456", 1, False),
                    ("Bin1: 92.2%", 1, False),
                ]
            ],
            "HHeader": ["Yield", "Total", "Bin1"],
            "HHeaderTips": ["", "", ""],
            "maxLen": 3,
            "VHeader": ["Hardware Bin / Head1 / All Sites"],
        }

    def getWaferStatistics(self, *args, **kwargs):
        return {
            "Rows": [
                [
                    ("Yield: 92.2%", -1, False),
                    ("Total: 1456", -1, False),
                    ("WAFER_ID: W01", -1, False),
                    ("Bin1: 92.2%", 1, False),
                ]
            ],
            "HHeader": ["Yield", "Total", "WAFER_ID", "Bin1"],
            "HHeaderTips": ["", "", "", ""],
            "maxLen": 4,
            "VHeader": ["#1 / All Sites"],
        }


class FakeHost(StatsPanelMixin):
    """The mixin's contract without the app: real table/tabs/controller."""

    def __init__(self, qapp, stats_dict=None):
        self.ui = QtWidgets.QMainWindow()
        central = QtWidgets.QWidget(self.ui)
        self.ui.setCentralWidget(central)
        layout = QtWidgets.QVBoxLayout(central)
        self.ui.tabControl = QtWidgets.QTabWidget()
        for _ in range(7):
            self.ui.tabControl.addTab(QtWidgets.QWidget(), "")
        self.ui.dataTable = QtWidgets.QTableView()
        layout.addWidget(self.ui.tabControl)
        layout.addWidget(self.ui.dataTable)

        self.data_interface = FakeDataInterface()
        self.data_interface.stats_dict = stats_dict or _ptr_dict()
        self.tmodel = TestStatisticTableModel()
        self.bwmodel = BinWaferTableModel()
        self.ui.dataTable.setModel(self.tmodel)
        self.ui.dataTable.setItemDelegate(
            QtWidgets.QStyledItemDelegate(self.ui.dataTable)
        )
        self._stats_sort = None
        self.stats_toolbar_ctl = StatsToolbarController(self.ui.dataTable)

    # selection helpers — fixed values, the mixin never mutates them here
    def tr(self, text):
        return text

    def getSelectedTests(self):
        return [(100, 0, "VDD")]

    def getCheckedFiles(self):
        return [0]

    def getCheckedHeads(self):
        return [1]

    def getCheckedSites(self):
        return [-1]

    def getCheckedTemperatures(self):
        return []

    def isKeepAllRuns(self):
        return False

    def _activeDutExclusion(self, files):
        return None

    def _activeResultExclusion(self, files):
        return False

    def _activeManualExclusion(self, files):
        return False


@pytest.fixture(scope="module")
def qapp():
    app = QtWidgets.QApplication.instance()
    if app is None:
        app = QtWidgets.QApplication([])
    return app


@pytest.fixture()
def host(qapp):
    return FakeHost(qapp)


def test_stats_branch_installs_everything(host):
    host.ui.tabControl.setCurrentIndex(int(tab.Info))
    host.updateStatTableContent()
    table = host.ui.dataTable
    assert host.tmodel.has_identity
    assert host.tmodel.columnCount() == len(HHEADER_PTR) + 1
    assert table.isColumnHidden(1)  # Test Name hidden by default
    assert isinstance(table.itemDelegateForColumn(0), StatsIdentityDelegate)
    # Cp at data col 5 -> view col 6; Cpk at data col 6 -> view col 7
    assert isinstance(table.itemDelegateForColumn(6), StatsCpkDelegate)
    assert isinstance(table.itemDelegateForColumn(7), StatsCpkDelegate)
    assert table.isSortingEnabled()
    assert not table.verticalHeader().isVisible()
    assert host.stats_toolbar_ctl.badge_label.text() == "3"
    from PyQt5.QtWidgets import QHeaderView
    # user ruling round 3: every column Interactive; the controller gives
    # the identity column the leftover width on resize
    assert host.ui.dataTable.horizontalHeader().sectionResizeMode(0) == QHeaderView.ResizeMode.Interactive
    assert host.ui.dataTable.horizontalHeader().stretchLastSection() is False
    assert host.stats_toolbar_ctl.row_height() in (34, 28)
    assert table.verticalHeader().defaultSectionSize() == host.stats_toolbar_ctl.row_height()


def test_bin_branch_clears_stats_treatment(host):
    host.ui.tabControl.setCurrentIndex(int(tab.Info))
    host.updateStatTableContent()
    assert not host.stats_toolbar_ctl.rail.isHidden()
    host.ui.tabControl.setCurrentIndex(int(tab.Bin))
    host.updateStatTableContent()
    table = host.ui.dataTable
    # round 2 (v2 ruling): the bin table renders in the stats language
    assert not host.stats_toolbar_ctl.rail.isHidden()
    assert not table.isSortingEnabled()
    assert table.verticalHeader().isHidden()  # identity column replaces it
    assert not table.horizontalHeader().isHidden()  # real header line
    assert table.showGrid() is False
    assert table.verticalHeader().defaultSectionSize() == host.stats_toolbar_ctl.row_height()
    assert isinstance(table.itemDelegateForColumn(0), StatsIdentityDelegate)
    for col in range(1, table.model().columnCount() + 1):
        assert not isinstance(table.itemDelegateForColumn(col), StatsCpkDelegate)
    assert host.stats_toolbar_ctl.columns_btn.isEnabled()
    assert host.stats_toolbar_ctl.density_btn.isEnabled()


def test_correlate_joins_the_unified_treatment(host):
    host.ui.tabControl.setCurrentIndex(int(tab.Correlate))
    host.updateStatTableContent()
    table = host.ui.dataTable
    assert not host.stats_toolbar_ctl.rail.isHidden()
    assert not table.isSortingEnabled()
    assert table.verticalHeader().isHidden()  # identity column replaces it
    assert not table.horizontalHeader().isHidden()
    assert table.showGrid() is False
    assert table.verticalHeader().defaultSectionSize() == host.stats_toolbar_ctl.row_height()
    assert isinstance(table.itemDelegateForColumn(0), StatsIdentityDelegate)
    assert host.stats_toolbar_ctl.columns_btn.isEnabled()
    assert host.stats_toolbar_ctl.density_btn.isEnabled()


def test_sort_captured_and_reapplied(host):
    host.ui.tabControl.setCurrentIndex(int(tab.Info))
    host.updateStatTableContent()
    # the user sorts identity descending — the header emits on a real click
    header = host.ui.dataTable.horizontalHeader()
    header.setSortIndicator(0, Qt.SortOrder.DescendingOrder)
    assert host._stats_sort == (0, Qt.SortOrder.DescendingOrder)
    # switch away and back — the sort re-applies to the refilled model:
    # without it the refill order (1136 first) would win; with it 1138 leads
    host.ui.tabControl.setCurrentIndex(int(tab.Bin))
    host.updateStatTableContent()
    host.ui.tabControl.setCurrentIndex(int(tab.Info))
    host.updateStatTableContent()
    first_identity = host.tmodel.data(host.tmodel.index(0, 0), int(Qt.ItemDataRole.DisplayRole))
    assert first_identity.startswith("1138")


def test_ftr_selection_chips_at_name_positions(host):
    host.data_interface.stats_dict = _ftr_dict()
    host.ui.tabControl.setCurrentIndex(int(tab.Info))
    host.updateStatTableContent()
    table = host.ui.dataTable
    # Pattern Name inserted at data col 1: Cp -> view 7, Cpk -> view 8
    assert isinstance(table.itemDelegateForColumn(7), StatsCpkDelegate)
    assert isinstance(table.itemDelegateForColumn(8), StatsCpkDelegate)
    assert not isinstance(table.itemDelegateForColumn(6), StatsCpkDelegate)
    assert host.tmodel.columnCount() == 14


def test_grid_flip_follows_tab_family(host):
    """I-3: stats tabs hide the grid (delegates draw hairlines); bwmodel
    tabs restore the default grid."""
    from deps.customizedQtClass import StatsRowDelegate

    host.ui.dataTable.setItemDelegate(StatsRowDelegate(host.ui.dataTable))
    host.ui.tabControl.setCurrentIndex(int(tab.Info))
    host.updateStatTableContent()
    assert not host.ui.dataTable.showGrid()
    # round 2: the grid stays off everywhere — hairlines are delegate-
    # painted on both model families now
    host.ui.tabControl.setCurrentIndex(int(tab.Bin))
    host.updateStatTableContent()
    assert not host.ui.dataTable.showGrid()


def test_columns_interactive_after_autosize(host):
    """User report: columns were locked — ResizeToContents ran on every
    refresh. Now one auto-size per column-set change, then Interactive so
    user drags survive."""
    from PyQt5.QtWidgets import QHeaderView

    host.ui.tabControl.setCurrentIndex(int(tab.Info))
    host.updateStatTableContent()
    assert host.ui.dataTable.horizontalHeader().sectionResizeMode(1) == QHeaderView.ResizeMode.Interactive
    host.ui.tabControl.setCurrentIndex(int(tab.Bin))
    host.updateStatTableContent()
    assert host.ui.dataTable.horizontalHeader().sectionResizeMode(1) == QHeaderView.ResizeMode.Interactive
