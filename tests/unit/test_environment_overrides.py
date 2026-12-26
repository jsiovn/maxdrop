# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests of V-Ray's environment overrides (maxdrop/convert/environment.py): the renderer's block 7 as the oracle has
it, damaged and of another V-Ray, the source each kind of ray gets, and a map without its image. No Blender.

    python -I -m unittest discover tests
"""
import contextlib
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

L, classids, colors, texmaps = support.L, support.classids, support.colors, support.texmaps
E = importlib.import_module(support._PKG + ".convert.environment")
materials = importlib.import_module(support._PKG + ".convert.materials")
assets = importlib.import_module(support._PKG + ".reader.assets")
cfb = importlib.import_module(support._PKG + ".reader.cfb")
chunks = importlib.import_module(support._PKG + ".reader.chunks")
controllers = importlib.import_module(support._PKG + ".reader.controllers")
pblock = importlib.import_module(support._PKG + ".reader.pblock")
reader_materials = importlib.import_module(support._PKG + ".reader.materials")
reader_scene = importlib.import_module(support._PKG + ".reader.scene")

FIXTURES = os.path.join(support.ROOT, "tests", "fixtures")
UNIT = L.DOME_RADIANCE[L.UNITS_DEFAULT]
GI, REFLECTION, REFRACTION, MATTE = 60, 143, 249, 340  # the first id of each override: its switch
GI_NAME, REFLECTION_NAME, REFRACTION_NAME = ("V-Ray's GI override", "V-Ray's reflection / refraction override",
                                             "V-Ray's refraction override")
RED = (0.5, 0.0, 0.0)
BACK, DOME = "the background color", "the dome light Dome"  # what a source is called


def _open(name):
    with cfb.CompoundFile(os.path.join(FIXTURES, name + ".max")) as cf:
        return reader_scene.Scene.from_file(cf)


@contextlib.contextmanager
def _block(changes):
    """The renderer's block 7 with parameters changed: {id: its value, a pblock.Param or None (not stored)}."""
    param = pblock.ParamBlock2.param

    def changed(self, pid):
        p = param(self, pid)
        if self.block_id != E.OVERRIDES_BLOCK or pid not in changes:
            return p
        new = changes[pid]
        return new if new is None or isinstance(new, pblock.Param) else p._replace(values=(new,))

    with mock.patch.object(pblock.ParamBlock2, "param", changed):
        yield


def _only(first):
    """The changes that leave one override on."""
    return {i: 0 for i in (GI, REFLECTION, REFRACTION, MATTE) if i != first}


