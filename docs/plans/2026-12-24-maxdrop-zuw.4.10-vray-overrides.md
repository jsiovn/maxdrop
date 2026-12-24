# World from V-Ray's environment overrides Implementation Plan

> **For agentic workers:** Use subagents when appropriate to implement this plan. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** with V-Ray current, a GI, reflection / refraction or refraction override that is on is what the World shows to
its kind of ray.

**Architecture:** `convert/environment.py` reads the four overrides from the V-Ray renderer's block 7 into
`Environment.overrides` and makes each a source (`OverrideSource`, a `WorldSource`) once; `world()` puts them between the
dome and the environment. The texture path of maxdrop-zuw.4.8 / .9 converts their maps unchanged. A map whose image is
not there is dropped from its source and the World is decided again with the same source objects
(`WorldDescription.without(source)`, in place of `without_map`), for the environment's map and an override's alike.

**Tech Stack:** Python 3.11, Blender 4.2 / 4.5 / 5.2, unittest.

Base: `169eb38`. Reference: docs/FORMAT.md "Environment, measured" (maxdrop-zuw.4.4, closed): "V-Ray's overrides", "A dome
and the environment".

---

## Decisions

- Rays: diffuse = GI, glossy = reflection / refraction, transmission = refraction while reflection / refraction is on,
  else reflection / refraction. The camera never sees one. A dome comes first for the rays it serves.
- Strength: color x multiplier x `DOME_RADIANCE[default]`; a map replaces color and multiplier (measured), so its strength
  is `DOME_RADIANCE[default]` x its Output's amount.
- A map that is not a Bitmap or VRayBitmap in spherical mapping, or whose image is not there: color x multiplier, a line.
- A Bitmap's U offset turns the World as in the environment's slot; the directions of a map in an override are not
  measured (SUPPORT.md and FORMAT.md say so).
