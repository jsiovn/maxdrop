# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests of maxdrop/convert/environment.py: RenderEnvironment as the oracle has it, the source each kind of ray gets
in every fixture and for made-up environments, and damaged ones. No Blender.

    python -I -m unittest discover tests
"""
import glob
import importlib
import json
import os
import struct
import sys
import types
import unittest

_TESTS = "maxdrop_unit_tests"  # tests/unit as a package: its files share their support modules, alone or under discover
if _TESTS not in sys.modules:
    _tests = types.ModuleType(_TESTS)
    _tests.__path__ = [os.path.dirname(os.path.abspath(__file__))]
    sys.modules[_TESTS] = _tests
from maxdrop_unit_tests import lights_support as support  # noqa: E402 (after the loader)

L, conv, classids, colors = support.L, support.conv, support.classids, support.colors
E = importlib.import_module(support._PKG + ".convert.environment")
texmaps = support.texmaps
cfb = importlib.import_module(support._PKG + ".reader.cfb")
chunks = importlib.import_module(support._PKG + ".reader.chunks")
reader_scene = importlib.import_module(support._PKG + ".reader.scene")

FIXTURES = os.path.join(support.ROOT, "tests", "fixtures")
DEFAULT_UNIT = L.DOME_RADIANCE[L.UNITS_DEFAULT]
VRAY, CORONA, SCANLINE = classids.VRAY_RENDERER, texmaps.CORONA_RENDERER, classids.SCANLINE_RENDERER
SKY = E.MAP % "VRaySky"
# fixture -> (camera, diffuse, glossy, transmission): "dome", "color" (the background's) or None; its lines
WORLDS = {
    "environment_color": (("color", None, "color", "color"), []),
    "environment_vray_color": (("color",) * 4, []),
    "environment_dome": (("color", "dome", "dome", "color"), []),
    "environment": (("color",) * 4, [E.MAP % "Bitmap", E.AMBIENT, E.TINT, E.LEVEL % 1.3]),
    "environment_vray_map": (("color",) * 4, [E.MAP % "Bitmap"]),
    "vray_dome": ((None, "dome", "dome", "dome"), []),
    "vray_lights": (("dome",) * 4, []),
    "lights_standard": (None, [SKY]),
    "daylight_vray": (None, [SKY]),
    "corona_lights": (None, [E.MAP % "CoronaSky"]),
    "corona_environment": (None, [E.MAP % "CoronaSky"]),
}


def _open(name):
    with cfb.CompoundFile(os.path.join(FIXTURES, name + ".max")) as cf:
        return reader_scene.Scene.from_file(cf)


def _env(**changes):
    """An Environment with V-Ray current and a red background, else 3ds Max's defaults."""
    env = E.Environment(VRAY, "V-Ray", None, "", False, (0.5, 0.0, 0.0), E.BLACK, E.WHITE, 1.0)
    return env._replace(**changes)


def _dome(**switches):
    return L.DomeDescription(7, "Dome", radiance=1.0, **switches)


def _kinds(wd):
    return None if wd is None else tuple(
        None if s is None else "dome" if isinstance(s, L.DomeDescription) else "color"
        for s in (wd.camera, wd.diffuse, wd.glossy, wd.transmission))


class Read(unittest.TestCase):
    def test_every_fixture_as_the_oracle_has_it(self):
        for path in sorted(glob.glob(os.path.join(FIXTURES, "*.oracle.json"))):
            name = os.path.basename(path)[:-len(".oracle.json")]
            with open(path, encoding="ascii") as f:
                want = json.load(f).get("environment")
            if not want:
                continue
            with self.subTest(name):
                env, issues = E.read(_open(name))
                self.assertEqual((issues, env.use_map, env.map is None), ([], want["use_map"], want["map"] is None))
                for key in ("background", "ambient", "tint"):
                    for got, value in zip(getattr(env, key), want[key]):
                        self.assertAlmostEqual(got, value, delta=1e-6, msg=key)
                self.assertAlmostEqual(env.level, want["level"], delta=1e-6)

    def test_the_renderer_and_the_map_are_named(self):
        got = {name: E.read(_open(name))[0] for name in ("environment_color", "environment", "corona_environment")}
        self.assertEqual([(e.renderer, e.renderer_name, e.map_name) for e in got.values()],
                         [(SCANLINE, "Scanline Renderer", ""), (VRAY, "V-Ray 5, update 2.1", "Bitmap"),
                          (CORONA, "Corona", "CoronaSky")])

    def test_an_animated_color_is_its_first_frame_and_a_line(self):
        """The keyed Bezier Colors of pblock_animated, read as the environment's would be."""
        scene, keyed = _open("pblock_animated"), []
        for i in range(len(scene)):
            if scene.is_a(i, classids.SC_CTRL_POINT3, classids.BEZIER_COLOR) and E._keys(scene, i) > 1:
                issues = []
                value = E._value(scene, i, "background color", E.BLACK, issues)
                self.assertEqual(len(value), 3)
                self.assertIn(E.ANIMATED % "background color", issues)
                keyed.append(i)
        self.assertTrue(keyed)

    def test_a_value_that_cannot_be_read_is_the_default_and_a_line(self):
        scene, issues = _open("environment"), []
        holder = next(i for i in range(len(scene)) if scene.is_a(i, classids.SC_RENDER_ENVIRONMENT,
                                                                 classids.RENDER_ENVIRONMENT))
        refs = scene.refs(holder)
        self.assertEqual(E._value(scene, refs[E.MAP_SLOT], "background color", E.BLACK, issues), E.BLACK)
        self.assertEqual(len(issues), 1, issues)
        self.assertTrue(issues[0].startswith("the background color: "), issues)
        issues = []
        self.assertEqual(E._value(scene, refs[E.LEVEL_SLOT], "background color", E.BLACK, issues), E.BLACK)  # a number
        self.assertEqual(issues, [E.KIND % "background color"])
        self.assertEqual(E._value(scene, None, "global light level", 1.0, []), 1.0)


