# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests of maxdrop/convert/texmaps/ on the Tiles map: a Mix of the tiles' side and the mortar's color by a pattern
leaf on its placement, its evaluator against procedurals_more's renderMap samples, and the Brick Texture's numbers,
no Blender.

    python -I -m unittest discover tests
"""
import collections
import math
import os
import sys
import types
import unittest

_TESTS = "maxdrop_unit_tests"  # tests/unit as a package: its files share their support modules, alone or under discover
if _TESTS not in sys.modules:
    _tests = types.ModuleType(_TESTS)
    _tests.__path__ = [os.path.dirname(os.path.abspath(__file__))]
    sys.modules[_TESTS] = _tests
from maxdrop_unit_tests.texmaps_gradient_support import evaluate, line_samples, samples  # noqa: E402 (after the loader)
from maxdrop_unit_tests.texmaps_support import (  # noqa: E402
    _bitmap, _bw_mix, _decodes, _noise, _table, _tex, _vnormal, _wtint, Checks, classids, colors, FakeGraph, FakeMap,
    FakeOld, Fixture, mat, reader_materials, Ref, tx, UVGEN_OBJECT,
)

MORTAR, TILE = (0.1, 0.2, 0.3), (0.8, 0.4, 0.2)
PLAIN = ("FixtureTilesStack", "FixtureTilesRunning", "FixtureTilesThird", "FixtureTilesPlanks", "FixtureTilesMap")
STEP = 2 / 255


def _tiles(index=1, uvgen=None, tile_map=None, mortar_map=None, **values):
    """A Tiles whose old block holds a 4 x 5 stack with gaps of 0.5 (v) and 1 (u), p<index>=value over it (None: not
    stored), a Placement part with the values uvgen."""
    m = FakeMap(index, classids.TILES, cls="Tiles", name="tl")
    m.children = [r for r in (mortar_map, tile_map) if r is not None]
    m.refs = {k: r for k, r in ((2, mortar_map), (3, tile_map)) if r is not None}
    old = {0: MORTAR, 1: TILE, 2: 4.0, 3: 5.0, 4: 0.0, 5: 0.5, 6: 1.0, 7: 0.5, 8: 0.0, 9: 0, 12: 0.0, 13: 0.0, 15: 0,
           16: 0, 21: 7}
    old.update({int(k[1:]): v for k, v in values.items()})
    m.legacy = {1: FakeOld({k: v for k, v in old.items() if v is not None})}
    if uvgen is not None:
        m.parts = {0: reader_materials.Part(UVGEN_OBJECT, classids.STD_UVGEN, classids.SC_UVGEN, {},
                                            {0: FakeOld(uvgen)})}
    return m


def _brick(numbers, u, v):
    """The Fac of Blender's Brick Texture at the numbers of tiles_brick (offset frequency 2, squash 1, smooth 0) where
    the builder puts it: on the fraction of the placed UV (u, v), scaled, one row up."""
    x = (u - math.floor(u)) * numbers.scale[0]
    y = (v - math.floor(v)) * numbers.scale[1] + numbers.height
    row = math.floor(y / numbers.height)
    x += 0.0 if row % 2 else numbers.width * numbers.offset
    x -= numbers.width * math.floor(x / numbers.width)
    y -= numbers.height * row
    return float(min(x, y, numbers.width - x, numbers.height - y) < numbers.mortar)


class Samples(unittest.TestCase):
    """procedurals_more's six Tiles (gamma off) against their renderMap samples (stored values): 256 of a 16 x 16 grid
    and 256 on each of three lines."""

    @classmethod
    def setUpClass(cls):
        cls.fixture = Fixture("procedurals_more")
        grid, lines = samples("procedurals_more"), line_samples("procedurals_more")
        cls.cells = {name: grid[name] + lines[name] for name in grid if name.startswith("FixtureTiles")}
        cls.graphs = {name: cls.fixture.irs[name].textures["base_color"] for name in cls.cells}

    @classmethod
    def tearDownClass(cls):
        cls.fixture.cf.close()

    def _off(self, root, cells):
        """The cells where the graph, encoded as stored, is more than 2 / 255 off."""
        return [(u, v) for u, v, *rgb in cells
                if max(abs(colors.linear_to_srgb(a) - b) for a, b in zip(evaluate(root, u, v), rgb)) > STEP]

    def test_plain_layouts_are_exact(self):
        self.assertEqual(sorted(self.cells), sorted(PLAIN + ("FixtureTilesVariance",)))
        for name in PLAIN:
            with self.subTest(name):
                self.assertEqual(len(self.cells[name]), 256 + 768)
                self.assertEqual(self._off(self.graphs[name].root, self.cells[name]), [])
                self.assertFalse(self.graphs[name].approximated)
                self.assertEqual(self.graphs[name].issues, ())

    def test_variance_between_the_tints_ends(self):
        """The mortar exact; every tile's color between the two ends the Brick Texture draws between, and those no
        wider than 0.02 of the color past the measured 0.833 and 1.177."""
        graph, cells = self.graphs["FixtureTilesVariance"], self.cells["FixtureTilesVariance"]
        tint = graph.root.a
        self.assertIsInstance(tint, tx.TileTint)
        self.assertIs(tint.input, graph.root.mask, "one leaf, one Brick Texture")
        mortar = [c for c in cells if evaluate(graph.root.mask, *c[:2])[0] == 1.0]
        tiles = [c for c in cells if evaluate(graph.root.mask, *c[:2])[0] == 0.0]
        self.assertGreater(len(mortar), 50)
        self.assertEqual(self._off(graph.root, mortar), [])
        color = 128 / 255
        low, high = (colors.linear_to_srgb(c) / color for c in (tint.low[0], tint.high[0]))
        factors = {round(c[2] / color, 4) for c in tiles}
        self.assertEqual((min(factors), max(factors), len(factors)), (0.8328, 1.177, 16))
        self.assertTrue(0.8328 - 0.02 < low < 0.8328 and 1.177 < high < 1.177 + 0.02, (low, high))
        self.assertTrue(graph.approximated)
        self.assertEqual(graph.issues, ())

    def test_stats(self):
        """No Tiles left without a rule or peeled, one drawn with Blender's own tints; no line of a Tiles."""
        stats = self.fixture.tex.stats
        self.assertEqual(stats.unsupported, collections.Counter(
            {"Gradient Ramp": 10, "Speckle": 2, "Smoke": 1, "Splat": 1, "Stucco": 1}))
        self.assertEqual(stats.peeled, collections.Counter())
        self.assertEqual(stats.approximated, collections.Counter({"Tiles": 1}))
        self.assertEqual([r for _i, r in stats.issues if r.startswith("Tiles")], [])

    def test_brick_values(self):
        """The Brick Texture's values of the four layouts (docs/FORMAT.md): width, height, mortar, offset."""
        want = {"FixtureTilesStack": (0.24876, 0.24876, 0.02, 0.0),
                "FixtureTilesRunning": (0.24969, 0.24969, 0.005, 0.5),
                "FixtureTilesThird": (0.33223, 0.04139, 0.01, 0.7), "FixtureTilesPlanks": (100.0, 0.1998, 0.005, 0.5)}
        for name, values in want.items():
            with self.subTest(name):
                b = tx.tiles_brick(self.graphs[name].root.mask)
                for ours, theirs in zip((b.width, b.height, b.mortar, b.offset), values):
                    self.assertAlmostEqual(ours, theirs, places=5)
        self.assertEqual(tx.tiles_brick(self.graphs["FixtureTilesThird"].root.mask).scale, (1.0, 0.25))


