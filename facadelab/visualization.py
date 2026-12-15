"""Visualization: Plotly figure builders for elevation, 3D, charts and preview.

This module returns Plotly figure objects; it does not import Streamlit, so the
figures can be reused or tested headlessly. A restrained, architectural palette
is used throughout: neutral backgrounds, a single dark-slate accent and a small
ordered colour ramp for the four aperture states.

Materials (consistent across every view)
-----------------------------------------
- opaque panel:  warm grey fill (``PANEL_FILL``)
- glazing:       blue-grey ramp by aperture state (``STATE_COLORS``)
- shading:       terracotta (``SHADE_FILL``) for overhangs and fins

All geometry comes from :meth:`FacadeGeometry.panel_grid_coordinates` and the
shading-device depths, so proportions stay physically consistent between the
elevation, axonometric and perspective views.
"""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go

from .geometry import FacadeGeometry

# Architectural palette.
BG = "#f5f5f4"          # warm neutral background
PANEL_FILL = "#d9d8d4"  # solid panel
PANEL_LINE = "#8a8a84"  # panel border
ACCENT = "#2f4f4f"      # dark slate (titles)
GRID_LINE = "#c9c8c3"
SHADE_FILL = "#b5651d"  # terracotta: shading devices (overhang / fin)
GLASS_LINE = "#2f4f4f"

# Ordered ramp for aperture-state GLAZING (solid panel has no glazing).
STATE_COLORS = {
    0: "#cfcec9",  # shown only as a thin hint; state 0 has no opening
    1: "#bcd3d8",
    2: "#86b0b6",
    3: "#4f868d",
}

# Human-readable aperture-state labels (opening fraction of panel face).
STATE_LABELS = {
    0: "Solid (0%)",
    1: "25% open",
    2: "50% open",
    3: "75% open",
}

MONTH_LABELS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
                "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def _base_layout(fig: go.Figure, title: str = "") -> go.Figure:
    fig.update_layout(
        title=dict(text=title, font=dict(color=ACCENT, size=15)),
        paper_bgcolor=BG,
        plot_bgcolor="white",
        font=dict(family="Helvetica, Arial, sans-serif", color="#333"),
        margin=dict(l=40, r=20, t=44, b=36),
    )
    return fig


# ---------------------------------------------------------------------------
# Interactive elevation (clickable)
# ---------------------------------------------------------------------------

