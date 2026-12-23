# Oracle layout 15: lights, cameras, environment, renderer Implementation Plan

> **For agentic workers:** Use subagents when appropriate to implement this plan. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** the committed oracles hold what 3ds Max says of every light's and camera's blocks, of the environment and of
the renderer's environment and exposure settings, and one test compares the reader with all of it (maxdrop-zuw.4.1).

**Architecture:** `tools/oracle/dump_scene.ms` (849 lines) keeps the entry points and the block writers; a sibling
`tools/oracle/dump_settings.ms` (global struct `MaxDropOracleSettings`, loaded by `dump_scene.ms` from its own folder)
holds the new parts and calls back into `MaxDropOracle` for the block JSON. The material graph is built before the
nodes are written, because a light's map parameter is an index into it: its roots are the node materials as before,
then the environment map, the maps the lights' and cameras' blocks hold (in node order), the renderer's listed maps.
`tests/unit/test_materials.py`'s `Parity` moves into `tests/unit/parity_support.py`, which `test_materials.py` and
the new `tests/unit/test_scene_parity.py` share.

**Tech Stack:** MAXScript with the SDK's .NET wrapper (3ds Max 2020, `3dsmaxbatch`), Python 3.11 syntax, `unittest`.

**Measured before planning:** today's script in a batch session gives the 86 committed oracles byte for byte
(3 minutes). `IClass_ID.PartA` / `PartB` throw for a value over 0x7FFFFFFF (White Balance, Simple Exposure): the two
`int32` are read from the native struct (`Marshal.ReadInt32`). `refs.getReference` gives MAXScript's own value of a
block's target, which `graphVisit` needs. No fixture has an exposure control.

## Layout

- node `light`: `null`, or `blocks`, `class_id` (superclass 48). A standard light's old ParamBlock is a `pb1` block by
  index, as `material_graph` writes one; its other settings are chunks of the light, not in the oracle.
- node `camera`: today's keys and `blocks`.
- top level `environment`: `ambient`, `background`, `tint` (0..1), `level` (frame 0), `use_map`, `map`
  (`material_graph` index or `null`), `exposure_control` (`null`, or `blocks`, `class_id`).
- `renderer`: `class_id`, `class_name`, `blocks` (only the listed ids of the listed blocks; empty for a class without a
  list), `operators` (Corona's tone-mapping chain from 390 through each 10001, at most 64: `blocks`, `class_id`).
  A string or file name (types 8 and 9) is left out of both, also when its id is listed.
- a reference-target parameter (type 18): `null`, the `material_graph` index of a material or map in the graph, else
  the target's class pair and superclass (a map's UVGen, XYZGen and output are all class (0x100, 0)).

---

### Task 1: The dump script

**Files:** Modify `tools/oracle/dump_scene.ms`; create `tools/oracle/dump_settings.ms`.

- [x] **Step 1:** `dump_scene.ms`: version 15; `fileIn` of the sibling by `getThisScriptFilename()`; `classPair` through
  `Marshal.ReadInt32`; `pbValue` base 18; `pb2Json` with `only:` (ids) and `text:` (false leaves types 8 and 9 out);
  `sceneJson` builds graph and pointers first; `nodeJson` writes `light` and `camera.blocks`.
- [x] **Step 2:** `dump_settings.ms`: `targetValue`, `heldMaps`, `graphRoots`, `lightJson`, `environmentJson`,
  `rendererJson` with the per-class list, `operatorsJson` with the bound and a cycle check.
- [x] **Step 3:** Batch-dump every fixture into two scratch folders; `cmp` them: 86 equal pairs, 0 failed.
- [x] **Step 4:** Scratch script `added_only.py old new`: every value of layout 14 is in layout 15 unchanged, but
  `oracle_version`, graph entries appended after the old ones, and `null` -> a value at a type 18 parameter. Run it on
  all 86; line counts of box_poly_standard, lights_standard and corona_lights for the closeout note.
- [x] **Step 5:** A scratch scene with each exposure control 3ds Max makes (never committed) dumps valid JSON with a
  filled `exposure_control`; a stock Corona and V-Ray renderer dump holds no type 8 or 9 parameter.
- [x] **Step 6:** Copy the dumps over `tests/fixtures/*.oracle.json`. Not committed until Task 2 passes.

### Task 2: The structure test

**Files:** Modify `tests/test_oracle.py`.

