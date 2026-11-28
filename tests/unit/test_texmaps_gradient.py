# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests of maxdrop/convert/texmaps/ on the Gradient map: a Color Ramp of its three colors (or a Mix of its sides by
two Remaps when a side is a map) on a Gradient leaf, by input kind, and the procedurals fixture's two Gradients
evaluated against their renderMap samples, no Blender.

    python -I -m unittest discover tests
"""
import collections
import json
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
from maxdrop_unit_tests.texmaps_support import (  # noqa: E402 (after the loader)
    _bitmap, _bw_mix, _decodes, _noise, _table, _tex, _vnormal, Checks, classids, colors, FakeGraph, FakeMap, FakeOld,
    Fixture, FIXTURE_DIR, mat, reader_materials, Ref, tx, UVGEN_OBJECT,
)

RED, GREEN, BLUE = (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)
GRID = 12


def _gradient(index=1, tiling=None, **params):
    """A Gradient (block 0 as params, p<id>=value) with a Placement part of that U / V tiling (None: none)."""
    p = {int(k[1:]): v for k, v in params.items()}
    children = [r.index for r in p.values() if isinstance(r, Ref) and r.index is not None]
    m = FakeMap(index, classids.GRADIENT, p, children, cls="Gradient", name="gd")
    if tiling is not None:
        m.parts = {0: reader_materials.Part(UVGEN_OBJECT, classids.STD_UVGEN, classids.SC_UVGEN, {},
                                            {0: FakeOld({tx.UV_U_TILING: tiling[0], tx.UV_V_TILING: tiling[1]})})}
    return m


def _rgb(v):
    return tuple(v[:3]) if isinstance(v, tuple) else (v,) * 3


def _lerp(a, b, f):
    return tuple(x + (y - x) * f for x, y in zip(a, b))


def _curve(points, x):
    """A polyline (x ascending) at x, flat past its ends: what a Remap and a Color Ramp's stops give."""
    if x <= points[0][0]:
        return _rgb(points[0][1])
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        if x <= x1:
            return _lerp(_rgb(y0), _rgb(y1), (x - x0) / (x1 - x0) if x1 > x0 else 1.0)
    return _rgb(points[-1][1])


def evaluate(n, u, v):
    """The RGB a texture graph of Constant, Gradient, Remap, Mix and ColorRamp nodes gives at UV (u, v): the
    builder's nodes in plain Python (a float socket on a color input is its mean)."""
    if isinstance(n, tx.Constant):
        return _rgb(n.value)
    if isinstance(n, tx.Gradient):
        return (tx.gradient_value(n, u, v),) * 3
    if isinstance(n, (tx.Remap, tx.ColorRamp)):
        x = sum(evaluate(n.input, u, v)) / 3.0
        return _curve(n.points if isinstance(n, tx.Remap) else n.stops, x)
    if isinstance(n, tx.Mix):
        f = n.factor if n.mask is None else sum(evaluate(n.mask, u, v)) / 3.0
        return _lerp(evaluate(n.a, u, v), evaluate(n.b, u, v), f)
    raise AssertionError("not evaluated: %r" % (n,))


