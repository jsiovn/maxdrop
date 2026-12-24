# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests of a VRaySky as the World (maxdrop/convert/vraysky.py, environment.py): the values and the sun it follows, the
rays it gets under each renderer, beside a dome and a Skylight, what is a line in the report, and damaged ones. No
Blender: tests/unit/test_sky.py has the strength, tests/blender/checks_sky.py the node.

    python -I -m unittest discover tests
"""
import importlib
import importlib.util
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

L, conv, classids, colors, texmaps = support.L, support.conv, support.classids, support.colors, support.texmaps
E = importlib.import_module(support._PKG + ".convert.environment")
S = importlib.import_module(support._PKG + ".convert.skylight")
V = importlib.import_module(support._PKG + ".convert.vraysky")
cfb = importlib.import_module(support._PKG + ".reader.cfb")
chunks = importlib.import_module(support._PKG + ".reader.chunks")
controllers = importlib.import_module(support._PKG + ".reader.controllers")
pblock = importlib.import_module(support._PKG + ".reader.pblock")
reader_scene = importlib.import_module(support._PKG + ".reader.scene")

patch_all = support.patching.patch_all
FIXTURES = os.path.join(support.ROOT, "tests", "fixtures")
UNIT = L.DOME_RADIANCE[L.UNITS_DEFAULT]
VRAY, SCANLINE, CORONA = classids.VRAY_RENDERER, classids.SCANLINE_RENDERER, texmaps.CORONA_RENDERER
PRG = V.STANDS_IN % "PRG Clear Sky"


def _open(name):
    with cfb.CompoundFile(os.path.join(FIXTURES, name + ".max")) as cf:
        return reader_scene.Scene.from_file(cf)


def _sun(**changes):
    """read_params' values of a new VRaySun."""
    return dict({name: default for name, (_b, _p, default) in L._SUN_PARAMS.items()}, **{L.CLASS: L.SUN}, **changes)


def _world(height, heading=30.0):
    """A node's world matrix whose +Z points height degrees up."""
    h, a = math.radians(height), math.radians(heading)
    return ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (math.cos(h) * math.cos(a), math.cos(h) * math.sin(a), math.sin(h)),
            (0.0, 0.0, 0.0))


def _block(params, values, **others):
    """Block 0 with the values of params {name: (parameter, default)}."""
    held = {params[name][0]: value for name, value in values.items()}
    held.update({V._SUN_NODE: pblock.Reference(node) for node in others.values()})
    return types.SimpleNamespace(block_id=0, issues=[], get=held.get)


class _Scene:
    """A scene whose object 0 is a VRaySky of these values (by _PARAMS' names); node: what its sun node holds; handles
    {node: its handle}, its index when not given; blocks {object: its block 0}."""

    def __init__(self, node=None, handles=(), **values):
        self.handle = lambda i: dict(handles).get(i, i)
        self.blocks = {0: _block(V._PARAMS, values, node=node)}

    def is_a(self, i, superclass, class_id):
        return (i, superclass, class_id) == (0, classids.SC_TEXMAP, classids.VRAY_SKY)


def _env(**changes):
    """An Environment with V-Ray current and the VRaySky of _Scene in use, over a red background."""
    env = E.Environment(VRAY, "V-Ray", 0, "VRaySky", E.MAP % "VRaySky", True, (0.5, 0.0, 0.0), E.BLACK, E.WHITE, 1.0)
    return env._replace(**changes)


def _read(suns=(), scene=None, env=None, **values):
    """(env, issues) of read(): suns {node: (height, its values' changes)}."""
    scene, found, worlds = scene or _Scene(**values), [], {}
    for i, (height, changes) in dict(suns).items():
        own = {name: changes[name] for name in V._SUN_PARAMS if name in changes}
        scene.blocks[100 + i] = _block(V._SUN_PARAMS, own)
        found.append((i, 100 + i, _sun(**{k: v for k, v in changes.items() if k not in own})))
        worlds[i] = _world(height)
    with patch_all(L, "_blocks", lambda sc, i: ({0: sc.blocks[i]}, [])):
        return V.read(scene, env or _env(), found, {i: "Node%d" % i for i in worlds},
                      types.SimpleNamespace(world=worlds.get))


def _kinds(wd):
    return tuple(None if s is None else s.label for s in (wd.camera, wd.diffuse, wd.glossy, wd.transmission))


