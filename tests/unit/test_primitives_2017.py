# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""What the reader finds in the fixture primitives_2017, saved in the 3ds Max 2017 format: which kind of parameter block
each object holds, every value of the old ones against 3ds Max's own parameters (primitives_2017.params.jsonl), the
Text's layout. The fixture is of use only as long as it holds the old ParamBlock: saved in a newer format it does not.

What maxdrop/convert/primitives/ makes of those blocks: the parameters, the meshes against 3ds Max's
(primitives_2017.mesh.jsonl; the oracle's counts and world boxes: test_convert_scene.py), the object a controller
animates; blocks built here for what the fixture does not hold.

    python -I -m unittest discover tests
"""
import importlib
import itertools
import json
import math
import os
import struct
import sys
import types
import unittest

try:
    import numpy
except ImportError:  # optional here: CI installs it, Blender ships it
    numpy = None

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FIXTURE = os.path.join(ROOT, "tests", "fixtures", "primitives_2017.max")

_PKG = "maxdrop_convert_test"  # the package the convert tests make: maxdrop/__init__.py (bpy) never runs
if _PKG not in sys.modules:
    _pkg = types.ModuleType(_PKG)
    _pkg.__path__ = [os.path.join(ROOT, "maxdrop")]
    sys.modules[_PKG] = _pkg
cfb = importlib.import_module(_PKG + ".reader.cfb")
chunks = importlib.import_module(_PKG + ".reader.chunks")
classids = importlib.import_module(_PKG + ".reader.classids")
pblock = importlib.import_module(_PKG + ".reader.pblock")
realworld = importlib.import_module(_PKG + ".reader.realworld")
scene = importlib.import_module(_PKG + ".reader.scene")
prim = importlib.import_module(_PKG + ".convert.primitives")
conv = importlib.import_module(_PKG + ".convert.scene")
_TESTS = "maxdrop_unit_tests"  # tests/unit as a package: its files share their support modules, alone or under discover
if _TESTS not in sys.modules:
    _tests = types.ModuleType(_TESTS)
    _tests.__path__ = [os.path.dirname(os.path.abspath(__file__))]
    sys.modules[_TESTS] = _tests
from maxdrop_unit_tests.primitives_support import compare, load_dump  # noqa: E402 (after the loader)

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
NO_BLOCK = r"^no parameter block \(reference slot 0\)$"
HELD = object()  # in _old_block's values: a parameter a controller holds
# the payload of a Cone's old ParamBlock with every parameter set apart, byte for byte what 3ds Max 2020 writes for them
CONE = bytes.fromhex(
    "01000a0000000b000000050008000000020002002000008003000a0000000000000004000600000000010a00000000003041020020000080"
    "03000a0000000100000004000600000000010a0000000000404102002000008003000a0000000200000004000600000000010a0000000000"
    "504102002000008003000a0000000300000004000600000001010a0000000200000002002000008003000a00000004000000040006000000"
    "01010a0000000300000002002000008003000a0000000500000004000600000001010a0000000e00000002002000008003000a0000000600"
    "000004000600000001010a0000000100000002002000008003000a0000000700000004000600000001010a00000000000000020020000080"
    "03000a0000000800000004000600000000010a0000000772133f02002000008003000a0000000900000004000600000000010a0000000998"
    "443f02001a00008003000a0000000a00000001010a00000000000000")
CONE_SMOOTH = bytes.fromhex("03000a00000006000000" "040006000000" "01010a00000001000000")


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


@unittest.skipIf(numpy is None, "numpy missing")
class Built(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(FIXTURE[:-4] + ".params.jsonl", encoding="ascii") as f:
            cls.params = {row["name"]: row for row in map(json.loads, f)}
        cls.dump = load_dump(FIXTURE[:-4] + ".mesh.jsonl")
        cls.cf = cfb.CompoundFile(FIXTURE)
        cls.addClassCleanup(cls.cf.close)
        cls.scene = scene.Scene.from_file(cls.cf)
        cls.objects = {n.name: cls.scene.object_stack(n.object).base for n in cls.scene.nodes()}
        cls.built = [n for n in cls.dump if prim.is_primitive(cls.scene, cls.objects[n]) and n != ANIMATED]

    def test_the_parameters_are_3ds_max_s(self):
        for name in self.built:
            with self.subTest(name):
                p, issues = prim.read_params(self.scene, self.objects[name])
                row = self.params[name]
                self.assertEqual((p.name, p.real_world, issues),
                                 (row["class"], bool(row["object"]["realWorldMapSize"]), []))
                want = {pid: value for pid, _name, _type, value in row["params"]}
                got = {pid: p.values[key] for key, (pid, _k, _d, _m) in prim._SPECS[p.class_id][1].items()}
                self.assertEqual(sorted(got), sorted(want))
                for pid, value in got.items():
                    self.assertTrue(math.isclose(value, want[pid], rel_tol=1e-6), "%d: %r, %r" % (
                        pid, value, want[pid]))

    def test_the_meshes_equal_3ds_max(self):
        kinds = [BLOCKS[self.dump[n]["class"]][0] for n in self.built]
        self.assertEqual((kinds.count(OLD), kinds.count(NEW)), (14, 2))
        problems = []
        for name in self.built:
            data, issues = prim.mesh(self.scene, self.objects[name])
            self.assertEqual(issues, [], name)
            problems += compare(name, data, self.dump[name])
        self.assertEqual(problems, [])

    def test_the_animated_one_is_a_placeholder_with_a_line(self):
        desc = conv.read(FIXTURE)
        kinds = {n.name: n.kind for n in desc.nodes}
        self.assertEqual({kinds[n] for n in self.built}, {conv.MESH})
        self.assertEqual(kinds[ANIMATED], conv.EMPTY)
        names = {n.index: n.name for n in desc.nodes}
        self.assertEqual([(names[i], line) for i, line in desc.issues],
                         [(ANIMATED, "primitive: parameter 1 is animated (a controller)")])


def _leaf(cid, payload=b""):
    return struct.pack("<HI", cid, 6 + len(payload)) + payload


def _container(cid, *children):
    body = b"".join(children)
    return struct.pack("<HI", cid, (6 + len(body)) | 0x80000000) + body


def _old_block(values, count=None):
    """An old ParamBlock's chunk: {index: a float, an int, a bool, a point3 tuple or HELD}; count: what it announces."""
    def value(v):
        if v is HELD:
            return _leaf(0x0200)
        if isinstance(v, tuple):
            return _leaf(0x0103, struct.pack("<3f", *v))
        if isinstance(v, float):
            return _leaf(0x0100, struct.pack("<f", v))
        return _leaf(0x0104 if isinstance(v, bool) else 0x0101, struct.pack("<i", v))
    return _container(0, _leaf(0x0001, struct.pack("<I", len(values) if count is None else count)), *(
        _container(0x0002, _leaf(0x0003, struct.pack("<I", i)), value(v)) for i, v in values.items()))


class _OneObject:
    """A stand-in Scene: object 0 a primitive of class_id, its reference slot 0 object 1 (None: empty), of class kind
    (superclass, ClassID), with the chunk of the bytes block."""

    def __init__(self, class_id, block, kind=(OLD, classids.PARAM_BLOCK)):
        self.entries = [types.SimpleNamespace(superclass=classids.SC_GEOMOBJECT, class_id=class_id),
                        types.SimpleNamespace(superclass=kind[0], class_id=kind[1])]
        self.links = {} if block is None else {0: 1}
        self.chunks = [chunks.index(raw)[0] for raw in (_container(0), block or _container(0))]

    def __len__(self):
        return len(self.entries)

    def entry(self, i):
        return self.entries[i]

    def refs(self, i):
        return self.links if i == 0 else {}

    def chunk(self, i):
        return self.chunks[i]


class HandMade(unittest.TestCase):
    """read_params on blocks the fixture does not hold."""

    def _read(self, class_id, values, **kw):
        return prim.read_params(_OneObject(class_id, _old_block(values, **kw)), 0)

    def _refused(self, reason, class_id, *args):
        with self.assertRaisesRegex(prim.PrimitiveError, reason):
            prim.read_params(_OneObject(class_id, *args), 0)

    def test_a_cones_smooth_as_an_int_and_as_a_bool(self):
        """3ds Max 2020 writes an int; the Cones of an older file hold a bool."""
        self.assertEqual((len(CONE), CONE.count(CONE_SMOOTH)), (364, 1))
        want = dict(radius1=11.0, radius2=12.0, height=13.0, height_segs=2, cap_segs=3, sides=14, slice=False,
                    slice_from=0.575959, slice_to=0.767945, mapping=False)
        for on in (1, 0):
            for kind in (0x01, 0x04):
                with self.subTest(on=on, kind=kind):
                    smooth = CONE_SMOOTH[:-10] + bytes((kind,)) + CONE_SMOOTH[-9:-4] + struct.pack("<I", on)
                    block = _container(0, CONE.replace(CONE_SMOOTH, smooth))
                    p, issues = prim.read_params(_OneObject(classids.CONE, block), 0)
                    self.assertEqual((p.name, issues, p.smooth), ("Cone", [], bool(on)))
                    for key, value in want.items():
                        self.assertAlmostEqual(p.values[key], value, places=5, msg=key)

    def test_a_parameter_a_controller_holds_is_refused(self):
        """Any parameter of any of the seven classes: its default would build a wrong mesh without a line."""
        seven = {name: class_id for class_id, (name, _spec) in prim._SPECS.items() if BLOCKS[name][0] == OLD}
        self.assertEqual(len(seven), 7)
        for cls, class_id in seven.items():
            ids = [pid for pid, _k, _d, _m in prim._SPECS[class_id][1].values()]
            for held in ids:
                with self.subTest(cls=cls, held=held):
                    self._refused(r"^parameter %d is animated \(a controller\)$" % held, class_id,
                                  _old_block({pid: HELD if pid == held else 1 for pid in ids}))

    def test_a_controller_on_no_parameter_of_the_class_is_passed(self):
        p, issues = self._read(classids.BOX, {0: 1.0, 1: 2.0, 2: 3.0, 7: HELD})
        self.assertEqual((p.length, p.width, p.height, issues), (1.0, 2.0, 3.0, []))

    def test_an_index_not_stored_keeps_the_default(self):
        p, issues = self._read(classids.CYLINDER, {0: 4.0, 1: 5.0})
        self.assertEqual((p.radius, p.height, p.height_segs, p.cap_segs, p.sides, p.smooth, p.slice, p.mapping, issues),
                         (4.0, 5.0, 5, 1, 18, True, False, True, []))

    def test_an_index_stored_without_a_value_is_refused(self):
        """A damaged entry: nothing after its index, a value or a controller of no known type, a value cut short; also
        with a whole entry of the same index after it."""
        size = _container(0x0002, _leaf(0x0003, struct.pack("<I", 0)), _leaf(0x0100, struct.pack("<f", 10.0)))
        whole = _container(0x0002, _leaf(0x0003, struct.pack("<I", 2)), _leaf(0x0100, struct.pack("<f", 40.0)))
        for rest in ((), (_leaf(0x0004),), (_leaf(0x0105, struct.pack("<f", 40.0)),), (_leaf(0x0205),),
                     (_leaf(0x0100, b"\0\0"),)):
            damaged = _container(0x0002, _leaf(0x0003, struct.pack("<I", 2)), *rest)
            for entries in ((size, damaged), (size, damaged, whole)):
                with self.subTest(rest=rest, entries=len(entries)):
                    self._refused("^parameter 2 has no value$", classids.BOX, _container(0, *entries))

    def test_a_point3_where_a_number_belongs_is_refused(self):
        self._refused("^parameter 0 is not a number: ", classids.SPHERE, _old_block({0: (1.0, 2.0, 3.0), 1: 12}))

    def test_the_blocks_issues_are_carried(self):
        _p, issues = self._read(classids.TORUS, {0: 4.0, 1: 1.0}, count=11)
        self.assertEqual(issues, ["0x0001 announces 11 parameters, 2 found"])

    def test_anything_else_in_slot_0_is_no_block(self):
        block = _old_block({0: 1.0, 1: 1.0, 2: 1.0})
        self._refused(NO_BLOCK, classids.BOX, None)
        self._refused(NO_BLOCK, classids.BOX, block, (classids.SC_CTRL_FLOAT, classids.PARAM_BLOCK))
        self._refused(NO_BLOCK, classids.BOX, block, (OLD, classids.BEZIER_FLOAT))

    def test_an_old_block_on_a_plane_or_a_geosphere_is_refused(self):
        """No file has shown one, so nothing says what its indexes are."""
        for class_id in (classids.PLANE, classids.GEOSPHERE):
            self._refused(NO_BLOCK, class_id, _old_block({0: 1.0, 1: 4}))

    def test_a_leaf_in_the_blocks_place_costs_the_object_alone(self):
        with self.assertRaisesRegex(chunks.ChunkError, "leaf chunk"):  # convert.scene makes it a placeholder's line
            prim.read_params(_OneObject(classids.BOX, _leaf(0, b"\0\0\0\0")), 0)


if __name__ == "__main__":
    unittest.main()
