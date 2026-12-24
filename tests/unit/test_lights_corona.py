# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests of a CoronaLight (maxdrop/convert/lights/corona.py): the values of the two Corona fixtures against their
oracles, each light's description, the units, both sides, a scaled node, what is not imported. No Blender.

The expected powers are the rows of docs/FORMAT.md, "Corona lights, measured".

    python -I -m unittest discover tests
"""
import importlib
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
from maxdrop_unit_tests import lights_support as support  # noqa: E402 (after the loader)

L, conv, colors = support.L, support.conv, support.colors
cfb = importlib.import_module(support._PKG + ".reader.cfb")
pblock = importlib.import_module(support._PKG + ".reader.pblock")
reader_scene = importlib.import_module(support._PKG + ".reader.scene")
assets = importlib.import_module(support._PKG + ".reader.assets")

FIXTURES = os.path.join(support.ROOT, "tests", "fixtures")
K = 683.0
CORONA_LIGHT = ["0x423045e5", "0x294c5879"]
DEFAULTS = {name: default for name, (_block, _pid, default) in L._CORONA_PARAMS.items()}


def light(**changes):
    v = {L.CLASS: L.CORONA, "file": None, "map": None, "ies": False, "listed": 0}
    v.update(DEFAULTS)
    v.update(changes)
    return v


def describe(scale=1.0, meters=support.MM, swatches=colors.GAMMA_ON, **changes):
    return L.describe(1, "x", light(**changes), meters, swatches, scale)


def oracle(name):
    with open(os.path.join(FIXTURES, name + ".oracle.json"), encoding="utf-8") as f:
        return json.load(f)


def decoded(*rgb):
    return tuple(colors.srgb_to_linear(c / 255.0) for c in rgb)


class Values(unittest.TestCase):
    def test_the_values_equal_the_oracle(self):
        seen = 0
        for name in ("corona_lights", "corona_environment"):
            lights = {n["name"]: n for n in oracle(name)["nodes"] if n["base_class_id"] == CORONA_LIGHT}
            with cfb.CompoundFile(os.path.join(FIXTURES, name + ".max")) as cf:
                scene = reader_scene.Scene.from_file(cf)
                table = assets.AssetTable.from_file(cf)
                for i in scene.walk():
                    node = scene.node(i)
                    if node.name not in lights:
                        continue
                    base = scene.object_stack(node.object).base
                    self.assertEqual(L.light_class(scene, base), L.CORONA)
                    values, issues = L.read_params(scene, base, table)
                    self.assertEqual(issues, [])
                    block = lights[node.name]["light"]["blocks"][0]
                    want = {p["id"]: p["value"] for p in block["params"]}
                    for key, (_block, pid, _default) in L._CORONA_PARAMS.items():
                        got = values[key]
                        for a, b in zip(got if isinstance(got, tuple) else (got,),
                                        want[pid] if isinstance(want[pid], list) else (want[pid],)):
                            self.assertAlmostEqual(a, b, delta=1e-5, msg=(node.name, key))
                    self.assertEqual(values["file"] or "", want[125], node.name)
                    self.assertEqual(values["map"] is not None, want[139] is not None, node.name)
                    self.assertEqual(values["listed"], len(want[134]), node.name)
                    self.assertEqual(values["ies"], bool(want[124] and want[125]), node.name)
                    seen += 1
        self.assertEqual(seen, 18)

    def test_the_nodes_of_an_exclude_list(self):
        """Every list in the fixtures is empty: a block with two nodes and the place of a deleted one."""
        for family, spec, pid in ((L.CORONA, L._CORONA_PARAMS, 134), (L.CORONA_SUN, L._CORONA_SUN_PARAMS, 117)):
            for nodes, want in (((4, None, 7), 2), ((), 0), (None, 0)):
                values = tuple(map(pblock.Reference, nodes)) if nodes is not None else None
                block = pblock.ParamBlock2(0, 1, 0, {pid: pblock.Param(pid, 17 | pblock.TABLE, 0, values, b"", None)})
                with support.patching.patch_all(L, "light_class", lambda scene, i, family=family: family), \
                        support.patching.patch_all(L, "_blocks", lambda scene, i, block=block: ({0: block}, [])):
                    got, _issues = L.read_params(None, 0)
                self.assertEqual(got["listed"], want, (family, nodes))
                self.assertEqual(set(spec) - set(got), set())


@unittest.skipIf(conv is None, "convert.scene needs numpy")
class Fixture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.desc = conv.read(os.path.join(FIXTURES, "corona_lights.max"))
        cls.nodes = {n.name: n for n in cls.desc.nodes}

    def ld(self, name):
        return self.desc.lights[self.nodes[name].light]

    def lines(self, name):
        return [text for i, text in self.desc.issues if i == self.nodes[name].index]

    def test_the_shapes(self):
        """Whole sizes for the rectangle, the radius for the sphere and the disk: 30 x 20, 5 and 8 mm."""
        ball, rect, disk = self.ld("FixtureCrnSphere"), self.ld("FixtureCrnRect"), self.ld("FixtureCrnDisk")
        self.assertEqual((ball.kind, ball.shape), (L.POINT, None))
        self.assertAlmostEqual(ball.radius, 0.005)
        self.assertAlmostEqual(ball.power, math.pi * 10.0 * 4.0 * math.pi * 0.005 ** 2)
        self.assertEqual((rect.kind, rect.shape), (L.AREA, L.RECTANGLE))
        self.assertAlmostEqual(rect.size, 0.030)
        self.assertAlmostEqual(rect.size_y, 0.020)
        self.assertAlmostEqual(rect.power, math.pi * 20.0 * 0.030 * 0.020)
        self.assertEqual((disk.kind, disk.shape), (L.AREA, L.DISK))
        self.assertAlmostEqual(disk.size, 0.016)
        self.assertAlmostEqual(disk.power, math.pi * 15.0 * 8.0 * math.sin(math.pi / 8.0) * 0.008 ** 2)
        for ld, rgb in ((ball, (255, 220, 200)), (rect, (200, 220, 255)), (disk, (220, 255, 200))):
            self.assertEqual(ld.power, ld.watts)
            for a, b in zip(ld.color, decoded(*rgb)):  # saved with the gamma off
                self.assertAlmostEqual(a, b, delta=1e-5)
        for name in ("FixtureCrnSphere", "FixtureCrnRect", "FixtureCrnDisk"):
            self.assertEqual(self.lines(name), [])  # IES is on in each, without a file

    def test_the_units(self):
        for name, want in (("FixtureCrnUnit1", 100.0 / K), ("FixtureCrnUnit2", math.pi * 800.0 / K),
                           ("FixtureCrnUnit3", 50.0 * 0.02 ** 2 / K)):
            self.assertAlmostEqual(self.ld(name).power, want, delta=want * 1e-6, msg=name)
            self.assertEqual(self.lines(name), [], name)

    def test_the_temperature(self):
        """Corona's own color of 3200 K, the measured 1, 0.5157, 0.1940."""
        for a, b in zip(self.ld("FixtureCrnKelvin").color, (1.0, 0.5157, 0.1940)):
            self.assertAlmostEqual(a, b, delta=0.003)

    def test_the_switches(self):
        hidden = self.ld("FixtureCrnHidden")
        self.assertEqual((hidden.on, hidden.invisible, hidden.diffuse_rays, hidden.glossy_rays,
                          hidden.transmission_rays, hidden.diffuse, hidden.specular, hidden.shadow),
                         (True, True, True, False, False, 1.0, 0.0, True))
        self.assertEqual(self.lines("FixtureCrnHidden"), ["light: " + L.CRN_CAUSTICS, "light: " + L.CRN_OCCLUDE])
        plain = self.ld("FixtureCrnRect")
        self.assertEqual((plain.on, plain.invisible, plain.diffuse_rays, plain.glossy_rays, plain.transmission_rays,
                          plain.specular), (True, False, True, True, True, 1.0))
        self.assertFalse(self.ld("FixtureCrnOff").on)
        self.assertEqual(self.lines("FixtureCrnOff"), [])

    def test_both_sides(self):
        ld = self.ld("FixtureCrnTwoSided")
        one = math.pi * 4.0 * 0.02 ** 2
        self.assertAlmostEqual(ld.power, one)
        self.assertAlmostEqual(ld.watts, 2.0 * one)
        self.assertEqual(self.lines("FixtureCrnTwoSided"), ["light: " + L.CRN_BOTH_SIDES])

    def test_what_is_not_imported_yet(self):
        for name, line in (("FixtureCrnTex", L.TEXMAP), ("FixtureCrnDir", L.CRN_DIRECTIONALITY % 0.7),
                           ("FixtureCrnIes", L.CRN_IES % "fixture_crn.ies"),
                           ("FixtureCrnCyl", "not built: " + L.CRN_NO_CYLINDER)):
            self.assertEqual(self.lines(name), ["light: " + line])
        cylinder = self.nodes["FixtureCrnCyl"]
        self.assertEqual((cylinder.kind, cylinder.class_name, cylinder.light), (conv.EMPTY, "CoronaLight", None))

    def test_nodes(self):
        """The targeted one is a Look At node; the instance shares its light; the scaled one has twice the area."""
        aimed = self.nodes["FixtureCrnTargeted"]
        self.assertIsNotNone(aimed.look_at)
        self.assertEqual(self.nodes["FixtureCrnTargeted.Target"].kind, conv.EMPTY)
        self.assertEqual(self.lines("FixtureCrnTargeted"), [])
        self.assertEqual(self.nodes["FixtureCrnInst"].light, self.nodes["FixtureCrnSphere"].light)
        self.assertEqual(self.ld("FixtureCrnSphere").users,
                         [self.nodes[n].index for n in ("FixtureCrnSphere", "FixtureCrnInst")])
        turned = self.ld("FixtureCrnTurned")
        self.assertAlmostEqual(turned.power, 2.0 * math.pi * 11.0 * 0.02 ** 2, delta=1e-7)
        self.assertAlmostEqual(turned.size, 0.02)  # Blender's object scale widens it

    def test_the_daylight_fixture(self):
        desc = conv.read(os.path.join(FIXTURES, "corona_environment.max"))
        ld, = (ld for ld in desc.lights.values() if ld.name == "FixtureCrnDayLight")
        self.assertAlmostEqual(ld.power, math.pi * 5.0 * 0.4 * 0.3, delta=1e-6)


