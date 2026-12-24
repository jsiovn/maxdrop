# first_open keeps a World the import made (maxdrop-zuw.4.21) Implementation Plan

> **For agentic workers:** Use subagents when appropriate to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `tools/first_open.py` renders a World the import made as one of the imported lights, and switches it off with
them for the lights-off image.

**Architecture:** `inside()` compares the scene's World before and after the import and asks the reports for their
"World:" line (`imported_world()`, no bpy). `_render()` gets that World or None: None darkens the scene's World as
today; otherwise the World stays for the first image and is taken off the scene for the second, then put back.

**Tech Stack:** Python 3.11, Blender 4.2 / 4.5 / 5.2.

---

## Facts

- An untouched tool sets the scene World's `color` and each Background's `Strength` default to 0. A hemisphere dome
  links `Strength` (`maxdrop/build/world.py`), and a World of several sources has several Backgrounds: the imported
  World is therefore taken off the scene (`scene.world = None`, black in EEVEE), never edited.
- `rep.world` (`maxdrop/convert/report.py`) is the text of the "World:" line, "" without one. It holds names: the JSON
  gets only `imported` or `dark`.
- vray_dome, environment_vray_color and box_poly_standard have no camera: the tool answers `image: null` for them. No
  fixture has both a World source and a camera; lookat has cameras, a light and no World source.
- vray_dome answers `accounting.lights: false` before this bead too. The other answers do not change here.

## Chunk 1: all tasks

### Task 1: Tests, then the tool

**Files:** Modify `tests/test_first_open.py`, `tools/first_open.py`

- [x] **Step 1:** Class `ImportedWorld`: `imported_world(before, after, reports)` is `after` when it is another World and a
  report has a World line; None when the World is the one before, when there is none, when no report has the line.
- [x] **Step 2:** Class `RenderedWorlds`: `_render` on stand-ins for bpy and the scene, `_render_still` replaced by one
  that records the scene's World, its Background's strength and the visible lights per image:
  - an imported World and a light: first image that World at its strength and the light, second neither, both back after;
  - an imported World without a light object: still two images;
  - a World found, with a light: strength 0 in both images, the World stays the scene's;
  - a World found, no light: one image, `lights_off_mean_luminance` None.
- [x] **Step 3:** `python -I -m unittest discover -s tests -p test_first_open.py` -> the new classes fail (no `imported_world`, `_render`
  takes no World).
- [x] **Step 4:** Implement:

```python
def imported_world(before, after, reports):
    """The scene's World after the import when the import made it (not the one before, and a report has its "World:"
    line), else None."""
    return after if after is not None and after != before and any(rep.world for rep in reports) else None
```

  In `inside()`: `world_before = bpy.context.scene.world` before the operator; after the reports check
  `world = imported_world(world_before, scene.world, reports)` and
  `found["world"] = "imported" if world is not None else "dark"` (set with or without a camera); pass `world` to
  `_render(bpy, scene, png, size, imported)`. In `_render`: `world = scene.world if imported is None else None` for the
  darkening; the second image when `lights or imported is not None`, with `scene.world = None` before it and
  `scene.world = imported` after it when the World is the import's.
- [x] **Step 5:** The docstring: the first paragraph (the World), the answer "lit", the JSON's `world`.
- [x] **Step 6:** The test file passes; commit.

### Task 2: docs/BASELINE.md

- [x] **Step 1:** "First open": the sentence that says the World is dark. The runs recorded there had no imported World:
  their numbers stay. Commit.

### Task 3: Clean up the diff

- [x] **Step 1:** Re-read `git diff abd13ea..HEAD` in full.
- [x] **Step 2:** Remove narration comments, debug output, dead code and unrelated edits. Clean.
- [x] **Step 3:** Tick these boxes and commit.

## Verification

From the repository root; `S` = the session's scratch folder, one profile per run.

**Before the review**

1. Red check: the new `tests/test_first_open.py` on a `git archive abd13ea` copy -> FAILED on the two new classes only.
2. `python -I -m unittest discover tests` -> OK; `python -I tools/lint.py` -> clean.
3. The real tool on 5.2, `--label <fixture> --tag 52 --out $S\after`: vray_dome and environment_vray_color say
   `"world": "imported"`, box_poly_standard and lookat `"dark"`. box_poly_standard and lookat equal the results of the
   tool of `abd13ea` in every key but `world`, `label` and the times.
4. A scratch driver (not committed) runs the tool's own `inside()` with a camera added when the report is published, on
   vray_dome, environment_vray_color, box_poly_standard: the first two are brighter than their lights-off images, which
   are black but for emissive materials; box_poly_standard's image equals the old tool's.
5. `tests/smoke_register.py` SMOKE PASSED, `tests/smoke_import.py` IMPORT PASSED, `tests/blender/run.py` FIXTURES PASSED
   on 5.2, each headless with a profile of its own.

**After the review fixes:** `build.ps1`, then 2, 4 and 5 on 4.2.23, 4.5.16 and 5.2 side by side (the gate runs the tool
on all three).

**Success criteria:** every line above as stated; nothing else in the tool's JSON changed.
