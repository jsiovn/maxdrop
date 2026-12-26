# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""What the evaluators and the stack share: the orders, the base kinds, the carrier, the refusal (the package's
docstring says what each means), the selection passed up and its hook (selected), and the tests of a context
matrix. No bpy."""
import collections
import math

from ...reader.geometry import FACE, OBJECT, VERTEX  # noqa: F401  (FACE: the package's name)

TRIANGLES, POLYGONS = "triangles", "polygons"
EDITABLE_POLY, EDITABLE_MESH, PRIMITIVE, EXTRUSION = "editable_poly", "editable_mesh", "primitive", "extrusion"
TRIANGULATED = "triangulated"


class Refused(Exception):
    """A modifier not evaluated on this mesh; str() is the short reason the report gives."""


class Carrier(collections.namedtuple("Carrier", "data order groups_native kind diagonals remap selection hidden sharp",
                                     defaults=(None, None, None, None, None))):
    """A reader MeshData (data) and what is known of it (the package docstring); selection, what the object below
    passes up: None (everything: object level), a Selected or an Unknown (convert.stackeval.selection); hidden, a bool
    per loop of data (the edge from it to its face's next loop is hidden: convert.polygons joins the faces across it
    below a smoother; 3ds Max's triangles, or a primitive's or an extrusion's polygons whose edges between 3ds Max
    hides), None where data's faces are the polygons 3ds Max smooths; sharp, the edges (vertex pairs (E, 2)) a Corona
    proxy's normals make sharp, beside those of the smoothing groups, None on anything else: such a carrier has no
    kind, and every evaluator that numbers the vertices anew or changes the faces or the groups refuses it; one that
    only moves vertices keeps them."""
    __slots__ = ()


class Selected(collections.namedtuple("Selected", "level mask")):
    """A sub-object selection passed up: level reader.geometry VERTEX or FACE, mask a bool per vertex or face of the
    carrier's data (the selected ones; at least one)."""
    __slots__ = ()


class Unknown(collections.namedtuple("Unknown", "reason")):
    """A sub-object selection passed up that no fixture shows (docs/FORMAT.md "A sub-object selection below", its
    Open list): reason says which."""
    __slots__ = ()


SUB_OBJECT = "a sub-object selection below"  # in every refusal of selected(): the report's fixed words
# Soft selection on (docs/FORMAT.md "A soft selection"): 3ds Max weighs the vertices around the selection and fits the
# modifier's context to them; neither is measured, so the selection is not passed as a plain one
SOFT = "a soft selection"
SOFT_NOT_READ = "its soft selection is not stored or cannot be read"


def soft_unknown(soft):
    """None when soft selection is off (False), else the Unknown that refuses it: on (True) or not read (None)."""
    return None if soft is False else Unknown(SOFT if soft else SOFT_NOT_READ)


def selected(carrier, level, context):
    """The hook of a modifier that acts on a selection of level (VERTEX or FACE) as 3ds Max does: None when the
    object below passes everything up (object level), else the bool mask of the vertices or faces it acts on.
    Refused for a selection of another level, one no fixture shows (Unknown), or when the modifier's context
    (reader.modifiers Context) is not the selection's: a modifier added above a selection gets the box of the
    selected vertices (of the selected faces' vertices) around their centre and a translation by minus that centre
    (stack_select); one added before the level was set keeps the object's (open)."""
    sel = carrier.selection
    if sel is None:
        return None
    if isinstance(sel, Unknown):
        raise Refused("%s: %s (not measured)" % (SUB_OBJECT, sel.reason))
    if sel.level != level:
        raise Refused("%s at %s level (not measured)" % (SUB_OBJECT, sel.level))
    data = carrier.data
    count = len(data.positions) if level == VERTEX else len(data.loop_starts)
    if len(sel.mask) != count:  # passed() checks it; a guard against a carrier made elsewhere
        raise Refused("%s of %d %s, the mesh has %d" % (SUB_OBJECT, len(sel.mask),
                                                         "vertices" if level == VERTEX else "faces", count))
    _fitted(data, sel, context)
    return sel.mask


CONTEXT_TOLERANCE = 1e-4  # times the selection's size: single-precision positions and context values
# and, as many single-precision steps, times the largest coordinate: 3ds Max's centre far from the origin
CONTEXT_STEPS = 2


