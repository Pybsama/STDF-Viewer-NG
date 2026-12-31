# P7 States & Feedback Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship issue #71 items 1+3+4 — themed empty chart state, persistent status bar zones, labelled load-progress chip — on `feat/ui-p7-states-feedback`.

**Architecture:** Two new focused modules in `deps/ui` (CI-linted): `chart_empty_state.py` (painter widget) and `status_zone.py` (`LoadChip` facade, `StatusContextZone` composite, `P7StatusBar`, and one `install_status_feedback(window)` installer). The mixins already own the state (`loader.py`, `charts_tabs.py`, `data_tables.py`) and get small `getattr(self, "statusZone", None)`-guarded calls into the zone, matching the defensive convention at `charts_tabs.py:51`. The generated form is never edited; `install_status_feedback` swaps the status bar at runtime and re-binds `self.ui.loaderProgress` to the chip facade.

**Tech Stack:** PyQt5 / Qt 5.15, pyqtgraph (untouched), pytest offscreen (`QT_QPA_PLATFORM=offscreen` in `tests/conftest.py`), ruff + pylint.

**Spec:** `docs/superpowers/specs/2026-12-29-p7-states-feedback-design.md`

## Global Constraints

- PyQt5/Qt 5.15 only; Qt5 enum names (`Qt.AlignmentFlag.AlignCenter`, not Qt6 styles); astroid-blind E1101s get targeted inline `# pylint: disable=...` + a comment (repo gotcha).
- Generated form `deps/ui/forms/stdfViewer_MainWindows.py` stays untouched.
- No focus-ring work (item 2 deferred to PySide6). No `:focus` QSS changes.
- No per-file progress index; no rust/FFI changes.
- Copy is verbatim from the spec's Part 1 table (titles: "Select a test to plot", "No data for this selection", "Select a wafer to plot"; hints likewise). Shortcut shows via the `workspace.py:_shortcut_label` convention (⌘⇧F on macOS).
- Palette-driven colors only in the new widgets (`self.palette()` at paint time, `palette(...)` refs in QSS) — no literal theme branches; `theme.apply_theme` re-polishes automatically (`deps/theme.py:373-406`).
- Accent tokens: `ACCENT = "#009DEB"`, dot colors gray `#7C8797` / amber `#FFA04D` / green `#3FB950` (constants imported from/defined alongside `deps/theme.py`).
- All new mixin→zone calls use `getattr(self, "statusZone", None)` / `getattrsetter` guards so the existing holder-based tests keep passing.
- Lint locally even where CI covers it: `python -m ruff check <files>` and `python -m pylint <files>`; for `deps/panel` + root files CI has no lint (repo gotcha). Diff pylint findings against `git stash` baseline for pre-existing E1101s.
- Full suite must stay green: `python -m pytest tests/ -x -q` (1572 passing on main at plan time).
- Commit style: `feat(ui): ... (issue #71)` / `test(ui): ...` / `docs(changelog): ...`.

## Review Focus

1. **Old status bar deletion order** — replacing the form's status bar deletes its children (`loaderProgress`, `stopLoadButton`); `stopLoadButton` must be re-parented away (`setParent(None)`) *before* `setStatusBar(new)` or `STDF-Viewer.py:437` crashes on a dead widget. Pinned in Task 5 (installer test asserts `stopLoadButton.parentWidget() is` the new bar and the button still works).
2. **Transient/timeout parity** — a load's status message must appear between the zones, time out, and leave the permanent zones untouched; duration 0 must stay sticky. Pinned in Task 4 (`QTest.qWait` timeout + sticky tests).
3. **Stop-cancelled build with zero charts** — Stop during a 0-built batch must not leave a stale/empty state or crash; render label keeps its previous value. Pinned in Task 7 (cancel test).
4. **Long content** — a 60-char test name in the pill and a 40-file load must elide/fit without blowing the bar height. Pinned in Task 4 (elide test with maximum-length strings).
5. **No database / disconnected** — every zone refresh with `data_interface is None` or `dbConnected` false must show the gray "No files loaded" state, never crash. Pinned in Task 6/7 (None-interface calls).

---

### Task 1: `ChartEmptyState` widget

