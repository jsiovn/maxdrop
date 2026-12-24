# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests of a VRaySun by its height (maxdrop/convert/lights/sun.py): the height of a node, the table, the color modes,
what was not measured, the three fixtures with a sun. No Blender.

The expected numbers are the rows of docs/FORMAT.md, "Daylight, measured": the pixel p of a surface facing the sun is
1500 p / 683 W/m^2.

    python -I -m unittest discover tests
"""
import importlib
import json
import math
import os
import struct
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
reader_scene = importlib.import_module(support._PKG + ".reader.scene")

FIXTURES = os.path.join(support.ROOT, "tests", "fixtures")
UNIT = 1500.0 / 683.0
HOSEK = 3
# the floor under sky model 3 by turbidity, at the heights of HEIGHTS
HEIGHTS = (90, 45, 20, 10)
FLOORS = {2: ((80.18, 66.89, 54.82), (53.1, 43.14, 33.37), (20.13, 14.86, 9.324), (6.435, 3.997, 1.707)),
          2.5: ((77.07, 63.59, 51.33), (50.19, 40.16, 30.39), (17.88, 12.8, 7.671), (5.081, 2.979, 1.158)),
          3: ((74.08, 60.46, 48.06), (47.43, 37.38, 27.68), (15.87, 11.02, 6.307), (4.004, 2.219, 0.7818)),
          5: ((63.15, 49.37, 36.89), (37.77, 28.02, 19), (9.792, 6.028, 2.856), (1.523, 0.6775, 0.1546)),
          10: ((42.12, 29.63, 18.93), (21.14, 13.54, 7.327), (2.828, 1.309, 0.3666), (0.1279, 0.03393, 0.0005572)),
          20: ((18.32, 10.52, 4.839), (6.366, 3.088, 1.019), (0.2169, 0.05901, 0.002077), (0.0008702, 7.968e-05, 0))}


def world(z, at=(0.0, 0.0, 0.0)):
    """A node's world matrix (reader rows) whose local Z axis is z."""
    return (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), z, at


def sun(**changes):
    v = {L.CLASS: L.SUN, "file": None}
    v.update({name: default for name, (_b, _p, default) in L._SUN_PARAMS.items()})
    v.update(changes)
    return v


def describe(height, **changes):
    return L.describe(1, "x", sun(**changes), support.MM, colors.GAMMA_ON, 1.0, height)


class Case(unittest.TestCase):
    def assertLit(self, ld, pixel, multiplier=1.0):
        """ld's power times its color is that of a white surface facing it with this pixel, its brightest channel 1."""
        self.assertEqual(ld.power, ld.watts)
        self.assertEqual(max(ld.color), 1.0)
        for got, want in zip(ld.color, pixel):
            self.assertAlmostEqual(ld.power * got, UNIT * multiplier * want, delta=1e-4)


class Height(unittest.TestCase):
    def test_a_free_sun(self):
        """It shines along its local -Z: the axis decides, not the place; a scale or a mirror does not."""
        r = math.sqrt(0.5)
        for z, want in (((0.0, 0.0, 1.0), 90.0), ((0.0, 0.0, 0.01), 90.0), ((r, 0.0, r), 45.0),
                        ((-3.0, 0.0, 3.0), 45.0), ((0.0, 2.0, 0.0), 0.0), ((0.0, math.sqrt(0.75), -0.5), -30.0),
                        ((0.0, 0.0, -1.0), -90.0)):
            self.assertAlmostEqual(L.sun_height(world(z)), want, delta=1e-6, msg=z)
        self.assertEqual(L.sun_height(world((0.0, 0.0, 1.0), at=(5000.0, 0.0, 5000.0))), 90.0)
        self.assertEqual(L.sun_height(world((-r, 0.0, -r))), -45.0)  # a mirror along the light's own Z turns it round

    def test_one_height_is_one_key(self):
        """The same height at 40 headings, the matrix in single precision as in a file; no minus zero."""
        def heights(height):
            c, s = math.cos(math.radians(height)), math.sin(math.radians(height))
            turns = [math.radians(9.0 * k) for k in range(40)]
            return {L.sun_height(world(struct.unpack("<3f", struct.pack("<3f", c * math.cos(t), c * math.sin(t), s))))
                    for t in turns}
        for height in (89.0, 37.3, 15.0, 1.0):
            self.assertEqual(heights(height), {height})
        self.assertEqual(str(L.sun_height(world((1.0, 0.0, -1e-9)))), "0.0")

    def test_no_direction(self):
        for z in ((0.0, 0.0, 0.0), (math.inf, 0.0, 0.0), (0.0, 0.0, math.nan)):
            self.assertIsNone(L.sun_height(world(z)), z)
        ld, issues = describe(None)
        self.assertEqual(issues, [L.SUN_NO_DIRECTION])
        self.assertEqual((ld.power, ld.color), (describe(90.0)[0].power, describe(90.0)[0].color))


