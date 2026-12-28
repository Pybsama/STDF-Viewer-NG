"""Tests for NG #1 — dockable sidebar and Test Statistics panels.

Spec: docs/superpowers/specs/2026-12-17-dockable-workspace-design.md
"""

import base64
import os
import tomllib
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
import tomlkit
from PyQt5 import QtCore, QtGui, QtTest, QtWidgets

import deps.workspace as workspace_mod
from deps.CollapsibleSection import (
    CARD_BORDER_RADIUS_PX,
    CARD_PADDING_PX,
    HEADER_HEIGHT_PX,
    STRETCH_OBJECT_NAME,
    CollapsibleSection,
)
from deps.SharedSrc import SettingParams
from deps.ui.forms.stdfViewer_MainWindows import (
    SELECTION_HANDLE_WIDTH_PX,
    Ui_MainWindow,
)
from deps.workspace import (
    DOCK_SIDE_MARGIN_PX,
    FILTERS_SHORTCUT,
    RESET_LAYOUT_SHORTCUT,
    SELECTION_DOCK_OBJECT_NAME,
    STATS_DOCK_OBJECT_NAME,
    STATS_SHORTCUT,
    decode_layout_state,
    decode_section_states,
    decode_splitter_sizes,
    encode_layout_state,
    encode_section_states,
    encode_splitter_sizes,
    install_workspace,
    restore_layout_state,
)

# the six CollapsibleSections the UI file builds into Selection_splitter,
# in splitter order (Task 12: Sites & Heads is Sites + Heads)
SECTION_NAMES = (
    "section_tests",
    "section_files",
    "section_temps",
    "section_sites",
    "section_heads",
    "section_dut",
)


@pytest.fixture()
def qapp():
    app = QtWidgets.QApplication.instance()
    if app is None:
        app = QtWidgets.QApplication([])
    return app


def _native(sequence):
    return QtGui.QKeySequence(sequence).toString(QtGui.QKeySequence.NativeText)


def _make_window():
    window = QtWidgets.QMainWindow()
    ui = Ui_MainWindow()
    ui.setupUi(window)
    window.ui = ui
    return window, ui


def _install_with_settings(qapp, monkeypatch, settings):
    """A real ``Workspace`` over a settings object the test owns (the
    persistence and design-polish suites both install this way)."""
    monkeypatch.setattr(workspace_mod, "getSetting", lambda: settings)
    window, ui = _make_window()
    workspace = install_workspace(window)
    window.resize(1440, 847)
    window.show()
    qapp.processEvents()
    return window, ui, workspace


@pytest.fixture()
def workspace_window(qapp):
    window, ui = _make_window()
    workspace = install_workspace(window)
    window.resize(1440, 847)
    window.show()
    qapp.processEvents()
    yield window, ui, workspace
    window.close()


class TestDocks:
    def test_wraps_sidebar_and_stats_and_keeps_widget_references(self, workspace_window):
        window, ui, workspace = workspace_window
        assert isinstance(workspace.selection_dock, QtWidgets.QDockWidget)
        assert workspace.selection_dock.objectName() == SELECTION_DOCK_OBJECT_NAME
        assert workspace.selection_dock.widget() is ui.Selection_splitter
        assert isinstance(workspace.stats_dock, QtWidgets.QDockWidget)
        assert workspace.stats_dock.objectName() == STATS_DOCK_OBJECT_NAME
        # issue #70 E ruling: the dock hosts a wrapper carrying the right
        # margin; the group box is its only child
        assert workspace.stats_dock.widget() is not ui.groupBox_stats
        dock_layout = workspace.stats_dock.widget().layout()
        assert dock_layout.itemAt(0).widget() is ui.groupBox_stats
        # issue #70 E ruling: the central widget is the margin wrapper; the
        # tab control is its only child
        assert window.centralWidget() is not ui.tabControl
        assert window.centralWidget().layout().itemAt(0).widget() is ui.tabControl
        assert ui.tabControl.count() == 7
        assert ui.tabControl.currentIndex() == 0

    def test_stats_title_is_shown_once_on_the_dock(self, workspace_window):
        _, ui, workspace = workspace_window
        assert workspace.stats_dock.windowTitle() == "Test Statistics"
        assert ui.groupBox_stats.title() == ""

    def test_default_layout_and_features(self, workspace_window):
        window, _, workspace = workspace_window
        assert window.dockWidgetArea(workspace.selection_dock) == QtCore.Qt.LeftDockWidgetArea
        assert window.dockWidgetArea(workspace.stats_dock) == QtCore.Qt.BottomDockWidgetArea
        assert window.corner(QtCore.Qt.BottomLeftCorner) == QtCore.Qt.LeftDockWidgetArea
        for dock in (workspace.selection_dock, workspace.stats_dock):
            assert dock.features() & QtWidgets.QDockWidget.DockWidgetClosable
            assert dock.features() & QtWidgets.QDockWidget.DockWidgetMovable
            assert dock.features() & QtWidgets.QDockWidget.DockWidgetFloatable
            assert dock.allowedAreas() == QtCore.Qt.AllDockWidgetAreas
            assert dock.isVisible()
        assert 0 < workspace.selection_dock.width() <= window.width() // 2
        assert 0 < workspace.stats_dock.height() <= window.height() // 2

    def test_selection_dock_keeps_the_stock_title_bar(self, workspace_window):
        """User ruling 2026-12-22: the classic dock title bar stays — a
        custom grip strip was tried and discarded (too hard to drag)."""
        _, _, workspace = workspace_window
        assert workspace.selection_dock.titleBarWidget() is None
        # the visible title feeds the View-menu action, tooltips and readers
        assert workspace.selection_dock.windowTitle() == "Filters"
        assert not workspace.selection_dock.isHidden()
        # the stats dock keeps the default title bar too
        assert workspace.stats_dock.titleBarWidget() is None


