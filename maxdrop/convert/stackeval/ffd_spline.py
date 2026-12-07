# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The FFD(box) and FFD(cyl) modifiers (docs/FORMAT.md "The FFD family"): the vertices follow an interpolating cubic
spline through the control points along each axis, as the probes proved it (maxdrop-8gz.5.6, maxdrop-8gz.6.12).

References as on the other FFDs (ffd.py): slot 0 the lattice transform, slot 1 the ParamBlock2 (2 deform: 0 only in
volume, 1 all vertices; 3 falloff; 4 tension; 5 continuity), slot 2 the Master Point Controller, slots 3 and up the
point controllers of animated points. The point counts are the modifier's own chunk 0x0300
(reader.edits.read_ffd_counts), the points its 0x0200 in lattice coordinates, x (FFD(cyl): around) fastest.

With s the lattice coordinates (q - min) / (max - min) as on the other FFDs: along each axis of m points on the knots
0, 1 / (m - 1) .. 1 a vertex lies in cell c (the first or last cell beyond the ends) at u, and takes Hermite segments
with Kochanek-Bartels tangents of tension t = (tension - 25) / 25 and continuity k = (continuity - 25) / 25, bias 0
(weights). Beyond the ends the lattice is padded with phantom points (pad): beyond one end the next-but-one point
mirrored in the bisector plane of the end segment (with two points the line itself); beyond the ends of several axes
S the point one step inward on every axis of S plus, per axis a of S, the step the mirror along a makes from the
column through the phantom of S without a. s' is the tensor product of the four weights per axis over the padded
lattice. FFD(cyl) takes the angle about the axis (0.5, 0.5) (periodic: no phantom), the distance from it over
sqrt(1/2) (the outer ring through the corners of the box) and the height. Only in volume a vertex outside the lattice
by more than TOLERANCE (FFD(cyl): its distance over 1 + TOLERANCE) stays as it is; with all vertices every vertex
follows, extrapolated, and a falloff f > 0 scales its move by the smoothstep 1 - (3 u^2 - 2 u^3) of u = min(1, d / f),
d how far it lies outside (the largest per axis; FFD(cyl): beyond the radius or the height). At rest FFD(cyl) is not
the identity: 3ds Max's neither. Positions only, as ffd.py.

