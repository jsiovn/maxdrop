# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The Edit Poly modifier (docs/FORMAT.md "Edit Spline, Edit Mesh and Edit Poly"): its records replayed on the
incoming polygons in the order they were committed, for the operations stack_edits and stack_epoly prove
(maxdrop-8gz.2, maxdrop-8gz.5.5).

The edit is the context's per-node data (0x2512, reader.edits.read_edit_poly): its operations in the order they were
applied. No operation: the input passes as it is. Each record says go or no-go by its id: 53 Transform, 70 Set
Material, 69 Set Smooth, 30 Flip Face, 11 Delete Face go, and 41 Extrude Face on an empty selection; the first other
record refuses the whole modifier, named by reader.edits.EDIT_POLY_OPERATIONS (by its id when the table does not have
it), before any other guard. Replayed in order on the mesh as it stands:
- 53: its per-node offsets (0x12C4, one per vertex as the mesh stands, also after a delete) added to the vertices;
  several add (on 3ds Max's own polygons). The incoming vertices are 3ds Max's own in order (stack_bases,
  docs/FORMAT.md "On other bases"): an
  Editable Poly's (order POLYGONS), an Editable Mesh's (order TRIANGLES: the modifier's polygons are its triangles
  joined across their hidden edges, which the data does not have, so the kind is None after it; the carrier keeps the
  hidden edges, and a smoother above joins them: convert.polygons), or, under one
  transform alone, an Editable Poly's with dead vertices, whose offsets count them: the offset of stored vertex i goes
  to its live one (remap), a dead one's is dropped.
- 70: the selected polygons (0x0400) get material ID parameter 58 (zero-based).
- 69: the selected polygons' groups become (groups & ~parameter 57) | parameter 56.
- 30: each selected polygon's corners reversed after its first ([a, b, c, d] to [a, d, c, b]), its map corners with
  them; its diagonals stay (3ds Max cuts it along the same corner pairs on its corners as they stand).
- 11: the selected polygons removed, the others in order, their diagonals with them; parameter 26 (Delete Isolated
  Vertices) 1 removes the vertices no polygon uses, the others renumbered in order; on map channel 1 the deleted
  polygons' map faces go and so do the map vertices no map face uses, the others renumbered in order.
- 41 and 70 on an empty selection (a BitArray with no bit set): nothing changes.
Hiding is no record (the bits of 0x0224 and 0x0228): MaxDrop keeps no hidden faces or vertices.

Refused (not applied, the reason the report gives; a reason of a record past the transform is prefixed by its name):
data that cannot be read (an offset that is not finite among it); a record whose id is not one of the above (named);
a transform's parameter 14 or 71 other than 0; the block's parameter 13 (a matrix3) missing, animated, not finite or
other than the identity; a mesh below whose vertices are not 3ds Max's own in order (a primitive, an extrusion; an
Editable Poly with dead faces but no dead vertex, or whose remap is not known: not measured); a record other than a
transform on anything but 3ds Max's own polygons (order POLYGONS), several transforms there either; a
context matrix with a scale, a shear or a mirror (the offsets are in object space also under a turned and moved
context, stack_contexts; no fixture shows the others: docs/FORMAT.md "Under another context matrix"); a transform
without its offsets, or with offsets of another vertex count than the mesh as it stands; a face record without its
selection, with one of another polygon count than the mesh as it stands, with chunks not read, a parameter not listed
for it, given twice or missing, a material ID past 65535, parameter 26 other than 0 or 1, Delete Isolated Vertices
on a mesh that already has a vertex no polygon uses; Set Smooth over groups that
are not 3ds Max's (a Smooth below); Set Smooth, Flip Face or Delete Face on an empty selection, Flip Face or Delete
Face above a map channel other than 1 (none of them shown). No bpy; numpy is imported when a mesh is evaluated.
"""
import math

from ...reader import edits, geometry, pblock
from .base import EDITABLE_POLY, EXTRUSION, is_identity, is_rigid, NOT_RIGID, POLYGONS, PRIMITIVE, Refused, TRIANGLES

TRANSFORM, SET_MATERIAL, SET_SMOOTH, FLIP, DELETE, EXTRUDE = 53, 70, 69, 30, 11, 41
GO = frozenset((TRANSFORM, SET_MATERIAL, SET_SMOOTH, FLIP, DELETE))
EMPTY_KEEPS = frozenset((EXTRUDE, SET_MATERIAL))  # on an empty selection: no change (stack_epoly)
PARAMETERS = {SET_MATERIAL: (58,), SET_SMOOTH: (56, 57), FLIP: (), DELETE: (26,)}  # each face record's, all stored
MAP = 1  # the one map channel a flip or a delete is shown on
P_ZERO = (14, 71)  # 0 in every fixture: what else they hold is not shown
P_MATRIX = 13
SLOT_BLOCK = 0


def read(modifier):
    """The reader.edits EditPoly of modifier; Refused when there is none or it cannot be read."""
    if modifier.context is None:
        raise Refused("no modifier context")
    if modifier.context.data is None:
        raise Refused("no per-node data (0x2512)")
    try:
        return edits.read_edit_poly(modifier.context.data)
    except edits.EditError as exc:
        raise Refused("its edit cannot be read: %s" % exc) from None


def _block_matrix(modifier):
    """Refused unless the block's parameter 13 is the identity."""
    block = modifier.blocks.get(SLOT_BLOCK)
    if block is None:
        raise Refused("no parameter block (reference slot 0)")
    tm = block.get(P_MATRIX)
    if tm is None:
        raise Refused("its block's parameter %d is not stored" % P_MATRIX)
    if isinstance(tm, pblock.Animated):
        raise Refused("its block's parameter %d is animated (a controller)" % P_MATRIX)
    if not (isinstance(tm, tuple) and len(tm) == 4 and all(isinstance(r, tuple) and len(r) == 4 for r in tm)):
        raise Refused("its block's parameter %d is not a matrix" % P_MATRIX)
    if not all(isinstance(v, float) and math.isfinite(v) for r in tm for v in r):
        raise Refused("its block's parameter %d is not finite" % P_MATRIX)
    if not is_identity(tm):
        raise Refused("its block's parameter %d is not the identity" % P_MATRIX)


