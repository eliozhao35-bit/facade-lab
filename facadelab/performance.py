"""Performance: incident radiation, geometric shading and transmitted energy.

This module is UI-independent.

What this is
------------
A SCREENING calculator. It combines:
  1. Plane-of-array (POA) irradiance on the vertical facade (from climate.py).
  2. A simplified geometric shading fraction for rectangular apertures with a
     horizontal overhang and vertical side fins.
  3. Aperture areas and an adjustable SHGC to estimate transmitted solar energy.

What this is NOT
----------------
This is NOT a validated building-energy or daylight simulation. In particular:
  - No thermal mass, conduction, infiltration, HVAC or internal gains.
  - No inter-reflection between panels, no context/self-shading from adjacent
    buildings, no diffuse-shading view-factor reduction beyond the simple
    fraction applied to beam radiation.
  - Shading is applied only to the DIRECT beam component. Diffuse and
    ground-reflected components are treated as unshaded by the device (a
    conservative screening choice that overestimates diffuse gains under
    deep shades). This limitation is stated so results are not mistaken for
    EnergyPlus/Radiance output.
  - SHGC is treated as a single angle-independent number.

All radiation energies are accumulated from hourly W/m^2 over 1-hour steps,
so hourly irradiance in W/m^2 integrates to Wh/m^2 numerically equal to the
mean. Results are reported in kWh/m^2 and kWh.

Missing-data policy
-------------------
Every public function requires real POA irradiance derived from a user EPW.
Nothing here fabricates weather or fills missing climate with synthetic data.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .climate import WeatherData, solar_position, vertical_irradiance
from .geometry import FacadeGeometry

# Meteorological season months (Northern-Hemisphere default).
SUMMER_MONTHS = (6, 7, 8)
WINTER_MONTHS = (12, 1, 2)


def beam_shading_fraction(
    opening_width: float,
    opening_height: float,
    overhang_depth: float,
    fin_depth: float,
    profile_angle_vertical_deg: float,
    profile_angle_horizontal_deg: float,
) -> float:
    """Fraction (0..1) of an aperture's beam-lit area blocked by shades.

    Simplified geometric model for a rectangular aperture with a horizontal
    overhang flush with the aperture head and symmetric vertical fins flush
    with the two jambs.

    Parameters
    ----------
    opening_width, opening_height : float
        Aperture dimensions (m).
    overhang_depth, fin_depth : float
        Projection depths of the overhang and each fin (m).
    profile_angle_vertical_deg : float
        Vertical profile (shadow) angle of the sun measured in the plane
        perpendicular to the facade. The shadow dropped by a horizontal
        overhang of depth d is ``d * tan(vertical_profile)`` high.
    profile_angle_horizontal_deg : float
        Horizontal profile angle (sun azimuth relative to the facade normal,
        projected). The shadow cast sideways by a fin of depth d is
        ``d * tan(horizontal_profile)`` wide.

    Returns
    -------
    float
        Shaded fraction of the aperture area, clamped to [0, 1]. When the sun
        is behind the facade (profile angle >= 90 deg) the aperture receives no
        beam, so this returns 1.0 (fully "shaded" from beam).

    Model notes
    -----------
    - Overhang shadow height and fin shadow width are computed independently
      and combined as the union of the two shadowed strips over the aperture
      (shadow area = H*ow + W*oh - H*W for the overlapping corner), then
      divided by the aperture area. This is a standard first-order overhang/fin
      screening approximation and ignores partial penetration geometry subtler
      than rectangular shadow bands.
    """
    if opening_width <= 0 or opening_height <= 0:
        return 0.0

    # Sun behind the facade -> no beam reaches the aperture.
    if profile_angle_vertical_deg >= 90.0 or profile_angle_vertical_deg < 0.0:
        return 1.0
    if abs(profile_angle_horizontal_deg) >= 90.0:
        return 1.0

    vt = np.tan(np.radians(profile_angle_vertical_deg))
    ht = np.tan(np.radians(abs(profile_angle_horizontal_deg)))

    shadow_h = min(overhang_depth * vt, opening_height)  # overhang drop
    shadow_w = min(fin_depth * ht, opening_width)         # fin sideways

    shaded = (shadow_h * opening_width
              + shadow_w * opening_height
              - shadow_h * shadow_w)
    frac = shaded / (opening_width * opening_height)
    return float(min(1.0, max(0.0, frac)))


def _profile_angles(
    solpos: pd.DataFrame, surface_azimuth: float
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return (vertical_profile, horizontal_profile, sun_in_front) arrays.

    vertical_profile : the overhang shadow angle (deg), derived from solar
        elevation and the horizontal angle between sun and surface normal.
    horizontal_profile : signed horizontal angle of the sun from the facade
        normal (deg); its magnitude drives fin shading.
    sun_in_front : boolean mask, True when the sun is above the horizon AND in
        front of the facade (|azimuth difference| < 90 deg).
    """
    elev = solpos["apparent_elevation"].to_numpy(dtype=float)
    sun_az = solpos["azimuth"].to_numpy(dtype=float)

    # Signed horizontal angle between sun azimuth and surface normal azimuth,
    # wrapped to [-180, 180].
    dgamma = ((sun_az - surface_azimuth + 180.0) % 360.0) - 180.0
    horizontal_profile = dgamma

    sun_in_front = (elev > 0) & (np.abs(dgamma) < 90.0)

    # Vertical profile angle for an overhang (a.k.a. profile angle):
    #   tan(profile) = tan(elevation) / cos(horizontal angle)
    with np.errstate(divide="ignore", invalid="ignore"):
        cos_h = np.cos(np.radians(dgamma))
        tan_prof = np.tan(np.radians(np.clip(elev, 0, 89.999))) / cos_h
    vertical_profile = np.degrees(np.arctan(tan_prof))
    # Where sun is not in front, mark as behind (>=90) so beam is zeroed.
    vertical_profile = np.where(sun_in_front, vertical_profile, 90.0)

    return vertical_profile, horizontal_profile, sun_in_front


