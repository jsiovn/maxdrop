# Coordinates parity and V-Ray light accounting Implementation Plan

> **For agentic workers:** Use subagents when appropriate to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** the maps' `coords` targets are checked against 3ds Max with pinned counts (maxdrop-zuw.4.25), and
`tools/first_open.py` accounts for V-Ray dome and mesh lights (maxdrop-zuw.4.31).

**Architecture:** maxdrop-zuw.4.25 is a test of its own beside `test_materials.py`; the reader is expected to stay as
it is. maxdrop-zuw.4.31 adds two terms to the one sum `accounting()` already checks: the domes the report names and
the emissive mesh objects the import made. Nothing is subtracted from the file's count, so a dome or a mesh light that
is dropped without a word still answers no.

**Tech Stack:** plain Python (unittest), Blender 5.2 / 4.5 / 4.2 headless.

**Base commit:** `17ed19d` for both beads.

---

## Facts found first

- Layout 15 writes a target for every `coords` parameter of the committed oracles: Checker 7 (85), Bitmap 14 (55),
  Noise 12 (17), VRayBitmap 31 (14), Gradient 19 (7), Cellular 21 (2), Dent 9 (1); none is null. `Parity.target`
  compares its class since maxdrop-zuw.4.1, but nothing pins how many are compared, and nothing says which of a map's
  sub-objects it is: the oracle gives the class and the superclass, no slot. Of a map's references exactly one is of
  that superclass and class (a Bitmap's output is `(0x100, 0)` too, but of superclass `0x0C40`), so the pair names it.
- The fixtures hold as many objects of the five classes `FORMAT.md` counts as the oracles do (none is outside the
  graph). `FORMAT.md` says "Bitmaps 42 of 53"; it is 42 of 55 now.
- Dent's entry is in `owner_slots.py` since maxdrop-zuw.4.1 (its oracle is the witness).
- A dome's node is one of: the World's main source (`rep.world` starts with "the dome light "), "light: dome light
  off", "light: a second dome light", "light: dome light not imported: an earlier file ..." (`pipeline.py`), or "light:
  the dome light X feeds no ray". A World that fails to build is an error (a traceback in the log): it stays a no.
- A mesh light's node is a MESH object whose only material is the one `build.emitters.make_material` made, or a
  "light: not built" issue.

## File structure

- Create `tests/unit/test_materials_coords.py`: the coords comparison and its pinned counts.
- Modify `docs/FORMAT.md` (the Bitmap count, the test that checks it).
- Modify `tools/first_open.py`: `accounting()`, `inside()`, two small helpers.
- Modify `tests/test_first_open.py`: the balance of the four fixtures, term by term.

### Task 1 (maxdrop-zuw.4.25): the coords comparison

**Files:** create `tests/unit/test_materials_coords.py`; modify `docs/FORMAT.md` (the coords paragraph under "Reference
parameters").

- [x] **Step 1:** write the test. For every fixture, every parameter named `coords` in the oracle's `material_graph`:
  its type is 18 and its value a class and superclass; the map holds exactly one reference of that pair; the reader's
  value is `Reference(that object)`. Count per (map class, parameter id) and compare with `==`:

  ```python
  COMPARED = {(classids.BITMAP_TEX, 14): 55, (classids.VRAY_BITMAP, 31): 14, (classids.CHECKER, 7): 85,
              (classids.GRADIENT, 19): 7, (classids.NOISE, 12): 17, (classids.CELLULAR, 21): 2, (classids.DENT, 9): 1}
  ```
- [x] **Step 2:** `python -I -m unittest discover tests/unit -p test_materials_coords.py` -> `OK` (no table fix is
  expected; a failure is a mismatch to fix in `owner_slots.py`).
- [x] **Step 3:** show that it bites, in a scratch export of the tree: with Bitmap 14 at slot 2, and with each of the
  entries Bitmap 14, Checker 7, Gradient 19, Noise 12 removed, the test fails.
- [x] **Step 4:** correct `FORMAT.md`'s count. Commit (`Bead: maxdrop-zuw.4.25`).

### Task 2 (maxdrop-zuw.4.31): the light count

**Files:** `tools/first_open.py`, `tests/test_first_open.py`.

- [x] **Step 1: failing tests** in `FileCensus`: vray_dome, vray_mesh_light, vray_lights and environment_dome balance
  (`rep.world` from `convert_report.world_line`, the LIGHT objects and the emitters from the description's nodes), and
  each term taken away alone answers no: a LIGHT, an emitter, the World line, a dome's issue. In `Accounting`: every
  dome line counts once, tied to `lights.DOME_OFF`, `lights.SECOND_DOME`, `environment.NO_RAY` and the words in
  `pipeline.py`; a World line of another source counts none. `mesh_lights()` on stand-in objects.
- [x] **Step 2:** run them -> FAIL (accounting() takes no emitters; the four fixtures do not balance).
- [x] **Step 3: code.**

  ```python
  _DOME = re.compile(r"light: (?:dome light off: |a second dome light: |dome light not imported: "
                     r"|the dome light .* feeds no ray )", re.DOTALL)

  def named_domes(rep):
      """How many dome lights the report names: the one that gave the World, the main source of its "World:" line, and
      those with an issue saying why they did not."""
      return rep.world.startswith("the dome light ") + sum(1 for _label, reason in rep.issues if _DOME.match(reason))

  def mesh_lights(objects, emissions):
      """How many objects are mesh lights: meshes with one of emissions, the materials build.emitters made."""
      return sum(1 for ob in objects if ob.type == 'MESH' and any(m in emissions for m in ob.data.materials))
  ```

  `inside()` wraps `build.emitters.make_material` for the import, as it wraps `publish`, to keep the materials it made.
  `accounting(rep, census, types, missing_files, emitters=0)`: the lights' sum gains `emitters + named_domes(rep)`, the
  counters `mesh_lights` and `domes`. No change to `file_census()`, the thresholds or the other answers.
- [x] **Step 4:** the tests pass. Commit (`Bead: maxdrop-zuw.4.31`).
- [x] **Step 5:** `tools/first_open.py` on the four fixtures, Blender 5.2, this tree and a scratch export of `17ed19d`:
  `accounting.lights` false on the base, true here; the other answers, counts and images' statistics equal.

### Task 3: Clean up the diff

- [x] **Step 1:** Re-read `git diff 17ed19d..HEAD` in full.
- [x] **Step 2:** Remove narration comments, debug output, dead or commented-out code, guards nobody asked for, and
  edits unrelated to the two beads. Clean.
- [x] **Step 3:** Tick these boxes and commit.

## Verification

Working directory: the repository root. `S`: the session's scratch folder; Blender 5.2 installed, 4.2.23 and 4.5.16
portable. Each Blender run: `BLENDER_USER_RESOURCES=$S/profile-<tag> blender --background --factory-startup
--python-exit-code 1 --python <script>`.

1. Task 1 step 3 and Task 2 step 2 (the failing runs).
2. `python -I -m unittest discover tests` -> `OK`; `python -I tools/lint.py` -> `All checks passed!`.
3. `powershell -ExecutionPolicy Bypass -File build.ps1 -Blender <5.2>` -> `Built ...`.
4. Blender 5.2: `tests/smoke_register.py` -> `SMOKE PASSED`, `tests/smoke_import.py` -> `IMPORT PASSED`, exit 0, no
   `FAIL` line.
5. `python tools/first_open.py --blender <5.2> --profile <S>/profile-fo --label vray_dome --tag 52 --out <S>/fo
   tests/fixtures/vray_dome.max` -> `accounting.lights` true (and the comparison of Task 2 step 5). Exit 1 is
   expected: a fixture is no room.
6. After the review fixes: steps 3 to 5 with 4.2.23, 4.5.16 and 5.2 side by side, equal `COUNTS` lines.

**Success criteria:** every line above.
