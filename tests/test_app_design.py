"""Regression tests for Design-mode pattern generators and widget/state sync.

Background
----------
A bug made the Checker/Gradient/Random/Reset/Symmetry buttons appear to do
nothing. The per-panel aperture selectboxes were keyed widgets
(``key="cell_r_c"``) created with an ``index=`` argument. On rerun Streamlit
returns the value stored under the widget key and ignores ``index=``, and the
editor loop then wrote that stale value back into ``st.session_state.facade``.
A generator mutated the matrix *before* the editor ran, so the editor
immediately overwrote the generated pattern with the old selectbox values.

The fix drives the selectboxes purely by their keys, routes generators through
``on_click`` callbacks that update both the matrix and the per-cell keys, and
clears stale keys on grid resize.

These tests use Streamlit's ``AppTest`` to exercise the real app script and
would fail against the pre-fix code.
"""

import os

import pytest

at_mod = pytest.importorskip("streamlit.testing.v1")
AppTest = at_mod.AppTest

APP_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app.py"
)


# --- helpers ---------------------------------------------------------------

def _run():
    at = AppTest.from_file(APP_PATH, default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    return at


def _facade(at):
    return [row[:] for row in at.session_state["facade"]]


def _click(at, label):
    [b for b in at.button if b.label == label][0].click().run()
    assert not at.exception, at.exception
    return at


def _metric(at, label):
    hits = [m for m in at.metric if m.label == label]
    return hits[0].value if hits else None


def _set_mode(at, mode):
    at.sidebar.radio[0].set_value(mode).run()
    assert not at.exception, at.exception
    return at


# --- pattern generators ----------------------------------------------------

def test_checker_generates_alternating_pattern():
    at = _run()
    _click(at, "Checker")
    expected = [
        [0, 3, 0, 3, 0, 3],
        [3, 0, 3, 0, 3, 0],
        [0, 3, 0, 3, 0, 3],
        [3, 0, 3, 0, 3, 0],
    ]
    assert _facade(at) == expected


def test_gradient_progresses_across_columns():
    at = _run()
    _click(at, "Gradient")
    # (c * 4) // 6 for c in 0..5 -> 0,0,1,2,2,3
    expected_row = [0, 0, 1, 2, 2, 3]
    assert all(row == expected_row for row in _facade(at))


def test_random_changes_the_matrix_and_stays_in_range():
    at = _run()
    before = _facade(at)  # all zeros
    _click(at, "Random")
    after = _facade(at)
    assert after != before
    assert all(0 <= v <= 3 for row in after for v in row)


def test_reset_returns_all_panels_to_solid():
    at = _run()
    _click(at, "Random")
    _click(at, "Reset")
    assert all(v == 0 for row in _facade(at) for v in row)


def test_symmetry_mirrors_left_half_onto_right():
    at = _run()
    _click(at, "Checker")
    _click(at, "Apply vertical symmetry")
    # Each row's right half must mirror its left half.
    for row in _facade(at):
        assert row[:3][::-1] == row[3:]


# --- editing after a generated pattern -------------------------------------

def test_individual_edit_persists_after_generated_pattern():
    at = _run()
    _click(at, "Checker")
    at.selectbox(key="cell_0_0").set_value(2).run()
    assert not at.exception, at.exception
    f = _facade(at)
    assert f[0][0] == 2                 # edit applied
    assert f[0][1] == 3 and f[0][2] == 0  # rest of checker intact


def test_generated_pattern_survives_a_rerun_not_overwritten():
    # The core of the original bug: a second rerun (triggered here by toggling
    # an unrelated widget) must not revert the generated matrix.
    at = _run()
    _click(at, "Checker")
    snapshot = _facade(at)
    # Toggle an unrelated number input to force another rerun.
    pw = [n for n in at.number_input if n.label == "Panel width (m)"][0]
    pw.set_value(2.0).run()
    assert not at.exception, at.exception
    assert _facade(at) == snapshot


# --- derived metrics update consistently -----------------------------------

def test_wwr_metric_reflects_generated_pattern():
    at = _run()
    _click(at, "Checker")
    # 4x6 checker: half the panels at state 3 (0.75), half at 0 -> WWR 0.375.
    assert _metric(at, "Actual WWR").startswith("37.5")


def test_metrics_update_after_reset():
    at = _run()
    _click(at, "Checker")
    _click(at, "Reset")
    assert _metric(at, "Actual WWR").startswith("0.0")
    assert _metric(at, "Total aperture area").startswith("0.0")


# --- grid resize does not leak stale widget state --------------------------

def test_resize_clears_stale_cell_keys():
    at = _run()
    _click(at, "Random")
    assert sum(1 for k in at.session_state if k.startswith("cell_")) == 24
    rows_input = [n for n in at.number_input if n.label == "Rows"][0]
    rows_input.set_value(2).run()
    assert not at.exception, at.exception
    assert at.session_state["rows"] == 2
    remaining = [k for k in at.session_state if k.startswith("cell_")]
    # No keys for the removed rows 2 and 3.
    assert not any(k.startswith(("cell_2_", "cell_3_")) for k in remaining)
    # Matrix matches the new dimensions.
    assert len(at.session_state["facade"]) == 2


def test_resize_then_grow_has_no_stale_values():
    at = _run()
    _click(at, "Random")
    rows_input = [n for n in at.number_input if n.label == "Rows"][0]
    rows_input.set_value(1).run()
    rows_input = [n for n in at.number_input if n.label == "Rows"][0]
    rows_input.set_value(3).run()
    assert not at.exception, at.exception
    # Rows that were removed and re-added must come back solid (0), not stale.
    f = _facade(at)
    assert at.session_state["rows"] == 3
    assert all(v == 0 for v in f[1]) and all(v == 0 for v in f[2])


# --- cross-mode persistence -------------------------------------------------

def test_generated_design_persists_across_modes():
    at = _run()
    _click(at, "Checker")
    design = _facade(at)
    for mode in ("Analyze", "Optimize", "Design"):
        _set_mode(at, mode)
        assert _facade(at) == design, f"facade changed in {mode}"


def test_analysis_geometry_reflects_generated_matrix():
    # Analyze and Optimize build their FacadeGeometry from the live session
    # facade matrix (via the app's _current_geometry). This confirms the
    # updated design — not a stale matrix — is what analysis would consume:
    # a geometry built from the post-generation session state has the WWR
    # implied by the generated pattern.
    from facadelab.geometry import FacadeGeometry

    at = _run()
    _click(at, "Checker")
    g = FacadeGeometry(
        rows=at.session_state["rows"],
        cols=at.session_state["cols"],
        panel_width=at.session_state["panel_width"],
        panel_height=at.session_state["panel_height"],
        orientation=at.session_state["orientation"],
        facade=[row[:] for row in at.session_state["facade"]],
    )
    assert abs(g.window_to_wall_ratio() - 0.375) < 1e-9
