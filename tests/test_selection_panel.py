"""Structure tests for the Filters panel's five collapsible sections (issue #69).

The P4 refresh replaces the panel's four chrome idioms (two group boxes, an
inner QTabWidget, a runtime temperature group box) with five
``CollapsibleSection`` children of a ``SelectionSplitter``. These tests pin
the generated structure Tasks 5-8 build on: the splitter child order, the
content membership of every section, the default collapse states and the
absence of the old chrome attributes — plus the Task-6 count badges, the
Wafers header swap and the DUT exclusions badge, and the Task-7 search row
(live n-of-m count, inline clear, Ctrl+F focus) — real ``MyWindow`` methods
run against a minimal holder, the ``test_temperature_ux.py`` pattern.

Spec: docs/superpowers/specs/2026-12-21-filters-panel-sections-design.md
"""

import os
from functools import partial
from types import MethodType, SimpleNamespace
from unittest.mock import MagicMock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PyQt5 import QtCore, QtTest, QtWidgets
from PyQt5.QtGui import QKeySequence, QStandardItem, QStandardItemModel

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


@pytest.fixture()
def holder(qapp, main_window_module):
    """A minimal ``MyWindow`` stand-in: the real UI tree on a bare
    ``QMainWindow`` plus the attributes the bound methods read (the
    ``test_temperature_ux.py`` pattern). Task 6's counts tests and Task 7's
    search-row tests share it."""
    mod = main_window_module
    win = QtWidgets.QMainWindow()
    ui = Ui_MainWindow()
    ui.setupUi(win)
    # a real dock for the Ctrl+F tests: production wraps the
    # Selection_splitter (install_workspace); the holder only needs the
    # show/hide behaviour the focus slot drives
    dock = QtWidgets.QDockWidget("Filters", win)
    win.addDockWidget(QtCore.Qt.DockWidgetArea.LeftDockWidgetArea, dock)
    proxy = QtCore.QSortFilterProxyModel(win)
    holder = SimpleNamespace(
        ui=ui,
        _win=win,  # keeps the widgets (and the splitter) alive
        tr=lambda s, *a: s,
        data_interface=None,
        workspace=SimpleNamespace(selection_dock=dock),
        sim_list=QStandardItemModel(win),
        sim_list_wafer=QStandardItemModel(win),
        proxyModel_list=proxy,
        # the reload path (refreshTestList) rebuilds the list from this and
        # mirrors it into the correlation "B" picker (issue #54)
        completeTestList=[],
        correlationTestBCombo=QtWidgets.QComboBox(win),
        file_cb_dict={},
        temp_cb_dict={},
        site_cb_dict={},
        head_cb_dict={},
        # only touched by refreshFileCheckbox's single-file early return
        _connectedCbs=set(),
        CHECKBOX_PER_ROW=mod.MyWindow.CHECKBOX_PER_ROW,
        MAX_VISIBLE_FILE_ROWS=mod.MyWindow.MAX_VISIBLE_FILE_ROWS,
    )
    proxy.setSourceModel(holder.sim_list)
    proxy.setFilterCaseSensitivity(QtCore.Qt.CaseSensitivity.CaseInsensitive)
    ui.TestList.setModel(proxy)
    for name in (
        "_updateSectionCounts",
        "_updateSearchCount",
        "_focusTestSearch",
        "_retranslateFiltersPanel",
        "_syncDutSelectionWidgets",
        "_updateExcludedDutsBadge",
        "_buildExcludedDutsTooltip",
        "getSupersedeMode",
        "isLatestOnly",
        "isMatchWaferXY",
        "onSelect",
        "refreshFileCheckbox",
        # the reload path (file load / live Part-ID regex change) and the
        # helpers refreshTestList calls
        "refreshTestList",
        "updateModelContent",
        "_sortedTestList",
        "refreshCorrelationCombo",
    ):
        setattr(holder, name, MethodType(getattr(mod.MyWindow, name), holder))
    # mirror the search-row wiring MyWindow.__init__ builds — a holder never
    # runs real __init__, so setText drives the filter and the count exactly
    # like production only if the fixture repeats those two connects. (The
    # count slot needs functools.partial: PyQt5 refuses a MethodType bound
    # over a SimpleNamespace as a slot.)
    ui.SearchBox.textChanged.connect(holder.proxyModel_list.setFilterWildcard)
    ui.SearchBox.textChanged.connect(partial(mod.MyWindow._updateSearchCount, holder))
    yield holder
    win.close()
    win.deleteLater()


def _install_focus_action(holder, mod):
    """Exercise the Ctrl+F action the real ``__init__`` builds. The house
    holder never runs ``__init__``, so construct the window-level action
    against the holder's window exactly as ``MyWindow.__init__`` does. (The
    slot needs functools.partial: PyQt5 refuses a MethodType bound over a
    SimpleNamespace as a slot.)"""
    holder._searchFocusAction = QtWidgets.QAction(holder._win)
    holder._searchFocusAction.setShortcut(QKeySequence(mod.SEARCH_FOCUS_SHORTCUT))
    holder._searchFocusAction.triggered.connect(partial(mod.MyWindow._focusTestSearch, holder))
    holder._win.addAction(holder._searchFocusAction)


