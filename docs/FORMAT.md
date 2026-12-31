# The .max format, as far as MaxDrop has verified it

What MaxDrop's reader (`maxdrop/reader/`) relies on, written down only once a committed fixture shows it. Each fact
names the fixture (`tests/fixtures/<name>.max`, whose 3ds Max oracle is `<name>.oracle.json`, see
[ORACLE.md](ORACLE.md)); the tests named here keep the facts true. Every fixture was saved by 3ds Max 2020 (file
version 22000), in its own format but saved_as_2017 and primitives_2017 (format 19000), saved_as_2018 and
saved_as_2019 (20000, 21000). What only other files have shown is listed under [Open](#open), not here.

## Chunks

- A chunk is a `u16` id and a `u32` size that counts the 6-byte header; bit 31 of the size marks a container,
  whose payload is more chunks. Every chunked stream of every fixture (`Scene`, `ClassDirectory3`,
  `DllDirectory`, `Config`, `ClassData`, `VideoPostQueue`) indexes to the bottom with this rule
  (`tests/unit/test_chunks.py`).
- Strings are UTF-16LE without a terminator (node names: `0x0962`, below). A file of 3ds Max 2012 or older
  may write the same chunks as 8-bit text: see [Strings of older files](#strings-of-older-files).

## Class directory

- `ClassDirectory3` holds one `0x2040` container per class: `0x2060` = `i32` dll index, `u32` classA, `u32`
  classB, `u32` superclass; `0x2042` = the class name. The class index counts the `0x2040` entries from 0.
  box_poly_standard: Editable Poly = `(0x1BF8338D, 0x192F6098)`, superclass `0x10`, `epoly.dlo`
  (`tests/unit/test_classdir.py`).
- A ClassID is unique only with its superclass: Standard (material, `0xC00`) and RootNode (`0x1`) are both
  `(2, 0)` in every fixture.

## Scene stream: the object index

- The `Scene` stream is one top-level container, id `0x2025` in every fixture of the 2020 format (the others:
  below). Its children are the objects of
  the scene: the **object index** is a child's position, the child's chunk id is its **class index** into the
  class directory. Every child id of every fixture is a valid class index (`test_classdir.py`,
  `tests/unit/test_scene.py`).
- The root container's id follows the format the file was saved in: `0x2022` saved_as_2017, `0x2023`
  saved_as_2018 and saved_as_2019, `0x2025` 3ds Max 2020 (the oracle's `file_version`; `tests/unit/test_census.py`).
  The children read the same way under all three (every check of `test_scene.py` runs on the saved_as fixtures).
- Most objects are containers. Two per fixture are empty leaf chunks (TVNode and Reaction Manager in
  hierarchy): they hold no references.

## References

An object points to others by object index.

- `0x2034`: an `i32` array; the position is the reference slot, `-1` an empty slot. ViewportManager in
  hierarchy: `[0, -1]`; a node's Position/Rotation/Scale: three entries in every fixture, its Editable Poly two,
  the Editable Mesh of editable_mesh one.
- `0x2035`: a `u32`, then `(u32 slot, i32 index)` pairs. The first value is the number of reference slots: 16
  for Node and RootNode, 48 for Texmaps and 2 for Bezier Float, Bezier Scale, Bezier Color, Boolean Controller and
  Grid Reference in every fixture, 2 for MtlBaseLib in stack_basic, the point count for the curve of a Custom
  Curve Control (nameless in the class directory: 2 for a default Falloff curve, 3 and 4 in falloff_curve; see
  [The Falloff mix curve](#the-falloff-mix-curve)), 34 for VRayMtl (vray_basic,
  vray_maps, vray_wrappers: what the SDK's `NumRefs` reports for a VRayMtl), and for a ParamBlock2 the number of
  its reference slots (25 and 37 in
  standard_physical and vray_wrappers; 37 for the VRayBlendMtl block, see [Parameter blocks](#parameter-blocks)).
  Every pair's slot is below it (`test_scene.py`). The reader does not need it. RootNode and the controllers have
  no pairs.

## Nodes

A node is an object of class `(1, 0)` with superclass `0x1` (Node); the scene root is the one object of class
`(2, 0)` with superclass `0x1` (RootNode). The oracle's node count equals the number of Node objects in every
fixture.

| Chunk | Content | Shown by |
|---|---|---|
| `0x0962` | node name | every fixture; hierarchy has two nodes named `FixtureTwin` |
| `0x0960` | `i32` parent object index, `u32` flags | every fixture; a top-level node's parent is the RootNode |
| `0x099C` | `u32`, bit `0x8000` = renderable, `0x200` = Cast Shadows, `0x400` = Receive Shadows | layers_flags, below |
| `0x0A28` | 2 x `u32` By Layer masks: the first of the display flags, the second of the `0x099C` bits taken from the node's layer | layers_render: `0x3040C600` in the second on its By Layer nodes; `0` and `0` on every other node of every fixture, below |
| `0x0A32` | `u32` node handle: a node made later has a higher one, whatever its object index | every fixture = oracle `handle`; layers_flags' group 6, its members 4 and 5 after it |
| `0x096A` | 3 x `f32` object offset position | hierarchy: `[5, 5, 0]` for FixtureRoot and FixtureChild = oracle `offset_pos` |
| `0x096B` | 4 x `f32` object offset rotation | modifier_pivot: FixtureBent `[0, 0, 0.258819, 0.965926]` = oracle `offset_rot` (stored as MAXScript prints it); every other node `[0, 0, 0, 1]` |
| `0x096C` | 7 x `f32`: object offset scale (3), then a scale axis rotation (4) | every fixture: `[1, 1, 1]`, `[0, 0, 0, 1]` |
| `0x2035` | slots 0, 1, 3, 6 | below |

Reference slots of a node, checked on every node of every fixture (`test_scene.py`):

- slot 0: the transform controller, a Position/Rotation/Scale (`(0x2005, 0)`, superclass `0x9008`);
- slot 1: the object. With no modifier it is the base object, whose ClassID and superclass equal the oracle's
  `base_class_id` and `base_superclass`. With modifiers it is a derived object: special id `0x2032`, past the
  class directory, whose references are its modifiers top to bottom and then the base object (modifier_pivot:
  Bend, UVW Map, Editable Poly, the oracle's order; `Scene.object_stack` follows them, also through a
  world-space derived object `0x2033` above it or above the base object, stack_wsm; see [Modifiers](#modifiers)).
  Nodes whose stacks end in the same base object are exactly the oracle's `instances`
  (instances: three instances share the source's object, the copy has its own; modifier_pivot: a bare source and two references with modifiers of their own,
  three slot-1 objects on one base object);
- slot 3: the material, present exactly when the oracle names one (the group head of layers_flags has no
  material and three pairs instead of four);
- slot 6: the layer, a Base Layer (superclass `0x10F0`).

Flags in `0x0960` seen so far: `0x800` on most nodes, `0` on the three instances and the copy in instances (the
source has `0x800`) and on the two references in modifier_pivot, `0x100800` on the hidden node of layers_flags
and on FixtureHiddenParent of layers_more, `0x200800` on FixtureFrozen of layers_more, `0x40` on the group head of
layers_flags, `0x900` on the two group members, `0x4800` on the six nodes of lookat a Look At controller aims at
and `0x804` on the two bones of stack_rest (`test_scene.py`, `test_flags_and_pair_heads`, which also checks the first
`0x2035` values above). Decoded from layers_flags, layers_more, lookat and stack_rest:

| Bit | Meaning |
|---|---|
| `0x100000` | hidden (FixtureHidden, FixtureHiddenParent; such a node also has an empty `0x0975` chunk). The node's own flag: a hidden parent leaves its child visible (FixtureVisibleChild, `0x800`) |
| `0x200000` | frozen (FixtureFrozen, which also has an empty `0x0976` chunk) |
| `0x40` | group head (FixtureGroup, a Dummy whose children are the members) |
| `0x100` | group member (FixtureGroupA and FixtureGroupB) |
| `0x4000` | the target of a Look At controller (the five Target objects and FixtureAim; not on a node only a LookAt Constraint aims at). Not read: the controller names its target |
| `0x4` | Bone On (`boneEnable`): stack_rest's two bones; in a probe (not committed) a Box with Bone On also had `0x804` and a bone with it off `0x800`. Not read |

`0x800` is not decoded. Renderable is not in `0x0960` (FixtureNoRender has `0x800`) but in `0x099C`, a `u32` on
every node of every fixture: `0x0F00D600` on each node, `0x0F005600` on FixtureNoRender (and the two shadow
values below, and layers_render's FixtureByLayerOwnOff, `0x0F005000`, set By Layer), so bit `0x8000` is
renderable. A layer's flags stay on the layer: the nodes of layers_more's hidden, frozen and non-rendering layers
have `0x800` and `0x0F00D600`, no `0x0975` or `0x0976` (MAXScript's `isHidden` and `isFrozen` still answer true
for them; the oracle writes the node's own flags, see [ORACLE.md](ORACLE.md)). `test_scene.py` checks every node's
hidden, frozen and renderable flags against the oracle (renderable merged with its layer's for a node set By
Layer, below).
Cast Shadows and Receive Shadows (Object Properties, Rendering Control) are bits of the same `u32`: saves of a Box
with one change each (maxdiff) give `0x0F00D400` with Cast Shadows off, `0x0F00D200` with Receive Shadows off and
`0x0F00D000` with both (layers_flags: FixtureNoCastShadow, FixtureNoReceiveShadow; `test_scene.py` checks both
flags of every node against the oracle). On a light node the bit `0x200` is the node's `castShadows` in MAXScript,
not the light's shadow switch `baseObject.castShadows` (Lights, below). A layer's `0x1050` has the same two bits, used only by a node set to By
Layer.
Rendering Control By Layer (Object Properties) is the second `u32` of the node's `0x0A28`, a mask over the bits of
its `0x099C` that come from its layer's `0x1050` instead (maxdrop-em3.145, saves of one change each with maxdiff):
`renderByLayer` sets `0x3040C600` there (the three bits read, `0x8000`, `0x400` and `0x200`, among others) and
leaves `0x099C` as it was; `displayByLayer` sets `0xF9F80000` in the first `u32` and `0x00030000` in the second,
`motionByLayer` `0x00040800` in the second (neither read). Setting a render flag of the node after `renderByLayer`
turns By Layer off again (the save keeps the mask `0`). The reader merges the masked bits from the node's own
layer (`reader.scene.render_flags`), which is what MAXScript answers for such a node and so what the oracle writes
(layers_render). Scanline renders of probe scenes (3ds Max 2020) show what the mask does: a By Layer box on a
layer with Renderable off is not rendered, on a layer with Cast Shadows off casts no shadow, and a By Layer ground
on a layer with Receive Shadows off shows none; with its own flag off on a layer that has it on, it renders,
casts and receives. A By Object node keeps its own flags whatever its layer says, rendered on a layer with
Renderable off too, and a parent layer's flags reach no node below it (a By Layer box on a rendering, casting
child layer of a parent with both off renders and casts). Every fixture's node has `0x0A28`, 8 bytes; in scene A
23 of 746 nodes are By Layer (the second `u32` `0xB044CE00` or `0xB047CE00`, the three bits always together), on
layers with all three on; scene B has none.

## Modifiers

A node's slot 1 with modifiers is a derived object `0x2032` (`reader/modifiers.py`, `tests/unit/test_modifiers.py`
against the oracle's `modifiers` on every fixture; stack_basic, modifier_pivot and stack_wsm have stacks):

| Chunk | Content | Shown by |
|---|---|---|
| `0x2034` | references: the modifiers from the top of the stack down, then the object below them | every stack |
| `0x204B` | 1 byte, `0x2e` | every derived object and modifier; not decoded |
| `0x2500` | one container per modifier reference slot, in slot order: that modifier's context on this node | below |
| `0x2501`, `0x2502` | empty; `0x2502` only on the derived objects of references (modifier_pivot's two, FixtureNestedRef) | not decoded |

The object below the modifiers is the base object or another derived object. A reference (`reference` in MAXScript)
wraps the shared derived object: stack_basic's FixtureNestedRef references `[Twist, FixtureNested's derived object]`
and that one `[Taper, Editable Poly]`, so the reference's stack, bottom first, is Taper, Twist (the oracle lists
Twist, Taper). An instanced modifier is one modifier object referenced by several derived objects, each with its
own context: FixtureSharedA and FixtureSharedB (one Noise added to both selected boxes).

A modifier context `0x2500`:

| Chunk | Content | Shown by |
|---|---|---|
| `0x2510` | 12 x `f32`, rows 1 to 4 (row 4 = translation), then a `u32`: the Matrix3 flags (7 = identity, 6 = translated only, 4 = turned and translated: stack_contexts) | `getModContextTM`: identity on every node but FixtureSharedA `[-10, 0, -10]` and FixtureSharedB `[10, 0, -10]` (flags 6); absent in the context Reset XForm makes ([XForm](#xform)): the reader reads no `0x2510` as the identity |
| `0x2511` | 6 x `f32`: the context's box, min then max; `+1e30` x 3, `-1e30` x 3 = not computed when saved | `getModContextBBoxMin/Max` where stored; FixtureSharedA/B `[-15, -5, -10]..[15, 5, 10]` |
| `0x2513` | 4 bytes: `00 01 04 00` on most, `00 00 04 04` and `00 00 04 00` on the shared contexts | not decoded |
| `0x2512` | the modifier's per-node data: empty in stack_basic (FixtureTurbo's TurboSmooth); in 29 of 126 contexts of scene A, 80 of 121 of scene B | Edit Spline, Edit Mesh and Edit Poly: [their section](#edit-spline-edit-mesh-and-edit-poly); Skin's in part: [its section](#attribute-holder-skin-morpher-and-physique-at-rest); other classes not decoded |

Max computes a context's box when the modifier first needs it: modifier_pivot, built by script and saved before
anything evaluated its stacks, holds empty boxes for its Bend and its TurboSmooth, while the oracle, dumped after
evaluating the scene, reports one. A box is read only where stored.

A modifier keeps its name and its three switches in `0x39BF`, a child of its own chunk; three classes keep it one
container down: Edit Poly in `0x0080` and CoronaDisplacementMod in `0x0FA0` (`modifier_switches`: each named, and with each switch off),
VRayDisplacementMod in `0x0101` (FixtureDVOff, FixtureDVOffRender):

| Chunk in `0x39BF` | Meaning | Shown by |
|---|---|---|
| `0x0100` | UTF-16 name; empty = the class directory's name | FixtureUVW, FixtureNoise (`m.name` in the oracle) |
| `0x0110` | present: off (`enabled` false) | FixtureFlags' Bend |
| `0x0120` | present: off in the viewport (`enabledInViews` false) | FixtureFlags' Taper |
| `0x0130` | present: off in the renderer (`enabledInRenders` false) | FixtureFlags' Twist |

Its references: UVW Map `[gizmo Position/Rotation/Scale, old ParamBlock]`; Bend, Taper, Twist, Noise `[gizmo
Position/Rotation/Scale, center Position XYZ, block]`; TurboSmooth `[ParamBlock2]`. Bend and TurboSmooth keep a
ParamBlock2, UVW Map, Taper, Twist and Noise the old ParamBlock (UVW Map: index 0 map type, 9 to 11 length, width,
height, see [UVW Map](#uvw-map); TurboSmooth: parameter 0 iterations).

A world-space modifier (a "binding", superclass `0x820`) sits in a derived object of its own, special id `0x2033`,
past the class directory like `0x2032` (stack_wsm, `test_modifiers.py`, `test_scene.py`): FixtureWSM (a UVW Map, then
a Map Scaler binding) has node slot 1 = `0x2033` with references `[Map Scaler, the 0x2032 derived object]`, that one
`[UVW Map, Editable Poly]`; FixtureWSMOnly (a Map Scaler binding alone) `0x2033` with `[Map Scaler, Editable Poly]`.
The same chunks as a `0x2032`: `0x2034`, `0x204B`, one `0x2500` per modifier slot (an identity `0x2510`, the box of
the stack below in `0x2511`, a `0x2513` of `00 01 04 00`), an empty `0x2501`. So the world-space modifiers come above
every object-space one; `modifiers.py` marks them `world_space` and `Scene.object_stack` follows both ids. The
binding keeps an empty `0x0100` name: MaxDrop names it by the class directory (MapScaler), 3ds Max shows "Map Scaler
Binding" (the oracle's `name`), and the oracle's context of it is `null` (`getModContextTM` answers `undefined` for
a world-space modifier). Its references: `[-1, -1, a Map Scaler object]`. Neither corpus scene has one.

What MaxDrop evaluates of a stack (`convert/stackeval/`, `convert/scene/stack.py`) rests on the sections below, each
with its fixtures and their sidecars `tests/fixtures/<fixture>.eval.jsonl` (3ds Max's evaluated mesh or knots per
node, in object space): [The Material modifier](#the-material-modifier) (stack_material); the deformers, [Smooth and
FFD 2x2x2](#smooth-and-ffd-2x2x2) (stack_deform), [The FFD
family](#the-ffd-family) (stack_ffd, stack_ffd_b, stack_ffd_c) and [XForm](#xform) (stack_xform); the edit
modifiers, [Edit Spline, Edit Mesh and Edit Poly](#edit-spline-edit-mesh-and-edit-poly) (stack_edits, stack_emesh,
stack_epoly), under [another context matrix](#under-another-context-matrix) (stack_contexts) and [on other
bases](#on-other-bases) (stack_bases); what an object passes up the stack, [A sub-object selection
below](#a-sub-object-selection-below) (stack_select) and [A soft selection](#a-soft-selection) (stack_soft); the
modifiers that change nothing at rest, [Attribute Holder, Skin, Morpher and Physique at
rest](#attribute-holder-skin-morpher-and-physique-at-rest) (stack_rest, stack_rest_b); and [Noise](#noise)
(stack_noise). UVW Map, Extrude and the modifiers MaxDrop keeps as Blender modifiers have chapters of their own:
[UVW Map](#uvw-map), [Extrude](#extrude), [Modifiers converted to Blender
modifiers](#modifiers-converted-to-blender-modifiers).

### The Material modifier

stack_material (`tools/fixtures/stack_material.ms`): Editable Poly, Editable Mesh, primitive and Extrude boxes under a
Material modifier, one Multi/Sub-Object material of 16 subs named `FixtureMatID01`..`FixtureMatID16` so a built face's
material names the ID it took; cases for a face selection below, two Material modifiers stacked, a UVW Map above and
below, switched off, a large ID, an animated ID, an instanced pair, a Material above each of the three converted smoothers
(FixtureMatTurbo, FixtureMatShell, FixtureMatSym) and a Material below a TurboSmooth (FixtureMatUnderTurbo). Its sidecar
`tests/fixtures/stack_material.eval.jsonl` holds per node the panel `materialID` (null when none or animated) and 3ds
Max's evaluated mesh (`snapshotAsMesh`: vertices, triangles, smoothing groups and `getFaceMatID` per triangle, 1-based).

The Material modifier (ClassID `0x000F8612`, superclass `0x810`) keeps the old ParamBlock in reference slot 0; its
parameter 0 is the material ID the panel shows, a 1-based integer (animated: parameter 0 reads back as not stored with
a controller on it). `getFaceMatID` is 1-based and MaxDrop stores material IDs zero-based, so MaxDrop's ID is the
panel value minus one (the fixture's IDs 1, 2 and 12 become 0, 1, 11), stored in a `uint16`. An out-of-range value is
clamped, which the committed fixture does not exercise: a scratch probe saw 3ds Max clamp such an integer and never
refuse it, so MaxDrop clamps too. The modifier gives every face below it that one ID, or, above a sub-object face
selection passed up, the selected faces alone (the others keep theirs); `convert/stackeval/material.py` evaluates it,
on any base the run reaches (a primitive and an Extrude included). A Material above a modifier converted to a Blender
modifier (TurboSmooth, MeshSmooth, Shell, Symmetry) is not applied: 3ds Max writes the ID onto the mesh below the
conversion, which MaxDrop does not do (the sub-material still loads). It adds no report line of its own; like any
unapplied modifier it is counted in the report's "Modifiers not applied" class tally.

### Smooth and FFD 2x2x2

stack_deform (`tools/fixtures/stack_deform.ms`): Editable Poly boxes of 4 x 4 x 4 segments, each case once under a
UVW Map and once under a TurboSmooth (the shared FFD under a UVW Map only). The oracle holds no vertex positions of a modified mesh, so the script writes
`tests/fixtures/stack_deform.eval.jsonl`: per node, in object space, 3ds Max's evaluated mesh (`snapshotAsMesh`:
vertices, triangles, their smoothing groups) whole, and under `probed` the same with the modifier above the Smooth or
FFD switched off (on again before the save; the same bytes on a second run). A proof in plain Python on
`maxdrop/reader` (not kept) gave 3ds Max's result from the base mesh and the data below: every vertex within 1.2e-5
file units, every hard edge and region. Neither keeps data of its own in its context (no `0x2512`; the empty one is
the TurboSmooths'): `0x2510`, `0x2511` and a `0x2513` of `00 01 04 00`, but `00 00 04 04` and `00 00 04 00` on the
shared FFD's two contexts, as on stack_basic's shared Noise.

**Smooth** `(0x000F8613, 0)`, superclass `0x810`: references `[ParamBlock2]`, block 0: 0 auto smooth (bool), 1
threshold (an angle, radians: 30 degrees is 0.5236), 2 smoothing bits (int: the groups, bit k = group k + 1), 3
prevent indirect smoothing (bool). Its own chunk `0x1000` holds a `u32` 4 (not decoded). It moves no vertex and sets
the smoothing groups of every face, per polygon (a quad's two triangles share them):

- Auto smooth: the faces joined through edges whose polygon normals meet at less than the threshold form a
  region (an angle equal to it is open); every edge inside a region is smooth, every edge between two regions hard. The Smooth boxes have a raised
  top (`z += 0.62 max(x, 0) + 0.55 max(y, 0)`, every quad planar): around its centre the facets meet at 31.8 degrees
  along `x = 0, y < 0` and at 28.5, 28.8 and 25.0 degrees along the other three edges, so the 31.8-degree edges lie
  inside one region and stay smooth (FixtureSmoothAutoUVW: 48 hard edges, the box's, 6 regions; the oracle and the
  sidecar agree).
- Prevent indirect smoothing: the two 31.8-degree edges are hard too (FixtureSmoothIndirectUVW: 50 hard edges, 6
  regions): here every edge over the threshold is hard. How 3ds Max assigns the groups in general is open (below).
- Auto smooth off: every face gets the bits; FixtureSmoothBits (bits 5, groups 1 and 3): one region, no hard edge.
- Under a TurboSmooth that separates by smoothing groups the oracle counts 96 and 100 hard edges (auto, prevent
  indirect), 6 regions, and 0 hard edges and 1 region over the explicit bits; the sidecar's `probed` groups are
  the Smooth's as above.

MaxDrop's rule (`maxdrop/convert/stackeval/smooth.py`) gives these hard edges and flat faces. Auto smooth's group
numbers are 3ds Max's too: region after region, in the order of their first faces, the lowest group that no region
sharing a **vertex** with it has (not an edge: FixtureSmSmooth's 15 regions take six groups, by edge three), the same
numbers on every auto smooth of a whole object in the sidecars of stack_bases, stack_deform, stack_select and
stack_smoothed. They count where triangles are joined below a smoother ([The polygons a smoother
subdivides](#the-polygons-a-smoother-subdivides)): a polygon has the groups of all its triangles. With more than 32
regions at a vertex (not measured) MaxDrop goes by edge. Prevent indirect smoothing's numbers stay MaxDrop's own.
On a triangle mesh (an Editable Mesh, or what an Edit Mesh made of an Editable Poly) it is evaluated by the
triangles' normals, 3ds Max's rule (stack_bases, below: its 9 hard edges on FixtureBaseSmoothMesh); on a primitive by
its polygons when every one of them is flat (each fan triangle's normal within 1e-5 radians of the polygon's: float
noise on the primitives fixture stays under 2e-7, a twisted Torus's lies at 0.07 and more), so that any cut of them
into triangles meets as 3ds Max's (the Box's and the Cylinder's 24); a primitive's polygon that is not flat is refused
(3ds Max's triangles of it are not known), and so is prevent indirect smoothing on a triangle mesh or a primitive
(FixtureBaseSmoothMeshIndirect: 3ds Max's 12 hard edges against 13 over the threshold; how it picks them is open,
below). An edge whose angle lies within 1e-6 radians of the threshold is refused (the side 3ds Max takes is open,
below; 2e-5 wider on a primitive), and so is a Smooth above an Extrude (not measured) or above an Edit Poly on an
Editable Mesh or a primitive (3ds Max's polygons there are its triangles joined across hidden edges: not measured).

On other bases (stack_bases, `tools/fixtures/stack_bases.ms`; its sidecar `tests/fixtures/stack_bases.eval.jsonl`
holds under `probed` the mesh the modifier under test receives, that modifier switched off): on a triangle mesh
the regions are those of the **triangles'** normals. FixtureBaseSmoothMesh is an Editable Mesh grid of 6 x 6 quads,
each two triangles with the split edge hidden, raised as a roof whose ridge folds the quads on it at 40 degrees
from border to border, and at two bumps that fold seven more quads at 32.4 to 65.9 degrees; the triangles on either
side of every edge between two quads meet under 30, so the 13 edges over the threshold are all split edges, and none
lies within 2.3 degrees of 30. A proof in plain Python on `maxdrop/reader` (not kept), auto smooth at 30 degrees:

| Node | 3ds Max's hard edges | by the triangles' normals | by the quads' normals (triangles joined across hidden edges) |
|---|---|---|---|
| FixtureBaseSmoothMesh | 9 (4 regions) | 9, the same edges (4 regions) | 0 (1 region) |
| FixtureBaseSmoothMeshIndirect (prevent indirect) | 12 | 9 by region; 13 edges over the threshold | 0; 2 over the threshold |
| FixtureBaseSmoothBox (Box, 2 x 2 x 2 segments) | 24 | 24 | 24 (every face planar: the rules tie) |
| FixtureBaseSmoothCyl (Cylinder, 6 sides, 2 height segments) | 24 | 24 | 24 (every face planar) |

So the edges the triangles' normals put between regions are 3ds Max's on the plain grid, every one; with
prevent indirect smoothing 12 of the 13 edges over the threshold are hard (one of the four at 33.5 degrees stays
smooth), as on the earlier probe: how it assigns the groups stays open. On the Box and the Cylinder MaxDrop's own
primitive mesh (`convert/primitives`) gives the same hard edges, by position, by its polygons or its triangles.

**FFD 2x2x2** `(0x21325596, 0x2CD10BD0)`, superclass `0x810`: references `[the lattice transform (a
Position/Rotation/Scale), ParamBlock2, Master Point Controller]`; the first `u32` of its `0x2035` is 67, the Master
Point Controller's 64. Animating the points (MAXScript's `animateAll`, not in the fixture) puts a Bezier Point3
controller per point in slots 3 to 10; the fixture's points are moved as the modifier panel moves them, without
controllers. Block 0: 0 display lattice, 1 display source volume, 2 deform (0 only in volume, the default; 1 all
vertices), 3 and 4 the conform options inside and outside points, 5 their offset (0.05); the fixture holds only
the defaults (the ids and the other values from the .NET wrapper's dump). Its own chunks:

| Chunk | Content |
|---|---|
| `0x2150` | container: `0x0100` (4 bytes), three `0x0110` (`0x0120` of 20 bytes, `0x0130` of 1, 4, 4 bytes) (not decoded) |
| `0x2000` | `u32` 1 |
| `0x0100` | container: `0x2700`, a `u32` 8 (the point count) and one byte, 0 in the fixture (no point selected when saved) |
| `0x0200` | 8 x 3 `f32`: the control points in lattice coordinates (0 .. 1 at rest), point i at the corner ((i >> 2) & 1, (i >> 1) & 1, i & 1) in x, y, z |
| `0x0400` | 8 x 3 `f32`, all 0 (not decoded) |
| `0x0300` | `u32`, 0 (not decoded) |

What 3ds Max 2020 makes (FixtureFFDPoints, FixtureFFDLattice, FixtureFFDSharedA and B): with C the context matrix
(`0x2510`), L the lattice transform's matrix and min, max the context box (`0x2511`: the box of the object
below on a node of its own, the box of both around their centre on the shared one), a vertex p goes to q = p * C * inverse(L), s = (q - min) / (max - min) per
axis, s' = the sum over the points of their trilinear weights at s times the point, and back to
(min + s' (max - min)) * L * inverse(C). FixtureFFDLattice's lattice is turned 30 degrees about Z and moved, so 69 of
its 98 vertices lie outside it; FixtureFFDSharedA and B share one FFD and differ by their contexts (translations
`[-15, -5, -12.5]` and `[15, 5, -7.5]`, one box `[-25, -15, -12.5] .. [25, 15, 12.5]`). Deform only in volume: a
vertex whose s lies outside 0 .. 1 by more than a tolerance on any axis stays where it is, the others follow the
weights, extrapolated: FixtureFFDSharedA's five vertices 0.0006 outside move, its vertices 0.035 and more outside
stay (FixtureFFDLattice's 0.028 and more) (a probe, not in a fixture: 0.00099 outside moves, 0.00101 does not, so the tolerance is 0.001). All vertices
(probed, and shown by stack_ffd_b's FixtureFFD2All: [The FFD family](#the-ffd-family)): every vertex follows the
trilinear weights, extrapolated.

### The FFD family

stack_ffd, stack_ffd_b and stack_ffd_c (`tools/fixtures/stack_ffd.ms`, `stack_ffd_b.ms`, `stack_ffd_c.ms`):
Editable Poly boxes of 4 x 4 x 4 segments (one of 6 x 6 x 6, and one plane) under FFD 3x3x3, FFD 4x4x4, FFD(box),
FFD(cyl) and FFD 2x2x2, a UVW Map above each FFD but on FixtureFFD3Turbo (a TurboSmooth); the scripts' headers list
the cases and the points moved, as the modifier panel moves them. Their sidecars `tests/fixtures/stack_ffd.eval.jsonl`,
`stack_ffd_b.eval.jsonl` and `stack_ffd_c.eval.jsonl` hold per node, in object space, 3ds Max's evaluated mesh under
`eval` and under `probed` the same with the modifier above the FFD switched off (stack_ffd_b's taken after its save,
stack_ffd_c's before it; the same bytes on a second run). A proof in plain Python on
`maxdrop/reader` (not kept) applied the decoded points, lattice and context to the base mesh and compared with
`probed` (deviations in file units below).

All are superclass `0x810` with references `[the lattice transform (a Position/Rotation/Scale), ParamBlock2, Master
Point Controller]` and keep their points without controllers in their own chunks, as FFD 2x2x2:

| Class | ClassID | Block 0 | Own chunks |
|---|---|---|---|
| FFD 3x3x3 | `(0x21325596, 0x2CD10BD9)` | as FFD 2x2x2: 0 display lattice, 1 display source volume, 2 deform (0 only in volume, 1 all vertices), 3, 4 the conform options inside and outside points, 5 their offset | `0x2150`, `0x2000` (`u32` 1), `0x0100` (a `0x2700`: `u32` the point count, then a byte per 8 points, 0 in the fixtures: no point selected when saved), `0x0200` (n x 3 `f32`: the points in lattice coordinates, point (i, j, k) at index (i m + j) m + k, m points per axis: z fastest), `0x0400` (n x 3 `f32`, all 0), `0x0300` (`u32` 0) |
| FFD 4x4x4 | `(0x21325596, 0x2CD10BD8)` | as FFD 3x3x3 | as FFD 3x3x3 |
| FFD(box) | `(0x8AB36CC5, 0x82D7FE74)` | 0 display lattice, 1 display source volume, 2 deform, 3 falloff, 4 tension, 5 continuity, 9, 10 the conform options inside and outside points, 11 their offset | `0x2150`, `0x2000` (`u32` 1), `0x0300` (3 x `u32`: the points per axis, 4 x 4 x 4 by default; FixtureFFDBoxCounts 3 x 5 x 2), `0x0100` (a `0x2700` as above), `0x0200` (the points, point (i, j, k) at index i + nx (j + ny k): x fastest), `0x0500` (n x 3 `f32`, all 0), `0x0400` (`u32` 0) |
| FFD(cyl) | `(0x98F37A63, 0x3FFE9BCA)` | as FFD(box) | as FFD(box); `0x0300` the points around, across and along the axis (6 x 4 x 4 by default); at rest point (i, j, k) lies at (0.5, 0.5, k / 3) + (j / 3) (sqrt(2) / 2) (cos 60 i degrees, sin 60 i degrees, 0): ring 0 is six points on the axis, the outer ring passes through the corners of the box |

The first `u32` of `0x2035` is 67 on FFD 3x3x3 and 4x4x4 (64 point slots, as on FFD 2x2x2, whose Master Point
Controller has 64), 3 + n on FFD(box) and FFD(cyl) and n on their Master Point Controller (n their point count:
FixtureFFDBoxCounts 33 and 30, FixtureFFDCyl 99 and 96). FFD(box) and FFD(cyl) keep an empty name in `0x39BF` and
3ds Max shows the class name with the point counts, the second count first (the oracle's `name`: FixtureFFDBoxCounts'
3 x 5 x 2 is `FFD(box) 5x3x2`, FixtureFFDCyl's 6 x 4 x 4 `FFD(cyl) 4x6x4`): the counts are read from `0x0300`. A MAXScript session carries
the values last set on an FFD(box) or FFD(cyl) into new ones of the class (a script that set continuity 0 makes
every later FFD(box) interpolate linearly while its block says 25; seen with continuity and the conform options),
so the scripts set every parameter, and the deform option of FFD 2x2x2 as a precaution.

What 3ds Max 2020 makes, with q, s, min, max and the way back as for FFD 2x2x2 (the context, the lattice transform,
the context box):

- **FFD 3x3x3 and 4x4x4**: s' = the sum over the points of their Bernstein weights of degree m - 1 per axis at s
  times the point (FFD 2x2x2's trilinear weights are degree 1); deform only in volume as FFD 2x2x2 (taken with
  its tolerance, 0.001: no vertex of the fixtures lies near it). FixtureFFD3Points, FixtureFFD3Lattice (29 of 98 vertices inside), FixtureFFD3Turbo, FixtureFFD4Points,
  FixtureFFD4Lattice: every vertex within 5.6e-6.
- **FFD 2x2x2, all vertices** (FixtureFFD2All, its lattice turned so 69 vertices lie outside): every vertex follows
  the trilinear weights, extrapolated: 5.8e-6.
- **An axis of no extent** (FixtureFFDFlat, a plane under an FFD 2x2x2: its box `[-10, -10, 0] .. [10, 10, 0]`):
  s is 0 on that axis, so only the points at index 0 along it weigh (the moved point (1, 1, 1) moves nothing,
  (0, 0, 0) moves 16 of the 25 vertices): 1.2e-7.
- **A box not stored** (FixtureFFDNoBox, a copy of FixtureFFD2All's FFD, `0x2511` +1e30 .. -1e30): 3ds Max takes the
  box of the object below in context space, as it would have stored it: 9.9e-6; after reloading the file
  `getModContextBBoxMin/Max` answer that box. An FFD computes its box when it is added, so a file 3ds Max 2020 saves
  keeps one: the script sets it back to not computed (the SDK's Box3.Init) before the save; modifier_pivot shows the
  state for a Bend and a TurboSmooth.
- **FFD(box)**: along each axis an interpolating cubic spline through the points on the knots 0, 1 / (m - 1), .. 1:
  Hermite segments with Kochanek-Bartels tangents of tension t = (tension - 25) / 25 and continuity c = (continuity
  - 25) / 25, bias 0 (the defaults 25 give Catmull-Rom, continuity 0 linear segments, tension 50 flat tangents): on
  the segment from P[i] to P[i + 1] at u the outgoing tangent at P[i] is a (P[i] - P[i - 1]) + b (P[i + 1] - P[i]),
  the incoming one at P[i + 1] b (P[i + 1] - P[i]) + a (P[i + 2] - P[i + 1]), a = (1 - t)(1 + c) / 2, b = (1 - t)(1 -
  c) / 2. Beyond the ends the lattice is padded with phantom points: beyond one end the next-but-one point mirrored
  in the bisector plane of the end segment (so the end tangent is the neighbour's tangent reflected about the end
  chord; with two points per axis the line itself); beyond the ends of two or three axes S (the cells at an edge or
  a corner of the lattice), the point C one step inward on every axis of S plus, for each axis a of S, the step the
  mirror along a makes from the column through the phantom of S without a: phantom = C + the sum over a of (that
  mirror - the column's end point), built after the phantoms of fewer axes. Beyond two ends of x and y that is
  (x then y) + (y then x) - (the phantom beside it along x) - (along y) + C, the two orders of mirroring one after
  the other. One order alone leaves, in the best of the six, FixtureFFDBoxDefault 1.7e-3 and FixtureFFDBoxCounts
  1.7e-2 off; the parallelogram and the mirror along the diagonal miss the solved phantoms by 0.09 and more. s' is the
  tensor product of the 1-D weights over the 4 x 4 x 4 padded points around s (cell c = the knot below s, the first or
  last cell beyond the ends). Deform only in volume as FFD 2x2x2, its tolerance probed for FFD(box) too (0.00099
  outside deforms, 0.00101 does not). FixtureFFDBoxDefault 9.0e-6,
  FixtureFFDBoxCounts 8.7e-6 (3 x 5 x 2: an axis of two points), FixtureFFDBoxParams 6.2e-6 (tension 10,
  continuity 40, the conform options off: they change nothing), FixtureFFDBoxSharedA and B 1.3e-5 and 1.6e-5;
  stack_ffd_c's FixtureFFDBoxCorners (its lattice scaled 1.3 and turned, four corner and edge points moved: 102
  vertices beyond two ends, 37 beyond three) 7.8e-6, where one order of mirroring alone leaves 0.17.
  Found by a probe (maxdrop-8gz.6.12, not a fixture: vertices-only meshes, the points set in lattice coordinates):
  the phantoms beyond two ends solved from vertices in their cells (single points, residual 2.5e-7), their
  derivative at rest measured point by point (the rule above, linearized) and the rule checked on random lattices
  of 2 to 6 points per axis, tension and continuity 0 to 50, every point moved: within 6e-7 of the lattice's size.
- **FFD(box), all vertices** (FixtureFFDBoxFalloff, falloff 0.5, its lattice turned so 69 vertices lie outside):
  every vertex follows the spline extrapolated (u outside 0 .. 1 in the end cells), its move s' - s scaled by 1 - (3
  u^2 - 2 u^3), u = min(1, d / falloff), d the largest distance outside 0 .. 1 over the three axes of s (0 inside:
  those follow in full; beyond the falloff a vertex stays): 1.2e-5. Falloff 0 scales nothing (every vertex follows in
  full; the probe: a falloff of 1e-4 leaves every vertex outside where it is): stack_ffd_c's FixtureFFDBoxAll (3 x
  4 x 5 points, 65 of its 98 vertices outside) 1.3e-5.
- **FFD(cyl)** (FixtureFFDCyl, 6 x 4 x 4 points): in s, around the axis through (0.5, 0.5) along z: the angle
  atan2(s_y - 0.5, s_x - 0.5) over 2 pi times the points around (periodic: no phantom, the spline closes), the
  distance rho from the axis over sqrt(1/2) (the outer ring through the box's corners) times the points across less
  one, s_z times the points along less one; the weights of FFD(box) on all three, the phantoms across and along by
  its rule (ring 0, the six points on the axis, as stored: one phantom inside the axis per angle). At rest it is not
  the identity: the spline through the hexagons is no circle (a vertex of a box of 30 moves up to 0.35, as in 3ds Max).
  Deform only in volume: rho within 1 and s_z within 0 .. 1, each with the tolerance 0.001 (a vertex outside the
  box but inside the cylinder deforms). 9.6e-6. The probe: random lattices of 6 to 12 points around, 2 to 5 across
  and along, tension and continuity off 25, within 6.5e-7; all vertices with a falloff as FFD(box), d = the larger
  of rho - 1 and the distance outside 0 .. 1 along z: stack_ffd_c's FixtureFFDCylAll (8 x 3 x 5 points, tension 10,
  continuity 40, falloff 0.5, 59 of its 98 vertices outside) 1.3e-5; a box that is not a cube: everything in s
  (FixtureFFDCylWide, a box of 30 x 20 x 10 under a lattice turned 45 degrees, 20 vertices outside the cylinder
  that stay: 1.1e-5). 3ds Max sets fewer than 6 points around to 6.

### XForm

stack_xform (`tools/fixtures/stack_xform.ms`): Editable Poly boxes of 20 with 2 x 2 x 2 segments under an XForm,
nothing above it but on FixtureXFormUVW (a UVW Map) and FixtureXFormTurbo (a TurboSmooth); the script's header lists
the cases. The gizmo and the center are edited as the modifier panel edits them (sub-object level Gizmo or Center,
Modifier.Move, Rotate and Scale, a turn and a scale about the gizmo's origin), but on FixtureXFormDirect, whose
controllers are set from MAXScript; FixtureXFormReset holds the XForm Reset XForm makes on a box turned by
eulerangles 10 20 30 and scaled `[1.5, 1, 0.5]`. Its sidecar `tests/fixtures/stack_xform.eval.jsonl` holds per node,
in object space, 3ds Max's evaluated mesh under `eval` and under `probed` the same with the modifier above the XForm
switched off (the same mesh as `eval` where nothing sits above; the same bytes on a second run).

**XForm** `(0x25215824, 0)`, superclass `0x810`: references `[gizmo Position/Rotation/Scale (Position XYZ, Euler
XYZ, Bezier Scale), center Position XYZ, -1]`: no parameter block. It keeps an empty name in `0x39BF` (3ds Max shows
"XForm"). Its own chunks: a `0x2150` as UVW Map's (three `0x0110` entries naming classes, not decoded) on the
XForms edited in the panel, none on FixtureXFormDirect and FixtureXFormReset; no `0x2512` in its contexts. The
values, as the reader reads them back from the file (G the gizmo's matrix, rows; c the center):

| Node | G | c |
|---|---|---|
| FixtureXFormMove | identity, translation `[3, -2, 5]` | 0 |
| FixtureXFormTurn | rows `[0.866025, 0.5, 0]`, `[-0.469846, 0.813798, 0.34202]`, `[0.17101, -0.296198, 0.939693]` | 0 |
| FixtureXFormScale | diagonal `[1.5, 0.75, 1.25]` | 0 |
| FixtureXFormCenterOnly | identity, translation `[4, 3, -5]` | `[-4, -3, 5]` |
| FixtureXFormCenter | rows `[1.299038, 0.375, 0]`, `[-0.75, 0.649519, 0]`, `[0, 0, 1.25]`, translation `[4, 3, -5]` | `[-4, -3, 5]` |
| FixtureXFormAll, FixtureXFormUVW, FixtureXFormTurbo | rows `[1.299038, 0.375, 0]`, `[-0.70477, 0.610348, 0.427525]`, `[0.256515, -0.222149, 1.174616]`, translation `[7, 1, 0]` | `[-4, -3, 5]` |
| FixtureXFormDirect | rows `[0.866025, -0.5, 0]`, `[0.5, 0.866025, 0]`, `[0, 0, 1]`, translation `[1, 2, 3]` | `[4, 3, -5]` |
| FixtureXFormSharedA and B (one XForm) | rows `[1.087569, 0, -0.46488]`, `[0.131258, 0.869333, 0.258027]`, `[0.489862, -0.232937, 0.962969]`, translation `[4, 2, -3]` | `[-2, -1, 0]` |
| FixtureXFormReset | rows `[1.220696, -0.661455, 0.567783]`, `[0.469846, 0.882564, 0.018028]`, `[-0.17101, 0.081588, 0.462708]` (the box's turn and scale) | 0 |

Moving the center in the panel moves the gizmo by the offset and the center by its opposite (FixtureXFormCenterOnly:
no vertex moves): c is the object's offset in the gizmo's space, and the gizmo's origin is the point the panel shows
as the center. A rotation controller set to eulerangles e (FixtureXFormDirect) holds the inverse of the panel's turn
by e (FixtureXFormCenter): the rows of each are given. The shared pair's contexts: A identity rotation, translation
`[-16.4641, -7.19615, -10]`; B turned 30 degrees about Z (rows `[0.866025, -0.5, 0]`, `[0.5, 0.866025, 0]`),
translation `[13.5359, 2.80385, -5]`; one box `[-26.4641, -17.1962, -10] .. [26.4641, 17.1962, 10]`; every other
context is the identity, its box `[-10, -10, 0] .. [10, 10, 20]`.

What 3ds Max 2020 makes: with C the context matrix (`0x2510`) and T(c) the translation by c, a vertex p goes to
p * C * T(c) * G * inverse(C) (row vectors). A proof in plain Python on `maxdrop/reader` (not kept) applied it to the
base mesh and compared with `probed`: every vertex of every node within 2.1e-5 file units (FixtureXFormSharedB; the
other nodes 1.3e-5 and less, the unturned ones exactly; FixtureXFormUVW and FixtureXFormTurbo as FixtureXFormAll,
7.1e-6). The candidates it rules out: the center ignored (FixtureXFormCenter 6.2 off), the center as a pivot,
T(-c) G T(c) (FixtureXFormCenter 7.5), the context left out and inverse(C) * T(c) * G * C (FixtureXFormSharedA 7.3
and 15). The context's box plays no part.

The context of the XForm Reset XForm makes holds no `0x2510` (only `0x2511` and `0x2513`; getModContextTM answers
the identity): the reader reads it as the identity, its box and data kept (a damaged `0x2510` stays an issue and
no context); the rule gives FixtureXFormReset within 9.2e-6.

### Edit Spline, Edit Mesh and Edit Poly

stack_edits (`tools/fixtures/stack_edits.ms`): Rectangles of 20 x 30 under an Edit Spline, Editable Mesh and
Editable Poly boxes of 20 with 2 x 2 x 2 segments under an Edit Mesh and an Edit Poly, each edited as the modifier
panel edits it, one node per case (the script's header lists them). The oracle's `shape` is the base shape without
its modifiers and it holds no vertex positions of a modified mesh, so the script writes
`tests/fixtures/stack_edits.eval.jsonl`: per node, in object space, 3ds Max's evaluated mesh (vertices, triangles,
smoothing groups, material IDs) or, for a node that stays a shape, its evaluated splines' knots (type, position, in
and out vector), and under `probed` the same with the modifier above the edit modifier switched off (the same bytes
on a second run). A proof in plain Python on `maxdrop/reader` (not kept) gave 3ds Max's result from the base
object and the data below on every node but the extruded polygon: knots within 5.7e-6 file units, Edit Mesh and
Edit Poly vertices equal (0.0), and on the Edit Mesh nodes the faces, smoothing groups and material IDs equal in
order. Each modifier keeps its
per-node data in its context's `0x2512` (every context of the fixture has an identity `0x2510`; the offsets below
are in object space under a turned and moved one too: [Under another context matrix](#under-another-context-matrix)).
The three are superclass
`0x810`: Edit Spline `(0x60, 0)` and Edit Mesh `(0x50, 0)` without references, Edit Poly `(0x79AA6E1D, 0x71A075B7)`
with `[ParamBlock2, Position/Rotation/Scale, Master Point Controller]`.

**Edit Spline**: `0x2512` holds one container `0x1000`:

| Chunk in `0x1000` | Content |
|---|---|
| `0x1020` | `u32`: 0 untouched (FixtureESplPlain), 4 edited (not decoded further) |
| `0x1030` | a `u32` `0x1000` (1 in every context: one spline in), then a container `0x1010` holding a `0x1010`: `u32` n, the number of Bezier vertices of the input spline (three per knot: in vector, knot, out vector), then n records of 24 bytes: `i32` output spline, `i32` output vertex, 3 x `f32` offset, a `u32` (0 in the fixture) |
| `0x1040` | the shape as of the last edit, as an Editable Spline keeps it ([Shapes](#shapes): one `0x1010` per spline with `0x2900`, `0x2904`, `0x290A`, `0x290D`; the selections `0x1020` to `0x1040`; `0x1050` to `0x1090`, `0x1100`, `0x2000`) |

What 3ds Max 2020 makes: while every record names an output vertex, it adds each record's offset to the input's
Bezier vertex (a knot's in vector, the knot, its out vector) at the record's output spline and vertex; in the
fixture record k always names vertex k of spline 0, so a record that maps elsewhere is not shown. It follows a
change below it: FixtureESplKnotWide's knot was moved by `[3, 4, 0]`, then its Rectangle widened from 30 to 40; 3ds
Max moves the widened Rectangle's knot (`[-17, 14, 0]`), the stored shape still holds `[-12, 14, 0]`, 5 units off.
After a topology edit the records are `-1, -1` and 3ds Max shows the stored shape whatever the input:
FixtureESplAdded (its spline outlined by 3, a second spline added) widened to 40 afterwards keeps the two
splines of width 30 and 24. FixtureESplExtrude: the same knot move under an Extrude; its `probed` knots are the
moved Rectangle's. In two local scenes outside the corpus (not scenes A and B; the same two scenes throughout
this section) 3 of 15 Edit Spline contexts have every record mapped, 12
records of `-1`.

**Edit Mesh**: `0x2512` holds `0x2740` (`u32`: 0 untouched, 4 or 5 edited; not decoded) and `0x4000`, its edit as
a list of changes to the incoming mesh. stack_emesh (`tools/fixtures/stack_emesh.ms`) shows the records stack_edits
lacks: nineteen Editable Mesh boxes of 20 with 2 x 2 x 2 segments and mapping coordinates under an Edit Mesh, one
per panel action or case (the script's header lists them); its sidecar `tests/fixtures/stack_emesh.eval.jsonl` adds
to stack_edits' keys each face's edge visibility (a mask of 1, 2, 4), the hidden faces and vertices, the vertex
weights (FixtureEMWeight) and every map channel (`maps`, `probed_maps`), and `probed` is the mesh the top Edit Mesh
receives:

| Chunk in `0x4000` | Content | Shown by |
|---|---|---|
| `0x0100`, `0x0110` | `u32` vertex and face count of the incoming mesh; both 0 when nothing was ever edited (the input passes unchanged) | every node; 0 on FixtureEMeshPlain |
| `0x0130` | vertices made: count, then per vertex `i32` source vertex and 3 x `f32` offset; appended, each at its source's incoming position plus the offset, or, with source -1, at the offset | FixtureEMeshCreate (face 0 cloned to an element, moved `[0, 0, -5]`): 3; stack_emesh's FixtureEMDetach, FixtureEMExtrude, FixtureEMChamfer, FixtureEMBreak (vertex 13 five times, offset 0), FixtureEMTess (source -1: three vertices at the positions tessellation gives) |
| `0x0140` | vertex moves: count, then `u32` vertex and 3 x `f32` offset; the index counts the incoming vertices, also after a vertex delete; a move of a made vertex is kept in its `0x0130` offset instead | FixtureEMeshVerts, FixtureEMeshUVW: vertices 0 and 25 by `[2, 3, 4]`; FixtureEMVertDeleteMove: vertex 17 (vertex 0 deleted before); FixtureEMWeld (vertex 0 by `[3.33333, 0, 0]`), FixtureEMCollapse (`[5, 0, 0]`), FixtureEMChamfer (`[0, 2, 0]`); FixtureEMMadeEdits: none (its made vertex moved `[1, 1, 1]` has the offset `[1, 1, 6]`) |
| `0x0170` | vertices deleted: a `0x2700` BitArray of the incoming vertex count; removed after the faces, the others renumbered in order | FixtureEMVertDelete: vertex 13 (its six faces in `0x0270`); FixtureEMWeld, FixtureEMCollapse: vertex 1 |
| `0x0208` | faces made: count, then per face `u32` the face it was made from, 3 x `u32` vertex, `u32` smoothing groups, `u32` flags (high 16 bits: the zero-based material ID; low bits the edge visibility `0x1`, `0x2`, `0x4`); appended. A later ID or group change of a made face is kept in its record, and a made face deleted leaves no record (nor do its made vertices, deleted with it) | FixtureEMeshCreate: `[26, 27, 28]`, group 2, ID 2; FixtureEMMixedA and B: the made face with ID 7 in its record (group 3 it had already); FixtureEMMadeEdits: groups 3 and 5 (20) and ID 4 in its record, the second made face and its three vertices gone |
| `0x0210` | faces remapped: count, then per face `u32` face, `u32` corners (`0x1`, `0x2`, `0x4`: the corners that change), 3 x `u32` vertex (a corner not named holds anything) | FixtureEMFlip (face 14: corners 0 and 1 swapped), FixtureEMWeld, FixtureEMCollapse (the faces of vertex 1 to vertex 0), FixtureEMDetach, FixtureEMExtrude, FixtureEMChamfer, FixtureEMBreak, FixtureEMTess |
| `0x0220` | face attribute changes: count, then `u32` face, `u32` what changes (`0x1`, `0x2`, `0x4` the visibility of edges 1, 2, 3, `0x8` hidden, `0x10` the material ID), `u32` value (the same bits; the zero-based ID shifted left by 5) | FixtureEMeshMatSG: faces 4 and 5, `0x10`, 192 (ID 7); FixtureEMEdges (`0x1`, `0x5`, `0x4` on faces 11, 14, 15), FixtureEMFaceHide (faces 14 and 15, `0x8`, 8), FixtureEMFlip (`0x6`: the edges swapped with the corners) |
| `0x0230` | smoothing changes: count, then `u32` face, `u32` mask, `u32` groups: the face's groups outside the mask stay | FixtureEMeshMatSG: faces 4 and 5, mask 4, groups 4 (group 3 on beside group 2) |
| `0x0270` | faces deleted: a `0x2700` BitArray, `u32` bit count (the incoming face count), then the bits, 8 to a byte | FixtureEMeshDelete: face 4 |
| `0x0300` | `u32` 2 on every edited node (perhaps the incoming mesh's number of map channels, 0 and 1, as `meshop.getNumMaps` gives; the boxes support channel 1 only; not shown otherwise) | |
| `0x0320`, `0x0324`, `0x0328` | map channel 1: `u32` 1, the incoming map vertex count (27) and map face count (48) | every edited node |
| `0x0330` | channel 1's map vertices set: count, then `u32` map vertex and 3 x `f32` | FixtureEMChamfer: map vertex 20 |
| `0x0334`, `0x0338` | channel 1's made map vertices (count, 3 x `f32` each; appended) and map faces (count, 3 x `u32` each, one per made face, in `0x0208`'s order; appended) | FixtureEMeshCreate, FixtureEMCloneUV (3 and 1), FixtureEMExtrude, FixtureEMChamfer, FixtureEMTess, FixtureEMBreak (`0x0334` only), FixtureEMDetach (`0x0334` only), FixtureEMMixedA and B, FixtureEMStacked |
| `0x033B` | channel 1's map faces remapped: the layout of `0x0210` | FixtureEMFlip, FixtureEMDetach, FixtureEMExtrude, FixtureEMChamfer, FixtureEMBreak, FixtureEMTess |
| `0x0340`, `0x0360` | vertex data: `0x0340` a `0x2700` BitArray of the channels kept (bit 1, the vertex weight), `0x0360` `u32` the channel (1), then one `f32` per incoming vertex | FixtureEMWeight: vertex 0 at 2, the others 1 |
| `0x0430` | vertices hidden: a `0x2700` BitArray of the incoming vertex count | FixtureEMVertHide: vertex 17 |

Applied in this order, the result equals 3ds Max's on every Edit Mesh node of stack_emesh and on the five of
stack_edits without a modifier above (the same proof; stack_bases' by its own): the made vertices appended (from the incoming positions), the moves added, the made faces appended,
the face remaps, the attribute and smoothing changes by face index; on map channel 1 the map vertices set, the made
map vertices and map faces appended, the map face remaps; the hidden vertices and the vertex weights; then the
deleted faces removed (the order of the faces left is 3ds Max's), then the deleted vertices, the others renumbered
in order (the map vertices stay: channel 1 keeps its 27 after a vertex delete or a weld). An edit holds one record
of each kind whatever order the panel's actions came in, its indices counting the incoming mesh: an edit of a made
element changes the record that made it (FixtureEMMadeEdits: a made vertex moved, a made face given an ID and a
group, a second made face deleted, which drops its `0x0208` and its vertices' `0x0130` records but not its three
made map vertices in `0x0334`), so in the fixture a made vertex or face is named only by the corners of `0x0208`,
`0x0210` and `0x0338`, never by the index of a move, a remap, a change or a delete. FixtureEMMixedA (vertex 0
deleted, vertex 17 moved `[2, 3, 4]`, a face holding it cloned and moved `[0, 0, 5]`, the made face and two faces
after the deleted ones given ID 7 and group 3, two faces deleted) and
FixtureEMMixedB (the clone, the ID and group, the face delete, the move, the vertex delete) store the same records
but the clone's offset, `[2, 3, 9]` in A (the move made before it is folded in) and `[0, 0, 5]` in B, and both give
3ds Max's result through the order above. An Edit Mesh above an Edit Mesh (FixtureEMStacked) counts the mesh the
lower one gives (`0x0100` 28, `0x0110` 44) and applies to it. A proof in plain Python on `maxdrop/reader` (not
kept) applied every node's records so to the base Editable Mesh (the triangles' edge visibility read from its
`0x0912` flags): vertices within 3.0e-6 file units (FixtureEMWeld; 0.0 on the others), map vertices within 4.8e-8,
and the triangles in order, smoothing groups, material IDs, edge visibility, hidden faces and vertices, vertex
weights and map faces equal on all 19 nodes, the `probed` mesh of FixtureEMStacked (the lower edit) too. Made
vertices from the moved positions put FixtureEMChamfer 2.0 and the mixed twins 4.0 off; a move indexed over the mesh
after the deletes puts FixtureEMVertDeleteMove and the twins 4.0 off. Seen in two local scenes (1661 Edit Mesh
contexts): `0x0170` in 111 contexts, `0x0210`, `0x0340`, `0x0430`, the map records `0x0334`, `0x0338`, `0x033B`, and
`0x0400`, `0x0410`, `0x0420`, each a `0x2700` BitArray (`0x0400` of the vertex count, `0x0420` of the face count: the
selections, shown by stack_select in [A sub-object selection below](#a-sub-object-selection-below)); 121 contexts
have the counts at 0 and 268 the counts but no change. In stack_emesh `0x0400` is sized to the vertices with the
made ones (FixtureEMDetach 30 bits, FixtureEMChamfer 28, saved with the vertices selected), not to the incoming
count `0x0170` and `0x0430` use. Turn and Divide (an edge) and a face made in Create mode are
command modes that need clicks in the viewport: not probed; the fixtures' made faces come from a clone and the
panel's numeric actions.

**Edit Poly**: `0x2512` holds the vertex, edge and face selections `0x0200`, `0x0210`, `0x0220`, the hidden
vertices `0x0224` and the hidden faces `0x0228`, each a container of a `0x2700` BitArray sized to the modifier's
output mesh (FixtureEPDeleteMove: 25 vertices, 45 edges, 21 faces), an empty `0x0240`, then one record per
committed operation, in the order they were committed:

| Chunk | Content |
|---|---|
| `0x0230` | `u32` operation id (the table below) |
| `0x0234` | `0x0600`: `0x0400` the selection it was applied to (a `0x2700` sized to the mesh as it stood; empty, 0 bytes, for a transform), one `0x0410` per parameter (`u32` parameter id, a 4-byte value), an optional `0x0440` (op 53 in stack_epoly, op 38 in a probe: `0x0500` one byte 1, `0x0510` one byte 0; not decoded), `0x0450` (`u32` 4) |
| `0x0238` | optional: the operation's per-node data; empty (0 bytes) after a transform that moved nothing (stack_epoly_b, below) |

Hiding is no operation: FixtureEPHide (two polygons hidden) and FixtureEPHideVert (a vertex) store no record, only
the bits of `0x0228` and `0x0224`; 3ds Max hides the triangles of a hidden polygon. The selection actions (grow,
loop, ring, select by ID or group) have no operation id (`PolyOperationID` 0).

The operation ids are 3ds Max's own numbering of Edit Poly's operations: the interface's `PolyOperationID` (the
.NET wrapper's EPolyMod, interface `0x405e217d, 0x49c2abc`) after `SetOperation` of each name of its operation
enumeration. Every id seen in the local scenes and the corpus (11, 13, 16, 20, 22, 28, 34, 35, 38, 41, 43, 44, 49,
50, 53, 64, 66, 70, 74) was confirmed by a saved record (a probe scene, one Editable Poly box per operation, not
kept), and so were the others marked "file"; "interface" ids come from `PolyOperationID` alone:

| Id | Operation | Source | Id | Operation | Source |
|---|---|---|---|---|---|
| 9 | Cap | file | 38 | Inset | file |
| 10 | Delete Vertex | file | 39, 40 | Extrude Vertex, Extrude Edge | interface |
| 11 | Delete Face (parameter 26: delete isolated vertices) | file, stack_epoly | 41 | Extrude Face (37 height, 36, 120) | file, stack_edits, stack_epoly |
| 12 | Detach Vertex | interface | 43 | Connect Edges | file |
| 13 | Detach Face (to an object: 13, then 11) | file | 44 | Connect Vertices | file |
| 14 | Split Edges | file | 48 | Remove Isolated Map Vertices | interface |
| 15 | Break Vertex | file | 49 | Remove Vertex | file |
| 16 | Collapse Vertex | file | 50 | Remove Edge | file |
| 17, 18 | Collapse Edge, Collapse Face | interface | 51 | Outline | interface |
| 20 | Slice | file | 53 | Transform | file, stack_edits, stack_epoly |
| 21 | Slice Selected Faces | interface | 54 | Delete Edge | file |
| 22 | Weld Vertex (27: threshold) | file | 56 | Create (a vertex) | file |
| 23 | Weld Edge | interface | 57 | Align | interface |
| 25 | Make Planar | file | 59 | Target Weld Vertex | file |
| 26 | Remove Isolated Vertices | file | 61 | Edit Triangulation (a diagonal set) | file |
| 27 | MeshSmooth | interface | 62 | Create Edge | file |
| 28 | Tessellate | file | 63, 64, 65 | Clone Vertex, Clone Edge, Clone Face | file |
| 29 | Retriangulate | file | 66, 67 | Insert Vertex in Edge, in Face | file |
| 30 | Flip Face | file, stack_epoly | 68 | Autosmooth | file |
| 31 | Flip Element | interface | 69 | Set Smooth (56 set, 57 clear) | file, stack_epoly |
| 32 | Bevel | interface | 70 | Set Material (58) | file, stack_epoly |
| 33 | Chamfer Vertex | interface | 74, 75 | Bridge Border, Bridge Polygon | file, interface |
| 34 | Chamfer Edge | file | 76, 77, 78 | Make Planar in X, Y, Z | interface |
| 35 | Cut | file | 80, 82, 84 | Relax, Bridge Edge, Remove Edge Remove Vertices | interface |
| | | | 87, 88 | Make Hard Edges, Make Smooth Edges | file, interface |

stack_epoly (`tools/fixtures/stack_epoly.ms`): seventeen Editable Poly boxes of 20 with 2 x 2 x 2 segments and
mapping coordinates under an Edit Poly, one per case (the script's header lists them), edited through Edit Poly's
own interface. Its sidecar `tests/fixtures/stack_epoly.eval.jsonl` holds stack_emesh's keys but the edge
visibility and weights (`probed` is the mesh the Edit Poly receives) and `poly`, the modifier's own mesh: its
vertices, polygons, their material IDs (one-based) and groups, the hidden polygons and vertices. The records:

- 53, a transform: parameters 14 and 71 (0 and 0); `0x0238` holds `0x12C3` (`u32` the vertex count of the mesh as
  it stands), `0x12C4` (that many 3 x `f32` offsets in object space, 0 on the vertices not moved) and `0x12C5` (the
  node's name, UTF-16). A move at vertex, edge (FixtureEPEdgeMove) or polygon level (FixtureEPFaceMove), a rotation
  (FixtureEPRotate) and a scale (FixtureEPScale), both about the world origin, are all stored so, as offsets per
  vertex (also stack_edits' FixtureEPolyVerts and FixtureEPolyTurbo). Two transforms committed
  one after the other (FixtureEPTwoMoves, a vertex shared) are two records whose offsets add. After a delete the
  count and the indices are those of the mesh the delete left (FixtureEPDeleteMove: 25).
- 70, set material: parameter 58, the zero-based ID (the interface's `materialIDToSet` 6 is ID 7 on the panel and
  in the mesh), on the polygons of `0x0400`.
- 69, set smoothing groups: parameter 56 the groups set, 57 the groups cleared; a polygon's groups become
  `(groups & ~cleared) | set` (FixtureEPSmooth: 4 set, FixtureEPClearSmooth: 2 cleared).
- 30, flip: the polygon's corners reversed after its first, `[a, b, c, d]` to `[a, d, c, b]`. FixtureEPFlip's edge
  selection `0x0210` holds 52 bits where every other 24-polygon node holds 48 (not decoded; the sidecar holds no
  edge list).
- 11, delete faces: the polygons of `0x0400` (24 bits: the incoming count) removed, the others in order; parameter
  26 is Delete Isolated Vertices: 1 removes the vertices no polygon uses, the others renumbered in order
  (FixtureEPDelete, FixtureEPDeleteMove), 0 keeps them (FixtureEPDeleteKeep: 26 vertices, a later move counts 26).
- 41 and 70 on an empty selection (FixtureEPEmptyExtrude, FixtureEPEmptyMat): recorded with an empty `0x0400` of
  24 bits; the mesh is the incoming one (vertices, triangles, groups, IDs, map channel 1 equal). Shown for these two
  ids only: a probe's Slice (20) and Cut (35) record an empty `0x0400` too and change the mesh.
- 41, extrude polygons: FixtureEPolyExtrude of stack_edits (polygon 1 by 5): parameters 37 (5.0, the height), 36 (0)
  and 120 (1.0), no `0x0238`; 3ds Max makes 30 vertices and 56 triangles of 26 and 48. Not replayed.
- A probe (not in the fixtures): three empty extrudes before a real one gave four records 41.

A proof in plain Python on `maxdrop/reader` (not kept) applied every node's records in order to the base Editable
Poly (`geometry.read_mesh`) and the hidden bits to the result: the polygons, their groups and IDs, the hidden
polygons and vertices equal the sidecar's `poly` on all 17 nodes, the vertices within 4.6e-6 file units
(FixtureEPRotate; 0.0 on the others). 3ds Max keeps the vertex order (`eval` and `poly` hold the same vertices)
and cuts each polygon as the incoming mesh had it cut, the same corner pairs on the polygon's corners as they stand
(a flipped polygon so too), in polygon order: so made, the triangles, their groups, IDs and hidden flags equal
`eval` on all 17 nodes. Map channel 1 follows: a transform, an ID, a group change and a hide keep it; a flipped
polygon's map corners follow its corners; a delete drops the deleted polygons' map faces and the map vertices
no map face uses, the others renumbered in order (51 of 54 on the three delete nodes, Delete Isolated Vertices
off too). Edit Poly's block keeps parameter 13 of type 20 (matrix3): 52 bytes, 12 x `f32` rows and a `u32` of
flags, the layout of a context's `0x2510` (identity on every node of stack_edits and stack_epoly); the block
reader reads it as a context's matrix (Parameter blocks). In two local scenes (21 Edit Poly contexts) the
operations are 53 (always with `0x0238`), 64, 34, 28, 38, 41 and 74; the corpus adds 11, 13, 16, 20, 22, 35, 43,
44, 49, 50, 66 and 70.

stack_epoly_b (`tools/fixtures/stack_epoly_b.ms`, run in 3dsmaxbatch): transforms begun and finished without a move,
through the calls the SDK gives the move tool (`TransformStart`, `TransformFinish`) and `Commit`. The sidecar has
stack_epoly's keys. What the file holds:

- Such a transform is a record 53 like any other (parameters 14 and 71, the empty `0x0400`), its `0x0238` a leaf of 0
  bytes: no count, no offsets, no name. It changes nothing: alone (FixtureEPBNothing) the evaluated mesh is the
  incoming one, and before a move (FixtureEPBThenMove, on an Editable Mesh FixtureEPBTriMesh) or between two deletes
  and a move (FixtureEPBBetween) the mesh is that of the other records. 3ds Max gives the same meshes once the file is
  loaded again.
- Not committed before the next operation, it leaves its empty `0x0238` in that operation's own record: 11, 70, 69 and
  30 of FixtureEPBRecords, which act as they do without one. A probe (not in the fixtures): a real move not committed
  before a delete, a material ID or a flip leaves its offsets there too, and 3ds Max does not move the vertices.
- Probes (not in the fixtures): a move by `[0, 0, 0]`, a rotation by 0, a move with nothing selected and one taken back
  by its opposite store their offsets in full, zeros too; `SetOperation #Transform` and `Commit` alone give a record 53
  without `0x0238`.
- Seen only in files not committed (22 local scenes saved by 3ds Max 2013 to 2020, 508 records, an instance's counted
  per object): every `0x0238` that is a leaf is empty and a transform's, its parameters 14 and 71 both 0. One of the
  scenes also has 28 records 53 without `0x0238`.

MaxDrop leaves a transform with an empty `0x0238` out of the operations it replays, and refuses one without `0x0238`
(no fixture holds it) and node data that is a leaf with bytes in it (none seen).

#### Under another context matrix

stack_contexts (`tools/fixtures/stack_contexts.ms`): one Edit Spline, one Edit Mesh and one Edit Poly, each added
to two selected nodes, then edited per node; a second set of pairs has a UVW Map of each node's own above (the
script's header lists the cases). Node A of a pair stands unrotated, node B is of another size, turned 30 degrees
about Z and moved, so the two contexts differ in translation and rotation; the moves were `[2, 3, 4]` in world
space. Its sidecar `tests/fixtures/stack_contexts.eval.jsonl` is written as stack_edits' (`probed` = the UVW Map
off). What the file holds:

| Chunk | Node A | Node B |
|---|---|---|
| `0x2510` | identity rotation; translation: node A's origin relative to the pair's centre (Edit Mesh and Edit Poly pairs `[-22.1962, -6.4641, -10]`); flags 6 | node B's rotation (rows `[0.866025, 0.5, 0]`, `[-0.5, 0.866025, 0]`, `[0, 0, 1]`); translation: node B's origin relative to the pair's centre (Edit Mesh and Edit Poly pairs `[17.8038, 3.5359, -5]`, Edit Spline pair `[16.8397, 1.5359, 2.5]`); flags 4 |
| `0x2511` | the box of both inputs around the centre, the same on both contexts (Edit Mesh pair `[-32.1962, -16.4641, -10] .. [32.1962, 16.4641, 10]`) | the same |
| `0x2513` | `00 00 04 04` | `00 00 04 00` (a UVW Map of the node's own: `00 01 04 00`) |
| `0x2512` | its own records | its own records |

Both derived objects reference the same modifier object, and each context keeps the records of its node only:
Edit Mesh's `0x0140` (A: vertices 0 and 25 by `[2, 3, 4]`; B: vertices 2 and 25 by `[3.23205, 1.59808, 4]`; A's
`0x0270` alone holds the deleted face), one Edit Poly operation 53 per context (`0x12C4`: the same offsets on
vertices 0 and 25, and 2 and 25), Edit Spline's twelve `0x1030` records (A's Bezier vertices 3 to 5, B's 6 to 8,
with the same offsets; `0x1020` 4 on both). Node B's offset is the world move turned into its object space. Edit
Poly's `0x12C5` holds each context's own node name; its block (one for both nodes) keeps parameter 13 the
identity.

The rule: the offsets are in object space, also under a turned and moved context. A proof in plain Python on
`maxdrop/reader` (not kept) added them to the base three ways and compared with the sidecar (`probed` under a UVW
Map): as stored, every node within 3.1e-5 file units (Edit Mesh and Edit Poly A exactly; on the Edit Mesh nodes the
triangles, the deleted one removed, equal in order); through the context matrix (an offset in its space taken back
by its inverse rotation) and through its inverse, every B node 1.8 and 1.4 off, every A node equal (a translation
does not turn an offset). No context with a scale was saved.

The route: with one node of a pair selected, a second Modifier.Move on a shared Edit Spline makes 3ds Max 2020
throw (or crash) whichever node comes second; the fixture moves both nodes' knots in one move with both nodes
selected. Edit Mesh and Edit Poly take one node at a time. Without `node:`, `modPanel.setCurrentObject` of a
shared modifier selects its first node.

#### On other bases

stack_bases (`tools/fixtures/stack_bases.ms`): an Edit Mesh (vertices 1 and 26, on the extrusion 1 and 8, moved
`[2, 3, 4]`; face 5 deleted; face 5 given ID 7, one node each) on an Editable Poly box, a Box and an Extrude of a
Rectangle; an Edit Poly (vertices 1 and 26 moved) on an Editable Mesh box, a Box and an Editable Poly box with a
dead vertex (below); every box 20 with 2 x 2 x 2 segments, no modifier above. Its sidecar's `probed` is the mesh the
edit modifier receives (that modifier switched off), and on the Edit Poly nodes `poly` is the modifier's own mesh
(its vertices and polygons, through its interface). The records are those of stack_edits (Edit Mesh `0x0140`,
`0x0270`, `0x0220`; Edit Poly one operation 53); on the extrusion the Edit Mesh keeps `0x0300` but not `0x0320` to
`0x0328`. A proof in plain Python on `maxdrop/reader` (not kept) built MaxDrop's own base (the reader's Editable Mesh
or Poly, `convert/primitives`, `convert/extrude`), compared it with `probed` and applied the edit:

| Base, modifier | Stored count against `probed` | MaxDrop's base against `probed` | Order known | Edit applied |
|---|---|---|---|---|
| Editable Poly, Edit Mesh | `0x0100` 26, `0x0110` 48: equal | vertices equal in order; triangles equal in order when each polygon, in order, is cut along its stored diagonals (`0x011A` mask `0x20`: `[0, 2]` gives `(0, 1, 2)`, `(2, 3, 0)`), not by a fan of the polygon (the same triangles, the second turned) | yes, by the stored diagonals (the reader keeps them: `MeshData.diagonals`) | exact: vertices 0.0 off, the faces in order with face 4 removed, ID 7 on face 4 |
| Box, Edit Mesh | 26, 48: equal | the same vertices in another order (3ds Max: the bottom grid row by row from `-x -y`, the top grid, then each side ring from `-x -y` counter-clockwise, level by level); 4 of 48 triangles in place | no | no (20 off) |
| Extrude of a Rectangle, Edit Mesh | 8, 12: equal | vertices equal in order; the side triangles equal in order (side quad `(a, b, c, d)` gives `(a, b, c)`, `(a, c, d)`), then the bottom and top caps' triangles: the same count, another diagonal than a fan of MaxDrop's cap polygon (bottom `(3, 2, 1, 0)` gives `(2, 0, 3)`, `(2, 1, 0)`, top `(4, 5, 6, 7)` gives `(6, 7, 4)`, `(6, 4, 5)`) | vertices and side faces yes; cap triangles no | moves exact; the deleted face and the ID (a side triangle) exact; the caps' triangles differ |
| Editable Mesh, Edit Poly | `0x12C3` 26: equal | vertices equal in order; the modifier's polygons are the triangles joined across their hidden edges (24 quads, quad k of triangles 2k and 2k + 1 here) | yes | exact (0.0) |
| Box, Edit Poly | 26: equal | another vertex order (as above) | no | no (20 off) |
| Editable Poly with a dead vertex, Edit Poly | 26: the stored count, the dead vertex included (25 live) | vertices equal in order once the dead one is left out | yes: the offsets by stored index, the dead one's dropped | exact (0.0) |

Which triangles 3ds Max makes of an Editable Poly, checked on every sidecar whose base is one (stack_bases,
stack_contexts, stack_deform, stack_edits, stack_epoly, stack_ffd, stack_ffd_b, stack_ffd_c, stack_noise, stack_rest,
stack_select, stack_smoothed, stack_soft,
stack_xform: 3ds Max's TriMesh of the polygons under `probed` or `eval`, every node whose polygons all have a rule):
polygon after polygon, a quad whose stored diagonal is `(a, a + 2)` gives `(a, a + 1, a + 2)`, `(a + 2, a + 3, a)`,
its corners counted mod 4, exact in order on 6,746 quads of `(0, 2)` and stack_ffd_b's of `(1, 3)`, also after an FFD,
a Noise, an XForm or an Edit Poly moved the vertices (their `probed`): the diagonals stay; a triangle stores none.
`tests/unit/test_stackeval_bases.py` compares them, 100 nodes. A stored `(2, 0)` follows the same rule: `(2, 3, 0)`,
`(0, 1, 2)` (stack_smoothed's FixtureSmEditMeshPoly, a grid made an Editable Poly from triangles; its `probed`).
Polygons of 10 and 16 corners (uvwmap, uvwmap_oblique) lie under no modifier that shows their triangles.

MaxDrop applies the "go" rows (`maxdrop/convert/stackeval/`, `tests/unit/test_stackeval_bases.py` against the
sidecar): an Edit Mesh on an Editable Poly cuts its polygons so first (a polygon of more than 4
corners, missing diagonals or dead elements: refused); an Edit Poly on an Editable Mesh moves its vertices (above it
the mesh is no kind a Smooth or an Edit Mesh evaluates: 3ds Max's polygons there are the triangles joined across
hidden edges), on an Editable Poly with dead vertices it drops their offsets (dead faces without a dead vertex:
refused). An Edit Poly above an Edit Mesh meets triangles as on an Editable Mesh (3ds Max's object there is a triangle
mesh too): no fixture holds that pair. On a Box, and on every other primitive, both stay refused (3ds Max's order is
not MaxDrop's). An Edit Mesh above the extrusion of one closed spline in one segment with both caps (the shape of the
proof, any count of points) cuts each side quad `(a, b, c, d)` into `(a, b, c)`, `(a, c, d)` and keeps the caps whole,
counted as 3ds Max's `k - 2` triangles each: a deleted side face or one given an ID is exact. Its moves stay refused
(they take the caps out of their plane, so 3ds Max's result depends on the caps' triangles, which one Rectangle does
not show), and so does a change to a cap face, a cap that is not flat or any other extrusion (several segments,
splines or holes). An Edit Mesh that changes nothing passes the polygons on; 3ds
Max then holds triangles of them, which a Smooth above evaluates as a primitive's (flat polygons only). One that only
hides faces passes them on so where it cannot be replayed (a Box): the hidden flag, which MaxDrop does not keep, changes
no triangle (FixtureEMFaceHide). One that only changes edge visibility stays refused there: 3ds Max's polygons are
the triangles joined across hidden edges, so the polygons below may no longer be 3ds Max's, and the faces the record
names are not known.

The Cylinder under the Smooth (above) has MaxDrop's vertices in 3ds Max's order, its triangles in another (3ds Max
ring by ring, MaxDrop side by side): the Smooth needs neither.

The dead vertex: its four faces flagged and deleted through the SDK's `MNMesh.DeleteFlaggedFaces` (the .NET
wrapper), which marks the vertex, the faces and four edges dead without collapsing them; 3ds Max saves them so (see
[Geometry](#geometry)). `polyop.getNumVerts` and the Edit Poly's own lists count them (26 vertices, 24 faces), the
evaluated TriMesh does not (25, 40) and numbers the vertices after the dead one one lower.

### A sub-object selection below

stack_select (`tools/fixtures/stack_select.ms`): ten cases, each twice: `...Sub` left in a sub-object level with a
selection, `...Obj` the twin with the same selection stored and left at object level (the script's header lists
them). Every base is a box of 20 with 2 x 2 x 2 segments; the level and the selection are set as the modify panel
sets them, before the modifier under test is added, soft selection off. Its sidecar
`tests/fixtures/stack_select.eval.jsonl` is written as stack_bases' (`probed` = the modifier under test switched off)
and on the UVW Map nodes adds map channel 1 (map vertices and map faces) of both meshes, `maps` and `probed_maps`;
the saved file, loaded again, gives the same evaluated meshes and channels, so the level is in the file. Probe files
of one node each, saved twice at object level and once in a sub-object level (tools/maxdiff.py), and the twins
show where each object keeps its level and its selection:

| Object | Level | Selection |
|---|---|---|
| Editable Poly | `0x08FE`'s `0x0130`: `u32` 0 object, 1 vertex, 3 face (polygon level) | bit `0x1` of the flags of a vertex (`0x0100`), of a face (the mask `0x01` field of `0x011A`) and of an edge (`0x010A`; no edge selected in the fixture) |
| Editable Mesh | `0x08FE`'s `0x092A`: `u32` 1 object, 2 vertex, 4 face | `0x092C` vertices, `0x092D` faces (`0x092E` edges, none in the fixture): each a container of a `0x2700` BitArray, left out when nothing is selected |
| Edit Mesh | the modifier's own `0x2800`: `u16` 0 object, 1 vertex, 3 face | per context, in `0x2512`'s `0x4000`: `0x0400` vertices, `0x0420` faces (`0x0410` edges, none in the fixture), each a container of a `0x2700`, left out when empty |
| Edit Poly | the modifier's own `0x0100`: `u32` 0 object, 1 vertex, 4 polygon | per context, in `0x2512`: `0x0200` vertices, `0x0220` faces (`0x0210` edges, none in the fixture), each a container of a `0x2700` |

The level of an Edit Mesh or an Edit Poly is kept on the modifier object, so one for every node it is on (no
shared one at a sub-object level in the fixture); the selections are per context. Beside the level the files hold the panel's state, not needed to evaluate: an Editable Poly's `0x08FE`
`0x0140` (3 vertex, 4 face) and an Editable Mesh's `0x0928` (`0x401`, `0x800`); the object's `0x4038` (the panel's
level: Editable Poly 1 vertex, 4 polygon; Editable Mesh 1 vertex, 3 face); two entries of the object's or the
modifier's `0x2150`, whose `0x0120` names `(0x5B3B25FC, 0x35AF6260)` and `(0x1CEF158C, 0x1DA8486F)`, holding the
panel's level in their `0x0130`; Edit Mesh's context `0x2740` is 5 when the file was saved with the modifier open
in the panel at a sub-object level, else 4 (the fixture's 4 on every node, either level).

A modifier added above a selection gets a context of the selection: its `0x2511` box is the box of the selected
vertices (or of the selected faces' vertices) around their centre, its `0x2510` a translation by minus that centre
(the FFD nodes `[-5, -5, -15]` and a box of `[-5, -5, -5] .. [5, 5, 5]`; the UVW Map nodes `[-5, -5, -20]` and
`[-5, -5, 0] .. [5, 5, 0]`; the Smooth nodes, whose selection spans the box, `[0, 0, -10]`); at object level the object's box and the identity. The
FFD's lattice and the UVW Map's gizmo (length and width 10, height 1 over the flat selection) are fitted to it. A
proof in plain Python on `maxdrop/reader` (not kept) decoded the level and the selection of the object right below
the modifier (the Edit Mesh or Edit Poly where there is one, else the base) and applied the modifier to "the
selection only" and to "everything", with the stored context:

| Modifier above | Level below | 3ds Max acts on | Nodes | Largest deviation: selection only / everything |
|---|---|---|---|---|
| FFD 2x2x2 (points 7, 6, 1 moved) | vertex | the selected vertices only; the unselected stay, also the three inside the lattice | FixtureSel{Poly,Mesh,EMesh,EPoly}VertFFDSub | 4.8e-7 / 3.0 |
| FFD 2x2x2 | object | every vertex ([Smooth and FFD 2x2x2](#smooth-and-ffd-2x2x2)) | the four ...Obj | 4.0 / 4.8e-7 |
| Smooth, auto smooth at 30 degrees | face | the selected faces: they get groups by the auto smooth rule among themselves, the others keep theirs (group 20 on all 32 unselected triangles); 14 hard edges, those between two sides of the selection and around it | FixtureSel{Poly,Mesh}FaceSmoothSub | equal (groups kept, 14 = 14 hard edges) / 24 hard edges |
| Smooth | object | every face | the two ...Obj | 14 hard edges / equal (24) |
| UVW Map, planar, U tile 2, V tile 3 | face | the selected faces' corners; the others keep the stored channel (map vertices 54 to 57 on a poly, 27 to 31 on a mesh: the selected faces get four map vertices of their own; on the poly a stored one only they used is dropped) | FixtureSel{Poly,Mesh,EMesh,EPoly}FaceUVWSub | U, V 5.6e-7 / 4.0 |
| UVW Map | object | every face | the four ...Obj | 3.0 / 4.9e-7 |

Go / no-go: the reader can tell from the file when a modifier acts on a selection only, exactly for the pairs above:
when the object right below it that keeps a selection (an Edit Mesh or an Edit Poly, else the base) is in a level
other than object, the modifier acts on that level's selection (vertex: the selected vertices; face: the selected
faces), and its context, stored, is the selection's. The fixture's bases below an Edit Mesh or an Edit Poly are at
object level. MaxDrop reads the level and the selection (`reader.geometry` SubObject, `reader.edits`) and applies
the rule of the table (P2, settled by maxdrop-8gz.6.3; `convert/stackeval/selection.py`): every node of stack_select
equals 3ds Max's (`tests/unit/test_stackeval_sidecars.py`, `tests/unit/test_uvwmap.py`). What the Open list below names
is refused: a modifier above such a selection is not applied, a line in the report. On the Smooth nodes 3ds Max hands
the selected regions groups 1 and 2; the faces around keep 20.

The route: the Create panel takes an Editable Poly back to object level (its `GetEPolySelLevel` answers `#object`
after `max create mode`); selecting another node in the Modify panel does not, so the fixture script stays there.

#### A soft selection

stack_soft (`tools/fixtures/stack_soft.ms`): stack_select's four vertex FFD cases (an Editable Poly, an Editable
Mesh, an Edit Mesh on an Editable Mesh, an Edit Poly on an Editable Poly, each in vertex level with the same four
vertices selected under the same FFD 2x2x2), each twice, both left in vertex level: `...Soft` with Use Soft Selection
on (falloff 15, pinch 0, bubble 0, distance in space), `...Hard` with it off. Its sidecar
`tests/fixtures/stack_soft.eval.jsonl` is written as stack_select's (`eval`, `probed`). Probe files of one node per
holder, saved twice with soft selection off and once on (tools/maxdiff.py, scratch, not kept), show where the switch
is kept, 0 off and 1 on:

| Object | Soft selection switch |
|---|---|
| Editable Poly | its ParamBlock2 of block id 0 (reference slot 0): parameter 4, a bool (9 falloff, 10 pinch, 11 bubble beside it); on, the `0x08FE` also gets `0x0200` (`u32` 1) and `0x0210` (a weight per vertex), not decoded |
| Editable Mesh | the object's own `u32` `0x4020`, beside `0x08FE` |
| Edit Mesh | the modifier's own `u32` `0x2820`, beside its level `0x2800` |
| Edit Poly | its ParamBlock2 of block id 0: parameter 5, a bool |

Every other committed fixture stores the switch, off, on every Editable Poly, Editable Mesh, Edit Mesh and Edit Poly
(saved_as_2017 to 2019 included). With it on 3ds Max moves the vertices around the selection too: on every Soft node
16 of the 26 vertices move (2 on a Hard node), the selected ones by other amounts than on the Hard twin, as the FFD's
context is not the selection's: its `0x2511` box is the object's whole box, `[-10, -10, -10] .. [10, 10, 10]`
around `[0, 0, 10]` (the box of the vertices within the falloff is the same here: the two are not told apart). The
Hard nodes equal stack_select's FFD Sub nodes. MaxDrop reads the switch (`reader.geometry` SubObject.soft,
`reader.edits` read_edit_mesh_soft and edit_poly_soft) and, at a sub-object level, passes no selection up when it is
on or not read (`convert/stackeval`: "a soft selection"): a modifier above that acts on a selection is not applied,
a line in the report; stack_soft's Hard nodes equal 3ds Max's.

### Attribute Holder, Skin, Morpher and Physique at rest

stack_rest (`tools/fixtures/stack_rest.ms`): Editable Poly boxes of 20 with 2 x 2 x 2 segments, each with the
modifier under test and a UVW Map above it (FixtureRestSkin also a TurboSmooth above that); the script's header lists
the cases. Its sidecar `tests/fixtures/stack_rest.eval.jsonl` holds per node, in object space, 3ds Max's evaluated
mesh under `eval`, under `probed` the same with the modifiers above the one under test switched off (its output) and
under `below` with the modifier under test switched off too (the mesh it receives); a bone's three are the same.
stack_rest_b (`tools/fixtures/stack_rest_b.ms`, the same boxes, a UVW Map above each modifier, its sidecar as
stack_rest's) adds Skins under an object offset (the skinned node's pivot moved and turned before the binding: at
rest, the bone turned and moved after it, node and bone turned and moved together; the bone's pivot moved and turned:
at rest, posed) and Morphers of four channels (each target moving other vertices or along another axis) with the
global limits on (-20 / 60) and off, channels past them, with their own limits (-10 / 30) and switched off, and two
channels left at 0 by the default limits (0 / 100).

| Class | ClassID, superclass | References | Its own data |
|---|---|---|---|
| Attribute Holder (MAXScript `EmptyModifier`) | `(0x6335C722, 0x86DAB700)`, `0x810` | none | `0x0010`, 8 bytes `01 00 00 00 00 00 00 00` (not decoded); no `0x2512` in its context |
| Skin | `(0x0095C723, 0x00015666)`, `0x810` | `0x2034` of 22 slots with one bone: 0 ParamBlock2, 1 Bezier Point3, 2 to 6 ParamBlock2, 7 to 9 empty, 10 the bone's node, 11 and 12 Bezier Point3, 13 to 16 Bezier Float, 17 to 21 empty | `0x0480` the bone's node matrix when it was bound (`0x03E8`: 12 `f32`, rows 1 to 4, then `0x03F2`), `0x0025` the inverse of the bone's object matrix (its offset times its node matrix: the inverse of `0x0480` for a bone without an offset); per context, in `0x2512`: `0x0010` the skinned node's object matrix (its offset times its node matrix) when it was bound, `0x0040` the vertex count (26), `0x0490` 52 bytes per vertex (the weights: not decoded), `0x0510` the skinned node's index. Not decoded: on the Skin `0x0020` (1), `0x0520`, `0x0030`, `0x0160`, `0x0400`, `0x0410`, `0x0230`, `0x0490` (empty), `0x0530`, `0x0550`; in `0x2512` `0x0540`, `0x0560`, `0x0220`, `0x0240`, `0x0250`, `0x0460`, `0x0500` |
| Morpher | `(0x17BB6854, 0xA5CBA2A3)`, `0x810` | `0x2035` announces 3001 slots, 0 to 100 hold old ParamBlocks: slot 0 the global settings (6 parameters: 0 Use Limits, an `int`, 1 by default; 1 and 2 its Minimum and Maximum, `f32`, 0 and 100 by default; 3 to 5 `int`, not decoded), slot k channel k's, whose one parameter is held by a controller (a Bezier Float: the channel's value in percent, `0x2501`) | channel k in `0x0200` + k - 1 (100 containers): `0x0101` the point count (0: an empty channel), `0x0140` the target's points (3 `f32` each, object space), `0x0150` one `f64` per point (1.0: not decoded), `0x0160` per point the offset of one percent (3 `f32`: (target - base) / 100), `0x0110` a `0x2700` BitArray of the points, `0x0120` the UTF-16 channel name (the target's name, kept after the target is deleted; `- empty -` on an empty channel), `0x0130` 7 values of 4 bytes (`u32` 1 on a channel in use, 0 on an empty one; `u32` 1 and 0 (not decoded) around the `u32` of the channel's own Use Limits (1 on); its own Minimum and Maximum, `f32`, 0 and 100 by default; `u32` Channel Active, 0 on a channel switched off; 28 bytes); not decoded: a channel's `0x0180`, `0x0182`, `0x0183` (4 bytes each), the modifier's `0x0180`, `0x0185`, `0x0191`, `0x0195` |
| Physique | `(0x00000100, 0)`, `0x810` | none | one container `0x2703` (not decoded); no `0x39BF` (no name, read with every switch on); in its context a `0x2512` holding a `0x2504` (not decoded) |

The bones are Bone objects `(0x28BF6E8D, 0x2ECCA840)`, superclass `0x10`, references `[ParamBlock2]`: MaxDrop builds
them as placeholders ("Bone"); their nodes have the flag `0x4` ([Nodes](#nodes)). A custom attribute on the Attribute
Holder (FixtureRestAttrCA) is kept as on any object that has one (the fixture's Standard materials and two TVNodes
have the same chunk): `0x21B0` holds a `0x1020` `u32`, the index of a CustAttribContainer `(0x5DDB3626,
0x23B708DB)`, superclass `0x100`, whose references are the attributes (FixtureRestCA: its ClassID is the attribID of
its definition, `(0x5A3C1E01, 0x2B7D4F02)`, superclass `0x1160`, references `[ParamBlock2]`) and whose `0x1030` names
its owner.

A proof in plain Python on `maxdrop/reader` (not kept) compared the base mesh (`geometry.read_mesh`) with `below`,
and `below` with `probed`, per node (largest deviation, file units):

| Node | base / `below` | `below` / `probed` | Rule from the file / `probed` |
|---|---|---|---|
| FixtureRestAttr, FixtureRestAttrCA | 0 | 0 | |
| FixtureRestSkin (bone where it was bound; a TurboSmooth above) | 0 | 0 | the bone's node matrix equals `0x0480` within 1.6e-8 |
| FixtureRestSkinPosed (the bone moved by `[4, -3, 6]` after the binding) | 0 | 6 | p * S * inverse(B) * N * inverse(S'), with S the skinned node's bound matrix (`0x2512`'s `0x0010`), B the bone's (`0x0480`), N the bone's node matrix at frame 0 and S' the skinned node's: 1.6e-7 |
| FixtureRestMorph (channel 1 at 0 %) | 0 | 0 | |
| FixtureRestMorphHalf (channel 1 at 50 %) | 0 | 5 | p + v * `0x0160`, v the channel's value (50): 7.5e-8 |
| FixtureRestPhysique (attached to nothing) | 0 | 0 | |
| stack_rest_b: FixtureRestBSkinPivot (an object offset, at rest) | 1e-6 | 4.9e-7 | `0x0010` equals the skinned node's object matrix at frame 0 within 3.7e-7 (its node matrix: 5 apart); the rule with S and S' the skinned node's object matrices (S' at frame 0), B and N the bone's node matrices: 2e-6; with S' its node matrix: 10.6 |
| FixtureRestBSkinPivotPosed (the bone turned and moved) | 3.8e-6 | 9.4 | the same rule: 9e-6; with S' the node matrix: 11 |
| FixtureRestBSkinPivotMoved (node and bone turned and moved together) | 2e-5 | 2.3e-5 | `0x0010` keeps the bound object matrix (5.2 from the one at frame 0); the same rule: 2e-5; with S' the node matrix: 10.6 |
| FixtureRestBSkinBonePivot (the bone with an offset, at rest) | 0 | 4e-6 | `0x0480` equals the bone's node matrix within 2.7e-8 (its object matrix: 0.7 apart); the same rule: 4.6e-6 |
| FixtureRestBSkinBonePivotPosed (the same, the bone turned and moved) | 0 | 8.3 | the same rule: 1.6e-5 |
| FixtureRestBMorphGlobal (global limits -20 / 60; channels at 150, -40, 50 switched off, 50 with its own limits -10 / 30) | 0 | 6 | the channels at 60, -20, 0, 50 % (each channel's vertices and axis apart) |
| FixtureRestBMorphFree (global limits off; channels at 150, 50 and -40 with their own limits -10 / 30, 50 switched off) | 0 | 15 | the channels at 150, 30, -10, 0 % |
| FixtureRestBMorphClamped (global limits 0 / 100; channels at -40, 50 switched off) | 0 | 0 | |

So at rest each passes the mesh it receives unchanged, exactly; the UVW Map and the TurboSmooth above act on it as
on the base. The UVW Maps were added after the pose: on the twins their gizmo fits the posed mesh, not the one
below. 3ds Max bounds a channel's value as it evaluates it (the controller keeps 150): by the global limits when
they are on, whatever the channel's own; else by the channel's own when they are on; else not at all. A channel
switched off moves nothing, whatever its value. What tells rest from posed in the file, without evaluating the
modifier: a Morpher is at rest when every channel switched on that holds points reads 0 at frame 0 within those
limits; a Skin is at rest when its bone's node matrix at frame 0 equals the matrix of `0x0480` and the skinned node's
object matrix equals `0x2512`'s `0x0010`, or both moved together (the rule above is the identity; the fixtures show
one bone; the layout with several is not known). Physique could not be attached by script (3ds Max 2020 has no
MAXScript route: the panel's pick only), so its rest is not shown.

### Noise

stack_noise (`tools/fixtures/stack_noise.ms`): Editable Poly boxes of 20 with 4 x 4 x 4 segments, each with a Noise
(Animate Noise off, scale 7 unless said, so that no vertex sits on a whole noise coordinate in the first octave,
where the noise is 0):
strength on one axis (FixtureNoiseZ), on three (FixtureNoiseXYZ, `[4, 3, 5]`), seed 7, scale 13, fractal (roughness
0.3, iterations 4), the gizmo moved by `[3, -2, 4]`, the center moved to `[2, 1, -3]`, and FixtureNoiseUVW under a
UVW Map. Its sidecar `tests/fixtures/stack_noise.eval.jsonl` holds per node `eval`, `probed` (the UVW Map off) and
`below` (the Noise off too), as stack_rest's.

**Noise** `(0xF997B124, 0)`, superclass `0x810` (MAXScript `NoiseModifier`): references `[gizmo
Position/Rotation/Scale (Position XYZ, Euler XYZ, Bezier Scale), center Position XYZ, old ParamBlock]`; the gizmo's
and the center's position are the values of their three Bezier Floats (`0x7127` / `0x2501`): FixtureNoiseGizmo
`[3, -2, 4]`, FixtureNoiseCenter `[2, 1, -3]`, `[0, 0, 0]` on the others. Its context: `0x2510` identity, `0x2511` the
box, `0x2513` `00 01 04 00`; no `0x2512`. The old ParamBlock (`0x0001` 9, `0x0005` 1):

| Index | Parameter | Value chunk | stack_noise |
|---|---|---|---|
| 0 | seed | `0x0101` int | 0; FixtureNoiseSeed 7 |
| 1 | scale | `0x0100` float | 7; FixtureNoiseScale 13 |
| 2 | fractal | `0x0101` int (0 / 1) | 0; FixtureNoiseFractal 1 |
| 3 | roughness | `0x0100` float | 0; FixtureNoiseFractal 0.3 |
| 4 | iterations | `0x0100` float | 6 as created; FixtureNoiseFractal 4 |
| 5 | animate (Animate Noise) | `0x0101` int (0 / 1) | 0 |
| 6 | frequency | `0x0100` float | 0.25 as created |
| 7 | phase | `0x0201` (held by a controller: the block's one reference, a Bezier Float with two keys, 0 at tick 0 and 16000 at tick 16000, frame 100) | not used with Animate Noise off |
| 8 | strength | `0x0103` point3 (3 `f32`) | `[0, 0, 5]`; `[4, 3, 5]` |

What the sidecar shows (a proof in plain Python on `maxdrop/reader`, not kept, with 3ds Max's `noise3` sampled in
the session): with Animate Noise off, a vertex p in object space (the context's matrix is the identity on every node)
moves by `strength * d`, axis by axis, where `q = p - gizmo position - center` (each tried alone), `s = q / scale +
(0.5, 0.5, 0.5)` and

- `d.x = N(s.y, s.z, w)`, `d.y = N(s.x, s.z, w)`, `d.z = N(s.x, s.y, w)`: each axis reads the two other coordinates. N
  is MAXScript's `noise3`, unscaled. w is a whole number the seed picks: a lookup of the seed modulo 512 in N's own
  permutation (one offset fits the 21 seeds sampled: 0 to 16, 100, 1000, 12345, 65535).
- Fractal: N replaced by `sum over i < iterations of N(2^i s.a, 2^i s.b, 2^i w) * 2^(-i H)`, `H = 1 - roughness`
  (Musgrave's fBm, lacunarity 2; the third input is scaled too).

With N sampled from 3ds Max (below), every vertex of every case lies within 7.8e-6 file units of the sidecar (its
seven digits and 3ds Max's float arithmetic), the fractal case included; the UVW Map above moves nothing.

N itself, sampled through MAXScript: Perlin's gradient noise of 1985 (the reference `noise3`) over a lattice of period
512 on each axis: 0 at every lattice point, the cubic `3t^2 - 2t^3` between them, one unit gradient per table entry. The
gradient table is reproduced from a published algorithm: the C runtime's `rand()` of Microsoft's compiler (`x = x *
214013 + 2531011`, 15 bits from bit 16), from a state whose low 26 bits are `0x85E85` (only those bits reach the table),
512 entries in turn, each a 1D, a 2D, a 3D and a 4D gradient: one `rand() % 1024 - 512`, then 2, 3 and 4 such values
drawn again until their length is at most 512 (no equality seen), normalized; `noise3` uses the 3D ones. Every lattice
gradient sampled (1,649 lattice points: the 512 of each axis through the origin and a corner of 7 x 7) is one of these,
within 3e-7. The permutation of 512 that picks a lattice point's entry (`P[P[x] + y] + z`, with offsets per axis that
the samples fix only together with the table) is not reproduced: no shuffle of the same `rand()` stream gives it
(Fisher-Yates down or up, `% 512` or `% (i + 1)`, starting up to 1,500 draws after the table or before it, under any
rotation and value offset; the two `% 512` shuffles up to 20,000 draws after it). With the permutation sampled out of
3ds Max, `noise3` matches 3ds Max within 1.3e-7 (the rule's 7.8e-6 above); MaxDrop does not
commit such a table. It approximates the Noise instead (`maxdrop/convert/stackeval/noise.py`): the rule above on
Perlin's reference `noise3` with tables of its own (512 unit gradients drawn inside the unit ball and a Fisher-Yates
permutation, both from SplitMix64 started from a constant of MaxDrop's, their hash pinned by a test; the seed picks
w from that permutation), compared with the sidecar by statistics of `d` over the seeds 0 to 511 (mean, RMS, largest
magnitude, roughness along the triangles' edges), never vertex by vertex (`tests/unit/test_stackeval_noise.py`).

## Layers

A layer is an object of class Base Layer `(0x7E9858FE, 0x1DBA1DF0)`, superclass `0x10F0`; a node's slot 6 points
to it. layers_flags has three (`0`, FixtureLayerA, FixtureLayerB), layers_more seven (`0`, FixtureHiddenLayer,
FixtureFrozenLayer, FixtureNoRenderLayer, FixtureParentLayer, FixtureChildLayer, `FixtureLäyer中`), layers_nested
eight (`0`, FixtureHiddenParentLayer, FixtureHiddenChildLayer, FixtureFrozenParentLayer, FixtureFrozenChildLayer,
FixtureTopLayer, FixtureMiddleLayer, FixtureBottomLayer), layers_render seven (`0`, FixtureNoCastLayer,
FixtureNoReceiveLayer, FixtureNoRenderLayer, FixtureOnLayer, FixtureNoRenderParent, FixtureChildLayer), the saved_as
fixtures two (`0`, `FixtureLäyer中`), the other fixtures one (`0`):

| Chunk | Content | Shown by |
|---|---|---|
| `0x1010` | the layer name, no terminator: UTF-8 in every file 3ds Max 2020 saves (saved_as included), unlike the UTF-16 node names | layers_flags: `46 69 78 ...` (`FixtureLayerA`), `30` (`0`); layers_more: `46 69 78 74 75 72 65 4c c3 a4 79 65 72 e4 b8 ad` (`FixtureLäyer中`) |
| `0x1020` | `u32` flags: `0x100000` hidden, `0x200000` frozen (the node's bits) | layers_more: `0x100000` on FixtureHiddenLayer, `0x200000` on FixtureFrozenLayer; layers_nested: `0x100000` on FixtureHiddenParentLayer and FixtureTopLayer, `0x200000` on FixtureFrozenParentLayer, `0` on the layers below them; `0` on every other layer of every fixture |
| `0x1050` | `u32`, bit `0x8000` = renderable, `0x200` = Cast Shadows, `0x400` = Receive Shadows: the layout of a node's `0x099C`, read for its By Layer nodes (all on without the chunk) | `0x0B00D600` on every layer but layers_more's FixtureNoRenderLayer, `0x0B005600`, and layers_render's FixtureNoCastLayer `0x0B00D400`, FixtureNoReceiveLayer `0x0B00D200`, FixtureNoRenderLayer `0x0B005600`, FixtureNoRenderParent `0x0B005000` |
| `0x1090` | `u8`, not `0` = the layer has a parent layer | layers_more: `1` on FixtureChildLayer; layers_nested: `1` on FixtureHiddenChildLayer, FixtureFrozenChildLayer, FixtureMiddleLayer and FixtureBottomLayer; `0` on every other layer of every fixture |
| `0x10A0` | the parent layer's name, UTF-16LE (not read: `0x10B0` names it) | layers_more: `FixtureParentLayer` on FixtureChildLayer; layers_nested: `FixtureMiddleLayer` on FixtureBottomLayer, `FixtureTopLayer` on FixtureMiddleLayer |
| `0x10B0` | `i32` the parent layer's object index | layers_more: FixtureChildLayer's is FixtureParentLayer's (`0x236`), a higher index than its own; layers_nested: FixtureBottomLayer's is FixtureMiddleLayer's, whose is FixtureTopLayer's |

A layer's flags are not copied to its nodes (see [Nodes](#nodes)); a parent layer may hold no node
(FixtureParentLayer).
Nor are they copied to the layers below: layers_nested's hidden and frozen parent layers carry the bit, their child
layers (and the middle and bottom layers of its three-level nest) have `0x1020` = `0` and `0x0B00D600`, their
nodes `0x800`. 3ds Max still treats them as hidden or frozen: MAXScript's `isHidden` / `isFrozen` of those layers
and of their nodes answer true (the oracle's layer flags; .NET `ILayer.IsHidden(true)`, while `IsHidden(false)`
is the layer's own bit), and in a probe's scanline render a node below a hidden parent layer shows nothing. The
importer follows that: a hidden layer's collection is excluded, which leaves out the collections below it, and a
frozen layer's `hide_select` reaches the objects of the collections below.
The one Layer Manager `(0x0D7374FC, 0x51FF028E)`, superclass `0x200`, references the layers
in `0x2034`: slot 0 is layer `0`, then the others in the order the fixture scripts made them, the order of the
oracle's `layers` (`test_scene.py` checks names, order, flags and parent of every fixture's layers against the
oracle).

## Named selection sets

`maxdrop/reader/selsets.py` reads them. The fixture compounds_helpers has two that share a node, their members in
`compounds_helpers.params.jsonl`; `tests/unit/test_selection_sets.py` checks the names, members and order against it:

- one object of class NamedSelSetList `(0x8D52, 0)`, superclass `0x100` (every fixture has one, empty in the others):
  its references are the sets in order, `0x0100` (`u32`) their number.
- a set is an object of class NodeNamedSelSet `(0x8D51, 0)`, superclass `0x100`: its references (`0x2034`) are the
  nodes, by **object index**, not by handle, in the order the set was given; `0x0100` (`u32`) is their number, `0x0110`
  the set's name (UTF-16LE). A node may be in several sets (FixturePointTop).

Seen only in files not committed: 27 sets in 11 of 331 local scenes, none to 295 nodes each, all of these two classes; 4
sets are empty (no `0x2034`). One set has `0x2035` in place of `0x2034`, with 9 references where `0x0100` says 129:
members deleted since, probably. So the references are the members, by slot, and `0x0100` is not read. Sets of vertices,
edges or faces are kept with their object and are not these; they are not read.

MaxDrop makes a collection of each set (`maxdrop/build/collections.py`), its name in the custom property
`maxdrop_selection_set`, below one named Selection Sets, excluded from the view layer: an object of a hidden layer
would come back into the view layer through an included one, and an object of a frozen layer could be selected through
it. Renders of compounds_helpers, layers_nested, layers_more and layers_flags with and without a set of every node are
equal on Blender 4.2, 4.5 and 5.2, in Cycles and in Workbench (maxdrop-0nh.32; EEVEE was not compared).

## Hierarchy

- Parents are object indices, so nodes with the same name stay apart: in hierarchy one `FixtureTwin` is a
  child of FixtureRoot and the other is top level.
- The oracle lists nodes pre-order from the root, children in 3ds Max's order. On every fixture that equals a
  pre-order walk with each node's children sorted by object index. In layers_flags the group head has a higher
  node handle (6) than its members (4, 5) but a lower object index, and comes first in both orders.

## Transform controllers

`maxdrop/reader/controllers/` turns a node's slot-0 controller into matrices at frame 0;
`tests/unit/test_controllers_fixtures.py` checks every node of every fixture against the oracle's `transform` and
`object_transform` (within 1e-4, per element).

- Matrices are in Max's row-vector convention: a point times the matrix, row 4 = translation, `A * B` applies `A`
  first; this is the oracle's 12-float layout.
- Every fixture node's controller is a Position/Rotation/Scale `(0x2005, 0)` (but lookat's and the controllers
  fixture's camera, see [Look At](#look-at)) with reference slots 0 = position, 1 = rotation, 2 = scale; by default
  Position XYZ `(0x118F7E02, 0xFFEE238A)`, Euler XYZ `(0x2012, 0)` and Bezier Scale `(0x2010, 0)`. Position XYZ,
  Euler XYZ and ScaleXYZ `(0x118F7C01, 0xFEEE238B)` reference three float controllers in slots 0, 1, 2 (x, y, z;
  ScaleXYZ's in percent in MAXScript, stored as factors).
- Euler angles are radians. hierarchy: FixtureRoot's Z angle `0.5236` gives row 1 = `[0.866025, 0.5, 0]`, a
  standard row-vector rotation. `0x1003` = `i32` axis order: 0 for XYZ (X applied first; also after switching
  another order back to XYZ), 101, 102, 103, 104, 105 for XZY, YZX, YXZ, ZXY, ZYX (the first letter applied first),
  106, 107, 108 for XYX, YZY, ZXZ (not read: an issue, XYZ used). controllers: FixtureEulerMulti and one node per
  other Tait-Bryan order, each with three angles.
- Bezier Scale holds `0x2505`: 3 x `f32` scale, then the scale axis as a 4 x `f32` quaternion, scale matrix =
  `Q^-1 * S * Q`. hierarchy: FixtureLeaf (`scale = [-1,1,1]` in the script) stores `[-1, -1, -1]`; with that, the
  oracle's rotation rows (`[-0.866025, -0.5, 0]`, ..., `[0, 0, -1]`) come out exactly. controllers:
  FixtureScaleAxis (scale `[2, 0.5, 1]` along a turned axis) matches the oracle; the other order, `Q * S * Q^-1`,
  misses by 1.2.

Keyframe controllers (controllers fixture; every class read here is a 3ds Max 2020 class id it shows):

| Class | ClassId | Value chunk | Key chunk, bytes per key |
|---|---|---|---|
| Linear Float | `(0x2001, 0)` | `0x2501` f32 | `0x2511`, 12 |
| TCB Float | `(0x442311, 0)` | `0x2501` | `0x2520`, 40 |
| Bezier Float | `(0x2007, 0)` | `0x2501`, in `0x7127` | `0x2525`, 28 |
| Linear Position | `(0x2002, 0)` | `0x2503` 3 x f32 | `0x2513`, 20 |
| TCB Position | `(0x442312, 0)` | `0x2503` | `0x2521`, 64 |
| Bezier Position | `(0x2008, 0)` | `0x2503` | `0x2526`, 80 |
| Linear Rotation | `(0x2003, 0)` | `0x2504` quaternion | `0x2514`, 24 |
| TCB Rotation | `(0x442313, 0)` | `0x2504` | `0x2522`, 92 |
| Smooth Rotation (MAXScript `Bezier_Rotation`) | `(0x2009, 0)` | `0x2504` | `0x2527`, 88 |
| Linear Scale | `(0x2004, 0)` | `0x2505` | `0x2515`, 36 |
| TCB Scale | `(0x442315, 0)` | `0x2505` | `0x2523`, 112 |
| Bezier Scale | `(0x2010, 0)` | `0x2505` | `0x2528`, 148 |

- The value chunk is the value at the time slider when the file was saved, and `0x2500` (2 x `i32` ticks) the
  interval it holds for: `(-2^31, 2^31-1)` (forever) without keys, `(4800, 4800)` (frame 30) on every keyed
  controller of the controllers fixture, saved at frame 30. FixtureLinearKeyed's `0x2503` is `[-48, 64, 13]`, 60 %
  of the way between its keys at frames 0 and 50, while the oracle at frame 0 has the frame-0 key. So the value
  chunk is used when its interval holds time 0, the keys otherwise (FixtureBezierKeys: keys at frames 0, 20 and 50,
  `0x2501` = 36.6667, oracle -20, the frame-0 key).
- A key record: `i32` time (ticks, 160 per frame at 30 fps), `u32` flags, the value (1, 3, 4 or 7 floats as the
  value chunk), then the class's tangents or TCB parameters. TCB Rotation keeps the absolute quaternion there and
  an angle-axis relative to the previous key later in the record. `0x3003` = the range, the first and last key's
  time unless the range bar was moved (`(-2^31, -2^31)` without keys), `0x3002` 0 for Linear and 4 for TCB and
  Bezier when keyed.
- Out-of-range types (controllers_ranges; probes of every keyframe class, maxdrop-6n0.6.12): a container `0x8499`
  beside the keys (in `0x7127` for a Bezier Float) holds `0x3000` (before) and `0x3001` (after), `i32` 2 Cycle, 3
  Loop, 4 Ping Pong, 5 Linear, 7 Relative Repeat (MAXScript's #identity is 0, and the whole controller then reads
  zero, a scale too, inside the keys as well: not followed, an issue wherever frame 0 is), and `0x3003` = 1 when they are switched off (Enable ORTs; then
  Constant). Without `0x8499` both are Constant. Setting them on a Position XYZ writes them on its three floats too.
  They apply outside the range `[r0, r1]` (span `T`): Constant the value at the range end; Cycle and Loop the time
  `r1 - (r0 - t) mod T` before and `r0 + (t - r1) mod T` after (a time a whole range before the start lands on the
  end); Ping Pong mirrored; Relative Repeat that plus `k (v(r1) - v(r0))`, `k` the ranges crossed (a rotation:
  `v * (v0^-1 v1)^k`, a scale its components); Linear the slope of one tick at the range end, `v(r0 + 1) - v(r0)`
  per tick (a rotation turned by `(a^-1 b)` per tick). Inside the range the keys (the nearest key's value outside
  them): a range of frames 20 to 40 over keys at 10 to 50 gives frame 20's value at frame 0 with Constant
  (FixtureFloatRanges). Loop over a range wider than the keys repeats them every range and goes in a straight line
  from the last key's value to the first's across the gap, inside the range too (FixtureFloatRanges' X: 2.5 at
  frame 0, halfway from 5 at frame 50 to 0 at frame 70; a probe of a Bezier Float within 2.4e-7 at every frame of
  three gaps; other classes are not probed: the same line, an issue). 3ds Max takes the one-tick values of Linear in single
  precision through its own time curve: the reader is within 2e-4 ten frames out on probes of every class, more
  further out or past a curved end (8e-4 at one frame from a custom key), exact past a straight end
  (FixtureFloatAfter's Z).
- At time 0: a key at 0 gives its value (FixtureBezierKeys, the keyed nodes, the lists' animated entries); before
  the first key, the first key's value (FixtureTCBBefore, keys at frames 10 and 50); between two Linear keys, linear
  (FixtureLinearBetween, keys at -10 and 40: position `[-56, 93, 11]`, scale rows of length 1.1, 1.0, 1.4) and the
  rotation by slerp, the way the stored signs give (controllers_tangents' FixtureLinearRotationWide: 270 degrees about
  Z between keys at -10 and 40 is 54 degrees on at frame 0, not -18; the later key is stored as `[0, 0, -0.707107,
  -0.707107]`). Opposite quaternions (1 + their dot below 5e-7: a whole revolution) turn a whole turn about the
  earlier key's local Z, whatever axis the turn was made about: `q(f) = cos(pi f) q0 + sin(pi f) (-y0, x0, -w0,
  z0)` (FixtureLinearRotationTurn, 360 degrees about `[1, 1, 0]`; probes from the identity and from a turned key,
  turns of 359.9 to 360 degrees); from 1 + dot of 4e-7 to 4e-5 the probes switch between that and the slerp, so a
  pair with 1 + dot below 1e-3 (within about 5 degrees of a revolution) stays linear with an issue (359 degrees:
  the slerp is 1.4e-4 off). Between two Bezier, TCB or Smooth Rotation keys, the curve below.
- Between two Bezier, TCB or Smooth Rotation keys (controllers_tangents, every node within the oracle's 6 digits;
  three probes sampled every 2.5 frames, outside the repo), the record after time and flags (n = the value's
  floats; a step key's value saved at frame 30 holds for its whole segment, so its `0x2500` can hold time 0, a
  probe):

  | Class | Record after the flags |
  |---|---|
  | Bezier Float, Position, Scale | value, in tangent, out tangent, in length, out length, n floats each (Position: 3 more, zero) |
  | TCB Float, Position, Scale | value, tension, continuity, bias, ease to, ease from (the UI's (x - 25) / 25 and x / 50), in tangent, out tangent |
  | TCB Rotation | quaternion, the five TCB values, the axis and angle turned from the previous key, the in and the out control quaternion |
  | Smooth Rotation | quaternion, the in and the out control quaternion (equal), two identity quaternions |

  - Bezier: tangents in value per tick (MAXScript shows them times the frame rate, a scale's times 100 more), the in
    tangent pointing back; smooth, fast, slow and auto tangents store the tangent 3ds Max computed when it last
    evaluated the controller (a smooth key between keys `dt_in` and `dt_out` away: the chords' slopes weighted
    `(s_in dt_out + s_out dt_in) / (dt_in + dt_out)`; auto: `(v[k+1] - v[k-1]) / (t[k+1] - t[k-1])`, flat at an
    extreme). Flags: the in
    tangent's type in bits 7-9, the out tangent's in bits 10-12 (0 smooth, 1 linear, 2 step, 3 fast, 4 slow, 5 custom
    and auto), `0x8000` constant velocity, `0x100000` free handle. A length is a fraction of the segment, -1 a third.
    `0x2533` and `0x2534` beside the keys are bit arrays of the keys whose in and out tangent is auto (`0x2700`:
    `i32` count, then a bit per key, the first key's the lowest bit; `0x2532` their union). Only a custom tangent
    (type 5 without its auto bit) and a free handle are drawn with their stored length: every other type is a third
    long, though they store 0.3333 or 0.333 (up to 8.7e-3 off in the probes; controllers_ranges' FixtureSmoothAuto).
    A Linear tangent facing a custom or auto tangent across its segment is the chord's slope (it stores a stale one,
    1.5 off: FixtureLinearTangents, FixtureLinearPosition); facing a smooth, fast, slow or Linear one its stored
    tangent, `2 s - ` the neighbour's (the chord's slope `s` between two Linear keys), is right.
    The segment is the cubic through `(t0, v0)`, `(t0 + lo dt, v0 + out lo dt)`, `(t1 - li dt, v1 + in li dt)`,
    `(t1, v1)`, its time curve solved for the time (FixtureBezierFloats, FixtureBezierCustom with lengths 0.6 and
    0.15, FixtureBezierPosition and FixtureBezierScale with a length per axis); in the probes this curve and
    3ds Max's differ by up to 8.5e-4 next to a steep key and by ~1e-4 between auto keys, cause not known. A step
    out of the earlier key or into the later holds the earlier key's value
    (FixtureBezierFloats' Z). Constant velocity changes nothing on a Bezier Float (a probe).
  - A free handle (the flag on the key whose handle it is: a free middle key between custom keys fits only so)
    has its length in frames, measured along the handle in (ticks, stored value) space: its time extent is
    `L * ticks_per_frame / sqrt(1 + tangent^2)` (FixtureFreeHandles: steep, a free middle key, a handle of 60 frames
    on a 50-frame segment; FixtureFreePosition, a length per axis; probes on a Bezier Scale, an Euler X in radians,
    a ScaleXYZ factor, tangents up to 0.2 per tick, all within 5e-6, the handle longer than its segment 1.6e-5).
    Freeing a handle turns its length into frames (a third of 50 frames: 16.6675). `ticks_per_frame` is 4800 / the
    frames per second, an `i32` in Config `0x20B0/0x0010` (four saves of an empty scene at 24, 25, 30 and 60 fps
    differ only there); a probe at 25 fps fits 192 ticks per frame, and 160 misses by 0.95. Every fixture is at
    30 fps: the frame rate is shown by that probe, not by a fixture.
  - Constant velocity counts only on a Bezier Position and only on the earlier key of a segment (on the later key
    alone, on a Bezier Scale, on a Bezier Float: the plain curve): the cubic of values and tangents with handles of a
    third (the stored lengths and a free handle do not count), cut into 40 chords of equal parameter; at the
    fraction f of the segment's time the point f of the polyline's length along it, linearly between two chord ends
    (FixtureConstantVelocity, whose later key has lengths 0.6, 0.1 and 0.3; probes within 1e-5). The three floats
    after the lengths are 3ds Max's last length lookup (total, parameter, length there), not read.
  - Scale keys whose axes differ (Bezier, TCB and Linear Scale): the components by the class's curve, the axis by
    slerp at the plain fraction of the time, not the eased one (FixtureScaleAxesBezier, FixtureScaleAxesTCB with
    tension, continuity and ease, FixtureScaleAxesLinear; the eased fraction misses by 0.35). Every axis pair the
    probes stored has a positive dot.
  - TCB: the Hermite cubic of the stored tangents (value per segment; with two keys `(p1 - p0) (1 - tension)`) at
    the fraction of the segment eased by the earlier key's ease from and the later key's ease to (3D Studio's ease:
    both scaled to a sum of 1 when larger), per component (FixtureTCBFloats, FixtureTCBPosition, FixtureTCBScale).
    The stored tangents and control quaternions already allow for segments of unequal length (a probe with keys at
    frames -30, 10, 20 and 50, TCB and Smooth Rotation alike).
  - TCB Rotation: squad of the two quaternions with the earlier key's out control and the later key's in control,
    at the eased fraction (FixtureTCBRotation, a turn of 200 degrees); Smooth Rotation the same without ease
    (FixtureSmoothRotation). Their slerps keep the stored signs, unlike the shorter arc.
  - A TCB Rotation turn of A >= 2 pi (the record's angle; a whole turn is stored as the f32 6.2831855, above 2 pi):
    with `p(x) = q0 * AngAxis(axis, x)` (the quaternion product of the stored Max quaternions, axis in q0's frame),
    U the eased fraction and `h = pi / A`, `U < h` gives squad(q0, q0's out control, p(pi), p(pi), U / h), `U > 1 -
    h` squad(p(A - pi), p(A - pi), q1's in control, p(A), (U - 1 + h) / h) (the control on p(A)'s side), and the
    turn between p(A U) (FixtureTCBSpinStart, 450 degrees, frame 0 in the first half-turn; FixtureTCBSpinEnd, 400,
    the last; FixtureTCBSpinMiddle, 760 after 400, between; FixtureTCBTurn, exactly 360; probes of 360 to 800
    degrees over two to four keys within 2e-6). 3ds Max stores other controls for a key past a revolution than
    for one just short of it. Between 350 and 360 degrees neither squad nor this fits (359: squad 3.8e-4 off;
    359.9: both miss): a turn within 10 degrees of a revolution stays linear with an issue.
  - Smooth Rotation stores both keys of a revolution in one hemisphere and its controls carry the turn: squad as
    above (probes of 350 to 359.999 degrees within 3e-7).
- Linear and TCB Float hold `0x2501` directly in the object; Bezier Float in `0x7127` in every fixture.

List controllers: Float List `(0x4B4B1000, 0)`, Position List `(0x4B4B1002, 0)`, Rotation List `(0x4B4B1003, 0)`,
Scale List `(0x4B4B1004, 0)`. `0x1010` = entry count, `0x1020` = active entry, entries at reference slots 0..n-1,
a ParamBlock2 at a later slot (4) whose parameter 0 is the weights, a float table: stored values (0.5, 0.5 on
FixturePosList, FixtureRotList, FixtureScaleList; 0.5, 1.0 on FixtureFloats' Float List), a controller in the
block's reference slots where animated. Each entry weighs as the oracle shows:

- Position and Float List: the weighted sum (FixturePosList `0.5 * [40, 40, 0] + 0.5 * [10, 20, 30]` =
  `[25, 30, 15]`; FixtureFloats `0.5 * 30 + 1.0 * 7` = 22).
- Scale List: the product of `I + (S - I) * weight` per entry (FixtureScaleList `[1.5, 2, 0.75]` from `[2, 1, 1]`
  and `[1, 3, 0.5]` at 50 %), a later entry applied first (controllers_tangents' FixtureScaleListAxes: two scales
  along turned axes at 100 %; the other order misses by 1.28). One entry along a turned axis at any weight
  (controllers_ranges' FixtureScaleListTurned at 60 %; probes at 30, 150 and -50 %) and plain scales at any weights
  fit it; a weight other than 100 % on an entry applied after a turned one fits none of the rules tried (0.2 to
  0.5 off): an issue.
- Average (parameter 1 of the block, an `i32`, 1 when on; controllers_ranges' FixtureListAverages and
  FixtureFloatListAverage, probes of 3 to 11 lists of each class): a Float, Position and Scale List divide the
  weighted sum by the weights' sum (0, the origin or identity when they add up to 0; one entry at 40 %: its value),
  a Rotation List slerps from no rotation towards each entry in turn by its weight, `q = slerp(q, q_k, w_k)`
  (X 30 deg at 50 % and Z 80 deg at 100 %: Z 80 deg). A Scale List average of turned scales fits none of the rules
  tried (0.59 off): the weighted mean of the matrices, an issue.
- Rotation List: each entry's rotation turned by its weight along its own axis, a later entry applied first
  (FixtureRotList: 30 deg about X and 80 deg about Z at 50 % give Z 40 deg, then X 15 deg; controllers_tangents'
  FixtureRotListMulti: two turns about all three axes at 50 % and 30 %).
- Local = scale * rotation * position; world = local * parent world, up the whole chain. hierarchy: FixtureLeaf
  (position `[25, 5, 0]` under FixtureChild under the rotated FixtureRoot) lands on `[40.1314, 26.8301, 0]`.
- Object offset = scale (`0x096C`, along its axis) * rotation (`0x096B`) * position (`0x096A`); the object's world
  transform = offset * world. hierarchy: FixtureRoot and FixtureChild (offset `[5, 5, 0]`) match the oracle's
  `object_transform`. The stored rotation is the conjugate of the standard quaternion, as MAXScript prints it:
  modifier_pivot's FixtureBent (pivot alone turned +30° about Z) stores `[0, 0, 0.258819, 0.965926]`, a -30° turn
  read as row 1 = `[0.866025, -0.5, 0]` (`controllers.quat_matrix`), and offset * world is then the identity
  rotation of the oracle's `object_transform`.

## Look At

lookat (`tools/fixtures/lookat.ms`): target cameras (one rolled 30°, one straight above its target, one under a
Dummy turned 40° and scaled 1.5), a target spot, boxes with a Look At controller (X axis flipped with the target as
up node and a scale of its own; Y axis rolled 15°) and boxes with a LookAt Constraint (two weighted targets and the
Y axis flipped with a scale of its own; an up node looked at; an up node's X axis aligned with, under the Dummy;
Keep Initial Offset under the Dummy, Set Orientation, both, Set Orientation turned off after the box was turned;
an animated weight, the second of two and the one of a constraint with an up node).
Every node's world and object transform equals the oracle within 1e-4 (`test_controllers_fixtures.py`). The frames
were found on scratch files saved by 3ds Max 2020 (one setting changed per file, compared with `tools/maxdiff.py`,
and `node.transform` read in MAXScript); `look_frame` and `constraint_frame` are tested against those numbers
(`test_controllers_aim.py`).

**Look At controller** `(0x2006, 0)`, superclass `0x9008`, a target camera's or light's transform controller (and a
node's whose controller is set to `lookat()`):

| Reference slot | Content |
|---|---|
| 0 | the target node (empty: none) |
| 1 | the position controller (Position XYZ) |
| 2 | the roll: a Bezier Float, radians (FixtureCamRoll: `0.523599`) |
| 3 | the scale controller (Bezier Scale) |

| Chunk | Content |
|---|---|
| `0x0100` | `u32` axis: 0 X, 1 Y, 2 Z (2 on every camera and light) |
| `0x0110` | present: flip |
| `0x0201` | `u8` 1: the target's Z axis is the up direction (FixtureLooker) |

The world position `P` is the position controller's value times the parent's world matrix; the parent's rotation and
scale do not reach the frame (FixtureCamChild's rows have unit length under a Dummy scaled 1.5, its own scale
stored 1). With `n` the unit vector from `P` to the target's world position (the world origin without a target):
`z = -n`, `x = normalize(up x z)`, `y = z x x`, `up` = world Z or the target's world Z axis. Then flip turns the
frame half round `y` (`x, z -> -x, -z`), roll turns it about `z` (`x' = cos r x + sin r y`, `y' = -sin r x +
cos r y`), and the axis picks the rows: Z `(x, y, z)`, X `(z, y, -x)`, Y `(x, z, -y)`. So `-Z` (or `-X`, `-Y`)
looks at the target, `+` when flipped. Degenerate, as 3ds Max computes it: `z` along `up` gives `x = +X`
(FixtureCamDown, straight above its target, has the identity rotation); on the target `z = +X`. World matrix =
scale (along its axis) * frame * translation(`P`); the local matrix is that times the parent's inverse.

**LookAt Constraint** `(0x2021, 0)`, superclass `0x900C`, in a Position/Rotation/Scale's rotation slot. Its one
reference is a ParamBlock2:

| Id | Parameter (MAXScript) | Type |
|---|---|---|
| 0 | `weight` | float table, one per target; an animated element is a controller (tag `0x80`) in the block's next reference slot ([Parameter blocks](#parameter-blocks)), before the targets' (lookat: FixtureWeightAnimated's second weight, a Bezier Float, at slot 0, its targets at 1 and 2; FixtureWeightUp's one weight at 0, the up node at 2): its value at frame 0; 50 (`appendTarget`'s default) when the slot is empty, the controller gives none or is of an unknown class (a Float List none of whose entries gives a value too: under Position XYZ or ScaleXYZ such a list adds nothing), or a stored weight is not finite or missing, reported |
| 1 | targets (`appendTarget`) | node table, no value: the block's reference slots, after the weights' controllers |
| 2 | `relative` (Keep Initial Offset) | bool |
| 3 | `lookat_vector_length` | float (display) |
| 4 | `set_orientation` | bool |
| 5 | `target_axis` (0 X, 1 Y, 2 Z) | int |
| 6 | `target_axisFlip` | bool |
| 7 | `upnode_axis` | int |
| 8 | `upnode_world` | bool |
| 9 | `pickUpNode` | node, no value: the next reference slot |
| 10 | `StoUP_axis` (the source's up axis) | int |
| 11 | `StoUP_axisFlip` | bool |
| 12 | `viewline_length_abs` | bool (display) |
| 13 | `upnode_ctrl`: 0 look at, 1 axis alignment | int |

The ids were matched by the values of the three constraints and by saves that set `relative` or `set_orientation`
alone. The constraint's own chunks hold its offsets, each a quaternion (4 x `f32`, read as a keyframe rotation's):

| Chunk | Content |
|---|---|
| `0x1001` | the node's world rotation when the constraint was assigned (not read) |
| `0x1002` | the node's local rotation (relative to its parent) when the constraint was assigned |
| `0x1003` | the aimed frame when the constraint was first evaluated (a target moved before that is already in it) |
| `0x1004` | the Set Orientation rotation: identity until the node is turned with `set_orientation` on |
| `0x1005` | `u32`, the number of targets in every probe (not read) |

They are stored values: a save after the target moved or the parent turned writes the same ones. With `L` the aimed
frame (below) and `Qn` the matrix of chunk `0x100n`: `relative` on gives the frame `Q2 * Q3^-1 * L` (the Set
Orientation rotation is not applied, also when it is set and `set_orientation` on), `relative` off gives
`L * Q4`, whether `set_orientation` is on or not (a rotation set with it on stays after it is turned off). Found on
24 boxes of scratch files (turned before the constraint or after with Set Orientation, top level and under parents
turned and scaled, uniformly or not, the target moved and the parents turned after), each within `1e-5` of
`node.transform`; in lookat FixtureKeepOffset (under the Dummy), FixtureSetOrientation, FixtureBothOffsets and
FixtureOrientationOff, the target moved after all four were set. A chunk the offset needs that is missing or
shorter than 16 bytes: the plain frame and an issue. The target point is the weighted average
of the targets' world positions. Row `target_axis` = `n` (`-n` flipped). The up vector: axis alignment = row
`upnode_axis` of the up node's world matrix (the world's: that unit axis); look at = from `P` to the up node's world
position (the world's: the origin). Row `StoUP_axis` = the up vector without its part along `n`, normalized
(negated when flipped); the third row completes a right-handed frame (`row[t] = row[t+1] x row[t+2]`). Unlike the
controller's, the scale is relative: world = own scale * the lengths of the parent's rows (a probe: a Dummy scaled
`[1, 2, 3]` and turned gives rows of length 1, 2, 3) * frame * translation(`P`). FixtureConstrainedAxis (own scale
stored `0.6667` under the Dummy scaled 1.5) has unit rows.

Look-ats that depend on one another in a cycle (3ds Max refuses such a loop) are all damaged, whichever is asked
for first: each node of the cycle (one aimed at itself is a cycle of one) gets identity and an issue; a look-at
outside the cycle that aims at one of them aims at its identity. The node at which a chain waits on more than 64
others gets identity and an issue too. A constraint outside a Position/Rotation/Scale's rotation slot is an unknown
class; a damaged constraint block uses the defaults of what it cannot read (an issue).

## Geometry

`maxdrop/reader/geometry.py` reads an Editable Mesh or Editable Poly base object into arrays;
`tests/unit/test_geometry.py` checks every fixture's vertex and face counts against the oracle's `base_verts` and
`base_faces`, and the smoothing groups, material IDs and map channels against the fixture scripts. Both classes keep
their mesh in a `0x08FE` container; a ProBoolean's stored result has an Editable Mesh's chunks in another one
([ProBoolean](#proboolean)). Counts are `u32`, indices `u32`, coordinates `f32`; material IDs are stored
zero-based (3ds Max shows ID 1 for 0), smoothing groups as a bit set (bit 0 = group 1).

Editable Mesh `(0xE44F10B3, 0)` (editable_mesh: 8 vertices, 12 triangles):

| Chunk | Content |
|---|---|
| `0x0914` | count, then 3 x `f32` per vertex |
| `0x0912` | count, then 20 bytes per triangle: 3 vertex indices, smoothing groups, flags. The flags' high 16 bits are the material ID: editable_mesh has 0, 0, 0, 0, 1, 1, 2, 2, 1, 1, 2, 2 (Max IDs 1-3 as the script sets them); its low bits are `0x3` there |
| `0x0959` | `i32` map channel; its `0x2394` and `0x2396` follow (editable_mesh: channel 1, after `0x2398` = 1) |
| `0x2394` | map vertices: count, then 3 x `f32` (editable_mesh: 12) |
| `0x2396` | map faces: count (= the face count), then 3 map vertex indices per face |

editable_mesh: smoothing groups `1` on faces 1-4 (bottom and top) and `2` on the sides, as the script sets them.

Editable Poly `(0x1BF8338D, 0x192F6098)` (box_poly_standard, multi_uv and the boxes of every other fixture: 8
vertices, 6 quads):

| Chunk | Content |
|---|---|
| `0x0100` | count, then per vertex `u32` flags + 3 x `f32` (16 bytes; flags `0` in every fixture) |
| `0x010A` | edges: count, then `u32` flags + 2 vertex indices (12 bytes); not needed for the mesh, not read |
| `0x011A` | faces: count, then per face a variable record, below |
| `0x0120` | number of map channels, unused ones included: box_poly_standard `2` (channel 1 only), multi_uv `4` (channels 1, 2, 3), `0` in hierarchy and layers_flags (no channel) |
| `0x0124` | `i32` map channel; its `0x0128` and `0x012B` follow |
| `0x0128` | map vertices: count, then 3 x `f32` (box_poly_standard: 24 in channel 1; multi_uv: 12, 8, 13 in channels 1, 2, 3) |
| `0x012B` | map faces, no count: per face of `0x011A` a `u32` degree and that many map vertex indices |

A face record of `0x011A`: `u32` degree, the vertex indices, a `u16` field mask, then each field the mask names, in
this order:

| Mask bit | Field | Shown by |
|---|---|---|
| `0x08` | `u16` material ID | every box: `1, -, 4, 3, 5, 2` = Max IDs 2, 1, 5, 4, 6, 3 (bottom, top, front, right, back, left: a Box's own IDs); absent on the top, whose ID is 1 |
| `0x10` | `u32` smoothing groups | every box: `2, 4, 8, 16, 32, 64`, one group per side |
| `0x20` | `2 * (degree - 3)` x `u32`: the triangulation diagonals, as vertex positions within the face | every quad: `[0, 2]`, in multi_uv `[2, 0]` |

A field whose value is zero is left out: the top of every box has mask `0x30`, the other faces `0x38`.

Dead records (stack_bases' FixtureBaseEPolyDead, a box whose vertex 19 was killed with its four faces, nothing
collapsed), the records the corpus has (below, Open): the dead vertex and its four dead edges are stored as their
flags alone, `0x2`, 4 bytes each; each dead face has degree 0 and the face-flags field (mask `0x01`) holding `0x2`.
The live faces keep the stored vertex indices, the dead vertex counted.

Both classes also keep a sub-object level and a selection: [A sub-object selection below](#a-sub-object-selection-below).

### Flat shading of hard-edged meshes

A Box with one smoothing group per side (`0x10` above: `2, 4, 8, 16, 32, 64`) has every face in a group of its own, so
MaxDrop marks every edge between two sides sharp and leaves every face smooth: no smoothing crosses an edge, and EEVEE
draws the box flat. Cycles, handed a smooth face whose edges are all sharp, still averages the corner normals and rounds
the box; a plain Blender cube set up the same way rounds too (`Mesh.normals_domain` is FACE in both, so it is how Blender
hands the mesh to Cycles, not a MaxDrop fault). So `build/objects.py` shades every face flat when every edge of the built
mesh is sharp (maxdrop-0nh.43). Measured on `box_poly_standard.max`'s `FixtureBox` (white diffuse, a sun straight above,
an orthographic view of the top, Cycles, Standard view, 0 bounces): left smooth the top ran from 0.2178 at the corners to
0.3182 in the middle, a 31.6 % spread, on 4.2.23, 4.5.16 and 5.2 alike; shaded flat it is 0.3183 all over (0 %).

A mesh a converted modifier (TurboSmooth, MeshSmooth, Shell, Symmetry) or a Boolean reshapes keeps its shading
(`md.flatten_hard` False), so the modifier's result is unchanged. For these the census confirms the picture is right
without flattening too: the evaluated mesh is no longer all-sharp (domain CORNER) and Cycles draws it right as it stands,
and a Boolean operand's own mesh (a hidden helper object, not rendered) is left as is. A converted displacement
(VRayDisplacementMod or CoronaDisplacementMod, Blender's Displace) is wired after the scene walk, so `displace.wire`
clears the flag for the meshes it reads: MaxDrop does not flatten a mesh a displacement reshapes, leaving the modifier's
input as Blender would otherwise build it — a rule to keep the result unchanged, not a measured difference. A census of
the fixtures on 5.2 found the all-edges-sharp rule flattens exactly the meshes
Cycles rounds, and only those. Two visible meshes stay all-sharp under such a modifier (stack_convert's FixtureShell and
FixtureSymmetryNoSlice): they keep 3ds Max's shading and Cycles still rounds them, which maxdrop-0nh.43 accepts to protect
the modifier's output.

## Shapes

`maxdrop/reader/shapes.py` reads them; `tests/unit/test_shapes.py` checks every shape node of every fixture against
the oracle's `shape`: what 3ds Max's own conversion to an Editable Spline gives (knot types, segment types,
positions and vectors within 1e-4, closed flags, interpolation and rendering settings). shapes has one node per
case below; shapes_more the settings shapes leaves out (NGon corner radius, Ellipse outline, Arc angles out of
range, a Rectangle's corner radius past half a side, rectangular sections); arc_pie_reverse reversed pie Arcs, plain
and extruded, beside an extruded pie, reversed arc, clockwise Line and holed Rectangle. The classes, superclass `0x40` (shape):

| Class (ClassID) | Kept as |
|---|---|
| SplineShape `(0xA, 0)` (Editable Spline) | its knots: FixtureEditable (a Circle collapsed, a knot moved), FixtureOpen |
| Line `(0x1040, 0)` | its knots, the same chunks inside a `0x2000` container: FixtureLine |
| Rectangle `(0x1065, 0)` | old ParamBlock at slot 1: 0 length, 1 width, 2 corner radius |
| Circle `(0x1999, 0)` | old ParamBlock at slot 1: 0 radius |
| Ellipse `(0x1097, 0)` | ParamBlock2 at slot 1: 0 length, 1 width, 2 outline thickness, 3 outline (on / off) |
| Arc `(0x1996, 0)` | old ParamBlock at slot 1: 0 radius, 1 from, 2 to (degrees), 3 pie, 4 reverse |
| NGon `(0x1050, 0)` | old ParamBlock at slot 1: 0 radius, 1 sides, 2 circular, 3 corner radius, 4 scribe |

Every shape has the rendering block at reference slot 0, an old ParamBlock of 28 entries; the parametric ones keep
their interpolation in another at slot 2 (0 steps, 1 optimize, 2 adaptive). Of the rendering block, set to distinct
values in a scratch file of 3ds Max 2020 and in FixtureLine: 0 thickness (the diameter), 1 sides, 2 angle (degrees),
3 to 5 the same for the viewport, 6 Enable In Renderer, 7 generate mapping coordinates, 8 Enable In Viewport, 9 use
viewport settings, 11 rectangular, 12 width, 13 length, 14 the rectangular angle (degrees; shapes_more's
FixtureSection: 30 beside a round angle of 15), 21 the auto-smooth threshold (radians).

A length, width or radius below 0, which only a script can set, is drawn as 0 (Circle, Arc, NGon, Rectangle and Ellipse
at -10 on scratch; Helix, Star and Donut too). An animated parameter has no value in the old ParamBlock: the shape is a
placeholder, "parameter 1 is animated (a controller)". An entry of the rendering or the interpolation block a controller
holds only shapes the bevel or the resolution: 3ds Max's default is drawn, with a line. The shapes drawn from a few
values, a Text's letters too, may have 2^20 knots in one scene: the next one is a placeholder with a line.

A rectangular section, as 3ds Max renders it (`snapshotAsMesh renderMesh:true`, shapes_more and probes): the width
lies across the curve in its plane, the length along the plane's normal (a line along X: Y +-width / 2, Z +-length /
2; along Z: X and Y; a Circle: radial and Z), turned by the angle (FixtureSection, at its first point: (Y, Z) =
(-1.48205, 1.43301), (1.98205, -0.566987) and their opposites), capped at the ends of an open spline. Blender's bevel
object maps profile x to the line's -Y and y to Z: the rectangle turned by +angle in the profile gives the same
corners on FixtureSection, and FixtureSectionLoop spans what 3ds Max's does (convert.scene `rectangular_section`;
the angle's sign is checked on that line along +X only), with the caps filled.
A round section is capped too at the ends of an open spline (a Line, round, 4 sides: 8 vertices, 12 triangles);
Blender's filled caps are the polygon of its sides at each end (shapes: FixtureLine's open spline).

An Editable Spline keeps a BezierShape `0x1010`:

| Chunk | Content |
|---|---|
| `0x1010` | one container per spline, below |
| `0x1050` | `i32` steps; `-1` when adaptive (the probe: steps 7 and adaptive gave `-1` here and 7 below) |
| `0x1060` | `u32` optimize (`0` off) |
| `0x1020`, `0x1030`, `0x1040` | selections; not read |

and beside it `0x1060`, an `i32`: the steps. A spline:

| Chunk | Content |
|---|---|
| `0x2900` | `u32` knot count |
| `0x2904` | `u32`, `0` in every file; not decoded |
| `0x290A` | the knots, 52 bytes each: `i32` knot type (0 smooth, 1 corner, 2 Bezier, 3 Bezier corner), `i32` type of the segment that starts at the knot (0 curve, 1 line), an `f32` (not decoded), then the point, the in vector and the out vector as 3 x `f32` each, in object space, and a `u32` whose high 16 bits are the zero-based material ID of the segment that starts at the knot (a Line probed with IDs 1, 4, 7, 2: `0x0`, `0x30000`, `0x60000`, `0x10000`; the low 16 bits `0`, the last knot of an open spline `0`; the extrude fixture's FixtureExtShapeIDs) |
| `0x290D` | `u32` closed |

The vectors are positions, not offsets, and the file holds them for every knot type: what 3ds Max computed for a
corner or smooth knot is what it shows. A segment of type line is straight whatever the vectors (FixtureLine's
open spline: the oracle's segment middle is the middle of the chord, the Bezier through the vectors is not).
Corpus scene A (format 14000): the same layout on all 255 splines of its 18 Editable Splines and 4 Lines, 434
segments of type line; every shape node of the scene (29, with Rectangles) equals its oracle within 1e-5 of the
knot's magnitude.

The segments' material IDs equal the oracle's (`getMaterialID`, oracle layout 12) on every shape node of the
fixtures: the parametric shapes give every segment ID 1 (zero-based 0, as the reader makes them), the extrude
fixture's FixtureExtShapeIDs and shapes_more's FixtureCurveIds and FixtureCurveMixed the IDs their scripts set. A
Blender curve has one material per spline: the importer draws a spline with its first segment's ID.

The parametric shapes are made by the reader the way 3ds Max makes them, fitted to the oracle:

- a circular arc of angle *a* gets vectors of radius times `veccalc(a)` along its tangents, where `veccalc` is the
  3ds Max SDK's float32 bisection that makes the mean distance of 10 points of the segment from the center equal
  the radius: 0.5517862 for 90 degrees (the SDK's CIRCLE_VECTOR_LENGTH; the textbook 4/3 tan(a/4) is 0.552285). In
  float32 the loop stops early on small angles: 1.5 / 1024 for 0 (a zero-length Arc, radius 10 and 1000), 0.0010986
  for a sixth of a degree (a double bisection gives about 0 and 0.00097);
- Circle: 4 Bezier knots from angle 0, counter-clockwise; Ellipse: the same scaled to width / 2 and length / 2;
  with its outline on (ParamBlock2 id 3, the flag alone: thickness 0 gives two coincident splines) a second spline,
  the same with both semi-axes plus the thickness (id 2), each clamped at 0 (FixtureEllOutline 3, FixtureEllInset
  -15: semi-axes 5 and 0), same start and direction;
- Rectangle: without a corner radius 4 Bezier-corner knots from (width / 2, length / 2), counter-clockwise, each
  vector a third of the way to its neighbour; with one 8, each pair at the ends of a side, both vectors along that
  side, radius x `veccalc(90 degrees)` long; a radius past half a side is not clamped (the knots cross:
  FixtureRectOver, 10 x 30 with 8; a probe with 10 x 12 and 20);
- Arc: always 4 Bezier knots, 3 equal segments (FixtureArc 170 degrees, FixturePie 90, FixtureArcWide 350), the
  first in vector and the last out vector at their knot; pie adds the center and closes the spline; reverse runs
  from `to` back to `from`, every knot's vectors swapped; pie and reverse together reverse the closed pie but keep
  its first knot first: `from` (its out vector now at the knot), the center, `to`, then back along the arc
  (arc_pie_reverse's FixturePieRev 20 -> 130 and FixturePieRevWrap 300 -> 60; probes 30 -> 150, from = to, 0 -> 360
  and 10 -> 350 alike). `from` and `to` are clamped to [0, 360] first, then a `to` below `from` adds 360:
  from = to is a zero-length arc, its knots at `from` (FixtureArcSame; also 400 -> 500 at 360, 0 -> -90 at 0),
  10 -> 370 ends at 360 (FixtureArcOver), -30 -> 60 starts at 0 (FixtureArcUnder), 100 -> 50 runs 310 degrees
  (FixtureArcWrap), 0 -> 360 and 0 -> 720 are a full turn;
- NGon: scribe 0 puts the corners at radius / cos(180 degrees / sides) (the radius is the apothem), scribe 1 at the
  radius, the first at angle 0; Bezier-corner knots with vectors a third of the way to the neighbours, or with
  circular a Bezier knot per corner with vectors of the arc between them. A corner radius *c* (not circular, which
  ignores it) makes two Bezier knots per corner, at *c* x tan(180 degrees / sides) from it along the sides to the
  previous and the next corner (the one before corner 0 first), both vectors along their side, that distance x
  `veccalc(90 degrees)` long, whatever the corner's angle; not clamped (FixtureNGonCorner, FixtureNGonCornerIn,
  FixtureNGonCornerRound, FixtureNGonCornerBig: 4 sides with 30, the knots cross).

### Text, Helix, Star and Donut

Read by `maxdrop/reader/shapes.py` (maxdrop-0nh.27), a Text's own chunk and its lines by `maxdrop/reader/shapes_text.py`
(maxdrop-0nh.18). The fixture parametric_objects (maxdrop-0nh.1) holds 2 to 4 of each, its
`parametric_objects.params.jsonl` every parameter by index, its oracle 3ds Max's own knots; `tests/unit/test_shapes.py`
compares the reader with both, `tests/unit/test_shapes_text.py` holds the rules only scratch files show. The table gives
the largest distance from the oracle's knots and vectors (file units, float32 text of the oracle: 5e-5 is its last
digit). "Scratch" is a file of 3ds Max 2020 that is not committed, "local" one of the downloaded scenes (66 of the 67
that hold one of the six classes of the fixture read; seen only in files not committed). Superclass `0x40`, the
rendering block at slot 0:

| Class (ClassID) | Slot 1, old ParamBlock | Slot 2 | Knots stored | Largest distance |
|---|---|---|---|---|
| Text `(0x1993, 0)` | 0 size, 1 kerning, 2 leading (float) | interpolation | one outline per distinct glyph | 6e-5 |
| Helix `(0x1994, 0)` | 0 radius 1, 1 radius 2, 2 height, 3 turns, 4 bias (float), 5 direction (int: 1 counterclockwise) | none: no steps, optimize, adaptive | no | 6e-5 |
| Star `(0x1995, 0)` | 0 radius 1, 1 radius 2, 2 points (int), 3 distort (degrees), 4 fillet 1, 5 fillet 2 | interpolation | no | 7e-5 |
| Donut `(0x1060, 0)` | 0 radius 1, 1 radius 2 | interpolation | no | 3e-5 |

The rendering block has 28 entries in the fixture, 23 in the 3ds Max 2017 format (FixtureText17 of the fixture
primitives_2017), in every local file and in a scratch save as 2018.

- **Donut**: the Circle's knots with radius 1, then with radius 2, both counterclockwise and closed, also when
  radius 2 is the larger one (FixtureDonutSwap).
- **Helix**: one open spline of straight segments, n = the whole part of 40 x turns, at least 1, the product in
  float32: 1.15 turns are 46 segments (every fortieth of a turn up to 3 turns and 16 other counts from 0 to 1000 on
  scratch); knot i at f = i / n: angle 360 degrees x turns x f (backwards with direction 0), radius
  linear from radius 1 to radius 2, z = height x f^e for a bias below 0 and height x (1 - (1 - f)^e) above, e = 1 + 9
  x |bias|. The vectors lie at a third of the way to the neighbour.
  Turns below 0 are drawn as 0, a bias past -1 or 1 as that, a direction other than 1 clockwise (scratch).
- **Star**: a closed spline of 2 x points corners, corner i at i x 180 / points degrees: the even ones at radius 2,
  turned by distort, the odd ones at radius 1. Without fillets one knot per corner, its vectors at the knot. A corner
  with a fillet (fillet 1 at radius 1, fillet 2 at radius 2) is two Bezier knots at the fillet's length from it, the
  vectors along the same lines, 0.5517862 x the fillet long, not clamped. The first knot's line: at a radius 1
  corner towards the radius 2 corner before it as it lies without distort, at a radius 2 corner towards the radius 1
  corner before it with distort counted; the second knot is the first one's mirror image in the corner's own radius,
  so with distort it is off the edge. With distort and tight fillets (170 degrees, scratch) the distance is 2e-4.
  When only one fillet is 0, or below it, its corners stay one knot (scratch). Points below 3 are drawn as 3, above 100
  as 100, whatever is stored, a distort of 400 as 180 (scratch).

**Text** keeps, in its own chunk:

| Chunk | Content |
|---|---|
| `0x1005` | font name: `u32` byte count, UTF-16 with its NUL. Setting a font 3ds Max does not have left the default, Arial (scratch) |
| `0x1015` | the string, the same way; an escape `\U+XXXX` stays as typed (FixtureTextLine) |
| `0x1030` | one per distinct glyph, in the order of first use: `0x1000` `u32` glyph index of the font, `0x1010` `f32` advance width, `0x1020` a BezierShape (one `0x1010` per spline, as an Editable Spline's). Units: 1000 to the size. A blank has no spline |
| `0x1035` | `u32` count, then 5 bytes per character: `u32` glyph index, `u8` whose low three bits are 3 at a CR, 5 at an LF, 0 elsewhere. An escape is one character (FixtureTextLine). So on all 852 newer Texts at hand (486 local, 366 of scratch and the fixture): another count or mark is drawn as it is listed, a line in the report |
| `0x1050`, `0x1060` | empty: italic (alone on FixtureTextExtrude), underline on (both on FixtureTextLines) |
| `0x1080` | `u32` alignment: 0 left, 1 center, 2 right, 3 justify (MAXScript's value less 1) |
| `0x2150` | Real-World Map Size, [as Extrude's](#extrude): 1 on FixtureTextLine, 0 on FixtureTextExtrude, absent on the other two |

An empty string has no `0x1030` and no `0x1035` (scratch). The outlines need no font installed. With s = size / 1000
the splines are, per line and character in order:

- a CR ends a line, an LF does not and draws nothing: LF alone keeps the line going, CR LF starts a new one
  (FixtureTextJustify). Neither moves the pen, and an LF is no gap of a justified line. Line k's baseline is at y =
  -k x (size + leading); the first is at 0;
- the glyph's knots and vectors times s; italic adds 0.3 x y to x (the stored outline is upright);
- the pen moves by advance x s + kerning after each character, the last of a line too; the sum is the line's width.
  Lines start at 0 (left), half (center) or all (right) of what they lack to the widest line; justify starts at 0 and
  spreads what is lacking over the gaps between the line's characters, blanks and letters alike, the last line too
  (FixtureTextJustify; center: FixtureTextExtrude, right: FixtureTextLines);
- with underline a closed rectangle follows each line's glyphs, an empty line's too (FixtureTextLines): x over the
  line's width, y from 0.05 to 0.1 x size below its baseline. On a justified Text it is as wide as the widest line, also
  under a line of one character or none; under a last line without a character (the string ends with a line end) it lies
  below the first line's baseline, however many lines there are (both scratch);
- at last everything moves along X so that the middle of the extent of all knots and vectors, underlines included, is
  at 0, whatever the alignment. The vectors count where they reach past the knots: a slanted O (FixtureTextExtrude,
  0.06 off by its knots alone).

A size below 0 gives what 0 gives: every glyph a point, kerning and leading still counted (scratch). A Text with an
empty string and underline is one rectangle without a width (100 wide when justified, and so is a justified string of
one LF: scratch); MaxDrop draws nothing for an empty string, and the rectangle of the LF without a width. A font whose
name begins with @ (vertical, East Asian) follows the same rule: 32 Texts in four such fonts, with Chinese, Japanese
and Korean characters, over the four alignments, plain and italic with underline, at most 7e-5 (scratch).

No pair kerning of the font is applied ("AVAToWA", scratch). Checked on the fixture's 4 Texts and 162 of scratch (12
strings over the four alignments, each plain, underlined, with kerning and leading, both; the same italic in three
fonts; an italic one under every interpolation setting; other sizes and fonts): 6e-5 at most, but for a size of -20 set
by script, which 3ds Max collapses to a point.

Local files hold 806 Texts in 39 scenes: 421 left, 384 centered, 1 justified, 2 italic, 4 underlined. Three
layouts:

| Texts (scenes) | Layout |
|---|---|
| 486 (12) | the one above |
| 255 (23) | older: `0x1000` font name and `0x1010` string, 8-bit text after its `u32` count, other characters as `\U+XXXX`; a glyph's `0x1000` is the character code, `0x10000000` + the code for an escape; CR and LF have a glyph too; no `0x1035`. Every character of every string has its glyph |
| 65 (8) | the older one without any `0x1030`, on strings that are not empty: the outlines are not in the file, only a font could give them |

The older layout occurs in files last saved by 3ds Max 2013 to 2015, this one from 2014 on. 3ds Max 2020 keeps this one
when it saves as 2017 (FixtureText17), 2018 or 2019 (scratch), so no file made here shows the older one.
MaxDrop places it by the rule above, a line in the report: its units are 1000 to the size too (23 characters that
local files hold in one font in both layouts have the same advance and the same outline), CR and LF are taken as the
newer layout marks them. That branch is checked on bytes built in a test alone: the fixture's glyphs rewritten into
the older layout give the same knots (`tests/unit/test_shapes_text.py`). A Text without any `0x1030` whose string is
not empty is a placeholder, "no outlines stored: only its font could draw them"; no font is looked up. Of 856 local
Texts (41 scenes, two more than above read) the reader builds 790, 304 of them of the older layout, and refuses the 66
without outlines.

## Extrude

The Extrude modifier (ClassID `(0xA0, 0)`, superclass `0x810`; `convert/extrude/`, `tests/unit/test_extrude.py`
against the extrude fixture's oracle) keeps its parameters in an old ParamBlock at reference slot 0:

| Index | Parameter | extrude fixture |
|---|---|---|
| 0 | amount (`f32`) | FixtureExtRect 10, FixtureExtL -15, FixtureExtDownStart and FixtureExtDownEndReal -6 |
| 1 | segments | FixtureExtRect 2, FixtureExtDownStart 3, FixtureExtDownEndReal 2, the others 1 |
| 2, 3 | cap start, cap end | 1 everywhere but FixtureExtGridCircle's and FixtureExtDownStart's cap end 0 and FixtureExtDownEndReal's cap start 0 |
| 4 | cap type: 0 morph, 1 grid | FixtureExtGrid and FixtureExtGridCircle 1, the others 0 |
| 5 | output: 0 patch, 1 mesh, 2 NURBS | 1 |
| 6 | generate mapping coordinates | FixtureExtRect, FixtureExtAdaptive, FixtureExtDownStart and FixtureExtDownEndReal 1 |
| 7 | generate material IDs | FixtureExtAdaptive 0, the others 1 |
| 8 | use shape IDs | FixtureExtShapeIDs and FixtureExtShapeIDsRect 1, the others 0 |
| 9 | smooth | 1 |

Real-World Map Size is not in the block: the modifier's own chunk holds `0x2150 {0x0100 u32 1, 0x0110 {0x0120: 20
bytes naming the class, 0x0130 u32}}`, and that `u32` is 1 on FixtureExtAdaptive and FixtureExtDownEndReal, 0 on
the others. `0x2150` can hold
several `0x0110` entries: the flag is the one whose `0x0120` names Extrude's ClassID (another class's entry is not it).
`maxdrop/reader/realworld.py` reads it for Extrude, UVW Map and the primitives alike. A damaged one is off, never an
error (the flag only changes UVs): a chunk or a `0x2150` whose children do not parse, or a `0x0130` shorter
than a `u32`; an entry that does not parse or whose `0x0120` is shorter than a ClassID is skipped.

What 3ds Max 2020 makes of it (`snapshotAsMesh`, probed on scratch scenes and checked on the fixture: the oracle's
`eval_verts`, `eval_faces` and `bbox_*`; `tests/unit/test_extrude.py` holds the counts):

- **Interpolation**: each segment gets `steps` points between its knots; with optimize, a straight segment (type
  line, or a curve whose points at t 0.4 and 0.6 each turn the path from knot to knot by at most 2 degrees) gets
  none; without optimize even a line segment gets its steps (a sharp Rectangle, steps 2: 12 points). The straight
  test (maxdrop-em3.142; 3,359 two-knot segments under 3dsmaxbatch, steps 1 to 12, chords 0.1 to 1000, no
  mismatch): a vector off the chord by up to about 2 % of it at a third is straight (10^-1.72 chords straight,
  10^-1.70 curved; 10^-1.82 with the vector's end next to its knot), an S with both vectors off on opposite sides
  up to 10^-1.24, vectors on the chord's line until the curve at t 0.4 or 0.6 lies past an end (out vector 1.72
  chords along with the in vector at two thirds; both vectors 4.49 chords long, 3.49 past the far ends). Adaptive:
  a straight segment (the same test) gets none; a curved one is split at its middle, and each piece again while
  its own points at 0.4 and 0.6 of it turn the path from its start to its end by more than 2 degrees and it is wider
  than 1/2048 of the segment, a point at every split (a Circle: 31 per quarter, 128 points; Arcs of 30, 90, 180, 300
  degrees: 13, 25, 49, 97 points). The probe (maxdrop-6n0.6.11; two-knot segments under 3dsmaxbatch, every point
  read back to its parameter): each point sits at a dyadic t, the split tree of 14 of 16 curves (an S, a hook, loops,
  collinear vectors past the ends) is exactly this rule, and a cusp at t 1/3 is kept in a piece of 1/2048 (49 steps;
  50 at 1000 and 0.01 times the size, float32), so 2047 steps a segment at most. 3ds Max computes in float32: next to a cusp, or far from the
  object's origin, its rounding splits pieces the test keeps (a cusp at t 0.5, chord 10: 73 steps, the rule 63; a
  zigzag 129, the rule 131; an S: 19 steps at the origin and 1000 units off, 81 at 10000). MaxDrop
  computes in double. Adaptive's points are counted as they are made against the mesh's MAX_VERTICES.
- **Vertices**: per spline, one copy of its points per level (segments + 1), nothing more: the caps reuse them.
- **Faces**: the sides two triangles per segment and level; a cap of n points with h holes n + 2h - 2 triangles,
  without extra vertices (FixtureExtHole: 32 + 2 - 2 = 32 per cap). Nested closed splines alternate solid / hole
  (FixtureExtIsland: a square, a hole, an island in it). An open spline gets no cap (FixtureExtOpen).
- **Normals**: outward whatever the splines' direction and the sign of the amount, a lone cap too; the side faces
  of an open spline look to the right of it.
- **Material IDs**: the cap facing +Z gets ID 1, the one facing -Z ID 2, the sides ID 3 (FixtureExtRect: the cap at
  the shape faces down and is ID 2; FixtureExtL, amount -15: the cap at the shape faces up and is ID 1); without
  Generate Material IDs every face is ID 1. Use Shape IDs (with Generate Material IDs; without it every face is still
  ID 1): each side face takes the material ID of the spline segment it comes from, its interpolated steps too, on a
  clockwise outline and a hole alike; the caps keep 1 and 2 (FixtureExtShapeIDs: side triangles 2, 6, 10, 4, 8 on IDs
  4, 5, 7, 11, 12). A parametric shape's segments are ID 1 (FixtureExtShapeIDsRect). Cap Start is the bottom cap
  and Cap End the top one: downwards (a negative amount) Cap Start lies at the far level (z = amount), faces -Z and
  is ID 2, Cap End lies at the shape, faces +Z and is ID 1, alone or together (FixtureExtGridCircle, amount -4, Cap
  End off: its grid cap at z -4, facing -Z, ID 2; FixtureExtDownStart, amount -6, Cap End off: at z -6;
  FixtureExtDownEndReal, Cap Start off: at z 0). The maxdrop-6n0.6.10 probe (3ds Max 2020, a 20 x 10 rectangle at
  -5, its hole, clockwise and at z 3, morph and grid caps; the grid points at the cap's level too).
- **Grid caps** (cap type 1; probed on about 60 shapes, `test_extrude_caps.py` GRID_PROBES holds their counts;
  FixtureExtGrid, FixtureExtGridCircle): each solid (an outline with its holes; an island and an overlapping outline
  are solids of their own) gets a grid over the box of its outline's interpolated points, W x H. Divisions per axis:
  20, raised by each hole of the solid to floor(0.95 x W / (s / 2)), s the hole's extent on that axis, at most 50 (a
  3-wide hole in a 40-wide square: 25; a hole 10 x 0.7: 20 across, 50 up; 60 x 20 with a 3 x 3 hole: 38 x 20); on
  the points' float32 values, so an exact ratio falls by its float noise (2.3f .. 4.3f in 40: 37; 18.8f .. 21.8f in
  60: 38). The grid points: x0 + 0.025 W + (0.95 W / N)(i + 0.001), i = 0 .. N, the same for y, whatever the size. A
  cell is filled when it lies wholly inside the solid (its corners inside, no outline or hole edge across it, no
  hole within it); the cap's interior vertices are exactly the corners of the filled cells (a grid point in no
  filled cell is dropped), each filled cell two triangles (top-left to bottom-right; MaxDrop: a quad), and the band
  to the outline is triangulated without more points: n + 2k + 2h - 2 triangles per cap of n outline and hole
  points, k grid points and h holes (Rect 30 x 20: 890 vertices, 1776 faces). A solid without a filled cell gets the
  morph cap. MaxDrop joins band holes whose cells touch only at a corner into one at that point (a four-point Line
  whose cells touch so: 254 vertices, 504 faces, as 3ds Max) and makes a band whose triangles do not tile its area,
  or a grid past a guard, a morph cap with a line in the report. Only the caps that are on get grid points. The grid
  points lie at z 0 and the levels' heights whatever the shape's z (a rectangle at z 3: its outline at 3 and 5, its
  grid at 0 and 2); their map is the cap's box mapping. Every interior edge is hidden: 3ds Max shows the cap as one
  polygon, and so a smoother sees it ([On a primitive or an extrusion](#on-a-primitive-or-an-extrusion)). No local
  scene has grid caps (443 scenes, 95 Extrudes, the corpus included, 2026-11-21).
- **Self-crossing outlines** (maxdrop-em3.140; 3ds Max 2020 probes, `test_extrude_caps.py` CROSS_PROBES holds
  their counts): a closed spline with two edges that do not follow each other and meet (cross, touch at a knot or
  on an edge, or run over each other: a bowtie, a pentagram, a slit whose edges overlap along the top, an edge back
  over the one before, a Bezier rectangle whose knot moved without its vectors) gets no cap, morph or grid: the
  sides alone (Bowtie 8 vertices, 8 faces). Adjacent edges never count (a closed outline of three points on one
  line is capped). The test is on the interpolated points in XY (edges crossing at other heights count), exact: a
  knot 1e-6 off an edge at x 10 is capped, 1e-6 across it is not. The other splines keep their caps; the crossing
  one is neither a hole nor a container (a bowtie inside a square: the square capped whole, its grid as without a
  hole; a square in a bowtie's lobe: a solid) and is not turned: its sides run from its first knot its own way, as
  an open spline's. Crossings between two splines change nothing. Two knots on one spot one after the other (a
  zero-length segment): 3ds Max keeps both points (a rectangle with a doubled corner: 10 vertices, MaxDrop merges
  them: 8) and between straight edges gives no cap at any coordinates (also the last knot on the first, and a
  rounded Rectangle whose corner radius is half a side, at steps 0); between interpolated curves its rounding
  decides (radius half the short side, steps 6: 10 x 20 capped, 7.3 x 19.1, 3 x 4 and 100 x 250 not; the 10 x 20
  one at steps 1 to 7 and 12 capped, 10 not), and MaxDrop caps it. Under Optimize a curve segment from a knot to
  another on the same spot gets no steps (that pill: 32 points), without it its steps (56). The edge pairs tested
  are bounded (`MAX_CROSS_TESTS`): past them a spline is capped unchecked, a line in the report.
  Wherever the spline starts: a doubled first knot (DupFirst), a doubled pair before the last (DupSecondLast), the
  last on the first, all without a cap. Not probed, assumed as above: an Extrude with both caps off (MaxDrop leaves
  a crossing spline unturned there too), a segment from a knot back to itself with its handles pulled out
  (MaxDrop: no steps under Optimize), two
  points on one XY spot at different heights (MaxDrop: a touch on XY, no cap).
  Rounded Rectangles with short straight sides (10 x 20, corner radius 4.8, 4.9, 4.99; 13 x 12.5, radius 6 and
  6.25): 3ds Max gives the short sides their 6 steps (their handles run so far past the ends that the curve folds
  back: not straight, 44 points) and no cap (the steps fold back over the side); radius 3, 4, 4.5: 32 points and a
  cap. MaxDrop the same since maxdrop-em3.142 (the straight test above; radius 6.25 with its zero-length sides
  merged, 42 points).
  Zero-length segments (maxdrop-6n0.6.9, 3ds Max 2020 probes, steps 6 unless named): what decides is the edge
  into the doubled spot. After a straight edge it gets no cap whatever leaves it (a line into (20, 0) and a curve
  out, two or three knots on the spot: no cap at scales 1, 0.1, 1.37, 3.3 and 1000 with offsets, with the line
  tilted, at steps 1, 6 and 10, without Optimize; three line knots: no cap). After a curve's step 3ds Max's
  rounding decides, a line out or not (a curve in and a line out: capped at scales 1.37, 3.3 and 1000 and at steps
  10, not at scales 1 and 0.1, steps 1 or without Optimize; the last knot on the first after a curve: capped at
  1.37 and 1000 only; curves on both sides: the two shapes probed capped, also with three knots on the spot), and
  MaxDrop caps it, as the pills. Without Optimize the straight cases the same, whatever the steps (DupCorner
  70 / 70, DupMid 84 / 84, the last knot on the first 70 / 70, every point kept; steps 0: 10 / 10, 12 / 12,
  10 / 10). A curve whose vectors lie 1 % of its chord off it counted as straight in the one shape probed, with and
  without Optimize (no cap). MaxDrop: an edge is straight when its segment is a line or passes Optimize's test, or
  is a curve without steps (one chord); a zero-length straight segment's steps sit on its point.
  MaxDrop keeps merging a zero-length segment's points, a default taken in an unattended run and open to the
  owner's word: 3ds Max's extra vertices only make faces of no area (DupCorner 10 / 10, DupMid 12 / 12, the
  10 x 20 r 5 pill 64 / 124 with a degenerate triangle per doubled spot in each cap; MaxDrop 8 / 8, 10 / 10,
  60 / 116). Keeping them would change the crossing test (it would find a touch at every merged point between
  curves and uncap the pills 3ds Max caps), the ear clipping and the grid bands (two ring points on one spot) and
  the caps' polygons. The pill's cap stays as it is: its knots are bit-equal to MaxDrop's (the two on each doubled
  spot too, capped or not), its interpolated steps 1 to 4 float32 ulps off MaxDrop's (3ds Max's are not even
  mirror-symmetric), so whatever 3ds Max tests at the spot turns on bits MaxDrop does not reproduce (Pill 10 x 20
  and Full 14.6 capped, Pill 7.3 x 19.1, 3 x 4 and Full 10 not, the 10 x 20 one at steps 7 capped, 10 not: MaxDrop
  caps them all).
- **Smoothing**: caps group 16; the sides change group only at a corner or Bezier-corner knot (FixtureExtMirror's
  rounded Rectangle: sharp at its 8 Bezier-corner knots) or a Bezier knot with a vector on its point, the groups
  alternating 1, 2 (4 where three runs meet, 1, 3, 2 ... along a spline with no corner). A Bezier knot breaks the
  side when its in or out vector is exactly its point (float32 equal), such as a pie Arc's from (in), center (both)
  and to (out): arc_pie_reverse's extruded pies, 52 hard edges. The 3ds Max 2020 probe (maxdrop-em3.111, a square
  with a fifth knot on one side, kinked or straight): a corner or Bezier-corner knot breaks whatever the angle (also
  on a straight side, also at a 2.3 degree kink); a smooth knot never (also where line segments kink the spline); a
  Bezier knot with both vectors off its point never (also kinked by line segments); one with a vector on its point
  always (kinked or straight, curve or line segments, an open spline too), a vector 1e-6 off at x 10 or 1e-9 off at
  the origin is not on it. 3ds Max keeps a Bezier knot's vectors in line (`setInVec` / `setOutVec` out of line come
  back in line): a Bezier knot with its vectors out of line is not made there. `test_extrude_shapes.py` has the
  cases. The group bits differ (a pie's sides: MaxDrop 1, 2, 4; 3ds Max 1 to 4 or 5, overlapping along the arc), the
  hard edges do not: `tests/unit/test_extrude.py` compares them by position with `arc_pie_reverse.maps.jsonl`.
- **Mapping**: the sides U along each spline by length (0 to 1, the seam at its first point), V up the levels; the
  caps the shape's XY box, 0 to 1. Real-World Map Size: the lengths and sizes in file units instead. Downwards (a
  negative amount; maxdrop-6n0.6.10, 3ds Max 2020: segments 1 to 4, amounts -5 and -0.75, open, closed, clockwise,
  holed, at z 3, a Circle, every cap setting) V is 0 at the far level and 1 at the shape ((segments - level) /
  segments, the level counted from the shape), and with Real-World Map Size that V times the signed amount: the
  amount at the shape, 0 at the far level (FixtureExtDownStart, FixtureExtDownEndReal); V follows the levels, not
  z (a shape at z 3 alike). U and the caps' box mapping are as upwards; `tests/unit/test_extrude.py` NEG_PROBES
  holds every corner of nine probed shapes. A closed spline
  that runs the other way than its role (a clockwise solid, a counter-clockwise hole) is turned whole: its U starts
  at its last interpolated point and runs back (arc_pie_reverse: FixtureClockwiseExt, FixtureHoleExt's Circle, the
  reversed pies; `tests/unit/test_extrude.py` compares every corner with `arc_pie_reverse.maps.jsonl`, the
  evaluated meshes 3ds Max gave, which the fixture's script writes).

Scene A: 20 shapes with an Extrude (the census), all evaluated: vertex and triangle counts equal 3ds Max's on all
20, the world box within 1e-3 plus the oracle's 6 significant digits on 16; the other 4 have an Edit Mesh or an FFD
above the Extrude, which 0.0.5 (this census) did not evaluate.

## UVW Map

The UVW Map modifier (ClassID `(0xF72B1, 0)`, superclass `0x810`; `convert/uvwmap.py`, `tests/unit/test_uvwmap.py`
against the oracle's `eval_maps` of the uvwmap, uvwmap_oblique and uvwmap_pole fixtures, and of modifier_pivot and
stack_basic)
references
`[gizmo Position/Rotation/Scale, old ParamBlock]`:

| Index | Parameter | uvwmap fixture |
|---|---|---|
| 0 | map type: 0 planar, 1 cylindrical, 2 spherical, 3 shrink-wrap, 4 box, 5 face, 6 XYZ to UVW | every type but face and XYZ to UVW |
| 1, 2, 3 | U, V, W tile (`f32`) | FixtureUVWGizmo 2, 3, 1.5 |
| 4, 5, 6 | U, V, W flip | FixtureUVWGizmo U, FixtureUVWBox V, FixtureUVWCyl W |
| 7 | cap (cylindrical) | FixtureUVWCyl, FixtureUVWCylAxisX |
| 8 | 0 map channel, 1 vertex color channel (not applied by MaxDrop: no UV layer) | 0 |
| 9, 10, 11 | length, width, height (`f32`) | as 3ds Max fits them, or set: FixtureUVWGizmo 17, 23, 13 |
| 12 | alignment: 0 X, 1 Y, 2 Z | FixtureUVWCylAxisX and FixtureUVWTwo's spherical 0, FixtureUVWAxisY 1 |
| 13 | map channel | FixtureUVWGizmo 2, FixtureUVWTwo's spherical 3 |
| 14, 15 | not known; 0 everywhere | |

Real-World Map Size is not in the block: as on Extrude, `0x2150` holds `0x0110` entries, each a `0x0120` naming a
class (the first 8 bytes its ClassID) and a `0x0130` `u32`; the entry naming the modifier's own class holds the flag
(1 on FixtureUVWRealWorld). An instanced UVW Map (FixtureUVWSharedA/B) holds three entries. Read by
`maxdrop/reader/realworld.py`.

What 3ds Max 2020 computes (fitted to `meshop.getMapVert` on scratch scenes, then checked on the fixture: U and V
within 1e-4 for planar and box, 1e-3 for the round types):

- **Space**: a point p of the object goes to q = p * context * inverse(gizmo) (row vectors; the gizmo's matrix holds
  its scale; FixtureUVWSharedA/B have two contexts). Then a frame (a, b, c): planar and box `(-qx, -qy, qz)` for
  alignment Z, `(qz, -qy, qx)` for X, `(-qx, qz, qy)` for Y; cylindrical and spherical `(-qx, -qy, qz)` for Z,
  `(-qx, -qz, -qy)` for X, `(qz, -qy, qx)` for Y. Setting the alignment does not change the gizmo's matrix.
- **Planar**: u = a / width + 0.5, v = b / length + 0.5, w = c / height + 0.5. Real-World Map Size drops the 0.5 of
  u and v; it changes nothing on the other types.
- **Box**: the face normal, transformed like the points (not by the inverse transpose; uvwmap_oblique's spheres
  under turned, unevenly scaled and mirrored gizmos tell the two apart) and divided by (width, length, height), picks
  the axis k of its largest component, s its sign; with x, y, z = a / width, b / length, c / height: on ±a
  u = 0.5 + s·y, v = z + 0.5; on ±b u = 0.5 - s·x, v = z + 0.5; on ±c u = 0.5 + s·x, v = y + 0.5; w = the coordinate
  along k + 0.5.
- **Cylindrical**: X = a / (length / 2), Y = b / (width / 2); u = 0.5 + atan2(X, -Y) / 2π, v = c / height + 0.5,
  w = |(X, Y)|. Cap: a face whose normal, divided by (length / 2, width / 2, height), is largest along c gets
  u = 0.5 - Y / 2, v = 0.5 + X / 2, w = c / height / 2.
- **Spherical**: Z = c / (height / 2), r = |(X, Y, Z)|; u as cylindrical, v = 0.5 + asin(Z / r) / π, w = r.
- **Flip, tile**: per component, flipped (1 - value), then times its tile.
- **Seam**: a face with an edge across the seam (X = 0, Y > 0) between two corners off the axis: 3ds Max moves its
  corners above 0.5 down a turn (0.97 to -0.03), and so does MaxDrop. Another turn would show the same image only
  with a whole-number U tile: with U tile 2.5 (uvwmap_pole's FixtureUVWPoleTile, FixtureUVWPoleSphereTile, also
  flipped; scratch probes with -1.5) a turn is 2.5 units, half an image off; MaxDrop's earlier +1 below 0.5 was. On
  the other fixtures, which have whole-number tiles, a face may still differ from 3ds Max's by whole units. A face
  that goes around the axis (FixtureUVWCylAxisX: 4 triangles; uvwmap_pole's 8 at a vertex pushed past the bound)
  has no single U; there the two differ.
- **Axis**: a corner on the axis has no angle. Cylindrical: U 0.5 (times the tile), one map vertex shared by every
  face, also across the seam and also with cap on (a cone's apex on its side faces: FixtureUVWPoleCone). Spherical:
  the mean U of the face's other corners. On the axis means within about 1e-4 of it, so that a turned gizmo's float
  residue (about 1e-7) is a pole: cylindrical |(X, Y)| < 1e-4, spherical |X| and |Y| each < 1e-4 · r. Found by
  pushing an axis vertex off on scratch scenes (9.5e-5 still a pole, 1.05e-4 not; (7.5e-5, 7.5e-5) not on a
  cylinder, (9.5e-5, 9.5e-5) still on a sphere; a sphere's bound halves where Z at the pole is 0.5:
  FixtureUVWPoleSphereTall, pushed 6e-5 under a gizmo of height 32, has the angle); exactly at 1e-4 3ds Max's
  single-precision results disagree with each other. uvwmap_pole: the axis vertices of cylinders, spheres and a cone
  under turned gizmos, also pushed just inside and past the bound; every corner equals 3ds Max's, in its own turn.
- **Center**: a corner at a spherical gizmo's center gets V 0.5 and the mean U of its face's other corners
  (FixtureUVWPoleCenter: a cylinder's cap center under a turned gizmo). 3ds Max does so only where its
  single-precision point is exactly zero: on scratch scenes a push of 1e-20 radii already gives the angle (a push
  smaller than half a float ulp of the vertex's coordinates is lost when the vertex is stored, and is zero).
  MaxDrop's float64 point of the same vertex is a residue of about 2e-16 radii: below 1e-9 radii it is the center.
  Under a turned gizmo, a vertex 1e-7 to 1e-5 radii off the center gets an angle from 3ds Max's own
  single-precision noise, which MaxDrop does not match.
  On purpose: that close to the center the rounding of a single-precision point is not negligible against its
  distance from the center, so 3ds Max's angle there comes from its rounding, not from the scene; matching it would
  need a single-precision copy of the gizmo transform in 3ds Max's operation order, which the probes did not
  determine, and could move the pole and center cases uvwmap_pole pins. What it costs: a few corners of the fan
  around such a vertex (U off by up to about 0.1, V by up to about 0.15, as the em3.110 probes reported), rare.
  test_uvwmap pins the cut-off under an unturned gizmo: a corner 1e-7 radii off has the angle.

Evaluated: the UVW Maps that render right above the base object or above an applied Extrude (FixtureUVWExtrude;
FixtureUVWTwo, two in a row), and above the modifiers evaluated below them ([Modifiers](#modifiers)). One above
another modifier (FixtureUVWAboveBend), a switched-off one (FixtureUVWOff)
and shrink-wrap (FixtureUVWShrink) leave the stored channel.

Scene A: 29 UVW Map modifiers (the census), 27 box and 2 planar, on 66 nodes; 23 evaluated, on 51 nodes; the other
6 sit above an Edit Mesh or an FFD, which 0.0.5 (this census) did not evaluate.

## Modifiers converted to Blender modifiers

TurboSmooth `(0x0D727B3E, 0x491D29A7)`, MeshSmooth `(0x32, 0x7F9E)`, Shell `(0x3B9B1A16, 0x6D84E8D0)` and Symmetry
`(0x2D7E702B, 0x0BE41A6E)`, superclass `0x810`, each keep one ParamBlock2 in reference slot 0; Symmetry's mirror
gizmo is a Position/Rotation/Scale controller in slot 1 (`convert/modifiers.py`; read on two scratch scenes of 3ds
Max 2020 with every parameter set apart from its default, then the stack_convert fixture):

| Class | Parameter id: parameter |
|---|---|
| TurboSmooth | 0 iterations, 1 use render iterations, 2 render iterations, 3 isoline display, 4 smooth result, 5 separate by materials, 6 separate by smoothing groups, 7 update (radio), 8 explicit normals |
| MeshSmooth | 9 method (0 classic, 1 quad output, 2 NURMS), 4 iterations, 2 smoothness, 13 use render iterations, 14 render iterations, 15 use render smoothness, 16 render smoothness, 5 smooth result, 6 separate by materials, 7 separate by smoothing groups (and about twenty others: soft selection, cage, local control) |
| Shell | 0 inner amount, 1 outer amount, 2 override material ID (edges), 3 its ID, 4 override smoothing group, 5 the group, 6 edge mapping, 7 TV offset, 8 override inner material ID, 9 its ID, 10 and 11 select edge / inner faces, 12 segments, 13 straighten corners, 14 auto smooth, 15 its angle, 16 select outer faces, 17 override outer material ID, 18 its ID, 19 bevel edges, 20 bevel shape |
| Symmetry | 0 axis (0 X, 1 Y, 2 Z), 1 slice along mirror, 2 weld seam, 3 threshold, 4 flip |

What 3ds Max 2020 makes, against Blender's evaluated meshes (`tests/blender/run.py`, the oracle's `eval_verts`,
`eval_faces`, box and `eval_mesh.smoothing` after the stack):

- **TurboSmooth, MeshSmooth NURMS**: Catmull-Clark on the control points, not the limit surface: a
  box gives 26 vertices after one iteration, 98 after two, and Blender's Subdivision Surface with
  `use_limit_surface` off has the same vertices (the limit surface shrinks the box to 8.4 of 10). MeshSmooth classic
  is another scheme (80 vertices after two iterations). Separate by smoothing groups keeps the vertex count and
  hardens the edges between groups (a crease of 1 in Blender).
  An open mesh's boundary is smoothed along itself (1/8, 6/8, 1/8 of a vertex and its two boundary neighbours), but a
  corner (a boundary vertex of one face) stays where it is: Subdivision Surface's `boundary_smooth` PRESERVE_CORNERS
  (ALL, Blender's default, moves it). It shows under a Symmetry: an open half box (its top and half deleted) keeps
  the corner where the cut meets the top on the mirror plane, which welds it; with ALL it moves 1.25 of 10 off the
  plane and stays unwelded (FixtureTurboSymHalf: 39 vertices, 64 triangles in 3ds Max and Blender 4.2, 4.5 and 5.2;
  41 with ALL; probed, not in a fixture: a Shell above, 78 and 152, (0, 3, 24), as 3ds Max). MeshSmooth quad output
  is another scheme: the same counts, but every boundary vertex stays and the half box's corner (10, -10, 0) goes to
  the mean of its edges' midpoints (8.33, -6.67, 3.33), not Catmull-Clark's (7.78, -5.56, 4.44): a line in the
  report.
- **Shell**: the new surfaces lie at -inner and +outer amount along the vertex normals, not at an even thickness: a
  box with outer amount 2 grows by 2 / √3 along each axis (Solidify with `use_even_offset` off). Both may lie on
  one side of the original (inner -1, outer 2; inner 3, outer -1): Solidify's offset (hi + lo) / (hi - lo) past
  -1 .. 1 places them alike (no hard range). The outer surface faces out and the inner one in wherever they lie, so
  inner + outer < 0 turns the shell inside out (negative signed volume): Solidify with `use_flip_normals`
  (stack_shell, checked by the facing of the open boxes' triangles). The rim of an open mesh: 3ds Max gives it
  smoothing groups of its own, hard against both surfaces; auto smooth (id 14, on by default, angle id 15, 45°)
  also splits it where two rim faces meet at a sharper angle, and with auto smooth off the rim is one group, the
  override's (ids 4, 5) when set, which merges into a surface face of that group (an open box: 11 regions and 24
  hard edges; a plane with auto smooth 6 and 12, without 3 and 8). Solidify smooths the rim into both surfaces (the
  open box: 3 regions, 16 hard edges); MaxDrop marks the mesh's open edges sharp before it, which gives 3ds Max's
  open box on Blender 4.2, 4.5 and 5.2, also below a TurboSmooth with Smooth Result (3 regions, 16 hard edges: the
  Subdivision Surface keeps the sharp open edges). Not with a smoother with Smooth Result above the Shell (3ds Max
  smooths the rim too: 1 region). A Symmetry (weld on) below the Shell welds the open edges on its plane shut: 3ds
  Max makes no rim there, and marked sharp they would become a hard seam in Blender, so MaxDrop leaves out the open
  edges whose two ends Blender's Mirror merges with their copies (closer than the threshold to the copy, half that to
  the plane: 0.049 off the plane welds at 0.1, 0.051 does not). Measured on half and quarter boxes (FixtureShellSymHalf
  (0, 11, 40), FixtureShellSymClosed (0, 12, 40), FixtureShellSymQuarter with two Symmetries (0, 11, 40); also a
  TurboSmooth between the Symmetry and the Shell, the cut 0.04 off the plane, the rim crossing the plane) Blender 4.2,
  4.5 and 5.2 give 3ds Max's counts; all open edges sharp give a seam (FixtureShellSymHalf 17 regions, 48 hard edges), none
  the smooth rim (the probe's half box of 2 segments along X: 3 and 20, 3ds Max 11 and 32). With the weld off the plane's open edges make a rim in both, whose corners against the
  top's are auto smooth's (a line in the report). A Symmetry above the Shell cuts the hardened rim as 3ds Max does
  (the open box: (0, 11, 32) in both, 3ds Max leaving the seam unwelded). What stays different is a line in the
  report, only for a mesh with open edges: auto smooth on and rim corners sharper than its angle (the rim face of
  open edge a -> b has the normal (pb - pa) x (na + nb), n the sum of the unit face normals at a vertex, on the
  mesh below the modifiers: a plane keeps its 4 corners under 1 to 3 TurboSmooth iterations below the Shell, 6
  regions; FixtureShellPlane: 4 corners; above Symmetries, counted on the mesh with its welded copies, unless that
  mesh would pass 4M face corners), or the
  override group with auto smooth off (the group is a number, 1 .. 32: group 4 is the side of mask 8;
  FixtureShellOverride). A crease on an open edge (a smoother that separates by smoothing groups) is left out.
  A Shell below a Symmetry (slice and weld on) whose rim along the cut lies on the slice plane: 3ds Max 2020's slice
  drops that rim (faces within 1e-4 system units of the plane; 1e-3 off they stay, doubled) and the weld shuts the
  cut, where Blender's bisect keeps them (the open half box of 2 x 2 segments: 34 vertices, 64 triangles, (0, 11, 40)
  in 3ds Max; 72 triangles, (0, 19, 40) and two false rim corners in Blender with the Mirror above the Solidify).
  MaxDrop moves such a Mirror below the Solidify, which welds the cut before the shell is made: 3ds Max's counts and
  shading on Blender 4.2, 4.5 and 5.2 (FixtureShellUnderSym; FixtureShellUnderSymTurbo, a TurboSmooth above: 130
  vertices, 256 triangles, (0, 1, 0); FixtureShellBetweenSym, a Symmetry on each side; FixtureShellUnderSymExtrude, an
  open Line under an Extrude: 24, 48, (0, 10, 32); the probe also: inner 1 outer 0, a closed half, a quarter under two
  Symmetries, the gizmo 1e-5 off or turned 1e-4 degrees). The rule (convert/scene/rims.py lowered()): per Symmetry right
  above the lowest Shell (only Symmetries below it), on the mesh with the copies of those below, the open edges with
  both ends within 1e-4 units of its plane (at most 1 mm, Blender's bisect distance; float32 positions some 1000 units
  from the origin along the axis pass 1e-4, and keep the order); none: it stays; moved when it slices and welds those
  ends and every face at them is square to the plane (|cos| <= 1e-5), else a line in the report: weld off (3ds Max
  leaves the cut open: FixtureShellUnderSymNoWeld 64 triangles, Blender 80), slice off (3ds Max keeps both copies of
  the rim: 80, Blender 72), the cut's faces slanting across the plane (3ds Max slices the shell: 37 vertices, Blender
  34). With the slice on, the rim's corners are counted there as if the cut were welded (3ds Max has none there). Only
  the open edges on the plane decide: others within the weld threshold of it are welded too once the Mirror is moved,
  where 3ds Max keeps their rim. A mesh that with its copies would pass 4M face corners is not tested (a line). A
  gizmo 1e-3 to 0.04 units off the cut, or turned 1e-3 degrees, keeps the rim in 3ds Max too (80 or 72 triangles,
  Blender 72): no line. A mesh light's emitter keeps 3ds Max's order.
- **Symmetry**: the mirror plane is in the gizmo's space, q = p * context * inverse(gizmo), as UVW Map's; without
  flip the side where q along the axis is positive stays, sliced at the plane; without slice the whole object is
  mirrored and both copies stay (FixtureSymmetryNoSlice: 16 vertices). Weld seam: 3ds Max slices beside a vertex
  that lies within the threshold of the plane, Blender's Mirror merges it with its copy onto the plane
  (FixtureSymmetryTurned, a corner 0.062 off the plane, threshold 0.2: boxes 0.031 apart). On a shelled box (FixtureOrder)
  3ds Max leaves the seam unwelded (32 vertices, 100 after a TurboSmooth; Blender 84): the same surface.

Scene A: of its 2 TurboSmooth, 1 Shell and 1 Symmetry (the census), 1 TurboSmooth is converted; the rest sit on a
shape without an Extrude below them (a curve). Scene B: TurboSmooth on 105 nodes, MeshSmooth on 51, Shell on 2
converted; 6 TurboSmooth sit above an FFD(box).

### The polygons a smoother subdivides

A TurboSmooth or a MeshSmooth above a triangle mesh does not subdivide the triangles: 3ds Max makes polygons of them
first, joined across the edges hidden on **both** sides. stack_smoothed (`tools/fixtures/stack_smoothed.ms`, 29 nodes;
the script's header lists them) holds grids of 3 x 3 quads as Editable Meshes, each quad two triangles, with those
splits hidden or not; its sidecar `tests/fixtures/stack_smoothed.eval.jsonl` has per node the evaluated mesh (`eval`),
the one the smoother receives (`probed`: triangles, edge visibility, every map channel) and the polygons 3ds Max makes
of it (`poly`: that mesh converted to an Editable Poly). About 190 more probes (not in a fixture) settled the
order of the steps. The grid of quads gives 49 vertices and 72 triangles after one iteration, with every split visible
67 and 108. The rule (`maxdrop/convert/polygons.py`):

1. A triangle that uses a vertex twice goes.
2. Face after face: one that runs an edge in a direction an earlier face already took comes loose, with vertices of
   its own (FixtureSmThree: three triangles on one edge, the third loose); the others pair where one runs a -> b and
   the other b -> a. A vertex whose faces do not hang together through paired edges is split, one vertex per fan.
3. A paired edge hidden on both sides joins its faces; hidden on one it stays (FixtureSmOneSided). Two triangles back to
   back on the same corners stay two. An edge with one polygon on both sides that ends inside it goes, also a visible
   one, and a vertex left inside a polygon goes with it (FixtureSmInner).
4. The joined polygon has the smoothing groups of all its triangles (FixtureSmGroups, separate by smoothing groups: 3
   hard edges left) and the material ID of the larger part, by area, the first of two equal ones (FixtureSmIDs).
5. Maps, per channel: where the two parts agree at both ends of the edge (map vertices up to 1e-4 apart are one, 1e-3
   apart are a seam) the corners keep their coordinates; at a seam the larger part's mapping goes on over the other,
   affine (FixtureSmSeam). Of two triangles that is 3ds Max's, every corner; of three and more with a seam between them
   it is in most corners only (a Cylinder's cap under its planar mapping among them): the picture is slightly off on
   such a polygon. Polygons of very many corners (some thousand joins at seams in one mesh): the corners past a limit of
   work keep their own coordinates, a line in the report. The joins of a mesh draw on that limit in the order of its
   hidden edges, face after face: one that no longer fits is passed over, a later and smaller one may still fit.

A polygon that meets a vertex twice (FixtureSmRing, around a hole: 3ds Max 35 vertices and 44 triangles; or a closed
surface with every edge hidden) is no face in Blender: the faces it is made of are smoothed (an Editable Mesh's
triangles, the faces MaxDrop built of a primitive or an extrusion), a line in the report.

The edge visibility comes from an Editable Mesh's triangle flags ([Geometry](#geometry)) and goes up the stack as 3ds
Max's does: an Edit Mesh changes it by its `0x0220` records and gives its made faces their own, and the split of an
Editable Poly's quad below it is hidden (FixtureSmEditMesh, FixtureSmEditMeshPoly), as is that of an extrusion's side
quad and what cuts its caps (probed, a Rectangle and a pentagon: the Extrude and the Edit Mesh above show the same
edges, and one TurboSmooth iteration gives 26 and 32 vertices, each side and cap one polygon); a Smooth, an FFD, an Edit Poly that
moves vertices (FixtureSmEditPoly) and the other evaluated classes leave it. Without a smoother the mesh stays triangles
as before, and so does what a Shell (FixtureSmShellOnly) or a Symmetry (FixtureSmSymmetryOnly) alone makes of it.

With a Shell or a Symmetry between, MaxDrop joins the mesh below them, where 3ds Max joins what they made, the same
but for three cases, each a line in the report:

- A Shell on faces bent along a hidden edge: 3ds Max moves the vertices along the triangles' normals, Solidify along
  the joined faces' (FixtureSmShell: at most 0.07 off at an amount of 2, the counts and the shading equal).
- A Symmetry that slices through hidden edges: 3ds Max keeps a point at each cut (FixtureSmSymmetryCut: 69 vertices,
  108 triangles; Blender 63 and 96).
- Triangles on an edge of more than two faces, and parts that meet in a single point: 3ds Max takes the mesh apart only
  after the Shell or Symmetry, MaxDrop leaves it together (probed: two triangles on one vertex under a Shell and a
  TurboSmooth, 55 vertices and 80 triangles in 3ds Max, as the Shell makes an edge of four faces there).

#### On a primitive or an extrusion

The mesh MaxDrop builds from a primitive's or an Extrude's parameters has its polygons, not 3ds Max's triangles: the
builder says which edges between them 3ds Max hides (`MeshData.hidden`, per loop of those polygons: an edge between
two faces of one region, `polygons.inside`), and the join above runs on it as on an Editable Mesh, a quad going in as
its two triangles with the split hidden. Measured on the 36 primitives of `tests/fixtures/primitives.mesh.jsonl` (each
TriMesh's edge visibility) and on stack_smoothed_caps (`tools/fixtures/stack_smoothed_caps.ms`, 38 nodes under a
TurboSmooth of one iteration, its sidecar as stack_smoothed's):

- Cylinder and Cone: the edges between the triangles of a cap's center fan are hidden at Cap Segments 1 only (also
  under a negative height, with Real-World Map Size, a radius of 0, a Cone's tip of radius 0): each cap is one
  polygon, its center goes (FixtureCapCylinder: 82 vertices, 160 triangles, as the collapsed FixtureSmCylinder). At 2
  and 3 cap segments the fan is visible (FixtureCapCylinderTwo, FixtureCapCylinderThree).
- Cylinder and Cone with Slice: every edge inside a cut plane is hidden: each plane is one polygon, its points on the
  axis on its outline (FixtureCapCylinderSlice, FixtureCapCylinderSliceTwo, FixtureCapConeSlice, and under a
  negative height).
- Tube and Torus with Slice: the spokes of each end's fan are hidden: one polygon, its center goes.
- Box, Plane, Pyramid, Sphere (Slice, hemisphere), GeoSphere (hemisphere) and a Tube or Torus without Slice: 3ds Max
  joins nothing MaxDrop's polygons do not already hold (`hidden` None: the mesh and its key stay as without a
  smoother).
- ChamferCyl with Slice: the spokes of the four fans of its cut planes are hidden, each fan is one polygon; the planes'
  quads stay (FixtureCCylSlice, FixtureCCyl17, FixtureCCyl17Slice of the
  [chamfer primitives](#chamferbox-and-chamfercyl)' sidecars). A ChamferCyl without Slice and a ChamferBox: nothing, a
  cap's fan hides its spokes on one side only. FixtureCBoxTurbo and FixtureCCylTurbo (a Slice) have a TurboSmooth of one
  iteration: 3ds Max's polygons, their mapping and its smoothed counts (`chamfers.eval.jsonl`). No fixture has a
  MeshSmooth above one.
- Extrude: every edge between two faces of one cap is hidden, morph or grid. A cap without a hole is one polygon:
  a grid cap's points inside it go, so it is the morph cap (FixtureCapExtGrid: 38 vertices and 72 triangles as
  FixtureCapExtMorph; also downwards, in several segments, two solids, Cap End off). A holed cap becomes a polygon
  that visits the bridge to its hole twice (FixtureCapExtHole: 14 corners on 12 vertices; FixtureCapExtGridHole: 72
  on 41), which Blender cannot hold: its faces stay as MaxDrop builds them (the morph cap's triangles, the grid cap's
  cells and band), a line in the report.

Maps: a joined fan's map seam (the cap's U from the side, a cut end's planar map) is carried over its triangles only
in most corners (the rule's point 5): on two polygons of FixtureCapCylinder, FixtureCapCylinderDown, FixtureCapCone,
FixtureCapConeTip, the sliced Tubes and FixtureCapTorusSlice one corner's coordinates are not 3ds Max's. The other
nodes' corners are 3ds Max's (`tests/unit/test_polygons_caps.py`).

The evaluated meshes of Blender 4.2, 4.5 and 5.2 have 3ds Max's counts, boxes and shading on the other nodes of the
fixture (`tests/blender/run.py`; but for FixtureSmShellOnly's rim, as [a Shell's on a
plane](#modifiers-converted-to-blender-modifiers)), two iterations, 0 iterations and a TurboSmooth above another among
them.

## Primitives

The standard primitives, superclass `0x10`, keep one ParamBlock2 in reference slot 0 (in files of the 3ds Max 2018
format or newer; [older ones](#primitives-of-files-in-the-3ds-max-2017-format-or-older)) and no mesh: 3ds Max builds
the mesh from the parameters each time (`convert/primitives/`; ids read on scratch scenes of 3ds Max 2020 with
every parameter set apart, the meshes compared vertex for vertex with `o.baseObject.mesh` on about 80 of them, then
the primitives fixture and its `primitives.mesh.jsonl`). Lengths in file units, angles in radians:

| Class (ClassId) | Parameter id: parameter |
|---|---|
| Box `(0x10, 0)` | 0 length (Y), 1 width (X), 2 height (Z), 3 width segments, 4 length segments, 5 height segments, 6 generate mapping coords |
| Plane `(0x081F1DFC, 0x77566F65)` | 0 length, 1 width, 2 width segments, 3 length segments, 4 density, 5 render scale, 6 mapping |
| Pyramid `(0x76BF318A, 0x4BF37B10)` | 0 width, 1 depth, 2 height, 3 width, 4 depth, 5 height segments, 6 mapping |
| Sphere `(0x11, 0)` | 0 radius, 1 segments, 2 smooth, 3 hemisphere (0 .. 1), 4 squash (0 chop), 5 base to pivot, 6 mapping, 7 slice, 8 slice from, 9 slice to |
| GeoSphere `(0, 0x7F9E)` | 0 radius, 1 segments, 2 base type (0 tetra, 1 octa, 2 icosa), 3 hemisphere (a switch), 4 smooth, 5 base to pivot, 6 mapping |
| Cylinder `(0x12, 0)` | 0 radius, 1 height, 2 height segments, 3 cap segments, 4 sides, 5 smooth, 6 slice, 7 slice from, 8 slice to, 9 mapping |
| Cone `(0xA86C23DD, 0)` | 0 radius 1, 1 radius 2, 2 height, 3 height segments, 4 cap segments, 5 sides, 6 smooth, 7 slice, 8 slice from, 9 slice to, 10 mapping |
| Tube `(0x7B21, 0)` | 0 radius 1, 1 radius 2, 2 height, 3 sides, 4 cap segments, 5 height segments, 6 smooth, 7 slice, 8 slice from, 9 slice to, 10 mapping |
| Torus `(0x20, 0)` | 0 radius 1, 1 radius 2, 2 rotation, 3 twist, 4 segments, 5 sides, 6 smooth (0 none, 1 groups alternating by side, 2 all, 3 alternating by segment), 7 slice, **8 slice to, 9 slice from** (the other way round from the rest), 10 mapping |

Real-World Map Size is not in the block: `0x2150{0x0100 u32 1, 0x0110{0x0120 the class (classA, classB,
superclass, 4), 0x0130 u32 flag}}` in the object's chunk; there may be no `0x2150` while mapping is off. Read by
`maxdrop/reader/realworld.py`, as on Extrude and UVW Map.

What 3ds Max builds (the TriMesh; MaxDrop merges two triangles that share an edge hidden in both, each with only that
edge hidden, into the quad 3ds Max shows, and keeps every other triangle, so a cap's fan stays triangles around its
center vertex and the vertex and triangle counts are 3ds Max's, which the oracle's `eval_verts` / `eval_faces` are;
the other edges 3ds Max hides, a fan's, a cut plane's, go with the mesh for a smoother above: [On a primitive or an
extrusion](#on-a-primitive-or-an-extrusion)):

- **Box**: a lattice of segments, each side a grid. IDs (one-based) bottom 2, top 1, front (-Y) 5, right (+X) 4,
  back 6, left 3; smoothing groups 2, 4, 8, 16, 32, 64 in that order; each side's UV 0..1 (U along +X on top and
  front, -X on bottom and back, +Y right, -Y left; V along +Y on top and bottom, up on the sides). The sizes are
  signed: a negative size hands the role of a side (its ID and UVs) to the opposite one (top and bottom when an odd
  number of sizes is negative, front and back when the width is, left and right when the length is), while the
  smoothing group stays with the side's place; the faces point in when width and length differ in sign (3ds Max's
  own box: FixtureBoxInside). Plane: one grid, ID 1, group 1, facing up when width and length have one sign, else
  down with ID 2 and U running back.
- **Pyramid**: the apex, rings of the base outline scaled by k / segments, the base center. Groups front 4, right 2,
  back 16, left 32, base 8; ID 1. Side UVs: apex (0.5, 1), V = z / height, U = 0.5 + x / width on the front (back:
  minus), U = 1 - width / (2 depth) + y / depth on the right (left: minus); base U = 0.5 + x / width, V = 0.5 - y /
  depth.
- **Sphere**: poles at ±radius, rings at polar angles k · 360° / segments for k below segments / 2 (an odd count
  leaves a wider last row), each from +Y turning towards -X. ID 2, group 1 (0 unsmoothed). UV: U = j / segments, V =
  1 - 2k / segments (the south pole at 1 - 2 · floor(segments / 2) / segments). Base To Pivot raises it by the radius.
- **GeoSphere**: the base solid (tetrahedron with a vertex on +Z, octahedron, icosahedron with a vertex on +Z and
  its upper ring from +X), each face subdivided in rows of equal angles (a slerp along both edges, then along the
  row), the apex of each face the first of its corners (the icosahedron's band: the lone corner). Smooth: ID 2, group
  1; else ID 1, group 0. UV per face: U = 0.5 + atan2(y, x) / 360°, V = 1 - polar angle / 180°; a face spanning more
  than half a turn brings its corners past 3/4 down by one; a pole takes the mean of the face's other corners. A
  point on the -X meridian sits a rounding error to either side of it in 3ds Max (U 0 in some faces, 1 in others):
  MaxDrop's float rounding decides that differently, a whole turn on a few faces near that meridian.
- **Cylinder, Cone**: center fans and cap rings, the side in height segments; vertices from +X counterclockwise.
  IDs: bottom fan 2, bottom cap rings 1, side 3, top cap rings 2, top fan 1 (the rings take the other cap's ID);
  groups caps 1, side 8 (0 unsmoothed). UV: U = 0.75 + j / sides, each face shifted down a whole turn while its end
  would reach 1; V = z / height on the side; the caps take the side's U with V 0 or 1 (degenerate), and a ring of
  radius 0 (a cone's tip) U 0.5, the face below it without the seam's shift. Real-World Map Size: the side in file
  units (U by 2π · radius 1), each cap flat over its rim's extent (U = x - min x, V = max y - y below, y - min y on
  top). A negative height flips every face so that they point out.
- **Tube**: the profile (outer side up, top inwards, inner side down, bottom outwards) swept from +Y turning towards
  +X; the outer side's role (ID 3, the profile's start) is the larger radius's, the smaller one's under a negative
  height (the faces then point out without a flip). IDs outer 3, top 1, inner 4, bottom 2; groups sides 2, caps 4
  (all 0 unsmoothed). UV: U along the profile (q / profile points), V = j / sides; Real-World Map Size: U = (1 - j /
  sides) · 2π · the larger radius, V the distance along the profile (the height signed, the caps' widths).
- **Torus**: segments around Z from +Y towards +X, each ring of sides from the outer equator upwards, turned by
  rotation + twist · (segment + 1) / segments. ID 1. Groups: smooth 0 none, 2 all 1, 1 alternating 2 / 1 by side
  (4 on the last of an odd count), 3 the same by segment. UV: U = side / sides, V = segment / segments; Real-World
  Map Size: U = (1 - segment / segments) · 2π · radius 1, V = side / sides · 2π · radius 2.

**Slice and hemispheres** (probed on about 300 meshes of a headless 3ds Max 2020, then the primitives fixture's eleven
nodes for them). Slice keeps the arc From - To (in 0 .. 360 degrees, 0 a whole turn) and builds it with as many steps as
the full turn has segments or sides; a whole turn keeps its two cut planes (From 360 To 0: FixtureCylinderTurn). 3ds Max
finds the arc in single precision (584 scratch slices of angles whole turns or nearly whole turns apart, every one a
whole turn or a sliver as MaxDrop's): From is stepped by whole turns until it is at most one above To, and where the two
are then the same the arc is a whole turn. Where rounding leaves them apart it is a sliver, a solid without width: From
315 To -45 is a whole turn, a Cylinder's From -45 To 315 a sliver. Which pairs these are depends on the class: Cylinder,
Cone and ChamferCyl take the two angles as they are, a Sphere adds a quarter turn to both first, a Tube and a Torus take
the two with their signs turned and step the one of To (From -60 To 300 is a whole turn but on these two). The parts:

- **Sphere hemisphere**: the cut at polar angle (1 - hemisphere) · 180° (hemisphere at most 0.9999). Chopped, the
  rings keep their places every 360° / segments down to the cut, counted in single precision (k · Δ ≤ cut), then a
  ring at the cut: a ring that falls on the cut is doubled there, a row of flat faces. Squashed, segments // 2 - 1
  rings spread over the cut (Δ = cut / (segments / 2 - 1)), the last on it. A base fan to a center on the cut plane,
  ID 1, group 2 (0 unsmoothed); V by row, 1 - 2k / segments as on the full sphere, the base center one row further;
  the base flat in real-world mode (U = x - min x, V = max y - y over its rim). Base To Pivot raises it by -radius ·
  cos(cut), which puts the base on the pivot. Two of the 187 chopped cases probed (20 segments, hemisphere 0.1 and
  0.3, a ring exactly on the cut) round the other way in 3ds Max: MaxDrop has a row of flat faces more or fewer.
- **Sphere Slice**: segments + 1 points per ring from To (measured from +Y towards -X), then a point on the axis
  per ring; each row ends with the faces of its two cut planes, the end's ID 3 group 4, the start's ID 4 group 8 (0
  unsmoothed); a hemisphere's base fan centers on its last ring's axis point. U across the arc as a fraction of the
  whole turn; the planes U 1 at the rim, 0 on the axis. Real-world: the planes flat, U from the axis (from the widest
  ring on the end's plane), V up from the lowest ring; the bottom pole's two plane faces keep the sphere's UVs.
- **GeoSphere hemisphere**: the faces above the equator of a tetrahedron whose three lower corners are raised onto
  the equator, of the octahedron, or of the icosahedron split in four at its edges' midpoints (the corner triangles
  from their corner of the face, the middle one from the midpoint across from the face's first corner), each split
  in segments as before; a fan from the equator to the center, ID 1, group 2. It stands on the pivot, Base To Pivot
  or not; the center takes U as a pole does, V 0.5.
- **Cylinder, Cone Slice**: the profile's rings (bottom cap inside out, side, top cap outside in) from To (from +X,
  counterclockwise), sides + 1 points each, every ring after a point on the axis, those spread evenly from the bottom
  center to the top center. Per pair of rings: the start's plane (two triangles, ID 4, group 2), the quads, the end's
  plane (ID 5, group 4); fans and IDs otherwise as without Slice. A negative height walks the arc back from From instead
  of flipping the faces, and its U runs down from the stepped From, not reduced to one turn (a face shifted down a turn
  while its larger U passes 1). The planes' U 0.5 on the axis, at the rim shifted on its own, not with the face beside
  it, V up it; real-world: the caps' extent takes in the center; the start's U from the axis, the end's back from its
  rim along the direction of the last side step's start, both V up from the lowest point.
- **Tube Slice**: sides + 1 columns of the profile from From (from +Y towards +X), V = column / (sides + 1); a fan
  around the profile's middle at each end, the start's ID 5, the end's ID 6, group 1 also unsmoothed; real-world U
  around the arc times the larger radius, the planes flat (U in from the outer radius at the start, out from the
  inner one at the end, V up from the lowest point).
- **Torus Slice**: segments + 1 columns from From, Twist spread over the columns (twist · (column + 1) / (segments +
  1)); smoothing by segment alternates without a last row apart; a fan around the tube's center at each end, the
  start's ID 2, the end's ID 3, group 8; real-world as the Tube's.

Of 724 scratch slices (maxdrop-0nh.38) MaxDrop's meshes of all 73 Spheres, 73 Tubes, 109 Toruses and 58 ChamferCyls are
3ds Max's. So are those of 375 of the 411 Cylinders and Cones; the other 36 differ in their UVs alone: on 23 the U of
some faces is a whole turn off (where a rim lies a float's rounding from U 1, as From 90 To 450; at a cone's point), on
13, all with Real-World Map Size, the UVs at a cone's point or of a whole turn under a negative height are others.
Plane's render scale and density act at render time only (built at the viewport size, a line in the report). Teapot is
not built. A primitive past 2^21 face corners (`MAX_CORNERS`) is refused: a file can ask for any number of segments.

### Primitives of files in the 3ds Max 2017 format or older

Every file saved by 3ds Max 2018 or older that was looked at is one. There Box, Pyramid, Sphere, Cylinder, Cone, Tube
and Torus keep an old ParamBlock (class `(8, 0)`, superclass `0x8`, [Parameter blocks](#parameter-blocks)) in
reference slot 0. MaxDrop reads it by index as it reads a ParamBlock2 by id; what the slot holds decides, never a version
(`read_params` in `convert/primitives/specs.py`). An old ParamBlock on a Plane or a GeoSphere, which no file has shown, is
"no parameter block (reference slot 0)", a placeholder. The save
format decides, not the 3ds Max that wrote the file. The fixture primitives_2017 (maxdrop-0nh.12) is one, saved as 2017
by 3ds Max 2020: 15 objects of the seven classes, a Plane, a GeoSphere, three ChamferBoxes, four ChamferCyls and a Text,
their parameters by id in `primitives_2017.params.jsonl` (`tests/unit/test_primitives_2017.py` compares the blocks with
it), 3ds Max's meshes in `primitives_2017.mesh.jsonl` (MaxDrop's of the 14 objects without a controller are the same,
maxdrop-0nh.13: the same test; so are the seven [chamfer primitives](#chamferbox-and-chamfercyl)). Slot 0 in it, in the
objects of the primitives fixture saved in the newer formats (maxdrop-0nh.2; as 2018 and 2019 not committed), and in
local scenes (seen only in files not committed):

| Class | 3ds Max 2020 as 2017 | as 2018, 2019, 2020 | Local objects (scenes): the 2010 to 2016 formats, 2 files without a version |
|---|---|---|---|
| Box | old ParamBlock | ParamBlock2 | 1,940 (62) old |
| Sphere | old ParamBlock | ParamBlock2 | 1,899 (46) old |
| Cylinder | old ParamBlock | ParamBlock2 | 1,834 (58) old |
| Tube | old ParamBlock | ParamBlock2 | 87 (10) old |
| Torus | old ParamBlock | ParamBlock2 | 62 (9) old |
| Cone | old ParamBlock | ParamBlock2 | 6 (4) old |
| Pyramid | old ParamBlock | ParamBlock2 | none |
| Plane, GeoSphere | ParamBlock2 | ParamBlock2 | 286 (49) and 3 (2), all ParamBlock2 |

The 14 local scenes in the 2018 and 2020 formats that hold one of the six classes, all written by 3ds Max 2020, have a
ParamBlock2 on all their 1,286 objects of them. No local file is in the 2017 format, none in the 2018 format was
written by 3ds Max 2018.

**The old index is the ParamBlock2's id** of the table under [Primitives](#primitives), for all seven classes, with
the same units (lengths in file units, angles in radians, hemisphere 0 .. 1) and Torus's slice to (8) before its slice
from (9). primitives_2017's 15 blocks hold the values of the ParamBlock2s 3ds Max 2020 has in memory under the same
numbers (146 compared, 0 different; no two parameters of one type are equal in every object of a class, so a swapped
pair would show), and so did 22 scratch objects with every parameter set apart (each switch on alone
in one of them), saved as 2017 and as 2020. 3ds Max 2020 loads its 2017 file with the parameters and meshes it saved
(scratch). Type of each index (0 float, 1 int, 4 bool) in the fixture, the same in the local files but where noted, and
the block's `0x0005`:

| Class | `0x0001` | `0x0005` | float | int | bool |
|---|---|---|---|---|---|
| Box | 7 | 1 | 0 to 2 | 3 to 6 | |
| Pyramid | 7 | 0 | 0 to 2 | 3 to 6 | |
| Sphere | 10 | 3 | 0, 3, 8, 9 | 1, 4 to 7 | 2 |
| Cylinder | 10 | 3 | 0, 1, 7, 8 | 2 to 4, 6, 9 | 5 |
| Cone | 11 | 2 | 0 to 2, 8, 9 | 3 to 7, 10 | (6 in the 3 Cones of one local file, root container `0x2004`) |
| Tube | 11 | 1 | 0 to 2, 8, 9 | 3 to 5, 7, 10 | 6 |
| Torus | 11 | 3 | 0 to 3, 8, 9 | 4 to 7, 10 | |

- Every index is stored, in order. The empty `0x0004` stands on the entries whose ParamBlock2 definition is animatable
  (flag `0x1`; 23 blocks compared): all but generate mapping coords, and Sphere's 4, 5 and 7 (primitives_2017).
- A parameter a controller holds has no value there but a reference of the block (FixtureCylinder17Anim's height, a
  Bezier Float at the block's slot 0; 6 local Cylinders, radius and sides). MaxDrop asks for one before it takes an index
  without a value for one not stored: a placeholder with the line "primitive: parameter 1 is animated (a controller)", as
  for a ParamBlock2. An entry without a value or a controller it can read (a damaged file) is one too: "parameter 1 has
  no value".
- Real-World Map Size is in the object's own `0x2150`, as above. With mapping off 823 of the 899 local objects with an
  old block have no `0x2150` and 76 one whose flag is 0, as FixtureBox17NoMap has; newer files have both as well
  (FixtureBoxNoMap has none, 14 objects of the scratch save as 2020 a flag of 0).
- The modifiers that `maxdrop/convert/` reads from a ParamBlock2 hold one in these files too, in all 11,215 modifier
  objects of the 104 such scenes read: TurboSmooth, MeshSmooth, Shell, Symmetry, Smooth, Edit Poly, the FFDs (one
  FFD(cyl) only) and VRayDisplacementMod. No such scene holds a CoronaDisplacementMod.
- Not looked at: Teapot (in no local scene).

### ChamferBox and ChamferCyl

MaxDrop builds these two as 3ds Max does (`convert/primitives/chamfer.py`, maxdrop-0nh.19). The fixture
parametric_objects (maxdrop-0nh.1) holds 4 of each and the fixture chamfers (maxdrop-0nh.38) 8 ChamferBoxes and 12
ChamferCyls (several segments, heights below 0, fillets at and past their limit, slices, two under a TurboSmooth), with
their parameters by id (`<fixture>.params.jsonl`) and 3ds Max's meshes (`<fixture>.mesh.jsonl`: vertices, faces,
material IDs, smoothing groups, UVs). Superclass `0x10`, one ParamBlock2 in reference slot 0, no mesh stored, Real-World
Map Size in the object's `0x2150`:

| Class (ClassId) | Parameter id: parameter |
|---|---|
| ChamferBox `(0x1AD73F40, 0x48EA0F97)` | 0 length (Y), 1 width (X), 2 height, 3 fillet, 4 length segments, 5 width segments, 6 height segments, 7 fillet segments, 8 mapping, 9 smooth |
| ChamferCyl `(0x7B9A546E, 0x21A446A1)` | 0 radius, 1 height, 2 fillet, 3 height segments, 4 fillet segments, 5 sides, 6 cap segments, 7 smooth, 8 slice, 9 slice from, 10 slice to (radians), 11 mapping |

In the 3ds Max 2017 format slot 0 is an old ParamBlock whose index is the id above, with the same values (three and four
objects of the fixture primitives_2017: 78 values compared, 0 different, no pair of switches equal in all of them; saved
as 2018 and 2019 a ParamBlock2, scratch). Its types
and `0x0005`: ChamferBox 0 to 3 float, 4 to 9 int, `0x0005` 1; ChamferCyl 0 to 2, 9 and 10 float, 3 to 8 and 11 int,
`0x0005` 0; the empty `0x0004` on all but ChamferBox's 8 and 9 and ChamferCyl's 11. Local files (seen only in
files not committed): 94 of 111 ChamferBoxes (21 scenes) and 140 of 147 ChamferCyls (14 scenes) have the old block.

**Vertex positions** follow from the parameters; a scratch calculation gives the fixture's within 1e-5, both ways
(every vertex of 3ds Max has one of the rule's and the reverse):

- ChamferBox: the box less the fillet on every side, its flat faces divided by the segments, and around it quarter
  circles of the fillet's radius in fillet-segments equal angles, on the edges from top to side and, at every level,
  around the four upright edges. A fillet of 0 keeps all these vertices, on top of one another (FixtureCBoxSharp).
- ChamferCyl: the same quarter circle between the caps and the side, turned around Z over the sides; a slice runs
  from slice to counterclockwise to slice from over the sides, with a vertex on the axis at the caps and at every
  height segment's level (FixtureCCylSlice).
- A height below 0 mirrors the object in Z.
- **A ChamferBox's fillet too large is cut** in the mesh: f = min(fillet, half the smallest of length, width and height,
  less 0.005 file units), the parameter left as it is (FixtureCBoxLimit: a fillet of half the width; FixtureCBoxPast: 5
  at a height of 4). How a file comes to hold one: 3ds Max 2020 lowers the stored fillet to half of length or width when
  one of these is set, but not when the height is, so a height made smaller afterwards leaves it past the limit. 7 of
  the 111 local ChamferBoxes hold one, at 2.4 to 5.4 times the limit: 3 past their height's; 4 past their length's,
  which 3ds Max 2020 did not make here. 3ds Max gives a file patched to a fillet past half the length or width the mesh
  of the same rule (scratch).
- **A ChamferBox of 0.01 file units or less** on a side has a limit of 0 or below, whatever its fillet, and the mesh
  takes that f: FixtureCBoxThin, 0.008 high with a fillet of 0, has f -0.001. Its outer faces lie 0.001 farther out on
  every side and its fillets fold inwards. 27 scratch boxes thin in length, width, height or all of them, down to
  0.0005, follow the same rule: 26 within 1e-4, one U of 23.6533 is 1.3e-4 off.
- ChamferCyl's fillet stops at the radius and half the height: 3ds Max stores the cut value, whichever of the three is
  set. At that limit a cap or the side has no size left, its vertices on top of one another (FixtureCCylRound,
  FixtureCCylHalf).

**The mesh**: MaxDrop's of the 35 objects (8 of parametric_objects, 20 of chamfers, 7 of primitives_2017) have 3ds Max's
vertices and triangles in its order, its material IDs, smoothing groups, UVs and hidden edges
(`tests/unit/test_primitives_chamfer.py`); so have those of 84 ChamferBoxes and 122 ChamferCyls of scratch files (within
1e-4), 150 of them with parameters drawn at random. The two under a TurboSmooth have 3ds Max's polygons below it and its
smoothed counts (`chamfers.eval.jsonl`). f is the fillet of the mesh, h the height; top and bottom are those of the
object, the top at the pivot under a negative height:

- Both run from the top down: the top cap, the top fillet, the side, the bottom fillet, the bottom cap. Every face has
  material ID 1. A quad's split runs from its upper corner to the lower one of the next step around.
- ChamferBox, vertices: the top cap's grid by rows from the back (+Y) to the front, each from -X to +X; the rings of the
  fillet and the side, each from the back left corner counterclockwise seen from above, a quarter circle around the
  corner, then the side's segments; the bottom cap's grid by rows from the front to the back, each from +X to -X. A
  cap's grid ends where the fillet begins, so a corner of it and the ring beside it make a fan of triangles. Smoothing
  group 1 all over, 0 with Smooth off.
- ChamferCyl, vertices: the top cap's center, its rings from the inside out, the fillet and the side, the bottom cap's
  rings, its center; each ring from +X counterclockwise. Group 4, 0 with Smooth off. With one fillet segment and Smooth
  on the caps have group 4, both fillets 8 and the side 16: hard edges between them (FixtureCCylOne; 74 of the 147 local
  ones). A ChamferBox has no such case.
- With Slice each ring runs from slice to to slice from and has a vertex more, and each ring of the side is followed by
  its vertex on the axis. The two cut planes come after the other faces, at each step the one at slice from before the
  one at slice to: a fan from the side's top vertex on the axis over the outline of the top cap and fillet, the side's
  quads, a fan from the side's lowest vertex on the axis. Groups 1 (the plane at slice to) and 2 (at slice from), 0
  with Smooth off; material ID 1. The arc is a Cylinder's ("Slice and hemispheres" above); a whole turn keeps both cut
  planes (FixtureCCylWhole, FixtureCCylTurn).

**UVs** (channel 1, with mapping on). The faces of the caps and of both fillets are mapped flat, those of the side
around it:

| | Caps and fillets | Side |
|---|---|---|
| ChamferBox | U = x / width + 0.5; V = y / length + 0.5, at the bottom 0.5 - y / length | U = the way around the ring, along its chords from the back left corner, over (the ring's length + 4 f), the last vertex at 1; V = 1 at the top fillet to 0 at the bottom one |
| ChamferCyl | U = x / (2 radius) + 0.5, V = y / (2 radius) + 0.5, the bottom not mirrored | U = the angle around / 360 degrees, from slice to with Slice; V as ChamferBox |
| Real-World Map Size | the same without the division, from the corner of the outline (0 .. width, 0 .. 2 radius) | U = the way around the ring (ChamferCyl: the arc) with no division, V = the height above the bottom fillet |

- A cut plane's U is the distance from the axis / radius, its V z / h, but on the side's vertices on the axis z / (h - 2
  f): 3ds Max divides by another height there (FixtureCCyl17: 1.147 at z 19.5, h 22, f 2.5). In file units with
  Real-World Map Size, both without a division. z is the height above the object's bottom and h its size, also under a
  height below 0, where every other UV is that of the same height above 0 too (FixtureCCylSliceDown,
  FixtureCCylSliceDownReal).
- Where a slice's side has no height left (h = 2 f) 3ds Max's V on the axis is infinite (FixtureCCylHalfSlice, `null` in
  its sidecar); MaxDrop takes 0 where h - 2 f is below a millionth of h.
- The "+ 4 f" and the last vertex at 1 are 3ds Max's own, whatever the segments (FixtureCBoxSegs 3 x 2 with 2 fillet
  segments, FixtureCBoxFive 1 x 2 with 5). Under a limit below 0 (FixtureCBoxThin) f is negative there too, and the
  chords of the ring's corners, which run backward, count as negative.

**What MaxDrop does not build**, each a placeholder with a line in the report:

- A segment count below 1, sides below 3, a fillet below 0, a length, width, radius or height of 0, one but the height
  below 0. 3ds Max 2020 made a ChamferBox of height 0 in a scratch file, by the rule of a thin one; no fixture shows it.
- A ChamferCyl's fillet past its limit, which 3ds Max never stores (none of the 147 local ones). In a file patched to
  hold one 3ds Max cut it to the limit (3 scratch objects).

## Compound objects

MaxDrop builds a ProBoolean, as the result its file stores (maxdrop-0nh.21), and the older Boolean with Blender's
Boolean modifier ("In Blender" below); the newer Boolean is a placeholder. The fixture compounds_helpers (maxdrop-0nh.4)
holds five nodes of the older Boolean (and a sixth object of it as an operand, FixtureBoolNestedB), two ProBooleans and
one newer Boolean, with 3ds Max's result meshes (`compounds_helpers.mesh.jsonl`) and, per operand, its name, operation
and transform (`compounds_helpers.params.jsonl`): name and transform as the nodes had them before they were joined, the
operation read back from the object, but for a ProBoolean, whose interface gives the last one only: there the numbers
the script passed. A scratch script compared the rules below with the two sidecars: names and operations equal,
transforms within 3e-5. The local counts are of the 331 scenes of a census (seen only in files not committed).
Superclass `0x10`:

| Class (ClassId), its name in the file | Operands | Result mesh in the file | Local objects (scenes) |
|---|---|---|---|
| Boolean, MAXScript's Boolean2 `(0x51DB4F2F, 0x1C596B1A)` | two | no | 217 (13) |
| ProBoolean `(0x31CEA620, 0x2257F993)` | two or more | **yes** | 178 (13) |
| Boolean, MAXScript's Boolean3 `(0x7BC209AF, 0x01BBAC5F)` | one or more | no | 2 (1) |

The class directory names the first and the third alike: only the ClassID tells them apart. `boolObj` in 3ds Max 2020's
MAXScript still makes the first.

"No" was searched for: no vertex that only the result has (a corner of the cut) is anywhere in the file's objects, while
all of the two ProBooleans' are.

An operand is an object, with its modifiers (a derived object, as below a node) and possibly a compound object itself
(FixtureBoolNested: a Smooth on A, a Boolean as B), and no longer a node. **Its transform** into the compound's object
space is a stored matrix, then the operand's transform controller at frame 0: a point goes through the matrix first. The
matrix takes in the operand node's object offset (its pivot) and is about the identity without one. It is the identity
too for the operand whose node became the compound (the older Boolean's and ProBoolean's A), since the compound keeps
that node's offset; FixtureBoolNew was a node of its own, and its first operand's matrix has the offset. The matrix is a
container of `0x03E8` (12 `f32`, rows 1 to 4, row 4 the translation) and `0x03F2` (a `u32`, not read).

### The older Boolean

Reference slots: 0 and 1 the operands A and B, 2 and 3 their transform controllers, 4 an old ParamBlock. With no operand
B picked, slots 1 and 3 are empty (3 of the 217 local objects that are a node's, 55 more that are operands).

- ParamBlock index 0 is the operation, one less than MAXScript's `boolObj.getBoolOp`: 0 union, 1 intersection, 2 A less
  B, 3 B less A (FixtureBoolUnion, FixtureBoolIntersect, FixtureBoolSubtract, FixtureBoolReverse). 4 is the cut, whose
  type is index 1 (one less than MAXScript's `getBoolCutType`; seen in scratch files only). Local objects: 133 of 0 (2
  scenes), 2 of 1, 81 of 2 (10 scenes), 1 of 3, none of 4.
- `0x0130` holds B's matrix. A has none (its controller alone is the identity in all six).
- `0x0110` and `0x0120`: the operands' names.
- `0x0100`: flags. `0xC` as a script makes it; in scratch saves of one change each bit `0x4` is off and `0x2000` on when
  the operands are shown in place of the result, `0x4` off and `0x1000` on when the hidden operands are shown too, and
  `0x10` replaces `0x8` under another update mode. All local objects show the result (`0xC` or `0xE`).
- The 217 local nodes stand on 772 objects of the class, the others being operands: a Boolean is operand A of 442 and
  operand B of 164. Operand A's controller is the identity in all of them, and no operand's controller has a key.

`maxdrop/reader/compounds.py` reads this class (maxdrop-0nh.29): the operation, the operands with their controllers and
names, B's matrix and the flags' bit `0x4`. It does not read the cut's type, `0x03F2`, the other flags, `0x0140`,
`0x0142` and `0x0144`. `maxdrop/convert/scene/booleans.py` makes of it the operation in Blender's words and the
operands' meshes in the space of the outermost Boolean, its node's object offset applied; "B less A" is A taken from B.
It gives a reason instead for what no fixture shows or MaxDrop has no mesh of: a cut, an operation a controller holds,
no operand B, the operands shown, an operand A off the identity, a transform controller with more than one key or of a
class not read, more than 8 Booleans inside each other, more than 4096 operand objects in the scene, and an operand that
is a shape, of a class without a mesh here, damaged, or under a modifier MaxDrop does not evaluate (above a Boolean that
is an operand: any modifier). By these rules 25 of the 217 local nodes have a description. Of the others 112 have an
Edit Mesh above an operand that is a Boolean and 9 another modifier on an operand that is not evaluated, 37 no operand B
(34 of them on a Boolean that is an operand), 28 a shape as an operand, 6 more than 8 levels or a class without a mesh
here.

### ProBoolean

Reference slots: 2k the operand k, 2k + 1 its transform controller.

- `0x0160` = the number of operands n. The chunk ids then run on from `0x0161`: n names, n `u32`, n matrices. The
  meaning of the `u32` is not known: 10000, 10001 and 30000 in FixtureProSubtract, whose operands have the material FixtureGrey,
  FixtureRed and none, 10000 three times in FixtureProMixed, whose operands have none; 10000 for every operand of the
  local objects but one (10000, 10001).
- `0x0122`: n `i32`, the operation that joins operand k to what stands before it; the first is 0. 0 union, 1
  intersection, 2 subtraction (FixtureProSubtract: 0, 2, 2; FixtureProMixed: 0, 0, 1); 3 to 6 occur in scratch files
  only (MAXScript's `getBoolOp`, the same numbers). Every local object subtracts only: 160 with two operands, the others
  with three to nine.
- `0x0150` is **the result as 3ds Max last evaluated it**. It takes the place of an Editable Mesh's `0x08FE`
  ([Geometry](#geometry)) and holds the same chunks (`0x0914`, `0x0912`, the map channels), with no `0x08FE` inside: its
  vertices, faces, smoothing groups, material IDs and UVs are the sidecar's, in the same order (5e-6, the sidecar's
  rounding). The IDs refer to the node's material, a Multi/Sub-Object 3ds Max makes of the operands' materials
  (FixtureProSubtract: IDs 1 and 2); operands without a material leave ID 1 on every face, whatever their own IDs were
  (FixtureProMixed).
- `0x0130` = 2 x `i32`, the interval in ticks the result is valid for: `(0, 0)` in the fixture, forever in 99 local
  objects, `(0, 0)` in 74. An object saved before it was ever evaluated has the empty interval `(-2^31, -2^31)` and a
  mesh without vertices (scratch); 5 local objects have that interval and a mesh with vertices, which may be out of
  date.
- `0x0100`: flags; bit `0x4` is off when the operands are shown in place of the result (scratch). `0x74010C` in
  FixtureProSubtract and all local objects, `0x74008C` in FixtureProMixed.
- MaxDrop reads `0x0150` as an Editable Mesh's container when frame 0 is in the interval, both ends counted
  (`read_pro_boolean`). Else, and without a result or an interval of 8 bytes, the node is a placeholder with the line
  `compound: not built: the ProBoolean's stored result is not valid at frame 0`. Operands, operations, matrices and
  flags are not read. The local objects (counted by node): 173 built, the 5 with the empty interval placeholders, none
  refused as damaged. The 5 are instances of 2 objects, so the report has 2 lines, each on its object's first node, as
  for any mesh. No fixture has an invalid interval: `tests/unit/test_compounds.py` changes the eight bytes in memory.
  What the modifiers above make of such a mesh was not measured: a Smooth, Edit Mesh or Edit Poly is not applied, a
  TurboSmooth or MeshSmooth joins its triangles across their hidden edges as an Editable Mesh's.

### The newer Boolean

Reference slot 0 is a ParamBlock2: id 4 the operands, 5 the operation of each (0 union, 2 subtraction in FixtureBoolNew;
the first operand's is not used), 6 its option (0 none), 7 the operands' transform controllers. By the order of the
interface's enumeration 1 is intersection (not shown by the fixture; one local object has it). Per operand, in order,
the object has a `0x00D2` container with the name (`0x0064`) and a `0x0136` container with the matrix (`0x0082`).

### In Blender

A scratch script tried it first (maxdrop-0nh.4) for all compounds of the fixture but FixtureBoolNested, the ProBooleans
and the newer Boolean too: their operands, placed by these rules as Blender meshes with a chain of Boolean modifiers,
give 3ds Max's solid in Blender 4.2.23 and 5.2.0 with every solver, each vertex of 3ds Max's result within 2e-4 of one
of Blender's, the volumes within 6e-6 of their value. With three operands Blender may leave up to 4 vertices more.

`maxdrop/build/booleans.py` builds the older Boolean this way (maxdrop-0nh.30): the node's object has the mesh of the
operand it carries and one Boolean modifier per operation, the lowest of its stack; what acts on it is a mesh object of
its own, a child of the node's object without a transform (the places are in the meshes), hidden from viewport and
render. An operand that is a Boolean has modifiers and operand objects of its own.

- **The bound**, checked for the five older Booleans of compounds_helpers on every run of the fixture tests
  (`tests/blender/checks_booleans.py`): each vertex of 3ds Max's result has one of the evaluated mesh within 5e-4 units,
  the volume differs by less than 1e-4 of its value. Measured on Blender 4.2.23, 4.5.16 and 5.2.0: at most 7e-5 units
  and 9e-6, FixtureBoolNested too, which has 2 vertices more than 3ds Max's. Hiding the operands, or moving and turning
  the node, changes nothing; a render (a scratch script reading what Blender hands a render engine) gets the same solid,
  and no operand object.
- **The solver** is Exact, the only one all three versions have: Blender 4.2 has Fast and Exact, 4.5 Fast, Exact and
  Manifold, 5.2 Float, Exact and Manifold. On the fixture all of them stay in the bound. Of the 25 local nodes with a
  description, whose operands are closed meshes, Exact gives a closed solid for each on 5.2, and Float a mesh with open
  edges for 19 (two operands taken off one after the other).
- **Materials**: a face keeps the material of the operand it comes from. On the fixture, with a material per ID put on
  the nodes, the area of the faces of each ID is 3ds Max's within 1e-4 on the three versions. The modifier numbers a
  face by its slot in the mesh it comes from, so all meshes of one Boolean get the same slots; on Blender 5.2 it does
  not see a material that a slot links to the object, so nodes of one Boolean object with other materials get meshes of
  their own.
- **Modifiers above it**: those that become Blender modifiers go above the Boolean modifiers and act on Blender's faces,
  not 3ds Max's. A UVW Map and the modifiers MaxDrop evaluates into a mesh have none to be evaluated on: they are not
  applied, a line in the report names them. None of the 25 has another one than UVW Map.

### Loft

Seen only in files not committed: 183 objects in 10 local scenes, read with the reader. MAXScript cannot make one
(`Loft` is not creatable, and an object made through the SDK's .NET wrapper takes no path or shape), so nothing of 3ds
Max's own stands beside it. Class `(0x10B0, 0)`, superclass `0x10`; no mesh is stored in any of them:

- slots 0 to 7 the deformation curves (class Deform Curve), 8 the path, 9 and up the shapes, each a shape object with
  its modifiers: one shape in 155 objects, two in 10, four in 18.
- `0x08FF` = the number of the path and the shapes. `0x097E` = the number of places on the path, and as many `0x0988`:
  `0x03F2` in it looks like the place as a fraction of the path (0.07, 0.1, 0.5, 0.9, 0.93 in one Loft), `0x03E8` holds
  the number of the shape there (`0x03F2`, 1 = slot 9) and a matrix (`0x03ED`). `0x0974`: the path's matrix.
- `0x0A82` = 2 x `u32`, probably the steps of shape and path (0 to 60); 35 more ids with switches and numbers, not
  known.

## VRayPlane and Point

In MaxDrop (`convert/scene/helpers.py`, maxdrop-0nh.20) a VRayPlane is a finite square and a Point an empty drawn as its
parameters say. compounds_helpers has two VRayPlanes and six Points, their parameters in
`compounds_helpers.params.jsonl`; both classes keep one ParamBlock2 in reference slot 0, and the reader gives the
sidecar's values by id.

**VRayPlane** `(0x628140F6, 0x3BDB0E0C)`, superclass `0x10`, stores one parameter, 1 `IconText_on` (its icon's text),
and no size. 3ds Max gives it a mesh without vertices; its bounding box is the icon's. V-Ray draws **the XY plane of its
object (the node's transform with the object offset), without an end, seen from both sides**. Measured once
(maxdrop-0nh.4), V-Ray 5.2 under `3dsmaxbatch`, linear color mapping, gamma off, no GI, no image filter, 240 x 240
pixels, an orthographic camera looking down: the plane in the place of FixtureVRayPlane but at `[10, 20, 30]`, in a
white two-sided VRayLightMtl, over two red boxes with their tops at 20 and 45. The control is an ordinary Plane of 2000
x 2000 in the same place:

| | z of the plane over world x and y |
|---|---|
| measured, where the plane comes out of the boxes: the control and the VRayPlane | -1.337 x - 0.479 y + 66.82 |
| the object's XY plane | -1.332 x - 0.477 y + 66.84 |
| the node's XY plane | -0.285 x - 0.364 y + 40.13 |

The two pictures are equal in every pixel. From below it is seen as well, and in a view 1,732 wide it covers all that
lies below the camera. 33 local VRayPlanes (32 scenes; seen only in files not committed), all visible: 28 with the text
on, 3 off, 2 without the parameter.

The size of the square is MaxDrop's own rule, not V-Ray's: the file has none. The world box of every other mesh and curve
is projected onto the two axes of the object's plane; the square is centered on the middle of the two ranges and ten
times as wide as the larger one, at least 100 m and at most 100 km, in world meters whatever the node's scale; in a scene
without another mesh or curve it is centered on the object's origin, 100 m wide. Of the 33 local ones 28 come out at
100 m, the others between 159 m and 2.5 km. It is one quad with the first material ID, no smoothing group and no UVs.

**Point** `(0x2013, 0)`, superclass `0x50`: 0 `size` (file units), 1 `centermarker`, 2 `axistripod`, 3 `cross`, 4 `box`,
5 `constantscreensize`, 6 `drawontop`. By default the size is 20 and the cross alone is on; each fixture Point has one
switch off its default. 56 local Points (18 scenes; seen only in files not committed) all have the block: 40 with the
cross alone or with the box, 16 with the center marker alone; 16 of the 56 are hidden. A Blender empty has one shape, so
MaxDrop takes the box (Cube) before the axis tripod (Arrows) before anything else (Plain Axes, also for the center marker
and for no switch at all), `size` as the empty's display size and `drawontop` as In Front; `centermarker`, `cross` and
`constantscreensize` are not converted.

## Particle Flow

MaxDrop does not evaluate a flow and places nothing for its nodes: the import report counts them by class
(maxdrop-0nh.28). They are known by the rule below (**What marks them**), asked of the object at the bottom of the
node's stack; a node that has a child node (none seen) stays an empty, a placeholder, so the child keeps its place.
particle_flow (maxdrop-0nh.5) has the standard flow: a source with its Render operator and one event of six operators,
13 nodes in all. `particle_flow.params.jsonl` holds what 3ds Max answers about it.

**Every part of a flow is a scene node** with an object of its own, at the top level and with flags `0x0960` = `0x800`:
nothing but ParamBlock2s is owned by them. In the fixture all but the source sit at the origin.

| Object | ClassID | Superclass | Plug-in file |
|---|---|---|---|
| PF Source | `(0x50320C9A, 0)` | `0x10` | `particleshell.dlo` |
| PFEngine | `(0x74F93B01, 0x1EB34300)` | `0x50` | `particleengine.dlo` |
| ParticleGroup | `(0x74F93B02, 0x1EB34300)` | `0x10` | `particleengine.dlo` |
| Event | `(0x74F93B03, 0x1EB34300)` | `0x50` | `particleengine.dlo` |
| Particle View | `(0x74F93B07, 0x1EB34300)` | `0x50` | `particleview.dlo` |
| DisplayParticles, RenderParticles | `(0x74F93B02, 0x1EB34200)`, `(0x74F93B03, 0x1EB34200)` | `0x50` | `particleactions.dlo` |
| Birth, Position Icon, Speed | `(0x74F93B06, 0x1EB34200)`, `(0x74F93B07, 0x1EB34200)`, `(0x74F93B08, 0x1EB34200)` | `0x50` | `particleactions.dlo` |
| Rotation, ShapeStandard | `(0x74F93B09, 0x1EB34200)`, `(0x74F93B0B, 0x1EB34200)` | `0x50` | `particleactions.dlo` |

**What marks them** is the second part of the ClassID: `0x1EB34200` for an operator or a test, `0x1EB34300` for the
engine's own objects. The first part alone does not tell a class (`0x74F93B02`, `0x74F93B03` and `0x74F93B07` occur under
both). PF Source is outside the family. Asked by its own class list, with these plug-ins loaded, 3ds Max 2020 with V-Ray,
Corona and Arnold registers 95 node classes (superclass `0x50` or `0x10`) in the family, 90 under `0x1EB34200` and 5 under
`0x1EB34300`, and none that is not Particle Flow's. No fixture but particle_flow holds the family or one of these plug-in
files. The plug-in file is the weaker mark: Arnold's operator (Arnold Shape, `(0x84F93B17, 0x1EB34200)`) comes from
`arnoldinstanceshape.dlu`, and the files `particle*.dlo` also hold three node classes that are no part of a flow: the
helpers Particle Paint `(0x7D011C8F, 0x1F7F1891)` and mP World `(0x5EA08F70, 0x42DF8B7A)` (MassFX's world; the operator of
that name is in the family) and Particle Paint Cursor `(0x65C82335, 0x4FF26420)`. Objects that are not nodes (superclass
`0x200`) use `0x1EB34300` too, so the superclass counts.

**Who refers to whom**, by node (the lists in the order of the sidecar's):

- PF Source: ParamBlock2s in slots 0 to 7. Block 3 parameter 0 lists its own operators (the Render operator), block 4
  parameter 0 the events it starts.
- Event: ParamBlock2s in slots 0 to 2. Block 0 parameter 1 lists its operators in order.
- An operator: one ParamBlock2 in slot 0. The fixture's name no node.
- PFEngine, one per source: slot 0 the source, then the particle groups (`0x03E8` = their number), then per group the
  source or event it belongs to.
- ParticleGroup, one for the source's own list and one per event the source starts: slot 0 the source, slot 1 the source
  or event, then the operators of that list and, for an event, the source's. 3ds Max names the node itself,
  `<source>-><source or event>`, and does so again when it loads the file (a copy of the fixture saved with other names).
- Particle View, the node of the editor, made when it first opens: one ParamBlock2 in slot 0; in the fixture parameter 9
  names the source, parameter 10 the source, the event and all operators.

**The particles' mesh** belongs to the event's ParticleGroup, not to the source, and the file does not store it. 3ds Max
gives (`snapshotAsMesh`, 24 particles born from frame 0 to 30, half of them shown in a viewport, a pyramid each):

| Frame | Particles | PF Source | The source's group | The event's group |
|---|---|---|---|---|
| 0 | 1 | 0 | 0 | 4 vertices, 4 faces |
| 15 | 6 | 0 | 0 | 24, 24 |
| 30 | 12 | 0 | 0 | 48, 48 |

So an import of this file loses 4 vertices at frame 0 (the oracle's count); the summary properties do not count them.

Seen only in files not committed: 1,897 nodes in 19 of 331 local scenes, 24 classes, each in the family or a PF Source
and each from a `particle*.dlo`. Only 1 of the 19 holds a source that starts an event, and so a group that can hold
particles. In 2 more the source starts none: its one group is its own, without an operator. The other 16 hold events,
operators or Particle Views without a source: one has 198 Particle Views, each naming two Events in parameter 9. None is
hidden, grouped, a parent or a child, and nothing but Particle Flow's own objects refers to one; 3 have a material (a
source, two groups), one a modifier (a Particle View), and in two scenes a Force and a Spin are each instanced on two
nodes. Of the operators only 6 of the 21 Force objects name nodes that are not Particle Flow's (space warps, block
parameters 3 and 6). Flags `0x0960`: `0x800` on 826, `0x800800` on 696, `0x801000` on 304, `0x1000` on 71.

## VRayLight

VRayLight `(0x3C5575A1, 0x5FD602DF)`, superclass `0x30` (light), V-Ray 5.2 in 3ds Max 2020 (`convert/lights/`;
ids read through the SDK's .NET wrapper on a scratch scene, then the vray_lights fixture read back by the reader).
Reference 0 is a ParamBlock2 (block id 0), reference 2 the viewport icon object. Parameter ids, lengths in file
units:

| Id | Parameter |
|---|---|
| 0, 1 | on; type: 0 plane, 1 dome, 2 sphere, 3 mesh, 4 disc |
| 2, 3, 4 | size0, size1, size2: a plane's HALF length along its local X and half width along local Y (a V-Ray render of size0 10, size1 30 from below is 20 by 60); a disc's and a sphere's radius in size0 |
| 7, 8, 12 | color; multiplier; units (`normalizeColor`): 0 default (image), 1 lm, 2 lm/m²/sr, 3 W, 4 W/m²/sr |
| 9, 10 | double-sided; invisible |
| 18, 19 | texmap (a map reference), texmap on |
| 25, 26, 30 | affect diffuse, affect specular, affect reflections |
| 27 | dome spherical (`dome_spherical`; V-Ray 5.2's default on; off: the half above the dome's local XY plane) |
| 32 | cast shadows (`castShadows`, the light's own switch; default 1, also for a VRayLight MAXScript makes) |
| 34 | mesh source (`mesh_source`, a node reference) |
| 35 | flip normals (`mesh_flip`): a mesh light emits on the other side |
| 36 | directional (`lightDistribution`) |
| 38, 39 | color temperature (K); color mode: 0 color, 1 temperature |
| 43 | targeted (the node has a Look At controller and a Target, [Look At](#look-at)) |
| 49 | texture locked to the dome (`texmap_locktodome`; default 0) |
| 53, 54 | diffuse contribution, specular contribution |

In temperature mode V-Ray also stores its own color of that temperature in 7 (3500 K: 1.0, 0.584, 0.256); MaxDrop
takes the curve of the rules source instead (3500 K: 255, 192.5, 140.8 as an sRGB swatch). `on:false` given to the
MAXScript constructor does not stick (the fixture script sets it afterwards), and `targeted:true` there makes no
target.

**Shadows.** Parameter 32 off: the light casts no shadows (`Light.use_shadow` off; not stored: on). Read with a
VRayLight's block dumped before and after `baseObject.castShadows = false` (3dsmaxbatch, the .NET wrapper): 32 is
the only parameter that changes. MAXScript's `light.castShadows` is the node's Cast Shadows render flag, not this
switch. The vray_lights fixture's FixtureNoShadow has it off. A dome with it off is a line in the report: Blender's
World has no such switch.

**Power.** The rules source's watts (its `ocbaby_exsVrayLightWatts`): emitting area `a` = plane 2 size0 × 2 size1,
disc π size0², sphere 4π size0² (m², doubled for a double-sided plane or disc); 1 lm: `m / 683`, 2 lm/m²/sr:
`π m a / 683`, 3 W: `m`, 4 W/m²/sr: `π m a`, default: `m a · 1500 / 683`. Compared with V-Ray 5.2 renders (below),
one change: in lm/m²/sr and W/m²/sr V-Ray lights a disc as if `a` were (2 size0)², 4/π more than its area; in the
default units it does not. Blender's area light shines on one side: a double-sided plane or disc gets half.

**A scaled node.** V-Ray grows the emitting area with the node's scale; in the units that follow the area (default,
lm/m²/sr, W/m²/sr) the flux grows with it, in lm and W it does not. Measured on lights scaled 2, 1.5, 1 (the scratch
scene below): plane and disc 3 × the unscaled flux (X × Y scale). A sphere takes its X scale alone and stays round
(a W/m²/sr sphere above a white floor: 4 × at (2, 2, 2) and (2, 1.5, 1), 1 × at (1, 2, 1), (1, 1, 2) and
(1, 2, 3); seen by the camera, twice as wide at (2, 1, 1), half at (0.5, 1, 1), unchanged at (1, 3, 1)): radius
size0 × X scale, area × X². Blender scales an area light's size with its object and keeps its power, so the power
takes that factor (`area_scale`), and instances of one light with different scales get a light each. Blender's
point light keeps its radius whatever its object's scale (Blender 4.2.23, 4.5.16 and 5.2: a camera-visible light in
Cycles 0.48 m across at every scale, EEVEE's penumbra unchanged), so a sphere's radius takes the X scale, in every
units mode (its key holds X² there too). The vray_lights fixture's FixtureDiscScaled and the vray_dome fixture's
FixtureSphereWide (2, 1, 1, in W: radius twice, flux the same) and FixtureSphereTall (1, 1, 2.5: as unscaled) are
such nodes.

**Mesh light → emissive mesh.** The light's mesh object is its reference 1 when that holds one, else the object of
the node parameter 34 names. V-Ray's Pick mesh with "Replace mesh with light" on (picked in V-Ray's panel in 3ds Max
2020) deletes the picked node, gives the light node its transform, leaves parameter 34 empty and keeps the node's
object in the light's reference 1 (the base object itself, or its DerivedObject when it has modifiers); a
`mesh_source` set by a script leaves reference 1 empty, and `refs.replaceReference` of reference 1 writes the
first structure (the vray_mesh_light fixture's FixtureEmitterOwn). Measured (V-Ray 5.2, the calibration below with
a mesh light 1 m above the floor, its mesh a Plane 200 × 200 mm far away):

- V-Ray emits the mesh object's mesh in its **object space**, placed at the light node's object transform: the
  footprint follows the light's position, turn and object offset; the source node's position, turn, scale and
  object offset do not matter; a later change of the mesh shows; with the node deleted (parameter 34 empty) it emits
  nothing.
- One side, along the faces' normals (turned away: 0); Flip normals (35) the other side; the camera sees the back
  black, and an invisible one not at all. Double-sided: both sides, each with half the radiance in W (0.0715
  against 0.143).
- The flux of the units mode spread over the **object-space** area `a` of the mesh as a Lambertian emitter (flux = π
  L a): W 1 0.143013 (a plane VRayLight of 1 W and the same size: 0.142992), lm 683 the same (683 lm/W, not the
  dome's 671.8), default 1 0.0125633 (m a 1500 / 683 W), W/m²/sr 1 0.0179715 (π m a); the light node scaled (2, 2,
  1) gives 4 × the floor of a 400 × 400 mesh in W too: the node's scale does not change the radiance. A Shell on the
  mesh (5 mm) halves it in W: the area is the evaluated mesh's.
- Seen by the camera (W 1): 11.3833 = the radiance (1 / (π 0.04)) × π 683 / 1500.
- A visible mesh light shadows other lights (multiplier 1e-6 between a large plane light and the floor: 1.56
  against 2.73); an invisible one, or one that is off, does not.

So the radiance is: default m 1500 / (683 π), lm/m²/sr m / 683, W/m²/sr m, W m / (π a), lm m / (683 π a), with `a`
doubled for a double-sided one in W and lm. MaxDrop makes the mesh object's base mesh (Editable Mesh, Editable Poly,
ProBoolean, a primitive it builds) in object space with the light node's offset, the light node a mesh object of it,
and an Emission of that radiance × Light Strength (Cycles renders an Emission of strength S as S): one side through a Mix
by Geometry Backfacing with a black Emission (flipped for 35), both sides when double-sided; invisible: camera and
shadow off. The `calib_*` scenes of the calibration (W, default, lm, double-sided, flipped, seen by the camera)
imported and rendered in Cycles (Blender 5.2, 512 samples, the floor a Diffuse BSDF of 1.0, Light Strength 1.43):
V-Ray / Cycles 1.0003 to 1.0004. The modifiers of the mesh are those of any mesh (maxdrop-em3.162): a shape under
an Extrude right above it is extruded; its UVW Maps are left out (an emitter has no texture); the TurboSmooth,
MeshSmooth, Shell and Symmetry above it become Blender modifiers on the emitter (with the light node's offset), and
in W and lm the radiance is spread over the mesh under them: build.emitters measures a copy of the emitter object
(shown, a Subdivision Surface at its render levels within the viewport budget) and scales the object-space area by
the evaluated over the unmodified area. The 30 × 10 mm plane under a 2 mm Shell of the vray_mesh_light fixture
(FixtureEmitterOwn) emits over 2 × 300 + 80 × 2 = 760 mm² (Blender's Solidify), as the 5 mm Shell above (0.143 →
0.0679 in W: 0.04 / 0.084 m²) says V-Ray does. Not measured against V-Ray: a TurboSmooth or Symmetry under a mesh
light (Blender's evaluated area is taken). Any other modifier is left out (a line in the report: the mesh below it
emits); no mesh object, or a class MaxDrop does not build, is an empty with a line in the report. A mirrored light node follows the rules of every mesh (an offset with a negative determinant
reverses the loops, a mirrored node is left to Blender), so the lit side is the mesh's front as Blender sees it: not
measured against V-Ray.

**Dome light → World.** The first dome node that is on becomes the scene's World (a new World, assigned to the
scene; the one before is kept, with a fake user when it has no other, and the report says so; in an import of
several files the first file's dome); another dome node, an instance of it too, or one that is off is a line in the
report; dome nodes stay empties (not placeholders). A World that cannot be built is a line in the report, the scene
is imported all the same. Measured in V-Ray 5.2 (scratch scenes): a white
floor under a white dome of multiplier 1 renders 1.00018 in the default units, 0.00213024 in lm and lm/m²/sr, 1.43109
in W and W/m²/sr (a dome has no area: the flux and the radiance units agree); Cycles renders a white floor under a
white World of strength S at S (1.00002 for 1). So the World's strength is the multiplier × 1500 / (683 π), ×
1 / 671.8 (0.00213024 / 1.43109) or × 1 in the three pairs, times Light Strength: in the default units 0.9995 of
V-Ray's at 1.43. A texture replaces the color (a dome color 255, 64, 64 leaves a white texel white) and takes the
same multiplier and units. With spherical off only the half above the dome's local XY plane shines (a downward-facing
white plane gets 0; the camera sees 0 below; turned 180° about X the lower half shines; the position does not
matter): a Math node masks the strength by the local Z of the direction. Invisible: World camera rays off (Cycles'
`cycles_visibility`), or the environment's background when it is not black ([The World MaxDrop
makes](#the-world-maxdrop-makes)); affect diffuse / specular / reflections as a light's.

The texture: a VRayBitmap in spherical mapping (`mapType` 2; block 0: 3 horizontal rotation, 4 vertical rotation, 36
axial rotation, in radians; 5 horizontal flip, 6 vertical flip, 26 ground projection, read from a probe scene) gives u = 0.5 + φ / 2π + h / 360 (φ = atan2(y, x) of the direction in the texture's frame, h the horizontal
rotation in degrees) and v up the image; a Bitmap in spherical environment mapping (UVGen `0x9005` 1, `0x9009` 1, see
[Materials and maps](#materials-and-maps)) u = 0.75 + φ / 2π − its U offset, as a VRayBitmap of h = 90 (the offset:
maxdrop-zuw.4.26); a VRayBitmap's own coordinates V-Ray ignores in this mapping.
Lock to dome 0: the world's frame; 1: the dome
node's rotation (turned 90° about Z, the texture turns with it). Measured with a self-authored image of eight
colored blocks seen through cameras at ±X, ±Y and ±20° elevation. Blender's Environment Texture runs the other way
round (u = 0.5 − φ / 2π): the direction (Texture Coordinate Generated) goes through a Mapping node of scale
(1, −1, 1) and rotation Rz(−h) F T F (F the mirror in Y, T the axis conversion and lock turn into the texture's
frame). The vray_dome fixture (h 30, locked, its node turned 90° about Z, a hemisphere) and a tilted copy imported
with Y up give the same texels as V-Ray's renders. Other projections are drawn as spherical. A CoronaBitmap on a
dome is too, with a line in the report: V-Ray 5.2 does not project it (a camera at the dome's center sees one flat
color in every direction, for every `enviroMapping`, a U offset and a filtering blur of 0.01: 0.5 grey with the
eight-block image, its mean; W angle 30°: 0.65, 0.41, 0.41). The vertical and axial
rotation, the flips, the ground projection, an Output other than its amount, crop or placement and a Bitmap's V offset,
tiling, mirror or angle are left out (a line each);
a root other than an image map or a file not found leaves the World its color
(a line).

**Calibration of Light Strength (1.43).** A scratch scene (not committed): a white Lambert floor (VRayMtl diffuse
255, no reflection; in Blender a Diffuse BSDF of 1.0), an invisible VRayLight 1 m above it, plane, disc and sphere
of 100 mm size0 in each of the five units modes, each rendered alone through an orthographic camera looking down at
the floor below it, V-Ray 5.2 with color mapping linear, gamma 1, no clamp, no GI, 3ds Max's gamma off, into a float
bitmap, and the same `.max` imported by MaxDrop (Light Strength 1) and rendered in Cycles (512 samples, Standard view
transform): the mean of the 8 × 8 pixels at the center, V-Ray / Cycles, is 1.4313 to 1.4319 for every plane and disc
in every units mode (with the disc rule above; 1.822 without it in lm/m²/sr and W/m²/sr) and 1.4456 for the spheres.
The vray_lights fixture's own lights the same way, 0.05 to 0.09 m above the floor: 1.430 to 1.433 for its planes and
discs, 1.448 and 1.470 for its two small spheres. The default Light Strength is 1.43. Cycles ignores a light's
diffuse and specular factors (EEVEE uses them): the fixture's disc with diffuse contribution 0.5 is half as bright in
V-Ray as in Cycles.

**Directional, measured** (maxdrop-o53.2.8; 3dsmaxbatch, V-Ray 5.2; Blender 4.2.23, 4.5.16 and 5.2 headless).
Parameter 36 (`lightDistribution`, 0 to 1) narrows a plane's or a disc's emission around its normal; Blender's area
light has `spread` (0 to 180°, in the Cycles light panel). Setup: the calibration floor above in millimeters (white
VRayMtl 20 m square, V-Ray linear color mapping, gamma 1, clamp off, no GI, no default lights, 3ds Max's gamma off;
image filter off, bucket sampler of fine subdivs 32 and threshold 0.002, local subdivs on); an invisible VRayLight
1 m above the floor shining down, in W, multiplier 10, subdivs 64: a plane of size0 = size1 = 100 (200 × 200 mm) and
a disc of size0 100; a Freecamera of identity rotation 0.5 m above the floor, FOV 2 · atan(2.2) (131.1°), a 440 ×
440 float bitmap (5 mm per pixel; a self-lit marker at +X 1000 mm checked the mapping); the mean of the 8 × 8 pixels
centered 0, 270, 575 and 1000 mm from the point below the light, 0°, 15.1°, 29.9° and 45° seen from the light (along
+X, −X, +Y and −Y: the four agree within 0.2 %). The flux: a second Freecamera 2 m above the floor, FOV 2 · atan(4.5),
180 × 180 (100 mm per pixel, ± 9 m, where a Lambertian emitter puts 99.0 % of its flux), the sum of its pixels.
Blender: the directional-0 scenes imported by MaxDrop (Light Strength 1: an area light 0.2 m square or a 0.2 m disc)
with the floor a Diffuse BSDF of 1.0, cameras of the same placement, Cycles 512 samples, no denoising, no bounces,
Standard view transform; spread set on the imported light. At directional 0 and spread 180° V-Ray / Cycles is 1.4298
(plane), 1.4305 (disc) on-axis and 1.4297 in flux (the calibration's orthographic camera: 1.431).

V-Ray (the plane; the disc's profile within 0.01 of it):

| Directional | On-axis / directional 0 (plane, disc) | 15°, 30°, 45° / on-axis | Flux / directional 0 |
|---|---|---|---|
| 0 | 1.00, 1.00 | 0.872, 0.571, 0.2544 | 1.000 |
| 0.25 | 1.99, 1.99 | 0.843, 0.497, 0.1811 | 1.344 |
| 0.35 | 2.73, 2.74 | 0.822, 0.448, 0.1404 | 1.479 |
| 0.5 | 4.76, 4.77 | 0.767, 0.338, 0.0697 | 1.673 |
| 0.6 | 7.49, 7.53 | 0.699, 0.230, 0.0268 | 1.788 |
| 0.75 | 18.75, 19.03 | 0.475, 0.046, 0.0005 | 1.925 |
| 0.9 | 85.40, 92.88 | 0.040, 0, 0 | 2.004 |
| 0.95 | 149.69, 182.71 | 0.0001, 0, 0 | 2.012 |
| 0.99 | 159.31, 202.09 | 0, 0, 0 | 2.021 |
| 1 | 159.33, 202.10 | 0, 0, 0 | 2.021 |

V-Ray does not keep the flux: it grows with directional to twice the Lambertian one (the frame misses 1.0 % at
directional 0), and directional 1 is a beam straight down (on-axis 159 and 202 × directional 0; a beam of twice the
flux over the light's area gives π / area × 2: 157 and 200). Its profile is close to cos^n θ (n 1.9, 4.6 and 18.6 at
0.25, 0.5 and 0.75, from the 30° point); from directional 0.9 on nothing reaches 30°. The plane in the default
units at directional 0.5 and 0.9: on-axis 4.755 and 85.36 × its directional 0, its profile within 0.001 of the W
plane's, so the factor below serves both units families.

Cycles (the plane; the disc's profile within 0.02 of it; spread 0° is a beam straight down):

| Spread | On-axis / spread 180° (plane, disc) | 15°, 30°, 45° / on-axis | Flux / spread 180° |
|---|---|---|---|
| 180° | 1.00, 1.00 | 0.872, 0.571, 0.2543 | 1.000 |
| 150° | 1.51, 1.51 | 0.825, 0.494, 0.1905 | 1.010 |
| 120° | 2.42, 2.43 | 0.769, 0.400, 0.1133 | 1.010 |
| 105° | 3.17, 3.19 | 0.733, 0.341, 0.0640 | 1.010 |
| 90° | 4.30, 4.34 | 0.687, 0.265, 0.0077 | 1.010 |
| 60° | 9.30, 9.48 | 0.530, 0.032, 0 | 1.010 |
| 40° | 19.23, 19.87 | 0.278, 0, 0 | 1.009 |
| 20° | 55.13, 60.47 | 0.002, 0, 0 | 1.018 |
| 10° | 79.61, 100.83 | 0, 0, 0 | 1.020 |
| 0° | 79.63, 101.05 | 0, 0, 0 | 1.013 |

Cycles keeps the total power when the spread narrows (the flux stays within 1 % down to 40°, spread 180° losing 1.0 % outside the
frame; below 40° a beam a few wide-frame pixels across, within 2.7 %), so the on-axis intensity rises; nothing reaches past half the spread from the normal (a hard edge, softened
only by the light's size). Blender 4.2.23 and 4.5.16 render the same values as 5.2 (the plane at spread 180°, 106.9° and
23.04°: within 0.001 %). EEVEE ignores spread: for the plane on 4.2.23, 4.5.16 and 5.2 the four points are the same at spread 180°, 90°
and 20° (0.9799 on-axis on 5.2 and 4.5.16, 0.9792 on 4.2.23).

The rule: spread = 180° · (1 − d^1.3) and the light's power × (1 + d^0.85), d the directional; directional 0 gives
spread 180° and factor 1 (the import as it is), directional 1 spread 0° (settable: the property's hard minimum is 0 on all three versions) and factor 2. Per
directional, the spread
whose normalized profile (every 20 mm from 0 to 1000 mm) is closest to V-Ray's in least squares, interpolated in a
Cycles sweep of 27 spreads (151.3°, 106.7°, 56.6° and 23.5° at 0.25, 0.5, 0.75 and 0.9), and the factor that gives
V-Ray's on-axis value there (1.345, 1.548, 1.778, 1.906; the plane); the two exponents chosen from a grid by the
worst residual against those, and Cycles renders at the rule's spreads check it (the plane; on-axis also the disc):

| Directional | Spread | Factor | On-axis: rule / V-Ray − 1 (plane, disc) | 15°, 30°, 45°: (rule − V-Ray) / V-Ray's on-axis |
|---|---|---|---|---|
| 0.25 | 150.31° | 1.308 | −1.5 %, −1.3 % | −0.030, −0.010, +0.007 |
| 0.35 | 134.02° | 1.410 | −1.0 %, −0.7 % | −0.033, −0.006, +0.010 |
| 0.5 | 106.9° | 1.555 | −0.1 %, +0.3 % | −0.031, +0.011, +0.001 |
| 0.6 | 87.34° | 1.648 | +0.2 %, +0.8 % | −0.020, +0.020, −0.024 |
| 0.75 | 56.16° | 1.783 | −0.1 %, +0.5 % | +0.022, −0.034, 0 |
| 0.9 | 23.04° | 1.914 | +2.9 %, +1.8 % | −0.024, 0, 0 |
| 0.95 | 11.61° | 1.957 | +3.2 %, +5.7 % | 0, 0, 0 |
| 0.99 | 2.34° | 1.991 | −0.4 %, −0.4 % | 0, 0, 0 |
| 1 | 0° | 2.000 | 0, 0 | 0, 0, 0 |

On-axis and 45° within 5 % at directional 0, 0.5 (45°: +1.5 %) and 0.9 (45°: 0 in both); on-axis within 3.2 % up
to 0.95 for the plane (the disc +5.7 % at 0.95). Where it cannot: the shapes differ, V-Ray's soft tail against
Cycles' hard edge, so a side point is off by up to 0.035 of the on-axis value (relative: −4 % at 15° for 0.5; at 45°
for 0.6 Cycles has a tenth of V-Ray's 2.7 % of the on-axis value, at 30° for 0.75 a quarter of its 4.6 %; at 15° for
0.9, 1.6 % against 4.0 % of the on-axis value). Other sizes, the plane at directional 0.5, 0.75
and 0.9: 50 × 50 mm on-axis +2.9 %, +5.4 %, +3.4 %, 1 × 1 m −1.9 %, −0.3 %, −3.5 %, the side points within 0.04 of
the on-axis value. MaxDrop imports a plane's or disc's directional by this rule (convert.lights.directional_spread,
maxdrop-o53.3.6; directional above 1 taken as 1); EEVEE renders such a light with the factor and without the
narrowing (a line in the report). Not measured: a double-sided plane or disc, the lm, lm/m²/sr and W/m²/sr
units, other distances than 1 m, and the directional values between those of the tables.

## Standard and photometric lights

`convert/lights/`, 3ds Max 2020 + V-Ray 5.2; ids read through the SDK's .NET wrapper (ParamBlock2 descriptors) and
by changing one setting at a time on scratch scenes, then the lights_standard and lights_photometric fixtures read
back by the reader. All superclass `0x30`; every one shines along its local -Z.

**Standard lights.** Omni `(0x1011, 0)`, Target Spot `(0x1012, 0)`, Free Direct `(0x1013, 0)`, Free Spot `(0x1014,
0)`, Target Direct `(0x1015, 0)`. Reference 0 is an old ParamBlock, by index (colors 0..1): Omni 0 color, 1
multiplier, 2 contrast, 3 soften diffuse edge, 4 to 7 near and far attenuation start and end, 8 decay start; Spot
and Direct 0 color, 1 multiplier, 2, 3 the same, 4 hotspot, 5 falloff (a Spot's in degrees, a Direct's a radius in
world units), 6 aspect, 7 to 10 attenuation, 11 decay start. Reference 3 is the shadow generator, 4 an old
ParamBlock of shadow settings (color, density, ...; not the switch). The light object's own chunks:

| Chunk | Meaning |
|---|---|
| `0x2580` u16 | on |
| `0x2570` u16 | shadows on (1) or off (0); written in both states (absent: on, as MaxDrop read every light before) |
| `0x25D0` u16 | decay: 0 none, 1 inverse, 2 inverse square (absent: none) |
| `0x2573` u16 | cone shape (Spot, Direct): 1 circle, 0 rectangle |
| `0x2575` (empty) | overshoot |
| `0x25B0`, `0x25B1` (empty) | affect diffuse off, affect specular off |
| `0x2600` (empty) | ambient only |

**Photometric lights.** One class per shape (MAXScript's `type` changes the class): Free Light (point)
`(0x32375FCC, 0x0B025CF0)`, Free Line `(0x78207401, 0x357F1D58)`, Free Rectangle `(0x36507D92, 0x105A1A47)`, Free
Disc `(0x5BCC6D42, 0x0C4F430E)`, Free Sphere `(0x7CA93582, 0x1ABB6B32)`, Free Cylinder `(0x46F634E3, 0x0A327AAF)`;
Target Light (point) `(0x658D4F97, 0x72CD4259)`, Target Line `(0x45076885, 0x40791449)`, Target Rectangle
`(0x71794F9D, 0x70AE52F2)`, Target Disc `(0x38732348, 0x201758B3)`, Target Sphere `(0x33FC7AE9, 0x54433DC5)`,
Target Cylinder `(0x7C8B5B10, 0x4BD33E86)`. ParamBlock2s by block id (references 0, 1, 2, 3, 5; 4 is the shadow
generator):

| Block | Parameters |
|---|---|
| 0 | 1 distribution (0 isotropic, 1 spotlight, 2 uniform diffuse, 3 photometric web), 2 on, 3 cast shadows, 5 filter color, 6 intensity (always cd, whatever the units the panel shows: 2000 lm is stored as 159.15), 8 Kelvin, 10 use Kelvin, 13 intensity at (lux distance), 14 units shown, 18 use dimmer, 19 dimmer (%), 21 use far attenuation, 23 / 24 far start / end |
| 1 | shadows (atmosphere, color, ...) |
| 2 | 0 hotspot, 1 falloff (degrees) |
| 3 | 0 web file (an asset of type `Photometric`), 1 to 3 its X, Y, Z rotation |
| 4 | 4 affect diffuse, 5 affect specular, 6 ambient only, 11 length (a line and a rectangle along local Y, a cylinder), 12 width (a rectangle, along local X), 13 radius (disc, sphere, cylinder) |

Parameters 3ds Max lists and the file does not hold (every photometric light of lights_photometric, maxdrop-zuw.4.1):
block 0's 4 `rgb` (3ds Max answers white, also with a Kelvin temperature), block 4's 14 to 16 (a sphere's radius, a
cylinder's radius and length: it answers 0; the sizes are 11 to 13).

The lamp color without Kelvin is a preset MAXScript does not reach and the fixtures do not store: white is taken.
MAXScript's `light.castShadows` is the **node's** Cast Shadows render flag (the node's `0x099C`, bit `0x200`), not the
light's switch, which is `light.baseObject.castShadows` (saves of one change each, maxdiff); a standard or photometric
light MAXScript makes has its shadows off, the two scenes of the corpus have them on.
3ds Max 2020 refuses a spotlight distribution on a cylinder.

**VRaySun** `(0x732C0383, 0x7D993776)`, block 0: 0 enabled, 1 turbidity, 2 intensity multiplier, 3 size multiplier, 5
ozone, 9 invisible, 12 sky model, 14 / 19 affect diffuse / its contribution, 15 / 20 affect specular / its contribution,
17 filter color, 18 color mode (0 filter, 1 direct, 2 override); no shadow switch in V-Ray 5.2 (16
`cast_atmospheric_shadows` only); its exclude or include list: [A sun's exclude list](#a-suns-exclude-list). A targeted
VRaySun is a Look At node. **VRayIES** `(0x2EAF2F07, 0x7EC44F31)`, block 0:
0 enabled, 1 IES file (an asset of type `Photometric`), 7 color temperature, 8 color, 9 color mode (1 temperature), 10
power, 11 targeted, 14 / 30 affect diffuse / contribution, 15 / 31 affect specular / contribution, 17 / 18 / 19
`rotation_X` / `_Y` / `_Z` (floats in degrees, not angles in radians: "VRayIES rotation, measured"), 32 intensity type
(0 lm, 1 cd), 34 override intensity. 10 is lumens in both units of the override (the panel converts a cd value with
the IES file: an isotropic 100 cd file rated 500 lm stores 100 cd as 500; the photometric fixture, whose file does
not exist, stored its 300 cd as 300); 33 (`intensity_value`) is stored stale (0). 4 cast shadows; 5 use light shape
(0 no, 1 for shadows only, 2 for illumination and shadows), 21 override shape (off: the IES file's shape), 22 shape, 23 height, 24 width, 25 length, 26 diameter
(world units), 35 `shape_actual` (-1 without a file). The shapes, in the order of the panel's list (the stored value),
with the sizes the panel enables (H W L D): 0 point; 1 rectangle H W L; 2 circle D; 3 sphere D; 4 vertical cylinder H D;
5 / 6 horizontal cylinder along the length / width L D / W D; 7 / 8 ellipse, 9 / 10 ellipsoid (length / width), 11
elliptic cylinder, 12 / 13 horizontal elliptic cylinder (length / width) H W L; 14 vertical circle W; 15 vertical
ellipse H W; 16 cuboid H W L. MaxDrop gives the spot the radius of half the largest of those sizes when the shape is
used and overridden (a sphere's exactly, another shape a line in the report). A VRayIES's reference 1 is a Target Light
object of its own (no node). **Skylight** `(0x7BF61478, 0x522E4705)`: [Environment](#environment). **VRaySky** `(0x48480B4E, 0x62FF5A90)`
(superclass Texmap): the environment map is RenderEnvironment's reference 5 (the lights_standard fixture).

**Skylight**, block 0 (environment_sky, three Skylights; its reference 0 the block, 2 the sky color map, 1 empty): 0
color, 1 sky color map amount (percent), 2 sky color map (a map the Skylight holds itself: `0x0013` lists it at owner
slot 2 in every Skylight, also without a map), 3 sky color map on, 4 rays per sample, 7 sky mode (1 sky color, the
default; 0 use scene environment), 10 multiplier, 11 ray bias, 12 cast shadows (the light's own switch,
`baseObject.castShadows`), 13 on. `owner_slots.py` keeps the map at owner slot 2 for a file without `0x0013`
(maxdrop-zuw.2); environment_owner's Skylight holds a Bitmap there (fixture_sky.png, spherical environment
mapping). What it lights: [The World MaxDrop makes](#the-world-maxdrop-makes).

**Power, measured.** The calibration scene of [VRayLight](#vraylight) (a white VRayMtl floor, one light 1 m above it
pointing down, V-Ray linear, gamma off, no GI, the mean of the 8 × 8 center pixels): V-Ray's pixel is the floor's
illuminance in lx / 1500 for every class: a 1 W VRayLight sphere 0.0362 (683 / 4π lx); a Free Light of 1000 cd,
isotropic, spotlight or uniform diffuse, 0.667; a Free Rectangle 100 × 100 mm of 1000 cd 0.651; a VRayIES of 1000
lm with an isotropic IES file 0.0531; an Omni, a Free Spot and a Direct of multiplier 1, color white, without decay
1.0 (the same at any distance; the color multiplies: the 180 grey that MAXScript's `Omnilight`, `Freespot` and
`Directionallight` give a new light, in batch and in an interactive session alike, renders 0.705 = 180 / 255, what
maxdrop-o53.2.2's probes measured),
an Omni with inverse-square decay from 1 m 1.0, from 0.5 m 0.25, with inverse decay from 0.5 m
0.5; a VRaySun of multiplier 1 at the zenith 68.5 (102.7 klx). Cycles (Blender 5.2, a Diffuse BSDF of 1.0): a
point or spot light of 1 W at 1 m 0.02526 (1 / 4π², which is 0.02533: 0.02526 is the pixel this scene rendered; the
setup of "The IES Texture node in Blender, measured" below renders 0.02533), a disk area light of 1 W 0.1010 (1 / π²
on its axis), a sun of strength 1 0.3176 (1 / π). So Light Strength 1.43 is π · 683 / 1500 (1.4305), and with it
these powers render as bright as V-Ray:

- a point or spot light of on-axis intensity I cd: 4π I / 683 W (the rules source's for photometric lights); a
  uniform diffuse one: π I / 683 W on an area light;
- a standard Omni or Spot of multiplier m: I = 1500 m d², d the decay start with inverse-square decay (exact past
  it) or inverse decay (exact at it), 1 m without decay;
- a standard Direct: a sun of 1500 m / 683 W/m²; a VRaySun of multiplier m: m times the sun of its
  height, 150.4 W/m² at the zenith ([Daylight, measured](#daylight-measured));
- a VRayIES: its lumens / 683 W, on a spot of 170° and hotspot 100° (the rules source's wide spot), as a
  photometric web.

**Power and the exposure control, measured** (maxdrop-o53.2.9; 3dsmaxbatch, the same scene, a Target camera 0.9 m
up with FOV 60°, a 64 × 64 float bitmap; a new scene, in batch or in an interactive session, has no exposure
control). The RenderEnvironment's exposure control, a reset scene and a fresh control and light per render, at
physical scale 1500 and 3000; a white Omni of multiplier 1 at 1 m, a Free Light of 1000 cd, a 1 W VRayLight
sphere and a self-lit plane (VRayMtl self-illumination 255):

| Exposure control | Omni | Free Light | Sphere | Self-lit |
|---|---|---|---|---|
| none; Linear, Automatic, Physical Camera or V-Ray's inactive; Linear or Automatic at 1500 | 0.9986 | 0.6639 | 0.03608 | 1.0 |
| Linear or Automatic at 3000 | 0.9986 | 0.3319 | 0.01804 | 1.0 |
| Logarithmic at 1500, active or not, and at 3000 inactive | 0.8459 | 0.7999 | 0.2091 | 0.8460 |
| Logarithmic at 3000 | 0.8971 | 0.7999 | 0.2091 | 0.8972 |
| Physical Camera (its defaults: global EV 6) at 1500 | 8.2147 | 5.4610 | 0.2969 | 8.2264 |
| Physical Camera at 3000 | 16.429 | 10.922 | 0.2969 | 16.453 |
| V-Ray's (its defaults; the red channel) | 0.03559 | 0.02366 | 0.001286 | 0.03564 |

So the 1500 of V-Ray's lx / 1500 is the physical scale P of an active Linear or Automatic control: a Free Light and
a VRayLight render lx / P, a standard light and a self-lit material keep their pixel, and a white standard light of
multiplier m stands for P · m cd (Omni / Free Light 1.504 at 1500, 3.008 at 3000). An active Physical Camera
control exposes the image (its 1500 row, about 8.23 times the unexposed pixel) and P multiplies that row by P / 1500,
except the VRayLight's pixel, which stays at its 1500 value (Omni / Free Light 1.504 at both); Logarithmic tone-maps
(not linear) and its active switch does not stop it. Pseudo Color shows false colors when active (not a row) and
nothing when inactive. 3ds Max gamma 2.2 changes nothing here (Omni 180 grey 0.7049, white
0.9986). MaxDrop's light rules are those of a scene without one; the control is the cameras' exposure. By setting and camera:
[Exposure control, measured](#exposure-control-measured).

**VRayIES power, measured** (the same scene, an isotropic LM-63 file of 100 cd, whose flux is 1256.6 lm, with rated
lumens of 1256.6, 500 or -1 in its header): with the intensity override off V-Ray scales the file's candelas by power /
rated lumens. Rated 1256.6: power 1256.6 (what loading the file sets) 0.0667 (100 cd), power 1000 0.0531 (1000 lm).
Rated 500: power 500 (set on load) 0.0667, power 1000 0.1334 (200 cd, not 1000 lm). Rated -1: loading sets the
power to the file's flux, 1256.64 (0.0667); power 1000 0.0531. With the override on, the power is the flux whatever the header says: rated 500,
1000 lm 0.0531; 100 cd (the panel stores 500 lm) 0.0265; rated 1256.6, 100 cd (stored 1256.6) 0.0667. Power 0 renders
black, override on or off, with every file. So the power is the light's flux with the override on, and without it only
when the file's rated lumens are its flux (an absolute file's -1, or a relative one of a luminaire without losses).
MaxDrop reads the file when the texture lookup finds it (`convert/ies.py`) and gives the light power x the file's
flux / its rated lumens (the power for rated lumens of -1); a file not found or not read keeps the power as the flux,
a line in the report. A file V-Ray cannot find renders the power as an isotropic flux, override on or off (power
1000 lm 0.0531, 500 lm 0.0265; targeted or not, no file at all, a saved scene reopened without its file): what
MaxDrop does with a file it does not find. The 1.689 an earlier note gave for it shows when a light, targeted or
not, has rendered with its file and is then switched to a missing path in the same session (not modeled); switched
before any render, it renders 0.0531.

**VRayIES header, measured** (the same scene in millimeters: in meters it renders 0.0829 for 0.0531, the light's shadow
bias of 0.2 world units moving the shaded point toward it; with the bias 0, 0.0530; isotropic 100 cd files, type C, one plane, rated
1256.6, one lamp, ballast factors 1, power 1000, override off, one field changed at a time; the power loading the file
sets in brackets): the base file 0.0531 (1256.6); candela multiplier 2 0.1061 (1256.6): applied; ballast factor 0.5
0.0265 (1256.6): applied; ballast-lamp photometric factor 0.5 0.0531: not applied; 2 lamps of 500 lm 0.0667 (1000):
the rated lumens are lamps × lumens per lamp; rated 0 0.0531 (1256.64) and rated −1 0.0531 (1256.64): the power is
the flux. Type B (vertical −90 to 90, horizontal −90 to 90 or 0 to 90), rated 628.3, 0.1061 (628.3), rated 1256.6
0.0531; type A (horizontal −90 to 90), rated 628.3, 0.1061: read, the same power / rated lumens. V-Ray's own flux
(the power loading a file rated −1 sets): type C 100, 0, 0 cd at 0, 90, 180° 228.96 lm (the candelas linear in angle:
228.32; the zone mean × (cos a − cos b) 314.16); a cosine in 10° steps 313.99; planes of 100, 50, 100, 50, 100 cd at
0 to 360° 942.16; type B isotropic 629.57 (2π · 100 = 628.32), the same with vertical or horizontal angles from 0
and with horizontal angles from −180 to 180 (only −90 to 90 counts); type B 0, 100, 0 cd at vertical −90,
0, 90° 400.95 (linear 400.00), the same across the horizontal angles 314.80 (314.16); type A isotropic 629.58,
the same with vertical angles from 0, but type A with horizontal angles from 0 to 90 1.26 lm (also with
vertical ones from 0): dark (below). Ballast 0.5 halves that flux, 2 lamps leave it, a multiplier of 2 doubles it; a
rated −1 file of ballast 0.5 at power 1000 renders 0.0531.

**VRayIES type A and B ranges, measured** (the same scene in millimeters, power 1000, override off, 64 × 64 renders,
the mean of the 8 × 8 center pixels; the light turned about X or Y so that the center pixel samples another direction
of the file (type B: X turns the horizontal angle, Y the vertical one; type A the other way round); each file rated
628.3, where 100 cd gives 0.1048, and rated −1, V-Ray's own flux in brackets; 100 cd unless given). Horizontal angles
from −180 to 180, isotropic, type B (629.574) and A (629.575): as −90 to 90; turned 135° or 180° 0 (the back half
dark); type B 0, 0, 100, 100, 100, 0, 0 cd at −180, −120, −60, 0, 60, 120, 180° (576.90; the table cut at ±90°, 50
cd there, 575.96): 75 cd turned 75°. Type A with horizontal angles from 0 to 90, vertical ones from −90 or from 0
(1.257): black in the whole frame turned to each of the six cube faces, rated or not. Vertical angles from 0 are not
mirrored: type B 100, 50, 0 cd at 0, 45, 90° (629.58; mirrored 400.00) gives 150 cd at −45° and 183 at −75°, the
first segment going on below 0; 0, 50, 100 (114.31) and 40, 100, 100 at 0, 30, 90 (288.19) are black at −45°, the
line floored at 0 cd; 100, 70, 0 at 0, 60, 90 (621.76) gives 121 cd at −45° and 136 at −75°; 100, 0 at 0, 90 as
100, 50, 0; type A 100, 50, 0 the same. V-Ray's own flux is 1.002 × that table's (as for an isotropic file) in every
file here, but with 4 or more vertical angles from 0 and a run that varies the render is black below 0 where the
flux goes on: 120, 100, 60, 0 at 0, 30, 60, 90 (730.87), 120, 80, 40, 0 (755.49), 100, 100, 60, 0 (583.17), 100,
50, 20, 0 (652.78), 120, 110, 90, 50, 0 in 22.5° steps (721.75), and with planes that differ, from −180 to 180 too
(583.78); with only the middle plane constant (680.19) 83 cd at −45° in it, neither 100 nor 0. Constant runs from 0
render as isotropic with 2 to 5 angles (629.57). Horizontal angles from 0 (type B) are mirrored: 100, 50, 0 at 0,
45, 90° (314.80) gives 50 cd at ±45° and 17 at ±75°. Partial ranges follow no rule found: vertical −60 to 60 of 50,
100, 100, 100, 50 (527.77, types A and B) gives 298 cd at −75° and 50 at 75°, horizontal −60 to 60 the same
(445.84) 67 and 93 cd at +45° and −45°; isotropic files of vertical −60 to 60, 0 to 60, −90 to 60 or 30 to 90 and of
horizontal −60 to 60 or 0 to 60 render as the full range (629.57). A table of 0 cd (types B and C) loads a power of
0 at rated −1 and renders black, rated or not. Next to a change V-Ray's render rises up to 3 % over the table's
linear value (the front of a file whose back half is 50 cd): its flux, not its render, is linear in angle.

**IES files** (IESNA LM-63, `convert/ies.py`): after the keyword lines, `TILT=NONE`, `TILT=<file>` (nothing inline)
or `TILT=INCLUDE` (lamp-to-luminaire geometry, the number of pairs n, n angles, n factors); then the number of lamps,
lumens per lamp (-1: absolute photometry), candela multiplier, the numbers of vertical and horizontal angles,
photometric type (1 C, 2 B, 3 A), units type, width, length, height; ballast factor, ballast-lamp photometric
factor, input watts; the vertical angles, the horizontal angles, then one run of vertical candelas per horizontal
angle, separated by white space or commas. As V-Ray renders it (measured, "VRayIES header, measured"): the candelas
interpolated linearly in angle; the flux of a type C file per horizontal plane the integral of I(θ) sin θ over the
vertical angles (a zone [a, b]: Ia cos a − Ib cos b + (Ib − Ia)(sin b − sin a) / (b − a)), the trapezoid over the
planes in radians, times 360 / their span (one plane 2π; the spans 90, 180 and 360 of LM-63's symmetries from 0 or
90, 90 to 270 included; planes from 0 to past 180 but short of 360 closed with the first plane at 360); of a type A or
B file, whose vertical angles are a latitude, the integral of I(θ) cos θ (Ib sin b − Ia sin a + (Ib − Ia)(cos b −
cos a) / (b − a)) and the same trapezoid, vertical angles from −90 or 0 to 90, horizontal ones from −90
to 90, from −180 to 180 (only −90 to 90 counts, the planes at ±90 interpolated), or for type B from 0 to 90 doubled.
Vertical angles from 0 are not doubled: each run goes on below 0 along its first segment, floored at 0 cd (a constant
run: doubled), read with 2 or 3 vertical angles or constant runs ("VRayIES type A and B ranges, measured"); with 4 or
more and a run that varies, V-Ray renders the lower half black while its own flux goes on: not read; nor a run that
varies with a first segment shorter than 30° (the shortest measured), 0 included. A type A file
with horizontal angles from 0 to 90 renders nothing: its flux is 0. An isotropic file of I cd gives 4π I exactly
(type C), 2π I (A and B).
The flux is times the candela multiplier and the ballast factor (not the ballast-lamp factor); the rated lumens are
the number of lamps times the lumens per lamp; rated lumens of 0 or below count as -1 (a flux of 0 is dark then too,
as V-Ray renders it). Other ranges of type A and B (partial: V-Ray renders them by no rule found),
and a file larger than 4 MiB, of more than 4096 angles per axis or 2^20 candelas, or with a
number out of range or out of order, are not read (a line in the report).

**IES profile** (maxdrop-o53.1.2, `convert/ies.py`, `LightDescription.profile`): every VRayIES (whatever its override
and power; its own rotation applied: "VRayIES rotation, measured") and every photometric web light (block 3: 0 the file,
1 to 3 its X, Y, Z rotation in degrees, applied: "Photometric web in Blender, measured") looks its file up as the
texture rules find maps (never a UNC path or a link), each file read once per import. A file found and read gives the
light a profile: the base name of the file found; the text up to the last candela (Latin-1, a character per byte; the
bytes after the table are never read); the largest candela of the table and the one at the nadir, both times the candela
multiplier only (Blender's node applies the ballast factors itself: "The IES Texture node in Blender, measured"); the
flux as above; the share of the flux above the horizontal; the ballast-lamp factor and the horizontal angles (the watts
rule below needs them). Type C: the nadir is the planes' mean at vertical 0, 0 when the table starts past 0 (as
Blender's node gives it; not measured in V-Ray); the upward share integrates the vertical angles past 90 (a zone split
at 90 linearly) with the flux's planes and symmetries. Types A and B, not measured in Blender: the nadir is vertical 0
at horizontal 0 (the axis V-Ray aims down), the upward share 0 (V-Ray renders horizontal angles from −90 to 90 only),
the peak the whole table's (V-Ray's render can pass it, a run going on below 0, or leave it out, planes past ±90 and
type A from 0 to 90). A file not found or not read: no profile, the report's lines as before.

**Spot cones.** Blender's spot size is the falloff; its blend is set so that full intensity ends at the hotspot, as in
3ds Max: Blender blends in cosine space (full intensity where cos θ ≥ cos(size / 2) + (1 − cos(size / 2)) · blend),
so blend = (cos(hotspot / 2) − cos(falloff / 2)) / (1 − cos(falloff / 2)), 0.636 for 30° in 50°.

**The IES Texture node in Blender, measured** (maxdrop-o53.1.9; Blender 4.2.23, 4.5.16 and 5.2.0, headless, scratch
scripts not committed). The node tree: a new light on 4.2 and 4.5 has `use_nodes` off and no tree (setting it makes
an Emission into a Light Output), on 5.2 a tree at once (`use_nodes` reads True and warns: removed in 6.0);
`compat.light_nodes` gives the tree, the active Light Output and the Emission on its Surface on all three (every
render below was built with it). The node, `ShaderNodeTexIES`: `mode` `'INTERNAL'` (the Text in `ies`) or
`'EXTERNAL'` (`filepath`), inputs Vector and Strength, the same on the three; its output is `Fac` on 4.2 and 4.5,
`Factor` on 5.2 (a probe of the node's sockets on each; take `outputs[0]`). A Text and a file of the same content
render the same. Setup: Cycles CPU, no bounces, a black World, a Diffuse BSDF floor of 1.0, the light 1 m above it
(radius 0, unseen by the camera), an orthographic camera 0.05 m wide looking down, a float EXR, the mean of the 8 × 8
center pixels; LM-63 type C files written by the script, the node's output into the Emission's Strength. A light
turned about its object's X or Y axis puts another direction of the file on the floor point below it at 1 m: the
lookup follows the object, and on/off at that pixel is the file's value there.

| Measured | 4.2.23 | 4.5.16 | 5.2.0 |
|---|---|---|---|
| 1 W point, node off (1 / 4π²) | 0.02533 | 0.02533 | 0.02533 |
| isotropic 100 cd, node on / off, at the nadir | 7.656 | 7.656 | 7.060 |
| the same at 10° to 90° from the axis | 7.729 | 7.729 | 7.066 |
| the same at 135° / 170° / 180° | 8.212 / 8.068 / 7.551 | 8.212 / 8.068 / 7.536 | 7.066 |
| isotropic 100 cd of 5 planes (0 to 360), at 10° to 90° | 7.066 | 7.066 | 7.066 |
| downlight on / off over 7.066 (100 cd at k), turned about Y, at 0°, 22.5°, 45°, 67.5°, 90°, 180° (table 1, 0.8, 0.5, 0.2, 0.1, 0.25) | 1.083, 0.875, 0.547, 0.219, 0.109, 0.267 | the same | 0.999, 0.800, 0.500, 0.200, 0.100, 0.2495 |
| downlight at 45° over its nadir (table 0.5): turned / the floor 1 m off-axis | 0.5047 / 0.5047 | the same | 0.5005 / 0.5005 |

The downlight file: 100, 80, 50, 20, 10, 10, 10, 10, 25 cd at 0 to 180° in 22.5° steps, one plane. So the node's
output is k × the file's candelas, **k = 0.070665 per cd** on 5.2 (0.07060 at the nadir itself) whatever the file's
planes, also on a light of radius 0.1 m; Cycles multiplies them by the candela multiplier, the ballast factor and the
ballast-lamp photometric factor (each: 0.5 halves, 2 doubles; V-Ray leaves the last one out), and by the node's
Strength input and the light's energy; the rated lumens (500, 1256.6, −1), input watts, units and dimensions change
nothing (no normalization by the file's flux or peak: 200 cd renders twice 100 cd). Vertical 0° is the light's −Z;
past a file's last vertical angle, or before its first, the node gives 0 (a file of 0 to 90°: 1.000 of 100 cd at 85°,
0 at 95°; one of 90 to 180°: 0 at 85° and at the nadir, 1.000 at 95°; at 90° itself the 8 × 8 pixels straddle the
edge, half). Horizontal 0° is along the light's local −Y, 90° along −X, 180° along +Y, 270° along +X (a 0 to 360°
file of four plane values, the light turned 90° about X or Y; the same on the three versions).

4.2 and 4.5 read the file with a gain that depends on its planes, over 5.2's k (4.5 as 4.2 but at 180°):

| A constant file of planes | nadir | 10° to 90° | 135° | 170° | 180° (4.2 / 4.5) |
|---|---|---|---|---|---|
| one (0, or 0 and 360) | 1.083 | 1.0938 (35/32) | 1.162 | 1.142 | 1.069 / 1.066 |
| 0 and 180 (or 0, 180, 360) | 1.043 | 1.0625 (17/16) | 1.129 | 1.109 | 1.028 / 1.026 |
| two to five (0 and 90; 90 to 270; 0 to 270; 0 to 360) | 1.023 | 1.000 | 1.0625 | 1.044 | 1.008 / 1.006 |

The downlight (one plane) has the same 35/32 at every table angle from 22.5° to 135°, so its ratios to its own
nadir or to a constant one-plane file are the table's; a one-plane file of 0 to 90° 1.162 at 45° and 1.121 at 85°.
That is 4.x's own reading of the file; 5.2 renders the table.

**Spot or point.** Inside its cone a spot with the file renders as the point light with it (nadir, 45° and the
floor 1 m off-axis: the same pixels, blend 0); a spot of 170° is dark past 85° (84° lit, 86° dark, with the file or
without), one of 180° lit to 89°; both are dark above their horizon (the downlight turned 180°: 0, the point light
0.25 of its nadir, the file's 25 cd at 180°). **Watts:** a light's energy is still watts on 4.5 and 5.2 with the
defaults of the properties they add (exposure 0, normalize on: the 1 W point 0.02533, one of radius 0.1 m 0.02508 as
on 4.2); normalize off multiplies by 4 at radius 0 and by 4π r² at radius 0.1 (0.00315, a spot the same), exposure 1
by 2. **EEVEE** (`BLENDER_EEVEE_NEXT` on 4.x, `BLENDER_EEVEE` on 5.x) ignores the light's node tree: a point light
with the isotropic file, the downlight (upright or turned 180°) or none, and a spot of 170° with the isotropic file,
the downlight or none, render the plain light (0.02531 on 4.2, 0.02533 on 4.5 and 5.2; the spot turned 180° 0, as
without the file). Measured with the Light Threshold 0: with its default 0.01 this 1 W point light 1 m away renders 0
on all three.

The two rules maxdrop-o53.1.3 implements:

- **Watts with the node:** an isotropic file of I cd lights as a point light of 4π I / 683 W when the light's energy
  is 4π / (683 k) = **0.2604 W** (Light Strength aside), whatever I; a light whose file's candelas V-Ray scales by s
  (power / rated lumens, "VRayIES power, measured") gets s × 0.2604 W, divided by the file's ballast-lamp factor
  (Cycles applies it, V-Ray does not). On 4.2 and 4.5 also divided by 35/32 for a file of one plane and by 17/16 for
  one of planes 0 and 180 (other layouts: 1): exact at 10° to 90° from the axis, where a downlight sends its light;
  the rest of 4.x's gain (the nadir, the upper half, up to 1.162 / 1.094 = 1.0625 more) stays. Other layouts of 0 to
  180° (more planes than two) are not measured. Measured at radius 0 and 0.1 m.
- **The light kind:** a point light keeps the whole profile; a spot cuts it at half its size and above its horizon
  even at 180°, so an IES light is a point light.

**EEVEE's reach and the beam** (maxdrop-o53.6; Blender 4.2.23, 4.5.16 and 5.2.0, self-authored files: a narrow
downlight of one plane with a faint tail down to 90°, nothing upward; a wide one; the narrow one with its tail cut at
30°). EEVEE culls a light where its estimate of the light's influence falls below the scene's Light Threshold (0.01
by default), from the light's energy: the narrow file's light at the flux it sheds (2.5 W, 1704 lm) loses 30 % of
its light on the floor 1 m below and all of it by about 2 m; how far depends on the energy. `Light.use_custom_distance` with
`cutoff_distance` replaces that estimate: at 100 m nothing is cut, on all three versions; Cycles ignores both (4.2
and 5.2: the same pixels with and without). In a closed room of the narrow file, mean luminance: Cycles 0.0255 (no
bounces 0.0130), EEVEE 0.0068 at the default threshold, 0.0107 with the custom distance; of the wide file: Cycles
0.0397 (no bounces 0.0158), EEVEE 0.0125 and 0.0197 (5.2; 4.2 and 4.5 within 1 %). Cost: 225 such lights (2.5 W,
2 m apart under a ceiling) render in EEVEE in 0.83 s with the custom distance, 0.13 s culled and 0.75 s as lights
of 500 W without it (1.0.2's spots), on 4.2 and 5.2: a light that reaches the floor costs the same either way. EEVEE still draws a point
light, not the beam: on the floor below, Cycles 8.84 at the nadir and 4.31 at the beam's edge, EEVEE 0.063 and 0.061
(Light Threshold 1e-6; 0 gives spurious zeros off the nadir). **Why not a spot for EEVEE:** a blend-0 spot renders in
Cycles as the point light only when its cone holds every lit candela (180° for the narrow and wide files, 60° for the
cut one, the same pixels at radius 0 and 0.05 m), and EEVEE then fills that whole cone at the energy of the nadir
(4π nadir / 683): beam edge 2×, 30° about 2000× Cycles, the room 30 to 42× (2π (1 − cos a) × nadir / flux: about 4×
at 20°, 10× at 30°, 72× at 90° of the gate's file). A spot's blend changes Cycles too, and a web turned about X or Y
has no spot axis. On a corpus interior whose lights are 3 webs of one narrow file (scene A of the 1.1.0 gate), EEVEE
mean luminance through the camera 0.058 without the custom distance, 0.079 with it (4.2, 4.5, 5.2), 0.359 as such
spots (6.9 % of pixels clipped); Cycles 0.148 with either (32 samples), 0.051 with no bounces.

**Photometric web, measured** (maxdrop-o53.2.7; 3dsmaxbatch, 3ds Max 2020 + V-Ray 5.2). One self-authored LM-63 file
without symmetry through a Free Light of distribution 3 (photometric web) and through a VRayIES. The file, type C, is
written from

    I(θ, φ) = 400 · max(0, cos θ) · (1 + sin θ · cos(φ − 30°))² · (1 + 0.5 · sin θ · cos(2 · (φ − 75°)))  cd

θ the vertical angle (0 at the nadir), φ the horizontal one: 400 cd at the nadir, nothing above the horizontal, its
largest grid value 960.46 cd at θ 45°, φ 60° (the formula itself peaks off the grid); at θ 26.57° (the four side points
below) 555.22, 639.39, 108.30 and 257.42 cd at φ 0, 90, 180 and 270°. The first factor alone is mirror-symmetric about φ
30°, so a mirrored azimuth looks like a turned one; the second factor breaks that. Grid: vertical angles 0 to 180 in
steps of 5° (37), horizontal 0 to 360 in steps of 15° (25; 0 and 360 the same plane). The file, byte for byte (ASCII,
every line ended by CR LF, the last included; numbers one space apart):

    IESNA:LM-63-2002
    [TEST] MaxDrop asymmetric reference
    TILT=NONE
    1 1000 1 37 25 1 2 0 0 0
    1 1 0
    <the 37 vertical angles, each written as %g>
    <the 25 horizontal angles, each written as %g>
    <25 lines, one per horizontal angle in order: its 37 candelas from θ 0 to 180, each written as %.2f>

That is 5718 bytes, SHA-256 `b4e79c77de5d2bf4929587610ff075ad5f7e15313133dd5efda6abc4759a8890`; `convert/ies.py` reads
it (rated 1000 lm, flux 1569.0 lm). The variants below change one header field: candela multiplier 2 (line 4: `1 1000 2
...`), rated 500 lm (`1 500 1 ...`), ballast factor 0.5 (line 5: `0.5 1 0`).

Setup: the calibration floor of "Power, measured" in millimeters (a VRayIES's shadow bias of 0.2 world units moves the
shaded point in meters, "VRayIES header, measured"): a white VRayMtl floor 20 m square, the light 1 m above it with its
node rotation identity (its local axes are the world's), V-Ray linear color mapping, gamma 1, clamp output off, no GI,
no default lights, 3ds Max's gamma off; a Freecamera of identity rotation 0.9 m above the floor looking down, FOV 90°, a
360 × 360 float bitmap: 5 mm per pixel, image right +X and up +Y (checked with self-lit markers at +X 600 mm and +Y 300
mm); the mean of the 4 × 4 pixels centered on each floor point. The pixel is the illuminance in lx / 1500: an isotropic
Free Light of 1000 cd renders 0.6666 below it and 0.4770 at 0.5 m (1000 · cos θ / r² / 1500). The candela a point sees
is pixel · 1500 · r² / cos θ: r² 1.25 m² and cos θ 0.8944 at the side points. The five points (0.5 m toward the light's
local +X, −X, +Y and −Y):

| Light | Below | +X | −X | +Y | −Y |
|---|---|---|---|---|---|
| the file's candelas at φ 0 → +X, 90 → +Y (formula) | 0.2667 | 0.2649 | 0.0517 | 0.3050 | 0.1228 |
| VRayIES, power 1000 lm (= rated: the file's candelas) | 0.2666 | 0.2649 | 0.0517 | 0.3053 | 0.1228 |
| web, intensity 960.46 cd (what loading the file sets) | 0.2666 | 0.2648 | 0.0517 | 0.1229 | 0.3050 |
| web, 1000 cd | 0.2776 | 0.2757 | 0.0538 | 0.1279 | 0.3175 |
| web, 2000 cd | 0.5552 | 0.5515 | 0.1076 | 0.2557 | 0.6350 |
| web, 1000 cd, multiplier 2 / rated 500 / ballast 0.5 | 0.2776 | 0.2757 | 0.0538 | 0.1279 | 0.3175 |
| web, ballast 0.5, 480.23 cd (what loading it sets) | 0.1333 | 0.1324 | 0.0258 | 0.0614 | 0.1525 |

The web rotation (block 3, parameters 1, 2, 3: X, Y, Z in degrees), the web light at 960.46 cd; the error is the largest
difference over nine points (the five and the four at ±0.5 m, ±0.5 m) over the row's brightest; "rule" is the rule below
on the formula, "linear" the same on the file's candelas interpolated linearly in angle, "other" the best of every other
assignment of a turn about local ±X, ±Y or ±Z to each non-zero parameter in any order, "order" the rule's turns in
another order:

| X, Y, Z | Below | +X | −X | +Y | −Y | Rule | Linear | Other | Order |
|---|---|---|---|---|---|---|---|---|---|
| 30, 0, 0 | 0.1580 | 0.1685 | 0.0259 | 0.0487 | 0.1841 | 0.11 % | 0.44 % | 53.6 % | |
| −30, 0, 0 | 0.4389 | 0.4441 | 0.0870 | 0.2065 | 0.2875 | 0.17 % | 0.53 % | 38.8 % | |
| 90, 0, 0 | 0.0002 | 0.0002 | 0.0000 | 0.0000 | 0.0362 | 0.43 % | 0.88 % | 84.8 % | |
| 0, 30, 0 | 0.3717 | 0.1992 | 0.2047 | 0.1685 | 0.4442 | 0.14 % | 0.40 % | 27.4 % | |
| 0, 0, 60 | 0.2665 | 0.3920 | 0.0765 | 0.2061 | 0.0830 | 0.04 % | 0.12 % | 35.9 % | |
| 0, 0, 90 | 0.2665 | 0.3049 | 0.1227 | 0.2650 | 0.0517 | 0.06 % | 0.19 % | 91.9 % | |
| 45, 45, 0 | 0.1428 | 0.0305 | 0.1105 | 0.0281 | 0.1694 | 0.17 % | 0.80 % | 34.3 % | 52.0 % |
| 30, 0, 60 | 0.2827 | 0.3228 | 0.1197 | 0.1349 | 0.1965 | 0.08 % | 0.87 % | 20.9 % | 55.7 % |
| 0, 30, 60 | 0.5766 | 0.4247 | 0.2150 | 0.3229 | 0.2319 | 0.21 % | 0.26 % | 23.9 % | 35.6 % |
| 30, 45, 60 | 0.4528 | 0.1791 | 0.2581 | 0.1301 | 0.4612 | 0.11 % | 1.28 % | 9.4 % | 20.5 % |
| 30, 45, 60 at 1000 cd, saved, reset and loaded | 0.4714 | 0.1865 | 0.2687 | 0.1355 | 0.4802 | 0.11 % | 1.28 % | 9.4 % | 20.5 % |

The rules, d a direction from the light in its local frame (it shines along local −Z), R_x, R_y, R_z right-handed turns
of a column vector:

- **Azimuth.** A web light reads the file at θ = acos(−u_z), φ = atan2(−u_y, u_x), u = d without a web rotation: φ 0
  toward local +X, 90 toward local −Y (clockwise seen from above). Proved by the web rows of the five-point table: +Y
  sees φ 270 and −Y φ 90, the mirror of the VRayIES. A VRayIES reads φ = atan2(u_y, u_x) (90 toward +Y); its own
  rotation turns the profile as the web rotation does ("VRayIES rotation, measured").
- **Rotation.** With the web rotation a, b, c: u = R_z(−c) · R_y(−b) · R_x(a) · d. The profile is turned by R_x(−a) ·
  R_y(b) · R_z(c) about the light's local axes: Z first, then Y, then X, X with the opposite sign. In the file's own
  frame (x local +X, y local −Y, z local −Z; θ from +z, φ from +x toward +y) that is u_f = R_z(c) · R_y(b) · R_x(a) ·
  d_f, the lookup of a direction (the inverse of the profile's turn): X first, then Y, then Z, all positive. Proved by
  the one-parameter rows (axis and sign: every other axis misses by 27 % or more; the node turned +30° about its X
  renders as web X −30, 0.17 %) and the 30, 45, 60 row (the order: 20.5 % for the next). The node's own rotation comes
  on top: a node turned 90° about Z with web X 30 renders within 0.10 % of the rule in the light's frame, 139 % off with
  X taken about the world's axis.
- **Intensity.** The web light's intensity (block 0, parameter 6, cd) is the file's largest candela: it renders table
  value × intensity / the largest table value (960.46 here) for every direction. Loading a file sets the intensity to
  that peak times the candela multiplier and the ballast factor (960.46; with multiplier 2 1920.92; with ballast 0.5
  480.23), so as loaded the base and the ballast file render their own candelas times the ballast factor (rendered; the
  multiplier file as loaded is not). At a given intensity the candela multiplier, the rated lumens and the ballast
  factor change nothing (the 1000 cd rows are equal to 7 digits); 2000 cd renders twice 1000 (1.9990 to 2.0004 over the
  nine points). Scaled so that the nadir were the intensity, 1000 cd would miss by 140 %. The dimmer is not measured
  here. Saved, reset and loaded, the scene renders the same pixels (within 2 · 10⁻⁵): the stored intensity and rotation
  carry it (3ds Max also stores the peak as `originalIntensity`; MaxDrop takes it from the file).

The web light renders within 0.43 % of the formula in every row, closer than the file's candelas interpolated linearly
in angle (up to 1.28 %): between the grid angles it interpolates more smoothly than linearly (not ruled here; the linear
rule of "IES files" is the VRayIES's flux, measured). The VRayIES unrotated: 0.07 % from the formula.

**VRayIES rotation, measured** (maxdrop-em3.170; 3dsmaxbatch, 3ds Max 2020 + V-Ray 5.2; the setup, file and metric of
"Photometric web, measured"; the VRayIES at power 1000 lm, the file's rated lumens, its node rotation identity). The
ids: a VRayIES saved with `rotation_X` 30 alone, `_Y` 45 alone, `_Z` 60 alone and all three stores 30, 45 and 60 in
block 0's parameters 17, 18 and 19, type 0 (float), the other parameters unchanged; MAXScript sets and reads degrees.
The own rotation a, b, c (`rotation_X`, `_Y`, `_Z`); the columns as in the web rotation's table ("rule" the rule below
on the formula):

| X, Y, Z | Below | +X | −X | +Y | −Y | Rule | Linear | Other | Order |
|---|---|---|---|---|---|---|---|---|---|
| 0, 0, 0 | 0.2666 | 0.2649 | 0.0517 | 0.3053 | 0.1228 | 0.07 % | 0.22 % | | |
| 30, 0, 0 | 0.4388 | 0.4441 | 0.0870 | 0.2876 | 0.2073 | 1.04 % | 1.12 % | 38.8 % | |
| −30, 0, 0 | 0.1579 | 0.1685 | 0.0259 | 0.1839 | 0.0486 | 2.45 % | 2.00 % | 52.2 % | |
| 90, 0, 0 | 0.0019 | 0.0017 | 0.0003 | 0.0000 | 0.2480 | 0.73 % | 1.40 % | 99.8 % | |
| 0, 30, 0 | 0.3716 | 0.1993 | 0.2053 | 0.4442 | 0.1685 | 0.30 % | 0.22 % | 27.5 % | |
| 0, −30, 0 | 0.0581 | 0.1670 | 0.0052 | 0.0872 | 0.0259 | 0.95 % | 1.21 % | 48.8 % | |
| 0, 90, 0 | 0.0011 | 0.0000 | 0.1647 | 0.0011 | 0.0003 | 0.55 % | 0.55 % | 97.7 % | |
| 0, 0, 60 | 0.2665 | 0.1708 | 0.1701 | 0.3578 | 0.0522 | 0.31 % | 0.33 % | 41.4 % | |
| 0, 0, 90 | 0.2666 | 0.1228 | 0.3050 | 0.2649 | 0.0517 | 0.04 % | 0.16 % | 81.0 % | |
| 45, 45, 0 | 0.5650 | 0.1137 | 0.3906 | 0.1751 | 0.3637 | 0.53 % | 1.53 % | 11.7 % | 11.7 % |
| 30, 0, 60 | 0.5203 | 0.2131 | 0.4060 | 0.3546 | 0.2141 | 0.49 % | 0.67 % | 28.6 % | 41.6 % |
| 0, 30, 60 | 0.2312 | 0.1053 | 0.1904 | 0.2130 | 0.0600 | 0.55 % | 0.64 % | 34.9 % | 84.7 % |
| 30, 45, 60 | 0.2257 | 0.0557 | 0.2703 | 0.1552 | 0.1423 | 2.46 % | 3.22 % | 9.0 % | 32.0 % |
| 30, 45, 60, saved, reset and loaded | 0.2257 | 0.0557 | 0.2703 | 0.1552 | 0.1423 | 2.46 % | 3.22 % | 9.0 % | 32.0 % |

- **Rotation.** The web rotation's turns: the profile is turned by R_x(−a) · R_y(b) · R_z(c) about the light's local
  axes (Z first, then Y, then X, X with the opposite sign), read at the VRayIES's azimuth: u = R_z(−c) · R_y(−b) ·
  R_x(a) · d, θ = acos(−u_z), φ = atan2(u_y, u_x). Proved by the one-parameter rows (every other axis misses by 27 % or
  more) and the 30, 45, 60 row (the order: 32 % for the next), and exactly by the node: the VRayIES unrotated, its node
  turned by that matrix (its local X, Y, Z the matrix's columns), renders the X 30, X −30, Y −30, X 45 Y 45 and
  X 30 Y 45 Z 60 rows within 0.006 % of the row's brightest. The node's own rotation comes on top: a node turned 90°
  about Z renders the Z 90 row, and with `rotation_X` 30 the rule in the light's frame (1.01 %; 55 % about the world's
  X). Saved, reset and loaded, the scene renders the same pixels (within 10⁻⁶).
- Where a row misses the formula by more than 0.5 %, V-Ray reads the file so, not the turn (the node turned instead
  renders the same pixels): the points read near the file's first plane miss most (X −30: +2.45 % at θ 24.3°, φ
  352.4°; X 30: −1.04 % at φ 7.6°; 30, 45, 60: −2.46 % at θ 67.1°, φ 5.0° and −1.45 % at φ 2.6°), and with X or Y 90
  the floor below lies on the file's horizon (θ 90°: the formula gives 0, V-Ray up to 0.73 % of the row's brightest).

**Photometric web in Blender, measured** (maxdrop-o53.3.5; Blender 4.2.23, 4.5.16 and 5.2.0, headless, scratch
scripts not committed). The file above, written from its recipe (5718 bytes, the SHA-256 above), through a web light
and a VRayIES of `convert.lights.describe` and `build.lights.make_light` at Light Strength 1.43, in the setup of "The
IES Texture node in Blender, measured" (Cycles CPU, no bounces, a black World, a Diffuse BSDF floor of 1.0, the light
1 m above it with an identity transform, an orthographic camera 0.02 m wide 0.9 m above each floor point, the mean of
its 8 × 8 pixels). The rules MaxDrop applies (`convert/lights/families.py`, `build/lights.py`):

- **The lookup.** The node's Vector is Texture Coordinate > Normal (what the node reads unlinked: the same pixels at
  radius 0 and 0.1 m, the direction d of the shaded point in the light's local frame) times a matrix M of the
  light's: v = M · d. Blender reads the file at θ = acos(−v_z), φ = atan2(v_x, v_y) + 180°, so a web light, read at
  φ = atan2(−u_y, u_x) with u = R_z(−c) · R_y(−b) · R_x(a) · d, gets M = R_z(−90°) · R_z(−c) · R_y(−b) · R_x(a); a
  VRayIES, read at φ = atan2(d_y, d_x), the mirror v = (−d_y, −d_x, d_z). The matrix is in the Light datablock: the
  nodes of one light share it and keep 3ds Max's transform.
- **The rotation's unit.** Block 3's parameters 1 to 3 are floats (ParamBlock2 type 0, not an angle in radians):
  degrees, as MAXScript sets them (the lights_photometric fixture stores type 0; a probe scene saved with web X 30,
  Y 45, Z 60 reads 30, 45, 60).
- **The intensity.** The node's output is the light's cd over the file's largest candela times its ballast factor
  (the largest candela times the multiplier): Cycles multiplies the candelas by both factors, V-Ray's web light by
  neither. A web file of ballast factor 0, dark in Cycles and not in V-Ray, keeps the wide spot.

The five floor points (as in "Photometric web, measured"), on 5.2; the error is the largest difference over the five
points relative to V-Ray's value at the point (for the dimmest, at least 5 % of the row's brightest):

| Light | Below | +X | −X | +Y | −Y | 5.2 | 4.2 and 4.5 |
|---|---|---|---|---|---|---|---|
| web, 960.46 cd | 0.2666 | 0.2652 | 0.0517 | 0.1228 | 0.3049 | 0.14 % | 1.65 % |
| web, 1000 cd; also with multiplier 2, also with ballast 0.5 | 0.2775 | 0.2761 | 0.0538 | 0.1278 | 0.3174 | 0.14 % | 1.65 % |
| web X 30 | 0.1580 | 0.1684 | 0.0259 | 0.0486 | 0.1844 | 0.22 % | 0.22 % |
| web X −30 | 0.4387 | 0.4440 | 0.0870 | 0.2056 | 0.2874 | 0.43 % | 0.43 % |
| web Y 30 | 0.3720 | 0.1996 | 0.2040 | 0.1684 | 0.4440 | 0.35 % | 5.27 % |
| web Z 60 | 0.2666 | 0.3919 | 0.0765 | 0.2060 | 0.0829 | 0.07 % | 0.37 % |
| web X 45, Y 45 | 0.1427 | 0.0306 | 0.1105 | 0.0281 | 0.1693 | 0.20 % | 0.20 % |
| web X 30, Y 45, Z 60 | 0.4524 | 0.1790 | 0.2633 | 0.1372 | 0.4610 | 5.43 % | 11.63 % |
| VRayIES, 1000 lm | 0.2666 | 0.2652 | 0.0517 | 0.3049 | 0.1228 | 0.15 % | 1.61 % |

Over the row's brightest (the metric of "Photometric web, measured") the largest error is 1.53 % on 5.2, 4.01 % on
4.x. Where a row misses, Blender reads the file so, not the turn: the same file angles below the light without a
web rotation render the same way. θ 30.2°, φ 357.4° (the −X point of the last row) +2.1 % over the formula on 5.2,
+7.2 % on 4.2; θ 67.1°, φ 355.0° (its +Y point) +5.6 %, +11.9 %; φ 0 on 4.x +1.6 % at θ 26.6° (the unrotated +X
point) and +4.7 % at θ 3.4° (the −X point of Y 30), on 5.2 +0.1 % and −0.7 %; φ 20°, 40°, 55° and 340° within 0.12 %
on both. So Blender reads a file of planes 0 to 360° less closely between its last two planes (345° to 360° here),
and 4.x also on its first; elsewhere 5.2 renders V-Ray's pixel within 0.43 %. 4.5 renders what 4.2 does. Not
measured: the dimmer of a web light, type A and B files. A VRayIES's own rotation (block 0, parameters 17 to 19) goes
into its matrix as the web rotation does, behind the mirror: M = (the mirror) · R_z(−c) · R_y(−b) · R_x(a)
(maxdrop-em3.170, "VRayIES rotation, measured"; not rendered in Blender: the rule is the one the web rows check).

## Cameras

`convert/cameras.py`, 3ds Max 2020 + V-Ray 5.2; ids read through the SDK's .NET wrapper and by changing one setting at
a time on scratch scenes (maxdiff), the field of view from 3ds Max's own camera state (`EvalCameraState`, the oracle's
`camera`), and lens shift, orthographic width and V-Ray's focus from renders of a marker scene (small self-lit spheres
at known points, their image centroids). Superclass `0x20`; every camera looks down its local -Z with +Y up, as
Blender's: the node transform stays (the cameras fixture: -Z and +Y of each camera object equal the oracle's).

**Free** `(0x1001, 0)` and **Target** `(0x1002, 0)` (its class directory names it "Target", like the Target object).
Reference 0 is an old ParamBlock, by index: 0 FOV (radians, horizontal, whatever FOV type the panel shows), 1 target
distance (a Free camera's; 0 on a Target camera), 2 near clip, 3 far clip, 4 / 5 near / far environment range, 6
multi-pass effect on, 7 effect per pass, 8 FOV type (0 horizontal, 1 vertical, 2 diagonal: shown only). The camera
object's own chunks: `0x268C` (empty) orthographic, `0x2686` (empty) clip manually, `0x2684` (empty) show cone.
Orthographic (render): the view is 2 · tdist · tan(FOV / 2) wide at any depth, tdist a Free camera's target distance
or a Target camera's distance to its target.

**Physical** `(0x46697218, 0x28E8008D)`, ParamBlock2 block 0 at reference 0: 0 targeted, 8 target distance (world), 4
film width (mm), 5 focal length (mm), 19 specify FOV, 20 FOV (degrees), 7 zoom, 54 lens breathing, 10 specify focus,
9 focus distance (world), 11 use depth of field, 39 / 40 horizontal / vertical shift (a fraction of the film width;
the panel shows percent), 41 / 42 horizontal / vertical tilt correction, 44 distortion type, 47 clip on, 48 / 49
near / far clip (world).

**VRayPhysicalCamera** `(0x405E3FEE, 0x4F6513BE)`, ParamBlock2 block 0 at reference 0: 8 targeted, 5 target distance,
0 film gate (mm), 1 focal length (mm), 3 zoom, 47 specify FOV, 48 FOV (degrees), 7 specify focus, 6 focus distance,
25 use depth of field, 41 / 42 horizontal / vertical shift (a fraction of the film width), 18 / 40 vertical /
horizontal tilt, 4 distortion, 10 exposure (0 off), 32 clip on, 33 / 34 near / far clip (world). The film gate and
focal length are typed as world units but stay millimeters in a centimeter scene (probed).

**Exposure and f-number** (3ds Max 2020 + V-Ray 5.2: the ParamBlock2 descriptors through the .NET wrapper, maxdiff of
saves that change one setting, V-Ray renders of a self-lit white plane filling a 32 x 32 view, linear color mapping,
gamma off, no GI, the mean of the 8 x 8 center pixels: a camera-side ratio, not the calibration floor). VRayPhysicalCamera,
block 0: 10 exposure (int: 0 off, 1 physical exposure, 2 exposure value; default 1), 2 f-number (float, 8), 12 shutter
speed (float, the denominator in 1/s: 200 = 1/200 s), 16 ISO (float, 100), 56 exposure value (float, EV; default 13),
11 vignetting (bool, off), 39 vignetting amount (float, 1), 37 white balance preset (int, default 4), 19 white balance
(the color, stored as floats 0..1; default 0.999149 0.999506 1), 46 temperature (float, kelvin, 6500), 13 camera type
(int: MAXScript `type`, 0 still, 1 cinematic, 2 video; default 0), 14 shutter angle (float, degrees, 180), 15 latency
(float, seconds, 0) (maxdrop-em3.168: saves that change only one of the three, read back through `maxdrop/reader`;
two saves of the same scene identical). Also in the block, not read: 17 shutter offset (maxdiff; it changes no
exposure of a cinematic camera), 36 legacy ISO, 38 system lighting units. V-Ray keeps the exposure value and the three
settings in step: setting the f-number, the shutter speed or the ISO stores EV =
log2(N² · shutter · 100 / ISO) again (maxdiff: param 56 changes with each), setting the exposure value stores a new
ISO, and in mode 2 a new f-number or shutter speed keeps the exposure value and stores a new ISO. A new camera stores
EV 13, not the 13.6439 of its defaults, until one of them is set. Mode 1 renders from the f-number, shutter speed and
ISO, mode 2 from the stored exposure value (the defaults render 0.0199 in mode 1, 0.0311 in mode 2 at EV 13: 2^0.644
apart; 3 EV lower renders 8 times brighter); mode 0 renders as if there were no exposure. The factor: **Exposure
factor** below. A white balance preset stores its color in 19 (FixtureExpTint's preset 5 stores its own). Set one after the
other from the default 4: 1 white, 2 0.75 0.886365 1, 3 0.816122 0.889125 1, 4 the color above, 5 1 0.890094 0.755618, 6
1 0.825353 0.628004, 7 white; 0 (after 4), 8 and 9 (after 7) left the color as it was, whether they set or keep one is
not measured (maxdiff of 4 -> 0 changes 37 only). What each preset stands for is not read. **Physical**, block 0: 6 f-number (float, 8); its exposure (22 exposure gain
type, 23 ISO, 24 exposure value) counts only under the scene's exposure control: [Exposure
control](#exposure-control). The camera type sets the exposure time of mode 1 (**Exposure factor**). The exposure
fixture (its cameras all still ones)
(`tools/fixtures/exposure.ms`, system unit millimeters; values read back through `maxdrop/reader`; the column heads
are VRayPhysicalCamera's ids, the Physical row names its own):

| Camera | 10 | 2 | 12 | 16 | 56 | Other |
|---|---|---|---|---|---|---|
| FixtureExpPhysical (targeted; the render view) | 1 | 5.6 | 125 | 200 | 10.9366 | |
| FixtureExpOff | 0 | 2.8 | 200 | 100 | 10.6147 | |
| FixtureExpValue | 2 | 4 | 100 | 110.485 | 10.5 | |
| FixtureExpTint | 1 | 8 | 200 | 100 | 13 | 11 on, 39 0.5, 37 5, 19 1 0.890094 0.755618 |
| FixtureExpStored | 2 | 8 | 200 | 100 | 13 | |
| FixturePhysDof (Physical) | | 6: 2.8 | | | | 11 depth of field on, 10 specify focus 1, 9 focus distance 2500, 8 target distance 5000 |

**Exposure factor** (maxdrop-o53.2.2; 3dsmaxbatch, V-Ray 5.2). The calibration floor of [VRayLight](#vraylight) in
meters: a white VRayMtl floor (diffuse 255, no reflection) 20 m square, a standard Omni of multiplier 1 without decay
1 m above it, V-Ray color mapping linear, gamma 1, clamp output off, no GI, no default lights, 3ds Max's gamma off;
a free VRayPhysicalCamera 0.9 m above the floor looking down (FOV 60° specified, target distance 200 m, vignetting
off, white balance 255 255 255, the still camera type), rendered into a 64 × 64 float bitmap; the mean of the 8 × 8
center pixels. Exposure off renders 0.704897, as a Target camera does (the Omni at multiplier 2: 1.40979, so nothing
clamps; the Omni has MAXScript's 180 grey, 180 / 255 of the white Omni's 1.0 in "Power, measured").
The ratio on / off does not depend on the light: a
1 W VRayLight sphere (0.0360797 off; "Power, measured" says 0.0362) and a self-lit plane (1.0 off) give the Omni's
ratio in meters, centimeters and inches, the plane also in millimeters (the sphere there: "Not measured" below). In
centimeters and inches the ratio (0.030138, 0.0307069) is the formula's at the default target distance, 200 cm and
200 in (2000 and 5080 mm). Mode 1 unless the row says otherwise:

| Setting (f-number, shutter speed, ISO) | Pixel | On / off | Formula | Stops |
|---|---|---|---|---|
| exposure off (mode 0) | 0.704897 | 1 | 1 | 0 |
| 8, 200, 100 (the defaults) | 0.0219049 | 0.0310753 | 0.0310753 | −5.0081 |
| 8, 200, 200 | 0.0438097 | 0.0621505 | 0.0621505 | −4.0081 |
| 8, 200, 400 | 0.0876194 | 0.124301 | 0.124301 | −3.0081 |
| 8, 200, 1600 | 0.350478 | 0.497205 | 0.497204 | −1.0081 |
| 8, 50, 100 | 0.0876194 | 0.124301 | 0.124301 | −3.0081 |
| 8, 400, 100 | 0.0109524 | 0.0155376 | 0.0155376 | −6.0081 |
| 8, 30, 100 | 0.146032 | 0.207168 | 0.207168 | −2.2711 |
| 8, 4, 100 | 1.09524 | 1.55376 | 1.55376 | +0.6358 |
| 4, 200, 100 | 0.0876194 | 0.124301 | 0.124301 | −3.0081 |
| 5.6, 200, 100 | 0.0447038 | 0.0634189 | 0.0634189 | −3.9789 |
| 16, 200, 100 | 0.00547621 | 0.00776881 | 0.00776882 | −7.0081 |
| 1.4, 200, 100 | 0.715261 | 1.0147 | 1.0147 | +0.0211 |
| 5.6, 125, 200 (FixtureExpPhysical's) | 0.143052 | 0.20294 | 0.20294 | −2.3009 |
| 2.8, 30, 800 | 9.53658 | 13.529 | 13.5294 | +3.7580 |
| mode 2, EV 10.5 | 0.193613 | 0.274668 | 0.274669 | −1.8642 |
| mode 2, EV 9 | 0.547621 | 0.776881 | 0.776882 | −0.3642 |
| mode 2, EV 0 | 280.376 | 397.755 | 397.763 | +8.6358 |
| mode 2, EV −2 | 1121.5 | 1591.01 | 1591.05 | +10.6358 |
| 8, 200, 100 in millimeters (target distance 200 mm) | 0.0164001 | 0.023266 | 0.023266 | −5.4256 |
| 5.6, 125, 200 in millimeters | 0.107103 | 0.151941 | 0.151941 | −2.7184 |

The formula: factor = (12.5 / π) · ISO · t / N² · (f / v)² in mode 1, (1250 / π) · 2^−EV · (f / v)² in mode 2 (EV the
stored 56), 1 in mode 0. N is the f-number as stored (5.6², not 32); t the exposure time in seconds: for the still
camera (13 `type` 0) 1 / shutter speed, the cinematic one (1) shutter angle (14) / 360 / the scene's frame rate (180°
at 30 fps: 1/60 s), the video one (2) 1 / frame rate + latency (15, s); a cinematic or video camera ignores the shutter
speed (and the cinematic one the shutter offset), and mode 2 renders from the exposure value whatever the type
(maxdrop-em3.168, below). The frame rate is 4800 / ticks per frame (Config `0x20B0/0x0010`): 3ds Max keeps it a
divisor of 4800 (MAXScript `frameRate = 29` stores 30, 7 stores 8, and V-Ray renders at those). (f / v)² is the thin
lens of the next paragraph: f the focal length, d the focus distance (the specified focus distance, else the target
distance, for a targeted camera its distance to its target node), in millimeters through the system unit, v = 1 /
(1/f − 1/d), so (f / v)² = (1 − f / d)²; with a specified FOV v = film / (2 tan(FOV / 2)) and f / v = d / (d + v).
Zoom, and the film width at a given focal length, leave it as it is. Mode 1 reads the three settings and ignores 56
(FixtureExpTint renders from its 8, 200, 100, not from its stale 13), mode 2 reads 56 and ignores them; for the still
camera mode 1 is mode 2 at EV = log2(N² · shutter speed · 100 / ISO). Every row above and below is within 0.01 % of
the formula. The lens and camera type, measured on a self-lit plane at the defaults 8, 200, 100 (pixel = factor):

| Lens (millimeters) | Pixel | (f / v)² |
|---|---|---|
| focal 20, 40, 80 at d 200 000 | 0.0310787, 0.0310725, 0.0310601 | 0.9998, 0.9996, 0.9992 |
| specified FOV 30°, 90° at d 200 000 | 0.0310641, 0.0310793 | 0.99933, 0.99982 |
| focal 17.9963 at d 200, 500, 1000, 5000 (target distance; a specified focus at 200 and 1000 the same) | 0.0257425, 0.0288876, 0.0299762, 0.0308616 | 0.8281, 0.9293, 0.9643, 0.9928 |
| specified FOV 60° at d 200 | 0.0232675 | 0.7485 |
| focal 20, 40, 80 at d 200 | 0.0251788, 0.0198944, 0.0111906 | 0.81, 0.64, 0.36 |
| focal 40, targeted, 1000 and 5000 from the target (stored target distance 200) | 0.0286479, 0.0305896 | 0.9216, 0.9841 |
| focal 40 at d 1000: cinematic 180° at 30 fps, 90° at 30 fps, 180° at 60 fps | 0.095493, 0.0477465, 0.0477465 | 0.9216 |
| focal 40 at d 1000: video at 30 fps, latency 0 and 0.01 | 0.190986, 0.248282 | 0.9216 |
| focal 40 at d 1000 (maxdrop-em3.168): still; cinematic 180° at 24 fps; cinematic 180° at 30 fps with shutter speed 50, or with shutter offset −90 | 0.0286479; 0.119366; 0.095493, 0.095493 | 0.9216 |
| focal 40 at d 1000, mode 2 at EV 10: still, cinematic, video | 0.358098 each | 0.9216 |
| focal 40 at d 1000, video at 30 fps, ISO 375, shutter speed 50; video and cinematic at 8 fps (saved as 7), ISO 100 | 0.716197; 0.716197, 0.358098 | 0.9216 |

**In Blender.** MaxDrop's lights render as bright as V-Ray's unexposed pixel (Light Strength 1.43, "Power, measured";
the standard Omni, Spot and Direct included: the 0.705 above is the light's color), so the camera's exposure is
`scene.view_settings.exposure` = log2(factor) = 1.9924 + log2(ISO · t / N²) + 2 log2(f / v), in mode 2 8.6362 − EV +
2 log2(f / v); mode 0 is 0 stops, which MaxDrop imports as no exposure (the scene's view exposure is left as it
was). The exposure fixture: FixtureExpPhysical −2.3308 (focused at its target, 3816.08
mm), FixtureExpValue −2.5076, FixtureExpTint −5.6515, FixtureExpStored −5.0076 (these three at the 200 mm target
distance), FixtureExpOff 0; renders of the fixture's box under V-Ray's default lights, on / off, give these factors
within 0.7 % (FixtureExpOff's view misses the box).

Left out of the factor:

- Vignetting (11, 39): a pixel θ off the axis is multiplied by 1 − amount · (1 − cos⁴ θ) (amount 1 and 0.5, four
  pixels from the center to the corner of the 60° view, within 0.3 %; the 8 × 8 center mean is 0.993 of the
  unvignetted one at amount 1, 0.997 at 0.5).
- White balance (19): with exposure on, channel c is multiplied by (1 / wb_c) / the mean of the three 1 / wb, so a
  grey keeps its mean (preset 5: 0.870, 0.978, 1.152; 255 128 64: 0.430, 0.857, 1.713; the default preset 4's color
  within 0.05 %); with exposure off it does nothing.

Not measured: legacy ISO (36) at an ISO other than 100 (at 100 it changes nothing), system lighting units (38) other
than in this setup (off changes nothing), shutter offset of a still or video camera, optical vignetting, the bitmap
aperture's affect exposure, distortion, a lens file. A 1 W VRayLight sphere 1 m above the floor of a millimeter scene renders 0 exposed at the
defaults (0.0361 off; 0.00112 exposed in meters): consistent with V-Ray's light cut-off threshold (0.001 by default)
applied to the exposed contribution, not checked.

**The field of view they render with.** Free / Target: the FOV parameter. Physical with a specified FOV: that FOV
(neither zoom nor breathing; 74.9996° for 75° at zoom 1.25). Otherwise a thin lens focused at d, the focus distance
when specified, else the target distance, in millimeters through the system unit (100 cm and 1000 mm give the same):
v = 1 / (1/f − 1/d), effective focal length zoom · (f + breathing · (v − f)), FOV = 2 atan(film / (2 · f_eff)) (40
mm, 36 mm film at 5000 mm: 48.112°; breathing 0.5: 48.2832°; at 1000 mm 46.7287°, with zoom 1.5 32.1328°).
VRayPhysicalCamera: the same with a breathing of 1 (its default 200 mm target distance gives 39.598°, not the
48.455° of 2 atan(film / (2 f · zoom)) the 3ds Max to FBX rules source computes), a specified FOV without the zoom.
A targeted Physical or V-Ray camera focuses at its distance to its target node, whatever its stored target distance
(2376.92 stored, 2922.33 used in the fixture). The Physical camera's stored FOV (20) is that of the stored distance
there (73.182°, 3ds Max answers 73.287° after loading): not to be read as the rendered one. A lens shift moves the image by that fraction of its width (20 % up:
the image content 0.2 widths up) and leaves the rendered FOV as it is, but changes the FOV of `EvalCameraState`
(73.29° renders, the state says 71.39°): the oracle reads the state with the shift at 0. The tilt corrections warp
the image (keystone): Blender has nothing like it.

**Blender.** sensor_fit HORIZONTAL, so Blender's horizontal FOV is 2 atan(sensor / (2 · lens)) at any render aspect;
sensor 36 mm for Free and Target (3ds Max's render aperture width), the film width for the others; lens = sensor /
(2 tan(FOV / 2)). shift_x / shift_y = minus the shift fractions (Blender moves the frame, both in image widths with
a horizontal fit). Clipping when 3ds Max clips. Depth of field (Physical 11, V-Ray 25) on: Blender's at the focus
distance in meters (the specified focus distance, else the target distance, a targeted camera's distance to its
target node; at or below 0, or past the float range: off, a line) and the f-number (Physical 6, V-Ray 2) as its f-stop; how far Blender's blur matches 3ds Max's or V-Ray's
is not measured. A VRayPhysicalCamera's exposure in stops by the formula of "In Blender" above (mode 0: none), clamped
to Blender's −32 .. 32 (a line); with no focus beyond the focal length (or a specified FOV of 180° or more) the lens
term is left out (not measured); f-number, shutter speed or ISO at or below 0, or a mode other than 0 to 2: no
exposure, a line. The scene camera's exposure becomes the scene's view exposure (build/cameras.py). Vignetting on with
an amount, and a white balance (19) whose channel factors (1 / wb_c over the mean of the three) are off 1 by more than
1 % with the exposure imported (the default preset 4's color is within 0.05 %; a channel at or below 0 too), are lines in the report; a
Physical camera's exposure counts only under the scene's exposure control ([Exposure control](#exposure-control)). Distortion, tilt and a
multi-pass effect are lines in the report. The render size and pixel aspect go to the Blender scene, with the scene
camera, only for a file that has a camera (build/cameras.py).

## Render settings and saved views

**Render settings** live in the RenderEnvironment object `(0xEE448B23, 0)`, chunk `0x0110` / `0x2000` (maxdiff of
saves that change one setting):

| Chunk | Meaning |
|---|---|
| `0x0190` i32 | render width (pixels) |
| `0x0200` i32 | render height |
| `0x0210` f32 | pixel aspect |
| `0x05F0` i32 | present when the render view is locked (`rendUseActiveView` off): the 0-based viewport index it renders |

**Saved views** are in the `Config` stream, `0x2080` / `0x8200`: `0x8210` i32 the current layout tab, its position
among the `0x8220` layouts that follow, each after an `0x8240` i32 (0, 1, 2, 3 in the fixtures, 0 on every tab of
corpus scene B, whose current tab is the fifth: not the tab's index). A layout: `0x2800` the layout type, `0x2810` + k
viewport k (80 bytes: u32 at byte 4 the view type, 8 = a camera view; i32 at byte 76 the object index of the node a
camera view looks through), `0x2820` i32 the active viewport (−1 on a tab that is not current). In a file saved as
3ds Max 2012 (corpus scene A) `0x2080` holds the layout itself, without `0x8200`. The view 3ds Max renders is the
locked one, else the active viewport; the cameras fixture locks it on viewport 2 (CamTarget) while viewport 1
(CamFree) is active, and the oracle's `render.camera` (3ds Max's `viewport.getCamera`) is CamTarget. Both corpus
scenes are saved looking through their one camera; their cameras' fields of view equal 3ds Max's (EvalCameraState).
A view through no camera (a Perspective viewport active, the render view unlocked: the lookat fixture) makes the
first camera the scene camera, a note of the report's render line; no Config stream or layout, a damaged one,
no view index in range, an unreadable viewport record or a view through a camera not built is an issue.

## Environment

What a file holds as its environment, read back through `maxdrop/reader` and compared with what 3ds Max 2020 reports
for the loaded file (the fixtures environment and environment_owner, V-Ray 5.2 the current renderer, and
environment_sky, the default renderer; lights_standard and vray_dome too). The values the scripts set read back equal.

Five fixtures hold one environment source each (maxdrop-zuw.4.2), ambient, tint and level at their defaults, V-Ray 5.2
the current renderer but in the first, its overrides off and its image filter the default:

| Fixture | Background | Use Map (`0x0120`) | Reference 5 | Else |
|---|---|---|---|---|
| environment_color | (90, 140, 60) | 1 | empty | the Scanline Renderer |
| environment_vray_color | (70, 110, 160) | 0 | empty | |
| environment_vray_map | (200, 120, 40) | 1 | a Bitmap, spherical environment mapping, U offset 0.15 | |
| environment_dome | (200, 90, 40) | 0 | empty | an invisible VRayLight dome, (120, 170, 255) x 1.6 |
| daylight_vray | black | 1 | a default VRaySky without a manual sun node | a VRaySun 15 degrees high, turbidity 4.5, multiplier 0.6 |

**RenderEnvironment** `(0xEE448B23, 0)` (superclass `0x1010`), its references:

| Reference | Holds |
|---|---|
| 0 | the current renderer (1, 2 and 12 renderers too: the Scanline Renderer in a new scene) |
| 3, 4 | RenderElementMgr |
| 5 | the environment map; empty when there is none |
| 6 | ambient color, a Bezier Color `(0x2011, 0)` |
| 7 | background color, a Bezier Color |
| 8 | light tint, a Bezier Color |
| 9 | light level, a Bezier Float `(0x2007, 0)` |
| 11 | the exposure control; not there without one ([Exposure control](#exposure-control)) |

The colors are 0 to 1 (3ds Max's 0 to 255 divided by 255), each told apart by a save that changes it alone
(background (40, 80, 120), ambient (10, 20, 30), tint (250, 240, 200), level 1.3); a new scene's are black, black,
white and 1.0. Chunk `0x0120` of the RenderEnvironment object, a `u32`, is Use Map: 1 on. It does not follow
reference 5: environment_sky saves 0 with a VRaySky at reference 5, environment_color 1 with the slot empty (Use Map
on without a map); a new scene saves 0.

**An environment Bitmap** (environment, environment_vray_map): a Bitmap whose coordinates are of the environment kind
(MAXScript's `coords.mappingType` 1) in spherical mapping (`coords.mapping` 0). The coordinates object (superclass
UVGen, [Materials and maps](#materials-and-maps)) stores the kind in its chunk `0x9005` (1 environment) and the mapping
in `0x9009` (1 spherical, one more than MAXScript's number); both are 1 there and on the Bitmap of environment_owner's
Skylight.

**The V-Ray renderer** `(0x73BAB286, 0x77F8FD0C)` (superclass `0xF00`): 30 references, 1 its image filter, 3 to 23 and
26 to 29 its blocks 1 to 25. Its environment overrides are in block 7 (reference 9), four of the same layout
(environment, all on with colors and multipliers of their own; the GI map a VRayBitmap in spherical mapping, as a block
reference the reader resolves):

| Override | on | color | multiplier | map | map on |
|---|---|---|---|---|---|
| GI (skylight) | 60 | 61 | 62 | 63 | 64 |
| reflection / refraction | 143 | 144 | 145 | 146 | 147 |
| refraction | 249 | 250 | 251 | 252 | 253 |
| secondary matte | 340 | 341 | 342 | 343 | 344 |

A new renderer's (environment_owner, its overrides untouched): all four off, GI color (0.8, 0.9, 1), the others black,
multipliers 1, maps none and on. The environment fixture empties the image filter (`filter_kernel` undefined): blocks 2
and 3 list it at owner slot 1 in their `0x0013` (parameter 185), which `owner_slots.py` keeps for a file without
`0x0013` (maxdrop-zuw.2). Loading the file, 3ds Max shows a Lanczos filter again (V-Ray's doing, not the file's).
environment_owner keeps the default filter: a VRayLanczosFilter `(0x71605479, 0x6ADF0691)` (superclass `0x10A0`) at
the renderer's slot 1. `metadata.read` names the renderer "V-Ray 5, update 2.1".

**VRaySky** `(0x48480B4E, 0x62FF5A90)` (superclass Texmap), block 0 at reference 0 (environment_sky: values of its
own and a sun node): 0 sun node (a node reference), 1 sun turbidity, 2 manual sun node, 3 sun intensity multiplier,
4 sun size multiplier, 5 sun ozone, 6 sun water, 7 sun invisible, 10 sky model, 11 indirect horizontal illumination,
12 sun filter color, 13 ground albedo, 14 blend angle, 15 horizon offset; 8 and 9 are booleans MAXScript does not
name. The sky models, in the order of the map's list (the stored value): 0 Preetham et al., 1 CIE Clear, 2 CIE
Overcast, 3 Hosek et al., 4 PRG Clear Sky (the default). **VRaySun**, besides the parameters of [Standard and
photometric lights](#standard-and-photometric-lights): 8 water vapour, 13 indirect horizontal illumination, 21
ground albedo, 22 blend angle, 23 horizon offset (environment_sky's FixtureSkySun).

### Environment, measured

What V-Ray 5.2 does with each environment source (maxdrop-zuw.4.4; `3dsmaxbatch`; the scenes are not committed). The
setup: millimeters, 3ds Max's gamma off unless a row says otherwise, V-Ray linear color mapping, gamma 1, clamp off, no
default lights, image filter off, bucket sampler; GI on, brute force, no secondary engine; no light but the row's own.
Four cameras, each a 64 x 64 float bitmap, the mean of the 8 x 8 center pixels, `getPixels ... linear:true`: the floor
(white VRayMtl, 20 m square, from 0.9 m above), the sky straight up, the sky in a mirror (VRayMtl reflection 255, no
Fresnel) and through a refracting patch of IOR 1. The controls, first in every session: a white dome of multiplier 1
gives the floor 0.99977 ([VRayLight](#vraylight): 1.00018); in the sessions with an image file but one (the Skylight's
change of renderer), a 128 grey 8-bit PNG as the environment gives 0.5020 with the gamma off and 0.2195 with it on.

**Background and map.** Floor, sky, mirror and refraction are the same in every row:

| Environment | Value |
|---|---|
| background white; (128, 128, 128); (51, 102, 153) | 1; 0.50196; 0.2, 0.4, 0.6 |
| the last with Use Map on and an empty slot | 0.2, 0.4, 0.6 |
| a Bitmap (51, 102, 153) over a red background, Use Map on | 0.2, 0.4, 0.6 |
| the same, Use Map off | the background |
| the Bitmap's output amount 0.5; 2 | 0.1, 0.2, 0.3; 0.4, 0.8, 1.2 |
| a VRayBitmap (Auto: its sRGB curve) | 0.0331, 0.1329, 0.3185 |

With GI off the floor is black and the other three stay: the environment lights through GI only.

**Which way a map faces**, read from an image whose red is u and green is v (the image's bottom is v = 0), by cameras
20 degrees above and below the horizon. φ is the direction's angle from +X toward +Y:

| Map | u toward +X, +Y, -X, -Y | v at +20, -20 degrees |
|---|---|---|
| Bitmap, spherical | 0.751, the seam (1 = 0), 0.249, 0.500: 0.75 + φ / 2π | 0.614, 0.390 |
| Bitmap, spherical, U offset 0.15 | 0.600, 0.851, 0.098, 0.349: the offset is subtracted | the same |
| VRayBitmap, spherical, horizontal rotation 0; 30 | 0.5, 0.75, the seam, 0.25; 0.584, 0.835, 0.082, 0.333: 0.5 + φ / 2π + h / 360 (its sRGB curve undone) | the same |
| Bitmap, cylindrical | as spherical | 0.593, 0.411 |
| Bitmap, shrink-wrap | 0.5, 0.305, 0.5, 0.695 above and 0.5, 0.193, 0.5, 0.807 below | 0.697, 0.502, 0.307, 0.502 above and 0.809, 0.502, 0.195, 0.502 below |
| Bitmap, screen | 0.5 at the center of the frame, whatever the direction | 0.5 |
| Bitmap, texture coordinates (not an environment) | 0.5, its center texel, in all eight directions | 0.5 |
| VRayBitmap, spherical, its own coordinates moved: U offset 0.15, V offset 0.1, U tiling 2 or W angle 30, all of them as environment coordinates too (maxdrop-zuw.4.26) | as untouched: V-Ray ignores them; its horizontal rotation still turns it | the same |
| a dome light's Bitmap, spherical, U offset 0; 0.15 (maxdrop-zuw.4.26) | as in the slot: 0.751, the seam, 0.249, 0.500; 0.600, 0.851, 0.098, 0.349 | the same |
| a dome light's VRayBitmap, its own U offset 0.15, U tiling 2 or W angle 30 (maxdrop-zuw.4.26) | as untouched | the same |

The Bitmap's directions are a dome texture's ([VRayLight](#vraylight)). fixture_dome.png at U offset 0.15 shows
blue, white, red, green toward +X, +Y, -X, -Y above the horizon and yellow, black, cyan, magenta below, in the slot and
on a dome light alike; locked to a dome turned 90 degrees about Z it turns along (green, blue, white, red above). U tiling
2 and W angle 30 do change a Bitmap's picture, in the slot and on a dome: not drawn, a line in the report. The Scanline
Renderer draws the five projections the same way. A script that puts a Bitmap into the environment slot gets spherical
environment coordinates whatever it set before; set afterwards they stay.

**V-Ray's overrides**, over a red background (0.50196, 0, 0):

| Overrides on | Floor | Sky | Mirror | Refraction |
|---|---|---|---|---|
| none | background | background | background | background |
| GI (0, 0.4, 0); x 2 | 0, 0.4, 0; 0, 0.8, 0 | background | background | background |
| GI x 2 or x 1 with a map (0.2, 0.4, 0.6) | 0.2, 0.4, 0.6 | background | background | background |
| GI x 1, its map switched off | 0, 0.4, 0 | background | background | background |
| reflection / refraction (0, 0, 0.4); x 2 | background | background | 0, 0, 0.4; 0, 0, 0.8 | as the mirror |
| the same x 2 with a map (0.2, 0.4, 0.6) | background | background | 0.2, 0.4, 0.6 | 0.2, 0.4, 0.6 |
| refraction alone (0.2 grey), x 2, or with a map | background | background | background | background |
| reflection / refraction and refraction 0.2; x 2 | background | background | 0, 0, 0.4 | 0.2; 0.4 |
| the same, refraction x 2 with a map (0.2, 0.4, 0.6) | background | background | 0, 0, 0.4 | 0.2, 0.4, 0.6 |
| GI, reflection / refraction, refraction; with secondary matte: the same | 0, 0.4, 0 | background | 0, 0, 0.4 | 0.2 |

- An override replaces the environment for its rays; nothing adds. The camera never sees one. A map takes the place of
  the color **and** of the multiplier.
- The refraction override works only while reflection / refraction is on.
- The GI override lights over a black background too (floor 0, 0.4, 0; the rest black).
- Secondary matte: no effect found. A plane with a VRayMtlWrapper (matte surface and "matte for secondary rays"), seen
  in the mirror, shows the background with the override on or off, a color or a map (through the patch: on, a map). How
  V-Ray uses it is not known; it lights no floor.
- A map in an override faces as in the environment slot (maxdrop-zuw.4.27; a (51, 102, 153) Bitmap in the slot, so that an
  override without effect shows). The mirror and the refraction under the reflection / refraction override, and the
  refraction under the refraction override, read u 0.751, the seam, 0.249, 0.500 toward +X, +Y, -X, -Y of a Bitmap,
  0.600, 0.851, 0.098, 0.349 at U offset 0.15, and a VRayBitmap's 0.5, 0.751, the seam, 0.249 at horizontal rotation 0 and
  0.584, 0.835, 0.082, 0.333 at 30. Under the GI override a white plane tilted 45 degrees up toward each side gets the
  cosine integral of fixture_dome.png turned that way (the Bitmap rows the same with the map in the slot):

  | Map in the GI override | +X | +Y | -X | -Y |
  |---|---|---|---|---|
  | Bitmap | 0.501, 0.500, 0.707 | 0.707, 0.500, 0.501 | 0.500, 0.500, 0.293 | 0.293, 0.500, 0.500 |
  | Bitmap, U offset 0.15 | 0.345, 0.500, 0.608 | 0.608, 0.499, 0.656 | 0.655, 0.499, 0.391 | 0.392, 0.500, 0.344 |
  | VRayBitmap, horizontal rotation 0 | 0.293, 0.500, 0.500 | 0.499, 0.500, 0.707 | 0.707, 0.500, 0.501 | 0.500, 0.501, 0.294 |
  | VRayBitmap, horizontal rotation 30 | 0.332, 0.500, 0.591 | 0.591, 0.500, 0.669 | 0.669, 0.500, 0.409 | 0.409, 0.501, 0.330 |

**A Skylight**, V-Ray current: nothing. A Skylight (0, 0.4, 0) lights no floor and shows nowhere, over black or red, at
multiplier 1, 2 or 5, with "use scene environment", with a map, two of them, its shadows on, under brute force, light
cache or irradiance map; over red the floor is the background's 0.50196 (0.5 with the irradiance map). In the same
scene the Scanline Renderer gives the floor 0, 0.4, 0. The Scanline Renderer (a white Standard floor):

| Scene | Floor |
|---|---|
| a white background, an Omni of multiplier 0 (without any light 3ds Max's default lights give 0.866) | 0 (the camera sees 1) |
| a white Skylight x 1; x 0.5, over red | 1; 0.5 |
| a Skylight (0, 0.4, 0) over red | 0, 0.4, 0 |
| the same, "use scene environment", over red; over a Bitmap (51, 102, 153) | 1, 0, 0; 0.2, 0.4, 0.6 |
| the same, a white map at 70 % | 0.7, 0.82, 0.7: the map mixed over the color |

So there a Skylight's color x multiplier is the floor's value, and the environment lights nothing by itself. A mirror
and a refraction (Raytrace maps in a Standard material) show the environment, not the Skylight: over (0.50196, 0, 0)
with a Skylight (0, 0.4, 0) the refraction is 0.50196, 0, 0 and the mirror 0.45179, 0, 0, 0.9 of it, as without the
Skylight; over a Bitmap 0.2, 0.4, 0.6 and 0.9 of that. (The Scanline Renderer clips at 1. The red of the table is
255.)

More of the Skylight under the Scanline Renderer (maxdrop-zuw.4.28; its control a white Skylight x 1: 1.0000; cast shadows
on and off give the same where both were rendered):

| Skylight | Multiplier 1 | 0.5 | 1.5 |
|---|---|---|---|
| (0.6, 0, 0) under a map (0.2, 0.4, 0.6) at 100 % | 0.2, 0.4, 0.6 | 0.1, 0.2, 0.3 | 0.3, 0.6, 0.9 |
| the same map at 70 % | 0.32, 0.28, 0.42 | 0.16, 0.14, 0.21 | 0.48, 0.42, 0.63 |
| "use scene environment", over (0, 0.8, 0) | 0, 0.8, 0 | 0, 0.4, 0 | |
| the same over a Bitmap (0.2, 0.4, 0.6) | 0.2, 0.4, 0.6 | 0.1, 0.2, 0.3 | |

- The multiplier multiplies the map, the mix and the environment as it does the color.
- It lights from all around: a white surface alone under a white Skylight reads 1 facing up, sideways, 45 degrees down and
  straight down, a box from below too; with "use scene environment" under a white environment a 0.50196 grey one reads
  0.50196 in all of them. Where
  the Skylight's node stands and how it is turned changes nothing.
- Its map faces as in the environment slot. fixture_dome.png on white surfaces tilted 45 degrees up:

  | Map | +X | +Y | -X | -Y |
  |---|---|---|---|---|
  | Bitmap | 0.500, 0.500, 0.707 | 0.707, 0.500, 0.500 | 0.500, 0.500, 0.293 | 0.293, 0.500, 0.500 |
  | Bitmap, U offset 0.15 | 0.345, 0.500, 0.608 | 0.608, 0.500, 0.656 | 0.656, 0.500, 0.392 | 0.392, 0.500, 0.345 |

  These are the cosine integrals of the image turned as in the slot, and V-Ray's under the GI override above. A
  VRayBitmap at horizontal rotation 0 and 30 follows its rule of the slot, its own U offset 0.15, U tiling 2 and W angle
  30 without effect, a Bitmap of U offset 0.15 taken by "use scene
  environment" gives the same as the Skylight's own.

**A Skylight under Corona 12**: nothing (maxdrop-zuw.4.28). A Skylight (0, 0.4, 0) over black and over (0.50196, 0, 0), at
multiplier 1 and 5, without cast shadows, with "use scene environment" and with a map leaves a white patch, a mirror, a
refraction and the camera as without it; a CoronaLight in the same scene lights the patch.

**A dome and the environment**, a dome (0, 0, 0.4) over the red background:

| Dome | Floor | Sky | Mirror | Refraction |
|---|---|---|---|---|
| visible | 0, 0, 0.4 | dome | dome | dome |
| invisible | 0, 0, 0.4 | background | dome | background |
| affect diffuse off | background | dome | dome | dome |
| affect reflections off | 0, 0, 0.4 | dome | background | dome |
| affect specular off | 0, 0, 0.4 | dome | black | dome |
| off | background | background | background | background |
| visible, GI and reflection / refraction overrides 0.2 | 0, 0, 0.4 | dome | dome | dome |
| invisible, the same overrides | 0, 0, 0.4 | background | dome | 0.2 |
| visible, reflection / refraction 0.2 and refraction (0, 0.4, 0) | 0, 0, 0.4 | dome | dome | dome |
| invisible, the same two | 0, 0, 0.4 | background | dome | 0, 0.4, 0 |
| invisible, the same two, affect reflections off | 0, 0, 0.4 | background | 0.2 | 0, 0.4, 0 |
| invisible, the same two and GI (0.4, 0.4, 0), affect diffuse off | 0.4, 0.4, 0 | background | dome | 0, 0.4, 0 |

The environment does not add to a dome: a dome replaces it, override or not, for the rays the dome serves, and the
rays it leaves (an invisible dome's camera and refraction rays, diffuse switched off, reflections switched off) get
what they would without it. Over a map the same (an invisible dome: the sky and the refraction show the map). A dome
with GI off still lights the floor (0.3997).

**Ambient (51, 102, 153), tint (255, 128, 64), level 0.5**, each changed alone:

| Lit by | Ambient | Tint | Level |
|---|---|---|---|
| V-Ray: the background, a map, the GI override, a VRayLightMtl floor | nothing | nothing | nothing |
| V-Ray: a VRaySun | nothing | nothing | nothing |
| V-Ray: an Omni, a dome or a sphere VRayLight in the default units | nothing | multiplies | multiplies |
| V-Ray: a sphere VRayLight in W | nothing | its color, the mean of the three channels kept (0.36081 to 0.61751, 0.30997, 0.15498) | nothing |
| Scanline: a Skylight | adds 0.2, 0.4, 0.6 to the floor | multiplies | multiplies |
| Scanline: the background, without a Skylight | the floor 0.2, 0.4, 0.6 | nothing | nothing |

The dome's sky and mirror take the tint and the level too. V-Ray lights nothing with the ambient color alone.

**Gamma.** The internal value of the environment is that of any swatch or image ([Scene gamma](#scene-gamma)), the
same on the floor and in the sky:

| Source, 128 grey | gamma off | gamma on (input 2.2) |
|---|---|---|
| background, GI override color | 0.50196 | 0.50196 |
| Bitmap in the slot or in the GI override | 0.50196 | 0.21952 |
| VRayBitmap Auto | 0.21586 | 0.21586 |

A map of light and dark parts (maxdrop-zuw.4.26), the white floor under a Bitmap in the slot; its directions are the same
in both:

| Bitmap | gamma off | gamma on (input 2.2) |
|---|---|---|
| fixture_dome.png (each channel 0 or 1), U offset 0.15 | 0.4998, 0.5002, 0.5000 | the same |
| a ramp, red u, green v | 0.4996, 0.7529, 0 | 0.3135, 0.5504, 0 |

With the gamma on V-Ray decodes the image first and adds up the light, as the World does.

**What that means for the World** (one source per kind of ray; the values are V-Ray's pixels, and a Cycles floor under a
World of strength S is S: [VRayLight](#vraylight), derived here, not rendered):

- V-Ray dome light: as today with its three affect switches on, but for two things: an invisible dome's refraction
  shows the environment, or the override that serves it, and the tint and the level multiply a dome in the default
  units, for every ray. With a switch off V-Ray does otherwise than the World of 1.2.0 (what MaxDrop makes now: [The
  World MaxDrop makes](#the-world-maxdrop-makes)): with diffuse off the environment (or the GI override) lights the
  floor, with reflections off the mirror shows the environment (or its override), with specular off the mirror is
  black. A dome of multiplier 1 in the default units and a white background are the same light: the World's strength
  is the background's value x 1500 / (683 π) x Light Strength.
- V-Ray's overrides: GI for the diffuse rays, reflection / refraction for the glossy and the transmission rays,
  refraction for the transmission rays when the one before is on too: color x multiplier, or the map without the
  multiplier. The camera, and the rays whose override is off, get the environment.
- Corona's own environment: not a V-Ray source; [Corona lights, measured](#corona-lights-measured).
- Skylight: V-Ray does otherwise, it ignores one; with V-Ray current the environment is the World and the Skylight a
  dropped light. Under the Scanline Renderer it is color x multiplier (its map mixed in by its amount, or the
  environment in "use scene environment") for the diffuse rays only: the camera, a mirror and a refraction get the
  environment.
- 3ds Max's environment: the map with Use Map on, else the background, for every ray at its own value; under the
  Scanline Renderer not for the diffuse rays. Ambient, tint and level change nothing in it. In a gamma-off scene the
  camera's rays need the value decoded, as a dome's do (maxdrop-6n0.6.21, [Scene gamma](#scene-gamma)).

The checks: fixture_dome.png lights the floor 0.5006, 0.5000, 0.4997 with brute force, the same with V-Ray's default
engines (brute force and light cache), 0.4965, 0.4966, 0.4980 with the irradiance map, and 0.4999, 0.5000, 0.4999 with
four times the pixels and the subdivisions; the background (51, 102, 153) 0.2, 0.4, 0.6 with that sampling and with the
light cache. Not measured: a Bitmap's V offset, mirror and real-world scale in the environment; the secondary matte
override where it does something; a rough reflection; a map in the environment other than an image, one behind a [Color
Correction](#a-map-behind-a-color-correction-in-the-environment-measured) and a [VRaySky](#daylight-measured) (one in
the GI override, x 3, lights the floor as in the slot: the multiplier is ignored there too).

### A map behind a Color Correction in the environment, measured

environment_wrapped: [environment_vray_map](#environment-measured)'s scene with a Color Correction over the Bitmap of
fixture_dome.png (spherical environment mapping, U offset 0.15) in the slot, hue shift 40, saturation -40, brightness
10, and another one in V-Ray's GI override, hue shift -60, saturation -80, brightness -10. V-Ray 5.2, gamma off, the
cameras of the section above; the background is taken 20 degrees above the horizon, the floor is white
(`tools/fixtures/environment_wrapped.ms`, its sidecar). The control, both Bitmaps under Color Corrections at their
defaults, gives the numbers of the Bitmaps alone to the last digit.

| | without, or at defaults | with the fixture's |
|---|---|---|
| background toward +X | (0, 0, 1) | (0.7, 0.3, 0.9) |
| background toward -X | (1, 0, 0) | (0.9, 0.7, 0.3) |
| background toward -Y | (0, 1, 0) | (0.3, 0.9, 0.7) |
| floor, the GI override on | 0.5000, 0.5001, 0.4999 | 0.5458, 0.5458, 0.5458 |
| floor, the GI override off | 0.5000, 0.5001, 0.4999 | 0.7456, 0.7463, 0.7459 |

V-Ray corrects the image in each direction by the rule of a Color Correction in a material (the HSL hue and saturation,
then the brightness added), for the camera and for the light, and an override's own correction serves its rays. The
floor is the mean of the corrected image over the sky: the image's texels interpolated, then corrected, give 0.7451,
0.7458, 0.7454 and 0.5453 in Python, within 0.0006. The correction of the mean color, 0.5 grey, would give 0.6 and 0.4:
a World has to correct the Environment Texture's color, not the light's. Nothing is clamped at 1: the image's white is
1.1 in the slot, and a white of 1 would give the floor about 0.72.

*MaxDrop today* leaves such a map out with a line: the background color stands in for the slot's, an override's color
times its multiplier for the override's.

Seen only in files not committed, at the root of the environment map in use (the slot unless said): a Color Correction
in 24 scenes, over a Bitmap in screen mapping in 21 of them, over a VRayBitmap in spherical mapping in 2, over a
VRaySky in 1; a Bitmap in screen mapping without one in 3; CoronaColorCorrect in 2, over a CoronaSky and over a Color
Correction of a VRaySky; one each of VRayColor, Gradient Ramp, a Mix of a VRaySky and a Bitmap, a VRayCompTex of a
VRayBitmap and a VRayColor. In V-Ray's overrides, counted one by one: RGB Tint in 3, two over a VRaySky and one over a
VRayBitmap, a Mix in 3 (two of a VRaySky and a Bitmap, one of two VRayBitmaps), an Output over a VRayBitmap and a Color
Correction over a Mix in 1 each. Reading through a Color Correction alone would bring in 2 of its 24 scenes: 21 images
behind one are in screen mapping.

### The World MaxDrop makes

A source per kind of ray (maxdrop-zuw.4.8, maxdrop-zuw.4.9, `convert/environment.py`, a Skylight
`convert/skylight.py`; the build `build/world.py`).
"Background" in the table is the environment: its map when that is converted, else the background color.

| | Camera | Diffuse | Glossy | Transmission |
|---|---|---|---|---|
| background, V-Ray or Corona current | background | background | background | background |
| background, the Scanline Renderer or another one (a line for that) current | background | none | background | background |
| visible dome | dome | dome | dome | dome |
| invisible dome | background | dome | dome | background |
| dome with affect diffuse off | dome | background, as without the dome | dome | dome |
| dome with affect specular and reflections off | dome | dome | background | dome |
| V-Ray current, GI override on | background | the override | background | background |
| V-Ray current, reflection / refraction override on | background | background | the override | the override |
| the same with the refraction override on | background | background | reflection / refraction | refraction |
| the Scanline Renderer current, a Skylight on | background | the Skylight | background | background |
| Corona current, its direct override on | the override | background | background | background |
| Corona current, its reflections override on | background | background | the override | background |
| Corona current, its refractions override on | background | background | background | the override |

- The background is the color through the swatch rule, x 1500 / (683 π) W/m²/sr (V-Ray and Scanline), x 1 under Corona
  ([Corona lights, measured](#corona-lights-measured)), x Light Strength: V-Ray's pixel at the default 1.43, Corona's at
  1 (1.43 times it at the default). With the gamma off the camera sees the value decoded, as a dome's.
- A black background is no source, as every new scene has one: without a dome, a converted map, one of
  V-Ray's or Corona's overrides or a Skylight that lights no World is made (the scene keeps its own, no line), and a
  dome's World is what its switches say, glass showing the dome also when it is invisible (V-Ray shows the black there).
- A map in use (Use Map on, a map at reference 5) that is a Bitmap or a VRayBitmap in spherical environment mapping is
  the environment, over a black background too. Its image is converted as a dome's texture ([VRayLight](#vraylight): the
  turn, the Output's amount, the gamma rule), at the strength of a white background, in the world's frame. A Bitmap's
  U offset is subtracted from u, as V-Ray does above, on a dome's Bitmap too (maxdrop-zuw.4.26); its V offset, tiling,
  mirror and angles are a line. No fixture has a VRayBitmap in the slot: its rule is the measured row above, its own
  coordinates, which V-Ray ignores, are not used and no line. Under Corona a map has the background's strength and
  V-Ray's directions, as Corona 12 renders it ([Corona lights, measured](#corona-lights-measured), maxdrop-zuw.4.26).
- Another mapping (a line naming it: V-Ray shows a Bitmap in texture coordinates as its center texel, a screen one by
  the frame) or another class of map (a line naming it) is not converted, and the background color stands in for it. So
  it does, with a line, for an image that is not found or does not load; a black one then leaves the scene its World.
- V-Ray's overrides (maxdrop-zuw.4.10; the renderer's block 7 above) stand between the dome and the environment: the
  rays a dome serves see the dome, the camera never sees an override. Strength: the color x the multiplier in a white
  background's unit, or the map alone, its multiplier left out. Its map is converted as the environment's (a Bitmap or a
  VRayBitmap in spherical mapping), with the same directions, a Bitmap's U offset too, as V-Ray's (above,
  maxdrop-zuw.4.27). Another map, or an image that is not there: the color x the
  multiplier and a line. An override that is on and black makes its rays see black, but when the environment and every
  override are black no World is made. A line each: the secondary matte override, a refraction override without the
  reflection / refraction one, an override a dome hides. A block without an override's five ids at their types (bool,
  color, float, texture map, bool) has none.
- With an override or a Skylight over a black environment and no dome the rays without a source see black.
- A Skylight (maxdrop-zuw.4.11, `convert/skylight.py`) with the Scanline Renderer current feeds the diffuse rays, as
  measured above; a dome that serves them comes first (a line). The first Skylight node that is on is the light (a black
  one too: the next one is not used in its place), another one, an instance too, a line, one that is off nothing. Its
  strength: the color x the multiplier in a white background's unit. Its map, a Bitmap or a VRayBitmap in spherical
  environment mapping, is mixed over the color by its amount a, a x map + (1 - a) x color (the 70 % row above); another
  map, or an image that is not there, is a line, and the color stands in for it. In scene environment mode the
  environment's map or background color x the multiplier, its own color and map left out. A black one is a line and no
  source. With V-Ray or Corona current, which render nothing for a Skylight, and with another renderer, where what it does
  is not known, each Skylight that is on is not built (a line). Its light comes from all around, as a spherical dome's, and
  its map faces as the environment slot's, a Bitmap's U offset included, both as measured above (maxdrop-zuw.4.28).
- A VRaySky in use (maxdrop-zuw.4.14, `convert/vraysky.py`) is the environment too, over any background: Blender's Sky
  Texture ([Blender's Sky Texture, measured](#blenders-sky-texture-measured)), its sun turned to the one the sky
  follows ([Which sun](#daylight-measured)): the last VRaySun made that is on, all its settings but the filter color,
  or the node of "manual sun node" with the sky's own settings. "The last made" has the highest node handle (`0x0A32`,
  [Nodes](#nodes)); no fixture has two suns; several are a line. Preetham and Hosek are Blender's own models, with the
  turbidity and the ground albedo; PRG Clear Sky, CIE Clear and CIE Overcast get its physical sky (Nishita on 4.x,
  Single Scattering on 5.x), a line. No disc: the VRaySun is a light.
- The sky's strength: a white background's unit x the intensity multiplier x (V-Ray's floor / Blender's at strength 1),
  so the ground gets V-Ray's light, E above, whatever the model; the two CIE skies' is the indirect horizontal
  illumination at every height from 2 degrees up, the lowest rendered. Between the measured heights with the sun up,
  and between the turbidities, that quotient is interpolated, not V-Ray's light: with each row from 2 to 60 degrees
  left out in turn the light is met within 5 % at turbidity 2.5 (PRG Clear Sky, Preetham; the light itself
  interpolated: within 21 %), Preetham's row of 30 degrees within 6 % at the others, with a turbidity left out within
  5.5 %; the row at 0 within 9 %. Below the horizon the logarithm of V-Ray's light is interpolated (the quotient there
  rises from 1.7 at -2 degrees to 9.8 at -5 and would brighten the ground as the sun sinks): with the row at -2 left
  out it is met within 26 %. Below the lowest measured height (2 degrees for Preetham, Hosek and CIE, 10 for the
  turbidities other than 2.5, -5 for PRG Clear Sky) and above the highest (60 for those turbidities) that row's
  quotient counts. For Hosek the quotient is the same at every height and turbidity (181.1 to 183.1), and a white
  ground raises the floor at 45 degrees 1.47 times in both: it is V-Ray's sky in other units. Only the mean of the
  three channels is met.
- A line each when the World shows the sky: a blend angle, a horizon offset, a ground albedo other than 0.2 without
  Hosek (V-Ray's PRG floor is 1.46 times as bright over a white ground), a colored one with it, the turbidity of a CIE
  sky, the own filter color of a sky with a manual node. A sky that follows no sun, as the scene has none, is not made
  (V-Ray draws one whose settings are not known) and the background color stands in for it, a line; a manual node with
  none picked is a sun straight above, a line. An intensity multiplier of 0, or a CIE sky without illumination, is a
  black sky: no World.
- With the gamma off the camera sees the sky as light, not decoded as a color is: the sun and the ground it lights are
  light too, and a sky's values (up to some hundreds) decoded before the camera's exposure would be white. A VRaySky in
  one of V-Ray's overrides or as a Skylight's own map is not converted. Under Corona a VRaySky is taken as the
  background is, not measured.
- Under Corona (maxdrop-zuw.4.18; the renderer's block 0, [Corona lights](#corona-lights)) "background" is what
  `bg.source` names: 0 and 3 3ds Max's environment, 1 Corona's own (`bg.color`, or the map in `bg.texmap` when 1013 is
  on), and then 3ds Max's color and slot map count for nothing, without a line. 2, LightMix's multiple maps, and a value
  that is not known are a line and no source; LightMix keeps the overrides, each `bg.mapCount` times as bright, as
  measured (maxdrop-zuw.4.30), with an unknown value they are a line too. A count of 0 is no World; one that cannot be
  read, is negative or above 100 counts as 1. A line each. The three overrides count over 3ds Max's environment as over
  Corona's own, as measured ([Corona lights, measured](#corona-lights-measured)); each serves its own rays alone, unlike
  V-Ray's reflection / refraction one, and none lights a surface. White, the environment's and an override's, is 1
  W/m²/sr x Light Strength; the camera sees a direct override with the gamma off as a background, the value decoded. A
  map there and in an override is converted as the environment's, as bright and turned as Corona renders it
  (maxdrop-zuw.4.30). Another map, or an image that is not there: the color, a line. A renderer whose block has no 1057
  of type 1 (another Corona) is a line, and 3ds Max's environment is used, without overrides.
- A CoronaSky in use under Corona (maxdrop-zuw.4.19, `convert/coronasky.py`), in the environment slot or in `bg.texmap`,
  is the environment as a VRaySky is: Blender's Sky Texture without a disc, turned to its sun, the one Corona took when
  it last rendered (measured, maxdrop-zuw.4.30). Automatic (110 is 0): of the CoronaSuns that are on, the hidden ones
  (the node's flag, its layer's or that of a layer above, which was not rendered) only when no other is, the one 111
  names; when it names none of them the first in scene order, a line with several. A sun switched on or off after that
  render can change Corona's pick, which the file does not show. By hand: the CoronaSun in 109; none there, or a node
  that is none, as automatic, a line. A CoronaSun that is off, all of them when automatic, and a scene without one (or
  with none that can be read) are a sun straight above, a line. Under another renderer a CoronaSky is a line.
- Its strength: a white environment's unit x the intensity multiplier x (Corona's floor / Blender's at strength 1).
  Preetham is 16.64 to 16.73 and Hosek & Wilkie 108.0 to 109.1 times Blender's from 90 degrees to below the horizon and
  at turbidity 2, 2.5, 3.5, 5 and 10: the same skies in other units, so the turbidity (2 to 10) and Hosek's ground
  albedo (the mean of the ground color, within 3 %) are left to Blender's model. PRG Clear Sky gets the physical sky (a
  line) at Corona's floor by height and turbidity, held past the ends of its range, 1.81 and 4.89 (Corona's
  documentation; the floors at 1.7, 5 and 10 are theirs within 0.6 %); its turbidity and its ground color change the
  strength alone (a line each), the ground color by the shares above, linear between black, 0.2 and white (within 2 % of
  the grounds rendered). Rawa-fake gets the physical sky at its one floor, whatever the height and turbidity. Between
  the heights the quotient is interpolated.
- A line each when the World shows the sky: a horizon blur, an altitude, a volume effect, clouds, contrails or an "affect
  ground" that is not a new CoronaSky's (0, 0, off, off, off, on: the class dump of maxdrop-zuw.1, Corona 12), a colored
  ground with Hosek & Wilkie, Rawa-fake's colors and amounts. A
  CoronaSky in one of Corona's overrides or in LightMix's list is not converted.
- With Use Map off a map counts for nothing. An ambient color, a tint, a level that are not the
  defaults, an animated value, a background a dome hides and a dome that feeds no ray are a line each.
- One affect switch of the two for glossy rays keeps the dome in them, as before (V-Ray's specular off: a black mirror).

Blender side, rendered with a color per kind of ray on 4.2.23, 4.5.16 and 5.2: the Light Path node tells camera rays,
then Is Glossy Ray (reflections and refractions), then Is Reflection Ray. Cycles gives each surface its own source on
all three. When a source is not one color in every direction (an image, a hemisphere), Cycles samples the World as a
light without a kind of ray and takes the last branch, the diffuse one: a rough mirror (roughness 0.4) then got an
eighth of its light from the diffuse source with images (0.125, on all three), a fifth with a hemisphere (0.2, on
5.2), none with plain colors. EEVEE has one lookup for reflections and refractions, so glass shows the mirrors'
source; in 4.2 and 4.5 the diffuse light comes from it too. EEVEE ignores the switched-off kinds
(`cycles_visibility`). environment_vray_color over a white diffuse plane, Cycles 5.2: 0.0612, 0.1559, 0.3514, as sRGB
0.2745, 0.4313, 0.6274, V-Ray's (70, 110, 160) / 255 times 0.9998. environment_vray_map, Cycles 5.2 (maxdrop-zuw.4.9):
the sky toward +X, +Y, -X, -Y is blue, white, red, green at +20 degrees and yellow, black, cyan, magenta at -20, as in
V-Ray, 0.9997 where that is 1. The white floor: 0.4932, 0.4873, 0.4933, and 0.4999, 0.4998, 0.4998 with the Environment
Texture's Closest interpolation (the Linear one, which MaxDrop leaves on, darkens the borders between the colors of this
64 pixel wide image). V-Ray's numbers are 0.5006, 0.5000, 0.4997, the same half of an image of 0 and 1. But the scene's
gamma is off, so V-Ray's 0.5 is a displayed value, 0.214 as light: against that the World's floor is 2.3 times as bright
(0.735 as sRGB). It is the difference of [Scene gamma](#scene-gamma): V-Ray adds up the stored values, the World the
decoded ones, which agree for an image of one value and not for one of light and dark parts. The sky, mirror and glass
agree. With the gamma on V-Ray decodes the image first ([Scene gamma](#scene-gamma)), so its floor is the World's
(maxdrop-zuw.4.26): 0.4998, 0.5002, 0.5000 under this image, and under a ramp 0.3135, 0.5504 where Cycles 5.2 gives the
import 0.3102, 0.5431 (V-Ray decodes by the power 2.2, Blender by the sRGB curve).

A dome light's Bitmap of U offset 0.15 (fixture_dome.png), Cycles 5.2 (maxdrop-zuw.4.26): the sky toward +X, +Y, -X, -Y
is blue, white, red, green above and yellow, black, cyan, magenta below, and locked to the dome turned 90 degrees about Z
green, blue, white, red above, as in V-Ray.

The fixture environment, Cycles 5.2 (maxdrop-zuw.4.10), a white diffuse plane, a mirror, an IOR 1 refraction and the
sky, the images of its maps missing, so each source is a color. Read as with the gamma on (the swatches at their stored
values, V-Ray's pixels): the floor 0.3999, 0.7331, 1.3329 against (60, 110, 200) / 255 x 1.7 = 0.4, 0.7333, 1.3333;
the mirror 0.4704, 0.3528, 0.2352 against 0.4706, 0.3529, 0.2353; the refraction 0.1724, 1.7241, 0.7758 against 0.1725,
1.7255, 0.7765; the sky 0.1568, 0.3136, 0.4704, the background. With a (51, 102, 153) image as the GI map the floor is
0.0331, 0.1328, 0.3185, V-Ray's VRayBitmap (0.0331, 0.1329, 0.3185) without the 1.7. As the file is, with the gamma off,
the colors are decoded and the multiplier stays linear, as a dome's: the floor is 0.0768, 0.2650, 0.9816, as sRGB 0.307,
0.552, 0.992 where V-Ray shows 0.4, 0.733, 1.333; at multiplier 1 the two agree. EEVEE: in 5.2 the floor has the GI
override's light (0.0762, 0.2617, 0.9688) and glass the mirrors' source; in 4.2 and 4.5 the floor has the mirrors'
source too (0.344, 0.182, 0.076), so a GI override alone over a black environment lights nothing there.

The sky of daylight_vray, Cycles 5.2 (maxdrop-zuw.4.14), its sun light hidden, a white diffuse plane, Light Strength
1.43: 3.020, 3.797, 4.953, the mean 3.923. V-Ray's floor at 15 degrees is not measured; half way between its rows of 10
and 20, x 0.6, is 3.860 (1.016 of it). At measured heights, where the rule meets V-Ray's row by construction (this
checks the units, the wiring and Blender's table), the sun of the same file moved: the mean is 0.9997, 0.9996 and
0.9997 of V-Ray's at 10, 20 and 45 degrees (PRG Clear Sky), 1.0006 with Hosek at 30, 1.0063 with Hosek of turbidity 5
at 60, 0.9999 and 0.9997 with Preetham at 30 and with turbidity 10 at 60, 0.9996 with CIE Clear at 30. By channel PRG
Clear Sky at 45 degrees is 5.144, 6.433, 9.184 against 0.6 x (8.162, 10.53, 15.92) = 4.897, 6.318, 9.552.

The Corona fixtures, Cycles 5.2, Light Strength 1, every object and light hidden. corona_lights (maxdrop-zuw.4.18), a
white diffuse plane, a mirror, an IOR 1 refraction and the sky: 1.000 of `bg.color`, the reflections, the refractions and
the direct override, decoded (the file's gamma is off), in every channel. corona_environment's floor
(maxdrop-zuw.4.19), the sun at 20 degrees, a row, x 0.7: the mean is 1.0028 of Corona's Hosek & Wilkie with the turbidity
and the ground color read as 2.5 and 0.2, 0.9989 of its PRG Clear Sky, 1.0004 of its Preetham; by channel Hosek is 2.691,
4.066, 6.109 against 2.697, 4.082, 6.052, PRG Clear Sky 2.783, 3.485, 4.671 against 2.756, 3.366, 4.831. As the file is
(turbidity 3.5, a ground of 0.301) the floor is 3.516, 4.776, 6.521, 1.010 of Corona's mean. With other skies in its
place (maxdrop-zuw.4.30; 17 floors: PRG at the ends of its range, at 2, 0 and -2 degrees and over black and white,
Rawa-fake at 90, 20 and 0, Preetham and Hosek at other turbidities) the mean is within 1 % of the rows of [Corona
lights, measured](#corona-lights-measured), 2.5 % for Hosek over white.

The Skylights, Cycles 5.2 (maxdrop-zuw.4.11), a white diffuse plane. Read as with the gamma on: environment_sky's floor
is 1.1761, 1.2937, 1.4995 against (200, 220, 255) / 255 x 1.5 = 1.1765, 1.2941, 1.5, lights_standard's 0.6648, 0.6648,
0.6998 against (0.95, 0.95, 1) x 0.7 = 0.665, 0.665, 0.7, 0.9997 of it; the camera sees black. As the files are, with the
gamma off, the color is decoded and the multiplier stays linear, as a dome's: 0.8661, 1.0732, 1.4995, as sRGB 0.939,
1.032, 1.194 where the Scanline rule gives 1.1765, 1.2941, 1.5 (it clips at 1), and 0.6228, 0.6228, 0.6998, as sRGB
0.811, 0.811, 0.854 where it gives 0.665, 0.665, 0.7. A map is mixed in as light there too.

### Daylight, measured

V-Ray 5.2 renders of a VRaySun and a VRaySky by the sun's height (maxdrop-zuw.4.5; `3dsmaxbatch`; the scenes are not
committed). The setup: millimeters, 3ds Max's gamma off, V-Ray linear color mapping, gamma 1, clamp off, no default
lights, image filter off, bucket sampler; a white VRayMtl floor 20 m square; a Targetcamera 0.9 m above it, FOV 60
degrees, no exposure; a 64 x 64 float bitmap, the mean of the 8 x 8 center pixels, `getPixels ... linear:true`. GI on
(brute force, no secondary engine) for the sky; it changes nothing for the sun alone (the zenith alike on and off). The
control, first in every session: a sun of multiplier 1 at the zenith renders 80.389, 66.537, 58.516; the mean of the
three, 68.48, is the 68.5 of [Power, measured](#standard-and-photometric-lights).

A pixel p is 1500 p lx or 1500 p / 683 W/m² on the floor, the channels taken alike: the sun's zenith mean is 102.7 klx
or 150.4 W/m². A Blender sun of that strength at Light Strength 1.43 renders p (derived, not rendered).

The defaults of a new VRaySun and VRaySky: sky model 4 (PRG Clear Sky), turbidity 2.5, ozone 0.35, water vapour 2,
ground albedo (51, 51, 51), blend angle 0.5, horizon offset 0, size and intensity multiplier 1, color mode 0, filter
white, indirect horizontal illumination 25000.

**The sun alone**, by its height in degrees: the horizontal floor, and the floor turned to face the sun (that times the
sine of the height is the horizontal value within 0.15 % down to 1 degree). "Strength" is the mean of the three facing
channels over the zenith's, "color" the facing channels over their mean.

| Height | Model 4: floor | facing the sun | strength | color | Models 0 to 3: floor | facing the sun | strength | color |
|---|---|---|---|---|---|---|---|---|
| 90 | 80.39 66.54 58.52 | 80.39 66.54 58.52 | 1.0000 | 1.174 0.972 0.854 | 77.07 63.59 51.33 | 77.07 63.59 51.33 | 1.0000 | 1.204 0.994 0.802 |
| 80 | 79.35 65.96 57.52 | 80.57 66.97 58.4 | 1.0025 | 1.174 0.976 0.851 | 75.67 62.37 50.22 | 76.84 63.33 51 | 0.9956 | 1.206 0.994 0.800 |
| 70 | 74.8 61.63 53.82 | 79.6 65.58 57.27 | 0.9854 | 1.179 0.972 0.849 | 71.51 58.72 46.93 | 76.1 62.49 49.94 | 0.9820 | 1.211 0.994 0.795 |
| 60 | 68.47 56.2 48.06 | 79.06 64.9 55.5 | 0.9709 | 1.189 0.976 0.835 | 64.73 52.8 41.61 | 74.75 60.97 48.04 | 0.9571 | 1.220 0.995 0.784 |
| 50 | 58.29 47.8 40.57 | 76.09 62.39 52.96 | 0.9319 | 1.192 0.978 0.830 | 55.57 44.82 34.5 | 72.54 58.51 45.04 | 0.9171 | 1.236 0.997 0.767 |
| 45 | 53.17 42.77 35.83 | 75.19 60.48 50.67 | 0.9070 | 1.211 0.974 0.816 | 50.19 40.16 30.39 | 70.98 56.79 42.98 | 0.8893 | 1.247 0.998 0.755 |
| 40 | 47.22 37.69 31.04 | 73.46 58.64 48.29 | 0.8780 | 1.222 0.975 0.803 | 44.35 35.11 26 | 69 54.63 40.44 | 0.8545 | 1.262 0.999 0.740 |
| 30 | 34.03 26.12 20.48 | 68.06 52.24 40.96 | 0.7849 | 1.266 0.972 0.762 | 31.55 24.17 16.7 | 63.09 48.33 33.4 | 0.7543 | 1.307 1.001 0.692 |
| 25 | 27.18 20.49 15.28 | 64.32 48.49 36.15 | 0.7251 | 1.295 0.976 0.728 | 24.76 18.46 12.06 | 58.58 43.68 28.53 | 0.6812 | 1.344 1.002 0.654 |
| 20 | 20.08 14.4 10.15 | 58.71 42.09 29.67 | 0.6350 | 1.350 0.968 0.682 | 17.88 12.8 7.671 | 52.28 37.42 22.43 | 0.5840 | 1.399 1.001 0.600 |
| 15 | 13.02 8.762 5.529 | 50.31 33.85 21.36 | 0.5136 | 1.430 0.962 0.607 | 11.16 7.463 3.873 | 43.11 28.84 14.96 | 0.4527 | 1.488 0.995 0.517 |
| 10 | 6.353 3.739 1.91 | 36.59 21.53 11 | 0.3364 | 1.588 0.935 0.477 | 5.081 2.979 1.158 | 29.26 17.16 6.666 | 0.2764 | 1.654 0.970 0.377 |
| 7 | 2.984 1.482 0.5804 | 24.48 12.16 4.762 | 0.2015 | 1.774 0.881 0.345 | 2.192 1.098 0.2926 | 17.99 9.008 2.4 | 0.1531 | 1.836 0.919 0.245 |
| 5 | 1.28 0.5242 0.1403 | 14.69 6.015 1.609 | 0.1086 | 1.975 0.809 0.216 | 0.856 0.3549 0.05524 | 9.821 4.072 0.6337 | 0.0757 | 2.028 0.841 0.131 |
| 3 | 0.2609 0.07255 0.007416 | 4.985 1.386 0.1417 | 0.0317 | 2.296 0.638 0.065 | 0.1595 0.04629 0.0005901 | 3.048 0.8844 0.01127 | 0.0205 | 2.319 0.673 0.009 |
| 2 | 0.05797 0.011 0 | 1.66 0.315 0 | 0.0096 | 2.521 0.479 0.000 | 0.03752 0.007854 0 | 1.074 0.2249 0 | 0.0068 | 2.481 0.519 0.000 |
| 1 | 0.003393 0.000275 0 | 0.1941 0.01574 0 | 0.0010 | 2.775 0.225 0.000 | 0.003706 0.0004374 0 | 0.212 0.02503 0 | 0.0012 | 2.683 0.317 0.000 |

- At 0 and below the horizon (-2 and -5 rendered) the floor is black and a surface facing the sun gets less than
  0.0007 (model 4) or 0.025 (the others). The columns of models 0 to 3 are model 3's; at 45 and 10 degrees all four
  give the same sun.
- **For a rule:** a Blender sun shines on a surface facing it, so its strength is 1500 / 683 times the facing column,
  per channel, times the intensity multiplier: the zenith mean 150.4 W/m² (model 4) or 140.6 (models 0 to 3) times
  "strength" times "color". Linear interpolation between the rows, each row left out in turn,
  is off by at most 0.033 of the zenith's red (at 15 degrees; the kept table has half that spacing); interpolating
  the logarithm is worse (0.056). MaxDrop's rule (`convert/lights/sun.py`, maxdrop-zuw.4.13) is this table, the facing
  columns; up to 1.2.0 every sun had 146.4 W/m² (the rules source's 100 klx / 683) and its filter color.
- **Turbidity** moves models 0 to 3 only (model 4 renders the same at 2 to 10, and with any ozone and water vapour). At
  2.5 the table; at another turbidity T each channel is multiplied by exp(-k m (T - 2.5)), k = 0.083, 0.104 and 0.137
  (red, green, blue), m the air mass 1 / (sin h + 0.50572 (h + 6.07995)^-1.6364), h in degrees: within 0.011 of the
  zenith's red for T 2 to 10 and heights 5 to 90, and for T 20 at the four heights below (model 3; model 0 gives the
  same at 45 degrees for 2, 4.5 and 10). The floor under model 3:

| Turbidity | 90 degrees | 45 degrees | 20 degrees | 10 degrees |
|---|---|---|---|---|
| 2 | 80.18 66.89 54.82 | 53.1 43.14 33.37 | 20.13 14.86 9.324 | 6.435 3.997 1.707 |
| 2.5 | 77.07 63.59 51.33 | 50.19 40.16 30.39 | 17.88 12.8 7.671 | 5.081 2.979 1.158 |
| 3 | 74.08 60.46 48.06 | 47.43 37.38 27.68 | 15.87 11.02 6.307 | 4.004 2.219 0.7818 |
| 5 | 63.15 49.37 36.89 | 37.77 28.02 19 | 9.792 6.028 2.856 | 1.523 0.6775 0.1546 |
| 10 | 42.12 29.63 18.93 | 21.14 13.54 7.327 | 2.828 1.309 0.3666 | 0.1279 0.03393 0.0005572 |
| 20 | 18.32 10.52 4.839 | 6.366 3.088 1.019 | 0.2169 0.05901 0.002077 | 0.0008702 7.968e-05 0 |

- **Ozone** (model 3; MaxDrop keeps 0.35's sun, a line in the report: green at 10 degrees is not listed and two
  heights are no table), 0, 0.35, 0.7 and 1: at 45 degrees red 53.67, 50.19, 46.91 and 44.25, green 41.71, 40.16,
  38.66 and 37.42, blue within 0.2 %; at 10 degrees red 6.405, 5.081, 4.011 and 3.260, blue 1.097, 1.158, 1.203 and
  1.230. Water vapour 0 or 5: under 0.05 %. The ground albedo, the blend angle, the horizon offset and
  `lighting_units` do not change the sun.
- **Intensity multiplier**: linear (0.04, 1 and 2 at 45 degrees: 2.1268, 53.170 and 106.34 in red). **Size
  multiplier**: no brightness (0.5 to 10: within 0.06 %). **Invisible**: no change on the floor.
- **Color mode** (18), with a filter color c (0 to 1): 0 (filter) multiplies the sky model's color by c; 1 (direct)
  replaces color and strength: a surface facing the sun gets c times the intensity multiplier at every height (white:
  0.7071 on the floor at 45 degrees, 0.17367 at 10, the sine of the height), 1500 / 683 W/m² per unit; 2 (override)
  keeps the strength and replaces the color: c times the mean of mode 0's three channels (white: 43.922 at 45 degrees,
  4.0008 at 10).
- The direction is the light's own (its -Z axis, or toward its target), not its place: a free sun 45 degrees up that
  points straight down renders the zenith, and its sky too.

**V-Ray's ray clamp.** A new renderer limits a secondary ray to 20 (`options_maxRayIntensity`, on). A sky is brighter
than that around the sun and at the horizon, so without an exposure the floor it lights is too dark: at 45 degrees
6.568, 8.651, 13.474 against 8.162, 10.530, 15.920 with the limit off, at 100 or at 1000. Under a VRayPhysicalCamera
with exposure on (ISO 100, f/8, 1/200) the limit changes nothing (0.23181 on or off, 8.167 times the pixel of a white
background there): it acts on the exposed value (derived from this one exposure; a much brighter one may reach it
again). The unlimited column is what such a scene shows and what a rule should match.

**The sky alone** (the environment map, Use Map on; its sun lights nothing: affect diffuse and specular off). The
floor, then the sky straight up (0.6 degrees wide) and 5 degrees above the horizon toward, across and away from the
sun. E is the floor's mean as horizontal irradiance in W/m² (1500 / 683 times it):

| Model, height | Floor | Floor, ray clamp 20 | E | Straight up | Toward the sun | Across | Away |
|---|---|---|---|---|---|---|---|
| 4 PRG Clear Sky, 90 | 9.234 12.13 18.79 | 8.292 10.99 17.21 | 29.4 | 26.8 32.4 43.7 | 15.2 18.6 23.8 | 15.2 18.6 23.8 | 15.2 18.6 23.8 |
| 4 PRG Clear Sky, 60 | 8.785 11.45 17.56 | 7.432 9.812 15.32 | 27.7 | 8.12 10.2 15.4 | 23.2 26 30.6 | 14.4 17.4 22.2 | 12.5 15.7 20.6 |
| 4 PRG Clear Sky, 45 | 8.162 10.53 15.92 | 6.568 8.651 13.47 | 25.3 | 4.45 5.94 9.85 | 34.1 35.8 38.8 | 13.4 16 20.1 | 11.9 14.8 19.4 |
| 4 PRG Clear Sky, 30 | 7.088 8.992 13.23 | 5.599 7.324 11.26 | 21.5 | 2.69 3.84 6.78 | 58.9 57.5 54.8 | 11.8 13.8 16.7 | 10.9 13.3 17.1 |
| 4 PRG Clear Sky, 20 | 5.906 7.357 10.47 | 4.827 6.224 9.288 | 17.4 | 2 2.88 5.08 | 85 78.6 66.5 | 10.1 11.4 13.2 | 9.63 11.5 14.2 |
| 4 PRG Clear Sky, 10 | 3.924 4.697 6.25 | 3.517 4.334 5.967 | 10.9 | 1.28 1.84 3.13 | 91.8 74.8 48.2 | 7.18 7.42 7.52 | 7.15 7.97 8.46 |
| 4 PRG Clear Sky, 5 | 2.333 2.666 3.403 | 2.24 2.6 3.369 | 6.15 | 0.812 1.14 1.84 | 59.8 38.7 16.9 | 4.29 4.03 3.67 | 4.55 4.61 4.26 |
| 4 PRG Clear Sky, 2 | 1.125 1.278 1.7 | 1.124 1.277 1.7 | 3 | 0.426 0.603 0.979 | 22.9 11.6 3.95 | 2.04 1.79 1.64 | 2.23 2.02 1.83 |
| 4 PRG Clear Sky, 0 | 0.4339 0.5315 0.7809 | 0.4339 0.5315 0.7809 | 1.28 | 0.187 0.276 0.469 | 5.14 2.39 1.19 | 0.746 0.669 0.691 | 0.802 0.669 0.693 |
| 4 PRG Clear Sky, -2 | 0.1349 0.1667 0.2722 | 0.1349 0.1667 0.2722 | 0.42 | 0.0621 0.0893 0.165 | 1.4 0.721 0.464 | 0.222 0.196 0.234 | 0.142 0.132 0.201 |
| 4 PRG Clear Sky, -5 | 0.03828 0.05177 0.09907 | 0.03828 0.05177 0.09907 | 0.138 | 0.0184 0.0282 0.0609 | 0.414 0.217 0.18 | 0.059 0.0567 0.0828 | 0.0192 0.0304 0.0648 |
| 0 Preetham, 90 | 12.58 19.2 35.1 | 7.081 10.91 20 | 49 | 32.9 43.2 66.6 | 20.7 22.7 29.4 | 20.7 22.7 29.4 | 20.7 22.7 29.4 |
| 0 Preetham, 60 | 10.94 15.91 27.49 | 7.473 11.22 19.77 | 39.8 | 9.96 14.6 26.9 | 28.4 27.1 30.5 | 18.1 19.3 23.5 | 16.2 18.1 22.2 |
| 0 Preetham, 30 | 9.738 13.42 22.34 | 6.918 10.16 17.68 | 33.3 | 4.44 7.56 15.2 | 60.3 48.9 43.5 | 17.7 18 21.2 | 17.3 18.2 21 |
| 0 Preetham, 10 | 8.226 9.805 12.32 | 7.189 8.876 11.61 | 22.2 | 3.43 5.08 8.12 | 104 76.6 27 | 16.4 15 12 | 17 15.9 12.1 |
| 0 Preetham, 2 | 7.184 7.933 8.013 | 6.603 7.457 7.786 | 16.9 | 3.13 4.16 5.48 | 99.1 70.8 9.36 | 14.9 12.9 7.27 | 15.6 13.8 7.33 |
| 1 CIE Clear, 90 | 9.509 14.36 26.16 | not rendered | 36.6 | 37 48.7 75 | 14.9 16.4 21.2 | 14.9 16.4 21.2 | 14.9 16.4 21.2 |
| 1 CIE Clear, 60 | 10.26 14.66 25.1 | not rendered | 36.6 | 9.53 13.9 25.8 | 28.2 26.9 30.3 | 16.1 17.1 20.9 | 15.3 17.1 21 |
| 1 CIE Clear, 30 | 11.19 14.84 23.98 | not rendered | 36.6 | 4.02 6.84 13.7 | 94.5 76.7 68.1 | 18.9 19.3 22.7 | 22.4 23.6 27.2 |
| 1 CIE Clear, 10 | 14.21 16.29 19.5 | not rendered | 36.6 | 4.49 6.64 10.6 | 326 240 84.8 | 27.3 25 20 | 36.2 33.8 25.8 |
| 1 CIE Clear, 2 | 16.14 17.28 16.59 | not rendered | 36.6 | 5.48 7.28 9.58 | 430 308 40.7 | 33.4 29 16.3 | 45.3 40 21.2 |
| 2 CIE Overcast, 90 to 2 | 16.19 16.99 16.83 | not rendered | 36.6 | 20.8 21.8 21.6 | 8.15 8.55 8.47 | 8.15 8.55 8.47 | 8.15 8.55 8.47 |
| 3 Hosek, 90 | 8.829 14.86 25.04 | 6.999 11.79 20 | 35.7 | 20.4 25.6 25.3 | 21 33.2 45.5 | 21 33.2 45.5 | 21 33.2 45.5 |
| 3 Hosek, 60 | 7.295 13.28 23.94 | 5.592 10.34 19.1 | 32.6 | 4.99 8.68 17.4 | 23.8 36.9 51.6 | 18.4 29.7 42.6 | 19.2 31.9 46.5 |
| 3 Hosek, 30 | 6.948 11.35 18.22 | 5.586 9.444 15.77 | 26.7 | 2.78 5.18 10.6 | 48.9 58.3 58.5 | 16.8 25.1 31.7 | 23.4 35 41.8 |
| 3 Hosek, 10 | 5.055 7.237 9.508 | 4.684 6.899 9.271 | 16 | 1.72 2.93 5.33 | 89.3 71.2 36.5 | 13.5 16 14.2 | 21.7 25 20.9 |
| 3 Hosek, 2 | 3.073 3.394 3.163 | 3.032 3.371 3.156 | 7.05 | 1.17 1.44 1.8 | 42.5 22.7 6.08 | 8.13 6.57 3.21 | 12.6 9.46 4.17 |

- The table's pixels are without the sun's disc (Invisible on where the camera looks into it: straight up at 90
  degrees, toward the sun at 5). With it they are up to 2.1 million: the sun's Invisible (9) hides the disc in the
  map, also under a manual node; the sky's own (7) does not. The disc never lights the floor (the same
  with and without it), so sun and sky add: at 45 degrees 61.330, 53.293, 51.748 together, 53.170, 42.765, 35.831 and
  8.162, 10.530, 15.920 alone.
- **For a rule:** a Blender World whose floor is to match has the horizontal irradiance E before Light Strength 1.43
  (its Cycles floor is then E / π, times 1.43 the pixel). E by height is the table's column; heights between its rows
  are not measured.
- Models 1 and 2 (CIE Clear and Overcast) take their horizontal illuminance from "indirect horizontal illumination":
  the floor's mean times 1500 is 25000 lx at every height, half and twice that at 12500 and 50000. Overcast looks
  the same at every height.
- **Turbidity** (the floor's mean at 60, 30 and 10 degrees; model 4 does not use it: 6 renders as 2.5):

| Model | 2 | 2.5 | 3 | 5 | 10 |
|---|---|---|---|---|---|
| 0 Preetham | 16.28, 16.12, 12.69 | 18.11, 15.17, 10.12 | 21.02, 16, 9.493 | 32.24, 20.63, 9.332 | 56.43, 30.82, 10.64 |
| 3 Hosek | 13.99, 11.5, 6.981 | 14.84, 12.17, 7.267 | 15.72, 12.83, 7.523 | 21.49, 16.83, 9.039 | 52.54, 27.77, 10.56 |

- At 45 degrees, model 3 and model 4: a white ground albedo gives 1.47 and 1.46 times the floor's mean, blend angle 20
  0.95 and 0.99, horizon offset 5 0.97 and 0.98; ozone, water vapour and the size multiplier nothing.

**Which sun a sky follows.**

- With "manual sun node" off (2 is 0), the default, the sky takes everything from the sun: its direction, sky model,
  turbidity, ground albedo, blend angle, horizon offset, indirect horizontal illumination and intensity multiplier
  (0: a black sky, 2: twice), not its filter color; the sky's own values are ignored (model 0, intensity 2 set on
  it: no change).
- With several suns it follows the last one made that is on (10 degrees made after 45: 10; made before it: 45), also
  after a save and a reload; when all are off, the last one made. Hidden or not renderable does not matter. A single
  sun that is off is followed too.
- With it on and a sun node picked, the node gives the direction, and its Invisible hides the disc; its multiplier,
  turbidity and switch do not matter (on, off and multiplied by 0 alike), and the sky uses its own model, turbidity and
  intensity multiplier.
- Without a sun: the sky of a sun straight above and other settings (automatic: straight up 33.77, 30.80, 31.27, the
  floor 7.908, 12.354, 19.998 with the ray clamp on). Manual with no node picked: the floor of a model 4 sun at 90
  degrees, but no disc straight up (26.80, 32.44, 43.74).

The checks: the sun at 45 and 5 degrees with four times the pixels and three times the subdivisions, and from another
azimuth, within 0.06 %; the sky at 45 and 10 degrees with four times the pixels and the subdivisions, at 10 also from
another azimuth and with the light cache as secondary engine, within 0.11 %. Not measured: the sky at heights between
the table's; other pairs of settings changed together than turbidity and height; the turbidity of the CIE skies; under
a manual node the sky's own filter color, size multiplier, ozone, water vapour, ground albedo, blend angle, horizon
offset and indirect illumination.

### A sun's exclude list

Fixture sun_lists: eight VRaySuns without a target, straight above a floor, a plate over it and a post in a group
(`reader/nodelists.py`, `convert/lights/linking.py`, `build/light_links.py`; `tests/unit/test_light_links.py`,
`tests/blender/checks_light_links.py`).

**Stored** in the sun's own object, not in its parameter block: container `0x0200`, with `0x03E9` the number of nodes
(`u32`), `0x03EC` flags (`u32`) and `0x03EA` the nodes' handles (`0x0A32` of a node), packed `u32`. Flags: `1` an include
list (else exclude), `2` illumination, `4` shadow casting; `inclExclType` 1, 2, 3 is 2, 4, 6. A new sun has flags 6 and no
node (`0x03EA` empty). A deleted node's handle stays (FixtureSunGone). Of 335 local scenes 73 hold a VRaySun: 27 of them a
list, 8 one that names a node still there; every count is right.

**What V-Ray 5.2 does** (sun_lists, one sun on at a time, white VRayMtl, GI off, the setup of "Daylight, measured"); 1 is
80.389, 66.537, 58.516, the sun without a list, 0 is black:

| Sun | List | Floor under the plate | Plate | Open floor | Post |
|---|---|---|---|---|---|
| FixtureSunPlain | none | 0 | 1 | 1 | 1 |
| FixtureSunShadow | exclude the plate, shadow casting | 1 | 1 | 1 | 1 |
| FixtureSunLight | exclude the plate, illumination | 0 | 0 | 1 | 1 |
| FixtureSunBoth | exclude the plate and the group's head, both | 1 | 0 | 1 | 0 |
| FixtureSunOnly | include the group's head, illumination | 0 | 0 | 0 | 1 |
| FixtureSunCast | include the floor, shadow casting | 1 | 1 | 1 | 1 |
| FixtureSunNone | include nothing, both | 0 | 0 | 0 | 0 |
| FixtureSunGone | exclude a deleted node, both | 0 | 1 | 1 | 1 |

- An excluded node gets no light of the sun, casts no shadow of it, or both; the two do not depend on each other. An
  include list is the reverse: every node but the listed ones.
- An include list without a node, or of deleted ones, is a list all the same: the sun lights nothing, no object shadows it.
- A listed group's head stands for the nodes below it, those of nested groups too, whether the group is open or closed, and
  a child of the head that is no member. A listed node that is no head does not stand for its children (rendered in
  scenes that are not committed, as the same table with GI on and with a VRaySky).

**In MaxDrop**: Blender's light linking, the receiver collection for illumination and the blocker collection for shadow
casting, Exclude or Include on each object. Blender takes a collection without an object for no list, so an include list of
nothing holds the light's own object. Rendered on 4.2.23, 4.5.16 and 5.2.0: Cycles gives the table on each, EEVEE on 4.5
and 5.2; EEVEE of 4.2 ignores light linking (a line in the report).

Not measured: a list's effect on the sun's part of a VRaySky's light, on caustics and in V-Ray's GPU engine; the lists of
other lights (maxdrop-0nh.42).

### Blender's Sky Texture, measured

The node a World of a sky is made of (maxdrop-zuw.4.12; Blender 4.2.23, 4.5.16 and 5.2.0, headless, scratch scripts not
committed). `compat.sky_texture` makes it on all three, `build/sky.py` has its brightness. The setup: a World that is
the Sky Texture alone into a Background of strength 1; a white Diffuse BSDF floor 40 m square, an orthographic camera
above it, no bounces; a 16 x 16 float EXR, the mean of the 8 x 8 center pixels; Cycles CPU, 1024 samples (256 for the
heights between the table's, the turbidity and the albedo: within 0.03 % of 1024). A World of plain white 1 renders 1. A
pixel p is π p W/m² on the floor, by channel; **E** is that of the mean of the three, as in "Daylight, measured".

**The node** (`ShaderNodeTexSky`, read from Blender):

| | 4.2.23 and 4.5.16 | 5.2.0 |
|---|---|---|
| `sky_type` | PREETHAM, HOSEK_WILKIE, NISHITA (default) | SINGLE_SCATTERING, MULTIPLE_SCATTERING (default), PREETHAM, HOSEK_WILKIE (both "Legacy") |
| haze | `dust_density` 1 | `aerosol_density` 1 |
| `altitude` | 0 (0 to 60000) | 100 (0 to 100000) |
| on both | `sun_elevation` 15 degrees, `sun_rotation` 0, `sun_direction` (0, 0, 1), `sun_disc` on, `sun_size` 0.545 degrees, `sun_intensity` 1, `air_density` 1, `ozone_density` 1, `turbidity` 2.2 (1 to 10), `ground_albedo` 0.3 | the same |

- **The sun's direction:** Preetham and Hosek / Wilkie read `sun_direction` (a vector toward the sun) and ignore
  `sun_elevation` and `sun_rotation`; the physical models (Nishita, Single and Multiple Scattering) the other way
  round. `sun_rotation` 0 puts the sun over +Y, 90 degrees over +X: atan2(x, y) of the direction. The heading does not
  change the floor.
- **`altitude`** is in meters on all three, whatever the scene's unit scale (1 or 0.01: the same). At 45 degrees E is
  9.844 at 0, 9.616 at 100, 7.988 at 1000, 3.434 at 8000 and 0 at 60000 (Nishita); Multiple Scattering 15.48, 15.07,
  12.55 and 5.476 at the first four.
- `turbidity` counts for Preetham and Hosek / Wilkie, `ground_albedo` for Hosek / Wilkie alone; the disc, the altitude
  and the densities for the physical models alone (each set on the others: no change). `sun_intensity` scales the disc alone (0.5: half of it, the sky the
  same). `sun_size` moves the light by under 1 % from 0.29 to 11 degrees; at 0.11 and below the disc gives 5 % more.
- Looking below the horizon Preetham and Hosek / Wilkie go on (at -30 degrees, the sun at 45, Hosek / Wilkie is 0.126
  0.151 0.142, brighter than its zenith, 0.020 0.036 0.076); the physical ones are black there.

**The floor by the sun's height** in degrees, altitude 0, the densities 1, without the disc, then what the disc adds
(red, green, blue; the floor's pixels, not E):

| Height | Nishita (4.2, 4.5) | its disc adds | Single Scattering (5.2) | its disc adds | Multiple Scattering (5.2) | its disc adds |
|---|---|---|---|---|---|---|
| 90 | 2.471 3.117 4.608 | 48.59 40.58 33 | 2.451 3.1 4.593 | 48.21 40.26 32.73 | 3.009 5.16 9.083 | 52.01 45.06 36.2 |
| 60 | 2.419 3.036 4.419 | 41.24 34.18 27.22 | 2.419 3.037 4.42 | 41.25 34.18 27.21 | 2.836 4.838 8.472 | 44.39 38.12 30.03 |
| 45 | 2.328 2.912 4.16 | 33 26.99 20.75 | 2.334 2.918 4.166 | 33.01 26.99 20.75 | 2.621 4.44 7.719 | 35.38 29.93 22.82 |
| 30 | 2.145 2.681 3.72 | 22.3 17.71 12.58 | 2.154 2.69 3.728 | 22.3 17.71 12.58 | 2.305 3.86 6.628 | 23.69 19.38 13.72 |
| 20 | 1.909 2.394 3.213 | 14.2 10.77 6.762 | 1.918 2.402 3.221 | 14.2 10.76 6.761 | 2.003 3.306 5.597 | 14.89 11.55 7.284 |
| 10 | 1.441 1.817 2.264 | 5.821 3.846 1.671 | 1.448 1.824 2.27 | 5.822 3.846 1.67 | 1.513 2.379 3.835 | 5.903 3.916 1.737 |
| 5 | 1.015 1.251 1.417 | 1.968 1.029 0.2205 | 1.02 1.255 1.42 | 1.968 1.029 0.2204 | 1.086 1.537 2.25 | 1.95 0.9834 0.2175 |
| 2 | 0.6381 0.7328 0.7681 | 0.3327 0.1161 0.0006944 | 0.6407 0.7352 0.7697 | 0.3327 0.1161 0.0007037 | 0.7082 0.858 1.181 | 0.3537 0.1089 0.0003908 |
| 0 | 0.3185 0.3545 0.3845 | 0.000936 0.0001681 2.888e-06 | 0.3197 0.3556 0.3853 | 0.001079 0.0002004 3.795e-06 | 0.3905 0.4113 0.6057 | 0.0014 0.0001868 9.34e-06 |
| -2 | 0.0992 0.1095 0.1335 | 0 | 0.09953 0.1098 0.1338 | 0 | 0.1174 0.1236 0.244 | 0 |
| -5 | 0.005023 0.005987 0.008221 | 0 | 0.005042 0.006007 0.008242 | 0 | 0.004815 0.01474 0.05848 | 0 |

| Height | Preetham, 4.2 and 4.5 | Preetham, 5.2 | Hosek / Wilkie, 4.2 and 4.5 | Hosek / Wilkie, 5.2 |
|---|---|---|---|---|
| 90 | 0.4236 0.6476 1.186 | 0.4235 0.6473 1.185 | 0.0516 0.08107 0.1366 | 0.0516 0.08106 0.1366 |
| 60 | 0.3604 0.5262 0.9122 | 0.3605 0.5262 0.912 | 0.04258 0.07246 0.1309 | 0.04259 0.07246 0.1309 |
| 45 | 0.3454 0.5013 0.8824 | 0.3454 0.5013 0.8822 | 0.04138 0.06909 0.1201 | 0.04139 0.06909 0.1201 |
| 30 | 0.3157 0.4393 0.737 | 0.3158 0.4393 0.7368 | 0.03944 0.06215 0.1001 | 0.03944 0.06215 0.1001 |
| 20 | 0.2859 0.3744 0.5682 | 0.2859 0.3744 0.5681 | 0.03539 0.05352 0.08051 | 0.0354 0.05352 0.0805 |
| 10 | 0.2449 0.2948 0.3745 | 0.2449 0.2948 0.3744 | 0.02812 0.03974 0.05252 | 0.02813 0.03974 0.05251 |
| 5 | 0.2194 0.2517 0.2818 | 0.2195 0.2517 0.2817 | 0.02222 0.02855 0.03253 | 0.02222 0.02855 0.03253 |
| 2 | 0.2026 0.2254 0.2304 | 0.2026 0.2254 0.2303 | 0.01695 0.01866 0.0175 | 0.01696 0.01866 0.0175 |

The second table at turbidity 2.5 and ground albedo 0.2; these two models have no disc (`sun_disc` on changes nothing,
on the floor or toward the sun).

- 4.2 and 4.5 render the same (within 0.002 %). Preetham and Hosek / Wilkie are the same on all three (within 0.1 %), and
  Single Scattering is Nishita: E within 0.6 %, a channel within 0.9 %.
- The models differ in strength: at 45 degrees E is 0.241 (Hosek / Wilkie), 1.81 (Preetham), 9.86 (Single
  Scattering) and 15.5 (Multiple Scattering), where V-Ray's PRG Clear Sky gives 25.3. So a strength belongs to a model.
- **The physical model MaxDrop uses** is Nishita on 4.x and Single Scattering on 5.x, not 5.2's default. Its light at 45
  degrees is red 1 : 1.25 : 1.79; V-Ray's PRG Clear Sky is 1 : 1.29 : 1.95, Corona's 1 : 1.24 : 1.86, Multiple Scattering
  1 : 1.69 : 2.95.

**Turbidity and ground albedo**, E in W/m² (5.2; 4.2 and 4.5, rendered at eight such settings, agree within 0.03 %):

| Model, height | 1 | 1.7 | 2 | 2.5 | 3 | 5 | 7 | 10 |
|---|---|---|---|---|---|---|---|---|
| Preetham, 90 | 0 | 3.219 | 1.958 | 2.362 | 2.81 | 4.235 | 5.339 | 6.841 |
| Preetham, 45 | 2.473 | 3.795 | 1.778 | 1.811 | 1.99 | 2.697 | 3.278 | 3.974 |
| Preetham, 10 | 8.929 | 3.343 | 1.205 | 0.9573 | 0.8918 | 0.8514 | 0.8773 | 0.9227 |
| Hosek / Wilkie, albedo 0.2, 90 | 0.2427 | 0.2582 | 0.2647 | 0.282 | 0.2968 | 0.3914 | 0.4632 | 0.7184 |
| Hosek / Wilkie, albedo 0.2, 45 | 0.2103 | 0.2221 | 0.2273 | 0.2414 | 0.2563 | 0.3475 | 0.4318 | 0.7377 |
| Hosek / Wilkie, albedo 0.2, 10 | 0.1145 | 0.1199 | 0.1211 | 0.1261 | 0.1305 | 0.1568 | 0.1719 | 0.1829 |
| Hosek / Wilkie, albedo 0, 45 | 0.181 | 0.1925 | 0.1975 | 0.2113 | 0.2254 | 0.3142 | 0.396 | 0.7061 |
| Hosek / Wilkie, albedo 1, 45 | 0.3231 | 0.335 | 0.3403 | 0.3547 | 0.3702 | 0.4638 | 0.5482 | 0.8474 |

- Preetham's formula does not hold below 2: E falls to 0 with the sun overhead and rises as the sun sets. MaxDrop uses 2
  to 10 for both models, with a line for another turbidity (Hosek / Wilkie would go down to 1; its E changes by 2 % from
  2 to 1.7).
- With the sun below the horizon Preetham fades and is black at 5 degrees below at turbidity 6 and up; Hosek / Wilkie
  does not change below 0. The helper puts such a sun on the horizon for these two, with a line.

**EEVEE** (EEVEE Next on 4.x) renders every model on all three versions. The sky itself is Cycles' (within 0.2 %, toward
the sun, across, away and straight up), but it has no disc: `sun_disc` changes nothing, on the floor either. The floor is
0.89 to 1.35 times Cycles', where the plain white World gives 0.99 (without the disc, the mean of the channels):

| EEVEE / Cycles, the floor | 90 | 60 | 45 | 30 | 20 | 10 | 5 | 2 |
|---|---|---|---|---|---|---|---|---|
| Preetham, all three | 0.97 | 1.00 | 1.05 | 1.10 | 1.14 | 1.18 | 1.20 | 1.20 |
| Hosek / Wilkie, all three | 1.03 | 1.05 | 1.12 | 1.22 | 1.28 | 1.35 | 1.34 | 1.32 |
| Nishita, 4.2 and 4.5 | 0.89 | 0.95 | 1.04 | 1.15 | 1.18 | 1.19 | 1.19 | 1.15 |
| Single Scattering, 5.2 | 0.99 | 1.05 | 1.12 | 1.20 | 1.23 | 1.26 | 1.26 | 1.26 |
| Multiple Scattering, 5.2 | 1.32 | 1.26 | 1.24 | 1.21 | 1.19 | 1.19 | 1.21 | 1.22 |

- **For a rule:** the strength for a wanted E is E over the table's (`build.sky.strength`). The kept rows are the
  heights -5 to 90 (0 to 90 for Preetham and Hosek / Wilkie), turbidity 2, 2.25, 2.5, 3, 4, 5, 7 and 10 (Preetham) or 2
  to 10 by one (Hosek / Wilkie), and the albedos 0, 0.5 and 1. Interpolated linearly, renders between them are met
  within 3.2 % with the sun up (the worst: Preetham at turbidity 8.5 on the horizon; with the heights alone 1.1 % for
  the physical models), within 5 % for Hosek / Wilkie above turbidity 7 and within 14 % for a sun 0 to 5 degrees below
  the horizon. Lower than 5 degrees the row of 5 counts, so the World gets darker than E, as the sky does (at 8 degrees
  Nishita has a hundredth of that row, Multiple Scattering a third).
- The check: the helper's node at the strength for 25 W/m² renders 24.99 to 25.30 on all three versions, for each model
  at 45, 12 and 2 degrees and the two others at 33 degrees, turbidity 6.5 and albedo 0.3.

Not measured: other densities (haze 3 at 45 degrees makes E 1.40 times Nishita's and 1.27 times Multiple
Scattering's), a linked Vector input, 4.3, 4.4, 5.0 and 5.1, GPU rendering.

## Exposure control

What a file stores for the scene's exposure control (Rendering > Environment > Exposure Control), and what V-Ray 5.2
renders with one (maxdrop-zuw.4.7; 3ds Max 2020). MaxDrop imports the Physical Camera control at physical scale 1500
and V-Ray's; the end of this section says how, its last table which rules are possible. None of the corpus scenes A, B and C has one.

**Where it is.** Reference 11 of the RenderEnvironment object ([Environment](#environment)), superclass `0x1180`; a new
scene has none and the reference is not there (two saves of a scene without one, one with it). Its two switches are
empty chunks of the RenderEnvironment object, not of the control:

| Chunk | There when |
|---|---|
| `0x4000` | the control is not active |
| `0x4001` | "process background and environment maps" is off |

A save that changes one switch adds or removes that chunk, for each of the six classes, and 3ds Max shows the switch
so after loading. The blocks hold copies that are not to be read: Physical Camera's 9 and 10 follow the switches, the
others' (Linear, Automatic, Logarithmic 200 and 201, Pseudo Color 8 and 9, V-Ray's 56 and 57) are 0 until a script
sets one, also with the control active. Physical Camera and V-Ray's process the background when new, the others do not.

| Class | ClassID | Parameters (one ParamBlock2 at reference 0; default) |
|---|---|---|
| Physical Camera | `(0x27964A9B, 0x2EA5376A)` | below |
| V-Ray (its class directory name: VRay Exposure Control) | `(0x565A20B6, 0x10480513)` | block 1: 50 mode (int, 107), 51 camera (a node), 52 exposure value (0), 1 shutter speed (200), 2 f-number (8), 3 ISO (100), 53 white balance preset (4), 54 white balance (a point, 0.775568 0.922032 1), 55 temperature (6500) |
| Linear | `(0x55897318, 0x34DB21AC)` | block 0: 0 physical scale (1500), 1 chromatic adaptation, 2 color differentiation, 3 its color, 4 exposure value (0), 5 contrast, 6 brightness (0.5 = the panel's 50) |
| Automatic | `(0x786C6AAA, 0x449349DB)` | as Linear |
| Logarithmic | `(0x58B4684B, 0x507F76E9)` | block 0: 0 to 3 as Linear, 4 brightness (65), 5 contrast (50), 8 mid tones (1), 6 daylight (on), 9 affect indirect only, 7 exterior, 10 exterior daylight (sets 7 too), 11 legacy algorithm |
| Pseudo Color | `(0x575E3DFF, 0x60E13D9A)` | block 0: 0 quantity (its render element at reference 1), 1 style, 2 minimum (0), 3 maximum (50), 4 physical scale (1500), 5 automatic, 6 scale, 7 unit system |

MAXScript lists two more that cannot be created: mr Photographic `(0x73317331, 0x49154663)` and the stand-in for a
missing one `(0xFFFFFFFF, 0)`. The parameter ids above and below come from saves that change one setting each, read back
through `maxdrop/reader`; only the transient copies and swatches are told by their names in 3ds Max's descriptors.

**Physical Camera Exposure Control**, block 0:

| Id | Setting | Default |
|---|---|---|
| 7 | global exposure value | 6 |
| 6 | whose exposure a Physical camera gets: 0 its own ("use Physical Camera controls if available"), 1 the global value | 0 |
| 8 | exposure compensation (stops) | 0 |
| 4, 5 | physical scale: 0 RGB unit, 1 custom; the custom value | 1, 1500 |
| 12, 13, 15, 17 | white balance: 0 illuminant, 1 temperature, 2 custom; the illuminant (0 = 6500 K daylight); kelvin; the custom color | 0, 0, 6500, white |
| 18, 19 | vignetting, its amount | off, 1 |
| 0, 1, 2, 3 | highlights, mid tones, shadows, color saturation | 0.25, 1, 0.2, 1 |

9, 10 (the switches' copies), 11 (the opposite of 6), 14 and 16 (swatches of the panel) are transient: 11 and the
swatches are saved as 0 whatever the panel shows.

**The Physical camera's side** (its block 0, [Cameras](#cameras)): 22 exposure gain type (0 manual, 1 target; default
1), 23 ISO, 24 exposure value (6), 6 f-number, 12 shutter unit (0 and 1 seconds, 2 degrees, 3 frames; default 3), 13
shutter time in seconds (0.001), 15 in frames (0.5), 25 to 28 white balance as the control's 12, 13, 15 and 17, 29 / 30
vignetting and its amount. 3ds Max shows the exposure value EV = log2(N² / t · 100 / ISO), t = 13 with the units 0
and 1, 15 / frame rate with 2 and 3, and keeps one side of it: with gain type 1 the exposure value is what counts and
the ISO shown is computed (a script's `ISO = 200` is saved in 23 and changes neither what 3ds Max shows nor the
render), with gain type 0 the ISO counts and the exposure value is computed.

**The fixture** exposure_control (`tools/fixtures/exposure_control.ms`, V-Ray 5.2 the current renderer): an active
Physical Camera control (global 9.5, compensation 0.5, process background off: `0x4001` is there) and two Physical
cameras, FixtureCtlManual (manual, ISO 400, f/4, 0.01 s, 4000 K: 24 holds 8.64386) and FixtureCtlTarget (untouched).
The parity test compares the control and both cameras with 3ds Max's answers.

**The fixture** exposure_vray (`tools/fixtures/exposure_vray.ms`, V-Ray 5.2 the current renderer, maxdrop-r9a.10): an
active V-Ray control saved in mode 105 with the VRayPhysicalCamera FixtureVEPicked in 51 (exposure 1, f/4, 1/100 s, ISO
400), its own settings beside it (1/60 s, f/5.6, ISO 320, exposure value −1.5, preset 0, white balance 1 0.8 0.6, 4000
K); the active view through the Free camera FixtureVEFree, a Physical camera, a VRayPhysicalCamera with its exposure
off, and a background of 128 grey. Every setting reads back through `maxdrop/reader`, 51 as that camera's node.
`exposure_vray.measured.jsonl` holds what V-Ray renders of it: the end of **V-Ray's control** below.

### Exposure control, measured

V-Ray 5.2 in `3dsmaxbatch`, the scene of **Power and the exposure control, measured**
([Standard and photometric lights](#standard-and-photometric-lights)): the white floor, a white Omni of multiplier 1 at
1 m, a camera 0.9 m up, FOV 60, meters, linear color mapping, gamma off, no GI, the mean of the 8 x 8 center pixels, a
fresh scene per row. Every session starts with the two known rows, no control 0.9986 and the default Physical Camera
control 8.2147. A Physical camera without a control renders 0.9986 at exposure values 6 and 9, one with an inactive
control too: MaxDrop's import of it without exposure is then right.

Under the **Physical Camera control** the image is multiplied by 526.49 · 2^−EV, 9.0402 − EV stops (global values −2,
0, 6, 7 and 10 within 0.01 %; an Omni of multiplier 0.001 to 10 in proportion):

| Camera | EV |
|---|---|
| Free, Target; a VRayPhysicalCamera with its exposure off | the global value (7); the compensation does nothing |
| Physical, 6 = 0 | its own exposure value (24 with gain type 1, the formula above with 0) minus the compensation (8) |
| Physical, 6 = 1 | the global value (7); the compensation does nothing |
| VRayPhysicalCamera with its exposure on (modes 1 and 2) | none: its own exposure, as without a control |

| Physical camera (6 = 0 unless said) | EV | Pixel (green) |
|---|---|---|
| default | 6 | 8.2150 |
| global value 9 | 6 | 8.2150 |
| compensation +1 | 5 | 16.430 |
| exposure value 9; the same with f/2.8 or 0.01 s | 9 | 1.0269 |
| manual, ISO 200 | 10.9069 | 0.27384 |
| manual, ISO 200, f/4 | 8.9069 | 1.0954 |
| manual, ISO 200, a quarter of a frame | 11.9069 | 0.13692 |
| manual, ISO 200, 0.01 s (units 0 and 1) | 11.6439 | 0.16431 |
| manual, ISO 200, half a frame at 24 fps | 10.5850 | 0.34230 |
| manual, ISO 200, compensation +1 | 9.9069 | 0.54768 |
| 6 = 1, global value 9, compensation 0 or +1 | 9 | 1.0269 |

- There is no lens term as a VRayPhysicalCamera has (focused at 0.2 m with a 40 mm lens: 8.2222).
- V-Ray ignores the four image controls (0 to 3) and the background switch: a white background seen by the camera or
  lighting the floor is 8.2264 with it on and off. The Scanline Renderer does apply a tone curve: 0.0100, 0.0998 and
  0.9986 become 0.2358, 0.7381 and 1.0000, no exposure in stops.
- White balance: channel c is multiplied by (1 / wb_c) / the mean of the three 1 / wb, the rule of a VRayPhysicalCamera,
  so the mean of the channels stays (custom 200 150 100: 0.692, 0.923, 1.385). A Free or Target camera and a
  VRayPhysicalCamera with its exposure off take the control's, a Physical camera with 6 = 0 its own; its default 6500 K
  daylight is off neutral by 0.05 %, and 4000 K is another color on the camera (0.581, 0.864, 1.555) than on the control
  (0.586, 0.853, 1.561). With 6 = 1 a Physical camera's temperature or default illuminant still counts, one set to
  custom or to illuminant 3 gets the control's (why is not known).
- Vignetting: a pixel θ off the axis is multiplied by 1 − amount · (1 − cos⁴ θ), as a VRayPhysicalCamera's; the
  Physical camera's own with 6 = 0, the control's with 6 = 1 (the center mean only, 0.993), nothing for a Target camera.
- The physical scale P (custom: 5; RGB unit: P = π) multiplies by P / 1500 a standard light (at 3000 the Omni 16.429,
  RGB unit 0.017205), a Free Light, a self-lit material, the background and an environment image, a VRaySun, a white
  VRayLight dome in the default units. It leaves a VRayLight sphere in watts (0.29685 at all three) and a VRaySky
  (138.37, 125.45, 120.82; without a control 16.821, 15.249, 14.687).
- At 1500 each of these is 8.2264 times its pixel without a control, within 0.01 % (the VRayLight sphere 8.227); the
  dome 8.256 times, and 2 % above P / 1500 with the RGB unit (one render each, not looked into).
- The fixture with its background set to 128 grey (0.50196): FixtureCtlTarget 11.634 times it (green; EV 6 − 0.5:
  11.634), FixtureCtlManual 1.8614 times in the mean of the channels (EV 8.64386 − 0.5: 1.8614).

**V-Ray's control** multiplies by 12.5 / π · ISO · t / N² (mode 107, from 1, 2 and 3; the default 0.031085), the
exposure of a VRayPhysicalCamera without the lens term, by that of the VRayPhysicalCamera named in 51 (mode 105, that
camera's lens term included; no node picked: the default pixel of mode 107) or by 0.093897 · 2^−EV (mode 106, EV its
52: −3.4128 − EV stops; −6, 0, 3 and 12 tried), and by its white balance (54, the rule above; the default is not
neutral: 1.146, 0.964, 0.889). Modes 104 and 108 to 110 render 1 / 1500. A Free, Target or Physical camera gets it, a
Physical one without its own exposure value; a VRayPhysicalCamera never does (exposure on: its own; off: none). The
factor is the same over the floor's Omni, a 128 grey background, an environment image, a VRaySun, a VRaySky, a self-lit
plane and a VRayLight sphere in watts, within 0.01 %, 2 % more over a dome (0.03167; not looked into). In mode 105 the
node's exposure mode counts (0: no exposure, 1, 2) and its white balance (0.692, 0.923, 1.385 for 200 150 100; the
control's own was white), its vignetting does not (the center mean).

The exposure_vray fixture (maxdrop-r9a.10) confirms the three modes on a committed file: rendered through its Free
camera with linear color mapping, the mode changed in the session, 8 x 8 pixels of the background over the same without
the control (0.50196). The mean of the channels is the rule's within 0.001 %, each channel too:

| Mode | Factor (mean) | Rule | Red, green, blue |
|---|---|---|---|
| 105 | 0.63662 | 12.5 / π · 400 / 100 / 4² · (1 − 40 / 200)², the lens term of the picked camera (millimeters) | 0.636876, 0.636649, 0.636334 |
| 106 | 0.26558 | 0.093897 · 2^1.5 | 0.203423, 0.254279, 0.339038 |
| 107 | 0.676679 | 12.5 / π · 320 / 60 / 5.6² | 0.518307, 0.647884, 0.863846 |

Mode 105 takes the white balance of the picked camera (its default 0.999149 0.999506 1) and leaves the control's own
(1 0.8 0.6) out; whose it takes with no camera picked is not measured. The modes 106 and 107 take the control's 54, not
the temperature beside it (55, 4000 K).

**Linear and Automatic** leave pixels from 0 to 1 as they are at brightness and contrast 50 and cut them at 1 (an Omni
of 10 renders 1); an exposure value (4) of 2 does nothing. Brightness adds 2 · (6 − 0.5) (60: 0.0999 becomes 0.2999),
contrast stretches around 0.5 (60: 0.0999 becomes −0.0999, 0.4993 stays), chromatic adaptation colors. At a physical
scale P (0) a VRayLight sphere in watts, a Free Light, a VRaySun and a VRaySky render 1500 / P of their pixel (Linear at
3000: 0.5; the sphere also under Automatic); a standard light, a self-lit material, the background, an environment image
and a dome in the default units keep theirs. **Logarithmic** is a tone curve (an Omni of 0.1, 1 and 10: 0.4172, 0.8459,
0.9428; with exterior 0.0074, 0.0688, 0.4172) and works when it is not active too. **Pseudo Color** paints false colors
when active.

**Which rules are possible** (with V-Ray the current renderer; `scene.view_settings.exposure` in stops, on MaxDrop's
lights as bright as V-Ray's unexposed pixel, as for a VRayPhysicalCamera):

| Control | Verdict | A rule needs | Beads |
|---|---|---|---|
| Physical Camera, physical scale custom 1500 | go, exact | reference 11, chunk `0x4000`, parameters 6 to 8; of the scene camera its class and 6, 12, 13, 15, 22 to 24, the frame rate; a VRayPhysicalCamera's exposure mode. Lines in the report: a white balance that is not neutral, vignetting | 1 |
| Physical Camera, another physical scale | approximate: exact for VRayLights in watts and a VRaySky, the rest off by P / 1500 | also 4 and 5; a line in the report | in the same |
| V-Ray's | go, exact but for the white balance (a line) | chunk `0x4000`, 50 to 54, 1 to 3, in mode 105 the camera node's exposure and white balance in place of the control's | 1 |
| Linear, Automatic at brightness and contrast 50 without chromatic adaptation, scale 1500 | nothing to import but the cut at 1 (a line) | 0, 1, 5, 6 | with V-Ray's |
| the same at another scale P | approximate: a factor 1500 / P on V-Ray's lights in watts, photometric lights, VRaySun and VRaySky, no exposure; without it a line | 0 | with V-Ray's |
| Linear, Automatic at another brightness or contrast, or with chromatic adaptation | no-go: an offset, a stretch, a tint, not stops; a line | 1, 5, 6 | with V-Ray's |
| Logarithmic, also when not active; Pseudo Color when active | no-go: a tone curve, false colors; a line | the class, chunk `0x4000` | with V-Ray's |
| none, or not active (but Logarithmic) | today's import is right | chunk `0x4000` | none |
| any, the Scanline Renderer current | no-go: a tone curve (Physical Camera; the others not measured) | the current renderer | none |

**In MaxDrop** (`maxdrop/convert/exposure.py`, maxdrop-r9a.21 and maxdrop-r9a.22). With V-Ray current, the control active and the view 3ds
Max renders through an imported camera, the Physical Camera control at physical scale custom 1500 gives every camera
log2(526.49) − EV stops, EV by the table above, clamped to Blender's −32 .. 32 (a line); a VRayPhysicalCamera with its
exposure on keeps its own. The scene camera's becomes the scene's view exposure, the others are named in the report. In
exposure_control FixtureCtlManual gets 0.8964 stops, FixtureCtlTarget 3.5402. Beside it a line each: the white balance
that counts, when it is not the default illuminant, 6500 K or a neutral color, and vignetting, of whichever of the
camera and the control the bullets above say. One line and no exposure: another physical scale, another renderer, a view
that is not stored or looks through no imported camera, a setting that is animated, damaged or not stored, and any other
control that is active (Logarithmic also when it is not). A setting that only some cameras need costs only those theirs.

V-Ray's control, under the same conditions, gives a Free, Target and Physical camera log2 of the factor above: mode 107
1.9924 + log2(ISO · t / N²), mode 106 −3.4128 − EV, mode 105 the exposure MaxDrop gives the picked VRayPhysicalCamera,
its lens term included (none when it is off; no camera picked: −5.0076, the default of mode 107). A VRayPhysicalCamera
keeps its own or none. exposure_vray, in mode 105: −0.6515 stops, 106: −1.9128, 107: −0.5635. Its white balance, in mode
105 the picked camera's, is a line when a channel's factor is off 1 by more than 1 % (a new control's is; with no camera
picked the control's own is named, not measured). One line and no exposure, also: any other mode, and in mode 105 a
cinematic or video camera, one whose exposure cannot be computed, a camera that is not imported or no VRayPhysicalCamera.

Not measured: any of them under Corona; a view through no camera; the environment, a sun and a sky under Logarithmic and
Pseudo Color (under Automatic the background only); a VRayLight in another unit at another physical scale; the
white balance of V-Ray's mode 105 with no camera picked, and a cinematic or video camera there; an animated setting;
illuminants other than 0 and 3; the Physical camera's shutter offset and bokeh; the exposure of V-Ray's frame buffer or
color mapping on top.

## Corona lights

The corona_lights fixture (Corona 12 the current renderer): every value its script sets reads back through
`maxdrop/reader` equal to what 3ds Max reports for the loaded file. The lists below are the panels' own (read from the
light's and the map's rollouts); the units are measured ([Corona lights, measured](#corona-lights-measured)). The
corona_environment fixture (maxdrop-zuw.4.3) is a daylight scene as a file would hold it: `bg.source` 0, a CoronaSky
with Use Map on, one CoronaSun 20.0 degrees high, a CoronaLight, and a tone-mapping chain changed by script; its
values read back equal too.

**CoronaLight** `(0x423045E5, 0x294C5879)` (superclass `0x30`), one reference, block 0:

| Id | Parameter |
|---|---|
| 119 | visible in refractions |
| 120 | on |
| 121 | shape: 0 sphere, 1 rectangle, 2 disk, 3 cylinder |
| 122 | visible directly |
| 124 / 125 | IES on / IES file (a file name: an asset of type `Photometric`) |
| 127 | IES keep sharp pattern |
| 128 | visible in reflections |
| 129 | occlude other lights |
| 130 | color |
| 131 | intensity |
| 132 | color mode: 0 direct input, 1 Kelvin temperature, 2 texmap |
| 133 | Kelvin temperature |
| 134 / 135 | exclude list (nodes) / include mode |
| 136 | intensity units: 0 default (W/(sr·m²), Corona's "image" units), 1 lumen, 2 candela, 3 lux |
| 137 / 138 | targeted / target distance |
| 139 | texmap (a map the block references itself) |
| 141 | emit on both sides |
| 143 | visible in caustics |
| 160 / 161 | width / height (height for the rectangle and the cylinder) |
| 162 | directionality (0: uniform) |
| 163 | segments |

A targeted CoronaLight is a Look At node whose target is named `<name>.Target`. **CoronaSun** `(0x7C3A3C80,
0x09CF576F)`, block 0: 100 on, 101 intensity, 104 size multiplier, 105 visible directly, 107 color mode (0 direct
input, 1 Kelvin temperature, 2 realistic, the default), 108 color (direct input), 109 Kelvin temperature, 114
textured, 115 / 116 visible in reflections / refractions, 117 / 118 exclude list / include mode, 119 / 120 targeted /
target distance, 123 visible in caustics; 102, 103, 106, 112 and 113 are removed parameters 3ds Max still lists and
the file does not hold. A targeted CoronaSun is a Look At node too.

**CoronaSky** `(0x59577962, 0x4CAB7AC1)` (superclass Texmap), block 0: 101 turbidity, 102 intensity multiplier, 103
ground color, 104 horizon blur, 107 sky model (0 Preetham et al., 1 Rawa-fake, 2 Hosek & Wilkie, 3 PRG Clear Sky,
the default), 108 affect ground, 109 selected sun (a node), 110 sun selection (0 automatic, 1 manual), 111 the name
of the sun it selected (a string: a node name), 112 altitude, 113 / 114 volume effect / its scale; 301 to 304 the
Rawa-fake colors and amounts, 308 to 328 the clouds.

**The Corona renderer** `(0x62A85DCC, 0x523C3604)` (superclass `0xF00`): one reference, block 0 of 406 parameters
(their internal names hold dots: `bg.color`; MAXScript's have underscores), 163 of them removed ones the file does
not hold. `metadata.read` names it "Corona 12". Its environment and exposure:

| Id | Parameter |
|---|---|
| 1057 | `bg.source`, the scene environment's source (0 in a new scene and in corona_environment, 1 in corona_lights): **What `bg.source` stands for** below |
| 192 | `bg.color` |
| 1001 / 1013 | `bg.texmap` / its use switch |
| 151, 190, 1002, 1014 | direct visibility override: on, color, map, map switch |
| 153, 191, 1003, 1015 | reflections override: on, color, map, map switch |
| 172, 189, 1012, 1016 | refractions override: on, color, map, map switch |
| 1111 / 1112 / 1113 | `bg.mapCount`, `bg.texmapList`, `bg.colorList` (the multiple maps of LightMix) |
| 331 | `colorMap.enabled` |
| 341 / 342 / 343 | `colorMap.iso`, `colorMap.fStop`, `colorMap.shutterSpeed` |
| 390 | `colorMap.pipeline`: the last tone-mapping operator (a reference target) |
| 1970 | `colorSpace` |

**What `bg.source` stands for** (maxdrop-zuw.4.3; Corona 12 in `3dsmaxbatch`, tone mapping off, the gamma off, a pass
and a time limit, `getPixels ... linear:true`, after the control render of a white plane under a white background,
1.0016, and a CoronaLightMtl at 1.0, 1.0). One scene per value, every source a color of its own: 3ds Max's background
(0.2, 0, 0), its environment map a CoronaColor (0, 0, 0.4), `bg.color` (0, 0.6, 0), `bg.colorList` (0.8, 0.8, 0) and
(0, 0.2, 0.2); the background the camera sees and a white floor under it give the same answer. A save with each value
stores it as it is.

| Value | Background pixel, Use Map off | Use Map on | So the source is |
|---|---|---|---|
| 0 | 0.2 0 0 | 0 0 0.4 | 3ds Max's environment: its color, its map when Use Map is on |
| 1 | 0 0.6 0 | 0 0.6 0 | Corona's own: `bg.color`, or `bg.texmap` when it holds a map and its use switch (1013) is on (a CoronaColor (0, 0, 0.8): 0 0 0.8; switched off: 0 0.6 0) |
| 2 | 0.8 1 0.2 | 0.8 1 0.2 | LightMix's multiple maps: the sum of the list, an entry's map (`bg.texmapList`) in place of its color |
| 3 | 0.2 0 0 | 0 0 0.4 | renders as 0; the panel does not offer it |

**Tone mapping** is a chain of operator objects (superclass `0x200`), each one reference, a block of an id of its
class. Every operator has 10001 `colorMappingOperator.nextOperator`, the operator before it (Corona's MAXScript
page: "each operator holds the next operator (in the UI it's the one above)"; none for the first), 10002 an id
(an integer) and 20001 enabled; Corona's documentation processes the list top to bottom. A new scene's chain, from
the renderer's reference: ACES OT, Saturation, Contrast, Green-Magenta Tint, White Balance, Simple Exposure, so
Simple Exposure is applied first and ACES OT last. Their values as made (corona_environment, where the script leaves
them alone): white balance 6500 K, tint 0, contrast 1, saturation 0, opacity 1.

| Operator | ClassID | Block | Its own parameter |
|---|---|---|---|
| SimpleExposureOperatorPlugin | `(0xD074A0D6, 0x21915CE9)` | 1002 | 340 simple exposure |
| WhiteBalanceOperatorPlugin | `(0x1443746E, 0xE4B5F51B)` | 1010 | 333 color temperature (K) |
| GreenMagentaTintOperatorPlugin | `(0x7376C7BD, 0x51683164)` | 1004 | 891 green-magenta tint |
| ContrastOperatorPlugin | `(0x04007749, 0x6FEBC975)` | 1000 | 339 contrast |
| SaturationOperatorPlugin | `(0x55331E8E, 0x277EB5F9)` | 1007 | 348 saturation |
| AcesOtOperatorPlugin | `(0x2E5F31EB, 0x403B3C5F)` | 1019 | 20002 opacity |
| PhotographicExposureOperatorPlugin | `(0x337EB141, 0x84C88698)` | 1014 | none |
| ReinhardOperatorPlugin | `(0xE277C2BD, 0x271FF804)` | 1006 | 332 highlight compression |
| FilmicOperatorPlugin | `(0x4E729964, 0x396F15E3)` | 1003 | 346 highlight compression, 347 rich shadows |

**A chain changed by script** (corona_environment) survives a save and a reload: Photographic Exposure in place of
Simple Exposure, then White Balance, Green-Magenta Tint, Contrast, Saturation, Filmic switched off (20001 is 0, its
place in the chain stays), Reinhard, ACES OT. Corona gives the operators of a new renderer other ids (10002) in every
session; an operator made by script has 0 until it is set. The id is no order: 10001 is.

**Where Photographic Exposure takes its values from** (maxdrop-zuw.4.3, the setup of `bg.source` above, a
CoronaLightMtl plane of 1 and only this operator in the chain): the operator has none. Under a Freecamera they are the
renderer's 341 to 343. Under a CoronaCam they are the camera's own ISO, f-stop and shutter speed, the renderer's are
ignored (ISO 400, f/8, 1/100 on the camera: 0.35573, with the renderer at 100, 16, 50 and at 800, 4, 25). Under a
Physical camera the f-number and the shutter are the camera's and the ISO is the renderer's (f/8, as made: 0.14822;
f/2: 16 times that; the renderer's ISO 200: twice; the renderer's f-stop and shutter speed and the camera's own ISO
change nothing). Its exposure time depends on `shutter_unit_type` (12 of the camera's block 0): with 0 and 1 it is
`shutter_length_seconds` (13; 0.001, 0.01 and 0.02 give 0.0088932, 0.088932 and 0.17786); with 2 and 3 it is
`shutter_length_frames` (15) divided by the frame rate, and 13 is ignored (3, as made, at 30 frames a second: 1, 0.5
and 0.25 frames give 0.29644, 0.14822 and 0.074110; 0.25 at 24: 0.092638). With the operator off, or tone mapping off,
the pixel is 1.0 under a Freecamera, and with tone mapping off under a CoronaCam too.

**An automatic CoronaSky** (110 is 0) stores the name of the sun it found in 111 and no node in 109
(corona_environment: "FixtureCrnDaySun"); 3ds Max shows "No suitable sun found in the scene" there when the scene's
only CoronaSun is switched off.

From Corona's documentation ("Corona Light", "Corona Sun", "Corona Sky Map", "Tone Mapping Operators", "Corona
Camera", "MAXScript"), not measured: the sky's intensity multiplier 1.0 "produces physically accurate result"; the sun's
size 1 is its default (not stated to be the real sun's size); simple exposure ranges from −20 to 20; white balance is in
Kelvin (2000 to 99999); contrast 1 and saturation and tint 0 change nothing.

### Corona lights, measured

Corona 12 renders on this machine under `3dsmaxbatch` (maxdrop-zuw.4.6, 2026-12-24; the M8 probe had found no
licence). The control render, in every session before its rows: a white diffuse plane under a white background 1.0009 to
1.0019, a CoronaLightMtl at 1.0 reads 1.0; a 640 x 480 frame of a grey light material has 0.50196 in every pixel, so no
stamp or licence mark. The setup, unless a row says otherwise: millimeters, the gamma off, tone mapping off
(`colorMap_enabled`), a pass and a time limit, no denoising, a black environment; a white floor 20 m square
(CoronaLegacyMtl, diffuse 255, no reflection), the light alone 1 m above it, shining down; a Freecamera 0.9 m above the
floor looking down, FOV 60 degrees (0.5 m and 90 degrees for the spheres); a 64 x 64 float bitmap, the mean of the
8 x 8 center pixels, `getPixels ... linear:true`. The scenes are not committed. One pixel unit is one W/(sr m²): Blender
renders the same pixel for the powers below at Light Strength 1 (derived from the radiance, not rendered in Blender).

**CoronaLight, units** (intensity 1000, color white; a rectangle 200 x 200 mm, a disk and a sphere of radius 100 mm):

| Unit (136) | Rectangle, twice the size | Disk, twice | Sphere, twice | Radiance L for intensity I, emitting area A |
|---|---|---|---|---|
| 0 default | 12.496, 48.109 | 9.5971, 37.320 | 9.9604, 39.843 | I |
| 1 lm | 0.14559, 0.14013 | 0.14610, 0.14203 | 0.036940, 0.036942 | I / (683 π A) |
| 2 cd | 0.45738, 0.44024 | 0.45898, 0.44620 | 0.11605, 0.11605 | I / (683 A) |
| 3 lx | 0.0058236, 0.022421 | 0.0044727, 0.017393 | 0.0046420, 0.018568 | I / (683 π) |

- Every row is within 0.2 % of the last column (as the light the floor gets from a rectangle, a disk or a sphere of
  that radiance, averaged over the measured pixels). The default unit and lx follow the area, lm and cd do not. The
  flux in W is π L A: π I A, I / 683, π I / 683 and I A / 683. For a sphere A is its whole surface 4 π r², so 1000 cd
  is π times 1000 lm, not 4 π times.
- `width` (160) is a rectangle's whole width along the light's local X and `height` (161) its whole length along local
  Y (400 x 200 seen from below), and the radius of the disk, the sphere and the cylinder. A rectangle and a disk emit
  along local -Z only; the camera sees L itself.
- A disk and a cylinder are polygons of `segments` (163) corners: with the default 16 the area is 0.9745 of the circle's
  and a default-unit disk as much darker (64 segments: 9.8298); in lm it is not (0.14604).
- The color multiplies (128 grey: 0.502 of white, the gamma off).
- **Emit on both sides** (141): the other side gets the same light as well, in every unit (a rectangle turned away:
  12.496, 0.14559, 0.45738 and 0.0058236 in units 0 to 3, a disk 0.45897 and 0.0044727 in 2 and 3; off: 0), so the
  flux doubles.
- **Cylinder** (radius 50, height 400 mm): lying along X 11.851, 0.044223, 0.13896 and 0.0055242 in units 0 to 3, the
  formulas above with the side area 2 π r h (its 16-sided one); standing 0.032310 in the default unit: the ends do not
  emit. It runs from the light along local +Z by its height, it is not centered.
- **Kelvin** (132 is 1): the brightness of the largest channel stays, the color (linear) is 1, 0.5157, 0.1940 at 3200 K
  and 1, 0.9429, 0.9922 at 6500 K, on the CoronaLight and the CoronaSun alike.
- **IES** (an isotropic file and a cone of 30 degrees, both written by the session; a sphere of radius 10 mm): the file
  gives the shape only, the light keeps the flux of its unit: files of 1000 cd and 2000 cd give the same pixel (0.03691
  at 1000 lm, 0.11593 at 1000 cd, 9.95e-5 at 1 in the default unit, four times that at twice the radius), and the cone
  puts 1.472 W on the floor at 1000 lm (1000 / 683 is 1.464), 4.623 W at 1000 cd, 0.003968 W at 1 (π L A 0.003948).

**CoronaLight, directionality** (162; the rectangle of 200 x 200 mm at 1000 lm, seen from a camera 0.5 m up of FOV 131.1
degrees; the flux: a second camera 2 m up over 18 x 18 m, where a uniform emitter puts 99 %):

| Directionality | Below the light | 15 degrees | 30 degrees | 45 degrees | Flux, W |
|---|---|---|---|---|---|
| 0 | 0.1463 | 0.1282 | 0.0836 | 0.0372 | 1.450 |
| 0.25 | 0.1477 | 0.1294 | 0.0842 | 0.0374 | 1.457 |
| 0.5 | 1.524 | 0.9795 | 0.2311 | 0.0145 | 2.679 |
| 0.75 | 22.20 | 0.0019 | 0 | 0 | 2.927 |
| 0.9 | 23.40 | 0 | 0 | 0 | 2.928 |
| 1 | 23.43 | 0 | 0 | 0 | 2.891 |

The light is not visible directly in this table. The unit does not matter to the shape (from the 0.9 m camera of the
setup, 0.5 gives 10.29 times the uniform pixel in the default unit and in lm, 1 gives 159.5 and 159.4 times). A narrow
light puts twice the flux of its unit on the floor. A quarter does next to nothing.

Between them (maxdrop-zuw.4.29, the same cameras):

| Directionality | Below the light | 15 degrees | 30 degrees | 45 degrees | Flux, W |
|---|---|---|---|---|---|
| 0.3 | 0.1549 | 0.1355 | 0.0878 | 0.0386 | 1.493 |
| 0.35 | 0.1865 | 0.1619 | 0.1025 | 0.0432 | 1.633 |
| 0.4 | 0.2987 | 0.2529 | 0.1475 | 0.0532 | 1.966 |
| 0.45 | 0.6370 | 0.4999 | 0.2276 | 0.0511 | 2.386 |
| 0.55 | 3.537 | 1.442 | 0.0725 | 0.0002 | 2.821 |
| 0.6 | 7.376 | 1.237 | 0.0024 | 0 | 2.882 |
| 0.65 | 13.07 | 0.4990 | 0 | 0 | 2.905 |

With both sides on, each side gives what one side alone gives (0.14559, 1.4985 and 23.3 below the light at 0, 0.5 and
1).

**CoronaLight, a scaled node** (maxdrop-zuw.4.29; intensity 1000; the flux on the floor in W over that at scale 1 in lm,
the same in the default unit, cd and lx within 0.1 %, but the sphere's in the default unit and lx within 0.8 %):

| Shape | 2, 1, 1 | 1, 2, 1 | 1, 1, 2 | 2, 2, 2 | The emitting area |
|---|---|---|---|---|---|
| Rectangle 200 x 100 | 2.000 | 2.000 | 1.000 | 4.000 | X times Y |
| Disk, radius 50 | 2.000 | 2.000 | 1.000 | 4.000 | X times Y |
| Sphere, radius 50 | 1.729 | 1.727 | 1.680 | 4.002 | an ellipsoid: 1.709, 1.709, 1.709, 4 |
| Cylinder, radius 25, height 200, lying | 1.502 | 1.588 | 1.999 | 3.999 | an elliptic one: 1.542, 1.542, 2, 4 |

So the radiance is the unscaled light's and the flux follows the emitting area in every unit, lm too (a rectangle's
1000 lm at 2, 1, 1 is 2.899 W on the floor, 1.449 W unscaled); an IES file changes nothing about it (2.899 W and 1.139 W
for the rectangle and the sphere at 2, 1, 1 with an isotropic file).

**CoronaLight, IES file on each shape** (maxdrop-zuw.4.29; 1000 lm, 1 m up; the pixels below the light and at 15, 30 and
45 degrees, the flux on the floor):

| File, shape | Below | 15 | 30 | 45 | Flux, W |
|---|---|---|---|---|---|
| cone of 30 degrees, sphere of radius 10 | 0.5355 | 0.4851 | 0.3297 | 0 | 1.471 |
| the same, sphere of radius 200 | 0.5359 | 0.4859 | 0.3299 | 0 | 1.473 |
| the same, rectangle 200 x 200 | 2.115 | 1.862 | 1.144 | 0 | 5.441 |
| the same, disk of radius 100 | 2.123 | 1.867 | 1.145 | 0 | 5.451 |
| the same, standing cylinder of radius 50, height 400 | 0.0256 | 0.0727 | 0.1326 | 0 | 0.362 |
| isotropic, standing cylinder of radius 10, height 40 | 0.0017 | 0.0200 | 0.0250 | 0.0161 | 0.807 |
| isotropic, rectangle 200 x 200, facing down and up | | | | | 1.450, 1.450 |
| 1000 cd down, 500 up, the same rectangle down and up | | | | | 1.933, 0.966 |

- **The azimuth**: a file of 1000, 700, 400 and 100 cd at 0, 90, 180 and 270 degrees lights the floor 30 degrees off
  toward +X, +Y, -X and -Y with 0.0411 0.0307 0.0176 0.0070, the node turned 90 degrees with 0.0070 0.0411 0.0307
  0.0176, a rectangle in the same order: phi is atan2(u_y, u_x) of the light's local direction, a VRayIES's, the
  mirror of a photometric web's.
- **The shape sheds it**: a flat light gives 4 cos t times the sphere's candelas at t from its axis, from both faces:
  the file's light above the horizontal leaves the back, and "emit on both sides" changes nothing. Directionality 0.5
  and 1 change nothing either. A cylinder sheds it from its side, inside and out (it is an open tube); its cone row is
  lower than that accounts for, no rule found.
- **Keep sharp pattern** (127, on in a new light): off, the edge of the beam blurs with the size of the light: at 30
  degrees 0.3236, 0.2152 and 0.1929 for spheres of radius 10, 100 and 200 (on: 0.330), 0.774 for the rectangle, 0.799
  for the disk, the flux within 1 % (a cylinder's cone 0.647 W in place of 0.362).
- The shadow of an edge half way up softens with the size as without a file.

**CoronaLight, texture** (color mode 2; maxdrop-zuw.4.29; ramps in u and v seen by the camera, a 128 grey, a white and
three colors as light on the floor): on a rectangle and a disk u runs along local +X and v along local +Y over the whole
face, a disk's over its square, and turns with the node. The color swatch does not count (white over red is white), and
the floor follows the mean of the map, in the default unit and in lm. A sphere wears it spherically (u 0.055 toward +X,
0.249 +Y, 0.5 -X, 0.751 -Y; v from below to above), a cylinder around its axis (u 0.043, 0.124, 0.249, 0.375, v along
its height), seen by the camera; the sphere lights the floor with it, with an IES file too (a cylinder's light with a
map was not rendered).

**CoronaSun** alone (intensity 1, size 1, targeted; the floor's pixel, red green blue). E, the irradiance in W/m² on a
surface that faces the sun, is π times the pixel / sin(height):

| Height | Realistic, no sky | E | Realistic under a CoronaSky of turbidity 2.5 | E |
|---|---|---|---|---|
| 90 | 52.66 44.83 39.43 | 165.4 140.8 123.9 | 50.35 42.36 36.57 | 158.2 133.1 114.9 |
| 45 | 35.23 29.41 24.62 | 156.5 130.7 109.4 | 33.03 27.10 22.10 | 146.7 120.4 98.21 |
| 20 | 13.97 10.81 7.619 | 128.3 99.31 69.99 | 12.21 9.121 6.096 | 112.1 83.78 55.99 |
| 5 | 1.385 0.7080 0.2043 | 49.91 25.52 7.364 | 0.8150 0.3632 0.0806 | 29.38 13.09 2.906 |
| 3 | 0.4545 0.1733 0.0227 | 27.28 10.40 1.363 | 0.1904 0.0588 0.0036 | 11.43 3.530 0.214 |
| 2 | 0.1735 0.0509 0.0016 | 15.62 4.582 0.146 | 0.0499 0.0109 0 | 4.492 0.981 0 |
| 1 | 0.0325 0.0062 0 | 5.850 1.123 0 | 0.0042 0.0005 0 | 0.758 0.086 0 |
| 0 | 0.0001 0 0 | 0.459 0.044 0 | 0 0 0 | 0.010 0.0002 0 |
| -2 | 0 0 0 | 0 0 0 | 0 0 0 | 0 0 0 |

A white surface that faces the sun, the floor away (E = pixel x π; maxdrop-zuw.4.30), at 1, 0.5, 0.25, 0 and -0.25
degrees: red 1.864 0.841 0.465 0.146 0.0004, green 0.358 0.116 0.0525 0.0140 0, blue 0; under the sky red 0.242 0.0504
0.0165 0.0032 0, green 0.0275 0.0030 0.0006 0.0001 0; from -0.5 down nothing.

- The sky's turbidity (its own light multiplied by 0) dims and reddens the realistic sun: at 45 degrees 35.60 29.81
  25.05 at 1.7, 34.85 29.00 24.16 at 2, 29.64 23.62 18.40 at 3.5, 25.32 19.29 14.02 at 5. The sky model (0, 2, 3) does
  not matter to it.
- Only the sky in use dims it (maxdrop-zuw.4.30; a sky of turbidity 5 times 0, the sun at 45 degrees: 35.23 29.41 24.62
  without a sky, 25.32 19.29 14.02 under it): in 3ds Max's slot with `bg.source` 0 (not with Use Map off, not with
  source 1), in `bg.texmap` with source 1 (not switched off, not with source 0 or 2), in LightMix's list with source 2;
  in an override it does not.
- Color mode 0 (direct) and 1 (Kelvin) do not depend on the height: white is 39.577 sin(height), E 124.3 W/m² (39.577,
  27.985, 3.4493 at 90, 45 and 5 degrees); under a sky of turbidity 5 the direct white is the same (27.991 at 45
  degrees; Kelvin was not rendered under a sky); below the horizon too (a surface facing it, 0, -2 and -20 degrees); the
  color multiplies (255 200 150 at 45 degrees: 27.985 21.949
  16.462).
- The intensity multiplies (2: twice). The size multiplier changes no brightness (4 at 45 degrees: 35.19 29.39 24.63).

**CoronaSky** alone, turbidity 2.5, intensity 1, its CoronaSun on with intensity 0 (the floor, then the sky straight up
over about 2.5 degrees):

| Height | 3 PRG Clear Sky (default) | 0 Preetham | 2 Hosek & Wilkie |
|---|---|---|---|
| 90 | 6.279 7.783 11.83 | 7.061 10.80 19.77 | 5.665 8.879 14.43 |
| 45 | 5.477 6.772 10.17; 2.982 3.833 6.342 | 5.760 8.359 14.71; 3.680 5.971 11.98 | 4.543 7.556 12.78; 2.219 3.954 8.090 |
| 20 | 3.937 4.808 6.901; 1.365 1.897 3.343 | 4.772 6.249 9.479; 2.150 3.521 6.548 | 3.853 5.832 8.646; 1.410 2.464 4.861 |
| 5 | 1.595 1.816 2.343; 0.5573 0.7713 1.253 | 3.670 4.209 4.709; 1.681 2.328 3.319 | 2.423 3.119 3.535; 0.8620 1.272 1.980 |

- The intensity multiplies (2 at 45 degrees: 10.95 13.54 20.32), the sun's own intensity does not change the sky, and
  sun and sky add (45 degrees: 38.50 33.87 32.26 together).
- PRG at 45 degrees by turbidity: 3.492 4.769 8.182 at 1.7, 10.40 11.36 14.00 at 5 and the same at 10.
- The mean of the three channels at the ends of PRG's range and with a low sun (maxdrop-zuw.4.30):

  | Turbidity | 90 | 60 | 45 | 20 | 10 | 5 | 3 | 2 | 1 | 0 | -2 | -5 |
  |---|---|---|---|---|---|---|---|---|---|---|---|---|
  | 1.81 | 6.202 | 5.910 | 5.488 | 4.077 | 2.835 | 1.796 | | 0.970 | | 0.438 | 0.118 | 0.0054 |
  | 2.5 | 8.631 | 8.118 | 7.473 | 5.215 | 3.339 | 1.918 | 1.262 | 0.952 | 0.649 | 0.407 | 0.112 | 0.0051 |
  | 4.89 | 14.65 | 13.47 | 11.88 | 6.869 | 3.547 | 1.704 | | 0.777 | | 0.333 | 0.092 | 0.0041 |

- Preetham and Hosek & Wilkie with a low sun, 3, 2, 1, 0, -2 and -5 degrees: 3.847 3.667 3.502 3.324 3.320 3.322 and
  2.321 1.932 1.497 1.070 1.073 1.072: below the horizon they stay as at it. By turbidity (2, 3.5, 5 and 10): Preetham
  9.461 11.57 14.35 21.11 at 45 degrees and 7.911 6.924 7.574 9.716 at 20, Hosek 7.807 9.562 11.97 25.55 and 5.827 6.827
  8.114 11.38.
- Rawa-fake (1) with its sun on: 1.987 3.994 6.378 at every height from 90 to -5, at turbidity 2.5 and 5.
- **The ground color** (103; turbidity 2.5 unless said; the mean over that of a ground of 0.2): it changes nothing in
  Preetham and Rawa-fake. PRG: black 0.867 0.884 0.896 0.942 0.973 0.980 at 90, 60, 45, 20, 5 and 0 degrees, 128 grey
  1.213 1.195 1.163 1.100 1.042 at the first five, white 1.609 1.549 1.468 1.277 1.123 1.106; at turbidity 1.81, 45
  degrees, 0.873 and 1.594, at 4.89 0.932 and 1.323, at 90 degrees 0.914 and 1.408; (200, 100, 50) at 45: 7.891 7.466
  10.20. Hosek at 45 degrees: 7.335 over black, 11.90 over white, 9.471 over (200, 100, 50).
- **Which sun** (maxdrop-zuw.4.30; two to four CoronaSuns of different heights, made in several orders): one that is
  off is passed over, and one that is hidden, itself or by its layer, while another is on and shown (all hidden: one of
  them; a hidden one picked by hand is followed, 3.933 4.804 6.897 as when it is shown); among the others neither the
  first nor the last made nor the first name is taken (of A, B, C and D made in either order C, of A and B A), but
  always the one whose name 111 holds after the render, saved and loaded again too. By hand with none picked, and with a
  Point or an Omni picked: as automatic. Without a CoronaSun (111 is "No suitable sun found in the scene"): a sun
  straight above, in each model.
- corona_environment as it is (turbidity 3.5, a ground of 0.301, horizon blur 0.1, altitude 300, x 0.7): 3.584 4.785
  6.305; at turbidity 2.5 and a ground of 0.2 2.683 4.064 6.034, without the blur and the altitude 2.701 4.086 6.057.
- A CoronaSun that is switched off is no sun to the sky, chosen automatically or by hand (by hand: rendered at 45
  degrees only): whatever its height, the floor gets what a sun straight above gives (6.27 7.77 11.82). Rawa-fake (1)
  with the sun off: 1.985 3.990 6.371.

**Exposure** (tone mapping on; a CoronaLightMtl plane of 0.5). Every operator switched off renders as tone mapping off
(0.5); the default stack gives 0.3743. Simple Exposure is in stops: 0, +1, -1 and +3 give 0.5, 1, 0.25 and 4.
Photographic Exposure multiplies by 5.6917 · ISO · t / N², t = 1 / shutter speed and N the f-number as stored:

| ISO, f-stop, shutter speed | Pixel / 0.5 | 5.6917 · ISO · t / N² |
|---|---|---|
| 100, 16, 50 (a new renderer's) | 0.044466 | 0.044466 |
| 200, 16, 50 | 0.088932 | 0.088932 |
| 100, 8, 50 | 0.17786 | 0.17786 |
| 100, 5.6, 50 | 0.36299 | 0.36299 |
| 100, 16, 25 | 0.088932 | 0.088932 |
| 400, 5.6, 125 (corona_environment) | 0.58078 | 0.58078 |

The factor is 1.4305 times the VRayPhysicalCamera's (12.5 / π · ISO · t / N², **Exposure factor** of
[Cameras](#cameras); without its lens term), which is 12.5 · 683 / 1500: V-Ray's pixel is the floor's lx / 1500,
Corona's lx / (683 π), so one photographic setting shows a light in photometric units (lm, cd, lx) equally bright in
both. That does not hold for default units and glowing materials. The two operators in one chain multiply
(Photographic Exposure at 100, 16, 50, then Simple Exposure +1: 0.088932 on a plane of 1).

What that means for an import (derived): in Corona a CoronaLight of 1 in the default unit and a CoronaLightMtl of 1
have the same radiance, 1. MaxDrop multiplies lights and the World by Light Strength, but not a material's own
emission (CoronaLightMtl, self-illumination).

- Light Strength 1: every source keeps Corona's ratio to the others; the stops are log2(5.6917 · ISO · t / N²) for
  Photographic Exposure and the stored value for Simple Exposure.
- Light Strength 1.43 (π · 683 / 1500, the V-Ray value): the lights are right with 0.52 (log2 of 1.43) stops less,
  which for Photographic Exposure are the V-Ray formula's stops; glowing materials are then 0.52 stops too dark.

**Corona's own environment** (`bg.source` 1, no light, a camera 0.9 m up of FOV 120 degrees over a white diffuse
patch, a mirror (Fresnel IOR 999) and a refracting patch of IOR 1, with the background around them):

| Setting | Diffuse | Mirror | Refraction | Camera |
|---|---|---|---|---|
| `bg.color` white | 1 | 0.996 | 1 | 1 |
| `bg.color` (0.2, 0.4, 0.6) | 0.2 0.4 0.6 | 0.199 0.398 0.598 | 0.2 0.4 0.6 | 0.2 0.4 0.6 |
| and the direct override (0.8, 0.1, 0.5) | as above | as above | as above | 0.8 0.1 0.5 |
| and the reflections override | as above | 0.797 0.100 0.498 | as above | as above |
| and the refractions override | as above | as above | 0.8 0.1 0.5 | as above |

The three overrides do the same with `bg.source` 0 over 3ds Max's background (0.2, 0.4, 0.6). Over a black environment
the three together show in the camera, the mirror and the refraction and give the diffuse patch 0: an override lights
no diffuse surface.

With `bg.source` 2 the overrides count too, each once per map of LightMix's list (`bg.mapCount`, 1111;
maxdrop-zuw.4.30): with 1, 2 and 3 maps, whatever their colors (3 with one color in the list too), the camera sees a
direct override of 0.8 as 0.8, 1.6 and 2.4, the mirror and the refraction theirs alike, and none lights the floor. With
`bg.mapCount` 0 all three show black. A map in an override: a Bitmap of (0.2, 0.4, 0.6) shows as 0.4 0.8 1.2 with two.

**A map in 3ds Max's environment under Corona 12** (`bg.source` 0; maxdrop-zuw.4.26; the images, the directions and the
rows of [Environment, measured](#environment-measured), 3ds Max's gamma off):

| Map | Corona 12 |
|---|---|
| a Bitmap, spherical, U offset 0; 0.15: u toward +X, +Y, -X, -Y | 0.751, the seam, 0.249, 0.500; 0.600, 0.851, 0.098, 0.349; v 0.614 and 0.390 at +20 and -20 degrees |
| fixture_dome.png at U offset 0.15 | blue, white, red, green above, yellow, black, cyan, magenta below |
| a VRayBitmap, spherical, horizontal rotation 0; 30 | 0.5, 0.751, the seam, 0.249; 0.584, 0.835, 0.082, 0.333 |
| the same at 0, its own U offset 0.15, U tiling 2 or W angle 30 | as untouched |
| the white floor under a white Bitmap; 128 grey; (51, 102, 153) | 0.9999; 0.5020; 0.2000, 0.4000, 0.6001 |
| the same under fixture_dome.png, U offset 0; 0.15 | 0.5004, 0.5008, 0.5013; 0.5003, 0.5015, 0.5005 |
| the same under the ramp | 0.5014, 0.7551, 0 |
| a VRayBitmap (Auto) of the 128 grey: the floor | 0.2159 |

The same in Corona's own environment (`bg.texmap` with `bg.source` 1; maxdrop-zuw.4.30): the floor under the 128 grey
0.5025, under (51, 102, 153) 0.2002 0.4005 0.6008, under fixture_dome.png 0.5009 0.5035 0.5019; u toward +X, +Y, -X, -Y
0.751, the seam, 0.249, 0.500, at U offset 0.15 0.600, 0.851, 0.098, 0.349, v 0.614 and 0.390 at +20 and -20 degrees.
And in each of the three overrides, for its own rays: u and v the same (a mirror shows them times 0.996).

So a map there faces as in V-Ray, the U offset included, and is worth a background of its color: the unit above. With the
gamma on the grey Bitmap's floor is 0.2195: Corona decodes it as V-Ray does ([Scene gamma](#scene-gamma)), and with the
gamma off the light of a map of light and dark parts differs from the World's as V-Ray's does. A 3dsmaxbatch session that
had not switched the gamma on before switching it off rendered every Bitmap decoded, as in maxdrop-6n0.6.18: a 128 grey
Bitmap (0.502 with the gamma off) is the control to render first.

**A CoronaLight in MaxDrop** (`maxdrop/convert/lights/corona.py`, maxdrop-zuw.4.15). A sphere is a point light of its
radius, a rectangle and a disk an area light of their whole size where the node stands (a cylinder a mesh: below).
Blender's power per side, times Light Strength: π I A in the default unit, I / 683 in lm, π I / 683 in cd, I A / 683 in
lx, with A in m², a disk's that of its polygon of `segments` corners. So Corona's brightness is met at Light
Strength 1. Emitting on both sides, the side Blender's area light has keeps its whole power (Corona doubles the flux in
every unit; a VRayLight in lm and W halves the side's). A scaled node multiplies the flux by its emitting area in every unit
(`area_factor`, maxdrop-zuw.4.29: X times Y for a rectangle and a disk, an ellipsoid's and an elliptic cylinder's area
over the round one's, the cylinder's only with an IES file: else its mesh grows), and a round light's radius by the
root of that; Blender widens an area light with the object itself. Cycles 5.2 gives 2.905 W for the rectangle at 2, 1,
1 in lm (Corona 2.899) and 1.137 W for the sphere (1.139), which stays round: the floor below it gets 0.0631 (0.0739).
The temperature's color is `texmaps.corona_kelvin` (3200 K: 1, 0.5144, 0.1959), linear whatever the scene's gamma, as
the temperature of the other lights. 122, 128 and 119 are the object's visibility to camera, glossy and transmission
rays (Cycles). 124 (IES on) is 1 on nearly every CoronaLight a script makes, also without a file: only with a file in
125 does it mean anything. The exclude list and "visible in caustics" off are not imported: a line in the report each.
"Occlude other lights" off is one too, though it is what Blender does anyway: its lights never block another's light.

**The rest of a CoronaLight in MaxDrop** (maxdrop-zuw.4.16; the numbers are Cycles 5.2 at Light Strength 1 in the setups
above; 4.2.23 and 4.5.16 render the same but for the IES files, 0.995 and 1.009 of Corona there). A line in the report
each.

- **Cylinder** (`corona_cylinder`, maxdrop-em3.172): Blender has no cylinder light, so it is a glowing mesh, as a V-Ray
  mesh light is: the side of its polygon of n = `segments` corners (64 below 3, at most 1024) from where the node
  stands along +Z, a corner on +X, bright outside, black inside, no ends. Its radiance is I in the default unit,
  I / (683 π A) in lm, I / (683 A) in cd and I / (683 π) in lx, A = 2 r n sin(π / n) h the side's area without the node's
  scale: the scale widens the mesh and so the flux. The imported light, radius 50 and height 400, intensity 1000,
  lying: 11.852, 0.044238, 0.13898, 0.0054970 in the four units (Corona 11.851, 0.044223, 0.13896, 0.0055242); standing
  0.032549 (0.032310). The flux of one of radius 25 and height 200 at a scale of 2, 1, 1: 1.510 times the unscaled
  one's (1.502); 1, 2, 1: 1.574 (1.588); 1, 1, 2: 2.000 (1.999); 2, 2, 2: 3.997 (3.999). Blender 4.2.23 and 4.5.16 give
  the same within 0.1 %. 1.3.0 made it a point light of its radius, 9.910 under the lying and the standing one. A
  radius or height of 0 in lm or cd is no light and a line (Corona's: not measured). "On" and 122, 128 and 119 are the
  object's, which casts no shadow, as no Blender light blocks another's (whether Corona's cylinder blocks one: not
  measured). EEVEE shows it glowing and lights nothing with it (rendered on 4.2.23 and 5.2, its raytracing off and on).
  With an IES file read it is a point light: next.
- **IES**: a file found (as a VRayIES's) and read makes it a point light with an IES Texture, its flux the one of its
  unit whatever the file's. The isotropic file gives 0.03708 at 1000 lm and 0.11649 at 1000 cd (1.005 of Corona), a cone
  of 30 degrees puts 1.500 W on the floor (1.019). The file is turned as a VRayIES's of no rotation, as measured. A
  disk, a cylinder and a rectangle become a sphere (of their radius; of the disk of the rectangle's area) whose nodes
  weigh the file by 4 |cos t| (both faces) or, a cylinder, by 4 / π sin t; EEVEE's plain light gets the flux that leaves
  (maxdrop-zuw.4.29). Cycles 5.2 with the cone, below, at 15 degrees and in all: the rectangle 2.130 1.963, 5.66 W
  (Corona 2.115 1.862, 5.44), the disk 2.134 1.970, 5.67 W (2.123 1.867, 5.45), the cylinder 0.023 0.165, 0.67 W (0.026
  0.073, 0.36; the isotropic file 0.649 W for 0.807): the inside of the tube is not modeled. "Keep sharp pattern" is not
  read: a light of some size blurs the beam's edge in Cycles as Corona's does with it off (at 30 degrees 0.215 for the
  sphere of radius 100, 0.747 for the rectangle). Under a node scaled unevenly Cycles bends the file with the scale (the
  rectangle at 2, 1, 1 with the isotropic file: 0.047 at 45 degrees toward X, Corona 0.076; as bright below). A texture
  is left out with a file. Files of type A or B: not measured, a flat shape's flux in EEVEE is then the file's own.
  A file that is not found, not read or has a ballast factor of 0: the light as without one.
- **Directionality** of a rectangle and a disk: Blender's spread and a factor on the power, linear between these rows
  (those between 0.25 and 0.75 from maxdrop-zuw.4.29, the spread that gives Corona's pixel below the light). The factor
  is Corona's flux over that at 0.

  | Directionality | Spread, degrees | Factor | Below | 15 degrees | 30 degrees | 45 degrees |
  |---|---|---|---|---|---|---|
  | 0 | 180 | 1 | 0.1464 | 0.1279 | 0.0832 | 0.0372 |
  | 0.25 | 180 | 1.005 | 0.1471 | 0.1285 | 0.0836 | 0.0374 |
  | 0.3 | 177.9 | 1.030 | 0.1549 | 0.1359 | 0.0884 | 0.0387 |
  | 0.35 | 170.7 | 1.126 | 0.1864 | 0.1616 | 0.1030 | 0.0438 |
  | 0.4 | 150.2 | 1.356 | 0.2986 | 0.2494 | 0.1490 | 0.0570 |
  | 0.45 | 114.9 | 1.646 | 0.6365 | 0.4899 | 0.2458 | 0.0621 |
  | 0.5 | 77.8 | 1.848 | 1.544 | 0.989 | 0.279 | 0 |
  | 0.55 | 51.3 | 1.946 | 3.536 | 1.671 | 0.001 | 0 |
  | 0.6 | 34.1 | 1.988 | 7.356 | 1.438 | 0 | 0 |
  | 0.65 | 23.7 | 2.003 | 13.04 | 0.407 | 0 | 0 |
  | 0.75 | 14.4 | 2.019 | 22.16 | 0 | 0 | 0 |
  | 0.9 | 4 | 2.019 | 23.54 | 0 | 0 | 0 |
  | 1 | 0 | 1.994 | 23.23 | 0 | 0 | 0 |

  Below the light within 1.3 % of Corona's; at 0.5 Blender's cone ends at 38.9 degrees, so 30 degrees is 1.21 times
  Corona's and 45 is dark. EEVEE ignores the spread.
- **Texmap** (color mode 2): on a rectangle and a disk the converted map drives the Color of the light's Emission, over
  Texture Coordinate > UV, whatever its map channel: Blender's runs from 0 to 1 along the light's local X and Y over the
  face, a disk's over its square, as Corona lays it. `Light.color` multiplies the nodes, so it is
  white; EEVEE ignores the nodes and draws that white. A 3D map in object space takes Texture Coordinate > Object: the
  light's own space on 4.5 and 5.2, the world's on 4.2 (rendered); one in world space and a Falloff read the light's
  face as a surface. Blender's point light has one UV all over: a sphere and a light with an IES file keep
  their color, where Corona's wear the map; so does a cylinder, whose light with a map was not rendered. A map made of
  colors alone gives its color to a light of any shape.

**A CoronaSun in MaxDrop** (the same module, maxdrop-zuw.4.17). A sun of angle 0.53 degrees times the size multiplier
(the VRaySun's; Corona's disc was not measured), its strength E above, in W/m², times the intensity, met at Light
Strength 1 too. Color mode 0 and 1: 39.577 π = 124.3 at every height, times the color or `texmaps.corona_kelvin`. Mode
2: the row of its height; between two rows ln E is linear in the air mass (Kasten and Young; the rows of 45
and 20 degrees are found from their neighbors within 3 %), toward a row of 0 E is linear in the height. Without a
CoronaSky in use the rows without a sky; with one, those of turbidity 2.5 times exp(−k m (T − 2.5)), m the air mass and
k 0.0757,
0.0966, 0.129 red green blue, fitted on the pixels at 45 degrees (within 3 % of all five); that it holds at other
heights is an assumption. A turbidity outside 1.7 to 5 takes the nearest of the two, one that is animated or not
stored is 2.5, and from 0.25 degrees below the horizon a realistic sun is 0 W, as rendered (at the horizon it
still has 0.459 W/m² of red): a line in the report each. The sky is
the one in use (`bg.source`: the environment slot's, or `bg.texmap`'s), as measured; one in LightMix's list, which dims
the sun in Corona, is not read.

**Corona's exposure in MaxDrop** (`maxdrop/convert/tonemap.py`, maxdrop-zuw.4.20). With Corona at reference 0 of the
RenderEnvironment and 331 on, the chain from 390 is walked over 10001 to its start, at most 64 operators, none twice;
an operator with 20001 off is absent. `scene.view_settings.exposure` is the sum of Simple Exposure's stops and
log2(5.6917 · ISO · t / N²) of Photographic Exposure, not lowered by Light Strength: corona_lights 1.5,
corona_environment −0.7839. N and t are the renderer's, under a Physical camera the camera's. A scene camera with an
exposure of its own comes first; under a VRayPhysicalCamera without one the renderer's values are taken (not measured, a
line). Seen through a camera that is not built, a CoronaCam for one, Photographic Exposure is a line and no exposure,
and Simple Exposure is used with a line: the CoronaCam's tone-mapping override is not read. A chain that breaks before its
start gives no exposure, since the operator lost may be one. A view through no camera takes the first camera's values. A
file without a camera sets the exposure too (neither fixture has one), but for 0 stops, or when an earlier file of the
same import gave the exposure or the scene camera. The other operators that are on are one line, those at the
values above left out.

Not measured: PRG Clear Sky's ground color with the sun below the horizon; two CoronaSuns of the name in 111 (the first
in scene order is taken); the sky's altitude and horizon blur each alone, its volume effect and clouds, "affect ground"
off; the realistic sun under another turbidity at other heights than 45 degrees; a textured CoronaSun;
`nondirectionalFake`, an IES file of photometric type A or B; a system unit other than millimeters; Reinhard's and
Filmic's curves.

## Proxies

Two geometry classes whose mesh is in a file beside the scene. `proxies` shows both nodes and one `.vrmesh`
(`proxies.vrmesh`); `proxy_voxels` shows ten VRayProxy nodes and three more files: `proxy_voxels.vrmesh` (three meshes
in a single file), `proxy_frames.vrmesh` (a growing box, frames 0 and 1) and `proxy_cut.vrmesh` (one mesh in two
voxels); `corona_proxy` shows six Corona proxies and their file, `corona_proxy.cgeo`; `proxy_layouts` shows two VRayProxy
nodes, of a file in the older layout and of one with hidden map channels: `proxy_old.vrmesh`, `proxy_hidden.vrmesh`.
What only scratch files showed is marked *probe*. MaxDrop makes a mesh of both classes.

| Class | Block 0 |
|---|---|
| VRayProxy `(0x6CF53873, 0x1FF85498)` | 0 fileName, 52 fileNamePreview (type 9, a file), 1 display (3 as created: *probe*), 2 proxy_scale, 20 flip_axis, 3 anim_type, 4 anim_offset, 5 anim_speed, 6 import_useExplicitNormals, 7 import_weldVertices, 38 / 39 first_map_channel (forced), 53 / 54 / 55 Alembic layers (count, on, file), 10 to 14, 23 to 27 and 33 to 37 lists of objects shown |
| CProxy (Corona proxy) `(0x2B0264BC, 0x05EC07F5)` | 0 filename (type 9), 1 cacheInRam, 3 pointcloudDensity, 4 viewportIconSize, 5 animationEnabled, 6 animationMode, 7 animationOffset, 8 animationSpeedMultiplier, 9 filenameeditbox (type 9, the same asset as 0), 10 subMeshesVisibility, 11 forceFileUnits (-1 as created; a unit, [below](#the-cgeo-file)), 12 cosmosAssetId, 13 previzType |

- Both have superclass `0x10` and one reference, the block at slot 0.
- The file parameter holds an asset id. Its record in `FileAssetMetaData3` ([Asset metadata](#asset-metadata)) has the
  type `ExternalLink`, not `Bitmap`; two proxies that name one file share one record. The path is what the user gave: a
  bare name stays bare, with an empty third string when 3ds Max did not find the file. When it did, the third string is
  the absolute path it found; a path given as absolute is stored whole (both *probe*).
- The `.max` holds no mesh of either proxy: the parameters and the asset record are all there is. A VRayProxy shown as
  39,600 triangles makes the scene no larger than one shown as 12, and a scene whose `.vrmesh` was deleted loads with an
  empty mesh. Found or not, only the paths and the VRayProxy's lists 11 to 14 differ, the names and ids of the objects
  in the file (all *probe*).
- `display` is what the viewport shows: 0 a bounding box (the fixtures' nodes: 8 vertices, 12 faces), 4 the whole mesh,
  1 and 3 the preview, 2 a point (these three *probe*).
  With 4, `snapshotAsMesh` gives the file's mesh: that is how the sidecars' lines of the proxies were taken. A file that
  does not exist (`FixtureVoxMissing`, `FixtureVoxAlembic`) gives an empty mesh.
- `flip_axis` takes `(x, y, z)` of the file to `(x, -z, y)`, then `proxy_scale` multiplies it (`FixtureProxyFlip`:
  2.5, `FixtureVoxProxyFlip`: 0.5). The node's own transform applies after both.
- An animated file as created (`anim_type` 0, `anim_offset` 0, `anim_speed` 1): scene frames 0 and 1 show the file's
  first and second frame (`FixtureVoxFrames`). `FixtureVoxFramesAnim` (1, 1.0, 0.5) shows the file at `anim_offset` +
  `anim_speed` x the scene frame: its second frame at frame 0; at frame 1, half a frame past the file's last, the
  vertices of that frame + 0.5 x channel 7.

What MaxDrop follows of a VRayProxy (`maxdrop/convert/proxies.py`): the file, looked up by the rules of the textures,
`flip_axis` and `proxy_scale` (an animated one at frame 0). An animated file gives its first frame with a line; its
playback, `display`, the list of the objects shown and the import switches (6, 7, 38, 39) are not followed, and an
Alembic file is not read. The proxies of one file, flip and scale are one mesh. The distinct proxy meshes of a scene, of
both classes together, may have 10 x 2^20 face corners (3.5 million triangles). One mesh of 3,495,000 triangles with
three mapping channels, no two faces sharing a vertex, peaked at 1.85 GB in Blender 5.2 as a `.vrmesh` and at 1.86 GB as
a `.cgeo` (1.47 GB where faces share vertices and no two corners a normal; maxdrop-r9a.15), 1.71 and 1.91 GB when
measured again (maxdrop-r9a.24: other files, the `.cgeo` named by proxies in two more units), against 0.24 GB with
proxies of 12 triangles (maxdrop-r9a.13). Eight channels would pass 2 GB, so a mesh counts a third of its map corners
(the vertex color's too), or of its map vertices, or its vertices, where that is more than its corners. A `.cgeo`'s
normals count with the map vertices: three channels, no shared vertex and a normal per corner peaked at 2.06 GB while
they did not. With them the heaviest such mesh has 2.62 million triangles (1.62 GB), and one of 3,495,000 triangles
with two channels fits (1.68 GB; maxdrop-r9a.24).

A mesh past that budget is made of the preview its `.vrmesh` holds ([below](#the-vrmesh-file)), with the same flip,
scale, offset and modifiers; one line per file says so. That holds for a further mesh of a file that is there (another
object offset, other modifiers) too. The previews have a budget of their own, 2 x 2^20 face corners (699,050 triangles),
counted the same way, each distinct mesh once: they take nothing from the whole meshes, and little may be left of the
first budget when one is needed. A file whose preview is missing, damaged or past that budget leaves an empty, its line
gives both reasons; a `.cgeo` has points for the viewport, no preview mesh, and leaves an empty. Measured on Blender 5.2
with written files, no two faces sharing a vertex (maxdrop-0nh.15), committed memory:

| Whole mesh, 3,495,000 triangles, three mapping channels | Previews | Without them | With them |
|---|---|---|---|
| `.cgeo`, named by two more proxies in other units | one file, plain and flipped, 349,525 triangles each | 14.4 s, 1.91 GB | 14.3 s, 1.97 GB |
| the same | one of 699,050 triangles, its file wanted again by the last node | | 14.8 s, 1.99 GB |
| `.vrmesh` | its own, flipped, and another file's, 349,525 triangles each | 12.8 s, 1.69 GB | 13.8 s, 1.69 GB |
| `.vrmesh`, at three object offsets | its own at the second and third, 349,525 triangles each | 13.2 s, 1.74 GB | 14.2 s, 1.75 GB |

The last row is from maxdrop-0nh.37, its seconds those of Blender's whole run; before it that case came to 2.01 GB, with
previews and without. At the second offset all points were made once more in double precision, only to check them, while
the file's mesh and the first one made of it were held; they are checked in slices now. When a preview of 699,050
triangles of another file is made first, the peak is 1.82 GB. Wanted last, that preview has no room left beside the two
others, and the peak stays at 1.74 GB.

Of 45 downloaded scenes with proxies 15 pass the budget of the whole meshes, with 100 files. The previews that stand in
come to 0.03 to 0.64 million corners in 14 of them. The last one shows files at many object offsets and needs 2,099,988,
2,836 more than there are: 2 of its 2,318 proxies stay empties, where 173 were. All 455 `.vrmesh` files of the 45 scenes
have a preview that is read, of 10,000 triangles at most; 383 of them hold a larger mesh, and 288 of those previews have
9,900 or more (maxdrop-0nh.15).

All this is the import option *Proxies: Up to the Budget*, the default. With *Preview Meshes* every `.vrmesh` gives
its preview, counted against the first budget, the only one then: one line says of how many files, and a preview past it
leaves an empty. A `.cgeo`, and a `.vrmesh` whose preview is missing or damaged (a line), is built whole within the same
budget. With *All* every proxy is its file's own mesh and nothing is counted: what is left are the limits of the readers
for one file (64 million vertices, 128 million face corners) and those of a scene pack's unpack; the memory is the
scene's. Previews that reach the budget, 3,495,000 triangles with material IDs, no shared vertex and no mapping channel,
stay far within 2 GB (Blender 5.2, written files, committed memory; maxdrop-0nh.16): one preview 7.7 s and 1.11 GB, four
of 873,750 triangles from three files 5.9 s and 0.95 GB, one shown at four object offsets and flipped, of which only the
first fits, 7.4 s and 1.18 GB.

What MaxDrop follows of a Corona proxy: the file, looked up the same way and read whatever its name ends in, but `.abc`,
and forceFileUnits. The mesh is scaled from the file's unit to the scene's as [Units](#the-cgeo-file) says. The proxies
of one file and unit are one mesh. Every face gets one smoothing group and the file's normals make the sharp edges: an
edge is sharp where two of its faces have normals at one of its ends that differ by more than 1e-4 in x, y or z (the
fixture has one direction as 1.0 and as 0.99999994). `corona_proxy` has 9 such edges, those of the source's normals; the
normals themselves are not taken over, so a normal set by hand bends no shading. A modifier that is evaluated above the
proxy keeps the sharp edges; below a TurboSmooth or MeshSmooth they are left out, for 3ds Max's own mesh of the proxy
has no normals either. A file of several snapshots gives its first, with a line; a point cloud, hair and blocks of an
unknown kind are a line per file. Parameters 1 to 8, 10, 12 and 13 are not followed.

### The .vrmesh file

Version `0x1000`, as V-Ray 5.2 writes it from 3ds Max. Little-endian. Every byte of the five fixture files and of seven
probe exports has its place in this layout; the values whose meaning is not known are under [Open](#open).

| Offset | Type | Meaning |
|---|---|---|
| 0 | 7 bytes | `vrmesh` and a NUL |
| 7 | `u32` | version, `0x1000` |
| 11 | `u64` | offset of the voxel tables, at the end of the file |

The voxel tables, one per frame (one for a static export, two in `proxy_frames.vrmesh`): a `u32` count, then as many
records of 36 bytes: `u64` offset of the voxel, 6 `f32` its bounding box (minimum, maximum), `u32` flags (1 geometry, 2
the preview). A `u32` 0 ends the file. Every frame has voxels of its own, with all their channels, and a preview of its
own. The box of a voxel of an animated file also holds the vertices one frame on (vertex + channel 7).

A voxel is a `u32` count of channels, their 16-byte heads, their data in the same order, then one `u32` sum each:

| Head | Type | Meaning |
|---|---|---|
| 0 | `u32` | size of an element in bytes |
| 4 | `u32` | count of elements |
| 8 | `u16` | channel id |
| 10 | `u16` | id of the channel it depends on |
| 12 | `u32` | flags, below |

Flag `0x10` is compression: the data is a `u32` packed length and a zlib stream that unpacks to exactly size x count
bytes. Without it, the data is the size x count bytes themselves with no length, as all 16 channels of
`proxy_old.vrmesh` ([the older layout](#the-older-vrmesh-layout)) have it. The low bits go with the kind of channel:
`0x1` on 0, 4, 7 and 1000 + k, `0x2` on 1, 5 and 2000 + k, `0x4` on 3, 8 and 12, `0x8` on 6. `0x400` is on every channel
listed below but 0, 1 and 6 of the preview voxel.

The sum is modulo 2^32: the unpacked data as `u32` words, plus size, count, both ids and flags. Channel 12 of the
fixtures has 71 to 167 bytes, the 1 to 3 left over all 0: how such a rest counts is not shown. A channel of no elements
(*probe*) has another word there.

| Channel | Element | Meaning |
|---|---|---|
| 0 | 3 `f32` | vertices |
| 1 | 3 `i32` | faces: vertex indices from 0 |
| 3 | 20 bytes | first 3 `f32`: the node's wire color |
| 4, 5 | 3 `f32`, 3 `i32` | normals, and the faces' indices into them |
| 6 | `u32`, `u16`, `u16`, `i32` | per face: smoothing groups, visible edges (bits 1, 2, 4 for its edges 1 to 3), material ID from 0, the ID again (the one V-Ray takes, below) |
| 7 | 3 `f32` | in an animated export, the velocity of each vertex: its move in a frame, in units of length |
| 1000 + k, 2000 + k | 3 `f32`, 3 `i32` | mapping channel k: its vertices, and the faces' indices into them (0: vertex color) |
| 8, 12 | strings and counts | of the preview voxel: names of channels and materials; the objects (below) |

- The file's vertices are in another order than the source's; its faces are in the source's order, but in a mesh cut
  into voxels. `tests/fixtures/proxies.mesh.jsonl` holds the source mesh: the decoded file equals it face by face
  (positions, channels 1 and 3, smoothing groups, visible edges, material IDs), 8 vertices and 12 faces.
- A material ID is one less than 3ds Max's, as elsewhere in the `.max` format.
- The preview voxel holds a simplified mesh of the frame, not a part of its faces: 66 triangles for the 68 of
  `proxy_voxels.vrmesh`, of which 64 are faces of the mesh, 14 for the 48 of `proxy_cut.vrmesh`, of which 2 are. In the
  fixture files every one of its corners is a vertex of the mesh and the boxes of both are the same; the four files of
  12 triangles have all of them in it. Its faces are unwelded, three vertices each. Channel 6 has smoothing groups 0, the
  first material ID 0 and the material ID in the second; there is no mapping channel. A reader of the mesh takes the
  voxels with flag 1 only.
- `tests/fixtures/proxy_voxels.mesh.jsonl` holds 3ds Max's own mesh of each node of `proxy_voxels`; the three decoded
  files equal it face by face, in its order of vertices and faces (maxdrop-r9a.4):

  | File | Geometry voxels per frame | Vertices | Faces |
  |---|---|---|---|
  | `proxy_voxels.vrmesh` | 3 | 8 + 26 + 6 | 12 + 48 + 8 |
  | `proxy_frames.vrmesh` | 1, two frames | 8 | 12 |
  | `proxy_cut.vrmesh` | 2 | 20 + 20 | 24 + 24 |

- A mesh of more faces than the exporter's `facesPerVoxel` is cut into several geometry voxels, whose vertices on the cut
  are in both. `proxy_cut.vrmesh` is a plane of 48 faces and 35 vertices exported at 30: cut at its middle, the faces of
  a voxel in an order of their own. Without that argument the limit is 20,000: 20,000 faces stay in one voxel, 20,200 do
  not (*probe*). `oneVoxelPerMesh` turns the cut off (*probe*).
- 3ds Max's mesh of a file is its geometry voxels joined, the last of the table first, each with its vertices and faces
  in the order of the file. Nothing is welded: the vertices on a cut stay double (40 for the plane's 35), with the
  node's `import_weldVertices` at its default, 1.
- Exported one file per object, the vertices are in the object's own space; exported as a single file, in world space,
  each object in voxels of its own (`proxy_voxels.vrmesh`: one each).
- A voxel has the mapping channels its mesh has: the pyramid of `proxy_voxels.vrmesh` has none, the sphere only
  channel 1. In 3ds Max's mesh such a voxel's faces have `(0, 0, 0)` at every corner in a channel that another voxel has.
- 3ds Max's two hidden map channels, -1 (vertex illumination) and -2 (vertex alpha), are stored by the same rule: 1000 +
  k and 2000 + k give 999 with 1999 and 998 with 1998. `proxy_hidden.vrmesh` is V-Ray's export of a box with both
  (`proxy_layouts`), and V-Ray's mesh of it has them again, corner by corner; channel 8 does not name them. MaxDrop
  leaves out every 1000 + k and 2000 + k with k from 990 up (3ds Max's channels end at 99) and reads the rest. Six local
  files have such channels: 999 in two, 998 in two, 997 and 998 in two. With them left out all six equal V-Ray's mesh in
  vertices, faces and the mapping channels from 0 up (seen only in files not committed; 997: [Open](#open)).
- Of the two material IDs of channel 6, V-Ray takes the second, the `i32`: `proxies.vrmesh` with the first at 0 and the
  second at 0 to 11 shows the IDs 1 to 12 (*probe*). The fixtures' are equal. In 8 of 304 local files of version
  `0x1000`, all without channel 3, they are not, and V-Ray's IDs are the second on every face (seen only in files not
  committed). MaxDrop reads the second. The mesh it makes has 16 bits for an ID: a face whose ID is below 0 or above
  65535 gets the first material, with a line (what V-Ray does with one is not measured).
- Channel 7 is a forward difference: the move over the next 8 ticks, scaled to a frame, at 25, 30 and 60 frames per
  second (*probe*). In `proxy_frames.vrmesh` a width that grows by 2 a frame and a height that grows by 10 give 1 and 10.
- Channel 8: a `u32` count and as many names of mapping channels (`vray_max_channel_0`...), `u32` 0, `u32` 1, a `u32`
  count and as many names of materials (`mtl1`..., one per material ID in use); a name is a `u32` length and its bytes.
  The channel names run from 0 to the highest in use, also where no voxel has the channel (0 in `proxy_cut.vrmesh`).
  Channel 12: `u32` vertices, faces, vertices and faces of the preview, voxels (the preview's too), objects; then per
  object `u32` 0, its name, `u32` vertices, faces, 0, faces of the preview (0 in a single file), its first voxel
  and the one after its last.
- **No unit is stored.** A length is taken in the unit of the scene that reads it: a box of 10 inches is a box of 10 cm
  in a scene in centimeters (*probe*).
- A `.vrmesh` is untrusted input: size x count and the packed length are the file's own numbers. The offsets, the
  counts against what is left of the file, the unpacked size and the indices of 1, 5 and 2000 + k all need a check, the
  numbers of tables, voxels and channels a limit, and several records may name one voxel.

What MaxDrop reads of it (`maxdrop/reader/vrmesh.py`): the geometry voxels of one frame, their channels 0, 1, 6, 1000 +
k and 2000 + k (k below 990); not the normals (4, 5: the smoothing groups carry the shading), the velocity (7) and
channels 3, 8 and 12. The preview is read only for a proxy past the scene's budget, or for every one with the option
*Proxies: Preview Meshes* ([above](#proxies)), instead of the geometry and under the same limits and checks: channels 0
and 1 and the material IDs of 6, so its triangles are flat,
all their edges visible, without mapping channels. The end of the file ends the voxel tables as a `u32` 0 does. Another
version than 0x1000
is refused, and so is a file that starts as neither layout does ("not a .vrmesh file of a layout MaxDrop reads"), or
one past 65,536 frames, 65,536 voxels in a frame, 256 channels in a voxel, 131,072 in a frame, 2^26 vertices or
2^27 face corners in the frame, the last two also counted over its mapping channels together. A caller's lower limit
holds for the vertices and for the face corners, and three times over for the map vertices and the map corners of all
channels together. All of that, each offset and each count is checked on the heads, before a channel is unpacked; a
declared size over 1,032 times the packed one (more than deflate can give) is refused too, and unpacking stops one byte
past the declared size. Two records that name one voxel, or voxels that overlap, are refused. A sum that does not hold
is a line in the report, the mesh is read.

### The older .vrmesh layout

A file that starts with `vray` instead of `vrmesh` and a NUL. V-Ray 5.2 reads it like the newer one, MaxDrop too,
with the same limits and checks. Four bytes are a weak sign (a text can start with them): the offset behind them has to
lie in the file, or the file is refused, in a scene and in a scene pack. `proxy_layouts` shows a
VRayProxy of one, `proxy_old.vrmesh`. That file is derived: `tools/fixtures/old_vrmesh.py` rewrites `proxies.vrmesh`, for
nothing here writes the layout as downloaded files have it. V-Ray's own mesh of it (`FixtureLayoutOld` in
`proxy_layouts.mesh.jsonl`) equals the one of `proxies.vrmesh` (`FixtureProxy` in `proxies.mesh.jsonl`): 8 vertices, 12
faces, 0 differences.

| | Version `0x1000` | The older layout |
|---|---|---|
| Head | `vrmesh` and a NUL, `u32` version, `u64` offset of the voxel tables: 19 bytes | `vray`, `u64` offset of the voxel table: 12 bytes, no version |
| First voxel | at 19 | at 12 |
| Voxel table | one per frame, then a `u32` 0 | one, which ends the file: no `u32` 0 after it |
| Channel flags | the low bits, `0x10` where compressed, `0x400` | the low bits alone |
| Channel data | mostly zlib streams | as it is |
| Preview voxel | channels 0, 1, 6, 8, 12 | channels 0 and 1 |

Records, channel heads, the order of a voxel's parts, the sums, the meaning of the channels and the order in which
3ds Max joins the voxels are those of [The .vrmesh file](#the-vrmesh-file).

Seen only in files not committed (maxdrop-0nh.3): 153 local files of 27 scenes, every byte of each in its place in this
layout, all of this one variant.

- One table, one preview voxel at its end, 1 to 154 geometry voxels (one in 53 files; 2,122 in all), which follow each
  other from byte 12 to the table without a gap.
- A geometry voxel has the channels 0, 1, 6, 3, its mapping channels in pairs, 4, 5, in this order. Mapping channel 1 in
  2,119 of them, 0 in 332, 2 to 5 in 2 to 23 of them, none in 3. No velocity (7), no names (8, 12).
- V-Ray 5.2's whole mesh of each file, in an empty scene, against the decode: 153 files, 25,562,778 vertices, 26,318,107
  faces, 92,372,064 map corners, 0 differences (vertices, faces, smoothing groups, visible edges, material IDs, map
  corners). In three files map coordinates are not a number, in V-Ray's mesh too (1,721,104 corners); of these files its
  mesh has one map vertex more than the file, and a 0 where one of them has -0 (24 corners).
- The visible edges' word of channel 6 has bits above 4 in 81 files (16 in 10 of them, 64 in 69, 4096 in 6). V-Ray's
  visible edges are bits 1, 2 and 4 alone.
- Three of the 18,016 sums do not hold, one each in three files; V-Ray shows the files all the same.
- The bounding box in the preview's record is that of the geometry voxels in 18 files, in the other 135 one of another
  place, often of another size too. A geometry voxel's is exactly that of its vertices.

V-Ray 5.2 also reads a `vray` file with what the newer layout has: compressed channels, the flag `0x400`, the five
channels of its preview, a `u32` 0 after the last table or none, two tables for two frames (scratch files made from the
fixtures: *probe*). A reader needs no more than the other head: flags and tables say the rest, the end of the file ends
the tables like a 0. MaxDrop reads all of these (tests/unit/test_vrmesh.py writes such files).

What writes it: nothing in V-Ray 5.2 starts such a file. `vrayMeshExport` has no argument for it (it takes an unknown
one without a word), `ply2vrmesh` no option. `ply2vrmesh -append` onto a file that starts with `vray` keeps that head,
but adds compressed channels, the flag `0x400`, a `u32` 0 at the end and its own command line (all *probe*).

### The .cgeo file

Version 8, as Corona 12 writes it from 3ds Max. Little-endian. Every byte of `corona_proxy.cgeo` (1,336) has its place
in this layout (maxdrop-r9a.5), and so has every byte of the probe exports.

| Part | Type | Meaning |
|---|---|---|
| lead | 1 byte, `u32` | `C`, the length of the text head |
| text head | text | lines that end in LF, below |
| flag | `u32` | 0; 1 in an export of a mesh that moves, but not in one of a mesh that stays still for two frames (*probe*) |
| offsets | tag `a1ccd0fa`, `u64` each, tag `23ac80e5` | per snapshot, the offset in the file of its first block |
| snapshot | tag `00efcda3`, blocks, tag `11bad3fe` | one after the other, to the end of the file |

A tag is written here as its four bytes stand in the file. A block is a tag, a `u64` packed length and a zlib stream:

| Block | Unpacked |
|---|---|
| `b5a8892f` | bounding box: 6 `f32`, minimum and maximum |
| `a81ef735` | the mesh, below |
| `ebeb8713` | the points of the viewport display: a `u64` count, then 16 bytes each, 3 `f32` and a `u32` 0. The block is not there when the export was told to make no points (*probe*) |

The mesh:

| Part | Type | Meaning |
|---|---|---|
| lead | `u8` | 1: a whole mesh |
| counts | 5 `u32` | vertices, normals, mapping channels, faces, hair |
| vertices | 3 `f32` each, tag `cc42c342` | in the source object's own space: its pivot offset, position, turn and scale are not in the file (*probe*) |
| normals | 3 `f32` each, tag `b0060bb0` | not one per vertex: 18 for the fixture's 8. Two corners at a vertex can have equal normals under two indices (vertex 3, on faces of the smoothing-group values 0 and 1): compare the values, not the indices |
| mapping channels | per channel a `u32` count and 3 `f32` each; one tag `ca04acca` after the last | from channel 0 (vertex color) on; a channel the mesh does not have has a count of 0 |
| faces | below, tag `66e56f5d` | |

A face is 3 `u32` vertices, 3 `u32` normals, 3 `u32` for each channel whose count is not 0, a `u16` material ID and a
`u8` of visible edges (bits 1, 2, 4 for its edges 1 to 3). The indices are from 0, and the material ID is one less than
3ds Max's.

The text head is an empty line, three lines that name the format, then `Key: value` lines: `Version`, `Date created`,
the numbers of faces, vertices, mapping channels (the empty ones too), normals and hair, the size of the bounding box
in the file's units and in millimeters, `Original material name` and `Original object name`, `Animation snapshot count`,
the time per snapshot, the start time, `Scale` and `Compressed: True`. The line `This file contains an animated Mesh
object.` is in a static file too.

- The date is the line `Date created: YYYY-MM-DD hh:mm:ss`. `tools/fixtures/blank_cgeo.py` turns it into
  `Date created: 0000-00-00 00:00:00`, at the same length, for the offsets are absolute. Corona loads the blanked file:
  the meshes of the six nodes, read again from the committed scene, are those of the sidecar, taken before the blanking.
- `tests/fixtures/corona_proxy.mesh.jsonl` holds the source mesh and 3ds Max's mesh of each proxy. The decoded file
  equals the source in vertices, faces, material IDs, hidden edges, channels 1 and 3 and the normal of every corner, and
  each proxy in all of these but the normals, in the same order of vertices and faces: 8 vertices, 12 faces.
- **The file has normals and no smoothing groups.** A normal the source set by hand (Edit Normals) is in the file
  (*probe*). 3ds Max's own mesh of the proxy has neither, and `duplicateToMesh` gives normals 3ds Max calculates again
  from the corners that share one: the one set by hand is lost (*probe*).
- **Units.** `Scale` is how many of the file's units make a millimeter: 0.1 for a file in centimeters, 0.04 where a unit
  was 2.5 cm (*probe*). It is this line Corona reads: with another number in it the mesh has another size (*probe*).
  forceFileUnits of 0 to 6 takes the file's numbers as inches, feet, miles, millimeters, centimeters, meters or
  kilometers in place of `Scale`; -1, as created, uses `Scale`, and so do -2, 7 and 8 (*probe*). Either way the result
  is converted to the system unit of the scene, its scale included (*probe*: a unit of 2.5 cm). The fixture's
  file, 24 x 30 x 50 centimeters, in its scene in millimeters:

  | forceFileUnits | Node | Size |
  |---|---|---|
  | -1 | FixtureGeoProxy | 240 x 300 x 500 |
  | 0 (inches) | FixtureGeoInches | 609.6 x 762 x 1270 |
  | 3 (millimeters) | FixtureGeoMillimeters | 24 x 30 x 50 |

  1, 2, 4, 5 and 6 were measured in scratch scenes (*probe*).
- An export of several frames has a snapshot per frame. The second of a box that stays still has a mesh of another form
  (*probe*): `u8` 0, neither the five counts nor a channel's, no faces, only the vertices, normals and mapping
  vertices in the numbers of the first, a tag after each of the three and every value 0. They look like differences; to
  which snapshot is not shown. The snapshots of a box that grows are whole meshes. The first is a whole mesh in every
  export seen.
- A `.cgeo` is untrusted input:
  - The head: its length needs a check against the size of the file; of the keys a reader takes (`Version`,
    `Animation snapshot count`, `Scale`) a second line has to be refused, for the names of the material and the object
    stand among them as the scene has them. The encoding of the names is not shown: read the head as bytes.
  - The snapshots: their count is only in the text. It needs a limit, the offsets have to fit into the file with the tag
    `23ac80e5` after them, and several offsets may name one block. A reader of the first needs only that one.
  - A block: its packed length against what is left of the file, its unpacked size against a limit.
  - The mesh: the five counts give the least size it can have (a face is 27 bytes, a channel at least 4), to be checked
    before anything is allocated by them. The number of channels needs a limit of its own: millions of empty ones
    pack into some 10 kB. Each channel's count stands before its data and is checked against what is left, the faces
    (12 bytes more per channel in use) then have to end exactly at the last tag.
  - The values: every index against its count; every `f32` may be NaN or infinite; `Scale` has to be above 0 and the
    scaled coordinates finite, for 1 / `Scale` can overflow.
  - A first snapshot with the lead 0, or one with hair, is not decoded.

What MaxDrop reads of it (`maxdrop/reader/cgeo.py`): of the head `Version`, `Animation snapshot count` and `Scale`, each
of which has to stand there once; the mesh block of one snapshot, whole, with its normals. The bounding box is skipped;
the points, hair and blocks with another tag are skipped with a line in the report. Another version than 8 is refused,
and so is a file past 65,536 bytes of head, 65,536 snapshots, 256 blocks in the snapshot, 256 mapping channels, 2^26
vertices, as many normals or 2^27 face corners, the first and the last also counted over its mapping channels together,
the normals with the map vertices. A caller's lower limit holds for the vertices, the normals and the face corners, and
three times over for the map vertices of all channels and the normals together, and for the map corners. The offsets of
all snapshots and the lengths of the blocks of the one read are checked before anything is unpacked, the five counts
before an array is, a channel's count before the channel; counts that need over 1,032 times the packed bytes (more than
deflate can give) are refused. Unpacking stops one byte past what the counts allow; behind a mesh with hair up to 2^28
bytes are unpacked and dropped.

## Displacement

Two modifiers and a slot in most materials (the table below is not all of them). `proxies` shows the modifiers'
parameters (`FixtureDispVRay`, `FixtureDispCorona`); `displacement_vray` and `displacement_vray_dense` (one dense
plane, in a file of its own for its size) show V-Ray's modifier with a map in its cases and the material slots, with
the image `fixture_heights.png` beside them, and `<name>.params.jsonl` lists each modifier's parameters as 3ds Max
gives them (the oracle holds none). MaxDrop evaluates the stack above both as if they were not there, as 3ds Max does
(the `.eval.jsonl` of `displacement_vray` and `displacement_corona`: a TurboSmooth and an FFD above one get the mesh
without the displacement), and builds a Displace from each or says why not (`maxdrop/convert/displace.py`). What type
and mapSource do is measured below (maxdrop-r9a.7, maxdrop-r9a.9). `displacement_corona` and
`displacement_corona_dense` show Corona's modifier in its cases and the slots of CoronaPhysicalMtl, CoronaLegacyMtl and
Physical Material with Corona 12 current, the same image and the same sidecars.

| Class | Parameters |
|---|---|
| VRayDisplacementMod `(0x765F3FE6, 0x15716C20)` | 0 amount, 2 texmap, 5 shift, 7 texmapChannel, 8 / 9 water level (on, value), 11 type (0 2D, 1 3D, 2 subdivision), 13 useObjectMtl, 17 keepContinuity, 20 edgeLength, 23 relativeToBBox, 25 vectorDisplacement, 27 / 28 texmap_min / texmap_max |
| CoronaDisplacementMod `(0xAB654816, 0x55168506)` | 100 texmap, 101 / 102 water level (on, value), 103 levelMin, 104 levelMax, 105 mapSource (1 the modifier's map, 0 the material's), 106 overrideSize, 107 sizeType (0 the screen size, 1 the world size), 108 screenSize, 109 worldSize |

VRayDisplacementMod's other parameters, by the names 3ds Max gives (`displacement_vray.params.jsonl`; their effect was not
measured): 1 resolution, 3 precision, 4 tightBounds, 6 useAverage, 10 filterMap, 12 maxSubdivs, 14 acceleration, 15
cacheSize, 16 precalcLevel, 18 edgeThresh, 19 minSubdivs, 21 tightBounds3d, 22 viewDependent, 24 filterBlur, 26
splitMethod, 29 smoothUVsAtBorders, 30 smoothUVs, 31 staticGeometry, 32 catmullClark, 33 cacheNormals, 35
preserveGeometryBorders, 36 write_vrmesh (a file name).

Both have superclass `0x810` and their ParamBlock2 (block 0) at reference 0. Corona's map is held by the block
(`displacement_corona`: 16 modifiers with a map). V-Ray's
is held by the modifier at reference 1, as its `0x0013` table says (`displacement_vray`: 24 modifiers with a map);
`owner_slots.py` has the slot too, for a file without `0x0013`.

V-Ray 5.2's renderer keeps its displacement settings in two of its blocks. The names are its MAXScript properties, the
values those of a new scene; the nine fixtures saved with V-Ray current hold the same, and their oracles list them
(maxdrop-r9a.3). Each property was changed by script and the parameter that followed it noted.

| Block | Parameter | Name | As created |
|---|---|---|---|
| 14 (reference 16) | 153 | options_displacement: the global switch (Global switches, *Displacement*) | on |
| 16 (reference 18) | 192 | displacement_overrideMax: *Override Max's settings* | on |
| | 193 | displacement_edgeLength | 4.0 |
| | 194 | displacement_viewDependent | on |
| | 195 | displacement_maxSubdivs | 256 |
| | 196 | displacement_tightBounds | on |
| | 233 | displacement_amount | 1.0 |
| | 234 | displacement_relative: *Relative to bbox* | on |
| | 399 | displacement_stdMode | on |

### Displacement, measured

Side views of a self-lit box under an orthographic camera, rendered in V-Ray 5.2 and Corona 12, 0.25 mm per pixel; the
values are good to about 0.03 mm. d is the move along the normal in scene units, m the map's value.

- **VRayDisplacementMod**: d = amount x clamp(m, texmap_min, texmap_max) + shift; the 2D type (0) uses m as it is, without
  the range (maxdrop-r9a.7, below). The node's scale does not change it.
  With relativeToBBox, amount and shift are both multiplied by the diagonal of the object's scaled bounding box / 10.
  With a water level, the surface is cut away where d is lower than it.
- A VRayDisplacementMod without a map turns the material's own slot off. With useObjectMtl it takes the material's
  map and multiplier, and its own amount. *Off in renders* does not stop it in V-Ray; switched off, it stops.
- **A material's slot in V-Ray**: d = the renderer's displacement amount (block 16, parameter 233; 1.0 as created) x
  the slot's multiplier x clamp(m, 0, 1), relative to the bounding box as above while parameter 234 is on (as created).
  Measured on VRayMtl, VRayLightMtl, Physical and Standard, with *Override Max's settings* on; off, the result is
  another one, not decoded.
- **CoronaDisplacementMod**: d = levelMin + (levelMax - levelMin) x m. m is not clamped (2.0 between 2 and 8 gave 14).
  A CoronaColor of exactly black as the map moves nothing, not even by levelMin (maxdrop-r9a.9, below).
  A uniform node scale does not change it, an uneven one does (below). The water level is a value of the map, not a
  length: grey 0.5 stays at 0.49 and is cut away at 0.51.
- With mapSource 0 it takes the material's map with its own levels; with 1 and no map it turns the material's
  slot off. *Off in renders* stops it, and the material's slot counts again.
- **A material's slot in Corona** (CoronaPhysicalMtl, CoronaLegacyMtl): the same rule with the material's own two
  levels. For 3ds Max's Physical Material in Corona, an amount of 1 is one unit.

`displacement_vray` and `displacement_vray_dense`, measured in V-Ray 5.2 (maxdrop-r9a.7): each node alone from straight
above, an orthographic camera and a VRayZDepth element, a height per pixel at the middle of each grey band, as the
difference to the same view with nothing displaced. `tools/fixtures/displacement_heights.ms` writes
`<name>.heights.jsonl`: per node `bands` (five moves, dark to light, in scene units), `move` (one value for the whole
top) or `not_measured` with the reason (FixtureDVWater, FixtureDVVector, FixtureDVChecker, and the tops subdivision or
a TurboSmooth rounds: FixtureDVType2, FixtureDVRelTurbo, FixtureDVTurbo); two runs give the same bytes. The control (a white
map at amount 5) moves 5; a side view, 1600 pixels wide, agreed within 0.03 on nine nodes where a band is not hidden
behind another. Rows marked *session* were changed in the session, the fixture does not hold them.

| Case | Moves at grey 0, 64, 128, 192, 255 | Rule |
|---|---|---|
| amount 4, 3D (Type1), and subdivision on the dense plane (Plane) | 0, 0.191, 0.878, 2.143, 4 | amount x m, m the **decoded** value, (byte / 255) ^ 2.2 with the gamma on 2.2 |
| shift 1.5 (Shift, Type0Shift) | 1.5, 1.691, 2.378, 3.643, 5.5 | + shift |
| range 0.25 to 0.75, 3D (Range) | 1, 1, 1, 2.143, 3 | m clamped to the range, not mapped onto it |
| amount 4, 2D (Type0) | 0, 0.191, 0.878, 2.143, 4 | **follows the rule**, but without the clamp |
| range 0.25 to 0.75, 2D (Type0Range) | 0, 0.191, 0.878, 2.143, 4 | the 2D type ignores the range |
| 2D, texmapChannel 2, the Bitmap on channel 1, tiled 2 x 2 (Type0Channel) | the bands along Y, twice | the modifier's channel, not the map's; the map's own tiling |
| relativeToBBox, amount 2, boxes of 10 and 20 (Rel10, Rel20, SharedA, SharedB) | 3.464 and 6.928 at 255 | amount x m x diagonal / 10; one modifier on two nodes: each by its own box |
| the same, turned 30 degrees; the node scaled by 2 (RelTurned, RelScaled) | 3.464; 6.928 | the object's own box, not the world's; scaled |
| the same, an FFD above that raises the top by 3 (*session*) | 0, 0.184, 0.843, 2.058, 3.842 | the box after the whole stack (diagonal 19.21) |
| below an FFD whose top points are raised by 3 (FFD) | as Type1, from the raised top | the mesh the whole stack gives is displaced |
| useObjectMtl, amount 4, the material's slot at 50 (ObjectMtl) | 0, 0.096, 0.439, 1.071, 2 | amount x multiplier / 100 x m; slot at 100: 4, slot off: 0 (*session*) |
| no map over a displacing material (NoMap); switched off (Off) | 0 | the material's slot is silent; nothing |
| off in renders (OffRender) | as Type1 | V-Ray does not look at it |
| node scaled 1, 1.5, 2 (Uneven) | as Type1 | the node's scale does not count, in the world |
| amount 0, shift 2 (Zero) | 2 | |
| slot at 50, boxes of 10 and 20; instances at scales 1 and 2 (MtlShared, MtlInst) | 0.866 and 1.732 at 255 | multiplier / 100 x m x diagonal / 10, the scaled box of each node |
| slot at 50, node scaled 1, 1.5, 2 (MtlUneven) | 0, 0.064, 0.296, 0.721, 1.346 | the same with the box 10 x 15 x 20 |
| slot at 50, a plane of 40 x 40 (MtlPlane) | 0, 0.135, 0.621, 1.515, 2.828 | the same |
| slot at 100, a VRayColor of 0.5 (MtlConst) | 0.866 everywhere | a constant map moves the whole top; the color is not decoded |
| slot at 50, switched off (MtlOff) | 0 | nothing |
| Standard, Physical, VRayLightMtl at half; a sub-material at 50 (MtlStandard, MtlPhysical, MtlLight, MtlMulti) | as MtlSharedA | the same; a Multi/Sub-Object's sub-material by the whole object's box |

Subdivision rounds a box of 12 faces, displaced or not, as a TurboSmooth does: no five heights there, but the middle of
the top moves as the rule says (Type2 0.878, Turbo 0.877, RelTurbo 0.76). `displacement_vray.eval.jsonl` holds the
meshes 3ds Max evaluates for the three nodes with a modifier above the displacement: nothing in them is displaced.

More on the cases, all *session*:

- texmapChannel 2 changes nothing for the 3D type: there the map's own channel counts. relativeToBBox works for the 2D
  type (6.928 on the box of 10 at amount 4). A white map at twice its color moves 5 at amount 5 with texmap_max 1 and
  10 with texmap_max 3 in 3D, and 10 with either in 2D.
- useObjectMtl with the 2D type: 0.06, 0.419, 0.391, 0.212, 0.103, not decoded.
- Without keepContinuity a box whose sides have a corner per side comes apart: each side moves along its own normal. With
  it the corners stay together and move along the averaged normal: the white map at amount 5 raises the box of 12
  faces by 2.887 (5 / the square root of 3). The 2D type ignores it.
- The global switch off stops both the modifiers and the slots. *Override Max's settings*, 233 and 234 change no
  modifier with a map of its own. For the slots 233 at 2.0 doubles the move; 234 off gives 233 x multiplier / 100 x m in
  scene units (0.5 at 255 for a slot at 50).
- *Override Max's settings* off, the slots: not decoded. 233 and 234 do nothing then. On the box of 10 a constant m x
  multiplier / 100 of 0.125, 0.25, 0.5, 1 and 2 moved the top by about 0.35, 0.71, 1.47, 3.21 and 8.1, not the same
  across it; with the Bitmap at 50 every band moved by about 0.71, and by twice that on the box of 20.
- A CoronaDisplacementMod (a white map, levels 0 to 5) moves nothing under V-Ray and leaves the material's slot as it
  is.

`displacement_corona` and `displacement_corona_dense`, measured in Corona 12 (maxdrop-r9a.9) by the same script and in the
same form, with a CGeometry_ZDepth element. Its control render, in every session: a white diffuse plane under a white
background and a CoronaLightMtl of 1 read 1.0; then the control node, a white map at 0 to 5, moved 4.999. The
values are good to 0.003. Two runs give the same bytes. Not measured as five heights: FixtureDCWater, FixtureDCMtlWater,
FixtureDCChecker. m is the decoded value again, (byte / 255) ^ 2.2.

| Case | Moves at grey 0, 64, 128, 192, 255 | Rule |
|---|---|---|
| its own map, levels -1 to 3: a Bitmap, a CoronaBitmap, the dense plane, one modifier on boxes of 10 and 20 (Bitmap, CrnBitmap, Plane, SharedA, SharedB) | -1, -0.809, -0.122, 1.141, 2.999 | levelMin + (levelMax - levelMin) x m, in scene units, whatever the object's size |
| a world size of 0.5, a screen size of 4 (World, Screen) | the same | the size only says how finely the mesh is cut; too coarse (a world size of 5, *session*) it misses parts of the image |
| below a TurboSmooth, below an FFD that raises the top by 3 (Turbo, FFD) | the same, from the top as they leave it | the mesh the whole stack gives is displaced |
| mapSource 0, levels -1 to 3, over a material at -0.5 to 2 (ObjectMtl) | the same | the material's map with the modifier's levels |
| mapSource 0 over a material without a map (ObjectMtlNone); no map over a displacing material (NoMap) | 0 | nothing; the material's slot is silent |
| off in renders (OffRender) | 0 | nothing; over a displacing material its slot, as with the modifier off (*session*) |
| both levels 2 (Equal) | 2.001 | the map does not matter |
| a CoronaColor of 0.5, levels 1 to 4, in the modifier and in a slot (ConstGrey, MtlConst) | 2.499 | the color is not decoded |
| a CoronaColor of 0, levels 1 to 4, in the modifier and in a slot (ConstBlack, MtlBlack) | 0 | **not** levelMin: as if nothing were displaced |
| the node scaled 1, 1.5, 2 (Uneven) | -1.334, -1.079, -0.162, 1.522, 3.998 | d x the scale along the move / the mean of the three scales: 2 / 1.5 |
| a white map, levels 0 to 5, a box whose top shares its corners with the sides (Welded) | 2.887 | 5 / the square root of 3, see below |
| slot at -0.5 to 2: CoronaPhysicalMtl, CoronaLegacyMtl, a sub-material, one material on boxes of 10 and 20, a plane (MtlPhysical, MtlLegacy, MtlMulti, MtlSharedA, MtlSharedB, MtlPlane) | -0.5, -0.381, 0.049, 0.839, 2.001 | the same rule with the material's levels; the size does not count |
| the same slot, the node scaled 1, 1.5, 2 (MtlUneven) | -0.667, -0.508, 0.065, 1.119, 2.667 | as the modifier: x 2 / 1.5 |
| slot switched off (MtlOff) | 0 | nothing |
| Physical Material at 2 (MtlStdPhysical) | 0, 0.095, 0.438, 1.071, 2.001 | amount x m, in scene units |

More on the cases, all *session* but the welded box:

- Corona moves a vertex along a mean of the normals of the sides that share it, smoothing groups or not. At a box's
  corner the three sides count alike, however they are cut into triangles (a mean over the triangles would not give one
  height), and the whole top rises by 2.887, its middle too: the corners' moves are interpolated and not brought back to
  length d. A box with a group per side and one with none move alike; a side view gives the same 2.887. How sides of
  unequal corners are weighted is open: the top of an equilateral prism (side 10, height 10 and 4, a white map at 5)
  read 2.88 to 2.94 at five points, where each side once gives 3.54 and by the corner's angle 2.77. A box whose top is
  an element of its own, as the fixture's other boxes, comes apart, and its top moves by the whole d. V-Ray does the
  first only with keepContinuity.
- The scale, read along Z only: d x the Z scale / the arithmetic mean of the three. At 1, 1, 2 the move is x 1.5; at 2,
  1, 1 and at 1, 2, 1 x 0.75; at 0.5, 1, 1 x 1.2; at 1, 1, 4 x 2; at 2, 2, 2 x 1; the same for a slot (1, 1, 2 and 2, 2,
  2). A node mirrored in X by its matrix (a plane, a box, the box also at -1, 1.5, 2) moves as the one that is not.
  (MAXScript's `.scale = [-1,1,1]` negates all three axes, which turns the node over.) Derived, not measured: that is a
  move by d / the mean scale in object space, before the node's scale.
- Black: of the maps tried only a CoronaColor of exactly 0 that is the map itself moves nothing, at every pair of levels
  tried (1 to 4, -1 to 4, 2 to 2), also as the material's map with mapSource 0. At 0.0001 it moves by levelMin, as do a
  black VRayColor, Checker or Mix, an Output of a black CoronaColor and a CoronaMix of two. A CoronaColor of 1 at
  multiplier 2 gives 7 between 1 and 4 (no clamp), a pure red or blue one 2 (m is the mean of red, green and blue).
- mapSource 0 does not look at the slot's switch: with the slot off the modifier displaces by the material's map all the
  same. It works over CoronaPhysicalMtl, a Multi/Sub-Object material and a Physical Material too. The material's water
  level is not taken. A map of its own is ignored with mapSource 0; with mapSource 1 it counts and the material's slot
  is silent.
- A water level of 0.5, the modifier's or the slot's, leaves the bands of 192 and 255 where they are without it and cuts
  the three darker ones away.
- A VRayDisplacementMod (types 0, 1 and 2, its own map, amount 4, shift 1) moves nothing under Corona and leaves the
  material's slot as it is.
- A Standard material's slot at 50 moves by 0.499 at 255 under Corona: amount / 100 x m, in scene units. A VRayMtl's
  slot (50) moves nothing.

| Material | Displacement slot |
|---|---|
| VRayMtl | block 4: 106 map, 156 on, 206 multiplier (100 is full) |
| VRayLightMtl | block 0: 9 map, 11 on, 10 multiplier (1.0 is full) |
| Physical Material | 132 map, 182 on, 232 amount (1.0 is full) |
| CoronaPhysicalMtl | 325 map, 326 on, 321 / 322 minimum / maximum, 323 / 324 water level (on, value) |
| CoronaLegacyMtl | 154 map, 174 on, 207 / 208 minimum / maximum, 316 / 206 water level (on, value) |
| Standard | map channel 11 of the Phong, Blinn and Metal shaders ([Materials and maps](#materials-and-maps)) |

**The rule** (`maxdrop/convert/materials/displacement.py`, maxdrop-r9a.19; `tests/unit/test_material_displacement.py` holds
it to the measured heights within 0.05 mm on every `FixtureDVMtl*` and `FixtureDCMtl*` that has some):

- Two heights, at the map's value 0 and 1: V-Ray 0 and 233 x the multiplier, the map clamped to 0 to 1; Corona the two
  levels, or 0 and the amount of a Physical Material, not clamped. In meters; while 234 is on per meter of the diagonal of
  the object's box / 10. The map is converted as a data input, without the slot's amount.
- `environment.displacing()` reads V-Ray's settings (153, 192, 233, 234); one that is not stored counts as created, a
  damaged one too, with a line.
- A VRayColor under V-Ray, a CoronaColor under Corona and equal levels are a uniform move; a black CoronaColor is none.
  Any other map that comes to one color was not measured: a line. Under Corona an
  unevenly scaled node moves by the scale along the move over the mean of the three times the heights (FixtureDCMtlUneven).
- Read are the pairings measured on a fixture: VRayMtl, VRayLightMtl, Physical Material and Standard (Blinn, channel 11)
  under V-Ray; CoronaPhysicalMtl, CoronaLegacyMtl and Physical Material under Corona. Any other is counted in the report. The
  displacement channels of Standard's other shaders are in [Materials and maps](#materials-and-maps); no fixture fills
  one.

**One material on several objects** (`join()` in the same module, maxdrop-r9a.26;
`tests/unit/test_material_displacement_join.py`, against the same heights):

- V-Ray's relative move of an object is the slot's height x the diagonal of its box / 10 (own axes, under the node's
  scale). A Blender material has one output, so the first that fits: in object space with move / scale, when every object
  is scaled evenly and those agree within 1 % (instances at any scale are exact); in world space, when the moves agree
  within 1 %; else in world space with the median, and a line with the count and the range. Absolute heights and
  Corona's levels: world space.
- The box is that of the described mesh, which lies below the modifiers kept as Blender modifiers; the measured one is of
  the whole stack.
- A VRayPlane counts as no object (maxdrop-0nh.39): the size of its square is MaxDrop's own, and it has no UVs.
- With the heights go the number of objects, the longest move of any, the mean edge of the coarsest mesh (halved by each
  viewport level of a smoother kept as a modifier) and the smallest and largest scale of any axis, for the choice of the
  method.
- An object with a displacement modifier whose material displaces too gets a line: a modifier with a map of its own
  (built: both act; not built: the material's stays), one that takes the material's map with other heights, one without a
  map. V-Ray gives such a modifier the map times the slot's multiplier, Corona the map alone. V-Ray's was measured for
  the 3D type at a texmap range of 0 to 1; for the 2D type and another range the line says that it was not.

**Built** (`maxdrop/build/materials/displacement.py`, maxdrop-r9a.20): a Displacement node, Height the map's graph as a
float (the mean of its channels; V-Ray's clamped to 0 to 1), Scale the height at 1 minus the height at 0, Midlevel -(the
height at 0) / Scale; a uniform move a constant Height at Midlevel 0. The method follows the rule below ("For a rule").
Against the measured heights, in Cycles on Blender 5.2, the outline from the side, in mm at grey 0, 64, 128, 192 and 255:

| Object | Measured in V-Ray or Corona | Blender | Method as imported |
|---|---|---|---|
| FixtureDVMtlPlane | 0, 0.135, 0.621, 1.515, 2.828 | 0, 0.145, 0.611, 1.490, 2.829 | bump only: 2.828 is more than the edge, 0.625; set to BOTH by hand for the render |
| FixtureDCMtlPlane | -0.5, -0.381, 0.049, 0.839, 2.001 | -0.5, -0.372, 0.040, 0.818, 2.000 | the same |
| FixtureDVMtlConst | 0.866 | 0.866 | BOTH |
| FixtureDCMtlConst | 2.499 | 2.500 | BOTH |

The Blender values are off from the measured ones on the middle bands because Blender decodes the image by the sRGB
curve, the renderers by the gamma 2.2 (at most 0.9 % of the relief). A mesh without the UV map the height map reads
gets bump only: the map would be read at one point and move the whole surface.

### Blender's displacement, measured

What MaxDrop has to build the displacements above with (maxdrop-r9a.11; Blender 4.2.23, 4.5.16 and 5.2.0, headless,
factory startup, scratch scripts not committed). `maxdrop/build/displace.py` holds the helpers,
`tests/blender/checks_displace.py` checks them on the three versions. **For a rule** at the end sums it up.

**A Displace modifier's value**: a vertex moves along its normal by (value - Mid level) x Strength; the table is the
value, a flat image loaded from its file, in the image's color space sRGB / Non-Color / Linear Rec.709:

| Image | 4.2.23 | 4.5.16 | 5.2.0 |
|---|---|---|---|
| 8-bit grey 128 | 0.502 / 0.502 / 0.502 | the same | the same |
| 8-bit color 255, 64, 0 | 0.417 / 0.417 / 0.417 | the same | the same |
| 8-bit color 200, 100, 50, alpha 128 | 0.4575 / 0.4575 / 0.4575 | the same | the same |
| 16-bit grey 32896 | 0.2159 / 0.502 / 0.502 | the same | the same |
| 16-bit color 65535, 16448, 0 | 0.3504 / 0.417 / 0.417 | the same | the same |
| 16-bit color 51400, 25700, 12850, alpha 32896 | 0.2456 / 0.9115 / 0.4575 | the same | the same |
| float EXR 0.5 | 0.214 / 0.5 / 0.5 | the same | the same |
| float EXR 3, 2, 1 | 6.261 / 2 / 2 | the same | the same |
| float EXR -0.5 | -0.0387 / -0.5 / -0.5 | the same | the same |

- The value is the mean of red, green and blue. An 8-bit file gives its stored bytes whatever the color space; a 16-bit
  or float one is converted from its color space, and a 16-bit PNG loads as sRGB: Non-Color gives the stored value.
- Alpha: the color as stored with the texture's *Use Alpha* on, times the alpha with it off. A 16-bit Non-Color image is
  the other way round (0.9115 is 0.4575 / 0.502): the helper switches it off there. Where the alpha is 0 the value is 0.
  An EXR with alpha (0.4, 0.2, 0 at alpha 0.5, stored times its alpha): 0.4 with it on, the stored 0.2 with it off, in
  Non-Color and Linear Rec.709 alike, on the three versions; the helper gives the stored value for Non-Color.
- `ImageTexture.use_clamp` on cuts negative values, not those above 1. At the middle of a texel the value is the texel's
  own (within 1e-6), between two it is interpolated, but not over the image's border with the extension Extend.

**A color ramp on the texture**, the largest error over 0 to 1 (256 byte values and 4096 of 16 bits), stops at
(i / (n - 1)) ^ (2 / gamma):

| Curve | 4.2.23 | 4.5.16 | 5.2.0 |
|---|---|---|---|
| gamma 2.2, 8 stops | 0.58 % | 0.58 % | 0.58 % |
| gamma 2.2, 16 stops | 0.13 % | 0.13 % | 0.13 % |
| gamma 2.2, 32 stops (the most a ramp takes) | 0.029 % | 0.029 % | 0.029 % |
| gamma 2.2, then 0.25 to 0.75, 32 stops | 0.004 % | 0.004 % | 0.004 % |
| gamma 1.8, 32 stops | 0.023 % | 0.023 % | 0.023 % |
| 0.25 to 0.75 alone, 2 stops | 0.0001 % | 0.0001 % | 0.0001 % |

- The ramp reads the alpha, 1 on an opaque image; with *Calculate Alpha* on the largest of red, green and blue, times
  the alpha on an 8-bit image, cut to 0 to 1. Its output may be above 1, not below 0.
- So it **holds** for an opaque grey image, and does not for a color one: pure red reads 1, not 1/3. `is_grey` tells
  them apart by the pixels (0.4 s for 4096 x 4096, most of it the load).
- The sRGB curve and gamma 2.2 differ by at most 0.85 % of the range, at 0.75.

**The modifier**, the same on the three versions:

| Case | 4.2.23 | 4.5.16 | 5.2.0 |
|---|---|---|---|
| Strength -2 to 5000, Mid level -0.5 to 2 | (value - Mid level) x Strength | the same | the same |
| no texture | Strength x (1 - Mid level) | the same | the same |
| the object's scale 2; 1, 1.5, 2; 1, 1, -1; Space Local or Global | the move in the object's own units: the scale multiplies it, along the normal in object space | the same | the same |
| a box of 12 triangles, a uniform move of 1 | each corner by 1 along the mean normal: the top rises by 0.577 | the same | the same |
| the same box over a simple subdivision | the top's inside rises by 1, its edges by 0.707, its corners by 0.577 | the same | the same |
| a UV layer by name, not the active one | that layer | the same | the same |
| a UV layer the mesh lacks, or no name | the active layer; without any layer the object's coordinates | the same | the same |
| a vertex on a UV seam | the UV of one of its faces | the same | the same |
| `use_mirror_x` / `_y` with repeats | **ignored** | **ignored** | every second repeat mirrored |

- **Placement.** An axis is read at crop_min + u x (crop_max - crop_min), and those two may lie anywhere from -10 to
  10: with the extension Repeat they are a tiling of any size to about 19, negative too, with any offset; with Clip (0
  outside the image) both ends have to be within -10 to 10. `repeat_x` / `repeat_y` (whole, to 512, counted with Repeat
  only) go before the crop: a larger whole tiling, with an offset. Read within 0.004 texels of the place asked.
- **What a texture cannot express:** a rotation (only the two axes swapped), a mirror (4.2 and 4.5), one axis repeating
  and the other not, a crop of the image repeated once, a tiling above 19 that is not whole. With Clip and a ramp the
  outside is the ramp's first value, not 0.

**A simple Subdivision Surface**: seconds for the evaluated mesh and the growth of the process's peak memory, one
process per cell, 6 cores; the objects are grids of quads:

| Result, objects | 4.2.23 | 4.5.16 | 5.2.0 |
|---|---|---|---|
| 65,536 faces, 1 object | 0.02 s, 6 MB | 0.01 s, 6 MB | 0.01 s, 7 MB |
| 65,536 faces, 64 objects | 0.02 s, 11 MB | 0.03 s, 11 MB | 0.02 s, 12 MB |
| 262,144 faces, 1 object | 0.06 s, 25 MB | 0.05 s, 26 MB | 0.04 s, 26 MB |
| 262,144 faces, 64 objects | 0.06 s, 31 MB | 0.07 s, 31 MB | 0.06 s, 32 MB |
| 1,048,576 faces, 1 object | 0.25 s, 103 MB | 0.17 s, 104 MB | 0.17 s, 102 MB |
| 1,048,576 faces, 64 objects | 0.22 s, 109 MB | 0.24 s, 109 MB | 0.21 s, 107 MB |
| the same with a Displace, 1 object | 0.32 s, 160 MB | 0.28 s, 160 MB | 0.24 s, 158 MB |
| the same with a Displace, 64 objects | 0.30 s, 156 MB | 0.27 s, 157 MB | 0.23 s, 154 MB |
| 4,194,304 faces (1 << 24 corners) with a Displace, 64 objects | 1.15 s, 599 MB | 0.97 s, 600 MB | 0.85 s, 592 MB |
| 1,048,576 faces with a Displace, 1 object, a Cycles render of 64 x 64 at 1 sample | 1.10 s, 447 MB | 0.97 s, 448 MB | 0.85 s, 411 MB |
| 4,194,304 faces with a Displace, 64 objects, the same render | 3.15 s, 1733 MB | 2.73 s, 1720 MB | 2.41 s, 1661 MB |

- A level makes one quad per face corner: L levels give (face corners) x 4 ^ L corners, so 4 ^ L faces of a quad and 3
  x 4 ^ (L - 1) of a triangle. It moves no vertex and no UV, whatever `uv_smooth` and `use_limit_surface` say, and a
  flat face stays flat.
- The epic's bounds hold as they are, in face corners: 262,144 in the viewport and 4,194,304 at render for one object,
  4,000,000 and 1 << 24 for a scene.

**The Displacement node** in Cycles, a dense grid from above, Height 1, Midlevel 0, Scale 0.1:

| Case | 4.2.23 | 4.5.16 | 5.2.0 |
|---|---|---|---|
| nine settings, Height -1 to 3, Midlevel -1 to 2 | (Height - Midlevel) x Scale, nothing cut | the same | the same |
| Space Object, the object's scale 1; 2; 1, 1.5, 2 | 0.1; 0.2; 0.2 | the same | the same |
| Space World, the same three | 0.1; 0.1; 0.1 | the same | the same |
| a face at 45 degrees, scale 1, 1, 2, Object | the object's normal x 0.1, then scaled | the same | the same |
| the same, World | 0.1 along the world's normal | the same | the same |
| an 8-bit grey 128 image node, sRGB / Non-Color | 0.2159 / 0.502 | the same | the same |
| the node's own default Scale | 1.0 | 0.01 | 0.01 |

- Unlike a Displace modifier's texture, the Image Texture node decodes an 8-bit file by its color space.
- EEVEE moves the grid by the same amounts (0.0999 and 0.2000 read), in both spaces, whatever `max_vertex_displacement`
  says (0 and 0.5).

**The three methods on a coarse mesh**, in Cycles: a box of 2 m with 12 and with 300 triangles, each side with a UV
square of its own, and a sphere of 16 x 8, flat and smooth, the box with its edges marked sharp too; a constant and
images; moves of 0.1, 0.25, 0.5, 1 and 2 times the mean edge. BUMP moves nothing; DISPLACEMENT and BOTH give the same
shape:

| Mesh | 4.2.23 | 4.5.16 | 5.2.0 |
|---|---|---|---|
| the vertices of sides are shared, flat or smooth | closed at every move; an edge's vertices go along the mean normal (the 12-face box rises by 0.577 of the move) | the same | the same |
| the edges marked sharp | **open** at them by any move: each side along its own normal (12 faces: up by the whole move) | the same | closed; an edge's vertices go along **one** side's normal, not the same one on every box: one of 12 faces grows sideways and its top stays, another's top rises and its sides stay |
| boxes as MaxDrop builds them from `displacement_vray` and `displacement_corona` (sharp edges between the smoothing groups), a constant | open at the sharp edges, each side up by the whole move | the same | shared vertices: closed, the top up by the whole move, the sides not out; separate sides: open |
| a box with every edge sharp and one square a side (`primitives`, FixtureBoxDown) | closed, along the mean normal, as flat | the same | the same |
| the sides are elements of their own | open by any move | the same | the same |
| a UV seam between shared vertices | closed; the vertex takes the height of one side | the same | the same |
| an inner corner of three sides, faces of 0.4 m, a noise image | no face turned over up to 1.5 edges, some at 2 and 3 | the same | the same |
| an image of 2 x 2 waves on a side, against a box of 64 x 64 squares a side | off by 14 % of the move in the mean with 5 x 5 squares a side, 1.5 % with 16 x 16, at 0.1 to 2 edges alike | the same | the same |

- **A tear is as wide as the move**, small moves included, so no factor on the move removes it, and the wrong place of
  an edge on 5.2 is off by no more than the move. V-Ray does as 4.2 and 4.5: FixtureDVControl and FixtureDVMtlConst, 8
  shared corners and a smoothing group per side, rise by the whole move (5 and 0.866, above), the modifier without
  keepContinuity and the slot alike. Corona keeps such a box closed, along the mean normal: for it 4.x's gap and 5.2's
  one-sided edge are both errors.
- What gets worse with the move over the edge is a face turning over: none up to 1.5 mean edges here.
- **The shading**, a relief of 0.05 on a 2 m plane under a sun, its contrast against the same relief as real geometry:

| Method, mesh, the object's scale | 4.2.23 | 4.5.16 | 5.2.0 |
|---|---|---|---|
| Cycles BUMP, 4 x 4 or 128 x 128 squares, scale 0.5, 1 or 2 | 1.00 | 1.00 | 1.00 |
| Cycles DISPLACEMENT, 128 x 128, any of them | 1.00 | 1.00 | 1.00 |
| Cycles DISPLACEMENT, 4 x 4, any of them | 0.30 | 0.30 | 0.30 |
| Cycles BOTH, either mesh, scale 1 | 1.00 | 1.00 | 1.00 |
| Cycles BOTH, either mesh, scale 2 / 0.5, Space Object or World | **1.96 / 0.50** | **1.96 / 0.50** | **1.96 / 0.50** |
| Cycles BOTH, scale 1, 1.5, 2 / 2, 1.5, 1 (the plane faces Z) | 1.96 / 1.00 | 1.96 / 1.00 | 1.96 / 1.00 |
| EEVEE, all three methods, all of these | 1.01 | 1.01 to 1.02 | 1.01 to 1.02 |

- With BOTH, Cycles multiplies the relief's shading by the object's scale along the normal; the shape is right.
- **EEVEE** on the three versions: BUMP moves nothing, DISPLACEMENT and BOTH move the vertices alike and shade as BUMP.
  The mesh opens at every edge between flat faces of different directions and at every sharp edge, on 5.2 as well (a
  flat sphere comes apart into its faces); a smooth one stays closed.

**For a rule** (what maxdrop-r9a.17, maxdrop-r9a.18, maxdrop-r9a.20 and maxdrop-r9a.26 build on):

- **Decoding and a range through the ramp: holds** (0.03 % at 32 stops) for an opaque image whose three channels are
  alike; any other image keeps its stored values, with a line. A 16-bit or float file is loaded as Non-Color. A ramp
  cuts what it reads to 0 to 1: a float file's values beyond that are kept only without one (no gamma, no range).
- **A tiling a texture expresses:** repeating on both axes, any offset, a tiling from -19 to 19 or a whole one from 1
  to 512; not repeating on either axis (0 outside), with both ends of the read range within -10 to 10. No rotation, no
  mirror, no axis on its own.
- **Uneven node scale:** a Displace moves in object space, so the scale along the normal counts. Corona's own rule is d
  over the mean scale in object space (above), which a Strength of d / mean gives exactly; V-Ray's d is a world length,
  which no Strength gives on more than one direction.
- **Density:** 262,144 face corners in the viewport and 4,194,304 at render for one object, 4,000,000 and 1 << 24 for a
  scene: confirmed. Over a dense box a Displace raises a side's inside by the whole move and rounds the edges in.
- **The method:** "BOTH where the largest move is at most the mean edge of the coarsest user, or the map is a constant"
  is confirmed, factor 1, on the three versions. It is tightened by one condition, for a map that is not a constant:
  every user's scale in the world, its parents' included (a parent at 2: 1.96, an object at 0.5 below it: 1.00), is 1
  within 10 % (the shading is off by as much as the scale); else BUMP, which is right at any scale. A constant has no
  relief to shade. What counts is the scale along the normal; maxdrop-r9a.26 has to hand over the users' scales beside
  the largest move and the coarsest edge.
- **What BOTH costs at a sharp edge** is an accepted limit, not a reason for BUMP: in Cycles a gap on 4.2 and 4.5 and
  an edge that follows one side alone on 5.2, in EEVEE a gap on all three, between flat faces too. Each is at most as
  wide as the move, at any factor. V-Ray opens such an edge itself; Corona shows none of it. Only BUMP avoids it, and a
  constant map then does nothing. The rule needs no branch by version.

**The rule** (`maxdrop/convert/displace.py`, maxdrop-r9a.17; `tests/unit/test_displace_rules.py` holds it to the measured
heights within 0.05 mm on every node of the four fixtures that has some, but FixtureDVUneven, below):

- Strength is the amount (V-Ray) or levelMax - levelMin (Corona), Mid Level -shift / amount or -levelMin / Strength, in
  meters over the mean of the node's three world scales; with relativeToBBox times the diagonal / 10 of the box in the
  object's own axes, under the node's scale. Without an amount, or with equal levels, every point moves alike: no
  texture, Mid Level 0.
- The map must be one Bitmap, CoronaBitmap or VRayBitmap, read as it is, in a placement a texture expresses (above). It
  is decoded by a power of 2.2, or by the gamma its map says. V-Ray's range is clamped but for the 2D type, which reads
  the modifier's own channel.
- Not built, with a reason: vector displacement, the material's map, no map, a map that is not one image, another
  renderer's modifier, two modifiers that count on one object (not measured). Built with a note: a water level, an uneven
  scale in V-Ray (FixtureDVUneven, scaled 1, 1.5, 2: its top rises by 5.333 where V-Ray gives 4, 2 / 1.5 times it).
- Subdivision: the most levels within 262,144 face corners in the viewport and 4,194,304 at render, fewer once the mean
  edge is at most Corona's world size (overrideSize on, sizeType 1; V-Ray's edgeLength was not measured and counts for
  nothing); then the largest of a scene lowered until all are within 4,000,000 and 1 << 24.
- Built (maxdrop-r9a.18, `maxdrop/build/modifiers.py`): after the object's other modifiers the simple subdivision, then
  the Displace. A uniform move of V-Ray's gets the subdivision too (FixtureDVZero's top rises by 2 where the corners
  alone would raise it by 1.155), one of Corona's does not: Corona moves the corners as a Displace does (Welded).
  `tests/blender/checks_displaced.py`: every vertex of every node by the rule within 0.0005 of the Strength, every flat
  top by the measured heights within 0.05 mm on every band; FixtureDVUneven by 2 / 1.5 times them, the note it carries.

## System unit

`maxdrop/reader/units.py` reads it; `tests/unit/test_units.py` checks every fixture against the oracle's
`units.system_type`. Found with `tools/maxdiff.py` on units_mm, units_cm and units_in, which differ only in the
system unit: of the Scene stream, only one leaf holds the setting itself.

- The Scene stream has one object of class Scene `(0x2222, 0)`, superclass `0x100`. Its `0x8520` chunk is an
  `i32` unit type and an `f32` scale: units_mm `3`, units_cm `4`, units_in `0`, every other fixture `3`; the
  scale is `1.0` in all of them (the oracle's `system_scale`). 1 system unit = scale x the unit type.
- The unit types are those of the 3ds Max SDK: 0 inches, 1 feet, 2 miles, 3 millimeters, 4 centimeters,
  5 meters, 6 kilometers. Inches, millimeters and centimeters are what the fixtures show.
- What also changes with the unit, and is not the setting: grid and snap values in `Config`
  (`0x21A0/0x1A02/0x100E` entries), two `0x100E` parameter entries of another object of the Scene stream, and
  the viewports (`0x0015`): values measured in system units.
- Corpus scenes A and B (Max 2015 and 2020): `3`, scale `1.0` (millimeters).

## Scene gamma

`maxdrop/reader/gamma.py` reads it; `tests/unit/test_gamma.py` checks every fixture. Found with `tools/maxdiff.py`
on probe scenes saved by 3ds Max 2020 (a box; the same scene saved again; then one Gamma/LUT setting changed per
file: gamma off, display gamma 1.8 and 1.0, file input gamma 1.0, file output gamma 1.0, LUT mode, the color
picker and Material Editor switches off).

- The Scene stream has one object of class RenderEnvironment `(0xEE448B23, 0)`, superclass `0x1010`. Its `0x6010`
  chunk is a `u32` (1: gamma on, 0: off), then two `f32`: the file input gamma and the file output gamma. Every
  fixture: `0`, `2.2`, `2.2` (saved with the gamma off), but gamma_swatches, gradients_gamma,
  displacement_vray, displacement_vray_dense, displacement_corona and displacement_corona_dense: `1`, `2.2`, `2.2`.
  The probes: off `0`; input gamma 1.0 changes the first `f32`, output gamma 1.0 the second.
- The display gamma and the two switches are not in the file: those probes differ from the first save only in the
  thumbnail. LUT mode left the Scene chunk at `1` (`Config` `0x2160/0x0100`, which otherwise repeats the 12 bytes,
  said `0`); MaxDrop reads the Scene stream.
- What it means for a swatch, measured with V-Ray 5.2 renders of a VRayLightMtl plane (multiplier 1) beside a
  Bitmap of a 128 grey sRGB JPEG: gamma on, the 128 swatch renders byte 187 (0.502 linear) and the JPEG 128; gamma
  off, both 128. The rule is in `maxdrop/convert/colors.py`.
- Corpus scenes A (saved as 3ds Max 2012) and B: the same chunk and layout; A `0`, B `1`.
- Images, the input gamma and the temperature colors (maxdrop-em3.38), V-Ray 5.2 renders of VRayLightMtl planes
  with 128 grey 8-bit images, read as V-Ray's internal linear value (`getPixels ... linear:true`, the EXR):

  | Map | on, input 2.2 | on, input 1.0 | off (input 2.2 or 1.0) |
  |---|---|---|---|
  | Bitmap, automatic gamma | 0.219 | 0.502 | 0.502 |
  | Bitmap, override 2.2 / 1.0 | 0.219 / 0.502 | 0.219 / 0.502 | 0.502 / 0.502 |
  | VRayBitmap From 3ds Max / Auto, sRGB / None | 0.219 / 0.216 / 0.502 | 0.502 / 0.216 / 0.502 | 0.502 / 0.216 / 0.502 |
  | CoronaBitmap automatic / 2.2 / 1.0 | 0.219 / 0.219 / 0.502 | the same | the same |
  | Bitmap of a 0.5 EXR, automatic | 0.5 | 0.5 | 0.5 |
  | VRayColor / CoronaColor 3000 K | (1, 0.486, 0.151) / (1, 0.477, 0.154) | the same | the same |

  The 8-bit output gets the output gamma with the gamma on (swatch 128 -> byte 186) and the internal value as it is
  with it off (128): a gamma-off scene is display-referred, its internal value v is srgb_to_linear(v) in Blender.
  So with the gamma on an automatic Bitmap (and VRayBitmap From 3ds Max) takes the file input gamma; with it off a
  Bitmap is read as stored whatever its override, and a temperature color is decoded as a swatch is. CoronaBitmap
  and VRayBitmap Auto / sRGB apply their own curve in every case, so with the gamma off V-Ray shows them darker
  than an sRGB image (and an EXR shows its value as stored), and VRayBitmap None shows as stored: converted since
  maxdrop-em3.123, CoronaBitmap since maxdrop-em3.165 (below). Reopening the saved scenes from disk renders the same.
- LUT mode belongs to the session: a scene saved in it (Scene `1`, Config `0`) opens as `#gamma` from a `#none` or
  `#gamma` session and renders as gamma on (swatch 186, the PNG 128); a `#lut` session stays in LUT mode for a file
  whose chunk says `1` (and renders as gamma off there: 128, 128). MaxDrop reads the file's `1` as gamma on.
- Corona's own swatches: Corona 12 renders a 128 swatch 0.502 with the gamma on and off, as V-Ray (maxdrop-em3.165,
  below; Corona renders run here since 2026-11-23).
- Data inputs and masks (maxdrop-em3.122), V-Ray 5.2 renders of the same 128 grey PNG and of swatches: VRayMtl
  glossiness through the VRayMtlReflectGlossiness element, VRayMtl opacity as the render alpha, a Mix black -> white
  mask on a VRayLightMtl (its internal value, `getPixels ... linear:true`):

  | Map | on | off |
  |---|---|---|
  | glossiness or opacity: VRayColor grey 64 / red; Mix black -> white by VRayColor 64 | 0.251 / 0.333; 0.251 | the same |
  | glossiness, opacity or mask: Bitmap automatic / 2.2 / 1.0 | 0.2195 / 0.2195 / 0.502 | 0.502 / 0.502 / 0.502 |
  | glossiness or mask: CoronaBitmap automatic / 2.2 / 1.0 | 0.2195 / 0.2195 / 0.502 | the same |
  | glossiness or mask: VRayBitmap sRGB / From 3ds Max / None | 0.2159 / 0.2195 / 0.502 | 0.2159 / 0.502 / 0.502 |
  | opacity, emission: Mix grey 40 -> 220 by VRayColor 128 | 0.511 | 0.511 |
  | emission: Mix grey 40 -> 220 by the Bitmap automatic | 0.312 | 0.511 |

  A map's value does not depend on the slot it drives, and a data input uses it as it is: a swatch as stored in
  both modes, an image decoded by its gamma with the gamma on. In a color graph with the gamma off the result is
  display-referred (Blender needs `srgb_to_linear` of it): a mask between black and white is the decoded number,
  a mask between two colors mixes display values (target 0.225 linear for the 0.511 above, a decoded mask gives
  0.171). The rules are in `maxdrop/convert/texmaps/` (MASK, colorspace, `_swatch`).
- A Corona opacity color (maxdrop-6n0.6.35), Corona 12 renders of a self-illuminated white CoronaLegacyMtl and
  CoronaPhysicalMtl over black, 64 passes, gamma on and off alike: white 1.0, grey 64 0.251, red (255, 0, 0)
  1.0 / 0.0 / 0.0, (200, 100, 50) 0.784 / 0.392 / 0.196 (0.785 / 0.393 / 0.197 for the physical one), black 0:
  the swatch as stored, per channel, not its mean. A Blender alpha is one number: MaxDrop keeps the mean and names
  a colored opacity color in the report (`MaterialConverter.mono_swatch`; CoronaSkinMtl and CoronaHairMtl assumed
  alike).
- Maps with their own decode (maxdrop-em3.123), V-Ray 5.2 renders of VRayLightMtl planes, each rendered alone, its
  internal value (`getPixels ... linear:true` of an HDR bitmap); greys 64 / 128 / 192 as 8-bit PNGs, EXRs of 0.25 /
  0.5 / 2.0. Gamma on (input 2.2) and off give the same internal value for every row:

  | Map | internal value | shown with the gamma off (Blender linear) |
  |---|---|---|
  | VRayBitmap sRGB / Auto, 64 / 128 / 192 | 0.0513 / 0.2159 / 0.5271 | 0.0042 / 0.0383 / 0.2397 |
  | VRayBitmap None, 64 / 192 | 0.251 / 0.753 | 0.0513 / 0.527 |
  | VRayBitmap Inverse gamma 2.0 / 0.5, 128 | 0.7085 / 0.2520 | 0.4598 / 0.0516 |
  | Bitmap automatic, EXR 0.25 / 0.5 / 2.0 | 0.25 / 0.5 / 2.0 | 0.0509 / 0.214 / 4.954 |
  | VRayBitmap Auto / None / From 3ds Max, EXR 0.5; sRGB, EXR 0.5 | 0.5; 0.2140 | 0.214; 0.0376 |
  | CoronaBitmap automatic 64 / 192, 1.0 192, automatic EXR 0.5 | 0.0478 / 0.5356, 0.753, 0.5 | 0.0037 / 0.2483, 0.527, 0.214 (Corona 12 alike, below) |
  | CoronaColor HDR 0.25 / 0.5 / 2.0, 0.5 x multiplier 2 | 0.25 / 0.5 / 2.0, 1.0 | 0.0509 / 0.214 / 4.954, 1.0 (Corona 12 alike, below) |

  Inverse gamma g is pixel ^ (1 / g). With the gamma off a color input or mask gets the gamma the scene shows: 2.2 x
  the map's own (2.2: the sRGB color space, which Blender 4.2 to 5.2 applies to an EXR with the extended curve,
  2.0 -> 4.954), 5.0 for the sRGB curve (`SRGB_TWICE`: twice the curve is within 0.008 of x ^ 5 over 0..1); a
  Bitmap and From 3ds Max read any file as stored, sRGB. Data inputs keep the map's own curve. Blender 5.2 and 4.2
  renders of the probe scenes agree within 0.02 (2 % above 1). CoronaBitmap and CoronaColor HDR follow the same
  rule since Corona 12 renders them so (maxdrop-em3.165, below). A dome's texture
  gamma is drawn as a material's (a Gamma node in the World), but a float dome texture in a gamma-off scene keeps
  its own decode (a line in the report): measured as a light below (maxdrop-em3.166).
- Color mixes (maxdrop-em3.158), V-Ray 5.2 renders of VRayLightMtl planes, each plane's internal value; greys are
  swatches, Bm a 128 grey 8-bit PNG (automatic gamma). With the gamma on and off the internal value is the same (a
  Bm plane with the gamma on: the image decoded first):

  | Map | internal value | shown with the gamma off (Blender linear) |
  |---|---|---|
  | Mix grey 40 -> 220, amount 25 / 50 / 75 % | 0.333 / 0.510 / 0.686 | 0.091 / 0.223 / 0.429 |
  | the same by VRayColor 64 / 128 / 192, by Bm | 0.334 / 0.511 / 0.688, 0.511 | 0.091 / 0.225 / 0.432, 0.225 |
  | Mix (200, 40, 40) -> (40, 60, 220) by VRayColor 128 | (0.469, 0.196, 0.511) | (0.187, 0.032, 0.225) |
  | Mix Bm -> white at 50 %; black -> white by VRayColor 128 / by Bm | 0.751; 0.502 / 0.502 | 0.524; 0.216 / 0.216 |
  | RGB Multiply 128 x 128, Bm x 128, 64 x 200 | 0.252, 0.252, 0.197 | 0.052, 0.052, 0.032 |
  | Composite 40 under 220 at 50 % / by a VRayColor 128 mask | 0.510 / 0.511 | 0.223 / 0.225 |
  | Composite 64 + 64 in Addition at 100 / 50 %; Multiply 128 x 128; Screen 64 64 | 0.502 / 0.376; 0.252; 0.439 | 0.216 / 0.117; 0.052; 0.162 |

  So with the gamma off V-Ray computes a Mix or Composite on the stored values (the swatch as stored, an image by its
  own decode, the mask as stored) and the display shows the result decoded; decoded sides mixed in Blender were off
  by up to 0.27 (the colored pair), 16 of 24 planes by more than 0.02. A product commutes with a power law, so a
  decoded RGB Multiply is within 0.005. The rule is in `maxdrop/convert/texmaps/` (STORED, Decode); Blender 5.2
  renders of the probe scenes agree with V-Ray within 0.0085 on every plane. Falloff and the wrappers: below
  (maxdrop-6n0.6.18); CoronaMix in Corona 12: below (maxdrop-em3.165).
- Corona maps with the gamma off (maxdrop-em3.165), Corona 12 renders of CoronaLightMtl planes (color white,
  intensity 1, the map as texmap), tone mapping off, a pass and a time limit, an orthographic camera over a grid,
  each plane's internal value (`getPixels ... linear:true` of an HDR bitmap, a 9 x 9 pixel mean); the em3.123 greys
  and EXRs. Gamma on (input 2.2) and off give the same internal value for every row:

  | Map | internal value | shown with the gamma off (Blender linear) |
  |---|---|---|
  | swatch 128 (CoronaLightMtl color; CoronaColor color) | 0.502 | 0.216 |
  | CoronaBitmap automatic or 2.2, 64 / 128 / 192 | 0.0478 / 0.2195 / 0.5356 | 0.0037 / 0.0395 / 0.2483 |
  | CoronaBitmap 1.0, 64 / 128 / 192 | 0.251 / 0.502 / 0.753 | 0.0513 / 0.216 / 0.527 |
  | CoronaBitmap automatic, EXR 0.25 / 0.5 / 2.0; 2.2, EXR 0.5 | 0.25 / 0.5 / 2.0; 0.2177 | 0.0509 / 0.214 / 4.954; 0.0389 |
  | CoronaColor HDR 0.25 / 0.5 / 2.0; 0.5 x multiplier 2 | 0.25 / 0.5 / 2.0; 1.0 | 0.0509 / 0.214 / 4.954; 1.0 |
  | Mix and CoronaMix (mix) black -> white by a CoronaBitmap automatic 128 | 0.2195 | 0.0395 |
  | Mix 50 % of CoronaBitmaps automatic 64 and 192; CoronaMix mix 50 % of them | 0.2917; 0.2917 | 0.0692 |
  | CoronaMix of CoronaColor HDR (0.05, 0.4, 0.9) under (0.6, 0.2, 0.75): screen, overlay, hard light, exclusion, add, multiply | renderMap's values (em3.117) | them decoded |

  So Corona holds a CoronaBitmap's own decode, the HDR color (unclamped) and a swatch as V-Ray holds its maps, and
  computes a Mix and a CoronaMix on those values: with the gamma off a CoronaBitmap on a color input or a mask gets
  `_shown`, the HDR color is decoded with the extended curve (the mean on a mask), and a CoronaMix at a color root
  joins `DISPLAY_MIXES` (STORED under a Decode; a folded constant decoded exactly). A float CoronaBitmap dome texture
  keeps its own decode, as the other float dome textures do. Data, normal and bump inputs are unchanged. A value
  above 1 under a Decode that does not fold (a CoronaMix of an HDR color over a map) follows the Decode's power of
  2.2, not the extended curve (3.78: 18.6 against 22.2). Blender 5.2
  renders of the saved probe scenes agree within 0.0092 on every CoronaBitmap, CoronaColor, swatch and mask plane,
  gamma on and off. A first pass that rendered to an EXR output file clamped the bitmap at 1.0 and gave a Bitmap
  automatic 128 0.2195 with the gamma off (0.502 in the passes rendered into an HDR bitmap, as V-Ray): not used.
- Normal and bump images (maxdrop-em3.159), V-Ray 5.2 renders read through VRayBumpNormals and Corona 12 renders
  through CGeometry_NormalsShading (both store (n + 1) / 2; an orthographic top camera), 8-bit PNGs: a flat
  (128, 128, 255) and a tilted (180, 100, 220) normal map under VRayNormalMap, Normal Bump and CoronaNormal, a
  grey ramp tiled 10 times as a height (in the bump slot and as a normal map's bump), its slope read at 0.25 and
  0.75 of a tooth (as stored equal; decoded by 2.2 about 1 : 3.3):

  | Image | gamma on | gamma off |
  |---|---|---|
  | Bitmap automatic / 2.2 | decoded: flat (-0.44, -0.44, 0.78), 38.5 degrees; height 0.015 / 0.050 | as stored: (0, 0, 1); 0.030 / 0.030 |
  | Bitmap 1.0 | as stored | as stored |
  | CoronaBitmap automatic / 2.2; 1.0 | decoded; as stored | decoded; as stored |
  | VRayBitmap None / sRGB / From 3ds Max below a normal map | as stored | as stored |
  | VRayBitmap height None / sRGB / From 3ds Max | stored / decoded / decoded | stored / decoded / stored |
  | CoronaNormal Add gamma to input over Bitmap or CoronaBitmap automatic; 1.0 | as stored; raised to 1 / 2.2 | no effect |

  So a normal or bump input takes an image as a data input does (the same rule for Bitmap and CoronaBitmap in
  Corona 12), except a VRayBitmap below a normal map, which V-Ray reads as stored (below a CoronaNormal assumed
  alike: not probed). A scene whose gamma setting is not found is taken as gamma on, as for swatches. CoronaNormal's
  Add gamma is folded into its image's gamma only for an image without an Output and not read for its alpha (else
  a line in the report). A first reading of a
  VRayBitmap From 3ds Max directly in a VRayMtl bump slot with the gamma off (decoded) does not reproduce: it is
  stored there too (maxdrop-6n0.6.19, below). V-Ray bends a normal tilted over
  about 44 degrees back toward the surface: the tilted map decoded renders 44.2 degrees for 59.2, and so does that
  decoded normal stored in a file read at 1.0 (V-Ray's limit, not the decode; MaxDrop draws it unbent). The rule is
  in `maxdrop/convert/texmaps/` (colorspace, `_vray_image`, `_add_gamma`). Blender 5.2 renders (EEVEE and Cycles)
  of the V-Ray probe scenes imported by MaxDrop: every normal plane within 0.32 degrees of V-Ray except those tilted
  past that limit; every height plane with V-Ray's stored or decoded slope pattern except the one above.
- A dome texture as a light (maxdrop-em3.166), V-Ray 5.2 renders of a scene lit only by a VRayLight dome (multiplier
  1, default units, spherical): a white floor (VRayMtl diffuse 255) and a grey plane (128) side by side, facing up, GI
  off, and the sky seen directly; each a 32 x 32 render averaged, V-Ray's internal value. Skies: VRayBitmap Auto
  (spherical) of self-authored EXRs, one value 0.5 or 4.0, and a sky of 0.2 with a block of 2000 at 40 to 50 degrees
  elevation (0.0208 sr: the floor's analytic 9.551 is V-Ray's 9.551); a Bitmap of the 0.5 EXR in spherical
  environment mapping (as the VRayBitmap); a 128 grey PNG; no texture at multiplier 0.5. With the gamma on, Blender
  5.2 (Cycles) renders of the import agree with V-Ray within 0.007 on every floor, plane and sky (0.07 % on the sun's
  floor). With the gamma off the target is srgb_to_linear of V-Ray's value (floor / plane / sky):

  | Dome | V-Ray | target | its own decode (kept) | the material rule |
  |---|---|---|---|---|
  | EXR 0.5 (VRayBitmap or Bitmap) | 0.500 / 0.251 / 0.500 | 0.214 / 0.051 / 0.214 | 0.500 / 0.108 / 0.500 | 0.214 / 0.046 / 0.214 |
  | EXR 4.0 | 3.999 / 2.008 / 4.0 | 25.30 / 5.00 / 25.31 | 3.999 / 0.863 / 3.999 | 25.31 / 5.46 / 25.31 |
  | EXR sky 0.2, sun 2000 | 9.551 / 4.794 / 0.2 | 200.6 / 38.9 / 0.033 | 9.545 / 2.060 / 0.200 | 333 803 / 72 055 / 0.033 |
  | no texture, multiplier 0.5 | 0.5005 / 0.251 / 0.5 | 0.215 / 0.051 / 0.214 | 0.500 / 0.108 / 0.500 (as imported) | |
  | PNG 128, VRayBitmap Auto | 0.216 / 0.108 / 0.216 | 0.038 / 0.011 / 0.038 | | 0.032 / 0.007 / 0.032 (as imported) |

  V-Ray lights a gamma-off scene on its internal values and the display shows the sum: srgb_to_linear of a sum is
  not the sum of srgb_to_linear, so no decode of each texel matches a sky that is not one value, and a decoded albedo
  times a decoded light is not the decoded product (the grey plane). The material rule is exact for one value but
  lights the sun's floor 1664 times the target; its own decode is 2.3 times the target at 0.5, 0.16 times at 4.0 and
  0.05 times with the sun, as a dome's multiplier already is (the untextured row). Neither is within a factor 2 of
  the target on every float row (the plan's gate); a float dome texture keeps its own decode, the smaller worst case
  (about 21 times against 1664; `convert/lights/`, `dome_texture`; a line in the report), and the display-referred
  light is maxdrop-6n0.6.20 (below). On an 8-bit display a value above 1 is white
  in both. An 8-bit dome texture keeps the material rule (within 0.007 of the target). A rule that sees the sky
  decoded only from the camera needs the World's nodes (a Light Path): drawn since maxdrop-6n0.6.21 (below).
- Maps at a color root and in a mask (maxdrop-6n0.6.18), V-Ray 5.2 renders of VRayLightMtl planes (a VRayMtl's
  self-illumination for the slot amounts) under an orthographic camera (a Falloff plane tilted 60 degrees: facing
  ratio 0.5), each plane's internal value, a 9 x 9 pixel mean; greys and colors are swatches (VRayColor), Bm a 128
  grey 8-bit PNG and CBm a (200, 100, 50) PNG (Bitmaps, automatic gamma). With the gamma on and off the internal value
  is the same on every swatch row (a Bm row with the gamma on: the image decoded first):

  | Map | internal value | shown with the gamma off (Blender linear) |
  |---|---|---|
  | Falloff 40 -> 220, Towards / Away, Perpendicular / Parallel; (200, 40, 40) -> (40, 60, 220) | 0.333 / 0.510; (0.471, 0.196, 0.510) | 0.091 / 0.223; (0.188, 0.032, 0.223) |
  | Falloff of map 1 Bm and color 2 220 | off 0.682, on 0.541 | 0.423 |
  | Color Correction: brightness 20 over 128; contrast 30 over 100; gamma 2.0 over 128; gain 50 % over 200 | 0.702; 0.360; 0.708; 0.392 | 0.451; 0.106; 0.460; 0.127 |
  | Color Correction over (200, 100, 50): saturation -50 %; hue 120 | (0.637, 0.441, 0.343); (0.196, 0.784, 0.392) | (0.364, 0.164, 0.096); (0.032, 0.578, 0.127) |
  | Output: level 0.5 over 200; offset 0.2 over 100; level 0.5 over Bm | 0.392; 0.592; off 0.251, on 0.110 | 0.127; 0.310; 0.051 |
  | RGB Tint (200, 50, 0) / (0, 150, 100) / (30, 0, 255) over (200, 100, 50) | (0.638, 0.384, 0.350) | (0.365, 0.122, 0.100) |
  | self-illumination 40, its map VRayColor 220 / Bm at 50 %; (200, 40, 40), its map (40, 60, 220) at 25 % | 0.510 / off 0.329, on 0.188; (0.627, 0.176, 0.333) | 0.223 / 0.089; (0.351, 0.026, 0.091) |
  | Mix black -> white by a Mix 40 -> 220 at 50 % / by VRayColor 128 / by Bm; by a Composite 40 under 220 at 50 %; by the Falloff | 0.510 / 0.511 / off 0.511, on 0.312; 0.510; 0.510 | 0.223 / 0.225 / 0.225; 0.223; 0.223 |
  | Mix black -> white by a Color Correction: brightness 20 over 128; monochrome / invert / red to all over (200, 100, 50) or CBm | 0.702; 0.458 / 0.542 / 0.784 | 0.451; 0.177 / 0.256 / 0.578 |

  So with the gamma off V-Ray computes each of them on the values it holds (a swatch and a Bitmap as stored) and the
  display shows the result decoded, as em3.158's Mix: at a color root converted in STORED under one Decode (a Tint or
  an Output over a constant folded exactly), a slot's amount below 1 mixing the input's own value as stored with its
  map (a Standard's Diffuse Level other than 1 on its diffuse map keeps the decoded mix, while with a Diffuse Level
  map the diffuse at level 1 takes the stored one: neither measured with an amount); in a mask the mean
  of it decoded (a Mix, Composite, CoronaMix or Falloff: Decode mean; a Color Correction, Tint or Output: the mean
  after the color, `_mask_mean`). Corona 12 renders (CoronaLightMtl planes, a pass and a time limit) give the same
  internal values for a Mix, Composite, Falloff, Color Correction, Output, Tint, CoronaMix and a Mix in a mask, gamma
  on and off. Two gamma-on differences the probe showed are fixed with it: a Color Correction's saturation is HSL
  (towards (max + min) / 2, which the builder draws in Math nodes; the Hue / Saturation / Value node's HSV gave
  (0.784, 0.588, 0.490)), and a custom rewiring in a mask picks its channel (red to all 0.784; the mask rule's grey
  gave 0.457). Before, 26 of the 36 gamma-off planes were off by more than 0.02 (worst 0.327); Blender 5.2 renders of
  the probe scenes now agree with V-Ray within 0.0084 on every plane, gamma on and off, and with the Corona renders
  within 0.0082. A first Corona pass in a 3dsmaxbatch session whose earlier scripts had failed rendered a Bitmap
  automatic decoded with the gamma off (0.2195, both modes alike): run again in a session of its own it gave 0.502.
  Such a pass is caught by a control row (a Bitmap automatic) rendered in both modes.
- A VRayBitmap From 3ds Max height (maxdrop-6n0.6.19), V-Ray 5.2 through VRayBumpNormals, em3.159's ramp: with the
  gamma off it is read as stored in every slot tried (VRayMtl bump directly, under an Output, under a Mix, Normal
  Bump's and VRayNormalMap's bump input), with it on decoded, as a Bitmap automatic (slope ratio about 1 against
  3.3; VRayBitmap None stored and sRGB decoded in both modes). em3.159's reading of the bump slot (decoded with the
  gamma off) does not reproduce: its own probe script run again in a fresh 3dsmaxbatch session gives stored (1.73 /
  1.73 degrees at 0.25 / 0.75 of a tooth), as the em3.159 table row says. A Standard material's bump does not reach
  VRayBumpNormals (flat in both modes): not measured. Blender 5.2 renders of the probe scenes show V-Ray's stored or
  decoded pattern on every plane; the rule is unchanged.
- The sky and the light of a gamma-off dome (maxdrop-6n0.6.21, maxdrop-6n0.6.20), V-Ray 5.2, em3.166's scenes again
  and mirrors (VRayMtl reflection 255 / 128, Fresnel off, glossiness 1) beside a white floor under a VRayBitmap Auto
  of a uniform EXR, each camera's 32 x 32 render averaged:

  | Dome | white / grey mirror | floor | sky |
  |---|---|---|---|
  | EXR 0.5 | 0.500 / 0.251 | 0.4995 | 0.500 |
  | EXR 4.0 | 4.000 / 2.008 | 3.9995 | 4.000 |
  | EXR 0.5, multiplier 2 | 1.000 / 0.502 | 0.9997 | 1.000 |

  The gamma on gives the same. The sky is the multiplier times the texel, a mirror the sky times its reflection. With
  the gamma off camera rays now see the sky's value decoded (`build/world.py`: a second Background, the sRGB curve of
  texture x strength, picked by the Light Path's Is Camera Ray; an untextured dome its color as stored x strength,
  decoded): Blender 5.2 renders (Cycles and EEVEE) of every float and untextured sky of em3.166's scenes and these
  within 0.02 of srgb_to_linear(V-Ray) (2 % above 1); floors and planes as em3.166 measured. Other rays keep the
  texture's own decode: a mirror of the 0.5 sky would be exact with the camera's reading (0.214; the light's gives
  0.5) and the grey one nearer (0.046 against 0.051; 0.108), but a rough reflection of the sun's 2000 would take the
  camera's reading as the material rule's floor does (1664 times the target): reflections follow the light, and so
  does the sky seen through glass (transmission rays: 0.5 for a target of 0.214; not rendered). The camera's sky is the
  value at the import's Light Strength, V-Ray's at the default one. An 8-bit
  dome texture keeps the material rule for every ray (exact at multiplier 1, em3.166). The display-referred light
  (maxdrop-6n0.6.20): V-Ray's internal value is the same with the gamma on and off on every probe row (em3.123,
  em3.158, em3.165, em3.166 and the rows above), and the gamma-on import matches it within 0.007 to 0.0092, so a
  gamma-off scene imported on those values (the gamma-on rules, a Bitmap read as stored) and shown through Blender's
  Raw view, which puts the value on the display as it is (checked on 4.2, 4.5 and 5.2: a 0.5 emission saves byte 128,
  Standard 188), would match V-Ray's display on every floor, plane and sky. Not done: the view belongs to the whole
  Blender scene (an import into a file with other content, or a gamma-on scene imported with it, cannot both be
  right), and as an option it needs image rules of its own (a Bitmap's gamma override read as stored, CoronaNormal's
  Add gamma) across the gamma-off rules. The cost stays as em3.166's table measures it (a dome at 0.5 lights a white
  floor 2.3 times the target).

## Summary properties

`maxdrop/reader/metadata.py` reads them; `tests/unit/test_metadata.py` checks every fixture against its oracle.

- `\x05DocumentSummaryInformation` is an OLE property set ([MS-OLEPS]) of code page 65001 in every fixture. Its
  section `D5CDD502-2E9C-101B-9397-08002B2CF9AE` holds the heading pairs (property 12: a vector of variants, a
  heading string then an `i4` count) that cut the document parts (property 13: a vector of strings) into groups:

  | Group | Parts (box_poly_standard) |
  |---|---|
  | General | `3ds Max Version: 22.00`, `Uncompressed`, `Build: 22.2.0.2176`, `Saved As Version: 22.00` |
  | Mesh Totals | `Vertices: 8`, `Faces: 6` (`Vertices` = the sum of the oracle's `eval_verts`, after the modifiers: 114 in modifier_pivot, whose nodes' `base_verts` add up to 60) |
  | Scene Totals | `Objects`, `Shapes`, `Lights`, `Cameras`, `Helpers`, `Space Warps`, `Total` (`Total` = the oracle's `node_count`: layers_flags has 7 objects and 1 helper, its group head) |
  | External Dependencies | file paths (none in the fixtures) |
  | Objects, Materials | node and material names (Materials: as many as the oracle's materials) |
  | Used Plug-Ins | DLL file names (`epoly.dlo`, `ctrl.dlc`, ...) |
  | Render Data | `User Name=`, `Computer Name=`, render size and aspect, `Renderer ClassIDA=1`, `Renderer ClassIDB=0` (the oracle's renderer class), `Renderer Name=Scanline Renderer`, animation range, flags |

- `3ds Max Version` 22 is 3ds Max 2020 (the oracle's `max_version`); the release year is the major version + 1998
  from version 10 (3ds Max 2008) on. Corpus scene A: `17.00` saved as `14.00`, scene B: `22.00` saved as `20.00`.
  Local files also have a decimal comma (`11,0`, `16,00`), read the same.
- `\x05SummaryInformation` holds the thumbnail (property 17), the dates, the last author (8) and property 34,
  both the user name, and a revision. The reader takes nothing from it.
- The user and computer name (Render Data, the author fields), the names and the paths are never returned by the
  reader; the fixtures hold them blanked (`tools/sanitize_fixture.py`).

## Parameter blocks

`maxdrop/reader/pblock.py` reads them; `tests/unit/test_materials.py` (RAW-PARAM PARITY) checks every stored
parameter of every block of every material and map in every fixture against the oracle's `material_graph`, by
parameter id, within 1e-5 (relative above 1), and holds each fixture's count of compared values at or above its
`FLOORS` entry (as of 2026-11-22: 193 values in vray_basic, 637 in vray_maps, 2,024 in vray_wrappers, 295 in
standard_physical). An animated parameter is checked against the oracle's `controllers`: the reader's
controller is the block reference 3ds Max holds it at, of the same class, and its saved value is the value at frame 0
(pblock_animated: 6 controllers). `tests/unit/test_pblock.py` covers each rule on synthetic bytes.

A ParamBlock2 is an object of class `(0x82, 0)`, superclass `0x82`, referenced by its owner (the material, map or
part whose parameters it holds):

| Chunk | Content |
|---|---|
| `0x0009` | 16 bytes: `u32` the owner's class index (its chunk id in the Scene stream), `u16` block id (the descriptor's: VRayMtl 1 to 6, Bitmap 0 and 1), `u32` descriptor version (`0x55F03700` in most blocks: as of 2026-11-22 in 869 of the 991 blocks of the 54 fixtures' material graphs, other values in the rest), `u16` number of entries, `u32` the owner's object index (an object that references the block). `tests/unit/test_pblock.py` checks the owner and its class index on every block of every fixture |
| `0x000B` | instead of `0x0009`: the owner's ClassID (8 bytes, the descriptor's class), then the same 16 bytes with the owner's superclass in place of its class index (checked the same way). As of 2026-11-22 no material-graph block of the fixtures has it, and every owner is of superclass `0x1160` (ViewportManager, Properties, ParameterCollectorCA, Area Light Sampling Custom Attribute, VRayPhysCamAttributes) |
| `0x100E` | one per stored parameter, below |
| `0x0013` | the owner references, below |
| `0x000F`, `0x0003` | the asset of the file-name or bitmap entry before it, below |
| `0x000C`, `0x0011`, `0x1005` | not read (rollout state and names) |

An entry (`0x100E`): `u16` parameter id, `u32` type (the SDK's ParamType2; bit `0x800` = a table), `u32` the
parameter definition's flags (the same bits the SDK's `ParamDef.Flags` reports: `0x1` animatable, `0x2`
transient, `0x100` P_NO_REF, `0x200` P_OWNERS_REF), `u32` unknown, then:

- a scalar: a `u8` tag and the value. Tag `0x40` = a stored value, `0xC0` = the stored value of an animatable
  parameter, `0x80` = a controller, no value (pblock_animated: VRayMtl `diffuse` and `reflection_glossiness`,
  VRayBlendMtl `blend` element 1 and `texmap_blend_multiplier` element 0, VRayNormalMap `normal_map_multiplier` and
  `bump_map_multiplier`). The controller is a reference of the block, below; a Bezier Float keeps its saved value
  in `0x7127{0x2501: f32}`, a Bezier Color in `0x7127{0x2501: 3 x f32}` (0..1), the value at frame 0 when saved
  there;
- a table: a `u8` 0, a `u32` element count, then a tag and a value per element. vray_wrappers: Multi/Sub-Object
  `materialList`, `mapEnabled`, `names`, `materialIDList` (3 each); VRayBlendMtl `coatMtl`, `blend`,
  `texmap_blend`, `texmap_blend_multiplier` (9 each); Standard `maps`, `mapAmounts` (24 each).

| Type | Value | Shown by |
|---|---|---|
| 0 float, 5 angle, 6 percent, 7 world, 11 color channel | `f32` as stored: radians, a fraction (Standard `opacity` 83 % = 0.83) | every fixture |
| 1 int, 4 bool, 12 time, 13 radio button, 19 index | `i32` | every fixture |
| 2 color, 3 point3, 10 hsv | 3 x `f32` (colors 0..1) | every fixture |
| 22 point4, 23 float color with alpha | 4 x `f32` | standard_physical (Physical Material colors) |
| 8 string | `u32` byte count, UTF-16LE with a terminating NUL (8-bit in a `0x000E` entry); count `0xFFFFFFFF` = none | vray_wrappers `names`; Standard's `shaderByName` is stored as none (3ds Max reports it from the shader) |
| 9 file name | `i32`: -1 none, -2 the asset follows as the next sibling `0x000F{0x0002: 16-byte asset id}`; above 0 the byte count of a path in its place ([Asset metadata](#asset-metadata)) | vray_maps (the Bitmap's `fileName` is transient; its file is the bitmap's asset) |
| 16 bitmap | `u8` (1: set), the data follows as the next sibling `0x0003{0x1201, 0x1260{0x0002: asset id}}` | vray_maps, standard_physical (Bitmap parameter 13) |
| 20 matrix3 | 12 x `f32`, rows 1 to 4 (row 4 = translation), then a `u32`: the Matrix3 flags (7 = identity), as a modifier context's `0x2510`; read as four rows of four without the flags | stack_edits (Edit Poly parameter 13, the identity) |
| 14 material, 15 map, 17 node, 18 reference target, 21 ParamBlock2 | with P_OWNERS_REF or P_NO_REF an `i32` object index (-1: none); otherwise no value | below |

Reference parameters, checked against the oracle's targets on every fixture:

- P_OWNERS_REF (the owner holds the reference): the stored index is often -1 although the map is set (every map
  of FixtureVRayMaps but its opacity map). `0x0013` holds `u32` count, then `u16` parameter id, `u16` the owner's
  reference slot, `u16` (unknown) per parameter: VRayMtl `texmap_diffuse` (100) is at the VRayMtl's slot 7,
  `texmap_reflection` (101) at 8, `texmap_bump` (103) at 10, `texmap_reflectionGlossiness` (104) at 11,
  `texmap_opacity` (112) at 19; Multi/Sub-Object `materialList` (0) at 1, element k at 1 + k; VRay2SidedMtl
  `frontMtl` / `backMtl` at 1 / 2; Shell `originalMaterial` / `bakedMaterial` at 1 / 2; Bitmap `output` (15) at 2.
  The `coords` of Bitmap (14), Checker (7) and Gradient (19) (the Placement, UVGen `(0x100, 0)`) and of Noise (12, its
  XYZGen) are missing from every `0x0013` (Cellular's, 21, is listed at slot 1), and the stored index is -1 in most maps
  of the fixtures (Checkers 82 of 85, Bitmaps 42 of 55, Gradients 5 of 7, Noises 15 of 17), the owner's slot 0 in the
  others, the object 3ds Max reports (maxdrop-zuw.3, corona_lights' two Checkers): `owner_slots.py` keeps slot 0 for it,
  and a parameter a valid `0x0013` does not list takes that slot under the rule below. Dent's `coords` (9, procedurals)
  is the same: stored -1, the oracle's target is an XYZGen, which the map holds at slot 0 (maxdrop-zuw.4.1). So is
  VRayEdgesTex' (1), in its block 10, which has no `0x0013` at all (maxdrop-0nh.31).
  `tests/unit/test_materials_coords.py` compares every one with the oracle's target (maxdrop-zuw.4.25).
  A file saved in the 3ds Max 2012 format (format 14000, corpus scene A) has no `0x0013` in any block, and some
  stored indices are -1 although 3ds Max reports the map set (Color Correction `map`, Mix `map1` / `map2` /
  `mask`, Falloff `map1` / `map2`, VRayMtl `texmap_diffuse` ...). The slot is the parameter definition's reference
  number, a constant of the class: `maxdrop/reader/owner_slots.py` keeps it per (superclass, ClassID, block id),
  from the fixtures' `0x0013` tables (vray_more's: VRayOverrideMtl at 1 to 5, VRayLightMtl `texmap`,
  `opacity_texmap`, `displacement_texmap` at 1, 2, 3, as corpus scene B has them; VRayMtlWrapper, Double Sided and
  Shellac at 1, 2; layered's Blend `map1`, `map2`, `mask` (5, 6, 7) at 1, 2, 3) and, for Composite and class
  `0xC90017A5` (Cellular; procedurals' `0x0013` has since given the same table; texmap_rules' Composite
  keeps its maps as block references), from corpus scene B's (format 20000); every object of scene A agrees. The
  Skylight's sky color map (block 0, 2, at slot 2) and the V-Ray 5 renderer's `filter_kernel` (blocks 2 and 3, 185, at
  slot 1) come from environment_owner's `0x0013` (environment and environment_sky list the same slots with the
  reference empty; maxdrop-zuw.2).
  Output `map1` (0) at slot 0 comes from scene A alone (maxdrop-6n0.6.3): its 8 Output maps hold the map at owner
  slot 0 (1 the TexOutput, 2 the block), the map 3ds Max reports, and 2 of them store -1; the fixtures (3ds Max
  2020) store that index directly and list only `output` (2) at 1 in `0x0013`.
  `test_materials.py` checks each entry against the fixtures' tables. A block without `0x0013`, or a parameter a valid
  one does not list, uses it (a damaged `0x0013` turns it off): for a stored -1, and for a stored index that is none of
  the owner's references when the owner holds one at that slot (scene A stores 3704 such indices: 3702 equal the slot's,
  2 are stale, a Normal Bump's `normal_map` naming another Normal Bump's Bitmap and a Falloff's `map1` naming a
  controller, where 3ds Max reports the slot's map; this rests on scene A alone, the only format-14000 scene measured);
  a slot past the owner's references is an empty reference.
  `tests/unit/test_pblock.py` drops the table and the indices of every fixture block that has one and gets the
  same references.
- P_NO_REF: the stored index is the target (Standard `maps`: the diffuse Bitmap, which the material's Texmaps
  object references).
- Neither flag: the elements take the block's own reference slots 0, 1, 2 ... in entry order, tables expanded
  and transient entries included: VRayBlendMtl `baseMtl` 0, `coatMtl` 1-9, `texmap_blend` 10-18, its transient
  aliases `coatMtl_0`... and `texmap_blend_0`... 19-36 (37 slots, the block's `0x2035` count; the aliases' slots
  are empty); VRayNormalMap `normal_map` 0, `bump_map` 1.
- A controller takes the next slot of the same sequence, in entry order, whichever was animated first
  (pblock_animated, slots from 3ds Max's `GetControllerByID` and the block's references): VRayBlendMtl `baseMtl`
  0, `coatMtl` 1-9, the controller of `blend` element 1 at 10, `texmap_blend` 11-19, the controller of
  `texmap_blend_multiplier` element 0 at 20 (39 slots); VRayNormalMap `normal_map` 0, the controller of
  `normal_map_multiplier` 1, `bump_map` 2, the controller of `bump_map_multiplier` 3; VRayMtl block 1 (no block
  references) `diffuse` 0, `reflection_glossiness` 1. A parameter without a controller takes no slot. A damaged
  entry that may have taken slots (head unreadable, a block-held reference type, any table, a scalar cut before
  its tag) leaves every later slot unresolved.

The material and map rules read such a parameter as its controller's value at frame 0
(`reader.controllers.parameter_value`, through `convert/params.py`; maxdrop-em3.152): a float controller as a
transform's float axis is read (keyframes, Float List), a Bezier Color (superclass `0x9005`, ClassID `(0x2011, 0)`)
from its saved `0x2501` color when its `0x2500` interval holds frame 0, else from its keys `0x2526`, 80 bytes each
(`i32` time, `u32` flags, the color at byte 8, then tangents as Bezier Position's; pblock_animated: two keys, key 0
the saved color), linearly between two keys (its curve not measured). Checked against the oracle's frame-0 values
of pblock_animated's 6 controllers. A Float List with an entry of another class gives no value (the default), not the
sum of the rest. Not measured: an hsv parameter (not read); a float controller on an integer parameter (int, bool, radio
button...; no fixture has one): a whole number is read as that integer, a fraction not (the class default); a
percent or angle parameter takes the controller's value as stored, like its stored value.
What a read meets is a line in the import report, under the material or map (maxdrop-6n0.6.32): each issue
`parameter_value` gives (between two Bezier Color keys, a saved value beside several keys without its interval,
keys of an unknown layout, a list weight not stored, another class, a damaged controller), and a parameter left at
its default; in a map's graph it marks the graph approximated. A dome light's VRayBitmap reads its rotation and
switches the same way.

Transient parameters are mostly not stored (VRayMtl: 25 of the 80 parameters of block 1, among them
`bump_multiplier` 102 and the `texmap_*` 109-128 that mirror block 4). Some are stored anyway with a stale value
(VRayMtl's alias 56 in block 5, VRayBlendMtl `blend_0`...): the parity test does not compare transient
parameters. A block may store no entry at all (Standard's dynamics block, 4).

The old ParamBlock (class `(8, 0)`): `0x0001` `u32` count, `0x0005` `u16` (unknown: 0 to 3, 5, 6, 14 or 102 in the fixtures; 0 on a Pyramid's, a
ChamferCyl's and the interpolation block of most shapes, 1 on every
Noise, Taper and Twist block of stack_basic and stack_noise), then per
parameter a `0x0002` container: `0x0003` `u32` index, an empty `0x0004` on some (on a primitive's: the animatable
ones, primitives_2017), and the value chunk
`0x0100` + ParamType: `0x0100` float, `0x0101` int, `0x0104` bool (fixtures: the Bitmap's Placement and Output,
the Standard material's sampler), `0x0103` point3 (3 `f32`: stack_noise's Noise strength, [Noise](#noise));
`0x0102` color follows the SDK's ParamType, no fixture has it.
A parameter a controller holds has an empty `0x0200` + ParamType instead (no value), and the block's own
references (`0x2034`) hold the controllers, one per such parameter in index order: stack_basic's Noise block
animates entry 7 alone, a Bezier Float at slot 0; the Standard shader blocks of standard_physical and
standard_shaders animate 22 entries (0, 2, 4 to 10, 21 to 33), entry 2 (`0x0202`, a color) a Bezier Color at slot 1,
the bools On/Off controllers. A map's Coordinates and Output parameters held by a controller are read at frame 0
as a ParamBlock2's are (`convert/params.py` `old_value`; maxdrop-6n0.6.32); no fixture animates a Placement or an
Output, so that path is not measured.

## Materials and maps

`maxdrop/reader/materials.py` reads them; `test_materials.py` checks on every fixture that the materials and maps
reached from the nodes are those of the oracle's graph, and that each one's sub-materials and maps are among the
reader's children.

- A material has superclass `0x0C00`, a map `0x0C10`. The name is a `0x4001` string inside a container whose id
  depends on the class: `0x4000` (Standard, Bitmap, Multi/Sub-Object, Shell, VRay2SidedMtl, VRayBlendMtl,
  VRayNormalMap, VRayFastSSS2, both car paints, VRayOverrideMtl, VRayMtlWrapper, Double Sided, Shellac), `0x5431`
  (VRayMtl, VRayLightMtl), `0x0100` (Physical Material). The reader takes the first container child
  holding a `0x4001`.
- The parameter blocks are among the material's references (VRayMtl: slots 1 to 6 = blocks 1 to 6; Standard:
  slots 3 to 7 = blocks 0 to 4). References of superclass UVGen (`0x0C20`), XYZGen (`0x0C30`), TexOutput
  (`0x0C40`), Shader (`0x10B0`) and Sampler (`0x1110`) are parts with blocks of their own: a Bitmap's Placement
  (slot 0, an old ParamBlock: 0 U offset, 1 V offset, 2 U tiling, 3 V tiling, 6 W angle in radians, 7 blur, set
  by vray_maps' script) and Output (slot 2), a Standard material's Blinn shader (slot 2, a ParamBlock2 with the
  colors: 0 ambient, 1 diffuse, 2 specular, 9 specular level, 10 glossiness, 11 soften) and sampler (slot 8).
- Sub-materials and maps are referenced by the material (P_OWNERS_REF parameters), by one of its blocks
  (VRayBlendMtl, VRayNormalMap) or, for a Standard material, by its Texmaps object (class `(0x1200, 0)`,
  superclass `0x1080`, slot 1).
- A Bitmap's Placement object (superclass UVGen, class `(0x100, 0)`; its angles turn the UV about the tile center
  before its tiling scales it, "The procedural maps" below) also has leaf chunks of its own, each a `u32`
  (texmap_rules and probe scenes saved by 3ds Max 2020, one setting changed per Bitmap): `0x9002` flags (bit 0 U
  tile, 1 V tile, 2 U mirror, 3 V mirror, 27 real-world scale; bit 30 set in every file), `0x9003` axis (0 UV, 1 VW,
  2 WU), `0x9005` mapping type (0 texture, 1 environment), `0x9006` coordinate source (0 explicit map channel, 1
  planar from object XYZ, 2 vertex color channel, 3 planar from world XYZ), `0x900B` the map channel, `0x9009` the
  environment projection (1 spherical, 2 cylindrical, 3 shrink-wrap, 4 screen; kept in texture mode too, 4 there by
  default: a probe scene with one Bitmap per projection). Its old
  ParamBlock adds 4 U angle and 5 V angle (radians). A mirrored axis has its tile bit clear.
- The Output part (superclass TexOutput, class `(0x100, 0)`): an old ParamBlock, 0 RGB level, 1 RGB offset, 2 output
  amount, 3 bump amount, and a leaf `0x0002` `u32` flags, bit 1 (`2`) invert.
- A Bitmap's gamma: the `0x0003` sibling of its `bitmap` entry holds the BitmapInfo in `0x1201` (70 bytes in every
  file seen). Its last 14 bytes start with an `f32` gamma and a `u32` flags: bit 0 set (`5` seen) is an override
  and the gamma its value (texmap_rules: 1.0 and 2.2); `20` is automatic, the default, with gamma 1.0. The override
  survives renaming the file after loading it (that is how the fixture names a bare file with an override).
- 3ds Max's own `getSubMtl` of a Multi/Sub-Object answers by material ID and skipped ID 3 of 1, 3, 7: the IDs are
  `materialIDList` (stored zero-based: `[0, 2, 6]`), the materials `materialList` in the same order.

Parameter ids used so far, per class and block (the oracle names every one of them; these are set to distinct
values by the fixture scripts or read by the tests):

| Class (ClassID) | Block | Parameters |
|---|---|---|
| VRayMtl `(0x37BF3F2F, 0x7034695C)` | 1 basic | 1 diffuse, 68 diffuse_roughness, 81 selfIllumination, 83 selfIllumination_multiplier, 2 reflection, 3 reflection_glossiness, 62 hilight_glossiness, 4 reflection_subdivs, 8 reflection_fresnel, 63 reflection_ior, 64 / 65 lock glossiness / IOR, 91 reflection_metalness, 5 refraction, 6 refraction_glossiness, 9 refraction_ior, 23 refraction_fogColor, 24 refraction_fogMult, 107 refraction_thinWalled, 25 translucency_on, 37 translucency_color, 94 sheen_color, 95 sheen_glossiness, 96 coat_amount, 97 coat_color, 98 coat_glossiness, 99 coat_ior (vray_basic) |
| | 2 BRDF | 10 brdf_type (4 = GGX), 54 anisotropy, 58 anisotropy_rotation (stored in degrees, as shown), 69 soften, 86 gtr_gamma, 89 brdf_useRoughness |
| | 3 options | 11 option_traceReflection, 13 option_doubleSided, 22 option_cutOff, 84 option_opacityMode |
| | 4 maps | map, on, multiplier: 100 / 150 / 200 diffuse, 101 / 151 / 201 reflection, 102 / 152 / 202 refraction, 103 / 153 / 203 bump, 104 / 154 / 204 reflectionGlossiness, 105 refractionGlossiness, 106 displacement, 109 refractionIOR, 110 hilightGlossiness, 111 reflectionIOR, 112 / 162 / 212 opacity, 113 roughness, 117 self_illumination, 119 metalness (multipliers in percent: 63.0 = 63 %) |
| VRay2SidedMtl `(0x6066686A, 0x11731B4B)` | 0 | 0 frontMtl, 1 backMtl, 7 translucency, 3 backMtlOn, 4 texmap_translucency, 5 texmap_translucency_on, 6 texmap_translucency_multiplier (percent as shown: 70.0), 8 force1SidedSubMtls, 9 mult_by_front_diffuse (vray_wrappers' oracle; layered: maxdiff confirms 5 and 9; 2 a float without a MAXScript name, 0.5 as created, not read); V-Ray 5.2 renders an empty frontMtl's side not at all at translucency black (the back shows backMtl when backMtlOn, nothing otherwise); at the default translucency (0.5) the front is half transparent, with no front or back color (maxdrop-6n0.6.4) |
| VRayBlendMtl `(0x3DA0041B, 0x0F436E31)` | 0 | 0 baseMtl, 1 coatMtl (table), 2 blend (color table), 3 texmap_blend, 4 texmap_blend_multiplier, 6 coatMtl_enable, 5 additiveMode; V-Ray 5.2 renders an empty baseMtl as nothing below the coats (a coat at blend grey: alpha 0.5; blend black: not rendered) (maxdrop-6n0.6.4); 4 is percent as shown (60.0), 2 in 0..1 (blend 100 -> 0.392157) (vray_wrappers additive, layered not) |
| Shell Material `(0x255, 0)` | 0 | 2 originalMaterial, 3 bakedMaterial, 0 viewportMtlIndex, 1 renderMtlIndex |
| VRayOverrideMtl `(0x15D20E6B, 0x54E217EB)` | 0 | 0 baseMtl, 2 giMtl, 4 reflectMtl, 6 refractMtl, 8 shadowMtl (getSubMtl order), each followed by its switch (1 baseMtl_on ... 9 shadowMtl_on); V-Ray 5.2 renders baseMtl for the camera whatever baseMtl_on says, and an empty baseMtl black (maxdrop-em3.136) (vray_more) |
| VRayMtlWrapper `(0x409517DF, 0x3A5F44B6)` | 0 | 0 baseMtl, 2 generateGIMult (vray_more) |
| Double Sided `(0x210, 0)` | 0 | 0 material1 (facing), 1 material2 (back), 2 / 3 map1Enabled / map2Enabled, 4 translucency (percent); V-Ray 5.2 renders both sides whatever the switches say, an empty material1 not at all (the front is not rendered), the scanline renders a side switched off black, and an empty material1 too (an empty material2: not measured) (maxdrop-em3.136) (vray_more) |
| Shellac `(0x46EE536A, 0)` | 0 | 0 shellacMtl1 (base), 1 shellacMtl2, 2 shellacColorBlend (percent); V-Ray 5.2 and the scanline render an empty shellacMtl1 as shellacMtl2, at blend 0 too (maxdrop-6n0.6.4) (vray_more) |
| Blend `(0x250, 0)` | 0 | 0 mixAmount (a fraction: 35 % is 0.35), 1 lower, 2 upper (0.25 / 0.75 as created), 3 useCurve, 4 interactive (the material the viewport shows), 5 map1, 6 map2 (materials), 7 mask (a texmap), 8 map1Enabled, 9 map2Enabled, 10 maskEnabled (maxdiff confirms 8, 9 and 10); references 0 the block, 1 map1, 2 map2, 3 mask, the owner slots of 5, 6 and 7 (layered) |
| VRayLightMtl `(0x7CCF263E, 0x3F5B39B9)` | 0 | 0 color, 1 multiplier, 2 / 3 texmap (on), 5 / 6 opacity_texmap (on), 9 displacement_texmap (vray_more) |
| VRayFastSSS2 `(0x3F2C5FAA, 0x750008BC)` | 0 | 26 diffuse_color, 27 / 28 / 29 texmap_diffuse_color (on, multiplier), 36 diffuse_amount, 2 sub_surface_color, 16 scatter_color, 57 overall_color, 0 scatter_radius (a plain float in centimeters whatever the system unit), 22 scale, 31 IOR, 40 specular_color, 44 specular_amount, 51 specular_glossiness, 3 / 4 / 5 texmap_bump (on, multiplier), 85 / 86 / 87 texmap_opacity (on, multiplier) (vray_more) |
| VRayCarPaintMtl `(0x38312C74, 0x47280883)` | 0 | 0 base_color, 1 / 2 / 3 texmap_base_color (on, multiplier), 4 base_reflection, 8 base_glossiness, 12 flake_color, 16 flake_glossiness, 27 coat_color, 31 coat_strength, 39 coat_glossiness, 55 / 56 / 57 texmap_base_bump (on, multiplier: 30 as created, V-Ray 5.2) (vray_more) |
| VRayCarPaintMtl2 `(0x56BC47E2, 0x03E008C7)` | 0 | 0 base_color, 1 / 2 / 3 texmap_base_color (on, multiplier), 4 base_reflection, 8 base_glossiness, 12 flake_color, 16 flake_glossiness, 27 coat_color, 31 coat_amount, 81 coat_ior, 39 coat_glossiness, 54 / 55 / 56 texmap_base_bump (on, multiplier: 30 as created, V-Ray 5.2) (vray_more) |
| Multi/Sub-Object `(0x200, 0)` | 0 | 0 materialList, 1 mapEnabled, 2 names, 3 materialIDList (zero-based) |
| Standard `(2, 0)` | 0 shader | 0 shaderType, 2 twoSided |
| | 1 extended | 1 opacity (fraction), 6 ior |
| | 3 maps | 0 mapEnables, 1 maps, 2 mapAmounts (fractions), one element per map channel of the shader, in the shader's order (below) |
| Its shader (a part at reference 2, superclass Shader `0x10B0`) | 0 | Phong `(0x37, 0)`, Blinn `(0x38, 0)`, Metal `(0x39, 0)`: 0 ambient, 1 diffuse, 2 specular, 6 useSelfIllumColor, 7 selfIllumAmount, 8 selfIllumColor, 9 specularLevel, 10 glossiness, 11 soften (standard_physical, standard_shaders) |
| | | Anisotropic `(0x2857F460, 0)`: 0 ambient, 1 diffuse, 2 specular, 3 selfIllumColor, 4 diffuseLevel, 5 specularLevel, 6 selfIllumAmount, 7 glossiness, 8 anisotropy, 9 orientation, 14 useSelfIllumColor |
| | | Oren-Nayar-Blinn `(0x2857F421, 0)`: 0 ambient, 1 diffuse, 2 specular, 3 selfIllumColor, 4 selfIllumAmount, 5 glossiness, 6 specularLevel, 7 soften, 8 diffuseLevel, 9 diffuseRoughness, 13 useSelfIllumColor |
| | | Multi-Layer `(0x2857F470, 0)`: 0 ambient, 1 diffuse, 2 selfIllumColor, 3 selfIllumAmount, 4 diffuseLevel, 5 diffuseRoughness, 6 / 7 / 8 / 9 / 10 specular, specularLevel, glossiness, anisotropy, orientation of the first layer, 11-15 the same of the second, 19 useSelfIllumColor |
| | | Translucent Shader `(0x2857F480, 0)`: 0 ambient, 1 diffuse, 2 specular, 3 selfIllumColor, 4 selfIllumAmount, 5 glossiness, 6 specularLevel, 7 diffuseLevel, 8 filter, 9 translucentColor, 10 backsideSpecular, 14 useSelfIllumColor |
| | | Strauss `(0x2857F450, 0)`: 0 diffuse, 1 glossiness, 2 metalness (standard_shaders). Ambient is not read: one save of standard_shaders held the diffuse there for Anisotropic, Oren-Nayar-Blinn, Multi-Layer and Translucent whatever was set, a later save of the same script (maxdrop-em3.105) the ambient as set |
| Physical Material `(0x3D6B1CEC, 0xDEADC001)` | 0 | 1 base_weight, 2 base_color (float color with alpha), 3 reflectivity, 4 roughness, 5 roughness_inv, 6 metalness, 10 refl_color, 11 diff_roughness, 30 transparency, 31 trans_color, 33 trans_ior, 37 thin_walled, 50 emission, 51 emit_color, 52 emit_luminance (cd/m2), 60 coating, 61 coat_color, 62 coat_roughness, 63 coat_roughness_inv, 66 coat_ior; maps 100-120 (`*_map`: 101 base_color, 102 reflectivity, 103 refl_color, 104 roughness, 105 metalness, 109 transparency, 116 emission, 117 emit_color, ...), 130 bump_map, 131 coat_bump_map, 132 displacement_map, 133 cutout_map, each switched on by its id + 50 (`*_map_on`, default on), 230 bump_map_amt (a factor, default 0.3); 250-270 mapM0 ... mapM20 are saved empty, 3ds Max answers the map of id - 150 (standard_physical, standard_shaders) |
| Bitmap `(0x240, 0)` | 0 | 0-3 clip u, v, w, h, 7 cropPlace, 8 filtering, 12 preMultAlpha, 13 bitmap (asset), 14 coords, 15 output |
| VRayNormalMap `(0x71FA6E51, 0x72057C2F)` | 0 | 0 normal_map, 2 normal_map_on, 3 normal_map_multiplier, 4 bump_map, 5 bump_map_on, 6 bump_map_multiplier, 1 map_channel, 7 flip_red, 8 flip_green, 9 swap_red_and_green |

A Standard material's map tables follow its shader's map channels (3ds Max 2020, zero-based; `getSubTexmapSlotName`
and the saved table agree on a probe scene with a map in each channel; standard_maps puts a named map into every
channel MaxDrop reads by the name 3ds Max gives it, on Blinn, Anisotropic, Multi-Layer, Oren-Nayar-Blinn, Translucent
and Strauss). Blinn, Phong, Metal: 0 ambient, 1 diffuse, 2 specular color, 3 specular level, 4
glossiness, 5 self-illumination, 6 opacity, 7 filter color, 8 bump, 9 reflection, 10 refraction, 11 displacement.
Anisotropic: 0 ambient, 1 diffuse, 2 specular color, 3 diffuse level, 4 specular level, 5 glossiness, 6 anisotropy,
7 orientation, 8 self-illumination, 9 opacity, 10 filter color, 11 bump, 12 reflection, 13 refraction, 14
displacement. Oren-Nayar-Blinn and Translucent Shader: 0 ambient, 1 diffuse, 2 specular color, 3 glossiness, 4
specular level, 5 self-illumination, 6 opacity, 7 filter color, 8 diffuse level, 9 diffuse roughness (Translucent:
translucent color), 10 bump, 11 reflection, 12 refraction, 13 displacement. Multi-Layer: 0 ambient, 1 diffuse, 2
diffuse level, 3 diffuse roughness, 4-8 specular color, level, glossiness, anisotropy, orientation of the first
layer, 9-13 of the second, 14 self-illumination, 15 opacity, 16 filter color, 17 bump, 18 reflection, 19 refraction,
20 displacement. Strauss: 0 color, 1 glossiness, 2 metalness, 3 opacity, 4 refraction filter, 5 bump, 6 reflection,
7 refraction, 8 displacement. MaxDrop reads each shader's own channels (`STD_SLOTS` in
`convert/materials/standard.py`; a shader without a rule with Blinn's); on Strauss the metalness map drives the
metallic input.

The tables (maps, mapEnables, mapAmounts) can keep the layout the material was created with (Blinn's: bump 0.3 at 8)
while 3ds Max answers its shader's: an amount not set after the shader switch, with or without a map (standard_maps
FixtureMapsUnsetAmounts, Anisotropic created as Blinn, maps set without touching their amounts: self-illumination at
8 stored 0.3, bump at 11 stored 1.0; 3ds Max answers 1.0 and 0.3), and a map set before the switch, with its switch
(FixtureMapsSwitchedAfter: a Blinn bump map moved by 3ds Max to Anisotropic's bump at 11, stored at 8, Anisotropic's
self-illumination). A channel read before the save (MAXScript `mapAmounts[i]`) is written back into the table, the
others stay as they were (3ds Max 2020). 3ds Max answers from the material's Texmaps object (class `(0x1200, 0)`,
superclass `0x1080`, the Standard material's reference 1), whose leaves sit directly in its chunk: `0x5100 +
channel` a channel's amount (`f32`) where it is not 1.0 (absent: 1.0), `0x5003` a `u32` mask of the switches (bit k
= channel k: the on switch, not the occupancy; a map switched off clears its bit, a channel switched on without a
map sets it), and its reference `2k + 1` the map of channel k (`2k`: a Bezier Float holding the amount). On every
channel of the six shaders with a map in each, the Texmaps object holds what 3ds Max answers; an empty channel's
amount can differ (an empty Multi-Layer bump, 17: 0.3 stored, 1.0 answered), which nothing uses. MaxDrop reads map,
switch and amount from the Texmaps object (`reader.materials.standard_maps`) and the tables only for a material
without a readable one (maxdrop-em3.148).

Diffuse Level (Anisotropic, Multi-Layer, Oren-Nayar-Blinn, Translucent Shader; a fraction, 1 = 100 %), measured
with Default Scanline renders of a plane lit head-on, gamma off, swatch (200, 100, 50): the pixel is linear in the
level on all four (50 % half, 200 % exactly double: the product is not clamped), Blinn has none; with
self-illumination the lit part is scaled and the self-lit part is the swatch as set (amount 100 % renders the swatch
at level 50 and 100); a diffuse map (amount 100 or 50) is scaled too. So the shader's diffuse is swatch times level
in the stored value, and MaxDrop applies the level before the swatch rule, which clamps to 0..1 (standard_shaders
FixtureMultiLayerLevel: green 200 at 150 % is white), the opposite order of CoronaLegacyMtl's levels and Physical's
base weight; the emission keeps the unscaled diffuse; a diffuse map is scaled too (the next paragraph). A missing or
animated diffuse, glossiness or specular level takes the shader's value
as created (3ds Max 2020): diffuse 149.94 grey (Blinn, Phong, Metal; MaxDrop 150) or 127.5 (the others, Strauss included);
glossiness 10 % (Blinn, Phong, Metal), Anisotropic 25, Multi-Layer 50, Oren-Nayar-Blinn 25, Translucent 30,
Strauss 20; specular level 5 % (Anisotropic, Multi-Layer), 0 the others (`SHADER_DEFAULTS`).

The Diffuse Level map (channels: Anisotropic 3, Multi-Layer 2, Oren-Nayar-Blinn and Translucent 8;
`StdSlots.diffuse_level`), measured the same way with flat Checker maps (swatch 100 60 30, maxdrop-em3.150), the same
numbers on the four shaders: a grey 128 map at amount 100 renders 0.502 of the level-100 pixel at level 50, 100 and
150 (it replaces the level), grey 255 1.0, grey 64 0.25, black 0; at amount 50 grey 128 at level 50 0.5006 and grey
255 at level 150 1.25; switched off, the level alone; a pure red, green or blue map 1/3, yellow 2/3 (the mean of its
channels). A flat diffuse map with it: grey 128 at level 50 renders 64; at amount 50 lerp(swatch, 128, 0.5) x 0.5,
and with the level map lerp(0.5, map, its amount) in place of 0.5. So the diffuse is lerp(swatch, diffuse map,
amount) x lerp(level, mean(level map), amount), on stored values with the gamma off, and the same product on linear
values with the gamma on (maxdrop-6n0.6.14, gamma 2.2, files in 2.2, the four shaders alike: a swatch and a Checker
grey as stored, 128 grey as a level map 0.502 of the level-100 pixel as with the gamma off; a 128 grey PNG level map
0.2192 (decoded: (128 / 255)^2.2 = 0.2195); a 64 grey PNG 0.0470 (0.0476); the 128 PNG at amount 50 and level 50 0.3594; a
(200, 100, 50) PNG level map 0.2470, the mean of its decoded channels; the 128 PNG as the diffuse map at level 50
0.1096 linear; the color PNG at 61 % with a 64 grey PNG level map at 62 % and level 40 0.0925 0.0307 0.0113 linear,
the product of lerp(swatch, decoded map, 0.61) and lerp(0.4, 0.0476, 0.62)): what MaxDrop draws with the gamma on,
the level as is and the level map a mask read linear.
MaxDrop scales the diffuse map by the level as the swatch rule makes it
(`MapRef.scale`, before the amount mixes it with the swatch times the level; gamma off: the sRGB curve, not clamped,
since Blender decodes the map: the decoded map times the decoded level is within 0.006 linear of the decoded product
for levels up to 100 %, where a plain x level is up to 0.29 too bright). With a Diffuse Level map the base color is
the diffuse at level 1 times the mean (a Tint of rows 1/3) of lerp(level, the map as a mask, its amount): decoded
with the gamma off as the level is, and mixed on decoded values, the approximation of the gamma-off mixes (the
slot amount's mix of a diffuse map with its swatch has it too): up to 0.29 linear off at a mid amount (level 0, a
white map at amount 0.55: 0.55 where the decoded mix is 0.26), none at amount 0 or 100. A grey
or constant level map at amount 100 gives the decoded level exactly (a constant mask is the decoded mean of its
swatch); a colored image is decoded per channel before the mean, so a saturated one is too bright with the gamma
off (pure red: 1/3, where the decoded mean is 0.09), as an image mask between two colors already is.

The maps of texmap_rules (block 0 each; `convert/texmaps/`):

| Class (ClassID) | Parameters |
|---|---|
| Bitmap `(0x240, 0)` | 6 apply (cropping / placement on), 9 monoOutput (1 alpha), 10 rgbOutput (1 alpha as gray), 11 alphaSource |
| Falloff `(0x6EC3730C, 0)` | 0 color1, 1 map1Amount, 2 map1, 3 map1On, 4 color2, 5 map2Amount, 6 map2, 7 map2On, 8 type (0 towards / away, 1 perpendicular / parallel, the default, 2 Fresnel, 3 shadow / light, 4 distance blend), 9 direction (0 viewing), 10 node, 11 mtlIOROverride, 12 ior, 13 extrapolateOn, 14 nearDistance, 15 farDistance (texmap_wrappers); its Output part; the MixCurve is a Curve Control reference, not in the block (below) |
| VRayDirt `(0x2F567899, 0x090D5EA4)` | 12 occluded_color, 13 unoccluded_color, 17 texmap_unoccluded_color, 18 its on, 19 its multiplier |
| VRayColor2Bump `(0x31E15D1D, 0x7D7E2810)` | 0 map, 1 height (world units), 2 bump delta scale |
| VRayColor `(0x58F82B74, 0x73B75D7F)` (vray_texmaps) | 9 color_mode (0 RGB, 1 temperature: V-Ray writes the temperature's color into color), 8 temperature, 0 / 1 / 2 red / green / blue (color again), 4 rgb_multiplier, 3 alpha, 5 color, 10 color_gamma (applied after the multiplier), 11 rgb_primaries; block 1 (6 gamma_correction, 7 gamma_value) is transient |
| Output `(0x2B0, 0)` | 0 map1, 1 map1Enabled, 2 output (its Output part) |
| RGB Tint `(0x224, 0)` | 0 red, 1 green, 2 blue, 3 map1, 4 map1Enabled |
| Mix `(0x230, 0)` | 0 mixAmount (fraction), 1 lower, 2 upper (fractions, the defaults 0.3 and 0.7), 3 useCurve, 4 color1, 5 color2, 6 map1, 7 map2, 8 mask, 9 / 10 / 11 their switches; Use Curve below |
| RGB Multiply `(0x290, 0)` | 0 color1, 1 color2, 2 map1, 3 map2, 4 / 5 their switches, 6 alphaFrom |
| Color Correction `(0x2D0, 0)` | 0 color, 1 map, 2 rewireMode (0 normal, 1 monochrome, 2 invert, 3 custom), 3..6 rewireR, G, B, A (0..2 R, G, B, 3 A, 4..7 their inverse, 8 monochrome, 9 one, 10 zero; modes 1 and 2 store (8, 8, 8, 3) and (4, 5, 6, 3): texmap_wrappers), 7 hueShift (degrees), 8 saturation (%), 9 tint, 10 tintStrength, 11 lightnessMode (1 advanced), 12 brightness, 13 contrast, 14 exposureMode, 15..17 enableR, G, B, 18 gainRGB (%), 22 gammaRGB |
| Composite `(0x280, 0)` | tables: 1 mapEnabled, 3 maskEnabled, 5 blendMode (0 normal, 1 average, 2 addition, 3 subtract, 4 darken, 5 multiply, 6 color burn, 7 linear burn, 8 lighten, 9 screen, 10 color dodge, 11 linear dodge, 12 spotlight, 13 spotlight blend, 14 overlay, 15 soft light, 16 hard light, 17 pin light, 18 hard mix, 19 difference, 20 exclusion, 21 hue, 22 saturation, 23 color, 24 value: measured with renderMap), 6 layerName, 8 opacity (%), 9 mapList, 10 mask; 0, 2 and 4 have no name and are empty tables, not saved. As a constructor keyword `name` is the layer names; assigned afterwards it is the map's name (texmap_wrappers names its three) |
| Normal Bump `(0x243E22C6, 0x63F6A014)` | 0 mult_spin, 1 bump_spin, 2 normal_map, 3 bump_map, 4 / 5 their switches, 6 method (0 tangent), 7 flipred, 8 flipgreen, 9 swap_rg |
| CoronaNormal `(0x2870CEAA, 0xCC18437C)` | 500 normalMap, 501 multiplier, 502 addGamma, 503 flipRed, 504 flipGreen, 505 swapRedGreen, 507 additionalBump, 508 additionalBumpStrength, 509 additionalBumpOn |
| Checker `(0x200, 0)` (pblock_animated, standard_shaders, standard_maps, vray_more) | 0 soften, 1 color1, 2 color2, 3 map1, 4 map2, 5 / 6 map1Enabled / map2Enabled, 7 coords (its UVGen, a Placement part as a Bitmap's) |

Checker (maxdrop-o53.1.4, calibrated by maxdrop-o53.3.9) is a Mix of its two sides (map k when set and on, else color k)
by a pattern leaf: 0.5 + 0.5 Sx Sy, S the square wave of each axis (+1 where floor(2x), floor(2y) is even) through a box
filter soften of a tile wide, (x, y) the UV its UVGen places, turned about the tile center and then tiled (`placed_uv`,
every UVGen's order: a Bitmap's, a VRayBitmap's and a Gradient's since maxdrop-o53.3.12). Measured on the procedurals
samples ("The procedural maps", below): 2 squares per tile and axis, color 2 on the square at the placed origin, the
order of tiling and angle, soften 0.3 at tiling 1; the offset's place (subtracted before the tiling) on the gradients
fixture's tiled Gradients, the same UVGen class, without an angle (maxdrop-em3.169). Not measured: the offset's place
relative to the W turn, the U / V angles, another soften (past 0.5 the ramps of two edges meet), a soften at another
tiling (drawn as soften of a placed tile), a soft Checker with the gamma on (blended on the linear colors); a soften under 0.001 is drawn as 0, one over 100 as 100
(a box of 100 periods: flat 0.5 either way). The pattern repeats whatever the UVGen's tile and mirror flags (a line when
they are off / on). With the gamma off a hard Checker's sides keep the input's kind (a 0 / 1 mask picks one side:
decoded before or after, the same); a soft one blends the stored values, in STORED under a Decode as the MASK_MIXES. In
a bump input the Mix of the sides' heights (black to white: the pattern itself), in a normal map's normal slot nothing
(a line). The builder draws it with Math nodes (one or two Mapping nodes, Separate XYZ, FLOOR, ADD, WRAP to 0..2; soft,
per axis WRAP to 0..2, PINGPONG of x + soften and x - soften, their difference, the product, MULTIPLY_ADD), which the
Blender tests' node evaluator reads.

| Class (ClassID) | Parameters |
|---|---|
| Noise `(0x234, 0)` (pblock_animated, standard_shaders, vray_more, vray_texmaps) | 0 color1, 1 color2, 2 map1, 3 map2, 4 / 5 map1Enabled / map2Enabled, 6 size (file units; 635 in the millimeter fixtures, whose scripts create the Noise without a size: 3ds Max's default, 25 inches), 7 phase, 8 levels, 9 thresholdLow, 10 thresholdHigh, 11 type (0 regular, 1 fractal, 2 turbulence), 12 coords (its XYZGen, a part), 13 output (its Output part) |
| XYZGen `(0x100, 0)`, superclass `0x0C30` (a Noise's or Cellular's coords) | old ParamBlock: 0 offset (Point3, file units), 1 tiling (Point3), 2 angle (Point3), 3 / 4 blur and blur offset (not read); its u32 leaves `0x0002` the coordinate source (0 Object XYZ, 1 explicit map channel, 2 vertex color, 3 World XYZ) and `0x0004` the map channel, read by `reader/materials.xyz_source` (decoded by maxdrop-o53.2.6, below; `0x0010` not known, not read) |
| Cellular `(0xC90017A5, 0x111940BB)` (procedurals) | 0 cellColor, 1 / 2 divColor1 / divColor2, 3 cellMap, 4 / 5 divMap1 / divMap2, 6 to 8 map1Enabled to map3Enabled (cellMap, divMap1, divMap2), 9 variation, 10 size (file units), 11 spread, 12 to 14 lowThresh, midThresh, highThresh, 15 type (0 circular, 1 chips), 16 fractal, 17 iteration, 18 roughness, 19 smooth, 20 adaptive (19 and 20 not read), 21 coords (its XYZGen, a part at reference 1), 22 output (its Output part, reference 2) |

Noise (maxdrop-o53.1.5) is a Mix of its two sides by a Noise leaf, approximated (counted as a procedural map drawn
with Blender's own pattern): a Noise Texture (fBm, not normalized, roughness 0.5, lacunarity 2) on Blender's object
coordinates p (meters) through a Mapping node, q = R(angle) (tiling * p + offset) / size (maxdrop-o53.3.3: the
order renderMap measured, below), the offset and size in meters (file units times the import's meters per unit),
the angle in radians (as a UVGen's old ParamBlock).
Measured by maxdrop-o53.3.10 ("The 3D procedural maps", below): q times 0.85 (`NOISE_SCALE`, Blender lattice units
per size), the value 0.5 + 0.5 x 0.6 S of the unnormalized sum S (`NOISE_GAIN`) for regular and fractal; turbulence
0.85 |S| (`TURBULENCE_GAIN`) at 0.55 per size (`TURBULENCE_SCALE`); Detail = levels - 1 for fractal and turbulence
(a level an octave), 0 for regular (3ds Max uses levels only for those two); the thresholds as a clamped Map Range
whose bounds are the S (or |S|) where that value reaches low and high (high at least 0.001 above low). Not
measured: levels other than 4, thresholds other than 0.3 / 0.7, phase as the 4D noise's W (3D at phase 0: another
function, so the spots change as soon as the phase leaves 0). The coordinate source
(maxdrop-o53.3.3): Object XYZ on Blender's object coordinates (Texture Coordinate > Object), which hold the pivot
offset the build bakes into the mesh (3ds Max's Object XYZ may not: with an offset rotation or scale and a tiling
not the same on every axis the pattern may turn); World XYZ on Geometry > Position (Texture Coordinate has no world
output), world space in meters, the import's Scale included as for the objects; an explicit map channel on that
channel's UV (Texture Coordinate > UV for channel 1, a UV Map node for another), its size and offset in UV units as
stored (not times meters). Without the leaf Object XYZ (3ds Max's default); vertex color, another value or a channel
outside 1..99 drawn on Object XYZ or UV channel 1, a line. Which point Object XYZ and World XYZ take on a mesh is
not measured (renderMap has no node). With the gamma off it is computed on the stored values, as a
Falloff (MASK_MIXES; not measured); its Output part an Adjust. In a bump input with black and white sides the leaf
itself, in a normal map's normal slot nothing (a line). Blender's noise is another function than 3ds Max's: only
the scale, the octaves and the contrast can match.

Cellular (maxdrop-o53.3.3) is Mix(Mix(cell, division 1) by Remap(u, low to mid), division 2) by Remap(u, mid to
high), each side its map when used, else its color (3ds Max's defaults white, grey 0.5, white), approximated and
counted as Noise; u a Cellular leaf: a Voronoi Texture (3D, Euclidean, Scale 1, randomness 1) on its
coordinate source as Noise's (the same sources, units and q = R(angle) (tiling * p + offset) / size), then a
Math POWER and a MULTIPLY_ADD: circular u = 0.47 F1^2 / spread, chips u = 1 - 1.4 d^0.6 / spread, d the distance to
the edge (maxdrop-o53.3.10, below); fractal on: Detail =
iteration - 1 (0..15), roughness 0.5, lacunarity 2, Normalize on (the octaves' sum brought back to one octave's
range), else Detail 0 and Normalize off: Normalize also rescales a single octave (F1 divided by sqrt 3, the edge
distance unchanged; at Detail 2 F1 0.3299 and the edge distance 1.6 times the raw sum: a geometry-nodes probe of the
same node on 4.2.23, 4.5.16 and 5.2.0). Blender 5.2's Voronoi places its points otherwise than 4.2's and 4.5's (the
same probe: other distances at the same points), so the cells differ between versions; only statistics can match.
The Remaps are Float Curves, flat past their ends: the cell color up to lowThresh, division 1 at midThresh, division
2 from highThresh (each clamped to 0..1, then mid and high pushed to at least 0.001 above the one before, past 1 if
need be). Measured by maxdrop-o53.3.10 against the procedurals samples (below): 1.3 Blender cells per size
(`CELL_SCALE`), the powers and gains above (circular on the squared F1: a linear one is too narrow a spread of
grays), the ramp's order at thresholds 0 / 0.5 / 1, chips at 3 iterations. Not measured: other thresholds, a
circular fractal, chips without fractal, other iterations, and the default size of 5 inches (0.127 m) a size that
cannot be read takes (assumed in inches as Noise's 25). The samples say: chips holds the cell color (its 0.706 gray)
over the upper deciles, divisions narrow at the edges; circular has no such plateau (its grays 0.40 to 0.70, between
division 1 and the cell color). A spread not above 0: 0.5 (3ds Max's default); type outside 0 / 1: circular;
variation and, with fractal, roughness not 0: not converted; each a line. Bump smoothing and adaptive are not read.
With the gamma off it is computed on the stored values (MASK_MIXES); its Output part an Adjust; in a normal map's
normal slot nothing (a line).

Empty wrappers, measured (maxdrop-em3.76; 3ds Max 2020, gamma off, renderMap and V-Ray 5.2 renders with linear
color mapping, a plane under an orthographic camera). An Output or RGB Tint with map1 unset or map1Enabled off renders
exactly as the same map over an opaque white map: white through its Output part (level 0.8, offset 0.1, amount 0.5
gave the same pixel as over white) or its tint ((128, 0, 0), (0, 64, 0), (0, 0, 32) gave 0.502, 0.251, 0.125). A
VRayColor2Bump without a map renders (0.5, 0.5, 1), opaque, in a color slot (over a white map: white); it has no map
switch. On an opacity input V-Ray takes the mean (1, 0.293, 0.667). In a VRayMtl bump slot each one is flat; inside
a VRayNormalMap's normal slot the white of an empty Output or RGB Tint tilts the normal as a white map does, the
VRayColor2Bump's color is flat. Corona and the gamma on: below, after the 0.293 note. MAXScript
`copy` of an Output map loses map1Enabled (the copy renders its map).
The 0.293 is the mean of the tint rows as stored (128 / 255, 64 / 255, 32 / 255), not decoded by the gamma-off
swatch rule (0.094): in a data, bump or normal input MaxDrop takes a wrapper's rows and a swatch below a wrapper
that works on color (RGB Tint, an Output part, Color Correction) as stored, keeps its three channels, and takes the
mean at the float input (maxdrop-em3.128); a constant color in a normal map's normal slot is drawn as that color.
That a colored constant keeps its color below the wrapper, Color Correction, and the rows in a normal input
follow the same rule by assumption, not by measurement.
The same cases with the gamma on and in Corona (maxdrop-em3.127; 3ds Max 2020, V-Ray 5.2 and Corona 12 with tone
mapping off, each with the gamma off and on, a VRayLightMtl / CoronaLightMtl texmap and the opacity of a
self-illuminated VRayMtl / CoronaLegacyMtl, black background): V-Ray with the gamma on renders every case as with it
off (white, 0.725 for the Output part above, 0.502 / 0.251 / 0.125 for the tint, (0.5, 0.5, 1) for VRayColor2Bump,
0.293 and 0.667 on opacity), so (0.5, 0.5, 1) is the swatch as stored in both modes. Corona renders the same for an
unset Output or RGB Tint, an RGB Tint switched off and an unset VRayColor2Bump, but an Output with map1Enabled off
renders its map1 through its Output part (a red (200, 50, 50) map: 0.784, 0.196, 0.196 with an Output part that
changes nothing, 0.682, 0.564, 0.564 with the one above; opacity 0.392 and 0.207); the file stores the switch off. MaxDrop ignores an Output's map1Enabled when the scene's renderer (Renderer ClassIDA / B of the summary stream)
is Corona's, `(0x62A85DCC, 0x523C3604)` (Corona 12); measured with Corona's own materials, assumed for others.
Corona's opacity with few passes is noisy (up to 0.006 at 4 passes, the mean at 64).
Other materials and maps under Corona (maxdrop-6n0.6.23; Corona 12, gamma off, 32 passes, the furnace 64): in a Standard
diffuse slot (white furnace, no light, specular level 0) an Output switched off over the red Checker renders its
map too, 0.784, 0.196, 0.196, as switched on and as the Checker directly (a white Standard reads 1.0), and in a
CoronaPhysicalMtl base slot the same (0.745, 0.191, 0.194 in all three). A VRayMtl does not render under Corona 12
(white diffuse: 1.0, 0.125, 0.125; the Checker in it 1.0, 0.201, 0.201), so an Output in it cannot be read: the
scene-wide rule stands. The map switches of Mix (map1, map2, mask), RGB Multiply (map1, map2), Composite (a
layer and a layer mask) and Falloff (map1, map2), off and on over the red Checker beside green and blue own
colors in a CoronaLightMtl / VRayLightMtl texmap: Corona renders each exactly as V-Ray 5.2 (off: the own color, or
the amount for a mask). Color Correction has no map switch. A VRayDirt renders white in Corona 12 with its
unoccluded map on or off (V-Ray: the map, or the unoccluded color), so MaxDrop draws a VRayDirt white in a Corona
scene (measured in a light material's texmap; other slots, a normal map's normal slot among them, assumed).
The renderer ClassID of another Corona version: none at hand; the 371 local `.max` files name one Corona
renderer, Corona 12's. V-Ray keeps one renderer ClassID, `(0x73BAB286, 0x77F8FD0C)`, from a 3.60 save (3ds Max
2015) to 5.2: assumed for Corona.
A wrapper as a mask in a color graph, measured (maxdrop-6n0.6.2; 3ds Max 2020, V-Ray 5.2 with linear color mapping,
GI and default lights off, a VRayLightMtl texmap Mix black -> white at amount 0 whose mask is the map, V-Ray's
internal value): a VRayColor (200, 100, 50) gives 0.4575; an RGB Tint of rows (128, 0, 0), (0, 64, 0), (0, 0, 32)
over it 0.1722, the empty Tint 0.2928; an Output of RGB level 0.5 over it 0.2287, the empty Output 0.5; the Tint
over a 128 grey PNG 0.1470 with the gamma off and 0.0643 with it on, an Output of 0.5 over a (200, 100, 50) PNG
0.2287 and 0.1235. Every constant row is the same with the gamma on and off. So a mask below a Tint or an Output is
the mean of the wrapper's output on the values V-Ray holds (swatches and the Tint's rows as stored, an image by the
scene's input rule), which a gamma-off scene shows decoded: MaxDrop converts the wrapper's map as a color with the
gamma on and as stored with it off, and there takes the mean first and decodes it after (a Tint over a constant
folded exactly; otherwise a power of 2.2, within 0.005 of V-Ray on these planes). A Color Correction's saturation of
-50 over the VRayColor gives 0.4739, over the PNG 0.4739 off and 0.2770 on: not Blender's HSV saturation, so a
Color Correction directly as a mask keeps its input's mean (a grey). The same rule is assumed for Corona, a Corona
layer mask and a Diffuse Level map (not measured). With the gamma off a colored PNG as the mask itself gives
the decoded mean (0.4575 shown as 0.1768), where MaxDrop drew the mean of the decoded channels (0.2456), and an RGB
Tint on a color input renders the tint of the stored color, decoded ((0.638, 0.384, 0.350) shown as (0.365, 0.122,
0.100); MaxDrop draws (0.334, 0.057, 0.048)): the Tint left as it is.
Since maxdrop-6n0.6.36 an image read as stored (a Bitmap, a VRayBitmap From 3ds Max) as a gamma-off mask is that
image as Non-Color, the mean of its channels, then the sRGB curve in Math nodes (exact; a grey as before): the PNG
mask renders 0.1768 in Blender 5.2 (EEVEE, the 6n0.6.2 probe), and the Color Correction of saturation -50 over it
0.1768 where V-Ray gives 0.1906 (was 0.4119); every other row of the probe unchanged. Assumed, not measured: the
same for such an image anywhere in a mask graph (below an RGB Multiply, a Falloff, a Color Correction), a Corona
layer mask and a Diffuse Level map, as a swatch there is the rule of its mean; a Color Correction that rewires
channels in a gamma-off mask picks them from the stored color, the mean decoded after it, as an RGB Tint.
Since maxdrop-6n0.6.18 (measured there) a Color Correction in a mask, rewired or not, takes the color V-Ray holds (the
color with the gamma on, STORED with it off), its saturation drawn in HSL, and the mask is the mean after it, decoded
with the gamma off through the exact sRGB curve (Decode mean, as an RGB Tint's and an Output's now; they were a power
of 2.2): no longer its input's grey. A Mix, Composite, CoronaMix or Falloff in a gamma-off mask is computed on the
stored values too, an image below it read as stored.
At a gamma-off color root a Mix of two colors, a Composite and a CoronaMix take their masks as stored (em3.158):
unchanged.
Color Correction's saturation and hue, measured on V-Ray 5.2 (maxdrop-6n0.6.38; VRayLightMtl planes, gamma on, the
internal values): six VRayColors ((200, 100, 50), (230, 128, 26), (40, 80, 200), 128 grey, (250, 20, 120), (20, 200,
120)) and a (200, 100, 50) PNG, saturation -100 / -50 / +50 / +100 %, hue 30 / 120 and hue 30 with saturation +50.
Every channel is lerp(L, c, 1 + saturation), L = (max + min) / 2 (HSL), after the hue shift (HSV's rotation, which
keeps max and min, so the order does not matter), and a channel below 0 is 0, while above 1 it is kept: (200, 100,
50) at +100 % gives 1.078 0.294 0 (the light at multiplier 0.5 renders 0.539; getPixels reads any value above 1 as 1,
a VRayColor 0.6 at multiplier 2 included), and an Output offset of +0.2 over it gives 0.2 on blue (a Mix and an Output
keep a negative input: an offset of -0.5 over 0.2 mixed 50 % with white gives 0.35). The PNG is decoded first (2.2).
The builder's HSL step (maxdrop-6n0.6.18) renders every row within 0.0005 of V-Ray (EEVEE 5.2) where no channel leaves
0..1; with a saturation above 0 % it now ends in a Vector Math MAXIMUM of 0, so a channel that would fall below 0 is 0
in the graph as in 3ds Max (an emission showed a negative channel as 0 already). The hue is the Hue / Saturation /
Value node's (equal on every row).

### The Falloff mix curve

A Falloff references a Custom Curve Control `(0x14585773, 0x483A7DCF)`, superclass `0x100`, DLL
`curvecontrol.dlu` (slot 6 in the fixtures; MaxDrop finds it by its ClassID). Its reference 0 is its curve
`(0x5F2D3A0A, 0x4BE75269)`, superclass `0x100`, nameless in the class directory (falloff_curve; maxdrop-em3.84):

| Chunk | Content |
|---|---|
| `0x1000` | `u32` the point count (2 for the default curve); the head of the curve's `0x2035` is the same number |
| `0x1030` | one per point, in x order: a container holding `0x1000`, 28 bytes: `f32` x, y of the point, x, y of its in handle, x, y of its out handle (each handle as a position: the point plus the offset MAXScript and the SDK give), `u32` flags (seen: `0x102` the first point, `0x100` the last, `2` and `4` for points set as Bezier and corner) |
| `0x1020`, `0x1040` | not decoded (a `u32` 0; 28 bytes, the same in every falloff_curve curve) |

The same layout in files saved in older formats is under [Open](#open) (the Falloff mix curve in other formats).

The default curve is (0, 0) to (1, 1), its handles on its points: linear. How 3ds Max 2020 evaluates it
(`ICurve.GetValue` through .NET, matched to 1e-6; falloff_curve's `.curves.jsonl`): segment i is the cubic Bezier
of point i, its out handle, the in handle of point i + 1 and point i + 1, taken at its x. The flags do not change
it (0, 1, 2, 3, 4, 8 and 16 give the same values). A point whose y is outside 0..1 is evaluated at the nearest
bound, its handles moved with it (also after the file is loaded again); between the points the curve is not
clamped (a handle took it to 1.195). The Falloff renders lerp(color 1, color 2, curve(ratio)), not clamped either
(Scanline: 152.8 where color 2 is 128 and the curve 1.195), for Perpendicular / Parallel, Towards / Away and Fresnel
alike (within 8-bit rounding of the renders without the curve put through it). MAXScript reaches the control only
as `mixCurve.Curve_1` without its points; the fixture's script sets them through the .NET `ICurve` (`Insert`,
`SetPoint`; `GetPoint`'s point fails to cast in 3ds Max 2020, its handles and flags read).

Two points at one x (falloff_curve's FixtureCurveJump, maxdrop-em3.129): `ICurve.Insert` keeps both, in the order
inserted, also after the file is saved and loaded again, and `0x1030` stores them in that order. `GetValue`
gives the first point's y at that x itself and the second's just past it: a vertical jump (corner points from 0.8
to 0.3 at x = 32.5 / 64: 0.79998 at 0.5078, 0.300011 at 0.50782). MaxDrop draws it as two Float Curve points at one x,
kept in that order (Blender's table of 256 steps over 0..1 draws the jump across one step).

A Mix's Use Curve has no curve control: renderMap of a Mix of black and white gives, by the mix amount and by a mask
alike, 0 below lower, 1 from upper on and smoothstep of (x - lower) / (upper - lower) between (lower 0.3, upper 0.7:
0.04295 at 0.35, 0.15624 at 0.4); with lower at or above upper it is a step at lower.

The Corona classes of corona_physical, corona_legacy, corona_maps, corona_layered, corona_light, corona_more,
corona_mix_ops, corona_mix_blends and corona_classes (3ds Max 2020 + Corona 12, DLL `coronamaxutils2020.dlt`; block 0 each). CoronaPhysicalMtl's class-directory name starts with a
carriage return (`"\rCoronaPhysicalMtl"`); MAXScript's `CoronaMtl` is CoronaLegacyMtl. Corona names its obsolete
parameters `removedParam`: they are not saved. A Corona map amount is a fraction (CoronaPhysicalMtl's base and
roughness amounts and CoronaLayeredMtl's amounts are percent in MAXScript: 75.0 there is 0.75 here). One older scene
(Corona's 2015-era DLL `coronamaxutils2015.dlt`) has the same ClassIDs and the same parameter ids for
CoronaLegacyMtl, CoronaBitmap and CoronaNormal.

| Class (ClassID) | Parameters |
|---|---|
| CoronaPhysicalMtl `(0x6912AB89, 0x87151720)` | 101 baseColor, 102 baseLevel, 103 / 104 / 105 baseTexmap (on, amount), 111 metalnessMode (1 metal), 121 opacityColor, 122 opacityLevel, 123 / 124 / 125 opacity map, 131 baseRoughness, 132 / 133 / 134 its map, 171 baseIor, 191 refractionAmount, 192 / 193 / 194 its map, 203 useThinMode, 211 clearcoatAmount, 221 clearcoatIor, 231 clearcoatRoughness, 331 selfIllumColor, 332 selfIllumLevel, 333 / 334 / 335 its map, 351 / 352 / 353 baseBumpTexmap, 381 thinAbsorptionColor, 391 clearcoatAbsorptionColor, 411 / 412 metalnessTexmap (on; no amount), 421 roughnessMode (0 roughness, 1 glossiness), 461 iorMode (0 IOR, 1 171 and 221 hold a specular level, F0 = 0.08 x level); 161 edgeColor (default 0.75 grey), 241 sheenAmount, 245 sheenColor, 251 sheenRoughness (each with its map, switch and amount at + 1, + 2, + 3), 261 volumetricAbsorptionColor, 271 volumetricScatteringColor, 281 attenuationDistance (world units; 0 off), 291 sssAmount, 301 sssRadius (world units), 311 sssScatterColor (maps at + 1 .. + 3), 371 translucencyFraction, 375 translucencyColor, 451 useComplexIor, 452-454 complexIorN R, G, B, 455-457 complexIorK R, G, B |
| CoronaLegacyMtl `(0x70BE6506, 0x448931DD)` | colors 101 diffuse, 102 reflect, 103 refract, 105 opacity, 107 selfIllum; levels 121, 122, 123, 127, 128; maps 141 diffuse, 142 reflect, 143 reflectGlossiness, 144 refract, 146 opacity, 147 bump, 158 selfIllum, each switched on by its id + 20, amounts 290, 291, 292, 293, 295, 296, 303; 180 reflectGlossiness, 182 fresnelIor, 183 ior, 210 thin, 402 pbrMode; 106 colorTranslucency, 126 levelTranslucency (map 148, switch 168, amount 297), 188 absorptionDistance (world units), 190 absorptionColor, 410 levelSss, 411 sssRadius (world units), 412 sssScatterColor, 414 / 417 / 421 SSS amount map |
| CoronaLayeredMtl `(0x65486584, 0x8425554E)` | 1000 baseMtl, 1001 layers (table of 10), 1002 amounts, 1003 mixmaps (masks), 1004 layersOn, 1005 masksOn, 1006 maskAmounts (percent in MAXScript); getSubMtl answers the base, then the layers |
| CoronaSkinMtl `(0xBEC41C73, 0x44CFDE95)` | 101 skinColor, 102 skinLevel, 103 sssAmount, 104 sssRadiusScale, 105 / 106 / 107 sss1 color, radius (world units), weight, 108-110 sss2, 111-113 sss3, 114 reflection1Color, 115 reflection1Level, 116 reflection1Glossiness, 117 reflection1Ior, 118-121 the second reflection, 122 opacityColor, 123 opacityLevel; maps 124-144 (skin color 124 ... bump 144), each switched on by its id + 21, amounts at its id + 42 |
| CoronaHairMtl `(0x22C05DD6, 0xCA41F546)` | 101 colorTint, 102 colorDiffuse (black), 103 colorOpacity, 104 / 105 / 106 their levels, 107 ior, 108 glossiness, 109 softness, 110 colorlessGlossiness, 111 highlightShift; maps 112-120 (tint, diffuse, opacity, ior, glossiness, softness, colorless glossiness, highlight shift, bump), each switched on by its id + 9, amounts at its id + 18 (fractions; MAXScript shows percent but for bump); 141 melanin, 142 pheomelanin, 143 randomizeMelanin, maps 144 / 145 (switches 146 / 147, amounts 148 / 149); 150 colorlessSpecular, 151 coloredSpecular, 152 transmission (maps 153-155, switches 156-158, amounts 159-161); 162 glintStrength (163 / 164 / 165); 166 giSimplification |
| CoronaVolumeMtl `(0x39874782, 0x378CDE97)` | 101 absorptionDist (world units; 0 off), 102 absorptionColor, 201 emissionDist, 202 emissionColor, 203 scatteringColor, 204 scatteringDirectionality, 205 / 207 scattering map (on), 206 / 208 absorption map (on), 209 singleBounce, 210 / 211 emission map (on), 212 mappingMode, 213 stepSize, 214 allowMixing, 215 alphaMode |
| CoronaPhysicalMtl and CoronaLegacyMtl media (maxdrop-em3.163) | CoronaPhysicalMtl: 262 / 263 volumetricAbsorptionTexmap (on), 264 its amount, 272 / 273 volumetricScatteringTexmap (on), 274 its amount, 282 scatterDirectionality, 283 scatterSingleBounce. CoronaLegacyMtl: 215 scatterColor, 216 scatterDirectionality, 305 / 306 / 307 absorption map (on, amount), 308 / 309 / 310 scatter map (on, amount), 315 singleBounceOnly, 427 mediaMode (1 volumetric, the default) |
| CoronaShadowCatcherMtl `(0x398ACEAD, 0xACDC3625)` | 301 backplateColor, 302 / 360 backplateTexmap (on), 303 alphaMode, 304 shadowAmount, 306 reflectLevel, 307 colorReflect, 308 reflectIor, 309 reflectGlossiness, 310 projectionMode, 311 preserveAspectRatio, 312 useEnviroOffscreen, 313 offscreenColor, 350 / 361 offscreen map, 351 / 362 Fresnel IOR map, 352 / 363 glossiness map, 353 / 364 bump (355 bumpAmount), 354 / 365 reflection color map, 356 projectReflectionMaps, 357 legacyReflect, 358 legacyEnable |
| CoronaScannedMtl `(0x766665AA, 0x448ADEBB)` | 0 filename (the `.ctf` file), 1 twoSided, 7 tilingFactor, 10-19 filter and paint colors, 20 gamma, 21 saturation, 40-48 clear coat, 64 alphaMode; its uvgen a nameless part at slot 1 |
| CoronaSlicerMtl `(0x90ACB313, 0x394847CD)` | 500 capMaterial, 501 capMtlOn, 502 createCaps, 503 excludeList (node table), 504 excludeListIncludeMode |
| CoronaRaySwitchMtl `(0x6816116A, 0xABE651DE)` | 1600 giMtl, 1601 reflectMtl, 1602 refractMtl, 1603 directMtl, 1610-1613 their switches; Corona 12 renders nothing to the camera (alpha 0) for a directMtl empty or switched off, whatever giMtl holds (maxdrop-6n0.6.4) |
| CoronaSelectMtl `(0xC74E9F94, 0xC319F213)` | 311 mtlCount, 312 materials (table), 313 selected (zero-based: its default is 0) |
| CoronaLightMtl `(0x53B7717A, 0x500D5093)` | 110 intensity, 111 texmap, 112 texmapOn, 113 color, 150 opacityTexmap, 151 opacityTexmapOn, 168 twosidedEmission |
| CoronaBitmap `(0xABBA5784, 0x65484244)` | 101 filename (asset), 103 uvwChannel, 105 uvwScale, 106 uvwOffset (point3), 107 filteringBlur, 108 / 109 tilingU / V (0 none, 1 repeat, 2 mirror), 114 realWorldScale ([on](#real-world-scale-measured), 105 is a size), 117 monoChannelOutput, 118 rgbChannelOutput (1 alpha as gray), 119 clippingOn, 120 clippingMode (0 crop, 1 place), 121-124 clipping u, v, width, height, 125 gamma (-1 automatic), 129 wAngle (radians), 130 uAngle (the U offset times 2 pi, kept in step by Corona); its Output part at slot 1 |
| CoronaColor `(0x68426DCA, 0x372362D4)` | 50 method (0 color, 1 HDR color, 2 temperature, 3 hex), 51 temperature (K), 52 color, 56 alpha, 57 multiplier, 58 colorHdr, 59 hexColor |
| CoronaMix `(0x6847286F, 0x3FFFAAB4)` | 200 mixOperation (0 add, 1 subtract, 2 multiply, 3 divide, 4 minimum, 5 maximum, 6 mix, 7 gamma, 8 difference, 9 screen, 10 overlay, 11 color dodge, 12 color burn, 13 linear burn, 14 linear light, 15 soft light, 16 hard light, 17 vivid light, 18 pin light, 19 hard mix, 20 exclusion: Corona's Mix Operation list), 201 mixAmount, 202 / 203 multiplierTop / Bottom, 204 / 205 offsetTop / Bottom, 206 / 207 texmapTop / Bottom, 208 / 209 colorTop / Bottom, 210 texmapMix, 211 / 212 / 213 switches of the mix, top and bottom maps, 214 mixInSRgb |

What the Corona maps do was measured with `renderMap` in 3ds Max 2020: a CoronaBitmap's UVW scale, offset and W
angle place the image exactly as a Bitmap's tiling, offset and W angle; CoronaMix gives mix(bottom, operation(bottom,
top), amount), the mix map replacing the amount when it is on (the operation numbers above come from that), the mix
always linear. Subtract is bottom - top floored at 0, divide bottom / top, difference |bottom - top|. With mixInSRgb
on (the default) the operation runs on each layer raised to 1 / 2.2 and its result is raised to 2.2 (top 50, bottom
40 of 255: add 206.1, off 90.0; the sRGB curve would give 207.2); multiply, divide, min and max come out the same
either way; results are not clamped (an add's 2.14 shows through a 0.25 mask). Each layer is its map or color times
its multiplier, plus its offset times -0.1 (offset 1.0 lowers it by 25.5 of 255, -1.0 raises it; the multiplier
first). Operations 7 and 9-20 (maxdrop-em3.117, CoronaColor HDR layers read through (v + 4) x 0.05, so -4 to 16
show), a the bottom and b the top per channel: gamma a^(1 / b) (in sRGB mode b^(1 / 2.2), the 2.2s of a cancel; no
number at b = 0), screen 1 - (1 - a)(1 - b), overlay 2ab for a below 0.5 else 1 - 2(1 - a)(1 - b), hard light the
overlay with a and b swapped, color dodge a / (1 - b) at most 1 (1 at b = 1; a top above 1 gives a negative), color
burn 1 - (1 - a) / b at least 0 (0 at b = 0; not clamped above), linear burn a + b - 1 at least 0, linear light
a + 2b - 1, exclusion a + b - 2ab, none of them clamped otherwise; soft light is Photoshop's (not Blender's Pegtop
form), vivid light, pin light and hard mix have no Mix node type. In sRGB mode Corona raises the magnitude of a
result to 2.2 (linear light of black over black gives 0.998, |-1|^2.2) and takes the magnitude of a negative layer
(an add of -0.1 and 0.5 gives 1.186), and renders 1 as about 0.998. The amount lerp is linear in both modes for
these operations too. CoronaColor's temperature is Corona's own linear color, the
brightest channel 1 (`texmaps.CORONA_KELVIN`, 24 points from 1000 K to 40000 K; 3000 K = (255, 121.6, 39.2));
colorSpace (61) changed nothing for a color, a hex value or a temperature.

MaxDrop draws a CoronaMix in sRGB mode with a Vector Math ABSOLUTE before each map layer's Gamma node of 1 / 2.2 (a
constant layer's magnitude folded), and color dodge, color burn and exclusion with Vector Math nodes in the forms
above (maxdrop-em3.161): Blender's Mix types for them clamp to 0..1 (exclusion floored at 0) and its Dodge leaves a
bottom of 0 at 0 under a top of 1. Vector Math's Divide gives 0 for a divisor of 0, so burn is max(0, nz - (1 - a) / b)
and dodge 1 - max(0, nz - a / (1 - b)), nz = ceil(min(|divisor|, 1)), 0 for a divisor of 0. Checked by a Cycles
emission bake against `texmaps.blend_value` (every operation, both modes, layers -0.5 to 3, exactly 0 and 1 too).
The gamma operation over a bottom map draws a ColorCorrect gamma; in sRGB mode with a Vector Math ABSOLUTE before
its Gamma node (`ColorCorrect.magnitude`), as Corona raises a negative bottom map's magnitude too (maxdrop-6n0.6.40,
renderMap: a flat 64 / 128 / 192 CoronaBitmap under a 128 top swatch gives 0.015595, 0.125628, 0.425696, gamma on
and off alike, and the same with multiplierBottom -1; the exponent 0.7310 is the top as stored, (128 / 255)^(1 /
2.2), pinned by the fixture box FixtureCoronaMixGammaGrey). In linear mode a negative bottom gives no number in
Corona (NaN, shown 0); MaxDrop leaves it negative.
A Mix node's color input clamps its own value at 0: a constant layer below 0 goes in through a Combine XYZ node.
So does every Mix node's (maxdrop-6n0.6.26: Mix maps, CoronaMix mix and multiply, RGB Multiply, Composite layers) and
an RGB node standing for a constant (`_Tree.socket`); a Cycles emission bake of a Mix (0.5) and a Multiply of a white
image with a constant side of -0.5 gives 0.25 and -0.5 (was 0.5 and 0, the constant taken as 0). The other users
of that stand-in (Color Correction, an Output or RGB Tint over a constant, a normal map's constant color) now get
the negative value too, where they got 0: not measured against a renderer.

Corona 12 renders (maxdrop-em3.115): `3dsmaxbatch`, CoronaRenderer with tone mapping off (`colorMap_enabled`) and a
pass and a time limit, read with `getPixels ... linear:true` (a CoronaLightMtl patch at 0.5 / 1.0 reads 0.49999 /
1.0, a white diffuse plane under a white background 0.99999):

- CoronaLayeredMtl over a black base, the layer self-illuminated white: amount 0.6 with a constant mask 0.25 at mask
  amount 0.5 gives 0.375, amount x lerp(1, mask, mask amount) (lerp(amount, mask, mask amount) would be 0.425); amount
  0.4, mask 0.75, mask amount 0.5: 0.35; mask amount 0 or masksOn off: the amount. The mask takes the value the same
  map gives as a self-illumination color in both gamma modes (gamma off: a CoronaColor swatch 64 0.251, a Bitmap of a
  128 grey PNG 0.502; gamma on: swatch 128 0.502, the Bitmap 0.2195; a CoronaBitmap of it 0.2195 in both).
- A CoronaLegacyMtl and a CoronaPhysicalMtl opacity color 128 grey, gamma on: alpha 0.502, the swatch as stored.
- CoronaPhysicalMtl iorMode (461): 0, the IOR parameters (171 baseIor, 221 clearcoatIor) are IORs; 1, they hold a
  specular level, F0 = 0.08 x level (0.5 is F0 0.04, IOR 1.5), and the file stores the level (MAXScript's setter
  converts both on a mode change: set the mode before the values); 2 renders as an IOR (not a mode the UI offers).
  No base IOR reflects more than F0 0.25 (IOR 3: an IOR of 4 or 10 and a specular of 4 all give 0.25), and an IOR
  below 1 reflects as its reciprocal (0.5 as 2); MaxDrop takes the base IOR of a material that does not refract so
  (maxdrop-6n0.6.22) and keeps a refracting one's (clamped to 1..100, named outside 1..3: its refraction through such
  an IOR was not measured), the clearcoat IOR as it is. The renderer's `defautIorMode` (Corona's spelling) only picks
  a new material's mode.
- CoronaPhysicalMtl edgeColor (161) on a metal (spheres under a white background, roughness 0, read along a row):
  per channel, a white edge brightens the grazing reflection above Schlick's and a black one darkens it (base 230 /
  153 / 77 at 82 degrees: Schlick 0.947 / 0.785 / 0.625; edge black 0.741 / 0.513 / 0.521, the default 0.75 0.938 /
  0.838 / 0.756, white 0.981 / 0.912 / 0.816). The default is close to Schlick (rms 0.006 / 0.016 / 0.05). No model
  fits every sphere: Blender's F82 tint (best tint 0.98 to 1.32 for the default edge, 0.64 to 0.82 for black, above
  1 for white), Gulbrandsen's edge tint with the edge color as g, a conductor of free n and k (rms up to 0.04): not
  converted, a named issue.
- Translucency: a CoronaPhysicalMtl plane lit from below lets nothing through without thin mode (fraction 0.5 and
  1.0: 0), 0.48 and 0.96 in thin mode; a CoronaLegacyMtl's (levelTranslucency) works without thin: 0.49 and 0.99, a
  diffuse transmission of the fraction. Blender's Principled BSDF has none, and a Translucent BSDF under a Mix Shader
  would scale the specular and coat by the fraction too: not converted, a named issue (CoronaPhysicalMtl: in thin
  mode only).
- CoronaLegacyMtl pbrMode (402) off: a mirror plane (Fresnel IOR 999) under a small emitter seen only in reflections,
  the radial profile of its highlight matched against a PBR-mode sweep (glossiness step 0.025, 0.01 above 0.9). The
  PBR-off glossiness 0, 0.05 ... 1 renders as the PBR-mode roughness 0.618, 0.617, 0.612, 0.600, 0.5745, 0.525,
  0.4555, 0.386, 0.324, 0.272, 0.2295, 0.1945, 0.165, 0.140, 0.1185, 0.099, 0.082, 0.0665, 0.051, 0.035, 0
  (`materials.CORONA_LEGACY_GLOSS`). From 0.35 up the profiles agree (log rms 0.005 to 0.02, 0.038 at 0.85); below
  0.3 no PBR-mode glossiness gives the same lobe (log rms 0.05 at 0.3, 0.24 at 0): the closest one.

Corona 12 media (maxdrop-em3.163; `3dsmaxbatch`, tone mapping off, the gamma off, read with `getPixels ... linear:true`,
the swatch's 0-255 value / 255 rendered as the linear color: MaxDrop decodes a gamma-off swatch from sRGB as every
other color, so the numbers below are in the renderer's space). Boxes 30 x 30 x h world units over a CoronaLightMtl
plane of intensity 1 in a black environment, an orthographic camera looking down through them, and in a white
furnace:

- Absorption (CoronaVolumeMtl, and CoronaPhysicalMtl and CoronaLegacyMtl refracting at IOR 1: the same numbers):
  the transmission is the absorption color at the distance and color^(h / distance) for a grey at every thickness
  (128 grey at distance 10, h 1 / 2.5 / 5 / 7.5 / 10 / 15 / 20 / 30 / 40: 0.93339, 0.84172, 0.70849, 0.59634, 0.50195,
  0.35563, 0.25196, 0.12647, 0.06348; distance 20 at h 20 and 40 as distance 10 at 10 and 20; stepSize 0.1 the
  same). A tinted color couples its channels a little away from its distance (204 / 128 / 51 at distance 10: h 5
  0.899 / 0.714 / 0.455 for 0.894 / 0.709 / 0.447, h 20 0.614 / 0.238 / 0.030 for 0.640 / 0.252 / 0.040; the law
  applied in AP1 or Rec. 2020 primaries does not fit either). MaxDrop uses the per-channel law, exact at the distance.
- Scattering: the scattering color is the albedo of the extinction the absorption makes. Absorption white, or its
  distance 0, and nothing scatters (the box is invisible); absorption 128 grey with scattering white gives 0.997 in
  the furnace. So per channel sigma_t = -ln(absorption color) / distance, sigma_s = scattering color x sigma_t,
  sigma_a the rest; the directionality is a Henyey-Greenstein g. Over the emitter at h 10 (absorption 128 grey,
  distance 10): scattering white 0.683 (0.674 in a second render), 128 grey 0.570, white with directionality 0.6 /
  -0.6 0.863 / 0.6075, single bounce on 0.598; in the furnace: white 0.997, 128 grey 0.6775, 128 grey at 0.6 0.691.
- Emission: its color over its distance per unit length, absorbed as any light (255 / 128 / 64 at distance 10, no
  absorption: h 5 0.5 / 0.251 / 0.125, h 10 1.0 / 0.502 / 0.251; distance 20 at h 10 half; with absorption 128 grey
  at distance 10: h 10 0.7226 / 0.3627 / 0.1814, e / sigma (1 - e^(-sigma h))). Distance 0: none.
- CoronaVolumeMtl renders no surface (1.0 over the emitter and in the furnace with everything off).
- No medium in thin mode (CoronaPhysicalMtl useThinMode, CoronaLegacyMtl thin: 1.0 through the slab), and a
  CoronaLegacyMtl in mediaMode 0 renders the slab black. A CoronaPhysicalMtl at refraction 0.5 lets about 0.25 x the
  absorbed color through (0.2205 / 0.1288 / 0.0497): the medium whatever the amount.

Cycles (Blender 5.2, 256 samples, Volume Bounces and Max Bounces 64) with the same slabs, the coefficients per meter on
a Volume Scatter (density the largest sigma_s, color each channel's share), a Volume Absorption (density the largest
sigma_a, color 1 - the share) and an Emission (strength 1 / distance) on the Volume socket: absorption and emission
exact; scattering white 0.681, 128 grey 0.566, directionality 0.6 / -0.6 0.868 / 0.603; furnace 0.992, 0.677, 0.692.
Blender's default Volume Bounces of 0 scatters once (as Corona's single bounce): MaxDrop does not change it. An unlinked Surface with nothing
on the Volume socket renders black there: a volume-only material keeps its Principled BSDF at Alpha 0.
Since maxdrop-6n0.6.29 that holds only without a medium. With one on Volume, a volume-only material (alpha 0, no
alpha map, no layers) leaves Surface unlinked: an Alpha-0 Principled BSDF spends two of Cycles' 8 transparent bounces
per box (Blender 4.2.23 and 5.2, 20 m boxes over an emitter of 1: one box 1.0, six or twelve stacked 0.0 in Cycles,
EEVEE 1.0), the unlinked Surface 1.0 at any count, and a camera inside an absorbing box (0.05 / m, 19.5 m) reads 0.379
both ways in Cycles and EEVEE (e^-0.975 = 0.377). Its viewport color is 0.1 opaque, so Solid view shows the scene in
it. The em3.163 scattering slab (128 grey at 10, scattering white, h 10, the emitter the slab's footprint) renders
0.601 at Volume Bounces 0 (Corona single bounce 0.598) and 0.678 at 64 (Corona 0.683): the import names a medium that
scatters in the report and leaves the setting as it is (owner, 2026-11-24), but one with single bounce on, which
Blender's default renders as Corona does.

Corona 12 CoronaHairMtl on a mesh (maxdrop-em3.164; `3dsmaxbatch`, tone mapping off, the gamma off, read with
`getPixels ... linear:true` as a mean of 31 x 31 pixels, the swatch's 0-255 value / 255 rendered as the linear color as
for the media above). Planes 40 x 40 in a white furnace (white environment, no light: 1.0 everywhere), seen from the
top by an orthographic camera:

- Every channel reads R + P0 x exp(-u): R = 0.070, the colorless specular (colorlessSpecular black removes it:
  melanin 0 then 0.929, melanin 1 0.011 / 0 / 0), P0 = 0.929. A plane turned 90 degrees about its normal reads the
  same, one tilted 60 degrees 1% darker. The default (melanin 0.5) reads 0.396 / 0.232 / 0.099; melanin 0, 0.1 ...
  1 at pheomelanin 0: 0.995, 0.961 / 0.937 / 0.881, 0.858 / 0.775 / 0.613, 0.710 / 0.567 / 0.348, 0.548 / 0.375 /
  0.178, 0.396 / 0.232 / 0.099, 0.272 / 0.144 / 0.074, 0.184 / 0.098 / 0.069, 0.128 / 0.079 / 0.069, 0.097 / 0.072
  / 0.070, 0.081 / 0.070 / 0.070; at pheomelanin 1: 0.995, 0.983 / 0.964 / 0.908, 0.934 / 0.862 / 0.684, 0.857 /
  0.715 / 0.436, 0.761 / 0.551 / 0.244, 0.651 / 0.398 / 0.133, 0.535 / 0.274 / 0.083, 0.424 / 0.184 / 0.067, 0.326
  / 0.127 / 0.065, 0.245 / 0.095 / 0.066, 0.183 / 0.079 / 0.068.
- u has the channel shape of the absorption Blender's Principled Hair BSDF uses (Cycles' eumelanin 0.506 / 0.841 /
  1.653, ratios 1 : 1.66 : 3.27, read 1 : 1.67 : 3.25; pheomelanin 0.343 / 0.733 / 1.924, 1 : 2.14 : 5.61, read
  1 : 2.2 : 5.7), the same at every melanin. Pheomelanin is the share of the melanin that is red, as Blender's
  Melanin Redness (melanin 0 with pheomelanin 0.6 reads as melanin 0; u mixes linearly in it), but Corona's absorbs
  0.685 x Cycles' coefficients. Fit: u = (7.68 m^2 + 1.2 m^3) x ((1 - p) eumelanin + 0.685 p pheomelanin), largest
  error 0.009 over both sweeps; nine held-out mixes (pheomelanin 0.2 ... 0.8, melanin 0.3 ... 0.8) within 0.006
  (`materials.hair_color`). Not the color Principled Hair's parametrization gives the same melanin (0.031 / 0.011 /
  0.002 at the default).
- Tint (colorTint x levelTint): a grey t adds 0.054 ln(t)^2 to u (0.25: 0.837, 0.5: 0.905 of 0.929; black: the
  floor only). A CoronaColor in the tint slot renders as the same swatch would (melanin 0, 204 / 128 / 51: 0.995 /
  0.981 / 0.887, not 0.8 / 0.5 / 0.2), added to the melanin's u at any melanin.
- Diffuse (colorDiffuse x levelDiffuse): a grey d gives d + (1 - d) x the hair, exactly (0.5 at melanin 0.5: 0.699 /
  0.617 / 0.551; 0.25 by levelDiffuse 0.5: 0.551 / 0.427 / 0.328; 0.25 at melanin 0.8: 0.350 / 0.313 / 0.305). A
  colored d weighs the hair less than 1 - its mean: 204 / 128 / 51 by 0.32 at melanin 0.5 (0.926 / 0.576 / 0.232)
  and 0.39 at 0.8, pure red by 0.39, pure blue by 0.09, 51 / 128 / 204 by about 0.25; MaxDrop uses 1 - its largest
  channel.
- Transmission color: multiplies the hair's TT part (0.5 grey: melanin 0.5 0.237 / 0.152 / 0.085, melanin 0 0.567;
  255 / 128 / 64 at melanin 0: 0.996 / 0.568 / 0.350; black: 0.078 / 0.072 / 0.070 at melanin 0.5). Colored specular
  black: 0.945 at melanin 0 (TRT is small on a plane). IOR 1.3 / 2.0: 0.398 / 0.223 / 0.074 and 0.412 / 0.267 /
  0.156 (the floor and the transmitted part both move). Glossiness 0.2 / 0.9, softness 0 / 0.5, colorless
  glossiness 0.5 / 1, highlight shift 0 / 5 and GI simplification 0: within 0.01 of the default (no change of
  the furnace albedo; a lit highlight was not compared). Glint strength 1: 0.433 / 0.278 / 0.149 (0: 0.396 / 0.234 / 0.103); randomizeMelanin 0.5: 0.447 /
  0.368 / 0.293.
- Hair and Fur strands (maxdrop-6n0.6.30): Corona 12 does not shade them with a CoronaHairMtl. Strands grown on a
  plane whose own faces are black (a window mean of 0.027 without the modifier), tip and root colors white, seen
  from the side in the furnace, read 0.494 with or without a Hair and Fur render effect and in each of its
  `hairMode` values (0, 1, 2). They take Hair and Fur's own tip and root colors (red: 0.685 / 0.098 / 0.026, grey
  128: 0.424), not the growth object's material: a Multi/Sub whose sub-material at the strands' MaterialGeomMtlID
  is a red CoronaLightMtl, a CoronaHairMtl at melanin 0 or one at melanin 1 reads 0.494 alike. MAXScript refuses
  `MR_Shader` set to a CoronaColor or a CoronaHairMtl (an exception; an access violation in em3.164). A Corona
  forum answer of 2016 points to instanced geometry with a material of its own instead (a mesh: the rule above).
  An earlier end-on view followed the melanin only because its window held the growth plane, which carried the
  material.

Cycles (Blender 5.2, 256 samples) with the same planes: a Principled BSDF at IOR 1.55, roughness 0.5 reads 0.043 +
0.957 x its base color in that furnace. MaxDrop's base (0.070 + 0.929 x hair - 0.043) / 0.957 reads Corona's numbers
within 0.009 over the sweeps, the tints, a grey diffuse and a 0.5 grey transmission at melanin 0.5; a colored diffuse
(204 / 128 / 51: 0.879 / 0.561 / 0.246 for 0.926 / 0.576 / 0.232) and a transmission color at melanin 0 (0.5 grey:
0.535 for 0.567; 255 / 128 / 64: 0.535 / 0.302 for 0.568 / 0.350 in green and blue: the rule scales the TRT part too)
within 0.05. Other IORs were not checked in the furnace (Corona's floor and the Principled's both rise with the IOR).

VRayBitmap `(0x6769144B, 0x02C1017D)` (vray_texmaps, 3ds Max 2020 + V-Ray 5.2; the V-Ray SDK's
`pb2vrayhdri.h`). MAXScript's `VRayHDRI`, its name before V-Ray 5, is the same class. References: 0 block 0, 1
block 1, 2 its Placement (a standard UVGen, the same chunks as a Bitmap's), 3 block 2, 4 its Output, 5 block 3.
Block 0: 0 HDRIMapName (file name, the asset id), 1 multiplier, 2 mapType (0 angular, 1 cubic, 2 spherical, 3
mirrored ball, 4 3ds Max standard: the Placement), 7 mapChannel (for the environment types only; the Placement has
its own), 8 gamma, 9 renderMultiplier, 16 cropplace_on, 17 cropplace_mode (1 place), 18-21 u, v, width, height,
22 rgbOutput (1 alpha as gray, 2 intensity as gray), 23 monoOutput (1 alpha), 25 color_space, 31 coords (owner
slot 2), 38 / 39 mapSource and its switch. Block 3: 41 rgbColorSpace (0 default, 1 sRGB, 2 ACEScg, 3 raw).
Measured with `renderMap` on a mid-gray 8-bit image: color_space 0 (None) leaves the pixel as it is, 1 (Inverse
gamma) gives pixel ^ (1 / gamma), 2 (sRGB) the sRGB curve, 3 (From 3ds Max) the scene's input gamma (2.2), 4 (Auto,
the default) the sRGB curve; multiplier scales the color, renderMultiplier does not change renderMap (it applies
when V-Ray renders). Not measured: whether the multipliers come before or after the Output's invert and offset
(MaxDrop folds them into its amount), Auto on a float file (taken as linear) and V-Ray's crop origin (taken as a
Bitmap's).

VRayBlendMtl as layers (maxdrop-o53.1.6; its weights by the measured rules below since maxdrop-o53.3.2): a base with a
coat that is set (coatMtl, 1) and on (coatMtl_enable, 6) converts to the base with each such coat as a layer over it,
bottom first (coat 1 first, as V-Ray); additiveMode (5) adds a coat over what is below (an Add Shader over the coat
scaled by its weight: out + coat w, not clamped), else it is mixed (a Mix Shader: out (1 - w) + coat w). The weight w
of coat k is V-Ray's (the rules below): the mean of its blend color's (2) channels as stored, each clamped to 0..1;
with a blend map (3), lerp(that mean, the map, texmap_blend_multiplier (4) / 100), the map a data graph (a swatch as
stored, an image by its own decode), past 100 % extrapolated and clamped to 0..1 (a Remap flat past 0 and 1); then
the scene's rule ("The weight and the scene's gamma" below: with the gamma off a Decode of the lerp's mean, exact
over a black base). The ids 1000-1035 an oracle lists are transient aliases of the table elements, not stored. V-Ray
blends a colored blend color or map per channel; a Mix Shader has one factor, the mean (a colored blend color is a
line in the report). Not measured: additive mode with a coat whose opacity is below 1 (the coat adds its
Transparent BSDF too, so the sum lets the base be seen through). A base without a coat set and on is peeled to it, an
empty base to its first coat that is on (V-Ray's render of an empty base under a coat switched off not measured). A
blend map whose file is not found draws the blend color's weight, as a slot whose map is lost shows its swatch.
Blender side, measured (maxdrop-o53.1.6, a scratch script, 16 x 16 plane under a black world, Standard view, the
builder's own nodes): a base emitting 0.2 with a coat emitting 1.0 at weight 0.6 renders 0.798 (Cycles, 8 samples) /
0.800 (EEVEE) added, 0.679 / 0.680 mixed, alpha 1, on Blender 4.2.23 and 5.2: the Mix Shader from an unlinked input
scales the coat (0.2 + 0.6 and lerp(0.2, 1, 0.6) = 0.68).

VRay2SidedMtl translucency (maxdrop-o53.1.7; its weight by the measured rules below since maxdrop-o53.3.2): a front
that is set (frontMtl, 0) and not itself a Multi/Sub-Object, with a translucency that is not black (7, or
texmap_translucency 4 set and at a multiplier (6) above 0, whatever texmap_translucency_on (5) says: V-Ray 5.2
renders the map all the same) or a back material set (1), on (backMtlOn, 3) and not the front, converts to the front
with a translucency t: t of the light arriving on the other side and 1 - t of the side's own, as V-Ray 5.2 renders it
seen from the front, drawn as a Translucent BSDF mixed in by t over the front's surface. t is V-Ray's weight (the
rules below), as a VRayBlendMtl coat's: the mean of the translucency color's channels as stored, with a translucency
map lerp(that mean, the map, the multiplier / 100), then the scene's rule (vray_wrappers' FixtureTwoSided, 64 96 128
with the gamma off, gives srgb_to_linear(0.376) = 0.117, exact for the light from behind). With force1SidedSubMtls
(8) off, a double-sided VRayMtl (option_doubleSided, block 3 id 13, on as created) lets no light through from the
other side (measured): the Translucent BSDF black, so the side keeps its 1 - t; a Standard with twoSided is taken
alike (not measured), another class drawn as with it on (a line). The Translucent BSDF's color is the back material's base
color where it is shown, else the front's; a back material that is shown is drawn on back faces (a Mix Shader by
Geometry > Backfacing) with the same t in the front's color. A missing translucency is black (1.0.2's peel). A front
that is itself a Multi/Sub-Object keeps the peel and its face IDs (translucency and back not drawn, a line); one
reached through a wrapper (a VRayMtlWrapper over a Multi/Sub-Object) is drawn as its first entry, a line: unlike
1.0.2, which kept its face IDs. A front with layers of its own gets the translucency below them (a line). V-Ray
mixes a colored translucency per channel (MaxDrop takes the mean, a line in the report) and multiplies the light
through by the front's diffuse with mult_by_front_diffuse (9) on (not drawn, a line in the report). Not measured:
seen from behind (the back layer's translucency), and force1SidedSubMtls with a back material shown (MaxDrop takes the
sub-material that shades the light through: the back material seen from the front, the front seen from behind). The
engines' settings for thin surfaces are maxdrop-o53.1.10's.

Two-sided in both engines (maxdrop-o53.1.10, measured, a scratch script outside the repository, Blender headless):
a 4 x 4 m plane (front +Z), a 2 m square area light of 100 W 1 m behind it shining at its back, an orthographic camera
(1 m across) 2 m in front of it, a black world, 8 x 8 px, Standard view; Cycles 256 samples (CPU, no denoising), EEVEE
32 samples; the builder's material of base color 0.8, translucency color 0.8, translucency 0.5 against 0: the mean
red. Translucency 0 renders 0.0000 everywhere. "Without" is the same material with its Thickness link removed, at
alpha 0.5 still Dithered (maxdrop-o53.1.7 built it Blended there: 0.0506 on 4.5.16 and 5.2, 0.2023 on 4.2.23):

| Blender | Cycles | EEVEE, the builder's | EEVEE without | Cycles, alpha 0.5 | EEVEE, alpha 0.5 | EEVEE without, alpha 0.5 |
| --- | --- | --- | --- | --- | --- | --- |
| 4.2.23 | 1.6435 | 1.6287 | 4.5939 | 0.8222 | 0.7882 | 0.0793 |
| 4.5.16 | 1.6435 | 1.6479 | 4.6515 | 0.8222 | 0.7936 | 0.0802 |
| 5.2.0 | 1.6435 | 1.6486 | 0.1213 | 0.8222 | 0.7940 | 0.0803 |

The setting is a Value of 0 (THIN_LABEL) on the Material Output's Thickness (compat.thin_surface; the socket and the
material's Thickness Mode exist on all three versions): EEVEE then takes the surface as infinitely thin. Thickness
Mode changes nothing once the thickness is 0 (Sphere and Slab gave the same numbers), so it is left at Sphere; Slab
alone, or Thickness From Shadow, does not do it (Slab: 0.6560 / 4.7345 / 0.3817). With a constant alpha below 1 the
builder's Blended method shows no light from behind with the thickness 0 (0.0000 on each version): a material with a
translucency renders Dithered, as with an alpha map. Lit from the front instead (a sun of 3 W/m2 at 45 degrees),
translucency 0.5: Cycles 0.2675, EEVEE 0.2676 / 0.2678 / 0.2681 (without the setting 0.3162 / 0.3164 / 0.3167);
translucency 0: 0.5350 and 0.5352 / 0.5352 / 0.5356. Not measured: what EEVEE's refraction and subsurface make of
the thickness 0 on the same material, and 4.3, 4.4, 5.0 and 5.1.

Against V-Ray's shares (maxdrop-o53.3.2, a scratch script outside the repository, Blender headless): the same plane,
camera and world, a 2 m square area light of 100 W 1 m in front of the plane or 1 m behind it, shining at it; the
builder's material of base color and translucency color white, specular 0 (V-Ray's sub-materials had reflection 0),
t = 0 / 0.25 / 0.5 / 0.75 / 1; the mean red over the front-lit reading at t = 0. Lit from the front Cycles shows
1 / 0.7508 / 0.5004 / 0.2503 / 0, from behind 0 / 0.2498 / 0.4996 / 0.7492 / 0.9996, on 4.2.23, 4.5.16 and 5.2.0
alike; EEVEE within 0.003 of them on 4.5.16 and 5.2.0, and on 4.2.23 within 0.0012 from the front and 0.2480 / 0.4948
/ 0.7434 / 0.9911 from behind. V-Ray 5.2 renders 1 - t and t (the rules below): the Translucent BSDF mixed in by t
gives V-Ray's shares within 0.01.

### The mix rules of VRayBlendMtl, VRay2SidedMtl and Blend, measured

maxdrop-o53.2.4, V-Ray 5.2 in `3dsmaxbatch` (probe scenes, not committed). A 20 m Plane carries the material under
test; standard Omnis of multiplier 1 without decay sit 1 m in front of it (+Z, the side the camera sees) and 1 m
behind it, each switched on as the case says; a Freecamera at 0.9 m looks down. Color mapping linear, gamma 1, clamp
output off, no GI, no default lights, a black background; an HDR bitmap read with `getPixels ... linear:true`, the
mean of the 8 x 8 center pixels. Every sub-material is a VRayMtl of reflection 0. A white one lit from the front
reads E = 0.704897 (the Omni's floor: MAXScript's 180 grey, maxdrop-o53.2.9); the controls are a VRayLightMtl
white at 1.0 and one at grey
128 at 0.502. The table gives shares of E as R / G / B (one number: a grey). Each case was rendered twice, with the
scene's gamma off (as the fixtures are saved) and on (input 2.2). Both modes give the same internal value on every
row except those with an image, a self-authored 8-bit 128 grey PNG as a Bitmap with automatic gamma: 0.502 with the
gamma off and 0.2195 with it on, as for a mask ([Scene gamma](#scene-gamma)). GI on (the renderer's defaults)
changes nothing on this one plane (translucency 128 from the front and from behind, a coat at 128).

| Case | Internal value (shares of E) |
|---|---|
| VRayBlendMtl, red base, green coat, blend grey 64 / 128 / 191 | (0.749, 0.251, 0) / (0.498, 0.502, 0) / (0.251, 0.749, 0) |
| blend (255, 128, 0): black base under a white coat; white base under a black coat; red under green | (1, 0.502, 0); (0, 0.498, 1); (0, 0.502, 0) |
| black base, white coat, blend 51 (0.2) with a VRayColor 230 (0.902) blend map, multiplier 0 / 60 / 100 / 150 % | 0.2 / 0.6212 / 0.902 / 1.0 |
| the same, blend 0 / 255 with that map at 60 %; 255 with a black map at 60 % | 0.5412 / 0.9412; 0.4 |
| blend 230 with a black map at 150 % (lerp -0.451): black base under white; white base under black | 0; 1 |
| blend 51 with the PNG at 60 %; blend 0 with the PNG at 100 % | gamma off 0.3812, on 0.2117; off 0.502, on 0.2195 |
| additive, blend 128: red under green; grey 128 under grey 128 (normal mode: 0.502); white under white, at 255 | (1, 0.502, 0); 0.754; 1.502, 2.0 |
| two coats over a red base: green at 128, then blue at 64 | (0.373, 0.376, 0.251) |
| vray_wrappers' FixtureBlend stack (base 20 / 20 / 210; coats 200 / 200 / 20 at 40 / 50 / 60 and 20 / 200 / 200 at 70 / 80 / 90), additive; normal | (0.2230, 0.4783, 1.1188); (0.1588, 0.3949, 0.6963) |
| a coat with coatMtl_enable off | the base |
| VRay2SidedMtl, white front, no back material, translucency grey t = 0 / 0.251 / 0.502 / 0.749 / 1: front light only; back light only; both | 1 - t; t; 1 |
| green front, red back material (backMtlOn), t = 0.251 / 0.502 / 0.749: front light; back light | (0, 1 - t, 0); (t, 0, 0) |
| white front, translucency (64, 96, 128) (vray_wrappers' FixtureTwoSided): front light; back light | (0.749, 0.624, 0.498); (0.251, 0.376, 0.502) |
| mult_by_front_diffuse on (default off), back light, t 128: front (128, 255, 64) over a white back; the same front without a back material; green over red | (0.252, 0.502, 0.126); (0.126, 0.502, 0.0316); 0 |
| force1SidedSubMtls off (default on; FixtureTwoSided has it off), t 128, white VRayMtl double-sided (its default): back light; front light | 0; 0.498 |
| the same with the VRayMtl's Double-sided option off: back light; front light | 0.502; 0.498 |
| translucency white with the PNG as its map, multiplier 60 / 0 %; translucency black with the PNG at 100 %; texmap_translucency_on off, white with the PNG at 100 %; all back light | off 0.7012, on 0.5317 / 1; off 0.502, on 0.2195; off 0.502, on 0.2195 |
| Blend (material1 red, material2 green), mix amount 0 / 30 / 100 % | (1, 0, 0) / (0.7, 0.3, 0) / (0, 1, 0) |
| amount 30 % with a mask: VRayColor 64 / 255 / 0; the PNG; a VRayColor 64 mask with maskEnabled off | green 0.251 / 1 / 0; off 0.502, on 0.2195; green 0.3 |
| Use Curve, lower 0.3, upper 0.7: amount 20 / 35 / 40 / 50 / 65 / 80 %; a mask of 0.349 / 0.4 / 0.502 / 0.651 at amount 0 (without the curve: as stored) | green 0.2 / 0.35 / 0.4 / 0.5 / 0.65 / 0.8; green 0.0414 / 0.1563 / 0.5074 / 0.9586 |
| Use Curve, lower 0.7, upper 0.3: a mask of 0.502 / 0.651 / 0.749 | green 0 / 0 / 1 |
| amount 30 % with map1Enabled off; with map2Enabled off | (0, 1, 0); (1, 0, 0) |
| colored maps and masks, VRayColor (255, 128, 0): VRayBlendMtl blend map at 100 % over blend black (black base, white coat); VRay2SidedMtl translucency map at 100 % over black (white front, back light); Blend mask at amount 30 % | (1, 0.502, 0); (1, 0.502, 0); green 0.5007 (red 0.4993) |
| VRay2SidedMtl green front, red backMtl with backMtlOn off, t 128: back light; front light | (0, 0.502, 0); (0, 0.498, 0) |

The rules, per channel, each in V-Ray's internal values. A scratch script recomputes all 109 rows of each gamma mode
from them within 0.01 %.

- **VRayBlendMtl.** Start from the base material's shading. Then, for each coat k in table order (coat 1 first, the
  last one on top) that is set and enabled, w_k = clamp(lerp(blend_k, map_k, multiplier_k / 100), 0, 1), or blend_k
  when it has no map. The multiplier is the percent as stored, the blend color is each of its channels as stored
  (not their mean), and the map is its value, per channel too. Normal mode: out = out (1 - w_k) + coat_k w_k.
  Additive: out = out + coat_k w_k, not clamped (a white coat over a white base at 255: 2.0).
- **VRay2SidedMtl,** seen from the front: (1 - t) x the front material's shading of the light on its own side + t x
  the back's shading of the light on the other side. The back is backMtl when backMtlOn is set, else frontMtl (also
  with a backMtl assigned); with mult_by_front_diffuse on it is multiplied by the front's diffuse. Here t =
  lerp(translucency, map, multiplier / 100), per channel, the translucency's channels as stored. V-Ray 5.2 renders
  the map whatever texmap_translucency_on says (set off by script and read back off: 0.502, as on; without the map:
  1). With force1SidedSubMtls off, a double-sided sub-material lets no light through from the other side, so with
  VRayMtl's default the back light is lost while the front keeps its 1 - t. From behind and with GI from other
  objects: not measured.
- **Blend** `(0x250, 0)`, 3ds Max's Blend material rendered by V-Ray: w = the mask's value, the mean of its channels
  for a colored mask (one weight for all three), when a mask is set and maskEnabled is on, else the mix amount (a
  fraction). Use Curve runs the mask through smoothstep of (w - lower) / (upper - lower), a step at lower when lower
  is at or above upper (the Mix map's curve, above); it leaves the mix amount alone. out = material1 (1 - w) +
  material2 w, so a white mask is material2. With map1Enabled or map2Enabled off, the other material is rendered
  whole.

**The weight and the scene's gamma.** V-Ray takes a blend color, a translucency and a swatch-valued map or mask as
stored, per channel (a Blend mask: their mean), in both gamma modes, and an image by its own decode (0.2195 with the
gamma on, 0.502 off). With the gamma on, a swatch is linear (`colors.GAMMA_ON`), so the stored value is also the
scene's rule. With the gamma off the scene is display-referred: Blender shows srgb_to_linear of the internal value,
here of the material's mix, not of its sides. Red under green at a grey 128 blend shows (0.212, 0.216, 0). A mix of
the decoded sides (1, 0, 0) and (0, 1, 0) by one weight w gives (1 - w, w, 0), so no weight shows both channels: the
stored 0.502 gives a red of 0.498, and the scene's rule on it (0.216) gives 0.784. Only with one side black is one
weight exact. A coat over a black base shows srgb_to_linear(w c): the weight srgb_to_linear(w) on a white coat, and
on another color c within 0.0052 (srgb_to_linear(w c) against srgb_to_linear(w) srgb_to_linear(c) over 0..1,
computed, as for an RGB Multiply above). A black coat over a base shows srgb_to_linear((1 - w) c): the weight is
1 - srgb_to_linear(1 - w), not srgb_to_linear(w) (the white base under a black coat at 128 shows 0.212; the scene's
rule would show 0.784). The grey-64 and grey-191 blends show (0.521, 0.0513, 0) and (0.0513, 0.521, 0). So the
assumption that a coat's weight is the scene's rule on the mean of its blend color holds for a grey blend with the
gamma on, and with the gamma off only for a coat over a black base. A colored blend weighs each channel by its own
value. vray_wrappers' FixtureTwoSided translucency (64, 96, 128) has a stored mean of 0.376 and a mean of 0.117
under the scene's rule. V-Ray weighs its channels 0.251 / 0.376 / 0.502: on a white front with force1SidedSubMtls
on, with the gamma off, its back light shows (0.0513, 0.117, 0.216) and its front light (0.521, 0.347, 0.212). The
fixture itself has force1SidedSubMtls off and double-sided VRayMtl sub-materials, so V-Ray lets none of the back
light through there; its backMtl is assigned with backMtlOn off (the default), so V-Ray shades the back with its
frontMtl.

**What MaxDrop draws** (maxdrop-o53.3.2, `maxdrop/convert/materials/layered.py`, `_weight`). Each weight is built as
V-Ray's internal value: the mean of a swatch's channels as stored (or a mix amount), with a map lerp(w, map,
multiplier / 100) where the map is a data graph (a swatch as stored, an image by its own decode), past 100 %
(1 - f) w + f map under a Remap flat past 0 and 1, and for Blend's Use Curve a Smoothstep of the mask. The scene's
rule comes last: with the gamma on nothing changes, with it off a constant is srgb_to_linear(w) and a graph a Decode of
its mean. That is exact for a grey weight with the gamma on, and with the gamma off for a coat over a black base and
for the light from behind a VRay2SidedMtl; between two colored sides with the gamma off no single Blender weight is
(see above). A colored weight is its mean (V-Ray's per-channel mix, a line in the report for a colored blend or
translucency color). VRayBlendMtl: the coats as layers (above). VRay2SidedMtl: t as the Translucent BSDF's mix
(above). Blend `(0x250, 0)`, block 0 (the table above): with both materials set and on, material 1 with material 2 a
layer mixed over it at w, the mask (7) when set and maskEnabled (10) is on (its file not found: the mix amount), else
the mix amount (0, a fraction), Use Curve (3) between lower (1) and upper (2) on the mask only; with one of them
switched off (map1Enabled 8, map2Enabled 9) the other one whole, and with one unset (not measured) too (a peel,
counted in the report); with both switched off grey with the reason (not measured). The layered fixture holds a Blend with a mix amount and one with a mask under
Use Curve, a VRayBlendMtl with a grey coat and one weighted by a Bitmap at 60 %, and a VRay2SidedMtl with its back
material on and a translucency Bitmap at 70 % (tests/unit/test_convert_materials_layered.py).

### The procedural maps: Checker, Gradient, Gradient Ramp and Dent

procedurals (`tools/fixtures/procedurals.ms`, 3ds Max 2020, gamma off) gives each of these maps a box of its own and
writes `tests/fixtures/procedurals.maps.jsonl`: one line per map (the ten diffuse maps and the two Checkers inside
FixtureCheckerNested), its name, its ClassID and 256 samples, `[u, v, r, g, b]`, the map's color at the center of
each cell of a 16 x 16 UV grid (u, v = (k + 0.5) / 16), v from 0 up, u from 0 within a row. The samples are
`renderMap` into a 16 x 16 HDR bitmap with `filter:false`, read with `getPixels ... linear:true`: the stored
values, floats (333 of 349 distinct values are not whole 255ths), no output gamma. renderMap's row 0 is the top of
the map, v = 1, and its column 0 u = 0 (a probe image, top half red, gives row 0 red, row 15 blue). Two runs of the
script write the same bytes. A 3D map (Dent) is sampled on renderMap's plane, not on the mesh's UVs.

| Class (ClassID) | References | Block 0 |
|---|---|---|
| Checker `(0x200, 0)` (a map: Multi/Sub-Object has the same ClassID among the materials) | 0 coords (a Placement, UVGen `(0x100, 0)`), 1 block 0, 2 map1, 3 map2 | 0 soften, 1 color1, 2 color2, 3 map1, 4 map2 (owner slots 2 and 3, the fixture's `0x0013`), 5 map1Enabled, 6 map2Enabled, 7 coords |
| Gradient `(0x270, 0)` | 0 coords, 1 block 0, 2-4 map1-3, 5 output | 0-2 color1-3, 3-5 map1-3, 6-8 their switches, 9 color2Pos (a fraction), 10 gradientType (0 linear, 1 radial), 11 noiseAmount, 12 noiseType, 13 noiseSize, 14 noisePhase, 15 noiseLevels, 16-18 the noise thresholds low, high, smoothing, 19 coords, 20 output (`0x0013`: {3: 2, 4: 3, 5: 4, 20: 5}) |
| Gradient Ramp `(0x1DEC5B86, 0x43383A51)` | 0 coords, 1 an old ParamBlock (not a ParamBlock2), 2 output, 3 its flags (`This_Data`, below) | the old ParamBlock, 11 parameters without names in the oracle: 0 Gradient_Type (an int), 1 noise amount, 2 size, 3 phase, 4 Noise_Type (an int), 5 levels, 6-8 thresholds low, high, smoothing, 9 an int (4 as created, not read), 10 Source_Map_On, not read |
| Dent `(0x218, 0)` (a 3D map: XYZGen coords) | 0 coords, 1 block 0 | 0 / 1 map1 / map2, 2 / 3 color1 / color2, 4 / 5 their switches, 6 size, 7 strength, 8 iterations, 9 coords |

Dent is the map class procedurals leaves without a rule on purpose: a legacy 3D map outside M6, for the check that
a map without a rule is a line in the report (Marble `(0x210, 0)` was not taken: Double Sided has the same ClassID
among the materials).

Checker, measured on the samples: at tiling 1 the map has four squares, each half a tile; the square at the UV
origin has color 2 (white as created), the next square along u or v color 1 (FixtureCheckerDefault: (1, 1, 1) at
(0.03125, 0.03125), (0, 0, 0) at (0.53125, 0.03125) and at (0.03125, 0.53125)). A tiling of n makes the squares 1 /
(2n) of the UV square. Soften 0.3 blurs across the edges: FixtureCheckerSoft's row at v = 0.21875 is 0.428 at u =
0.03125, color 2 flat (0.118, 0.118, 0.471) from u = 0.15625 to 0.34375, color 1 flat (0.902, 0.784, 0.157) from u =
0.65625 to 0.84375, a ramp between.

Fitted by maxdrop-o53.3.9 (no 3ds Max: the samples above; the S R / R S counts and the FixtureRampTiled numbers are
of a one-off session script, the fit MaxDrop draws is pinned by `tests/unit/test_texmaps_checker.py`,
FixtureProcedurals):

- Placement order: FixtureCheckerTiled (U 2, V 3, W 30) is (x, y) = (0.5, 0.5) + S R ((u, v) - (0.5, 0.5)), turned first
  and then tiled: 0 of its 256 cells on the wrong color; tiled first (R S, a Bitmap's placement in MaxDrop before
  maxdrop-o53.3.12), 90. FixtureRampTiled (Gradient Ramp on the same UVGen class, U 2, V 1.5, W 45, linear along u) fits
  S R with a worst cell of 0.0 / 255 and R S at 253.6 / 255. A Bitmap's and a VRayBitmap's Placement and a Gradient's
  coords are that UVGen class: maxdrop-o53.3.12 places them S R as well (`placed_uv`, the builder's `uv_transform`: two
  Mapping nodes when an angle is set, the turn about (0.5, 0.5) + offset, then the tiling). No committed Bitmap has
  unequal tiling with an angle and a render to check it against (vray_maps' bitmaps have both, no render): the order is
  the Checker's and Gradient Ramp's, not measured on a Bitmap. A CoronaBitmap, not a UVGen, kept R S
  until maxdrop-0nh.17. Measured since (maxdrop-0nh.8,
  [Real-world scale](#real-world-scale-measured)): S R on a Bitmap with real-world scale, and on a CoronaBitmap with
  it and without, which MaxDrop now places so.
- Soften: on the stored colors, FixtureCheckerSoft is color 1 + (color 2 - color 1) p, p = 0.5 + 0.5 Sx Sy, S(a) =
  (T(a + s) - T(a - s)) / (2 s), T(a) = |2 fract((a - 1) / 2) - 1| (Blender's PINGPONG at scale 1), a = 2x or 2y, s
  the soften: a box filter soften of a tile wide across each edge, the two axes multiplied (at a corner the cell
  0.52, not a mean of the axes). Worst cell 0.004 / 255; linear across the edge (0.605 and 0.81 at 1 / 32 and 3 / 32
  of a tile from it), so not a smoothstep.
- The six Checker lines (with the sides of FixtureCheckerNested at tiling 4 and 2) are each within 2 / 255 on every
  cell of the converted graph.

Gradient: linear runs along v: color 1 at v = 1, color 3 at v = 0, color 2 at color2Pos measured from the bottom.
Radial runs along x = 2 |(u, v) - (0.5, 0.5)|: color 3 at the center, color 1 from x = 1 on (the corners flat).
Between them each channel is linear in x on the stored values: with x = v (linear) or that x (radial), color 3 at
0, color 2 at color2Pos and color 1 at 1, the 512 samples of FixtureGradientLinear and FixtureGradientRadial (gamma
off, tiling 1) are within 0.004 / 255 (tests/unit/test_texmaps_gradient.py, from the converted fixture).

**What MaxDrop draws** (maxdrop-o53.3.4, `maxdrop/convert/texmaps/maps_pattern.py`, `_gradient`): a Gradient leaf x on
the UV its UVGen places (a Bitmap's placement: turned, then tiled), wrapped to the tile, v or twice the distance from
the tile's center; three constant sides a Color Ramp (linear, RGB) with stops color 3 at 0, color 2 at color2Pos (kept
0.001 from the ends), color 1 at 1; a map on a side Mix(Mix(side 3, side 2), side 1) by two Float Curves of x (0 to
color2Pos, color2Pos to 1). With the gamma off on the stored values under a Gamma node (`MASK_MIXES`); with it on on
the linear colors, without one. The noise is not converted (a line); another gradientType than 0 / 1 is drawn linear (a
line).

Tiled, gamma on and noise (maxdrop-em3.169): `tools/fixtures/gradients.ms` (gamma off) and
`tools/fixtures/gradients_gamma.ms` (gamma on 2.2, files in and out 2.2) write `tests/fixtures/gradients.maps.jsonl`
and `gradients_gamma.maps.jsonl` as procedurals writes its samples, from the saved file loaded again
(`tests/unit/test_texmaps_gradient_measured.py`):

- FixtureGradientTiledLinear (U / V tiling 2, offset (0.37, 0.13)) and FixtureGradientTiledRadial (tiling 2, offset
  (-0.12, 0.38); the offsets keep every cell center 0.05 from a seam under each candidate below) are within 0.004 /
  255 on every cell of (x, y) = (0.5, 0.5) + S ((u, v) - (0.5, 0.5) - offset), wrapped to the tile (fract): the offset
  subtracted before the tiling, as `placed_uv` places it. The other candidates (the offset added, or added or
  subtracted after the tiling; a mirror or a clamp in place of fract) are 151.9 / 255 off or more on the linear one;
  on the radial one, symmetric about the tile center, a mirror fits as well.
- FixtureGradientGammaFlat, three 128 swatches, reads 0.501961 on every cell, the internal value of a 128 swatch
  with the gamma on ("Scene gamma"), so the readback is the renderer's. FixtureGradientGammaRamp ((250, 230, 40),
  (120, 20, 160), (5, 30, 10), color 2 at 0.4) is within 0.004 / 255 of the stored swatches interpolated, which with
  the gamma on are the linear colors MaxDrop draws (no Decode); interpolated decoded and encoded again it would be
  51.7 / 255 off on the worst cell, the stored interpolation decoded 73.2 / 255.
- FixtureGradientNoise (FixtureGradientTiledLinear's colors at tiling 1, noise amount 0.5, the other noise
  parameters as created) differs from the Gradient without noise by up to 0.445 on a cell, 0.093 on the mean
  cell, 238 of 256 cells over 2 / 255: the noise moves each point along the ramp, by a pattern of its own.

Gradient Ramp keeps its flags outside any parameter block, in JData objects of its own (all superclass `0x200`,
DLL Digilib). `gradient_ramp` (`maxdrop/reader/materials.py`, maxdrop-0nh.23) reads them: the interpolation type and,
per flag, color, position, interpolation and map, each value at frame 0; a ramp with fewer than 2 flags or more than
256, or with a part missing, of another class or out of range is refused whole. Reference 3, `This_Data`
`(0x46D56AA8, 0x1A0703D4)`, references at 0 a `Gradient_GradCtlData` `(0x54396DB6, 0x09715D1D)`, whose references
are:

- 0 a JFloatData (0, not read);
- 1 a `JFlagSetData` `(0x15CA4601, 0x62E43DD1)`: the flags, one reference each, in creation order, not by position
  (a new ramp's flag 1 is at 0, flag 2 at 100, flag 3 the middle one);
- 2 a JBinaryData (no name; not read);
- 3 a JFloatData: the ramp's interpolation type as a float, 0 Custom, 1 Ease In, 2 Ease In Out, 3 Ease Out, 4
  Linear, 5 Solid.

Each flag is a `JFlagCtlData` `(0x181D5EE1, 0x69B06262)`, its references: 0 a `JColor3Data` `(0x41BE1C7A,
0x6ED25117)` holding a Bezier Color (`0x7127` > `0x2501`: three `f32`, 0 to 1), the flag's color; 1 a `JPercentData`
`(0x611F0BCA, 0x78D42A43)` holding a Bezier Float, the position as a fraction (0.4 for 40); 2 another JPercentData
(0, not read); 3 a `JBinaryData` `(0x2DC57967, 0x7A8D75AB)` whose `0x0002` is the flag's name (`Flag #1`, UTF-16);
4 a `JFloatData` `(0x55756B07, 0x16AD0D15)` holding a Bezier Float, the flag's interpolation as a float (0 Ease In,
1 Ease In Out, 2 Ease Out, 3 Linear, 4 Solid); 5 a `JSubtex` `(0x6AE30B7D, 0x37903626)`, the flag's map (`0x2034`
-1: none). maxdiff on one-change saves names each: the position, color and interpolation of flags 1 and 3, the
interpolation type, and Gradient_Type and U tiling in the old ParamBlock. A flag's interpolation draws the segment
from it to the next flag (Solid: its own color up to the next flag: FixtureRampLinear stays (40, 220, 60) from u =
0.4 to 1); the ramp's interpolation type applies to every flag unless it is Custom (renderMap of a three-flag ramp
per type). Gradient_Type: 0 4 Corner, 1 Box, 2 Diagonal, 3 Lighting, 4 Linear, 5 Mapped, 6 Normal, 7 Pong, 8
Radial, 9 Spiral, 10 Sweep, 11 Tartan (renderMap of each). Linear runs along u, position 0 at u = 0.

MAXScript reaches a flag's color and position, not its interpolation nor the ramp's interpolation type: the script
calls Digilib's `JFlagCtlData::SetInterp` and `JGradCtlData::SetInterpType` through a C# class it compiles at run
time; read back after a save, a reset and a load, they keep their values and their renderMap.

### The 3D procedural maps: Noise, Cellular and their XYZGen

procedurals gives five more boxes, after its ten, a 3D map each (3ds Max 2020, gamma off; maxdrop-o53.2.6): Noise
at levels 4 and thresholds 0.3 / 0.7, one per coordinate source (FixtureNoiseRegular regular, size 2.5, Object XYZ;
FixtureNoiseFractal fractal, size 2.5, World XYZ, offset (1.5, -2, 0.75), tiling 1.5, angle z 30;
FixtureNoiseTurbulence turbulence, size 0.25, explicit map channel 2, which a collapsed planar UVW Map gives its box),
and Cellular (FixtureCellularCircular circular, size 2.5, spread 0.6; FixtureCellularChips chips, size 2.5, spread
0.4, fractal with 3 iterations), each with three colors of distinct gray. Sizes are in file units (the fixture's:
millimeters).

| Class (ClassID) | References | Block 0 |
|---|---|---|
| Noise `(0x234, 0)` | 0 coords (an XYZGen, below), 1 block 0, 2 map1, 3 map2, 4 output | 0 / 1 color1 / color2, 2 / 3 map1 / map2, 4 / 5 their switches, 6 size, 7 phase, 8 levels, 9 / 10 thresholdLow / thresholdHigh, 11 type (0 regular, 1 fractal, 2 turbulence), 12 coords, 13 output (`0x0013`: {2: 2, 3: 3, 13: 4}) |
| Cellular `(0xC90017A5, 0x111940BB)` | 0 block 0, 1 coords (an XYZGen), 2 output, 3 cellMap, 4 divMap1, 5 divMap2 | 0 cellColor, 1 / 2 divColor1 / divColor2, 3 cellMap, 4 / 5 divMap1 / divMap2, 6-8 their switches, 9 variation, 10 size, 11 spread, 12-14 lowThresh, midThresh, highThresh, 15 type (0 circular, 1 chips), 16 fractal, 17 iteration, 18 roughness, 19 smooth, 20 adaptive, 21 coords, 22 output (`0x0013`: {3: 3, 4: 4, 5: 5, 21: 1, 22: 2}) |

Cellular's owner slots were first measured on corpus scene B only: procedurals' `0x0013` is the same table.
`maxdrop/reader/classids.py` names the class `CELLULAR` (maxdrop-o53.3.3), and `maxdrop/reader/owner_slots.py` keys
its table on that name (maxdrop-o53.3.11).

The XYZGen of a 3D map (Noise, Cellular, Dent) is class `(0x100, 0)` of superclass XYZGen `0x0C30` (named
"Placement", like a UVGen). Its leaves, each a `u32` (`tools/maxdiff.py` on one-change saves of a Noise, the base
saved twice; procedurals' three Noise read back through `maxdrop/reader`):

| Leaf | Holds | Values |
|---|---|---|
| `0x0002` | the coordinate source | 0 Object XYZ, 1 explicit map channel, 2 vertex color channel, 3 World XYZ (MAXScript `coordType` 0, 2, 3, 1): FixtureNoiseRegular 0, FixtureNoiseFractal 3, FixtureNoiseTurbulence 1 |
| `0x0004` | the map channel | 1 as created; FixtureNoiseTurbulence 2; kept with any source |
| `0x0010` | not known | 1 in every file; no probe changed it |

Its reference 0, an old ParamBlock: 0 offset (point3, file units), 1 tiling (point3), 2 angle (point3, radians: 30
degrees is 0.5236), 3 blur (1.0), 4 blur offset (0.0). A source point P becomes `p = R(T P + o)`: the tiling scales
it per axis, the offset is added, then the angle rotates it about the origin (renderMap: tiling 2 with offset 0.125
at size 0.1 gives the grid of offset 0.0625 at size 0.05; with angle z 90 an offset along x still shifts the grid
along u). A positive angle about z turns x toward y: angle z 90 with offset (0, -1, 0) samples the base grid at (1 - v,
u). The map then evaluates at p / size.

renderMap's footprint for a 3D map, measured on a Noise of size 0.05 (offsets of whole cells, rotations of 180
degrees about each axis against offset grids flipped, error 1.5e-5): cell (i, j) of an n x n grid evaluates the
XYZGen at the point `((i + 0.5) / n * s, (j + 0.5) / n * s, 0)`, j = 0 the bottom row, s renderMap's `scale:` (1
by default, file units): the square [0, s] x [0, s] of the plane z = 0, from the origin. Object XYZ, World XYZ,
explicit map channel (1 or 2) and vertex color give the same grid: renderMap has no node, so the samples do not
tell the sources apart; the source is in the leaf above.

`procedurals.maps.jsonl` has a line per 3D map after the twelve lines of the 2D maps and Dent (which keep their
16 x 16 layout): `name`, `class_id`, `grid` (64), `footprint` (`plane` "xy", `z` 0, `extent` s: 10, the box's
width, for the XYZ sources, 1 for the map channel), `stats`, then `samples`, 4096 of `[u, v, r, g, b]` laid out as
the 16 x 16 ones, u and v the cell centers (the point is (u s, v s, 0)). `stats` are of the gray y = (r + g + b) / 3
of each sample, computed in doubles by the script from the values renderMap gives (recomputed from the written
samples, rounded to six digits: the same within 3.2e-6):

- `mean`: the mean of y over the N = n x n samples;
- `std`: the population standard deviation, the square root of the mean of (y - mean)^2;
- `deciles`: nine values, the k-th (k = 1 to 9) the sample at index floor(k N / 10) of the grays sorted in
  increasing order, counted from 0 (no interpolation);
- `feature_length`: from the autocorrelation along a row, rho(L) = sum of (y[r][i] - mean)(y[r][i + L] - mean) over
  every row r and every i with i + L < n, divided by n (n - L) and by the variance (the mean, the variance: those
  of the whole grid; no wrap at the row's end). For the first lag L (from 1) with rho(L) < 0.5, the lag where
  rho crosses one half, linearly between L - 1 (rho(0) = 1) and L, times the cell size s / n: a distance in file
  units (UV units for the map-channel Noise). null when the variance is 0 or rho stays at one half or above up to
  L = n - 1.

| Map | extent | mean | std | feature length |
|---|---|---|---|---|
| FixtureNoiseRegular | 10 | 0.472 | 0.208 | 1.39 |
| FixtureNoiseFractal | 10 | 0.574 | 0.211 | 0.694 |
| FixtureNoiseTurbulence | 1 | 0.0618 | 0.129 | 0.0807 (7 deciles 0: the thresholds clip most of it) |
| FixtureCellularCircular | 10 | 0.570 | 0.113 | 0.808 |
| FixtureCellularChips | 10 | 0.545 | 0.186 | 0.233 |

Fitted by maxdrop-o53.3.10 (no 3ds Max: the samples above against Cycles bakes of Blender 5.2, scratch scripts of
that session, not committed). Each map is baked as the builder draws it (the material of procedurals.max imported,
the stored-value color under its Gamma node, the leaf's Mapping node fed the footprint's point (u s, v s, 0) in
meters, UV units for the map channel): Cycles CPU, 1 sample, an EMIT bake into a float image, margin 0 (pixel
centers: a 4 x 4 bake of the UV gives (i + 0.5) / 4 within 0.0005), the statistics as defined above (the script
gives the sidecar's own to six digits). One 64 x 64 footprint is a few lattice cells (regular Noise: 4 sizes
across), so each statistic of Blender's is also taken over an ensemble of 144 footprints beside it (a 768 x 768
bake): their mean and standard deviation (sd). The constants were chosen on such ensembles of the raw texture
(Noise unnormalized, Voronoi distances) over a grid of scales and gains, the cost the RMS of the nine deciles plus
0.1 |ln| of the feature lengths' ratio, then baked again through the builder's nodes (the numbers below).

| Map | statistic | 3ds Max | Blender, the footprint | Blender, 144 footprints |
|---|---|---|---|---|
| FixtureNoiseRegular | mean / std / feature length | 0.472 / 0.208 / 1.39 | 0.475 / 0.167 / 0.92 | 0.500 ± 0.019 / 0.183 ± 0.018 / 1.17 ± 0.19 |
| FixtureNoiseFractal | mean / std / feature length | 0.574 / 0.211 / 0.694 | 0.480 / 0.216 / 0.633 | 0.499 ± 0.028 / 0.224 ± 0.012 / 0.718 ± 0.068 |
| FixtureNoiseTurbulence | mean / std / feature length | 0.0618 / 0.129 / 0.0807 | 0.0343 / 0.101 / 0.0703 | 0.0646 ± 0.029 / 0.152 ± 0.044 / 0.0772 ± 0.017 |
| FixtureCellularCircular | mean / std / feature length | 0.570 / 0.113 / 0.808 | 0.577 / 0.100 / 0.684 | 0.581 ± 0.016 / 0.105 ± 0.009 / 0.776 ± 0.093 |
| FixtureCellularChips | mean / std / feature length | 0.545 / 0.186 / 0.233 | 0.546 / 0.188 / 0.251 | 0.540 ± 0.010 / 0.187 ± 0.003 / 0.246 ± 0.014 |

The deciles' RMS against 3ds Max's (the ensemble's mean deciles): Regular 0.035, Fractal 0.078, Turbulence 0.010,
circular 0.012, chips 0.010. Tolerance: every tabulated statistic of 3ds Max's (mean, std, feature length) within 2 sd
of the ensemble's, but the fractal Noise's mean, 2.6 sd above (2.7 from the rounded table; all nine of its deciles 0.07
higher, their spread the same: no scale or gain moves it, and one footprint does not tell a bias from chance; not
fitted).

What the fit chose and why (the constants in `maxdrop/convert/texmaps/maps_xyz.py` and `maps_cellular.py`, pinned
by the plain tests):

- Noise: Blender's unnormalized fBm, as 3ds Max's sums are (a normalized one would need a fractal gain 1.875 times
  the regular one; the per-type fits give 0.81 times). Regular and fractal share 0.85 lattice units per size and the
  gain 0.6: their best fits apart (0.75 / 0.675 and 0.9 / 0.55) are within the ensemble sd of the shared one.
- Turbulence does not take the shared scale: at 0.85 its feature length is 0.049 ± 0.007 against 0.081. 0.55 and
  0.85 |S| are effective constants of a levels-4 map: 3ds Max's form, the sum of the folded octaves (synthesized
  from detail-0 bakes), fits at 0.6 to 0.65 just as well, so the fold is not the cause, and the fixture's only
  turbulence is also its only Noise on a map channel: the two are not told apart.
- Cellular: one scale, 1.3 cells per size, for both types. Circular on the squared F1 (deciles RMS 0.010; a linear
  F1, whatever its gain, 0.042 and a std of 0.065: too narrow; F1 with a smoothstep ramp 0.029, F2 - F1 0.027, the
  distance to the edge 0.024). Chips on the distance to the edge to the power 0.6 (0.009; power 1: 0.039 and a std
  of 0.221, power 0.5: 0.023, F2 - F1 without octaves 0.030).

Open: leaf `0x0010`; the order in which an angle on several axes rotates (the fixture turns about z only); what a
blur does (renderMap with `filter:false` does not blur); which point Object XYZ and World XYZ take on a mesh
(object or world space, measured by renders, not by renderMap).

### Gradient Ramp's curves, Tiles, Speckle, Smoke, Splat and Stucco

procedurals_more (3ds Max 2020, gamma off; maxdrop-0nh.6) has one box per map, 21 maps of six classes; MaxDrop has a
rule for Gradient Ramp and Tiles. `procedurals_more.maps.jsonl` has a line per box from the saved file loaded again,
laid out as procedurals': 16 x 16 samples for Gradient Ramp and Tiles, 64 x 64 with `grid`, `footprint` (extent 10) and `stats`
for the other four. Two keys are new. A 2D map has `lines`, finer rows and columns of the same renderMap: `along` (`u`
or `v`, the axis that runs), `at` (the other coordinate), `samples` (`[u, v, r, g, b]`); 64 along u at v 0.3125 for a
ramp, 256 along u at v 0.0625 and 0.3125 and 256 along v at u 0.0625 for a Tiles. FixtureRampNormal has `sphere`: the
Scanline renderer's 32 x 32 image of a sphere the script makes after the load, seen along -z without perspective,
self-illuminated by the map, `[x, y, r, g, b]` per pixel, x and y in radii from the sphere's center, up to 0.95.
Everything below holds on the stored values (0 to 1), and an error is the largest over every sample named.

A Gradient Ramp's flags, their order (of creation, not of position) and the codes of the interpolations (a flag's are
one lower than the ramp's: Ease In is 0 on a flag, 1 on the ramp) are in [The procedural
maps](#the-procedural-maps-checker-gradient-gradient-ramp-and-dent).

**Gradient Ramp: the interpolations.** Between two neighboring flags of colors A and B, t = 0 at the first and 1 at
the second, the color is A + (B - A) w(t), w by the first flag's interpolation (the last flag's has no segment):

| Interpolation | w(t) | Fixture | Error, 64 samples along u |
|---|---|---|---|
| Ease In | t^(ln 0.35 / ln 0.5) = t^1.5146 | FixtureRampEaseIn | 0.0042 / 255 |
| Ease In Out | -8.1 t^3 + 4.5 t^2 + 0.6 t up to t = 1/3; 5.4 (t - 0.5)^3 + 0.45 (t - 0.5) + 0.5 up to 2/3; then 1 - w(1 - t) | FixtureRampEaseInOut | 0.0042 / 255 |
| Ease Out | t^(ln 0.65 / ln 0.5) = t^0.6215 | FixtureRampEaseOut | 0.0040 / 255 |
| Linear | t | FixtureRampBox, FixtureRampSpiral, FixtureRampMap | 0.0041 / 255 |
| Solid | 0 | FixtureRampSolid | 0.0001 / 255 |
| Custom | each flag's own | FixtureRampCustom (Ease In Out, Linear) | 0.0042 / 255 |

The 16 x 16 samples give the same (at most 0.0039 / 255): 0.004 / 255 is one step of the 16 bits renderMap keeps. Ease
In Out is the uniform Catmull-Rom spline through 0, 0.4, 0.6 and 1 at t = 0, 1/3, 2/3 and 1, its end points doubled.

**Gradient Ramp: the types.** The position along the ramp, from the placed UV:

| Type | Position | Fixture | Error |
|---|---|---|---|
| 1 Box | 2 max(\|u - 0.5\|, \|v - 0.5\|) | FixtureRampBox | 0.0040 / 255 |
| 8 Radial | min(2 sqrt((u - 0.5)^2 + (v - 0.5)^2), 1) | procedurals' FixtureRampRadial | 0.0039 / 255 |
| 9 Spiral | fract(atan2(v - 0.5, u - 0.5) / 2 pi - 0.25): 0 straight up, rising counter-clockwise | FixtureRampSpiral | 0.0039 / 255 |
| 6 Normal | N . V, the cosine of the angle between the normal and the view: 1 facing, 0.40 the lowest measured | FixtureRampNormal, its `sphere` | 0.106 / 255 over 256 pixels |

renderMap has no surface: what `samples` and `lines` give for Normal is not the map. The sphere was seen without
perspective and from its front only: whether V is the ray's or the camera's direction, and what a face seen from
behind gives, are not measured.

**Gradient Ramp: a noise and a map in a flag.** FixtureRampNoise (amount 0.25, size 1, regular) moves the position by a
noise of its own: up to 0.130 of the ramp, 0.035 on the mean cell (four of the 256 cells are clipped at an end), 219
cells over 2 / 255 from the ramp without it. No formula. A flag's map takes the place of the flag's color, point by
point, and the interpolation goes on from there (FixtureRampMap, a Checker in the middle flag: 0.0041 / 255). That map
hangs below the flag's `JSubtex`; the reader gives it as one of the ramp's sub-maps. The old ParamBlock's parameter 10
is `Source_Map_On` (a one-change save, not committed).

*What MaxDrop draws* (maxdrop-0nh.24, `maxdrop/convert/texmaps/maps_ramp.py`): the position as nodes on the UV the
coords place (turned, tiled, then wrapped to the tile), for Normal 1 - the `Facing` of a Layer Weight node (|N . V|, V
the ray's direction: what a perspective view and a back face give in 3ds Max is not measured), its coords unread; then a
Color Ramp of the flags by position. Where a segment is not Linear, a Float Curve before the Color Ramp bends the
position to p + (p' - p) w(t) between the flags at p and p'. With a map on a flag, Mix(Mix(side 1, side 2), side 3) and
so on, each by a Float Curve of the position. With the gamma off on the stored values under a Gamma node, as a Gradient;
with the gamma on, on the linear colors, which is measured on a Gradient, not on a ramp.

Rendered in Blender 5.2 as built by the importer (Cycles, one quad per sample, Normal on a sphere without perspective; a
scratch script, not committed), the largest difference from the fixtures' samples:

| Ramp | Error | Ramp | Error |
|---|---|---|---|
| FixtureRampLinear (Ease In, Solid) | 0.70 / 255 | FixtureRampCustom | 0.65 / 255 |
| FixtureRampRadial, FixtureRampTiled | 0.004 / 255 | FixtureRampBox, FixtureRampSpiral | 0.004 / 255 |
| FixtureRampEaseIn | 0.34 / 255 | FixtureRampMap | 0.004 / 255 |
| FixtureRampEaseInOut | 0.65 / 255 | FixtureRampNormal | 0.10 / 255 |
| FixtureRampEaseOut | 0.44 / 255 | FixtureRampNoise (without its noise) | 33.0 / 255, mean 8.6 of `samples` and `lines` |
| FixtureRampSolid | 0.73 / 255 | | |

Blender reads a Float Curve from a table of 256 entries. Against the formulas at 4,096 points along u the curves are
within 1.1 / 255 but in two places: an Ease Out is up to 2.5 / 255 off in the first 1 / 400 of the ramp, and a Solid
flag's edge is a blend 1 / 256 of the ramp wide, just before the next flag. The more flags share the table, the further
off: with 9 of them, black and white in turn, an Ease Out is up to 5.2 / 255 off right after a flag, an Ease In 0.4 and
an Ease In Out 0.8; with 32 they are up to 18, 9.4 and 3.0 / 255 off, 1.2 / 255 or less at the mean point.

- Noise is left out: a line, counted approximated.
- A flag's map that converts to nothing: the flag's color, a line, counted approximated.
- Two flags at one position: one flag when they are the same (4 of the 303 ramps the reader was run on, in 75 local
  scenes, a count of its own beside the one below, have such a pair, at 0).
  Which of two different ones comes first is not measured (no local ramp has them).
- Two different flags at one position, another type than the five above, a ramp the reader refuses (none of the 303) and
  more than 32 flags, what a Color Ramp holds (at most 23 locally), leave the first image below the map, with a line.

**Tiles** `(0x64035FB9, 0x69664CDC)` (DLL `bricks.dlt`): references 0 coords (a UVGen), 1 an old ParamBlock, 2 the
mortar's map (a one-change save, not committed), 3 the tiles' map. Its parameters have no names in the oracle. The
fixture's own values tell 0 to 3, 5 to 7, 10, 12 and 21; the others are from one-change saves that are not committed:

| Index | Parameter | Index | Parameter |
|---|---|---|---|
| 0 | Mortar_Color | 11 | Lock_Gap_Symmetry (nothing to do with the picture) |
| 1 | Brick_Color | 12 | Fade_Variance |
| 2 | Horizontal_Count | 13 | Edge_Roughness |
| 3 | Vertical_Count | 14 | Show_Texture_Swatches |
| 4 | Color_Variance | 15, 16 | Use_Row_Edit, Use_Column_Edit |
| 5 | Vertical_Gap: along v, between courses | 17, 18 | Change_Row, Change_Column |
| 6 | Horizontal_Gap: along u, between the tiles of a course | 19, 20 | Per_Column, Per_Row |
| 7 | Line_Shift | 21 | Tile_Type, the preset: 0 Custom |
| 8 | Random_Shift | | |
| 9 | Holes | | |
| 10 | Random_Seed | | |

The picture follows the stored numbers, not the preset: eight presets given the same numbers draw the same (renderMap,
not committed). Per axis, with N the count and h = gap / 100 in UV: the period is P = 1 / (N + h), and a tile
fills [k P + h, (k + 1) P - h], so the mortar is 2 h wide and centered on each k P. Courses run along u and are
counted from v = 0; every odd one is moved along +u by (0.5 - Line_Shift) P. A shift of 0.5 is thus a stack, 0 a
running bond. Within an error of 0.0001 / 255 on all 256 + 768 samples of each:

| Fixture | Type | Line_Shift | Count u x v | Gaps u, v |
|---|---|---|---|---|
| FixtureTilesStack | 5 | 0.5 | 4 x 4 | 2, 2 |
| FixtureTilesRunning | 1 | 0 | 4 x 4 | 0.5, 0.5 |
| FixtureTilesThird | 4 | 0.2 | 3 x 6 | 1, 4 |
| FixtureTilesPlanks | 0 | 0 | 0 x 5 | 0.5, 0.5 |
| FixtureTilesMap | 5 | 0.5 | 4 x 4 | 2, 2; a Checker as the tiles' map, sampled at the point itself |

The same formula holds for a count or a gap of 0 (renderMaps of 512 x 512, black and white, not committed: every pixel
of 11 maps, line shifts 0, 0.2 and 0.5): N = 0 on either axis or both has P = 1 / h, one tile longer than the UV tile,
its mortar at the start of the courses the line shift does not move; h = 0 has no mortar on that axis, both 0 none at
all. Only N = 0 with a gap of 0 on the same axis has no P: the map is all mortar.

The pattern starts again in every tile of the placed UV (renderMap of a tiling, not committed): 1 / P is not a whole
number, so there is a cut course and a cut tile at the seam. FixtureTilesVariance (fade variance 0.4): each tile has one
gray, the tile's color times a factor of its own from the seed, 0.833 to 1.177 over the 16; a tile the seam cuts has it
on both sides; the mortar keeps its color. No formula for the factors.

*Blender's Brick Texture draws these layouts.* Rendered in Blender 5.2 (Cycles, a plane, one ray per sample point; a
scratch script, not committed), none of the 1,024 samples of each of the four plain fixtures is off by more than
2 / 255, and none of the 262,144 pixels of ten of the renderMaps above is on the wrong side. With hu and hv, Pu and Pv
as above:

| Input | Value |
|---|---|
| Vector | (su u, sv (v + Pv), 0), one row up, as Blender moves its even rows; the scales make the mortar as wide on both axes: su = 1, sv = hu / hv (1 for equal gaps). With hv = 0: sv = 100 / Pv, a mortar too thin to see; with hu = 0: su = 100 / Pu, sv = 1 |
| Color1 and Color2, Mortar | both the tile's color, the mortar's |
| Scale, Mortar Smooth, Bias, squash | 1, 0, 0, 1 |
| Brick Width, Row Height | su Pu, sv Pv, each at most 100, the most the measured ones had (the v moved up by the height used) |
| Mortar Size | su hu, or sv hv with hu = 0 (Blender's too is half the joint) |
| Offset, frequency | (Line_Shift - 0.5) mod 1, 2 |

The values of the fixtures: Stack width and height 0.24876, mortar 0.02, offset 0; Running 0.24969, 0.005, 0.5; Third
0.33223 and 0.04139 with sv = 0.25, 0.01, 0.7; Planks 100 (200 cut) and 0.1998, 0.005, 0.5. The node does not start
again at a UV tile (its Vector needs the fraction of the placed UV), and its random tint between Color1 and Color2 is
not 3ds Max's variance.

*What MaxDrop draws* (maxdrop-0nh.22): that node, `Fac` as the mask between the tiles' side (their color, or their map
at the point itself) and the mortar's color, on the UV the coords place, turned and then tiled as a Checker's and a
Gradient Ramp's are measured to be; with an angle that order is not measured on a Tiles. As built by the importer and
rendered as above, none of the 1,024 samples of Stack, Running, Third, Planks and Map is off by more than 2 / 255.

- A gap u of at most 1 / 10,000 of gap v is drawn as none; a count over 100,000 as that.
- Where Brick Width is cut to 100 (a count u near 0), Offset is the distance of the moved courses' joint over the cut
  width, or 0.5, none on the UV tile, when that joint is more than half of it away. With hu = 0, su is then 40 and the
  first joint a hairline of 1 / 40 of the courses' mortar.
- A mortar as wide as its period, 2 h (N + h) >= 1, and N = 0 with a gap of 0: the mortar's color alone.
- Fade_Variance is approximated: the node's `Color`, one value per brick between Color1 = c (1 - s) and Color2 =
  c (1 + s), c the stored color of the tiles, s = 0.443 Fade_Variance. At the fixture's 0.4 that is 0.823 to 1.177,
  around the 16 measured factors; that s grows in proportion to the fade is assumed, no other fade is measured. Which tile gets
  which value is Blender's, and a tile the seam cuts has two. On tiles with a map the fade is left out.
- Color_Variance, Random_Shift, Holes, Edge_Roughness, a row or column edit and the mortar's map are left out, with a
  line in the report each.

**Speckle, Smoke, Splat and Stucco**, all in DLL `procmap.dlt`, references 0 coords (an XYZGen, as Noise's), 1 block 0,
2 map1, 3 map2:

| Class (ClassID) | Block 0 |
|---|---|
| Speckle `(0x62C32B8A, 0)` | 0 size, 1 / 2 color1 / color2, 3 / 4 map1 / map2, 5 / 6 their switches, 7 coords |
| Smoke `(0x0A845E7C, 0)` | 0 size, 1 iterations, 2 exponent, 3 phase, 4 / 5 color1 / color2, 6 / 7 map1 / map2, 8 / 9 their switches, 10 coords |
| Splat `(0x090B04F9, 0)` | 0 size, 1 iterations, 2 threshold, 3 / 4 color1 / color2, 5 / 6 map1 / map2, 7 / 8 their switches, 9 coords |
| Stucco `(0x09312FBE, 0)` | 0 size, 1 thickness, 2 threshold, 3 / 4 color1 / color2, 5 / 6 map1 / map2, 7 / 8 their switches, 9 coords |

The coords parameter is stored as -1 where the map was left as created: `reader/owner_slots.py` has no line for these
classes, so the reader names no target there; reference 0 is it. The statistics (color 1 black, color 2 white):

| Map | mean | std | feature length | feature length / size | samples at color 1 / color 2 |
|---|---|---|---|---|---|
| FixtureSpeckle (size 30) | 0.945 | 0.0853 | 0.826 | 0.028 | 0 / 55 % |
| FixtureSmoke (size 2.5) | 0.142 | 0.0866 | 0.548 | 0.22 | 2 samples / 0 (at most 0.478) |
| FixtureSplat (size 5) | 0.0281 | 0.148 | 0.201 | 0.040 | 94 % / 1.5 % |
| FixtureStucco (size 2.5) | 0.0560 | 0.150 | 0.634 | 0.25 | 78 % / 0 (at most 0.910) |

A Speckle evaluates at p / size, p scaled by its XYZGen's tiling (offset and angle not measured), and blends color 1 to
color 2 by one gray: FixtureSpeckleTiled (size 20, tiling 2, other colors) at cell (i, j) is FixtureSpeckle's cell (3 i
+ 1, 3 j + 1) in its own colors within 0.0063 / 255 (441 cells). None has a formula here: a noise with a threshold
fitted to the statistics, as Noise's and Cellular's were, would be an approximation.

Seen only in files not committed (139 local scenes hold a class; maps counted as objects of the file):

- Gradient Ramp, 304 maps in 75 scenes: Linear 255, Radial 29, Normal 13, Spiral 6, Box 1; interpolation Linear 278,
  Solid 14, Custom 9 (each flag Linear), Ease In Out 2, Ease Out 1; 37 maps in 12 scenes with noise (amounts 0.03 to
  0.25), 3 maps with a map in a flag; two to more than eight flags.
- Tiles, 135 maps in 32 scenes: line shift 0.5 in most, 0 and 0.2; equal gaps in 111 maps, unequal in 15, one 0
  in 9; a variance in 109 (mostly a fade of 0.05); a map on the tiles in 44, on the mortar in 1; a random
  shift, a row or column edit in none; a count of 0 in 15.
- Speckle, 99 maps in 53 scenes: size 0.001 to 0.254 (0.1 or 0.101 in 61), 2 in one scene; black and white in most; a
  map in slot 1 in 3. Its features are 0.028 of the size, so at 0.1 a few thousandths of a file unit.
- Smoke, 32 maps in 19 scenes; Splat 7 in 5; Stucco 6 in 4. All of them, and every Speckle, on Object XYZ.

### VRayDirt, VRayCompTex and VRayEdgesTex, measured

vray_utility_maps (3ds Max 2020, V-Ray 5.2 current, millimeters, gamma off; maxdrop-0nh.7) has one box per map: ten
VRayDirt, ten VRayCompTex, five VRayEdgesTex. `vray_utility_maps.measured.jsonl` holds what V-Ray renders with them, from
the saved file loaded again; tools/fixtures/vray_utility_maps.ms says what each key means. The setup: `3dsmaxbatch`,
linear color mapping, gamma 1, clamp off, no GI, no lights, image filter off, bucket sampler with 16 rays a pixel and
no adaptive ones, the maps' own subdivs (32) with the early termination off and the noise pattern locked, so two runs
give the same bytes. A camera without perspective looks straight down on boxes made after the load. The control comes
first: FixtureDirt on a flat floor is its unoccluded color, 0.784314, 0.392157, 0.196078.

**VRayDirt** `(0x2F567899, 0x090D5EA4)`, block 0, its Output part in reference 1. The parameters measured here:

| Id | Parameter | Id | Parameter |
|---|---|---|---|
| 0 | radius (world units) | 24 | mode: 0 ambient occlusion, 1 to 3 of reflections, 4 inner occlusion |
| 1 | distribution | 7 | consider_same_object_only |
| 8 | falloff | 11 | invert_normal (transient: not in a file V-Ray 5.2 saves) |
| 12, 13 | occluded_color, unoccluded_color | 14, 15, 16 | the occluded color's map, its switch, its amount in percent |
| 9, 10, 20 | the radius' map, its switch, its amount | 17, 18, 19 | the unoccluded color's map, its switch, its amount |
| 2, 32 | subdivs, subdivs_as_samples (noise only) | | |

The color is unoccluded + (occluded - unoccluded) W, W the mean over the directions w of the half sphere about the
normal of (1 - t / radius)^falloff, t the distance to what the ray w meets, 0 where it meets nothing within the radius.
A direction at the angle a from the normal is taken with a density proportional to cos(a)^distribution per solid angle,
for a negative distribution to (1 - cos(a))^|distribution|. So distribution 1 with falloff 0, the defaults, is the cosine
weighted share of the directions that are blocked within the radius. On a floor at the distance x from a high wall that
share is (acos(q) - q sqrt(1 - q^2)) / pi with q = x / radius: 1/2 at the wall, 0 from the radius on.

Sixteen strips parallel to the wall, 0.02 radii wide, at 0.05, 0.15 ... 1.55 radii; the largest error over the 48 values
of a line, the formula integrated numerically and averaged over the strip's width:

| Fixture | What differs | Error |
|---|---|---|
| FixtureDirt, FixtureDirtWide | radius 100, 400: the same values at the same share of the radius | 0.052 / 255 |
| FixtureDirtUniform | distribution 0 | 0.072 / 255 |
| FixtureDirtFalloff | falloff 1.5 | 0.009 / 255 |
| FixtureDirtUniformFalloff | distribution 0, falloff 0.5 | 0.017 / 255 |
| FixtureDirtGrazing | distribution -5 | 0.035 / 255 |
| FixtureDirtInner | mode 4: a wall is not seen; on the top of a box, toward its outer edge, the wall's curve | 0.051 / 255 |
| FixtureDirtInvert | invert normal, set before the save, which drops it: as FixtureDirt at the wall, nothing at an outer edge | 0.052 / 255 |
| FixtureDirtSame | same object only: a wall of another object is not seen, one of the same mesh is | 0.052 / 255 |
| FixtureDirtMaps | a map takes its color's place by its amount (50: half the color, half the map); a map of 0.5 on the radius at 50 makes it 0.75 of itself | 0.063 / 255 |

From renders that are not committed: distributions 0.1, 2, 4, 5, 50 and -1 and falloffs 0.5, 1, 2 and 10 fit the same
formula (at most 0.1 / 255); the radius' map counts by the mean of its three channels, and one of 2 doubles the radius;
mode 4 sees through a thin object: a floor half a radius thick is occluded to 3/4 everywhere, which is the same
formula; modes 1 to 3 leave the floor and its wall unoccluded seen from straight above; double_sided changes nothing at a
wall or an edge. invert_normal does nothing in V-Ray 5.2, set by a script or read from a file (a made-up one that
stores 11 as 1 with mode 0 loads with it off): the mode alone tells the inner occlusion.

*In Blender* the Ambient Occlusion node has the same terms: Distance the radius, Inside mode 4, Only Local the same
object only, its two results a mix of the two colors. Cycles describes it as cosine weighted with a hard end at the
distance, which is distribution 1 with falloff 0; it has nothing for the other two.

MaxDrop draws a VRayDirt that way (maxdrop-0nh.25): a mix of its two sides by 1 - AO. A falloff n is drawn as a hard end
at 1 / (1 + n) of the radius: at the distance x from a wall a direction meets it at t = x / s, s its sine toward the
wall, so the occlusion summed over x is radius x (the mean of s) / (n + 1), and that share of the radius keeps the sum.
Another distribution is drawn as 1. Rendered as the fixtures were, in Cycles of Blender 5.2 with 64 samples, from the
materials the import makes of vray_utility_maps: the same boxes, camera and strips, the Base Color as an emission. The
values compared are the stored ones, before the closing Gamma node (which is off the sRGB curve by up to 0.009 more):

| Fixture | Setup | Largest of the 48 values | Their mean |
|---|---|---|---|
| FixtureDirt, FixtureDirtWide | wall | 0.0006 | 0.0001 |
| FixtureDirtInner | wall; outer edge | 0.0001; 0.0004 | 0.0000 |
| FixtureDirtInvert | wall; outer edge | 0.0006; 0.0000 | 0.0001; 0.0000 |
| FixtureDirtSame | wall of another object; of the same mesh | 0.0001; 0.0006 | 0.0000; 0.0001 |
| FixtureDirtMaps | wall | 0.0002 | 0.0000 |
| FixtureDirtUniform | wall | 0.043 | 0.009 |
| FixtureDirtFalloff | wall | 0.051 | 0.006 |
| FixtureDirtUniformFalloff | wall | 0.054 | 0.008 |
| FixtureDirtGrazing | wall | 0.113 | 0.024 |

By the two formulas, not rendered, the share W itself is off by this much (the mean of the sixteen strips, the worst
one): falloff 0.5 to 2 with distribution 1 0.015 to 0.017, 0.08; falloff 5 0.011, 0.09; distribution 2 0.015, 0.04; 5
0.042, 0.11; 10 0.062, 0.17; 50 0.099, 0.31 (V-Ray's falls off much sooner). The Ambient Occlusion node alone gives the
same W on Blender 4.2 and 4.5 in Cycles. EEVEE draws another occlusion: seen from an angle W is 0.26 (5.2) to 0.38 (4.2,
4.5) beside the wall, where 0.47 is right, and 0.07 at 0.35 radii for 0.28; it finds only what is in the picture, looks
inside with Inside, and ignores Only Local.

Not converted, the VRayDirt peeled to its unoccluded side as before: modes 1 to 3, a radius of 0 or less, a falloff
below 0 (a line each); a normal, bump or displacement input at any depth, a dome light's texture (maxdrop-0nh.40) and a
VRayDirt that stores no radius (none V-Ray saved), without one. Its Output part is applied to the mix as a Falloff's is
(not measured on a VRayDirt).

**VRayCompTex** `(0x20D9613E, 0x2AF82B3C)`, block 0, no other reference: 0 sourceA, 1 sourceB, 2 operator, 3 multiplier (in
most local files not stored; not committed: a new map has 1). With the colors A and B and their alphas a and b:

| Operator | Color | Alpha |
|---|---|---|
| 0 | A + B | a + b |
| 1 | A - B | a - b |
| 2 | \|A - B\| | \|a - b\| |
| 3 | A B | a b |
| 4 | A / B | a / b |
| 5 | min(A, B) | min(a, b) |
| 6 | max(A, B) | max(a, b) |
| 9 | A (1 - b) + B b: B over A, B's color straight | 1 |
| 10 | A (1 - b) + B: B over A, B's color premultiplied | 1 |

Nothing is clamped in the map itself. The multiplier m moves from A to that result, color and alpha: A + m (result - A)
(FixtureCompHalf, 0.5; a multiplier of 2 goes on past it, not committed). Two materials show what the alpha does: a
VRayLightMtl of color C gives color x alpha + C (1 - alpha), unclamped, so a sum of two opaque maps comes out twice as
bright (alpha 2) and their difference black (alpha 0); a VRayMtl's diffuse color D gives color + D (1 - alpha), the
color, the alpha and the sum each held to 0 to 1. These two lines and the table hold on every number of the ten
fixtures within 0.0007 / 255. With opaque maps operators 0, 3 to 6, 9 and 10 leave nothing of D, and 9 and 10 are B
alone; 1 and 2 have alpha 0 then, so all of D is added to them. Not committed: an empty source counts as black with
alpha 0 (operators 0, 9 and 10 give the other source, 3 and 5 nothing); operators 7 and 8 gave white for one pair of
colors, 11 and 12 nothing. No local scene holds one of these four.

*In Blender*: the Mix node's Add, Subtract, Difference, Multiply, Divide, Darken and Lighten with a factor of 1 for 0 to
6, a mix by B's alpha for 9, that plus math nodes for 10, and one more mix from A by the multiplier. The alpha is not in
them: D under 1 and 2, and the brightness in a light material, need nodes of their own or a line in the report.

MaxDrop draws a VRayCompTex that way (maxdrop-0nh.26), on the values V-Ray holds (stored with the gamma off, under one Gamma
node), nothing clamped, the mean taken after the operation in a float input. The ten imported fixtures as a flat emission
in Cycles of Blender 5.2 give the table's colors within 0.00002, and so do the same operators as nodes over an image of
A's color; a channel below 0 renders as 0 there, on a diffuse surface too. Its choices where nothing is measured:

- a divisor of 0 leaves A, as Blender's Divide does;
- b under 9 and 10: a VRayColor's own alpha, held within 0 to 1; a Bitmap's or VRayBitmap's image alpha, with a line; 1 for
  any other map, so B alone. The alpha comes from the Image Texture node that draws the color: EEVEE gives an sRGB
  image's color already times its alpha from a node whose Alpha is not used (an alpha of 0.5 under operator 9: 0.55
  instead of 0.70), Cycles does not;
- a multiplier outside 0 to 1 is drawn at the nearer end, with a line, though V-Ray goes on past it;
- another operator, a source that is not set and a scene that renders with Corona stay the first bitmap below, with a line,
  a normal map's normal slot without one;
- as a dome light's texture (maxdrop-0nh.40) it is the first bitmap below too, with a line: a World shows an image, not a
  graph. Two local scenes have one there, operator 3 of an image in spherical mapping and a white VRayColor, where that
  image is the whole color; what another color, operator or multiplier does to it is lost. Of several bitmaps below it is
  the first in reference order. The environment slot, the overrides and a Skylight take an image only from a Bitmap or a
  VRayBitmap itself, so none from below a VRayCompTex or a VRayDirt.

The alpha is not converted: a line under operators 1 and 2 at the root of a slot (D is missing), and one on a VRayLightMtl
whose texmap is a VRayCompTex of operator 0 to 6 (the alpha of 9 and 10 is 1).

**VRayEdgesTex** `(0x275B64B5, 0x10D60363)`: reference 0 its coords (a UVGen), reference 1 its block, of block id **10**:

| Id | Parameter | Id | Parameter |
|---|---|---|---|
| 0 | thickness | 7 | roundedCorners_raytraced |
| 1 | coords | 8 | roundedCorners_sameObjectOnly |
| 2 | HiddenEdges | 9 | roundedCorners_mode |
| 3 | pixelWidth | 10 | roundedCorners_radius (transient: a script reads the thickness there, the file stores 0) |
| 4 | widthType: 0 world units, 1 pixels | 11, 12, 13 | the thickness' map, its switch, its amount in percent |
| 5 | edgesColor | | |
| 6 | showSubtriangles | | |

As the other maps' coords, parameter 1 is stored as -1 where the map was left as created: `reader/owner_slots.py` has its
line, reference 0 (maxdrop-0nh.31). In a color slot it draws the visible edges in edgesColor, sharp, and black
between them (not committed: with alpha 0, a VRayLightMtl's own color shows there):

| Fixture | Width type | Line on an edge inside a flat face | On an outer edge |
|---|---|---|---|
| FixtureEdgesWorld | 0, thickness 8 (pixel width 3) | 16.0 units at two image sizes: twice the thickness | half |
| FixtureEdgesPixels | 1, pixel width 6 (thickness 5) | 6.00 pixels at two image sizes: the pixel width | half |
| FixtureEdgesMap | 0, thickness 8, a map of 0.5 on it | 8.0 units | half |

In a bump slot it rounds the edges of the shading instead: the normal turns from the thickness on, measured from the
edge, to halfway between the two faces at the edge. On a box (90 degrees) with thickness 20 the turn is close to linear, 45
degrees x (1 - distance / thickness) within 1.4 degrees, 41.4 degrees at 1.17 units from the edge, 0 beyond 20
(FixtureEdgesRound). The width type and the pixel width do nothing there: FixtureEdgesRoundPixels, type 1 with pixel
width 3, gives the same numbers, and so does the bump amount (30 and 100; not committed: 1 too, and 0 switches it off).
Not committed: the rounding goes through a VRayCompTex (operators 0 and 3), a Composite's first layer, a Mix' first map
and a VRayNormalMap's bump map unchanged; HiddenEdges on draws the triangles' diagonals too; a new map has width type 1.

*In Blender*: the Bevel node, its Radius fitted below, on the Normal of the shader (Cycles only; EEVEE has none); for
lines the Wireframe node, whose Size is a line's whole width, in world units or pixels, but which draws every triangle
(not rendered, and not used).

MaxDrop draws a VRayEdgesTex that is the map of a bump slot itself as a Bevel node, its Radius 1.6 times the thickness
(maxdrop-0nh.31). Cycles weighs what lies near more than V-Ray does, so its normal turns late where V-Ray's turns evenly.
The factor is fitted to the 31 samples of FixtureEdgesRound. The setup: a box of 200 x 200 x 50 mm, the camera without
perspective straight above it, 256 pixels over the 40 mm up to the edge, box filter, 512 samples, the node's own samples
as created (4), what feeds the shader's Normal as an emission of 0.5 + 0.5 n; the angle is that of the mean normal (atan2
of its x and z), in Cycles of Blender 5.2. In degrees:

| Radius / thickness | Largest difference | Mean of the 31 | Beyond the thickness (V-Ray 0) | 1.17 units from the edge (V-Ray 41.4) |
|---|---|---|---|---|
| 1 | 16.5 | 4.9 | 0.0 | 40.6 |
| 1.55 | 6.5 | 1.8 | 1.1 | 42.0 |
| **1.6** | 5.7 | 1.6 | 1.3 | 42.1 |
| 1.7 | 4.1 | 1.3 | 2.0 | 42.2 |
| 1.75 | 3.4 | 1.2 | 2.3 | 42.2 |

A larger factor is closer on the 31 samples, but rounds past the thickness, where V-Ray's face is flat: 1.6 keeps that
below 2 degrees with room to spare. The row of 1.6 is the imported material's too, the same for FixtureEdgesRoundPixels.
EEVEE draws the same picture with the node and without it, sharp edges, in Blender 4.2, 4.5 and 5.2, and passes a normal
map's or a Bump's normal through it unchanged; Cycles keeps that normal and rounds the edges over it.

Approximated and counted, with a line that says the node works in Cycles only. A bump amount of 0 builds nothing and says
nothing. A line more, the node still by the thickness: a map on the thickness, roundedCorners_mode other than 0,
roundedCorners_raytraced or roundedCorners_sameObjectOnly other than 1 (Cycles' node looks at its own object only). Not
converted, as before, the first bitmap on its thickness or, without one, "no bitmap below": a VRayEdgesTex in any other
slot, below another map (the rounding goes through some of them in V-Ray, above), as a normal map's bump, in a scene that
renders with Corona, with a thickness of 0 or less.

Seen only in files not committed (116 local scenes hold a class; maps counted as objects of the file):

- VRayDirt, 411 maps in 104 scenes: radius below 10 mm in 133, 10 to 200 mm in 188, above in 90; distribution 1 in
  289, 0 in 113; falloff 0 in 350, 1.5 in 21, 0.5 in 13; mode 0 in 290, 4 in 65, not stored in the 56 of older
  files; same object only in 16; the occluded color the lighter one in many (a mask of the corners); a map on the
  unoccluded color in 161, on the occluded one in 76, on the radius in 37. invert_normal is stored in 406, 1 in two of
  them, both with mode 0.
- VRayCompTex, 105 maps in 19 scenes: operator 0 in 41, 3 in 40, 9 in 12, 10 in 6, 5 in 4, 6 in 2; a multiplier of 1
  or none stored.
- VRayEdgesTex, 86 maps in 25 scenes: width type 1 in 70, 0 in 16; thickness 0.002 to 2, 50 in one scene; radius (10)
  stored as 0 in 49, as the thickness in the others that store it; a map on the thickness in none. In five of the scenes,
  read again with the rule, the 26 maps in a bump slot all give a Bevel node, and the rounding's three parameters (7, 8, 9)
  are the fixture's in 29 of the 30 maps, roundedCorners_sameObjectOnly 0 in the other.

### Real-world scale, measured

realworld_maps (3ds Max 2020, V-Ray 5.2 current, millimeters, gamma off): twelve maps on the tops of four boxes of 200
x 100, a Box with Real-World Map Size on and off, and an Editable Poly under a planar UVW Map with it on and off. Its
sidecar (`tools/fixtures/realworld_maps.ms`) has the colors V-Ray draws at 200 points per map and box. The rule below,
on the UVs MaxDrop makes and the values the file stores, gives every one of them (42 lines of 200; 26 lines are of one
color, a map's tile far larger than the UVs: the others tell the order, the turn and the size). The control, a Checker
without the switch and with tiling 2.5 x 2, changes color at x = 20, 60, 100, 140 and 180 and at y = 25, 50 and 75, as
its tiling says.

- **What the file holds.** The UVGen of a Checker, Bitmap or VRayBitmap (`0x9002` bit 27 set) stores the inverse of the
  size in U and V tiling (80 x 50: 0.0125 and 0.02) and the offset as a length (10, 7), both in system units (not
  committed: 3ds Max shows the size as 1 / tiling, and switching the flag changes neither number). A CoronaBitmap (114
  on) stores the size itself in uvwScale (105: 80, 50) and the offset as a length in uvwOffset (106); the UVGen it also
  has holds the inverse, the offset and the angle as a Bitmap's.
- **The rule.** With (tu, tv) the stored tiling, a CoronaBitmap's the inverse of its uvwScale: (x, y) = S(tu, tv) R(W)
  ((u, v) - offset). The offset is taken off first, the W angle turns about the UV origin and the tiling comes last;
  the 0.5 of a map without the switch is gone: that one is (0.5, 0.5) + S R ((u, v) - (0.5, 0.5) - offset), as
  FixtureRWPlainBitmap, the same stored numbers with the switch off, shows. Tile off draws the image once, from the
  offset to the offset plus the size; with mirror the image at half its width, then its mirror image, share that size
  (FixtureRWBitmapMirror: 10 to 50 and 50 to 90). Outside an image drawn once V-Ray shows the VRayMtl's own diffuse
  color, white here; MaxDrop draws black there, as before, and says so in the report (maxdrop-0nh.34): 120 of the 200
  points on FixtureRWBoxOn, and on the other three boxes, whose tops lie outside the image, all of them. Under Corona
  and in another slot it is not measured.
- **The object's switch** changes the UVs alone, never how a map reads them: lengths in system units from the face's
  corner on a primitive. Under a planar UVW Map of 200 x 100 they stay divided by its size and only lose their 0.5. A
  map of 80 x 50 on UVs of 0 to 1 therefore shows one point of a tile over the whole face, and FixtureRWBitmapTiles,
  the switch on with tiling 2.5 x 2, tiles such UVs from their origin.
- **A CoronaBitmap's order** is measured with it: turned first, then tiled (S R), with the switch on
  (FixtureRWCoronaTurned) and off (FixtureRWCoronaPlain, 2.5 x 2 with W 30: 0 of 200 points wrong per box; tiled first,
  what MaxDrop drew before maxdrop-0nh.17, 71).
  So is a Bitmap's with the switch on (FixtureRWBitmapTurned), and the offset's place before
  the turn.

| Map | Stored | Color changes along y = 12.75 on FixtureRWBoxOn, to half a unit |
|---|---|---|
| FixtureRWChecker | 0.0125, 0.02; offset 10, 7 | 10, 50, 90, 130, 170 |
| FixtureRWBitmap; FixtureRWCorona | the same; 80, 50 | 10, 30, 50, 70, ... 190 |
| FixtureRWBitmapOnce | the same, U tile off | 10, 30, 50, 70, then nothing from 90 |

Not committed: the same picture in a scene in inches (a size of 80 inches on a box of 200 inches), and under Corona 12
for the Bitmap, the VRayBitmap and the CoronaBitmaps, turned or not (the points off the rule, at most 9 of 200, all
within 1.5 units of a cell border).

*MaxDrop* places a Bitmap, a VRayBitmap, a Checker and a CoronaBitmap with the switch on by this rule (maxdrop-0nh.17:
`placed_uv` and the builder's `uv_transform`, about `Mapping.pivot`, 0 with the switch and 0.5 without);
`tests/unit/test_texmaps_realworld.py` holds it against every point of the sidecar, and every half unit along its two
lines (one sample of 600 off, on the edge of a turned cell of FixtureRWCoronaPlain). What the rule is not measured for
is tiled about the tile center, with a line in the report: the switch with a U or V angle, in the plane VW or WU, in
environment mapping, on object or world XYZ or the vertex colors, on a Gradient, and a CoronaBitmap whose size is not
stored, not a finite number or 0 (below 1e-30). A material's displacement slot is placed as its other slots, so that the
relief stays on the picture (the slot itself is not measured); a displacement modifier refuses such a map.

Seen only in files not committed (43 local scenes; maps counted as objects of the file): 708 maps with the switch on,
626 Bitmaps, 53 VRayBitmaps of the older name VRayHDRI, 11 CoronaBitmaps, 7 VRayBitmaps, 5 Tiles, 3 CoronaMixes, 2
Checkers and a Gradient. 560 store tiling 1 x 1, 121 less, 27 more; 4 have an offset, 16 an angle, 2 a tile off or
mirrored. Nearly all are on meshes whose UVs run from 0 to 1 or so, not on real-world UVs. The 11 CoronaBitmaps store
uvwScale and UVGen as the fixture's do (105 of 150 beside 0.006667, 25.4 beside 0.03937).

## Asset metadata

- The files a scene names are listed in the stream `FileAssetMetaData3` (every fixture; empty, 0 bytes, when the
  scene names no file). Records follow each other with no header and no count; a string is a `u32` count of
  UTF-16 units (the NUL not counted), the units, then a UTF-16 NUL, present also for count 0. A record: the
  16-byte asset id, the asset type (`Bitmap`), the path as stored, and a third string, empty in every fixture.
  vray_maps: 7 records, standard_physical: 1, texmap_rules: 22, corona_maps: 13, corona_light: 3, corona_layered: 1,
  vray_texmaps: 12 (`reader/assets.py`, `tests/unit/test_assets.py`). A CoronaBitmap's file is the asset id in its
  parameter 101 (`filename`, type 9), a VRayBitmap's in its parameter 0 (`HDRIMapName`, type 9).
- Two more asset types: `Photometric`, an IES file (lights_photometric, corona_lights), and `ExternalLink`, the file
  of a [proxy](#proxies) (proxies).
- A Bitmap's file is the asset id in its parameter 13 (`bitmap`, type 16, block 0, see the ParamBlock2 value
  types above); its `fileName` (16) is transient and not stored. The id's record holds the file name 3ds Max
  reports as `fileName` (oracle) for every Bitmap of vray_maps and standard_physical.
- A file without such a stream keeps the paths in the parameters. No fixture shows it (no program at hand writes one;
  `tests/unit/test_assets_in_block.py` builds the bytes); seen in 71 local files, 68 of 3ds Max 2009 (`11,0` in 64, `11.0` in 4, root
  container `0x2011`) and three that state no version (`0x200E` twice, `0x2004`), with 296 Bitmaps in 70 of them, all
  of one form:
  - a Bitmap's parameter 13 is set, and the `0x0003` after it holds `0x1201`, `0x1230` and `0x1240` where newer files
    have `0x1201` and `0x1260`: `0x1230` is the path, UTF-16LE without a NUL as the file's names are (288 bare file
    names, 8 absolute paths), `0x1240` the name of the file type. In 11 a `0x1250` with the same three follows, its path
    the same;
  - its parameter 16 is stored and repeats the path in 8-bit text (288 of 296, each time equal; none in the 8 with an
    absolute path). The reader takes `0x1230`;
  - a parameter of type file name holds the path in place of the asset: an `i32` byte count, then the text, 8-bit with a
    NUL (VRayHDRI, today's VRayBitmap, parameter 0: 3 maps; the V-Ray renderer's own files, not read). No light with a
    web file and no proxy is in these files; theirs would be read by the same rule.

  A renderer's file parameters hold text in files with a stream too (UTF-16 in `0x100E` entries): there the reader
  takes assets only.

## Strings of older files

`maxdrop/reader/strings.py`; `tests/unit/test_strings.py`.

- saved_as_2017, saved_as_2018 and saved_as_2019 (3ds Max 2020, Save As 2017, 2018, 2019) hold their node,
  material and layer names with U+00F6, U+00E4 and U+4E2D as every 3ds Max 2020 file does: `0x0962` and `0x4001`
  UTF-16LE, the layer's `0x1010` UTF-8. Their summary says `3ds Max Version: 22.00` and `Saved As Version` 19.00,
  20.00, 21.00; both summary streams record code page 65001.
- Corpus scene A (3ds Max 2015 saving in the 2012 format) has UTF-16 names too (every `0x0962`, `0x2042` and DLL
  name has a zero in each odd byte), and the root container `0x2014`: the saved-as version and the root id do not
  tell an 8-bit file, the version that wrote it does.
- The reader decides by the writer's `3ds Max Version`: 15 (3ds Max 2013, the first Unicode version) or more is
  UTF-16, whatever the names look like. Below 15, or without a version, the DLL file names (`0x2037`) and class
  names (`0x2042`) vote: an 8-bit name ends with its only NUL, an ASCII name in UTF-16 has a 0 second byte and an
  even size, any other name (not ASCII, one letter) abstains. Below 15 the file is 8-bit unless the names say
  UTF-16; without a version, UTF-16 unless they say 8-bit.
- The strings inside ParamBlock2 entries follow the entry's id, not the names: 8-bit with a NUL in a `0x000E` entry
  (997 of 997, types 8 and 9, in the 71 files without asset metadata and in files in the 2012 format, corpus scene A
  among them), UTF-16LE with a NUL in a `0x100E` entry (5,648 of 5,648: the fixtures, the corpus and local files).
- The 71 local files of 3ds Max 2009 and older ([Asset metadata](#asset-metadata)) have UTF-16 names, by the vote; one
  records an 8-bit code page (1250), the others none. A file with 8-bit names has not been seen.
- An 8-bit string is cut at its first NUL and decoded with the code page the summary records (property 1 of
  DocumentSummaryInformation, else SummaryInformation) when it is a Windows ANSI code page, else as UTF-8 when it
  is valid UTF-8, else as cp1252; the import option Text Encoding overrides it. The layer name and the ParamBlock2
  string values follow the same rule in an 8-bit file, and so do the strings of `0x000E` entries in any file (without
  the code page and the option when the file says it is of 3ds Max 2013 or later).

## Open

Not shown by any fixture yet, so not stated above:

- Of VRayLight ([VRayLight](#vraylight)): size2, a plane's, disc's or sphere's texmap, the light units of a
  scene unit other than millimeters (the rules
  scale lengths by the unit; the fixture is in millimeters), an animated parameter (its default is taken).

- Asset metadata seen only in the corpus (`assets.py` relies on it): scene A (saved as 3ds Max 2012) has
  `FileAssetMetaData2` instead, its records without the third string (155 records: `Bitmap` and `Photometric`);
  in scene B's `FileAssetMetaData3` the third string is the absolute path 3ds Max found the file at when saving
  (167 of 168 records, the same file name as the stored path, which is a bare file name there; empty for the one
  stored as an absolute path).
- Parameter blocks seen only elsewhere (`pblock.py` relies on them):
  - entries in `0x000E` instead of `0x100E`, same layout but for their 8-bit strings, in corpus scene A (saved as 3ds Max 2012); scenes A and
    B walk without an issue: 726 and 560 materials and maps, 33,543 and 41,274 stored parameters;
  - not known: the fourth `u32` of an entry, the third `u16` of a `0x0013` record,
    `0x0005` of the old ParamBlock and its `0x0004` on other blocks than a primitive's, and the value layout of the types no file has shown (the reader
    keeps them as raw bytes).
- Of the primitives' old ParamBlock ([Primitives of files in the 3ds Max 2017 format or
  older](#primitives-of-files-in-the-3ds-max-2017-format-or-older); the fixture there is a save of 3ds Max 2020): a bool
  for a Cone's smooth, in one local file (MaxDrop reads it as the int, checked on made-up bytes), and which entries have
  the empty `0x0004` in files an older 3ds Max wrote (MaxDrop does not read the mark).
- Other root container ids, by the version a file says it was saved as (maxdrop-0nh.2): `0x2012` (12.00), `0x2014`
  (14.00, corpus scene A), `0x2017` (15.00), `0x2019` (16.00), `0x2021` (18.00); `0x2011` in files of 3ds Max 2009,
  `0x200E` and `0x2004` in files that state none. The 64-bit chunk header (size 0, then a `u64`) in large files.
- Files of 3ds Max 2010 to 2012: none has been read (of 3ds Max 2009 and older 71 have:
  [Asset metadata](#asset-metadata), [Strings of older files](#strings-of-older-files)). Names in 8-bit text: no file
  has shown them. Taken from the 3ds Max SDK of those versions and checked only on synthetic chunks: the 8-bit names
  and their NUL, the code page the summary records (the machine's ANSI code page is assumed), the layer name in the
  same code page. Their FileAssetMetaData strings are still read as UTF-16, and an older `ClassDirectory` stream
  as `ClassDirectory3`.
- Of shapes ([Shapes](#shapes)): a rectangular section on a
  curve that is not flat in XY (Blender's twist and 3ds Max's may differ: an issue), the section angle's sign on
  other directions than +X, a rectangular section of width or length 0 (not drawn, an issue), the angle of a round
  section (not drawn); the `f32` and the last `u32` of a knot, `0x2904`, `0x1070` of the
  BezierShape and `0x2150` (on some Editable Splines and Lines); the other shape classes, which stay placeholders:
  Section, NURBS curves...
- Of Text: the older layout's line ends, widths and placement (no file made here has it, so nothing of 3ds Max's to
  compare with); the upper bits of `0x1035`'s last byte (as a signed byte -8 in the fixture, 0 and -88 too in files
  not committed), `0x2000`, `0x2010` and `0x2020`. A Star with both radii 0 and fillets, where 3ds Max leaves its
  fillets' knots on +X. Of Helix, Star and Donut: their `0x7FC2`.
- Of [ChamferBox and ChamferCyl](#chamferbox-and-chamfercyl): whether the 0.005 of the fillet's limit follows the system
  unit; how a ChamferBox came to be stored with a fillet past half its length (4 local ones); a MeshSmooth above either.
  Of the Slice of a Cylinder or Cone ([Primitives](#primitives)): the UVs of the 36 scratch ones that differ.
- Of a modifier stack ([Modifiers](#modifiers)): `0x204B`, `0x2501`, `0x2502`, `0x2513`, and `0x2512` of other
  classes than Edit Spline, Edit Mesh, Edit Poly and Skin; how the gizmo controller combines with the context matrix
  on the classes no fixture shows it for (shown for UVW Map, Symmetry, the FFDs and XForm); a context without
  `0x2510` made otherwise than by Reset XForm; a modifier without `0x39BF` (4 of 74 modifier objects in scene A, 3
  of 46 in scene B, stack_rest's Physique: read with every switch on and the class name; where such a modifier keeps
  its switches).
- Of Smooth and FFD 2x2x2 ([Smooth and FFD 2x2x2](#smooth-and-ffd-2x2x2)): how prevent indirect smoothing assigns
  the groups (stack_deform shows only a case where every edge over the threshold is hard; a probe with the four
  quads around a raised vertex folded found 2 of the 4 edges over the threshold hard; stack_bases' folded grid 12 of
  13); the normal of a non-planar polygon of an Editable Poly for the threshold (stack_bases shows triangle meshes
  and planar primitives); an angle equal to the threshold; FFD point controllers (animated points) and how they
  combine with `0x0200`; `0x0400`, `0x0300` and the byte of `0x2700`.
- Of the FFD family ([The FFD family](#the-ffd-family)): all vertices on FFD 3x3x3 and 4x4x4 (shown on FFD 2x2x2
  only), `0x0500` and the `0x0400` of FFD(box) and FFD(cyl), an axis of no extent and a box not stored on the
  classes but FFD 2x2x2, a box not stored under a context that is not the identity, coincident points on an end
  segment of FFD(box) or FFD(cyl) (the mirror has no plane), FFD(box) and FFD(cyl) above a sub-object selection.
- Of XForm ([XForm](#xform)): one above a sub-object selection passed up the stack or a soft selection, an animated
  gizmo or center, a context with a scale, its `0x2150`.
- Of Edit Spline, Edit Mesh and Edit Poly ([Edit Spline, Edit Mesh and Edit
  Poly](#edit-spline-edit-mesh-and-edit-poly)): a context matrix with a scale (stack_contexts: rotation and
  translation); Edit Spline's `0x1020` values, the last `u32` of its records, a record whose output is not its own
  vertex, several input splines and how a partly mapped edit (some records `-1`) evaluates; Edit Mesh's `0x2740`
  (beside the panel's state), the records of Turn, Divide and a face made in Create mode (command modes), the map
  records of a channel other than 1 (vertex colors, several texture channels: where their `0x0320` to `0x033B` go),
  vertex data other than the weight (bit 0 of `0x0340`), a record whose index names a made vertex or face (every
  edit of a made element in stack_emesh changed the record that made it), a made vertex deleted while its face stays
  (`0x0170` counts the incoming vertices only); Edit Poly's operations that change the topology (the ids of the
  table but 53, 70, 69, 30 and 11: replayed by no proof; 41 is shown), the ids read from the interface alone and the
  operations not read (Attach, Target Weld Edge, Turn Edge, Hinge From Edge, Extrude Along Spline: command and pick
  modes), a delete of edges or vertices (54, 10), its parameters 14, 71, 36, 120, `0x0440`, `0x0450` and `0x0240`,
  the 52 bits of FixtureEPFlip's `0x0210`, map channels other than 1, several transforms before one commit (one
  record or several), an empty selection for an operation other than 41 and 70, a transform after a topology
  operation other than 11, a hidden polygon deleted or flipped, an Edit Poly under a context matrix other than
  stack_contexts' turned and moved ones. On other bases ([On other bases](#on-other-bases)): 3ds Max's vertex and
  triangle order of a Box other than 2 x 2 x 2 segments and of the other primitives, the triangles of an extrusion's
  caps (shown for one Rectangle) and the side faces of another extrusion than one closed spline in one segment, an
  Edit Mesh on an Editable Poly with dead elements, a base with a dead face but no dead vertex, a quad cut along
  `(2, 0)` or `(3, 1)` and a polygon of more than 4 corners below an Edit Mesh.
- Of a sub-object selection ([A sub-object selection below](#a-sub-object-selection-below)): the pairs stack_select
  does not show (an FFD over a face selection, a Smooth or a UVW Map over a vertex selection, the edge, border and
  element levels, the other modifier classes); of a soft selection ([A soft selection](#a-soft-selection)): its
  weights (falloff, pinch, bubble, distance along edges, affect backfacing; the Editable Poly's `0x0200` and
  `0x0210`), how a modifier weighs them and how its context is fitted, the switch at object level (not used:
  everything is passed up), a Smooth or a UVW Map over a face selection with it on (refused as any other), where
  Editable Mesh, Edit Mesh and Edit Poly keep falloff, pinch and bubble, a file saved by a 3ds Max before 2017 (does
  it store the switch: one that does not is refused); an Edit Mesh or Edit Poly at object level above a base left in
  a sub-object level (does it pass the base's selection on); a modifier added at object level whose object is put in
  a sub-object level afterwards (its context stays the object's box); another modifier between the object that keeps
  the selection and the one under test; the flags `0x4` on every face of stack_select's two Editable Poly Smooth
  bases (not decoded).
- Of the rest-pose modifiers ([Attribute Holder, Skin, Morpher and Physique at
  rest](#attribute-holder-skin-morpher-and-physique-at-rest)): a Physique attached to bones (no script route in 3ds
  Max 2020), its `0x2703` and its context's `0x2512`; a Skin with several bones (which reference slots and chunks
  repeat per bone), its weights (`0x0490`), its blocks and other chunks, a bone that is not a Bone object, a skinned
  node moved without its bone, a pivot moved after the binding (the rule then uses the object matrix at frame 0, not
  measured), an object offset that scales, shears or mirrors (MaxDrop gives the plain line); a Morpher with several
  targets on one channel (progressive morph), an animated channel or limit, limits whose Minimum is above their
  Maximum, `0x0150`, `0x0130`'s second and fourth values, `0x0180` to `0x0195` and its slot 0 block's parameters 3
  to 5; the Attribute Holder's `0x0010`; the custom attribute's own data.
- Of Noise ([Noise](#noise)): the permutation of 512 its `noise3` reads (the gradient table and the rule are
  reproduced; the permutation only by copying it out of 3ds Max, which MaxDrop does not do); Animate Noise on (phase
  and frequency); a fractional iteration count; the gizmo turned or scaled, gizmo and center moved together; a
  context other than the identity (a Noise shared by several nodes, as stack_basic's); a Noise above a sub-object
  selection; a Noise on a shape.
- The meaning of bit `0x800` and the other flag bits in `0x0960`.
- Of a node's `0x0A28`: the display mask (its first `u32`) and the bits of the render mask other than `0x8000`,
  `0x400` and `0x200`.
- Layers: the layer name's encoding in a version other than 3ds Max 2020 (the reader replaces bytes that are not
  UTF-8).
- System unit types 1, 2, 5, 6 (feet, miles, meters, kilometers) and a scale other than 1: taken from the 3ds Max
  SDK, no fixture has them. A `Compressed` part in General (instead of `Uncompressed`) is assumed for a compressed
  file.
- Geometry seen only in the corpus (scenes A and B, every Editable Mesh and Poly decoded, vertex and face counts
  equal to the oracle on every node; `geometry.py` relies on them):
  - dead Editable Poly records (their layout, a dead vertex with its edges and faces, is in a fixture now:
    stack_bases, [Geometry](#geometry)): polyop.getNumVerts and getNumFaces count them, so
    `MeshData.stored_vertices` / `stored_faces` do; the arrays leave them out. Seen only here: the map face of a
    dead face keeps its old degree;
  - mask bit `0x01`: a `u32` of face flags, the first field after the mask (before `0x08`). Values on live faces
    `0x1` (selected: [A sub-object selection below](#a-sub-object-selection-below)), `0x8`, `0x20`, `0x40000`, ...:
    not decoded, only bit `0x2` is used. No mask bit other than `0x01`,
    `0x08`, `0x10`, `0x20` occurs: `geometry.py` refuses one;
  - Editable Mesh map channels `-2`, `-1`, `0` (alpha, illumination, vertex color) besides `1` and up, `0x0956`
    before several channels and `0x23A0` after them (not map data), and triangle flags `0x0`-`0x7` and `0x40`-`0x47`
    in the low bits (1, 2, 4: the edge from corner 1, 2, 3 to the next is visible: `MeshData.hidden`, used by [The
    polygons a smoother subdivides](#the-polygons-a-smoother-subdivides); `0x40` not decoded);
  - other Editable Poly chunks (`0x0200`, `0x0210`, `0x0300`): not read; the selection chunks and bits are in
    [A sub-object selection below](#a-sub-object-selection-below) (vertices and faces are read, edges not).
- Controllers seen only in the corpus (scenes A and B, compared with their oracle; `reader/controllers/` relies on
  them):
  - a Bezier Float with its `0x2501` directly in the object, not in `0x7127` (under ScaleXYZ, list weights);
  - list weights held by controllers (Bezier Float) in the list block's reference slots, with weights 1 and 0;
  - every keyed controller of a transform has a `0x2500` interval holding time 0 (scene A 259, scene B 326, and 450
    forever with one key). Three Bezier Scales, interval `(0, 0)`, have a key at time 0 whose value differs from the
    saved value (by under 2 %): the oracle agrees with the saved value, which the interval rule picks. One Bezier
    Float with the empty interval `(-2^31, -2^31)` and its one key at 16000 is a Noise modifier's, not a
    transform's: its phase ([Noise](#noise): stack_noise's phase controllers hold two keys, 0 at tick 0 and 16000
    at tick 16000, and Animate Noise off leaves the phase unused); what one key does with Animate Noise on is not
    known;
  - Look At `(0x2006, 0)` on a camera and a light of each scene: evaluated as [Look At](#look-at) says, their
    world matrices equal the oracle's (all 662 nodes without modifiers of scene A, all 2,042 of scene B).
- Controllers no file shows yet (`reader/controllers/` assumes them): a controller without `0x2500` (none in the corpus
  or the fixtures; its value chunk is used, with an issue when several keys animate it); a free Bezier handle of a
  negative length (3ds Max turns a third into frames when a handle is freed: linear, an issue); a frame rate other
  than 30 fps in a fixture (a probe at 25 fps shows it) and one that does not divide 4800 (seen: 24, 25, 30 and 60;
  ticks per frame taken as 4800 // fps); scale keys whose axis quaternions point apart (no probe
  stored such a pair: linear, an issue); between two TCB Rotation keys a turn within 10 degrees short of a
  revolution, a turn about no axis or a negative stored angle (none stored: squad up to the gap, past it an issue),
  between two Linear Rotation keys a pair within about 5 degrees of a
  revolution (1 + dot from 5e-7 to 1e-3), between two Smooth Rotation keys opposite quaternions or controls (3ds Max
  stored none: linear, an issue each); the bare Euler orders 1 to 5 and 100 (read as the SDK numbers
  them: 1 = XZY ... 5 = ZYX, 100 = XYZ); the Euler orders 106 to 108 (an issue).
- Controllers the probes of maxdrop-6n0.6.12 left open (3ds Max 2020): a Scale List weight other than 100 % after an
  entry along a turned axis, and a Scale List average of turned scales (no rule tried fits: an issue each); Loop
  that reads a time outside the keys over a range moved off them other than wider on both sides (Loop on one side
  only, a range shifted past a key), and the types switched off beside a moved range (not probed: as Cycle and
  Constant, an issue); MAXScript's #identity type (0: the controller reads zero; an issue); an animated or
  unreadable Average switch (read as off, no issue) and an animated weight of a list with Average on (not probed:
  read as the stored ones).
  A file saved by a script that never evaluated a Bezier controller after its keys changed keeps stale smooth and
  auto tangents (a smooth key read as flat, 0.31 off at frame 0 in a dry run); 3ds Max computes them on evaluation,
  so a file saved from the user interface holds current ones, and the fixtures evaluate every node before saving.
- The Falloff mix curve in other formats ([The Falloff mix curve](#the-falloff-mix-curve); maxdrop-em3.130), seen
  only in files not committed: falloff_curve's script saved by 3ds Max 2020 as 2017, 2018 and 2019 (formats 19000,
  20000, 21000) stores every curve as its 3ds Max 2020 file does (`0x2035`, `0x204B` (not decoded), `0x1000`, one
  `0x1030` per point holding a 28-byte `0x1000`, `0x1020`, `0x1040`), the same points, handles and flags; loaded
  again in 3ds Max, `ICurve.GetValue` gives the same values in all four. Corpus scene A (3ds Max 2015 saving in the
  2012 format, 60 Falloffs, 34 with an edited curve of up to 5 points) and scene B (3ds Max 2020 saving as 2018, 23
  Falloffs) read with the same layout, every curve; scene A saved again by 3ds Max 2020 gives the same points.
  Point flags seen there besides the fixture's: `0x1`, `0x11`, `0x103`, `0x110`, `0x113` (MaxDrop does not use the
  flags). Not known: the layout written by a 3ds Max newer than 2020.
- Of the environment ([Environment](#environment)): a Bitmap's V offset, mirror and real-world scale in it or on a dome
  light (a line; as its tiling and angles, which do count, not drawn); a VRayBitmap in this slot, none in a fixture;
  a Skylight under a renderer other than Scanline, V-Ray and Corona;
  what else no render measured: the end of [Environment, measured](#environment-measured);
  the V-Ray renderer's parameters 230 and 380 (its log file names), which the read-back left empty
  while 3ds Max shows `%TEMP%` names the file's bytes also hold (where they are stored is not traced), and 378 (a
  string), none read where 3ds Max shows an empty string.
- Of the daylight ([Daylight, measured](#daylight-measured)): no fixture holds a VRaySun of sky models 0 to 3, in color
  mode 1 or 2, or at or below the horizon (its rules are tested on made-up values), nor two suns
  under one VRaySky (the last one made was rendered, in scenes that are not committed); the sun under more ozone at
  other heights than 45 and 10 degrees, and under a turbidity with the sun below 5 degrees or outside 2 to 20; the sun
  of sky models 0 to 2 at other heights than 45 and 10 degrees (model 3's is used); a sun in color mode 1 below the
  horizon; the settings of the sky V-Ray draws without a VRaySun; a VRaySky under Corona;
  what else no render measured: the end of that section, and for Blender's side the end of [Blender's Sky Texture,
  measured](#blenders-sky-texture-measured).
- Of the exposure control ([Exposure control](#exposure-control)): V-Ray's mode 106 constant (0.093897, the
  same in exposure_vray) and the Physical Camera one's (526.49) are measured, where they come from is not known; why
  under the global value V-Ray takes a Physical camera's white balance for some of its types and the control's for
  others; what no render measured: the end of that section.
- Of Corona ([Corona lights](#corona-lights)): `bg.source` 3 (renders as 0; whether Corona ever writes it); the
  operators no fixture holds (Curves, LUT, Vignette, Tint, Advanced Filmic, Tone Curve and the others of Corona's
  list); how a CoronaCam stores its own exposure and its tone-mapping override (no fixture holds a CoronaCam);
  Photographic Exposure under a VRayPhysicalCamera without an exposure of its own and in a view through no camera; an
  exclude or include list that holds nodes (none seen in a file: its reading is tested on made-up values); a
  cylinder's light with a narrow IES file (lower than its open tube accounts for); by what rule Corona takes one of
  several CoronaSuns before it stores the name; the size of a CoronaSun's disc, and the realistic sun under a turbidity
  outside 1.7 to 5 or, at other heights than 45 degrees, other than 2.5; what else no render measured: the end of
  [Corona lights, measured](#corona-lights-measured).
- Of proxies ([Proxies](#proxies)): of the older `.vrmesh` layout ([The older .vrmesh
  layout](#the-older-vrmesh-layout)) the box of the preview's record, and whether an older V-Ray wrote it otherwise than
  in the 153 local files; how far a preview is what 3ds Max displays of its file; what V-Ray does with a material ID
  below 0 or above 65535; the channels 997 and 1997 (3ds Max 2020 has no map channel -3, and V-Ray's mesh shows none). A
  `.vrmesh` version other than `0x1000`; what channel flag `0x400` means, the word after a channel of no elements, how
  the last 1 to 3 bytes of a channel enter its sum, the last 8 bytes of channel 3 (0, but an `i32` 1 on the sphere of
  `proxy_voxels.vrmesh`), the 0 and the 1 between the names of channel 8 and the two 0 of an object in channel 12, what
  the values of `anim_type` do and whether V-Ray moves a frame on by channel 7 or by the step from the frame before (the
  fixture's box grows evenly: both give the same), the channels of a point cloud (10, 100, 200, 300 and 3000 upwards)
  and of hair; an Alembic file named by a VRayProxy; the names behind `display` 5 to 7; a `.cgeo` version other than 8,
  one with hair, a snapshot stored without its faces (`u8` 0), what the flag after the head says.
- Of displacement ([Displacement](#displacement)): VRayDisplacementMod's useAverage, vectorDisplacement, its 2D type
  with useObjectMtl; the V-Ray slots while *Override Max's settings* is off (measured, no rule found); how Corona
  weights the sides at a vertex they share, other than at a box's corner; its uneven node scale for a move along X or Y;
  what V-Ray's edgeLength and the modifier's other parameters without a rule change; two displacement modifiers on one
  object, and one that is off in the viewport only; the material's map under a VRayDisplacementMod whose range is not
  0 to 1; how either renderer reads a height map with the scene's gamma off; the slot of a Standard material with a
  shader other than Blinn, and every pairing of material and renderer that no fixture holds; a map other than a
  VRayColor (V-Ray) or a CoronaColor (Corona) that comes to one color, in a slot.
- Of proxies, besides the item above: what a Corona proxy's `subMeshesVisibility` holds and what the VRayProxy's lists
  of objects shown leave out; to which snapshot a `.cgeo`'s partial one refers, and the encoding of the names in its
  head.
- Of a CoronaLight, besides the item above: whether one of cylinder shape blocks the light of others, and whether the
  node's object offset moves the light.
- Of [compound objects](#compound-objects): the older Boolean's bit `0x2` of `0x0100`, `0x0140`, `0x0142` and `0x0144`,
  an operand A moved off the identity; of its build in Blender ("In Blender") the result's UVs, smoothing and faces,
  coplanar, open or self-intersecting operands, a UVW Map, Shell, Symmetry or smoother above it, and the time Exact
  takes on operands of more than 1,440 faces; what 3ds Max makes of a ProBoolean's mesh under any modifier; ProBoolean's
  `u32` per operand, `0x0140` to `0x0142`, the other bits of its `0x0100`, its operations 3 to 6; the newer Boolean's
  operations other than union and subtraction, its options, `0x012C` and `0x0140`; an animated operand; everything of a
  Loft (no file of 3ds Max's own to compare with).
- Of [VRayPlane and Point](#vrayplane-and-point): a VRayPlane's UVs, and what V-Ray does with a displacement on its
  material; how long a Point of a given `size` is drawn (its bounding box in 3ds Max is a point's, 0.02 wide).
- Of [Particle Flow](#particle-flow): how a test names the event it sends particles to (no fixture holds a test; the 17
  local ones, Collision, mP Collision and Speed Test, name no node in their block); PF Source's block 6 parameter 5
  (empty in the fixture, the event in one local scene); PFEngine's `0x03E9`, ParticleGroup's `0x03E8` and `0x03E9`,
  Event's `0xC56F`, Particle View's `0x19C8`, `0x19D2`, `0x19DC` and `0x19F0`; the classes other plug-ins or other
  versions of 3ds Max than 2020 register (the local scenes, root ids `0x2011` to `0x2025`, show none outside the
  family); whether a chunk other than a reference or a block parameter (a NodeMonitor's) names a node of a flow.
- Of [Tiles and the ramp's curves](#gradient-ramps-curves-tiles-speckle-smoke-splat-and-stucco): the noise of a Gradient
  Ramp, the factors of a Tiles' variance and the four 3D maps as formulas; Tiles' Random_Shift, Holes and
  Edge_Roughness, its Color_Variance, how far its Fade_Variance spreads at another value than 0.4, and an angle on its
  coords with unequal tiling; the direction V of the ramp's Normal type in a perspective view and its back faces; the
  ramp's parameter 9 (4 in every file) and what a Source Map does; a ramp with the gamma on; which of two different
  flags at one position comes first.
- Of [V-Ray's utility maps](#vraydirt-vraycomptex-and-vrayedgestex-measured): what V-Ray 5.2 does with a VRayDirt whose
  file has no mode (24) but invert_normal 1; its modes 1 to 3 on a surface that reflects, environment_occlusion,
  thin_mode, the streaks, ignore_for_gi; whether a VRayDirt in another slot than a light material's differs; VRayCompTex's
  operators 7, 8, 11 and 12, its alpha in other slots than the diffuse one, a divisor of 0, an image's alpha as source
  B's and the map under Corona; the Output part of a VRayDirt; VRayEdgesTex' roundedCorners_mode 1 and 2, its rounding
  of angles other than 90 degrees and of an inner corner, and across two objects, and how its thickness scales in a file
  of another unit than millimeters (taken as a length in the file's unit).
- Of [real-world scale](#real-world-scale-measured): a U or V angle with it, a W angle on a Checker or a crop with it
  (both drawn by the rule), a Bitmap without it with unequal tiling
  and a W angle (its turn about the tile center is the Checker's and the CoronaBitmap's), a UVGen's planes other than
  UV, and the procedural maps other than Checker (Tiles and Gradient are seen with it in local files); a map with it in
  the environment, on a dome light or in a displacement slot (a material's: drawn by the rule all the same).
- Of [a map behind a Color Correction in the environment](#a-map-behind-a-color-correction-in-the-environment-measured):
  a Bitmap in screen environment mapping, what 24 local scenes have in the slot, 21 of them behind a Color Correction; a
  Color Correction there with the gamma on, over a VRaySky, or with advanced lightness; RGB Tint, Output, Mix and
  CoronaColorCorrect there.
