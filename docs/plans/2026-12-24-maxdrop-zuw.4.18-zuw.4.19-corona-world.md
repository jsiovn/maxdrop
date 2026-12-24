# World: Corona's own environment and a CoronaSky Implementation Plan (maxdrop-zuw.4.18, maxdrop-zuw.4.19)

> **For agentic workers:** Use subagents when appropriate to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** With Corona current, the World is the environment Corona 12 renders: its own color or map or 3ds Max's, by
`bg.source`, with Corona's three visibility overrides, and a CoronaSky in use as Blender's Sky Texture.

**Architecture:** `environment.read()` reads block 0 of the Corona renderer and puts the environment in use into
`Environment` (its color, map and switch in place of 3ds Max's when `bg.source` is 1), so the sun's turbidity
(`lights.corona_sky`), a sky and the World all see one environment. The overrides go through the `Override` of V-Ray's
with a fourth place, `direct`. `convert/coronasky.py` (new, no bpy) fills `Environment.sky` with the `SkyDescription` of
`convert/vraysky.py`, its floors Corona's; the build is unchanged but for the sky's name.

**Tech Stack:** plain Python, unittest; Blender 4.2 to 5.2 for the checks.

**Decisions** (the reasons are in the beads' notes)

- The overrides count at `bg.source` 0 too: docs/FORMAT.md, "Corona lights, measured", rendered them over 3ds Max's
  background. The bead's "nothing of Corona's own is used" is the planner's reading; the epic lets a measurement win.
- 3 is 3ds Max's environment (it renders as 0). 2 (LightMix) and any other value: a line, no World, 3ds Max's color and
  map not used either, nor an override that is on (not measured there: a line each).
- Corona's overrides stand alone: direct feeds the camera, reflections glossy rays, refractions transmission rays (V-Ray's
  reflection override feeds both). None feeds diffuse rays.
- A CoronaSun that is off gives the sky of a sun straight above, a line (measured, automatic and by hand). A scene without
  any CoronaSun was not rendered: no sky, a line, the color stands in. A manual selection with no node picked is automatic
  (Corona's documentation).
- Strength: pi x Corona's floor pixel over Blender's floor. At turbidity 2.5 that is 16.67 to 16.72 for Preetham and
  108.0 to 109.1 for Hosek & Wilkie at every measured height with a ground albedo of 0.2, the default ground color: the
  same skies, so Blender's own turbidity and albedo are used. PRG Clear Sky: Corona's four heights, times the ratio
  measured at 45 degrees for the turbidity, clamped at 1.81 and 4.89 as documented. Rawa-fake: one floor (sun at 90).
- Defaults of a new CoronaSky (the class dump of maxdrop-zuw.1, Corona 12): model 3, multiplier 1, turbidity 2.5, ground
  (0.2, 0.2, 0.2), affect ground on, horizon blur 0, altitude 0, volume effect and clouds off. Anything else is a line.
- `convert/scene/walk.py` is in neither Files list, but the scene's CoronaSuns are collected there, as the VRaySuns are.
- No 3ds Max in this cycle (the beads' code lane); what stays open goes into one max-lane bead.

---

## Chunk 1: maxdrop-zuw.4.18, Corona's own environment

**Files:** modify `maxdrop/reader/classids.py`, `maxdrop/convert/texmaps/maps.py` (its constant is the class id now),
`maxdrop/convert/environment.py`, `maxdrop/build/world.py`; create `tests/unit/test_environment_corona.py`,
`tests/blender/checks_corona_world.py`; tests and docs named below.

- [ ] **Step 1:** Tests in `test_environment_corona.py`: the oracle's values of both fixtures; each source value (0 to 3,
  7) and each override through a patched renderer block (scoped to the renderer's ids, block 0 of a light is another);
  the map and its switch, a map that is not converted; the rays (each override alone, over black, at source 0, beside a
  dome); the unit 1 W/m2/sr and `shown`; `without()`; damaged and foreign blocks.
- [ ] **Step 2:** Run them on the base: they fail (corona_lights has no World).
- [ ] **Step 3:** `CORONA_RENDERER` into classids with the name "Corona"; `_setting()` out of `_override()` with ids that
  may be missing (no switch, no multiplier); `_corona()`; `Overrides.direct`; `Environment.own`; `CoronaSource`'s label;
  `_world()`: camera = direct or environment, transmission = refraction, else the environment under Corona.
- [ ] **Step 4:** `build/world.py`: a source only the camera sees leaves no unused Background.
- [ ] **Step 5:** Blender check: corona_lights' World by ray, the report's lines; undo is the shared path.
- [ ] **Step 6:** Pins: WORLDS and the oracle test of `test_environment.py`, ISSUES of `test_convert_scene.py`,
  FIXTURE_ISSUES of `smoke_import.py` if the count moves. FORMAT.md, SUPPORT.md, CHANGELOG.md. Commit.

## Chunk 2: maxdrop-zuw.4.19, a CoronaSky

**Files:** create `maxdrop/convert/coronasky.py`, `tests/unit/test_environment_coronasky.py`; modify
`maxdrop/convert/vraysky.py` (SkyDescription's name, the direction toward a node), `maxdrop/convert/scene/walk.py`,
`maxdrop/pipeline.py` (the sky's name before the build's notes), `tests/blender/checks_corona_world.py`.

- [ ] **Step 1:** Tests: corona_environment (Hosek, turbidity 3.5, x 0.7, 20.0 degrees, every ray, its lines), the
  oracle's values, corona_lights without a sky; a sky in `bg.texmap`; which sun (first on, several, all off, manual on,
  off, none, another object); each model, turbidity, ground color, each setting that is a line; black; damaged; another
  renderer. `build.sky.matching` meets every row of Corona's table.
- [ ] **Step 2:** Run them on the base: they fail (the CoronaSky is a line).
- [ ] **Step 3:** Implement; the tests pass.
- [ ] **Step 4:** Blender check: corona_environment's Sky Texture, its sun the imported CoronaSun's direction, the
  strength, the report; PRG through a patched value gives the version's physical model.
- [ ] **Step 5:** Pins, FORMAT.md, SUPPORT.md, CHANGELOG.md. Commit.

### Task: Clean up the diff

- [ ] **Step 1:** Re-read `git diff 3215e83..HEAD` in full.
- [ ] **Step 2:** Remove narration comments, debug output, dead code, guards nobody asked for, unrelated edits.
- [ ] **Step 3:** Tick these boxes and commit.

## Verification

From the repository's root, `S` the session's scratch folder, isolated profiles; independent parts side by side.

1. Red check (D5): `git archive 3215e83` into `$S/red`, the new tests over it -> fail: corona_lights has no World,
   corona_environment no Sky Texture.
2. D1: `python -I -m unittest discover tests` (in shards) -> OK; `python -I tools/lint.py` -> All checks passed!
3. L1: `build.ps1 -Blender <5.2>` -> exit 0.
4. Blender 5.2 before the review, 4.2.23, 4.5.16 and 5.2 side by side after it: `tests/smoke_register.py` -> SMOKE
   PASSED, `tests/smoke_import.py` -> IMPORT PASSED (equal COUNTS), `tests/blender/run.py` -> FIXTURES PASSED.
5. Scratch renders (5.2, Cycles, linear float, Light Strength 1, the lights hidden, a white diffuse plane, a mirror, an
   IOR 1 refraction): corona_lights against `bg.color` and the overrides (1 per unit in FORMAT.md); corona_environment's
   floor with its turbidity and ground color patched to 2.5 and 0.2 against 0.7 x Corona's Hosek row at 20 degrees
   (6.110), and as the file is; PRG at 45 degrees against 7.473.

**Success criteria:** all of it, no `FAIL` line.
