# ADR 0001 — Separate computation from the user interface

- Status: Accepted
- Date: 2026-12-15

## Context
FacadeLab needs an interactive browser UI (Streamlit) but also needs its
physics to be testable, scriptable and reusable. Mixing Streamlit calls into
the calculations would make the maths hard to unit test and tie it to a single
front end.

## Decision
Put all computation in a `facadelab/` package (`geometry`, `climate`,
`performance`, `optimizer`, `visualization`) that does **not** import Streamlit.
The UI lives only in `app.py` and depends on the package; the dependency never
points the other way. `visualization.py` returns Plotly figure objects rather
than rendering them, so it stays UI-agnostic too.

## Consequences
- The physics can be unit tested headlessly and reused from scripts or other
  front ends.
- A clear boundary makes contributions easier to review.
- Slight extra indirection: the UI must marshal session state into package
  objects (e.g. building a `FacadeGeometry` from widgets), which is accepted.
