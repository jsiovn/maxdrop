# Baseline: import time, memory and accuracy

What MaxDrop does with two large real interior scenes: first the engine inherited from io_scene_max 1.9.2
(`maxdrop/import_max.py`, unchanged in MaxDrop 0.0.1), then MaxDrop's own reader in version 0.0.3, its
materials in 0.0.4, its room shells and modifiers in 0.0.5 and its lights and cameras in 0.1.0, measured the same way
and compared with what 3ds Max itself reports.

The two scenes are commercial assets and are not in this repository: they are called **scene A** and **scene B**
here, and only counts and measurements are recorded. Both are V-Ray interior scenes.

## How it was measured

- MaxDrop 0.0.1 (its engine is io_scene_max 1.9.2, commit `37db107`, byte for byte), Blender 5.2.0 LTS
  (Python 3.13.13), Windows 11, 64 GB of memory.
- `python tools/baseline.py`, one scene at a time: Blender headless with `--factory-startup` and a profile of its
  own, the operator `import_scene.maxdrop` with its default options (materials, UV maps, primitives, empties,
  Image Search on, Scale 1.0), into an emptied scene.
- Limits: 30 minutes, 40 GB for the process, 6 GB left on the machine. Neither run came near them.
- Wall time is the whole Blender process, start to exit; import time is the operator call alone. Peak memory is
  the peak working set of the Blender process (the peak commit charge is in brackets).
- Measured once, on 2026-11-14.

## Results

| | Scene A | Scene B |
|---|---:|---:|
| File size | about 370 MB | about 780 MB |
| Outcome | finished, no traceback | finished, no traceback |
| Wall time | 29 s | 102 s |
| Import time (operator) | 26 s | 90 s |
| Peak memory | 3.9 GB (4.1 GB) | 15.8 GB (16.2 GB) |
| Nodes in the file | 746 | 2,251 |
| Blender objects created | 423 | 1,806 |
| … meshes | 343 | 1,628 |
| … empties | 80 | 178 |
| … with a parent | 302 | 1,728 |
| Nodes skipped with a console line | 294 | 26 |
| Nodes that failed with an error | 0 | 1 |
| Nodes that left nothing and no message | 29 | 418 |
| Vertices | 3,116,435 | 9,027,149 |
| Polygons | 4,828,377 | 11,858,991 |
| Meshes with a UV layer | 271 | 1,573 |
| Meshes with a material | 337 | 1,581 |
| Materials created | 145 | 162 |
| Images loaded | 111 | 110 |

"Nodes in the file" counts the scene chunks the engine treats as nodes; "left nothing and no message" is that
count minus the objects created, the skipped and the failed nodes.

## Reading the numbers

- **Time is not the problem**: half a minute and under two minutes, with Blender frozen meanwhile.
- **Memory is**: the peak is about 10 times the file size for scene A and about 20 times for scene B. The engine
  turns the whole `Scene` stream into Python objects before it builds anything.
- **Coverage**: 57 % of the nodes of scene A and 80 % of scene B became an object. Most of the rest of scene A
  are lights.

## What was skipped or failed

- **Scene A**, 294 nodes skipped by name of their class: 282 V-Ray lights, 5 rectangles, 4 lines, 2 camera
  targets, 1 camera.
- **Scene B**, 26 nodes skipped: 24 V-Ray lights, 2 camera targets. One node failed inside the engine with
  `unpack requires a buffer of 12 bytes`; the engine caught it and went on.
- The nodes that left nothing are classes the engine neither converts nor names. Which classes they are is the
  first thing the new reader's census has to say.

## What the numbers do not say

Finishing without a traceback is not the same as a correct scene. Nothing here compares the result with 3ds Max:
positions, scale (scene units are not read), smoothing, instancing, material values and textures are unchecked,
and both scenes arrive without lights, cameras and anything built by a modifier. The counts are a starting line
for speed, memory and coverage, not a measure of quality.

## Version 0.0.3: MaxDrop's reader

Nodes, meshes, transforms, hierarchy, layers and units come from MaxDrop's reader; the materials still come from
the inherited engine, which reads the file a second time for them.

How it was measured: as above (`tools/baseline.py`, Blender 5.2.0 LTS, Python 3.13.13, the same machine, default
options: Units Auto, materials and UV maps on), MaxDrop 0.0.3, measured once on 2026-11-15. The 0.0.1 column is
the table above; 0.0.2 has the same engine (it added scene packs in front of it).

| | Scene A 0.0.1 | Scene A 0.0.3 | Scene B 0.0.1 | Scene B 0.0.3 |
|---|---:|---:|---:|---:|
| Outcome | finished | finished, no traceback | finished | finished, no traceback |
| Wall time | 29 s | 19 s | 102 s | 65 s |
| Import time (operator) | 26 s | 17 s | 90 s | 63 s |
| Peak memory | 3.9 GB (4.1 GB) | 3.7 GB (3.9 GB) | 15.8 GB (16.2 GB) | 14.4 GB (14.8 GB) |
| Nodes in the file | 746 | 746 | 2,251 | 2,251 |
| Blender objects created | 423 | 747 | 1,806 | 2,252 |
| … meshes | 343 | 343 | 1,628 | 1,625 |
| … empties | 80 | 404 | 178 | 627 |
| … of them placeholders | | 323 | | 448 |
| … with a parent | 302 | 472 | 1,728 | 1,743 |
| Nodes skipped or lost | 323 | 0 | 445 | 0 |
| Vertices | 3,116,435 | 3,116,416 | 9,027,149 | 9,027,887 |
| Polygons | 4,828,377 | 4,828,478 | 11,858,991 | 11,859,710 |
| Meshes with a UV layer | 271 | 271 | 1,573 | 1,570 |
| Meshes with a material | 337 | 337 | 1,581 | 1,578 |
| Materials created | 145 | 145 | 162 | 154 |
| Images loaded | 111 | 111 | 110 | 109 |

- Every node now becomes an object: one the reader does not convert arrives as an empty (a placeholder) in its
  place in the hierarchy, and the import report counts them by class. Both scenes also get the helper empty that
  carries sheared transforms (counted with the empties).
- Placeholders, scene A: 282 V-Ray lights, 20 spline shapes, 6 free lights, 5 rectangles, 4 lines and 6 others
  (a camera, a directional light, their targets, link composites). Scene B: 416 Particle Flow operators and events,
  24 V-Ray lights, 4 boxes, 2 targets, a camera and a sun.
- Time dropped by a third. Peak memory dropped little (scene A 0.2 GB, scene B 1.4 GB): the inherited material
  engine still parses the whole file for the materials. That goes away with the material conversion.

### Accuracy against 3ds Max

