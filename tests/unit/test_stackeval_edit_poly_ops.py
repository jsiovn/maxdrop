# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests of maxdrop/convert/stackeval/edit_poly.py beside test_stackeval_edit_poly.py: the records stack_epoly proves
(transforms, set material, set smoothing, flip, delete, an extrude and a material on an empty selection, hiding)
against 3ds Max's own meshes (tests/fixtures/stack_epoly.eval.jsonl: the modifier's polygons under "poly", its
triangles under "eval", map channel 1 under "maps"), and stack_epoly_b's, among transforms that moved nothing; each
record's guards on synthetic per-node data. No Blender.

    python -I -m unittest discover tests
"""
import os
import struct
import sys
import types
import unittest

_TESTS = "maxdrop_unit_tests"  # tests/unit as a package: its files share their support modules, alone or under discover
if _TESTS not in sys.modules:
    _tests = types.ModuleType(_TESTS)
    _tests.__path__ = [os.path.dirname(os.path.abspath(__file__))]
    sys.modules[_TESTS] = _tests
from maxdrop_unit_tests.stackeval_support import (  # noqa: E402 (after the loader)
    conv, edit_mesh, edit_poly, edit_poly_data, edit_poly_modifier, edits_poly_nodes, EPOLY, EPOLY_B,
    EPOLY_B_SIDECAR, EPOLY_SIDECAR, geometry, mesh, numpy, poly_operation, sidecar, stackeval, u32,
)

NODES = ["FixtureEPTwoMoves", "FixtureEPEdgeMove", "FixtureEPFaceMove", "FixtureEPRotate", "FixtureEPScale",
         "FixtureEPEmptyExtrude", "FixtureEPEmptyMat", "FixtureEPMatID", "FixtureEPSmooth", "FixtureEPClearSmooth",
         "FixtureEPFlip", "FixtureEPHide", "FixtureEPHideVert", "FixtureEPDelete", "FixtureEPDeleteMove",
         "FixtureEPDeleteKeep", "FixtureEPMatMove"]
NODES_B = ["FixtureEPBNothing", "FixtureEPBThenMove", "FixtureEPBBetween", "FixtureEPBRecords"]  # on an Editable Poly
TRIMESH_B = "FixtureEPBTriMesh"
# vertices against 3ds Max's: equal but where the sidecar's 7 significant digits round them (FixtureEPRotate's turned
# coordinates of 10 to 20: 4.6e-6 file units, as the probe of maxdrop-8gz.5.5 measured)
TOLERANCE = {"FixtureEPRotate": 5e-6}
VERTEX_TOLERANCE = 1e-6


@unittest.skipIf(numpy is None, "numpy missing")
@unittest.skipUnless(os.path.exists(EPOLY) and os.path.exists(EPOLY_SIDECAR), "no stack_epoly")
class StackEPoly(unittest.TestCase):
    path, sidecar_path, nodes = EPOLY, EPOLY_SIDECAR, NODES

    @classmethod
    def setUpClass(cls):
        cls.side = sidecar(cls.sidecar_path)
        cls.out = {}
        for name, m, data in edits_poly_nodes(cls.path):
            if name == TRIMESH_B:
                continue
            c = stackeval.of_base(data, stackeval.EDITABLE_POLY)
            cls.out[name] = (c, edit_poly.evaluate(None, m, c))

    def test_the_nodes(self):
        self.assertEqual(sorted(self.out), sorted(self.nodes))

    def test_every_node_is_applied_on_3ds_max_s_polygons(self):
        for name, (c, (out, notes)) in self.out.items():
            self.assertEqual(c.order, stackeval.POLYGONS, name)
            self.assertEqual(notes, (), name)
            self.assertEqual((out.order, out.kind, out.groups_native),
                             (stackeval.POLYGONS, stackeval.EDITABLE_POLY, True), name)
            d = out.data
            self.assertEqual((d.stored_vertices, d.stored_faces), (len(d.positions), len(d.loop_starts)), name)

    def test_the_polygons_equal_3ds_max_s(self):
        for name, (_c, (out, _)) in self.out.items():
            poly, d = self.side[name]["poly"], out.data
            got = numpy.split(d.loop_vertices, d.loop_starts[1:])
            self.assertEqual([f.tolist() for f in got], poly["faces"], name)
            self.assertEqual(d.smoothing_groups.tolist(), poly["sg"], name)
            self.assertEqual((d.material_ids + 1).tolist(), poly["mat"], name)  # the sidecar's are one-based
            self.assertEqual(d.positions.shape, (len(poly["verts"]), 3), name)
            off = float(numpy.abs(d.positions - numpy.asarray(poly["verts"])).max())
            self.assertLessEqual(off, TOLERANCE.get(name, VERTEX_TOLERANCE), name)

    def test_the_triangles_equal_3ds_max_s(self):
        """3ds Max cuts each polygon along its stored diagonals, as they stand (a flipped polygon's too): the
        triangles, their groups and IDs and map channel 1 per corner equal the sidecar's eval and maps."""
        for name, (_c, (out, _)) in self.out.items():
            want, uv = self.side[name]["eval"], self.side[name]["maps"]["1"]
            tris = edit_mesh._triangles(numpy, out.data, out.diagonals)
            self.assertEqual(tris.loop_vertices.reshape(-1, 3).tolist(), want["faces"], name)
            self.assertEqual(tris.smoothing_groups.tolist(), want["sg"], name)
            self.assertEqual((tris.material_ids + 1).tolist(), want["mat"], name)
            ch = tris.maps[1]
            self.assertEqual(len(ch.uvw), len(uv["verts"]), name)  # unused map vertices go after a delete
            self.assertEqual(ch.indices.reshape(-1, 3).tolist(), uv["faces"], name)
            self.assertLessEqual(float(numpy.abs(ch.uvw - numpy.asarray(uv["verts"])).max()), 1e-6, name)

    def test_the_base_is_left_as_it_was(self):
        for name, m, data in edits_poly_nodes(self.path):
            if name in ("FixtureEPFlip", "FixtureEPDeleteMove", "FixtureEPMatID", "FixtureEPSmooth",
                        "FixtureEPBBetween", "FixtureEPBRecords"):
                before = [a.copy() for a in (data.positions, data.loop_vertices, data.smoothing_groups,
                                             data.material_ids, data.maps[1].indices)]
                edit_poly.evaluate(None, m, stackeval.of_base(data, stackeval.EDITABLE_POLY))
                after = (data.positions, data.loop_vertices, data.smoothing_groups, data.material_ids,
                         data.maps[1].indices)
                self.assertTrue(all((a == b).all() for a, b in zip(before, after)), name)

    def test_the_scene_description(self):
        nodes = {n.name: n for n in conv.read(self.path).nodes if n.name in self.nodes}
        for name in self.nodes:
            self.assertEqual((nodes[name].applied, nodes[name].modifiers), (("Edit Poly",), ()), name)


@unittest.skipUnless(os.path.exists(EPOLY_B) and os.path.exists(EPOLY_B_SIDECAR), "no stack_epoly_b")
class StackEPolyB(StackEPoly):
    """Transforms that moved nothing, alone and among the other records: every check of StackEPoly on their nodes."""
    path, sidecar_path, nodes = EPOLY_B, EPOLY_B_SIDECAR, NODES_B

    def test_nothing_moved(self):
        side = self.side["FixtureEPBNothing"]
        self.assertEqual(side["eval"], side["probed"])
        c, (out, _) = self.out["FixtureEPBNothing"]
        self.assertIs(out.data, c.data)

    def test_one_move_on_an_editable_mesh(self):
        """The transform that moved nothing is no second one: more than one there is refused."""
        ((m, data),) = [(m, data) for name, m, data in edits_poly_nodes(EPOLY_B) if name == TRIMESH_B]
        out, _ = edit_poly.evaluate(None, m, stackeval.of_base(data, stackeval.EDITABLE_MESH))
        want = numpy.asarray(self.side[TRIMESH_B]["eval"]["verts"])
        self.assertEqual(out.data.positions.shape, want.shape)
        self.assertLessEqual(float(numpy.abs(out.data.positions - want).max()), VERTEX_TOLERANCE)
        self.assertGreater(float(numpy.abs(out.data.positions - data.positions).max()), 1.0)


QUAD = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1)]
POLYGONS = [[0, 1, 2, 3], [0, 1, 4], [1, 5, 4]]
STORED = [0, 2]  # the quad's diagonal (0, 2); a triangle stores none


