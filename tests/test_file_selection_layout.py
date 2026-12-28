"""Offscreen Qt tests for the main window Files section with many files.

Loading a huge amount of files used to grow the File Selection group box to
its full checkbox grid height (one extra row per four files), overflowing the
Filters splitter and leaving only a thin, clipped strip visible. The group box
now caps its visible rows and scrolls the remaining checkboxes. Since the
issue-#69 section refresh the budget lives on the section's content widget:
the Files ``CollapsibleSection`` caps its visible rows and scrolls the rest,
and the assertions below target that content / its scroll area.
"""

import os
from types import MethodType, SimpleNamespace
from unittest.mock import MagicMock

import pytest
from PyQt5 import QtGui, QtWidgets

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from deps.ui.forms.stdfViewer_MainWindows import Ui_MainWindow


@pytest.fixture(scope="module")
def qapp():
    app = QtWidgets.QApplication.instance()
    if app is None:
        app = QtWidgets.QApplication([])
    return app


def _data_interface(num_files):
    di = MagicMock()
    di.num_files = num_files
    di.getFileNames.return_value = [f"file{i}.std" for i in range(num_files)]
    return di


def _holder(main_window_module, num_files, qapp, height=847, expand=True):
    win = QtWidgets.QMainWindow()
    ui = Ui_MainWindow()
    ui.setupUi(win)
    # expand the Files section unless the test exercises the collapsed
    # default state (issue #69): the budget mechanics are only observable
    # through the content, which a collapsed section keeps hidden
    if expand:
        ui.section_files.setCollapsed(False)
    holder = SimpleNamespace(
        ui=ui,
        _win=win,
        tr=lambda s: s,
        data_interface=_data_interface(num_files),
        file_cb_dict={},
        # issue #69: refreshFileCheckbox refreshes the section badges — give
        # the holder what the real _updateSectionCounts reads
        sim_list=QtGui.QStandardItemModel(),
        sim_list_wafer=QtGui.QStandardItemModel(),
        temp_cb_dict={},
        site_cb_dict={},
        head_cb_dict={},
        CHECKBOX_PER_ROW=main_window_module.MyWindow.CHECKBOX_PER_ROW,
        MAX_VISIBLE_FILE_ROWS=main_window_module.MyWindow.MAX_VISIBLE_FILE_ROWS,
        _filesPreferredHeight=0,
        _connectedCbs=set(),
    )
    main_window_module.MyWindow._buildFileSelectionScrollUI(holder)
    holder.refreshFileCheckbox = MethodType(
        main_window_module.MyWindow.refreshFileCheckbox, holder
    )
    holder._applyFilesPreferredHeight = MethodType(
        main_window_module.MyWindow._applyFilesPreferredHeight, holder
    )
    holder._updateSectionCounts = MethodType(
        main_window_module.MyWindow._updateSectionCounts, holder
    )
    # mirror MyWindow.__init__: expanding a loaded Files section applies its
    # preferred height once (the bound holder method is wrapped in a closure
    # because PyQt5 cannot connect a bound method of a non-QObject directly)
    on_files_collapsed = MethodType(
        main_window_module.MyWindow._onFilesSectionCollapsed, holder
    )
    ui.section_files.collapsedChanged.connect(lambda collapsed: on_files_collapsed(collapsed))
    win.resize(1440, height)
    win.show()
    qapp.processEvents()
    holder.refreshFileCheckbox()
    qapp.processEvents()
    return holder


def _close(holders):
    for holder in holders:
        holder._win.close()
        holder._win.deleteLater()


