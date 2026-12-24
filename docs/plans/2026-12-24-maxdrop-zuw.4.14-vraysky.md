# World: a VRaySky with its sun Implementation Plan (maxdrop-zuw.4.14)

> **For agentic workers:** Use subagents when appropriate to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A VRaySky in the environment slot, Use Map on, is the World: Blender's Sky Texture turned to the sun the sky
follows, as bright on the ground as V-Ray 5.2 renders it.

**Architecture:** `maxdrop/convert/vraysky.py` (new, no bpy) reads the sky's block 0, picks its sun and makes a
`SkyDescription`: the model asked for, the direction toward the sun in the file's frame, turbidity, ground albedo, V-Ray's
measured floor by turbidity and height, the lines. It fills `Environment.sky`; `environment_source()` puts it on the
environment's `WorldSource` (slot `sky`), so the One World table stays as it is. `build/world.py` makes the node through
`compat.sky_texture`, `build/sky.py` the strength for the model that Blender has; both know the version's model, so the
World line of the report names it there.

**Tech Stack:** plain Python, unittest; Blender 4.2 to 5.2 for the checks.

**Decisions** (the reasons are in the bead's notes)

- The strength is radiance x pi x V-Ray's floor pixel / Blender's floor (W/m2). Between the measured heights and
  turbidities that quotient is interpolated, not V-Ray's light: leaving out each row in turn it is met within 5 %; Hosek's
  is 181.1 to 183.1 at every height and turbidity, the same sky. Below the lowest row that row's quotient counts.
- Automatic: the settings of the VRaySun of the highest object index that is on (all off: the highest); several: a line.
  None: no sky, a line, the background color stands in. Manual: the node's direction, the sky's own settings; no node
  picked: a sun straight above, a line.
- CIE Clear and Overcast: the floor is the indirect horizontal illumination / 1500 at every height.
- Lines: the model Blender lacks, blend angle, horizon offset, a ground albedo other than 0.2 without Hosek, a colored one
  with it, the sky's own filter color, a turbidity under a CIE sky. Only when the sky is in the World.
- In a gamma-off scene the camera sees the sky linear (`shown` False).
- A VRaySky in one of V-Ray's overrides or as a Skylight's own map stays "not imported yet". A Skylight in scene
  environment mode takes the sky.

---

## Chunk 1: the rule

### Task 1: The description (`maxdrop/convert/vraysky.py`)

**Files:** Create `maxdrop/convert/vraysky.py`, `tests/unit/test_environment_sky.py`; modify
`maxdrop/convert/environment.py` (Environment.sky, environment_source, _world's lines), `convert/skylight.py`,
`convert/lights/dome.py` (WorldSource.sky, label), `convert/lights/ids.py` (_SUN_PARAMS 13, 21, 22, 23),
`convert/scene/walk.py`.

- [ ] **Step 1:** Tests: daylight_vray (sun 15.008 degrees, x 0.6, PRG, every ray), lights_standard (camera, glossy,
  transmission; the Skylight keeps the diffuse rays), environment_sky with Use Map read as on (manual: Hosek, turbidity 5,
  x 0.03, the sun's direction, its lines); made-up suns (several, all off, none, no direction), models, black sky, dome over
  a sky, a damaged block.
- [ ] **Step 2:** Run them on the base: they fail (`E.MAP % "VRaySky"`).
- [ ] **Step 3:** Implement; `python -I -m unittest tests/unit/test_environment_sky.py` passes.

### Task 2: The strength and the node

**Files:** Modify `maxdrop/build/sky.py` (`matching()`), `maxdrop/build/world.py` (`_source`), `maxdrop/compat.py`
(`sky_name()`), `maxdrop/pipeline.py` (the build's notes); tests `tests/unit/test_sky.py`, `tests/blender/checks_sky.py`,
`checks_world.py` (check_world_skylight: lights_standard's other rays see the sky), `suite.py`.

- [ ] **Step 1:** `matching()` tests: every row of the V-Ray tables is met; Hosek constant; below the lowest row.
- [ ] **Step 2:** Implement `matching()`; the sky branch of `_source`; the pipeline adds the notes to the report.
- [ ] **Step 3:** Blender checks: daylight_vray's node (model of the version, direction of the imported sun light, no disc,
  strength), every ray reaches it; lights_standard; Forward X; the report's line and notes.
- [ ] **Step 4:** Pins: WORLDS (`test_environment.py`), ISSUES (`test_convert_scene.py`), FIXTURE_ISSUES
  (`smoke_import.py`), `tests/test_first_open.py` if it counts sources.
- [ ] **Step 5:** docs/SUPPORT.md, docs/FORMAT.md ("The World MaxDrop makes"), CHANGELOG.md. Commit with the pins named.

### Task 3: Clean up the diff

- [ ] **Step 1:** Re-read `git diff 8468b85..HEAD` in full.
- [ ] **Step 2:** Remove narration comments, debug output, dead code, guards nobody asked for, unrelated edits.
- [ ] **Step 3:** Tick these boxes and commit.

## Verification

From the repository's root, `S` the session's scratch folder, isolated profiles.

1. Red check (D5): `git archive 8468b85` into `$S/red`, the new tests over it -> fails: daylight_vray's sky is a line, no
   World.
2. D1: `python -I -m unittest discover tests` -> OK; `python -I tools/lint.py` -> All checks passed!
3. L1: `build.ps1 -Blender <5.2>` -> exit 0.
4. Blender 5.2 before the review, 4.2.23, 4.5.16 and 5.2 side by side after it: `tests/smoke_register.py` -> SMOKE
   PASSED, `tests/smoke_import.py` -> IMPORT PASSED (equal COUNTS), `tests/blender/run.py` -> FIXTURES PASSED.
5. A scratch render (5.2, Cycles, linear float): daylight_vray imported, its sun hidden, a white diffuse plane, the mean of
   the center pixels against 0.6 x the sky's floor at 15 degrees, which lies between FORMAT.md's rows of 10 and 20
   (4.957 and 7.911: an interpolated reference); and the same with the sun turned to 20 degrees, a measured row.

**Success criteria:** all of it, no `FAIL` line.
