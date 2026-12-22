"""Offscreen Qt tests for the CollapsibleSection widget (issue #69).

The Filters-panel refresh replaces the group boxes, the inner tab widget and
the runtime temperature group box with one collapsible-section idiom. These
tests pin the header behaviour later tasks build on: click and keyboard
toggling hide/show the content and emit ``collapsedChanged``, the count badge
formats thousands and defers to an explicit badge, the header accessible name
carries title, badge/count and state, and the section keeps the objectName
runtime wiring and geometry persistence key on. The ``SelectionSplitter``
tests pin the double-click ``sizesReset`` request and the post-collapse
rebalance that hands the freed space to the expanded sections — in the
expansion direction too, where a re-fit section takes its extra height
back from the peers. Task 10 (user design ruling 2026-12-22) adds the card
surface (palette-role QSS around the content) and the trailing stretch
child the splitter uses as the leftover-space sink when every section is
collapsed — slack ends up below the last section, never between headers.
"""

import os

import pytest
from PyQt5 import QtCore, QtTest, QtWidgets

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from deps.CollapsibleSection import (
    CARD_BORDER_RADIUS_PX,
    CARD_PADDING_PX,
    HEADER_HEIGHT_PX,
    STRETCH_OBJECT_NAME,
    CollapsibleSection,
    SelectionSplitter,
    SelectionSplitterHandle,
    make_stretch_child,
    stretch_child_index,
)


@pytest.fixture(scope="module")
def qapp():
    app = QtWidgets.QApplication.instance()
    if app is None:
        app = QtWidgets.QApplication([])
    return app


def _make_section(title="Tests", object_name="section_tests"):
    section = CollapsibleSection(title, object_name)
    content = QtWidgets.QLabel("dummy content")
    section.setContent(content)
    return section, content


def _close(section):
    section.close()
    section.deleteLater()


class TestCollapsibleSection:
    def test_toggle_by_click_hides_content_and_emits(self, qapp):
        section, content = _make_section()
        emitted = []
        section.collapsedChanged.connect(emitted.append)
        try:
            section.show()
            qapp.processEvents()
            header = section.headerWidget()
            QtTest.QTest.mouseClick(header, QtCore.Qt.LeftButton)
            qapp.processEvents()
            assert section.isCollapsed() is True
            assert emitted == [True]
            assert content.isVisibleTo(section) is False
            # second click reverses the collapse
            QtTest.QTest.mouseClick(header, QtCore.Qt.LeftButton)
            qapp.processEvents()
            assert section.isCollapsed() is False
            assert emitted == [True, False]
            assert content.isVisibleTo(section) is True
        finally:
            _close(section)

    def test_keyboard_toggle(self, qapp):
        section, _content = _make_section()
        try:
            section.show()
            qapp.processEvents()
            header = section.headerWidget()
            header.setFocus()
            qapp.processEvents()
            assert header.hasFocus()
            QtTest.QTest.keyClick(header, QtCore.Qt.Key_Space)
            assert section.isCollapsed() is True
            QtTest.QTest.keyClick(header, QtCore.Qt.Key_Return)
            assert section.isCollapsed() is False
        finally:
            _close(section)

    def test_count_formatting_and_badge_override(self, qapp):
        section, _content = _make_section()
        try:
            badge = section.findChild(QtWidgets.QLabel, "badge")
            assert badge is not None
            assert badge.isVisibleTo(section) is False
            section.setCount(1234)
            assert badge.text() == "1,234"
            assert badge.isVisibleTo(section) is True
            # an explicit badge replaces the count
            section.setBadge("3 excl")
            assert badge.text() == "3 excl"
            # clearing the badge falls back to the count
            section.setBadge(None)
            assert badge.text() == "1,234"
            assert badge.isVisibleTo(section) is True
            # no count and no badge hides the pill
            section.setCount(None)
            assert badge.isVisibleTo(section) is False
        finally:
            _close(section)

    def test_accessible_name_contains_title_and_state(self, qapp):
        section, _content = _make_section()
        try:
            header = section.headerWidget()
            name = header.accessibleName()
            assert "Tests" in name
            assert "expanded" in name
            section.setCollapsed(True)
            name = header.accessibleName()
            assert "collapsed" in name
            assert "expanded" not in name
        finally:
            _close(section)

    def test_section_object_name(self, qapp):
        section, _content = _make_section()
        try:
            assert section.objectName() == "section_tests"
        finally:
            _close(section)

    def test_content_gets_card_surface(self, qapp):
        """Task 10 (user ruling 2026-12-22, screenshot 3): the content is
        wrapped in a card — palette(base) fill, subtle palette(mid) border,
        rounded corners and an inner padding. Palette roles only (no
        hardcoded colors, theme-safe); the header stays transparent and the
        card hides/shows with the collapse state."""
        section, content = _make_section()
        try:
            section.show()
            qapp.processEvents()
            card = content.parentWidget()
            assert card is not None and card is not section
            assert card.objectName() == "section_card"
            # palette-role QSS on the card itself (an ID selector so the
            # rule never cascades into the content's children)
            qss = card.styleSheet()
            assert "palette(base)" in qss
            assert "palette(mid)" in qss
            assert f"border-radius: {CARD_BORDER_RADIUS_PX}px" in qss
            assert card.testAttribute(QtCore.Qt.WA_StyledBackground)
            # the padding is a real layout margin (QSS padding does not
            # propagate into plain-QWidget layouts)
            margins = card.layout().contentsMargins()
            assert (
                margins.left()
                == margins.top()
                == margins.right()
                == margins.bottom()
                == CARD_PADDING_PX
            )
            # the header stays transparent
            assert section.headerWidget().styleSheet() == ""
            # the card follows the collapse state
            section.setCollapsed(True)
            assert not card.isVisibleTo(section)
            section.setCollapsed(False)
            assert card.isVisibleTo(section)
        finally:
            _close(section)

    def test_content_replacement_rewraps_the_card(self, qapp):
        """A second ``setContent`` call swaps the card's guest and hands the
        old widget back to the caller (ownership contract)."""
        section, first = _make_section()
        try:
            replacement = QtWidgets.QLabel("other")
            section.setContent(replacement)
            try:
                assert section.content() is replacement
                assert replacement.parentWidget().objectName() == "section_card"
                assert replacement.isVisibleTo(section)
                assert first.parent() is None
            finally:
                replacement.deleteLater()
        finally:
            _close(section)


