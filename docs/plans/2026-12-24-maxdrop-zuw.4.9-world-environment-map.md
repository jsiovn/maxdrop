# World from the environment map Implementation Plan

> **For agentic workers:** Use subagents when appropriate to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** a Bitmap or VRayBitmap in spherical environment mapping in 3ds Max's environment slot, Use Map on, becomes the
scene's World, as a dome's texture does.

**Architecture:** `convert/environment.py` decides by ClassID and mapping whether the map in use can be the World and
gives a `WorldSource` with its `texmap`; the pipeline's texture path of maxdrop-zuw.4.8 converts it
(`convert.lights.dome_texture`) and `build/world.py` builds it, unchanged. The image is only known after the World is
decided, so the description also carries the decision without the map, which takes over when the image is not there.

**Tech Stack:** Python 3.11, Blender 4.2 / 4.5 / 5.2, unittest.

Base: `45c28d6`. Reference: docs/FORMAT.md "Environment, measured" (maxdrop-zuw.4.4).

---

## Decisions

- Strength: V-Ray shows a map at its own value, the background's rule: `DOME_RADIANCE[default]` x the Output's amount;
  Corona: `CORONA_RADIANCE`, as the background (a map under Corona is not measured: SUPPORT.md says so).
- Turn of a Bitmap: u = 0.75 + phi / 2 pi - U offset, so `turn = pi / 2 - 2 pi x U offset`; fixture: 36 degrees. For the
  environment only: a dome's Bitmap keeps its line (an offset on a dome is not measured).
- V offset, tiling, mirror, angle: a line. Other mapping or class: a line and the background color; never "drawn as
  spherical", which is the dome's rule.
- The image not there (not found, converts to nothing, does not load): the World is decided again without the map: the
  background color; a black one is no source, so the scene keeps its World.
- A black background with a map in use is a World: the map alone decides.

- A source's texture is converted once, also after the map is dropped; a dome's image that does not load keeps the
  dome's color. A lost image is one line that says what stands in for it (`WorldSource.instead`): a dome's color, the
  background color, or nothing when that is black; one that does not load takes the lines of how it is drawn with it.
  The line of an unknown renderer names the source, map or color.
- Files beside the bead's list: `lights/ids.py` and `lights/__init__.py` (the constants and names of `lights/dome.py`), a
  phrase in `scene/__init__.py`'s docstring. The dropping of the map is in `pipeline.py`, not in `scene/`.

## Chunk 1: the change

### Task 1: the rules (convert/)

**Files:** Modify `maxdrop/convert/environment.py`, `maxdrop/convert/lights/dome.py`, `lights/ids.py`,
`lights/__init__.py`, `scene/__init__.py`. Test `tests/unit/test_environment.py`,
`tests/unit/test_lights_dome.py`, `tests/unit/test_world_fixtures.py`, `tests/unit/test_convert_scene.py` (pins).

- [x] **Step 1: failing tests.** `WORLDS["environment_vray_map"] = (("map",) * 4, [])`, `WORLDS["environment"]` the map in
  every ray without the MAP line; a black background with a map; a map under the Scanline Renderer and beside a dome;
  `without_map` over a colored and a black background; each other projection a line; the VRayBitmap of `environment`
  (its GI map) taken; `dome_texture()` for the environment's source on the fixture: turn 36 degrees, no issue; V offset, tiling,
  mirror, angle one line; a dome's offset as before; `placement()` on environment, environment_owner (the
  Skylight's Bitmap) and environment_vray_map gives `(True, 1)`.
