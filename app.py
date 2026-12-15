"""FacadeLab - Streamlit application (v0.2).

Browser-based parametric facade design and environmental-performance screening.
Three modes: Design, Analyze, Optimize.

This file is the UI layer only. All computation and the authoritative design
state live in the ``facadelab`` package (geometry, climate, performance,
optimizer, visualization, appstate), which is UI-independent and unit tested.

Design workspace
----------------
The facade is edited by clicking panels directly on an interactive Plotly
elevation (Streamlit ``on_select`` events), reproducing the original
click-to-cycle interaction. A single ``appstate.DesignState`` in session state
is the one authoritative design shared by every mode, with undo/redo.

Run:
    streamlit run app.py

Screening disclaimer
--------------------
Environmental results are first-order SCREENING estimates, not validated
building-energy or daylight simulation. See the "About the model" expander.
"""

from __future__ import annotations

import json

import pandas as pd
import streamlit as st

from facadelab import appstate as astate
from facadelab import climate as clim
from facadelab import geometry as geo
from facadelab import optimizer as opt
from facadelab import performance as perf
from facadelab import visualization as viz

st.set_page_config(page_title="FacadeLab", layout="wide",
                   initial_sidebar_state="expanded")

st.markdown(
    """
    <style>
      .stApp { background-color: #f5f5f4; }
      h1, h2, h3, h4 { color: #2f4f4f;
                       font-family: Helvetica, Arial, sans-serif; }
      section[data-testid="stSidebar"] { background-color: #eceae6; }
      div[data-testid="stMetricValue"] { color: #2f4f4f; }
      .block-container { padding-top: 2.2rem; padding-bottom: 2rem; }
    </style>
    """,
    unsafe_allow_html=True,
)


# ---------------------------------------------------------------------------
# Cached expensive operations
# ---------------------------------------------------------------------------
@st.cache_data(show_spinner=False)
def _parse_epw_cached(content: str, name: str) -> clim.WeatherData:
    return clim.parse_epw(content, source_name=name)


@st.cache_data(show_spinner=True)
def _radiation_cached(config: dict, epw_content: str, epw_name: str,
                      shgc: float) -> dict:
    g = geo.FacadeGeometry.from_dict(config)
    w = _parse_epw_cached(epw_content, epw_name)
    res = perf.facade_radiation(g, w, shgc=shgc)
    return {
        "annual_incident_kwh_m2": res.annual_incident_kwh_m2,
        "annual_transmitted_kwh_m2": res.annual_transmitted_kwh_m2,
        "annual_transmitted_kwh": res.annual_transmitted_kwh,
        "annual_incident_kwh": res.annual_incident_kwh,
        "summer_incident_kwh_m2": res.summer_incident_kwh_m2,
        "winter_incident_kwh_m2": res.winter_incident_kwh_m2,
        "summer_transmitted_kwh_m2": res.summer_transmitted_kwh_m2,
        "winter_transmitted_kwh_m2": res.winter_transmitted_kwh_m2,
        "mean_beam_shading_fraction": res.mean_beam_shading_fraction,
        "monthly_incident": res.monthly_incident_kwh_m2.to_dict(),
        "monthly_transmitted": res.monthly_transmitted_kwh_m2.to_dict(),
        "total_aperture_area_m2": res.total_aperture_area_m2,
        "albedo": res.albedo,
        "surface_azimuth": res.surface_azimuth,
        "hourly_csv": res.hourly.to_csv(),
    }


@st.cache_data(show_spinner=True)
def _sweep_cached(config: dict, epw_content: str, epw_name: str, shgc: float,
                  max_depth: float, max_material: float,
                  max_families: int):
    g = geo.FacadeGeometry.from_dict(config)
    w = _parse_epw_cached(epw_content, epw_name)
    return opt.sweep_shading(
        g, w, shgc=shgc, max_shading_depth=max_depth,
        max_total_material=max_material, max_unique_families=max_families,
    )