class GradientRule(Checks):
    """Gradient (0x270, 0): block 0 colors 0 to 2, maps 3 to 5, their switches 6 to 8, 9 color2Pos, 10 gradientType
    (0 linear, 1 radial), 11 noiseAmount (the procedurals oracle)."""

    def test_class(self):
        self.assertEqual(classids.name_of(classids.SC_TEXMAP, classids.GRADIENT), "Gradient")
        self.assertIn(classids.GRADIENT, tx._KEEP)
        self.assertIn(classids.GRADIENT, tx.MASK_MIXES, "computed on the stored values with the gamma off")

    def test_linear_colors_a_color_ramp(self):
        """Three colors: a Color Ramp, color 3 at 0, color 2 at color2Pos, color 1 at 1, on a linear leaf; exact."""
        tex = _tex(_gradient(p0=RED, p1=GREEN, p2=BLUE, p9=0.3, p10=0))
        g = tex.convert(mat.MapRef(1), tx.COLOR)
        self.assertIsInstance(g.root, tx.ColorRamp)
        self.assertEqual([x for x, _c in g.root.stops], [0.0, 0.3, 1.0])
        self.close(tuple(c for _x, rgb in g.root.stops for c in rgb), BLUE + GREEN + RED)
        self.assertEqual(g.root.input, tx.Gradient(tx.Mapping(), tx.GRADIENT_LINEAR))
        self.assertFalse(g.approximated, "exact")
        self.assertEqual(g.issues, ())
        self.assertEqual((tex.stats.peeled, tex.stats.unsupported, tex.stats.approximated),
                         (collections.Counter(),) * 3)

    def test_defaults(self):
        """Without parameters: black at the top, grey at the middle, white at the bottom, linear."""
        g = _tex(_gradient()).convert(mat.MapRef(1), tx.DATA)
        self.assertEqual(g.root.stops, ((0.0, 1.0), (0.5, 0.5), (1.0, 0.0)))
        self.assertEqual(g.root.input.kind, tx.GRADIENT_LINEAR)

    def test_gradient_value(self):
        """Linear: v; radial: twice the distance from the tile center, past 1 at the corners; both on the placed UV
        (turned, then tiled), wrapped to the tile (not measured: no tiled plain Gradient in the fixture)."""
        linear, radial = tx.Gradient(), tx.Gradient(kind=tx.GRADIENT_RADIAL)
        for i in range(GRID):
            for j in range(GRID):
                u, v = (i + 0.5) / GRID, (j + 0.5) / GRID
                self.close(tx.gradient_value(linear, u, v), v, (i, j))
                self.close(tx.gradient_value(radial, u, v), 2.0 * math.hypot(u - 0.5, v - 0.5), (i, j))
        self.close(tx.gradient_value(radial, 0.0, 0.0), math.sqrt(2.0))
        tiled = tx.Gradient(tx.Mapping(tiling=(1.0, 2.0)))
        self.close(tx.gradient_value(tiled, 0.3, 0.375), 0.25, "y = 2 (v - 0.5) + 0.5 = 0.25")
        self.close(tx.gradient_value(tiled, 0.3, 0.875), 0.25, "the next tile: 1.25 wrapped")
        turned = tx.Gradient(tx.Mapping(angle=(0.0, 0.0, math.pi / 2)))
        self.close(tx.gradient_value(turned, 0.2, 0.5), 0.2, "W 90: along u")
        both = tx.Gradient(tx.Mapping(tiling=(2.0, 1.5), angle=(0.0, 0.0, math.pi / 4)))
        self.close(tx.gradient_value(both, 0.3, 0.6), 0.5 + 1.5 * math.sqrt(0.5) * (-0.2 + 0.1),
                   "a UVGen turns, then tiles (maxdrop-o53.3.12): 0.3939, not tiled first's 0.3232")

    def test_radial(self):
        g = _tex(_gradient(p9=0.6, p10=1)).convert(mat.MapRef(1), tx.COLOR)
        self.assertEqual(g.root.input.kind, tx.GRADIENT_RADIAL)
        self.assertEqual(g.issues, ())

    def test_a_side_map(self):
        """A map on a side: Mix(Mix(side 3, side 2) by x from 0 to color2Pos, side 1) by x from color2Pos to 1."""
        tex = _tex(_gradient(p0=RED, p2=BLUE, p4=Ref(2), p9=0.25), _bitmap(2))
        g = tex.convert(mat.MapRef(1), tx.COLOR)
        root = g.root
        self.assertIsInstance(root, tx.Mix)
        self.assertIsInstance(root.a, tx.Mix)
        self.close(root.a.a.value, BLUE, "side 3")
        self.assertIsInstance(root.a.b, tx.Image, "side 2, its map")
        self.close(root.b.value, RED, "side 1")
        self.assertEqual((root.a.mask.points, root.mask.points), (((0.0, 0.0), (0.25, 1.0)), ((0.25, 0.0), (1.0, 1.0))))
        self.assertIs(root.a.mask.input, root.mask.input, "one leaf")
        self.assertIsInstance(root.mask.input, tx.Gradient)
        self.assertFalse(g.approximated)

    def test_the_mix_chain_is_the_ramp(self):
        """The two forms give the same colors: the Mix chain of three constants by the Remaps equals the ColorRamp of
        them on a grid, linear and radial (past 1 at the corners)."""
        for kind in (tx.GRADIENT_LINEAR, tx.GRADIENT_RADIAL):
            with self.subTest(kind):
                ramp = _tex(_gradient(p0=RED, p1=GREEN, p2=BLUE, p9=0.3, p10=int(kind == tx.GRADIENT_RADIAL))).convert(
                    mat.MapRef(1), tx.COLOR).root
                leaf, (_x0, c3), (pos, c2), (_x1, c1) = ramp.input, *ramp.stops
                lower = tx.Mix(tx.Constant(c3), tx.Constant(c2), 0.0, tx.Remap(leaf, ((0.0, 0.0), (pos, 1.0))))
                chain = tx.Mix(lower, tx.Constant(c1), 0.0, tx.Remap(leaf, ((pos, 0.0), (1.0, 1.0))))
                for i in range(GRID):
                    for j in range(GRID):
                        u, v = (i + 0.5) / GRID, (j + 0.5) / GRID
                        self.close(evaluate(chain, u, v), evaluate(ramp, u, v), (i, j))
        g = _tex(_gradient(p1=GREEN, p4=Ref(2), p7=0), _bitmap(2)).convert(mat.MapRef(1), tx.COLOR)
        self.assertIsInstance(g.root, tx.ColorRamp, "map 2 off: its color")
        self.close(g.root.stops[1][1], GREEN)

    def test_a_lost_side_peels_to_another(self):
        tex = _tex(_gradient(p3=Ref(2), p5=Ref(3)), _noise(2), _bitmap(3))
        g = tex.convert(mat.MapRef(1), tx.COLOR)
        self.assertIsInstance(g.root, tx.Image)
        self.assertTrue(g.approximated)
        self.assertEqual(tex.stats.peeled, collections.Counter({"Gradient": 1}))

    def test_data_and_bump(self):
        """A data input: each stop the mean of its swatch; a bump input the Bump of the ramp of their heights."""
        g = _tex(_gradient(p0=RED, p1=GREEN, p2=(0.6, 0.6, 0.6))).convert(mat.MapRef(1), tx.DATA)
        self.close(tuple(c for _x, c in g.root.stops), (0.6, 1 / 3, 1 / 3))
        g = _tex(_gradient()).convert(mat.MapRef(1, 0.4), tx.BUMP)
        self.assertIsInstance(g.root, tx.Bump)
        self.assertIsInstance(g.root.input, tx.ColorRamp)
        self.close(g.root.strength, 0.4)

    def test_normal_slot(self):
        tex = _tex(_vnormal(1, 2), _gradient(2))
        self.assertIsNone(tex.convert(mat.MapRef(1), tx.NORMAL))
        self.assertIn("Gradient 'gd': a pattern in a normal map's normal slot not converted",
                      [r for _i, r in tex.stats.issues])
        self.assertEqual(tex.stats.unsupported, collections.Counter())

    def test_lines(self):
        """Noise is not converted; another type is drawn linear; color2Pos is kept a ramp's width from the ends, one
        not finite is 0.5 with a line."""
        g = _tex(_gradient(p11=0.4, p10=7, p9=1.0)).convert(mat.MapRef(1), tx.COLOR)
        self.assertEqual(g.root.input.kind, tx.GRADIENT_LINEAR)
        self.assertEqual(g.issues, ("Gradient 'gd': noise amount 0.4 not converted",
                                    "Gradient 'gd': type 7 drawn as linear"))
        self.close(g.root.stops[1][0], 1.0 - tx.GRADIENT_SPAN)
        g = _tex(_gradient(p9=-2.0)).convert(mat.MapRef(1), tx.COLOR)
        self.close(g.root.stops[1][0], tx.GRADIENT_SPAN)
        self.assertEqual(g.issues, ())
        g = _tex(_gradient(p9=float("nan"))).convert(mat.MapRef(1), tx.COLOR)
        self.close(g.root.stops[1][0], 0.5)
        self.assertEqual(g.issues, ("Gradient 'gd': color 2 position nan not converted: 0.5",))

    def test_tiling(self):
        g = _tex(_gradient(tiling=(2.0, 3.0))).convert(mat.MapRef(1), tx.COLOR)
        self.close(g.root.input.mapping.tiling, (2.0, 3.0))


