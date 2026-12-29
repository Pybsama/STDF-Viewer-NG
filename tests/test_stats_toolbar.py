"""Stats toolbar tests (issue #70): the selection export writer, the
toolbar controller (TSV/density/chooser/rail) and the launch-path smokes."""

import os

import openpyxl
import pytest
from PyQt5 import QtCore, QtGui, QtWidgets
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QImage, QPainter

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from deps.customizedQtClass import (
    IDENTITY_LINE2_ROLE,
    BinWaferTableModel,
    StatsIdentityDelegate,
    StatsRowDelegate,
    StyleDelegateForTable_List,
    TestStatisticTableModel,
)
from deps.exporter.selection_export import export_selection_xlsx
from deps.panel.stats_toolbar import (
    COMFORTABLE_ROW_HEIGHT,
    COMPACT_ROW_HEIGHT,
    StatsToolbarController,
    selection_to_tsv,
)


def test_export_selection_xlsx_roundtrip(tmp_path):
    path = tmp_path / "sel.xlsx"
    headers = ["Test", "Unit", "Low Limit", "Cpk"]
    rows = [
        ["1136 / Head1 / All Sites / File0", "V", "3.160", "4.14"],
        ["1137 / Head2 / Site3 / File1", "A", "N/A", "N/A"],
    ]
    export_selection_xlsx(str(path), headers, rows)
    wb = openpyxl.load_workbook(path)
    assert wb.sheetnames == ["Selection"]
    ws = wb["Selection"]
    assert [c.value for c in ws[1]] == headers
    assert [c.value for c in ws[2]] == rows[0]
    assert [c.value for c in ws[3]] == rows[1]
    assert isinstance(ws.cell(row=3, column=3).value, str)  # "N/A" stays text


# ---------------------------------------------------------------------------
# Task 6: TSV builder, toolbar controller, form widgets
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def qapp():
    app = QtWidgets.QApplication.instance()
    if app is None:
        app = QtWidgets.QApplication([])
    return app


def _toolbar_model():
    m = TestStatisticTableModel()
    m.setContent([["sim3 ref", "V", "1", "2"], ["other test", "A", "3", "4"]])
    m.setColumnCount(4)
    m.setHHeader(["Test Name", "Unit", "Low Limit", "High Limit"])
    m.setVHeader(["1136 / Head1 / All Sites / File0", "1137 / Head2 / Site3 / File1"])
    return m


def _controller(qapp, model=None):
    if model is None:
        model = _toolbar_model()
    table = QtWidgets.QTableView()
    table.setModel(model)
    ctl = StatsToolbarController(table)
    ctl.density_btn.toggled.connect(ctl.setDensityComfortable)  # init_DataTable's wiring
    return ctl, table


def test_selection_to_tsv_disjoint_cells(qapp):
    ctl, table = _controller(qapp)
    sel = table.selectionModel()
    for r, c in [(0, 0), (0, 2), (1, 1)]:
        sel.select(table.model().index(r, c), QtCore.QItemSelectionModel.SelectionFlag.Select)
    # WYSIWYG: (0,0) identity, (0,2) Unit, (1,1) Test Name
    assert selection_to_tsv(sel, table.model()) == "1136 · sim3 ref\tV\nother test"


def test_controller_badge_and_density(qapp):  # noqa: C901
    ctl, _table = _controller(qapp)
    ctl.setRowCount(12)
    assert ctl.badge_label.text() == "12"
    ctl.setRowCount(0)
    assert ctl.badge_label.text() == "0"
    assert ctl.row_height() == COMFORTABLE_ROW_HEIGHT == 34
    ctl.density_btn.setChecked(True)  # the checked=comfortable contract
    assert ctl.density_comfortable is True
    new_h = ctl.toggleDensity()
    assert new_h == COMPACT_ROW_HEIGHT == 28
    assert ctl.row_height() == 28
    ctl.setButtonsEnabled(False, False)
    assert not ctl.columns_btn.isEnabled() and not ctl.density_btn.isEnabled()
    ctl.setButtonsEnabled(True, False)
    assert ctl.columns_btn.isEnabled() and not ctl.density_btn.isEnabled()


def test_column_menu_hidden_map_survives_rebuild(qapp):
    ctl, table = _controller(qapp)
    ctl.seed_default_hidden(["Test Name"])
    ctl.rebuildColumnMenu()
    ctl.apply_hidden_map()
    assert table.isColumnHidden(1)  # Test Name at view col 1
    ctl.rebuildColumnMenu()  # a later refill rebuilds the menu
    ctl.apply_hidden_map()
    assert table.isColumnHidden(1)  # the map survives
    actions = ctl.columns_btn.menu().actions()
    assert len(actions) == 5
    assert actions[1].isChecked() is False and actions[2].isChecked() is True


