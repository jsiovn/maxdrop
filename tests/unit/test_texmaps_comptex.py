# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests of maxdrop/convert/texmaps/ on VRayCompTex: vray_utility_maps' ten against the colors V-Ray renders, and the
rule on made-up maps, no Blender.

    python -I -m unittest discover tests
"""
import collections
import importlib
import json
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
    _bitmap, _bw_mix, _cbitmap, _noise, _table, _vnormal, Checks, classids, colors, FakeGraph, FakeMap, FIXTURE_DIR,
    Fixture, mat, Ref, tx,
)

A, B, ALPHA = (0.8, 0.4, 0.1), (0.25, 0.5, 0.75), 0.7  # the fixture's sources; ALPHA: B's
# map: its color, as the stored values (docs/FORMAT.md's table on A and B)
COMPS = {
    "FixtureComp0": (1.05, 0.9, 0.85),
    "FixtureComp1": (0.55, -0.1, -0.65),
    "FixtureComp2": (0.55, 0.1, 0.65),
    "FixtureComp3": (0.2, 0.2, 0.075),
    "FixtureComp4": (3.2, 0.8, 0.1 / 0.75),
    "FixtureComp5": (0.25, 0.4, 0.1),
    "FixtureComp6": (0.8, 0.5, 0.75),
    "FixtureComp9": (0.415, 0.47, 0.555),
    "FixtureComp10": (0.49, 0.62, 0.78),
    "FixtureCompHalf": (0.925, 0.65, 0.475),
}
BELOW = "VRayCompTex %r: operator %d: the material's color below it not converted"


def value(node):
    """The color of a graph without an image."""
    if isinstance(node, tx.Constant):
        return node.value if isinstance(node.value, tuple) else (node.value,) * 3
    if isinstance(node, tx.Mix):
        a, b = value(node.a), value(node.b)
        f = node.factor if node.mask is None else sum(value(node.mask)) / 3.0
        return tuple(x + (y - x) * f for x, y in zip(a, b))
    return tx.blend_value(node.op, value(node.a), value(node.b), node.gamma)


def stored(rgb):
    """What a gamma-off scene holds of a color shown decoded; the curve's straight part goes on below 0."""
    return tuple(12.92 * c if c < 0.0 else colors.linear_to_srgb(c) for c in rgb)


def sidecar():
    """{map name: the color V-Ray renders}: its alpha is 1 - (what a white light material shows - a black one), and the
    black one shows color x alpha."""
    out = {}
    with open(os.path.join(FIXTURE_DIR, "vray_utility_maps.measured.jsonl"), encoding="utf-8") as fh:
        for d in map(json.loads, fh):
            if d.get("name", "").startswith("FixtureComp"):
                alphas = [1.0 - (w - b) for w, b in zip(d["white"], d["black"])]
                out[d["name"]] = tuple(b / a for b, a in zip(d["black"], alphas))
    return out


def comp(op, a=2, b=3, multiplier=None, index=1):
    p = {0: Ref(a), 1: Ref(b), 2: op, 3: multiplier}
    return FakeMap(index, tx.VRAY_COMP_TEX, {k: v for k, v in p.items() if v is not None},
                   [i for i in (a, b) if i is not None], cls="VRayCompTex", name="c")


def vcolor(index, rgb, alpha=1.0):
    return FakeMap(index, classids.VRAY_COLOR, {5: rgb, 3: alpha}, cls="VRayColor", name="v%d" % index)


class FixtureComps(Checks):
    @classmethod
    def setUpClass(cls):
        cls.f = Fixture("vray_utility_maps")

    @classmethod
    def tearDownClass(cls):
        cls.f.close()

    def test_each_color_is_v_rays(self):
        measured = sidecar()
        self.assertEqual(set(measured), set(COMPS))
        for name, want in COMPS.items():
            with self.subTest(name):
                ours = stored(value(self.f.irs[name].textures["base_color"].root))
                self.close(ours, want)
                for c, m in zip(ours, measured[name]):
                    self.assertAlmostEqual(c, m, delta=1 / 255)

    def test_the_lines(self):
        """The material's color under operators 1 and 2; a VRayColor's alpha where it is not used: A's never is."""
        for name in COMPS:
            with self.subTest(name):
                g = self.f.irs[name].textures["base_color"]
                op = {"FixtureComp1": 1, "FixtureComp2": 2}.get(name)
                self.assertEqual([i for i in g.issues if "VRayCompTex" in i], [BELOW % (name, op)] if op else [])
                self.assertEqual(g.approximated, op is not None)
                alphas = [round(float(i.split()[3]), 6) for i in g.issues if "alpha" in i]
                self.assertEqual(alphas, [0.4] if name in ("FixtureComp9", "FixtureComp10") else [0.4, ALPHA])

    def test_counted(self):
        stats = self.f.tex.stats
        self.assertNotIn("VRayCompTex", stats.unsupported)
        self.assertNotIn("VRayCompTex", stats.peeled)
        self.assertEqual(stats.approximated["VRayCompTex"], 2)


