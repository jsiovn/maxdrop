# V-Ray Environment and Daylight Reference Implementation Plan

> **For agentic workers:** Use subagents when appropriate to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** what V-Ray 5.2 renders for each environment source (maxdrop-zuw.4.4) and for a VRaySun and a VRaySky by the
sun's height (maxdrop-zuw.4.5), as numbers in `docs/FORMAT.md` that the World and sun beads can cite.

**Architecture:** one MAXScript probe library and one script per session in a scratch folder outside the repository;
`docs/FORMAT.md` gets two new subsections, one commit per bead. No code under `maxdrop/` changes: maxdrop-zuw.4.8 to
maxdrop-zuw.4.11, maxdrop-zuw.4.13 and maxdrop-zuw.4.14 are all open, there is no rule to wire a number into.

**Tech Stack:** MAXScript, 3ds Max 2020 with V-Ray 5.2 (`3dsmaxbatch`, sessions of this cycle only, one at a time; the
GUI 3ds Max is not used), Python for the test images and the fits.

Base commit of both beads: `02eed08`.

There is no code to write a failing test for. The check that stands in: a control render with a known answer at the
start of every session, and a second sample count and image size for rows that decide a rule.

## Known before Task 1 (a probe session, 2026-12-24)

- The control passed: a white dome of multiplier 1 gives the floor 0.99977 with brute force GI. A render of the setup
  takes about 0.3 s, a session about 25 s to start.

## Setup of every row, unless it says otherwise

Millimeters, 3ds Max's gamma off, V-Ray linear color mapping, gamma 1, clamp off, no default lights, image filter off,
bucket sampler; GI on, primary brute force, no secondary engine; a white VRayMtl floor 20 m square; a Targetcamera
0.9 m above it, FOV 60 degrees; a 64 x 64 float bitmap, the mean of the 8 x 8 center pixels, `getPixels ...
linear:true`. Beside the floor, 60 m apart: a mirror (VRayMtl, reflection 255, no Fresnel), a refracting patch of IOR 1,
and a camera straight up at the sky (these three with FOV 5 degrees: the 8 x 8 pixels are 0.6 degrees wide). A row of
Task 3 logs the floor, the sky pixel and the mirror, and the refraction too where an override may tell them apart.
Every row starts from a black background, an empty map slot, Use Map off, the overrides off and no light but its own.
Each session logs the gamma and unit settings it found and restores them.

## Order

The minimums first: Task 1 (the sun's control and its table by height), then Task 3 steps 1 to 4. A row not reached
is listed as not measured.

---

## Part A: maxdrop-zuw.4.5

### Task 1: The sun by its height

- [ ] **Step 1:** Control: a VRaySun of multiplier 1 at the zenith gives the floor 68.5 within 1 %, in the GI state the
      rows use. Log every default of the sun and the sky.
- [ ] **Step 2:** The sun alone at 90, 60, 45, 30, 20, 10, 5, 2, 0 and -5 degrees: the floor's red, green, blue, then
      the floor itself turned to face the sun (the floor divided by the sine is ill-conditioned near the horizon; a
      second patch would shade or light the first). Nothing else in the scene.
- [ ] **Step 3:** The heights 45 and 5 again at another sample count and image size, and from another azimuth.
- [ ] **Step 4:** Turbidity (four values), ozone (three), water vapour, the sky model (0 to 4), at 45 and 10 degrees;
      at 45: size multiplier; intensity multiplier 0.04, 1, 2; at 45 and 10: the filter color under color modes 0, 1, 2.
      Turbidity and ozone again under the models that use them.

### Task 2: The sky by its sun's height

- [ ] **Step 1:** Isolation: does a sky follow a sun that is switched off, one of multiplier 0, an invisible one, one
      that affects neither diffuse nor specular: each at 45 and 10 degrees, against (sun + sky) - sun, so that a sky
      falling back to a default sun does not look like one that follows.
- [ ] **Step 2:** The sky alone at the heights of Task 1 for the default model; models 0 to 4 at 60, 30 and 10 degrees:
      the floor, the sky pixel straight up and 5 degrees above the horizon (toward, across and away from the sun), the sun's disc hidden (a row says what
      hiding it changes).
