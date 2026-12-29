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

from PyQt5 import QtCore, QtGui, QtWidgets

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

# the selection pill's character budget before format_selection elides
_SELECTION_MAX_CHARS = 60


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


class MutedLabel(QtWidgets.QLabel):
    """A QLabel that renders its text in the palette's PlaceholderText tone.

    Why a subclass instead of ``color: palette(...)`` QSS: Qt 5.15's
    stylesheet engine has NO placeholder palette role (same gap as the
    tool-tip-base trap in theme.py's TOOLTIP_QSS_TEMPLATE comment — the
    rule silently resolves to palette(window)). Resolving the color in
    ``paintEvent`` from ``self.palette()`` keeps it palette-driven AND
    live-theme-safe: ``QApplication.setPalette`` propagates to widgets
    without their own palette snapshot, so every re-paint re-resolves.
    """

    def paintEvent(self, event) -> None:  # pylint: disable=missing-function-docstring,unused-argument
        painter = QtGui.QPainter(self)
        try:
            painter.setPen(self.palette().color(QtGui.QPalette.PlaceholderText))
            painter.drawText(
                self.rect(),
                int(self.alignment() | QtCore.Qt.TextFlag.TextSingleLine),  # pylint: disable=no-member
                self.text(),
            )
        finally:
            painter.end()


def format_selection(tests: list, is_wafer: bool):
    """The selection pill's copy from a selected-test list (spec Part 3).

    ``tests`` holds the (test_num, pmr, name) tuples getSelectedTests
    returns (wafer tuples are (index, fid, name) — the name is the
    identity there). Zero tests → ``None`` (the pill shows "No
    selection"); one → "Selected: <num> · <name>"; several → a count.
    Long names middle-elide so a 60-char test name cannot blow the
    status bar's height (review-focus risk 4); the composed string is
    capped at ~60 characters regardless of the name.
    """
    if not tests:
        return None
    first = tests[0]
    if not (isinstance(first, tuple) and len(first) == 3):
        # the Bin tab fakes selTests = [""] (its chart is test-less); a
        # bare string is not a selection — the pill shows "No selection"
        # rather than raising on the unpack (live-use fix 2026-12-29)
        return None
    if len(tests) == 1:
        num, _pmr, name = first
        if is_wafer:
            return f"Selected: {name}"
        composed = f"Selected: {num} · {name}"
        if len(composed) > _SELECTION_MAX_CHARS:
            # char-based middle elide: the function is font-free (the
            # widget's pixel-level elide remains as the display safety net)
            budget = _SELECTION_MAX_CHARS - len(f"Selected: {num} · ")
            half = max(budget - 1, 1) // 2
            name = f"{name[:half]}…{name[-half:]}"
            composed = f"Selected: {num} · {name}"
        return composed
    return f"Selected: {len(tests)} tests"