class MadeUp(Checks):
    def graph(self, *objects, kind=tx.COLOR, swatches=colors.GAMMA_ON, **more):
        tex = tx.TexmapConverter(FakeGraph(*objects), _table(), swatches=swatches, **more)
        return tex, tex.convert(mat.MapRef(1), kind)

    def test_what_is_not_converted_shows_the_first_image(self):
        for m, why, more in ((comp(7), "operator 7 not converted", {}), (comp(8), "operator 8 not converted", {}),
                             (comp(12), "operator 12 not converted", {}), (comp(-1), "operator -1 not converted", {}),
                             (comp(None), "operator None not converted", {}),
                             (comp(0, b=None), "source B not set", {}), (comp(9, a=None, b=2), "source A not set", {}),
                             (comp(3), "not converted in a scene that renders with Corona",
                              {"renderer": classids.CORONA_RENDERER})):
            line = "VRayCompTex 'c': " + why
            with self.subTest(line):
                tex, g = self.graph(m, _bitmap(2), vcolor(3, B), **more)
                self.assertIsInstance(g.root, tx.Image)
                self.assertEqual((g.issues, g.approximated), ((line,), True))
                self.assertEqual((tex.stats.peeled, tex.stats.approximated), ({"VRayCompTex": 1}, {}))
                tex, g = self.graph(m, vcolor(2, A), vcolor(3, B), **more)
                self.assertIsNone(g)
                self.assertEqual((tex.stats.issues, tex.stats.unsupported), ([(1, line)], {"VRayCompTex": 1}))

    def test_the_worlds_map_is_its_first_image(self):
        """No surface is shaded there (convert's shaded): the image a color input makes of the Bitmap itself, with a line,
        also from below a VRayDirt; without an image no graph."""
        line = "VRayCompTex 'c': not converted in the World"
        dirt = FakeMap(4, tx.VRAY_DIRT, {0: 10.0, 17: Ref(2)}, [2], cls="VRayDirt", name="d")
        for swatches in (colors.GAMMA_ON, colors.GAMMA_OFF):
            for m in (comp(0), comp(9, 3, 2), comp(3, 4, 3), comp(7)):
                with self.subTest(linear=swatches.linear, op=m.param(2, 0)):
                    tex = tx.TexmapConverter(FakeGraph(m, _bitmap(2), vcolor(3, B), dirt), _table(), swatches=swatches)
                    g = tex.convert(mat.MapRef(1), tx.COLOR, shaded=False)
                    self.assertIsInstance(g.root, tx.Image)
                    self.assertEqual(g.root, tex.convert(mat.MapRef(2), tx.COLOR).root)
                    self.assertEqual((g.issues, g.approximated), ((line,), True))
                    self.assertEqual((tex.stats.peeled, tex.stats.approximated), ({"VRayCompTex": 1}, {}))
            tex = tx.TexmapConverter(FakeGraph(comp(0), vcolor(2, A), vcolor(3, B)), _table(), swatches=swatches)
            self.assertIsNone(tex.convert(mat.MapRef(1), tx.COLOR, shaded=False))
            self.assertEqual(tex.stats.issues, [(1, line)])

    def test_on_a_dome(self):
        """What the Bitmap itself gives as a dome light's texture, after the line."""
        lights = importlib.import_module("maxdrop_convert_test.convert.lights")
        textures = types.SimpleNamespace(find=lambda path, resolved: path)
        graph = FakeGraph(comp(3), _bitmap(2), vcolor(3, B))
        for swatches in (colors.GAMMA_ON, colors.GAMMA_OFF):
            made = []
            for i in (1, 2):
                tex = tx.TexmapConverter(graph, _table(), textures=textures, swatches=swatches)
                g = tex.convert(mat.MapRef(i), tx.COLOR, shaded=False)
                dome, issues = lights.dome_texture(g, graph, lights.DomeDescription(1, "d"), swatches)
                made.append(((dome.image, dome.turn, dome.amount, dome.shown), issues))
            self.assertEqual(made[0], (made[1][0], ["VRayCompTex 'c': not converted in the World"] + made[1][1]))

    def test_a_displacement_keeps_the_operator(self):
        """The nodes of the data slots; beside a VRayDirt nodes of its own, by the operator all the same."""
        tex = tx.TexmapConverter(FakeGraph(comp(0), _bitmap(2), vcolor(3, B)), _table())
        g = tex.convert(mat.MapRef(1), tx.DATA)
        self.assertIsInstance(g.root, tx.Blend)
        self.assertIs(tex.convert(mat.MapRef(1), tx.DATA, shaded=False), g)
        dirt = FakeMap(2, tx.VRAY_DIRT, {0: 10.0}, [], cls="VRayDirt", name="d")
        tex = tx.TexmapConverter(FakeGraph(comp(0, 2, 4), dirt, _bitmap(4)), _table())
        g = tex.convert(mat.MapRef(1), tx.DATA, shaded=False)
        self.assertIsInstance(g.root, tx.Blend)
        self.assertEqual(g.issues, ())

    def test_a_normal_input_is_as_it_was(self):
        for kind, objects, index in ((tx.NORMAL, (), 1), (tx.NORMAL, (_vnormal(4, 1),), 4)):
            tex = tx.TexmapConverter(FakeGraph(comp(0), _bitmap(2), vcolor(3, B), *objects), _table())
            g = tex.convert(mat.MapRef(index), kind)
            self.assertIsInstance(g.root, tx.NormalMap)
            self.assertIsInstance(g.root.input, tx.Image)
            self.assertEqual((tex.stats.peeled, tex.stats.issues), ({"VRayCompTex": 1}, []))

    def test_a_lost_source_gives_the_other(self):
        for op in (0, 1, 9, 10):
            for a, b in ((2, 3), (3, 2)):
                with self.subTest(op=op, lost="B" if a == 2 else "A"):
                    tex, g = self.graph(comp(op, a, b), _bitmap(2), _noise(3))
                    self.assertIsInstance(g.root, tx.Image)
                    self.assertFalse(g.root.alpha)
                    self.assertIn("VRayCompTex 'c': its map Noise 'n' converts to nothing", g.issues)
                    self.assertEqual((tex.stats.peeled, tex.stats.approximated), ({"VRayCompTex": 1}, {}))
        _tex, g = self.graph(comp(0, 3, 2, multiplier=0.0), _bitmap(2), _noise(3))
        self.assertIsNone(g, "the lost one fills it")

    def test_an_image_over_a_map(self):
        """B a Bitmap or a VRayBitmap: its image's alpha, from the very image drawn."""
        line = "VRayCompTex 'c': source B over A by its image's alpha (not measured)"
        for op in (9, 10):
            tex, g = self.graph(comp(op, 3, 2), _bitmap(2), vcolor(3, A))
            over = g.root if op == 9 else g.root.a
            self.assertEqual((over.a, over.factor), (tx.Constant(A), 0.0))
            self.assertIsInstance(over.mask, tx.ImageAlpha)
            self.assertIs(over.mask.image, over.b if op == 9 else g.root.b)
            self.assertEqual((over.mask.image.alpha, over.mask.image.name), (False, "a.png"))
            if op == 10:
                self.assertEqual((g.root.op, over.b), (tx.BLEND_ADD, tx.Constant((0.0, 0.0, 0.0))))
            self.assertEqual([i.name for i in tx.images(g.root)], ["a.png"])
            self.assertEqual((g.issues, g.approximated), ((line,), True))
            self.assertEqual((tex.stats.approximated, tex.stats.peeled), ({"VRayCompTex": 1}, {}))

    def test_a_map_met_again_through_a_cycle(self):
        """B converted once already, met again on a chain that holds it: no exception."""
        maps = (comp(9, 2, 3), _bitmap(2), FakeMap(3, tx.MIX, {0: 0.5, 6: Ref(2), 8: Ref(1)}, [2, 1], cls="Mix"),
                FakeMap(4, tx.RGB_MULTIPLY, {2: Ref(1)}, [1], cls="RGB Multiply"))
        for order in ((4, 3), (3, 4), (1, 3, 4)):
            for swatches in (colors.GAMMA_ON, colors.GAMMA_OFF):
                tex = tx.TexmapConverter(FakeGraph(*maps), _table(), swatches=swatches)
                for i in order:
                    self.assertIsNotNone(tex.convert(mat.MapRef(i), tx.COLOR), order)

    def test_a_source_b_that_is_no_map(self):
        """An object that is not there or a material at B: source A alone, no exception."""
        light = FakeMap(3, classids.VRAY_LIGHT_MTL, {}, [], cls="VRayLightMtl", superclass=classids.SC_MATERIAL)
        for op in (0, 9, 10):
            for objects in ((comp(op, 2, 99), vcolor(2, A)), (comp(op, 2, 3), vcolor(2, A), light)):
                tex = tx.TexmapConverter(FakeGraph(*objects), _table(), swatches=colors.GAMMA_ON)
                self.assertEqual(tex.convert(mat.MapRef(1), tx.COLOR).root, tx.Constant(A), op)

    def test_an_opaque_map_over_another_hides_it(self):
        """Another map at B has an alpha of 1: B alone, exact; so has a VRayColor that stores none."""
        for b in (_cbitmap(2), _bw_mix(2, 4)):
            for op in (9, 10):
                _tex, g = self.graph(comp(op, 3, 2), b, vcolor(3, A), _bitmap(4))
                self.assertNotIn(A, [n.value for n in tx.ir._nodes(g.root) if isinstance(n, tx.Constant)])
                self.assertEqual((g.issues, g.approximated), ((), False))
        plain = FakeMap(3, classids.VRAY_COLOR, {5: B}, cls="VRayColor")
        _tex, g = self.graph(comp(9), _bitmap(2), plain)
        self.close(g.root.value, B)

    def test_the_alpha_of_a_color(self):
        _tex, g = self.graph(comp(9), _bitmap(2), vcolor(3, B, 0.25))
        self.assertEqual((g.root.factor, g.root.mask, g.issues), (0.25, None, ()))
        _tex, g = self.graph(comp(9), _bitmap(2), vcolor(3, B, 0.0))
        self.assertIsInstance(g.root, tx.Image)
        for alpha, held, want in ((1.5, 1, B), (-0.5, 0, A)):
            tex, g = self.graph(comp(9), vcolor(2, A), vcolor(3, B, alpha))
            self.close(g.root.value, want)
            self.assertEqual(g.issues, ("VRayCompTex 'c': the alpha %g of source B drawn as %g" % (alpha, held),))
            self.assertEqual(tex.stats.approximated, {"VRayCompTex": 1})

    def test_the_multiplier(self):
        for multiplier, want, line in ((2.0, tuple(x * y for x, y in zip(A, B)), "2 drawn as 1"),
                                       (-1.0, A, "-1 drawn as 0"), (0.0, A, None),
                                       (float("nan"), tuple(x * y for x, y in zip(A, B)), "nan not read: 1"),
                                       (0.25, tuple(x + (x * y - x) * 0.25 for x, y in zip(A, B)), None)):
            with self.subTest(multiplier):
                tex, g = self.graph(comp(3, multiplier=multiplier), vcolor(2, A), vcolor(3, B))
                self.assertIsInstance(g.root, tx.Constant)
                self.close(g.root.value, want)
                self.assertEqual(g.issues, () if line is None else ("VRayCompTex 'c': multiplier " + line,))
                self.assertEqual(g.approximated, line is not None)
        _tex, g = self.graph(comp(3, multiplier=0.25), _bitmap(2), vcolor(3, B))
        self.assertEqual((g.root.factor, g.root.b.op), (0.25, tx.BLEND_MULTIPLY))
        self.assertIs(g.root.a, g.root.b.a)

    def test_a_divisor_of_0_leaves_a(self):
        _tex, g = self.graph(comp(4), vcolor(2, A), vcolor(3, (0.5, 0.0, 1.0)))
        self.close(g.root.value, (1.6, 0.4, 0.1))

    def test_a_float_input_takes_the_mean_after_the_operation(self):
        """Red times green is black: not the product of their means."""
        for kind in (tx.DATA, tx.BUMP):
            _tex, g = self.graph(comp(3), vcolor(2, (1.0, 0.0, 0.0)), vcolor(3, (0.0, 1.0, 0.0)), kind=kind)
            node = g.root.input if kind == tx.BUMP else g.root
            self.close(value(node), (0.0, 0.0, 0.0))
            _tex, g = self.graph(comp(3), _bitmap(2), vcolor(3, (0.0, 1.0, 0.0)), kind=kind)
            node = g.root.input if kind == tx.BUMP else g.root
            self.assertEqual((node.op, node.b), (tx.BLEND_MULTIPLY, tx.Constant((0.0, 1.0, 0.0))))

    def test_a_mask(self):
        """The mean of the product, as V-Ray holds it: decoded with the gamma off."""
        product = sum(x * y for x, y in zip(A, B)) / 3.0
        for swatches, want in ((colors.GAMMA_ON, product), (colors.GAMMA_OFF, colors.srgb_to_linear(product))):
            tex = tx.TexmapConverter(FakeGraph(comp(3), vcolor(2, A), vcolor(3, B), _bw_mix(4, 1)), _table(),
                                     swatches=swatches)
            g = tex.convert(mat.MapRef(4), tx.COLOR)
            mix = next(n for n in tx.ir._nodes(g.root) if isinstance(n, tx.Mix) and n.mask is not None)
            self.close(sum(value(mix.mask)) / 3.0, want)

    def test_the_gamma_off_mixes_the_stored_values(self):
        _tex, g = self.graph(comp(0), _bitmap(2), vcolor(3, B), swatches=colors.GAMMA_OFF)
        n = self.held(g.root)
        self.assertEqual((n.op, n.b, n.a.colorspace), (tx.BLEND_ADD, tx.Constant(B), tx.NON_COLOR))

    def test_below_another_map_the_materials_color_has_no_line(self):
        """V-Ray's formula for the material's color is that of a slot: only a root's line."""
        for op in (1, 2):
            _tex, g = self.graph(comp(op), _bitmap(2), vcolor(3, B))
            self.assertEqual((g.issues, g.approximated), ((BELOW % ("c", op),), True))
            tex = tx.TexmapConverter(FakeGraph(comp(op), _bitmap(2), vcolor(3, B), comp(3, 1, 3, index=4)), _table())
            g = tex.convert(mat.MapRef(4), tx.COLOR)
            self.assertEqual((g.issues, g.approximated, tex.stats.approximated), ((), False, collections.Counter()))


