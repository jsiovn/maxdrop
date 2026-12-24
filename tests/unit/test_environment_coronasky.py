# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests of a CoronaSky as the World (maxdrop/convert/coronasky.py): the values the oracle has, where it is in use, the
sun it follows, what Blender is asked for, how bright it is, what is a line in the report, and damaged ones. No Blender:
tests/blender/checks_corona_world.py has the node.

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

L, conv, classids, colors = support.L, support.conv, support.classids, support.colors
E = importlib.import_module(support._PKG + ".convert.environment")
C = importlib.import_module(support._PKG + ".convert.coronasky")
V = importlib.import_module(support._PKG + ".convert.vraysky")
cfb = importlib.import_module(support._PKG + ".reader.cfb")
chunks = importlib.import_module(support._PKG + ".reader.chunks")
controllers = importlib.import_module(support._PKG + ".reader.controllers")
pblock = importlib.import_module(support._PKG + ".reader.pblock")
reader_scene = importlib.import_module(support._PKG + ".reader.scene")
_spec = importlib.util.spec_from_file_location("maxdrop_test_build_sky", os.path.join(support.ROOT, "maxdrop", "build",
                                                                                      "sky.py"))
sky_build = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sky_build)

patch_all = support.patching.patch_all
FIXTURES = os.path.join(support.ROOT, "tests", "fixtures")
CORONA = classids.CORONA_RENDERER
SUN_AT = (-3000.0, -2000.0, 1312.0)  # FixtureCrnDaySun from its target, tools/fixtures/corona_environment.ms
PRG, RAWA = C.STANDS_IN % "PRG Clear Sky", C.STANDS_IN % "Rawa-fake"


def _open(name):
    with cfb.CompoundFile(os.path.join(FIXTURES, name + ".max")) as cf:
        return reader_scene.Scene.from_file(cf)


def _world(height, heading=30.0):
    """A node's world matrix whose +Z points height degrees up."""
    h, a = math.radians(height), math.radians(heading)
    return ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (math.cos(h) * math.cos(a), math.cos(h) * math.sin(a), math.sin(h)),
            (0.0, 0.0, 0.0))


class _Scene:
    """A scene whose object 0 is a CoronaSky."""

    def is_a(self, i, superclass, class_id):
        return (i, superclass, class_id) == (0, classids.SC_TEXMAP, classids.CORONA_SKY)


def _env(**changes):
    """An Environment with Corona current and the CoronaSky of _Scene in use, over a red background."""
    env = E.Environment(CORONA, "Corona", 0, "CoronaSky", E.MAP % "CoronaSky", True, (0.5, 0.0, 0.0), E.BLACK, E.WHITE,
                        1.0)
    return env._replace(**changes)


def _read(suns=((5, 45, 1),), node=None, env=None, others=(), named="", **values):
    """(env, issues) of read(): suns (node, height, on, hidden or left out) in scene order, others (node, height)
    that are no CoronaSun; node: what the sky's sun slot holds; named: the sun's name in it; values by
    C._PARAMS' names."""
    held = {C._PARAMS[name][0]: value for name, value in values.items()}
    held[C._SUN_NODE], held[C._SUN_NAME] = pblock.Reference(node), named
    block = types.SimpleNamespace(block_id=0, issues=[], get=held.get)
    worlds = {i: _world(height) for i, height, *_on in (*suns, *others)}
    with patch_all(L, "_blocks", lambda sc, i: ({0: block}, [])):
        return C.read(_Scene(), env or _env(),
                      [(i, {"on": on, "hidden": bool(hidden)}) for i, _height, on, *hidden in suns],
                      {i: "Node%d" % i for i in worlds}, types.SimpleNamespace(world=worlds.get))


def _labels(wd):
    return tuple(None if s is None else s.label for s in (wd.camera, wd.diffuse, wd.glossy, wd.transmission))