class TestViewMenu:
    def test_view_menu_actions_toggle_panels(self, workspace_window, qapp):
        window, _, workspace = workspace_window
        assert workspace.view_menu.title() == "View"
        assert workspace.view_button.parent() is window.ui.toolBar
        assert workspace.view_button.menu() is workspace.view_menu
        assert workspace.view_button.text() == "View"
        assert workspace.view_button.toolTip()
        assert workspace.view_menu.toolTipsVisible()
        assert not workspace.view_button.icon().isNull()
        assert "menu-indicator" in workspace.view_button.styleSheet()
        assert workspace.view_button.isVisible()
        assert workspace.selection_dock.windowTitle() == "Filters"
        assert workspace.selection_action.text() == "Filters"
        assert workspace.selection_action.isCheckable()
        assert workspace.stats_action.isCheckable()
        assert not workspace.reset_action.isCheckable()
        for action, shortcut in (
            (workspace.selection_action, FILTERS_SHORTCUT),
            (workspace.stats_action, STATS_SHORTCUT),
            (workspace.reset_action, RESET_LAYOUT_SHORTCUT),
        ):
            assert action.shortcut().toString() == shortcut
            assert not action.icon().isNull()
            assert _native(shortcut) in action.toolTip()
            assert action in window.actions()
        assert _native(FILTERS_SHORTCUT) in workspace.view_button.toolTip()
        assert _native(STATS_SHORTCUT) in workspace.view_button.toolTip()
        assert _native(RESET_LAYOUT_SHORTCUT) in workspace.view_button.toolTip()
        assert workspace.selection_action.isChecked()
        assert workspace.stats_action.isChecked()
        workspace.selection_action.trigger()
        qapp.processEvents()
        assert not workspace.selection_dock.isVisible()
        assert not workspace.selection_action.isChecked()
        workspace.selection_action.trigger()
        qapp.processEvents()
        assert workspace.selection_dock.isVisible()
        assert workspace.selection_action.isChecked()

    def test_shortcuts_toggle_and_reset_panels(self, workspace_window, qapp):
        window, _, workspace = workspace_window
        modifiers = QtCore.Qt.ControlModifier | QtCore.Qt.ShiftModifier
        QtTest.QTest.keyClick(window, QtCore.Qt.Key_F, modifiers)
        qapp.processEvents()
        assert not workspace.selection_dock.isVisible()
        QtTest.QTest.keyClick(window, QtCore.Qt.Key_T, modifiers)
        qapp.processEvents()
        assert not workspace.stats_dock.isVisible()
        QtTest.QTest.keyClick(window, QtCore.Qt.Key_R, modifiers)
        qapp.processEvents()
        assert workspace.selection_dock.isVisible()
        assert workspace.stats_dock.isVisible()

    def test_closing_dock_unchecks_action(self, workspace_window, qapp):
        window, _, workspace = workspace_window
        workspace.stats_dock.close()
        qapp.processEvents()
        assert not workspace.stats_action.isChecked()
        workspace.stats_action.trigger()
        qapp.processEvents()
        assert workspace.stats_dock.isVisible()
        assert workspace.stats_action.isChecked()

    def test_reset_layout_recovers_hidden_and_floating_panels(self, workspace_window, qapp):
        window, _, workspace = workspace_window
        workspace.selection_dock.hide()
        workspace.stats_dock.setFloating(True)
        workspace.stats_dock.move(5000, 5000)
        qapp.processEvents()
        workspace.reset_action.trigger()
        qapp.processEvents()
        assert not workspace.stats_dock.isFloating()
        assert window.dockWidgetArea(workspace.selection_dock) == QtCore.Qt.LeftDockWidgetArea
        assert window.dockWidgetArea(workspace.stats_dock) == QtCore.Qt.BottomDockWidgetArea
        assert workspace.selection_dock.isVisible()
        assert workspace.stats_dock.isVisible()
        assert workspace.selection_action.isChecked()
        assert workspace.stats_action.isChecked()

    def test_retranslate_updates_menu_and_dock_titles(self, workspace_window, monkeypatch):
        window, ui, workspace = workspace_window
        monkeypatch.setattr(window, "tr", lambda text: f"T:{text}")
        ui.groupBox_stats.setTitle("T:Test Statistics")
        workspace.retranslate()
        assert workspace.view_menu.title() == "T:View"
        assert workspace.view_button.text() == "T:View"
        assert "T:Show or hide panels" in workspace.view_button.toolTip()
        assert f"T:Filters: {_native(FILTERS_SHORTCUT)}" in workspace.view_button.toolTip()
        assert workspace.selection_dock.windowTitle() == "T:Filters"
        assert workspace.selection_action.text() == "T:Filters"
        assert workspace.stats_dock.windowTitle() == "T:Test Statistics"
        assert workspace.stats_action.text() == "T:Test Statistics"
        assert ui.groupBox_stats.title() == ""
        assert workspace.reset_action.text() == "T:Reset Layout"
        assert workspace.selection_action.toolTip() == (
            f"T:Show or hide the Filters panel ({_native(FILTERS_SHORTCUT)})"
        )
        assert workspace.stats_action.toolTip() == (
            f"T:Show or hide the Test Statistics panel ({_native(STATS_SHORTCUT)})"
        )
        assert workspace.reset_action.toolTip() == (
            f"T:Restore the default panel layout ({_native(RESET_LAYOUT_SHORTCUT)})"
        )
        workspace.retranslate()  # repeated call must not lose the title
        assert workspace.stats_dock.windowTitle() == "T:Test Statistics"
        assert ui.groupBox_stats.title() == ""


