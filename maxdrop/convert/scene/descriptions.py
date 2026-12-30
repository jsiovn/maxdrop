# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The scene description: kinds, limits, errors, the description dataclasses and the axis conversion."""
import collections

from ...reader import chunks


MESH, CURVE, EMPTY, LIGHT, CAMERA = "MESH", "CURVE", "EMPTY", "LIGHT", "CAMERA"
# the key of an operand's mesh: (BOOLEAN, the outermost Boolean object's index, its node's offset, material and shading,
# n), n 0 for the one the node carries
BOOLEAN = "boolean"
# an emitter mesh's key: (EMITTER, light base, mesh base object index, the light node's offset); a cylinder
# CoronaLight's: (EMITTER, light base, light base, None)
EMITTER = "emitter"
ADAPTIVE = 12  # Blender's default curve resolution, for a shape 3ds Max interpolates adaptively
UV_FIRST = "UVMap"
UV_NAME = "UVChannel_%d"
MAX_EDGE_MASKS = 64  # distinct smoothing-group masks paired on one non-manifold edge
# Face corners the primitives and extrusions of one scene may make: each has its own cap (primitives.MAX_CORNERS,
# extrude.MAX_VERTICES), but a file can hold any number of them, each costing up to about a second and hundreds of
# MB (an adaptive Extrude several seconds, also when it is refused: ExtrudeError.spent counts it). Checked before
# each is made, so the last one made can pass it by up to its own cap.
MAX_BUILT_CORNERS = 1 << 24
# Knots of the shapes of one scene that are drawn from a few values (a Helix's turns, a Text's repeated letters), each
# counted when it is read, edited and described: some 500 bytes and 5 microseconds a time. One shape has its own cap
# (reader.shapes.MAX_KNOTS); checked before each step as MAX_BUILT_CORNERS is
MAX_DRAWN_KNOTS = 1 << 20
# Face corners of a mesh with its copies under the Mirrors below a Shell, counted for the rim's corners (each Mirror
# doubles them): past it the corners are not counted (a line in the report)
MAX_MIRRORED_CORNERS = 1 << 22
MAX_MIRROR_IMAGES = 64  # copies of the open edges tested against the next Mirror below a Shell (_rim_edges)
# 3ds Max 2020's slice drops the rim faces of a Shell below it lying within this many system units of its plane
# (1e-4 off: dropped; 1e-3 off: kept, doubled; lowered()). Positions are float32: some 1000 units from the origin
# along the plane's axis one step passes it, and such a cut keeps the order
PLANE_TOLERANCE = 1e-4
# Blender's Mirror keeps a vertex this close to the plane (meters, bisect_threshold's default) on the kept side: in
# files of large units the on-plane test stays within it, so a moved Mirror cuts no end of the cut away
BISECT_DISTANCE = 1e-3
# |cos| between a face's normal and a plane's axis: a face at the plane offset along it by a Shell up to 10 units
# thick stays within PLANE_TOLERANCE of the plane
NORMAL_TOLERANCE = 1e-5
SEAM_STAYS = ("the rim of the Shell below it along the mirror plane differs from 3ds Max's: the Mirror is moved below "
              "the Solidify only for a rim lying on the plane, with slice and weld on")
SEAM_UNTESTED = ("whether the rim of the Shell below it lies on the mirror plane is not tested (with its copies the "
                 "mesh would pass %d face corners): where it does, it differs from 3ds Max's" % MAX_MIRRORED_CORNERS)
_SPENT = "the primitives and extrusions before it reach %d face corners, the budget for one scene"
_KNOTS_SPENT = "the shapes before it reach %d knots, the budget for one scene"
SHEAR_TOLERANCE = 1e-5  # |cos| between two rows of a local matrix
OFFSET = "its object is offset from its pivot: the camera looks from the pivot, 3ds Max from the object"
NO_RECEIVE = "shadows: Receive Shadows is off: Blender has no such switch per object, it receives shadows"
ENVIRONMENT = "environment"  # the label of an issue of the scene's environment (no node holds it)
TONE_MAPPING = "tone mapping"  # the same for Corona's tone mapping
EXPOSURE_CONTROL = "exposure control"  # the same for the scene's exposure control
SELECTION_SETS = "selection sets"  # the same for the named selection sets
UNNAMED_SET = "Selection Set"  # the name of a selection set the file gives none

