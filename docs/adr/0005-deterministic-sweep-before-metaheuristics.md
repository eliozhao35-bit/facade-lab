# ADR 0005 — Deterministic sweep + Pareto before advanced optimisation

- Status: Accepted
- Date: 2026-12-15

## Context
Shading optimisation could use metaheuristics (genetic algorithms, simulated
annealing). Those add dependencies, randomness and tuning, and obscure *why* a
result was chosen — unhelpful for a screening tool whose value is transparency.

## Decision
Start with a **deterministic grid sweep** over overhang and fin depths at a
fixed window-to-wall ratio, score each candidate on two minimised objectives
(annual transmitted gain, shading-material area), and report the
**non-dominated (Pareto-optimal)** set. Enforce user limits (max depth, max
total material, max unique panel families) by excluding infeasible candidates.
Do not assign artificial exposure differences to coplanar panels; only real
shading geometry differentiates designs.

## Consequences
- Results are reproducible and explainable; the trade-off surface is legible.
- The search is bounded and fast for the screening use case.
- Advanced optimisers can be added later behind the same objective/constraint
  interface if a concrete need arises (recorded in a future ADR).