# ---------------------------------------------------------------------------
# Authoritative design state
# ---------------------------------------------------------------------------
def _state() -> astate.DesignState:
    if "design" not in st.session_state:
        st.session_state.design = astate.DesignState.new()
    return st.session_state.design


# ---------------------------------------------------------------------------
# Design-mode callbacks (run before rerun)
# ---------------------------------------------------------------------------
def _cb_checker():
    _state().apply_checker()


def _cb_gradient():
    _state().apply_gradient()


def _cb_random():
    _state().apply_random()


def _cb_reset():
    _state().reset_panels()


def _cb_symmetry():
    _state().apply_symmetry()


def _cb_undo():
    _state().undo()


def _cb_redo():
    _state().redo()


def _cb_grid_resize():
    _state().resize(int(st.session_state["grid_rows"]),
                    int(st.session_state["grid_cols"]))


def _cb_panel_dims():
    _state().set_dimensions(float(st.session_state["panel_width"]),
                            float(st.session_state["panel_height"]))


def _cb_orientation():
    label = st.session_state["orientation_label"]
    omap = {"South (180°)": 180.0, "North (0°)": 0.0,
            "East (90°)": 90.0, "West (270°)": 270.0}
    if label == "Custom":
        _state().set_orientation(float(st.session_state["orientation_custom"]))
    else:
        _state().set_orientation(omap[label])


def _cb_shading():
    _state().set_shading(float(st.session_state["overhang"]),
                         float(st.session_state["fin"]))


def _handle_elevation_click(event) -> None:
    """Map an elevation ``on_select`` event to a panel cycle.

    ``event`` is the dict Streamlit returns from ``st.plotly_chart`` with
    ``on_select``. The clicked marker carries ``customdata=[row, col, state]``.
    Cycling is applied once per distinct click (guarded by a token) so a rerun
    that re-delivers the same selection does not cycle repeatedly.
    """
    if not event:
        return
    sel = event.get("selection", {})
    points = sel.get("points", [])
    if not points:
        return
    cd = points[0].get("customdata")
    if not cd:
        return
    row, col = int(cd[0]), int(cd[1])
    token = (row, col, len(points), st.session_state.get("_click_seq", 0))
    if st.session_state.get("_last_click_token") == token:
        return
    st.session_state["_last_click_token"] = token
    st.session_state["_click_seq"] = st.session_state.get("_click_seq", 0) + 1
    _state().cycle_panel(row, col)


