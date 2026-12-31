# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The nodes 3ds Max draws without a mesh of their own: a Point helper, an empty drawn as its parameters say, and a
VRayPlane, a finite square in the place of V-Ray's endless plane (docs/FORMAT.md, "VRayPlane and Point")."""
import itertools
import math

from ...reader import classids, geometry, pblock
from .. import primitives
from .descriptions import ChunkError, CURVE, EmptyDisplay, MESH, MeshError, NO_RECEIVE
from .meshes import mesh_description
from .stack import _offset


P_SIZE, P_TRIPOD, P_BOX, P_ON_TOP = 0, 2, 4, 6  # a Point's parameters MaxDrop follows, by id

PLANE = "vrayplane"  # a VRayPlane's mesh key: (PLANE, node object index), a mesh of its own
PLANE_LINE = "plane: a VRayPlane has no end in 3ds Max: built as a square of %g m"
SIDE = 10.0  # of the larger range of the scene along the plane's axes
MIN_SIDE, MAX_SIDE = 100.0, 100000.0  # meters
NO_PLANE = "its two axes give no plane"
ON_PLANE = "the object is a VRayPlane, which takes no modifiers here"  # of a displacement modifier


def point_display(scene, base, meters):
    """The EmptyDisplay of Point base; ChunkError when its parameter block cannot be read. An empty has one shape: the
    box before the axis tripod, else the cross."""
    entry, refs = scene.entry(base), scene.refs(base)
    target = refs.get(primitives.SLOT_BLOCK)
    te = scene.entry(target) if target is not None and 0 <= target < len(scene) else None
    if te is None or te.superclass != classids.SC_PARAMETER_BLOCK2:
        raise ChunkError("no parameter block (reference slot 0)")
    block = pblock.ParamBlock2.from_chunk(scene.chunk(target), scene.refs(target), refs, len(scene),
                                          (entry.superclass, entry.class_id))
    size = primitives._value(block, P_SIZE, "f", None)
    if size is None or size < 0.0:
        raise ChunkError("no size" if size is None else "a size of %g" % size)
    box, tripod, on_top = (primitives._value(block, pid, "b", False) for pid in (P_BOX, P_TRIPOD, P_ON_TOP))
    return EmptyDisplay("CUBE" if box else "ARROWS" if tripod else "PLAIN_AXES", size * meters, on_top)


def _point(scene, desc, points, base, node, meters):
    """The EmptyDisplay of Point base on node, None when its parameters cannot be read (an issue on every node). points
    caches it, or the reason, per base."""
    if base not in points:
        try:
            points[base] = point_display(scene, base, meters)
        except ChunkError as exc:
            points[base] = str(exc)
    if isinstance(points[base], str):
        desc.issues.append((node, "point: its parameters cannot be read: %s" % points[base]))
        return None
    return points[base]


