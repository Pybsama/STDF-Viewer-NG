"""Collapsible section widget for the Filters sidebar (issue #69).

fork(falbany): issue #69 — the Filters column stacks four different chrome
idioms (dock title bar, two group boxes, an inner tab widget, a runtime
temperature group box). The P4 refresh collapses all of them into this one
``CollapsibleSection`` idiom: a fixed 28 px header — painted chevron, 12 px
semibold title, right-aligned count badge — that hides/shows a single content
widget. The whole header is the click target, it takes Strong keyboard focus
(Space/Enter toggle) and its ``AccessibleName`` reads ``"{title},
{badge-or-count}, {expanded|collapsed}"`` for screen readers. There is no
collapse animation. Every color comes from the application palette so both
themes work with no hardcoded values — the badge pill stylesheet uses
``palette(...)`` roles only (see ``deps/theme.py``).

``SelectionSplitter`` hosts the sections: double-clicking any handle
announces ``sizesReset`` so the owner can re-apply the saved geometry, and
``rebalanceAfterCollapse`` re-fits the sizes after a collapse so the freed
space flows to the expanded sections instead of piling up under a header.

Spec: docs/superpowers/specs/2026-12-21-filters-panel-sections-design.md
"""

from __future__ import annotations

from collections.abc import Callable

from PyQt5 import QtCore, QtGui, QtWidgets

HEADER_HEIGHT_PX = 28
CHEVRON_GUTTER_PX = 24
CHEVRON_FONT_PX = 16
TITLE_FONT_PX = 12
BADGE_FONT_PX = 11
HOVER_RADIUS_PX = 6

CHEVRON_EXPANDED = "\u2304"  # ⌄
CHEVRON_COLLAPSED = "\u203a"  # ›
BADGE_OBJECT_NAME = "badge"

# palette(...) roles only: re-resolves on a live theme switch (deps/theme.py
# re-sets every widget stylesheet when the palette changes).
BADGE_QSS = (
    "QLabel { color: palette(text); background: palette(midlight);"
    " border-radius: 8px; padding: 1px 7px; }"
)


