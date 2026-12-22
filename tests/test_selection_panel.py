"""Structure tests for the Filters panel's five collapsible sections (issue #69).

The P4 refresh replaces the panel's four chrome idioms (two group boxes, an
inner QTabWidget, a runtime temperature group box) with five
``CollapsibleSection`` children of a ``SelectionSplitter``. These tests pin
the generated structure Tasks 5-8 build on: the splitter child order, the
content membership of every section, the default collapse states and the
absence of the old chrome attributes — plus the Task-6 count badges, the
Wafers header swap and the DUT exclusions badge (real ``MyWindow`` methods
run against a minimal holder, the ``test_temperature_ux.py`` pattern).

Spec: docs/superpowers/specs/2026-12-21-filters-panel-sections-design.md
"""

import os
from types import MethodType, SimpleNamespace
from unittest.mock import MagicMock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PyQt5 import QtWidgets
from PyQt5.QtGui import QStandardItem, QStandardItemModel

from deps.CollapsibleSection import BADGE_OBJECT_NAME, CollapsibleSection, SelectionSplitter
from deps.SharedSrc import tab
from deps.ui.stdfViewer_MainWindows import Ui_MainWindow

SECTIONS = (
    ("section_tests", "Tests"),
    ("section_files", "Files"),
    ("section_temps", "Temperatures"),
    ("section_sites_heads", "Sites & Heads"),
    ("section_dut", "DUT"),
)

# DUT widgets listed in the plan's Global Constraints (issue #210 result
# filter + manual exclusions keep their grid coordinates)
DUT_WIDGETS = (
    "supersedeDefault_rb",
    "supersedeLatest_rb",
    "supersedeKeepAll_rb",
    "matchWaferXY_cb",
    "resultAll_rb",
    "resultPass_rb",
    "resultFail_rb",
    "excludeAborted_cb",
    "excludedDuts_lbl",
    "excludedReset_btn",
)


@pytest.fixture(scope="module")
def qapp():
    app = QtWidgets.QApplication.instance()
    if app is None:
        app = QtWidgets.QApplication([])
    return app


@pytest.fixture()
def panel(qapp):
    window = QtWidgets.QMainWindow()
    ui = Ui_MainWindow()
    ui.setupUi(window)
    window.ui = ui  # keep the ui (and its children) alive with the window
    yield window, ui
    window.close()
    window.deleteLater()


def _has_ancestor(obj, section):
    """Whether ``section`` is an ancestor of a widget or a layout."""
    while obj is not None:
        if obj is section:
            return True
        obj = obj.parentWidget() if isinstance(obj, QtWidgets.QWidget) else obj.parent()
    return False


class TestSelectionPanelStructure:
    def test_splitter_holds_five_sections_in_order(self, panel):
        window, ui = panel
        sp = ui.Selection_splitter
        assert isinstance(sp, SelectionSplitter)
        assert sp.orientation() == 2  # Qt.Vertical
        assert sp.count() == len(SECTIONS)
        for index, (name, title) in enumerate(SECTIONS):
            section = sp.widget(index)
            assert section is getattr(ui, name)
            assert isinstance(section, CollapsibleSection)
            assert section.objectName() == name
            assert section.title() == title

    def test_tests_section_wraps_the_stacked_widget(self, panel):
        window, ui = panel
        assert ui.section_tests.content() is ui.Selection_stackedWidget
        # FT_page holds TestList + the search row; CP_page holds WaferList
        assert ui.TestList.parentWidget() is ui.FT_page
        assert ui.WaferList.parentWidget() is ui.CP_page
        # the Search:/ClearButton chrome is gone; the Task-7 live count label
        # takes its place in the search row, hidden until filtering starts
        assert ui.searchCount_lbl.isHidden()

    def test_sites_and_heads_content_membership(self, panel):
        window, ui = panel
        section = ui.section_sites_heads
        for obj in (
            ui.All,
            ui.checkAll,
            ui.cancelAll,
            ui.gridLayout_site_select,
            ui.gridLayout_head_select,
        ):
            assert _has_ancestor(obj, section), obj

    def test_dut_content_membership(self, panel):
        window, ui = panel
        section = ui.section_dut
        for name in DUT_WIDGETS:
            assert _has_ancestor(getattr(ui, name), section), name
        # the result radios keep their own exclusivity (issue #210)
        assert ui.resultModeGroup.buttons()

    def test_default_collapse_states(self, panel):
        window, ui = panel
        assert not ui.section_tests.isCollapsed()
        for name, _ in SECTIONS[1:]:
            assert getattr(ui, name).isCollapsed(), name
        # Temperatures stays hidden until >= 2 groups resolve (runtime); the
        # other sections are shown-when-parent-shown
        assert ui.section_temps.isHidden()
        for name, _ in SECTIONS:
            if name != "section_temps":
                assert not getattr(ui, name).isHidden(), name

    def test_no_chrome_left(self, panel):
        window, ui = panel
        for name in (
            "test_selection",
            "wafer_selection",
            "file_selection",
            "site_head_selection",
        ):
            assert not hasattr(ui, name), name


def _badge(section):
    """The badge pill QLabel of a ``CollapsibleSection`` header."""
    return section.findChild(QtWidgets.QLabel, BADGE_OBJECT_NAME)


