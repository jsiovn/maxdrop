# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""What a modifier of the evaluation run passes up: the sub-object selection a modifier above acts on (provisional
rule P2 settled from stack_select, docs/FORMAT.md "A sub-object selection below").

    sel = passed(scene, modifier, cls, incoming, before, after)    # what goes on above modifier

The base's own is of_mesh's (base.py); convert/scene/stack.py hands each modifier's result over to the next one here,
after every modifier of the run. An Edit Mesh or Edit Poly left at vertex or face level passes its own selection up (its
level from its own chunk, its selection from its context: reader.edits) when the fixture shows that: nothing selected
below it (the object below at object level), soft selection off (on, or not read: Unknown, base.SOFT), 3ds Max's own
triangles below an Edit Mesh (order TRIANGLES) or polygons below an Edit Poly (order POLYGONS), the selection's bit
count that of the mesh it gives, not empty, no face deleted by an Edit Mesh left at face level, no vertex or face made
or vertex deleted by an Edit Mesh at either level, and no record but transforms in an Edit Poly (stack_select shows
none). At object level it passes everything up when the object below does.
Every other modifier passes everything up when the object below does. Anything else is not shown (the Open list):
an Edit Mesh or Edit Poly at object level above a sub-object selection, or at a sub-object level above one, a level
not stored or not listed, an empty selection, a selection passed up through any other modifier: Unknown, so that a
modifier above that acts on a selection refuses (base.selected). No bpy; numpy is imported when a mask is made.
"""
import collections

from ...reader import classids, edits
from ...reader.geometry import FACE, OBJECT, VERTEX
from .base import POLYGONS, Selected, SOFT, SOFT_NOT_READ, TRIANGLES, Unknown
from .edit_poly import TRANSFORM


class _Edit(collections.namedtuple("_Edit", "read_level read_soft order ids")):
    """An edit modifier that keeps a selection: its level reader, its soft selection reader (of the scene and the
    reader Modifier: True, False or None), the order below it that the fixture shows, the record id of its selection
    per level."""
    __slots__ = ()


def _mesh_selection(data, cid, level):
    """(the Bits of Edit Mesh selection record cid or None, what its edit does that stack_select does not show at
    level or None: it deletes faces at face level, makes a vertex or a face or deletes a vertex at either)."""
    em = edits.read_edit_mesh(data)
    deleted = any(isinstance(r, edits.DeletedFaces) and r.bits.indices for r in em.records)
    made = any(isinstance(r, (edits.Clones, edits.MadeFaces)) and r.items
               or isinstance(r, edits.DeletedVertices) and r.bits.indices for r in em.records)
    what = ("deletes faces" if deleted and level == FACE else
            "makes vertices or faces or deletes vertices" if made else None)
    return next((r.bits for r in em.records if isinstance(r, edits.Selection) and r.id == cid), None), what


def _poly_selection(data, cid, _level):
    """(the Bits of Edit Poly selection cid or None, what its edit does that stack_select does not show or None: a
    record other than a transform)."""
    other = any(op.op != TRANSFORM for op in edits.read_edit_poly(data).operations)
    return edits.read_edit_poly_selection(data, cid), "replays a record other than a transform" if other else None


_EDITS = {
    (classids.SC_OSMODIFIER, classids.EDIT_MESH): _Edit(
        edits.read_edit_mesh_level, lambda scene, m: edits.read_edit_mesh_soft(scene.chunk(m.index))[0], TRIANGLES,
        {VERTEX: 0x0400, FACE: 0x0420}),
    (classids.SC_OSMODIFIER, classids.EDIT_POLY): _Edit(
        edits.read_edit_poly_level, lambda _scene, m: edits.edit_poly_soft(m.blocks), POLYGONS,
        {VERTEX: 0x0200, FACE: 0x0220}),
}
_READERS = {TRIANGLES: _mesh_selection, POLYGONS: _poly_selection}


def passed(scene, modifier, cls, incoming, before, after):
    """What goes on above reader Modifier modifier (its class name cls), evaluated or not: incoming, the selection it
    received (a Carrier's selection); before and after, the Carriers it received and gave (the same when it was not
    applied)."""
    edit = _EDITS.get((modifier.superclass, modifier.class_id))
    if edit is None:
        return None if incoming is None else Unknown("passed up through %s" % cls)
    try:
        level, raw = edit.read_level(scene.chunk(modifier.index))
    except edits.EditError as exc:
        return Unknown("the level of %s cannot be read: %s" % (cls, exc))
    if level == OBJECT:
        return None if incoming is None else Unknown("%s at object level above it" % cls)
    if incoming is not None:
        return Unknown("%s at a sub-object level above another selection" % cls)
    if level is None:
        return Unknown("the level of %s is not stored" % cls if raw is None else
                       "%s at sub-object level %d" % (cls, raw))
    try:
        soft = edit.read_soft(scene, modifier)
    except edits.EditError:
        soft = None
    if soft is not False:
        return Unknown(SOFT if soft else SOFT_NOT_READ)
    if before.order != edit.order:
        return Unknown("%s at %s level on another mesh than the fixture's" % (cls, level))
    c = modifier.context
    if c is None or c.data is None:
        return Unknown("%s at %s level without per-node data" % (cls, level))
    try:
        bits, what = _READERS[edit.order](c.data, edit.ids[level], level)
    except edits.EditError as exc:
        return Unknown("the selection of %s cannot be read: %s" % (cls, exc))
    if what is not None:
        return Unknown("%s at %s level %s" % (cls, level, what))
    data = after.data
    count = len(data.positions) if level == VERTEX else len(data.loop_starts)
    if bits is None or not bits.indices:
        return Unknown("an empty %s selection" % level)
    if bits.count != count or bits.indices[-1] >= count:
        return Unknown("the %s selection of %s counts %d, the mesh %d" % (level, cls, bits.count, count))
    import numpy
    mask = numpy.zeros(count, dtype=bool)
    mask[list(bits.indices)] = True
    return Selected(level, mask)
