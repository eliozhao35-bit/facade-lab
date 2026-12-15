"""Optimizer: baseline comparison, parameter sweeps and Pareto classification.

This module is UI-independent.

Approach (deliberately simple before advanced)
----------------------------------------------
1. Baseline: a UNIFORM facade (every panel the same aperture state) whose WWR
   matches the user's design target as closely as the discrete states allow.
2. Candidates: shading-device configurations (overhang depth, fin depth)
   explored by a DETERMINISTIC grid sweep. All candidates share the SAME
   aperture layout as the baseline, so WWR is identical across the comparison
   by construction (equivalent-WWR constraint).
3. Objectives: minimise annual transmitted solar gain (kWh/m^2) AND minimise
   shading material consumption (m^2). These trade off against each other.
4. Pareto front: classify the non-dominated candidates.

Why shading, not per-panel exposure
------------------------------------
Coplanar panels on one flat facade with no context geometry receive the same
sky, so this optimizer does NOT invent spatial exposure differences between
coplanar panels. Differentiation comes only from real shading geometry
(overhangs/fins), which is physically justified.

User-defined limits
-------------------
Candidates violating any of these limits are excluded from the sweep:
  - max shading depth (m) on overhang and fin,
  - max total shading material area (m^2),
  - max number of unique panel families (distinct aperture states used).
"""

from __future__ import annotations

import copy
from collections.abc import Sequence
from dataclasses import dataclass, field

import numpy as np

from .climate import WeatherData
from .geometry import APERTURE_FRACTIONS, FacadeGeometry, ShadingDevice
from .performance import facade_radiation


def uniform_facade_for_wwr(
    rows: int, cols: int, target_wwr: float
) -> list[list[int]]:
    """Build a uniform aperture grid whose WWR is closest to ``target_wwr``.

    Because every panel shares one aperture state, WWR equals that state's
    opening fraction. We pick the state whose fraction is nearest the target.
    """
    best_state = min(
        APERTURE_FRACTIONS,
        key=lambda s: abs(APERTURE_FRACTIONS[s] - target_wwr),
    )
    return [[best_state for _ in range(cols)] for _ in range(rows)]


@dataclass
class Candidate:
    """One evaluated shading configuration.

    Objectives are stored so lower-is-better for both (minimisation).
    """

    overhang_depth: float
    fin_depth: float
    transmitted_kwh_m2: float       # objective 1 (minimise)
    shading_material_m2: float      # objective 2 (minimise)
    wwr: float
    unique_families: int
    is_baseline: bool = False
    pareto: bool = False
    mean_shading_fraction: float = 0.0


def pareto_front(points: Sequence[tuple[float, float]]) -> list[bool]:
    """Classify 2-objective MINIMISATION points as Pareto-optimal or not.

    Parameters
    ----------
    points : sequence of (obj1, obj2)
        Both objectives are minimised.

    Returns
    -------
    list[bool]
        ``True`` at index i iff point i is non-dominated. A point p is
        dominated if some other point q is <= p in both objectives and < p in
        at least one. Duplicate identical points are all kept as non-dominated
        (none strictly dominates another).
    """
    n = len(points)
    flags = [True] * n
    for i in range(n):
        pi = points[i]
        for j in range(n):
            if i == j:
                continue
            pj = points[j]
            if (pj[0] <= pi[0] and pj[1] <= pi[1]
                    and (pj[0] < pi[0] or pj[1] < pi[1])):
                flags[i] = False
                break
    return flags


@dataclass
class OptimizationResult:
    """Full sweep outcome with baseline and Pareto classification."""

    baseline: Candidate
    candidates: list[Candidate]
    target_wwr: float
    rows: int
    cols: int
    constraints: dict = field(default_factory=dict)

    @property
    def pareto_candidates(self) -> list[Candidate]:
        return [c for c in self.candidates if c.pareto]


