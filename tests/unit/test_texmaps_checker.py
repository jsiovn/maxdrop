# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests of maxdrop/convert/texmaps/ on the Checker map: a Mix of its two sides by a pattern leaf on its placement,
by input kind, and the pattern's evaluator against the procedurals fixture's renderMap samples, no Blender.

    python -I -m unittest discover tests
"""
import collections
import dataclasses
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
    _bitmap, _bw_mix, _decodes, _noise, _table, _tex, _vnormal, _wtint, Checks, classids, colors, FakeMap, FakeOld,
    FakeGraph,
    Fixture, FIXTURE_DIR, mat, reader_materials, Ref, tx, UVGEN_OBJECT,
)

RED, BLUE = (1.0, 0.0, 0.0), (0.0, 0.0, 1.0)
GRID = 12


def _checker(index=1, tiling=None, **params):
    """A Checker (block 0 as params, p<id>=value) with a Placement part of that U / V tiling (None: none)."""
    p = {int(k[1:]): v for k, v in params.items()}
    children = [r.index for r in p.values() if isinstance(r, Ref) and r.index is not None]
    m = FakeMap(index, classids.CHECKER, p, children, cls="Checker", name="ck")
    if tiling is not None:
        m.parts = {0: reader_materials.Part(UVGEN_OBJECT, classids.STD_UVGEN, classids.SC_UVGEN, {},
                                            {0: FakeOld({tx.UV_U_TILING: tiling[0], tx.UV_V_TILING: tiling[1]})})}
    return m


class CheckerRule(Checks):
    """Checker (0x200, 0): block 0 soften 0, colors 1 / 2, maps 3 / 4, their switches 5 / 6 (the fixtures' oracles)."""

    def test_class(self):
        self.assertEqual(classids.name_of(classids.SC_TEXMAP, classids.CHECKER), "Checker")
        self.assertIn(classids.CHECKER, tx._KEEP)

    def test_tiling_2_by_3_red_and_blue(self):
        """The Mix of the two colors by the pattern; on a 12 x 12 grid of UVs the pattern is 0 or 1, a checker of
        4 x 6 squares: tiled about the tile center, x = 2u - 0.5 and y = 3v - 1, 2 squares a tile, so square
        (floor(4u) - 1, floor(6v) - 2), color 2 (1) where their sum is even (measured: procedurals)."""
        tex = _tex(_checker(tiling=(2.0, 3.0), p1=RED, p2=BLUE))
        g = tex.convert(mat.MapRef(1), tx.COLOR)
        self.assertIsInstance(g.root, tx.Mix)
        self.close(g.root.a.value, RED, "color 1")
        self.close(g.root.b.value, BLUE, "color 2")
        pattern = g.root.mask
        self.assertIsInstance(pattern, tx.Checker)
        self.close(pattern.mapping.tiling, (2.0, 3.0))
        for i in range(GRID):
            for j in range(GRID):
                u, v = (i + 0.5) / GRID, (j + 0.5) / GRID
                want = float((math.floor(4 * u) - 1 + math.floor(6 * v) - 2 + 1) % 2)
                self.assertEqual(tx.checker_value(pattern, u, v), want, (i, j))
        row = [tx.checker_value(pattern, (i + 0.5) / GRID, 0.5 / GRID) for i in range(GRID)]
        self.assertEqual(row, [0.0] * 3 + [1.0] * 3 + [0.0] * 3 + [1.0] * 3, "3 samples a square along U")
        col = [tx.checker_value(pattern, 0.5 / GRID, (j + 0.5) / GRID) for j in range(GRID)]
        self.assertEqual(col, [0.0, 0.0, 1.0, 1.0] * 3, "2 samples a square along V")
        self.assertFalse(g.approximated, "exact")
        self.assertEqual(g.issues, ())
        self.assertEqual((tex.stats.peeled, tex.stats.unsupported, tex.stats.approximated),
                         (collections.Counter(),) * 3)

    def test_default_colors_and_placement(self):
        """Without a Placement part the pattern is on the UVs; black and white sides by default."""
        g = _tex(_checker()).convert(mat.MapRef(1), tx.COLOR)
        self.close(g.root.a.value, (0.0, 0.0, 0.0))
        self.close(g.root.b.value, (1.0, 1.0, 1.0))
        self.assertEqual(g.root.mask.mapping, tx.Mapping())
        self.assertEqual(tx.checker_value(g.root.mask, 0.25, 0.25), 1.0, "color 2 on the origin square")
        self.assertEqual(tx.checker_value(g.root.mask, 0.75, 0.25), 0.0)
        self.assertEqual(tx.checker_value(g.root.mask, 0.75, 0.75), 1.0)
        self.assertEqual(tx.checker_value(g.root.mask, -0.25, 0.25), 0.0, "negative UVs keep the parity")

    def test_turned_then_tiled(self):
        """A UVGen's UV is turned about the tile center first, then tiled (procedurals' FixtureCheckerTiled and
        FixtureRampTiled), a Bitmap's and a Gradient's placed_uv as a Checker's (maxdrop-o53.3.12); a CoronaBitmap's
        (turned_first False) tiles first: the two orders differ at unequal tiling with an angle, agree without
        one."""
        m = tx.Mapping(tiling=(2.0, 3.0), angle=(0.0, 0.0, math.radians(30.0)))
        du, dv = 0.2 - 0.5, 0.7 - 0.5
        c, s = math.cos(math.radians(30.0)), math.sin(math.radians(30.0))
        turned_first = (0.5 + 2.0 * (c * du - s * dv), 0.5 + 3.0 * (s * du + c * dv))
        self.close(tx.checker_uv(m, 0.2, 0.7), turned_first)
        self.close(tx.placed_uv(m, 0.2, 0.7), turned_first)
        corona = dataclasses.replace(m, turned_first=False)
        tiled_first = (0.5 + c * 2.0 * du - s * 3.0 * dv, 0.5 + s * 2.0 * du + c * 3.0 * dv)
        self.close(tx.placed_uv(corona, 0.2, 0.7), tiled_first)
        self.assertGreater(max(abs(a - b) for a, b in zip(turned_first, tiled_first)), 0.1)
        plain = tx.Mapping(tiling=(2.0, 3.0), offset=(0.1, -0.2))
        self.close(tx.placed_uv(dataclasses.replace(plain, turned_first=False), 0.2, 0.7),
                   tx.placed_uv(plain, 0.2, 0.7))

    def test_placed_uv(self):
        """The placement a Bitmap has: offset (0.1, 0) and W 90 degrees turn (u, v) about the tile center; a Bitmap's
        Mapping from its UVGen turns first (turned_first), a CoronaBitmap's does not."""
        self.assertTrue(tx.Mapping().turned_first)
        m = tx.Mapping(offset=(0.1, 0.0), angle=(0.0, 0.0, math.pi / 2))
        self.close(tx.placed_uv(m, 0.2, 0.7), (0.3, 0.1))
        self.close(tx.placed_uv(tx.Mapping(tiling=(2.0, 1.0)), 0.75, 0.25), (1.0, 0.25))
        self.close(tx.placed_uv(tx.Mapping(), 0.3, 0.6), (0.3, 0.6))

    def test_data_input(self):
        """A data input: each side the mean of its swatch, the same pattern."""
        g = _tex(_checker(p1=RED, p2=BLUE)).convert(mat.MapRef(1), tx.DATA)
        self.assertIsInstance(g.root, tx.Mix)
        self.close((g.root.a.value, g.root.b.value), (1 / 3, 1 / 3))
        self.assertIsInstance(g.root.mask, tx.Checker)

    def test_side_maps(self):
        """Map 2 used: the converted map on that side; switched off: its color."""
        tex = _tex(_checker(p1=RED, p4=Ref(2)), _bitmap(2))
        g = tex.convert(mat.MapRef(1), tx.COLOR)
        self.close(g.root.a.value, RED)
        self.assertIsInstance(g.root.b, tx.Image)
        self.assertFalse(g.approximated)
        g = _tex(_checker(p2=BLUE, p4=Ref(2), p6=0), _bitmap(2)).convert(mat.MapRef(1), tx.COLOR)
        self.close(g.root.b.value, BLUE, "map 2 off")

    def test_a_lost_side_peels_to_the_other(self):
        tex = _tex(_checker(p3=Ref(2), p4=Ref(3)), _bitmap(2), _noise(3))
        g = tex.convert(mat.MapRef(1), tx.COLOR)
        self.assertIsInstance(g.root, tx.Image)
        self.assertTrue(g.approximated)
        self.assertEqual(tex.stats.peeled, collections.Counter({"Checker": 1}))
        self.assertTrue(any("its map Noise 'n' converts to nothing" in r for _i, r in tex.stats.issues))
        self.assertIsNone(_tex(_checker(p4=Ref(3)), _noise(3)).convert(mat.MapRef(1), tx.COLOR),
                          "color 1 is not the lost map's stand-in")

    def test_mask_of_a_mix(self):
        """As a Mix's mask in a color graph: the Mix of its sides as masks (the scene's rule on their means)."""
        tex = _tex(FakeMap(1, tx.MIX, {0: 0.0, 4: RED, 5: BLUE, 8: Ref(2)}, [2], cls="Mix"), _checker(2))
        mask = tex.convert(mat.MapRef(1), tx.COLOR).root.mask
        self.assertIsInstance(mask, tx.Mix)
        self.close((mask.a.value, mask.b.value), (0.0, 1.0))
        self.assertIsInstance(mask.mask, tx.Checker)

    def test_bump_input(self):
        """A bump input: black to white the Bump of the pattern itself; other sides the Bump of the Mix of their
        heights (each swatch's mean, a side map's height), exact, as a Mix's."""
        tex = _tex(_checker())
        g = tex.convert(mat.MapRef(1, 0.4), tx.BUMP)
        self.assertIsInstance(g.root, tx.Bump)
        self.assertIsInstance(g.root.input, tx.Checker)
        self.close(g.root.strength, 0.4)
        self.assertEqual(g.issues, ())
        g = _tex(_checker(p1=RED, p2=(0.6, 0.6, 0.6))).convert(mat.MapRef(1), tx.BUMP)
        mix = g.root.input
        self.assertIsInstance(mix, tx.Mix)
        self.close((mix.a.value, mix.b.value), (1 / 3, 0.6))
        self.assertIsInstance(mix.mask, tx.Checker)
        self.assertEqual(g.issues, ())
        g = _tex(_checker(p3=Ref(2)), _bitmap(2)).convert(mat.MapRef(1), tx.BUMP)
        self.assertIsInstance(g.root.input.a, tx.Image, "a side map's height")
        self.close(g.root.input.b.value, 1.0)
        self.assertFalse(g.approximated)

    def test_below_a_color_wrapper(self):
        """Below an RGB Tint in a bump or data input (BUMP_RGB, DATA_RGB) the Mix of its sides' channels as stored:
        the Tint acts on the color, the mean comes after it."""
        for kind in (tx.BUMP, tx.DATA):
            with self.subTest(kind):
                g = _tex(_wtint(1, 2), _checker(2, p1=RED, p2=BLUE)).convert(mat.MapRef(1), kind)
                tint = g.root.input if kind == tx.BUMP else g.root
                self.assertIsInstance(tint, tx.Tint)
                self.assertIsInstance(tint.input, tx.Mix)
                self.close((tint.input.a.value, tint.input.b.value), (RED, BLUE))
                self.assertIsInstance(tint.input.mask, tx.Checker)

    def test_normal_slot(self):
        """In a normal map's normal slot: left out with an issue, no graph, not counted as without a rule."""
        tex = _tex(_vnormal(1, 2), _checker(2))
        self.assertIsNone(tex.convert(mat.MapRef(1), tx.NORMAL))
        reasons = [r for _i, r in tex.stats.issues]
        self.assertIn("Checker 'ck': a pattern in a normal map's normal slot not converted", reasons)
        self.assertTrue(any(r.startswith("VRayNormalMap") and "converts to nothing" in r for r in reasons), reasons)
        self.assertEqual(tex.stats.unsupported, collections.Counter())

    def test_soften(self):
        """Soften is drawn: a box filter soften of a tile wide across each edge, the product of the two axes (0.5 on
        an edge, 0.5 + 0.5 Sx Sy near a corner), flat 0 / 1 past it; no line. A soften below 0 is 0."""
        g = _tex(_checker(p0=0.3)).convert(mat.MapRef(1), tx.COLOR)
        pattern = g.root.mask
        self.assertIsInstance(pattern, tx.Checker)
        self.close(pattern.soften, 0.3)
        self.assertEqual(g.issues, ())
        self.assertFalse(g.approximated)

        def value(u, v):
            return tx.checker_value(pattern, u, v)
        self.assertEqual((value(0.25, 0.25), value(0.75, 0.25)), (1.0, 0.0), "the squares' centers")
        self.close(value(0.5, 0.25), 0.5, "on an edge")
        self.close(value(0.46875, 0.25), 0.5 + 0.0625 / 0.6, "inside the ramp, linear")
        self.close(value(0.35, 0.25), 1.0, "past it")
        sx = 2.0 * (0.5 + 0.0625 / 0.6) - 1.0
        self.close(value(0.46875, 0.46875), 0.5 + 0.5 * sx * sx, "near a corner, the product")
        self.assertEqual(_tex(_checker(p0=-1.0)).convert(mat.MapRef(1), tx.COLOR).root.mask.soften, 0.0)

    def test_wide_soften(self):
        """Past 0.5 the ramps of two edges meet: the box filter's mean, never past 0..1 (not measured)."""
        pattern = tx.Checker(tx.Mapping(), 2.0)
        for u in (0.0, 0.1, 0.25, 0.5, 0.9):
            self.assertTrue(0.0 <= tx.checker_value(pattern, u, 0.25) <= 1.0, u)
        self.close(tx.checker_value(pattern, 0.25, 0.25), 0.5, "a box of whole periods: the mean")

    def test_placement_issues(self):
        """Tile off or mirror: the pattern repeats; map channel 0: UV channel 1; planar XYZ: drawn with the UVs."""
        tex = tx.TexmapConverter(FakeGraph(_checker()), None)
        tex._mapping = lambda uv, m: tx.Mapping(tile=(False, True), mirror=(True, False), channel=0,
                                                source=tx.OBJECT_XYZ)
        g = tex.convert(mat.MapRef(1), tx.COLOR)
        self.assertEqual(g.root.mask.mapping, tx.Mapping(source=tx.OBJECT_XYZ))
        self.assertEqual(g.issues, (
            "Checker 'ck': planar object XYZ mapping, drawn with the UVs",
            "Checker 'ck': tile off or mirror not converted: the pattern repeats",
            "Checker 'ck': map channel 0 (vertex color) not imported: drawn on UV channel 1"))


def _checkers(root):
    """The Checker leaves of a graph and the Mix nodes masked by one."""
    seen, stack, leaves, mixes = set(), [root], [], []
    while stack:
        n = stack.pop()
        if id(n) in seen:
            continue
        seen.add(id(n))
        if isinstance(n, tx.Checker):
            leaves.append(n)
        if isinstance(n, tx.Mix) and isinstance(n.mask, tx.Checker):
            mixes.append(n)
        stack.extend(tx._children(n))
    return leaves, mixes


class GammaOffChecker(Checks):
    """With the gamma off a Checker is not computed on the stored values under a Decode, as a Mix of two colors is:
    its 0 / 1 mask picks one side, the same decoded before or after. Below such a Mix it is in STORED with the rest."""

    def _root(self, *objects):
        tex = tx.TexmapConverter(FakeGraph(*objects), _table(), swatches=colors.GAMMA_OFF)
        return tex.convert(mat.MapRef(objects[0].index), tx.COLOR).root

    def test_at_a_color_root(self):
        root = self._root(_checker(p1=(0.5, 0.5, 0.5), p2=BLUE))
        self.assertIsInstance(root, tx.Mix)
        self.close(root.a.value, (colors.srgb_to_linear(0.5),) * 3, "a decoded swatch")
        self.close(root.b.value, BLUE)
        self.assertIsInstance(root.mask, tx.Checker)
        self.assertEqual(_decodes(root), [], "no Decode")

    def test_soft_on_the_stored_values(self):
        """A soft Checker blends its sides as 3ds Max holds them (procedurals' FixtureCheckerSoft): its Mix in STORED
        under a Decode in a color graph; as the mask of a Mix between black and white the mean of it decoded."""
        mix = self.held(self._root(_checker(p0=0.3, p1=(0.5, 0.5, 0.5), p2=BLUE)))
        self.assertIsInstance(mix.mask, tx.Checker)
        self.close((mix.a.value, mix.b.value), ((0.5, 0.5, 0.5), BLUE), "its sides as stored")
        g40, g220 = (40 / 255,) * 3, (220 / 255,) * 3
        mask = self._root(_bw_mix(1, 2), _checker(2, p0=0.3, p1=g40, p2=g220)).mask
        self.assertIsInstance(mask, tx.Decode)
        self.assertTrue(mask.mean)
        self.assertIsInstance(mask.input.mask, tx.Checker)
        self.close((mask.input.a.value, mask.input.b.value), (g40, g220), "its sides as stored")

    def test_soften_bounds(self):
        """A soften under CHECKER_SOFT_MIN is drawn hard and stays off the stored path (no Decode); one over
        CHECKER_SOFT_MAX is that."""
        root = self._root(_checker(p0=5e-4, p1=(0.5, 0.5, 0.5), p2=BLUE))
        self.assertIsInstance(root, tx.Mix)
        self.assertEqual(root.mask.soften, 0.0)
        self.assertEqual(_decodes(root), [])
        root = self._root(_checker(p0=1e6, p1=(0.5, 0.5, 0.5), p2=BLUE))
        self.assertEqual(self.held(root).mask.soften, tx.CHECKER_SOFT_MAX)

    def test_below_a_mix_of_two_colors(self):
        g40, g220 = (40 / 255,) * 3, (220 / 255,) * 3
        mix = FakeMap(1, tx.MIX, {0: 0.5, 5: g220, 6: Ref(2)}, [2], cls="Mix")
        root = self._root(mix, _checker(2, p1=g40, p2=g220))
        self.assertEqual(len(_decodes(root)), 1)
        held = self.held(root)
        self.assertIsInstance(held, tx.Mix)
        checker = held.a
        self.assertIsInstance(checker.mask, tx.Checker)
        self.close((checker.a.value, checker.b.value), (g40, g220), "its sides as stored")


def _stored(n, u, v):
    """The stored RGB a Checker graph (Constant, Checker and Mix nodes) gives at UV (u, v), the builder's nodes in
    plain Python: under a gamma-off root's Decode as it is, else its decoded constants encoded again."""
    if isinstance(n, tx.Decode):
        return _evaluate(n.input, u, v)
    return tuple(colors.linear_to_srgb(c) for c in _evaluate(n, u, v))


def _evaluate(n, u, v):
    if isinstance(n, tx.Constant):
        return tuple(n.value[:3]) if isinstance(n.value, tuple) else (n.value,) * 3
    if isinstance(n, tx.Checker):
        return (tx.checker_value(n, u, v),) * 3
    if isinstance(n, tx.Mix):
        f = n.factor if n.mask is None else sum(_evaluate(n.mask, u, v)) / 3.0
        return tuple(a + (b - a) * f for a, b in zip(_evaluate(n.a, u, v), _evaluate(n.b, u, v)))
    raise AssertionError("not evaluated: %r" % (n,))


class FixtureProcedurals(unittest.TestCase):
    """procedurals' Checkers (gamma off): converted without a line, each graph (and FixtureCheckerNested's two
    sides, the sides of its Mix) within 2 / 255 of its 16 x 16 renderMap samples (stored values) on every cell: the
    origin color, the size of the squares, the order of tiling and angle, soften 0.3."""

    def test_samples(self):
        with open(os.path.join(FIXTURE_DIR, "procedurals.maps.jsonl"), encoding="utf-8") as fh:
            samples = {d["name"]: d["samples"] for d in map(json.loads, fh) if d["name"].startswith("FixtureChecker")}
        self.assertEqual(sorted(samples), ["FixtureCheckerDefault", "FixtureCheckerNested", "FixtureCheckerSide1",
                                           "FixtureCheckerSide2", "FixtureCheckerSoft", "FixtureCheckerTiled"])
        f = Fixture("procedurals")
        try:
            for counter in (f.tex.stats.unsupported, f.tex.stats.peeled, f.tex.stats.approximated):
                self.assertNotIn("Checker", counter)
            self.assertFalse([r for _i, r in f.tex.stats.issues if r.startswith("Checker")])
            roots = {name: f.irs[name].textures["base_color"].root for name in samples if name in f.irs}
            nested = roots["FixtureCheckerNested"]
            self.assertIsInstance(nested, tx.Mix)
            roots["FixtureCheckerSide1"], roots["FixtureCheckerSide2"] = nested.a, nested.b
            self.assertEqual(sorted(roots), sorted(samples))
            self.assertIsInstance(roots["FixtureCheckerSoft"], tx.Decode, "soft: on the stored values")
            for name, root in roots.items():
                with self.subTest(name):
                    worst = max(max(abs(a - b) for a, b in zip(_stored(root, u, v), rgb))
                                for u, v, *rgb in samples[name])
                    self.assertLessEqual(worst, 2 / 255, "the worst cell")
        finally:
            f.close()


class FixtureCheckers(unittest.TestCase):
    """The committed fixtures that hold a Checker (pblock_animated, standard_shaders, standard_maps, vray_more): each
    one reached converts (no class without a rule), on its stored placement (tiling 1, no offset or angle)
    and black / white sides; pblock_animated's in a VRayNormalMap's normal slot is left out with its line."""

    def test_fixtures(self):
        for name in ("pblock_animated", "standard_shaders", "standard_maps", "vray_more"):
            with self.subTest(name):
                f = Fixture(name)
                try:
                    self.assertNotIn("Checker", f.tex.stats.unsupported)
                    self.assertNotIn("Checker", f.tex.stats.peeled)
                    leaves = [leaf for ir in f.irs.values() for g in ir.textures.values()
                              for leaf in _checkers(g.root)[0]]
                    if name == "pblock_animated":
                        self.assertIn("Checker 'FixtureAnimNormalMap': a pattern in a normal map's normal slot not "
                                      "converted", [r for _i, r in f.tex.stats.issues])
                        continue
                    self.assertTrue(leaves)
                    for leaf in leaves:
                        self.assertEqual(leaf, tx.Checker(tx.Mapping()))
                    self.assertFalse([r for _i, r in f.tex.stats.issues if r.startswith("Checker")])
                finally:
                    f.close()


if __name__ == "__main__":
    unittest.main()
