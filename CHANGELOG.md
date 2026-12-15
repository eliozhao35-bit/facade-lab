# Changelog

All notable changes to FacadeLab are documented here. The format is based on
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project aims
to follow [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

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
