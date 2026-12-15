# ADR 0002 — Position FacadeLab as screening, not validated simulation

- Status: Accepted
- Date: 2026-12-15

## Context
Solar-gain results can easily be mistaken for validated building-energy or
daylight simulation. FacadeLab uses simplified geometry (rectangular shadow
bands, direct-beam-only shading, single SHGC) and no thermal model. Overstating
accuracy would be misleading and potentially harmful if used for sizing or
compliance.

## Decision
State clearly, in the README, the in-app disclaimer, and module docstrings,
that FacadeLab performs **first-order screening** for early-stage comparison,
and enumerate the specific simplifications. Keep the modelling intentionally
simple and transparent rather than adding unvalidated complexity.

## Consequences
- Users can trust the tool for *relative* comparisons and intuition-building.
- The documentation burden is higher: assumptions must be kept in sync with the
  code (enforced socially via CONTRIBUTING and ADRs).
- Full simulation is explicitly out of scope and deferred to dedicated tools.