def _make_section_splitter(qapp):
    """Vertical splitter with three sections, fixed at 400x512 so the
    handles (2 x 6 px) leave exactly 500 px and ``setSizes([300, 100, 100])``
    sticks verbatim."""
    splitter = SelectionSplitter(QtCore.Qt.Vertical)
    splitter.setHandleWidth(6)
    sections = []
    for title in ("Files", "Tests", "Sites"):
        section, _content = _make_section(title, f"section_{title.lower()}")
        sections.append(section)
        splitter.addWidget(section)
    splitter.setFixedSize(QtCore.QSize(400, 300 + 100 + 100 + 2 * 6))
    splitter.show()
    qapp.processEvents()
    splitter.setSizes([300, 100, 100])
    qapp.processEvents()
    return splitter, sections


class TestSelectionSplitter:
    def test_double_click_handle_emits_sizes_reset(self, qapp):
        splitter = SelectionSplitter(QtCore.Qt.Horizontal)
        for i in range(3):
            splitter.addWidget(QtWidgets.QLabel(f"pane {i}"))
        emitted = []
        splitter.sizesReset.connect(lambda: emitted.append(True))
        try:
            splitter.show()
            qapp.processEvents()
            handle = splitter.handle(1)
            # createHandle must produce the custom handle type
            assert isinstance(handle, SelectionSplitterHandle)
            QtTest.QTest.mouseDClick(handle, QtCore.Qt.LeftButton)
            qapp.processEvents()
            assert emitted == [True]
        finally:
            _close(splitter)

    def test_rebalance_gives_freed_space_to_expanded_sections(self, qapp):
        splitter, sections = _make_section_splitter(qapp)
        middle = sections[1]
        sections[2].setCollapsed(True)
        middle.setCollapsed(True)  # collapse nothing else: only the first
        qapp.processEvents()  # section is still expanded from here on
        sizes_before = splitter.sizes()
        try:
            assert sizes_before == [300, 100, 100]
            splitter.rebalanceAfterCollapse(middle)
            qapp.processEvents()
            sizes_after = splitter.sizes()
            # the collapsed middle sits at its 28 px header (+- 4)
            assert abs(sizes_after[1] - HEADER_HEIGHT_PX) <= 4
            # the freed space flows to the still-expanded first section (+- 6)
            freed = sizes_before[1] - sizes_after[1]
            assert abs((sizes_after[0] - sizes_before[0]) - freed) <= 6
        finally:
            _close(splitter)

    def test_all_collapsed_keeps_header_heights(self, qapp):
        splitter, sections = _make_section_splitter(qapp)
        try:
            for section in sections:
                section.setCollapsed(True)
            for section in sections:
                splitter.rebalanceAfterCollapse(section)
            qapp.processEvents()
            # no child may shrink under its header and the handles stay live
            for size, section in zip(splitter.sizes(), sections, strict=True):
                assert size >= HEADER_HEIGHT_PX, f"{section.objectName()} shrank to {size} px"
            assert splitter.handleWidth() > 0
        finally:
            _close(splitter)

    def test_rebalance_after_expansion_takes_from_peer(self, qapp):
        """Expansion direction of the rebalance (Task 3 reviewer deferral):
        a collapsed middle parked at a dragged-out 200 px re-fits to its
        expanded size hint and the freed (or needed) space flows through the
        expanded peers, with the total conserved. (The card wrapper of Task
        10 raised each section's minimum above 50/250 px, so the parked
        sizes sit a bit above the old 50/250 values.)"""
        splitter, sections = _make_section_splitter(qapp)
        middle = sections[1]
        try:
            middle.setCollapsed(True)
            splitter.setSizes([80, 200, 220])
            qapp.processEvents()
            before = splitter.sizes()
            assert before == [80, 200, 220]
            middle.setCollapsed(False)
            splitter.rebalanceAfterCollapse(middle)
            qapp.processEvents()
            after = splitter.sizes()
            # the expanded middle lands at its size hint (header + content)
            assert abs(after[1] - middle.sizeHint().height()) <= 6
            # the total is conserved and the delta moved through the peers
            assert sum(after) == sum(before) == 500
            assert after[0] > before[0] and after[2] > before[2]
        finally:
            _close(splitter)


