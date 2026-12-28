"""Dockable sidebar and Test Statistics workspace (NG #1).

fork(falbany): NG#1 — the selection sidebar and Test Statistics table are
wrapped in ``QDockWidget``s while the seven data-view tabs stay in the
central ``tabControl``. Since the issue-#69 Filters refresh, the generated
main-window UI file's section subtree is hand-maintained, and this module
persists the sidebar's splitter sizes and section collapse states next to
the dock layout state (the dock keeps its stock title bar — see the
comment in ``Workspace.__init__``).

Spec: docs/superpowers/specs/2026-12-17-dockable-workspace-design.md
docs/superpowers/specs/2026-12-21-filters-panel-sections-design.md
"""

from __future__ import annotations

import base64
import binascii
import contextlib
import json

from PyQt5 import QtCore, QtGui, QtWidgets

from deps.CollapsibleSection import (
    HEADER_HEIGHT_PX,
    CollapsibleSection,
    stretch_child_index,
)
from deps.SharedSrc import convert2QIcon, getSetting

SELECTION_DOCK_OBJECT_NAME = "dockSelection"
STATS_DOCK_OBJECT_NAME = "dockTestStatistics"
DEFAULT_SIDEBAR_WIDTH = 340
DEFAULT_STATS_HEIGHT = 166
FILTERS_SHORTCUT = "Ctrl+Shift+F"
STATS_SHORTCUT = "Ctrl+Shift+T"
RESET_LAYOUT_SHORTCUT = "Ctrl+Shift+R"

# Task 10 (user ruling 2026-12-22): a restored COLLAPSED section may ride
# this much above its header height before the sanitize pass pins it down —
# live window resizes rescale the splitter proportionally, so a few pixels
# of inflation is honest user geometry, anything past this is a pre-fix
# dead band (the screenshot-2 slots) that must self-heal.
RESTORE_COLLAPSED_SLACK_PX = 8

# Task 14 (user directive 2026-12-23, screenshot): the Filters dock's
# content sits this far off the window's LEFT edge, mirroring the
# right-side gap between the dock and the chart tab panel. Measured
# offscreen at the default 340 px dock: the dock edge reaches the tab
# panel's page content after 6 px of main-window dock-area spacing plus
# the 2 px QTabWidget pane inset (the 1 px palette(mid) frame plus the
# frame-to-page inset) — an 8 px run, stable across 300-400 px docks,
# 1200-1920 px windows and the Fusion style. LEFT only: the right side
# already has its gap.
FILTERS_DOCK_LEFT_MARGIN_PX = 8

# issue #70 (user ruling): the stats dock's content pulls in from the
# window's RIGHT edge by the same house margin — the bottom dock area spans
# the full window width (wider than the central widget the chart panel
# lives in), so the central layout's right margin cannot reach it; the
# inset lives on the dock's content group box, mirroring the Filters left.
STATS_DOCK_RIGHT_MARGIN_PX = 8

# the chart panel (tab control = the runtime central widget) pulls in from
# the right edge by the same house margin
WINDOW_CONTENT_RIGHT_MARGIN_PX = 8

DEFAULT_COLLAPSED: dict[str, bool] = {
    # fork(falbany): issue #69 — keyed by section objectName (also the
    # persistence key); only the Tests section starts expanded. The dock
    # keeps its stock title bar: a custom grip strip was tried and discarded
    # after live testing (2026-12-22) — the classic bar's drag/dock/float
    # affordances won. Task 12 (user ruling 2026-12-23) split the merged
    # Sites & Heads section into section_sites + section_heads; a pre-split
    # config's states key maps onto both (see _restore_section_states).
    "section_tests": False,
    "section_files": True,
    "section_temps": True,
    "section_sites": True,
    "section_heads": True,
    "section_dut": True,
}