class TestSectionCounts:
    """Task 6 — live count badges, the Wafers header swap and the DUT
    exclusions badge (issue #69). Real ``MyWindow`` methods run against a
    minimal holder with a ``MagicMock`` data interface."""

    @pytest.fixture()
    def holder(self, main_window_module):
        mod = main_window_module
        win = QtWidgets.QMainWindow()
        ui = Ui_MainWindow()
        ui.setupUi(win)
        holder = SimpleNamespace(
            ui=ui,
            _win=win,  # keeps the widgets (and the splitter) alive
            tr=lambda s, *a: s,
            data_interface=None,
            sim_list=QStandardItemModel(win),
            sim_list_wafer=QStandardItemModel(win),
            file_cb_dict={},
            temp_cb_dict={},
            site_cb_dict={},
            head_cb_dict={},
            # only touched by refreshFileCheckbox's single-file early return
            _connectedCbs=set(),
            CHECKBOX_PER_ROW=mod.MyWindow.CHECKBOX_PER_ROW,
            MAX_VISIBLE_FILE_ROWS=mod.MyWindow.MAX_VISIBLE_FILE_ROWS,
        )
        for name in (
            "_updateSectionCounts",
            "_syncDutSelectionWidgets",
            "_updateExcludedDutsBadge",
            "_buildExcludedDutsTooltip",
            "getSupersedeMode",
            "isLatestOnly",
            "isMatchWaferXY",
            "onSelect",
            "refreshFileCheckbox",
        ):
            setattr(holder, name, MethodType(getattr(mod.MyWindow, name), holder))
        yield holder
        win.deleteLater()

    def test_counts_reflect_populations(self, qapp, main_window_module, holder):
        mod = main_window_module
        ui = holder.ui
        # stub populations: 2 sites, 3 heads, 2 files, 1 temperature group,
        # 12 tests (only the len()s are read; the keys follow the production
        # dicts — site/head/file ids and the float temperature groups)
        holder.site_cb_dict = dict.fromkeys((0, 1))
        holder.head_cb_dict = dict.fromkeys((0, 1, 2))
        holder.file_cb_dict = dict.fromkeys((0, 1))
        holder.temp_cb_dict = dict.fromkeys((25.0,))
        for _ in range(12):
            holder.sim_list.appendRow(QStandardItem("test"))
        mod.MyWindow._updateSectionCounts(holder)
        assert ui.section_tests.title() == "Tests"
        assert _badge(ui.section_tests).text() == "12"
        assert _badge(ui.section_files).text() == "2"
        assert _badge(ui.section_temps).text() == "1"
        assert _badge(ui.section_sites_heads).text() == "5"

    def test_wafer_mode_swaps_header(self, qapp, main_window_module, holder):
        mod = main_window_module
        ui = holder.ui
        for _ in range(12):
            holder.sim_list.appendRow(QStandardItem("test"))
        for index in range(3):
            holder.sim_list_wafer.appendRow(QStandardItem(f"wafer {index}"))
        # the Wafer tab branch of onSelect — the same ui.tabControl check the
        # counts read — swaps the section header and the count source
        ui.tabControl.setCurrentIndex(tab.Wafer)
        mod.MyWindow.onSelect(holder)
        assert ui.Selection_stackedWidget.currentIndex() == 1
        assert ui.section_tests.title() == "Wafers"
        assert _badge(ui.section_tests).text() == "3"
        # back on a data tab the header swaps back to Tests / the test count
        ui.tabControl.setCurrentIndex(tab.Info)
        mod.MyWindow.onSelect(holder)
        assert ui.section_tests.title() == "Tests"
        assert _badge(ui.section_tests).text() == "12"

    def test_empty_populations_hide_badges(self, qapp, main_window_module, holder):
        mod = main_window_module
        ui = holder.ui
        # nothing loaded at all: every badge stays hidden (setCount(None)
        # path — never a "0" badge) and the call does not raise
        mod.MyWindow._updateSectionCounts(holder)
        for name in ("section_tests", "section_files", "section_temps", "section_sites_heads"):
            section = getattr(ui, name)
            assert _badge(section).isVisibleTo(section) is False, name
        # single file: refreshFileCheckbox hides the Files section entirely
        holder.data_interface = SimpleNamespace(num_files=1)
        mod.MyWindow.refreshFileCheckbox(holder)
        assert ui.section_files.isHidden()

    def test_dut_badge_shows_exclusions_and_clears(self, qapp, main_window_module, holder):
        mod = main_window_module
        ui = holder.ui
        di = MagicMock()
        di.containsWafer = True
        # dict[int, set[int]] — 2 manually excluded DUT indexes in file 0
        di.getManualDutExclusions.return_value = {0: {7, 11}}
        di.getManualDutExclusionDetails.return_value = []
        holder.data_interface = di
        mod.MyWindow._syncDutSelectionWidgets(holder)
        badge = _badge(ui.section_dut)
        assert badge.text() == "2 excl"
        assert badge.isVisibleTo(ui.section_dut)
        # clearing the exclusions hides the badge again (setBadge(None))
        di.getManualDutExclusions.return_value = {}
        mod.MyWindow._syncDutSelectionWidgets(holder)
        assert badge.isVisibleTo(ui.section_dut) is False