def _install_search_actions(holder):
    """Exercise the inline search actions the real ``__init__`` adds: a
    leading magnifier (standard contents-view icon) and a trailing clear
    (standard title-bar close icon) wired to ``SearchBox.clear``."""
    style = holder._win.style()
    holder.ui.SearchBox.addAction(
        style.standardIcon(QtWidgets.QStyle.StandardPixmap.SP_FileDialogContentsView),
        QtWidgets.QLineEdit.LeadingPosition,
    )
    holder._clearAction = holder.ui.SearchBox.addAction(
        style.standardIcon(QtWidgets.QStyle.StandardPixmap.SP_TitleBarCloseButton),
        QtWidgets.QLineEdit.TrailingPosition,
    )
    holder._clearAction.triggered.connect(holder.ui.SearchBox.clear)


class TestSectionCounts:
    """Task 6 — live count badges, the Wafers header swap and the DUT
    exclusions badge (issue #69). Real ``MyWindow`` methods run against a
    minimal holder with a ``MagicMock`` data interface."""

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


class TestSearchRow:
    """Task 7 — inline search: the live n-of-m count, the inline clear and
    the Ctrl+F focus action (issue #69; plan Review Focus items 3 and 4).
    Real ``MyWindow`` methods run against the shared minimal holder."""

    def test_search_count_shows_n_of_m(self, holder):
        ui = holder.ui
        for row in ("test 1", "test 11", "test 2", "test 3", "test 4"):
            holder.sim_list.appendRow(QStandardItem(row))
        # empty field: the badge stays hidden (never a bare count)
        ui.SearchBox.setText("")
        assert ui.searchCount_lbl.isHidden()
        # filtering to a partial match shows "n of m" — and a zero-match
        # search keeps the badge visible with "0 of 5" (Review Focus
        # item 3: the badge must never hide on an empty result, the user
        # has to see why the list went blank)
        ui.SearchBox.setText("1")
        assert ui.searchCount_lbl.text() == "2 of 5"
        assert ui.searchCount_lbl.isVisibleTo(ui.FT_page)
        ui.SearchBox.setText("zzz")
        assert ui.searchCount_lbl.text() == "0 of 5"
        assert ui.searchCount_lbl.isVisibleTo(ui.FT_page)
        # while filtering, the section badge still shows the TOTAL
        # population (Task 6 ruling: only the search row shows "n of m")
        holder._updateSectionCounts()
        assert _badge(ui.section_tests).text() == "5"
        # clearing the text restores the full list and hides the badge
        ui.SearchBox.setText("")
        assert ui.searchCount_lbl.isHidden()
        assert holder.proxyModel_list.rowCount() == 5

    def test_inline_clear_action_clears_field(self, holder):
        ui = holder.ui
        _install_search_actions(holder)
        holder.sim_list.appendRow(QStandardItem("test 1"))
        ui.SearchBox.setText("1")
        assert ui.searchCount_lbl.isVisibleTo(ui.FT_page)
        # the trailing inline clear is the second action (the magnifier
        # leads); trigger it the way a click on the × icon would
        actions = ui.SearchBox.actions()
        assert len(actions) == 2
        actions[-1].trigger()
        assert ui.SearchBox.text() == ""
        assert ui.searchCount_lbl.isHidden()

    def test_ctrl_f_expands_collapsed_tests_and_focuses(self, qapp, main_window_module, holder):
        mod = main_window_module
        ui = holder.ui
        _install_focus_action(holder, mod)
        ui.section_tests.setCollapsed(True)
        holder._win.show()
        qapp.processEvents()
        QtTest.QTest.keyClick(holder._win, QtCore.Qt.Key_F, QtCore.Qt.ControlModifier)
        qapp.processEvents()
        assert not ui.section_tests.isCollapsed()
        assert ui.SearchBox.hasFocus()

    def test_ctrl_f_while_dock_hidden_re_shows_dock(self, qapp, main_window_module, holder):
        mod = main_window_module
        ui = holder.ui
        _install_focus_action(holder, mod)
        holder._win.show()
        qapp.processEvents()
        ui.section_tests.setCollapsed(True)
        # Review Focus item 4: Ctrl+F while the Filters dock is hidden must
        # re-show it — never a silent no-op
        holder.workspace.selection_dock.hide()
        qapp.processEvents()
        assert holder.workspace.selection_dock.isHidden()
        QtTest.QTest.keyClick(holder._win, QtCore.Qt.Key_F, QtCore.Qt.ControlModifier)
        qapp.processEvents()
        assert holder.workspace.selection_dock.isVisible()
        assert not ui.section_tests.isCollapsed()
        assert ui.SearchBox.hasFocus()

    def test_bin_tab_disables_search_and_count(self, qapp, holder):
        ui = holder.ui
        ui.tabControl.setCurrentIndex(tab.Bin)
        holder.onSelect()
        assert ui.SearchBox.isEnabled() is False
        assert ui.searchCount_lbl.isEnabled() is False
        # leaving the Bin tab re-enables the row
        ui.tabControl.setCurrentIndex(tab.Info)
        holder.onSelect()
        assert ui.SearchBox.isEnabled()
        assert ui.searchCount_lbl.isEnabled()

    def test_refresh_test_list_recounts_after_reload(self, holder):
        """Review Important finding: the reload paths (file load, live
        Part-ID regex change) reach ``refreshTestList`` — the model reset
        re-filters the proxy, but the n-of-m label only re-rendered from
        ``textChanged``, so it kept the previous population's count until
        the next keystroke. The reload must re-count against the NEW
        population (zero-match still visible as "0 of N")."""
        ui = holder.ui
        holder.data_interface = MagicMock()
        # first load: 5 tests; the filter "1" matches 2 → "2 of 5"
        holder.completeTestList = ["test 1", "test 11", "test 2", "test 3", "test 4"]
        holder.refreshTestList()
        ui.SearchBox.setText("1")
        assert ui.searchCount_lbl.text() == "2 of 5"
        assert ui.searchCount_lbl.isVisibleTo(ui.FT_page)
        # reload with a different population — the exact production order:
        # completeTestList is swapped (file-load path) then refreshTestList
        # rebuilds sim_list through updateModelContent
        holder.completeTestList = [
            "test 1",
            "test 2",
            "test 3",
            "test 4",
            "test 5",
            "test 6",
            "test 7",
        ]
        holder.refreshTestList()
        assert holder.proxyModel_list.rowCount() == 1
        # the label re-counted against the new population instead of
        # keeping the stale "2 of 5"
        assert ui.searchCount_lbl.text() == "1 of 7"
        assert ui.searchCount_lbl.isVisibleTo(ui.FT_page)
        # a zero-match search against the NEW population stays visible
        # as "0 of 7" (Review Focus item 3 rule survives the reload)
        ui.SearchBox.setText("zzz")
        assert ui.searchCount_lbl.text() == "0 of 7"
        assert ui.searchCount_lbl.isVisibleTo(ui.FT_page)
        ui.SearchBox.setText("")
        assert ui.searchCount_lbl.isHidden()

    def test_ctrl_f_hidden_floated_dock_raises_and_activates(self, main_window_module, holder):
        """Review Minor finding: a floated-then-hidden Filters dock is
        re-shown by show() as an inactive panel, so setFocus() inside it
        defers until the user clicks the panel. show() must be followed by
        raise_() — and activateWindow() while floating — so focus lands."""
        mod = main_window_module
        dock = holder.workspace.selection_dock
        dock.setFloating(True)
        dock.hide()
        # spy on the activation calls: MagicMock instance attributes shadow
        # the Qt methods, while isFloating() stays real so the branch is
        # genuinely exercised
        dock.raise_ = MagicMock()
        dock.activateWindow = MagicMock()
        mod.MyWindow._focusTestSearch(holder)
        dock.raise_.assert_called_once()
        dock.activateWindow.assert_called_once()