_VIEW_ICON_SVG = b"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
<rect x="4" y="8" width="56" height="48" rx="8" fill="none" stroke="#009DEB" stroke-width="4"/>
<rect x="10" y="16" width="16" height="32" rx="3" fill="#009DEB"/>
<rect x="30" y="16" width="24" height="16" rx="3" fill="#8BA3BD"/>
<rect x="30" y="36" width="24" height="12" rx="3" fill="#26D97A"/>
</svg>"""
_FILTER_ICON_SVG = b"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
<path d="M8 12h48L38 34v18l-12 6V34z" fill="#009DEB"/>
</svg>"""
_STATS_ICON_SVG = b"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
<rect x="8" y="10" width="48" height="44" rx="6" fill="none" stroke="#009DEB" stroke-width="4"/>
<path d="M12 24h40M22 24v26M42 24v26M12 38h40" stroke="#8BA3BD" stroke-width="3"/>
<rect x="12" y="14" width="40" height="7" rx="3" fill="#26D97A"/>
</svg>"""
_RESET_ICON_SVG = b"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
<path d="M50 32a18 18 0 1 1-5.3-12.7" fill="none" stroke="#009DEB" stroke-width="6" stroke-linecap="round"/>
<path d="M50 12v14H36" fill="none" stroke="#009DEB" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"/>
</svg>"""


def _shortcut_label(sequence: str) -> str:
    """Return the shortcut text in the platform's native display form."""
    return QtGui.QKeySequence(sequence).toString(QtGui.QKeySequence.NativeText)


def encode_layout_state(window: QtWidgets.QMainWindow) -> str:
    """Encode the window's dock layout state as base64 text."""
    state = window.saveState()
    if state.isEmpty():
        return ""
    return base64.b64encode(bytes(state)).decode("ascii")


def decode_layout_state(state: str) -> QtCore.QByteArray | None:
    """Decode saved layout text; return None for empty or corrupt values."""
    if not state:
        return None
    try:
        data = base64.b64decode(state.encode("ascii"), validate=True)
    except (ValueError, UnicodeEncodeError, binascii.Error):
        return None
    return QtCore.QByteArray(data)


def restore_layout_state(window: QtWidgets.QMainWindow, state: str) -> bool:
    """Restore saved dock layout state; return False if unusable."""
    decoded = decode_layout_state(state)
    if decoded is None:
        return False
    return bool(window.restoreState(decoded))


def encode_splitter_sizes(splitter: QtWidgets.QSplitter) -> str:
    """Encode the splitter's current sizes as compact JSON text (issue #69)."""
    return json.dumps(splitter.sizes(), separators=(",", ":"))


def decode_splitter_sizes(text: str) -> list[int] | None:
    """Decode saved splitter sizes; ``None`` for empty or corrupt values."""
    if not text:
        return None
    try:
        sizes = json.loads(text)
    except ValueError:
        return None
    if (
        not isinstance(sizes, list)
        or not sizes
        or not all(
            isinstance(size, int) and not isinstance(size, bool) and size >= 0
            for size in sizes
        )
    ):
        return None
    return sizes


def encode_section_states(states: dict[str, bool]) -> str:
    """Encode per-section collapse states as compact JSON text (issue #69)."""
    return json.dumps(states, separators=(",", ":"))


def decode_section_states(text: str) -> dict[str, bool] | None:
    """Decode saved section states; ``None`` for empty or corrupt values."""
    if not text:
        return None
    try:
        states = json.loads(text)
    except ValueError:
        return None
    if (
        not isinstance(states, dict)
        or not states
        or not all(
            isinstance(name, str) and isinstance(collapsed, bool)
            for name, collapsed in states.items()
        )
    ):
        return None
    return states


