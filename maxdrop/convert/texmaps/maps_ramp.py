# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The rule of the Gradient Ramp map: the position along the ramp, a float (a Gradient leaf on the map's UVGen, or the
facing ratio), its interpolations as a curve of that position, and its flags as the stops of a ColorRamp, or as a chain
of Mixes when a flag holds a map. The flags come from the reader's gradient_ramp, the type and the noise from the map's
old ParamBlock (docs/FORMAT.md; measured by maxdrop-0nh.6)."""
import collections
import math

from .ids import (
    ChunkError, EASE_IN, EASE_IN_OUT, EASE_OUT, MAX_CURVE_SAMPLES, NORMAL, RAMP_CUSTOM, RAMP_NORMAL, RAMP_SOLID,
    RAMP_STRAIGHT, RAMP_TYPES, RP_NOISE, RP_TYPE,
)
from .ir import ColorRamp, Constant, Facing, Gradient, Invert, Mix, Remap
from .maps import _own_output
from .maps_pattern import _pattern_mapping, GRADIENT_SPAN


RAMP_MAX_FLAGS = 32  # the most elements Blender's Color Ramp takes (4.2 to 5.2)
# An eased segment as a polyline: its steps, and the power that crowds them toward its start, where the weight's slope
# is not finite (Ease Out) or changes fastest (Ease In). Within 0.8 / 255 of the weight; Blender bakes a Float Curve
# into 256 entries over the ramp anyway, so a short segment gets fewer: at most RAMP_FINEST over the whole ramp, which
# keeps the curve of RAMP_MAX_FLAGS flags within MAX_CURVE_SAMPLES points
RAMP_STEPS = {EASE_IN: (12, 1.5), EASE_IN_OUT: (18, 1.0), EASE_OUT: (12, 3.0)}
RAMP_FINEST = MAX_CURVE_SAMPLES - 2 * RAMP_MAX_FLAGS
_EASE_IN_POWER, _EASE_OUT_POWER = math.log(0.35) / math.log(0.5), math.log(0.65) / math.log(0.5)

_Flag = collections.namedtuple("_Flag", "position color map code")  # code: the interpolation to the next flag


def ramp_weight(code, t):
    """How much of the next flag's color shows a fraction t of the way to it, by the flag's own interpolation code.
    Measured: within 0.0042 / 255 on the fixture's lines (docs/FORMAT.md)."""
    if code == EASE_IN:
        return t ** _EASE_IN_POWER
    if code == EASE_OUT:
        return t ** _EASE_OUT_POWER
    if code == EASE_IN_OUT:  # the uniform Catmull-Rom spline through 0, 0.4, 0.6 and 1
        if t > 2.0 / 3.0:
            return 1.0 - ramp_weight(code, 1.0 - t)
        return ((-8.1 * t + 4.5) * t + 0.6) * t if t <= 1.0 / 3.0 else (5.4 * (t - 0.5) ** 2 + 0.45) * (t - 0.5) + 0.5
    return 0.0 if code == RAMP_SOLID else t


def _segment(flag, end):
    """The (position, weight) points of the way from flag to the next one, at position end: a solid one steps within
    GRADIENT_SPAN before it."""
    start, width = flag.position, end - flag.position
    if flag.code == RAMP_SOLID:
        return ((start, 0.0), (end - min(GRADIENT_SPAN, width / 2.0), 0.0), (end, 1.0))
    steps, power = RAMP_STEPS.get(flag.code, (1, 1.0))
    steps = max(1, min(steps, int(width * RAMP_FINEST)))
    ts = [(k / steps) ** power for k in range(steps)]
    return tuple((start + width * t, ramp_weight(flag.code, t)) for t in ts) + ((end, 1.0),)


def _ramp_flags(ramp):
    """The flags by position, each with the interpolation in force (at the last position none is), one of several that
    are the same; None when two at one position differ: which of them 3ds Max takes first is not measured."""
    flags, last = [], max(f.position for f in ramp.flags)
    for f in sorted(ramp.flags, key=lambda f: f.position):
        code = f.interpolation if ramp.interpolation == RAMP_CUSTOM else ramp.interpolation - 1
        if f.position == last:
            code = RAMP_STRAIGHT
        flag = _Flag(f.position, f.color, f.map, code)
        if flags and flags[-1].position == flag.position:
            if flags[-1] != flag:
                return None
            continue
        flags.append(flag)
    return flags