ChunkError = chunks.ChunkError


class CurveError(ValueError):
    """A shape's curve cannot be built: its points or handles do not fit single precision (Blender's)."""


class MeshError(ValueError):
    """A mesh cannot be built: its positions (offset and meters applied) do not fit single precision (Blender's)."""


class Cancelled(Exception):
    """describe() stopped because its cancel check held (an import cancelled while reading). Not a ValueError: the
    file is not damaged."""


def _raising(cancel):
    """The check describe() passes into a node's read: raises Cancelled once cancel() holds; None without cancel."""
    if cancel is None:
        return None

    def check():
        if cancel():
            raise Cancelled()
    return check


class NodeDescription:
    """One node: index is its object index, parent the parent's (None at the top level); kind MESH, CURVE, LIGHT,
    CAMERA or EMPTY; mesh the key into SceneDescription.meshes, curve the key into SceneDescription.curves, light the
    key into SceneDescription.lights, camera the key into SceneDescription.cameras (None when not one);
    class_name the base object's class ("" without one); modifiers the class names of its modifier stack not applied,
    top first, applied those evaluated into its mesh (an Extrude); layer the layer's object index (None without
    one); hidden, frozen, group_head and group_member the node's own flags, renderable, cast_shadows and
    receive_shadows those it renders with (its layer's when By Layer); sheared whether matrix has shear (see
    sheared()); converted the modifiers that become Blender modifiers (convert.modifiers ModifierDescriptions,
    bottom first); look_at the LookAtDescription of a Look At controller aimed at a node, else None; emitter the
    key into SceneDescription.emitters of a mesh light's or cylinder CoronaLight's MESH node (its mesh an emitter
    mesh), else None;
    displacements the convert.displace Facts of the displacement modifiers that count on a MESH node, whether they
    become a Displace modifier (in converted then) or not: whose map each displaces by, with which numbers; display the
    EmptyDisplay of a Point helper's EMPTY node, None on every other node."""
    __slots__ = ("index", "name", "parent", "matrix", "world", "kind", "mesh", "class_name", "mirrored",
                 "modifiers", "layer", "hidden", "frozen", "renderable", "group_head", "group_member", "sheared",
                 "curve", "applied", "converted", "look_at", "light", "camera", "cast_shadows", "receive_shadows",
                 "emitter", "displacements", "display")

    def __init__(self, index, name, parent, matrix, world, kind, mesh, class_name, mirrored, modifiers, layer=None,
                 hidden=False, frozen=False, renderable=True, group_head=False, group_member=False, sheared=False,
                 curve=None, applied=(), converted=(), look_at=None, light=None, camera=None, cast_shadows=True,
                 receive_shadows=True, emitter=None, displacements=(), display=None):
        self.index, self.name, self.parent, self.matrix, self.world = index, name, parent, matrix, world
        self.kind, self.mesh, self.class_name, self.mirrored, self.modifiers = kind, mesh, class_name, mirrored, \
            modifiers
        self.layer, self.hidden, self.frozen, self.renderable = layer, hidden, frozen, renderable
        self.group_head, self.group_member, self.sheared = group_head, group_member, sheared
        self.curve, self.applied, self.converted, self.look_at = curve, applied, converted, look_at
        self.light, self.camera = light, camera
        self.cast_shadows, self.receive_shadows, self.emitter = cast_shadows, receive_shadows, emitter
        self.displacements, self.display = displacements, display

    def __repr__(self):
        return "NodeDescription(%d, %r, %s, parent=%r)" % (self.index, self.name, self.kind, self.parent)


class EmptyDisplay(collections.namedtuple("EmptyDisplay", "shape size in_front")):
    """How an empty is drawn: Blender's empty_display_type, its empty_display_size in meters and its show_in_front."""
    __slots__ = ()