def elevation_figure(geom: FacadeGeometry, clickable: bool = True,
                     height: int = 480) -> go.Figure:
    """2D elevation with panels and centred openings.

    When ``clickable`` is True, an invisible marker is placed at the centre of
    each panel carrying ``customdata = [row, col, state]``. The Streamlit layer
    renders this with ``on_select`` so a click reports which panel was hit; the
    rectangles themselves are drawn as shapes for the architectural look.

    X/Y are in metres in the facade elevation plane; axes share a 1:1 scale so
    proportions are physically accurate.
    """
    coords = geom.panel_grid_coordinates()
    fig = go.Figure()

    # Opaque panel faces.
    for p in coords["panels"]:
        fig.add_shape(
            type="rect",
            x0=p["x"], y0=p["y"], x1=p["x"] + p["w"], y1=p["y"] + p["h"],
            line=dict(color=PANEL_LINE, width=1),
            fillcolor=PANEL_FILL, layer="below",
        )
    # Glazing openings.
    for o in coords["openings"]:
        fig.add_shape(
            type="rect",
            x0=o["x"], y0=o["y"], x1=o["x"] + o["w"], y1=o["y"] + o["h"],
            line=dict(color=GLASS_LINE, width=1),
            fillcolor=STATE_COLORS[o["state"]],
        )

    # Shading hint in elevation: overhang as a line above each opening, fins as
    # lines at the jambs (projection shown schematically, scaled to depth).
    sh = geom.shading
    if sh.overhang_depth > 0 or sh.fin_depth > 0:
        for o in coords["openings"]:
            x0, y0, w, h = o["x"], o["y"], o["w"], o["h"]
            if sh.overhang_depth > 0:
                fig.add_shape(type="line", x0=x0, y0=y0 + h, x1=x0 + w,
                              y1=y0 + h, line=dict(color=SHADE_FILL, width=4))
            if sh.fin_depth > 0:
                fig.add_shape(type="line", x0=x0, y0=y0, x1=x0, y1=y0 + h,
                              line=dict(color=SHADE_FILL, width=3))
                fig.add_shape(type="line", x0=x0 + w, y0=y0, x1=x0 + w,
                              y1=y0 + h, line=dict(color=SHADE_FILL, width=3))

    # Clickable centre markers (nearly invisible; interaction only).
    cx, cy, cdata, htext = [], [], [], []
    for p in coords["panels"]:
        cx.append(p["x"] + p["w"] / 2.0)
        cy.append(p["y"] + p["h"] / 2.0)
        cdata.append([p["row"], p["col"], p["state"]])
        htext.append(
            f"r{p['row']} c{p['col']}<br>{STATE_LABELS[p['state']]}"
        )
    fig.add_trace(go.Scatter(
        x=cx, y=cy, mode="markers",
        marker=dict(size=26, color="rgba(0,0,0,0)",
                    line=dict(width=0)),
        customdata=cdata, hovertext=htext, hoverinfo="text",
        name="panels", showlegend=False,
    ))

    fig.update_xaxes(range=[-0.3, coords["width"] + 0.3], visible=True,
                     showgrid=False, title="width (m)", constrain="domain",
                     zeroline=False)
    fig.update_yaxes(range=[-0.3, coords["height"] + 0.3], visible=True,
                     showgrid=False, title="height (m)",
                     scaleanchor="x", scaleratio=1, zeroline=False)
    _base_layout(fig, "Elevation — click a panel to cycle its aperture")
    fig.update_layout(height=height,
                      dragmode=False if clickable else "pan",
                      clickmode="event+select")
    return fig


# ---------------------------------------------------------------------------
# Shared 3D geometry assembly
# ---------------------------------------------------------------------------

def _add_facade_solid_3d(fig: go.Figure, geom: FacadeGeometry) -> None:
    """Add the opaque wall, panel borders, glazing and shading to a 3D figure.

    The wall lies in the X-Z plane at y=0; +Y points OUT of the facade (toward
    the viewer / sun side). Openings are recessed slightly into -Y to read as
    glass set back from the face; overhangs project in +Y above each opening;
    fins project in +Y at each jamb. Coordinates in metres.
    """
    coords = geom.panel_grid_coordinates()
    W, H = coords["width"], coords["height"]
    sh = geom.shading

    # Opaque wall surface.
    fig.add_trace(go.Mesh3d(
        x=[0, W, W, 0], y=[0, 0, 0, 0], z=[0, 0, H, H],
        i=[0, 0], j=[1, 2], k=[2, 3],
        color=PANEL_FILL, opacity=1.0, name="wall", hoverinfo="skip",
        flatshading=True,
    ))

    # Panel borders.
    for p in coords["panels"]:
        x0, z0, w, h = p["x"], p["y"], p["w"], p["h"]
        fig.add_trace(go.Scatter3d(
            x=[x0, x0 + w, x0 + w, x0, x0],
            y=[0, 0, 0, 0, 0],
            z=[z0, z0, z0 + h, z0 + h, z0],
            mode="lines", line=dict(color=PANEL_LINE, width=2),
            showlegend=False, hoverinfo="skip",
        ))

    # Glazing, slightly recessed.
    recess = -0.08
    for o in coords["openings"]:
        x0, z0, w, h = o["x"], o["y"], o["w"], o["h"]
        fig.add_trace(go.Mesh3d(
            x=[x0, x0 + w, x0 + w, x0],
            y=[recess, recess, recess, recess],
            z=[z0, z0, z0 + h, z0 + h],
            i=[0, 0], j=[1, 2], k=[2, 3],
            color=STATE_COLORS[o["state"]], opacity=0.92,
            name=f"glass r{o['row']}c{o['col']}", hoverinfo="skip",
            flatshading=True,
        ))

    # Shading devices projecting in +Y.
    od, fd = sh.overhang_depth, sh.fin_depth
    for o in coords["openings"]:
        x0, z0, w, h = o["x"], o["y"], o["w"], o["h"]
        if od > 0:
            ztop = z0 + h
            # Horizontal overhang: rectangle in the X-Y plane at the head.
            fig.add_trace(go.Mesh3d(
                x=[x0, x0 + w, x0 + w, x0],
                y=[0, 0, od, od],
                z=[ztop, ztop, ztop, ztop],
                i=[0, 0], j=[1, 2], k=[2, 3],
                color=SHADE_FILL, opacity=0.85,
                name="overhang", hoverinfo="skip", flatshading=True,
            ))
        if fd > 0:
            # Two vertical fins: rectangles in the Y-Z plane at each jamb.
            for xf in (x0, x0 + w):
                fig.add_trace(go.Mesh3d(
                    x=[xf, xf, xf, xf],
                    y=[0, fd, fd, 0],
                    z=[z0, z0, z0 + h, z0 + h],
                    i=[0, 0], j=[1, 2], k=[2, 3],
                    color=SHADE_FILL, opacity=0.85,
                    name="fin", hoverinfo="skip", flatshading=True,
                ))


