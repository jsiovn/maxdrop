# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests of maxdrop/convert/stackeval/edit_poly.py, the Edit Poly modifier: no Blender. The Edit Poly nodes of
stack_edits against 3ds Max's own evaluated meshes (tests/fixtures/stack_edits.eval.jsonl: vertices),
FixtureEPolyExtrude refused; each guard on synthetic per-node data.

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
    conv, edit_poly, edit_poly_data, edit_poly_modifier, EDITS, EDITS_SIDECAR, edits_poly_nodes, FakeBlock, geometry,
    IDENTITY, mesh, MOVED_CONTEXT, NOT_RIGID_CONTEXTS, numpy, pblock, poly_operation, sidecar, stackeval,
    TURNED_CONTEXT, u32,
)

QUAD = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1)]
POLYGONS = [[0, 1, 2, 3], [0, 1, 4]]
MOVED = [(1.0, 2.0, 3.0), (0.0, 0.0, 0.0), (0.0, 0.0, 0.0), (0.0, 0.0, 0.0), (0.0, 0.0, -1.0)]
SHIFTED = ((1.0, 0.0, 0.0, 0.0), (0.0, 1.0, 0.0, 0.0), (0.0, 0.0, 1.0, 0.0), (0.0, 0.0, 1.0, 1.0))


def polygons(kind=None):
    """A Carrier of a quad and a triangle (an Editable Poly, all live), groups 1 and 2, material IDs 0 and 3, channel
    1 per loop."""
    data = mesh(QUAD, POLYGONS)
    data.smoothing_groups[1] = 2
    data.material_ids[1] = 3
    data.maps[1] = geometry.MapChannel(1, numpy.asarray(QUAD, dtype=numpy.float32),
                                       numpy.arange(7, dtype=numpy.int32))
    return stackeval.of_base(data, kind or stackeval.EDITABLE_POLY)


def run(*operations, carrier=None, **kw):
    return edit_poly.evaluate(None, edit_poly_modifier(edit_poly_data(*operations), **kw), carrier or polygons())


