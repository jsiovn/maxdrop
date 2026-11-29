# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The rules of the 3D maps an XYZGen part places (Noise; Cellular in maps_cellular): their Coordinates, a float
pattern leaf drawn with Blender's own texture, as the mask of a Mix of the map's sides; and the numbers the builder
copies onto its nodes (xyz_placement, noise_placement, noise_range, noise_detail), so that the plain tests pin them."""
from ...reader import classids
from ...reader import materials as reader_materials
from .ids import (
    BUMP, EXPLICIT, NOISE_TYPES, NORMAL, NZ_COLOR1, NZ_COLOR2, NZ_HIGH, NZ_LEVELS, NZ_LOW, NZ_MAP1, NZ_MAP2, NZ_ON1,
    NZ_ON2, NZ_PHASE, NZ_SIZE, NZ_TYPE, OBJECT_XYZ, REGULAR, TURBULENCE, VERTEX_COLOR, XYZ_ANGLE, XYZ_OFFSET,
    XYZ_SOURCES, XYZ_TILING,
)
from .ir import Coordinates, Mix, Noise
from .maps import _other_side, _own_output, _own_part, _sides, WHITE
from .maps_pattern import _rotation, BLACK
from .values import _num, _vec


# Measured (maxdrop-o53.3.10: Cycles bakes against procedurals' renderMap statistics, docs/FORMAT.md): 3ds Max's
# noise per size is Blender's unnormalized fBm S (a level one octave, Detail = levels - 1) at NOISE_SCALE lattice
# units per size, regular and fractal 0.5 + 0.5 NOISE_GAIN S, turbulence TURBULENCE_GAIN |S| at TURBULENCE_SCALE
# (effective constants of a levels-4 map-channel fixture: its scale is not the others'), then the thresholds as a
# clamped ramp. Not measured: other levels and thresholds, a phase (4D), a turbulence on an XYZ source.
NOISE_SCALE, NOISE_GAIN = 0.85, 0.6
TURBULENCE_SCALE, TURBULENCE_GAIN = 0.55, 0.85
DEFAULT_SIZE = 0.635  # meters: 3ds Max's default, 25 inches (635 in a millimeter file); a size not read takes it
MIN_SIZE = 1e-6  # meters (UV units on a map channel)
MAX_DETAIL = 15.0  # the Noise Texture's Detail range is 0..15
THRESHOLD_SPAN = 1e-3  # high threshold at least this above the low one: a step stays a ramp the Map Range can draw
MAX_CHANNEL = 99  # 3ds Max's map channels are 1..99 (0 is the vertex color channel)


def xyz_placement(coords, size, k=1.0):
    """The (location, rotation, scale) of the POINT Mapping node that takes a 3D map's source point P (meters, UV units
    on a map channel) to its texture's vector q = k R(angle) (tiling * P + offset) / size, the order 3ds Max's XYZGen
    takes (docs/FORMAT.md, measured with renderMap; R as the Mapping node turns, XYZ Euler: the order of a turn on
    several axes is not measured): scale k tiling / size, location R(k offset / size)."""
    scale = tuple(k * t / size for t in coords.tiling)
    r = _rotation(coords.angle)
    shift = tuple(k * o / size for o in coords.offset)
    return tuple(sum(r[i][j] * shift[j] for j in range(3)) for i in range(3)), coords.angle, scale


def noise_placement(noise):
    """xyz_placement of a Noise leaf, at TURBULENCE_SCALE for a turbulence, else NOISE_SCALE."""
    return xyz_placement(noise.coords, noise.size, TURBULENCE_SCALE if noise.kind == TURBULENCE else NOISE_SCALE)


def noise_range(noise):
    """The From Min / From Max of the builder's Map Range: the values of the Noise Texture's unnormalized fBm S (or
    |S| for a turbulence) where the thresholds fall, 0.5 + 0.5 NOISE_GAIN S (TURBULENCE_GAIN |S|) at low and high."""
    if noise.kind == TURBULENCE:
        return noise.low / TURBULENCE_GAIN, noise.high / TURBULENCE_GAIN
    return (2.0 * noise.low - 1.0) / NOISE_GAIN, (2.0 * noise.high - 1.0) / NOISE_GAIN


def noise_detail(noise):
    """The Noise Texture's Detail: 0 for a regular noise (3ds Max uses levels only for fractal and turbulence), else
    the octaves past the first, levels - 1, within 0..MAX_DETAIL."""
    return 0.0 if noise.kind == REGULAR else min(MAX_DETAIL, max(0.0, noise.levels - 1.0))


def _coordinates(conv, m, walk, cls):
    """The map's XYZGen part as (Coordinates, unit): its source (leaf 0x0002; Object XYZ without it, or for a value
    not known, a line), map channel (leaf 0x0004, 1 without it, a line outside 1..MAX_CHANNEL), offset, tiling and
    angle; unit the meters per stored length of that source, the map's size and offset: the file's for the XYZ
    sources, 1 on a map channel (UV units, as stored). A vertex color source is drawn on UV channel 1 (vertex colors
    are not imported), a line."""
    xyz = next((p for _s, p in sorted(m.parts.items()) if p.superclass == classids.SC_XYZGEN), None)
    if xyz is None:
        return Coordinates(), conv.meters
    stored = reader_materials.xyz_source(conv.graph.scene, xyz.index)
    source = OBJECT_XYZ if stored.source is None else XYZ_SOURCES.get(stored.source)
    if source is None:
        conv._issue(walk, m.index, "%s %r: coordinate source %r drawn as Object XYZ" % (cls, m.name, stored.source))
        source = OBJECT_XYZ
    channel = 1 if stored.channel is None else stored.channel
    if source == VERTEX_COLOR:
        conv._issue(walk, m.index, "%s %r: vertex color coordinates not imported: UV channel 1" % (cls, m.name))
        source, channel = EXPLICIT, 1
    elif source == EXPLICIT and not 1 <= channel <= MAX_CHANNEL:
        conv._issue(walk, m.index, "%s %r: map channel %r drawn as UV channel 1" % (cls, m.name, channel))
        channel = 1
    unit = 1.0 if source == EXPLICIT else conv.meters

    def vec(index, default):
        return conv._old_vec(xyz, index, default, m, "Coordinates")
    offset = vec(XYZ_OFFSET, (0.0, 0.0, 0.0))
    return Coordinates(source, channel, tuple(c * unit for c in offset), vec(XYZ_TILING, (1.0, 1.0, 1.0)),
                       vec(XYZ_ANGLE, (0.0, 0.0, 0.0))), unit


def _size(conv, m, pid, coords, unit, default, walk, cls):
    """A 3D map's size, in its Coordinates' unit (meters, UV units on a map channel): stored times unit, a
    controller's at frame 0; not finite or below MIN_SIZE: default (meters; on a map channel the file units it is
    stored as, taken as UV units), a line."""
    stored = m.param(pid, 0)
    size = _num(m, pid, 0.0) * unit
    if not size >= MIN_SIZE:
        size = default / conv.meters if coords.source == EXPLICIT else default
        if isinstance(stored, (int, float)) and not isinstance(stored, bool):  # a controller's has its own line
            conv._issue(walk, m.index, "%s %r: size %r not converted: %g %s" % (
                cls, m.name, stored, size, "UV units" if coords.source == EXPLICIT else "m"))
    return size


def _noise_leaf(conv, m, walk):
    """The Noise leaf of map m: its Coordinates and size in their unit (_size, DEFAULT_SIZE when not read), phase,
    levels, its type (another than 0 to 2: regular, an issue) and thresholds within 0..1."""
    coords, unit = _coordinates(conv, m, walk, "Noise")
    size = _size(conv, m, NZ_SIZE, coords, unit, DEFAULT_SIZE, walk, "Noise")
    ntype = m.param(NZ_TYPE, 0)
    kind = NOISE_TYPES.get(ntype, REGULAR) if isinstance(ntype, int) and not isinstance(ntype, bool) else REGULAR
    if ntype is not None and kind == REGULAR and ntype != 0:
        conv._issue(walk, m.index, "Noise %r: type %r drawn as regular" % (m.name, ntype))
    low, high = (min(1.0, max(0.0, _num(m, pid, d))) for pid, d in ((NZ_LOW, 0.0), (NZ_HIGH, 1.0)))
    if high < low + THRESHOLD_SPAN:
        high = min(1.0, low + THRESHOLD_SPAN)
        low = high - THRESHOLD_SPAN
    return Noise(coords, size, _num(m, NZ_PHASE, 0.0), _num(m, NZ_LEVELS, 3.0), low, high, kind)


def _noise(conv, m, kind, walk, depth, chain):
    """0 / 1 color1 / 2, 2 / 3 map1 / 2, 4 / 5 their switches, 6 size, 7 phase, 8 levels, 9 / 10 thresholds, 11 type,
    12 coords: Mix(side 1, side 2) by the Noise leaf (side k: map k when used, else color k) under its Output part
    (as a Falloff's), approximated (Blender's noise is another than 3ds Max's: only its scale, octaves and contrast
    are matched), counted by class. In a bump input with black and white sides and no Output part the Bump of the
    leaf itself; in a normal map's normal slot nothing (an issue). A used map that converts to nothing: the other
    side's map (a peel)."""
    if kind == NORMAL:
        conv._issue(walk, m.index, "Noise %r: a pattern in a normal map's normal slot not converted" % (m.name,))
        return None
    pattern = _noise_leaf(conv, m, walk)
    ids = ((NZ_MAP1, NZ_ON1), (NZ_MAP2, NZ_ON2))
    if (kind == BUMP and _own_part(conv, m) is None and all(conv._on(m, pid, on) is None for pid, on in ids)
            and _vec(m, NZ_COLOR1, BLACK) == BLACK and _vec(m, NZ_COLOR2, WHITE) == WHITE):
        node = pattern  # black to white: the height is the pattern itself (the Mix of 0 and 1 by it)
    else:
        (a, b), lost = _sides(conv, m, ids, kind, walk, depth, chain)
        if any(lost):
            return _other_side(conv, m, (a, b), walk)
        a = a or conv._constant(m, NZ_COLOR1, kind, BLACK)
        b = b or conv._constant(m, NZ_COLOR2, kind, WHITE)
        node = _own_output(conv, m, Mix(a, b, 0.0, pattern))
    walk.approximated = True
    conv._count(conv.stats.approximated, m)
    return node

