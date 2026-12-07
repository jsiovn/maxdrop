# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests of maxdrop/convert/stackeval/edit_mesh.py, the Edit Mesh modifier: no Blender. The Edit Mesh nodes of
stack_edits against 3ds Max's own evaluated meshes (tests/fixtures/stack_edits.eval.jsonl: vertices, triangles in
order, smoothing groups, material IDs), FixtureEMeshCreate refused; each guard on synthetic per-node data.

    python -I -m unittest discover tests
"""
import os
import sys
import types
import unittest

_TESTS = "maxdrop_unit_tests"  # tests/unit as a package: its files share their support modules, alone or under discover
if _TESTS not in sys.modules:
    _tests = types.ModuleType(_TESTS)
    _tests.__path__ = [os.path.dirname(os.path.abspath(__file__))]
    sys.modules[_TESTS] = _tests
from maxdrop_unit_tests.stackeval_support import (  # noqa: E402 (after the loader)
    counted, deleted, edit_mesh, edit_mesh_data, edit_mesh_modifier, EDITS, EDITS_SIDECAR,
    edits_mesh_nodes, geometry, leaf, mesh, MOVED_CONTEXT, node, NOT_RIGID_CONTEXTS, numpy, sidecar, smooth_modifier,
    stackeval, TURNED_CONTEXT, u32,
)

QUAD = [(0, 0, 0), (1, 0, 0), (0, 1, 0), (1, 1, 0)]
TRIANGLES = [[0, 1, 2], [1, 3, 2]]
MOVE, ATTRIBUTE, SMOOTHING = "<I3f", "<3I", "<3I"


def triangles(groups=1):
    """A Carrier of two triangles (an Editable Mesh), groups per face, material IDs 0 and channel 1 per loop."""
    data = mesh(QUAD, TRIANGLES, groups)
    data.maps[1] = geometry.MapChannel(1, numpy.asarray(QUAD, dtype=numpy.float32),
                                       numpy.asarray([0, 1, 2, 1, 3, 2], dtype=numpy.int32))
    return stackeval.of_base(data, stackeval.EDITABLE_MESH)


def poly_carrier(data, diagonals):
    """The Carrier of an Editable Poly without dead elements whose quads store diagonals."""
    data.diagonals = numpy.asarray(diagonals, dtype=numpy.uint32)
    return stackeval.of_base(data, stackeval.EDITABLE_POLY)


def extrusion(top=10.0):
    """The Carrier of stack_bases' extrusion: a Rectangle of one segment, both caps (top: the top cap's height at its
    first point)."""
    ring = [(15, 10), (-15, 10), (-15, -10), (15, -10)]
    positions = [(x, y, 0) for x, y in ring] + [(x, y, 10) for x, y in ring]
    positions[4] = (15, 10, top)
    faces = [[i, (i + 1) % 4, 4 + (i + 1) % 4, 4 + i] for i in range(4)] + [[3, 2, 1, 0], [4, 5, 6, 7]]
    return stackeval.Carrier(mesh(positions, faces), None, True, stackeval.EXTRUSION)


def run(*records, carrier=None, counts=(4, 2), **kw):
    return edit_mesh.evaluate(None, edit_mesh_modifier(edit_mesh_data(*records, counts=counts), **kw),
                              carrier or triangles())


@unittest.skipIf(numpy is None, "numpy missing")
@unittest.skipUnless(os.path.exists(EDITS) and os.path.exists(EDITS_SIDECAR), "no stack_edits")
class StackEdits(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.nodes = {name: (m, data) for name, m, data in edits_mesh_nodes()}
        cls.side = sidecar(EDITS_SIDECAR)

    def test_the_nodes(self):
        self.assertEqual(sorted(self.nodes), sorted(
            ["FixtureEMeshPlain", "FixtureEMeshVerts", "FixtureEMeshDelete", "FixtureEMeshCreate",
             "FixtureEMeshMatSG", "FixtureEMeshUVW"]))

    def test_equal_to_3ds_max(self):
        # FixtureEMeshUVW: its UVW Map above switched off (probed)
        for name in ("FixtureEMeshPlain", "FixtureEMeshVerts", "FixtureEMeshDelete", "FixtureEMeshMatSG",
                     "FixtureEMeshUVW"):
            m, data = self.nodes[name]
            want = self.side[name].get("probed", self.side[name]["eval"])
            c = stackeval.of_base(data, stackeval.EDITABLE_MESH)
            out, notes = edit_mesh.evaluate(None, m, c)
            got = out.data
            self.assertEqual(notes, ())
            self.assertEqual((out.order, out.kind, out.groups_native), (stackeval.TRIANGLES, c.kind, True), name)
            self.assertEqual(got.positions.shape, (len(want["verts"]), 3), name)
            self.assertLessEqual(float(numpy.abs(got.positions - numpy.asarray(want["verts"])).max()), 1e-6, name)
            self.assertEqual(got.loop_vertices.tolist(), [v for f in want["faces"] for v in f], name)
            self.assertEqual(got.loop_totals.tolist(), [3] * len(want["faces"]), name)
            self.assertEqual(got.smoothing_groups.tolist(), want["sg"], name)
            self.assertEqual((got.material_ids.astype(int) + 1).tolist(), want["mat"], name)  # the sidecar's: one-based
            for ch in got.maps.values():
                self.assertEqual(len(ch.indices), len(got.loop_vertices), name)

    def test_the_base_is_left_as_it_was(self):
        m, data = self.nodes["FixtureEMeshVerts"]
        before = data.positions.copy()
        edit_mesh.evaluate(None, m, stackeval.of_base(data, stackeval.EDITABLE_MESH))
        self.assertTrue((data.positions == before).all())

    def test_create_is_refused_by_its_clones(self):
        m, data = self.nodes["FixtureEMeshCreate"]
        with self.assertRaisesRegex(stackeval.Refused, "^record 0x0130 is not evaluated$"):
            edit_mesh.evaluate(None, m, stackeval.of_base(data, stackeval.EDITABLE_MESH))

    def test_registered_and_keyed_per_node(self):
        m, _data = self.nodes["FixtureEMeshVerts"]
        found = stackeval.entry(m)
        self.assertIs(found.evaluate, edit_mesh.evaluate)
        self.assertTrue(found.moves)
        self.assertEqual(stackeval.key_part(m)[2], (m.derived, m.slot))  # the context holds per-node data


@unittest.skipIf(numpy is None, "numpy missing")
class Applied(unittest.TestCase):

    def test_never_edited_passes(self):
        c = triangles()
        out, notes = run(counts=(0, 0))
        self.assertEqual(notes, ())
        self.assertEqual(out.order, stackeval.TRIANGLES)
        # over polygons, or anything else, the input passes too; its order is no longer 3ds Max's (triangles there)
        poly = stackeval.of_base(c.data, stackeval.EDITABLE_POLY)
        out, _ = run(counts=(0, 0), carrier=poly, tm=((2.0,) * 4,) * 4)
        self.assertIs(out.data, poly.data)
        self.assertIsNone(out.order)
        # counts, and records that change nothing: an empty move, the constants, no face deleted
        out, _ = run(counted(0x0140, MOVE), leaf(0x0300, u32(2)), deleted(2), carrier=poly)
        self.assertIs(out.data, poly.data)

    def test_moves_add_the_offset(self):
        out, _ = run(counted(0x0140, MOVE, (3, 2.0, 3.0, 4.0)))
        self.assertEqual(out.data.positions[3].tolist(), [3.0, 4.0, 4.0])
        self.assertEqual(out.data.positions[:3].tolist(), [list(map(float, p)) for p in QUAD[:3]])

    def test_material_id_and_smoothing(self):
        out, _ = run(counted(0x0220, ATTRIBUTE, (1, 0x10, 6 << 5)),
                     counted(0x0230, SMOOTHING, (0, 0b110, 0b100)), carrier=triangles(0b011))
        self.assertEqual(out.data.material_ids.tolist(), [0, 6])
        self.assertEqual(out.data.smoothing_groups.tolist(), [0b101, 0b011])  # outside the mask kept

    def test_deleted_faces_leave_the_vertices_and_the_maps_follow(self):
        out, _ = run(deleted(2, 0))
        d = out.data
        self.assertEqual(len(d.positions), 4)
        self.assertEqual(d.loop_vertices.tolist(), [1, 3, 2])
        self.assertEqual(d.loop_starts.tolist(), [0])
        self.assertEqual(d.maps[1].indices.tolist(), [1, 3, 2])
        self.assertEqual((d.stored_vertices, d.stored_faces), (4, 1))
        out, _ = run(deleted(2, 0, 1))
        self.assertEqual((len(out.data.loop_starts), len(out.data.loop_vertices)), (0, 0))

    def test_under_a_turned_and_moved_context_the_offsets_stay_in_object_space(self):
        # stack_contexts: a shared Edit Mesh's offsets are stored in each node's object space; the context is not
        # applied
        for tm in (MOVED_CONTEXT, TURNED_CONTEXT):
            out, _ = run(counted(0x0140, MOVE, (3, 2.0, 3.0, 4.0)), counted(0x0220, ATTRIBUTE, (1, 0x10, 6 << 5)),
                         deleted(2, 0), tm=tm)
            self.assertEqual(out.data.positions[3].tolist(), [3.0, 4.0, 4.0])
            self.assertEqual(out.data.material_ids.tolist(), [6])
            self.assertEqual(out.data.loop_vertices.tolist(), [1, 3, 2])

    def test_an_editable_poly_cut_along_its_stored_diagonals(self):
        """3ds Max's triangles of an Editable Poly (every sidecar with one below): polygon after polygon, a triangle
        itself, a quad of diagonal (a, a + 2) (a + 0, a + 1, a + 2), (a + 2, a + 3, a + 0); maps, groups and IDs
        per triangle; then the edit, by those triangles' indices. Out: 3ds Max's own triangles."""
        p = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (2, 0, 0), (2, 1, 0), (3, 0, 0)]
        data = mesh(p, [[0, 1, 2, 3], [1, 4, 5, 2], [4, 6, 5]])
        data.smoothing_groups[:] = [1, 2, 4]
        data.material_ids[:] = [0, 1, 2]
        data.maps[1] = geometry.MapChannel(1, numpy.zeros((11, 3), dtype=numpy.float32),
                                           numpy.arange(11, dtype=numpy.int32))
        c = poly_carrier(data, [0, 2, 1, 3])
        out, notes = run(counted(0x0140, MOVE, (6, 0.0, 0.0, 1.0)), counted(0x0220, ATTRIBUTE, (3, 0x10, 7 << 5)),
                         carrier=c, counts=(7, 5))
        self.assertEqual(notes, ())
        tris = out.data.loop_vertices.reshape(-1, 3).tolist()
        self.assertEqual(tris, [[0, 1, 2], [2, 3, 0], [4, 5, 2], [2, 1, 4], [4, 6, 5]])
        self.assertEqual(out.data.loop_starts.tolist(), [0, 3, 6, 9, 12])
        self.assertEqual(out.data.maps[1].indices.reshape(-1, 3).tolist(),
                         [[0, 1, 2], [2, 3, 0], [5, 6, 7], [7, 4, 5], [8, 9, 10]])
        self.assertEqual(out.data.smoothing_groups.tolist(), [1, 1, 2, 2, 4])
        self.assertEqual(out.data.material_ids.tolist(), [0, 0, 1, 7, 2])
        self.assertEqual(out.data.positions[6].tolist(), [3.0, 0.0, 1.0])
        self.assertEqual((out.order, out.kind, out.diagonals, out.remap),
                         (stackeval.TRIANGLES, stackeval.EDITABLE_MESH, None, None))
        # the counts are the triangles'
        with self.assertRaisesRegex(stackeval.Refused, "made on 7 vertices and 3 faces, the mesh below has 7 and 5"):
            run(counted(0x0140, MOVE, (6, 0.0, 0.0, 1.0)), carrier=c, counts=(7, 3))

    def test_a_never_edited_one_passes_polygons_on(self):
        """No change: the polygons pass as they are; 3ds Max holds triangles of them now (kind TRIANGULATED), not
        its own polygons."""
        c = poly_carrier(mesh(QUAD, [[0, 1, 3, 2]]), [0, 2])
        out, _ = run(counts=(0, 0), carrier=c)
        self.assertIs(out.data, c.data)
        self.assertEqual((out.order, out.kind, out.diagonals), (None, stackeval.TRIANGULATED, None))
        out, _ = run(counts=(0, 0))
        self.assertEqual((out.order, out.kind), (stackeval.TRIANGLES, stackeval.EDITABLE_MESH))

    def test_an_extrusion_s_side_faces(self):
        """stack_bases: an extrusion's side quad (a, b, c, d) is 3ds Max's (a, b, c), (a, c, d), the caps after them
        (their triangles not known: kept whole, flat)."""
        out, _ = run(deleted(12, 4), counted(0x0220, ATTRIBUTE, (2, 0x10, 6 << 5)), counts=(8, 12),
                     carrier=extrusion())
        d = out.data
        self.assertEqual((out.order, out.kind), (None, stackeval.TRIANGULATED))
        self.assertEqual(d.loop_vertices.tolist(), [0, 1, 5, 0, 5, 4, 1, 2, 6, 1, 6, 5, 2, 7, 6, 3, 0, 4, 3, 4, 7,
                                                    3, 2, 1, 0, 4, 5, 6, 7])
        self.assertEqual(d.loop_totals.tolist(), [3] * 7 + [4, 4])
        self.assertEqual(d.material_ids.tolist(), [0, 0, 6, 0, 0, 0, 0, 0, 0])

    def test_selections_are_skipped(self):
        sel = node(0x0400, leaf(0x2700, u32(4) + b"\x01"))
        out, _ = run(sel, counted(0x0140, MOVE, (0, 1.0, 0.0, 0.0)))
        self.assertEqual(out.data.positions[0].tolist(), [1.0, 0.0, 0.0])


@unittest.skipIf(numpy is None, "numpy missing")
class Refused(unittest.TestCase):

    def refused(self, pattern, *records, **kw):
        with self.assertRaisesRegex(stackeval.Refused, pattern):
            run(*records, **kw)

    def test_counts_that_differ(self):
        self.refused("made on 5 vertices and 2 faces, the mesh below has 4 and 2",
                     counted(0x0140, MOVE, (0, 1.0, 0.0, 0.0)), counts=(5, 2))

    def test_changes_on_counts_of_never_edited(self):
        self.refused("made on 0 vertices and 0 faces", counted(0x0140, MOVE, (0, 1.0, 0.0, 0.0)), counts=(0, 0))

    def test_a_context_matrix_that_is_not_a_rotation_and_a_translation(self):
        for what, tm in NOT_RIGID_CONTEXTS.items():
            with self.subTest(what):
                self.refused("^its context matrix is not a rotation and a translation$",
                             counted(0x0140, MOVE, (0, 1.0, 0.0, 0.0)), tm=tm)

    def test_an_unknown_record(self):
        # a never-edited Edit Mesh with a record not read is refused too, named by its id
        self.refused("^record 0x0170 is not evaluated$", node(0x0170, leaf(0x2700, u32(4) + b"\x00")), counts=(0, 0))
        self.refused("^record 0x0208 is not evaluated$", counted(0x0208, "<6I", (0, 0, 1, 2, 1, 3 << 16)))

    def test_an_attribute_other_than_the_material_id(self):
        self.refused("attribute change 0x20 is not evaluated", counted(0x0220, ATTRIBUTE, (0, 0x20, 1)))

    def test_an_index_past_its_count(self):
        self.refused("vertex 4 past the count 4", counted(0x0140, MOVE, (4, 1.0, 0.0, 0.0)))
        self.refused("face 2 past the count 2", counted(0x0220, ATTRIBUTE, (2, 0x10, 32)))
        self.refused("face 7 past the count 2", counted(0x0230, SMOOTHING, (7, 1, 1)))
        self.refused("deleted faces count 3 faces", deleted(3, 2))

    def test_an_index_changed_twice(self):
        self.refused("a vertex changed twice", counted(0x0140, MOVE, (1, 1.0, 0.0, 0.0), (1, 0.0, 1.0, 0.0)))
        self.refused("a face changed twice", counted(0x0220, ATTRIBUTE, (0, 0x10, 32)),
                     counted(0x0220, ATTRIBUTE, (0, 0x10, 64)))

    def test_a_material_id_past_the_range(self):
        self.refused("material ID 65537 past 65536", counted(0x0220, ATTRIBUTE, (0, 0x10, 0x10000 << 5)))

    def test_not_triangles_in_3ds_max_order(self):
        move = counted(0x0140, MOVE, (0, 1.0, 0.0, 0.0))
        for kind, text in ((stackeval.PRIMITIVE, "a primitive: 3ds Max's order of its vertices and faces is not "
                                                 "known"),
                           (stackeval.EXTRUSION, "an extrusion other than one closed spline in one segment with "
                                                 "both caps: 3ds Max's triangles of it are not known"),
                           (stackeval.TRIANGULATED, "not 3ds Max's own triangles"), (None, "not 3ds Max's own "
                                                                                          "triangles")):
            self.refused("^the mesh below is %s$" % text, move, carrier=stackeval.of_base(triangles().data, kind))
        # an Editable Poly: with a dead vertex or face (the reader renumbered it), without its diagonals
        dead = mesh(QUAD, [[0, 1, 3, 2]], stored_vertices=5)
        self.refused("^the mesh below is an Editable Poly with dead vertices or faces \(not measured\)$", move,
                     carrier=stackeval.of_base(dead, stackeval.EDITABLE_POLY))
        self.refused("^the mesh below is an Editable Poly whose diagonals are not stored$", move, counts=(4, 2),
                     carrier=stackeval.of_base(mesh(QUAD, [[0, 1, 3, 2]]), stackeval.EDITABLE_POLY))

    def test_a_polygon_not_cut_as_shown(self):
        """Only triangles and quads cut along (0, 2) or (1, 3) are shown (every sidecar with an Editable Poly
        below): another diagonal, a polygon of 5 corners or diagonals that do not fit the polygons are refused."""
        move = counted(0x0140, MOVE, (0, 1.0, 0.0, 0.0))
        for faces, diagonals, text in (
                ([[0, 1, 3, 2]], [2, 0], "a quad below is cut along a diagonal other than \(0, 2\) or "
                                          "\(1, 3\)"),
                ([[0, 1, 3, 2]], [0, 3], "a quad below is cut along a diagonal other than"),
                ([[0, 1, 3, 2]], [0, 2, 1, 3], "the stored diagonals below do not match its polygons"),
                ([[0, 1, 4, 3, 2]], [0, 2, 0, 3], "a polygon of 5 corners below")):
            positions = QUAD + [(2, 0, 0)]
            self.refused(text, move, counts=(5, len(faces[0]) - 2),
                         carrier=poly_carrier(mesh(positions, faces), diagonals))

    def test_on_an_extrusion_a_move_a_cap_face_or_a_cap_not_flat(self):
        self.refused("^its moves on the extrusion below are not evaluated: 3ds Max's triangles of its caps are not "
                     "known$", counted(0x0140, MOVE, (0, 1.0, 0.0, 0.0)), counts=(8, 12), carrier=extrusion())
        for record in (deleted(12, 8), counted(0x0220, ATTRIBUTE, (11, 0x10, 32)),
                       counted(0x0230, SMOOTHING, (9, 1, 1))):
            self.refused("^it changes a cap face of the extrusion below", record, counts=(8, 12), carrier=extrusion())
        self.refused("^a cap of the extrusion below is not flat", deleted(12, 0), counts=(8, 12),
                     carrier=extrusion(top=11.0))
        self.refused("made on 8 vertices and 10 faces, the mesh below has 8 and 12", deleted(10, 0), counts=(8, 10),
                     carrier=extrusion())

    def test_smoothing_over_groups_that_are_not_3ds_max_s(self):
        smoothed, _ = stackeval.entry(smooth_modifier()).evaluate(None, smooth_modifier(auto=0, bits=1), triangles())
        self.refused("need 3ds Max's groups below", counted(0x0230, SMOOTHING, (0, 1, 1)), carrier=smoothed)
        # a move over them is fine: the groups stay the Smooth's
        out, _ = run(counted(0x0140, MOVE, (0, 1.0, 0.0, 0.0)), carrier=smoothed)
        self.assertFalse(out.groups_native)

    def test_data_that_cannot_be_read(self):
        with self.assertRaisesRegex(stackeval.Refused, "^no per-node data"):
            edit_mesh.evaluate(None, edit_mesh_modifier(None), triangles())
        with self.assertRaisesRegex(stackeval.Refused, "^no modifier context$"):
            edit_mesh.evaluate(None, edit_mesh_modifier(None)._replace(context=None), triangles())
        cut = counted(0x0140, MOVE, (0, 1.0, 0.0, 0.0))[:-4]
        cut = cut[:2] + (len(cut)).to_bytes(4, "little") + cut[6:]
        self.refused("^its edit cannot be read: ", cut)


if __name__ == "__main__":
    unittest.main()
