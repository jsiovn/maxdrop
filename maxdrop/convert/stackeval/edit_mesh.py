# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The Edit Mesh modifier (docs/FORMAT.md "Edit Spline, Edit Mesh and Edit Poly"): its edit replayed on the incoming
triangles, for the records the probe proved (maxdrop-8gz.2).

The edit is the context's per-node data (0x2512, reader.edits.read_edit_mesh): the incoming mesh's counts and its
records. No record that changes anything (counts 0: never edited): the input passes as it is (3ds Max now holds
triangles of it: an Editable Poly's polygons become kind TRIANGULATED). The incoming triangles are 3ds Max's own (order
TRIANGLES), or 3ds Max's own polygons (order POLYGONS) cut along their stored diagonals, polygon after polygon, as every
sidecar with an Editable Poly below shows (docs/FORMAT.md "On other bases"): a triangle is itself, a quad of diagonal
(a, a + 2) gives (a, a + 1, a + 2), (a + 2, a + 3, a), its corners counted mod 4 (a 0 and 1 shown). Applied, in this
order: the moves (0x0140, the offset added to the vertex), the attribute changes (0x0220, only what 0x10: the zero-based
material ID is the value shifted right by 5), the smoothing changes (0x0230: the groups inside the mask become the new
ones, those outside stay), the deleted faces (0x0270: removed, the faces left keep their order, every map channel loses
the same faces, the vertices stay). Skipped without effect: 0x0300 to 0x0328 and the selections 0x0400 to 0x0420.

Refused (not applied, the reason the report gives): any other record (clones 0x0130, made faces 0x0208 and their map
records 0x0334, 0x0338 are not proven: maxdrop-8gz.6.4), an attribute change other than 0x10, data that cannot be read;
then, for an edit that changes something: a mesh below that is neither 3ds Max's own triangles nor polygons whose
diagonals are stored (a primitive: its order is not 3ds Max's; an Editable Poly with dead vertices or faces: not
measured), an extrusion other than one closed spline in one segment with both caps flat, or a move or a change of a cap
face on it (3ds Max's triangles of its caps are not known; its side quads are cut as stack_bases shows, _extrusion), a
polygon of more than 4 corners or a quad of another diagonal (not shown), a context matrix with a scale, a shear or a
mirror (the offsets are in object space also under a turned and moved context, stack_contexts; no fixture shows the
others: docs/FORMAT.md "Under another context matrix"), stored counts other than the incoming mesh's, an index past its
count, a vertex or face changed twice by one kind of change (not shown), a material ID past 0xFFFF, a smoothing change
over groups that are not 3ds Max's (a Smooth below). No bpy; numpy is imported when a mesh is evaluated.
"""
from ...reader import edits, geometry
from .base import (
    EDITABLE_MESH, EDITABLE_POLY, EXTRUSION, is_rigid, NOT_RIGID, POLYGONS, PRIMITIVE, Refused, TRIANGLES, TRIANGULATED,
)

_MOVES, _ATTRIBUTES, _SMOOTHING, _DELETED = 0x0140, 0x0220, 0x0230, 0x0270
_SKIPPED = frozenset((0x0300, 0x0320, 0x0324, 0x0328, 0x0400, 0x0410, 0x0420))
_MATERIAL_ID = 0x10
_ID_SHIFT = 5
_MAX_ID = 0xFFFF
_KINDS = {edits.Moves: _MOVES, edits.AttributeChanges: _ATTRIBUTES, edits.SmoothingChanges: _SMOOTHING,
          edits.DeletedFaces: _DELETED}
_IDS = {**_KINDS, edits.Clones: 0x0130, edits.MadeFaces: 0x0208, edits.MapVertices: 0x0334, edits.MapFaces: 0x0338}


def _record_id(r):
    """The chunk id of a reader.edits record."""
    return r.id if isinstance(r, (edits.Constant, edits.Selection, edits.Unknown)) else _IDS[type(r)]


def read(modifier):
    """{record id: [records of that kind, in file order]} of the changes to apply, and the EditMesh; Refused when the
    data cannot be read or holds a record that is not applied."""
    if modifier.context is None:
        raise Refused("no modifier context")
    if modifier.context.data is None:
        raise Refused("no per-node data (0x2512)")
    try:
        em = edits.read_edit_mesh(modifier.context.data)
    except edits.EditError as exc:
        raise Refused("its edit cannot be read: %s" % exc) from None
    changes = {}
    for r in em.records:
        rid = _record_id(r)
        if rid in _SKIPPED:
            continue
        if not isinstance(r, tuple(_KINDS)):
            raise Refused("record 0x%04X is not evaluated" % rid)
        if rid == _ATTRIBUTES:
            other = next((c.what for c in r.items if c.what != _MATERIAL_ID), None)
            if other is not None:
                raise Refused("attribute change 0x%X is not evaluated" % other)
        changes.setdefault(rid, []).append(r)
    return changes, em


def _changes_anything(changes):
    return any(r.bits.indices if rid == _DELETED else r.items for rid, rs in changes.items() for r in rs)


def _indices(numpy, items, count, what):
    """The int64 index array of items' first field; Refused past count or repeated."""
    idx = numpy.asarray([it[0] for it in items], dtype=numpy.int64)
    if len(idx) and int(idx.max()) >= count:
        raise Refused("%s %d past the count %d" % (what, int(idx.max()), count))
    if len(numpy.unique(idx)) != len(idx):
        raise Refused("a %s changed twice" % what)
    return idx


def _not_triangles(carrier):
    """The reason an edit is not replayed on carrier, whose triangles are not 3ds Max's."""
    if carrier.kind == PRIMITIVE:
        return "the mesh below is a primitive: 3ds Max's order of its vertices and faces is not known"
    if carrier.kind == EDITABLE_POLY and carrier.order is None:
        return "the mesh below is an Editable Poly with dead vertices or faces (not measured)"
    if carrier.order == POLYGONS:
        return "the mesh below is an Editable Poly whose diagonals are not stored"
    return "the mesh below is not 3ds Max's own triangles"


def _triangles(numpy, data, diagonals):
    """MeshData data's polygons (3ds Max's own, in its order) cut along their stored diagonals (the module's
    docstring): its faces, map channels, groups and IDs per triangle, the vertices kept; Refused when a polygon is not
    cut so in a fixture."""
    starts = numpy.asarray(data.loop_starts, dtype=numpy.int64)
    totals = numpy.asarray(data.loop_totals, dtype=numpy.int64)
    nf = len(starts)
    if (totals > 4).any():
        raise Refused("a polygon of %d corners below: 3ds Max's triangles of it are not evaluated" % int(totals.max()))
    if (totals < 3).any():
        raise Refused("a polygon of fewer than 3 corners below")
    if len(diagonals) != 2 * (len(data.loop_vertices) - 3 * nf):
        raise Refused("the stored diagonals below do not match its polygons")
    quad = totals == 4
    at = 2 * (starts - 3 * numpy.arange(nf, dtype=numpy.int64))[quad]
    diagonals = numpy.asarray(diagonals, dtype=numpy.int64)
    first = numpy.zeros(nf, dtype=numpy.int64)
    first[quad] = diagonals[at]
    if not ((first[quad] <= 1) & (diagonals[at + 1] == first[quad] + 2)).all():
        raise Refused("a quad below is cut along a diagonal other than (0, 2) or (1, 3): its triangles are not "
                      "evaluated")
    counts = totals - 2
    face = numpy.repeat(numpy.arange(nf, dtype=numpy.int64), counts)
    rank = numpy.arange(len(face), dtype=numpy.int64) - numpy.repeat(numpy.cumsum(counts) - counts, counts)
    corner = (first[face, None] + 2 * rank[:, None] + numpy.arange(3)) % totals[face, None]
    pick = (starts[face, None] + corner).reshape(-1)
    maps = {ch: m._replace(indices=m.indices[pick]) for ch, m in data.maps.items()}
    return geometry.MeshData(data.positions, data.loop_vertices[pick],
                             numpy.arange(0, 3 * len(face), 3, dtype=numpy.int32), data.smoothing_groups[face],
                             data.material_ids[face], maps)


def _extrusion(numpy, data):
    """(MeshData data, an extrusion of one closed polyline in one segment with both caps, its side quads cut into 3ds
    Max's triangles and its caps kept whole, its count of side triangles); Refused for another extrusion. The shape
    stack_bases proves (docs/FORMAT.md "On other bases"): side quad i is (i, i + 1, k + i + 1, k + i) of the k
    outline points, cut into (a, b, c), (a, c, d), the bottom cap (k - 1 .. 0) and the top cap (k .. 2k - 1) last."""
    nv = len(data.positions)
    k = nv // 2
    totals = numpy.asarray(data.loop_totals, dtype=numpy.int64)
    i = numpy.arange(k, dtype=numpy.int64)
    sides = numpy.stack((i, (i + 1) % k, k + (i + 1) % k, k + i), axis=1).reshape(-1)
    shaped = numpy.concatenate((sides, i[::-1], k + i))
    if (k < 3 or nv != 2 * k or totals.tolist() != [4] * k + [k, k]
            or not numpy.array_equal(numpy.asarray(data.loop_vertices, dtype=numpy.int64), shaped)):
        raise Refused("the mesh below is an extrusion other than one closed spline in one segment with both caps: 3ds "
                      "Max's triangles of it are not known")
    z = numpy.asarray(data.positions, dtype=numpy.float64)[:, 2]
    if max(float(numpy.ptp(z[:k])), float(numpy.ptp(z[k:]))) > 1e-5 * max(1.0, float(numpy.abs(z).max())):
        raise Refused("a cap of the extrusion below is not flat: 3ds Max's triangles of it are not known")
    starts = numpy.asarray(data.loop_starts, dtype=numpy.int64)
    face = numpy.concatenate((numpy.repeat(i, 2), [k, k + 1]))
    cut = (4 * i[:, None, None] + numpy.array([[0, 1, 2], [0, 2, 3]])).reshape(-1)
    pick = numpy.concatenate((cut, numpy.arange(starts[k], starts[k] + 2 * k)))
    tri_starts = numpy.concatenate((numpy.arange(0, 6 * k, 3), [6 * k, 7 * k])).astype(numpy.int32)
    maps = {ch: m._replace(indices=m.indices[pick]) for ch, m in data.maps.items()}
    return geometry.MeshData(data.positions, data.loop_vertices[pick], tri_starts, data.smoothing_groups[face],
                             data.material_ids[face], maps), 2 * k


def evaluate(_scene, modifier, carrier):
    """(the Carrier with the edit replayed, no notes); Refused when it is not applied."""
    changes, em = read(modifier)
    if not _changes_anything(changes):  # counts 0 with a change: refused by the counts below
        return carrier._replace(order=carrier.order if carrier.order == TRIANGLES else None, diagonals=None,
                                remap=None, kind=TRIANGULATED if carrier.kind == EDITABLE_POLY else carrier.kind), ()
    import numpy
    data, sides = carrier.data, None
    if carrier.order == POLYGONS and carrier.diagonals is not None:
        data = _triangles(numpy, data, carrier.diagonals)
    elif carrier.kind == EXTRUSION:
        data, sides = _extrusion(numpy, data)
    elif carrier.order != TRIANGLES:
        raise Refused(_not_triangles(carrier))
    if not is_rigid(modifier.context.tm):
        raise Refused(NOT_RIGID)
    nv, nf = len(data.positions), len(data.loop_starts)
    max_faces = nf if sides is None else sides + 2 * (nv // 2 - 2)  # 3ds Max's: each cap of k points, k - 2 triangles
    if (em.vertex_count, em.face_count) != (nv, max_faces):
        raise Refused("its edit was made on %d vertices and %d faces, the mesh below has %d and %d" %
                      (em.vertex_count, em.face_count, nv, max_faces))
    positions, groups, materials = data.positions, data.smoothing_groups, data.material_ids
    items = {rid: [it for r in rs for it in r.items] for rid, rs in changes.items() if rid != _DELETED}
    deleted = [i for r in changes.get(_DELETED, ()) for i in r.bits.indices]
    if sides is not None:
        if items.get(_MOVES):
            raise Refused("its moves on the extrusion below are not evaluated: 3ds Max's triangles of its caps are "
                          "not known")
        if max([it[0] for rid in (_ATTRIBUTES, _SMOOTHING) for it in items.get(rid, ())] + deleted,
               default=-1) >= sides:
            raise Refused("it changes a cap face of the extrusion below: 3ds Max's triangles of its caps are not "
                          "known")
    if items.get(_MOVES):
        idx = _indices(numpy, items[_MOVES], nv, "vertex")
        positions = positions.copy()
        positions[idx] += numpy.asarray([it.offset for it in items[_MOVES]], dtype=numpy.float32)
    if items.get(_ATTRIBUTES):
        idx = _indices(numpy, items[_ATTRIBUTES], nf, "face")
        ids = numpy.asarray([it.value >> _ID_SHIFT for it in items[_ATTRIBUTES]], dtype=numpy.int64)
        if int(ids.max()) > _MAX_ID:
            raise Refused("material ID %d past %d" % (int(ids.max()) + 1, _MAX_ID + 1))
        materials = materials.copy()
        materials[idx] = ids
    if items.get(_SMOOTHING):
        if not carrier.groups_native:
            raise Refused("its smoothing changes need 3ds Max's groups below (a Smooth assigned its own)")
        idx = _indices(numpy, items[_SMOOTHING], nf, "face")
        mask = numpy.asarray([it.mask for it in items[_SMOOTHING]], dtype=numpy.uint32)
        new = numpy.asarray([it.groups for it in items[_SMOOTHING]], dtype=numpy.uint32)
        groups = groups.copy()
        groups[idx] = (groups[idx] & ~mask) | (new & mask)
    out = geometry.MeshData(positions, data.loop_vertices, data.loop_starts, groups, materials, data.maps)
    if deleted:
        for r in changes[_DELETED]:
            if r.bits.count != max_faces:
                raise Refused("its deleted faces count %d faces, the mesh below has %d" % (r.bits.count, max_faces))
        out = _without(numpy, out, numpy.unique(numpy.asarray(deleted, dtype=numpy.int64)))
    if sides is not None:  # the caps whole: 3ds Max's triangles of them, flat
        return carrier._replace(data=out, order=None, kind=TRIANGULATED, diagonals=None, remap=None), ()
    return carrier._replace(data=out, order=TRIANGLES, kind=EDITABLE_MESH, diagonals=None, remap=None), ()


def _without(numpy, data, deleted):
    """MeshData data without the faces deleted (sorted indices): the faces left in their order, each map channel's
    loops with them, every vertex kept."""
    keep = numpy.ones(len(data.loop_starts), dtype=bool)
    keep[deleted] = False
    totals = data.loop_totals
    loops = numpy.repeat(keep, totals)
    kept = totals[keep]
    starts = (numpy.cumsum(kept) - kept).astype(numpy.int32)
    maps = {ch: m._replace(indices=m.indices[loops]) for ch, m in data.maps.items()}
    return geometry.MeshData(data.positions, data.loop_vertices[loops], starts, data.smoothing_groups[keep],
                             data.material_ids[keep], maps)