class LookAtDescription(collections.namedtuple("LookAtDescription", "target track up target_z reason")):
    """How a node's Look At controller aims it, as a Blender Track To: target the target node's object index; track
    and up Blender's track_axis and up_axis, target_z its use_target_z (the target's Z is up). track and up are None
    when no Track To gives 3ds Max's frame, and reason says why."""
    __slots__ = ()


# Look At axis -> Track To axis that looks (unflipped: -axis looks at the target). The up axis is Y for X and Z;
# for Y it is -Z, which Track To cannot take.
_TRACK = {(0, False): "TRACK_NEGATIVE_X", (0, True): "TRACK_X", (2, False): "TRACK_NEGATIVE_Z", (2, True): "TRACK_Z"}
NO_TRACK_ROLL = "a roll, which Track To cannot hold"
NO_TRACK_AXIS = "aimed along Y with -Z up, which Track To cannot hold"


def look_at_description(look):
    """The LookAtDescription of a reader.controllers.LookAt aimed at a node; None without a target node."""
    if look is None or look.target is None:
        return None
    if look.axis == 1:
        return LookAtDescription(look.target, None, None, look.target_up, NO_TRACK_AXIS)
    if look.roll:
        return LookAtDescription(look.target, None, None, look.target_up, NO_TRACK_ROLL)
    return LookAtDescription(look.target, _TRACK[(look.axis, look.flip)], "UP_Y", look.target_up, None)


class MeshDescription:
    """One mesh in meters, offset baked: positions float32 (N, 3); loop_vertices int32 (L,); loop_starts and
    loop_totals int32 (F,); material_indices int32 (F,), zero-based; sharp_faces bool (F,); sharp_edges int32
    (E, 2), sorted vertex pairs; uv_layers [(name, float32 (L, 2))]; users the object indices of the nodes that
    share it, in walk order; dropped_faces the faces left out (a repeated vertex, doubled); applied the UVW Maps
    (reader.modifiers Modifiers) evaluated into it; creases whether its sharp edges are to be creased (a converted
    smoother separates by smoothing groups); zeroed_uvs the U and V coordinates that were not numbers (inf, NaN),
    set to 0; lowered how many Mirrors right above its Shell go below it, seam_issue why the next one does not when
    it may leave a rim on its plane (SEAM_STAYS, SEAM_UNTESTED or None: lowered()); flatten_hard whether build/ shades
    every face flat when every edge of the built mesh is sharp (a Box with one smoothing group per side: Cycles would
    otherwise round its corner normals, maxdrop-0nh.43), cleared for a mesh a converted modifier or Boolean reads so
    its evaluated shape is unchanged."""
    __slots__ = ("key", "name", "positions", "loop_vertices", "loop_starts", "loop_totals", "material_indices",
                 "sharp_faces", "sharp_edges", "uv_layers", "users", "dropped_faces", "applied", "creases",
                 "zeroed_uvs", "lowered", "seam_issue", "flatten_hard")

    def __init__(self, key, name, positions, loop_vertices, loop_starts, loop_totals, material_indices,
                 sharp_faces, sharp_edges, uv_layers, dropped_faces=0, zeroed_uvs=0):
        self.key, self.name, self.positions = key, name, positions
        self.loop_vertices, self.loop_starts, self.loop_totals = loop_vertices, loop_starts, loop_totals
        self.material_indices, self.sharp_faces, self.sharp_edges = material_indices, sharp_faces, sharp_edges
        self.uv_layers, self.dropped_faces = uv_layers, dropped_faces
        self.users = []
        self.applied = ()
        self.creases = False
        self.zeroed_uvs = zeroed_uvs
        self.lowered, self.seam_issue = 0, None
        self.flatten_hard = True

    def __repr__(self):
        return "MeshDescription(%r, %d vertices, %d faces, %d UV layers)" % (
            self.name, len(self.positions), len(self.loop_starts), len(self.uv_layers))


