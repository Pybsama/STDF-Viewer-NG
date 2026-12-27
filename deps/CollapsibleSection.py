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

Task 10 (user design ruling 2026-12-22): each section's content sits on a
card — a wrapper widget with ``palette(base)`` fill, a subtle 1 px
``palette(mid)`` border, rounded corners and an inner padding, all through
palette-role QSS so a live theme switch re-resolves them. The header stays
transparent. The content itself is the widget the caller installed
(``content()`` keeps returning it); the card is an implementation detail
around it.

``SelectionSplitter`` hosts the sections: double-clicking any handle
announces ``sizesReset`` so the owner can re-apply the saved geometry, and
``rebalanceAfterCollapse`` re-fits the sizes after a collapse so the freed
space flows to the expanded sections instead of piling up under a header.
Since Task 10 the production splitter also carries a trailing stretch child
(``make_stretch_child``): the sink that absorbs whatever no section may take
— when EVERY section is collapsed the freed space ends up below the last
section's header instead of as dead bands between them.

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

# Task 10 (user design ruling 2026-12-22): the card surface wrapping every
# section's content, and the splitter's trailing leftover-space sink.
CARD_OBJECT_NAME = "section_card"
CARD_BORDER_RADIUS_PX = 8
CARD_PADDING_PX = 8
STRETCH_OBJECT_NAME = "splitter_stretch"

# palette(...) roles only: re-resolves on a live theme switch (deps/theme.py
# re-sets every widget stylesheet when the palette changes).
BADGE_QSS = (
    "QLabel { color: palette(text); background: palette(midlight);"
    " border-radius: 8px; padding: 1px 7px; }"
)

# The card rule targets the wrapper by objectName (an ID selector never
# cascades into the content's children). The inner padding is NOT part of
# the QSS: QSS box padding does not propagate into plain-QWidget layouts,
# so the card layout carries it as real contents margins (``CARD_PADDING_PX``).
CARD_QSS = (
    f"QWidget#{CARD_OBJECT_NAME} {{ background: palette(base);"
    f" border: 1px solid palette(mid);"
    f" border-radius: {CARD_BORDER_RADIUS_PX}px; }}"
)


def make_stretch_child(parent: QtWidgets.QWidget | None = None) -> QtWidgets.QWidget:
    """Build the Selection splitter's trailing leftover-space sink.

    Task 10 (user ruling 2026-12-22): a plain, minimum-0 widget with an
    Expanding vertical policy, added as the LAST ``Selection_splitter``
    child. The rebalance and default-size math treat it as weight 0 (it
    never competes with the sections) and route whatever no section may
    take — an all-collapsed sidebar's freed space, resize leftovers — into
    it, so the dead bands end up below the last section instead of between
    the headers.
    """
    stretch = QtWidgets.QWidget(parent)
    stretch.setObjectName(STRETCH_OBJECT_NAME)
    # old-style enum members (house style — PyQt5 scope enums, astroid-clean)
    policy = QtWidgets.QSizePolicy(
        QtWidgets.QSizePolicy.Preferred, QtWidgets.QSizePolicy.Expanding
    )
    stretch.setSizePolicy(policy)
    stretch.setMinimumSize(0, 0)
    return stretch


def stretch_child_index(splitter: QtWidgets.QSplitter) -> int:
    """The splitter's stretch sink position, or ``-1`` when absent.

    The sink is identified by ``STRETCH_OBJECT_NAME`` and is always the
    last child in the production shape; the index helpers stay honest for
    the unit-test splitters that carry sections only.
    """
    last = splitter.count() - 1
    if last >= 0:
        widget = splitter.widget(last)
        if widget is not None and widget.objectName() == STRETCH_OBJECT_NAME:
            return last
    return -1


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
        parts.append(self.tr("expanded") if self._expanded else self.tr("collapsed"))
        self.setAccessibleName(", ".join(parts))


