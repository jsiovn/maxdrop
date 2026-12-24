# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests of Corona's own environment and its overrides (maxdrop/convert/environment.py): the renderer's block 0 as the
oracle has it, each source, damaged and of another Corona, and the source each kind of ray gets. No Blender.

    python -I -m unittest discover tests
"""
import contextlib
import importlib
import json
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

L, classids, colors = support.L, support.classids, support.colors
E = importlib.import_module(support._PKG + ".convert.environment")
cfb = importlib.import_module(support._PKG + ".reader.cfb")
chunks = importlib.import_module(support._PKG + ".reader.chunks")
controllers = importlib.import_module(support._PKG + ".reader.controllers")
pblock = importlib.import_module(support._PKG + ".reader.pblock")
reader_scene = importlib.import_module(support._PKG + ".reader.scene")
texmaps = importlib.import_module(support._PKG + ".convert.texmaps")

FIXTURES = os.path.join(support.ROOT, "tests", "fixtures")
SOURCE, COLOR, MAP, MAP_ON, MAPS = 1057, 192, 1001, 1013, 1111
DIRECT, REFLECTION, REFRACTION = (151, 190, 1002, 1014), (153, 191, 1003, 1015), (172, 189, 1012, 1016)
DIRECT_NAME, REFLECTION_NAME, REFRACTION_NAME = ("Corona's direct visibility override", "Corona's reflections override",
                                                 "Corona's refractions override")
OFF = {DIRECT[0]: 0, REFLECTION[0]: 0, REFRACTION[0]: 0}
CHECKER = "the map of %s is a Checker: not imported yet (environment -> World is later work)" % REFLECTION_NAME


def _open(name):
    with cfb.CompoundFile(os.path.join(FIXTURES, name + ".max")) as cf:
        return reader_scene.Scene.from_file(cf)


class _Changed:
    """A renderer's block with parameters changed: {id: its value, a pblock.Param or None (not stored)}."""

    def __init__(self, block, changes):
        self._block, self._changes = block, changes

    def param(self, pid):
        p = self._block.param(pid)
        if pid not in self._changes:
            return p
        new = self._changes[pid]
        return new if new is None or isinstance(new, pblock.Param) else p._replace(values=(new,))

    def __getattr__(self, name):
        return getattr(self._block, name)


@contextlib.contextmanager
def _block(changes):
    read = E._renderer_block

    def changed(*args):
        block = read(*args)
        return block if block is None else _Changed(block, changes)

    with mock.patch.object(E, "_renderer_block", changed):
        yield


def _holder(scene):
    return next(i for i in range(len(scene)) if scene.is_a(i, classids.SC_RENDER_ENVIRONMENT,
                                                           classids.RENDER_ENVIRONMENT))


