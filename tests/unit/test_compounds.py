# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests of a ProBoolean's stored result, no Blender: the reader's mesh and the nodes' against 3ds Max's own (the
sidecar tests/fixtures/compounds_helpers.mesh.jsonl), the interval it is valid for, a damaged one. No fixture holds an
invalid interval: the bytes of the fixture's Scene stream are changed in memory.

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
    _described, _oracle, _PKG, _world_points, cfb, conv, geometry, numpy, reader_scene, ROOT,
)
classids = importlib.import_module(_PKG + ".reader.classids")
lights = importlib.import_module(_PKG + ".convert.lights")

FIXTURE = os.path.join(ROOT, "tests", "fixtures", "compounds_helpers.max")
NAMES = ("FixtureProSubtract", "FixtureProMixed")
INCH = 0.0254
NEVER, FOREVER = (-1 << 31, -1 << 31), (-1 << 31, (1 << 31) - 1)
OUT_OF_DATE = "the ProBoolean's stored result is not valid at frame 0"
LINE = "compound: not built: " + OUT_OF_DATE


def sidecar():
    with open(FIXTURE[:-4] + ".mesh.jsonl", encoding="utf-8") as f:
        return {d["name"]: d for d in map(json.loads, f) if d["name"] in NAMES}


def base_of(scene, name):
    """(node, base object) indices of the node called name."""
    node = next(i for i in scene.walk() if scene.node(i).name == name)
    return node, scene.object_stack(scene.node(node).object).base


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


def written(name, cid, fmt, *values, at=0, inside=None):
    """An edit: values packed at byte at of chunk cid of name's base object, or of its chunk inside."""
    def edit(data, scene):
        chunk = scene.chunk(base_of(scene, name)[1])
        chunk = (chunk if inside is None else chunk.first(inside)).first(cid)
        struct.pack_into(fmt, data, chunk.payload_offset + at, *values)
    return edit


def renamed(name, cid, new):
    """An edit: chunk cid of name's base object under the id new, as if there were none."""
    def edit(data, scene):
        struct.pack_into("<H", data, scene.chunk(base_of(scene, name)[1]).first(cid).offset, new)
    return edit


def lines_of(desc, name):
    index = next(n.index for n in desc.nodes if n.name == name)
    return [r for i, r in desc.issues if i == index]


@unittest.skipIf(numpy is None, "numpy missing")
class Sidecar(unittest.TestCase):
    """Both ProBooleans of compounds_helpers are 3ds Max's own meshes of them."""

    @classmethod
    def setUpClass(cls):
        cls.want = sidecar()

    def test_the_stored_mesh(self):
        scene = changed()
        for name in NAMES:
            m, want = geometry.read_mesh(scene, base_of(scene, name)[1]), self.want[name]
            self.assertIsNotNone(m, name)
            faces = want["faces"]
            numpy.testing.assert_allclose(m.positions, want["verts"], rtol=0, atol=5.1e-6, err_msg=name)
            self.assertEqual(m.loop_vertices.reshape(-1, 3).tolist(), [f["v"] for f in faces], name)
            self.assertEqual(m.loop_totals.tolist(), [3] * len(faces), name)
            self.assertEqual((m.material_ids + 1).tolist(), [f["mat"] for f in faces], name)
            self.assertEqual(m.smoothing_groups.tolist(), [f["sg"] for f in faces], name)
            self.assertEqual((~m.hidden).reshape(-1, 3).astype(int).tolist(), [f["vis"] for f in faces], name)
            self.assertEqual(list(m.maps), [1], name)
            numpy.testing.assert_allclose(m.maps[1].uvw[m.maps[1].indices].reshape(-1, 3, 3), [f["uv"] for f in faces],
                                          rtol=0, atol=5.1e-6, err_msg=name)
            # what it passes up: everything, as an object left at object level with nothing selected
            self.assertEqual((m.subobject.level, m.subobject.soft), (geometry.OBJECT, None), name)

    def test_the_ids_are_those_of_the_nodes_material(self):
        ids = {name: sorted({f["mat"] for f in d["faces"]}) for name, d in self.want.items()}
        self.assertEqual(ids, {"FixtureProSubtract": [1, 2], "FixtureProMixed": [1]})

    def test_the_nodes(self):
        desc, oracle = _described(FIXTURE), _oracle(FIXTURE)
        self.assertNotIn("ProBoolean", desc.placeholders)
        seen = []
        for node, o in zip(desc.nodes, oracle["nodes"]):
            if o["base_class_name"] != "ProBoolean":
                continue
            seen.append(node.name)
            self.assertEqual((node.kind, node.class_name, lines_of(desc, node.name)), (conv.MESH, "ProBoolean", []))
            md, want = desc.meshes[node.mesh], self.want[node.name]
            faces = want["faces"]
            m = numpy.asarray(o["object_transform"]).reshape(4, 3)  # the node's transform with the object offset
            numpy.testing.assert_allclose(_world_points(node, md) / desc.meters,
                                          numpy.asarray(want["verts"]) @ m[:3] + m[3], atol=1e-3, err_msg=node.name)
            self.assertEqual(md.loop_vertices.reshape(-1, 3).tolist(), [f["v"] for f in faces], node.name)
            self.assertEqual((md.material_indices + 1).tolist(), [f["mat"] for f in faces], node.name)
            self.assertFalse(md.sharp_faces.any(), node.name)
            (uv_name, uv), = md.uv_layers
            self.assertEqual(uv_name, "UVMap", node.name)
            numpy.testing.assert_allclose(uv.reshape(-1, 3, 2), [[c[:2] for c in f["uv"]] for f in faces], atol=1e-5,
                                          err_msg=node.name)
        self.assertEqual(sorted(seen), sorted(NAMES))