Both scenes were compared node by node with the dump of 3ds Max 2020 itself (`tools/oracle/dump_scene.ms`, see
[ORACLE.md](ORACLE.md)), by position in the node walk (the order and names are equal). Nodes with modifiers are
left out: MaxDrop does not apply modifiers yet. A world matrix matches when each of its 12 numbers is within 1e-4
(translation in the file's own unit), or within 1e-5 of its value when that is larger: the dump prints 6
significant digits, so a position of 1234.56 mm is only known to 0.01. A bounding box (meshes only) matches within
1e-3, or 1e-5 of its value.

| | Scene A | Scene B |
|---|---:|---:|
| Nodes | 746 | 2,251 |
| … with modifiers, left out | 84 | 209 |
| … compared | 662 | 2,042 |
| World matrix matches | 660 (99.7 %) | 2,040 (99.9 %) |
| Bounding box matches (meshes) | 280 of 280 (100 %) | 1,416 of 1,416 (100 %) |
| Both | 660 (99.7 %) | 2,040 (99.9 %) |

The four nodes that miss are a camera and a light in each scene, aimed by a Look At controller, which this version
does not evaluate. The milestone's target was 99 % in both scenes.

## Version 0.0.4: MaxDrop's materials

Materials and their texture maps now come from MaxDrop's reader too, so the file is read once. Measured as above
(`tools/baseline.py`, Blender 5.2.0 LTS, Python 3.13.13, the same machine, default options), MaxDrop 0.0.4, once,
on 2026-11-16.

| | Scene A 0.0.3 | Scene A 0.0.4 | Scene B 0.0.3 | Scene B 0.0.4 |
|---|---:|---:|---:|---:|
| Outcome | finished, no traceback | finished, no traceback | finished, no traceback | finished, no traceback |
| Wall time | 19 s | 13 s | 65 s | 17 s |
| Import time (operator) | 17 s | 11 s | 63 s | 15 s |
| Peak memory | 3.7 GB (3.9 GB) | 1.3 GB (1.4 GB) | 14.4 GB (14.8 GB) | 1.4 GB (1.4 GB) |
| Blender objects created | 747 | 747 | 2,252 | 2,252 |
| … meshes | 343 | 343 | 1,625 | 1,625 |
| Vertices | 3,116,416 | 3,116,416 | 9,027,887 | 9,027,887 |
| Polygons | 4,828,478 | 4,828,478 | 11,859,710 | 11,859,710 |
| Meshes with a UV layer | 271 | 271 | 1,570 | 1,570 |
| Meshes with a material | 337 | 336 | 1,578 | 1,625 |
| Materials created | 145 | 141 | 154 | 141 |
| Images loaded | 111 | 115 | 109 | 135 |

- Peak memory is now about 4 and 2 times the file size instead of 10 and 20, and scene B imports four times
  faster: the inherited engine parsed the whole file a second time for the materials.
- Materials: one Blender material per 3ds Max material that a mesh renders with (wrappers give their
  sub-material, a Multi/Sub-Object one slot per ID), where 0.0.3 made one per material and sub-material it met.
  Images: maps below Mix, Color Correction, Falloff and other wrappers are now loaded too.
- Scene B: every mesh now has its material. Scene A: 7 meshes (instances of one object) get none: their faces
  use material IDs past the end of their two-entry Multi/Sub-Object list, which 3ds Max repeats for such IDs and
  this version does not.

### Materials against 3ds Max

Each material was converted twice with the same rules: once from what MaxDrop's reader reads, once from the
parameters 3ds Max 2020 reports for it (the dump of `tools/oracle/dump_scene.ms` with its material graph). A
material matches when every channel of the two results agrees: numbers within 1e-3 (relative above 1), the same
texture file name per input, the same map structure below, and for a Multi/Sub-Object the same sub-material per
ID. The comparison script is local (it reads the commercial scenes); a 10 % change of 3ds Max's numbers makes
every test-file material fail it, so it compares.

| | Test files | Scene A | Scene B |
|---|---:|---:|---:|
| Materials | 62 | 214 | 220 |
| … matching | 62 (100 %) | 214 (100 %) | 220 (100 %) |
| Texture file names compared | 55 | 240 | 324 |

The milestone's target was 95 % in both scenes. The last VRayMtl of scene A to miss had a Normal Bump whose stored
reference to its normal map is stale; 0.0.4 reads the map 3ds Max shows. Scene A is a 3ds Max 2015
file saved in the 2012 format, whose parameter blocks do not list which reference holds each map: version 0.0.4
reads that from a table per class (before it, 39 of scene A's materials lost maps). Separately, the raw parameter
values of every V-Ray test file equal what 3ds Max reports (`tests/unit/test_materials.py`).

## Version 0.0.5: room shells and modifiers

Shapes arrive as curves, an Extrude on a shape as its mesh, UVW Maps are applied to their map channel, the standard
primitives are built from their parameters, and TurboSmooth, MeshSmooth, Shell and Symmetry are kept as Blender
modifiers. Measured as above (`tools/baseline.py`, Blender 5.2.0 LTS, Python 3.13.13, the same machine, default
options, Modifiers: Keep as Blender Modifiers), MaxDrop 0.0.5, once, on 2026-11-18. Vertices and polygons count the
meshes as built, before Blender's own modifiers. The 0.0.4 placeholders are those measured for 0.0.3: no object
kind changed in 0.0.4.

| | Scene A 0.0.4 | Scene A 0.0.5 | Scene B 0.0.4 | Scene B 0.0.5 |
|---|---:|---:|---:|---:|
| Outcome | finished, no traceback | finished, no traceback | finished, no traceback | finished, no traceback |
| Wall time | 13 s | 14 s | 17 s | 17 s |
| Import time (operator) | 11 s | 11 s | 15 s | 14 s |
| Peak memory | 1.3 GB (1.4 GB) | 1.3 GB (1.4 GB) | 1.4 GB (1.4 GB) | 1.4 GB (1.4 GB) |
| Blender objects created | 747 | 747 | 2,252 | 2,252 |
| … meshes | 343 | 363 | 1,625 | 1,629 |
| … curves | | 9 | | 0 |
| Vertices | 3,116,416 | 3,117,812 | 9,027,887 | 9,027,919 |
| Polygons | 4,828,478 | 4,830,308 | 11,859,710 | 11,859,734 |
| Meshes with a UV layer | 271 | 317 | 1,570 | 1,574 |
| Meshes with a material | 336 | 363 | 1,625 | 1,629 |
| Materials created | 141 | 158 | 141 | 143 |
| Images loaded | 115 | 127 | 135 | 141 |
| Placeholders | 323 | 294 | 448 | 444 |
| Modifiers applied (nodes, per class) | | 71 | | 20 |
| Modifiers converted to Blender modifiers (nodes, per class) | | 1 | | 158 |
| Modifiers not applied (nodes, per class) | | 41 | | 102 |

- Scene A's room is built from outlines: its 20 extruded shapes are now meshes, the shell of the room, so it no
  longer arrives open. They and the 9 shapes without an Extrude (now curves) were placeholders in 0.0.4. Scene B's
  4 boxes are meshes now. More materials and images: the extruded room and the Multi/Sub-Object IDs past the list
  (0.0.4 left 7 meshes of scene A without one) take their materials.
- Time and memory are unchanged: evaluating the stack costs little next to reading the file.
- Modifiers not applied, by class (nodes): scene A Edit Mesh 18, FFD 2x2x2 9, UVW Map 9 (above an Edit Mesh or an
  FFD), Edit Poly 1, Edit Spline 1, and a TurboSmooth, a Shell and a Symmetry on a shape without an Extrude; scene B
  UVW Map 45 (24 above an Edit Mesh, 19 switched off, 2 above a TurboSmooth), Edit Mesh 24, TurboSmooth 13 (7
  switched off, 6 above an FFD), Edit Poly 6, FFD(box) 6, Noise 6, FFD 2x2x2 1, VRayDisplacementMod 1.

### Modifiers against 3ds Max

Both scenes were compared node by node with the same 3ds Max 2020 dumps as the materials, which hold each node's
mesh after its whole stack (`eval_verts`, `eval_faces`, the world bounding box). Blender's side is the evaluated
object, its Blender modifiers included. A box matches within 1e-3 in file units, plus 1e-5 of the value for the
dump's 6 significant digits (the room of scene A is in millimeters: a wall corner at 6,260 mm is printed to 0.01).

| | Scene A | Scene B |
|---|---:|---:|
| Extrude modifiers (census) | 20 | 0 |
| … evaluated | 20 | |
| … vertex and triangle counts = 3ds Max's | 20 | |
| … bounding box = 3ds Max's | 16 | |
| UVW Map modifiers (census, objects) | 29 | 10 |
| … applied | 23 | 4 |
| Nodes with a UVW Map (census) | 59 | 46 |
| … with one applied | 51 | 20 |
| Objects whose modifiers are all applied or converted | 57 | 150 |
| … vertex count = 3ds Max's | 57 | 150 |
| … bounding box = 3ds Max's | 57 | 149 |

- The census counts modifier objects: a UVW Map instanced on several nodes counts once there, and once per node in
  the rows below it and in the first table. A node can hold a UVW Map that is applied and one that is not (above an
  Edit Mesh), so the first table's applied and not-applied nodes add up to more than the nodes with a UVW Map.
- The 4 extruded shapes whose box misses carry an Edit Mesh (3) or an FFD (1) above the Extrude, which MaxDrop does
  not apply: their box is off by 5 to 200 mm, what those modifiers move. The 6 UVW Maps of scene A that are not
  applied sit above an Edit Mesh or an FFD; in scene B above an Edit Mesh or a TurboSmooth, or switched off (the
  census counts a switched-off modifier too).
- Scene B's one box that misses is a TurboSmooth (kept as a Subdivision Surface), 0.3 mm off on an object 213 mm
  across (scene B is in millimeters too).
- Triangle counts can differ where vertex counts agree: a face that repeats another face or uses a vertex twice is
  left out (see [SUPPORT.md](SUPPORT.md)). That is the case for one object of scene A with a UVW Map, 27 of its 280
  objects without modifiers and 13 of scene B's 1,420.
- A render of scene A's room, headless from a fixed point inside it with a default light (its own lights and cameras
  are not imported yet), shows walls, floor and ceiling closed around the furniture; the image is not kept here.

## Version 0.1.0: lights and cameras

V-Ray, standard and photometric lights, VRaySun and VRayIES arrive as Blender lights, the cameras as Blender cameras,
and a file with a camera sets the scene camera and the render size. Measured as above (`tools/baseline.py`, Blender
5.2.0 LTS, Python 3.13.13, the same machine, default options), MaxDrop 0.1.0, once, on 2026-11-19.

| | Scene A 0.0.5 | Scene A 0.1.0 | Scene B 0.0.5 | Scene B 0.1.0 |
|---|---:|---:|---:|---:|
| Outcome | finished, no traceback | finished, no traceback | finished, no traceback | finished, no traceback |
| Wall time | 14 s | 13 s | 17 s | 16 s |
| Import time (operator) | 11 s | 11 s | 14 s | 14 s |
| Peak memory | 1.3 GB (1.4 GB) | 1.3 GB (1.4 GB) | 1.4 GB (1.4 GB) | 1.4 GB (1.4 GB) |
| Blender objects created | 747 | 747 | 2,252 | 2,252 |
| … lights (light datablocks) | | 289 (117) | | 25 (13) |
| … cameras | | 1 | | 1 |
| … meshes | 363 | 363 | 1,629 | 1,629 |
| Materials created | 158 | 158 | 143 | 143 |
| Images loaded | 127 | 127 | 141 | 141 |
| Placeholders | 294 | 2 | 444 | 416 |

- Instances of one light share its datablock, as instanced meshes do. Every light node of both files arrives as a
  light: none is a placeholder or left unbuilt. Scene A's two placeholders are LinkComposite helpers; scene B's are
  Particle Flow's operators and helpers (Mapping, Event, Display, Spin and the others), which MaxDrop does not read.
- Each scene's one camera is the scene camera (the view its file renders) and its render size Blender's.

### First open

The v0.1.0 gate: drop each scene and look through its own camera. `tools/first_open.py` imports the file with the
operator's default options (Units: Auto) in a fresh headless Blender, renders one frame through `scene.camera` with
EEVEE at 640 pixels across, the world dark so that only the imported lights light it (and once more with those
lights off: the brightness must come from them, not from glowing materials alone), and answers the gate's questions.
A World the import made is one of those lights: it stays as imported, goes with them for the second image, and the JSON
says `"world": "imported"` instead of `"dark"` (since maxdrop-zuw.4.21; no scene of the runs below has one).
The tool renders with the view exposure the import sets (the scene camera's, the one the user gets; its JSON
records it) and also asks whether the image is blown out: at most a small share of its pixels clipped white under
the Standard view transform. The 0.1.0 run below and the 1.0.0 gate further down rendered at exposure 0 and did not
ask that question.
Run on Blender 5.2.0 and 4.2.23 on 2026-11-19: both versions gave the same answers and counts; the luminances below are
5.2's (4.2.23's within 0.002).

