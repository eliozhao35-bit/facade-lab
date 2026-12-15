# ADR 0003 — Never fabricate weather data

- Status: Accepted
- Date: 2026-12-15

## Context
Environmental results are only meaningful relative to a real climate. If the
app silently generated placeholder weather when none was supplied, it would
produce authoritative-looking but meaningless numbers.

## Decision
The library and app **require** a user-supplied EPW. `performance.facade_radiation`
and `optimizer.sweep_shading` raise `ValueError` when weather is missing; the UI
shows a prompt and produces no results. Weather datasets are **not** bundled or
committed (provider redistribution terms vary); `.epw` and related extensions
are git-ignored. Synthetic weather is permitted **only** inside the test suite
and is clearly labelled as test scaffolding in `tests/conftest.py`.

## Consequences
- No misleading results without real data.
- Users must obtain their own EPW (links provided in the README).
- Tests remain deterministic and offline via the labelled synthetic fallback,
  without weakening the app's no-fabrication guarantee.
