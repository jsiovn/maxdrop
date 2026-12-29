# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests of the older Boolean compound object, no Blender: what the reader finds in the fixture compounds_helpers
against the sidecars (compounds_helpers.params.jsonl: the operands' names, operations and transforms; .mesh.jsonl: 3ds
Max's result meshes), the description made of it and each reason there is none. What no fixture holds (a cut, a missing
operand, a loop, ...) is made of the fixture's Scene stream, its bytes changed in memory.

    python -I -m unittest discover tests
"""
import importlib
import json
import os
import struct
import sys
import types
import unittest
from unittest import mock

_TESTS = "maxdrop_unit_tests"  # tests/unit as a package: its files share their support modules, alone or under discover
if _TESTS not in sys.modules:
    _tests = types.ModuleType(_TESTS)
    _tests.__path__ = [os.path.dirname(os.path.abspath(__file__))]
    sys.modules[_TESTS] = _tests
from maxdrop_unit_tests.convert_scene_support import (  # noqa: E402 (after the loader)
    _PKG, cfb, conv, geometry, numpy, reader_scene, ROOT,
)
booleans = importlib.import_module(_PKG + ".convert.scene.booleans")
chunks = importlib.import_module(_PKG + ".reader.chunks")
classids = importlib.import_module(_PKG + ".reader.classids")
compounds = importlib.import_module(_PKG + ".reader.compounds")
controllers = importlib.import_module(_PKG + ".reader.controllers")
stackeval = importlib.import_module(_PKG + ".convert.stackeval")

FIXTURE = os.path.join(ROOT, "tests", "fixtures", "compounds_helpers.max")
NODES = ("FixtureBoolUnion", "FixtureBoolIntersect", "FixtureBoolSubtract", "FixtureBoolReverse", "FixtureBoolNested")
INNER = "FixtureBoolNestedB"  # operand B of FixtureBoolNested, a Boolean itself
NEW = "FixtureBoolNew"  # of the newer class
UNION, NESTED = "FixtureBoolUnion", "FixtureBoolNested"
INCH = 0.0254
PARAM_BLOCK, B_MATRIX, B_ROWS, FLAGS = 4, 0x0130, 0x03E8, 0x0100
REFS = 0x2034  # an object's reference list: i32 per slot


def sidecar(kind):
    """{name: record} of the fixture's sidecar of that kind, the older Booleans only."""
    with open("%s.%s.jsonl" % (FIXTURE[:-4], kind), encoding="utf-8") as f:
        return {d["name"]: d for d in map(json.loads, f) if d.get("class") == "Boolean2"}


def boolean_of(scene, name):
    """The object index of the older Boolean called name: a node's base object, or FixtureBoolNested's operand B."""
    if name == INNER:
        return scene.refs(boolean_of(scene, NESTED))[1]
    node = next(i for i in scene.walk() if scene.node(i).name == name)
    return scene.object_stack(scene.node(node).object).base


def changed(*edits):
    """The fixture's Scene, its stream changed in memory by each edit(data, scene): the same length, new bytes."""
    with cfb.CompoundFile(FIXTURE) as cf:
        scene = reader_scene.Scene.from_file(cf)
        data = bytearray(cf.open("Scene").read())
        for edit in edits:
            edit(data, scene)
        classes, strings = scene.classes, scene.strings
        del scene
    return reader_scene.Scene(bytes(data), classes, strings=strings)


def written(find, path, fmt, *values, at=0):
    """An edit: values packed at byte at of the chunk that path (chunk ids) leads to inside object find(scene)."""
    def edit(data, scene):
        chunk = scene.chunk(find(scene))
        for cid in path:
            chunk = chunk.first(cid)
        struct.pack_into(fmt, data, chunk.payload_offset + at, *values)
    return edit


def renamed(find, path, new):
    """An edit: the chunk that path leads to under the id new, as if there were none."""
    def edit(data, scene):
        chunk = scene.chunk(find(scene))
        for cid in path:
            chunk = chunk.first(cid)
        struct.pack_into("<H", data, chunk.offset, new)
    return edit


def on(name):
    """find for written and renamed: the older Boolean called name."""
    return lambda scene: boolean_of(scene, name)


