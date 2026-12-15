"""Visualization: Plotly figure builders for elevation, 3D and charts.

This module returns Plotly figure objects; it does not import Streamlit, so the
figures can be reused or tested headlessly. A restrained, architectural palette
is used throughout: neutral backgrounds, a single dark-slate accent and a small
ordered colour ramp for the four aperture states.
"""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go

from .geometry import FacadeGeometry

# Architectural palette.
BG = "#f5f5f4"          # warm neutral background
PANEL_FILL = "#d9d8d4"  # solid panel
PANEL_LINE = "#8a8a84"  # panel border
ACCENT = "#2f4f4f"      # dark slate (openings, titles)
GRID_LINE = "#c9c8c3"

# Ordered ramp for aperture states 0..3 (solid -> most open).
STATE_COLORS = {
    0: "#cfcec9",
    1: "#9fb0ad",
    2: "#5f7d79",
    3: ACCENT,
}

MONTH_LABELS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
                "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def _base_layout(fig: go.Figure, title: str = "") -> go.Figure:
    fig.update_layout(
        title=dict(text=title, font=dict(color=ACCENT, size=16)),
        paper_bgcolor=BG,
        plot_bgcolor="white",
        font=dict(family="Helvetica, Arial, sans-serif", color="#333"),
        margin=dict(l=40, r=20, t=50, b=40),
    )
    return fig


def elevation_figure(geom: FacadeGeometry) -> go.Figure:
    """2D elevation: panels as rectangles with centred openings.

    X/Y are in metres in the facade elevation plane.
    """
    coords = geom.panel_grid_coordinates()
    fig = go.Figure()

    for p in coords["panels"]:
        fig.add_shape(
            type="rect",
            x0=p["x"], y0=p["y"], x1=p["x"] + p["w"], y1=p["y"] + p["h"],
            line=dict(color=PANEL_LINE, width=1),
            fillcolor=PANEL_FILL,
            layer="below",
        )
    for o in coords["openings"]:
        fig.add_shape(
            type="rect",
            x0=o["x"], y0=o["y"], x1=o["x"] + o["w"], y1=o["y"] + o["h"],
            line=dict(color=ACCENT, width=1),
            fillcolor=STATE_COLORS[o["state"]],
        )

    fig.update_xaxes(range=[-0.2, coords["width"] + 0.2], visible=True,
                     showgrid=False, title="width (m)", constrain="domain")
    fig.update_yaxes(range=[-0.2, coords["height"] + 0.2], visible=True,
                     showgrid=False, title="height (m)",
                     scaleanchor="x", scaleratio=1)
    _base_layout(fig, "Elevation")
    fig.update_layout(height=460)
    return fig


def facade_3d_figure(geom: FacadeGeometry) -> go.Figure:
    """Interactive 3D: facade in the X-Z plane with openings recessed in +Y.

    The wall sits at y=0; openings are drawn as small recessed rectangles at
    y=+depth to read as apertures. Coordinates in metres.
    """
    coords = geom.panel_grid_coordinates()
    fig = go.Figure()

    # Solid wall as one grey surface (two triangles).
    W, H = coords["width"], coords["height"]
    fig.add_trace(go.Mesh3d(
        x=[0, W, W, 0], y=[0, 0, 0, 0], z=[0, 0, H, H],
        i=[0, 0], j=[1, 2], k=[2, 3],
        color=PANEL_FILL, opacity=1.0, name="wall", hoverinfo="skip",
    ))

    # Panel borders as line segments.
    for p in coords["panels"]:
        x0, z0, w, h = p["x"], p["y"], p["w"], p["h"]
        fig.add_trace(go.Scatter3d(
            x=[x0, x0 + w, x0 + w, x0, x0],
            y=[0, 0, 0, 0, 0],
            z=[z0, z0, z0 + h, z0 + h, z0],
            mode="lines", line=dict(color=PANEL_LINE, width=2),
            showlegend=False, hoverinfo="skip",
        ))

    # Openings recessed slightly into +Y as filled rectangles.
    depth = 0.15
    for o in coords["openings"]:
        x0, z0, w, h = o["x"], o["y"], o["w"], o["h"]
        fig.add_trace(go.Mesh3d(
            x=[x0, x0 + w, x0 + w, x0],
            y=[depth, depth, depth, depth],
            z=[z0, z0, z0 + h, z0 + h],
            i=[0, 0], j=[1, 2], k=[2, 3],
            color=STATE_COLORS[o["state"]], opacity=0.95,
            name=f"r{o['row']}c{o['col']}", hoverinfo="skip",
        ))

    fig.update_layout(
        scene=dict(
            xaxis=dict(title="width (m)", backgroundcolor=BG),
            yaxis=dict(title="depth (m)", backgroundcolor=BG,
                       range=[-0.5, 1.0]),
            zaxis=dict(title="height (m)", backgroundcolor=BG),
            aspectmode="data",
            camera=dict(eye=dict(x=1.6, y=-1.8, z=1.0)),
        ),
        height=520,
    )
    _base_layout(fig, "Interactive 3D")
    return fig


