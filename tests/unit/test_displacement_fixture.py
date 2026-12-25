# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The VRayDisplacementMods of displacement_vray and displacement_vray_dense as maxdrop/reader reads them, against
<name>.params.jsonl, which tools/fixtures/displacement_vray.ms writes from 3ds Max (the oracle holds no parameter of a
modifier): every parameter, the map by its name and class, and the owner's reference slot it sits at. The evaluated
meshes of displacement_vray.eval.jsonl say where 3ds Max's stack stands below the displacement.

    python -I -m unittest discover tests
"""
import importlib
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
    _cid, _oracle, _PKG, cfb, classids, materials, pblock, ROOT, scene,
)

modifiers = importlib.import_module(_PKG + ".reader.modifiers")
owner_slots = importlib.import_module(_PKG + ".reader.owner_slots")

# fixture -> how many nodes have a VRayDisplacementMod
FIXTURES = {"displacement_vray": 27, "displacement_vray_dense": 1}
DISPLACEMENT = classids.SC_OSMODIFIER, classids.VRAY_DISPLACEMENT_MOD
TEXMAP_PARAM = 2
MAP_CLASSES = {"Bitmaptexture": classids.BITMAP_TEX, "Checker": classids.CHECKER, "VRayColor": classids.VRAY_COLOR}


def _path(name):
    return os.path.join(ROOT, "tests", "fixtures", name)


def _params(name):
    with open(_path(name + ".params.jsonl"), encoding="ascii") as f:
        return [json.loads(line) for line in f]


class DisplacementParameters(unittest.TestCase):
    def test_every_parameter(self):
        for name, count in FIXTURES.items():
            records = _params(name)
            self.assertEqual(len(records), count)
            with cfb.CompoundFile(_path(name + ".max")) as cf:
                s = scene.Scene.from_file(cf)
                reader, graph = modifiers.Modifiers(s), materials.MaterialGraph(s)
                nodes = {n.name: n for n in s.nodes()}
                for record in records:
                    with self.subTest(record["name"]):
                        (m,) = [m for m in reader.stack(nodes[record["name"]]).modifiers
                                if (m.superclass, m.class_id) == DISPLACEMENT]
                        self.assertEqual((m.name, list(m.blocks)), (record["class"], [0]))
                        block = m.blocks[0]
                        self.assertEqual(block.issues, ())
                        self.assertEqual({p.id for p in block}, {p[0] for p in record["params"]})
                        for pid, label, ptype, want in record["params"]:
                            got, where = block.get(pid), "%d %s" % (pid, label)
                            self.assertEqual(block.param(pid).base_type, ptype, where)
                            if pid == TEXMAP_PARAM:
                                self._same_map(graph, got, want, record["map_class"])
                            elif isinstance(want, float):
                                self.assertTrue(math.isclose(got, want, rel_tol=1e-6), where)
                            else:
                                self.assertEqual(got or "" if want == "" else got, want, where)
                del cf

    def _same_map(self, graph, got, want, class_name):
        if want is None:
            self.assertEqual((got, class_name), (pblock.Reference(None), None))
            return
        held = graph.get(got.index)
        self.assertEqual((held.name, tuple(held.class_id)), (want, tuple(MAP_CLASSES[class_name])))

    def test_the_map_is_the_owners_slot(self):
        """The map is what the modifier holds at the slot owner_slots.py names, for a file of the 3ds Max 2012 format,
        which has no 0x0013 (tests/unit/test_pblock.py reads every block of the fixtures without theirs)."""
        slot = owner_slots.slots(DISPLACEMENT, 0)[TEXMAP_PARAM]
        for name in FIXTURES:
            with cfb.CompoundFile(_path(name + ".max")) as cf:
                s = scene.Scene.from_file(cf)
                reader = modifiers.Modifiers(s)
                for n in s.nodes():
                    for m in reader.stack(n).modifiers:
                        if (m.superclass, m.class_id) == DISPLACEMENT:
                            self.assertEqual(m.blocks[0].get(TEXMAP_PARAM), pblock.Reference(m.refs.get(slot)), n.name)
                del cf

    def test_the_cases(self):
        """The nodes differ from FixtureDVType1 (3D, amount 4) in the parameters their names say, no others."""
        records = {r["name"]: {p[1]: p[3] for p in r["params"] if p[1] != "texmap"} for r in _params("displacement_vray")}
        base = records["FixtureDVType1"]
        self.assertEqual((base["type"], base["amount"], base["relativeToBBox"]), (1, 4, 0))
        want = {"Control": {"amount": 5}, "Type2": {"type": 2}, "Type0": {"type": 0}, "Shift": {"shift": 1.5},
                "Range": {"texmap_min": 0.25, "texmap_max": 0.75}, "Type0Shift": {"type": 0, "shift": 1.5},
                "Type0Range": {"type": 0, "texmap_min": 0.25, "texmap_max": 0.75},
                "Type0Channel": {"type": 0, "texmapChannel": 2},
                "ObjectMtl": {"useObjectMtl": 1}, "NoMap": {}, "OffRender": {}, "Off": {}, "Turbo": {}, "FFD": {},
                "Uneven": {}, "Zero": {"amount": 0, "shift": 2}, "Checker": {},
                "Water": {"waterLevelOn": 1, "waterLevelValue": 1.5}, "Vector": {"vectorDisplacement": 1}}
        for name in ("Rel10", "Rel20", "RelTurned", "RelScaled", "RelTurbo", "SharedA", "SharedB"):
            want[name] = {"amount": 2, "relativeToBBox": 1}
        want["Type1"] = {}
        self.assertEqual({"FixtureDV" + name for name in want}, set(records))
        for name, changed in want.items():
            got = records["FixtureDV" + name]
            self.assertEqual({k: v for k, v in got.items() if v != base[k]}, changed, name)


class EvaluatedMeshes(unittest.TestCase):
    def test_the_stack_goes_on_above_the_displacement(self):
        """snapshotAsMesh of the nodes with a modifier above it, in object space: the FFD raised the top by 3, the
        TurboSmooth (one iteration) made 48 faces of 12, and nothing is displaced: V-Ray does that as it renders."""
        with open(_path("displacement_vray.eval.jsonl"), encoding="ascii") as f:
            meshes = {r["name"]: r["eval"] for r in map(json.loads, f)}
        self.assertEqual(sorted(meshes), ["FixtureDVFFD", "FixtureDVRelTurbo", "FixtureDVTurbo"])
        for name, (faces, verts, top) in {"FixtureDVFFD": (12, 8, 13.0), "FixtureDVRelTurbo": (48, 26, 10.0),
                                          "FixtureDVTurbo": (48, 26, 10.0)}.items():
            mesh = meshes[name]
            self.assertEqual((len(mesh["faces"]), len(mesh["verts"])), (faces, verts), name)
            self.assertAlmostEqual(max(v[2] for v in mesh["verts"]), top, places=3, msg=name)
            self.assertAlmostEqual(min(v[2] for v in mesh["verts"]), 0.0, places=3, msg=name)


class MaterialSlots(unittest.TestCase):
    def test_the_switch(self):
        """The oracle's VRayMtl displacement slots with a map: FixtureDVMtlOffMtl's is off, every other one on (setting
        the map switches it on, so the script switches it off after)."""
        switches = {}
        for e in _oracle(_path("displacement_vray.max"))["material_graph"]:
            if _cid(e["class_id"]) == tuple(classids.VRAY_MTL):
                values = {p["name"]: p["value"] for b in e["blocks"] for p in b["params"]}
                if values["texmap_displacement"] is not None:
                    switches[e["name"]] = values["texmap_displacement_on"]
        self.assertEqual([k for k, on in switches.items() if not on], ["FixtureDVMtlOffMtl"])
        self.assertGreater(len(switches), 5)


if __name__ == "__main__":
    unittest.main()
