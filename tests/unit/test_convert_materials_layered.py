# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests of maxdrop/convert/materials/ on the Blend material and the measured mix weights (maxdrop-o53.3.2): the
fixture layered against its authoring script (tools/fixtures/layered.ms) and docs/FORMAT.md's rules ("The mix rules
of VRayBlendMtl, VRay2SidedMtl and Blend, measured"), and synthetic materials, no Blender.

    python -I -m unittest discover tests
"""
import importlib
import os
import sys
import types
import unittest

_TESTS = "maxdrop_unit_tests"  # tests/unit as a package: its files share their support modules, alone or under discover
if _TESTS not in sys.modules:
    _tests = types.ModuleType(_TESTS)
    _tests.__path__ = [os.path.dirname(os.path.abspath(__file__))]
    sys.modules[_TESTS] = _tests
from maxdrop_unit_tests import convert_materials_support as support  # noqa: E402 (after the loader)
from maxdrop_unit_tests.convert_materials_support import (  # noqa: E402
    _fixture, _map, _vray, _wrapper, classids, Close, colors, FAKE_MAP, FakeGraph, FakeTexmaps, mat, Ref, texmaps,
)

assets = importlib.import_module(support._PKG + ".reader.assets")
BLEND = classids.BLEND_MTL
RED, GREEN = (1.0, 0.0, 0.0), (0.0, 1.0, 0.0)
MAP = FAKE_MAP


def _blend(params, *subs, texmaps_=None, swatches=colors.GAMMA_ON):
    conv = mat.MaterialConverter(FakeGraph(_wrapper(0, BLEND, params, "Mix"), *subs), texmaps=texmaps_,
                                 swatches=swatches)
    return conv, conv.convert(0)


def _red_green():
    return _vray(1, "Red", b1={1: RED}), _vray(2, "Green", b1={1: GREEN})


class LayeredFixture(unittest.TestCase, Close):
    """layered: four boxes, saved with the gamma off; its Bitmaps name files that do not exist (the graphs hold
    their Images all the same)."""

    @classmethod
    def setUpClass(cls):
        cf, graph, cls.by_name = _fixture("layered")
        with cf:
            tex = texmaps.TexmapConverter(graph, assets.AssetTable.from_file(cf))
            cls.conv = mat.MaterialConverter(graph, texmaps=tex)
            cls.irs = {n: cls.conv.convert(i) for n, i in cls.by_name.items()}

    def test_gamma_off(self):
        self.assertFalse(self.conv.swatches.linear)

    def test_blend(self):
        """FixtureBlend: material 1 with material 2 over it at the mix amount 35 %, decoded (the gamma is off)."""
        ir, a, b = self.irs["FixtureBlend"], self.irs["FixtureBlendA"], self.irs["FixtureBlendB"]
        self.assertEqual((ir.name, ir.source, ir.unknown), ("FixtureBlend", "Blend", False))
        self.close(ir.base_color.value, a.base_color.value, "material 1's inputs")
        self.close(ir.roughness.value, a.roughness.value)
        self.assertEqual(len(ir.layers), 1)
        layer = ir.layers[0]
        self.assertIs(layer.ir, b)
        self.assertEqual((layer.mode, layer.mask, layer.graph), (mat.MIX, None, None))
        self.close(layer.amount, colors.srgb_to_linear(0.35))
        self.assertEqual(ir.issues, [])

    def test_blend_mask_and_curve(self):
        """FixtureBlendMask: the mask Bitmap through Use Curve (lower 0.2, upper 0.85), then decoded; the mix amount
        45 % (decoded) where the file is not found."""
        ir = self.irs["FixtureBlendMask"]
        self.close(ir.base_color.value, self.irs["FixtureMaskA"].base_color.value)
        layer = ir.layers[0]
        self.assertIs(layer.ir, self.irs["FixtureMaskB"])
        self.assertEqual(layer.mask, mat.MapRef(self.by_name["FixtureMaskMap"], 1.0))
        self.assertEqual((layer.amount, layer.mode, layer.graph.kind), (1.0, mat.MIX, texmaps.DATA))
        self.close(layer.fallback, colors.srgb_to_linear(0.45))
        root = layer.graph.root
        self.assertIsInstance(root, texmaps.Decode)
        self.assertTrue(root.mean)
        curve = root.input
        self.assertIsInstance(curve, texmaps.Smoothstep)
        self.close((curve.lower, curve.upper), (0.2, 0.85))
        self.assertIsInstance(curve.input, texmaps.Image)
        self.assertEqual((curve.input.index, curve.input.name),
                         (self.by_name["FixtureMaskMap"], "layered_blend_mask.png"))
        self.assertEqual(curve.input.colorspace, texmaps.NON_COLOR, "the mask as stored: V-Ray's own decode")

    def test_no_grey_class(self):
        self.assertEqual(dict(self.conv.stats.unknown), {})
        self.assertNotIn("Blend", self.conv.stats.peeled)

    def test_vray_blend(self):
        """FixtureVBlend: coat 1 at a grey blend of 100, decoded; coat 2 lerp(50, its map, 60 %) decoded after the
        lerp (docs/FORMAT.md: V-Ray mixes the stored values), the color's weight where the file is not found."""
        ir = self.irs["FixtureVBlend"]
        self.assertEqual([la.ir.name for la in ir.layers], ["FixtureVCoatGrey", "FixtureVCoatMap"])
        one, two = ir.layers
        self.assertEqual((one.mode, two.mode), (mat.MIX, mat.MIX))
        self.close(one.amount, colors.srgb_to_linear(100 / 255))
        self.assertIsNone(one.graph)
        self.assertEqual(two.mask, mat.MapRef(self.by_name["FixtureVCoatBlendMap"], 0.6))
        self.assertEqual(two.amount, 1.0)
        self.close(two.fallback, colors.srgb_to_linear(50 / 255))
        root = two.graph.root
        self.assertIsInstance(root, texmaps.Decode)
        mix = root.input
        self.assertIsInstance(mix, texmaps.Mix)
        self.close((mix.a.value, mix.factor), (50 / 255, 0.6))
        self.assertEqual((mix.b.index, mix.b.name), (self.by_name["FixtureVCoatBlendMap"], "layered_coat_blend.png"))
        self.assertEqual(ir.issues, [])

    def test_two_sided_full(self):
        """FixtureTwoSidedFull: translucency (90, 110, 130) lerped to its map at 70 % and decoded, a DATA graph on both
        sides; the back material on: a BACK layer; force1SidedSubMtls on (as created): the light through in the
        other side's color."""
        ir, front, back = (self.irs[n] for n in ("FixtureTwoSidedFull", "FixtureFullFront", "FixtureFullBack"))
        self.close(ir.base_color.value, front.base_color.value)
        self.close(ir.translucency.value, colors.srgb_to_linear(110 / 255))
        self.assertEqual(ir.translucency.map, mat.MapRef(self.by_name["FixtureTranslucencyMap"], 0.7))
        graph = ir.textures["translucency"]
        self.assertEqual(graph.kind, texmaps.DATA)
        self.assertIsInstance(graph.root, texmaps.Decode)
        mix = graph.root.input
        self.close((mix.a.value, mix.factor), (110 / 255, 0.7))
        self.assertEqual(mix.b.name, "layered_translucency.png")
        self.close(ir.translucency_color.value, back.base_color.value, "the back's color through the front")
        self.assertEqual([la.mode for la in ir.layers], [mat.BACK])
        side = ir.layers[0].ir
        self.assertIs(side.textures["translucency"], graph)
        self.close(side.translucency_color.value, front.base_color.value)
        self.assertEqual(ir.issues, ["FixtureTwoSidedFull: translucency color (0.353, 0.431, 0.510) drawn as its mean, "
                                     "not per channel"])