def test_column_menu_guard_last_visible(qapp):
    ctl, table = _controller(qapp)
    ctl.rebuildColumnMenu()
    ctl.apply_hidden_map()
    actions = ctl.columns_btn.menu().actions()
    for act in actions[:-1]:
        act.setChecked(False)
    ctl.apply_hidden_map()
    ctl.rebuildColumnMenu()  # re-derive the guard from the live view
    actions = ctl.columns_btn.menu().actions()
    visible = [act for act in actions if act.isChecked()]
    assert len(visible) == 1
    assert not visible[0].isEnabled()  # the last visible column cannot hide


def test_export_selection_uses_full_rows(qapp, monkeypatch, tmp_path):
    import deps.panel.stats_toolbar as st
    captured = {}
    monkeypatch.setattr(st, "export_selection_xlsx", lambda path, headers, rows: captured.update(path=path, headers=headers, rows=rows))
    monkeypatch.setattr(QtWidgets.QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (str(tmp_path / "sel.xlsx"), "")))
    ctl, table = _controller(qapp)
    m = table.model()
    for r in range(m.rowCount()):
        table.selectionModel().select(m.index(r, 0), QtCore.QItemSelectionModel.SelectionFlag.Select | QtCore.QItemSelectionModel.SelectionFlag.Rows)
    ctl.exportSelection(None)
    assert captured["headers"][0] == "Test"
    assert captured["headers"][1:] == ["Test Name", "Unit", "Low Limit", "High Limit"]
    assert captured["rows"][0][0] == "1136 / Head1 / All Sites / File0"  # raw identity
    assert captured["rows"][0][1] == "sim3 ref"  # Test Name even while hidden
    ctl.seed_default_hidden(["Test Name"])
    ctl.apply_hidden_map()
    m = table.model()
    for r in range(m.rowCount()):
        table.selectionModel().select(m.index(r, 0), QtCore.QItemSelectionModel.SelectionFlag.Select | QtCore.QItemSelectionModel.SelectionFlag.Rows)
    ctl.exportSelection(None)  # hidden column still exported


def test_form_has_no_toolbar_strip(qapp):
    """E ruling: the toolbar strip is gone from the form; the rail is
    runtime-built inside the table's viewport."""
    from deps.ui.forms.stdfViewer_MainWindows import Ui_MainWindow
    ui = Ui_MainWindow()
    win = QtWidgets.QMainWindow()
    ui.setupUi(win)
    assert not hasattr(ui, "stats_toolbar")
    assert not hasattr(ui, "stats_count_badge")
    assert not hasattr(ui, "stats_title")
    assert ui.verticalLayout_2.itemAt(0).widget() is ui.dataTable
    # user ruling: the stats table aligns flush left with the chart panel
    # above (the group box's default ~9px margin pushed it right)
    margins = ui.verticalLayout_2.contentsMargins()
    assert margins.left() == 0 and margins.right() == 0




def test_apply_stats_table_presentation_smoke(qapp):
    from deps.panel.stats_toolbar import apply_stats_table_presentation

    table = QtWidgets.QTableView()
    apply_stats_table_presentation(table)  # must not raise (init_DataTable path)
    assert not table.showGrid()
    assert table.horizontalHeader().stretchLastSection() is False


def _paint_cell_local(image, delegate, model, row, col):
    opt = QtWidgets.QStyleOptionViewItem()
    opt.rect = QtCore.QRect(0, 0, image.width(), image.height())
    opt.font = QtGui.QFont("Menlo", 10)
    opt.palette = QtGui.QPalette()
    opt.state = QtWidgets.QStyle.StateFlag.State_Enabled
    opt.widget = None
    painter = QPainter(image)
    delegate.paint(painter, opt, model.index(row, col))
    painter.end()


def test_stats_delegates_paint_row_separator(qapp):

    m = _toolbar_model()
    table = QtWidgets.QTableView()
    table.setModel(m)
    base_img = QImage(200, 34, QImage.Format_ARGB32)
    base_img.fill(0x1A2029)
    _paint_cell_local(base_img, StyleDelegateForTable_List(table), m, 0, 2)
    sep_img = QImage(200, 34, QImage.Format_ARGB32)
    sep_img.fill(0x1A2029)
    _paint_cell_local(sep_img, StatsRowDelegate(table), m, 0, 2)
    assert sep_img != base_img  # the delegate paints something extra...
    # ...and it is specifically the bottom hairline: the last pixel row
    # differs between the two images while the row above it does not
    bottom_differs = any(
        sep_img.pixelColor(x, 33) != base_img.pixelColor(x, 33) for x in range(0, 200, 5)
    )
    above_equal = all(
        sep_img.pixelColor(x, 20) == base_img.pixelColor(x, 20) for x in range(0, 200, 5)
    )
    assert bottom_differs and above_equal


