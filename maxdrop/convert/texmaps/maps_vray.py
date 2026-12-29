# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The rules of VRayDirt (its two sides mixed by an Occlusion leaf), VRayCompTex (two maps by an operator) and VRayEdgesTex
(a Bevel leaf in a bump slot), as docs/FORMAT.md has them (measured by maxdrop-0nh.7)."""
from ...reader import classids, pblock
from ...reader.chunks import ChunkError
from ...reader.classids import ClassId
from .. import params
from ..params import finite as _finite
from .ids import (
    BLEND_ADD, BUMP, BUMP_RGB, COLOR, COMP_OPS, COMP_OVER, COMP_OVER_PREMULTIPLIED, CT_A, CT_B, CT_MULTIPLIER, CT_OPERATOR,
    DATA, DIRT_AMBIENT, DIRT_INNER, NORMAL, STORED, VC_ALPHA, VD_DISTRIBUTION, VD_FALLOFF, VD_MODE, VD_OCCLUDED,
    VD_OCCLUDED_AMOUNT, VD_OCCLUDED_MAP, VD_OCCLUDED_ON, VD_RADIUS, VD_RADIUS_AMOUNT, VD_RADIUS_MAP, VD_RADIUS_ON,
    VD_SAME_OBJECT, VD_UNOCCLUDED, VD_UNOCCLUDED_AMOUNT, VD_UNOCCLUDED_MAP, VD_UNOCCLUDED_ON, VE_BLOCK, VE_MAP, VE_MAP_ON,
    VE_MODE, VE_RAYTRACED, VE_SAME_OBJECT, VE_THICKNESS,
)
from .ir import Bevel, Blend, Constant, Image, ImageAlpha, Mix, Multiply, Occlusion
from .maps import _other_side, _own_output, _sides, _vray_dirt, _weighed, _wrapper_input
from .maps_color import _vray_color
from .values import _constant_value, _flag, _num, blend_value


# (id, name in an issue, how many numbers it is) of the parameters the drawn occlusion rests on
DIRT_PARAMS = ((VD_RADIUS, "radius", 1), (VD_DISTRIBUTION, "distribution", 1), (VD_FALLOFF, "falloff", 1),
               (VD_MODE, "mode", 1), (VD_OCCLUDED, "occluded color", 3), (VD_UNOCCLUDED, "unoccluded color", 3),
               (VD_OCCLUDED_AMOUNT, "occluded map amount", 1), (VD_UNOCCLUDED_AMOUNT, "unoccluded map amount", 1),
               (VD_RADIUS_AMOUNT, "radius map amount", 1))
# (id, name in an issue, the one value measured, which V-Ray creates the map with) of what a VRayEdgesTex rounds by
EDGES_PARAMS = ((VE_MODE, "rounded corners mode", 0), (VE_RAYTRACED, "rounded corners raytraced", 1),
                (VE_SAME_OBJECT, "rounded corners of the same object only", 1))


def dirt_reach(falloff):
    """The share of the radius a hard end stands at for a falloff n. V-Ray weighs what a direction meets at the distance t
    by (1 - t / radius)^n. At the distance x from a wall a direction meets it at t = x / s, s its sine toward the wall,
    so the occlusion summed over x is radius x the mean of s x 1 / (n + 1): a hard end at that share of the radius
    keeps the sum (docs/FORMAT.md has how far the curves are off)."""
    return 1.0 / (1.0 + falloff)


def _unread(m, pid, size):
    """Whether parameter pid is stored but is not that many finite numbers."""
    v = m.param(pid, 0)
    if v is None:
        return False
    return not _finite(v) if size == 1 else not (isinstance(v, tuple) and len(v) >= size
                                                 and all(_finite(c) for c in v[:size]))


def _dirt_distance(conv, m, distance, walk, depth, chain):
    """The node of an Occlusion's distance: distance (meters) x (1 + amount x (the mean of the radius' map - 1)), a map
    that is one color folded; the map's image missing on disk leaves distance (the builder's Mix). A map that converts
    to nothing: distance alone, approximated, counted (_sub's line)."""
    node = conv._sub(m, VD_RADIUS_MAP, VD_RADIUS_ON, DATA, walk, depth, chain)
    if node is None:
        if conv._on(m, VD_RADIUS_MAP, VD_RADIUS_ON) is not None:
            walk.approximated = True
            conv._count(conv.stats.approximated, m)
        return Constant(distance)
    amount = min(1.0, max(0.0, _num(m, VD_RADIUS_AMOUNT, 100.0) / 100.0))
    value = _constant_value(node)
    if value is not None:
        return Constant(distance * (1.0 + amount * (sum(value) / 3.0 - 1.0)))
    return Mix(Constant(distance), Multiply(node, Constant(distance)), amount)


def _dirt(conv, m, kind, walk, depth, chain):
    """Mix(unoccluded side, occluded side) by an Occlusion within the radius, a side lerp(color, map, map amount), under
    its Output part; exact for distribution 1 and falloff 0 (Blender's node is cosine weighted and ends hard), else a
    line, approximated, counted: another distribution is drawn as 1, a falloff as a hard end at dirt_reach. Mode 4 looks
    into the object, "consider same object only" at its own surface. Peeled to its unoccluded side (_vray_dirt), with a
    line: modes 1 to 3 (occlusion of reflections), a radius that is not above 0, a falloff below 0, a parameter that
    is no number; without one: a normal, bump or displacement input and the World's map (not measured, and no occlusion is
    known there: TexmapConverter.convert's shaded; a normal map in a color input by its kind), a map without a radius
    (none V-Ray saves), a side whose map converts to nothing (_sub's line)."""
    def line(text):
        conv._issue(walk, m.index, "VRayDirt %r: %s" % (m.name, text))

    def peel(why=None):
        if why is not None:
            line("%s: drawn as its unoccluded side" % why)
        return _vray_dirt(conv, m, kind, walk, depth, chain)

    if kind in (NORMAL, BUMP, BUMP_RGB) or not conv.shaded or m.param(VD_RADIUS, 0) is None:
        return peel()
    bad = next(((pid, name) for pid, name, size in DIRT_PARAMS if _unread(m, pid, size)), None)
    if bad is not None:
        return peel("%s %r not read" % (bad[1], m.param(bad[0], 0)))
    mode, falloff, distribution = _num(m, VD_MODE, DIRT_AMBIENT), _num(m, VD_FALLOFF, 0.0), _num(m, VD_DISTRIBUTION, 1.0)
    if mode not in (DIRT_AMBIENT, DIRT_INNER):
        return peel("mode %g not converted" % mode)
    if falloff < 0.0:
        return peel("falloff %g not converted" % falloff)
    radius = _num(m, VD_RADIUS, 0.0)
    if not radius > 0.0:
        return peel("radius %g" % radius)
    nodes, lost = _sides(conv, m, ((VD_UNOCCLUDED_MAP, VD_UNOCCLUDED_ON), (VD_OCCLUDED_MAP, VD_OCCLUDED_ON)), kind,
                         walk, depth, chain)
    if any(lost):
        return peel()
    distance = _dirt_distance(conv, m, radius * conv.meters * dirt_reach(falloff), walk, depth, chain)
    if isinstance(distance, Constant) and not distance.value > 0.0:
        return peel("a radius of 0 by its map")
    if distribution != 1.0:
        line("distribution %g drawn as 1" % distribution)
    if falloff != 0.0:
        line("falloff %g drawn as a hard end" % falloff)
    if distribution != 1.0 or falloff != 0.0:
        walk.approximated = True
        conv._count(conv.stats.approximated, m)
    sides = [_weighed(conv._constant(m, color, kind, default), node, _num(m, amount, 100.0))
             for node, color, amount, default in zip(nodes, (VD_UNOCCLUDED, VD_OCCLUDED),
                                                     (VD_UNOCCLUDED_AMOUNT, VD_OCCLUDED_AMOUNT),
                                                     ((1.0, 1.0, 1.0), (0.0, 0.0, 0.0)))]
    occlusion = Occlusion(distance, mode == DIRT_INNER, _flag(m, VD_SAME_OBJECT, False))
    return _own_output(conv, m, Mix(sides[0], sides[1], 0.0, occlusion))


def _joined(op, a, b):
    """a op b as a Blend, two constants folded."""
    va, vb = _constant_value(a), _constant_value(b)
    return Blend(op, a, b) if va is None or vb is None else Constant(blend_value(op, va, vb))


def _lerped(a, b, weight):
    """a moved to b by weight, a number or an Image's alpha (without its file: a), constants folded."""
    if not isinstance(weight, float):
        return Mix(a, b, 0.0, weight)
    if weight in (0.0, 1.0):
        return b if weight else a
    out = Mix(a, b, weight)
    value = _constant_value(out)
    return out if value is None else Constant(value)


def _map(conv, i):
    """(the map object i, its ClassId), (None, None) when it is no readable map."""
    try:
        m = conv.graph.get(i) if conv.graph.superclass(i) == classids.SC_TEXMAP else None
    except ChunkError:
        m = None
    return (m, ClassId(*m.class_id)) if m is not None else (None, None)


def _comp_alpha(source, cls, node, note):
    """The alpha of a VRayCompTex's source B, a map of that class and node: a VRayColor's number, held within 0..1; a
    Bitmap's or VRayBitmap's image as its alpha (how V-Ray takes it here is not measured); else 1, an opaque map's."""
    if cls == classids.VRAY_COLOR:
        alpha = float(_num(source, VC_ALPHA, 1.0))
        held = min(1.0, max(0.0, alpha))
        if held != alpha:
            note("the alpha %g of source B drawn as %g" % (alpha, held))
        return held
    if isinstance(node, Image) and cls in (classids.BITMAP_TEX, classids.VRAY_BITMAP):
        note("source B over A by its image's alpha (not measured)")
        return ImageAlpha(node)
    return 1.0


def _comp_tex(conv, m, kind, walk, depth, chain):
    """A op B per channel on the values V-Ray holds, nothing clamped (COMP_OPS; a divisor of 0 leaves A, as Blender
    divides: not measured), or B over A by B's alpha (_comp_alpha), then A moved to that by the multiplier (not stored: 1).
    The map's own alpha is not converted. V-Ray shows the material's color through where it is below 1, so operators 1
    and 2, whose alpha is 0 for opaque sources, are approximated, counted and have a line at the root of a slot. In a
    float input the mean comes after the operation (_wrapper_input). Peeled to its first image, with a line: the World's
    map (a color input where no surface is: TexmapConverter.convert's shaded), another operator, a source that is not
    set, a scene that renders with Corona (none measured); a normal map's normal slot without one. A source that
    converts to nothing: the other one (_other_side)."""
    def note(text, approximated=True):
        conv._issue(walk, m.index, "VRayCompTex %r: %s" % (m.name, text))
        if approximated:
            walk.approximated = True
            conv._count(conv.stats.approximated, m)

    if kind == NORMAL:
        return conv._peel_to_image(m, kind, walk, depth, chain, "no bitmap below")
    op = m.param(CT_OPERATOR, 0)
    unset = next((name for pid, name in ((CT_A, "A"), (CT_B, "B")) if conv._on(m, pid, None) is None), None)
    why = "not converted in the World" if kind in (COLOR, STORED) and not conv.shaded else \
        "not converted in a scene that renders with Corona" if conv.corona else \
        "operator %r not converted" % (op,) if op not in COMP_OPS and op not in (COMP_OVER, COMP_OVER_PREMULTIPLIED) \
        else "source %s not set" % unset if unset is not None else None
    if why is not None:
        image = conv._peel_to_image(m, kind, walk, depth, chain, why)
        if image is not None:
            note(why, False)
        return image
    inner, known = _wrapper_input(conv, kind), {}
    source, cls = _map(conv, conv._on(m, CT_B, None))  # not _get: a B met through a cycle is no other map
    if op not in COMP_OPS and cls == classids.VRAY_COLOR:
        known[CT_B] = _vray_color(conv, source, inner, walk, depth, chain, alpha_used=True)
    (a, b), lost = _sides(conv, m, ((CT_A, None), (CT_B, None)), inner, walk, depth, chain, known)
    if _unread(m, CT_MULTIPLIER, 1):
        note("multiplier %r not read: 1" % (m.param(CT_MULTIPLIER, 0),))
    stored = float(_num(m, CT_MULTIPLIER, 1.0))
    multiplier = min(1.0, max(0.0, stored))
    if multiplier != stored:
        note("multiplier %g drawn as %g" % (stored, multiplier))
    if multiplier == 0.0:
        return a
    if any(lost):
        return _other_side(conv, m, (a, b), walk)
    if len(chain) == 1 and op in (1, 2):
        note("operator %d: the material's color below it not converted" % op)
    if op in COMP_OPS:
        result = _joined(COMP_OPS[op], a, b)
    else:
        alpha = _comp_alpha(source, cls, b, note)
        result = _lerped(a, b if op == COMP_OVER or alpha == 1.0 else Constant((0.0, 0.0, 0.0)), alpha)
        if op == COMP_OVER_PREMULTIPLIED and alpha != 1.0:
            result = _joined(BLEND_ADD, result, b)
    return _lerped(a, result, multiplier)


def _edges(conv, m, kind, walk, depth, chain):
    """A Bevel by the thickness in meters at the root of a bump input, approximated, counted, a line: Blender's node, in
    Cycles only. The width type, the pixel width and the color change nothing there. A map on the thickness and a value of
    EDGES_PARAMS that is not the one measured: a line, the Bevel by the thickness all the same. Peeled as a class without a
    rule is in every other input (a color slot draws lines) and below another map, in a scene that renders with Corona
    (not measured) and with a thickness that is not above 0."""
    def line(text):
        conv._issue(walk, m.index, "VRayEdgesTex %r: %s" % (m.name, text))

    radius = params.num(m, VE_THICKNESS, VE_BLOCK, 0.0) * conv.meters
    if kind != BUMP or len(chain) != 1 or conv.corona or not radius > 0.0:
        return conv._peel_to_image(m, kind, walk, depth, chain, "no bitmap below")
    line("rounded edges drawn with a Bevel node (Cycles only)")
    above = m.param(VE_MAP, VE_BLOCK)
    if isinstance(above, pblock.Reference) and above.index is not None and params.flag(m, VE_MAP_ON, VE_BLOCK, True):
        line("the map on its thickness not converted")
    for pid, name, measured in EDGES_PARAMS:
        value = params.num(m, pid, VE_BLOCK, measured)
        if value != measured:
            line("%s %g not measured: drawn as %g" % (name, value, measured))
    walk.approximated = True
    conv._count(conv.stats.approximated, m)
    return Bevel(radius)