class Read(unittest.TestCase):
    """The fixture environment: all four on, the GI one with a VRayBitmap."""

    @classmethod
    def setUpClass(cls):
        cls.scene = _open("environment")
        cls.renderer = next(i for i in range(len(cls.scene)) if cls.scene.is_a(
            i, cls.scene.entry(i).superclass if cls.scene.entry(i) else 0, classids.VRAY_RENDERER))

    def read(self, changes=None):
        with _block(changes or {}):
            env, issues = E.read(self.scene)
        return env.overrides, issues

    def test_the_values_the_oracle_has(self):
        with open(os.path.join(FIXTURES, "environment.oracle.json"), encoding="ascii") as f:
            params = {p["id"]: p["value"] for b in json.load(f)["renderer"]["blocks"] if b["block_id"] == 7
                      for p in b["params"]}
        found, issues = self.read()
        self.assertEqual(issues, [E.MATTE])
        for first, override, name in zip((GI, REFLECTION, REFRACTION), found, (GI_NAME, REFLECTION_NAME,
                                                                              REFRACTION_NAME)):
            with self.subTest(name):
                self.assertEqual(override.label, name)
                for got, want in zip(override.color + (override.multiplier,), params[first + 1] + [params[first + 2]]):
                    self.assertAlmostEqual(got, want, delta=1e-6)
        self.assertEqual((self.scene.entry(found.gi.map).class_id, found.reflection.map, found.refraction.map),
                         (classids.VRAY_BITMAP, None, None))

    def test_each_alone(self):
        self.assertEqual([bool(x) for x in self.read(_only(GI))[0]], [True, False, False, False])
        self.assertEqual([bool(x) for x in self.read(_only(REFLECTION))[0]], [False, True, False, False])
        self.assertEqual(self.read(_only(REFRACTION)), (E.Overrides(), [E.REFRACTION_ALONE]))
        self.assertEqual(self.read(_only(MATTE)), (E.Overrides(), [E.MATTE]))
        self.assertEqual(self.read(_only(None)), (E.Overrides(), []))

    def test_every_other_fixture_has_none(self):
        for name in ("environment_owner", "environment_vray_color", "environment_vray_map", "environment_dome",
                     "daylight_vray", "exposure_control"):
            env, issues = E.read(_open(name))
            self.assertEqual((env.renderer, env.overrides, issues), (classids.VRAY_RENDERER, E.Overrides(), []), name)

    def test_the_map_switched_off_is_the_color(self):
        self.assertIsNone(self.read({GI + 4: 0})[0].gi.map)

    def test_a_block_of_another_vray_has_none_and_no_line(self):
        whole = {first + k: None for first in (GI, REFLECTION, REFRACTION, MATTE) for k in range(5)}
        self.assertEqual(self.read(whole), (E.Overrides(), []))
        only = _only(GI)
        for k, kind in ((0, 1), (1, 3), (2, 1), (3, 17), (4, 0)):  # one id missing, or of another type
            for change in (None, pblock.Param(GI + k, kind, 0, (0,), None, None)):
                self.assertEqual(self.read({**only, GI + k: change}), (E.Overrides(), []), (k, change))
        with mock.patch.object(E, "OVERRIDES_BLOCK", 8):
            self.assertEqual(self.read(), (E.Overrides(), []))
        for slot in (1, 99):  # no block there, no reference
            with mock.patch.object(E, "OVERRIDES_SLOT", slot):
                self.assertEqual(self.read(), (E.Overrides(), []))

    def test_what_cannot_be_read_is_a_line(self):
        only = _only(GI)
        for change, why in (({GI + 2: pblock.Param(GI + 2, None, 0, None, b"", "cut short")}, "cut short"),
                            ({GI + 2: pblock.Animated(None)}, "a controller is missing"),
                            ({GI + 2: float("nan")}, "a value that is not a number"),
                            ({GI + 1: (0.0, float("inf"), 0.0)}, "a value that is not a number")):
            with self.subTest(why):
                self.assertEqual(self.read({**only, **change}), (E.Overrides(), [E.OVERRIDE_UNREAD % (GI_NAME, why)]))
        self.assertEqual(self.read({**only, GI: pblock.Animated(None)})[1],
                         [E.OVERRIDE_UNREAD % (GI_NAME, "a controller is missing")])  # on or off: not known
        with mock.patch.object(pblock.ParamBlock2, "from_chunk", side_effect=chunks.ChunkError("no header")):
            self.assertEqual(E._overrides(self.scene, self.renderer, issues := []), E.Overrides())
        self.assertEqual(issues, [E.OVERRIDES_UNREAD % "no header"])

    def test_a_damaged_override_that_is_off_is_no_line(self):
        for change in (pblock.Param(GI + 2, None, 0, None, b"", "cut short"), pblock.Animated(None), float("nan")):
            self.assertEqual(self.read({**_only(None), GI + 2: change}), (E.Overrides(), []))

    def test_a_damaged_entry_of_the_block(self):
        """The block read with one entry cut short: a line for its override. A map's entry leaves the references after
        it empty: a line too for a later override in use, whose map is then not known. Nothing for other settings."""
        entry = pblock._entry

        def read(pid, changes):
            def cut(buf, *args):
                if int.from_bytes(bytes(buf[:2]), "little") == pid:
                    raise pblock._Damaged("cut short")
                return entry(buf, *args)

            with mock.patch.object(pblock, "_entry", cut), _block(changes):
                issues = []
                return E._overrides(self.scene, self.renderer, issues), issues

        found, issues = read(GI + 3, _only(REFLECTION))
        self.assertEqual((found.gi, found.reflection.map, issues), (
            None, None, ["the map of %s cannot be read (block references and controllers after parameter %d "
                         "unresolved): not imported" % (REFLECTION_NAME, GI + 3)]))
        found, issues = read(GI + 3, {MATTE: 0, REFRACTION: 0})
        self.assertEqual((found.gi, issues[0], len(issues)), (None, E.OVERRIDE_UNREAD % (GI_NAME, "cut short"), 2))
        found, issues = read(REFLECTION, {GI: 0, MATTE: 0})
        self.assertEqual((found, issues), (E.Overrides(), [E.OVERRIDE_UNREAD % (REFLECTION_NAME, "cut short"),
                                                           E.REFRACTION_ALONE]))
        found, issues = read(MATTE + 3, _only(REFLECTION))  # after the map in use, an empty slot: nothing is lost
        self.assertEqual((bool(found.reflection), issues), (True, []))

    def test_a_controller_of_another_kind(self):
        """A float controller for the color, a color one for the switches and the multiplier: the default and a line."""
        holder = next(i for i in range(len(self.scene)) if self.scene.is_a(
            i, classids.SC_RENDER_ENVIRONMENT, classids.RENDER_ENVIRONMENT))
        refs = self.scene.refs(holder)
        number, color = pblock.Animated(refs[E.LEVEL_SLOT]), pblock.Animated(refs[E.BACKGROUND_SLOT])
        for at, new, what in ((1, number, "color"), (2, color, "multiplier"), (4, color, "map switch")):
            found, issues = self.read({**_only(GI), GI + at: new})
            self.assertEqual((bool(found.gi), E.KIND % ("%s of %s" % (what, GI_NAME)) in issues), (True, True), what)
        self.assertEqual(self.read({**_only(GI), GI: color}), (E.Overrides(), [E.KIND % ("switch of " + GI_NAME)]))

    def test_a_negative_multiplier_is_zero(self):
        found, issues = self.read({**_only(REFLECTION), REFLECTION + 2: -2.0})
        self.assertEqual((found.reflection.multiplier, issues), (0.0, [E.OVERRIDE_NEGATIVE % (REFLECTION_NAME, -2.0)]))
        self.assertEqual(self.read({**_only(GI), GI + 2: -2.0})[1], [])  # its map counts, not the multiplier

    def test_an_animated_value_is_its_first_frame_and_a_line(self):
        with mock.patch.object(controllers, "parameter_value", lambda scene, i: (0.25, [])), \
                mock.patch.object(E, "_keys", lambda scene, i: 2):
            found, issues = E.read(self.scene)[0].overrides, []
            with _block({**_only(GI), GI + 2: pblock.Animated(1)}):
                found = E._overrides(self.scene, self.renderer, issues)
        self.assertEqual((found.gi.multiplier, issues), (0.25, [E.ANIMATED % ("multiplier of " + GI_NAME)]))

    def test_another_map_is_the_color_and_a_line(self):
        found, issues = self.read(_only(GI))
        with mock.patch.object(E, "_IMAGES", ()):
            other, lines = E._overrides(self.scene, self.renderer, issues), issues
        self.assertEqual((other.gi, other.gi.map), (found.gi._replace(map=None), None))
        self.assertEqual(lines[0], "the map of V-Ray's GI override is a VRayBitmap: not imported yet (environment -> "
                                   "World is later work)")
        for line in (E.MAP_MAPPING % ("VRayBitmap", "angular"), E.MAP_UNREAD % "cut short"):
            with mock.patch.object(E, "_map_issue", lambda *args, line=line: line):
                E._overrides(self.scene, self.renderer, issues := [])
            self.assertEqual(issues[0], "the map of V-Ray's GI override" + line[len("the environment map"):])

    def test_another_renderer_is_not_asked(self):
        with mock.patch.object(classids, "VRAY_RENDERER", classids.ClassId(1, 2)):
            self.assertEqual(E.read(self.scene)[0].overrides, E.Overrides())


