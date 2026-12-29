"""ChartEmptyState — the themed empty chart panel (issue #71, P7 item 1).

Before this widget the chart area rendered a blank palette-less field
with no test selected, and stayed silently blank when a file/site
selection yielded no data — no guidance, maximum glare in dark mode.
One widget now covers both moments (and the Wafer/Bin variants) from a
single layout-level hook in ``ChartsTabsMixin`` (deps/panel/
charts_tabs.py): when a chart build batch finishes with zero charts
added, the hook inserts one of these into the tab layout with the
message that fits the selection.

Design intent (spec: docs/superpowers/specs/
2026-12-29-p7-states-feedback-design.md, Part 1):

- **Palette-driven only.** Every color resolves from ``self.palette()``
  at paint time — no literal theme branches — so a live theme switch
  restyles the widget through the app-wide re-polish
  (``theme._refresh_stylesheet_widgets``), the same mechanism the #70
  chips rely on.
- **No image assets.** The ghost trend glyph is a QPainterPath drawn in
  ``paintEvent``: a 5-point zigzag with round caps in a placeholder-gray,
  plus two accent dots on the high points — the approved mockup's shape.
- **Layout-level, not chart-level.** ``genPlot`` already returns ``None``
  for fully-empty data, so "no test selected" and "selection yields
  nothing" are indistinguishable at the layout level; the message choice
  lives in the hook, not here. This widget never decides copy.
"""

from PyQt5 import QtCore, QtGui, QtWidgets

from deps.theme import ACCENT
from deps.ui.status_zone import MutedLabel

# Ghost-glyph geometry, in widget-local pixels, designed around a ~64x36
# polyline centered above the labels (approved mockup proportions).
_GLYPH_POINTS = ((4, 36), (20, 22), (34, 28), (50, 12), (72, 18))
_GLYPH_DOT_INDEXES = (1, 3)  # the two "high points" carrying accent dots
_GLYPH_WIDTH = 76
_GLYPH_HEIGHT = 44


class ChartEmptyState(QtWidgets.QWidget):
    """A centered ghost glyph + title + hint for an empty chart tab.

    The title/hint copy is owned by the caller (the charts_tabs hook);
    this widget only renders it. The hint may be rich text (the hook
    embeds a kbd-chip ``<span>`` for the Filters-panel shortcut).
    """

    def __init__(self, title: str, hint: str = "", parent=None):
        super().__init__(parent)
        self._title = title
        self._hint = hint

        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addStretch(1)
        # the glyph is painted in paintEvent above these labels; the
        # spacer reserves its vertical budget inside the centered block
        layout.addSpacing(_GLYPH_HEIGHT + 10)
        self._titleLabel = QtWidgets.QLabel(self)
        # MutedLabel paints in the palette's PlaceholderText tone — Qt 5.15
        # QSS has no placeholder role (see status_zone.MutedLabel)
        self._hintLabel = MutedLabel(self)
        # Qt5 enum names; astroid cannot introspect them (repo gotcha)
        layout.addWidget(
            self._titleLabel,
            0,
            QtCore.Qt.AlignmentFlag.AlignCenter,  # pylint: disable=no-member
        )
        layout.addWidget(
            self._hintLabel,
            0,
            QtCore.Qt.AlignmentFlag.AlignCenter,  # pylint: disable=no-member
        )
        layout.addStretch(1)

        self._applyCopy()

    # -- public API ------------------------------------------------------

    def title(self) -> str:
        """The current title copy."""
        return self._title

    def hint(self) -> str:
        """The current hint copy (raw, possibly rich text)."""
        return self._hint

    def setTitle(self, title: str) -> None:
        """Swap the title copy in place."""
        self._title = title
        self._applyCopy()

    def setHint(self, hint: str) -> None:
        """Swap the hint copy in place (may embed a kbd-chip ``<span>``)."""
        self._hint = hint
        self._applyCopy()

    # -- rendering -------------------------------------------------------

    def _applyCopy(self) -> None:
        """(Re)resolve fonts and colors from the palette at copy time.

        The QLabel colors ride a stylesheet-free palette role assignment
        (``QLabel`` inherits palette(Text)); the per-widget font sizes
        are set here rather than via app QSS so the widget carries its
        look with it wherever the hook inserts it.
        """
        self._titleLabel.setText(self._title)
        titleFont = self._titleLabel.font()
        titleFont.setPixelSize(15)
        titleFont.setWeight(QtGui.QFont.DemiBold)
        self._titleLabel.setFont(titleFont)

        self._hintLabel.setText(self._hint)
        # fork(falbany) issue #71: the hint is rich text so the hook can
        # embed the shortcut as a kbd-chip <span>; Qt only honors the
        # HTML form when the format is declared RichText explicitly.
        # (Qt5 enum names; astroid cannot introspect them — E1101 disabled.)
        self._hintLabel.setTextFormat(
            QtCore.Qt.TextFormat.RichText  # pylint: disable=no-member
        )
        hintFont = self._hintLabel.font()
        hintFont.setPixelSize(13)
        self._hintLabel.setFont(hintFont)

    def paintEvent(self, event) -> None:  # pylint: disable=missing-function-docstring,unused-argument
        """Draw the ghost trend polyline centered above the labels.

        Colors resolve at paint time: the stroke from the disabled-text
        tone (the muted "ghost" the mockup shows), the two dots from the
        brand accent at reduced opacity.
        """
        painter = QtGui.QPainter(self)
        try:
            pal = self.palette()
            stroke = pal.color(QtGui.QPalette.Disabled, QtGui.QPalette.Text)
            accent = QtGui.QColor(ACCENT)

            # center the glyph block horizontally in the widget
            xOffset = (self.width() - _GLYPH_WIDTH) / 2.0
            # sit it just above the title label: the layout stretches
            # push the labels to the vertical center
            yOffset = self.height() / 2.0 - 84

            path = QtGui.QPainterPath()
            first = _GLYPH_POINTS[0]
            path.moveTo(xOffset + first[0], yOffset + first[1])
            for px, py in _GLYPH_POINTS[1:]:
                path.lineTo(xOffset + px, yOffset + py)

            pen = QtGui.QPen(stroke, 2.5)
            # Qt5 enum names; astroid cannot introspect them (repo gotcha)
            pen.setCapStyle(QtCore.Qt.PenCapStyle.RoundCap)  # pylint: disable=no-member
            pen.setJoinStyle(QtCore.Qt.PenJoinStyle.RoundJoin)  # pylint: disable=no-member
            painter.setPen(pen)
            painter.drawPath(path)

            # fork(falbany) issue #71: the accent dots stay translucent
            # (mockup opacity .7/.6) so they read as "ghost" markers
            # rather than interactive affordances
            painter.setPen(
                QtCore.Qt.PenStyle.NoPen  # pylint: disable=no-member
            )
            accent.setAlpha(170)
            brush = QtGui.QBrush(accent)
            painter.setBrush(brush)
            for idx in _GLYPH_DOT_INDEXES:
                px, py = _GLYPH_POINTS[idx]
                painter.drawEllipse(
                    QtCore.QRectF(xOffset + px - 2.5, yOffset + py - 2.5, 5, 5)
                )
        finally:
            painter.end()
