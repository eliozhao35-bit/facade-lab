"""Regression tests for the Design workspace (v0.2, DesignState-based).

The Design mode now edits a single authoritative ``appstate.DesignState`` held
in ``st.session_state.design``. Panels are cycled by clicking an interactive
Plotly elevation (``on_select``); pattern generators, symmetry, undo/redo and
grid resize run through button/widget callbacks.

AppTest cannot simulate a Plotly selection event, so the click-to-cycle logic
is covered at the state-machine level in ``test_appstate.py`` and the app-level
click handler is covered here by injecting a synthetic event via session state
is not possible; instead these AppTest cases cover the parts AppTest can drive
(buttons, widgets, metrics, mode persistence). The historical
"generators do nothing" bug and its stale-state siblings remain covered.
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
    return [row[:] for row in at.session_state["design"].geometry().facade]


def _geom(at):
    return at.session_state["design"].geometry()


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


# --- meaningful initial design --------------------------------------------

def test_initial_design_is_not_a_blank_wall():
    at = _run()
    g = _geom(at)
    assert g.window_to_wall_ratio() > 0.0
    # Banded default: not every panel identical.
    assert g.unique_panel_families() >= 2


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
    expected_row = [0, 0, 1, 2, 2, 3]
    assert all(row == expected_row for row in _facade(at))


def test_random_changes_the_matrix_and_stays_in_range():
    at = _run()
    before = _facade(at)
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
    _click(at, "Symmetry")
    for row in _facade(at):
        assert row[:3][::-1] == row[3:]


def test_generated_pattern_survives_a_rerun():
    # The original bug: a rerun reverted the generated matrix. Toggle an
    # unrelated sidebar widget and confirm the pattern persists.
    at = _run()
    _click(at, "Checker")
    snapshot = _facade(at)
    at.sidebar.slider[0].set_value(1.0).run()  # overhang slider
    assert not at.exception, at.exception
    assert _facade(at) == snapshot


# --- undo / redo -----------------------------------------------------------

def test_undo_redo_buttons_round_trip():
    at = _run()
    initial = _facade(at)
    _click(at, "Checker")
    assert _facade(at) != initial
    _click(at, "↩ Undo")
    assert _facade(at) == initial
    _click(at, "↪ Redo")
    assert _facade(at) == [
        [0, 3, 0, 3, 0, 3], [3, 0, 3, 0, 3, 0],
        [0, 3, 0, 3, 0, 3], [3, 0, 3, 0, 3, 0],
    ]


def test_undo_disabled_at_start():
    at = _run()
    undo = [b for b in at.button if b.label == "↩ Undo"][0]
    assert undo.disabled


# --- derived metrics update consistently -----------------------------------

def test_wwr_metric_reflects_generated_pattern():
    at = _run()
    _click(at, "Checker")
    assert _metric(at, "WWR").startswith("37.5")


def test_metrics_update_after_reset():
    at = _run()
    _click(at, "Checker")
    _click(at, "Reset")
    assert _metric(at, "WWR").startswith("0.0")
    assert _metric(at, "Aperture area").startswith("0.0")


# --- grid resize does not leak stale state ---------------------------------

def test_resize_updates_dimensions():
    at = _run()
    rows_input = [n for n in at.number_input if n.label == "Rows"][0]
    rows_input.set_value(2).run()
    assert not at.exception, at.exception
    g = _geom(at)
    assert g.rows == 2
    assert len(_facade(at)) == 2


def test_resize_then_grow_has_no_stale_values():
    at = _run()
    _click(at, "Random")
    rows_input = [n for n in at.number_input if n.label == "Rows"][0]
    rows_input.set_value(1).run()
    rows_input = [n for n in at.number_input if n.label == "Rows"][0]
    rows_input.set_value(3).run()
    assert not at.exception, at.exception
    g = _geom(at)
    assert g.rows == 3
    f = _facade(at)
    # Re-added rows come back solid (0), not stale.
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
    at = _run()
    _click(at, "Checker")
    g = _geom(at)
    assert abs(g.window_to_wall_ratio() - 0.375) < 1e-9


# --- clickable elevation (simulated selection event) -----------------------
# AppTest cannot click a Plotly marker, but the browser delivers the selection
# by storing the event under the widget key. Injecting that value and rerunning
# exercises the real app click handler end to end.

def _inject_elevation_click(at, row, col):
    g = _geom(at)
    state = g.facade[row][col]
    at.session_state["elevation"] = {
        "selection": {
            "points": [{"customdata": [row, col, state]}],
            "point_indices": [0], "box": [], "lasso": [],
        }
    }
    at.run()
    assert not at.exception, at.exception


def test_elevation_click_cycles_panel():
    at = _run()
    before = _facade(at)[0][0]
    _inject_elevation_click(at, 0, 0)
    after = _facade(at)[0][0]
    assert after == (before + 1) % 4


def test_elevation_click_is_undoable():
    at = _run()
    before = _facade(at)
    _inject_elevation_click(at, 1, 2)
    assert _facade(at) != before
    _click(at, "↩ Undo")
    assert _facade(at) == before