class TestRetranslate:
    """Task 8 — the language-change path retranslates every Filters-panel
    string (issue #69). The sections, the four grid sub-labels and the
    search row are code-built, so ``ui.retranslateUi`` never touches them;
    the real ``_retranslateFiltersPanel`` runs against the shared holder."""

    def test_retranslate_updates_panel_strings(self, monkeypatch, holder):
        ui = holder.ui
        # the fixture's identity tr() becomes a T:-prefixing fake (the
        # test_workspace.py trick, applied to the holder's plain lambda)
        monkeypatch.setattr(holder, "tr", lambda s, *a: "T:" + str(s))
        holder._retranslateFiltersPanel()
        # every section header re-rendered through tr()
        assert ui.section_tests.title().startswith("T:")
        for name, _ in SECTIONS[1:]:
            assert getattr(ui, name).title().startswith("T:")
        # the SITES/HEADS/SUPERSEDE/RESULT grid sub-labels
        for name in ("sites_lbl", "heads_lbl", "supersede_lbl", "result_lbl"):
            assert getattr(ui, name).text().startswith("T:"), name
        # the search placeholder (the SearchBox is code-built too)
        assert ui.SearchBox.placeholderText().startswith("T:")
        # the Tests/Wafers title is re-derived from the current tab (the
        # same check _updateSectionCounts uses) — never cached
        ui.tabControl.setCurrentIndex(tab.Wafer)
        holder._retranslateFiltersPanel()
        assert ui.section_tests.title() == "T:Wafers"
        ui.tabControl.setCurrentIndex(tab.Info)
        holder._retranslateFiltersPanel()
        assert ui.section_tests.title() == "T:Tests"
