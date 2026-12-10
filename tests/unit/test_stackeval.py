# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests of maxdrop/convert/stackeval/, the modifiers evaluated on a mesh: no Blender. The carrier's order, the
registry and the key part; Smooth on stack_deform's six Smooth nodes against 3ds Max's own hard edges (the sidecar's
probed triangles and groups); its rules on small meshes: triangles by their own normals (P1, settled by
stack_bases), a primitive's flat polygons, auto smooth off, the refusals.

    python -I -m unittest discover tests
"""
import math
import os
import sys
import types
import unittest
from unittest import mock

_TESTS = "maxdrop_unit_tests"  # tests/unit as a package: its files share their support modules, alone or under discover
if _TESTS not in sys.modules:
    _tests = types.ModuleType(_TESTS)
    _tests.__path__ = [os.path.dirname(os.path.abspath(__file__))]
    sys.modules[_TESTS] = _tests
from maxdrop_unit_tests.stackeval_support import (  # noqa: E402 (after the loader)
    classids, deform_smooth_nodes, FakeBlock, hard_edges, hard_from_triangles, mesh, numpy, pblock, ROOT,
    sidecar, smooth, smooth_modifier, stackeval,
)

# a quad split into two triangles along (1, 2), the second lifted at vertex 3: folded along the shared edge
FOLDED = [(0, 0, 0), (1, 0, 0), (0, 1, 0), (1, 1, 1)]
TRIANGLES = [[0, 1, 2], [1, 3, 2]]


@unittest.skipIf(numpy is None, "numpy missing")
class Carrier(unittest.TestCase):

    def test_order_from_the_base_kind(self):
        tri = mesh(FOLDED, TRIANGLES)
        self.assertEqual(stackeval.order_of(stackeval.EDITABLE_MESH, tri), stackeval.TRIANGLES)
        self.assertEqual(stackeval.order_of(stackeval.EDITABLE_POLY, tri), stackeval.POLYGONS)
        # dead vertices or faces dropped by the reader: the order is not 3ds Max's
        self.assertIsNone(stackeval.order_of(stackeval.EDITABLE_POLY, mesh(FOLDED, TRIANGLES, stored_vertices=5)))
        self.assertIsNone(stackeval.order_of(stackeval.EDITABLE_POLY, mesh(FOLDED, TRIANGLES, stored_faces=3)))
        self.assertIsNone(stackeval.order_of(stackeval.PRIMITIVE, tri))
        self.assertIsNone(stackeval.order_of(stackeval.EXTRUSION, tri))
        c = stackeval.of_base(tri, stackeval.EDITABLE_MESH)
        self.assertEqual((c.order, c.groups_native, c.kind), (stackeval.TRIANGLES, True, stackeval.EDITABLE_MESH))

    def test_smooth_keeps_the_order_and_its_groups_are_not_native(self):
        for kind in (stackeval.EDITABLE_MESH, stackeval.EDITABLE_POLY, stackeval.PRIMITIVE):
            c = stackeval.of_base(mesh(FOLDED, TRIANGLES), kind)
            out, _notes = smooth.evaluate(None, smooth_modifier(), c)
            self.assertEqual((out.order, out.kind, out.groups_native), (c.order, kind, False))
            self.assertIs(out.data.positions, c.data.positions)  # Smooth moves no vertex


class Registry(unittest.TestCase):

    def test_smooth_is_registered_by_superclass_and_class_id(self):
        found = stackeval.entry(smooth_modifier())
        self.assertIs(found.evaluate, smooth.evaluate)
        self.assertFalse(found.moves)
        self.assertIsNone(found.key)
        other = smooth_modifier()._replace(superclass=classids.SC_WSMODIFIER)
        self.assertIsNone(stackeval.entry(other))
        self.assertIsNone(stackeval.entry(smooth_modifier()._replace(class_id=classids.UVW_MAP)))

    def test_the_default_key_part(self):
        m = smooth_modifier(index=9)
        self.assertEqual(stackeval.key_part(m), (9, (m.context.tm, None), None))
        self.assertEqual(stackeval.key_part(m._replace(context=None)), (9, None, None))
        held = m._replace(context=m.context._replace(data=object()), derived=40, slot=2)
        self.assertEqual(stackeval.key_part(held), (9, (m.context.tm, None), (40, 2)))
        # a part of its own, from the registry entry
        key = (classids.SC_OSMODIFIER, classids.SMOOTH)
        real = stackeval.REGISTRY[key]
        stackeval.REGISTRY[key] = real._replace(key=lambda modifier: ("own", modifier.index))
        try:
            self.assertEqual(stackeval.key_part(m), ("own", 9))
        finally:
            stackeval.REGISTRY[key] = real


@unittest.skipIf(numpy is None, "numpy missing")
class SmoothFixture(unittest.TestCase):
    """stack_deform's six Smooth nodes (Editable Poly boxes with a raised top) against the sidecar's probed mesh:
    3ds Max's triangles and groups with the modifier above the Smooth switched off."""

    @classmethod
    def setUpClass(cls):
        cls.nodes = deform_smooth_nodes()
        cls.side = sidecar()

    def test_the_hard_edges_equal_3ds_max(self):
        self.assertEqual(len(self.nodes), 6)
        counts = {}
        for name, m, data in self.nodes:
            out, notes = smooth.evaluate(None, m, stackeval.of_base(data, stackeval.EDITABLE_POLY))
            ours = hard_edges(out.data)
            self.assertEqual(ours, hard_from_triangles(self.side[name]["probed"]), name)
            counts[name] = len(ours)
            self.assertFalse((out.data.smoothing_groups == 0).any(), name)  # no face flat
            self.assertEqual(notes, (smooth.INDIRECT,) if "Indirect" in name else (), name)
        self.assertEqual(counts, {"FixtureSmoothAutoUVW": 48, "FixtureSmoothBitsUVW": 0, "FixtureSmoothIndirectUVW": 50,
                                  "FixtureSmoothAutoTurbo": 48, "FixtureSmoothBitsTurbo": 0,
                                  "FixtureSmoothIndirectTurbo": 50})