# ---------------------------------------------------------------------------
# Sidebar: compact project parameters + weather
# ---------------------------------------------------------------------------
def _sidebar():
    s = _state()
    g = s.geometry()
    sb = st.sidebar
    sb.title("FacadeLab")
    sb.caption("Parametric façade design & solar screening")

    mode = sb.radio("Mode", ["Design", "Analyze", "Optimize"],
                    horizontal=True)

    sb.markdown("---")
    sb.subheader("Geometry")
    st.session_state.setdefault("grid_rows", g.rows)
    st.session_state.setdefault("grid_cols", g.cols)
    c1, c2 = sb.columns(2)
    with c1:
        st.number_input("Rows", 1, 20, key="grid_rows",
                        on_change=_cb_grid_resize)
    with c2:
        st.number_input("Columns", 1, 20, key="grid_cols",
                        on_change=_cb_grid_resize)

    st.session_state.setdefault("panel_width", g.panel_width)
    st.session_state.setdefault("panel_height", g.panel_height)
    c3, c4 = sb.columns(2)
    with c3:
        st.number_input("Panel W (m)", 0.1, 10.0, key="panel_width",
                        step=0.1, on_change=_cb_panel_dims)
    with c4:
        st.number_input("Panel H (m)", 0.1, 10.0, key="panel_height",
                        step=0.1, on_change=_cb_panel_dims)

    labels = ["South (180°)", "North (0°)", "East (90°)", "West (270°)",
              "Custom"]
    rev = {180.0: 0, 0.0: 1, 90.0: 2, 270.0: 3}
    st.session_state.setdefault("orientation_label",
                                labels[rev.get(g.orientation, 4)])
    sb.selectbox("Orientation", labels, key="orientation_label",
                 on_change=_cb_orientation)
    if st.session_state["orientation_label"] == "Custom":
        st.session_state.setdefault("orientation_custom", g.orientation)
        sb.number_input("Azimuth (° from N)", 0.0, 359.9,
                        key="orientation_custom", step=1.0,
                        on_change=_cb_orientation)

    sb.subheader("Shading devices")
    st.session_state.setdefault("overhang", g.shading.overhang_depth)
    st.session_state.setdefault("fin", g.shading.fin_depth)
    sb.slider("Overhang depth (m)", 0.0, 2.0, key="overhang", step=0.05,
              on_change=_cb_shading)
    sb.slider("Fin depth (m)", 0.0, 2.0, key="fin", step=0.05,
              on_change=_cb_shading)

    sb.markdown("---")
    sb.subheader("Weather (EPW)")
    epw_file = sb.file_uploader("Import EPW weather file", type=["epw"])
    epw_content = epw_name = None
    weather = None
    if epw_file is not None:
        epw_content = epw_file.getvalue().decode("latin-1")
        epw_name = epw_file.name
        try:
            weather = _parse_epw_cached(epw_content, epw_name)
            loc = weather.location
            sb.success(f"{loc.city}, {loc.country}\n\n"
                       f"lat {loc.latitude:.3f}, lon {loc.longitude:.3f}, "
                       f"tz {loc.timezone:+.0f}, elev {loc.elevation:.0f} m")
        except Exception as e:  # noqa: BLE001
            sb.error(f"Could not parse EPW: {e}")
            weather = None
    else:
        sb.info("No EPW loaded. Analyze and Optimize need weather data; "
                "no results are synthesised without it.")

    return mode, weather, epw_content, epw_name


# ---------------------------------------------------------------------------
# Metrics strip (shown near the visualization)
# ---------------------------------------------------------------------------
def _metrics_strip(g: geo.FacadeGeometry):
    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric("WWR", f"{g.window_to_wall_ratio() * 100:.1f}%")
    m2.metric("Gross area", f"{g.gross_wall_area:.1f} m²")
    m3.metric("Aperture area", f"{g.total_aperture_area:.2f} m²")
    m4.metric("Shading material", f"{g.shading_material_area():.2f} m²")
    m5.metric("Panel families", f"{g.unique_panel_families()}")


# ---------------------------------------------------------------------------
# DESIGN MODE
# ---------------------------------------------------------------------------
def design_mode():
    s = _state()

    # Process any pending elevation click BEFORE drawing the toolbar, so the
    # undo/redo button disabled-states reflect the post-click history in the
    # same run. The event is stored by the keyed plotly_chart below under
    # "elevation"; dedup guards against re-cycling on plain reruns.
    _handle_elevation_click(st.session_state.get("elevation"))

    g = s.geometry()

    # Toolbar: generators + undo/redo.
    st.subheader("Design workspace")
    t = st.columns([1, 1, 1, 1, 1, 1, 1, 2])
    t[0].button("Checker", on_click=_cb_checker, width="stretch")
    t[1].button("Gradient", on_click=_cb_gradient, width="stretch")
    t[2].button("Random", on_click=_cb_random, width="stretch")
    t[3].button("Symmetry", on_click=_cb_symmetry, width="stretch")
    t[4].button("Reset", on_click=_cb_reset, width="stretch")
    t[5].button("↩ Undo", on_click=_cb_undo, disabled=not s.can_undo,
                width="stretch")
    t[6].button("↪ Redo", on_click=_cb_redo, disabled=not s.can_redo,
                width="stretch")

    _metrics_strip(g)

    left, right = st.columns([3, 2], gap="large")

    with left:
        # Interactive, clickable elevation. The on_select event is stored under
        # key "elevation" and processed at the top of design_mode() on the next
        # rerun (which on_select="rerun" triggers immediately after a click).
        st.plotly_chart(
            viz.elevation_figure(g), width="stretch",
            on_select="rerun", selection_mode="points", key="elevation",
        )
        st.caption("Click a panel to cycle its aperture state "
                   "(solid → 25% → 50% → 75% → solid). Row 0 is the top row.")

    with right:
        view = st.radio("View", ["Perspective", "Axonometric", "Panel detail"],
                        horizontal=True, key="design_view")
        if view == "Perspective":
            st.plotly_chart(viz.facade_3d_figure(g), width="stretch")
        elif view == "Axonometric":
            st.plotly_chart(viz.facade_axonometric_figure(g), width="stretch")
        else:
            pc1, pc2 = st.columns(2)
            with pc1:
                pr = st.number_input("Row", 0, g.rows - 1, 0, key="preview_row")
            with pc2:
                pcl = st.number_input("Col", 0, g.cols - 1, 0,
                                      key="preview_col")
            st.plotly_chart(
                viz.panel_preview_figure(g, int(pr), int(pcl)),
                width="stretch")

    st.download_button(
        "Export design (JSON)", data=json.dumps(g.to_dict(), indent=2),
        file_name="facade_design.json", mime="application/json")

    _model_disclaimer()