class Read(unittest.TestCase):
    """corona_lights: source 1 with a color, the three overrides on, a Checker in the reflections one, a CoronaSky in
    3ds Max's slot with Use Map on, which is not in use."""

    @classmethod
    def setUpClass(cls):
        cls.scene = _open("corona_lights")
        cls.slot = cls.scene.refs(_holder(cls.scene))[E.MAP_SLOT]

    def read(self, changes=None, scene=None):
        with _block(changes or {}):
            return E.read(scene or self.scene)

    def test_the_values_the_oracle_has(self):
        with open(os.path.join(FIXTURES, "corona_lights.oracle.json"), encoding="ascii") as f:
            params = {p["id"]: p["value"] for p in json.load(f)["renderer"]["blocks"][0]["params"]}
        env, issues = self.read()
        self.assertEqual((env.own, env.use_map, env.map, env.map_name, env.map_issue, issues),
                         (True, False, None, "", "", [CHECKER]))
        self.assertIsNone(env.overrides.gi)
        for got, name, pid in ((env.background, None, COLOR), (env.overrides.direct, DIRECT_NAME, DIRECT[1]),
                               (env.overrides.reflection, REFLECTION_NAME, REFLECTION[1]),
                               (env.overrides.refraction, REFRACTION_NAME, REFRACTION[1])):
            if name is not None:
                self.assertEqual((got.label, got.multiplier, got.map), (name, 1.0, None))
                got = got.color
            for a, b in zip(got, params[pid]):
                self.assertAlmostEqual(a, b, delta=1e-6, msg=name)

    def test_the_renderer_is_a_class_the_reader_knows(self):
        self.assertEqual(classids.CLASSES[classids.SC_RENDERER, classids.CORONA_RENDERER], "Corona")
        self.assertEqual(texmaps.CORONA_RENDERER, classids.CORONA_RENDERER)

    def test_source_0_and_3_are_3ds_max_s(self):
        """With the overrides, which Corona renders over it too (maxdrop-zuw.4.6)."""
        for source in (0, 3):
            env, issues = self.read({SOURCE: source})
            self.assertEqual((env.own, env.use_map, env.map, env.map_name, env.background),
                             (False, True, self.slot, "CoronaSky", E.BLACK))
            self.assertEqual([x and x.label for x in env.overrides],
                             [None, REFLECTION_NAME, REFRACTION_NAME, DIRECT_NAME])
            self.assertEqual(issues, [CHECKER])
        env, issues = self.read(scene=_open("corona_environment"))
        self.assertEqual((env.own, env.map_name, env.overrides, issues), (False, "CoronaSky", E.Overrides(), []))

    def test_lightmix_and_an_unknown_source_give_nothing_and_a_line(self):
        for source, line in ((2, E.LIGHTMIX), (7, E.SOURCE % 7), (-1, E.SOURCE % -1)):
            env, issues = self.read({SOURCE: source, **OFF})
            self.assertEqual((env.background, env.map, env.use_map, env.map_issue, env.overrides, issues),
                             (E.BLACK, None, False, "", E.Overrides(), [line]))
            self.assertEqual(E.world(None, env, colors.GAMMA_ON), (None, []))
        env, issues = self.read({SOURCE: 7, REFLECTION[0]: 0, REFRACTION[0]: 0})
        self.assertEqual((env.overrides, issues), (E.Overrides(), [E.SOURCE % 7, E.WITH_SOURCE % DIRECT_NAME]))

    def test_lightmix_keeps_the_overrides(self):
        """Measured with lists of 1, 2 and 3 maps: each override is that many times as bright, its color and its map."""
        for maps, scale, more in ((1, 1.0, []), (2, 2.0, []), (3, 3.0, []), (-1, 1.0, [E.MAPS_UNREAD]),
                                  (2 ** 31 - 1, 1.0, [E.MAPS_UNREAD]), (pblock.Animated(None), 1.0, [E.MAPS_UNREAD])):
            env, issues = self.read({SOURCE: 2, MAPS: maps})
            self.assertEqual([x and (x.label, x.scale) for x in env.overrides],
                             [None, (REFLECTION_NAME, scale), (REFRACTION_NAME, scale), (DIRECT_NAME, scale)])
            self.assertEqual((env.background, env.map, issues), (E.BLACK, None, [E.LIGHTMIX, *more, CHECKER]))
            wd, _issues = E.world(None, env, colors.GAMMA_ON)
            self.assertEqual((wd.diffuse, wd.camera.radiance, wd.camera.color),
                             (None, scale, env.overrides.direct.color))
        mapped = env._replace(overrides=E.Overrides(direct=E.Override("x", E.WHITE, 1.0, 5, 3.0)))
        self.assertEqual(E.world(None, mapped, colors.GAMMA_ON)[0].camera.radiance, 3.0)
        env, issues = self.read({SOURCE: 2, MAPS: 0})  # measured: every ray sees black
        self.assertEqual((env.background, env.overrides, issues), (E.BLACK, E.Overrides(), [E.LIGHTMIX_EMPTY]))
        self.assertEqual(E.world(None, env, colors.GAMMA_ON), (None, []))

    def test_its_own_map(self):
        """A Bitmap is the source, of its class and mapping; switched off, the color; another one a line."""
        checker = self.scene.refs(self.scene.refs(self.scene.refs(_holder(self.scene))[E.RENDERER_SLOT])[0])
        checker = next(i for i in checker.values() if self.scene.entry(i).name == "Checker")
        with mock.patch.object(E, "_IMAGES", ((classids.SC_TEXMAP, self.scene.entry(checker).class_id),)), \
                mock.patch.object(L, "projection", lambda *args: None):
            env, issues = self.read({MAP: pblock.Reference(checker), **OFF})
        self.assertEqual((env.map, env.use_map, env.map_issue, issues), (checker, True, "", []))
        wd = E.world(None, env, colors.GAMMA_ON)[0]
        self.assertEqual((wd.main.label, wd.main.texmap, wd.main.radiance, len(wd.sources())),
                         ("Corona's environment map", checker, 1.0, 1))
        self.assertEqual(wd.main.instead, "Corona's environment color is used")
        env = self.read({MAP: pblock.Reference(checker), MAP_ON: 0, **OFF})[0]
        self.assertEqual((env.map, env.use_map, env.map_issue), (None, False, ""))
        env, issues = self.read({MAP: pblock.Reference(checker), **OFF})
        self.assertEqual((env.map, env.map_name, env.use_map, issues), (checker, "Checker", True, []))
        wd, issues = E.world(None, env, colors.GAMMA_ON)
        self.assertEqual((wd.main.label, wd.main.texmap, issues),
                         ("Corona's environment color", None,
                          ["Corona's environment map is a Checker: not imported yet (environment -> World is later "
                           "work)"]))

    def test_an_override_s_map(self):
        env, issues = self.read({REFLECTION[3]: 0})
        self.assertEqual((env.overrides.reflection.map, issues), (None, []))
        with mock.patch.object(E, "_map_issue", lambda *args: ""):
            env, issues = self.read()
        self.assertEqual((self.scene.entry(env.overrides.reflection.map).name, issues), ("Checker", []))

    def test_settings_that_cannot_be_read(self):
        """3ds Max's environment and a line; a damaged color of its own costs that alone."""
        cut = pblock.Param(SOURCE, None, 0, None, b"", "cut short")
        for change, why in ((None, E.CORONA_ELSEWHERE), (cut, "cut short"),
                            (pblock.Param(SOURCE, 0, 0, (1.0,), None, None), E.CORONA_ELSEWHERE),
                            (pblock.Animated(None), "a controller is missing")):
            env, issues = self.read({SOURCE: change})
            self.assertEqual((env.own, env.map, env.overrides, issues),
                             (False, self.slot, E.Overrides(), [E.CORONA_UNREAD % why]))
        for name in ("CORONA_SLOT", "CORONA_BLOCK"):
            with mock.patch.object(E, name, 99):
                self.assertEqual(self.read()[1], [E.CORONA_UNREAD % E.CORONA_ELSEWHERE])
        with mock.patch.object(E, "_renderer_block", side_effect=chunks.ChunkError("no header")):
            env, issues = E.read(self.scene)
        self.assertEqual((env.own, env.map, issues), (False, self.slot, [E.CORONA_UNREAD % "no header"]))
        for change, why in ((None, E.CORONA_ELSEWHERE), (cut, "cut short")):
            env, issues = self.read({COLOR: change, **OFF})
            self.assertEqual((env.own, env.background, env.map, issues),
                             (True, E.BLACK, None, [E.OVERRIDE_UNREAD % ("Corona's environment", why)]))
        env, issues = self.read({**OFF, DIRECT[0]: 1, DIRECT[1]: cut})
        self.assertEqual((env.overrides, issues), (E.Overrides(), [E.OVERRIDE_UNREAD % (DIRECT_NAME, "cut short")]))

    def test_a_damaged_entry_of_the_block(self):
        """The map's own entry costs Corona's environment; another reference's before it leaves the slot empty, its
        reference lost: a line, the color stands in."""
        entry = pblock._entry

        def read(pid):
            def cut(buf, *args):
                if int.from_bytes(bytes(buf[:2]), "little") == pid:
                    raise pblock._Damaged("cut short")
                return entry(buf, *args)

            with mock.patch.object(pblock, "_entry", cut):
                return self.read(OFF)

        env, issues = read(MAP)
        self.assertEqual((env.own, env.background, issues),
                         (True, E.BLACK, [E.OVERRIDE_UNREAD % ("Corona's environment", "cut short")]))
        block = E._renderer_block(self.scene, self.scene.refs(_holder(self.scene))[E.RENDERER_SLOT], 0, 0)
        ids = block.ids()
        before = next(i for i in ids[:ids.index(MAP)] if block.param(i).type in pblock.REFERENCE_TYPES)
        env, issues = read(before)
        line = ("Corona's environment map cannot be read (block references and controllers after parameter %d "
                "unresolved): not imported" % before)
        self.assertEqual((env.own, env.background, env.map, env.map_issue, issues),
                         (True, self.read()[0].background, None, line, []))
        wd, lines = E.world(None, env, colors.GAMMA_ON)
        self.assertEqual((wd.main.label, lines), ("Corona's environment color", [line]))

    def test_an_animated_source_is_its_first_frame(self):
        with mock.patch.object(controllers, "parameter_value", lambda scene, i: (1.0, [])), \
                mock.patch.object(E, "_keys", lambda scene, i: 2):
            env, issues = self.read({SOURCE: pblock.Animated(1), **OFF})
        self.assertEqual((env.own, issues[-1]), (True, E.ANIMATED % "source of Corona's environment"))

    def test_an_unreadable_override_is_one_line_whatever_the_source(self):
        cut = pblock.Param(DIRECT[1], None, 0, None, b"", "cut short")
        line = E.OVERRIDE_UNREAD % (DIRECT_NAME, "cut short")
        for source, others in ((0, [CHECKER]), (1, [CHECKER]), (3, [CHECKER]),
                               (2, [E.LIGHTMIX, CHECKER]),
                               (7, [E.SOURCE % 7, E.WITH_SOURCE % REFLECTION_NAME, E.WITH_SOURCE % REFRACTION_NAME])):
            issues = self.read({SOURCE: source, DIRECT[1]: cut})[1]
            self.assertEqual(sorted(issues), sorted(others + [line]), source)


