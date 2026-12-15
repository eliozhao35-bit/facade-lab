"""Climate: EPW parsing, solar position and vertical-surface irradiance.

This module is UI-independent. It depends on pvlib for solar geometry and the
Perez/isotropic transposition of horizontal irradiance onto a tilted (here,
vertical) plane.

Units and conventions
----------------------
- Irradiance (DNI, DHI, GHI, plane-of-array) in W/m^2.
- Temperatures in deg C; pressure in Pa.
- Azimuth: degrees clockwise from north (0=N, 90=E, 180=S, 270=W).
- EPW timestamps: EnergyPlus labels each hourly record with the END of the
  hour (1..24). We shift to the hour MIDPOINT (subtract 30 min) before
  computing solar position, which is the convention pvlib's EPW reader uses.

Missing-data policy
-------------------
If no EPW is supplied, no irradiance is produced. The functions here raise or
return empty results rather than fabricating weather. Synthetic weather is
never generated.
"""

from __future__ import annotations

import datetime as _dt
import io
from dataclasses import dataclass

import pandas as pd


def _fixed_offset_tz(hours: float):
    """Return a fixed UTC-offset tzinfo for the given hour offset."""
    return _dt.timezone(_dt.timedelta(hours=hours))


EPW_COLUMNS = [
    "year", "month", "day", "hour", "minute", "datasource",
    "dry_bulb_c", "dew_point_c", "rel_humidity", "atmos_pressure_pa",
    "etr_wh_m2", "etrn_wh_m2", "horizontal_ir_wh_m2",
    "ghi", "dni", "dhi",
    "global_hor_illum", "direct_normal_illum", "diffuse_hor_illum",
    "zenith_luminance",
    "wind_direction", "wind_speed",
    "total_sky_cover", "opaque_sky_cover", "visibility",
    "ceiling_height", "present_weather_obs", "present_weather_codes",
    "precipitable_water", "aerosol_optical_depth", "snow_depth",
    "days_since_snow", "albedo", "liquid_precip_depth", "liquid_precip_rate",
]


@dataclass
class EPWLocation:
    """Geographic metadata parsed from an EPW LOCATION header row."""

    city: str
    state: str
    country: str
    source: str
    wmo: str
    latitude: float
    longitude: float
    timezone: float      # hours offset from UTC
    elevation: float     # metres


@dataclass
class WeatherData:
    """Parsed EPW data: location metadata plus the hourly DataFrame.

    The DataFrame is indexed by a tz-aware DatetimeIndex at hour midpoints and
    carries at least the columns ``ghi``, ``dni``, ``dhi``, ``dry_bulb_c`` and
    the raw EPW albedo column.
    """

    location: EPWLocation
    data: pd.DataFrame
    source_name: str = ""

    @property
    def ground_albedo(self) -> float:
        """Representative ground albedo (mean of valid EPW albedo values).

        EPW uses 999 as the missing flag for albedo; those are ignored. If no
        valid albedo is present, falls back to 0.2 (a common default for
        green/urban ground), which is a documented assumption, not weather.
        """
        alb = self.data.get("albedo")
        if alb is None:
            return 0.2
        valid = alb[(alb > 0) & (alb < 1)]
        if len(valid) == 0:
            return 0.2
        return float(valid.mean())


def _parse_location_row(row: str) -> EPWLocation:
    parts = row.rstrip("\n").split(",")
    # LOCATION,city,state,country,source,wmo,lat,lon,tz,elevation
    return EPWLocation(
        city=parts[1],
        state=parts[2],
        country=parts[3],
        source=parts[4],
        wmo=parts[5],
        latitude=float(parts[6]),
        longitude=float(parts[7]),
        timezone=float(parts[8]),
        elevation=float(parts[9]),
    )


