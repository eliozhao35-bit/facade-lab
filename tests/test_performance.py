"""Tests for shading geometry and radiation screening.

Covers: unshaded vs fully-shaded apertures, orientation vs incidence, zero
irradiance / night, and the missing-weather policy.
"""

import math

import pytest

from facadelab import geometry as geo
from facadelab import performance as perf

# --- geometric shading fraction -------------------------------------------

def test_no_device_means_no_shading():
    # Zero-depth overhang and fin shade nothing regardless of sun angle.
    frac = perf.beam_shading_fraction(1.0, 1.0, 0.0, 0.0, 45.0, 0.0)
    assert frac == 0.0


def test_deep_overhang_fully_shades_small_opening():
    # Overhang shadow = depth*tan(vertical_profile). With depth 2 m and a
    # 60-deg profile angle, drop = 2*tan60 ≈ 3.46 m > 1 m opening -> fully shaded.
    frac = perf.beam_shading_fraction(1.0, 1.0, 2.0, 0.0, 60.0, 0.0)
    assert math.isclose(frac, 1.0, rel_tol=1e-9)


def test_partial_overhang_shading():
    # depth 0.5, profile 45deg -> drop 0.5 m over a 1 m opening -> half shaded.
    frac = perf.beam_shading_fraction(1.0, 1.0, 0.5, 0.0, 45.0, 0.0)
    assert math.isclose(frac, 0.5, rel_tol=1e-9)


def test_sun_behind_facade_is_fully_shaded_from_beam():
    frac = perf.beam_shading_fraction(1.0, 1.0, 0.5, 0.5, 95.0, 0.0)
    assert frac == 1.0
    frac2 = perf.beam_shading_fraction(1.0, 1.0, 0.5, 0.5, 45.0, 120.0)
    assert frac2 == 1.0


def test_fin_shading_sideways():
    # Fin depth 1.0, horizontal profile 45deg -> 1.0 m shadow over 1 m wide
    # opening -> fully shaded from the side.
    frac = perf.beam_shading_fraction(1.0, 1.0, 0.0, 1.0, 10.0, 45.0)
    assert math.isclose(frac, 1.0, rel_tol=1e-9)


def test_overhang_fin_union_not_double_counted():
    # Each alone shades 0.5; union should be 0.75 (= 0.5+0.5-0.25), not 1.0.
    frac = perf.beam_shading_fraction(1.0, 1.0, 0.5, 0.5, 45.0, 45.0)
    assert math.isclose(frac, 0.75, rel_tol=1e-9)


# --- missing-weather policy ------------------------------------------------

def test_facade_radiation_requires_weather():
    g = geo.FacadeGeometry(rows=2, cols=2, facade=[[3, 3], [3, 3]])
    with pytest.raises(ValueError):
        perf.facade_radiation(g, None)


def test_invalid_shgc_rejected(sample_weather):
    g = geo.FacadeGeometry(rows=2, cols=2, facade=[[3, 3], [3, 3]])
    with pytest.raises(ValueError):
        perf.facade_radiation(g, sample_weather, shgc=1.5)


# --- integration with the sample EPW --------------------------------------

def test_annual_incident_positive_and_transmitted_scales_with_shgc(sample_weather):
    g = geo.FacadeGeometry(rows=2, cols=2, orientation=180.0,
                           facade=[[3, 3], [3, 3]])
    r_low = perf.facade_radiation(g, sample_weather, shgc=0.2)
    r_high = perf.facade_radiation(g, sample_weather, shgc=0.8)
    assert r_low.annual_incident_kwh_m2 > 0
    # Incident is independent of SHGC; transmitted scales linearly with it.
    assert math.isclose(r_low.annual_incident_kwh_m2,
                        r_high.annual_incident_kwh_m2, rel_tol=1e-9)
    assert math.isclose(r_high.annual_transmitted_kwh_m2,
                        4.0 * r_low.annual_transmitted_kwh_m2, rel_tol=1e-6)


def test_south_receives_more_than_north_in_nh(sample_weather):
    south = geo.FacadeGeometry(orientation=180.0, facade=[[3]], rows=1, cols=1)
    north = geo.FacadeGeometry(orientation=0.0, facade=[[3]], rows=1, cols=1)
    rs = perf.facade_radiation(south, sample_weather, shgc=0.4)
    rn = perf.facade_radiation(north, sample_weather, shgc=0.4)
    # New York (lat ~40.8 N): a south facade collects more annual beam+global
    # than a north facade.
    assert rs.annual_incident_kwh_m2 > rn.annual_incident_kwh_m2


def test_shading_reduces_incident(sample_weather):
    base = geo.FacadeGeometry(orientation=180.0, facade=[[3]], rows=1, cols=1)
    shaded = geo.FacadeGeometry(orientation=180.0, facade=[[3]], rows=1, cols=1,
                                shading=geo.ShadingDevice(1.0, 0.0))
    rb = perf.facade_radiation(base, sample_weather, shgc=0.4)
    rs = perf.facade_radiation(shaded, sample_weather, shgc=0.4)
    assert rs.annual_incident_kwh_m2 < rb.annual_incident_kwh_m2
    assert rs.mean_beam_shading_fraction > 0.0


def test_night_hours_have_zero_incident(sample_weather):
    g = geo.FacadeGeometry(orientation=180.0, facade=[[3]], rows=1, cols=1)
    r = perf.facade_radiation(g, sample_weather, shgc=0.4)
    # Pick clearly-night hours (local 00:30 and 01:30) and require zero POA.
    hourly = r.hourly
    night = hourly[hourly.index.hour.isin([0, 1, 2, 3])]
    assert float(night["poa_global"].max()) == 0.0
    assert float(night["incident_on_aperture"].max()) == 0.0


def test_monthly_sums_match_annual(sample_weather):
    g = geo.FacadeGeometry(orientation=180.0, facade=[[2]], rows=1, cols=1)
    r = perf.facade_radiation(g, sample_weather, shgc=0.4)
    assert math.isclose(float(r.monthly_incident_kwh_m2.sum()),
                        r.annual_incident_kwh_m2, rel_tol=1e-6)