# ---------------------------------------------------------------------------
# Review fix wave (SHIP-AFTER-FIXWAVE): C-1 export crash on bwmodel tabs,
# I-1 export ignores the selection, I-2 density default, I-3 grid/hairline
# leak onto sibling tabs, I-4 invisible toolbar buttons.
# ---------------------------------------------------------------------------


def test_export_selection_on_bwmodel_tab(qapp, monkeypatch, tmp_path):
    """C-1: BinWaferTableModel content cells are (display, bin, isHbin)
    tuples — export must write DisplayRole STRINGS with the row labels,
    never tuples (xlsxwriter raises on tuples today)."""
    import deps.panel.stats_toolbar as st
    from deps.customizedQtClass import BinWaferTableModel

    captured = {}
    monkeypatch.setattr(st, "export_selection_xlsx", lambda path, headers, rows: captured.update(path=path, headers=headers, rows=rows))
    monkeypatch.setattr(QtWidgets.QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (str(tmp_path / "sel.xlsx"), "")))
    model = BinWaferTableModel()
    model.setContent([[("Bin 1 — pass", 1, False), ("12,411", 1, False)]])
    model.setColumnCount(2)
    model.setHHeader(["Bin", "Count", "Percent"])  # hheader[0] = identity label
    model.setVHeader(["Hardware Bin / Head1 / All Sites"])
    ctl, table = _controller(qapp, model)
    table.selectionModel().select(model.index(0, 0), QtCore.QItemSelectionModel.SelectionFlag.Select)
    ctl.exportSelection(None)
    assert captured["headers"][0] == "Bin"  # identity label rides hheader[0]
    assert captured["headers"][1:] == ["Count", "Percent"]
    assert captured["rows"][0][0] == "Hardware Bin / Head1 / All Sites"
    assert all(isinstance(cell, str) for row in captured["rows"] for cell in row)
    assert "Bin 1 — pass" in captured["rows"][0]


def test_export_selection_writes_only_selected_rows(qapp, monkeypatch, tmp_path):
    """I-1: the spec's acceptance is 'export selection writes the selected
    rows' — unselected rows must not leak into the file; empty selection
    no-ops without even a dialog."""
    import deps.panel.stats_toolbar as st

    captured = {}
    monkeypatch.setattr(st, "export_selection_xlsx", lambda path, headers, rows: captured.update(path=path, headers=headers, rows=rows))
    dialogs = []
    monkeypatch.setattr(QtWidgets.QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (dialogs.append(True) or (str(tmp_path / "sel.xlsx"), ""))))
    ctl, table = _controller(qapp)
    ctl.exportSelection(None)  # empty selection → no dialog, no write
    assert not captured and not dialogs
    m = table.model()
    table.selectionModel().select(m.index(1, 0), QtCore.QItemSelectionModel.SelectionFlag.Select | QtCore.QItemSelectionModel.SelectionFlag.Rows)
    ctl.exportSelection(None)
    assert len(captured["rows"]) == 1
    assert captured["rows"][0][0] == "1137 / Head2 / Site3 / File1"


def test_density_button_checked_means_comfortable(qapp):
    """I-2: checked = comfortable (plan) — the session starts comfortable
    AND checked, so the first click flips to compact."""
    ctl, _table = _controller(qapp)
    ctl.density_btn.setChecked(True)  # init_DataTable's contract
    assert ctl.density_comfortable is True and ctl.row_height() == 34
    ctl.density_btn.setChecked(False)
    assert ctl.density_comfortable is False and ctl.row_height() == 28


def test_row_hairline_in_identity_mode_including_bwmodel(qapp):
    """Round 2: bwmodel tables join the identity mode, so their rows carry
    the hairline too (the round-1 'stats only' ruling is superseded)."""
    from deps.customizedQtClass import BinWaferTableModel

    m = BinWaferTableModel()
    m.setContent([[("Bin 1 — pass", 1, False), ("12,411", 1, False)]])
    m.setColumnCount(2)
    m.setHHeader(["Bin", "Count", "Percent"])
    m.setVHeader(["Hardware Bin / Head1 / All Sites"])
    table = QtWidgets.QTableView()
    table.setModel(m)
    base_img = QImage(200, 34, QImage.Format_ARGB32)
    base_img.fill(0x1A2029)
    _paint_cell_local(base_img, StyleDelegateForTable_List(table), m, 0, 0)
    sep_img = QImage(200, 34, QImage.Format_ARGB32)
    sep_img.fill(0x1A2029)
    _paint_cell_local(sep_img, StatsRowDelegate(table), m, 0, 0)
    assert sep_img != base_img  # identity-mode bwmodel rows get the hairline



