# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests of maxdrop/convert/texmaps/ on VRayDirt: the graphs of vray_utility_maps' ten, the formula they are drawn by
against the colors V-Ray renders, and the rule on made-up maps, no Blender.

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
    _bitmap, _bw_mix, _noise, _table, _vcolor, _vnormal, Checks, classids, colors, FakeGraph, FakeMap, FIXTURE_DIR,
    Fixture, mat, Ref, tx,
)

OPEN, CLOSED = tuple(c / 255 for c in (200, 100, 50)), tuple(c / 255 for c in (10, 20, 30))
# map: (distance in meters, inside, only local, its lines after "VRayDirt '<name>': ")
DIRTS = {
    "FixtureDirt": (0.1, False, False, ()),
    "FixtureDirtWide": (0.4, False, False, ()),
    "FixtureDirtUniform": (0.1, False, False, ("distribution 0 drawn as 1",)),
    "FixtureDirtFalloff": (0.04, False, False, ("falloff 1.5 drawn as a hard end",)),
    "FixtureDirtUniformFalloff": (0.1 / 1.5, False, False,
                                  ("distribution 0 drawn as 1", "falloff 0.5 drawn as a hard end")),
    "FixtureDirtGrazing": (0.1, False, False, ("distribution -5 drawn as 1",)),
    "FixtureDirtInner": (0.1, True, False, ()),
    "FixtureDirtInvert": (0.1, False, False, ()),
    "FixtureDirtSame": (0.1, False, True, ()),
    "FixtureDirtMaps": (0.075, False, False, ()),
}
APPROXIMATE = ("FixtureDirtUniform", "FixtureDirtFalloff", "FixtureDirtUniformFalloff", "FixtureDirtGrazing")
RADIUS = 10.0


def wall(q):
    """The cosine weighted share of the directions a high wall blocks at q radii from it."""
    return (math.acos(q) - q * math.sqrt(1.0 - q * q)) / math.pi if q < 1.0 else 0.0


def strip(x, reach=1.0, n=40):
    """wall over a strip of the sidecar, 0.02 radii wide at x radii, the hard end at reach radii."""
    return sum(wall((x - 0.01 + 0.02 * (k + 0.5) / n) / reach) for k in range(n)) / n


def wall_lines():
    """{map name: its [x, r, g, b] samples at a wall} of the sidecar."""
    with open(os.path.join(FIXTURE_DIR, "vray_utility_maps.measured.jsonl"), encoding="utf-8") as fh:
        return {d["name"]: d["samples"] for d in map(json.loads, fh) if d.get("corner") == "wall"}


def dirt(children=(), **params):
    """Map 1, a VRayDirt of radius 10 with an orange open side and a blue closed one."""
    p = {0: RADIUS, 12: (0.1, 0.2, 0.4), 13: (0.8, 0.4, 0.2)}
    p.update({int(k[1:]): v for k, v in params.items()})
    return FakeMap(1, tx.VRAY_DIRT, {k: v for k, v in p.items() if v is not None}, children, cls="VRayDirt", name="d")


def converter(*objects, swatches=colors.GAMMA_ON, meters=0.001, **more):
    return tx.TexmapConverter(FakeGraph(*objects), _table(), swatches=swatches, meters=meters, **more)


