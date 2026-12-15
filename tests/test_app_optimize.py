"""Regression tests for the Optimize interaction: select candidate + apply.

Optimize needs weather, which AppTest cannot upload. These tests inject a real
``OptimizationResult`` (built from the synthetic test EPW via the optimizer)
into session state, switch to Optimize mode, and drive the candidate selection
and "Apply to Design" action through the running app script.
"""

import os

import pytest

at_mod = pytest.importorskip("streamlit.testing.v1")
AppTest = at_mod.AppTest

from facadelab import optimizer as opt  # noqa: E402
from facadelab.geometry import FacadeGeometry  # noqa: E402

APP_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app.py"
)


def _result(sample_weather):
    g = FacadeGeometry(rows=2, cols=3, orientation=180.0,
                       facade=[[2, 2, 2], [2, 2, 2]])
    return opt.sweep_shading(g, sample_weather, shgc=0.4,
                             max_shading_depth=1.0)


def _run_optimize_with_result(result):
    at = AppTest.from_file(APP_PATH, default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    # Inject a precomputed sweep result and switch to Optimize.
    at.session_state["opt_result"] = result
    at.sidebar.radio[0].set_value("Optimize").run()
    assert not at.exception, at.exception
    return at


def test_optimize_shows_candidate_selector(sample_weather):
    at = _run_optimize_with_result(_result(sample_weather))
    # A selectbox for candidate index exists.
    assert any(getattr(s, "key", "") == "opt_select_box" for s in at.selectbox)


def test_select_candidate_updates_selection(sample_weather):
    result = _result(sample_weather)
    at = _run_optimize_with_result(result)
    # Choose a candidate with non-zero shading (a deep one).
    target = max(range(len(result.candidates)),
                 key=lambda i: result.candidates[i].shading_material_m2)
    at.selectbox(key="opt_select_box").set_value(target).run()
    assert not at.exception, at.exception
    assert at.session_state["opt_selected"] == target


def test_apply_candidate_updates_design_state(sample_weather):
    result = _result(sample_weather)
    at = _run_optimize_with_result(result)
    target = max(range(len(result.candidates)),
                 key=lambda i: result.candidates[i].shading_material_m2)
    cand = result.candidates[target]
    at.selectbox(key="opt_select_box").set_value(target).run()

    before = at.session_state["design"].geometry()
    [b for b in at.button if b.label == "Apply to Design"][0].click().run()
    assert not at.exception, at.exception

    after = at.session_state["design"].geometry()
    # Shading depths now match the applied candidate...
    assert abs(after.shading.overhang_depth - cand.overhang_depth) < 1e-9
    assert abs(after.shading.fin_depth - cand.fin_depth) < 1e-9
    # ...the aperture layout and WWR are unchanged (equivalent-WWR apply)...
    assert [r[:] for r in after.facade] == [r[:] for r in before.facade]
    assert abs(after.window_to_wall_ratio()
               - before.window_to_wall_ratio()) < 1e-9


def test_applied_candidate_flows_into_analysis(sample_weather):
    result = _result(sample_weather)
    at = _run_optimize_with_result(result)
    target = max(range(len(result.candidates)),
                 key=lambda i: result.candidates[i].shading_material_m2)
    cand = result.candidates[target]
    at.selectbox(key="opt_select_box").set_value(target).run()
    [b for b in at.button if b.label == "Apply to Design"][0].click().run()

    # Switch to Analyze; the authoritative geometry carries the applied shading.
    at.sidebar.radio[0].set_value("Analyze").run()
    assert not at.exception, at.exception
    g = at.session_state["design"].geometry()
    assert abs(g.shading.overhang_depth - cand.overhang_depth) < 1e-9
    assert abs(g.shading.fin_depth - cand.fin_depth) < 1e-9


def test_apply_candidate_is_undoable(sample_weather):
    result = _result(sample_weather)
    at = _run_optimize_with_result(result)
    target = max(range(len(result.candidates)),
                 key=lambda i: result.candidates[i].shading_material_m2)
    at.selectbox(key="opt_select_box").set_value(target).run()
    before_overhang = at.session_state["design"].geometry().shading.overhang_depth
    [b for b in at.button if b.label == "Apply to Design"][0].click().run()
    # Undo via the state machine (design mode owns the undo button).
    at.session_state["design"].undo()
    assert abs(at.session_state["design"].geometry().shading.overhang_depth
               - before_overhang) < 1e-9
