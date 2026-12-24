# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests of a standard Skylight as a source of the World (maxdrop/convert/skylight.py, environment.py): its block 0 as
the oracles have it, which node lights under which renderer, its color, map and environment, the rays it gets, and a
map without its image. No Blender.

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

_spec = importlib.util.spec_from_file_location("maxdrop_test_patching",
                                               os.path.join(support.ROOT, "tests", "patching.py"))
_patching = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_patching)
patch_all = _patching.patch_all

L, conv, classids, colors, texmaps = support.L, support.conv, support.classids, support.colors, support.texmaps
E = importlib.import_module(support._PKG + ".convert.environment")
S = importlib.import_module(support._PKG + ".convert.skylight")
materials = importlib.import_module(support._PKG + ".convert.materials")
assets = importlib.import_module(support._PKG + ".reader.assets")
cfb = importlib.import_module(support._PKG + ".reader.cfb")
pblock = importlib.import_module(support._PKG + ".reader.pblock")
reader_materials = importlib.import_module(support._PKG + ".reader.materials")
reader_scene = importlib.import_module(support._PKG + ".reader.scene")

FIXTURES = os.path.join(support.ROOT, "tests", "fixtures")
UNIT = L.DOME_RADIANCE[L.UNITS_DEFAULT]
VRAY, SCANLINE, CORONA = classids.VRAY_RENDERER, classids.SCANLINE_RENDERER, texmaps.CORONA_RENDERER
GREEN, RED = (0.0, 0.4, 0.0), (0.5, 0.0, 0.0)
SKY, BACK, MAP, DOME = "the Skylight Sky", "the background color", "the environment map", "the dome light Dome"
# the oracle's name of each parameter -> its key in read_params' values
NAMES = {"color": "color", "multiplier": "multiplier", "on": "on", "sky_color_map_on": "map_on",
         "sky_color_map_amt": "map_amount", "sky_mode": "mode"}


def _open(name):
    with cfb.CompoundFile(os.path.join(FIXTURES, name + ".max")) as cf:
        return reader_scene.Scene.from_file(cf)


def _values(**changes):
    """read_params' values of a Skylight: (0, 0.4, 0) x 1, on, without a map."""
    return dict({L.CLASS: L.SKYLIGHT, "color": GREEN, "multiplier": 1.0, "on": 1, "map": None, "map_on": 1,
                 "map_amount": 100.0, "mode": L.SKY_COLOR}, **changes)


def _env(**changes):
    env = E.Environment(SCANLINE, "Scanline Renderer", None, "", "", False, RED, E.BLACK, E.WHITE, 1.0)
    return env._replace(**changes)


BITMAP = dict(map=3, map_name="Bitmap", use_map=True)  # an environment map that is converted


def _source(env=None, scene=None, swatches=colors.GAMMA_ON, **changes):
    return S.source(scene, [(7, "Sky", _values(**changes))], _env() if env is None else env, swatches)


def _world(dome=None, sky=None, **changes):
    env = _env(**changes)
    return E.world(dome, env, colors.GAMMA_ON, S.source(None, [(7, "Sky", _values(**sky or {}))], env,
                                                        colors.GAMMA_ON)[0])


def _labels(wd):
    return tuple(None if s is None else s.label for s in (wd.camera, wd.diffuse, wd.glossy, wd.transmission))