- [x] **Step 2:** `python -I -m unittest discover tests -p "test_environment.py"` -> FAIL.
- [x] **Step 3: code.**
  - `dome.projection(m, scene)`: None in spherical environment mapping, else the mapping's name; used by `dome_texture`.
  - `dome_texture(graph_ir, graph, source, swatches)`: for a source without a node a Bitmap's U offset turns the
    image, the rest is `ENV_PLACEMENT`.
  - `WorldSource.label`: "the environment map" with a texmap, else "the background color".
  - `Environment.map_issue`: "" for a map that can be the World, else its line (`MAP`, `PROJECTION`, `MAP_UNREAD`); read
    only with Use Map on.
  - `background()` -> `environment_source(env, swatches)`: the map's or the color's, None for a black color without a map.
  - `world()`: the same precedence; with a map in use by some ray the description gets `issues` (its lines) and
    `without_map`, the `(WorldDescription or None, issues)` of the environment without the map.
- [x] **Step 4:** the same tests -> OK.

### Task 2: the pipeline

**Files:** Modify `maxdrop/pipeline.py`. Test `tests/blender/checks_world.py`, `tests/blender/suite.py`,
`tests/smoke_import.py` (pins: environment_vray_map 1 -> 0, and 1 from a pack without its maps; environment stays 4).

- [x] **Step 1: failing checks** `check_world_map`: environment_vray_map: World "Environment", an Environment Texture of
  fixture_dome.png, Mapping turned -36 degrees, strength 1500 / (683 pi) x Light Strength, every ray, the report's
  "World: the environment map, in place of UserWorld (kept)"; `check_world_map_lost`: environment (its file does not
  exist) has its background color; the same over a black background, and an image that does not load over a black one,
  keep UserWorld without a "World:" line.
- [x] **Step 2:** run them over the base tree (red check) -> FAIL.
- [x] **Step 3: code.** `_read_file` converts each source's texture until none is left, dropping the map when it gives
  no image; `_make_world(scene, desc, ...)` does the same when the image does not load; the builder's "World" lines reach
  the report also when no World is made.
- [x] **Step 4:** Blender 5.2 -> pass. Commit code, tests and pins together.

### Task 3: docs

**Files:** `docs/FORMAT.md` (the environment Bitmap's chunks `0x9005` / `0x9009`; the Open item's first clause; "The World
MaxDrop makes"), `docs/SUPPORT.md` (rows dome, background, map; "What comes next"), `CHANGELOG.md`.

- [x] **Step 1:** write them. README and the site are maxdrop-zuw.4.22's.
- [x] **Step 2:** scratch render, Blender 5.2, Cycles: a white diffuse plane under environment_vray_map's World against
  0.5006, 0.5000, 0.4997, and the sky toward +X, +Y, -X, -Y at +-20 degrees: blue, white, red, green above, yellow,
  black, cyan, magenta below. Put the value into FORMAT.md. Commit.

### Task 4: Clean up the diff

- [x] **Step 1:** Re-read `git diff 45c28d6..HEAD` in full.
- [x] **Step 2:** Remove narration comments, debug output, dead code, guards nobody asked for, unrelated edits.
- [x] **Step 3:** Tick these boxes and commit.

## Verification

Working directory: the repository root. `S`: the session's scratch folder; Blender 5.2 installed, 4.2.23 and 4.5.16
portable. Each Blender run: `BLENDER_USER_RESOURCES=$S/profile-<tag> blender --background --factory-startup
--python-exit-code 1 --python <script>`.

1. Red check: the new tests over a scratch export of `45c28d6` fail on environment_vray_map; with the change they pass.
2. `python -I -m unittest discover tests` -> `OK`; `python -I tools/lint.py` -> `All checks passed!`.
3. `powershell -ExecutionPolicy Bypass -File build.ps1` -> `Built ...`.
4. Blender 5.2: `tests/smoke_register.py` -> `SMOKE PASSED`, `tests/smoke_import.py` -> `IMPORT PASSED`,
   `tests/blender/run.py` -> `FIXTURES PASSED`, exit 0, no `FAIL` line.
5. `git diff 45c28d6..HEAD -- tests/blender/checks_lights.py` is empty: the dome's checks pass as they were.
6. The scratch render of Task 3.
7. After the review fixes: step 4 on 4.2.23, 4.5.16 and 5.2 side by side, with equal `COUNTS` lines.

**Success criteria:** every line above.
