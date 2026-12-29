# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests of maxdrop/convert/texmaps/ on the Gradient Ramp map: the graphs of the fixtures' thirteen ramps against
their renderMap samples, the positions and the weights the rule draws, and the rule on made-up maps, no Blender.

    python -I -m unittest discover tests
"""
import collections
import math
import os
import sys
import types
import unittest
from unittest import mock

_TESTS = "maxdrop_unit_tests"  # tests/unit as a package: its files share their support modules, alone or under discover
if _TESTS not in sys.modules:
    _tests = types.ModuleType(_TESTS)
    _tests.__path__ = [os.path.dirname(os.path.abspath(__file__))]
    sys.modules[_TESTS] = _tests
from maxdrop_unit_tests.texmaps_gradient_support import (  # noqa: E402 (after the loader)
    evaluate, line_samples, samples, sphere_samples,
)
from maxdrop_unit_tests.texmaps_support import (  # noqa: E402
    _bitmap, _bw_mix, _table, _tex, _vnormal, Checks, chunks, classids, colors, FakeGraph, FakeMap, FakeOld,
    Fixture, mat, reader_materials, tx, UVGEN_OBJECT,
)

RED, GREEN, BLUE = (0.8, 0.1, 0.1), (0.1, 0.7, 0.2), (0.1, 0.2, 0.9)
CUSTOM, ALL_EASE_IN, ALL_EASE_IN_OUT, ALL_EASE_OUT, ALL_LINEAR, ALL_SOLID = range(6)  # a ramp's interpolation
BOX, LINEAR, NORMAL_TYPE, RADIAL, SPIRAL = 1, 4, 6, 8, 9  # Gradient_Type
WORST = 2 / 255
# FixtureRampNoise (amount 0.25) against the ramp without noise MaxDrop draws, stored values: the worst sample, the mean
NOISE_WORST, NOISE_MEAN = 0.1294, 0.0348
# {fixture: {ramp: its position's kind}}: exact on every sample (none lies on a Solid step or on the spiral's seam)
PLAIN = {"procedurals": {"FixtureRampLinear": tx.GRADIENT_ACROSS, "FixtureRampRadial": tx.GRADIENT_RADIAL,
                         "FixtureRampTiled": tx.GRADIENT_ACROSS},
         "procedurals_more": {"FixtureRampEaseIn": tx.GRADIENT_ACROSS, "FixtureRampEaseInOut": tx.GRADIENT_ACROSS,
                              "FixtureRampEaseOut": tx.GRADIENT_ACROSS, "FixtureRampSolid": tx.GRADIENT_ACROSS,
                              "FixtureRampCustom": tx.GRADIENT_ACROSS, "FixtureRampBox": tx.GRADIENT_BOX,
                              "FixtureRampSpiral": tx.GRADIENT_SPIRAL, "FixtureRampMap": tx.GRADIENT_ACROSS}}


def _flag(color, position, interpolation=tx.RAMP_STRAIGHT, held=None):
    return reader_materials.RampFlag(color, position, interpolation, held)


THREE = (_flag(RED, 0.0), _flag(BLUE, 1.0), _flag(GREEN, 0.4))  # in stored order: the middle one last


def _position(root):
    """The leaf under a graph's Remaps, ColorRamp or first Mix."""
    n = root
    while isinstance(n, (tx.Mix, tx.ColorRamp, tx.Remap)):
        n = n.mask if isinstance(n, tx.Mix) else n.input
    return n