class Fixtures(unittest.TestCase):
    def test_the_values_the_oracles_have(self):
        for name in ("corona_lights", "corona_environment"):
            with open(os.path.join(FIXTURES, name + ".oracle.json"), encoding="ascii") as f:
                sky = next(m for m in json.load(f)["material_graph"] if m["class_name"] == "CoronaSky")
            want = {p["id"]: p["value"] for b in sky["blocks"] for p in b["params"]}
            scene, issues = _open(name), []
            i = next(i for i in range(len(scene)) if scene.is_a(i, classids.SC_TEXMAP, classids.CORONA_SKY))
            blocks, _issues = L._blocks(scene, i)
            for key, value in V.held(blocks[0], C._PARAMS, issues).items():
                pid = C._PARAMS[key][0]
                for a, b in zip(*(v if isinstance(v, (tuple, list)) else [v] for v in (value, want[pid]))):
                    self.assertAlmostEqual(a, b, delta=1e-5, msg="%s %s" % (name, key))
            self.assertEqual(issues, [])
            self.assertFalse([key for key in C._RAWA if C._differs(V.held(blocks[0], C._PARAMS, []), key)])

    @unittest.skipIf(conv is None, "numpy missing")
    def test_corona_environment_shows_it(self):
        """3ds Max's slot, automatic: the one CoronaSun, 20.0 degrees up; Hosek & Wilkie, 0.7, turbidity 3.5."""
        desc = conv.read(os.path.join(FIXTURES, "corona_environment.max"))
        source = desc.world.main
        self.assertEqual(_labels(desc.world), (C.THE_SKY,) * 4)
        self.assertEqual((source.name, source.shown, source.color, source.sky.model, source.sky.floors),
                         ("Environment", False, E.WHITE, C.HOSEK_WILKIE, C.FLOORS[2]))
        for got, want in ((source.radiance, 0.7), (source.sky.turbidity, 3.5), (source.sky.height, 20.0),
                          (source.sky.albedo, (90 + 80 + 60) / 765)):
            self.assertAlmostEqual(got, want, delta=1e-2 if want == 20.0 else 1e-5)
        length = math.hypot(*SUN_AT)
        for got, want in zip(source.sky.sun, SUN_AT):
            self.assertAlmostEqual(got, want / length, delta=1e-5)
        self.assertEqual(source.sky.issues, [C.GROUND_GRAY % (230 / 765), C.NOT_IMPORTED % "horizon blur 0.1",
                                             C.NOT_IMPORTED % "altitude 300"])

    @unittest.skipIf(conv is None, "numpy missing")
    def test_corona_lights_has_none(self):
        """Its slot holds one with Use Map on, Corona's own environment is in use."""
        desc = conv.read(os.path.join(FIXTURES, "corona_lights.max"))
        self.assertEqual([s.sky for s in desc.world.sources()], [None] * 4)

    @unittest.skipIf(conv is None, "numpy missing")
    def test_in_corona_s_own_environment(self):
        """corona_lights' sky as bg.texmap: its manual sun node, FixtureCrnSun, as the file holds it."""
        read = E.read

        def own(scene):
            env, _issues = read(scene)
            i = next(i for i in range(len(scene)) if scene.is_a(i, classids.SC_TEXMAP, classids.CORONA_SKY))
            return env._replace(map=i, use_map=True, map_issue="x", overrides=E.Overrides()), []

        with mock.patch.object(E, "read", own):
            desc = conv.read(os.path.join(FIXTURES, "corona_lights.max"))
        sky = desc.world.main.sky
        self.assertEqual((_labels(desc.world), desc.world.main.radiance > 0.79), ((C.THE_SKY,) * 4, True))
        self.assertEqual((sky.model, sky.turbidity), (C.PREETHAM, 3.0))
        scene = _open("corona_lights")
        sun = next(ld for ld in desc.lights.values() if ld.kind == L.SUN_LIGHT)
        self.assertEqual((sky.sun, sky.height), V.toward(controllers.Transforms(scene).world(sun.users[0])))
        self.assertEqual(sky.issues, [C.NOT_IMPORTED % "horizon blur 0.2", C.NOT_IMPORTED % "altitude 500"])