def _offsets(op):
    """The transform's offsets; Refused when its parameters or its per-node data say otherwise."""
    for p in op.parameters:
        if p.id in P_ZERO:
            try:
                zero = p.i32 == 0
            except edits.EditError as exc:
                raise Refused("its edit cannot be read: %s" % exc) from None
            if not zero:
                raise Refused("parameter %d is not 0" % p.id)
    if op.data is None:
        raise Refused("operation %d has no per-node data (0x0238)" % op.op)
    if op.data.offsets is None:
        raise Refused("operation %d has no offsets (0x12C3)" % op.op)
    return op.data.offsets


def _out(carrier, **changes):
    """carrier after an Edit Poly: on 3ds Max's own polygons the same kind, order and diagonals; else no order and
    no diagonals, and on triangles (an Editable Mesh, a primitive, polygons an Edit Mesh passed on) no kind either:
    3ds Max's polygons are the triangles joined across their hidden edges. The remap goes."""
    if carrier.order == POLYGONS or carrier.kind in (EDITABLE_POLY, EXTRUSION):
        return carrier._replace(remap=None, **changes)
    return carrier._replace(order=None, kind=None, diagonals=None, remap=None, **changes)


def _not_ordered(carrier):
    """The reason an edit is not replayed on carrier, whose vertices are not 3ds Max's own in order."""
    if carrier.kind == PRIMITIVE:
        return "the mesh below is a primitive: 3ds Max's order of its vertices is not known"
    if carrier.kind == EXTRUSION:
        return "the mesh below is an extrusion (not measured)"
    if carrier.kind == EDITABLE_POLY and carrier.data.stored_vertices != len(carrier.data.positions):
        return "the mesh below is an Editable Poly with dead vertices under another Edit Poly (not measured)"
    if carrier.kind == EDITABLE_POLY:
        return "the mesh below is an Editable Poly with dead faces (not measured)"
    return "the mesh below is not 3ds Max's own polygons"


def _not_polygons(carrier, dead):
    """The reason a face record is not replayed on carrier, which is not 3ds Max's own polygons."""
    if carrier.order == TRIANGLES:
        return "the mesh below is triangles: 3ds Max's polygons of them are not known"
    if dead:
        return "the mesh below is an Editable Poly with dead vertices (not measured)"
    return _not_ordered(carrier)


def name(op):
    """The report's name of operation id op: docs/FORMAT.md's (reader.edits), else its id."""
    return edits.EDIT_POLY_OPERATIONS.get(op, "operation %d" % op)


def _empty(op):
    return op.selection is not None and not op.selection.indices


def _not_evaluated(ops):
    """Refused at the first record that is not one the module replays, named."""
    for op in ops:
        if op.op not in GO and not (op.op == EXTRUDE and _empty(op)):
            raise Refused("%s is not evaluated" % name(op.op))


