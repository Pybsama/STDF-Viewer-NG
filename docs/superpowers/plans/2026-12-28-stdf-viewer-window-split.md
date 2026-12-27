# STDF-Viewer Window Split — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Split the `MyWindow` God class (3,230 lines / 135 methods) out of `STDF-Viewer.py` into seven single-responsibility mixins — the visible surfaces under `deps/panel/`, the three engines flat in `deps/` — moving every method verbatim so the 1,486-test suite passes unchanged after every task.

**Architecture:** `MyWindow` stays defined in `STDF-Viewer.py` (source-text pins in `TestMainWindowWiring` / `test_report_dialog_layout` require it) and composes the mixins: `class MyWindow(FiltersPanelMixin, ChartsTabsMixin, StatsPanelMixin, DataTablesMixin, DutSelectionMixin, LoaderMixin, ReportingMixin):`. `deps/panel/__init__.py` exports only the mixins. One mixin per PR, leaves first; any PR can be the last.

**Tech Stack:** Python 3.13 / PyQt5 (flat enum names) / pytest offscreen / ruff + pylint (repo configs).

**Spec:** `docs/superpowers/specs/2026-12-28-stdf-viewer-window-split-design.md` — the binding method→mixin assignment lists live there; this plan argues from it.

## Global Constraints

- Methods move **verbatim**: bodies byte-identical; only comments referencing the old file layout may be touched, each noted in the PR description.
- `MyWindow` stays defined in `STDF-Viewer.py`; `deps/panel/__init__.py` exports only mixins. `__init__`, the class constants (`CHECKBOX_PER_ROW`, `MAX_VISIBLE_FILE_ROWS`, `CHART_BUILD_SLICE_MS`), and the pinned method order (`__init__ → checkNewVersion`, `changeLanguage → openNewFile`, `onExit → getDataInterface`) never leave the entry file.
- Mixins never define `__init__`, never call `super().__init__`, never import another mixin.
- **Never push; never open/merge PRs — the user does.** One task = one commit on `refactor/window-split`.
- Gates per task: full suite green; `ruff check deps STDF-Viewer.py tests` clean; pylint on touched files with **zero new rule IDs** beyond the scoped policy (Task 1), astroid-blind E1101s by targeted inline disables only.
- Moved methods that read module globals (`logger`, `SEARCH_FOCUS_SHORTCUT`, `tab`, `appDataFolder`, …) get those names imported into their new module; constants that tests read as `mod.X` on the STDF-Viewer module get re-imported into `STDF-Viewer.py`'s namespace so the attribute keeps resolving.

## Review Focus

1. **Dangling references after a move** — a moved method reads a name its new module doesn't import → `NameError` at first call. Pinned by: the module-import check in every task + the full suite.
2. **Double-definition** — a method left in `STDF-Viewer.py` AND moved (MRO silently picks the first base; no error). Pinned by: `tests/test_window_split.py` structural asserts (source no longer contains the moved `def`s; `MyWindow` inherits the mixin).
3. **Source-text pins breaking** — `TestMainWindowWiring` / `test_report_dialog_layout` read `STDF-Viewer.py` text (bodies, ordering, `CHECKBOX_PER_ROW`). Pinned by: running both files' tests every task.
4. **Import cycles** — `deps/panel/*` importing `STDF-Viewer` → import failure. Pinned by: `python -c "import deps.panel"` before the suite.
5. **Pylint policy drift** — the disable leaking beyond the mixin files or the `deps/exporter` CI gate weakening. Pinned by: pylint on `deps/exporter` unchanged + no pyproject-global disables (Task 1 pins the pragma mechanism).

---

### Task 1: Composition scaffold + ReportingMixin + the lint policy

