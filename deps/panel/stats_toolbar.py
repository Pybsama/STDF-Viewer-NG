"""Stats-table sidebar rail and helpers (issue #70).

Layout: ``StatsToolbarController`` embeds a container of
``[rail | dataTable]`` beside the table (layout-sidebar design) and wires
copy/export/chooser/density. Module-level helpers:

- ``apply_stats_table_presentation``  grid-off + column presentation
- ``selection_to_tsv``                WYSIWYG clipboard text
- ``bw_bare_table``                   header line + bare values for the
                                      bin/wafer self-labelled cells
- ``split_bw_label``                  identity split for bwmodel labels
                                      (lives in customizedQtClass,
                                      re-exported here)

MAINTENANCE: column set changes flow through
``StatsPanelMixin.updateStatTableContent`` (auto-size pass per column-set
change) -> ``fit_first_column`` (identity takes the slack on resize).
"""

from PyQt5 import QtCore, QtGui, QtWidgets
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QFileDialog

from deps.customizedQtClass import split_bw_label  # pylint: disable=unused-import  # noqa: F401 — re-exported for tests
from deps.exporter.selection_export import export_selection_xlsx

COMFORTABLE_ROW_HEIGHT = 34
COMPACT_ROW_HEIGHT = 28

# v2 ruling (issue #70): the fixed leading columns of the bin/wafer
# self-labelled cells, in canonical display order; per-bin and per-wafer-id
# columns follow in first-seen order (see getBinStatistics/getWaferStatistics
# "HHeader" in DataInterface — the display layer strips the labels into bare
# values)
BW_FIXED_COLUMNS = [
    "Yield", "Total", "Pass", "Failed", "Unknown", "Superseded", "Excluded",
]


def bw_bare_table(rows: "list[list]", headers: "list[str] | None" = None):
    """Turn legacy self-labeled bwmodel cells into a bare-value table with
    a real header line (v2 ruling, issue #70).

    ``(headers, tips, bare_rows)``: headers are the fixed columns in
    canonical order then per-bin/per-info columns in first-seen order;
    ``tips`` carry the bin names (moved out of the cells into the header
    tooltip); bare rows keep the ``(value, bin_num, isHbin)`` tuple shape —
    bin_num drives the colour fills — and pad missing columns with an
    em-dash. DataInterface shapes stay untouched: the legacy wafer-map
    exporter reads them verbatim."""
    header_order: list[str] = []
    header_tips: dict[str, str] = {}
    parsed = []
    for row in rows:
        prow = []
        for cell in row:
            text = str(cell[0])
            tip = ""
            if "\n" in text and text.rsplit("\n", maxsplit=1)[-1].startswith("Bin"):
                name, _, labelled = text.partition("\n")
                header, _, value = labelled.partition(":")
                header = header.strip()
                value = value.strip()
                tip = name.strip('"')
            elif ": " in text:
                header, _, value = text.partition(": ")
                header = header.strip()
                value = value.strip()
            else:
                header, value = text.strip(), ""
            if header not in header_order:
                header_order.append(header)
            if tip:
                header_tips[header] = tip
            prow.append((header, value, cell[1], cell[2]))
        parsed.append(prow)
    if headers is not None:
        # the DataInterface-derived order wins (first-seen per data build);
        # unknown headers still get their columns
        ordered = list(headers) + [h for h in header_order if h not in headers]
    else:
        ordered = [h for h in BW_FIXED_COLUMNS if h in header_order] + [
            h for h in header_order if h not in BW_FIXED_COLUMNS
        ]
    tips = [header_tips.get(h, "") for h in ordered]
    bare_rows = []
    for prow in parsed:
        lookup = {h: (v, b, i) for h, v, b, i in prow}
        bare_rows.append(
            [
                lookup.get(h, ("—", -1, False))
                for h in ordered
            ]
        )
    return ordered, tips, bare_rows


