# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""tools/first_open.py: the parts that need no Blender (pixel statistics, issue kinds, the verdict, which World the
images are rendered under, the log)."""
import collections
import importlib
import importlib.util
import json
import os
import shutil
import sys
import tempfile
import types
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_spec = importlib.util.spec_from_file_location("first_open", os.path.join(ROOT, "tools", "first_open.py"))
first_open = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(first_open)

_PKG = "maxdrop_convert_test"  # as in tests/unit/convert_scene_support.py: maxdrop/__init__.py (and bpy) never runs
if _PKG not in sys.modules:
    _pkg = types.ModuleType(_PKG)
    _pkg.__path__ = [os.path.join(ROOT, "maxdrop")]
    sys.modules[_PKG] = _pkg
cfb = importlib.import_module(_PKG + ".reader.cfb")
classids = importlib.import_module(_PKG + ".reader.classids")
reader_scene = importlib.import_module(_PKG + ".reader.scene")
chunks = importlib.import_module(_PKG + ".reader.chunks")
convert_scene = importlib.import_module(_PKG + ".convert.scene")
convert_report = importlib.import_module(_PKG + ".convert.report")
textures = importlib.import_module(_PKG + ".convert.textures")
environment = importlib.import_module(_PKG + ".convert.environment")
lights = importlib.import_module(_PKG + ".convert.lights")
try:
    import numpy
except ImportError:  # the plain tests skip what needs numpy (mesh reading), as tests/unit/test_convert_scene.py does
    numpy = None
FIXTURES = os.path.join(ROOT, "tests", "fixtures")


def image(*pixels):
    """A flat RGBA list of the given RGB pixels (alpha 1)."""
    flat = []
    for r, g, b in pixels:
        flat += [r, g, b, 1.0]
    return flat


def passing():
    """A result that passes every check."""
    return {
        "traceback": False, "exit_code": 0,
        "scene_camera": True,
        "image": {"mean_luminance": 0.2, "magenta_share": 0.0, "clipped_share": 0.0, "exposure": -2.331,
                  "lights_off_mean_luminance": 0.05},
        "rays": {"quadrants": [1.0, 1.0, 0.95, 0.9]},
        "room_height_m": 2.8,
        "accounting": {"nodes": True, "lights": True, "cameras": True, "modifiers": True, "textures": True},
    }


class ImageStats(unittest.TestCase):
    def test_black(self):
        stats = first_open.image_stats(image((0, 0, 0), (0, 0, 0)), 2, 1)
        self.assertEqual(stats["mean_luminance"], 0.0)
        self.assertEqual(stats["lit_share"], 0.0)
        self.assertEqual(stats["magenta_share"], 0.0)
        self.assertEqual(stats["clipped_share"], 0.0)

    def test_clipped_white(self):
        """White only: a saturated red or a warm blown-out pixel is not counted."""
        stats = first_open.image_stats(image((1, 1, 1), (0.995, 0.992, 1.0), (1, 0, 0), (1, 1, 0.85)), 2, 2)
        self.assertEqual(stats["clipped_share"], 0.5)

    def test_near_white_below_the_level_is_not_clipped(self):
        level = first_open.CLIPPED
        stats = first_open.image_stats(image((level - 0.001, 1, 1), (level, level, level)), 2, 1)
        self.assertEqual(stats["clipped_share"], 0.5)

    def test_half_magenta(self):
        stats = first_open.image_stats(image((1, 0, 1), (0.3, 0.02, 0.28), (0.5, 0.5, 0.5), (0.2, 0.2, 0.2)), 2, 2)
        self.assertEqual(stats["magenta_share"], 0.5)

    def test_purple_grey_and_dark_are_not_magenta(self):
        stats = first_open.image_stats(image((0.5, 0.4, 0.5), (0.05, 0.0, 0.05), (0.6, 0.0, 0.2)), 3, 1)
        self.assertEqual(stats["magenta_share"], 0.0)

    def test_luminance_uses_rec709_weights(self):
        stats = first_open.image_stats(image((1, 0, 0), (0, 1, 0), (0, 0, 1)), 3, 1)
        self.assertAlmostEqual(stats["mean_luminance"], (0.2126 + 0.7152 + 0.0722) / 3, places=4)

    def test_size_mismatch_is_refused(self):
        with self.assertRaises(ValueError):
            first_open.image_stats(image((0, 0, 0)), 2, 1)


class IssueKind(unittest.TestCase):
    def test_names_and_numbers_go(self):
        self.assertEqual(first_open.issue_kind("VRayBitmap 'wall.jpg': multiplier 2.5 not converted: 1"),
                         "VRayBitmap <name>: multiplier N not converted")

    def test_double_quotes_and_negative_numbers(self):
        self.assertEqual(first_open.issue_kind('light: decay "Inverse" at -12 m'), "light: decay <name> at N m")

    def test_plain_reason_keeps_its_words(self):
        self.assertEqual(first_open.issue_kind("camera: depth of field not imported"),
                         "camera: depth of field not imported")

    def test_unquoted_file_names_go(self):
        self.assertEqual(first_open.issue_kind("light: its photometric web Lamp-01_x.IES is a spot of 120 degrees"),
                         "light: its photometric web <file> is a spot of N degrees")
        self.assertEqual(first_open.issue_kind("light: web D:\\maps\\lamp.ies not read"),
                         "light: web <file> not read")

    def test_an_apostrophe_is_not_a_quote(self):
        self.assertEqual(first_open.issue_kind("light: the sun's dimming toward the horizon is not imported"),
                         "light: the sun's dimming toward the horizon is not imported")

    def test_a_bare_material_name_goes(self):
        self.assertEqual(first_open.issue_kind("Oak_Floor_X: no sub-material"), "<name>: no sub-material")
        self.assertEqual(first_open.issue_kind("Standard: shader 3 has no rule: its defaults"),
                         "<name>: shader N has no rule")

    def test_topics_stay(self):
        self.assertEqual(first_open.issue_kind("uvw map: a UVW Map above Edit Mesh is not evaluated"),
                         "uvw map: a UVW Map above Edit Mesh is not evaluated")
        self.assertEqual(first_open.issue_kind("map 12: graph cut"), "map N: graph cut")
        self.assertEqual(first_open.issue_kind("plane: a VRayPlane has no end in 3ds Max: built as a square of 159.5 m"),
                         "plane: a VRayPlane has no end in Nds Max")
        self.assertEqual(first_open.issue_kind("plane: not built: its two axes give no plane"),
                         "plane: not built: its two axes give no plane")
        self.assertEqual(first_open.issue_kind("point: its parameters cannot be read: no size"),
                         "point: its parameters cannot be read")
        self.assertEqual(first_open.issue_kind("texture not loaded: wood.jpg (no image data)"),
                         "texture not loaded: <file> (no image data)")

    def test_a_proxy_line_hides_its_file_name(self):
        """convert/proxies.py quotes a name as Python does; one unquoted goes by its extension."""
        for name in ("oak tree.vrmesh", "John's oak.vrmesh", "Sofa_01.cgeo", "oak's.ABC", "C:\\lib\\oak.vrmesh"):
            for line, kind in (("proxy: %r not found", "proxy: <name> not found"),
                               ("proxy: %r not read: an Alembic file", "proxy: <name> not read"),
                               ("proxy: %r is animated (12 frames): its first frame is built",
                                "proxy: <name> is animated (N frames)")):
                self.assertEqual(first_open.issue_kind(line % name), kind)
        for name in ("oak.vrmesh", "Sofa_01.cgeo", "oak.abc"):
            self.assertEqual(first_open.issue_kind("proxy: %s not found" % name), "proxy: <file> not found")

    def test_a_texture_not_loaded_hides_any_file_name(self):
        self.assertEqual(first_open.issue_kind("texture not loaded: wall_diffuse.webp (no image data)"),
                         "texture not loaded: <file> (no image data)")
        self.assertEqual(first_open.issue_kind("texture not loaded: Wall Diffuse (cannot read)"),
                         "texture not loaded: <file> (cannot read)")

    def test_not_built_keeps_its_reason(self):
        self.assertEqual(first_open.issue_kind("light: not built: VRayLight mesh lights are not imported yet"),
                         "light: not built: VRayLight mesh lights are not imported yet")

    def test_a_reason_without_a_colon_stays(self):
        self.assertEqual(first_open.issue_kind("2 faces with a repeated vertex or doubled, left out"),
                         "N faces with a repeated vertex or doubled, left out")

    def test_a_file_named_after_a_colon_is_cut(self):
        self.assertEqual(first_open.issue_kind("light: IES file not imported: C:/maps/lamp.ies"),
                         "light: IES file not imported")


class Verdict(unittest.TestCase):
    def test_everything_passes(self):
        verdict = first_open.verdict(passing())
        self.assertEqual(set(verdict),
                         {"traceback", "magenta", "lit", "exposed", "closed", "scale", "report", "passed"})
        self.assertTrue(all(verdict.values()), verdict)

    def check_fails(self, key, **change):
        result = passing()
        for name, value in change.items():
            path = name.split("__")
            target = result
            for part in path[:-1]:
                target = target[part]
            target[path[-1]] = value
        verdict = first_open.verdict(result)
        self.assertFalse(verdict[key], verdict)
        self.assertFalse(verdict["passed"])

    def test_a_traceback_fails(self):
        self.check_fails("traceback", traceback=True)

    def test_a_failed_blender_fails(self):
        self.check_fails("traceback", exit_code=1)

    def test_magenta_above_the_limit_fails(self):
        self.check_fails("magenta", image__magenta_share=first_open.MAGENTA_MAX * 2)

    def test_a_blown_out_image_fails(self):
        """30 % of the pixels clipped white answers no, none yes: made-up pixels through image_stats."""
        result = passing()
        pixels = image(*([(1, 1, 1)] * 3 + [(0.3, 0.3, 0.3)] * 7))
        result["image"].update(first_open.image_stats(pixels, 10, 1))
        self.assertEqual(result["image"]["clipped_share"], 0.3)
        verdict = first_open.verdict(result)
        self.assertFalse(verdict["exposed"])
        self.assertFalse(verdict["passed"])
        result["image"].update(first_open.image_stats(image(*([(0.3, 0.3, 0.3)] * 10)), 10, 1))
        self.assertTrue(first_open.verdict(result)["exposed"])

    def test_clipping_up_to_the_limit_passes(self):
        result = passing()
        result["image"]["clipped_share"] = first_open.CLIPPED_MAX
        self.assertTrue(first_open.verdict(result)["exposed"])
        self.check_fails("exposed", image__clipped_share=first_open.CLIPPED_MAX * 1.5)

    def test_a_dark_image_fails(self):
        self.check_fails("lit", image__mean_luminance=first_open.LIT_MEAN_MIN / 2)

    def test_light_from_emissive_materials_alone_fails(self):
        self.check_fails("lit", image__lights_off_mean_luminance=0.15)

    def test_no_lights_fails_lit(self):
        self.check_fails("lit", image__lights_off_mean_luminance=None)

    def test_an_open_quadrant_fails(self):
        self.check_fails("closed", rays__quadrants=[1.0, 1.0, 1.0, first_open.CLOSED_MIN - 0.01])

    def test_no_camera_fails_closed_and_scale(self):
        result = passing()
        result.update(scene_camera=False, rays=None, room_height_m=None)
        verdict = first_open.verdict(result)
        self.assertFalse(verdict["closed"])
        self.assertFalse(verdict["scale"])

    def test_a_room_out_of_range_fails(self):
        self.check_fails("scale", room_height_m=first_open.HEIGHT[1] + 0.1)
        self.check_fails("scale", room_height_m=first_open.HEIGHT[0] - 0.1)

    def test_an_unaccounted_light_fails(self):
        self.check_fails("report", accounting__lights=False)

    def test_no_image_fails_magenta_and_lit(self):
        result = passing()
        result["image"] = None
        verdict = first_open.verdict(result)
        self.assertFalse(verdict["magenta"])
        self.assertFalse(verdict["lit"])
        self.assertFalse(verdict["exposed"])


def report(**fields):
    """A stand-in for convert.report.Report with the fields accounting() reads."""
    rep = types.SimpleNamespace(nodes=10, objects_built=10, issues=[], material_issues=[], textures_missing=[], world="",
                                placeholders=collections.Counter(), particle_flow=collections.Counter(),
                                modifiers=collections.Counter(),
                                modifiers_applied=collections.Counter(), modifiers_converted=collections.Counter())
    for name, value in fields.items():
        setattr(rep, name, value)
    return rep


CENSUS = {"nodes": 10, "light_nodes": 3, "skylight_nodes": 0, "camera_nodes": 1,
          "light_classes": ["VRayLight", "Omni"], "camera_classes": ["Targetcamera"], "modifier_nodes_by_class": {"UVW Map": 2, "Edit Mesh": 1}}
MODIFIERS = dict(modifiers_applied=collections.Counter({"UVW Map": 1}),
                 modifiers=collections.Counter({"UVW Map": 1, "Edit Mesh": 1}))
TYPES = {"LIGHT": 3, "CAMERA": 1, "MESH": 6}
EARLIER = "light: %s not imported: an earlier file of this import gave the World (%s)"  # pipeline.py's words


class Accounting(unittest.TestCase):
    def checks(self, rep, census=CENSUS, kinds=TYPES, missing_files=0):
        return first_open.accounting(rep, census, kinds, missing_files)[0]

    def test_everything_accounted(self):
        self.assertTrue(all(self.checks(report(**MODIFIERS)).values()))

    def test_a_light_not_built_still_balances(self):
        rep = report(issues=[("lamp", "light: not built: mesh lights are not imported yet")], **MODIFIERS)
        checks, counters = first_open.accounting(rep, CENSUS, dict(TYPES, LIGHT=2), 0)
        self.assertTrue(checks["lights"])
        self.assertEqual(counters["lights_not_built"], 1)

    def test_a_light_placeholder_still_balances(self):
        rep = report(placeholders=collections.Counter({"Omni": 1}), **MODIFIERS)
        self.assertTrue(self.checks(rep, kinds=dict(TYPES, LIGHT=2))["lights"])

    def test_a_light_dropped_fails(self):
        self.assertFalse(self.checks(report(**MODIFIERS), kinds=dict(TYPES, LIGHT=2))["lights"])

    def test_a_mesh_light_is_counted_by_its_object(self):
        kinds = dict(TYPES, LIGHT=2)
        checks, counters = first_open.accounting(report(**MODIFIERS), CENSUS, kinds, 0, 1)
        self.assertTrue(checks["lights"])
        self.assertEqual((counters["mesh_lights"], counters["domes"]), (1, 0))
        self.assertFalse(first_open.accounting(report(**MODIFIERS), CENSUS, kinds, 0, 0)[0]["lights"])

    def test_a_dome_is_counted_where_the_report_names_it(self):
        with open(os.path.join(ROOT, "maxdrop", "pipeline.py"), encoding="utf-8") as f:
            text = f.read()
        self.assertIn('"%s"' % EARLIER, text)
        self.assertIn('("dome light" if s.dome else ', text)
        for reason in ("light: " + lights.DOME_OFF, "light: " + lights.SECOND_DOME % "Sky",
                       EARLIER % ("dome light", "a.max"),
                       "light: " + environment.NO_RAY % ("the dome light Sky", "the background color")):
            with self.subTest(reason):
                checks, counters = first_open.accounting(report(issues=[("Dome", reason)], **MODIFIERS), CENSUS,
                                                         dict(TYPES, LIGHT=2), 0)
                self.assertTrue(checks["lights"])
                self.assertEqual(counters["domes"], 1)

    def test_other_lines_name_no_dome(self):
        """A World that is not a dome's, and what the report says of a dome it counted already, or of its World."""
        dome = "the dome light Sky"
        for world, reason in (("the background color, in place of the dome light (kept)", "light: its shadows"),
                              ("", "light: " + environment.DROPPED % ("the background color", dome)),
                              ("", EARLIER % ("the background color", "a.max")),
                              ("", "light: the World is not built (ValueError: x): the scene keeps its World"),
                              ("", "light: " + lights.DOME_SHADOW)):
            with self.subTest(reason):
                rep = report(world=world, issues=[("Dome", reason)], **MODIFIERS)
                checks, counters = first_open.accounting(rep, CENSUS, dict(TYPES, LIGHT=2), 0)
                self.assertFalse(checks["lights"])
                self.assertEqual(counters["domes"], 0)

    def test_a_camera_dropped_fails(self):
        self.assertFalse(self.checks(report(**MODIFIERS), kinds=dict(TYPES, CAMERA=0))["cameras"])

    def test_a_modifier_class_in_no_counter_fails(self):
        rep = report(modifiers_applied=collections.Counter({"UVW Map": 2}))
        self.assertFalse(self.checks(rep)["modifiers"])

    def test_a_node_not_built_fails(self):
        self.assertFalse(self.checks(report(objects_built=9, **MODIFIERS))["nodes"])
        self.assertFalse(self.checks(report(**MODIFIERS), census=dict(CENSUS, nodes=11))["nodes"])

    def test_a_particle_flow_node_is_counted_not_built(self):
        flow = collections.Counter({"Event": 1, "Birth": 2})
        self.assertTrue(self.checks(report(objects_built=7, particle_flow=flow, **MODIFIERS))["nodes"])
        self.assertFalse(self.checks(report(objects_built=6, particle_flow=flow, **MODIFIERS))["nodes"])
        self.assertFalse(self.checks(report(objects_built=7, **MODIFIERS))["nodes"])
        self.assertFalse(self.checks(report(particle_flow=flow, **MODIFIERS))["nodes"])
        rep = report(nodes=7, objects_built=7, **MODIFIERS)  # left out of the nodes read too
        self.assertFalse(self.checks(rep)["nodes"])

    def test_textures_not_found_or_not_loaded_fail(self):
        self.assertFalse(self.checks(report(textures_missing=["a.jpg"], **MODIFIERS))["textures"])
        rep = report(material_issues=[("wood", "texture not loaded: a.jpg (no image data)")], **MODIFIERS)
        self.assertFalse(self.checks(rep)["textures"])
        self.assertFalse(self.checks(report(**MODIFIERS), missing_files=1)["textures"])