@unittest.skipIf(numpy is None, "numpy missing")
class SmoothRules(unittest.TestCase):

    def evaluate(self, m, data, kind=stackeval.EDITABLE_POLY):
        return smooth.evaluate(None, m, stackeval.of_base(data, kind))

    def test_triangles_by_their_own_normals(self):
        """P1, settled (stack_bases): a triangle mesh is evaluated by its triangles' normals: folded over the
        threshold, the edge between them is hard; flat, it is smooth."""
        for kind in (stackeval.EDITABLE_MESH, stackeval.PRIMITIVE, stackeval.TRIANGULATED):
            out, _notes = self.evaluate(smooth_modifier(), mesh(FOLDED, TRIANGLES), kind)
            self.assertEqual(hard_edges(out.data), {(1, 2)}, kind)
            flat = [(0, 0, 0), (1, 0, 0), (0, 1, 0), (1, 1, 0)]
            out, _notes = self.evaluate(smooth_modifier(), mesh(flat, TRIANGLES), kind)
            self.assertEqual(hard_edges(out.data), set(), kind)

    def test_prevent_indirect_on_triangles_is_refused(self):
        """How 3ds Max groups a triangle mesh under prevent indirect smoothing is open (stack_bases keeps one of 13
        edges over the threshold smooth): refused there, approximated on an Editable Poly."""
        for kind in (stackeval.EDITABLE_MESH, stackeval.PRIMITIVE, stackeval.TRIANGULATED):
            with self.assertRaisesRegex(stackeval.Refused, "^prevent indirect smoothing on a triangle mesh is not "
                                                           "evaluated$", msg=kind):
                self.evaluate(smooth_modifier(indirect=1), mesh(FOLDED, TRIANGLES), kind)
            out, notes = self.evaluate(smooth_modifier(auto=0, bits=3, indirect=1), mesh(FOLDED, TRIANGLES), kind)
            self.assertEqual((out.data.smoothing_groups.tolist(), notes), ([3, 3], ()), kind)
        _out, notes = self.evaluate(smooth_modifier(indirect=1), mesh(FOLDED, TRIANGLES))
        self.assertEqual(notes, (smooth.INDIRECT,))

    def test_a_cut_polygon_must_be_flat(self):
        """A primitive's polygon (or one an Edit Mesh passed on) stands for 3ds Max's triangles of it only when flat:
        a quad folded by 1e-4 radians is refused there, applied on an Editable Poly (whose polygons 3ds Max keeps);
        flat it is applied, and its triangles do not count."""
        flat = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (2, 0, 1), (2, 1, 1)]
        quads = [[0, 1, 2, 3], [1, 4, 5, 2]]
        for kind in (stackeval.PRIMITIVE, stackeval.TRIANGULATED):
            out, _notes = self.evaluate(smooth_modifier(), mesh(flat, quads), kind)
            self.assertEqual(hard_edges(out.data), {(1, 2)}, kind)  # 45 degrees
        folded = [list(q) for q in flat]
        folded[3][2] = 1e-4
        for kind in (stackeval.PRIMITIVE, stackeval.TRIANGULATED):
            with self.assertRaisesRegex(stackeval.Refused, "^a polygon of the mesh below is not flat: 3ds Max's "
                                                           "triangles of it are not known$", msg=kind):
                self.evaluate(smooth_modifier(), mesh(folded, quads), kind)
        for kind in (stackeval.EDITABLE_POLY, stackeval.EDITABLE_MESH):
            out, _notes = self.evaluate(smooth_modifier(), mesh(folded, quads), kind)
            self.assertEqual(hard_edges(out.data), {(1, 2)}, kind)
        # within PLANAR of flat: applied; the threshold band 2 PLANAR wider than on an Editable Poly
        folded[3][2] = 1e-6
        out, _notes = self.evaluate(smooth_modifier(), mesh(folded, quads), stackeval.PRIMITIVE)
        self.assertEqual(hard_edges(out.data), {(1, 2)})
        near = math.pi / 4 + 1.5 * smooth.PLANAR
        with self.assertRaisesRegex(stackeval.Refused, "an edge meets at its threshold"):
            self.evaluate(smooth_modifier(threshold=near), mesh(flat, quads), stackeval.PRIMITIVE)
        out, _notes = self.evaluate(smooth_modifier(threshold=near), mesh(flat, quads), stackeval.EDITABLE_POLY)
        self.assertEqual(hard_edges(out.data), set())

    def test_auto_smooth_off_gives_the_bits(self):
        out, notes = self.evaluate(smooth_modifier(auto=0, bits=5, indirect=1), mesh(FOLDED, TRIANGLES))
        self.assertEqual(out.data.smoothing_groups.tolist(), [5, 5])
        self.assertEqual(notes, ())  # prevent indirect matters only with auto smooth on
        out, _notes = self.evaluate(smooth_modifier(auto=0, bits=0), mesh(FOLDED, TRIANGLES))
        self.assertEqual(out.data.smoothing_groups.tolist(), [0, 0])  # every face flat
        out, _notes = self.evaluate(smooth_modifier(auto=0, bits=-1), mesh(FOLDED, TRIANGLES))
        self.assertEqual(out.data.smoothing_groups.tolist(), [0xFFFFFFFF] * 2)  # an int's sign bit is group 32

    def test_a_smooth_above_an_extrusion_is_refused(self):
        with self.assertRaisesRegex(stackeval.Refused, r"^the mesh below is an extrusion \(not measured\)$"):
            self.evaluate(smooth_modifier(), mesh(FOLDED, TRIANGLES), stackeval.EXTRUSION)

    def test_refusals(self):
        data = mesh(FOLDED, TRIANGLES)
        cases = [(smooth_modifier(blocks={}), "no parameter block"),
                 (smooth_modifier(threshold=float("nan")), "threshold is not a number"),
                 (smooth_modifier(threshold=pblock.Animated(3)), "parameter 1 is animated"),
                 (smooth_modifier(blocks={0: FakeBlock({0: 1, 1: 0.5, 2: 0})}), "parameter 3 is not stored"),
                 (smooth_modifier(bits="x"), "parameter 2 is not a number")]
        # the fold's angle exactly: the side 3ds Max takes is open
        normals = []
        for tri in TRIANGLES:
            p = numpy.asarray(FOLDED, dtype=numpy.float64)[tri]
            n = numpy.cross(p[1] - p[0], p[2] - p[0])
            normals.append(n / numpy.linalg.norm(n))
        fold = math.acos(float(normals[0] @ normals[1]))
        cases.append((smooth_modifier(threshold=fold), "an edge meets at its threshold"))
        cases.append((smooth_modifier(threshold=fold + 0.5e-6), "an edge meets at its threshold"))
        for m, text in cases:
            with self.assertRaisesRegex(stackeval.Refused, text, msg=text):
                self.evaluate(m, data)
        # just past the guard the edge is decided
        out, _notes = self.evaluate(smooth_modifier(threshold=fold + 1e-5), data)
        self.assertEqual(hard_edges(out.data), set())
        out, _notes = self.evaluate(smooth_modifier(threshold=fold - 1e-5), data)
        self.assertEqual(hard_edges(out.data), {(1, 2)})

    def test_a_face_without_a_normal_is_refused_under_auto_smooth(self):
        line = mesh([(0, 0, 0), (1, 0, 0), (2, 0, 0), (0, 1, 0)], [[0, 1, 2], [0, 3, 1]])
        with self.assertRaisesRegex(stackeval.Refused, r"a face has no normal \(zero area\)"):
            self.evaluate(smooth_modifier(), line)
        out, _notes = self.evaluate(smooth_modifier(auto=0, bits=1), line)  # no normal needed
        self.assertEqual(out.data.smoothing_groups.tolist(), [1, 1])

    def test_prevent_indirect_hardens_every_edge_over_the_threshold(self):
        """A fan of six triangles around a centre, its rim at six heights: five edges under the threshold join them
        all into one region, the sixth (41 degrees, between faces 1 and 2) is smooth by auto smooth (inside the
        region) and hard with prevent indirect."""
        heights = [0.2, 0.48, 0.39, 0.61, 0.25, 0.1]
        p = [(0, 0, 0)] + [(math.cos(math.pi * k / 3), math.sin(math.pi * k / 3), h) for k, h in enumerate(heights)]
        fan = [[0, 1 + k, 1 + (k + 1) % 6] for k in range(6)]
        normals = []
        for tri in fan:
            q = numpy.asarray(p, dtype=numpy.float64)[tri]
            n = numpy.cross(q[1] - q[0], q[2] - q[0])
            normals.append(n / numpy.linalg.norm(n))
        angles = [math.degrees(math.acos(float(normals[k] @ normals[(k + 1) % 6]))) for k in range(6)]
        self.assertEqual([k for k in range(6) if angles[k] > 30.0], [1], angles)
        out, notes = self.evaluate(smooth_modifier(), mesh(p, fan))
        self.assertEqual(hard_edges(out.data), set())
        self.assertEqual(notes, ())
        out, notes = self.evaluate(smooth_modifier(indirect=1), mesh(p, fan))
        self.assertEqual(hard_edges(out.data), {(0, 3)})
        self.assertEqual(notes, (smooth.INDIRECT,))
        self.assertFalse((out.data.smoothing_groups == 0).any())

    def test_more_than_32_groups_are_refused(self):
        clique = [(x, y) for x in range(33) for y in range(x + 1, 33)]  # 33 faces, each hard against every other
        with self.assertRaisesRegex(stackeval.Refused, "more than 32 smoothing groups needed"):
            smooth._assigned(33, [], [], clique)
        self.assertEqual(len(set(smooth._assigned(32, [], [], [p for p in clique if max(p) < 32]))), 32)
        # the same through the regions' colouring: 33 regions of one face each, every one next to every other
        pairs = numpy.asarray(clique, dtype=numpy.int64)
        with self.assertRaisesRegex(stackeval.Refused, "more than 32 smoothing groups needed"):
            smooth._coloured(numpy, numpy.arange(33), pairs[:, 0], pairs[:, 1], numpy.zeros((0, 2), dtype=numpy.int64))
        few = pairs[pairs.max(axis=1) < 32]
        got = smooth._coloured(numpy, numpy.arange(32), few[:, 0], few[:, 1], numpy.zeros((0, 2), dtype=numpy.int64))
        self.assertEqual(len(set(got.tolist())), 32)

    def test_the_bits_are_3ds_max_s(self):
        """Auto smooth's own bits, not only its hard edges: stack_smoothed's folded grid of 15 regions (its probed mesh,
        six bits); by vertex, not by edge, which would hand out three."""
        record = sidecar(os.path.join(ROOT, "tests", "fixtures", "stack_smoothed.eval.jsonl"))["FixtureSmSmooth"]
        below = record["probed"]
        out, _notes = self.evaluate(smooth_modifier(threshold=math.radians(10)),
                                    mesh(below["verts"], below["faces"]))
        self.assertEqual(out.data.smoothing_groups.tolist(), below["sg"])
        self.assertEqual(len(set(below["sg"])), 6)

    def test_more_than_32_regions_in_one_vertex(self):
        """A pleated fan of 40 triangles, every edge hard: no bit for each region around the hub; by edge two do."""
        n = 40
        p = [(0, 0, 0)] + [(math.cos(2 * math.pi * k / n), math.sin(2 * math.pi * k / n), 0.3 * (k % 2))
                           for k in range(n)]
        out, _notes = self.evaluate(smooth_modifier(threshold=math.radians(10)),
                                    mesh(p, [[0, 1 + k, 1 + (k + 1) % n] for k in range(n)]))
        self.assertEqual(len(hard_edges(out.data)), n)
        self.assertEqual(sorted(set(out.data.smoothing_groups.tolist())), [1, 2])

    def test_a_mesh_of_another_kind_is_refused(self):
        with self.assertRaisesRegex(stackeval.Refused, r"^the mesh below is of another kind \(not measured\)$"):
            self.evaluate(smooth_modifier(), mesh(FOLDED, TRIANGLES), None)

    def test_a_pair_both_smooth_and_hard_is_refused(self):
        groups = numpy.asarray(smooth._assigned(2, [0], [1], []), dtype=numpy.uint32)
        empty = numpy.zeros(0, dtype=numpy.int64)
        with self.assertRaisesRegex(stackeval.Refused, "cannot be given"):
            smooth._check(numpy, groups, numpy.array([0]), numpy.array([1]), numpy.array([0]), numpy.array([1]),
                          numpy.zeros((0, 2), dtype=numpy.int64))
        smooth._check(numpy, groups, numpy.array([0]), numpy.array([1]), empty, empty,
                      numpy.zeros((0, 2), dtype=numpy.int64))

    def test_a_hard_edge_of_three_faces_inside_one_region(self):
        """Three coplanar triangles on one edge (0, 1), the first two (in loop order) joined in one region through
        the fourth: the edge of three faces stays hard, its first two faces share no group, each shares one with the
        fourth (the greedy assignment, not one bit per region)."""
        p = [(0, 0, 0), (1, 0, 0), (0.5, 1, 0), (0.5, -1, 0), (0.5, 0.5, 0.001)]
        faces = [[0, 1, 2], [0, 1, 4], [1, 0, 3], [4, 1, 2]]
        with mock.patch.object(smooth, "_by_vertex", side_effect=AssertionError("one bit per region")):
            out, _notes = self.evaluate(smooth_modifier(threshold=math.radians(80)), mesh(p, faces))
        g = out.data.smoothing_groups.tolist()
        self.assertEqual(g[0] & g[1], 0)
        self.assertTrue(g[0] & g[3] and g[1] & g[3], g)
        self.assertEqual(hard_edges(out.data), {(0, 1)})

if __name__ == "__main__":
    unittest.main()
