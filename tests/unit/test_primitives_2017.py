# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""What the reader finds in the fixture primitives_2017, saved in the 3ds Max 2017 format: which kind of parameter block
each object holds, every value of the old ones against 3ds Max's own parameters (primitives_2017.params.jsonl), the
Text's layout. The fixture is of use only as long as it holds the old ParamBlock: saved in a newer format it does not.

    python -I -m unittest discover tests
"""
import importlib
import itertools
import json
import math
import os
import sys
import types
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FIXTURE = os.path.join(ROOT, "tests", "fixtures", "primitives_2017.max")

_PKG = "maxdrop_convert_test"  # the package the convert tests make: maxdrop/__init__.py (bpy) never runs
if _PKG not in sys.modules:
    _pkg = types.ModuleType(_PKG)
    _pkg.__path__ = [os.path.join(ROOT, "maxdrop")]
    sys.modules[_PKG] = _pkg
cfb = importlib.import_module(_PKG + ".reader.cfb")
classids = importlib.import_module(_PKG + ".reader.classids")
pblock = importlib.import_module(_PKG + ".reader.pblock")
realworld = importlib.import_module(_PKG + ".reader.realworld")
scene = importlib.import_module(_PKG + ".reader.scene")

OLD, NEW = classids.SC_PARAMETER_BLOCK, classids.SC_PARAMETER_BLOCK2
# class: (the superclass of what reference slot 0 holds, the old block's 0x0005, the type of each of its parameters: 0
# float, 1 int, 4 bool, the parameters without a 0x0004)
BLOCKS = {"Box": (OLD, 1, [0, 0, 0, 1, 1, 1, 1], [6]),
          "Pyramid": (OLD, 0, [0, 0, 0, 1, 1, 1, 1], [6]),
          "Sphere": (OLD, 3, [0, 1, 4, 0, 1, 1, 1, 1, 0, 0], [4, 5, 6, 7]),
          "Cylinder": (OLD, 3, [0, 0, 1, 1, 1, 4, 1, 0, 0, 1], [9]),
          "Cone": (OLD, 2, [0, 0, 0, 1, 1, 1, 1, 1, 0, 0, 1], [10]),
          "Tube": (OLD, 1, [0, 0, 0, 1, 1, 1, 4, 1, 0, 0, 1], [10]),
          "Torus": (OLD, 3, [0, 0, 0, 0, 1, 1, 1, 1, 0, 0, 1], [10]),
          "ChamferBox": (OLD, 1, [0, 0, 0, 0, 1, 1, 1, 1, 1, 1], [8, 9]),
          "ChamferCyl": (OLD, 0, [0, 0, 0, 1, 1, 1, 1, 1, 1, 0, 0, 1], [11]),
          "Plane": (NEW, None, None, None), "GeoSphere": (NEW, None, None, None)}
ANIMATED = "FixtureCylinder17Anim"
TEXT = "FixtureText17"


class OldBlocks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(FIXTURE[:-4] + ".params.jsonl", encoding="ascii") as f:
            cls.params = {row["name"]: row for row in map(json.loads, f)}
        with cfb.CompoundFile(FIXTURE) as cf:
            cls.scene = scene.Scene.from_file(cf)
        cls.objects = {n.name: cls.scene.object_stack(n.object).base for n in cls.scene.nodes()}

    def _primitives(self):
        """(name, sidecar row, object index, its reference slot 0) of every object of a class of BLOCKS."""
        for name, row in self.params.items():
            if name != TEXT:
                yield name, row, self.objects[name], self.scene.refs(self.objects[name])[0]

    def _old_block(self, i):
        return pblock.ParamBlock.from_chunk(self.scene.chunk(i))

    def test_the_kind_of_block_in_slot_0(self):
        got = {row["class"]: set() for _n, row, _o, _b in self._primitives()}
        for _name, row, _o, block in self._primitives():
            got[row["class"]].add(self.scene.entry(block).superclass)
        self.assertEqual(got, {cls: {row[0]} for cls, row in BLOCKS.items()})

    def test_the_old_blocks_hold_the_parameters_by_their_id(self):
        """Index by index the value of the ParamBlock2 3ds Max 2020 has in memory, under the same number."""
        compared = 0
        for name, row, _o, i in self._primitives():
            kind, five, kinds, unmarked = BLOCKS[row["class"]]
            if kind != OLD:
                continue
            with self.subTest(name):
                block = self._old_block(i)
                want = {pid: value for pid, _name, _type, value in row["params"]}
                self.assertEqual(block.issues, ())
                chunk = self.scene.chunk(i)
                self.assertEqual(chunk.first(0x0005).unpack("<H")[0], five)
                self.assertEqual([entry.first(0x0003).unpack("<I")[0] for entry in chunk.find_all(0x0002)
                                  if entry.first(0x0004) is None], unmarked)
                self.assertEqual(block.indices(), sorted(want))
                self.assertEqual([block.type(k) for k in block.indices()], kinds)
                for k in block.indices():
                    if name == ANIMATED and k == 1:
                        continue
                    self.assertIsNone(block.controller(k))
                    self.assertTrue(math.isclose(block.get(k), want[k], rel_tol=1e-6), "%d: %r, %r" % (
                        k, block.get(k), want[k]))
                    compared += 1
        self.assertEqual(compared, 224)

    def test_no_two_parameters_of_a_class_are_equal_throughout(self):
        """Two of one type that were would pass the comparison above the other way round as well."""
        columns = {}
        for _name, row, _o, _i in self._primitives():
            for pid, _pname, _type, value in row["params"]:
                columns.setdefault(row["class"], {}).setdefault(pid, []).append(value)
        for cls, (kind, _five, kinds, _unmarked) in BLOCKS.items():
            pairs = itertools.combinations(columns[cls], 2) if kind == OLD else ()
            self.assertEqual([(a, b) for a, b in pairs if kinds[a] == kinds[b] and columns[cls][a] == columns[cls][b]],
                             [], cls)

    def test_a_parameter_a_controller_holds_has_no_value(self):
        """The animated height: a Bezier Float in the block's reference slot 0, where get() gives the default."""
        i = self.scene.refs(self.objects[ANIMATED])[0]
        block = self._old_block(i)
        self.assertEqual(block.controller(1), 0)
        self.assertIsNone(block.get(1))
        self.assertTrue(self.scene.is_a(self.scene.refs(i)[0], classids.SC_CTRL_FLOAT, classids.BEZIER_FLOAT))

    def test_real_world_map_size_is_in_the_object(self):
        for name, row, obj, _b in self._primitives():
            self.assertIsNotNone(self.scene.chunk(obj).first(0x2150), name)  # also where it is off
            got = realworld.flag(self.scene.chunk(obj), self.scene.entry(obj).class_id)
            self.assertEqual(int(got), row["object"]["realWorldMapSize"], name)

    def test_the_text_has_the_newer_layout(self):
        """Its own chunk: font 0x1005 and string 0x1015 (older files: 0x1000, 0x1010), outlines 0x1030, characters
        0x1035. Its rendering block has 23 entries, five fewer than in the 3ds Max 2020 format."""
        obj = self.objects[TEXT]
        ids = [c.id for c in self.scene.chunk(obj).children]
        self.assertEqual([k for k in ids if k in (0x1000, 0x1005, 0x1010, 0x1015, 0x1035)], [0x1005, 0x1015, 0x1035])
        self.assertEqual(ids.count(0x1030), 6)  # A, b, c, d, e and one glyph for CR and LF
        refs = self.scene.refs(obj)
        self.assertEqual({k: self.scene.entry(i).superclass for k, i in refs.items()}, {0: OLD, 1: OLD, 2: OLD})
        self.assertEqual(self._old_block(refs[0]).indices(), list(range(23)))
        for slot, key in ((1, "params"), (2, "interpolation")):
            block = self._old_block(refs[slot])
            self.assertEqual([block.get(k) for k in block.indices()], [p[3] for p in self.params[TEXT][key]])


if __name__ == "__main__":
    unittest.main()
