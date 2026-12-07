# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The FFD 2x2x2, 3x3x3 and 4x4x4 modifiers (docs/FORMAT.md "Smooth and FFD 2x2x2", "The FFD family"): the
vertices inside the lattice follow its m x m x m control points, as the probes proved it (maxdrop-8gz.1,
maxdrop-8gz.5.6).

References: slot 0 the lattice transform (a Position/Rotation/Scale), slot 1 the ParamBlock2 (id 2: 0 deform only
in volume, 1 all vertices), slot 2 the Master Point Controller, slots 3 to 2 + m^3 the point controllers of animated
points. The control points are the modifier's own chunk 0x0200 (reader.edits.read_ffd), in lattice coordinates (0 ..
1 at rest), point (i, j, k) at index (i m + j) m + k.

With C the context matrix, L the lattice's matrix at frame 0 and min, max the context box, a vertex p goes to
q = p * C * inverse(L), s = (q - min) / (max - min) per axis; deforming only in volume, a vertex whose s lies outside
0 .. 1 by more than TOLERANCE on any axis stays as it is; the others go to s' = the sum over the points of their
Bernstein weights of degree m - 1 per axis at s (FFD 2x2x2's trilinear ones; extrapolated) times the point, and back
to (min + s' (max - min)) * L * inverse(C). Positions only: the faces, groups, material IDs, map channels and the
order stay. The context matrix and box are in the mesh key (key_part's default): a shared FFD gives one mesh per
context. Above a vertex selection (base.selected) only the selected vertices move, also when others lie inside the
lattice; its stored context is the selection's (stack_select, docs/FORMAT.md "A sub-object selection below").
What stack_ffd_b shows on FFD 2x2x2 alone: all vertices (every vertex follows the weights, extrapolated); an axis of
no extent in the box (s is 0 on it: the vertices of a plane in it); no stored context box (the box of the mesh
below, under the identity context of the fixture).

Refused (not applied, the reason the report gives): a deform mode that cannot be read, or not known; all vertices
on FFD 3x3x3 or 4x4x4 or above a sub-object selection; a point controller in slots 3 to 2 + m^3 (animated points are
not decoded); no context; no stored context box on FFD 3x3x3 or 4x4x4, under a context matrix that is not the
identity or above a sub-object selection (base.selected); a box with an axis of no extent on FFD 3x3x3 or 4x4x4,
and on FFD 2x2x2 one with more than one, one above a sub-object selection or a vertex off it (not measured); control points that cannot be read; a lattice controller that
is missing or cannot be evaluated; a matrix that cannot be inverted; a value that is not finite; a sub-object
selection below other than vertices (a face selection, one no fixture shows: base.selected). FFD(box) and FFD(cyl)
are not registered: FFD(box)'s cells at the end of two or three axes and its falloff, and FFD(cyl), are open.
No bpy; numpy is imported when a mesh is evaluated.
"""
import math

from ...reader import classids, controllers, edits, geometry, pblock
from .base import Refused, selected, VERTEX

SLOT_LATTICE, SLOT_BLOCK, SLOT_FIRST_POINT = 0, 1, 3
P_DEFORM = 2
IN_VOLUME, ALL_VERTICES = 0, 1
TOLERANCE = 0.001  # in s: 0.00099 outside the lattice deforms, 0.00101 does not (the probe)
FLAT_TOLERANCE = 1e-5  # times the box's largest extent: a vertex this far off a flat box axis is off it
CLASSES = {classids.FFD_2X2X2: 2, classids.FFD_3X3X3: 3, classids.FFD_4X4X4: 4}  # points per axis
_IDENTITY = ((1.0, 0.0, 0.0, 0.0), (0.0, 1.0, 0.0, 0.0), (0.0, 0.0, 1.0, 0.0), (0.0, 0.0, 0.0, 1.0))
_FATAL = (controllers.UNKNOWN_CLASS, controllers.DAMAGED, controllers.NON_FINITE)


def _deform_mode(modifier, m):
    """True when it deforms all vertices (FFD 2x2x2 only), False only in volume."""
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
        if m != 2:
            raise Refused("deform all vertices is not evaluated")
        return True
    if v != IN_VOLUME:
        raise Refused("deform mode %d is not known" % v)
    return False


def _box(modifier, m, positions, mask):
    """The context box (min, max): the stored one, or on FFD 2x2x2 under the identity context the box of positions
    (above a selection base.selected has refused already: a selection's context is stored). An axis of no extent
    only on FFD 2x2x2, one axis, above no selection (FixtureFFDFlat)."""
    box = modifier.context.box
    if box is None:
        if m != 2:
            raise Refused("no stored context box")
        if tuple(map(tuple, modifier.context.tm)) != _IDENTITY:
            raise Refused("no stored context box under a context matrix that is not the identity (not measured)")
        if not len(positions):
            raise Refused("no stored context box")
        import numpy
        p = numpy.asarray(positions, dtype=numpy.float64)
        box = tuple(map(float, p.min(axis=0))), tuple(map(float, p.max(axis=0)))
    lo, hi = box
    if not all(math.isfinite(v) for v in lo + hi):
        raise Refused("its context box is not finite")
    flat = sum(b == a for a, b in zip(lo, hi))
    if not all(b >= a for a, b in zip(lo, hi)) or (m != 2 and flat):
        raise Refused("its context box has an axis of no extent")
    if flat > 1:
        raise Refused("its context box has %d axes of no extent (not measured)" % flat)
    if flat and mask is not None:
        raise Refused("its context box has an axis of no extent above a sub-object selection (not measured)")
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


def _bernstein(numpy, s, m):
    """(V, m) weights of degree m - 1 at s (V,)."""
    n = m - 1
    return numpy.stack([math.comb(n, i) * s ** i * (1.0 - s) ** (n - i) for i in range(m)], axis=1)


def deform(positions, points, context_tm, box, lattice_tm, mask=None, everything=False):
    """positions (V, 3) float32 with the vertices inside the lattice moved (every vertex when everything: all
    vertices), of those mask selects when given (bool per vertex); a new array, the others keep their bits. points
    are m^3 (m = 2, 3, 4) in read_ffd's order. Refused for a matrix that cannot be inverted, a vertex off an axis of
    no extent or a result that is not finite. box is (min, max), max >= min on every axis (_box)."""
    import numpy
    m = round(len(points) ** (1.0 / 3.0))
    if m not in (2, 3, 4) or m ** 3 != len(points):
        raise ValueError("%d control points: not 8, 27 or 64" % len(points))
    c = numpy.asarray(context_tm, dtype=numpy.float64)
    g = numpy.asarray(lattice_tm, dtype=numpy.float64)
    to_lattice = c @ _inverse(numpy, g, "lattice")
    back = g @ _inverse(numpy, c, "context matrix")
    lo, hi = numpy.asarray(box[0], dtype=numpy.float64), numpy.asarray(box[1], dtype=numpy.float64)
    extent = hi - lo
    flat = extent <= 0.0
    p = numpy.asarray(positions, dtype=numpy.float64)
    q = p @ to_lattice[:3, :3] + to_lattice[3, :3]
    with numpy.errstate(divide="ignore", invalid="ignore"):
        s = numpy.where(flat, 0.0, (q - lo) / numpy.where(flat, 1.0, extent))
    picked = numpy.ones(len(p), dtype=bool) if everything else (
        (s >= -TOLERANCE) & (s <= 1.0 + TOLERANCE)).all(axis=1)
    if mask is not None:
        picked &= numpy.asarray(mask, dtype=bool)
    if flat.any() and (numpy.abs(q[picked][:, flat] - lo[flat]) > FLAT_TOLERANCE * max(1.0, float(extent.max()))).any():
        raise Refused("a vertex off its context box's axis of no extent (not measured)")
    s = s[picked]
    pts = numpy.asarray(points, dtype=numpy.float64).reshape(m, m, m, 3)
    wx, wy, wz = (_bernstein(numpy, s[:, axis], m) for axis in range(3))
    blended = numpy.einsum("vi,vj,vk,ijkd->vd", wx, wy, wz, pts)
    q = lo + blended * extent
    with numpy.errstate(over="ignore", invalid="ignore"):
        moved = (q @ back[:3, :3] + back[3, :3]).astype(numpy.float32)
    if not numpy.isfinite(moved).all():
        raise Refused("a deformed vertex is not finite")
    out = numpy.array(positions, dtype=numpy.float32)
    out[picked] = moved
    return out


def evaluate(scene, modifier, carrier):
    """(the Carrier with the vertices moved, notes); Refused when it is not applied."""
    m = CLASSES[modifier.class_id]
    everything = _deform_mode(modifier, m)
    mask = selected(carrier, VERTEX, modifier.context)
    if everything and mask is not None:
        raise Refused("deform all vertices above a sub-object selection is not evaluated (not measured)")
    animated = sorted(s for s in modifier.refs if SLOT_FIRST_POINT <= s < SLOT_FIRST_POINT + m ** 3)
    if animated:
        raise Refused("a point controller in reference slot %d (animated points are not decoded)" % animated[0])
    if modifier.context is None:
        raise Refused("no modifier context")
    data = carrier.data
    box = _box(modifier, m, data.positions, mask)
    try:
        points = edits.read_ffd(scene.chunk(modifier.index), m ** 3)
    except edits.EditError as exc:
        raise Refused("its control points cannot be read: %s" % exc) from None
    tm, notes = lattice(scene, modifier)
    positions = deform(data.positions, points, modifier.context.tm, box, tm, mask, everything)
    out = geometry.MeshData(positions, data.loop_vertices, data.loop_starts, data.smoothing_groups, data.material_ids,
                            data.maps, data.stored_vertices, data.stored_faces)
    return carrier._replace(data=out), notes