class FixtureDirts(Checks):
    @classmethod
    def setUpClass(cls):
        cls.f = Fixture("vray_utility_maps")

    @classmethod
    def tearDownClass(cls):
        cls.f.close()

    def mix(self, name):
        g = self.f.irs[name].textures["base_color"]
        n = self.held(g.root, name)
        self.assertIsInstance(n, tx.Mix, name)
        self.assertIsInstance(n.mask, tx.Occlusion, name)
        return g, n

    def test_each_map(self):
        for name, (distance, inside, local, lines) in DIRTS.items():
            with self.subTest(name):
                g, n = self.mix(name)
                self.assertIsInstance(n.mask.distance, tx.Constant)
                self.close(n.mask.distance.value, distance)
                self.assertEqual((n.mask.inside, n.mask.local), (inside, local))
                self.assertEqual(g.issues, tuple("VRayDirt %r: %s" % (name, line) for line in lines))
                self.assertEqual(g.approximated, name in APPROXIMATE)
                if name != "FixtureDirtMaps":
                    self.close(n.a.value, OPEN)
                    self.close(n.b.value, CLOSED)

    def test_the_sides_maps(self):
        """The unoccluded color's map at 100 % whole, the occluded one's at 50 % half its color."""
        _g, n = self.mix("FixtureDirtMaps")
        self.close(n.a.value, (0.2, 0.4, 0.8))
        self.assertIsInstance(n.b, tx.Mix)
        self.close(n.b.a.value, CLOSED)
        self.close(n.b.b.value, (0.0, 1.0, 0.0))
        self.assertEqual(n.b.factor, 0.5)
        self.assertIsNone(n.b.mask)

    def test_counted(self):
        self.assertNotIn("VRayDirt", self.f.tex.stats.peeled)
        self.assertEqual(self.f.tex.stats.approximated["VRayDirt"], len(APPROXIMATE))


class Formula(Checks):
    """The occlusion as Blender's node gives it, by its closed form at a wall, against V-Ray's strips (stored values)."""

    def differences(self, name):
        distance, _inside, _local, _lines = DIRTS[name]
        radius = 0.4 if name == "FixtureDirtWide" else 0.1
        return [abs(o + (c - o) * strip(x, distance / radius) - s)
                for x, *rgb in wall_lines()[name] for o, c, s in zip(OPEN, CLOSED, rgb)]

    def test_exact(self):
        for name in ("FixtureDirt", "FixtureDirtWide", "FixtureDirtInvert"):
            self.assertLess(max(self.differences(name)), 1 / 255, name)

    def test_approximate(self):
        """How far the approximate ones are off, in the mean of a line's 48 values and at worst."""
        for name, mean, worst in zip(APPROXIMATE, (0.0090, 0.0060, 0.0077, 0.0239), (0.043, 0.051, 0.054, 0.113)):
            with self.subTest(name):
                d = self.differences(name)
                self.assertAlmostEqual(sum(d) / len(d), mean, delta=0.0005)
                self.assertAlmostEqual(max(d), worst, delta=0.001)

    def test_the_reach_keeps_the_sum(self):
        """V-Ray's occlusion at a wall, integrated over the half sphere, summed over the distance from the wall: the
        same for a falloff as for a hard end at dirt_reach."""
        n = 60
        sines = [math.sqrt(1.0 - (i + 0.5) / n) * math.cos(math.pi * ((j + 0.5) / n - 0.5))  # cosine weighted
                 for i in range(n) for j in range(n)]
        steps = [(k + 0.5) / 200 for k in range(200)]
        for falloff in (0.5, 1.5, 4.0):
            soft = sum((1.0 - x / s) ** falloff for x in steps for s in sines if s > x) / len(sines) / 2.0 / 200
            hard = sum(wall(x / tx.dirt_reach(falloff)) for x in steps) / 200
            self.assertAlmostEqual(soft / hard, 1.0, delta=0.01, msg=str(falloff))
        self.assertEqual(tx.dirt_reach(0.0), 1.0)