class TestFileSelectionManyFiles:
    def test_initial_height_is_capped_instead_of_growing_with_file_count(
        self, qapp, main_window_module
    ):
        few = _holder(main_window_module, 2, qapp)
        at_cap = _holder(main_window_module, 13, qapp)
        huge = _holder(main_window_module, 401, qapp)
        try:
            few_h = few.ui.section_files.content().height()
            at_cap_h = at_cap.ui.section_files.content().height()
            huge_h = huge.ui.section_files.content().height()
            # a couple of files still hug their single row
            assert few_h < at_cap_h
            # beyond the visible-row budget the initial height stops growing
            assert huge_h == at_cap_h
            # the default view stays a small fraction of the sidebar
            assert huge_h < 300
        finally:
            _close((few, at_cap, huge))

    def test_splitter_can_resize_the_section_between_one_row_and_all_rows(
        self, qapp, main_window_module
    ):
        holder = _holder(main_window_module, 401, qapp)
        try:
            fs = holder.ui.section_files.content()
            sp = holder.ui.Selection_splitter
            scroll = fs.findChild(QtWidgets.QScrollArea)
            assert scroll is not None
            initial = fs.height()
            # a resize range exists: the old fixed min == max locked the splitter
            assert fs.minimumHeight() < initial < fs.maximumHeight()
            stacked_before = sp.sizes()[0]
            # drag the handle down 60 px -> the Files section shrinks
            sp.moveSplitter(stacked_before + 60, 1)
            qapp.processEvents()
            shrunk = fs.height()
            assert shrunk == initial - 60
            assert scroll.height() < initial
            # drag the handle back up 120 px past its starting point -> grows
            sp.moveSplitter(sp.sizes()[0] - 120, 1)
            qapp.processEvents()
            assert fs.height() == shrunk + 120
            assert fs.height() > initial
            assert scroll.height() > initial
        finally:
            _close((holder,))

    def test_every_checkbox_is_reachable_in_the_scroll_area(
        self, qapp, main_window_module
    ):
        holder = _holder(main_window_module, 401, qapp)
        try:
            fs = holder.ui.section_files
            assert fs.isVisible()
            assert len(holder.file_cb_dict) == 401
            scroll = fs.findChild(QtWidgets.QScrollArea)
            assert scroll is not None
            # never squeeze the checkbox grid to the viewport (issue #202)
            assert not scroll.widgetResizable()
            content = scroll.widget()
            assert content is not None
            assert len(content.findChildren(QtWidgets.QCheckBox)) == 401
            # the rows beyond the visible budget are scrolled, not clipped
            assert scroll.verticalScrollBar().maximum() > 0
            assert scroll.height() < content.height()
        finally:
            _close((holder,))

    def test_section_is_hidden_with_a_single_file(self, qapp, main_window_module):
        holder = _holder(main_window_module, 1, qapp)
        try:
            assert not holder.ui.section_files.isVisible()
            assert holder.file_cb_dict == {}
        finally:
            _close((holder,))

    def test_reload_with_fewer_files_shrinks_back(self, qapp, main_window_module):
        holder = _holder(main_window_module, 401, qapp)
        try:
            capped_h = holder.ui.section_files.content().maximumHeight()
            initial_h = holder.ui.section_files.content().height()
            holder.data_interface = _data_interface(2)
            holder.refreshFileCheckbox()
            qapp.processEvents()
            assert holder.ui.section_files.content().maximumHeight() < capped_h
            assert holder.ui.section_files.content().height() < initial_h
        finally:
            _close((holder,))

    def test_refresh_steals_no_size_while_section_is_collapsed(
        self, qapp, main_window_module
    ):
        """Regression (task-4 review): the default first-load path leaves the
        Files section collapsed — refreshFileCheckbox must not steal splitter
        size from the Tests section for content nobody can see (a 28 px
        header plus a blank band, with the Tests section permanently
        shrunk). Expanding the section afterwards applies the capped
        visible-rows budget exactly once."""
        holder = _holder(main_window_module, 13, qapp, expand=False)
        try:
            sp = holder.ui.Selection_splitter
            sizes_before = sp.sizes()
            holder.refreshFileCheckbox()
            qapp.processEvents()
            assert holder.ui.section_files.isCollapsed()
            # the pinned default splitter sizes survive the collapsed refresh
            assert sp.sizes() == sizes_before
            # expanding applies the budget once: the Files section takes its
            # preferred height and the Tests section pays for it
            holder.ui.section_files.setCollapsed(False)
            qapp.processEvents()
            assert not holder.ui.section_files.isCollapsed()
            assert sp.sizes()[1] == holder._filesPreferredHeight
            assert sp.sizes()[0] < sizes_before[0]
            assert sum(sp.sizes()) == sum(sizes_before)
        finally:
            _close((holder,))
