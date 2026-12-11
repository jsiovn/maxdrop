# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The Smooth modifier (docs/FORMAT.md "Smooth and FFD 2x2x2"): new smoothing groups on every face, no vertex moved.

Block 0 (reference slot 0): 0 auto smooth, 1 threshold (radians), 2 the smoothing bits, 3 prevent indirect
smoothing. Auto smooth off: every face gets the bits (0: every face flat). Auto smooth on: a polygon's normal is
Newell's; the faces joined through edges (of two faces) whose normals meet at less than the threshold form a region,
an edge inside a region is smooth, one between two regions hard, an edge of more than two faces hard (its first
two faces share no group, which mesh_description reads as hard). The faces are those 3ds Max smooths: an Editable
Poly's polygons, a triangle mesh's triangles (stack_bases: 3ds Max's regions are the triangles', not the quads'
its hidden edges would make). A primitive's polygons (or polygons an Edit Mesh passed on: kind TRIANGULATED) stand
for 3ds Max's triangles only when flat (checked on the fan from each first corner, within PLANAR): then a cut of
them gives the same normals. Prevent indirect smoothing on an Editable Poly: every edge over the threshold is hard:
an approximation (the probe found a folded case where 3ds Max hardens fewer), named in the notes.

Above a face selection (base.selected; stack_select, docs/FORMAT.md "A sub-object selection below") auto smooth acts
on the selected faces alone: they form regions among themselves, the others keep their groups (3ds Max hands the
selection groups 1 and 2, the faces around keep 20), so every edge around the selection is hard. That it hands out
the lowest bits, one per region at most, is an assumption drawn from stack_select: with it, every edge around the
selection is hard when no face around it has a bit below the selection's count of regions (_selected_groups refuses
otherwise, and when MaxDrop's own bits would meet one around it).

What counts is 3ds Max's hard edges and flat faces, which is what mesh_description reads. Auto smooth gives one bit
per region, in the order of their first faces the lowest no region sharing a vertex has: 3ds Max's own bits on every
sidecar (stack_bases, stack_deform, stack_select, stack_smoothed), which a join of triangles below a smoother unites
(convert.polygons); where more than 32 regions meet in a vertex, the lowest no region across an edge has. Prevent
indirect, or a hard edge of more than two faces inside one region, a greedy assignment whose bits give exactly the
hard-edge set (_assigned), not 3ds Max's. The carrier says its groups are not 3ds Max's in every case (groups_native
False).

