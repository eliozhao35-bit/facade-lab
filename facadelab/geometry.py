"""Facade geometry: panel grid, apertures, WWR, shading devices and 3D model.

This module is UI-independent (no Streamlit import) so it can be unit tested
and reused.

Conventions
-----------
- All physical dimensions are in metres (m); all areas in square metres (m^2).
- A facade is an ``rows x cols`` grid of rectangular panels. Each panel has
  the same physical width and height. Each panel carries an integer aperture
  "state" 0..3 that selects a glazed-opening fraction of the panel face.
- Aperture state -> opening area fraction of the panel face:
      0 -> 0.00 (solid)
      1 -> 0.25
      2 -> 0.50
      3 -> 0.75
  These fractions preserve the original project's four-level panel logic,
  but WWR here is computed from real geometric areas, not an average index.
- Orientation is the compass azimuth (deg) of the facade's outward normal:
  0=N, 90=E, 180=S, 270=W.

The aperture-fraction table mirrors the legacy app's 0/25/50/75 "openness"
levels so existing design intent is retained.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from typing import Any

# Aperture state -> fraction of the panel face that is glazed opening.
APERTURE_FRACTIONS: dict[int, float] = {0: 0.00, 1: 0.25, 2: 0.50, 3: 0.75}
MAX_STATE = 3


def make_facade(rows: int, cols: int, fill: int = 0) -> list[list[int]]:
    """Return a ``rows x cols`` grid of aperture states initialised to ``fill``."""
    if rows < 1 or cols < 1:
        raise ValueError("rows and cols must be >= 1")
    return [[int(fill) for _ in range(cols)] for _ in range(rows)]


def cycle_cell(facade: list[list[int]], row: int, col: int) -> int:
    """Advance one cell to the next aperture state, wrapping 3 -> 0.

    Returns the new state. Mirrors legacy ``cycleCell``.
    """
    new_state = facade[row][col] + 1
    if new_state > MAX_STATE:
        new_state = 0
    facade[row][col] = new_state
    return new_state


def set_cell(facade: list[list[int]], row: int, col: int, state: int) -> None:
    """Set a single cell's aperture state (clamped to 0..3)."""
    facade[row][col] = max(0, min(MAX_STATE, int(state)))


# ---------------------------------------------------------------------------
# Pattern generators (retained from the original design logic)
# ---------------------------------------------------------------------------

def apply_checker(facade: list[list[int]], low: int = 0, high: int = 3) -> None:
    """Checkerboard of two aperture states."""
    rows, cols = len(facade), len(facade[0])
    for r in range(rows):
        for c in range(cols):
            facade[r][c] = low if (r + c) % 2 == 0 else high