GREEN, BLUE, GREY = (0.0, 0.4, 0.0), (0.0, 0.0, 0.4), (0.2, 0.2, 0.2)
MAP = 5  # an object index


def _gi(color=GREEN, multiplier=1.0, texmap=None):
    return E.Override(GI_NAME, color, multiplier, texmap)


def _reflection(color=BLUE, multiplier=1.0, texmap=None):
    return E.Override(REFLECTION_NAME, color, multiplier, texmap)


def _refraction(color=GREY, multiplier=1.0, texmap=None):
    return E.Override(REFRACTION_NAME, color, multiplier, texmap)


def _dome(**switches):
    return L.DomeDescription(7, "Dome", radiance=1.0, **switches)


def _world(dome=None, background=RED, swatches=colors.GAMMA_ON, texmap=None, **overrides):
    return E.world(dome, E.Environment(classids.VRAY_RENDERER, "V-Ray", texmap, "", "", texmap is not None, background,
                                       E.BLACK, E.WHITE, 1.0, E.Overrides(**overrides)), swatches)


def _labels(wd):
    return tuple(None if s is None else s.label for s in (wd.camera, wd.diffuse, wd.glossy, wd.transmission))


class Rays(unittest.TestCase):
    """Which source each kind of ray gets: V-Ray 5.2's pixels (docs/FORMAT.md, "V-Ray's overrides")."""

    def test_over_a_background(self):
        for overrides, want in (
                ({"gi": _gi()}, (BACK, GI_NAME, BACK, BACK)),
                ({"reflection": _reflection()}, (BACK, BACK, REFLECTION_NAME, REFLECTION_NAME)),
                ({"reflection": _reflection(), "refraction": _refraction()},
                 (BACK, BACK, REFLECTION_NAME, REFRACTION_NAME)),
                ({"gi": _gi(), "reflection": _reflection(), "refraction": _refraction()},
                 (BACK, GI_NAME, REFLECTION_NAME, REFRACTION_NAME)),
                ({"gi": _gi(E.BLACK)}, (BACK, GI_NAME, BACK, BACK))):  # black: the floor is dark
            wd, issues = _world(**overrides)
            self.assertEqual((_labels(wd), issues, wd.main.label), (want, [], BACK))

    def test_over_black(self):
        wd, issues = _world(background=E.BLACK, gi=_gi())
        self.assertEqual((_labels(wd), issues, wd.main), ((None, GI_NAME, None, None), [], wd.diffuse))
        wd, _issues = _world(background=E.BLACK, reflection=_reflection())
        self.assertEqual(_labels(wd), (None, None, REFLECTION_NAME, REFLECTION_NAME))
        self.assertEqual(_labels(_world(background=E.BLACK, gi=_gi(E.BLACK), reflection=_reflection())[0]),
                         (None, GI_NAME, REFLECTION_NAME, REFLECTION_NAME))
        wd, _issues = _world(background=E.BLACK, gi=_gi(E.BLACK), reflection=_reflection())
        self.assertIs(wd.main, wd.glossy)  # not named after the black one
        for dark in (_gi(E.BLACK), _gi(multiplier=0.0)):
            self.assertEqual(_world(background=E.BLACK, gi=dark, reflection=_reflection(E.BLACK)), (None, []))

    def test_beside_a_dome(self):
        """V-Ray's pixels ("A dome and the environment"); over black an invisible dome's glass shows the dome, as
        without an override."""
        both = {"reflection": _reflection(), "refraction": _refraction()}
        hidden = {name: E.DROPPED % (name, DOME) for name in (BACK, GI_NAME, REFLECTION_NAME, REFRACTION_NAME)}
        for switches, overrides, want, lines in (
                ({}, {"gi": _gi(), "reflection": _reflection()}, (DOME,) * 4, (BACK, GI_NAME, REFLECTION_NAME)),
                ({"camera": False}, {"gi": _gi(), "reflection": _reflection()},
                 (BACK, DOME, DOME, REFLECTION_NAME), (GI_NAME,)),
                ({"camera": False}, both, (BACK, DOME, DOME, REFRACTION_NAME), (REFLECTION_NAME,)),
                ({"camera": False, "glossy": False}, both, (BACK, DOME, REFLECTION_NAME, REFRACTION_NAME), ()),
                ({"camera": False, "diffuse": False}, dict(both, gi=_gi()), (BACK, GI_NAME, DOME, REFRACTION_NAME),
                 (REFLECTION_NAME,))):
            with self.subTest(switches):
                wd, issues = _world(_dome(**switches), **overrides)
                self.assertEqual((_labels(wd), wd.main.label), (want, DOME))
                self.assertEqual(issues, [hidden[name] for name in lines])
        wd, issues = _world(_dome(camera=False), background=E.BLACK, gi=_gi())
        self.assertEqual((_labels(wd), issues), ((None, DOME, DOME, DOME), [hidden[GI_NAME]]))
        blind = _dome(camera=False, diffuse=False, glossy=False)
        wd, issues = _world(blind, background=E.BLACK, reflection=_reflection())
        self.assertEqual((_labels(wd), wd.main.label, issues), ((None, None, REFLECTION_NAME, REFLECTION_NAME),
                                                                REFLECTION_NAME, [E.NO_RAY % (DOME, REFLECTION_NAME)]))

    def test_the_strength(self):
        """color x multiplier in a white background's unit; a map takes the place of both."""
        for swatches in (colors.GAMMA_ON, colors.GAMMA_OFF):
            source = _world(swatches=swatches, gi=_gi(multiplier=2.0))[0].diffuse
            self.assertEqual((source.color, source.radiance, source.texmap), (swatches.color(GREEN), 2.0 * UNIT, None))
        source = _world(gi=_gi(multiplier=2.0, texmap=MAP))[0].diffuse
        self.assertEqual((source.radiance, source.texmap), (UNIT, MAP))


