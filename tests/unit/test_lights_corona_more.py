# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests of a CoronaLight's IES file, texture map, directionality and cylinder (maxdrop/convert/lights/corona.py,
families.py, reading.py): the fixture corona_lights with and without its IES file, and made-up values. No Blender.

The expected fluxes and directionality rows are those of docs/FORMAT.md, "Corona lights, measured".

    python -I -m unittest discover tests
"""
import contextlib
import importlib
import io
import math
import os
import shutil
import sys
import tempfile
import types
import unittest

_TESTS = "maxdrop_unit_tests"  # tests/unit as a package: its files share their support modules, alone or under discover
if _TESTS not in sys.modules:
    _tests = types.ModuleType(_TESTS)
    _tests.__path__ = [os.path.dirname(os.path.abspath(__file__))]
    sys.modules[_TESTS] = _tests
from maxdrop_unit_tests import lights_support as support  # noqa: E402 (after the loader)

L, conv, colors, tx = support.L, support.conv, support.colors, support.texmaps
assets = importlib.import_module(support._PKG + ".reader.assets")
cfb = importlib.import_module(support._PKG + ".reader.cfb")
ies = importlib.import_module(support._PKG + ".convert.ies")
reader_scene = importlib.import_module(support._PKG + ".reader.scene")
reading = importlib.import_module(support._PKG + ".convert.lights.reading")
textures = importlib.import_module(support._PKG + ".convert.textures")

FIXTURE = os.path.join(support.ROOT, "tests", "fixtures", "corona_lights.max")
K = 683.0
DEFAULTS = {name: default for name, (_block, _pid, default) in L._CORONA_PARAMS.items()}
SPHERES = (L.CRN_SPHERE, L.CRN_CYLINDER)
UNITS = (L.CRN_DEFAULT, L.CRN_LM, L.CRN_CD, L.CRN_LX)


def ies_text(candelas, ballast="1 1"):
    """One plane, 0 to 180 degrees in steps of 45."""
    return ("IESNA:LM-63-2002\n[TEST] MaxDrop test\nTILT=NONE\n1 500 1 5 1 1 2 0 0 0\n%s 0\n0 45 90 135 180\n0\n%s\n"
            % (ballast, " ".join(map(str, candelas)))).encode("ascii")


DOWN = ies.parse(ies_text((100, 50, 0, 0, 0)))


def light(**changes):
    v = {L.CLASS: L.CORONA, "file": None, "map": None, "ies": False, "listed": 0, "texture": None}
    v.update(DEFAULTS)
    v.update(changes)
    return v


def describe(scale=1.0, meters=support.MM, **changes):
    return L.describe(1, "x", light(**changes), meters, colors.GAMMA_ON, scale)


def shining(photometry=DOWN, **changes):
    changes.update(ies=True, file="a.ies", ies_name="a.ies", photometry=photometry, photometry_issue=None)
    return describe(**changes)


@unittest.skipIf(conv is None, "convert.scene needs numpy")
class Fixture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.desc = conv.read(FIXTURE)
        cls.nodes = {n.name: n for n in cls.desc.nodes}

    def ld(self, name):
        return self.desc.lights[self.nodes[name].light]

    def lines(self, name):
        return [text for i, text in self.desc.issues if i == self.nodes[name].index]

    def test_the_directed_one(self):
        """0.7: linear between the rows of 0.5 and 0.75."""
        ld = self.ld("FixtureCrnDir")
        self.assertAlmostEqual(math.degrees(ld.spread), 77.8 + 0.8 * (14.4 - 77.8), delta=1e-5)
        factor = (2.679 + 0.8 * (2.927 - 2.679)) / 1.45
        self.assertAlmostEqual(ld.power, math.pi * 9.0 * 0.02 ** 2 * factor, delta=1e-7)
        self.assertEqual(self.lines("FixtureCrnDir"), ["light: " + L.CRN_SPREAD % ("0.7", 27.08, factor)])
        self.assertIsNone(self.ld("FixtureCrnRect").spread)

    def test_the_cylinder(self):
        """Radius 4, height 40 mm: a point light, the flux of its 16-sided side."""
        node, ld = self.nodes["FixtureCrnCyl"], self.ld("FixtureCrnCyl")
        self.assertEqual((node.kind, ld.kind, ld.shape, ld.profile), (conv.LIGHT, L.POINT, None, None))
        self.assertAlmostEqual(ld.radius, 0.004)
        self.assertAlmostEqual(ld.power, math.pi * 5.0 * 32.0 * math.sin(math.pi / 16.0) * 0.004 * 0.04, delta=1e-9)
        self.assertEqual(self.lines("FixtureCrnCyl"), ["light: " + L.SHAPE % ("cylinder", L.CRN_CYLINDER_SHAPE % 0.04)])

    def test_the_map(self):
        ld = self.ld("FixtureCrnTex")
        self.assertIsInstance(ld.texture, tx.TextureGraphIR)
        self.assertTrue(any(isinstance(n, tx.Checker) for n in reading._nodes(ld.texture.root)))
        self.assertEqual(self.lines("FixtureCrnTex"), ["light: " + L.CRN_MAP % "FixtureCrnTexMap"])
        self.assertEqual(ld.color, (1.0, 1.0, 1.0))
        self.assertIsNone(self.ld("FixtureCrnRect").texture)

    def test_the_file_missing(self):
        ld = self.ld("FixtureCrnIes")
        self.assertEqual((ld.kind, ld.profile), (L.POINT, None))
        self.assertAlmostEqual(ld.power, math.pi * 7.0 * 4.0 * math.pi * 0.005 ** 2)
        self.assertEqual(self.lines("FixtureCrnIes"),
                         ["light: " + L.CRN_IES % ("fixture_crn.ies", L.CRN_IES_MISSING)])

    def test_the_file_there(self):
        folder = tempfile.mkdtemp(prefix="maxdrop-crn-ies-")
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        path = shutil.copy(FIXTURE, folder)
        with open(os.path.join(folder, "fixture_crn.ies"), "wb") as f:
            f.write(ies_text((100, 50, 0, 0, 0)))
        with cfb.CompoundFile(path) as cf:
            desc = conv.describe(reader_scene.Scene.from_file(cf), support.MM, assets=assets.AssetTable.from_file(cf),
                                 files=textures.TextureIndex(path, ()))
        node = next(n for n in desc.nodes if n.name == "FixtureCrnIes")
        ld = desc.lights[node.light]
        self.assertEqual((ld.kind, ld.profile.file), (L.POINT, "fixture_crn.ies"))
        self.assertAlmostEqual(ld.watts, math.pi * 7.0 * 4.0 * math.pi * 0.005 ** 2)
        self.assertEqual([t for i, t in desc.issues if i == node.index],
                         ["light: " + L.IES_PROFILE % "fixture_crn.ies"])


class Ies(unittest.TestCase):
    def test_the_file_gives_the_shape_and_the_unit_the_flux(self):
        """Measured: files of 1000 and 2000 cd render alike; 1000 lm put 1000 / 683 W on the floor."""
        double = ies.parse(ies_text((200, 100, 0, 0, 0)))
        for units in UNITS:
            plain = describe(units=units, intensity=1000.0)[0]
            for photometry in (DOWN, double):
                ld, issues = shining(photometry, units=units, intensity=1000.0)
                self.assertAlmostEqual(ld.watts, plain.power, delta=plain.power * 1e-12)
                want = plain.power * K / photometry.flux * L.IES_WATTS
                self.assertAlmostEqual(ld.power, want, delta=want * 1e-9)
                self.assertEqual(issues, [L.IES_PROFILE % "a.ies"])
        self.assertAlmostEqual(shining(units=L.CRN_LM, intensity=1000.0)[0].watts, 1000.0 / K)

    def test_the_lookup(self):
        self.assertEqual(shining()[0].profile.lookup, L.web_lookup((0.0, 0.0, 0.0)))

    def test_the_radius_of_each_shape(self):
        """width 20, height 30 mm; a rectangle's the disk of its area."""
        for shape, radius in ((L.CRN_SPHERE, 0.02), (L.CRN_DISK, 0.02), (L.CRN_CYLINDER, 0.02),
                              (L.CRN_RECTANGLE, math.sqrt(0.02 * 0.03 / math.pi))):
            ld, issues = shining(shape=shape, width=20.0, height=30.0)
            self.assertEqual((ld.kind, ld.shape), (L.POINT, None))
            self.assertAlmostEqual(ld.radius, radius)
            self.assertEqual(len(issues), 1 if shape == L.CRN_SPHERE else 2, issues)
        self.assertEqual(shining(shape=L.CRN_DISK, width=20.0)[1],
                         [L.SHAPE % ("disk", L.CRN_IES_SHAPE % 0.04), L.IES_PROFILE % "a.ies"])

    def test_a_scaled_node(self):
        """A point light's radius does not follow the object's scale in Blender: it takes it, in lm too."""
        world = ((2.0, 0.0, 0.0), (0.0, 8.0, 0.0), (0.0, 0.0, 18.0), (0.0, 0.0, 0.0))
        used = dict(ies=True, photometry=DOWN)
        for shape, units, more, want in ((L.CRN_DISK, L.CRN_LM, used, 16.0), (L.CRN_DISK, L.CRN_LM, {}, 1.0),
                                         (L.CRN_DISK, L.CRN_LM, dict(ies=True, photometry=None), 1.0),
                                         (L.CRN_RECTANGLE, L.CRN_DEFAULT, used, 16.0),
                                         (L.CRN_CYLINDER, L.CRN_LM, {}, 36.0), (L.CRN_CYLINDER, L.CRN_LX, used, 36.0),
                                         (L.CRN_SPHERE, L.CRN_LM, used, 4.0)):
            self.assertEqual(L.area_scale(light(shape=shape, units=units, **more), world), want, (shape, units))
        plain, scaled = shining(shape=L.CRN_DISK, units=L.CRN_LM)[0], shining(scale=16.0, shape=L.CRN_DISK,
                                                                              units=L.CRN_LM)[0]
        self.assertAlmostEqual(scaled.radius, 4.0 * plain.radius)
        self.assertEqual(scaled.watts, plain.watts)

    def test_a_file_that_is_not_used(self):
        """The light as without one, and why."""
        off = ies.parse(ies_text((100, 50, 0, 0, 0), ballast="0 1"))
        for more, why in (({}, L.CRN_IES_MISSING), (dict(photometry=None, photometry_issue="no TILT line"),
                                                    "no TILT line"), (dict(photometry=off), L.CRN_IES_BALLAST)):
            for shape in L.CRN_BUILT:
                ld, issues = describe(shape=shape, ies=True, file="a.ies", **more)
                plain, said = describe(shape=shape)
                self.assertEqual((ld.kind, ld.power, ld.radius, ld.size, ld.profile),
                                 (plain.kind, plain.power, plain.radius, plain.size, None))
                self.assertEqual(issues, said + [L.CRN_IES % ("a.ies", why)])
        self.assertEqual(describe(ies=True)[1], [L.CRN_IES % (L.NO_FILE, L.CRN_IES_MISSING)])

    def test_a_dark_file(self):
        dark = ies.parse(ies_text((0, 0, 0, 0, 0)))
        ld, issues = shining(dark)
        self.assertEqual((ld.watts, ld.power), (0.0, 0.0))
        self.assertEqual(issues, [L.IES_DARK % "a.ies", L.IES_PROFILE % "a.ies"])
        self.assertEqual(shining(dark, intensity=0.0)[1], [L.IES_PROFILE % "a.ies"])

    def test_what_a_file_leaves_out(self):
        ld, issues = shining(shape=L.CRN_DISK, two_sided=1, directionality=0.5)
        self.assertEqual((ld.watts, ld.spread), (describe(shape=L.CRN_DISK)[0].power, None))
        self.assertEqual(issues[1:-1], [L.CRN_IES_ALONE % "emitting on both sides",
                                        L.CRN_IES_ALONE % "directionality 0.5"])


