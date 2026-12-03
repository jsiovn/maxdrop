# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The Edit Mesh modifier (docs/FORMAT.md "Edit Spline, Edit Mesh and Edit Poly"): its edit replayed on the
incoming triangles, for the records the probe proved (maxdrop-8gz.2).

The edit is the context's per-node data (0x2512, reader.edits.read_edit_mesh): the incoming mesh's counts and its
records. Counts 0 (never edited), or no record that changes anything: the input passes as it is. Applied, in this
order: the moves (0x0140, the offset added to the vertex), the attribute changes (0x0220, only what 0x10: the
zero-based material ID is the value shifted right by 5), the smoothing changes (0x0230: the groups inside the mask
become the new ones, those outside stay), the deleted faces (0x0270: removed, the faces left keep their order, every
map channel loses the same faces, the vertices stay). Skipped without effect: 0x0300 to 0x0328 and the selections
0x0400 to 0x0420.

Refused (not applied, the reason the report gives): any other record (clones 0x0130, made faces 0x0208 and their map
records 0x0334, 0x0338 are not proven: maxdrop-8gz.6.4), an attribute change other than 0x10, data that cannot be
read; then, for an edit that changes something: a mesh below that is not 3ds Max's own triangles (order TRIANGLES),
a context matrix other than the identity (the space of the offsets is open: maxdrop-8gz.6.1), stored counts other
than the incoming mesh's, an index past its count, a vertex or face changed twice by one kind of change (not shown),
a material ID past 0xFFFF, a smoothing change over groups that are not 3ds Max's (a Smooth below). No bpy; numpy is
imported when a mesh is evaluated.
"""
from ...reader import edits, geometry
from .base import Refused, TRIANGLES

_MOVES, _ATTRIBUTES, _SMOOTHING, _DELETED = 0x0140, 0x0220, 0x0230, 0x0270
_SKIPPED = frozenset((0x0300, 0x0320, 0x0324, 0x0328, 0x0400, 0x0410, 0x0420))
_MATERIAL_ID = 0x10
_ID_SHIFT = 5
_MAX_ID = 0xFFFF
_KINDS = {edits.Moves: _MOVES, edits.AttributeChanges: _ATTRIBUTES, edits.SmoothingChanges: _SMOOTHING,
          edits.DeletedFaces: _DELETED}


def _record_id(r):
    """The chunk id of a reader.edits record."""
    if isinstance(r, (edits.Constant, edits.Selection, edits.Unknown)):
        return r.id
    return _KINDS.get(type(r), {edits.Clones: 0x0130, edits.MadeFaces: 0x0208, edits.MapVertices: 0x0334,
                                edits.MapFaces: 0x0338}.get(type(r)))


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


def _identity(tm):
    return all(tm[r][c] == (1.0 if r == c else 0.0) for r in range(4) for c in range(4))


def evaluate(_scene, modifier, carrier):
    """(the Carrier with the edit replayed, no notes); Refused when it is not applied."""
    changes, em = read(modifier)
    if (em.vertex_count == 0 and em.face_count == 0) or not _changes_anything(changes):
        return carrier._replace(order=carrier.order if carrier.order == TRIANGLES else None), ()
    import numpy
    data = carrier.data
    if carrier.order != TRIANGLES:
        raise Refused("the mesh below is not 3ds Max's own triangles")
    if not _identity(modifier.context.tm):
        raise Refused("its context matrix is not the identity")
    nv, nf = len(data.positions), len(data.loop_starts)
    if (em.vertex_count, em.face_count) != (nv, nf):
        raise Refused("its edit was made on %d vertices and %d faces, the mesh below has %d and %d" %
                      (em.vertex_count, em.face_count, nv, nf))
    positions, groups, materials = data.positions, data.smoothing_groups, data.material_ids
    items = {rid: [it for r in rs for it in r.items] for rid, rs in changes.items() if rid != _DELETED}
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
    deleted = [i for r in changes.get(_DELETED, ()) for i in r.bits.indices]
    if deleted:
        for r in changes[_DELETED]:
            if r.bits.count != nf:
                raise Refused("its deleted faces count %d faces, the mesh below has %d" % (r.bits.count, nf))
        out = _without(numpy, out, numpy.unique(numpy.asarray(deleted, dtype=numpy.int64)))
    return carrier._replace(data=out), ()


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