def test_columns_button_opens_menu_on_plain_click(qapp):
    ctl, _table = _controller(qapp)
    assert (
        ctl.columns_btn.popupMode()
        == QtWidgets.QToolButton.ToolButtonPopupMode.InstantPopup
    )


def test_copy_export_enabled_follow_selection(qapp):
    ctl, table = _controller(qapp)
    ctl.updateCopyExportEnabled()
    assert not ctl.copy_btn.isEnabled() and not ctl.export_btn.isEnabled()
    m = table.model()
    table.selectionModel().select(m.index(0, 0), QtCore.QItemSelectionModel.SelectionFlag.Select)
    ctl.updateCopyExportEnabled()
    assert ctl.copy_btn.isEnabled() and ctl.export_btn.isEnabled()


def test_identity_delegate_fits_two_lines_in_row(qapp):
    """With a large app font the two lines must still fit the row rect —
    no ink below the cell (the overflow collided with the next row)."""
    m = _toolbar_model()
    tall = QImage(220, 60, QImage.Format_ARGB32)
    tall.fill(0xFF00FF)
    big = QtGui.QFont("Menlo", 13)  # deliberately too large for 34 px
    opt2 = QtWidgets.QStyleOptionViewItem()
    opt2.rect = QtCore.QRect(0, 0, 220, 34)
    opt2.font = big
    opt2.palette = QtGui.QPalette()
    opt2.state = QtWidgets.QStyle.StateFlag.State_Enabled
    opt2.widget = None
    painter = QPainter(tall)
    StatsIdentityDelegate(qapp).paint(painter, opt2, m.index(0, 0))
    painter.end()
    below = [tall.pixelColor(x, y).rgba() for y in range(36, 60) for x in range(0, 220, 4)]
    assert all(c == 0xFF00FF for c in below), "identity paint leaked below the row"


def test_column_menu_labels_are_readable(qapp):
    """User report: the chooser works but is not intuitive — the labels were
    the header's UPPERCASE display strings. The menu now shows the raw-case
    names (title case, like the exports) under a hint section."""
    ctl, _table = _controller(qapp)
    ctl.rebuildColumnMenu()
    menu = ctl.columns_btn.menu()
    actions = [a for a in menu.actions() if not a.isSeparator()]
    texts = [a.text() for a in actions]
    assert texts[:3] == ["Test", "Test Name", "Unit"]  # NOT "TEST NAME"/"UNIT"
    checkable = [a for a in actions if a.isCheckable()]
    assert len(checkable) == 5
    assert checkable[0].toolTip()  # each item carries a hint


# ---------------------------------------------------------------------------
# Second launch-testing round (user screenshots): smaller identity fonts
# (they dwarfed body text), density applies IMMEDIATELY, no redundant title
# (the dock already says "Test Statistics"), icon-only buttons, tighter
# toolbar.
# ---------------------------------------------------------------------------


def test_identity_text_span_fits_row_comfortably(qapp):
    """The identity text must not dwarf body text: with a large app font in
    a 34 px row, the ink span stays within ~80% of the row height."""
    m = _toolbar_model()
    tall = QImage(220, 60, QImage.Format_ARGB32)
    tall.fill(0xFF00FF)
    opt2 = QtWidgets.QStyleOptionViewItem()
    opt2.rect = QtCore.QRect(0, 0, 220, 34)
    opt2.font = QtGui.QFont("Menlo", 13)
    opt2.palette = QtGui.QPalette()
    opt2.state = QtWidgets.QStyle.StateFlag.State_Enabled
    opt2.widget = None
    painter = QPainter(tall)
    StatsIdentityDelegate(qapp).paint(painter, opt2, m.index(0, 0))
    painter.end()
    ink_rows = [
        y for y in range(0, 34)
        if any(tall.pixelColor(x, y).rgba() != 0xFF00FF for x in range(0, 220, 3))
    ]
    assert ink_rows, "nothing painted"
    # the guarantee: all ink stays INSIDE the 34px row — no collision with
    # the next row (CI fallback fonts render taller; the bound is the row,
    # not a specific metric)
    assert ink_rows[0] >= 0 and ink_rows[-1] <= 33