class Directionality(unittest.TestCase):
    def test_the_measured_rows(self):
        for d, spread, flux in ((0.0, 180.0, 1.45), (0.25, 180.0, 1.457), (0.5, 77.8, 2.679), (0.75, 14.4, 2.927),
                                (0.9, 4.0, 2.928), (1.0, 0.0, 2.891), (3.0, 0.0, 2.891), (-1.0, 180.0, 1.45)):
            got, factor = L.corona_spread(d)
            self.assertAlmostEqual(math.degrees(got), spread, msg=d)
            self.assertAlmostEqual(factor, flux / 1.45, msg=d)

    def test_every_unit_and_flat_shape(self):
        for shape in (L.CRN_RECTANGLE, L.CRN_DISK):
            for units in UNITS:
                ld, issues = describe(shape=shape, units=units, directionality=0.5)
                plain = describe(shape=shape, units=units)[0].power
                self.assertAlmostEqual(ld.power, plain * 2.679 / 1.45, delta=plain * 1e-9)
                self.assertAlmostEqual(math.degrees(ld.spread), 77.8)
                self.assertEqual(issues, [L.CRN_SPREAD % ("0.5", 77.8, 2.679 / 1.45)])
        ld, issues = describe(shape=L.CRN_DISK, directionality=0.5, two_sided=1)
        self.assertEqual((ld.watts, issues[0]), (2.0 * ld.power, L.CRN_BOTH_SIDES))

    def test_above_one_and_below_zero(self):
        self.assertIn("directionality 2 (taken as 1)", describe(shape=L.CRN_DISK, directionality=2.0)[1][0])
        ld, issues = describe(shape=L.CRN_DISK, directionality=-0.5)
        self.assertEqual((ld.spread, issues), (None, []))

    def test_on_a_round_shape(self):
        for shape, word in zip(SPHERES, ("sphere", "cylinder")):
            ld, issues = describe(shape=shape, directionality=0.5)
            self.assertEqual((ld.spread, ld.power), (None, describe(shape=shape)[0].power))
            self.assertEqual(issues[-1], L.CRN_DIRECTIONALITY % (0.5, word))


