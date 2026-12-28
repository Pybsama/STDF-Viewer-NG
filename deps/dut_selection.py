"""DutSelectionMixin — the DUT exclusion pipeline: manual exclusions, result filtering, supersede-aware active exclusions (window split, issue #81).

File-level pylint policy (ruled 2026-12-28): the methods here moved verbatim
from MyWindow and carry its structural findings; the decomposition pass
(genPlot/onSelect/stats) retires these disables.
"""
# pylint: disable=too-many-public-methods,too-many-branches,too-many-statements,missing-function-docstring

from PyQt5.QtCore import Qt
from PyQt5.QtCore import pyqtSlot as Slot

from deps.dut_supersede import SupersedeMode


class DutSelectionMixin:
    """The DUT exclusion pipeline, moved verbatim from MyWindow (issue #81):
    the DUT Summary selection resolver, the manual exclusion writers (context
    menu, Trend/Histogram and Wafer Map callbacks, the reset button) and the
    supersede-aware active-exclusion readers the views and counters query.
    Reads host state MyWindow still owns (data_interface, signals, ui,
    tmodel_dut, proxyModel_tmodel_dut) and the split-state accessors
    (getSupersedeMode/getResultMode/getCheckedFiles/getCheckedTemperatures
    and their siblings) that stay in MyWindow until the decomposition pass."""

    def _selectedDutSummaryPairs(self) -> list:
        """`(fid, dutIndex)` of the selected DUT Summary rows, proxy → source resolved."""
        # the DUT summary uses a proxy model, the selectedRows must be
        # converted back to source model rows first
        selectedRows = self.ui.dutInfoTable.selectionModel().selectedRows()
        selectedDutIndex = []
        if selectedRows:
            for r in selectedRows:
                srcRow = self.proxyModel_tmodel_dut.mapToSource(r).row()
                dutIndex = self.tmodel_dut.data(
                    self.tmodel_dut.index(srcRow, 0), Qt.ItemDataRole.DisplayRole  # pylint: disable=no-member
                )
                fid = self.tmodel_dut.data(
                    self.tmodel_dut.index(srcRow, 1), Qt.ItemDataRole.DisplayRole  # pylint: disable=no-member
                )
                selectedDutIndex.append((fid, dutIndex))
        return selectedDutIndex

    def onExcludeDut_DS(self):
        """Context menu callback for DUT summary — manual DUT exclusion (issue #210)."""
        selectedDutIndex = [
            (int(fid), int(dutIndex)) for fid, dutIndex in self._selectedDutSummaryPairs()
        ]
        if selectedDutIndex:
            self.addManualDutExclusions(selectedDutIndex)

    def addManualDutExclusions(self, pairs: list):
        """Manually exclude `(fid, dutIndex)` pairs from every view (issue #210)."""
        if self.data_interface is None or not pairs:
            return
        added = self.data_interface.addManualDutExclusions(pairs)
        if added:
            self.signals.statusSignal.emit(
                self.tr("Excluded %d DUT(s) from every view — Reset in the DUT Selection tab")
                % added,
                False,
                False,
                False,
            )
            # the tracker compares the manual-exclusion stamp, so onSelect
            # refreshes File Info, the stat table and the current tab
            self.onSelect()

    @Slot(list)
    def onExcludeDuts_TrendHisto(self, selectedDutIndex: list):
        """
        context menu callback for Trend & Histogram charts (issue #210)

        selectedDutIndex: a list of (fid, dutIndex) picked in Data Pick Mode
        """
        if selectedDutIndex:
            self.addManualDutExclusions(selectedDutIndex)

    @Slot(list)
    def onExcludeDuts_Wafer(self, selectedDie: list):
        """
        context menu callback for Wafer Map charts (issue #210)

        selectedDie: a list of (waferInd, fid, (x, y))
        """
        if selectedDie:
            selectedDutIndex = self.data_interface.DatabaseFetcher.getDUTIndexFromXY(selectedDie)
            if selectedDutIndex:
                self.addManualDutExclusions(selectedDutIndex)

    def onResetExcludedDuts(self):
        """Reset button on the DUT Selection tab — restore every manually excluded DUT."""
        if self.data_interface is None:
            return
        removed = self.data_interface.clearManualDutExclusions()
        if removed:
            self.signals.statusSignal.emit(
                self.tr("Manual DUT exclusion cleared — %d DUT(s) restored") % removed,
                False,
                False,
                False,
            )
        self.onSelect()

    def _activeDutExclusion(self, selectFiles: list[int] | None = None) -> dict | None:
        """Combined manual + supersede + result-filter + temperature exclusion
        set for the views (issue #30 rides the same pipeline)."""
        if self.data_interface is None:
            return None
        mode = self.getSupersedeMode()
        resultMode = self.getResultMode()
        excludeAborted = self.isExcludeAborted()
        checkedTemps = self.getCheckedTemperatures()
        tempActive = self._hasTemperatureFilter()
        if (
            mode != SupersedeMode.LATEST_ONLY
            and not self._hasResultFilter()
            and not tempActive
            and not self.data_interface.hasManualDutExclusions()
        ):
            return None
        fids = self.getCheckedFiles() if selectFiles is None else selectFiles
        return self.data_interface.getActiveDutExclusions(
            fids,
            supersede_mode=mode,
            match_wafer_xy=self.isMatchWaferXY(),
            result_mode=resultMode,
            exclude_aborted=excludeAborted,
            # issue #30: pass the checked set whenever the split is active —
            # the union is empty when every group is checked, but the cache
            # key still distinguishes the state for cheap re-lookups
            checked_temps=checkedTemps if self.data_interface.hasTemperatureSplit() else None,
        )

    def _activeResultExclusion(self, selectFiles: list[int] | None = None) -> dict | None:
        """Result-filter subset only, for the counters that bucket exclusions."""
        if self.data_interface is None or not self._hasResultFilter():
            return None
        fids = self.getCheckedFiles() if selectFiles is None else selectFiles
        return self.data_interface.getResultExclusions(
            fids,
            include_superseded=self.isKeepAllRuns(),
            result_mode=self.getResultMode(),
            exclude_aborted=self.isExcludeAborted(),
        )

    def _activeManualExclusion(self, selectFiles: list[int] | None = None) -> dict | None:
        """Manual exclusion subset only, for the counters that bucket exclusions."""
        if self.data_interface is None or not self.data_interface.hasManualDutExclusions():
            return None
        fids = self.getCheckedFiles() if selectFiles is None else selectFiles
        manual = self.data_interface.getManualDutExclusions(fids)
        return manual or None