class FixtureRamps(unittest.TestCase):
    """The thirteen ramps of procedurals and procedurals_more (gamma off), under their Decode, against every renderMap
    sample (stored values): 256 of a 16 x 16 grid and, in procedurals_more, 64 on a line."""

    @classmethod
    def setUpClass(cls):
        cls.fixtures = {name: Fixture(name) for name in PLAIN}

    @classmethod
    def tearDownClass(cls):
        for f in cls.fixtures.values():
            f.close()

    def ramp(self, fixture, name):
        """The graph of map name under the Decode, which is all there is above it."""
        g = self.fixtures[fixture].irs[name].textures["base_color"]
        self.assertIsInstance(g.root, tx.Decode, name)
        self.assertFalse(g.root.mean, name)
        return g, g.root.input

    def off(self, node, cells, cosine=lambda x, y: None):
        return [max(abs(a - b) for a, b in zip(evaluate(node, x, y, cosine(x, y)), rgb)) for x, y, *rgb in cells]

    def test_exact(self):
        for fixture, ramps in PLAIN.items():
            grid, lines = samples(fixture), line_samples(fixture)
            for name, kind in ramps.items():
                with self.subTest(name):
                    g, node = self.ramp(fixture, name)
                    cells = grid[name] + lines.get(name, [])
                    self.assertEqual(len(cells), 256 + (64 if fixture == "procedurals_more" else 0))
                    self.assertLessEqual(max(self.off(node, cells)), WORST, "the worst sample")
                    self.assertEqual(_position(node).kind, kind)
                    self.assertEqual((g.approximated, g.issues), (False, ()))

    def test_normal_on_a_sphere(self):
        g, node = self.ramp("procedurals_more", "FixtureRampNormal")
        cells = sphere_samples("procedurals_more")["FixtureRampNormal"]
        self.assertEqual(len(cells), 256)
        worst = max(self.off(node, cells, lambda x, y: math.sqrt(1.0 - x * x - y * y)))
        self.assertLessEqual(worst, WORST)
        self.assertEqual(node.input, tx.Invert(tx.Facing(tx.PERPENDICULAR)))
        self.assertEqual((g.approximated, g.issues), (False, ()))

    def test_noise_is_left_out(self):
        name = "FixtureRampNoise"
        g, node = self.ramp("procedurals_more", name)
        off = self.off(node, samples("procedurals_more")[name])
        self.assertAlmostEqual(max(off), NOISE_WORST, 3)
        self.assertAlmostEqual(sum(off) / len(off), NOISE_MEAN, 3)
        self.assertEqual((g.approximated, g.issues),
                         (True, ("Gradient Ramp %r: noise amount 0.25 not converted" % name,)))

    def test_forms(self):
        """Linear: the Color Ramp alone; another interpolation: over a Remap; a flag's map: Mixes by Remaps."""
        for name in ("FixtureRampRadial", "FixtureRampTiled"):
            _g, node = self.ramp("procedurals", name)
            self.assertIsInstance(node.input, tx.Gradient)
            self.assertEqual(len(node.stops), 3)
        for name in ("FixtureRampEaseIn", "FixtureRampSolid", "FixtureRampCustom"):
            _g, node = self.ramp("procedurals_more", name)
            self.assertIsInstance(node, tx.ColorRamp)
            self.assertIsInstance(node.input, tx.Remap)
            self.assertEqual([round(p, 6) for p, _c in node.stops], [0.0, 0.37, 1.0])
        _g, node = self.ramp("procedurals_more", "FixtureRampMap")
        self.assertIsInstance(node.a.b.mask, tx.Checker, "the middle flag's map")

    def test_stats(self):
        for name, noisy in (("procedurals", 0), ("procedurals_more", 1)):
            stats = self.fixtures[name].tex.stats
            self.assertNotIn("Gradient Ramp", stats.unsupported)
            self.assertNotIn("Gradient Ramp", stats.peeled)
            self.assertEqual(stats.approximated["Gradient Ramp"], noisy)
            self.assertEqual(len([r for _i, r in stats.issues if r.startswith("Gradient Ramp")]), noisy)