def below(name, *slots):
    """find for written and renamed: the object the reference slots lead to from the older Boolean called name."""
    def find(scene):
        i = boolean_of(scene, name)
        for slot in slots:
            i = scene.refs(i)[slot]
        return i
    return find


def pointed(name, slot, target):
    """An edit: reference slot of the older Boolean called name points to object target(scene, its refs), -1: none."""
    def edit(data, scene):
        i = boolean_of(scene, name)
        chunk = scene.chunk(i).first(REFS)
        struct.pack_into("<i", data, chunk.payload_offset + 4 * slot, target(scene, scene.refs(i)))
    return edit


def unset(name):
    """The edits that take operand B from the older Boolean called name, as a file without one picked has it."""
    return pointed(name, 1, lambda _s, _r: -1), pointed(name, 3, lambda _s, _r: -1)


def swapped(name):
    """The edits that swap the operands of the older Boolean called name; their places stay (A's is the identity)."""
    return pointed(name, 0, lambda _s, refs: refs[1]), pointed(name, 1, lambda _s, refs: refs[0])


def keyed(find, count, value=0.0):
    """An edit: the Bezier Float controller find(scene) gets count keys of value (1 or 2: no room for more) in place of
    what follows them in its 0x7127, the saved value valid for frame 0 only."""
    def edit(data, scene):
        wrapped = scene.chunk(find(scene)).first(0x7127)
        keys = b"".join(struct.pack("<iI5f", 160 * k, 0, value, 0, 0, 0, 0) for k in range(count))
        body = struct.pack("<HIf", 0x2501, 10, value) + struct.pack("<HIii", 0x2500, 14, 0, 0) \
            + struct.pack("<HI", 0x2525, 6 + len(keys)) + keys
        room = wrapped.payload_size - len(body)
        assert room == 0 or room >= 6, room
        body += struct.pack("<HI", 0x7E00, room) + bytes(room - 6) if room else b""
        data[wrapped.payload_offset:wrapped.end] = body
    return edit


def operation(name, number, value_chunk=0x0101):
    """An edit: the stored operation of the older Boolean called name, in a value chunk of that id (0x0101: an int)."""
    def edit(data, scene):
        block = scene.chunk(scene.refs(boolean_of(scene, name))[PARAM_BLOCK])
        entry = next(e for e in block.find_all(0x0002) if e.first(0x0003).unpack("<I")[0] == 0)
        struct.pack_into("<HIi", data, entry.first(0x0101).offset, value_chunk, 10, number)
    return edit


def held(name):
    """An edit: a controller holds the operation of the older Boolean called name (its value chunk 0x0101 under the id
    of a parameter a controller holds)."""
    def edit(data, scene):
        block = scene.chunk(scene.refs(boolean_of(scene, name))[PARAM_BLOCK])
        entry = next(e for e in block.find_all(0x0002) if e.first(0x0003).unpack("<I")[0] == 0)
        struct.pack_into("<H", data, entry.first(0x0101).offset, 0x0201)
    return edit


@unittest.skipIf(numpy is None, "numpy missing")
class Sidecar(unittest.TestCase):
    """The six older Booleans of compounds_helpers against what 3ds Max gave the script that made them."""

    def test_the_operands(self):
        scene, want = changed(), sidecar("params")
        self.assertEqual(sorted(want), sorted(NODES + (INNER,)))
        for name, d in want.items():
            with self.subTest(name):
                b = compounds.read_boolean(scene, boolean_of(scene, name))
                self.assertTrue(b.shown)
                self.assertEqual([o.name for o in b.operands], [o["name"] for o in d["operands"]])
                self.assertEqual(b.operation + 1, d["operands"][1]["operation"])
                for operand, o in zip(b.operands, d["operands"]):
                    tm, issues = controllers.matrix(scene, operand.controller)
                    self.assertEqual(issues, [])
                    place = controllers.multiply(operand.matrix, tm)
                    numpy.testing.assert_allclose(numpy.asarray(place)[:, :3].ravel(), o["transform"], rtol=0,
                                                  atol=3e-5)
                    self.assertEqual([row[3] for row in place], [0, 0, 0, 1])
                    self.assertEqual(compounds.most_keys(scene, operand.controller), 0)

    def test_the_two_classes_are_told_apart_by_their_ids(self):
        scene, seen = changed(), []
        for i in range(len(scene)):
            entry = scene.entry(i)
            if entry is not None and entry.name == "Boolean":
                seen.append((entry.superclass, entry.class_id))
        self.assertEqual(seen.count((classids.SC_GEOMOBJECT, classids.BOOLEAN)), 6)
        self.assertEqual(seen.count((classids.SC_GEOMOBJECT, classids.BOOLEAN_NEW)), 1)
        self.assertEqual(len(seen), 7)


