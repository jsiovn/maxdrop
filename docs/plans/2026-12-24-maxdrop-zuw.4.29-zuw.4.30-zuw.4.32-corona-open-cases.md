# Corona's Open Cases and the Light Strength Tooltip Implementation Plan

> **For agentic workers:** Use subagents when appropriate to implement this plan. Steps use checkbox (`- [ ]`) syntax
for tracking.

**Goal:** measure in Corona 12 what the rules of a CoronaLight (maxdrop-zuw.4.29) and of Corona's environment and
CoronaSky (maxdrop-zuw.4.30) ship as an analogy or a report line, correct each rule that differs, and let the tooltip of
Light Strength name the World and Corona (maxdrop-zuw.4.32).

**Architecture:** one MAXScript probe library in a scratch folder outside the repository, every render before any code;
the numbers go into `docs/FORMAT.md`. A light rule that differs changes in `convert/lights/`, a sky or environment rule
in `convert/coronasky.py` or `convert/environment.py`, each with a unit test red on the base commit.

**Tech Stack:** MAXScript, 3ds Max 2020 with Corona 12 (`3dsmaxbatch` sessions of this cycle only, one at a time; the
GUI 3ds Max is not used), Python, `unittest`, headless Blender.

Base commit of the three beads: `5611304`.

## Setup of every row, unless it says otherwise

As docs/FORMAT.md "Corona lights, measured": millimeters, the gamma off, tone mapping off, black environment, a white
floor of 20 m, a light 1 m above it, a Freecamera 0.9 m up of FOV 60 degrees, a 64 x 64 float bitmap, the mean of the
8 x 8 center pixels. Controls first in every session: a white floor under a white background 1.00, a CoronaLightMtl of
1 reads 1. A session with a Bitmap switches the gamma on and off again and renders a 128 grey PNG: 0.502. A session
whose controls are off by more than 1 % does not count.

Scope decisions, recorded as `Decision:` notes:

- maxdrop-zuw.4.29 names `corona.py` and `families.py`; its report lines are in `convert/lights/ids.py`, "keep sharp
  pattern" would be read in `convert/lights/reading.py`, and a texture that lies turned is drawn in `build/lights.py`.
  These are changed when a measurement contradicts them: the same rule, no other behavior.
