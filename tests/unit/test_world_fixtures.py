# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The fixtures of one environment source each (environment_color, environment_vray_color, environment_vray_map,
environment_dome, daylight_vray, corona_environment): the source as the reader finds it where the oracle cannot say it,
and the dome's World. No Blender (which source each kind of ray gets: test_environment.py).

    python -I -m unittest discover tests
"""
import importlib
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
from maxdrop_unit_tests.lights_support import _PKG, colors, conv, L, ROOT, texmaps  # noqa: E402 (after the loader)
from maxdrop_unit_tests.parity_support import cfb, classids, environment, materials, scene  # noqa: E402


def _path(name):
    return os.path.join(ROOT, "tests", "fixtures", name + ".max")


class EnvironmentMap(unittest.TestCase):
    def test_the_bitmap_is_a_spherical_environment(self):
        """The mapping kind and mapping are chunks 0x9005 and 0x9009 of the coordinates object, which the oracle leaves
        out: the environment's Bitmap of two fixtures, the Skylight's of environment_owner."""
        for name, bitmap, offset in (("environment_vray_map", "FixtureEnvPicBitmap", 0.15),
                                     ("environment", "FixtureEnvBitmap", 0.0), ("environment_owner", None, 0.0)):
            with self.subTest(name), cfb.CompoundFile(_path(name)) as cf:
                s = scene.Scene.from_file(cf)
                bitmaps = [i for i in range(len(s)) if s.is_a(i, classids.SC_TEXMAP, classids.BITMAP_TEX)]
                if bitmap is not None:
                    self.assertEqual(bitmaps, [s.refs(environment(s))[5]])
                self.assertEqual(len(bitmaps), 1)
                m = materials.MaterialGraph(s).get(bitmaps[0])
                self.assertIn(bitmap, (None, m.name))
                coords = next(p for p in m.parts.values() if p.superclass == classids.SC_UVGEN)
                self.assertEqual([s.chunk(coords.index).first(c).unpack("<I")[0] for c in (0x9005, 0x9009)], [1, 1])
                place = materials.placement(s, coords.index)
                self.assertEqual((place.environment, place.env_mapping), (True, 1))
                self.assertAlmostEqual(coords.legacy[0].get(0), offset, delta=1e-6)  # the U offset
                del s, m, coords


@unittest.skipIf(conv is None, "numpy missing")
class Worlds(unittest.TestCase):
    def test_the_map_is_the_world(self):
        """environment_vray_map: its Bitmap turned a quarter less the U offset (0.15 of a turn), as it is stored."""
        read = {k: importlib.import_module("%s.reader.%s" % (_PKG, k)) for k in ("assets", "cfb", "materials", "scene")}
        rules = importlib.import_module(_PKG + ".convert.materials")
        source = conv.read(_path("environment_vray_map")).world.main
        with read["cfb"].CompoundFile(_path("environment_vray_map")) as cf:
            s = read["scene"].Scene.from_file(cf)
            graph = read["materials"].MaterialGraph(s)
            found = types.SimpleNamespace(find=lambda path, resolved: ("found", path))
            tex = texmaps.TexmapConverter(graph, read["assets"].AssetTable.from_file(cf), textures=found,
                                          swatches=colors.of_scene(s))
            dt, issues = L.dome_texture(tex.convert(rules.MapRef(source.texmap), texmaps.COLOR, source.color), graph,
                                        environment=True)
            del s, graph, tex
        self.assertEqual((dt.image.name, dt.amount, dt.shown, issues), ("fixture_dome.png", 1.0, False, []))
        self.assertAlmostEqual(dt.turn, math.radians(90.0 - 54.0), delta=1e-6)

    def test_the_dome_is_the_world(self):
        """environment_dome: its color (120, 170, 255) decoded from sRGB (saved with the gamma off), multiplier 1.6 in
        the default units, invisible, the whole sphere."""
        dd = conv.read(_path("environment_dome")).dome
        self.assertEqual((dd.name, dd.hemisphere, dd.camera, dd.diffuse, dd.glossy, dd.texmap),
                         ("FixtureEnvDome", False, False, True, True, None))
        self.assertAlmostEqual(dd.radiance, 1.6 * L.DOME_RADIANCE[L.UNITS_DEFAULT], delta=1e-6)
        for got, swatch in zip(dd.color, (120, 170, 255)):
            self.assertAlmostEqual(got, ((swatch / 255.0 + 0.055) / 1.055) ** 2.4, delta=1e-5)


if __name__ == "__main__":
    unittest.main()
