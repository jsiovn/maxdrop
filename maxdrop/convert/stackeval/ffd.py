# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The FFD 2x2x2 modifier (docs/FORMAT.md "Smooth and FFD 2x2x2"): the vertices inside its lattice follow its eight
control points, as the probe proved it (maxdrop-8gz.1).

References: slot 0 the lattice transform (a Position/Rotation/Scale), slot 1 the ParamBlock2 (id 2: 0 deform only
in volume), slot 2 the Master Point Controller, slots 3 to 10 the point controllers of animated points. The control
points are the modifier's own chunk 0x0200 (reader.edits.read_ffd), in lattice coordinates (0 .. 1 at rest).

With C the context matrix, L the lattice's matrix at frame 0 and min, max the context box, a vertex p goes to
q = p * C * inverse(L), s = (q - min) / (max - min) per axis; a vertex whose s lies outside 0 .. 1 by more than
TOLERANCE on any axis stays as it is, the others go to s' = the trilinear blend of the points at s (extrapolated)
and back to (min + s' (max - min)) * L * inverse(C). Positions only: the faces, groups, material IDs, map channels
and the order stay. The context matrix and box are in the mesh key (key_part's default): a shared FFD gives one mesh
per context. Above a vertex selection (base.selected) only the selected vertices move, also when others lie inside
the lattice; its stored context is the selection's (stack_select, docs/FORMAT.md "A sub-object selection below").

Refused (not applied, the reason the report gives): a deform mode other than only in volume (all vertices, 1:
maxdrop-8gz.6.6) or one that cannot be read; a point controller in slots 3 to 10 (animated points are not decoded);
no context or no stored context box; a box with an axis of no extent; control points that cannot be read; a lattice
controller that is missing or cannot be evaluated; a matrix that cannot be inverted; a value that is not finite; a
sub-object selection below other than vertices (a face selection, one no fixture shows: base.selected).
No bpy; numpy is imported when a mesh is evaluated.
"""
import math

from ...reader import controllers, edits, geometry, pblock
from .base import Refused, selected, VERTEX

SLOT_LATTICE, SLOT_BLOCK = 0, 1
SLOTS_POINTS = range(3, 11)
P_DEFORM = 2
IN_VOLUME, ALL_VERTICES = 0, 1
TOLERANCE = 0.001  # in s: 0.00099 outside the lattice deforms, 0.00101 does not (the probe)
POINTS = 8
_FATAL = (controllers.UNKNOWN_CLASS, controllers.DAMAGED, controllers.NON_FINITE)


def _deform_mode(modifier):
    block = modifier.blocks.get(SLOT_BLOCK)
    if block is None:
        raise Refused("no parameter block (reference slot %d)" % SLOT_BLOCK)
    v = block.get(P_DEFORM)
    if v is None:
        raise Refused("parameter %d is not stored" % P_DEFORM)
    if isinstance(v, pblock.Animated):
        raise Refused("parameter %d is animated (a controller)" % P_DEFORM)
    if isinstance(v, bool) or not isinstance(v, int):
        raise Refused("parameter %d is not an integer: %r" % (P_DEFORM, v))
    if v == ALL_VERTICES:
        raise Refused("deform all vertices is not evaluated")
    if v != IN_VOLUME:
        raise Refused("deform mode %d is not known" % v)


def _box(modifier):
    box = modifier.context.box
    if box is None:
        raise Refused("no stored context box")
    lo, hi = box
    if not all(math.isfinite(v) for v in lo + hi):
        raise Refused("its context box is not finite")
    if not all(b > a for a, b in zip(lo, hi)):
        raise Refused("its context box has an axis of no extent")
    return lo, hi


def lattice(scene, modifier):
    """(the lattice's matrix at frame 0, notes); Refused when its controller is missing or cannot be evaluated."""
    i = modifier.refs.get(SLOT_LATTICE)
    if i is None:
        raise Refused("no lattice transform (reference slot %d)" % SLOT_LATTICE)
    m, issues = controllers.matrix(scene, i)
    fatal = [x.reason for x in issues if x.reason.startswith(_FATAL)]
    if fatal:
        raise Refused("its lattice cannot be evaluated: %s" % fatal[0])
    return m, tuple("lattice: %s" % x.reason for x in issues)


def _inverse(numpy, m, what):
    """The inverse of 4x4 row-vector matrix m; Refused when it is not finite or cannot be inverted."""
    if not numpy.isfinite(m).all():
        raise Refused("its %s is not finite" % what)
    sv = numpy.linalg.svd(m[:3, :3], compute_uv=False)
    if not sv[0] > 0 or sv[-1] < 1e-12 * sv[0]:  # relative, as uvwmap.apply: a uniformly tiny matrix still inverts
        raise Refused("its %s cannot be inverted" % what)
    try:
        return numpy.linalg.inv(m)
    except numpy.linalg.LinAlgError:
        raise Refused("its %s cannot be inverted" % what) from None


def deform(positions, points, context_tm, box, lattice_tm, mask=None):
    """positions (V, 3) float32 with the vertices inside the lattice moved (a new array; the others keep their
    bits), of those mask selects when given (bool per vertex); Refused for a matrix that cannot be inverted or a
    result that is not finite. box is (min, max) with an extent on every axis (_box)."""
    import numpy
    c = numpy.asarray(context_tm, dtype=numpy.float64)
    g = numpy.asarray(lattice_tm, dtype=numpy.float64)
    to_lattice = c @ _inverse(numpy, g, "lattice")
    back = g @ _inverse(numpy, c, "context matrix")
    lo, hi = numpy.asarray(box[0], dtype=numpy.float64), numpy.asarray(box[1], dtype=numpy.float64)
    extent = hi - lo
    p = numpy.asarray(positions, dtype=numpy.float64)
    s = ((p @ to_lattice[:3, :3] + to_lattice[3, :3]) - lo) / extent
    inside = ((s >= -TOLERANCE) & (s <= 1.0 + TOLERANCE)).all(axis=1)
    if mask is not None:
        inside &= numpy.asarray(mask, dtype=bool)
    s = s[inside]
    pts = numpy.asarray(points, dtype=numpy.float64)
    blended = numpy.zeros_like(s)
    for i in range(POINTS):
        w = numpy.ones(len(s))
        for axis, bit in enumerate(((i >> 2) & 1, (i >> 1) & 1, i & 1)):
            w = w * (s[:, axis] if bit else 1.0 - s[:, axis])
        blended += w[:, None] * pts[i]
    q = lo + blended * extent
    with numpy.errstate(over="ignore", invalid="ignore"):
        moved = (q @ back[:3, :3] + back[3, :3]).astype(numpy.float32)
    if not numpy.isfinite(moved).all():
        raise Refused("a deformed vertex is not finite")
    out = numpy.array(positions, dtype=numpy.float32)
    out[inside] = moved
    return out


def evaluate(scene, modifier, carrier):
    """(the Carrier with the vertices moved, notes); Refused when it is not applied."""
    _deform_mode(modifier)
    mask = selected(carrier, VERTEX, modifier.context)
    animated = sorted(s for s in modifier.refs if s in SLOTS_POINTS)
    if animated:
        raise Refused("a point controller in reference slot %d (animated points are not decoded)" % animated[0])
    if modifier.context is None:
        raise Refused("no modifier context")
    box = _box(modifier)
    try:
        points = edits.read_ffd(scene.chunk(modifier.index))
    except edits.EditError as exc:
        raise Refused("its control points cannot be read: %s" % exc) from None
    tm, notes = lattice(scene, modifier)
    data = carrier.data
    positions = deform(data.positions, points, modifier.context.tm, box, tm, mask)
    out = geometry.MeshData(positions, data.loop_vertices, data.loop_starts, data.smoothing_groups, data.material_ids,
                            data.maps, data.stored_vertices, data.stored_faces)
    return carrier._replace(data=out), notes
