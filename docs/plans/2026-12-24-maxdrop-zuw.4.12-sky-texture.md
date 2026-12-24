# Blender's Sky Texture: a compat helper and its brightness Implementation Plan (maxdrop-zuw.4.12)

> **For agentic workers:** Use subagents when appropriate to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** One tested way to make a Sky Texture node on Blender 4.2, 4.5 and 5.2, and the strength that gives a wanted
horizontal irradiance.

**Architecture:** `compat.sky_texture` (maxdrop/compat.py) makes the node from a requested model, the direction to the
sun, a turbidity and a ground albedo, and sets every value the measurement was made at. `maxdrop/build/sky.py` (new, no
bpy) holds the measured irradiance by `sky_type`, sun height, turbidity and albedo. The two are joined by the
`sky_type` identifier the helper returns; neither imports the other.

**Tech Stack:** plain Python, `bpy` shader nodes (Blender 4.2 to 5.2), unittest.

**What was measured first** (scratch scripts, headless, isolated profiles, 4.2.23, 4.5.16 and 5.2.0; the numbers go into
docs/FORMAT.md, Task 3):

- 4.2 and 4.5 render the same (2e-6). Preetham and Hosek / Wilkie agree on all three versions within 0.1 %; 5.2's Single
  Scattering is 4.x's Nishita within 0.5 %.
- Preetham and Hosek / Wilkie read `sun_direction`, `turbidity` and `ground_albedo` (Hosek alone) and ignore
  `sun_elevation` and `sun_rotation`; the physical models the other way round. `sun_rotation` 0 is +Y and 90 degrees +X:
  atan2(x, y).
- `altitude` is meters on all three, whatever the scene's unit scale.
- Preetham below turbidity 2 is not a sky (0 with the sun at the zenith at 1), and with the sun below the horizon it
  goes to 0 at turbidity 6 and up. Hosek / Wilkie does not change below 0 degrees.
