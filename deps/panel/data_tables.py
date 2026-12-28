"""DataTablesMixin — the tab data tables: DUT summary, datalog, GDR/DTR, file info, wafer index (window split, issue #81).

File-level pylint policy (ruled 2026-12-28): the methods here moved verbatim
from MyWindow and carry its structural findings; the decomposition pass
(genPlot/onSelect/stats) retires these disables.
"""
# pylint: disable=too-many-public-methods,too-many-branches,too-many-statements,missing-function-docstring

from PyQt5 import QtGui, QtSql, QtWidgets
from PyQt5.QtCore import Qt
from PyQt5.QtCore import pyqtSlot as Slot
from PyQt5.QtWidgets import QAbstractItemView, QHeaderView, QMessageBox

from deps.customizedQtClass import (
    BinWaferTableModel,
    ColorSqlQueryModel,
    DatalogSqlQueryModel,
    DutSortFilter,
    DutTableColIndex,
    FileFilterProxyModel,
    StatsRowDelegate,
    StyleDelegateForTable_List,
    TestDataTableModel,
    TestStatisticTableModel,
)
from deps.DataInterface import DataInterface
from deps.panel.stats_toolbar import StatsToolbarController, apply_stats_table_presentation
from deps.SharedSrc import (
    DATALOG_QUERY,
    DUT_SUMMARY_QUERY,
    buildFileMetaData,
    getSetting,
    isMac,
    joinFileGroup,
)
from deps.temperature import resolve_dut_temperature


