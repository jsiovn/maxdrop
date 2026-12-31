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
from unittest import mock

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
reader_materials = importlib.import_module(support._PKG + ".reader.materials")

FIXTURES = os.path.join(support.ROOT, "tests", "fixtures")
DEFAULT_UNIT = L.DOME_RADIANCE[L.UNITS_DEFAULT]
VRAY, CORONA, SCANLINE = classids.VRAY_RENDERER, texmaps.CORONA_RENDERER, classids.SCANLINE_RENDERER
COLOR, MAP = "the background color", "the environment map"  # the sources' labels
WRAPPED = "the map of V-Ray's GI override is a Color Correction: not imported yet (environment -> World is later work)"
READ_ISSUES = {"environment": [E.MATTE], "environment_wrapped": [WRAPPED]}  # of the environment itself, as it is read
# fixture -> (camera, diffuse, glossy, transmission): "dome", "map" (the environment's), "sky" (its VRaySky's),
# "color" (the background's),
# the name of V-Ray's override or of the Skylight, or None; its lines
WORLDS = {
    "environment_color": (("color", None, "color", "color"), []),
    "environment_vray_color": (("color",) * 4, []),
    "environment_dome": (("color", "dome", "dome", "color"), []),
    "environment": (("map", "V-Ray's GI override", "V-Ray's reflection / refraction override",
                     "V-Ray's refraction override"), [E.MATTE, E.AMBIENT, E.TINT, E.LEVEL % 1.3]),
    "environment_vray_map": (("map",) * 4, []),
    "vray_dome": ((None, "dome", "dome", "dome"), []),
    "vray_lights": (("dome",) * 4, []),
    "lights_standard": (("sky", "the Skylight StdSky", "sky", "sky"), []),
    "environment_sky": ((None, "the Skylight FixtureSkyLight", None, None), []),
    "daylight_vray": (("sky",) * 4, []),
    "corona_lights": (("Corona's direct visibility override", "Corona's environment color",
                       "Corona's reflections override", "Corona's refractions override"),
                      ["the map of Corona's reflections override is a Checker: not imported yet (environment -> World "
                       "is later work)"]),
    "corona_environment": (("sky",) * 4, []),
    "exposure_vray": (("color",) * 4, []),
    "environment_wrapped": (("color", "V-Ray's GI override", "color", "color"), [WRAPPED, E.MAP % "Color Correction"]),
}


def _open(name):
    with cfb.CompoundFile(os.path.join(FIXTURES, name + ".max")) as cf:
        return reader_scene.Scene.from_file(cf)


def _env(**changes):
    """An Environment with V-Ray current and a red background, else 3ds Max's defaults."""
    env = E.Environment(VRAY, "V-Ray", None, "", "", False, (0.5, 0.0, 0.0), E.BLACK, E.WHITE, 1.0)
    return env._replace(**changes)


BITMAP = dict(map=3, map_name="Bitmap", use_map=True)  # a map that is converted


def _dome(**switches):
    return L.DomeDescription(7, "Dome", radiance=1.0, **switches)


def _kind(s):
    if s is None or isinstance(s, L.DomeDescription):
        return None if s is None else "dome"
    if isinstance(s, (E.OverrideSource, E.OwnSource)) or s.node is not None:
        return s.label
    if s.sky is not None:
        return "sky"
    return "color" if s.texmap is None else "map"


def _kinds(wd):
    return None if wd is None else tuple(_kind(s) for s in (wd.camera, wd.diffuse, wd.glossy, wd.transmission))


class Read(unittest.TestCase):
    def test_every_fixture_as_the_oracle_has_it(self):
        for path in sorted(glob.glob(os.path.join(FIXTURES, "*.oracle.json"))):
            name = os.path.basename(path)[:-len(".oracle.json")]
            with open(path, encoding="ascii") as f:
                want = json.load(f).get("environment")
            if not want or name == "corona_lights":  # Corona's own environment: test_environment_corona
                continue
            with self.subTest(name):
                env, issues = E.read(_open(name))
                self.assertEqual((issues, env.use_map, env.map is None),
                                 (READ_ISSUES.get(name, []), want["use_map"], want["map"] is None))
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


