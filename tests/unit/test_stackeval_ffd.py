# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests of maxdrop/convert/stackeval/ffd.py, the FFD 2x2x2, 3x3x3 and 4x4x4 modifiers: no Blender. The FFD nodes of
stack_deform, stack_ffd and stack_ffd_b against 3ds Max's own evaluated meshes (tests/fixtures/<name>.eval.jsonl:
probed, the modifier above switched off); the deform alone and each guard on synthetic modifiers.

    python -I -m unittest discover tests
"""
import collections
import json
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
    chunks, controllers, conv, DEFORM, DEFORM_SIDECAR, deform_ffd_nodes, FakeBlock, FakeScene, ffd, ffd_modifier,
    ffd_points, IDENTITY, leaf, mesh, node, numpy, pblock, REST, REST_3, ROOT, sidecar, stackeval, u32, UNIT_BOX,
)
classids = stackeval.classids

NODES = ("FixtureFFDPointsUVW", "FixtureFFDLatticeUVW", "FixtureFFDPointsTurbo", "FixtureFFDLatticeTurbo",
         "FixtureFFDSharedA", "FixtureFFDSharedB")
CUBE = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0.5, 0.5, 1.0)]
FACES = [[0, 1, 2, 3], [0, 1, 4]]
SCALED = ((2.0, 0.0, 0.0, 0.0), (0.0, 2.0, 0.0, 0.0), (0.0, 0.0, 2.0, 0.0), (0.0, 0.0, 0.0, 1.0))
FLAT = ((1.0, 0.0, 0.0, 0.0), (0.0, 1.0, 0.0, 0.0), (0.0, 0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0))


def lattice_s(positions, context_tm, lattice_tm, box):
    """s of every vertex (the lattice-normalized coordinates), float64: q = p C inverse(L), (q - min) / extent."""
    c = numpy.asarray(context_tm, dtype=numpy.float64)
    m = c @ numpy.linalg.inv(numpy.asarray(lattice_tm, dtype=numpy.float64))
    p = numpy.asarray(positions, dtype=numpy.float64)
    q = p @ m[:3, :3] + m[3, :3]
    lo, hi = numpy.asarray(box[0]), numpy.asarray(box[1])
    return (q - lo) / (hi - lo)


def outside(s):
    """How far each vertex's s lies outside 0 .. 1, on its farthest axis (0 inside)."""
    return numpy.maximum(numpy.maximum(-s, s - 1.0), 0.0).max(axis=1)


