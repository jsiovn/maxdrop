# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests of a CoronaSun (maxdrop/convert/lights/corona.py): the measured rows, the heights between them, the turbidity
of the CoronaSky in use, the color modes, what was not measured, the two Corona fixtures. No Blender.

The expected numbers are the rows of docs/FORMAT.md, "Corona lights, measured".

    python -I -m unittest discover tests
"""
import importlib
import json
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
from maxdrop_unit_tests import lights_support as support  # noqa: E402 (after the loader)

L, conv, colors = support.L, support.conv, support.colors
cfb = importlib.import_module(support._PKG + ".reader.cfb")
environment = importlib.import_module(support._PKG + ".convert.environment")
pblock = importlib.import_module(support._PKG + ".reader.pblock")
reader_scene = importlib.import_module(support._PKG + ".reader.scene")

FIXTURES = os.path.join(support.ROOT, "tests", "fixtures")
CORONA_SUN = ["0x7c3a3c80", "0x09cf576f"]
NO_SKY = {90: (165.4, 140.8, 123.9), 45: (156.5, 130.7, 109.4), 20: (128.3, 99.31, 69.99), 5: (49.91, 25.52, 7.364)}
SKY = {90: (158.2, 133.1, 114.9), 45: (146.7, 120.4, 98.21), 20: (112.1, 83.78, 55.99), 5: (29.38, 13.09, 2.906)}
# the floor's pixel under a sun 45 degrees high, by the turbidity of the sky
PIXELS = {1.7: (35.60, 29.81, 25.05), 2.0: (34.85, 29.00, 24.16), 2.5: (33.03, 27.10, 22.10),
          3.5: (29.64, 23.62, 18.40), 5.0: (25.32, 19.29, 14.02)}


def sun(**changes):
    v = {L.CLASS: L.CORONA_SUN, "file": None, "listed": 0}
    v.update({name: default for name, (_b, _p, default) in L._CORONA_SUN_PARAMS.items()})
    v.update(changes)
    return v


def describe(height, turbidity=None, swatches=colors.GAMMA_ON, **changes):
    sky = None if turbidity is None else L.CoronaSky(turbidity, None)
    return L.describe(1, "x", sun(**changes), support.MM, swatches, 1.0, height, sky)


def irradiance(ld):
    return tuple(ld.power * c for c in ld.color)


def _open(name):
    with cfb.CompoundFile(os.path.join(FIXTURES, name + ".max")) as cf:
        return reader_scene.Scene.from_file(cf)


def _light(scene, family):
    """The index of the first light object of family that a node holds."""
    bases = (scene.object_stack(scene.node(i).object).base for i in scene.walk() if scene.node(i).object is not None)
    return next(base for base in bases if L.light_class(scene, base) == family)


class Rule(unittest.TestCase):
    def assertClose(self, got, want, rel):
        for a, b in zip(got, want):
            self.assertAlmostEqual(a, b, delta=abs(b) * rel, msg="%s vs %s" % (got, want))

    def test_the_measured_heights(self):
        for turbidity, rows in ((None, NO_SKY), (2.5, SKY)):
            for height, want in rows.items():
                ld, issues = describe(float(height), turbidity)
                self.assertEqual((ld.kind, ld.watts, issues), (L.SUN_LIGHT, ld.power, []))
                self.assertClose(irradiance(ld), want, 1e-9)

    def test_between_two_heights(self):
        """The rule finds a measured row from its neighbors: 45 degrees from 90 and 20, within 3 %."""
        for name, rows in (("NO_SKY_FACING", NO_SKY), ("SKY_FACING", SKY)):
            corona = importlib.import_module(support._PKG + ".convert.lights.corona")
            table = getattr(corona, name)
            for left_out in (45, 20):
                rest = tuple(row for row in table if row[0] != left_out)
                with mock.patch.object(corona, name, rest):
                    got = corona.realistic_irradiance(float(left_out), None if name == "NO_SKY_FACING" else 2.5)
                self.assertClose(got, rows[left_out], 0.03)

    def test_it_dims_steadily_to_the_horizon(self):
        for turbidity in (None, 1.7, 2.5, 5.0):
            last = (1e9,) * 3
            for tenths in range(900, 0, -5):
                now = L.realistic_irradiance(tenths / 10.0, turbidity)
                self.assertTrue(all(0.0 <= a < b or a == b == 0.0 for a, b in zip(now, last)), (turbidity, tenths))
                self.assertGreater(now[0], 0.0)
                last = now

    def test_the_turbidity(self):
        """The five measured skies at 45 degrees, within 3 %."""
        for turbidity, pixel in PIXELS.items():
            ld, issues = describe(45.0, turbidity)
            self.assertEqual(issues, [])
            self.assertClose(irradiance(ld), [math.pi * p / math.sin(math.radians(45.0)) for p in pixel], 0.03)

    def test_a_turbidity_that_was_not_measured(self):
        for turbidity, used in ((1.0, 1.7), (8.0, 5.0), (-3.0, 1.7)):
            ld, issues = describe(30.0, turbidity)
            self.assertEqual(issues, [L.CRN_SUN_TURBIDITY % (turbidity, used)])
            self.assertEqual(irradiance(ld), irradiance(describe(30.0, used)[0]))

    def test_the_modes_direct_and_kelvin(self):
        """The floor's pixel is 39.577 times the sine of the height times the color, at every height and turbidity."""
        full = 39.577 * math.pi
        for height in (90.0, 45.0, 5.0, 1.0, 0.0):
            for turbidity in (None, 2.5, 20.0):
                ld, issues = describe(height, turbidity, color_mode=0, color=(1.0, 0.5, 0.25))
                self.assertEqual(issues, [])
                self.assertClose(irradiance(ld), (full, full / 2.0, full / 4.0), 1e-9)
        ld, _ = describe(45.0, color_mode=0, color=(1.0, 0.5, 0.25), swatches=colors.GAMMA_OFF)
        self.assertClose(irradiance(ld), [full * colors.srgb_to_linear(c) for c in (1.0, 0.5, 0.25)], 1e-9)
        for swatches in (colors.GAMMA_ON, colors.GAMMA_OFF):
            ld, issues = describe(45.0, color_mode=1, kelvin=3200.0, color=(0.0, 0.0, 1.0), swatches=swatches)
            self.assertEqual(issues, [])
            self.assertClose(irradiance(ld), (full, full * 0.5157, full * 0.1940), 0.011)

    def test_the_horizon(self):
        for height in (-0.25, -30.0):
            ld, issues = describe(height)
            self.assertEqual((ld.power, issues), (0.0, [L.CRN_SUN_SET % height]))
        ld, issues = describe(-30.0, color_mode=0)
        self.assertAlmostEqual(ld.power, 39.577 * math.pi)
        self.assertEqual(issues, [L.CRN_SUN_DIRECT_SET % -30.0])

    def test_a_low_sun(self):
        """Measured: the floor's pixels at 3, 2 and 1 degrees, below that those of a white surface facing it,
        which still has light with the sun at the horizon."""
        for turbidity, rows in ((None, {3: (0.4545, 0.1733, 0.0227), 2: (0.1735, 0.0509, 0.00162),
                                        1: (0.0325, 0.00624, 0)}),
                                (2.5, {3: (0.1904, 0.0588, 0.00356), 2: (0.0499, 0.0109, 0),
                                       1: (0.00421, 0.00048, 0)})):
            for height, pixel in rows.items():
                ld, issues = describe(float(height), turbidity)
                self.assertEqual(issues, [])
                self.assertClose(irradiance(ld), [math.pi * p / math.sin(math.radians(height)) for p in pixel], 0.005)
        for turbidity, rows in ((None, {0.5: (0.84145, 0.115593, 0), 0.25: (0.465126, 0.0525343, 0),
                                        0.0: (0.146028, 0.0139704, 0)}),
                                (2.5, {0.5: (0.0503757, 0.00304511, 0), 0.0: (0.00316793, 0.000061727, 0)})):
            for height, pixel in rows.items():
                ld, issues = describe(height, turbidity)
                self.assertEqual(issues, [])
                for got, want in zip(irradiance(ld), pixel):
                    self.assertAlmostEqual(got, math.pi * want, delta=0.005 * math.pi * want + 2e-5)
        self.assertEqual(L.realistic_irradiance(-40.0), (0.0, 0.0, 0.0))

    def test_no_direction(self):
        ld, issues = describe(None)
        self.assertEqual(issues, [L.SUN_NO_DIRECTION])
        self.assertClose(irradiance(ld), NO_SKY[90], 1e-9)
        self.assertEqual(describe(None, color_mode=0)[1], [])

    def test_the_intensity_and_the_size(self):
        """The size multiplier widens the disc and changes no brightness."""
        plain = describe(45.0)[0]
        self.assertAlmostEqual(describe(45.0, intensity=0.3)[0].power, plain.power * 0.3)
        self.assertEqual(plain.angle, L.SUN_ANGLE)
        wide = describe(45.0, size=8.0)[0]
        self.assertEqual((wide.power, wide.angle), (plain.power, 8.0 * L.SUN_ANGLE))
        self.assertEqual(describe(45.0, size=1e9)[0].angle, math.pi)
        ld, issues = describe(45.0, intensity=-1.0)
        self.assertEqual((ld.power, issues), (0.0, [L.NEGATIVE % ("intensity", -1.0)]))
        ld, issues = describe(45.0, intensity=3e38)
        self.assertEqual((ld.power, issues), (0.0, [L.OUT_OF_RANGE]))

    def test_the_switches(self):
        ld, issues = describe(45.0, on=0, visible=0, reflections=0, refractions=0)
        self.assertEqual((ld.on, ld.invisible, ld.diffuse_rays, ld.glossy_rays, ld.transmission_rays, ld.specular,
                          issues), (False, True, True, False, False, 0.0, []))
        self.assertEqual(describe(45.0, textured=1, caustics=0, listed=2)[1],
                         [L.TEXMAP, L.CRN_CAUSTICS, L.CRN_LIST % ("exclude", 2, "s")])
        self.assertEqual(describe(45.0, color_mode=9)[1], [L.CRN_UNKNOWN % ("color mode", 9, 2)])

    def test_its_own_height_key(self):
        """A light of its own per height, as a VRaySun, but no sun for a VRaySky."""
        self.assertTrue(L.follows_height(sun()))
        self.assertTrue(L.follows_height({L.CLASS: L.SUN}))
        self.assertFalse(L.follows_height({L.CLASS: L.CORONA}))
        self.assertFalse(L.is_sun(sun()))


