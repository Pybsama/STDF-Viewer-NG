# Filters panel — one section idiom, inline search, selection affordance, geometry persistence

Design for [issue #69](https://github.com/falbany/STDF-Viewer-NG/issues/69) (UI refresh P4).
Written 2026-12-21 after a brainstorming session; the section layouts were chosen from
mockups in `.superpowers/brainstorm/` (visual companion, session 89864).

## Intent and why

The 460 px Filters column stacks four different chrome idioms (dock title bar, two
`QGroupBox`es, an inner `QTabWidget`, plus a runtime-built temperature `QGroupBox`), which
reads as overlapping labels and wastes vertical space. This design collapses everything
into **one** collapsible-section idiom — chevron + 12 px semibold title + count badge —
moves search inline, makes selection visible under any highlight colour, and persists the
inner geometry that `window.saveState()` cannot capture.

## Goals / non-goals / anti-goals

**Goals** (all five sub-changes of issue #69):

1. One collapsible-section idiom for every group in the column.
2. The Filters dock keeps its stock classic title bar (amended 2026-12-22 — see
   "Dock title bar (kept classic)" below); the View-menu toggle and `Ctrl+Shift+F`
   are unchanged.
3. Search row: placeholder, inline clear, `⌘F` focus, live "12 of 1,234" count.
4. Selected row keeps a 3 px accent bar; condition column dimmed on unselected rows.
5. `Selection_splitter` sizes persist across restart; double-click on a handle resets.

**Non-goals** (sibling issues own these): tab bar restyle (#68), Test Statistics table
(#70), empty states/focus rings/status bar (#71), any behaviour change to filtering
semantics (wildcard search, site/head/file/test selection logic), a search box for the
wafer list (none exists today), and the Test Statistics dock's title bar.

**Anti-goals** (failure even if it works): introducing a *second* section idiom anywhere
in the column; breaking the View-menu toggle or its shortcut tests silently; losing
`objectName`s that runtime wiring depends on; regressing the Bin-tab disable rule for
search; regressing translation (`retranslate`) of any title the panel shows.

## Constraints

- PyQt5, entry point `STDF-Viewer.py`, generated UI at `deps/ui/stdfViewer_MainWindows.py`.
- **The generated UI file is edited directly** (decision below) — it is de facto source:
  no `.ui` files exist in the repo, and #199/#207/#210 committed direct edits. The old
  NG#1 rule "no generated UI file is edited" is superseded; update the module docstrings
  that still claim it.
- All new user-visible strings go through `tr()`, wired into the `retranslate()` paths.
  `deps/ui/transSrc.py` holds compiled `.qm` blobs with no `.ts` sources in the repo, and
  the established precedent (#199/#207/#210/#78) ships new `tr()` strings that fall back
  to English in the zh locale — this design follows that precedent; regenerating the
  blobs is a separate task, not part of #69. The anti-goal "regressing translation" means
  existing translated strings must keep translating, not that new ones need zh entries.
- Accessibility (issue tag): section headers are keyboard-operable (focusable, Space/Enter
  toggles) with `AccessibleName`s. Visible focus styling itself belongs to #71 — coordinate,
  don't duplicate.
- Quality gates: ruff + pylint must pass locally on every touched `deps/*.py` root module
  (CI lint only covers `deps/exporter` and `deps/ui`).
- Changelog: one Unreleased entry, house style.

## Decisions already made

User decisions (from the brainstorm):

- **Wafer swap**: when the Wafer tab is selected, the wafer list replaces the test list
  *inside the same section* — the section header adapts to "Wafers N" (my reading of
  "the list replaces the list", not objected to during playback).
- **DUT options** get their own dedicated collapsible section (not merged into
  Sites & Heads).
- **Sites & Heads merged section** = option A: small-caps `SITES` / `HEADS` sub-labels;
  the tri-state `All` + check/clear buttons sit on the SITES row; heads keep no bulk
  controls (behaviour identical to today's tabs). Count badge = sites + heads.
- **DUT section** = option A: labeled rows (`SUPERSEDE`, `RESULT`), no bordered boxes;
  excluded-DUTs chip + Reset row inside; header badge shows "N excl" only while
  exclusions exist.
- **Default collapse state**: Tests expanded; Files, Sites & Heads, DUT start collapsed
  with just the counts visible (also after Reset Layout).
- **Dimming scope**: nothing dims on test rows (rows carry only number + name — the
  issue's "condition column" does not exist in the NG data model); the 3 px accent bar
  alone marks selection there. Wafer rows dim their trailing file-id segment on
  unselected rows.
- **Dock title bar**: **update 2026-12-22 (user ruling after live testing)** — the
  stock QDockWidget title bar STAYS. A custom grip-only strip was built first (6 px,
  then 24 px with explicit event forwarding) but remained too small and unreliable to
  drag, so the classic "Filters" title bar — the battle-tested drag/dock/float path —
  was restored. This supersedes both the grip-strip decision below and the issue's
  literal blank-widget prescription.
- **Design polish**: **update 2026-12-22 (user ruling, three screenshots — Task 10)**:
  after live testing the user reported "too many vertical spaces", "DUT subcategories
  (Supersede and Result) misplaced" and "the CollapsibleSection container has no
  background", and ruled the panel must look modern and coherent. Decisions:

My calls (vetoable, marked in the plan):

- **Stretch sink child** (Task 10 mechanism, implements the 2026-12-22 design ruling):
  `Selection_splitter` gains a sixth, trailing child — a
  plain, minimum-0, vertically-Expanding widget (`splitter_stretch`). The collapse
  rebalance and the default-size math treat it as weight 0 (sections keep priority):
  whatever no section may take — an all-collapsed sidebar's freed space, the
  leftover when every expanded peer sits at its floor — lands in the sink BELOW the
  last section, never as dead bands between the 28 px headers.
- **Self-healing restore** (Task 10, same ruling): configs persisted before the fix
  carry dead bands inside `Selection Splitter Sizes`. At startup the restore accepts
  the six-value shape and the legacy five-value shape (zero-padding the sink value),
  then a sanitize pass pins every COLLAPSED section restored taller than header + 8 px
  back to its header height and re-assigns the slack to the expanded peers
  proportionally (rounding remainder to the sink). Expanded sections keep their
  restored sizes. The pass runs deferred (next event-loop turn) so it heals the
  geometry Qt's first-layout rescale produces, not the pre-show approximation. Live
  window resizes still rescale the splitter proportionally (Qt fundamental) — the
  startup heal is the contract, not continuous pinning.
  - **DUT grid = caption-led groups** (supersedes the "issue #210 grid coordinates
    kept" note from the Task 4 table): the small-caps `SUPERSEDE` / `RESULT`
    captions LEAD their groups in the SITES/HEADS house style; controls are
    compact, left-aligned rows that wrap instead of spreading across stretched
    columns. Reading order: SUPERSEDE → Default | Latest Only → Keep All (R&R) →
    Match wafer dies by (X, Y) → Excluded chip + Reset (hidden until exclusions) →
    RESULT → All | Pass Only → Fail Only → Exclude Aborted. Every `objectName`,
    connection and issue #210 semantic survives; the row structure only changes
    layout membership. Measured with the bundled JetBrains Mono at the app default
    size, every row fits a 300 px dock except the unwrappable "Match wafer dies by
    (X, Y)" checkbox (297 px), which fits the default 340 px dock with ~25 px to
    spare; the layout's honest minimum width keeps the dock from being dragged into
    clip territory for every other row. The temperatures grid gets the same
    left-aligned trailing-spacer treatment (it used to spread edge to edge).
    — **update 2026-12-27 (Task 15, user directive)**: each radio TRIO sits
    on ONE row again (the wrap had split Default | Latest Only from
    Keep All (R&R) and All | Pass Only from Fail Only); re-measured offscreen
    at the 340 px default and the 300 px narrow budget, the inlined rows hold
    the default width at full hint size only after the pre-authorized
    `supersedeKeepAll_rb` shortening "Keep All (R&R)" → "Keep All" (the
    R&R/GRR explanation stays in its tooltip; the measured result trio fits
    both budgets at 275 px so "Pass Only"/"Fail Only" kept their labels). At
    300 px the supersede trio joins the pre-existing Match-row exception
    (squeezed, right edges inside the content) and the layout's ~338 px
    honest minimum keeps live drags above clip territory.
  - **Card surface**: each section's content is wrapped in a card — `palette(base)`
    fill, 1 px `palette(mid)` border, 8 px radius — via palette-role QSS on a
    wrapper (`QWidget#section_card` ID selector so the rule never cascades into the
    content's children; QSS box padding does not reach plain-QWidget layouts, so the
    padding is the wrapper layout's 8 px contents margins). The header stays
    transparent; the accent-bar delegate and SELECTION_TINT visuals are untouched.
  - **Spacing scale**: `Selection_splitter` handleWidth 10 → 8 (the handle IS the
    inter-section gap); the card padding is the ONLY inset — the page/content
    layouts (FT/CP pages, Files, Temperatures, Sites & Heads, DUT) drop their old
    10 px / style-default margins to 0, collapsing the screenshots' ~30 px stacked
    insets to a single 9 px card edge-to-content inset. — **update 2026-12-23
    (Task 14, user directive)**: LEFT only, the dock's `Selection_splitter` carries
    an 8 px left contents margin (`FILTERS_DOCK_LEFT_MARGIN_PX`, deps/workspace.py,
    applied in `Workspace.__init__`) so the dock's content sits off the window edge
    by the measured right-side dock→tab gap (6 px main-window dock-area spacing +
    2 px QTabWidget pane inset = 8 px to the tab page content); the vertical
    stacking is untouched.
- **Temperatures becomes its own fifth collapsible section** between Files and
  Sites & Heads (it is a runtime-built `QGroupBox` pinned to `Selection_splitter`
  today). Visibility rule preserved: hidden until ≥ 2 temperature groups; when it
  appears it starts collapsed with its count badge showing the group count. The empty
  section itself is built by the UI file so the splitter has a stable child count at
  `Workspace` init; runtime only fills it.
- Section headers show **total** counts (model/checkbox counts), never filtered counts;
  only the search row shows "n of m". — **update 2026-12-22 (user ruling, Task 6b)**:
  reversed for the checkbox sections — Files, Temperatures and Sites & Heads badges show
  the SELECTED count in the search bar's "n of m" form while anything is selected and fall
  back to the plain total when nothing is; Tests/Wafers keeps the plain total (the search
  row still owns the test list's "n of m"). The DUT badge counts the options engaged away
  from their defaults as "n of 4" (supersede ≠ Default, result ≠ All, exclude-aborted,
  match-wafer-XY enabled AND checked — a greyed-out control never counts); the "N excl"
  manual-exclusion badge still overrides while exclusions exist, and the badge hides when
  neither applies. — **update 2026-12-23 (user rulings, Task 13, supersedes the Task 6b
  DUT-badge ruling)**: the Devices badge shows the DISPLAYED device count over the TOTAL
  for the checked files ("x of y", via `tr("%d of %d")` ungrouped) while ANY filter hides
  devices — supersede mode, result filter, exclude-aborted, temperature split, manual
  exclusions, exactly the inputs of `_activeDutExclusion`; the PLAIN TOTAL when nothing is
  hidden (the house zero-selected rule, rendered through `setCount` like the other
  sections' totals); hidden when nothing is loaded (total 0). The "n of 4"
  active-options form and the "N excl" override retire from the badge; the in-section
  "Excluded: N" label + Reset stay untouched (`_updateExcludedDutsBadge` unchanged).
- `⌘F` expands the Tests section first if it is collapsed, then focuses the field.
- Collapse/expanded state persists alongside splitter sizes; Reset Layout restores the
  default collapse states too.
- Selection affordance is implemented as a **new opt-in delegate subclass** applied only
  to `TestList` and `WaferList` — `StyleDelegateForTable_List` is shared by four other
  views and must not change behaviour.

## The design

### CollapsibleSection widget

One new widget class (suggest `deps/customizedQtClass.py`, which already hosts the custom
Qt classes and is in the quality gates; a new module is acceptable):

- Header row: chevron (`⌄` expanded / `›` collapsed), 12 px semibold title, right-aligned
  count badge. The **whole header** is clickable; it is a focusable widget handling
  Space/Enter; exposes `AccessibleName` ("Tests, 1234 tests, expanded").
- API sketch: `setTitle(str)`, `setCount(int | None)`, `setBadge(str | None)` (badge text
  like "3 excl" replaces the count when present), `setContent(QWidget)`,
  `setCollapsed(bool)`, `collapsed` property, `collapsedChanged` signal,
  `retranslate()` support.
- Collapsed = content hidden; the section's minimum height becomes the header height.
- Themed from `deps/theme.py` palette (same accent family as `SELECTION_TINT`).

### Panel structure

`Selection_splitter` (vertical, `childrenCollapsible=False` — dragging can never destroy
a section; only the chevron collapses) holds five sections, top to bottom:

| Section | Content | Count badge | Visibility |
|---|---|---|---|
| Tests / Wafers | stacked: `TestList` + search row ↔ `WaferList` | source-model rows; wafer rows in CP mode | always |
| Files | file checkbox grid (existing scroll area) | loaded files | hidden until > 1 file (unchanged) |
| Temperatures | temperature checkbox grid | group count | hidden until ≥ 2 groups (unchanged) |
| Sites & Heads | `SITES` row (existing two-state `All` + ✓/✕ buttons) + 4-per-row site grid, hairline, `HEADS` + head grid | sites + heads | always |
| DUT | `SUPERSEDE` radios, match-wafer (X, Y), `RESULT` radios + exclude-aborted, excluded-DUTs chip + Reset | displayed/total devices while filters hide any, else the plain total (Task 13 ruling); hidden when nothing is loaded | always |

Preserved invariants:

- `objectName`s that runtime wiring and tests use survive: `test_selection`'s children
  (`TestList`, `SearchBox`), `file_selection`'s grid, `gridLayout_site_select`,
  `gridLayout_head_select`, `gridLayout_temp_select`, `Selection_splitter`,
  `Selection_stackedWidget`, the DUT widgets (`supersede*_rb`, `result*_rb`,
  `matchWaferXY_cb`, `excludedDuts_lbl`, `excludedReset_btn`).
- The stacked-widget index semantics (`STDF-Viewer.py` `onSelect`: index 1 on Wafer tab)
  are unchanged — the swap just happens *inside* the first section now.
- Bin-tab rule: `TestList` + search stay disabled on the Bin tab (the separate
  `ClearButton` disappears; the inline clear disables with the field).
- Site bulk controls keep their current semantics: the two-state `All`, check-all and
  clear-all affect sites only (no new tri-state reflection — that would be a behaviour
  change, which the anti-goals forbid).
- Height caps die with the group boxes: `file_selection`'s 81 px cap, the
  `site_head_selection` 110 px cap and the dynamic `selectionHeight` computation are
  removed. The deliberate issue-#202 scroll budget does **not** die: the Files section
  content keeps its scroll area and `MAX_VISIBLE_FILE_ROWS` logic (pinned by
  `tests/test_file_selection_layout.py`), and the site grid keeps its scroll area —
  "size naturally" applies only where no budget exists. Collapsed ≈ header height.
- The UI file builds **all five sections up front**, including an empty, hidden
  Temperatures section, so `install_workspace` (which runs before the runtime builders)
  sees a stable child count of 5; runtime only populates/updates the temperature grid.
  Splitter-size restore validates against that stable count.

### Dock title bar (kept classic — update 2026-12-22)

**Reversed by user ruling after live testing.** The build first replaced the default
title bar ("Filters" + float/close buttons) with a custom grip-only strip (6 px, then
24 px with explicit mouse-event forwarding to the dock's own handlers), but the strip
stayed too small and unreliable to drag. The stock title bar is restored: dragging it
moves/docks/floats the dock exactly as before, the dock keeps its `windowTitle()`
"Filters" feeding the View-menu action text, tooltips, `retranslate()`, screen readers
and the existing tests, and the View-menu toggle, `Ctrl+Shift+F`, `reset_layout` and the
stats dock are untouched. The section headers remain the panel's visual anchor.

### Search row

Inside the Tests section content, under the list (as the mockup): magnifier icon,
placeholder `Search tests…`, inline trailing clear (`×`), and a live badge
`12 of 1,234` shown only while the field has text — proxy row count vs source row count
(`proxyModel_list` vs `sim_list`; wafer mode has no search row, as today). A small
`⌘F`/`Ctrl+F` hint sits at the field's right, rendered with `_shortcut_label()`'s
NativeText form. The `Search:` label and `ClearButton` are removed from the UI file; the
`Ctrl+F` window-level action (no conflicts exist today) triggers expand-then-focus.

### Selection affordance

New `SelectionListDelegate(StyleDelegateForTable_List)`, set only on `TestList` and
`WaferList`:

- Selected row: 3 px accent bar painted at the row's left edge (accent =
  `SELECTION_TINT`), so selection survives desaturated highlight fills.
- Test rows: full-opacity text, no dimming — rows are `"<TEST_NUM>\t<TEST_NAME>"`
  (plus `#<pmr>` for MPR; `getTestItemsList`, `deps/DatabaseFetcherRust.py`), the
  issue's "condition column (`glxy_pin2`)" does not exist in the NG data model, and the
  user chose to dim nothing there.
- Wafer rows: the trailing file-id segment is painted at reduced alpha on unselected
  rows (per-segment painting with eliding; test rows keep the default text painting).

### Geometry persistence

`WorkspaceConfig` (`deps/SharedSrc.py`, next to `layout_state`) gains persisted fields for:

- `Selection_splitter.sizes()` (validated on restore: length must match the current
  child count, otherwise ignored),
- per-section collapsed flags (keyed by section `objectName`).

Saved in `Workspace.save_layout()` next to the dock state; restored in `Workspace.__init__`
only when the dock-state restore succeeded, else defaults. `reset_layout` clears both and
re-expands per the default collapse states. Double-clicking any splitter handle resets
sizes to defaults (custom `QSplitterHandle` via a small `QSplitter` subclass that also
re-balances sizes after a chevron collapse so freed space flows to expanded sections).

### Generated-UI restructure

`deps/ui/stdfViewer_MainWindows.py` builds the five `CollapsibleSection`s directly
(precedent: #199/#207/#210 edits with comments), reusing the existing leaf widgets and
grid layouts inside the section contents. Runtime code that must follow:

- `STDF-Viewer.py`: `_buildTemperatureSelectionUI` populates the empty section the UI
  file built (no runtime widget creation in the splitter);
  `_buildFileSelectionScrollUI`, `refreshSiteCheckbox`, `refreshHeadCheckbox`
  keep working via preserved `objectName`s; every `Selection_splitter` child-index use
  (`flexIndex` at ~1207, `indexOf(file_selection) + 1` at ~1246, the height computation
  at ~1340–1356) is re-derived from `splitter.widget(i)` lookups instead of positions.
- `deps/workspace.py`: hide the selection dock's title bar; keep everything else; update
  the NG#1 docstring note.
- Section titles, sub-labels and search strings enter `deps/ui/transSrc.py`; the window's
  `retranslate()` updates sections (dock titles already handled by `Workspace.retranslate`).

### Sections split and rename (update 2026-12-23)

Task 12 (user rulings, 2026-12-23):

- The merged **Sites & Heads** section is **two independent collapsible
  sections** — `section_sites` ("Sites") and `section_heads` ("Heads"), each
  with its own selected-count badge, its own All/check/cancel row, its own
  collapse state and persisted geometry. The **Sites All row keeps the legacy
  semantic**: All checked ⇒ site `-1` joins `getCheckedSites()` (the data
  filter reads that value). The Heads All row is pure UI (new widgets
  `allHeads_cb` / `checkAllHeads` / `cancelAllHeads`, a `toggleHeads` mirror
  of `toggleSite`). A pre-split config's states, saved under the merged
  `section_sites_heads` key, map onto BOTH new sections at restore.
  — **update 2026-12-27 (Task 15, issue #69 fix)**: "pure UI" never meant
  "no-op" — the Heads All row DRIVES the head checkboxes:
  `allHeads_cb.clicked` feeds its NEW checked state into `toggleHeads`,
  which flips every head checkbox and re-runs onSelect
  (`getCheckedHeads()` still reads only those checkboxes — there is no
  `-1` analog for heads; the site `-1` semantic stays on the Sites All).
- The **DUT section's title reads "Devices"** (coherence with the other
  sections). Its objectName stays `section_dut` — the persistence key — so
  pre-rename configs restore without migration. Domain "DUT" terminology
  elsewhere (the Excluded label, stats columns) is unchanged.
- The splitter carries seven children since the split (six sections + the
  Task 10 stretch sink); `DEFAULT_COLLAPSED` keys follow.
- **SITES / HEADS captions removed** — **update 2026-12-27 (Task 16, user
  directive)**: post-split each section's title already carries the identity, so the
  small-caps `SITES` / `HEADS` sub-labels inside `section_sites` / `section_heads`
  are gone — each section's content is now its All/check/cancel row + grid, flush
  under the card top. The Devices section keeps its `SUPERSEDE` / `RESULT` captions
  (it genuinely has two groups); the shared small-caps caption font lives on for
  them.

## What's left to the builder

- `CollapsibleSection` class placement, exact API names, chevron rendering, badge styling.
- QSS/stylesheet details for header hover/focus states (theme-aware; #71 owns general
  focus rings).
- The collapse→size-rebalance mechanics of the splitter subclass.
- Delegate paint internals (segment metrics, alpha values, elide order).
- Persistence field naming/format in `WorkspaceConfig` (must round-trip through the
  existing settings file safely; corrupt values fall back to defaults).
- Test file organisation (extend `tests/test_workspace.py` per the issue; new test
  modules for the section widget, search count, delegate and persistence).

## Acceptance criteria

From the issue, plus the decisions above:

- [ ] Tests / Files / Temperatures / Sites & Heads / DUT all use one `CollapsibleSection`
      implementation (chevron + title + count); sections default-collapsed per the table.
- [ ] Dock keeps the stock title bar (user ruling 2026-12-22 — the grip strip was
      discarded); drag / dock / float work as before; View-menu toggle works;
      `Ctrl+Shift+F` unchanged; stats dock untouched.
- [ ] Search: placeholder, inline clear, `⌘F` (expands Tests if collapsed, then focuses),
      live `n of m` only while filtering; Bin-tab disable rule preserved.
- [ ] Selected-count badges (Task 6b, user ruling 2026-12-22): Files / Temperatures /
      Sites & Heads headers show the selected count as "n of m" while anything is selected
      and the plain total otherwise; Tests/Wafers keeps the plain total; badges update live
      through the existing `clicked → onSelect → _updateSectionCounts` chain. The DUT
      header shows displayed/total devices while any filter hides devices and the plain
      total when nothing is, hidden when nothing is loaded (Task 13, user rulings
      2026-12-23 — supersedes the "n of 4" / "N excl" badge forms; the in-section
      "Excluded: N" chip + Reset are unchanged).
- [ ] Wafer mode swaps the section content and header to `Wafers N`; wafer rows get the
      same accent-bar treatment.
- [ ] Selected row: 3 px accent bar; wafer rows dim their file-id segment when
      unselected; test rows keep full-opacity text; other list/table views unaffected.
- [ ] Splitter sizes + section collapse states persist across restart and restore;
      double-click on a handle resets sizes; Reset Layout restores default states.
- [ ] Sites and Heads are independent sections (own badges, own All rows, own
      persisted states; the legacy merged key maps onto both); the DUT section's
      title reads "Devices" with its objectName (and persistence key) unchanged.
- [ ] Headers keyboard-operable with accessible names.
- [ ] All new strings translated; `retranslate` covers sections.
- [ ] `tests/test_workspace.py` updated and green; new unit tests for the sections,
      search count, delegate and persistence; ruff + pylint clean locally on touched
      root modules.