class TestWorkspaceConfig:
    def test_default_layout_state_is_empty(self):
        assert SettingParams().workspace.layout_state == ""

    def test_new_geometry_fields_default_empty(self):
        config = SettingParams().workspace
        assert config.selection_splitter_sizes == ""
        assert config.section_states == ""

    def test_round_trip_through_toml(self, tmp_path):
        settings = SettingParams()
        settings.workspace.layout_state = "abc123"
        settings.workspace.selection_splitter_sizes = "[340,28,28,28,28]"
        settings.workspace.section_states = '{"section_tests":false}'
        path = tmp_path / "config.toml"
        with open(path, "w", encoding="utf-8") as f:
            tomlkit.dump(settings.model_dump(by_alias=True), f)
        with open(path, "rb") as f:
            reloaded = SettingParams.model_validate(tomllib.load(f))
        assert reloaded.workspace.layout_state == "abc123"
        assert reloaded.workspace.selection_splitter_sizes == "[340,28,28,28,28]"
        assert reloaded.workspace.section_states == '{"section_tests":false}'
        assert "Workspace" in path.read_text(encoding="utf-8")

    def test_old_config_without_workspace_uses_default(self):
        reloaded = SettingParams.model_validate({"General": {"Language": "English"}})
        assert reloaded.workspace.layout_state == ""
        assert reloaded.workspace.selection_splitter_sizes == ""
        assert reloaded.workspace.section_states == ""

    def test_invalid_layout_state_falls_back_to_empty(self):
        for bad in (123, [], {}, None, True):
            parsed = SettingParams.model_validate({"Workspace": {"Layout State": bad}})
            assert parsed.workspace.layout_state == ""

    def test_invalid_geometry_fields_fall_back_to_empty(self):
        # non-string and corrupt-JSON values must fall back to "" instead of
        # raising, like the tolerant Layout State validator
        parsed = SettingParams.model_validate(
            {"Workspace": {"Selection Splitter Sizes": 123, "Section States": "not-json"}}
        )
        assert parsed.workspace.selection_splitter_sizes == ""
        assert parsed.workspace.section_states == ""

    def test_update_config_preserves_layout_state(self):
        orig = SettingParams()
        orig.workspace.layout_state = "saved"
        orig.updateConfig(SettingParams())
        assert orig.workspace.layout_state == "saved"


class TestLayoutStateEncoding:
    def test_encode_decode_round_trip(self, workspace_window):
        window, _, _ = workspace_window
        encoded = encode_layout_state(window)
        assert isinstance(encoded, str) and encoded
        assert decode_layout_state(encoded) == window.saveState()

    def test_empty_and_invalid_state_return_none(self):
        assert decode_layout_state("") is None
        assert decode_layout_state("not-base64!!!") is None

    def test_restore_does_not_touch_tab_state(self, workspace_window, qapp):
        window, ui, _ = workspace_window
        state = encode_layout_state(window)
        ui.tabControl.setCurrentIndex(3)
        assert restore_layout_state(window, state)
        qapp.processEvents()
        assert ui.tabControl.currentIndex() == 3


class TestGeometryEncoding:
    def test_splitter_sizes_round_trip(self, workspace_window, qapp):
        _, ui, _ = workspace_window
        splitter = ui.Selection_splitter
        # seven children since Task 12: six sections + the trailing stretch
        splitter.setSizes([200, 40, 0, 80, 40, 30, 10])
        qapp.processEvents()
        encoded = encode_splitter_sizes(splitter)
        assert isinstance(encoded, str) and encoded
        assert " " not in encoded  # compact JSON
        assert decode_splitter_sizes(encoded) == splitter.sizes()
        assert len(decode_splitter_sizes(encoded)) == splitter.count() == 7

    def test_section_states_round_trip(self):
        states = {"section_tests": False, "section_files": True, "section_dut": True}
        encoded = encode_section_states(states)
        assert isinstance(encoded, str) and encoded
        assert " " not in encoded  # compact JSON
        assert decode_section_states(encoded) == states

    def test_corrupt_sizes_and_states_return_none(self):
        assert decode_splitter_sizes("") is None
        assert decode_section_states("") is None
        for bad in (
            "not-json",
            "[1,2",
            "123",
            "null",
            "[]",
            "{}",
            "[1, 'a']",
            "[true, false]",
            "[1, 1.5]",
            "[-4]",
        ):
            assert decode_splitter_sizes(bad) is None, bad
        for bad in (
            "not-json",
            "{bad",
            "123",
            "null",
            "[]",
            "{}",
            "[true]",
            '{"a": 1}',
            '{"a": "true"}',
            '{"a": null}',
        ):
            assert decode_section_states(bad) is None, bad


