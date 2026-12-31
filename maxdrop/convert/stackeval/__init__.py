# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Modifiers evaluated on a mesh, one after the other: the registry, the carrier and the refusal.

    found = entry(modifier)             # Entry(evaluate, moves, key, passes) of a reader Modifier's class, None without
                                        # one
    c = of_base(data, kind)             # a base mesh's Carrier(data, order, groups_native, kind, diagonals, remap,
                                        # selection, hidden, sharp)
    mask = selected(c, VERTEX, modifier.context)    # an evaluator's hook: None (everything) or what it acts on
    sel = passed(scene, modifier, cls, incoming, before, after)    # what goes on above a modifier of the run
    c, notes = found.evaluate(scene, modifier, c)     # a new Carrier; Refused (a short reason) when not evaluated
    reason = found.passes(scene, modifier)            # a class passed, not applied: why (the report's words)
    part = key_part(modifier)           # what decides its result, for the mesh key (found.key's when it gives one)
    evaluate = shape_entry(modifier)    # on a shape: evaluate(scene, modifier, shape) -> (reader Shape, notes)

The registry is keyed by (superclass, ClassID), never by a class name: an entry's evaluate(scene, modifier,
carrier) returns (a new Carrier, notes: short lines about the result, each named once per modifier) or raises
Refused; moves says whether it can move positions (the caller then checks them against single precision again);
key, when given, is a callable(modifier) -> its own key part, else key_part's default is used.

A class that changes nothing at rest but is not applied (Skin, Morpher: rest.py) has passes instead of evaluate: a
callable(scene, modifier) -> the reason the report gives after "<Class> is not applied: " (never raises), or None
where the scene walk names the modifier itself (the displacement modifiers: convert/displace.py). The run
goes on above it with the carrier as it received it (convert/scene/stack.py): it is not in the modifiers applied,
the mesh key gets its key part, and every node of the run gets its line. An Attribute Holder, which changes nothing
in any state, is an ordinary entry (applied).

order says whether the vertices and faces are 3ds Max's own, in kind and order: TRIANGLES (an Editable Mesh, or
what an Edit Mesh made of 3ds Max's own polygons), POLYGONS (an Editable Poly without dead vertices or faces:
order_of) or None (anything else: a primitive, an extrusion, an Editable Poly the reader renumbered). It is set from
the base object's class, never from stored counts alone; an evaluator that keeps the vertices and faces keeps it.
groups_native says whether the smoothing groups are 3ds Max's own numbers (False once a rule such as Smooth assigned
bits of its own that only give the right hard edges). kind says what 3ds Max's object is at this point, against
the data: EDITABLE_POLY (its polygons are the data's), EDITABLE_MESH (its triangles are the data's), PRIMITIVE and
TRIANGULATED (it holds triangles that cut the data's polygons along diagonals the data does not keep: a primitive,
or polygons an Edit Mesh passed on), EXTRUSION, or None for anything no rule knows (a class read beside them, what
an Edit Poly made of triangles). diagonals and remap are an Editable Poly's stored triangulation diagonals and
stored-to-live vertex index (reader.geometry MeshData), None when not known: an evaluator that changes the faces
clears them; the others carry them (Carrier._replace keeps them). hidden says which edges of 3ds Max's triangles are
hidden, a bool per loop (an Editable Mesh's; what an Edit Mesh made, which replays it; the edges between a
primitive's or an extrusion's polygons that 3ds Max hides), None where the data's faces are the polygons 3ds Max
smooths: an evaluator that changes the loops replaces it. selection is what the object below passes up
(docs/FORMAT.md "A sub-object selection below"): None (everything), Selected (a level and a mask) or
Unknown (not shown); the stack sets it after every modifier (passed), an evaluator that acts on a selection asks
selected() for its mask (the FFDs' vertices, Smooth faces; convert/scene/stack.py does it for a UVW Map), so that it
refuses above any other. Edit Mesh and Edit Poly replay their edits by index whatever is selected below: they do not
ask, and what they pass up above a selection is Unknown (passed).

A shape's modifiers have a registry of their own (SHAPES, by (superclass, ClassID) as well): their evaluate(scene,
modifier, shape) takes and returns a reader Shape (convert/scene/stack.py runs them below an Extrude); a class in it
is never in REGISTRY, so a mesh run ends at it. Their key part is key_part's default.
No bpy; numpy is imported by the rules when a mesh is evaluated.
"""
import collections

from ...reader import classids
from . import edit_mesh, edit_poly, edit_spline, ffd, ffd_spline, material, noise, rest, smooth, xform
from .base import (  # noqa: F401  (the package's names)
    Carrier, EDITABLE_MESH, EDITABLE_POLY, EXTRUSION, FACE, of_base, of_mesh, order_of, POLYGONS, PRIMITIVE, Refused,
    selected, Selected, SUB_OBJECT, TRIANGLES, TRIANGULATED, Unknown, VERTEX,
)
from .material import is_material  # noqa: F401
from .selection import passed  # noqa: F401


class Entry(collections.namedtuple("Entry", "evaluate moves key passes", defaults=(False, None, None))):
    """A registered class: evaluate(scene, modifier, carrier) -> (Carrier, notes); moves: it can move positions;
    key: None, or a callable(modifier) -> the key part it gives for itself; passes: None, or (evaluate None) a
    callable(scene, modifier) -> the reason a class passed is not applied (None: named elsewhere)."""
    __slots__ = ()


def entry(modifier):
    """The Entry of reader Modifier modifier's class, None when it has none."""
    return REGISTRY.get((modifier.superclass, modifier.class_id))