@unittest.skipIf(numpy is None, "numpy missing")
class Interval(unittest.TestCase):
    """0x0130: the mesh is built only when it is valid at frame 0."""

    NAME = "FixtureProSubtract"

    def check_refused(self, *edits):
        """The node a placeholder with the line; the other ProBoolean built."""
        desc = conv.describe(changed(*edits), INCH)
        node = next(n for n in desc.nodes if n.name == self.NAME)
        self.assertEqual((node.kind, node.mesh, node.class_name), (conv.EMPTY, None, "ProBoolean"))
        self.assertEqual(desc.placeholders["ProBoolean"], 1)
        self.assertEqual(lines_of(desc, self.NAME), [LINE])
        self.assertEqual(next(n for n in desc.nodes if n.name == "FixtureProMixed").kind, conv.MESH)

    def test_not_at_frame_0(self):
        for interval in (NEVER, (1, 160), (-160, -1), (160, -160)):
            with self.subTest(interval=interval):
                self.check_refused(written(self.NAME, 0x0130, "<2i", *interval))

    def test_the_interval_comes_before_the_mesh(self):
        """A broken result that is not valid either: the interval's line, not the damage's."""
        broken = written(self.NAME, 0x0912, "<I", 57, inside=0x0150)
        self.check_refused(written(self.NAME, 0x0130, "<2i", *NEVER), broken)
        lines = lines_of(conv.describe(changed(broken), INCH), self.NAME)
        self.assertRegex(lines[0], "^geometry: .*bytes for 57 items")

    def test_at_frame_0(self):
        for interval in (FOREVER, (-160, 0), (0, 160)):
            with self.subTest(interval=interval):
                desc = conv.describe(changed(written(self.NAME, 0x0130, "<2i", *interval)), INCH)
                self.assertNotIn("ProBoolean", desc.placeholders)
                self.assertEqual(lines_of(desc, self.NAME), [])

    def test_without_an_interval_or_a_result(self):
        self.check_refused(renamed(self.NAME, 0x0130, 0x0131))
        self.check_refused(renamed(self.NAME, 0x0150, 0x0151))

    def test_an_object_that_is_no_container(self):
        def edit(data, scene):
            offset = scene.chunk(base_of(scene, self.NAME)[1]).offset + 2
            size, = struct.unpack_from("<I", data, offset)
            struct.pack_into("<I", data, offset, size & 0x7FFFFFFF)
        self.check_refused(edit)

    def test_an_interval_of_another_size(self):
        def two_chunks(data, scene):  # the 14 bytes of 0x0130: one of 2 bytes, then an empty one
            chunk = scene.chunk(base_of(scene, self.NAME)[1]).first(0x0130)
            struct.pack_into("<HIHHI", data, chunk.offset, 0x0130, 8, 0, 0x0131, 6)
        self.check_refused(two_chunks)