@unittest.skipIf(conv is None, "convert.scene needs numpy")
class Nodes(unittest.TestCase):
    def test_one_light_per_height(self):
        """Instances of one height share a light, of two heights do not; each under the scene's sky."""
        desc, sky = conv.SceneDescription(support.MM), L.CoronaSky(5.0, None)
        params = {}
        with mock.patch.object(L, "read_params", lambda *args: (sun(), [])):
            keys = [conv._light(None, desc, {}, params, 0, node, "n", support.MM, colors.GAMMA_ON,
                                ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), z, (0.0, 0.0, 0.0)), sky=sky)
                    for node, z in ((1, (0.0, 0.0, 1.0)), (2, (1.0, 0.0, 1.0)), (3, (0.0, 3.0, 3.0)))]
        self.assertEqual(keys, [(0, 90.0), (0, 45.0), (0, 45.0)])
        self.assertEqual([ld.users for ld in desc.lights.values()], [[1], [2, 3]])
        for height in (90.0, 45.0):
            self.assertEqual(desc.lights[(0, height)].power, describe(height, 5.0)[0].power)
        self.assertEqual(desc.issues, [])


class Sky(unittest.TestCase):
    """corona_sky: the CoronaSky that is the map in use of the environment Corona uses."""

    @classmethod
    def setUpClass(cls):
        cls.scene = _open("corona_environment")
        cls.sky = environment.read(cls.scene)[0].map

    def read(self, **env):
        env = dict({"use_map": True, "map": self.sky}, **env)
        return L.corona_sky(self.scene, types.SimpleNamespace(**env))

    def test_which_sky(self):
        self.assertEqual(self.read(), L.CoronaSky(3.5, None))
        self.assertIsNone(self.read(use_map=False))
        self.assertIsNone(self.read(map=None))
        self.assertIsNone(L.corona_sky(self.scene, None))
        self.assertIsNone(self.read(map=_light(self.scene, L.CORONA)))

    def test_the_one_corona_uses(self):
        """corona_lights: the slot holds one with Use Map on, but bg.source is 1; as bg.texmap it counts."""
        scene = _open("corona_lights")
        env = environment.read(scene)[0]
        self.assertIsNone(L.corona_sky(scene, env))
        sky = next(i for i in range(len(scene)) if scene.is_a(i, support.classids.SC_TEXMAP,
                                                                 support.classids.CORONA_SKY))
        self.assertEqual(L.corona_sky(scene, env._replace(map=sky, use_map=True)), L.CoronaSky(3.0, None))

    def test_a_turbidity_that_cannot_be_read(self):
        """The default, and a line on the realistic sun that uses it."""
        def broken(scene, i):
            raise L.ChunkError("x")

        def block(value):
            held = {101: pblock.Param(101, 0, 0, (value,), b"", None)}
            return lambda scene, i: ({0: pblock.ParamBlock2(0, 1, 0, held)}, [])
        line = L.MISSING % ("the turbidity of its CoronaSky", 2.5)
        for blocks in (broken, lambda scene, i: ({}, []), block(pblock.Animated(3)), block(math.nan)):
            with support.patching.patch_all(L, "_blocks", blocks):
                sky = self.read()
            self.assertEqual(sky, L.CoronaSky(2.5, line))
            ld, issues = L.describe(1, "x", sun(), support.MM, colors.GAMMA_ON, 1.0, 45.0, sky)
            self.assertEqual((ld.power, issues), (describe(45.0, 2.5)[0].power, [line]))
            self.assertEqual(L.describe(1, "x", sun(color_mode=0), support.MM, colors.GAMMA_ON, 1.0, 45.0, sky)[1], [])