class SplineDescription:
    """One Bezier spline in meters: points, left and right handles, each [(x, y, z)] (Blender's handle_left is Max's
    in vector, handle_right its out vector), cyclic for a closed spline; material_ids the distinct zero-based
    material IDs of its segments in segment order (segment_ids), material the first of them, the one the spline
    is drawn with (Blender has one material per spline)."""
    __slots__ = ("points", "left", "right", "cyclic", "material", "material_ids")

    def __init__(self, points, left, right, cyclic, material_ids=(0,)):
        self.points, self.left, self.right, self.cyclic = points, left, right, cyclic
        self.material_ids = tuple(material_ids) or (0,)
        self.material = self.material_ids[0]

    def __repr__(self):
        return "SplineDescription(%d points%s)" % (len(self.points), ", cyclic" if self.cyclic else "")


class CurveDescription:
    """One curve in meters, offset baked: splines [SplineDescription]; resolution the Bezier resolution (segments
    per Bezier segment); bevel_depth the bevel's radius (0: no bevel), bevel_resolution its round profile's
    resolution; section None, or the four (x, y) corners in meters of a rectangular section (profile x across the
    curve, y up: Blender's bevel object), which replaces the round bevel; users the object indices of the nodes that
    share it, in walk order."""
    __slots__ = ("key", "name", "splines", "resolution", "bevel_depth", "bevel_resolution", "section", "users")

    def __init__(self, key, name, splines, resolution, bevel_depth=0.0, bevel_resolution=0, section=None):
        self.key, self.name, self.splines, self.resolution = key, name, splines, resolution
        self.bevel_depth, self.bevel_resolution, self.section = bevel_depth, bevel_resolution, section
        self.users = []

    def __repr__(self):
        return "CurveDescription(%r, %d splines)" % (self.name, len(self.splines))


class LayerDescription:
    """One layer: index its object index, parent the parent layer's (None at the top level). renderable is the
    layer's own switch, which only its By Layer nodes follow (already in their NodeDescription.renderable)."""
    __slots__ = ("index", "name", "parent", "hidden", "frozen", "renderable")

    def __init__(self, index, name, parent=None, hidden=False, frozen=False, renderable=True):
        self.index, self.name, self.parent = index, name, parent
        self.hidden, self.frozen, self.renderable = hidden, frozen, renderable

    def __repr__(self):
        return "LayerDescription(%d, %r, parent=%r)" % (self.index, self.name, self.parent)


class SelectionSetDescription(collections.namedtuple("SelectionSetDescription", "name members")):
    """One named selection set: members the object indices of its nodes, in the set's order."""
    __slots__ = ()


class BooleanDescription(collections.namedtuple("BooleanDescription", "operation carried acting lines",
                                                defaults=((),))):
    """An older Boolean compound object as Blender's Boolean modifier takes it (convert.scene.booleans): operation, the
    modifier's word for what acting does to carried (UNION, INTERSECT or DIFFERENCE); carried and acting, each the
    MeshDescription of an operand in the space of the outermost Boolean's object, its offset baked, or the
    BooleanDescription of an operand that is such an object itself; lines, what the report has to say of the operands'
    meshes (on the outermost one)."""
    __slots__ = ()

    def modifiers(self):
        """(the MeshDescription of the object, [(operation, what acts on it)] in the order of its modifiers): the
        operations of an operand that is carried come before the one it is an operand of."""
        out, d = [], self
        while isinstance(d, BooleanDescription):
            out.append((d.operation, d.acting))
            d = d.carried
        return d, out[::-1]

    def operations(self):
        """The number of its operations, its operands' too: each is a Boolean modifier with an operand object."""
        return 1 + sum(x.operations() for x in (self.carried, self.acting) if isinstance(x, BooleanDescription))

    def meshes(self):
        """The MeshDescriptions of the operands, the object's own first."""
        md, modifiers = self.modifiers()
        out = [md]
        for _operation, acting in modifiers:
            out.extend(acting.meshes() if isinstance(acting, BooleanDescription) else [acting])
        return list(dict.fromkeys(out))


def meshes_of(desc, node):
    """The MeshDescriptions whose faces NodeDescription node's object shows below its converted modifiers: its own, and
    of a Boolean its operands' too."""
    d = desc.booleans.get(node.index)
    return d.meshes() if isinstance(d, BooleanDescription) else [desc.meshes[node.mesh]]