class Fixtures(unittest.TestCase):
    def test_the_values_the_oracles_have(self):
        for name in ("daylight_vray", "environment_sky", "lights_standard"):
            with open(os.path.join(FIXTURES, name + ".oracle.json"), encoding="ascii") as f:
                sky = next(m for m in json.load(f)["material_graph"] if m["class_name"] == "VRaySky")
            want = {p["id"]: p["value"] for b in sky["blocks"] for p in b["params"]}
            scene = _open(name)
            values, _node, issues = V._values(scene, E.read(scene)[0].map)
            self.assertEqual(issues, [])
            for key, (pid, default) in V._PARAMS.items():
                if not isinstance(default, tuple):  # a color: 0 to 255 there, checked on environment_sky below
                    self.assertAlmostEqual(float(values[key]), float(want[pid]), delta=1e-4, msg="%s %s" % (name, key))

    @unittest.skipIf(conv is None, "numpy missing")
    def test_daylight_vray_follows_its_sun(self):
        """The sky's own multiplier is 1 and its turbidity 2.5: V-Ray takes the sun's."""
        desc = conv.read(os.path.join(FIXTURES, "daylight_vray.max"))
        source = desc.world.main
        self.assertEqual(_kinds(desc.world), ("the VRaySky",) * 4)
        self.assertEqual((source.sky.model, source.sky.turbidity, source.texmap, source.shown, source.color),
                         (V.PHYSICAL, 2.5, None, False, E.WHITE))
        self.assertAlmostEqual(source.radiance, 0.6 * UNIT, delta=1e-6)
        self.assertAlmostEqual(source.sky.height, 15.008, delta=1e-3)
        length = math.sqrt(3000 ** 2 + 2400 ** 2 + 1030 ** 2)
        for got, want in zip(source.sky.sun, (-3000 / length, -2400 / length, 1030 / length)):
            self.assertAlmostEqual(got, want, delta=1e-5)

    @unittest.skipIf(conv is None, "numpy missing")
    def test_lights_standard_shows_it(self):
        """Under the Scanline Renderer it lights nothing: the Skylight does."""
        wd = conv.read(os.path.join(FIXTURES, "lights_standard.max")).world
        self.assertEqual(_kinds(wd), ("the VRaySky", "the Skylight StdSky", "the VRaySky", "the VRaySky"))
        self.assertAlmostEqual(wd.camera.radiance, 0.5 * UNIT, delta=1e-6)
        self.assertAlmostEqual(wd.camera.sky.height, 54.204, delta=1e-3)

    def test_environment_sky_has_its_own_values(self):
        """Its manual sun node is on; Use Map, off in the file, is read as on."""
        scene = _open("environment_sky")
        t, node = controllers.Transforms(scene), 391
        env = E.read(scene)[0]
        suns = [(node, scene.object_stack(scene.node(node).object).base, _sun())]
        self.assertEqual(V.read(scene, env, suns, {node: "FixtureSkySun"}, t), (env, []))
        env, issues = V.read(scene, env._replace(use_map=True), suns, {node: "FixtureSkySun"}, t)
        sky = env.sky
        self.assertEqual((issues, env.map_issue, sky.model, sky.floors), ([], "", V.HOSEK_WILKIE, V.FLOORS[3]))
        for got, want in ((sky.turbidity, 5.0), (sky.multiplier, 0.03), (sky.albedo, 50 / 255), (sky.height, 54.204)):
            self.assertAlmostEqual(got, want, delta=1e-3)
        self.assertEqual(sky.issues, [V.NOT_IMPORTED % "filter color", V.ALBEDO_GRAY % (50 / 255),
                                      V.NOT_IMPORTED % "blend angle 4", V.NOT_IMPORTED % "horizon offset 2"])


