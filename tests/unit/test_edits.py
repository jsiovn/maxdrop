# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests of maxdrop/reader/edits.py, the edits of Edit Mesh, Edit Poly, Edit Spline and the FFDs: no Blender. Every
node of stack_edits, the records of stack_emesh and stack_epoly_b and the FFD nodes of stack_deform and stack_ffd against the values
docs/FORMAT.md names, and synthetic chunks: cut short, a count past the chunk, an oversized record, a BitArray
longer than its chunk, a NaN, a leaf where a container belongs give EditError; a record not read here is kept.

    python -I -m unittest discover tests
"""
import importlib
import itertools
import math
import os
import struct
import sys
import types
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
STACK_EDITS = os.path.join(ROOT, "tests", "fixtures", "stack_edits.max")
STACK_DEFORM = os.path.join(ROOT, "tests", "fixtures", "stack_deform.max")
STACK_SELECT = os.path.join(ROOT, "tests", "fixtures", "stack_select.max")
STACK_EMESH = os.path.join(ROOT, "tests", "fixtures", "stack_emesh.max")
STACK_EPOLY_B = os.path.join(ROOT, "tests", "fixtures", "stack_epoly_b.max")
STACK_FFD = os.path.join(ROOT, "tests", "fixtures", "stack_ffd.max")

_PKG = "maxdrop_convert_test"  # the package the convert tests make: maxdrop/__init__.py (bpy) never runs
if _PKG not in sys.modules:
    _pkg = types.ModuleType(_PKG)
    _pkg.__path__ = [os.path.join(ROOT, "maxdrop")]
    sys.modules[_PKG] = _pkg
cfb = importlib.import_module(_PKG + ".reader.cfb")
chunks = importlib.import_module(_PKG + ".reader.chunks")
classids = importlib.import_module(_PKG + ".reader.classids")
scene = importlib.import_module(_PKG + ".reader.scene")
modifiers = importlib.import_module(_PKG + ".reader.modifiers")
edits = importlib.import_module(_PKG + ".reader.edits")
EditError = edits.EditError
MOD = classids.SC_OSMODIFIER
EDIT_CLASSES = {classids.EDIT_MESH: "Edit Mesh", classids.EDIT_POLY: "Edit Poly",
                classids.EDIT_SPLINE: "Edit Spline"}
CONSTANTS = (edits.Constant(0x0300, 2), edits.Constant(0x0320, 1), edits.Constant(0x0324, 27),
             edits.Constant(0x0328, 48))
ZERO = (0.0, 0.0, 0.0)


def _read(path):
    """{node name: [(class name, what the reader made)]} of every edit modifier and FFD 2x2x2 of a fixture, read
    while the file is open: the results are plain data."""
    out = {}
    with cfb.CompoundFile(path) as cf:
        s = scene.Scene.from_file(cf)
        reader = modifiers.Modifiers(s)
        for n in s.nodes():
            for m in reader.stack(n).modifiers:
                read = edits.CONTEXT_READERS.get((m.superclass, m.class_id))
                if read is not None:
                    out.setdefault(n.name, []).append((EDIT_CLASSES[m.class_id], read(m.context.data)))
                elif (m.superclass, m.class_id) == (MOD, classids.FFD_2X2X2):
                    out.setdefault(n.name, []).append(("FFD 2x2x2", edits.read_ffd(s.chunk(m.index))))
    return out


@unittest.skipUnless(os.path.exists(STACK_EPOLY_B), "no stack_epoly_b")
class TestStackEPolyB(unittest.TestCase):

    def test_transforms_that_moved_nothing(self):
        """3ds Max 2020's own records: a Transform with an empty 0x0238 left out, the other operations read."""
        with cfb.CompoundFile(STACK_EPOLY_B) as cf:
            s = scene.Scene.from_file(cf)
            stored = {n.name: [c for c in modifiers.Modifiers(s).stack(n).modifiers[0].context.data.children
                               if c.id == 0x0238] for n in s.nodes()}
            empty = {name: sum(not c.container and c.payload_size == 0 for c in found)
                     for name, found in stored.items()}
        self.assertEqual(empty, {"FixtureEPBNothing": 1, "FixtureEPBThenMove": 1, "FixtureEPBBetween": 3,
                                 "FixtureEPBRecords": 4, "FixtureEPBTriMesh": 1})
        read = {name: [op.op for op in found[0][1].operations] for name, found in _read(STACK_EPOLY_B).items()}
        self.assertEqual(read, {"FixtureEPBNothing": [], "FixtureEPBThenMove": [53], "FixtureEPBBetween": [11, 11, 53],
                                "FixtureEPBRecords": [11, 70, 69, 30], "FixtureEPBTriMesh": [53]})


