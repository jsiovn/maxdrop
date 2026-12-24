# Exposure Control Probe Implementation Plan

> **For agentic workers:** Use subagents when appropriate to implement this plan. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** what a file stores for the scene's exposure control and for a Physical camera's own exposure, proved by saves
and a committed fixture, and per control class whether an import rule is possible (maxdrop-zuw.4.7).

**Architecture:** one MAXScript (`tools/fixtures/exposure_control.ms`), its sanitized file, its oracle (layout 15) and
its table lines; the parity test compares an exposure control's blocks from now on; `docs/FORMAT.md` gets an "Exposure
control" section with the go / no-go table. Probe saves and renders stay in a scratch folder. Nothing under `maxdrop/`
changes: the owner's decision is a probe only.

**Tech Stack:** MAXScript, 3ds Max 2020 with V-Ray 5.2 (`3dsmaxbatch`, sessions of this bead only, one at a time; the
GUI 3ds Max is not used), `tools/maxdiff.py`, `maxdrop/reader`, `unittest`, headless Blender.

Base commit: `8501820`.

## Known before Task 1 (a probe session, 2026-12-24)

- A new scene has no exposure control. 3ds Max lists eight classes (superclass 0x1180): Physical Camera, Linear, V-Ray,
  Pseudo Color, Logarithmic and Automatic can be created; mr Photographic and the stand-in for a missing one cannot.
- The Physical Camera one shows `global_ev` 6, `use_global_ev` 0, `use_physical_camera_controls` on, `ev_compensation` 0,
  `physical_scale_mode` 1, `physical_scale` 1500, `active` and `processBG` on, white balance, vignetting, and
  highlights 0.25, midtones 1, shadows 0.2, saturation 1.
- A new Physical camera shows `exposure_gain_type` 1, ISO 6000, exposure value 6.

---

### Task 1: Where the file keeps it

No code: scratch saves of one scene, each with one setting changed, against a base saved twice.

- [x] **Step 1:** Base A and A2 (no control), B (a Physical Camera one): `python -I tools/maxdiff.py A.max A2.max B.max`
      gives the RenderEnvironment reference that holds the control. One save per other class: its ClassID and superclass
      from the file's class directory.
- [x] **Step 2:** From a scene with a Physical Camera control, one save per setting of the control (`active`,
      `processBG`, `global_ev`, `use_global_ev`, `use_physical_camera_controls`, `ev_compensation`, the physical scale
      and its mode, the white balance and vignetting ones, the four image controls). A script reads each through
      `maxdrop/reader` and prints every (block, id) that differs from the base; maxdiff where none does (a chunk of the
      object). `active` and `processBG` of the other five the same way.
- [x] **Step 3:** One save per camera setting: `exposure_gain_type`, `ISO`, `exposure_value`, f-number, the shutter
      length and its unit, the white balance and vignetting ones. Does setting one rewrite another (as a
      VRayPhysicalCamera does)?

### Task 2: The fixture

**Files:** Create `tools/fixtures/exposure_control.ms`, `tests/fixtures/exposure_control.max`,
`tests/fixtures/exposure_control.oracle.json`.

- [x] **Step 1:** The script, in the form of `environment_vray_color.ms` (millimeters, gamma off, units restored; the
      header lists every value): V-Ray current; a Physical Camera Exposure Control, active, global exposure value 9.5;
      two free Physical cameras (a targeted one stores a field of view 3ds Max computes again), one with exposure
      settings of its own (the values Task 4 shows to matter, so the renders run first), one untouched; a box with
      mapping coordinates and a VRayMtl.
- [x] **Step 2:** Run it in a new session, copy, `sanitize_fixture.py`, `check_fixture.py` -> `clean`, under 1 MB.
- [x] **Step 3:** `dumpFile` twice -> the same bytes; a second run of the script, sanitized and dumped -> the same oracle
      but the file's name.
- [x] **Step 4:** Every value the script sets: script = `maxdrop/reader` = oracle.

### Task 3: The per-fixture tables and the parity

**Files:** Modify `tests/unit/test_scene_parity.py` (`check_environment`, COUNTS), `tests/unit/parity_support.py`
(`graph_roots`), `tests/unit/test_convert_scene.py`, `tests/unit/test_materials.py`, `tests/unit/test_metadata.py`,
`tests/unit/test_cameras.py` (the list of fixtures with cameras), `tests/smoke_import.py`, `tests/blender/tables.py`,
and any other table a failing test names.

