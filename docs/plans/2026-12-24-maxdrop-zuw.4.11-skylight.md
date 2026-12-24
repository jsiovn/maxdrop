# World: a Skylight as its light Implementation Plan (maxdrop-zuw.4.11)

> **For agentic workers:** Use subagents when appropriate to implement this plan. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** The first standard Skylight that is on lights the scene through Blender's World when the Scanline Renderer is
current.

**Architecture:** `convert/lights/reading.py` reads the Skylight's block 0. The walk collects the Skylight nodes and,
once the environment is read, `convert/skylight.py` (new, no bpy) picks the one that lights and makes it a
`SkylightSource` (a `lights.WorldSource`), or says why there is none. `environment.world()` gives it the diffuse rays
between V-Ray's overrides and the environment. `build/world.py` mixes a map over its color; `pipeline.py` stops taking
"has a node" for "is a dome".

**Tech Stack:** plain Python (convert), Blender 4.2 to 5.2 (`bpy` shader nodes), unittest.

**What is measured** (docs/FORMAT.md, "Environment, measured", maxdrop-zuw.4.4):

- V-Ray 5.2 renders nothing for a standard Skylight: it stays "not built", with a line that says so.
- Scanline: color x multiplier on a white floor; camera, mirror and refraction show the environment. So the row of the
  One World table becomes diffuse rays only.
- Scanline, a white map at 70 % over (0, 0.4, 0): 0.7, 0.82, 0.7, so (1 - a) x color + a x map.
- Scanline, "use scene environment": the environment's map or background color, not the Skylight's color.
- Not measured: the multiplier beside a map or the environment, the map's direction, the light from below, Corona.

---

### Task 1: read, pick and place the Skylight

**Files:**

- Modify: `maxdrop/convert/lights/ids.py` (`SKY_ENVIRONMENT`, `SKY_COLOR`, `_SKYLIGHT_PARAMS`, `_SKYLIGHT_MAP`;
  `NOT_SKYLIGHT` goes), `reading.py` (`_read_blocks` takes the family), `families.py` (`is_skylight`; `not_built` and
  `describe`), `dome.py` (`WorldSource.dome`, `.cover`; `dome_texture`: the U offset turns every source but a dome),
  `__init__.py` (names, the Skylight rule in the docstring)
- Create: `maxdrop/convert/skylight.py`
- Modify: `maxdrop/convert/environment.py` (`world(dome, env, swatches, sky=None)`, `_world`),
  `maxdrop/convert/scene/walk.py`, `nodes.py`, `__init__.py` (docstring)