class WhichMap(unittest.TestCase):
    """Which map in use is converted (Environment.map_issue): by its class and its mapping."""

    @classmethod
    def setUpClass(cls):
        cls.scene = _open("environment")
        cls.bitmap = E.read(cls.scene)[0].map

    def test_a_bitmap_in_spherical_environment_mapping_alone(self):
        place = reader_materials.placement
        for changes, mapping in (({}, None), ({"env_mapping": 2}, "cylindrical environment"),
                                 ({"env_mapping": 3}, "shrink-wrap environment"),
                                 ({"env_mapping": 4}, "screen environment"), ({"environment": False}, "texture"),
                                 ({"env_mapping": 9}, "an unknown environment mapping")):
            with mock.patch.object(reader_materials, "placement",
                                   lambda *args, changes=changes: place(*args)._replace(**changes)):
                self.assertEqual(E.read(self.scene)[0].map_issue,
                                 "" if mapping is None else E.MAP_MAPPING % ("Bitmap", mapping))

    def test_a_vray_bitmap_in_spherical_mapping_alone(self):
        """The fixture's one, of V-Ray's GI override; no fixture has a VRayBitmap in the environment slot."""
        i = next(i for i in range(len(self.scene)) if self.scene.is_a(i, classids.SC_TEXMAP, classids.VRAY_BITMAP))
        self.assertEqual(E._map_issue(self.scene, i, "VRayBitmap"), "")
        for kind, mapping in ((0, "angular"), (4, "3ds Max standard"), (None, "type None"), ("2", "type '2'"),
                              ((2, 0), "type (2, 0)")):
            with mock.patch.object(reader_materials.MtlBase, "param", lambda *args, kind=kind: kind):
                self.assertEqual(E._map_issue(self.scene, i, "VRayBitmap"), E.MAP_MAPPING % ("VRayBitmap", mapping))

    def test_another_class_or_what_is_no_map(self):
        material = next(i for i in range(len(self.scene)) if (self.scene.entry(i) or self.scene.classes[0]).superclass
                        == classids.SC_MATERIAL)
        self.assertEqual(E._map_issue(self.scene, material, "VRayMtl"), E.MAP % "VRayMtl")
        renderer = next(i for i in range(len(self.scene)) if self.scene.entry(i) is not None
                        and self.scene.entry(i).class_id == VRAY)
        self.assertEqual(E._map_issue(self.scene, renderer, "V-Ray"), E.MAP % "V-Ray")

    def test_a_damaged_bitmap_is_a_line(self):
        with mock.patch.object(reader_materials.MaterialGraph, "get", side_effect=chunks.ChunkError("cut short")):
            self.assertEqual(E.read(self.scene)[0].map_issue, E.MAP_UNREAD % "cut short")

    def test_a_map_switched_off_is_not_looked_at(self):
        env = E.read(_open("environment_sky"))[0]
        self.assertEqual((env.map_name, env.map_issue, env.use_map), ("VRaySky", "", False))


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
        self.assertEqual((env, issues),
                         (E.Environment(None, "", None, "", "", True, E.BLACK, E.BLACK, E.WHITE, 1.0, index=0), []))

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
        """Every other fixture (a black background, no dome, no Skylight that lights) gives no World and no line."""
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
                (classids.ClassId(1, 2), "Other", None, [E.RENDERER % ("Other", COLOR)]),
                (None, "", None, [E.RENDERER % ("not known", COLOR)])):
            with self.subTest(name):
                wd, issues = self.world(renderer=renderer, renderer_name=name)
                self.assertEqual((_kinds(wd), issues), (("color", diffuse, "color", "color"), lines))
                self.assertEqual(wd.main.diffuse, diffuse is not None)
                self.assertEqual(self.world(renderer=renderer, renderer_name=name, background=E.BLACK), (None, []))

    def test_a_dome_that_lights_under_another_renderer(self):
        """The renderer's line speaks of the background alone: the invisible dome is the diffuse rays' source."""
        wd, issues = self.world(_dome(camera=False), renderer=None, renderer_name="")
        self.assertEqual((_kinds(wd), issues),
                         (("color", "dome", "dome", "color"), [E.RENDERER % ("not known", COLOR)]))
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
        noise = dict(map=3, map_name="Noise", map_issue=E.MAP % "Noise", use_map=True)
        wd, issues = self.world(**noise)
        self.assertEqual((_kinds(wd), issues), (("color",) * 4, [E.MAP % "Noise"]))
        self.assertEqual(self.world(background=E.BLACK, **noise), (None, [E.MAP % "Noise"]))
        for changes in ({"map": 3, "map_name": "Bitmap"}, {"use_map": True}):  # switched off; an empty slot
            wd, issues = self.world(**changes)
            self.assertEqual((_kinds(wd), issues), (("color",) * 4, []))

    def test_a_map_is_the_environment_whatever_the_background(self):
        """At its own values, the background's strength; an HDRI's background is usually black."""
        for renderer, diffuse, radiance in ((VRAY, "map", DEFAULT_UNIT), (SCANLINE, None, DEFAULT_UNIT),
                                            (CORONA, "map", 1.0)):
            for back in (E.BLACK, (0.5, 0.0, 0.0)):
                wd, issues = self.world(renderer=renderer, background=back, **BITMAP)
                self.assertEqual((_kinds(wd), issues), (("map", diffuse, "map", "map"), []))
                source = wd.main
                self.assertEqual((source.name, source.texmap, source.radiance, source.label, source.locked),
                                 ("Environment", 3, radiance, MAP, False))
        issues = self.world(renderer=None, renderer_name="", **BITMAP)[1]
        self.assertEqual(issues, [E.RENDERER % ("not known", MAP)])

    def test_a_map_beside_a_dome(self):
        """The rays a dome leaves see the map, also over a black background; a visible dome hides it."""
        for back in (E.BLACK, (0.5, 0.0, 0.0)):
            wd, issues = self.world(_dome(camera=False), background=back, **BITMAP)
            self.assertEqual((_kinds(wd), issues), (("map", "dome", "dome", "map"), []))
            wd, issues = self.world(_dome(), background=back, **BITMAP)
            self.assertEqual((_kinds(wd), issues), (("dome",) * 4, [E.DROPPED % (MAP, "the dome light Dome")]))

    def test_without_the_map(self):
        """What the World is when the map's image is not there: the background color, no World over a black one, the
        dome alone; the lines are that decision's."""
        wd, issues = self.world(renderer=None, renderer_name="", **BITMAP)
        self.assertEqual(wd.issues, issues)
        other, lines = wd.without(wd.main)
        self.assertEqual((_kinds(other), other.main.label, lines, other.issues),
                         (("color", None, "color", "color"), COLOR, [E.RENDERER % ("not known", COLOR)], lines))
        black = self.world(background=E.BLACK, **BITMAP)[0]
        self.assertEqual(black.without(black.main), (None, []))
        self.assertEqual((wd.main.instead, black.main.instead),
                         ("the background color is used", "the background color is black, it gives no World"))
        dome = _dome(camera=False, diffuse=False, glossy=False)
        wd, issues = self.world(dome, background=E.BLACK, **BITMAP)
        self.assertEqual((_kinds(wd), issues), (("map",) * 4, [E.NO_RAY % ("the dome light Dome", MAP)]))
        other, lines = wd.without(wd.main)
        self.assertEqual((_kinds(other), lines), ((None, None, None, "dome"), []))

    def test_sources_and_rays(self):
        dome = _dome(camera=False)
        wd, _issues = self.world(dome)
        back = wd.camera
        self.assertEqual((wd.sources(), wd.rays(dome), wd.rays(back)),
                         ([dome, back], ["diffuse", "glossy"], ["camera", "transmission"]))


if __name__ == "__main__":
    unittest.main()
