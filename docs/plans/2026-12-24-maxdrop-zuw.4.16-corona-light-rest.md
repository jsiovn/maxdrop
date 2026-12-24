# The rest of CoronaLight Implementation Plan (maxdrop-zuw.4.16)

> **For agentic workers:** Use subagents when appropriate to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A CoronaLight's IES file, texture map, directionality and cylinder shape are imported, each with a line in the
report where Blender or the evidence stops.

**Architecture:** `reading.py` looks the IES file up for a CoronaLight too and hands a CoronaLight in texmap mode a
function that converts its map. `corona.py` holds the rule, `families.py` the Profile (as for a web and a VRayIES).
`LightDescription` gets one slot more, `texture`. `build/lights.py` draws that graph with the material `_Tree` on the
light's own node tree. No change to the pipeline.

**Tech Stack:** plain Python, unittest; Blender 4.2, 4.5, 5.2. No 3ds Max (code lane).

**Evidence:** docs/FORMAT.md, "Corona lights, measured" (maxdrop-zuw.4.6). Measured for this bead in Cycles 4.2.23,
4.5.16 and 5.2 (the same on all three): Texture Coordinate > UV runs 0 to 1 along local X and Y over a rectangle and a
disk area light, and is one value over a whole point light; `Light.color` multiplies what the light's nodes give.

**Decisions** (also in the bead's notes)

- IES: the file gives the shape only, the light keeps its unit's flux (measured on a sphere). Lookup: a web's of
  rotation 0; the azimuth, and a file on another shape than a sphere, are not measured. A point light: the radius of the
  sphere, disk or cylinder, for a rectangle that of the disk of its area. Directionality, both sides and a texture are a
  line each with a file. File not found, not read or without a usable ballast factor: the light as without one.
- Directionality: spread and power factor per measured row, linear between two rows (between them: not measured). On a
  sphere, a cylinder or with an IES file: a line.
- Cylinder: a point light of its radius at the node, flux of the side area. `segments` is read although the bead says
  no: the measured area is that of the 16-sided side, and the disk's rule reads it already.
- Texture: a rectangle and a disk only (a point light has one UV). The map is laid over the whole face; not measured on
  Corona. A map that gives one color is the light's color. An image not found, a map that does not convert: the light
  keeps its color, one line names the map.

---

### Task 1: The rules, without Blender

**Files:** `maxdrop/convert/lights/{ids,reading,corona,families,description,__init__}.py`,
`tests/unit/test_lights_corona_more.py` (new), `tests/unit/test_lights_corona.py`, `tests/unit/test_convert_scene.py`

- [ ] Tests first: each unit's flux with a file, the profile's lookup, radius per shape, the lines of a missing and an
  unread file, a dark file; the directionality rows and a value between two; the cylinder's flux, radius and scale; the
  map: drawn, one color, not found, not converted, a rule that raises, on a point light
- [ ] Run them: they fail
- [ ] Implement; move the pins `test_what_is_not_imported_yet`, ISSUES and UNBUILT_LIGHTS
- [ ] Plain tests of the lights and the scene pass

### Task 2: The light's nodes

**Files:** `maxdrop/build/lights.py`, `tests/blender/checks_corona.py` (new), `tests/blender/suite.py`,
`tests/blender/run.py` (docstring), `tests/blender/tables.py`, `tests/blender/checks_lights.py`,
`tests/smoke_import.py`

- [ ] Checks: FixtureCrnTex's nodes reach the Emission's Color; an image that loads, one that does not; a file written
  beside a copy of corona_lights gives FixtureCrnIes its IES Texture; FixtureCrnDir's spread; FixtureCrnCyl's radius
- [ ] Implement `_paint()` on a `_Tree` for lights; Blender 5.2 passes

### Task 3: Docs

**Files:** `docs/SUPPORT.md`, `docs/FORMAT.md`, `CHANGELOG.md`

- [ ] What is imported, what is a line, what is not measured

### Task 4: Clean up the diff

- [ ] Read `git diff <BASE>`: no leftovers, no path or name of this machine, no file over 1000 lines

## Verification

- Red check: the new tests on the base commit's code fail (FixtureCrnDir has no spread, FixtureCrnCyl is an empty)
- `python -I -m unittest discover tests`; `python -I tools/lint.py`
- `tests/smoke_register.py`, `tests/smoke_import.py`, `tests/blender/run.py` on 5.2, after the review on 4.2.23, 4.5.16
  and 5.2 side by side
- Scratch Cycles render on 5.2 at Light Strength 1 against docs/FORMAT.md: IES 0.03691 and 1.472 W, the rows of the
  directionality, the cylinder's flux; the ratios go into the closeout note
