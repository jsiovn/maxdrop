# The World from the 3ds Max environment: the frame and the background color

> **For agentic workers:** Use subagents when appropriate to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** One path from a file's environment to Blender's World: read once without bpy, one source per kind of ray, built,
reported; its first source beside the dome light is the background color.

**Architecture:** `convert/environment.py` reads RenderEnvironment and picks, per kind of ray (camera, diffuse, glossy,
transmission), the first source that applies: the dome, else the background color. `desc.world` holds that; `desc.dome`
stays. `build/world.py` keeps `make_world()` for a World of one source and gets `make_split_world()` for several, joined
by the Light Path node. The pipeline makes, reports, undoes and restores it as it does the dome's World today.

**Tech Stack:** Python 3.11, bpy 4.2 to 5.2 (only in `build/` and `pipeline.py`), unittest, headless Blender.

---

## What decides the rules

- `docs/FORMAT.md` "Environment, measured" (maxdrop-zuw.4.4) corrects the One World table in three places, which the epic
  tells the owning bead to follow: under the Scanline Renderer only the diffuse rays miss the environment (a mirror and a
  refraction show it); an invisible dome leaves the refraction to the environment too; a dome's affect switch that is off
  leaves its rays to the environment.
- Over a black environment a dome keeps exactly today's World (vray_dome).
- Strength: a color `c` is `c x DOME_RADIANCE[0]` W/m2/sr (maxdrop-zuw.4.4); with Corona current `c` W/m2/sr
  (maxdrop-zuw.4.6: a white background is a pixel of 1, and a pixel unit is 1 W/m2/sr).
- Measured on Blender 5.2 before this plan (white planes under a World of four colors joined by Light Path nodes):
  Cycles gives each kind of ray its own color; with textures as sources (sampled as a light) a rough glossy surface takes
  an eighth of its light from the diffuse rays' source, all else exact, because a light sample carries no ray kind and
  takes the tree's last branch. So the diffuse source is that last branch. EEVEE evaluates one World for mirrors and
  glass: Is Glossy and Is Transmission are both 1 there.

## Files

| File | What |
|---|---|
| `maxdrop/convert/environment.py` (new) | `Environment`, `read()`, `background()`, `WorldDescription`, `world()`, the issue texts |
| `maxdrop/convert/lights/dome.py` | `WorldSource`, the base of `DomeDescription`; `label` |
| `maxdrop/convert/lights/families.py`, `ids.py`, `__init__.py` | `environment_sky` goes (read once, in `environment.py`); docs |
| `maxdrop/reader/classids.py`, `convert/texmaps/maps.py` | `SCANLINE_RENDERER` (1, 0), `CORONA_RENDERER`, with their names; texmaps takes it from there |
| `maxdrop/reader/controllers/transforms.py`, `__init__.py` | `key_count(scene, i)`: the keys of a keyframe controller |
| `maxdrop/convert/scene/walk.py`, `descriptions.py`, `__init__.py` | `desc.world` |
| `maxdrop/convert/report.py` | `world_line(wd, before)` |
| `maxdrop/build/world.py` | `make_split_world()`, the shared parts of `make_world()` |
| `maxdrop/pipeline.py` | textures per source, the World from `desc.world`, report lines |
| `tests/unit/test_environment.py` (new), `tests/blender/checks_world.py` (new) | this bead's tests |
| pins | `test_convert_scene.py` ISSUES, `test_world_fixtures.py`, `test_lights_families.py` (`environment_sky`), `test_report.py`, `smoke_import.py` FIXTURE_ISSUES, `tests/blender/suite.py` |
| docs | `docs/FORMAT.md`, `docs/SUPPORT.md`, `CHANGELOG.md` |

---

## Chunk 1: everything

### Task 1: The environment without Blender

