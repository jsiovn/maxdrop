# Environment Map, Override Map and Skylight Measurements Implementation Plan

> **For agentic workers:** Use subagents when appropriate to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** measure what the World rules of maxdrop-zuw.4.9, maxdrop-zuw.4.10 and maxdrop-zuw.4.11 left as a stated
fallback, and correct each rule that differs: the environment map's open cases (maxdrop-zuw.4.26), the direction of a
map in V-Ray's overrides (maxdrop-zuw.4.27), the Skylight's open cases (maxdrop-zuw.4.28).

**Architecture:** one MAXScript probe library with a V-Ray, a Scanline and a Corona session in a scratch folder outside
the repository; the numbers go into `docs/FORMAT.md`, one part per bead. A rule that differs changes in
`convert/lights/dome.py`, `convert/environment.py` or `convert/skylight.py` with a unit test in the same commit. What
differs per renderer or kind of source is carried by the `WorldSource`; `pipeline.py` and `build/world.py` stay as they
are unless a result does not fit `turn`, `hemisphere`, `cover`, `radiance` and `color`.

**Tech Stack:** MAXScript, 3ds Max 2020 with V-Ray 5.2 and Corona 12 (`3dsmaxbatch` sessions of this cycle only, one at
a time; the GUI 3ds Max is not used), Python, `unittest`, headless Blender.

Base commit of the three beads: `c6b1e8e`.

## Setup of every row, unless it says otherwise

As docs/FORMAT.md "Environment, measured" (V-Ray, Scanline) and "Corona lights, measured" (Corona): millimeters, the
gamma off, a 64 x 64 float bitmap (16 x 16 for a sky pixel), the mean of the 8 x 8 center pixels, `getPixels ...
linear:true`. Directions: +X, +Y, -X, -Y at +20 and -20 degrees, with a ramp image (red u, green v) for the numbers and
`fixture_dome.png` for the colors. Coordinates are set after the map is in its slot, and each row logs them read back.
In every session the same map in 3ds Max's environment slot is a reference row in the same rig.

Controls, first in each session: V-Ray, a white dome of multiplier 1 gives the floor 0.9998 and a 128 grey PNG in the
slot 0.502 (gamma off) and 0.2195 (on); Scanline, a white Skylight x 1 gives a white Standard floor 1; Corona, a white
background gives the floor 1.001 and a CoronaLightMtl of 1 reads 1. A control off by more than 1 %: maxdrop-zuw.4.26 and
maxdrop-zuw.4.27 keep "not measured" (what was tried in the notes) and are closed so; maxdrop-zuw.4.28 is blocked.

A diffuse surface (a tilted floor) sees half of the sphere, so its color is compared with the cosine integral of the
image under each candidate direction, computed in Python.

---

## Part A: maxdrop-zuw.4.26

### Task 1: The environment map, measured

- [x] **Step 1 (Corona):** the ramp and `fixture_dome.png` in the slot, `bg.source` 0, U offset 0 and 0.15: the eight
      directions; the floor under `fixture_dome.png` and under a one-color image. The session starts with the controls.
- [x] **Step 2 (V-Ray):** a VRayBitmap (transfer function None) in spherical mapping with its coordinates untouched, then
      U offset 0.15, U tiling 2 and W angle 30, one at a time: the eight directions, in the slot and on a dome light.
- [x] **Step 3 (V-Ray):** a dome light whose Bitmap (spherical environment) has U offset 0 and 0.15: the eight directions.
- [x] **Step 4 (V-Ray):** `fixture_dome.png` in the slot, gamma on and off, the image loaded after the switch: the floor
      and the eight directions.

### Task 2: The environment map, wired

**Files:** `maxdrop/convert/lights/dome.py` (`dome_texture`, its docstring), `maxdrop/convert/lights/ids.py`
(`DOME_PLACEMENT`, `ENV_PLACEMENT`), `maxdrop/convert/environment.py` (docstring, Corona's strength or turn if it
differs), `tests/unit/test_lights_dome.py`, `tests/unit/test_environment*.py`, `docs/FORMAT.md`, `docs/SUPPORT.md`,
`CHANGELOG.md`.

Decision table, today's rule first:

| Case | Today | If the render says otherwise |
|---|---|---|
| Corona, slot | V-Ray's directions, a white background's strength | the turn or the unit measured, on the source |
| VRayBitmap's coordinates moved | not used, no line | U offset: into `turn`; tiling, angle: a line |
| VRayBitmap's coordinates, V-Ray ignores them | not used, no line | the code stays; the docs say measured |
| a dome's Bitmap, U offset | a line, not turned | turned as the environment's, no line for it alone |
| gamma on, the floor | the World's 0.5, not rendered | the docs say what was rendered |

- [x] **Step 1:** For each rule that changes: the unit test with the measured u, red on the base, then the rule.
- [x] **Step 2:** FORMAT.md: the rows with this bead's id in "Environment, measured", the sentences of "The World MaxDrop
      makes" and "VRayLight" they change, the Open list; SUPPORT.md's dome and map rows; the CHANGELOG's entries.
- [x] **Step 3:** Commit (`Bead: maxdrop-zuw.4.26`).

## Part B: maxdrop-zuw.4.27

### Task 3: A map in V-Ray's overrides, measured

- [x] **Step 1:** The slot holds a one-color image of another color, so an override that does nothing shows. Reflection /
      refraction override: a mirror turned toward each of the eight directions and seen along its normal; a Bitmap at U
      offset 0 and 0.15, a VRayBitmap at horizontal rotation 0 and 30.
- [x] **Step 2:** Refraction override (the reflection / refraction one on with another color): the IOR 1 patch in front of a
      camera in the eight directions, the same four maps.