@unittest.skipIf(numpy is None, "numpy missing")
@unittest.skipUnless(os.path.exists(DEFORM) and os.path.exists(DEFORM_SIDECAR), "no stack_deform")
class StackDeform(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.nodes = deform_ffd_nodes()
        cls.side = sidecar()

    def test_the_nodes(self):
        self.assertEqual(sorted(self.nodes), sorted(NODES))

    def test_equal_to_3ds_max(self):
        for name in NODES:
            _m, data, result, _l = self.nodes[name]
            self.assertNotIsInstance(result, stackeval.Refused, name)
            out, notes = result
            want = numpy.asarray(self.side[name]["probed"]["verts"], dtype=numpy.float64)
            self.assertEqual(notes, (), name)
            self.assertEqual((out.order, out.kind, out.groups_native), (stackeval.POLYGONS, stackeval.EDITABLE_POLY,
                                                                        True), name)
            self.assertEqual(out.data.positions.dtype, numpy.float32, name)
            self.assertEqual(out.data.positions.shape, want.shape, name)
            self.assertLessEqual(float(numpy.abs(out.data.positions - want).max()), 1e-4, name)
            for field in ("loop_vertices", "loop_starts", "smoothing_groups", "material_ids"):
                self.assertTrue((getattr(out.data, field) == getattr(data, field)).all(), "%s %s" % (name, field))
            self.assertEqual(sorted(out.data.maps), sorted(data.maps), name)

    def test_the_vertices_outside_the_lattice_stay(self):
        # FixtureFFDLattice: its lattice turned and moved, 69 of the 98 vertices outside it keep their bits
        for name in ("FixtureFFDLatticeUVW", "FixtureFFDLatticeTurbo"):
            _m, data, (out, _notes), _l = self.nodes[name]
            same = (out.data.positions == data.positions).all(axis=1)
            self.assertEqual(int(same.sum()), 69, name)

    def test_the_vertices_just_outside_move(self):
        # FixtureFFDSharedA: five vertices 0.0006 outside the lattice move, those 0.035 and more outside stay
        m, data, (out, _notes), lattice_tm = self.nodes["FixtureFFDSharedA"]
        far = outside(lattice_s(data.positions, m.context.tm, lattice_tm, m.context.box))
        near = (far > 0) & (far <= ffd.TOLERANCE)
        self.assertEqual(int(near.sum()), 5)
        self.assertTrue((far[near] > 0.0005).all() and (far[near] < 0.0007).all())
        self.assertGreater(float(far[far > ffd.TOLERANCE].min()), 0.034)
        moved = (out.data.positions != data.positions).any(axis=1)
        self.assertTrue(moved[near].all())
        self.assertFalse(moved[far > ffd.TOLERANCE].any())

    def test_the_base_is_left_as_it_was(self):
        _m, data, (out, _notes), _l = self.nodes["FixtureFFDPointsUVW"]
        self.assertIsNot(out.data.positions, data.positions)
        self.assertFalse((out.data.positions == data.positions).all())

    def test_registered_and_keyed_per_context(self):
        a, b = self.nodes["FixtureFFDSharedA"][0], self.nodes["FixtureFFDSharedB"][0]
        found = stackeval.entry(a)
        self.assertIs(found.evaluate, ffd.evaluate)
        self.assertTrue(found.moves)
        self.assertIsNone(found.key)
        self.assertEqual(a.index, b.index)  # one FFD on both nodes
        self.assertNotEqual(stackeval.key_part(a), stackeval.key_part(b))  # their contexts differ

    def test_the_scene_description(self):
        nodes = {n.name: n for n in conv.read(DEFORM).nodes if n.name.startswith("FixtureFFD")}
        for name in NODES:
            node = nodes[name]
            self.assertEqual(node.modifiers, (), name)
            if name.endswith("Turbo"):
                self.assertEqual(node.applied, ("FFD 2x2x2",), name)
                self.assertEqual([c.name for c in node.converted], ["TurboSmooth"], name)
            else:
                self.assertEqual(node.applied, ("FFD 2x2x2", "UVW Map"), name)
        self.assertNotEqual(nodes["FixtureFFDSharedA"].mesh, nodes["FixtureFFDSharedB"].mesh)


# stack_ffd, stack_ffd_b and stack_ffd_c (docs/FORMAT.md "The FFD family"): per node the class applied, or None where the class is
# not evaluated (FFD(box) and FFD(cyl): ffd_spline.py, tests in test_stackeval_ffd_spline.py)
FAMILY = {
    "stack_ffd": {"FixtureFFD3Points": "FFD 3x3x3", "FixtureFFD3Lattice": "FFD 3x3x3", "FixtureFFD3Turbo": "FFD 3x3x3",
                  "FixtureFFD4Points": "FFD 4x4x4", "FixtureFFD4Lattice": "FFD 4x4x4",
                  "FixtureFFDBoxDefault": "FFD(box)", "FixtureFFDBoxCounts": "FFD(box)",
                  "FixtureFFDBoxParams": "FFD(box)", "FixtureFFDBoxSharedA": "FFD(box)",
                  "FixtureFFDBoxSharedB": "FFD(box)"},
    "stack_ffd_b": {"FixtureFFD2All": "FFD 2x2x2", "FixtureFFDFlat": "FFD 2x2x2", "FixtureFFDNoBox": "FFD 2x2x2",
                    "FixtureFFDBoxFalloff": "FFD(box)", "FixtureFFDCyl": "FFD(cyl)"},
    "stack_ffd_c": {"FixtureFFDBoxCorners": "FFD(box)", "FixtureFFDBoxAll": "FFD(box)",
                    "FixtureFFDCylAll": "FFD(cyl)", "FixtureFFDCylWide": "FFD(cyl)"},
}
LEFT = {"FixtureFFDNoBox": ("UVW Map",)}  # its UVW Map has no gizmo either: its own line, the stored channel stays


@unittest.skipIf(numpy is None, "numpy missing")
class StackFFD(unittest.TestCase):

    def test_equal_to_3ds_max(self):
        for name, expected in FAMILY.items():
            path = os.path.join(ROOT, "tests", "fixtures", name + ".max")
            with open(path[:-4] + ".eval.jsonl", encoding="ascii") as f:
                side = {r["name"]: r for r in map(json.loads, f) if r}
            desc = conv.read(path)
            issues = collections.defaultdict(list)
            for i, text in desc.issues:
                issues[i].append(text)
            nodes = {n.name: n for n in desc.nodes if n.name in expected}
            self.assertEqual(sorted(nodes), sorted(expected), name)
            for node_name, cls in expected.items():
                node = nodes[node_name]
                with self.subTest(node_name):
                    self.assertEqual([x for x in issues[node.index] if x.startswith("modifiers:")], [])
                    self.assertEqual(len(issues[node.index]), 1 if cls is None or node_name in LEFT else 0)
                    if cls is None:
                        self.assertEqual(node.applied, ())
                        # node.modifiers: top first
                        self.assertTrue(node.modifiers[-1].startswith(("FFD(box)", "FFD(cyl)")), node.modifiers)
                        continue
                    self.assertEqual(node.applied[0], cls)
                    self.assertEqual(node.modifiers, LEFT.get(node_name, ()))
                    ours = numpy.asarray(desc.meshes[node.mesh].positions, dtype=numpy.float64) / desc.meters
                    theirs = numpy.asarray(side[node_name]["probed"]["verts"], dtype=numpy.float64)
                    self.assertEqual(ours.shape, theirs.shape)
                    self.assertLessEqual(float(numpy.abs(ours - theirs).max()), 1e-4)


@unittest.skipIf(numpy is None, "numpy missing")
class Deform(unittest.TestCase):

    def test_points_at_rest_leave_the_vertices(self):
        p = numpy.asarray(CUBE, dtype=numpy.float32)
        got = ffd.deform(p, REST, SCALED, ((0.0, 0.0, 0.0), (2.0, 2.0, 2.0)), IDENTITY)
        self.assertLessEqual(float(numpy.abs(got - p).max()), 1e-6)

    def test_a_moved_point_pulls_by_its_weight(self):
        points = list(REST)
        points[7] = (2.0, 1.0, 1.0)  # corner (1, 1, 1) moved by one box width along x
        got = ffd.deform(numpy.asarray(CUBE, dtype=numpy.float32), points, IDENTITY, UNIT_BOX, IDENTITY)
        # weight of point 7 at s: sx sy sz
        want = numpy.asarray(CUBE, dtype=numpy.float64)
        want[:, 0] += want[:, 0] * want[:, 1] * want[:, 2]
        self.assertLessEqual(float(numpy.abs(got - want).max()), 1e-6)

    def test_the_tolerance(self):
        points = [(x + 1.0, y, z) for x, y, z in REST]  # every point moved by one along x
        p = numpy.asarray([(1.00099, 0.5, 0.5), (1.00101, 0.5, 0.5), (0.5, -0.00099, 0.5), (0.5, 0.5, -0.00101)],
                          dtype=numpy.float32)
        got = ffd.deform(p, points, IDENTITY, UNIT_BOX, IDENTITY)
        self.assertEqual((got != p).any(axis=1).tolist(), [True, False, True, False])
        self.assertTrue((got[[1, 3]] == p[[1, 3]]).all())  # the same bits
        self.assertAlmostEqual(float(got[0, 0]), 2.00099, places=5)  # extrapolated

    def test_a_matrix_that_cannot_be_inverted(self):
        p = numpy.asarray(CUBE, dtype=numpy.float32)
        with self.assertRaisesRegex(stackeval.Refused, "^its lattice cannot be inverted$"):
            ffd.deform(p, REST, IDENTITY, UNIT_BOX, FLAT)
        with self.assertRaisesRegex(stackeval.Refused, "^its context matrix cannot be inverted$"):
            ffd.deform(p, REST, FLAT, UNIT_BOX, IDENTITY)

    def test_a_value_that_is_not_finite(self):
        p = numpy.asarray(CUBE, dtype=numpy.float32)
        nan = tuple(tuple(float("nan") if (r, c) == (3, 0) else v for c, v in enumerate(row))
                    for r, row in enumerate(IDENTITY))
        with self.assertRaisesRegex(stackeval.Refused, "^its context matrix is not finite$"):
            ffd.deform(p, REST, nan, UNIT_BOX, IDENTITY)
        with self.assertRaisesRegex(stackeval.Refused, "^its lattice is not finite$"):
            ffd.deform(p, REST, IDENTITY, UNIT_BOX, nan)
        far = [(3e9, 3e9, 3e9)] * 8  # finite in float64, past single precision once scaled by the box
        with self.assertRaisesRegex(stackeval.Refused, "^a deformed vertex is not finite$"):
            ffd.deform(p, far, IDENTITY, ((0.0, 0.0, 0.0), (1e30, 1e30, 1e30)), IDENTITY)


@unittest.skipIf(numpy is None, "numpy missing")
class Evaluate(unittest.TestCase):
    """evaluate on synthetic modifiers: the lattice (object 3) evaluated by a patched controllers.matrix."""

    def setUp(self):
        self.carrier = stackeval.of_base(mesh(CUBE, FACES), stackeval.EDITABLE_POLY)
        self.scene = FakeScene({19: ffd_points()})
        self.lattice = (IDENTITY, [])
        patcher = mock.patch.object(controllers, "matrix", side_effect=lambda _scene, _i: self.lattice)
        patcher.start()
        self.addCleanup(patcher.stop)

    def run_ffd(self, m=None, scene=None):
        return ffd.evaluate(self.scene if scene is None else scene, m or ffd_modifier(), self.carrier)

    def refused(self, pattern, m=None, scene=None):
        with self.assertRaisesRegex(stackeval.Refused, pattern):
            self.run_ffd(m, scene)

    def test_applied(self):
        out, notes = self.run_ffd()
        self.assertEqual(notes, ())
        self.assertLessEqual(float(numpy.abs(out.data.positions - self.carrier.data.positions).max()), 1e-6)
        self.assertEqual(out._replace(data=None), self.carrier._replace(data=None))
        self.assertIs(out.data.loop_vertices, self.carrier.data.loop_vertices)

    def test_any_mesh_below(self):
        # no guard on the base kind: positions only, the order and kind pass through
        for kind in (stackeval.EDITABLE_MESH, stackeval.PRIMITIVE, stackeval.EXTRUSION):
            self.carrier = stackeval.of_base(mesh(CUBE, FACES), kind)
            out, _notes = self.run_ffd()
            self.assertEqual(out._replace(data=None), self.carrier._replace(data=None), kind)

    def test_the_deform_mode(self):
        self.refused(r"^no parameter block \(reference slot 1\)$", ffd_modifier(blocks={}))
        self.refused(r"^no parameter block \(reference slot 1\)$", ffd_modifier(blocks={0: FakeBlock({2: 0})}))
        self.refused("^parameter 2 is not stored$", ffd_modifier(deform=None))
        self.refused(r"^parameter 2 is animated \(a controller\)$", ffd_modifier(deform=pblock.Animated(7)))
        self.refused("^parameter 2 is not an integer: 0.0$", ffd_modifier(deform=0.0))
        self.refused("^parameter 2 is not an integer: False$", ffd_modifier(deform=False))
        self.refused("^deform mode 2 is not known$", ffd_modifier(deform=2))
        for cls in (classids.FFD_3X3X3, classids.FFD_4X4X4):  # all vertices: shown on FFD 2x2x2 alone
            self.refused("^deform all vertices is not evaluated$", ffd_modifier(deform=1, cls=cls))

    def test_all_vertices(self):
        # every vertex follows the weights, extrapolated: the lattice's corner (1, 1, 1) moved by one along x
        self.carrier = stackeval.of_base(mesh(CUBE + [(2.0, 2.0, 2.0)], FACES), stackeval.EDITABLE_POLY)
        points = list(REST)
        points[7] = (2.0, 1.0, 1.0)
        self.scene = FakeScene({19: ffd_points(points)})
        out, _notes = self.run_ffd(ffd_modifier(deform=1))
        self.assertLessEqual(float(numpy.abs(out.data.positions[5] - (10.0, 2.0, 2.0)).max()), 1e-5)
        inside, _notes = self.run_ffd(ffd_modifier(deform=0))
        self.assertEqual(inside.data.positions[5].tolist(), [2.0, 2.0, 2.0])  # 1.0 outside: stays
        self.assertEqual(out.data.positions[:5].tolist(), inside.data.positions[:5].tolist())

    def test_all_vertices_above_a_selection(self):
        picked = numpy.asarray([True, False, True, False, True])  # (0, 0, 0), (1, 1, 0), (0.5, 0.5, 1)
        self.carrier = self.carrier._replace(selection=stackeval.Selected(stackeval.VERTEX, picked))
        fitted = ((1.0, 0.0, 0.0, 0.0), (0.0, 1.0, 0.0, 0.0), (0.0, 0.0, 1.0, 0.0), (-0.5, -0.5, -0.5, 1.0))
        box = ((-0.5, -0.5, -0.5), (0.5, 0.5, 0.5))  # the selected vertices' around their centre
        self.run_ffd(ffd_modifier(deform=0, tm=fitted, box=box))
        self.refused(r"^deform all vertices above a sub-object selection is not evaluated \(not measured\)$",
                     ffd_modifier(deform=1, tm=fitted, box=box))

    def test_a_flat_box_above_a_selection(self):
        # the selected vertices coplanar (CUBE's bottom): their fitted box is flat in z; not shown by a fixture
        picked = numpy.asarray([True, True, True, True, False])
        self.carrier = self.carrier._replace(selection=stackeval.Selected(stackeval.VERTEX, picked))
        fitted = ((1.0, 0.0, 0.0, 0.0), (0.0, 1.0, 0.0, 0.0), (0.0, 0.0, 1.0, 0.0), (-0.5, -0.5, 0.0, 1.0))
        self.refused(r"^its context box has an axis of no extent above a sub-object selection \(not measured\)$",
                     ffd_modifier(tm=fitted, box=((-0.5, -0.5, 0.0), (0.5, 0.5, 0.0))))

    def test_a_point_controller(self):
        for slot in (3, 10):
            self.refused(r"^a point controller in reference slot %d \(animated points are not decoded\)$" % slot,
                         ffd_modifier(refs={0: 3, 1: 4, 2: 5, slot: 6}))
        self.run_ffd(ffd_modifier(refs={0: 3, 1: 4, 2: 5, 11: 6}))  # past the eight points: not one of them
        # FFD 3x3x3: 27 points in slots 3 to 29; FFD 4x4x4: 64 in 3 to 66
        self.scene = FakeScene({19: ffd_points(REST_3)})
        self.refused(r"^a point controller in reference slot 29 ", ffd_modifier(refs={0: 3, 1: 4, 2: 5, 29: 6},
                                                                                cls=classids.FFD_3X3X3))
        self.run_ffd(ffd_modifier(refs={0: 3, 1: 4, 2: 5, 30: 6}, cls=classids.FFD_3X3X3))
        self.refused(r"^a point controller in reference slot 66 ", ffd_modifier(refs={0: 3, 1: 4, 2: 5, 66: 6},
                                                                                cls=classids.FFD_4X4X4))

    def test_the_context(self):
        self.refused("^no modifier context$", ffd_modifier(context=False))
        self.refused("^its context box has an axis of no extent$", ffd_modifier(box=((0.0, 2.0, 0.0),
                                                                                      (1.0, 1.0, 1.0))))
        self.refused("^its context box is not finite$", ffd_modifier(box=((0.0, 0.0, 0.0),
                                                                           (1.0, float("inf"), 1.0))))
        self.refused("^its context matrix cannot be inverted$", ffd_modifier(tm=FLAT))

    def test_an_axis_of_no_extent(self):
        # FFD 2x2x2 (FixtureFFDFlat): s is 0 on it, so only the points at index 0 along it weigh
        flat = ((0.0, 0.0, 0.0), (1.0, 1.0, 0.0))
        self.carrier = stackeval.of_base(mesh(CUBE[:4], FACES[:1]), stackeval.EDITABLE_POLY)
        points = list(REST)
        points[0] = (-1.0, 0.0, 0.0)  # at index 0 along z: moves the vertex at (0, 0)
        points[7] = (5.0, 5.0, 5.0)  # at index 1 along z: moves nothing
        self.scene = FakeScene({19: ffd_points(points)})
        out, _notes = self.run_ffd(ffd_modifier(box=flat))
        want = numpy.asarray([(-1.0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)])
        self.assertLessEqual(float(numpy.abs(out.data.positions - want).max()), 1e-6)
        self.scene = FakeScene({19: ffd_points()})
        self.carrier = stackeval.of_base(mesh(CUBE, FACES), stackeval.EDITABLE_POLY)  # (0.5, 0.5, 1) off the plane
        self.refused(r"^a vertex off its context box's axis of no extent \(not measured\)$", ffd_modifier(box=flat))
        self.refused(r"^its context box has 2 axes of no extent \(not measured\)$",
                     ffd_modifier(box=((0.0, 0.0, 0.0), (1.0, 0.0, 0.0))))
        self.scene = FakeScene({19: ffd_points(REST_3)})
        self.refused("^its context box has an axis of no extent$", ffd_modifier(box=flat, cls=classids.FFD_3X3X3))

    def test_a_box_not_stored(self):
        # FFD 2x2x2 (FixtureFFDNoBox): the box of the mesh below, under the identity context
        points = list(REST)
        points[7] = (2.0, 1.0, 1.0)
        self.scene = FakeScene({19: ffd_points(points)})
        out, _notes = self.run_ffd(ffd_modifier(box=None))
        want, _notes = self.run_ffd(ffd_modifier(box=UNIT_BOX))  # CUBE's own box
        self.assertEqual(out.data.positions.tolist(), want.data.positions.tolist())
        self.refused(r"^no stored context box under a context matrix that is not the identity \(not measured\)$",
                     ffd_modifier(box=None, tm=SCALED))
        self.scene = FakeScene({19: ffd_points(REST_3)})
        self.refused("^no stored context box$", ffd_modifier(box=None, cls=classids.FFD_3X3X3))
        self.carrier = stackeval.of_base(mesh([], []), stackeval.EDITABLE_POLY)
        self.scene = FakeScene({19: ffd_points()})
        self.refused("^no stored context box$", ffd_modifier(box=None))

    def test_bernstein_weights(self):
        # FFD 3x3x3: the centre point (1, 1, 1), index 13, pulls by 2 s (1 - s) per axis (the last vertex inside)
        p = numpy.asarray(CUBE + [(0.25, 0.5, 0.75)], dtype=numpy.float32)
        got = ffd.deform(p, REST_3, IDENTITY, UNIT_BOX, IDENTITY)
        self.assertLessEqual(float(numpy.abs(got - p).max()), 1e-6)
        points = list(REST_3)
        points[13] = (0.5, 0.5, 1.5)
        got = ffd.deform(p, points, IDENTITY, UNIT_BOX, IDENTITY)
        s = p.astype(numpy.float64)
        want = s.copy()
        want[:, 2] += (2 * s * (1 - s)).prod(axis=1)
        self.assertLessEqual(float(numpy.abs(got - want).max()), 1e-6)
        self.assertAlmostEqual(float(got[5, 2] - p[5, 2]), (2 * 0.25 * 0.75) * 0.5 * (2 * 0.75 * 0.25), places=6)
        self.assertEqual(stackeval.entry(ffd_modifier(cls=classids.FFD_4X4X4)).evaluate, ffd.evaluate)
        with self.assertRaisesRegex(ValueError, "^9 control points"):
            ffd.deform(p, REST + REST[:1], IDENTITY, UNIT_BOX, IDENTITY)

    def test_the_control_points(self):
        self.refused(r"^its control points cannot be read: no control points \(0x0200\)$",
                     scene=FakeScene({19: chunks.index(node(0x2500, leaf(0x0300, u32(0))))[0]}))
        self.refused("^its control points cannot be read: 0x0200 of 0 bytes for 8 points$",
                     scene=FakeScene({19: ffd_points(())}))
        bad = list(REST)
        bad[2] = (0.0, float("nan"), 1.0)
        self.refused("^its control points cannot be read: control point 2 ", scene=FakeScene({19: ffd_points(bad)}))

    def test_the_lattice(self):
        self.refused(r"^no lattice transform \(reference slot 0\)$", ffd_modifier(refs={1: 4, 2: 5}))
        for fatal in (controllers.UNKNOWN_CLASS, controllers.DAMAGED, controllers.NON_FINITE):
            self.lattice = (IDENTITY, [controllers.Issue(None, 3, None, None, fatal + ": why")])
            self.refused("^its lattice cannot be evaluated: %s: why$" % fatal)
        self.lattice = (IDENTITY, [controllers.Issue(None, 3, None, None, controllers.KEYS_INTERPOLATED)])
        _out, notes = self.run_ffd()
        self.assertEqual(notes, ("lattice: %s" % controllers.KEYS_INTERPOLATED,))
        self.lattice = (FLAT, [])
        self.refused("^its lattice cannot be inverted$")

    def test_the_registry(self):
        m = ffd_modifier()
        self.assertIs(stackeval.entry(m).evaluate, ffd.evaluate)
        self.assertEqual(stackeval.key_part(m), (m.index, (m.context.tm, m.context.box), None))


if __name__ == "__main__":
    unittest.main()