def _fitted(data, sel, context):
    """Refused unless context's box and matrix are those of sel's vertices (selected()'s docstring)."""
    import numpy
    if context is None or context.box is None:
        raise Refused("%s without a stored modifier context (not measured)" % SUB_OBJECT)
    tm = numpy.asarray(context.tm, dtype=numpy.float64)
    box = numpy.asarray(context.box, dtype=numpy.float64)
    if sel.level == VERTEX:
        picked = numpy.asarray(sel.mask, dtype=bool)
    else:
        picked = numpy.zeros(len(data.positions), dtype=bool)
        picked[numpy.asarray(data.loop_vertices)[numpy.repeat(numpy.asarray(sel.mask, dtype=bool),
                                                              data.loop_totals)]] = True
    p = numpy.asarray(data.positions, dtype=numpy.float64)[picked]
    if not (numpy.isfinite(tm).all() and numpy.isfinite(box).all() and len(p)):
        raise Refused("%s: its modifier context is not finite" % SUB_OBJECT)
    lo, hi = p.min(axis=0), p.max(axis=0)
    centre = (lo + hi) / 2.0
    want = numpy.vstack((numpy.hstack((numpy.eye(3), numpy.zeros((3, 1)))), numpy.append(-centre, 1.0)))
    off = max(float(numpy.abs(tm - want).max()), float(numpy.abs(box - numpy.stack((lo - centre, hi - centre))).max()))
    far = max(float(numpy.abs(lo).max()), float(numpy.abs(hi).max()))
    if not off <= CONTEXT_TOLERANCE * max(1.0, float((hi - lo).max())) + CONTEXT_STEPS * 2.0 ** -23 * far:
        raise Refused("%s: its modifier context is not the selection's (the modifier added before the level was "
                      "set: not measured)" % SUB_OBJECT)


def of_mesh(data):
    """What a base mesh passes up (reader.geometry MeshData.subobject): None at object level or with no level known
    to the reader's class (a primitive's), Selected at vertex or face level, Unknown for a level not stored or not
    listed, a soft selection on or not read (SOFT, SOFT_NOT_READ), a selection that cannot be read or an empty one."""
    so = data.subobject
    if so is None or so.level == OBJECT:
        return None
    if so.level is None:
        if so.error is not None:
            return Unknown("the level of the object below cannot be read: %s" % so.error)
        if so.raw is None:
            return Unknown("the level of the object below is not stored")
        return Unknown("the object below is at sub-object level %d" % so.raw)
    if so.soft is not False:
        return soft_unknown(so.soft)
    mask = so.vertices if so.level == VERTEX else so.faces
    if mask is None:
        return Unknown("its selection cannot be read: %s" % so.error)
    if not mask.any():
        return Unknown("an empty %s selection" % so.level)
    return Selected(so.level, mask)


def is_identity(tm):
    """Whether a context matrix (reader.modifiers Context.tm, 4 x 4) is exactly the identity."""
    return all(tm[r][c] == (1.0 if r == c else 0.0) for r in range(4) for c in range(4))


RIGID_TOLERANCE = 1e-5  # the 3x3 of 0x2510 is single precision: rows of 0.866025 and 0.5 (stack_contexts)


def is_rigid(tm):
    """Whether a context matrix (reader.modifiers Context.tm, 4 x 4) only turns and moves: every value finite, the last
    column (0, 0, 0, 1), its 3 x 3 orthonormal within RIGID_TOLERANCE and of a positive determinant (a scale, a shear
    or a mirror is not; no fixture shows one)."""
    if not all(isinstance(v, float) and math.isfinite(v) for row in tm for v in row):
        return False
    if any(tm[r][3] != (1.0 if r == 3 else 0.0) for r in range(4)):
        return False
    rot = [tm[r][:3] for r in range(3)]
    for a in range(3):
        for b in range(3):
            dot = sum(rot[a][k] * rot[b][k] for k in range(3))
            if not abs(dot - (1.0 if a == b else 0.0)) <= RIGID_TOLERANCE:
                return False
    det = (rot[0][0] * (rot[1][1] * rot[2][2] - rot[1][2] * rot[2][1])
           - rot[0][1] * (rot[1][0] * rot[2][2] - rot[1][2] * rot[2][0])
           + rot[0][2] * (rot[1][0] * rot[2][1] - rot[1][1] * rot[2][0]))
    return det > 0.0


NOT_RIGID = "its context matrix is not a rotation and a translation"


def order_of(kind, data):
    """The order of reader MeshData data read from a base of kind: TRIANGLES for an Editable Mesh, POLYGONS for an
    Editable Poly whose stored vertices and faces are all live (none dead, none renumbered), else None."""
    if kind == EDITABLE_MESH:
        return TRIANGLES
    if kind == EDITABLE_POLY and data.stored_vertices == len(data.positions) and \
            data.stored_faces == len(data.loop_starts):
        return POLYGONS
    return None


def of_base(data, kind):
    """The Carrier of a base mesh: its order (order_of), its own smoothing groups, what it passes up (of_mesh); an
    Editable Poly's stored diagonals and vertex remap; any other kind's data.hidden (an Editable Mesh's flags, the
    edges a primitive or an extrusion hides) (reader.geometry MeshData)."""
    if kind == EDITABLE_POLY:
        return Carrier(data, order_of(kind, data), True, kind, data.diagonals, data.vertex_remap, of_mesh(data))
    return Carrier(data, order_of(kind, data), True, kind, selection=of_mesh(data), hidden=data.hidden)
