"""StatsPanelMixin — the Test Statistics dock content (window split, issue #81).

File-level pylint policy (ruled 2026-12-28): the methods here moved verbatim
from MyWindow and carry its structural findings; the decomposition pass
(genPlot/onSelect/stats) retires these disables.
"""
# pylint: disable=too-many-public-methods,too-many-branches,too-many-statements,missing-function-docstring

import numpy as np
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QHeaderView

from deps.customizedQtClass import StatsCpkDelegate, StatsIdentityDelegate
from deps.panel.stats_toolbar import StatsToolbarController, bw_bare_table
from deps.SharedSrc import getSetting, parseTestString, tab

# issue #70: data columns that right-align and sort numerically, matched by
# untranslated header NAME (MPR/FTR insertions shift indexes, never names)
NUMERIC_DATA_COLS = frozenset(
    ["Low Limit", "High Limit", "Fail Num", "Cp", "Cpk", "Average", "Median", "St. Dev.", "Min", "Max"]
)


class StatsPanelMixin:
    """The Test Statistics dock content, moved verbatim from MyWindow (issue
    #81): updateStatTableContent renders the statistics table for the active
    tab (Info/Trend/Histo/PPQQ via tmodel, Correlate/Bin/Wafer via bwmodel),
    and isTestFail/clearTestItemBG serve the stats rendering's pass/fail/cpk
    marker and its cpk-threshold reset. Reads host state MyWindow still owns
    (ui, data_interface, tmodel, bwmodel, sim_list, tr, the
    getChecked*/isKeepAllRuns selection helpers, the _active*Exclusion
    filters, and the _correlationStatsRows cache the Correlate tab fills).
    Issue #70 adds the per-tab stats-table treatment: identity + chip
    delegates, a sortable header with persisted sort, the hidden-column
    map, toolbar title/badge and the button enablement matrix."""

    # issue #70: last user stats sort (view column, order) — survives tab
    # switches and refills; class-level defaults keep duck-typed hosts honest
    _stats_sort = None
    _applying_sort = False
    _sort_wired = False
    _chip_cols: "list[int]" = []
    _identity_delegate = None
    _chip_delegates: "dict[int, StatsCpkDelegate]" = {}

    def _clearStatsColumnDelegates(self):
        """Reset the per-column delegates the stats branch installed (their
        columns shift with every MPR/FTR header set and they must never
        leak onto the bwmodel tabs). The Python references are dropped too —
        Qt does not own these delegates (StyleDelegateForTable_List never
        parents them), so sip deletes them once the last reference dies."""
        table = self.ui.dataTable
        table.setItemDelegateForColumn(0, None)
        for col in self._chip_cols:
            table.setItemDelegateForColumn(col, None)
        self._chip_cols = []
        self._identity_delegate = None
        self._chip_delegates = {}

    def _onSortIndicatorChanged(self, column: int, order):
        """Capture the last USER sort (the _applying_sort guard skips the
        programmatic re-apply)."""
        if self._applying_sort:
            return
        self._stats_sort = (int(column), order)

    def _renderStatsTab(self, HHeader: "list[str]"):
        """issue #70: the shared stats-tab treatment — numeric columns,
        identity + chip delegates, sortable header with the persisted sort,
        hidden columns, density rows and toolbar refresh."""
        table = self.ui.dataTable
        horizontalHeader = table.horizontalHeader()
        verticalHeader = table.verticalHeader()

        self.tmodel.setNumericColumns(
            {HHeader.index(name) for name in NUMERIC_DATA_COLS if name in HHeader}
        )
        self._clearStatsColumnDelegates()
        # keep Python references — the view does not own these delegates and
        # an unreferenced one is deleted by sip mid-layout (segfault source)
        self._identity_delegate = StatsIdentityDelegate(
            table, left_inset=StatsToolbarController.RAIL_WIDTH
        )
        table.setItemDelegateForColumn(0, self._identity_delegate)
        self._chip_cols = [HHeader.index("Cp") + 1, HHeader.index("Cpk") + 1]
        for col in self._chip_cols:
            delegate = StatsCpkDelegate(table)
            self._chip_delegates[col] = delegate
            table.setItemDelegateForColumn(col, delegate)

        if not self._sort_wired:
            self._sort_wired = True
            horizontalHeader.sortIndicatorChanged.connect(self._onSortIndicatorChanged)
        table.setSortingEnabled(True)
        self._applying_sort = True
        try:
            if self._stats_sort is not None and self._stats_sort[0] < self.tmodel.columnCount():
                col, order = self._stats_sort
                self.tmodel.sort(col, order)
                horizontalHeader.setSortIndicator(col, order)
            else:
                horizontalHeader.setSortIndicator(-1, Qt.SortOrder.AscendingOrder)
        finally:
            self._applying_sort = False

        verticalHeader.setVisible(False)
        verticalHeader.setDefaultSectionSize(self.stats_toolbar_ctl.row_height())
        verticalHeader.setDefaultAlignment(Qt.AlignmentFlag.AlignCenter)  # pylint: disable=no-member
        # E ruling: the rail belongs to the row-dense stats table only — on
        # the sparse bwmodel tabs it reads as a grey stripe down dead space
        self.stats_toolbar_ctl.rail.setVisible(True)
        # review wave I-3: the grid belongs to the stats tabs only — the
        # delegates draw the hairlines there; bwmodel tabs keep Qt's grid
        table.setShowGrid(False)

        self.stats_toolbar_ctl.setRowCount(self.tmodel.rowCount())
        self.stats_toolbar_ctl.seed_default_hidden([self.tr("Test Name")])
        self.stats_toolbar_ctl.rebuildColumnMenu()
        self.stats_toolbar_ctl.apply_hidden_map()
        self.stats_toolbar_ctl.setButtonsEnabled(True, True)

    def _renderBwmodelTab(self, chooser: bool, density: bool):
        """v2 ruling (issue #70): the shared bwmodel-tab treatment — the
        SAME stats language as the stats tabs: identity column 0 under the
        rail, hidden vertical header, hairlines (grid off), unified
        density rows, no sorting, chooser/density per tab."""
        table = self.ui.dataTable
        self._clearStatsColumnDelegates()
        table.setSortingEnabled(False)
        table.setShowGrid(False)
        # clearing the caret also emits sortIndicatorChanged — keep it from
        # clobbering the stored stats sort
        self._applying_sort = True
        try:
            table.horizontalHeader().setSortIndicator(-1, Qt.SortOrder.AscendingOrder)
        finally:
            self._applying_sort = False
        verticalHeader = table.verticalHeader()
        verticalHeader.setVisible(False)  # identity column replaces it
        verticalHeader.setDefaultSectionSize(self.stats_toolbar_ctl.row_height())
        verticalHeader.setDefaultAlignment(Qt.AlignmentFlag.AlignCenter)  # pylint: disable=no-member
        self._identity_delegate = StatsIdentityDelegate(
            table, left_inset=StatsToolbarController.RAIL_WIDTH
        )
        table.setItemDelegateForColumn(0, self._identity_delegate)
        self.stats_toolbar_ctl.rail.setVisible(True)
        self.stats_toolbar_ctl.setRowCount(self.bwmodel.rowCount())
        self.stats_toolbar_ctl.rebuildColumnMenu()
        self.stats_toolbar_ctl.apply_hidden_map()
        self.stats_toolbar_ctl.setButtonsEnabled(chooser, density)

    def updateStatTableContent(self):
        if self.data_interface is None:
            return

        tabType = self.ui.tabControl.currentIndex()
        selTests = self.getSelectedTests()
        selFiles = self.getCheckedFiles()
        excl = self._activeDutExclusion(selFiles)
        resExcl = self._activeResultExclusion(selFiles)
        manExcl = self._activeManualExclusion(selFiles)
        keepAll = self.isKeepAllRuns()
        horizontalHeader = self.ui.dataTable.horizontalHeader()
        settings = getSetting()

        if tabType in [tab.Info, tab.Trend, tab.Histo, tab.PPQQ]:
            # get data
            # issue #30: rows split per (file, temperature) on the
            # Info/Trend/Histo tabs; PPQQ stays whole-population (legacy)
            stat_temps = (
                self.getCheckedTemperatures()
                if tabType != tab.PPQQ and self.data_interface.hasTemperatureSplit()
                else None
            )
            d = self.data_interface.getTestStatistics(
                selTests,
                self.getCheckedHeads(),
                self.getCheckedSites(),
                selFiles,
                dut_exclusion=excl,
                include_superseded=keepAll,
                select_temps=stat_temps,
            )
            HHeader = d["HHeader"]
            indexOfFail = HHeader.index("Fail Num")

            self.tmodel.setContent(d["Rows"])
            self.tmodel.setColumnCount(len(HHeader))
            self.tmodel.setFailIndex(indexOfFail)
            self.tmodel.setHHeader(list(map(self.tr, HHeader)))
            self.tmodel.setVHeader(d["VHeader"])

            horizontalHeader.setVisible(True)

            # activate test statistc model
            self.ui.dataTable.setModel(self.tmodel)
            self.tmodel.layoutChanged.emit()
            # issue #70: identity + chips + sortable header + toolbar
            self._renderStatsTab(HHeader)

        elif tabType == tab.Correlate:
            # issue #54: one row per built pair — n, Pearson r,
            # Spearman rho, slope, intercept; NaN renders as an em-dash
            # (degenerate pair: constant test or n < 2)
            rows = getattr(self, "_correlationStatsRows", [])
            ffmt = settings.getFloatFormat()

            def _fmt(v):
                return "—" if v is None or np.isnan(v) else ffmt % v

            grid = []
            vheader = []
            for label, stats in rows:
                vheader.append(label)
                grid.append(
                    [
                        (str(stats.n), -1, False),
                        (_fmt(stats.pearson), -1, False),
                        (_fmt(stats.spearman), -1, False),
                        (_fmt(stats.slope), -1, False),
                        (_fmt(stats.intercept), -1, False),
                    ]
                )
            if grid:
                self.bwmodel.setContent(grid)
                self.bwmodel.setColumnCount(5)
                self.bwmodel.setHHeader(
                    [self.tr("Test A")]
                    + [
                        self.tr("n"),
                        self.tr("Pearson r"),
                        self.tr("Spearman ρ"),
                        self.tr("slope"),
                        self.tr("intercept"),
                    ]
                )
            else:
                # no pairs built — show an empty table, never stale stats
                self.bwmodel.setContent([])
                self.bwmodel.setColumnCount(0)
                self.bwmodel.setHHeader([])
            self.bwmodel.setVHeader(vheader)
            self.bwmodel.setColorDict(settings.color.hbin_colors, settings.color.sbin_colors)
            horizontalHeader.setVisible(True)
            # activate bin wafer model
            self.ui.dataTable.setModel(self.bwmodel)
            self.bwmodel.layoutChanged.emit()
            # v2 ruling: correlation joins the unified treatment
            self._renderBwmodelTab(chooser=True, density=True)

        else:
            if tabType == tab.Bin:
                d = self.data_interface.getBinStatistics(
                    self.getCheckedHeads(),
                    self.getCheckedSites(),
                    selFiles,
                    dut_exclusion=excl,
                    include_superseded=keepAll,
                    result_dropped=resExcl,
                    manual_dropped=manExcl,
                    # issue #30: rows split per (file, temperature)
                    select_temps=self.getCheckedTemperatures(),
                )
            else:
                # wafer tab
                d = self.data_interface.getWaferStatistics(
                    selTests,
                    self.getCheckedSites(),
                    dut_exclusion=excl,
                    include_superseded=keepAll,
                    result_dropped=resExcl,
                    manual_dropped=manExcl,
                )
            headers = d["HHeader"]
            _tips, bare_rows = bw_bare_table(d["Rows"], headers)[1:]
            identity_label = "Bin" if tabType == tab.Bin else "Wafer"
            self.bwmodel.setContent(bare_rows)
            self.bwmodel.setColumnCount(len(headers))
            self.bwmodel.setHHeader([identity_label] + headers)
            self.bwmodel.setHeaderTips([""] + d.get("HHeaderTips", [""] * len(headers)))
            self.bwmodel.setVHeader(d["VHeader"])
            self.bwmodel.setColorDict(settings.color.hbin_colors, settings.color.sbin_colors)

            horizontalHeader.setVisible(True)

            # activate bin wafer model
            self.ui.dataTable.setModel(self.bwmodel)
            self.bwmodel.layoutChanged.emit()
            # v2 ruling: bin/wafer join the unified treatment
            self._renderBwmodelTab(chooser=True, density=True)

        # user report: columns were locked — ResizeToContents re-ran on every
        # refresh. Auto-size ONCE per column-set change, then hand control
        # back: Interactive keeps the user's drags across refills.
        if horizontalHeader.count() != getattr(self, "_autosized_col_count", -1):
            horizontalHeader.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)  # pylint: disable=no-member
            horizontalHeader.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)  # pylint: disable=no-member
            self._autosized_col_count = horizontalHeader.count()
            # identity column floor (user report): contents sizing reads the
            # short first line and elides the name immediately
            tmodel = getattr(self, "tmodel", None)
            if tmodel is not None and getattr(tmodel, "has_identity", False):
                width = horizontalHeader.sectionSize(0)
                if width < StatsToolbarController.MIN_IDENTITY_WIDTH:
                    horizontalHeader.resizeSection(0, StatsToolbarController.MIN_IDENTITY_WIDTH)
        # set min size to avoid "compressed" cells
        horizontalHeader.setMinimumSectionSize(80)
        # copy/export act on the selection — setModel recreates the
        # selection model, so reconnect + refresh the enablement each time
        selection = self.ui.dataTable.selectionModel()
        if selection is not None:
            selection.selectionChanged.connect(  # pylint: disable=no-member
                lambda *_: self.stats_toolbar_ctl.updateCopyExportEnabled()
            )
        self.stats_toolbar_ctl.updateCopyExportEnabled()

    def isTestFail(self, selected_string: str) -> str:
        testTuple = parseTestString(selected_string, False)
        selFiles = self.getCheckedFiles()
        excl = self._activeDutExclusion(selFiles)
        keepAll = self.isKeepAllRuns()
        testPass = self.data_interface.checkTestPassFail(
            testTuple, selectFiles=selFiles, dut_exclusion=excl, include_superseded=keepAll
        )
        settings = getSetting()

        if testPass:
            # if user do not need to check Cpk, return to caller
            if not settings.gen.check_cpk:
                return "Pass"
        else:
            return "Fail"

        # check if cpk is lower than the threshold
        # issue #30: when the temperature split is active the list covers
        # every (fid, head, site, temperature) — the marker fires when ANY
        # temperature's Cpk is low, never because of a mixed distribution
        cpkList = self.data_interface.getTestCpkList(
            testTuple,
            selectFiles=selFiles,
            dut_exclusion=excl,
            include_superseded=keepAll,
            select_temps=self.getCheckedTemperatures(),
        )
        for cpk in cpkList:
            # check cpk only if it's valid
            if not np.isnan(cpk) and cpk < settings.gen.cpk_thrsh:
                return "cpkFail"

        return "Pass"

    def clearTestItemBG(self):
        # reset test item background color when cpk threshold is reset
        for i in range(self.sim_list.rowCount()):
            qitem = self.sim_list.item(i)
            qitem.setData(None, Qt.ItemDataRole.ForegroundRole)  # pylint: disable=no-member
            qitem.setData(None, Qt.ItemDataRole.BackgroundRole)  # pylint: disable=no-member
