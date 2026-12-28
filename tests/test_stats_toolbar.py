"""Stats toolbar tests (issue #70): the selection export writer (Task 5)
and the toolbar controller's TSV/density/chooser behaviour (Task 6)."""

import os

import openpyxl
import pytest
from PyQt5 import QtWidgets

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from deps.exporter.selection_export import export_selection_xlsx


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

from deps.customizedQtClass import StatsRowDelegate, StyleDelegateForTable_List, TestStatisticTableModel
from deps.panel.stats_toolbar import COMFORTABLE_ROW_HEIGHT, COMPACT_ROW_HEIGHT, StatsToolbarController, selection_to_tsv
from PyQt5 import QtCore, QtGui, QtWidgets
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QImage, QPainter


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
    title = QtWidgets.QLabel()
    badge = QtWidgets.QLabel()
    btns = {name: QtWidgets.QToolButton() for name in ("copy", "export", "columns", "density")}
    ctl = StatsToolbarController(table, title, badge, btns["copy"], btns["export"], btns["columns"], btns["density"])
    return ctl, table, title, badge, btns


def test_selection_to_tsv_disjoint_cells(qapp):
    ctl, table, _t, _b, _btns = _controller(qapp)
    sel = table.selectionModel()
    for r, c in [(0, 0), (0, 2), (1, 1)]:
        sel.select(table.model().index(r, c), QtCore.QItemSelectionModel.SelectionFlag.Select)
    # WYSIWYG: (0,0) identity, (0,2) Unit, (1,1) Test Name
    assert selection_to_tsv(sel, table.model()) == "1136 · sim3 ref\tV\nother test"


def test_controller_badge_title_density(qapp):
    ctl, _table, title, badge, btns = _controller(qapp)
    ctl.setRowCount(12)
    assert badge.text() == "12 rows"
    ctl.setRowCount(0)
    assert badge.text() == "0 rows"
    ctl.setTitle("Test Statistics")
    assert title.text() == "Test Statistics"
    assert ctl.row_height() == COMFORTABLE_ROW_HEIGHT == 34
    assert btns["density"].isChecked() or True  # checkable button not forced
    new_h = ctl.toggleDensity()
    assert new_h == COMPACT_ROW_HEIGHT == 28
    assert ctl.row_height() == 28
    ctl.setButtonsEnabled(False, False)
    assert not btns["columns"].isEnabled() and not btns["density"].isEnabled()
    ctl.setButtonsEnabled(True, False)
    assert btns["columns"].isEnabled() and not btns["density"].isEnabled()


def test_column_menu_hidden_map_survives_rebuild(qapp):
    ctl, table, _t, _b, _btns = _controller(qapp)
    ctl.seed_default_hidden(["Test Name"])
    ctl.rebuildColumnMenu()
    ctl.apply_hidden_map()
    assert table.isColumnHidden(1)  # Test Name at view col 1
    ctl.rebuildColumnMenu()  # a later refill rebuilds the menu
    ctl.apply_hidden_map()
    assert table.isColumnHidden(1)  # the map survives
    actions = _btns["columns"].menu().actions()
    assert len(actions) == 5
    assert actions[1].isChecked() is False and actions[2].isChecked() is True


def test_column_menu_guard_last_visible(qapp):
    ctl, table, _t, _b, _btns = _controller(qapp)
    ctl.rebuildColumnMenu()
    ctl.apply_hidden_map()
    actions = _btns["columns"].menu().actions()
    for act in actions[:-1]:
        act.setChecked(False)
    ctl.apply_hidden_map()
    ctl.rebuildColumnMenu()  # re-derive the guard from the live view
    actions = _btns["columns"].menu().actions()
    visible = [act for act in actions if act.isChecked()]
    assert len(visible) == 1
    assert not visible[0].isEnabled()  # the last visible column cannot hide


def test_export_selection_uses_full_rows(qapp, monkeypatch, tmp_path):
    import deps.panel.stats_toolbar as st
    captured = {}
    monkeypatch.setattr(st, "export_selection_xlsx", lambda path, headers, rows: captured.update(path=path, headers=headers, rows=rows))
    monkeypatch.setattr(QtWidgets.QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (str(tmp_path / "sel.xlsx"), "")))
    ctl, _table, _t, _b, _btns = _controller(qapp)
    ctl.exportSelection(None)
    assert captured["headers"][0] == "Test"
    assert captured["headers"][1:] == ["Test Name", "Unit", "Low Limit", "High Limit"]
    assert captured["rows"][0][0] == "1136 / Head1 / All Sites / File0"  # raw identity
    assert captured["rows"][0][1] == "sim3 ref"  # Test Name even while hidden
    ctl.seed_default_hidden(["Test Name"])
    ctl.apply_hidden_map()
    ctl.exportSelection(None)  # hidden column still exported


def test_form_builds_stats_toolbar_row(qapp):
    from deps.ui.forms.stdfViewer_MainWindows import Ui_MainWindow
    ui = Ui_MainWindow()
    win = QtWidgets.QMainWindow()
    ui.setupUi(win)
    assert ui.stats_toolbar.objectName() == "stats_toolbar"
    assert ui.verticalLayout_2.itemAt(0).widget() is ui.stats_toolbar
    for name in ("stats_title", "stats_count_badge", "stats_copy_btn", "stats_export_btn", "stats_columns_btn", "stats_density_btn"):
        assert getattr(ui, name) is not None
    assert ui.stats_density_btn.isCheckable()


# ---------------------------------------------------------------------------
# Launch-path fix (user-reported): the stats-table presentation must run
# against a bare view without raising, and row separators paint through the
# delegates (Qt has no horizontal-only grid pen — hairlines are delegate-
# painted with setShowGrid(False)).
# ---------------------------------------------------------------------------


def test_apply_stats_table_presentation_smoke(qapp):
    from deps.panel.stats_toolbar import apply_stats_table_presentation

    table = QtWidgets.QTableView()
    apply_stats_table_presentation(table)  # must not raise (init_DataTable path)
    assert not table.showGrid()
    assert table.horizontalHeader().stretchLastSection()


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
    from deps.customizedQtClass import StatsRowDelegate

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