RED, GREEN, BLUE, GREY = (0.5, 0.0, 0.0), (0.0, 0.4, 0.0), (0.0, 0.0, 0.4), (0.2, 0.2, 0.2)
OWN = "Corona's environment color"
BACK = "the background color"


def _over(label, color, texmap=None):
    return E.Override(label, color, 1.0, texmap)


DIRECT_ON, REFLECTION_ON, REFRACTION_ON = (dict(direct=_over(DIRECT_NAME, GREEN)),
                                           dict(reflection=_over(REFLECTION_NAME, BLUE)),
                                           dict(refraction=_over(REFRACTION_NAME, GREY)))


def _world(dome=None, background=RED, own=True, swatches=colors.GAMMA_ON, **overrides):
    return E.world(dome, E.Environment(classids.CORONA_RENDERER, "Corona", None, "", "", False, background, E.BLACK,
                                       E.WHITE, 1.0, E.Overrides(**overrides), None, own), swatches)


def _labels(wd):
    return tuple(None if s is None else s.label for s in (wd.camera, wd.diffuse, wd.glossy, wd.transmission))


class Rays(unittest.TestCase):
    """Which source each kind of ray gets (docs/FORMAT.md, "Corona lights, measured": the overrides)."""

    def test_each_override_feeds_its_own_rays_alone(self):
        for overrides, want in (({}, (OWN,) * 4), (DIRECT_ON, (DIRECT_NAME, OWN, OWN, OWN)),
                                (REFLECTION_ON, (OWN, OWN, REFLECTION_NAME, OWN)),
                                (REFRACTION_ON, (OWN, OWN, OWN, REFRACTION_NAME)),
                                ({**DIRECT_ON, **REFLECTION_ON, **REFRACTION_ON},
                                 (DIRECT_NAME, OWN, REFLECTION_NAME, REFRACTION_NAME))):
            wd, issues = _world(**overrides)
            self.assertEqual((_labels(wd), wd.main.label, issues), (want, OWN, []))
            wd, issues = _world(own=False, **overrides)  # over 3ds Max's background too
            self.assertEqual((_labels(wd), issues), (tuple(BACK if x == OWN else x for x in want), []))

    def test_over_black_they_show_in_their_rays_alone(self):
        for overrides, want in ((DIRECT_ON, (DIRECT_NAME, None, None, None)),
                                (REFLECTION_ON, (None, None, REFLECTION_NAME, None)),
                                (REFRACTION_ON, (None, None, None, REFRACTION_NAME))):
            wd, issues = _world(background=E.BLACK, **overrides)
            self.assertEqual((_labels(wd), issues), (want, []))
        self.assertEqual(_world(background=E.BLACK), (None, []))
        self.assertEqual(_world(background=E.BLACK, direct=_over(DIRECT_NAME, E.BLACK)), (None, []))

    def test_a_black_override_replaces_the_environment(self):
        wd = _world(direct=_over(DIRECT_NAME, E.BLACK))[0]
        self.assertEqual((_labels(wd), any(wd.camera.color)), ((DIRECT_NAME, OWN, OWN, OWN), False))

    def test_a_dome_comes_first(self):
        dome = "the dome light Dome"
        for camera, want, lines in ((True, (dome,) * 4, [OWN, REFLECTION_NAME, DIRECT_NAME]),
                                    (False, (DIRECT_NAME, dome, dome, OWN), [REFLECTION_NAME])):
            wd, issues = _world(L.DomeDescription(7, "Dome", radiance=1.0, camera=camera), **DIRECT_ON, **REFLECTION_ON)
            self.assertEqual((_labels(wd), issues), (want, [E.DROPPED % (x, dome) for x in lines]))

    def test_the_strength_and_the_swatch_rule(self):
        """1 W/m2/sr for a white one, the environment's and an override's; with the gamma off the camera sees it as
        stored."""
        for swatches, value in ((colors.GAMMA_ON, 0.4), (colors.GAMMA_OFF, colors.srgb_to_linear(0.4))):
            wd = _world(swatches=swatches, **DIRECT_ON)[0]
            self.assertEqual((wd.camera.radiance, wd.camera.color, wd.camera.shown),
                             (1.0, (0.0, value, 0.0), not swatches.linear))
            self.assertEqual((wd.diffuse.radiance, wd.diffuse.shown), (1.0, not swatches.linear))

    def test_a_map_without_its_image(self):
        wd = _world(direct=_over(DIRECT_NAME, GREEN, 5))[0]
        source = wd.camera
        self.assertEqual((source.texmap, source.instead), (5, "the color of %s is used" % DIRECT_NAME))
        again, issues = wd.without(source)
        self.assertEqual((again.camera, source.texmap, source.radiance, issues), (source, None, 1.0, []))
        self.assertEqual(_labels(again), (DIRECT_NAME, OWN, OWN, OWN))

    def test_black_stands_in_for_its_map(self):
        env = E.Environment(classids.CORONA_RENDERER, "Corona", 5, "Bitmap", "", True, E.BLACK, E.BLACK, E.WHITE, 1.0,
                            own=True)
        wd = E.world(None, env, colors.GAMMA_ON)[0]
        self.assertEqual(wd.main.instead, "Corona's environment color is black, it gives no World")
        self.assertEqual(wd.without(wd.main), (None, []))


if __name__ == "__main__":
    unittest.main()