class InUse(unittest.TestCase):
    def test_under_another_renderer_a_line(self):
        for renderer in (classids.VRAY_RENDERER, classids.SCANLINE_RENDERER, None):
            env, issues = _read(env=_env(renderer=renderer))
            self.assertEqual((env.sky, env.map_issue, issues), (None, C.ELSEWHERE, []))

    def test_another_map_or_none(self):
        for env in (_env(map=3), _env(map=None), _env(use_map=False)):
            self.assertEqual(_read(env=env), (env, []))
        self.assertEqual(C.read(_Scene(), None, [], {}, None), (None, []))

    def test_beside_overrides(self):
        """The sky lights, each override serves its own rays."""
        env = _read()[0]._replace(own=True, overrides=E.Overrides(direct=E.Override("D", (0.1, 0.1, 0.1), 1.0, None)))
        wd, issues = E.world(None, env, colors.GAMMA_ON)
        self.assertEqual((_labels(wd), issues), (("D",) + (C.THE_SKY,) * 3, []))

    def test_a_block_that_cannot_be_read(self):
        def broken(scene, i):
            raise chunks.ChunkError("cut short")

        for blocks, why in ((broken, "cut short"), (lambda scene, i: ({}, ["x"]), "no parameter block 0; x")):
            with patch_all(L, "_blocks", blocks):
                env, issues = C.read(_Scene(), _env(), [], {}, None)
            self.assertEqual((env.sky, env.map_issue, issues), (None, C.UNREAD % why, []))
            wd, lines = E.world(None, env, colors.GAMMA_ON)
            self.assertEqual((_labels(wd), lines), (("the background color",) * 4, [C.UNREAD % why]))

    def test_values_that_cannot_be_read_are_a_new_sky_s(self):
        env, issues = _read(turbidity=pblock.Animated(3), multiplier=math.nan)
        self.assertEqual((env.sky.turbidity, env.sky.multiplier), (2.5, 1.0))
        self.assertEqual(issues, ["the CoronaSky: turbidity is animated: 2.5 is used"])


