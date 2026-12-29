"""Offscreen Qt tests for issue #71 — the status-bar zone widgets.

Covers the LoadChip facade (Task 3) and the StatusContextZone composite
(Task 4): the load progress becomes a labelled chip, and the status bar
gains permanent context (load-state dot, counts, selection, render time)
that transient messages never blank out.

Spec: docs/superpowers/specs/2026-12-29-p7-states-feedback-design.md
"""

import os
from types import MethodType, SimpleNamespace
from unittest.mock import MagicMock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PyQt5 import QtTest, QtWidgets

from deps.ui.status_zone import LoadChip, StatusContextZone, format_selection


@pytest.fixture(scope="module")
def qapp():
    app = QtWidgets.QApplication.instance()
    if app is None:
        app = QtWidgets.QApplication([])
    return app


class TestLoadChip:
    def test_chip_protocol(self, qapp):
        """The loaderProgress protocol the six existing call sites use:
        setValue (0-10000), setFormat (accepted, ignored), show/hide —
        plus the new phase label."""
        chip = LoadChip()
        chip.set_phase("Loading 3 files…")
        chip.setValue(6400)
        chip.setFormat("%.2f%%")
        assert chip.percent_label_text() == "64%"
        assert chip.phase_label_text() == "Loading 3 files…"
        chip.hide()
        assert not chip.isVisibleTo(chip.parentWidget() or chip)

    def test_chip_default_phase_and_maximum(self, qapp):
        """A fresh chip reads Loading / 0% and reports the 10000 maximum
        the loader pipeline expects."""
        chip = LoadChip()
        assert chip.phase_label_text() == "Loading"
        assert chip.percent_label_text() == "0%"
        assert chip.getMaximum() == 10000

    def test_chip_clamps_out_of_range_values(self, qapp):
        """onLoaderProgress sends min(num, 10000) but chart-build math can
        still divide by a zero total → setValue(0); negative and >10000
        inputs must clamp, not corrupt the track or the label."""
        chip = LoadChip()
        chip.setValue(-5)
        assert chip.percent_label_text() == "0%"
        chip.setValue(20000)
        assert chip.percent_label_text() == "100%"


# ---------------------------------------------------------------------------
# Task 4: the StatusContextZone composite
# ---------------------------------------------------------------------------


class TestStatusContextZone:
    def test_transient_timeout(self, qapp):
        """A timed message shows, then clears — without blanking the
        permanent zones (the bug being fixed)."""
        zone = StatusContextZone()
        zone.show_transient("Loading STD file...", 80)
        assert zone.transient_text() == "Loading STD file..."
        QtTest.QTest.qWait(200)
        assert zone.transient_text() == ""

    def test_transient_sticky(self, qapp):
        """duration 0 = sticky, exactly the legacy showMessage semantics."""
        zone = StatusContextZone()
        zone.show_transient("msg", 0)
        QtTest.QTest.qWait(150)
        assert zone.transient_text() == "msg"

    def test_transient_replaces_and_stops_pending_timeout(self, qapp):
        """A sticky message after a timed one must survive past the old
        deadline (the timer is stopped/restarted per message)."""
        zone = StatusContextZone()
        zone.show_transient("timed", 50)
        zone.show_transient("sticky", 0)
        QtTest.QTest.qWait(200)
        assert zone.transient_text() == "sticky"

    def test_dot_and_counts(self, qapp):
        """Counts render with thousands separators; clearing the counts
        returns the zone to its no-database copy."""
        zone = StatusContextZone()
        zone.set_load_state("loading")
        zone.set_counts(2, 1234, 12)
        assert "2" in zone.counts_text()
        assert "1,234" in zone.counts_text()
        assert "12" in zone.counts_text()
        zone.set_counts(None, None, None)
        assert zone.counts_text() == "No files loaded"

    def test_load_state_accessors(self, qapp):
        """The three states are addressable and reported back."""
        zone = StatusContextZone()
        assert zone.load_state() == "idle"
        zone.set_load_state("loading")
        assert zone.load_state() == "loading"
        zone.set_load_state("ready")
        assert zone.load_state() == "ready"

    def test_selection_formatting_and_elide(self, qapp):
        """0 tests → None; 1 → number · name; many → count; long names
        elide with a middle ellipsis."""
        assert format_selection([], False) is None
        assert (
            format_selection([(1136, 0, "Continuity_gate")], False)
            == "Selected: 1136 · Continuity_gate"
        )
        assert format_selection([(1, 0, "a"), (2, 0, "b")], False) == "Selected: 2 tests"
        long = format_selection([(1, 0, "x" * 60)], False)
        assert len(long) < 70
        assert "…" in long

    def test_wafer_selection_formatting(self, qapp):
        """Wafer tuples are (index, fid, name) — the name is the identity."""
        assert format_selection([(-2, -2, "wafer7")], True) == "Selected: wafer7"

    def test_selection_pill_none_shows_no_selection(self, qapp):
        """None → 'No selection' in the pill."""
        zone = StatusContextZone()
        zone.set_selection(None)
        assert zone.selection_text() == "No selection"
        zone.set_selection("Selected: 1136 · sim3_ref")
        assert zone.selection_text() == "Selected: 1136 · sim3_ref"

    def test_render_label(self, qapp):
        """One decimal, 'Render X.X s'; None hides it."""
        zone = StatusContextZone()
        assert zone.render_text() is None
        zone.set_render(0.42)
        assert zone.render_text() == "Render 0.4 s"
        zone.set_render(None)
        assert zone.render_text() is None

    def test_clear_transient(self, qapp):
        zone = StatusContextZone()
        zone.show_transient("msg", 0)
        zone.clear_transient()
        assert zone.transient_text() == ""


