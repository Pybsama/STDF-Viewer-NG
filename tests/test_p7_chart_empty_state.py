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