class Table(Case):
    def test_it_is_the_table_of_the_docs(self):
        with open(os.path.join(support.ROOT, "docs", "FORMAT.md"), encoding="utf-8") as f:
            text = f.read()
        rows = text[text.index("| Height | Model 4: floor | facing the sun |"):].split("\n\n")[0].splitlines()[2:]
        cells = [[c.strip() for c in row.strip("|").split("|")] for row in rows]
        self.assertEqual(len(cells), 17)
        for column, model in ((2, 4), (6, HOSEK)):
            for row in cells:
                got = L.sun_irradiance(float(row[0]), model)
                for a, b in zip(got, row[column].split()):
                    self.assertAlmostEqual(a, UNIT * float(b), delta=1e-9, msg=(row[0], model))

    def test_the_rows_and_between_them(self):
        for height, pixel in ((90.0, (80.39, 66.54, 58.52)), (45.0, (75.19, 60.48, 50.67)),
                              (15.0, (50.31, 33.85, 21.36)), (12.5, (43.45, 27.69, 16.18)),
                              (1.0, (0.1941, 0.01574, 0.0)), (0.5, (0.09705, 0.00787, 0.0))):
            ld, issues = describe(height)
            self.assertLit(ld, pixel)
            self.assertEqual(issues, [], height)
        for model in (0, 1, 2, 3):
            self.assertLit(describe(15.0, sky_model=model)[0], (43.11, 28.84, 14.96))

    def test_the_zenith(self):
        """The measured 102.7 klx (150.4 W/m^2) and 140.6 W/m^2, the mean of the channels."""
        for model, want in ((4, 150.4), (HOSEK, 140.6)):
            self.assertAlmostEqual(sum(L.sun_irradiance(90.0, model)) / 3.0, want, delta=0.1)

    def test_it_only_falls_toward_the_horizon(self):
        for model in (4, HOSEK):
            before = L.sun_irradiance(80.0, model)
            for step in range(799, -1, -1):
                now = L.sun_irradiance(step / 10.0, model)
                self.assertTrue(all(b < a or a == b == 0.0 for a, b in zip(before, now)), (model, step))
                before = now
            self.assertEqual(before, (0.0, 0.0, 0.0))

    def test_rows_of_another_sun(self):
        rows = ((90.0, (4.0, 2.0, 0.0)), (30.0, (1.0, 1.0, 0.0)))
        self.assertEqual([L.by_height(rows, h) for h in (95.0, 60.0, 30.0, 10.0)],
                         [(4.0, 2.0, 0.0), (2.5, 1.5, 0.0), (1.0, 1.0, 0.0), (1.0, 1.0, 0.0)])

    def test_the_sun_has_set(self):
        for height in (0.0, -2.0, -90.0):
            for mode in (L.SUN_FILTER, L.SUN_OVERRIDE):
                ld, issues = describe(height, color_mode=mode, ozone=1.0, sky_model=HOSEK)
                self.assertEqual((ld.power, ld.color, issues), (0.0, (1.0, 1.0, 1.0), [L.SUN_SET % height]))


