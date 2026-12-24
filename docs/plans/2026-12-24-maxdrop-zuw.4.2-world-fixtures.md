# World Fixtures Implementation Plan

> **For agentic workers:** Use subagents when appropriate to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** five small committed scenes, each with one environment source, so that every World bead of M8 part 2 has a
fixture and pins of its own (maxdrop-zuw.4.2).

**Architecture:** one MAXScript per fixture in `tools/fixtures/`, in the form of `environment_owner.ms` (unit settings
found are restored, the scene is reset, saved to the neutral folder). Each saved file is sanitized, checked, dumped
(oracle layout 15) and committed with its table lines in one commit. No code under `maxdrop/` changes.

**Tech Stack:** MAXScript, 3ds Max 2020 with V-Ray 5.2 (`3dsmaxbatch`, sessions of this bead only), Python 3.11 syntax,
`unittest`, headless Blender.

## The scenes

System unit millimeters, gamma off. Every scene: a floor (Plane, 4000 x 4000, one segment, normal up) and a box (400 x
400 x 400, standing on it), both Editable Poly with mapping coordinates, sharing one neutral material of diffuse (180,
180, 180): Standard under the Scanline renderer, VRayMtl under V-Ray. Ambient, tint and level stay at their defaults.
Under V-Ray the image filter stays the default one and the script switches all four environment overrides off
(V-Ray's own defaults can be changed by a user). Node names carry a prefix per fixture: the test tables are keyed by name.

| Fixture | Prefix | Renderer | Background | Use Map | Map | Else |
|---|---|---|---|---|---|---|
| environment_color | FixtureEnvColor | Scanline | (90, 140, 60) | on | none | |
| environment_vray_color | FixtureEnvVRay | V-Ray | (70, 110, 160) | off | none | |
| environment_vray_map | FixtureEnvPic | V-Ray | (200, 120, 40) | on | Bitmap `fixture_dome.png`, environment kind, spherical, U offset 0.15 | |
| environment_dome | FixtureEnvDome | V-Ray | (200, 90, 40) | off | none | a VRayLight dome at (0, 0, 500), default units, color (120, 170, 255), multiplier 1.6, invisible |
| daylight_vray | FixtureDay | V-Ray | black (default) | on | a default VRaySky, manual sun node off | a VRaySun at (-3000, -2400, 1030) aimed at the origin (15.0 degrees high), turbidity 4.5, multiplier 0.6 |

`fixture_dome.png` is the committed image; it is kept out of the save folder and its subfolders, so the file stores the
bare name (found in Task 1: 3ds Max searches the subfolders when it saves, and stores the path of a copy it finds).

---

### Task 1: The scripts

**Files:** Create `tools/fixtures/environment_color.ms`, `environment_vray_color.ms`, `environment_vray_map.ms`,
`environment_dome.ms`, `daylight_vray.ms`.

- [x] **Step 1:** Write the five scripts from the table; the header lists every value the script sets.
- [x] **Step 2:** A scratch runner for `3dsmaxbatch` (outside the repository): notes the gamma mode (must be off), hides
      the ViewCube while saving, runs each script in try/catch, writes each result line to a result file.
- [x] **Step 3:** Run it; copy the files to scratch; `sanitize_fixture.py`, `check_fixture.py` -> `clean`; each under 1 MB.
- [x] **Step 4:** environment_color first: the reader gives `0x0120` = 1 and no reference 5.

### Task 2: Oracles and the read-back

**Files:** Create `tests/fixtures/<the five>.max` and `.oracle.json`.

- [x] **Step 1:** Copy the sanitized files into `tests/fixtures/`; in a new batch session `dumpFile` each twice: the same
      bytes.
- [x] **Step 2:** Run the scripts a second time, sanitize, dump from another folder: the same oracles.
- [x] **Step 3:** Two scratch comparisons, 0 mismatches each, the counts in the closeout note: (a) what each script set
      (renderer, colors, level, Use Map, the map's file name, mapping kind and offset, node and target positions, box
      and material values, light and sky values) against 3ds Max's answer for the loaded file and against
      `maxdrop/reader`; (b) every block parameter of the renderer, the environment map and the lights, reader against
      3ds Max (the probe's method, maxdrop-zuw.1).

### Task 3: The per-fixture tables

**Files:** Modify `tests/unit/test_convert_scene.py` (UV_LAYERS, ISSUES), `tests/unit/test_materials.py` (FLOORS),
`tests/unit/test_metadata.py` (RENDERERS, SUMMARY_MAPS), `tests/unit/test_assets.py` (DOME_ASSETS),
`tests/unit/test_scene_parity.py` (COUNTS), `tests/unit/test_scene.py` (the sun target's flags), `tests/smoke_import.py`
(FIXTURE_ISSUES), `tests/blender/tables.py` (UV_LAYERS, SHARP_EDGES, PLANE_NORMALS, STOCK_LIGHTS), and any other
per-fixture table a failing test names.

- [x] **Step 1:** Run the plain tests without the new lines: they fail for the new fixtures only (the red check).
- [x] **Step 2:** Append the lines. Each value is checked against the script, not only copied from the failure: the only
      issues expected are daylight_vray's (the sun's color, the sun's height, the VRaySky), no placeholder anywhere.
- [x] **Step 3:** Plain tests `OK`, lint clean, no Python file over 1000 lines.
- [x] **Step 4:** Blender 5.2: register, import, fixtures.

### Task 4: docs/FORMAT.md

**Files:** Modify `docs/FORMAT.md` "Environment".

- [x] **Step 1:** Name the committed cases: Use Map on over an empty slot (environment_color), a background alone with
      V-Ray current, the environment Bitmap's offset, a dome beside a background, a VRaySky in use with its sun. Correct
      what the new files make false or show.
- [x] **Step 2:** Commit scripts, files, oracles, tables and docs together: a fixture without its lines is a red commit.

### After the review

**Files:** Create `tests/unit/test_world_fixtures.py`; modify `docs/FORMAT.md`.

- [x] Pin the World environment_dome gives, that the other four give none yet, and the Bitmap's spherical environment
      mapping, which the oracle leaves out; name environment_owner as the source of V-Ray's default overrides.

### Task 5: Clean up the diff

- [x] **Step 1:** Re-read `git diff ea569b6..HEAD` in full.
- [x] **Step 2:** (clean) Remove narration comments, debug output, dead code and edits unrelated to this bead.
- [x] **Step 3:** Tick these boxes and commit, or write "clean" next to Step 2.

## Verification

Working directory: the repository root. `S` = the session's scratchpad; Blender paths as in the machine notes (5.2
installed, 4.2.23 and 4.5.16 portable). 3ds Max batch is needed for the files and dumps only; the GUI 3ds Max is not used.

1. `python -I tools/check_fixture.py "tests/fixtures/**/*"` -> `clean` per file, exit 0; the five files under 1 MB.
2. Two dumps of each file are byte-equal, and equal to the dump of a second run of its script.
3. Read-back (a) and (b): 0 mismatches, parameters compared per fixture recorded.
4. `python -I -m unittest discover tests` -> `OK`; `python -I tools/lint.py` -> `All checks passed!`.
5. `build.ps1` -> `Built ...`; per Blender version, headless with a profile of its own: `tests/smoke_register.py` ->
   `SMOKE PASSED`, `tests/smoke_import.py` -> `IMPORT PASSED`, `tests/blender/run.py` -> `FIXTURES PASSED`, exit 0, no
   `FAIL` line: on 5.2 before the code review, on 4.2.23, 4.5.16 and 5.2 side by side once after its fixes, with equal
   `COUNTS` lines.
6. `git diff --stat ea569b6..HEAD`: nothing under `maxdrop/`, no existing `.max` or oracle changed.

**Success criteria:** every line above.