class LightMaterial(Checks):
    def test_its_brightness_has_a_line(self):
        """Not for a map that is not drawn by its operator, nor for operators 9 and 10, whose alpha is 1."""
        line = "VRayLightMtl 'Glow': its brightness can differ from V-Ray's: the alpha of its VRayCompTex not converted"
        for objects, on, lines in [((comp(op), vcolor(2, A), vcolor(3, B)), 1, lines) for op, lines in (
                (0, [line]), (7, []), (9, []), (10, []))] + [
                ((comp(0), vcolor(2, A), vcolor(3, B)), 0, []), ((vcolor(1, A),), 1, [])]:
            light = FakeMap(0, classids.VRAY_LIGHT_MTL, {2: Ref(1), 3: on}, [1], cls="VRayLightMtl",
                            superclass=classids.SC_MATERIAL, name="Glow")
            graph = FakeGraph(light, *objects)
            conv = mat.MaterialConverter(graph, texmaps=tx.TexmapConverter(graph, _table(), swatches=colors.GAMMA_ON),
                                         swatches=colors.GAMMA_ON)
            ir = conv.convert(0)
            self.assertEqual([i for i in ir.issues if "brightness" in i], lines)
            if lines:
                self.close(ir.textures["emission_color"].root.value, tuple(x + y for x, y in zip(A, B)))


if __name__ == "__main__":
    unittest.main()