| | Scene A | Scene B |
|---|---|---|
| No traceback | yes | yes |
| No magenta, every texture found and loaded | yes: 0 % of the pixels; 118 textures found, 0 not found or not loaded | yes: 0 %; 132 found, 0 not found or not loaded |
| Lit by its own lights (mean luminance; with its lights off) | yes: 0.35 (0.001) | yes: 0.44 (0.0004) |
| Closed: rays through each quarter of the frame hit geometry | yes: 98 %, 100 %, 94 %, 94 % | yes: 100 % in each |
| Right scale: floor to ceiling in front of the camera | yes: 3.4 m | yes: 3.3 m |
| The report accounts for every node, light, camera and modifier class | yes: 746 nodes, 289 lights, 1 camera | yes: 2,251 nodes, 25 lights, 1 camera |

- Scene A's camera stands behind a wall and clips it away (3ds Max's clipping planes, imported): the image shows a
  closed, textured room, its floor, walls, ceiling and furniture lit by its spots and strips. The bottom of the frame
  is empty where the clipped floor would be, as in 3ds Max: those rays start past the near clip and pass under the
  floor, hence the 94 %.
- Scene B's camera is a long lens (139 mm) on one piece of furniture inside the room: every ray of the frame hits.
  A wide lens from the same point shows the room around it: floor, walls, ceiling and windows, lit through the
  windows by its VRaySun.
- "Accounts for" is checked against the file read again: its node count, each light or camera node a Blender light or
  camera, a placeholder of its class or an issue that says it was not built, and each modifier class of a node
  counted as applied, converted or not applied. What was simplified (wrappers and maps peeled, maps without a usable
  map below, lights' and cameras' settings Blender has no place for) is listed by class in the report.
- Scene A from a `.zip` and from a `.rar` of its folder: the same objects (747), materials (158) and images (127)
  as from the `.max` itself, and the same answers.

## Performance budget

What an import of the two scenes may cost, and the tests that keep a change from making the reader or the build
slower without anyone noticing. Measured as above (`tools/baseline.py`, Blender 5.2.0 LTS, Python 3.13.13, the same
machine, default options), on the code after 0.1.0 (the modal import of the next version included: a script still
runs the import at once), three times per scene on 2026-11-19 after the changes: the runs differ by up to 0.5 s and 0.02 GB, the table gives
the first.