class Modes(Case):
    TINT = (1.0, 0.5, 0.25)

    def test_filter(self):
        ld, issues = describe(15.0, filter=self.TINT, multiplier=0.5)
        self.assertLit(ld, (50.31, 33.85 * 0.5, 21.36 * 0.25), 0.5)
        self.assertEqual(issues, [])
        ld, _ = describe(15.0, filter=(0.0, 0.0, 1.0))
        self.assertLit(ld, (0.0, 0.0, 21.36))
        self.assertEqual(ld.color, (0.0, 0.0, 1.0))
        self.assertEqual(describe(15.0, filter=(0.0, 0.0, 0.0))[0].power, 0.0)

    def test_direct(self):
        """The filter color alone, the same at every height, whatever the sky model's parameters."""
        for height in (90.0, 45.0, 10.0, 0.0):
            ld, issues = describe(height, color_mode=L.SUN_DIRECT, filter=self.TINT, multiplier=2.0, sky_model=0,
                                  turbidity=30.0, ozone=1.0)
            self.assertLit(ld, self.TINT, 2.0)
            self.assertEqual(issues, [], height)
        ld, issues = describe(-5.0, color_mode=L.SUN_DIRECT)
        self.assertLit(ld, (1.0, 1.0, 1.0))
        self.assertEqual(issues, [L.SUN_DIRECT_SET % -5.0])
        self.assertEqual(describe(None, color_mode=L.SUN_DIRECT)[1], [])

    def test_override(self):
        """The strength of the sky model's sun, the color replaced: the measured white floors at 45 and 10 degrees."""
        for height, floor in ((45.0, 43.922), (10.0, 4.0008)):
            ld, issues = describe(height, color_mode=L.SUN_OVERRIDE)
            self.assertAlmostEqual(ld.power / UNIT * math.sin(math.radians(height)), floor, delta=floor * 0.002)
            self.assertEqual((ld.color, issues), ((1.0, 1.0, 1.0), []))
        mean = (50.31 + 33.85 + 21.36) / 3.0
        self.assertLit(describe(15.0, color_mode=L.SUN_OVERRIDE, filter=self.TINT)[0], [mean * c for c in self.TINT])

    def test_a_negative_or_huge_multiplier(self):
        ld, issues = describe(45.0, multiplier=-1.0)
        self.assertEqual((ld.power, issues), (0.0, [L.NEGATIVE % ("multiplier", -1.0)]))
        ld, issues = describe(45.0, multiplier=1e38)
        self.assertEqual((ld.power, issues), (0.0, [L.OUT_OF_RANGE]))


class SkyModel(Case):
    def test_turbidity(self):
        """The dimming of models 0 to 3 against the rendered floors, within the 0.011 of the zenith's red it was checked
        to (docs/FORMAT.md)."""
        for turbidity, floors in FLOORS.items():
            for height, floor in zip(HEIGHTS, floors):
                ld, issues = describe(float(height), sky_model=HOSEK, turbidity=turbidity)
                self.assertEqual(issues, [])
                for got, want in zip(ld.color, floor):
                    self.assertAlmostEqual(ld.power * got / UNIT * math.sin(math.radians(height)), want,
                                           delta=0.011 * 77.07, msg=(turbidity, height))

    def test_the_default_model_ignores_turbidity_and_ozone(self):
        ld, issues = describe(3.0, turbidity=30.0, ozone=1.0)
        self.assertLit(ld, (4.985, 1.386, 0.1417))
        self.assertEqual(issues, [])

    def test_what_was_not_measured_takes_the_nearest(self):
        """One line that names it all; the sun is the one it names."""
        for height, asked, used, texts in (
                (45.0, dict(sky_model=9, turbidity=30.0), dict(), ("sky model 9", "sky model 4")),
                (45.0, dict(sky_model=-1), dict(sky_model=0), ("sky model -1", "sky model 0")),
                (45.0, dict(color_mode=7), dict(), ("color mode 7", "color mode 0")),
                (45.0, dict(sky_model=5, color_mode=3), dict(),
                 ("color mode 3, sky model 5", "color mode 0, sky model 4")),
                (45.0, dict(sky_model=1, turbidity=30.0), dict(sky_model=1, turbidity=20.0),
                 ("turbidity 30", "turbidity 20")),
                (45.0, dict(sky_model=1, turbidity=1.0), dict(sky_model=1, turbidity=2.0),
                 ("turbidity 1", "turbidity 2"))):
            ld, issues = describe(height, **asked)
            want, none = describe(height, **used)
            self.assertEqual((ld.power, ld.color, issues, none), (want.power, want.color, [L.SUN_NEAREST % texts], []))

    def test_ozone_is_not_imported(self):
        ld, issues = describe(10.0, sky_model=HOSEK, ozone=1.0)
        self.assertLit(ld, (29.26, 17.16, 6.666))
        self.assertEqual(issues, [L.SUN_OZONE % (1.0, 0.35)])
        self.assertEqual(describe(45.0, sky_model=1, ozone=0.3499999940395355)[1], [])  # the float32 a file holds

    def test_the_dimming_below_5_degrees(self):
        """Taken at 5 degrees, as a factor on the table's own row."""
        def factors(height):
            return [a / b for a, b in zip(L.sun_irradiance(height, HOSEK, 4.0), L.sun_irradiance(height, HOSEK))]
        for got, want in zip(factors(3.0), factors(5.0)):
            self.assertAlmostEqual(got, want, delta=1e-12)
        self.assertEqual(describe(3.0, sky_model=HOSEK, turbidity=4.0)[1],
                         [L.SUN_LOW % (3.0, 5.0)])
        self.assertEqual(describe(3.0, sky_model=HOSEK)[1], [])