class WhichSun(unittest.TestCase):
    """docs/FORMAT.md, "Corona lights, measured": a CoronaSun that is off is no sun to the sky, and the one it takes is
    the one it names."""

    def test_the_one_the_sky_names(self):
        suns = (9, 10, 1), (5, 45, 1), (7, 60, 1)
        for named, height in (("Node9", 10), ("Node5", 45), ("Node7", 60)):
            for values in ({}, {"manual": 1}, {"manual": 1, "node": 3}):
                sky = _read(suns, others=((3, 20),), named=named, **values)[0].sky
                self.assertAlmostEqual(sky.height, height)
                self.assertNotIn(C.SEVERAL % (3, "Node9"), sky.issues)
        # a name older than the scene: a sun switched on since the last render is not seen, one switched off is
        sky = _read(((9, 10, 1), (5, 45, 1)), named="Node5")[0].sky
        self.assertEqual((round(sky.height), sky.issues), (45, [PRG]))
        sky = _read(((9, 10, 0), (5, 45, 1), (7, 60, 1)), named="Node9")[0].sky
        self.assertAlmostEqual(sky.height, 45)
        self.assertEqual(sky.issues, [C.SEVERAL % (2, "Node5"), PRG])

    def test_automatic_the_first_that_is_on(self):
        for suns, height, lines in ((((9, 10, 1), (5, 45, 1)), 10, [C.SEVERAL % (2, "Node9")]),
                                    (((9, 10, 0), (5, 45, 1)), 45, []),
                                    (((5, 45, 0),), 90, [C.SUN_OFF]),
                                    (((9, 10, 0), (5, 45, 0)), 90, [C.SUN_OFF]),
                                    (((5, 45, 1),), 45, [])):
            sky = _read(suns, node=9)[0].sky  # the node counts only when it is manual
            self.assertAlmostEqual(sky.height, height)
            self.assertAlmostEqual(math.degrees(math.asin(sky.sun[2])), height)
            self.assertEqual(sky.issues, lines + [PRG])

    def test_manual_the_node_picked(self):
        suns, others = ((5, 45, 1), (9, 10, 0)), ((7, 30),)
        for node, height, lines in ((5, 45, []), (9, 90, [C.SUN_OFF]), (7, 45, [C.NOT_A_SUN % "Node7"]),
                                    (None, 45, [C.NO_NODE]), (77, 45, [C.NO_NODE])):
            sky = _read(suns, node, others=others, manual=1)[0].sky
            self.assertAlmostEqual(sky.height, height)
            self.assertEqual(sky.issues, lines + [PRG])

    def test_without_a_corona_sun_one_straight_above(self):
        """Measured with each model, and with a Point or an Omni picked."""
        for values in ({}, {"manual": 1}, {"manual": 1, "node": 7, "others": ((7, 30),)}):
            env, issues = _read((), **values)
            self.assertEqual((env.sky.sun, env.sky.height, env.map_issue, issues), (V.UP, 90.0, "", []))
            self.assertEqual(env.sky.issues, [C.NO_SUN, PRG])

    def test_a_hidden_sun_only_when_no_other_is_on(self):
        """Measured, hidden itself or by its layer; one picked by hand is followed hidden too."""
        shown, hidden, off = (5, 45, 1), (9, 20, 1, True), (7, 60, 0)
        for suns, values, height in (((hidden, shown), {"named": "Node9"}, 45), ((hidden, off), {}, 20),
                                     ((hidden, shown), {"manual": 1, "node": 9}, 20),
                                     ((hidden, (3, 60, 1, True)), {"named": "Node3"}, 60)):
            sky = _read(suns, **values)[0].sky
            self.assertAlmostEqual(sky.height, height)
            self.assertEqual(sky.issues, [PRG])

    @unittest.skipIf(conv is None, "numpy missing")
    def test_what_hides_a_sun(self):
        """Its own flag, its layer's, that of a layer above; a layer that cannot be read does not."""
        layers = {1: types.SimpleNamespace(hidden=False, parent=2), 2: types.SimpleNamespace(hidden=True, parent=None),
                  3: types.SimpleNamespace(hidden=False, parent=3)}

        def layer(i):
            if i not in layers:
                raise stack.ChunkError("no layer")
            return layers[i]

        stack = importlib.import_module(conv.__name__ + ".stack")
        for hidden, i, want in ((True, None, True), (False, None, False), (False, 1, True), (False, 2, True),
                                (False, 3, False), (False, 9, False)):
            node = types.SimpleNamespace(hidden=hidden, layer=i)
            self.assertEqual(stack._out_of_sight(types.SimpleNamespace(layer=layer), node), want)
        seen = []
        with mock.patch.object(reader_scene.Node, "hidden", property(lambda node: True)), \
                mock.patch.object(C, "read", lambda scene, env, suns, names, t: (seen.extend(suns), (env, []))[1]):
            conv.read(os.path.join(FIXTURES, "corona_environment.max"))
        self.assertEqual([(sun["on"], sun["hidden"]) for _i, sun in seen], [(True, True)])

    def test_a_sun_without_a_direction(self):
        with patch_all(L, "sun_height", lambda world: None):
            sky = _read()[0].sky
        self.assertEqual((sky.sun, sky.height, sky.issues), (V.UP, 90.0, [C.NO_DIRECTION, PRG]))