class MeshLights(unittest.TestCase):
    def test_objects_with_an_emitters_material(self):
        def ob(kind, *materials):
            return types.SimpleNamespace(type=kind, data=types.SimpleNamespace(materials=materials))
        objects = [ob('MESH', "lamp"), ob('MESH', "lamp"), ob('MESH', "wood"), ob('MESH', None), ob('MESH'),
                   types.SimpleNamespace(type='LIGHT', data=types.SimpleNamespace()),
                   types.SimpleNamespace(type='EMPTY', data=None)]
        self.assertEqual(first_open.mesh_lights(objects, ["lamp", "other"]), 2)
        self.assertEqual(first_open.mesh_lights(objects, []), 0)


class ReportCounts(unittest.TestCase):
    def test_the_counters_of_a_report(self):
        """The JSON report dict of a real convert.report.Report: its counters as dicts, the maps drawn with
        Blender's own pattern among them and in approximated, the issue kinds most frequent first."""
        rep = convert_report.Report("room.max")
        rep.wrappers.update({"Shell Material": 1})
        rep.maps_approximated.update({"Noise": 2})
        rep.particle_flow.update({"Event": 2})
        rep.issues = [("Box", "transform: not read"), ("Ball", "transform: not read"), ("Cone", "camera: dropped")]
        counts = first_open.report_counts(rep)
        self.assertEqual((counts["maps_approximated"], counts["wrappers_peeled"], counts["approximated"]),
                         ({"Noise": 2}, {"Shell Material": 1}, 3))
        self.assertEqual(counts["particle_flow"], {"Event": 2})
        self.assertEqual(counts["issue_kinds"], {"transform: not read": 2, "camera: dropped": 1})
        self.assertEqual(json.loads(json.dumps(counts)), counts)


