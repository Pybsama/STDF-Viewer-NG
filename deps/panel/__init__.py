"""The MyWindow mixin package (window split, issue #69 follow-up).

MyWindow itself stays defined in STDF-Viewer.py (the tests read its source
text); this package exports the domain mixins it composes.
"""

from deps.loader import LoaderMixin
from deps.reporting import ReportingMixin

__all__ = ["LoaderMixin", "ReportingMixin"]
