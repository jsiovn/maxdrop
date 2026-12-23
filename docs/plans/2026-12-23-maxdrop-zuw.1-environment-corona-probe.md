# M8 probe: what a file holds as environment, and Corona's lights Implementation Plan

> **For agentic workers:** Use subagents when appropriate to implement this plan. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** Committed fixtures `environment`, `environment_sky` and `corona_lights` (each with its script and oracle)
that hold V-Ray's own environment settings, RenderEnvironment's background / ambient / tint / level and its Use Map
switch (on with a map in one file, off with a map in another), an environment Bitmap in spherical mapping, a VRaySky
with its own values and a sun node, Skylights, CoronaLights of every shape and unit, a CoronaSun, a CoronaSky and
Corona's environment and exposure settings; every id read back through `maxdrop/reader` and compared with what 3ds
Max reports for the committed file; docs/FORMAT.md sections for what the fixtures show; in the bead's notes the
answer for scene B, the go / no-go table and the proposal for the one oracle layout bump M8 needs.

**Architecture:** Max lane, no `maxdrop/` code. The 3ds Max 2020 the owner started (V-Ray 5.2, Corona 12; it holds
the 3dsmax-mcp bridge on port 8765) is driven through the bridge, on the owner's word in the bead's notes
(2026-12-23): this session starts no 3ds Max and no 3dsmaxbatch, closes none and leaves that one running. Parameter
names become ids through the SDK's .NET wrapper (`IParamBlock2.IndextoID`, `GetParamDef`), as
`tools/oracle/dump_scene.ms` does for materials: a scratch dumper prints an object's ClassID, references and every
block parameter. `tools/maxdiff.py` on saves that change one setting finds what no block holds
(RenderEnvironment's controllers and its chunk `0x0120`). Each committed file is read back twice: by the dumper in
3ds Max after loading it again (the reference: the oracle of layout 14 holds no light, environment or renderer
parameter) and by a scratch Python script over `maxdrop/reader` (stub package `maxdrop_tool` whose path is
`maxdrop/`, as the tools load it); the two are compared id by id. Scenes A, B and C are read by the same Python
script, class names and numbers only. Scratch scripts, probe scenes and every output live in
`C:\maxdrop_fixtures\probe\zuw1` (outside the repository).

**Tech Stack:** MAXScript through the 3dsmax-mcp bridge (the oracle dumps too), Python 3 stdlib, maxdrop/reader,
tools/maxdiff.py, tools/sanitize_fixture.py, tools/check_fixture.py.

**Files:**

- Create: `tools/fixtures/environment.ms`, `tools/fixtures/environment_sky.ms`, `tools/fixtures/corona_lights.ms`;
  for each `tests/fixtures/<name>.max` and `tests/fixtures/<name>.oracle.json`.
- Modify, new lines at the end of a table only: `tests/unit/test_convert_scene.py` (`UV_LAYERS`, `PLACEHOLDERS`,
  `ISSUES`), `tests/blender/tables.py` (`UV_LAYERS`, `STOCK_LIGHTS`, `STOCK_COLORS`, `STOCK_SHADOWS`),
  `tests/unit/test_materials.py` (`FLOORS`), `tests/smoke_import.py` (`FIXTURE_ISSUES`, `FIXTURE_PLACEHOLDERS`),
  `tests/unit/test_assets.py` (`DOME_ASSETS`, `LIGHT_ASSETS`), `tests/unit/test_metadata.py` (`SUMMARY_MAPS`),
  `tests/unit/test_scene.py` (the `flags` and `heads` tables of `test_flags_and_pair_heads`), and any other
  per-fixture table a failing test names.
- Modify, the one edit that is not a table line (Decision 2): `tests/unit/test_metadata.py`.
- Modify: `docs/FORMAT.md`.

**Decisions** (each goes into the bead's notes at closeout). Decisions 1 and 2 widen the bead's Files: the owner
did so in the bead's notes on 2026-12-23. Decision 3 is an open point: the owner has not ruled on it, and its
reading stands until then.

1. *Three fixtures, not the two the bead's Files name.* The bead's own Scope asks for the Bitmap "in one file" and
   the VRaySky "in another": a file has one environment slot (reference 5). `lights_standard` cannot take the new
   cases (a fixture is never re-authored), and a script saves one scene (`saved_as.ms` saves one scene in three
   formats). So `environment_sky.ms` is a third script. It stays on the default renderer, as `lights_standard`
   does: only `environment` needs V-Ray current, and the pair tells what the V-Ray renderer adds from what the
   environment slot holds.
2. *`tests/unit/test_metadata.py` pins "Scanline Renderer" for every fixture* (`test_against_the_oracle`). The two
   fixtures saved under another renderer fail it, and that line is no table. The edit, and no other: a table
   `RENDERERS` (file name to the summary's renderer name, beside `SUMMARY_MAPS`) and
   `RENDERERS.get(os.path.basename(path), "Scanline Renderer")` in the assertion.
3. *No sidecar (open: the owner may overrule this reading).* The bead's sidecar bullet is for a proof whose
   reference the oracle lacks. Nothing here proves a conversion and no committed test reads a parameter value: the
   reference of the read-back is 3ds Max's own dump of the loaded file (scratch), the facts go into docs/FORMAT.md,
   and the committed reference for M8's code is the oracle layout this bead proposes. A sidecar now would fix that
   layout before it is decided.
4. *Debt found on the way* is a bead under `maxdrop-zuw` (P4, label `tech-debt`), on the owner's word of
   2026-12-23, not under `maxdrop-em3` as the bead's note still says; what fits into this bead is fixed in it.
5. *Added in execution:* a class whose owner-held reference `owner_slots.py` lacks stays out of the committed
   fixtures (`tests/unit/test_pblock.py` OwnerSlotsOnFixtures fails on it, and no table line fixes that): the
   environment fixture empties V-Ray's image filter, environment_sky's third Skylight has no map. The reader gap is
   maxdrop-zuw.2. The Skylight's DOME_ASSETS line of Task 3 goes with its map; Task 1's dry run found the first case,
   Task 3 the second.

---

## Cases (adjusted after Task 1's probe)

*As built (differs from the table below):* FixtureSkyLightMap holds no map (Decision 5, so no `fixture_sky_light.png`
DOME_ASSETS line); the Corona operators set are simple exposure, white balance, contrast, saturation and green-magenta
tint, the default chain (no highlight compression: that operator is not in the default stack, and a changed chain is
in FORMAT.md's Open list).

Every fixture: gamma off; system unit millimeters, set and restored by the script as `units_cm.ms` does and named
in its header; the renderer set by the script itself (the three scripts run in one session; `environment_sky.ms`
assigns `Default_Scanline_Renderer()` as vray_dome.ms does); one Editable Poly box of 20 with mapping coordinates
and one material (a mesh with a material must arrive: `tests/smoke_import.py`); no camera
(`tests/unit/test_cameras.py` pins the fixtures that hold one); node and map names with the fixture's own prefix
(the light tables of `tests/blender/tables.py` and the flags table of `tests/unit/test_scene.py` are keyed by node
name across all fixtures); every bitmap a bare file name that does not exist. A value is set after the mode it
depends on (the unit before the intensity, the color mode before the color) and read back by the script.

The property names are the ones `showClass` lists in 3ds Max 2020 with V-Ray 5.2 and Corona 12 (looked up on
2026-12-23). What an integer stands for (a CoronaLight's `shape`, `intensityUnits` and `colorMode`, a `sky_model`,
`skyModel`, `sunSelectionMode`, `bg_source`) is not known yet: Tasks 1 and 5 find it.

### environment (V-Ray 5.2 the current renderer)

| Node or setting | Holds |
|---|---|
| RenderEnvironment (3ds Max's globals) | `backgroundColor` (40, 80, 120), `ambientColor` (10, 20, 30), `lightTintColor` (250, 240, 200), `lightLevel` 1.3 |
| Environment map | `environmentMap` a Bitmaptexture `FixtureEnvBitmap`, file `fixture_env.png`, `coords.mappingType = 1` (environment) and `coords.mapping = 0` (spherical, by 3ds Max's reference: Task 1 confirms in the rollout); `useEnvironmentMap = true` |
| V-Ray GI environment | `environment_gi_on` true, `environment_gi_color` (60, 110, 200), `environment_gi_color_multiplier` 1.7, `environment_gi_map` a VRayBitmap `FixtureEnvGIMap` (`HDRIMapName:"fixture_env_gi.png" mapType:2`, as vray_dome.ms), `environment_gi_map_on` true |
| V-Ray reflection / refraction environment | `environment_rr_on` true, `environment_rr_color` (200, 150, 100), `environment_rr_color_multiplier` 0.6, no map |
| V-Ray refraction environment | `environment_refract_on` true, `environment_refract_color` (20, 200, 90), `environment_refract_color_multiplier` 2.2, no map |
| V-Ray secondary matte environment | `environment_secondaryMatte_on` true, `environment_secondaryMatte_color` (120, 40, 160), `environment_secondaryMatte_color_multiplier` 0.9, no map |
| FixtureEnvBox | the box, a default VRayMtl `FixtureEnvMtl` |

### environment_sky (the default renderer; V-Ray installed)

| Node or setting | Holds |
|---|---|
| Environment map | `environmentMap` the VRaySky `FixtureSkyMap`; `useEnvironmentMap = false`: a map at reference 5 with Use Map off (`environment` has a map with it on, `lights_standard` a default VRaySky with it on), which tells `0x0120` from "reference 5 is set". Background, ambient, tint and level at their defaults |
| FixtureSkyMap (VRaySky) | `manual_sun_node` true, `sun_node` the node FixtureSkySun, `sun_turbidity` 5.0, `sun_ozone` 0.2, `sun_water` 3.0, `sun_intensity_multiplier` 0.03, `sun_size_multiplier` 1.5, `sun_filter_color` (255, 220, 180), `sun_invisible` true, a `sky_model` that is not the default, `indirect_horiz_illum` 30000, `ground_albedo` (60, 50, 40), `blend_angle` 4.0, `horizon_offset` 2.0 |
| FixtureSkySun, FixtureSkySun.Target | a VRaySun aimed at its target, made as lights_standard.ms makes StdSun, with values that are neither StdSun's nor the sky's: `turbidity` 4.0, `ozone` 0.5, `water_vapour` 1.0, `intensity_multiplier` 0.8, `size_multiplier` 2.0, `filter_color` (255, 240, 210), `ground_albedo` (90, 80, 70), `indirect_horiz_illum` 20000, `blend_angle` 6.0, `horizon_offset` 1.0; `color_mode` and `sky_model` stay the default (the power rule of docs/FORMAT.md was measured with them) |
| FixtureSkyLight (Skylight) | `sky_mode` sky color (1, the default; 0 is "use scene environment", by 3ds Max's reference: Task 1 confirms), `color` (200, 220, 255), `multiplier` 1.5, `baseObject.castShadows` on (the node's `castShadows` is its render flag), `rays_per_sample` 12, `ray_bias` 0.01 |
| FixtureSkyLightEnv (Skylight) | `sky_mode` use scene environment, `multiplier` 0.8, `on = false` |
| FixtureSkyLightMap (Skylight) | `sky_color_map` a Bitmaptexture, file `fixture_sky_light.png`, in spherical environment mapping; `sky_color_map_amt` 60, `sky_color_map_on` true |
| FixtureSkyBox | the box, a Standard material |

### corona_lights (Corona 12 the current renderer)

| Node or setting | Holds |
|---|---|
| FixtureCrnSphere, FixtureCrnRect, FixtureCrnDisk, FixtureCrnCyl (CoronaLight) | one per value of `shape`, sizes of their own in `width` (the radius of a round shape) and `height`, the default unit, an `intensity` and a `color` each |
| FixtureCrnUnit1, FixtureCrnUnit2, ... | rectangles of one size, one per value `intensityUnits` offers besides the default; the intensity set after the unit |
| FixtureCrnKelvin | `colorMode` temperature, `blackbodyTemp` 3200 |
| FixtureCrnTex | `texmap` a Checker (it names no file), with the `colorMode` that uses it (a CoronaLight has no switch for its map) |
| FixtureCrnDir | `directionality` 0.7 |
| FixtureCrnIes | `iesOn` true, `iesFile` the bare name `fixture_crn.ies` |
| FixtureCrnHidden | `visibleDirectly`, `visibleRefl`, `visibleRefr`, `visibleCaustics` and `occludeOtherLights` off |
| FixtureCrnTwoSided | a rectangle, `twosidedEmission` on |
| FixtureCrnOff | `on = false` |
| FixtureCrnTargeted | `targeted` on; its target node, if the class makes one, named `FixtureCrnTargeted.Target` |
| FixtureCrnInst | an instance of FixtureCrnSphere, moved |
| FixtureCrnTurned | a rectangle turned by eulerAngles 20 -10 30 and scaled [2, 1, 1] |
| FixtureCrnSun (CoronaSun) | turned toward the origin (`targeted` as the class offers it), `intensity` 0.5, `sizeMultiplier` 2.0, a `colorMode` that is not the default with its `colorDirect` or `blackbodyTemperature`, `visibleRefl` off |
| Environment map | `environmentMap` a CoronaSky `FixtureCrnSky`: `intensityMultiplier` 0.8, `turbidity` 3.0, `groundColor` (70, 60, 50), `horizonBlur` 0.2, `altitude` 500, a `skyModel` that is not the default, `selectedSun` the node FixtureCrnSun with the `sunSelectionMode` that uses it; `useEnvironmentMap = true` |
| Corona's environment (the renderer) | `bg_source` the value that makes Corona use its own environment, `bg_color` (30, 60, 90); `bg_overrideDirect`, `bg_overrideReflect` and `bg_overrideRefract` on with `bg_colorDirect` (90, 30, 60), `bg_colorReflect` (60, 90, 30), `bg_colorRefract` (10, 70, 130); a Checker in `bg_texmapReflect` with `bg_texmapUseReflect` on |
| Corona's exposure and tone mapping (the renderer) | `colorMap_enabled` true; `colorMap_iso` 200, `colorMap_fStop` 5.6, `colorMap_shutterSpeed` 60; on the operators the chain of `colorMap_pipeline` holds in a default scene (see "Classes"): `colorMappingOperator_simpleExposure` 1.5 (SimpleExposureOperatorPlugin), `colorMappingOperator_highlightCompression` 3.0 (ReinhardOperatorPlugin or FilmicOperatorPlugin), `colorMappingOperator_colorTemperature` 5000 (WhiteBalanceOperatorPlugin), `colorMappingOperator_contrast` 2.0 (ContrastOperatorPlugin). An operator the chain lacks is added only if Task 5 shows that a chain changed by script survives save and load |
| FixtureCrnBox | the box, a default CoronaPhysicalMtl |

## Classes (as `showClass` prints them; the superclass ids as `maxdrop/reader` gives them)

| Class | Superclass | ClassID |
|---|---|---|
| `V_Ray_5__update_2_1` | renderer (0xF00) | (0x73BAB286, 0x77F8FD0C) |
| `Corona` | renderer (0xF00) | (0x62A85DCC, 0x523C3604) |
| `VRaySky` | texture map (0xC10) | (0x48480B4E, 0x62FF5A90) |
| `VRayBitmap` | texture map (0xC10) | (0x6769144B, 0x02C1017D) |
| `CoronaSky` | texture map (0xC10) | (0x59577962, 0x4CAB7AC1) |
| `VRaySun` | light (0x30) | (0x732C0383, 0x7D993776) |
| `Skylight` | light (0x30) | (0x7BF61478, 0x522E4705) |
| `CoronaLight` | light (0x30) | (0x423045E5, 0x294C5879) |
| `CoronaSun` | light (0x30) | (0x7C3A3C80, 0x09CF576F) |
| `SimpleExposureOperatorPlugin` | reference target | (0xD074A0D6, 0x21915CE9) |
| `PhotographicExposureOperatorPlugin` | reference target | (0x337EB141, 0x84C88698) |
| `WhiteBalanceOperatorPlugin` | reference target | (0x1443746E, 0xE4B5F51B) |
| `ContrastOperatorPlugin` | reference target | (0x04007749, 0x6FEBC975) |
| `ReinhardOperatorPlugin` | reference target | (0xE277C2BD, 0x271FF804) |
| `FilmicOperatorPlugin` | reference target | (0x4E729964, 0x396F15E3) |
| `AcesOtOperatorPlugin` | reference target | (0x2E5F31EB, 0x403B3C5F) |

- Corona's tone mapping: the renderer's `colorMap_pipeline` is one operator object (an AcesOtOperatorPlugin in an
  earlier probe scene). Every operator has `colorMappingOperator_nextOperator` (its alias ends in "predecessor"),
  `colorMappingOperator_id` and `colorMappingOperator_enabled`. Task 5 confirms which end of the chain the renderer
  holds, how the chain ends (an IdentityOperatorPlugin has only the link and the id), and whether the
  PhotographicExposureOperatorPlugin, which has no value of its own, reads the renderer's `colorMap_iso`,
  `colorMap_fStop` and `colorMap_shutterSpeed` (their aliases start with "camera"). Corona 12's renderer has no
  `colorMap_simpleExposure` and no `colorMap_highlightCompression`. Other operator classes 3ds Max lists (each
  `...OperatorPlugin`): GreenMagentaTint, Saturation, Tint, Identity, AdvancedFilmic, ToneCurve, Curves, Lut,
  Vignette, LiftGammaGain, AcesOtOperator2, AcesRrt, LinearToSrgb, SrgbToLinear, GammaCorrection.
- The Corona renderer's other environment properties: `bg_texmap`, `bg_texmapUseMain`, `bg_texmapDirect`,
  `bg_texmapUseDirect`, `bg_texmapRefract`, `bg_texmapUseRefract`, `bg_mapCount`, `bg_colorList`, `bg_texmapList`,
  `bg_exclude`, `bg_includeMode`, `lights_enviroDistance`, `lights_enviroSolver`, `lights_enviroAccurateSampling`,
  `colormap_additionalGamma`, `colorSpace`.
- A CoronaSky stores a string, `autoSelectedSunName` (a node name: keep the names neutral).
- Seen in earlier probe scenes (confirm on the fixtures): RenderEnvironment's reference 0 is the current renderer
  (1, 2 and 12 stay the Scanline Renderer); the V-Ray renderer's references 3 to 23 and 26 to 29 are 25 blocks
  (block ids 1 to 25), reference 1 its image filter; the Corona renderer has one reference, a block (id 0) with 243
  stored parameters, so its tone-mapping operators hang off parameters; `metadata.read` names the renderers
  "V-Ray 5, update 2.1" and "Corona 12".

## Scratch tools (probe folder, not committed)

`dump_blocks.ms`, after `tools/oracle/dump_scene.ms` (`animOf`, `blocksOf`, `pb2Json`, `pbValue`, `classPair`):

```maxscript
fn animOf v = (dotNetClass "Autodesk.Max.GlobalInterface").Instance.Animatable.GetAnimByHandle \
	(dotNetObject "System.UIntPtr" (getHandleByAnim v))
fn hex8 n = formattedPrint n format:"08x"
fn dumpObject label obj f =
(
	local a = animOf obj
	format "% % (0x%, 0x%) superclass 0x% references %\n" label (classOf obj) (hex8 a.ClassID.PartA) \
		(hex8 a.ClassID.PartB) (hex8 a.SuperClassID.value__) a.NumRefs to:f
	for r = 0 to a.NumRefs - 1 do
	(
		local t = a.GetReference r
		if t == undefined do continue
		if (try (t.SuperClassID.value__) catch 0) != 0x82 then
			format "  reference % (0x%, 0x%) superclass 0x%\n" r (hex8 t.ClassID.PartA) (hex8 t.ClassID.PartB) \
				(hex8 t.SuperClassID.value__) to:f
		else
		(
			format "  reference % block % parameters %\n" r t.Id t.NumParams to:f
			for i = 0 to t.NumParams - 1 do
			(
				local id = t.IndextoID i
				local d = t.GetParamDef id
				local v = try (getProperty obj (d.IntName as name)) catch "?"
				format "    % % type % flags % = %\n" id d.IntName d.Type.value__ d.Flags v to:f
			)
		)
	)
)
```

- `getProperty` gives MAXScript's value (a color 0 to 255, an angle in degrees). The file holds the stored one: print
  it too, with the typed getter of the parameter's type at time 0, as `pbValue` picks it (`GetFloat`, `GetInt`,
  `GetColor`, `GetStr`, ...). The Python side is compared with the stored value.
- Objects to dump: `renderers.current`, `environmentMap`, each light node's `baseObject`, each operator of Corona's
  `colorMap_pipeline` (follow `colorMappingOperator_nextOperator` to its end); before them the six globals of
  RenderEnvironment (`backgroundColor`, `ambientColor`, `lightTintColor`, `lightLevel`, `useEnvironmentMap`,
  `environmentMap`).

`readback.py`: `cfb.CompoundFile(path)`, `scene.Scene.from_file(cf)`; `sc.entry(i)` (`.name`, `.superclass`,
`.class_id`), `sc.refs(i)` (slot to index), `sc.chunk(i)` (`.first(0x0120)`, `.unpack`);
`pblock.ParamBlock2.from_chunk(sc.chunk(b), sc.refs(b), sc.refs(owner), len(sc), (owner.superclass, owner.class_id))`
with `.block_id`, `.ids()`, `.param(id).type`, `.value(id)`; `controllers.parameter_value` for the Bezier Colors and
the Bezier Float at references 6 to 9; `classids.SC_RENDER_ENVIRONMENT` and `classids.RENDER_ENVIRONMENT`;
`metadata.read(cf)["renderer"]`. A parameter whose value is a `pblock.Reference` is followed to its object: the
VRaySky's sun node, the environment maps of the renderers, Corona's `colorMap_pipeline` and each operator's
`colorMappingOperator_nextOperator`. It prints one line per parameter and the number of mismatches (0 to pass).

## The steps of a fixture (Tasks 2, 3 and 5)

a. Write `tools/fixtures/<name>.ms`: the header as vray_dome.ms (the SPDX lines; what the scene holds, value by
   value; the plug-in and the renderer it needs; the "Authored for MaxDrop's tests" lines), `resetMaxFile #noPrompt`
   first, then the renderer, `makeDir @"C:\maxdrop_fixtures" all:true` and
   `saveMaxFile @"C:\maxdrop_fixtures\<name>.max" quiet:true` last. Its result string names the renderer's class and
   the six globals of RenderEnvironment. A value 3ds Max changed on the way (read back by the script) is a finding.
b. Run it in the owner's 3ds Max, through the bridge. The dumper on the live scene: `ids_<name>_live.txt`.
c. A copy in the probe folder: `python -I tools/sanitize_fixture.py`, then `python -I tools/check_fixture.py` prints
   clean; the strings of the renderer's blocks hold no path (Task 1's gate); under 1 MB.
d. The sanitized file becomes `tests/fixtures/<name>.max`. Dump its oracle twice into two files (`fileIn` of
   `tools/oracle/dump_scene.ms`, then `MaxDropOracle.dumpFile`: two bridge calls): the same bytes; one becomes
   `tests/fixtures/<name>.oracle.json`. A second run of the script gives the same oracle.
e. Load the committed file in 3ds Max; the dumper again: `ids_<name>_file.txt`, the reference of the read-back.
f. `python -I -m unittest discover tests`: add the line each failing table names, at its end, nothing else. A
   failure that is no missing table line (other than Decision 2's): stop before more is authored (the bead's
   Escalate). Then on Blender 5.2: `tests/smoke_import.py` and `tests/blender/run.py`.
g. Commit the script, the file, its oracle and its lines: one commit per fixture, `Bead: maxdrop-zuw.1` in the body.

## Tasks

### Task 1: The owner's 3ds Max, the gate and the class probe

- [x] The 3ds Max the owner started is running and holds the bridge on 8765 (`Get-Process 3dsmax`: one process,
      its id noted in `C:\maxdrop_fixtures\probe\zuw1\max_pid.txt` to compare at the end). It is used as it is:
      this session starts no 3ds Max and no 3dsmaxbatch beside it (the bead: one 3ds Max at a time), restarts and
      closes none, and leaves it running at every stop (done, time box, Escalate). No 3ds Max running, or no answer
      on 8765: stop and report (the bead's Escalate); do not start one.
- [x] Before the first `resetMaxFile`: the open scene is the empty untitled one (`objects.count == 0`,
      `maxFileName == ""`); anything else is the owner's work: stop and ask. Note the session's gamma mode
      (`IDisplayGamma.colorCorrectionMode`) and system unit, then gamma off (`#none`).
- [x] Gate, before anything is authored (privacy and size). For V-Ray and for Corona: a reset scene with one box,
      the renderer made current, saved as `gate_vray.max` / `gate_corona.max`; a copy sanitized; `check_fixture.py`
      prints clean; the size leaves room under 1 MB (1,048,576; the committed fixtures are 552,960 to 1,003,520
      bytes; earlier probe scenes with many materials were 1,011,712 with V-Ray current, 966,656 with Corona); the
      dumper's list of the renderer's string and file-name parameters that are not empty (types 8 and 9, and their
      array forms, the type + 0x800) holds no path, user name or machine name (V-Ray's blocks store 23 such
      parameters, Corona's 12; `check_fixture.py` does not search for this machine's user name, which is too short:
      read the list). A value that fails is set to "" by the fixture script before its save; one that cannot be
      blanked: stop (Escalate).
- [x] Dry run of the tests on the gate files: the two sanitized saves and their oracles copied into
      `tests/fixtures/` (not committed), `python -I -m unittest discover tests`, then removed again
      (`git status` clean). Every failure must be a missing table line or Decision 2's assertion; another one (a
      second assumption like the renderer's name) is an Escalate before anything is authored.
- [x] A dialog in 3ds Max that holds the bridge (making a renderer current may open one): report it and wait, the
      owner answers it in the window; no process is stopped and nothing is run beside it.
- [x] The dumper on a default instance of the V-Ray renderer, VRaySky, VRaySun, VRayBitmap, Skylight and a
      Bitmaptexture: `ids_<class>.txt` (ClassID, superclass, references, block ids, every parameter with its
      default). What each value of `sky_model`, `color_mode`, `sky_mode`, a VRayBitmap's `mapType` and a
      Bitmaptexture's `coords.mapping` stands for (set it, read the rollout).
- [x] RenderEnvironment, one setting per save: `e_base.max`, a second save `e_base2.max`, then background only,
      ambient only, tint only, level only, a map with Use Map on, a map with Use Map off, Use Map on without a map;
      `python -I tools/maxdiff.py e_base.max e_base2.max e_<setting>.max`: which of the references 6, 7, 8 and 9
      holds which value, what `0x0120` is in each, where the map sits.
- [x] Append the facts (ClassIDs, reference layouts, block ids) to the bead's notes as they are found
      (`bd update maxdrop-zuw.1 --append-notes`, never `--notes`).

### Task 2: Fixture `environment` (V-Ray current)

**Files:** Create `tools/fixtures/environment.ms`, `tests/fixtures/environment.max`, `.oracle.json`; the lines below.

- [x] Steps a to g.
- [x] Lines to expect (pin what main gives): `RENDERERS` (Decision 2) `"environment.max": "V-Ray 5, update 2.1"`;
      `SUMMARY_MAPS` (3ds Max counts the environment map among the summary's materials; the failing assertion says
      whether the override's map counts too); `DOME_ASSETS` (files no material names), sorted:
      `("Bitmap", "fixture_env.png")`, `("Bitmap", "fixture_env_gi.png")`; `FLOORS` (the count the test reports for
      a default VRayMtl); `UV_LAYERS` in both files. No issue line is expected: a Bitmap at reference 5 raises none
      today.

### Task 3: Fixture `environment_sky` (default renderer)

**Files:** Create `tools/fixtures/environment_sky.ms`, `tests/fixtures/environment_sky.max`, `.oracle.json`; the
lines below.

- [x] Steps a to g.
- [x] Lines to expect: `ISSUES` (the lines `lights_standard` has for its VRaySky, its Skylight, once per Skylight
      that raises it, and its VRaySun) and their count in `FIXTURE_ISSUES`; `STOCK_LIGHTS`
      `"FixtureSkySun": ('SUN', 0.0, 0.0, 146.4 x its intensity multiplier)`, its filter color in `STOCK_COLORS`,
      its name in `STOCK_SHADOWS` (as StdSun); the `flags` table `"FixtureSkySun.Target": 0x4800`; `SUMMARY_MAPS`;
      `DOME_ASSETS` `("Bitmap", "fixture_sky_light.png")`; `FLOORS`; `UV_LAYERS` in both files.

### Task 4: Read back the environment, and the corpus (scratch, not committed)

- [x] `readback.py` on `environment`, `environment_sky`, `lights_standard` and `vray_dome` against
      `ids_<name>_file.txt`: 0 mismatches. It fills, in `readback.md`:
      1. *RenderEnvironment, per file:* the class and ClassID at references 0, 1, 2 and 12; reference 5 (class and
         ClassID, or empty); `0x0120`; references 6, 7 and 8 as colors and 9 as a float, each named (background,
         ambient, tint, level) with the value 3ds Max reports beside the value read.
      2. *Per class* (the V-Ray renderer's environment parameters, VRaySky, VRaySun, Skylight; in Task 5 CoronaLight,
         CoronaSun, CoronaSky, the Corona renderer's `bg_*` and exposure parameters, each tone-mapping operator):
         ClassID, superclass, the reference layout (slot: what it holds), and per parameter: block id, id,
         MAXScript name, type, flags, default, the value the script set, the stored value 3ds Max reports for the
         loaded file, the value read, equal or not.
- [x] The same script on scenes A, B and C (paths on the command line only), table 3, *per scene, classes and
      numbers only:* the renderer at reference 0; reference 5; `0x0120`; background, ambient, tint, level;
      references 10 and 11 when set (class only); V-Ray's GI, reflection, refraction and secondary matte
      environment (on, color, multiplier, map on, the map's class); how many Skylights, VRaySkys and VRaySuns
      (enabled, multiplier); the VRayLights by type, how many are on, how many are skylight portals.
- [x] Scene B, the rule. Its file lights its windows: **yes** when at least one holds: reference 5 holds a map and
      `0x0120` is 1; the background color is not black (with V-Ray's GI environment off, V-Ray lights with 3ds
      Max's environment); V-Ray's GI environment is on with color x multiplier above zero, or with a map that is
      on; a dome VRayLight is on; a Skylight is on. Otherwise **no**: black is what V-Ray renders outside the
      windows, and the file holds no environment to import. Beside the answer, as numbers: the VRaySun (a sun
      lights through a window without lighting the sky), the plane lights and portals, the camera's exposure.
      Append the answer and its numbers to the bead's notes now (no scene name, no path).

### Task 5: Fixture `corona_lights` (Corona current) and its read back

**Files:** Create `tools/fixtures/corona_lights.ms`, `tests/fixtures/corona_lights.max`, `.oracle.json`; the lines
below.

- [x] The dumper on a default CoronaLight, CoronaSun, CoronaSky, the Corona renderer and each operator of a default
      scene's `colorMap_pipeline`: `ids_<class>.txt`. What each value of `shape`, `intensityUnits`, `colorMode`
      (light and sun), `skyModel`, `sunSelectionMode` and `bg_source` stands for; whether `targeted` makes a target
      node; the chain's direction and end, and whether a chain changed by script survives save and load. Correct
      the Cases table.
- [x] Steps a to g.
- [x] Lines to expect: `RENDERERS` `"corona_lights.max": "Corona 12"`; `PLACEHOLDERS` (a light class MaxDrop does
      not know is a placeholder today: the class directory's names of CoronaLight and CoronaSun with their counts)
      and their sum in `FIXTURE_PLACEHOLDERS`; `LIGHT_ASSETS` (the asset type the file gives the IES file,
      `"fixture_crn.ies"`); the `flags` table (`"FixtureCrnInst": 0`, a target node `0x4800`); the `heads` table (a
      line per new class whose objects hold their references as `0x2035`: the test names it); `SUMMARY_MAPS`;
      `FLOORS`; `UV_LAYERS` in both files.
- [x] `readback.py` on `corona_lights` (tables 1 and 2): 0 mismatches.
- [x] Time box: this task comes last on purpose (the bead: the environment first). If the session's time box ends
      before its commit, stop at the last commit, list Corona as open in the notes and follow the bead's Escalate.

### Task 6: Docs, go / no-go, the oracle proposal

- [x] Corona's documentation (the Corona Light, Corona Sun, Corona Sky and tone mapping pages): the unit of a
      CoronaLight's intensity in each unit mode, what a CoronaSun's intensity 1 and size 1 stand for, the CoronaSky's
      intensity, simple and photographic exposure. Quoted with the page title in docs/FORMAT.md as "from Corona's
      documentation, not measured" (no Corona render is part of this bead). No access to it: listed as open.
- [x] docs/FORMAT.md: a section "Environment" after "Render settings and saved views" (RenderEnvironment's
      references by name, `0x0120`, the Bitmap's environment mapping, the VRaySky's block and its sun node, V-Ray's
      environment ids in the renderer's blocks, Corona's `bg_*` ids); the Skylight's ids in "Standard and
      photometric lights", where its ClassID stands; a section "Corona lights" after it (CoronaLight, CoronaSun,
      CoronaSky, Corona's exposure and tone-mapping operators: ClassIDs, superclass, references, ids, types, the
      values of each enum, the units); the "Open" list for what is not decoded. Only what a committed fixture
      shows; a corpus fact stays in the notes. No CHANGELOG.md or docs/SUPPORT.md line: nothing a user sees changes.
      Commit it (`Bead: maxdrop-zuw.1` in the body).
- [x] The bead's notes (`--append-notes`), in the shape of the M7 probe's result: *Probe result* (ClassIDs,
      reference layouts), *Proof method* (the two read-backs, how many parameters compared, 0 mismatches), *Scene B*,
      the *Go / no-go* table, *Bead count*, *Open (time box)*, the four Decisions:

      | Class | Verdict | Data it needs | Beads |
      |---|---|---|---|
      | World from the background color | exact / approximate / no | which reference, which ids | n |
      | World from an environment map (Bitmap, spherical; Use Map) | | | |
      | World from V-Ray's override (GI environment; reflection / refraction) | | | |
      | World from a VRaySky (own values, sun node) | | | |
      | World from a Skylight | | | |
      | World from a CoronaSky | | | |
      | CoronaLight | | | |
      | CoronaSun | | | |
      | Corona's exposure | | | |

      exact: every value the conversion needs is read and Blender has the same model; approximate: read, but
      Blender's model differs or a unit is from documentation only (say which); no: not decoded, or no counterpart.
- [x] The oracle proposal in the notes (layout 14 to 15, proposed, not made): (1) a node's `light`: null, or the
      base object's class pair and its blocks, written as the entries of `material_graph` write theirs (block id,
      reference slot, parameters by id with type and value at frame 0); (2) a node's `camera`: today's keys and its
      blocks the same way; (3) a top-level `environment`: background, ambient, tint, level, `use_map`, the map (an
      index into the graph, or null), the exposure control (class pair and blocks, or null); (4) the roots of
      `material_graph`: besides the node materials, the environment map, each light's maps and the renderer's
      environment maps, which no material reaches; (5) `renderer`: besides the class, only its environment and
      exposure parameters by id, from a list per renderer class, never a string or file-name parameter (a
      renderer's blocks hold output paths) and nothing that depends on the machine; (6) the cost: the same bytes on
      two dumps, every committed oracle regenerated once with `dumpFolder` in one bead of the code lane, the bytes
      it adds to the three new oracles; (7) what it would still not hold.
- [x] Leave the owner's 3ds Max running, as it was found: a last `resetMaxFile #noPrompt` (an empty untitled
      scene), the gamma mode and the system unit as noted in Task 1.

### Task 7: Clean up the diff

- [x] **Step 1:** Re-read `git diff <BASE>..HEAD` in full.
- [x] **Step 2:** (clean) Remove narration comments, debug output, dead or commented-out code, abstractions / guards / compat shims nobody asked for, and edits unrelated to this bead.
- [x] **Step 3:** Tick these boxes and commit (`git commit -m "refactor: clean up maxdrop-zuw.1 diff"`). Nothing to remove → tick and write "clean" next to Step 2.

## Verification

Working directory `E:\www\maxdrop`; `<BASE>` is `git merge-base HEAD origin/main` (`df1817d` when the branch was
cut); Blender paths of this machine (5.2 `E:\DiskSoftware\Blender\blender.exe`, portable
`E:\tools\blender\blender-4.2.23-windows-x64\blender.exe` and `...-4.5.16-...`).

- `python -I tools/check_fixture.py tests/fixtures/<name>.max` prints clean for the three; each under 1 MB; each
  oracle dumped twice gives the same bytes; each fixture has its lines in the registration tables.
- `python -I -m unittest discover tests` -> OK; `python -I tools/lint.py` clean.
- Blender 5.2 before review; after review 4.2.23, 4.5.16 and 5.2 in parallel, each with its own
  `BLENDER_USER_RESOURCES` scratch folder: `tests/smoke_register.py` (SMOKE PASSED), `tests/smoke_import.py`
  (IMPORT PASSED), `tests/blender/run.py` (FIXTURES PASSED).
- `readback.py` prints every parameter with the value 3ds Max reports and the value read, 0 mismatches; the bead's
  notes hold the scene B answer, the go / no-go table, the oracle proposal and the four Decisions (no scene name,
  no path).
- `git diff --stat <BASE>..HEAD`: nothing under `maxdrop/`; in the tests only table lines and Decision 2's edit;
  `git status` clean (the gate files of Task 1 are gone from `tests/fixtures/`).
- The owner's 3ds Max is still running (the process id of Task 1), with an empty scene and its gamma mode and
  system unit as found; this session started and stopped no 3ds Max and no 3dsmaxbatch.
