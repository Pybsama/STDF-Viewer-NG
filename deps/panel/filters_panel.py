"""FiltersPanelMixin — the Filters dock: sections, badges, search, test list, correlation picker (window split, issue #81).

File-level pylint policy (ruled 2026-12-28): the methods here moved verbatim
from MyWindow and carry its structural findings; the decomposition pass
(genPlot/onSelect/stats) retires these disables.
"""
# pylint: disable=too-many-public-methods,too-many-branches,too-many-statements,missing-function-docstring

from PyQt5 import QtCore, QtGui, QtWidgets
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QAbstractItemView

from deps.CollapsibleSection import CARD_PADDING_PX, HEADER_HEIGHT_PX
from deps.customizedQtClass import AnchoredComboBox, SelectionListDelegate
from deps.dut_supersede import ResultMode, SupersedeMode
from deps.SharedSrc import getSetting, parseTestString, tab, waferListWithMerged
from deps.temperature import (
    format_temperature_group,
    format_temperature_label,
    temperature_sort_key,
)

# fork(falbany) issue #69: the search-focus shortcut, registered on the
# window itself (the same addAction pattern the Workspace View-menu actions use)
SEARCH_FOCUS_SHORTCUT = "Ctrl+F"


class FiltersPanelMixin:  # pylint: disable=too-many-instance-attributes
    """The Filters dock, moved verbatim from MyWindow (issue #81): the two
    filter lists with their proxies and delegates, the Files/Temperatures/
    Sites/Heads checkbox grids inside the Selection splitter's collapsible
    sections, the section count badges, the DUT supersede/result filter
    state, the inline search row (live "n of m" count, Ctrl+F focus
    action) and the Correlate tab's "B" picker. Reads host state MyWindow
    still owns (ui, data_interface, workspace, the checkbox dicts,
    completeTestList/completeWaferList, selModel/selModel_wafer,
    _connectedCbs, _filesPreferredHeight) and calls into the sibling
    mixins (updateTabContent, onSelect) via self; reads
    CHECKBOX_PER_ROW/MAX_VISIBLE_FILE_ROWS, which stay MyWindow class
    constants. Also owns SEARCH_FOCUS_SHORTCUT (re-imported by
    STDF-Viewer.py for its staying __init__)."""

    def init_TestList(self):
        # init model for ListView
        self.sim_list = QtGui.QStandardItemModel()
        self.proxyModel_list = QtCore.QSortFilterProxyModel()
        self.proxyModel_list.setSourceModel(self.sim_list)
        self.proxyModel_list.setFilterCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)  # pylint: disable=no-member
        self.ui.TestList.setModel(self.proxyModel_list)
        # fork(falbany): issue #69 — accent-bar selection affordance on the
        # two filter lists (the other views keep the plain base delegate)
        self.ui.TestList.setItemDelegate(SelectionListDelegate(self.ui.TestList))

        self.sim_list_wafer = QtGui.QStandardItemModel()
        self.proxyModel_list_wafer = QtCore.QSortFilterProxyModel()
        self.proxyModel_list_wafer.setSourceModel(self.sim_list_wafer)
        self.proxyModel_list_wafer.setFilterCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)  # pylint: disable=no-member
        self.ui.WaferList.setModel(self.proxyModel_list_wafer)
        self.ui.WaferList.setItemDelegate(SelectionListDelegate(self.ui.WaferList))
        # enable multi selection
        self.ui.TestList.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)  # pylint: disable=no-member
        self.ui.TestList.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)  # pylint: disable=no-member

        self.ui.WaferList.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)  # pylint: disable=no-member
        self.ui.WaferList.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)  # pylint: disable=no-member
        # get select model and connect func to change event
        self.selModel = self.ui.TestList.selectionModel()
        self.selModel.selectionChanged.connect(self.onSelect)

        self.selModel_wafer = self.ui.WaferList.selectionModel()
        self.selModel_wafer.selectionChanged.connect(self.onSelect)

    def connectCheckbox(self):
        # bind functions to all file/head/site/dut checkboxes, but only once per widget
        if id(self.ui.All) not in self._connectedCbs:
            self.ui.All.clicked.connect(self.onSelect)
            self._connectedCbs.add(id(self.ui.All))
        for dut_ctrl in (
            self.ui.supersedeDefault_rb,
            self.ui.supersedeLatest_rb,
            self.ui.supersedeKeepAll_rb,
            self.ui.matchWaferXY_cb,
            self.ui.resultAll_rb,
            self.ui.resultPass_rb,
            self.ui.resultFail_rb,
            self.ui.excludeAborted_cb,
        ):
            if id(dut_ctrl) not in self._connectedCbs:
                dut_ctrl.clicked.connect(self.onSelect)
                self._connectedCbs.add(id(dut_ctrl))
        if id(self.ui.excludedReset_btn) not in self._connectedCbs:
            self.ui.excludedReset_btn.clicked.connect(self.onResetExcludedDuts)
            self._connectedCbs.add(id(self.ui.excludedReset_btn))
        # iterate the dicts directly to avoid an extra list holding every checkbox
        for cb_dict in (self.site_cb_dict, self.head_cb_dict, self.file_cb_dict, self.temp_cb_dict):
            for cb in cb_dict.values():
                if id(cb) not in self._connectedCbs:
                    cb.clicked.connect(self.onSelect)
                    self._connectedCbs.add(id(cb))

        # bind functions to check/uncheck all buttons, also only once
        if id(self.ui.checkAll) not in self._connectedCbs:
            self.ui.checkAll.clicked.connect(lambda: self.toggleSite(True))
            self._connectedCbs.add(id(self.ui.checkAll))
        if id(self.ui.cancelAll) not in self._connectedCbs:
            self.ui.cancelAll.clicked.connect(lambda: self.toggleSite(False))
            self._connectedCbs.add(id(self.ui.cancelAll))
        # Task 12: the Heads section's own All row (the site -1 semantic
        # stays on the Sites row above). Task 15 (issue #69): All Heads
        # DRIVES the head checkboxes — clicked delivers the NEW checked
        # state and toggleHeads flips every head checkbox and re-runs
        # onSelect; getCheckedHeads() reads only those checkboxes, so the
        # old bare onSelect left the views empty whenever All Heads was the
        # only thing checked.
        if id(self.ui.allHeads_cb) not in self._connectedCbs:
            self.ui.allHeads_cb.clicked.connect(lambda checked: self.toggleHeads(on=checked))
            self._connectedCbs.add(id(self.ui.allHeads_cb))
        if id(self.ui.checkAllHeads) not in self._connectedCbs:
            self.ui.checkAllHeads.clicked.connect(lambda: self.toggleHeads(True))
            self._connectedCbs.add(id(self.ui.checkAllHeads))
        if id(self.ui.cancelAllHeads) not in self._connectedCbs:
            self.ui.cancelAllHeads.clicked.connect(lambda: self.toggleHeads(False))
            self._connectedCbs.add(id(self.ui.cancelAllHeads))

    def _buildFileSelectionScrollUI(self):
        """fork(falbany): put the Files section's checkbox grid inside a
        non-widget-resizable QScrollArea (same mechanics as the report
        dialog's File/Head/Site page, issue #202). The scroll contents keep
        the grid's natural size, so loading a huge amount of files scrolls
        the rows instead of sizing the whole section to its full grid."""
        ui = self.ui
        # fork(falbany): issue #69 — the scroll area is parented on the Files
        # CollapsibleSection's content (the old file_selection group box died)
        self.file_scroll_area = QtWidgets.QScrollArea(ui.section_files.content())
        self.file_scroll_area.setObjectName("file_scroll_area")
        self.file_scroll_area.setWidgetResizable(False)
        self.file_scroll_area.setFrameShape(QtWidgets.QFrame.NoFrame)
        self.file_scroll_area.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAsNeeded)
        self.file_scroll_area.setVerticalScrollBarPolicy(QtCore.Qt.ScrollBarAsNeeded)
        self.file_scroll_area.setAlignment(QtCore.Qt.AlignLeading | QtCore.Qt.AlignTop)
        self.file_scroll_contents = QtWidgets.QWidget()
        self.file_scroll_contents.setObjectName("file_scroll_contents")
        # move the generated grid layout into the scrollable content widget
        ui.verticalLayout_19.removeItem(ui.gridLayout_file_select)
        self.file_scroll_contents.setLayout(ui.gridLayout_file_select)
        self.file_scroll_area.setWidget(self.file_scroll_contents)
        ui.verticalLayout_19.addWidget(self.file_scroll_area)

    def refreshFileCheckbox(self):
        """
        Rebuild the File {fid} checkboxes of compare mode.

        The whole section is hidden unless more than one file (fid) exists,
        every file is checked by default.
        """
        # drop the old checkboxes
        for cb in self.file_cb_dict.values():
            self._connectedCbs.discard(id(cb))
            self.ui.gridLayout_file_select.removeWidget(cb)
            cb.deleteLater()
        self.file_cb_dict = {}

        num_files = self.data_interface.num_files if self.data_interface else 0
        if num_files <= 1:
            self.ui.section_files.hide()
            self._updateSectionCounts()  # issue #69: the population changed
            return

        fileNames = self.data_interface.getFileNames()
        nrow = (num_files - 1) // self.CHECKBOX_PER_ROW + 1
        cbHeight = 0
        for fid in range(num_files):
            cb = QtWidgets.QCheckBox(self.file_scroll_contents)
            cb.setText(f"File {fid}")
            # show the file name on hover
            cb.setToolTip(f"[File {fid}] {fileNames[fid] if fid < len(fileNames) else '?'}")
            cb.setChecked(True)
            row = fid // self.CHECKBOX_PER_ROW
            col = fid % self.CHECKBOX_PER_ROW
            self.ui.gridLayout_file_select.addWidget(cb, row, col)
            self.file_cb_dict[fid] = cb
            if fid == num_files - 1:
                cbHeight = cb.sizeHint().height()
        # size the scrollable content to the full grid, but start with at most
        # MAX_VISIBLE_FILE_ROWS visible rows so a huge amount of files scrolls
        # instead of growing the section beyond the sidebar (fork(falbany))
        grid = self.ui.gridLayout_file_select
        self.file_scroll_contents.resize(grid.sizeHint())
        spacing = grid.spacing()
        fullHeight = nrow * cbHeight + max(0, nrow - 1) * spacing
        visibleRows = min(nrow, self.MAX_VISIBLE_FILE_ROWS)
        visibleHeight = visibleRows * cbHeight + max(0, visibleRows - 1) * spacing
        # fork(falbany): issue #69 — the section (CollapsibleSection) is what
        # hide()/show() target; the min/max-height budget below applies to its
        # CONTENT widget, so `fs` is the content for the height math only
        fs = self.ui.section_files.content()
        sa = self.file_scroll_area
        # reset any previous range, then measure the content chrome (layout
        # margins, spacing) around the scroll area at the default height
        fs.setMinimumHeight(0)
        fs.setMaximumHeight(16777215)
        sa.setMinimumHeight(0)
        sa.setMaximumHeight(16777215)
        sa.setFixedHeight(visibleHeight)
        self.ui.verticalLayout_19.invalidate()
        fs.updateGeometry()
        # fork(falbany): issue #69 Task 10 — the content sits inside the
        # section's card wrapper, which adds a fixed 2 x CARD_PADDING_PX
        # around it; the rest of the chrome is whatever the content layout
        # adds around the scroll area (its margins are 0, the frame NoFrame)
        chromeHeight = fs.sizeHint().height() - visibleHeight + 2 * CARD_PADDING_PX
        # allow the splitter to resize the Files section from one row up to
        # the full checkbox grid; the scroll area fills the extra height
        sa.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Expanding)
        sa.setMinimumHeight(cbHeight)
        sa.setMaximumHeight(fullHeight)
        self.ui.verticalLayout_19.invalidate()
        fs.setMinimumHeight(chromeHeight + cbHeight)
        fs.setMaximumHeight(chromeHeight + fullHeight)
        fs.setSizePolicy(QtWidgets.QSizePolicy.Preferred, QtWidgets.QSizePolicy.Preferred)
        # extra vertical space belongs to the Tests section above, not to the
        # Files section; default it to the capped number of visible rows
        sp = self.ui.Selection_splitter
        flexIndex = sp.indexOf(self.ui.section_tests)
        idx = sp.indexOf(self.ui.section_files)
        if flexIndex >= 0 and idx >= 0:
            sp.setStretchFactor(flexIndex, 1)
            sp.setStretchFactor(idx, 0)
        self.ui.section_files.show()
        self.ui.verticalLayout_19.invalidate()
        fs.updateGeometry()
        # the section wraps its content below the fixed 28 px header
        preferredHeight = HEADER_HEIGHT_PX + chromeHeight + visibleHeight
        # fork(falbany): issue #69 — remember the budget for the expansion
        # handler, but steal the size only while the section is EXPANDED: a
        # collapsed section shows just its header, so taking space here would
        # shrink the Tests section for invisible content and leave a blank
        # band under the header (the pinned default sizes must survive the
        # first load; _onFilesSectionCollapsed re-applies this on expansion)
        self._filesPreferredHeight = preferredHeight
        if not self.ui.section_files.isCollapsed():
            self._applyFilesPreferredHeight()
        # fork(falbany): issue #69 — the Files badge follows the population
        self._updateSectionCounts()

    def _applyFilesPreferredHeight(self):
        """Give the Files section its capped visible-rows preferred height,
        taken from the Tests section above (issue #202 budget; recomputed by
        every refreshFileCheckbox run and re-applied by the expansion handler
        when the section was collapsed during the refresh)."""
        if self._filesPreferredHeight <= 0:
            return
        sp = self.ui.Selection_splitter
        idx = sp.indexOf(self.ui.section_files)
        flexIndex = sp.indexOf(self.ui.section_tests)
        sizes = sp.sizes()
        if 0 <= idx < len(sizes):
            delta = self._filesPreferredHeight - sizes[idx]
            if delta and 0 <= flexIndex < len(sizes) and flexIndex != idx:
                sizes[idx] = self._filesPreferredHeight
                sizes[flexIndex] = max(0, sizes[flexIndex] - delta)
                sp.setSizes(sizes)

    def _onFilesSectionCollapsed(self, collapsed: bool):
        """fork(falbany) issue #69: expanding the Files section after a load
        applies its preferred height once — refreshFileCheckbox skipped the
        size steal while the section was collapsed (the default state).
        Collapsing changes nothing here: the splitter sizes stay as they are
        and the geometry rebalance is the collapse handler's own task."""
        if not collapsed:
            self._applyFilesPreferredHeight()

    def _buildTemperatureSelectionUI(self):
        """fork(falbany) issue #30: alias the Temperature Selection widgets.

        issue #69: the empty, hidden Temperatures section — grid included —
        is built by the UI file as the third CollapsibleSection of the
        Selection splitter, so no runtime widget creation (or splitter
        insert) happens here; this only sets the aliases that
        `refreshTemperatureCheckbox` and `getCheckedTemperatures` read."""
        self.temperature_selection = self.ui.section_temps
        self.gridLayout_temp_select = self.ui.gridLayout_temp_select

    def refreshTemperatureCheckbox(self):
        """
        fork(falbany) issue #30: rebuild the temperature checkboxes from the
        loaded database's resolved groups (Part-ID tags + MIR TST_TEMP).

        Every group is checked by default, groups sort ascending with the
        unresolved `T?` group last, and the whole section hides unless
        >= 2 groups resolve — single-temperature sessions stay untouched.
        """
        # drop the old checkboxes
        for cb in self.temp_cb_dict.values():
            self._connectedCbs.discard(id(cb))
            self.gridLayout_temp_select.removeWidget(cb)
            cb.deleteLater()
        self.temp_cb_dict = {}

        groups = self.data_interface.getTemperatureGroups() if self.data_interface else []
        if len(groups) < 2:
            self.temperature_selection.hide()
            self._updateSectionCounts()  # issue #69: the population changed
            return

        dut_counts = self.data_interface.getTemperatureGroupCounts()
        for index, temp in enumerate(groups):
            cb = QtWidgets.QCheckBox(self.temperature_selection)
            cb.setText(format_temperature_group(temp))
            # show the per-group DUT count on hover
            count = dut_counts.get(temp, 0)
            if temp is None:
                cb.setToolTip(self.tr("[T?] %d DUTs without a resolvable temperature") % count)
            else:
                cb.setToolTip(self.tr("[T%s°C] %d DUTs") % (format_temperature_label(temp), count))
            cb.setChecked(True)
            row = index // self.CHECKBOX_PER_ROW
            col = index % self.CHECKBOX_PER_ROW
            self.gridLayout_temp_select.addWidget(cb, row, col)
            self.temp_cb_dict[temp] = cb
        # fork(falbany): issue #69 — the section's content sizes naturally and
        # a collapsed section shows only its header, so the old group-box
        # height lock is gone (the count badge rides _updateSectionCounts)
        self.temperature_selection.show()
        self._updateSectionCounts()

    def getCheckedTemperatures(self) -> list | None:
        """The checked temperature groups (`None` members = the `T?` group),
        or None when the selection is inactive — box hidden (≤ 1 group) or
        no database. Used as the `checked_temps` contract of the
        exclusion/split data path (issue #30)."""
        if self.data_interface is None or not self.temp_cb_dict:
            return None
        checked = [temp for temp, cb in self.temp_cb_dict.items() if cb.isChecked()]
        return sorted(checked, key=temperature_sort_key)

    def _hasTemperatureFilter(self) -> bool:
        """Whether some temperature group is unchecked while the split is
        active (issue #30) — i.e. the temperature filter actually drops DUTs."""
        checked = self.getCheckedTemperatures()
        if checked is None:
            return False
        return len(checked) < len(self.temp_cb_dict)

    def refreshSiteCheckbox(self):
        """
        Rebuild the Site checkboxes to match the sites of the loaded database.
        """
        # remove checkboxes of sites that no longer exist
        for site in list(
            self.site_cb_dict.keys()
        ):  # avoid RuntimeError: dictionary changed size during iteration
            if site in self.availableSites:
                continue
            self.site_cb_dict.pop(site)
            row = 1 + site // self.CHECKBOX_PER_ROW
            col = site % self.CHECKBOX_PER_ROW
            cb_layout = self.ui.gridLayout_site_select.itemAtPosition(row, col)
            if cb_layout is not None:
                cb = cb_layout.widget()
                self._connectedCbs.discard(id(cb))
                cb.deleteLater()
                self.ui.gridLayout_site_select.removeItem(cb_layout)

        # add & enable checkboxes for each site
        for siteNum in self.availableSites:
            if siteNum in self.site_cb_dict:
                # skip if already have a checkbox for this site
                continue
            siteName = f"Site {siteNum:d}"
            cb = QtWidgets.QCheckBox(self.ui.site_selection_contents)
            cb.setObjectName(siteName)
            cb.setText(siteName)
            row = 1 + siteNum // self.CHECKBOX_PER_ROW
            col = siteNum % self.CHECKBOX_PER_ROW
            self.ui.gridLayout_site_select.addWidget(cb, row, col)
            self.site_cb_dict[siteNum] = cb
        # fork(falbany): issue #69 — the Sites badge follows the population
        # (refreshHeadCheckbox also rides this with the Heads badge)
        self._updateSectionCounts()

    def refreshHeadCheckbox(self):
        """
        Rebuild the Test Head checkboxes to match the heads of the loaded database.
        """
        # remove checkboxes of heads that no longer exist
        for headnum in list(
            self.head_cb_dict.keys()
        ):  # avoid RuntimeError: dictionary changed size during iteration
            if headnum in self.availableHeads:
                continue
            self.head_cb_dict.pop(headnum)
            row = headnum // self.CHECKBOX_PER_ROW
            col = headnum % self.CHECKBOX_PER_ROW
            cb_layout = self.ui.gridLayout_head_select.itemAtPosition(row, col)
            if cb_layout is not None:
                cb = cb_layout.widget()
                self._connectedCbs.discard(id(cb))
                cb.deleteLater()
                self.ui.gridLayout_head_select.removeItem(cb_layout)

        # add & enable checkboxes for each head
        for headnum in self.availableHeads:
            if headnum in self.head_cb_dict:
                continue
            headName = f"Head {headnum:d}"
            # fork(falbany): issue #69 — the old head_selection_tab died with
            # the inner tab widget; the grid reparents into its section
            # (Task 12: the Heads section, split from Sites & Heads)
            cb = QtWidgets.QCheckBox(self.ui.section_heads)
            cb.setObjectName(headName)
            cb.setText(headName)
            cb.setChecked(True)
            row = headnum // self.CHECKBOX_PER_ROW
            col = headnum % self.CHECKBOX_PER_ROW
            self.ui.gridLayout_head_select.addWidget(cb, row, col)
            self.head_cb_dict[headnum] = cb
        # fork(falbany): issue #69 — the Heads badge follows the population
        # (refreshSiteCheckbox also rides this with the Sites badge)
        self._updateSectionCounts()

    def getCheckedFiles(self) -> list:
        """
        Return the checked file ids. An empty list means the user unchecked
        every file, `None` is never returned so that "no selection yet" is
        not mistaken for "read all files".
        """
        if not self.file_cb_dict:
            # no compare mode, the only file (if any) is selected
            return list(range(self.data_interface.num_files)) if self.data_interface else []
        return sorted(fid for fid, cb in self.file_cb_dict.items() if cb.isChecked())

    def refreshWaferList(self):
        """
        Keep only the wafers belonging to the checked files in the wafer
        selection list, the stacked wafer map entry is always kept.

        The previously selected wafers are restored when they are still listed.
        """
        if self.data_interface is None:
            return
        selectedBefore = set()
        for index in self.selModel_wafer.selectedIndexes():
            data = index.data()
            if isinstance(data, str):
                selectedBefore.add(data)
        checkedFiles = set(self.getCheckedFiles())
        # issue #20: filter to the checked files AND synthesize one
        # "{WAFER_ID} (Merged)" entry per real WAFER_ID spanning 2+ checked
        # files (stacked entry always kept; the entry set is recomputed on
        # every refresh because it depends on the checked files)
        waferList = waferListWithMerged(self.completeWaferList, checkedFiles)
        # block the selection signals so that onSelect runs once, after the
        # selection is restored
        with QtCore.QSignalBlocker(self.selModel_wafer):
            self.updateModelContent(self.sim_list_wafer, waferList)
            # restore the selection for wafers that are still in the list
            if selectedBefore:
                for row in range(self.sim_list_wafer.rowCount()):
                    item = self.sim_list_wafer.item(row)
                    if item is not None and item.text() in selectedBefore:
                        proxyIndex = self.proxyModel_list_wafer.mapFromSource(
                            self.sim_list_wafer.index(row, 0)
                        )
                        if proxyIndex.isValid():
                            self.selModel_wafer.select(
                                proxyIndex, QtCore.QItemSelectionModel.SelectionFlag.Select  # pylint: disable=no-member
                            )
        # fork(falbany): issue #69 — the Wafers badge follows the wafer list
        self._updateSectionCounts()

    def updateModelContent(self, model, newList):
        # clear first
        model.clear()

        for data in newList:
            model.appendRow(QtGui.QStandardItem(data))

    def getSupersedeMode(self) -> SupersedeMode:
        if self.ui.supersedeLatest_rb.isChecked():
            return SupersedeMode.LATEST_ONLY
        if self.ui.supersedeKeepAll_rb.isChecked():
            return SupersedeMode.KEEP_ALL
        return SupersedeMode.DEFAULT

    def isLatestOnly(self) -> bool:
        return self.getSupersedeMode() == SupersedeMode.LATEST_ONLY

    def isKeepAllRuns(self) -> bool:
        return self.getSupersedeMode() == SupersedeMode.KEEP_ALL

    def isMatchWaferXY(self) -> bool:
        return self.ui.matchWaferXY_cb.isEnabled() and self.ui.matchWaferXY_cb.isChecked()

    def getResultMode(self) -> ResultMode:
        """Pass/Fail result filter selected in the DUT Selection tab (issue #210)."""
        if self.ui.resultPass_rb.isChecked():
            return ResultMode.PASS_ONLY
        if self.ui.resultFail_rb.isChecked():
            return ResultMode.FAIL_ONLY
        return ResultMode.ALL

    def isExcludeAborted(self) -> bool:
        """Whether the Exclude Aborted checkbox (issue #210) is checked."""
        return self.ui.excludeAborted_cb.isChecked()

    def _hasResultFilter(self) -> bool:
        """Whether any Pass/Fail/Aborted filter is active in the DUT Selection tab."""
        return self.getResultMode() != ResultMode.ALL or self.isExcludeAborted()

    def _dutBadgeCounts(self) -> tuple[int, int]:
        """(displayed, total) device counts for the Devices section badge
        (issue #69 Task 13). Total = the checked files' devices (the same
        fid basis `_activeDutExclusion` uses, so the numbers match what the
        views show); displayed = total minus the union of the active
        exclusion sets while any filter is active, else total; nothing
        loaded → (0, 0)."""
        di = self.data_interface
        if di is None:
            return (0, 0)
        total = di.getDutTotal(self.getCheckedFiles())
        excl = self._activeDutExclusion()
        if excl is None:
            return (total, total)
        hidden = sum(len(duts) for duts in excl.values())
        return (max(total - hidden, 0), total)

    def _syncDutSelectionWidgets(self):
        has_wafer = self.data_interface is None or self.data_interface.containsWafer
        self.ui.matchWaferXY_cb.setEnabled(self.isLatestOnly() and has_wafer)
        self._updateExcludedDutsBadge()
        # fork(falbany): issue #69 — the DUT section header badge. Task 13
        # (user rulings 2026-12-23, superseding the Task 6b "n of 4" /
        # "N excl" forms): displayed devices over total devices for the
        # checked files while ANY filter hides devices — supersede mode,
        # result filter, exclude-aborted, temperature split, manual
        # exclusions, exactly `_activeDutExclusion`'s inputs; the plain
        # total when nothing is hidden (setCount — the same rendering path
        # as the other sections' totals); nothing loaded hides the pill.
        # The in-section "Excluded: N" label + Reset above stay untouched.
        displayed, total = self._dutBadgeCounts()
        if displayed < total:
            self.ui.section_dut.setBadge(self.tr("%d of %d") % (displayed, total))
        else:
            self.ui.section_dut.setBadge(None)
            self.ui.section_dut.setCount(total or None)

    def _updateExcludedDutsBadge(self) -> int:
        """Show the `Excluded: N` badge + Reset only when manual exclusions
        exist; return the exclusion count (the Task 13 header badge reads
        `_dutBadgeCounts` instead — the chip stays independent)."""
        di = self.data_interface
        manual = di.getManualDutExclusions() if di is not None else {}
        count = sum(len(duts) for duts in manual.values())
        hasExclusion = count > 0
        self.ui.excludedDuts_lbl.setVisible(hasExclusion)
        self.ui.excludedReset_btn.setVisible(hasExclusion)
        if hasExclusion:
            self.ui.excludedDuts_lbl.setText(self.tr("Excluded: %d") % count)
            self.ui.excludedDuts_lbl.setToolTip(self._buildExcludedDutsTooltip())
        return count

    def _buildExcludedDutsTooltip(self, limit: int = 30) -> str:
        """List the manually excluded DUTs (capped) for the badge tooltip."""
        details = self.data_interface.getManualDutExclusionDetails()
        lines = [self.tr("File %d: %s") % (fid, label) for fid, _dut, label in details[:limit]]
        remaining = len(details) - len(lines)
        if remaining > 0:
            lines.append(self.tr("… and %d more") % remaining)
        lines.append(self.tr("These DUTs are hidden in every view. Click Reset to restore them."))
        return "\n".join(lines)

    def _updateSectionCounts(self):
        """fork(falbany) issue #69: single source of truth for the section
        header count badges (see the design's Panel-structure table).

        Task 6b (user ruling 2026-12-22): the Files, Temperatures, Sites
        and Heads badges show the SELECTED count in the search bar's
        "n of m" form while anything is selected and fall back to the
        plain population total when nothing is (the Task 6 look). The
        Tests/Wafers badge keeps the plain total — the search row owns the
        test list's "n of m". A zero population renders as
        `setCount(None)` so no "0" badge shows. The first section's title
        follows the Wafer tab (the same `ui.tabControl` check `onSelect`
        uses): its list swaps to the wafer model there, so the header
        reads "Wafers N" instead of "Tests N"."""
        ui = self.ui
        if ui.tabControl.currentIndex() == tab.Wafer:
            ui.section_tests.setTitle(self.tr("Wafers"))
            tests = self.sim_list_wafer.rowCount()
        else:
            ui.section_tests.setTitle(self.tr("Tests"))
            tests = self.sim_list.rowCount()
        ui.section_tests.setCount(tests or None)
        # Task 6b: selected counts for the checkbox populations — "n of m"
        # while anything is selected, the plain total when nothing is
        # (Task 12: Sites and Heads badge independently)
        for section, cb_dicts in (
            (ui.section_files, (self.file_cb_dict,)),
            (ui.section_temps, (self.temp_cb_dict,)),
            (ui.section_sites, (self.site_cb_dict,)),
            (ui.section_heads, (self.head_cb_dict,)),
        ):
            total = sum(len(cb_dict) for cb_dict in cb_dicts)
            selected = sum(
                1 for cb_dict in cb_dicts for cb in cb_dict.values() if cb.isChecked()
            )
            if selected:
                section.setBadge(self.tr("%d of %d") % (selected, total))
            else:
                section.setBadge(None)
                section.setCount(total or None)

    def _retranslateFiltersPanel(self) -> None:
        """fork(falbany) issue #69: re-set every Filters-panel string through
        ``tr()`` on a language change — the six sections, the two grid
        sub-labels and the search placeholder are code-built, so
        ``ui.retranslateUi`` never touches them. The Tests/Wafers title is
        re-derived through the same ``ui.tabControl`` check
        ``_updateSectionCounts`` uses (never cached — a language switch can
        land on either tab). The badges re-render through
        ``_updateSectionCounts()`` (the "n of m" formats) and
        ``_syncDutSelectionWidgets()`` (the DUT pill's displayed/total
        counts and the "Excluded: %d" label), the search count through
        ``_updateSearchCount()``, and the Ctrl+F action's tooltip is
        rebuilt here."""
        ui = self.ui
        if ui.tabControl.currentIndex() == tab.Wafer:
            ui.section_tests.setTitle(self.tr("Wafers"))
        else:
            ui.section_tests.setTitle(self.tr("Tests"))
        ui.section_files.setTitle(self.tr("Files"))
        ui.section_temps.setTitle(self.tr("Temperatures"))
        ui.section_sites.setTitle(self.tr("Sites"))
        ui.section_heads.setTitle(self.tr("Heads"))
        ui.section_dut.setTitle(self.tr("Devices"))
        ui.supersede_lbl.setText(self.tr("SUPERSEDE"))
        ui.result_lbl.setText(self.tr("RESULT"))
        ui.SearchBox.setPlaceholderText(self.tr("Search tests…"))
        # badge text formats re-render for the new language (Task 6 counts)
        self._updateSectionCounts()
        # Task 12 review: the DUT pill and the search count are tr()-built
        # too — a language switch must not leave them stale
        self._syncDutSelectionWidgets()
        self._updateSearchCount()
        # the Ctrl+F action is built in __init__ only (holder tests may run
        # without it) — rebuild its tooltip for the new language
        action = getattr(self, "_searchFocusAction", None)
        if action is not None:
            nativeShortcut = QtGui.QKeySequence(SEARCH_FOCUS_SHORTCUT).toString(
                QtGui.QKeySequence.NativeText
            )
            action.setToolTip(f"{self.tr('Focus the test search')} ({nativeShortcut})")

    def _updateSearchCount(self) -> None:
        """fork(falbany) issue #69: the search row's live "n of m" label —
        proxy rows vs source rows. This is the ONLY filtered count in the
        panel (the section badges are totals). The label shows exactly while
        the field has text; a zero-match search keeps it visible as "0 of N"
        (the user must see why the list went blank — plan Review Focus
        item 3), clearing the field restores the list and hides it."""
        if not self.ui.SearchBox.text():
            self.ui.searchCount_lbl.setVisible(False)
            return
        self.ui.searchCount_lbl.setText(
            self.tr("%d of %d")
            % (self.proxyModel_list.rowCount(), self.sim_list.rowCount())
        )
        self.ui.searchCount_lbl.setVisible(True)

    def _focusTestSearch(self) -> None:
        """fork(falbany) issue #69: the Ctrl+F slot (SEARCH_FOCUS_SHORTCUT).
        Focus is never a silent no-op (plan Review Focus item 4): re-show the
        Filters dock when it is hidden, expand the Tests section when it is
        collapsed, then focus and select the field."""
        dock = self.workspace.selection_dock
        if dock.isHidden():
            dock.show()
            # Task 7 review: a floated dock re-shows as an inactive panel,
            # so the setFocus() below would defer until the user activates
            # it — raise it (and activate the window while floating) so
            # focus lands immediately
            dock.raise_()
            if dock.isFloating():
                dock.activateWindow()
        if self.ui.section_tests.isCollapsed():
            self.ui.section_tests.setCollapsed(False)
        self.ui.SearchBox.setFocus()
        self.ui.SearchBox.selectAll()

    def toggleSite(self, on=True):
        self.ui.All.setChecked(on)
        for _, cb in self.site_cb_dict.items():
            cb.setChecked(on)
        self.onSelect()

    def toggleHeads(self, on=True):
        """Task 12: the Heads section's own All row — a pure UI mirror of
        ``toggleSite`` over the head checkboxes (the site -1 semantic stays
        on the Sites row's All)."""
        self.ui.allHeads_cb.setChecked(on)
        for _, cb in self.head_cb_dict.items():
            cb.setChecked(on)
        self.onSelect()

    def getCheckedHeads(self) -> list:
        checkedHeads = []

        for head_num, cb in self.head_cb_dict.items():
            if cb.isChecked():
                checkedHeads.append(head_num)

        return sorted(checkedHeads)

    def getCheckedSites(self) -> list:
        checkedSites = []

        if self.ui.All.isChecked():
            # site number of All == -1
            checkedSites.append(-1)

        for site_num, cb in self.site_cb_dict.items():
            if cb.isChecked():
                checkedSites.append(site_num)

        return sorted(checkedSites)

    def getSelectedTests(self) -> list:
        """return list of tuple(test number, pmr, test name), for non-MPR, pmr is set to 0"""
        selectedIndex = None
        testList = []

        if self.ui.tabControl.currentIndex() == tab.Wafer:
            inWaferTab = True
            selectedIndex = self.selModel_wafer.selection().indexes()
        else:
            inWaferTab = False
            selectedIndex = self.selModel.selection().indexes()

        if selectedIndex:
            for ind in selectedIndex:
                tnTuple = parseTestString(ind.data(), inWaferTab)
                testList.append(tnTuple)
            testList.sort()

        return testList

    def refreshTestList(self):
        if self.data_interface is None:
            return

        self.updateModelContent(self.sim_list, self._sortedTestList())
        # issue #54: keep the correlation "B" picker in sync with the list
        self.refreshCorrelationCombo()
        # fork(falbany) issue #69 (Task 7 review): a reload under an active
        # filter (file load, live Part-ID regex change) resets sim_list — the
        # proxy re-filters on the reset, but the n-of-m label only re-rendered
        # from the SearchBox textChanged signal, so it kept the previous
        # population's count until the next keystroke
        self._updateSearchCount()

    def _sortedTestList(self) -> list:
        """Shared ordering for the TestList model and the correlation
        "B" picker (Number/Name/unsorted, per the sort_tlist setting)."""
        testSortMethod = getSetting().gen.sort_tlist
        if testSortMethod == "Number":
            return sorted(self.completeTestList, key=lambda x: parseTestString(x)[0])
        if testSortMethod == "Name":
            return sorted(self.completeTestList, key=lambda x: x.split("\t")[-1])
        return self.completeTestList

    def refreshCorrelationCombo(self):
        """issue #54: the B picker offers every test in the database,
        ordered like the TestList; keep the current choice when it
        survives the refresh."""
        if self.data_interface is None:
            return
        current = self.correlationTestBCombo.currentData()
        self.correlationTestBCombo.blockSignals(True)
        self.correlationTestBCombo.clear()
        # display replaces the raw tabs (QListView expands tab stops into
        # a screen-wide popup) but keeps the original string as item data
        # so parseTestString keeps working
        for s in self._sortedTestList():
            self.correlationTestBCombo.addItem(s.replace("\t", "   "), s)
        idx = self.correlationTestBCombo.findData(current)
        if idx >= 0:
            self.correlationTestBCombo.setCurrentIndex(idx)
        self.correlationTestBCombo.blockSignals(False)

    def _buildCorrelationPickerUI(self):
        """issue #54: the TestList stays ACTIVE on Correlate and selects
        the "A" tests (X axis); this bar picks the single "B" test
        (Y axis) and the overlay toggles. Built dynamically like the
        temperature selection box — the generated correlation_tab only
        carries the chart scroll area."""
        row = QtWidgets.QHBoxLayout()
        # anchored popup: opens over the field, clamped inside the window
        self.correlationTestBCombo = AnchoredComboBox(self.ui.correlation_tab)
        self.correlationIdentityCb = QtWidgets.QCheckBox(
            self.tr("y = x line"), self.ui.correlation_tab
        )
        self.correlationIdentityCb.setChecked(True)
        self.correlationFitCb = QtWidgets.QCheckBox(self.tr("fit line"), self.ui.correlation_tab)
        self.correlationFitCb.setChecked(True)
        row.addWidget(QtWidgets.QLabel(self.tr("Test B (Y):"), self.ui.correlation_tab))
        row.addWidget(self.correlationTestBCombo)
        row.addSpacing(12)
        row.addWidget(self.correlationIdentityCb)
        row.addWidget(self.correlationFitCb)
        row.addStretch(1)
        self.ui.verticalLayout_23.insertLayout(0, row)

    def _setCorrelationTabVisible(self, visible: bool):
        """issue #54 enablement switch for the Correlate tab."""
        self.ui.tabControl.setTabVisible(tab.Correlate, visible)

    def _onCorrelationPickerChanged(self):
        """issue #54: picker state changed — the same rebuild path the
        head/site/file checkboxes take (updateTabContent reads the
        current tab and the picker state)."""
        if self.data_interface is None:
            return
        self.updateTabContent()
