# VRayPhysicalCamera camera type in the exposure time Implementation Plan

> **For agentic workers:** Use subagents when appropriate to implement this plan. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** A VRayPhysicalCamera's exposure (mode 1) takes the exposure time of its camera type: still 1 / shutter
speed, cinematic shutter angle / 360 / frame rate, video 1 / frame rate + latency (bead maxdrop-em3.168).

**Architecture:** `convert/cameras.py` reads block 0 ids 13 (type), 14 (shutter angle), 15 (latency) and puts the
scene's frame rate (4800 / `scene.ticks_per_frame`) into a V-Ray camera's values; `exposure_stops` picks t by type in
mode 1 (mode 2 ignores the type: measured). No signature changes.

**Tech Stack:** Python 3.11 (plain, no bpy), unittest.

**Evidence (probes, 3dsmaxbatch, 3ds Max 2020 + V-Ray 5.2, local `C:\maxdrop_fixtures\probe\em3_168`):**

- Saves that change one setting, read back through `maxdrop/reader`: 13 type (int 0/1/2), 14 shutter angle (180),
  15 latency (s, 0), 17 shutter offset; two saves of the same scene identical.
- Renders (self-lit plane, focal 40 at d 1000 mm, 8 / 200 / 100): still 0.0286479; cinematic 180° at 30 fps
  0.095493, at 24 fps 0.119366; shutter speed 50 or offset −90 change nothing for it; mode 2 EV 10: 0.358098 for
  each type; video at ISO 375 with shutter speed 50: 0.716197 (shutter speed ignored).
- 3ds Max rounds the frame rate to a divisor of 4800 (29 → 30, 7 → 8): 4800 / ticks per frame is the frame rate.

---

### Task 1: Read the type and pick t by type

**Files:**

- Modify: `maxdrop/convert/cameras.py` (`_VRAY`, `read_params`, `exposure_stops`, messages, docstrings)
- Test: `tests/unit/test_cameras.py` (`vray()` helper, `_Scene` stub, `Exposure`, `Params`)

- [x] **Step 1: Failing tests**: `Exposure.test_the_camera_type` (cinematic 180° at 30 fps → log2 0.095493 and the
  other measured rows; mode 2 the same for each type; shutter speed ignored by cinematic and video);
  `Exposure.test_a_camera_type_that_gives_no_exposure` (unknown type in mode 1: `CAMERA_TYPE` issue, None; in mode 2
  no issue; angle 0, negative latency: `NO_EXPOSURE_TIME` issue); `Params.test_a_vray_cameras_type_and_frame_rate`
  (ids 13/14/15 through `_Block`, frame rate 4800 / ticks_per_frame of the scene).
- [x] **Step 2: Red**: `python -I -m unittest tests.unit.test_cameras` fails on the new tests.
- [x] **Step 3: Implement**:
  - `_VRAY` += `"camera_type": (13, 0), "shutter_angle": (14, 180.0), "latency": (15, 0.0)`.
  - `read_params`: V-Ray: `values["frame_rate"] = scene_reader.TICKS_PER_SECOND / scene.ticks_per_frame`.
  - `_log_time(values)`: log2 t, None when it cannot be computed; still `-log2(shutter)`, cinematic
    `log2(angle / 360 / fps)`, video `log2(1 / fps + latency)`.
  - `exposure_stops` mode 1: type not 0/1/2 → `CAMERA_TYPE` issue, None; still keeps `NO_EXPOSURE`; others
    `NO_EXPOSURE_TIME`.
- [x] **Step 4: Green**: the same command passes.
- [x] **Step 5: End-to-end on the probe saves** (local, not committed): `conv.read` of `type1.max` (cinematic,
  30 fps), `cine24.max` (24 fps), `video7.max` (video, saved at 8 fps) → exposures log2 of 0.095493, 0.119366,
  0.716197 (the rendered pixels; ISO 100 in each save). Result: every save (a, type1, type2, cine24, cine29,
  video7) within 1e-5 stops of log2 of its rendered pixel, no exposure issue.
- [x] **Step 6: Commit** code + tests + plan ticks.

### Task 2: Docs

**Files:** `docs/FORMAT.md` (Exposure and f-number: ids 13/14/15/17; Exposure factor: the type rows, mode 2, frame
rate rounding), `docs/SUPPORT.md` (cameras row), `CHANGELOG.md` (`[Unreleased]` / Fixed). Grep `site/` for "camera
type" / "still camera": change both pages if any (none there).

- [x] **Step 1:** Edit; `python -I -m unittest discover tests` (docs tests included).
- [x] **Step 2: Commit.**

### Task 3: Clean up the diff

- [x] **Step 1:** Re-read `git diff db8cc55..HEAD` in full.
- [x] **Step 2:** Remove narration comments, debug output, dead code, unrelated edits. Fixed: a message string joined on one line, a docstring paragraph rewrapped, a test docstring that named the offset. 
- [x] **Step 3:** Tick these boxes and commit (`refactor: clean up maxdrop-em3.168 diff`), or note clean.

## Verification

Working directory `E:\www\maxdrop`; Blender paths in the memory note pc-win10-remote-machine.

- **Red check:** the new `Exposure.test_the_camera_type` fails with `cameras.py` of `db8cc55`
  (`git stash`-free: `git show db8cc55:maxdrop/convert/cameras.py` into a temp copy loaded by the test) and passes
  now.
- **Plain tests:** `python -I -m unittest discover tests` → OK.
- **Lint:** `python -I tools/lint.py` → exit 0.
- **Build:** `powershell -ExecutionPolicy Bypass -File build.ps1` → `dist\maxdrop-<version>.zip`, check_zip OK.
- **Blender smoke** (5.2 before review; 4.2, 4.5, 5.2 in parallel after): `tests/smoke_register.py`,
  `tests/smoke_import.py` (the fixtures, `exposure.max` included: its still cameras keep their exposures) headless,
  isolated profile each.
- **Success:** all exit 0; the exposure fixture's report line unchanged (`exposure: -2.33083`); the probe saves give
  the measured exposures.
