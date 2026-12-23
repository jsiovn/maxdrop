# Corona Fixture, Ids and Reference Implementation Plan

> **For agentic workers:** Use subagents when appropriate to implement this plan. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** the facts the Corona beads of M8 part 2 need: a committed scene with a CoronaSky in use and a changed
tone-mapping chain, what `bg.source` and Photographic Exposure read (maxdrop-zuw.4.3), and Corona 12's lights, sun,
sky, environment and exposure as numbers (maxdrop-zuw.4.6).

**Architecture:** one MAXScript (`tools/fixtures/corona_environment.ms`) in the form of `daylight_vray.ms`, its
sanitized file, its oracle (layout 15) and its table lines in one commit; `docs/FORMAT.md` "Corona lights" for both
beads, in separate commits. Probe scenes and renders stay in the scratch folder. No code under `maxdrop/` changes: the
Corona rules (maxdrop-zuw.4.15 to maxdrop-zuw.4.20) are all open, there is nothing to wire a number into.

**Tech Stack:** MAXScript, 3ds Max 2020 with Corona 12 (`3dsmaxbatch`, sessions of this cycle only, one at a time; the
GUI 3ds Max is not used), Python 3.11 syntax, `unittest`, headless Blender.

Base commit of both beads: `da23335`.

## Known before Task 1 (probe sessions, 2026-12-24)

- The control render passed in batch: white diffuse plane under a white background 1.00138, CoronaLightMtl at 0.5, 1
  and 4 reads 0.5, 1 and 4.
- `bg_source`, told apart by five colors (background and floor agree): 0 is 3ds Max's environment (the color, the map
  with Use Map on), 1 Corona's `bg.color` or `bg.texmap`, 2 the sum of the LightMix list; 3, which the panel does not
  offer, renders as 0.
- A chain changed by script survives a save and a reload. Corona draws the operators' ids (10002) anew per session and
  the oracle holds them: the fixture script numbers them.
- PhotographicExposureOperatorPlugin has block 1014 with 10001, 10002 and 20001 only: no ISO, f-stop or shutter speed.

---

## Part A: maxdrop-zuw.4.3

### Task 1: The fixture

**Files:** Create `tools/fixtures/corona_environment.ms`, `tests/fixtures/corona_environment.max`,
`tests/fixtures/corona_environment.oracle.json`.

- [x] **Step 1:** The script; its header lists every value it sets. Source 0, a CoronaSky with Use Map on, one CoronaSun
      20.0 degrees high, one CoronaLight, a floor and a box; the chain Photographic Exposure, White Balance,
      Green-Magenta Tint, Contrast, Saturation, Filmic (off), Reinhard (on), ACES OT.
- [x] **Step 2:** Dry run into the probe folder: save, reload, oracle.
- [x] **Step 3:** Run the script itself in a new session, copy, `sanitize_fixture.py`, `check_fixture.py` -> `clean`,
      under 1 MB.
- [x] **Step 4:** In a new session `dumpFile` twice: the same bytes. Run the script a second time, sanitize, dump: the
      same oracle.
- [x] **Step 5:** Read-back through `maxdrop/reader`: (a) every value the script sets against 3ds Max's answer and the
      reader's; (b) every block parameter (the scratch `readback.py` of maxdrop-zuw.1). 0 mismatches on (a).

### Task 2: What is left to prove

- [x] **Step 1:** Four scratch saves with `bg_source` 0 to 3: the reader's parameter 1057 is the property's value.
- [x] **Step 2:** Photographic Exposure renders: a CoronaLightMtl plane of 1, only that operator on. Vary the renderer's
      ISO, f-stop and shutter speed one at a time under a Freecamera; then a Physical camera and a CoronaCam with
      exposure values of their own: which numbers move the pixel.

### Task 3: The per-fixture tables