class _SectionHeader(QtWidgets.QWidget):
    """The clickable 28 px header row of a ``CollapsibleSection``.

    A custom widget (not a button) so the whole row toggles: mouse press and
    Space/Enter both request a toggle through ``on_toggle``. The chevron and
    the focus ring are painted (QStyle primitive); the title and the badge are
    transparent-to-mouse QLabels so clicks land on the header itself.
    """

    def __init__(
        self,
        title: str,
        on_toggle: Callable[[], None],
        parent: QtWidgets.QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._title = title
        self._badge_text: str | None = None
        self._expanded = True
        self._on_toggle = on_toggle

        self.setFocusPolicy(QtCore.Qt.StrongFocus)
        self.setFixedHeight(HEADER_HEIGHT_PX)

        self._chevron_font = QtGui.QFont(self.font())
        self._chevron_font.setPixelSize(CHEVRON_FONT_PX)
        self._chevron_font.setWeight(QtGui.QFont.DemiBold)

        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(CHEVRON_GUTTER_PX, 0, 10, 0)
        layout.setSpacing(6)

        self._title_label = QtWidgets.QLabel(title, self)
        title_font = self._title_label.font()
        title_font.setPixelSize(TITLE_FONT_PX)
        title_font.setWeight(QtGui.QFont.DemiBold)
        self._title_label.setFont(title_font)
        layout.addWidget(self._title_label)
        layout.addStretch(1)

        self._badge_label = QtWidgets.QLabel(self)
        self._badge_label.setObjectName(BADGE_OBJECT_NAME)
        badge_font = self._badge_label.font()
        badge_font.setPixelSize(BADGE_FONT_PX)
        self._badge_label.setFont(badge_font)
        self._badge_label.setStyleSheet(BADGE_QSS)
        self._badge_label.hide()
        layout.addWidget(self._badge_label, 0, QtCore.Qt.AlignVCenter)

        # clicks anywhere on the header toggle — never let the labels eat them
        self._title_label.setAttribute(QtCore.Qt.WA_TransparentForMouseEvents, True)
        self._badge_label.setAttribute(QtCore.Qt.WA_TransparentForMouseEvents, True)

        self._refreshAccessibleName()

    def setTitle(self, title: str) -> None:
        """Set the header title text (12 px semibold)."""
        self._title = title
        self._title_label.setText(title)
        self._refreshAccessibleName()

    def title(self) -> str:
        """The current header title text."""
        return self._title

    def setBadgeText(self, text: str | None) -> None:
        """Show ``text`` in the right-aligned badge pill; ``None`` hides it."""
        self._badge_text = text
        self._badge_label.setText(text or "")
        self._badge_label.setVisible(bool(text))
        self._refreshAccessibleName()

    def setExpanded(self, expanded: bool) -> None:
        """Switch the painted chevron and the accessible name state word."""
        self._expanded = expanded
        self.update()
        self._refreshAccessibleName()

    def mousePressEvent(self, event) -> None:
        """Toggle on left click anywhere on the header row."""
        if event.button() == QtCore.Qt.LeftButton:
            self._on_toggle()
            event.accept()
        else:
            super().mousePressEvent(event)

    def keyPressEvent(self, event) -> None:
        """Toggle on Space/Enter (the issue-#69 keyboard operability rule)."""
        if event.key() in (QtCore.Qt.Key_Space, QtCore.Qt.Key_Return, QtCore.Qt.Key_Enter):
            self._on_toggle()
            event.accept()
        else:
            super().keyPressEvent(event)

    def enterEvent(self, event) -> None:
        """Repaint with the hover tint."""
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        """Repaint without the hover tint."""
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:
        """Paint the chevron, the hover tint and the style's focus ring."""
        super().paintEvent(event)
        painter = QtGui.QPainter(self)
        if self.underMouse():
            hover = QtGui.QPainterPath()
            hover.addRoundedRect(
                QtCore.QRectF(self.rect()), HOVER_RADIUS_PX, HOVER_RADIUS_PX
            )
            painter.fillPath(hover, self.palette().midlight())
        chevron_rect = QtCore.QRectF(
            2.0, 0.0, float(CHEVRON_GUTTER_PX - 4), float(self.height())
        )
        painter.setFont(self._chevron_font)
        painter.setPen(self.palette().windowText().color())
        chevron = CHEVRON_EXPANDED if self._expanded else CHEVRON_COLLAPSED
        painter.drawText(
            chevron_rect, QtCore.Qt.AlignVCenter | QtCore.Qt.AlignHCenter, chevron
        )
        if self.hasFocus():
            # the style's own focus ring — #71 owns the app-wide ring styling
            option = QtWidgets.QStyleOption()
            option.initFrom(self)
            # force the state bit Fusion needs to paint the ring, whatever the
            # focus source; the member is real (verified at runtime) — astroid
            # just cannot introspect PyQt5 enums
            option.state |= QtWidgets.QStyle.StateFlag.State_KeyboardFocusChange  # pylint: disable=no-member
            self.style().drawPrimitive(
                QtWidgets.QStyle.PE_FrameFocusRect, option, painter, self
            )

    def _refreshAccessibleName(self) -> None:
        """``"{title}, {badge-or-count}, {expanded|collapsed}"`` per issue #69."""
        parts = [self._title]
        if self._badge_text:
            parts.append(self._badge_text)
        parts.append("expanded" if self._expanded else "collapsed")
        self.setAccessibleName(", ".join(parts))


class CollapsibleSection(QtWidgets.QWidget):
    """One collapsible group of the Filters sidebar (issue #69).

    ``setContent`` installs (or replaces) the single content widget;
    ``setCollapsed``/``isCollapsed`` hide and show it without animation, and
    every state change is announced through ``collapsedChanged`` so geometry
    persistence and the splitter rebalance can react.
    """

    collapsedChanged = QtCore.pyqtSignal(bool)

    def __init__(
        self, title: str, object_name: str, parent: QtWidgets.QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self.setObjectName(object_name)
        self._count: int | None = None
        self._badge: str | None = None
        self._collapsed = False
        self._content: QtWidgets.QWidget | None = None

        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self._header = _SectionHeader(title, self._toggle, self)
        self._header.setObjectName(f"{object_name}_header")
        layout.addWidget(self._header)

    def headerWidget(self) -> QtWidgets.QWidget:
        """The clickable header row (the click/keyboard toggle target)."""
        return self._header

    def setTitle(self, title: str) -> None:
        """Set the section title shown in the header (12 px semibold)."""
        self._header.setTitle(title)

    def title(self) -> str:
        """The current section title."""
        return self._header.title()

    def setCount(self, count: int | None) -> None:
        """Show ``count`` formatted as ``f"{count:,}"``; ``None`` hides it."""
        self._count = count
        self._updateBadge()

    def setBadge(self, text: str | None) -> None:
        """Show short badge ``text`` (e.g. ``"3 excl"``); ``None`` falls back
        to the count."""
        self._badge = text
        self._updateBadge()

    def setContent(self, content: QtWidgets.QWidget) -> None:
        """Install ``content``; a second call replaces the current widget.

        The previous content is detached (parent ``None``) and the caller
        keeps ownership of it.
        """
        if self._content is not None:
            self.layout().removeWidget(self._content)
            self._content.hide()
            self._content.setParent(None)
        self._content = content
        self.layout().addWidget(content)
        content.setVisible(not self._collapsed)

    def content(self) -> QtWidgets.QWidget | None:
        """The installed content widget, or ``None`` before ``setContent``."""
        return self._content

    def setCollapsed(self, collapsed: bool) -> None:
        """Hide/show the content and emit ``collapsedChanged`` on change."""
        if collapsed == self._collapsed:
            return
        self._collapsed = collapsed
        if self._content is not None:
            self._content.setVisible(not collapsed)
        self._header.setExpanded(not collapsed)
        self.collapsedChanged.emit(collapsed)

    def isCollapsed(self) -> bool:
        """``True`` while the content is hidden."""
        return self._collapsed

    def _toggle(self) -> None:
        self.setCollapsed(not self._collapsed)

    def _updateBadge(self) -> None:
        """An explicit badge replaces the count; no badge and no count hides
        the pill."""
        if self._badge is not None:
            text: str | None = self._badge
        elif self._count is not None:
            text = f"{self._count:,}"
        else:
            text = None
        self._header.setBadgeText(text)


class SelectionSplitterHandle(QtWidgets.QSplitterHandle):
    """Splitter handle whose double-click asks for a size reset (issue #69).

    The splitter itself never knows the "default" geometry: the double-click
    only announces ``SelectionSplitter.sizesReset`` so the owner that saved
    the default sizes can re-apply them.
    """

    def mouseDoubleClickEvent(self, event: QtGui.QMouseEvent) -> None:
        """Announce ``sizesReset`` on the owning splitter; consume the click."""
        self.splitter().sizesReset.emit()
        event.accept()


class SelectionSplitter(QtWidgets.QSplitter):
    """``QSplitter`` hosting the Filters sidebar's ``CollapsibleSection``s.

    Two behaviours beyond the stock splitter (issue #69): double-clicking any
    handle emits ``sizesReset`` (the owner re-applies the saved geometry), and
    ``rebalanceAfterCollapse`` re-fits the sizes after a section toggled, so
    the space a collapsed section frees up flows to the expanded ones instead
    of sitting as blank pixels under a header.
    """

    sizesReset = QtCore.pyqtSignal()

    def createHandle(self) -> SelectionSplitterHandle:
        """Return a ``SelectionSplitterHandle`` for each child boundary."""
        return SelectionSplitterHandle(self.orientation(), self)

    def rebalanceAfterCollapse(self, section: QtWidgets.QWidget) -> None:
        """Re-fit the sizes after ``section``'s collapsed state changed.

        The caller has already toggled the section (this method never touches
        collapse state); the section is pinned at its current
        ``sizeHint().height()`` — the bare 28 px header when collapsed, header
        plus content hint when expanded — and the freed (or needed) space is
        shared out across the other children proportionally to their current
        sizes. Collapsed ``CollapsibleSection`` siblings never absorb freed
        space; it flows to the expanded sections. When no sibling can take it
        (every child collapsed) the distribution falls back to those current
        sizes so the splitter still sums to the available space. Siblings
        never shrink below their own minimum size hint.
        """
        index = self.indexOf(section)
        if index < 0:
            return
        sizes = self.sizes()
        others = [i for i in range(self.count()) if i != index]
        if not others:
            return
        target = max(section.sizeHint().height(), section.minimumSizeHint().height())
        if target <= 0:
            return
        freed = sizes[index] - target

        weights = {}
        for i in others:
            peer = self.widget(i)
            if isinstance(peer, CollapsibleSection) and peer.isCollapsed():
                weights[i] = 0  # no blank pixels under a collapsed header
            else:
                weights[i] = sizes[i]
        if not any(weights.values()):
            weights = {i: max(sizes[i], 1) for i in others}
        weight_sum = sum(weights.values())

        new_sizes = list(sizes)
        new_sizes[index] = target
        allocated = 0
        running = 0
        for i in others:
            running += weights[i]
            share = freed * running // weight_sum - allocated
            allocated += share
            peer_floor = max(self.widget(i).minimumSizeHint().height(), 1)
            new_sizes[i] = max(sizes[i] + share, peer_floor)
        self.setSizes(new_sizes)