class Models(unittest.TestCase):
    def test_what_blender_is_asked_for(self):
        for model, asked, lines in ((0, "PREETHAM", []), (1, "PHYSICAL", [RAWA]), (2, "HOSEK_WILKIE", []),
                                    (3, "PHYSICAL", [PRG]), (7, "PHYSICAL", [C.MODEL % 7, PRG])):
            env, issues = _read(sky_model=model)
            self.assertEqual((env.sky.model, env.sky.issues, issues), (asked, lines, []))
            self.assertIs(env.sky.floors, C.FLOORS[model if model in C.MODELS else 3])

    def test_the_settings_that_are_a_line(self):
        for values, line in (({"blur": 0.1}, "horizon blur 0.1"), ({"altitude": 300.0}, "altitude 300"),
                             ({"volume": 1}, "volume effect"), ({"clouds": 1}, "clouds"),
                             ({"contrails": 1}, "contrails"), ({"affect_ground": 0}, "affect ground off")):
            self.assertEqual(_read(sky_model=2, **values)[0].sky.issues, [C.NOT_IMPORTED % line])
        for values, line in (({"zenith": E.BLACK}, "Rawa-fake zenith color"),
                             ({"side": 0.5}, "Rawa-fake sun side amount")):
            self.assertEqual(_read(sky_model=1, **values)[0].sky.issues, [RAWA, C.NOT_IMPORTED % line])
        self.assertEqual(_read(sky_model=2, zenith=E.BLACK, turbidity=4.0)[0].sky.issues, [])
        self.assertEqual(_read(sky_model=1, turbidity=4.0)[0].sky.issues, [RAWA])  # measured: it changes nothing
        self.assertEqual(_read(turbidity=4.0)[0].sky.issues, [PRG, C.TURBIDITY_LIGHT % 4.0])

    def test_the_ground_color(self):
        for model, color, line in ((2, (0.6,) * 3, None), (2, (0.2, 0.4, 0.6), C.GROUND_GRAY % 0.4),
                                   (3, (0.6,) * 3, C.GROUND_LIGHT % 0.6), (3, (0.2,) * 3, None), (0, (0.6,) * 3, None),
                                   (1, (0.6,) * 3, None)):
            sky = _read(sky_model=model, ground=color)[0].sky
            self.assertEqual([x for x in sky.issues if "ground" in x and x not in (PRG, RAWA)], [line] if line else [])
            self.assertAlmostEqual(sky.albedo, sum(color) / 3)
            self.assertEqual(sky.multiplier != 1.0, model == 3 and line is not None)

    def test_prg_s_ground_color_changes_its_light(self):
        """docs/FORMAT.md: the mean pixel over that of a ground of 0.2, by height and turbidity."""
        for turbidity, height, rows in ((2.5, 90, ((0.0, 0.867), (128 / 255, 1.213), (1.0, 1.609))),
                                        (2.5, 45, ((0.0, 0.896), (0.4575, 1.140), (1.0, 1.468))),
                                        (2.5, 5, ((0.0, 0.973), (128 / 255, 1.042), (1.0, 1.123))),
                                        (2.5, -5, ((0.0, 0.980), (1.0, 1.106))),  # held from the row of 0 degrees
                                        (2.5, 32.5, ((0.0, 0.919), (1.0, 1.3725))),  # half way between two rows
                                        (3.695, 45, ((0.0, 0.9132), (1.0, 1.3908))),
                                        (1.7, 45, ((0.0, 0.873), (1.0, 1.594))),
                                        (4.89, 45, ((0.0, 0.932), (1.0, 1.323))),
                                        (9.0, 90, ((0.0, 0.914), (1.0, 1.408)))):
            for ground, want in rows:
                sky = _read(((5, height, 1),), ground=(ground,) * 3, turbidity=turbidity, multiplier=2.0)[0].sky
                self.assertAlmostEqual(sky.multiplier / 2.0, want, delta=want * 0.02, msg=(turbidity, height, ground))

    def test_a_multiplier_that_gives_no_light(self):
        for multiplier, lines in ((0.0, []), (-1.0, [L.NEGATIVE % ("intensity multiplier", -1.0)]),
                                  (3e38, [L.OUT_OF_RANGE])):
            env, issues = _read(multiplier=multiplier)
            self.assertEqual((env.sky.multiplier, issues), (0.0, ["%s: %s" % (C.THE_SKY, x) for x in lines]))
            self.assertEqual(E.world(None, env, colors.GAMMA_ON), (None, []))


