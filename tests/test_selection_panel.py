"""Structure tests for the Filters panel's collapsible sections (issue #69).

The P4 refresh replaces the panel's four chrome idioms (two group boxes, an
inner QTabWidget, a runtime temperature group box) with
``CollapsibleSection`` children of a ``SelectionSplitter``. These tests pin
the generated structure Tasks 5-8 build on: the splitter child order, the
content membership of every section, the default collapse states and the
absence of the old chrome attributes — plus the Task-6 count badges, the
Wafers header swap and the Task-13 Devices displayed/total badge, and the
Task-7 search row (live n-of-m count, inline clear, Ctrl+F focus) — real
``MyWindow`` methods run against a minimal holder, the
``test_temperature_ux.py`` pattern.
Task 12 (user ruling 2026-12-23): the merged "Sites & Heads" section is two
independent sections (Sites, Heads — own All row, own badge, own collapse
state) and the DUT section's title reads "Devices" (objectName
``section_dut`` unchanged).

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

from deps.CollapsibleSection import (
    BADGE_OBJECT_NAME,
    CARD_PADDING_PX,
    STRETCH_OBJECT_NAME,
    CollapsibleSection,
    SelectionSplitter,
)
from deps.SharedSrc import tab
from deps.ui.forms.stdfViewer_MainWindows import Ui_MainWindow

SECTIONS = (
    ("section_tests", "Tests"),
    ("section_files", "Files"),
    ("section_temps", "Temperatures"),
    ("section_sites", "Sites"),
    ("section_heads", "Heads"),
    ("section_dut", "Devices"),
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


# the DUT control rows, in grid order (Task 10 labeled-group structure;
# Task 15 inlined each radio trio, so the wrapped keepall/fail rows died;
# row layouts carry the controls so the row budget math can target them)
DUT_ROWS = (
    "horizontalLayout_dut_supersede_row",
    "horizontalLayout_dut_match_row",
    "horizontalLayout_dut_excluded_row",
    "horizontalLayout_dut_result_row",
    "horizontalLayout_dut_abort_row",
)

# the DUT caption labels
DUT_LABELS = ("supersede_lbl", "result_lbl")

# every DUT control that must be visible (the exclusion chip + Reset only
# appear when manual exclusions exist)
DUT_CONTROLS = (
    "supersedeDefault_rb",
    "supersedeLatest_rb",
    "supersedeKeepAll_rb",
    "matchWaferXY_cb",
    "resultAll_rb",
    "resultPass_rb",
    "resultFail_rb",
    "excludeAborted_cb",
)

# the default Filters dock width (deps/workspace.py) and the narrower drag
# target the user ruling calls out
DOCK_DEFAULT_WIDTH_PX = 340
DOCK_NARROW_WIDTH_PX = 300


def _has_ancestor(obj, section):
    """Whether ``section`` is an ancestor of a widget or a layout."""
    while obj is not None:
        if obj is section:
            return True
        obj = obj.parentWidget() if isinstance(obj, QtWidgets.QWidget) else obj.parent()
    return False


class TestSelectionPanelStructure:
    def test_splitter_holds_five_sections_and_a_stretch_child_in_order(self, panel):
        """Task 10: the five sections keep their order and the trailing
        stretch child (the leftover-space sink) is the sixth and last
        splitter child."""
        window, ui = panel
        sp = ui.Selection_splitter
        assert isinstance(sp, SelectionSplitter)
        assert sp.orientation() == 2  # Qt.Vertical
        assert sp.count() == len(SECTIONS) + 1
        for index, (name, title) in enumerate(SECTIONS):
            section = sp.widget(index)
            assert section is getattr(ui, name)
            assert isinstance(section, CollapsibleSection)
            assert section.objectName() == name
            assert section.title() == title
        stretch = sp.widget(len(SECTIONS))
        assert stretch is ui.Selection_stretch
        assert stretch.objectName() == STRETCH_OBJECT_NAME
        assert not isinstance(stretch, CollapsibleSection)

    def test_tests_section_wraps_the_stacked_widget(self, panel):
        window, ui = panel
        assert ui.section_tests.content() is ui.Selection_stackedWidget
        # FT_page holds TestList + the search row; CP_page holds WaferList
        assert ui.TestList.parentWidget() is ui.FT_page
        assert ui.WaferList.parentWidget() is ui.CP_page
        # the Search:/ClearButton chrome is gone; the Task-7 live count label
        # takes its place in the search row, hidden until filtering starts
        assert ui.searchCount_lbl.isHidden()

    def test_sites_content_membership(self, panel):
        window, ui = panel
        section = ui.section_sites
        # Task 16 (user directive): the SITES caption is gone — the section
        # title carries the identity, so the grid sits flush under the card
        # top
        for obj in (
            ui.All,
            ui.checkAll,
            ui.cancelAll,
            ui.gridLayout_site_select,
            ui.scrollArea_site_selection,
        ):
            assert _has_ancestor(obj, section), obj

    def test_heads_content_membership(self, panel):
        """Task 12 (user ruling): the merged "Sites & Heads" section is two
        independent collapsibles — the head grid and its own All row live
        under ``section_heads``, and every merged-shape attribute is gone
        (Task 16 also removed the redundant SITES/HEADS captions — the
        section titles carry the identity)."""
        window, ui = panel
        section = ui.section_heads
        for obj in (
            ui.gridLayout_head_select,
            ui.allHeads_cb,
            ui.checkAllHeads,
            ui.cancelAllHeads,
        ):
            assert _has_ancestor(obj, section), obj
        assert not hasattr(ui, "section_sites_heads")
        assert not hasattr(ui, "sites_heads_contents")
        assert not hasattr(ui, "sites_heads_line")
        # Task 16: the small-caps captions never came back
        assert not hasattr(ui, "sites_lbl")
        assert not hasattr(ui, "heads_lbl")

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
        "getResultMode",
        "isExcludeAborted",
        "isLatestOnly",
        "isMatchWaferXY",
        "getCheckedFiles",
        "getCheckedTemperatures",
        "_hasTemperatureFilter",
        "_hasResultFilter",
        "_activeDutExclusion",
        "_dutBadgeCounts",
        "onSelect",
        # the live Part-ID temperature-regex path (T13 review rider: the
        # rebuilt checkboxes must re-render the Devices badge) and the
        # temperature rebuild it drives (the test_temperature_ux.py
        # aliases pattern)
        "onPartIdTempRegexChanged",
        "refreshTemperatureCheckbox",
        "_buildTemperatureSelectionUI",
        # the per-section All rows (Task 12 split) and their selection reads
        "toggleSite",
        "toggleHeads",
        "getCheckedSites",
        "getCheckedHeads",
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
    minimal holder with a ``MagicMock`` data interface. Task 6b (user
    ruling 2026-12-22) adds the selected-count semantics: the Files,
    Temperatures, Sites and Heads badges show the selected count as
    "n of m" while anything is selected and the plain total otherwise.
    Task 12 splits the merged Sites & Heads badge into independent
    Sites / Heads badges. Task 13 (user rulings 2026-12-23) rewrites the
    DUT-badge pins: the Devices badge shows displayed/total devices while
    any filter hides any, the plain total when nothing is, and hides when
    nothing is loaded — the "n of 4" active-options form and the "N excl"
    override retire (the in-section "Excluded: N" label + Reset stay)."""

    def test_counts_reflect_populations(self, qapp, main_window_module, holder):
        mod = main_window_module
        ui = holder.ui
        # stub populations: 2 sites, 3 heads, 2 files, 1 temperature group,
        # 12 tests (the selected-count rendering reads isChecked(), so the
        # dicts carry real checkboxes — nothing checked yet, i.e. the
        # zero-selected state whose badge is the plain total; the keys
        # follow the production dicts — site/head/file ids and the float
        # temperature groups)
        holder.site_cb_dict = {site: QtWidgets.QCheckBox(holder._win) for site in (0, 1)}
        holder.head_cb_dict = {head: QtWidgets.QCheckBox(holder._win) for head in (0, 1, 2)}
        holder.file_cb_dict = {fid: QtWidgets.QCheckBox(holder._win) for fid in (0, 1)}
        holder.temp_cb_dict = {25.0: QtWidgets.QCheckBox(holder._win)}
        for _ in range(12):
            holder.sim_list.appendRow(QStandardItem("test"))
        mod.MyWindow._updateSectionCounts(holder)
        assert ui.section_tests.title() == "Tests"
        assert _badge(ui.section_tests).text() == "12"
        assert _badge(ui.section_files).text() == "2"
        assert _badge(ui.section_temps).text() == "1"
        assert _badge(ui.section_sites).text() == "2"
        assert _badge(ui.section_heads).text() == "3"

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
        for name in (
            "section_tests",
            "section_files",
            "section_temps",
            "section_sites",
            "section_heads",
        ):
            section = getattr(ui, name)
            assert _badge(section).isVisibleTo(section) is False, name
        # single file: refreshFileCheckbox hides the Files section entirely
        holder.data_interface = SimpleNamespace(num_files=1)
        mod.MyWindow.refreshFileCheckbox(holder)
        assert ui.section_files.isHidden()

    def test_dut_badge_shows_exclusions_and_clears(self, qapp, main_window_module, holder):
        """Task 13 (user rulings 2026-12-23) — manual exclusions contribute
        to the badge's displayed/total gap ("8 of 10"); the in-section
        "Excluded: N" label + Reset keep their independent visibility; the
        retired "N excl" override form must NOT come back; clearing the
        exclusions (nothing else hidden) returns the plain total."""
        mod = main_window_module
        ui = holder.ui
        di = MagicMock()
        di.containsWafer = True
        # 10 devices over the checked files; the combined exclusion set
        # hides 2 of them (file 0: DUT #7 and #11 are manually excluded)
        di.getDutTotal.return_value = 10
        di.getActiveDutExclusions.return_value = {0: {7, 11}}
        di.hasManualDutExclusions.return_value = True
        di.getManualDutExclusions.return_value = {0: {7, 11}}
        di.getManualDutExclusionDetails.return_value = []
        holder.data_interface = di
        # the Devices section starts collapsed — expand it so the chip
        # row's visibility is observable (the header badge is not affected)
        ui.section_dut.setCollapsed(False)
        mod.MyWindow._syncDutSelectionWidgets(holder)
        badge = _badge(ui.section_dut)
        assert badge.text() == "8 of 10"
        assert badge.isVisibleTo(ui.section_dut)
        # the in-section chip is untouched: it keeps reporting the raw
        # manual-exclusion count independently of the header badge
        assert ui.excludedDuts_lbl.isVisibleTo(ui.section_dut)
        assert ui.excludedDuts_lbl.text() == "Excluded: 2"
        assert ui.excludedReset_btn.isVisibleTo(ui.section_dut)
        # exclusions cleared → nothing hidden → the plain total badge
        di.getActiveDutExclusions.return_value = {}
        di.hasManualDutExclusions.return_value = False
        di.getManualDutExclusions.return_value = {}
        mod.MyWindow._syncDutSelectionWidgets(holder)
        assert badge.text() == "10"
        assert badge.isVisibleTo(ui.section_dut)
        assert ui.excludedDuts_lbl.isVisibleTo(ui.section_dut) is False
        assert ui.excludedReset_btn.isVisibleTo(ui.section_dut) is False

    def test_selected_counts_show_n_of_m(self, qapp, main_window_module, holder):
        """Task 6b — while anything is selected the Files, Temperatures,
        Sites and Heads badges show the SELECTED count in the search bar's
        "n of m" form (user ruling 2026-12-22); when NOTHING is selected
        the plain total (the Task 6 look) comes back. Task 12: Sites and
        Heads badge independently."""
        mod = main_window_module
        ui = holder.ui
        win = holder._win
        holder.file_cb_dict = {fid: QtWidgets.QCheckBox(win) for fid in (0, 1)}
        holder.temp_cb_dict = {temp: QtWidgets.QCheckBox(win) for temp in (25.0, 50.0, 75.0)}
        holder.site_cb_dict = {site: QtWidgets.QCheckBox(win) for site in (0, 1)}
        holder.head_cb_dict = {head: QtWidgets.QCheckBox(win) for head in (0, 1, 2)}
        # a partial selection in every section — each population badges on
        # its own (1 of 2 sites, 2 of 3 heads)
        holder.file_cb_dict[0].setChecked(True)
        holder.temp_cb_dict[25.0].setChecked(True)
        holder.temp_cb_dict[50.0].setChecked(True)
        holder.site_cb_dict[0].setChecked(True)
        holder.head_cb_dict[0].setChecked(True)
        holder.head_cb_dict[2].setChecked(True)
        mod.MyWindow._updateSectionCounts(holder)
        assert _badge(ui.section_files).text() == "1 of 2"
        assert _badge(ui.section_temps).text() == "2 of 3"
        assert _badge(ui.section_sites).text() == "1 of 2"
        assert _badge(ui.section_heads).text() == "2 of 3"
        # a full selection is still "anything selected" → "n of m"
        for cb in holder.file_cb_dict.values():
            cb.setChecked(True)
        mod.MyWindow._updateSectionCounts(holder)
        assert _badge(ui.section_files).text() == "2 of 2"
        # nothing selected anywhere → the plain totals return
        for cb_dict in (
            holder.file_cb_dict,
            holder.temp_cb_dict,
            holder.site_cb_dict,
            holder.head_cb_dict,
        ):
            for cb in cb_dict.values():
                cb.setChecked(False)
        mod.MyWindow._updateSectionCounts(holder)
        assert _badge(ui.section_files).text() == "2"
        assert _badge(ui.section_temps).text() == "3"
        assert _badge(ui.section_sites).text() == "2"
        assert _badge(ui.section_heads).text() == "3"

    def test_dut_badge_counts_active_options(self, qapp, main_window_module, holder):
        """Task 13 (user rulings 2026-12-23) — the badge shows DISPLAYED of
        TOTAL devices for the checked files: the plain total while nothing
        is hidden, "x of y" while any filter hides devices (latest-only,
        exclude-aborted, temperature split — exactly `_activeDutExclusion`'s
        inputs). The retired "n of 4" active-options form must NOT come
        back. A live excludeAborted_cb click updates the badge through the
        production update chain."""
        mod = main_window_module
        ui = holder.ui
        badge = _badge(ui.section_dut)
        di = MagicMock()
        di.containsWafer = True
        di.getDutTotal.return_value = 10
        di.getActiveDutExclusions.return_value = {}
        di.hasManualDutExclusions.return_value = False
        di.getManualDutExclusions.return_value = {}
        di.getManualDutExclusionDetails.return_value = []
        holder.data_interface = di
        # the live toggle: the real checkbox's clicked signal routed to the
        # badge's render slot (production wires clicked → onSelect, whose
        # first action is this sync; a full onSelect run needs a loaded
        # database, so the holder drives the sync slot directly — the
        # functools.partial house pattern, PyQt5 rejects a MethodType over
        # a SimpleNamespace as a slot)
        ui.excludeAborted_cb.clicked.connect(
            partial(mod.MyWindow._syncDutSelectionWidgets, holder)
        )
        # the UI defaults engage no filter → nothing hidden → the PLAIN
        # TOTAL (rendered through setCount like the other sections' totals)
        mod.MyWindow._syncDutSelectionWidgets(holder)
        assert badge.text() == "10"
        assert badge.isVisibleTo(ui.section_dut)
        # latest-only hides 2 superseded DUTs → "8 of 10"
        ui.supersedeLatest_rb.setChecked(True)
        di.getActiveDutExclusions.return_value = {0: {7, 11}}
        mod.MyWindow._syncDutSelectionWidgets(holder)
        assert badge.text() == "8 of 10"
        # a filter whose combined set is empty hides nothing → plain total
        di.getActiveDutExclusions.return_value = {}
        mod.MyWindow._syncDutSelectionWidgets(holder)
        assert badge.text() == "10"
        # the temperature-split filter contributes: one of two groups
        # unchecked while the split is active
        holder.temp_cb_dict = {
            temp: QtWidgets.QCheckBox(holder._win) for temp in (25.0, 50.0)
        }
        holder.temp_cb_dict[25.0].setChecked(True)
        di.hasTemperatureSplit.return_value = True
        di.getActiveDutExclusions.return_value = {1: {3}}
        mod.MyWindow._syncDutSelectionWidgets(holder)
        assert badge.text() == "9 of 10"
        # live toggle back at the defaults: clicking excludeAborted on the
        # real checkbox re-renders the badge (the combined set hides 2)
        holder.temp_cb_dict = {}
        ui.supersedeDefault_rb.setChecked(True)
        di.getActiveDutExclusions.return_value = {0: {7, 11}}
        ui.excludeAborted_cb.click()
        assert ui.excludeAborted_cb.isChecked()
        assert badge.text() == "8 of 10"
        # clicking it again drops the last filter → the plain total
        di.getActiveDutExclusions.return_value = {}
        ui.excludeAborted_cb.click()
        assert badge.text() == "10"

    def test_dut_badge_hidden_when_nothing_loaded(self, qapp, main_window_module, holder):
        """Task 13 ruling 3 — with no database (or a zero device total) the
        badge stays hidden even with a filter engaged: the plain-total form
        never renders a "0" badge (the house zero-selected rule)."""
        mod = main_window_module
        ui = holder.ui
        badge = _badge(ui.section_dut)
        # nothing loaded: data_interface is None
        ui.excludeAborted_cb.setChecked(True)
        mod.MyWindow._syncDutSelectionWidgets(holder)
        assert badge.isVisibleTo(ui.section_dut) is False
        # loaded but empty: a zero total is no badge either
        di = MagicMock()
        di.containsWafer = True
        di.getDutTotal.return_value = 0
        di.getActiveDutExclusions.return_value = {}
        di.hasManualDutExclusions.return_value = False
        di.getManualDutExclusions.return_value = {}
        di.getManualDutExclusionDetails.return_value = []
        holder.data_interface = di
        mod.MyWindow._syncDutSelectionWidgets(holder)
        assert badge.isVisibleTo(ui.section_dut) is False

    def test_temperature_regex_change_recounts_the_dut_badge(
        self, qapp, main_window_module, holder
    ):
        """T13 review finding 1 (Minor, real staleness) — the live Part-ID
        temperature-regex path rebuilds the temperature checkboxes (every
        rebuilt group is checked, so the temperature filter is gone) but
        never reached ``_syncDutSelectionWidgets``: after a live regex edit
        the Devices badge kept its stale "x of y" instead of reverting to
        the plain total (NEW under the Task 13 badge semantics — the old
        badge inputs were regex-independent). The production settings
        dialog drives ``MyWindow.onPartIdTempRegexChanged``; the holder
        binds it, and the heavy view-refresh calls on the same path are
        stubbed — the badge recount is what this pins."""
        mod = main_window_module
        ui = holder.ui
        di = MagicMock()
        di.containsWafer = True
        di.getDutTotal.return_value = 10
        # the temperature split is active and hides 2 of the 10 devices
        # while a group is unchecked (the split rides getActiveDutExclusions
        # exactly like `_activeDutExclusion` drives it)
        di.hasTemperatureSplit.return_value = True
        di.getActiveDutExclusions.return_value = {0: {7, 11}}
        di.hasManualDutExclusions.return_value = False
        di.getManualDutExclusions.return_value = {}
        di.getManualDutExclusionDetails.return_value = []
        di.getTemperatureGroups.return_value = [25.0, 50.0]
        di.getTemperatureGroupCounts.return_value = {25.0: 5, 50.0: 5}
        holder.data_interface = di
        holder._buildTemperatureSelectionUI()
        # the regex path also refreshes the summary/stat views and the tab
        # content — SQL/table machinery out of scope here (the real
        # refreshTestList runs: the holder binds it)
        holder.updateDutSummaryTable = MagicMock()
        holder.updateStatTableContent = MagicMock()
        holder.updateTabContent = MagicMock()
        badge = _badge(ui.section_dut)
        # fresh rebuild: both groups checked — no temperature filter yet
        holder.refreshTemperatureCheckbox()
        assert set(holder.temp_cb_dict) == {25.0, 50.0}
        # one group unchecked → the split filter hides devices → the badge
        # shows the "x of y" form
        holder.temp_cb_dict[50.0].setChecked(False)
        mod.MyWindow._syncDutSelectionWidgets(holder)
        assert badge.text() == "8 of 10"
        # the live regex change: discovery re-runs and every rebuilt group
        # is checked again → no temperature filter → the badge must revert
        # to the plain total (the fix: the path re-renders the DUT badge)
        holder.onPartIdTempRegexChanged()
        di.refreshTemperatureResolution.assert_called_once()
        assert set(holder.temp_cb_dict) == {25.0, 50.0}
        assert all(cb.isChecked() for cb in holder.temp_cb_dict.values())
        assert badge.text() == "10"
        assert badge.isVisibleTo(ui.section_dut)

    def test_live_toggles_update_section_badges(
        self, qapp, main_window_module, holder, monkeypatch
    ):
        """Task 6b — one live toggle per section: real checkboxes wired
        ``clicked → onSelect`` exactly the way ``connectCheckbox`` does, so
        every click lands in ``_updateSectionCounts`` /
        ``_syncDutSelectionWidgets`` and the badge updates without any
        explicit re-render."""
        mod = main_window_module
        ui = holder.ui
        populations = {}
        for kind, keys in (
            ("file", (0, 1)),
            ("temp", (25.0, 50.0, 75.0)),
            ("site", (0, 1)),
            ("head", (0, 1, 2)),
        ):
            populations[kind] = {
                key: QtWidgets.QCheckBox(holder._win) for key in keys
            }
            for cb in populations[kind].values():
                # production default: everything checked; the click slot
                # needs functools.partial (PyQt5 rejects a MethodType over a
                # SimpleNamespace as a slot)
                cb.setChecked(True)
                cb.clicked.connect(partial(mod.MyWindow.onSelect, holder))
        holder.file_cb_dict = populations["file"]
        holder.temp_cb_dict = populations["temp"]
        holder.site_cb_dict = populations["site"]
        holder.head_cb_dict = populations["head"]
        # the DUT section's live toggle rides the real excludeAborted_cb
        ui.excludeAborted_cb.clicked.connect(partial(mod.MyWindow.onSelect, holder))
        # T13 review finding 2 (Minor, test discrimination): the DUT
        # assertions below pass identically whether or not ``onSelect``
        # reaches ``_syncDutSelectionWidgets`` — a future regression
        # deleting that call would fail no DUT-badge test here. Pin the
        # onSelect→sync link: record (and delegate to) the real counts
        # read the sync renders — it must fire during the full
        # ``holder.onSelect()`` run (the same discrimination the old
        # Task 6b test had).
        dut_badge_calls = []
        original_dut_badge_counts = holder._dutBadgeCounts

        def _recording_dut_badge_counts():
            dut_badge_calls.append(True)
            return original_dut_badge_counts()

        monkeypatch.setattr(holder, "_dutBadgeCounts", _recording_dut_badge_counts)
        holder.onSelect()
        assert dut_badge_calls, "onSelect must re-render the Devices badge"
        assert _badge(ui.section_files).text() == "2 of 2"
        assert _badge(ui.section_temps).text() == "3 of 3"
        assert _badge(ui.section_sites).text() == "2 of 2"
        assert _badge(ui.section_heads).text() == "3 of 3"
        assert _badge(ui.section_dut).isVisibleTo(ui.section_dut) is False
        # one click per section updates that section's badge live
        populations["file"][0].click()
        assert _badge(ui.section_files).text() == "1 of 2"
        populations["temp"][25.0].click()
        assert _badge(ui.section_temps).text() == "2 of 3"
        populations["site"][0].click()
        assert _badge(ui.section_sites).text() == "1 of 2"
        populations["head"][2].click()
        assert _badge(ui.section_heads).text() == "2 of 3"
        ui.excludeAborted_cb.click()
        # nothing is loaded (data_interface None): an engaged filter cannot
        # badge — the Devices pill stays hidden (Task 13 ruling 3)
        assert _badge(ui.section_dut).isVisibleTo(ui.section_dut) is False
        # unchecking the last file checkbox (nothing selected) → plain total
        populations["file"][1].click()
        assert _badge(ui.section_files).text() == "2"

    def test_all_rows_drive_each_population_independently(
        self, qapp, main_window_module, holder
    ):
        """Task 12 — each section's All row drives its own population only.
        The Sites row keeps the legacy semantic: All checked ⇒ site -1
        joins ``getCheckedSites()`` (the data filter reads that value);
        the Heads row has no -1 analog — Task 15 wires ``allHeads_cb`` to
        ``toggleHeads`` with clicked's new-state bool so the All row flips
        every head checkbox itself (``getCheckedHeads()`` reads only
        those)."""
        mod = main_window_module
        ui = holder.ui
        holder.site_cb_dict = {site: QtWidgets.QCheckBox(holder._win) for site in (0, 1)}
        holder.head_cb_dict = {head: QtWidgets.QCheckBox(holder._win) for head in (0, 1)}
        for cb in holder.site_cb_dict.values():
            cb.setChecked(True)
        for cb in holder.head_cb_dict.values():
            cb.setChecked(True)
        # both All rows start checked (the UI file sets them)
        assert ui.All.isChecked()
        assert ui.allHeads_cb.isChecked()
        # the -1 semantic survives the split: All ⇒ -1 + every checked site
        assert mod.MyWindow.getCheckedSites(holder) == [-1, 0, 1]
        assert mod.MyWindow.getCheckedHeads(holder) == [0, 1]
        # the cancel rows uncheck their own population only
        mod.MyWindow.toggleSite(holder, on=False)
        assert mod.MyWindow.getCheckedSites(holder) == []
        assert mod.MyWindow.getCheckedHeads(holder) == [0, 1]
        mod.MyWindow.toggleHeads(holder, on=False)
        assert mod.MyWindow.getCheckedHeads(holder) == []
        assert mod.MyWindow.getCheckedSites(holder) == []
        # the check rows bring each population back on its own
        mod.MyWindow.toggleSite(holder, on=True)
        mod.MyWindow.toggleHeads(holder, on=True)
        assert mod.MyWindow.getCheckedSites(holder) == [-1, 0, 1]
        assert mod.MyWindow.getCheckedHeads(holder) == [0, 1]
        # the HEADS wiring itself: the holder never runs ``__init__``, so
        # install the real ``connectCheckbox`` (production lambdas, not
        # test-side mirrors) — the ✓/✕ buttons pin ``on`` inside their
        # lambdas, while ``allHeads_cb`` PASSES clicked's bool (the new
        # checked state) into ``toggleHeads`` so All Heads drives the head
        # checkboxes instead of firing a bare ``onSelect`` into an empty
        # checkbox set (the pre-fix no-op: the views showed nothing). The
        # connect targets become partials: PyQt5 rejects a MethodType bound
        # over a SimpleNamespace as a slot (the fixture's connect pattern).
        holder.onSelect = partial(mod.MyWindow.onSelect, holder)
        holder.onResetExcludedDuts = partial(mod.MyWindow.onResetExcludedDuts, holder)
        mod.MyWindow.connectCheckbox(holder)
        ui.cancelAllHeads.click()
        assert mod.MyWindow.getCheckedHeads(holder) == []
        ui.checkAllHeads.click()
        assert mod.MyWindow.getCheckedHeads(holder) == [0, 1]
        # clicking All Heads itself: every head checkbox flips (kept
        # consistent the way ``toggleSite`` keeps All ⇔ sites) and the
        # Heads badge shows the selected count
        mod.MyWindow.toggleHeads(holder, on=False)
        assert mod.MyWindow.getCheckedHeads(holder) == []
        assert not ui.allHeads_cb.isChecked()
        ui.allHeads_cb.click()
        assert ui.allHeads_cb.isChecked()
        assert all(cb.isChecked() for cb in holder.head_cb_dict.values())
        assert mod.MyWindow.getCheckedHeads(holder) == [0, 1]
        holder._updateSectionCounts()
        heads_badge = _badge(ui.section_heads)
        assert heads_badge.text() == "2 of 2"
        assert heads_badge.isVisibleTo(ui.section_heads)
        # clicking it again clears every head; the "n of m" pill is gone
        # and the badge falls back to the plain total (the Task 6b
        # zero-selected rule)
        ui.allHeads_cb.click()
        assert not ui.allHeads_cb.isChecked()
        assert not any(cb.isChecked() for cb in holder.head_cb_dict.values())
        assert mod.MyWindow.getCheckedHeads(holder) == []
        holder._updateSectionCounts()
        assert heads_badge.text() == "2"
        assert heads_badge.isVisibleTo(ui.section_heads)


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
        # while filtering, the Tests badge still shows the TOTAL population
        # (Task 6b ruling: the search row owns the test list's "n of m")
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
    string (issue #69). The sections, the two grid sub-labels and the
    search row are code-built, so ``ui.retranslateUi`` never touches them;
    the real ``_retranslateFiltersPanel`` runs against the shared holder."""

    def test_retranslate_updates_panel_strings(self, monkeypatch, holder):
        ui = holder.ui
        # a visible DUT-badge state: exclude-aborted hides 2 of the 10
        # stubbed devices, so the pill renders "8 of 10" (a stale path
        # would leave the never-rendered pill empty)
        di = MagicMock()
        di.containsWafer = True
        di.getDutTotal.return_value = 10
        di.getActiveDutExclusions.return_value = {0: {7, 11}}
        di.hasManualDutExclusions.return_value = False
        di.getManualDutExclusions.return_value = {}
        di.getManualDutExclusionDetails.return_value = []
        holder.data_interface = di
        ui.excludeAborted_cb.setChecked(True)
        # the fixture's identity tr() becomes a T:-prefixing fake (the
        # test_workspace.py trick, applied to the holder's plain lambda)
        monkeypatch.setattr(holder, "tr", lambda s, *a: "T:" + str(s))
        holder._retranslateFiltersPanel()
        # every section header re-rendered through tr()
        assert ui.section_tests.title().startswith("T:")
        for name, _ in SECTIONS[1:]:
            assert getattr(ui, name).title().startswith("T:")
        # the SUPERSEDE/RESULT grid sub-labels (Task 16 removed the
        # redundant SITES/HEADS ones)
        for name in ("supersede_lbl", "result_lbl"):
            assert getattr(ui, name).text().startswith("T:"), name
        # the search placeholder (the SearchBox is code-built too)
        assert ui.SearchBox.placeholderText().startswith("T:")
        # the DUT pill re-rendered through the retranslate path's
        # _syncDutSelectionWidgets call — its "%d of %d" format went back
        # through the T:-prefixing tr()
        assert _badge(ui.section_dut).text() == "T:8 of 10"
        # the Tests/Wafers title is re-derived from the current tab (the
        # same check _updateSectionCounts uses) — never cached
        ui.tabControl.setCurrentIndex(tab.Wafer)
        holder._retranslateFiltersPanel()
        assert ui.section_tests.title() == "T:Wafers"
        ui.tabControl.setCurrentIndex(tab.Info)
        holder._retranslateFiltersPanel()
        assert ui.section_tests.title() == "T:Tests"


class TestDutGridGroups:
    """Task 10 (user report 2026-12-22, screenshot 3): the SUPERSEDE and
    RESULT captions lead their groups in the SITES/HEADS house style, every
    control row is left-aligned, and nothing clips at the dock's default
    340 px width — instead of spreading across stretched columns or
    eliding. Task 15 (user directive 2026-12-27): each radio TRIO sits on
    ONE row again (the Task 10 wrap died); the measured fit after the
    pre-authorized "Keep All (R&R)" → "Keep All" shortening is pinned by
    the budget and live-geometry tests below."""

    def test_sub_labels_lead_their_groups(self, panel):
        window, ui = panel
        grid = ui.gridLayout_dut_select

        def pos(item):
            return grid.getItemPosition(grid.indexOf(item))

        # the SUPERSEDE caption is the grid's first row, leading its group
        assert pos(ui.supersede_lbl)[:2] == (0, 0)
        supersede_row = pos(ui.horizontalLayout_dut_supersede_row)
        assert supersede_row[0] > 0 and supersede_row[1] == 0
        # the group reads caption -> the inlined trio (reading order:
        # Default | Latest Only | Keep All), then the Match-wafer option
        # that belongs to the supersede modes
        match_row = pos(ui.horizontalLayout_dut_match_row)
        assert match_row[0] == supersede_row[0] + 1
        assert ui.horizontalLayout_dut_supersede_row.indexOf(ui.supersedeDefault_rb) >= 0
        assert ui.horizontalLayout_dut_supersede_row.indexOf(ui.supersedeLatest_rb) >= 0
        assert ui.horizontalLayout_dut_supersede_row.indexOf(ui.supersedeKeepAll_rb) >= 0
        assert ui.horizontalLayout_dut_match_row.indexOf(ui.matchWaferXY_cb) >= 0
        # the exclusion chip + Reset keep their own row (issue #210)
        excluded_row = pos(ui.horizontalLayout_dut_excluded_row)
        assert excluded_row[0] == match_row[0] + 1
        assert ui.horizontalLayout_dut_excluded_row.indexOf(ui.excludedDuts_lbl) >= 0
        assert ui.horizontalLayout_dut_excluded_row.indexOf(ui.excludedReset_btn) >= 0
        # the RESULT caption leads the result radios, after the whole
        # SUPERSEDE group
        result_lbl_row = pos(ui.result_lbl)
        assert result_lbl_row[0] == excluded_row[0] + 1
        assert result_lbl_row[1] == 0
        result_row = pos(ui.horizontalLayout_dut_result_row)
        assert result_row[0] == result_lbl_row[0] + 1
        # the result trio shares one row too (reading order: All, Pass,
        # Fail), then the Exclude Aborted checkbox keeps its own row
        assert ui.horizontalLayout_dut_result_row.indexOf(ui.resultAll_rb) >= 0
        assert ui.horizontalLayout_dut_result_row.indexOf(ui.resultPass_rb) >= 0
        assert ui.horizontalLayout_dut_result_row.indexOf(ui.resultFail_rb) >= 0
        assert pos(ui.horizontalLayout_dut_abort_row)[0] == result_row[0] + 1
        assert ui.horizontalLayout_dut_abort_row.indexOf(ui.excludeAborted_cb) >= 0
        # the wrapped rows are gone from the generated UI entirely
        assert not hasattr(ui, "horizontalLayout_dut_keepall_row")
        assert not hasattr(ui, "horizontalLayout_dut_fail_row")

    def test_every_dut_row_hint_fits_both_dock_budgets(self, panel):
        """Row budget math (the layout contract the live-dock test pins
        visually): each single-column row's hint plus the card chrome must
        fit the default 340 px dock AND the narrower 300 px target."""
        window, ui = panel
        grid = ui.gridLayout_dut_select
        card_chrome = 2 * CARD_PADDING_PX + 2  # padding + the 1 px borders
        for row_layout_name in DUT_ROWS:
            row = getattr(ui, row_layout_name)
            position = grid.getItemPosition(grid.indexOf(row))
            item = grid.itemAtPosition(position[0], position[1])
            assert item is row, row_layout_name
            hint = item.sizeHint().width()
            assert hint + card_chrome <= DOCK_DEFAULT_WIDTH_PX, (row_layout_name, hint)
            assert hint + card_chrome <= DOCK_NARROW_WIDTH_PX, (row_layout_name, hint)

    def test_controls_stay_visible_at_default_and_narrow_dock_widths(
        self, panel, qapp
    ):
        """No clipping (screenshot 3 clipped 'Exclude Aborted'): with the
        DUT section expanded, every control's geometry stays inside the
        content area at a 340 px and a 300 px sidebar width."""
        window, ui = panel
        section = ui.section_dut
        section.setCollapsed(False)
        splitter = ui.Selection_splitter
        content = section.content()
        try:
            window.show()
            qapp.processEvents()
            for width in (DOCK_DEFAULT_WIDTH_PX, DOCK_NARROW_WIDTH_PX):
                splitter.setFixedWidth(width)
                qapp.processEvents()
                assert content.isVisibleTo(window)
                for name in DUT_CONTROLS + DUT_LABELS:
                    widget = getattr(ui, name)
                    if not widget.isVisibleTo(section):
                        continue  # the hidden exclusion chip only shows on use
                    top_left = widget.mapTo(content, QtCore.QPoint(0, 0))
                    bottom_right = widget.mapTo(
                        content, QtCore.QPoint(widget.width(), widget.height())
                    )
                    assert top_left.x() >= 0 and top_left.y() >= 0, (name, width)
                    assert bottom_right.x() <= content.width(), (name, width, content.width())
                    assert bottom_right.y() <= content.height(), (name, width)
        finally:
            splitter.setFixedWidth(16777215)
            window.close()

    def test_rows_are_left_aligned_and_labels_are_small_caps(self, panel, qapp):
        """House style: every caption and control ROW starts at the card's
        left edge — no stretched-column spreads (screenshot 3 spread the
        radios across the full dock width). Controls keep their hint width;
        the rows' trailing spacers absorb the rest."""
        window, ui = panel
        ui.section_dut.setCollapsed(False)
        window.show()
        qapp.processEvents()
        content = ui.section_dut.content()
        content_width = content.width()
        grid = ui.gridLayout_dut_select
        try:
            # each row layout's leading widget sits flush at the content's
            # left edge (the card padding applies around the content)
            for row_layout_name in DUT_ROWS:
                row = getattr(ui, row_layout_name)
                for i in range(row.count()):
                    widget = row.itemAt(i).widget()
                    if widget is None or not widget.isVisibleTo(ui.section_dut):
                        continue
                    x = widget.mapTo(content, QtCore.QPoint(0, 0)).x()
                    assert x == 0, (row_layout_name, x)
                    break
            for name in DUT_LABELS:
                label = getattr(ui, name)
                assert label.mapTo(content, QtCore.QPoint(0, 0)).x() == 0, name
            # every control keeps trailing space: hint-sized, never spread
            # across the row (the caption labels live in grid cells and may
            # stretch their box — their painted text stays left-aligned)
            for name in DUT_CONTROLS:
                widget = getattr(ui, name)
                assert widget.width() <= widget.sizeHint().width() + 2, name
                assert widget.width() < content_width - CARD_PADDING_PX, name
            assert grid.columnCount() == 1  # one wrapped row per grid line
        finally:
            window.close()