def _ramp_side(conv, m, flag, kind, walk, depth, chain):
    """What a flag shows: its map, else its color; also its color, a line and an approximation, for a map that converts
    to nothing."""
    node = conv._node(flag.map, kind, walk, depth, chain)
    if node is None and flag.map is not None:
        conv._lost(m, flag.map, walk)
        walk.approximated = True
        conv._count(conv.stats.approximated, m)
    return node or conv._swatch(flag.color, kind)


def _gradient_ramp(conv, m, kind, walk, depth, chain):
    """The old ParamBlock's 0 gradient type, 1 noise amount; the flags by position, held past the first and the last:
    a ColorRamp of their colors on the position, through a Remap that bends it where a segment is not straight; with a
    map on a flag Mix(Mix(side 1, side 2), side 3) ... by a Remap of the position each. On the values the graph's kind
    holds (stored with the gamma off: MASK_MIXES, as the samples), under its Output part. Exact, not counted (measured
    with the gamma off; with it on as a Gradient is measured). Noise is not converted: a line, approximated, counted. In
    a normal map's normal slot nothing (an issue). Left to the first image below (a peel), with a line: a type other
    than RAMP_TYPES, a ramp the reader refuses, more flags than RAMP_MAX_FLAGS, two different ones at one position."""
    def line(text):
        conv._issue(walk, m.index, "Gradient Ramp %r: %s" % (m.name, text))

    def peel(why):
        line(why)
        return conv._peel_to_image(m, kind, walk, depth, chain, "no bitmap below")

    if kind == NORMAL:
        line("a pattern in a normal map's normal slot not converted")
        return None
    rtype = conv._old(m, RP_TYPE, None, m, "Gradient Ramp")
    if rtype not in RAMP_TYPES:
        return peel("type %s not converted" % ("%g" % rtype if rtype is not None else None))
    try:
        ramp = conv.graph.ramp(m.index)
    except ChunkError as e:
        return peel(str(e))
    flags = _ramp_flags(ramp)
    if flags is None:
        return peel("two different flags at one position not converted")
    if len(flags) > RAMP_MAX_FLAGS:
        return peel("%d flags not converted: a Color Ramp holds %d" % (len(flags), RAMP_MAX_FLAGS))
    for issue in ramp.issues:
        conv._heard(m.index, "Gradient Ramp %r: %s" % (m.name, issue))
    noise = conv._old(m, RP_NOISE, 0.0, m, "Gradient Ramp")
    if noise != 0.0:
        line("noise amount %g not converted" % noise)
        walk.approximated = True
        conv._count(conv.stats.approximated, m)
    if RAMP_TYPES[rtype] == RAMP_NORMAL:
        position = Invert(Facing())  # no UV: what the map's coords say has no part in it
    else:
        position = Gradient(_pattern_mapping(conv, m, walk, "Gradient Ramp"), RAMP_TYPES[rtype])
    sides = [_ramp_side(conv, m, f, kind, walk, depth, chain) for f in flags]
    ways = [_segment(f, after.position) for f, after in zip(flags, flags[1:])]
    if len(flags) > 1 and all(isinstance(side, Constant) for side in sides):
        if any(f.code != RAMP_STRAIGHT for f in flags):
            bent = [(x, f.position + (after.position - f.position) * w)
                    for f, after, way in zip(flags, flags[1:], ways) for x, w in way[:-1]]
            position = Remap(position, (*bent, (flags[-1].position,) * 2))
        node = ColorRamp(position, tuple((f.position, side.value) for f, side in zip(flags, sides)))
    else:
        node = sides[0]
        for side, way in zip(sides[1:], ways):
            node = Mix(node, side, 0.0, Remap(position, way))
    return _own_output(conv, m, node)
