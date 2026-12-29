"""Wafer statistics counting modes (issue #70 follow-up, user report).

The Wafer Map chart and the xlsx report count each DIE once — its latest
measurement (2026-12-16 parity ruling, ``dedupe_wafer_coords``) — while
``getWaferStatistics`` counted every measurement record, so remeasured
wafers showed different Bin percentages in the stats table than on the
chart. Default is now per-die; a persisted settings checkbox restores the
legacy all-measurements counting. """

import os
import sqlite3

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from test_latest_only_ui import _create_db

from deps.SharedSrc import getSetting


def _remeasure_db(tmp_path):
    """One wafer file where die (0,0) was measured TWICE: first FAIL
    (sbin 2, SN1), then re-probed PASS (sbin 1, SN3); die (1,0) passes.
    Raw records: 3; deduped dies: 2 (both PASS after the re-probe)."""

    def populate(conn: sqlite3.Connection):
        conn.executemany(
            "INSERT INTO File_List VALUES (?, ?, ?, '', '', '', '')",
            [(0, 0, "/tmp/w01_remeasure.stdf")],
        )
        conn.executemany(
            "INSERT INTO File_Info VALUES (?, ?, ?, ?)",
            [(0, 0, "BYTE_ORD", "Little endian")],
        )
        conn.executemany(
            "INSERT INTO Wafer_Info VALUES (?, ?, ?, 0, 0, 0, 0, 0, ?, '', '', '', '', '')",
            [(0, 1, 1, "W01")],
        )
        conn.executemany(
            "INSERT INTO Bin_Info VALUES (?, ?, ?, ?, ?)",
            [
                (0, "S", 1, "PASS_S", "P"),
                (0, "S", 2, "FAIL_S", "F"),
            ],
        )
        conn.executemany(
            "INSERT INTO Dut_Info VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                # first measurement of die (0,0): FAIL
                (0, 1, 0, 1, 1, 10, "SN1", "", 2, 2, 8, 1, 0, 0, 0),
                # die (1,0): PASS
                (0, 1, 0, 2, 1, 10, "SN2", "", 1, 1, 0, 1, 1, 0, 0),
                # re-probe of die (0,0): PASS — same X/Y, new PART_ID
                (0, 1, 0, 3, 1, 10, "SN3", "", 1, 1, 0, 1, 0, 0, 0),
            ],
        )

    return _create_db(str(tmp_path / "wafer_remeasure.db"), populate)


@pytest.fixture()
def di(tmp_path):
    return _remeasure_db(tmp_path)


def _wafer_row(di):
    return di.getWaferStatistics([(1, 0, "W01")], [-1])


def test_default_counts_each_die_once(di):
    """Default (wafer_stats_per_die): die (0,0) counts once, with its LAST
    sbin — Total 2, Pass 2, Bin 1 = 100.0% — matching the chart legend."""
    from deps.panel.stats_toolbar import bw_bare_table

    d = _wafer_row(di)
    assert d["HHeader"][:7] == [
        "Yield", "Total", "Pass", "Failed", "Unknown", "Superseded", "Excluded",
    ]
    headers, _tips, bare = bw_bare_table(d["Rows"])
    row0 = {h: cells for h, cells in zip(headers, bare[0], strict=True)}
    assert row0["Total"][0] == "2"
    assert row0["Pass"][0] == "2"
    assert row0["Failed"][0] == "0"
    assert row0["Yield"][0] == "100.00%"
    # the re-probed die's last sbin is 1: no Bin 2 column survives
    assert "Bin2" not in headers
    assert row0["Bin1"][0] == "100.0%"


def test_all_measurements_mode_keeps_the_legacy_counts(di, monkeypatch):
    """Unchecked: every record counts — the pre-fix numbers (3 records,
    Bin 1 66.7%, Bin 2 33.3%) stay reachable."""
    from deps.panel.stats_toolbar import bw_bare_table

    monkeypatch.setattr(getSetting().gen, "wafer_stats_per_die", False)
    d = _wafer_row(di)
    headers, _tips, bare = bw_bare_table(d["Rows"])
    row0 = {h: cells for h, cells in zip(headers, bare[0], strict=True)}
    assert row0["Total"][0] == "3"
    assert row0["Pass"][0] == "2"
    assert row0["Failed"][0] == "1"
    assert row0["Yield"][0] == "66.67%"
    assert row0["Bin1"][0] == "66.7%"
    assert row0["Bin2"][0] == "33.3%"


def test_bin_names_ride_the_header_tooltips(di):
    d = _wafer_row(di)
    assert d["HHeader"][0] == "Yield"
    tips = d.get("HHeaderTips") or []
    assert any("PASS_S" in tip for tip in tips), "bin names must reach the header tooltips"
    assert len(tips) == len(d["HHeader"])


def test_settings_field_defaults_to_per_die():
    assert getSetting().gen.wafer_stats_per_die is True


def test_wafer_map_legend_follows_the_counting_mode(di, monkeypatch):
    """The checkbox synchronizes the MAP TAB with the stats panel: per die
    (default) the legend counts the deduped dies; unchecked it counts every
    measurement record — same numbers, same source as the table."""
    map_data = di.getWaferMapData((1, 0, "W01"), [-1], [0])
    stat = map_data["Statistic"]
    per_die_total = sum(cnt for _name, cnt, _pct in stat.values())
    assert per_die_total == 2  # the re-probed die counts once
    bin1 = next(v for v in stat.values() if v[0] == "PASS_S")
    assert bin1[1] == 2 and bin1[2] == pytest.approx(100.0)

    monkeypatch.setattr(getSetting().gen, "wafer_stats_per_die", False)
    map_data = di.getWaferMapData((1, 0, "W01"), [-1], [0])
    stat = map_data["Statistic"]
    raw_total = sum(cnt for _name, cnt, _pct in stat.values())
    assert raw_total == 3  # every record counted