# ---------------------------------------------------------------------------
# ANALYZE MODE
# ---------------------------------------------------------------------------
def analyze_mode(weather, epw_content, epw_name):
    g = _state().geometry()
    st.subheader("Analyze")
    _metrics_strip(g)

    if weather is None:
        st.warning("Import an EPW weather file in the sidebar to run analysis. "
                   "No results are produced without real climate data.")
        _model_disclaimer()
        return

    shgc = st.slider("Glazing SHGC", 0.05, 0.95, 0.40, 0.05,
                     help="Solar heat gain coefficient of the glazing.")
    out = _radiation_cached(g.to_dict(), epw_content, epw_name, shgc)

    left, right = st.columns([3, 2], gap="large")
    with left:
        mi = pd.Series(out["monthly_incident"])
        mt = pd.Series(out["monthly_transmitted"])
        st.plotly_chart(viz.monthly_radiation_figure(mi, mt), width="stretch")
    with right:
        c1, c2 = st.columns(2)
        c1.metric("Annual incident",
                  f"{out['annual_incident_kwh_m2']:.0f} kWh/m²")
        c2.metric("Annual transmitted",
                  f"{out['annual_transmitted_kwh_m2']:.0f} kWh/m²")
        c3, c4 = st.columns(2)
        c3.metric("Summer incident",
                  f"{out['summer_incident_kwh_m2']:.0f} kWh/m²")
        c4.metric("Winter incident",
                  f"{out['winter_incident_kwh_m2']:.0f} kWh/m²")
        c5, c6 = st.columns(2)
        c5.metric("Facade transmitted",
                  f"{out['annual_transmitted_kwh']:.0f} kWh")
        c6.metric("Mean beam shading",
                  f"{out['mean_beam_shading_fraction'] * 100:.0f}%")
        st.caption(f"Ground albedo used: {out['albedo']:.2f} · "
                   f"orientation azimuth {out['surface_azimuth']:.0f}°")

    monthly_df = pd.DataFrame({
        "month": list(range(1, 13)),
        "incident_kwh_m2": [pd.Series(out["monthly_incident"]).get(m, 0.0)
                            for m in range(1, 13)],
        "transmitted_kwh_m2": [pd.Series(out["monthly_transmitted"]).get(m, 0.0)
                               for m in range(1, 13)],
    })
    d1, d2 = st.columns(2)
    d1.download_button("Export monthly (CSV)", monthly_df.to_csv(index=False),
                       file_name="facade_monthly.csv", mime="text/csv",
                       width="stretch")
    d2.download_button("Export hourly (CSV)", out["hourly_csv"],
                       file_name="facade_hourly.csv", mime="text/csv",
                       width="stretch")
    _model_disclaimer()