class Read(unittest.TestCase):
    def test_the_values_the_oracles_have(self):
        found = 0
        for name in ("environment_owner", "environment_sky", "lights_standard"):
            scene = _open(name)
            with open(os.path.join(FIXTURES, name + ".oracle.json"), encoding="ascii") as f:
                want = {n["name"]: {p["name"]: p["value"] for p in n["light"]["blocks"][0]["params"]}
                        for n in json.load(f)["nodes"] if n["base_class_name"] == "Skylight"}
            for i in scene.walk():
                node = scene.node(i)
                if node.name not in want:
                    continue
                with self.subTest(node.name):
                    values, issues = L.read_params(scene, scene.object_stack(node.object).base)
                    params = want[node.name]
                    self.assertEqual((issues, values["map"] is None), ([], params["sky_color_map"] is None))
                    for key, ours in NAMES.items():
                        got, value = (v if isinstance(v, (tuple, list)) else [v] for v in (values[ours], params[key]))
                        self.assertEqual(len(got), len(value))
                        for a, b in zip(got, value):
                            self.assertAlmostEqual(a, b, delta=1e-6, msg=key)
                    if values["map"] is not None:
                        self.assertEqual(scene.entry(values["map"]).class_id, classids.BITMAP_TEX)
                    found += 1
        self.assertEqual(found, 5)

    def test_a_damaged_block(self):
        """Values that are animated or of another kind take the default; without block 0 it is not read."""
        def read(blocks):
            with patch_all(L, "_blocks", lambda scene, i: (blocks, [])):
                return L._read_blocks(None, 0, L.SKYLIGHT, None)

        def block(stored):
            return types.SimpleNamespace(issues=(), get=lambda pid, tab=0, default=None: stored.get(pid, default))

        nan, new = float("nan"), dict(color=(0.95, 0.95, 1.0), multiplier=1.0, on=1, map_on=1, map_amount=100.0,
                                      mode=L.SKY_COLOR, map=None)
        for stored, lines in (({}, []), ({0: (nan, 0.0, 0.0), 1: nan, 2: 5, 3: "x", 7: None, 10: "x", 13: ()}, []),
                              ({10: pblock.Animated(3)}, ["multiplier is animated: 1.0 is used"])):
            values, issues = read({0: block(stored)})
            self.assertEqual(({key: values[key] for key in new}, issues), (new, lines), stored)
        with self.assertRaises(L.LightError):
            read({})


@unittest.skipIf(conv is None, "numpy missing")
class Fixtures(unittest.TestCase):
    def lines(self, name):
        """(the SceneDescription, {node name: its lines of a fixture's Skylights})."""
        desc = conv.read(os.path.join(FIXTURES, name + ".max"))
        skies = {n.index: n.name for n in desc.nodes if n.class_name == "Skylight"}
        self.assertEqual({n.kind for n in desc.nodes if n.index in skies}, {conv.EMPTY})
        return desc, {name: [r for i, r in desc.issues if i == node] for node, name in skies.items()}

    def test_the_first_that_is_on_lights_environment_sky(self):
        desc, lines = self.lines("environment_sky")
        sky = desc.world.diffuse
        self.assertEqual((sky.name, sky.texmap, sky.shown, desc.world.main), ("FixtureSkyLight", None, False, sky))
        self.assertAlmostEqual(sky.radiance, 1.5 * UNIT, delta=1e-6)
        for got, swatch in zip(sky.color, (200, 220, 255)):  # saved with the gamma off
            self.assertAlmostEqual(got, colors.srgb_to_linear(swatch / 255.0), delta=1e-5)
        self.assertEqual(lines, {"FixtureSkyLight": [], "FixtureSkyLightEnv": [],
                                 "FixtureSkyLightMap": ["light: " + S.SECOND % "FixtureSkyLight"]})

    def test_v_ray_ignores_environment_owners(self):
        desc, lines = self.lines("environment_owner")
        self.assertEqual((desc.world, lines),
                         (None, {"FixtureOwnerSkyLight": ["light: not built: the current renderer is V-Ray, which "
                                                          "renders nothing for a Skylight"]}))

    def test_lights_standards(self):
        desc, lines = self.lines("lights_standard")
        self.assertEqual((_labels(desc.world), lines),
                         (("the VRaySky", "the Skylight StdSky", "the VRaySky", "the VRaySky"), {"StdSky": []}))
        self.assertAlmostEqual(desc.world.diffuse.radiance, 0.7 * UNIT, delta=1e-6)