class WhichSun(unittest.TestCase):
    def test_the_last_one_made_that_is_on(self):
        """V-Ray 5.2 (docs/FORMAT.md, "Which sun a sky follows"): whatever the order of the walk."""
        for suns, height, line in (
                ({5: (45, {}), 9: (10, {})}, 10, (2, "Node9", " that is on")),
                ({9: (10, {}), 5: (45, {})}, 10, (2, "Node9", " that is on")),
                ({5: (45, {}), 9: (10, {"on": 0})}, 45, (2, "Node5", " that is on")),
                ({5: (45, {"on": 0}), 9: (10, {"on": 0})}, 10, (2, "Node9", " (all are off)")),
                ({5: (45, {"on": 0})}, 45, None)):
            env, issues = _read(suns)
            self.assertEqual((env.sky.height, env.map_issue, issues), (height, "", []))
            self.assertAlmostEqual(math.hypot(*env.sky.sun), 1.0)
            self.assertEqual(env.sky.issues, ([V.SEVERAL % line] if line else []) + [PRG])

    def test_the_last_one_made_by_its_handle(self):
        """A group stands before its members in the file and is made after them (layers_flags)."""
        suns = {5: (45, {}), 9: (10, {})}
        self.assertEqual(_read(suns, scene=_Scene(handles={5: 30, 9: 20}))[0].sky.height, 45)
        self.assertEqual(_read(suns, scene=_Scene(handles={5: 0, 9: 0}))[0].sky.height, 10)

    def test_everything_from_the_sun_but_its_filter(self):
        sun = dict(sky_model=3, turbidity=4.0, multiplier=0.5, albedo=(0.4,) * 3, filter=(1.0, 0.5, 0.2), blend=6.0)
        sky = _read({5: (30, sun)}, sky_model=0, turbidity=9.0, multiplier=2.0, albedo=(0.9,) * 3, horizon=3.0)[0].sky
        self.assertEqual((sky.model, sky.turbidity, sky.multiplier), (V.HOSEK_WILKIE, 4.0, 0.5))
        self.assertAlmostEqual(sky.albedo, 0.4)
        self.assertEqual(sky.issues, [V.NOT_IMPORTED % "blend angle 6"])

    @unittest.skipIf(conv is None, "numpy missing")
    def test_the_values_in_a_file(self):
        """environment_sky as automatic: FixtureSkySun's own values, none of them a default, not the map's."""
        values, read = V._values, E.read

        def automatic(*args):
            held, node, issues = values(*args)
            return dict(held, manual=0), node, issues

        with mock.patch.object(V, "_values", automatic), \
                mock.patch.object(E, "read", lambda scene: (read(scene)[0]._replace(use_map=True), [])):
            sky = conv.read(os.path.join(FIXTURES, "environment_sky.max")).world.camera.sky
        self.assertEqual((sky.model, sky.floors), (V.PHYSICAL, V.FLOORS[4]))
        for got, want in ((sky.multiplier, 0.8), (sky.height, 54.204), (sky.albedo, 80 / 255)):
            self.assertAlmostEqual(got, want, delta=1e-3)
        self.assertEqual(sky.issues, [PRG, V.NOT_IMPORTED % (V.ALBEDO_LEFT % (80 / 255)),
                                      V.NOT_IMPORTED % "blend angle 6", V.NOT_IMPORTED % "horizon offset 1"])

    def test_the_suns_values_the_oracle_has(self):
        with open(os.path.join(FIXTURES, "environment_sky.oracle.json"), encoding="ascii") as f:
            sun = next(n for n in json.load(f)["nodes"] if n["name"] == "FixtureSkySun")
        want = {p["id"]: p["value"] for p in sun["light"]["blocks"][0]["params"]}
        scene, issues = _open("environment_sky"), []
        blocks, _issues = L._blocks(scene, scene.object_stack(scene.node(391).object).base)
        for name, value in V._held(blocks[0], V._SUN_PARAMS, issues).items():
            pid, default = V._SUN_PARAMS[name]
            self.assertNotEqual(value, default, name)
            for a, b in zip(*(v if isinstance(v, (tuple, list)) else [v] for v in (value, want[pid]))):
                self.assertAlmostEqual(a, b, delta=1e-6, msg=name)
        self.assertEqual(issues, [])

    @unittest.skipIf(conv is None, "numpy missing")
    def test_a_sun_that_is_off_in_a_file(self):
        """V-Ray's sky follows a single sun that is off."""
        read = L.read_params

        def off(*args):
            values, issues = read(*args)
            return (dict(values, on=0) if L.is_sun(values) else values), issues

        with patch_all(L, "read_params", off):
            sky = conv.read(os.path.join(FIXTURES, "daylight_vray.max")).world.main.sky
        self.assertAlmostEqual(sky.height, 15.008, delta=1e-3)

    def test_a_manual_node_gives_the_direction_alone(self):
        suns = {5: (30, dict(multiplier=0.0, turbidity=9.0, on=0)), 9: (60, {})}
        sky = _read(suns, scene=_Scene(node=5, manual=1, sky_model=0, turbidity=3.0, multiplier=2.0))[0].sky
        self.assertEqual((sky.height, sky.model, sky.turbidity, sky.multiplier, sky.issues),
                         (30, V.PREETHAM, 3.0, 2.0, []))

    def test_a_manual_node_that_is_not_there_is_a_sun_straight_above(self):
        for node in (None, 77):
            sky = _read({5: (30, {})}, scene=_Scene(node=node, manual=1))[0].sky
            self.assertEqual((sky.sun, sky.height, sky.issues), (V.UP, 90.0, [V.NO_NODE, PRG]))

    def test_without_a_sun_the_background_color(self):
        env, issues = _read()
        self.assertEqual((env.sky, env.map_issue, issues), (None, V.NO_SUN, []))
        wd, lines = E.world(None, env, colors.GAMMA_ON)
        self.assertEqual((_kinds(wd), lines), (("the background color",) * 4, [V.NO_SUN]))

    def test_a_sun_without_a_direction(self):
        with patch_all(L, "sun_height", lambda world: None):
            sky = _read({5: (30, {})})[0].sky
        self.assertEqual((sky.sun, sky.height, sky.issues), (V.UP, 90.0, [V.NO_DIRECTION, PRG]))