class Brick(Checks):
    """tiles_brick: what Blender's brick formula draws at those numbers is tiles_value."""

    LAYOUTS = {
        "stack": ((4.0, 4.0), (0.02, 0.02), 0.5), "running": ((4.0, 6.0), (0.005, 0.005), 0.0),
        "third": ((3.0, 6.0), (0.01, 0.04), 0.2), "gap v past gap u": ((4.0, 5.0), (0.001, 0.05), 0.3),
        "fractions": ((2.3, 3.7), (0.03, 0.01), 0.9), "shift past 1": ((4.0, 4.0), (0.02, 0.01), 1.8),
        "no joints across": ((0.0, 5.0), (0.005, 0.005), 0.5),
        "one joint near the tile": ((0.0, 5.0), (0.005, 0.005), 0.498),
        "one joint far away": ((0.0, 5.0), (0.005, 0.005), 0.2),
        "one joint far away, gap u next to 0": ((0.0, 5.0), (1e-6, 0.02), 0.45),
        "no courses": ((4.0, 0.0), (0.01, 0.005), 0.0),
        "gap u 0": ((4.0, 5.0), (0.0, 0.02), 0.0), "gap v 0": ((4.0, 5.0), (0.02, 0.0), 0.0),
        "no gaps": ((4.0, 5.0), (0.0, 0.0), 0.0), "gap u next to 0": ((4.0, 5.0), (1e-7, 0.02), 0.1),
        "gap v next to 0": ((4.0, 5.0), (0.02, 1e-7), 0.1), "count u 0, gap u 0.0001": ((0.0, 5.0), (1e-6, 0.02), 0.1),
        "one tile": ((1.0, 1.0), (0.1, 0.1), 0.5),
    }

    def test_layouts(self):
        for name, (count, gap, shift) in self.LAYOUTS.items():
            leaf = tx.Tiles(tx.Mapping(), count, gap, shift)
            numbers = tx.tiles_brick(leaf)
            with self.subTest(name, numbers=numbers):
                self.assertTrue(0.0 < numbers.width <= tx.TILES_SPAN and 0.0 < numbers.height <= tx.TILES_SPAN)
                self.assertTrue(0.0 <= numbers.offset < 1.0)
                uvs = [((i + 0.5) / 96 + 0.0013, (j + 0.5) / 96 + 0.0017)
                       for i in range(-10, 100) for j in range(-10, 100)]
                # two courses, finely, past the hairline a stretched axis keeps at its first joint
                uvs += [((i + 0.5) / 4000, v) for i in range(2, 4000) for v in (0.09, 0.31)]
                self.assertEqual([p for p in uvs if _brick(numbers, *p) != tx.tiles_value(leaf, *p)], [])

    def test_any_readable_numbers_draw(self):
        """Whatever finite numbers a file holds, the node gets finite sizes above 0 and an offset within its range."""
        for tiny in (0.0, 1e-47, 1e-20):
            for count in ((1e-45, 1e5), (1e5, 1e-45), (1e-45, 1e-45)):
                for shift in (0.5, -3.4e38, 1e-30, 0.5 - 1e-17):
                    for gap in ((tiny, tiny), (tiny, 1e-9), (1e-9, tiny)):
                        with self.subTest(count=count, gap=gap, shift=shift):
                            b = tx.tiles_brick(tx.Tiles(tx.Mapping(), count, gap, shift))
                            self.assertTrue(all(0.0 < x < math.inf for x in b.scale + (b.width, b.height)), b)
                            self.assertTrue(b.mortar >= 0.0 and 0.0 <= b.offset <= 1.0, b)

    def test_a_stretched_axis_keeps_a_hairline(self):
        """An axis without a mortar beside one with: the joint left on it is 1 / 400 of the other's or less."""
        for gap, at in (((0.0, 0.02), (0.25, 0.1)), ((0.02, 0.0), (0.1, 0.2))):
            leaf = tx.Tiles(tx.Mapping(), (4.0, 5.0), gap, 0.5)
            numbers = tx.tiles_brick(leaf)
            off = 0.02 / 400 * 1.01
            self.assertEqual([_brick(numbers, at[0] + s * off * (gap[0] == 0.0), at[1] + s * off * (gap[1] == 0.0))
                              for s in (-1.0, 1.0)], [0.0, 0.0], gap)

    def test_wrapped_to_the_tile(self):
        """The pattern starts again in each tile of the placed UV: 1 / (4 + 0.02) does not divide it."""
        leaf = tx.Tiles(tx.Mapping(), (4.0, 4.0), (0.02, 0.02), 0.5)
        for u, v in ((0.985, 0.1), (0.1, 0.985), (0.01, 0.1), (0.4, 0.4)):
            for du, dv in ((1.0, 0.0), (0.0, -3.0), (-2.0, 5.0)):
                self.assertEqual(tx.tiles_value(leaf, u + du, v + dv), tx.tiles_value(leaf, u, v))
        self.assertEqual([tx.tiles_value(leaf, u, 0.1) for u in (0.01, 0.985, 0.97)], [1.0, 1.0, 0.0],
                         "the joint at 0.995 and the next tile's first")

    def test_placed(self):
        """Tiling 2 about the center: x = 2u - 0.5, a joint at u = 0.25 and 0.75; 90 degrees swap the axes."""
        stack = ((4.0, 1.0), (0.02, 0.001), 0.5)
        leaf = tx.Tiles(tx.Mapping(tiling=(2.0, 1.0)), *stack)
        self.assertEqual([tx.tiles_value(leaf, u, 0.5) for u in (0.25, 0.75, 0.3125)], [1.0, 1.0, 0.0])
        turned = tx.Tiles(tx.Mapping(angle=(0.0, 0.0, math.pi / 2)), *stack)
        self.assertEqual([tx.tiles_value(turned, *p) for p in ((0.5, 0.4), (0.4, 0.5))],
                         [tx.tiles_value(tx.Tiles(tx.Mapping(), *stack), *p) for p in ((0.6, 0.5), (0.5, 0.4))])


