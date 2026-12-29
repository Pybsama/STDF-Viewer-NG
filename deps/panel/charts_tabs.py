"""ChartsTabsMixin — the chart tabs: plot generation, the chart-build queue, tab content orchestration (window split, issue #81).

File-level pylint policy (ruled 2026-12-28): the methods here moved verbatim
from MyWindow and carry its structural findings; the decomposition pass
(genPlot/onSelect/stats) retires these disables.
"""
# pylint: disable=too-many-public-methods,too-many-branches,too-many-statements,missing-function-docstring

import gc
import time
from itertools import product

import numpy as np
from PyQt5 import QtCore, QtWidgets

from deps.ChartWidgets import (
    BinChartGenerator,
    CorrelationChart,
    HistoChart,
    TrendChart,
    WaferMap,
)
from deps.correlation import align_on_dut, correlation_stats
from deps.dut_supersede import SupersedeMode
from deps.SharedSrc import (
    MERGED_LABEL_SUFFIX,
    MERGED_WAFER_INDEX,
    deleteWidget,
    parseTestString,
    tab,
)
from deps.temperature import format_temperature_group
from deps.ui.chart_empty_state import ChartEmptyState
from deps.ui.status_zone import format_selection
from deps.workspace import FILTERS_SHORTCUT, _shortcut_label


