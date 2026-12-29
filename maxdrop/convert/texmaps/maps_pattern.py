# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The rules of the pattern maps on a UVGen (Checker, Gradient): a float pattern leaf as the mask of a Mix of the
map's sides (or, for a Gradient of three colors, through a ColorRamp), and each pattern's own evaluator, the formula
the builder draws with Math nodes."""
import dataclasses
import math

from ...reader import classids
from ..params import finite as _finite
from .ids import (
    BUMP, CHECKER,
    CK_COLOR1, CK_COLOR2, CK_MAP1, CK_MAP2, CK_ON1, CK_ON2, CK_SOFTEN, GD_COLOR1, GD_COLOR2, GD_COLOR3, GD_MAP1,
    GD_MAP2, GD_MAP3, GD_NOISE, GD_ON1, GD_ON2, GD_ON3, GD_POS, GD_TYPE, GRADIENT_ACROSS, GRADIENT_BOX, GRADIENT_LINEAR,
    GRADIENT_RADIAL, GRADIENT_SPIRAL, GRADIENT_TYPES, NORMAL,
)
from .ir import Checker, ColorRamp, Constant, Gradient, Mix, Remap
from .maps import _other_side, _own_output, _sides, WHITE
from .values import _num, _vec


BLACK = (0.0, 0.0, 0.0)
# Measured on procedurals' samples (maxdrop-o53.3.9): 2 squares per tile and axis, color 2 on the square at the placed
# origin (floor(2x) + floor(2y) even).
CHECKER_SQUARES = 2
CHECKER_SOFT_MIN = 1e-3  # a narrower soften is drawn hard: the shader's floats would not hold the ramp
CHECKER_SOFT_MAX = 100.0  # a wider one is this: a box of 100 periods is 0.5 within 1 / 400, and the nodes stay finite
# 3ds Max's defaults, as created: color 1 black, color 2 grey, color 3 white, color 2 at the middle
GRADIENT_GREY, GRADIENT_POS = (0.5, 0.5, 0.5), 0.5
GRADIENT_SPAN = 1e-3  # color2Pos at least this far from 0 and 1: a step stays a ramp the nodes draw


def _rotation(angle):
    """The 3 x 3 rotation of Euler angles (radians) in XYZ order, as Blender's Mapping node turns: Rz Ry Rx."""
    (ca, sa), (cb, sb), (cc, sc) = ((math.cos(a), math.sin(a)) for a in angle)
    return ((cc * cb, cc * sb * sa - sc * ca, cc * sb * ca + sc * sa),
            (sc * cb, sc * sb * sa + cc * ca, sc * sb * ca - cc * sa),
            (-sb, cb * sa, cb * ca))


def placed_uv(mapping, u, v):
    """The (x, y) a Mapping's offset, angles and tiling place UV (u, v) at, as the builder's uv_transform: with p its
    pivot on both axes, p + S R ((u, v) - p - offset), turned about the pivot, then tiled. About the tile's center:
    the order procedurals' FixtureCheckerTiled (U 2, V 3, W 30) and FixtureRampTiled (a Gradient Ramp on the same UVGen
    class) show, a CoronaBitmap's too, its offset taken off before the turn (maxdrop-0nh.8); a Bitmap's and a Gradient's
    are assumed to be the same (maxdrop-o53.3.12), whose offset is measured without an angle (maxdrop-em3.169). About
    the UV origin (real-world scale), S R ((u, v) - offset): measured on a Bitmap, a VRayBitmap and a CoronaBitmap, on
    a Checker without an angle (maxdrop-0nh.8). The U and V angles are not measured."""
    p, r = mapping.pivot, _rotation(mapping.angle)
    d = (u - p - mapping.offset[0], v - p - mapping.offset[1], 0.0)
    return tuple(p + mapping.tiling[i] * sum(r[i][k] * d[k] for k in range(3)) for i in range(2))


def _pingpong(a):
    """Blender's Math PINGPONG at scale 1: 0 at even a, 1 at odd, linear between (the integral of the square wave)."""
    f = (a - 1.0) / 2.0
    return abs((f - math.floor(f)) * 2.0 - 1.0)


def _square_wave(a, soften):
    """+1 on the even squares of a (floor(a) even), -1 on the odd ones; with a soften its mean from a - soften to a +
    soften, (pingpong(a + soften) - pingpong(a - soften)) / (2 soften): a box soften of a tile wide (a tile is two
    squares)."""
    if soften <= 0.0:
        return 1.0 if math.floor(a) % 2 == 0 else -1.0
    return (_pingpong(a + soften) - _pingpong(a - soften)) / (2.0 * soften)


