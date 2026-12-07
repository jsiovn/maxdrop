# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""What the evaluators and the stack share: the orders, the base kinds, the carrier, the refusal (the package's
docstring says what each means) and the tests of a context matrix. No bpy."""
import collections
import math

TRIANGLES, POLYGONS = "triangles", "polygons"
EDITABLE_POLY, EDITABLE_MESH, PRIMITIVE, EXTRUSION = "editable_poly", "editable_mesh", "primitive", "extrusion"
TRIANGULATED = "triangulated"


class Refused(Exception):
    """A modifier not evaluated on this mesh; str() is the short reason the report gives."""


class Carrier(collections.namedtuple("Carrier", "data order groups_native kind diagonals remap",
                                     defaults=(None, None))):
    """A reader MeshData (data) and what is known of it (the package docstring)."""
    __slots__ = ()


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
    """The Carrier of a base mesh: its order (order_of), its own smoothing groups; an Editable Poly's stored diagonals
    and vertex remap (reader.geometry MeshData)."""
    if kind == EDITABLE_POLY:
        return Carrier(data, order_of(kind, data), True, kind, data.diagonals, data.vertex_remap)
    return Carrier(data, order_of(kind, data), True, kind)