- Physical model of 5.2: Single Scattering (the bead's note has the decision).
- EEVEE shows the same sky (0.1 %), never the sun's disc, and lights the floor 0.89 to 1.35 times as Cycles does.

---

### Task 1: the helper

**Files:**

- Modify: `maxdrop/compat.py` (after `ies_gain`)
- Test: `tests/unit/test_sky.py` (new), `tests/blender/checks_sky.py` (new), `tests/blender/suite.py`,
  `tests/blender/run.py` (docstring)

- [x] **Step 1: failing tests.** `tests/unit/test_sky.py` loads `maxdrop/compat.py` by path (it needs no bpy;
  `maxdrop/build/sky.py` joins in Task 2).
  - `Pick`: `compat.sky_type(wanted, available)` with the items of 4.x and of 5.2 gives (PREETHAM, HOSEK_WILKIE,
    NISHITA or SINGLE_SCATTERING) and no note; with a model taken out, the nearest and a note naming both.
  - `Node`: `compat.sky_texture` on a made-up tree whose node has only 4.x's, 5.2's or neither's density property
    (`__slots__`: setting another one raises): the values set, the sun's direction as elevation and rotation, a legacy
    sun below the horizon put on it, turbidity 1.7 and 20 used as 2 and 10 with a note (the physical skies have no
    turbidity and no albedo: ignored, no note).
  - `checks_sky.check_sky_texture` in Blender: every requested model on a World's tree: the type of this version, no
    note, each value read back, the disc off; and with the requested type taken out of the node's own items, the
    fallback accepted by the node.
- [x] **Step 2:** `python -I -m unittest discover tests -p "test_sky.py"` -> errors (no `sky_type`).
- [x] **Step 3: code.**

```python
SKY_PHYSICAL = "PHYSICAL"
SKY_TURBIDITY = (2.0, 10.0)
_SKY_NAMES = {"PREETHAM": "Preetham", "HOSEK_WILKIE": "Hosek / Wilkie", "NISHITA": "Nishita",
              "SINGLE_SCATTERING": "Single Scattering", "MULTIPLE_SCATTERING": "Multiple Scattering"}
_PHYSICAL_SKIES = ("SINGLE_SCATTERING", "NISHITA", "MULTIPLE_SCATTERING")
_SKY_ORDER = {"PREETHAM": ("PREETHAM", "HOSEK_WILKIE") + _PHYSICAL_SKIES,
              "HOSEK_WILKIE": ("HOSEK_WILKIE", "PREETHAM") + _PHYSICAL_SKIES,
              SKY_PHYSICAL: _PHYSICAL_SKIES + ("HOSEK_WILKIE", "PREETHAM")}

def sky_type(wanted, available):   # -> (sky_type, note or None)
def sky_texture(tree, wanted, sun, turbidity=2.5, albedo=0.2):   # -> (node, sky_type, [notes])
```

- [x] **Step 4:** the tests -> OK; `tests/blender/run.py` on 5.2 -> FIXTURES PASSED. Commit.

### Task 2: the strength

**Files:**

- Create: `maxdrop/build/sky.py`
- Test: `tests/unit/test_sky.py`

- [x] **Step 1: failing tests.** `Irradiance`: a value of each table at a row, halfway between two heights, two
  turbidities and two albedos, clamped past the ends, positive everywhere; every type of `compat._SKY_NAMES` has a
  table; the turbidity ends are `compat.SKY_TURBIDITY`; `strength(...) * irradiance(...)` is the wanted value.
- [x] **Step 2:** run -> errors (no module).
- [x] **Step 3: code.** The tables are written by a scratch script from the measurement's files, not typed.

```python
# W/m2 at Background strength 1, the mean of red, green and blue (as E in FORMAT.md's "Daylight, measured"), height in
# degrees
def irradiance(sky_type, height, turbidity=2.5, albedo=0.2):
def strength(sky_type, wanted, height, turbidity=2.5, albedo=0.2):   # wanted / irradiance
```

- [x] **Step 4:** the tests -> OK. Commit.
- [x] **Step 5:** scratch render on 4.2.23, 4.5.16 and 5.2: the helper's node at `strength(type, 25, height)` for each
  model at heights 45, 12 and 2 (turbidity 2.5, albedo 0.2) and, for the two with a turbidity, at 33 degrees, turbidity
  6.5, albedo 0.3: the white floor x pi, the mean of its channels, is 25 W/m2 within 2 %.

### Task 3: docs/FORMAT.md

- [x] **Step 1:** "### Blender's Sky Texture, measured" after "Daylight, measured": the setup, the node's properties per
  version, the tables per version (written by the scratch script), the sun's direction, altitude, turbidity and albedo,
  the disc, EEVEE, the rule. No CHANGELOG or SUPPORT.md line: nothing a user sees yet.
- [x] **Step 2:** commit.

### Task 4: Clean up the diff

- [ ] **Step 1:** Re-read `git diff 7c96326..HEAD` in full.
- [ ] **Step 2:** Remove narration comments, debug output, dead code, guards nobody asked for, unrelated edits.
- [ ] **Step 3:** Tick these boxes and commit.

## Verification

Working directory: the repository root. `S`: the session's scratch folder; Blender 5.2 installed, 4.2.23 and 4.5.16
portable. Each Blender run: `BLENDER_USER_RESOURCES=$S/profile-<tag> blender --background --factory-startup
--python-exit-code 1 --python <script>`.

1. Red check: `tests/unit/test_sky.py` and `tests/blender/run.py` with the new checks over a scratch export of `7c96326`
   fail on the sky; with the change they pass.
2. `python -I -m unittest discover tests` -> `OK`; `python -I tools/lint.py` -> `All checks passed!`.
3. `powershell -ExecutionPolicy Bypass -File build.ps1 -Blender <5.2>` -> `Built ...`.
4. Blender 5.2: `tests/smoke_register.py` -> `SMOKE PASSED`, `tests/smoke_import.py` -> `IMPORT PASSED`,
   `tests/blender/run.py` -> `FIXTURES PASSED`, exit 0, no `FAIL` line.
5. The scratch render of Task 2, step 5.
6. After the review fixes: steps 2, 3 and 4, the last on 4.2.23, 4.5.16 and 5.2 side by side, with equal `COUNTS` lines.

**Success criteria:** every line above.
