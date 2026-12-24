# Corona's exposure as the view exposure (maxdrop-zuw.4.20) Implementation Plan

> **For agentic workers:** Use subagents when appropriate to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** With Corona the current renderer and its tone mapping on, its exposure operators set the scene's view
exposure; the other operators that change the image are one line in the report.

**Architecture:** `maxdrop/convert/tonemap.py` (new, no bpy) walks the operator chain from the renderer's 390 and
gives an `Exposure(stops, source)` and issues. `describe()` puts it into `desc.exposure`; `desc.view_exposure` holds
the one precedence rule (the scene camera's own first); `build/cameras.py` applies it, `convert/report.py` names its
source. `pipeline.py` already restores the view exposure: no change.

**Tech Stack:** Python 3.11, Blender 4.2 / 4.5 / 5.2.

---

## Facts (docs/FORMAT.md, "Corona lights" and "Corona lights, measured")

- Renderer block 0: 331 on, 341 / 342 / 343 ISO, f-stop, shutter speed, 390 the last operator. An operator: superclass
  0x200, its block at reference 0, 10001 the operator before it, 20001 enabled.
- Simple Exposure is in stops; Photographic Exposure multiplies by 5.6917 ISO t / N^2; both in one chain add their
  stops (maxdrop-zuw.4.6).
- Photographic Exposure's values: the renderer's under a standard camera; f-number and time of a Physical camera with
  the renderer's ISO; a CoronaCam's own, which no fixture shows how it stores.
- Defaults: White Balance 6500 K, Tint 0, Contrast 1, Saturation 0, ACES OT opacity 1.
- Expected: corona_lights 1.5; corona_environment log2(5.69167 * 400 / 125 / 5.6^2) = -0.7839.
- Neither fixture has a camera.

## Rules decided here

| Case | Result |
|---|---|
| The scene camera has an exposure of its own | that one; the report says it stands in place of Corona's |
| No camera in the file | Corona's, but for 0 stops: the scene's is kept (a model saved with Corona's defaults) |
| The 3ds Max view looks through a camera that is not built | Photographic Exposure not imported, a line; Simple is |
| VRayPhysicalCamera with its exposure off | the renderer's values, a line: not measured |
| An exposure operator that is on cannot be read or computed | no exposure from Corona, a line |
| A chain that loops, is past 64 operators or damaged | what comes before the break is used, a line |

## Chunk 1: all tasks

### Task 1: Red check

**Files:** Create `tests/blender/checks_corona_exposure.py`; modify `tests/blender/tables.py`, `checks_objects.py`,
`suite.py`

- [ ] **Step 1:** `SCENE_EXPOSURE` gets `"corona_lights": (None, 1.5)` and `"corona_environment": (None, -0.7839)`;
  `check_render` takes a None name as "no scene camera".
- [ ] **Step 2:** On a `git archive 2dcf47d` copy with the new `tests/`, run `tests/blender/run.py -- corona_lights.max
  corona_environment.max`: exactly the two view exposure checks FAIL (-0.25 kept). Not committed on its own.

### Task 2: Operator classes and the chain

**Files:** Modify `maxdrop/reader/classids.py`, `maxdrop/convert/environment.py` (`Environment.renderer_index`),
`maxdrop/convert/cameras.py` (`rendered_view`, a Physical camera's `exposure_time`); create
`maxdrop/convert/tonemap.py`, `tests/unit/test_tonemap.py`

- [ ] **Step 1:** Tests: the fixtures' chains (order, values), a loop, a chain past the limit, a damaged link, an
  operator off, tone mapping off, another renderer, each exposure kind and both, FORMAT.md's table of renders, a
  Physical camera's time by unit, an unbuilt camera, animated and non-finite values, the clamp, the operators' line
  with and without defaults, an unknown operator.
- [ ] **Step 2:** `python -I -m unittest tests/unit/test_tonemap.py` fails, then implement `tonemap.read(scene, env,
  camera=None, unbuilt=False, own=False) -> (Exposure or None, issues)`; passes.

### Task 3: Description, build, report

**Files:** Modify `maxdrop/convert/scene/descriptions.py`, `walk.py`, `__init__.py`, `maxdrop/build/cameras.py`,
`maxdrop/convert/report.py`; tests `test_report.py`, `test_tonemap.py`, `checks_corona_exposure.py`

- [ ] **Step 1:** Tests of the render line: `exposure: 1.5 (Corona's Simple Exposure)`; with a camera's own `(its own,
  in place of Corona's Simple Exposure)`; 0 without a camera `(..., not applied: the file has no camera)`.
- [ ] **Step 2:** `desc.exposure`, `desc.view_exposure`, `set_render`, `gather`; issues under the label `tone mapping`.
- [ ] **Step 3:** Blender check: corona_lights through `pipeline._Run` with a camera added to its description (without
  and with an exposure of its own), 0 stops without a camera, undo.
- [ ] **Step 4:** Move the pins: `ISSUES` (test_convert_scene.py), `FIXTURE_ISSUES` (smoke_import.py: corona_lights 8 to
  9, corona_environment 3 to 4). Commit Tasks 1 to 3 together, the pins named in the body.

### Task 4: Docs

**Files:** Modify `docs/SUPPORT.md`, `docs/FORMAT.md`, `CHANGELOG.md`

- [ ] **Step 1:** SUPPORT: a row for Corona's tone mapping, the Cameras row, "What comes next". FORMAT: how MaxDrop
  imports it. CHANGELOG: a line under Unreleased. Commit.

### Task 5: Clean up the diff

- [ ] **Step 1:** Re-read `git diff 2dcf47d..HEAD` in full.
- [ ] **Step 2:** Remove narration comments, debug output, dead code, unasked guards, unrelated edits.
- [ ] **Step 3:** Tick these boxes and commit.

## Verification

Working directory: the repo root. `S` = the session's scratch folder, one profile and log per Blender version.

**Before the review:** the red check of Task 1, then

1. `python -I -m unittest discover tests` -> `OK`; `python -I tools/lint.py` -> `All checks passed!`
2. On Blender 5.2, each `BLENDER_USER_RESOURCES=$S/profile-<tag> blender --background --factory-startup
   --python-exit-code 1 --python <file>`: `tests/smoke_register.py` -> `SMOKE PASSED`; `tests/smoke_import.py` ->
   `IMPORT PASSED`; `tests/blender/run.py` -> `FIXTURES PASSED`; exit 0 and no `FAIL` line each.

**After the review fixes, once:** 1 again, `build.ps1` -> `Built ...`, 2 on 4.2.23, 4.5.16 and 5.2 side by side; the
`COUNTS` lines equal on all three.

**Success criteria:** corona_lights has a view exposure of 1.5 and the report lists White Balance, Contrast, Saturation
and Green-Magenta Tint; every check above passes.
