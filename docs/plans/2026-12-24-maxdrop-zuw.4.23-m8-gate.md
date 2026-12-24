# M8 gate (1.3.0) Implementation Plan

> **For agentic workers:** Use subagents when appropriate to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Decide with numbers whether part 2 of M8 ships as 1.3.0: scenes A, B and C import as in 1.2.0 but for scene
B's sun, each World and light rule is as bright as its measured reference, the import stays within budget and nothing
provisional is left.

**Architecture:** A measurement bead. The fixtures' renders come first, as only they can force a change under `maxdrop/`,
which would void every other number; the corpus follows on the final HEAD, the timings last and alone. Expected values
are worked out from the fixture scripts and the rows of docs/FORMAT.md's "measured" sections, never from MaxDrop's own
earlier renders. Scenes, logs, images and scratch scripts stay outside the repository.

**Tech Stack:** Blender 5.2, 4.5.16 and 4.2.23 headless with isolated profiles; tools/first_open.py, tools/baseline.py;
the M2 gate's parity script; a `git archive` of v1.2.0 as the control on the same machine.

---

## How a fixture is judged (fixed before any render; the bead's Decision note)

The references are pixels of stored values; every fixture is saved with the gamma off, so its swatches reach Blender
decoded ([Scene gamma] in docs/FORMAT.md).

1. As imported, default options: the four probes (white diffuse floor, mirror, IOR 1 glass, camera) against the white
   reference row x the file's multiplier x the swatch as light. Corona's rows x 1.43 (Light Strength's default; Corona's
   unit is met at 1).
2. The same file with its swatches read as with the gamma on, against the renderer's own pixel.
3. A rule passes with both within 5 %; a reference of 0 is absolute (below 0.001).
4. What the file shows as imported against what the renderer shows is a number for each gamma-off case; one that
   docs/SUPPORT.md does not state is a miss.
5. A sky between two measured heights, a sky's color and what the camera sees of it: numbers, not judged.

## Task 1: provisional audit (no Blender)

- [x] `bd list --parent maxdrop-zuw.4 --all`: all closed but this bead and the release; no bead was cut.
- [x] Every rule of the part in docs/SUPPORT.md says measured (docs/FORMAT.md cites the bead) or "not measured" with its
      fallback; the beads after the docs sweep (.25 to .32) left nothing stale.
- [x] No provisional marker under maxdrop/, docs/, site/.

## Task 2: the fixtures against the references (Blender 5.2, Cycles)

- [x] The control: vray_dome against "VRayLight" (a hemisphere of multiplier 2 with fixture_dome.png, invisible).
- [x] Worlds: environment_color, environment_vray_color, environment_vray_map, environment_dome, environment (its images
      are not in the repository: the lost-map fallback, and once with images of one color beside a copy),
      environment_sky, lights_standard, corona_lights; environment_owner makes no World (V-Ray renders none).
- [x] Suns: daylight_vray, lights_standard, environment_sky (VRaySun by its height), corona_lights (direct),
      corona_environment (realistic under its sky's turbidity).
- [x] CoronaLights of corona_lights, one at a time, 1 m above the floor, by unit, shape, Kelvin, both sides, IES,
      directionality, texture, a scaled node.
- [x] Skies: daylight_vray and corona_environment as they are; supplementary, labeled so: moved to measured rows.
- [x] Each miss: fixed (one commit naming the rule's bead, with a red-green test) or put back to a line; Task 2 again.
      The cylinder was neither: the owner accepted it (Task 4).

## Task 3: the corpus on the final HEAD, one import at a time

- [x] tools/first_open.py on A and B (5.2, 4.5.16, 4.2.23) and C (5.2), compared key by key with the 1.2.0 gate's JSON:
      answers, counts, mean luminance, clipped share, `world`; no "World:" line in the logs.
- [x] Scene B's sun: its strength and color in 1.2.0 and now, its height, the factor against its row.
- [x] tools/baseline.py, nothing else running: A and B three times, C once, on HEAD and on v1.2.0.
- [x] Material parity: A, B, the fixtures, not lower than 1.2.0 (214 of 214, 220 of 220, every fixture).

## Task 4: the answer

- Outcome: yes, by the owner's acceptance of one miss (2026-12-24). The cylinder CoronaLight is still outside 5 % of its
  reference; a fix was tried and reverted (docs/BASELINE.md), the better version is maxdrop-em3.172.
- [x] Yes: docs/BASELINE.md "Version 1.3.0: the gate" (numbers only), the bead closed with the numbers. No: the numbers
      and the reasons in the bead's notes, the bead blocked.

### Task 5: Clean up the diff

- [x] **Step 1:** Re-read `git diff 6c5bca3..HEAD` in full.
- [x] **Step 2:** Remove what nobody asked for; check that no scene, path or user name is in it.
- [x] **Step 3:** Tick these boxes and commit.

## Verification

After the measurements, never during (repo skill build-and-test):

- `python -I -m unittest discover tests` -> OK; `python -I tools/lint.py` -> clean.
- `powershell -ExecutionPolicy Bypass -File build.ps1 -Blender <5.2>` -> the zip; `python -I tools/check_zip.py <zip>`.
- tests/smoke_register.py (SMOKE PASSED), tests/smoke_import.py (IMPORT PASSED, equal COUNTS) and tests/blender/run.py
  (FIXTURES PASSED) headless with an isolated profile on 4.2.23, 4.5.16 and 5.2, side by side.

After the owner's acceptance only documentation changes: the plain tests and lint run again, the build, Blender, corpus
and budget results recorded at 2b6635f stand, and the release bead runs the full matrix.