class TestWorkspacePersistence:
    def _install(self, qapp, monkeypatch, settings):
        return _install_with_settings(qapp, monkeypatch, settings)

    def test_install_restores_saved_layout(self, qapp, monkeypatch):
        settings = SettingParams()
        window, ui, workspace = self._install(qapp, monkeypatch, settings)
        ui.tabControl.setCurrentIndex(2)
        workspace.selection_dock.hide()
        workspace.stats_dock.setFloating(True)
        qapp.processEvents()
        settings.workspace.layout_state = encode_layout_state(window)
        window.close()

        window2, ui2, workspace2 = self._install(qapp, monkeypatch, settings)
        assert ui2.tabControl.currentIndex() == 0  # tab state is not persisted
        assert workspace2.selection_dock.isHidden()
        assert not workspace2.selection_action.isChecked()
        assert workspace2.stats_dock.isFloating()
        workspace2.selection_action.trigger()  # hidden panel stays reachable
        qapp.processEvents()
        assert workspace2.selection_dock.isVisible()
        window2.close()

    @pytest.mark.parametrize(
        "bad_state",
        ["not-base64!!!", base64.b64encode(b"garbage").decode("ascii")],
    )
    def test_invalid_saved_state_falls_back_to_default_layout(
        self, qapp, monkeypatch, bad_state
    ):
        settings = SettingParams()
        settings.workspace.layout_state = bad_state
        window, _, workspace = self._install(qapp, monkeypatch, settings)
        assert window.dockWidgetArea(workspace.selection_dock) == QtCore.Qt.LeftDockWidgetArea
        assert window.dockWidgetArea(workspace.stats_dock) == QtCore.Qt.BottomDockWidgetArea
        assert workspace.selection_dock.isVisible()
        assert workspace.stats_dock.isVisible()
        window.close()

    def test_save_layout_writes_config_state(self, qapp, monkeypatch):
        settings = SettingParams()
        window, _, workspace = self._install(qapp, monkeypatch, settings)
        workspace.stats_dock.hide()
        workspace.save_layout()
        assert decode_layout_state(settings.workspace.layout_state) is not None
        window.close()

    def test_save_layout_failure_keeps_previous_state(self, qapp, monkeypatch):
        settings = SettingParams()
        _, _, workspace = self._install(qapp, monkeypatch, settings)
        settings.workspace.layout_state = "previous"

        def boom(_window):
            raise RuntimeError("window already deleted")

        monkeypatch.setattr(workspace_mod, "encode_layout_state", boom)
        workspace.save_layout()
        assert settings.workspace.layout_state == "previous"

    def test_reset_layout_clears_saved_state(self, qapp, monkeypatch):
        settings = SettingParams()
        window, _, workspace = self._install(qapp, monkeypatch, settings)
        workspace.save_layout()
        assert settings.workspace.layout_state
        workspace.reset_layout()
        assert settings.workspace.layout_state == ""
        window.close()

    def test_install_restores_splitter_sizes_and_section_states(self, qapp, monkeypatch):
        settings = SettingParams()
        window, ui, workspace = self._install(qapp, monkeypatch, settings)
        splitter = ui.Selection_splitter
        # a non-default state: Tests and Files expanded while Sites, Heads
        # and DUT stay collapsed (Temperatures stays hidden until a file
        # loads). Seven children since Task 12 — craft a clean geometry the
        # app would persist (collapsed sections at their header height, the
        # slack in Tests and the stretch child) so the restore path sees
        # app-shaped sizes, not legacy dead bands.
        ui.section_files.setCollapsed(False)
        qapp.processEvents()
        available = sum(splitter.sizes())
        sizes = [available - 90 - 28 * 4, 90, 0, 28, 28, 28, 0]
        splitter.setSizes(sizes)
        qapp.processEvents()
        saved_sizes = splitter.sizes()
        assert len(saved_sizes) == 7
        workspace.save_layout()  # dock state + both geometry fields
        assert settings.workspace.selection_splitter_sizes
        assert settings.workspace.section_states
        window.close()

        window2, ui2, workspace2 = self._install(qapp, monkeypatch, settings)
        splitter2 = ui2.Selection_splitter
        qapp.processEvents()
        restored = splitter2.sizes()
        assert len(restored) == splitter2.count() == 7
        for got, want in zip(restored, saved_sizes, strict=True):
            assert abs(got - want) <= 6, f"restored {restored} vs saved {saved_sizes}"
        assert ui2.section_tests.isCollapsed() is False
        assert ui2.section_files.isCollapsed() is False
        assert ui2.section_temps.isCollapsed() is True
        assert ui2.section_sites.isCollapsed() is True
        assert ui2.section_heads.isCollapsed() is True
        assert ui2.section_dut.isCollapsed() is True
        window2.close()

    def test_restore_states_do_not_rebalance(self, qapp, monkeypatch):
        """The saved collapse flags restore WITHOUT firing the collapse
        rebalance: the splitter sizes were restored explicitly one step
        earlier (dock-state -> sizes -> states order) and are the user's
        saved geometry — a rebalance triggered by ``collapsedChanged`` would
        fight them. ``_restore_section_states`` guards each section with a
        ``QSignalBlocker``; the saved Files-expanded state below differs
        from the fresh default exactly so a guard-less restore would
        redistribute the restored sizes and fail this test."""
        settings = SettingParams()
        window, ui, workspace = self._install(qapp, monkeypatch, settings)
        # saved state: Files expanded in a non-default size layout; the six
        # sizes are app-shaped (collapsed sections at the header height) so
        # the restore is compared against a clean geometry
        ui.section_files.setCollapsed(False)
        qapp.processEvents()
        available = sum(ui.Selection_splitter.sizes())
        ui.Selection_splitter.setSizes([available - 100 - 28 - 28 - 28, 100, 0, 28, 28, 0])
        qapp.processEvents()
        saved_sizes = ui.Selection_splitter.sizes()
        settings.workspace.layout_state = encode_layout_state(window)
        settings.workspace.selection_splitter_sizes = encode_splitter_sizes(
            ui.Selection_splitter
        )
        settings.workspace.section_states = encode_section_states(
            {name: getattr(ui, name).isCollapsed() for name in SECTION_NAMES}
        )
        window.close()

        window2, ui2, workspace2 = self._install(qapp, monkeypatch, settings)
        qapp.processEvents()
        restored = ui2.Selection_splitter.sizes()
        assert len(restored) == 7
        for got, want in zip(restored, saved_sizes, strict=True):
            assert abs(got - want) <= 6, f"restored {restored} vs saved {saved_sizes}"
        # the saved states did apply (only the sizes were kept stable)
        assert ui2.section_tests.isCollapsed() is False
        assert ui2.section_files.isCollapsed() is False
        window2.close()

    def test_reset_layout_restores_default_section_states(self, qapp, monkeypatch):
        settings = SettingParams()
        window, ui, workspace = self._install(qapp, monkeypatch, settings)
        ui.section_temps.show()
        for name in SECTION_NAMES:
            getattr(ui, name).setCollapsed(True)
        workspace.save_layout()
        assert settings.workspace.section_states
        workspace.reset_action.trigger()
        qapp.processEvents()
        # default collapse pattern: only the Tests section is expanded
        assert ui.section_tests.isCollapsed() is False
        for name in SECTION_NAMES[1:]:
            assert getattr(ui, name).isCollapsed() is True, name
        # both geometry fields are cleared from the settings
        assert settings.workspace.selection_splitter_sizes == ""
        assert settings.workspace.section_states == ""
        # and the Tests section again owns the sidebar height
        splitter = ui.Selection_splitter
        sizes = splitter.sizes()
        tests_share = sizes[splitter.indexOf(ui.section_tests)]
        files_share = sizes[splitter.indexOf(ui.section_files)]
        assert tests_share > files_share
        window.close()

    def test_double_click_resets_sizes_only(self, qapp, monkeypatch):
        settings = SettingParams()
        window, ui, workspace = self._install(qapp, monkeypatch, settings)
        splitter = ui.Selection_splitter
        qapp.processEvents()
        # drag the handles into a non-default distribution; the collapse
        # states stay at their defaults (only Tests expanded)
        ui.section_temps.show()
        splitter.setSizes([30, 200, 0, 100, 100, 0])
        qapp.processEvents()
        forced = splitter.sizes()
        states_before = {name: getattr(ui, name).isCollapsed() for name in SECTION_NAMES}
        handle = splitter.handle(1)
        QtTest.QTest.mouseDClick(handle, QtCore.Qt.LeftButton)
        qapp.processEvents()
        reset = splitter.sizes()
        # the Tests section reclaims the sidebar and the collapsed sections
        # sit back at their header height
        tests_idx = splitter.indexOf(ui.section_tests)
        files_idx = splitter.indexOf(ui.section_files)
        assert reset[tests_idx] > forced[tests_idx]
        assert abs(reset[files_idx] - HEADER_HEIGHT_PX) <= 10, reset
        # sizes only — every collapse flag is untouched
        assert {name: getattr(ui, name).isCollapsed() for name in SECTION_NAMES} == (
            states_before
        )
        # and the reset distribution is persisted
        assert settings.workspace.selection_splitter_sizes == encode_splitter_sizes(splitter)
        window.close()


