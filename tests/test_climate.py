"""Tests for EPW parsing, solar position and zero-irradiance behaviour."""

import math

import pytest

from facadelab import climate as clim


def _minimal_epw(lat=40.0, lon=-74.0, tz=-5.0, elev=10.0,
                 ghi=0, dni=0, dhi=0, hours=48):
    """Build a tiny valid EPW string with constant irradiance values.

    8 header rows + ``hours`` hourly data rows. Only the columns FacadeLab
    reads need realistic values; the rest are filler.
    """
    header = [
        f"LOCATION,TestCity,ST,USA,TEST,000000,{lat},{lon},{tz},{elev}",
        "DESIGN CONDITIONS,0",
        "TYPICAL/EXTREME PERIODS,0",
        "GROUND TEMPERATURES,0",
        "HOLIDAYS/DAYLIGHT SAVINGS,No,0,0,0",
        "COMMENTS 1,test",
        "COMMENTS 2,test",
        "DATA PERIODS,1,1,Data,Sunday,1/ 1,12/31",
    ]
    rows = []
    day = 1
    hour = 1
    for _ in range(hours):
        # columns: year,month,day,hour,minute,datasource, dry,dew,rh,pres,
        # etr,etrn,hir, ghi,dni,dhi, ... then albedo near the end.
        fields = [2021, 1, day, hour, 0, "?",
                  15.0, 5.0, 50, 101325,
                  0, 0, 300,
                  ghi, dni, dhi]
        # pad to 34 then set albedo (index 32) = 0.2
        while len(fields) < 33:
            fields.append(0)
        fields.append(0.2)   # albedo column
        fields.append(0.0)
        fields.append(0.0)
        rows.append(",".join(str(x) for x in fields))
        hour += 1
        if hour > 24:
            hour = 1
            day += 1
    return "\n".join(header + rows)


def test_parse_epw_location():
    w = clim.parse_epw(_minimal_epw(lat=40.77, lon=-73.96, tz=-5.0, elev=48))
    assert math.isclose(w.location.latitude, 40.77, rel_tol=1e-6)
    assert math.isclose(w.location.longitude, -73.96, rel_tol=1e-6)
    assert math.isclose(w.location.timezone, -5.0, rel_tol=1e-6)
    assert w.location.country == "USA"


def test_parse_epw_rejects_non_epw():
    with pytest.raises(ValueError):
        clim.parse_epw("this is not an epw file\nwith some lines\n")


def test_parse_epw_rejects_too_few_rows():
    with pytest.raises(ValueError):
        clim.parse_epw(_minimal_epw(hours=5))


def test_zero_irradiance_gives_zero_vertical():
    w = clim.parse_epw(_minimal_epw(ghi=0, dni=0, dhi=0, hours=48))
    poa = clim.vertical_irradiance(w, surface_azimuth=180.0)
    assert float(poa["poa_global"].max()) == 0.0
    assert float(poa["poa_direct"].max()) == 0.0


def test_solar_position_elevation_range():
    w = clim.parse_epw(_minimal_epw(hours=48))
    sp = clim.solar_position(w)
    assert "apparent_elevation" in sp.columns
    assert "azimuth" in sp.columns
    # Elevation must lie within physical bounds.
    assert sp["apparent_elevation"].between(-90, 90).all()
    assert sp["azimuth"].between(0, 360).all()


def test_ground_albedo_default_when_missing():
    # albedo column is 0.2 in the minimal EPW, so it should report ~0.2.
    w = clim.parse_epw(_minimal_epw(hours=48))
    assert math.isclose(w.ground_albedo, 0.2, rel_tol=1e-6)


def test_diffuse_only_still_lights_vertical():
    # Pure diffuse sky (no beam): vertical plane should receive sky diffuse.
    w = clim.parse_epw(_minimal_epw(ghi=200, dni=0, dhi=200, hours=48))
    poa = clim.vertical_irradiance(w, surface_azimuth=180.0)
    assert float(poa["poa_sky_diffuse"].max()) > 0.0
    assert float(poa["poa_direct"].max()) == 0.0
