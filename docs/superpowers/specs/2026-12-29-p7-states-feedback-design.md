# P7 · States & feedback — design (issue #71)

Date: 2026-12-29
Status: approved in brainstorm (mockup + scope agreed in chat, items 1 + 3 + 4; item 2 deferred)
Branch: `feat/ui-p7-states-feedback`
Mockup: approved 2026-12-29 (visual companion; rendered with the tokens below)

## Intent and why

Four gaps decide whether the app feels "finished": a glare-white blank chart
field, a status bar that empties after transient messages, a bare percentage
strip during loads. This issue ships three of the four P7 items. Item 2
(visible keyboard focus rings) is **explicitly deferred** to the PySide6
migration — Qt 5.15 QSS has no per-row `:focus` for item views, and the user
ruled 2026-12-29: "we will implement 2 later if PySide6 replace PyQt5".

Line references in the original issue have drifted; this document pins the
post-split locations (window split #81/#85, stats table #87).

## Goals

1. **Empty chart state** — a themed empty-state widget replaces the blank
   chart field, with two distinct messages, in both themes.
2. **Persistent status bar** — permanent context (load state, counts,
   current selection, last render time) that transient messages never blank.
3. **Loading feedback** — the load progress becomes a labelled chip; the
   shipped action-gating gets a regression test.

## Non-goals

- **No focus rings** (item 2) — deferred to PySide6; do not touch `:focus`
  QSS beyond what exists.
- **No per-file progress index** ("File 1 of 3") — the rust reader
  (`StdLoader` line 239) hands the whole `stdPaths` batch to one parse call
  and emits a single 0–10000 `progressBarSignal` stream; there are no
  file-boundary events across the FFI. Building those is a rust-side project
  of its own. If it's ever wanted it becomes a separate issue.
- **No new chart-internal empty branches** — the `sitesData` skip branches
  ([ChartWidgets.py:1270](/deps/ChartWidgets.py) TrendChart.draw,
  `:1544` HistoChart.draw) stay as math guards; the empty state renders at
  the *layout* level.
- No wafer/Bin-specific artwork; they reuse the same widget.

## Anti-goals (failure modes)

- A "persistent" zone that blanks out when a transient message times out —
  that's the bug being fixed.
- An empty state that appears while charts are still being built (must wait
  for the build batch to finish empty).
- Breaking export/report rendering: `genPlot` is shared with `deps/reporting.py`;
  the reporting path must never render the empty-state widget.

## Part 1 — empty chart state

**Widget.** New `ChartEmptyState(QtWidgets.QWidget)` in `deps/ui/` (CI lints
`deps/ui`; `deps/panel` is not linted in CI). Contents, top to bottom:

- Ghost trend glyph: QPainter polyline (5-point zigzag, round caps/joins) in
  theme `LIGHT`/`MID` tones at reduced opacity, with two small accent dots on
  the high points. No image assets.
- Title label (theme text color, ~15px semibold).
- Hint label (theme `PLACEHOLDER` color, ~12.5px); rich text so the shortcut
  can render as a small kbd chip.

Palette-driven only — no literal dark colors — so both themes work without
theme-specific code. Re-render/palette-change must be handled like the other
theme-aware widgets do (the #70 pattern re-renders on theme events).

**Copy** (approved verbatim in the mockup):

| Case | Title | Hint |
|---|---|---|
| No test selected (Trend/Histo/Correlate) | Select a test to plot | Pick a test in the Filters panel or press `Ctrl+Shift+F` to show it |
| Tests selected, zero valid charts | No data for this selection | Adjust the file, site or temperature filters, or pick another test |
| Wafer tab, no wafer selected | Select a wafer to plot | Pick a wafer in the list above |

Shortcut display: use the same rendering rule as `workspace.py`'s
`_shortcut_label` (⌘⇧F on macOS, Ctrl+Shift+F elsewhere). The issue's
`Cmd+F` copy was wrong — no such shortcut exists; this is the real one.

**Hook.** `updateTabContent` ([deps/panel/charts_tabs.py:406]) after
`clearCurrentTab`, and `_finishChartBuild` / `_startChartBuild` with an empty
queue: when a build batch finishes and **zero charts** were added to the
layout, put one `ChartEmptyState` into the tab layout. Message selection:

- `selTests` empty (or no wafer on Wafer tab) → message A;
- else → message B.

Correlate with no B test picked falls under message B (a "Pick a B test"
variant is a permitted builder refinement, same widget).

The widget is added/removed by the same layout lifecycle as charts
(`clearCurrentTab` clears it; `_addChartToLayout`-equivalent adds it).

**Both funnel cases** land in the same hook: `genPlot` already returns `None`
for fully-empty data (`validData` false), so "no test selected" and
"selection yields nothing" are indistinguishable at the layout level except
via `selTests` — which decides the message.

## Part 3 — persistent status bar

**Geometry ruling (builder-check round 1, resolved 2026-12-29 — author's
call).** Qt 5.15's `QStatusBar` right-clusters every permanent widget and
draws the transient message only in the strip left of the first permanent
widget — the mockup's `[left zone] [transient] [right zone]` order is not
achievable with plain `insertPermanentWidget`. Chosen design, preserving the
approved mockup:

- `P7StatusBar(QStatusBar)` installed via `setStatusBar` after `setupUi`
  (runtime composition; the generated form stays untouched). Its **only**
  override is `showMessage(text, timeout)` / `clearMessage()`: route the
  text into a dedicated middle label and replicate the native timeout
  semantics (0 = sticky, else `QTimer.singleShot`). Every existing caller
  (`updateStatus`, `updateLoadStatus`, `pollIndexStatus`, anything else on
  `statusBar()`) keeps working with zero call-site changes; loader.py needs
  no message-path edits.
- One full-width composite permanent widget (permanent index 0, expanding
  size policy) hosting, left to right: the left zone, an elastic gap holding
  the transient label, and the right zone. The form's `loaderProgress` and
  `stopLoadButton` stay as ordinary permanent widgets to its right, so the
  strip reads `[composite … chip][stop]`. Because the composite starts at
  x=0, the native message rect is empty — no double-drawn text.
- Timeout/behaviour parity (transient appears, times out, disappears; sticky
  when duration 0) is covered by an offscreen test against `P7StatusBar`.

The composite widget and the two runtime-built zones (the generated form
`deps/ui/forms/stdfViewer_MainWindows.py` stays untouched per fork
convention; build these in the window setup code and insert them into the
existing `statusbar`):

**Left zone**:

- Load-state dot, 9px circle: gray `#7C8797` (no database) / amber `#FFA04D`
  (loading, subtle glow) / green `#3FB950` (ready, subtle glow).
- Counts: `N files loaded · M tests · K sites` (numbers emphasized).
  Sources: `fileMetaData` (updated by `updateFileHeader`,
  [deps/panel/data_tables.py:209]) plus the data interface's test/site
  totals — same numbers the File Info header shows. Before any load: gray
  dot + "No files loaded".
- Refresh where `updateFileHeader` already runs and at load start/end
  (`onLoadState` transitions).

**Right zone** (inside the composite, so the visual order is
`[left zone] [transient label] [right zone] [loaderProgress] [stopLoadButton]`):

- Selection pill: `Selected: 1136 · sim3_ref` (test number + file/test-name
  scope, elided when long); `Selected: N tests` when several; `No selection`
  when empty. Fed from the active tab's selected test(s) — the same tuples
  `updateTabContent` already reads via `getSelectedTests()`.
- Render time: `Render 0.42 s`, measured around the chart-build batch
  (`_startChartBuild` → `_finishChartBuild`, `time.perf_counter`), hidden
  until the first finished build; replaced (not accumulated) on each build.

Transient messages keep their exact current behaviour
(`updateStatus`/`updateLoadStatus` in [deps/loader.py:151–169]) — permanent
widgets never blank out; messages appear in the gap between zones.

Both themes: zones use palette roles (`Window`, `Text`, `PlaceholderText`,
`Mid`) plus the existing `ACCENT`/chip conventions; no literal theme
branches.

## Part 4 — loading feedback (the delta only)

`onLoadState` ([deps/loader.py]) has disabled `actionOpen`, `actionMerge`,
`actionFailMarker`, `actionExport`, `actionLoad_Session`,
`actionSave_Session` during parse since f5fc474 (2026-10-03) — pre-dating
this issue. Tab gating was already there. **No new gating logic.** Pin it:

- Regression test: during a simulated load, the six actions are disabled,
  `stopLoadButton` enabled; on completion/failure all re-enable.
  **Test-fidelity ruling (builder-check round 1, author's call):** the test
  applies the *real generated form* — `Ui_MainWindow.setupUi(bare_window)`
  offscreen — and binds the real `onLoadState` onto a small holder that
  stubs only window state (`_cancelChartBuild`, flags), the suite's first
  use of the actual form. This catches form-level renames that the
  fake-`ui` `SimpleNamespace` pattern cannot. No full `MyWindow` fixture is
  in scope (its `__init__` pulls fonts, workspace docks and
  `restorePreviousSession()` side effects — a separate effort if ever
  wanted).

**The chip** — restyle the existing `loaderProgress` (250px bare
`QProgressBar`, currently format `%.2f%%`) into a chip:

- **Ownership seam ruling (builder-check round 1, author's call):** the chip
  lives in `deps/ui` (CI-linted) as a container that *rebinds*
  `self.ui.loaderProgress` at window setup — it keeps the attribute name and
  implements the existing protocol (`setValue` 0–10000, `show`/`hide`,
  `setFormat` accepted as a no-op) so all six current call sites
  (`loader.py` 146/204–206/278–279, `charts_tabs.py` 60/81/89–90/146)
  keep working untouched. Phase labels go through one explicit
  `set_phase(label)` API: `loader.py` sets `Loading N files…` / the single
  file basename at load start; `charts_tabs._startChartBuild` sets
  `Building charts…`. That is a small addition to both mixins — the earlier
  "keeps `_updateChartBuildProgress` unchanged" wording is hereby relaxed to
  "unchanged except one `set_phase` call".

- Rounded pill (radius ~12, `Button` background, `Mid` border) wrapping the
  phase label + a slim progress track (accent `ACCENT` fill on `Dark`-token
  track) + percentage.
- Label per phase:
  - parse: `Loading 3 files… 64%` (count from the load batch size) or
    `Loading sim3.stdf… 64%` for a single file (basename only);
  - chart build: `Building charts… 7/12` (from `_chartBuildBuilt/_chartBuildTotal`).
- `stopLoadButton` stays as-is (prominent, red square icon).

## Constraints

- **PyQt5 / Qt 5.15** — no Qt6-only APIs; enum naming per repo gotcha
  (Qt5 names; astroid-blind E1101s get targeted inline disables).
- Generated forms stay untouched; runtime composition only.
- CI lint covers `deps/ui` but **not** `deps/panel` — run ruff/pylint
  locally on `deps/panel/charts_tabs.py` changes and diff findings against
  the pre-task baseline.
- Tests: offscreen-QApplication pattern of the existing suite (1572 passing
  on main at time of writing); QSS claims get a render probe if any doubt.
- `QApplication.processEvents()` hazards: new code must not add re-entrancy
  (issue #43 is the standing cleanup, not this issue's job).

## What's left to the builder

- Exact permanent-widget index arithmetic and status-bar layout probes
  (within the composite ruling above).
- Pill/chip sizing, eliding rules, and font choices within the approved look.
- Correlate no-B copy variant (optional refinement).
- Test decomposition beyond the form-real gating test ruled above (the
  `P7StatusBar` timeout-parity test, empty-state message-selection tests,
  chip label tests — all offscreen).
- The `ChartEmptyState` painter specifics (stroke widths, dot radii) within
  the approved proportions.
- Counting "charts added to the layout" vs `_chartBuildBuilt` at
  `_finishChartBuild`; render-time display for Stop-cancelled batches.

## Acceptance criteria (from issue #71, minus item 2)

- [ ] Empty state shows in the chart area when no test is selected, and when
      a selection yields no data — in both themes.
- [ ] Status bar always shows file/test/site counts, current selection and
      last render time; transient messages still appear and never blank the
      permanent zones.
- [ ] During load: non-essential actions disabled + labelled chip + Stop
      active; actions re-enable on completion/failure (pinned by test).
- [ ] Chip shows phase-aware labels (files / charts) in both themes.