class ChartsTabsMixin:
    """The chart tabs, moved verbatim from MyWindow (issue #81): genPlot
    builds the one (test, head) chart for the active tab, updateTabContent
    and onSelect drive the rebuilds on tab and selection changes, and the
    _*ChartBuild family runs that batch in timer slices (issue #46) with
    the progress bar and Stop button; clearCurrentTab/clearAllContents
    wipe the tab layouts. Reads host state MyWindow still owns (ui,
    data_interface, signals, tab_dict, fileMetaData, selectionTracker,
    preTab, the _chartBuild* batch state, _correlationStatsRows,
    correlationTestBCombo/correlationIdentityCb/correlationFitCb, the
    getChecked*/getSelectedTests selection helpers, the _active*Exclusion
    filters, tmodel_dut and its proxies) and reads CHART_BUILD_SLICE_MS,
    which stays a MyWindow class constant."""

    def _cancelChartBuild(self):
        """fork(falbany) issue #46: drop a running chart build; stale timers no-op"""
        wasActive = getattr(self, "_chartBuildActive", False)
        self._chartBuildGen = getattr(self, "_chartBuildGen", 0) + 1
        self._chartBuildActive = False
        self._chartBuildQueue = []
        self._chartBuildLayout = None
        self._chartBuildCtx = None
        self._chartBuildTotal = 0
        self._chartBuildBuilt = 0
        if wasActive and not getattr(self, "_fileLoading", False):
            self.ui.loaderProgress.hide()
            self.ui.stopLoadButton.hide()

    def _statusZone(self):
        """The status zone when one is installed, else None (guarded —
        every mixin→zone call goes through this; old holders lack the
        attribute and must keep working, per the plan's global constraints)."""
        return getattr(self, "statusZone", None)

    def _emptyStateMessage(self, tabType: tab, selTests: list) -> tuple:
        """The (title, hint) copy for an empty chart tab (issue #71, P7).

        Both funnel cases — "no test selected" and "selection yields
        nothing" — reach the same empty layout; only ``selTests``
        distinguishes them (see the spec's Part 1 message table). The
        hint embeds the REAL Filters-panel shortcut via workspace's
        platform-aware ``_shortcut_label`` (the issue's "Cmd+F" copy was
        wrong — no such shortcut exists; the panel is Ctrl+Shift+F).
        """
        if tabType == tab.Wafer:
            return (self.tr("Select a wafer to plot"), self.tr("Pick a wafer in the list above"))
        if not selTests:
            title = self.tr("Select a test to plot")
            hint = self.tr(
                "Pick a test in the Filters panel or press {0} to show it"
            ).format(_shortcut_label(FILTERS_SHORTCUT))
            return (title, hint)
        return (
            self.tr("No data for this selection"),
            self.tr("Adjust the file, site or temperature filters, or pick another test"),
        )

    def _insertEmptyStateIfNeeded(self, layout, tabType: tab, selTests: list) -> None:
        """Show exactly one ChartEmptyState when a finished build left the
        tab layout empty (issue #71, P7 item 1).

        Called from both finish paths — the zero-work early return in
        _startChartBuild (nothing was ever queued) and _finishChartBuild
        (every genPlot came back empty). One widget, inserted once; the
        next refresh's clearCurrentTab deletes it with the charts.
        """
        if layout is None or layout.count() > 0:
            return
        layout.addWidget(ChartEmptyState(*self._emptyStateMessage(tabType, selTests)))

    def _startChartBuild(self, layout, workItems, ctx):
        self._cancelChartBuild()
        items = list(workItems)
        if not items:
            # issue #54: an empty Correlate queue (zero A tests selected)
            # never reaches _finishChartBuild — publish the cleared stats
            # table here or the previous selection's rows stay visible
            if ctx.get("tabType") == tab.Correlate:
                self.updateStatTableContent()
            # fork(falbany) issue #71: zero work items means zero charts
            # will ever land in this layout — show the empty state now.
            # Bin fakes selTests = [""] in updateTabContent, so _selTests
            # already carries the right discriminator for every tab.
            self._insertEmptyStateIfNeeded(
                layout, ctx.get("tabType"), ctx.get("_selTests", [])
            )
            return
        gen = self._chartBuildGen
        self._chartBuildActive = True
        self._chartBuildLayout = layout
        self._chartBuildQueue = items
        self._chartBuildCtx = ctx
        self._chartBuildTotal = len(items)
        self._chartBuildBuilt = 0
        # fork(falbany) issue #71: wall-clock start for the "Render x.x s"
        # label _finishChartBuild publishes (one measurement per batch)
        self._chartBuildStart = time.perf_counter()
        # fork(falbany) issue #71: name the phase — a bare percentage
        # cannot tell "parsing" from "rendering charts"
        setPhase = getattr(self.ui.loaderProgress, "set_phase", None)
        if setPhase is not None:
            setPhase(f"Building charts… {len(items)}/{len(items)}")
        self._updateChartBuildProgress()
        self.ui.loaderProgress.show()
        self.ui.stopLoadButton.setEnabled(True)
        self.ui.stopLoadButton.show()
        QtCore.QTimer.singleShot(0, lambda g=gen: self._chartBuildSlice(g))

    def _updateChartBuildProgress(self):
        total = self._chartBuildTotal
        pct = (100.0 * self._chartBuildBuilt / total) if total else 0.0
        self.ui.loaderProgress.setValue(int(10000 * self._chartBuildBuilt / total) if total else 0)
        self.ui.loaderProgress.setFormat(f"{pct:.2f}%")
        # fork(falbany) issue #71: keep the chip's phase label counting
        # (guarded — a bare QProgressBar in old holders has no set_phase)
        setPhase = getattr(self.ui.loaderProgress, "set_phase", None)
        if setPhase is not None and total:
            setPhase(f"Building charts… {self._chartBuildBuilt}/{total}")

    def _addChartToLayout(self, layout, chart):
        if isinstance(chart, QtWidgets.QGraphicsView):
            layout.addWidget(chart)
        elif isinstance(chart, list):
            for c in chart:
                if isinstance(c, QtWidgets.QGraphicsView):
                    layout.addWidget(c)

    def _chartBuildSlice(self, gen: int):
        if not getattr(self, "_chartBuildActive", False) or gen != self._chartBuildGen:
            return
        ctx = self._chartBuildCtx
        start = time.perf_counter()
        builtThisSlice = 0
        while self._chartBuildQueue and gen == self._chartBuildGen:
            testTuple, head = self._chartBuildQueue.pop(0)
            chart = self.genPlot(
                testTuple,
                head,
                ctx["selSites"],
                ctx["tabType"],
                ctx["selFiles"],
                dut_exclusion=ctx["excl"],
                include_superseded=ctx["keepAll"],
                select_temps=ctx["selectTemps"],
            )
            if not self._chartBuildActive or gen != self._chartBuildGen:
                return
            self._addChartToLayout(self._chartBuildLayout, chart)
            self._chartBuildBuilt += 1
            builtThisSlice += 1
            self._updateChartBuildProgress()
            elapsedMs = (time.perf_counter() - start) * 1000.0
            if builtThisSlice >= 1 and elapsedMs >= self.CHART_BUILD_SLICE_MS:
                break
        if not self._chartBuildActive or gen != self._chartBuildGen:
            return
        if self._chartBuildQueue:
            QtCore.QTimer.singleShot(0, lambda g=gen: self._chartBuildSlice(g))
        else:
            self._finishChartBuild()

    def _finishChartBuild(self):
        finishedCtx = self._chartBuildCtx
        # fork(falbany) issue #71: capture the layout before the batch
        # state clears (same pattern as finishedCtx) — the empty-state
        # check below inserts into it
        finishedLayout = self._chartBuildLayout
        self._chartBuildActive = False
        self._chartBuildQueue = []
        self._chartBuildLayout = None
        self._chartBuildCtx = None
        self._chartBuildGen += 1
        # issue #54: the stats rows were collected during the batch —
        # publish them now that every pair is in
        if finishedCtx is not None and finishedCtx.get("tabType") == tab.Correlate:
            self.updateStatTableContent()
        # fork(falbany) issue #71: a finished batch whose layout stayed
        # empty (every genPlot returned None) shows the empty state
        if finishedCtx is not None and finishedLayout is not None:
            self._insertEmptyStateIfNeeded(
                finishedLayout,
                finishedCtx.get("tabType"),
                finishedCtx.get("_selTests", []),
            )
        # fork(falbany) issue #71: publish the batch's wall time and the
        # current selection. Only when a batch actually ran (finishedCtx
        # is not None) — a Stop-cancelled batch must leave the previous
        # render time visible (review-focus risk 3).
        zone = self._statusZone()
        if finishedCtx is not None and zone is not None:
            start = getattr(self, "_chartBuildStart", None)
            elapsed = time.perf_counter() - start if start is not None else 0.0
            zone.set_render(elapsed)
            zone.set_selection(
                format_selection(
                    finishedCtx.get("_selTests", []),
                    finishedCtx.get("tabType") == tab.Wafer,
                )
            )
        if not getattr(self, "_fileLoading", False):
            self.ui.loaderProgress.hide()
            self.ui.stopLoadButton.hide()

    def _stopChartBuild(self):
        """fork(falbany) issue #46: Stop keeps built panels, drops the rest"""
        if not getattr(self, "_chartBuildActive", False):
            return
        built = self._chartBuildBuilt
        total = self._chartBuildTotal
        # issue #54: the kept charts' rows are already collected — publish
        # them before _cancelChartBuild clears the batch context
        stoppedCorrelate = (
            self._chartBuildCtx is not None and self._chartBuildCtx.get("tabType") == tab.Correlate
        )
        self._cancelChartBuild()
        if stoppedCorrelate:
            self.updateStatTableContent()
        self.updateStatus(
            self.tr("Chart build stopped ({0}/{1} charts shown)").format(built, total),
            duration=4000,
        )

    def genPlot(  # pylint: disable=inconsistent-return-statements
        self,
        testTuple: tuple,
        head: int,
        selectSites: list[int],
        tabType: tab,
        selectFiles: list[int],
        dut_exclusion: dict | None = None,
        include_superseded: bool = False,
        select_temps: list | None = None,
    ):
        """
        testTuple: (test_num, pmr, test_name)
        For wafer: (wafer index, file id, wafer name)
        selectFiles: file ids checked in the Files section, the stacked wafer
                     map only aggregates these files
        select_temps: fork(falbany) issue #30 — the interactive tabs pass
            the viewer's checked temperature groups to split Trend/Histo
            into (file, temp) panels; report exports leave it None (the
            filter-only parity rides `dut_exclusion` instead, per the spec)
        """
        if tabType == tab.Trend:
            tdata = self.data_interface.getTrendChartData(
                testTuple,
                head,
                selectSites,
                selectFiles,
                dut_exclusion=dut_exclusion,
                include_superseded=include_superseded,
                select_temps=select_temps,
            )
            tchart = TrendChart()
            tchart.setFileNames(self.data_interface.getFileNames())
            tchart.setData(tdata)
            if tchart.validData:
                tchart.setShowDutSignal(self.signals.showDutDataSignal_TrendHisto)
                tchart.setExcludeDutSignal(self.signals.excludeDutDataSignal_TrendHisto)
                return tchart

        elif tabType == tab.Histo:
            tdata = self.data_interface.getTrendChartData(
                testTuple,
                head,
                selectSites,
                selectFiles,
                dut_exclusion=dut_exclusion,
                include_superseded=include_superseded,
                select_temps=select_temps,
            )
            hchart = HistoChart()
            hchart.setFileNames(self.data_interface.getFileNames())
            hchart.setData(tdata)
            if hchart.validData:
                hchart.setShowDutSignal(self.signals.showDutDataSignal_TrendHisto)
                hchart.setExcludeDutSignal(self.signals.excludeDutDataSignal_TrendHisto)
                return hchart

        elif tabType == tab.Wafer:
            if testTuple[0] == MERGED_WAFER_INDEX:
                # fork(falbany): issue #20 merged wafer map — the marker
                # tuple (waferIndex == fid == -2) carries the display name
                # verbatim; the fetch strips MERGED_LABEL_SUFFIX itself
                wdata, superseded = self.data_interface.getMergedWaferMapData(
                    testTuple[2],
                    selectSites,
                    selectFiles,
                    dut_exclusion=dut_exclusion,
                    include_superseded=include_superseded,
                )
                wchart = WaferMap()
                wchart.setWaferData(wdata, superseded=superseded, titleSuffix=MERGED_LABEL_SUFFIX)
                if wchart.validData:
                    wchart.setShowDutSignal(self.signals.showDutDataSignal_Wafer)
                    wchart.setExcludeDutSignal(self.signals.excludeDutDataSignal_Wafer)
                    return wchart
                return
            wdata = self.data_interface.getWaferMapData(
                testTuple,
                selectSites,
                selectFiles,
                dut_exclusion=dut_exclusion,
                include_superseded=include_superseded,
            )
            wchart = WaferMap()
            wchart.setWaferData(wdata)
            if wchart.validData:
                wchart.setShowDutSignal(self.signals.showDutDataSignal_Wafer)
                wchart.setExcludeDutSignal(self.signals.excludeDutDataSignal_Wafer)
                return wchart

        elif tabType == tab.Correlate:
            # issue #54: A×B value scatter — the checked test is the "A"
            # side; the "B" test comes from the picker bar via ctx and is
            # fetched ONCE per head per batch, every pair joining per-DUT
            # against the cached vectors
            bctx = getattr(self, "_chartBuildCtx", None)
            bTuple = bctx.get("_corrB") if bctx else None
            if bTuple is None:
                return None
            if head not in bctx["_corrBCache"]:
                bctx["_corrBCache"][head] = self.data_interface.getTrendChartData(
                    bTuple,
                    head,
                    selectSites,
                    selectFiles,
                    dut_exclusion=dut_exclusion,
                    include_superseded=include_superseded,
                )
            bdata = bctx["_corrBCache"][head]
            adata = self.data_interface.getTrendChartData(
                testTuple,
                head,
                selectSites,
                selectFiles,
                dut_exclusion=dut_exclusion,
                include_superseded=include_superseded,
            )
            # per-DUT inner join within the same (fid, head, site) —
            # reused for both the chart (legacy fid keys) and the split
            # stats join ((fid, temp) keys, v2 ruling)
            def _join_corr(a_data, b_data):
                joined: dict = {}
                for key, sitesA in a_data.items():
                    sitesB = b_data.get(key)
                    if not sitesB:
                        continue
                    fdict = {}
                    for site, dA in sitesA.items():
                        dB = sitesB.get(site)
                        if not dB:
                            continue
                        aV, bV, duts = align_on_dut(
                            dA["dutList"], dA["dataList"], dB["dutList"], dB["dataList"]
                        )
                        if len(duts):
                            # inf readings survive the fetcher's NaN-only
                            # filter (open-circuit continuity values) — keep
                            # the pair population finite for stats and axes
                            finite = np.isfinite(aV) & np.isfinite(bV)
                            if finite.any():
                                fdict[site] = (aV[finite], bV[finite], duts[finite])
                    if fdict:
                        joined[key] = fdict
                return joined

            joined = _join_corr(adata["Data"], bdata["Data"])
            cchart = CorrelationChart()
            cchart.setFileNames(self.data_interface.getFileNames())
            cchart.setLineToggles(
                self.correlationIdentityCb.isChecked(),
                self.correlationFitCb.isChecked(),
            )
            cchart.setData(
                {
                    "testA": testTuple,
                    "testB": bTuple,
                    "head": head,
                    "showHead": len(self.getCheckedHeads()) > 1,
                    "data": joined,
                }
            )
            if cchart.validData:
                # v2 ruling: stats rows split per (pair × head × file ×
                # temperature × site) like the other tabs — the scatter
                # itself stays pooled per file
                stat_temps = (
                    self.getCheckedTemperatures()
                    if self.data_interface.hasTemperatureSplit()
                    else None
                )
                if stat_temps:
                    a_split = self.data_interface.getTrendChartData(
                        testTuple,
                        head,
                        selectSites,
                        selectFiles,
                        dut_exclusion=dut_exclusion,
                        include_superseded=include_superseded,
                        select_temps=stat_temps,
                    )
                    b_split = self.data_interface.getTrendChartData(
                        bTuple,
                        head,
                        selectSites,
                        selectFiles,
                        dut_exclusion=dut_exclusion,
                        include_superseded=include_superseded,
                        select_temps=stat_temps,
                    )
                    stats_joined = _join_corr(a_split["Data"], b_split["Data"])
                else:
                    stats_joined = joined
                num_files = getattr(self.data_interface, "num_files", 1)
                multi_head = len(self.getCheckedHeads()) > 1
                for key, sitesD in stats_joined.items():
                    fid, temp = key if isinstance(key, tuple) else (key, None)
                    for site, (aV, bV, _duts) in sitesD.items():
                        segments = []
                        if multi_head:
                            segments.append(f"H{head}")
                        if num_files > 1:
                            segments.append(f"File{fid}")
                        segments.append("All Sites" if site == -1 else f"Site{site}")
                        if temp is not None:
                            segments.append(format_temperature_group(temp))
                        label = (
                            f"{testTuple[0]} {testTuple[2]} × {bTuple[0]} {bTuple[2]}"
                            + " · ".join(" · " + seg for seg in segments)
                        )
                        self._correlationStatsRows.append(
                            (label, correlation_stats(aV, bV))
                        )
                cchart.setShowDutSignal(self.signals.showDutDataSignal_TrendHisto)
                cchart.setExcludeDutSignal(self.signals.excludeDutDataSignal_TrendHisto)
                return cchart

        elif tabType == tab.Bin:
            bcharts = []
            # one site per binchart
            for site in selectSites:
                bdata = self.data_interface.getBinChartData(
                    head,
                    site,
                    selectFiles,
                    dut_exclusion=dut_exclusion,
                    include_superseded=include_superseded,
                )
                bchartgen = BinChartGenerator()
                bchartgen.setBinData(bdata)
                if bchartgen.validData:
                    for isHBIN in [True, False]:
                        gvm = bchartgen.genGraphicView(isHBIN)
                        gvm.setShowDutSignal(self.signals.showDutDataSignal_Bin)
                        bcharts.append(gvm)
            return bcharts

        return None

    def updateTabContent(self):
        if self.data_interface is None:
            return

        tabType = self.ui.tabControl.currentIndex()
        # fork(falbany) issue #46: any refresh replaces the charts being built
        self._cancelChartBuild()
        selSites = self.getCheckedSites()
        selHeads = self.getCheckedHeads()
        selFiles = self.getCheckedFiles()
        excl = self._activeDutExclusion(selFiles)
        keepAll = self.isKeepAllRuns()
        # update Test Data table in info tab
        if tabType == tab.Info:
            # filter dut summary table if in Info tab and head & site changed
            self.tmodel_dut.setKeepAllSuperseded(keepAll)
            self.proxyModel_tmodel_dut.updateHeadsSites(selHeads, selSites)
            self.proxyModel_tmodel_dut.setSelectedFiles(selFiles)
            self.proxyModel_tmodel_dut.setExcludedDuts(excl)
            self.updateTestDataTable()
            # fork(falbany) issue #71: this branch returns before the
            # chart-build path that refreshes the selection pill — update
            # it here so selecting tests while browsing the Detailed-Info
            # tables still reads (live-use fix 2026-12-29; Info is never
            # the wafer tab). The render time hides with it: the Info tab
            # renders no charts, so the previous chart tab's measurement
            # would read as if it belonged here (live-use fix #3).
            zone = self._statusZone()
            if zone is not None:
                zone.set_selection(format_selection(self.getSelectedTests(), False))
                zone.set_render(None)
            return

        # get selected tests
        # BinChart is irrelevant to tests, fake a list with only one element;
        # Correlate uses the checked tests as the "A" side (issue #54)
        selTests = [""] if tabType in [tab.Bin] else self.getSelectedTests()
        # issue #54: the correlation "B" test comes from the picker bar;
        # its vectors are fetched once per head and cached for the batch
        bTuple = None
        if tabType == tab.Correlate:
            self._correlationStatsRows = []
            # the original tab-separated string rides in item data
            bText = self.correlationTestBCombo.currentData()
            if bText:
                bTuple = parseTestString(bText)
        # clean all plots in the current layout
        self.clearCurrentTab(tabType)
        tabLayout: QtWidgets.QVBoxLayout = self.tab_dict[tabType]["layout"]
        ctx = {
            "selSites": selSites,
            "tabType": tabType,
            "selFiles": selFiles,
            "excl": excl,
            "keepAll": keepAll,
            # fork(falbany) issue #71: the selection the empty-state
            # message discriminates on when a build finishes empty (Bin
            # keeps its fake [""] — message B is correct there too)
            "_selTests": selTests,
            # issue #54: the correlation "B" tuple + its per-head vector
            # cache (one fetch per head for the whole batch)
            "_corrB": bTuple,
            "_corrBCache": {},
            # issue #30: interactive Trend/Histo split by the viewer's
            # checked temperature groups (None = no split, legacy shape)
            "selectTemps": (
                self.getCheckedTemperatures()
                if tabType in (tab.Trend, tab.Histo) and self.data_interface.hasTemperatureSplit()
                else None
            ),
        }
        # fork(falbany) issue #46: build charts in timer slices so a large
        # selection never freezes the GUI (semantics unchanged)
        self._startChartBuild(tabLayout, product(selTests, selHeads), ctx)
        # fork(falbany) issue #71: an empty selection starts no batch (the
        # zero-work early return) — the pill still tracks the (empty)
        # selection here, so it never shows a stale test after deselecting
        zone = self._statusZone()
        if zone is not None and not selTests:
            zone.set_selection(format_selection([], tabType == tab.Wafer))

    def onSelect(self):
        """
        This func is called when events occurred in tab, file/site/head selection, test selection and wafer selection
        """
        currentTab = self.ui.tabControl.currentIndex()
        # switch test/wafer selection panel when tab changed
        if currentTab == tab.Wafer:
            self.ui.Selection_stackedWidget.setCurrentIndex(1)
        else:
            self.ui.Selection_stackedWidget.setCurrentIndex(0)

        # issue #54: Correlate now behaves like Trend — the TestList
        # selects the "A" tests; only Bin still disables it
        # fork(falbany) issue #69: the Bin rule covers the whole search row
        if currentTab in [tab.Bin]:
            self.ui.TestList.setDisabled(True)
            self.ui.SearchBox.setDisabled(True)
            self.ui.searchCount_lbl.setDisabled(True)
        else:
            self.ui.TestList.setDisabled(False)
            self.ui.SearchBox.setDisabled(False)
            self.ui.searchCount_lbl.setDisabled(False)

        self._syncDutSelectionWidgets()
        if self.data_interface:
            selHeads = set(self.getCheckedHeads())
            selSites = set(self.getCheckedSites())
            selFiles = set(self.getCheckedFiles())
            supersedeMode = self.getSupersedeMode()
            matchWaferXY = self.isMatchWaferXY()
            keepAll = supersedeMode == SupersedeMode.KEEP_ALL
            # (result filter, abort filter, manual-exclusion stamp,
            # temperature selection) — any of them changing must refresh
            # the views (issue #210; temperatures ride the same key, #30)
            dutFilterKey = (
                self.getResultMode(),
                self.isExcludeAborted(),
                self.data_interface.manualExclusionStamp,
                self.getCheckedTemperatures(),
            )

            tabChanged = currentTab != self.preTab
            (preHeads, preSites, preTests, preFiles, preMode, preMatchXY, preDutFilter) = (
                self.selectionTracker.setdefault(
                    currentTab, (None, None, None, None, None, None, None)
                )
            )
            filesChanged = preFiles != selFiles
            dutModeChanged = (
                preMode != supersedeMode
                or preMatchXY != matchWaferXY
                or preDutFilter != dutFilterKey
            )
            # the wafer list only exists on the wafer tab and is the only
            # content that depends on the file selection, rebuild it before
            # reading the wafer selection
            if currentTab == tab.Wafer and filesChanged:
                self.refreshWaferList()
            if filesChanged or dutModeChanged:
                sortedFiles = sorted(selFiles)
                excl = self._activeDutExclusion(sortedFiles)
                resExcl = self._activeResultExclusion(sortedFiles)
                manExcl = self._activeManualExclusion(sortedFiles)
                infoRows = (
                    self.fileMetaData
                    if excl is None and not keepAll
                    else self.data_interface.getFileMetaData(
                        dut_exclusion=excl,
                        include_superseded=keepAll,
                        result_dropped=resExcl,
                        manual_dropped=manExcl,
                    )
                )
                self.applyFileInfoRows(infoRows, selectFiles=sortedFiles)
            if filesChanged:
                # the file selection filters the GDR&DTR table too
                self.proxyModel_tmodel_datalog.setSelectedFiles(selFiles)
                # row heights are not preserved when the proxy re-filters
                self.ui.datalogTable.resizeRowsToContents()
            selTests = set(self.getSelectedTests())

            if (
                preHeads != selHeads
                or preSites != selSites
                or preTests != selTests
                or preFiles != selFiles
                or dutModeChanged
            ):
                # if any changes, update current tab
                updateTab = True
                updateStat = True
            else:
                updateTab = False
                updateStat = False

            # if tab changed, must update
            # statistic table
            updateStat = updateStat or tabChanged

            if updateStat:
                self.updateStatTableContent()  # update statistic table
            if updateTab:
                self.updateTabContent()  # update tab

            self.preTab = currentTab
            # always update pre selection at last
            self.selectionTracker[currentTab] = (
                selHeads,
                selSites,
                selTests,
                selFiles,
                supersedeMode,
                matchWaferXY,
                dutFilterKey,
            )
        # fork(falbany): issue #69 — the section badges follow every tab and
        # selection change (also with no database: the Wafers header swap
        # depends on the tab, not on the data)
        self._updateSectionCounts()

    def clearCurrentTab(self, currentTab: tab):
        layout: QtWidgets.QVBoxLayout = self.tab_dict[currentTab]["layout"]
        # put widgets in a list and delete at once
        # if delete directly from layout, the widget index might be invalid
        wl = []
        for i in range(layout.count()):
            wl.append(layout.itemAt(i).widget())
        deleteWidget(wl)
        del wl

    def clearAllContents(self):
        # fork(falbany) issue #46: stop any chart build before wiping the tabs
        self._cancelChartBuild()
        # clear tabs' images
        for t in [tab.Trend, tab.Histo, tab.PPQQ, tab.Bin, tab.Wafer, tab.Correlate]:
            self.clearCurrentTab(t)
        self.selectionTracker = {}
        self.fileMetaData = []
        # fork(falbany) issue #71: the database is gone — the zone drops
        # back to its pre-load state (guarded; old holders lack the zone)
        zone = self._statusZone()
        if zone is not None:
            zone.set_load_state("idle")
            zone.set_counts(None, None, None)
            zone.set_selection(None)
            zone.set_render(None)
        gc.collect()
