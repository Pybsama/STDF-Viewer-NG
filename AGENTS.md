# AGENTS.md — STDF-Viewer-NG

*Written to orient coding agents (LLM or human) working in this repository —
what the project is, how it is gated, and how the code is organized so it can
be found again. Start here, then read the closest nested `AGENTS.md` for the
package you touch.*

---

## What this project is

**STDF-Viewer-NG** — a desktop viewer for semiconductor STDF test data
(PyQt5 GUI, pyqtgraph charts, an xlsxwriter Excel report exporter, a
Rust-accelerated STDF parser). It is the standalone new-generation
continuation of [noonchen/STDF-Viewer](https://github.com/noonchen/STDF-Viewer),
published under GPL-3.0-or-later with the original author's credit intact.

The project is maintained to a modern, high-quality standard:

- **Python 3.13**, managed end-to-end by [uv](https://docs.astral.sh/uv/) —
  dependencies install from the committed lock file (`uv sync --locked`);
  never `pip install` ad hoc.
- **Four enforced quality gates** (the CI job *Quality gates* — a pull
  request cannot merge without them): pytest with a coverage floor, ruff,
  pylint at 10.00/10, pyright at 0 errors.
- **Documentation as a first-class artifact**: module docstrings that state
  contracts, section banners that make code findable, design history in
  `docs/superpowers/`, and per-package `AGENTS.md` files.

## Commands

uv is the canonical toolchain; `make help` lists every target.

| command | does |
|---|---|
| `make install` | install dependencies from the committed lock file |
| `make run` | run the app from source |
| `make test` | pytest with coverage — floor **85 %** on `deps/exporter` |
| `make test-fast` | pytest, stop at first failure, no coverage |
| `make check` | **all CI gates, read-only**: test, lint-check, pylint, typecheck |
| `make format` / `make format-check` | ruff formatter on the gate paths (`deps/exporter deps/ui`) |
| `make lint-fix` / `make lint-check` | ruff with / without fixes |
| `make pylint` | pylint — score must stay ≥ 10.0 |
| `make typecheck` | pyright |
| `make rust-check` | cargo fmt check + clippy on `deps/rust_stdf_helper` |
| `make wheels` / `make briefcase-package-local` | build the Rust wheel / a native installer |

One area directly: `uv run pytest tests/exporter -q` (the exporter suite,
907 tests as of 2026-12-29). Everything: `uv run pytest -q`.

## Quality gates — CI job "Quality gates"

All four must stay clean after any change; `make check` runs them in one go:

```bash
uv run pytest --cov=deps/exporter --cov-report=term --cov-fail-under=85
uv run ruff check deps/exporter deps/ui
uv run pylint deps/exporter --fail-under=10.0
uv run pyright                       # 0 errors
```

- New or changed behavior needs tests. Exporter changes additionally keep
  the 85 % coverage floor and the 10.00 pylint score.
- The gates are scoped to the NG-owned paths (`deps/exporter`, `deps/ui`;
  ruff's include spans all of `deps/`). Code outside the scopes still must
  not regress — the commands above are the contract CI enforces.

## Code standards

- **Type hints and docstrings where they matter.** Every module opens with a
  docstring stating its role and any cross-module contract; every
  non-trivial function/method documents the *contract* (invariants, units,
  ownership, what must not happen) — not a narration of the code.
- **Keep the established layering.** The codebase separates spec from
  rendering (exporter: mixins build spec dicts, `writer.py` renders), pure
  math from I/O (`progress.py`, `correlation.py`, `helpers.py`), and data
  fetching from widgets (`DataInterface.py` feeds the charts). Follow it:
  don't smuggle workbook/GUI I/O into a pure layer, don't inline a renderer
  into a spec builder.
- **Never block the Qt event loop.** Long file reads, parses and exports run
  through the existing workers/threads and the `dataChannel` handshake —
  not inline in slots.
- **Naming.** New NG-owned code uses PEP 8 snake_case. Exception by ruling:
  `deps/exporter` keeps its legacy camelCase identifiers (pep8-naming rules
  unselected, pylint C0103 disabled) — do not "fix" the naming.
- **PyQt5, not Qt6.** Enums use the Qt5 names (`Qt.CursorShape`, not
  `CursorType`). Astroid cannot always introspect them, so a new pylint
  E1101 may need a targeted inline disable.
- **Formatting.** ruff format owns the style on the gate paths (line length
  100). Avoid unrelated reformatting so diffs stay reviewable.

## Finding code fast — file organization & comments

The repo is organized so a developer can jump straight to the right place:

- **One responsibility per module.** The module docstring says what lives
  there and what must not. When a module grows a second responsibility,
  split it out (the exporter did this three times: `writer`, `sheets`,
  `charts` out of the generator).
- **Section banners inside long files.** Function/class groups get labeled
  banners, so a search or a scroll lands in the right neighborhood first:

  ```python
  # ----------------------------------------------------------------------
  # report assembly
  # ----------------------------------------------------------------------
  ```

- **Issue-scoped territory banners in shared files.** When a feature's code
  must sit inside a larger or legacy file, it gets a loud banner naming the
  issue, what the block contains, and where the rest of the feature lives —
  see the `issue #70 — Test Statistics table additions` banner in
  `deps/customizedQtClass.py` for the pattern.
- **File header box.** New files start with the house header — module name,
  author, created/last-modified dates, copyright + GPL notice. Copy it from
  any sibling file.
- **Nested AGENTS.md files** document packages in depth; the closest file to
  the code you touch takes precedence:
  [deps/exporter/AGENTS.md](deps/exporter/AGENTS.md) (architecture, rulings,
  gates) → [deps/exporter/worksheets/AGENTS.md](deps/exporter/worksheets/AGENTS.md)
  (sheet-mixin conventions, how to add a sheet type).
- **Design history lives in `docs/superpowers/specs/` and `plans/`** — read
  it for the *why* behind the current shape; don't duplicate it in code
  comments.

## Repository layout

```
STDF-Viewer.py          # entry point (`make run`)
stdf_viewer/            # launcher package: what `python -m stdf_viewer` and Briefcase run
deps/                   # the application package
├── ui/                 #   Qt GUI — dialogs/ + generated forms/
├── panel/              #   panel modules: chart tabs, data tables, filters, stats panel + toolbar
├── exporter/           #   Excel report engine — **read its AGENTS.md first**
├── DataInterface.py    #   data layer: per-chart fetchers over the loaded STDF database
├── ChartWidgets.py     #   pyqtgraph chart widgets
├── theme.py            #   app theme
├── reporting.py        #   ReportingMixin — the window's export/report bridges
├── dut_selection.py    #   DutSelectionMixin — the DUT exclusion pipeline
├── dut_supersede.py    #   re-measure supersede matching (Keep-All-R&R, wafer (x, y))
├── temperature.py      #   Part-ID temperature tagging
├── correlation.py      #   Correlation-tab math (rank Spearman, OLS overlay)
├── rust_stdf_helper/   #   Rust (pyo3) STDF parser crate → wheel for Briefcase
└── …                   #   loading (StdLoader.py, loader.py), single-instance app
                        #   (ViewerInstance.py), shared Qt helpers
tests/                  # pytest suite; tests/exporter/ mirrors the exporter package
packaging/              # Briefcase packaging + wheelhouse
docs/ng/                # RELEASING.md (release procedure), MILESTONE-1-layout.md
docs/superpowers/       # specs/ + plans/ — design history
perf/ · scripts/        # benchmarks · dev scripts
```

## Git & pull requests

- **Branches** off `main`, named for the work: `feat/ui-p7-states-feedback`.
- **Commits** follow Conventional Commits with a scope — `feat(ui): …`,
  `fix(exporter): …`, `docs(exporter): …` — and cite the issue when one
  exists: `(issue #71)`.
- **Pull requests**: one logical change each; link the issue (`Fixes #123`);
  include screenshots or a short recording for visible UI changes; add
  user-facing changes to the `[Unreleased]` section of `CHANGELOG.md`
  (Keep a Changelog format); never bump a version number — the version is
  the git tag at release time, no file carries one.
- **CI**: the *Quality gates* job must be green. Merges into `main` are
  merge commits.
- **Releases** are tag-driven (a `v*` tag prepares draft installers built
  with Briefcase); the procedure is [docs/ng/RELEASING.md](docs/ng/RELEASING.md).

## License & credit

Everything is GPL-3.0-or-later (see [LICENSE](LICENSE)). The viewer descends
from noonchen's STDF-Viewer: keep the original author's credit intact and
never add code whose license is incompatible with the GPLv3. Contributor
workflow details: [CONTRIBUTING.md](CONTRIBUTING.md).
