"""One-sheet selection export for the stats-table toolbar (issue #70).

The toolbar's export-selection button hands the already-rendered model
content here — this module never re-queries ``DataInterface``, so the
exported rows are exactly what the user sees (hidden columns included).
Renders through xlsxwriter like the rest of the exporter; openpyxl stays
test-only read-back.
"""

import xlsxwriter

from deps.exporter.helpers import sanitize_cell
from deps.exporter.writer import apply_autofit, note_width

SHEET_NAME = "Selection"


def export_selection_xlsx(path: str, headers: "list[str]", rows: "list[list[str]]") -> None:
    """Write ``headers`` + ``rows`` as one ``Selection`` worksheet at
    ``path`` (row 1 = headers, autofit widths)."""
    workbook = xlsxwriter.Workbook(path, {"constant_memory": False})
    ws = workbook.add_worksheet(SHEET_NAME)
    for col, header in enumerate(headers, start=1):
        note_width(ws, col, header)
        ws.write(0, col - 1, sanitize_cell(header))
    for row_idx, row in enumerate(rows, start=1):
        for col, value in enumerate(row, start=1):
            note_width(ws, col, value)
            ws.write(row_idx, col - 1, sanitize_cell(value))
    apply_autofit(ws)
    workbook.close()