class Damaged(unittest.TestCase):
    """The reader on changed bytes of FixtureBoolUnion."""

    def refused(self, *edits):
        scene = changed(*edits)
        with self.assertRaises(chunks.ChunkError) as caught:
            compounds.read_boolean(scene, boolean_of(scene, UNION))
        return str(caught.exception)

    def test_operand_bs_matrix(self):
        path = (B_MATRIX, B_ROWS)
        self.assertIn("not finite", self.refused(written(on(UNION), path, "<f", float("nan"), at=20)))
        self.assertIn("not finite", self.refused(written(on(UNION), path, "<f", float("inf"))))
        self.assertIn("no matrix", self.refused(renamed(on(UNION), path, 0x03E9)))
        self.assertIn("no matrix", self.refused(renamed(on(UNION), path[:1], 0x0131)))

    def test_the_flags_and_the_parameter_block(self):
        self.assertIn("no flags", self.refused(renamed(on(UNION), (FLAGS,), 0x0101)))
        self.assertIn("no parameter block", self.refused(pointed(UNION, PARAM_BLOCK, lambda _s, _r: -1)))
        self.assertIn("no parameter block", self.refused(pointed(UNION, PARAM_BLOCK, lambda _s, refs: refs[0])))

    def test_the_operation(self):
        for number in (-1, 5, 1 << 30):
            self.assertIn("operation %d" % number, self.refused(operation(UNION, number)))
        # an old ParamBlock's float
        self.assertIn("operation 0.0", self.refused(operation(UNION, 0, value_chunk=0x0100)))
        scene = changed(held(UNION))
        self.assertIsNone(compounds.read_boolean(scene, boolean_of(scene, UNION)).operation)

    def test_no_operand_b(self):
        scene = changed(*unset(UNION), renamed(on(UNION), (B_MATRIX,), 0x0131))
        b = compounds.read_boolean(scene, boolean_of(scene, UNION)).operands[1]
        self.assertEqual((b.object, b.controller, b.matrix), (None, None, controllers.IDENTITY))

    def test_the_keys_of_a_controller(self):
        x = below(UNION, 3, 0, 0)  # the PRS of operand B, its Position XYZ, that one's X
        for count in (1, 2):
            scene = changed(keyed(x, count))
            self.assertEqual(compounds.most_keys(scene, below(UNION, 3)(scene)), count)
            self.assertEqual(compounds.most_keys(scene, below(UNION, 2)(scene)), 0)
        scene = changed(written(below(UNION, 3), (REFS,), "<i", 0))
        self.assertEqual(compounds.most_keys(scene, below(UNION, 3)(scene)), 0)  # object 0: no controller

        def itself(data, scene):
            prs = below(UNION, 3)(scene)
            struct.pack_into("<i", data, scene.chunk(prs).first(REFS).payload_offset, prs)
        scene = changed(itself)
        self.assertEqual(compounds.most_keys(scene, below(UNION, 3)(scene)), 0)
        with mock.patch.object(compounds, "MAX_CONTROLLERS", 9), self.assertRaises(chunks.ChunkError):
            compounds.most_keys(changed(), below(UNION, 3)(changed()))
        with mock.patch.object(compounds, "MAX_CONTROLLERS", 10):
            self.assertEqual(compounds.most_keys(changed(), below(UNION, 3)(changed())), 0)


