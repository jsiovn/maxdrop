# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests of maxdrop/convert/stackeval/edit_mesh.py beside test_stackeval_edit_mesh.py: the records stack_emesh proves
(maxdrop-8gz.5.4) against 3ds Max's own evaluated meshes (tests/fixtures/stack_emesh.eval.jsonl: vertices, triangles in
order, smoothing groups, material IDs and map channel 1's map vertices and map faces), stack_edits' FixtureEMeshCreate,
and each guard of those records on synthetic per-node data. No Blender.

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
    counted, deleted, edit_mesh, edit_mesh_data, edit_mesh_modifier, EDITS, EDITS_SIDECAR, edits_mesh_nodes, EMESH,
    EMESH_SIDECAR, emesh_nodes, geometry, leaf, mesh, MOVED_CONTEXT, node, numpy, sidecar, smooth_modifier, stackeval,
    u32,
)

TOLERANCE = 1e-6  # the bead's: single-precision positions, the same additions as 3ds Max's
# FixtureEMWeld: 3ds Max's weld puts vertex 0 at -6.666664, its stored move -10 + 3.333333 = -6.666667 (float32)
WELD_TOLERANCE = 4e-6
QUAD = [(0, 0, 0), (1, 0, 0), (0, 1, 0), (1, 1, 0)]
UV = [(0, 0, 0), (1, 0, 0), (0, 1, 0), (1, 1, 0)]
CLONE, MADE, REMAP, MAP_SET, MAP_VERTEX, MAP_FACE = "<i3f", "<6I", "<5I", "<I3f", "<3f", "<3I"
HEADER = (leaf(0x0300, u32(2)), leaf(0x0320, u32(1)), leaf(0x0324, u32(4)), leaf(0x0328, u32(2)))


def triangles(maps=True, channels=(1,)):
    """A Carrier of two triangles (an Editable Mesh) of four vertices, map channels per loop."""
    data = mesh(QUAD, [[0, 1, 2], [1, 3, 2]])
    if maps:
        for ch in channels:
            data.maps[ch] = geometry.MapChannel(ch, numpy.asarray(UV, dtype=numpy.float32),
                                                numpy.asarray([0, 1, 2, 1, 3, 2], dtype=numpy.int32))
    return stackeval.of_base(data, stackeval.EDITABLE_MESH)


def run(*records, carrier=None, counts=(4, 2), **kw):
    return edit_mesh.evaluate(None, edit_mesh_modifier(edit_mesh_data(*records, counts=counts), **kw),
                              carrier or triangles())