@unittest.skipIf(numpy is None, "numpy is not installed: convert.scene.read needs it")
class FileCensus(unittest.TestCase):
    """The census reads the file again; on the fixtures it agrees with the scene description MaxDrop builds from."""

    def census(self, name):
        path = os.path.join(FIXTURES, name)
        return first_open.file_census(path, cfb, classids, reader_scene, chunks.ChunkError), \
            convert_scene.read(path)

    def test_lights(self):
        census, desc = self.census("lights_standard.max")
        self.assertEqual(census["nodes"], len(desc.nodes))
        self.assertGreater(census["light_nodes"], 0)
        built = sum(1 for n in desc.nodes if n.kind == convert_scene.LIGHT)
        not_built = sum(1 for _i, reason in desc.issues if reason.startswith("light: not built"))
        placed = sum(desc.placeholders.get(c, 0) for c in census["light_classes"])
        world = sum(1 for s in desc.world.sources() if s.node is not None)  # its Skylight
        self.assertEqual(census["light_nodes"], built + not_built + placed + world)

    def test_a_skylight_that_is_no_light_object_still_balances(self):
        """The one that lights the World, a second one, one that is off, one V-Ray ignores; another light dropped
        beside them does not."""
        for name, skies in (("lights_standard.max", 1), ("environment_sky.max", 3), ("environment_owner.max", 1)):
            with self.subTest(name):
                census, desc = self.census(name)
                built = sum(1 for n in desc.nodes if n.kind == convert_scene.LIGHT)
                rep = report(issues=desc.issues, placeholders=desc.placeholders)
                self.assertEqual(census["skylight_nodes"], skies)
                self.assertTrue(first_open.accounting(rep, census, {"LIGHT": built}, 0)[0]["lights"])
                self.assertFalse(first_open.accounting(rep, census, {"LIGHT": built - 1}, 0)[0]["lights"])

    def test_vray_domes_and_mesh_lights_balance(self):
        """Each fixture's lights add up, and no longer do with one of any kind dropped: a light object, a mesh
        light (or a cylinder CoronaLight), the dome that gave the World, or a light the report names."""
        for name, built, emitters, domes in (("vray_dome.max", 3, 1, 2), ("vray_mesh_light.max", 0, 3, 0),
                                             ("vray_lights.max", 11, 0, 1), ("environment_dome.max", 0, 0, 1),
                                             ("corona_lights.max", 17, 1, 0)):
            census, desc = self.census(name)
            world = convert_report.world_line(desc.world, "World") if desc.world is not None else ""
            self.assertEqual((sum(n.kind == convert_scene.LIGHT for n in desc.nodes),
                              sum(n.emitter is not None for n in desc.nodes)), (built, emitters), name)

            def lights_of(built=built, emitters=emitters, world=world, issues=desc.issues):
                rep = report(issues=issues, placeholders=desc.placeholders, world=world)
                checks, counters = first_open.accounting(rep, census, {"LIGHT": built}, 0, emitters)
                return checks["lights"], counters["domes"]
            named = [x for x in desc.issues if x[1].startswith(("light: not built", "light: a second dome"))]
            drops = [dict(issues=[y for y in desc.issues if y is not x]) for x in named]
            drops += [dict(built=built - 1)] if built else []
            drops += [dict(emitters=emitters - 1)] if emitters else []
            drops += [dict(world="")] if domes else []
            with self.subTest(name):
                self.assertEqual(lights_of(), (True, domes))
                self.assertTrue(drops)
            for drop in drops:
                with self.subTest(name, dropped=sorted(drop)):
                    self.assertFalse(lights_of(**drop)[0])

    def test_proxies(self):
        """The whole accounting of the fixtures with proxies, those with a mesh and the placeholders."""
        for name in ("proxies.max", "proxy_voxels.max"):
            census, _desc = self.census(name)
            path = os.path.join(FIXTURES, name)
            desc = convert_scene.read(path, files=textures.TextureIndex(path))
            rep = convert_report.gather(desc)
            checks, _counters = first_open.accounting(rep, census, {}, 0)
            self.assertEqual([k for k, held in checks.items() if not held], [], name)
            built = sum(1 for n in desc.nodes if n.class_name == "VRayProxy" and n.kind == convert_scene.MESH)
            self.assertEqual(built + rep.placeholders["VRayProxy"],
                             sum(1 for n in desc.nodes if n.class_name == "VRayProxy"), name)

    def test_particle_flow(self):
        """The whole accounting of the fixture with a Particle Flow: every node of the file, one object."""
        census, desc = self.census("particle_flow.max")
        rep = convert_report.gather(desc)
        checks, _counters = first_open.accounting(rep, census, {}, 0)
        self.assertEqual([k for k, held in checks.items() if not held], [])
        self.assertEqual((census["nodes"], rep.nodes, rep.objects_built), (14, 14, 1))

    def test_modifiers_of_a_particle_flow_node(self):
        """The modifier on a node not placed is in no counter of the report, so the census leaves it out; that of one
        placed for its child is in both. The flow's nodes are given a modifier in memory."""
        path = os.path.join(FIXTURES, "particle_flow.max")
        real_stack, real_children = reader_scene.Scene.object_stack, reader_scene.Scene.children
        for child in (False, True):
            def object_stack(sc, i):
                stack = real_stack(sc, i)
                entry = sc.entry(stack.base)
                return stack._replace(modifiers=(stack.base,)) if entry.name == "Particle View" else stack

            def children(sc, i=None, child=child):
                view = i is not None and sc.node(i).name == "FixtureView"
                return (i,) if child and view else real_children(sc, i)
            with mock.patch.object(reader_scene.Scene, "object_stack", object_stack), \
                    mock.patch.object(reader_scene.Scene, "children", children):
                census = first_open.file_census(path, cfb, classids, reader_scene, chunks.ChunkError)
            self.assertEqual((census["nodes"], census["modifier_nodes_by_class"]),
                             (14, {"Particle View": 1} if child else {}))

    def test_cameras(self):
        census, desc = self.census("cameras.max")
        self.assertGreater(census["camera_nodes"], 0)
        self.assertEqual(census["camera_nodes"], sum(1 for n in desc.nodes if n.kind == convert_scene.CAMERA))

    def test_modifiers(self):
        census, desc = self.census("stack_basic.max")
        expected = collections.Counter()
        for node in desc.nodes:
            expected.update(set(node.modifiers) | set(node.applied) | {m.class_name for m in node.converted})
        self.assertTrue(census["modifier_nodes_by_class"])
        self.assertEqual(census["modifier_nodes_by_class"], dict(expected))