def leaves(d):
    """The MeshDescriptions of a BooleanDescription, the carried ones first."""
    return [md for part in (d.carried, d.acting)
            for md in (leaves(part) if isinstance(part, conv.BooleanDescription) else [part])]


def box(points):
    return numpy.concatenate((points.min(axis=0), points.max(axis=0)))


def units(md):
    return numpy.asarray(md.positions, dtype=numpy.float64) / INCH


def volume(md):
    """The signed volume of a closed MeshDescription, positive when its faces point out."""
    p, total = units(md), 0.0
    for start, count in zip(md.loop_starts, md.loop_totals):
        a, *rest = p[md.loop_vertices[start:start + count]]
        total += sum(numpy.dot(a, numpy.cross(b, c)) for b, c in zip(rest, rest[1:])) / 6
    return total


def placed(points, *matrices):
    for m in matrices:
        m = numpy.asarray(m)
        points = points @ m[:3, :3] + m[3, :3]
    return points


@unittest.skipIf(numpy is None, "numpy missing")
class Described(unittest.TestCase):
    """The description of the fixture's Booleans, against 3ds Max's result meshes where the file's rules can be."""

    @classmethod
    def setUpClass(cls):
        cls.scene = changed()
        cls.desc = conv.describe(cls.scene, INCH)
        cls.index = {n.name: n.index for n in cls.desc.nodes}
        cls.found = {name: cls.desc.booleans[cls.index[name]] for name in NODES + (NEW,)}
        cls.offsets = controllers.Transforms(cls.scene)
        cls.results = {name: placed(numpy.asarray(d["verts"]), cls.offsets.offset(cls.index[name]))
                       for name, d in sidecar("mesh").items()}

    def test_one_per_node(self):
        self.assertEqual(sorted(self.desc.booleans), sorted(self.index[name] for name in NODES + (NEW,)))
        self.assertEqual(self.found[NEW], "the newer Boolean class is not read")
        self.assertEqual({name: self.found[name].operation for name in NODES}, {
            "FixtureBoolUnion": "UNION", "FixtureBoolIntersect": "INTERSECT", "FixtureBoolSubtract": "DIFFERENCE",
            "FixtureBoolReverse": "DIFFERENCE", "FixtureBoolNested": "DIFFERENCE"})
        for name in NODES:
            self.assertEqual([md.name for md in leaves(self.found[name])], [name] * (3 if name == NESTED else 2))
            self.assertEqual(self.found[name].lines, (), name)

    def test_the_boxes(self):
        """Of a union the box of both meshes is the result's; what is cut lies inside the mesh that is carried."""
        a, b = leaves(self.found[UNION])
        numpy.testing.assert_allclose(box(numpy.concatenate((units(a), units(b)))), box(self.results[UNION]), rtol=0,
                                      atol=1e-4)
        for name, carried in (("FixtureBoolSubtract", True), ("FixtureBoolReverse", True), (NESTED, True),
                              ("FixtureBoolSubtract", False), ("FixtureBoolReverse", False)):
            md = self.found[name].carried if carried else self.found[name].acting
            low, high = numpy.split(box(units(md)), 2)
            inside = (self.results[name] >= low - 1e-4).all() and (self.results[name] <= high + 1e-4).all()
            self.assertEqual(inside, carried, name)

    def test_a_nested_one(self):
        d = self.found[NESTED]
        self.assertIsInstance(d.carried, conv.MeshDescription)
        self.assertIsInstance(d.acting, conv.BooleanDescription)
        self.assertEqual((d.acting.operation, d.acting.lines), ("UNION", ()))
        self.assertNotEqual(self.offsets.offset(self.index[NESTED]), controllers.IDENTITY)
        self.check_places(self.scene, d.acting.carried, (INNER, 0), (NESTED, 1))
        self.check_places(self.scene, d.acting.acting, (INNER, 1), (NESTED, 1))
        # its Smooth is evaluated: the one operand of the fixture with a modifier
        self.assertEqual([[m.name for m in md.applied] for md in leaves(d)], [["Smooth"], [], []])

    def check_places(self, scene, md, *path):
        """md is the mesh of the operand path[0] (its Boolean's name, its slot), placed through each Boolean of path."""
        operands = [compounds.read_boolean(scene, boolean_of(self.scene, name)).operands[slot] for name, slot in path]
        raw = geometry.read_mesh(scene, scene.object_stack(operands[0].object).base).positions
        places = []
        for operand in operands:
            places += [operand.matrix, controllers.matrix(scene, operand.controller)[0]]
        want = placed(numpy.asarray(raw, dtype=numpy.float64), *places,
                      self.offsets.offset(self.index[path[-1][0]]))
        numpy.testing.assert_allclose(units(md), want, rtol=0, atol=2e-5)

    def test_a_nested_one_as_operand_a(self):
        scene = changed(*swapped(NESTED))
        d = conv.describe(scene, INCH).booleans[self.index[NESTED]]
        self.assertIsInstance(d.carried, conv.BooleanDescription)
        self.check_places(scene, d.carried.acting, (INNER, 1), (NESTED, 0))
        self.check_places(scene, d.acting, (NESTED, 1))

    def test_a_mirrored_operand_keeps_its_faces_out(self):
        rows = [-1.0, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0]
        d = conv.describe(changed(written(on(UNION), (B_MATRIX, B_ROWS), "<12f", *rows)), INCH)
        acting = d.booleans[self.index[UNION]].acting
        whole = [volume(md) for name in NODES for md in leaves(self.found[name])]
        self.assertTrue(all(v > 0 for v in whole), whole)
        self.assertGreater(volume(acting), 0)

    def test_two_nodes_of_one_object_share_one(self):
        def edit(data, scene):
            node, other = (next(i for i in scene.walk() if scene.node(i).name == name)
                           for name in (UNION, "FixtureBoolIntersect"))
            old, new = scene.node(other).object, scene.node(node).object
            chunk = scene.chunk(other)
            for refs in (chunk.first(0x2034), chunk.first(0x2035)):
                for off in range(0, 0 if refs is None else refs.payload_size - 3, 4):
                    if struct.unpack_from("<I", data, refs.payload_offset + off)[0] == old:
                        struct.pack_into("<I", data, refs.payload_offset + off, new)
                        return
            raise AssertionError("no reference to the object")
        found = conv.describe(changed(edit), INCH).booleans
        self.assertIsInstance(found[self.index[UNION]], conv.BooleanDescription)
        self.assertIs(found[self.index[UNION]], found[self.index["FixtureBoolIntersect"]])

    def test_a_primitive_and_a_stored_result_as_operands(self):
        def base_of(name):
            return lambda scene, _refs: scene.object_stack(scene.node(self.index[name]).object).base
        for name, vertices in (("FixtureBox", 8), ("FixtureProMixed", 28)):
            d = conv.describe(changed(pointed(UNION, 0, base_of(name))), INCH).booleans[self.index[UNION]]
            self.assertEqual(len(d.carried.positions), vertices, name)

    def test_nothing_else_moves(self):
        """The nodes are placeholders as before and say nothing: no mesh and no line of theirs in the scene's."""
        self.assertEqual(self.desc.placeholders, {"Boolean": 6})
        mine = {self.index[name] for name in NODES + (NEW,)}
        self.assertEqual({n.kind for n in self.desc.nodes if n.index in mine}, {conv.EMPTY})
        self.assertFalse([issue for issue in self.desc.issues if issue[0] in mine])
        self.assertFalse(mine & {u for md in self.desc.meshes.values() for u in md.users})