class Pick(unittest.TestCase):
    """Which node is the light, and what it is made of."""

    def test_which_renderer(self):
        nodes = [(1, "A", _values(on=0)), (2, "B", _values()), (3, "C", _values())]
        for env, reason in ((_env(renderer=VRAY),
                             "the current renderer is V-Ray, which renders nothing for a Skylight"),
                            (_env(renderer=CORONA, renderer_name="Corona 12"),
                             "the current renderer is Corona, which renders nothing for a Skylight"),
                            (_env(renderer=(1, 2), renderer_name="Arnold"), S.IN_ANOTHER % "Arnold"),
                            (_env(renderer=None, renderer_name=""), S.IN_ANOTHER % "not known"),
                            (None, S.IN_ANOTHER % "not known")):
            self.assertEqual(S.source(None, nodes, env, colors.GAMMA_ON),
                             (None, [(2, "not built: " + reason), (3, "not built: " + reason)]))

    def test_the_first_that_is_on(self):
        shared = _values()
        sky, issues = S.source(None, [(1, "A", _values(on=0)), (2, "", shared), (3, "Inst", shared),
                                      (4, "D", _values(on=0)), (5, "E", _values())], _env(), colors.GAMMA_ON)
        self.assertEqual((sky.node, sky.label, issues),
                         (2, "the Skylight object 2", [(3, S.SECOND % "object 2"), (5, S.SECOND % "object 2")]))
        for nodes in ([], [(1, "A", _values(on=0))]):
            self.assertEqual(S.source(None, nodes, _env(), colors.GAMMA_ON), (None, []))

    def test_a_black_first_one_is_still_the_one_used(self):
        sky, issues = S.source(None, [(1, "A", _values(multiplier=0.0)), (2, "B", _values())], _env(background=E.BLACK),
                               colors.GAMMA_ON)
        self.assertEqual((sky.node, issues), (1, [
            (2, "a second Skylight: not imported (the first that is on, A, is the one used)")]))
        self.assertEqual(E.world(None, _env(background=E.BLACK), colors.GAMMA_ON, sky), (None, [E.DARK % sky.label]))

    def test_a_mode_that_is_not_known_is_its_color_and_a_line(self):
        sky, issues = _source(_env(**BITMAP), mode=5)
        self.assertEqual((sky.color, sky.texmap, issues), (GREEN, None, [(7, S.MODE % 5)]))

    def test_the_color_by_the_multiplier(self):
        for swatches in (colors.GAMMA_ON, colors.GAMMA_OFF):
            sky, issues = _source(swatches=swatches, multiplier=2.0)
            self.assertEqual((sky.color, sky.radiance, sky.texmap, sky.cover, issues),
                             (swatches.color(GREEN), 2.0 * UNIT, None, 1.0, []))
            self.assertEqual((sky.dome, sky.hemisphere), (False, False))

    def test_a_multiplier_out_of_range_gives_no_light(self):
        for multiplier, line in ((-2.0, L.NEGATIVE % ("multiplier", -2.0)), (1e39, L.OUT_OF_RANGE)):
            sky, issues = _source(_env(**BITMAP), multiplier=multiplier, mode=L.SKY_ENVIRONMENT)
            self.assertEqual((sky.radiance, sky.texmap, issues), (0.0, None, [(7, line)]))

    def test_its_map_over_its_color(self):
        with mock.patch.object(E, "_map_issue", lambda *args: ""), \
                mock.patch.object(E, "_class_of", lambda *args: (None, "Bitmap")):
            for changes, want in (({}, (5, 1.0)), ({"map_amount": 70.0}, (5, 0.7)), ({"map_amount": 250.0}, (5, 1.0)),
                                  ({"map_amount": 0.0}, (None, 1.0)), ({"map_amount": -5.0}, (None, 1.0)),
                                  ({"map_on": 0}, (None, 1.0)), ({"map": None}, (None, 1.0))):
                sky, issues = _source(**dict({"map": 5, "multiplier": 2.0}, **changes))
                self.assertEqual(((sky.texmap, sky.cover), sky.color, sky.radiance, issues),
                                 (want, GREEN, 2.0 * UNIT, []), changes)

    def test_a_map_that_is_not_converted_is_its_color_and_a_line(self):
        scene = _open("environment_owner")
        bitmap = next(i for i in range(len(scene)) if scene.is_a(i, classids.SC_TEXMAP, classids.BITMAP_TEX))
        self.assertEqual(_source(scene=scene, map=bitmap, map_amount=70.0)[0].texmap, bitmap)
        place = reader_materials.placement
        with mock.patch.object(reader_materials, "placement",
                               lambda *args: place(*args)._replace(environment=False)):
            sky, issues = _source(scene=scene, map=bitmap, map_amount=70.0)
        self.assertEqual((sky.texmap, sky.cover, issues), (None, 1.0, [
            (7, "its sky color map is a Bitmap that is not in spherical environment mapping (texture): not "
                "imported")]))
        with mock.patch.object(E, "_IMAGES", ()):
            self.assertTrue(_source(scene=scene, map=bitmap)[1][0][1].startswith("its sky color map is a Bitmap: not"))

    def test_the_scene_environment(self):
        """Its own color and map do not count."""
        mode = dict(mode=L.SKY_ENVIRONMENT, multiplier=0.5, map=9, map_amount=70.0)
        sky, issues = _source(**mode)
        self.assertEqual((sky.color, sky.texmap, sky.radiance, sky.cover, issues), (RED, None, 0.5 * UNIT, 1.0, []))
        sky, issues = _source(_env(**BITMAP), **mode)
        self.assertEqual((sky.color, sky.texmap, sky.radiance, sky.cover, issues), (RED, 3, 0.5 * UNIT, 1.0, []))
        for off in (dict(BITMAP, use_map=False), dict(BITMAP, map_issue=E.MAP % "Bitmap")):
            self.assertIsNone(_source(_env(**off), **mode)[0].texmap)


