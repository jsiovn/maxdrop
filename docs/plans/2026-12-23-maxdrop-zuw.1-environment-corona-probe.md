# M8 probe: what a file holds as environment, and Corona's lights Implementation Plan

> **For agentic workers:** Use subagents when appropriate to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Committed fixtures `environment`, `environment_sky` and `corona_lights` (each with its oracle) that hold
V-Ray's own environment settings, RenderEnvironment's background / ambient / tint / level and Use Map, an environment
Bitmap in spherical mapping, a VRaySky with its own values and a sun node, Skylights, CoronaLights of every shape and
unit, a CoronaSun, a CoronaSky and Corona's environment and exposure settings; their ids read back through
`maxdrop/reader`; docs/FORMAT.md sections for what the fixtures show; the answer for scene B and a go / no-go table in
the bead's notes; a proposal for the M8 oracle layout bump.

**Architecture:** Max lane, no `maxdrop/` code. An own GUI 3ds Max 2020 (V-Ray 5.2, Corona 12) driven through the
3dsmax-mcp bridge on port 8765; parameter names to ids through the SDK's .NET wrapper (`IParamBlock2.IndextoID`,
`GetParamDef`), as `tools/oracle/dump_scene.ms` does for materials; `tools/maxdiff.py` on saves that change one
setting where the descriptor does not say enough. Scratch scripts and probe scenes in
`C:\maxdrop_fixtures\probe\zuw1` (outside the repository). The read-back is a scratch Python script over
`maxdrop/reader` (stub package `maxdrop_tool`, as the tools load it). Scenes A, B and C are read the same way, class
names and numbers only, output in the probe folder.

**Tech Stack:** MAXScript, 3dsmaxbatch (oracle dumps), Python 3 stdlib, maxdrop/reader, tools/maxdiff.py,
tools/sanitize_fixture.py, tools/check_fixture.py.

**Files:** the bead names `environment.ms` and `corona_lights.ms`. One script saves one file and reference 5 holds
one map, so the VRaySky (with its sun node) and the Skylights go into a third fixture, `environment_sky.ms`
(Decision, recorded in the bead's notes).

---

## Cases (adjusted after Task 1's probe)

| Fixture | Renderer | Holds |
|---|---|---|
| environment | V-Ray 5.2 | RenderEnvironment: background (40, 80, 120), ambient (10, 20, 30), tint (250, 240, 200), level 1.3, Use Map on, reference 5 a Bitmap in spherical environment mapping (bare file name). V-Ray: GI environment override on (color, multiplier, a VRayBitmap in spherical mapping), reflection / refraction environment on (colors and multipliers of their own), the secondary matte environment if V-Ray 5.2 has one. One VRayMtl box so the scene is not empty. |
| environment_sky | V-Ray 5.2 | Reference 5 a VRaySky with its own values (sun node set to a VRaySun, intensity, size, turbidity, sky model); the VRaySun with non-default values; a Skylight with its own color and multiplier, a second with "use scene environment". |
| corona_lights | Corona 12 | CoronaLight: sphere, rectangle, disk, cylinder; units default / W / lm / lx / cd as the class offers; color by RGB, by temperature, by texmap; directionality; an IES file (bare name); visibility switches (direct, reflections, refractions); CoronaSun (non-default size, intensity, color mode); reference 5 a CoronaSky; Corona renderer's environment override and exposure / tone mapping (EV, highlight compression, white balance) set to distinct values. |

## Tasks

### Task 1: Own 3ds Max and the class probe

- [ ] Start 3ds Max 2020 GUI (own PID in `C:\maxdrop_fixtures\probe\zuw1\max_pid.txt`); wait for the bridge on 8765.
- [ ] Per class (V-Ray renderer, RenderEnvironment params through MAXScript, VRaySky, VRaySun, Skylight, CoronaLight,
      CoronaSun, CoronaSky, Corona renderer and its tone mapping): ClassID, superclass, reference layout, every
      ParamBlock2 parameter's id, internal name, type and default (a scratch MAXScript writes them to a text file).
- [ ] RenderEnvironment: saves that change one setting (background, ambient, tint, level, Use Map, the map) and
      maxdiff: which reference or chunk holds which value; tell 6 and 7 apart.

### Task 2: The fixture scripts and their files

**Files:** Create `tools/fixtures/environment.ms`, `tools/fixtures/environment_sky.ms`, `tools/fixtures/corona_lights.ms`;
`tests/fixtures/<name>.max` and `.oracle.json` for each.

- [ ] Write the scripts (header as vray_dome.ms: SPDX, what the scene holds, needs V-Ray / Corona); run each in a
      fresh scene; run again: same oracle.
- [ ] Sanitize; `check_fixture.py` clean; byte scan (ASCII, UTF-16LE); under 1 MB.
- [ ] Copy into tests/fixtures, dump the oracle twice (same bytes).

### Task 3: Registration lines

**Files:** tests/unit/test_convert_scene.py, tests/blender/tables.py, tests/unit/test_materials.py,
tests/smoke_import.py, tests/unit/test_assets.py, and any other per-fixture table a failing test names (new lines at
the end only).

- [ ] Run the plain tests; add the lines each failing table names (the issue lines main gives today). Commit fixtures
      + lines.

### Task 4: Read back and the corpus (scratch, not committed)

- [ ] A scratch script reads every id of Task 1 from the committed fixtures through `maxdrop/reader`: the values the
      scripts set.
- [ ] Scenes A, B and C: reference 5, references 6 to 9, Use Map, the renderer's environment ids, any Skylight /
      VRaySky / VRaySun; answer whether scene B's file lights its windows.

### Task 5: Docs, go / no-go, oracle proposal

- [ ] docs/FORMAT.md: "Environment" after "Render settings and saved views"; Corona's lights after "Standard and
      photometric lights"; the "Open" list for what is not decoded.
- [ ] Bead notes: the scene B answer, the go / no-go table (per class: exact / approximate / no, the data it needs,
      how many beads), the oracle layout proposal, what is still open.

### Task 6: Clean up the diff

- [ ] **Step 1:** Re-read `git diff <BASE>..HEAD` in full.
- [ ] **Step 2:** Remove narration comments, debug output, dead or commented-out code, abstractions / guards / compat shims nobody asked for, and edits unrelated to this bead.
- [ ] **Step 3:** Tick these boxes and commit (`git commit -m "refactor: clean up maxdrop-zuw.1 diff"`). Nothing to remove → tick and write "clean" next to Step 2.

## Verification

Working directory `E:\www\maxdrop`; Blender paths of this machine (5.2 `E:\DiskSoftware\Blender\blender.exe`,
portable `E:\tools\blender\blender-4.2.23-windows-x64\blender.exe` and `...-4.5.16-...`).

- `python -I tools/check_fixture.py tests/fixtures/<name>.max` prints clean for the three; each under 1 MB; each
  oracle dumped twice gives the same bytes.
- `python -I -m unittest discover tests` -> OK; `python -I tools/lint.py` clean.
- Blender 5.2 before review; after review 4.2.23, 4.5.16 and 5.2 in parallel, each with its own
  `BLENDER_USER_RESOURCES` scratch folder: `tests/smoke_register.py` (SMOKE PASSED), `tests/smoke_import.py`
  (IMPORT PASSED), `tests/blender/run.py` (FIXTURES PASSED).
- The scratch read-back prints every set value; the bead's notes hold the scene B answer and the go / no-go table (no
  scene name, no path).
