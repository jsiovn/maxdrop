# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The scene description: the nodes of a .max file with their transforms and meshes, in meters, ready for build/.

    desc = read(path)                   # the file's own system unit; read(path, meters=0.01) overrides it
    desc.nodes                          # NodeDescription per node, pre-order: a parent before its children
    desc.meshes[node.mesh]              # MeshDescription, shared by the nodes of one base object
    desc.curves[node.curve]             # CurveDescription of a shape node, shared the same way
    desc.lights[node.light]             # convert.lights LightDescription of a LIGHT node, shared the same way
    desc.cameras[node.camera]           # convert.cameras CameraDescription of a CAMERA node, shared the same way
    desc.dome                           # convert.lights DomeDescription of the first dome light that is on, or None
    desc.world                          # convert.environment WorldDescription: a source per kind of ray, or None
    desc.camera                         # the node index of the scene camera, None without a camera
    desc.exposure                       # convert.tonemap Exposure of Corona's tone mapping, or None
    desc.view_exposure                  # the stops the scene's view exposure takes, None to leave it
    desc.render                         # convert.cameras RenderSettings (render size), None when not stored
    desc.placeholders                   # Counter: class name -> nodes built as an empty
    desc.particle_flow                  # Counter: class name -> nodes of a Particle Flow, not in desc.nodes
    desc.booleans[node.index]           # BooleanDescription of a Boolean's node (its operands' meshes), or the reason
                                        #   there is none
    desc.layers                         # LayerDescription per layer that holds a node, a parent before its children
    desc.selection_sets                 # SelectionSetDescription per named selection set: its name, its nodes' indices
    desc.unknown_controllers            # Counter: controller class name -> times met
    desc.issues                         # [(node object index, None for the whole scene or a scene-level label
                                        #   such as ENVIRONMENT, reason)] for the report
    describe(scene, meters, cancel=stop.is_set)   # Cancelled once cancel() holds: asked between two nodes and
                                                  #   inside a large mesh (reader.geometry.CHECK_EVERY)

Matrices are Blender's convention: 4x4 tuples of rows, a column vector p becomes M @ p, the translation is the
last column. The reader's row-vector matrices are transposed here. node.matrix is the local matrix (relative to
the parent's node transform), node.world the world matrix; both are the node transform (Max's pivot), so a
child placed relative to its parent lands where 3ds Max puts it. The object offset (where the object sits
relative to the pivot) is baked into the mesh vertices instead, which is why a mesh is keyed by (base object
index, offset): instances share one mesh as long as their offsets agree, which is the usual case. An offset with
a negative determinant reverses every polygon's loops, so the normals stay outward.

`meters` (per file unit) scales vertex positions and every translation, never a rotation or scale. Z is up in 3ds
Max and in Blender: no axis change. mirrored flags a world matrix with a negative determinant; Blender renders
such an object with outward normals by itself, so nothing is flipped for it.

Smoothing groups become flat faces (no group) and sharp edges: an edge is sharp where two of its faces share no
group, never on a boundary; on an edge with more than two faces any such pair decides, and past MAX_EDGE_MASKS
distinct masks the edge is sharp (a file can put any number of faces on one edge). Faces Blender cannot hold (a
vertex used twice, the vertex set of an earlier face) are left out and reported. UV layers: every map channel >= 1, ascending; channel 1 is "UVMap", channel n
"UVChannel_<n>"; the w coordinate is dropped.
Blender holds mesh positions in single precision: a mesh whose positions (offset and meters applied) are past the
largest float32, inf or NaN is an EMPTY placeholder (an issue, on the first node of its key), as a curve or a
primitive (an extruded shape is drawn as its curve); a mesh light's emitter is then not built. A U or V coordinate
that is not a number (inf, NaN) becomes 0 (an issue): stored UVs do not depend on the positions, so the mesh is
kept, as a UVW Map's refused UVs keep it.

A shape (reader.shapes: Line, Editable Spline, Rectangle, Circle, Ellipse, Arc, NGon) becomes a CURVE, keyed and
shared like a mesh, its offset baked into the knots: one Bezier spline per spline, Max's in and out vectors as the
left and right handles, each spline with its segments' material IDs (SplineDescription.material_ids: the first
one is the spline's, convert.materials gives it its slot). A segment 3ds Max draws straight (segment type line)
gets handles a third of the way along its chord, whatever the stored vectors.
Resolution: 3ds Max's steps + 1 segments per Bezier segment, ADAPTIVE for
an adaptive shape. A shape that renders (Enable In Renderer) gets a round bevel of its thickness (Max's thickness
is the diameter) with about as many sides, or with a rectangular section a section: the rectangle width x length
turned by its angle, which build.curves makes a bevel object of, capped at the ends of an open spline as 3ds Max
caps it (on the shapes_more fixture's line along X and loop, flat in XY, the corners land where 3ds Max's render
mesh has them; on a curve that is not flat an issue says the section may turn otherwise; a width or length of 0 is
not drawn, an issue). Blender holds curves in single precision: a curve whose points or handles (offset and meters
applied) are past the largest float32, inf or NaN (a hostile NGon radius near 1e308) is an EMPTY placeholder (an
issue, on the first node of its key), as a primitive whose sizes leave the float range; a section or a round bevel
that does not fit is not drawn (an issue).