class CollapsibleSection(QtWidgets.QWidget):
    """One collapsible group of the Filters sidebar (issue #69).

    ``setContent`` installs (or replaces) the single content widget —
    wrapped in the section's card surface since Task 10 (palette-role QSS
    around a padded wrapper; ``content()`` keeps returning the widget the
    caller installed). ``setCollapsed``/``isCollapsed`` hide and show the
    card without animation, and every state change is announced through
    ``collapsedChanged`` so geometry persistence and the splitter rebalance
    can react.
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

        # Task 10 (user ruling 2026-12-22): the card surface. The wrapper
        # carries the palette-role QSS; the padding is a real layout margin
        # (QSS box padding does not reach plain-QWidget layouts). Empty and
        # collapsed sections show no card at all.
        self._card = QtWidgets.QWidget(self)
        self._card.setObjectName(CARD_OBJECT_NAME)
        self._card.setStyleSheet(CARD_QSS)
        self._card.setAttribute(QtCore.Qt.WA_StyledBackground, True)
        card_layout = QtWidgets.QVBoxLayout(self._card)
        card_layout.setContentsMargins(
            CARD_PADDING_PX, CARD_PADDING_PX, CARD_PADDING_PX, CARD_PADDING_PX
        )
        card_layout.setSpacing(0)
        layout.addWidget(self._card)
        self._card.hide()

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
        """Install ``content`` on the card; a second call replaces it.

        The previous content is detached (parent ``None``) and the caller
        keeps ownership of it. ``content()`` keeps returning the widget the
        caller installed — the card is this section's own wrapper around it.
        """
        if self._content is not None:
            self._card.layout().removeWidget(self._content)
            self._content.hide()
            self._content.setParent(None)
        self._content = content
        self._card.layout().addWidget(content)
        self._card.setVisible(not self._collapsed)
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
            self._card.setVisible(not collapsed)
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

    Three behaviours beyond the stock splitter (issue #69): double-clicking
    any handle emits ``sizesReset`` (the owner re-applies the saved
    geometry); ``rebalanceAfterCollapse`` re-fits the sizes after a section
    toggled, so the space a collapsed section frees up flows to the expanded
    ones instead of sitting as blank pixels under a header; and since Task
    10 (user ruling 2026-12-22) a trailing stretch child
    (``make_stretch_child``) acts as the leftover sink — when no section may
    take the freed space (every section collapsed) it lands BELOW the last
    section instead of between the headers, and when a re-fit section needs
    extra height the sink pays before any sibling is asked.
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
        space; it flows to the expanded sections. The trailing stretch child
        (``stretch_child_index``) is weight 0 in that distribution — it only
        receives what no section may take (the all-collapsed leftover) and
        pays first when the re-fit section needs extra height, so sections
        keep priority. In a splitter without a sink child and with no
        eligible peer at all (the unit-test shape) the distribution falls
        back to the current sizes so the splitter still sums to the
        available space. Siblings never shrink below their own minimum size
        hint.
        """
        index = self.indexOf(section)
        if index < 0:
            return
        sizes = self.sizes()
        count = self.count()
        if count < 2:
            return
        target = max(section.sizeHint().height(), section.minimumSizeHint().height())
        if target <= 0:
            return
        stretch = stretch_child_index(self)
        freed = sizes[index] - target

        weights = {}
        for i in range(count):
            if i == index:
                continue
            peer = self.widget(i)
            if i == stretch:
                weights[i] = 0  # the sink is fed the leftover directly
            elif isinstance(peer, CollapsibleSection) and peer.isCollapsed():
                weights[i] = 0  # no blank pixels under a collapsed header
            else:
                weights[i] = sizes[i]
        weight_sum = sum(weights.values())
        if weight_sum == 0 and stretch < 0:
            # no sink child and no eligible peer: fall back to the current
            # sizes so the splitter still sums up (Task 3 unit-test shape)
            weights = {
                i: max(sizes[i], 1) for i in range(count) if i != index
            }
            weight_sum = sum(weights.values())

        new_sizes = list(sizes)
        new_sizes[index] = target
        if freed < 0 <= stretch:
            # sections keep priority: the sink pays the needed height first
            # (only when a sink child exists; without one the peers pay)
            taken = min(-freed, new_sizes[stretch])
            new_sizes[stretch] -= taken
            freed += taken
        if freed != 0 and weight_sum > 0:
            allocated = 0
            running = 0
            for i in weights:
                if weights[i] <= 0:
                    continue
                running += weights[i]
                share = freed * running // weight_sum - allocated
                allocated += share
                peer_floor = max(self.widget(i).minimumSizeHint().height(), 1)
                new_sizes[i] = max(sizes[i] + share, peer_floor)
            freed -= sum(new_sizes[i] - sizes[i] for i in range(count) if i != index)
        if freed != 0 and stretch >= 0:
            # whatever no section may take ends up below the last section
            new_sizes[stretch] = max(new_sizes[stretch] + freed, 0)
        self.setSizes(new_sizes)