- [x] **Step 1:** Run the plain tests without new lines: they fail for exposure_control only (the red check).
- [x] **Step 2:** `test_scene_parity.py`: the control at its reference has the oracle's ClassID and its blocks are
      compared (`compare("exposure_control", ..., text=False)`); without one in the oracle the reference is empty.
      `graph_roots` takes the maps its blocks hold (its docstring says no fixture has a control). Red check: a changed
      oracle value makes the test fail.
- [x] **Step 3:** The table lines, each checked against the script; plain tests `OK`, lint clean, no file over 1000
      lines; Blender 5.2 (register, import, fixtures).
- [x] **Step 4:** Commit script, file, oracle, tables and tests (`Bead: maxdrop-zuw.4.7`).

### Task 4: What V-Ray renders with it

The calibration scene of `docs/FORMAT.md` "Power and the exposure control, measured": the floor, a white Omni of
multiplier 1 at 1 m, a camera 0.9 m up, FOV 60, linear color mapping, gamma off, a 64 x 64 float bitmap, the mean of the
8 x 8 center pixels. Every session starts with the control rows: no control 0.9986, the default Physical Camera control
8.2147 (Target camera), within 1 %. First the rows the bead names (two global exposure values, the camera's own settings
on and off), then the rest.

- [x] **Step 1:** Target camera: global exposure value 6, 7, 10; compensation +1, -1; `use_global_ev` 1;
      `use_physical_camera_controls` off; physical scale and mode; each image control; process background with a white
      background seen by the camera.
- [x] **Step 2:** Physical camera under the control: gain type, ISO, exposure value, f-number, shutter one at a time,
      with the camera controls used and not; the compensation there; without a control and with an inactive one; the lens term (a
      focus distance near the focal length).
- [x] **Step 3:** White balance and vignetting of the control and the camera. A VRayPhysicalCamera under the control. The other controls: enough rows to
      say exact, approximate or no-go (linearity: two light levels).
- [x] **Step 4:** Fit the stops; every row against the formula.

A row not reached is listed as not measured.

### Task 5: docs/FORMAT.md and the notes

- [x] **Step 1:** A section "Exposure control" after "Environment": the reference, ClassIDs, parameter ids with the
      proof, defaults, the measured rows, the formula, the go / no-go table (class; exact, approximate or no-go; the
      data a rule needs; beads). Correct what "Cameras" (22 to 24 "not checked by maxdiff") says, add the reference to
      the RenderEnvironment table and what stays unknown to "Open". Commit.
- [x] **Step 2:** `bd update maxdrop-zuw.4.7 --append-notes` with "Probe result": the reference and ClassIDs, the
      parameter ids each with the save that proved it, the go / no-go table, what stayed open.

### Task 6: Clean up the diff

- [x] **Step 1:** Re-read `git diff 8501820..HEAD` in full; every number against the result files.
- [x] **Step 2:** Remove narration comments, debug output, dead code and edits unrelated to this bead. Clean.
- [x] **Step 3:** Tick these boxes and commit, or write "clean" next to Step 2.

## Verification

Working directory: the repository root. `S` = the session's scratchpad; Blender paths as in the machine notes.

1. `python -I tools/check_fixture.py "tests/fixtures/**/*"` -> `clean` per file, exit 0; the new file under 1 MB.
2. Two dumps of the file are byte-equal, and equal to the dump of a second run but the file's name.
3. `python -I -m unittest discover tests` -> `OK`; `python -I tools/lint.py` -> `All checks passed!`.
4. `build.ps1` -> `Built ...`; per Blender version, headless with a profile of its own: `tests/smoke_register.py` ->
   `SMOKE PASSED`, `tests/smoke_import.py` -> `IMPORT PASSED`, `tests/blender/run.py` -> `FIXTURES PASSED`, exit 0, no
   `FAIL` line: on 5.2 before the code review, on 4.2.23, 4.5.16 and 5.2 side by side once after its fixes, with equal
   `COUNTS` lines.
5. `git diff --stat 8501820..HEAD`: nothing under `maxdrop/`, no existing `.max` or oracle changed.
6. `bd show maxdrop-zuw.4.7`: the notes hold "Probe result".
7. Every number in the new tables of `docs/FORMAT.md` is in a result file of this bead's sessions, whose control rows
   are within 1 %.

**Success criteria:** every line above.
