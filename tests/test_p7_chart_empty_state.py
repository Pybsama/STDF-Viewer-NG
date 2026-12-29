"""Offscreen Qt tests for issue #71 — ChartEmptyState (P7 item 1).

The empty chart state replaces the blank white field the chart area used
to render before any test is selected, and the silent blank left behind
when a selection yields no data. These tests pin the widget's public API
and that it actually paints (a solid rectangle would be the regression
the issue calls out — maximum glare in dark mode).

Spec: docs/superpowers/specs/2026-12-29-p7-states-feedback-design.md
"""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PyQt5 import QtWidgets

from deps.theme import build_dark_palette, build_light_palette

# ---------------------------------------------------------------------------
# Task 2: the layout-level empty-state hook in ChartsTabsMixin
# (deps/panel/charts_tabs.py). Holder pattern copied from
# tests/test_chart_build_batching.py — real mixin methods on a
# SimpleNamespace with a fake ui and real QVBoxLayouts.
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def main_window_module():
    """Import the dashed-name STDF-Viewer.py via importlib (conftest pattern)
    so the real ChartsTabsMixin methods can bind onto a holder."""
    import importlib.util
    from pathlib import Path

    main_script = Path(__file__).resolve().parent.parent / "STDF-Viewer.py"
    spec = importlib.util.spec_from_file_location(
        "stdf_viewer_main_mod_p7t2", main_script
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _empty_holder(main_window_module, qapp, tests=None, current_tab=None):
    """A holder whose genPlot returns None (fully-empty data) — both the
    "no test selected" and the "selection yields nothing" cases funnel
    through a finished build with an empty tab layout."""
    from types import MethodType, SimpleNamespace
    from unittest.mock import MagicMock

    from deps.SharedSrc import tab

    holder = SimpleNamespace()
    win = QtWidgets.QMainWindow()
    holder._win = win
    holder.currentTab = current_tab if current_tab is not None else tab.Trend
    holder.tests = list(tests) if tests is not None else []
    holder.calls = []
    holder.statuses = []
    holder._fileLoading = False
    holder.CHART_BUILD_SLICE_MS = main_window_module.MyWindow.CHART_BUILD_SLICE_MS
    progress = QtWidgets.QProgressBar(win)
    progress.setMaximum(10000)
    holder.ui = SimpleNamespace(
        tabControl=SimpleNamespace(currentIndex=lambda: holder.currentTab),
        loaderProgress=progress,
        stopLoadButton=QtWidgets.QToolButton(win),
    )
    holder.tab_dict = {}
    for t in tab:
        container = QtWidgets.QWidget(win)
        layout = QtWidgets.QVBoxLayout(container)
        holder.tab_dict[t] = {"layout": layout, "scroll": None}
    holder.data_interface = MagicMock()
    holder.data_interface.hasTemperatureSplit.return_value = False
    holder.getCheckedSites = lambda: [-1]
    holder.getCheckedHeads = lambda: [1]
    holder.getCheckedFiles = lambda: [0]
    holder.getCheckedTemperatures = lambda: []
    holder._activeDutExclusion = lambda files: None
    holder.isKeepAllRuns = lambda: False
    holder.getSelectedTests = lambda: list(holder.tests)
    holder.tr = lambda s: s
    holder.statusBar = lambda: SimpleNamespace(showMessage=lambda *a: None)
    holder.updateStatus = lambda msg, **kw: holder.statuses.append(msg)
    holder.updateTestDataTable = lambda: None
    holder.tmodel_dut = MagicMock()
    holder.proxyModel_tmodel_dut = MagicMock()

    def genPlot(testTuple, head, selectSites, tabType, selectFiles,
                dut_exclusion=None, include_superseded=False, select_temps=None):
        holder.calls.append((testTuple, head))
        return None  # fully-empty data — the funnel case

    holder.genPlot = genPlot
    for name in (
        "updateTabContent",
        "clearCurrentTab",
        "_cancelChartBuild",
        "_startChartBuild",
        "_chartBuildSlice",
        "_updateChartBuildProgress",
        "_addChartToLayout",
        "_finishChartBuild",
        "_emptyStateMessage",
        "_insertEmptyStateIfNeeded",
        "_statusZone",
    ):
        method = getattr(main_window_module.MyWindow, name, None)
        if method is not None:
            setattr(holder, name, MethodType(method, holder))
    return holder


def _drain(qapp, holder):
    for _ in range(200):
        qapp.processEvents()
        if not getattr(holder, "_chartBuildActive", False):
            qapp.processEvents()
            break


def _layout_widgets(layout):
    return [layout.itemAt(i).widget() for i in range(layout.count())]


class TestEmptyStateHook:
    def test_no_selection_shows_message_a(self, qapp, main_window_module):
        """No tests selected → "Select a test to plot" with the Filters hint."""
        from deps.SharedSrc import tab

        holder = _empty_holder(main_window_module, qapp, tests=[])
        holder.updateTabContent()
        widgets = _layout_widgets(holder.tab_dict[tab.Trend]["layout"])
        states = [w for w in widgets if isinstance(w, ChartEmptyState)]
        assert len(states) == 1
        assert states[0].title() == "Select a test to plot"
        assert "Filters panel" in states[0].hint()

    def test_invalid_selection_shows_message_b(self, qapp, main_window_module):
        """Tests selected but every genPlot returns None → message B."""
        from deps.SharedSrc import tab

        holder = _empty_holder(main_window_module, qapp, tests=[(1, 0, "T1")])
        holder.updateTabContent()
        _drain(qapp, holder)
        widgets = _layout_widgets(holder.tab_dict[tab.Trend]["layout"])
        states = [w for w in widgets if isinstance(w, ChartEmptyState)]
        assert len(states) == 1
        assert states[0].title() == "No data for this selection"

    def test_valid_chart_shows_no_empty_state(self, qapp, main_window_module):
        """A real chart in the layout → no empty state alongside it."""
        from deps.SharedSrc import tab

        holder = _empty_holder(main_window_module, qapp, tests=[(1, 0, "T1")])

        def genPlot(*args, **kwargs):
            holder.calls.append(args[:2])
            return QtWidgets.QGraphicsView()

        holder.genPlot = genPlot
        holder.updateTabContent()
        _drain(qapp, holder)
        widgets = _layout_widgets(holder.tab_dict[tab.Trend]["layout"])
        assert not any(isinstance(w, ChartEmptyState) for w in widgets)
        assert widgets  # the chart itself is there

    def test_wafer_variant_message(self, qapp, main_window_module):
        """Wafer tab with no wafer selected → the wafer copy."""
        from deps.SharedSrc import tab

        holder = _empty_holder(main_window_module, qapp, tests=[], current_tab=tab.Wafer)
        holder.updateTabContent()
        widgets = _layout_widgets(holder.tab_dict[tab.Wafer]["layout"])
        states = [w for w in widgets if isinstance(w, ChartEmptyState)]
        assert len(states) == 1
        assert states[0].title() == "Select a wafer to plot"

    def test_exactly_one_empty_state_no_duplicates(self, qapp, main_window_module):
        """A second updateTabContent must not stack a second empty state."""
        from deps.SharedSrc import tab

        holder = _empty_holder(main_window_module, qapp, tests=[])
        holder.updateTabContent()
        holder.updateTabContent()
        widgets = _layout_widgets(holder.tab_dict[tab.Trend]["layout"])
        states = [w for w in widgets if isinstance(w, ChartEmptyState)]
        assert len(states) == 1


@pytest.fixture(scope="module")
def qapp():
    app = QtWidgets.QApplication.instance()
    if app is None:
        app = QtWidgets.QApplication([])
    return app


def test_texts_and_api(qapp):
    """The constructor takes title+hint; setTitle/setHint swap the copy."""
    w = ChartEmptyState("Select a test to plot", "Pick a test in the Filters panel")
    assert w.title() == "Select a test to plot"
    assert w.hint() == "Pick a test in the Filters panel"
    w.setTitle("No data for this selection")
    w.setHint("Adjust the filters")
    assert w.title() == "No data for this selection"
    assert w.hint() == "Adjust the filters"


def test_paints_nonblank_in_both_palettes(qapp):
    """A grab must not be one solid rectangle: glyph/labels really paint,
    under both the dark and the light palette (issue #71 acceptance)."""
    for pal in (build_dark_palette(), build_light_palette()):
        w = ChartEmptyState("Select a test to plot", "Pick a test in the Filters panel")
        w.setPalette(pal)
        w.resize(400, 240)
        img = w.grab().toImage()
        # sample the whole canvas on a grid: the intent is "the grab is
        # not one solid rectangle" (glyph + labels painted somewhere)
        colors = set()
        for x in range(0, w.width(), 4):
            for y in range(0, w.height(), 4):
                c = img.pixelColor(x, y)
                colors.add((c.red(), c.green(), c.blue()))
        assert len(colors) > 1, f"empty state rendered blank under {pal}"


from deps.ui.chart_empty_state import ChartEmptyState  # noqa: E402  (after env setup)

# ---------------------------------------------------------------------------
# Live-use fix #4 (user report, screenshot): the generated form pins
# "background-color: white" on the six chart scroll areas — a widget-level
# stylesheet beats every ancestor rule, so the empty state sat on a glaring
# white field in dark mode. Runtime fork code must replace it.
# ---------------------------------------------------------------------------


class TestChartTabPageTheme:
    def test_chart_tab_page_is_dark_in_dark_mode(self, qapp):
        """style_chart_tabs replaces the form's white pin with
        palette(window); under the dark theme the page grabs dark.

        The probe uses apply_theme (a bare app setPalette does not
        re-polish stylesheet caches) and then restores the EXACT previous
        palette object AND stylesheet string, flushing the re-polish —
        leaving the shared qapp byte-identical for later palette-
        sensitive tests (test_stats_toolbar swaps palettes and assumes
        an untouched app).
        """
        from deps.theme import (
            _refresh_stylesheet_widgets,
            apply_theme,
            style_chart_tabs,
        )
        from deps.ui.forms.stdfViewer_MainWindows import Ui_MainWindow

        win = QtWidgets.QMainWindow()
        ui = Ui_MainWindow()
        ui.setupUi(win)
        win.ui = ui
        win.tab_dict = {
            "trend": {"scroll": ui.scrollArea_trend, "layout": ui.verticalLayout_trend},
        }
        style_chart_tabs(win)
        previousPalette = qapp.palette()
        previousQss = qapp.styleSheet()
        apply_theme(qapp, "Dark")
        try:
            win.resize(300, 200)
            win.show()
            qapp.processEvents()
            # (20,20) sits inside the 8px rounded corner + 1px hairline,
            # so this probes the themed surface, not the clipped corner
            c = ui.scrollArea_trend.grab().toImage().pixelColor(20, 20)
            rgb = (c.red(), c.green(), c.blue())
            assert rgb != (255, 255, 255), "chart tab page still white in dark mode"
            assert sum(rgb) < 200, f"chart tab page not dark: {rgb}"
        finally:
            qapp.setPalette(previousPalette)
            qapp.setStyleSheet(previousQss)
            _refresh_stylesheet_widgets(qapp)
            win.close()
            win.deleteLater()

    def test_scroll_area_stylesheet_no_longer_pins_white(self, qapp):
        """The replacement drops the FORM's white pin (palette-driven rules
        re-resolve on a live theme switch). A literal white remains only in
        the chart-card rule — charts keep their own canvas (issue #51),
        and that white is deliberate."""
        from deps.theme import style_chart_tabs
        from deps.ui.forms.stdfViewer_MainWindows import Ui_MainWindow

        win = QtWidgets.QMainWindow()
        ui = Ui_MainWindow()
        ui.setupUi(win)
        win.ui = ui
        win.tab_dict = {
            "trend": {"scroll": ui.scrollArea_trend, "layout": ui.verticalLayout_trend},
        }
        assert "background-color: white" in ui.scrollArea_trend.styleSheet()  # form pin
        style_chart_tabs(win)
        qss = ui.scrollArea_trend.styleSheet()
        assert "background-color: white" not in qss  # the form's pin is gone
        assert "palette(window)" in qss
        win.deleteLater()


# ---------------------------------------------------------------------------
# Live-use fix #5 (user request): the charts area gets the mockup's rounded
# corners — QScrollArea border-radius + palette(mid) hairline, contents
# transparent so the rounded surface is what shows
# ---------------------------------------------------------------------------


class TestChartAreaRounded:
    def test_scroll_area_rounded_and_bordered(self, qapp):
        """The runtime replacement carries the mockup's panel chrome:
        8px radius + palette(mid) hairline; contents stay transparent so
        the rounded surface shows through."""
        from deps.theme import style_chart_tabs
        from deps.ui.forms.stdfViewer_MainWindows import Ui_MainWindow

        win = QtWidgets.QMainWindow()
        ui = Ui_MainWindow()
        ui.setupUi(win)
        win.ui = ui
        win.tab_dict = {
            "trend": {"scroll": ui.scrollArea_trend, "layout": ui.verticalLayout_trend},
        }
        style_chart_tabs(win)
        qss = ui.scrollArea_trend.styleSheet()
        assert "border-radius" in qss
        assert "palette(mid)" in qss
        assert "background: transparent" in qss  # contents, not painted white

    def test_corner_is_clipped_and_surface_is_theme(self, qapp):
        """Geometry proof: the (2,2) corner pixel is transparent (clipped by
        the radius) while an inset surface pixel is the dark theme color."""
        from deps.theme import (
            _refresh_stylesheet_widgets,
            apply_theme,
            style_chart_tabs,
        )
        from deps.ui.forms.stdfViewer_MainWindows import Ui_MainWindow

        win = QtWidgets.QMainWindow()
        ui = Ui_MainWindow()
        ui.setupUi(win)
        win.ui = ui
        win.tab_dict = {
            "trend": {"scroll": ui.scrollArea_trend, "layout": ui.verticalLayout_trend},
        }
        style_chart_tabs(win)
        previousPalette = qapp.palette()
        previousQss = qapp.styleSheet()
        apply_theme(qapp, "Dark")
        try:
            win.resize(300, 200)
            win.show()
            qapp.processEvents()
            img = ui.scrollArea_trend.grab().toImage()
            corner = img.pixelColor(2, 2)
            surface = img.pixelColor(20, 20)
            assert corner.alpha() < 128, f"corner not clipped by the radius: alpha {corner.alpha()}"
            surface_rgb = (surface.red(), surface.green(), surface.blue())
            assert sum(surface_rgb) < 200, f"surface not dark: {surface_rgb}"
        finally:
            qapp.setPalette(previousPalette)
            qapp.setStyleSheet(previousQss)
            _refresh_stylesheet_widgets(qapp)
            win.close()
            win.deleteLater()


# ---------------------------------------------------------------------------
# Live-use fix #6 (user request): single thin hairline (the frame border +
# viewport surface edge read as one bold doubled line) and the chart canvases
# themselves rounded — pyqtgraph's opaque brush paints square corners over
# the panel, so the canvas goes transparent and the rounded card surface
# shows through (exports render the scene → PNGs composite on white sheets)
# ---------------------------------------------------------------------------


class TestSingleHairlineAndChartCards:
    def test_frame_borderless_single_viewport_hairline(self, qapp):
        """The frame carries no border; exactly one 1px hairline lives on
        the viewport — thin like every other border in the app."""
        from deps.theme import style_chart_tabs
        from deps.ui.forms.stdfViewer_MainWindows import Ui_MainWindow

        win = QtWidgets.QMainWindow()
        ui = Ui_MainWindow()
        ui.setupUi(win)
        win.ui = ui
        win.tab_dict = {
            "trend": {"scroll": ui.scrollArea_trend, "layout": ui.verticalLayout_trend},
        }
        style_chart_tabs(win)
        qss = ui.scrollArea_trend.styleSheet()
        assert "border: none" in qss  # frame borderless
        assert qss.count("border: 1px solid palette(mid)") == 1  # one hairline

    def test_chart_views_get_the_card_rule(self, qapp):
        """The stylesheet rounds the chart viewports (white card, 7px) so
        rendered charts keep the panel's rounded corners."""
        from deps.theme import style_chart_tabs
        from deps.ui.forms.stdfViewer_MainWindows import Ui_MainWindow

        win = QtWidgets.QMainWindow()
        ui = Ui_MainWindow()
        ui.setupUi(win)
        win.ui = ui
        win.tab_dict = {
            "trend": {"scroll": ui.scrollArea_trend, "layout": ui.verticalLayout_trend},
        }
        style_chart_tabs(win)
        qss = ui.scrollArea_trend.styleSheet()
        assert "QScrollArea GraphicViewWithMenu > QWidget" in qss
        assert "background: white" in qss

    def test_chart_canvas_brush_is_transparent(self, qapp):
        """pyqtgraph's own canvas brush must not paint — it fills square
        corners over the rounded panel."""
        from deps.ChartWidgets import TrendChart

        c = TrendChart()
        assert c.backgroundBrush().color().alpha() == 0
        c.deleteLater()