- [x] **Step 3:** GI override: a white plane turned toward +X, +Y, -X, -Y, seen from its front, `fixture_dome.png` at U
      offset 0 and 0.15; the same plane under the same map in the slot.

### Task 4: A map in V-Ray's overrides, wired

**Files:** as Task 2, and `tests/unit/test_environment_overrides.py`.

- [x] **Step 1:** As the slot: the code stays, and a test pins a Bitmap's turn in an `OverrideSource` (U offset 0.15)
      so that the rule cannot change unseen. Else: the turn measured, per override, with its test red on the base.
- [x] **Step 2:** FORMAT.md, SUPPORT.md's row on V-Ray's overrides, CHANGELOG; commit (`Bead: maxdrop-zuw.4.27`).

## Part C: maxdrop-zuw.4.28

### Task 5: The Skylight, measured

- [x] **Step 1 (Scanline):** cast shadows and rays per sample logged. A Skylight of multiplier 0.5 with a one-color map at
      100 % and at 70 %, and in "use scene environment" over a color and over a Bitmap; the same at multiplier 1.
- [x] **Step 2 (Scanline):** a white surface alone, seen from its front, under a white Skylight x 1: facing up, sideways,
      down; the same in "use scene environment"; the Skylight's node turned over (does its orientation matter).
- [x] **Step 3 (Scanline):** `fixture_dome.png` as its map, U offset 0 and 0.15: the surface toward +X, +Y, -X, -Y and up,
      more rays per sample.
- [x] **Step 4 (Corona):** a Skylight (0, 0.4, 0): the floor, the camera, a mirror and an IOR 1 patch, over black and over
      a red background; without it as the reference.

### Task 6: The Skylight, wired

**Files:** `maxdrop/convert/skylight.py`, `tests/unit/test_environment_skylight.py`, `tests/blender/checks_world.py`
and `maxdrop/convert/lights/dome.py` (where a map's `turn` is, on its `DomeTexture`), `docs/FORMAT.md`, `docs/SUPPORT.md`, `CHANGELOG.md`.

| Case | Today | If the render says otherwise |
|---|---|---|
| multiplier beside a map | multiplies both | `radiance` without it; at `cover` below 1 the color carries it |
| multiplier in scene environment mode | multiplies | `radiance` without it |
| a surface that faces down | lit | `hemisphere` True, `rotation` the identity (or the node's, if it matters) |
| the map's direction | the slot's | the turn measured |
| under Corona | not built, "not known" | dark: the reason says so; lit: a source for the rays that see it |

- [x] **Step 1:** For each rule that changes: the unit test, red on the base, then the rule; `checks_world.py` where the
      World's nodes change.
- [x] **Step 2:** The module's "Not measured" paragraph, FORMAT.md, SUPPORT.md's Skylight row, CHANGELOG.
- [x] **Step 3:** Commit (`Bead: maxdrop-zuw.4.28`).

### Task 7: A changed World rule in Cycles

- [x] **Step 1:** Each changed rule rendered once in Cycles 5.2 (a scratch script, not committed) against the measured
      number; the result in FORMAT.md or the bead's closeout note.

### Task 8: Clean up the diff

- [x] **Step 1:** Re-read `git diff c6b1e8e..HEAD` in full; every number against the result files.
- [x] **Step 2:** Remove narration comments, debug output, dead code and edits unrelated to these beads.
- [x] **Step 3:** Tick these boxes and commit, or write "clean" next to Step 2.

## What was measured

Every session's controls were within 1 %. A Corona session that had not switched the gamma on before switching it off
rendered Bitmaps decoded; its rows were rendered again with a 128 grey Bitmap as one more control, and only those count.

| Case | Result | Rule |
|---|---|---|
| Corona, slot | V-Ray's directions and offset, a white background's unit | stays |
| VRayBitmap's coordinates | V-Ray ignores them, in the slot and on a dome | stays |
| a dome's Bitmap, U offset | turned as the environment's | **changed**: turned, no line |
| gamma on, the floor | the World's | stays |
| a map in each override | the slot's directions, offset included | stays, pinned by a test |
| Skylight: multiplier beside a map, scene environment | multiplies both | stays |
| Skylight: a surface that faces down | lit, the node's place and turn do not matter | stays |
| Skylight: the map's direction | the slot's | stays |
| Skylight under Corona | renders nothing | not built as before, **its line changed** |

A missed or culled plane shows as the background's color, which each facing row sets to another one than the light's. No
World node changed, so `tests/blender/checks_world.py` stays as it is.

## Verification

Working directory: the repository root. `S` = the session's scratchpad; Blender paths from the machine notes.

1. Each result file starts with its controls within 1 % and ends with `done`, without an `ERROR` line; each number of the
   new rows is in one.
2. `python -I -m unittest discover tests` -> `OK`; `python -I tools/lint.py` -> `All checks passed!`.
3. Red check: the new and changed unit tests on a `git archive` copy of `c6b1e8e` fail on the changed rules only.
4. When a file under `maxdrop/` changed: `build.ps1 -Blender <5.2>` -> `Built ...`; per Blender version, headless with a
   profile of its own: `tests/smoke_register.py` -> `SMOKE PASSED`, `tests/smoke_import.py` -> `IMPORT PASSED`,
   `tests/blender/run.py` -> `FIXTURES PASSED`, exit 0, no `FAIL` line: on 5.2 before the code review, on 4.2.23, 4.5.16
   and 5.2 side by side once after its fixes, with equal `COUNTS` lines.
5. The GUI 3ds Max behind the bridge still answers, its scene empty.

**Success criteria:** every line above; each item of the three Scopes has its value in FORMAT.md or is listed as not
measured with what was tried.
