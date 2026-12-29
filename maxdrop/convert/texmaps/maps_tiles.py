# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The rule of the Tiles map: a float pattern leaf (0 on a tile, 1 on the mortar) as the mask of a Mix of the tiles'
side and the mortar's color, 3ds Max's formula of the layout, and the Brick Texture that draws it. Tiles keeps its
parameters in an old ParamBlock, not a ParamBlock2 (docs/FORMAT.md; measured by maxdrop-0nh.6)."""
import collections
import math

from .ids import (
    NORMAL, TILES_FLAWS, TL_COLOR_VARIANCE, TL_COUNT_U, TL_COUNT_V, TL_FADE, TL_GAP_U, TL_GAP_V, TL_MORTAR,
    TL_MORTAR_MAP, TL_SHIFT, TL_TILE, TL_TILE_MAP,
)
from .ir import Mix, Tiles, TileTint
from .maps_pattern import _pattern_mapping, placed_uv


TILES_COUNT_MAX = 1e5  # tiles across a UV tile drawn at most: the shader's floats would not hold a finer pattern
TILES_SPAN = 100.0  # the largest Brick Width and Row Height, and how far an axis without a mortar is stretched
TILES_THIN = 1e-4  # a gap u this small beside gap v is drawn as none
# The tint's half range per unit of Fade_Variance: the 16 factors of FixtureTilesVariance (fade 0.4) lie within 0.833 to
# 1.177. One fade is measured: that the range grows with it is assumed.
TILES_FADE = 0.443

TilesBrick = collections.namedtuple("TilesBrick", "scale width height mortar offset")


def _periods(count, gap):
    """Per axis the distance from one joint to the next, UV units: 1 / (count + gap)."""
    return tuple(1.0 / (n + h) for n, h in zip(count, gap))


def _in_joint(a, period, half):
    """Whether a lies within half of a joint; the joints are at every multiple of period."""
    a = (a / period - math.floor(a / period)) * period
    return min(a, period - a) < half


def tiles_value(tiles, u, v):
    """The pattern of a Tiles leaf at UV (u, v), 0.0 on a tile and 1.0 on the mortar, on the placed UV wrapped to the
    tile (the pattern starts again in each): courses run along u from v = 0, every odd one moved by 0.5 - shift of a
    period, the mortar gap wide on either side of a joint. Measured: the samples of procedurals_more's Tiles, every
    one on its side (docs/FORMAT.md)."""
    x, y = (c - math.floor(c) for c in placed_uv(tiles.mapping, u, v))
    (pu, pv), (hu, hv) = _periods(tiles.count, tiles.gap), tiles.gap
    if math.floor(y / pv) % 2:
        x -= (0.5 - tiles.shift) * pu
    return 1.0 if _in_joint(x, pu, hu) or _in_joint(y, pv, hv) else 0.0


def tiles_brick(tiles):
    """The Brick Texture that draws a Tiles leaf on the placed UV's fraction (docs/FORMAT.md's table): scale, what (u,
    v) is multiplied by so that the one Mortar Size (half a joint, as the leaf's gap) fits both axes; Brick Width and
    Row Height, cut at TILES_SPAN; Mortar Size; Offset. v then goes up by the Row Height: Blender moves its even rows.
    An axis without a mortar (or, along u, with one TILES_THIN of the other's) is stretched until the other's is a
    hairline on it, but u to less than half a Brick Width: past that a cut one would bring joints of its own."""
    (hu, hv), (pu, pv) = tiles.gap, _periods(tiles.count, tiles.gap)
    if hu <= hv * TILES_THIN:
        su, sv, mortar = TILES_SPAN / min(pu, 2.5), 1.0, hv
    else:
        su, sv, mortar = 1.0, min(hu / hv if hv > 0.0 else math.inf, TILES_SPAN / min(pv, 1.0)), hu
    width, moved = min(su * pu, TILES_SPAN), tiles.shift - 0.5
    # a width cut short: the moved courses' joint keeps its place, or half a width away none is on the UV tile
    joint = (moved - round(moved)) * su * pu
    offset = joint / width if abs(joint) <= width / 2.0 else 0.5
    return TilesBrick((su, sv), width, min(sv * pv, TILES_SPAN), mortar, offset % 1.0)


def _tiles(conv, m, kind, walk, depth, chain):
    """The old ParamBlock's 0 mortar color, 1 tile color, 2 / 3 counts across / up, 5 / 6 gaps along v / u (hundredths
    of the UV tile), 7 line shift, 12 fade variance; reference 3 the tiles' map: Mix(tile side, mortar color) by the
    Tiles leaf. Exact, not counted: a hard mask picks one side, so the sides stay in the input's kind also with the
    gamma off; in a bump input the Mix of their heights, in a normal map's normal slot nothing (an issue). A fade
    variance gives the tile side a TileTint (approximated, counted: which tile gets which tint is Blender's), over a
    map none (an issue). The preset (21) is not read: the picture follows the numbers. What is not drawn is an issue
    each (TILES_FLAWS, a color variance, the mortar's map). Mortar as wide as its period: its color alone. A number
    or color that cannot be read: the first image below (a peel). A tiles' map that converts to nothing: no graph."""
    if kind == NORMAL:
        conv._issue(walk, m.index, "Tiles %r: a pattern in a normal map's normal slot not converted" % (m.name,))
        return None

    def number(index, default=None):
        return conv._old(m, index, default, m, "Tiles")

    count, gap, shift = (number(TL_COUNT_U), number(TL_COUNT_V)), (number(TL_GAP_U), number(TL_GAP_V)), number(TL_SHIFT)
    mortar, below = conv._old_vec(m, TL_MORTAR, None, m, "Tiles"), m.refs.get(TL_TILE_MAP)
    color = conv._old_vec(m, TL_TILE, None, m, "Tiles") if below is None else None
    bad = [what for what, unusable in (("counts", any(n is None or n < 0.0 for n in count)),
                                       ("gaps", any(h is None or h < 0.0 for h in gap)), ("line shift", shift is None),
                                       ("colors", mortar is None or (color is None and below is None))) if unusable]
    if bad:
        conv._issue(walk, m.index, "Tiles %r: %s not usable, the pattern not converted" % (m.name, " and ".join(bad)))
        return conv._peel_to_image(m, kind, walk, depth, chain, "no bitmap below")

    def left_out(what):
        conv._issue(walk, m.index, "Tiles %r: %s not converted" % (m.name, what))

    if m.refs.get(TL_MORTAR_MAP) is not None:
        left_out("the mortar's map")
    mortar = conv._swatch(mortar, kind)
    count, gap = tuple(min(n, TILES_COUNT_MAX) for n in count), tuple(h / 100.0 for h in gap)
    if any(2.0 * h * (n + h) >= 1.0 or n + h == 0.0 for n, h in zip(count, gap)):
        return mortar
    side = conv._swatch(color, kind) if below is None else conv._node(below, kind, walk, depth, chain)
    if side is None:
        conv._lost(m, below, walk)
        return None
    leaf = Tiles(_pattern_mapping(conv, m, walk, "Tiles"), count, gap, shift)
    variance = number(TL_COLOR_VARIANCE, 0.0)
    if variance != 0.0:
        left_out("color variance %g" % variance)
    for index, what in TILES_FLAWS:
        if number(index, 0.0) != 0.0:
            left_out(what)
    fade = number(TL_FADE, 0.0)
    if fade != 0.0:
        if below is None:
            low, high = (conv._swatch(tuple(c * f for c in color), kind).value
                         for f in (1.0 - TILES_FADE * abs(fade), 1.0 + TILES_FADE * abs(fade)))
            side = TileTint(leaf, low, high)
        else:
            left_out("fade variance %g over the tiles' map" % fade)
        walk.approximated = True
        conv._count(conv.stats.approximated, m)
    return Mix(side, mortar, 0.0, leaf)