- [ ] **Step 1:** Write `tests/unit/test_environment.py`, loading the package through `lights_support`:
  - `read()` of environment, environment_color, environment_sky: renderer ClassID, map index and class name, Use Map,
    background, ambient, tint, level equal to the oracle's `environment` block (1e-6).
  - `desc.world` per fixture: environment_color (Scanline: camera, glossy, transmission the background; diffuse none),
    environment_vray_color (all four), environment_dome (dome diffuse and glossy; background camera and transmission),
    environment (the background, with the lines for its Bitmap, ambient, tint and level), environment_vray_map (the
    background and one line), vray_dome (the dome alone, no environment line), environment_sky, lights_standard,
    daylight_vray, corona_lights, corona_environment, box_poly_standard (none; the map line only when Use Map is on).
  - every committed fixture not named above: `desc.world` is None or its only source is `desc.dome`, no issue labelled
    `environment`.
  - strengths: `DOME_RADIANCE[0]` under V-Ray and Scanline, 1.0 under Corona; the color through the swatch rule, `shown`
    only with the gamma off.
  - with synthetic `Environment` values: another renderer (as Scanline, one line naming it; no line when black); a
    visible dome over a background (dropped, one line; none when black); a dome with diffuse off, with glossy off, with
    every switch off; an empty slot with Use Map on (no line); a map with Use Map off (no line).
  - malformed (a stub scene): damaged references give no environment and one line; a reference past the objects is
    skipped with a line; an unreadable color takes 3ds Max's default with a line; a color with several keys gives its
    frame-0 value and a line; Use Map of fewer than 4 bytes counts as off.
- [ ] **Step 2:** `python -I -m unittest tests/unit/test_environment.py` -> fails: no module `convert.environment`.
- [ ] **Step 3:** Implement:

```python
# convert/lights/dome.py
class WorldSource:
    """One thing the World is lit by or shows ... (the attributes build.world.make_world reads)"""
    __slots__ = ("node", "name", "color", "radiance", "hemisphere", "rotation", "locked", "texmap", "camera",
                 "diffuse", "glossy", "texture", "shown")
    label = "the background color"      # DomeDescription: a property, "the dome light <name>"

# convert/environment.py
Environment = namedtuple("Environment", "renderer renderer_name map map_name use_map background ambient tint level")
def read(scene): ...                    # (Environment or None, issues)
def background(env, swatches): ...      # WorldSource, or None for black
class WorldDescription:                 # main, camera, diffuse, glossy, transmission
    def sources(self): ...              # each source once, main first
    def rays(self, source): ...         # the kinds of ray it feeds, in RAYS order
def world(dome, env, swatches): ...     # (WorldDescription or None, issues)
```

  The precedence in `world()`, `back` the background's source or None:

```python
if back is None:
    if dome is None: return None, issues
    pick = lambda on: dome if on else None
    return WorldDescription(dome, pick(dome.camera), pick(dome.diffuse), pick(dome.glossy), pick(dome.glossy)), issues
if dome is None:
    return WorldDescription(back, back, back if back.diffuse else None, back, back), issues
seen = dome if dome.camera else back
wd = WorldDescription(main, seen, dome if dome.diffuse else back if back.diffuse else None,
                      dome if dome.glossy else back, seen)   # main: the dome, or back when the dome feeds no ray
# back feeds no ray: one line, DROPPED % dome.label
```

- [ ] **Step 4:** `describe()` sets `desc.world`, its issues labelled `ENVIRONMENT` with the prefix `light: `; move the pins of
  `test_convert_scene.py`, `test_world_fixtures.py`, `test_lights_families.py`; plain tests pass.
- [ ] **Step 5:** `report.world_line(wd, before)`: one source that is the dome: today's text to the byte; else each source with
  its rays, `the dome light X (diffuse and glossy rays), the background color (camera and transmission rays), in place of
  Y (kept)`; one source feeding all four: no rays named. Tests in `test_report.py`.

### Task 2: The World in Blender

- [ ] **Step 1:** Write `tests/blender/checks_world.py`, wired into `suite.py`:
  - environment_vray_color: the World `Environment`, its Background color and strength (`DOME_RADIANCE[0]` x Light Strength),
    every ray on, the report's line, UserWorld kept with a fake user.
  - environment_color: diffuse rays off, camera and glossy on.
  - environment_dome: the split tree: each ray's Background reached through the Light Path outputs, by color and strength.
  - box_poly_standard: `scene.world` the same, no `World:` line.
  - a synthetic three-way World (a source each for diffuse, glossy and transmission, one with a texture and a
    hemisphere): each ray's branch.
  - undo of a finished run, a build that fails after the World, a World that cannot be built, for environment_dome.
  - two files in one run, both orders of environment_vray_color and vray_dome: the first gives the World, the second's
    source is a line.