# ---------------------------------------------------------------------------
# Task 5: P7StatusBar routing + the installer, against the real form
# ---------------------------------------------------------------------------


@pytest.fixture()
def form_window(qapp):
    """A bare main window carrying the real generated form (house pattern:
    no test builds a live MyWindow)."""
    from deps.ui.forms.stdfViewer_MainWindows import Ui_MainWindow

    win = QtWidgets.QMainWindow()
    ui = Ui_MainWindow()
    ui.setupUi(win)
    win.ui = ui  # keep the ui (and its children) alive with the window
    yield win, ui
    win.close()
    win.deleteLater()


class TestP7StatusBarInstaller:
    def test_installer_swaps_bar_and_preserves_children(self, qapp, form_window):
        """The installer must rescue stopLoadButton BEFORE the old bar is
        deleted (review-focus risk 1), rebind loaderProgress to the chip,
        and leave [zone][chip][stop] as the permanent cluster."""
        from deps.ui.status_zone import P7StatusBar, install_status_feedback

        win, ui = form_window
        oldProgress = ui.loaderProgress
        zone = install_status_feedback(win)

        assert isinstance(win.statusBar(), P7StatusBar)
        # the rescued stop button now lives on the new bar
        assert ui.stopLoadButton.parentWidget() is win.statusBar()
        # the facade rebind happened: loaderProgress is a LoadChip, not
        # the form's bare progress bar
        from deps.ui.status_zone import LoadChip as _Chip

        assert isinstance(win.ui.loaderProgress, _Chip)
        assert win.ui.loaderProgress is not oldProgress
        # permanent order [zone][chip][stop]
        permanent = win.statusBar().permanentWidgetsOrderHint()
        assert [w.objectName() or type(w).__name__ for w in permanent] == [
            "StatusContextZone",
            "LoadChip",
            "stopLoadButton",
        ]
        assert zone is win.statusZone

    def test_show_message_routes_into_the_zone(self, qapp, form_window):
        """showMessage keeps its signature and lands in the zone's middle
        label — the composite starts at x=0 so the native message rect is
        empty (no double draw)."""
        from deps.ui.status_zone import install_status_feedback

        win, _ui = form_window
        zone = install_status_feedback(win)
        win.statusBar().showMessage("Database index ready", 0)
        assert zone.transient_text() == "Database index ready"
        win.statusBar().clearMessage()
        assert zone.transient_text() == ""

    def test_loader_progress_protocol_still_works(self, qapp, form_window):
        """The six existing call sites' protocol on the rebound chip."""
        from deps.ui.status_zone import install_status_feedback

        win, _ui = form_window
        install_status_feedback(win)
        win.ui.loaderProgress.setValue(6400)
        win.ui.loaderProgress.setFormat("%.2f%%")
        assert win.ui.loaderProgress.percent_label_text() == "64%"
        win.ui.loaderProgress.show()
        win.ui.loaderProgress.hide()


