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
from maxdrop_unit_tests.lights_corona_support import describe, K, light  # noqa: E402 (after the loader)

L, conv, tx = support.L, support.conv, support.texmaps
assets = importlib.import_module(support._PKG + ".reader.assets")
cfb = importlib.import_module(support._PKG + ".reader.cfb")
ies = importlib.import_module(support._PKG + ".convert.ies")
materials = importlib.import_module(support._PKG + ".reader.materials")
reader_scene = importlib.import_module(support._PKG + ".reader.scene")
reading = importlib.import_module(support._PKG + ".convert.lights.reading")
textures = importlib.import_module(support._PKG + ".convert.textures")

FIXTURE = os.path.join(support.ROOT, "tests", "fixtures", "corona_lights.max")
SPHERES = (L.CRN_SPHERE, L.CRN_CYLINDER)
UNITS = (L.CRN_DEFAULT, L.CRN_LM, L.CRN_CD, L.CRN_LX)


def ies_text(candelas, ballast="1 1"):
    """One plane, 0 to 180 degrees in steps of 45."""
    return ("IESNA:LM-63-2002\n[TEST] MaxDrop test\nTILT=NONE\n1 500 1 5 1 1 2 0 0 0\n%s 0\n0 45 90 135 180\n0\n%s\n"
            % (ballast, " ".join(map(str, candelas)))).encode("ascii")


DOWN = ies.parse(ies_text((100, 50, 0, 0, 0)))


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
        """0.7: linear between the rows of 0.65 and 0.75."""
        ld = self.ld("FixtureCrnDir")
        self.assertAlmostEqual(math.degrees(ld.spread), (23.7 + 14.4) / 2.0, delta=1e-5)
        factor = (2.905 + 2.927) / 2.0 / 1.45
        self.assertAlmostEqual(ld.power, math.pi * 9.0 * 0.02 ** 2 * factor, delta=1e-7)
        self.assertEqual(self.lines("FixtureCrnDir"), ["light: " + L.CRN_SPREAD % ("0.7", 19.05, factor)])
        self.assertIsNone(self.ld("FixtureCrnRect").spread)

    def test_the_cylinder(self):
        """Radius 4, height 40 mm: a point light, the flux of its 16-sided side, shed as a side sheds it."""
        node, ld = self.nodes["FixtureCrnCyl"], self.ld("FixtureCrnCyl")
        self.assertEqual((node.kind, ld.kind, ld.shape, ld.profile), (conv.LIGHT, L.POINT, None, None))
        self.assertEqual(ld.face, L.FACE_SIDE)
        self.assertIsNone(self.ld("FixtureCrnSphere").face)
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

    def test_the_azimuth(self):
        """Measured: a file of 1000, 700, 400, 100 cd at 0, 90, 180, 270 degrees lights the floor's +X, +Y, -X, -Y in
        that order. Blender reads v at theta = acos(-v_z), phi = atan2(v_x, v_y) + 180."""
        lookup = shining()[0].profile.lookup
        for phi, toward in ((0.0, (1.0, 0.0, -1.0)), (90.0, (0.0, 1.0, -1.0)), (180.0, (-1.0, 0.0, -1.0)),
                            (270.0, (0.0, -1.0, -1.0))):
            v = [sum(a * b for a, b in zip(row, toward)) for row in lookup]
            self.assertAlmostEqual((math.degrees(math.atan2(v[0], v[1])) + 180.0) % 360.0, phi)
            self.assertLess(v[2], 0.0)

    def test_each_shape_sheds_the_file_its_way(self):
        """Measured: a file even in every direction gives a flat light 1.4495 W on the floor on each side at 1000 lm,
        twice the sphere's in all; EEVEE's plain light gets that flux, Cycles' nodes weigh the file's own."""
        even = ies.parse(ies_text((100, 100, 100, 100, 100)))
        for shape, face, factor in ((L.CRN_SPHERE, None, 1.0), (L.CRN_RECTANGLE, L.FACE_FLAT, 2.0),
                                    (L.CRN_DISK, L.FACE_FLAT, 2.0), (L.CRN_CYLINDER, L.FACE_SIDE, 1.0)):
            ld = shining(even, shape=shape, units=L.CRN_LM, intensity=1000.0)[0]
            self.assertEqual(ld.profile.face, face)
            self.assertAlmostEqual(ld.watts, factor * 1000.0 / K, delta=1e-9)
            self.assertAlmostEqual(ld.power, 1000.0 / even.flux * L.IES_WATTS, delta=1e-9)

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

    def test_a_cylinder_with_a_file(self):
        """Its line does not claim what was measured without a file."""
        ld, issues = shining(shape=L.CRN_CYLINDER, width=20.0, height=40.0)
        self.assertAlmostEqual(ld.radius, 0.02)
        self.assertEqual(issues, [L.SHAPE % ("cylinder", L.CRN_IES_SHAPE % 0.04), L.IES_PROFILE % "a.ies"])

    def test_a_scaled_node(self):
        """A point light's radius does not follow the object's scale in Blender: it takes it, in lm too."""
        world = ((2.0, 0.0, 0.0), (0.0, 8.0, 0.0), (0.0, 0.0, 18.0), (0.0, 0.0, 0.0))
        used = dict(ies=True, photometry=DOWN)
        for more in (used, {}, dict(ies=True, photometry=None)):
            self.assertEqual(L.area_scale(light(shape=L.CRN_DISK, units=L.CRN_LM, **more), world), 16.0)
        plain, scaled = shining(shape=L.CRN_DISK, units=L.CRN_LM)[0], shining(scale=16.0, shape=L.CRN_DISK,
                                                                              units=L.CRN_LM)[0]
        self.assertAlmostEqual(scaled.radius, 4.0 * plain.radius)
        self.assertAlmostEqual(scaled.watts, 16.0 * plain.watts)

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

    def test_both_sides_and_directionality_change_nothing_with_a_file(self):
        """As in Corona, measured on a rectangle and a disk: no line."""
        for shape in (L.CRN_RECTANGLE, L.CRN_DISK):
            ld, issues = shining(shape=shape, two_sided=1, directionality=0.5)
            plain, said = shining(shape=shape)
            self.assertEqual((ld.watts, ld.power, ld.spread, issues), (plain.watts, plain.power, None, said))
        self.assertIn(L.CRN_DIRECTIONALITY % (0.5, "sphere"), shining(directionality=0.5)[1])


