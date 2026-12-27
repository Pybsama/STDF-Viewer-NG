# STDF-Viewer window split — design

Date: 2026-12-28
Status: approved direction (user opted out of brainstorming questions; the
shape and migration order below are the controller's calls, marked as such;
revised 2026-12-28 per user goal "intuitive tree" — the tree mirrors the
app's visible panels)

## Intent and why

`STDF-Viewer.py` is 3,542 lines and almost all of it is one God class:
`MyWindow` holds **3,230 lines across 135 methods** (plus `StdfApplication`
72/5, `signals4MainUI` 9/0, one 26-line module function). Every update — the
issue-#69 filters work, the exclusion pipeline, the badge additions — lands in
that one class, making changes hard to place, diffs huge, and unrelated
features collide in the same file.

This refactor splits the window into a **composition of single-responsibility
mixin classes** so that the file tree mirrors what you see in the app:

- one module per user-visible panel/tab group under `deps/panel/`;
- the non-panel engines (load pipeline, exporter bridges, exclusion pipeline)
  stay flat in `deps/` next to the existing domain modules;
- `MyWindow` remains importable from `STDF-Viewer.py` exactly as today, so
  the 1,486-test suite, the `main_window_module` fixture, and every external
  reference keep working untouched;
- the migration is incremental — one mixin per PR, suite green at every step —
  and can stop after any step with the codebase still better than before.

## Goals

- `STDF-Viewer.py` shrinks to the entry-point surface (~550 lines: module
  init, `signals4MainUI`, `StdfApplication`, `main()`, the `MyWindow`
  composition header, `MyWindow.__init__`, the menu/dialog action handlers,
  `closeEvent`).
- Every `MyWindow` method lands in exactly one mixin, by domain, verbatim —
  no signature or behavior changes in this refactor.
- The tree answers "where does X live?" the way a user names things:
  Test Statistics → `deps/panel/stats_panel.py`, the Filters dock →
  `deps/panel/filters_panel.py`, the chart tabs → `deps/panel/charts_tabs.py`.
- Each new file stays under its line budget (~700 max).
- Full suite green after every migration step.

## Non-goals

- No behavior changes, no renames of public/private methods, no signature
  changes, no signal rewiring.
- No extraction of additional pure logic beyond what already lives in
  `deps/temperature.py`, `deps/dut_supersede.py`, `deps/correlation.py`,
  `deps/workspace.py`, `deps/ChartWidgets.py` — those stay as they are.
- No `genPlot`/`onSelect`/`updateStatTableContent` *slimming* in this refactor
  (they move verbatim; their decomposition is a named follow-up pass, see
  "What's left to the builder").
- No test rewrites: the suite runs unchanged. New tests only for the
  composition itself (see Constraints).

## Anti-goals (failure modes)

- A cosmetic split that keeps cross-mixin private calls everywhere — mixins
  reaching into each other's concerns is the God class wearing seven hats.
- A big-bang rewrite in one commit — regression risk with no bisect point.
- Textbook-SOLID purity (controller objects, explicit state passing) at the
  cost of rewiring ~135 methods' `self.ui` / `self.data_interface` touches —
  churn without a payoff the user asked for.

## Constraints

1. **Import contract**: `tests/conftest.py::main_window_module` loads
   `STDF-Viewer.py` via `importlib` and resolves `module.MyWindow`. The
   composition must keep `MyWindow` defined in `STDF-Viewer.py`.
2. **CI lint scope**: CI runs ruff on `deps/exporter deps/ui` and pylint on
   `deps/exporter` only. New `deps/panel/**` files are NOT CI-covered — the
   local gates (full suite + `ruff check deps STDF-Viewer.py tests` + pylint
   on touched files) are the discipline, per the established repo convention.
   **Pylint bar for the moved files (USER RULING 2026-12-28, scoped policy
   block):** pyproject.toml gains a dated, panel-scoped pylint block disabling
   the checks the verbatim move carries by design — `R0904`/`R0912`/`R0915`
   (MyWindow's structural DNA: 22 public methods on the Filters mixin, the
   70+-statement giants) and `C0116` (the moved methods pre-date docstrings) —
   scoped to the mixin files only, with a comment naming the follow-up
   decomposition pass as the block's expiry reason. The gate for every split
   PR is then **zero-new findings beyond that block**, with astroid-blind
   E1101s handled by targeted inline disables (repo precedent, never blanket).
   A global disable is forbidden — the shared config also backs the CI
   10.0-score gate on `deps/exporter`.
3. **Packaging**: Briefcase `sources = ["stdf_viewer", "STDF-Viewer.py",
   "deps", "fonts"]` — a new `deps/panel/` subpackage ships automatically
   (precedent: `deps/exporter/`).
4. **Verbatim moves**: methods move with their bodies byte-identical (comments
   may be adjusted only where they reference the old file layout, and each
   such touch-up is noted in the PR description).
5. **Qt5**: no framework change, flat enum names, PyQt5 idioms.
6. **Branch discipline**: one mixin per PR, merge order = migration order;
   never push; the user merges.

## The decided how (controller's calls)

### Shape: mixins, not free functions or controllers

Three shapes existed: domain mixins, free functions taking `(ui, di)`
explicitly, or per-domain controller objects. **Mixins** win for this
codebase:

- methods move verbatim; `self` stays `self`; zero rewiring of ~135 methods'
  attribute touches;
- `MyWindow(...mixins...)` keeps one construction path — only
  `MyWindow.__init__` sets state; mixins define methods, never `__init__`,
  never `super().__init__`;
- incremental: each mixin is an independent, revertible PR;
- honest limits, stated: the mixin still shares state through `self` — this is
  single-responsibility *files* with enforced boundaries, not textbook SOLID.
  Pure logic continues its existing migration outward into `deps/` domain
  modules as separate follow-ups (the #69-era pattern).

### Taxonomy: `panel/` for the visible surfaces, flat `deps/` for engines

The tree mirrors the app (user goal, 2026-12-28): every module under
`deps/panel/` corresponds to something you can point at on screen; the three
cross-panel engines stay flat in `deps/` beside the existing domain modules
(`temperature.py`, `dut_supersede.py`, `correlation.py`, `workspace.py`).

Where today's pieces live (the answer to "where is Test Statistics?"):
- the Test Statistics **dock shell** (dock widget, menu action, default
  height) is already its own thing: `deps/workspace.py` builds both docks;
- the panel's **content** is the 144-line `updateStatTableContent` (+ the
  fail-coloring helpers) — currently buried in `MyWindow`; it gets its own
  `deps/panel/stats_panel.py`.

### Target tree (line counts MEASURED from method spans — informational, not gates)

The assignment list below is the binding spec; the counts are what the verbatim
moves actually add up to (imports/docstrings on top). Do NOT compact bodies or
re-split mixins to hit a number — that would violate the verbatim constraint.

```
STDF-Viewer.py                    ~710  entry: signals4MainUI, StdfApplication,
                                        main(); MyWindow (defined HERE — source
                                        pins) + __init__ (211) + class
                                        constants + menu/dialog action handlers
                                        (openNewFile, onMerge, onLoadSession,
                                        onSaveSession, onFailMarker,
                                        onExportReport, onSettings, onAbout,
                                        onAddFont, onToXLSX, onExit,
                                        checkNewVersion, showDebugPanel,
                                        changeLanguage, getDataInterface,
                                        bringGuiToFront, enableDragDrop,
                                        updateIcons, closeEvent) + run()
deps/
    panel/
        __init__.py               ~20   exports the seven mixins (MyWindow
                                        lives in STDF-Viewer.py — source pins)
        filters_panel.py          ~763  Filters dock: sections, badges, All
                                        rows, search, refresh*Checkbox,
                                        correlation picker, panel retranslate,
                                        getSelectedTests
        stats_panel.py            ~200  Test Statistics dock content:
                                        updateStatTableContent + fail
                                        coloring (isTestFail, clearTestItemBG)
        charts_tabs.py            ~400  the chart tabs: genPlot, chart-build
                                        queue (_start/_slice/_stop…),
                                        updateTabContent, clearCurrentTab,
                                        clearAllContents, onSelect
                                        orchestrator
        data_tables.py            ~510  the tab tables: init_DataTable, datalog
                                        + DUT summary + GDR/DTR + file-info
                                        population, onReadDutData_* family,
                                        onFetchAllRows, onPartIdTempRegexChanged,
                                        _readWaferIndexMap
    loader.py                     ~308  LoaderMixin — updateData pipeline,
                                        loader thread/status polling, abandoned
                                        loads, clear* helpers
    reporting.py                  ~337  ReportingMixin — every get*ForReport /
                                        _export* bridge feeding deps/exporter/
    dut_selection.py              ~130  DutSelectionMixin — manual exclusions,
                                        _active*Exclusion pipeline, reset
    (existing domain modules unchanged)
```

**Composition — DECIDED, not free:** `MyWindow` is defined **directly in
`STDF-Viewer.py`**; `deps/panel/__init__.py` exports only the mixins. Reason:
`tests/test_workspace.py::TestMainWindowWiring` reads `STDF-Viewer.py` source
text and pins the `__init__` / `changeLanguage` / `onExit` bodies and their
internal ordering, and `tests/test_report_dialog_layout.py` extracts
`CHECKBOX_PER_ROW` from the same source — so `__init__`, the class constants
(`CHECKBOX_PER_ROW`, `MAX_VISIBLE_FILE_ROWS`, `CHART_BUILD_SLICE_MS`), and the
relative order of `__init__ → checkNewVersion`, `changeLanguage → openNewFile`,
`onExit → getDataInterface` are pinned in the entry file. Constraint 1's
fixture contract is joined by these source-text pins.

### Method → mixin assignment (complete)

**FiltersPanel** (`deps/panel/filters_panel.py`, issue-#69 surface):
`init_TestList`, `connectCheckbox`, `_buildFileSelectionScrollUI`,
`refreshFileCheckbox`, `_applyFilesPreferredHeight`,
`_onFilesSectionCollapsed`, `_buildTemperatureSelectionUI`,
`refreshTemperatureCheckbox`, `getCheckedTemperatures`,
`_hasTemperatureFilter`, `refreshSiteCheckbox`, `refreshHeadCheckbox`,
`getCheckedFiles`, `refreshWaferList`, `updateModelContent`,
`getSupersedeMode`, `isLatestOnly`, `isKeepAllRuns`, `isMatchWaferXY`,
`getResultMode`, `isExcludeAborted`, `_hasResultFilter`, `_dutBadgeCounts`,
`_syncDutSelectionWidgets`, `_updateExcludedDutsBadge`,
`_buildExcludedDutsTooltip`, `_updateSectionCounts`,
`_retranslateFiltersPanel`, `_updateSearchCount`, `_focusTestSearch`,
`toggleSite`, `toggleHeads`, `getCheckedHeads`, `getCheckedSites`,
`getSelectedTests`, `refreshTestList`, `_sortedTestList`,
`refreshCorrelationCombo`, `_buildCorrelationPickerUI`,
`_setCorrelationTabVisible`, `_onCorrelationPickerChanged`.
(`getSelectedTests` reads the test-list selection widget and sits beside
`refreshTestList`/`_sortedTestList`; its four callers are ChartsTabs methods,
grandfathered as pre-split `MyWindow`-owned calls under the guardrails.)

**StatsPanel** (`deps/panel/stats_panel.py`, the Test Statistics dock
content): `updateStatTableContent`, `isTestFail`, `clearTestItemBG`.

**ChartsTabs** (`deps/panel/charts_tabs.py`): `_cancelChartBuild`,
`_startChartBuild`, `_updateChartBuildProgress`, `_addChartToLayout`,
`_chartBuildSlice`, `_finishChartBuild`, `_stopChartBuild`, `genPlot`,
`updateTabContent`, `onSelect`, `clearCurrentTab`, `clearAllContents`.

**DataTables** (`deps/panel/data_tables.py`): `init_DataTable`,
`showDutDataTable`, `onReadDutData_DS`, `onReadDutData_TS`,
`onReadDutData_TrendHisto`, `onReadDutData_Bin`, `onReadDutData_Wafer`,
`onFetchAllRows`, `updateFileHeader`, `showEarlyFileInfo`,
`applyFileInfoRows`, `updateDutSummaryTable`, `_resolveDutTemperatureFor`,
`onPartIdTempRegexChanged`, `updateGDR_DTR_Table`, `updateTestDataTable`,
`_readWaferIndexMap`.

**Loader** (`deps/loader.py`): `callFileLoader`, `restorePreviousSession`,
`loadDatabase`, `updateData`, `updateStatus`, `updateLoadStatus`,
`startIndexStatusPolling`, `pollIndexStatus`, `onLoaderFinished`,
`onLoaderProgress`, `onTerminateLoad`, `onLoadState`, `markAbandoned`,
`onLoadEnd`, `clearAbandonedLoad`, `onException`.

**Reporting** (`deps/reporting.py`, every exporter bridge in one file):
`_exportLatestExclusion`, `_exportResultExclusion`, `_exportResultMode`,
`_exportFilterExclusion`, `_exportTemperatureExclusion`,
`getTemperatureSelectionForReport`, `_exportKeepAll`,
`getFileInfoForReport`, `getDUTSummaryForReport`, `getDutInfoForReport`,
`getFileDatesForReport`, `getDatalogForReport`, `getImageBytesForReport`,
`getTestStatisticForReport`. (The three exclusion bridges
`_exportDutExclusion`/`_exportManualExclusions`/`getManualExclusionsForReport`
also live here; they read DutSelection state through `self`, which is fine.)

**DutSelection** (`deps/dut_selection.py`, exclusion state + actions):
`_selectedDutSummaryPairs`, `onExcludeDut_DS`, `addManualDutExclusions`,
`onExcludeDuts_TrendHisto`, `onExcludeDuts_Wafer`, `onResetExcludedDuts`,
`_activeDutExclusion`, `_activeResultExclusion`, `_activeManualExclusion`.

### Migration order (one mixin per PR, leaves first)

1. `reporting.py` (the exporter bridges are leaves — lowest risk)
2. `loader.py`
3. `data_tables.py`
4. `stats_panel.py` (the user-named panel — lands early, it's a leaf)
5. `charts_tabs.py` (genPlot + onSelect move here)
6. `dut_selection.py`
7. `filters_panel.py` (the most connected surface, moves last)

Each PR: move methods verbatim → compose → full suite + ruff + pylint local
gates → merge. Any PR can be the last one; the codebase is better after each.

### Guardrails (keep the boundaries real)

- A mixin may touch only `self.ui`, `self.data_interface`, loader state
  attributes, and `MyWindow.__init__`-set attributes. No calls INTO another
  mixin's domain-specific helpers except through methods `MyWindow` has owned
  since before the split (e.g. `onSelect` may call `_activeDutExclusion`).
- New logic goes into `deps/` domain modules as free functions/classes; a
  mixin method is a thin adapter that reads UI state, calls `deps/`, applies
  results to UI. Never grow a mixin with business logic.
- The two/three giant methods (`genPlot` 187, `updateStatTableContent` 144,
  `onSelect` 118) move verbatim now; their decomposition into `deps/`
  functions is a NAMED FOLLOW-UP refactor, not part of this one.

## What's left to the builder

- The composition-note choice (see the tree section).
- Import hygiene inside `deps/panel/` (each mixin imports only `deps/`
  modules and Qt — no mixin imports another mixin).
- Docstring/comment touch-ups where they reference the old file layout
  (each noted in the PR description, per Constraint 4).
- Anything method-placement-ambiguous not covered by the assignment list
  (the list is complete; if a method seems to fit two mixins, the list wins).
