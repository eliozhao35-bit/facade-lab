# Changelog

All notable changes to FacadeLab are documented here. The format is based on
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project aims
to follow [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.2.0] — 2026-12-16

Architectural visualization, interaction and interface-quality release. The
computational engine (geometry, climate, performance, optimizer) is unchanged;
all environmental equations and optimization objectives are preserved.

### Added
- **Interactive clickable elevation** in Design mode: clicking a panel cycles
  its aperture state (solid → 25% → 50% → 75% → solid), reproducing the
  original CMU Graphics interaction. Implemented with Streamlit's native
  Plotly `on_select` events (no third-party component, no CSS/JS hacks).
- **Authoritative design state** (`facadelab/appstate.py`): a single
  `DesignState` shared by all modes, with **undo/redo** and UI-independent
  interaction logic (panel cycling, generators, resize, candidate apply).
- **Three architectural views**: elevation, orthographic **axonometric**, and
  interactive **perspective**, plus a **single-panel detail preview** with
  dimensions. Distinct materials for opaque panels, glazing and shading.
- **3D camera framing** scaled to facade size so the whole facade is visible on
  load (previously a fixed eye distance clipped large facades).
- **Optimize interaction**: select a candidate from the Pareto plot or the
  table, see its geometry and a **baseline-vs-candidate** comparison, and
  **Apply to Design** to update the authoritative state (and downstream
  analysis). Applying reuses the aperture layout, so WWR is preserved.
- **Meaningful initial façade** (horizontal banding) instead of a blank wall.
- New tests: `test_appstate.py`, `test_visualization.py`, `test_app_optimize.py`
  and rewritten `test_app_design.py` covering clicks, undo/redo, views,
  candidate apply and cross-mode persistence.

### Changed
- **Layout**: project parameters and weather consolidated into a compact
  sidebar; the main visualization is prominent; the key metrics (WWR, gross
  area, aperture area, shading material, panel families) sit in a strip beside
  the visualization; methodology moved into a collapsed expander. Reduced
  vertical scrolling.
- Design editing moved from a matrix of dropdowns to the clickable elevation;
  generators/undo/redo are a compact toolbar.

### Fixed (carried from the prior unreleased fix)
- Pattern generators that appeared to do nothing, and stale grid-dimension
  state on resize, are resolved by the new `DesignState` model (the earlier
  keyed-selectbox `index=` overwrite no longer exists).

### Migrated
- All `use_container_width=...` arguments replaced with the supported
  `width="stretch"` form.

## [2.0.0] — 2026-12-15

First public release of FacadeLab as a standalone open-source project. A
browser-based rebuild and independent extension of the original CMU 15-112
parametric façade coursework (preserved separately, unmodified).

### Added
- **Modular computation package** (`facadelab/`) with no Streamlit dependency:
  - `geometry.py` — panel grid, aperture states, real geometric
    window-to-wall ratio, overhang/fin shading devices, 2D/3D geometry export,
    JSON (de)serialisation.
  - `climate.py` — EPW parsing with geographic metadata, pvlib solar position,
    and transposition of GHI/DNI/DHI onto the vertical façade plane
    (direct / sky-diffuse / ground-reflected).
  - `performance.py` — simplified geometric aperture shading, incident
    radiation, and SHGC-based transmitted-energy screening with annual,
    monthly and seasonal summaries.
  - `optimizer.py` — deterministic shading-depth sweep at fixed WWR, Pareto
    classification (gain vs shading material), uniform baseline comparison,
    and user constraints (depth, total material, unique panel families).
  - `visualization.py` — Plotly elevation, interactive 3D, monthly-radiation
    and Pareto figure builders.
- **Streamlit application** (`app.py`) with Design, Analyze and Optimize modes,
  CSV result export, JSON design export, cached weather/analysis, and an
  explicit screening disclaimer.
- **Test suite** (`tests/`) covering WWR, shading extremes, orientation vs
  incidence, zero-irradiance/night, equivalent-WWR, Pareto classification and
  the missing-weather policy; deterministic offline runs via a clearly-labelled
  synthetic test EPW fallback.
- **Project infrastructure**: MIT license, comprehensive README,
  `requirements.txt` / `requirements-dev.txt`, Streamlit Community Cloud
  deployment config (`.streamlit/config.toml`, `runtime.txt`), GitHub Actions
  CI (lint + tests), reproducible example design configurations, architecture
  decision records, and this changelog.

### Design logic retained from the original coursework
- Four-level panel aperture model and the symmetry, checkerboard, gradient and
  random pattern generators.

### Notes
- Weather datasets are **not** redistributed; users supply their own EPW.
- FacadeLab performs screening calculations, not validated building-energy or
  daylight simulation. See the README limitations section.