def world_box(desc, check=None):
    """(low, high), the world box in meters of the points of every MESH and CURVE node of desc (a curve's knots), None
    without any. A node whose box is not finite is left out. The points of a node are turned only when their own box,
    turned with the node, reaches past what was found: instances of a large mesh mostly do not. check() before each node
    and between the blocks of points."""
    import numpy
    low, high = numpy.full(3, numpy.inf), numpy.full(3, -numpy.inf)
    own = {}  # (kind, key) -> the points of a mesh or curve and their own box, None without points
    for node in desc.nodes:
        if check is not None:
            check()
        if node.kind not in (MESH, CURVE):
            continue
        key = node.kind, node.mesh if node.kind == MESH else node.curve
        if key not in own:
            points = desc.meshes[node.mesh].positions if node.kind == MESH else numpy.asarray(
                [p for sp in desc.curves[node.curve].splines for p in sp.points], dtype=numpy.float64).reshape(-1, 3)
            own[key] = (points, points.min(axis=0).astype(numpy.float64),
                        points.max(axis=0).astype(numpy.float64)) if len(points) else None
        if own[key] is None:
            continue
        points, least, most = own[key]
        world = numpy.asarray(node.world, dtype=numpy.float64)
        turn, move = world[:3, :3], world[:3, 3]
        with numpy.errstate(over="ignore", invalid="ignore"):  # not finite: left out below
            ends = turn * least, turn * most
            near, far = numpy.minimum(*ends).sum(axis=1) + move, numpy.maximum(*ends).sum(axis=1) + move
            if not (numpy.isfinite(near).all() and numpy.isfinite(far).all()) or \
                    (near >= low).all() and (far <= high).all():
                continue
            for start in range(0, len(points), geometry.CHECK_EVERY):
                if check is not None:
                    check()
                placed = points[start:start + geometry.CHECK_EVERY] @ turn.T + move
                low, high = numpy.minimum(low, placed.min(axis=0)), numpy.maximum(high, placed.max(axis=0))
    return (low.tolist(), high.tolist()) if low[0] <= high[0] else None


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def plane_square(box, origin, u, v):
    """(p, q, side) of the square a VRayPlane is built as, in meters: its center is origin + p u + q v, for the plane
    through origin with the unit axes u and v at right angles. box: world_box()'s; its eight corners along u and v give
    two ranges, the square is centered on the middle of both and SIDE times the larger one wide, within MIN_SIDE and
    MAX_SIDE; without a box it is centered on origin, MIN_SIDE wide."""
    if box is None:
        return 0.0, 0.0, MIN_SIDE
    corners = [[c - o for c, o in zip(corner, origin)] for corner in itertools.product(*zip(*box))]
    ranges = [(min(along), max(along)) for along in ([_dot(c, axis) for c in corners] for axis in (u, v))]
    p, q = ((low + high) / 2.0 for low, high in ranges)
    return p, q, min(max(SIDE * max(high - low for low, high in ranges), MIN_SIDE), MAX_SIDE)


def _plane_mesh(key, name, box, world, offset, meters):
    """(MeshDescription, side in meters) of the VRayPlane whose object has the reader matrix world (the node's transform
    with the object offset): one quad in its XY plane, with the first material ID, no smoothing group and no UVs, its
    offset baked. MeshError when the matrix gives no plane or the corners do not fit single precision."""
    import numpy
    x, y, origin = world[0][:3], world[1][:3], [c * meters for c in world[3][:3]]
    if not all(math.isfinite(c) for c in (*x, *y, *origin)):
        raise MeshError(NO_PLANE)
    along_x, along_y = math.hypot(*x), math.hypot(*y)
    if not (0.0 < along_x < math.inf and 0.0 < along_y < math.inf):
        raise MeshError(NO_PLANE)
    u = [c / along_x for c in x]
    lean = _dot(y, u)  # of a sheared object's Y axis along its X axis
    across = [c - lean * d for c, d in zip(y, u)]
    length = math.hypot(*across)
    if length <= 1e-9 * along_y:
        raise MeshError(NO_PLANE)
    p, q, side = plane_square(box, origin, u, [c / length for c in across])
    half, corners = side / 2.0, []
    for dp, dq in ((-half, -half), (half, -half), (half, half), (-half, half)):
        b = (q + dq) / length  # origin + (p + dp) u + (q + dq) v = origin + a x + b y
        corners.append(((p + dp - b * lean) / along_x / meters, b / meters, 0.0))
    data = geometry.MeshData(numpy.array(corners), numpy.arange(4, dtype=numpy.int32), numpy.zeros(1, numpy.int32),
                             numpy.zeros(1, numpy.uint32), numpy.zeros(1, numpy.uint16), {})
    return mesh_description(key, name, data, offset, meters), side


def build_planes(desc, t, planes, meters, check=None):
    """Make the EMPTY NodeDescriptions planes, VRayPlanes, a MESH each, sized by the box of every mesh and curve of desc:
    called once the walk has described them. One that cannot be built is a placeholder, with an issue."""
    if not planes:
        return
    box = world_box(desc, check)
    for node in planes:
        key = PLANE, node.index
        try:
            md, side = _plane_mesh(key, node.name, box, t.object_world(node.index), _offset(t, node.index), meters)
        except MeshError as exc:
            desc.issues.append((node.index, "plane: not built: %s" % exc))
            desc.placeholders[node.class_name] += 1
            continue
        md.users.append(node.index)
        desc.meshes[key] = md
        node.kind, node.mesh = MESH, key
        desc.issues.append((node.index, PLANE_LINE % side))
        if not node.receive_shadows:
            desc.issues.append((node.index, NO_RECEIVE))