class Models(unittest.TestCase):
    def sky(self, **sun):
        env, issues = _read({5: (30, sun)})
        return env.sky, issues

    def test_what_blender_is_asked_for(self):
        for model, asked, name in ((0, "PREETHAM", ""), (1, "PHYSICAL", "CIE Clear"), (2, "PHYSICAL", "CIE Overcast"),
                                   (3, "HOSEK_WILKIE", ""), (4, "PHYSICAL", "PRG Clear Sky")):
            sky, issues = self.sky(sky_model=model)
            self.assertEqual((sky.model, sky.issues, issues), (asked, [V.STANDS_IN % name] if name else [], []))
        for model in (-1, 7):
            sky, _issues = self.sky(sky_model=model)
            self.assertEqual((sky.floors, sky.issues), (V.FLOORS[4], [V.MODEL % model, PRG]))

    def test_the_turbidity(self):
        """V-Ray's PRG Clear Sky does not use it; a CIE sky's is not measured."""
        for model, used, lines in ((0, 6.0, 0), (3, 6.0, 0), (4, 2.5, 0), (1, 2.5, 1)):
            sky, _issues = self.sky(sky_model=model, turbidity=6.0)
            self.assertEqual((sky.turbidity, (V.NOT_IMPORTED % "turbidity 6") in sky.issues), (used, bool(lines)))

    def test_a_cie_sky_has_its_horizontal_illumination(self):
        """25000 lx at every height, 36.6 W/m2 (docs/FORMAT.md); none is a black sky."""
        for lux in (25000.0, 12500.0):
            sky, _issues = self.sky(sky_model=2, horizontal=lux)
            self.assertEqual((sky.floors, sky.multiplier), ({2.5: ((2, lux / 1500.0),)}, 1.0))
        sky, issues = self.sky(sky_model=1, horizontal=0.0)
        self.assertEqual((sky.multiplier, issues), (0.0, []))

    def test_the_ground_albedo(self):
        for model, albedo, line in ((3, (0.6,) * 3, None), (3, (0.2, 0.4, 0.6), V.ALBEDO_GRAY % 0.4),
                                    (4, (0.6,) * 3, V.NOT_IMPORTED % (V.ALBEDO_LEFT % 0.6)), (0, (0.2,) * 3, None)):
            sky, _issues = self.sky(sky_model=model, albedo=albedo)
            self.assertEqual([x for x in sky.issues if "albedo" in x], [line] if line else [])

    def test_a_multiplier_that_gives_no_light(self):
        for multiplier, lines in ((0.0, []), (-1.0, [L.NEGATIVE % ("intensity multiplier", -1.0)]),
                                  (3e38, [L.OUT_OF_RANGE])):
            env, issues = _read({5: (30, dict(multiplier=multiplier))})
            self.assertEqual((env.sky.multiplier, issues), (0.0, ["%s: %s" % (V.THE_SKY, x) for x in lines]))
            self.assertEqual(E.world(None, env, colors.GAMMA_ON), (None, []))  # black in V-Ray too, whatever the color


