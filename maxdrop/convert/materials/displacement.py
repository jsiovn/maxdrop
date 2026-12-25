# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""A material's displacement slot as heights for Blender's Displacement node.

    slot(conv, m, ir, ref, vray=..., corona=...)    # called by a material's rule: ir.displacement, or a line or count
    settle(conv, ir)                                # once the map is a graph: a constant map, a file not found

The rules are measured (docs/FORMAT.md, "Displacement, measured"). With m the map's decoded value a point moves along its
normal by

    V-Ray:  the renderer's amount x the slot's multiplier x clamp(m, 0, 1), times the diagonal of the object's box / 10
            while the renderer is relative to the bounding box
    Corona: minimum + (maximum - minimum) x m, not clamped, in scene units; 3ds Max's Physical Material: amount x m

which is low + (high - low) x m in both. Each class is read for the renderers it was measured with; another pairing is
counted (ConvertStats.undisplaced), not guessed. No bpy.
"""
import dataclasses
import math

from ...reader import classids
from .. import texmaps as _texmaps
from .ir import Displacement
from .values import mean

SLOT = "displacement"  # the key of the map's graph in MaterialIR.textures
MAX_HEIGHT = 1e30  # beyond it a single-precision number of Blender's may overflow

# Why the slot of a material does not count, a key of ConvertStats.undisplaced
OTHER_RENDERER = "how the scene's renderer reads it was not measured"
SWITCHED_OFF = "V-Ray's global displacement switch is off"
NOT_OVERRIDDEN = "V-Ray's Override Max's settings is off, another result that was not decoded"

ISSUE = "%s %r: displacement: %s"
NO_HEIGHT = "its height is not a number Blender can hold: not converted"
NO_MAP = "its map converts to nothing: not converted"
NOT_FOUND = "its image file was not found (%s): not converted"
CONSTANT = "its map is one color: the whole surface moves by the same length"
BLACK = "its map is a black CoronaColor, which moves nothing in Corona: not converted"
WATER = "its water level is not cut away"
SHADER = "its map was not measured on the shader %s: not converted"
LAYER = "%s: %s's displacement not converted: the base material's alone counts"


def note(conv, m, ir, text):
    conv.issue(m.index, ISSUE % (conv._class_name(m), m.name, text), ir)


def slot(conv, m, ir, ref, vray=None, corona=None, water=False):
    """Fill ir.displacement from material m's displacement slot: ref the MapRef of its map, amount 1 (None: empty or
    switched off); vray, corona: the slot's (low, high) as that renderer reads it, a length in scene units (V-Ray's
    without the renderer's amount), None where it was not measured; water: its water level is on."""
    if ref is None:
        return
    d = conv.displacing
    now = {classids.VRAY_RENDERER: vray, classids.CORONA_RENDERER: corona}.get(d.renderer)
    why = OTHER_RENDERER if now is None else None
    if why is None and d.renderer == classids.VRAY_RENDERER:
        why = SWITCHED_OFF if not d.on else NOT_OVERRIDDEN if not d.override else None
        for x in conv.unheard_notes():
            note(conv, m, ir, x)
        now = tuple(d.amount * x for x in now)
    if why is not None:
        conv.stats.undisplaced[why][ir.source] += 1
        return
    relative = d.renderer == classids.VRAY_RENDERER and d.relative
    low, high = (x * (1.0 if relative else conv.meters) for x in now)
    if not (math.isfinite(low) and math.isfinite(high) and max(abs(low), abs(high)) < MAX_HEIGHT):
        note(conv, m, ir, NO_HEIGHT)
        return
    if low == 0.0 and high == 0.0:
        return
    ir.displacement = Displacement(ref, low, high, d.renderer == classids.VRAY_RENDERER, relative, water)


def settle(conv, m, ir):
    """What ir.displacement is, now that its map is ir.textures[SLOT] (or converted to nothing): no displacement when
    the map has none to give, a uniform one (low == high, no graph) for a constant map or equal heights. Without a
    TexmapConverter the map is not looked at."""
    if ir.displacement is not None and conv.texmaps is not None:
        _look(conv, m, ir)
    if ir.displacement is not None and ir.displacement.water:
        note(conv, m, ir, WATER)


def _look(conv, m, ir):
    d = ir.displacement
    graph = ir.textures.get(SLOT)
    root = graph.root if graph is not None else None
    constant = _value(root) if isinstance(root, _texmaps.Constant) else None
    if constant == 0.0 and conv.displacing.renderer == classids.CORONA_RENDERER and \
            conv.is_class(d.map.index, classids.SC_TEXMAP, classids.CORONA_COLOR):
        _drop(ir, None)
        note(conv, m, ir, BLACK)
    elif d.uniform:
        _drop(ir, d)
    elif root is None:
        _drop(ir, None)
        note(conv, m, ir, NO_MAP)
    elif constant is not None:
        h = d.low + (d.high - d.low) * (min(1.0, max(0.0, constant)) if d.clamp else constant)
        _drop(ir, dataclasses.replace(d, low=h, high=h) if h != 0.0 and abs(h) < MAX_HEIGHT else None)
        note(conv, m, ir, CONSTANT)
    elif conv.texmaps.textures is not None:
        lost = sorted({x.name for x in _texmaps.images(root) if x.found is None})
        if lost:
            _drop(ir, None)
            note(conv, m, ir, NOT_FOUND % ", ".join(lost))


def _value(constant):
    v = constant.value
    return mean(v) if isinstance(v, tuple) else float(v)


def _drop(ir, displacement):
    ir.displacement = displacement
    ir.textures.pop(SLOT, None)
