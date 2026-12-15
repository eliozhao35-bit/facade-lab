"""Regenerate the bundled example design configurations.

Run from the repository root:
    python examples/_generate.py

Each file is a valid FacadeGeometry JSON export (no weather data) that can be
imported in Design mode or reconstructed with FacadeGeometry.from_dict.
"""

import json
import os

from facadelab.geometry import (
    FacadeGeometry,
    ShadingDevice,
    apply_checker,
    apply_gradient,
    make_facade,
)

HERE = os.path.dirname(os.path.abspath(__file__))


def _write(name: str, geom: FacadeGeometry) -> None:
    path = os.path.join(HERE, name)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(geom.to_dict(), fh, indent=2)
    d = geom.to_dict()["derived"]
    print(f"{name}: WWR={d['window_to_wall_ratio']*100:.1f}%  "
          f"shading_material={d['shading_material_area_m2']:.2f} m2")


def main() -> None:
    # 1) South office, WWR 50%, moderate overhang.
    _write(
        "south_office_wwr50.json",
        FacadeGeometry(rows=4, cols=6, panel_width=1.5, panel_height=1.5,
                       orientation=180.0, facade=make_facade(4, 6, 2),
                       shading=ShadingDevice(0.6, 0.0)),
    )

    # 2) West facade, gradient apertures, deep fins (west glare control).
    f2 = make_facade(5, 5)
    apply_gradient(f2)
    _write(
        "west_gradient_fins.json",
        FacadeGeometry(rows=5, cols=5, panel_width=1.2, panel_height=1.8,
                       orientation=270.0, facade=f2,
                       shading=ShadingDevice(0.2, 0.8)),
    )

    # 3) North daylight facade, high WWR, no shading.
    _write(
        "north_daylight_highwwr.json",
        FacadeGeometry(rows=3, cols=8, panel_width=1.5, panel_height=1.2,
                       orientation=0.0, facade=make_facade(3, 8, 3),
                       shading=ShadingDevice(0.0, 0.0)),
    )

    # 4) Checkerboard south tower panel.
    f4 = make_facade(6, 6)
    apply_checker(f4, low=1, high=3)
    _write(
        "south_checkerboard.json",
        FacadeGeometry(rows=6, cols=6, panel_width=1.35, panel_height=1.35,
                       orientation=180.0, facade=f4,
                       shading=ShadingDevice(0.4, 0.3)),
    )


if __name__ == "__main__":
    main()