class Workspace:
    """Builds and manages the main window's dockable panels."""

    def __init__(self, window: QtWidgets.QMainWindow):
        self.window = window
        ui = window.ui

        self._selection_title = window.tr("Filters")
        self.selection_dock = QtWidgets.QDockWidget(self._selection_title, window)
        self.selection_dock.setObjectName(SELECTION_DOCK_OBJECT_NAME)
        self._stats_title = ui.groupBox_stats.title() or "Test Statistics"
        self.stats_dock = QtWidgets.QDockWidget(self._stats_title, window)
        self.stats_dock.setObjectName(STATS_DOCK_OBJECT_NAME)


        features = (
            QtWidgets.QDockWidget.DockWidgetClosable
            | QtWidgets.QDockWidget.DockWidgetMovable
            | QtWidgets.QDockWidget.DockWidgetFloatable
        )
        for dock in (self.selection_dock, self.stats_dock):
            dock.setFeatures(features)
            dock.setAllowedAreas(QtCore.Qt.AllDockWidgetAreas)

        # Reparent the panels into their docks before replacing the central
        # widget: setCentralWidget deletes the old splitters container.
        self.selection_dock.setWidget(ui.Selection_splitter)
        # the right margin rides on a wrapper (the bottom dock area spans
        # the full window width, so the central layout's margin never
        # reaches this panel) — a QGroupBox recomputes its own margins when
        # the title flips, so the inset must NOT live on the group box
        stats_content = QtWidgets.QWidget()
        stats_content_layout = QtWidgets.QHBoxLayout(stats_content)
        stats_content_layout.setContentsMargins(0, 0, STATS_DOCK_RIGHT_MARGIN_PX, 0)
        stats_content_layout.setSpacing(0)
        stats_content_layout.addWidget(ui.groupBox_stats)
        self.stats_dock.setWidget(stats_content)
        # The dock title bar already names the panel; showing the group box
        # title too would repeat "Test Statistics" immediately below it.
        ui.groupBox_stats.setTitle("")

        # Task 14 (user directive 2026-12-23): the dock's content keeps a
        # LEFT margin off the window edge — the mirror of the right-side
        # dock->tab gap (measurement recorded on the constant). Vertical
        # stacking is untouched: QSplitter lays its children inside
        # contentsRect, so the y positions and the sum(sizes) height math
        # stay as pinned and the dock grows the margin wider.
        ui.Selection_splitter.setContentsMargins(FILTERS_DOCK_LEFT_MARGIN_PX, 0, 0, 0)

        # fork(falbany): issue #69 — the stock title bar stays: a custom
        # grip strip was tried (issue #69, discarded 2026-12-22 after live
        # testing — too small and unreliable to drag) and the classic bar's
        # drag/dock/float affordances won.
        # double-clicking a splitter handle asks for the default sizes back
        ui.Selection_splitter.sizesReset.connect(self._resetSplitterSizes)

        # fork(falbany): issue #69 — a chevron toggle must re-fit the sizes
        # (user-reported: a collapsed section kept its old splitter slot and
        # left a blank dead band under the header). The toggled section is
        # pinned at its current sizeHint (the bare 28 px header when
        # collapsed) and the freed space flows to the expanded sections —
        # Task 10 (user ruling 2026-12-22): when NO section is expanded the
        # slack sinks below the last section into the trailing stretch
        # child, never between the headers.
        # The restore path blocks the sections' signals while it re-applies
        # the saved flags (_restore_section_states) — there the restored
        # sizes must win, not a mid-restore rebalance.
        for section in self._sections():
            section.collapsedChanged.connect(
                lambda _collapsed, sec=section: ui.Selection_splitter.rebalanceAfterCollapse(sec)
            )

        ui.tabControl.setParent(None)
        # a QTabWidget ignores setContentsMargins (the pane is laid out from
        # style metrics), so the right margin rides a wrapper central widget
        # — the same pattern as the stats dock's wrapper
        chart_content = QtWidgets.QWidget()
        chart_content_layout = QtWidgets.QHBoxLayout(chart_content)
        chart_content_layout.setContentsMargins(
            0, 0, WINDOW_CONTENT_RIGHT_MARGIN_PX, 0
        )
        chart_content_layout.setSpacing(0)
        chart_content_layout.addWidget(ui.tabControl)
        window.setCentralWidget(chart_content)

        self._build_view_menu()
        config = getSetting().workspace
        if restore_layout_state(window, config.layout_state):
            self._sync_actions()
            # fork(falbany): issue #69 — restore order matters: dock state
            # first (it may create/move widgets), then the splitter sizes,
            # then the section collapse states, so Qt's auto-redistribution
            # cannot fight the restored geometry
            self._restore_splitter_sizes(config.selection_splitter_sizes)
            self._restore_section_states(config.section_states)
            # fork(falbany): issue #69 Task 10 (user ruling 2026-12-22) —
            # configs written before the stretch-child/sanitize work carry
            # dead bands inside the persisted sizes (a collapsed section
            # parked at ~330 px); applying them verbatim re-opens the
            # screenshot-2 geometry at every launch. The heal is DEFERRED
            # like the fresh-install pin below: before the first layout
            # pass the splitter reports all-zero sizes, so an inline run
            # would see nothing to heal (changed=False) and silently no-op.
            QtCore.QTimer.singleShot(0, self._sanitizeRestoredGeometry)
        else:
            self._apply_default_layout()
            # fork(falbany): issue #69 — the fresh-install sidebar gets the
            # same distribution as Reset Layout: collapsed sections pinned
            # at the bare 28 px header, no dead bands at first paint. The
            # dock's final height only exists after the first layout pass
            # (a pin made here, before the window shows, would be rescaled
            # by the pending layout), so the call is deferred to the next
            # event-loop turn.
            QtCore.QTimer.singleShot(0, self._applyInitialSplitterSizes)

    def _build_view_menu(self) -> None:
        window = self.window
        self.view_menu = QtWidgets.QMenu(window.tr("View"), window)

        self.selection_action = QtWidgets.QAction(self._selection_title, window)
        self.selection_action.setCheckable(True)
        self.selection_action.setIcon(convert2QIcon(_FILTER_ICON_SVG))
        self.selection_action.setShortcut(QtGui.QKeySequence(FILTERS_SHORTCUT))
        self.stats_action = QtWidgets.QAction(self.stats_dock.windowTitle(), window)
        self.stats_action.setCheckable(True)
        self.stats_action.setIcon(convert2QIcon(_STATS_ICON_SVG))
        self.stats_action.setShortcut(QtGui.QKeySequence(STATS_SHORTCUT))

        for action, dock in (
            (self.selection_action, self.selection_dock),
            (self.stats_action, self.stats_dock),
        ):
            action.triggered.connect(dock.setVisible)
            dock.visibilityChanged.connect(action.setChecked)

        self.reset_action = QtWidgets.QAction(window.tr("Reset Layout"), window)
        self.reset_action.setIcon(convert2QIcon(_RESET_ICON_SVG))
        self.reset_action.setShortcut(QtGui.QKeySequence(RESET_LAYOUT_SHORTCUT))
        self.reset_action.triggered.connect(self.reset_layout)

        # Register the shortcuts on the window itself; the menu only lives in
        # a tool button's drop-down, so its actions alone may not be active.
        for action in (self.selection_action, self.stats_action, self.reset_action):
            window.addAction(action)

        self.view_menu.setToolTipsVisible(True)
        self.view_menu.addAction(self.selection_action)
        self.view_menu.addAction(self.stats_action)
        self.view_menu.addSeparator()
        self.view_menu.addAction(self.reset_action)

        # Expose the panel toggles as a drop-down button in the header bar
        # instead of a separate menu bar entry.
        self.view_button = QtWidgets.QToolButton(window)
        self.view_button.setObjectName("viewButton")
        self.view_button.setText(window.tr("View"))
        self.view_button.setIcon(convert2QIcon(_VIEW_ICON_SVG))
        # Match the Utility button: icon + text, no drop-down arrow.
        self.view_button.setMenu(self.view_menu)
        self.view_button.setStyleSheet("QToolButton::menu-indicator{image:none}")
        self.view_button.setPopupMode(QtWidgets.QToolButton.ToolButtonPopupMode.InstantPopup)
        self.view_button.setToolButtonStyle(QtCore.Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.view_toolbar_action = window.ui.toolBar.addWidget(self.view_button)
        self._update_tooltips()

    def _update_tooltips(self) -> None:
        """Show each action's shortcut both in its menu item and on hover."""
        window = self.window
        self.selection_action.setToolTip(
            f"{window.tr('Show or hide the Filters panel')} ({_shortcut_label(FILTERS_SHORTCUT)})"
        )
        self.stats_action.setToolTip(
            f"{window.tr('Show or hide the Test Statistics panel')}"
            f" ({_shortcut_label(STATS_SHORTCUT)})"
        )
        self.reset_action.setToolTip(
            f"{window.tr('Restore the default panel layout')}"
            f" ({_shortcut_label(RESET_LAYOUT_SHORTCUT)})"
        )
        self.view_button.setToolTip(
            f"{window.tr('Show or hide panels')}\n"
            f"{self._selection_title}: {_shortcut_label(FILTERS_SHORTCUT)}\n"
            f"{self._stats_title}: {_shortcut_label(STATS_SHORTCUT)}\n"
            f"{window.tr('Reset Layout')}: {_shortcut_label(RESET_LAYOUT_SHORTCUT)}"
        )

    def _sync_actions(self) -> None:
        self.selection_action.setChecked(not self.selection_dock.isHidden())
        self.stats_action.setChecked(not self.stats_dock.isHidden())

    def _sections(self) -> list[CollapsibleSection]:
        """The ``CollapsibleSection``s hosted by the Selection splitter."""
        splitter = self.window.ui.Selection_splitter
        sections = []
        for i in range(splitter.count()):
            widget = splitter.widget(i)
            if isinstance(widget, CollapsibleSection):
                sections.append(widget)
        return sections

    def _restore_splitter_sizes(self, text: str) -> None:
        """Apply saved splitter sizes when their count still matches.

        Task 10 (user ruling 2026-12-22): the splitter carries the trailing
        stretch sink, so valid payloads have one value per child (seven
        since the Task 12 split). A payload one value short is a legacy
        pre-sink shape: the missing trailing value (the sink) is zero-
        padded so the user's section geometry still restores — the
        sanitize pass heals the dead bands those legacy payloads contain.
        Anything else leaves the splitter's auto-redistributed geometry
        untouched (the restore branch never falls back to defaults).
        """
        splitter = self.window.ui.Selection_splitter
        sizes = decode_splitter_sizes(text)
        if sizes is None:
            return
        count = splitter.count()
        if len(sizes) == count:
            splitter.setSizes(sizes)
        elif len(sizes) == count - 1:
            splitter.setSizes(sizes + [0])

    def _sanitizeRestoredGeometry(self) -> None:
        """Deferred sanitize call (see ``__init__`` and
        ``_sanitize_restored_geometry``). Never raises: the window may
        already have been closed and destroyed by the time the event loop
        delivers the deferred call."""
        with contextlib.suppress(RuntimeError):
            self._sanitize_restored_geometry()

    def _sanitize_restored_geometry(self) -> None:
        """Self-heal stale dead-band geometry baked into persisted sizes.

        Task 10 (user ruling 2026-12-22): every COLLAPSED section restored
        taller than its header plus ``RESTORE_COLLAPSED_SLACK_PX`` is pinned
        down to the header height; its slack flows to the expanded peers
        (proportionally to their restored sizes) with any rounding remainder
        going to the stretch child. Expanded sections keep their restored
        sizes — the user's honest geometry never gets rewritten here.
        """
        splitter = self.window.ui.Selection_splitter
        sizes = splitter.sizes()
        ceiling = HEADER_HEIGHT_PX + RESTORE_COLLAPSED_SLACK_PX
        slack = 0
        changed = False
        for section in self._sections():
            if not section.isCollapsed():
                continue
            index = splitter.indexOf(section)
            if not 0 <= index < len(sizes) or sizes[index] <= ceiling:
                continue
            slack += sizes[index] - HEADER_HEIGHT_PX
            sizes[index] = HEADER_HEIGHT_PX
            changed = True
        if not changed:
            return
        peer_indexes = [
            splitter.indexOf(section)
            for section in self._sections()
            if not section.isCollapsed() and 0 <= splitter.indexOf(section) < len(sizes)
        ]
        peer_sizes = [sizes[i] for i in peer_indexes]
        peer_sum = sum(peer_sizes)
        if peer_sum > 0 and slack > 0:
            allocated = 0
            running = 0
            for j, index in enumerate(peer_indexes):
                running += peer_sizes[j]
                share = slack * running // peer_sum - allocated
                allocated += share
                sizes[index] += share
            slack -= allocated
        if slack > 0:
            stretch = stretch_child_index(splitter)
            if stretch >= 0:
                sizes[stretch] += slack
        splitter.setSizes(sizes)

    def _restore_section_states(self, text: str) -> None:
        """Apply saved collapse flags for the sections still known.

        Task 12 (user ruling 2026-12-23): a pre-split config saves the
        merged section's state under the ``section_sites_heads`` key —
        that state maps onto BOTH ``section_sites`` and ``section_heads``
        so the user's last intent survives the split. New saves write only
        the split keys."""
        states = decode_section_states(text)
        if states is None:
            return
        merged = states.pop("section_sites_heads", None)
        if merged is not None:
            states.setdefault("section_sites", merged)
            states.setdefault("section_heads", merged)
        for section in self._sections():
            name = section.objectName()
            if name in states:
                # fork(falbany): issue #69 — applying the saved flags must
                # NOT rebalance: the splitter sizes were restored explicitly
                # one step above (dock-state -> sizes -> states order) and
                # are the user's saved geometry; a rebalance fired by
                # collapsedChanged would redistribute them mid-restore.
                # Blocking each section's signals keeps the collapse wiring
                # (connected in __init__) out of the restore path.
                with QtCore.QSignalBlocker(section):
                    section.setCollapsed(states[name])

    def _apply_default_splitter_sizes(self) -> None:
        """Distribute the sidebar height the way a fresh sidebar looks.

        Collapsed sections are pinned at their minimum (the bare 28 px
        header — no blank pixels under a header), hidden children stay at
        zero, and the expanded children share out the remaining height in
        proportion to their size hints. Raw hint weights would not do:
        ``setSizes`` scales them to fill the free space, which would inflate
        the collapsed sections past their header height. Task 10 (user
        ruling 2026-12-22): the trailing stretch child is weight 0 like the
        collapsed sections — sections keep priority; when NO section is
        expanded the whole pool sinks below the last section instead of
        inflating headers.
        """
        splitter = self.window.ui.Selection_splitter
        count = splitter.count()
        available = sum(splitter.sizes())
        stretch = stretch_child_index(splitter)
        sizes = [0] * count
        expanded: list[int] = []
        for i in range(count):
            widget = splitter.widget(i)
            if widget is None:
                continue
            if widget.isHidden():
                continue  # stays at zero while hidden
            if i == stretch:
                continue  # the sink receives the leftover, never a share
            if isinstance(widget, CollapsibleSection) and widget.isCollapsed():
                sizes[i] = max(widget.minimumSizeHint().height(), 1)
            else:
                expanded.append(i)
        pool = available - sum(sizes)
        if not expanded:
            if stretch >= 0:
                sizes[stretch] = max(pool, 0)
            splitter.setSizes(sizes)
            return
        if pool <= 0:
            splitter.setSizes(sizes)
            return
        hints = [max(splitter.widget(i).sizeHint().height(), 1) for i in expanded]
        hint_sum = sum(hints)
        allocated = 0
        running = 0
        for j, i in enumerate(expanded):
            running += hints[j]
            share = pool * running // hint_sum - allocated
            allocated += share
            sizes[i] = share
        splitter.setSizes(sizes)

    def _applyInitialSplitterSizes(self) -> None:
        """Deferred fresh-install distribution (see ``__init__``).

        Never raises: the window may already have been closed and destroyed
        by the time the event loop delivers the deferred call."""
        with contextlib.suppress(RuntimeError):
            self._apply_default_splitter_sizes()

    def _resetSplitterSizes(self) -> None:
        """Re-apply the default size distribution and persist it (issue #69).

        The double-click reset deliberately touches sizes only — the
        sections' collapse states belong to the user, not the splitter.
        """
        self._apply_default_splitter_sizes()
        splitter = self.window.ui.Selection_splitter
        getSetting().workspace.selection_splitter_sizes = encode_splitter_sizes(splitter)

    def _apply_default_layout(self) -> None:
        window = self.window
        window.addDockWidget(QtCore.Qt.LeftDockWidgetArea, self.selection_dock)
        window.addDockWidget(QtCore.Qt.BottomDockWidgetArea, self.stats_dock)
        window.setCorner(QtCore.Qt.BottomLeftCorner, QtCore.Qt.LeftDockWidgetArea)

        window.resizeDocks([self.selection_dock], [DEFAULT_SIDEBAR_WIDTH], QtCore.Qt.Horizontal)
        window.resizeDocks([self.stats_dock], [DEFAULT_STATS_HEIGHT], QtCore.Qt.Vertical)
        self.selection_dock.show()
        self.stats_dock.show()
        self._sync_actions()

    def reset_layout(self) -> None:
        """Restore the default dock areas, geometry and section states."""
        config = getSetting().workspace
        config.layout_state = ""
        # fork(falbany): issue #69 — forget the persisted sidebar geometry too
        config.selection_splitter_sizes = ""
        config.section_states = ""
        for dock in (self.selection_dock, self.stats_dock):
            dock.setFloating(False)
        self._apply_default_layout()
        # back to the default collapse pattern, then the natural size
        # distribution over it
        for section in self._sections():
            default = DEFAULT_COLLAPSED.get(section.objectName())
            if default is not None:
                section.setCollapsed(default)
        self._apply_default_splitter_sizes()

    def save_layout(self) -> None:
        """Capture the current dock layout into the settings; never raise."""
        try:
            encoded = encode_layout_state(self.window)
            if encoded:
                getSetting().workspace.layout_state = encoded
            # fork(falbany): issue #69 — persist the sidebar geometry next
            # to the dock state; unlike layout_state this is written even
            # when the dock state itself encodes empty
            config = getSetting().workspace
            splitter = self.window.ui.Selection_splitter
            config.selection_splitter_sizes = encode_splitter_sizes(splitter)
            config.section_states = encode_section_states(self._section_states())
        except Exception:
            pass  # a failed capture must never take the app down (NG#1 rule)

    def _section_states(self) -> dict[str, bool]:
        """The current collapse flags, keyed by section objectName."""
        return {section.objectName(): section.isCollapsed() for section in self._sections()}

    def retranslate(self) -> None:
        """Refresh menu and dock labels after a language change."""
        window = self.window
        self.view_menu.setTitle(window.tr("View"))
        self.view_button.setText(window.tr("View"))
        self._selection_title = window.tr("Filters")
        self.selection_dock.setWindowTitle(self._selection_title)
        self.selection_action.setText(self._selection_title)
        # ui.retranslateUi() writes the new translated title into the group
        # box first; move it to the dock title bar and clear the duplicate.
        stats_title = window.ui.groupBox_stats.title() or self._stats_title
        self._stats_title = stats_title
        self.stats_dock.setWindowTitle(stats_title)
        self.stats_action.setText(stats_title)
        window.ui.groupBox_stats.setTitle("")
        self.reset_action.setText(window.tr("Reset Layout"))
        self._update_tooltips()


def install_workspace(window: QtWidgets.QMainWindow) -> Workspace:
    """Create the dock workspace for ``window``."""
    return Workspace(window)