class StatusContextZone(QtWidgets.QWidget):
    """The permanent status-bar context, laid out [left][transient][right].

    Why this exists: native QStatusBar right-clusters permanent widgets
    and paints transient text only in the strip left of the first one,
    so a "permanent left zone" is impossible without a composite. This
    widget IS the composite — installed as permanent index 0 by
    ``install_status_feedback``, it spans the bar and hosts the three
    zones the approved mockup shows, with the transient message in the
    elastic middle gap instead of the native message rect.

    Every setter re-resolves its colors from the palette; the dot uses
    fixed semantic tones (DOT_IDLE/LOADING/READY) that must read the
    same in both themes.
    """

    # the selection pill elides past this many characters
    SELECTION_ELIDE_LIMIT = 40

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setSizePolicy(
            QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Preferred
        )
        self._state = "idle"
        self._renderSeconds = None

        # -- left zone: dot + counts ------------------------------------
        # the dot is a "●" QLabel with a drop-shadow halo (Qt 5.15 QSS has
        # no text-shadow — the effect is the supported route to the
        # mockup's soft glow)
        self._dot = QtWidgets.QLabel(self)
        self._dot.setFixedSize(16, 16)
        self._dotGlow = QtWidgets.QGraphicsDropShadowEffect(self)
        self._dotGlow.setBlurRadius(6)
        self._dotGlow.setOffset(0, 0)
        self._dot.setGraphicsEffect(self._dotGlow)

        self._countsLabel = QtWidgets.QLabel(self)
        countsFont = self._countsLabel.font()
        countsFont.setPixelSize(12)
        self._countsLabel.setFont(countsFont)

        left = QtWidgets.QHBoxLayout()
        left.setContentsMargins(0, 0, 0, 0)
        left.setSpacing(8)
        left.addWidget(self._dot)
        left.addWidget(self._countsLabel)

        # -- middle zone: transient label --------------------------------
        self._transientLabel = MutedLabel(self)
        transientFont = self._transientLabel.font()
        transientFont.setPixelSize(12)
        transientFont.setItalic(True)
        self._transientLabel.setFont(transientFont)

        # one-shot timer replicating showMessage's timeout semantics
        self._transientTimer = QtCore.QTimer(self)
        self._transientTimer.setSingleShot(True)
        self._transientTimer.timeout.connect(self._onTransientTimeout)

        # -- right zone: selection pill + render time --------------------
        self._selectionLabel = QtWidgets.QLabel(self)
        self._selectionLabel.setStyleSheet(
            "StatusContextZone QLabel { background-color: palette(button);"
            " border: 1px solid palette(mid); border-radius: 10px;"
            " padding: 1px 10px; }"
        )
        selectionFont = self._selectionLabel.font()
        selectionFont.setPixelSize(11)
        self._selectionLabel.setFont(selectionFont)

        self._renderLabel = QtWidgets.QLabel(self)
        renderFont = self._renderLabel.font()
        renderFont.setPixelSize(11)
        self._renderLabel.setFont(renderFont)

        right = QtWidgets.QHBoxLayout()
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(10)
        right.addWidget(self._selectionLabel)
        right.addWidget(self._renderLabel)

        row = QtWidgets.QHBoxLayout(self)
        row.setContentsMargins(6, 1, 6, 1)
        row.setSpacing(10)
        row.addLayout(left)
        row.addStretch(1)
        row.addWidget(self._transientLabel)
        row.addStretch(1)
        row.addLayout(right)

        self._applyInitialState()

    # -- left zone -------------------------------------------------------

    def set_load_state(self, state: str) -> None:
        """"idle" | "loading" | "ready" — the dot color and halo, plus the
        no-database counts copy when going idle."""
        self._state = state
        color = {"idle": DOT_IDLE, "loading": DOT_LOADING, "ready": DOT_READY}.get(
            state, DOT_IDLE
        )
        self._dot.setText("●")
        self._dot.setStyleSheet(f"color: {color}; font-size: 13px;")
        self._dotGlow.setColor(QtGui.QColor(color))
        # the halo only reads as "something is happening" on the active
        # states; idle stays a plain gray dot (approved mockup)
        self._dotGlow.setEnabled(state != "idle")
        if state == "idle":
            self._countsLabel.setText(self.tr("No files loaded"))

    def load_state(self) -> str:
        """Test accessor: current state string."""
        return self._state

    def set_counts(self, files, tests, sites) -> None:
        """"N files loaded · M tests · K sites"; any None → the idle copy.

        Callers pass all three together or none at all (the loaders hand
        over complete populations); honoring ANY None keeps that
        contract forgiving instead of raising on a partial update.
        Numbers carry thousands separators (1,234) — the mockup's copy
        and the File Info header's convention.
        """
        if files is None or tests is None or sites is None:
            self._countsLabel.setText(self.tr("No files loaded"))
            return
        text = self.tr("{0} files loaded · {1} tests · {2} sites").format(
            f"{files:,}", f"{tests:,}", f"{sites:,}"
        )
        self._countsLabel.setText(text)

    def counts_text(self) -> str:
        """Test accessor: current counts copy."""
        return self._countsLabel.text()

    # -- middle zone -----------------------------------------------------

    def show_transient(self, text: str, timeout_ms: int = 0) -> None:
        """Route a transient message into the middle label.

        Timeout semantics replicate the native ``showMessage``: 0 is
        sticky; otherwise the message clears after ``timeout_ms``. A new
        message stops any pending timer first — a sticky message after a
        timed one must survive past the old deadline (the native
        behavior the routing must preserve, review-focus risk 2).
        """
        self._transientTimer.stop()
        self._transientLabel.setText(text)
        if timeout_ms and timeout_ms > 0:
            self._transientTimer.start(int(timeout_ms))

    def clear_transient(self) -> None:
        """Drop the message immediately (and any pending timeout)."""
        self._transientTimer.stop()
        self._transientLabel.setText("")

    def _onTransientTimeout(self) -> None:
        self._transientLabel.setText("")

    def transient_text(self) -> str:
        """Test accessor: current transient copy."""
        return self._transientLabel.text()

    # -- right zone ------------------------------------------------------

    def set_selection(self, text) -> None:
        """Pill text; ``None`` → "No selection". Long text elides."""
        if text is None:
            text = self.tr("No selection")
        metrics = QtGui.QFontMetrics(self._selectionLabel.font())
        if len(text) > self.SELECTION_ELIDE_LIMIT:
            text = metrics.elidedText(
                text,
                QtCore.Qt.TextElideMode.ElideMiddle,  # pylint: disable=no-member
                280,
            )
        self._selectionLabel.setText(text)

    def selection_text(self) -> str:
        """Test accessor: current pill copy."""
        return self._selectionLabel.text()

    def set_render(self, seconds) -> None:
        """"Render 0.4 s" (one decimal); ``None`` hides the label.

        The caller (charts_tabs) measures the whole batch; a
        Stop-cancelled batch simply never calls this (review-focus
        risk 3 — the previous render stays visible).
        """
        self._renderSeconds = seconds
        if seconds is None:
            self._renderLabel.setText("")
            self._renderLabel.hide()
        else:
            self._renderLabel.setText(self.tr("Render {0:.1f} s").format(seconds))
            self._renderLabel.show()

    def render_text(self):
        """Test accessor: current render copy, or None when hidden."""
        if self._renderSeconds is None:
            return None
        return self._renderLabel.text()

    # -- internals ---------------------------------------------------------

    def _applyInitialState(self) -> None:
        self.set_load_state("idle")
        self.set_counts(None, None, None)
        self.set_selection(None)
        self.set_render(None)
        self._transientLabel.setText("")


