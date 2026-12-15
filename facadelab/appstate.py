"""Authoritative design state with undo/redo and interaction helpers.

UI-independent (no Streamlit import) so the state machine can be unit tested.
The Streamlit layer holds a single :class:`DesignState` in ``st.session_state``
and calls these methods; every mode reads from the same object, keeping one
authoritative design across Design, Analyze and Optimize.

A "design" here is the serialisable dict produced by
:meth:`FacadeGeometry.to_dict`. The state stores the current design plus undo
and redo stacks of previous designs.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass, field

from .geometry import (
    MAX_STATE,
    FacadeGeometry,
    ShadingDevice,
    apply_checker,
    apply_gradient,
    apply_random,
    apply_symmetry,
    make_facade,
    reset_facade,
)

# A meaningful, non-trivial starting façade (not a blank solid wall): a south
# office bay with a horizontal banding rhythm and a modest overhang.
DEFAULT_ROWS = 4
DEFAULT_COLS = 6


def default_facade(rows: int = DEFAULT_ROWS, cols: int = DEFAULT_COLS):
    """Return a meaningful initial aperture matrix (horizontal banding).

    Alternating bands of larger and smaller openings read as a plausible
    architectural starting point rather than an empty wall.
    """
    facade = make_facade(rows, cols)
    for r in range(rows):
        # Even rows: generous glazing (state 3); odd rows: spandrel-like (1).
        band = 3 if r % 2 == 0 else 1
        for c in range(cols):
            facade[r][c] = band
    return facade


def default_geometry() -> FacadeGeometry:
    """The initial authoritative design used on first load."""
    return FacadeGeometry(
        rows=DEFAULT_ROWS, cols=DEFAULT_COLS,
        panel_width=1.5, panel_height=1.5, orientation=180.0,
        facade=default_facade(),
        shading=ShadingDevice(overhang_depth=0.3, fin_depth=0.0),
    )


@dataclass
class DesignState:
    """Single source of truth for the façade design, with undo/redo.

    ``current`` is a design dict (FacadeGeometry.to_dict output). ``_undo`` and
    ``_redo`` hold snapshots. All mutating methods push the prior state onto the
    undo stack and clear the redo stack, except :meth:`undo`/:meth:`redo`.
    """

    current: dict
    _undo: list = field(default_factory=list)
    _redo: list = field(default_factory=list)
    max_history: int = 50

    # -- construction ------------------------------------------------------
    @classmethod
    def new(cls) -> DesignState:
        return cls(current=default_geometry().to_dict())

    # -- geometry access ---------------------------------------------------
    def geometry(self) -> FacadeGeometry:
        """Rebuild a FacadeGeometry from the current design dict."""
        return FacadeGeometry.from_dict(self.current)

    def refresh_derived(self) -> None:
        """Recompute the serialised dict (and its derived block) from geometry."""
        self.current = self.geometry().to_dict()

    # -- history -----------------------------------------------------------
    def _snapshot(self) -> None:
        self._undo.append(copy.deepcopy(self.current))
        if len(self._undo) > self.max_history:
            self._undo.pop(0)
        self._redo.clear()

    @property
    def can_undo(self) -> bool:
        return len(self._undo) > 0

    @property
    def can_redo(self) -> bool:
        return len(self._redo) > 0

    def undo(self) -> bool:
        if not self._undo:
            return False
        self._redo.append(copy.deepcopy(self.current))
        self.current = self._undo.pop()
        return True

    def redo(self) -> bool:
        if not self._redo:
            return False
        self._undo.append(copy.deepcopy(self.current))
        self.current = self._redo.pop()
        return True

    # -- mutations ---------------------------------------------------------
    def _mutate_facade(self, fn) -> None:
        """Apply ``fn(facade_list)`` under a history snapshot and resync."""
        self._snapshot()
        g = self.geometry()
        fn(g.facade)
        self.current = g.to_dict()

    def cycle_panel(self, row: int, col: int) -> int:
        """Advance one panel's aperture state (wrapping 3->0). Returns new state."""
        g = self.geometry()
        if not (0 <= row < g.rows and 0 <= col < g.cols):
            raise IndexError(f"panel ({row},{col}) out of range")
        self._snapshot()
        new_state = g.facade[row][col] + 1
        if new_state > MAX_STATE:
            new_state = 0
        g.facade[row][col] = new_state
        self.current = g.to_dict()
        return new_state

    def set_panel(self, row: int, col: int, state: int) -> None:
        self._snapshot()
        g = self.geometry()
        g.facade[row][col] = max(0, min(MAX_STATE, int(state)))
        self.current = g.to_dict()

    def apply_checker(self) -> None:
        self._mutate_facade(lambda f: apply_checker(f))

    def apply_gradient(self) -> None:
        self._mutate_facade(lambda f: apply_gradient(f))

    def apply_random(self, rng=None) -> None:
        self._mutate_facade(lambda f: apply_random(f, rng))

    def apply_symmetry(self) -> None:
        self._mutate_facade(lambda f: apply_symmetry(f))

    def reset_panels(self) -> None:
        self._mutate_facade(lambda f: reset_facade(f))

    def resize(self, rows: int, cols: int) -> None:
        """Change grid dimensions, preserving overlapping panel states."""
        if rows < 1 or cols < 1:
            raise ValueError("rows and cols must be >= 1")
        g = self.geometry()
        if rows == g.rows and cols == g.cols:
            return
        self._snapshot()
        old = g.facade
        new = make_facade(rows, cols)
        for r in range(min(rows, len(old))):
            for c in range(min(cols, len(old[0]))):
                new[r][c] = old[r][c]
        g2 = FacadeGeometry(
            rows=rows, cols=cols,
            panel_width=g.panel_width, panel_height=g.panel_height,
            orientation=g.orientation, facade=new, shading=g.shading,
        )
        self.current = g2.to_dict()

    def set_dimensions(self, panel_width: float, panel_height: float) -> None:
        self._snapshot()
        g = self.geometry()
        g2 = FacadeGeometry(
            rows=g.rows, cols=g.cols,
            panel_width=panel_width, panel_height=panel_height,
            orientation=g.orientation,
            facade=[row[:] for row in g.facade], shading=g.shading,
        )
        self.current = g2.to_dict()

    def set_orientation(self, orientation: float) -> None:
        self._snapshot()
        g = self.geometry()
        g2 = FacadeGeometry(
            rows=g.rows, cols=g.cols,
            panel_width=g.panel_width, panel_height=g.panel_height,
            orientation=orientation,
            facade=[row[:] for row in g.facade], shading=g.shading,
        )
        self.current = g2.to_dict()

    def set_shading(self, overhang_depth: float, fin_depth: float) -> None:
        self._snapshot()
        g = self.geometry()
        g.shading = ShadingDevice(overhang_depth=overhang_depth,
                                  fin_depth=fin_depth)
        self.current = g.to_dict()

    def apply_shading_from_candidate(self, overhang_depth: float,
                                     fin_depth: float) -> None:
        """Apply an optimizer candidate's shading to the authoritative design.

        Candidates reuse the current aperture layout and only vary shading
        depths, so applying one changes only the overhang/fin depths. This is
        recorded in history so it can be undone.
        """
        self.set_shading(overhang_depth, fin_depth)

    def load_design(self, design: dict) -> None:
        """Replace the whole design (e.g. from an imported JSON), with history."""
        # Validate by round-tripping through FacadeGeometry.
        g = FacadeGeometry.from_dict(design)
        self._snapshot()
        self.current = g.to_dict()
