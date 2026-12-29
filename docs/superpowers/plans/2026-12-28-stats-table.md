# Test Statistics Table (issue #70) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Rebuild the on-screen Test Statistics table — right-aligned tabular figures, a sortable two-line identity column, a new chipped Cp column, and a toolbar (title/badge/copy/export/column chooser/density) — while Correlate/Bin/Wafer tables and every exporter output stay byte-identical.

**Architecture:** All data additions land first (`calc_cpk` grows Cp, `getTestStatistics` grows the column), then `TestStatisticTableModel` learns to synthesize an identity column 0 from its vertical-header strings (shape-matched, so `BinWaferTableModel` never enters that mode), sort and align in-model, and two small delegates paint the identity and the Cp/Cpk chips. A toolbar controller (`deps/panel/stats_toolbar.py`) owns copy/export/chooser/density, `deps/exporter/selection_export.py` writes the one-sheet xlsx, and `stats_panel.updateStatTableContent` re-wires everything per tab.

**Tech Stack:** PyQt5 (Qt5 enum names), numpy, openpyxl (via `deps/exporter` writer helpers), pytest offscreen (`QT_QPA_PLATFORM=offscreen`).

**Spec:** `docs/superpowers/specs/2026-12-28-stats-table-design.md` (commit `22e22c3`). The plan argues from the spec; executors read both.

## Global Constraints

