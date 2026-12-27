# Filters Panel Sections Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Rebuild the Filters column as five collapsible sections (chevron + title + count badge), hide the dock title bar behind a grip strip, make search inline with a live count, add a selection accent bar, and persist splitter/section geometry.

**Architecture:** A new `CollapsibleSection` widget replaces the GroupBox/TabWidget/GroupBox idioms inside the existing `Selection_splitter` (now a `SelectionSplitter` whose handles reset sizes on double-click). The generated UI file builds all five sections up front (stable child count for persistence); runtime code keeps its `objectName`-based wiring. Selection affordance is an opt-in delegate for the two list views only.

**Tech Stack:** PyQt5, pytest (offscreen Qt), ruff/pylint, pydantic settings (`WorkspaceConfig`).

**Spec:** `docs/superpowers/specs/2026-12-21-filters-panel-sections-design.md` — read it first; this plan argues from it.

## Global Constraints

- PyQt5 only — no new dependencies.
- Every new user-visible string goes through `tr()`; `deps/ui/transSrc.py` is compiled `.qm` — do NOT add entries there (spec: English fallback is the accepted precedent).
- Preserve `objectName`s: `TestList`, `SearchBox`, `Selection_splitter`, `Selection_stackedWidget`, `FT_page`, `CP_page`, `WaferList`, `gridLayout_file_select`, `verticalLayout_19`, `gridLayout_site_select`, `gridLayout_head_select`, `gridLayout_dut_select`, `verticalLayout_temp`, `gridLayout_temp_select`, `All`, `checkAll`, `cancelAll`, `supersedeDefault_rb`, `supersedeLatest_rb`, `supersedeKeepAll_rb`, `matchWaferXY_cb`, `resultAll_rb`, `resultPass_rb`, `resultFail_rb`, `excludeAborted_cb`, `excludedDuts_lbl`, `excludedReset_btn`, `file_scroll_area`, `file_scroll_contents`.
- Tests set `os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")` before importing PyQt5 (see `tests/test_workspace.py`).
- Count badges use comma grouping: `f"{count:,}"`.
- Section `objectName`s (new): `section_tests`, `section_files`, `section_temps`, `section_sites_heads`, `section_dut`.
- No behaviour change to filtering semantics; the Bin-tab disable rule stays; site bulk controls affect sites only.
- Conventional commits, house scopes: `feat(ui):`, `fix(ui):`, `test(ui):`, `docs(release):`.
- ruff + pylint must pass locally on every touched file (CI lint covers only `deps/exporter` and `deps/ui`).

## Review Focus

1. Corrupt or hand-edited persisted geometry (`Selection Splitter Sizes` = `"abc"`, `Section States` = `"not-json"`, wrong length) → startup must fall back to defaults, never raise. Pinned in Task 5.
2. Edge populations — no database, one file, one temperature group, zero sites → sections hide or badges hide, no crash/ZeroDivision. Pinned in Task 6.
3. Search with zero matches → badge shows `0 of N` (not hidden), list empties; clearing restores and hides the badge. Pinned in Task 7.
4. `Ctrl+F` while the Filters dock is hidden → dock re-shown, Tests expanded, field focused — not a silent no-op. Pinned in Task 7.
5. All secondary sections collapsed at once + window resize → every header stays visible (header-height minimums), handles intact. Pinned in Task 3.

---

### Task 1: `CollapsibleSection` widget

**Files:**
- Create: `deps/CollapsibleSection.py`
- Test: `tests/test_collapsible_section.py`

**Interfaces:**
- Consumes: nothing (PyQt5 + `deps.theme` only).
- Produces (Tasks 3, 4, 5, 6, 8 depend on these exact names):

```python
class CollapsibleSection(QtWidgets.QWidget):
    collapsedChanged = QtCore.pyqtSignal(bool)

    def __init__(self, title: str, object_name: str, parent: QtWidgets.QWidget | None = None) -> None
    def setTitle(self, title: str) -> None          # header label, 12px semibold
    def title(self) -> str
    def setCount(self, count: int | None) -> None   # None hides the badge; ints render f"{count:,}"
    def setBadge(self, text: str | None) -> None    # short text ("3 excl") replaces the count; None falls back to count
    def setContent(self, content: QtWidgets.QWidget) -> None
    def content(self) -> QtWidgets.QWidget | None
    def setCollapsed(self, collapsed: bool) -> None # hides/shows content, emits collapsedChanged
    def isCollapsed(self) -> bool
```

Header: fixed height 28 px, strong focus, mouse-click toggles, Space/Enter toggles, chevron text `⌄` expanded / `›` collapsed, badge right-aligned, `AccessibleName` = `"{title}, {badge-or-count}, {expanded|collapsed}"`. Sections are themed from the app palette (no hardcoded light colors; `deps/theme.py` constants allowed).

- [ ] **Step 1: Write the failing tests** in `tests/test_collapsible_section.py` (local `qapp` fixture like `tests/test_file_selection_layout.py`):

  - `test_toggle_by_click_hides_content_and_emits`: build section with a dummy content widget; `QtTest.QTest.mouseClick(section.headerWidget(), QtCore.Qt.LeftButton)` → `isCollapsed()` True, `collapsedChanged` emitted with True, `content.isVisibleTo(section)` False; second click reverses.
  - `test_keyboard_toggle`: focus header, `QtTest.QTest.keyClick(header, QtCore.Qt.Key_Space)` then `Key_Return` → toggled twice back to expanded.
  - `test_count_formatting_and_badge_override`: `setCount(1234)` → badge label text `"1,234"`; `setBadge("3 excl")` → `"3 excl"`; `setBadge(None)` → back to `"1,234"`; `setCount(None)` → badge hidden.
  - `test_accessible_name_contains_title_and_state`: contains `"Tests"`, contains `"expanded"`, and after `setCollapsed(True)` contains `"collapsed"`.
  - `test_section_object_name`: `section.objectName() == "section_tests"`.

- [ ] **Step 2: Run to verify failure**

Run: `python -m pytest tests/test_collapsible_section.py -v`
Expected: FAIL — `ModuleNotFoundError: deps.CollapsibleSection`

- [ ] **Step 3: Implement `CollapsibleSection`** in `deps/CollapsibleSection.py`

VBox: `_SectionHeader` (custom QWidget: mousePressEvent/keyPressEvent toggle, paintEvent draws chevron + focus ring via `QStyle`, accessible name per above) + content host. No animation.

- [ ] **Step 4: Run to verify pass**

Run: `python -m pytest tests/test_collapsible_section.py -v`
Expected: PASS

- [ ] **Step 5: Lint and commit**

```bash
ruff check deps/CollapsibleSection.py tests/test_collapsible_section.py
pylint deps/CollapsibleSection.py
git add deps/CollapsibleSection.py tests/test_collapsible_section.py
git commit -m "feat(ui): add CollapsibleSection widget (issue #69)"
```

---

### Task 2: `SelectionListDelegate` — accent bar + wafer file-id dim