- [ ] **Step 2:** Red check: the base tree (`git archive 89a677e`) in scratch with the new tests over it, Blender 5.2: the
  environment_vray_color check fails because `scene.world` is still UserWorld.
- [ ] **Step 3:** `build/world.py`: split `make_world()` into the nodes of one source and the output; its nodes, names, places
  and values for one source stay. `make_split_world(wd, images, strength, axis)` joins the sources:

```
Mix(Is Camera Ray, Mix(Is Glossy Ray, diffuse, Mix(Is Reflection Ray, transmission, glossy)), camera)
```

  A mix of two equal inputs is left out; a kind without a source takes its neighbor's and is switched off in
  `cycles_visibility`. In EEVEE, where glossy and reflection are 1 for every World lookup, mirrors are right and glass
  shows the mirrors' source: check it by a render on 4.2 and 5.2, then word SUPPORT.md.
- [ ] **Step 4:** `pipeline.py`: `_dome_texture(sc, texmap, color, table, index, renderer)`; a texture per source of `desc.world`;
  `_make_world(scene, wd, builder, strength, axis, state)`; the lines for an earlier file's World and a World not built, the
  dome's texts unchanged; the light colors' swatch note also when only the World uses a swatch.
- [ ] **Step 5:** `smoke_import.py` FIXTURE_ISSUES: environment 4, environment_vray_map 1, environment_sky 5, corona_lights +1,
  corona_environment 1. Blender 5.2: register, import, fixtures pass; `check_dome` and `check_dome_undo` untouched.
- [ ] **Step 6:** Commit code and tests together; the body names the pins that moved.

### Task 3: The scratch render and the documents

- [ ] **Step 1:** Scratch, Blender 5.2, Cycles: environment_vray_color imported, its objects replaced by a white diffuse
  plane, the mean of the center pixels. The file is gamma-off, so V-Ray's pixel is display-referred: compare
  `linear_to_srgb(mean)` with 70/255, 110/255, 160/255; note value and ratio for the closeout.
- [ ] **Step 2:** `docs/FORMAT.md` "Environment": the rule. `docs/SUPPORT.md`: a row for the environment, the dome's row, the
  Skylight / VRaySky row; EEVEE and the rough reflection as measured. `CHANGELOG.md`: `### Added` under Unreleased.
- [ ] **Step 3:** Commit.

### Task 4: Clean up the diff

- [ ] **Step 1:** Re-read `git diff 89a677e..HEAD` (this bead's commits) in full.
- [ ] **Step 2:** Remove narration comments, debug output, dead code, guards nobody asked for, unrelated edits.
- [ ] **Step 3:** Tick these boxes and commit, or write "clean" next to Step 2.

## Verification

Working directory: the repository root. `S`: the session's scratch folder; Blender 5.2 installed, 4.2.23 and 4.5.16
portable. Each Blender run: `BLENDER_USER_RESOURCES=$S/profile-<tag> blender --background --factory-startup
--python-exit-code 1 --python <script>`.

1. Red check: the new Blender check over the base tree fails on environment_vray_color; with the change it passes.
2. `python -I -m unittest discover tests` -> `OK`; `python -I tools/lint.py` -> `All checks passed!`.
3. `powershell -ExecutionPolicy Bypass -File build.ps1` -> `Built ...`.
4. Blender 5.2: `tests/smoke_register.py` -> `SMOKE PASSED`, `tests/smoke_import.py` -> `IMPORT PASSED`, `tests/blender/run.py` ->
   `FIXTURES PASSED`, exit 0, no `FAIL` line.
5. vray_dome: `git diff 89a677e..HEAD -- tests/blender/checks_lights.py` is empty.
6. After the review fixes: step 4 on 4.2.23, 4.5.16 and 5.2 side by side, with equal `COUNTS` lines.

**Success criteria:** every line above.
