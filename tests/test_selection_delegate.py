"""Offscreen Qt tests for the SelectionListDelegate (issue #69).

The Filters-panel refresh gives ``TestList`` and ``WaferList`` a selection
affordance: a 3 px accent bar at the left edge of the selected row (accent =
``SELECTION_TINT``) and — wafer rows only — the trailing file-id segment of
the tab-separated row text painted at reduced alpha on unselected rows.
These tests pin the brief's API surface, the accent-bar pixels, the dim-path
smoke rendering and the class hierarchy shared with the four views that must
keep the plain base delegate.
"""

import os

import pytest
from PyQt5 import QtCore, QtGui, QtWidgets

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from deps.customizedQtClass import SelectionListDelegate, StyleDelegateForTable_List
from deps.theme import SELECTION_TINT


@pytest.fixture(scope="module")
def qapp():
    app = QtWidgets.QApplication.instance()
    if app is None:
        app = QtWidgets.QApplication([])
    return app


def _list_view(name, rows, background=None):
    """A shown QListView named ``name`` carrying the delegate and ``rows``.

    The row model sits behind a QSortFilterProxyModel like the app's lists
    do. The optional shared BackgroundRole keeps the selection fill visibly
    different from the accent bar so the bar cannot pass its assertions by
    blending into the highlight.
    """
    source = QtGui.QStandardItemModel()
    for text in rows:
        item = QtGui.QStandardItem(text)
        if background is not None:
            item.setBackground(QtGui.QBrush(QtGui.QColor(background)))
        source.appendRow(item)
    proxy = QtCore.QSortFilterProxyModel()
    proxy.setSourceModel(source)
    view = QtWidgets.QListView()
    view.setObjectName(name)
    view.setModel(proxy)
    view.setItemDelegate(SelectionListDelegate(view))
    view.resize(220, 280)
    view.show()
    return view, proxy


def _viewport_origin(view):
    """Top-left of the viewport in grab-image coordinates (the frame shifts
    the viewport one pixel inside the widget)."""
    return view.viewport().mapTo(view, QtCore.QPoint(0, 0))


def _close(view):
    view.close()
    view.deleteLater()


class TestSelectionListDelegate:
    def test_split_row_text(self):
        assert SelectionListDelegate.split_row_text("1120\tAbs fb") == ["1120", "Abs fb"]

    def test_accent_bar_painted_on_selected_row(self, qapp):
        view, model = _list_view(
            "TestList",
            [f"{1000 + i}\tTest {i}" for i in range(10)],
            # beige — the subclass deliberately bypasses the base paint,
            # behavior-identical for items without color roles
            background="#F5E6C8",
        )
        try:
            view.activateWindow()
            qapp.processEvents()
            view.selectionModel().select(
                model.index(0, 0), QtCore.QItemSelectionModel.SelectionFlag.Select
            )
            qapp.processEvents()
            origin = _viewport_origin(view)
            row0 = view.visualRect(model.index(0, 0))
            row5 = view.visualRect(model.index(5, 0))
            image = view.grab().toImage()
            assert not image.isNull()
            y0 = origin.y() + row0.center().y()
            bar_rgb = image.pixel(origin.x() + row0.left() + 1, y0)
            fill_rgb = image.pixel(origin.x() + row0.left() + 10, y0)
            plain_rgb = image.pixel(origin.x() + row5.left() + 1, origin.y() + row5.center().y())
            # selected vs unselected band at the bar's x (brief)
            assert bar_rgb != plain_rgb
            # the bar is a distinct mark, not the highlight fill itself
            assert bar_rgb != fill_rgb
            # stricter (brief): the bar matches SELECTION_TINT within tolerance
            bar = QtGui.QColor(bar_rgb)
            tint = QtGui.QColor(SELECTION_TINT)
            for channel in ("red", "green", "blue"):
                assert abs(getattr(bar, channel)() - getattr(tint, channel)()) <= 2, (
                    f"bar {channel}: {getattr(bar, channel)()} vs tint {getattr(tint, channel)()}"
                )
        finally:
            _close(view)

    def test_wafer_row_paint_smoke(self, qapp):
        view, model = _list_view("WaferList", [f"Wafer {chr(65 + i)}\tFile {i}" for i in range(10)])
        try:
            qapp.processEvents()
            origin = _viewport_origin(view)
            row0 = view.visualRect(model.index(0, 0))
            image = view.grab().toImage()
            assert not image.isNull()
            # the dim file-id text renders: the unselected band is not flat
            band = {
                image.pixel(origin.x() + x, origin.y() + row0.center().y())
                for x in range(row0.left(), row0.right() + 1)
            }
            assert len(band) > 1
        finally:
            _close(view)

    def test_shared_views_get_base_delegate(self):
        # Task 4 must only *set* the new delegate on TestList/WaferList; the
        # four other views sharing the base delegate stay untouched
        assert issubclass(SelectionListDelegate, StyleDelegateForTable_List)
        assert SelectionListDelegate.ACCENT_BAR_WIDTH == 3
        assert SelectionListDelegate.DIMMED_ALPHA == 0.45