def checker_value(checker, u, v):
    """The pattern of a Checker leaf at UV (u, v), 0.0 on color 1's squares and 1.0 on color 2's: 0.5 + 0.5 Sx Sy, S
    each axis's square wave on the squares (2 x, 2 y of placed_uv) through a box filter soften of a tile wide, the
    filter of the product of the axes. Measured: color 2 on the square at the origin, soften 0.3 at tiling 1
    (FixtureCheckerSoft within 0.004 / 255 on the stored values); not measured: another soften (past 0.5 the ramps of
    two edges meet) and a soften at another tiling (drawn soften of a placed tile)."""
    x, y = placed_uv(checker.mapping, u, v)
    s = checker.soften
    return min(1.0, max(0.0, 0.5 + 0.5 * _square_wave(CHECKER_SQUARES * x, s) * _square_wave(CHECKER_SQUARES * y, s)))


def checker_soft(m):
    """Whether Checker map m blends across its edges (its soften is drawn): then it mixes the stored values in a
    gamma-off scene, as the MASK_MIXES do (FixtureCheckerSoft)."""
    return _num(m, CK_SOFTEN, 0.0) >= CHECKER_SOFT_MIN


def gradient_value(gradient, u, v):
    """The pattern x of a Gradient leaf at UV (u, v), on the placed UV wrapped to the tile: y (linear), or twice the
    distance from (0.5, 0.5) (radial, past 1 toward the corners), as the builder's nodes give it. Measured on the
    procedurals fixture's samples (tiling 1): color 3 at x = 0, color 2 at color2Pos, color 1 at x = 1. The UV turns
    before it tiles, as every UVGen's (placed_uv), and repeats per tile (fract): measured on gradients' tiled linear
    and radial Gradients (maxdrop-em3.169; a mirror or a clamp does not fit the linear one). A Gradient Ramp's
    positions, measured on procedurals' and procedurals_more's samples (maxdrop-0nh.6): x (across), 2 max(|x - 0.5|,
    |y - 0.5|) (box), fract(atan2(y - 0.5, x - 0.5) / 2 pi - 0.25) (spiral), and the radial one."""
    x, y = (c - math.floor(c) for c in placed_uv(gradient.mapping, u, v))
    if gradient.kind == GRADIENT_RADIAL:
        return 2.0 * math.hypot(x - 0.5, y - 0.5)
    if gradient.kind == GRADIENT_BOX:
        return 2.0 * max(abs(x - 0.5), abs(y - 0.5))
    if gradient.kind == GRADIENT_SPIRAL:
        turn = math.atan2(y - 0.5, x - 0.5) / math.tau - 0.25
        return turn - math.floor(turn)
    return x if gradient.kind == GRADIENT_ACROSS else y


def _pattern_mapping(conv, m, walk, cls):
    """A pattern map's UVGen as a Mapping (a Bitmap's rules); what the pattern cannot draw is an issue: tile off and
    mirror (the pattern repeats), map channel 0 (UV channel 1), environment, planar XYZ and, on another pattern than
    the Checker, real-world scale (measured on no other)."""
    uv = next((p for _s, p in sorted(m.parts.items()) if p.superclass == classids.SC_UVGEN), None)
    mapping = conv._mapping(uv, m, by_size=m.class_id == CHECKER)
    conv._placement_issues(m, walk, cls, mapping)
    if not all(mapping.tile) or any(mapping.mirror):
        conv._issue(walk, m.index, "%s %r: tile off or mirror not converted: the pattern repeats" % (cls, m.name))
        mapping = dataclasses.replace(mapping, tile=(True, True), mirror=(False, False))
    if mapping.channel == 0:
        conv._issue(walk, m.index, "%s %r: map channel 0 (vertex color) not imported: drawn on UV channel 1"
                    % (cls, m.name))
        mapping = dataclasses.replace(mapping, channel=1)
    return mapping