- An override that is on and black is a source (its rays see black). When the environment and every override are black
  there is no World (the owner's rule for a black environment).
- Over a black environment without a dome the rays without an override have no source (None); the build gives camera,
  glossy and transmission rays black then: Cycles has no switch MaxDrop sets for transmission rays, and EEVEE none.
- Lines: secondary matte on; refraction on while reflection / refraction is off; an override that is on and that a dome
  hides; an animated, negative or unreadable value. Nothing for an override that is off.
- An id missing or of another type: no override, no line (an older V-Ray). Another renderer: not read.
- `convert/lights/` and `convert/report.py` stay as they are (not in the bead's Files).

- Plan review, round 1: an override that is the only source (reflection / refraction over black too) goes through
  `make_split_world`, so that the camera's rays are black in the tree; a check for it (`check_world_override_alone`).

## Chunk 1: the change

### Task 1: the rules (`maxdrop/convert/environment.py`)

**Files:** Modify `maxdrop/convert/environment.py`. Create `tests/unit/test_environment_overrides.py`. Modify
`tests/unit/test_environment.py` (`WORLDS["environment"]`, `without_map` -> `without()`),
`tests/unit/test_convert_scene.py` (`ISSUES["environment"]`: the secondary matte's line).

- [x] **Step 1: failing tests** in the new file:
  - `Read`: the fixture's four values against the oracle's block 7 (GI: color, 1.7, its VRayBitmap; the others no map);
    environment_owner and environment_vray_color: `Overrides()` and no line; each override alone (the fixture's block
    with the other three switched off through a patched `ParamBlock2.param`); refraction alone: none and its line; a
    block without the ids, with an id of another type, of another block id, no reference 9: `Overrides()` and no line; a
    damaged entry, a `ChunkError`, a multiplier NaN or negative, an animated multiplier: a line each; map switch off; a
    map of another class: the color and a line; another renderer: not read.
  - `Rays`: each combination of the measured table ("V-Ray's overrides") and of the dome table's override rows, over a
    red and over a black background; strengths (color x multiplier; map: the unit); all black: no World; the lines of
    hidden overrides.
  - `Lost`: `without()` for the environment's map with overrides (the same override objects), for an override's (color x
    multiplier), and over black (no World when its color is black too).
- [x] **Step 2:** `python -I -m unittest discover tests -p "test_environment*.py"` -> FAIL (no `Overrides`).
- [x] **Step 3: code.**

```python
OVERRIDES_SLOT, OVERRIDES_BLOCK = 9, 7  # the V-Ray renderer's reference and the block there
# override -> (its first of five ids: on, color, multiplier, map, map on; its name in the report; a new renderer's color)
_OVERRIDES = {"gi": (60, "V-Ray's GI override", (0.8, 0.9, 1.0)),
              "reflection": (143, "V-Ray's reflection / refraction override", BLACK),
              "refraction": (249, "V-Ray's refraction override", BLACK),
              "matte": (340, "V-Ray's secondary matte override", BLACK)}
_OVERRIDE_TYPES = (4, 2, 0, pblock.TEXMAP, 4)  # bool, color, float, texture map, bool

class Override(namedtuple("Override", "label color multiplier map")): ...   # map: None when off, empty, not converted
class Overrides(namedtuple("Overrides", "gi reflection refraction", defaults=(None,) * 3)): ...
class OverrideSource(lights.WorldSource): label, instead, plain (the strength of its color)

def _read_overrides(scene, i, issues): ...     # Overrides of the V-Ray renderer at object index i
def _override(scene, block, key, issues): ...  # Override of one that is on, else None
def override_source(override, ray, swatches): ...
def world(dome, env, swatches): return _world(dome, env, environment_source(...), Overrides of sources)
def _world(dome, env, back, overrides): ...    # the precedence; WorldDescription.without() calls it again
```

- [x] **Step 4:** the same tests -> OK.

### Task 2: the build and the pipeline

**Files:** Modify `maxdrop/build/world.py` (`make_split_world`: black for camera, glossy and transmission rays without a
source), `maxdrop/pipeline.py` (`_drop_environment_map` -> `_drop_map(desc, source)`; `_make_world`: every map that does
not load, one after another; `make_split_world` also for one source that leaves transmission rays without one). Test
`tests/blender/checks_world.py`, `tests/blender/suite.py`, `tests/blender/run.py` (docstring), `tests/smoke_import.py`
(`FIXTURE_ISSUES["environment.max"]` 4 -> 6: the secondary matte and the GI map's missing file).

- [x] **Step 1: failing checks.**
  - `check_world_overrides`: environment as committed (both images missing): diffuse (60, 110, 200) x 1.7, glossy (200,
    150, 100) x 0.6, transmission (20, 200, 90) x 2.2, camera the background (40, 80, 120); the "World:" line names the
    four with their rays. A copy beside two PNG files made by the check: camera the Environment Texture of fixture_env.png,
    diffuse that of fixture_env_gi.png at the unit strength (not x 1.7). The same with files that are no images: as
    without them, a line each.
  - over a black background with the GI override alone: diffuse its color, the other rays black, UserWorld replaced.
  - `check_world_map_lost`: the environment's background is what the camera sees (its diffuse rays are the override's);
    its black case moves to environment_vray_map alone, environment's becomes a World of the overrides.
- [x] **Step 2:** over a scratch export of the base with the new tests, Blender 5.2 -> FAIL (red check).
- [x] **Step 3: code**, then Blender 5.2 -> pass. Commit code, tests and pins together, the pins named in the body.

### Task 3: docs

**Files:** `docs/FORMAT.md` ("The World MaxDrop makes": the overrides' rows; Open: the directions of an override's map),
`docs/SUPPORT.md` (a row "Environment: V-Ray's overrides" with EEVEE's part; the dome's and background's rows where they
name what a ray sees), `CHANGELOG.md` (Unreleased, Added).

- [x] **Step 1:** write them (README and the site are maxdrop-zuw.4.22's).
- [x] **Step 2:** scratch render, Blender 5.2, Cycles, a white diffuse plane, center pixels: environment (color x
  1.7), and a scratch copy with a one-color fixture_env_gi.png (the map's value, not x 1.7). The fixture's gamma is off:
  compare light with light (the World's value, V-Ray's rule applied to the decoded swatch), and as a displayed value say
  what the multiplier does. The numbers go to FORMAT.md and the closeout note. Commit.

### Task 4: Clean up the diff

- [x] **Step 1:** Re-read `git diff 169eb38..HEAD` in full.
- [x] **Step 2:** Remove narration comments, debug output, dead code, guards nobody asked for, unrelated edits.
- [x] **Step 3:** Tick these boxes and commit.

## Verification

Working directory: the repository root. `S`: the session's scratch folder; Blender 5.2 installed, 4.2.23 and 4.5.16
portable. Each Blender run: `BLENDER_USER_RESOURCES=$S/profile-<tag> blender --background --factory-startup
--python-exit-code 1 --python <script>`.

1. Red check: the new tests over a scratch export of `169eb38` fail on the overrides; with the change they pass.
2. `python -I -m unittest discover tests` -> `OK`; `python -I tools/lint.py` -> `All checks passed!`.
3. `powershell -ExecutionPolicy Bypass -File build.ps1` -> `Built ...`.
4. Blender 5.2: `tests/smoke_register.py` -> `SMOKE PASSED`, `tests/smoke_import.py` -> `IMPORT PASSED`,
   `tests/blender/run.py` -> `FIXTURES PASSED`, exit 0, no `FAIL` line.
5. `git diff 169eb38..HEAD -- tests/blender/checks_lights.py maxdrop/convert/lights` is empty; every other row of `WORLDS`
   is as it was (environment_owner and environment_vray_color import as before).
6. The scratch renders of Task 3.
7. After the review fixes: steps 2, 3 and 4, the last on 4.2.23, 4.5.16 and 5.2 side by side, with equal `COUNTS` lines.

**Success criteria:** every line above.