class TestCollapseRebalance:
    """fork(falbany) issue #69 — chevron toggles must re-fit the splitter.

    User-reported after live testing: a collapsed section kept its old
    splitter slot, leaving a large blank dead band under the header.
    ``Workspace.__init__`` wires every section's ``collapsedChanged`` to
    ``Selection_splitter.rebalanceAfterCollapse``; these tests pin that
    wiring end to end (plus the fresh-install distribution, which must pin
    the collapsed sections at the bare header the same way)."""

    def test_collapse_shrinks_section_and_frees_space(self, workspace_window, qapp):
        window, ui, workspace = workspace_window
        splitter = ui.Selection_splitter
        # the four-section scenario: Tests, Files and Sites expanded and
        # visible (Temperatures is hidden until a split loads; Heads and
        # DUT are hidden here to keep exactly three visible children)
        ui.section_files.setCollapsed(False)
        ui.section_sites.setCollapsed(False)
        ui.section_heads.hide()
        ui.section_dut.hide()
        qapp.processEvents()
        splitter.setSizes([300, 100, 0, 100, 0, 0, 0])
        qapp.processEvents()
        tests_idx = splitter.indexOf(ui.section_tests)
        files_idx = splitter.indexOf(ui.section_files)
        sites_idx = splitter.indexOf(ui.section_sites)
        dut_idx = splitter.indexOf(ui.section_dut)
        before = splitter.sizes()
        assert before[files_idx] > 0 and before[sites_idx] > 0
        # collapse the first section through the production wiring — no
        # manual rebalanceAfterCollapse call here
        ui.section_tests.setCollapsed(True)
        qapp.processEvents()
        after = splitter.sizes()
        # the collapsed section lands on the bare header (+- 6) ...
        assert abs(after[tests_idx] - HEADER_HEIGHT_PX) <= 6, (before, after)
        # ... the expanded siblings absorb the freed space ...
        assert after[files_idx] > before[files_idx], (before, after)
        assert after[sites_idx] > before[sites_idx], (before, after)
        # ... the total sidebar height is conserved (rounding slack only)
        assert abs(sum(after) - sum(before)) <= 3, (before, after)
        # and the hidden child never grows
        assert after[dut_idx] == 0

    def test_fresh_install_pins_collapsed_sections_at_header_height(self, workspace_window):
        """The fresh-install sidebar matches the Reset Layout distribution:
        collapsed sections sit at the bare 28 px header (no dead band at
        first paint), the hidden Temperatures stays at zero and the expanded
        Tests section owns the rest."""
        _, ui, _ = workspace_window
        splitter = ui.Selection_splitter
        sizes = splitter.sizes()
        for name in ("section_files", "section_sites", "section_heads", "section_dut"):
            idx = splitter.indexOf(getattr(ui, name))
            assert abs(sizes[idx] - HEADER_HEIGHT_PX) <= 6, (name, sizes)
        assert sizes[splitter.indexOf(ui.section_temps)] == 0
        assert sizes[splitter.indexOf(ui.section_tests)] > 3 * HEADER_HEIGHT_PX