class SceneDescription:
    """nodes in walk order, meshes {key: MeshDescription}, curves {key: CurveDescription}, lights {key:
    convert.lights.LightDescription} and cameras {key: convert.cameras.CameraDescription} in order of first use,
    dome the convert.lights.DomeDescription of the first dome light that is on (None without one), world the
    convert.environment.WorldDescription (None: nothing in the file gives a World), emitters {light
    base object index: convert.lights.EmitterDescription} of the lights built as emissive meshes,
    camera the scene camera's node index, camera_note why it is the first camera when that is no issue (None: the
    view 3ds Max renders, or an issue says why), render the convert.cameras.RenderSettings (None when not stored),
    exposure Corona's convert.tonemap.Exposure (None without one; view_exposure says what the scene gets), meters per
    file unit, unit the reader's SystemUnit (None when the file does not say), layers, selection_sets
    [SelectionSetDescription] in the file's order, placeholders, unknown_controllers and issues, particle_flow {class
    name: nodes} of the Particle Flow nodes that are in the file and not in nodes, proxies_missing the file name of
    each issue that says a proxy's file was not found (convert.proxies), textures_missing the image files of
    displacement modifiers not found or not loaded, drawn_knots the knots counted against MAX_DRAWN_KNOTS, booleans
    {node index: its BooleanDescription, whose meshes are in meshes too, or the text of why it has none} of the nodes
    whose base object is a Boolean."""
    __slots__ = ("nodes", "meshes", "curves", "lights", "cameras", "camera", "camera_note", "render", "meters",
                 "unit", "layers", "selection_sets", "placeholders", "unknown_controllers", "issues", "dome", "world",
                 "emitters", "exposure", "proxies_missing", "textures_missing", "drawn_knots", "particle_flow",
                 "booleans")

    def __init__(self, meters, unit=None):
        self.nodes, self.meshes, self.meters, self.unit, self.layers = [], {}, meters, unit, []
        self.curves, self.lights, self.cameras, self.camera, self.render = {}, {}, {}, None, None
        self.camera_note, self.dome, self.world, self.emitters, self.exposure = None, None, None, {}, None
        self.placeholders = collections.Counter()
        self.unknown_controllers = collections.Counter()
        self.particle_flow = collections.Counter()
        self.issues, self.booleans, self.selection_sets = [], {}, []
        self.proxies_missing, self.textures_missing, self.drawn_knots = [], [], 0

    @property
    def camera_exposure(self):
        """The scene camera's exposure in stops, its own or the exposure control's, None without one."""
        return next((cd.exposure for cd in self.cameras.values() if self.camera in cd.users), None)

    @property
    def view_exposure(self):
        """The stops the scene's view exposure takes, None to leave it: the scene camera's (a VRayPhysicalCamera's own,
        else what the exposure control gives it: convert.exposure), else Corona's. A file without a camera whose Corona
        adds none (a model saved with Corona's defaults) leaves it."""
        own = self.camera_exposure
        if own is not None or self.exposure is None:
            return own
        return self.exposure.stops if self.camera is not None or self.exposure.stops else None

    def __repr__(self):
        return "SceneDescription(%d nodes, %d meshes, %d curves, %d placeholders, %g m per unit)" % (
            len(self.nodes), len(self.meshes), len(self.curves), sum(self.placeholders.values()), self.meters)


def blender_matrix(m, meters=1.0):
    """A reader matrix (row vectors, translation in row 4) as Blender's (column vectors), translation scaled."""
    return ((m[0][0], m[1][0], m[2][0], m[3][0] * meters),
            (m[0][1], m[1][1], m[2][1], m[3][1] * meters),
            (m[0][2], m[1][2], m[2][2], m[3][2] * meters),
            (0.0, 0.0, 0.0, 1.0))


def determinant3(m):
    """The determinant of the upper-left 3x3 of a 4x4 matrix (the same in either convention)."""
    return (m[0][0] * (m[1][1] * m[2][2] - m[1][2] * m[2][1]) - m[0][1] * (m[1][0] * m[2][2] - m[1][2] * m[2][0])
            + m[0][2] * (m[1][0] * m[2][1] - m[1][1] * m[2][0]))
