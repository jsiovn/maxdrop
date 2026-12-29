# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The rule of VRayDirt: its two sides mixed by an Occlusion leaf (docs/FORMAT.md; measured by maxdrop-0nh.7)."""
from ..params import finite as _finite
from .ids import (
    BUMP, BUMP_RGB, DATA, DIRT_AMBIENT, DIRT_INNER, NORMAL, VD_DISTRIBUTION, VD_FALLOFF, VD_MODE, VD_OCCLUDED,
    VD_OCCLUDED_AMOUNT, VD_OCCLUDED_MAP, VD_OCCLUDED_ON, VD_RADIUS, VD_RADIUS_AMOUNT, VD_RADIUS_MAP, VD_RADIUS_ON,
    VD_SAME_OBJECT, VD_UNOCCLUDED, VD_UNOCCLUDED_AMOUNT, VD_UNOCCLUDED_MAP, VD_UNOCCLUDED_ON,
)
from .ir import Constant, Mix, Multiply, Occlusion
from .maps import _own_output, _sides, _vray_dirt, _weighed
from .values import _constant_value, _flag, _num


# (id, name in an issue, how many numbers it is) of the parameters the drawn occlusion rests on
DIRT_PARAMS = ((VD_RADIUS, "radius", 1), (VD_DISTRIBUTION, "distribution", 1), (VD_FALLOFF, "falloff", 1),
               (VD_MODE, "mode", 1), (VD_OCCLUDED, "occluded color", 3), (VD_UNOCCLUDED, "unoccluded color", 3),
               (VD_OCCLUDED_AMOUNT, "occluded map amount", 1), (VD_UNOCCLUDED_AMOUNT, "unoccluded map amount", 1),
               (VD_RADIUS_AMOUNT, "radius map amount", 1))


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
    is no number; without one: a normal, bump or displacement input (not measured, and no occlusion is known there), a
    map without a radius (none V-Ray saves), a side whose map converts to nothing (_sub's line)."""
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
    nodes, lost = _sides(conv, m, ((VD_UNOCCLUDED_MAP, VD_UNOCCLUDED_ON), (VD_OCCLUDED_MAP, VD_OCCLUDED_ON)), kind,
                         walk, depth, chain)
    if any(lost):
        return peel()
    radius = _num(m, VD_RADIUS, 0.0) * conv.meters * dirt_reach(falloff)
    distance = _dirt_distance(conv, m, radius, walk, depth, chain)
    if isinstance(distance, Constant) and not distance.value > 0.0:
        return peel("radius %g" % (distance.value / conv.meters))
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