@unittest.skipIf(numpy is None, "numpy missing")
@unittest.skipUnless(os.path.exists(EDITS) and os.path.exists(EDITS_SIDECAR), "no stack_edits")
class StackEdits(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.nodes = {name: (m, data) for name, m, data in edits_poly_nodes()}
        cls.side = sidecar(EDITS_SIDECAR)

    def test_the_nodes(self):
        self.assertEqual(sorted(self.nodes), sorted(
            ["FixtureEPolyPlain", "FixtureEPolyVerts", "FixtureEPolyExtrude", "FixtureEPolyTurbo"]))

    def test_equal_to_3ds_max(self):
        # FixtureEPolyTurbo: its TurboSmooth above switched off (probed)
        for name in ("FixtureEPolyPlain", "FixtureEPolyVerts", "FixtureEPolyTurbo"):
            m, data = self.nodes[name]
            want = self.side[name].get("probed", self.side[name]["eval"])
            c = stackeval.of_base(data, stackeval.EDITABLE_POLY)
            self.assertEqual(c.order, stackeval.POLYGONS, name)
            out, notes = edit_poly.evaluate(None, m, c)
            got = out.data
            self.assertEqual(notes, ())
            self.assertEqual((out.order, out.kind, out.groups_native), (stackeval.POLYGONS, c.kind, True), name)
            self.assertEqual(got.positions.shape, (len(want["verts"]), 3), name)
            self.assertLessEqual(float(numpy.abs(got.positions - numpy.asarray(want["verts"])).max()), 1e-6, name)
            for field in ("loop_vertices", "loop_starts", "smoothing_groups", "material_ids"):
                self.assertTrue((getattr(got, field) == getattr(data, field)).all(), "%s %s" % (name, field))
            self.assertEqual(sorted(got.maps), sorted(data.maps), name)

    def test_the_base_is_left_as_it_was(self):
        m, data = self.nodes["FixtureEPolyVerts"]
        before = data.positions.copy()
        out, _ = edit_poly.evaluate(None, m, stackeval.of_base(data, stackeval.EDITABLE_POLY))
        self.assertTrue((data.positions == before).all())
        self.assertFalse((out.data.positions == before).all())

    def test_extrude_is_refused_by_its_operation(self):
        m, data = self.nodes["FixtureEPolyExtrude"]
        with self.assertRaisesRegex(stackeval.Refused, "^Extrude Face is not evaluated$"):
            edit_poly.evaluate(None, m, stackeval.of_base(data, stackeval.EDITABLE_POLY))

    def test_registered_and_keyed_per_node(self):
        m, _data = self.nodes["FixtureEPolyVerts"]
        found = stackeval.entry(m)
        self.assertIs(found.evaluate, edit_poly.evaluate)
        self.assertTrue(found.moves)
        self.assertEqual(stackeval.key_part(m)[2], (m.derived, m.slot))  # the context holds per-node data

    def test_the_scene_description(self):
        # the run goes on above an applied Edit Poly: FixtureEPolyTurbo's TurboSmooth is converted
        nodes = {n.name: n for n in conv.read(EDITS).nodes if n.name.startswith("FixtureEPoly")}
        for name in ("FixtureEPolyPlain", "FixtureEPolyVerts", "FixtureEPolyTurbo"):
            self.assertEqual((nodes[name].applied, nodes[name].modifiers), (("Edit Poly",), ()), name)
        self.assertEqual([c.name for c in nodes["FixtureEPolyTurbo"].converted], ["TurboSmooth"])
        self.assertEqual((nodes["FixtureEPolyExtrude"].applied, nodes["FixtureEPolyExtrude"].modifiers),
                         ((), ("Edit Poly",)))


@unittest.skipIf(numpy is None, "numpy missing")
class Applied(unittest.TestCase):

    def test_no_operation_passes(self):
        c = polygons()
        out, notes = run(carrier=c)
        self.assertEqual(notes, ())
        self.assertIs(out.data, c.data)
        self.assertEqual(out.order, stackeval.POLYGONS)
        # over anything else the input passes too, before any guard; its order is no longer 3ds Max's (its polygons)
        for kind in (stackeval.EDITABLE_MESH, stackeval.PRIMITIVE):
            other = polygons(kind)
            out, _ = run(carrier=other, tm=SHIFTED, block=None)
            self.assertIs(out.data, other.data)
            self.assertIsNone(out.order)

    def test_under_a_turned_and_moved_context_the_offsets_stay_in_object_space(self):
        # stack_contexts: a shared Edit Poly's offsets are stored in each node's object space; the context is not
        # applied
        for tm in (SHIFTED, MOVED_CONTEXT, TURNED_CONTEXT):
            out, _ = run(poly_operation(53, offsets=MOVED), tm=tm)
            self.assertEqual(out.data.positions[0].tolist(), [1.0, 2.0, 3.0])
            self.assertEqual(out.data.positions[4].tolist(), [0.0, 0.0, 0.0])

    def test_a_transform_adds_its_offsets(self):
        c = polygons()
        out, notes = run(poly_operation(53, offsets=MOVED), carrier=c)
        self.assertEqual(notes, ())
        d = out.data
        self.assertEqual(d.positions.dtype, numpy.float32)
        self.assertEqual(d.positions.tolist(), [[1.0, 2.0, 3.0], [1.0, 0.0, 0.0], [1.0, 1.0, 0.0], [0.0, 1.0, 0.0],
                                                [0.0, 0.0, 0.0]])
        self.assertEqual((out.order, out.kind, out.groups_native), (stackeval.POLYGONS, c.kind, True))
        self.assertIs(d.loop_vertices, c.data.loop_vertices)
        self.assertEqual(d.smoothing_groups.tolist(), [1, 2])
        self.assertEqual(d.material_ids.tolist(), [0, 3])
        self.assertIs(d.maps[1], c.data.maps[1])
        self.assertEqual((d.stored_vertices, d.stored_faces), (5, 2))
        self.assertEqual(c.data.positions[0].tolist(), [0.0, 0.0, 0.0])  # the input is left as it was

    def test_groups_that_are_not_3ds_max_s_stay_so(self):
        c = polygons()._replace(groups_native=False)
        out, _ = run(poly_operation(53, offsets=MOVED), carrier=c)
        self.assertFalse(out.groups_native)


@unittest.skipIf(numpy is None, "numpy missing")
class Refused(unittest.TestCase):

    def refused(self, pattern, *operations, **kw):
        with self.assertRaisesRegex(stackeval.Refused, pattern):
            run(*operations, **kw)

    def test_another_operation(self):
        # named by docs/FORMAT.md's table, by its id when the table does not have it
        self.refused("^Extrude Face is not evaluated$", poly_operation(41, data=False))
        self.refused("^Bridge Border is not evaluated$", poly_operation(74, data=False))
        self.refused("^operation 99 is not evaluated$", poly_operation(99, data=False))
        # named also among several, before any other guard: an extrude after a transform, four extrudes
        self.refused("^Extrude Face is not evaluated$", poly_operation(53, offsets=MOVED), poly_operation(41))
        self.refused("^Extrude Face is not evaluated$", *[poly_operation(41, data=False)] * 4)
        self.refused("^Chamfer Edge is not evaluated$", poly_operation(53, offsets=MOVED[:2]),
                     poly_operation(34, data=False), block=None)

    def test_several_transforms_add(self):
        # FixtureEPTwoMoves: two records, their offsets add
        out, _ = run(poly_operation(53, offsets=MOVED), poly_operation(53, offsets=MOVED))
        self.assertEqual(out.data.positions[0].tolist(), [2.0, 4.0, 6.0])
        self.assertEqual(out.data.positions[4].tolist(), [0.0, 0.0, -1.0])

    def test_a_count_that_differs(self):
        self.refused("^its offsets are of 4 vertices, the mesh below has 5$", poly_operation(53, offsets=MOVED[:4]))

    def test_parameters_14_and_71(self):
        for pid in (14, 71):
            params = ((14, u32(0)), (71, u32(0)), (pid, u32(1)))
            self.refused("^parameter %d is not 0$" % pid, poly_operation(53, params, offsets=MOVED))
            self.refused("^parameter %d is not 0$" % pid,  # -0.0: not the bytes of 0
                         poly_operation(53, ((pid, struct.pack("<f", -0.0)),), offsets=MOVED))
        self.refused("^its edit cannot be read: parameter 14 holds 8 bytes, not 4$",
                     poly_operation(53, ((14, u32(0) + u32(0)),), offsets=MOVED))
        # absent: nothing to say they are not 0
        out, _ = run(poly_operation(53, (), offsets=MOVED))
        self.assertEqual(out.data.positions[0].tolist(), [1.0, 2.0, 3.0])

    def test_parameter_13(self):
        op = poly_operation(53, offsets=MOVED)
        self.refused("^its block's parameter 13 is not the identity$", op, block=SHIFTED)
        nan = tuple(tuple(float("nan") if r == c == 0 else v for c, v in enumerate(row))
                    for r, row in enumerate(IDENTITY))
        self.refused("^its block's parameter 13 is not finite$", op, block=nan)
        inf = IDENTITY[:3] + ((float("inf"), 0.0, 0.0, 1.0),)
        self.refused("^its block's parameter 13 is not finite$", op, block=inf)
        self.refused("^no parameter block \\(reference slot 0\\)$", op, block=None)
        self.refused("^its block's parameter 13 is not stored$", op, block=FakeBlock({}))
        self.refused("^its block's parameter 13 is animated \\(a controller\\)$", op,
                     block=FakeBlock({13: pblock.Animated(4)}))
        self.refused("^its block's parameter 13 is not a matrix$", op, block=FakeBlock({13: 1.0}))
        self.refused("^its block's parameter 13 is not a matrix$", op, block=FakeBlock({13: ((1.0,) * 3,) * 4}))

    def test_not_polygons_in_3ds_max_order(self):
        move = poly_operation(53, offsets=MOVED)
        for kind, text in ((stackeval.PRIMITIVE, "a primitive: 3ds Max's order of its vertices is not known"),
                           (stackeval.EXTRUSION, "an extrusion \(not measured\)"),
                           (stackeval.TRIANGULATED, "not 3ds Max's own polygons"),
                           (None, "not 3ds Max's own polygons")):
            self.refused("^the mesh below is %s$" % text, move, carrier=polygons()._replace(kind=kind, order=None))
        # an Editable Poly the reader renumbered without a dead vertex (dead faces only): not measured
        dead = stackeval.of_base(mesh(QUAD, POLYGONS, stored_faces=3), stackeval.EDITABLE_POLY)
        self.refused("^the mesh below is an Editable Poly with dead faces \(not measured\)$", move, carrier=dead)

    def test_a_dead_vertex_s_offset_is_dropped(self):
        """stack_bases' FixtureBaseEPolyDead: the offsets count the stored vertices, a dead one included; each goes to
        its live vertex, the dead one's is dropped. A remap that does not fit the offsets is refused."""
        data = mesh(QUAD, POLYGONS, stored_vertices=6, stored_faces=3)
        data.vertex_remap = numpy.asarray([0, 1, -1, 2, 3, 4], dtype=numpy.int64)
        c = stackeval.of_base(data, stackeval.EDITABLE_POLY)
        stored = MOVED[:2] + [(9.0, 9.0, 9.0)] + MOVED[2:]
        out, _ = run(poly_operation(53, offsets=stored), carrier=c)
        self.assertEqual(out.data.positions.tolist(), (numpy.asarray(QUAD) + numpy.asarray(MOVED)).tolist())
        self.assertEqual((out.order, out.kind, out.remap), (None, stackeval.EDITABLE_POLY, None))
        # a second Edit Poly above it: what 3ds Max's offsets count there is not shown
        self.refused("^the mesh below is an Editable Poly with dead vertices under another Edit Poly \(not "
                     "measured\)$", poly_operation(53, offsets=stored), carrier=out)
        self.refused("^its offsets are of 5 vertices, the mesh below stores 6$", poly_operation(53, offsets=MOVED),
                     carrier=c)
        data.vertex_remap = numpy.asarray([0, 1, -1, 2, 3, 5], dtype=numpy.int64)  # past the live vertices
        self.refused("^its offsets are of 6 vertices, the mesh below stores 6$", poly_operation(53, offsets=stored),
                     carrier=stackeval.of_base(data, stackeval.EDITABLE_POLY))

    def test_an_editable_mesh_s_vertices(self):
        """stack_bases' FixtureBaseEPolyMesh: on an Editable Mesh the modifier's vertices are the mesh's, in order;
        its polygons the triangles joined across their hidden edges, which the data does not have: after it no
        order and no kind a rule knows (a Smooth or an Edit Mesh above refuses)."""
        tris = stackeval.of_base(mesh(QUAD, [[0, 1, 2], [0, 2, 3], [0, 1, 4]]), stackeval.EDITABLE_MESH)
        out, _ = run(poly_operation(53, offsets=MOVED), carrier=tris)
        self.assertEqual(out.data.positions.tolist(), (numpy.asarray(QUAD) + numpy.asarray(MOVED)).tolist())
        self.assertEqual(out.data.loop_vertices.tolist(), tris.data.loop_vertices.tolist())
        self.assertEqual((out.order, out.kind), (None, None))
        # never edited: the same, for the same reason
        out, _ = run(carrier=tris)
        self.assertEqual((out.order, out.kind), (None, None))

    def test_a_context_matrix_that_is_not_a_rotation_and_a_translation(self):
        for what, tm in NOT_RIGID_CONTEXTS.items():
            with self.subTest(what):
                self.refused("^its context matrix is not a rotation and a translation$",
                             poly_operation(53, offsets=MOVED), tm=tm)

    def test_a_transform_without_its_offsets(self):
        self.refused("^operation 53 has no per-node data \\(0x0238\\)$", poly_operation(53, data=False))
        self.refused("^operation 53 has no offsets \\(0x12C3\\)$", poly_operation(53))

    def test_an_offset_not_finite(self):
        bad = MOVED[:2] + [(0.0, float("inf"), 0.0)] + MOVED[3:]
        self.refused("^its edit cannot be read: operation 0's offset 2 not finite$", poly_operation(53, offsets=bad))

    def test_data_that_cannot_be_read(self):
        with self.assertRaisesRegex(stackeval.Refused, "^no per-node data \\(0x2512\\)$"):
            edit_poly.evaluate(None, edit_poly_modifier(None), polygons())
        with self.assertRaisesRegex(stackeval.Refused, "^no modifier context$"):
            edit_poly.evaluate(None, edit_poly_modifier(None)._replace(context=None), polygons())
        self.refused("^its edit cannot be read: operation 0: 48 bytes for 5 offsets$",
                     poly_operation(53, offsets=MOVED[:4], count=5))


if __name__ == "__main__":
    unittest.main()
