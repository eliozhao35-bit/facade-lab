"""Tests for the authoritative design state machine (undo/redo, interactions).

These cover the UI-independent ``appstate.DesignState``: the click-to-cycle
panel logic, pattern generators, undo/redo history, grid resize, and applying
an optimizer candidate's shading to the design. AppTest cannot simulate the
Plotly selection event that drives click-to-cycle in the browser, so the
cycling behaviour is validated here at the state-machine level.
"""

import math

import pytest

from facadelab import appstate as astate
from facadelab.geometry import FacadeGeometry


def test_new_state_is_meaningful_default():
    s = astate.DesignState.new()
    g = s.geometry()
    assert isinstance(g, FacadeGeometry)
    assert g.window_to_wall_ratio() > 0.0          # not a blank wall
    assert g.unique_panel_families() >= 2           # banded, not uniform


def test_cycle_panel_wraps():
    s = astate.DesignState.new()
    r, c = 0, 0
    start = s.geometry().facade[r][c]
    seen = [start]
    for _ in range(4):
        seen.append(s.cycle_panel(r, c))
    # After 4 cycles we return to the start; values stay in 0..3.
    assert seen[-1] == start
    assert all(0 <= v <= 3 for v in seen)


def test_cycle_panel_out_of_range_raises():
    s = astate.DesignState.new()
    with pytest.raises(IndexError):
        s.cycle_panel(99, 0)


def test_undo_redo_single_step():
    s = astate.DesignState.new()
    before = [row[:] for row in s.geometry().facade]
    s.cycle_panel(1, 1)
    after = [row[:] for row in s.geometry().facade]
    assert after != before
    assert s.can_undo and not s.can_redo
    assert s.undo()
    assert [row[:] for row in s.geometry().facade] == before
    assert s.can_redo
    assert s.redo()
    assert [row[:] for row in s.geometry().facade] == after


def test_undo_redo_empty_is_safe():
    s = astate.DesignState.new()
    assert not s.can_undo
    assert s.undo() is False
    assert s.redo() is False


def test_new_edit_clears_redo():
    s = astate.DesignState.new()
    s.cycle_panel(0, 0)
    s.undo()
    assert s.can_redo
    s.cycle_panel(2, 2)          # new branch
    assert not s.can_redo


def test_generators_are_undoable():
    s = astate.DesignState.new()
    before = [row[:] for row in s.geometry().facade]
    s.apply_checker()
    assert [row[:] for row in s.geometry().facade] != before
    s.undo()
    assert [row[:] for row in s.geometry().facade] == before


def test_checker_and_gradient_values():
    s = astate.DesignState.new()
    s.apply_checker()
    assert s.geometry().facade == [
        [0, 3, 0, 3, 0, 3], [3, 0, 3, 0, 3, 0],
        [0, 3, 0, 3, 0, 3], [3, 0, 3, 0, 3, 0],
    ]
    s.apply_gradient()
    assert all(row == [0, 0, 1, 2, 2, 3] for row in s.geometry().facade)


def test_reset_all_solid():
    s = astate.DesignState.new()
    s.apply_random()
    s.reset_panels()
    assert all(v == 0 for row in s.geometry().facade for v in row)
    assert s.geometry().window_to_wall_ratio() == 0.0


def test_resize_preserves_overlap_and_is_undoable():
    s = astate.DesignState.new()
    s.apply_checker()
    original = [row[:] for row in s.geometry().facade]
    s.resize(2, 3)
    g = s.geometry()
    assert g.rows == 2 and g.cols == 3
    # Overlapping region preserved from the checker.
    for r in range(2):
        for c in range(3):
            assert g.facade[r][c] == original[r][c]
    s.undo()
    assert s.geometry().rows == 4 and s.geometry().cols == 6


def test_resize_grow_adds_solid_panels():
    s = astate.DesignState.new()
    s.resize(2, 6)
    s.resize(4, 6)
    g = s.geometry()
    assert g.rows == 4
    # Rows 2 and 3 were re-created solid.
    assert all(v == 0 for v in g.facade[2])
    assert all(v == 0 for v in g.facade[3])


def test_set_shading_and_orientation_roundtrip():
    s = astate.DesignState.new()
    s.set_shading(0.7, 0.3)
    s.set_orientation(90.0)
    g = s.geometry()
    assert math.isclose(g.shading.overhang_depth, 0.7)
    assert math.isclose(g.shading.fin_depth, 0.3)
    assert math.isclose(g.orientation, 90.0)


def test_apply_candidate_changes_only_shading():
    s = astate.DesignState.new()
    s.apply_checker()
    layout = [row[:] for row in s.geometry().facade]
    wwr = s.geometry().window_to_wall_ratio()
    s.apply_shading_from_candidate(0.9, 0.5)
    g = s.geometry()
    # Aperture layout and WWR unchanged; only shading depths differ.
    assert [row[:] for row in g.facade] == layout
    assert math.isclose(g.window_to_wall_ratio(), wwr)
    assert math.isclose(g.shading.overhang_depth, 0.9)
    assert math.isclose(g.shading.fin_depth, 0.5)
    # Undoable.
    s.undo()
    assert math.isclose(s.geometry().shading.overhang_depth, 0.3)


def test_load_design_replaces_and_is_undoable():
    s = astate.DesignState.new()
    other = FacadeGeometry(rows=2, cols=2, facade=[[1, 2], [3, 0]],
                           orientation=0.0)
    s.load_design(other.to_dict())
    assert s.geometry().rows == 2 and s.geometry().cols == 2
    s.undo()
    assert s.geometry().rows == 4
