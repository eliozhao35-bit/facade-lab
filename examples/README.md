# Example design configurations

Reproducible FacadeLab **design** configurations (geometry only — no weather
data). Each is a JSON export from `FacadeGeometry.to_dict()` and can be:

- imported in the app's **Design** mode, or
- loaded in code with `FacadeGeometry.from_dict(json.load(open(path)))`.

The `derived` block in each file is informational (areas, WWR, shading
material); it is recomputed on load.

| File | Orientation | WWR | Shading | Purpose |
|---|---|---|---|---|
| `south_office_wwr50.json` | South (180°) | 50% | 0.6 m overhang | Typical south office bay with horizontal shading. |
| `west_gradient_fins.json` | West (270°) | 30% | 0.8 m fins | West-glare control with deep vertical fins and a graded aperture pattern. |
| `north_daylight_highwwr.json` | North (0°) | 75% | none | Daylight-oriented north façade, high glazing, no shading. |
| `south_checkerboard.json` | South (180°) | 50% | 0.4 m / 0.3 m | Checkerboard aperture pattern with combined overhang + fins. |

To (re)generate these files from the geometry model:

```bash
python examples/_generate.py
```

To check one quickly:

```bash
python -c "import json; from facadelab.geometry import FacadeGeometry; \
g=FacadeGeometry.from_dict(json.load(open('examples/south_office_wwr50.json'))); \
print('WWR = %.1f%%' % (g.window_to_wall_ratio()*100))"
```

> These examples contain **no weather files**. Supply your own EPW in Analyze
> and Optimize modes (see the main README for sources).