def bitarray(cid, count, *bits):
    raw = bytearray((count + 7) // 8)
    for b in bits:
        raw[b // 8] |= 1 << b % 8
    return node(cid, leaf(0x2700, u32(count) + bytes(raw)))


def made_face(*corners, groups=1, material=0, lead=0):
    """A 0x0208 item: the face made from lead, its corners, groups, the zero-based material ID in the flags."""
    return (lead,) + corners + (groups, material << 16 | 3)


def compare(case, got, want, wmaps, name, tolerance=TOLERANCE):
    """Assert reader MeshData got equals a sidecar mesh and its maps (channel 1)."""
    case.assertEqual(got.positions.shape, (len(want["verts"]), 3), name)
    case.assertLessEqual(float(numpy.abs(got.positions - numpy.asarray(want["verts"])).max()), tolerance, name)
    case.assertEqual(got.loop_vertices.tolist(), [v for f in want["faces"] for v in f], name)
    case.assertEqual(got.loop_starts.tolist(), list(range(0, 3 * len(want["faces"]), 3)), name)
    case.assertEqual(got.smoothing_groups.tolist(), want["sg"], name)
    case.assertEqual((got.material_ids.astype(int) + 1).tolist(), want["mat"], name)  # the sidecar's: one-based
    case.assertEqual(sorted(got.maps), sorted(int(ch) for ch in wmaps), name)
    for ch, w in wmaps.items():
        m = got.maps[int(ch)]
        case.assertEqual(m.uvw.shape, (len(w["verts"]), 3), name)
        case.assertLessEqual(float(numpy.abs(m.uvw - numpy.asarray(w["verts"])).max()), 1e-7, name)
        case.assertEqual(m.indices.tolist(), [v for f in w["faces"] for v in f], name)


@unittest.skipIf(numpy is None, "numpy missing")
@unittest.skipUnless(os.path.exists(EMESH) and os.path.exists(EMESH_SIDECAR), "no stack_emesh")
class StackEMesh(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.nodes = emesh_nodes()
        cls.side = sidecar(EMESH_SIDECAR)

    def test_every_node_equals_3ds_max(self):
        self.assertEqual(len(self.nodes), 19)
        for name, ems, alone, data in self.nodes:
            with self.subTest(name):
                self.assertTrue(alone)
                c = stackeval.of_base(data, stackeval.EDITABLE_MESH)
                rec = self.side[name]
                tolerance = WELD_TOLERANCE if name == "FixtureEMWeld" else TOLERANCE
                for k, m in enumerate(ems):
                    c, notes = edit_mesh.evaluate(None, m, c)
                    self.assertEqual(notes, ())
                    self.assertEqual((c.order, c.kind, c.groups_native),
                                     (stackeval.TRIANGLES, stackeval.EDITABLE_MESH, True))
                    if k < len(ems) - 1:  # FixtureEMStacked: the lower edit gives what the top one receives
                        compare(self, c.data, rec["probed"], rec["probed_maps"], name)
                compare(self, c.data, rec["eval"], rec["maps"], name, tolerance)

    def test_the_stacked_pair_and_the_made_edits(self):
        names = [n for n, ems, _alone, _data in self.nodes if len(ems) == 2]
        self.assertEqual(names, ["FixtureEMStacked"])
        # FixtureEMMadeEdits: the made face deleted leaves its three made map vertices (33 = 27 + 6)
        (ems, data), = [(e, d) for n, e, _alone, d in self.nodes if n == "FixtureEMMadeEdits"]
        out, _ = edit_mesh.evaluate(None, ems[0], stackeval.of_base(data, stackeval.EDITABLE_MESH))
        self.assertEqual((len(out.data.maps[1].uvw), len(out.data.loop_starts)), (33, 49))

    def test_the_base_is_left_as_it_was(self):
        (ems, data) = [(e, d) for n, e, _alone, d in self.nodes if n == "FixtureEMChamfer"][0]
        before = (data.positions.copy(), data.maps[1].uvw.copy(), data.maps[1].indices.copy(),
                  data.loop_vertices.copy(), data.material_ids.copy(), data.smoothing_groups.copy())
        edit_mesh.evaluate(None, ems[0], stackeval.of_base(data, stackeval.EDITABLE_MESH))
        after = (data.positions, data.maps[1].uvw, data.maps[1].indices, data.loop_vertices, data.material_ids,
                 data.smoothing_groups)
        for a, b in zip(before, after):
            self.assertTrue(numpy.array_equal(a, b))


@unittest.skipIf(numpy is None, "numpy missing")
@unittest.skipUnless(os.path.exists(EDITS) and os.path.exists(EDITS_SIDECAR), "no stack_edits")
class StackEditsCreate(unittest.TestCase):

    def test_create_equals_3ds_max(self):
        """FixtureEMeshCreate (face 0 cloned to an element, moved [0, 0, -5], group 2, ID 2) is applied."""
        (m, data), = [(m, d) for name, m, d in edits_mesh_nodes() if name == "FixtureEMeshCreate"]
        out, notes = edit_mesh.evaluate(None, m, stackeval.of_base(data, stackeval.EDITABLE_MESH))
        want = sidecar(EDITS_SIDECAR)["FixtureEMeshCreate"]["eval"]
        self.assertEqual(notes, ())
        d = out.data
        self.assertLessEqual(float(numpy.abs(d.positions - numpy.asarray(want["verts"])).max()), TOLERANCE)
        self.assertEqual(d.loop_vertices.tolist(), [v for f in want["faces"] for v in f])
        self.assertEqual(d.smoothing_groups.tolist(), want["sg"])
        self.assertEqual((d.material_ids.astype(int) + 1).tolist(), want["mat"])
        self.assertEqual((len(d.maps[1].uvw), len(d.maps[1].indices)), (30, 3 * 49))
        self.assertEqual(d.maps[1].indices[-3:].tolist(), [27, 28, 29])


@unittest.skipIf(numpy is None, "numpy missing")
class Applied(unittest.TestCase):

    def test_made_vertices_from_the_incoming_positions(self):
        """0x0130: the source's incoming position plus the offset, before the moves; source -1: the offset."""
        out, _ = run(counted(0x0130, CLONE, (3, 0.0, 0.0, 5.0), (-1, 7.0, 8.0, 9.0)),
                     counted(0x0140, "<I3f", (3, 1.0, 0.0, 0.0)))
        self.assertEqual(out.data.positions[3:].tolist(), [[2.0, 1.0, 0.0], [1.0, 1.0, 5.0], [7.0, 8.0, 9.0]])

    def test_a_made_face_with_its_map_face(self):
        out, _ = run(counted(0x0130, CLONE, (3, 0.0, 0.0, 5.0)),
                     counted(0x0208, MADE, made_face(1, 3, 4, groups=4, material=6, lead=1)), *HEADER,
                     counted(0x0334, MAP_VERTEX, (0.5, 0.5, 0.0)), counted(0x0338, MAP_FACE, (1, 3, 4)))
        d = out.data
        self.assertEqual(d.loop_vertices.tolist(), [0, 1, 2, 1, 3, 2, 1, 3, 4])
        self.assertEqual(d.loop_starts.tolist(), [0, 3, 6])
        self.assertEqual((d.smoothing_groups.tolist(), d.material_ids.tolist()), ([1, 1, 4], [0, 0, 6]))
        self.assertEqual(d.maps[1].indices.tolist(), [0, 1, 2, 1, 3, 2, 1, 3, 4])
        self.assertEqual(d.maps[1].uvw[4].tolist(), [0.5, 0.5, 0.0])

    def test_face_remaps_change_the_corners_in_the_mask(self):
        out, _ = run(counted(0x0210, REMAP, (1, 0b101, 2, 0xFFFFFFFF, 0)), *HEADER,
                     counted(0x033B, REMAP, (0, 0b010, 0xFFFFFFFF, 3, 0xFFFFFFFF)))
        self.assertEqual(out.data.loop_vertices.tolist(), [0, 1, 2, 2, 3, 0])  # corner 1: anything stored
        self.assertEqual(out.data.maps[1].indices.tolist(), [0, 3, 2, 1, 3, 2])

    def test_map_vertices_set_on_a_copy(self):
        c = triangles()
        out, _ = run(*HEADER, counted(0x0330, MAP_SET, (2, 0.25, 0.75, 0.0)), carrier=c)
        self.assertEqual(out.data.maps[1].uvw[2].tolist(), [0.25, 0.75, 0.0])
        self.assertEqual(c.data.maps[1].uvw[2].tolist(), [0.0, 1.0, 0.0])

    def test_edge_visibility_and_hidden_change_nothing_but_the_id_does(self):
        """0x0220's bits 1, 2, 4 and 8 (edge visibility, hidden): nothing MaxDrop builds; the ID only where 0x10."""
        c = triangles()
        c.data.material_ids[:] = [3, 5]
        out, _ = run(counted(0x0220, "<3I", (0, 0x4, 0x4), (1, 0x18, 7 << 5 | 8)), carrier=c)
        self.assertEqual(out.data.material_ids.tolist(), [3, 7])
        self.assertEqual(out.data.loop_vertices.tolist(), [0, 1, 2, 1, 3, 2])

    def test_only_hidden_faces_pass_a_mesh_they_are_not_replayed_on(self):
        """0x0220 with 0x8 alone (FixtureEMFaceHide) changes nothing, whatever the order of the faces below: the mesh
        passes as below an Edit Mesh never edited, also one made on other counts (as hidden vertices do)."""
        quad = [[0, 1, 3, 2]]
        hide = counted(0x0220, "<3I", (1, 0x8, 8))
        for kind, stored, after in ((stackeval.PRIMITIVE, None, stackeval.PRIMITIVE),
                                    (stackeval.EXTRUSION, None, stackeval.EXTRUSION),
                                    (stackeval.EDITABLE_POLY, 5, stackeval.TRIANGULATED)):  # a dead vertex
            with self.subTest(kind):
                c = stackeval.of_base(mesh(QUAD, quad, stored_vertices=stored) if stored else mesh(QUAD, quad), kind)
                out, notes = run(hide, carrier=c)
                self.assertIs(out.data, c.data)
                self.assertEqual((notes, out.order, out.kind), ((), None, after))
        c = triangles()
        out, _ = run(hide, carrier=c, counts=(9, 9))
        self.assertIs(out.data, c.data)
        self.assertEqual((out.order, out.kind), (stackeval.TRIANGLES, stackeval.EDITABLE_MESH))

    def test_edge_visibility_or_hidden_faces_alone_on_an_editable_poly_give_its_triangles(self):
        """Where the polygons can be cut into 3ds Max's own triangles they are: an Edit Mesh above needs them."""
        for bit in (0x4, 0x8):
            with self.subTest(bit=bit):
                data = mesh(QUAD, [[0, 1, 3, 2]])
                data.diagonals = numpy.asarray([0, 2], dtype=numpy.uint32)
                out, _ = run(counted(0x0220, "<3I", (0, bit, bit)),
                             carrier=stackeval.of_base(data, stackeval.EDITABLE_POLY))
                self.assertEqual((out.order, out.kind), (stackeval.TRIANGLES, stackeval.EDITABLE_MESH))
                self.assertEqual(out.data.loop_vertices.tolist(), [0, 1, 3, 3, 2, 0])
                out, _ = run(counted(0x0140, "<I3f", (3, 1.0, 0.0, 0.0)), carrier=out)
                self.assertEqual(out.data.positions[3].tolist(), [2.0, 1.0, 0.0])

    def test_hidden_vertices_and_weights_change_nothing(self):
        out, _ = run(bitarray(0x0430, 4, 2), bitarray(0x0340, 2, 1),
                     leaf(0x0360, u32(1) + struct.pack("<4f", 2, 1, 1, 1)))
        self.assertEqual(out.data.positions.tolist(), [list(map(float, p)) for p in QUAD])
        self.assertEqual(out.order, stackeval.TRIANGLES)

    def test_vertices_deleted_after_the_faces_the_rest_renumbered(self):
        out, _ = run(deleted(2, 0), bitarray(0x0170, 4, 0))
        d = out.data
        self.assertEqual(d.positions.tolist(), [list(map(float, p)) for p in QUAD[1:]])
        self.assertEqual(d.loop_vertices.tolist(), [0, 2, 1])
        self.assertEqual(d.maps[1].indices.tolist(), [1, 3, 2])  # the map vertices stay
        self.assertEqual(len(d.maps[1].uvw), 4)

    def test_a_selection_without_its_bitarray_is_skipped(self):
        out, _ = run(node(0x0410, leaf(0x0001)), counted(0x0140, "<I3f", (0, 1.0, 0.0, 0.0)))
        self.assertEqual(out.data.positions[0].tolist(), [1.0, 0.0, 0.0])

    def test_a_repeated_map_header_matters_only_to_map_work(self):
        """0x0300 to 0x0328 twice (perhaps one triple per channel: not shown): a move still applies; an edit that
        makes a face is refused."""
        out, _ = run(*HEADER, *HEADER, counted(0x0140, "<I3f", (0, 1.0, 0.0, 0.0)))
        self.assertEqual(out.data.positions[0].tolist(), [1.0, 0.0, 0.0])
        with self.assertRaisesRegex(stackeval.Refused, "header \\(0x0300 to 0x0328\\) is not the mesh below's"):
            run(counted(0x0208, MADE, made_face(0, 3, 2)), *HEADER, *HEADER, counted(0x0338, MAP_FACE, (0, 3, 2)))

    def test_without_a_map_channel_made_faces_need_no_map_record(self):
        out, _ = run(counted(0x0208, MADE, made_face(0, 3, 2)), carrier=triangles(maps=False))
        self.assertEqual(out.data.loop_vertices.tolist(), [0, 1, 2, 1, 3, 2, 0, 3, 2])
        self.assertEqual(out.data.maps, {})


@unittest.skipIf(numpy is None, "numpy missing")
class Refused(unittest.TestCase):

    def refused(self, pattern, *records, **kw):
        with self.assertRaisesRegex(stackeval.Refused, pattern):
            run(*records, **kw)

    def test_an_index_naming_a_made_element(self):
        clone = counted(0x0130, CLONE, (3, 0.0, 0.0, 1.0))
        self.refused("^vertex 4 past the count 4$", clone, counted(0x0140, "<I3f", (4, 1.0, 0.0, 0.0)))
        self.refused("^face 2 past the count 2$", clone, counted(0x0208, MADE, made_face(0, 3, 4)), *HEADER,
                     counted(0x0338, MAP_FACE, (0, 3, 2)), counted(0x0220, "<3I", (2, 0x10, 32)))
        self.refused("^face 2 past the count 2$", counted(0x0210, REMAP, (2, 1, 0, 0, 0)), *HEADER)
        self.refused("^map vertex 4 past the count 4$", *HEADER, counted(0x0330, MAP_SET, (4, 0.0, 0.0, 0.0)))
        self.refused("^its deleted vertices count 5 vertices, the mesh below has 4$", bitarray(0x0170, 5, 4))
        self.refused("^its hidden vertices count 5 vertices", bitarray(0x0430, 5, 4),
                     counted(0x0140, "<I3f", (0, 1.0, 0.0, 0.0)))

    def test_corners_past_the_vertices(self):
        self.refused("^a made face names vertex 4 past the count 4$", counted(0x0208, MADE, made_face(0, 3, 4)),
                     *HEADER, counted(0x0338, MAP_FACE, (0, 3, 2)))
        self.refused("^a remapped corner names vertex 9 past the count 4$",
                     counted(0x0210, REMAP, (0, 1, 9, 0, 0)), *HEADER)
        self.refused("^a face remap of corners 0x8 \\(not shown\\)$", counted(0x0210, REMAP, (0, 8, 0, 0, 0)), *HEADER)
        self.refused("^a made face names map vertex 4 past the count 4$", counted(0x0208, MADE, made_face(0, 3, 2)),
                     *HEADER, counted(0x0338, MAP_FACE, (0, 3, 4)))
        self.refused("^a made vertex from vertex 4, the mesh below has 4$", counted(0x0130, CLONE, (4, 0.0, 0.0, 0.0)))
        self.refused("^a made vertex from vertex -2", counted(0x0130, CLONE, (-2, 0.0, 0.0, 0.0)))

    def test_maps_no_fixture_shows(self):
        face = counted(0x0208, MADE, made_face(0, 3, 2))
        mapped = counted(0x0338, MAP_FACE, (0, 3, 2))
        self.refused("^its 1 made faces have 0 map faces on channel 1$", face, *HEADER)
        self.refused("^its 0 made faces have 1 map faces on channel 1$", *HEADER, mapped)
        self.refused("^map channel 2 below: its records are not evaluated \\(channel 1 only\\)$", face, *HEADER,
                     mapped, carrier=triangles(channels=(1, 2)))
        self.refused("^map channel 0 below", counted(0x0210, REMAP, (0, 1, 3, 0, 0)), carrier=triangles(channels=(0,)))
        self.refused("^its map records without map channel 1 below$", face, mapped, carrier=triangles(maps=False))
        for header in ((leaf(0x0300, u32(3)),) + HEADER[1:], HEADER[:2] + (leaf(0x0324, u32(5)), HEADER[3]),
                       HEADER[:3] + (leaf(0x0328, u32(3)),), HEADER[1:]):
            self.refused("^its map channel 1 header \\(0x0300 to 0x0328\\) is not the mesh below's$", face, *header,
                         mapped)

    def test_vertex_data_other_than_the_weight(self):
        self.refused("^vertex data channel 0 is not evaluated$", bitarray(0x0340, 2, 0, 1))
        self.refused("^vertex data channel 2 is not evaluated$", leaf(0x0360, u32(2) + struct.pack("<4f", 1, 1, 1, 1)))
        self.refused("^its vertex weights count 3 vertices, the mesh below has 4$",
                     leaf(0x0360, u32(1) + struct.pack("<3f", 1, 1, 1)), counted(0x0140, "<I3f", (0, 1.0, 0.0, 0.0)))

    def test_an_attribute_bit_outside_0x1f(self):
        self.refused("^attribute change 0x20 is not evaluated$", counted(0x0220, "<3I", (0, 0x24, 4)))

    def test_on_a_primitive_edge_visibility_or_an_id_is_refused(self):
        """Edge visibility says which triangles 3ds Max joins into polygons: polygons passed on might not be its own.
        Beside a hidden face either still counts."""
        c = stackeval.of_base(mesh(QUAD, [[0, 1, 3, 2]]), stackeval.PRIMITIVE)
        hide = (1, 0x8, 8)
        for items in ([(0, 0x4, 0x4)], [(0, 0xC, 0xC)], [hide, (0, 0x1, 0)], [(0, 0x10, 32)], [(0, 0x18, 40)],
                      [hide, (0, 0x10, 32)]):
            with self.subTest(items=items):
                self.refused("^the mesh below is a primitive", counted(0x0220, "<3I", *items), carrier=c)
        self.refused("^the mesh below is a primitive", counted(0x0220, "<3I", hide),
                     counted(0x0140, "<I3f", (0, 1.0, 0.0, 0.0)), carrier=c)

    def test_a_hidden_face_past_the_count_beside_a_move(self):
        self.refused("^face 2 past the count 2$", counted(0x0220, "<3I", (2, 0x8, 8)),
                     counted(0x0140, "<I3f", (0, 1.0, 0.0, 0.0)))

    def test_a_record_given_twice(self):
        clone = counted(0x0130, CLONE, (3, 0.0, 0.0, 1.0))
        self.refused("^record 0x0130 given twice \\(not shown\\)$", clone, clone)
        self.refused("^record 0x0170 given twice", bitarray(0x0170, 4, 0), bitarray(0x0170, 4, 1))

    def test_a_face_left_naming_a_deleted_vertex(self):
        self.refused("^a face left names a deleted vertex \\(not shown\\)$", bitarray(0x0170, 4, 0))

    def test_made_vertices_under_a_context_other_than_the_identity(self):
        self.refused("^its made vertices under a context matrix other than the identity are not evaluated$",
                     counted(0x0130, CLONE, (3, 0.0, 0.0, 1.0)), tm=MOVED_CONTEXT)
        out, _ = run(counted(0x0140, "<I3f", (3, 1.0, 0.0, 0.0)), tm=MOVED_CONTEXT)  # moves: shown (stack_contexts)
        self.assertEqual(out.data.positions[3].tolist(), [2.0, 1.0, 0.0])

    def test_made_faces_over_groups_that_are_not_3ds_max_s(self):
        smoothed, _ = stackeval.entry(smooth_modifier()).evaluate(None, smooth_modifier(auto=0, bits=1),
                                                                  triangles(maps=False))
        self.refused("^its made faces' groups need 3ds Max's groups below", counted(0x0208, MADE, made_face(0, 3, 2)),
                     carrier=smoothed)

    def test_on_an_extrusion_only_side_face_changes(self):
        ring = [(15, 10), (-15, 10), (-15, -10), (15, -10)]
        positions = [(x, y, 0) for x, y in ring] + [(x, y, 10) for x, y in ring]
        faces = [[i, (i + 1) % 4, 4 + (i + 1) % 4, 4 + i] for i in range(4)] + [[3, 2, 1, 0], [4, 5, 6, 7]]
        extrusion = stackeval.Carrier(mesh(positions, faces), None, True, stackeval.EXTRUSION)
        for record, rid in ((counted(0x0130, CLONE, (0, 0.0, 0.0, 1.0)), 0x0130),
                            (counted(0x0210, REMAP, (0, 1, 2, 0, 0)), 0x0210),
                            (bitarray(0x0170, 8, 0), 0x0170),
                            (counted(0x0330, MAP_SET, (0, 0.0, 0.0, 0.0)), 0x0330)):
            with self.subTest(rid=rid):
                self.refused("^its record 0x%04X on the extrusion below is not evaluated" % rid, record,
                             counts=(8, 12), carrier=extrusion)


if __name__ == "__main__":
    unittest.main()