class P7StatusBar(QtWidgets.QStatusBar):
    """QStatusBar routing messages into the zone and pinning it to the left.

    Why a subclass: two native-layout facts force it.

    1. With the zone composite occupying permanent index 0 (starting at
       x=0), the native message rect is empty — anything the native path
       paints would be invisible. Rather than lose the ``showMessage`` API
       every existing caller uses (``updateStatus``, ``updateLoadStatus``,
       ``pollIndexStatus``, ...), the two message methods forward into the
       zone's transient label, replicating the native timeout semantics
       (0 = sticky).

    2. ``QStatusBarLayout`` right-clusters permanent widgets at their
       sizeHint and ignores size policies — an Expanding composite still
       sits mid-bar with bare background to its left (live-use finding
       2026-12-29). Fighting it with widths only moves the problem (a
       fixed-width zone is still right-packed). So after every layout
       pass we re-assert the composite's geometry directly: pinned
       ``LEFT_INSET`` px from the window's left edge, spanning everything
       left of the visible chip/stop cluster. The native packing of the
       OTHERS is left untouched — only the zone's rect is overridden.
    """

    # the zone's left inset and the gap before the right cluster (px)
    LEFT_INSET = 2
    RIGHT_GAP = 6
    MIN_ZONE_WIDTH = 120

    def __init__(self, parent=None):
        super().__init__(parent)
        self._zone = None
        self._permanentWidgets = []  # insertion-order record for the test hook

    def setContextZone(self, zone: "StatusContextZone") -> None:
        """Attach the composite this bar routes messages into."""
        self._zone = zone

    def event(self, e) -> bool:
        """Re-assert the zone's rect after each native layout pass.

        The geometry override must run AFTER QWidget::event activates the
        layout (fresh chip/stop geometry), hence the post-super hook.
        """
        result = super().event(e)
        if e.type() == QtCore.QEvent.Type.LayoutRequest:  # pylint: disable=no-member
            self.reflowZone()
        return result

    def resizeEvent(self, event) -> None:  # noqa: N802 — Qt signature
        """Re-flow on bar resize (widths change, the pin must follow)."""
        super().resizeEvent(event)
        self.reflowZone()

    def reflowZone(self) -> None:
        """Pin the composite from the window's left edge to the right cluster.

        The leftmost VISIBLE other permanent widget (the chip while
        loading, otherwise the stop button) bounds the zone's right edge,
        so the cluster's space stays stable and the chip never clips when
        it appears mid-load.
        """
        if self._zone is None:
            return
        visible = [
            w.geometry().x()
            for w in self._permanentWidgets[1:]
            if w.isVisibleTo(self)
        ]
        if visible:
            width = min(visible) - self.RIGHT_GAP - self.LEFT_INSET
        else:
            width = self.width() - self.LEFT_INSET * 2
        self._zone.setGeometry(
            self.LEFT_INSET,
            self._zone.geometry().y(),
            max(width, self.MIN_ZONE_WIDTH),
            max(self.height() - 4, 10),
        )

    def showMessage(self, text: str, timeout: int = 0) -> None:  # noqa: N802 — Qt signature
        """Native signature, zone-routed: text lands in the middle label."""""
        if self._zone is not None:
            self._zone.show_transient(text, timeout)

    def clearMessage(self) -> None:  # noqa: N802 — Qt signature
        """Native signature, zone-routed."""
        if self._zone is not None:
            self._zone.clear_transient()

    def permanentWidgetsOrderHint(self) -> list:
        """The permanent widgets in insertion order — a test hook asserting
        the [zone][chip][stop] cluster the mockup shows."""
        return list(self._permanentWidgets)

    def trackPermanentWidget(self, widget) -> None:
        """Record a permanent widget in insertion order (installer book-
        keeping; the native bar only keeps them in its layout)."""
        self._permanentWidgets.append(widget)