class MadeUp(Checks):
    def graph(self, *objects, kind=tx.COLOR, **more):
        tex = converter(*objects, **more)
        return tex, tex.convert(mat.MapRef(1), kind)

    def peeled(self, tex, g, value=(0.8, 0.4, 0.2)):
        """The graph is the unoccluded color, counted as a peel."""
        self.assertIsInstance(g.root, tx.Constant)
        self.close(g.root.value, value)
        self.assertTrue(g.approximated)
        self.assertEqual(tex.stats.peeled, collections.Counter({"VRayDirt": 1}))
        self.assertEqual(tex.stats.approximated, collections.Counter())

    def test_what_is_not_drawn_is_named(self):
        nan = float("nan")
        for params, why in (({"p24": 1}, "mode 1 not converted"), ({"p24": 2}, "mode 2 not converted"),
                            ({"p24": 3}, "mode 3 not converted"), ({"p24": 7}, "mode 7 not converted"),
                            ({"p24": nan}, "mode nan not read"), ({"p0": 0.0}, "radius 0"), ({"p0": -2.0}, "radius -2"),
                            ({"p0": nan}, "radius nan not read"), ({"p0": float("inf")}, "radius inf not read"),
                            ({"p1": nan}, "distribution nan not read"), ({"p8": nan}, "falloff nan not read"),
                            ({"p8": -1.0}, "falloff -1 not converted"),
                            ({"p12": (0.0, nan, 0.0)}, "occluded color (0.0, nan, 0.0) not read"),
                            ({"p16": nan}, "occluded map amount nan not read"),
                            ({"p19": nan}, "unoccluded map amount nan not read"),
                            ({"p20": nan}, "radius map amount nan not read")):
            with self.subTest(why):
                tex, g = self.graph(dirt(**params))
                self.assertEqual(g.issues, ("VRayDirt 'd': %s: drawn as its unoccluded side" % why,))
                self.peeled(tex, g)

    def test_no_radius_is_a_peel_without_a_line(self):
        tex, g = self.graph(dirt(p0=None))
        self.assertEqual(g.issues, ())
        self.peeled(tex, g)

    def test_not_stored(self):
        """An older file stores no mode; what is not stored is what a new map has."""
        _tex, g = self.graph(dirt())
        self.assertEqual(g.root.mask, tx.Occlusion(tx.Constant(0.01)))
        self.assertEqual((g.issues, g.approximated), ((), False))
        _tex, g = self.graph(dirt(p24=4, p7=1))
        self.assertEqual(g.root.mask, tx.Occlusion(tx.Constant(0.01), True, True))
        _tex, g = self.graph(dirt(), meters=0.0254)
        self.close(g.root.mask.distance.value, RADIUS * 0.0254)

    def test_each_kind_of_input(self):
        """A color input mixes the sides' colors, a float input their means."""
        _tex, g = self.graph(dirt())
        self.assertEqual((g.root.a.value, g.root.b.value), ((0.8, 0.4, 0.2), (0.1, 0.2, 0.4)))
        _tex, g = self.graph(dirt(), kind=tx.DATA)
        self.close((g.root.a.value, g.root.b.value), (1.4 / 3.0, 0.7 / 3.0))
        self.assertIsInstance(g.root.mask, tx.Occlusion)
        for swatches in (colors.GAMMA_ON, colors.GAMMA_OFF):
            tex = converter(dirt(), _bw_mix(2, 1), swatches=swatches)
            g = tex.convert(mat.MapRef(2), tx.COLOR)
            masks = [n.mask for n in tx.ir._nodes(g.root) if isinstance(n, tx.Mix)]
            self.assertEqual(sum(isinstance(m, tx.Occlusion) for m in masks), 1, "below a mask too")
            self.assertEqual(tex.stats.peeled, collections.Counter())

    def test_a_bump_and_a_normal_stay_peeled(self):
        for kind in (tx.BUMP, tx.NORMAL):
            tex, g = self.graph(dirt([2], p17=Ref(2)), _bitmap(2), kind=kind)
            self.assertEqual(tx.first_image(g.root).name, "a.png")
            self.assertFalse(any(isinstance(n, tx.Occlusion) for n in tx.ir._nodes(g.root)))
            self.assertEqual((tex.stats.peeled, g.issues), (collections.Counter({"VRayDirt": 1}), ()))
        for kind in (tx.NORMAL, tx.COLOR):
            tex = converter(dirt([2], p17=Ref(2)), _bitmap(2), _vnormal(3, 1))
            g = tex.convert(mat.MapRef(3), kind)
            self.assertIsInstance(g.root.input if kind == tx.NORMAL else g.root, tx.Image)
        for kind in (tx.BUMP, tx.NORMAL):  # as the mask of a map there too, beside a data input that keeps its own
            tex = converter(dirt([2], p17=Ref(2)), _bitmap(2), _bw_mix(3, 1))
            self.assertTrue(any(isinstance(n, tx.Occlusion) for n in tx.ir._nodes(
                tex.convert(mat.MapRef(3), tx.DATA).root)))
            g = tex.convert(mat.MapRef(3), kind)
            self.assertFalse(any(isinstance(n, tx.Occlusion) for n in tx.ir._nodes(g.root)))
            self.assertEqual(tex.stats.peeled, collections.Counter({"VRayDirt": 1}))

    def test_a_displacement_stays_peeled(self):
        """The same map in a data input beside it keeps its occlusion, whichever is converted first."""
        maps = (dirt([2], p17=Ref(2)), _bitmap(2), _bw_mix(3, 1))
        for first in (True, False):
            tex, made = converter(*maps), {}
            for shaded in (first, not first):
                made[shaded] = tex.convert(mat.MapRef(3), tx.DATA, shaded=shaded)
            self.assertIsInstance(made[False].root.mask, tx.Image)
            self.assertTrue(made[False].approximated)
            self.assertIsInstance(made[True].root.mask.mask, tx.Occlusion)
            self.assertFalse(made[True].approximated)
        ir = mat.MaterialIR(0, "m", "VRayMtl", roughness=mat.Input(0.5, mat.MapRef(1)))
        ir.displacement = mat.Displacement(mat.MapRef(1), 0.0, 1.0, True, True, False)
        graphs = tx.texture_graphs(ir, converter(*maps))
        self.assertIsInstance(graphs["roughness"].root.mask, tx.Occlusion)
        self.assertIsInstance(graphs["displacement"].root, tx.Image)

    def test_the_worlds_map_is_its_unoccluded_side(self):
        """No surface is shaded there: the image a color input makes of the Bitmap itself, or the color."""
        for swatches in (colors.GAMMA_ON, colors.GAMMA_OFF):
            tex = converter(dirt([2], p17=Ref(2)), _bitmap(2), swatches=swatches)
            g = tex.convert(mat.MapRef(1), tx.COLOR, shaded=False)
            self.assertIsInstance(g.root, tx.Image)
            self.assertEqual(g.root, tex.convert(mat.MapRef(2), tx.COLOR).root)
            self.assertEqual((g.issues, g.approximated), ((), True))
            g = converter(dirt(), swatches=swatches).convert(mat.MapRef(1), tx.COLOR, shaded=False)
            self.assertIsInstance(g.root, tx.Constant)

    def test_a_displacement_without_one_shares_its_nodes(self):
        tex = converter(_bitmap(2), _bw_mix(3, 2))
        g = tex.convert(mat.MapRef(3), tx.DATA)
        self.assertIs(tex.convert(mat.MapRef(3), tx.DATA, shaded=False), g)
        self.assertIs(tex.convert(mat.MapRef(2), tx.DATA, shaded=False).root, tex.convert(mat.MapRef(2), tx.DATA).root)
        loop = FakeMap(1, tx.MIX, {0: 0.5, 6: Ref(1), 7: Ref(9)}, [1, 9], cls="Mix")
        self.assertFalse(converter(loop)._holds(1, tx.VRAY_DIRT), "a cycle and an object that is not there")

    def test_a_side_that_is_lost(self):
        """Never its own color in the lost map's place: the unoccluded side, or no graph when that is the lost one."""
        tex, g = self.graph(dirt([2], p14=Ref(2)), _noise(2))
        self.assertEqual(g.issues, ("Noise 'n': no bitmap below", "VRayDirt 'd': its map Noise 'n' converts to nothing"))
        self.peeled(tex, g)
        tex, g = self.graph(dirt([2], p17=Ref(2)), _noise(2))
        self.assertIsNone(g)
        self.assertEqual(tex.stats.peeled, collections.Counter())
        _tex, g = self.graph(dirt([2], p14=Ref(2), p15=0), _noise(2))
        self.assertIsInstance(g.root, tx.Mix, "switched off: the color")

    def test_a_side_by_its_amount(self):
        _tex, g = self.graph(dirt([2], p17=Ref(2), p19=25.0, p14=Ref(2), p16=140.0), _bitmap(2))
        self.assertEqual(g.root.a.factor, 0.25)
        self.assertIs(g.root.a.b, g.root.b)

    def test_the_radius_map(self):
        """radius x (1 + amount x (mean - 1)): a color folded, an image as nodes, the radius below it when the file is
        missing; a lost one leaves the radius."""
        _tex, g = self.graph(dirt([2], p9=Ref(2), p20=50.0), _vcolor(2, (0.3, 0.6, 0.6)))
        self.close(g.root.mask.distance.value, 0.01 * 0.75)
        _tex, g = self.graph(dirt([2], p9=Ref(2), p10=0), _vcolor(2, (0.3, 0.6, 0.6)))
        self.close(g.root.mask.distance.value, 0.01)
        tex, g = self.graph(dirt([2], p9=Ref(2), p20=50.0, p8=1.0), _bitmap(2))
        n = g.root.mask.distance
        self.assertEqual((n.a, n.factor, n.b.b), (tx.Constant(0.005), 0.5, tx.Constant(0.005)))
        self.assertIsInstance(n.b.a, tx.Image)
        self.assertEqual([i.name for i in tx.images(g.root)], ["a.png"])
        self.assertEqual(tx.channels(g.root), {1})
        tex, g = self.graph(dirt([2], p9=Ref(2)), _noise(2))
        self.close(g.root.mask.distance.value, 0.01)
        self.assertTrue(g.approximated)
        self.assertIn("VRayDirt 'd': its map Noise 'n' converts to nothing", g.issues)
        self.assertEqual(tex.stats.approximated, collections.Counter({"VRayDirt": 1}))
        tex, g = self.graph(dirt([2], p9=Ref(2)), _vcolor(2, (0.0, 0.0, 0.0)))
        self.assertEqual(g.issues, ("VRayDirt 'd': a radius of 0 by its map: drawn as its unoccluded side",))
        self.peeled(tex, g)
        for below in (_bitmap(2), _noise(2)):
            tex, g = self.graph(dirt([2], p0=-5.0, p9=Ref(2)), below)
            self.assertEqual(g.issues, ("VRayDirt 'd': radius -5: drawn as its unoccluded side",))
            self.peeled(tex, g)

    def test_its_output(self):
        m = dirt()
        part = FakeMap(41, (0x100, 0), superclass=classids.SC_TEXOUTPUT)
        part.legacy = {0: types.SimpleNamespace(get=lambda i, default=None: 0.5 if i == 0 else default,
                                                controller=lambda i: None)}
        m.parts = {1: part}
        _tex, g = self.graph(m)
        self.assertIsInstance(g.root, tx.Adjust)
        self.assertEqual(g.root.output.level, 0.5)
        self.assertIsInstance(g.root.input.mask, tx.Occlusion)

    def test_white_under_corona_in_every_input(self):
        for kind, white in ((tx.COLOR, (1.0,) * 3), (tx.DATA, 1.0), (tx.MASK, 1.0)):
            for swatches in (colors.GAMMA_ON, colors.GAMMA_OFF):
                tex, g = self.graph(dirt(p24=2), kind=kind, swatches=swatches, renderer=classids.CORONA_RENDERER)
                self.close(g.root.value, white)
                self.assertEqual((g.approximated, tex.stats.issues, tex.stats.peeled), (False, [], {}))


if __name__ == "__main__":
    unittest.main()
