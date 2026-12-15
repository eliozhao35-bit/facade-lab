"""Tests for Pareto classification, baseline comparison and WWR equivalence."""

import math

import pytest

from facadelab import geometry as geo
from facadelab import optimizer as opt

# --- Pareto classification with known synthetic cases ----------------------

def test_pareto_simple_known_case():
    # Minimise both objectives. Points:
    #  A(1,4) B(2,2) C(4,1) are mutually non-dominated (trade-off front).
    #  D(3,3) is dominated by B(2,2).  E(2,2) duplicates B -> both kept.
    pts = [(1, 4), (2, 2), (4, 1), (3, 3), (2, 2)]
    flags = opt.pareto_front(pts)
    assert flags == [True, True, True, False, True]


def test_pareto_single_point_is_optimal():
    assert opt.pareto_front([(5.0, 2.0)]) == [True]


def test_pareto_dominated_chain():
    # Each later point dominated by the first.
    pts = [(1, 1), (2, 2), (3, 3)]
    assert opt.pareto_front(pts) == [True, False, False]


def test_pareto_all_nondominated():
    pts = [(1, 3), (2, 2), (3, 1)]
    assert opt.pareto_front(pts) == [True, True, True]


# --- uniform baseline construction -----------------------------------------

def test_uniform_facade_for_target_wwr():
    f = opt.uniform_facade_for_wwr(3, 4, 0.5)
    g = geo.FacadeGeometry(rows=3, cols=4, facade=f)
    # 0.5 maps to state 2 exactly.
    assert math.isclose(g.window_to_wall_ratio(), 0.5, rel_tol=1e-12)


def test_uniform_facade_nearest_state():
    # 0.6 is nearest to 0.5 (state 2) among {0,.25,.5,.75}.
    f = opt.uniform_facade_for_wwr(2, 2, 0.6)
    g = geo.FacadeGeometry(rows=2, cols=2, facade=f)
    assert math.isclose(g.window_to_wall_ratio(), 0.5, rel_tol=1e-12)


# --- sweep with the sample EPW ---------------------------------------------

def test_sweep_preserves_equivalent_wwr(sample_weather):
    g = geo.FacadeGeometry(rows=2, cols=3, orientation=180.0,
                           facade=[[2, 2, 2], [2, 2, 2]])
    result = opt.sweep_shading(g, sample_weather, shgc=0.4,
                               max_shading_depth=1.0)
    assert opt.verify_equivalent_wwr(result)
    # All candidates share the baseline WWR by construction.
    assert all(math.isclose(c.wwr, result.target_wwr, rel_tol=1e-12)
               for c in result.candidates)


def test_sweep_has_pareto_candidates(sample_weather):
    g = geo.FacadeGeometry(rows=2, cols=2, orientation=180.0,
                           facade=[[3, 3], [3, 3]])
    result = opt.sweep_shading(g, sample_weather, shgc=0.4,
                               max_shading_depth=1.0)
    assert len(result.candidates) > 0
    assert len(result.pareto_candidates) >= 1
    # The zero-material (no-shading) candidate must be on the front: it has the
    # least material, so nothing can dominate it on that objective.
    zero_mat = [c for c in result.candidates
                if c.shading_material_m2 == 0.0]
    assert zero_mat and zero_mat[0].pareto


def test_sweep_material_constraint_excludes_candidates(sample_weather):
    g = geo.FacadeGeometry(rows=2, cols=2, orientation=180.0,
                           facade=[[3, 3], [3, 3]])
    loose = opt.sweep_shading(g, sample_weather, max_shading_depth=1.0,
                              max_total_material=float("inf"))
    tight = opt.sweep_shading(g, sample_weather, max_shading_depth=1.0,
                              max_total_material=1.0)
    assert len(tight.candidates) < len(loose.candidates)
    assert all(c.shading_material_m2 <= 1.0 for c in tight.candidates)


def test_sweep_requires_weather():
    g = geo.FacadeGeometry(rows=2, cols=2, facade=[[3, 3], [3, 3]])
    with pytest.raises(ValueError):
        opt.sweep_shading(g, None)


def test_deeper_shading_reduces_transmitted(sample_weather):
    g = geo.FacadeGeometry(rows=1, cols=1, orientation=180.0, facade=[[3]])
    result = opt.sweep_shading(g, sample_weather, shgc=0.4,
                               max_shading_depth=1.0)
    no_shade = min(result.candidates,
                   key=lambda c: c.shading_material_m2)
    most_shade = max(result.candidates,
                     key=lambda c: c.shading_material_m2)
    assert most_shade.transmitted_kwh_m2 <= no_shade.transmitted_kwh_m2