def _framing_for(geom: FacadeGeometry):
    """Return (center, extent) used to frame 3D cameras on the whole facade."""
    coords = geom.panel_grid_coordinates()
    W, H = coords["width"], coords["height"]
    depth = max(geom.shading.overhang_depth, geom.shading.fin_depth, 0.0)
    cx, cz = W / 2.0, H / 2.0
    cy = depth / 2.0
    extent = max(W, H, 1.0)
    return (cx, cy, cz), extent, W, H, depth


def facade_3d_figure(geom: FacadeGeometry, height: int = 520) -> go.Figure:
    """Interactive perspective 3D view, framed so the whole facade is visible.

    The camera eye distance is scaled to the facade size (previously fixed,
    which cut off large facades on load). ``aspectmode='data'`` keeps physical
    proportions; the camera centre is set to the facade centre.
    """
    fig = go.Figure()
    _add_facade_solid_3d(fig, geom)

    (cx, cy, cz), extent, W, H, depth = _framing_for(geom)

    # Normalised camera: eye in facade-size units so framing is scale-stable.
    fig.update_layout(
        scene=dict(
            xaxis=dict(title="width (m)", backgroundcolor=BG, showspikes=False),
            yaxis=dict(title="depth (m)", backgroundcolor=BG, showspikes=False,
                       range=[-extent * 0.3, max(depth, 0.1) + extent * 0.1]),
            zaxis=dict(title="height (m)", backgroundcolor=BG, showspikes=False),
            aspectmode="data",
            camera=dict(
                eye=dict(x=1.5, y=-2.0, z=0.9),
                center=dict(x=0, y=0, z=0),
                projection=dict(type="perspective"),
            ),
        ),
        scene_camera_center=dict(x=0, y=0, z=0),
        height=height,
    )
    _base_layout(fig, "Perspective")
    return fig