def apply_stats_table_presentation(table) -> None:
    """The dataTable-wide presentation (issue #70): no built-in grid — the
    row separators are delegate-painted hairlines (Qt has no horizontal-only
    grid pen) — and the last column stretches into the dead space. Called
    once from ``init_DataTable``; lives here so the launch path has a
    directly testable function."""
    table.setShowGrid(False)
    # stretch-first ruling (issue #70): the identity column absorbs the
    # slack; the other columns fit their contents/headers minimally
    table.horizontalHeader().setStretchLastSection(False)


def _tr(text: str) -> str:
    return QtWidgets.QApplication.translate("stats_toolbar", text)


def selection_to_tsv(selection_model, model) -> str:
    """The selected cells as TSV (rows newline-joined, cells tab-joined),
    exactly the text the user sees (WYSIWYG ``DisplayRole`` strings)."""
    indexes = sorted(
        selection_model.selectedIndexes(), key=lambda idx: (idx.row(), idx.column())
    )
    lines = []
    parts: list[str] = []
    current_row = None
    for idx in indexes:
        if current_row is not None and idx.row() != current_row:
            lines.append("\t".join(parts))
            parts = []
        current_row = idx.row()
        # astroid cannot introspect the PyQt5 enums (house pattern)
        text = model.data(idx, int(Qt.ItemDataRole.DisplayRole))  # pylint: disable=no-member
        parts.append(str(text) if text is not None else "")
    if parts:
        lines.append("\t".join(parts))
    return "\n".join(lines)


def _glyph_pixmap(kind: str, color: QtGui.QColor) -> QtGui.QPixmap:
    """Render one toolbar glyph (16-unit space) into a 64 px pixmap at
    device-pixel-ratio 4 — crisp at any DPI, no engine quirks on macOS."""
    pm = QtGui.QPixmap(64, 64)
    pm.fill(QtCore.Qt.GlobalColor.transparent)  # pylint: disable=no-member
    pm.setDevicePixelRatio(4.0)
    painter = QtGui.QPainter(pm)
    painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)  # pylint: disable=no-member
    pen = QtGui.QPen(color, 1.5)
    pen.setCapStyle(QtCore.Qt.PenCapStyle.RoundCap)  # pylint: disable=no-member
    pen.setJoinStyle(QtCore.Qt.PenJoinStyle.RoundJoin)  # pylint: disable=no-member
    painter.setPen(pen)
    painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)  # pylint: disable=no-member
    if kind == "copy":
        painter.drawRect(QtCore.QRectF(5.5, 5.5, 8, 8))
        painter.drawPolyline(
            QtCore.QPointF(3.5, 10.5), QtCore.QPointF(2.5, 10.5), QtCore.QPointF(2.5, 2.5),
            QtCore.QPointF(10.5, 2.5), QtCore.QPointF(10.5, 3.5),
        )
    elif kind == "export":
        painter.drawLine(QtCore.QLineF(8, 2.5, 8, 10))
        painter.drawPolyline(QtCore.QPointF(5, 7.2), QtCore.QPointF(8, 10.2), QtCore.QPointF(11, 7.2))
        painter.drawPolyline(
            QtCore.QPointF(2.5, 11), QtCore.QPointF(2.5, 13.5), QtCore.QPointF(13.5, 13.5),
            QtCore.QPointF(13.5, 11),
        )
    elif kind == "columns":
        painter.drawRect(QtCore.QRectF(2.5, 3, 11, 10))
        painter.drawLine(QtCore.QLineF(6.3, 3, 6.3, 13))
        painter.drawLine(QtCore.QLineF(9.7, 3, 9.7, 13))
    else:  # density
        painter.drawLine(QtCore.QLineF(2.5, 4, 13.5, 4))
        painter.drawLine(QtCore.QLineF(2.5, 8, 13.5, 8))
        painter.drawLine(QtCore.QLineF(2.5, 12, 13.5, 12))
    painter.end()
    return pm