def monthly_radiation_figure(
    monthly_incident: pd.Series,
    monthly_transmitted: pd.Series | None = None,
    title: str = "Monthly radiation on facade apertures",
) -> go.Figure:
    """Grouped bar chart of monthly incident (and transmitted) kWh/m^2."""
    months = list(range(1, 13))
    fig = go.Figure()
    fig.add_trace(go.Bar(
        x=MONTH_LABELS,
        y=[float(monthly_incident.get(m, 0.0)) for m in months],
        name="Incident", marker_color=ACCENT,
    ))
    if monthly_transmitted is not None:
        fig.add_trace(go.Bar(
            x=MONTH_LABELS,
            y=[float(monthly_transmitted.get(m, 0.0)) for m in months],
            name="Transmitted", marker_color="#9fb0ad",
        ))
    fig.update_layout(barmode="group", height=360,
                      yaxis_title="kWh/m²", legend=dict(orientation="h"))
    fig.update_xaxes(showgrid=False)
    fig.update_yaxes(gridcolor=GRID_LINE)
    _base_layout(fig, title)
    return fig


def pareto_figure(result) -> go.Figure:
    """Scatter of candidates in (material, transmitted) space with Pareto front.

    ``result`` is an optimizer.OptimizationResult.
    """
    fig = go.Figure()

    dom_x = [c.shading_material_m2 for c in result.candidates if not c.pareto]
    dom_y = [c.transmitted_kwh_m2 for c in result.candidates if not c.pareto]
    fig.add_trace(go.Scatter(
        x=dom_x, y=dom_y, mode="markers", name="Dominated",
        marker=dict(color="#c9c8c3", size=8, symbol="circle"),
    ))

    par = sorted(result.pareto_candidates, key=lambda c: c.shading_material_m2)
    fig.add_trace(go.Scatter(
        x=[c.shading_material_m2 for c in par],
        y=[c.transmitted_kwh_m2 for c in par],
        mode="markers+lines", name="Pareto-optimal",
        marker=dict(color=ACCENT, size=11, symbol="diamond"),
        line=dict(color=ACCENT, width=1, dash="dot"),
    ))

    b = result.baseline
    fig.add_trace(go.Scatter(
        x=[b.shading_material_m2], y=[b.transmitted_kwh_m2],
        mode="markers", name="Baseline (uniform)",
        marker=dict(color="#b5651d", size=13, symbol="star"),
    ))

    fig.update_layout(height=440,
                      xaxis_title="Shading material (m²)",
                      yaxis_title="Annual transmitted (kWh/m²)",
                      legend=dict(orientation="h"))
    fig.update_xaxes(gridcolor=GRID_LINE)
    fig.update_yaxes(gridcolor=GRID_LINE)
    _base_layout(fig, "Pareto trade-off: solar gain vs shading material")
    return fig
