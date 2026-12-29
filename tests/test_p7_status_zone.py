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
from PyQt5 import QtTest, QtWidgets

from deps.ui.status_zone import LoadChip, StatusContextZone, format_selection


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


# ---------------------------------------------------------------------------
# Task 4: the StatusContextZone composite
# ---------------------------------------------------------------------------


class TestStatusContextZone:
    def test_transient_timeout(self, qapp):
        """A timed message shows, then clears — without blanking the
        permanent zones (the bug being fixed)."""
        zone = StatusContextZone()
        zone.show_transient("Loading STD file...", 80)
        assert zone.transient_text() == "Loading STD file..."
        QtTest.QTest.qWait(200)
        assert zone.transient_text() == ""

    def test_transient_sticky(self, qapp):
        """duration 0 = sticky, exactly the legacy showMessage semantics."""
        zone = StatusContextZone()
        zone.show_transient("msg", 0)
        QtTest.QTest.qWait(150)
        assert zone.transient_text() == "msg"

    def test_transient_replaces_and_stops_pending_timeout(self, qapp):
        """A sticky message after a timed one must survive past the old
        deadline (the timer is stopped/restarted per message)."""
        zone = StatusContextZone()
        zone.show_transient("timed", 50)
        zone.show_transient("sticky", 0)
        QtTest.QTest.qWait(200)
        assert zone.transient_text() == "sticky"

    def test_dot_and_counts(self, qapp):
        """Counts render with thousands separators; clearing the counts
        returns the zone to its no-database copy."""
        zone = StatusContextZone()
        zone.set_load_state("loading")
        zone.set_counts(2, 1234, 12)
        assert "2" in zone.counts_text()
        assert "1,234" in zone.counts_text()
        assert "12" in zone.counts_text()
        zone.set_counts(None, None, None)
        assert zone.counts_text() == "No files loaded"

    def test_load_state_accessors(self, qapp):
        """The three states are addressable and reported back."""
        zone = StatusContextZone()
        assert zone.load_state() == "idle"
        zone.set_load_state("loading")
        assert zone.load_state() == "loading"
        zone.set_load_state("ready")
        assert zone.load_state() == "ready"

    def test_selection_formatting_and_elide(self, qapp):
        """0 tests → None; 1 → number · name; many → count; long names
        elide with a middle ellipsis."""
        assert format_selection([], False) is None
        assert (
            format_selection([(1136, 0, "Continuity_gate")], False)
            == "Selected: 1136 · Continuity_gate"
        )
        assert format_selection([(1, 0, "a"), (2, 0, "b")], False) == "Selected: 2 tests"
        long = format_selection([(1, 0, "x" * 60)], False)
        assert len(long) < 70
        assert "…" in long

    def test_wafer_selection_formatting(self, qapp):
        """Wafer tuples are (index, fid, name) — the name is the identity."""
        assert format_selection([(-2, -2, "wafer7")], True) == "Selected: wafer7"

    def test_selection_pill_none_shows_no_selection(self, qapp):
        """None → 'No selection' in the pill."""
        zone = StatusContextZone()
        zone.set_selection(None)
        assert zone.selection_text() == "No selection"
        zone.set_selection("Selected: 1136 · sim3_ref")
        assert zone.selection_text() == "Selected: 1136 · sim3_ref"

    def test_render_label(self, qapp):
        """One decimal, 'Render X.X s'; None hides it."""
        zone = StatusContextZone()
        assert zone.render_text() is None
        zone.set_render(0.42)
        assert zone.render_text() == "Render 0.4 s"
        zone.set_render(None)
        assert zone.render_text() is None

    def test_clear_transient(self, qapp):
        zone = StatusContextZone()
        zone.show_transient("msg", 0)
        zone.clear_transient()
        assert zone.transient_text() == ""