def polygons(kind=None, channels=(1,)):
    """A Carrier of a quad and two triangles (an Editable Poly, all live), groups 1, 2, 3, material IDs 0, 3, 4, map
    channels per loop, the quad's diagonal stored."""
    data = mesh(QUAD, POLYGONS)
    data.smoothing_groups[:] = [1, 2, 3]
    data.material_ids[:] = [0, 3, 4]
    for ch in channels:
        data.maps[ch] = geometry.MapChannel(ch, numpy.arange(30, dtype=numpy.float32).reshape(10, 3),
                                            numpy.arange(10, dtype=numpy.int32))
    data.diagonals = numpy.asarray(STORED, dtype=numpy.uint32)
    return stackeval.of_base(data, kind or stackeval.EDITABLE_POLY)


def run(*operations, carrier=None, **kw):
    return edit_poly.evaluate(None, edit_poly_modifier(edit_poly_data(*operations), **kw), carrier or polygons())


def material(mid, *faces, count=3):
    return poly_operation(70, ((58, u32(mid)),), data=False, selection=(count,) + faces)


def smooth(set_, clear, *faces, count=3):
    return poly_operation(69, ((56, u32(set_)), (57, u32(clear))), data=False, selection=(count,) + faces)


def flip(*faces, count=3):
    return poly_operation(30, (), data=False, selection=(count,) + faces)


