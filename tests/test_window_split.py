"""Structural pins for the MyWindow window split (issue #81).

One test per landed mixin: the composition pin (MyWindow inherits the
mixin), the absence of the moved ``def`` lines from STDF-Viewer.py, and
the source-order wiring pins the upstream tests rely on. Pure
source/import asserts — the offscreen Qt setup lives in conftest.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAIN = ROOT / "STDF-Viewer.py"

# deps/reporting.py — Task 1: every exporter bridge, verbatim (issue #81).
REPORTING_MIXIN_METHODS = (
    "_exportLatestExclusion",
    "_exportResultExclusion",
    "_exportResultMode",
    "_exportFilterExclusion",
    "_exportTemperatureExclusion",
    "getTemperatureSelectionForReport",
    "_exportKeepAll",
    "_exportDutExclusion",
    "_exportManualExclusions",
    "getManualExclusionsForReport",
    "getFileInfoForReport",
    "getDUTSummaryForReport",
    "getDutInfoForReport",
    "getFileDatesForReport",
    "getDatalogForReport",
    "getImageBytesForReport",
    "getTestStatisticForReport",
)

# deps/panel/data_tables.py — Task 3: the tab data tables, verbatim (issue #81).
DATA_TABLES_MIXIN_METHODS = (
    "init_DataTable",
    "showDutDataTable",
    "onReadDutData_DS",
    "onReadDutData_TS",
    "onReadDutData_TrendHisto",
    "onReadDutData_Bin",
    "onReadDutData_Wafer",
    "onFetchAllRows",
    "updateFileHeader",
    "showEarlyFileInfo",
    "applyFileInfoRows",
    "updateDutSummaryTable",
    "_resolveDutTemperatureFor",
    "onPartIdTempRegexChanged",
    "updateGDR_DTR_Table",
    "updateTestDataTable",
    "_readWaferIndexMap",
)

# deps/loader.py — Task 2: the load pipeline, verbatim (issue #81).
LOADER_MIXIN_METHODS = (
    "callFileLoader",
    "restorePreviousSession",
    "loadDatabase",
    "updateData",
    "updateStatus",
    "updateLoadStatus",
    "startIndexStatusPolling",
    "pollIndexStatus",
    "onLoaderFinished",
    "onLoaderProgress",
    "onTerminateLoad",
    "onLoadState",
    "markAbandoned",
    "onLoadEnd",
    "clearAbandonedLoad",
    "onException",
)

# deps/panel/stats_panel.py — Task 4: the Test Statistics dock content, verbatim (issue #81).
STATS_PANEL_MIXIN_METHODS = (
    "updateStatTableContent",
    "isTestFail",
    "clearTestItemBG",
)

# deps/panel/charts_tabs.py — Task 5: the chart tabs, verbatim (issue #81).
CHARTS_TABS_MIXIN_METHODS = (
    "_cancelChartBuild",
    "_startChartBuild",
    "_updateChartBuildProgress",
    "_addChartToLayout",
    "_chartBuildSlice",
    "_finishChartBuild",
    "_stopChartBuild",
    "genPlot",
    "updateTabContent",
    "onSelect",
    "clearCurrentTab",
    "clearAllContents",
)

# deps/dut_selection.py — Task 6: the DUT exclusion pipeline, verbatim (issue #81).
DUT_SELECTION_MIXIN_METHODS = (
    "_selectedDutSummaryPairs",
    "onExcludeDut_DS",
    "addManualDutExclusions",
    "onExcludeDuts_TrendHisto",
    "onExcludeDuts_Wafer",
    "onResetExcludedDuts",
    "_activeDutExclusion",
    "_activeResultExclusion",
    "_activeManualExclusion",
)

# deps/panel/filters_panel.py — Task 7: the complete issue-#69 Filters-dock
# surface, verbatim (issue #81). SEARCH_FOCUS_SHORTCUT relocates there too
# (both the staying __init__ and the moved _focusTestSearch/_retranslate
# FiltersPanel read it) and STDF-Viewer.py re-imports it.
FILTERS_PANEL_MIXIN_METHODS = (
    "init_TestList",
    "connectCheckbox",
    "_buildFileSelectionScrollUI",
    "refreshFileCheckbox",
    "_applyFilesPreferredHeight",
    "_onFilesSectionCollapsed",
    "_buildTemperatureSelectionUI",
    "refreshTemperatureCheckbox",
    "getCheckedTemperatures",
    "_hasTemperatureFilter",
    "refreshSiteCheckbox",
    "refreshHeadCheckbox",
    "getCheckedFiles",
    "refreshWaferList",
    "updateModelContent",
    "getSupersedeMode",
    "isLatestOnly",
    "isKeepAllRuns",
    "isMatchWaferXY",
    "getResultMode",
    "isExcludeAborted",
    "_hasResultFilter",
    "_dutBadgeCounts",
    "_syncDutSelectionWidgets",
    "_updateExcludedDutsBadge",
    "_buildExcludedDutsTooltip",
    "_updateSectionCounts",
    "_retranslateFiltersPanel",
    "_updateSearchCount",
    "_focusTestSearch",
    "toggleSite",
    "toggleHeads",
    "getCheckedHeads",
    "getCheckedSites",
    "getSelectedTests",
    "refreshTestList",
    "_sortedTestList",
    "refreshCorrelationCombo",
    "_buildCorrelationPickerUI",
    "_setCorrelationTabVisible",
    "_onCorrelationPickerChanged",
)


def _main_source():
    return MAIN.read_text(encoding="utf-8")


def _assert_wiring_pins_hold(source):
    """The pinned method order in STDF-Viewer.py never leaves the entry
    file: the three wiring pairs TestMainWindowWiring splits on keep
    their source order after every mixin move."""
    assert source.index("def __init__(self):") < source.index("def checkNewVersion(self):")
    assert source.index("def changeLanguage(self") < source.index("def openNewFile(self")
    assert source.index("def onExit(self") < source.index("def getDataInterface(self")


class TestWindowSplit:
    def test_mywindow_composes_reporting_mixin(self, main_window_module):
        from deps.reporting import ReportingMixin

        assert issubclass(main_window_module.MyWindow, ReportingMixin)
        source = _main_source()
        for name in REPORTING_MIXIN_METHODS:
            assert f"def {name}(" not in source
        _assert_wiring_pins_hold(source)

    def test_mywindow_composes_loader_mixin(self, main_window_module):
        from deps.loader import LoaderMixin

        assert issubclass(main_window_module.MyWindow, LoaderMixin)
        source = _main_source()
        for name in LOADER_MIXIN_METHODS:
            assert f"def {name}(" not in source
        _assert_wiring_pins_hold(source)

    def test_mywindow_composes_data_tables_mixin(self, main_window_module):
        from deps.panel.data_tables import DataTablesMixin

        assert issubclass(main_window_module.MyWindow, DataTablesMixin)
        source = _main_source()
        for name in DATA_TABLES_MIXIN_METHODS:
            assert f"def {name}(" not in source
        _assert_wiring_pins_hold(source)

    def test_mywindow_composes_stats_panel_mixin(self, main_window_module):
        from deps.panel.stats_panel import StatsPanelMixin

        assert issubclass(main_window_module.MyWindow, StatsPanelMixin)
        source = _main_source()
        for name in STATS_PANEL_MIXIN_METHODS:
            assert f"def {name}(" not in source
        _assert_wiring_pins_hold(source)

    def test_mywindow_composes_charts_tabs_mixin(self, main_window_module):
        from deps.panel.charts_tabs import ChartsTabsMixin

        assert issubclass(main_window_module.MyWindow, ChartsTabsMixin)
        source = _main_source()
        for name in CHARTS_TABS_MIXIN_METHODS:
            assert f"def {name}(" not in source
        _assert_wiring_pins_hold(source)

    def test_mywindow_composes_dut_selection_mixin(self, main_window_module):
        from deps.dut_selection import DutSelectionMixin

        assert issubclass(main_window_module.MyWindow, DutSelectionMixin)
        source = _main_source()
        for name in DUT_SELECTION_MIXIN_METHODS:
            assert f"def {name}(" not in source
        _assert_wiring_pins_hold(source)

    def test_mywindow_composes_filters_panel_mixin(self, main_window_module):
        from deps.panel.filters_panel import FiltersPanelMixin

        assert issubclass(main_window_module.MyWindow, FiltersPanelMixin)
        source = _main_source()
        for name in FILTERS_PANEL_MIXIN_METHODS:
            assert f"def {name}(" not in source
        # the Ctrl+F constant relocates into the mixin; the entry file keeps
        # resolving it through the re-import (__init__ and test_ctrl_f_* read
        # it there) while its definition leaves the source
        assert main_window_module.SEARCH_FOCUS_SHORTCUT == "Ctrl+F"
        assert 'SEARCH_FOCUS_SHORTCUT = "Ctrl+F"' not in source
        _assert_wiring_pins_hold(source)
