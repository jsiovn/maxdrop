# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests of maxdrop/convert/texmaps/ on the Cellular map: a Mix of a Mix of its three sides by two Remaps of a
Cellular leaf (a Voronoi Texture) on its XYZGen coordinates, lengths in meters, approximated, by input kind, and the
numbers the builder copies, no Blender.

    python -I -m unittest discover tests
"""
import collections
import math
import os
import struct
import sys
import types
import unittest

_TESTS = "maxdrop_unit_tests"  # tests/unit as a package: its files share their support modules, alone or under discover
if _TESTS not in sys.modules:
    _tests = types.ModuleType(_TESTS)
    _tests.__path__ = [os.path.dirname(os.path.abspath(__file__))]
    sys.modules[_TESTS] = _tests
from maxdrop_unit_tests.texmaps_support import (  # noqa: E402 (after the loader)
    _bitmap, _decodes, _noise, _table, _vnormal, Checks, classids, colors, FakeChunk, FakeMap, FakeOld, FakeGraph,
    Fixture, mat, reader_materials, Ref, tx,
)

RED, GREEN, BLUE = (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)
XYZGEN_OBJECT, OUTPUT_OBJECT = 70, 71
CM = 0.01  # meters per file unit of a centimeter scene


def _cell(index=1, coords=None, level=None, **params):
    """A Cellular (block 0 as params, p<id>=value; colors red, green, blue unless given) with an XYZGen part whose old
    ParamBlock holds coords ({index: Point3}; None: no part) and an Output part of that RGB level (None: none)."""
    p = {0: RED, 1: GREEN, 2: BLUE}
    p.update({int(k[1:]): v for k, v in params.items()})
    children = [r.index for r in p.values() if isinstance(r, Ref) and r.index is not None]
    m = FakeMap(index, classids.CELLULAR, p, children, cls="Cellular", name="cell")
    if coords is not None:
        m.parts[1] = reader_materials.Part(XYZGEN_OBJECT, (0x100, 0), classids.SC_XYZGEN, {}, {0: FakeOld(coords)})
    if level is not None:
        m.parts[2] = reader_materials.Part(OUTPUT_OBJECT, classids.STD_TEXOUTPUT, classids.SC_TEXOUTPUT, {},
                                           {0: FakeOld({tx.OUT_LEVEL: level})})
    return m


def _conv(*objects, meters=CM, swatches=None, source=None):
    """A converter of those objects; source: the XYZGen's leaves (coordinate source, map channel) as stored (None:
    no chunk)."""
    chunk_map = None
    if source is not None:
        leaves = [FakeChunk(cid, struct.pack("<I", v)) for cid, v in zip((0x0002, 0x0004), source)]
        chunk_map = {XYZGEN_OBJECT: FakeChunk(0x0100, children=leaves)}
    return tx.TexmapConverter(FakeGraph(*objects, chunk_map=chunk_map), _table(), swatches=swatches, meters=meters)


def _graph(*objects, kind=tx.COLOR, **kw):
    return _conv(*objects, **kw).convert(mat.MapRef(1), kind)


class CellularRule(Checks):
    """Cellular (0xC90017A5, 0x111940BB): block 0 colors 0 to 2, maps 3 to 5, switches 6 to 8, variation 9, size 10,
    spread 11, thresholds 12 to 14, type 15, fractal 16, iteration 17, roughness 18 (the procedurals oracle)."""

    def test_class(self):
        self.assertEqual(classids.CELLULAR, (0xC90017A5, 0x111940BB))
        self.assertEqual(classids.name_of(classids.SC_TEXMAP, classids.CELLULAR), "Cellular")
        self.assertIn(classids.CELLULAR, tx._KEEP)
        self.assertIn(classids.CELLULAR, tx.MASK_MIXES)
        self.assertIn(classids.CELLULAR, tx.DISPLAY_MIXES)

    def test_structure(self):
        """Size 25 in a centimeter scene is 0.25 m; Mix(Mix(cell, division 1) by u from low to mid, division 2) by u
        from mid to high, both Remaps of one leaf; approximated, counted by class."""
        tex = _conv(_cell(p10=25.0, p11=0.6, p12=0.1, p13=0.4, p14=0.9))
        g = tex.convert(mat.MapRef(1), tx.COLOR)
        outer = g.root
        self.assertIsInstance(outer, tx.Mix)
        inner = outer.a
        self.assertIsInstance(inner, tx.Mix)
        self.close((inner.a.value, inner.b.value, outer.b.value), (RED, GREEN, BLUE))
        self.assertIsInstance(inner.mask, tx.Remap)
        self.assertIsInstance(outer.mask, tx.Remap)
        self.assertIs(inner.mask.input, outer.mask.input, "one leaf, drawn once")
        self.assertEqual(inner.mask.points, ((0.1, 0.0), (0.4, 1.0)))
        self.assertEqual(outer.mask.points, ((0.4, 0.0), (0.9, 1.0)))
        cell = inner.mask.input
        self.assertIsInstance(cell, tx.Cellular)
        self.assertEqual((cell.coords, cell.kind, cell.detail), (tx.Coordinates(), tx.CIRCULAR, 0.0))
        self.close((cell.size, cell.spread), (0.25, 0.6))
        location, rotation, scale = tx.cellular_placement(cell)
        self.close(scale, (4.0 * tx.CELL_SCALE,) * 3)
        self.close(location, (0.0, 0.0, 0.0))
        self.close(rotation, (0.0, 0.0, 0.0))
        self.assertTrue(g.approximated)
        self.assertEqual(g.issues, ())
        self.assertEqual(tex.stats.approximated, collections.Counter({"Cellular": 1}))
        self.assertEqual((tex.stats.peeled, tex.stats.unsupported), (collections.Counter(),) * 2)

    def test_kinds_and_ramp(self):
        """Type 0 circular (u = CIRCULAR_GAIN F1^2 / spread), 1 chips (u = 1 - CHIPS_GAIN edge^0.6 / spread);
        fractal: detail iterations - 1 within 0..15, else 0."""
        cell = _graph(_cell(p11=0.4)).root.a.mask.input
        self.assertEqual(cell.kind, tx.CIRCULAR)
        self.assertEqual(tx.cellular_power(cell), 2.0)
        self.close(tx.cellular_ramp(cell), (0.47 * 2.5, 0.0))
        cell = _graph(_cell(p11=0.4, p15=1, p16=1, p17=3.0)).root.a.mask.input
        self.assertEqual((cell.kind, cell.detail), (tx.CHIPS, 2.0))
        self.assertEqual(tx.cellular_power(cell), 0.6)
        self.close(tx.cellular_ramp(cell), (-1.4 * 2.5, 1.0))
        self.assertEqual(_graph(_cell(p16=0, p17=5.0)).root.a.mask.input.detail, 0.0)
        self.assertEqual(_graph(_cell(p16=1, p17=40.0)).root.a.mask.input.detail, 15.0)
        self.assertEqual(_graph(_cell(p16=1, p17=0.5)).root.a.mask.input.detail, 0.0)

    def test_defaults(self):
        """Without its parameters: 3ds Max's colors (white, grey, white), size 5 inches, spread 0.5, thresholds 0, 0.5
        and 1, circular, no fractal."""
        m = FakeMap(1, classids.CELLULAR, {}, cls="Cellular", name="cell")
        g = _graph(m, kind=tx.DATA)
        self.close((g.root.a.a.value, g.root.a.b.value, g.root.b.value), (1.0, 0.5, 1.0))
        self.assertEqual(g.root.a.mask.points, ((0.0, 0.0), (0.5, 1.0)))
        self.assertEqual(g.root.mask.points, ((0.5, 0.0), (1.0, 1.0)))
        self.assertEqual(g.root.a.mask.input, tx.Cellular(tx.Coordinates(), 0.127, 0.5, tx.CIRCULAR, 0.0))

    def test_thresholds(self):
        """Clamped to 0..1, each at least THRESHOLD_SPAN above the one before."""
        g = _graph(_cell(p12=-1.0, p13=2.0, p14=3.0))
        self.assertEqual((g.root.a.mask.points, g.root.mask.points), (((0.0, 0.0), (1.0, 1.0)),
                                                                        ((1.0, 0.0), (1.0 + tx.THRESHOLD_SPAN, 1.0))))
        g = _graph(_cell(p12=0.5, p13=0.2, p14=0.1))
        self.close((g.root.a.mask.points[1][0], g.root.mask.points[1][0]),
                   (0.5 + tx.THRESHOLD_SPAN, 0.5 + 2 * tx.THRESHOLD_SPAN))

    def test_coordinates(self):
        """Its XYZGen part (reference 1) as Noise's: offset in meters, tiling, angle, the measured placement."""
        coords = {tx.XYZ_OFFSET: (10.0, 0.0, 0.0), tx.XYZ_TILING: (2.0, 2.0, 2.0),
                  tx.XYZ_ANGLE: (0.0, 0.0, math.pi / 2)}
        cell = _graph(_cell(coords=coords, p10=50.0)).root.a.mask.input
        self.close(cell.coords.offset, (0.1, 0.0, 0.0))
        location, rotation, scale = tx.cellular_placement(cell)
        k = tx.CELL_SCALE
        self.close(scale, (4.0 * k,) * 3)
        self.close(location, (0.0, 0.2 * k, 0.0))

    def test_measured_constants(self):
        """The fit of maxdrop-o53.3.10 (docs/FORMAT.md, "The 3D procedural maps"): 1.3 Voronoi cells per size,
        circular 0.47 F1^2 / spread, chips 1 - 1.4 edge^0.6 / spread."""
        self.close((tx.CELL_SCALE, tx.CIRCULAR_POWER, tx.CIRCULAR_GAIN, tx.CHIPS_POWER, tx.CHIPS_GAIN),
                   (1.3, 2.0, 0.47, 0.6, 1.4))

    def test_lines(self):
        """A spread not above 0, a size not read, a type outside 0 / 1, a color variation and a fractal roughness:
        each a line (the roughness only with fractal on)."""
        cases = ((dict(p11=0.0), "spread 0.0 not converted: 0.5"),
                 (dict(p10=-1.0), "size -1.0 not converted: 0.127 m"),
                 (dict(p15=4), "type 4 drawn as circular"),
                 (dict(p9=20.0), "cell color variation 20 not converted"),
                 (dict(p16=1, p18=0.3), "fractal roughness 0.3 not converted"))
        for params, issue in cases:
            with self.subTest(issue):
                g = _graph(_cell(**params))
                self.assertIsInstance(g.root, tx.Mix)
                self.assertEqual(g.issues, ("Cellular 'cell': " + issue,))
        self.assertEqual(_graph(_cell(p16=0, p18=0.3)).issues, ())
        g = _graph(_cell(p15=1.0))
        self.assertEqual(g.root.a.mask.input.kind, tx.CIRCULAR)
        self.assertEqual(g.issues, ("Cellular 'cell': type 1.0 drawn as circular",))

    def test_coordinate_sources(self):
        """Its XYZGen's source as Noise's: World XYZ in meters; a map channel in UV units (a size not read: 3ds Max's
        default as the file stores it); vertex color on UV channel 1, a line naming the Cellular."""
        coords = {tx.XYZ_OFFSET: (0.5, 0.0, 0.0)}
        cell = _graph(_cell(coords=coords, p10=25.0), source=(3, 1)).root.a.mask.input
        self.assertEqual(cell.coords.source, tx.WORLD_XYZ)
        self.close((cell.size, cell.coords.offset[0]), (0.25, 0.005))
        cell = _graph(_cell(coords=coords, p10=25.0), source=(1, 2)).root.a.mask.input
        self.assertEqual((cell.coords.source, cell.coords.channel), (tx.EXPLICIT, 2))
        self.close((cell.size, cell.coords.offset[0]), (25.0, 0.5))
        g = _graph(_cell(coords={}, p10=0.0), source=(1, 1))
        self.close(g.root.a.mask.input.size, 12.7)
        self.assertEqual(g.issues, ("Cellular 'cell': size 0.0 not converted: 12.7 UV units",))
        g = _graph(_cell(coords={}), source=(2, 0))
        self.assertEqual((g.root.a.mask.input.coords.source, g.root.a.mask.input.coords.channel), (tx.EXPLICIT, 1))
        self.assertEqual(g.issues, ("Cellular 'cell': vertex color coordinates not imported: UV channel 1",))

    def test_sides(self):
        """A side map used: the converted map on that side; switched off: its color. A data input: the means."""
        g = _graph(_cell(p4=Ref(2)), _bitmap(2))
        self.assertIsInstance(g.root.a.b, tx.Image)
        g = _graph(_cell(p5=Ref(2), p8=0), _bitmap(2))
        self.close(g.root.b.value, BLUE, "map 3 off")
        g = _graph(_cell(), kind=tx.DATA)
        self.close((g.root.a.a.value, g.root.a.b.value, g.root.b.value), (1 / 3,) * 3)

    def test_a_lost_side_peels_to_another(self):
        """A used side map that converts to nothing: the first other side's map, counted as peeled."""
        tex = _conv(_cell(p3=Ref(2), p5=Ref(3)), _noise(2), _bitmap(3))
        g = tex.convert(mat.MapRef(1), tx.COLOR)
        self.assertIsInstance(g.root, tx.Image)
        self.assertEqual(tex.stats.peeled, collections.Counter({"Cellular": 1}))
        self.assertEqual(tex.stats.approximated, collections.Counter())

    def test_output_part_and_bump(self):
        """Its Output part, when it changes anything, as an Adjust over the Mix; in a bump input the Mix of the
        sides' heights."""
        g = _graph(_cell(level=0.5))
        self.assertIsInstance(g.root, tx.Adjust)
        self.assertIsInstance(g.root.input.a.mask.input, tx.Cellular)
        g = _conv(_cell()).convert(mat.MapRef(1, 0.3), tx.BUMP)
        self.assertIsInstance(g.root, tx.Bump)
        self.assertIsInstance(g.root.input, tx.Mix)
        self.close(g.root.strength, 0.3)

    def test_normal_slot(self):
        """In a normal map's normal slot: left out with an issue, no graph, not counted."""
        tex = _conv(_vnormal(1, 2), _cell(2))
        self.assertIsNone(tex.convert(mat.MapRef(1), tx.NORMAL))
        self.assertIn("Cellular 'cell': a pattern in a normal map's normal slot not converted",
                      [r for _i, r in tex.stats.issues])
        self.assertEqual((tex.stats.unsupported, tex.stats.approximated), (collections.Counter(),) * 2)

    def test_gamma_off(self):
        """With the gamma off it is computed on the stored values (as Noise): one Decode at a color root, its sides
        as stored."""
        g40, g220 = (40 / 255,) * 3, (220 / 255,) * 3
        root = _graph(_cell(p0=g40, p1=g220, p2=g40), swatches=colors.GAMMA_OFF).root
        self.assertEqual(len(_decodes(root)), 1)
        held = self.held(root)
        self.close((held.a.a.value, held.a.b.value, held.b.value), (g40, g220, g40))