class GammaOffGradient(Checks):
    """With the gamma off a Gradient interpolates the stored values (3ds Max does: the fixture's samples), shown
    decoded: in STORED under a Decode."""

    def test_at_a_color_root(self):
        tex = tx.TexmapConverter(FakeGraph(_gradient(p0=(0.5, 0.5, 0.5), p2=BLUE)), _table(),
                                 swatches=colors.GAMMA_OFF)
        root = tex.convert(mat.MapRef(1), tx.COLOR).root
        self.assertEqual(len(_decodes(root)), 1)
        ramp = self.held(root)
        self.assertIsInstance(ramp, tx.ColorRamp)
        self.close(ramp.stops[2][1], (0.5, 0.5, 0.5), "as stored")
        self.close(ramp.stops[0][1], BLUE)

    def test_as_a_mask(self):
        """As the mask of a Mix between black and white: the mean of the ramp of stored colors, decoded."""
        g40, g220 = (40 / 255,) * 3, (220 / 255,) * 3
        tex = tx.TexmapConverter(FakeGraph(_bw_mix(1, 2), _gradient(2, p0=g40, p2=g220)), _table(),
                                 swatches=colors.GAMMA_OFF)
        mask = tex.convert(mat.MapRef(1), tx.COLOR).root.mask
        self.assertIsInstance(mask, tx.Decode)
        self.assertTrue(mask.mean)
        self.assertIsInstance(mask.input, tx.ColorRamp)
        self.close(mask.input.stops[0][1], g220, "color 3 as stored")
        self.close(mask.input.stops[2][1], g40, "color 1 as stored")