def facade_axonometric_figure(geom: FacadeGeometry,
                              height: int = 520) -> go.Figure:
    """Orthographic axonometric view (parallel projection, no perspective).

    Uses the same 3D geometry as the perspective view but with an orthographic
    projection and a fixed isometric-style eye, so lengths are comparable and
    the whole facade is framed on load.
    """
    fig = go.Figure()
    _add_facade_solid_3d(fig, geom)
    (cx, cy, cz), extent, W, H, depth = _framing_for(geom)

    fig.update_layout(
        scene=dict(
            xaxis=dict(title="width (m)", backgroundcolor=BG, showspikes=False),
            yaxis=dict(title="depth (m)", backgroundcolor=BG, showspikes=False,
                       range=[-extent * 0.3, max(depth, 0.1) + extent * 0.1]),
            zaxis=dict(title="height (m)", backgroundcolor=BG, showspikes=False),
            aspectmode="data",
            camera=dict(
                eye=dict(x=1.4, y=-1.4, z=1.1),
                center=dict(x=0, y=0, z=0),
                projection=dict(type="orthographic"),
            ),
        ),
        height=height,
    )
    _base_layout(fig, "Axonometric (orthographic)")
    return fig


# ---------------------------------------------------------------------------
# Single-panel detail preview
# ---------------------------------------------------------------------------

def panel_preview_figure(geom: FacadeGeometry, row: int, col: int,
                         height: int = 340) -> go.Figure:
    """Detailed 2D preview of one panel with dimensions and shading.

    Shows the panel face, its centred glazing opening, dimension annotations
    (panel W×H, opening w×h) and schematic overhang/fin bars. Proportions match
    the elevation (1:1 axis scale).
    """
    pw, ph = geom.panel_width, geom.panel_height
    state = geom.facade[row][col]
    ow, oh = geom.aperture_dimensions(row, col)

    fig = go.Figure()
    # Panel face.
    fig.add_shape(type="rect", x0=0, y0=0, x1=pw, y1=ph,
                  line=dict(color=PANEL_LINE, width=1.5), fillcolor=PANEL_FILL)
    # Opening.
    if ow > 0 and oh > 0:
        ox, oy = (pw - ow) / 2.0, (ph - oh) / 2.0
        fig.add_shape(type="rect", x0=ox, y0=oy, x1=ox + ow, y1=oy + oh,
                      line=dict(color=GLASS_LINE, width=1.5),
                      fillcolor=STATE_COLORS[state])
        # Opening dimension labels.
        fig.add_annotation(x=ox + ow / 2, y=oy + oh + 0.04 * ph,
                           text=f"{ow:.2f} m", showarrow=False,
                           font=dict(size=11, color=GLASS_LINE))
        fig.add_annotation(x=ox + ow + 0.04 * pw, y=oy + oh / 2,
                           text=f"{oh:.2f} m", showarrow=False, textangle=90,
                           font=dict(size=11, color=GLASS_LINE))

    sh = geom.shading
    if sh.overhang_depth > 0:
        fig.add_shape(type="rect", x0=0, y0=ph, x1=pw,
                      y1=ph + min(0.25 * ph, sh.overhang_depth),
                      line=dict(color=SHADE_FILL, width=1),
                      fillcolor=SHADE_FILL, opacity=0.5)
        fig.add_annotation(x=pw / 2, y=ph + min(0.25 * ph, sh.overhang_depth),
                           text=f"overhang {sh.overhang_depth:.2f} m",
                           showarrow=False, yshift=8,
                           font=dict(size=10, color=SHADE_FILL))
    if sh.fin_depth > 0:
        fw = min(0.18 * pw, sh.fin_depth)
        fig.add_shape(type="rect", x0=-fw, y0=0, x1=0, y1=ph,
                      line=dict(color=SHADE_FILL, width=1),
                      fillcolor=SHADE_FILL, opacity=0.5)
        fig.add_shape(type="rect", x0=pw, y0=0, x1=pw + fw, y1=ph,
                      line=dict(color=SHADE_FILL, width=1),
                      fillcolor=SHADE_FILL, opacity=0.5)

    # Panel overall dimensions.
    fig.add_annotation(x=pw / 2, y=-0.06 * ph, text=f"panel {pw:.2f} m",
                       showarrow=False, font=dict(size=11, color=PANEL_LINE))
    fig.add_annotation(x=-0.06 * pw, y=ph / 2, text=f"{ph:.2f} m",
                       showarrow=False, textangle=90,
                       font=dict(size=11, color=PANEL_LINE))

    pad = 0.35 * max(pw, ph)
    fig.update_xaxes(range=[-pad, pw + pad], visible=False, constrain="domain")
    fig.update_yaxes(range=[-pad, ph + pad], visible=False,
                     scaleanchor="x", scaleratio=1)
    _base_layout(fig, f"Panel r{row} c{col} — {STATE_LABELS[state]}")
    fig.update_layout(height=height)
    return fig


