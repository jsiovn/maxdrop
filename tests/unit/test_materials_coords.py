# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The coords parameter of every map of the committed fixtures against 3ds Max's oracle (docs/ORACLE.md): which of the
map's sub-objects the reader names (reader/owner_slots.py, since 3ds Max never lists most of them in a block's 0x0013).
No Blender.

    python -I -m unittest discover tests
"""
import collections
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
    _cid, _key, _oracle, cfb, classids, graph_roots, materials, pblock, REFERENCE_TARGET, ROOT, scene,
    UNNAMED_COORDS, UNREACHED,
)

FIXTURES = sorted(glob.glob(os.path.join(ROOT, "tests", "fixtures", "*.max")))
# {(map class, its coords parameter): how many are compared}: exact, so that one that is no longer compared shows; a
# new fixture that holds such a map changes its number
COMPARED = {(classids.BITMAP_TEX, 14): 85, (classids.VRAY_BITMAP, 31): 15, (classids.CHECKER, 7): 88,
            (classids.GRADIENT, 19): 7, (classids.NOISE, 12): 17, (classids.CELLULAR, 21): 2, (classids.DENT, 9): 1,
            ((0x62C32B8A, 0), 7): 1}  # Speckle: the one whose index the file stores
# {map class of UNNAMED_COORDS: how many the reader names no target for}, exact too: an owner_slots.py line for the
# class moves its number to COMPARED and ends its line in UNNAMED_COORDS
UNNAMED = {(0x62C32B8A, 0): 1, (0x0A845E7C, 0): 1, (0x090B04F9, 0): 1, (0x09312FBE, 0): 1,
           (0x275B64B5, 0x10D60363): 5}


class CoordinatesParity(unittest.TestCase):
    def test_every_coords_target(self):
        """The oracle gives the target's class and superclass (a map's UVGen, XYZGen and output are all of class
        (0x100, 0)): exactly one of the map's references is of that pair, and it is the one the reader names."""
        compared, unnamed = collections.Counter(), collections.Counter()
        for path in FIXTURES:
            whole = _oracle(path)
            listed = [(e, b, p) for e in whole["material_graph"] for b in e["blocks"] for p in b["params"]
                      if p.get("name") == "coords"]
            if not listed:
                continue
            name = os.path.basename(path)[:-len(".max")]
            with cfb.CompoundFile(path) as cf:
                s = scene.Scene.from_file(cf)
                graph = materials.MaterialGraph(s)
                by_key = {(tuple(graph.get(i).class_id), graph.get(i).name): i
                          for i in graph.walk(graph_roots(s, whole))}
                for e, b, p in listed:
                    if e["name"] in UNREACHED.get(name, ()):
                        continue
                    with self.subTest(fixture=name, map=e["name"], param=p["id"]):
                        self.assertEqual(p["type"], REFERENCE_TARGET)
                        self.assertIsInstance(p["value"], dict)
                        target = p["value"]["superclass"], _cid(p["value"]["class_id"])
                        m = graph.get(by_key[_key(e)])
                        entries = [(i, s.entry(i)) for i in s.refs(m.index).values()]
                        held = [i for i, entry in entries
                                if entry is not None and (entry.superclass, tuple(entry.class_id)) == target]
                        self.assertEqual(len(held), 1)
                        ours = m.blocks[b["ref"]].get(p["id"])
                        if (ours == pblock.Reference(None)
                                and UNNAMED_COORDS.get((m.superclass, tuple(m.class_id))) == p["id"]):
                            unnamed[m.class_id] += 1
                            continue
                        self.assertEqual(ours, pblock.Reference(held[0]))
                        compared[m.class_id, p["id"]] += 1
        self.assertEqual(compared, COMPARED)
        self.assertEqual(unnamed, UNNAMED)


if __name__ == "__main__":
    unittest.main()