class Cylinder(unittest.TestCase):
    def test_the_flux_of_each_unit(self):
        """Radius 50, height 400 mm: the side of its polygon of 16 corners, 0.9936 of the round one's."""
        side = 0.1 * 16.0 * math.sin(math.pi / 16.0) * 0.4
        self.assertAlmostEqual(side / (math.pi * 0.1 * 0.4), 0.9936, delta=1e-4)
        for units, want in zip(UNITS, (math.pi * side, 1.0 / K, math.pi / K, side / K)):
            ld, _ = describe(shape=L.CRN_CYLINDER, width=50.0, height=400.0, units=units)
            self.assertAlmostEqual(ld.power, want, delta=want * 1e-9)
        ld, _ = describe(shape=L.CRN_CYLINDER, width=50.0, height=400.0, segments=2)
        self.assertAlmostEqual(ld.power, math.pi * math.pi * 0.1 * 0.4)

    def test_both_sides_mean_nothing(self):
        ld, issues = describe(shape=L.CRN_CYLINDER, two_sided=1)
        self.assertEqual((ld.watts, len(issues)), (ld.power, 1))


class Texture(unittest.TestCase):
    GRAPH = tx.TextureGraphIR(tx.Mix(tx.Constant((0.0, 0.0, 0.0)), tx.Constant((1.0, 1.0, 1.0)), mask=tx.Checker()),
                              tx.COLOR)

    def described(self, graph, issues=(), **changes):
        asked = []

        def convert(meters):
            asked.append(meters)
            return "Softbox", graph, list(issues)
        changes = dict(dict(shape=L.CRN_RECTANGLE, color=(0.5, 1.0, 0.25)), **changes)
        out = describe(color_mode=L.CRN_TEXMAP, map=3, texture=convert, **changes)
        self.assertEqual(asked, [support.MM])
        return out

    def test_drawn(self):
        ld, issues = self.described(self.GRAPH, ["approximated"])
        self.assertIs(ld.texture, self.GRAPH)
        self.assertEqual(ld.color, (0.5, 1.0, 0.25))  # what build/ falls back to
        self.assertEqual(issues, [L.CRN_MAP % "Softbox", L.CRN_MAP_ISSUE % ("Softbox", "approximated")])

    def test_one_color(self):
        for shape in (L.CRN_RECTANGLE, L.CRN_SPHERE):
            ld, issues = self.described(tx.TextureGraphIR(tx.Constant((0.1, 0.2, 0.3)), tx.COLOR), shape=shape)
            self.assertEqual((ld.texture, ld.color, issues), (None, (0.1, 0.2, 0.3), []))

    def test_not_drawn(self):
        for graph, said, shape, why in ((None, ["a", "b"], L.CRN_DISK, "a; b"),
                                        (self.GRAPH, [], L.CRN_SPHERE, L.CRN_MAP_POINT)):
            ld, issues = self.described(graph, said, shape=shape)
            self.assertEqual((ld.texture, ld.color, issues), (None, (0.5, 1.0, 0.25),
                                                              [L.CRN_MAP_KEPT % ("Softbox", why)]))

    def test_the_conversion(self):
        """The fixture's map: its graph; an image without a file, nothing, a rule that raises: a reason."""
        with cfb.CompoundFile(FIXTURE) as cf:
            scene = reader_scene.Scene.from_file(cf)
        i = next(i for i in scene.walk() if scene.node(i).name == "FixtureCrnTex")
        values, issues = L.read_params(scene, scene.object_stack(scene.node(i).object).base)
        self.assertEqual(issues, [])
        name, graph, said = values["texture"](support.MM)
        self.assertEqual((name, graph.kind, said), ("FixtureCrnTexMap", tx.COLOR, []))
        lost = tx.TextureGraphIR(tx.Invert(tx.Image(1, "wall.png")), tx.COLOR)

        def converting(result):
            def convert(converter, ref, kind):
                self.assertTrue(converter.corona)
                if isinstance(result, Exception):
                    raise result
                return result
            return convert
        for result, why in ((lost, L.CRN_MAP_LOST % "wall.png"), (None, L.CRN_MAP_NOTHING),
                            (TypeError("no"), "TypeError: no")):
            original = tx.TexmapConverter.convert
            tx.TexmapConverter.convert = converting(result)
            try:
                with contextlib.redirect_stdout(io.StringIO()) as out:
                    self.assertEqual(values["texture"](support.MM), ("FixtureCrnTexMap", None, [why]))
            finally:
                tx.TexmapConverter.convert = original
            self.assertEqual("Traceback" in out.getvalue(), isinstance(result, Exception))


if __name__ == "__main__":
    unittest.main()
