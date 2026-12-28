"""StatsPanelMixin — the Test Statistics dock content (window split, issue #81).

File-level pylint policy (ruled 2026-12-28): the methods here moved verbatim
from MyWindow and carry its structural findings; the decomposition pass
(genPlot/onSelect/stats) retires these disables.
"""
# pylint: disable=too-many-public-methods,too-many-branches,too-many-statements,missing-function-docstring

import numpy as np
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QHeaderView

from deps.SharedSrc import getSetting, parseTestString, tab


class StatsPanelMixin:
    """The Test Statistics dock content, moved verbatim from MyWindow (issue
    #81): updateStatTableContent renders the statistics table for the active
    tab (Info/Trend/Histo/PPQQ via tmodel, Correlate/Bin/Wafer via bwmodel),
    and isTestFail/clearTestItemBG serve the stats rendering's pass/fail/cpk
    marker and its cpk-threshold reset. Reads host state MyWindow still owns
    (ui, data_interface, tmodel, bwmodel, sim_list, tr, the
    getChecked*/isKeepAllRuns selection helpers, the _active*Exclusion
    filters, and the _correlationStatsRows cache the Correlate tab fills)."""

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
        verticalHeader = self.ui.dataTable.verticalHeader()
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
            indexOfCpk = HHeader.index("Cpk")

            self.tmodel.setContent(d["Rows"])
            self.tmodel.setColumnCount(len(HHeader))
            self.tmodel.setFailCpkIndex(indexOfFail, indexOfCpk)
            self.tmodel.setCpkThreshold(settings.gen.cpk_thrsh)
            self.tmodel.setHHeader(list(map(self.tr, HHeader)))
            self.tmodel.setVHeader(d["VHeader"])

            horizontalHeader.setVisible(True)
            verticalHeader.setVisible(True)
            verticalHeader.setDefaultSectionSize(25)
            verticalHeader.setDefaultAlignment(Qt.AlignmentFlag.AlignCenter)  # pylint: disable=no-member

            # activate test statistc model
            self.ui.dataTable.setModel(self.tmodel)
            self.tmodel.layoutChanged.emit()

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
                    [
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
            horizontalHeader.setVisible(bool(grid))
            verticalHeader.setVisible(True)
            verticalHeader.setDefaultSectionSize(25)
            verticalHeader.setDefaultAlignment(Qt.AlignmentFlag.AlignCenter)  # pylint: disable=no-member
            # activate bin wafer model
            self.ui.dataTable.setModel(self.bwmodel)
            self.bwmodel.layoutChanged.emit()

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
            self.bwmodel.setContent(d["Rows"])
            self.bwmodel.setColumnCount(d["maxLen"])
            self.bwmodel.setHHeader([])
            self.bwmodel.setVHeader(d["VHeader"])
            self.bwmodel.setColorDict(settings.color.hbin_colors, settings.color.sbin_colors)

            horizontalHeader.setVisible(False)
            verticalHeader.setVisible(True)
            verticalHeader.setDefaultSectionSize(35)
            verticalHeader.setDefaultAlignment(Qt.AlignmentFlag.AlignCenter)  # pylint: disable=no-member

            # activate bin wafer model
            self.ui.dataTable.setModel(self.bwmodel)
            self.bwmodel.layoutChanged.emit()

        # resize table cell by its contents
        horizontalHeader.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)  # pylint: disable=no-member
        # set min size to avoid "compressed" cells
        horizontalHeader.setMinimumSectionSize(80)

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
