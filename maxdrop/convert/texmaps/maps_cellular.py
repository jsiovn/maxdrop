# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The rule of the Cellular map: a Cellular leaf (Blender's Voronoi Texture) on its XYZGen's Coordinates, through
two ramps that mix its three sides; and the numbers the builder copies onto its nodes (cellular_placement,
cellular_power, cellular_ramp), so that the plain tests pin them."""
import math

from .ids import (
    CELL_TYPES, CHIPS, CIRCULAR, CL_CELL_COLOR, CL_CELL_MAP, CL_DIV_COLOR1, CL_DIV_COLOR2, CL_DIV_MAP1, CL_DIV_MAP2,
    CL_FRACTAL, CL_HIGH, CL_ITERATION, CL_LOW, CL_MID, CL_ON1, CL_ON2, CL_ON3, CL_ROUGHNESS, CL_SIZE, CL_SPREAD,
    CL_TYPE, CL_VARIATION, NORMAL,
)
from .ir import Cellular, Mix, Remap
from .maps import _other_side, _own_output, _sides, WHITE
from .maps_xyz import _coordinates, _size, MAX_DETAIL, THRESHOLD_SPAN, xyz_placement
from .values import _flag, _num


# Measured (maxdrop-o53.3.10: Cycles bakes against procedurals' renderMap statistics, docs/FORMAT.md): CELL_SCALE
# Voronoi cells per size; circular u = CIRCULAR_GAIN F1^CIRCULAR_POWER / spread (the squared distance: a linear F1
# gives too narrow a spread), chips u = 1 - CHIPS_GAIN d^CHIPS_POWER / spread, d the distance to the edge at 3
# iterations, an iteration one octave (Detail = iterations - 1, roughness 0.5, lacunarity 2, the octaves' sum
# normalized); the ramp cell color up to the low threshold, division color 1 at the middle one and division color 2
# from the high one. Not measured: other thresholds than 0 / 0.5 / 1, a circular fractal, a chips one without
# fractal, other iterations. CELL_DEFAULT_SIZE assumes 3ds Max's default size 5 is in inches, as Noise's 25 is.
CELL_SCALE = 1.3
CIRCULAR_POWER, CIRCULAR_GAIN = 2.0, 0.47
CHIPS_POWER, CHIPS_GAIN = 0.6, 1.4
CELL_DEFAULT_SIZE = 0.127  # meters
DEFAULT_SPREAD = 0.5
GREY = (0.5, 0.5, 0.5)
CELL_ROUGHNESS, CELL_LACUNARITY = 0.5, 2.0


def cellular_placement(cell):
    """xyz_placement of a Cellular leaf, at CELL_SCALE."""
    return xyz_placement(cell.coords, cell.size, CELL_SCALE)


def cellular_power(cell):
    """The exponent of the Voronoi Texture's distance d the ramp takes (a Math POWER): CIRCULAR_POWER (F1 squared)
    or CHIPS_POWER."""
    return CHIPS_POWER if cell.kind == CHIPS else CIRCULAR_POWER


def cellular_ramp(cell):
    """(multiplier, addend) of the Math MULTIPLY_ADD the builder puts after d ^ cellular_power, d the Voronoi
    Texture's distance: u = CIRCULAR_GAIN d^CIRCULAR_POWER / spread for circular (F1), u = 1 - CHIPS_GAIN
    d^CHIPS_POWER / spread for chips (the distance to the edge). d is the raw distance at detail 0, Blender's
    normalized sum of the octaves above it."""
    if cell.kind == CHIPS:
        return -CHIPS_GAIN / cell.spread, 1.0
    return CIRCULAR_GAIN / cell.spread, 0.0


def _thresholds(m):
    """low, mid and high, each clamped to 0..1, then mid and high pushed to at least THRESHOLD_SPAN above the one
    before (a step stays a ramp; u is not bounded, so they may pass 1)."""
    low, mid, high = (min(1.0, max(0.0, _num(m, pid, d))) for pid, d in ((CL_LOW, 0.0), (CL_MID, 0.5),
                                                                        (CL_HIGH, 1.0)))
    mid = max(mid, low + THRESHOLD_SPAN)
    return low, mid, max(high, mid + THRESHOLD_SPAN)


def _cellular_leaf(conv, m, walk):
    """The Cellular leaf of map m: its Coordinates and size (_size, CELL_DEFAULT_SIZE when not read), spread (not above
    0 or not finite: DEFAULT_SPREAD, a line), type (another than 0 / 1: circular, a line), detail (fractal: its
    iterations - 1 within 0..MAX_DETAIL, else 0). A color variation and a fractal roughness not 0 are lines."""
    coords, unit = _coordinates(conv, m, walk, "Cellular")
    size = _size(conv, m, CL_SIZE, coords, unit, CELL_DEFAULT_SIZE, walk, "Cellular")
    spread = _num(m, CL_SPREAD, DEFAULT_SPREAD)
    if not (math.isfinite(spread) and spread > 0.0):
        conv._issue(walk, m.index, "Cellular %r: spread %r not converted: %g" % (m.name, spread, DEFAULT_SPREAD))
        spread = DEFAULT_SPREAD
    ctype = m.param(CL_TYPE, 0)
    kind = CELL_TYPES.get(ctype, CIRCULAR) if isinstance(ctype, int) and not isinstance(ctype, bool) else CIRCULAR
    if ctype is not None and kind == CIRCULAR and ctype != 0:
        conv._issue(walk, m.index, "Cellular %r: type %r drawn as circular" % (m.name, ctype))
    fractal = _flag(m, CL_FRACTAL, False)
    detail = min(MAX_DETAIL, max(0.0, _num(m, CL_ITERATION, 3.0) - 1.0)) if fractal else 0.0
    variation = _num(m, CL_VARIATION, 0.0)
    if variation != 0.0:
        conv._issue(walk, m.index, "Cellular %r: cell color variation %g not converted" % (m.name, variation))
    roughness = _num(m, CL_ROUGHNESS, 0.0)
    if fractal and roughness != 0.0:
        conv._issue(walk, m.index, "Cellular %r: fractal roughness %g not converted" % (m.name, roughness))
    return Cellular(coords, size, spread, kind, detail)


def _cellular(conv, m, kind, walk, depth, chain):
    """0 cellColor, 1 / 2 divColor1 / 2, 3 cellMap, 4 / 5 divMap1 / 2, 6 to 8 their switches: Mix(Mix(cell,
    division 1) by the leaf from the low to the middle threshold, division 2) by the leaf from the middle to the high
    one (Remaps, flat past their ends), side k map k when used, else color k, under its Output part (as Noise),
    approximated (Blender's Voronoi is another pattern than 3ds Max's cells), counted by class. In a normal map's
    normal slot nothing (an issue). A used map that converts to nothing: the first other side's map (a peel)."""
    if kind == NORMAL:
        conv._issue(walk, m.index, "Cellular %r: a pattern in a normal map's normal slot not converted" % (m.name,))
        return None
    pattern = _cellular_leaf(conv, m, walk)
    low, mid, high = _thresholds(m)
    ids = ((CL_CELL_MAP, CL_ON1), (CL_DIV_MAP1, CL_ON2), (CL_DIV_MAP2, CL_ON3))
    sides, lost = _sides(conv, m, ids, kind, walk, depth, chain)
    if any(lost):
        return _other_side(conv, m, sides, walk)
    cell, div1, div2 = (n or conv._constant(m, pid, kind, default) for n, (pid, default) in
                        zip(sides, ((CL_CELL_COLOR, WHITE), (CL_DIV_COLOR1, GREY), (CL_DIV_COLOR2, WHITE))))
    inner = Mix(cell, div1, 0.0, Remap(pattern, ((low, 0.0), (mid, 1.0))))
    node = _own_output(conv, m, Mix(inner, div2, 0.0, Remap(pattern, ((mid, 0.0), (high, 1.0)))))
    walk.approximated = True
    conv._count(conv.stats.approximated, m)
    return node