**Files:**
- Create: `deps/panel/__init__.py`, `deps/panel/reporting.py`, `tests/test_window_split.py`
- Modify: `STDF-Viewer.py` (import the mixins, add `ReportingMixin` to bases, delete the moved methods, re-import `SEARCH_FOCUS_SHORTCUT` if moved — it is NOT in this task's list), `pyproject.toml` (nothing in pylint section — the policy is file-level pragmas, see Step 3)

**Interfaces:**
- Produces: `deps/panel/reporting.py` with `class ReportingMixin:` holding verbatim: `_exportLatestExclusion`, `_exportResultExclusion`, `_exportResultMode`, `_exportFilterExclusion`, `_exportTemperatureExclusion`, `getTemperatureSelectionForReport`, `_exportKeepAll`, `_exportDutExclusion`, `_exportManualExclusions`, `getManualExclusionsForReport`, `getFileInfoForReport`, `getDUTSummaryForReport`, `getDutInfoForReport`, `getFileDatesForReport`, `getDatalogForReport`, `getImageBytesForReport`, `getTestStatisticForReport` (17 — every exporter bridge, per the spec's Reporting list). Later tasks reuse the same file scaffold (pragma header + mixin class).

- [ ] **Step 1: Write the structural pin test** `tests/test_window_split.py` (offscreen, no Qt objects needed — pure source/import asserts):

```python
import importlib.util
from pathlib import Path

MAIN = Path(__file__).resolve().parents[1] / "STDF-Viewer.py"

def _main_source():
    return MAIN.read_text(encoding="utf-8")

def test_mywindow_composes_reporting_mixin():
    import STDF_Viewer_shim  # noqa: F401  — see Step 1 note: import via conftest pattern
```

Implementation note: the house import for the module is `main_window_module` in `tests/conftest.py` (importlib on `STDF-Viewer.py`). Use that fixture (`main_window_module` is session-scoped in conftest) and assert `issubclass(main_window_module.MyWindow, ReportingMixin)` + `"def _exportLatestExclusion" not in _main_source()` + the three wiring/source pins still hold (`"def __init__(self):"` precedes `"def checkNewVersion(self):"` etc. — copy the exact pin style from `tests/test_workspace.py::TestMainWindowWiring`). One test per landed mixin; extend this file in every later task.

- [ ] **Step 2: Run it to verify it fails** — `python -m pytest tests/test_window_split.py -v` → FAIL (`ReportingMixin` doesn't exist).

- [ ] **Step 3: Create `deps/panel/__init__.py` + `deps/panel/reporting.py`**

`deps/panel/__init__.py`:

```python
"""The MyWindow mixin package (window split, issue #69 follow-up).

MyWindow itself stays defined in STDF-Viewer.py (the tests read its source
text); this package exports the domain mixins it composes.
"""
```

`deps/panel/reporting.py` — file header pragma + expiry comment (the ruling's "scoped policy block"; pylint's pyproject config cannot scope per path, so the block lives as a file-level pragma — intent preserved: scoped + dated + no global weakening):

```python
"""ReportingMixin — every exporter/report bridge (window split, issue #81).

File-level pylint policy (ruled 2026-12-28): the methods here moved verbatim
from MyWindow and carry its structural findings; the decomposition pass
(genPlot/onSelect/stats) retires these disables.
"""
# pylint: disable=too-many-public-methods,too-many-branches,too-many-statements,missing-function-docstring
```

then `class ReportingMixin:` with each listed method moved **verbatim** from `STDF-Viewer.py` (copy bodies exactly; imports at module top per pyflakes — `logging`/Qt/`deps.exporter` names as the bodies require). Delete the moved methods from `STDF-Viewer.py` and add `from deps.panel.reporting import ReportingMixin` + the base.

- [ ] **Step 4: Verify** — `python -c "import deps.panel"` clean; `python -m pytest tests/ -q` → 1468+1 passed, 0 failed; ruff clean; pylint on `deps/panel/reporting.py` + `STDF-Viewer.py` → zero new rule IDs beyond the pragma-disabled set; `pylint deps/exporter` unchanged (score ≥ 10.0).

- [ ] **Step 5: Commit** — `git add -A && git commit -m "refactor(ui): ReportingMixin + the deps/panel scaffold (issue #81)"`

---

### Task 2: LoaderMixin

**Files:** Create `deps/loader.py`; Modify `STDF-Viewer.py`, `tests/test_window_split.py`

**Interfaces:** Produces `class LoaderMixin:` verbatim: `callFileLoader`, `restorePreviousSession`, `loadDatabase`, `updateData`, `updateStatus`, `updateLoadStatus`, `startIndexStatusPolling`, `pollIndexStatus`, `onLoaderFinished`, `onLoaderProgress`, `onTerminateLoad`, `onLoadState`, `markAbandoned`, `onLoadEnd`, `clearAbandonedLoad`, `onException`. Same file-header pragma + expiry comment as Task 1 (flat `deps/` file, same mechanism).

- [ ] **Step 1:** extend `tests/test_window_split.py` — pin `issubclass(MyWindow, LoaderMixin)`, `"def updateData(self)" not in _main_source()`, wiring pins intact.
- [ ] **Step 2:** run → FAIL.
- [ ] **Step 3:** create `deps/loader.py` (verbatim moves; watch the module globals the loader bodies read — `sys.appDataFolder` precedent: `deps/StdLoader.py:237`), delete from `STDF-Viewer.py`, add the base.
- [ ] **Step 4:** `import deps.loader` clean; full suite green; ruff clean; pylint zero-new.
- [ ] **Step 5:** `git commit -m "refactor(ui): LoaderMixin (issue #81)"`

---

### Task 3: DataTablesMixin

**Files:** Create `deps/panel/data_tables.py`; Modify `STDF-Viewer.py`, `tests/test_window_split.py`

**Interfaces:** Produces `class DataTablesMixin:` verbatim: `init_DataTable`, `showDutDataTable`, `onReadDutData_DS`, `onReadDutData_TS`, `onReadDutData_TrendHisto`, `onReadDutData_Bin`, `onReadDutData_Wafer`, `onFetchAllRows`, `updateFileHeader`, `showEarlyFileInfo`, `applyFileInfoRows`, `updateDutSummaryTable`, `_resolveDutTemperatureFor`, `onPartIdTempRegexChanged`, `updateGDR_DTR_Table`, `updateTestDataTable`, `_readWaferIndexMap`.

- [ ] **Step 1:** extend the pin test (`issubclass(MyWindow, DataTablesMixin)`, `"def updateDutSummaryTable(self)" not in _main_source()`).
- [ ] **Step 2:** run → FAIL.
- [ ] **Step 3:** create `deps/panel/data_tables.py` (verbatim moves; SQL/QSqlQuery imports per pyflakes), delete from `STDF-Viewer.py`, add the base.
- [ ] **Step 4:** `import deps.panel` clean; full suite green; ruff clean; pylint zero-new.
- [ ] **Step 5:** `git commit -m "refactor(ui): DataTablesMixin (issue #81)"`

---

### Task 4: StatsPanelMixin

**Files:** Create `deps/panel/stats_panel.py`; Modify `STDF-Viewer.py`, `tests/test_window_split.py`

**Interfaces:** Produces `class StatsPanelMixin:` verbatim: `updateStatTableContent`, `isTestFail`, `clearTestItemBG`.

- [ ] **Step 1:** extend the pin test (`issubclass(MyWindow, StatsPanelMixin)`, `"def updateStatTableContent(self)" not in _main_source()`).
- [ ] **Step 2:** run → FAIL.
- [ ] **Step 3:** create `deps/panel/stats_panel.py` (verbatim moves; `isTestFail`/`clearTestItemBG` move WITH it — they serve the stats rendering).
- [ ] **Step 4:** `import deps.panel` clean; full suite green; ruff clean; pylint zero-new (R0915/R0912 on `updateStatTableContent` covered by the file pragma).
- [ ] **Step 5:** `git commit -m "refactor(ui): StatsPanelMixin (issue #81)"`

---

### Task 5: ChartsTabsMixin

**Files:** Create `deps/panel/charts_tabs.py`; Modify `STDF-Viewer.py`, `tests/test_window_split.py`

**Interfaces:** Produces `class ChartsTabsMixin:` verbatim: `_cancelChartBuild`, `_startChartBuild`, `_updateChartBuildProgress`, `_addChartToLayout`, `_chartBuildSlice`, `_finishChartBuild`, `_stopChartBuild`, `genPlot`, `updateTabContent`, `onSelect`, `clearCurrentTab`, `clearAllContents`. `onSelect` calls across mixins (`_activeDutExclusion`, `updateStatTableContent`, `refresh*`) keep working through `self` — grandfathered per the spec guardrails.

- [ ] **Step 1:** extend the pin test (`issubclass(MyWindow, ChartsTabsMixin)`, `"def genPlot(self)" not in _main_source()`, `"def onSelect(self)" not in _main_source()`).
- [ ] **Step 2:** run → FAIL.
- [ ] **Step 3:** create `deps/panel/charts_tabs.py` (verbatim moves; this file reads the most module globals — `pyqtgraph`, chart deps imports, `tab` — per pyflakes; `CHART_BUILD_SLICE_MS` STAYS a `MyWindow` class constant, accessed via `self`).
- [ ] **Step 4:** `import deps.panel` clean; full suite green; ruff clean; pylint zero-new (genPlot's R0915/R0912 covered by the file pragma).
- [ ] **Step 5:** `git commit -m "refactor(ui): ChartsTabsMixin (issue #81)"`

---

### Task 6: DutSelectionMixin

**Files:** Create `deps/dut_selection.py`; Modify `STDF-Viewer.py`, `tests/test_window_split.py`

**Interfaces:** Produces `class DutSelectionMixin:` verbatim: `_selectedDutSummaryPairs`, `onExcludeDut_DS`, `addManualDutExclusions`, `onExcludeDuts_TrendHisto`, `onExcludeDuts_Wafer`, `onResetExcludedDuts`, `_activeDutExclusion`, `_activeResultExclusion`, `_activeManualExclusion`.

- [ ] **Step 1:** extend the pin test (`issubclass(MyWindow, DutSelectionMixin)`, `"def _activeDutExclusion(self)" not in _main_source()`).
- [ ] **Step 2:** run → FAIL.
- [ ] **Step 3:** create `deps/dut_selection.py` (verbatim moves; imports `deps.dut_supersede` names as the bodies require — flat `deps/` file, same pragma mechanism).
- [ ] **Step 4:** `import deps.dut_selection` clean; full suite green; ruff clean; pylint zero-new.
- [ ] **Step 5:** `git commit -m "refactor(ui): DutSelectionMixin (issue #81)"`

---

### Task 7: FiltersPanelMixin — the final move

**Files:** Create `deps/panel/filters_panel.py`; Modify `STDF-Viewer.py`, `tests/test_window_split.py`

**Interfaces:** Produces `class FiltersPanelMixin:` verbatim — the complete issue-#69 list from the spec: `init_TestList`, `connectCheckbox`, `_buildFileSelectionScrollUI`, `refreshFileCheckbox`, `_applyFilesPreferredHeight`, `_onFilesSectionCollapsed`, `_buildTemperatureSelectionUI`, `refreshTemperatureCheckbox`, `getCheckedTemperatures`, `_hasTemperatureFilter`, `refreshSiteCheckbox`, `refreshHeadCheckbox`, `getCheckedFiles`, `refreshWaferList`, `updateModelContent`, `getSupersedeMode`, `isLatestOnly`, `isKeepAllRuns`, `isMatchWaferXY`, `getResultMode`, `isExcludeAborted`, `_hasResultFilter`, `_dutBadgeCounts`, `_syncDutSelectionWidgets`, `_updateExcludedDutsBadge`, `_buildExcludedDutsTooltip`, `_updateSectionCounts`, `_retranslateFiltersPanel`, `_updateSearchCount`, `_focusTestSearch`, `toggleSite`, `toggleHeads`, `getCheckedHeads`, `getCheckedSites`, `getSelectedTests`, `refreshTestList`, `_sortedTestList`, `refreshCorrelationCombo`, `_buildCorrelationPickerUI`, `_setCorrelationTabVisible`, `_onCorrelationPickerChanged`.

- [ ] **Step 1:** extend the pin test (`issubclass(MyWindow, FiltersPanelMixin)` + `"def refreshFileCheckbox(self)"`, `"def _updateSectionCounts(self)"`, `"def getSelectedTests(self)"` all absent from `_main_source()`); also pin `SEARCH_FOCUS_SHORTCUT`: `_focusTestSearch` reads it, so MOVE the constant into `deps/panel/filters_panel.py` and re-import it in `STDF-Viewer.py` (`from deps.panel.filters_panel import SEARCH_FOCUS_SHORTCUT`) so `mod.SEARCH_FOCUS_SHORTCUT` keeps resolving for `test_ctrl_f_*`.
- [ ] **Step 2:** run → FAIL.
- [ ] **Step 3:** create `deps/panel/filters_panel.py` (verbatim moves; `Tab`/`tab` enum, `deps.temperature`/`deps.dut_supersede` names per pyflakes; `CHECKBOX_PER_ROW`/`MAX_VISIBLE_FILE_ROWS` stay `MyWindow` class constants, read via `self`).
- [ ] **Step 4:** `import deps.panel` clean; **full suite green**; ruff clean; pylint zero-new (R0904 lands on this file — covered by its pragma).
- [ ] **Step 5:** `git commit -m "refactor(ui): FiltersPanelMixin — the window split is done (issue #81)"`

---

### Final state check (part of Task 7's Step 4, not a separate task)

`STDF-Viewer.py` ≈ 710 lines: module init, `signals4MainUI`, `StdfApplication`, `MyWindow(FiltersPanelMixin, ChartsTabsMixin, StatsPanelMixin, DataTablesMixin, DutSelectionMixin, LoaderMixin, ReportingMixin)` with `__init__` + class constants + menu/dialog handlers + `closeEvent`, `run()`. All seven mixins ≤ ~770 lines. `tests/test_window_split.py` pins every mixin subclass relationship and every moved `def`'s absence from the entry file.