@unittest.skipIf(numpy is None, "numpy missing")
class Reasons(unittest.TestCase):
    """Why a Boolean has no description; the other nodes are as without the change."""

    def reason(self, name, *edits, meters=INCH):
        whole, desc = conv.describe(changed(), meters), conv.describe(changed(*edits), meters)
        for a, b in zip(whole.nodes, desc.nodes):
            self.assertEqual((a.name, a.kind, a.mesh), (b.name, b.kind, b.mesh))
        self.assertEqual(whole.issues, desc.issues)
        found = desc.booleans[next(n.index for n in desc.nodes if n.name == name)]
        self.assertIsInstance(found, str)
        return found

    def test_the_operation(self):
        self.assertEqual(self.reason(UNION, operation(UNION, 4)), "its operation is a cut")
        self.assertEqual(self.reason(UNION, held(UNION)), "a controller holds its operation")

    def test_what_it_shows(self):
        for flags in (0x2008, 0x1008, 0x8):
            self.assertEqual(self.reason(UNION, written(on(UNION), (FLAGS,), "<I", flags)),
                             "it shows its operands, not its result")
        desc = conv.describe(changed(written(on(UNION), (FLAGS,), "<I", 0xE)), INCH)  # as local objects have it
        self.assertEqual(sum(isinstance(d, str) for d in desc.booleans.values()), 1)

    def test_no_operand(self):
        self.assertEqual(self.reason(UNION, *unset(UNION)), "no operand B is picked")
        self.assertEqual(self.reason(UNION, pointed(UNION, 0, lambda _s, _r: -1)), "no operand A is picked")
        self.assertEqual(self.reason(NESTED, *unset(INNER)), "operand B: no operand B is picked")

    def test_an_operand_that_moves(self):
        x_of_a, x_of_b = below(UNION, 2, 0, 0), below(UNION, 3, 0, 0)
        self.assertEqual(self.reason(UNION, keyed(x_of_b, 2)), "operand B: its transform controller has 2 keys")
        self.assertEqual(self.reason(UNION, keyed(x_of_a, 2)), "operand A: its transform controller has 2 keys")
        self.assertEqual(self.reason(UNION, keyed(x_of_a, 1, 0.5)), "operand A: it is moved off its place")
        desc = conv.describe(changed(keyed(x_of_b, 1, 0.5)), INCH)  # B moved, without a second key
        self.assertEqual(sum(isinstance(d, str) for d in desc.booleans.values()), 1)

    def test_a_controller_that_is_not_read(self):
        self.assertEqual(self.reason(UNION, pointed(UNION, 3, lambda _s, _r: -1)),
                         "operand B: it has no transform controller")
        self.assertRegex(self.reason(UNION, pointed(UNION, 3, lambda _s, refs: refs[1])),
                         "^operand B: its transform controller: ")

    def test_an_operand_of_itself(self):
        for slot, letter in ((0, "A"), (1, "B")):
            self.assertEqual(self.reason(UNION, pointed(UNION, slot, lambda s, _r: boolean_of(s, UNION))),
                             "operand %s: it is an operand of itself" % letter)
        self.assertEqual(self.reason(NESTED, pointed(INNER, 0, lambda s, _r: boolean_of(s, NESTED))),
                         "operand B: operand A: it is an operand of itself")

    def test_the_depth(self):
        """The fixture's Booleans in a row, each the operand A of the one before it."""
        row = ("FixtureBoolUnion", "FixtureBoolIntersect", "FixtureBoolSubtract", "FixtureBoolReverse")
        edits = [pointed(a, 0, lambda s, _r, b=b: boolean_of(s, b)) for a, b in zip(row, row[1:])]
        self.assertEqual(booleans.MAX_DEPTH, 8)
        with mock.patch.object(booleans, "MAX_DEPTH", 3):
            desc = conv.describe(changed(*edits), INCH)
        found = {n.name: desc.booleans[n.index] for n in desc.nodes if n.index in desc.booleans}
        self.assertEqual(found[UNION], "operand A: operand A: operand A: more than 3 Booleans inside each other")
        self.assertEqual(len(leaves(found["FixtureBoolIntersect"])), 4)  # the refusal is the row's, not the object's

    def test_an_operand_without_a_mesh(self):
        def object_of(name):
            return lambda scene, _refs: next(scene.node(i).object for i in scene.walk() if scene.node(i).name == name)
        self.assertEqual(self.reason(UNION, pointed(UNION, 1, object_of("FixtureVRayPlane"))),
                         "operand B: its class is not read: VRayPlane")
        self.assertEqual(self.reason(UNION, pointed(UNION, 1, object_of(NEW))),
                         "operand B: the newer Boolean class is not read")
        self.assertRegex(self.reason(UNION, renamed(below(UNION, 1), (0x08FE,), 0x08FD)), "^operand B: geometry: ")
        self.assertRegex(self.reason(NESTED, renamed(below(INNER, 1), (0x08FE,), 0x08FD)),
                         "^operand B: operand B: geometry: ")
        with mock.patch.object(booleans.shapes, "is_shape", lambda s, i: s.is_a(i, 0x10, classids.EDITABLE_POLY)):
            found = conv.describe(changed(), INCH).booleans
        self.assertEqual(set(found.values()) - {booleans.NEWER}, {"operand A: its class is not read: Editable Poly"})

    def test_a_place_out_of_range(self):
        self.assertRegex(self.reason(UNION, written(on(UNION), (B_MATRIX, B_ROWS), "<f", 3e38), meters=1.0),
                         "^operand B: geometry: not built: ")

    def test_a_damaged_object(self):
        self.assertRegex(self.reason(UNION, written(on(UNION), (B_MATRIX, B_ROWS), "<f", float("nan"))),
                         "^it cannot be read: object .* not finite$")
        self.assertRegex(self.reason(NESTED, operation(INNER, 9)), "^operand B: it cannot be read: ")

    def test_a_modifier_above_an_operand(self):
        with mock.patch.object(stackeval, "entry", lambda _m: None):
            desc = conv.describe(changed(), INCH)
        found = {n.name: desc.booleans.get(n.index) for n in desc.nodes}
        self.assertEqual(found[NESTED], "operand A: Smooth above it is not evaluated")
        self.assertIsInstance(found[UNION], conv.BooleanDescription)

    def test_a_modifier_above_a_nested_one(self):
        def edit(data, scene):  # the stack of operand A, a Smooth, set on the Boolean that is operand B
            derived, inner = scene.refs(boolean_of(scene, NESTED))[0], boolean_of(scene, INNER)
            chunk = scene.chunk(derived).first(REFS)
            struct.pack_into("<i", data, chunk.payload_offset + chunk.payload_size - 4, inner)
        self.assertEqual(self.reason(NESTED, edit), "operand A: Smooth above it is not evaluated")

    def test_an_evaluator_that_refuses(self):
        def edit(data, scene):  # the Smooth of operand A set on a ProBoolean, a mesh of no known kind
            derived = scene.refs(boolean_of(scene, NESTED))[0]
            pro = next(i for i in range(len(scene)) if scene.is_a(i, classids.SC_GEOMOBJECT, classids.PRO_BOOLEAN))
            chunk = scene.chunk(derived).first(REFS)
            struct.pack_into("<i", data, chunk.payload_offset + chunk.payload_size - 4, pro)
        self.assertRegex(self.reason(NESTED, edit), "^operand A: modifiers: Smooth not applied: ")

    def test_the_budget_of_corners(self):
        """The first use of a stored mesh is free, as a node's; every further one counts."""
        twice = pointed(UNION, 1, lambda _s, refs: refs[0])
        scene = changed(twice)
        built = [0]
        made = booleans.Booleans(scene, importlib.import_module(_PKG + ".reader.modifiers").Modifiers(scene), INCH,
                                 built, None, conv._base_mesh)
        d = made.of(boolean_of(scene, UNION), None, 0, UNION)
        self.assertEqual(built, [len(d.acting.loop_vertices)])
        self.assertIs(made.of(boolean_of(scene, UNION), None, 1, "another"), d)
        made.of(boolean_of(scene, "FixtureBoolIntersect"), None, 0, "")
        self.assertEqual(built, [len(d.acting.loop_vertices)])
        with mock.patch.object(booleans, "MAX_BUILT_CORNERS", 0):
            self.assertRegex(self.reason(UNION, twice), "^operand B: .* reach 0 face corners")

    def test_a_cancelled_one(self):
        class Stop(Exception):
            pass

        def check():
            raise Stop()
        scene = changed()
        made = booleans.Booleans(scene, None, INCH, [0], check, conv._base_mesh)
        with mock.patch.object(made, "_part", lambda i, place: booleans._Part(i, (), place, False)), \
                self.assertRaises(Stop):
            made.of(boolean_of(scene, UNION), None, 0, "")
        self.assertEqual(made.made, {})


if __name__ == "__main__":
    unittest.main()