@dataclass
class PerformanceResult:
    """Container for facade radiation-screening outputs.

    All per-area quantities are kWh/m^2 of aperture; totals are kWh for the
    whole facade's apertures over the simulated period (a full EPW year).

    Fields
    ------
    hourly : DataFrame
        Columns ``poa_global``, ``poa_direct``, ``poa_diffuse``,
        ``poa_ground``, ``incident_on_aperture`` and
        ``transmitted`` (all W/m^2, per unit aperture area).
    annual_incident_kwh_m2, annual_transmitted_kwh_m2 : float
    monthly_incident_kwh_m2, monthly_transmitted_kwh_m2 : pd.Series
        Indexed by month 1..12.
    summer_incident_kwh_m2, winter_incident_kwh_m2 : float
    total_aperture_area_m2 : float
    annual_transmitted_kwh : float
        Facade total (per-area * aperture area).
    shgc, albedo, surface_azimuth : floats echoing the inputs.
    mean_beam_shading_fraction : float
        Area-time-weighted average of the applied beam shading fraction.
    """

    hourly: pd.DataFrame
    annual_incident_kwh_m2: float
    annual_transmitted_kwh_m2: float
    monthly_incident_kwh_m2: pd.Series
    monthly_transmitted_kwh_m2: pd.Series
    summer_incident_kwh_m2: float
    winter_incident_kwh_m2: float
    summer_transmitted_kwh_m2: float
    winter_transmitted_kwh_m2: float
    total_aperture_area_m2: float
    annual_transmitted_kwh: float
    annual_incident_kwh: float
    shgc: float
    albedo: float
    surface_azimuth: float
    mean_beam_shading_fraction: float