class Rays(unittest.TestCase):
    """The rays it gets: the Scanline Renderer's pixels (docs/FORMAT.md, "Environment, measured")."""

    def test_over_a_background(self):
        self.assertEqual(_world(), (mock.ANY, []))
        wd = _world()[0]
        self.assertEqual((_labels(wd), wd.main.label), ((BACK, SKY, BACK, BACK), BACK))
        self.assertEqual(_labels(_world(**BITMAP)[0]), (MAP, SKY, MAP, MAP))
        wd = _world(sky={"mode": L.SKY_ENVIRONMENT}, **BITMAP)[0]
        self.assertEqual((_labels(wd), wd.diffuse.texmap), ((MAP, SKY, MAP, MAP), 3))

    def test_over_black(self):
        wd, issues = _world(background=E.BLACK)
        self.assertEqual((_labels(wd), wd.main.label, issues), ((None, SKY, None, None), SKY, []))

    def test_beside_a_dome(self):
        for switches, back, want, lines in (
                ({}, E.BLACK, (DOME,) * 4, [SKY]), ({}, RED, (DOME,) * 4, [BACK, SKY]),
                ({"camera": False}, RED, (BACK, DOME, DOME, BACK), [SKY]),
                ({"diffuse": False}, E.BLACK, (DOME, SKY, DOME, DOME), []),
                ({"diffuse": False}, RED, (DOME, SKY, DOME, DOME), [BACK])):
            with self.subTest(switches):
                wd, issues = _world(L.DomeDescription(1, "Dome", radiance=1.0, **switches), background=back)
                self.assertEqual((_labels(wd), wd.main.label, issues),
                                 (want, DOME, [E.DROPPED % (label, DOME) for label in lines]))

    def test_a_black_one_is_a_line(self):
        dark = [E.DARK % SKY]
        for sky in ({"color": E.BLACK}, {"multiplier": 0.0}):
            self.assertEqual(_world(sky=sky, background=E.BLACK), (None, dark))
            wd, issues = _world(sky=sky)
            self.assertEqual((_labels(wd), issues), ((BACK, None, BACK, BACK), dark))
        self.assertEqual(_world(sky={"mode": L.SKY_ENVIRONMENT}, background=E.BLACK), (None, dark))