class FixtureGradients(unittest.TestCase):
    """procedurals' two Gradients (gamma off): converted (never unsupported, peeled or approximated, no line), their
    graphs under the Decode evaluated on the 16 x 16 cells of their renderMap samples (stored values) within
    2 / 255. Its three Gradient Ramps stay without a rule."""

    def test_procedurals(self):
        with open(os.path.join(FIXTURE_DIR, "procedurals.maps.jsonl"), encoding="utf-8") as fh:
            samples = {d["name"]: d["samples"] for d in map(json.loads, fh) if d["name"].startswith("FixtureGradient")}
        self.assertEqual(sorted(samples), ["FixtureGradientLinear", "FixtureGradientRadial"])
        f = Fixture("procedurals")
        try:
            for counter in (f.tex.stats.unsupported, f.tex.stats.peeled, f.tex.stats.approximated):
                self.assertNotIn("Gradient", counter)
            self.assertFalse([r for _i, r in f.tex.stats.issues if r.startswith("Gradient '")])
            self.assertEqual(f.tex.stats.unsupported["Gradient Ramp"], 3, "Gradient Ramp has no rule (it left M6)")
            want = {"FixtureGradientLinear": (tx.GRADIENT_LINEAR, 0.3),
                    "FixtureGradientRadial": (tx.GRADIENT_RADIAL, 0.6)}
            for name, (kind, pos) in want.items():
                with self.subTest(name):
                    root = f.irs[name].textures["base_color"].root
                    self.assertIsInstance(root, tx.Decode)
                    ramp = root.input
                    self.assertIsInstance(ramp, tx.ColorRamp)
                    self.assertEqual(ramp.input, tx.Gradient(tx.Mapping(), kind))
                    self.assertAlmostEqual(ramp.stops[1][0], pos, 6)
                    worst = max(max(abs(a - b) for a, b in zip(evaluate(ramp, u, v), rgb))
                                for u, v, *rgb in samples[name])
                    self.assertLessEqual(worst, 2 / 255, "the worst cell")
        finally:
            f.close()


if __name__ == "__main__":
    unittest.main()
