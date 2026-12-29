# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests of maxdrop/convert/texmaps/ on VRayEdgesTex: vray_utility_maps' five and the rule on made-up maps, no Blender.

    python -I -m unittest discover tests
"""
import collections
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
    _bitmap, _table, _vcolor, Checks, classids, colors, FakeGraph, FakeMap, Fixture, mat, Ref, tx,
)

DRAWN = "rounded edges drawn with a Bevel node (Cycles only)"
MAPPED = "the map on its thickness not converted"
LEFT = "no bitmap below"
ROUNDED, LINES = ("FixtureEdgesRound", "FixtureEdgesRoundPixels"), ("FixtureEdgesWorld", "FixtureEdgesPixels",
                                                                 "FixtureEdgesMap")


def line(name, text):
    return "VRayEdgesTex %r: %s" % (name, text)


class FixtureEdges(Checks):
    @classmethod
    def setUpClass(cls):
        cls.f = Fixture("vray_utility_maps")

    @classmethod
    def tearDownClass(cls):
        cls.f.close()

    def test_rounded_in_a_bump_slot(self):
        """Thickness 20 in millimeters, whatever the bump amount (0.3 and 1) and the width type (0 and 1)."""
        roots = []
        for name in ROUNDED:
            with self.subTest(name):
                self.assertEqual(set(self.f.irs[name].textures), {"bump"})
                g = self.f.irs[name].textures["bump"]
                self.assertIsInstance(g.root, tx.Bevel)
                self.close(g.root.radius, 0.02)
                self.assertEqual((g.kind, g.approximated, g.issues), (tx.BUMP, True, (line(name, DRAWN),)))
                roots.append(g.root)
        self.assertEqual([self.f.irs[name].bump.amount for name in ROUNDED], [0.3, 1.0])
        self.assertEqual(len(set(roots)), 1)

    def test_lines_in_a_color_slot_stay_out(self):
        for name in LINES:
            self.assertEqual(self.f.irs[name].textures, {}, name)
        self.assertEqual([r for _i, r in self.f.tex.stats.issues if "Edges" in r and DRAWN not in r],
                         [line(name, LEFT) for name in LINES])

    def test_counted(self):
        self.assertEqual(self.f.tex.stats.unsupported["VRayEdgesTex"], len(LINES))
        self.assertEqual(self.f.tex.stats.approximated["VRayEdgesTex"], len(ROUNDED))
        self.assertNotIn("VRayEdgesTex", self.f.tex.stats.peeled)

    def test_a_stored_map_on_the_thickness(self):
        """FixtureEdgesMap as V-Ray stores it (block 10), in a bump input: from its thickness of 8, its map named."""
        ref = self.f.irs["FixtureEdgesMap"].base_color.map
        tex = tx.TexmapConverter(self.f.graph)
        g = tex.convert(mat.MapRef(ref.index), tx.BUMP)
        self.close(g.root.radius, 0.008)
        self.assertEqual(g.issues, (line("FixtureEdgesMap", DRAWN), line("FixtureEdgesMap", MAPPED)))


class _Edges(FakeMap):
    """Map 1, a VRayEdgesTex named "e" of thickness 20, stored as V-Ray does: in a block of id 10, no block 0."""

    def __init__(self, children=(), **params):
        p = {0: 20.0, 7: 1, 8: 1, 9: 0, 12: 1}
        p.update({int(k[1:]): v for k, v in params.items()})
        super().__init__(1, tx.VRAY_EDGES_TEX, {k: v for k, v in p.items() if v is not None}, children,
                         cls="VRayEdgesTex", name="e")

    def param(self, pid, block_id=None, tab=0, default=None):
        return super().param(pid, block_id, tab, default) if block_id in (None, 10) else default


def converter(*objects, meters=0.001, **more):
    return tx.TexmapConverter(FakeGraph(*objects), _table(), swatches=colors.GAMMA_ON, meters=meters, **more)


class MadeUp(Checks):
    def rounded(self, *objects, amount=1.0, invert=False, radius=0.02, lines=(DRAWN,), **more):
        tex = converter(*objects, **more)
        g = tex.convert(mat.MapRef(1, amount, invert), tx.BUMP)
        self.assertIsInstance(g.root, tx.Bevel)
        self.close(g.root.radius, radius)
        self.assertEqual((g.approximated, g.issues), (True, tuple(line("e", text) for text in lines)))
        self.assertEqual(tex.stats.approximated, {"VRayEdgesTex": 1})
        self.assertEqual(tex.stats.unsupported, {})
        return tex

    def left_out(self, tex, ref=1, kind=tx.BUMP):
        self.assertIsNone(tex.convert(mat.MapRef(ref), kind))
        self.assertIn((1, line("e", LEFT)), tex.stats.issues)
        self.assertFalse([r for _i, r in tex.stats.issues if DRAWN in r])
        self.assertEqual(tex.stats.unsupported["VRayEdgesTex"], 1)
        self.assertNotIn("VRayEdgesTex", tex.stats.approximated)

    def test_the_amount_only_switches_it_off(self):
        """At 0 nothing is built and nothing said; the same map in another material's slot still rounds."""
        tex = converter(_Edges())
        self.assertIsNone(tex.convert(mat.MapRef(1, 0.0), tx.BUMP))
        self.assertEqual((tex.stats.issues, tex.stats.approximated, tex.stats.unsupported),
                         ([], collections.Counter(), collections.Counter()))
        roots = [tex.convert(mat.MapRef(1, amount), tx.BUMP).root for amount in (0.01, 0.3, 5.0, -1.0)]
        self.assertEqual(roots, [tx.Bevel(roots[0].radius)] * 4)
        self.assertEqual(tex.stats.approximated, {"VRayEdgesTex": 1})

    def test_an_inverted_slot(self):
        self.rounded(_Edges(), invert=True)

    def test_another_unit(self):
        self.rounded(_Edges(p0=0.5), meters=0.0254, radius=0.0127)

    def test_a_corona_scene(self):
        for amount in (1.0, 0.0):
            tex = converter(_Edges(), renderer=tx.CORONA_RENDERER)
            self.assertIsNone(tex.convert(mat.MapRef(1, amount), tx.BUMP))
            self.assertEqual(tex.stats.issues, [(1, line("e", LEFT))])
            self.assertEqual(tex.stats.unsupported, {"VRayEdgesTex": 1})

    def test_below_another_map(self):
        """A Mix, whose other side is a color, and a normal map's bump: only the root of the slot rounds."""
        mix = FakeMap(2, tx.MIX, {0: 0.5, 6: Ref(1)}, [1], cls="Mix", name="mix")
        self.left_out(converter(mix, _Edges()), 2)
        normal = FakeMap(2, classids.VRAY_NORMAL_MAP, {0: Ref(3), 2: 1, 3: 1.0, 4: Ref(1), 5: 1, 6: 1.0}, [3, 1],
                         cls="VRayNormalMap")
        tex = converter(normal, _Edges(), _bitmap(3))
        g = tex.convert(mat.MapRef(2), tx.NORMAL)
        self.assertIsInstance(g.root, tx.NormalMap)
        self.assertIsNone(g.root.bump)
        self.assertIn(line("e", LEFT), g.issues)
        self.assertEqual(tex.stats.unsupported, {"VRayEdgesTex": 1})

    def test_another_input(self):
        for kind in (tx.NORMAL, tx.COLOR, tx.DATA):
            with self.subTest(kind):
                self.left_out(converter(_Edges()), kind=kind)
        tex = converter(_Edges([2], p11=Ref(2)), _bitmap(2))  # the first image below it, as for any class without a rule
        self.assertIsInstance(tex.convert(mat.MapRef(1), tx.COLOR).root, tx.Image)
        self.assertEqual(tex.stats.peeled, {"VRayEdgesTex": 1})

    def test_an_unusable_thickness(self):
        for thickness in (0.0, -1.0, float("nan"), float("inf"), None, (1.0, 1.0, 1.0)):
            with self.subTest(str(thickness)):
                self.left_out(converter(_Edges(p0=thickness)))

    def test_a_map_on_the_thickness(self):
        for switch, lines in ((1, (DRAWN, MAPPED)), (None, (DRAWN, MAPPED)), (0, (DRAWN,))):
            with self.subTest(switch):
                self.rounded(_Edges([2], p11=Ref(2), p12=switch), _vcolor(2, (0.5, 0.5, 0.5)), lines=lines)
        self.rounded(_Edges(p11=Ref(None)))

    def test_what_is_not_measured(self):
        for params, text in (({"p9": 1}, "rounded corners mode 1 not measured: drawn as 0"),
                             ({"p7": 0}, "rounded corners raytraced 0 not measured: drawn as 1"),
                             ({"p8": 0}, "rounded corners of the same object only 0 not measured: drawn as 1")):
            with self.subTest(params):
                self.rounded(_Edges(**params), lines=(DRAWN, text))
        self.rounded(_Edges(p7=None, p8=None, p9=None))


if __name__ == "__main__":
    unittest.main()