Refused (not applied, the reason the report gives): a parameter not stored, animated or not a number, a deform mode
not known, a falloff below 0 or not finite; a point controller (animated points); no context, no stored context
box or one with an axis of no extent (not measured); counts or points that cannot be read, FFD(cyl) with fewer than
6 points around (3ds Max makes none); above a sub-object selection (not measured); coincident points on an end
segment (the mirror has no plane); a lattice that cannot be evaluated or inverted; a result that is not finite.
No bpy; numpy is imported when a mesh is evaluated.
"""
import itertools
import math

from ...reader import classids, edits, geometry, pblock
from . import ffd
from .base import Refused, selected, VERTEX

P_DEFORM, P_FALLOFF, P_TENSION, P_CONTINUITY = 2, 3, 4, 5
IN_VOLUME, ALL_VERTICES = 0, 1
TOLERANCE = ffd.TOLERANCE  # probed on FFD(box) and FFD(cyl) as on FFD 2x2x2 (0.00099 in, 0.00101 out)
MIN_AROUND = 6  # 3ds Max sets fewer points around an FFD(cyl) to 6
RADIUS = math.sqrt(0.5)  # the outer ring of FFD(cyl) at rest, in s: through the corners of the box
BLOCK = 4096  # vertices gathered at once (64 points of 3 doubles each)


def _number(block, pid):
    v = block.get(pid)
    if v is None:
        raise Refused("parameter %d is not stored" % pid)
    if isinstance(v, pblock.Animated):
        raise Refused("parameter %d is animated (a controller)" % pid)
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        raise Refused("parameter %d is not a number: %r" % (pid, v))
    return v


def parameters(modifier):
    """(everything: all vertices, falloff, t, k) from the parameter block; Refused when one cannot be used."""
    block = modifier.blocks.get(ffd.SLOT_BLOCK)
    if block is None:
        raise Refused("no parameter block (reference slot %d)" % ffd.SLOT_BLOCK)
    mode = _number(block, P_DEFORM)
    if mode not in (IN_VOLUME, ALL_VERTICES):
        raise Refused("deform mode %r is not known" % mode)
    falloff = float(_number(block, P_FALLOFF))
    if falloff < 0.0:
        raise Refused("a falloff below 0 (%g)" % falloff)
    t = (float(_number(block, P_TENSION)) - 25.0) / 25.0
    k = (float(_number(block, P_CONTINUITY)) - 25.0) / 25.0
    return mode == ALL_VERTICES, falloff, t, k


def weights(numpy, u, t, k):
    """(V, 4) weights on the points c - 1, c, c + 1, c + 2 of the segment c .. c + 1 at u (V,)."""
    u2, u3 = u * u, u * u * u
    h00, h10, h01, h11 = 2 * u3 - 3 * u2 + 1, u3 - 2 * u2 + u, 3 * u2 - 2 * u3, u3 - u2
    a, b = (1 - t) * (1 + k) / 2, (1 - t) * (1 - k) / 2  # outgoing a (P[c] - P[c-1]) + b (P[c+1] - P[c]) at c,
    # incoming b (P[c+1] - P[c]) + a (P[c+2] - P[c+1]) at c + 1
    return numpy.stack([-a * h10, h00 + (a - b) * h10 - b * h11, h01 + b * h10 + (b - a) * h11, a * h11], axis=1)


def _mirror(numpy, p0, p1, p2):
    """The phantom beyond p0: p2 mirrored in the bisector plane of p0 p1; 2 p0 - p1 without p2 (two points)."""
    if p2 is None:
        return 2 * p0 - p1
    d = p1 - p0
    n2 = (d * d).sum(axis=-1, keepdims=True)
    if not (n2 > 0).all():
        raise Refused("coincident control points on an end segment of its lattice (not measured)")
    return p2 - 2 * (((p2 - (p0 + p1) / 2) * d).sum(axis=-1, keepdims=True) / n2) * d


def pad(numpy, points, padded):
    """points (n0, n1, n2, 3) float64 -> the lattice with a phantom layer beyond both ends of each axis padded
    (tuple of 3 bools; FFD(cyl)'s angle is not), a phantom beyond the ends of the axes S built after those of fewer."""
    n = points.shape[:3]
    out = numpy.zeros(tuple(m + 2 if p else m for m, p in zip(n, padded)) + (3,))
    inner = tuple(slice(1, m + 1) if p else slice(None) for m, p in zip(n, padded))
    out[inner] = points
    axes = [a for a in range(3) if padded[a]]
    for size in range(1, len(axes) + 1):
        for S in itertools.combinations(axes, size):
            for ends in itertools.product((0, 1), repeat=size):
                end = {a: (0 if e == 0 else n[a] + 1) for a, e in zip(S, ends)}
                inward = {a: (1 if e == 0 else -1) for a, e in zip(S, ends)}

                def at(steps):
                    index = list(inner)
                    for a in S:
                        index[a] = end[a] + inward[a] * steps.get(a, 0)
                    return out[tuple(index)]

                total = at({a: 1 for a in S}).copy()
                for a in S:
                    c1, c2 = at({a: 1}), at({a: 2})
                    total += _mirror(numpy, c1, c2, at({a: 3}) if n[a] > 2 else None) - c1
                index = list(inner)
                for a in S:
                    index[a] = end[a]
                out[tuple(index)] = total
    return out


def _axis(numpy, x, m, t, k, periodic):
    """(indices (V, 4) into the padded axis, weights (V, 4)) at x (V,) in knot units of an axis of m points."""
    if periodic:
        c = numpy.floor(x)
        idx = (c.astype(numpy.int64)[:, None] + numpy.arange(-1, 3)) % m
        return idx, weights(numpy, x - c, t, k)
    c = numpy.clip(numpy.floor(x), 0, m - 2)
    return c.astype(numpy.int64)[:, None] + numpy.arange(4), weights(numpy, x - c, t, k)


def _cylinder(numpy, s):
    """(rho: the distance from FFD(cyl)'s axis over its outer radius, the angle about it in 0 .. 2 pi) at s."""
    dxy = s[:, :2] - 0.5
    return (numpy.hypot(dxy[:, 0], dxy[:, 1]) / RADIUS,
            numpy.mod(numpy.arctan2(dxy[:, 1], dxy[:, 0]), 2 * math.pi))


def outside(numpy, s, cylinder=False):
    """(V,) how far each s (V, 3) lies outside the lattice: the largest per axis (FFD(cyl): beyond its radius or
    height); 0 inside."""
    if cylinder:
        rho, _angle = _cylinder(numpy, s)
        return numpy.maximum(numpy.maximum(rho - 1.0, numpy.maximum(-s[:, 2], s[:, 2] - 1.0)), 0.0)
    return numpy.maximum(numpy.maximum(-s, s - 1.0), 0.0).max(axis=1)


def blend(numpy, s, points, t, k, cylinder=False):
    """s' (V, 3) for s (V, 3) float64 and points (n0, n1, n2, 3) float64 (FFD(cyl): around, across, along)."""
    n = points.shape[:3]
    if cylinder:
        rho, angle = _cylinder(numpy, s)
        x = (angle / (2 * math.pi) * n[0], rho * (n[1] - 1), s[:, 2] * (n[2] - 1))
        padded = (False, True, True)
    else:
        x = tuple(s[:, a] * (n[a] - 1) for a in range(3))
        padded = (True, True, True)
    lattice = pad(numpy, points, padded)
    out = numpy.empty_like(s)
    for start in range(0, len(s), BLOCK):
        part = slice(start, start + BLOCK)
        (i0, w0), (i1, w1), (i2, w2) = (_axis(numpy, x[a][part], n[a], t, k, not padded[a]) for a in range(3))
        window = lattice[i0[:, :, None, None], i1[:, None, :, None], i2[:, None, None, :]]
        out[part] = numpy.einsum("vi,vj,vk,vijkd->vd", w0, w1, w2, window)
    return out


def deform(positions, points, counts, context_tm, box, lattice_tm, t, k, everything=False, falloff=0.0,
           cylinder=False):
    """positions (V, 3) float32 with the vertices moved as FFD(box) (FFD(cyl) when cylinder) moves them: those in its
    volume, or every vertex when everything (all vertices) with falloff f; a new array, the others keep their bits.
    points as read_ffd reads them for counts (read_ffd_counts). Refused for a matrix that cannot be inverted, an end
    segment of no length or a result that is not finite. box is (min, max), max > min on every axis."""
    import numpy
    c = numpy.asarray(context_tm, dtype=numpy.float64)
    g = numpy.asarray(lattice_tm, dtype=numpy.float64)
    to_lattice = c @ ffd._inverse(numpy, g, "lattice")
    back = g @ ffd._inverse(numpy, c, "context matrix")
    lo, hi = numpy.asarray(box[0], dtype=numpy.float64), numpy.asarray(box[1], dtype=numpy.float64)
    extent = hi - lo
    p = numpy.asarray(positions, dtype=numpy.float64)
    s = ((p @ to_lattice[:3, :3] + to_lattice[3, :3]) - lo) / extent
    nx, ny, nz = counts
    pts = numpy.asarray(points, dtype=numpy.float64).reshape(nz, ny, nx, 3).transpose(2, 1, 0, 3)
    with numpy.errstate(over="ignore", invalid="ignore"):
        d = outside(numpy, s, cylinder)
        picked = numpy.ones(len(p), dtype=bool) if everything else d <= TOLERANCE
        s, d = s[picked], d[picked]
        moved = blend(numpy, s, pts, t, k, cylinder)
        if everything and falloff > 0.0:
            u = numpy.minimum(d / falloff, 1.0)
            moved = s + (1.0 - (3.0 - 2.0 * u) * u * u)[:, None] * (moved - s)
        q = lo + moved * extent
        out_p = (q @ back[:3, :3] + back[3, :3]).astype(numpy.float32)
    if not numpy.isfinite(out_p).all():
        raise Refused("a deformed vertex is not finite")
    out = numpy.array(positions, dtype=numpy.float32)
    out[picked] = out_p
    return out


def _box(modifier):
    box = modifier.context.box
    if box is None:
        raise Refused("no stored context box (not measured)")
    lo, hi = box
    if not all(math.isfinite(v) for v in lo + hi):
        raise Refused("its context box is not finite")
    if not all(b > a for a, b in zip(lo, hi)):
        raise Refused("its context box has an axis of no extent (not measured)")
    return box


def evaluate(scene, modifier, carrier):
    """(the Carrier with the vertices moved, notes); Refused when it is not applied."""
    cylinder = modifier.class_id == classids.FFD_CYL
    everything, falloff, t, k = parameters(modifier)
    if everything and cylinder:
        raise Refused("deform all vertices is not evaluated on FFD(cyl) (not in a test file)")
    if everything and falloff == 0.0:
        raise Refused("deform all vertices without a falloff is not evaluated (not in a test file)")
    if selected(carrier, VERTEX, modifier.context) is not None:
        raise Refused("above a sub-object selection (not measured)")
    animated = sorted(s for s in modifier.refs if s >= ffd.SLOT_FIRST_POINT)
    if animated:
        raise Refused("a point controller in reference slot %d (animated points are not decoded)" % animated[0])
    if modifier.context is None:
        raise Refused("no modifier context")
    box = _box(modifier)
    try:
        counts = edits.read_ffd_counts(scene.chunk(modifier.index))
        if cylinder and counts[0] < MIN_AROUND:
            raise Refused("%d points around: 3ds Max makes %d at least" % (counts[0], MIN_AROUND))
        points = edits.read_ffd(scene.chunk(modifier.index), counts[0] * counts[1] * counts[2])
    except edits.EditError as exc:
        raise Refused("its control points cannot be read: %s" % exc) from None
    tm, notes = ffd.lattice(scene, modifier)
    data = carrier.data
    positions = deform(data.positions, points, counts, modifier.context.tm, box, tm, t, k, everything, falloff,
                       cylinder)
    out = geometry.MeshData(positions, data.loop_vertices, data.loop_starts, data.smoothing_groups, data.material_ids,
                            data.maps, data.stored_vertices, data.stored_faces)
    return carrier._replace(data=out), notes