class TestFiltersDesignPolish:
    """Task 10 (user design ruling 2026-12-22, three screenshots): tight
    vertical rhythm in the Filters dock — a trailing stretch child absorbs
    every leftover pixel below the last section (screenshot 2's ~330 px
    dead-band slots are gone), a stale pre-fix persisted geometry heals
    itself at restore, every section content sits on a card surface and the
    spacing constants are pinned."""

    def test_splitter_shape_is_six_sections_plus_a_stretch_child(
        self, workspace_window
    ):
        """The seven-child splitter is the new stable shape (Task 12 split
        Sites & Heads): the six ``CollapsibleSection``s in order, then the
        stretch sink."""
        _, ui, workspace = workspace_window
        splitter = ui.Selection_splitter
        assert splitter.count() == 7
        for index, name in enumerate(SECTION_NAMES):
            section = splitter.widget(index)
            assert section is getattr(ui, name)
            assert isinstance(section, CollapsibleSection)
        stretch = splitter.widget(6)
        assert stretch is ui.Selection_stretch
        assert stretch.objectName() == STRETCH_OBJECT_NAME
        assert not isinstance(stretch, CollapsibleSection)
        policy = stretch.sizePolicy().verticalPolicy()
        assert policy == QtWidgets.QSizePolicy.Policy.Expanding
        # the sink is floor-less: no explicit minimum, no effective hint
        assert stretch.minimumSize().height() == 0
        assert stretch.minimumSizeHint().height() <= 0
        # every Workspace child iteration keeps seeing only the sections
        assert workspace._sections() == [splitter.widget(i) for i in range(6)]

    def test_spacing_and_card_constants_are_pinned(self, workspace_window):
        """The compact scale the user ruling asks for: 8 px handles between
        sections, content-hugging card surfaces with palette-role QSS, and
        no double insets (the card padding is the only inset)."""
        _, ui, _ = workspace_window
        splitter = ui.Selection_splitter
        assert splitter.handleWidth() == SELECTION_HANDLE_WIDTH_PX == 8
        for name in SECTION_NAMES:
            section = getattr(ui, name)
            content = section.content()
            card = content.parentWidget()
            assert card.objectName() == "section_card", name
            qss = card.styleSheet()
            assert "background: palette(base)" in qss, name
            assert "border: 1px solid palette(mid)" in qss, name
            assert f"border-radius: {CARD_BORDER_RADIUS_PX}px" in qss, name
            assert card.testAttribute(QtCore.Qt.WA_StyledBackground), name
            margins = card.layout().contentsMargins()
            assert (margins.left(), margins.top(), margins.right(), margins.bottom()) == (
                CARD_PADDING_PX,
                CARD_PADDING_PX,
                CARD_PADDING_PX,
                CARD_PADDING_PX,
            ), name
            # the header stays transparent (no card, no tint)
            assert section.headerWidget().styleSheet() == ""
        # the card padding is the ONLY inset: page and content layouts are
        # flush so the screenshots' ~30 px stacked insets collapse to one
        for layout in (
            ui.verticalLayout_13,
            ui.verticalLayout_15,
            ui.verticalLayout_19,
            ui.verticalLayout_temp,
            ui.verticalLayout_sites,
            ui.verticalLayout_heads,
            ui.verticalLayout_dut_contents,
        ):
            assert layout.contentsMargins() == QtCore.QMargins(0, 0, 0, 0)

    def test_filters_dock_content_keeps_a_left_margin(self, workspace_window):
        """Task 14 (user directive 2026-12-23, screenshot): the dock's
        content sits ``FILTERS_DOCK_LEFT_MARGIN_PX`` off the window's LEFT
        edge — the mirror of the measured right-side dock->tab gap (the
        measurement is recorded on the constant in deps/workspace.py).
        LEFT only: top/right/bottom stay 0, so the vertical stacking pins
        (the y positions and the sum(sizes) height math the other tests
        here hold) are untouched."""
        _, ui, _ = workspace_window
        splitter = ui.Selection_splitter
        margins = splitter.contentsMargins()
        # 2026-12-28 ruling: 4px symmetric on BOTH sides so any dock keeps
        # its frame wherever it is moved
        assert margins.left() == DOCK_SIDE_MARGIN_PX == 4
        assert margins.right() == DOCK_SIDE_MARGIN_PX

    def test_stats_dock_content_right_margin(self, workspace_window):
        """issue #70 (user ruling): the stats table pulls in from the
        window's right edge by the house margin — the bottom dock area
        spans the full window width (wider than the central widget the
        chart panel lives in), so the inset lives on the dock's content
        (the group box), mirroring the Filters' left margin."""
        window, ui, workspace = workspace_window
        from deps.workspace import DOCK_SIDE_MARGIN_PX

        dock_layout = workspace.stats_dock.widget().layout()
        assert dock_layout.contentsMargins().left() == DOCK_SIDE_MARGIN_PX == 4
        assert dock_layout.contentsMargins().right() == DOCK_SIDE_MARGIN_PX
        assert dock_layout.contentsMargins().bottom() == 4
        assert dock_layout.itemAt(0).widget() is ui.groupBox_stats

    def test_chart_panel_right_margin(self, workspace_window):
        """issue #70 (user ruling): the chart tabs pull in from the window's
        right edge by the house margin. The form's central layout is dead at
        runtime — the workspace makes tabControl the central widget — so the
        inset lives on the live tab control."""
        window, ui, workspace = workspace_window
        from deps.workspace import DOCK_SIDE_MARGIN_PX

        # the tab control ignores setContentsMargins (style-driven pane
        # layout), so the margin rides a wrapper central widget — the same
        # pattern as the stats dock's wrapper
        central = window.centralWidget()
        assert central is not ui.tabControl
        central_layout = central.layout()
        assert central_layout.contentsMargins().left() == DOCK_SIDE_MARGIN_PX == 4
        assert central_layout.contentsMargins().right() == DOCK_SIDE_MARGIN_PX
        assert central_layout.itemAt(0).widget() is ui.tabControl

    def test_all_collapsed_slack_sits_below_the_last_section(
        self, workspace_window, qapp
    ):
        """Screenshot 2's contract: after collapsing EVERY visible section
        through the real wiring, each slot is the bare header and ALL of the
        leftover space sits below the last section — never between the
        headers. (Temperatures stays hidden without data: zero slot, no
        handle.)"""
        _, ui, _ = workspace_window
        splitter = ui.Selection_splitter
        for name in SECTION_NAMES:
            getattr(ui, name).setCollapsed(True)  # the production wiring rebalances
        qapp.processEvents()
        sizes = splitter.sizes()
        stretch_idx = splitter.indexOf(ui.Selection_stretch)
        for index, name in enumerate(SECTION_NAMES):
            if splitter.widget(index).isHidden():
                assert sizes[index] == 0, (name, sizes)
                continue
            assert abs(sizes[index] - HEADER_HEIGHT_PX) <= 2, (name, sizes)
        # the stretch child holds everything else (five visible children:
        # four headers + the sink, separated by four handles)
        visible = sum(
            1 for i in range(splitter.count()) if not splitter.widget(i).isHidden()
        )
        available = splitter.height() - splitter.handleWidth() * (visible - 1)
        assert sizes[stretch_idx] > available // 2, sizes
        assert abs(sum(sizes) - available) <= 2, sizes
        # and the visible children are stacked contiguously from the top:
        # the stretch starts right below the last section's header
        y = 0
        for index in range(splitter.count()):
            child = splitter.widget(index)
            if child.isHidden():
                continue
            assert child.y() == y, (index, child.y(), y)
            y += child.height() + splitter.handleWidth()
        assert splitter.widget(stretch_idx).height() == sizes[stretch_idx]

    def test_restore_self_heals_stale_collapsed_geometry(self, qapp, monkeypatch):
        """A pre-fix config persisted dead bands (a collapsed section parked
        at ~330 px) in a T10-era six-value payload (zero-padded at restore —
        the trailing sink value is the one missing value). The restore must
        pin every collapsed section back to its header height and re-assign
        the slack to the expanded peers — the stale geometry may never
        re-appear at startup."""
        settings = SettingParams()
        window, ui, workspace = _install_with_settings(qapp, monkeypatch, settings)
        # the dirty T10-era payload: a six-value shape (zero-padded at
        # restore), the collapsed Files section parked at 330 px; states
        # are the defaults
        settings.workspace.layout_state = encode_layout_state(window)
        settings.workspace.selection_splitter_sizes = "[632, 330, 28, 28, 28, 44]"
        settings.workspace.section_states = encode_section_states(
            {name: getattr(ui, name).isCollapsed() for name in SECTION_NAMES}
        )
        window.close()

        window2, ui2, workspace2 = _install_with_settings(qapp, monkeypatch, settings)
        qapp.processEvents()
        splitter2 = ui2.Selection_splitter
        sizes = splitter2.sizes()
        tests_idx = splitter2.indexOf(ui2.section_tests)
        files_idx = splitter2.indexOf(ui2.section_files)
        # healed: the collapsed Files section sits at its header again
        assert abs(sizes[files_idx] - HEADER_HEIGHT_PX) <= 2, sizes
        # the slack went to the expanded Tests section, nothing is lost
        assert sizes[tests_idx] > HEADER_HEIGHT_PX * 4, sizes
        visible = sum(
            1 for i in range(splitter2.count()) if not splitter2.widget(i).isHidden()
        )
        expected_total = splitter2.height() - splitter2.handleWidth() * (visible - 1)
        assert abs(sum(sizes) - expected_total) <= 2, (sizes, expected_total)
        # the saved states were still applied
        assert ui2.section_tests.isCollapsed() is False
        assert ui2.section_files.isCollapsed() is True
        window2.close()

    def test_restore_self_heals_an_all_collapsed_dirty_geometry(self, qapp, monkeypatch):
        """Screenshot 2 as a persisted state: a T10-era six-value payload
        (zero-padded at restore) parks every section slot at ~330 px, every
        section collapsed. After the restore every header sits at 28 px
        stacked at the top and the whole dead-band height ends up in the
        stretch child below the last section."""
        settings = SettingParams()
        window, ui, workspace = _install_with_settings(qapp, monkeypatch, settings)
        settings.workspace.layout_state = encode_layout_state(window)
        settings.workspace.selection_splitter_sizes = "[330, 330, 330, 330, 330, 44]"
        settings.workspace.section_states = encode_section_states(
            {name: True for name in SECTION_NAMES}
        )
        window.close()

        window2, ui2, workspace2 = _install_with_settings(qapp, monkeypatch, settings)
        qapp.processEvents()
        splitter2 = ui2.Selection_splitter
        sizes = splitter2.sizes()
        stretch_idx = splitter2.indexOf(ui2.Selection_stretch)
        for index, name in enumerate(SECTION_NAMES):
            if splitter2.widget(index).isHidden():
                assert sizes[index] == 0, (name, sizes)
                continue
            assert abs(sizes[index] - HEADER_HEIGHT_PX) <= 2, (name, sizes)
        assert sizes[stretch_idx] > 0, sizes
        visible = sum(
            1 for i in range(splitter2.count()) if not splitter2.widget(i).isHidden()
        )
        available = splitter2.height() - splitter2.handleWidth() * (visible - 1)
        assert abs(sum(sizes) - available) <= 2, sizes
        y = 0
        for index in range(splitter2.count()):
            child = splitter2.widget(index)
            if child.isHidden():
                continue
            assert child.y() == y, (index, child.y(), y)
            y += child.height() + splitter2.handleWidth()
        window2.close()

    def test_clean_persisted_geometry_round_trips_untouched(self, qapp, monkeypatch):
        """An app-shaped seven-value payload (collapsed sections at the
        header height, honest expanded sizes, a stretch value) restores
        verbatim — the sanitize pass must not distort geometry that has
        nothing to heal. (Task 12: six sections + the sink.)"""
        settings = SettingParams()
        window, ui, workspace = _install_with_settings(qapp, monkeypatch, settings)
        splitter = ui.Selection_splitter
        ui.section_files.setCollapsed(False)
        qapp.processEvents()
        available = sum(splitter.sizes())
        splitter.setSizes([available - 120 - 28 * 4 - 44, 120, 0, 28, 28, 28, 44])
        qapp.processEvents()
        saved_sizes = splitter.sizes()
        settings.workspace.layout_state = encode_layout_state(window)
        settings.workspace.selection_splitter_sizes = encode_splitter_sizes(splitter)
        settings.workspace.section_states = encode_section_states(
            {name: getattr(ui, name).isCollapsed() for name in SECTION_NAMES}
        )
        window.close()

        window2, ui2, workspace2 = _install_with_settings(qapp, monkeypatch, settings)
        qapp.processEvents()
        restored = ui2.Selection_splitter.sizes()
        assert len(restored) == 7
        for got, want in zip(restored, saved_sizes, strict=True):
            assert abs(got - want) <= 6, f"restored {restored} vs saved {saved_sizes}"
        window2.close()