def parse_epw(content: str, source_name: str = "") -> WeatherData:
    """Parse EPW text content into a :class:`WeatherData`.

    Parameters
    ----------
    content : str
        The full text of an EPW file.
    source_name : str
        Optional label (e.g. filename) stored for display.

    Raises
    ------
    ValueError
        If the content does not look like an EPW file (missing LOCATION header
        or too few data rows).
    """
    lines = content.splitlines()
    if not lines or not lines[0].upper().startswith("LOCATION"):
        raise ValueError("Not a valid EPW file: missing LOCATION header row.")

    location = _parse_location_row(lines[0])

    # EPW has 8 header rows; hourly data begins at line index 8.
    data_lines = lines[8:]
    data_lines = [ln for ln in data_lines if ln.strip()]
    if len(data_lines) < 24:
        raise ValueError("EPW contains too few data rows to be usable.")

    buf = io.StringIO("\n".join(data_lines))
    df = pd.read_csv(buf, header=None)

    # Keep only as many columns as we have names for; EPW has 35 data fields.
    ncols = min(len(EPW_COLUMNS), df.shape[1])
    df = df.iloc[:, :ncols]
    df.columns = EPW_COLUMNS[:ncols]

    # Build timestamps at hour midpoints. EPW hour runs 1..24 (end of hour).
    # Use a fixed non-leap reference year for a clean 8760-step index.
    year = 2021
    # hour 24 -> next day's hour 0; pandas handles via timedelta below.
    base = pd.to_datetime(
        {
            "year": year,
            "month": df["month"],
            "day": df["day"],
            "hour": 0,
        }
    )
    # End-of-hour label -> midpoint: (hour) o'clock minus 30 minutes.
    ts = base + pd.to_timedelta(df["hour"].astype(int), unit="h") \
        - pd.Timedelta(minutes=30)

    tz = _fixed_offset_tz(location.timezone)
    idx = pd.DatetimeIndex(ts).tz_localize(tz)
    df.index = idx

    for col in ("ghi", "dni", "dhi", "dry_bulb_c", "atmos_pressure_pa"):
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    return WeatherData(location=location, data=df, source_name=source_name)


def solar_position(weather: WeatherData) -> pd.DataFrame:
    """Compute solar position for every timestamp using pvlib.

    Returns a DataFrame aligned to ``weather.data.index`` with columns
    ``apparent_zenith``, ``zenith``, ``apparent_elevation``, ``elevation``,
    ``azimuth`` (deg clockwise from north) and ``equation_of_time``.

    Uses the EPW latitude, longitude and elevation. Pressure and temperature
    from the weather file refine refraction when available.
    """
    import pvlib

    loc = weather.location
    times = weather.data.index

    pressure = None
    temperature = None
    if "atmos_pressure_pa" in weather.data:
        p = weather.data["atmos_pressure_pa"]
        p = p[(p > 30000) & (p < 120000)]
        if len(p):
            pressure = float(p.mean())
    if "dry_bulb_c" in weather.data:
        t = weather.data["dry_bulb_c"]
        t = t[(t > -70) & (t < 70)]
        if len(t):
            temperature = float(t.mean())

    kwargs = {}
    if pressure is not None:
        kwargs["pressure"] = pressure
    if temperature is not None:
        kwargs["temperature"] = temperature

    solpos = pvlib.solarposition.get_solarposition(
        times, loc.latitude, loc.longitude, altitude=loc.elevation, **kwargs
    )
    return solpos


def vertical_irradiance(
    weather: WeatherData,
    surface_azimuth: float,
    albedo: float | None = None,
    model: str = "isotropic",
) -> pd.DataFrame:
    """Transpose horizontal irradiance onto a vertical facade plane.

    Parameters
    ----------
    weather : WeatherData
    surface_azimuth : float
        Compass azimuth (deg) of the facade outward normal (0=N,90=E,180=S).
    albedo : float, optional
        Ground albedo for the reflected component. Defaults to the EPW-derived
        value (:attr:`WeatherData.ground_albedo`).
    model : str
        Sky diffuse model passed to pvlib (``"isotropic"`` by default; also
        accepts ``"perez"`` etc.).

    Returns
    -------
    DataFrame indexed like the weather data with columns:
        ``poa_global``, ``poa_direct``, ``poa_diffuse``,
        ``poa_sky_diffuse``, ``poa_ground_diffuse`` (all W/m^2).

    Notes
    -----
    Surface tilt is fixed at 90 deg (vertical). Night hours (sun below the
    horizon) yield zero direct beam automatically because the angle of
    incidence exceeds 90 deg; pvlib clips those to zero.
    """
    import pvlib

    if albedo is None:
        albedo = weather.ground_albedo

    solpos = solar_position(weather)
    df = weather.data

    poa = pvlib.irradiance.get_total_irradiance(
        surface_tilt=90.0,
        surface_azimuth=surface_azimuth,
        solar_zenith=solpos["apparent_zenith"],
        solar_azimuth=solpos["azimuth"],
        dni=df["dni"].to_numpy(dtype=float),
        ghi=df["ghi"].to_numpy(dtype=float),
        dhi=df["dhi"].to_numpy(dtype=float),
        albedo=albedo,
        model=model,
    )
    poa = pd.DataFrame(poa, index=df.index)
    # Guard against tiny negative values from numerical noise.
    poa = poa.clip(lower=0.0)
    return poa
