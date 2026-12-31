# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""convert.displace.wire(), without Blender: which displacement modifiers of a scene description become a DISPLACE, the
line each other one gets, the subdivision of many objects.

    python -I -m unittest discover tests
"""
import collections
import copy
import importlib
import os
import sys
import tempfile
import types
import unittest
from unittest import mock

_TESTS = "maxdrop_unit_tests"  # tests/unit as a package: its files share their support modules, alone or under discover
if _TESTS not in sys.modules:
    _tests = types.ModuleType(_TESTS)
    _tests.__path__ = [os.path.dirname(os.path.abspath(__file__))]
    sys.modules[_TESTS] = _tests
from maxdrop_unit_tests.convert_scene_support import (  # noqa: E402 (after the loader)
    _PKG, cfb, conv, numpy, patching, reader_scene, ROOT, textures,
)

assets = importlib.import_module(_PKG + ".reader.assets")
classids = importlib.import_module(_PKG + ".reader.classids")
convert_report = importlib.import_module(_PKG + ".convert.report")
displace = importlib.import_module(_PKG + ".convert.displace")
rules = importlib.import_module(_PKG + ".convert.modifiers")

METERS = 0.001
RENDERER = {"vray": classids.VRAY_RENDERER, "corona": classids.CORONA_RENDERER}
IMAGE = "fixture_heights.png"
# the reason of each node whose modifier counts and is not built
LEFT = {"FixtureDVObjectMtl": displace.MATERIAL_MAP, "FixtureDVNoMap": displace.NO_MAP,
        "FixtureDVVector": displace.VECTOR, "FixtureDVControl": displace.NOT_ONE_IMAGE,
        "FixtureDVChecker": displace.NOT_ONE_IMAGE, "FixtureDCObjectMtl": displace.MATERIAL_MAP,
        "FixtureDCObjectMtlNone": displace.MATERIAL_MAP, "FixtureDCNoMap": displace.NO_MAP,
        "FixtureDCControl": displace.NOT_ONE_IMAGE, "FixtureDCWelded": displace.NOT_ONE_IMAGE,
        "FixtureDCChecker": displace.NOT_ONE_IMAGE, "FixtureDCConstGrey": displace.NOT_ONE_IMAGE,
        "FixtureDCConstBlack": displace.NOT_ONE_IMAGE}
OFF = {"FixtureDVOff", "FixtureDCOffRender"}  # switched off for their renderer: listed, without a line
UNIFORM = {"FixtureDVZero", "FixtureDCEqual"}


def _path(name):
    return os.path.join(ROOT, "tests", "fixtures", name + ".max")


def _wired(name, beside=None, uvs=True, change=None, **options):
    """The description of fixture name with its displacement modifiers wired, and its image lookup; beside: the folder
    the image is looked up in, the fixtures' by default; change(desc): what is done to it before; options:
    describe's."""
    with cfb.CompoundFile(_path(name)) as cf:
        sc = reader_scene.Scene.from_file(cf)
        files = textures.TextureIndex(os.path.join(beside, "scene.max") if beside else _path(name))
        desc = conv.describe(sc, METERS, **options)
        if change is not None:
            change(desc)
        displace.wire(sc, desc, assets.AssetTable.from_file(cf), files.share(), RENDERER[name.split("_")[1]], uvs)
        del sc
    return desc, files


def _lines(desc):
    """{node name: its lines about a displacement modifier}."""
    names, out = {n.index: n.name for n in desc.nodes}, collections.defaultdict(list)
    for i, x in desc.issues:
        if "DisplacementMod" in x:
            out[names[i]].append(x)
    return out


