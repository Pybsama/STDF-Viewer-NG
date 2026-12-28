"""The MyWindow mixin package (window split, issue #69 follow-up).

MyWindow itself stays defined in STDF-Viewer.py (the tests read its source
text); this package exports the domain mixins it composes.
"""

from deps.dut_selection import DutSelectionMixin
from deps.loader import LoaderMixin
from deps.panel.charts_tabs import ChartsTabsMixin
from deps.panel.data_tables import DataTablesMixin
from deps.panel.stats_panel import StatsPanelMixin
from deps.reporting import ReportingMixin

__all__ = [
    "ChartsTabsMixin",
    "DataTablesMixin",
    "DutSelectionMixin",
    "LoaderMixin",
    "ReportingMixin",
    "StatsPanelMixin",
]