**Files:**
- Create: `deps/ui/chart_empty_state.py`
- Test: `tests/test_p7_chart_empty_state.py`

**Interfaces:**
- Consumes: `deps/theme.py` palette helpers only.
- Produces: `ChartEmptyState(QtWidgets.QWidget)` with `__init__(self, title: str, hint: str = "", parent=None)`; `setTitle(str)`, `setHint(str)` (hint is rich text; it may embed a kbd-chip `<span>`). Paints a ghost trend polyline (QPainterPath, round caps, theme `palettePlaceholderText`-derived gray, two `ACCENT` dots) centered above the labels.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_p7_chart_empty_state.py
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import pytest
from PyQt5 import QtWidgets
from deps.theme import build_dark_palette, build_light_palette
from deps.ui.chart_empty_state import ChartEmptyState

@pytest.fixture(scope="module")
def qapp():
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    return app

def test_texts_and_api(qapp):
    w = ChartEmptyState("Select a test to plot", "Pick a test in the Filters panel")
    assert w.title() == "Select a test to plot"
    assert w.hint() == "Pick a test in the Filters panel"
    w.setTitle("No data for this selection"); w.setHint("Adjust the filters")
    assert w.title() == "No data for this selection"

def test_paints_nonblank_in_both_palettes(qapp):
    for pal in (build_dark_palette(), build_light_palette()):
        w = ChartEmptyState("Select a test to plot", "hint")
        w.setPalette(pal); w.resize(400, 240)
        img = w.grab().toImage()
        assert img.pixelColor(200, 120) != img.pixelColor(0, 0) or img.pixelColor(200, 118) != img.pixelColor(200, 122)
```

(Second assertion: the center region is not uniform — the glyph/labels painted. Adjust probe points if the frame template centers differently; the intent is "grab is not a solid rectangle".)

- [ ] **Step 2: Run to verify failure** — `python -m pytest tests/test_p7_chart_empty_state.py -v` → ModuleNotFoundError.
- [ ] **Step 3: Implement `ChartEmptyState`** — labels are `QLabel`s in a centered `QVBoxLayout`; the glyph is `paintEvent` above them. Title: ~15px semibold, `palette(Text)`; hint: ~12.5px, `palette(PlaceholderText)`, `setTextFormat(Qt.RichText)`.
- [ ] **Step 4: Run to verify pass** — same command → PASS.
- [ ] **Step 5: Lint** — `python -m ruff check deps/ui/chart_empty_state.py && python -m pylint deps/ui/chart_empty_state.py` (CI covers deps/ui; fix new findings).
- [ ] **Step 6: Commit** — `git add deps/ui/chart_empty_state.py tests/test_p7_chart_empty_state.py && git commit -m "feat(ui): ChartEmptyState widget — ghost trend glyph + title/hint, palette-driven (issue #71)"`

### Task 2: Empty-state hook in `charts_tabs.py`

**Files:**
- Modify: `deps/panel/charts_tabs.py` (`_startChartBuild` :63-72 early path, `_finishChartBuild` :134-147)
- Test: `tests/test_p7_chart_empty_state.py` (append)

**Interfaces:**
- Consumes: Task 1 `ChartEmptyState(title, hint)`.
- Produces: `ChartsTabsMixin._emptyStateMessage(tabType, selTests: list) -> tuple[str, str]` — returns the spec's Part-1 rows: `(A-title, A-hint)` when `selTests` empty (`"Select a wafer to plot"` variant when `tabType == tab.Wafer`), `(B-title, B-hint)` otherwise; and the invariant "a finished build with an empty tab layout shows exactly one `ChartEmptyState`".

- [ ] **Step 1: Write failing holder tests** — copy the `_holder` pattern from `tests/test_chart_build_batching.py:31-90` (real mixin methods via `MethodType`, fake `ui`, `tab_dict` of real QVBoxLayouts):

```python
def test_no_selection_shows_message_a(holder_module):
    holder = _holder(...)  # getSelectedTests -> []
    holder.updateTabContent()
    w = _only_widget(holder.tab_dict[tab.Trend]["layout"])
    assert isinstance(w, ChartEmptyState) and w.title() == "Select a test to plot"