@unittest.skipIf(numpy is None, "numpy missing")
class Damaged(unittest.TestCase):
    """A result that is there but broken: a geometry error on its node, everything else as before."""

    NAME = "FixtureProMixed"

    def check_broken(self, reason, *edits):
        whole, desc = conv.describe(changed(), INCH), conv.describe(changed(*edits), INCH)
        lines = lines_of(desc, self.NAME)
        self.assertEqual(len(lines), 1, lines)
        self.assertRegex(lines[0], r"^geometry: object \d+ \(ProBoolean\): .*" + reason)
        self.assertEqual(desc.placeholders["ProBoolean"], 1)
        for a, b in zip(whole.nodes, desc.nodes):
            self.assertEqual(b.kind, conv.EMPTY if b.name == self.NAME else a.kind, b.name)

    def test_a_face_past_the_vertices(self):
        self.check_broken("vertex index 28 past the 28 items",
                          written(self.NAME, 0x0912, "<I", 28, at=4, inside=0x0150))

    def test_faces_cut_short(self):
        self.check_broken("bytes for 53 items", written(self.NAME, 0x0912, "<I", 53, inside=0x0150))

    def test_no_vertices_chunk(self):
        def edit(data, scene):
            result = scene.chunk(base_of(scene, self.NAME)[1]).first(0x0150)
            struct.pack_into("<H", data, result.first(0x0914).offset, 0x0915)
        self.check_broken("no 0914 chunk", edit)

    def test_a_result_that_is_no_container(self):
        def edit(data, scene):
            offset = scene.chunk(base_of(scene, self.NAME)[1]).first(0x0150).offset + 2
            size, = struct.unpack_from("<I", data, offset)
            struct.pack_into("<I", data, offset, size & 0x7FFFFFFF)
        self.check_broken("no 0x0150 geometry container", edit)

    def test_a_result_cut_short(self):
        def edit(data, scene):  # the last chunk of the result says it is longer than the result
            last = list(scene.chunk(base_of(scene, self.NAME)[1]).first(0x0150).children)[-1]
            struct.pack_into("<I", data, last.offset + 2, last.end - last.offset + 1000)
        self.check_broken("ends after its parent, 1000 bytes past", edit)

    def test_the_limits_of_a_mesh(self):
        for cap, value, reason in (("MAX_VERTICES", 27, "28 vertices, more than the 27"),
                                   ("MAX_LOOPS", 155, "156 face corners, more than the 155")):
            scene = changed()
            with mock.patch.object(geometry, cap, value), self.assertRaisesRegex(geometry.GeometryError, reason):
                geometry.read_mesh(scene, base_of(scene, self.NAME)[1])


@unittest.skipIf(numpy is None, "numpy missing")
class Uses(unittest.TestCase):
    """What takes the mesh: a carrier of no kind for the modifiers above, a mesh light."""

    def test_the_carrier(self):
        scene = changed()
        for name in NAMES:
            node, base = base_of(scene, name)
            carrier = conv._base_mesh(scene, conv.SceneDescription(INCH), base, node, [0], None)
            self.assertEqual((carrier.kind, carrier.order), (None, None), name)
            self.assertIs(carrier.hidden, carrier.data.hidden, name)  # what a TurboSmooth above joins

    def test_a_smooth_above_one(self):
        """The Smooth of FixtureBoolNested's operand put between FixtureProMixed's node and its ProBoolean: refused, as
        on any mesh of no known kind; the mesh stays."""
        def edit(data, scene):
            def point(at, old, new):  # reference old of object at made new
                chunk = scene.chunk(at)
                for refs in (chunk.first(0x2034), chunk.first(0x2035)):
                    for off in range(0, 0 if refs is None else refs.payload_size - 3, 4):
                        if struct.unpack_from("<I", data, refs.payload_offset + off)[0] == old:
                            struct.pack_into("<I", data, refs.payload_offset + off, new)
                            return
                raise AssertionError("object %d does not refer to %d" % (at, old))
            smooth = next(i for i in range(len(scene)) if scene.is_a(i, classids.SC_OSMODIFIER, classids.SMOOTH))
            derived = next(i for i in range(len(scene)) if smooth in scene.refs(i).values())
            node, base = base_of(scene, "FixtureProMixed")
            point(derived, scene.object_stack(derived).base, base)
            point(node, base, derived)
        desc = conv.describe(changed(edit), INCH)
        node = next(n for n in desc.nodes if n.name == "FixtureProMixed")
        self.assertEqual((node.kind, node.modifiers, node.applied), (conv.MESH, ("Smooth",), ()))
        self.assertEqual(lines_of(desc, node.name),
                         ["modifiers: Smooth not applied: the mesh below is of another kind (not measured)"])
        self.assertEqual(len(desc.meshes[node.mesh].positions), 28)

    def test_a_mesh_light_that_picks_one(self):
        name = "FixtureProSubtract"
        for edits, built in (((), True), ((written(name, 0x0130, "<2i", *NEVER),), False)):
            scene = changed(*edits)
            node, base = base_of(scene, name)
            found = conv._mesh_of(scene, conv.SceneDescription(INCH), scene.node(node).object, node, [0])
            values = {lights.MESH_OBJECT: scene.node(node).object}
            light = conv._emitter_mesh(scene, conv.SceneDescription(INCH), values, node, INCH, [0])
            if built:
                self.assertEqual((found[0], len(found[1].loop_starts)), (base, 56))
                # its area from the sidecar's triangles
                want = sidecar()[name]
                a, b, c = (numpy.asarray(want["verts"])[[f["v"][k] for f in want["faces"]]] for k in range(3))
                area = numpy.linalg.norm(numpy.cross(b - a, c - a), axis=1).sum() / 2 * INCH * INCH
                self.assertEqual((light[0], len(light[1].loop_starts), light[3:]), (base, 56, ((), ())))
                self.assertAlmostEqual(light[2], area, delta=area * 1e-5)
            else:
                self.assertEqual(found, lights.EMITTER_UNREAD % OUT_OF_DATE)
                self.assertEqual(light, found)


if __name__ == "__main__":
    unittest.main()