def _parameters(op):
    """{id: value as stored (an int)} of face record op, every parameter of PARAMETERS[op.op] and no other."""
    what = name(op.op)
    if op.unknown:
        raise Refused("%s: its record holds chunks not read (0x%04X)" % (what, op.unknown[0].id))
    want, got = PARAMETERS[op.op], {}
    for p in op.parameters:
        if p.id not in want:
            raise Refused("%s: parameter %d is not evaluated" % (what, p.id))
        if p.id in got:
            raise Refused("%s: parameter %d is given twice" % (what, p.id))
        try:
            got[p.id] = p.i32
        except edits.EditError as exc:
            raise Refused("its edit cannot be read: %s" % exc) from None
    missing = [pid for pid in want if pid not in got]
    if missing:
        raise Refused("%s: parameter %d is not stored" % (what, missing[0]))
    return got


def _selected(numpy, op, data):
    """The polygon indices of face record op's selection on data (the mesh as it stands)."""
    sel, nf = op.selection, len(data.loop_starts)
    if sel is None:
        raise Refused("%s without its selection (0x0400)" % name(op.op))
    if sel.count != nf:
        raise Refused("%s: its selection counts %d polygons, the mesh has %d" % (name(op.op), sel.count, nf))
    return numpy.asarray(sel.indices, dtype=numpy.int64)


def _only_map_one(data, op):
    other = sorted(ch for ch in data.maps if ch != MAP)
    if other:
        raise Refused("%s: map channel %d below (channel %d only is measured)" % (name(op.op), other[0], MAP))


def _mesh(data, positions=None, loop_vertices=None, groups=None, ids=None, maps=None):
    """data with the arrays given in place of its own; the stored counts carried."""
    return geometry.MeshData(data.positions if positions is None else positions,
                             data.loop_vertices if loop_vertices is None else loop_vertices, data.loop_starts,
                             data.smoothing_groups if groups is None else groups,
                             data.material_ids if ids is None else ids, data.maps if maps is None else maps,
                             data.stored_vertices, data.stored_faces)


def _transform(numpy, op, data, remap):
    offsets = numpy.asarray(_offsets(op), dtype=numpy.float32).reshape(-1, 3)
    if remap is not None:
        remap = numpy.asarray(remap)
        if len(offsets) != len(remap) or int(remap.max(initial=-1)) >= len(data.positions):
            raise Refused("its offsets are of %d vertices, the mesh below stores %d" % (len(offsets), len(remap)))
        offsets = offsets[remap >= 0]
    if len(offsets) != len(data.positions):
        raise Refused("its offsets are of %d vertices, the mesh below has %d" % (len(offsets), len(data.positions)))
    return _mesh(data, positions=data.positions + offsets)


def _set_material(op, data, faces):
    mid = _parameters(op)[58]
    if not 0 <= mid <= 0xFFFF:
        raise Refused("%s: parameter 58 is not a material ID (%d)" % (name(op.op), mid))
    ids = data.material_ids.copy()
    ids[faces] = mid
    return _mesh(data, ids=ids)


def _set_smooth(numpy, op, data, faces, native):
    params = _parameters(op)
    if not native:
        raise Refused("%s: the smoothing groups below are not 3ds Max's (a Smooth below)" % name(op.op))
    groups = data.smoothing_groups.copy()
    kept = groups[faces] & numpy.uint32(~params[57] & 0xFFFFFFFF)
    groups[faces] = kept | numpy.uint32(params[56] & 0xFFFFFFFF)
    return _mesh(data, groups=groups)


def _flip(numpy, op, data, faces):
    _parameters(op)
    _only_map_one(data, op)
    starts = numpy.asarray(data.loop_starts, dtype=numpy.int64)
    totals = numpy.asarray(data.loop_totals, dtype=numpy.int64)
    face = numpy.repeat(numpy.arange(len(starts), dtype=numpy.int64), totals)
    rank = numpy.arange(len(face), dtype=numpy.int64) - starts[face]
    flipped = numpy.zeros(len(starts), dtype=bool)
    flipped[faces] = True
    pick = starts[face] + numpy.where(flipped[face], (totals[face] - rank) % totals[face], rank)
    maps = {ch: m._replace(indices=m.indices[pick]) for ch, m in data.maps.items()}
    return _mesh(data, loop_vertices=data.loop_vertices[pick], maps=maps)


