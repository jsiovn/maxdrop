# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The reader against 3ds Max's oracle (tests/fixtures/<name>.oracle.json, docs/ORACLE.md) outside the material graph,
on every committed fixture: every parameter of every light's and camera's blocks, the environment, the renderer's
environment and exposure parameters and Corona's tone-mapping operators. No Blender.

    python -I -m unittest discover tests
"""
import glob
import os
import sys
import types
import unittest

_TESTS = "maxdrop_unit_tests"  # tests/unit as a package: its files share their support modules, alone or under discover
if _TESTS not in sys.modules:
    _tests = types.ModuleType(_TESTS)
    _tests.__path__ = [os.path.dirname(os.path.abspath(__file__))]
    sys.modules[_TESTS] = _tests
from maxdrop_unit_tests.parity_support import (  # noqa: E402 (after the loader)
    _cid, _key, _oracle, assets, cfb, classids, controllers, environment, graph_roots, materials, own_blocks, Parity,
    pblock, ROOT, scene,
)

FIXTURES = sorted(glob.glob(os.path.join(ROOT, "tests", "fixtures", "*.max")))
USE_MAP = 0x0120  # RenderEnvironment's Use Map
ENVIRONMENT = {"ambient": 6, "background": 7, "tint": 8, "level": 9}  # RenderEnvironment's references
PIPELINE, NEXT_OPERATOR = 390, 10001  # Corona's renderer: the last tone operator; an operator: the one before it
_PHOTOMETRIC = (classids.FREE_POINT_LIGHT, classids.FREE_LINE_LIGHT, classids.FREE_RECTANGLE_LIGHT,
                classids.FREE_DISC_LIGHT, classids.FREE_SPHERE_LIGHT, classids.FREE_CYLINDER_LIGHT,
                classids.TARGET_POINT_LIGHT, classids.TARGET_LINE_LIGHT, classids.TARGET_RECTANGLE_LIGHT,
                classids.TARGET_DISC_LIGHT, classids.TARGET_SPHERE_LIGHT, classids.TARGET_CYLINDER_LIGHT)
# (class, block, parameter): why 3ds Max answers something else than the file holds
KNOWN = {(tuple(classids.PHYSICAL_CAMERA), 0, 20): "fov: with Specify FOV off 3ds Max computes it again when it "
                                                   "loads the file (CamPhysShift: 73.182 saved, 73.287 loaded)"}
for _class in _PHOTOMETRIC:
    KNOWN[tuple(_class), 0, 4] = "rgb: not in the file; 3ds Max answers white, also for a light with a temperature"
    for _pid, _name in ((14, "sphere_light_radius"), (15, "cylinder_light_radius"), (16, "cylinder_light_length")):
        KNOWN[tuple(_class), 4, _pid] = _name + ": not in the file; 3ds Max answers 0 (the sizes are 11 to 13)"
# (compared, skipped, not stored) per fixture and class: exact, so that a parameter that is no longer compared shows.
# Skipped: nodes (null in the oracle), stale transient values and KNOWN's. Not stored: transient and removed
# parameters, KNOWN's.
COUNTS = {
    "cameras": {"Freecamera": (27, 0, 0), "Targetcamera": (18, 0, 0), "Physical": (167, 1, 0),
                "VRayPhysicalCamera": (183, 0, 0)},
    "controllers": {"Targetcamera": (9, 0, 0)},
    "corona_lights": {"CoronaLight": (510, 0, 0), "CoronaSun": (23, 0, 5), "Corona": (39, 0, 0),
                      "operators": (24, 0, 0)},
    "environment": {"V_Ray_5__update_2_1": (28, 0, 0)},
    "environment_owner": {"Skylight": (12, 0, 0), "V_Ray_5__update_2_1": (28, 0, 0)},
    "environment_sky": {"VRaySun": (30, 0, 0), "Skylight": (36, 0, 0)},
    "exposure": {"VRayPhysicalCamera": (305, 0, 0), "Physical": (56, 0, 0)},
    "lights_photometric": {"Free_Light": (192, 12, 16), "Free_Area": (48, 3, 4), "Free_Disc": (48, 3, 4),
                           "Free_Linear": (48, 3, 4), "Free_Sphere": (48, 3, 4), "Free_Cylinder": (48, 3, 4),
                           "Target_Disc": (48, 3, 4), "VRayIES": (80, 4, 0), "Target_Light": (48, 3, 4),
                           "Target_Linear": (48, 3, 4), "Target_Area": (48, 3, 4), "Target_Sphere": (48, 3, 4),
                           "Target_Cylinder": (48, 3, 4)},
    "lights_standard": {"Omnilight": (168, 0, 0), "freeSpot": (56, 0, 0), "targetSpot": (27, 0, 0),
                        "TargetDirectionallight": (27, 0, 0), "Directionallight": (28, 0, 0), "Skylight": (12, 0, 0),
                        "VRaySun": (30, 0, 0)},
    "lookat": {"Targetcamera": (36, 0, 0), "targetSpot": (27, 0, 0)},
    "vray_dome": {"VRayLight": (384, 18, 0)},
    "vray_lights": {"VRayLight": (832, 39, 0)},
    "vray_mesh_light": {"VRayLight": (256, 12, 0)},
}


class SceneParity(unittest.TestCase):
    def fixture(self, path, cf):
        """{class name: (compared, skipped, not stored)} of one fixture, every value equal to the oracle's."""
        oracle, s = _oracle(path), scene.Scene.from_file(cf)
        graph = materials.MaterialGraph(s)
        entries = oracle["material_graph"]
        by_key = {(tuple(graph.get(i).class_id), graph.get(i).name): i for i in graph.walk(graph_roots(s, oracle))}
        files = assets.AssetTable.from_file(cf)
        counts = {}

        def compare(name, oracle_blocks, i, where, partial=False):
            parity = Parity(self, graph, entries, by_key, s, files, KNOWN)
            blocks, legacy = own_blocks(s, i)
            if not partial:
                self.assertEqual(sorted([*blocks, *legacy]), [b["ref"] for b in oracle_blocks], where)
            parity.blocks(oracle_blocks, blocks, legacy, i, where, partial)
            self.used |= parity.used
            counts[name] = tuple(a + b for a, b in zip(counts.get(name, (0, 0, 0)), parity.counts()))

        nodes = list(s.walk())
        self.assertEqual(len(nodes), len(oracle["nodes"]))
        for i, n in zip(nodes, oracle["nodes"]):
            self.assertEqual(s.node(i).name, n["name"])
            for kind, superclass in (("light", classids.SC_LIGHT), ("camera", classids.SC_CAMERA)):
                obj = s.node(i).object
                entry = s.entry(obj)
                self.assertEqual(n[kind] is not None, entry is not None and entry.superclass == superclass, n["name"])
                if n[kind] is not None:
                    self.assertEqual(tuple(entry.class_id), _cid(n["base_class_id"]), n["name"])
                    compare(n["base_class_name"], n[kind]["blocks"], obj, n["name"])

        env = environment(s)
        refs = s.refs(env)
        self.check_environment(s, env, oracle["environment"], entries, by_key)
        self.assertEqual(tuple(s.entry(refs[0]).class_id), _cid(oracle["renderer"]["class_id"]))
        if oracle["renderer"]["blocks"]:
            compare(oracle["renderer"]["class_name"], oracle["renderer"]["blocks"], refs[0], "renderer", partial=True)
        operators = self.operators(s, refs[0]) if oracle["renderer"]["operators"] else []
        self.assertEqual([tuple(s.entry(i).class_id) for i in operators],
                         [_cid(o["class_id"]) for o in oracle["renderer"]["operators"]])
        for i, o in zip(operators, oracle["renderer"]["operators"]):
            compare("operators", o["blocks"], i, "operator %s" % o["class_id"])
        return counts

    def check_environment(self, s, env, theirs, entries, by_key):
        """The RenderEnvironment's colors and level at frame 0, Use Map and the map."""
        refs = s.refs(env)
        for name, slot in ENVIRONMENT.items():
            value, issues = controllers.parameter_value(s, refs[slot])
            self.assertEqual(issues, [], name)
            ours, want = (value, theirs[name]) if isinstance(value, tuple) else ((value,), (theirs[name],))
            self.assertEqual(len(ours), len(want), name)
            for a, b in zip(ours, want):
                self.assertAlmostEqual(a, b, delta=1e-5 * max(1.0, abs(b)), msg=name)
        self.assertEqual(s.chunk(env).first(USE_MAP).unpack("<I")[0], int(theirs["use_map"]))
        self.assertEqual(refs.get(5), None if theirs["map"] is None else by_key[_key(entries[theirs["map"]])])
        self.assertIsNone(theirs["exposure_control"], "a fixture with an exposure control: compare its blocks here")

    def operators(self, s, renderer):
        """The object indices of Corona's tone operators, from the renderer's pipeline parameter on."""
        out, i, pid = [], renderer, PIPELINE
        while True:
            ref = next(b.get(pid) for b in own_blocks(s, i)[0].values() if pid in b)
            if ref == pblock.Reference(None):
                return out
            self.assertNotIn(ref.index, out)
            out.append(ref.index)
            i, pid = ref.index, NEXT_OPERATOR

    def test_every_fixture(self):
        self.assertTrue(FIXTURES)
        found, self.used = {}, set()
        for path in FIXTURES:
            name = os.path.basename(path)[:-len(".max")]
            with self.subTest(name), cfb.CompoundFile(path) as cf:
                counts = self.fixture(path, cf)
                if counts:
                    found[name] = counts
        for name in sorted(set(found) | set(COUNTS)):
            with self.subTest(name):
                self.assertEqual(found.get(name), COUNTS.get(name))
        self.assertEqual(self.used, set(KNOWN), "a KNOWN entry no fixture shows")
        self.assertTrue(all(c[0] > 0 for counts in found.values() for c in counts.values()), found)


if __name__ == "__main__":
    unittest.main()