@unittest.skipIf(numpy is None, "numpy not installed")
class Wire(unittest.TestCase):
    def test_each_node(self):
        """Converted to one DISPLACE, the last of its node, or one reason; one that does not count is only listed."""
        built = collections.Counter()
        for name in ("displacement_vray", "displacement_vray_dense", "displacement_corona",
                     "displacement_corona_dense"):
            with cfb.CompoundFile(_path(name)) as cf:
                raw = conv.describe(reader_scene.Scene.from_file(cf), METERS)
            held = {n.name: n.modifiers for n in raw.nodes if any("DisplacementMod" in m for m in n.modifiers)}
            desc, _files = _wired(name)
            lines = _lines(desc)
            for n in desc.nodes:
                with self.subTest(n.name):
                    kinds = [m.kind for m in n.converted]
                    if n.name not in held:
                        self.assertNotIn(rules.DISPLACE, kinds)
                        self.assertEqual(n.displacements, ())
                        continue
                    refused = [x for x in lines[n.name] if "is not applied" in x]
                    if n.name in OFF or n.name in LEFT:
                        self.assertNotIn(rules.DISPLACE, kinds)
                        self.assertEqual(n.modifiers, held[n.name])
                        self.assertEqual([x.split(": ", 2)[2] for x in refused],
                                         [LEFT[n.name]] if n.name in LEFT else [])
                        continue
                    built[name] += 1
                    self.assertEqual((kinds.count(rules.DISPLACE), kinds[-1], refused), (1, rules.DISPLACE, []))
                    self.assertEqual(n.modifiers, ())
                    md = n.converted[-1]
                    self.assertIn("DisplacementMod", md.class_name)
                    self.assertEqual(dict(md.settings)["direction"], "NORMAL")
                    if n.name in UNIFORM:
                        self.assertEqual((md.displace is None, dict(md.settings)["mid_level"]),
                                         (n.name == "FixtureDCEqual", 0.0))
                    else:
                        self.assertEqual((md.displace.image.name, md.displace.image.found is None), (IMAGE, False))
                        self.assertIn(md.displace.uv_layer, [x for x, _uv in desc.meshes[n.mesh].uv_layers])
            self.assertEqual(desc.textures_missing, [])
        self.assertEqual(dict(built), {"displacement_vray": 21, "displacement_vray_dense": 1,
                                       "displacement_corona": 11, "displacement_corona_dense": 1})

    def test_a_built_displacement_leaves_its_mesh_unflattened(self):
        """A mesh a DISPLACE reshapes has md.flatten_hard cleared, so build does not shade it flat and the modifier's
        result is unchanged (maxdrop-0nh.43). wire() runs after the walk that sets the flag, so it clears it itself; a
        mesh no converted modifier or Boolean reads stays flatten-eligible (the check is not vacuous)."""
        desc, _files = _wired("displacement_vray")
        displaced = [n for n in desc.nodes if any(m.kind == rules.DISPLACE for m in n.converted)]
        self.assertTrue(displaced, "no built DISPLACE in the fixture")
        for n in displaced:
            with self.subTest(n.name):
                self.assertTrue(all(not md.flatten_hard for md in conv.meshes_of(desc, n)))
        eligible = [n for n in desc.nodes if not n.converted and n.index not in desc.booleans
                    and n.mesh in desc.meshes and desc.meshes[n.mesh].flatten_hard]
        self.assertTrue(eligible, "no flatten-eligible mesh left: the check would be vacuous")

    def test_what_is_left_out_of_one_that_is_built(self):
        for name, notes in (("displacement_vray", {"FixtureDVWater": displace.WATER_NOTE,
                                                   "FixtureDVUneven": displace.UNEVEN_NOTE,
                                                   "FixtureDVRelTurbo": displace.BOX_NOTE}),
                            ("displacement_corona", {"FixtureDCWater": displace.WATER_NOTE})):
            desc, _files = _wired(name)
            got = {k: [x for x in v if "is not applied" not in x] for k, v in _lines(desc).items()}
            self.assertEqual({k: v for k, v in got.items() if v}, {
                k: [displace.NOTE % (("VRay" if name.endswith("vray") else "Corona") + "DisplacementMod", v)]
                for k, v in notes.items()})

    def test_one_above_a_boolean(self):
        """It is kept on the node, whose box is that of the operand the node carries: the note of a relative one."""
        facts = displace.Facts(0, "Mod", "VRayDisplacementMod", True, displace.OWN, None, 0.0, 1.0, None, None, None,
                               True, True, None, ())
        with patching.patch_all(conv.walk, "_displacements", return_value=(facts,)):
            desc = conv.read(_path("compounds_helpers"))
        nodes = {n.name: n for n in desc.nodes}
        built = nodes["FixtureBoolSubtract"]
        self.assertEqual([f.class_name for f in built.displacements], ["VRayDisplacementMod"])
        self.assertGreater(built.displacements[0].diagonal, 0.0)
        left = nodes["FixtureBoolNew"]
        self.assertEqual(left.displacements, ())
        self.assertIn((left.index, displace.NOT_APPLIED % ("VRayDisplacementMod", displace.NO_MESH)), desc.issues)

        def on_a_boolean(desc):
            desc.booleans[next(n.index for n in desc.nodes if n.name == "FixtureDVRel20")] = "stands on a Boolean"
        desc, _files = _wired("displacement_vray", change=on_a_boolean)
        self.assertEqual(_lines(desc)["FixtureDVRel20"],
                         [displace.NOTE % ("VRayDisplacementMod", displace.BOX_NOTE)])

    def test_the_operands_of_a_boolean_count(self):
        """What is displaced is Blender's result: the faces of every operand are subdivided with those of the mesh the
        node carries, and read the UV map."""
        def with_operand(faces, uvs=True):
            def change(desc):
                node = next(n for n in desc.nodes if n.name == "FixtureDVType1")
                own = desc.meshes[node.mesh]
                md = copy.copy(own)
                md.loop_vertices = numpy.tile(own.loop_vertices[:4], faces)
                md.loop_starts, md.loop_totals = numpy.arange(faces) * 4, numpy.full(faces, 4)
                md.uv_layers = own.uv_layers if uvs else []
                desc.booleans[node.index] = conv.BooleanDescription("UNION", own, md)
            return change

        def node_of(desc):
            return next(n for n in desc.nodes if n.name == "FixtureDVType1")
        desc, _files = _wired("displacement_vray", change=with_operand(20000))
        density = node_of(desc).converted[-1].displace.density
        corners = 80000 + len(desc.meshes[node_of(desc).mesh].loop_vertices)
        self.assertLessEqual(corners * 4 ** density.levels, displace.OBJECT_VIEWPORT)
        self.assertLessEqual(corners * 4 ** density.render_levels, displace.OBJECT_RENDER)
        self.assertGreater(density.render_levels, 0)
        desc, _files = _wired("displacement_vray", change=with_operand(1, uvs=False))
        self.assertEqual(node_of(desc).converted, ())
        self.assertEqual(_lines(desc)["FixtureDVType1"],
                         [displace.NOT_APPLIED % ("VRayDisplacementMod", displace.NO_UVS % 1)])

    def test_a_smoother_below_and_the_material_s_side(self):
        """The Displace comes after a TurboSmooth's Subdivision Surface; what the material's side needs stays on the
        node, built or not."""
        desc, _files = _wired("displacement_vray")
        nodes = {n.name: n for n in desc.nodes}
        self.assertEqual([m.kind for m in nodes["FixtureDVTurbo"].converted], [rules.SUBSURF, rules.DISPLACE])
        self.assertEqual({k: [f.role for f in nodes[k].displacements] for k in (
            "FixtureDVType1", "FixtureDVObjectMtl", "FixtureDVNoMap", "FixtureDVOff", "FixtureDVMtlPlane")}, {
                "FixtureDVType1": [displace.OWN], "FixtureDVObjectMtl": [displace.MATERIAL],
                "FixtureDVNoMap": [displace.MAPLESS], "FixtureDVOff": [], "FixtureDVMtlPlane": []})
        self.assertAlmostEqual(nodes["FixtureDVRel20"].displacements[0].diagonal, 20.0 * 3 ** 0.5, places=3)

    def test_a_scene_with_the_gamma_off(self):
        """How the renderers read a map then was not measured: a note on each that reads one."""
        off = mock.Mock(wraps=None, linear=False, color=lambda c, *_a: c)
        with mock.patch.object(importlib.import_module(_PKG + ".convert.colors"), "of_scene", return_value=off):
            desc, _files = _wired("displacement_corona")
        noted = {k for k, v in _lines(desc).items() if any(x.endswith(displace.GAMMA_NOTE) for x in v)}
        self.assertEqual(noted, {n.name for n in desc.nodes if n.converted and n.converted[-1].kind == rules.DISPLACE}
                         - UNIFORM)

    def test_a_mesh_light_keeps_none(self):
        """build.emitters pairs the modifiers of a mesh light's object with its converted ones, one for one: a
        displacement modifier there is a line, and leaves nothing for wire."""
        facts = displace.Facts(0, "Mod", "VRayDisplacementMod", True, displace.OWN, None, 0.0, 1.0, None, None, None,
                               False, True, None, ())
        with patching.patch_all(conv.walk, "_displacements", return_value=(facts,)):
            desc = conv.read(_path("vray_mesh_light"))
        lights = [n for n in desc.nodes if n.emitter is not None]
        self.assertTrue(lights)
        for n in lights:
            self.assertEqual(n.displacements, ())
            self.assertIn((n.index, displace.NOT_APPLIED % ("VRayDisplacementMod", displace.ON_LIGHT)), desc.issues)

    def test_one_off_in_renders_under_a_mesh_light(self):
        """V-Ray displaces by it all the same, so the emitter's lines name it; its shape's Extrude is the lowest modifier
        that renders."""
        emitters = importlib.import_module(_PKG + ".convert.scene.emitters")
        off = types.SimpleNamespace(superclass=displace.VRAY[0], class_id=displace.VRAY[1], enabled=True, renders=False)
        other = types.SimpleNamespace(superclass=displace.VRAY[0], class_id=(1, 1), enabled=True, renders=True)
        stacks = mock.Mock()
        stacks.object_stack.return_value.modifiers = (off, other)
        self.assertEqual(emitters._active(stacks, 0), [other])
        self.assertEqual(emitters._active(stacks, 0, displaced=True), [off, other])

    def test_no_image_and_no_uv_map(self):
        with tempfile.TemporaryDirectory() as folder:
            desc, files = _wired("displacement_corona", beside=folder)
        textured = 10
        lines = [x for v in _lines(desc).values() for x in v]
        self.assertEqual(sum(x.endswith(displace.NOT_FOUND % IMAGE) for x in lines), textured)
        self.assertEqual((desc.textures_missing, files.report.missing), ([IMAGE], []))  # the share's alone
        rep = convert_report.gather(desc, source="scene.max", objects_built=0, meshes_built=0)
        self.assertEqual(rep.textures_missing, [IMAGE])
        self.assertEqual([n.name for n in desc.nodes if n.converted and n.converted[-1].kind == rules.DISPLACE],
                         ["FixtureDCEqual"])
        desc, _files = _wired("displacement_corona", uvs=False)
        lines = [x for v in _lines(desc).values() for x in v]
        self.assertEqual(sum(x.endswith(displace.NO_UVS % 1) for x in lines), textured)

        def bare(d):
            for md in d.meshes.values():
                md.uv_layers = []
        desc, _files = _wired("displacement_corona", change=bare)
        lines = [x for v in _lines(desc).values() for x in v]
        self.assertEqual(sum(x.endswith(displace.NO_UVS % 1) for x in lines), textured)

    def test_the_option_that_ignores_modifiers(self):
        desc, _files = _wired("displacement_vray", convert_modifiers=False)
        self.assertEqual((_lines(desc), [n for n in desc.nodes if n.converted or n.displacements]), ({}, []))

    def test_an_error_leaves_the_description_alone(self):
        def names(d):
            return [(n.name, n.converted, n.modifiers) for n in d.nodes]
        seen = []
        with mock.patch.object(displace, "spread", side_effect=RuntimeError("a bug")):
            with self.assertRaises(RuntimeError):
                _wired("displacement_vray", change=lambda d: seen.append((d, names(d), list(d.issues))))
        (desc, before, issues), = seen
        self.assertEqual((names(desc), desc.issues), (before, issues))

    def test_two_thousand_coarse_objects(self):
        """They keep both totals of a scene, with the one line that says so."""
        def many(d):
            node = next(n for n in d.nodes if n.name == "FixtureDVType1")
            d.nodes = [copy.copy(node) for _ in range(2000)]
        desc, _files = _wired("displacement_vray", change=many)
        corners = len(desc.meshes[desc.nodes[0].mesh].loop_vertices)
        dense = [n.converted[-1].displace.density for n in desc.nodes]
        for key, limit in (("levels", displace.SCENE_VIEWPORT), ("render_levels", displace.SCENE_RENDER)):
            total = sum(corners * 4 ** getattr(x, key) for x in dense)
            self.assertLessEqual(total, limit)
            self.assertGreater(total, limit // 8, key)  # and no fewer levels than that takes
        self.assertEqual([x for _i, x in desc.issues if x.startswith("displacement: ")],
                         [displace.LOWERED % (2000, 2000, displace.SCENE_VIEWPORT, displace.SCENE_RENDER)])


if __name__ == "__main__":
    unittest.main()