ROOT = Path(__file__).resolve().parent.parent


class TestMainWindowWiring:
    def _source(self):
        return (ROOT / "STDF-Viewer.py").read_text(encoding="utf-8")

    def test_workspace_installed_after_config_and_before_language(self):
        source = self._source()
        init_body = source.split("def __init__(self):", 1)[1].split(
            "def checkNewVersion", 1
        )[0]
        install = "self.workspace = install_workspace(self)"
        assert install in init_body
        assert init_body.index("loadConfigFile()") < init_body.index(install)
        assert init_body.index(install) < init_body.index("self.changeLanguage()")

    def test_change_language_retranslates_workspace(self):
        source = self._source()
        lang_body = source.split("def changeLanguage(self):", 1)[1].split(
            "def openNewFile", 1
        )[0]
        assert lang_body.index("self.ui.retranslateUi(self)") < lang_body.index(
            "self.workspace.retranslate()"
        )

    def test_exit_saves_layout_before_dumping_config(self):
        source = self._source()
        exit_body = source.split("def onExit(self):", 1)[1].split(
            "def getDataInterface", 1
        )[0]
        assert exit_body.index("self.workspace.save_layout()") < exit_body.index(
            "dumpConfigFile()"
        )


class TestChangelog:
    def test_unreleased_records_the_dockable_sidebar_and_stats(self):
        changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        unreleased = changelog.split("## [0.0.1]")[0]
        assert "dockable" in unreleased.lower()
        assert "Test Statistics" in unreleased

    def test_unreleased_records_the_filters_refresh(self):
        changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        unreleased = changelog.split("## [4.2.0]")[0]
        assert "Filters" in unreleased
        assert "#69" in unreleased