class BlendSynthetic(unittest.TestCase, Close):
    def test_mix(self):
        conv, ir = _blend({0: 0.3, 5: Ref(1), 6: Ref(2)}, *_red_green())
        self.assertEqual(conv.peel(0), (0, None))
        self.assertEqual((ir.name, ir.source), ("Mix", "Blend"))
        self.close(ir.base_color.value, RED)
        layer = ir.layers[0]
        self.assertEqual((layer.ir.name, layer.mode, layer.graph), ("Green", mat.MIX, None))
        self.close((layer.amount, layer.fallback), (0.3, 0.3), "gamma on: the amount as stored")
        conv, ir = _blend({0: 0.3, 5: Ref(1), 6: Ref(2)}, *_red_green(), swatches=colors.GAMMA_OFF)
        self.close(ir.layers[0].amount, colors.srgb_to_linear(0.3))
        conv, ir = _blend({0: 1.5, 5: Ref(1), 6: Ref(2)}, *_red_green())
        self.close(ir.layers[0].amount, 1.0, "clamped")
        conv, ir = _blend({5: Ref(1), 6: Ref(2)}, *_red_green())
        self.close(ir.layers[0].amount, 0.0, "the default mix amount")

    def test_one_material_peels(self):
        """A material unset or switched off: the other one whole, as V-Ray renders it."""
        for params, want in (({5: Ref(1), 6: Ref(None)}, 1), ({5: Ref(1)}, 1), ({6: Ref(2)}, 2),
                             ({5: Ref(1), 6: Ref(2), 9: 0}, 1), ({5: Ref(1), 6: Ref(2), 8: 0}, 2)):
            with self.subTest(params):
                conv, ir = _blend({**params, 0: 0.5}, *_red_green())
                self.assertEqual(conv.peel(0), (want, None))
                self.assertIs(ir, conv.convert(want))
                self.assertEqual(dict(conv.stats.peeled), {"Blend": 1})

    def test_one_unset_the_other_off_is_grey(self):
        conv, ir = _blend({5: Ref(None), 6: Ref(2), 9: 0}, *_red_green())
        self.assertTrue(ir.unknown)
        self.assertIn("Mix: no sub-material", ir.issues)

    def test_both_off_or_empty_is_grey(self):
        conv, ir = _blend({5: Ref(1), 6: Ref(2), 8: 0, 9: 0}, *_red_green())
        self.assertTrue(ir.unknown)
        self.assertIn("Mix: both materials switched off (not measured)", ir.issues)
        conv, ir = _blend({}, *_red_green())
        self.assertTrue(ir.unknown)
        self.assertIn("Mix: no sub-material", ir.issues)

    def test_mask(self):
        """A mask set and on: its DATA graph at full (the mix amount its fallback); off: the mix amount."""
        fake = FakeTexmaps()
        conv, ir = _blend({0: 0.3, 5: Ref(1), 6: Ref(2), 7: Ref(5)}, *_red_green(), _map(5), texmaps_=fake)
        self.assertEqual([(r, kind) for r, kind, _v in fake.calls], [(mat.MapRef(5), texmaps.DATA)])
        layer = ir.layers[0]
        self.assertEqual((layer.mask, layer.amount, layer.graph.root, layer.graph.kind),
                         (mat.MapRef(5, 1.0), 1.0, MAP, texmaps.DATA))
        self.close(layer.fallback, 0.3)
        self.assertIn("a map line", ir.issues)
        conv, ir = _blend({0: 0.3, 5: Ref(1), 6: Ref(2), 7: Ref(5), 10: 0}, *_red_green(), _map(5),
                          texmaps_=FakeTexmaps())
        layer = ir.layers[0]
        self.assertEqual((layer.mask, layer.graph), (None, None))
        self.close(layer.amount, 0.3)
        conv, ir = _blend({0: 0.3, 5: Ref(1), 6: Ref(2), 7: Ref(9)}, *_red_green(), _map(9), texmaps_=FakeTexmaps())
        self.assertIsNone(ir.layers[0].graph, "a mask that converts to nothing: the amount")
        self.close(ir.layers[0].amount, 0.3)

    def test_use_curve(self):
        """Use Curve runs the mask through a Smoothstep and leaves the mix amount alone (measured); with the gamma off
        the curve's result is decoded."""
        params = {0: 0.35, 1: 0.3, 2: 0.7, 3: 1, 5: Ref(1), 6: Ref(2)}
        conv, ir = _blend(params, *_red_green())
        self.close(ir.layers[0].amount, 0.35)
        conv, ir = _blend({**params, 7: Ref(5)}, *_red_green(), _map(5), texmaps_=FakeTexmaps())
        self.assertEqual(ir.layers[0].graph.root, texmaps.Smoothstep(MAP, 0.3, 0.7))
        conv, ir = _blend({**params, 7: Ref(5)}, *_red_green(), _map(5), texmaps_=FakeTexmaps(),
                          swatches=colors.GAMMA_OFF)
        self.assertEqual(ir.layers[0].graph.root, texmaps.Decode(texmaps.Smoothstep(MAP, 0.3, 0.7), mean=True))
        self.close(ir.layers[0].fallback, colors.srgb_to_linear(0.35))
        conv, ir = _blend({0: 0.35, 3: 1, 5: Ref(1), 6: Ref(2), 7: Ref(5)}, *_red_green(), _map(5),
                          texmaps_=FakeTexmaps())
        self.assertEqual(ir.layers[0].graph.root, texmaps.Smoothstep(MAP, 0.25, 0.75), "3ds Max's defaults")

    def test_material_2_not_a_material(self):
        conv, ir = _blend({0: 0.5, 5: Ref(1), 6: Ref(5)}, _vray(1, "Red"), _map(5))
        self.assertEqual(ir.layers, [])
        self.assertIn("Mix: material object 5 is not a material", ir.issues)


if __name__ == "__main__":
    unittest.main()
