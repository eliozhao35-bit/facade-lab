"""FacadeLab 2.0 - parametric facade design and environmental screening.

An independent extension of the original CMU 15-112 parametric facade
designer (preserved unchanged under ``legacy/main.py``).

Modules
-------
geometry      : panel grid, aperture state, WWR, shading devices, 3D geometry
climate       : EPW parsing, solar position (pvlib), vertical-surface irradiance
performance   : incident radiation, geometric shading, transmitted energy
optimizer     : parameter sweeps, Pareto classification, baseline comparison
visualization : Plotly elevation / 3D / chart builders (UI-independent)

The computational modules (geometry, climate, performance, optimizer) do not
import Streamlit and can be tested and reused independently of the UI.

Units and conventions
----------------------
- Lengths in metres (m), areas in square metres (m^2).
- Irradiance in W/m^2; radiation energy accumulated in Wh/m^2 and kWh/m^2.
- Azimuth: degrees clockwise from north (0=N, 90=E, 180=S, 270=W),
  matching pvlib's solar azimuth convention.
- A facade orientation is the compass azimuth of its OUTWARD normal.

This tool performs SCREENING calculations, not validated building-energy or
daylight simulation. See ``performance.py`` for the model limitations.
"""

__version__ = "2.0.0"