def install_status_feedback(window) -> "StatusContextZone":
    """Swap the generated form's status bar for the P7 feedback bar.

    One call from ``MyWindow.__init__`` (runtime composition — the
    generated form stays untouched). Order of operations matters:

    1. **Rescue ``stopLoadButton`` first** (review-focus risk 1):
       ``setStatusBar`` deletes the old bar's children — the button must
       be re-parented away or the later ``stopLoadButton`` wiring
       (STDF-Viewer's onTerminateLoad) crashes on a dead widget.
    2. ``setStatusBar(P7StatusBar)`` — Qt deletes the old form bar and
       its now-childless ``loaderProgress`` with it.
    3. Rebind ``window.ui.loaderProgress`` to a LoadChip facade so the
       six existing call sites keep working verbatim (spec Part 4 seam).
    """
    # 1. rescue the stop button before the old bar dies
    stopButton = window.ui.stopLoadButton
    stopButton.setParent(None)

    # 2. the new bar replaces (and deletes) the form's status bar
    newBar = P7StatusBar(window)
    window.setStatusBar(newBar)

    # 3. the composite occupies permanent index 0 (spans the bar)
    zone = StatusContextZone(newBar)
    newBar.setContextZone(zone)
    newBar.addPermanentWidget(zone)
    newBar.trackPermanentWidget(zone)

    # 4. the chip facade re-binds the loaderProgress name
    chip = LoadChip(newBar)
    window.ui.loaderProgress = chip
    newBar.addPermanentWidget(chip)
    newBar.trackPermanentWidget(chip)

    # 5. the rescued stop button returns to the bar
    newBar.addPermanentWidget(stopButton)
    newBar.trackPermanentWidget(stopButton)

    # 6. pin the composite to the window's left edge (see P7StatusBar, fact
    # 2): the native layout right-packs it at its sizeHint, so an explicit
    # reflow runs here — then every LayoutRequest/resize re-asserts it
    newBar.reflowZone()

    window.statusZone = zone
    return zone
