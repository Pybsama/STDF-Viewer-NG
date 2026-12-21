"""Offscreen Qt tests for the CollapsibleSection widget (issue #69).

The Filters-panel refresh replaces the group boxes, the inner tab widget and
the runtime temperature group box with one collapsible-section idiom. These
tests pin the header behaviour later tasks build on: click and keyboard
toggling hide/show the content and emit ``collapsedChanged``, the count badge
formats thousands and defers to an explicit badge, the header accessible name
carries title, badge/count and state, and the section keeps the objectName
runtime wiring and geometry persistence key on.
"""

import os

import pytest
from PyQt5 import QtCore, QtTest, QtWidgets

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from deps.CollapsibleSection import CollapsibleSection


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
