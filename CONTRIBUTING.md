# Contributing to FacadeLab

Thanks for your interest in improving FacadeLab. This document explains how the
project is organised and what a good contribution looks like.

## Ground rules

- **Keep computation UI-independent.** Everything under `facadelab/` must not
  import Streamlit. The UI (`app.py`) depends on the package, never the other
  way around. This keeps the physics testable and reusable.
- **Document units and assumptions.** Every public function states its units
  (metres, W/m², kWh/m², degrees clockwise from north) and any modelling
  assumption. FacadeLab is a *screening* tool; do not present outputs as
  validated simulation.
- **Never fabricate weather.** The app and library must refuse to produce
  results when weather data is missing, rather than inventing it. Synthetic
  weather is allowed *only* inside tests and must be clearly labelled.
- **Do not commit** credentials, personal data, coursework logs, large binaries
  or weather datasets (`.epw` and friends are git-ignored).

## Development setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
```

## Before you open a pull request

1. **Add or update tests** for any behavioural change (`tests/`).
2. Run the checks locally — these mirror CI:
   ```bash
   ruff check .
   pytest
   ```
3. **Update `CHANGELOG.md`** under `[Unreleased]`.
4. If you make an architectural decision (new module, changed model, dependency
   choice), add a short record under `docs/adr/`.
5. Keep commits focused; write a clear message describing *why*, not just *what*.

## Style

- Python with **type hints** and **docstrings** on public functions/classes.
- Consistent naming: `snake_case` for functions/variables, `PascalCase` for
  classes. Prefer clear names over abbreviations.
- Small, single-responsibility functions. Linted with `ruff`.

## Reporting issues

Open a GitHub issue with a minimal reproduction: the design configuration (the
JSON export helps), the EPW location/metadata (not the file itself unless you
have redistribution rights), and what you expected versus what happened.

## Scope

FacadeLab intentionally stays small: no authentication, databases, LLM
integrations or heavy infrastructure. Advanced simulation belongs in dedicated
tools (EnergyPlus, Radiance); FacadeLab complements them at the screening stage.