class Rule(Checks):
    """Tiles (0x64035FB9, 0x69664CDC): its numbers in the old ParamBlock at reference 1, the mortar's and the tiles'
    maps at references 2 and 3."""

    def _lines(self, *objects, kind=tx.COLOR):
        tex = _tex(*objects)
        g = tex.convert(mat.MapRef(objects[0].index), kind)
        return g, [r for _i, r in tex.stats.issues], tex.stats

    def test_class(self):
        self.assertEqual(classids.name_of(classids.SC_TEXMAP, classids.TILES), "Tiles")
        self.assertIn(classids.TILES, tx._KEEP)

    def test_two_colors(self):
        """The Mix of the tile's color and the mortar's by the leaf; counts, gaps in hundredths (5 along v, 6 along u)
        and the shift on it, the preset not read."""
        g, lines, stats = self._lines(_tiles(p7=0.2, p21=0))
        self.close(g.root.a.value, TILE)
        self.close(g.root.b.value, MORTAR)
        leaf = g.root.mask
        self.assertIsInstance(leaf, tx.Tiles)
        self.close(leaf.count, (4.0, 5.0))
        self.close(leaf.gap, (0.01, 0.005))
        self.close(leaf.shift, 0.2)
        self.assertEqual(leaf.mapping, tx.Mapping())
        self.assertEqual((lines, g.approximated), ([], False))
        self.assertEqual((stats.peeled, stats.unsupported, stats.approximated), (collections.Counter(),) * 3)
        self.assertEqual(tx.channels(g.root), {1})

    def test_placement(self):
        g, lines, _stats = self._lines(_tiles(uvgen={tx.UV_U_TILING: 2.0, tx.UV_V_TILING: 3.0}))
        self.close(g.root.mask.mapping.tiling, (2.0, 3.0))
        self.assertEqual(lines, [])

    def test_placement_issues(self):
        """Tile off or mirror: the pattern repeats; map channel 0: UV channel 1; planar XYZ: drawn with the UVs; a size
        in scene units is asked for by no pattern but the Checker."""
        tex, asked = tx.TexmapConverter(FakeGraph(_tiles()), None), []
        tex._mapping = lambda uv, m, by_size: asked.append(by_size) or tx.Mapping(
            tile=(False, True), mirror=(True, False), channel=0, source=tx.OBJECT_XYZ)
        g = tex.convert(mat.MapRef(1), tx.COLOR)
        self.assertEqual(asked, [False])
        self.assertEqual(g.root.mask.mapping, tx.Mapping(source=tx.OBJECT_XYZ))
        self.assertEqual(g.issues, (
            "Tiles 'tl': planar object XYZ mapping, drawn with the UVs",
            "Tiles 'tl': tile off or mirror not converted: the pattern repeats",
            "Tiles 'tl': map channel 0 (vertex color) not imported: drawn on UV channel 1"))

    def test_real_world_scale(self):
        """Not measured on a Tiles: its size drawn as a tiling, with a line."""
        tex = tx.TexmapConverter(FakeGraph(_tiles()), None)
        tex._mapping = lambda uv, m, by_size: tx.Mapping(tiling=(2.0, 2.0), real_world=True)
        g = tex.convert(mat.MapRef(1), tx.COLOR)
        self.assertEqual(g.root.mask.mapping.tiling, (2.0, 2.0))
        self.assertEqual(g.issues, ("Tiles 'tl': real-world scale, its tiling in scene units not converted",))

    def test_what_is_left_out(self):
        """A line each, once, the layout drawn without it, exact, not counted."""
        plain = self._lines(_tiles())[0].root
        for values, what in (({"p4": 0.3}, "color variance 0.3"), ({"p8": 0.5}, "random shift"), ({"p9": 5}, "holes"),
                             ({"p13": 1.0}, "edge roughness"), ({"p15": 1}, "row edit"), ({"p16": 1}, "column edit"),
                             ({"mortar_map": 2}, "the mortar's map")):
            with self.subTest(what):
                g, lines, stats = self._lines(_tiles(**values), _bitmap(2))
                self.assertEqual(lines, ["Tiles 'tl': %s not converted" % what])
                self.assertEqual(g.root, plain)
                self.assertFalse(g.approximated)
                self.assertEqual(stats.peeled + stats.approximated + stats.unsupported, collections.Counter())
        g, lines, _stats = self._lines(_tiles(p4=0.3, p8=0.5, p9=5, p13=1.0, p15=1, p16=1, mortar_map=2), _bitmap(2))
        self.assertEqual((len(lines), len(set(lines)), g.root), (7, 7, plain))

    def test_fade_variance(self):
        """The tiles' side between two ends of the stored color, darker and lighter by TILES_FADE of the fade."""
        g, lines, stats = self._lines(_tiles(p12=0.5))
        tint = g.root.a
        self.assertIsInstance(tint, tx.TileTint)
        self.assertIs(tint.input, g.root.mask)
        s = 0.5 * tx.TILES_FADE
        self.close(tint.low, tuple(c * (1.0 - s) for c in TILE))
        self.close(tint.high, tuple(min(1.0, c * (1.0 + s)) for c in TILE))
        self.close(g.root.b.value, MORTAR)
        self.assertTrue(g.approximated)
        self.assertEqual((lines, stats.approximated), ([], collections.Counter({"Tiles": 1})))
        far = self._lines(_tiles(p12=50.0))[0].root.a
        self.assertEqual((far.low, far.high), ((0.0,) * 3, (1.0,) * 3), "within what a color holds")

    def test_fade_variance_in_a_data_input(self):
        g = self._lines(_tiles(p12=0.5), kind=tx.DATA)[0]
        mean, s = sum(TILE) / 3.0, 0.5 * tx.TILES_FADE
        self.close((g.root.a.low, g.root.a.high), (mean * (1.0 - s), mean * (1.0 + s)))

    def test_a_map_on_the_tiles(self):
        g, lines, _stats = self._lines(_tiles(tile_map=2), _bitmap(2))
        self.assertIsInstance(g.root.a, tx.Image)
        self.close(g.root.b.value, MORTAR)
        self.assertEqual((lines, g.approximated), ([], False))
        g = self._lines(_tiles(tile_map=2, p1=None), _bitmap(2))[0]
        self.assertIsInstance(g.root.a, tx.Image, "the hidden color is not needed")

    def test_a_map_on_the_tiles_with_a_fade(self):
        g, lines, stats = self._lines(_tiles(tile_map=2, p12=0.05), _bitmap(2))
        self.assertIsInstance(g.root.a, tx.Image)
        self.assertEqual(lines, ["Tiles 'tl': fade variance 0.05 over the tiles' map not converted"])
        self.assertTrue(g.approximated)
        self.assertEqual(stats.approximated, collections.Counter({"Tiles": 1}))

    def test_a_lost_map_on_the_tiles(self):
        """Never the tile's own color in its place; the mortar's map is not a stand-in either."""
        g, lines, _stats = self._lines(_tiles(tile_map=2, mortar_map=3), _noise(2), _bitmap(3))
        self.assertIsNone(g)
        self.assertIn("Tiles 'tl': its map Noise 'n' converts to nothing", lines)

    def test_all_mortar(self):
        """A count and a gap of 0 on one axis, or joints as wide as their period: the mortar's color alone."""
        for values in ({"p2": 0.0, "p6": 0.0}, {"p3": 0.0, "p5": 0.0}, {"p6": 13.0}, {"p5": 1e30}):
            with self.subTest(values):
                g, lines, _stats = self._lines(_tiles(**values))
                self.assertIsInstance(g.root, tx.Constant)
                self.close(g.root.value, MORTAR)
                self.assertEqual((lines, g.approximated), ([], False))

    def test_a_count_past_the_limit(self):
        g = self._lines(_tiles(p2=1e30, p6=0.0))[0]
        self.assertEqual(g.root.mask.count, (tx.TILES_COUNT_MAX, 5.0))

    def test_not_readable(self):
        """What cannot be read is named, never guessed: the first image below, or nothing."""
        for values, what in (({"p2": None}, "counts"), ({"p3": -1.0}, "counts"), ({"p5": math.nan}, "gaps"),
                             ({"p6": -0.5}, "gaps"), ({"p7": None}, "line shift"), ({"p0": None}, "colors"),
                             ({"p1": None}, "colors"), ({"p2": math.inf, "p5": None}, "counts and gaps")):
            line = "Tiles 'tl': %s not usable, the pattern not converted" % what
            with self.subTest(values):
                g, lines, stats = self._lines(_tiles(**values))
                self.assertIsNone(g)
                self.assertEqual(lines, [line, "Tiles 'tl': no bitmap below"])
                self.assertEqual(stats.unsupported, collections.Counter({"Tiles": 1}))
                g, lines, stats = self._lines(_tiles(mortar_map=2, **values), _bitmap(2))
                self.assertIsInstance(g.root, tx.Image)
                self.assertEqual((lines, g.approximated), ([line], True))
                self.assertEqual(stats.peeled, collections.Counter({"Tiles": 1}))

    def test_without_its_block(self):
        m = _tiles()
        m.legacy = {}
        g, lines, _stats = self._lines(m)
        self.assertIsNone(g)
        self.assertEqual(lines[0], "Tiles 'tl': counts and gaps and line shift and colors not usable, the pattern not "
                                   "converted")

    def test_data_mask_and_bump(self):
        """Each side the mean of its color, in a bump input under the Bump, as a Checker's sides."""
        means = (sum(TILE) / 3.0, sum(MORTAR) / 3.0)
        g = self._lines(_tiles(), kind=tx.DATA)[0]
        self.close((g.root.a.value, g.root.b.value), means)
        g = self._lines(_tiles(), kind=tx.BUMP)[0]
        self.assertIsInstance(g.root, tx.Bump)
        self.close((g.root.input.a.value, g.root.input.b.value), means)
        self.assertIsInstance(g.root.input.mask, tx.Tiles)
        self.assertEqual((g.issues, g.approximated), ((), False))
        mask = self._lines(_bw_mix(1, 2), _tiles(2))[0].root.mask
        self.close((mask.a.value, mask.b.value), means)
        self.assertIsInstance(mask.mask, tx.Tiles)

    def test_below_a_color_wrapper(self):
        """Below an RGB Tint in a float input the sides keep their channels, as a Checker's."""
        g = self._lines(_wtint(1, 2), _tiles(2), kind=tx.DATA)[0]
        self.assertIsInstance(g.root, tx.Tint)
        self.close((g.root.input.a.value, g.root.input.b.value), (TILE, MORTAR))

    def test_normal_slot(self):
        g, lines, stats = self._lines(_vnormal(1, 2), _tiles(2), kind=tx.NORMAL)
        self.assertIsNone(g)
        self.assertIn("Tiles 'tl': a pattern in a normal map's normal slot not converted", lines)
        self.assertEqual(stats.unsupported, collections.Counter())