class Directionality(unittest.TestCase):
    def test_the_measured_rows(self):
        for d, spread, flux in ((0.0, 180.0, 1.45), (0.25, 180.0, 1.457), (0.35, 170.7, 1.633), (0.4, 150.2, 1.966),
                                (0.45, 114.9, 2.386), (0.5, 77.8, 2.679), (0.6, 34.1, 2.882), (0.75, 14.4, 2.927),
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
        self.assertEqual((ld.watts, issues),
                         (2.0 * ld.power, [L.CRN_BOTH_SIDES, L.CRN_SPREAD % ("0.5", 77.8, 2.679 / 1.45)]))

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

    def test_what_sheds_the_light(self):
        """The side, by 4 / pi sin t from the axis; with an IES file the Profile says so, not the light too."""
        for shape in (L.CRN_SPHERE, L.CRN_RECTANGLE, L.CRN_DISK, L.CRN_CYLINDER):
            ld, _ = describe(shape=shape)
            self.assertEqual(ld.face, L.FACE_SIDE if shape == L.CRN_CYLINDER else None)
        ld, _ = shining(shape=L.CRN_CYLINDER)
        self.assertEqual((ld.face, ld.profile.face), (None, L.FACE_SIDE))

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

    def test_a_graph_of_colors_alone(self):
        """An RGB Multiply without maps is a Multiply of two constants: any shape takes it, build/ works it out."""
        graph = tx.TextureGraphIR(tx.Multiply(tx.Constant((0.0, 0.0, 0.5)), tx.Constant((1.0, 1.0, 0.5))), tx.COLOR)
        for shape in L.CRN_BUILT:
            ld, issues = self.described(graph, shape=shape)
            self.assertIs(ld.texture, graph)
            self.assertIn(L.CRN_MAP_COLOR % "Softbox", issues)

    def test_a_pattern_of_colors_is_not_one_color(self):
        """A pattern has no input of its own: whatever colors it mixes, a round light keeps its color."""
        a, b = tx.Constant((1.0, 0.0, 0.0)), tx.Constant((0.0, 1.0, 0.0))
        for root in (tx.Mix(a, b, mask=tx.Checker()), tx.Mix(a, b, mask=tx.Facing()), tx.Mix(a, b, mask=tx.Noise()),
                     tx.ColorRamp(tx.Gradient(), ((0.0, (0.0,) * 3), (1.0, (1.0,) * 3))),
                     tx.Multiply(a, tx.Cellular())):
            graph = tx.TextureGraphIR(root, tx.COLOR)
            ld, issues = self.described(graph, shape=L.CRN_SPHERE)
            self.assertIsNone(ld.texture)
            self.assertIn(L.CRN_MAP_KEPT % ("Softbox", L.CRN_MAP_POINT), issues)
            ld, issues = self.described(graph, shape=L.CRN_RECTANGLE)
            self.assertIs(ld.texture, graph)
            self.assertIn(L.CRN_MAP % "Softbox", issues)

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
        base = scene.object_stack(scene.node(i).object).base
        values, issues = L.read_params(scene, base)
        self.assertEqual(issues, [])
        name, graph, said = values["texture"](support.MM)
        self.assertIs(values["texture"](support.MM)[1], graph)  # converted once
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
            values, _issues = L.read_params(scene, base)
            try:
                with contextlib.redirect_stdout(io.StringIO()) as out:
                    self.assertEqual(values["texture"](support.MM), ("FixtureCrnTexMap", None, [why]))
            finally:
                tx.TexmapConverter.convert = original
            self.assertEqual("Traceback" in out.getvalue(), isinstance(result, Exception))


class Conversion(unittest.TestCase):
    """reading._texture on maps of other fixtures."""

    def converted(self, fixture, wanted, meters=support.MM, beside=()):
        """(map name, graph, issues) of the first map wanted(MtlBase) of a copy of fixture, PNG names beside it."""
        folder = tempfile.mkdtemp(prefix="maxdrop-crn-map-")
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        path = shutil.copy(os.path.join(support.ROOT, "tests", "fixtures", fixture), folder)
        for name in beside:
            with open(os.path.join(folder, name), "wb") as f:
                f.write(b"x")
        with cfb.CompoundFile(path) as cf:
            scene, table = reader_scene.Scene.from_file(cf), assets.AssetTable.from_file(cf)
        graph = materials.MaterialGraph(scene)
        i = next(i for i in range(len(scene)) if graph.superclass(i) == support.classids.SC_TEXMAP
                 and wanted(graph.get(i)))
        return reading._texture(scene, i, table, textures.TextureIndex(path, ()), meters)

    def test_an_image_is_looked_up(self):
        def bitmap(m):
            return tuple(m.class_id) == tuple(support.classids.BITMAP_TEX)
        name, graph, issues = self.converted("texmap_rules.max", bitmap)
        self.assertIsNone(graph)
        file = next(n for n in issues[0].split() if "." in n)
        self.assertEqual(issues, [L.CRN_MAP_LOST % file])
        name, graph, _issues = self.converted("texmap_rules.max", bitmap, beside=[file])
        image = tx.first_image(graph.root)
        self.assertEqual((image.name, os.path.basename(image.found.path)), (file, file))

    def test_a_noise_takes_the_meters_and_says_it_is_simplified(self):
        def noise(m):
            return m.name and "Noise" in m.name
        sizes = []
        for meters in (support.MM, 1.0):
            _name, graph, issues = self.converted("procedurals.max", noise, meters)
            sizes.append(next(n.size for n in reading._nodes(graph.root) if isinstance(n, tx.Noise)))
            self.assertIn(L.CRN_MAP_PATTERN % "Noise", issues)
        self.assertAlmostEqual(sizes[1] / sizes[0], 1000.0, delta=1e-6)

    def test_a_peeled_map_is_named(self):
        with cfb.CompoundFile(FIXTURE) as cf:
            scene = reader_scene.Scene.from_file(cf)
        i = next(i for i in scene.walk() if scene.node(i).name == "FixtureCrnTex")
        values, _issues = L.read_params(scene, scene.object_stack(scene.node(i).object).base)

        def convert(converter, ref, kind):
            converter.stats.peeled["Tiles"] += 1
            return tx.TextureGraphIR(tx.Constant((1.0, 1.0, 1.0)), tx.COLOR, True)
        original, tx.TexmapConverter.convert = tx.TexmapConverter.convert, convert
        try:
            self.assertEqual(values["texture"](support.MM)[2], [L.CRN_MAP_PEELED % "Tiles"])
        finally:
            tx.TexmapConverter.convert = original


if __name__ == "__main__":
    unittest.main()