- [x] **Step 1:** Run it on the new oracles: it fails on the version and the key lists.
- [x] **Step 2:** Version 15; `TOP_KEYS` with `environment`; `NODE_KEYS` with `light`; `CAMERA_KEYS` with `blocks`; the
  light's, environment's and renderer's keys; each block through `_check_block`; a type 18 value is `null`, an index
  or a class pair with its superclass; the renderer's blocks hold exactly the listed ids and no type 8 or 9; light `null` exactly where
  the superclass is not 48; graph entries start with the node materials only when there are any.

### Task 3: The parity

**Files:** Create `tests/unit/parity_support.py`, `tests/unit/test_scene_parity.py`; modify
`tests/unit/test_materials.py`, `tests/unit/test_assets.py` (it walks the node materials only: the bitmaps of the new
graph roots). For Dent's `coords`, which the parity shows unresolved: `maxdrop/reader/owner_slots.py`,
`maxdrop/reader/classids.py`, `tests/unit/test_pblock.py`, `docs/FORMAT.md`.

- [x] **Step 1:** Move the package loader, `_oracle`, `_cid`, `_key`, `_saved_value` and `Parity` into
  `parity_support.py` (no behavior change: test_materials passes on the layout 14 oracles with equal counts), then add
  `graph_roots(scene, oracle)`: the reader's node materials, environment map, light, camera and renderer maps.
- [x] **Step 2:** `Parity.value` compares type 18: `null`, an index (the object of that graph entry), a class pair (the
  target's class). `Parity.blocks(..., partial=True)` for a renderer's filtered block. `FLOORS` rise to the counts.
- [x] **Step 3:** `test_scene_parity.py`, every fixture: each light's and camera's blocks by node; the environment's
  colors and level through `controllers.parameter_value`, Use Map (chunk 0x0120) and the map; the renderer (object at
  RenderEnvironment's reference 0) by listed id and its operators by the reader's own walk of 390 and 10001. `COUNTS`
  pins (compared, skipped, not stored) per fixture and class exactly; `KNOWN` lists each known difference as class,
  block and id with its reason, and an entry no fixture uses fails.
- [x] **Step 4:** Red check: in a scratch copy of the tree change one light value, one environment color, one operator
  value and one renderer reference in an oracle: each makes the test fail.
- [x] **Step 5:** A reader defect it shows: fixed when it is an `owner_slots.py` entry or a few lines with a test, else a
  `KNOWN` entry and a debt bead.
- [x] **Step 6:** Commit script, oracles and tests together (a red commit in between would break the branch).

### Task 4: Documentation

**Files:** Modify `docs/ORACLE.md` (fields, version history, value types, the standard light's old block, the sibling
script, Measured).

- [x] **Step 1:** Write and commit it.

### Task 5: Clean up the diff

- [ ] **Step 1:** Re-read `git diff 34f2bd7..HEAD` in full (scripts, tests, docs).
- [ ] **Step 2:** Remove narration comments, debug output, dead code and edits unrelated to the bead.
- [ ] **Step 3:** Tick these boxes and commit, or write "clean" next to Step 2.

## Verification

Working directory: the repository root. `S` = the session's scratchpad; Blender paths as in the machine notes.
3ds Max batch is needed for the dumps only.

1. Dumps: two `dumpFolder` runs into two folders under `S`, equal to each other and to the committed oracles (86 files).
   `git diff --stat 34f2bd7 -- tests/fixtures` lists 86 `*.oracle.json` and no `.max`.
2. `python -I <S>/added_only.py` on all 86: no other difference.
3. `python -I -m unittest discover tests` -> `OK`; `python -I tools/lint.py` -> `All checks passed!`.
4. `python -I tools/check_fixture.py "tests/fixtures/**/*"` -> `clean` per file, exit 0.
5. No `.ms` under `tools/oracle/` over 1000 lines (`wc -l`).
6. `build.ps1` -> `Built ...`; then per Blender version, isolated profile, headless: `tests/smoke_register.py` ->
   `SMOKE PASSED`, `tests/smoke_import.py` -> `IMPORT PASSED`, `tests/blender/run.py` -> `FIXTURES PASSED`: 5.2 before
   the code review; 4.2.23, 4.5.16 and 5.2 side by side once after its fixes.

**Success criteria:** every line above, and the red check of Task 3 fails as written.
