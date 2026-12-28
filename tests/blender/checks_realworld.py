# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Checks of the realworld_maps fixture's materials as imported: maps with Use Real-World Scale and a CoronaBitmap
turned before it is tiled."""
import math

import bpy

from .checks_placement import _pingpong, _sample_image, _sample_value
from .core import check
from .nodes import _from, _image_of, _input, _principled

# the maps of tools/fixtures/realworld_maps.ms; the points of its sidecar on a top of 200 x 100, as real-world UVs, and
# the same points as UVs of 0 to 1
CHECKERS = ("FixtureRWPlainChecker", "FixtureRWChecker")
IMAGES = ("FixtureRWBitmap", "FixtureRWPlainBitmap", "FixtureRWBitmapTurned", "FixtureRWBitmapOnce",
          "FixtureRWBitmapMirror", "FixtureRWBitmapTiles", "FixtureRWVRayBitmap", "FixtureRWCorona",
          "FixtureRWCoronaTurned", "FixtureRWCoronaPlain")
POINTS = [(5.25 + 10.0 * i, 4.75 + 10.0 * j) for i in range(20) for j in range(10)]
UVS = POINTS + [(x / 200.0, y / 100.0) for x, y in POINTS]
NEAR = 1e-3  # of a tile: the nodes' single precision at UVs of 200, 2.5 tiles a unit


def _read(mapping, uv):
    """The image coordinate a Mapping reads at uv, as 3ds Max repeats it; None outside a map that is not repeated."""
    from maxdrop.convert import texmaps as tx
    xy = []
    for x, tile, mirror in zip(tx.placed_uv(mapping, *uv), mapping.tile, mapping.mirror):
        if mirror:
            x = _pingpong(2.0 * x, 1.0)
        elif tile:
            x -= math.floor(x)
        elif not 0.0 <= x <= 1.0:
            return None
        xy.append(x)
    return xy


def _apart(got, want):
    """How far two image coordinates lie apart, around the tile (0 and 1 are one line); inf when one is outside."""
    if got is None or want is None:
        return 0.0 if got is want else math.inf
    return max(min(d, 1.0 - d) for d in (abs(a - b) for a, b in zip(got, want)))


def _drawn(name):
    """(the Image Texture of the material a map drives, its clip mask or None), past the Gamma node of its decode."""
    socket = _principled(bpy.data.materials[name]).inputs["Base Color"]
    n = _from(socket)
    return _image_of(_input(n, "Color") if n.bl_idname == "ShaderNodeGamma" else socket)


def check_realworld(plan):
    """The nodes made for the fixture's twelve maps read the image, or give the pattern, where texmaps.placed_uv says,
    with the switch on and off; plan: the materials as converted."""
    from maxdrop.convert import texmaps as tx
    roots = {ir.name: ir.textures["base_color"].root for p in plan.values() for irs in p.slots for ir in irs
             if ir is not None and "base_color" in ir.textures}
    check("realworld_maps: its twelve maps are converted", sorted(roots) == sorted(CHECKERS + IMAGES),
          str(sorted(roots)))
    for name in CHECKERS:
        factor = _input(_from(_principled(bpy.data.materials[name]).inputs["Base Color"]), "Factor_Float")
        got = [_sample_value(factor, uv) for uv in UVS]
        bad = [(uv, g) for uv, g in zip(UVS, got) if abs(g - tx.checker_value(roots[name].mask, *uv)) > 1e-6]
        check("realworld_maps: %s: the nodes give the pattern where 3ds Max places it" % name,
              not bad and set(got) == {0.0, 1.0}, "%d of %d: %s" % (len(bad), len(UVS), bad[:3]))
    for name in IMAGES:
        tex, mask = _drawn(name)
        mapping = roots[name].mapping
        bad = [(uv, _sample_image(tex, uv, mask), _read(mapping, uv)) for uv in UVS]
        bad = [row for row in bad if not _apart(*row[1:]) <= NEAR]
        check("realworld_maps: %s: the nodes read the image where 3ds Max places it" % name,
              tex.image is not None and not bad, "%d of %d: %s" % (len(bad), len(UVS), bad[:3]))
    tex, mask = _drawn("FixtureRWBitmapOnce")
    drawn = sorted({x for x, y in POINTS if _sample_image(tex, (x, y), mask) is not None})
    check("realworld_maps: FixtureRWBitmapOnce is drawn once, from its offset 10 to 90", drawn == [
        15.25 + 10.0 * i for i in range(8) if 15.25 + 10.0 * i < 90.0], str(drawn))
