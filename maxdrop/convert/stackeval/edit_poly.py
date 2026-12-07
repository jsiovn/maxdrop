# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The Edit Poly modifier (docs/FORMAT.md "Edit Spline, Edit Mesh and Edit Poly"): an edit that only moved vertices,
replayed on the incoming polygons as the probe proved it (maxdrop-8gz.2).

The edit is the context's per-node data (0x2512, reader.edits.read_edit_poly): its operations in the order they were
applied. No operation: the input passes as it is. One transform (operation 53): its per-node offsets (0x12C4, one per
incoming vertex) are added to the vertices; the polygons, smoothing groups, material IDs and map channels stay, and
so does the order.

Refused (not applied, the reason the report gives): data that cannot be read (an offset that is not finite among
it); any other operation (named by its id: maxdrop-8gz.6.5); more than one operation (several transforms are not
shown); parameter 14 or 71 of the transform other than 0; the block's parameter 13 (a matrix3) missing, animated,
not finite or other than the identity; a mesh below that is not 3ds Max's own polygons (order POLYGONS: an Editable
Poly without dead elements, through modifiers that keep the order); a context matrix with a scale, a shear or a
mirror (the offsets are in object space also under a turned and moved context, stack_contexts; no fixture shows the
others: docs/FORMAT.md "Under another context matrix"); a transform without its offsets, or with offsets of another
vertex count than the mesh below. No bpy; numpy is imported when a mesh is evaluated.
"""
import math

from ...reader import edits, geometry, pblock
from .base import is_identity, is_rigid, NOT_RIGID, POLYGONS, Refused

TRANSFORM = 53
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


def evaluate(_scene, modifier, carrier):
    """(the Carrier with the vertices moved, no notes); Refused when it is not applied."""
    ops = read(modifier).operations
    if not ops:
        return carrier._replace(order=carrier.order if carrier.order == POLYGONS else None), ()
    other = next((op.op for op in ops if op.op != TRANSFORM), None)
    if other is not None:
        raise Refused("operation %d is not evaluated" % other)
    if len(ops) > 1:
        raise Refused("%d operations: several transforms are not evaluated" % len(ops))
    offsets = _offsets(ops[0])
    _block_matrix(modifier)
    if carrier.order != POLYGONS:
        raise Refused("the mesh below is not 3ds Max's own polygons")
    if not is_rigid(modifier.context.tm):
        raise Refused(NOT_RIGID)
    data = carrier.data
    if len(offsets) != len(data.positions):
        raise Refused("its offsets are of %d vertices, the mesh below has %d" % (len(offsets), len(data.positions)))
    import numpy
    positions = data.positions + numpy.asarray(offsets, dtype=numpy.float32).reshape(-1, 3)
    out = geometry.MeshData(positions, data.loop_vertices, data.loop_starts, data.smoothing_groups, data.material_ids,
                            data.maps, data.stored_vertices, data.stored_faces)
    return carrier._replace(data=out), ()