def apply_gradient(facade: list[list[int]]) -> None:
    """Left-to-right gradient of aperture states across columns."""
    rows, cols = len(facade), len(facade[0])
    for r in range(rows):
        for c in range(cols):
            facade[r][c] = min(MAX_STATE, (c * 4) // cols)


def apply_random(facade: list[list[int]], rng: random.Random | None = None) -> None:
    """Random aperture state per panel."""
    rng = rng or random
    rows, cols = len(facade), len(facade[0])
    for r in range(rows):
        for c in range(cols):
            facade[r][c] = rng.randint(0, MAX_STATE)


def apply_symmetry(facade: list[list[int]]) -> None:
    """Mirror the left half onto the right (vertical axis symmetry)."""
    rows, cols = len(facade), len(facade[0])
    for r in range(rows):
        for c in range(cols // 2):
            facade[r][cols - 1 - c] = facade[r][c]


def reset_facade(facade: list[list[int]]) -> None:
    """Set every panel to solid (state 0)."""
    rows, cols = len(facade), len(facade[0])
    for r in range(rows):
        for c in range(cols):
            facade[r][c] = 0


# ---------------------------------------------------------------------------
# Shading devices
# ---------------------------------------------------------------------------

@dataclass
class ShadingDevice:
    """Horizontal overhangs and vertical fins applied uniformly per aperture.

    Attributes
    ----------
    overhang_depth : float
        Horizontal projection depth of a top overhang, in metres (>= 0).
    fin_depth : float
        Horizontal projection depth of vertical side fins, in metres (>= 0).
        Fins are assumed on both left and right edges of each aperture.
    """

    overhang_depth: float = 0.0
    fin_depth: float = 0.0

    def __post_init__(self) -> None:
        if self.overhang_depth < 0 or self.fin_depth < 0:
            raise ValueError("shading depths must be >= 0")


# ---------------------------------------------------------------------------
# Facade geometry container
# ---------------------------------------------------------------------------

@dataclass
class FacadeGeometry:
    """Full parametric description of a facade.

    Parameters
    ----------
    rows, cols : int
        Panel grid dimensions.
    panel_width, panel_height : float
        Physical size of a single panel face, in metres.
    orientation : float
        Compass azimuth (deg) of the facade outward normal (0=N,90=E,180=S,270=W).
    facade : list[list[int]]
        Aperture-state grid. If omitted, a solid grid is created.
    shading : ShadingDevice
        Overhang / fin configuration applied to every aperture.
    """

    rows: int = 4
    cols: int = 6
    panel_width: float = 1.5
    panel_height: float = 1.5
    orientation: float = 180.0  # south-facing by default
    facade: list[list[int]] = field(default_factory=list)
    shading: ShadingDevice = field(default_factory=ShadingDevice)

    def __post_init__(self) -> None:
        if self.rows < 1 or self.cols < 1:
            raise ValueError("rows and cols must be >= 1")
        if self.panel_width <= 0 or self.panel_height <= 0:
            raise ValueError("panel dimensions must be > 0")
        if not self.facade:
            self.facade = make_facade(self.rows, self.cols)
        else:
            if len(self.facade) != self.rows or any(
                len(r) != self.cols for r in self.facade
            ):
                raise ValueError("facade grid does not match rows/cols")
        self.orientation = float(self.orientation) % 360.0

    # -- areas -------------------------------------------------------------
    @property
    def panel_area(self) -> float:
        """Face area of a single panel (m^2)."""
        return self.panel_width * self.panel_height

    @property
    def gross_wall_area(self) -> float:
        """Total facade face area including solid and glazed parts (m^2)."""
        return self.panel_area * self.rows * self.cols

    def aperture_area(self, row: int, col: int) -> float:
        """Glazed opening area of one panel (m^2), from its aperture state.

        A square opening centred on the panel is assumed; the opening's
        linear scale is sqrt(fraction) of the panel so its area equals
        ``fraction * panel_area``.
        """
        frac = APERTURE_FRACTIONS[self.facade[row][col]]
        return frac * self.panel_area

    def aperture_dimensions(self, row: int, col: int) -> tuple[float, float]:
        """Return (opening_width, opening_height) in metres for one panel.

        The opening is a centred rectangle geometrically similar to the panel,
        scaled by sqrt(fraction) so its area is ``fraction * panel_area``.
        """
        frac = APERTURE_FRACTIONS[self.facade[row][col]]
        scale = math.sqrt(frac)
        return self.panel_width * scale, self.panel_height * scale

    @property
    def total_aperture_area(self) -> float:
        """Sum of all glazed opening areas (m^2)."""
        return sum(
            self.aperture_area(r, c)
            for r in range(self.rows)
            for c in range(self.cols)
        )

    def window_to_wall_ratio(self) -> float:
        """Actual WWR = total glazed opening area / gross wall area (0..1).

        Computed from real geometric areas, not an averaged openness index.
        """
        gross = self.gross_wall_area
        if gross <= 0:
            return 0.0
        return self.total_aperture_area / gross

    # -- shading material --------------------------------------------------
    def shading_material_area(self) -> float:
        """Total projected shading-surface area across all apertures (m^2).

        Each aperture with a non-zero state and non-zero device contributes:
          - one overhang of area ``opening_width * overhang_depth``
          - two side fins, each of area ``opening_height * fin_depth``
        Apertures that are solid (state 0, zero opening) contribute nothing.
        This is a material-consumption proxy used by the optimizer.
        """
        total = 0.0
        for r in range(self.rows):
            for c in range(self.cols):
                ow, oh = self.aperture_dimensions(r, c)
                if ow <= 0 or oh <= 0:
                    continue
                total += ow * self.shading.overhang_depth
                total += 2.0 * oh * self.fin_depth_safe()
        return total

    def fin_depth_safe(self) -> float:
        return self.shading.fin_depth

    def unique_panel_families(self) -> int:
        """Number of distinct aperture states actually used in the grid."""
        used = {self.facade[r][c] for r in range(self.rows) for c in range(self.cols)}
        return len(used)

    # -- 3D geometry -------------------------------------------------------
    def panel_grid_coordinates(self) -> dict[str, Any]:
        """Return elevation-plane rectangles for every panel and its opening.

        Coordinates are in metres in the facade's own 2D elevation plane with
        origin at the bottom-left panel corner: x to the right, y upward.
        Returned dict has ``panels`` and ``openings`` lists of rectangles, each
        ``{row, col, x, y, w, h, state}``. Used by the visualization module;
        kept here so geometry stays the single source of truth.
        """
        panels = []
        openings = []
        for r in range(self.rows):
            for c in range(self.cols):
                # row 0 is the TOP row; invert for upward y.
                x = c * self.panel_width
                y = (self.rows - 1 - r) * self.panel_height
                state = self.facade[r][c]
                panels.append(
                    {"row": r, "col": c, "x": x, "y": y,
                     "w": self.panel_width, "h": self.panel_height, "state": state}
                )
                ow, oh = self.aperture_dimensions(r, c)
                if ow > 0 and oh > 0:
                    ox = x + (self.panel_width - ow) / 2.0
                    oy = y + (self.panel_height - oh) / 2.0
                    openings.append(
                        {"row": r, "col": c, "x": ox, "y": oy,
                         "w": ow, "h": oh, "state": state}
                    )
        return {"panels": panels, "openings": openings,
                "width": self.cols * self.panel_width,
                "height": self.rows * self.panel_height}

    def to_dict(self) -> dict[str, Any]:
        """Serialise the full configuration to a JSON-friendly dict."""
        return {
            "version": "2.0.0",
            "rows": self.rows,
            "cols": self.cols,
            "panel_width": self.panel_width,
            "panel_height": self.panel_height,
            "orientation": self.orientation,
            "facade": [list(row) for row in self.facade],
            "shading": {
                "overhang_depth": self.shading.overhang_depth,
                "fin_depth": self.shading.fin_depth,
            },
            "derived": {
                "gross_wall_area_m2": self.gross_wall_area,
                "total_aperture_area_m2": self.total_aperture_area,
                "window_to_wall_ratio": self.window_to_wall_ratio(),
                "shading_material_area_m2": self.shading_material_area(),
                "unique_panel_families": self.unique_panel_families(),
            },
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> FacadeGeometry:
        """Reconstruct a FacadeGeometry from :meth:`to_dict` output."""
        sh = data.get("shading", {})
        return cls(
            rows=int(data["rows"]),
            cols=int(data["cols"]),
            panel_width=float(data["panel_width"]),
            panel_height=float(data["panel_height"]),
            orientation=float(data["orientation"]),
            facade=[list(map(int, r)) for r in data["facade"]],
            shading=ShadingDevice(
                overhang_depth=float(sh.get("overhang_depth", 0.0)),
                fin_depth=float(sh.get("fin_depth", 0.0)),
            ),
        )
