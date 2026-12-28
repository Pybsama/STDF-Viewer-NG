# Test Statistics table — tabular figures, two-line identity, sortable header, Cpk chip, toolbar

Design for [issue #70](https://github.com/falbany/STDF-Viewer-NG/issues/70) (UI refresh P5),
written 2026-12-28 after a brainstorming session. The numbers are the payload of this
table, so alignment and density matter more than decoration. Target mockup:
`docs/design/issues/p5-stats-table.png` on branch `docs/ui-refresh-issues` ("AFTER" panel).

## Intent and why

The stats table is the report card of the app, but it reads like a debug dump: decimal
points drift because every cell is centred proportional text, four identity facts cram
into one header string, nothing is sortable, the Cpk warning is a raw background colour
with the number left to fend for itself, and the table needs a horizontal scrollbar at
the default width. This design makes the numbers align vertically, gives each row a
two-line identity, adds a sortable muted uppercase header, renders Cpk as a coloured
chip that always prints its value, and puts a small toolbar (title, row count, copy,
export, column chooser, density) above the table. The shared `dataTable` view keeps
serving Bin Summary / Wafer / Correlation tabs correctly.

## Goals / non-goals / anti-goals

**Goals** (all seven items of issue #70):

1. Right-aligned tabular figures for numeric columns; left-aligned text columns.
2. Two-line identity cell (`1136 · sim3 ref` semibold / `Head 1 · All Sites · File 0`
   muted, smaller) with the full string as tooltip.
3. 28 px comfortable rows, 8 px horizontal cell padding, 1 px row separators instead of
   zebra for this table.
4. Uppercase small muted header, sortable with a caret, stable across re-selections.
5. Cpk rendered as a chip (pass / amber / red) that always prints the number and honours
   `cpk_thrsh`.
6. Toolbar: title that follows the active tab, row-count badge, copy selection as TSV,
   export selection to xlsx, column chooser, density toggle (comfortable/compact).
7. Last column stretches: no dead space, no horizontal scrollbar at the default width.
8. **New `Cp` column in the stats table** (user ruling 2026-12-28 during mockup review —
   not in the original issue): the on-screen table gains a Cp column between Fail Num
   and Cpk, matching the xlsx report's Test Statistics sheet (which already carries
   formula-based Cp in column J, Cpk in K), chipped with the same bands as Cpk. The
   real `Min` and `Max` columns stay in the table too (the issue's own mockup dropped
   them for width; the user ruled they stay).

**Non-goals**: any change to the statistics themselves beyond the new Cp column — the
issue-#30 per-(file, temperature) row semantics stay untouched; any change to
full-report xlsx export output or
its data path (the exporter keeps reading `DataInterface`, never the model); restyling
the other tables (`datalogTable`, `dutInfoTable`, `rawDataTable`, `fileInfoTable`); the
states/feedback scope of sibling issue #71 (empty states, focus rings, status bar); the
stats dock's title bar; regenerating `transSrc.py` translation blobs (new `tr()` strings
follow the established English-fallback precedent); a settings-dialog entry for density
(session-only per "Decisions"); pinning a hard-coded font family for numeric cells.

**Anti-goals** (failure even if it works): Bin/Wafer/Correlation tables regressing
(canonical bin order scrambled, 35 px bin rows lost, horizontal header shown where
hidden); sort desynchronising rows from their identity labels; exports changing bytes;
the horizontal scrollbar returning for the default column set at the default window
width; Cpk signalled by colour alone; the Fail-Num red marker or its white text
regressing; new user-visible strings bypassing `tr()`/`retranslate()`.

## Constraints

- PyQt5, Qt5 enum naming (`Qt.AlignmentFlag.AlignRight`, `CursorShape` — not Qt6 names);
  astroid cannot introspect the Qt enums, so any new E1101 needs a targeted inline
  disable following house style.