class InTheWorld(unittest.TestCase):
    def setUp(self):
        self.env = _read({5: (30, {})})[0]

    def world(self, dome=None, sky=None, **changes):
        return E.world(dome, self.env._replace(**changes), colors.GAMMA_OFF, sky)

    def test_the_rays_and_the_strength_by_renderer(self):
        for renderer, diffuse, radiance in ((VRAY, V.THE_SKY, UNIT), (CORONA, V.THE_SKY, 1.0), (SCANLINE, None, UNIT)):
            for back in (E.BLACK, (0.5, 0.0, 0.0)):
                wd, issues = self.world(renderer=renderer, background=back)
                self.assertEqual((_kinds(wd), issues), ((V.THE_SKY, diffuse, V.THE_SKY, V.THE_SKY), []))
                self.assertEqual((wd.main.name, wd.main.radiance, wd.main.shown), ("Environment", radiance, False))

    def test_beside_a_dome(self):
        dome = L.DomeDescription(7, "Dome", radiance=1.0, camera=False)
        wd, issues = self.world(dome)
        self.assertEqual((_kinds(wd), issues), ((V.THE_SKY, dome.label, dome.label, V.THE_SKY), []))
        dome = L.DomeDescription(7, "Dome", radiance=1.0)
        self.assertEqual(self.world(dome)[1], [E.DROPPED % (V.THE_SKY, dome.label)])

    def test_a_skylight_in_scene_environment_mode_takes_it(self):
        env = _read({5: (30, dict(multiplier=0.5))})[0]._replace(renderer=SCANLINE)
        values = {L.CLASS: L.SKYLIGHT, "color": (1.0, 0.0, 0.0), "multiplier": 3.0, "on": 1, "map": None, "map_on": 1,
                  "map_amount": 100.0, "mode": L.SKY_ENVIRONMENT}
        light, issues = S.source(None, [(7, "Sky", values)], env, colors.GAMMA_ON)
        self.assertEqual((issues, light.color), ([], E.WHITE))
        self.assertIs(light.sky, env.sky)
        self.assertAlmostEqual(light.radiance, 1.5 * UNIT)
        wd, issues = E.world(None, env, colors.GAMMA_ON, light)
        self.assertEqual((_kinds(wd), issues), ((V.THE_SKY, "the Skylight Sky", V.THE_SKY, V.THE_SKY), []))
        env = env._replace(sky=V.SkyDescription(V.UP, 90.0, V.PHYSICAL, V.FLOORS[4], multiplier=1e30))
        light, issues = S.source(None, [(7, "Sky", dict(values, multiplier=1e30))], env, colors.GAMMA_ON)
        self.assertEqual((light.radiance, issues), (0.0, [(7, L.OUT_OF_RANGE)]))

    def test_the_label_names_blenders_model_once_built(self):
        self.env.sky.used = "Nishita"
        self.assertEqual(self.world()[0].main.label, "the VRaySky as Blender's Nishita sky")


class Damaged(unittest.TestCase):
    def test_no_environment_or_no_sky_in_use(self):
        scene = _Scene()
        self.assertEqual(V.read(scene, None, [], {}, None), (None, []))
        for changes in ({"use_map": False}, {"map": None}, {"map": 3}):
            env = _env(**changes)
            self.assertEqual(V.read(scene, env, [], {}, None), (env, []))

    def test_a_sky_without_its_block(self):
        for found, why in ((({}, []), "no parameter block 0"), (({}, ["cut"]), "no parameter block 0; cut")):
            with patch_all(L, "_blocks", return_value=found):
                env, issues = V.read(_Scene(), _env(), [(5, 105, _sun())], {5: "Sun"}, None)
            self.assertEqual((env.sky, env.map_issue, issues), (None, E.MAP_UNREAD % why, []))
        with patch_all(L, "_blocks", side_effect=chunks.ChunkError("cut short")):
            self.assertEqual(V.read(_Scene(), _env(), [], {}, None)[0].map_issue, E.MAP_UNREAD % "cut short")

    def test_an_animated_value_is_its_default_and_a_line(self):
        animated = pblock.Animated(3)
        env, issues = _read({5: (30, {})}, scene=_Scene(node=5, manual=1, turbidity=animated, sky_model=0))
        self.assertEqual((env.sky.turbidity, issues), (2.5, [V.THE_SKY + ": turbidity is animated: 2.5 is used"]))
        env, issues = _read({5: (30, dict(blend=animated))})
        self.assertEqual((env.sky.issues, issues), ([PRG], [V.THE_SKY + ": blend angle is animated: 0.5 is used"]))
        env, issues = _read({5: (30, {})}, manual=animated)
        self.assertEqual(issues, [V.THE_SKY + ": manual sun node is animated: 0 is used"])

    def test_the_skys_own_values_that_do_not_count_are_no_line(self):
        self.assertEqual(_read({5: (30, {})}, turbidity=pblock.Animated(3))[1], [])


if __name__ == "__main__":
    unittest.main()