A standard primitive (Box, Plane, Pyramid, Sphere, GeoSphere, Cylinder, Cone, Tube, Torus) becomes the mesh 3ds Max
builds from its parameters (convert.primitives) and from there on is a mesh like any other, Slice and hemispheres
included; one convert.primitives refuses (a PrimitiveError) is a placeholder (an issue).

A VRayProxy becomes the mesh of its .vrmesh, a Corona proxy that of its .cgeo (convert.proxies), flipped and scaled as
it says, found by describe(..., files) with the names of assets; without them it is a placeholder. The proxies of one
file, flip and scale share one mesh, as instances do: the first one's base object stands for the others' in the mesh
key. A .cgeo has normals instead of smoothing groups: they make its sharp edges (normal_edges), which its Carrier takes
through the modifiers evaluated on it (sharp) but not below a converted smoother. A file that is not found, an Alembic
file and one the reader refuses are a placeholder with an issue ("proxy: ..."); desc.proxies_missing names the files not
found. A mesh past convert.proxies.MAX_PROXY_CORNERS is made of the preview its .vrmesh holds, V-Ray's simplified mesh of
the file, with everything above it as on the file's own mesh (an issue, once per file); its key has walk.PREVIEW after
the offset when other meshes of the same base are the file's own. Without a preview, past MAX_PREVIEW_CORNERS and for a
.cgeo it is a placeholder with an issue. describe(..., proxy_mode=convert.proxies.PREVIEWS) takes the preview of every
.vrmesh instead (an issue of the scene, with the number of files), ALL every file's own mesh without a budget.

A VRayPlane, endless in V-Ray and without a size in the file, becomes a MESH of one quad in the XY plane of its object
(helpers), keyed (PLANE, node index): a square centered under the box of every other mesh and curve and 10 times as wide
as the larger side of it along the plane, within 100 m and 100 km (an issue names the side). It is made after the walk;
the modifiers above it are not applied. One whose matrix gives no plane or whose corners do not fit single precision is a
placeholder (an issue).

A ProBoolean is a MESH of the result its object stores (reader.geometry); one whose result is not valid at frame 0 is a
placeholder (an issue). Its operands are not read. Its carrier has no kind, as a proxy's.

A Boolean of the older class (booleans) stores its operands only. It becomes a MESH of the operand Blender's Boolean
modifier starts from; desc.booleans[node.index] has the operations and the meshes that act on it, all of them in
desc.meshes with the node as their user, keyed (BOOLEAN, ...). One without a description, and one of the newer class, is
a placeholder (an issue says why).

A node becomes an EMPTY placeholder when its base object is not an Editable Mesh, Editable Poly, a ProBoolean, a Boolean
described here, a primitive built here, a proxy, a VRayPlane, a Point or a shape read here, when it has no object, or
when the reader refuses its geometry or its record; placeholders counts them by the class name of the file's class
directory ("" when there is none). A Dummy helper (a group head is one), a Target (the node a target camera or light
aims at) and a Point are EMPTYs too, but that is their conversion, not a placeholder; a Point's node.display says how
its empty is drawn, and one whose parameters cannot be read is a placeholder (an issue). A group head keeps its members
as children: that is how 3ds Max stores a group.

The nodes of a Particle Flow (reader.classids.is_particle_flow of the object at the bottom of the stack: its source,
events, operators, engine, groups and views) are counted in particle_flow by class name and described nowhere else: no
node or layer comes of them, and an issue only of the transform of one that a described node is aimed at. The flow is not
evaluated, so there is nothing to place. One with a child node, whatever the child is, is an EMPTY placeholder, so the
child keeps its place.