class Floors(unittest.TestCase):
    """How bright the World's sky is against the floors Corona 12 rendered."""

    # docs/FORMAT.md, "Corona lights, measured": (red, green, blue) by height, turbidity 2.5
    MEASURED = {3: {90: (6.279, 7.783, 11.83), 45: (5.477, 6.772, 10.17), 20: (3.937, 4.808, 6.901),
                    5: (1.595, 1.816, 2.343), 60: (8.118,) * 3, 10: (2.641, 3.139, 4.239), 2: (0.952,) * 3,
                    1: (0.649,) * 3, 0: (0.407,) * 3, -2: (0.112,) * 3, -5: (0.0051,) * 3},
                0: {90: (7.061, 10.80, 19.77), 45: (5.760, 8.359, 14.71), 20: (4.772, 6.249, 9.479),
                    5: (3.670, 4.209, 4.709)},
                2: {90: (5.665, 8.879, 14.43), 45: (4.543, 7.556, 12.78), 20: (3.853, 5.832, 8.646),
                    5: (2.423, 3.119, 3.535)},
                1: {height: (1.987, 3.994, 6.378) for height in (90, 45, 20, 5, 0, -5)}}
    BLENDER = {0: ("PREETHAM",), 2: ("HOSEK_WILKIE",), 3: ("NISHITA", "SINGLE_SCATTERING"),
               1: ("NISHITA", "SINGLE_SCATTERING")}

    def pixel(self, name, model, height, turbidity=2.5):
        return sky_build.matching(name, C.FLOORS[model], height, turbidity) * \
            sky_build.irradiance(name, height, turbidity) / math.pi

    def test_every_row_is_met(self):
        for model, rows in self.MEASURED.items():
            for name in self.BLENDER[model]:
                for height, rgb in rows.items():
                    self.assertAlmostEqual(self.pixel(name, model, height), sum(rgb) / 3, delta=2e-3,
                                           msg="%s %s" % (name, height))

    def test_prg_by_turbidity(self):
        """1.7, 5 and 10 at 45 degrees (past the ends of its range as at them, within 0.6 %); the ends elsewhere."""
        clear, hazy = (3.492, 4.769, 8.182), (10.40, 11.36, 14.00)
        ends = {1.81: {90: (3.945, 5.377, 9.284), 60: (3.761, 5.129, 8.839), 20: (2.644, 3.619, 5.968),
                       5: (1.304, 1.688, 2.398), 0: (0.3467, 0.3959, 0.5718), -5: (0.00256, 0.00417, 0.00954)},
                4.89: {90: (12.453, 13.883, 17.614), 60: (11.575, 12.778, 16.044), 20: (6.357, 6.613, 7.636),
                       5: (1.611, 1.602, 1.899), 0: (0.2538, 0.3040, 0.4424), -5: (0.00195, 0.00319, 0.00725)}}
        for turbidity, rows in ((1.7, {45: clear}), (5.0, {45: hazy}), (10.0, {45: hazy}), *ends.items()):
            for height, rgb in rows.items():
                for name in self.BLENDER[3]:
                    want = sum(rgb) / 3
                    self.assertAlmostEqual(self.pixel(name, 3, height, turbidity), want, delta=want * 0.006,
                                           msg=(turbidity, height, name))

    def test_preetham_and_hosek_are_blenders_in_other_units(self):
        """The quotient does not change with the height, so Blender's own turbidity and albedo count."""
        for model, name, quotient in ((0, "PREETHAM", 16.69), (2, "HOSEK_WILKIE", 108.6)):
            for height in (-5, 0, 2, 5, 20, 45, 90):
                self.assertAlmostEqual(sky_build.matching(name, C.FLOORS[model], height), quotient,
                                       delta=quotient * 0.006)
                self.assertEqual(sky_build.matching(name, C.FLOORS[model], height, 5.0),
                                 sky_build.matching(name, C.FLOORS[model], height))



if __name__ == "__main__":
    unittest.main()
