"""The report-selection contract shared by the exporter dialog and engine.

`ReportSelection` enumerates the report sections a user can tick; the
export dialog builds it from its checkboxes and every worksheet renderer
keys off it. `dataChannel` is the tiny thread-handoff holder the export
worker shares with its progress dialog.

These types live engine-side (they historically sat in
`deps/ui/dialogs/uic_stdExporter.py`) because the exporter engine must
not import from the UI layer — the dialog imports them from here instead.
"""

from enum import IntEnum


class ReportSelection(IntEnum):
    """One value per report section the export dialog can tick."""
    FileInfo = 0
    DUT = 1
    Trend = 2
    Histo = 3
    Bin = 4
    Wafer = 5
    Stat = 6
    GDR_DTR = 7
    PPQQ = 8
    Correlation = 9
    WaferHeatMap = 11  # fork(falbany): the stacked all-wafers heat map (modern-only)
    TestCorrelation = 12  # fork(falbany): the Test Correlation Map (modern-only)
    Overview = 13  # fork(falbany): the Report Overview first sheet (modern-only)


class dataChannel:  # pylint: disable=too-few-public-methods
    """Thread-handoff holder between the export worker and its progress
    dialog (image bytes and fetched row lists ride these attributes)."""

    # for sharing data between threads
    imageChannel = None
    dataListChannel = None