class GammaOff(Checks):
    """A hard mask picks one side, the same decoded before or after: no Decode of its own, STORED below a Mix's."""

    def _root(self, *objects):
        tex = tx.TexmapConverter(FakeGraph(*objects), _table(), swatches=colors.GAMMA_OFF)
        return tex.convert(mat.MapRef(objects[0].index), tx.COLOR).root

    def test_at_a_color_root(self):
        root = self._root(_tiles())
        self.close(root.a.value, tuple(colors.srgb_to_linear(c) for c in TILE))
        self.close(root.b.value, tuple(colors.srgb_to_linear(c) for c in MORTAR))
        self.assertEqual(_decodes(root), [])

    def test_the_tint_is_of_the_stored_color(self):
        tint, s = self._root(_tiles(p12=0.4)).a, 0.4 * tx.TILES_FADE
        self.close(tint.low, tuple(colors.srgb_to_linear(c * (1.0 - s)) for c in TILE))
        self.close(tint.high, tuple(colors.srgb_to_linear(c * (1.0 + s)) for c in TILE))

    def test_below_a_mix_of_two_colors(self):
        mix = FakeMap(1, tx.MIX, {0: 0.5, 5: (0.9, 0.9, 0.9), 6: Ref(2)}, [2], cls="Mix")
        held = self.held(self._root(mix, _tiles(2, p12=0.4))).a
        self.assertIsInstance(held.mask, tx.Tiles)
        self.close(held.b.value, MORTAR, "as stored")
        self.close(held.a.low, tuple(c * (1.0 - 0.4 * tx.TILES_FADE) for c in TILE), "as stored")


if __name__ == "__main__":
    unittest.main()