class ImportedWorld(unittest.TestCase):
    LINE = types.SimpleNamespace(world="the background color, in place of World (kept)")
    NO_LINE = types.SimpleNamespace(world="")

    def test_a_new_world_with_its_line(self):
        self.assertEqual(first_open.imported_world("found", "made", [self.LINE]), "made")
        self.assertEqual(first_open.imported_world(None, "made", [self.LINE]), "made")
        self.assertEqual(first_open.imported_world("found", "made", [self.LINE, self.NO_LINE]), "made")

    def test_the_world_found_is_not_the_imports(self):
        self.assertIsNone(first_open.imported_world("found", "found", [self.NO_LINE]))
        self.assertIsNone(first_open.imported_world("found", "found", [self.LINE]))
        self.assertIsNone(first_open.imported_world(None, None, [self.NO_LINE]))

    def test_a_world_without_a_line_is_not_the_imports(self):
        self.assertIsNone(first_open.imported_world("found", "other", [self.NO_LINE]))


class RenderedWorlds(unittest.TestCase):
    """What each image is rendered under, on stand-ins for bpy's scene, World and lights."""

    def render(self, imported, light_count):
        """([(whether the scene has its World, that one's strength, the lights that show) per image], the image's
        statistics)."""
        strength = types.SimpleNamespace(default_value=2.0)
        world = types.SimpleNamespace(color=(1.0, 1.0, 1.0), node_tree=types.SimpleNamespace(
            nodes=[types.SimpleNamespace(type='BACKGROUND', inputs={"Strength": strength})]))
        lights = [types.SimpleNamespace(type='LIGHT', hide_render=False) for _k in range(light_count)]
        engines = types.SimpleNamespace(enum_items=[types.SimpleNamespace(identifier='BLENDER_EEVEE')])
        scene = types.SimpleNamespace(
            world=world, objects=lights, eevee=types.SimpleNamespace(),
            view_settings=types.SimpleNamespace(exposure=0.0),
            render=types.SimpleNamespace(bl_rna=types.SimpleNamespace(properties={"engine": engines}),
                                         resolution_x=640, resolution_y=480, image_settings=types.SimpleNamespace()))
        images = []

        def still(_bpy, scene, _png):
            images.append((scene.world is world, strength.default_value, sum(not ob.hide_render for ob in lights)))
            return {"mean_luminance": 0.1 * len(images)}
        with mock.patch.object(first_open, "_render_still", still):
            stats = first_open._render(None, scene, "x.png", 640, world if imported else None)
        self.assertIs(scene.world, world)
        self.assertFalse(any(ob.hide_render for ob in lights))
        return images, stats

    def test_an_imported_world_goes_with_the_lights(self):
        images, stats = self.render(True, 1)
        self.assertEqual(images, [(True, 2.0, 1), (False, 2.0, 0)])
        self.assertEqual(stats["lights_off_mean_luminance"], 0.2)

    def test_an_imported_world_alone_has_a_lights_off_image(self):
        images, stats = self.render(True, 0)
        self.assertEqual(images, [(True, 2.0, 0), (False, 2.0, 0)])
        self.assertEqual(stats["lights_off_mean_luminance"], 0.2)

    def test_a_world_found_is_dark(self):
        self.assertEqual(self.render(False, 1)[0], [(True, 0.0, 1), (True, 0.0, 0)])

    def test_nothing_imported_that_lights_has_no_lights_off_image(self):
        images, stats = self.render(False, 0)
        self.assertEqual(images, [(True, 0.0, 0)])
        self.assertIsNone(stats["lights_off_mean_luminance"])


class ReadLog(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.folder)

    def read(self, *lines):
        path = os.path.join(self.folder, "run.log")
        with open(path, "w", encoding="utf-8") as f:
            f.write("".join(line + "\n" for line in lines))
        return first_open.read_log(path)

    def test_traceback_found(self):
        self.assertTrue(self.read("MaxDrop: materials of x.max not converted:", "Traceback (most recent call last):",
                                  '  File "x.py", line 1', "ValueError: bad"))

    def test_clean_log(self):
        self.assertFalse(self.read("MaxDrop: Imported x.max: 3 objects, 2 meshes, nothing left out."))

    def test_missing_log(self):
        self.assertFalse(first_open.read_log(os.path.join(self.folder, "none.log")))


class SafeLabel(unittest.TestCase):
    def test_label_becomes_a_file_name(self):
        self.assertEqual(first_open.safe_label("scene A"), "scene-A")
        self.assertEqual(first_open.safe_label("a/b\\c:d"), "a-b-c-d")


if __name__ == "__main__":
    unittest.main()