def test_invalid_selection_shows_message_b(...):
    # getSelectedTests -> [(1,0,"T1")], genPlot returns None
    ... assert w.title() == "No data for this selection"

def test_valid_chart_shows_no_empty_state(...):
    # genPlot returns a real QGraphicsView
    ... assert not any(isinstance(it, ChartEmptyState) for it in layout widgets)

def test_wafer_variant(...):  # tab.Wafer, tests [] -> "Select a wafer to plot"
```

- [ ] **Step 2: Run → fail** (`AssertionError`/layout empty).
- [ ] **Step 3: Implement** — `_emptyStateMessage` per above; the generic hint embeds the real shortcut via `from deps.workspace import FILTERS_SHORTCUT` + `_shortcut_label(FILTERS_SHORTCUT)` (⌘⇧F on macOS, per the spec copy table); in `_startChartBuild`'s `if not items:` branch (before the Correlate stats publish `return`), and in `_finishChartBuild` when the captured layout's `count() == 0`, insert one `ChartEmptyState(*self._emptyStateMessage(ctx-tabType, selTests-from-ctx-or-arg))` into that layout. `_finishChartBuild` must capture `layout = self._chartBuildLayout` before line 138 clears it (same pattern as `finishedCtx`). `clearCurrentTab` already deletes it on the next refresh — no new teardown.
- [ ] **Step 4: Run → pass**, then `python -m pytest tests/test_chart_build_batching.py -q` → still green (holders there have no `statusZone` — the new code paths must not require it).
- [ ] **Step 5: Lint deps/panel locally** — `python -m ruff check deps/panel/charts_tabs.py && python -m pylint deps/panel/charts_tabs.py` (CI does NOT lint deps/panel — repo gotcha; diff findings vs baseline).
- [ ] **Step 6: Commit** — `git commit -m "feat(ui): empty chart state hook — message A/B by selection, layout-level (issue #71)"`

### Task 3: `LoadChip` facade

**Files:**
- Create: `deps/ui/status_zone.py`
- Test: `tests/test_p7_status_zone.py`

**Interfaces:**
- Produces: `LoadChip(QtWidgets.QWidget)` — rounded pill (radius 12, `palette(Mid)` border, `palette(Button)` background QSS) containing a phase `QLabel` + 120px slim track (`ACCENT` fill on `palette(Dark)`) + percent label. Protocol (so all six existing `loaderProgress` call sites keep working): `setValue(int)` (0–10000; percent = value/100), `setFormat(str)` (accepted, ignored), `setMaximum/getMaximum` passthrough (10000), `show()/hide()`, plus `set_phase(label: str)` and `isVisible()`. Default phase: "Loading". Test accessors: `phase_label_text() -> str`, `percent_label_text() -> str`.

```python
def test_chip_protocol(qapp):
    chip = LoadChip()
    chip.set_phase("Loading 3 files…"); chip.setValue(6400); chip.setFormat("%.2f%%")
    assert chip.percent_label_text() == "64%"
    assert chip.phase_label_text() == "Loading 3 files…"
    chip.hide(); assert not chip.isVisibleTo(chip.parentWidget() or chip)