class Turn(unittest.TestCase):
    """Which way a map faces in each override: as in the environment slot, V-Ray 5.2's pixels (maxdrop-zuw.4.27)."""

    def check(self, name, pick, turned):
        """u toward +X, +Y, -X, -Y of a fixture's map, in each of the three overrides."""
        with cfb.CompoundFile(os.path.join(FIXTURES, name + ".max")) as cf:
            scene = reader_scene.Scene.from_file(cf)
            graph = reader_materials.MaterialGraph(scene)
            found = types.SimpleNamespace(find=lambda path, resolved: ("found", path))
            tex = texmaps.TexmapConverter(graph, assets.AssetTable.from_file(cf), textures=found,
                                          swatches=colors.of_scene(scene))
            texmap = pick(scene)
            ir = tex.convert(materials.MapRef(texmap), texmaps.COLOR, GREEN)
        wd = _world(gi=_gi(texmap=texmap), reflection=_reflection(texmap=texmap),
                    refraction=_refraction(texmap=texmap))[0]
        for source in (wd.diffuse, wd.glossy, wd.transmission):
            self.assertIsInstance(source, E.OverrideSource)
            dt, issues = L.dome_texture(ir, graph, source)
            self.assertEqual(issues, [], source.label)
            for quarter, u in enumerate(turned):
                got = 0.5 + quarter / 4.0 + dt.turn / (2.0 * math.pi)
                self.assertAlmostEqual((got - u + 0.5) % 1.0, 0.5, delta=0.003, msg=source.label)

    def test_a_bitmap_and_its_u_offset(self):
        self.check("environment_vray_map", lambda scene: E.read(scene)[0].map,  # U offset 0.15
                   (0.600, 0.851, 0.098, 0.349))

    def test_a_vray_bitmap(self):
        self.check("environment", lambda scene: E.read(scene)[0].overrides.gi.map, (0.5, 0.75, 1.0, 0.25))
        self.check("vray_dome", lambda scene: next(  # the dome's map: horizontal rotation 30
            i for i in range(len(scene)) if scene.is_a(i, classids.SC_TEXMAP, classids.VRAY_BITMAP)),
            (0.584, 0.835, 0.082, 0.333))