**Files:**
- Modify: `deps/customizedQtClass.py` (add class + `__all__` entry)
- Test: `tests/test_selection_delegate.py`

**Interfaces:**
- Consumes: `StyleDelegateForTable_List` (`deps/customizedQtClass.py:55`), `SELECTION_TINT` (`deps/theme.py:45`).
- Produces:

```python
class SelectionListDelegate(StyleDelegateForTable_List):
    ACCENT_BAR_WIDTH = 3
    DIMMED_ALPHA = 0.45
    def __init__(self, view: QtWidgets.QWidget) -> None   # parent view, as base
    @staticmethod
    def split_row_text(text: str) -> list[str]            # text.split("\t")
    def paint(self, painter, option, index) -> None
```

Behavior: when the row is selected and the view active, fill a `ACCENT_BAR_WIDTH`-px rect at the row's left edge with `SELECTION_TINT`; then delegate to the base paint. Additionally — only when `view.objectName() == "WaferList"` and the row is NOT selected — paint the DisplayRole text per segment: all but the last segment normal, the last (file-id) segment at `DIMMED_ALPHA` (per-segment eliding with the option font metrics). Test rows are never re-segmented (user decision in the spec).

- [ ] **Step 1: Write the failing tests** in `tests/test_selection_delegate.py`:

  - `test_split_row_text`: `split_row_text("1120\tAbs fb")` → `["1120", "Abs fb"]`.
  - `test_accent_bar_painted_on_selected_row`: 10-row model in a `QListView` named `TestList`, select row 0, render the view into a `QPixmap` (`view.grab()`); assert the pixel at `(1, row0_center_y)` differs from the pixel at the same x of an unselected row's band (or, stricter, is within tolerance of `QColor(SELECTION_TINT)`).
  - `test_wafer_row_paint_smoke`: a `QListView` named `WaferList` with `"Wafer A\tFile 0"` rows, unselected; `delegate.paint(...)` via `grab()` completes and the image is non-null (dim rendering must not crash or blank the row).
  - `test_shared_views_get_base_delegate`: a `QTableView` with `StyleDelegateForTable_List` (not the subclass) renders unchanged — guard that Task 4 only *sets* the new delegate on the two lists (this test just pins the class hierarchy: `issubclass(SelectionListDelegate, StyleDelegateForTable_List)`).

- [ ] **Step 2: Run to verify failure**

Run: `python -m pytest tests/test_selection_delegate.py -v`
Expected: FAIL — `ImportError: SelectionListDelegate`

- [ ] **Step 3: Implement** in `deps/customizedQtClass.py`, add `"SelectionListDelegate"` to `__all__`.

- [ ] **Step 4: Run to verify pass**

Run: `python -m pytest tests/test_selection_delegate.py -v`
Expected: PASS

- [ ] **Step 5: Lint and commit**

```bash
ruff check deps/customizedQtClass.py tests/test_selection_delegate.py
pylint deps/customizedQtClass.py
git add deps/customizedQtClass.py tests/test_selection_delegate.py
git commit -m "feat(ui): accent-bar selection delegate for the two filter lists (issue #69)"
```

---

### Task 3: `SelectionSplitter` — double-click handle reset + collapse rebalance

**Files:**
- Modify: `deps/CollapsibleSection.py` (append classes)
- Test: `tests/test_collapsible_section.py` (append)

**Interfaces:**
- Consumes: `CollapsibleSection` (Task 1).
- Produces (Tasks 4, 5 depend on):

```python
class SelectionSplitter(QtWidgets.QSplitter):
    sizesReset = QtCore.pyqtSignal()
    def createHandle(self) -> SelectionSplitterHandle
    def rebalanceAfterCollapse(self, section: QtWidgets.QWidget) -> None

class SelectionSplitterHandle(QtWidgets.QSplitterHandle):
    def mouseDoubleClickEvent(self, event: QtGui.QMouseEvent) -> None  # emits splitter().sizesReset()
```

`rebalanceAfterCollapse(section)`: after the section's own collapsed state changed, set splitter sizes so the section sits at its current `sizeHint().height()` and the freed space is distributed across the other children proportionally to their current sizes. No body in this plan beyond that contract — the tests define it.

- [ ] **Step 1: Write the failing tests** (append to `tests/test_collapsible_section.py`):

  - `test_double_click_handle_emits_sizes_reset`: `SelectionSplitter` (horizontal is fine) with 3 dummy widgets; send `QtTest.QTest.mouseDClick` on `splitter.handle(1)`; assert `sizesReset` emitted.
  - `test_rebalance_gives_freed_space_to_expanded_sections`: vertical splitter, three `CollapsibleSection`s (only the first expanded) sized 300/100/100; collapse nothing, then call `rebalanceAfterCollapse` on the middle section after `setCollapsed(True)`; assert the middle's height ≈ its header height (28 ± 4) and the first section's height grew by roughly the freed amount (± 6 px tolerance).

- [ ] **Step 2: Run to verify failure**

Run: `python -m pytest tests/test_collapsible_section.py -v -k "sizes_reset or rebalance"`
Expected: FAIL — `ImportError: SelectionSplitter`

- [ ] **Step 3: Implement** both classes in `deps/CollapsibleSection.py`.

- [ ] **Step 4: Run to verify pass**

Run: `python -m pytest tests/test_collapsible_section.py -v`
Expected: PASS

- [ ] **Step 5: Review Focus check** — collapse ALL three sections and `rebalanceAfterCollapse` each; assert every section's height ≥ 28 px and `splitter.handleWidth() > 0` (Review Focus item 5). Add as `test_all_collapsed_keeps_header_heights` if not already covered.

- [ ] **Step 6: Lint and commit**

```bash
ruff check deps/CollapsibleSection.py tests/test_collapsible_section.py
git add deps/CollapsibleSection.py tests/test_collapsible_section.py
git commit -m "feat(ui): SelectionSplitter with double-click size reset (issue #69)"
```

---

### Task 4: UI restructure — five sections replace the four chrome idioms

**Files:**
- Modify: `deps/ui/stdfViewer_MainWindows.py` (rebuild the `Selection_splitter` subtree, lines ~82–406)
- Modify: `STDF-Viewer.py` (runtime reference fixes listed below)
- Test: `tests/test_selection_panel.py` (create); update `tests/test_file_selection_layout.py`, `tests/test_temperature_ux.py`, `tests/test_latest_only_ui.py`, `tests/test_workspace.py` where they assert the old geometry

**Interfaces:**
- Consumes: `CollapsibleSection`, `SelectionSplitter` (Tasks 1, 3).
- Produces (Tasks 5–8 depend on): `ui.Selection_splitter` is a `SelectionSplitter` whose five children, in order, are `ui.section_tests`, `ui.section_files`, `ui.section_temps`, `ui.section_sites_heads`, `ui.section_dut` — each a `CollapsibleSection`. Content membership:

| Section | Content |
|---|---|
| `section_tests` (title `"Tests"`) | `Selection_stackedWidget`: `FT_page` holds `TestList` + the search row; `CP_page` holds `WaferList` |
| `section_files` (title `"Files"`, collapsed) | `verticalLayout_19` + `gridLayout_file_select` (runtime moves the grid into the scroll area as today) |
| `section_temps` (title `"Temperatures"`, collapsed, hidden) | `verticalLayout_temp` + `gridLayout_temp_select` |
| `section_sites_heads` (title `"Sites & Heads"`, collapsed) | `SITES` sub-label row with `All`/`checkAll`/`cancelAll`, `gridLayout_site_select` (controls stay in grid row 0 — `refreshSiteCheckbox` computes `row = 1 + site // 4`), hairline, `HEADS` sub-label, `gridLayout_head_select` |
| `section_dut` (title `"DUT"`, collapsed) | `SUPERSEDE` sub-label + supersede radios + `matchWaferXY_cb` + `excludedDuts_lbl` + `excludedReset_btn`, `RESULT` sub-label + result radios + `excludeAborted_cb` — `gridLayout_dut_select` coordinates unchanged |

Default collapse states set here: only `section_tests` expanded. The old `Search:` label and `ClearButton` are deleted; a `searchCount_lbl` (hidden by default) is added to the search row (wired in Task 7). Deleted: `test_selection`/`wafer_selection`/`file_selection`/`site_head_selection` group-box/tab chrome, the 81 px and 110 px caps, `setTabShape` triangular remnants.

- [ ] **Step 1: Write the failing structure tests** in `tests/test_selection_panel.py`:

  - `test_splitter_holds_five_sections_in_order`: `Ui_MainWindow().setupUi(window)`; assert child(i) of `ui.Selection_splitter` is the named section, in the order above.
  - `test_tests_section_wraps_the_stacked_widget`: `ui.section_tests.content() is ui.Selection_stackedWidget`; `ui.TestList` is inside `FT_page`; `ui.searchCount_lbl` exists and is hidden.
  - `test_sites_and_heads_content_membership`: `ui.All`, `ui.checkAll`, `ui.cancelAll`, `ui.gridLayout_site_select`, `ui.gridLayout_head_select` all have `ui.section_sites_heads` as ancestor.
  - `test_dut_content_membership`: every DUT widget in Global Constraints has `ui.section_dut` as ancestor.
  - `test_default_collapse_states`: `section_tests` expanded; the other four `isCollapsed()` True; `section_temps` hidden.
  - `test_no_chrome_left`: none of `test_selection`, `wafer_selection`, `file_selection`, `site_head_selection` exist as `ui` attributes.

- [ ] **Step 2: Run to verify failure**

Run: `python -m pytest tests/test_selection_panel.py -v`
Expected: FAIL — attribute errors (`section_tests` missing)

