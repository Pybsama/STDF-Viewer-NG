"""Stats toolbar tests (issue #70): the selection export writer (Task 5)
and the toolbar controller's TSV/density/chooser behaviour (Task 6)."""

import os

import openpyxl
import pytest
from PyQt5 import QtWidgets

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from deps.exporter.selection_export import export_selection_xlsx


def test_export_selection_xlsx_roundtrip(tmp_path):
    path = tmp_path / "sel.xlsx"
    headers = ["Test", "Unit", "Low Limit", "Cpk"]
    rows = [
        ["1136 / Head1 / All Sites / File0", "V", "3.160", "4.14"],
        ["1137 / Head2 / Site3 / File1", "A", "N/A", "N/A"],
    ]
    export_selection_xlsx(str(path), headers, rows)
    wb = openpyxl.load_workbook(path)
    assert wb.sheetnames == ["Selection"]
    ws = wb["Selection"]
    assert [c.value for c in ws[1]] == headers
    assert [c.value for c in ws[2]] == rows[0]
    assert [c.value for c in ws[3]] == rows[1]
    assert isinstance(ws.cell(row=3, column=3).value, str)  # "N/A" stays text