def delete(isolated, *faces, count=3):
    return poly_operation(11, ((26, u32(isolated)),), data=False, selection=(count,) + faces)


def move(offsets):
    return poly_operation(53, offsets=offsets)


def faces(data):
    return [f.tolist() for f in numpy.split(data.loop_vertices, data.loop_starts[1:])]


@unittest.skipIf(numpy is None, "numpy missing")
class Records(unittest.TestCase):

    def test_set_material(self):
        c = polygons()
        out, notes = run(material(6, 0, 2), carrier=c)
        self.assertEqual(notes, ())
        self.assertEqual(out.data.material_ids.tolist(), [6, 3, 6])
        self.assertEqual(c.data.material_ids.tolist(), [0, 3, 4])  # the input is left as it was
        self.assertEqual(faces(out.data), POLYGONS)
        self.assertEqual(out.diagonals.tolist(), STORED)
        self.assertEqual((out.order, out.kind), (stackeval.POLYGONS, stackeval.EDITABLE_POLY))

    def test_set_smooth(self):
        out, _ = run(smooth(4, 0, 0, 1))
        self.assertEqual(out.data.smoothing_groups.tolist(), [5, 6, 3])
        out, _ = run(smooth(0, 2, 1, 2))
        self.assertEqual(out.data.smoothing_groups.tolist(), [1, 0, 1])
        out, _ = run(smooth(1 << 31, 0xFFFFFFFF, 0))  # group 32, every group cleared: u32 values
        self.assertEqual(out.data.smoothing_groups.tolist(), [1 << 31, 2, 3])
        self.assertEqual(out.data.smoothing_groups.dtype, numpy.uint32)

    def test_flip(self):
        c = polygons()
        out, _ = run(flip(0, 2), carrier=c)
        self.assertEqual(faces(out.data), [[0, 3, 2, 1], [0, 1, 4], [1, 4, 5]])
        self.assertEqual(out.data.maps[1].indices.tolist(), [0, 3, 2, 1, 4, 5, 6, 7, 9, 8])
        self.assertEqual(out.data.maps[1].uvw.tolist(), c.data.maps[1].uvw.tolist())
        self.assertEqual(out.diagonals.tolist(), STORED)  # the same corner pairs on the corners as they stand
        self.assertEqual(faces(c.data), POLYGONS)

    def test_delete_keeping_isolated_vertices(self):
        c = polygons()
        out, _ = run(delete(0, 0), carrier=c)
        d = out.data
        self.assertEqual(faces(d), [[0, 1, 4], [1, 5, 4]])
        self.assertEqual(d.positions.tolist(), c.data.positions.tolist())
        self.assertEqual((d.smoothing_groups.tolist(), d.material_ids.tolist()), ([2, 3], [3, 4]))
        self.assertEqual(out.diagonals.tolist(), [])  # the quad's went with it
        # map channel 1: the deleted face's map vertices go, the others renumbered in order
        self.assertEqual(d.maps[1].indices.tolist(), [0, 1, 2, 3, 4, 5])
        self.assertEqual(d.maps[1].uvw.tolist(), c.data.maps[1].uvw[4:].tolist())
        self.assertEqual((d.stored_vertices, d.stored_faces), (6, 2))
        self.assertEqual((out.order, out.kind), (stackeval.POLYGONS, stackeval.EDITABLE_POLY))

    def test_delete_with_isolated_vertices(self):
        out, _ = run(delete(1, 0))
        d = out.data
        self.assertEqual(d.positions.tolist(), [[0, 0, 0], [1, 0, 0], [0, 0, 1], [1, 0, 1]])
        self.assertEqual(faces(d), [[0, 1, 2], [1, 3, 2]])
        self.assertEqual((d.stored_vertices, d.stored_faces), (4, 2))
        out, _ = run(delete(1, 1, 2))
        self.assertEqual(faces(out.data), [[0, 1, 2, 3]])
        self.assertEqual(out.data.positions.tolist(), [list(p) for p in QUAD[:4]])
        self.assertEqual(out.diagonals.tolist(), STORED)

    def test_a_transform_after_a_delete_counts_the_mesh_it_left(self):
        # FixtureEPDeleteMove: the offsets count the 4 vertices the delete left
        out, _ = run(delete(1, 0), move([(0, 0, 0), (0, 0, 0), (0, 0, 0), (1, 2, 3)]))
        self.assertEqual(out.data.positions[3].tolist(), [2.0, 2.0, 4.0])
        with self.assertRaisesRegex(stackeval.Refused, "^its offsets are of 6 vertices, the mesh below has 4$"):
            run(delete(1, 0), move([(0, 0, 0)] * 6))
        # and a face record after a delete counts its polygons
        with self.assertRaisesRegex(stackeval.Refused, "^Set Material: its selection counts 3 polygons, the mesh "
                                                       "has 2$"):
            run(delete(1, 0), material(1, 0))
        out, _ = run(delete(1, 0), material(1, 1, count=2))
        self.assertEqual(out.data.material_ids.tolist(), [3, 1])

    def test_an_empty_selection(self):
        c = polygons()
        for op in (material(6), poly_operation(41, ((37, struct.pack("<f", 5.0)),), data=False, selection=(3,))):
            out, _ = run(op, carrier=c)
            d = out.data
            self.assertEqual((d.positions.tolist(), faces(d), d.smoothing_groups.tolist(), d.material_ids.tolist()),
                             (c.data.positions.tolist(), POLYGONS, [1, 2, 3], [0, 3, 4]))
        for op, what in ((smooth(4, 0), "Set Smooth"), (flip(), "Flip Face"), (delete(1), "Delete Face")):
            with self.assertRaisesRegex(stackeval.Refused, "^%s on an empty selection \\(not measured\\)$" % what):
                run(op)
        # an extrude on an empty selection of another polygon count: not the one shown
        with self.assertRaisesRegex(stackeval.Refused, "^Extrude Face: its selection counts 4 polygons, the mesh "
                                                       "has 3$"):
            run(poly_operation(41, (), data=False, selection=(4,)))

    def test_the_records_in_order(self):
        # FixtureEPMatMove: a set material, then a move
        out, _ = run(material(6, 0), move([(1, 1, 1)] + [(0, 0, 0)] * 5), flip(1), smooth(8, 0, 2))
        d = out.data
        self.assertEqual(d.material_ids.tolist(), [6, 3, 4])
        self.assertEqual(d.positions[0].tolist(), [1.0, 1.0, 1.0])
        self.assertEqual(faces(d), [[0, 1, 2, 3], [0, 4, 1], [1, 5, 4]])
        self.assertEqual(d.smoothing_groups.tolist(), [1, 2, 11])