- Post window-split layout: the model and delegates live in `deps/customizedQtClass.py`
  (`TestStatisticTableModel` at :781, `BinWaferTableModel` at :875,
  `StyleDelegateForTable_List` at :55); the stats rendering lives in
  `deps/panel/stats_panel.py` (`updateStatTableContent`); view/model wiring lives in
  `deps/panel/data_tables.py` (`init_DataTable`); the table widget and its layout live in
  the generated form `deps/ui/forms/stdfViewer_MainWindows.py` (`dataTable` inside
  `groupBox_stats` / `verticalLayout_2`, ~:831–845). The issue's `STDF-Viewer.py` line
  numbers are stale — its pointers map onto these files.
- The generated form file is edited directly (established decision, #69 design): it is
  de facto source; no `.ui` files exist in the repo.
- The `dataTable` view is SHARED: stats tabs (Info/Trend/Histo/PPQQ) install
  `TestStatisticTableModel` (`tmodel`); Correlate/Bin/Wafer install `BinWaferTableModel`
  (`bwmodel`). Everything added must behave per-model, not per-view-only.
- `updateStatTableContent` re-fills and re-installs the model on every selection change;
  sort, hidden columns, density and badge must survive or be deliberately reset there.
- All new user-visible strings go through `tr()` wired into the window's `retranslate()`
  paths (English fallback in zh locale is the accepted precedent).
- Header-case transform (uppercase) must be display-only: exports and tooltips keep the
  original header strings.
- Quality gates: ruff + pylint clean locally on every touched `deps/*.py` root module
  (CI lint only covers `deps/exporter` and `deps/ui` — `customizedQtClass.py` and
  `theme.py` are invisible to CI lint).
- Changelog: one Unreleased entry, house style. Branch: `feat/ui-p5-stats-table`, PR
  targets `main` directly (supersedes the earlier "stack on refactor/ui-dialogs" plan —
  PR #85 merged into main as `a992994` on 2026-12-28, and the branch already contains
  that merge).

## Decisions already made

User decisions (from the brainstorm; scope = "implement all" — items 1–7 including the
full toolbar):

- Full toolbar ships in this pass (title + badge + copy + export + column chooser +
  density toggle), not deferred.
- **Cp column ships in this pass** (user ruling 2026-12-28): placed between Fail Num
  and Cpk (mirroring the xlsx sheet's J/K order), formatted exactly like Cpk
  (`∞` when σ = 0, `N/A` when undefined, else the float format), chipped with the same
  three bands as Cpk. **`Min` and `Max` stay in the table** (user ruling — the issue's
  mockup dropped them; consequence accepted: at narrow window widths the horizontal
  scrollbar can return, since 12 content columns + identity do not always fit).
- **Cp semantics**: Cp requires BOTH limits (two-sided definition) — one-sided tests
  render `N/A`; σ = 0 with both limits renders `∞`; NaN limits render `N/A`.
- Zebra is dropped in favour of 1 px separators for this table (mockup AFTER shows flat
  rows with hairlines); the global `alternate-background-color` QSS stays untouched for
  every other view and is neutralised per-view for `dataTable`.
- Sorting ships on the stats model only; Bin/Wafer/Correlate stay unsortable.
- Export selection writes xlsx, reusing the exporter package's worksheet machinery over
  the already-rendered model content (never re-queries `DataInterface`).
- Branch/PR strategy as in Constraints.

My calls (vetoable — say so during plan review and they change):

- **Identity line 1 content**: `test_num · test_name` from the row's own data. The
  mockup's `sim3 ref → Simule_3` suffix is read as illustrative filler, not a new data
  source; the name shown is the same string the Test Name column shows.
- **Identity label prettification**: line 2 normalises `Head1` → `Head 1`,
  `Site3` → `Site 3`, `File0` → `File 0`, and appends the temperature segment verbatim
  when the #30 split is active (`… · 125°C`). The raw un-normalised string is what the
  tooltip shows.
- **Identity is a real first content column, not a vertical-header paint trick**
  (supersedes the original vertical-header decision; raised by the builder-check
  reviewer because the approved mockup shows a sort caret on TEST, which a
  `QHeaderView` cannot host): the model parses the `" / "`-joined vertical-header
  strings at `setVHeader` time (every segment is app-generated — the format is
  `"test_num / HeadN / All Sites|SiteN[ / FileN][ / temp]"` from
  `DataInterface.getTestStatistics` :1227) and synthesizes **column 0** from the parsed
  identity: line 1 `test_num · test_name` semibold, line 2 the prettified segments
  muted/smaller, full raw string as tooltip. `columnCount()` becomes `colLen + 1` when
  identity is active and stays `colLen` when it is not — `BinWaferTableModel` labels
  never match the identity shape (segment 0 numeric, segment 1 `Head…`), so
  Correlate/Bin/Wafer keep their vertical headers and single-line world untouched. The
  stats path hides the vertical header entirely. No `DataInterface` change, so the
  full-report exporter cannot drift.
- **The Test Name data column hides by default** on stats tabs (identity line 1 already
  carries name + number — showing both wastes width the new Cp/Min/Max columns need);
  it stays in the model content and comes back via the column chooser. Sorting keys
  include Test Name regardless of visibility; **export-selection** always writes the
  full model rows (hidden columns included) so a file artifact never silently loses
  data, while **copy** stays WYSIWYG (exactly the selected cells as displayed).
- **TEST (identity, column 0) is sortable**: in-model sort key =
  (test_num numeric, test_name, then the remaining identity segments in order), then
  the data-column rules below. The caret in the mockup is real.
- **Hidden-column lifetime**: one session-scoped map keyed by untranslated header NAME
  (indexes shift with MPR/FTR column sets), applied after every refill — hiding Unit
  then re-selecting does not un-hide it; never persisted to settings; the stats tabs
  share one map and Correlate keeps its own (5 fixed columns); the chooser button
  disables on Bin/Wafer where the horizontal header is hidden anyway.
- **Cp data path**: `SharedSrc.calc_cpk` already computes `CP = T / (6·σ)` as a
  discarded intermediate — it now returns `(mean, sdev, CP, Cpk)`; the three
  `DataInterface` call sites (:93, :124, :854) unpack and store `CP`, and the two
  `tests/exporter/test_hooks.py` call sites update mechanically. `getTestStatistics`
  inserts `"Cp"` between `"Fail Num"` and `"Cpk"` in `HHeader` and formats the row
  value exactly like Cpk (`∞` σ=0, `N/A` undefined, else float format). `getTestCpkList`
  and the sim_list marker stay Cpk-only.
- **Numeric font**: cells inherit the app font (`settings.gen.font`, default
  JetBrains Mono — bundled). Tabular alignment comes from right-alignment + the mono
  default; a user who picks a proportional font has opted out of pixel-perfect columns.
  No font pinning.
- **Numeric-column classification by untranslated header name**, computed per refresh in
  `StatsPanelMixin` from `d["HHeader"]` (before `tr()`) and handed to the model as a set
  of column indexes — MPR/FTR columns shift indexes, so nothing is hard-coded. Numeric
  (right-aligned): Low Limit, High Limit, Fail Num, Cp, Cpk, Average, Median, St. Dev.,
  Min, Max. Text/left: Test Name, Unit, Pattern Name, PMR Index, Logical/Physical/
  Channel Name. Identity (column 0) left-aligned.
- **In-model sort** (no proxy model): `TestStatisticTableModel.sort()` permutes content
  rows AND their parsed identity labels in tandem; numeric-aware keys (`N/A`/`∞` sort
  last in both directions, numbers compare as floats, text case-insensitively). A proxy
  would break `StyleDelegateForTable_List`'s model-type dispatch and every direct
  `model.content` consumer. `setSortingEnabled(True)` is toggled in
  `updateStatTableContent` per active model; the current sort indicator is re-applied
  after every refill so sorting survives re-selections.
- **Cpk bands**: red `cpk < min(1.0, thrsh)`; amber `cpk < thrsh` (so amber occupies
  `[min(1.0, thrsh), thrsh)` when `thrsh > 1.0` and vanishes when the user sets a
  lenient threshold); neutral otherwise. A lenient `cpk_thrsh` is never overridden by
  the hard 1.0 ceiling. `N/A` and `∞` render plain, no chip. Chip colours are new
  constants in `deps/theme.py` as translucent tints over `palette(base)` (amber family
  of `UNKN_DUT_COLOR` #FE7B00, red family of `FAIL_DUT_COLOR` #CC0000, a muted green for
  the pass band per the mockup), legible in both themes; text stays palette-driven.
- **Cpk cell treatment**: the whole-cell background colouring for low Cpk moves INTO the
  chip (chip carries the colour; cell background returns to normal; the model's
  low-Cpk `BackgroundRole`/`ForegroundRole` branches retire), and the chip delegate
  installs on **both the Cp and Cpk columns** (indexes computed per refresh; both bands
  honour `cpk_thrsh` identically); the Fail-Num cell keeps its existing background +
  white-text treatment untouched.
- **Header styling**: uppercase + size via the `QHeaderView::section` QSS (scoped so
  other headers keep today's look — `dataTable` gets a dedicated header class/selector);
  muted colour from `palette(mid)` (a supported QSS role in this app's QSS, unlike the
  tool-tip roles); uppercase transform applied in the model's `headerData`
  (`DisplayRole` uppercases for latin strings; zh glyphs are unaffected by `.upper()`)
  so sorting keys, tooltips and exports keep the original strings.
- **Toolbar lives in the form** (`verticalLayout_2`, inserted above `dataTable`,
  objectName `stats_toolbar` — house precedent of direct form edits), wired at runtime in
  `init_DataTable`/`StatsPanelMixin`: semibold title label (`stats_title`) whose text
  follows the active tab (Test Statistics / Correlation / Bin Summary / Wafer),
  row-count badge (`stats_count_badge`, "N rows"), stretch, then copy / export / column
  chooser / density tool buttons with `AccessibleName`s and tooltips.
  — **update 2026-12-28 (E ruling after launch testing; supersedes the strip):** the
  form row is GONE — the controls live in a vertical rail runtime-built inside the
  table's viewport (`StatsToolbarController` builds badge + icon-only buttons,
  left-anchored full-height, `palette(button)` backing, `RAIL_WIDTH = 30`), re-anchored
  on viewport resizes, glyphs re-rendered on `PaletteChange` so the ink follows the
  theme. The badge shows the bare count ("N"; tooltip "N rows"). The identity delegate
  takes `left_inset = RAIL_WIDTH` so line 1/2 clear the rail. The rail is visible on
  every tab (bin/wafer keep the chooser + density buttons disabled). No dock-title
  redundancy (the title label died with the strip).
- **Copy**: the selected cell grid as TSV on the clipboard (rows newline-separated,
  cells tab-separated); button disabled while selection is empty. Header row is not
  included (exact selection only).
- **Export selection**: file dialog defaulting to `stats_selection.xlsx`; writes one
  sheet with the headers (original case) + the selected rows' full model content
  (identity, Test Name and hidden columns included), via the `deps/exporter` worksheet
  helpers reading the model content — the full-report exporter contract is untouched.
  Works for every tab's model.
- **Column chooser**: a checkable-action menu rebuilt when headers change (per tab),
  `setColumnHidden` per column; session-only, never persisted; at least one column
  always visible (a last-visible action cannot be unchecked).
- **Density toggle**: comfortable 34 px / compact 28 px default-section heights (the
  issue's "28 px" predates the two-line identity — two lines need ≈32 px to breathe;
  user reviewed both at the mockup, 2026-12-28), **both keep the two-line identity**
  (compact tightens leading and font by ≈1 px per line; it never collapses to
  single-line), session-only, stats tabs only (bin/wafer keep 35 px, correlate keeps
  25 px); comfortable is the default each session.
- **Sort indicator reset on model switch**: switching to a bwmodel tab clears the
  indicator and disables sorting; switching back re-enables and re-applies the last
  stats sort (kept in the mixin, not persisted).

## The design

### Model: `TestStatisticTableModel`

- `setVHeader` parses each label into `(line1, line2, raw)` via the shape match above;
  when any label parses, the model enters **identity mode**: `columnCount()` returns
  `colLen + 1`, content column 0 is synthesized (DisplayRole → line 1, an
  `IdentityLine2Role` → line 2, `Qt.ToolTipRole` → the raw string, two-line paint via
  the delegate below), and content columns shift by one (`data()` maps view column
  `c > 0` to `content[row][c-1]`; `headerData` section 0 → "Test"). When nothing
  parses, the model behaves exactly as today — `BinWaferTableModel` (Correlate/Bin/
  Wafer) never enters identity mode and keeps its vertical header.
- `setNumericColumns(indexes: set[int])` drives `data()`'s `TextAlignmentRole`
  (right+vcenter for numeric, left+vcenter otherwise) and `headerData`'s
  `TextAlignmentRole` (same alignment per section — header labels sit over their
  numbers' edge, as in the mockup).
- `headerData` uppercases `DisplayRole` strings for this model only.
- `sort(column, order)` as decided above; emits the appropriate layout-change signals.
  `flags`/background/foreground behaviour untouched.
- `BinWaferTableModel` inherits nothing new behaviourally: its labels never match the
  identity shape; it gains no numeric-column set (all cells keep
  `AlignCenter` today — leave bwmodel alignment centre, matching its button-like coloured
  cells; only the stats model is re-aligned).

### Identity delegate: `StatsIdentityDelegate(StyleDelegateForTable_List)`

- Installed on **column 0** of `dataTable` (setItemDelegateForColumn) on the stats
  path; subclasses the shared selection delegate so highlight mixing survives.
- Paints line 1 semibold (app font, palette(text)) and line 2 ≈11 px palette(mid),
  each elided, density-aware leading (comfortable/compact per the density decision).
  `Test Name` column cells keep the plain text paint.
- Tooltips are standard content tooltips (`Qt.ToolTipRole` from the model) — no header
  tooltip machinery needed. The stats path sets `verticalHeader().setVisible(False)`;
  Correlate/Bin/Wafer paths keep it visible exactly as today.

### Cpk chip delegate: `StatsCpkDelegate(StyleDelegateForTable_List)`

- Subclasses the shared selection delegate so highlight mixing behaviour is preserved;
  installed per-column (`setItemDelegateForColumn`) on the **Cp and Cpk** columns only
  on the stats path (re-installed each refresh since the indexes shift with MPR/FTR;
  other columns keep the view-level `StyleDelegateForTable_List`).
- Paints the pill (rounded rect, tint fill from the band rule, value text centred,
  palette-contrast text), then defers selection paint to the parent class. `N/A`/`∞`
  pass through unchipped.
- The model stops colouring the Cpk cell background (chip owns it); Fail-Num cell
  colouring is untouched.

### Toolbar and view wiring

- Form: `stats_toolbar` QWidget strip above `dataTable` in `verticalLayout_2` with the
  widgets from the decisions list; `objectName`s pinned for tests and QSS.
- `deps/panel/data_tables.py` `init_DataTable`: install the identity + chip delegates'
  factories (per-column installation happens per refresh), build toolbar buttons'
  behaviours (copy/export/chooser/density), connect
  `horizontalHeader().sortIndicatorChanged` to the model's sort when sorting is enabled.
- `deps/panel/stats_panel.py` `updateStatTableContent`: per branch — stats path sets
  numeric columns, re-installs the identity delegate on column 0 and the chip delegate
  on Cp/Cpk, enables sorting, re-applies the stored sort, hides the vertical header,
  applies the name-keyed hidden-column map (Test Name hidden on first show), sets the
  34/28 px density, updates title ("Test Statistics") and badge; correlate/bin/wafer
  paths disable sorting + clear the indicator, restore the visible vertical header,
  keep their heights (25/35 px), and set their own title/badge; every path refreshes
  the chooser menu and the row count.
- QSS (`deps/theme.py` APP_QSS additions, scoped to `dataTable`/`stats_toolbar`):
  transparent alternate-background, `gridline-color: palette(mid)` with
  `Qt.Underline` grid style for horizontal-only hairlines, toolbar/badge/button
  styling consistent with `QToolBar` idiom already in APP_QSS, sortable-header arrow
  styling if the default caret needs it.

### Export selection

- New small helper (placement — `deps/exporter/` vs `deps/panel/` — is a builder call;
  if it lands in `deps/exporter/`, CI lint covers it) that takes headers + selected rows
  and writes a one-sheet xlsx via the existing writer helpers; toolbar handler gathers
  `selectionModel()->selectedRows/columns`, resolves visible columns, and calls it.

## What's left to the builder

- Exact QSS values (chip tints per theme, header letter-spacing if any, caret look,
  badge pill radius/padding) — legibility in light + dark themes is the gate.
- `StatsIdentityDelegate` paint internals (metrics, elide order, two-line baselines,
  compact-mode leading).
- Sort key details (locale-aware collation if trivially available; stable tie-break by
  original row index).
- Toolbar icon set (reuse existing in-repo icons where present; otherwise Qt standard
  icons or simple glyphs — no new binary assets required by this design).
- Test file organisation (new `tests/test_stats_table.py` model/delegate/toolbar tests
  in the offscreen style of `tests/conftest.py`; extend `tests/test_theme.py` for the
  QSS additions).
- Whether `headerData` uppercase is better painted in the horizontal header view than
  returned by the model (either is acceptable; keep sorting keys and exports on raw
  strings).

## Acceptance criteria

From the issue, sharpened by the decisions above:

- [ ] Numeric columns right-aligned; decimal points align vertically across rows with
      the default (JetBrains Mono) font; text columns left-aligned; header labels align
      to their column's edge.
- [ ] The stats table shows the full default column set: Test (identity), Unit, Low
      Limit, High Limit, Fail Num, **Cp**, Cpk, Average, Median, St. Dev., Min, Max —
      Cp present and chipped like Cpk; `calc_cpk` returns the 4-tuple and its callers
      (3 `DataInterface` sites, 2 `test_hooks.py` sites) unpack it.
- [ ] Identity renders as a real column 0: two lines (semibold `num · name`, muted
      prettified `Head/Sites/File/temp` line), raw string in tooltip; the vertical
      header is hidden on stats tabs and untouched on Correlate/Bin/Wafer; Test Name
      hides by default and returns via the chooser.
- [ ] Row height 34 px comfortable / 28 px compact via the toolbar toggle, stats tabs
      only, both keeping the two-line identity; bin/wafer keep 35 px, correlate 25 px.
- [ ] Header uppercase, small, muted; sortable with a visible direction caret on stats
      tabs including **TEST** (sort key: test_num → name → remaining segments);
      numeric-aware ordering with `N/A`/`∞` last; sorting permutes rows WITH their
      identity cells; sort survives re-selection and refreshes; Bin/Wafer/Correlate
      tabs show no sorting and keep canonical order.
- [ ] Cp/Cpk chips: three bands per the decided rule honouring `cpk_thrsh`, value
      always printed, `N/A`/`∞` unchipped, legible in both themes; Fail-Num marker
      unchanged; the model's old low-Cpk cell colouring is gone.
- [ ] Copy puts the selected grid as TSV on the clipboard; export selection writes the
      selected rows (full model content — identity, Test Name and hidden columns
      included) to a user-chosen xlsx without re-querying `DataInterface`; both
      disabled/no-op sensibly with empty selection.
- [ ] Column chooser hides/shows columns by header NAME (survives refreshes and
      MPR/FTR index shifts), never hides the last visible column, session-only,
      disabled on Bin/Wafer.
- [ ] Title + row-count badge track the active tab; badge counts model rows.
- [ ] Last column stretches; no dead space; the horizontal scrollbar stays away
      whenever the content fits — accepted that with Min + Max + Cp it may appear on
      narrow windows (user ruling 2026-12-28 keeps those columns).
- [ ] Full-report xlsx export output unchanged (byte-identical content — its Cp column
      is its own pre-existing formula column; it reads `DataInterface`, never the
      model).
- [ ] Bin/Wafer/Correlate tables remain correct (order, colours, heights, visible
      vertical header); zebra still present on all other views.
- [ ] New strings `tr()`-ed and `retranslate()`-covered; accessibility names on toolbar
      buttons.
- [ ] New offscreen pytest coverage (identity parse + column-0 synthesis, sort keys,
      alignment, chip bands, Cp math, TSV builder, chooser/density/badge wiring);
      suite green; ruff + pylint clean locally on every touched root `deps/*.py`
      module; changelog entry in Unreleased.

## v2 ruling (2026-12-28, after launch testing — user-approved mockup)

Bin Summary, Wafer and Correlation join the stats-table language:

- **Real header lines with bare values**: `getBinStatistics`/`getWaferStatistics`
  cells stay self-labelled in `DataInterface` (the legacy wafer-map exporter reads
  them verbatim); the display layer (`bw_bare_table`, `deps/panel/stats_toolbar.py`)
  derives the header line — fixed columns Yield→Excluded (+ WAFER_ID for wafers) and
  the union of per-bin columns — with bare values under them. Bin names move into
  header tooltips; missing columns render an em-dash.
- **Identity column 0 from their own label shapes** (`split_bw_label`, in
  `deps/customizedQtClass.py`): bin family / prettified scope, wafer id, correlation
  pairs split at " × " — the vertical header is retired on every tab;
  `BinWaferTableModel` gains identity mode (columnCount +1, tuple cells shifted,
  right-aligned values, left-aligned identity).
- **The rail, hairlines and the 34/28 px density apply on ALL tabs** (supersedes the
  earlier "rail stats-only" ruling — that complaint targeted the old coloured-cell
  layout); the density toggle is enabled everywhere; legacy 35/25 px heights retire.
- **Bin colour fills stay** (they carry meaning); no Cp/Cpk chips on this data.
  Correlation sorting is NOT in scope this round (the mockup's caret was
  aspirational) — a named follow-up.

## Wafer counting-mode fix (2026-12-28, user-reported data divergence)

The Wafer Map tab's stats table disagreed with the chart legend: the 2026-12-16
parity ruling made the MAP and the xlsx sheets count each die once at its latest
measurement (`dedupe_wafer_coords`), but `getWaferStatistics` kept counting every
record. Fix: the stats row applies the same dedupe (default), with
Total/Pass/Failed/Unknown classified over the deduped dies via `BIN_PF` (the
exporter KPI rule); Superseded/Excluded stay record-level counts. A persisted
Settings checkbox (`Wafer Statistics: Per die (latest measurement)`,
`gen.wafer_stats_per_die`, default ON) restores the legacy all-measurements
counting; the tooltip explains both modes. Scope: Wafer Map tab only — Bin
Summary's chart and table both count DUT records, so they already agree.
`getWaferStatistics`/`getBinStatistics` now also emit the `HHeader` line (fixed
columns + the union of bins, bin names in `HHeaderTips`); their self-labelled
`Rows` shapes are untouched for the exporter.
