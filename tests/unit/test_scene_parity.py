# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The reader against 3ds Max's oracle (tests/fixtures/<name>.oracle.json, docs/ORACLE.md) outside the material graph,
on every committed fixture: every parameter of every light's and camera's blocks, the environment, the exposure
control, the renderer's environment, exposure and displacement parameters and Corona's tone-mapping operators; and the
factors V-Ray renders under its exposure control (exposure_vray.measured.jsonl) against their rule. No Blender.

    python -I -m unittest discover tests
"""
import glob
import json
import math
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
    _cid, _key, _oracle, assets, cfb, classids, controllers, environment, EXPOSURE_CONTROL_SLOT, graph_roots, materials,
    own_blocks, Parity, ROOT, scene, tone_operators,
)

FIXTURES = sorted(glob.glob(os.path.join(ROOT, "tests", "fixtures", "*.max")))
USE_MAP = 0x0120  # RenderEnvironment's Use Map
SC_EXPOSURE_CONTROL = 0x1180
# RenderEnvironment's empty chunks: there when the exposure control's switch is off (its block's own copy is transient)
SWITCHED_OFF = {"active": 0x4000, "processBG": 0x4001}
ENVIRONMENT = {"ambient": 6, "background": 7, "tint": 8, "level": 9}  # RenderEnvironment's references
_PHOTOMETRIC = (classids.FREE_POINT_LIGHT, classids.FREE_LINE_LIGHT, classids.FREE_RECTANGLE_LIGHT,
                classids.FREE_DISC_LIGHT, classids.FREE_SPHERE_LIGHT, classids.FREE_CYLINDER_LIGHT,
                classids.TARGET_POINT_LIGHT, classids.TARGET_LINE_LIGHT, classids.TARGET_RECTANGLE_LIGHT,
                classids.TARGET_DISC_LIGHT, classids.TARGET_SPHERE_LIGHT, classids.TARGET_CYLINDER_LIGHT)
# (superclass, class, block, parameter): the number the file holds, None for none, and why 3ds Max answers another
KNOWN = {(classids.SC_CAMERA, tuple(classids.PHYSICAL_CAMERA), 0, 20): (
    73.18239, "fov: a thin lens focused at the target; CamPhysShift saved the one of its stored target distance "
              "(2376.92), 3ds Max answers the one of its target node (2922.33 away: 73.2867)")}
for _class in _PHOTOMETRIC:
    KNOWN[classids.SC_LIGHT, tuple(_class), 0, 4] = (
        None, "rgb: 3ds Max answers white, also for a light with a temperature")
    for _pid, _name in ((14, "sphere_light_radius"), (15, "cylinder_light_radius"), (16, "cylinder_light_length")):
        KNOWN[classids.SC_LIGHT, tuple(_class), 4, _pid] = (None, _name + ": 3ds Max answers 0 (sizes: 11 to 13)")
# (compared, skipped, not stored) per fixture and class ("renderer": whichever it has): exact, so that a parameter that is no longer compared shows.
# Skipped: nodes (null in the oracle), stale transient values and KNOWN's. Not stored: transient and removed
# parameters, KNOWN's.
COUNTS = {
    "cameras": {"Freecamera": (27, 0, 0), "Targetcamera": (18, 0, 0), "Physical": (167, 1, 0),
                "VRayPhysicalCamera": (183, 0, 0)},
    "controllers": {"Targetcamera": (9, 0, 0)},
    "corona_lights": {"CoronaLight": (510, 0, 0), "CoronaSun": (23, 0, 5), "renderer": (39, 0, 0),
                      "operators": (24, 0, 0)},
    "environment": {"renderer": (37, 0, 0)},
    "environment_owner": {"Skylight": (12, 0, 0), "renderer": (37, 0, 0)},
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
    "environment_vray_color": {"renderer": (37, 0, 0)},
    "environment_vray_map": {"renderer": (37, 0, 0)},
    "environment_dome": {"VRayLight": (64, 3, 0), "renderer": (37, 0, 0)},
    "daylight_vray": {"VRaySun": (30, 0, 0), "renderer": (37, 0, 0)},
    "sun_lists": {"VRaySun": (240, 0, 0)},
    "corona_environment": {"CoronaLight": (30, 0, 0), "CoronaSun": (23, 0, 5), "renderer": (39, 0, 0),
                           "operators": (32, 0, 0)},
    # skipped: active, processBG, use_physical_camera_controls and the two white balance previews (transient)
    "exposure_control": {"Physical": (112, 0, 0), "exposure_control": (18, 5, 0), "renderer": (37, 0, 0)},
    "displacement_vray": {"renderer": (37, 0, 0)},
    "displacement_vray_dense": {"renderer": (37, 0, 0)},
    "proxy_voxels": {"renderer": (37, 0, 0)},
    "corona_proxy": {"renderer": (39, 0, 0), "operators": (24, 0, 0)},
    "displacement_corona": {"renderer": (39, 0, 0), "operators": (24, 0, 0)},
    "displacement_corona_dense": {"renderer": (39, 0, 0), "operators": (24, 0, 0)},
    # skipped: the camera picked in the control (VRayExposureControl below), its active and processBG (transient)
    "exposure_vray": {"Freecamera": (9, 0, 0), "Physical": (56, 0, 0), "VRayPhysicalCamera": (122, 0, 0),
                      "Omnilight": (24, 0, 0), "exposure_control": (10, 3, 0), "renderer": (37, 0, 0)},
    "vray_utility_maps": {"renderer": (37, 0, 0)},
    "realworld_maps": {"renderer": (37, 0, 0)},
    "environment_wrapped": {"renderer": (37, 0, 0)},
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

        def compare(name, oracle_blocks, i, where, **left_out):
            parity = Parity(self, graph, entries, by_key, s, files, KNOWN)
            blocks, legacy = own_blocks(s, i)
            if "partial" not in left_out:
                self.assertEqual(sorted([*blocks, *legacy]), [b["ref"] for b in oracle_blocks], where)
            parity.blocks(oracle_blocks, blocks, legacy, i, where, **left_out)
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
        control, theirs = refs.get(EXPOSURE_CONTROL_SLOT), oracle["environment"]["exposure_control"]
        self.assertEqual(control is not None, theirs is not None, "exposure control")
        if theirs is not None:
            self.assertEqual((s.entry(control).superclass, tuple(s.entry(control).class_id)),
                             (SC_EXPOSURE_CONTROL, _cid(theirs["class_id"])))
            compare("exposure_control", theirs["blocks"], control, "exposure control", text=False)
            answers = {p["name"]: p["value"] for b in theirs["blocks"] for p in b["params"]}
            for name, chunk in SWITCHED_OFF.items():
                self.assertEqual(s.chunk(env).first(chunk) is None, bool(answers[name]), name)
        self.assertEqual(tuple(s.entry(refs[0]).class_id), _cid(oracle["renderer"]["class_id"]))
        if oracle["renderer"]["blocks"]:
            compare("renderer", oracle["renderer"]["blocks"], refs[0], "renderer", partial=True)
        operators = tone_operators(s, refs[0])
        self.assertEqual([tuple(s.entry(i).class_id) for i in operators],
                         [_cid(o["class_id"]) for o in oracle["renderer"]["operators"]])
        for i, o in zip(operators, oracle["renderer"]["operators"]):
            compare("operators", o["blocks"], i, "operator %s" % o["class_id"], text=False)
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


class VRayExposureControl(unittest.TestCase):
    """exposure_vray: the camera picked in V-Ray's exposure control, which the oracle does not name, and the factors
    V-Ray 5.2 rendered (exposure_vray.measured.jsonl, tools/fixtures/exposure_vray.ms) against the rule of
    docs/FORMAT.md, "Exposure control, measured"."""
    TOLERANCE = 1e-4  # relative: the picked camera's white balance moves a channel by 4e-4

    @classmethod
    def setUpClass(cls):
        path = os.path.join(ROOT, "tests", "fixtures", "exposure_vray.max")
        with cfb.CompoundFile(path) as cf:
            s = scene.Scene.from_file(cf)
            control = own_blocks(s, s.refs(environment(s))[EXPOSURE_CONTROL_SLOT])[0][0]
            cls.picked = s.node(control.param(51).values[0].index).name
        oracle = _oracle(path)

        def params(blocks):
            return {p["id"]: p["value"] for p in blocks[0]["params"]}

        cls.control = params(oracle["environment"]["exposure_control"]["blocks"])
        cls.camera = params(next(n for n in oracle["nodes"] if n["name"] == cls.picked)["camera"]["blocks"])
        with open(path[:-len(".max")] + ".measured.jsonl", encoding="ascii") as f:
            cls.records = [json.loads(line) for line in f]

    def test_the_picked_camera(self):
        self.assertEqual((self.control[50], self.picked), (105, "FixtureVEPicked"))

    def test_the_measured_factors(self):
        control, camera = self.control, self.camera

        def physical(iso, speed, f_number):
            return 12.5 / math.pi * iso / speed / f_number ** 2

        lens = (1.0 - camera[1] / camera[5]) ** 2  # focal length, target distance: millimeters, as the scene's unit
        want = {105: (physical(camera[16], camera[12], camera[2]) * lens, camera[19]),  # the camera's white balance
                106: (0.093897 * 2.0 ** -control[52], control[54]),
                107: (physical(control[3], control[1], control[2]), control[54])}
        self.assertEqual([(r["mode"], r["camera"]) for r in self.records], [(m, "FixtureVEFree") for m in want])
        for record in self.records:
            factor, balance = want[record["mode"]]
            mean = sum(1.0 / b for b in balance) / 3.0
            for got, expected in zip([record["factor"], *record["channels"]],
                                     [factor, *(factor / b / mean for b in balance)]):
                self.assertAlmostEqual(got / expected, 1.0, delta=self.TOLERANCE, msg=str(record))


if __name__ == "__main__":
    unittest.main()