- maxdrop-zuw.4.30's Files are a hard limit. What a correction may need: the pick of the sun, the floors and their
  heights (`coronasky.py`), the unit and the turn of an override's map (`environment.py`). The realistic sun under an
  unused sky and below 5 degrees is in `convert/lights/` (maxdrop-zuw.4.29's Files): a change there goes into that
  bead's commit.
- Tests that pin a rule which changes change with it, also those the beads do not name
  (`tests/blender/checks_corona_world.py`). A correction of maxdrop-zuw.4.30 that needs another file of `maxdrop/` (a
  Bitmap's turn is worked out in `convert/lights/dome.py`) is not forced: the bead is blocked with the number.
- A case Corona cannot be made to show gets a row that says what was tried, and `docs/SUPPORT.md` keeps "not measured"
  for that case alone.

---

## Part A: measure (Corona, no code yet)

### Task 1: CoronaLight (maxdrop-zuw.4.29)

- [x] **Step 1, IES azimuth:** a type C file with 1000, 700, 400, 100 and 1000 cd at the horizontal angles 0, 90, 180,
      270 and 360, the same at every vertical angle: the floor (a camera 0.5 m up over 2.2 m) at 30 degrees toward +X,
      +Y, -X, -Y; the node turned 90 and 30 degrees about Z; the node tipped so that it shines along +X, on a wall. Four
      values tell a turn from a mirror.
- [x] **Step 2, IES and shape:** a 30 degree cone file on a rectangle, a disk and a cylinder in lm and in the default
      unit: the floor at 0, 15, 30 and 45 degrees and its flux; the shadow edge of a half plane 0.5 m up (softness)
      beside a sphere of the same size; the same with directionality 0.5, and with both sides (facing and turned away).
- [x] **Step 3, keep sharp pattern:** the cone file on a sphere of radius 10 and 200 mm, 127 on and off: the same
  points.
- [x] **Step 4, texture:** color mode 2 with the ramp (red u, green v): a narrow camera aimed at the four quarter points
      of a rectangle and a disk from below, at six sides of a sphere, at the side of a cylinder; the floor under a
      white, a 128 grey and the ramp image, in the default unit and in lm; a red swatch beside a white image.
- [x] **Step 5, directionality:** 0.3, 0.35, 0.4, 0.45, 0.6 and 0.65 on the rectangle of 1000 lm, the points and the
      flux of the table in FORMAT.md; 0.5 and 1 with both sides, facing and turned away.
- [x] **Step 6, scale:** (2, 1, 1), (1, 2, 1), (1, 1, 2) and (2, 2, 2) on a rectangle, a disk, a sphere and a lying
      cylinder in the default unit, lm and lx: the floor and the flux.

### Task 2: Corona's environment and sky (maxdrop-zuw.4.30)

- [x] **Step 1, which sun:** CoronaSuns of intensity 0 at heights 60, 45 and 20, so the floor names the one the sky
      follows (none at 90: a sun that is off reads as one straight above). Made in two orders and named against the
      order; the first one off; the sky made before and after the suns; the name in 111 read back per row. One case
      saved, and MaxDrop's own pick read from the file.
- [x] **Step 2, by hand:** no node picked with two suns there; a Point helper whose position and whose +Z give different
      heights, neither 90; a scene without any CoronaSun, automatic and by hand.
- [x] **Step 3, floors:** PRG at turbidity 1.81 and 4.89 at 90, 45, 20 and 5 degrees; Preetham and Hosek & Wilkie at 3.5
      and 5 at 45 and 20; the ground color white, black and (200, 100, 50) for each model at 45; Rawa-fake, its sun on,
      at 90, 45, 20 and 5; every model at 2, 0, -2 and -5 degrees; corona_environment's sky and sun as they are
      (tone mapping off, the CoronaLight off, the sun on with intensity 0, its objects hidden) over a white floor.
- [x] **Step 4, maps:** the ramp in `bg.texmap` (`bg.source` 1) and in each override: the eight directions at U offset 0
      and 0.15 (the camera for the environment and the direct override, a mirror, an IOR 1 patch), the floor under a 128
      grey image; the overrides with `bg.source` 2.
- [x] **Step 5, an unused sky:** a realistic sun at 45 degrees with a CoronaSky of turbidity 5 in the slot while
      `bg.source` is 1, in `bg.texmap` while it is 0, and in the slot with Use Map off (35.2 without a sky, 25.3 with).
- [x] **Step 6, the low sun:** a realistic CoronaSun at 2, 0 and -2 degrees, with and without a sky (the rule there is
      an estimate; the same session renders it).

## Part B: wire it

### Task 3: maxdrop-zuw.4.29

**Files:** `maxdrop/convert/lights/{corona,families,ids,reading}.py`, `maxdrop/build/lights.py` (a texture's
orientation), `tests/unit/test_lights_corona_more.py` or a sibling, `tests/unit/test_convert_scene.py` (it pins two
report lines), `tests/blender/checks_corona.py` when a node changes,
`docs/FORMAT.md`, `docs/SUPPORT.md`, `CHANGELOG.md`.

| Case | Today | If the render says otherwise |
|---|---|---|
| IES azimuth | a web's lookup, no rotation | the VRayIES's (a mirror) or a turned one, `_corona_profile` |
| IES on a rectangle, disk, cylinder | the unit's flux, a sphere of its size | the flux or radius measured |
| directionality, both sides with IES | left out, a line | the factor measured, the line changed |
| keep sharp pattern | not read | read; a line, or the radius it stands for |
| texture | over UV, a new light's X and Y; no swatch | mapped as measured; the swatch multiplied; the mean's power |
| directionality between rows | linear | more rows in `SPREADS`, the spread fitted in Cycles 5.2 |
| both sides and directionality | the factor, a line "not measured" | the factor measured |
| texture on a sphere or cylinder | keeps its swatch, a line | the line says what Corona does; a color if it is one |
| an unused sky | does not dim the realistic sun | it dims it |
| a realistic sun below 5 degrees; at 0 and below | extrapolated by the air mass; 0 W | rows measured |
| scale | X times Y, X squared, X times Z | the axes and units measured, `area_scale` |

- [x] **Step 1:** For each rule that changes: the unit test with the measured number, red on the base, then the rule.
- [x] **Step 2:** The report lines without "not measured" where it is measured; FORMAT.md, SUPPORT.md, the CHANGELOG's
      entry; `Bead: maxdrop-zuw.4.29`.

### Task 4: maxdrop-zuw.4.30

**Files:** `maxdrop/convert/coronasky.py`, `maxdrop/convert/environment.py`, `tests/unit/test_environment_coronasky.py`,
`tests/unit/test_environment_corona.py`, `docs/FORMAT.md`, `docs/SUPPORT.md`, `CHANGELOG.md`.

| Case | Today | If the render says otherwise |
|---|---|---|
| several suns | the first that is on | the one measured |
| by hand, none picked | as automatic | as measured |
| a node that is no CoronaSun | its +Z | its position, or no sun |
| no CoronaSun | no sky | the sky measured, at a height of its own |
| PRG's turbidity at other heights | the light of 45 degrees, scaled | the rows measured |
| Preetham, Hosek at 3.5 and 5 | Blender's own change | rows per turbidity |
| ground color | Hosek's albedo; a line for the others | the factor measured, on the multiplier |
| Rawa-fake | the strength of its one row, 90 degrees, at every height | rows by height |
| a sun below 5 degrees | the strength of the row of 5: the floor falls with Blender's sky | rows below 5 |
| the overrides with `bg.source` 2 | dropped, a line | used, as over the other sources |
| `bg.texmap`, overrides' maps | the slot's unit and turn | the unit or turn measured |

- [x] **Step 1:** For each rule that changes: the unit test, red on the base, then the rule.
- [x] **Step 2:** The module docstrings, FORMAT.md, SUPPORT.md, the CHANGELOG's entry; `Bead: maxdrop-zuw.4.30`.

### Task 5: maxdrop-zuw.4.32

**Files:** `maxdrop/ops.py`.

- [x] **Step 1:** The description of `light_strength`: "Factor on the power of every light and on the World. 1.43 gives
      V-Ray's brightness in Cycles, 1 gives Corona's". No default, range or id changes. No test reads the sentence; the
      check is a search for the old one and the register smoke. `Bead: maxdrop-zuw.4.32`.

### Task 6: A changed rule in Cycles

- [x] **Step 1:** Each changed rule rendered once in Cycles 5.2 (a scratch script, not committed) against the measured
      number; the result in FORMAT.md or the bead's closeout note.

### Task 7: Clean up the diff

- [x] **Step 1:** Re-read `git diff 5611304..HEAD` in full; every number against the result files.
- [x] **Step 2:** Remove narration comments, debug output, dead code and edits unrelated to these beads.
- [x] **Step 3:** Tick these boxes and commit, or write "clean" next to Step 2.

## Verification

Working directory: the repository root. `S` = the session's scratchpad; Blender paths from the machine notes.

1. Each result file starts with its controls within 1 % and ends with `done`, without an `ERROR` line; each number of
   the new rows is in one.
2. `python -I -m unittest discover tests` -> `OK`; `python -I tools/lint.py` -> `All checks passed!`.
3. Red check: the new and changed unit tests on a `git archive` copy of `5611304` fail on the changed rules only.
4. `build.ps1 -Blender <5.2>` -> `Built ...`; per Blender version, headless with a profile of its own:
   `tests/smoke_register.py` -> `SMOKE PASSED`, `tests/smoke_import.py` -> `IMPORT PASSED`, `tests/blender/run.py` ->
   `FIXTURES PASSED`, exit 0, no `FAIL` line: on 5.2 before the code review, on 4.2.23, 4.5.16 and 5.2 side by side once
   after its fixes, with equal `COUNTS` lines.
5. The GUI 3ds Max behind the bridge still answers, its scene empty.

**Success criteria:** every line above; each item of the two Scopes has its value in FORMAT.md or is listed there with
what was tried.
