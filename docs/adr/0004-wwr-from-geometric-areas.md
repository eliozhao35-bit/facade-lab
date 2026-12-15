# ADR 0004 — Compute WWR from real geometric areas

- Status: Accepted
- Date: 2026-12-15

## Context
The original coursework reported an averaged "openness" index (a mean of 0/25/
50/75 panel levels). That index is not the window-to-wall ratio architects and
performance specialists expect, and it conflates panel count with glazed area.

## Decision
Compute window-to-wall ratio as the sum of actual aperture opening areas
divided by the gross wall (face) area. Each aperture is a centred rectangle
whose area equals `fraction × panel_area`, so WWR is a true area ratio and is
independent of the chosen panel dimensions.

## Consequences
- WWR matches the standard architectural definition and is comparable across
  designs and panel sizes.
- The equivalent-WWR constraint in optimisation becomes a precise, testable
  property (candidates reuse the aperture layout, so WWR is identical).
- The four-level aperture model from the coursework is retained, now mapped to
  real opening fractions rather than an index.
