# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""What the evaluators and the stack share: the orders, the base kinds, the carrier, the refusal (the package's
docstring says what each means) and the identity test of a context matrix. No bpy."""
import collections

TRIANGLES, POLYGONS = "triangles", "polygons"
EDITABLE_POLY, EDITABLE_MESH, PRIMITIVE, EXTRUSION = "editable_poly", "editable_mesh", "primitive", "extrusion"


class Refused(Exception):
    """A modifier not evaluated on this mesh; str() is the short reason the report gives."""


class Carrier(collections.namedtuple("Carrier", "data order groups_native kind")):
    """A reader MeshData (data) and what is known of it (the package docstring)."""
    __slots__ = ()


def is_identity(tm):
    """Whether a context matrix (reader.modifiers Context.tm, 4 x 4) is exactly the identity."""
    return all(tm[r][c] == (1.0 if r == c else 0.0) for r in range(4) for c in range(4))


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
    """The Carrier of a base mesh: its order (order_of), its own smoothing groups."""
    return Carrier(data, order_of(kind, data), True, kind)
