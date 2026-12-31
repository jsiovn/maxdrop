# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The Material modifier (docs/FORMAT.md "The Material modifier"): one material ID on every face below it, or, above a
sub-object face selection, on the selected faces alone; no vertex moved, no face or group changed.

The ID is parameter 0 of the old ParamBlock in reference slot 0 (Modifier.legacy[0], not Modifier.blocks). It is the
1-based number the modifier's panel shows; MaxDrop stores material IDs zero-based (reader.geometry: 3ds Max shows 1 for
0), so the zero-based ID is the stored number minus one, clamped to a uint16: 3ds Max clamps a number below 1 to 1 and
one above 65536 to 65536 (stack_material, measured against snapshotAsMesh's getFaceMatID), never refusing an integer, so
MaxDrop clamps too. Above a face selection (base.selected) the selected faces take the ID and the others keep theirs;
refused where selected() refuses (another level, a selection no fixture shows, a context that is not the selection's).

Its result does not depend on the modifier's context while nothing is selected below (the modifier reads nothing from
it), so the mesh key is the modifier's index and its ID, never its context (key): nodes that reach one base and one
Material modifier at several contexts (a referenced or instanced modifier) share one mesh, where the default key part,
which carries the context matrix and box, would split them into one mesh each. test_stackeval_material.py's
test_registry_uses_the_key pins that the registration carries this key. Above a face selection selected() does use the
context, so a cached mesh can reach a node whose context would be judged otherwise; the applied result is the same for
all of them (the selection is the base's), never a wrong ID.

Refused: no old block in slot 0, parameter 0 not stored, an animated ID (a controller on parameter 0), a value that is
not a whole number, or a mesh below of no kind a rule knows (a proxy or a class read beside the meshes: not measured).
No bpy; numpy is imported when a mesh is evaluated.
"""
from ...reader import classids, geometry
from .base import (EDITABLE_MESH, EDITABLE_POLY, EXTRUSION, FACE, PRIMITIVE, Refused, selected, TRIANGULATED)

SLOT_BLOCK = 0  # the old ParamBlock in reference slot 0
P_ID = 0  # parameter 0: the material ID the panel shows (1-based)
MAX_ID = 0xFFFF  # material IDs are a uint16 per face (reader.geometry)
# the mesh kinds the ID is written onto: the Material modifier overwrites per-face IDs with no dependence on the
# geometry, so the rule measured on these four (stack_material) is the same on triangles an Edit Mesh passes on; a
# carrier of no kind (a proxy's mesh, a class read beside the meshes) is left to its report line
APPLIED = (EDITABLE_POLY, EDITABLE_MESH, PRIMITIVE, EXTRUSION, TRIANGULATED)


def is_material(modifier):
    """Whether a reader Modifier is a Material modifier (dispatch on its ClassID, never its name)."""
    return modifier.superclass == classids.SC_OSMODIFIER and modifier.class_id == classids.MATERIAL_MODIFIER


def read_id(modifier):
    """The zero-based, uint16-clamped material ID of a reader Modifier of class Material; Refused when it cannot be
    read."""
    block = modifier.legacy.get(SLOT_BLOCK)
    if block is None:
        raise Refused("no parameter block (reference slot 0)")
    if block.controller(P_ID) is not None:
        raise Refused("its material ID is animated (a controller)")
    value = block.get(P_ID)
    if value is None:
        raise Refused("its material ID is not stored")
    if isinstance(value, bool) or not isinstance(value, int):
        raise Refused("its material ID is not a whole number: %r" % (value,))
    return max(0, min(value - 1, MAX_ID))


def evaluate(_scene, modifier, carrier):
    """(the Carrier with the Material modifier's ID on its faces, ()); Refused when it is not evaluated."""
    import numpy
    value = read_id(modifier)
    if carrier.kind not in APPLIED:
        raise Refused("the mesh below is of another kind (not measured)")
    mask = selected(carrier, FACE, modifier.context)
    data = carrier.data
    ids = numpy.array(data.material_ids, dtype=numpy.uint16)  # a copy: cached carriers share data.material_ids
    if mask is None:
        ids[:] = value
    else:
        ids[numpy.asarray(mask, dtype=bool)] = value
    out = geometry.MeshData(data.positions, data.loop_vertices, data.loop_starts, data.smoothing_groups, ids,
                            data.maps, data.stored_vertices, data.stored_faces, data.diagonals, data.vertex_remap,
                            data.subobject, data.hidden)
    return carrier._replace(data=out), ()


def key(modifier):
    """The modifier's mesh-key part: its index and its resolved ID (None when refused), never its context, so that
    instances at several contexts share one mesh (the module docstring)."""
    try:
        value = read_id(modifier)
    except Refused:
        value = None
    return modifier.index, value