def facade_radiation(
    geom: FacadeGeometry,
    weather: WeatherData,
    shgc: float = 0.4,
    albedo: float | None = None,
    sky_model: str = "isotropic",
) -> PerformanceResult:
    """Compute screening radiation and transmitted energy for a facade.

    Parameters
    ----------
    geom : FacadeGeometry
        Facade with orientation, apertures and shading devices.
    weather : WeatherData
        Parsed EPW (required; nothing is synthesised when absent).
    shgc : float
        Solar heat gain coefficient of the glazing, 0..1. Applied to the
        shaded incident radiation to estimate transmitted energy.
    albedo : float, optional
        Ground albedo; defaults to the EPW-derived value.
    sky_model : str
        Diffuse sky model for the transposition.

    Returns
    -------
    PerformanceResult

    Raises
    ------
    ValueError
        If ``weather`` is None or ``shgc`` is outside [0, 1].
    """
    if weather is None:
        raise ValueError(
            "Weather data is required. Import an EPW file; this tool does not "
            "synthesise climate data."
        )
    if not (0.0 <= shgc <= 1.0):
        raise ValueError("SHGC must be between 0 and 1.")

    surface_azimuth = geom.orientation
    poa = vertical_irradiance(weather, surface_azimuth, albedo=albedo,
                              model=sky_model)
    solpos = solar_position(weather)
    vprof, hprof, in_front = _profile_angles(solpos, surface_azimuth)

    # Representative aperture dimensions: use area-weighted mean opening size so
    # the single shading fraction reflects the actual apertures present.
    dims = [
        geom.aperture_dimensions(r, c)
        for r in range(geom.rows)
        for c in range(geom.cols)
    ]
    glazed = [(w, h) for (w, h) in dims if w > 0 and h > 0]
    if glazed:
        mean_ow = float(np.mean([w for w, h in glazed]))
        mean_oh = float(np.mean([h for w, h in glazed]))
    else:
        mean_ow = mean_oh = 0.0

    n = len(poa.index)
    shade_frac = np.zeros(n, dtype=float)
    if geom.shading.overhang_depth > 0 or geom.shading.fin_depth > 0:
        for i in range(n):
            if not in_front[i]:
                shade_frac[i] = 1.0  # no beam anyway
                continue
            shade_frac[i] = beam_shading_fraction(
                mean_ow, mean_oh,
                geom.shading.overhang_depth, geom.shading.fin_depth,
                vprof[i], hprof[i],
            )

    poa_direct = poa["poa_direct"].to_numpy(dtype=float)
    poa_diffuse = poa["poa_sky_diffuse"].to_numpy(dtype=float)
    poa_ground = poa["poa_ground_diffuse"].to_numpy(dtype=float)

    # Shading reduces ONLY the direct beam (documented limitation).
    direct_after_shade = poa_direct * (1.0 - shade_frac)
    incident = direct_after_shade + poa_diffuse + poa_ground
    transmitted = incident * shgc

    hourly = pd.DataFrame(
        {
            "poa_global": poa["poa_global"].to_numpy(dtype=float),
            "poa_direct": poa_direct,
            "poa_diffuse": poa_diffuse,
            "poa_ground": poa_ground,
            "beam_shading_fraction": shade_frac,
            "incident_on_aperture": incident,
            "transmitted": transmitted,
        },
        index=poa.index,
    )

    # Wh/m^2 per hour == W/m^2 value (1-hour steps). Sum -> Wh/m^2 -> kWh/m^2.
    annual_incident_kwh_m2 = float(incident.sum()) / 1000.0
    annual_transmitted_kwh_m2 = float(transmitted.sum()) / 1000.0

    months = hourly.index.month
    monthly_incident = (
        pd.Series(incident, index=months).groupby(level=0).sum() / 1000.0
    )
    monthly_transmitted = (
        pd.Series(transmitted, index=months).groupby(level=0).sum() / 1000.0
    )
    monthly_incident = monthly_incident.reindex(range(1, 13), fill_value=0.0)
    monthly_transmitted = monthly_transmitted.reindex(range(1, 13), fill_value=0.0)

    summer_inc = float(monthly_incident.loc[list(SUMMER_MONTHS)].sum())
    winter_inc = float(monthly_incident.loc[list(WINTER_MONTHS)].sum())
    summer_tr = float(monthly_transmitted.loc[list(SUMMER_MONTHS)].sum())
    winter_tr = float(monthly_transmitted.loc[list(WINTER_MONTHS)].sum())

    aperture_area = geom.total_aperture_area

    # Area-time-weighted mean shading fraction over beam-lit hours.
    beam_sum = float(poa_direct.sum())
    if beam_sum > 0:
        mean_shade = float((poa_direct * shade_frac).sum() / beam_sum)
    else:
        mean_shade = 0.0

    return PerformanceResult(
        hourly=hourly,
        annual_incident_kwh_m2=annual_incident_kwh_m2,
        annual_transmitted_kwh_m2=annual_transmitted_kwh_m2,
        monthly_incident_kwh_m2=monthly_incident,
        monthly_transmitted_kwh_m2=monthly_transmitted,
        summer_incident_kwh_m2=summer_inc,
        winter_incident_kwh_m2=winter_inc,
        summer_transmitted_kwh_m2=summer_tr,
        winter_transmitted_kwh_m2=winter_tr,
        total_aperture_area_m2=aperture_area,
        annual_transmitted_kwh=annual_transmitted_kwh_m2 * aperture_area,
        annual_incident_kwh=annual_incident_kwh_m2 * aperture_area,
        shgc=shgc,
        albedo=albedo if albedo is not None else weather.ground_albedo,
        surface_azimuth=surface_azimuth,
        mean_beam_shading_fraction=mean_shade,
    )