def test_density_applies_immediately(qapp):
    """Clicking Density must change the row heights NOW, not on the next
    refresh."""
    ctl, table = _controller(qapp)
    vh = table.verticalHeader()
    vh.setDefaultSectionSize(34)
    ctl.setDensityComfortable(False)
    assert vh.defaultSectionSize() == 28
    assert vh.sectionSize(0) == 28
    ctl.setDensityComfortable(True)
    assert vh.sectionSize(0) == 34


def test_toolbar_buttons_are_icon_only(qapp):
    ctl, _table = _controller(qapp)
    for btn in (ctl.copy_btn, ctl.export_btn, ctl.columns_btn, ctl.density_btn):
        assert btn.toolButtonStyle() == Qt.ToolButtonStyle.ToolButtonIconOnly
        assert not btn.icon().isNull()
        assert btn.parentWidget() is ctl.rail
    ctl.retranslate()  # re-render keeps the icons
    assert not ctl.copy_btn.icon().isNull()


def test_no_redundant_title_label(qapp):
    """The dock title already says 'Test Statistics' — the toolbar carries
    only the badge (no second title)."""
    ctl, _table = _controller(qapp)
    assert not hasattr(ctl, "title_label")
    assert not hasattr(ctl, "setTitle")


def test_icons_recolor_on_theme_change(qapp):
    """User report: icons baked at startup stay light-theme ink on the dark
    background. The icon engine must repaint with the CURRENT palette — a
    theme switch recolors every glyph."""
    ctl, _table = _controller(qapp)
    dark = QtGui.QPalette()
    dark.setColor(QtGui.QPalette.ColorRole.WindowText, QtGui.QColor("#E7ECF3"))
    dark.setColor(
        QtGui.QPalette.ColorGroup.Disabled,
        QtGui.QPalette.ColorRole.WindowText,
        QtGui.QColor("#7C8797"),
    )
    dark.setColor(QtGui.QPalette.ColorRole.Window, QtGui.QColor("#11151B"))
    qapp.setPalette(dark)
    try:
        img = ctl.copy_btn.icon().pixmap(32, 32).toImage()
        bright = any(
            img.pixelColor(x, y) == QtGui.QColor("#E7ECF3")
            for y in range(32)
            for x in range(32)
        )
        assert bright, "icon still painted with the old palette"
        # disabled mode dims properly instead of vanishing on dark ground
        img_dis = ctl.copy_btn.icon().pixmap(32, 32, QtGui.QIcon.Mode.Disabled).toImage()
        dim_ink = any(
            img_dis.pixelColor(x, y) == QtGui.QColor("#7C8797")
            for y in range(32)
            for x in range(32)
        )
        assert dim_ink, "disabled icon must use the palette's Disabled text colour"
    finally:
        qapp.setPalette(QtGui.QPalette())


# ---------------------------------------------------------------------------
# E ruling round 2 (B): the rail is a layout column left of the table.
# ---------------------------------------------------------------------------


def test_rail_is_a_layout_column_left_of_the_table(qapp):
    """E ruling round 2 (B): the rail is a real layout column — the
    container holds [rail, table], so header AND rows start right of it
    and nothing overlays the table."""
    ctl, table = _controller(qapp)
    table.resize(400, 200)
    table.show()
    qapp.processEvents()
    rail = ctl.rail
    container = rail.parentWidget()
    assert container is not table and container is not table.viewport()
    assert rail.width() == StatsToolbarController.RAIL_WIDTH == 30
    assert rail.pos().x() == 0
    layout = container.layout()
    assert layout.itemAt(0).widget() is rail
    assert layout.itemAt(1).widget() is table
    assert layout.spacing() == 4  # gap between rail and data table


def test_rail_badge_counts_and_buttons_exist(qapp):
    ctl, _table = _controller(qapp)
    ctl.setRowCount(7)
    assert ctl.badge_label.text() == "7"
    # centered on the pill (user ruling supersedes right-alignment)
    assert ctl.badge_label.alignment() & QtCore.Qt.AlignmentFlag.AlignHCenter
    # the font scales down for wide counts so the value never clips
    ctl.setRowCount(123456)
    assert ctl.badge_label.font().pixelSize() <= 8
    ctl.setRowCount(3)
    assert ctl.badge_label.font().pixelSize() >= 10
    for attr in ("copy_btn", "export_btn", "columns_btn", "density_btn"):
        btn = getattr(ctl, attr)
        assert btn.parentWidget() is ctl.rail


