# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The displacement modifiers, VRayDisplacementMod and CoronaDisplacementMod: what the file says of one, and why it is
not built.

    facts = of_stack(scene, modifiers, renderer)    # a Facts per modifier of a stack (reader Modifiers) that counts
    facts[0].reason, facts[0].role                  # why it is not built whatever its map is, or None; what it does

Each renderer reads its own modifier alone. V-Ray does not look at the switch "off in renders", Corona does
(docs/FORMAT.md, "Displacement, measured"). No bpy.
"""
import collections

from ..reader import classids, pblock
from . import params

VRAY = (classids.SC_OSMODIFIER, classids.VRAY_DISPLACEMENT_MOD)
CORONA = (classids.SC_OSMODIFIER, classids.CORONA_DISPLACEMENT_MOD)
CLASSES = {VRAY: classids.VRAY_RENDERER, CORONA: classids.CORONA_RENDERER}  # each with the renderer that reads it
SLOT_BLOCK = 0
V_AMOUNT, V_TEXMAP, V_SHIFT, V_CHANNEL, V_WATER, V_TYPE, V_OBJECT_MTL, V_RELATIVE, V_VECTOR, V_MIN, V_MAX = \
    0, 2, 5, 7, 8, 11, 13, 23, 25, 27, 28
C_TEXMAP, C_WATER, C_MIN, C_MAX, C_SOURCE, C_OVERRIDE, C_SIZE_TYPE, C_WORLD_SIZE = \
    100, 101, 103, 104, 105, 106, 107, 109
TYPE_2D = 0
SOURCE_MATERIAL = 0
SIZE_WORLD = 1

OWN, MATERIAL, MAPLESS = "own", "material", "mapless"  # Facts.role: the map it displaces by

NOT_APPLIED = "modifiers: %s is not applied: %s"
NOT_BUILT = "not built"
UNREAD = "its parameters cannot be read"
OTHER_RENDERER = "%s alone displaces with it, and the scene has another renderer"
MATERIAL_MAP = "it takes the map of the material's displacement"
NO_MAP = "it has no map"
VECTOR = "vector displacement"
SEVERAL = "the object has more than one displacement modifier"
NOTHING = "it moves nothing"
ON_CURVE = "the object is a curve"
ON_LIGHT = "the object is a light"
NO_MESH = "the object has no mesh"

WATER_NOTE = "its water level is not cut away"
CONTROLLER_NOTE = "parameter %d is animated: %s"


class Facts(collections.namedtuple("Facts", "index name class_name show_viewport role reason base span limits texmap "
                                            "channel relative world edge notes")):
    """What the file says of one displacement modifier that counts. index its object index, name the user's; role OWN,
    MATERIAL or MAPLESS (None when it is another renderer's or cannot be read); reason why it is not built whatever its
    map is, else None. The move is base + span x m, m in limits (low, high; None: not clamped), in file units (times the
    diagonal of the object's box / 10 when relative); texmap its map's object index; channel the mapping channel
    it reads instead of the map's (None: the map's); world whether the move is a length in the world (V-Ray's), not one
    over the node's mean scale (Corona's); edge the length in file units it subdivides to, None when it does
    not say one in the world; notes: what is left out though it is built."""
    __slots__ = ()


def is_displacement(modifier):
    return (modifier.superclass, modifier.class_id) in CLASSES


def counts(modifier):
    """Whether the renderer of a displacement modifier displaces by it: V-Ray whenever it is switched on, Corona only
    when it is on in renders too. In the viewport or not is the Displace modifier's own switch."""
    if (modifier.superclass, modifier.class_id) == VRAY:
        return modifier.enabled
    return modifier.renders


def of_stack(scene, modifiers, renderer):
    """(Facts, ...) of the displacement modifiers among modifiers that count, bottom first; renderer the ClassID of the
    scene's. Two that displace on one object were not measured: neither is built (SEVERAL)."""
    found = [read(scene, m, renderer) for m in modifiers if is_displacement(m) and counts(m)]
    if sum(f.role is not None for f in found) > 1:
        found = [f._replace(reason=SEVERAL) if f.reason is None else f for f in found]
    return tuple(found)


def read(scene, modifier, renderer):
    """The Facts of a displacement modifier."""
    kind = (modifier.superclass, modifier.class_id)
    entry = scene.entry(modifier.index)
    class_name = entry.name if entry is not None else ""
    f = Facts(modifier.index, modifier.name or class_name, class_name, modifier.enabled_in_views, None, None, 0.0, 0.0,
              None, None, None, False, kind == VRAY, None, ())
    if renderer != CLASSES[kind]:
        return f._replace(reason=OTHER_RENDERER % ("V-Ray" if kind == VRAY else "Corona"))
    block = modifier.blocks.get(SLOT_BLOCK)
    if block is None:
        return f._replace(reason=UNREAD)
    notes = []

    def heard(pid, _controller, _read, issues):
        notes.extend(CONTROLLER_NOTE % (pid, x) for x in issues)

    def number(pid, default):
        v = params.frame_zero(scene, block, pid, block.get(pid), heard)
        if v is not None and not params.finite(v):
            notes.append("parameter %d is not a number: %g used" % (pid, default))
        return float(v) if params.finite(v) else float(default)

    f = (_vray if kind == VRAY else _corona)(f, block, number)
    if f.reason is None and f.span == 0.0 and f.base == 0.0:
        f = f._replace(reason=NOTHING)
    return f._replace(notes=tuple(notes) + f.notes)


def _map(block, pid):
    v = block.get(pid)
    return v.index if isinstance(v, pblock.Reference) else None


def _vray(f, block, number):
    texmap, flat = _map(block, V_TEXMAP), number(V_TYPE, TYPE_2D) == TYPE_2D
    role = MATERIAL if number(V_OBJECT_MTL, 0) else OWN if texmap is not None else MAPLESS
    return f._replace(
        role=role, reason=_reason(role, number(V_VECTOR, 0)), base=number(V_SHIFT, 0), span=number(V_AMOUNT, 1),
        limits=None if flat else (number(V_MIN, 0), number(V_MAX, 1)), texmap=texmap,
        channel=int(number(V_CHANNEL, 1)) if flat else None, relative=bool(number(V_RELATIVE, 0)),
        notes=(WATER_NOTE,) if number(V_WATER, 0) else ())


def _corona(f, block, number):
    texmap = _map(block, C_TEXMAP)
    role = MATERIAL if number(C_SOURCE, 1) == SOURCE_MATERIAL else OWN if texmap is not None else MAPLESS
    low, size = number(C_MIN, 0), number(C_WORLD_SIZE, 0)
    in_world = number(C_OVERRIDE, 0) and number(C_SIZE_TYPE, 0) == SIZE_WORLD and size > 0
    return f._replace(role=role, reason=_reason(role), base=low, span=number(C_MAX, 1) - low, texmap=texmap,
                      edge=size if in_world else None, notes=(WATER_NOTE,) if number(C_WATER, 0) else ())


def _reason(role, vector=False):
    return {MATERIAL: MATERIAL_MAP, MAPLESS: NO_MAP}.get(role, VECTOR if vector else None)
