"""Structure tests for the Filters panel's five collapsible sections (issue #69).

The P4 refresh replaces the panel's four chrome idioms (two group boxes, an
inner QTabWidget, a runtime temperature group box) with five
``CollapsibleSection`` children of a ``SelectionSplitter``. These tests pin
the generated structure Tasks 5-8 build on: the splitter child order, the
content membership of every section, the default collapse states and the
absence of the old chrome attributes.

Spec: docs/superpowers/specs/2026-12-21-filters-panel-sections-design.md
"""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PyQt5 import QtWidgets

from deps.CollapsibleSection import CollapsibleSection, SelectionSplitter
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