class TestSitesHeadsSplit:
    """Task 12 (user rulings 2026-12-23): the merged "Sites & Heads"
    section is two independent collapsibles with their own collapse states,
    and the DUT section's title reads "Devices". A pre-split config's
    states (saved under the merged ``section_sites_heads`` key) map onto
    both new sections so the user's last intent survives the rename."""

    def test_restore_maps_the_legacy_merged_sites_heads_key(
        self, qapp, monkeypatch
    ):
        settings = SettingParams()
        window, ui, workspace = _install_with_settings(qapp, monkeypatch, settings)
        settings.workspace.layout_state = encode_layout_state(window)
        # a pre-split config: only Tests expanded, the merged key collapsed
        settings.workspace.section_states = encode_section_states(
            {"section_tests": False, "section_sites_heads": False}
        )
        window.close()

        window2, ui2, workspace2 = _install_with_settings(qapp, monkeypatch, settings)
        qapp.processEvents()
        # the merged state maps onto BOTH new sections
        assert ui2.section_sites.isCollapsed() is False
        assert ui2.section_heads.isCollapsed() is False
        # ...and the unlisted sections keep the fresh defaults
        assert ui2.section_files.isCollapsed() is True
        assert ui2.section_dut.isCollapsed() is True
        window2.close()

    def test_split_sections_restore_their_own_states(self, qapp, monkeypatch):
        """The two new sections persist independently: one expanded, one
        collapsed, no cross-talk."""
        settings = SettingParams()
        window, ui, workspace = _install_with_settings(qapp, monkeypatch, settings)
        settings.workspace.layout_state = encode_layout_state(window)
        settings.workspace.section_states = encode_section_states(
            {
                "section_tests": False,
                "section_sites": False,
                "section_heads": True,
                "section_dut": True,
            }
        )
        window.close()

        window2, ui2, workspace2 = _install_with_settings(qapp, monkeypatch, settings)
        qapp.processEvents()
        assert ui2.section_sites.isCollapsed() is False
        assert ui2.section_heads.isCollapsed() is True
        assert ui2.section_dut.isCollapsed() is True
        window2.close()

    def test_dut_section_title_reads_devices(self, qapp, monkeypatch):
        """Task 12 rider (user ruling): the DUT section's TITLE is
        "Devices"; the objectName stays ``section_dut`` (the persistence
        key), so a pre-rename config still restores its DUT state."""
        settings = SettingParams()
        window, ui, workspace = _install_with_settings(qapp, monkeypatch, settings)
        settings.workspace.layout_state = encode_layout_state(window)
        settings.workspace.section_states = encode_section_states(
            {"section_dut": False}
        )
        window.close()

        window2, ui2, workspace2 = _install_with_settings(qapp, monkeypatch, settings)
        qapp.processEvents()
        assert ui2.section_dut.title() == "Devices"
        assert ui2.section_dut.objectName() == "section_dut"
        assert ui2.section_dut.isCollapsed() is False
        window2.close()
