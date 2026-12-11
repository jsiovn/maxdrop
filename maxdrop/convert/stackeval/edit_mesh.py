# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The Edit Mesh modifier (docs/FORMAT.md "Edit Spline, Edit Mesh and Edit Poly"): its edit replayed on the incoming
triangles, for the records stack_edits and stack_emesh prove (maxdrop-8gz.2, maxdrop-8gz.5.4).

The edit is the context's per-node data (0x2512, reader.edits.read_edit_mesh): the incoming mesh's counts and its
records, one of each kind whatever order the panel's actions came in, every index counting the incoming mesh. No
record that changes anything (counts 0: never edited): the input passes as it is (3ds Max now holds triangles of it:
an Editable Poly's polygons become kind TRIANGULATED). An edit that only hides faces (0x0220's 0x8) passes it so too
where it cannot be replayed, as one that only hides vertices does on any mesh; one that only changes edge visibility
does not: 3ds Max's polygons are its triangles joined across hidden edges, so polygons passed on might no longer be
3ds Max's. The incoming triangles are 3ds Max's own (order TRIANGLES), or 3ds Max's own polygons (order POLYGONS) cut
along their stored diagonals, polygon after polygon, as every sidecar with an Editable Poly below shows
(docs/FORMAT.md "On other bases"): a triangle is itself, a quad of diagonal (a, a + 2) gives (a, a + 1, a + 2), (a +
2, a + 3, a), its corners counted mod 4 (a 0, 1 and 2 shown). Applied, in this order: the made vertices appended
(0x0130: at the source's incoming position plus the offset; source -1: at the offset), the moves (0x0140, the offset
added to an incoming vertex), the made faces appended (0x0208: three vertices, groups, the material ID in the flags'
high 16 bits, the visible edges in 0x1, 0x2, 0x4), the face remaps (0x0210: the corners in the mask go to the
record's vertices), the attribute changes (0x0220: 0x10 the zero-based material ID, the value shifted right by 5;
0x1, 0x2, 0x4 the edge visibility, which a smoother above needs (Carrier.hidden; the diagonals the polygons are cut
along are hidden); hidden 0x8 changes nothing MaxDrop builds: it does not keep it, of a base either), the smoothing
changes (0x0230: the groups inside the mask become the new ones, those outside stay); on map channel 1 the map
vertices set (0x0330), the made map vertices and map faces appended (0x0334, 0x0338: one map face per made face), the
map face remaps (0x033B); the hidden vertices (0x0430) and vertex weights (0x0340 bit 1, 0x0360 channel 1) change
nothing MaxDrop builds; then the deleted faces (0x0270: removed, the faces left keep their order, every map channel
loses the same faces), then the deleted vertices (0x0170: removed, the others renumbered in order; the map vertices
stay). Skipped without effect: the selections 0x0400 to 0x0420; 0x0300 to 0x0328 are channel 1's header (0x0300 2,
0x0320 1, 0x0324 and 0x0328 its incoming map vertex and map face counts), checked when the edit makes or remaps a
face or holds a map record.