class FixtureCellular(unittest.TestCase):
    """procedurals' two Cellular (millimeters): FixtureCellularCircular circular, size 2.5, spread 0.6;
    FixtureCellularChips chips, size 2.5, spread 0.4, fractal with 3 iterations; each on Object XYZ with three
    colors, thresholds 0, 0.5 and 1; approximated, never unsupported, no line."""

    def test_procedurals(self):
        f = Fixture("procedurals")
        try:
            self.assertEqual(f.tex.stats.approximated["Cellular"], 2)
            self.assertNotIn("Cellular", f.tex.stats.unsupported)
            self.assertNotIn("Cellular", f.tex.stats.peeled)
            want = {"FixtureCellularCircular": (tx.CIRCULAR, 0.6, 0.0, ((240, 220, 120), (200, 60, 40), (20, 30, 60))),
                    "FixtureCellularChips": (tx.CHIPS, 0.4, 2.0, ((240, 220, 80), (90, 30, 120), (10, 10, 10)))}
            for name, (kind, spread, detail, swatches) in want.items():
                with self.subTest(name):
                    root = f.irs[name].textures["base_color"].root
                    root = root.input if isinstance(root, tx.Decode) else root  # the fixture's gamma is off
                    cell = root.a.mask.input
                    self.assertEqual((cell.coords, cell.kind, cell.detail), (tx.Coordinates(), kind, detail))
                    self.assertAlmostEqual(cell.size, 0.0025)
                    self.assertAlmostEqual(cell.spread, spread, 6)
                    self.assertEqual((root.a.mask.points, root.mask.points), (((0.0, 0.0), (0.5, 1.0)),
                                                                                ((0.5, 0.0), (1.0, 1.0))))
                    stored = tuple(tuple(round(c * 255) for c in n.value) for n in (root.a.a, root.a.b, root.b))
                    self.assertEqual(stored, swatches)
            self.assertFalse([r for _i, r in f.tex.stats.issues if r.startswith("Cellular")])
        finally:
            f.close()


if __name__ == "__main__":
    unittest.main()