class Lost(unittest.TestCase):
    """WorldDescription.without(): a map whose image is not there."""

    def test_an_overrides_map(self):
        wd, _issues = _world(gi=_gi(multiplier=2.0, texmap=MAP), reflection=_reflection())
        source = wd.diffuse
        other, issues = wd.without(source)
        self.assertEqual((_labels(other), issues), ((BACK, GI_NAME, REFLECTION_NAME, REFLECTION_NAME), []))
        self.assertIs(other.diffuse, source)
        self.assertIs(other.camera, wd.camera)
        self.assertEqual((source.texmap, source.radiance, source.instead),
                         (None, 2.0 * UNIT, "the color of V-Ray's GI override is used"))

    def test_the_environments_map_keeps_the_overrides(self):
        for background, camera in ((RED, BACK), (E.BLACK, None)):
            wd, _issues = _world(background=background, texmap=3, gi=_gi(texmap=MAP))
            self.assertEqual(_labels(wd), ("the environment map", GI_NAME) + ("the environment map",) * 2)
            gi = wd.diffuse
            other, issues = wd.without(wd.camera)
            self.assertEqual((_labels(other), issues), ((camera, GI_NAME, camera, camera), []))
            self.assertIs(other.diffuse, gi)
            self.assertEqual((gi.texmap, gi.radiance), (MAP, UNIT))

    def test_nothing_is_left(self):
        wd, _issues = _world(background=E.BLACK, gi=_gi(E.BLACK, texmap=MAP))
        self.assertEqual(_labels(wd), (None, GI_NAME, None, None))
        self.assertEqual(wd.without(wd.diffuse), (None, []))
        self.assertEqual(wd.main.instead, "V-Ray's GI override is black")


if __name__ == "__main__":
    unittest.main()