def _make_section_splitter_with_stretch(qapp):
    """Like ``_make_section_splitter``, but with the trailing stretch child
    the production splitter carries (Task 10): 3 sections + sink, fixed at
    400x552 so the handles (3 x 6 px) leave exactly 534 px for the children
    and ``setSizes([300, 100, 100, 34])`` sticks verbatim."""
    splitter = SelectionSplitter(QtCore.Qt.Vertical)
    splitter.setHandleWidth(6)
    sections = []
    for title in ("Files", "Tests", "Sites"):
        section, _content = _make_section(title, f"section_{title.lower()}")
        sections.append(section)
        splitter.addWidget(section)
    stretch = make_stretch_child()
    splitter.addWidget(stretch)
    assert stretch.objectName() == STRETCH_OBJECT_NAME
    assert stretch_child_index(splitter) == 3
    splitter.setFixedSize(QtCore.QSize(400, 300 + 100 + 100 + 34 + 3 * 6))
    splitter.show()
    qapp.processEvents()
    splitter.setSizes([300, 100, 100, 34])
    qapp.processEvents()
    return splitter, sections


class TestStretchChild:
    """Task 10 (user ruling 2026-12-22, screenshot 2): when NO peer can
    take the freed space (every section collapsed) the slack ends up in the
    trailing stretch child — headers stacked at the top, empty dock below —
    never between the sections."""

    def test_all_collapsed_slack_sits_in_the_stretch_child(self, qapp):
        splitter, sections = _make_section_splitter_with_stretch(qapp)
        try:
            assert splitter.sizes() == [300, 100, 100, 34]
            for section in sections:
                section.setCollapsed(True)
                splitter.rebalanceAfterCollapse(section)
            qapp.processEvents()
            sizes = splitter.sizes()
            # every header sits at the bare 28 px (+- 2) ...
            for size, section in zip(sizes[:3], sections, strict=True):
                assert abs(size - HEADER_HEIGHT_PX) <= 2, (section.objectName(), sizes)
            # ... and ALL of the freed space sits below the last section
            assert sizes[3] > 400, sizes
            assert abs(sum(sizes) - 534) <= 2, sizes
        finally:
            _close(splitter)

    def test_expanding_takes_the_need_from_the_stretch_child_first(self, qapp):
        """Sections keep priority: when a collapsed section expands, the
        extra height it needs is paid by the stretch child's slack before
        any sibling is asked."""
        splitter, sections = _make_section_splitter_with_stretch(qapp)
        try:
            for section in sections:
                section.setCollapsed(True)
                splitter.rebalanceAfterCollapse(section)
            qapp.processEvents()
            before = splitter.sizes()
            stretch_before = before[3]
            sections[0].setCollapsed(False)
            splitter.rebalanceAfterCollapse(sections[0])
            qapp.processEvents()
            after = splitter.sizes()
            need = sections[0].sizeHint().height() - HEADER_HEIGHT_PX
            assert need > 0
            # the expanded section sits at its hint and the stretch paid
            assert abs(after[0] - sections[0].sizeHint().height()) <= 4, after
            assert abs(after[3] - (stretch_before - need)) <= 3, after
            # the still-collapsed siblings never moved
            assert abs(after[1] - HEADER_HEIGHT_PX) <= 2
            assert abs(after[2] - HEADER_HEIGHT_PX) <= 2
            assert abs(sum(after) - sum(before)) <= 3
        finally:
            _close(splitter)