# ---------------------------------------------------------------------------
# OPTIMIZE MODE
# ---------------------------------------------------------------------------
def optimize_mode(weather, epw_content, epw_name):
    s = _state()
    g = s.geometry()
    st.subheader("Optimize")
    _metrics_strip(g)

    existing = st.session_state.get("opt_result")
    if weather is None:
        if existing is None:
            st.warning("Import an EPW weather file in the sidebar to optimize. "
                       "No results are produced without real climate data.")
            _model_disclaimer()
            return
        # A sweep was already run this session: no new sweep without weather,
        # but the user may still review, compare and apply existing candidates.
        st.warning("No EPW currently loaded. Showing the last sweep's results; "
                   "re-import weather to run a new sweep. (No results are "
                   "synthesised.)")
        _optimize_results(s, g, existing)
        _model_disclaimer()
        return

    st.caption(f"Baseline is the current design at WWR "
               f"{g.window_to_wall_ratio() * 100:.1f}%. All candidates reuse "
               f"the same aperture layout, so WWR is identical across the "
               f"sweep.")

    c1, c2, c3, c4, c5 = st.columns([1, 1, 1, 1, 1])
    with c1:
        shgc = st.slider("SHGC", 0.05, 0.95, 0.40, 0.05)
    with c2:
        max_depth = st.slider("Max depth (m)", 0.1, 2.0, 1.0, 0.1)
    with c3:
        max_material = st.number_input("Max material (m²)", 0.0, 10000.0,
                                       1000.0, 10.0)
    with c4:
        max_families = st.number_input("Max families", 1, 4, 4)
    with c5:
        st.write("")
        run = st.button("Run sweep", width="stretch")

    if run:
        st.session_state["opt_result"] = _sweep_cached(
            g.to_dict(), epw_content, epw_name, shgc, max_depth,
            float(max_material), int(max_families))
        st.session_state.pop("opt_selected", None)

    result = st.session_state.get("opt_result")
    if result is None:
        st.info("Set constraints and run the sweep.")
        _model_disclaimer()
        return

    _optimize_results(s, g, result)
    _model_disclaimer()