| | Budget | Before | After |
|---|---:|---:|---:|
| Scene A wall time | 30 s | 13.0 s | 12.5 s |
| Scene A import time (operator) | | 10.9 s | 10.1 s |
| Scene A peak memory | 2 GB | 1.32 GB (1.40 GB) | 1.22 GB (1.29 GB) |
| Scene B wall time | 102 s (0.0.1's) | 17.0 s | 16.5 s |
| Scene B import time (operator) | | 14.6 s | 14.1 s |
| Scene B peak memory | 6 GB | 1.43 GB (1.41 GB) | 1.13 GB (1.22 GB) |

Objects, meshes, vertices, polygons, UV layers, materials, images and the import report's counts are the same before
and after, and the same as 0.1.0's table above.

### Where the time and the memory go

Working set sampled at the boundaries of the import's stages, in the same Blender process (after the changes below):

| | Scene A | Scene B |
|---|---|---|
| Index the file | 0.1 s, 0.20 GB | 0.1 s, 0.22 GB |
| Describe: geometry, controllers, modifiers, lights, cameras | 4.2 s, peak 1.00 GB | 7.0 s, peak 1.05 GB |
| Convert the materials | 0.5 s | 0.8 s |
| File closed | 0.74 GB | 0.66 GB |
| Build: meshes, objects, materials, images | 5.1 s, peak 1.21 GB | 6.6 s, peak 1.13 GB |

- Most of the memory is the file itself (mapped, its pages in the working set while it is read) and the description's
  arrays: closing the file gives back about 0.3 GB, then Blender's meshes take their place.
- The time is spread out. By the profiler, for scene B: the Editable Poly face records (a Python loop, 2.0 s without
  the profiler), Blender's own `foreach_set` of the meshes (2.7 s), the face and edge checks of the conversion and the
  sharp-edge flags of the build (sorting, below), the transform controllers (3 s profiled), the reading of chunks.
  For scene A also the images: 1.3 s for its 127 files, nearly all of it in `images.load` itself (MaxDrop's check
  of their first 18 bytes takes 0.02 s, the color space 0.01 s). No image is decoded during the import: `has_data`
  is false for every one of them after it; Blender reads the pixels on first use.

### What changed

- The sharp edges of a mesh sorted the edges twice (the second time in `numpy.unique`); the runs of equal edges now
  come from the first sort. Their arrays per loop are 32-bit where the indices fit, which was the peak of a mesh's
  conversion: scene B's peak dropped from 1.43 to 1.13 GB.
- Faces repeating another face's vertices were found with `numpy.unique` over rows, which sorts them as opaque
  records: a stable sort by columns finds the same faces.
- The sharp-edge flags of a built mesh compared every edge with every sharp edge through `numpy.isin` (a sort of all
  of them): a mesh without sharp edges now skips that, the others use a binary search.
- Not done, with the reason: a faster loop over the Editable Poly face records (walking only their offsets and
  reading the fields with numpy) gave 25 to 30 % of that loop, 0.3 s and 0.5 s here: not worth a second way of
  reading untrusted records. A build that frees each mesh's arrays as it goes: scene B's peak is in the description,
  not in the build, and both are far below the budget. Loading images later: they are already loaded lazily.

### The benchmarks

Neither corpus scene can be in the repository or in CI, so two tests measure the same code on a synthetic Editable
Poly object (`tests/synthetic_poly.py`: a grid of quads and triangles written as 3ds Max writes them, with smoothing
groups, material IDs, a map channel, doubled and degenerate faces; numpy, no 3ds Max):

- `tests/unit/test_perf.py` (plain Python, part of `python -I -m unittest discover tests`): 300,360 faces read
  (`reader.geometry`) and described (`convert.scene.mesh_description`).
- `tests/blender/bench.py` (in Blender, alone or from `tests/blender/run.py`, so CI's fixture step runs it): a million
  faces read, described and built (`build.objects.make_mesh`), and the built mesh's counts and sharp edges checked.

A time limit in seconds would pass on a fast machine what fails on a slow one. Each time is the best of a few runs
divided by the best time of a reference workload in the same process, their runs alternating so that a slow moment
of a shared machine hits both: plain Python record walking for the reader, the description's own mix of numpy calls
for the description (`describe_reference`: a pass per face size from `numpy.unique`, rows sorted along axis 1, a
stable `lexsort`, int64 pair keys with a stable `argsort`, `concatenate`, a float32 gather, each allocating its
result, on three fifths of the loop vertices, plus streaming numpy work on a sixth), a mesh made with Blender's own
calls alone for the build. The description's first reference was the streaming work alone (no sort, no allocation):
on CI's runners describe took 3.0 to 7.9 times as long as it, two clusters per Blender job by the runner it got and
the highest with numpy 2.3.4 on Linux, because that work speeds up with a CPU's vector units and numpy 2.x and
describe's sorts and allocations do not; no single limit was both twice the highest ratio and under three times the
lowest. Memory is the peak of the Python allocations (`tracemalloc`, numpy's included) as a multiple of the object's
size, which is the same on every Python and numpy measured.

Measured on CI (two attempts of one run of the Test workflow, 2026-11-21: the plain jobs on Linux and Windows with Python 3.11 and
numpy 1.24.3, 3.13 and 2.3.4; the Blender jobs on Linux) and on Windows here (2026-11-19, describe 2026-11-21; Python
3.11 with numpy 1.24.3 and 1.26.4 and 3.13 with 2.3.4 are the interpreters of Blender 4.2.23, 4.5.16 and 5.2.0, run
outside Blender for the plain test, which also ran on 3.9 with 1.26.4):

| Ratio | CI, Linux | CI, Windows | Windows here | Limit |
|---|---:|---:|---:|---:|
| Read / Python reference (300,360 faces) | 2.07 to 2.41 | 2.37 to 2.48 | 2.3 to 3.0 | 6.0 |
| Read / Python reference (a million faces, Blender) | 2.27 to 2.54 | | 2.1 to 2.7 | 6.0 |
| Describe / describe reference (300,360 faces) | 2.14 to 2.27 | 2.03 to 2.24 | 2.00 to 2.28 | 5.2 |
| Describe / describe reference (a million faces, Blender) | 1.92 to 2.35 | | 1.80 to 2.24 | 5.2 |
| Build / Blender reference (a million faces) | 1.96 to 2.29 | | 2.1 to 2.7 | 5.5 |
| Read + describe peak / object size (300,360 faces) | 5.07 | 5.07 | 5.07 | 5.3 |

A limit leaves at least 2.2 times the highest ratio measured on CI and stays under three times the lowest, so that
code three times as slow fails: a scratch copy that runs the reader, the description or `make_mesh` three times over
fails each test (read 6.9 to 8.4, describe 5.62 to 6.79 here, three times the CI ratios 5.76 to 7.05, build 6.8 to
7.9). Describe's 5.2 sits in the only window the CI numbers leave (2.2 x 2.35 = 5.17 to 3 x 1.92 = 5.76); read's 6.0
and build's 5.5 hold on the CI runs too (read 2.2 x 2.54 = 5.59 to 3 x 2.07 = 6.21, build 5.04 to 5.88). The memory
limit leaves 5 % (not the 1.5 times first planned: it is exact, the same on every Python and numpy measured, so a
margin buys nothing): one more 64-bit array per loop alive at the peak makes it 5.46 and fails, and the code before
the changes above gave 7.42 to 7.80. The CI log prints each ratio. A test past its limit is a regression to find, not
a limit to raise.

## Version 1.0.0: the gate

The first open of 0.1.0 run again on the 1.0.0 release candidate (`tools/first_open.py`, as above, at exposure 0),
on Blender 5.2.0 and 4.2.23 on 2026-11-21: every answer yes on both versions, the same counts on both; luminances are
5.2's (4.2.23's within 0.002, with its lights off at most 0.002).

| | Scene A | Scene B |
|---|---|---|
| No traceback | yes | yes |
| No magenta, every texture found and loaded | yes: 0 % of the pixels; 134 textures found, 0 missing | yes: 0 %; 133 found, 0 missing |
| Lit by its own lights (mean luminance; with its lights off) | yes: 0.34 (0.001) | yes: 0.44 (0.0004) |
| Closed: rays through each quarter of the frame hit geometry | yes: 98 %, 100 %, 94 %, 94 % | yes: 100 % in each |
| Right scale: floor to ceiling in front of the camera | yes: 3.4 m | yes: 3.3 m |
| The report accounts for every node, light, camera and modifier class | yes: 746 nodes, 289 lights, 1 camera | yes: 2,251 nodes, 25 lights, 1 camera |
| Objects, materials | 747, 158 | 2,252, 143 |
| Import time (operator; 5.2.0, 4.2.23) | 9.8 s, 9.0 s | 12.4 s, 11.0 s |

The report found 118 and 132 textures in 0.1.0 and finds 134 and 133 now; none is missing in either.

## Version 1.1.0: the gate

The first open run again on the 1.1.0 release candidate (`tools/first_open.py`, as above, with the view exposure the
import sets), on Blender 5.2.0, 4.5.16 and 4.2.23 on 2026-11-30: every answer yes on all three, the same counts on
all three; luminances are 5.2's (4.5.16's the same, 4.2.23's within 0.002, with its lights off at most 0.002).

| | Scene A | Scene B |
|---|---|---|
| No traceback | yes | yes |
| No magenta, every texture found and loaded | yes: 0 % of the pixels; 137 textures found, 0 missing | yes: 0 %; 141 found, 0 missing |
| Lit by its own lights (mean luminance; with its lights off) | yes: 0.079 (0.001) | yes: 0.33 (0.0003) |
| Not blown out: pixels clipped white | yes: 0.2 % | yes: 0.06 % |
| View exposure the import sets | 0 stops | -0.742 stops (the camera's) |
| Closed: rays through each quarter of the frame hit geometry | yes: 98 %, 100 %, 94 %, 94 % | yes: 100 % in each |
| Right scale: floor to ceiling in front of the camera | yes: 3.4 m | yes: 3.3 m |
| The report accounts for every node, light, camera and modifier class | yes: 746 nodes, 289 lights, 1 camera | yes: 2,251 nodes, 25 lights, 1 camera |
| Objects, materials | 747, 159 | 2,252, 143 |
| Import time (operator; 5.2.0, 4.5.16, 4.2.23) | 10.9 s, 10.2 s, 10.4 s | 12.5 s, 12.3 s, 11.5 s |

- Clipped on 4.2.23: 0.18 % and 0.09 %. Scene B is darker than in 1.0.0 (0.44) by its camera's exposure, now
  imported.
- Scene A is darker in EEVEE than in 1.0.0 (0.34) and 1.0.2 (0.322): its three web light datablocks (six objects)
  now shine with their IES file in Cycles, at the strength measured against V-Ray (docs/FORMAT.md, "Photometric web
  in Blender, measured"), where 1.0.x drew each as a spot of 170 degrees at the file's peak (about 144 times the light
  the file sends). EEVEE draws them as point lights of their flux, without the beam (docs/FORMAT.md, "EEVEE's reach
  and the beam"). Cycles on 5.2.0 at 32 samples: 0.148 (0.051 without bounces); on 1.0.2, 0.480.
- Measured in the first gate run (2026-11-29 and 30), before the EEVEE light fix (two light properties, nothing the
  budget or parity tools measure), and not run again:
  - Performance budget (`tools/baseline.py`, 5.2.0, three runs each): scene A 13.2 s wall (12.2 to 13.2), peak
    memory 1.52 GB (1.33 to 1.52; 1.22 before), of 30 s and 2 GB; scene B 14.7 s (14.7 to 14.8), 1.46 GB (1.13
    before), of 102 s and 6 GB.
  - Material parity (the M2 gate's tool), not lower than 1.0.2: scene A 214 of 214, scene B 220 of 220 (both as on
    1.0.2), the fixtures 244 of 244 (1.0.2: 215 of 215).
  - The report against 1.0.2 (5.2.0), counts by class. Scene A: maps without a bitmap below Cellular 9 and Noise 1, now
    none; drawn approximately Cellular 10, Noise 1; peeled VRayBlendMtl 4 and Mix 9, now built (VRay2SidedMtl 4 still
    peeled); 3 web lights a spot, now an IES Texture; a directional spread imported; 137 textures found (134). Scene B:
    without a bitmap below Noise 8, Cellular 4, Gradient Ramp 1, now Gradient Ramp 1; approximated Noise 8, Cellular 4;
    VRay2SidedMtl 10 and Falloff 3 peeled, now built; the camera's exposure applied; 141 textures (133). No grey
    material class in either.
  - Scene C, a third interior (5.2.0): without a bitmap below Checker 1, Gradient Ramp 1, Noise 1, now Gradient Ramp
    1; VRayBlendMtl peeled 2, now 1; a grey Blend now built; 67 textures (64). Its first open answers scale no, as
    on 1.0.2, and exposed no: 9.4 % of its pixels clipped, the same share as 1.0.2's image.

## Version 1.2.0: the gate

The modifier stack evaluated (Smooth, Edit Spline, Edit Mesh, Edit Poly, the FFDs, XForm, Noise) and a TurboSmooth or
MeshSmooth on 3ds Max's polygons, measured on 2026-12-11 on the 1.2.0 release candidate: the add-on as on `main` at
`286a877`, its manifest still 1.1.0 (the release bumps it). Scenes A and B, and scene C, a third interior, as in 1.1.0.
Another machine than the sections above (Windows 10, Intel i5-9400, 32 GB of memory), so 1.1.0 was measured on it too:
compare the times below with each other only.

### Modifiers against 3ds Max

As for 0.0.5: node by node against 3ds Max 2020 dumps of the three scenes (scene C's is new), every object whose
modifiers are all applied or converted, on Blender 5.2.0. Counts are exact, a box matches within 1e-3 in file units
plus 1e-5 of the value. 1.1.0, compared the same way, in brackets.

| | Scene A | Scene B | Scene C |
|---|---:|---:|---:|
| Objects whose modifiers are all applied or converted | 74 (57) | 150 (150) | 579 (329) |
| … vertex count = 3ds Max's | 74 (57) | 150 (150) | 579 (328) |
| … triangle count = 3ds Max's | 72 (56) | 150 (150) | 577 (327) |
| … bounding box = 3ds Max's | 74 (57) | 150 (150) | 579 (328) |

- No object that matched on 1.1.0 misses now.
- Three of the four triangle differences are repeated faces left out (see [SUPPORT.md](SUPPORT.md)). The fourth
  is accepted: an Extrude (with a UVW Map) of a shape that also holds a closed spline of two knots and no area, 1,498
  triangles against 3ds Max's 1,508. 3ds Max adds faces of no area there and splits the caps otherwise; vertices and
  box are equal and the surface is the same. 1.1.0 gives the same.
- By class and what it sits on (objects, all equal but for the triangles above): Smooth on an Editable Poly 217, a
  Cylinder 13, a Sphere 11; Edit Mesh on an Editable Poly 5, an Editable Mesh 4; FFD 2x2x2 on an Editable Poly 6, an
  Editable Mesh 1, an Extrude 1; Edit Spline below an Extrude 9; TurboSmooth on an Editable Mesh 91, an Editable Poly
  8; MeshSmooth on an Editable Poly 51; Shell on an Editable Poly 3; as before, Extrude 36 and UVW Map 396.
- The shading of scene C's 241 objects under a Smooth, by the number of flat triangles, smooth regions and hard
  edges: 240 equal; the other one has 246 repeated faces left out.
- Scene C's TurboSmooth on an Editable Mesh with hidden edges, 20,174 vertices on 1.1.0 against 3ds Max's 13,902, is
  now equal.
- At render iterations: 93 TurboSmooth objects of scene B have 0 iterations in the viewport and 1 in renders, so the
  table does not see their smoothing; one of scene A has 1 and 2, so it sees the first only. Compared at their render
  iterations (3ds Max with its iterations set to them, Blender's viewport levels set to the render levels): 94 of 94
  equal in vertices, triangles, box and flat faces, 90 of them an Editable Mesh; no vertex is more than 0.002 mm from
  the nearest one of 3ds Max's, nor the other way round.
- Not measured here, as no object of the three scenes is evaluated with one: Noise (so there are no statistics of its
  pattern), XForm, Edit Poly, FFD 3x3x3, 4x4x4, FFD(box) and FFD(cyl). The fixtures cover them on the bases
  [SUPPORT.md](SUPPORT.md) names.

### Modifiers not applied

Objects per class; an object with several counts once in each.

| | A 0.0.5 | A 1.1.0 | A 1.2.0 | B 0.0.5 to 1.2.0 | C 1.1.0 | C 1.2.0 |
|---|---:|---:|---:|---:|---:|---:|
| Smooth | | | | | 393 | 149 |
| Edit Mesh | 18 | 18 | 9 | 24 | 2 | 2 |
| Edit Poly | 1 | 1 | 1 | 6 | 11 | 11 |
| Edit Spline | 1 | 1 | 0 | | 16 | 4 |
| Extrude | 0 | 0 | 0 | | 9 | 0 |
| UVW Map | 9 | 9 | 6 | 45 | 11 | 2 |
| FFD 2x2x2 | 9 | 9 | 0 | 1 | | |
| FFD 3x3x3 | | | | | 1 | 1 |
| FFD(box) | | | | 6 | | |
| XForm | | | | | 4 | 4 |
| Noise | | | | 6 | 15 | 15 |
| TurboSmooth | 1 | 1 | 1 | 13 | 1 | 0 |
| Shell | 1 | 1 | 1 | | 3 | 0 |
| Symmetry | 1 | 1 | 1 | | | |
| VRayDisplacementMod, CoronaDisplacementMod, OpenSubdiv | | | | 1 | 12 | 12 |
| **Together** | **41** | **41** | **19** | **102** | **478** | **200** |

Why, in 1.2.0:

- Smooth: an edge exactly at its threshold 133, a face of no area 6, on a shape without an Extrude 9, above a Shell or
  TurboSmooth kept as a Blender modifier 1.
- Edit Mesh: above a polygon of five or more corners 25, a modifier context that is not a rotation and a translation
  5, moves on an extrusion 3, on a primitive 1, above a displacement 1.
- UVW Map: above an Edit Mesh that is not applied 30, switched off 19, above a TurboSmooth 2, on a shape 2.
- Edit Poly: on an extrusion 10, Remove Edge 6, on a shape 1, above an OpenSubdiv 1. Edit Spline: a knot that went
  to another place in the spline 4.
- Noise: above a kept Shell or TurboSmooth 15, switched off 6. FFD(box) 6 and FFD 2x2x2 1: above a kept TurboSmooth or
  Shell. FFD 3x3x3: above a displacement. XForm: on shapes 3, on a helper 1.
- TurboSmooth: switched off 7, above an FFD(box) 6, on a shape 1. Shell and Symmetry: on a shape.
- VRayDisplacementMod 1, CoronaDisplacementMod 11, OpenSubdiv 1: classes MaxDrop does not evaluate (the two
  displacement modifiers are planned, see [SUPPORT.md](SUPPORT.md)).

### Budget, first open and materials

`tools/baseline.py` on Blender 5.2.0, three runs each (scene C one), the slowest given; 1.1.0 in brackets:

| | Budget | 1.2.0 (1.1.0) |
|---|---:|---:|
| Scene A wall time | 30 s | 16.8 s (15.8 s) |
| Scene A import time (operator) | | 15.3 s (14.5 s) |
| Scene A peak memory | 2 GB | 1.48 GB (1.47 GB) |
| Scene B wall time | 102 s | 20.8 s (19.9 s) |
| Scene B import time (operator) | | 19.5 s (18.4 s) |
| Scene B peak memory | 6 GB | 1.42 GB (1.42 GB) |
| Scene C wall time | | 27.4 s (24.9 s) |
| Scene C import time (operator) | | 25.8 s (23.4 s) |
| Scene C peak memory | | 2.37 GB (2.34 GB) |

- Scene B has 11,712,527 polygons (11,859,734): the triangles below a TurboSmooth are joined into 3ds Max's polygons.
- First open (`tools/first_open.py`) on 5.2.0, 4.5.16 and 4.2.23: every answer yes for scenes A and B on all three, the
  same modifier counts on all three. Mean luminance on 5.2.0 0.079 and 0.335, clipped 0.2 % and 0.06 %, 137 and 141
  textures found, none missing, as in 1.1.0. Scene C (5.2.0) answers exposed no (8.9 % clipped) and scale no, the two
  it answered no in 1.1.0.
- Material parity (the M2 gate's tool), not lower than 1.1.0: scene A 214 of 214, scene B 220 of 220, the fixtures 265
  of 265 (244 of 244).

## Version 1.3.0: the gate

The World from a scene's environment, the VRaySun by its height, and Corona's lights, sun, sky and exposure, measured on
2026-12-24 on the 1.3.0 release candidate: the add-on at `6c5bca3`, its manifest still 1.2.0 (the release bumps it). The
machine of 1.2.0's gate. Scenes A, B and C have a black environment and no Corona light, so they show that nothing else
changed; the new rules are measured on the fixtures.

The answer is yes, by the owner's acceptance of one miss (2026-12-24): a CoronaLight of cylinder shape did not pass. It
is still outside 5 % of Corona, and 1.3.0 ships it as a documented approximation ([SUPPORT.md](SUPPORT.md), and a line
in the report for each). A better version is the bead maxdrop-em3.172, after 1.3.0. Every other rule judged passed; what
was not judged or not measured is listed below the table of the fixtures.

### Scenes A, B and C

- First open (`tools/first_open.py`) on 5.2.0, 4.5.16 and 4.2.23, scene C on 5.2.0: every answer as in 1.2.0 (A and B
  all yes on all three; C exposed no and scale no). No "World:" line in the report and the scene's World left alone;
  the same objects, lights, modifiers, polygons and textures.
- Mean luminance on 5.2.0 0.079 (A), 0.335 (B) and 0.443 (C), clipped 0.2 %, 0.06 % and 8.9 %, as in 1.2.0. The
  images of A and C are those of 1.2.0, pixel for pixel.
- Scene B's VRaySun, 25.7 degrees high in the override color mode, has 0.753 of its strength in 1.2.0 and the same
  white. The view hardly sees it: on 5.2.0 0.13 % of the image's values differ, none by more than 0.016, and the mean
  and the clipped share stay 0.335 and 0.06 %.
- Material parity (the M2 gate's tool), not lower than 1.2.0: scene A 214 of 214, scene B 220 of 220, the fixtures 277
  of 277 (265 of 265).

`tools/baseline.py` on Blender 5.2.0, three runs each (scene C one), the slowest given. In brackets 1.2.0 as its gate
measured it; run again between these it took 16.7, 21.2 and 27.4 s (scene A's other two runs now: 17.2 and 16.7 s):

| | Budget | 1.3.0 (1.2.0) |
|---|---:|---:|
| Scene A wall time | 30 s | 18.2 s (16.8 s) |
| Scene A import time (operator) | | 16.8 s (15.3 s) |
| Scene A peak memory | 2 GB | 1.48 GB (1.48 GB) |
| Scene B wall time | 102 s | 21.2 s (20.8 s) |
| Scene B import time (operator) | | 19.7 s (19.5 s) |
| Scene B peak memory | 6 GB | 1.42 GB (1.42 GB) |
| Scene C wall time | | 27.3 s (27.4 s) |
| Scene C import time (operator) | | 25.8 s (25.8 s) |
| Scene C peak memory | | 2.37 GB (2.37 GB) |

### Worlds and lights against V-Ray, Corona and 3ds Max

Each fixture imported with the default options and rendered in Cycles on 5.2.0 (no denoising, linear pixels, the mean of
the 8 x 8 center pixels): a white diffuse floor, and for a World also a mirror, an IOR 1 refraction and the camera. The
number is MaxDrop's over the reference, the channel farthest from 1; a rule passes within 5 %. The references are the
rows of [FORMAT.md](FORMAT.md)'s "measured" sections, scaled to the fixture's color, multiplier and size (vray_dome's
floor: its image's mean, as V-Ray lights a floor with it, x 2). Corona's rows are times 1.43: Light Strength's default
fits V-Ray, 1 fits Corona.

The fixtures are saved with the gamma off, where a renderer's pixel is the value shown and MaxDrop decodes a swatch. So
the reference is taken times the decoded swatch ("as imported"), and once more the file is read as with the gamma on and
compared with the renderer's own pixel. "Shown" is what the floor shows as imported over what the renderer shows: it is
not 1 where a multiplier is not 1, nor under an image of light and dark parts; [SUPPORT.md](SUPPORT.md) states both.

| Fixture | Source | As imported | Gamma on | Shown, red green blue |
|---|---|---:|---:|---|
| vray_dome (control) | a texture, half a sphere, x 2 | 0.956 | 0.975 | |
| environment_color | background, Scanline: seen, no light on the floor | 0.999 | 1.000 | 1.00 1.00 1.00 (camera) |
| environment_vray_color | background, V-Ray | 0.999 | 1.000 | 1.00 1.00 1.00 |
| environment_vray_map | Bitmap, V-Ray | 0.975 | 0.975 | 1.46 1.45 1.46 |
| environment_dome | dome x 1.6 (floor, mirror), background (glass, camera) | 0.999 | 1.000 | 0.78 0.77 0.77 |
| environment | V-Ray's overrides x 1.7, 0.6, 2.2, the colors (its images are not there) | 0.999 | 1.000 | 0.77 0.75 0.74 |
| environment_owner | a Skylight under V-Ray, black: no World | none made | | |
| environment_sky | Skylight x 1.5, Scanline | 1.000 | 1.000 | 0.80 0.80 0.80 |
| | VRaySun, 54.2 degrees | 1.000 | 1.000 | |
| lights_standard | Skylight x 0.7, Scanline | 1.000 | 1.000 | 1.22 1.22 1.22 |
| | VRaySun, 54.2 degrees | 1.000 | 1.000 | |
| daylight_vray | VRaySun, 15.0 degrees | 1.001 | | |
| corona_lights | Corona's color and its three overrides | 1.000 | 1.000 | |
| | 14 CoronaLights: sphere, rectangle, disk, lm, cd, lx, Kelvin, texture, scaled… | 1.010 | 1.010 | |
| | **the cylinder, as it stands; turned to lie** | **19; 0.78** | | |
| | CoronaSun, direct | 1.000 | 1.000 | |
| corona_environment | CoronaSky, 20 degrees, the mean | 1.008 | | |

- The cylinder is the miss the owner accepted. It is a point light, which shines evenly, and has the right power in all;
  Corona's shines from its side only. The fixture's has radius 4 and height 40 mm. In Corona's own setup (radius 50,
  height 400 mm, 1 m above the floor) the floor under a lying one gets 0.83 of Corona's light in every unit (0.84 in
  FORMAT.md, from an earlier render: 9.910 for 9.869), under a standing one 9.869 for 0.0323. Weighing the light by the
  sine of the angle from the axis was tried and taken back: 1.06 lying, but still 0.730 for 0.0323 standing, and a node
  scaled unevenly then loses the power it has now (0.80 of it at 1, 1, 2). The report has a line for each cylinder.
- Not judged. daylight_vray's sky: 15 degrees is not a measured height; its floor is 1.016 of the value half way between
  10 and 20 degrees, and with its sun moved to 10, 20 and 45 degrees 1.000 of V-Ray's. Straight up it is 0.941 1.498
  2.496 (V-Ray about 0.98 1.42 2.46). corona_environment's sky by channel is 5.018 6.820 9.318 against 5.125 6.843
  9.016, straight up 1.603 2.753 5.192. lights_standard's sky lights nothing (Scanline); straight up it is 2.867 3.842
  6.250.
- Not measured, so not compared: the CoronaSun of corona_environment, 20 degrees high under a turbidity of 3.5 (11.203
  7.880 4.793; read at turbidity 2.5, a measured row, 0.999), and a CoronaLight of directionality 0.7 (as a light of
  200 mm 117 times an even one below it, between Corona's 89 at 0.65 and 152 at 0.75).
- Known and a line in the report: a CoronaLight that emits on both sides lights only the side it faces (Corona 0.72 on
  the other, x 1000).
- Outside 5 % too, on an extra test and not a fixture as it is. An image under V-Ray's GI override, put beside a copy
  of the fixture environment (one color, 51 102 153): with the gamma on 1.000; with it off 0.12 0.64 0.94, as a
  VRayBitmap's curve applied twice is drawn as a power of 5, right within 0.008 of the value but not in the dark. As
  the environment's Bitmap with the gamma on it is 1.14 1.00 0.98 of V-Ray's, which decodes by the power 2.2 where
  Blender uses the sRGB curve. Both curves are older than 1.3.0, drawn on materials the same; the World that uses them
  is new.

## Version 1.4.0: the gate

Proxies, displacement, exposure controls and the cylinder CoronaLight, measured on 2026-12-25 and 26 on the 1.4.0
release candidate: the add-on at `4a1a2cf`, its manifest still 1.3.0 (the release bumps it); the proxies' cap once more
at `553ec03`, which changes nothing else that is measured here (scene A again: 16.3 s, 1.50 GB). The machine of 1.3.0's
gate, Blender 5.2.0 where no version is named.

The answer is yes. One proxy of the fixtures does not match what 3ds Max shows: FixtureVoxFramesAnim plays its file from
another frame, and MaxDrop builds every file's first frame and says so in a line. That is the rule put back to a line,
as the gate allows, not 0 differences. Three things are for the owner to know:

- **Most real proxy files are not read.** Of the 66 `.vrmesh` files of two downloaded scenes 64 have an older layout,
  which V-Ray 5.2 opens and MaxDrop refuses with a line ("Two scenes with proxies" below).
- Nine materials of scene C move their whole surface, by 6 to 22 mm on ornaments 9 to 32 cm tall, which look swollen.
  V-Ray renders them as fat ("What displaces" below).
- Where a surface moves, a sharp edge opens or follows one side ("Sharp edges" below).

### Scenes A, B and C

- First open (`tools/first_open.py`) on 5.2.0, 4.5.16 and 4.2.23, scene C on 5.2.0: every answer as in 1.3.0 (A and B
  all yes on all three; C exposed no and scale no). The same objects, lights, placeholders and polygons. One texture
  more in A (138), one in B (142), three in C: the height maps. The report's counts balance.
- Mean luminance 0.079 (A), 0.335 (B) and 0.443 (C), clipped 0.2 %, 0.06 % and 8.9 %, as in 1.3.0.
- The images beside 1.3.0's, same camera: B is the same pixel for pixel; in A 0.003 % of the pixels differ by more than
  1/255; in C 1.0 %. With the displacement taken out A and B are 1.3.0's, and what is left in C (0.44 %) is one object:
  the FFD 3x3x3 and the Edit Mesh above its displacement modifier are applied now. Its box is within 0.005 mm of 3ds
  Max's, where 1.3.0's was 53 mm off.
- Modifiers: only that object's two changed from left out to applied. Scene B's one displacement modifier (2D) is a
  line: its Bitmap names no file. So nothing is subdivided, and there is no face count at render levels to measure.
  Scene C's eleven are Corona's in a V-Ray scene: a line each.
- Material parity (the M2 gate's tool), not lower than 1.3.0: scene A 214 of 214, scene B 220 of 220, the fixtures 325
  of 325 (277 of 277).

`tools/baseline.py`, three runs each (scene C one), the slowest given, in brackets 1.3.0 as its gate measured it:

| | Budget | 1.4.0 (1.3.0) |
|---|---:|---:|
| Scene A wall time | 30 s | 16.4 s (18.2 s) |
| Scene A import time (operator) | | 15.1 s (16.8 s) |
| Scene A peak memory | 2 GB | 1.50 GB (1.48 GB) |
| Scene B wall time | 102 s | 21.5 s (21.2 s) |
| Scene B import time (operator) | | 19.7 s (19.7 s) |
| Scene B peak memory | 6 GB | 1.43 GB (1.42 GB) |
| Scene C wall time | | 27.1 s (27.3 s) |
| Scene C import time (operator) | | 25.6 s (25.8 s) |
| Scene C peak memory | | 2.37 GB (2.37 GB) |

### What displaces

The materials with a displacement map switched on. "Moves" is the method Displacement and Bump, "bump only" shades; the
move is the longest one, the edge the mean edge of the coarsest mesh that has the material.

| Scene | Moves | Bump only | Not converted (a line or a count) |
|---|---|---|---|
| A | 1: 0.93 mm, edge 10.4 mm | 1: 37.4 mm, longer than the edge of 5.35 mm | 0 |
| B | 0 | 1: 0.66 mm, edge 6.65 mm, an object's scale of 1.27 | 3: two maps that come to one color, a VRayFastSSS2 |
| C | 9, all one color (0.502): 6.3 to 21.5 mm, edges 0.99 to 12.8 mm | 4: two for a scale of 0.51 to 0.65 (0.65 and 0.33 mm), two longer than the edge (33.7 mm for 5.78, 31.6 mm for 5.09) | 2 that no face uses |

None passes the rule of maxdrop-r9a.20, and none was skipped.

Eight objects of scene C were rendered in V-Ray 5.2 with the displacement on and off, from one side, and their outlines
compared with Blender's (the shared area over the joint one, 1 is the same). Off: 0.992 to 0.999.

| Object | V-Ray's outline, off and on | Blender's, on | Shared, on |
|---|---:|---:|---:|
| 1, moves | 191 to 279 cm² | 280 cm² | 0.997 |
| 2, bump only (scale) | 198 to 199 cm² | 198 cm² | 0.994 |
| 3, moves | 17.0 to 34.5 cm² | 34.6 cm² | 0.999 |
| 4, moves | 125 to 298 cm² | 298 cm² | 0.998 |
| 5, moves | 45.9 to 73.3 cm² | 73.6 cm² | 0.993 |
| 6, moves | 257 to 336 cm² | 337 cm² | 0.999 |
| 7, its main material bump only, another moves | 259 to 339 cm² | 259 cm² | 0.763 |
| 8, as 7 | 234 to 320 cm² | 250 cm² | 0.754 |

So the rule for one color is V-Ray's on real objects. Objects 7 and 8 show the price of the other rule: V-Ray moves the
main material by up to 34 mm, MaxDrop only shades it, its mesh being too coarse (a line in the report), while a second
material on the same object, of one color, moves by about 17 mm.

### Fixtures against V-Ray, Corona and 3ds Max

| Fixture | Rule | Result |
|---|---|---|
| proxies, proxy_voxels, corona_proxy | the mesh against 3ds Max's: vertices, faces, mapping | 15 of 16 proxies 0 differences (positions within 0.0001 units); FixtureVoxFramesAnim is 10 units off: its playback is not followed, a line |
| displacement_vray, _dense | the Displace modifier, 5 heights each, 0.05 mm | 17 of 18 within 0.002 mm; FixtureDVUneven, scaled unevenly, 5.33 for 4 mm: approximated, a line |
| displacement_corona, _dense | the same | 11 of 11 within 0.003 mm |
| the dense plane with a displacing material, Cycles | 5 % of the move or 0.05 mm | V-Ray 0.024 mm, Corona 0.021 mm off, with the method set by hand; as imported both are bump only, their moves being longer than the edge of 0.6 mm |
| a slot of one color, Cycles | the same | V-Ray 0.866 for 0.866 mm, Corona 2.500 for 2.499 mm |
| exposure_control | the factor, 0.1 % | 1.8614 for 1.8614; the other camera 11.634 for 11.634 |
| exposure_vray | the factor, 0.1 % | 0.63662 for 0.63662, mode 105, the one the file has |
| corona_lights, the cylinder | 5 % | lying 1.000, standing 1.014; in Corona's own setup lying 0.995 to 1.000 in the four units, standing 1.007 |

- Not compared: a height map on the slot of a box of 12 faces. MaxDrop adds no mesh detail for a slot, so only its
  corners move ([SUPPORT.md](SUPPORT.md)).
- A displacement modifier that is a line in the report, so nothing moves: a map of one color (Corona moves it by 2.5 to
  5 mm, V-Ray by 5), no map, the material's map, vector displacement, a Checker.
- Not measured, each stated in [SUPPORT.md](SUPPORT.md): a material and a renderer of another pairing than those listed
  there, a Standard with another shader, a map other than the renderer's own color that comes to one color, the slots of
  a scene whose V-Ray switch is off, a map read with the scene's gamma off (modifiers), the sub-meshes a Corona proxy
  hides, whether Corona's cylinder blocks other lights.

The proxies' cap (10 x 2^20 face corners), `tools/baseline.py`, one mesh of 3,495,000 triangles, no vertex shared, three
mapping channels: `.vrmesh` 12.7 s and 1.71 GB, `.cgeo` 13.3 s and 1.91 GB of committed memory (1.63 and 1.80 GB peak
working set). The scene has another proxy of the `.vrmesh`, flipped, and two more of the `.cgeo` in other units: they
are refused with a line, the `.cgeo` stays in memory until they are. A `.cgeo` with a normal of its own per corner
peaked at 2.06 GB; the normals now count too, and such a mesh is refused past 2.62 million triangles (1.62 GB there).

### Two scenes with proxies

Downloaded scene packs (`.rar`), each opened by MaxDrop itself, in brackets 1.3.0, which makes a placeholder of every
proxy:

| | Proxy scene 1 | Proxy scene 2 |
|---|---:|---:|
| `.vrmesh` files; read; refused | 17; 1; 16 | 49; 1; 48 |
| VRayProxy nodes; built | 2292; 27 | 204; 4 |
| Objects | 3068 (3068) | 5580 (5580) |
| Polygons | 4,068,670 (1,896,250) | 9,935,152 (5,407,968) |
| Wall time | 8.7 s (7.1 s) | 28.0 s (24.9 s) |
| Peak memory | 0.40 GB (0.38 GB) | 1.25 GB (1.17 GB) |

- Every refused file starts with `vray`, the layout of older V-Ray versions; MaxDrop reads the one V-Ray 5.2 writes.
  V-Ray 5.2 opens all 66. The report names each file with the reason, and its nodes stay placeholders.
- The two files that are read (80,460 and 1,131,796 triangles) have 3ds Max's vertices, faces, box and vertex sum, and
  no note.
- The cap is not met. All the files of a scene together hold 2.61 and 3.03 million triangles; the cap is 3.5 million, less
  where a file has more than three mapping channels or is used at several scales.
- The images beside 1.3.0's: some low plants more in scene 1, one kind of tree more in scene 2. No traceback, no hang.
- Materials that displace in proxy scene 2: none moves, 1 bump only; none in proxy scene 1.

### Sharp edges

A box of 10 mm whose slot has one color, as imported, seen from a corner:

| | The renderer itself | Cycles 5.2 | Cycles 4.2, EEVEE 5.2 |
|---|---|---|---|
| V-Ray's (moves 0.87 mm) | open, each side up by the move | closed: top and bottom move, the sides do not | open: each side out by 0.87 mm |
| Corona's (moves 2.5 mm) | closed, corners along the mean normal | the top lifts off by 2.5 mm, the sides lean outward | open: each side out by 2.5 mm |

Corona's boxes are the worst case: Corona keeps them closed and every Blender engine opens them. In scene C (V-Ray) the
swollen ornaments show dark seams where parts meet; on the two looked at closely V-Ray's render has them at the same
places.

## Version 1.5.0: the gate

Primitives of older files, shapes, compounds, helpers, proxies of the older layout with previews, V-Ray's utility maps,
ramps and tiles, real-world scale, Particle Flow and selection sets, measured on 2026-12-30 on the 1.5.0 release
candidate, its manifest still 1.4.0 (the release bumps it), beside 1.4.0 (its tag) measured again under the same
conditions. The census and the fixtures at `4ab8562`; scenes A, B and C, the proxy scenes and the budgets at `99c0e14`,
which only adds a line to the report. The machine of 1.4.0's gate, Blender 5.2.0 where no version is named. The moves
were written down before anything was measured.

The answer is yes. Four results are not as they were written down, and the owner should know them. Why none is a no:

- **9 proxy files that 1.4.0 built whole are a preview now**, without UVs and smoothing (315 proxies in 5 scenes): their
  textures no longer lie as they did. This is a step back for them, not foreseen: files of the older layout are read, so
  they count toward the budget of 10.5 million face corners, and later files of the scene pass it. The gate's condition,
  every proxy past the budget a mesh or a preview, holds. Counted proxy by proxy; 7,951 others that were empties are a
  mesh or a preview. Each such file is named in the report, and the import option Proxies: All builds it whole.
- **344 of the 893 Extrudes that sat above an unread shape are still not applied.** The shape below is read now, but
  most have an Edit Spline made on several splines at once between the two, the others an FFD or a Bend. They were
  empties and are curves, with the line 1.4.0 has for that: less than expected, nothing lost. 474 are applied, 75 are
  above shapes that are still not read.
- **An image that is not tiled is black outside itself**, as in 1.4.0, where V-Ray shows the material's own color: a
  miss of a rule older than this version, put back to a line in the report, as the gate allows. The line names an
  image that alone is a base color; below another map there is none. 101 maps in 28 scenes of the census get it, over
  all materials of the files, used or not.
- One V-Ray dirt map that was expected in scene C is on a material no face uses: neither version draws it.

### Scenes A, B and C, against 1.4.0

- First open (`tools/first_open.py`) on 5.2.0, 4.5.16 and 4.2.23, scene C on 5.2.0: every answer as in 1.4.0 (A and B
  all yes on all three; C exposed no and scale no). The report's counts balance.
- Object by object (place, parent, mesh, UVs, material IDs, modifiers, collections; lights and cameras with their
  values) nothing differs but the 416 nodes of B, with their 2 layers, and the 4 Stars of C. Six materials do: those of
  the maps below. Textures found (138, 142, 70) and missing (0): the same.

| | A | B | C |
|---|---|---|---|
| Objects (1.4.0) | 746 (746) | 1835 (2251): 416 Particle Flow nodes not placed | 2353 (2353) |
| Placeholders (1.4.0) | 2 (2) | 0 (416) | 0 (4): 4 Stars are curves |
| Maps built as nodes now | 2 VRayDirt, one approximated; 2 VRayCompTex | 1 Gradient Ramp | 1 Gradient Ramp without its noise |
| Pixels that differ from 1.4.0's image by more than 2/255 | 0.003 % | none | 0.7 %: the Stars, and the 2 objects with the Gradient Ramp |
| Mean luminance; clipped (1.4.0) | 0.079; 0.2 % (the same) | 0.335; 0.06 % (the same) | 0.443; 8.9 % (the same) |

- In A two CoronaTriplanar below the VRayCompTex are reached now and peeled, a line. No map with Real-World Map Size,
  Tiles or a VRayEdgesTex moves in the three.
- Material parity (the M2 gate's tool): scene A 214 of 214, scene B 220 of 220, the fixtures 393 of 393 (325 of 325).
  The flags of a Gradient Ramp are not compared there: 3ds Max reports none.

`tools/baseline.py`, three runs each (scene C one), the slowest given, in brackets 1.4.0 measured in turn with it. No
other Blender or 3ds Max ran, 24.6 to 24.9 GB of memory were free:

| | Budget | 1.5.0 (1.4.0) |
|---|---:|---:|
| Scene A wall time | 30 s | 17.3 s (17.3 s) |
| Scene A import time (operator) | | 16.0 s (16.0 s) |
| Scene A peak memory | 2 GB | 1.50 GB (1.50 GB) |
| Scene B wall time | 102 s | 21.8 s (22.3 s) |
| Scene B import time (operator) | | 19.9 s (21.0 s) |
| Scene B peak memory | 6 GB | 1.43 GB (1.42 GB) |
| Scene C wall time | | 27.5 s (27.5 s) |
| Scene C import time (operator) | | 26.0 s (26.0 s) |
| Scene C peak memory | | 2.37 GB (2.36 GB) |

### Two scenes with proxies, against 1.4.0

The packs of 1.4.0's gate, each opened by MaxDrop itself with the default options:

| | Proxy scene 1 | Proxy scene 2 |
|---|---:|---:|
| `.vrmesh` files; read (1.4.0) | 17; 17 (1) | 49; 49 (1) |
| VRayProxy nodes; built, all from the file itself (1.4.0) | 2292; 2292 (27) | 204; 204 (4) |
| Objects | 3068 (3068) | 5580 (5580) |
| Placeholders | 3 (2274) | 0 (328) |
| Polygons shown | 394,027,923 (4,068,670) | 23,515,019 (9,935,152) |
| Polygons of the meshes, each counted once | 3,173,195 (635,686) | 5,567,078 (3,670,284) |
| Wall time | 11.2 s (6.6 s) | 29.4 s (25.4 s) |
| Peak memory | 0.86 GB (0.41 GB) | 1.57 GB (1.29 GB) |

- The peak is 0.45 and 0.28 GB above 1.4.0's; the budgets promise at most 2 GB. No traceback, no hang.
- The two files 1.4.0 read keep their vertices and faces (66,681 and 80,460; 860,438 and 1,131,796).
- The other placeholders gone are ChamferBoxes (6 and 6), Boxes (95) and Cylinders (27). One proxy file of scene 2 has a
  wrong checksum, a line.
- The images beside 1.4.0's: scene 1 has its trees' leaves, shrubs, flower beds and reeds, where bare trunks stood;
  scene 2 its street trees and flower pots, and the joints of its brick walls (Tiles).

The scene of the census with the most proxy corners past the budget (24.9 million in 28 files), with its maps:
99.5 s and 4.59 GB (1.4.0: 92.3 s, 4.42 GB), 188 placeholders to 0. The one whose previews pass their own budget too
(2,318 proxies): 18.2 s and 1.23 GB (17.4 s, 1.13 GB), 166 placeholders to 6.

### The census, against 1.4.0

The reader and the conversion alone, no Blender: 335 files of downloaded packs, 331 distinct. All read to the end in
both, no new limit met; the peak 2.02 GB (2.01 GB).

The pass took 3,677 s of reading, 1.4.0's on another day 2,565 s; its longest file 163 s, 1.4.0's 115 s. Other programs
held up to 10 GB of the memory during the pass, so 14 of the files that had become slowest were read again, alone, both
versions in turn: 445 s against 435 s together, the longest 110 s (109 s), the most slowed 30.0 s for 26.2 s and 6.9 s
for 6.0 s.

| | 1.4.0 | 1.5.0 |
|---|---:|---:|
| Placeholders | 29,911 in 177 scenes | 2,580 in 75 |
| Objects of older files' primitives with "no parameter block" | 15,400 in 88 | 0; 7 Cylinders of 6 objects with an animated parameter, a line each |
| Text | 914 in 40 | 114 in 8: 65 objects without stored outlines, a line each; 303 of the older layout in 24 scenes are built, a line each |
| ChamferBox, ChamferCyl | 294, 629 | 0, 0 |
| Helix, Star, Donut | 30, 34, 20 | 0, 0, 0 |
| VRayPlane, Point | 33, 56 | 0 (33 meshes, a line each), 0 |
| ProBoolean | 178 in 13 | 5 in 2: their stored mesh does not hold at frame 0 |
| Boolean, both classes | 219 | 194; 25 built in 4 scenes |
| Particle Flow nodes placed | 1,897 in 19 | 0, counted |
| VRayProxy as placeholders | 8,273 in 34 | 326 in 3: 324 name a file the pack lacks, 2 are past the previews' budget |
| Modifiers applied; converted; left out | 100,169; 11,740; 113,986 | 103,668; 12,481; 109,766 |
| Bitmaps with "no file" | 994 in 136 scenes | 734 in 66; 14 of them, in 9 scenes, are of maps 1.4.0 did not reach |
| Edit Poly "node data is not a container" | 76 | 0 |
| Textures found; missing | 20,182; 118 | 20,938; 120: the 2 are of a file without a file list |
| Gradient Ramp not used | 225 | 0; 15 without their noise |
| Tiles not used or peeled | 121 | 0; 96 approximated |
| VRayDirt peeled | 315 | 5; 147 approximated |
| VRayCompTex peeled or not used | 50 | 8; 11 approximated |
| VRayEdgesTex not used | 48 | 16; 36 approximated |
| Maps with the line on real-world scale | 616 | 8 |
| Named selection sets described | 0 | 27 in 11 scenes |

- Of the 25,593 VRayProxy nodes 21,617 are the file's mesh and 3,624, in 15 scenes, its preview. No file is refused for
  its layout or a hidden channel. The 26 CProxy nodes that name a `.vrmesh` stay empties.
- The Booleans not built, by reason: 112 an Edit Mesh above an operand, 37 no operand B, 28 an operand that is a shape,
  9 another modifier, 6 more than 8 inside each other or an operand's class, 2 the newer Boolean class.
- Lights, cameras and controllers: unchanged. No kind of line that no change of this version explains.
- Two scenes whose dome light has a VRayCompTex over its image, imported in Blender: an Environment Texture with that
  image in the World of both, as in 1.4.0.

### Fixtures against 3ds Max and V-Ray

`tests/blender/run.py` passes on 4.2.23, 4.5.16 and 5.2 with the same counts, and beside it on 5.2, from the imported
file:

| Fixture | Rule | Result |
|---|---|---|
| primitives_2017 | the mesh against 3ds Max's: vertices, faces, mapping, material IDs, hard edges | 22 of 22 and the Text 0 differences; the animated Cylinder is an empty with its line |
| parametric_objects | the same; the curves' knots | 8 ChamferBoxes and ChamferCyls, 3 Texts, 3 Helixes, 3 Stars, 2 Donuts: 0 differences, knots within 6.6e-5 units |
| compounds_helpers | ProBoolean's mesh; Points, VRayPlane, sets | 0 differences; displays, sizes and members right |
| the same, Boolean | within 5e-4 units, volume within 1e-4 | 5 of 5, moved and turned too: at worst 6.3e-5 units and 8.8e-6 on 5.2 and 4.5, 6.8e-5 and 8.3e-6 on 4.2 |
| particle_flow | nodes not placed | only the floor is placed, the rest counted |
| proxy_layouts | the mesh | 3 of 3 0 differences; with the budget at 1 corner two previews of 12 faces and two lines |
| realworld_maps, Cycles | the color at 200 points a box | 7,680 of 8,400 right; the other 720, outside FixtureRWBitmapOnce, are black for white, a line |
| procedurals_more, Gradient Ramp, Cycles | 2/255 | 9 of 10 within 0.73/255; FixtureRampNoise 33/255 at worst, 8.6 on average: the noise is not converted, a line |
| procedurals_more, Tiles, Cycles | 2/255 | 5 of 6 exact; FixtureTilesVariance's tiles have other random tones, by a factor of 0.79 to 1.17 |
| vray_utility_maps, VRayDirt, Cycles | 0.02 a strip; an approximate one 0.05 in the mean of a channel | 6 of 10 within 0.0006 a strip; by another falloff or distribution 0.018, 0.012, 0.015 and 0.047 in the mean (0.043, 0.051, 0.054 and 0.113 a strip), a line each |
| vray_utility_maps, VRayCompTex, Cycles | 1/255 | 10 of 10 within 0.003/255 |
| vray_utility_maps, VRayEdgesTex in a bump slot, Cycles | the angle of the normal | 5.7 degrees off at worst, 1.6 on average, 1.3 beyond the thickness: approximate |

Approximate, or not measured, each with its fallback in [SUPPORT.md](SUPPORT.md): the noise of a Gradient Ramp, a Tiles'
random tones, a VRayDirt's distribution other than 1 and falloff other than 0, a VRayEdgesTex, a proxy's preview, a
VRayPlane's side, a Boolean's faces (its solid is compared), the older layout of a Text, real-world scale with a U or V
angle, cropped or in another plane, the color outside an image under Corona or in another slot.

## Reproduce

```powershell
python tools\baseline.py --blender "<blender.exe>" --profile "<scratch>\profile" --label "scene A" `
    --out "<scratch>\scene_a.json" "<path>\scene.max"
```

Keep `--out` outside the repository: the JSON holds counts only, but Blender's console log written next to it
(`<out>.log`) names objects and texture files of the scene. Besides the measurements and `counts`, the JSON's
`import_report` holds the counts of the operator's `Imported ...` line (objects, meshes, curves, materials,
placeholders, Particle Flow nodes not placed, modifiers not applied, textures missing, approximated, material
problems, issues). The skipped and
failed nodes of the 0.0.1 table came from lines the inherited engine printed; the tool no longer reads them.

The first open:

```powershell
python tools\first_open.py --blender "<blender.exe>" --profile "<scratch>\profile" --label "scene A" --tag 52 `
    --out "<scratch>\first_open" "<path>\scene.max"
```

It prints its JSON (counts, class names, issue kinds and a yes or no per question) and exits 0 when every answer is
yes. The images and the log it writes beside the JSON show and name the scene: keep `--out` outside the repository
too.

The benchmarks (each prints its ratios and limits):

```powershell
python -I -m unittest discover -s tests -p test_perf.py -v
$env:BLENDER_USER_RESOURCES = "<scratch>\profile"
& "<blender.exe>" --background --factory-startup --python-exit-code 1 --python tests\blender\bench.py
```

The second prints `BENCH PASSED` (exit 0) or `BENCH FAILED` (exit 1).