- Branch: `feat/ui-p5-stats-table`; PR targets `main` (PR #85 already merged, `a992994`).
- Python runs via `.venv/bin/python` (system python cannot import `rust_stdf_helper`).
- PyQt5 enum naming: `Qt.AlignmentFlag.AlignRight`, `Qt.ItemDataRole.UserRole`, `QHeaderView.ResizeMode.ResizeToContents`. Astroid cannot introspect these — any NEW pylint E1101 gets a targeted inline `# pylint: disable=no-member` like the surrounding code.
- Full suite must stay green after every task: `.venv/bin/python -m pytest tests/ -q` (baseline 1493 passed).
- Lint gates on every touched root `deps/*.py` (`customizedQtClass.py`, `SharedSrc.py`, `DataInterface.py`, `theme.py`, `stats_panel.py`, `data_tables.py`, new `deps/panel/stats_toolbar.py`): `.venv/bin/python -m ruff check <files>` clean and `.venv/bin/python -m pylint <files>` with ZERO new findings vs `main` (diff the multiset of finding {symbol,line-text} pairs). New files under `deps/exporter/` must hit pylint 10.00/10 (CI-enforced).
- All new user-visible strings go through `self.tr()`; static ones re-translate via the toolbar controller's `retranslate()` called from MyWindow's existing `retranslate()`.
- Generated form `deps/ui/forms/stdfViewer_MainWindows.py` is edited directly (established decision).
- Exports from `DataInterface`/full-report path keep byte-identical output; the toolbar's export/copy read the MODEL, never re-query `DataInterface`.
- `cpk_thrsh` comes from `getSetting().gen.cpk_thrsh` (`deps/SharedSrc.py:176`, default 1.33).
- Changelog: one Unreleased entry at the end (task 8).

## Review Focus

The spec implies these failure modes but no single task test covers them; each line names the input, the expected behaviour, and the task whose test pins it.

1. **MPR/FTR selections shift column indexes** — a selection of only FTR tests inserts "Pattern Name"; chips, alignment and sort must follow the *name-derived* indexes, never hard-coded positions. (Test in Task 7.)
2. **One-sided tests and N/A limits** — Cp renders `N/A` unchipped; sorting keeps `N/A`/`∞` rows LAST in both directions. (Tests in Tasks 1 and 3.)
3. **Temperature-split rows (issue #30)** — identity line 2 gains the temperature segment; rows reorder WITH their identity cells when sorted. (Tests in Tasks 2 and 3.)
4. **Mid-session model switch** (stats → Bin → stats) — sort indicator clears on bwmodel tabs and the stored stats sort re-applies on return; vertical header visibility flips back; stale chip delegates never paint bin cells. (Test in Task 7.)
5. **Proportional user font / light theme** — alignment comes from the alignment role (works with any font); chip tints are defined for BOTH themes and legible. (Tests in Tasks 4 and 8.)

---

### Task 1: Cp from `calc_cpk` and the Cp column in `getTestStatistics`

**Files:**
- Modify: `deps/SharedSrc.py:666-691` (`calc_cpk`)
- Modify: `deps/DataInterface.py:93-95, :118-128, :848-858` (three unpack sites), `:1157-1168` (HHeader list), `:1237-1256` (row building)
- Test: `tests/exporter/test_hooks.py:296, :342` (unpack updates), `tests/test_stats_model.py` (new, Cp math section)

**Interfaces:**
- Consumes: nothing new.
- Produces: `calc_cpk(L: float, H: float, data: np.ndarray) -> tuple[float, float, float, float]` returning `(mean, sdev, CP, Cpk)`; `DataInterface.getTestStatistics` rows carry a `"Cp"` string formatted exactly like `"Cpk"` (`"∞"` when σ = 0 with both limits finite, `"N/A"` otherwise-undefined, else `floatFormat % cp`), and `HHeader` gains `"Cp"` between `"Fail Num"` and `"Cpk"`. Masked/out dicts gain a `"CP"` float key at all three call sites. `getTestCpkList` unchanged (Cpk only).

- [ ] **Step 1: Write the failing tests** in `tests/test_stats_model.py`:

```python
from deps.SharedSrc import calc_cpk
import numpy as np

def test_calc_cpk_returns_cp():
    data = np.array([1.0, 2.0, 3.0, 4.0, 5.0])  # sdev ~1.5811, limits 0..100
    mean, sdev, cp, cpk = calc_cpk(0.0, 100.0, data)
    assert cp == pytest.approx(100.0 / (6 * np.nanstd(data)))
    assert cpk > cp  # centred-ish: Cpk subtracts the |mean-U| term

def test_calc_cpk_cp_nan_one_sided_or_nan_limits():
    _m, _s, cp, _c = calc_cpk(0.0, np.nan, np.array([1.0, 2.0]))
    assert np.isnan(cp)
    _m, _s, cp, _c = calc_cpk(np.nan, 5.0, np.array([1.0, 2.0]))
    assert np.isnan(cp)

def test_calc_cpk_cp_inf_zero_sigma():
    _m, _s, cp, _c = calc_cpk(0.0, 10.0, np.array([5.0, 5.0, 5.0]))
    assert np.isinf(cp)
```

Also update the two existing unpacks in `tests/exporter/test_hooks.py` from `mean, sdev, cpk = calc_cpk(...)` to 4-tuple unpacks (`mean, sdev, _cp, cpk = ...`).

- [ ] **Step 2: Run to verify failure.** `.venv/bin/python -m pytest tests/test_stats_model.py -q` — FAIL (too many values to unpack / missing Cp).

- [ ] **Step 3: Implement.** In `calc_cpk` keep the existing branches and return the already-computed `CP` intermediate (`return mean, sdev, np.nan, np.nan` on the empty/nan-limits paths; `return mean, sdev, np.inf, np.inf` on σ = 0 — note: Cpk is `np.inf` there today, Cp mirrors it; the general path returns `mean, sdev, CP, Cpk`). In `DataInterface.py`, unpack 4 values and store the third as `"CP"` at all three sites. In `getTestStatistics`: insert `"Cp"` into `hHeaderLabels` right after `"Fail Num"`; build `CpString` exactly like `CpkString` but from `rowDict["CP"]`; insert it in `row` before `CpkString`.

- [ ] **Step 4: Run the new tests + the touched exporter tests.** `.venv/bin/python -m pytest tests/test_stats_model.py tests/exporter/ -q` — PASS.

- [ ] **Step 5: Full suite.** `.venv/bin/python -m pytest tests/ -q` — PASS (update any test that pinned the 11-column stats row shape; grep `getTestStatistics` in tests first).

- [ ] **Step 6: Lint.** `.venv/bin/python -m ruff check deps/SharedSrc.py deps/DataInterface.py && .venv/bin/python -m pylint deps/SharedSrc.py deps/DataInterface.py` — zero new findings.

- [ ] **Step 7: Commit.** `git add -A && git commit -m "feat(data): calc_cpk returns Cp and getTestStatistics grows the Cp column"`

---

### Task 2: Identity parsing + synthesized column 0 in `TestStatisticTableModel`

**Files:**
- Modify: `deps/customizedQtClass.py:781-872` (`TestStatisticTableModel`), add module-level helpers near the model, extend `__all__` additions in one place at the bottom (`:1137` region) at the end of the plan's tasks
- Test: `tests/test_stats_model.py`

**Interfaces:**
- Consumes: Task 1's row shape (Test Name at content column 0).
- Produces (module-level, `deps/customizedQtClass.py`):
  - `parse_identity(label: str) -> tuple[int, list[str]] | None` — split on `" / "`; match only when part 0 is a pure integer and part 1 starts with `"Head"`; returns `(test_num, [head, sites, file?, temp?])`, else `None`.
  - `prettify_segments(segments: list[str]) -> list[str]` — `Head1→Head 1`, `Site3→Site 3`, `File0→File 0` (insert one space after the leading word when the remainder is digits); other segments verbatim.
  - `IDENTITY_LINE2_ROLE = Qt.ItemDataRole.UserRole + 1` (int constant).
  - Model: `setVHeader` now parses; the model exposes `has_identity: bool`; `columnCount()` returns `self.colLen + 1` in identity mode else `self.colLen`; `rowCount`, `setContent`, `setColumnCount`, `setHHeader` unchanged. `headerData(section, Horizontal, DisplayRole)` returns `"Test"` for section 0 else `self.hheader[section-1]` (uppercased, see below); `headerData(..., Qt.ToolTipRole)` returns the RAW vheader label for section 0.

- [ ] **Step 1: Write the failing tests** (parse + prettify + model synthesis):

```python
def test_parse_identity_matches():
    assert parse_identity("1136 / Head1 / All Sites / File0") == (1136, ["Head1", "All Sites", "File0"])
    assert parse_identity("1136 / Head2 / Site3 / File1 / 125°C")[1] == ["Head2", "Site3", "File1", "125°C"]

def test_parse_identity_rejects_non_stats_labels():
    assert parse_identity("fid0 vs fid1") is None
    assert parse_identity("Bin 1 - functional") is None
    assert parse_identity("") is None

def test_prettify_segments():
    assert prettify_segments(["Head1", "All Sites", "File0", "125°C"]) == ["Head 1", "All Sites", "File 0", "125°C"]

def _identity_model():
    m = TestStatisticTableModel()
    m.setContent([["sim3 ref", "V", "1", "2"], ["other test", "A", "3", "4"]])
    m.setColumnCount(4)
    m.setHHeader(["Test Name", "Unit", "Low Limit", "High Limit"])
    m.setVHeader(["1136 / Head1 / All Sites / File0", "1137 / Head2 / Site3 / File1"])
    return m

def test_identity_mode_adds_column_zero():
    m = _identity_model()
    assert m.has_identity and m.columnCount() == 5

def test_identity_col0_display_and_tooltip():
    m = _identity_model()
    i = m.index(0, 0)
    assert m.data(i, Qt.ItemDataRole.DisplayRole) == "1136 · sim3 ref"
    assert m.data(i, IDENTITY_LINE2_ROLE) == "Head 1 · All Sites · File 0"
    assert m.data(i, Qt.ItemDataRole.ToolTipRole) == "1136 / Head1 / All Sites / File0"

def test_identity_header_and_passthrough():
    m = _identity_model()
    assert m.headerData(0, Qt.Orientation.Horizontal, Qt.ItemDataRole.DisplayRole) == "TEST"
    assert m.headerData(1, Qt.Orientation.Horizontal, Qt.ItemDataRole.DisplayRole) == "TEST NAME"  # uppercased
    assert m.headerData(2, Qt.Orientation.Horizontal, Qt.ItemDataRole.DisplayRole) == "UNIT"
    # data columns shifted by one
    assert m.data(m.index(0, 1), Qt.ItemDataRole.DisplayRole) == "V"

def test_no_identity_keeps_legacy_shape():
    m = TestStatisticTableModel()
    m.setContent([["a", "b"]]); m.setColumnCount(2); m.setHHeader(["Test Name", "Unit"])
    m.setVHeader(["fid0 vs fid1"])
    assert not m.has_identity and m.columnCount() == 2
    assert m.data(m.index(0, 0), Qt.ItemDataRole.DisplayRole) == "a"
    assert m.headerData(0, Qt.Orientation.Horizontal, Qt.ItemDataRole.DisplayRole) == "TEST NAME"

def test_fail_num_branch_survives_cpk_branch_retired():
    m = TestStatisticTableModel()
    m.setContent([["t", "V", "3", "1.2"]])
    m.setColumnCount(4)
    m.setHHeader(["Test Name", "Unit", "Fail Num", "Cpk"])
    m.setVHeader(["1 / Head1 / All Sites"])  # parses -> identity mode, data columns shift by 1
    m.setFailIndex(2)
    assert m.columnCount() == 5
    assert m.data(m.index(0, 3), Qt.ItemDataRole.BackgroundRole) == QtGui.QColor("#CC0000")  # Fail Num at view col 3
    assert m.data(m.index(0, 4), Qt.ItemDataRole.BackgroundRole) is None                     # Cpk cell plain now
```

- [ ] **Step 2: Run to verify failure.** `pytest tests/test_stats_model.py -q` — FAIL (names not defined / columnCount mismatch).

- [ ] **Step 3: Implement** in `deps/customizedQtClass.py`: `parse_identity` (split with `label.split(" / ")` then validate `parts[0].isdigit()` and `parts[1].startswith("Head")`), `prettify_segments` (per the docstring rule), and the model changes: `setVHeader` stores raw list plus `self._identity = [parse_identity(x) for x in vheader]`; `has_identity` property = any parsed; `columnCount` per interface; `data()` maps `column() > 0` to `content[row][column()-1]`, builds DisplayRole for column 0 as `f"{num} · {test_name}"` (test_name = `self.content[row][0]`), `IDENTITY_LINE2_ROLE` as `" · ".join(prettify_segments(rest))`, ToolTipRole as the raw label (data columns keep ToolTipRole → None); `headerData` per interface, uppercasing DisplayRole strings (`.upper()` — zh glyphs unaffected). **Retire the low-Cpk cell colouring** (the chip delegate owns it from Task 7 on): remove the Cpk branches from `BackgroundRole`/`ForegroundRole` and the `setCpkThreshold` method; replace `setFailCpkIndex(failInd, CpkInd)` with `setFailIndex(failInd: int)`; keep the Fail-Num branch working through the shifted column (`index.column() - 1 == self.indexOfFail` → `FAIL_DUT_COLOR` background / white foreground).

- [ ] **Step 4: Run.** `pytest tests/test_stats_model.py -q` — PASS. Full suite: `.venv/bin/python -m pytest tests/ -q` — PASS (nothing consumes identity mode yet; the stats panel still calls `setModel`/`layoutChanged` which now sees one extra column — if any existing test pins the stats table width, update it to the +1 shape).

- [ ] **Step 5: Lint** (ruff + pylint zero-new on `deps/customizedQtClass.py`), **Commit:** `git commit -m "feat(ui): identity parsing and a synthesized sortable Test column in TestStatisticTableModel"`

---

### Task 3: Numeric-aware sort + column alignment in the model

**Files:**
- Modify: `deps/customizedQtClass.py` (`TestStatisticTableModel`)
- Test: `tests/test_stats_model.py`

**Interfaces:**
- Consumes: Task 2's identity mode.
- Produces:
  - `setNumericColumns(cols: set[int])` — indexes are DATA columns (0-based into `content` rows, straight from `HHeader.index(...)`); the model maps to view columns internally.
  - `sort(self, column: int, order: Qt.SortOrder)` — `column` is the VIEW index (Qt convention; 0 = identity). Implementation wraps `beginResetModel()`/`endResetModel()` and permutes `self.content` and `self._identity` in tandem (selection intentionally clears — Qt-normal for in-model sort).
  - Sort keys: view column 0 → `(test_num, test_name.lower(), " / ".join(rest))`; data column with float-parsable values for all rows → `(0, float)` with non-parsable (`"N/A"`, `"∞"`, empty) pinned LAST in both directions; otherwise case-insensitive string.

- [ ] **Step 1: Write the failing tests:**

```python
def _sort_model():
    m = _identity_model()
    m.setNumericColumns({2, 3})  # Low Limit, High Limit
    return m

def test_sort_identity_by_num_then_name():
    m = TestStatisticTableModel()
    m.setContent([["b test", "V"], ["a test", "V"]])
    m.setColumnCount(2); m.setHHeader(["Test Name", "Unit"])
    m.setVHeader(["200 / Head1 / All Sites", "100 / Head1 / All Sites"])
    m.sort(0, Qt.SortOrder.AscendingOrder)
    assert [r[0] for r in m.content] == ["a test", "b test"]      # rows reordered...
    assert m.data(m.index(0, 0), Qt.ItemDataRole.DisplayRole) == "100 · a test"  # ...WITH their identity cells

def test_sort_numeric_na_last_both_directions():
    m = TestStatisticTableModel()
    m.setContent([["t1", "1.5"], ["t2", "N/A"], ["t3", "0.5"], ["t4", "∞"]])
    m.setColumnCount(2); m.setHHeader(["Test Name", "Cpk"])
    m.setVHeader(["1 / Head1 / All Sites", "2 / Head1 / All Sites", "3 / Head1 / All Sites", "4 / Head1 / All Sites"])
    m.setNumericColumns({1})
    m.sort(1, Qt.SortOrder.AscendingOrder)
    assert [r[1] for r in m.content] == ["0.5", "1.5", "N/A", "∞"]
    m.sort(1, Qt.SortOrder.DescendingOrder)
    assert [r[1] for r in m.content] == ["1.5", "0.5", "N/A", "∞"]

def test_sort_text_case_insensitive():
    ...  # ["Beta", "alpha"] sorts to ["alpha", "Beta"] ascending on a text column

def test_alignment_role_numeric_vs_text():
    m = _sort_model()
    assert m.data(m.index(0, 3), Qt.ItemDataRole.TextAlignmentRole) == int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    assert m.data(m.index(0, 1), Qt.ItemDataRole.TextAlignmentRole) == int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    assert m.headerData(3, Qt.Orientation.Horizontal, Qt.ItemDataRole.TextAlignmentRole) == int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
```

- [ ] **Step 2: Run to verify failure.**
- [ ] **Step 3: Implement** — a module-level `_sort_key_rows(content, identity, view_column, numeric_cols)` helper returning the permutation keeps `sort()` a thin shell; non-numeric-pinned-last is: order rows by `(0, value)` for parsable and `(1, 0)` for not, sort ascending, then for `DescendingOrder` reverse ONLY the parsable prefix.
- [ ] **Step 4: Run** new tests, then full suite.
- [ ] **Step 5: Lint**, **Commit:** `git commit -m "feat(ui): numeric-aware in-model sort and alignment roles for the stats model"`

---

### Task 4: Identity + chip delegates and the chip colour constants

**Files:**
- Modify: `deps/theme.py` (new constants near `SELECTION_TINT`)
- Modify: `deps/customizedQtClass.py` (two delegate classes after `StyleDelegateForTable_List`, `:55-122`)
- Test: `tests/test_stats_model.py` (band function + delegate smoke renders)

**Interfaces:**
- Consumes: Task 2's `IDENTITY_LINE2_ROLE`; the app delegate base (`StyleDelegateForTable_List`).
- Produces:
  - `deps/theme.py`:
    ```python
    # Cp/Cpk chip tints (issue #70): (bg QClor tuple, text hex) per theme.
    CHIP_COLORS = {
        "Dark":  {"ok": ((52, 199, 89, 41), "#7DDFA0"), "warn": ((254, 123, 0, 43), "#FFA04D"), "bad": ((204, 0, 0, 66), "#FF7B7B")},
        "Light": {"ok": ((52, 199, 89, 38), "#1E7F3C"), "warn": ((254, 123, 0, 41), "#A85700"), "bad": ((204, 0, 0, 33), "#B01020")},
    }
    ```
  - `band_for_value(text: str, threshold: float) -> str | None` (module-level, pure): float-parsable → `"bad"` below `min(1.0, threshold)`, `"warn"` below `threshold`, else `"ok"`; `"N/A"`, `"∞"`, unparsable → `None`.
  - `StatsIdentityDelegate(StyleDelegateForTable_List)` — paint recipe: run the parent's selection-mix block, build `opt = QStyleOptionViewItem(option)`, `self.initStyleOption(opt, index)`, blank `opt.text`, `opt.widget.style().drawControl(QStyle.ControlElement.CE_ItemViewItem, opt, painter, opt.widget)` (background/selection only), then draw line 1 semibold (font weight `QFont.DemiBold`, palette text colour) and `IDENTITY_LINE2_ROLE` ≈11 px in `palette(mid)`, each `QFontMetrics.elidedText`-ed to `opt.rect` minus 8 px padding, stacked from the top with 2 px leading.
  - `StatsCpkDelegate(StyleDelegateForTable_List)` — `__init__(parent, threshold: float | None = None)` + `setThreshold(float)` (None → read `getSetting().gen.cpk_thrsh` at paint time). Same background-only recipe; then `band_for_value(index.data(DisplayRole), thr)` → draw a rounded pill (radius = half the pill height) right-aligned inside the cell with 6 px inset, value text centred in the pill in the tint's text colour; `band None` → fall back to `super().paint` (plain text).

- [ ] **Step 1: Write the failing tests** — `band_for_value` table (4.14/1.33→ok, 1.2/1.33→warn, 0.87/1.33→bad, 0.95/0.9→ok [lenient threshold wins], "N/A"→None, "∞"→None, ""→None) + two smoke renders: build a `QTableView` with the Task-2 identity model, install both delegates, `grab()` a cell region, assert non-uniform pixels where the chip should be (mirror `tests/test_selection_delegate.py`'s grab pattern).
- [ ] **Step 2: Verify fail, implement, verify pass** (same rhythm as Tasks 2–3).
- [ ] **Step 3: Full suite + lint** (theme constants: `deps/theme.py` is a touched root file).
- [ ] **Step 4: Commit:** `git commit -m "feat(ui): identity and Cp/Cpk chip delegates with themed chip palette"`

---

### Task 5: One-sheet selection export in the exporter

**Files:**
- Create: `deps/exporter/selection_export.py`
- Test: `tests/test_stats_toolbar.py` (new file; export section)

**Interfaces:**
- Consumes: `deps/exporter/writer.py` (`note_width`, `apply_autofit`) and the exporter theme conventions.
- Produces: `export_selection_xlsx(path: str, headers: list[str], rows: list[list[str]]) -> None` — one worksheet named `"Selection"`, row 1 = headers, data below, `apply_autofit` widths, written with openpyxl and closed.

- [ ] **Step 1: Write the failing test** — write to `tmp_path/"sel.xlsx"`, read back with `openpyxl.load_workbook`, assert sheet name, header row equality, a data row, and that `N/A` strings survive as strings.
- [ ] **Step 2: Verify fail.**
- [ ] **Step 3: Implement** (≤ 60 lines; pylint 10.00 required — docstrings on module and function, no branches beyond the obvious).
- [ ] **Step 4: Run** + full exporter test dir: `pytest tests/exporter/ tests/test_stats_toolbar.py -q` — PASS.
- [ ] **Step 5: Gates:** `.venv/bin/python -m ruff check deps/exporter/selection_export.py && .venv/bin/python -m pylint deps/exporter/selection_export.py` — must be 10.00/10 and clean.
- [ ] **Step 6: Commit:** `git commit -m "feat(exporter): one-sheet selection export writer"`

---

### Task 6: Stats toolbar — form widgets, controller, copy/density/columns wiring

**Files:**
- Modify: `deps/ui/forms/stdfViewer_MainWindows.py:831-845` (insert toolbar row before `self.dataTable` in `verticalLayout_2`)
- Create: `deps/panel/stats_toolbar.py` (`StatsToolbarController` + `selection_to_tsv`)
- Modify: `deps/panel/data_tables.py:46-102` (`init_DataTable` wiring)
- Modify: `deps/panel/__init__.py` — only if it re-exports panel classes; if so, add `StatsToolbarController` following its existing pattern
- Test: `tests/test_stats_toolbar.py`

**Interfaces:**
- Consumes: Task 5's `export_selection_xlsx`; model from Task 2/3.
- Produces:
  - Form: `QWidget` objectName `stats_toolbar` with `QHBoxLayout` (margins `8,4,8,4`), children: `stats_title` (`QLabel`, bold via font), `stats_count_badge` (`QLabel` objectName `stats_count_badge`), stretch, then four `QToolButton`s `stats_copy_btn`, `stats_export_btn`, `stats_columns_btn` (popup `QToolButton.MenuButtonPopup`-style: `setMenu`), `stats_density_btn` (`setCheckable(True)`, checked = comfortable). All get `AccessibleName`s + tooltips via `tr()`.
  - `selection_to_tsv(selection_model, model) -> str` — selected indexes sorted (row, column), rows joined `\n`, cells joined `\t`, cell text = `DisplayRole` string.
  - `StatsToolbarController(tableView, titleLabel, badgeLabel, copyBtn, exportBtn, columnsBtn, densityBtn)`:
    - `setRowCount(n: int)` → badge `tr("%d rows")` (0 → `tr("0 rows")`, still shown);
    - `setTitle(text: str)`;
    - `copySelection()` → clipboard via `selection_to_tsv`; `exportSelection(parent)` → `QFileDialog.getSaveFileName(parent, tr("Export Selection"), "stats_selection.xlsx", "Excel (*.xlsx)")`, then full model content rows (`identity`, Test Name, hidden columns included) with `headers` = raw-case labels (identity header `"Test"`), via `export_selection_xlsx`;
    - `rebuildColumnMenu()` — checkable `QAction` per current model column keyed by RAW header text (`"Test"` for column 0), `setColumnHidden` on toggle, one column can never be hidden if it is the only visible one (action disabled when hiding would leave zero visible);
    - `hidden_map: dict[str, bool]` — session-scoped, name-keyed; `apply_hidden_map()` after every model refill; a `seed_default_hidden(names: list[str])` that only fills keys ABSENT from the map (Task 7 seeds `["Test Name"]` once);
    - `density_comfortable: bool` (default True); `row_height() -> int` → 34 if comfortable else 28; `toggleDensity()`;
    - `retranslate()` — re-sets tooltips/accessible names/badge text;
    - `setButtonsEnabled(stats_tabs: bool)` — chooser + density disabled where the spec says (Bin/Wafer).
  - `init_DataTable` builds the controller as `self.stats_toolbar_ctl`, sets `dataTable.setShowGrid(True)` + `setGridStyle(Qt.PenStyle.Underline)`, `horizontalHeader().setStretchLastSection(True)`, and connects `copyBtn.clicked`/`exportBtn.clicked`/`densityBtn.toggled`.

- [ ] **Step 1: Write the failing tests** — TSV builder (disjoint selection, ordering, tab/newline joins); controller: badge/title text, density toggle flips `row_height()` 34↔28, chooser menu count equals model columns + disabling rules (`QTableView` + the Task-2 model, offscreen), hidden map survives `rebuildColumnMenu`, export calls `export_selection_xlsx` with full rows (monkeypatch it, capture args). Form test (extend `tests/test_stats_toolbar.py`): load the form class, assert objectNames exist and toolbar sits at `verticalLayout_2` index 0 (mirror how existing form/layout tests locate widgets — see `tests/test_file_selection_layout.py`'s pattern of reaching widgets through the form).
- [ ] **Step 2: Verify fail.**
- [ ] **Step 3: Implement** form row, controller, TSV, `init_DataTable` wiring, and hook `controller.retranslate()` into MyWindow's `retranslate()` (locate it with `grep -n "def retranslate" STDF-Viewer.py`; the controller lives on the window so the call is one line).
- [ ] **Step 4: Run** `pytest tests/test_stats_toolbar.py -q`, then full suite.
- [ ] **Step 5: Lint** touched root files (`deps/panel/stats_toolbar.py`, `deps/panel/data_tables.py`).
- [ ] **Step 6: Commit:** `git commit -m "feat(ui): stats toolbar — title, row badge, TSV copy, xlsx export, column chooser, density toggle"`

---

### Task 7: `updateStatTableContent` per-tab wiring

**Files:**
- Modify: `deps/panel/stats_panel.py:26-170` (`updateStatTableContent`)
- Test: `tests/test_stats_panel_wiring.py` (new)

**Interfaces:**
- Consumes: Tasks 1–6 APIs (model, delegates, controller, `tab` enum from `deps/SharedSrc.py:454`).
- Produces (on the mixin/host):
  - `self._stats_sort: tuple[int, Qt.SortOrder] | None` — last USER stats sort (view column, order), captured via the view's `sortIndicatorChanged` when sorting is enabled; re-applied by calling `tmodel.sort(col, order)` after refill (guard against re-entry: apply while a `_applying_sort` flag is set).
  - Stats branch (Info/Trend/Histo/PPQQ), after today's model setup: compute data-column indexes by NAME from `d["HHeader"]` (`indexOfFail`, `indexOfCpk` as today; add `cp_index = HHeader.index("Cp")`); the model call becomes `self.tmodel.setFailIndex(indexOfFail)` (Task 2 renamed it and dropped `setCpkThreshold`); `tmodel.setNumericColumns(NUMERIC_DATA_COLS & available)` where `NUMERIC_DATA_COLS = {"Low Limit", "High Limit", "Fail Num", "Cp", "Cpk", "Average", "Median", "St. Dev.", "Min", "Max"}` as a module constant mapped through `HHeader.index`; install `StatsIdentityDelegate` on view column 0 and `StatsCpkDelegate` on view columns `cp_index+1` and `indexOfCpk+1` (`setItemDelegateForColumn`); `setSortingEnabled(True)` + re-apply `self._stats_sort`; `verticalHeader().setVisible(False)`; `verticalHeader.setDefaultSectionSize(self.stats_toolbar_ctl.row_height())`; `stats_toolbar_ctl.setTitle(self.tr("Test Statistics"))`, `.setRowCount(tmodel.rowCount())`, `.rebuildColumnMenu()`, `.seed_default_hidden(["Test Name"])`, `.apply_hidden_map()`, `.setButtonsEnabled(True)`.
  - Correlate branch: `setSortingEnabled(False)` + `horizontalHeader().setSortIndicator(-1, Qt.SortOrder.AscendingOrder)` (clears caret), `verticalHeader().setVisible(True)`, height stays 25, title `self.tr("Correlation")`, badge, chooser rebuilt (5 named columns), `setButtonsEnabled(True)`; density button disabled.
  - Bin/Wafer branch: sorting off + indicator cleared, `verticalHeader().setVisible(True)`, height stays 35, titles `self.tr("Bin Summary")` / `self.tr("Wafer")`, `setButtonsEnabled(False)` (chooser + density), badge still updated.
  - `clearTestItemBG`/`isTestFail` untouched.

- [ ] **Step 1: Write the failing tests** with a duck-typed host:

```python
class FakeHost(StatsPanelMixin):
    # provide: ui (dataTable + tabControl stubs), data_interface (stub with
    # hasTemperatureSplit() -> False and getTestStatistics() -> canned dict
    # from Task 1's row shape), tmodel/bwmodel, sim_list, getSelectedTests/
    # getCheckedFiles/getCheckedHeads/getCheckedSites/getCheckedTemperatures/
    # isKeepAllRuns/_active*Exclusion (returning fixed values),
    # stats_toolbar_ctl (the real controller over a real QTableView).
```

Assert: after `updateStatTableContent()` on the Info tab — `tmodel.has_identity`, view column count = data cols + 1, `Test Name` hidden via the controller map, chip delegate installed on the Cp/Cpk view columns (`itemDelegateForColumn` isinstance), sorting enabled, vertical header hidden, badge text `"%d rows" % n`, title "Test Statistics". Switch `tabControl` index to `tab.Bin` and re-run: sorting disabled, vertical header visible, chooser+density buttons disabled, title "Bin Summary"; switch back to Info: `self._stats_sort` re-applied (pre-set `host._stats_sort = (0, Qt.SortOrder.AscendingOrder)` and assert model order reflects it). An FTR-only canned dict (headers include "Pattern Name") proves name-derived indexes still chip Cpk (Review Focus 1).
- [ ] **Step 2: Verify fail.**
- [ ] **Step 3: Implement** per the interface block. Note `updateStatTableContent` already fetches `horizontalHeader`/`verticalHeader` locals — reuse them.
- [ ] **Step 4: Run** `pytest tests/test_stats_panel_wiring.py -q`, then full suite.
- [ ] **Step 5: Lint** `deps/panel/stats_panel.py` (zero-new; the file header's dated pragma policy stands).
- [ ] **Step 6: Commit:** `git commit -m "feat(ui): per-tab stats-table wiring — identity, chips, sort persistence, hidden columns"`

---

### Task 8: Theme QSS + changelog + final gates

**Files:**
- Modify: `deps/theme.py:156+` (`APP_QSS` additions)
- Modify: `CHANGELOG.md` (Unreleased)
- Test: `tests/test_theme.py` (extend)

**Interfaces:**
- Consumes: objectNames from Task 6.
- Produces: APP_QSS additions (scoped, both themes build):
  - `QTableView#dataTable { alternate-background-color: transparent; gridline-color: palette(mid); }`
  - `QTableView#dataTable QHeaderView::section { font-size: 11px; color: palette(mid); padding: 6px 10px; }` (uppercase comes from the model's `headerData`; border/palette rules inherit from the global `QHeaderView::section` rule)
  - `QWidget#stats_toolbar { background-color: palette(window); border-bottom: 1px solid palette(mid); }`, `QLabel#stats_count_badge { color: palette(mid); background-color: palette(button); border: 1px solid palette(mid); border-radius: 9px; padding: 1px 9px; }`, `QWidget#stats_toolbar QToolButton { ... }` mirroring the existing `QToolBar QToolButton` idiom.

- [ ] **Step 1: Write the failing test** — extend `tests/test_theme.py`: `build_app_stylesheet("Dark")` and `("Light")` both contain the four scoped rules; the un-scoped `QHeaderView::section` global rule is unchanged (other tables keep today's look).
- [ ] **Step 2: Verify fail.**
- [ ] **Step 3: Implement** the QSS additions.
- [ ] **Step 4: Run** `pytest tests/test_theme.py -q`, then FULL suite `.venv/bin/python -m pytest tests/ -q`.
- [ ] **Step 5: Lint everything touched across the plan:** `ruff check` + `pylint` zero-new on `deps/SharedSrc.py deps/DataInterface.py deps/customizedQtClass.py deps/theme.py deps/panel/stats_panel.py deps/panel/data_tables.py deps/panel/stats_toolbar.py`; `pylint deps/exporter/selection_export.py` = 10.00.
- [ ] **Step 6: Changelog** — Unreleased → Added: one bullet, house style, mentioning the Cp column, sortable identity, chips and the toolbar (mirror PR #84/#85's bullet phrasing).
- [ ] **Step 7: Commit(s):** `feat(theme): dataTable separators and scoped stats-header styling` + `docs(changelog): note the stats-table refresh under Unreleased (issue #70)`.