Refused (not applied, the reason the report gives): any other record (Turn, Divide and a face made in Create mode
write none MaxDrop reads; their records are not shown), a record of a kind given twice where one is shown, an
attribute change of a bit outside 0x1F, vertex data other than the weight, data that cannot be read; then, for an
edit that changes something: a mesh below that is neither 3ds Max's own triangles nor polygons whose diagonals are
stored (a primitive: its order is not 3ds Max's; an Editable Poly with dead vertices or faces: not measured), an
extrusion other than one closed spline in one segment with both caps flat, or a move, a change of a cap face, or any
record that makes, remaps or deletes a vertex or face or touches a map on it (3ds Max's triangles of its caps are not
known; its side quads are cut as stack_bases shows, _extrusion), a polygon of more than 4 corners or a quad of
another diagonal (not shown), a context matrix with a scale, a shear or a mirror (the offsets are in object space also
under a turned and moved context, stack_contexts; no fixture shows the others: docs/FORMAT.md "Under another context
matrix"), made vertices under a context other than the identity (stack_emesh's are all the identity), stored counts
other than the incoming mesh's, an index past the incoming count (an edit of a made vertex or face changes the record
that made it; an index naming one is not shown), a corner past the vertices or map vertices, a vertex or face changed
twice by one kind of change (not shown), a made face's or a smoothing change's groups over groups that are not 3ds
Max's (a Smooth below), a face left naming a deleted vertex (not shown), a map channel other than 1 below an edit that
makes or remaps a face or holds a map record, channel 1's header not the mesh below's, made faces without one map
face each on channel 1, map records without channel 1 below. No bpy; numpy is imported when a mesh is evaluated.
"""
from ...reader import edits, geometry
from .base import (
    EDITABLE_MESH, EDITABLE_POLY, EXTRUSION, is_identity, is_rigid, NOT_RIGID, POLYGONS, PRIMITIVE, Refused, TRIANGLES,
    TRIANGULATED,
)

_CLONES, _MOVES, _MADE_FACES, _REMAPS, _ATTRIBUTES, _SMOOTHING = 0x0130, 0x0140, 0x0208, 0x0210, 0x0220, 0x0230
_DELETED, _DELETED_VERTICES = 0x0270, 0x0170
_MAP_SET, _MAP_VERTICES, _MAP_FACES, _MAP_REMAPS = 0x0330, 0x0334, 0x0338, 0x033B
_CHANNELS, _VALUES, _HIDDEN_VERTICES = 0x0340, 0x0360, 0x0430
_MAP_COUNT, _MAP_CHANNEL, _MAP_VERTEX_COUNT, _MAP_FACE_COUNT = 0x0300, 0x0320, 0x0324, 0x0328
_SKIPPED = frozenset((0x0400, 0x0410, 0x0420))
_ONCE = frozenset((_CLONES, _MADE_FACES, _REMAPS, _DELETED_VERTICES, _MAP_SET, _MAP_VERTICES, _MAP_FACES,
                   _MAP_REMAPS, _CHANNELS, _VALUES, _HIDDEN_VERTICES))
_HEADER_IDS = (_MAP_COUNT, _MAP_CHANNEL, _MAP_VERTEX_COUNT, _MAP_FACE_COUNT)
_MAP_RECORDS = (_MAP_SET, _MAP_VERTICES, _MAP_FACES, _MAP_REMAPS)
_MATERIAL_ID, _HIDDEN = 0x10, 0x8
_EDGES = (0x1, 0x2, 0x4)  # in a made face's flags and an attribute change: the edge from corner 0, 1, 2 visible
_ATTRIBUTE_BITS = 0x1F  # 0x1, 0x2, 0x4 edge visibility, 0x8 hidden, 0x10 the material ID
_ID_SHIFT = 5
_MAX_ID = 0xFFFF
_WEIGHT = 1  # the vertex data channel of the vertex weight (0x0340's bit, 0x0360's channel)
_MAP = 1  # the one map channel whose records are shown
_HEADER = {_MAP_COUNT: 2, _MAP_CHANNEL: 1}  # every edited node of stack_emesh
_IDS = {edits.Clones: _CLONES, edits.Moves: _MOVES, edits.MadeFaces: _MADE_FACES, edits.FaceRemaps: _REMAPS,
        edits.AttributeChanges: _ATTRIBUTES, edits.SmoothingChanges: _SMOOTHING, edits.DeletedFaces: _DELETED,
        edits.DeletedVertices: _DELETED_VERTICES, edits.MapVerticesSet: _MAP_SET, edits.MapVertices: _MAP_VERTICES,
        edits.MapFaces: _MAP_FACES, edits.MapFaceRemaps: _MAP_REMAPS, edits.VertexChannels: _CHANNELS,
        edits.VertexValues: _VALUES, edits.HiddenVertices: _HIDDEN_VERTICES}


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
        if rid in _SKIPPED:  # a selection, also one that holds no BitArray
            continue
        if isinstance(r, edits.Unknown):
            raise Refused("record 0x%04X is not evaluated" % r.id)
        if rid in _ONCE and rid in changes:
            raise Refused("record 0x%04X given twice (not shown)" % rid)
        if rid == _ATTRIBUTES:
            other = next((c.what & ~_ATTRIBUTE_BITS for c in r.items if c.what & ~_ATTRIBUTE_BITS), None)
            if other is not None:
                raise Refused("attribute change 0x%X is not evaluated" % other)
        if rid == _CHANNELS and set(r.bits.indices) - {_WEIGHT}:
            raise Refused("vertex data channel %d is not evaluated" % min(set(r.bits.indices) - {_WEIGHT}))
        if rid == _VALUES and r.channel != _WEIGHT:
            raise Refused("vertex data channel %d is not evaluated" % r.channel)
        changes.setdefault(rid, []).append(r)
    return changes, em


def _content(rid, r):
    """What record r of id rid holds that changes the mesh MaxDrop builds (empty when nothing)."""
    if rid in (_DELETED, _DELETED_VERTICES):
        return r.bits.indices
    if rid == _MAP_VERTICES:
        return r.points
    if rid == _MAP_FACES:
        return r.faces
    return getattr(r, "items", ())


_EFFECTLESS = frozenset((_CHANNELS, _VALUES, _HIDDEN_VERTICES, _MAP_COUNT, _MAP_CHANNEL, _MAP_VERTEX_COUNT,
                         _MAP_FACE_COUNT))


def _changes_anything(changes):
    return any(_content(rid, r) for rid, rs in changes.items() if rid not in _EFFECTLESS for r in rs)


def _only_hides(changes):
    """Whether the changes that _changes_anything sees are faces' hidden flags alone (edge visibility is not)."""
    return all(rid == _ATTRIBUTES and not it.what & ~_HIDDEN for rid, rs in changes.items() if rid not in _EFFECTLESS
               for r in rs for it in _content(rid, r))


def _indices(numpy, items, count, what):
    """The int64 index array of items' first field; Refused past count or repeated."""
    idx = numpy.asarray([it[0] for it in items], dtype=numpy.int64)
    if len(idx) and int(idx.max()) >= count:
        raise Refused("%s %d past the count %d" % (what, int(idx.max()), count))
    if len(numpy.unique(idx)) != len(idx):
        raise Refused("a %s changed twice" % what)
    return idx


def _bits_of(changes, rid, count, what, noun):
    """The set indices of BitArray record rid (sorted int list), Refused when its bit count is not count."""
    out = []
    for r in changes.get(rid, ()):
        if r.bits.count != count:
            raise Refused("its %s count %d %s, the mesh below has %d" % (what, r.bits.count, noun, count))
        out.extend(r.bits.indices)
    return sorted(set(out))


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
    docstring): its faces, map channels, groups and IDs per triangle, the vertices kept, the diagonals hidden;
    Refused when a polygon is not cut so in a fixture."""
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
    if not ((first[quad] <= 2) & (diagonals[at + 1] == (first[quad] + 2) % 4)).all():
        raise Refused("a quad below is cut along a diagonal other than (0, 2), (1, 3) or (2, 0): its triangles are "
                      "not evaluated")
    counts = totals - 2
    face = numpy.repeat(numpy.arange(nf, dtype=numpy.int64), counts)
    rank = numpy.arange(len(face), dtype=numpy.int64) - numpy.repeat(numpy.cumsum(counts) - counts, counts)
    corner = (first[face, None] + 2 * rank[:, None] + numpy.arange(3)) % totals[face, None]
    pick = (starts[face, None] + corner).reshape(-1)
    maps = {ch: m._replace(indices=m.indices[pick]) for ch, m in data.maps.items()}
    return geometry.MeshData(data.positions, data.loop_vertices[pick],
                             numpy.arange(0, 3 * len(face), 3, dtype=numpy.int32), data.smoothing_groups[face],
                             data.material_ids[face], maps,
                             hidden=((corner[:, (1, 2, 0)] - corner) % totals[face, None] != 1).reshape(-1))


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
    hidden = numpy.concatenate((numpy.tile([False, False, True, True, False, False], k), numpy.zeros(2 * k, bool)))
    return geometry.MeshData(data.positions, data.loop_vertices[pick], tri_starts, data.smoothing_groups[face],
                             data.material_ids[face], maps, hidden=hidden), 2 * k


def evaluate(_scene, modifier, carrier):
    """(the Carrier with the edit replayed, no notes); Refused when it is not applied."""
    changes, em = read(modifier)
    if _changes_anything(changes):  # counts 0 with a change: refused by _replayed's counts
        try:
            return _replayed(modifier, carrier, changes, em), ()
        except Refused:
            if not _only_hides(changes):
                raise
    return carrier._replace(order=carrier.order if carrier.order == TRIANGLES else None, diagonals=None, remap=None,
                            kind=TRIANGULATED if carrier.kind == EDITABLE_POLY else carrier.kind), ()


def _replayed(modifier, carrier, changes, em):
    """The Carrier with changes (read's, of the EditMesh em) replayed; Refused when they are not."""
    import numpy
    data, sides, hidden = carrier.data, None, carrier.hidden
    if carrier.order == POLYGONS and carrier.diagonals is not None:
        data = _triangles(numpy, data, carrier.diagonals)
        hidden = data.hidden
    elif carrier.kind == EXTRUSION:
        data, sides = _extrusion(numpy, data)
        hidden = data.hidden
    elif carrier.order != TRIANGLES:
        raise Refused(_not_triangles(carrier))
    if not is_rigid(modifier.context.tm):
        raise Refused(NOT_RIGID)
    nv, nf = len(data.positions), len(data.loop_starts)
    max_faces = nf if sides is None else sides + 2 * (nv // 2 - 2)  # 3ds Max's: each cap of k points, k - 2 triangles
    if (em.vertex_count, em.face_count) != (nv, max_faces):
        raise Refused("its edit was made on %d vertices and %d faces, the mesh below has %d and %d" %
                      (em.vertex_count, em.face_count, nv, max_faces))
    items = {rid: [it for r in rs for it in _content(rid, r)] for rid, rs in changes.items()
             if rid not in (_DELETED, _DELETED_VERTICES) and rid not in _EFFECTLESS}
    deleted = _bits_of(changes, _DELETED, max_faces, "deleted faces", "faces")
    gone = _bits_of(changes, _DELETED_VERTICES, nv, "deleted vertices", "vertices")
    _bits_of(changes, _HIDDEN_VERTICES, nv, "hidden vertices", "vertices")
    for r in changes.get(_VALUES, ()):
        if len(r.values) != nv:
            raise Refused("its vertex weights count %d vertices, the mesh below has %d" % (len(r.values), nv))
    if sides is not None:
        _on_extrusion(items, deleted, gone, sides)
    if items.get(_CLONES) and not is_identity(modifier.context.tm):
        raise Refused("its made vertices under a context matrix other than the identity are not evaluated")
    positions = _made_vertices(numpy, data.positions, items.get(_CLONES, ()))
    if items.get(_MOVES):
        idx = _indices(numpy, items[_MOVES], nv, "vertex")
        if positions is data.positions:
            positions = positions.copy()
        positions[idx] += numpy.asarray([it.offset for it in items[_MOVES]], dtype=numpy.float32)
    corners, groups, materials = data.loop_vertices, data.smoothing_groups, data.material_ids
    made = items.get(_MADE_FACES, ())
    if made and not carrier.groups_native:
        raise Refused("its made faces' groups need 3ds Max's groups below (a Smooth assigned its own)")
    if made or items.get(_REMAPS):
        corners = _faces(numpy, corners, made, items.get(_REMAPS, ()), nf, len(positions), "vertex")
        groups = numpy.concatenate((groups, numpy.asarray([f.smoothing for f in made], dtype=groups.dtype)))
        materials = numpy.concatenate((materials, numpy.asarray([f.material for f in made], dtype=materials.dtype)))
        if hidden is not None:
            hidden = numpy.concatenate((hidden, _hidden_edges(numpy, [f.flags for f in made]).reshape(-1)))
    if items.get(_ATTRIBUTES):
        idx = _indices(numpy, items[_ATTRIBUTES], nf, "face")
        picked = numpy.asarray([bool(it.what & _MATERIAL_ID) for it in items[_ATTRIBUTES]], dtype=bool)
        ids = numpy.asarray([it.value >> _ID_SHIFT for it in items[_ATTRIBUTES]], dtype=numpy.int64)[picked]
        if len(ids) and int(ids.max()) > _MAX_ID:
            raise Refused("material ID %d past %d" % (int(ids.max()) + 1, _MAX_ID + 1))
        if len(ids):
            materials = materials.copy()
            materials[idx[picked]] = ids
        if hidden is not None:
            what = ~_hidden_edges(numpy, [it.what for it in items[_ATTRIBUTES]])
            if what.any():
                hidden = hidden.copy()
                at = (data.loop_starts[idx, None] + numpy.arange(3))[what]
                hidden[at] = _hidden_edges(numpy, [it.value for it in items[_ATTRIBUTES]])[what]
    if items.get(_SMOOTHING):
        if not carrier.groups_native:
            raise Refused("its smoothing changes need 3ds Max's groups below (a Smooth assigned its own)")
        idx = _indices(numpy, items[_SMOOTHING], nf, "face")
        mask = numpy.asarray([it.mask for it in items[_SMOOTHING]], dtype=numpy.uint32)
        new = numpy.asarray([it.groups for it in items[_SMOOTHING]], dtype=numpy.uint32)
        groups = groups.copy()
        groups[idx] = (groups[idx] & ~mask) | (new & mask)
    maps = _maps(numpy, data.maps, changes, items, nf)
    starts = data.loop_starts
    if len(made):
        starts = numpy.arange(0, 3 * (nf + len(made)), 3, dtype=numpy.int32)
    out = geometry.MeshData(positions, corners, starts, groups, materials, maps, hidden=hidden)
    if deleted:
        out = _without(numpy, out, numpy.asarray(deleted, dtype=numpy.int64))
    if gone:
        out = _without_vertices(numpy, out, numpy.asarray(gone, dtype=numpy.int64))
    if sides is not None:  # the caps whole: 3ds Max's triangles of them, flat
        return carrier._replace(data=out, order=None, kind=TRIANGULATED, diagonals=None, remap=None, hidden=out.hidden)
    return carrier._replace(data=out, order=TRIANGLES, kind=EDITABLE_MESH, diagonals=None, remap=None,
                            hidden=out.hidden)


def _hidden_edges(numpy, flags):
    """bool (len(flags), 3): whether the edge from corner 0, 1, 2 is not visible in each of the face flags."""
    return (numpy.asarray(flags, dtype=numpy.uint32)[:, None] & numpy.array(_EDGES, dtype=numpy.uint32)) == 0


def _on_extrusion(items, deleted, gone, sides):
    """Refused unless the edit only changes or deletes the extrusion's side faces (its caps' triangles not known)."""
    if items.get(_MOVES):
        raise Refused("its moves on the extrusion below are not evaluated: 3ds Max's triangles of its caps are not "
                      "known")
    made = next((rid for rid in (_CLONES, _MADE_FACES, _REMAPS) + _MAP_RECORDS if items.get(rid)), None)
    if made is None and gone:
        made = _DELETED_VERTICES
    if made is not None:
        raise Refused("its record 0x%04X on the extrusion below is not evaluated: 3ds Max's triangles of its caps are "
                      "not known" % made)
    if max([it[0] for rid in (_ATTRIBUTES, _SMOOTHING) for it in items.get(rid, ())] + deleted, default=-1) >= sides:
        raise Refused("it changes a cap face of the extrusion below: 3ds Max's triangles of its caps are not known")


def _made_vertices(numpy, positions, clones):
    """positions with the made vertices appended (float32, as 3ds Max adds): each at its source's incoming position
    plus its offset, or at its offset (source -1); positions itself without any."""
    if not clones:
        return positions
    nv = len(positions)
    source = numpy.asarray([c.source for c in clones], dtype=numpy.int64)
    if ((source < -1) | (source >= nv)).any():
        raise Refused("a made vertex from vertex %d, the mesh below has %d" %
                      (int(source[(source < -1) | (source >= nv)][0]), nv))
    made = numpy.asarray([c.offset for c in clones], dtype=numpy.float32)
    has = source >= 0
    made[has] += positions[source[has]]
    return numpy.concatenate((positions, made))


def _faces(numpy, corners, made, remaps, nf, count, what):
    """The triangles' corners (int32, three per face) with the faces remapped (FaceRemap items: by the incoming face
    index, the corners in each mask) and the made faces (their three corners) appended; Refused for a mask that names
    no corner or more than three, a corner at or past count (of what: vertex or map vertex)."""
    tri = numpy.asarray(corners, dtype=numpy.int64).reshape(-1, 3).copy()
    if remaps:
        idx = _indices(numpy, remaps, nf, "face")
        for face, r in zip(idx.tolist(), remaps):
            if not 1 <= r.corners <= 7:
                raise Refused("a face remap of corners 0x%X (not shown)" % r.corners)
            for k in range(3):
                if r.corners >> k & 1:
                    if r.vertices[k] >= count:
                        raise Refused("a remapped corner names %s %d past the count %d" % (what, r.vertices[k], count))
                    tri[face, k] = r.vertices[k]
    new = numpy.asarray([getattr(f, "vertices", f) for f in made], dtype=numpy.int64).reshape(-1, 3)
    if len(new) and int(new.max()) >= count:
        raise Refused("a made face names %s %d past the count %d" % (what, int(new.max()), count))
    return numpy.concatenate((tri, new)).reshape(-1).astype(numpy.int32)


def _maps(numpy, maps, changes, items, nf):
    """The map channels with channel 1's records applied (the module's docstring); maps itself when the edit makes
    or remaps no face and holds no map record."""
    made = items.get(_MADE_FACES, ())
    if not (made or items.get(_REMAPS) or any(items.get(rid) for rid in _MAP_RECORDS)):
        return maps
    other = sorted(ch for ch in maps if ch != _MAP)
    if other:
        raise Refused("map channel %d below: its records are not evaluated (channel %d only)" % (other[0], _MAP))
    ch = maps.get(_MAP)
    if ch is None:
        if any(items.get(rid) for rid in _MAP_RECORDS):
            raise Refused("its map records without map channel %d below" % _MAP)
        return maps
    header = {rid: [r.value for r in rs] for rid, rs in changes.items() if rid in _HEADER_IDS}
    want = {rid: [v] for rid, v in {**_HEADER, _MAP_VERTEX_COUNT: len(ch.uvw), _MAP_FACE_COUNT: nf}.items()}
    if header != want:  # one channel 1 triple (several, perhaps one per channel: not shown)
        raise Refused("its map channel %d header (0x0300 to 0x0328) is not the mesh below's" % _MAP)
    faces = items.get(_MAP_FACES, ())
    if len(faces) != len(made):
        raise Refused("its %d made faces have %d map faces on channel %d" % (len(made), len(faces), _MAP))
    uvw = ch.uvw
    if items.get(_MAP_SET):
        idx = _indices(numpy, items[_MAP_SET], len(uvw), "map vertex")
        uvw = uvw.copy()
        uvw[idx] = numpy.asarray([it.uvw for it in items[_MAP_SET]], dtype=numpy.float32)
    if items.get(_MAP_VERTICES):
        uvw = numpy.concatenate((uvw, numpy.asarray(items[_MAP_VERTICES], dtype=numpy.float32).reshape(-1, 3)))
    indices = _faces(numpy, ch.indices, faces, items.get(_MAP_REMAPS, ()), nf, len(uvw), "map vertex")
    return {**maps, _MAP: ch._replace(uvw=uvw, indices=indices)}


def _without_vertices(numpy, data, gone):
    """MeshData data without the vertices gone (sorted indices), the others renumbered in order; Refused when a face
    left names one."""
    keep = numpy.ones(len(data.positions), dtype=bool)
    keep[gone] = False
    if not keep[data.loop_vertices].all():
        raise Refused("a face left names a deleted vertex (not shown)")
    renumber = (numpy.cumsum(keep) - 1).astype(numpy.int32)
    return geometry.MeshData(data.positions[keep], renumber[data.loop_vertices], data.loop_starts,
                             data.smoothing_groups, data.material_ids, data.maps, hidden=data.hidden)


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
                             data.material_ids[keep], maps, hidden=None if data.hidden is None else data.hidden[loops])
