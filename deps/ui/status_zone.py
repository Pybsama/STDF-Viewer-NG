"""Status-bar feedback widgets for issue #71 (P7 items 3 + 4).

Three pieces, in dependency order:

- **LoadChip** — the load-progress chip. The generated form's bare 250px
  ``QProgressBar`` told the user *how much* but never *what*; the chip
  adds a phase label ("Loading 3 files…", "Building charts… 7/12") and
  restyles the strip as the approved mockup's rounded pill. It is a
  **facade**: ``install_status_feedback`` re-binds ``window.ui.loaderProgress``
  to it while implementing the old widget's whole protocol
  (``setValue`` 0–10000, ``setFormat`` accepted-and-ignored, ``show``/``hide``,
  the maximum), so the six existing call sites in ``deps/loader.py`` and
  ``deps/panel/charts_tabs.py`` keep working untouched.

- **StatusContextZone** — the permanent context composite: load-state dot,
  file/test/site counts, transient-message label, selection pill and last
  render time, laid out ``[left][elastic transient][right]``.

- **P7StatusBar** + ``install_status_feedback`` — the minimal QStatusBar
  subclass routing ``showMessage`` into the zone's transient label, and
  the one-call installer that swaps the form's status bar at runtime.

Design intent (spec: docs/superpowers/specs/
2026-12-29-p7-states-feedback-design.md, Parts 3 + 4): Qt 5.15's
``QStatusBar`` right-clusters every permanent widget and draws transient
text only left of the first one — the mockup's
``[left zone][transient][right zone]`` order is impossible with plain
``insertPermanentWidget``. Hence the composite-at-x=0 arrangement; the
subclass keeps every existing ``showMessage`` caller working with zero
call-site changes. All colors resolve from the palette (or the brand
``ACCENT``) at use time — no literal theme branches.
"""

from PyQt5 import QtGui, QtWidgets

from deps.theme import ACCENT

# chip geometry (approved mockup proportions)
_CHIP_TRACK_WIDTH = 120
_CHIP_TRACK_HEIGHT = 8
_CHIP_RADIUS = 12

# load-state dot colors (spec Part 3) — fixed semantic tones, applied as
# literal colors because they must read identically in both themes
DOT_IDLE = "#7C8797"
DOT_LOADING = "#FFA04D"
DOT_READY = "#3FB950"


class LoadChip(QtWidgets.QWidget):
    """The load-progress chip — a facade over the ``loaderProgress`` protocol.

    Why a facade: the load pipeline and the chart-build batch address
    ``self.ui.loaderProgress`` directly (``setValue``/``setFormat``/
    ``show``/``hide``). Rebinding that name to this chip (see
    ``install_status_feedback``) keeps those call sites verbatim; the
    chip *owns* the display instead of the bare bar.

    ``setFormat`` is accepted but ignored: the chip renders its own
    percent label, and the legacy ``"%.2f%%"`` format strings would
    fight it (builder-check ruling 3, spec Part 4).
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self._maximum = 10000

        # pill chrome via QSS; palette() refs re-resolve on theme change
        self.setStyleSheet(
            "LoadChip { background-color: palette(button);"
            " border: 1px solid palette(mid); border-radius: 12px; }"
        )

        self._phaseLabel = QtWidgets.QLabel(self.tr("Loading"), self)
        phaseFont = self._phaseLabel.font()
        phaseFont.setPixelSize(12)
        phaseFont.setWeight(QtGui.QFont.DemiBold)
        self._phaseLabel.setFont(phaseFont)

        self._track = QtWidgets.QFrame(self)
        self._track.setFixedSize(_CHIP_TRACK_WIDTH, _CHIP_TRACK_HEIGHT)
        self._track.setObjectName("p7ChipTrack")

        self._fill = QtWidgets.QFrame(self._track)
        self._fill.setObjectName("p7ChipFill")
        self._fill.setGeometry(0, 0, 0, _CHIP_TRACK_HEIGHT)
        # fork(falbany) issue #71: the accent fill is a literal because the
        # brand accent must hold against palette(base) in BOTH themes
        # (theme.ACCENT #009DEB, approved mockup)
        self._fill.setStyleSheet(f"background-color: {ACCENT}; border-radius: 4px;")
        self._track.setStyleSheet(
            "#p7ChipTrack { background-color: palette(dark); border-radius: 4px; }"
        )

        self._percentLabel = QtWidgets.QLabel("0%", self)
        percentFont = self._percentLabel.font()
        percentFont.setPixelSize(11)
        self._percentLabel.setFont(percentFont)

        row = QtWidgets.QHBoxLayout(self)
        row.setContentsMargins(10, 3, 10, 3)
        row.setSpacing(8)
        row.addWidget(self._phaseLabel)
        row.addWidget(self._track)
        row.addWidget(self._percentLabel)

        self.hide()

    # -- the loaderProgress protocol -------------------------------------

    def setValue(self, value: int) -> None:
        """0–10000 like the old QProgressBar (percent = value / 100)."""
        clamped = max(0, min(int(value), self._maximum))
        percent = clamped / 100.0
        self._percentLabel.setText(f"{percent:.0f}%")
        trackWidth = self._track.width() or _CHIP_TRACK_WIDTH
        fillWidth = int(trackWidth * clamped / self._maximum)
        self._fill.setGeometry(0, 0, max(fillWidth, 0), _CHIP_TRACK_HEIGHT)

    def value(self) -> int:
        """Last set value (0–10000)."""
        return int(self._fill.width() * self._maximum / max(1, self._track.width()))

    def setFormat(self, _format: str) -> None:
        """Accepted for protocol compatibility; the chip owns its label."""

    def setMaximum(self, maximum: int) -> None:
        """Passthrough: the pipeline's 10000 scale."""
        self._maximum = int(maximum)

    def getMaximum(self) -> int:
        """Passthrough: the pipeline's 10000 scale."""
        return self._maximum

    # -- the new phase API -----------------------------------------------

    def set_phase(self, label: str) -> None:
        """Set what is being loaded/built ("Loading 3 files…",
        "Building charts… 7/12"). One explicit call per phase owner:
        loader.py at load start, charts_tabs._startChartBuild for the
        batch (spec Part 4 ownership ruling)."""
        self._phaseLabel.setText(label)

    def phase_label_text(self) -> str:
        """Test accessor: current phase copy."""
        return self._phaseLabel.text()

    def percent_label_text(self) -> str:
        """Test accessor: current percent copy."""
        return self._percentLabel.text()
