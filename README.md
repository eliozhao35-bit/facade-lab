# FacadeLab

**A browser-based tool for parametric façade design and early-stage solar
performance screening.**

_Version 0.2.0._ See [`CHANGELOG.md`](CHANGELOG.md) for release history.

FacadeLab lets you lay out a panelised building façade, open each panel to a
chosen aperture size, add overhangs and fins, point the façade at a compass
direction, and then — using a real weather file — see how much solar radiation
the openings receive and roughly how much heat passes through the glazing over
a year. It also searches shading-device options and shows the trade-off between
reducing solar gain and adding shading material.

> **Screening, not simulation.**
> FacadeLab produces *first-order estimates* to support early design
> exploration and comparison between options. It is **not** a validated
> building-energy model (such as EnergyPlus) or a daylight model (such as
> Radiance). Use it to compare alternatives and build intuition, not to size
> mechanical systems or make compliance claims. See
> [Methodology](#computational-methodology) and
> [Limitations](#assumptions-and-limitations).

---

## Who this is for

- **Computational designers** — a parametric panel/aperture model with
  scriptable geometry and exportable JSON configurations.
- **Architects** — an interactive elevation and 3D view, window-to-wall ratio
  from real opening areas, and shading studies.
- **Environmental performance specialists** — pvlib-based solar geometry,
  direct/diffuse/ground-reflected decomposition on the vertical plane, and
  monthly/seasonal radiation summaries, with every assumption documented.
- **Software developers** — a small, modular, type-hinted Python package with
  UI-independent computation, tests, and CI.

No prior knowledge of the project is assumed.

---

## Screenshots / modes

FacadeLab has three modes, selected in the sidebar:

| Mode | What it does |
|---|---|
| **Design** | Build the façade: grid size, panel dimensions, apertures, orientation, overhangs/fins. See the elevation and interactive 3D. Export the configuration as JSON. |
| **Analyze** | Load an EPW weather file and compute incident radiation (direct / diffuse / ground-reflected), applied shading, and transmitted solar energy. View monthly/seasonal charts. Export CSV. |
| **Optimize** | Sweep shading-device depths at a fixed window-to-wall ratio and plot the Pareto trade-off between annual solar gain and shading material. Export the candidate table. |

---

## Motivation

Façade aperture and shading decisions made early in design have an outsized
effect on solar heat gain, glare and energy use, yet full simulation is slow
and needs expertise that is not always available when the massing is still
moving. FacadeLab targets that early window: fast, transparent, geometry-based
screening that makes the *relative* consequences of aperture size, orientation
and shading legible, and that is honest about being an approximation.

FacadeLab began as a CMU 15-112 term project — a 2D parametric elevation
sketch with four aperture levels and pattern generators (symmetry, checker,
gradient, random). FacadeLab keeps that panel-based design logic and rebuilds
it into a browser application with real geometric window-to-wall ratio,
EPW-driven solar analysis, and multi-objective shading optimisation. See
[Attribution](#attribution-and-provenance).

---

## Computational methodology

### Geometry and window-to-wall ratio
A façade is an `rows × cols` grid of identical rectangular panels of a given
physical width and height. Each panel has an aperture *state* 0–3 mapping to an
opening fraction of the panel face (0.00 / 0.25 / 0.50 / 0.75). The opening is a
centred rectangle geometrically similar to the panel, scaled so its area equals
`fraction × panel_area`.

**Window-to-wall ratio (WWR)** is computed from real areas:

```
WWR = Σ(aperture areas) / (gross wall area)
```

not from an averaged "openness" index. WWR is therefore independent of the
chosen panel size and reflects the actual glazed opening.

### Solar position and irradiance on the façade
Solar position (azimuth, elevation) is computed with
[pvlib](https://pvlib-python.readthedocs.io/) from the EPW file's latitude,
longitude, elevation and timezone. Each hour's horizontal irradiance from the
weather file — global (GHI), direct-normal (DNI) and diffuse-horizontal (DHI) —
is transposed onto the **vertical façade plane** (tilt = 90°, surface azimuth =
façade orientation) using pvlib's transposition, giving three components
reported separately:

- **direct** beam on the plane,
- **sky-diffuse** on the plane,
- **ground-reflected** (using the EPW ground albedo when available, else 0.20).

Azimuth convention: degrees clockwise from north (0 = N, 90 = E, 180 = S,
270 = W). EPW end-of-hour timestamps are shifted to the hour midpoint before
the solar-position calculation.

### Geometric shading of apertures
Overhangs and fins are modelled with a simplified rectangular-shadow method.
For each hour the sun's **vertical profile angle** sets how far an overhang of
depth *d* drops a shadow (`d·tan(profile)`), and the **horizontal profile
angle** sets how far a fin casts sideways. The overhang and fin shadow bands
are combined as a union over the aperture (no double-counting of the shared
corner) to give a shaded fraction in [0, 1]. Shading is applied **only to the
direct beam** (a documented, conservative simplification); diffuse and
ground-reflected components are treated as unshaded.

### Transmitted solar energy
Transmitted energy uses a single, angle-independent **solar heat gain
coefficient (SHGC)**:

```
transmitted = (direct·(1 − shaded_fraction) + sky_diffuse + ground_reflected) × SHGC
```

Hourly irradiance in W/m² integrates over 1-hour steps to Wh/m², reported as
kWh/m² (per unit aperture) and kWh (façade total). Annual, monthly, summer
(Jun–Aug) and winter (Dec–Feb) totals are reported (Northern-Hemisphere season
definition).

### Optimization
The baseline is the current design. Candidate designs **reuse the same aperture
layout**, so WWR is identical across the comparison by construction (the
equivalent-WWR constraint). A **deterministic grid sweep** varies overhang and
fin depth. Each candidate is scored on two minimised objectives — annual
transmitted gain (kWh/m²) and shading-material area (m²) — and the
**non-dominated (Pareto-optimal)** set is identified. User limits on shading
depth, total material and number of unique panel families prune the candidates.

FacadeLab deliberately does **not** assign different solar exposure to coplanar
panels on one flat façade: with no context geometry they see the same sky.
Differentiation comes only from real shading geometry.

---

## Installation

Requires **Python 3.10+** (3.12 recommended; see `runtime.txt`).

```bash
git clone <your-fork-url> facadelab
cd facadelab
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt    # add -r requirements-dev.txt for tests/lint
```

## Usage

```bash
streamlit run app.py
```

Open the URL Streamlit prints (default <http://localhost:8501>).

1. **Design** — set rows/columns, panel size and orientation; edit panels or
   use a pattern generator; add overhang/fin depth. Read off the actual WWR.
   Export the design as JSON.
2. **Analyze** — upload an EPW in the sidebar, pick an SHGC, and read the
   annual/seasonal metrics and monthly chart. Export CSV.
3. **Optimize** — set constraints, run the sweep, and inspect the Pareto plot
   and candidate table. Export CSV.

**Weather files are not bundled.** EPW/TMY datasets carry provider-specific
redistribution terms, so you supply your own. Free EPW files for most locations
are available from the [EnergyPlus weather database](https://energyplus.net/weather)
and [climate.onebuilding.org](https://climate.onebuilding.org/). Example
*design* configurations (no weather) are provided under
[`examples/`](examples/).

### Reproducing an example design
```bash
# Load examples/south_office_wwr50.json inside the Design mode importer,
# or reconstruct it programmatically:
python -c "import json; from facadelab.geometry import FacadeGeometry; \
g=FacadeGeometry.from_dict(json.load(open('examples/south_office_wwr50.json'))); \
print('WWR = %.1f%%' % (g.window_to_wall_ratio()*100))"
```

---

## Project structure

```
facadelab/
├─ app.py                     # Streamlit UI (Design / Analyze / Optimize)
├─ facadelab/                 # UI-independent computation package
│  ├─ geometry.py             # grid, apertures, WWR, shading, 3D geometry
│  ├─ climate.py              # EPW parsing, solar position, vertical irradiance
│  ├─ performance.py          # incident radiation, shading, transmitted energy
│  ├─ optimizer.py            # sweep, Pareto, baseline comparison
│  └─ visualization.py        # Plotly figure builders
├─ tests/                     # pytest suite (see Validation)
├─ examples/                  # reproducible design configurations (JSON)
├─ docs/adr/                  # architecture decision records
├─ .github/workflows/ci.yml   # lint + tests on push/PR
├─ .streamlit/config.toml     # theme + deployment config
├─ requirements.txt           # runtime deps
├─ requirements-dev.txt       # + test/lint deps
├─ runtime.txt                # Python pin for Streamlit Community Cloud
├─ CHANGELOG.md
├─ CONTRIBUTING.md
└─ LICENSE                    # MIT
```

The computation package never imports Streamlit, so it can be scripted, tested
and reused independently of the UI.

---

## Validation

Run the test suite:

```bash
pip install -r requirements-dev.txt
pytest
```

The suite checks, among other things:

- **Actual WWR** — solid, uniform, mixed states; independence from panel size.
- **Shading extremes** — unshaded apertures, fully-shaded apertures, sun behind
  the façade, and the overhang+fin union (no double counting).
- **Orientation vs incidence** — a south façade collects more annual radiation
  than a north façade at mid-northern latitude (a genuine pvlib geometry
  result).
- **Zero irradiance / night** — night hours and all-zero weather yield zero
  incident radiation.
- **Equivalent-WWR constraint** — baseline and every optimization candidate
  share the same WWR.
- **Pareto classification** — verified against known synthetic point sets.
- **Missing-data policy** — radiation and optimization raise rather than
  fabricate results when no weather is supplied.

**A note on test weather.** Tests prefer a real EPW if one is present locally;
otherwise they fall back to a clearly-labelled *synthetic* EPW generated in
`tests/conftest.py`. That synthetic weather exists only to drive the pipeline
deterministically in tests — the application itself never synthesises weather.

---

## Deployment (Streamlit Community Cloud)

1. Push this repository to GitHub.
2. On [share.streamlit.io](https://share.streamlit.io/), create a new app
   pointing at `app.py` on your default branch.
3. Community Cloud reads `requirements.txt` and `runtime.txt` automatically.
   `.streamlit/config.toml` provides the theme. No secrets are required; do not
   add credentials.

---

## Assumptions and limitations

- **Screening, not validated simulation.** No thermal mass, conduction,
  infiltration, HVAC, internal gains, or occupancy.
- Shading reduces **only the direct beam**; diffuse and ground-reflected
  components are treated as unshaded (can overestimate diffuse gains under deep
  shades).
- Shading geometry is a first-order **rectangular-shadow** approximation of an
  overhang flush with the aperture head and symmetric fins flush with the jambs.
- **SHGC** is a single, angle-independent value; no spectral or incidence-angle
  modelling, no frame or divider effects.
- No **inter-panel reflection** and no **context/self-shading** from adjacent
  geometry or neighbouring buildings.
- Ground albedo defaults to **0.20** when the EPW lacks valid albedo values.
- Seasons use the Northern-Hemisphere definition (summer Jun–Aug, winter
  Dec–Feb).
- Results depend entirely on the supplied EPW and should be interpreted as
  typical-year estimates for that file.

---

## Attribution and provenance

- FacadeLab is an **independent extension** of a Carnegie Mellon University
  **15-112 (Fundamentals of Programming)** term project by the author — a
  `cmu_graphics` 2D parametric elevation sketch. The original coursework is
  **not** part of this repository and is preserved separately, unmodified. The
  panel-based design logic and the symmetry/checker/gradient/random generators
  descend from that project.
- Portions of FacadeLab were developed with **AI-assisted tooling**. All
  computational methods, assumptions and limitations are documented here and in
  the source so results can be understood and independently checked. See
  [`CHANGELOG.md`](CHANGELOG.md) and [`docs/adr/`](docs/adr/) for the
  development record and design decisions.
- Solar geometry and irradiance transposition rely on
  [pvlib python](https://pvlib-python.readthedocs.io/). FacadeLab is not
  affiliated with or endorsed by the pvlib project or Streamlit.

---

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). In short: open an issue to discuss,
keep computation UI-independent, add tests for behavioural changes, run `ruff`
and `pytest`, and update `CHANGELOG.md`.

## License

[MIT](LICENSE) © 2026 Kunran Zhao.