A light becomes a LIGHT (convert.lights): a VRayLight's plane and disc an area light, its sphere a point light; a
standard Omni, Spot and Direct a point, spot and sun light; a photometric light a point, spot or area light by its
distribution; a VRaySun a sun; a VRayIES a spot. It is keyed by its base object index and the factor the node's
world scale puts on its area (lights.area_scale, 1 but for a VRayLight), so instances of one scale share it, a
VRaySun by its base and its height above the horizon (lights.sun_height), which its strength and color follow; the
issues of its parameters are named on its first node, those of a description on the first node of that key. A
VRayLight's mesh light is a MESH of its emitter (node.emitter, the key into desc.emitters of its
lights.EmitterDescription, one per light object): its mesh object's base mesh (the light's own, else the picked
node's object; an Editable Mesh, Editable Poly, ProBoolean or primitive built here; a shape under an Extrude, extruded
here) in object space with the light node's offset baked, keyed (EMITTER, light base, mesh base, offset), the light's
nodes its users; its area (mesh_area, object space) sets the radiance in lm and W. The mesh object's modifiers that
render above it, but its UVW Maps (an emitter has no texture), are converted as a mesh node's (Blender modifiers in
node.converted, with the light node's offset; build.emitters spreads the radiance over the mesh under them); the
rest are an issue. A CoronaLight of cylinder shape without an IES file read is such a MESH too: the side of its cylinder
(_cylinder), keyed (EMITTER, light base, light base, None) whatever its nodes' scales. A mesh light without such a
mesh, or a light whose parameters cannot be read, is an EMPTY with the reason as an
issue, on every node, not counted as a placeholder. A VRayLight dome is an EMPTY too (its children
stay placed), not a placeholder: the first dome node that is on (in walk order) gives desc.dome
(lights.describe_dome), a source of the World build/ makes; any other dome node, an instance of it too, and one that is
off are an issue each (Blender has one World). A Skylight is an EMPTY alike, and the first that is on a source of the
World (convert.skylight). desc.world is what each kind of ray gets: the dome, the renderer's override, the Skylight or
the environment's map, VRaySky (convert.vraysky), CoronaSky (convert.coronasky) or background color
(convert.environment); what the World leaves out of the environment is an issue labelled ENVIRONMENT.
describe(..., assets) takes the scene's reader.assets.AssetTable for the names of the web and IES files (read()
reads it); describe(..., files), a convert.textures.TextureIndex, finds the IES file of a VRayIES or a photometric
web light, read once per file (convert.ies.Lookup): the light's profile, and a VRayIES's power when it depends on it;
without it the power is taken as the flux (an issue) and no light has a profile. It finds the proxies' files too.