class StatsToolbarController(QtCore.QObject):
    """Behaviour + the left vertical rail beside the stats table (issue #70,
    E ruling round 2 — layout-sidebar design): the rail is a real layout
    COLUMN left of the table — header and rows start right of it, nothing
    overlays or scrolls under it, and the container layout manages its
    height. Its glyphs re-render on PaletteChange so the ink always matches
    the active theme.

    ``hidden_map`` is session-scoped and keyed by RAW header name — column
    indexes shift between PTR/MPR/FTR header sets, names do not."""

    RAIL_WIDTH = 30

    def __init__(self, tableView):
        QtCore.QObject.__init__(self)
        self.table = tableView

        # --- the rail (runtime-built; the form no longer carries chrome) ---
        self.rail = QtWidgets.QWidget()
        self.rail.setObjectName("stats_rail")
        self.rail.setFixedWidth(self.RAIL_WIDTH)
        self.rail.setAttribute(QtCore.Qt.WidgetAttribute.WA_StyledBackground)  # pylint: disable=no-member
        rail_layout = QtWidgets.QVBoxLayout(self.rail)
        rail_layout.setContentsMargins(4, 8, 4, 8)
        rail_layout.setSpacing(6)
        self.badge_label = QtWidgets.QLabel(self.rail)
        self.badge_label.setObjectName("stats_rail_count")
        self.badge_label.setAlignment(
            QtCore.Qt.AlignmentFlag.AlignHCenter  # pylint: disable=no-member
            | QtCore.Qt.AlignmentFlag.AlignVCenter  # pylint: disable=no-member
        )  # pylint: disable=no-member
        rail_layout.addWidget(self.badge_label)
        self.copy_btn = QtWidgets.QToolButton(self.rail)
        self.copy_btn.setObjectName("stats_copy_btn")
        self.export_btn = QtWidgets.QToolButton(self.rail)
        self.export_btn.setObjectName("stats_export_btn")
        self.columns_btn = QtWidgets.QToolButton(self.rail)
        self.columns_btn.setObjectName("stats_columns_btn")
        self.density_btn = QtWidgets.QToolButton(self.rail)
        self.density_btn.setObjectName("stats_density_btn")
        self.density_btn.setCheckable(True)
        for btn in (self.copy_btn, self.export_btn, self.columns_btn, self.density_btn):
            btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)  # pylint: disable=no-member
            btn.setIconSize(QtCore.QSize(16, 16))
            rail_layout.addWidget(btn)
        # a plain click opens the chooser — DelayedPopup needs press-and-hold
        self.columns_btn.setPopupMode(QtWidgets.QToolButton.ToolButtonPopupMode.InstantPopup)  # pylint: disable=no-member
        # the controller owns its buttons end-to-end (the form no longer
        # builds them) — self-wire so the launch path cannot drift
        self.copy_btn.clicked.connect(self.copySelection)  # pylint: disable=no-member
        self.export_btn.clicked.connect(lambda: self.exportSelection(self.table.window()))  # pylint: disable=no-member
        self.density_btn.toggled.connect(self.setDensityComfortable)  # pylint: disable=no-member
        self.density_btn.setChecked(True)  # checked = comfortable (issue #70)
        # Ctrl/Cmd+C on the table copies the selected cells (platform
        # standard key, WidgetWithChildren scope so other tables/text
        # fields are untouched)
        copy_sc = QtWidgets.QShortcut(QtGui.QKeySequence.StandardKey.Copy, tableView)  # pylint: disable=no-member
        copy_sc.setContext(QtCore.Qt.ShortcutContext.WidgetWithChildrenShortcut)  # pylint: disable=no-member
        copy_sc.activated.connect(self.copySelection)  # pylint: disable=no-member
        self.copy_btn.setEnabled(False)
        self.export_btn.setEnabled(False)
        rail_layout.addStretch(1)

        self.hidden_map: dict[str, bool] = {}
        self.density_comfortable = True
        self._count = -1
        self._icon_specs = (
            (self.copy_btn, "copy"),
            (self.export_btn, "export"),
            (self.columns_btn, "columns"),
            (self.density_btn, "density"),
        )
        self.retranslate()
        self.apply_icons()
        self._embed_sidebar(tableView)
        # the rail is a layout column: it propagates no minimum size to the
        # outer layout, so the table carries the floor — the dock then opens
        # (and stops shrinking) tall enough to show the whole rail (round-4
        # ruling: the +34px bonus is retired — the sidebar layout needs no
        # extra headroom)
        self.table.setMinimumHeight(
            self.table.horizontalHeader().height() + self.rail.sizeHint().height()
        )
        self.table.installEventFilter(self)

    def _embed_sidebar(self, tableView):
        """Wrap the table in a container holding [rail | table] and swap the
        container into the table's parent layout at the table's old
        position. Bare tables (tests) without a parent layout keep the
        container as their new parent."""
        # capture the parent layout BEFORE the table is re-parented into
        # the container — afterwards parentWidget().layout() is the
        # container's own embed layout
        old_parent = tableView.parentWidget()
        old_layout = old_parent.layout() if old_parent is not None else None
        old_idx = old_layout.indexOf(tableView) if old_layout is not None else -1
        container = QtWidgets.QWidget()
        container.setObjectName("stats_table_container")
        # hold the reference: a parentless container is Python-owned and the
        # GC would take its children (rail + table) with it at return
        self.sidebar_container = container
        embed = QtWidgets.QHBoxLayout(container)
        embed.setContentsMargins(0, 0, 0, 0)
        embed.setSpacing(4)  # gap between the rail and the data table
        embed.addWidget(self.rail)
        embed.addWidget(tableView)
        if old_layout is not None:
            old_layout.removeWidget(tableView)
            old_layout.insertWidget(old_idx, container)

    FIRST_COLUMN_MIN_WIDTH = 260

    def fit_first_column(self):
        """User ruling round 3 + width follow-up: the old auto-fit sizing
        stays; the identity column takes the leftover viewport width on
        wide windows — never below its content fit or the 260px default
        floor (user report: the default width read too small) — and stays
        user-draggable (Interactive)."""
        model = self.table.model()
        if model is None or model.columnCount() < 2:
            return
        viewport_w = self.table.viewport().width()
        others = sum(
            self.table.columnWidth(c) for c in range(1, model.columnCount())
        )
        fit0 = max(
            self.table.horizontalHeader().sectionSizeHint(0),
            self.FIRST_COLUMN_MIN_WIDTH,
        )
        target = max(fit0, viewport_w - others)
        if self.table.columnWidth(0) != target:
            self.table.setColumnWidth(0, target)

    def eventFilter(self, obj, event):
        """Table resizes re-fit the first column; PaletteChange re-renders
        the glyphs so the ink always matches the active theme. Teardown
        fires events through this filter while the wrapped table is dying —
        the RuntimeError guard keeps destruction quiet."""
        try:
            event_type = event.type()
            if obj is self.table and event_type == QtCore.QEvent.Type.Resize:  # pylint: disable=no-member
                self.fit_first_column()
            elif event_type == QtCore.QEvent.Type.PaletteChange:  # pylint: disable=no-member
                self.apply_icons()
        except (RuntimeError, AttributeError):
            # RuntimeError: the wrapped table is being destroyed; AttributeError:
            # PyQt tears the wrapper down mid-filter — teardown noise, not errors
            return False
        return False

    def apply_icons(self):
        """Re-render every glyph from the CURRENT palette (Normal + Disabled)."""
        palette = QtWidgets.QApplication.palette()
        normal = palette.color(QtGui.QPalette.ColorRole.WindowText)  # pylint: disable=no-member
        disabled = palette.color(
            QtGui.QPalette.ColorGroup.Disabled,  # pylint: disable=no-member
            QtGui.QPalette.ColorRole.WindowText,  # pylint: disable=no-member
        )
        for btn, kind in self._icon_specs:
            icon = QtGui.QIcon()
            icon.addPixmap(_glyph_pixmap(kind, normal), QtGui.QIcon.Mode.Normal)  # pylint: disable=no-member
            icon.addPixmap(_glyph_pixmap(kind, disabled), QtGui.QIcon.Mode.Disabled)  # pylint: disable=no-member
            btn.setIcon(icon)

    def updateCopyExportEnabled(self):
        """Copy/export act on the selection — reflect it live (the stats
        panel reconnects this after every setModel swap)."""
        selection = self.table.selectionModel()
        has = bool(selection is not None and selection.selectedIndexes())
        self.copy_btn.setEnabled(has)
        self.export_btn.setEnabled(has)

    # -- labels (title/badge live here; the badge follows setRowCount) -----
    def setRowCount(self, n: int):
        """Show the row count in the rail badge (bare number, centred —
        the rail is 30 px wide; the tooltip carries "N rows"). The badge
        font scales down for wide counts so the value never clips."""
        self._count = n
        # >999 abbreviates ("1K+", "123K+"); the tooltip keeps the real count
        self.badge_label.setText(str(n) if n <= 999 else f"{n // 1000}K+")
        self._fit_badge_font()
        self.badge_label.setToolTip(_tr("%d rows") % n)

    def _fit_badge_font(self):
        """Shrink the badge font for wide counts: 3 digits fit at the base
        size inside the 30px rail; 4-5 digits scale down."""
        font = self.badge_label.font()
        digits = max(len(self.badge_label.text()), 1)
        font.setPixelSize(11 if digits <= 3 else max(7, int(20 / digits)))
        self.badge_label.setFont(font)

    # -- copy / export -----------------------------------------------------
    def copySelection(self):
        """Put the selected cells on the clipboard as TSV (no-op when empty)."""
        selection = self.table.selectionModel()
        if selection is None:
            return
        text = selection_to_tsv(selection, self.table.model())
        if text:
            QtWidgets.QApplication.clipboard().setText(text)

    def exportSelection(self, parent):
        """Ask for a path, then write the SELECTED rows' full model content
        to xlsx (no-op without a selection — the dialog never opens)."""
        model = self.table.model()
        if model is None or model.rowCount() == 0:
            return
        selection = self.table.selectionModel()
        wanted = sorted({idx.row() for idx in selection.selectedIndexes()}) if selection else []
        if not wanted:
            return
        path, _filter = QFileDialog.getSaveFileName(
            parent, _tr("Export Selection"), "stats_selection.xlsx", _tr("Excel (*.xlsx)")
        )
        if not path:
            return
        export_selection_xlsx(path, self._rawHeaders(model), self._fullRows(model, wanted))

    @staticmethod
    def _rawHeaders(model) -> "list[str]":
        """Labels for the exported sheet's header row. Stats models carry
        the identity label ("Test") outside hheader — synthesized — while
        bwmodel identity mode keeps its own label at hheader[0]."""
        if getattr(model, "has_identity", False):
            if getattr(model, "identity_label_in_hheader", False):
                return list(model.hheader)
            return ["Test"] + list(model.hheader)
        return ["Row"] + list(model.hheader)

    @staticmethod
    def _fullRows(model, wanted_rows=None) -> "list[list[str]]":
        """Full rows for the requested row indexes — identity label, Test
        Name and hidden columns included, so a file artifact never silently
        loses data. Stats models read their string content directly;
        bwmodel cells are (display, bin, isHbin) TUPLES, so those go through
        DisplayRole (xlsxwriter raises on tuples)."""
        if wanted_rows is None:
            wanted_rows = range(model.rowCount())
        identity = getattr(model, "has_identity", False)
        rows = []
        for r in wanted_rows:
            if identity:
                # identity label + every data cell through DisplayRole —
                # works for stats models (plain strings, hidden Test Name
                # included) AND bwmodel models (tuple cells would otherwise
                # leak into the sheet)
                row = []
                if r < len(model.vheader):
                    row.append(model.vheader[r])
                for c in range(1, model.columnCount()):
                    val = model.data(model.index(r, c), int(Qt.ItemDataRole.DisplayRole))  # pylint: disable=no-member
                    row.append("" if val is None else str(val))
            else:
                label = model.headerData(r, Qt.Orientation.Vertical, int(Qt.ItemDataRole.DisplayRole))  # pylint: disable=no-member
                row = [str(label) if label else ""]
                for c in range(model.columnCount()):
                    val = model.data(model.index(r, c), int(Qt.ItemDataRole.DisplayRole))  # pylint: disable=no-member
                    row.append("" if val is None else str(val))
            rows.append(row)
        return rows

    # -- column chooser (name-keyed hidden_map; see apply_hidden_map) ------
    def rebuildColumnMenu(self):
        """Rebuild the checkable per-column menu from the CURRENT model; the
        last visible column can never be unchecked (its action disables)."""
        model = self.table.model()
        if model is None:
            return
        menu = QtWidgets.QMenu(self.columns_btn)
        raw_names = self._rawHeaders(model)
        for col in range(model.columnCount()):
            name = raw_names[col] if col < len(raw_names) else ""
            # user report: the menu must read like the data — raw-case
            # names ("Test Name"), never the header's uppercase display
            act = QtWidgets.QAction(name or str(col), menu)
            act.setCheckable(True)
            act.setToolTip(_tr("Check to show, uncheck to hide"))
            act.setChecked(not self.hidden_map.get(name, False))
            act.toggled.connect(
                lambda checked, col=col, name=name: self._onColumnToggled(col, name, checked)
            )
            menu.addAction(act)
        self.columns_btn.setMenu(menu)
        self._updateChooserGuard()

    def _onColumnToggled(self, col: int, name: str, checked: bool):
        """Record the choice under the RAW header name and apply it live."""
        self.hidden_map[name] = not checked
        self.table.setColumnHidden(col, not checked)
        self._updateChooserGuard()

    def _updateChooserGuard(self):
        """Disable the action of the ONLY visible column — hiding it would
        leave nothing on screen."""
        menu = self.columns_btn.menu()
        if menu is None:
            return
        visible_actions = [act for act in menu.actions() if act.isChecked()]
        only = len(visible_actions) == 1
        for act in menu.actions():
            act.setEnabled(not (only and act.isChecked()))

    def seed_default_hidden(self, names: "list[str]"):
        """Fill map keys ABSENT from it (a user choice always wins)."""
        for name in names:
            self.hidden_map.setdefault(name, True)

    def apply_hidden_map(self):
        """Re-apply the name-keyed map to the current model's columns."""
        model = self.table.model()
        if model is None:
            return
        raw_names = self._rawHeaders(model)
        for col in range(model.columnCount()):
            name = raw_names[col] if col < len(raw_names) else ""
            self.table.setColumnHidden(col, bool(self.hidden_map.get(name, False)))
        self._updateChooserGuard()

    # -- density (applies immediately via resizeSections(Fixed)) -----------
    def row_height(self) -> int:
        """The stats-table default row height for the current density."""
        return COMFORTABLE_ROW_HEIGHT if self.density_comfortable else COMPACT_ROW_HEIGHT

    def toggleDensity(self) -> int:
        """Flip comfortable/compact and return the new row height."""
        self.density_comfortable = not self.density_comfortable
        return self.row_height()

    def setDensityComfortable(self, comfortable: bool):
        """Adopt the toggle button state and apply the row height NOW
        (user report: the toggle only changed heights on the next refresh).
        Global resize mode makes every existing row follow the default."""
        self.density_comfortable = bool(comfortable)
        header = self.table.verticalHeader()
        header.setDefaultSectionSize(self.row_height())
        header.resizeSections(QtWidgets.QHeaderView.ResizeMode.Fixed)  # pylint: disable=no-member

    # -- misc --------------------------------------------------------------
    def setButtonsEnabled(self, chooser: bool, density: bool):
        """Chooser + density enablement per tab (Bin/Wafer disable both;
        Correlate keeps the chooser but has no density rows of its own)."""
        self.columns_btn.setEnabled(chooser)
        self.density_btn.setEnabled(density)

    def retranslate(self):
        """Re-set the code-built strings (called from the window's
        retranslate path after new translators install)."""
        self.copy_btn.setToolTip(_tr("Copy selection as TSV"))
        self.copy_btn.setAccessibleName(_tr("Copy selection"))
        self.export_btn.setToolTip(_tr("Export selection to xlsx"))
        self.export_btn.setAccessibleName(_tr("Export selection"))
        self.columns_btn.setToolTip(_tr("Choose columns"))
        self.columns_btn.setAccessibleName(_tr("Choose columns"))
        self.density_btn.setToolTip(_tr("Toggle compact density"))
        self.density_btn.setAccessibleName(_tr("Toggle density"))
        if self._count >= 0:
            self.badge_label.setText(str(self._count))
            self._fit_badge_font()
            self.badge_label.setToolTip(_tr("%d rows") % self._count)