Refused: a block that cannot be read (missing, animated, not a number), a threshold that is not finite, an edge whose
angle lies within ON_THRESHOLD of the threshold (which side 3ds Max takes is open; a primitive's band 2 PLANAR wider),
a face with no normal (zero area) under auto smooth, more than 32 groups needed, a mesh below that is an extrusion or
of no kind a rule knows (not measured); on triangles (an Editable Mesh, a primitive, polygons below an Edit Mesh)
prevent indirect smoothing (3ds Max's choice is open: stack_bases' folded grid keeps one of 13 edges over the
threshold smooth) and, but on an Editable Mesh, a polygon that is not flat (its triangles are not known); a
sub-object selection below other than faces (base.selected), or a face selection under auto smooth off or prevent
indirect smoothing, with groups below that are not 3ds Max's, with an edge of more than two faces at a selected face,
or with groups around it that 3ds Max's could meet (not measured). No bpy; numpy is imported when a mesh is evaluated.
"""
import math

from ...reader import geometry, pblock
from .base import EDITABLE_MESH, EDITABLE_POLY, EXTRUSION, FACE, PRIMITIVE, Refused, selected, SUB_OBJECT, TRIANGULATED

SLOT_BLOCK = 0
P_AUTO, P_THRESHOLD, P_BITS, P_INDIRECT = 0, 1, 2, 3
ON_THRESHOLD = 1e-6  # radians: about the noise of single-precision normals; nearer than this the side is open
MAX_GROUPS = 32
INDIRECT = "prevent indirect smoothing is approximated"
CUT = (PRIMITIVE, TRIANGULATED)  # 3ds Max holds triangles of the data's polygons, cut along diagonals not kept
TRIANGULAR = (EDITABLE_MESH,) + CUT  # 3ds Max holds triangles
# radians: a cut polygon's fan triangles stray from its normal by at most this (float noise on a flat polygon is
# far below it, a fold that could move a hard edge far above)
PLANAR = 1e-5


def _value(block, pid):
    v = block.get(pid)
    if v is None:
        raise Refused("parameter %d is not stored" % pid)
    if isinstance(v, pblock.Animated):
        raise Refused("parameter %d is animated (a controller)" % pid)
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise Refused("parameter %d is not a number: %r" % (pid, v))
    return v


def read_params(modifier):
    """(auto smooth, threshold in radians, bits as uint32, prevent indirect) of a Smooth; Refused when they cannot be
    read."""
    block = modifier.blocks.get(SLOT_BLOCK)
    if block is None:
        raise Refused("no parameter block (reference slot 0)")
    auto, threshold = _value(block, P_AUTO), _value(block, P_THRESHOLD)
    bits, indirect = _value(block, P_BITS), _value(block, P_INDIRECT)
    if not math.isfinite(threshold):
        raise Refused("its threshold is not a number")
    if not math.isfinite(bits):
        raise Refused("its smoothing bits are not a number")
    return bool(auto), float(threshold), int(bits) & 0xFFFFFFFF, bool(indirect)


def evaluate(_scene, modifier, carrier):
    """(the Carrier with Smooth's groups, notes); Refused when it is not evaluated."""
    import numpy
    auto, threshold, bits, indirect = read_params(modifier)
    if carrier.kind != EDITABLE_POLY and carrier.kind not in TRIANGULAR:
        raise Refused("the mesh below is %s (not measured)" % ("an extrusion" if carrier.kind == EXTRUSION else
                                                                "of another kind"))
    if auto and indirect and carrier.kind in TRIANGULAR:
        raise Refused("prevent indirect smoothing on a triangle mesh is not evaluated")
    mask = selected(carrier, FACE, modifier.context)
    data = carrier.data
    if mask is not None:
        if not auto:
            raise Refused("smoothing bits over %s (not measured)" % SUB_OBJECT)
        if indirect:
            raise Refused("prevent indirect smoothing over %s (not measured)" % SUB_OBJECT)
        if not carrier.groups_native:
            raise Refused("%s whose groups are not 3ds Max's (a Smooth below)" % SUB_OBJECT)
        groups = _selected_groups(numpy, data, threshold, carrier.kind in CUT, mask)
    elif auto:
        groups = _auto_groups(data, threshold, indirect, carrier.kind in CUT)
    else:
        groups = numpy.full(len(data.loop_starts), bits, dtype=numpy.uint32)
    out = geometry.MeshData(data.positions, data.loop_vertices, data.loop_starts, groups, data.material_ids,
                            data.maps, data.stored_vertices, data.stored_faces)
    return carrier._replace(data=out, groups_native=False), (INDIRECT,) if auto and indirect else ()


def _following(numpy, lv, starts, totals):
    """The next loop of each loop's face, int32 (the last loop of a face closes it)."""
    following = numpy.arange(1, len(lv) + 1, dtype=numpy.int32)
    following[starts + totals - 1] = starts
    return following


def _normals(numpy, p, lv, starts, totals, face):
    """Unit Newell normals per face (float64), summed one component at a time (the arrays per loop are the peak of
    a mesh's conversion); Refused for a face whose normal has no length."""
    following = _following(numpy, lv, starts, totals)
    p = numpy.asarray(p, dtype=numpy.float64)
    n = numpy.zeros((len(starts), 3))
    for k, (a, b) in enumerate(((1, 2), (2, 0), (0, 1))):  # (q x q')_k = q_a q'_b - q_b q'_a
        qa, qb = p[lv, a], p[lv, b]
        n[:, k] = numpy.bincount(face, weights=qa * qb[following] - qb * qa[following], minlength=len(starts))
        del qa, qb
    length = numpy.sqrt((n * n).sum(axis=1))
    if not (length > 0).all():
        raise Refused("a face has no normal (zero area)")
    return n / length[:, None]


def _edges(numpy, lv, starts, totals, face):
    """(f, g, more, crowded): the two faces of each edge of exactly two faces (index arrays, in edge order), per edge
    of more than two faces its first two distinct faces (an (M, 2) array): the pair a hard edge there separates, and
    every face of such an edge (an index array)."""
    b = lv[_following(numpy, lv, starts, totals)]
    key = numpy.minimum(lv, b).astype(numpy.int64)
    key *= int(lv.max()) + 1
    key += numpy.maximum(lv, b)
    del b
    order = numpy.argsort(key, kind="stable")
    key, owner = key[order], face[order]
    first = numpy.flatnonzero(numpy.concatenate(([True], key[1:] != key[:-1])))
    counts = numpy.diff(numpy.append(first, len(key)))
    two = first[counts == 2]
    f, g = owner[two], owner[two + 1]
    keep = f != g  # a face meeting itself on an edge (left out by mesh_description anyway) decides nothing
    more, crowded = [], set()
    for start, n in zip(first[counts > 2].tolist(), counts[counts > 2].tolist()):
        faces = list(dict.fromkeys(owner[start:start + n].tolist()))
        crowded.update(faces)
        if len(faces) > 1:
            more.append(faces[:2])
    return (f[keep], g[keep], numpy.asarray(more, dtype=numpy.int64).reshape(-1, 2),
            numpy.asarray(sorted(crowded), dtype=numpy.int64))


def _regions(numpy, n, f, g):
    """The region (a face index) of each of n faces joined through the pairs f, g: hook and compress."""
    label = numpy.arange(n)
    while True:
        lf, lg = label[f], label[g]
        moved = lf != lg
        if not moved.any():
            return label
        numpy.minimum.at(label, numpy.maximum(lf, lg)[moved], numpy.minimum(lf, lg)[moved])
        while True:
            nxt = label[label]
            if (nxt == label).all():
                break
            label = nxt


def _flat(numpy, p, lv, starts, totals, normals):
    """Refused unless each polygon of more than 3 corners is flat: the normal of every triangle of its fan from its
    first corner within PLANAR of its own (a triangle of no area says nothing)."""
    many = totals > 3
    if not many.any():
        return
    face = numpy.repeat(numpy.arange(len(starts), dtype=numpy.int32), totals)
    at = numpy.arange(len(lv), dtype=numpy.int32) - starts[face]
    fan = numpy.flatnonzero(many[face] & (at >= 1) & (at <= totals[face] - 2))
    p = numpy.asarray(p, dtype=numpy.float64)
    a = p[lv[starts[face[fan]]]]
    n = numpy.cross(p[lv[fan]] - a, p[lv[fan + 1]] - a)
    del a
    length = numpy.sqrt((n * n).sum(axis=1))
    some = length > 0
    n, f = n[some] / length[some, None], normals[face[fan[some]]]
    stray = numpy.arctan2(numpy.sqrt((numpy.cross(n, f) ** 2).sum(axis=1)), (n * f).sum(axis=1))
    if len(stray) and float(stray.max()) > PLANAR:
        raise Refused("a polygon of the mesh below is not flat: 3ds Max's triangles of it are not known")


def _auto_groups(data, threshold, indirect, cut=False):
    """uint32 groups per face for auto smooth (the module's docstring); cut: the faces stand for triangles of them
    (_flat, the band 2 PLANAR wider)."""
    return _auto_regions(data, threshold, indirect, cut)[0]


def _auto_regions(data, threshold, indirect, cut=False):
    """(_auto_groups' groups, the count of regions: faces joined through edges under the threshold)."""
    import numpy
    # int32 per loop (indices are int32 in reader.geometry), int64 only for the edge key
    lv = numpy.asarray(data.loop_vertices, dtype=numpy.int32)
    starts = numpy.asarray(data.loop_starts, dtype=numpy.int32)
    totals = numpy.asarray(data.loop_totals, dtype=numpy.int32)
    n = len(starts)
    if not len(lv):
        return numpy.ones(n, dtype=numpy.uint32), n
    face = numpy.repeat(numpy.arange(n, dtype=numpy.int32), totals)
    normals = _normals(numpy, data.positions, lv, starts, totals, face)
    if cut:
        _flat(numpy, data.positions, lv, starts, totals, normals)
    f, g, more, _crowded = _edges(numpy, lv, starts, totals, face)
    a, b = normals[f], normals[g]
    angle = numpy.arctan2(numpy.sqrt((numpy.cross(a, b) ** 2).sum(axis=1)), (a * b).sum(axis=1))
    band = ON_THRESHOLD + (2 * PLANAR if cut else 0.0)
    if (numpy.abs(angle - threshold) <= band).any():
        raise Refused("an edge meets at its threshold (within %g radians)" % band)
    under = angle < threshold
    region = _regions(numpy, n, f[under], g[under])
    count = len(numpy.unique(region))
    if indirect:
        smooth = under
    else:
        smooth = region[f] == region[g]
        if not (region[more[:, 0]] == region[more[:, 1]]).any():
            groups = _by_vertex(numpy, region, lv, face)
            return _coloured(numpy, region, f[~smooth], g[~smooth], more) if groups is None else groups, count
    groups = _assigned(n, f[smooth].tolist(), g[smooth].tolist(),
                       numpy.concatenate((numpy.stack((f[~smooth], g[~smooth]), axis=1), more)).tolist())
    out = numpy.asarray(groups, dtype=numpy.uint32)
    _check(numpy, out, f[smooth], g[smooth], f[~smooth], g[~smooth], more)
    return out, count


AROUND = "a face around %s in a smoothing group 3ds Max's auto smooth could hand out (not measured)" % SUB_OBJECT


def _selected_groups(numpy, data, threshold, cut, mask):
    """uint32 groups per face: the faces mask selects auto-smoothed among themselves (_auto_regions on them alone),
    the others keep theirs; Refused when an edge of more than two faces has a selected face, or when a face beside
    a selected one has a group bit below the selection's count of regions or shares a bit with it (the module's
    docstring)."""
    lv = numpy.asarray(data.loop_vertices, dtype=numpy.int32)
    starts = numpy.asarray(data.loop_starts, dtype=numpy.int32)
    totals = numpy.asarray(data.loop_totals, dtype=numpy.int32)
    mask = numpy.asarray(mask, dtype=bool)
    face = numpy.repeat(numpy.arange(len(starts), dtype=numpy.int32), totals)
    f, g, _more, crowded = _edges(numpy, lv, starts, totals, face)
    if mask[crowded].any():
        raise Refused("an edge of more than two faces at %s (not measured)" % SUB_OBJECT)
    kept = totals[mask]
    sub = geometry.MeshData(data.positions, lv[numpy.repeat(mask, totals)],
                            (numpy.cumsum(kept) - kept).astype(numpy.int32), data.smoothing_groups[mask],
                            data.material_ids[mask], {})
    picked, count = _auto_regions(sub, threshold, False, cut)
    out = numpy.array(data.smoothing_groups, dtype=numpy.uint32)
    out[mask] = picked
    cross = mask[f] != mask[g]
    inner = numpy.where(mask[f], f, g)[cross]
    around = numpy.asarray(data.smoothing_groups, dtype=numpy.uint32)[numpy.where(mask[f], g, f)[cross]]
    low = numpy.uint32((1 << count) - 1 if count < MAX_GROUPS else 0xFFFFFFFF)
    if ((around & low) != 0).any() or ((out[inner] & around) != 0).any():
        raise Refused(AROUND)
    return out


def _by_vertex(numpy, region, lv, face):
    """One bit per region, as 3ds Max: in the order of their first faces the lowest that no region sharing a vertex
    has; None when a vertex has more than MAX_GROUPS regions or a region finds no bit."""
    roots, of_face = numpy.unique(region, return_inverse=True)
    of_face = of_face.reshape(-1)
    count = len(roots)
    at = numpy.unique(lv.astype(numpy.int64) * count + of_face[face])  # (vertex, region), sorted
    vertex, at = at // count, at % count
    links, step = [], 1
    while step <= MAX_GROUPS:
        same = vertex[step:] == vertex[:-step]
        if not same.any():
            break
        links.append(numpy.unique(at[:-step][same] * count + at[step:][same]))
        step += 1
    else:
        return None
    links = numpy.unique(numpy.concatenate(links)) if links else numpy.zeros(0, dtype=numpy.int64)
    colour = _colours(numpy, links // count, links % count, count)
    return None if colour is None else (numpy.uint32(1) << numpy.asarray(colour, dtype=numpy.uint32))[of_face]


def _coloured(numpy, region, f, g, more):
    """One bit per region, adjacent regions (through the hard pairs) different bits, lowest first."""
    roots, of_face = numpy.unique(region, return_inverse=True)
    pairs = of_face.reshape(-1)[numpy.concatenate((numpy.stack((f, g), axis=1), more))]
    colour = _colours(numpy, pairs[:, 0], pairs[:, 1], len(roots))
    if colour is None:
        raise Refused("more than %d smoothing groups needed" % MAX_GROUPS)
    return (numpy.uint32(1) << numpy.asarray(colour, dtype=numpy.uint32))[of_face.reshape(-1)]


def _colours(numpy, ra, rb, count):
    """Per region 0 .. count - 1 in turn the lowest of MAX_GROUPS colours none linked to it (the pairs ra, rb) has; None
    when one finds none."""
    links = numpy.unique(numpy.concatenate((numpy.stack((ra, rb), axis=1), numpy.stack((rb, ra), axis=1))), axis=0)
    starts = numpy.searchsorted(links[:, 0], numpy.arange(count + 1))
    colour = [-1] * count
    others = links[:, 1].tolist()
    for r in range(count):
        used = {colour[o] for o in others[starts[r]:starts[r + 1]]}
        c = next((k for k in range(MAX_GROUPS) if k not in used), None)
        if c is None:
            return None
        colour[r] = c
    return colour


def _assigned(n, f, g, hard):
    """Bit masks (Python ints) per face: the faces of each smooth pair (f[k], g[k]) share a bit, those of each hard
    pair share none, a face left without a bit gets one its hard neighbours lack. Greedy: a smooth pair takes a bit
    of either face where the other's hard neighbours allow it, else the lowest one neither's allows."""
    mask, ban = [0] * n, [0] * n  # ban: the bits of a face's hard neighbours, kept as they gain bits
    near = [[] for _ in range(n)]
    for x, y in hard:
        near[x].append(y)
        near[y].append(x)

    def gain(x, bit):
        # a face gains each of at most MAX_GROUPS bits once: linear in the hard pairs, whatever a file's face sizes
        if not mask[x] & bit:
            mask[x] |= bit
            for y in near[x]:
                ban[y] |= bit

    every = (1 << MAX_GROUPS) - 1
    for x, y in zip(f, g):
        if mask[x] & mask[y]:
            continue
        free = (mask[x] & ~ban[y]) or (mask[y] & ~ban[x]) or (every & ~(ban[x] | ban[y]))
        if not free:
            raise Refused("more than %d smoothing groups needed" % MAX_GROUPS)
        bit = free & -free
        gain(x, bit)
        gain(y, bit)
    for x in range(n):
        if not mask[x]:
            free = every & ~ban[x]
            if not free:
                raise Refused("more than %d smoothing groups needed" % MAX_GROUPS)
            gain(x, free & -free)
    return mask


def _check(numpy, groups, sf, sg, hf, hg, more):
    """Refused unless groups give exactly the hard edges: every smooth pair shares a bit, every hard pair none (a
    pair that must be both cannot be given)."""
    if ((groups[sf] & groups[sg]) == 0).any() or ((groups[hf] & groups[hg]) != 0).any() or \
            ((groups[more[:, 0]] & groups[more[:, 1]]) != 0).any():
        raise Refused("its hard edges cannot be given by smoothing groups")