```

- [ ] **Step 1: Write failing test** (above) → **Step 2: run → fail** (ModuleNotFoundError).
- [ ] **Step 3: Implement `LoadChip`** → **Step 4: run → pass.**
- [ ] **Step 5: Lint** (ruff+pylint, deps/ui) → **Step 6: Commit** — `feat(ui): LoadChip facade with phase label, loaderProgress protocol intact (issue #71)`

### Task 4: `StatusContextZone` composite

**Files:**
- Modify: `deps/ui/status_zone.py`
- Test: `tests/test_p7_status_zone.py`

**Interfaces:**
- Consumes: theme tokens.
- Produces: `StatusContextZone(QtWidgets.QWidget)` with expanding size policy, laid out `[left zone][elastic gap with transient label][right zone]`:
  - `set_load_state(state: str)` — `"idle"|"loading"|"ready"` → dot gray/amber/green (with the amber/green glow shadow from the mockup; `"idle"` also clears counts text to "No files loaded").
  - `set_counts(files: int | None, tests: int | None, sites: int | None)` — `"N files loaded · M tests · K sites"`, numbers emphasized.
  - `set_selection(text: str | None)` — pill text, `None` → "No selection"; elides ≥40 chars (`QFontMetrics.elidedText(Qt.ElideMiddle)`).
  - `set_render(seconds: float | None)` — `"Render 0.42 s"` (one decimal), `None` hides the label.
  - `show_transient(text: str, timeout_ms: int = 0)` — middle label; `timeout_ms > 0` starts a single-shot `QTimer` (re-started on every message, `.stop()` on new sticky message); timeout clears the label. Sticky (`0`) never auto-clears. `clear_transient()`.
  - Module-level `format_selection(tests: list[tuple], is_wafer: bool) -> str` — 0 → `None`, 1 → `"Selected: {num} · {name}"` (wafer: name only), many → `"Selected: {n} tests"`.
  - Test accessors: `transient_text() -> str`, `counts_text() -> str`, `load_state() -> str`, `render_text() -> str | None`.

```python
def test_transient_timeout(qapp):
    zone = StatusContextZone(); zone.show_transient("Loading STD file...", 80)
    assert zone.transient_text() == "Loading STD file..."
    QtTest.QTest.qWait(200); assert zone.transient_text() == ""

def test_transient_sticky(qapp):
    zone = StatusContextZone(); zone.show_transient("msg", 0)
    QtTest.QTest.qWait(150); assert zone.transient_text() == "msg"

def test_dot_and_counts(qapp):
    zone = StatusContextZone(); zone.set_load_state("loading"); zone.set_counts(2, 1234, 12)
    assert "2" in zone.counts_text() and "1,234" in zone.counts_text() and "12" in zone.counts_text()
    zone.set_counts(None, None, None); assert zone.counts_text() == "No files loaded"

def test_selection_formatting_and_elide(qapp):
    assert format_selection([], False) is None
    assert format_selection([(1136, 0, "Continuity_gate")], False) == "Selected: 1136 · Continuity_gate"
    assert format_selection([(1,0,"a"),(2,0,"b")], False) == "Selected: 2 tests"
    long = format_selection([(1, 0, "x"*60)], False)
    assert len(long) < 70 and "…" in long

def test_render_label(qapp):
    zone = StatusContextZone(); zone.set_render(0.42)
    assert zone.render_text() == "Render 0.4 s"
```

- [ ] **Step 1: failing tests** → **Step 2: run → fail** → **Step 3: implement** → **Step 4: run → pass** → **Step 5: lint** → **Step 6: Commit** — `feat(ui): StatusContextZone — dot, counts, selection pill, render time, transient label (issue #71)`

### Task 5: `P7StatusBar` + `install_status_feedback`

**Files:**
- Modify: `deps/ui/status_zone.py`
- Modify: `STDF-Viewer.py` (`MyWindow.__init__`, one line after `self.workspace = install_workspace(self)` at :263)
- Test: `tests/test_p7_status_zone.py` (append)

**Interfaces:**
- Consumes: Tasks 3–4.
- Produces: `P7StatusBar(QtWidgets.QStatusBar)` — **only** overrides `showMessage(text, timeout=0)` (routes to `zone.show_transient`; keeps Qt signature) and `clearMessage()`; native paint untouched (composite at x=0 empties the native message rect — no double draw). `install_status_feedback(window) -> StatusContextZone`:

```python
def install_status_feedback(window) -> StatusContextZone:
    window.ui.stopLoadButton.setParent(None)   # rescue BEFORE the old bar dies
    bar = P7StatusBar(window)
    window.setStatusBar(bar)                   # old form bar (and old loaderProgress) deleted here
    zone = StatusContextZone(bar)
    bar.addPermanentWidget(zone)
    window.ui.loaderProgress = LoadChip(bar)   # facade rebind: 6 call sites keep working
    bar.addPermanentWidget(window.ui.loaderProgress)
    bar.addPermanentWidget(window.ui.stopLoadButton)
    window.statusZone = zone
    return zone
```

```python
def test_installer_against_real_form(qapp):
    win = QtWidgets.QMainWindow(); ui = Ui_MainWindow(); ui.setupUi(win); win.ui = ui
    zone = install_status_feedback(win)
    assert isinstance(win.statusBar(), P7StatusBar)
    assert win.statusBar().permanentWidgetAt(0)... # zone leftmost permanent; order [zone][chip][stop]
    assert ui.stopLoadButton.parentWidget() is win.statusBar()      # Review Focus #1
    assert win.ui.loaderProgress is not ui_statusbar_old_progress   # facade rebind happened
    win.statusBar().showMessage("Database index ready", 0)
    assert zone.transient_text() == "Database index ready"
    win.ui.loaderProgress.setValue(6400)  # old call sites' protocol on the chip
```

(Iterate the permanent-order assertion with the real `QStatusBar.children()`/layout walk; the intent is `[zone][chip][stopLoadButton]` left→right in the permanent cluster.)

- [ ] **Step 1: failing test** → **Step 2: run → fail** → **Step 3: implement `P7StatusBar` + `install_status_feedback`** → **Step 4: run → pass** → **Step 5: wire the one line into `MyWindow.__init__`** (`install_status_feedback(self)`) → **Step 6: `python -m pytest tests/test_window_split.py tests/test_workspace.py -q`** → green (no wiring regressions) → **Step 7: lint root file** (`python -m ruff check STDF-Viewer.py; python -m pylint STDF-Viewer.py` — CI has no root lint; targeted inline disables only for new astroid-blind Qt enums) → **Step 8: Commit** — `feat(ui): P7StatusBar routes transients between status zones; installer swaps the form bar safely (issue #71)`

### Task 6: loader wiring + gating regression test

**Files:**
- Modify: `deps/loader.py` (`callFileLoader` :47, `onLoadState` :229-268, `updateData` tail :140-149)
- Test: `tests/test_p7_load_gating.py` (new)

**Interfaces:**
- Consumes: `StatusContextZone.set_load_state/set_counts`, `LoadChip.set_phase`.
- Produces: on `callFileLoader`: `self._loadBatch = paths` + chip `set_phase("Loading N files…")` / `"Loading <basename>…"` (single file); `onLoadState(loading=True)`: guarded `zone.set_load_state("loading")`; `onLoadState(False)`: `zone.set_load_state("ready" if (di connected) else "idle")` guarded; `updateData` db-ready tail: `zone.set_load_state("ready")` + `set_counts(num_files, len(completeTestList), len(availableSites))` guarded. All via `getattr(self, "statusZone", None)` / `getattr(chip, "set_phase", None)` (old holders lack both).

- [ ] **Step 1: Write failing gating test** — real form pattern of `tests/test_selection_panel.py:75-83` + `MethodType(LoaderMixin.onLoadState, holder)`; holder = `SimpleNamespace` with real `ui` (from `Ui_MainWindow().setupUi(QMainWindow())`), `data_interface=None`, `_abandoned/_dbProduced/_preDB/_fileLoading/_closeOnFinish` flags, real `ChartsTabsMixin._cancelChartBuild` bound (it only resets attrs — provide them), `applyFileInfoRows=lambda rows, **kw: None`, `tr=lambda s: s`:

```python
def test_load_gates_actions_and_restores(qapp):
    holder.onLoadState(True)
    for name in ("actionOpen","actionMerge","actionFailMarker","actionExport","actionLoad_Session","actionSave_Session"):
        assert not getattr(holder.ui, name).isEnabled()
    assert holder.ui.stopLoadButton.isEnabled() and holder.ui.stopLoadButton.isVisibleTo(holder.win)
    assert not holder.ui.Selection_stackedWidget.isEnabled()
    holder._dbProduced = True; holder.data_interface = MagicMock(dbConnected=False)
    holder.onLoadState(False)
    for name in (...same six...):
        assert getattr(holder.ui, name).isEnabled()
    assert holder.statusZone.load_state() == "idle"   # disconnected → idle dot

def test_chip_phase_from_batch(qapp):
    holder.callFileLoader([["/a/sim1.stdf"], ["/a/sim2.stdf", "/a/sim3.stdf"]])  # loader stubbed
    assert holder.ui.loaderProgress.phase_label_text() == "Loading 3 files…"
    # single-file variant: [["/a/sim3.stdf"]] -> "Loading sim3.stdf…"
```

(`callFileLoader` body needs `self.loader` stubbed with `loadFile=lambda p: recorded.append(p)`.)

- [ ] **Step 2: run → fail** → **Step 3: implement the loader edits** → **Step 4: run → pass** (+ `tests/test_latest_only_ui.py -q` green — it touches the load path) → **Step 5: lint deps/loader.py locally** → **Step 6: Commit** — `feat(ui): load-state dot + chip phase wiring; gating pinned by real-form test (issue #71)`

### Task 7: charts_tabs render/pill/phase + data_tables counts

**Files:**
- Modify: `deps/panel/charts_tabs.py` (`_startChartBuild`, `_chartBuildSlice`/`_updateChartBuildProgress`, `_finishChartBuild`, `_stopChartBuild`, `updateTabContent` tail, `clearAllContents`)
- Modify: `deps/panel/data_tables.py` (`updateFileHeader` :209 tail)
- Test: `tests/test_p7_status_zone.py` (append holder tests)

**Interfaces:**
- Consumes: Tasks 2/4/6.
- Produces: `_startChartBuild` sets `self._chartBuildStart = time.perf_counter()`; `_finishChartBuild` (only when a batch actually ran — `finishedCtx is not None`) calls guarded `zone.set_render(elapsed)` and `set_selection(format_selection(selTests, tabType == tab.Wafer))`; `_updateChartBuildProgress` calls guarded chip `set_phase(f"Building charts… {built}/{total}")`; `_stopChartBuild` leaves `set_render` untouched (Review Focus #3 — assert unchanged in test); `updateTabContent` tail also refreshes the pill when no build runs (empty-selection path from Task 2); `clearAllContents` sets `zone.set_load_state("idle")` + `set_counts(None, None, None)` + `set_selection(None)` + `set_render(None)` guarded; `updateFileHeader` tail sets counts when `self.data_interface.dbConnected` (guarded — Review Focus #5).

```python
def test_render_and_selection_after_build(holder):   # batching holder + statusZone stub
    holder.updateTabContent(); flush timer slices (QtTest.qWait until not holder._chartBuildActive)
    assert holder.statusZone.calls contains ("set_render", ANY) and ("set_selection", "Selected: 2 tests")

def test_stop_keeps_render(holder):  # stop mid-batch (0 built) -> no set_render call after stop
    ...
def test_counts_from_file_header(holder):  # updateFileHeader with dbConnected di
    ... assert ("set_counts", (2, 10, 4))
```

(statusZone stub = `SimpleNamespace` with recording methods.)

- [ ] **Step 1: failing tests** → **Step 2: run → fail** → **Step 3: implement** → **Step 4: run all touched suites** (`test_chart_build_batching.py`, `test_correlation_tab.py`, `test_stats_panel_wiring.py -q`) → green → **Step 5: lint deps/panel locally (both files)** → **Step 6: Commit** — `feat(ui): render time, selection pill and chip phase wired to the chart pipeline (issue #71)`

### Task 8: Theme sweep, full verification, changelog

**Files:**
- Modify: `CHANGELOG.md` (Unreleased → Added)
- Test: full suite

- [ ] **Step 1: both-theme smoke** — offscreen script: real form + installer + a `ChartEmptyState` in a tab layout; `apply_theme(app, "Dark")` then `"Light"`, grab the bar and the empty state, assert pixel variance (no white-field regression in dark).
- [ ] **Step 2: full suite** — `python -m pytest tests/ -q` → all pass, no new skips.
- [ ] **Step 3: lint everything touched** — ruff + pylint over `deps/ui/status_zone.py deps/ui/chart_empty_state.py deps/panel/charts_tabs.py deps/panel/data_tables.py deps/loader.py STDF-Viewer.py` (deps/panel + root have no CI lint — repo gotcha).
- [ ] **Step 4: changelog** — three Added bullets (empty chart state; persistent status bar; load progress chip), house format.
- [ ] **Step 5: Commit** — `docs(changelog): record P7 states & feedback (issue #71)` then push branch when the user says so.