def _checker(conv, m, kind, walk, depth, chain):
    """0 soften, 1 / 2 color1 / 2, 3 / 4 map1 / 2, 5 / 6 their switches, 7 coords: Mix(side 1, side 2) by the Checker
    leaf (side k: map k when used, else color k), soften drawn (below CHECKER_SOFT_MIN: 0, at most CHECKER_SOFT_MAX).
    Exact: a hard mask is 0 or 1, so the sides stay in the input's kind also with the gamma off (decoding before or
    after picking one side is the same); a soft one blends the stored values there (checker_soft: the converter's
    STORED under a Decode). In a bump input with black and white sides the Bump of the pattern itself, with other
    sides the Mix of their heights (as a Mix's); in a normal map's normal slot nothing (an issue). A used map that
    converts to nothing: the other side's map (a peel)."""
    if kind == NORMAL:
        conv._issue(walk, m.index, "Checker %r: a pattern in a normal map's normal slot not converted" % (m.name,))
        return None
    soften = min(_num(m, CK_SOFTEN, 0.0), CHECKER_SOFT_MAX) if checker_soft(m) else 0.0
    pattern = Checker(_pattern_mapping(conv, m, walk, "Checker"), soften)
    ids = ((CK_MAP1, CK_ON1), (CK_MAP2, CK_ON2))
    if (kind == BUMP and all(conv._on(m, pid, on) is None for pid, on in ids)
            and _vec(m, CK_COLOR1, BLACK) == BLACK and _vec(m, CK_COLOR2, WHITE) == WHITE):
        return pattern  # black to white: the height is the pattern itself (the Mix of 0 and 1 by it)
    (a, b), lost = _sides(conv, m, ids, kind, walk, depth, chain)
    if any(lost):
        return _other_side(conv, m, (a, b), walk)
    a = a or conv._constant(m, CK_COLOR1, kind, BLACK)
    b = b or conv._constant(m, CK_COLOR2, kind, WHITE)
    return Mix(a, b, 0.0, pattern)


def _gradient_pos(conv, m, walk):
    """color2Pos, within GRADIENT_SPAN of the ends at most (a step stays a ramp the nodes draw); not finite: 0.5, a
    line."""
    raw = m.param(GD_POS, 0)
    if raw is not None and not _finite(raw):
        conv._issue(walk, m.index, "Gradient %r: color 2 position %r not converted: %g" % (m.name, raw, GRADIENT_POS))
    return min(1.0 - GRADIENT_SPAN, max(GRADIENT_SPAN, _num(m, GD_POS, GRADIENT_POS)))


def _gradient(conv, m, kind, walk, depth, chain):
    """0 to 2 color1 to 3, 3 to 5 map1 to 3, 6 to 8 their switches, 9 color2Pos, 10 gradientType, 11 noiseAmount: a
    Gradient leaf x (linear or radial, on its UVGen's placement) with side 3 at 0, side 2 at color2Pos and side 1 at
    1, linear between on the values the graph's kind holds (stored with the gamma off: MASK_MIXES; the samples
    interpolate the stored values). Three constant sides: a ColorRamp; else Mix(Mix(side 3, side 2) by x from 0 to
    color2Pos, side 1) by x from color2Pos to 1 (Remaps, flat past their ends); side k map k when used, else color
    k, under its Output part. Exact (measured with the gamma off; with it on, on the linear colors, which are the
    stored swatches 3ds Max interpolates: gradients_gamma), not counted. Noise is not converted, another type is
    drawn linear (lines); in a normal map's normal slot nothing (an issue). A used map that converts to nothing: the
    first other side's map (a peel)."""
    if kind == NORMAL:
        conv._issue(walk, m.index, "Gradient %r: a pattern in a normal map's normal slot not converted" % (m.name,))
        return None
    noise = _num(m, GD_NOISE, 0.0)
    if noise != 0.0:
        conv._issue(walk, m.index, "Gradient %r: noise amount %g not converted" % (m.name, noise))
    gtype = m.param(GD_TYPE, 0)
    gkind = GRADIENT_TYPES.get(gtype) if isinstance(gtype, int) and not isinstance(gtype, bool) else None
    if gkind is None:
        if gtype is not None:
            conv._issue(walk, m.index, "Gradient %r: type %r drawn as linear" % (m.name, gtype))
        gkind = GRADIENT_LINEAR
    pos = _gradient_pos(conv, m, walk)
    pattern = Gradient(_pattern_mapping(conv, m, walk, "Gradient"), gkind)
    ids = ((GD_MAP3, GD_ON3), (GD_MAP2, GD_ON2), (GD_MAP1, GD_ON1))  # from x = 0 up
    sides, lost = _sides(conv, m, ids, kind, walk, depth, chain)
    if any(lost):
        return _other_side(conv, m, sides, walk)
    bottom, middle, top = (n or conv._constant(m, pid, kind, default) for n, (pid, default) in
                           zip(sides, ((GD_COLOR3, WHITE), (GD_COLOR2, GRADIENT_GREY), (GD_COLOR1, BLACK))))
    if all(isinstance(n, Constant) for n in (bottom, middle, top)):
        node = ColorRamp(pattern, ((0.0, bottom.value), (pos, middle.value), (1.0, top.value)))
    else:
        lower = Mix(bottom, middle, 0.0, Remap(pattern, ((0.0, 0.0), (pos, 1.0))))
        node = Mix(lower, top, 0.0, Remap(pattern, ((pos, 0.0), (1.0, 1.0))))
    return _own_output(conv, m, node)