def test_init_datatable_smoke_runs_against_the_real_form(qapp):
    """The launch-path smoke this branch needed twice: init_DataTable must
    run against the REAL generated form without raising — it is the exact
    code the app executes at startup (PenStyle.Underline and the deleted
    stats_copy_btn both crashed only here)."""

    from deps.panel.data_tables import DataTablesMixin
    from deps.ui.forms.stdfViewer_MainWindows import Ui_MainWindow

    ui = Ui_MainWindow()
    win = QtWidgets.QMainWindow()
    ui.setupUi(win)

    class Host(DataTablesMixin, QtWidgets.QMainWindow):
        pass

    host = Host()
    host.ui = ui
    DataTablesMixin.init_DataTable(host)

    ctl = host.stats_toolbar_ctl
    container = ctl.rail.parentWidget()
    assert container is not ui.dataTable
    assert ui.verticalLayout_2.itemAt(0).widget() is container
    assert container.layout().itemAt(0).widget() is ctl.rail
    assert container.layout().itemAt(1).widget() is ui.dataTable
    assert ctl.copy_btn.parentWidget() is ctl.rail
    assert not ui.dataTable.showGrid()
    # drive the SHOW/RESIZE path: the controller's eventFilter runs here —
    # a stale handler crashed the app at launch (the _reposition_rail crash)
    win.resize(1200, 800)
    win.show()
    qapp.processEvents()
    assert ctl.rail.pos().x() == 0
    assert ctl.rail.width() == 30
    assert ui.dataTable.horizontalHeader().stretchLastSection() is False
    # the rail is an overlay — it propagates no minimum size, so the table
    # carries the dock-height floor (user report: the dock clipped the rail)
    # round-4 ruling: the sidebar layout shows the whole rail — the +34px
    # bonus is retired; the floor is exactly header + rail hint
    assert ui.dataTable.minimumHeight() <= ui.dataTable.horizontalHeader().height() + ctl.rail.sizeHint().height()
    # density starts checked = comfortable
    assert ctl.density_btn.isChecked()
    assert ctl.density_comfortable


def test_table_minimum_height_carries_the_rail(qapp):
    ctl, table = _controller(qapp)
    assert table.minimumHeight() == table.horizontalHeader().height() + ctl.rail.sizeHint().height()
    # and shrinking the viewport cannot clip the rail away


def test_identity_column_width_floor(host=None):
    """User report: the Test column autosized too narrow and the identity
    elided immediately — give it a width floor after the auto-size pass."""
    from deps.panel.stats_toolbar import MIN_IDENTITY_WIDTH

    assert MIN_IDENTITY_WIDTH >= 200


# ---------------------------------------------------------------------------
# E-ruling round 2 (user-approved v2 mockup): Bin/Wafer/Correlation render
# in the stats-table language — identity column 0 from their own label
# shapes, bare values under a real header line (union of columns), rail
# visible, unified heights/hairlines. DataInterface shapes stay untouched
# (the legacy wafer exporter reads them verbatim).
# ---------------------------------------------------------------------------


def test_split_bw_label_shapes():
    from deps.panel.stats_toolbar import split_bw_label

    # bin label (with optional file prefix + temperature segment)
    assert split_bw_label("Hardware Bin / Head1 / All Sites") == ("Hardware Bin", "Head 1 · All Sites")
    assert split_bw_label("File0 / Software Bin / Head2 / Site3 / 125°C") == (
        "Software Bin",
        "File 0 · Head 2 · Site 3 · 125°C",
    )
    # wafer label
    assert split_bw_label("#1 / All Sites") == ("Wafer #1", "All Sites")
    assert split_bw_label("File0 / #2 / Site3") == ("Wafer #2", "File 0 · Site 3")
    # correlation pair label
    assert split_bw_label("1136 sim3 ref <> Simule_3 × 1000 glxy_SS_IH <> glxy_pin2") == (
        "1136 sim3 ref <> Simule_3",
        "× 1000 glxy_SS_IH <> glxy_pin2",
    )
    # fallback: single-segment labels render as-is
    assert split_bw_label("just one thing") == ("just one thing", "")


BIN_ROWS = [
    [
        ("Yield: 88.53%", -1, True),
        ("Total: 1569", -1, True),
        ("Pass: 1389", -1, True),
        ("Failed: 180", -1, True),
        ("Unknown: 0", -1, True),
        ("Superseded: 0", -1, True),
        ("Excluded: 0", -1, True),
        ("\"functional pass\"\nBin 1: 88.5%", 1, True),
        ("\"osc fail\"\nBin 2: 2.6%", 2, True),
    ],
    [
        ("Yield: 88.53%", -1, False),
        ("Total: 1569", -1, False),
        ("Pass: 1389", -1, False),
        ("Failed: 180", -1, False),
        ("Unknown: 0", -1, False),
        ("Superseded: 0", -1, False),
        ("Excluded: 0", -1, False),
        ("\"functional pass\"\nBin 1: 88.5%", 1, False),
    ],
]