def shape_entry(modifier):
    """The evaluate(scene, modifier, shape) of reader Modifier modifier's class on a shape, None when it has none."""
    return SHAPES.get((modifier.superclass, modifier.class_id))


def key_part(modifier):
    """What decides modifier's result on a mesh: (its index, (context matrix, box) or None when its context cannot
    be read, (derived object, reference slot) when the context holds per-node data, else None), or the part its
    entry gives for itself. The Context itself is never in a key: its data compares by identity."""
    found = entry(modifier)
    if found is not None and found.key is not None:
        return found.key(modifier)
    c = modifier.context
    return (modifier.index, None if c is None else (c.tm, c.box),
            (modifier.derived, modifier.slot) if c is not None and c.data is not None else None)


REGISTRY = {
    (classids.SC_OSMODIFIER, classids.SMOOTH): Entry(smooth.evaluate),
    (classids.SC_OSMODIFIER, classids.MATERIAL_MODIFIER): Entry(material.evaluate, key=material.key),
    (classids.SC_OSMODIFIER, classids.EDIT_MESH): Entry(edit_mesh.evaluate, moves=True),
    (classids.SC_OSMODIFIER, classids.EDIT_POLY): Entry(edit_poly.evaluate, moves=True),
    (classids.SC_OSMODIFIER, classids.FFD_2X2X2): Entry(ffd.evaluate, moves=True),
    (classids.SC_OSMODIFIER, classids.FFD_3X3X3): Entry(ffd.evaluate, moves=True),
    (classids.SC_OSMODIFIER, classids.FFD_4X4X4): Entry(ffd.evaluate, moves=True),
    (classids.SC_OSMODIFIER, classids.FFD_BOX): Entry(ffd_spline.evaluate, moves=True),
    (classids.SC_OSMODIFIER, classids.FFD_CYL): Entry(ffd_spline.evaluate, moves=True),
    (classids.SC_OSMODIFIER, classids.XFORM): Entry(xform.evaluate, moves=True),
    (classids.SC_OSMODIFIER, classids.NOISE_MODIFIER): Entry(noise.evaluate, moves=True),
    (classids.SC_OSMODIFIER, classids.ATTRIBUTE_HOLDER): Entry(rest.attribute_holder),
    (classids.SC_OSMODIFIER, classids.SKIN): Entry(None, passes=rest.skin),
    (classids.SC_OSMODIFIER, classids.MORPHER): Entry(None, passes=rest.morpher),
    (classids.SC_OSMODIFIER, classids.VRAY_DISPLACEMENT_MOD): Entry(None, passes=rest.displacement),
    (classids.SC_OSMODIFIER, classids.CORONA_DISPLACEMENT_MOD): Entry(None, passes=rest.displacement),
}

SHAPES = {
    (classids.SC_OSMODIFIER, classids.EDIT_SPLINE): edit_spline.evaluate,
}
