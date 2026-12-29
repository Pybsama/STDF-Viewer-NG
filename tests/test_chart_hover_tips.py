"""Regression tests for the chart hover tips under pyqtgraph 0.14.

pyqtgraph 0.14's ScatterPlotItem.hoverEvent calls every tip callable as
``tip(x=..., y=..., data=...)`` — a tip function without the ``data``
kwarg raises TypeError, pyqtgraph catches it into a RuntimeWarning, and
the hover tip silently never renders. Every scatter tip this app installs
must tolerate the ``data`` kwarg. The correlation chart got this fix in
PR #78; the trend chart's split mode was missed."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PyQt5 import QtWidgets

import pyqtgraph as pg

from deps.SharedSrc import setSettingDefaultSymbol


@pytest.fixture(scope="module")
def qapp():
    app = QtWidgets.QApplication.instance()
    if app is None:
        app = QtWidgets.QApplication([])
    return app


def _trend_chart(data):
    """A TrendChart drawn with one file's data dict shaped as the
    fetcher hands it over (rankList present = split mode)."""
    from deps.ChartWidgets import TrendChart

    setSettingDefaultSymbol(1)
    chart = TrendChart()
    info = {0: {"TEST_NUM": 42, "TEST_NAME": "tip_test", "LLimit": 0.0,
                "LSpec": 1.0, "HLimit": 10.0, "HSpec": 9.0, "Unit": "uA"}}
    chart.setData({"TestInfo": info, "Data": {0: data}})
    return chart


def _first_trend_tip(chart):
    pdi = next(
        it for it in chart.view_list[0].addedItems if isinstance(it, pg.PlotDataItem)
    )
    return pdi.scatter.opts["tip"]


def test_trend_split_mode_tip_accepts_pyqtgraph_data_kwarg(qapp):
    """pyqtgraph 0.14 calls tip(x=..., y=..., data=...): the split-mode
    tip must accept the extra kwarg and still translate the plotted rank
    (x) back to the real DUTIndex through the rank map."""
    chart = _trend_chart(
        {
            1: {
                "rankList": [1, 2, 3],
                "dutList": [10, 20, 30],
                "dataList": [1.0, 2.0, 3.0],
                "Min": 1.0, "Max": 3.0, "Mean": 2.0,
                "Median": 2.0, "SDev": 1.0,
            }
        }
    )
    tip = _first_trend_tip(chart)
    # the exact call shape pyqtgraph's hoverEvent uses
    text = tip(x=2.0, y=2.0, data=None)
    assert "DUTIndex: 20" in text
    assert "Value: 2" in text


def test_trend_plain_mode_tip_accepts_pyqtgraph_data_kwarg(qapp):
    """The plain-mode tip is a str.format callable: it must tolerate the
    data kwarg pyqtgraph 0.14 adds and keep the DUTIndex formatting."""
    chart = _trend_chart(
        {
            1: {
                "dutList": [1, 2, 3],
                "dataList": [1.0, 2.0, 3.0],
                "Min": 1.0, "Max": 3.0, "Mean": 2.0,
                "Median": 2.0, "SDev": 1.0,
            }
        }
    )
    tip = _first_trend_tip(chart)
    text = tip(x=2.0, y=2.0, data=None)
    assert "DUTIndex: 2" in text