class Rule(unittest.TestCase):
    def test_the_measured_floors(self):
        """Radiance = flux / (pi A) for the measured lights: intensity 1000, 200 x 200 mm, radius 100 mm."""
        square, disc, ball = 0.04, 8.0 * math.sin(math.pi / 8.0) * 0.01, 0.04 * math.pi
        for shape, w, h, a in ((L.CRN_RECTANGLE, 200.0, 200.0, square), (L.CRN_DISK, 100.0, 1.0, disc),
                               (L.CRN_SPHERE, 100.0, 1.0, ball)):
            for units, want in ((L.CRN_DEFAULT, 1000.0), (L.CRN_LM, 1000.0 / (K * math.pi * a)),
                                (L.CRN_CD, 1000.0 / (K * a)), (L.CRN_LX, 1000.0 / (K * math.pi))):
                ld, issues = describe(shape=shape, width=w, height=h, units=units, intensity=1000.0)
                self.assertAlmostEqual(ld.power / (math.pi * a), want, delta=want * 1e-9, msg=(shape, units))
                self.assertEqual(issues, [])

    def test_the_width_is_x_and_the_height_y(self):
        ld, _ = describe(shape=L.CRN_RECTANGLE, width=400.0, height=-200.0)
        self.assertEqual((ld.size, ld.size_y), (0.4, 0.2))

    def test_the_segments_of_a_disk(self):
        """The more corners, the closer to the circle; fewer than 3 are no polygon."""
        def power(segments, units=L.CRN_DEFAULT):
            return describe(shape=L.CRN_DISK, width=100.0, segments=segments, units=units)[0].power
        circle = math.pi * math.pi * 0.01
        self.assertAlmostEqual(power(16) / circle, 0.9745, delta=1e-4)
        self.assertAlmostEqual(power(64) / circle, 0.9984, delta=1e-4)
        for segments in (2, 0, -5):
            self.assertAlmostEqual(power(segments), circle)
        self.assertEqual(power(16, L.CRN_LM), power(64, L.CRN_LM))

    def test_both_sides_double_the_flux_in_every_unit(self):
        for units in (L.CRN_DEFAULT, L.CRN_LM, L.CRN_CD, L.CRN_LX):
            for shape in (L.CRN_RECTANGLE, L.CRN_DISK):
                one, _ = describe(shape=shape, units=units)
                two, issues = describe(shape=shape, units=units, two_sided=1)
                self.assertEqual((two.power, two.watts, issues), (one.power, 2.0 * one.power, [L.CRN_BOTH_SIDES]))
        ball, issues = describe(two_sided=1)
        self.assertEqual((ball.watts, issues), (ball.power, []))

    def test_a_scaled_node(self):
        world = ((2.0, 0.0, 0.0), (0.0, 1.5, 0.0), (0.0, 0.0, 7.0), (0.0, 0.0, 0.0))
        for shape, units, want in ((L.CRN_RECTANGLE, L.CRN_DEFAULT, 3.0), (L.CRN_DISK, L.CRN_LX, 3.0),
                                   (L.CRN_RECTANGLE, L.CRN_LM, 1.0), (L.CRN_DISK, L.CRN_CD, 1.0),
                                   (L.CRN_SPHERE, L.CRN_DEFAULT, 4.0), (L.CRN_SPHERE, L.CRN_LM, 4.0)):
            values = light(shape=shape, units=units)
            scale = L.area_scale(values, world)
            self.assertEqual(scale, want, (shape, units))
            plain, scaled = describe(shape=shape, units=units)[0], describe(scale, shape=shape, units=units)[0]
            flux = 1.0 if units in (L.CRN_LM, L.CRN_CD) else want
            self.assertAlmostEqual(scaled.power, plain.power * flux)
            self.assertEqual(scaled.radius, plain.radius * (2.0 if shape == L.CRN_SPHERE else 1.0))

    def test_the_color(self):
        half = (0.5, 1.0, 0.25)
        self.assertEqual(describe(color=half)[0].color, half)
        for a, b in zip(describe(color=half, swatches=colors.GAMMA_OFF)[0].color, half):
            self.assertAlmostEqual(a, colors.srgb_to_linear(b))
        warm = support.texmaps.corona_kelvin(3000.0)
        for swatches in (colors.GAMMA_ON, colors.GAMMA_OFF):
            self.assertEqual(describe(color=half, color_mode=1, kelvin=3000.0, swatches=swatches)[0].color, warm)
        ld, issues = describe(color=half, color_mode=2)
        self.assertEqual((ld.color, issues), (half, [L.CRN_NO_MAP]))
        self.assertEqual(describe(color_mode=0, map=3)[1], [])  # a map the mode does not use

    def test_lists(self):
        for listed, include, words in ((1, 0, ("exclude", 1, "")), (3, 1, ("include", 3, "s")),
                                       (0, 1, ("include", 0, "s"))):
            self.assertEqual(describe(listed=listed, include=include)[1], [L.CRN_LIST % words])

    def test_an_ies_file_without_a_name(self):
        self.assertEqual(describe(ies=True)[1], [L.CRN_IES % L.NO_FILE])

    def test_unknown_values(self):
        self.assertEqual(L.not_built(light(shape=9)), L.CRN_NO_SHAPE % 9)
        self.assertEqual(L.not_built(light(shape=-1)), L.CRN_NO_SHAPE % -1)
        self.assertEqual(L.not_built(light(shape=L.CRN_CYLINDER)), L.CRN_NO_CYLINDER)
        ld, issues = describe(units=7, color_mode=5)
        self.assertEqual((ld.power, ld.color), (describe()[0].power, (1.0, 1.0, 1.0)))
        self.assertEqual(issues, [L.CRN_UNKNOWN % ("intensity unit", 7, 0), L.CRN_UNKNOWN % ("color mode", 5, 0)])

    def test_values_out_of_range(self):
        ld, issues = describe(intensity=-2.0)
        self.assertEqual((ld.power, issues), (0.0, [L.NEGATIVE % ("intensity", -2.0)]))
        for shape in L.CRN_BUILT:
            ld, issues = describe(shape=shape, width=3e38, height=3e38, intensity=3e38, meters=1000.0)
            self.assertEqual((ld.power, ld.watts, issues), (0.0, 0.0, [L.OUT_OF_RANGE]), shape)
        self.assertEqual(describe(width=0.0, units=L.CRN_LM)[0].radius, 0.0)
        self.assertEqual(describe(width=3e38, meters=1000.0, units=L.CRN_LM)[0].radius, 0.0)


if __name__ == "__main__":
    unittest.main()