class _Leaf:
    container = False

    def __init__(self, data):
        self.data = data

    def unpack(self, fmt):
        if len(self.data) < struct.calcsize(fmt):
            raise chunks.ChunkError("%d bytes" % len(self.data))
        return struct.unpack_from(fmt, self.data)


class _Stub:
    """A scene of one RenderEnvironment object without references; refs or the Use Map chunk may be damaged."""

    def __init__(self, use_map=b"\x01\0\0\0", damaged=False):
        self.classes = [types.SimpleNamespace(superclass=classids.SC_RENDER_ENVIRONMENT,
                                              class_id=classids.RENDER_ENVIRONMENT, index=0)]
        self.use_map, self.damaged = use_map, damaged

    def __len__(self):
        return 1

    def class_index(self, i):
        return i

    def refs(self, i):
        if self.damaged:
            raise chunks.ChunkError("damaged references")
        return {}

    def chunk(self, i):
        return types.SimpleNamespace(container=True, first=lambda cid: _Leaf(self.use_map) if cid == E.USE_MAP
                                     else None)


class Damaged(unittest.TestCase):
    def test_without_references_the_defaults(self):
        env, issues = E.read(_Stub())
        self.assertEqual((env, issues), (E.Environment(None, "", None, "", True, E.BLACK, E.BLACK, E.WHITE, 1.0), []))

    def test_damaged_references_cost_the_environment_and_a_line(self):
        self.assertEqual(E.read(_Stub(damaged=True)), (None, [E.UNREAD % "damaged references"]))

    def test_a_reference_past_the_objects_costs_the_environment_and_a_line(self):
        scene = _open("environment")
        scene._target = types.MethodType(lambda self, i, value: type(self)._target(self, i, value + len(self)), scene)
        env, issues = E.read(scene)
        self.assertIsNone(env)
        self.assertEqual(len(issues), 1, issues)
        self.assertIn("outside the %d objects" % len(scene), issues[0])

    def test_a_short_use_map_is_off_and_a_line(self):
        env, issues = E.read(_Stub(use_map=b"\x01"))
        self.assertEqual((env.use_map, issues), (False, [E.SWITCH % "1 bytes"]))

    def test_without_the_object_nothing(self):
        stub = _Stub()
        stub.classes = []
        self.assertEqual(E.read(stub), (None, []))


@unittest.skipIf(conv is None, "numpy missing")
class Fixtures(unittest.TestCase):
    def test_the_source_of_each_kind_of_ray(self):
        """Every other fixture (a black background, no dome) gives no World and no line."""
        for path in sorted(glob.glob(os.path.join(FIXTURES, "*.max"))):
            name = os.path.basename(path)[:-len(".max")]
            with self.subTest(name):
                desc = conv.read(path)
                want, lines = WORLDS.get(name, (None, []))
                self.assertEqual(_kinds(desc.world), want)
                self.assertEqual([r for i, r in desc.issues if i == conv.ENVIRONMENT], ["light: " + x for x in lines])

    def test_the_background_of_environment_vray_color(self):
        """(70, 110, 160), saved with the gamma off: decoded, shown; V-Ray's strength (maxdrop-zuw.4.4)."""
        source = conv.read(os.path.join(FIXTURES, "environment_vray_color.max")).world.camera
        for got, swatch in zip(source.color, (70, 110, 160)):
            self.assertAlmostEqual(got, colors.srgb_to_linear(swatch / 255.0), delta=1e-6)
        self.assertEqual((source.name, source.radiance, source.shown, source.texmap, source.hemisphere),
                         ("Environment", DEFAULT_UNIT, True, None, False))


