"""Tests for the Plotly figure builders (headless, no Streamlit).

These assert structural properties the UI relies on: clickable customdata on
the elevation and Pareto markers, framed 3D cameras, distinct materials, and
accurate shading geometry in the views.
"""

import plotly.graph_objects as go

from facadelab import optimizer as opt
from facadelab import visualization as viz
from facadelab.appstate import default_geometry
from facadelab.geometry import FacadeGeometry, ShadingDevice


def _geom():
    return default_geometry()


def test_elevation_has_clickable_customdata_for_every_panel():
    g = _geom()
    fig = viz.elevation_figure(g)
    scatter = [t for t in fig.data if isinstance(t, go.Scatter)]
    assert scatter, "elevation must have a marker trace for clicks"
    cd = scatter[0].customdata
    assert len(cd) == g.rows * g.cols
    # customdata carries [row, col, state].
    rows_cols = {(int(r), int(c)) for r, c, _ in cd}
    assert rows_cols == {(r, c) for r in range(g.rows) for c in range(g.cols)}


def test_elevation_uses_distinct_materials():
    g = FacadeGeometry(rows=1, cols=2, facade=[[0, 3]],
                       shading=ShadingDevice(0.4, 0.3))
    fig = viz.elevation_figure(g)
    fills = {s.fillcolor for s in fig.layout.shapes if s.fillcolor}
    # Opaque panel fill and glazing fill must differ.
    assert viz.PANEL_FILL in fills
    assert viz.STATE_COLORS[3] in fills


def test_perspective_camera_is_framed_and_data_scaled():
    g = _geom()
    fig = viz.facade_3d_figure(g)
    cam = fig.layout.scene.camera
    assert cam.eye is not None
    assert fig.layout.scene.aspectmode == "data"
    assert cam.projection.type == "perspective"


def test_axonometric_is_orthographic():
    g = _geom()
    fig = viz.facade_axonometric_figure(g)
    assert fig.layout.scene.camera.projection.type == "orthographic"
    assert fig.layout.scene.aspectmode == "data"


def test_shading_geometry_present_in_3d_when_devices_set():
    no_shade = FacadeGeometry(rows=1, cols=1, facade=[[3]])
    shaded = FacadeGeometry(rows=1, cols=1, facade=[[3]],
                            shading=ShadingDevice(0.6, 0.4))
    n0 = len(viz.facade_3d_figure(no_shade).data)
    n1 = len(viz.facade_3d_figure(shaded).data)
    # Adding an overhang + two fins adds traces.
    assert n1 > n0


def test_panel_preview_builds_with_dimensions():
    g = FacadeGeometry(rows=2, cols=2, panel_width=1.5, panel_height=1.2,
                       facade=[[2, 0], [0, 3]], shading=ShadingDevice(0.3, 0.2))
    fig = viz.panel_preview_figure(g, 0, 0)
    texts = [a.text for a in fig.layout.annotations]
    assert any("panel" in t for t in texts)          # panel dimension label
    assert any("m" in t for t in texts)


def test_pareto_markers_carry_candidate_indices(sample_weather):
    g = FacadeGeometry(rows=2, cols=2, orientation=180.0,
                       facade=[[3, 3], [3, 3]])
    result = opt.sweep_shading(g, sample_weather, shgc=0.4,
                               max_shading_depth=1.0)
    fig = viz.pareto_figure(result, selected_index=0)
    # Collect all customdata indices from dominated + pareto traces.
    idxs = set()
    for t in fig.data:
        if getattr(t, "customdata", None) is not None:
            for row in t.customdata:
                idxs.add(int(row[0]))
    assert idxs == set(range(len(result.candidates)))
    # A "Selected" highlight trace exists.
    assert any(getattr(t, "name", "") == "Selected" for t in fig.data)
