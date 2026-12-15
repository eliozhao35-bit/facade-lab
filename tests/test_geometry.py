"""Tests for facade geometry, with emphasis on actual WWR calculation."""

import math

import pytest

from facadelab import geometry as geo


def test_wwr_all_solid_is_zero():
    g = geo.FacadeGeometry(rows=3, cols=4, panel_width=1.0, panel_height=1.0)
    assert g.window_to_wall_ratio() == 0.0
    assert g.total_aperture_area == 0.0


def test_wwr_uniform_state_matches_fraction():
    # Every panel at state 2 -> fraction 0.50 -> WWR exactly 0.50.
    facade = [[2, 2], [2, 2]]
    g = geo.FacadeGeometry(rows=2, cols=2, panel_width=1.5, panel_height=1.5,
                           facade=facade)
    assert math.isclose(g.window_to_wall_ratio(), 0.50, rel_tol=1e-12)


def test_wwr_full_open_state3():
    facade = [[3, 3, 3]]
    g = geo.FacadeGeometry(rows=1, cols=3, panel_width=2.0, panel_height=1.0,
                           facade=facade)
    assert math.isclose(g.window_to_wall_ratio(), 0.75, rel_tol=1e-12)


def test_wwr_mixed_states_area_based():
    # 2x2 grid, states [0,1 / 2,3]; fractions sum = 0+.25+.5+.75 = 1.5
    # over 4 panels -> WWR = 1.5/4 = 0.375. Physical dims must not change WWR.
    facade = [[0, 1], [2, 3]]
    g = geo.FacadeGeometry(rows=2, cols=2, panel_width=1.2, panel_height=0.8,
                           facade=facade)
    assert math.isclose(g.window_to_wall_ratio(), 0.375, rel_tol=1e-12)
    # Total aperture area = 1.5 * panel_area.
    assert math.isclose(g.total_aperture_area, 1.5 * g.panel_area, rel_tol=1e-12)


def test_wwr_independent_of_panel_size():
    facade = [[1, 2], [3, 0]]
    g1 = geo.FacadeGeometry(rows=2, cols=2, panel_width=1.0, panel_height=1.0,
                            facade=[list(r) for r in facade])
    g2 = geo.FacadeGeometry(rows=2, cols=2, panel_width=3.3, panel_height=2.1,
                            facade=[list(r) for r in facade])
    assert math.isclose(g1.window_to_wall_ratio(),
                        g2.window_to_wall_ratio(), rel_tol=1e-12)


def test_aperture_dimensions_scale_as_sqrt_fraction():
    g = geo.FacadeGeometry(rows=1, cols=1, panel_width=2.0, panel_height=2.0,
                           facade=[[2]])
    w, h = g.aperture_dimensions(0, 0)
    # fraction 0.5 -> scale sqrt(0.5); area should equal 0.5 * panel_area.
    assert math.isclose(w * h, 0.5 * g.panel_area, rel_tol=1e-12)


def test_shading_material_zero_when_no_device():
    g = geo.FacadeGeometry(rows=2, cols=2, facade=[[3, 3], [3, 3]])
    assert g.shading_material_area() == 0.0


def test_shading_material_scales_with_depth():
    facade = [[3, 3], [3, 3]]
    g0 = geo.FacadeGeometry(rows=2, cols=2, facade=[list(r) for r in facade],
                            shading=geo.ShadingDevice(0.5, 0.0))
    g1 = geo.FacadeGeometry(rows=2, cols=2, facade=[list(r) for r in facade],
                            shading=geo.ShadingDevice(1.0, 0.0))
    assert g1.shading_material_area() > g0.shading_material_area() > 0.0
    assert math.isclose(g1.shading_material_area(),
                        2 * g0.shading_material_area(), rel_tol=1e-9)


def test_solid_panels_contribute_no_shading_material():
    # All solid -> no openings -> no overhang/fin material even with a device.
    g = geo.FacadeGeometry(rows=2, cols=2, facade=[[0, 0], [0, 0]],
                           shading=geo.ShadingDevice(1.0, 1.0))
    assert g.shading_material_area() == 0.0


def test_unique_panel_families():
    g = geo.FacadeGeometry(rows=2, cols=3, facade=[[0, 1, 2], [2, 1, 0]])
    assert g.unique_panel_families() == 3


def test_orientation_normalised():
    g = geo.FacadeGeometry(orientation=540.0)
    assert math.isclose(g.orientation, 180.0, rel_tol=1e-12)


def test_roundtrip_to_from_dict():
    g = geo.FacadeGeometry(rows=2, cols=2, panel_width=1.3, panel_height=0.9,
                           orientation=90.0, facade=[[1, 2], [3, 0]],
                           shading=geo.ShadingDevice(0.4, 0.2))
    g2 = geo.FacadeGeometry.from_dict(g.to_dict())
    assert g2.to_dict() == g.to_dict()


def test_invalid_dimensions_raise():
    with pytest.raises(ValueError):
        geo.FacadeGeometry(rows=0, cols=3)
    with pytest.raises(ValueError):
        geo.FacadeGeometry(panel_width=0.0)
    with pytest.raises(ValueError):
        geo.ShadingDevice(overhang_depth=-1.0)


def test_pattern_generators_run():
    f = geo.make_facade(4, 4)
    geo.apply_checker(f)
    assert f[0][0] != f[0][1]
    geo.apply_gradient(f)
    assert f[0][0] <= f[0][-1]
    geo.reset_facade(f)
    assert all(v == 0 for row in f for v in row)


def test_symmetry_mirrors_left_to_right():
    f = [[1, 2, 0, 0]]
    geo.apply_symmetry(f)
    assert f == [[1, 2, 2, 1]]