class Lost(unittest.TestCase):
    """WorldDescription.without(): a map whose image is not there."""

    def test_its_own_map(self):
        for back, camera in ((RED, BACK), (E.BLACK, None)):
            sky = S.SkylightSource(7, "Sky", GREEN, UNIT, 5, 0.7)
            wd, _issues = E.world(None, _env(background=back), colors.GAMMA_ON, sky)
            other, issues = wd.without(sky)
            self.assertEqual((_labels(other), issues, other.diffuse, sky.texmap, sky.radiance),
                             ((camera, SKY, camera, camera), [], sky, None, UNIT))
            self.assertEqual(sky.instead, "its color is used")
        sky = S.SkylightSource(7, "Sky", E.BLACK, UNIT, 5)
        wd = E.world(None, _env(background=E.BLACK), colors.GAMMA_ON, sky)[0]
        self.assertEqual((wd.without(sky), sky.instead), ((None, [E.DARK % SKY]), "its color is black"))

    def test_the_environments_map_it_takes(self):
        """Lost once for each of the two: the background color for both."""
        wd, _issues = _world(sky={"mode": L.SKY_ENVIRONMENT}, **BITMAP)
        sky = wd.diffuse
        half = wd.without(wd.camera)[0]
        self.assertEqual((_labels(half), sky.texmap), ((BACK, SKY, BACK, BACK), 3))
        whole, issues = half.without(sky)
        self.assertEqual((_labels(whole), sky.color, issues, sky.instead),
                         ((BACK, SKY, BACK, BACK), RED, [], "the background color is used"))

    def test_the_environments_map_it_takes_over_black(self):
        """Lost for both, in either order: no World, one line for the black Skylight."""
        for first in ("camera", "diffuse"):
            wd, _issues = _world(sky={"mode": L.SKY_ENVIRONMENT}, background=E.BLACK, **BITMAP)
            sources = [getattr(wd, ray) for ray in ("camera", "diffuse")]
            if first == "diffuse":
                sources.reverse()
            half, _issues = wd.without(sources[0])
            self.assertEqual(half.without(sources[1]), (None, [E.DARK % SKY]), first)
            self.assertEqual({s.instead for s in sources if s.node == 7}, {"the background color is black"})


class Turn(unittest.TestCase):
    def test_a_bitmaps_u_offset_turns_it_as_the_environments(self):
        """environment_vray_map's Bitmap, U offset 0.15."""
        with cfb.CompoundFile(os.path.join(FIXTURES, "environment_vray_map.max")) as cf:
            scene = reader_scene.Scene.from_file(cf)
            graph = reader_materials.MaterialGraph(scene)
            swatches = colors.of_scene(scene)
            texmap = E.read(scene)[0].map
            found = types.SimpleNamespace(find=lambda path, resolved: ("found", path))
            tex = texmaps.TexmapConverter(graph, assets.AssetTable.from_file(cf), textures=found, swatches=swatches)
            sky = S.SkylightSource(7, "Sky", GREEN, UNIT, texmap)
            dt, issues = L.dome_texture(tex.convert(materials.MapRef(texmap), texmaps.COLOR, sky.color), graph, sky)
        self.assertEqual(issues, [])
        self.assertAlmostEqual(dt.turn, math.radians(90.0 - 54.0), delta=1e-6)


if __name__ == "__main__":
    unittest.main()
