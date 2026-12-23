# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The fixtures of one environment source each (environment_color, environment_vray_color, environment_vray_map,
environment_dome, daylight_vray, corona_environment): the source as the reader finds it where the oracle cannot say it,
and which of them gives a World. No Blender.

    python -I -m unittest discover tests
"""
import os
import sys
import types
import unittest

_TESTS = "maxdrop_unit_tests"  # tests/unit as a package: its files share their support modules, alone or under discover
if _TESTS not in sys.modules:
    _tests = types.ModuleType(_TESTS)
    _tests.__path__ = [os.path.dirname(os.path.abspath(__file__))]
    sys.modules[_TESTS] = _tests
from maxdrop_unit_tests.lights_support import conv, L, ROOT  # noqa: E402 (after the loader)
from maxdrop_unit_tests.parity_support import cfb, classids, environment, materials, scene  # noqa: E402

WITHOUT_WORLD = ("environment_color", "environment_vray_color", "environment_vray_map", "daylight_vray",
                 "corona_environment")


def _path(name):
    return os.path.join(ROOT, "tests", "fixtures", name + ".max")


class EnvironmentMap(unittest.TestCase):
    def test_the_bitmap_is_a_spherical_environment(self):
        """environment_vray_map: the mapping kind is a chunk of the coordinates object, which the oracle leaves out."""
        with cfb.CompoundFile(_path("environment_vray_map")) as cf:
            s = scene.Scene.from_file(cf)
            m = materials.MaterialGraph(s).get(s.refs(environment(s))[L.ENVIRONMENT_MAP_SLOT])
            coords = next(p for p in m.parts.values() if p.superclass == classids.SC_UVGEN)
            place = materials.placement(s, coords.index)
            self.assertEqual((m.name, place.environment, place.env_mapping), ("FixtureEnvPicBitmap", True, 1))
            self.assertAlmostEqual(coords.legacy[0].get(0), 0.15, delta=1e-6)  # the U offset
            del s, m, coords


@unittest.skipIf(conv is None, "numpy missing")
class Worlds(unittest.TestCase):
    def test_the_dome_is_the_world(self):
        """environment_dome: its color (120, 170, 255) decoded from sRGB (saved with the gamma off), multiplier 1.6 in
        the default units, invisible, the whole sphere; the background beside it is not read yet."""
        dd = conv.read(_path("environment_dome")).dome
        self.assertEqual((dd.name, dd.hemisphere, dd.camera, dd.diffuse, dd.glossy, dd.texmap),
                         ("FixtureEnvDome", False, False, True, True, None))
        self.assertAlmostEqual(dd.radiance, 1.6 * L.DOME_RADIANCE[L.UNITS_DEFAULT], delta=1e-6)
        for got, swatch in zip(dd.color, (120, 170, 255)):
            self.assertAlmostEqual(got, ((swatch / 255.0 + 0.055) / 1.055) ** 2.4, delta=1e-5)

    def test_the_others_give_none_yet(self):
        for name in WITHOUT_WORLD:
            with self.subTest(name):
                self.assertIsNone(conv.read(_path(name)).dome)


if __name__ == "__main__":
    unittest.main()