def sweep_shading(
    geom: FacadeGeometry,
    weather: WeatherData,
    shgc: float = 0.4,
    overhang_depths: Sequence[float] | None = None,
    fin_depths: Sequence[float] | None = None,
    max_shading_depth: float = 1.0,
    max_total_material: float = float("inf"),
    max_unique_families: int = 4,
    albedo: float | None = None,
) -> OptimizationResult:
    """Deterministic grid sweep over shading depths at fixed WWR.

    The baseline is the user's current facade (as supplied in ``geom``). Every
    candidate reuses that exact aperture layout, so WWR is identical across the
    whole comparison. Only overhang and fin depths vary.

    Parameters
    ----------
    geom : FacadeGeometry
        Current design; its aperture layout and orientation are reused.
    weather : WeatherData
        Required EPW-derived weather.
    shgc : float
        Glazing SHGC for transmitted-energy objective.
    overhang_depths, fin_depths : sequences of float, optional
        Grid values (m) to sweep. Default: 0..max_shading_depth in 5 steps.
    max_shading_depth : float
        Upper limit (m) applied to both overhang and fin depth. Values above
        it are dropped from the grid.
    max_total_material : float
        Candidates whose shading material area exceeds this (m^2) are excluded.
    max_unique_families : int
        Candidates using more distinct aperture states than this are excluded.
        (The layout is fixed, so this mainly validates the baseline layout.)
    albedo : float, optional
        Ground albedo override.

    Returns
    -------
    OptimizationResult
    """
    if weather is None:
        raise ValueError("Weather data is required for optimization.")

    if overhang_depths is None:
        overhang_depths = list(np.linspace(0.0, max_shading_depth, 5))
    if fin_depths is None:
        fin_depths = list(np.linspace(0.0, max_shading_depth, 5))

    overhang_depths = [d for d in overhang_depths if 0 <= d <= max_shading_depth]
    fin_depths = [d for d in fin_depths if 0 <= d <= max_shading_depth]

    target_wwr = geom.window_to_wall_ratio()

    def evaluate(overhang: float, fin: float) -> Candidate:
        g = copy.deepcopy(geom)
        g.shading = ShadingDevice(overhang_depth=overhang, fin_depth=fin)
        res = facade_radiation(g, weather, shgc=shgc, albedo=albedo)
        return Candidate(
            overhang_depth=overhang,
            fin_depth=fin,
            transmitted_kwh_m2=res.annual_transmitted_kwh_m2,
            shading_material_m2=g.shading_material_area(),
            wwr=g.window_to_wall_ratio(),
            unique_families=g.unique_panel_families(),
            mean_shading_fraction=res.mean_beam_shading_fraction,
        )

    # Baseline = current design (no imposed shading change): evaluate as-is.
    baseline = evaluate(geom.shading.overhang_depth, geom.shading.fin_depth)
    baseline.is_baseline = True

    candidates: list[Candidate] = []
    for od in overhang_depths:
        for fd in fin_depths:
            cand = evaluate(od, fd)
            if cand.shading_material_m2 > max_total_material:
                continue
            if cand.unique_families > max_unique_families:
                continue
            candidates.append(cand)

    # Pareto classification over the feasible candidates.
    pts = [(c.transmitted_kwh_m2, c.shading_material_m2) for c in candidates]
    flags = pareto_front(pts)
    for c, f in zip(candidates, flags, strict=True):
        c.pareto = f

    return OptimizationResult(
        baseline=baseline,
        candidates=candidates,
        target_wwr=target_wwr,
        rows=geom.rows,
        cols=geom.cols,
        constraints={
            "max_shading_depth_m": max_shading_depth,
            "max_total_material_m2": max_total_material,
            "max_unique_families": max_unique_families,
            "shgc": shgc,
        },
    )


def verify_equivalent_wwr(result: OptimizationResult, tol: float = 1e-9) -> bool:
    """Return True iff baseline and every candidate share the target WWR.

    Used by the UI and tests to confirm the equivalent-WWR constraint holds.
    """
    target = result.target_wwr
    if abs(result.baseline.wwr - target) > tol:
        return False
    return all(abs(c.wwr - target) <= tol for c in result.candidates)
