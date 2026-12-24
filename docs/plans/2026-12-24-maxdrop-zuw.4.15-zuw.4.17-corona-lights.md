# CoronaLight and CoronaSun Implementation Plan (maxdrop-zuw.4.15, maxdrop-zuw.4.17)

> **For agentic workers:** Use subagents when appropriate to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A CoronaLight becomes a Blender point or area light and a CoronaSun a sun, as bright as Corona 12 renders them
at Light Strength 1 (docs/FORMAT.md, "Corona lights, measured").

**Architecture:** Two families more in `maxdrop/convert/lights/`: `corona.py` (new) holds the CoronaLight's rule and the
CoronaSun's irradiance. `LightDescription` and `_nonnegative` move from `families.py` to `description.py`, so that both
modules can use them without a circle. `describe()` dispatches; `build/lights.py` gets one switch more
(`Object.visible_transmission`). Reading goes through `_read_blocks` as every light with named parameters.

**Tech Stack:** plain Python, unittest; Blender 4.2 to 5.2 for the checks. No 3ds Max: both beads are code lane.

**Decisions** (the reasons are in the beads' notes)

- Watts per side, for intensity I and emitting area A: default pi I A, lm I / 683, cd pi I / 683, lx I A / 683. Measured, so
  no "not measured" line. A disk's A is that of its polygon of `segments` corners.
- Both sides: Corona doubles the flux in every unit, so the front keeps its power (a VRayLight in lm and W halves it).
- The node's scale by the VRayLight's rule (default and lx follow X times Y; a sphere takes X); not measured on Corona:
  docs/SUPPORT.md says so.
- Kelvin: `texmaps.corona_kelvin`, linear whatever the scene's gamma, as the other lights' temperature is.
- An IES line only when IES is on and a file is set: 3ds Max stores "on" on nearly every CoronaLight.
- The cylinder: `not_built`'s way, an empty with its line; as every unbuilt light it is no "placeholder" in the count.
- Not visible in refractions: `Object.visible_transmission`, in Blender 4.2, 4.5 and 5.2.
- CoronaSun, direct and Kelvin: 39.577 pi W/m2 per unit at every height. Realistic: the measured rows, between them the
  logarithm of E linear in the air mass (a row left out is met within 3 %), without a sky or under one of turbidity 2.5;
  another turbidity dims by exp(-k mass (T - 2.5)), k from the rows at 45 degrees. A line below 5 degrees and for a turbidity
  outside 1.7 to 5; 0 W and a line at and below the horizon.
- Light Strength multiplies them as every light: Corona's brightness is met at 1, as the environment color's.
- `is_sun` stays the VRaySun's alone: a VRaySky follows only those.

---

## Chunk 1: both rules

### Task 1: CoronaLight (maxdrop-zuw.4.15)

**Files:** Create `maxdrop/convert/lights/corona.py`, `maxdrop/convert/lights/description.py`,
`tests/unit/test_lights_corona.py`; modify `maxdrop/reader/classids.py`, `maxdrop/convert/lights/families.py`, `ids.py`,
`reading.py`, `__init__.py`, `maxdrop/build/lights.py`.

- [x] **Step 1:** Tests: every value read equals the oracle's; each light of the fixture (kind, shape, size, watts, color,
  switches, lines); both sides, units, segments, scale, sphere scale, lists, unknown shape / unit / mode, negative and huge
  values on made-up values.
- [x] **Step 2:** `python -I -m unittest tests/unit/test_lights_corona.py` -> fails (no `CORONA`).
- [x] **Step 3:** Move LightDescription and `_nonnegative`; add the class id, the parameters, the texts, the rule.
- [x] **Step 4:** The tests pass.
- [x] **Step 5:** Pins: PLACEHOLDERS, ISSUES, LIGHT_CLASSES, UNBUILT_LIGHTS (`test_convert_scene.py`); FIXTURE_ISSUES,
  FIXTURE_PLACEHOLDERS (`smoke_import.py`); STOCK_LIGHTS, STOCK_COLORS, STOCK_FLAGS, STOCK_SHADOWS (`tables.py`) and the
  transmission flag in `checks_lights.py`; `test_classdir.py` if it lists classes.
- [x] **Step 6:** docs/SUPPORT.md, docs/FORMAT.md, CHANGELOG.md. Plain tests, lint, Blender 5.2. Commit.

### Task 2: CoronaSun (maxdrop-zuw.4.17)

**Files:** Modify `maxdrop/convert/lights/corona.py`, `families.py`, `ids.py`, `reading.py`, `__init__.py`,
`maxdrop/convert/scene/nodes.py` and `walk.py` (the height in the key, the sky's turbidity),
`maxdrop/reader/classids.py`; test `tests/unit/test_lights_corona_sun.py`.

- [x] **Step 1:** Tests: the rows of FORMAT.md's table; the turbidity rows at 45 degrees; both fixtures' suns; modes,
  switches, horizon, no direction, low sun; instances of one height share, of two heights do not; a VRaySky does not follow
  a CoronaSun.
- [x] **Step 2:** They fail (no `CORONA_SUN`).
- [x] **Step 3:** Implement; they pass.
- [x] **Step 4:** Pins as in Task 1 for FixtureCrnSun and FixtureCrnDaySun.
- [x] **Step 5:** Docs. Plain tests, lint, Blender 5.2. Commit.

### Task 3: Clean up the diff

- [x] **Step 1:** Re-read `git diff f51a35d..HEAD` in full.
- [x] **Step 2:** Remove narration comments, debug output, dead code, guards nobody asked for, unrelated edits.
- [x] **Step 3:** Tick these boxes and commit.

## Verification

From the repository's root, `S` the session's scratch folder, isolated profiles.

1. Red check (D5): `git archive f51a35d` into `$S/red`, the new tests over it -> both new files fail; the base imports
   corona_lights with 17 CoronaLight placeholders and no light.
2. D1: `python -I -m unittest discover tests` -> OK; `python -I tools/lint.py` -> All checks passed!
3. L1: `build.ps1 -Blender <5.2>` -> exit 0.
4. Blender 5.2 before the review, 4.2.23, 4.5.16 and 5.2 side by side after it: `tests/smoke_register.py` -> SMOKE
   PASSED, `tests/smoke_import.py` -> IMPORT PASSED (equal COUNTS), `tests/blender/run.py` -> FIXTURES PASSED.
5. Scratch renders (5.2, Cycles, linear float, Light Strength 1, a black World, a white diffuse plane): the measured lights
   themselves (rectangle, disk, sphere in the four units, both sides, a sun per height) through `describe()` and
   `make_light()` against FORMAT.md's rows; the fixture's rectangle, imported, 1 m over the floor against pi I A.

**Success criteria:** all of it, no `FAIL` line.
