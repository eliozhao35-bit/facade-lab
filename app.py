"""FacadeLab 2.0 - Streamlit application.

Browser-based parametric facade design and environmental-performance screening.
Three modes: Design, Analyze, Optimize.

This file is the UI layer only. All computation lives in the ``facadelab``
package (geometry, climate, performance, optimizer, visualization), which is
UI-independent and unit tested.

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

from facadelab import climate as clim
from facadelab import geometry as geo
from facadelab import optimizer as opt
from facadelab import performance as perf
from facadelab import visualization as viz

st.set_page_config(page_title="FacadeLab 2.0", layout="wide",
                   initial_sidebar_state="expanded")

# ---------------------------------------------------------------------------
# Light architectural styling
# ---------------------------------------------------------------------------
st.markdown(
    """
    <style>
      .stApp { background-color: #f5f5f4; }
      h1, h2, h3 { color: #2f4f4f; font-family: Helvetica, Arial, sans-serif; }
      .metric-note { color: #777; font-size: 0.8rem; }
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
    """Run facade_radiation on a serialisable config and return plain data.

    Cached on the design config + EPW text + SHGC so repeated views are cheap.
    """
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
                  max_families: int) -> dict:
    g = geo.FacadeGeometry.from_dict(config)
    w = _parse_epw_cached(epw_content, epw_name)
    res = opt.sweep_shading(
        g, w, shgc=shgc,
        max_shading_depth=max_depth,
        max_total_material=max_material,
        max_unique_families=max_families,
    )
    return res  # OptimizationResult is picklable (dataclasses of floats)


# ---------------------------------------------------------------------------
# Session state
# ---------------------------------------------------------------------------
def _init_state():
    if "facade" not in st.session_state:
        st.session_state.rows = 4
        st.session_state.cols = 6
        st.session_state.facade = geo.make_facade(4, 6)
        st.session_state.panel_width = 1.5
        st.session_state.panel_height = 1.5
        st.session_state.orientation = 180.0
        st.session_state.overhang = 0.0
        st.session_state.fin = 0.0


def _current_geometry() -> geo.FacadeGeometry:
    return geo.FacadeGeometry(
        rows=st.session_state.rows,
        cols=st.session_state.cols,
        panel_width=st.session_state.panel_width,
        panel_height=st.session_state.panel_height,
        orientation=st.session_state.orientation,
        facade=[list(r) for r in st.session_state.facade],
        shading=geo.ShadingDevice(st.session_state.overhang, st.session_state.fin),
    )


def _resize_facade(rows: int, cols: int):
    old = st.session_state.facade
    new = geo.make_facade(rows, cols)
    for r in range(min(rows, len(old))):
        for c in range(min(cols, len(old[0]))):
            new[r][c] = old[r][c]
    st.session_state.facade = new
    st.session_state.rows = rows
    st.session_state.cols = cols


_init_state()

st.title("FacadeLab 2.0")
st.caption("Parametric facade design and environmental performance screening — "
           "an independent extension of the original CMU 15-112 project.")

mode = st.sidebar.radio("Mode", ["Design", "Analyze", "Optimize"])

# EPW upload lives in the sidebar so it is shared by all modes.
st.sidebar.markdown("---")
st.sidebar.subheader("Weather (EPW)")
epw_file = st.sidebar.file_uploader("Import EPW weather file", type=["epw"])
epw_content = None
epw_name = None
weather = None
if epw_file is not None:
    epw_content = epw_file.getvalue().decode("latin-1")
    epw_name = epw_file.name
    try:
        weather = _parse_epw_cached(epw_content, epw_name)
        loc = weather.location
        st.sidebar.success(
            f"{loc.city}, {loc.country}\n\n"
            f"lat {loc.latitude:.3f}, lon {loc.longitude:.3f}, "
            f"tz {loc.timezone:+.0f}, elev {loc.elevation:.0f} m"
        )
    except Exception as e:  # noqa: BLE001
        st.sidebar.error(f"Could not parse EPW: {e}")
        weather = None
else:
    st.sidebar.info("No EPW loaded. Analyze and Optimize need weather data; "
                    "no results are synthesised without it.")


# ---------------------------------------------------------------------------
# DESIGN MODE
# ---------------------------------------------------------------------------
def design_mode():
    st.header("Design")
    left, right = st.columns([2, 1], gap="large")

    with right:
        st.subheader("Parameters")
        rows = st.number_input("Rows", 1, 20, st.session_state.rows)
        cols = st.number_input("Columns", 1, 20, st.session_state.cols)
        if rows != st.session_state.rows or cols != st.session_state.cols:
            _resize_facade(int(rows), int(cols))

        st.session_state.panel_width = st.number_input(
            "Panel width (m)", 0.1, 10.0, st.session_state.panel_width, 0.1)
        st.session_state.panel_height = st.number_input(
            "Panel height (m)", 0.1, 10.0, st.session_state.panel_height, 0.1)

        orient_label = st.selectbox(
            "Orientation (facade normal)",
            ["South (180°)", "North (0°)", "East (90°)", "West (270°)",
             "Custom"],
            index=0,
        )
        orient_map = {"South (180°)": 180.0, "North (0°)": 0.0,
                      "East (90°)": 90.0, "West (270°)": 270.0}
        if orient_label == "Custom":
            st.session_state.orientation = st.number_input(
                "Custom azimuth (° clockwise from N)", 0.0, 359.9,
                st.session_state.orientation, 1.0)
        else:
            st.session_state.orientation = orient_map[orient_label]

        st.markdown("**Shading devices**")
        st.session_state.overhang = st.slider(
            "Overhang depth (m)", 0.0, 2.0, st.session_state.overhang, 0.05)
        st.session_state.fin = st.slider(
            "Fin depth (m)", 0.0, 2.0, st.session_state.fin, 0.05)

        st.markdown("**Pattern generators**")
        c1, c2 = st.columns(2)
        with c1:
            if st.button("Checker"):
                geo.apply_checker(st.session_state.facade)
            if st.button("Gradient"):
                geo.apply_gradient(st.session_state.facade)
        with c2:
            if st.button("Random"):
                geo.apply_random(st.session_state.facade)
            if st.button("Reset"):
                geo.reset_facade(st.session_state.facade)
        if st.button("Apply vertical symmetry"):
            geo.apply_symmetry(st.session_state.facade)

    with left:
        st.subheader("Panel aperture editor")
        st.caption("Each selector sets a panel's aperture state "
                   "(0 solid → 3 most open). Row 0 is the top row.")
        facade = st.session_state.facade
        for r in range(st.session_state.rows):
            cols_ui = st.columns(st.session_state.cols)
            for c in range(st.session_state.cols):
                with cols_ui[c]:
                    facade[r][c] = st.selectbox(
                        f"r{r}c{c}", [0, 1, 2, 3],
                        index=facade[r][c],
                        key=f"cell_{r}_{c}",
                        label_visibility="collapsed",
                    )

        g = _current_geometry()
        st.plotly_chart(viz.elevation_figure(g), use_container_width=True)
        st.plotly_chart(viz.facade_3d_figure(g), use_container_width=True)

    g = _current_geometry()
    st.markdown("---")
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Actual WWR", f"{g.window_to_wall_ratio()*100:.1f}%")
    m2.metric("Gross wall area", f"{g.gross_wall_area:.1f} m²")
    m3.metric("Total aperture area", f"{g.total_aperture_area:.2f} m²")
    m4.metric("Shading material", f"{g.shading_material_area():.2f} m²")
    st.caption("WWR is computed from real geometric opening areas "
               "(Σ aperture area ÷ gross wall area), not an averaged index.")

    # JSON config export.
    st.download_button(
        "Export design (JSON)",
        data=json.dumps(g.to_dict(), indent=2),
        file_name="facade_design.json",
        mime="application/json",
    )


# ---------------------------------------------------------------------------
# ANALYZE MODE
# ---------------------------------------------------------------------------
def analyze_mode():
    st.header("Analyze")
    _model_disclaimer()

    if weather is None:
        st.warning("Import an EPW weather file in the sidebar to run analysis. "
                   "No results are produced without real climate data.")
        return

    shgc = st.slider("Glazing SHGC", 0.05, 0.95, 0.40, 0.05,
                     help="Solar heat gain coefficient of the glazing.")

    g = _current_geometry()
    out = _radiation_cached(g.to_dict(), epw_content, epw_name, shgc)

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Annual incident", f"{out['annual_incident_kwh_m2']:.0f} kWh/m²")
    c2.metric("Annual transmitted",
              f"{out['annual_transmitted_kwh_m2']:.0f} kWh/m²")
    c3.metric("Summer incident", f"{out['summer_incident_kwh_m2']:.0f} kWh/m²")
    c4.metric("Winter incident", f"{out['winter_incident_kwh_m2']:.0f} kWh/m²")

    c5, c6, c7 = st.columns(3)
    c5.metric("Facade transmitted (total)",
              f"{out['annual_transmitted_kwh']:.0f} kWh")
    c6.metric("Mean beam shading",
              f"{out['mean_beam_shading_fraction']*100:.0f}%")
    c7.metric("Ground albedo used", f"{out['albedo']:.2f}")

    mi = pd.Series(out["monthly_incident"])
    mt = pd.Series(out["monthly_transmitted"])
    st.plotly_chart(viz.monthly_radiation_figure(mi, mt),
                    use_container_width=True)

    # CSV export of monthly summary + hourly series.
    monthly_df = pd.DataFrame({
        "month": list(range(1, 13)),
        "incident_kwh_m2": [mi.get(m, 0.0) for m in range(1, 13)],
        "transmitted_kwh_m2": [mt.get(m, 0.0) for m in range(1, 13)],
    })
    st.download_button("Export monthly results (CSV)",
                       monthly_df.to_csv(index=False),
                       file_name="facade_monthly.csv", mime="text/csv")
    st.download_button("Export hourly results (CSV)",
                       out["hourly_csv"],
                       file_name="facade_hourly.csv", mime="text/csv")


# ---------------------------------------------------------------------------
# OPTIMIZE MODE
# ---------------------------------------------------------------------------
def optimize_mode():
    st.header("Optimize")
    _model_disclaimer()

    if weather is None:
        st.warning("Import an EPW weather file in the sidebar to optimize. "
                   "No results are produced without real climate data.")
        return

    g = _current_geometry()
    st.caption(f"Baseline is the current design at WWR "
               f"{g.window_to_wall_ratio()*100:.1f}%. All candidates reuse the "
               f"same aperture layout, so WWR is identical across the sweep.")

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        shgc = st.slider("SHGC", 0.05, 0.95, 0.40, 0.05)
    with c2:
        max_depth = st.slider("Max shading depth (m)", 0.1, 2.0, 1.0, 0.1)
    with c3:
        max_material = st.number_input("Max total material (m²)", 0.0,
                                       10000.0, 1000.0, 10.0)
    with c4:
        max_families = st.number_input("Max unique panel families", 1, 4, 4)

    if st.button("Run deterministic sweep"):
        result = _sweep_cached(g.to_dict(), epw_content, epw_name, shgc,
                               max_depth, float(max_material), int(max_families))
        st.session_state["opt_result"] = result

    result = st.session_state.get("opt_result")
    if result is None:
        st.info("Set constraints and run the sweep.")
        return

    ok = opt.verify_equivalent_wwr(result)
    if ok:
        st.success("Equivalent-WWR constraint satisfied: baseline and all "
                   f"candidates share WWR {result.target_wwr*100:.1f}%.")
    else:
        st.error("WWR constraint violated across candidates.")

    st.plotly_chart(viz.pareto_figure(result), use_container_width=True)

    rows = []
    for c in result.candidates:
        rows.append({
            "overhang_m": round(c.overhang_depth, 3),
            "fin_m": round(c.fin_depth, 3),
            "transmitted_kwh_m2": round(c.transmitted_kwh_m2, 2),
            "shading_material_m2": round(c.shading_material_m2, 3),
            "mean_beam_shading_%": round(c.mean_shading_fraction * 100, 1),
            "wwr_%": round(c.wwr * 100, 2),
            "pareto": c.pareto,
        })
    df = pd.DataFrame(rows).sort_values("transmitted_kwh_m2")
    st.dataframe(df, use_container_width=True, hide_index=True)

    b = result.baseline
    st.markdown(
        f"**Baseline (current design):** transmitted "
        f"{b.transmitted_kwh_m2:.1f} kWh/m², shading material "
        f"{b.shading_material_m2:.2f} m²."
    )
    best = min(result.pareto_candidates,
               key=lambda c: c.transmitted_kwh_m2, default=None)
    if best is not None:
        reduction = b.transmitted_kwh_m2 - best.transmitted_kwh_m2
        st.markdown(
            f"**Lowest-gain Pareto option:** overhang {best.overhang_depth:.2f} m, "
            f"fin {best.fin_depth:.2f} m → transmitted "
            f"{best.transmitted_kwh_m2:.1f} kWh/m² "
            f"({reduction:.1f} kWh/m² below baseline) using "
            f"{best.shading_material_m2:.2f} m² of shading material."
        )

    st.download_button("Export candidates (CSV)", df.to_csv(index=False),
                       file_name="facade_optimization.csv", mime="text/csv")


def _model_disclaimer():
    with st.expander("About the model — screening, not simulation"):
        st.markdown(
            "- First-order **screening** of solar radiation on vertical "
            "facade apertures. **Not** a validated building-energy "
            "(EnergyPlus) or daylight (Radiance) simulation.\n"
            "- Solar position from **pvlib** using the EPW's latitude, "
            "longitude, elevation and timezone.\n"
            "- Direct, sky-diffuse and ground-reflected components are "
            "transposed to the vertical plane; direct, diffuse and "
            "ground-reflected are reported distinctly.\n"
            "- Overhang/fin shading is a simplified rectangular-shadow model "
            "applied **only to the direct beam**. Diffuse and reflected "
            "components are treated as unshaded (a conservative choice).\n"
            "- Transmitted energy = shaded incident × SHGC (single, "
            "angle-independent SHGC). No thermal mass, HVAC, or inter-panel "
            "reflection.\n"
            "- Units: irradiance W/m²; energy accumulated to kWh/m² and kWh.\n"
            "- When no EPW is loaded, **no results are generated**."
        )


if mode == "Design":
    design_mode()
elif mode == "Analyze":
    analyze_mode()
else:
    optimize_mode()