# ---------------------------------------------------------------------------
# Task 7: the chart pipeline's render/pill/phase + data_tables counts,
# driven through the batching holder with a recording statusZone stub
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def batching_module():
    import importlib.util
    from pathlib import Path

    main_script = Path(__file__).resolve().parent.parent / "STDF-Viewer.py"
    spec = importlib.util.spec_from_file_location("stdf_viewer_main_mod_p7t7", main_script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _recording_zone():
    """statusZone stub that records every call (house SimpleNamespace idiom)."""
    zone = SimpleNamespace(calls=[])

    def _record(name):
        def method(*args):
            zone.calls.append((name, *args))

        return method

    zone.set_load_state = _record("set_load_state")
    zone.set_counts = _record("set_counts")
    zone.set_selection = _record("set_selection")
    zone.set_render = _record("set_render")
    return zone


def _batch_holder(main_window_module, qapp, tests, gen_return):
    """The batching holder + a statusZone stub. gen_return: a real widget
    (charts land) or None (everything comes back empty)."""
    from deps.SharedSrc import tab as _tab

    holder = SimpleNamespace()
    win = QtWidgets.QMainWindow()
    holder._win = win
    holder.currentTab = _tab.Trend
    holder.tests = list(tests)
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
    for t in _tab:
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
    holder.updateStatTableContent = lambda: None
    holder.updateTestDataTable = lambda: None
    # the Info branch of updateTabContent touches the dut-summary models
    holder.tmodel_dut = MagicMock()
    holder.proxyModel_tmodel_dut = MagicMock()
    holder.statusZone = _recording_zone()

    def genPlot(testTuple, head, selectSites, tabType, selectFiles,
                dut_exclusion=None, include_superseded=False, select_temps=None):
        holder.calls.append((testTuple, head))
        return gen_return() if callable(gen_return) else gen_return

    holder.genPlot = genPlot
    for name in (
        "updateTabContent",
        "clearCurrentTab",
        "clearAllContents",
        "_cancelChartBuild",
        "_startChartBuild",
        "_chartBuildSlice",
        "_updateChartBuildProgress",
        "_addChartToLayout",
        "_finishChartBuild",
        "_stopChartBuild",
        "_emptyStateMessage",
        "_insertEmptyStateIfNeeded",
        "_statusZone",
    ):
        setattr(
            holder,
            name,
            MethodType(getattr(main_window_module.MyWindow, name), holder),
        )
    return holder


def _drain_build(qapp, holder):
    for _ in range(300):
        qapp.processEvents()
        if not getattr(holder, "_chartBuildActive", False):
            qapp.processEvents()
            break


class TestChartPipelineFeedback:
    def test_render_and_selection_after_build(self, qapp, batching_module):
        """A finished batch reports the wall time and the selection pill."""
        holder = _batch_holder(
            batching_module, qapp, [(1, 0, "T1"), (2, 0, "T2")], QtWidgets.QGraphicsView
        )
        holder.updateTabContent()
        _drain_build(qapp, holder)
        calls = dict(holder.statusZone.calls)
        assert "set_render" in calls
        assert calls["set_render"] >= 0.0
        assert holder.statusZone.calls.count(("set_selection", "Selected: 2 tests")) == 1

    def test_stop_keeps_render(self, qapp, batching_module):
        """Stop with zero charts built must not report a render time —
        the previous value stays visible (review-focus risk 3)."""
        holder = _batch_holder(
            batching_module, qapp, [(1, 0, "T1"), (2, 0, "T2")], QtWidgets.QGraphicsView
        )
        # start the batch, then stop it before any slice runs
        holder.updateTabContent()
        holder._stopChartBuild()
        _drain_build(qapp, holder)
        assert not any(name == "set_render" for name, _ in holder.statusZone.calls)

    def test_chip_phase_during_build(self, qapp, batching_module):
        """The guarded phase call site simply skips a bare QProgressBar —
        old holders (and any pre-chip bar) keep working."""
        holder = _batch_holder(
            batching_module, qapp, [(1, 0, "T1"), (2, 0, "T2")], QtWidgets.QGraphicsView
        )
        holder.updateTabContent()
        _drain_build(qapp, holder)
        assert holder.calls  # the batch ran untouched

    def test_chip_phase_real_facade_during_build(self, qapp, batching_module):
        """With the LoadChip facade in place the phase label updates."""
        from deps.ui.status_zone import LoadChip

        holder = _batch_holder(
            batching_module, qapp, [(1, 0, "T1"), (2, 0, "T2")], QtWidgets.QGraphicsView
        )
        chip = LoadChip(holder._win)
        holder.ui.loaderProgress = chip
        holder.updateTabContent()
        assert holder.ui.loaderProgress.phase_label_text().startswith("Building charts…")
        _drain_build(qapp, holder)

    def test_clear_all_resets_the_zone(self, qapp, batching_module):
        """clearAllContents (database drop) resets dot, counts, pill and
        render to their pre-load state."""
        from deps.SharedSrc import tab as _tab

        holder = _batch_holder(batching_module, qapp, [], None)
        holder.tab_dict = {}
        for t in _tab:
            container = QtWidgets.QWidget(holder._win)
            layout = QtWidgets.QVBoxLayout(container)
            holder.tab_dict[t] = {"layout": layout, "scroll": None}
        holder.clearAllContents()
        calls = holder.statusZone.calls
        assert ("set_load_state", "idle") in calls
        assert ("set_counts", None, None, None) in calls
        assert ("set_selection", None) in calls
        assert ("set_render", None) in calls


class TestFileHeaderCounts:
    def test_counts_from_file_header(self, qapp, batching_module):
        """updateFileHeader feeds the zone the same populations the File
        Info header shows (review-focus risk 5: guarded when disconnected)."""
        holder = _batch_holder(batching_module, qapp, [], None)
        holder.statusZone.calls.clear()
        # spec=DataInterface so the isinstance guard inside updateFileHeader
        # passes (mock __class__ trick, house-idiom)
        from deps.DataInterface import DataInterface as _DI

        di = MagicMock(spec=_DI)
        di.dbConnected = True
        di.num_files = 2
        di.completeTestList = list(range(10))
        di.availableSites = [0, 1, 3, 7]
        di.getFileMetaData.return_value = []
        holder.data_interface = di
        holder.getCheckedFiles = lambda: []
        holder._activeDutExclusion = lambda f: None
        holder._activeResultExclusion = lambda f: None
        holder._activeManualExclusion = lambda f: None
        holder.isKeepAllRuns = lambda: False
        holder.applyFileInfoRows = lambda rows, **kw: None
        # bind the real method onto the holder
        import types as _types

        holder.updateFileHeader = _types.MethodType(
            batching_module.MyWindow.updateFileHeader, holder
        )
        holder.updateFileHeader()
        assert ("set_counts", 2, 10, 4) in holder.statusZone.calls

    def test_disconnected_header_touches_no_zone(self, qapp, batching_module):
        """A disconnected interface (abandoned load path) must not feed
        the zone — review-focus risk 5."""
        holder = _batch_holder(batching_module, qapp, [], None)
        holder.statusZone.calls.clear()
        holder.data_interface = None
        import types as _types

        holder.updateFileHeader = _types.MethodType(
            batching_module.MyWindow.updateFileHeader, holder
        )
        holder.updateFileHeader()  # must not raise
        assert not any(name == "set_counts" for name, _ in holder.statusZone.calls)


# ---------------------------------------------------------------------------
# Live-use fixes (user report 2026-12-29): Bin's fake selection crashed the
# pill ("expected 3, got 0"), and QStatusBarLayout right-clusters the zone
# (never grows it into the left space) — the bar re-asserts the zone's
# geometry so it hugs the window's left edge
# ---------------------------------------------------------------------------


class TestLiveUseFixes:
    def test_bin_fake_selection_is_no_selection(self):
        """Bin tab fakes selTests = [''] — a bare string is not a selection;
        format_selection must return None, not raise unpacking it."""
        assert format_selection([""], False) is None

    def test_bin_tab_build_does_not_raise(self, qapp, batching_module):
        """End-to-end: a Bin-tab build with the fake selection must finish
        without the ValueError the user hit clicking Bin Summary."""
        from deps.SharedSrc import tab as _tab

        holder = _batch_holder(batching_module, qapp, [""], QtWidgets.QGraphicsView)
        holder.currentTab = _tab.Bin
        holder.updateTabContent()
        _drain_build(qapp, holder)
        # the empty-string fake is not a selection: the pill resets
        assert ("set_selection", None) in holder.statusZone.calls

    def test_zone_hugs_window_left(self, qapp, form_window):
        """QStatusBarLayout right-packs permanent widgets — the bar must
        re-assert the zone's geometry so it starts at the window's left
        edge (user report: zone sat mid-bar)."""
        from deps.ui.status_zone import install_status_feedback

        win, _ui = form_window
        zone = install_status_feedback(win)
        win.resize(1200, 700)
        win.show()
        qapp.processEvents()
        assert zone.geometry().left() <= 8, zone.geometry()
        # the right cluster keeps its space: the zone ends before the stop
        # button (the leftmost VISIBLE other while the chip is hidden)
        assert zone.geometry().right() < win.ui.stopLoadButton.geometry().x()

    def test_chip_appearance_shrinks_the_zone(self, qapp, form_window):
        """When the chip shows mid-load it must not clip: the re-flow on
        LayoutRequest bounds the zone to the chip's left edge."""
        from deps.ui.status_zone import install_status_feedback

        win, _ui = form_window
        zone = install_status_feedback(win)
        win.resize(1200, 700)
        win.show()
        qapp.processEvents()
        chip = win.ui.loaderProgress
        chip.set_phase("Loading 3 files…")
        chip.setValue(6400)
        chip.show()
        qapp.processEvents()
        assert zone.geometry().right() < min(
            chip.geometry().x(), win.ui.stopLoadButton.geometry().x()
        )
        assert chip.geometry().right() <= win.width()


# ---------------------------------------------------------------------------
# Live-use fix (user report 2026-12-29 #2): selecting tests on the
# Detailed-Info tab never refreshed the pill — the Info branch of
# updateTabContent returns before the chart-build path that updates it
# ---------------------------------------------------------------------------


class TestInfoTabPill:
    def test_info_tab_selection_updates_pill(self, qapp, batching_module):
        """A selection change on the Info tab must still refresh the pill."""
        from deps.SharedSrc import tab as _tab

        holder = _batch_holder(
            batching_module, qapp, [(1136, 0, "N_P_SINK_V_T25C")], QtWidgets.QGraphicsView
        )
        holder.currentTab = _tab.Info
        holder.updateTabContent()
        assert ("set_selection", "Selected: 1136 · N_P_SINK_V_T25C") in holder.statusZone.calls

    def test_info_tab_empty_selection_resets_pill(self, qapp, batching_module):
        """Deselecting everything on the Info tab must reset the pill."""
        from deps.SharedSrc import tab as _tab

        holder = _batch_holder(batching_module, qapp, [], QtWidgets.QGraphicsView)
        holder.currentTab = _tab.Info
        holder.updateTabContent()
        assert ("set_selection", None) in holder.statusZone.calls


# ---------------------------------------------------------------------------
# Review Finding 6: set_counts's docstring promises "any None → the idle
# copy" — the code must honor it (a partial-None call raised TypeError)
# ---------------------------------------------------------------------------


class TestCountsGuard:
    def test_set_counts_partial_none_is_idle_copy(self, qapp):
        """set_counts(2, None, None) must not raise — the docstring
        promises any-None → the idle copy (review finding 6b)."""
        zone = StatusContextZone()
        zone.set_counts(2, None, None)
        assert zone.counts_text() == "No files loaded"
        zone.set_counts(None, 5, None)
        assert zone.counts_text() == "No files loaded"
        zone.set_counts(2, 10, 4)
        assert "10" in zone.counts_text()


# ---------------------------------------------------------------------------
# Live-use fix #3 (user report): switching to Detailed-Info keeps the
# previous chart tab's render time — Info renders no charts, so the stale
# value must hide until the next real build
# ---------------------------------------------------------------------------


class TestInfoTabRender:
    def test_info_tab_hides_stale_render_time(self, qapp, batching_module):
        """A chart build sets a render time; entering the Info tab must
        hide it (no charts rendered there)."""
        from deps.SharedSrc import tab as _tab

        holder = _batch_holder(
            batching_module, qapp, [(1, 0, "T1")], QtWidgets.QGraphicsView
        )
        holder.updateTabContent()
        _drain_build(qapp, holder)
        assert any(name == "set_render" for name, _ in holder.statusZone.calls)

        holder.currentTab = _tab.Info
        holder.updateTabContent()
        assert ("set_render", None) in holder.statusZone.calls

    def test_info_tab_with_no_prior_render_stays_hidden(self, qapp, batching_module):
        """Info first (no build ever ran): set_render(None) is harmless."""
        from deps.SharedSrc import tab as _tab

        holder = _batch_holder(batching_module, qapp, [], QtWidgets.QGraphicsView)
        holder.currentTab = _tab.Info
        holder.updateTabContent()
        assert ("set_render", None) in holder.statusZone.calls