class Values(Checks):
    def test_positions(self):
        """gradient_value of a ramp's kinds at points worked out by hand, on the UV turned, then tiled."""
        want = {tx.GRADIENT_ACROSS: (((0.25, 0.9), 0.25), ((1.25, 0.0), 0.25)),
                tx.GRADIENT_BOX: (((0.5, 0.5), 0.0), ((0.75, 0.5), 0.5), ((0.4, 0.1), 0.8), ((1.0, 0.3), 1.0)),
                tx.GRADIENT_SPIRAL: (((0.5, 0.9), 0.0), ((0.1, 0.5), 0.25), ((0.5, 0.1), 0.5), ((0.9, 0.5), 0.75),
                                     ((0.7, 0.7), 0.875))}
        for kind, points in want.items():
            for (u, v), x in points:
                with self.subTest(kind, uv=(u, v)):
                    self.close(tx.gradient_value(tx.Gradient(tx.Mapping(), kind), u, v), x)
        turned = tx.Mapping(tiling=(2.0, 1.0), angle=(0.0, 0.0, math.pi / 2))
        self.close(tx.gradient_value(tx.Gradient(turned, tx.GRADIENT_ACROSS), 0.5, 0.4), 0.7)

    def test_weights(self):
        """The formulas of docs/FORMAT.md at their known points; each weight runs from 0 to 1 and never falls."""
        self.close(tx.ramp_weight(tx.EASE_IN, 0.5), 0.35)
        self.close(tx.ramp_weight(tx.EASE_OUT, 0.5), 0.65)
        for t, w in ((1 / 3, 0.4), (0.5, 0.5), (2 / 3, 0.6)):
            self.close(tx.ramp_weight(tx.EASE_IN_OUT, t), w)
        self.close(tx.ramp_weight(tx.RAMP_STRAIGHT, 0.3), 0.3)
        self.close(tx.ramp_weight(tx.RAMP_SOLID, 0.9), 0.0)
        for code in (tx.EASE_IN, tx.EASE_IN_OUT, tx.EASE_OUT, tx.RAMP_STRAIGHT):
            ws = [tx.ramp_weight(code, k / 300) for k in range(301)]
            self.close((ws[0], ws[-1]), (0.0, 1.0))
            self.assertEqual(ws, sorted(ws))

    def test_polylines(self):
        """An eased segment's points stay within 1 / 255 of its weight, their positions ascending."""
        for code in (tx.EASE_IN, tx.EASE_IN_OUT, tx.EASE_OUT, tx.RAMP_STRAIGHT):
            points = tx._segment(tx.maps_ramp._Flag(0.2, RED, None, code), 0.6)
            self.assertEqual((points[0], points[-1]), ((0.2, 0.0), (0.6, 1.0)))
            xs = [x for x, _w in points]
            self.assertTrue(all(a < b for a, b in zip(xs, xs[1:])))
            curve = tx.Remap(tx.Gradient(tx.Mapping(), tx.GRADIENT_ACROSS), points)
            for k in range(1, 1000):
                with self.subTest(code=code, t=k / 1000):
                    self.assertAlmostEqual(evaluate(curve, 0.2 + 0.4 * k / 1000, 0.5)[0],
                                           tx.ramp_weight(code, k / 1000), delta=1 / 255)

    def test_solid_step(self):
        """A solid segment holds its color up to GRADIENT_SPAN before the next flag, half the way when that is less."""
        for end, last in ((0.6, 0.6 - tx.GRADIENT_SPAN), (0.2004, 0.2002)):
            points = tx._segment(tx.maps_ramp._Flag(0.2, RED, None, tx.RAMP_SOLID), end)
            self.assertEqual([w for _x, w in points], [0.0, 0.0, 1.0])
            self.assertAlmostEqual(points[1][0], last)