def _optimize_results(s, g, result):
    """Render Pareto plot, candidate table, selection, comparison and apply.

    Shared by the normal (weather-loaded) path and the review-only path so a
    user can inspect and apply an existing sweep even if the EPW upload state
    has reset.
    """
    if opt.verify_equivalent_wwr(result):
        st.success("Equivalent-WWR constraint satisfied: baseline and all "
                   f"candidates share WWR {result.target_wwr * 100:.1f}%.")
    else:
        st.error("WWR constraint violated across candidates.")

    selected = st.session_state.get("opt_selected")

    left, right = st.columns([3, 2], gap="large")
    with left:
        event = st.plotly_chart(
            viz.pareto_figure(result, selected_index=selected),
            width="stretch", on_select="rerun", selection_mode="points",
            key="pareto")
        # Map a Pareto click to a selected candidate index.
        if event:
            pts = event.get("selection", {}).get("points", [])
            if pts and pts[0].get("customdata"):
                st.session_state["opt_selected"] = int(pts[0]["customdata"][0])
                selected = st.session_state["opt_selected"]

        rows = []
        for i, c in enumerate(result.candidates):
            rows.append({
                "idx": i,
                "overhang_m": round(c.overhang_depth, 3),
                "fin_m": round(c.fin_depth, 3),
                "transmitted_kwh_m2": round(c.transmitted_kwh_m2, 2),
                "shading_material_m2": round(c.shading_material_m2, 3),
                "mean_beam_shading_%": round(c.mean_shading_fraction * 100, 1),
                "wwr_%": round(c.wwr * 100, 2),
                "pareto": c.pareto,
            })
        df = pd.DataFrame(rows).sort_values("transmitted_kwh_m2")
        st.dataframe(df, width="stretch", hide_index=True)

    with right:
        st.markdown("**Select a candidate**")
        idx_options = list(range(len(result.candidates)))
        sel_idx = st.selectbox(
            "Candidate index (click a Pareto point or choose here)",
            idx_options,
            index=(selected if selected is not None else 0),
            key="opt_select_box",
        )
        st.session_state["opt_selected"] = sel_idx
        selected = sel_idx

        cand = result.candidates[selected]
        base = result.baseline

        # Preview the candidate's facade geometry (same layout, its shading).
        cand_geom = geo.FacadeGeometry.from_dict(g.to_dict())
        cand_geom.shading = geo.ShadingDevice(cand.overhang_depth,
                                              cand.fin_depth)
        st.plotly_chart(viz.panel_preview_figure(cand_geom, 0, 0, height=260),
                        width="stretch")

        st.markdown("**Baseline vs candidate**")
        cmp_df = pd.DataFrame({
            "metric": ["overhang (m)", "fin (m)", "shading material (m²)",
                       "transmitted (kWh/m²)", "mean beam shading (%)"],
            "baseline": [round(base.overhang_depth, 2),
                         round(base.fin_depth, 2),
                         round(base.shading_material_m2, 2),
                         round(base.transmitted_kwh_m2, 1),
                         round(base.mean_shading_fraction * 100, 1)],
            "candidate": [round(cand.overhang_depth, 2),
                          round(cand.fin_depth, 2),
                          round(cand.shading_material_m2, 2),
                          round(cand.transmitted_kwh_m2, 1),
                          round(cand.mean_shading_fraction * 100, 1)],
        })
        st.dataframe(cmp_df, width="stretch", hide_index=True)

        delta = base.transmitted_kwh_m2 - cand.transmitted_kwh_m2
        st.metric("Transmitted vs baseline", f"{cand.transmitted_kwh_m2:.1f} kWh/m²",
                  delta=f"{-delta:.1f} kWh/m²", delta_color="inverse")

        st.button("Apply to Design", type="primary", width="stretch",
                  on_click=_cb_apply_candidate,
                  args=(cand.overhang_depth, cand.fin_depth))
        if st.session_state.get("_applied_note"):
            st.success(st.session_state.pop("_applied_note"))

    st.download_button("Export candidates (CSV)",
                       pd.DataFrame(rows).to_csv(index=False),
                       file_name="facade_optimization.csv", mime="text/csv")


def _cb_apply_candidate(overhang: float, fin: float):
    """Apply a selected candidate's shading to the authoritative design state.

    Also syncs the sidebar shading widgets so the change is reflected
    everywhere, and leaves a confirmation note.
    """
    _state().apply_shading_from_candidate(overhang, fin)
    st.session_state["overhang"] = overhang
    st.session_state["fin"] = fin
    st.session_state["_applied_note"] = (
        f"Applied overhang {overhang:.2f} m, fin {fin:.2f} m to the design. "
        f"Analyze now reflects this geometry.")


def _model_disclaimer():
    with st.expander("About the model — screening, not simulation"):
        st.markdown(
            "- First-order **screening** of solar radiation on vertical "
            "facade apertures. **Not** a validated building-energy "
            "(EnergyPlus) or daylight (Radiance) simulation.\n"
            "- Solar position from **pvlib** using the EPW's latitude, "
            "longitude, elevation and timezone.\n"
            "- Direct, sky-diffuse and ground-reflected components are "
            "transposed to the vertical plane and reported distinctly.\n"
            "- Overhang/fin shading is a simplified rectangular-shadow model "
            "applied **only to the direct beam**. Diffuse and reflected "
            "components are treated as unshaded (a conservative choice).\n"
            "- Transmitted energy = shaded incident × SHGC (single, "
            "angle-independent SHGC). No thermal mass, HVAC, or inter-panel "
            "reflection.\n"
            "- Units: irradiance W/m²; energy accumulated to kWh/m² and kWh.\n"
            "- When no EPW is loaded, **no results are generated**."
        )


def main():
    mode, weather, epw_content, epw_name = _sidebar()
    if mode == "Design":
        design_mode()
    elif mode == "Analyze":
        analyze_mode(weather, epw_content, epw_name)
    else:
        optimize_mode(weather, epw_content, epw_name)


main()