@unittest.skipUnless(os.path.exists(STACK_EMESH), "no stack_emesh")
class TestStackEMesh(unittest.TestCase):
    """The records stack_emesh adds (docs/FORMAT.md, the Edit Mesh table)."""

    @classmethod
    def setUpClass(cls):
        cls.read = _read(STACK_EMESH)

    def records(self, name, kind, k=0):
        em = self.read[name][k][1]
        return [r for r in em.records if isinstance(r, kind)]

    def test_every_record_is_read(self):
        self.assertEqual(len(self.read), 19)
        for name, found in self.read.items():
            for cls, em in found:
                self.assertEqual(cls, "Edit Mesh", name)
                self.assertEqual([r for r in em.records if isinstance(r, edits.Unknown)], [], name)

    def test_vertices_deleted_and_hidden(self):
        self.assertEqual(self.records("FixtureEMVertDelete", edits.DeletedVertices),
                         [edits.DeletedVertices(edits.Bits(26, (13,)))])
        self.assertEqual(self.records("FixtureEMVertHide", edits.HiddenVertices),
                         [edits.HiddenVertices(edits.Bits(26, (17,)))])

    def test_face_remaps(self):
        (flip,) = self.records("FixtureEMFlip", edits.FaceRemaps)
        (face,) = flip.items
        self.assertEqual((face.face, face.corners, face.vertices[:2]), (14, 3, (14, 13)))  # corner 2: anything
        (maps,) = self.records("FixtureEMFlip", edits.MapFaceRemaps)
        self.assertEqual([(f.face, f.corners, f.vertices[:2]) for f in maps.items], [(14, 3, (23, 22))])
        (detach,) = self.records("FixtureEMDetach", edits.FaceRemaps)
        self.assertEqual(detach.items, (edits.FaceRemap(14, 7, (26, 27, 29)), edits.FaceRemap(15, 7, (29, 28, 26))))

    def test_map_vertex_set(self):
        (r,) = self.records("FixtureEMChamfer", edits.MapVerticesSet)
        self.assertEqual([it.vertex for it in r.items], [20])

    def test_vertex_weights(self):
        self.assertEqual(self.records("FixtureEMWeight", edits.VertexChannels),
                         [edits.VertexChannels(edits.Bits(2, (1,)))])
        (w,) = self.records("FixtureEMWeight", edits.VertexValues)
        self.assertEqual((w.channel, len(w.values), w.values[0], set(w.values[1:])), (1, 26, 2.0, {1.0}))

    def test_a_clone_from_nothing(self):
        (r,) = self.records("FixtureEMTess", edits.Clones)
        self.assertEqual([c.source for c in r.items], [-1, -1, -1])
        self.assertEqual(r.items[1].offset, (10.0, 5.0, 20.0))

    def test_made_faces_name_their_face(self):
        (r,) = self.records("FixtureEMChamfer", edits.MadeFaces)
        self.assertEqual([f.lead for f in r.items], [0, 42, 0, 16])