class DataTablesMixin:
    """The tab data tables, moved verbatim from MyWindow (issue #81): the
    init_DataTable model wiring, the DUT-summary / datalog (GDR & DTR) /
    test-data / File-Info refresh paths, the wafer-index map reader, and the
    show-dut-data callbacks that open the read-out dialog. Reads host state
    MyWindow still owns (ui, signals, data_interface, db_dut, fileMetaData,
    the tmodel_*/proxyModel_* models, and the getChecked*/isKeepAllRuns
    selection helpers)."""

    def init_DataTable(self):
        # statistic table
        self.tmodel = TestStatisticTableModel()
        self.bwmodel = BinWaferTableModel()
        self.ui.dataTable.setModel(self.tmodel)
        # issue #70: dataTable gets its own delegate — the shared selection
        # behaviour plus the delegate-painted row hairlines (the grid is off;
        # Qt has no horizontal-only grid pen)
        self.ui.dataTable.setItemDelegate(StatsRowDelegate(self.ui.dataTable))
        # issue #70: stats toolbar + table-wide presentation
        self.stats_toolbar_ctl = StatsToolbarController(
            self.ui.dataTable,
            self.ui.stats_title,
            self.ui.stats_count_badge,
            self.ui.stats_copy_btn,
            self.ui.stats_export_btn,
            self.ui.stats_columns_btn,
            self.ui.stats_density_btn,
        )
        self.ui.stats_copy_btn.clicked.connect(self.stats_toolbar_ctl.copySelection)
        self.ui.stats_export_btn.clicked.connect(
            lambda: self.stats_toolbar_ctl.exportSelection(self)
        )
        self.ui.stats_density_btn.toggled.connect(self.stats_toolbar_ctl.setDensityComfortable)
        self.ui.stats_density_btn.setChecked(True)  # checked = comfortable (issue #70)
        apply_stats_table_presentation(self.ui.dataTable)
        self.stats_toolbar_ctl.rebuildColumnMenu()
        self.stats_toolbar_ctl.retranslate()
        # datalog info table
        self.tmodel_datalog = DatalogSqlQueryModel(self, 13 if isMac else 10)
        self.proxyModel_tmodel_datalog = FileFilterProxyModel()
        self.proxyModel_tmodel_datalog.setSourceModel(self.tmodel_datalog)
        self.ui.datalogTable.setModel(self.proxyModel_tmodel_datalog)
        self.ui.datalogTable.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows  # pylint: disable=no-member
        )  # select row only
        self.ui.datalogTable.setItemDelegate(StyleDelegateForTable_List(self.ui.datalogTable))
        self.ui.datalogTable.addAction(self.ui.actionFetchDatalog)
        # test data table
        self.tmodel_data = TestDataTableModel()
        self.ui.rawDataTable.setModel(self.tmodel_data)
        self.ui.rawDataTable.setItemDelegate(StyleDelegateForTable_List(self.ui.rawDataTable))
        self.ui.rawDataTable.addAction(
            self.ui.actionReadDutData_TS
        )  # add context menu for reading dut data
        # dut summary table
        self.tmodel_dut = ColorSqlQueryModel(self)
        self.proxyModel_tmodel_dut = DutSortFilter()
        self.proxyModel_tmodel_dut.setSourceModel(self.tmodel_dut)
        self.ui.dutInfoTable.setSortingEnabled(True)
        self.ui.dutInfoTable.setModel(self.proxyModel_tmodel_dut)
        self.ui.dutInfoTable.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows  # pylint: disable=no-member
        )  # select row only
        self.ui.dutInfoTable.setItemDelegate(StyleDelegateForTable_List(self.ui.dutInfoTable))
        self.ui.dutInfoTable.addAction(
            self.ui.actionReadDutData_DS
        )  # add context menu for reading dut data
        self.ui.dutInfoTable.addAction(
            self.ui.actionExcludeDut_DS
        )  # add context menu for manual DUT exclusion
        self.ui.dutInfoTable.addAction(self.ui.actionFetchDuts)
        # file header table
        self.tmodel_info = QtGui.QStandardItemModel()
        self.ui.fileInfoTable.setModel(self.tmodel_info)
        self.ui.fileInfoTable.setTextElideMode(Qt.TextElideMode.ElideNone)  # pylint: disable=no-member
        self.ui.fileInfoTable.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)  # pylint: disable=no-member
        # self.ui.fileInfoTable.setItemDelegate(StyleDelegateForTable_List(self.ui.fileInfoTable))
        # smooth scrolling
        self.ui.datalogTable.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)  # pylint: disable=no-member
        self.ui.datalogTable.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)  # pylint: disable=no-member
        self.ui.dataTable.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)  # pylint: disable=no-member
        self.ui.dataTable.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)  # pylint: disable=no-member
        self.ui.rawDataTable.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)  # pylint: disable=no-member
        self.ui.rawDataTable.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)  # pylint: disable=no-member
        self.ui.dutInfoTable.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)  # pylint: disable=no-member
        self.ui.dutInfoTable.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)  # pylint: disable=no-member
        self.ui.fileInfoTable.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)  # pylint: disable=no-member
        self.ui.fileInfoTable.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)  # pylint: disable=no-member

    def showDutDataTable(self, selectedDutIndexes: list):
        # always update style in case user changed them in the setting
        settings = getSetting()
        self.dutDataDisplayer.setTextFont(QtGui.QFont(settings.gen.font, 13 if isMac else 10))
        self.dutDataDisplayer.setFloatFormat(settings.getFloatFormat())
        # the dialog opens at once and loads in slices, showing a progress bar
        self.dutDataDisplayer.showWithLoader(
            self.data_interface.dutDataDisplayerContentGenerator(selectedDutIndexes)
        )

    def onReadDutData_DS(self):
        # context menu callback for DUT summary
        selectedDutIndex = self._selectedDutSummaryPairs()
        if selectedDutIndex:
            self.showDutDataTable(selectedDutIndex)

    def onReadDutData_TS(self):
        # context menu callback for Test summary
        selectedRows = self.ui.rawDataTable.selectionModel().selectedIndexes()
        if selectedRows:
            # parse dut index from row header
            vhmodel = self.ui.rawDataTable.verticalHeader().model()
            selectedDutIndex = []
            for r in selectedRows:
                hRow = r.row()
                label: str = vhmodel.headerData(
                    hRow, Qt.Orientation.Vertical, Qt.ItemDataRole.DisplayRole  # pylint: disable=no-member
                )
                fStr, dutStr = label.split(" ")
                dutIndex = (int(fStr.strip("File")), int(dutStr.strip("#")))
                if dutIndex not in selectedDutIndex:
                    selectedDutIndex.append(dutIndex)

            if selectedDutIndex:
                self.showDutDataTable(selectedDutIndex)
            else:
                QMessageBox.information(
                    None,
                    self.tr("No DUTs selected"),
                    self.tr("You need to select DUT row(s) first"),
                    buttons=QMessageBox.Ok,
                )

    @Slot(list)
    def onReadDutData_TrendHisto(self, selectedDutIndex: list):
        """
        selectedDutIndex: a list of (fid, dutIndex)
        """
        if selectedDutIndex:
            self.showDutDataTable(selectedDutIndex)

    @Slot(list)
    def onReadDutData_Bin(self, selectedBin: list):
        """
        selectedBin: a list of (fid, isHBIN, [bin_num])
        """
        selectedDutIndex = self.data_interface.DatabaseFetcher.getDUTIndexFromBin(selectedBin)
        excl = self._activeDutExclusion()
        if excl:
            selectedDutIndex = [
                (fid, dut) for fid, dut in selectedDutIndex if dut not in excl.get(fid, ())
            ]
        if selectedDutIndex:
            self.showDutDataTable(selectedDutIndex)

    @Slot(list)
    def onReadDutData_Wafer(self, selectedDie: list):
        """
        selectedDie: a list of (waferInd, fid, (x, y))
        """
        selectedDutIndex = self.data_interface.DatabaseFetcher.getDUTIndexFromXY(selectedDie)
        excl = self._activeDutExclusion()
        if excl is not None:
            checkedFiles = set(self.getCheckedFiles())
            selectedDutIndex = [
                (fid, dut)
                for fid, dut in selectedDutIndex
                if fid in checkedFiles and dut not in excl.get(fid, ())
            ]
        if selectedDutIndex:
            self.showDutDataTable(selectedDutIndex)

    def onFetchAllRows(self, activeTable: QtWidgets.QTableView):
        model = activeTable.model()
        if isinstance(model, FileFilterProxyModel):
            # dut summary and GDR&DTR tables uses FileFilter model
            model = model.sourceModel()
        if isinstance(model, QtSql.QSqlQueryModel):
            self.signals.statusSignal.emit(self.tr("Fetching all..."), False, False, False)
            while model.canFetchMore():
                model.fetchMore()
            # row heights are not preserved across lazy fetch/filter changes
            activeTable.resizeRowsToContents()
            self.signals.statusSignal.emit(self.tr("Fetch Done!"), False, False, False)

    def updateFileHeader(self):
        if isinstance(self.data_interface, DataInterface):
            self.fileMetaData = self.data_interface.getFileMetaData()
            selFiles = self.getCheckedFiles()
            excl = self._activeDutExclusion(selFiles)
            resExcl = self._activeResultExclusion(selFiles)
            manExcl = self._activeManualExclusion(selFiles)
            keepAll = self.isKeepAllRuns()
            rows = (
                self.fileMetaData
                if excl is None and not keepAll
                else self.data_interface.getFileMetaData(
                    dut_exclusion=excl,
                    include_superseded=keepAll,
                    result_dropped=resExcl,
                    manual_dropped=manExcl,
                )
            )
            self.applyFileInfoRows(rows, selectFiles=selFiles)

    def showEarlyFileInfo(self, payload: dict):
        """
        Display incomplete File Info during loading,
        showing loading text for entries that are not available yet.
        """
        groups = payload.get("groups") or []
        if not groups:
            return
        # replace absent info with loading text
        loadText = self.tr("Loading...")
        loading = (loadText,)
        counters = {
            key: loading for key in ("Total", "Pass", "Failed", "Superseded", "Unknown", "Excluded")
        }
        rows = buildFileMetaData(
            [joinFileGroup(g["names"]) for g in groups],
            [g["path"] for g in groups],
            [joinFileGroup(g["sizes"]) for g in groups],
            counters,
            payload.get("meta") or {},
            plainValues=True,
        )
        self.applyFileInfoRows(rows, pending=loadText)

    def applyFileInfoRows(self, rows: list, pending: str = None, selectFiles: list = None):
        # clear old info
        self.tmodel_info.removeRows(0, self.tmodel_info.rowCount())

        if selectFiles is not None:
            # the first element of a row is the field name, the rest is one
            # value per file, keep the field name and the checked files only
            rows = [
                [row[0]] + [row[fid + 1] for fid in selectFiles if fid + 1 < len(row)]
                for row in rows
            ]
        # QStandardItemModel keeps the widest column count it ever had, set it
        # explicitly so the table shrinks when fewer files are checked
        self.tmodel_info.setColumnCount(max((len(row) for row in rows), default=0))

        horizontalHeader = self.ui.fileInfoTable.horizontalHeader()
        verticalHeader = self.ui.fileInfoTable.verticalHeader()
        horizontalHeader.setVisible(False)
        verticalHeader.setVisible(False)

        for tmpRow in rows:
            # translate the first element, which is the field names
            qitemRow = [
                QtGui.QStandardItem(self.tr(ele) if i == 0 else ele) for i, ele in enumerate(tmpRow)
            ]
            if pending is not None:
                pendingFont = QtGui.QFont(getSetting().gen.font)
                pendingFont.setItalic(True)
                for item in qitemRow[1:]:
                    if item.text() == pending:
                        item.setForeground(QtGui.QColor(150, 150, 150))
                        item.setFont(pendingFont)
            if getSetting().gen.language != "English":
                # fix weird font when switch to chinese-s
                qfont = QtGui.QFont(getSetting().gen.font)
                _ = [qele.setData(qfont, Qt.ItemDataRole.FontRole) for qele in qitemRow]  # pylint: disable=no-member
            self.tmodel_info.appendRow(qitemRow)

        # horizontalHeader.resizeSection(0, 250)

        for column in range(0, horizontalHeader.count()):
            horizontalHeader.setSectionResizeMode(column, QHeaderView.ResizeMode.ResizeToContents)  # pylint: disable=no-member
            # horizontalHeader.setSectionResizeMode(column, QHeaderView.ResizeMode.Stretch)

        # resize to content to show all texts, then lock each row at that
        # natural height. fork(falbany): issue #22 — the old code padded every
        # row by +20px on top of its content height, making the File Info list
        # far taller per line than the dense DUT Summary table; dropping the
        # extra padding densifies the rows to match it.
        for row in range(self.tmodel_info.rowCount()):
            verticalHeader.setSectionResizeMode(row, QHeaderView.ResizeMode.ResizeToContents)  # pylint: disable=no-member
            newHeight = verticalHeader.sectionSize(row)
            verticalHeader.setSectionResizeMode(row, QHeaderView.ResizeMode.Fixed)  # pylint: disable=no-member
            verticalHeader.resizeSection(row, newHeight)

    def updateDutSummaryTable(self):
        header = self.ui.dutInfoTable.horizontalHeader()
        header.setVisible(True)

        self.proxyModel_tmodel_dut.setExcludedDuts(None)
        self.tmodel_dut.setKeepAllSuperseded(self.isKeepAllRuns())
        # fork(falbany) issue #30: the Temperature column resolves through
        # the SAME resolver as every other view (records' per-DUT values —
        # Part-ID tag wins, file TST_TEMP fallback); it exists only when
        # >= 2 groups resolve, and its cache must reset when the custom
        # regex changes (live re-resolution)
        self.tmodel_dut.setTemperatureEnabled(self.data_interface.hasTemperatureSplit())
        self.tmodel_dut.setTemperatureResolver(self._resolveDutTemperatureFor)
        self.tmodel_dut.resetTemperatureCache()
        self.tmodel_dut.setQuery(QtSql.QSqlQuery(DUT_SUMMARY_QUERY, self.db_dut))

        for column in range(0, header.count()):
            if column in [
                DutTableColIndex.PartID,
                DutTableColIndex.HeadSite,
                DutTableColIndex.DutFlag,
                DutTableColIndex.Temperature,
            ]:
                # PartID, Head-Site, DUT Flag and Temperature
                # column may be too long to display
                mode = QHeaderView.ResizeMode.ResizeToContents  # pylint: disable=no-member
            else:
                mode = QHeaderView.ResizeMode.Stretch  # pylint: disable=no-member
            header.setSectionResizeMode(column, mode)

        # always hide dut index column
        self.ui.dutInfoTable.hideColumn(DutTableColIndex.DutIndex)
        # hide other columns under specific condition
        for hideCond, col in [
            (self.data_interface.num_files <= 1, DutTableColIndex.FileID),
            (self.data_interface.noPartTXT, DutTableColIndex.PartText),
            (self.data_interface.noWaferID, DutTableColIndex.WaferID),
            (self.data_interface.noWaferXY, DutTableColIndex.XYCOORD),
            # issue #30: the Temperature column exists only
            # under the split — hide/show it explicitly in
            # BOTH directions so a previous session's
            # hidden-state cannot stick to the section
            (not self.data_interface.hasTemperatureSplit(), DutTableColIndex.Temperature),
        ]:
            if hideCond:
                self.ui.dutInfoTable.hideColumn(col)
            else:
                self.ui.dutInfoTable.showColumn(col)

    def _resolveDutTemperatureFor(self, fid: int, part_id: str | None) -> float | None:
        """Issue #30 resolver for the DUT Summary Temperature column: the
        same per-DUT value the records carry (Part-ID tag wins, the file's
        recorded TST_TEMP covers untagged IDs)."""
        if self.data_interface is None:
            return None
        part_id = str(part_id) if part_id else None
        return resolve_dut_temperature(
            part_id,
            self.data_interface.getFileTemperatures().get(int(fid)),
            self.data_interface.getPartIdPattern(),
        )

    def onPartIdTempRegexChanged(self):
        """fork(falbany) issue #30 (user ruling 9): the custom Part-ID
        temperature regex applies LIVE — re-resolve every DUT's
        temperature, re-run discovery, rebuild the Temperature Selection
        checkboxes and refresh every view + the fail markers."""
        if self.data_interface is None:
            return
        self.data_interface.refreshTemperatureResolution()
        self.refreshTemperatureCheckbox()
        # T13 review finding 1: the rebuilt groups are all checked, so the
        # temperature filter — and any "x of y" Devices badge it drove — is
        # gone; re-render the badge here (onSelect is not on this path).
        self._syncDutSelectionWidgets()
        # the DUT Summary Temperature column re-resolves (its cache reset
        # rides updateDutSummaryTable via updateTabContent on the Info tab)
        self.updateDutSummaryTable()
        self.refreshTestList()
        self.updateStatTableContent()
        self.updateTabContent()

    def updateGDR_DTR_Table(self):
        header = self.ui.datalogTable.horizontalHeader()
        header.setVisible(True)

        self.tmodel_datalog.setQuery(QtSql.QSqlQuery(DATALOG_QUERY, self.db_dut))

        for column in [2, 3]:
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.Stretch)  # pylint: disable=no-member
        self.ui.datalogTable.resizeRowsToContents()

        # hide file id column if 1 file is opened
        if self.data_interface.num_files <= 1:
            self.ui.datalogTable.hideColumn(0)
        else:
            self.ui.datalogTable.showColumn(0)
        # # show all rows
        # while self.tmodel_datalog.canFetchMore():
        #     self.tmodel_datalog.fetchMore()

    def updateTestDataTable(self):
        if self.data_interface is None:
            return

        if self.ui.infoBox.currentIndex() != 2:
            # do nothing if test data table is not selected
            return

        settings = getSetting()
        selFiles = self.getCheckedFiles()
        d = self.data_interface.getTestDataTableContent(
            self.getSelectedTests(),
            self.getCheckedHeads(),
            self.getCheckedSites(),
            selFiles,
            dut_exclusion=self._activeDutExclusion(selFiles),
            include_superseded=self.isKeepAllRuns(),
        )
        self.tmodel_data.setTestData(d["Data"])
        self.tmodel_data.setTestInfo(d["TestInfo"])
        self.tmodel_data.setDutIndexMap(d["dut2ind"])
        self.tmodel_data.setDutInfoMap(d["dutInfo"])
        self.tmodel_data.setTestLists(d["TestLists"])
        self.tmodel_data.setHHeaderBase(
            [self.tr("Part ID"), self.tr("Part Text"), self.tr("Test Head - Site")]
        )
        self.tmodel_data.setVHeaderBase(
            [self.tr("Test Number"), self.tr("HLimit"), self.tr("LLimit"), self.tr("Unit")]
        )
        self.tmodel_data.setVHeaderExt(d["VHeader"])
        self.tmodel_data.setFont(QtGui.QFont(settings.gen.font, 13 if isMac else 10))
        self.tmodel_data.setFloatFormat(settings.getFloatFormat())
        self.tmodel_data.layoutChanged.emit()
        hheaderview = self.ui.rawDataTable.horizontalHeader()
        hheaderview.setVisible(True)
        # resize table columns to header string (test name)
        for col in range(self.tmodel_data.columnCount()):
            cellWidth = hheaderview.fontMetrics().horizontalAdvance(
                self.tmodel_data.headerData(
                    col, Qt.Orientation.Horizontal, Qt.ItemDataRole.DisplayRole  # pylint: disable=no-member
                )
            )
            hheaderview.resizeSection(col, max(cellWidth, 80))
        self.ui.rawDataTable.verticalHeader().setVisible(True)

    def _readWaferIndexMap(self) -> dict[tuple[int, int], int]:
        mapping: dict[tuple[int, int], int] = {}
        query = QtSql.QSqlQuery(
            "SELECT Fid, DUTIndex, WaferIndex FROM Dut_Info WHERE WaferIndex IS NOT NULL",
            self.db_dut,
        )
        while query.next():
            mapping[(int(query.value(0)), int(query.value(1)))] = int(query.value(2))
        return mapping