- [ ] **Step 3: Restructure `deps/ui/stdfViewer_MainWindows.py`** per the table (direct edit, precedent #199/#207/#210 — add `from deps.CollapsibleSection import CollapsibleSection, SelectionSplitter` and a short comment citing issue #69; update the file's "generated file" header note to say sections are hand-maintained).

- [ ] **Step 4: Fix runtime references in `STDF-Viewer.py`** so the app still constructs:

  - `:287` delete `site_head_selection.setTabShape(...)`; `:334` and `:1156` `ui.file_selection.hide()` → `ui.section_files.hide()`; `:1183` `fs = self.ui.file_selection` → `fs = self.ui.section_files`.
  - `_buildFileSelectionScrollUI` (`:1125`): parent the scroll area on `ui.section_files.content()`; `ui.verticalLayout_19` keeps its name. Keep ALL `MAX_VISIBLE_FILE_ROWS` budget mechanics (`:1160–1240`) — apply the min/max heights to the section content instead of the group box (`fs` becomes the content widget locally).
  - `refreshFileCheckbox`: same swap (`fs` → `ui.section_files`; measure chrome from the content widget); `flexIndex`/`idx` lookups → `sp.indexOf(ui.section_tests)` / `sp.indexOf(ui.section_files)`; `:1246` insertion math dies with `_buildTemperatureSelectionUI` below.
  - `_buildTemperatureSelectionUI` (`:1224`): delete the widget creation; keep the method but reduce it to `self.temperature_selection = self.ui.section_temps` alias + grid reference (keeps `refreshTemperatureCheckbox` and `getCheckedTemperatures` untouched); delete the old insert-position code.
  - `refreshTemperatureCheckbox` (`~:1280`): replace the group-box fixed-height block with `self.temperature_selection.setCount(len(self.temp_cb_dict)) or None`, `show()` stays.
  - `refreshSiteCheckbox`/`refreshHeadCheckbox`: unchanged (grid objectNames survive) except `:1356` — delete the `selectionHeight` computation and `site_head_selection.setMaximumHeight` entirely.
  - `onSelect` (`:1819–1833`): stacked-index logic unchanged; drop the two `ClearButton` lines; `SearchBox.setDisabled` stays.
  - `:401–402`: keep `SearchBox.textChanged` wiring; delete the `ClearButton.clicked` connection and `clearSearchBox` (`:1762`).
  - Set the search placeholder where `SearchBox` is wired: `ui.SearchBox.setPlaceholderText(self.tr("Search tests…"))`.
  - `init_TestList` (`:1003`, `:1010`): replace the delegates — `self.ui.TestList.setItemDelegate(SelectionListDelegate(self.ui.TestList))`, same for `WaferList`; import from `deps.customizedQtClass`.
  - Give `ui.Selection_splitter` the new class: the UI file already constructs it (Step 3), nothing here.

- [ ] **Step 5: Update the affected existing tests**

  - `tests/test_file_selection_layout.py`: re-target `ui.file_selection` height assertions to the section content/scroll area; behavior (cap, scroll, splitter range) assertions stay semantically identical; docstring mentions the section idiom.
  - `tests/test_temperature_ux.py`: `:927` insert-position test → order test (`splitter.indexOf(ui.section_temps) == splitter.indexOf(ui.section_files) + 1`); `:730` parent assertions → section content; `:991` margins test → update or drop if margins moved into the section.
  - `tests/test_latest_only_ui.py:719`: `ui.site_head_selection` tab assertions → assert on `ui.section_sites_heads` structure.
  - `tests/test_workspace.py`: `test_wraps_sidebar_and_stats_and_keeps_widget_references` still holds (`Selection_splitter` unchanged); no other edits expected — if one fails, fix the assertion, not the behavior.

- [ ] **Step 6: Run the full suite**

Run: `python -m pytest tests/ -q`
Expected: PASS (no skipped-behavior: every failure is either fixed above or is an assertion updated to the new idiom)

- [ ] **Step 7: Lint and commit**

```bash
ruff check deps/ui/stdfViewer_MainWindows.py STDF-Viewer.py tests/test_selection_panel.py tests/test_file_selection_layout.py tests/test_temperature_ux.py tests/test_latest_only_ui.py
pylint deps/ui/stdfViewer_MainWindows.py
git add -A deps tests
git commit -m "feat(ui): five collapsible sections replace the filters chrome (issue #69)"
```

---

### Task 5: Grip strip + geometry persistence

**Files:**
- Modify: `deps/SharedSrc.py:122–130` (`WorkspaceConfig`)
- Modify: `deps/workspace.py`
- Test: `tests/test_workspace.py` (extend)

**Interfaces:**
- Consumes: `CollapsibleSection`, `SelectionSplitter.sizesReset` (Tasks 1, 3); `WorkspaceConfig` pattern (`:122`).
- Produces:

```python
# deps/SharedSrc.py — WorkspaceConfig gains (with tolerant validators like layout_state's):
selection_splitter_sizes: str = Field("", alias="Selection Splitter Sizes")
section_states: str = Field("", alias="Section States")

# deps/workspace.py:
GRIP_HEIGHT_PX = 6
class GripStrip(QtWidgets.QWidget):          # themed strip, no text/buttons; mouse events NOT accepted
    def __init__(self, dock: QtWidgets.QDockWidget) -> None  # so native dock drag engages

DEFAULT_COLLAPSED: dict[str, bool]            # section_tests False; other four True
def encode_splitter_sizes(splitter: QtWidgets.QSplitter) -> str
def decode_splitter_sizes(text: str) -> list[int] | None        # None when corrupt or empty
def encode_section_states(states: dict[str, bool]) -> str       # compact JSON
def decode_section_states(text: str) -> dict[str, bool] | None  # None when corrupt or empty
```

`Workspace` behavior: `__init__` sets `self.selection_dock.setTitleBarWidget(GripStrip(self.selection_dock))`; after a successful `restore_layout_state`, apply saved splitter sizes (only when `len(sizes) == splitter.count()`) and section states onto the sections found by scanning `Selection_splitter` children for `CollapsibleSection`s; `ui.Selection_splitter.sizesReset` (Task 3's double-click signal) connects to a `Workspace._resetSplitterSizes()` that applies the default size distribution and persists it — double-click resets sizes only, not section states; `save_layout` writes both fields; `reset_layout` clears both and re-applies `DEFAULT_COLLAPSED` + default sizes (same distribution as `_apply_default_layout`).

- [ ] **Step 1: Write the failing tests** (extend `tests/test_workspace.py`):

  - `TestWorkspaceConfig`: `test_new_geometry_fields_default_empty`; extend `test_invalid_layout_state_falls_back_to_empty`'s pattern with `{"Workspace": {"Selection Splitter Sizes": 123, "Section States": "not-json"}}` → both `""` (corrupt JSON must not raise); extend the TOML round-trip test with both new fields.
  - `TestLayoutStateEncoding`-adjacent: `test_splitter_sizes_round_trip` / `test_section_states_round_trip` / `test_corrupt_sizes_and_states_return_none`.
  - `TestWorkspacePersistence._install` pattern (monkeypatched `getSetting`): `test_install_restores_splitter_sizes_and_section_states` — save with `section_files.setCollapsed(True)` + resized splitter; reinstall; assert sizes match and sections match.
  - `test_grip_strip_replaces_title_bar`: `workspace.selection_dock.titleBarWidget()` is a `GripStrip`; `windowTitle()` still `"Filters"`; grip `maximumHeight() <= GRIP_HEIGHT_PX + 2`.
  - `test_reset_layout_restores_default_section_states`: collapse everything, `reset_action.trigger()` → `section_tests` expanded, others collapsed, sizes cleared from settings.
  - `test_double_click_resets_sizes_only`: resize the splitter to non-default sizes (sections keep their collapse states), emit `sizesReset` via a handle double-click (`QtTest.QTest.mouseDClick` on a handle, Task 3's test pattern) → sizes return to the default distribution, collapsed flags unchanged.
  - Extend `test_unreleased_records_the_dockable_sidebar_and_stats`'s changelog contract test only in Task 9 — not here.

- [ ] **Step 2: Run to verify failure**

Run: `python -m pytest tests/test_workspace.py -v -k "geometry or grip or section_states or splitter_sizes"`
Expected: FAIL — unknown fields / no GripStrip

- [ ] **Step 3: Implement** the fields (validators), the four codec functions, `GripStrip`, and the `Workspace` wiring.

- [ ] **Step 4: Run to verify pass**

Run: `python -m pytest tests/test_workspace.py -q`
Expected: PASS

- [ ] **Step 5: Manual verification (not a unit test)** — launch the app (`python STDF-Viewer.py` with any STDF), drag the Filters panel by the grip to another dock area and back, and float it onto a second screen if available. The drag must work as the old title bar did (spec: grip strip preserves drag/dock/float).

- [ ] **Step 6: Lint and commit**

```bash
ruff check deps/SharedSrc.py deps/workspace.py tests/test_workspace.py
pylint deps/SharedSrc.py deps/workspace.py
git add deps/SharedSrc.py deps/workspace.py tests/test_workspace.py
git commit -m "feat(ui): persist filters geometry and replace the dock title bar with a grip (issue #69)"
```

---

### Task 6: Counts, badges, wafer header swap

**Files:**
- Modify: `STDF-Viewer.py`
- Test: `tests/test_selection_panel.py` (extend)

**Interfaces:**
- Consumes: `CollapsibleSection.setCount/setBadge/setTitle` (Task 1); existing dicts `file_cb_dict`, `temp_cb_dict`, `site_cb_dict`, `head_cb_dict`; `sim_list`, `sim_list_wafer`; `_syncDutSelectionWidgets` (`STDF-Viewer.py:1490` hasExclusion).
- Produces:

```python
def _updateSectionCounts(self) -> None
```

Behavior (single source of truth; call from the end of `onSelect` and after each `refresh*` that changes a population — `refreshFileCheckbox`, `refreshTemperatureCheckbox`, `refreshSiteCheckbox`, `refreshHeadCheckbox`, `refreshWaferList`, `updateData`):

- Wafer tab active (`onSelect`'s `currentTab == tab.Wafer` rule): `section_tests.setTitle(tr("Wafers"))`, `setCount(sim_list_wafer.rowCount())`; else `setTitle(tr("Tests"))`, `setCount(sim_list.rowCount())`.
- `section_files.setCount(len(file_cb_dict))` (badge irrelevant while hidden); `section_temps.setCount(len(temp_cb_dict))`; `section_sites_heads.setCount(len(site_cb_dict) + len(head_cb_dict))`.
- DUT badge lives in `_syncDutSelectionWidgets`: exclusions present → `section_dut.setBadge(self.tr("%d excl") % count)`; else `setBadge(None)` (badge shows "N excl" only while exclusions exist, per spec).
- Zero counts render as `setCount(None)` → badge hidden (no "0" badge).

- [ ] **Step 1: Write the failing tests** (extend `tests/test_selection_panel.py`, using the `main_window_module` fixture pattern from `tests/test_temperature_ux.py` with a `MagicMock` data interface):

  - `test_counts_reflect_populations`: stub populations (2 sites, 3 heads, 2 files, 1 temp group, 12 tests) → call `holder._updateSectionCounts()` → `section_sites_heads` badge text `"5"`, `section_files` badge `"2"`, `section_tests` badge `"12"`.
  - `test_wafer_mode_swaps_header`: set `ui.tabControl` index to the Wafer tab and run the `onSelect` branch → `section_tests.title() == "Wafers"` and count = wafer rows; back to another tab → `"Tests"`.
  - `test_empty_populations_hide_badges`: `sim_list` empty → `section_tests` badge hidden (`setCount(None)` path), no exception (Review Focus item 2: also single file → `section_files` hidden entirely).
  - `test_dut_badge_shows_exclusions_and_clears`: drive `_syncDutSelectionWidgets` with/without exclusions (reuse `tests/test_dut_supersede.py`'s exclusion fixture pattern) → badge `"2 excl"` then hidden.

- [ ] **Step 2: Run to verify failure**

Run: `python -m pytest tests/test_selection_panel.py -v -k "count or wafer_mode or dut_badge"`
Expected: FAIL — `_updateSectionCounts` missing

- [ ] **Step 3: Implement** `_updateSectionCounts` + call sites + the DUT badge line in `_syncDutSelectionWidgets`.

- [ ] **Step 4: Run to verify pass**

Run: `python -m pytest tests/test_selection_panel.py -q`
Expected: PASS

- [ ] **Step 5: Lint and commit**

```bash
ruff check STDF-Viewer.py tests/test_selection_panel.py
git add STDF-Viewer.py tests/test_selection_panel.py
git commit -m "feat(ui): live section counts and the Wafers header swap (issue #69)"
```

---

### Task 7: Search row — placeholder, inline clear, ⌘F, live count

**Files:**
- Modify: `STDF-Viewer.py`
- Test: `tests/test_selection_panel.py` (extend)

**Interfaces:**
- Consumes: `ui.SearchBox`, `ui.searchCount_lbl` (Task 4), `proxyModel_list`, `sim_list`, `CollapsibleSection` API, `workspace.selection_dock`.
- Produces:

```python
SEARCH_FOCUS_SHORTCUT = "Ctrl+F"        # module constant
def _updateSearchCount(self) -> None    # tr("%d of %d") % (proxy rows, source rows)
def _focusTestSearch(self) -> None      # Ctrl+F slot: show dock if hidden, expand Tests if collapsed, focus+selectAll
```

Wiring (init, next to `:401`): `SearchBox.textChanged` keeps driving `proxyModel_list.setFilterWildcard` and additionally calls `_updateSearchCount`; inline clear = `ui.SearchBox.addAction(icon, QLineEdit.TrailingPosition)` with `QApplication.style().standardIcon(QStyle.StandardPixmap.SP_TitleBarCloseButton)`, triggered → `ui.SearchBox.clear()`; a leading magnifier action with a standard-style icon; `self._searchFocusAction = QtWidgets.QAction(self)` with `QtGui.QKeySequence(SEARCH_FOCUS_SHORTCUT)`, added via `window.addAction` (same pattern as `workspace.py:147`), tooltip mentions the native shortcut form. Count label visible only when text is non-empty; Bin-tab rule (`onSelect`) disables SearchBox AND `searchCount_lbl`.

- [ ] **Step 1: Write the failing tests** (extend `tests/test_selection_panel.py`):

  - `test_search_count_shows_n_of_m`: 5 source rows, filter `"1"` matching 2 → label text `"2 of 5"` and visible; empty text → hidden (Review Focus item 3: filter `"zzz"` → visible with `"0 of 5"`).
  - `test_inline_clear_action_clears_field`: trigger the trailing action → field empty, label hidden.
  - `test_ctrl_f_expands_collapsed_tests_and_focuses`: `section_tests.setCollapsed(True)`, dock visible; `QtTest.QTest.keyClick(window, QtCore.Qt.Key_F, QtCore.Qt.ControlModifier)` → section expanded, `qapp.focusObject()` chain ends at `SearchBox` (assert `ui.SearchBox.hasFocus()` after `processEvents`).
  - `test_ctrl_f_while_dock_hidden_re_shows_dock`: `workspace.selection_dock.hide()` first (Review Focus item 4) → after keyClick, dock visible, section expanded, field focused.
  - `test_bin_tab_disables_search_and_count`: stub `tabControl.currentIndex` to the Bin tab, call `holder.onSelect()` → `SearchBox.isEnabled()` False and `searchCount_lbl.isEnabled()` False.

- [ ] **Step 2: Run to verify failure**

Run: `python -m pytest tests/test_selection_panel.py -v -k "search or ctrl_f or bin_tab"`
Expected: FAIL — actions/methods missing

- [ ] **Step 3: Implement** the constant, two methods, wiring, and Bin-rule update.

- [ ] **Step 4: Run to verify pass**

Run: `python -m pytest tests/test_selection_panel.py -q`
Expected: PASS

- [ ] **Step 5: Lint and commit**

```bash
ruff check STDF-Viewer.py tests/test_selection_panel.py
git add STDF-Viewer.py tests/test_selection_panel.py
git commit -m "feat(ui): inline search with Ctrl+F focus and live n-of-m count (issue #69)"
```

---

### Task 8: Retranslate wiring

**Files:**
- Modify: `STDF-Viewer.py`
- Test: `tests/test_selection_panel.py` (extend)

**Interfaces:**
- Consumes: retranslate hook at `STDF-Viewer.py:534–538` (`ui.retranslateUi(self)` then `self.workspace.retranslate()`); section API.
- Produces:

```python
def _retranslateFiltersPanel(self) -> None
```

Sets every panel string via `self.tr(...)`: section titles (`"Tests"`/`"Wafers"` per current mode, `"Files"`, `"Temperatures"`, `"Sites & Heads"`, `"DUT"`), the `SITES`/`HEADS`/`SUPERSEDE`/`RESULT` sub-labels, the search placeholder, and re-runs `_updateSectionCounts()` (badge text formats). Called from the language-change path right after `self.workspace.retranslate()` (`:538`). Existing strings already translated elsewhere (`"Excluded: %d"`, tooltips) are untouched.

- [ ] **Step 1: Write the failing test** — `test_retranslate_updates_panel_strings` (pattern of `tests/test_workspace.py::test_change_language_retranslates_workspace` / the `monkeypatch.setattr(window, "tr", ...)` trick from `test_retranslate_updates_menu_and_dock_titles`): monkeypatch `holder.tr` to prefix `"T:"`, call `holder._retranslateFiltersPanel()` → `section_tests.title().startswith("T:")`, sub-label text starts with `"T:"`, placeholder starts with `"T:"`.

- [ ] **Step 2: Run to verify failure**

Run: `python -m pytest tests/test_selection_panel.py -v -k retranslate`
Expected: FAIL — method missing

- [ ] **Step 3: Implement** `_retranslateFiltersPanel` + the `:538` call.

- [ ] **Step 4: Run to verify pass**

Run: `python -m pytest tests/test_selection_panel.py -q`
Expected: PASS

- [ ] **Step 5: Lint and commit**

```bash
ruff check STDF-Viewer.py tests/test_selection_panel.py
git add STDF-Viewer.py tests/test_selection_panel.py
git commit -m "feat(ui): retranslate the filters panel (issue #69)"
```

---

### Task 6b: Selected-count section badges (user directive 2026-12-22, queued between Tasks 8 and 9)

**Files:**
- Modify: `STDF-Viewer.py`
- Test: `tests/test_selection_panel.py` (extend `TestSectionCounts`)
- Amend: `docs/superpowers/specs/2026-12-21-filters-panel-sections-design.md` (decisions bullet + acceptance criterion)

**User rulings 2026-12-22** (supersede the Task 6 "counts are totals" ruling for Files/Temperatures/Sites & Heads/DUT):
1. Files, Temperatures and Sites & Heads badges show the SELECTED count in the search bar's "n of m" form while anything is selected; when NOTHING is selected they show the plain total (the Task 6 look). The Tests/Wafers badge is UNCHANGED (totals + the Wafer-tab header swap stay exactly as Task 6 delivered) and the search count label itself is unchanged.
2. DUT badge = ACTIVE OPTIONS count "n of 4": (a) Supersede ≠ Default, (b) Result ≠ All, (c) Exclude-Aborted checked, (d) Match-Wafer-XY enabled AND checked (`isEnabled() and isChecked()` — a greyed-out control never counts). "N excl" (manual exclusions) still OVERRIDES the badge while exclusions exist; badge hidden (`setBadge(None)`) when neither applies.

**Interfaces:**
- Consumes: `CollapsibleSection.setCount/setBadge` (an explicit badge replaces the count; `setBadge(None)` falls back to the count), the checkbox dicts, `getSupersedeMode/getResultMode/isExcludeAborted/isMatchWaferXY`, `_updateExcludedDutsBadge`.
- Produces: `_updateSectionCounts` renders the three selected-count badges (plain total → `setCount(int)` with comma grouping, "n of m" → `setBadge(self.tr("%d of %d") % (sel, total))` — same pill; Files hidden at ≤ 1 file keeps its no-badge behavior); `_syncDutSelectionWidgets` renders the DUT "n of 4" / "N excl" badge.
- Live updates are free through the existing `clicked → onSelect` chain (`_updateSectionCounts` and `_syncDutSelectionWidgets` both run at the end of `onSelect`) — verified coverage: the temp/site/head/file checkboxes (`connectCheckbox`'s dict loop, re-run after every `refresh*Checkbox`), the `All` button, check/clear-all (`toggleSite` → `onSelect`), the three supersede + three result radios, `matchWaferXY_cb`, `excludeAborted_cb` and `excludedReset_btn` (`onResetExcludedDuts` → `onSelect`). No new connect needed.

- [ ] **Step 1: Write the failing tests** (extend `tests/test_selection_panel.py::TestSectionCounts`; the holder needs real-checkbox populations in the four `*_cb_dict`s — `isChecked()` is now read):

  - `test_selected_counts_show_n_of_m`: partial selection → `"1 of 2"` / `"2 of 3"` / `"3 of 5"`; full selection (still "anything selected") → `"2 of 2"`; nothing selected → plain totals `"2"`/`"3"`/`"5"`.
  - `test_dut_badge_counts_active_options`: UI defaults → badge hidden; greyed `matchWaferXY_cb` checked → still hidden; exclude-aborted → `"1 of 4"`; result ≠ All → `"2 of 4"`; supersede ≠ Default (+ matchXY now enabled while checked) → `"4 of 4"`; un-checking drops the count.
  - `test_dut_exclusions_override_active_options`: 2 exclusions + 2 engaged options → `"2 excl"` wins; exclusions cleared → `"2 of 4"`.
  - `test_live_toggles_update_section_badges`: real checkboxes wired `clicked → onSelect` (`functools.partial` — PyQt5 rejects a MethodType-over-SimpleNamespace slot); one click per section (file, temp, site, head, the real `excludeAborted_cb`) updates that badge live through the production chain; unchecking the last file → plain total.

- [ ] **Step 2: Run to verify failure**

Run: `python -m pytest tests/test_selection_panel.py -v -k "selected_counts or dut_badge_counts or exclusions_override or live_toggles"`
Expected: FAIL — badges show plain totals / hidden instead of "n of m"

- [ ] **Step 3: Implement** the selected-count rendering inside `_updateSectionCounts` (inline — the older holder suites bind the real method, so no new `self.`-helper) and the "n of 4" branch in `_syncDutSelectionWidgets`; add `getResultMode`/`isExcludeAborted` to the holder's MethodType binding list.

- [ ] **Step 4: Run to verify pass**

Run: `python -m pytest tests/test_selection_panel.py -q` → PASS; then the full suite (`python -m pytest tests/ -q`) → 1438 + 4 green.

- [ ] **Step 5: Lint and commit**

```bash
ruff check STDF-Viewer.py tests/test_selection_panel.py
git add STDF-Viewer.py tests/test_selection_panel.py docs/superpowers/specs/2026-12-21-filters-panel-sections-design.md docs/superpowers/plans/2026-12-21-filters-panel-sections.md
git commit -m "feat(ui): selected-count section badges (issue #69)"
```

---

### Task 9: Changelog + quality gates

**Files:**
- Modify: `CHANGELOG.md` (Unreleased → Added)
- Modify: `tests/test_workspace.py` (changelog contract test, house style: `test_unreleased_records_the_dockable_sidebar_and_stats`)

- [ ] **Step 1: Extend the changelog contract test** — add `test_unreleased_records_the_filters_refresh` asserting the changelog mentions `"Filters"` and `"#69"` in the Unreleased section (same file-read pattern as the existing test).

- [ ] **Step 2: Run to verify failure**

Run: `python -m pytest tests/test_workspace.py -v -k unreleased`
Expected: FAIL — new test fails before the entry exists

- [ ] **Step 3: Write the changelog entry** under `## [Unreleased] → ### Added`, house format (bold name + issue ref, one substantive paragraph): **Filters panel refresh** (issue #69) — one collapsible section idiom for Tests/Wafers, Files, Temperatures, Sites & Heads and DUT with count badges; dock title bar replaced by a drag-preserving grip strip; inline search with `Ctrl+F` focus and a live "n of m" count; 3 px accent-bar selection; persisted splitter sizes and section collapse states with double-click reset.

- [ ] **Step 4: Run to verify pass** — `python -m pytest tests/test_workspace.py -q` → PASS

- [ ] **Step 5: Full gates**

```bash
python -m pytest tests/ -q
ruff check deps STDF-Viewer.py tests
pylint deps/CollapsibleSection.py deps/customizedQtClass.py deps/SharedSrc.py deps/workspace.py deps/ui/stdfViewer_MainWindows.py
```

Expected: all green (CI lint does not cover `deps/*.py` root files — this local run is the gate, per repo convention).

- [ ] **Step 6: Commit**

```bash
git add CHANGELOG.md tests/test_workspace.py
git commit -m "docs(release): record the filters panel refresh in the changelog"
```

---

### Task 10: Design polish — spacing, DUT groups, card surfaces (user directive 2026-12-22, three screenshots)

**Files:**
- Modify: `deps/CollapsibleSection.py`, `deps/ui/stdfViewer_MainWindows.py`, `deps/workspace.py`, `STDF-Viewer.py` (Files-budget chrome measure only)
- Test: `tests/test_collapsible_section.py`, `tests/test_workspace.py` (extend); `tests/test_selection_panel.py`, `tests/test_temperature_ux.py` (six-child splitter + new DUT/margins constants)
- Amend: this plan's Task 10 section + the spec's design-polish ruling (in-commit)

**User report 2026-12-22 (three screenshots are the acceptance arbiter):** "too many
vertical spaces" (screenshot 1: Tests expanded — gaps everywhere; screenshot 2: ALL
collapsed — ~330 px slots per section); "DUT section subcategories (Supersede and
Result) misplaced" (screenshot 3: `SUPERSEDE` parked at the far right of the radio
row, `RESULT` off-dock, "Exclude Aborted" clipped at 340 px); "the CollapsibleSection
container has no background". "All must look modern and coherent."

**Root causes (controller-verified):**
1. Dead bands, two bugs: `rebalanceAfterCollapse` early-returns all-collapsed slack
   into the collapsed sections themselves (screenshot 2); and pre-fix PERSISTED sizes
   re-apply verbatim through `QSignalBlocker` at every launch (self-inflicted
   geometry). Fix: a trailing stretch sink child (`splitter_stretch`, weight 0 in the
   rebalance/default math) as the sixth `Selection_splitter` child, plus a deferred
   restore-time sanitize pass (collapsed restored > header + 8 px → pinned, slack →
   expanded peers proportionally / remainder to the sink).
2. DUT grid labels: `supersede_lbl` at (0, 3, 1, 2) and `result_lbl` at (2, 4) sat in
   trailing cells of stretched rows. Fix: caption-led wrapped groups in the
   SITES/HEADS house style; every objectName, connection and issue #210 semantic
   byte-identical.
3. No card surface: fix via a palette-role QSS wrapper (`QWidget#section_card`,
   `palette(base)` + `palette(mid)` 1 px border + 8 px radius; padding as real 8 px
   layout margins — QSS box padding does not reach plain-QWidget layouts). Header
   stays transparent; accent-bar delegate and SELECTION_TINT untouched.

**Six-child splitter audit (all fixed in this task):** `deps/workspace.py`
(`rebalanceAfterCollapse` sink routing, `_apply_default_splitter_sizes` weight-0 +
no-expanded pool sink, `_restore_splitter_sizes` accepts 6 and legacy 5 (zero-pad),
new `_sanitize_restored_geometry` deferred via `_sanitizeRestoredGeometry`);
`tests/test_selection_panel.py` (child-count assert + stretch asserts); the DUT-grid
tests target row-layout objectNames instead of grid coordinates; the stretch child's
size persists inside the six-value `Selection Splitter Sizes` payload (harmless —
validation accepts exactly 6, legacy 5 pads 0).

**Decisions pinned by tests:** handleWidth 8; card padding 8 (layout margins, ID-selector
QSS); FT/CP page + content layout margins 0 (the card is the only inset); DUT rows wrap
to fit 340 px (and 300 px offscreen) with no clipped control; temperatures grid
left-aligned like every other row.

- [x] **Step 1**: failing tests written (stretch sink, all-collapsed slack-below-last,
      restore self-heal legacy 5-value + all-collapsed dirty + clean 6-value round
      trip, DUT caption/group/fit/alignment, card surface, spacing constants) — RED
      verified (ImportError / behavioral failures).
- [x] **Step 2**: implemented (CollapsibleSection card + `make_stretch_child` +
      `stretch_child_index` + sink-aware rebalance; UI file: stretch child, handleWidth
      8, margin resets, temp row wrapper, DUT wrapped grid; workspace restore/sanitize/
      default-size; STDF-Viewer chrome measure + card padding addend) — GREEN.
- [x] **Step 3**: gates: full suite green; ruff + pylint (diffed against the 94376c1
      baseline) on every touched file.
- [x] **Step 4**: commit `fix(ui): coherent spacing, DUT groups and card surfaces in
      the filters panel (issue #69)`.

---

### Task 12: Split Sites & Heads; rename the DUT title (user rulings 2026-12-23, post-plan addition)

**Files:** `deps/ui/stdfViewer_MainWindows.py`, `STDF-Viewer.py`, `deps/workspace.py`,
`CHANGELOG.md`, spec + plan docs; tests `test_selection_panel.py`,
`test_workspace.py`, `test_latest_only_ui.py`.

**Scope:** the merged section becomes `section_sites` ("Sites") and
`section_heads` ("Heads") — own badges (Task 6b rendering), own All rows (the
Sites row keeps the site `-1` semantic; the Heads row is pure UI via
`toggleHeads` + `allHeads_cb`/`checkAllHeads`/`cancelAllHeads`), own persisted
states with the legacy `section_sites_heads` key mapping onto both at restore.
The DUT section's title becomes "Devices" (`section_dut` objectName unchanged —
the persistence key, so no migration). Splitter: seven children (six sections +
the Task 10 stretch sink) — full child-index audit again. Two Task 10 review
wording riders fold in (`_restore_splitter_sizes` docstring honesty; the
deferred-sanitize rationale — pre-show sizes are zeros, so an inline pass
no-ops).

**Commit:** `feat(ui): split Sites and Heads into independent sections (issue #69)`

---

### Task 13: Devices badge shows displayed/total devices (user rulings 2026-12-23, post-plan addition)

**Files:** `STDF-Viewer.py`, `deps/DataInterface.py` (thin public total
accessor), `CHANGELOG.md`, spec + plan docs; tests
`tests/test_selection_panel.py`.

**User rulings 2026-12-23** (supersede the Task 6b DUT-badge ruling):
1. The Devices section badge shows the count of DISPLAYED devices out of
   TOTAL devices for the checked files: `"x of y"` (via
   `self.tr("%d of %d")`, ungrouped — consistent with the other badges)
   while ANY filter hides devices (supersede mode, result filter,
   exclude-aborted, temperature split, manual exclusions — exactly the
   inputs of `_activeDutExclusion`); the PLAIN TOTAL when nothing is
   hidden (the house zero-selected rule).
2. The "n of 4" active-options form AND the "N excl" override RETIRE from
   the badge. The in-section "Excluded: N" label + Reset button are
   UNCHANGED (`_updateExcludedDutsBadge` stays as-is).
3. Hidden (`setBadge(None)` + no count) when nothing is loaded (total 0).

**Interfaces:** total devices come from a new thin PUBLIC
`DataInterface.getDutTotal(selectFiles=None)` over the cached
`_getDutRecords()` (the fids basis = `getCheckedFiles()`, the same basis
`_activeDutExclusion` uses, so the numbers match the views); displayed =
total − union(exclusion sets over fids) when `_activeDutExclusion()` is
not None, else total. Every filter control already routes
`onSelect → _syncDutSelectionWidgets`, and the final-review fix wave
added `_syncDutSelectionWidgets()` to the retranslate tail, so the badge
re-renders live and on language switch. Rendering path pinned to the
other sections': `setBadge(tr("x of y"))` while a gap exists, else
`setBadge(None)` + `setCount(total or None)`.

- [ ] **Step 1: Write the failing tests** (rewrite the T6b DUT-badge pins
  in `TestSectionCounts`): no filters → plain total; latest-only hides
  N → "x of y"; manual exclusions contribute to the gap; temperature-split
  filter contributes; exclude-aborted contributes; nothing loaded → badge
  hidden; a live `excludeAborted_cb` click updates the badge. The holder
  binds `getCheckedFiles`/`getCheckedTemperatures`/`_hasTemperatureFilter`/
  `_hasResultFilter`/`_activeDutExclusion`/`_dutBadgeCounts`; stubs carry
  a small explicit population (10 total devices, exclusions
  `{0: {7, 11}}` → "8 of 10").

- [ ] **Step 2: Run to verify failure** (`pytest -k dut_badge` etc. —
  expected: the old "n of 4"/"N excl" rendering fails the new pins).

- [ ] **Step 3: Implement** `DataInterface.getDutTotal` +
  `MyWindow._dutBadgeCounts` and replace the badge block inside
  `_syncDutSelectionWidgets` (`_activeDutExclusion` itself untouched —
  the views call it).

- [ ] **Step 4: Gates** — full suite (1466 ± test deltas), ruff on touched
  files, pylint on touched .py files diffed against the pre-task baseline
  blobs (zero NEW rule findings).

**Commit:** `feat(ui): show displayed device counts on the Devices badge (issue #69)`

---

### Task 15: Heads All-row fix + Devices radio trios inlined (user directives 2026-12-27, post-plan addition)

**Files:** `STDF-Viewer.py`, `deps/ui/stdfViewer_MainWindows.py`, spec +
plan docs; tests `tests/test_selection_panel.py`.

**User directives 2026-12-27:**

1. Checking only "All Heads" displayed nothing: the checkbox fired a bare
   `onSelect` while `getCheckedHeads()` reads ONLY the individual head
   checkboxes (Sites is immune — its All carries the semantic site `-1`).
   All Heads must DRIVE the checkboxes: `allHeads_cb.clicked` feeds its
   new checked state into `toggleHeads` (which flips every head checkbox
   and re-runs onSelect); `getCheckedHeads()` keeps reading the
   checkboxes only.
2. Each Devices radio TRIO returns to ONE row (SUPERSEDE: Default |
   Latest Only | Keep All…; RESULT: All | Pass Only | Fail Only). The
   caption rows, the Match-wafer row, the Excluded row and the
   Exclude-Aborted row keep their own rows. Shorten radio labels ONLY
   where the Task 10 offscreen measurement (340 px default / 300 px
   narrow) demands, in preference order: "Keep All (R&R)" → "Keep All"
   (tooltip keeps the R&R/GRR text), then "Pass Only"/"Fail Only" →
   "Pass"/"Fail". Radios keep objectNames, `resultModeGroup` exclusivity
   and issue #210 semantics. Renamed tr() strings fall back to English
   in zh until .qm regeneration (out of scope, per the plan's standing
   note).

**Tests:** `test_all_rows_drive_each_population_independently` drives the
REAL `connectCheckbox` wiring (not test-side mirrors) so the All-click
pin is red against the old no-op connect; `DUT_ROWS` 7 → 5 row names;
`TestDutGridGroups` re-pins the inlined grid (captions lead, trios in one
row, all controls visible, nothing clips at 340/300).

**Gates:** focused suites for the touched files green; before the second
commit the full suite, ruff `deps STDF-Viewer.py tests`, and pylint on
the touched .py files diffed against the 0039de0 baseline blobs (zero NEW
rule findings).

**Commits (in order):**
`fix(ui): all-heads toggle drives the head checkboxes (issue #69)` —
STDF-Viewer.py + tests/test_selection_panel.py only; then
`style(ui): inline the Devices radio trios (issue #69)` —
deps/ui/stdfViewer_MainWindows.py + tests/test_selection_panel.py + the
two docs.

---

### Task 16: Drop the redundant SITES/HEADS captions (user directive 2026-12-27, post-plan addition)

**Files:** `deps/ui/stdfViewer_MainWindows.py`, `STDF-Viewer.py`, spec +
plan docs; tests `tests/test_selection_panel.py`.

**User directive 2026-12-27:** for the "Sites" and "Heads" sections there
is no need to display the "SITES" and "HEADS" categories inside — since
the Task 12 split each section's TITLE already carries the identity, so
the inner small-caps captions are redundant. The Devices section's
`SUPERSEDE`/`RESULT` captions STAY (that section genuinely has two
groups).

**Work (TDD):** update the pinning tests FIRST — the Sites/Heads
membership tests drop `ui.sites_lbl` / `ui.heads_lbl` from the ancestor
lists and the heads test's absence block grows `not hasattr` asserts for
both; the retranslate test's sub-label tuple keeps only
`supersede_lbl`/`result_lbl` ("four grid sub-labels" → "two" in both
docstrings). Then remove the widgets: construction + `addWidget` +
`setText("SITES"/"HEADS")` lines in the UI file (the shared
`sub_label_font` local STAYS — the DUT captions still use it) and the two
`ui.sites_lbl.setText(...)` / `ui.heads_lbl.setText(...)` retranslate
lines. Layout after: each section's content = its All row + grid, flush
under the card top; nothing else moves.

**Gates:** full suite 1468 (no delta — this is removal), ruff `deps
STDF-Viewer.py tests`, pylint on STDF-Viewer.py +
deps/ui/stdfViewer_MainWindows.py diffed against the 2770bc1 baseline
blobs (zero NEW rule findings).

**Commit:** `style(ui): drop the redundant SITES/HEADS captions (issue #69)` —
STDF-Viewer.py, deps/ui/stdfViewer_MainWindows.py,
tests/test_selection_panel.py, spec + plan docs. Nothing else.

---

## Out of scope (do not pick up while executing)

- zh_CN translations for the new strings (`.qm` regeneration is a separate task),
- sibling issues #68/#70/#71 (tab bar, stats table, focus rings/status bar),
- any change to filtering/selection semantics, the stats dock, or the correlation picker.
