# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests of the Sky Texture helper (maxdrop/compat.py sky_type, sky_texture) and of the strength for a wanted light
or another renderer's sky (maxdrop/build/sky.py): the model picked on each Blender, what stands in for one it lacks, the
values set on a node with other properties, and the measured tables between and past their rows. No Blender:
tests/blender/checks_sky.py makes the real nodes.

    python -I -m unittest discover tests
"""
import importlib
import importlib.util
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

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _load(name, *path):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, "maxdrop", *path))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


compat = _load("maxdrop_sky_test_compat", "compat.py")
sky = _load("maxdrop_sky_test_sky", "build", "sky.py")
vraysky = importlib.import_module(support._PKG + ".convert.vraysky")
FLOORS = vraysky.FLOORS

BLENDER_4 = ("PREETHAM", "HOSEK_WILKIE", "NISHITA")
BLENDER_5 = ("SINGLE_SCATTERING", "MULTIPLE_SCATTERING", "PREETHAM", "HOSEK_WILKIE")
COMMON = ("sky_type", "sun_direction", "turbidity", "ground_albedo", "sun_disc", "sun_size", "sun_intensity",
          "sun_elevation", "sun_rotation", "altitude", "air_density", "ozone_density")


def _tree(models, haze=None):
    """A node tree whose Sky Texture has the models and, besides COMMON, the property haze; setting another one raises,
    as on a Blender node."""
    class Node:
        __slots__ = COMMON + ((haze,) if haze else ()) + ("bl_rna",)

    def new(kind):
        assert kind == "ShaderNodeTexSky"
        node = Node()
        for name in COMMON + ((haze,) if haze else ()):
            setattr(node, name, "default")
        items = [types.SimpleNamespace(identifier=m) for m in models]
        node.bl_rna = types.SimpleNamespace(properties={"sky_type": types.SimpleNamespace(enum_items=items)})
        return node
    return types.SimpleNamespace(nodes=types.SimpleNamespace(new=new))


class Pick(unittest.TestCase):
    def test_each_blender_has_the_three_models(self):
        for models, physical in ((BLENDER_4, "NISHITA"), (BLENDER_5, "SINGLE_SCATTERING")):
            self.assertEqual(("PREETHAM", None), compat.sky_type("PREETHAM", models))
            self.assertEqual(("HOSEK_WILKIE", None), compat.sky_type("HOSEK_WILKIE", models))
            self.assertEqual((physical, None), compat.sky_type(compat.SKY_PHYSICAL, models))

    def test_a_missing_model_falls_to_the_nearest_with_a_note(self):
        for wanted, models, used, note in (
                ("PREETHAM", ("SINGLE_SCATTERING", "HOSEK_WILKIE"), "HOSEK_WILKIE",
                 "this Blender has no Preetham sky: its Hosek / Wilkie sky is used"),
                ("HOSEK_WILKIE", ("SINGLE_SCATTERING", "PREETHAM"), "PREETHAM",
                 "this Blender has no Hosek / Wilkie sky: its Preetham sky is used"),
                ("PREETHAM", ("MULTIPLE_SCATTERING", "SINGLE_SCATTERING"), "SINGLE_SCATTERING",
                 "this Blender has no Preetham sky: its Single Scattering sky is used"),
                (compat.SKY_PHYSICAL, ("PREETHAM", "HOSEK_WILKIE"), "HOSEK_WILKIE",
                 "this Blender has no physical sky: its Hosek / Wilkie sky is used"),
                (compat.SKY_PHYSICAL, ("MULTIPLE_SCATTERING", "PREETHAM"), "MULTIPLE_SCATTERING", None)):
            with self.subTest(wanted=wanted, models=models):
                self.assertEqual((used, note), compat.sky_type(wanted, models))


class Node(unittest.TestCase):
    def test_only_the_properties_the_version_has(self):
        for models, haze in ((BLENDER_4, "dust_density"), (BLENDER_5, "aerosol_density"), (BLENDER_5, None)):
            with self.subTest(haze=haze):
                node, used, notes = compat.sky_texture(_tree(models, haze), compat.SKY_PHYSICAL, (0.0, 1.0, 1.0))
                self.assertEqual((models[2] if models == BLENDER_4 else models[0], []), (used, notes))
                self.assertEqual(used, node.sky_type)
                self.assertIs(False, node.sun_disc)
                self.assertEqual((1.0, 0.0, 1.0, 1.0),
                                 (node.sun_intensity, node.altitude, node.air_density, node.ozone_density))
                if haze:
                    self.assertEqual(1.0, getattr(node, haze))

    def test_the_sun_of_both_kinds_of_models(self):
        third = 1.0 / math.sqrt(3.0)
        for sun, height, turn, direction in (((0.0, 5.0, 0.0), 0.0, 0.0, (0.0, 1.0, 0.0)),
                                             ((2.0, 0.0, 0.0), 0.0, 90.0, (1.0, 0.0, 0.0)),
                                             ((0.0, -1.0, 1.0), 45.0, 180.0, (0.0, -math.sqrt(0.5), math.sqrt(0.5))),
                                             ((-1.0, 1.0, 1.0), 35.26439, -45.0, (-third, third, third))):
            for wanted in ("PREETHAM", compat.SKY_PHYSICAL):
                with self.subTest(sun=sun, wanted=wanted):
                    node = compat.sky_texture(_tree(BLENDER_5), wanted, sun)[0]
                    self.assertAlmostEqual(height, math.degrees(node.sun_elevation), 4)
                    self.assertAlmostEqual(turn, math.degrees(node.sun_rotation), 4)
                    for a, b in zip(direction, node.sun_direction):
                        self.assertAlmostEqual(a, b, 6)

    def test_a_sun_below_the_horizon(self):
        sun = (1.0, 0.0, -1.0)
        said = "the %s sky ends at the horizon: its sun, 45.0 degrees below, is put on it"
        for wanted, low, notes in (("PREETHAM", 0.0, [said % "Preetham"]),
                                   ("HOSEK_WILKIE", 0.0, [said % "Hosek / Wilkie"]),
                                   (compat.SKY_PHYSICAL, -math.sqrt(0.5), [])):
            with self.subTest(wanted=wanted):
                node, _, found = compat.sky_texture(_tree(BLENDER_4), wanted, sun)
                self.assertEqual(notes, found)
                self.assertAlmostEqual(low, node.sun_direction[2])
                self.assertAlmostEqual(math.hypot(*node.sun_direction[:2]), math.sqrt(1.0 - low * low))
                self.assertAlmostEqual(-45.0, math.degrees(node.sun_elevation))

    def test_a_sun_on_the_horizon_but_for_rounding(self):
        node, _, notes = compat.sky_texture(_tree(BLENDER_4), "PREETHAM", (1.0, 0.0, -1e-7))
        self.assertEqual((0.0, []), (node.sun_direction[2], notes))

    def test_turbidity_and_albedo(self):
        for given, used in ((1.7, 2.0), (2.5, 2.5), (10.0, 10.0), (20.0, 10.0)):
            with self.subTest(turbidity=given):
                node, _, notes = compat.sky_texture(_tree(BLENDER_5), "HOSEK_WILKIE", (0, 0, 1), given, 0.6)
                self.assertEqual((used, 0.6), (node.turbidity, node.ground_albedo))
                self.assertEqual([] if given == used else [
                    "a turbidity of %g is outside the 2 to 10 MaxDrop uses for the Hosek / Wilkie sky: %g is used"
                    % (given, used)], notes)

    def test_a_physical_sky_has_no_turbidity(self):
        node, _, notes = compat.sky_texture(_tree(BLENDER_5), compat.SKY_PHYSICAL, (0, 0, 1), 20.0, 0.6)
        self.assertEqual(("default", "default", []), (node.turbidity, node.ground_albedo, notes))

    def test_both_notes(self):
        _, used, notes = compat.sky_texture(_tree(("HOSEK_WILKIE",)), "PREETHAM", (0, 0, 1), 1.0)
        self.assertEqual(("HOSEK_WILKIE", 2), (used, len(notes)))


class Irradiance(unittest.TestCase):
    def test_every_model_of_the_helper_has_a_table(self):
        self.assertEqual(set(compat._SKY_NAMES), set(sky.PHYSICAL) | {"PREETHAM", "HOSEK_WILKIE"})
        for table in (sky.PREETHAM, sky.HOSEK_WILKIE):
            turbidities = list(table)
            self.assertEqual(sorted(turbidities), turbidities)
            self.assertEqual(compat.SKY_TURBIDITY, (turbidities[0], turbidities[-1]))

    def test_a_name_without_a_table(self):
        for name in (compat.SKY_PHYSICAL, "FUTURE_SKY"):
            with self.subTest(name=name), self.assertRaises(KeyError):
                sky.strength(name, 25.0, 45)

    def test_the_rows_fit_their_heights(self):
        for heights, rows in ((sky.HEIGHTS, sky.PHYSICAL.values()), (sky.DAY_HEIGHTS, sky.PREETHAM.values()),
                              (sky.DAY_HEIGHTS, [row for rows in sky.HOSEK_WILKIE.values() for row in rows])):
            self.assertEqual(sorted(heights), list(heights))
            for row in rows:
                self.assertEqual(len(heights), len(row))
                self.assertGreater(min(row), 0.0)
        self.assertEqual({len(sky.ALBEDOS)}, {len(rows) for rows in sky.HOSEK_WILKIE.values()})

    def test_measured_rows(self):
        # docs/FORMAT.md: pi x the mean of the floor's three channels
        for args, floor in ((("NISHITA", 45), (2.328, 2.912, 4.16)), (("SINGLE_SCATTERING", 10), (1.448, 1.824, 2.27)),
                            (("MULTIPLE_SCATTERING", 90), (3.009, 5.16, 9.083)),
                            (("PREETHAM", 45), (0.3454, 0.5013, 0.8822)),
                            (("PREETHAM", 10, 5.0), (0.2523, 0.2694, 0.2913)),
                            (("HOSEK_WILKIE", 45, 10.0, 0.0), (0.2273, 0.2262, 0.2209))):
            with self.subTest(args=args):
                self.assertAlmostEqual(1.0, sky.irradiance(*args) / (math.pi * sum(floor) / 3.0), delta=0.001)

    def test_between_the_rows(self):
        # rendered on 5.2 at values the tables do not have
        for args, rendered in ((("SINGLE_SCATTERING", 52), 10.122), (("NISHITA", 17), 7.397),
                               (("PREETHAM", 45, 2.75), 1.896), (("PREETHAM", 20, 6.0), 1.510),
                               (("HOSEK_WILKIE", 45), 0.2414), (("HOSEK_WILKIE", 60, 5.0, 0.2), 0.3729)):
            with self.subTest(args=args):
                self.assertAlmostEqual(1.0, sky.irradiance(*args) / rendered, delta=0.015)

    def test_past_the_ends(self):
        for args, end in ((("NISHITA", -30), ("NISHITA", -5)), (("NISHITA", 91), ("NISHITA", 90)),
                          (("PREETHAM", -10, 1.0), ("PREETHAM", 0, 2.0)),
                          (("PREETHAM", 45, 20.0), ("PREETHAM", 45, 10.0)),
                          (("HOSEK_WILKIE", 45, 4.0, 2.0), ("HOSEK_WILKIE", 45, 4.0, 1.0))):
            with self.subTest(args=args):
                self.assertEqual(sky.irradiance(*end), sky.irradiance(*args))

    def test_strength(self):
        for args in (("NISHITA", 45), ("PREETHAM", 12, 3.3), ("HOSEK_WILKIE", 33, 6.5, 0.3)):
            with self.subTest(args=args):
                value = sky.strength(args[0], 25.3, *args[1:])
                self.assertAlmostEqual(25.3, value * sky.irradiance(*args))
        self.assertEqual(0.0, sky.strength("NISHITA", 0.0, 45))


class Matching(unittest.TestCase):
    """The strength at which a sky is as bright as V-Ray's (maxdrop/convert/vraysky.py FLOORS)."""
    MODELS = {0: ("PREETHAM",), 3: ("HOSEK_WILKIE",), 4: ("NISHITA", "SINGLE_SCATTERING")}

    def test_v_rays_irradiance(self):
        """docs/FORMAT.md, "Daylight, measured", its column E: strength x Blender's light, at the radiance of V-Ray's
        white environment."""
        radiance = 1500.0 / (683.0 * math.pi)
        for model, rows in ((4, ((90, 29.4), (45, 25.3), (10, 10.9), (0, 1.28), (-5, 0.138))),
                            (0, ((90, 49.0), (30, 33.3), (2, 16.9))), (3, ((90, 35.7), (30, 26.7), (2, 7.05)))):
            for name in self.MODELS[model]:
                for height, wanted in rows:
                    with self.subTest(name=name, height=height):
                        got = radiance * sky.matching(name, FLOORS[model], height) * sky.irradiance(name, height)
                        self.assertAlmostEqual(1.0, got / wanted, delta=0.005)

    def test_the_models_asked_for_are_the_helpers(self):
        self.assertEqual(set(compat._SKY_ORDER), {asked for _name, asked in vraysky.MODELS.values()})

    def test_every_row_and_turbidity(self):
        for model, names in self.MODELS.items():
            self.assertEqual(sorted(FLOORS[model]), list(FLOORS[model]))
            for turbidity, rows in FLOORS[model].items():
                self.assertEqual(sorted(rows), list(rows))
                for name in names:
                    for height, pixel in rows:
                        light = sky.matching(name, FLOORS[model], height, turbidity) * \
                            sky.irradiance(name, height, turbidity)
                        self.assertAlmostEqual(math.pi * pixel, light, places=9)

    def test_hosek_is_v_rays_sky(self):
        """The same sky in other units: one strength at every height and turbidity."""
        for turbidity, rows in FLOORS[3].items():
            for height, _pixel in rows:
                self.assertAlmostEqual(182.0, sky.matching("HOSEK_WILKIE", FLOORS[3], height, turbidity), delta=1.2)

    def light(self, name, floors, height, turbidity=2.5):
        """The white floor's pixel under the sky at its strength: V-Ray's own at a row."""
        return sky.matching(name, floors, height, turbidity) * sky.irradiance(name, height, turbidity) / math.pi

    def test_a_height_left_out(self):
        """What a height between the rows is off by, at most (docs/FORMAT.md): each inner row from its two
        neighbours, at every turbidity."""
        for model, names in self.MODELS.items():
            for turbidity, rows in FLOORS[model].items():
                for i, name in ((i, name) for i in range(1, len(rows) - 1) for name in names):
                    height, pixel = rows[i]
                    got = self.light(name, {turbidity: rows[:i] + rows[i + 1:]}, height, turbidity) / pixel
                    limit = {-2: 0.26, 0: 0.09}.get(height, 0.05 if model or turbidity == 2.5 else 0.06)
                    self.assertAlmostEqual(1.0, got, delta=limit, msg="%s %g %g" % (name, height, turbidity))

    def test_a_turbidity_left_out(self):
        for model in (0, 3):
            for left in (2.5, 3.0, 5.0):
                floors = {t: rows for t, rows in FLOORS[model].items() if t != left}
                for height, pixel in FLOORS[model][left]:
                    got = self.light(self.MODELS[model][0], floors, height, left) / pixel
                    self.assertAlmostEqual(1.0, got, delta=0.055, msg="%s %g %g" % (model, height, left))

    def test_a_sinking_sun_never_brightens_the_ground(self):
        for name in self.MODELS[4]:
            light = [self.light(name, FLOORS[4], h / 4.0) for h in range(-24, 361)]
            self.assertEqual(sorted(light), light)

    def test_a_floor_that_is_the_same_at_every_height(self):
        """A CIE sky's: exact from its one row's height up, fading below it."""
        floors = {2.5: ((2, 16.7),)}
        for name in self.MODELS[4]:
            for height in (2, 3.4, 7, 15, 52, 90):
                self.assertAlmostEqual(16.7, self.light(name, floors, height), places=9)
            self.assertLess(self.light(name, floors, 0), 16.7)

    def test_past_the_rows_the_strength_stays(self):
        for args, end in (((-3, 2.5), (2, 2.5)), ((45, 1.0), (45, 2.0)), ((45, 20.0), (45, 10.0))):
            self.assertEqual(sky.matching("PREETHAM", FLOORS[0], *end), sky.matching("PREETHAM", FLOORS[0], *args))


if __name__ == "__main__":
    unittest.main()
