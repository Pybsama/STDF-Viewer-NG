"""Offscreen Qt tests for issue #71 — load gating + loader zone wiring.

The gating half pins the shipped onLoadState behavior (six non-essential
actions disabled mid-parse, Stop active, all restored on completion)
against the REAL generated form — the suite's first use of
Ui_MainWindow.setupUi for gating — so a form-level rename can never
silently pass. The wiring half drives the new status-zone calls
(load-state dot, chip phase label) from the loader.

Spec: docs/superpowers/specs/2026-12-29-p7-states-feedback-design.md
"""

import os
from types import MethodType, SimpleNamespace
from unittest.mock import MagicMock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PyQt5 import QtWidgets

from deps.ui.forms.stdfViewer_MainWindows import Ui_MainWindow
from deps.ui.status_zone import StatusContextZone

GATED_ACTIONS = (
    "actionOpen",
    "actionMerge",
    "actionFailMarker",
    "actionExport",
    "actionLoad_Session",
    "actionSave_Session",
)


@pytest.fixture(scope="module")
def qapp():
    app = QtWidgets.QApplication.instance()
    if app is None:
        app = QtWidgets.QApplication([])
    return app


@pytest.fixture(scope="module")
def main_window_module():
    import importlib.util
    from pathlib import Path

    main_script = Path(__file__).resolve().parent.parent / "STDF-Viewer.py"
    spec = importlib.util.spec_from_file_location("stdf_viewer_main_mod_p7t6", main_script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _gating_holder(qapp, main_window_module):
    """Real generated form + the real onLoadState/callFileLoader, on a
    holder that stubs only window state (test_selection_panel pattern)."""
    win = QtWidgets.QMainWindow()
    ui = Ui_MainWindow()
    ui.setupUi(win)
    win.ui = ui
    holder = SimpleNamespace(win=win, ui=ui)
    # the load-state flags MyWindow.__init__ owns
    holder._dbProduced = False
    holder._fileLoading = False
    holder._preDB = ""
    holder._abandoned = False
    holder._closeOnFinish = False
    holder._pendingMergedLoad = None
    holder.data_interface = None
    holder.tr = lambda s: s
    holder.applyFileInfoRows = lambda rows, **kw: None
    # the restore tail (abandoned-load rollback / header refresh) is not
    # the unit under test here — gating is
    holder.onLoadEnd = lambda: None
    # _cancelChartBuild only resets the batch attrs — provide them
    holder._chartBuildGen = 0
    holder._chartBuildActive = False
    holder._chartBuildQueue = []
    holder._chartBuildLayout = None
    holder._chartBuildCtx = None
    holder._chartBuildTotal = 0
    holder._chartBuildBuilt = 0
    for name in ("_cancelChartBuild",):
        setattr(
            holder,
            name,
            MethodType(getattr(main_window_module.MyWindow, name), holder),
        )
    for name in ("onLoadState", "callFileLoader"):
        setattr(
            holder,
            name,
            MethodType(getattr(main_window_module.LoaderMixin, name), holder),
        )
    yield holder
    win.close()
    win.deleteLater()


@pytest.fixture()
def gating_holder(qapp, main_window_module):
    yield from _gating_holder(qapp, main_window_module)


class TestLoadGating:
    def test_load_gates_actions_and_restores(self, qapp, gating_holder):
        """Mid-parse: the six non-essential actions are disabled, Stop is
        active, the selection panel is locked. On completion: all restore."""
        holder = gating_holder
        holder.onLoadState(True)
        for name in GATED_ACTIONS:
            assert not getattr(holder.ui, name).isEnabled(), name
        assert holder.ui.stopLoadButton.isEnabled()
        assert holder.ui.stopLoadButton.isVisibleTo(holder.win)
        assert not holder.ui.Selection_stackedWidget.isEnabled()

        holder._dbProduced = True
        holder.data_interface = MagicMock(dbConnected=False)
        holder.onLoadState(False)
        for name in GATED_ACTIONS:
            assert getattr(holder.ui, name).isEnabled(), name

    def test_load_state_dot_tracks_transitions(self, qapp, gating_holder):
        """The zone dot: loading → amber on start; disconnected → idle on
        the way back; a connected database → ready."""
        holder = gating_holder
        zone = StatusContextZone(holder.win)
        holder.statusZone = zone

        holder.onLoadState(True)
        assert zone.load_state() == "loading"
        holder._dbProduced = True
        holder.data_interface = MagicMock(dbConnected=False)
        holder.onLoadState(False)
        assert zone.load_state() == "idle"

        holder._dbProduced = True
        holder.data_interface = MagicMock(dbConnected=True)
        holder.onLoadState(True)
        holder.onLoadState(False)
        assert zone.load_state() == "ready"

    def test_zoneless_holder_still_gates(self, qapp, gating_holder):
        """Holders without statusZone (all pre-existing tests) must gate
        identically — the new calls are getattr-guarded."""
        holder = gating_holder
        holder.onLoadState(True)
        for name in GATED_ACTIONS:
            assert not getattr(holder.ui, name).isEnabled(), name
        holder.data_interface = MagicMock(dbConnected=True)
        holder.onLoadState(False)


class TestChipPhase:
    def test_chip_phase_from_batch(self, qapp, gating_holder):
        """callFileLoader labels the chip with the batch size before the
        parse starts (multi-file groups count every file)."""
        holder = gating_holder
        chip = MagicMock()
        holder.ui.loaderProgress = chip
        recorded = []
        holder.loader = SimpleNamespace(loadFile=lambda p: recorded.append(p))
        holder.callFileLoader([["/a/sim1.stdf"], ["/a/sim2.stdf", "/a/sim3.stdf"]])
        assert recorded == [[["/a/sim1.stdf"], ["/a/sim2.stdf", "/a/sim3.stdf"]]]
        chip.set_phase.assert_called_once_with("Loading 3 files…")

    def test_chip_phase_single_file(self, qapp, gating_holder):
        """One file → the basename, not a count."""
        holder = gating_holder
        chip = MagicMock()
        holder.ui.loaderProgress = chip
        holder.loader = SimpleNamespace(loadFile=lambda p: None)
        holder.callFileLoader([["/a/sim3.stdf"]])
        chip.set_phase.assert_called_once_with("Loading sim3.stdf…")

    def test_chip_phase_real_facade(self, qapp, gating_holder):
        """The phase lands on a real LoadChip (protocol-compatible with the
        form's loaderProgress the call sites address)."""
        from deps.ui.status_zone import LoadChip

        holder = gating_holder
        holder.ui.loaderProgress = LoadChip(holder.win)
        holder.loader = SimpleNamespace(loadFile=lambda p: None)
        holder.callFileLoader([["/a/sim1.stdf"], ["/a/sim2.stdf"]])
        assert holder.ui.loaderProgress.phase_label_text() == "Loading 2 files…"