- [ ] **Step 3:** The sky's own intensity multiplier, turbidity with a manual sun node, and the sun's own against them.
- [ ] **Step 4:** Which sun: a manual sun node against the scene's sun; two suns in both creation orders; no sun.
- [ ] **Step 5:** Two rows again at another sample count and image size.
- [ ] **Step 6:** `docs/FORMAT.md` "Daylight, measured": setup, defaults, tables, the sun's strength and color by height
      as a table to interpolate, relative to the zenith; a sentence on how far turbidity and the model move it; the
      sky's irradiance by height per model; what was not measured. Commit
      (`Bead: maxdrop-zuw.4.5`).

## Part B: maxdrop-zuw.4.4

### Task 3: The environment, source by source

A color of its own per source, so that adding and replacing show in the channels.

- [ ] **Step 1:** Control: the white dome, 1.00018 within 1 %.
- [ ] **Step 2:** The background: white, grey, a color; Use Map off, and on over an empty slot.
- [ ] **Step 3:** The map: a constant image; `fixture_dome.png` seen by cameras toward +X, -X, +Y, -Y at 20 degrees above
      and below the horizon, U offset 0 and 0.15; Use Map off with the map present; output amount 0.5 and 2; on a
      Bitmap and a VRayBitmap.
- [ ] **Step 4:** V-Ray's overrides over a colored background, one at a time and all four: the GI color x multiplier, its
      map, its map switched off; reflection / refraction; refraction; secondary matte (with a matte object seen in the
      mirror, or it proves nothing).
- [ ] **Step 5:** A Skylight (its color set explicitly) over a black and a colored background; multiplier; use scene
      environment; a map at 70 %; two Skylights. The Scanline Renderer with a Standard floor: a white background alone,
      and with a Skylight.
- [ ] **Step 6:** A visible and an invisible dome over a colored background; a dome that does not affect diffuse; the GI
      override with a dome, with a Skylight, and a Skylight with a dome.
- [ ] **Step 7:** Ambient, tint and level, each alone, over the environment only, an Omni and a VRayLight.
- [ ] **Step 8:** Gamma 2.2 against off: a grey swatch, a mid-grey 8-bit PNG written by Python (loaded anew
      after the gamma changes).
- [ ] **Step 9:** Two rows again at another sample count and image size, and with V-Ray's default GI engines.
- [ ] **Step 10:** `docs/FORMAT.md` "Environment, measured": setup, every table, one sentence per row of the One World
      table (the rule that renders the same floor in Cycles, or where V-Ray does otherwise), what was not measured.
      Commit (`Bead: maxdrop-zuw.4.4`).

### Task 4: Clean up the diff

- [ ] **Step 1:** Re-read `git diff 02eed08..HEAD` in full; every number against the result files.
- [ ] **Step 2:** Remove what is not of these beads; no local path, user or asset name.
- [ ] **Step 3:** Tick these boxes and commit, or write "clean" next to Step 2.

## Verification

Working directory: the repository root.

1. Each result file starts with a control row within 1 % and ends with `done`, without an `ERROR` line.
2. Every number of the new tables is in a result file of this cycle; the repeated rows agree within 1 %.
3. `python -I -m unittest discover tests` -> `OK`; `python -I tools/lint.py` -> `All checks passed!`.
4. `git diff --name-only 02eed08..HEAD`: `docs/FORMAT.md` and this plan only, so no Blender run (the bead contracts: a
   docs-only diff needs none). If code changes after all: the Blender runs of `build-and-test`.

**Success criteria:** every line above; each row of both beads' Scope has its value or is listed as not measured.