**Files:** Modify `tests/unit/test_convert_scene.py` (UV_LAYERS, PLACEHOLDERS, the floors), `tests/unit/test_materials.py`
(FLOORS), `tests/unit/test_metadata.py` (RENDERERS, SUMMARY_MAPS), `tests/unit/test_scene_parity.py` (COUNTS),
`tests/unit/test_scene.py` (the sun target's flags), `tests/smoke_import.py` (FIXTURE_PLACEHOLDERS),
`tests/blender/tables.py` (UV_LAYERS, SHARP_EDGES, PLANE_NORMALS), and any other table a failing test names.
Test: `tests/test_oracle.py` (the changed chain: classes, order, the switched-off Filmic).

- [x] **Step 1:** Run the plain tests without the new lines: they fail for corona_environment only (the red check).
- [x] **Step 2:** Append the lines, each checked against the script. Expected today: the CoronaLight and the CoronaSun
      are placeholders, the CoronaSky gives no line.
- [x] **Step 3:** Plain tests `OK`, lint clean, no file over 1000 lines (`test_convert_scene.py` had 931).
- [x] **Step 4 (from the plan review):** `corona_environment` in `WITHOUT_WORLD` of `tests/unit/test_world_fixtures.py`,
      a pin the CoronaSky bead moves on purpose; Blender 5.2 (register, import, fixtures) before the commit.

### Task 4: docs/FORMAT.md for maxdrop-zuw.4.3

- [x] **Step 1:** "Corona lights": the values of `bg.source` with the proof, the three operators' ClassID, block and
      parameter ids, where Photographic Exposure takes its settings from, the changed chain, how an automatic CoronaSky
      names its sun (111); "Open": what these answer leaves the list.
- [x] **Step 2:** Commit scripts, files, oracle, tables and docs together (`Bead: maxdrop-zuw.4.3`).

## Part B: maxdrop-zuw.4.6

Setup of every row: Corona 12 in `3dsmaxbatch`, millimeters, the gamma off, tone mapping off (`colorMap_enabled`), a
pass and a time limit, no denoising; a white CoronaLegacyMtl floor (diffuse 255, no reflection) 20 m square; the light
1 m above it; a Freecamera 0.9 m above it looking down, FOV 60 degrees; a 64 x 64 float bitmap; the mean of the 8 x 8
center pixels, `getPixels ... linear:true`. Each session starts with the two control values. Every row is repeated in
the opposite order or with another seed where a value decides a rule.

### Task 5: The measurements

- [x] **Step 1:** Control: the two values, and the minimum and maximum over a whole 640 x 480 frame of a grey light
      material: no stamp or licence mark.
- [x] **Step 2:** CoronaLight: rectangle 200 x 200, sphere and disk of radius 100, units 0 to 3 at intensity 1000, and
      the same at twice the size.
- [x] **Step 3:** CoronaSun alone at 90, 45, 20 and 5 degrees; size multiplier 1 and 4; its three color modes.
- [x] **Step 4:** Tone mapping on, every operator off = tone mapping off; Simple Exposure 0, +1, -1; Photographic
      Exposure against `(12.5 / pi) * ISO * t / N^2`.
- [x] **Step 5:** CoronaSky alone (its sun lighting nothing) at the four heights, models 3, 0 and 2, intensity 1 and 2:
      the floor and the zenith.
- [x] **Step 6:** Corona's own environment: `bg.color` white and (51, 102, 153) on a diffuse, a mirror and a refracting
      patch and to the camera; each override alone, under source 1 and source 0.
- [x] **Step 7:** Directionality 0, 0.5, 1 under the light and 45 degrees off; both sides; the cylinder; Kelvin 3200
      and 6500; an IES file the session writes (isotropic, 1000 cd).

A row not reached is listed as not measured.

### Task 6: docs/FORMAT.md for maxdrop-zuw.4.6

- [x] **Step 1:** "Corona lights": replace "no Corona render runs here" (dated), a subsection "Corona lights, measured" with the
      setup, a table per topic and the fitted rule; the documentation paragraph loses what is measured now; "Open":
      what stays not measured.
- [x] **Step 2:** Commit (`Bead: maxdrop-zuw.4.6`).

### Task 7: The notes

- [x] **Step 1 (from the plan review):** maxdrop-zuw.4.3's notes get "Probe result": the values of `bg.source` with
      their pixels, the operators' ids, what stayed open. maxdrop-zuw.4.6's closeout note starts with the two control
      values and the verdict.

### Task 8: Clean up the diff

- [x] **Step 1:** Re-read `git diff da23335..HEAD` in full.
- [x] **Step 2:** Remove narration comments, debug output, dead code and edits unrelated to these beads.
- [x] **Step 3:** Tick these boxes and commit, or write "clean" next to Step 2.

## Verification

Working directory: the repository root. `S` = the session's scratchpad; Blender paths as in the machine notes.

1. `python -I tools/check_fixture.py "tests/fixtures/**/*"` -> `clean` per file, exit 0; the new file under 1 MB.
2. Two dumps of the file are byte-equal, and equal to the dump of a second run of its script.
3. The read-back: 0 mismatches on what the script set, the parameters compared recorded.
4. `python -I -m unittest discover tests` -> `OK`; `python -I tools/lint.py` -> `All checks passed!`.
5. `build.ps1` -> `Built ...`; per Blender version, headless with a profile of its own: `tests/smoke_register.py` ->
   `SMOKE PASSED`, `tests/smoke_import.py` -> `IMPORT PASSED`, `tests/blender/run.py` -> `FIXTURES PASSED`, exit 0, no
   `FAIL` line: on 5.2 before the code review, on 4.2.23, 4.5.16 and 5.2 side by side once after its fixes, with equal
   `COUNTS` lines.
6. `git diff --stat da23335..HEAD`: nothing under `maxdrop/`, no existing `.max` or oracle changed.
7. `bd show` of both beads: the notes of Task 7.
8. Every number in the new tables of `docs/FORMAT.md` is in a result file of this cycle's sessions, and the control
   values of its session are within 1 %.

**Success criteria:** every line above.