def _delete(numpy, op, data, faces, diagonals):
    """(data without the faces, the diagonals left or None)."""
    isolated = _parameters(op)[26]
    if isolated not in (0, 1):
        raise Refused("%s: parameter 26 is not 0 or 1 (%d)" % (name(op.op), isolated))
    _only_map_one(data, op)
    nf = len(data.loop_starts)
    keep = numpy.ones(nf, dtype=bool)
    keep[faces] = False
    totals = numpy.asarray(data.loop_totals, dtype=numpy.int64)
    loops = numpy.repeat(keep, totals)
    kept = totals[keep]
    starts = (numpy.cumsum(kept) - kept).astype(numpy.int32)
    corners = data.loop_vertices[loops]
    if diagonals is not None:
        diagonals = numpy.asarray(diagonals)
        per_face = 2 * (totals - 3)
        if (per_face < 0).any() or len(diagonals) != int(per_face.sum()):
            diagonals = None
        else:
            diagonals = diagonals[numpy.repeat(keep, per_face)]
    positions = data.positions
    if isolated:
        used = numpy.zeros(len(positions), dtype=bool)
        used[data.loop_vertices] = True
        if not used.all():  # stack_epoly's boxes have none: which ones 3ds Max removes then is not shown
            raise Refused("%s: a vertex no polygon uses below (not measured)" % name(op.op))
        used[:] = False
        used[corners] = True
        positions = positions[used]
        corners = (numpy.cumsum(used) - 1).astype(numpy.int32)[corners]
    maps = {}
    for ch, m in data.maps.items():
        idx = m.indices[loops]
        used = numpy.zeros(len(m.uvw), dtype=bool)
        used[idx] = True
        maps[ch] = m._replace(uvw=m.uvw[used], indices=(numpy.cumsum(used) - 1).astype(numpy.int32)[idx])
    out = geometry.MeshData(positions, corners, starts, data.smoothing_groups[keep], data.material_ids[keep], maps)
    return out, diagonals


def _replay(numpy, ops, carrier, dead):
    """(the MeshData after ops, the diagonals after them)."""
    data, diagonals = carrier.data, carrier.diagonals
    for op in ops:
        if op.op == TRANSFORM:
            data = _transform(numpy, op, data, carrier.remap if dead else None)
            continue
        faces = _selected(numpy, op, data)
        if not len(faces):
            if op.op not in EMPTY_KEEPS:
                raise Refused("%s on an empty selection (not measured)" % name(op.op))
            if op.op == SET_MATERIAL:
                _set_material(op, data, faces)  # its parameters checked; nothing changes
            elif op.unknown:
                raise Refused("%s: its record holds chunks not read (0x%04X)" % (name(op.op), op.unknown[0].id))
            continue
        if op.op == SET_MATERIAL:
            data = _set_material(op, data, faces)
        elif op.op == SET_SMOOTH:
            data = _set_smooth(numpy, op, data, faces, carrier.groups_native)
        elif op.op == FLIP:
            data = _flip(numpy, op, data, faces)
        else:
            data, diagonals = _delete(numpy, op, data, faces, diagonals)
    return data, diagonals


def evaluate(_scene, modifier, carrier):
    """(the Carrier with the records replayed, no notes); Refused when it is not applied."""
    ops = read(modifier).operations
    if not ops:
        return _out(carrier), ()
    _not_evaluated(ops)
    face = next((op for op in ops if op.op != TRANSFORM), None)
    if face is None:  # a transform's own guards before the block's and the mesh's
        _offsets(ops[0])
    _block_matrix(modifier)
    dead = carrier.order is None and carrier.kind == EDITABLE_POLY and carrier.remap is not None
    if face is not None and carrier.order != POLYGONS:
        raise Refused("%s: %s" % (name(face.op), _not_polygons(carrier, dead)))
    if carrier.order not in (POLYGONS, TRIANGLES) and not dead:
        raise Refused(_not_ordered(carrier))
    if carrier.order != POLYGONS and len(ops) > 1:  # FixtureEPTwoMoves is an Editable Poly's
        raise Refused("%d transforms on %s (not measured)" % (
            len(ops), "an Editable Poly with dead vertices" if dead else "triangles"))
    if not is_rigid(modifier.context.tm):
        raise Refused(NOT_RIGID)
    import numpy
    data, diagonals = _replay(numpy, ops, carrier, dead)
    if carrier.order == POLYGONS:
        return _out(carrier, data=data, diagonals=diagonals), ()
    return _out(carrier, data=data), ()