class Precedence(unittest.TestCase):
    def world(self, dome=None, swatches=colors.GAMMA_ON, **changes):
        return E.world(dome, _env(**changes), swatches)

    def test_the_strength_and_the_swatch_rule(self):
        for renderer, radiance in ((VRAY, DEFAULT_UNIT), (SCANLINE, DEFAULT_UNIT), (CORONA, 1.0)):
            for swatches, red in ((colors.GAMMA_ON, 0.5), (colors.GAMMA_OFF, colors.srgb_to_linear(0.5))):
                source = self.world(renderer=renderer, swatches=swatches)[0].main
                self.assertEqual((source.radiance, source.color, source.shown),
                                 (radiance, (red, 0.0, 0.0), not swatches.linear))

    def test_which_renderer_lights_with_it(self):
        for renderer, name, diffuse, lines in (
                (VRAY, "V-Ray", "color", []), (CORONA, "Corona", "color", []), (SCANLINE, "Scanline", None, []),
                (classids.ClassId(1, 2), "Other", None, [E.RENDERER % "Other"]),
                (None, "", None, [E.RENDERER % "not known"])):
            with self.subTest(name):
                wd, issues = self.world(renderer=renderer, renderer_name=name)
                self.assertEqual((_kinds(wd), issues), (("color", diffuse, "color", "color"), lines))
                self.assertEqual(wd.main.diffuse, diffuse is not None)
                self.assertEqual(self.world(renderer=renderer, renderer_name=name, background=E.BLACK), (None, []))

    def test_a_dome_that_lights_under_another_renderer(self):
        """The renderer's line speaks of the background alone: the invisible dome is the diffuse rays' source."""
        wd, issues = self.world(_dome(camera=False), renderer=None, renderer_name="")
        self.assertEqual((_kinds(wd), issues), (("color", "dome", "dome", "color"), [E.RENDERER % "not known"]))
        self.assertIn("the background color is not seen by diffuse rays", issues[0])

    def test_a_dome_over_a_background(self):
        """V-Ray 5.2 (docs/FORMAT.md, "A dome and the environment"): the rays a dome leaves see the background."""
        for switches, want in (({}, ("dome",) * 4), ({"camera": False}, ("color", "dome", "dome", "color")),
                               ({"diffuse": False}, ("dome", "color", "dome", "dome")),
                               ({"glossy": False}, ("dome", "dome", "color", "dome")),
                               ({"camera": False, "diffuse": False, "glossy": False}, ("color",) * 4)):
            with self.subTest(switches):
                dome = _dome(**switches)
                wd, issues = self.world(dome)
                self.assertEqual(_kinds(wd), want)
                self.assertIs(wd.main is dome, "dome" in want)
                self.assertEqual(issues, [E.DROPPED % ("the background color", "the dome light Dome")]
                                 if not switches else [] if "dome" in want else
                                 [E.NO_RAY % ("the dome light Dome", "the background color")])
        wd, _issues = self.world(_dome(diffuse=False), renderer=SCANLINE)
        self.assertEqual(_kinds(wd), ("dome", None, "dome", "dome"))

    def test_a_dome_over_black_is_the_world_as_before(self):
        """Its switches alone; glass shows it whatever they are (Cycles has no switch set for transmission rays)."""
        for switches, want in (({}, ("dome",) * 4), ({"camera": False}, (None, "dome", "dome", "dome")),
                               ({"diffuse": False, "glossy": False}, ("dome", None, None, "dome"))):
            wd, issues = self.world(_dome(**switches), background=E.BLACK)
            self.assertEqual((_kinds(wd), issues, len(wd.sources())), (want, [], 1), switches)
        self.assertEqual(_kinds(E.world(_dome(), None, colors.GAMMA_ON)[0]), ("dome",) * 4)

    def test_a_map_counts_with_use_map_on(self):
        self.assertEqual(self.world(map=3, map_name="Noise", use_map=True)[1], [E.MAP % "Noise"])
        self.assertEqual(self.world(map=3, map_name="Noise")[1], [])
        self.assertEqual(self.world(use_map=True)[1], [])
        self.assertEqual(self.world(map=3, map_name="Noise", use_map=True, background=E.BLACK), (None,
                                                                                               [E.MAP % "Noise"]))

    def test_sources_and_rays(self):
        dome = _dome(camera=False)
        wd, _issues = self.world(dome)
        back = wd.camera
        self.assertEqual((wd.sources(), wd.rays(dome), wd.rays(back)),
                         ([dome, back], ["diffuse", "glossy"], ["camera", "transmission"]))


if __name__ == "__main__":
    unittest.main()