@unittest.skipIf(conv is None, "numpy missing")
class Nodes(unittest.TestCase):
    def test_one_light_per_height(self):
        desc, params = conv.SceneDescription(support.MM), {}
        with mock.patch.object(L, "read_params", lambda *args: (sun(), [])):
            keys = [conv._light(None, desc, {}, params, 0, node, "n", support.MM, colors.GAMMA_ON, world(z))
                    for node, z in ((1, (0.0, 0.0, 1.0)), (2, (1.0, 0.0, 1.0)), (3, (0.0, 3.0, 3.0)),
                                    (4, (0.0, 1.0, 0.0)), (5, (0.0, 0.0, 0.0)))]
        self.assertEqual(keys, [(0, 90.0), (0, 45.0), (0, 45.0), (0, 0.0), (0, None)])
        self.assertEqual([ld.users for ld in desc.lights.values()], [[1], [2, 3], [4], [5]])
        self.assertLess(desc.lights[(0, 45.0)].power, desc.lights[(0, 90.0)].power)
        self.assertEqual(desc.issues, [(4, "light: " + L.SUN_SET % 0.0), (5, "light: " + L.SUN_NO_DIRECTION)])


class Fixtures(Case):
    SUNS = {"lights_standard": "StdSun", "environment_sky": "FixtureSkySun", "daylight_vray": "FixtureDaySun"}

    def test_the_values_the_oracles_have(self):
        names = {"turbidity": "turbidity", "ozone": "ozone", "sky_model": "sky_model", "color_mode": "color_mode",
                 "intensity_multiplier": "multiplier", "filter_color": "filter"}
        for fixture, name in self.SUNS.items():
            with cfb.CompoundFile(os.path.join(FIXTURES, fixture + ".max")) as cf:
                scene = reader_scene.Scene.from_file(cf)
            with open(os.path.join(FIXTURES, fixture + ".oracle.json"), encoding="ascii") as f:
                want = next({p["name"]: p["value"] for p in n["light"]["blocks"][0]["params"]}
                            for n in json.load(f)["nodes"] if n["name"] == name)
            node = next(scene.node(i) for i in scene.walk() if scene.node(i).name == name)
            values, issues = L.read_params(scene, scene.object_stack(node.object).base)
            self.assertEqual(issues, [], name)
            for key, ours in names.items():
                got, value = (v if isinstance(v, (tuple, list)) else [v] for v in (values[ours], want[key]))
                self.assertEqual(len(got), len(value), key)
                for a, b in zip(got, value):
                    self.assertAlmostEqual(a, b, delta=1e-6, msg=(name, key))

    @unittest.skipIf(conv is None, "numpy missing")
    def test_the_suns(self):
        """By hand between the rows: the first two 54.204 degrees high (60 and 50), the last 15.008 (20 and 15)."""
        high, low = (77.338588, 63.445204, 54.027816), (50.32344, 33.863184, 21.373296)
        for fixture, multiplier, pixel, tint in (("lights_standard", 0.5, high, (255, 230, 200)),
                                                 ("environment_sky", 0.8, high, (255, 240, 210)),
                                                 ("daylight_vray", 0.6, low, (255, 255, 255))):
            desc = conv.read(os.path.join(FIXTURES, fixture + ".max"))
            node = next(n for n in desc.nodes if n.name == self.SUNS[fixture])
            with self.subTest(node.name):
                self.assertLit(desc.lights[node.light],
                               [p * colors.srgb_to_linear(c / 255.0) for p, c in zip(pixel, tint)], multiplier)
                self.assertEqual([x for i, x in desc.issues if i == node.index], [])


if __name__ == "__main__":
    unittest.main()