@unittest.skipIf(numpy is None, "numpy missing")
class Refused(unittest.TestCase):

    def refused(self, pattern, *operations, **kw):
        with self.assertRaisesRegex(stackeval.Refused, pattern):
            run(*operations, **kw)

    def test_only_on_3ds_max_s_polygons(self):
        tris = stackeval.of_base(mesh(QUAD, [[0, 1, 2], [0, 2, 3], [0, 1, 4]]), stackeval.EDITABLE_MESH)
        self.refused("^Set Material: the mesh below is triangles: 3ds Max's polygons of them are not known$",
                     material(1, 0), carrier=tris)
        # an empty extrude too: its selection counts 3ds Max's polygons
        self.refused("^Extrude Face: the mesh below is triangles", poly_operation(41, data=False, selection=(3,)),
                     carrier=tris)
        self.refused("^Flip Face: the mesh below is a primitive: 3ds Max's order of its vertices is not known$",
                     flip(0), carrier=polygons(stackeval.PRIMITIVE)._replace(order=None))
        data = mesh(QUAD, POLYGONS, stored_vertices=7, stored_faces=4)
        data.vertex_remap = numpy.asarray([0, 1, -1, 2, 3, 4, 5], dtype=numpy.int64)
        dead = stackeval.of_base(data, stackeval.EDITABLE_POLY)
        self.refused("^Delete Face: the mesh below is an Editable Poly with dead vertices \\(not measured\\)$",
                     delete(1, 0), carrier=dead)
        moved = [(0.0, 0.0, 0.0)] * 7
        self.refused("^2 transforms on an Editable Poly with dead vertices \\(not measured\\)$", move(moved),
                     move(moved), carrier=dead)
        out, _ = run(move(moved), carrier=dead)  # one: as before
        self.assertEqual(len(out.data.positions), 6)

    def test_several_transforms_on_triangles(self):
        # FixtureEPTwoMoves is an Editable Poly's; on an Editable Mesh one transform alone is shown
        tris = stackeval.of_base(mesh(QUAD[:5], [[0, 1, 2], [0, 2, 3], [0, 1, 4]]), stackeval.EDITABLE_MESH)
        self.refused("^2 transforms on triangles \\(not measured\\)$", move([(1, 0, 0)] * 5), move([(0, 1, 0)] * 5),
                     carrier=tris)
        out, _ = run(move([(1, 0, 0)] * 5), carrier=tris)
        self.assertEqual(out.data.positions[0].tolist(), [1.0, 0.0, 0.0])
        self.assertEqual((out.order, out.kind), (None, None))

    def test_the_selection(self):
        self.refused("^Set Material without its selection \\(0x0400\\)$",
                     poly_operation(70, ((58, u32(1)),), data=False))
        self.refused("^Flip Face: its selection counts 24 polygons, the mesh has 3$", flip(0, count=24))

    def test_the_parameters(self):
        self.refused("^Set Material: parameter 58 is not stored$",
                     poly_operation(70, (), data=False, selection=(3, 0)))
        self.refused("^Set Material: parameter 57 is not evaluated$",
                     poly_operation(70, ((58, u32(1)), (57, u32(0))), data=False, selection=(3, 0)))
        self.refused("^Set Material: parameter 58 is given twice$",
                     poly_operation(70, ((58, u32(1)), (58, u32(2))), data=False, selection=(3, 0)))
        self.refused("^Set Material: parameter 58 is not a material ID \\(65536\\)$", material(65536, 0))
        self.refused("^Set Material: parameter 58 is not a material ID \\(-1\\)$", material(0xFFFFFFFF, 0))
        self.refused("^Set Material: parameter 58 is not a material ID \\(-1\\)$", material(0xFFFFFFFF))  # empty
        self.refused("^Set Smooth: parameter 57 is not stored$",
                     poly_operation(69, ((56, u32(1)),), data=False, selection=(3, 0)))
        self.refused("^Flip Face: parameter 26 is not evaluated$",
                     poly_operation(30, ((26, u32(1)),), data=False, selection=(3, 0)))
        self.refused("^Delete Face: parameter 26 is not 0 or 1 \\(2\\)$", delete(2, 0))
        self.refused("^its edit cannot be read: parameter 58 holds 8 bytes, not 4$",
                     poly_operation(70, ((58, u32(1) + u32(0)),), data=False, selection=(3, 0)))

    def test_chunks_not_read(self):
        for op, what in ((poly_operation(70, ((58, u32(1)),), data=False, selection=(3, 0)), "Set Material"),
                         (poly_operation(41, (), data=False, selection=(3,)), "Extrude Face")):  # empty too
            data = edit_poly_data(op + struct.pack("<HI", 0x0239, 6))  # a chunk beside the record
            with self.assertRaisesRegex(stackeval.Refused, "^%s: its record holds chunks not read \\(0x0239\\)$"
                                        % what):
                edit_poly.evaluate(None, edit_poly_modifier(data), polygons())

    def test_delete_isolated_vertices_over_one_already_isolated(self):
        c = stackeval.of_base(mesh(QUAD + [(5, 5, 5)], POLYGONS), stackeval.EDITABLE_POLY)  # vertex 6 in no polygon
        self.refused("^Delete Face: a vertex no polygon uses below \\(not measured\\)$", delete(1, 0), carrier=c)
        out, _ = run(delete(0, 0), carrier=c)  # kept: nothing to decide
        self.assertEqual(len(out.data.positions), 7)

    def test_groups_that_are_not_3ds_max_s(self):
        self.refused("^Set Smooth: the smoothing groups below are not 3ds Max's \\(a Smooth below\\)$",
                     smooth(4, 0, 0), carrier=polygons()._replace(groups_native=False))
        out, _ = run(material(1, 0), carrier=polygons()._replace(groups_native=False))
        self.assertFalse(out.groups_native)

    def test_map_channels_other_than_1(self):
        for op, what in ((flip(0), "Flip Face"), (delete(0, 0), "Delete Face")):
            self.refused("^%s: map channel 2 below \\(channel 1 only is measured\\)$" % what, op,
                         carrier=polygons(channels=(1, 2)))
        out, _ = run(material(1, 0), carrier=polygons(channels=(1, 2)))
        self.assertEqual(sorted(out.data.maps), [1, 2])
        out, _ = run(flip(0), carrier=polygons(channels=()))
        self.assertEqual(out.data.maps, {})

    def test_the_block_and_the_context_are_checked_for_any_record(self):
        self.refused("^no parameter block \\(reference slot 0\\)$", material(1, 0), block=None)
        self.refused("^its context matrix is not a rotation and a translation$", material(1, 0),
                     tm=((2.0, 0.0, 0.0, 0.0),) + ((0.0, 1.0, 0.0, 0.0), (0.0, 0.0, 1.0, 0.0), (0.0, 0.0, 0.0, 1.0)))


if __name__ == "__main__":
    unittest.main()