@unittest.skipUnless(os.path.exists(STACK_EDITS), "no stack_edits")
class TestStackEdits(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.read = _read(STACK_EDITS)

    def one(self, name, cls):
        (got,) = self.read[name]
        self.assertEqual(got[0], cls, name)
        return got[1]

    def test_every_node_parses(self):
        self.assertEqual(sorted(self.read), sorted(
            ["FixtureESplPlain", "FixtureESplKnot", "FixtureESplAdded", "FixtureESplKnotWide", "FixtureESplExtrude",
             "FixtureEMeshPlain", "FixtureEMeshVerts", "FixtureEMeshDelete", "FixtureEMeshCreate",
             "FixtureEMeshMatSG", "FixtureEMeshUVW", "FixtureEPolyPlain", "FixtureEPolyVerts", "FixtureEPolyExtrude",
             "FixtureEPolyTurbo"]))

    def test_edit_mesh_plain(self):
        self.assertEqual(self.one("FixtureEMeshPlain", "Edit Mesh"), edits.EditMesh(0, 0, 0, ()))

    def test_edit_mesh_moves(self):
        for name in ("FixtureEMeshVerts", "FixtureEMeshUVW"):
            em = self.one(name, "Edit Mesh")
            self.assertEqual((em.state, em.vertex_count, em.face_count), (4, 26, 48), name)
            moved = edits.Moves((edits.Move(0, (2.0, 3.0, 4.0)), edits.Move(25, (2.0, 3.0, 4.0))))
            self.assertEqual(em.records, (moved,) + CONSTANTS, name)

    def test_edit_mesh_delete(self):
        em = self.one("FixtureEMeshDelete", "Edit Mesh")
        self.assertEqual(em.records, (edits.DeletedFaces(edits.Bits(48, (4,))),) + CONSTANTS)

    def test_edit_mesh_material_and_smoothing(self):
        em = self.one("FixtureEMeshMatSG", "Edit Mesh")
        self.assertEqual(em.records[:2], (
            edits.AttributeChanges((edits.AttributeChange(4, 0x10, 192), edits.AttributeChange(5, 0x10, 192))),
            edits.SmoothingChanges((edits.SmoothingChange(4, 4, 4), edits.SmoothingChange(5, 4, 4)))))
        self.assertEqual(em.records[2:], CONSTANTS)  # value 192: the zero-based ID 6 (3ds Max's 7) shifted by 5

    def test_edit_mesh_create(self):
        em = self.one("FixtureEMeshCreate", "Edit Mesh")
        clones, faces = em.records[:2]
        self.assertEqual(clones, edits.Clones(tuple(edits.Clone(v, (0.0, 0.0, -5.0)) for v in (0, 3, 4))))
        (face,) = faces.items
        self.assertEqual((face.lead, face.vertices, face.smoothing, face.material, face.flags & 0xFFFF),
                         (0, (26, 27, 28), 2, 1, 3))  # group 2, ID 2 (zero-based 1)
        self.assertEqual(em.records[2:6], CONSTANTS)
        self.assertEqual(em.records[6:], (edits.MapVertices(((1.0, 0.0, 0.0), (1.0, 0.5, 0.0), (0.5, 0.5, 0.0))),
                                          edits.MapFaces(((27, 28, 29),))))

    def test_edit_poly_plain(self):
        ep = self.one("FixtureEPolyPlain", "Edit Poly")
        self.assertEqual(ep.operations, ())
        # the selections it keeps before them, empty: vertices, edges and faces of the box (26, 48, 24)
        with cfb.CompoundFile(STACK_EDITS) as cf:
            s = scene.Scene.from_file(cf)
            (node,) = [n for n in s.nodes() if n.name == "FixtureEPolyPlain"]
            (m,) = modifiers.Modifiers(s).stack(node).modifiers
            self.assertEqual([edits.read_edit_poly_selection(m.context.data, cid) for cid in (0x0200, 0x0210, 0x0220)],
                             [edits.Bits(26, ()), edits.Bits(48, ()), edits.Bits(24, ())])
            with self.assertRaisesRegex(edits.EditError, "0x0400 is not an Edit Poly selection"):
                edits.read_edit_poly_selection(m.context.data, 0x0400)

    def test_edit_poly_transform(self):
        for name in ("FixtureEPolyVerts", "FixtureEPolyTurbo"):
            (op,) = self.one(name, "Edit Poly").operations
            self.assertEqual((op.op, op.selection, op.unknown), (53, None, ()), name)
            self.assertEqual([(p.id, p.i32) for p in op.parameters], [(14, 0), (71, 0)], name)
            self.assertEqual(op.data.name, name)
            self.assertEqual(len(op.data.offsets), 26, name)
            moved = {k: v for k, v in enumerate(op.data.offsets) if v != ZERO}
            self.assertEqual(moved, {0: (2.0, 3.0, 4.0), 25: (2.0, 3.0, 4.0)}, name)

    def test_edit_poly_extrude(self):
        (op,) = self.one("FixtureEPolyExtrude", "Edit Poly").operations
        self.assertEqual((op.op, op.selection, op.data, op.unknown), (41, edits.Bits(24, (1,)), None, ()))
        p = {x.id: x for x in op.parameters}
        self.assertEqual(list(p), [37, 36, 120])
        self.assertEqual((p[37].f32, p[36].i32, p[120].f32), (5.0, 0, 1.0))

    def test_edit_spline_records(self):
        plain = self.one("FixtureESplPlain", "Edit Spline")
        self.assertEqual((plain.state, plain.inputs, len(plain.maps)), (0, 1, 1))
        self.assertEqual(plain.maps[0], tuple(edits.SplineRecord(0, k, ZERO, 0) for k in range(12)))
        for name in ("FixtureESplKnot", "FixtureESplKnotWide", "FixtureESplExtrude"):
            es = self.one(name, "Edit Spline")
            self.assertEqual((es.state, es.inputs, len(es.maps)), (4, 1, 1), name)
            self.assertEqual(es.maps[0], tuple(edits.SplineRecord(0, k, (3.0, 4.0, 0.0) if k in (3, 4, 5) else ZERO, 0)
                                               for k in range(12)), name)
            (spline,) = es.stored  # the moved knot, as of the edit
            self.assertEqual(spline.knots[1].point, (-12.0, 14.0, 0.0), name)

    def test_edit_spline_topology(self):
        es = self.one("FixtureESplAdded", "Edit Spline")
        self.assertEqual(es.maps, (tuple(edits.SplineRecord(-1, -1, ZERO, 0) for _k in range(12)),))
        self.assertEqual([(len(sp.knots), sp.closed) for sp in es.stored], [(4, True), (4, True)])
        self.assertEqual(es.stored[0].knots[0].point, (15.0, 10.0, 0.0))  # width 30, as when it was outlined
        self.assertTrue(math.isclose(es.stored[1].knots[0].point[0], 12.0, abs_tol=1e-4))


@unittest.skipUnless(os.path.exists(STACK_DEFORM), "no stack_deform")
class TestStackDeform(unittest.TestCase):
    def test_ffd_points(self):
        read = _read(STACK_DEFORM)
        ffd = {name: got[0][1] for name, got in read.items()}
        self.assertEqual(sorted(ffd), sorted(["FixtureFFDPointsUVW", "FixtureFFDPointsTurbo", "FixtureFFDLatticeUVW",
                                              "FixtureFFDLatticeTurbo", "FixtureFFDSharedA", "FixtureFFDSharedB"]))
        rest = [(float(i >> 2 & 1), float(i >> 1 & 1), float(i & 1)) for i in range(8)]
        for name, points in ffd.items():
            self.assertEqual(len(points), 8, name)
        points = ffd["FixtureFFDPointsUVW"]
        self.assertEqual(points[1:7], tuple(rest[1:7]))
        for got, want in ((points[0], (-0.15, -0.1, 0.0)), (points[7], (1.1, 1.0, 1.25))):
            self.assertTrue(all(math.isclose(g, w, abs_tol=1e-6) for g, w in zip(got, want)), got)
        self.assertEqual(ffd["FixtureFFDPointsTurbo"], points)
        self.assertEqual(ffd["FixtureFFDSharedA"], ffd["FixtureFFDSharedB"])  # one modifier
        moved = [i for i, p in enumerate(ffd["FixtureFFDLatticeUVW"]) if p != rest[i]]
        self.assertEqual(moved, [5])


@unittest.skipUnless(os.path.exists(STACK_FFD), "no stack_ffd")
class TestStackFFD(unittest.TestCase):
    """FFD 3x3x3's 27 and 4x4x4's 64 points, z fastest (docs/FORMAT.md "The FFD family"); the moves of
    tools/fixtures/stack_ffd.ms in lattice coordinates (its box 20 on every axis)."""

    def test_ffd_points(self):
        counts = {classids.FFD_3X3X3: 3, classids.FFD_4X4X4: 4}
        read = {}
        with cfb.CompoundFile(STACK_FFD) as cf:
            s = scene.Scene.from_file(cf)
            reader = modifiers.Modifiers(s)
            for n in s.nodes():
                for m in reader.stack(n).modifiers:
                    if m.superclass == MOD and m.class_id in counts:
                        read[n.name] = counts[m.class_id], edits.read_ffd(s.chunk(m.index), counts[m.class_id] ** 3)
        self.assertEqual(sorted(read), ["FixtureFFD3Lattice", "FixtureFFD3Points", "FixtureFFD3Turbo",
                                        "FixtureFFD4Lattice", "FixtureFFD4Points"])
        for name, moves in {"FixtureFFD3Points": {26: (0.1, 0.05, 0.2), 13: (0.0, 0.15, -0.1)},
                            "FixtureFFD4Points": {63: (0.1, 0.05, 0.2), 25: (0.0, 0.15, -0.1)}}.items():
            m, points = read[name]
            self.assertEqual(len(points), m ** 3)
            for k, p in enumerate(points):
                i, j, kk = k // (m * m), k // m % m, k % m
                want = tuple(r / (m - 1) + d for r, d in zip((i, j, kk), moves.get(k, (0.0, 0.0, 0.0))))
                self.assertTrue(all(math.isclose(g, w, abs_tol=1e-6) for g, w in zip(p, want)), (name, k, p))
        with cfb.CompoundFile(STACK_FFD) as cf:
            s = scene.Scene.from_file(cf)
            n = next(n for n in s.nodes() if n.name == "FixtureFFD3Points")
            with self.assertRaisesRegex(EditError, "^0x0200 of 324 bytes for 8 points$"):
                edits.read_ffd(s.chunk(modifiers.Modifiers(s).stack(n).modifiers[0].index))  # bottom first


def leaf(cid, payload=b""):
    return struct.pack("<HI", cid, 6 + len(payload)) + payload


def node(cid, *children):
    body = b"".join(children)
    return struct.pack("<HI", cid, (6 + len(body)) | 0x80000000) + body


def chunk(data):
    return chunks.index(data)[0]


def u32(v):
    return struct.pack("<I", v)


def bitarray(count, payload):
    return leaf(0x2700, u32(count) + payload)


def mesh(*records, counts=(26, 48)):
    return chunk(node(0x2512, leaf(0x2740, u32(4)), node(0x4000, leaf(0x0100, u32(counts[0])),
                                                         leaf(0x0110, u32(counts[1])), *records)))


def moves(*items, count=None):
    body = b"".join(struct.pack("<I3f", v, *xyz) for v, xyz in items)
    return leaf(0x0140, u32(len(items) if count is None else count) + body)


def poly(*records):
    return chunk(node(0x2512, node(0x0200, bitarray(26, bytes(4))), leaf(0x0240), *records))


def operation(op, *params, selection=leaf(0x0400), data=None):
    parts = [leaf(0x0230, u32(op)), node(0x0234, node(0x0600, selection, *(leaf(0x0410, u32(i) + raw)
                                                                            for i, raw in params)))]
    if data is not None:
        parts.append(data)
    return b"".join(parts)


def spline_knots(n):
    return node(0x1010, leaf(0x2900, u32(n)), leaf(0x2904, u32(0)),
                leaf(0x290A, b"".join(struct.pack("<iif9fI", 3, 0, 0.25, *([float(k)] * 9), 0) for k in range(n))),
                leaf(0x290D, u32(1)))


def spline(records, stored=(4,)):
    body = b"".join(struct.pack("<ii3fI", s, v, *xyz, 0) for s, v, xyz in records)
    mapped = node(0x1030, leaf(0x1000, u32(1)), node(0x1010, leaf(0x1010, u32(len(records)) + body)))
    return chunk(node(0x2512, node(0x1000, leaf(0x1020, u32(4)), mapped,
                                   node(0x1040, *(spline_knots(n) for n in stored), leaf(0x1050, u32(6))))))


def ffd(payload):
    return chunk(node(0x0018, leaf(0x2000, u32(1)), leaf(0x0200, payload)))


NAN = float("nan")


class TestSynthetic(unittest.TestCase):
    def test_mesh_records_round_trip(self):
        em = edits.read_edit_mesh(mesh(moves((1, (1.0, 2.0, 3.0))), node(0x0270, bitarray(48, b"\x01" + bytes(5))),
                                       leaf(0x0999, b"\x01\x02"), node(0x0400, bitarray(26, b"\x03" + bytes(3))),
                                       node(0x0410, leaf(0x0001))))
        self.assertEqual(em.records, (edits.Moves((edits.Move(1, (1.0, 2.0, 3.0)),)),
                                      edits.DeletedFaces(edits.Bits(48, (0,))), edits.Unknown(0x0999, 2),
                                      edits.Selection(0x0400, edits.Bits(26, (0, 1))), edits.Unknown(0x0410, 6)))
        remap = struct.pack("<5I", 3, 5, 1, 0xFFFFFFFF, 2)
        em = edits.read_edit_mesh(mesh(leaf(0x0130, u32(1) + struct.pack("<i3f", -1, 1.0, 2.0, 3.0)),
                                       leaf(0x0210, u32(1) + remap), leaf(0x033B, u32(1) + remap),
                                       leaf(0x0330, u32(1) + struct.pack("<I3f", 4, 0.5, 0.25, 0.0)),
                                       node(0x0170, bitarray(26, b"\x04" + bytes(3))),
                                       node(0x0340, bitarray(2, b"\x02")),
                                       leaf(0x0360, u32(1) + struct.pack("<2f", 1, 2)),
                                       node(0x0430, bitarray(26, b"\x00\x01" + bytes(2)))))
        self.assertEqual(em.records, (
            edits.Clones((edits.Clone(-1, (1.0, 2.0, 3.0)),)),
            edits.FaceRemaps((edits.FaceRemap(3, 5, (1, 0xFFFFFFFF, 2)),)),
            edits.MapFaceRemaps((edits.FaceRemap(3, 5, (1, 0xFFFFFFFF, 2)),)),
            edits.MapVerticesSet((edits.MapVertexSet(4, (0.5, 0.25, 0.0)),)),
            edits.DeletedVertices(edits.Bits(26, (2,))), edits.VertexChannels(edits.Bits(2, (1,))),
            edits.VertexValues(1, (1.0, 2.0)), edits.HiddenVertices(edits.Bits(26, (8,)))))

    def test_bits_past_the_count_are_ignored_and_trailing_bytes_allowed(self):
        em = edits.read_edit_mesh(mesh(node(0x0270, bitarray(3, b"\xff\xff"))))
        self.assertEqual(em.records, (edits.DeletedFaces(edits.Bits(3, (0, 1, 2))),))

    def test_mesh_damage(self):
        good = struct.pack("<I3f", 0, 1.0, 2.0, 3.0)
        cases = {
            "cut short": mesh(leaf(0x0140, u32(2) + good)),
            "count past the chunk": mesh(moves((0, (1.0, 2.0, 3.0)), count=1000000)),
            "oversized": mesh(leaf(0x0140, u32(1) + good + b"\x00")),
            "no count": mesh(leaf(0x0140, b"\x01\x00")),
            "nan": mesh(moves((0, (NAN, 0.0, 0.0)))),
            "nan map vertex": mesh(leaf(0x0334, u32(1) + struct.pack("<3f", 0.0, NAN, 0.0))),
            "bits past the chunk": mesh(node(0x0270, bitarray(48, bytes(5)))),
            "bits without a count": mesh(node(0x0270, leaf(0x2700, b"\x01"))),
            "deleted faces as a leaf": mesh(leaf(0x0270, bytes(10))),
            "deleted vertices as a leaf": mesh(leaf(0x0170, bytes(10))),
            "hidden vertices without bits": mesh(node(0x0430, leaf(0x0001))),
            "remap cut short": mesh(leaf(0x0210, u32(1) + bytes(16))),
            "map remap oversized": mesh(leaf(0x033B, u32(1) + bytes(21))),
            "nan map vertex set": mesh(leaf(0x0330, u32(1) + struct.pack("<I3f", 0, NAN, 0.0, 0.0))),
            "vertex values of 6 bytes": mesh(leaf(0x0360, bytes(6))),
            "vertex values without a channel": mesh(leaf(0x0360, b"\x01")),
            "nan vertex value": mesh(leaf(0x0360, u32(1) + struct.pack("<f", NAN))),
            "deleted faces without bits": mesh(node(0x0270, leaf(0x0001))),
            "record as a container": mesh(node(0x0140, leaf(0x0001))),
            "constant of 5 bytes": mesh(leaf(0x0300, bytes(5))),
            "no counts": chunk(node(0x2512, node(0x4000, leaf(0x0100, u32(1))))),
            "no edit": chunk(node(0x2512, leaf(0x2740, u32(4)))),
            "a leaf": chunk(leaf(0x2512)),
            "a damaged tree": chunk(node(0x2512, struct.pack("<HI", 0x4000, 400) + b"ab")),
        }
        for why, data in cases.items():
            with self.subTest(why), self.assertRaises(EditError):
                edits.read_edit_mesh(data)
        with self.assertRaises(EditError):
            edits.read_edit_mesh(None)

    def test_edit_error_is_a_chunk_error(self):
        self.assertTrue(issubclass(EditError, chunks.ChunkError))

    def test_poly_operations(self):
        offsets = struct.pack("<6f", 1.0, 2.0, 3.0, 0.0, 0.0, 0.0)
        data = node(0x0238, leaf(0x12C3, u32(2)), leaf(0x12C4, offsets), leaf(0x12C5, "Box".encode("utf-16-le")))
        ep = edits.read_edit_poly(poly(operation(53, (14, u32(0)), data=data), leaf(0x0999, b"z"),
                                       operation(41, (37, struct.pack("<f", 2.5)),
                                                 selection=node(0x0400, bitarray(6, b"\x05")))))
        first, second = ep.operations
        self.assertEqual((first.op, first.data, first.unknown), (53, edits.NodeData(((1.0, 2.0, 3.0), ZERO), "Box"),
                                                                  (edits.Unknown(0x0999, 1),)))
        self.assertEqual((second.op, second.selection, second.parameters[0].f32), (41, edits.Bits(6, (0, 2)), 2.5))
        self.assertIsNone(second.data)

    def test_poly_selections(self):
        """Read one at a time, on demand: read_edit_poly skips them, a damaged one included."""
        bad = node(0x0220, bitarray(9, b""))  # 9 bits in one byte
        data = chunk(node(0x2512, node(0x0200, bitarray(6, b"")), bad,
                          operation(53, (14, u32(0)), selection=node(0x0400, bitarray(6, b""))),
                          node(0x0210, bitarray(6, b""))))
        self.assertEqual(len(edits.read_edit_poly(data).operations), 1)
        self.assertEqual(edits.read_edit_poly_selection(data, 0x0200), edits.Bits(6, (0, 2)))
        self.assertIsNone(edits.read_edit_poly_selection(data, 0x0210))  # after the operations: not the modifier's
        with self.assertRaises(EditError):
            edits.read_edit_poly_selection(data, 0x0220)
        self.assertIsNone(edits.read_edit_poly_selection(chunk(node(0x2512, node(0x0220, leaf(0x0999, b"z")))), 0x0220))

    def test_poly_parameter_values(self):
        p = edits.Parameter(7, struct.pack("<f", NAN))
        with self.assertRaises(EditError):
            p.f32
        with self.assertRaises(EditError):
            edits.Parameter(7, b"\x00\x00").i32
        self.assertEqual(edits.Parameter(7, struct.pack("<i", -3)).i32, -3)

    def test_poly_transform_that_moved_nothing(self):
        """An empty 0x0238: a Transform that has one is left out, another operation keeps its record."""
        empty = leaf(0x0238, b"")
        moved = node(0x0238, leaf(0x12C3, u32(1)), leaf(0x12C4, struct.pack("<3f", 1.0, 2.0, 3.0)))
        self.assertEqual(edits.read_edit_poly(poly(operation(53, data=empty))), edits.EditPoly(()))
        got = edits.read_edit_poly(poly(operation(53, data=empty), operation(53, data=moved),
                                        operation(11, (26, u32(1)), data=empty), operation(53, data=empty),
                                        operation(53))).operations
        self.assertEqual([op.op for op in got], [53, 11, 53])
        self.assertEqual([op.data for op in got],
                         [edits.NodeData(((1.0, 2.0, 3.0),), None), edits.NodeData(None, None), None])
        # node data that holds something else is not a transform that moved nothing
        (op,) = edits.read_edit_poly(poly(operation(53, data=node(0x0238, leaf(0x0999, b"z"))))).operations
        self.assertEqual(op.data, edits.NodeData(None, None))
        # the place an error names is the one in the file, the transforms left out counted
        with self.assertRaisesRegex(EditError, "^operation 1 has two node data records$"):
            edits.read_edit_poly(poly(operation(53, data=empty), operation(53, data=empty) + moved))

    def test_poly_node_data_as_a_leaf(self):
        for op, what in ((53, "Transform"), (999, "id 999")):
            with self.assertRaisesRegex(EditError, "^operation 1 \\(%s\\): node data of 4 bytes that is not a "
                                                   "container$" % what):
                edits.read_edit_poly(poly(operation(41), operation(op, data=leaf(0x0238, bytes(4)))))

    def test_poly_damage(self):
        offsets = struct.pack("<3f", 1.0, 2.0, 3.0)
        cases = {
            "offsets past the chunk": operation(53, data=node(0x0238, leaf(0x12C3, u32(1000)), leaf(0x12C4, offsets))),
            "offsets oversized": operation(53, data=node(0x0238, leaf(0x12C3, u32(1)), leaf(0x12C4, offsets * 2))),
            "nan offset": operation(53, data=node(0x0238, leaf(0x12C3, u32(1)),
                                                  leaf(0x12C4, struct.pack("<3f", 0.0, 0.0, NAN)))),
            "offsets without a count": operation(53, data=node(0x0238, leaf(0x12C4, offsets))),
            "node data as a leaf": operation(11, data=leaf(0x0238, bytes(4))),
            "parameter cut short": leaf(0x0230, u32(53)) + node(0x0234, node(0x0600, leaf(0x0400),
                                                                              leaf(0x0410, b"\x0e\x00"))),
            "parameters as a leaf": leaf(0x0230, u32(53)) + leaf(0x0234, bytes(8)),
            "no parameter list": leaf(0x0230, u32(53)) + node(0x0234, leaf(0x0001)),
            "operation id of 2 bytes": leaf(0x0230, b"\x35\x00"),
            "selection past the chunk": operation(41, selection=node(0x0400, bitarray(64, b"\x01"))),
            "two parameter records": operation(53, (14, u32(0))) + node(0x0234, node(0x0600, leaf(0x0400))),
        }
        for why, records in cases.items():
            with self.subTest(why), self.assertRaises(EditError):
                edits.read_edit_poly(poly(records))

    def test_spline(self):
        es = edits.read_edit_spline(spline([(0, 0, (1.0, 2.0, 3.0)), (-1, -1, ZERO)], stored=(4, 2)))
        self.assertEqual((es.state, es.inputs), (4, 1))
        self.assertEqual(es.maps, ((edits.SplineRecord(0, 0, (1.0, 2.0, 3.0), 0),
                                    edits.SplineRecord(-1, -1, ZERO, 0)),))
        self.assertEqual([len(sp.knots) for sp in es.stored], [4, 2])
        bare = edits.read_edit_spline(chunk(node(0x2512, node(0x1000, leaf(0x1020, u32(0))))))
        self.assertEqual(bare, edits.EditSpline(0, None, (), None))

    def test_spline_damage(self):
        record = struct.pack("<ii3fI", 0, 0, 0.0, 0.0, 0.0, 0)
        def with_map(payload):
            return chunk(node(0x2512, node(0x1000, node(0x1030, leaf(0x1000, u32(1)),
                                                             node(0x1010, leaf(0x1010, payload))))))
        bad_knot = node(0x1010, leaf(0x2900, u32(1)), leaf(0x290A, struct.pack("<iif9fI", 9, 0, 0.0, *([0.0] * 9), 0)))
        cases = {
            "count past the chunk": with_map(u32(1000) + record),
            "cut short": with_map(u32(2) + record),
            "nan offset": with_map(u32(1) + struct.pack("<ii3fI", 0, 0, NAN, 0.0, 0.0, 0)),
            "no input count": chunk(node(0x2512, node(0x1000, node(0x1030, node(0x1010))))),
            "map list as a leaf": chunk(node(0x2512, node(0x1000, node(0x1030, leaf(0x1000, u32(1)),
                                                                        leaf(0x1010, u32(0)))))),
            "a bad stored spline": chunk(node(0x2512, node(0x1000, node(0x1040, spline_knots(4), bad_knot)))),
            "stored knots past the chunk": chunk(node(0x2512, node(0x1000, node(0x1040, node(
                0x1010, leaf(0x2900, u32(100000)), leaf(0x290A, bytes(52)), leaf(0x290D, u32(1))))))),
            "no edit": chunk(node(0x2512, leaf(0x1020, u32(0)))),
        }
        for why, data in cases.items():
            with self.subTest(why), self.assertRaises(EditError):
                edits.read_edit_spline(data)

    def test_ffd(self):
        rest = [(float(i >> 2 & 1), float(i >> 1 & 1), float(i & 1)) for i in range(8)]
        self.assertEqual(edits.read_ffd(ffd(b"".join(struct.pack("<3f", *p) for p in rest))), tuple(rest))
        self.assertEqual(len(edits.read_ffd(ffd(bytes(27 * 12)), 27)), 27)
        self.assertEqual(len(edits.read_ffd(ffd(bytes(64 * 12)), 64)), 64)
        with self.assertRaisesRegex(EditError, "^0x0200 of 96 bytes for 27 points$"):
            edits.read_ffd(ffd(bytes(96)), 27)
        for why, data in {"cut short": ffd(bytes(95)), "oversized": ffd(bytes(108)),
                          "nan": ffd(struct.pack("<3f", NAN, 0.0, 0.0) + bytes(84)),
                          "no points": chunk(node(0x0018, leaf(0x2000, u32(1)))),
                          "a leaf": chunk(leaf(0x0018, bytes(96)))}.items():
            with self.subTest(why), self.assertRaises(EditError):
                edits.read_ffd(data)

    def test_item_cap(self):
        """One read makes at most MAX_ITEMS records, items, set bits and offsets; the budget is per read."""
        saved = edits.MAX_ITEMS
        edits.MAX_ITEMS = 8  # every chunk of a list, the two counts included, is one
        try:
            five = moves(*((k, (0.0, 0.0, 0.0)) for k in range(5)))
            self.assertEqual(len(edits.read_edit_mesh(mesh(five)).records[0].items), 5)  # 2 counts, 1 record, 5 items
            self.assertEqual(len(edits.read_edit_mesh(mesh(five)).records[0].items), 5)  # a fresh budget
            cases = {
                "items": (edits.read_edit_mesh, mesh(moves(*((k, ZERO) for k in range(6))))),
                "records": (edits.read_edit_mesh, mesh(*(leaf(0x0999) for _k in range(7)))),
                "set bits": (edits.read_edit_mesh, mesh(node(0x0270, bitarray(8, bytes([0xFF]))))),
                "vertex values": (edits.read_edit_mesh, mesh(leaf(0x0360, u32(1) + bytes(24)))),
                "offsets": (edits.read_edit_poly, poly(operation(53, data=node(
                    0x0238, leaf(0x12C3, u32(6)), leaf(0x12C4, bytes(72)))))),
                "parameters": (edits.read_edit_poly, poly(operation(53, *((k, u32(0)) for k in range(6))))),
                "spline records": (edits.read_edit_spline, spline([(0, k, ZERO) for k in range(9)], stored=())),
            }
            for why, (read, data) in cases.items():
                with self.subTest(why), self.assertRaises(EditError):
                    read(data)
            self.assertEqual(edits.read_edit_mesh(mesh(node(0x0270, bitarray(8, bytes([0x0F]))))).records[0].bits,
                             edits.Bits(8, (0, 1, 2, 3)))
        finally:
            edits.MAX_ITEMS = saved

    def test_poly_unknown_parameter_chunks(self):
        """In 0x0600, 0x0440 and 0x0450 are known and skipped; any other chunk is kept on the operation."""
        params = node(0x0234, node(0x0600, leaf(0x0400), leaf(0x0410, u32(14) + u32(0)), node(0x0440, leaf(0x0500)),
                                   leaf(0x0450, u32(4)), leaf(0x0460, b"ab")))
        (op,) = edits.read_edit_poly(poly(leaf(0x0230, u32(53)) + params)).operations
        self.assertEqual(([p.id for p in op.parameters], op.unknown), ([14], (edits.Unknown(0x0460, 2),)))


class TestEditPolyOperations(unittest.TestCase):

    def test_the_ids_of_docs_format(self):
        """EDIT_POLY_OPERATIONS holds every id of docs/FORMAT.md's Edit Poly table and no other."""
        with open(os.path.join(ROOT, "docs", "FORMAT.md"), encoding="utf-8") as f:
            lines = f.read().split("| Id | Operation | Source | Id | Operation | Source |", 1)[1].splitlines()[2:]
        ids = set()
        for line in itertools.takewhile(lambda s: s.startswith("|"), lines):
            for cell in line.split("|")[1::3]:
                ids.update(int(v) for v in cell.split(",") if v.strip())
        self.assertEqual(sorted(edits.EDIT_POLY_OPERATIONS), sorted(ids))
        self.assertEqual(len(set(edits.EDIT_POLY_OPERATIONS.values())), len(ids))

    def test_names(self):
        names = edits.EDIT_POLY_OPERATIONS
        self.assertEqual([names[k] for k in (11, 30, 41, 53, 69, 70)],
                         ["Delete Face", "Flip Face", "Extrude Face", "Transform", "Set Smooth", "Set Material"])


if __name__ == "__main__":
    unittest.main()