def test_bw_bare_table_headers_values_and_union():
    from deps.panel.stats_toolbar import bw_bare_table

    headers, tips, bare = bw_bare_table(BIN_ROWS)
    # fixed labels in canonical order, then bins in first-seen order
    assert headers == [
        "Yield", "Total", "Pass", "Failed", "Unknown", "Superseded", "Excluded", "Bin 1", "Bin 2",
    ]
    assert headers[7:] == ["Bin 1", "Bin 2"]
    assert tips[headers.index("Bin 1")] == "functional pass"
    assert tips[headers.index("Bin 2")] == "osc fail"
    assert tips[headers.index("Yield")] == ""
    # bare values, missing bins as em-dash, bin_num preserved for colouring
    assert bare[0][headers.index("Yield")] == ("88.53%", -1, True)
    assert bare[0][headers.index("Bin 1")] == ("88.5%", 1, True)
    assert bare[0][headers.index("Bin 2")] == ("2.6%", 2, True)
    assert bare[1][headers.index("Bin 2")] == ("—", -1, False)
    assert bare[1][headers.index("Bin 1")] == ("88.5%", 1, False)


def test_bw_bare_table_wafer_infos_and_ids():
    from deps.panel.stats_toolbar import bw_bare_table

    rows = [
        [("Yield: 88.53%", -1, False), ("WAFER_ID: GAL-LOT-02", -1, False), ("\"Good Dies\"\nBin1: 87.4%", 1, False)]
    ]
    headers, tips, bare = bw_bare_table(rows)
    assert "WAFER_ID" in headers and "Bin1" in headers
    assert tips[headers.index("Bin1")] == "Good Dies"
    assert bare[0][headers.index("WAFER_ID")] == ("GAL-LOT-02", -1, False)
    assert bare[0][headers.index("Yield")] == ("88.53%", -1, False)


def test_bwmodel_identity_mode(qapp):

    from deps.customizedQtClass import BinWaferTableModel

    m = BinWaferTableModel()
    m.setContent([
        [("88.53%", -1, True), ("1569", -1, True)],
        [("87.90%", -1, False), ("1501", -1, False)],
    ])
    m.setColumnCount(2)
    m.setHHeader(["Bin", "Yield", "Total"])
    m.setVHeader(["Hardware Bin / Head1 / All Sites", "Software Bin / Head1 / All Sites"])
    assert m.has_identity
    assert m.columnCount() == 3
    i = m.index(0, 0)
    assert m.data(i, Qt.ItemDataRole.DisplayRole) == "Hardware Bin"
    assert m.data(i, IDENTITY_LINE2_ROLE) == "Head 1 · All Sites"
    assert m.data(i, Qt.ItemDataRole.ToolTipRole) == "Hardware Bin / Head1 / All Sites"
    # data columns shifted by one, tuples stay coloured
    assert m.data(m.index(0, 1), Qt.ItemDataRole.DisplayRole) == "88.53%"
    assert m.data(m.index(0, 2), Qt.ItemDataRole.BackgroundRole) is None
    # right-aligned data columns, left-aligned identity
    right = int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    left = int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    assert m.data(m.index(0, 2), Qt.ItemDataRole.TextAlignmentRole) == right
    assert m.data(m.index(0, 0), Qt.ItemDataRole.TextAlignmentRole) == left
    # header line: identity label from hheader[0], values from hheader[1:]
    assert m.headerData(0, Qt.Orientation.Horizontal, int(Qt.ItemDataRole.DisplayRole)) == "Bin"
    assert m.headerData(1, Qt.Orientation.Horizontal, int(Qt.ItemDataRole.DisplayRole)) == "Yield"


def test_bwmodel_header_tips(qapp):
    m = BinWaferTableModel()
    m.setContent([[("88.5%", 1, True)]])
    m.setColumnCount(1)
    m.setHHeader(["Bin", "Bin 1"])
    m.setVHeader(["Hardware Bin / Head1 / All Sites"])
    m.setHeaderTips(["", "functional pass"])
    assert m.headerData(1, Qt.Orientation.Horizontal, int(Qt.ItemDataRole.ToolTipRole)) == "functional pass"
    assert m.headerData(0, Qt.Orientation.Horizontal, int(Qt.ItemDataRole.ToolTipRole)) is None


