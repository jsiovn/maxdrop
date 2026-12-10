# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The Edit Spline modifier (docs/FORMAT.md "Edit Spline, Edit Mesh and Edit Poly"): its edit replayed on the
incoming shape, as the probe proved it (maxdrop-8gz.2).

The edit is the context's per-node data (0x2512, reader.edits.read_edit_spline): one record per Bezier vertex of the
input spline (in vector, knot, out vector per knot) and the shape as of the last edit (0x1040). State 0 (never
edited), or no record: the input passes as it is. Every record k names vertex k of spline 0: its offset is added to
the input's Bezier vertex k, so the edit follows a change below it. Every record is -1, -1 (after a topology edit):
the stored shape replaces the input's splines. The result keeps the input's interpolation and rendering.

Refused (not applied, the reason the report gives): data that cannot be read (an offset that is not finite among
it); some records -1 and others not; a record that names another vertex or spline; an edit of more than one input
spline or record list; an input of other than one spline or whose Bezier vertex count is not the records'; a context
matrix with a scale, a shear or a mirror (the offsets are in object space also under a turned and moved context,
stack_contexts; no fixture shows the others: docs/FORMAT.md "Under another context matrix"); records -1 under a
context matrix other than the identity (stack_contexts holds mapped records only), without a stored shape, or with
one that holds no spline. No bpy.
"""
from ...reader import edits
from .base import is_identity, is_rigid, NOT_RIGID, Refused

_UNMAPPED = (-1, -1)
_PER_KNOT = 3  # in vector, knot, out vector


def read(modifier):
    """The reader.edits EditSpline of modifier; Refused when there is none or it cannot be read."""
    if modifier.context is None:
        raise Refused("no modifier context")
    if modifier.context.data is None:
        raise Refused("no per-node data (0x2512)")
    try:
        return edits.read_edit_spline(modifier.context.data)
    except edits.EditError as exc:
        raise Refused("its edit cannot be read: %s" % exc) from None


def _guards(es, modifier, shape):
    """Refused unless the edit was made on the one spline of shape, under a context that only turns and moves."""
    if len(shape.splines) != 1:
        raise Refused("the shape below has %d splines, its edit was made on one" % len(shape.splines))
    n, have = len(es.maps[0]), _PER_KNOT * len(shape.splines[0].knots)
    if n != have:
        raise Refused("its edit was made on %d Bezier vertices, the spline below has %d" % (n, have))
    if not is_rigid(modifier.context.tm):
        raise Refused(NOT_RIGID)


def _add(p, offset):
    return tuple(a + b for a, b in zip(p, offset))


def evaluate(_scene, modifier, shape):
    """(the reader Shape with the edit replayed, no notes); Refused when it is not applied."""
    es = read(modifier)
    if es.state == 0 or not any(es.maps):
        return shape, ()
    if es.inputs != 1:
        raise Refused("its edit was made on %d input splines" % es.inputs)
    if len(es.maps) != 1:
        raise Refused("its edit holds %d record lists" % len(es.maps))
    records = es.maps[0]
    unmapped = [(r.spline, r.vertex) == _UNMAPPED for r in records]
    if any(unmapped) and not all(unmapped):
        raise Refused("some of its records are mapped and others not")
    if not any(unmapped):
        for k, r in enumerate(records):
            if (r.spline, r.vertex) != (0, k):
                raise Refused("record %d names spline %d vertex %d" % (k, r.spline, r.vertex))
    _guards(es, modifier, shape)
    if all(unmapped):
        if not is_identity(modifier.context.tm):
            raise Refused("its stored shape under a context matrix other than the identity is not evaluated")
        if es.stored is None:
            raise Refused("its records are -1 and it holds no stored shape (0x1040)")
        if not es.stored:
            raise Refused("its stored shape holds no spline")
        return shape._replace(splines=es.stored, issues=()), ()
    spline = shape.splines[0]
    knots = tuple(k._replace(in_vec=_add(k.in_vec, records[_PER_KNOT * j].offset),
                             point=_add(k.point, records[_PER_KNOT * j + 1].offset),
                             out_vec=_add(k.out_vec, records[_PER_KNOT * j + 2].offset))
                  for j, k in enumerate(spline.knots))
    return shape._replace(splines=(spline._replace(knots=knots),), issues=()), ()
