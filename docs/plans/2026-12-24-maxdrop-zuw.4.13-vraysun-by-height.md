# VRaySun by its height Implementation Plan (maxdrop-zuw.4.13)

> **For agentic workers:** Use subagents when appropriate to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A VRaySun gets the strength and color V-Ray 5.2 renders at its height above the horizon.

**Architecture:** `maxdrop/convert/lights/sun.py` (new, no bpy) holds the measured table (docs/FORMAT.md, "Daylight,
measured": the pixel of a white surface facing the sun, per channel, by height) and pure functions over it.
`_describe_sun` turns the values and the height into a LightDescription; `convert/scene/nodes.py` takes the height from
the node's world matrix and puts it into the light's key.

**Tech Stack:** plain Python, unittest; Blender 4.2 to 5.2 for the smoke tests.

**Decisions**

- The zenith is the measured 150.4 W/m² (sky model 4) or 140.6 (models 0 to 3), channel by channel, in place of the
  146.4 of the rules source: FORMAT.md's "For a rule". `SUN_IRRADIANCE`, `SUN_ZENITH` and `SUN_COLOR` go.
- Interpolated: the facing pixels per channel (what FORMAT.md checked), linearly; the row of the horizon is black.
- The light's color has its brightest channel at 1, as every other light's; the power carries the rest.
- The key of a sun is `(base, height)`, of another light `(base, area_scale)` as before: two instances of one sun
  turned differently are two Blender lights.
- Height None (an axis of length 0 or not finite): the zenith and a line.
- Color mode 1 (direct): filter x multiplier x 1500 / 683 at every height; below the horizon a line (not measured).
  Mode 2: the mean of the table's three channels times the filter.
- Turbidity, models 0 to 3: FORMAT.md's formula, for 2 to 20 (rendered) and heights from 5 degrees; outside, the
  nearest and a line. Ozone, models 0 to 3: measured at two heights only and green at one, so 0.35's sun and a line.
  Model 4 ignores both: no line.

---

### Task 1: the rule

**Files:**

- Create: `maxdrop/convert/lights/sun.py`, `tests/unit/test_lights_sun.py`
- Modify: `maxdrop/convert/lights/ids.py`, `families.py`, `__init__.py`, `maxdrop/convert/scene/nodes.py`, the
  docstring of `maxdrop/convert/scene/__init__.py`
- Modify (pins moved on purpose): `tests/unit/test_lights_families.py`, `tests/unit/test_convert_scene.py`,
  `tests/blender/tables.py`, `tests/blender/checks_lights.py`, `tests/smoke_import.py`

- [ ] **Step 1: failing tests** in `tests/unit/test_lights_sun.py`, the expected numbers by hand from FORMAT.md's rows:
  - height: a free sun (hand-made matrices: straight down 90, 45, level 0, from below -30; scaled, mirrored), length 0
    and inf -> None; 45 degrees up in place but pointing straight down is 90.
  - table: the rows, halfway between two rows, strictly falling from 80 degrees to the horizon in every channel until
    it is black, black at and below 0; the zenith's mean 150.4 and 140.6.
  - turbidity: the formula against FORMAT.md's rendered floor at 2, 3, 5, 10, 20 and 90, 45, 20, 10 degrees, within
    0.011 of the zenith's red.
  - the three color modes, multiplier, a set sun (a line), each "not measured" line, model 4 without lines.
  - the fixtures: StdSun and FixtureSkySun at 54.204 degrees, FixtureDaySun at 15.008, power x color per channel; no sun
    line left; two nodes of one sun at two heights are two lights, at one height one.
- [ ] **Step 2:** `python -I -m unittest discover tests/unit -p "test_lights_sun.py"` -> fails.
- [ ] **Step 3: code.**

```python
def sun_height(world):                                  # degrees, 6 decimals; None without a direction
def by_height(rows, height):                            # linear between the rows, the ends kept (a CoronaSun's rows too)
def sun_irradiance(height, model=4, turbidity=2.5):     # W/m^2 per channel on a surface facing the sun
def strength_and_color(rgb):                            # (the brightest channel, rgb over it); white when black
```

- [ ] **Step 4:** the plain tests and lint -> OK. Commit with the pins.

### Task 2: docs

- [ ] docs/SUPPORT.md (the VRaySun row), docs/FORMAT.md ("Standard and photometric lights", "Daylight, measured": what
  MaxDrop does), CHANGELOG.md ("Changed", the factor by height). Commit.

### Task 3: Clean up the diff

- [ ] **Step 1:** Re-read `git diff 07d0e25..HEAD` in full.
- [ ] **Step 2:** Remove narration comments, debug output, dead code, unasked abstractions, unrelated edits.
- [ ] **Step 3:** Tick these boxes and commit.

## Verification

From the repository's root, `S` the session's scratch folder, isolated profiles.

1. Red check (D5): `git archive 07d0e25` into `$S/red`, the new test file over it -> fails: the sun 15 degrees up has the
   watts of one at the zenith.
2. D1: `python -I -m unittest discover tests` -> OK; `python -I tools/lint.py` -> All checks passed!
3. L1: `build.ps1 -Blender <5.2>` -> exit 0.
4. Blender 5.2 before the review, 4.2.23, 4.5.16 and 5.2 side by side after it: `tests/smoke_register.py` -> SMOKE
   PASSED, `tests/smoke_import.py` -> IMPORT PASSED (equal COUNTS), `tests/blender/run.py` -> FIXTURES PASSED.
5. A scratch render (5.2, Cycles, black World, linear float): daylight_vray imported, a white diffuse plane under its sun,
   the center pixels against 0.6 x FORMAT.md's 15 degree row (13.02 8.762 5.529), per channel within 1 %.

**Success criteria:** all of it, no `FAIL` line.