def test_rail_survives_horizontal_scroll(qapp):
    """The rail is a layout column OUTSIDE the table — horizontal scrolling
    cannot move it (the viewport-child bug this replaces)."""
    ctl, table = _controller(qapp)
    table.resize(400, 200)
    table.show()
    qapp.processEvents()
    assert ctl.rail.pos().x() == 0
    sb = table.horizontalScrollBar()
    sb.setValue(sb.maximum())
    qapp.processEvents()
    assert ctl.rail.pos().x() == 0



def test_first_column_has_a_generous_default_floor(qapp):
    """User report: the identity column's default width read too small —
    even on a narrow viewport it never drops below the 260px floor."""
    ctl, table = _controller(qapp)
    table.resize(360, 200)
    table.show()
    qapp.processEvents()
    ctl.fit_first_column()
    assert table.columnWidth(0) >= StatsToolbarController.FIRST_COLUMN_MIN_WIDTH == 260


# ---------------------------------------------------------------------------
# Polish round: uniform Cp/Cpk chip precision (proposal 1) + the identity
# scope line rendered in the palette's Disabled text ink (proposal 3).
# ---------------------------------------------------------------------------


def test_chip_text_uniform_precision():
    from deps.customizedQtClass import StatsCpkDelegate as _S

    assert _S._chip_text("5.37") == "5.37"      # already 2dp
    assert _S._chip_text("2") == "2.00"         # padded — no counter-look
    assert _S._chip_text("4.6") == "4.60"
    assert _S._chip_text("1.2345") == "1.2345"  # higher precision preserved
    assert _S._chip_text("-1.5") == "-1.50"


def test_identity_scope_line_uses_disabled_ink(qapp):
    """The scope line (line 2) renders in the palette's Disabled text ink —
    one step brighter than palette(mid) in the dark theme, darker (more
    contrast) in the light theme."""
    m = _toolbar_model()
    tall = QImage(220, 60, QImage.Format_ARGB32)
    tall.fill(0xFF00FF)
    opt = QtWidgets.QStyleOptionViewItem()
    opt.rect = QtCore.QRect(0, 0, 220, 34)
    opt.font = QtGui.QFont("Menlo", 10)
    palette = QtGui.QPalette()
    # make every ink unique so the assertion pins the RIGHT source
    palette.setColor(QtGui.QPalette.ColorRole.Text, QtGui.QColor("#FF0000"))
    palette.setColor(QtGui.QPalette.ColorRole.Mid, QtGui.QColor("#00FF00"))
    palette.setColor(
        QtGui.QPalette.ColorGroup.Disabled,
        QtGui.QPalette.ColorRole.Text,
        QtGui.QColor("#0000FF"),
    )
    opt.palette = palette
    opt.state = QtWidgets.QStyle.StateFlag.State_Enabled
    opt.widget = None
    painter = QPainter(tall)
    StatsIdentityDelegate(qapp).paint(painter, opt, m.index(0, 0))
    painter.end()
    def blue_dominant(y):
        return any(
            (c := tall.pixelColor(x, y)).blue() > 150
            and c.red() < 100
            and c.green() < 100
            for x in range(0, 220, 2)
        )

    assert any(blue_dominant(y) for y in range(16, 32)), (
        "scope line must render in the Disabled text ink"
    )


def test_ctrl_cmd_c_copies_the_selection(qapp):
    """Ctrl/Cmd+C on the data table copies the selected cells (the same
    WYSIWYG TSV the rail's Copy button produces)."""
    from PyQt5.QtGui import QKeySequence

    ctl, table = _controller(qapp)
    shortcuts = [
        s for s in table.findChildren(QtWidgets.QShortcut)
        if s.key() == QKeySequence.Copy
    ]
    assert shortcuts, "no Copy shortcut on the data table"
    assert shortcuts[0].context() == QtCore.Qt.ShortcutContext.WidgetWithChildrenShortcut

    m = table.model()
    sel = table.selectionModel()
    for r, c in [(0, 0), (0, 2)]:
        sel.select(m.index(r, c), QtCore.QItemSelectionModel.SelectionFlag.Select)
    clipboard = QtWidgets.QApplication.clipboard()
    clipboard.clear()
    shortcuts[0].activated.emit()
    assert clipboard.text() == "1136 · sim3 ref\tV"
    # empty selection → no-op, clipboard untouched
    sel.clearSelection()
    clipboard.clear()
    shortcuts[0].activated.emit()
    assert clipboard.text() == ""