class Rule(Checks):
    """The rule on a made-up ramp: the reader's answer is patched, the rest is as in a file."""

    def convert(self, *flags, interpolation=ALL_LINEAR, issues=(), others=(), kind=tx.COLOR, refused=None,
                swatches=None, uvgen=None, **old):
        """(converter, graph) of ramp 1 with these flags; old: p<index>=value of its old block."""
        m = self.ramp_map(uvgen, **old)
        m.children = [f.map for f in flags if f.map is not None] + [o.index for o in others if o.index > 9]
        tex = _tex(m, *others) if swatches is None else tx.TexmapConverter(FakeGraph(m, *others), _table(),
                                                                           swatches=swatches)
        with self.reads(reader_materials.GradientRamp(interpolation, flags, issues), refused):
            return tex, tex.convert(mat.MapRef(1), kind)

    @staticmethod
    def ramp_map(uvgen=None, **old):
        m = FakeMap(1, classids.GRADIENT_RAMP, cls="Gradient Ramp", name="gr")
        values = {0: LINEAR, 1: 0.0, 10: 1}
        values.update({int(k[1:]): v for k, v in old.items()})
        m.legacy = {1: FakeOld({k: v for k, v in values.items() if v is not None})}
        if uvgen is not None:
            m.parts = {0: reader_materials.Part(UVGEN_OBJECT, classids.STD_UVGEN, classids.SC_UVGEN, {},
                                                {0: FakeOld(uvgen)})}
        return m

    @staticmethod
    def reads(ramp, refused=None):
        return mock.patch.object(reader_materials, "gradient_ramp", return_value=ramp,
                                 side_effect=None if refused is None else chunks.ChunkError(refused))

    def test_linear_flags_are_a_color_ramp_by_position(self):
        tex, g = self.convert(*THREE)
        self.assertIsInstance(g.root, tx.ColorRamp)
        self.assertEqual(g.root.input, tx.Gradient(tx.Mapping(), tx.GRADIENT_ACROSS))
        self.assertEqual(g.root.stops, ((0.0, RED), (0.4, GREEN), (1.0, BLUE)))
        self.assertEqual((g.approximated, g.issues, tex.stats.issues), (False, (), []))

    def test_each_type_gives_its_position(self):
        for number, kind in ((BOX, tx.GRADIENT_BOX), (LINEAR, tx.GRADIENT_ACROSS), (RADIAL, tx.GRADIENT_RADIAL),
                             (SPIRAL, tx.GRADIENT_SPIRAL)):
            _t, g = self.convert(*THREE, p0=number, uvgen={2: 2.0, 3: 3.0})
            self.assertEqual(g.root.input.kind, kind)
            self.close(g.root.input.mapping.tiling, (2.0, 3.0))

    def test_the_ramps_interpolation_rules_unless_custom(self):
        flags = (_flag(RED, 0.0, tx.RAMP_SOLID), _flag(BLUE, 1.0, tx.EASE_IN), _flag(GREEN, 0.4, tx.EASE_OUT))
        self.assertIsInstance(self.convert(*flags)[1].root.input, tx.Gradient, "Linear for all")

        def at(g, u):
            return evaluate(g.root, u, 0.5)

        def mixed(a, b, w):
            return tuple(x + (y - x) * w for x, y in zip(a, b))
        _t, g = self.convert(*flags, interpolation=CUSTOM)
        for u in (0.05, 0.2, 0.39):
            self.close(at(g, u), RED, "solid up to the next flag by position")
        for t in (0.1, 0.5, 0.9):
            for a, b in zip(at(g, 0.4 + 0.6 * t), mixed(GREEN, BLUE, tx.ramp_weight(tx.EASE_OUT, t))):
                self.assertAlmostEqual(a, b, delta=1 / 255)
        _t, g = self.convert(*flags, interpolation=ALL_EASE_IN)
        for a, b in zip(at(g, 0.2), mixed(RED, GREEN, 0.35)):
            self.assertAlmostEqual(a, b, delta=1 / 255)
        _t, g = self.convert(_flag(RED, 0.0, 3), _flag(GREEN, 1.0, 0), interpolation=CUSTOM)
        self.assertIsInstance(g.root.input, tx.Gradient, "the last flag has no way to go")

    def test_colors_held_past_the_ends(self):
        for interpolation in (ALL_LINEAR, ALL_EASE_IN, ALL_SOLID):
            _t, g = self.convert(_flag(RED, 0.25), _flag(GREEN, 0.5), interpolation=interpolation)
            self.close(evaluate(g.root, 0.1, 0.5), RED)
            self.close(evaluate(g.root, 0.9, 0.5), GREEN)

    def test_a_flags_map_takes_its_colors_place(self):
        """The chain gives what the Color Ramp gives where the map is the flag's color; the map is in it."""
        for interpolation in (ALL_LINEAR, ALL_EASE_IN_OUT, ALL_SOLID):
            with self.subTest(interpolation):
                _t, plain = self.convert(*THREE, interpolation=interpolation)
                tex, g = self.convert(THREE[0], THREE[1], _flag(RED, 0.4, held=2), interpolation=interpolation,
                                      others=(_bitmap(2),))
                self.assertIsInstance(g.root.a.b, tx.Image)
                self.close((g.root.a.a.value, g.root.b.value), (RED, BLUE))
                self.assertIs(g.root.mask.input, g.root.a.mask.input, "one leaf")
                self.assertEqual((g.approximated, g.issues, tex.stats.approximated), (False, (), {}))
                chain = tx.Mix(tx.Mix(g.root.a.a, tx.Constant(GREEN), 0.0, g.root.a.mask), g.root.b, 0.0, g.root.mask)
                for k in range(200):
                    for a, b in zip(evaluate(chain, k / 200, 0.5), evaluate(plain.root, k / 200, 0.5)):
                        self.assertAlmostEqual(a, b, delta=1e-6)

    def test_a_flags_map_that_converts_to_nothing(self):
        dent = FakeMap(2, classids.DENT, cls="Dent", name="dn")
        tex, g = self.convert(THREE[0], THREE[1], _flag(GREEN, 0.4, held=2), others=(dent,))
        self.assertEqual(g.root.stops[1], (0.4, GREEN), "the flag's color")
        self.assertTrue(g.approximated)
        self.assertEqual(tex.stats.approximated, collections.Counter({"Gradient Ramp": 1}))
        self.assertIn("Gradient Ramp 'gr': its map Dent 'dn' converts to nothing", g.issues)

    def test_flags_at_one_position(self):
        """The same flag twice (seen in local files) is one; two different ones are not drawn: which comes first is not
        measured. An interpolation of their own makes two flags different only where it is in force."""
        _t, g = self.convert(*THREE, _flag(RED, 0.0))
        self.assertEqual(g.root.stops, ((0.0, RED), (0.4, GREEN), (1.0, BLUE)))
        _t, g = self.convert(*THREE, _flag(RED, 0.0, tx.EASE_IN))
        self.assertEqual(len(g.root.stops), 3)
        why = "Gradient Ramp 'gr': two different flags at one position not converted"
        _t, g = self.convert(*THREE, _flag(BLUE, 1.0, tx.EASE_IN), interpolation=CUSTOM)
        self.assertEqual(g.root.stops, ((0.0, RED), (0.4, GREEN), (1.0, BLUE)), "at the last position none is")
        for extra, interpolation in ((_flag(BLUE, 0.4), ALL_LINEAR), (_flag(GREEN, 0.4, tx.EASE_IN), CUSTOM)):
            tex, g = self.convert(*THREE, extra, interpolation=interpolation)
            self.assertIsNone(g)
            self.assertEqual([r for _i, r in tex.stats.issues], [why, "Gradient Ramp 'gr': no bitmap below"])
        _t, g = self.convert(_flag(RED, 0.5), _flag(RED, 0.5))
        self.close(g.root.value, RED, "one flag: its color")

    def test_left_to_the_image_below(self):
        """Another type, a ramp the reader refuses, 33 flags: a line, then today's result with and without an image."""
        many = tuple(_flag(RED, k / 32) for k in range(33))
        types_ = [((THREE, None, {"p0": k}), "type %d not converted" % k) for k in (0, 2, 3, 5, 7, 10, 11, 12)]
        cases = types_ + [((THREE, None, {"p0": None}), "type None not converted"),
                          ((THREE, "the gradient ramp at object 1: 1 flags", {}),
                           "the gradient ramp at object 1: 1 flags"),
                          ((many, None, {}), "33 flags not converted: a Color Ramp holds 32")]
        for (flags, refused, old), why in cases:
            with self.subTest(why):
                tex, g = self.convert(*flags, refused=refused, **old)
                self.assertIsNone(g)
                self.assertEqual([r for _i, r in tex.stats.issues],
                                 ["Gradient Ramp 'gr': " + why, "Gradient Ramp 'gr': no bitmap below"])
                self.assertEqual(tex.stats.unsupported, collections.Counter({"Gradient Ramp": 1}))
                tex, g = self.convert(*flags, refused=refused, others=(_bitmap(10),), **old)
                self.assertIsInstance(g.root, tx.Image)
                self.assertEqual((g.approximated, g.issues), (True, ("Gradient Ramp 'gr': " + why,)))
                self.assertEqual(tex.stats.peeled, collections.Counter({"Gradient Ramp": 1}))
        _t, g = self.convert(*many[:32])
        self.assertEqual(len(g.root.stops), 32)

    def test_many_curved_flags_stay_within_the_curves_points(self):
        """Every curve of 32 flags, and of 32 with one wide way, has at most MAX_CURVE_SAMPLES points, in order, and
        still bends: within 2 / 255 of the weights."""
        spread = tuple(k / 31 for k in range(32))
        for positions in (spread, tuple(p / 10 for p in spread[:-1]) + (1.0,)):
            for interpolation, code in ((ALL_EASE_IN, tx.EASE_IN), (ALL_EASE_IN_OUT, tx.EASE_IN_OUT),
                                        (ALL_EASE_OUT, tx.EASE_OUT), (ALL_SOLID, tx.RAMP_SOLID)):
                _t, g = self.convert(*(_flag((p,) * 3, p) for p in positions), interpolation=interpolation)
                xs = [x for x, _y in g.root.input.points]
                self.assertLessEqual(len(xs), tx.MAX_CURVE_SAMPLES)
                self.assertEqual(xs, sorted(xs))
                for a, b in zip(positions, positions[1:]):
                    for t in (0.1, 0.5, 0.9):
                        want = a + (b - a) * tx.ramp_weight(code, t)
                        self.assertAlmostEqual(evaluate(g.root, a + (b - a) * t, 0.5)[0], want, delta=WORST)

    def test_noise(self):
        tex, g = self.convert(*THREE, p1=0.1)
        self.assertIsInstance(g.root, tx.ColorRamp)
        self.assertEqual((g.approximated, g.issues), (True, ("Gradient Ramp 'gr': noise amount 0.1 not converted",)))
        self.assertEqual(tex.stats.approximated, collections.Counter({"Gradient Ramp": 1}))

    def test_what_a_controller_met_is_a_line(self):
        _t, g = self.convert(*THREE, issues=("flag 1's color at frame 0 (controller 9): why",))
        self.assertEqual((g.approximated, g.issues),
                         (True, ("Gradient Ramp 'gr': flag 1's color at frame 0 (controller 9): why",)))

    def test_normal_takes_no_uv(self):
        """The Normal type reads the facing ratio: 1 facing the viewer; a placement no UV could draw has no line."""
        _t, g = self.convert(*THREE, p0=NORMAL_TYPE, uvgen={2: 2.0})
        self.assertEqual(g.root.input, tx.Invert(tx.Facing(tx.PERPENDICULAR)))
        self.assertEqual(tx.channels(g.root), set())
        self.close(evaluate(g.root, 0.0, 0.0, 1.0), BLUE)
        self.close(evaluate(g.root, 0.0, 0.0, 0.4), GREEN)

    def test_data_mask_and_bump(self):
        _t, g = self.convert(*THREE, kind=tx.DATA)
        self.close(tuple(c for _x, c in g.root.stops), tuple(sum(c) / 3 for c in (RED, GREEN, BLUE)))
        _t, g = self.convert(*THREE, kind=tx.BUMP)
        self.assertIsInstance(g.root, tx.Bump)
        self.assertIsInstance(g.root.input, tx.ColorRamp)

    def test_normal_slot(self):
        tex = _tex(_vnormal(5, 1), self.ramp_map())
        with self.reads(reader_materials.GradientRamp(ALL_LINEAR, THREE, ())):
            self.assertIsNone(tex.convert(mat.MapRef(5), tx.NORMAL))
        self.assertIn("Gradient Ramp 'gr': a pattern in a normal map's normal slot not converted",
                      [r for _i, r in tex.stats.issues])
        self.assertEqual(tex.stats.unsupported, collections.Counter())

    def test_gamma_off_interpolates_the_stored_colors(self):
        _t, g = self.convert(*THREE, swatches=colors.GAMMA_OFF)
        self.assertEqual(self.held(g.root).stops, ((0.0, RED), (0.4, GREEN), (1.0, BLUE)))
        tex = tx.TexmapConverter(FakeGraph(_bw_mix(5, 1), self.ramp_map()), _table(), swatches=colors.GAMMA_OFF)
        with self.reads(reader_materials.GradientRamp(ALL_LINEAR, THREE, ())):
            mask = tex.convert(mat.MapRef(5), tx.COLOR).root.mask
        self.assertIsInstance(mask, tx.Decode)
        self.assertTrue(mask.mean)
        self.assertIsInstance(mask.input, tx.ColorRamp)

    def test_a_long_chain_stays_within_the_graphs_size(self):
        """32 flags with an image each are drawn; with a map of 7 nodes each the graph is cut down to its first image."""
        flags = tuple(_flag(RED, k / 31, held=2) for k in range(32))
        _t, g = self.convert(*flags, others=(_bitmap(2),))
        self.assertLessEqual(tx.tree_size(g.root), tx.MAX_NODES)
        self.assertIsInstance(g.root, tx.Mix)
        self.assertEqual(g.issues, ())
        _t, g = self.convert(*flags, others=(_bw_mix(2, 3), _bw_mix(3, 4), _bitmap(4)))
        self.assertIsInstance(g.root, tx.Image)
        self.assertEqual(g.issues, ("map 1: graph of more than 256 nodes cut down to its first image",))


if __name__ == "__main__":
    unittest.main()