- Test: `tests/unit/test_environment_skylight.py` (new), pins in `test_environment.py` (`WORLDS`, `_kinds`),
  `test_convert_scene.py` (`ISSUES`), `test_lights_families.py`, `tests/test_first_open.py` (the census counts the
  World's light)

- [x] **Step 1: failing tests.** `test_environment_skylight.py`:
  - `Read`: `lights.read_params` of each Skylight of the three fixtures equals the oracle's block 0.
  - `Fixtures`: environment_sky gives diffuse rays FixtureSkyLight, (200, 220, 255) decoded, 1.5 x the default unit;
    FixtureSkyLightEnv (off) no line; FixtureSkyLightMap one `SECOND` line. environment_owner: no World, one
    `not built` line naming V-Ray. lights_standard: StdSky x 0.7.
  - `Pick`: made-up values and `Environment`s: no renderer, Corona and another one (a line on each that is on), an
    instance of the first (a line), none on, a negative and a huge multiplier, a map (its amount, 0 %, over 100 %,
    switched off, another class or mapping), scene environment mode over a color, a map and black.
  - `Rays`: over a color, over black, beside a dome (hidden: `DROPPED`; affect diffuse off: the Skylight), a black one.
  - `Lost`: `without()` a Skylight's map; the environment's map shared by both.
  - the U offset turns a Skylight's Bitmap as the environment's.
- [x] **Step 2:** `python -I -m unittest tests/unit/test_environment_skylight.py` -> errors (no module).
- [x] **Step 3: code.**

```python
# convert/skylight.py
class SkylightSource(lights.WorldSource):
    """node, name; color and radiance; texmap and cover (the part of the map in the light); environment: it takes the
    scene's environment."""

def source(scene, nodes, env, swatches):
    """(SkylightSource or None, [(node, issue)]) of the Skylight nodes [(object index, name, read_params values)]."""

# convert/environment.py, _world(dome, env, back, overrides, sky)
diffuse = gi or sky or (back if back is not None and back.diffuse else None)
```

- [x] **Step 4:** the new file and the pinned ones -> OK. Not committed alone: the pipeline would take the source for a
  dome's (Task 2).

### Task 2: the build and the pipeline

**Files:** Modify `maxdrop/build/world.py` (`_source`: a texture that covers part of the color goes through a Vector Math
node, `tex x cover x Output amount + (1 - cover) x color`), `maxdrop/pipeline.py` (`source.dome` where it asked for a
node; `_drop_map` lists the World's own issues under the environment). Test `tests/blender/checks_world.py`
(`check_world_skylight`, `check_world_skylight_map`), `suite.py`, `run.py` (docstring), `tests/smoke_import.py`
(`FIXTURE_ISSUES`: environment_sky 5 -> 3, lights_standard 17 -> 16).

- [x] **Step 1: failing checks.**
  - `check_world_skylight`: environment_sky: the World is named FixtureSkyLight, diffuse rays its color x 1.5, the
    others black in the tree, `cycles_visibility` (False, True, False), the "World:" line; over a background color the
    camera, mirrors and glass see that. lights_standard: x 0.7. environment_owner: UserWorld stays, its line.
  - `check_world_skylight_map`: environment_owner read as if the Scanline Renderer were current: without its image, with
    one that does not load (its color x 1.2, a line) and with an image (70 % of it over 30 % of the color).
  - the environment's map a Skylight takes (scene environment mode): there, not found and not loading. Each of the two
    sources keeps its own line of the image.
  - two files in one run: the later file's Skylight is named as a Skylight, not as a dome light.
- [x] **Step 2:** the new tests over a scratch export of `f469d61`, Blender 5.2 -> FAIL (red check).
- [x] **Step 3: code**, then Blender 5.2 -> pass. Commit code, tests and pins together, the pins named in the body.

### Task 3: docs

**Files:** `docs/FORMAT.md` (the Skylight's paragraph, "The World MaxDrop makes", Open), `docs/SUPPORT.md` (the
Skylight's row in place; the background's row where it says what lights a Scanline scene), `CHANGELOG.md` (Unreleased).

- [x] **Step 1:** write them (README, the site and "What comes next" are maxdrop-zuw.4.22's).
- [x] **Step 2:** scratch render of environment_sky, Blender 5.2, Cycles, a white diffuse plane, center pixels: against
  color x multiplier, as the file imports and with the gamma-on swatch rule. Numbers to FORMAT.md and the closeout note.
- [x] **Step 3:** a max-lane bead for what is not measured (`--parent maxdrop-zuw.4 --labels tech-debt,max-lane -p 4`,
  then `bd dep add maxdrop-zuw.4.23 <id>`). Commit.

### Task 4: Clean up the diff

- [x] **Step 1:** Re-read `git diff f469d61..HEAD` in full.
- [x] **Step 2:** Remove narration comments, debug output, dead code, guards nobody asked for, unrelated edits.
- [x] **Step 3:** Tick these boxes and commit.

## Verification

Working directory: the repository root. `S`: the session's scratch folder; Blender 5.2 installed, 4.2.23 and 4.5.16
portable. Each Blender run: `BLENDER_USER_RESOURCES=$S/profile-<tag> blender --background --factory-startup
--python-exit-code 1 --python <script>`.

1. Red check: the new tests over a scratch export of `f469d61` fail on the Skylight; with the change they pass.
2. `python -I -m unittest discover tests` -> `OK`; `python -I tools/lint.py` -> `All checks passed!`.
3. `powershell -ExecutionPolicy Bypass -File build.ps1 -Blender <5.2>` -> `Built ...`.
4. Blender 5.2: `tests/smoke_register.py` -> `SMOKE PASSED`, `tests/smoke_import.py` -> `IMPORT PASSED`,
   `tests/blender/run.py` -> `FIXTURES PASSED`, exit 0, no `FAIL` line.
5. Every row of `WORLDS` but environment_sky's and lights_standard's is as it was.
6. The scratch render of Task 3.
7. After the review fixes: steps 2, 3 and 4, the last on 4.2.23, 4.5.16 and 5.2 side by side, with equal `COUNTS` lines.

**Success criteria:** every line above.