class Values(unittest.TestCase):
    def test_the_values_equal_the_oracle(self):
        for name in ("corona_lights", "corona_environment"):
            with open(os.path.join(FIXTURES, name + ".oracle.json"), encoding="utf-8") as f:
                o, = (n for n in json.load(f)["nodes"] if n["base_class_id"] == CORONA_SUN)
            scene = _open(name)
            values, issues = L.read_params(scene, _light(scene, L.CORONA_SUN))
            self.assertEqual(issues, [])
            want = {p["id"]: p["value"] for p in o["light"]["blocks"][0]["params"]}
            for key, (_block, pid, _default) in L._CORONA_SUN_PARAMS.items():
                got = values[key]
                for a, b in zip(got if isinstance(got, tuple) else (got,),
                                want[pid] if isinstance(want[pid], list) else (want[pid],)):
                    self.assertAlmostEqual(a, b, delta=1e-5, msg=(name, key))
            self.assertEqual(values["listed"], len(want[117]))


@unittest.skipIf(conv is None, "convert.scene needs numpy")
class Fixture(unittest.TestCase):
    def one(self, name):
        desc = conv.read(os.path.join(FIXTURES, name + ".max"))
        ld, = (ld for ld in desc.lights.values() if ld.kind == L.SUN_LIGHT)
        return desc, ld, next(n for n in desc.nodes if n.index == ld.users[0])

    def test_direct_color(self):
        """FixtureCrnSun: intensity 0.5, size 2, color 255 200 150 (gamma off), not visible in reflections."""
        desc, ld, node = self.one("corona_lights")
        self.assertAlmostEqual(ld.power, 0.5 * 39.577 * math.pi, delta=1e-3)
        for a, b in zip(ld.color, (1.0, colors.srgb_to_linear(200 / 255.0), colors.srgb_to_linear(150 / 255.0))):
            self.assertAlmostEqual(a, b, delta=1e-5)
        self.assertAlmostEqual(ld.angle, 2.0 * L.SUN_ANGLE)
        self.assertEqual((ld.glossy_rays, ld.transmission_rays, ld.specular), (False, True, 0.0))
        self.assertIsNotNone(node.look_at)
        self.assertEqual([t for i, t in desc.issues if i == node.index], [])

    def test_realistic_under_its_sky(self):
        """FixtureCrnDaySun: intensity 0.8, size 1.5, 20 degrees high under a CoronaSky of turbidity 3.5: less and
        redder than the measured 2.5."""
        desc, ld, node = self.one("corona_environment")
        got = [e / 0.8 for e in irradiance(ld)]
        ratio = [a / b for a, b in zip(got, SKY[20])]
        self.assertTrue(1.0 > ratio[0] > ratio[1] > ratio[2] > 0.6, ratio)
        for a, b in zip(got, L.realistic_irradiance(20.0, 3.5)):
            self.assertAlmostEqual(a, b, delta=b * 1e-3)
        self.assertAlmostEqual(ld.angle, 1.5 * L.SUN_ANGLE)
        self.assertEqual([t for i, t in desc.issues if i == node.index], [])


if __name__ == "__main__":
    unittest.main()