A camera (Free, Target, Physical, VRayPhysicalCamera) becomes a CAMERA (convert.cameras): the lens, sensor, shift,
clipping and orthographic width that frame what 3ds Max renders. It is keyed by its base object index and, when its
field of view or width depends on it, the distance to its target node (a targeted camera's), so instances share it;
the issues of its parameters are named on its first node, those of a description on the first node of that key. A
camera whose parameters cannot be read is an EMPTY with the reason as an issue, not counted as a placeholder; one with
an object offset keeps the node transform (an issue: 3ds Max looks from the object). desc.render holds the render
size (None, or a size of None, when not stored: the report says so; an issue when out of range) and desc.camera the
camera of the view 3ds Max renders (convert.cameras render_camera, with describe(..., views) the file's saved views;
read() reads them), else the first camera: desc.camera_note says why when that view looks through no camera (the
report's render line), an issue when the saved views cannot be read. Scene-level issues have the index None (the
report labels them "scene") or a label of their own (ENVIRONMENT, TONE_MAPPING, EXPOSURE_CONTROL), a string the report
uses as it is. With V-Ray current the scene's exposure control (convert.exposure) gives the cameras their exposure.
With Corona current the exposure of its tone mapping (convert.tonemap) is desc.exposure; the scene camera's comes
before it (desc.view_exposure).

Look At: the matrices of a node aimed by a Look At controller or a LookAt Constraint are the ones 3ds Max computes
at frame 0 (reader.controllers), baked. A node with a Look At controller aimed at a node also gets node.look_at, a
LookAtDescription: the Track To constraint that keeps it aimed in Blender (built only on request, build.objects),
or why none can (a roll, the Y axis: Track To has no roll and no downward up axis).
Modifiers are evaluated as a run from the bottom of the stack (stack.py): on a shape the Edit Splines at its bottom
(stackeval.SHAPES) and an Extrude right above them, then the UVW Maps and the modifiers of a class convert.stackeval
has an entry for (stackeval.REGISTRY: Smooth, Edit Mesh, Edit Poly, the FFDs, XForm, Noise, Attribute Holder; Skin,
Morpher and the displacement modifiers passed), in stack order; the first modifier that is neither ends the run, and
what is above it is converted to Blender modifiers (below) or listed in node.modifiers, not applied. Per node: the
run first (cached per run key and let go with the base's last node), then the Blender modifiers on what is above
where it stopped, then the mesh description. The base mesh rides in a convert.stackeval Carrier (its kind and order
from the base object's class); an evaluator gets it and returns a new one, or refuses: one issue
"modifiers: <Class> not applied: <reason>" per run key, the mesh as it was below that modifier, the modifier and those
above it then follow the rules of what is above the run. A class passed (its entry's passes: Skin, Morpher) leaves the
mesh as it is and the run goes on; it stays in node.modifiers, not applied, with one issue
"modifiers: <Class> is not applied: <reason>" on every node.
A displacement modifier is passed too, in the run and above it: convert.displace makes a Displace of it, in
node.converted, or names why not.
Each evaluated or passed modifier adds its key part (stackeval.key_part: its index, its context's matrix and box,
(derived object, slot) for per-node data, or the part its entry gives) to the mesh key, so instances share a mesh;
the run key is the mesh key up to the last evaluated modifier. The positions are checked against single precision on
the base, and again on the run's result when an evaluator moved them. The rules of each class: convert/stackeval/.

Extrude: a shape whose lowest modifier that renders is an Extrude, or one right above the Edit Splines applied at
its bottom (from the edited shape), becomes a MESH (convert.extrude), keyed (base object index, offset, the Edit
Splines' key parts, Extrude modifier index), its offset baked like any mesh's; node.applied names the Edit
Splines, the Extrude and what the run above it applied, node.modifiers the rest of the stack. A shape with another
modifier below its Extrude, or whose Extrude cannot be evaluated, stays a curve (an issue).

UVW Map: the UVW Maps of the run (above the base mesh, an applied Extrude and the modifiers evaluated below them)
are evaluated into their map channel (convert.uvwmap) in stack order; each applied one adds (modifier index, its
context matrix) to the mesh key and its name to node.applied. A UVW Map of a type evaluated nowhere here
(shrink-wrap, face, XYZ to UVW), one writing the vertex color channel (no UV layer) or whose parameters cannot be
read keeps the stored channel and stays in node.modifiers (an issue), and the run goes on; one above the run is not
evaluated (an issue), and neither is one above a shape that stays a curve (no Extrude right above its Edit Splines:
3ds Max makes a closed shape a filled mesh; an issue, unless an Extrude above another modifier names it).

Blender modifiers: right above what is evaluated here (the run; a UVW Map left unapplied changes no geometry), the
run of TurboSmooth, MeshSmooth, Shell and Symmetry that render becomes node.converted (convert.modifiers
ModifierDescriptions, bottom first), built as Subdivision Surface, Solidify and Mirror; the first other modifier,
or one the rules refuse, ends the run, and each of the four above it is an issue.
Below a converted TurboSmooth or MeshSmooth the faces are joined across their hidden edges (an Editable Mesh's
triangles, a primitive's or an extrusion's polygons where 3ds Max hides edges between them), as 3ds Max joins them
before it subdivides (smoothed, convert.polygons): ("polygons", ...) in the mesh key; without one the mesh stays as
built.
The lowest converted smoother that changes the shading sets the mesh's, which adds ("shading", SMOOTH or CREASE) to
the mesh key: SMOOTH leaves no sharp edge or flat face, CREASE keeps them and sets md.creases. A converted Shell
gives its rim smoothing groups of its own in 3ds Max, hard against both surfaces: unless a smoother with Smooth
Result is above it, the mesh's open edges join its sharp edges (after a SMOOTH smoother cleared them) and ("rim",
True) the mesh key; with Mirrors below the Shell, but the open edges a Mirror welds shut (both ends within its
threshold of their copies: a seam once welded), and the rim entry of the key holds those Mirrors; what Solidify still
cannot do (auto smooth splitting the rim's sharper corners, the override group) is an issue, named once per Shell and
mesh, only when the mesh has open edges. A Symmetry right above the lowest Shell (only Symmetries converted below it)
whose slice plane holds the mesh's open edges drops the rim the Shell made there in 3ds Max and welds the cut: where
that rim lies on the plane (lowered()), its Mirror is moved below the Solidify (node.converted is in Blender's
order), which welds the cut before the shell is made, and the rim is that of the Mirrors below; otherwise an issue.
("seam", the Mirrors below the Shell, those right above it) joins the mesh key before its shading entry. Viewport
levels that would give an object more than convert.modifiers.MAX_VIEWPORT_CORNERS face corners are lowered (an
issue). describe(..., convert_modifiers=False) converts nothing.

Layers: each node names its layer's object index (None without one, or when the layer record cannot be read, which
is an issue); desc.layers holds the layers that hold a node and their parent layers, in the Layer Manager's order
with every parent before its children. A node's hidden and frozen flags are its own: a hidden layer hides its
nodes in 3ds Max without setting their flag, so build/ applies the layer's flags to its collection. Renderable,
Cast Shadows and Receive Shadows are the ones 3ds Max renders with (reader.scene.render_flags): the node's own, or
its own layer's when Rendering Control is By Layer (a layer that does not render leaves its By Object nodes and
the layers below it rendering). Blender has no per-object Receive Shadows, so a mesh or curve node with it off is
an issue (NO_RECEIVE).

Named selection sets: each keeps the nodes that are in desc.nodes, once each; a set without a name is called
UNNAMED_SET, one without a node stays. What the reader cannot read of them is an issue, SELECTION_SETS its label.

A local matrix with shear (a scale along a rotated axis) sets node.sheared: Blender's matrix_basis cannot hold
it, so build/ puts the rest into matrix_parent_inverse. A base object's reader arrays (an extruded shape's too) are
dropped once its last node is described. Once the primitives and extrusions made so far have MAX_BUILT_CORNERS face
corners, the next primitive is a placeholder and the next extruded shape a curve (an issue each); once the shapes
drawn from a few values have MAX_DRAWN_KNOTS knots, the next one is a placeholder.
Nothing here imports bpy; numpy is imported when a scene is described.
"""

import collections
import math

from ...reader import assets as reader_assets
from ...reader import cfb, chunks, classids, controllers, geometry, modifiers as reader_modifiers, shapes, units
from ...reader import scene as reader_scene
from .. import cameras, colors, extrude, ies, lights, modifiers as rules, primitives, uvwmap

from .descriptions import (
    MESH, CURVE, EMPTY, LIGHT, CAMERA, EMITTER, ADAPTIVE, UV_FIRST, UV_NAME, MAX_EDGE_MASKS, MAX_BUILT_CORNERS,
    MAX_DRAWN_KNOTS, MAX_MIRRORED_CORNERS, MAX_MIRROR_IMAGES, PLANE_TOLERANCE, BISECT_DISTANCE, NORMAL_TOLERANCE,
    SEAM_STAYS, SEAM_UNTESTED, _SPENT, _KNOTS_SPENT, SHEAR_TOLERANCE, OFFSET, NO_RECEIVE, ENVIRONMENT, TONE_MAPPING,
    EXPOSURE_CONTROL, SELECTION_SETS, UNNAMED_SET,
    ChunkError, CurveError, MeshError, Cancelled, _raising, NodeDescription, EmptyDisplay, LookAtDescription, _TRACK,
    NO_TRACK_ROLL, NO_TRACK_AXIS, look_at_description, MeshDescription, SplineDescription, CurveDescription,
    LayerDescription, SelectionSetDescription, SceneDescription, BooleanDescription, meshes_of, blender_matrix,
    determinant3,
)
from .meshes import (
    sharp_edges, open_edges, _open_loops, _merged_edges, rim_corners, _disjoint, mesh_area, valid_faces,
    _reversed_loops, _positions, mesh_description, normal_edges,
)
from .curves import _straight, segment_ids, curve_description, rectangular_section, _fits, _flat, sheared
from .nodes import (
    _dome, _light, _camera, _primitive, _knots_spent, _count_knots, _read_shape, _shape, _curve,
)
from .emitters import (
    _cylinder, _emitter, _emitter_mesh, _active, _emitter_rest, _emitter_shape, _source_object, _mesh_of,
)
from .stack import (
    _evaluated, _offset, _converted, _split, _mapping, _mapped_mesh, _name_zeroed, _extruded, _SHAPE_KIND, _SPENT_KIND,
    _EXTRUDE_KIND, _DROPPED, _Extrusions, _layer, _layer_descriptions, _out_of_sight, _class_name, _rest, _above, _Ran,
    _Runs, _part, _positions_fit, _ran, _described, _not_extruded, _Shaped, _shaped, _made_key,
)
from .rims import (
    _shading, _rim, _mirrors, _seam, _lowered, _unit, _reflection, welded, _rim_edges, _mirrored, _mirror_once,
    _face_normals, lowered, rim_issues, _name_rim, _rim_mirrors, _name_seam, _large,
)
from .smoothed import _below, _cut, _polygons_part, _smoothed
from .helpers import (
    PLANE, PLANE_LINE, NO_PLANE, ON_PLANE, MIN_SIDE, MAX_SIDE, point_display, world_box, plane_square, build_planes,
)
from .booleans import Booleans, is_boolean
from .walk import describe, read, _base_mesh
