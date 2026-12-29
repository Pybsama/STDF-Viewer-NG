"""Offscreen Qt tests for issue #71 — the status-bar zone widgets.

Covers the LoadChip facade (Task 3) and the StatusContextZone composite
(Task 4): the load progress becomes a labelled chip, and the status bar
gains permanent context (load-state dot, counts, selection, render time)
that transient messages never blank out.

Spec: docs/superpowers/specs/2026-12-29-p7-states-feedback-design.md
"""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PyQt5 import QtWidgets

from deps.ui.status_zone import LoadChip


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