# ---------------------------------------------------------------------------
# Charts (unchanged methodology)
# ---------------------------------------------------------------------------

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


def pareto_figure(result, selected_index: int | None = None) -> go.Figure:
    """Scatter of candidates in (material, transmitted) space with Pareto front.

    ``result`` is an optimizer.OptimizationResult. Each marker carries
    ``customdata=[candidate_index]`` so the UI can map a click back to a
    candidate. ``selected_index`` (into ``result.candidates``) is highlighted.
    """
    fig = go.Figure()

    dom_idx = [i for i, c in enumerate(result.candidates) if not c.pareto]
    fig.add_trace(go.Scatter(
        x=[result.candidates[i].shading_material_m2 for i in dom_idx],
        y=[result.candidates[i].transmitted_kwh_m2 for i in dom_idx],
        mode="markers", name="Dominated",
        marker=dict(color="#c9c8c3", size=9, symbol="circle"),
        customdata=[[i] for i in dom_idx],
        hovertemplate="material %{x:.2f} m²<br>transmitted %{y:.1f} kWh/m²"
                      "<extra>dominated</extra>",
    ))

    par_idx = [i for i, c in enumerate(result.candidates) if c.pareto]
    par_idx.sort(key=lambda i: result.candidates[i].shading_material_m2)
    fig.add_trace(go.Scatter(
        x=[result.candidates[i].shading_material_m2 for i in par_idx],
        y=[result.candidates[i].transmitted_kwh_m2 for i in par_idx],
        mode="markers+lines", name="Pareto-optimal",
        marker=dict(color=ACCENT, size=12, symbol="diamond"),
        line=dict(color=ACCENT, width=1, dash="dot"),
        customdata=[[i] for i in par_idx],
        hovertemplate="material %{x:.2f} m²<br>transmitted %{y:.1f} kWh/m²"
                      "<extra>Pareto</extra>",
    ))

    b = result.baseline
    fig.add_trace(go.Scatter(
        x=[b.shading_material_m2], y=[b.transmitted_kwh_m2],
        mode="markers", name="Baseline (current design)",
        marker=dict(color="#b5651d", size=14, symbol="star"),
        hovertemplate="baseline<br>material %{x:.2f} m²"
                      "<br>transmitted %{y:.1f} kWh/m²<extra></extra>",
    ))

    if selected_index is not None and 0 <= selected_index < len(result.candidates):
        sc = result.candidates[selected_index]
        fig.add_trace(go.Scatter(
            x=[sc.shading_material_m2], y=[sc.transmitted_kwh_m2],
            mode="markers", name="Selected",
            marker=dict(color="#1f77b4", size=16, symbol="circle-open",
                        line=dict(width=3, color="#1f77b4")),
            hoverinfo="skip",
        ))

    fig.update_layout(height=440,
                      xaxis_title="Shading material (m²)",
                      yaxis_title="Annual transmitted (kWh/m²)",
                      legend=dict(orientation="h"),
                      clickmode="event+select")
    fig.update_xaxes(gridcolor=GRID_LINE)
    fig.update_yaxes(gridcolor=GRID_LINE)
    _base_layout(fig, "Pareto trade-off: solar gain vs shading material")
    return fig
