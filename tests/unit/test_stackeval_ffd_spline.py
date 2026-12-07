# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests of maxdrop/convert/stackeval/ffd_spline.py, the FFD(box) and FFD(cyl) modifiers, and of their counts in
maxdrop/reader/edits.py: no Blender. The fixtures' FFD(box) and FFD(cyl) nodes are compared with 3ds Max's own
evaluated meshes in test_stackeval_ffd.py (StackFFD); here the rule on values a 3ds Max probe gave (maxdrop-8gz.6.12:
a vertices-only mesh of the box [0, 0, 0] .. [30, 30, 30]) and each guard on synthetic modifiers.

    python -I -m unittest discover tests
"""
import importlib
import math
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
from maxdrop_unit_tests.stackeval_support import (  # noqa: E402 (after the loader)
    chunks, controllers, FakeBlock, FakeScene, ffd_modifier, IDENTITY, leaf, mesh, node, numpy, pblock, stackeval,
    u32,
)

classids = stackeval.classids
ffd_spline = importlib.import_module(stackeval.__name__ + ".ffd_spline")
edits = importlib.import_module(stackeval.__name__.rsplit(".", 2)[0] + ".reader.edits")

PROBE_BOX = ((0.0, 0.0, 0.0), (30.0, 30.0, 30.0))
DEFAULTS = {2: 0, 3: 0.0, 4: 25.0, 5: 25.0}  # deform only in volume, no falloff, tension and continuity 25


def rest(counts, cylinder=False):
    """The points at rest in read_ffd's order (x, or around, fastest)."""
    nx, ny, nz = counts
    out = []
    for k in range(nz):
        for j in range(ny):
            for i in range(nx):
                if cylinder:
                    r = j / (ny - 1) * math.sqrt(0.5)
                    a = 2 * math.pi * i / nx
                    out.append((0.5 + r * math.cos(a), 0.5 + r * math.sin(a), k / (nz - 1)))
                else:
                    out.append((i / (nx - 1), j / (ny - 1), k / (nz - 1)))
    return out


def own(counts, points):
    """An FFD(box)'s or FFD(cyl)'s own chunk: 0x0300 the counts, 0x0200 the points."""
    return chunks.index(node(0x2500, leaf(0x0300, struct.pack("<3I", *counts)),
                             leaf(0x0200, b"".join(struct.pack("<3f", *p) for p in points))))[0]


def modifier(values=None, cls=classids.FFD_BOX, **kw):
    v = dict(DEFAULTS)
    v.update(values or {})
    return ffd_modifier(blocks={1: FakeBlock(v)}, cls=cls, **kw)


def run(positions, points, counts, box=PROBE_BOX, t=0.0, k=0.0, everything=False, falloff=0.0, cylinder=False):
    return ffd_spline.deform(numpy.asarray(positions, dtype=numpy.float32), points, counts, IDENTITY, box, IDENTITY,
                             t, k, everything, falloff, cylinder)


@unittest.skipIf(numpy is None, "numpy missing")
class Rule(unittest.TestCase):

    def test_at_rest_a_box_leaves_the_vertices(self):
        p = numpy.random.default_rng(1).uniform(0.0, 30.0, (50, 3))
        for counts in ((4, 4, 4), (2, 3, 5), (3, 5, 2)):
            got = run(p, rest(counts), counts)
            self.assertLessEqual(float(numpy.abs(got - p).max()), 1e-4, counts)

    def test_a_corner_cell(self):
        # 3ds Max's vertices in the cell at the end of all three axes (the probe): point (3, 3, 3) at
        # [1.1, 1.05, 1.2]; a phantom beyond two or three ends is no phantom of a phantom (that rule leaves these
        # vertices 0.03 off)
        points = rest((4, 4, 4))
        points[63] = (1.1, 1.05, 1.2)
        got = run([(24.0, 24.0, 24.0), (28.0, 28.0, 28.0)], points, (4, 4, 4))
        want = [(24.127991, 24.079201, 24.220196), (29.631199, 28.938459, 30.990469)]
        self.assertLessEqual(float(numpy.abs(got - want).max()), 1e-4)

    def test_the_phantoms(self):
        # the phantom beyond (3, 3) along x and y: the mirrors along x then y and along y then x, minus the two
        # phantoms beside it, plus the corner point (the probe solved [1.1394, 0.96348, 1.85094])
        pts = numpy.asarray(rest((4, 4, 4)), dtype=numpy.float64).reshape(4, 4, 4, 3).transpose(2, 1, 0, 3).copy()
        pts[3, 3, 3] = (1.1, 1.05, 1.2)
        padded = ffd_spline.pad(numpy, pts, (True, True, True))
        self.assertLessEqual(float(numpy.abs(padded[5, 5, 4] - (1.1394, 0.96348, 1.85094)).max()), 1e-4)
        self.assertLessEqual(float(numpy.abs(padded[0, 0, 0] - (-1 / 3, -1 / 3, -1 / 3)).max()), 1e-12)
        # beyond one end: the next-but-one point mirrored in the bisector plane of the end segment
        line = numpy.zeros((3, 2, 2, 3))
        line[:, :, :] = numpy.asarray([(0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (1.0, 1.0, 0.0)])[:, None, None]
        padded = ffd_spline.pad(numpy, line, (True, False, False))
        self.assertEqual(padded.shape, (5, 2, 2, 3))
        self.assertEqual(padded[0, 0, 0].tolist(), [0.0, 1.0, 0.0])  # (1, 1, 0) mirrored in the plane x = 0.5
        self.assertEqual(padded[4, 0, 0].tolist(), [0.0, 1.0, 0.0])  # (0, 0, 0) mirrored in the plane y = 0.5
        two = ffd_spline.pad(numpy, line[:2], (True, False, False))  # two points: the line itself
        self.assertEqual(two[0, 0, 0].tolist(), [-1.0, 0.0, 0.0])

    def test_the_weights(self):
        # tension and continuity 25: Catmull-Rom; continuity 0: linear segments; tension 50: flat tangents
        u = numpy.asarray([0.0, 0.5, 1.0])
        cr = ffd_spline.weights(numpy, u, 0.0, 0.0)
        self.assertEqual(cr[1].tolist(), [-0.0625, 0.5625, 0.5625, -0.0625])
        self.assertEqual(cr[0].tolist(), [0.0, 1.0, 0.0, 0.0])
        self.assertEqual(ffd_spline.weights(numpy, u, 0.0, -1.0)[1].tolist(), [0.0, 0.5, 0.5, 0.0])
        self.assertEqual(ffd_spline.weights(numpy, u, 1.0, 0.0)[1].tolist(), [0.0, 0.5, 0.5, 0.0])
        self.assertTrue(numpy.allclose(ffd_spline.weights(numpy, numpy.linspace(-1, 2, 7), 0.3, 0.6).sum(axis=1), 1))

    def test_continuity_0_is_linear(self):
        points = rest((3, 3, 3))
        points[13] = (0.5, 0.5, 1.5)  # the centre point (1, 1, 1)
        got = run([(7.5, 15.0, 15.0)], points, (3, 3, 3), k=-1.0)
        self.assertLessEqual(float(numpy.abs(got[0] - (7.5, 15.0, 30.0)).max()), 1e-5)  # half its move

    def test_the_cylinder_at_rest(self):
        # FFD(cyl) at rest is not the identity (the spline through the hexagons): 3ds Max's own vertices
        p = [(3.0, 4.0, 5.0), (25.0, 3.0, 10.0), (29.0, 29.0, 2.0), (10.0, 20.0, 28.0)]
        want = [(3.40252, 3.98012, 5.0), (24.7078, 2.90942, 10.0), (28.5345, 29.0654, 2.0), (10.1663, 20.0234, 28.0)]
        got = run(p, rest((6, 4, 4), True), (6, 4, 4), cylinder=True)
        self.assertLessEqual(float(numpy.abs(got - want).max()), 1e-4)

    def test_the_tolerance(self):
        points = [(x + 1.0, y, z) for x, y, z in rest((2, 2, 2))]  # every point moved by one along x
        p = numpy.asarray([(1.00099, 0.5, 0.5), (1.00101, 0.5, 0.5), (0.5, -0.00099, 0.5), (0.5, 0.5, -0.00101)])
        got = run(p, points, (2, 2, 2), box=((0.0, 0.0, 0.0), (1.0, 1.0, 1.0)))
        self.assertEqual((got != p.astype(numpy.float32)).any(axis=1).tolist(), [True, False, True, False])
        # FFD(cyl): its radius over 1.001 or its height outside, as FFD(box)'s
        r = numpy.sqrt(0.5)
        c = numpy.asarray([(0.5 + r * 1.00099, 0.5, 0.5), (0.5 + r * 1.00101, 0.5, 0.5), (0.5, 0.5, 1.00099),
                           (0.5, 0.5, 1.00101), (-0.01, 0.5, 0.5)])  # the last outside the box, inside the cylinder
        points = [(x, y, z + 1.0) for x, y, z in rest((6, 2, 2), True)]
        got = run(c, points, (6, 2, 2), box=((0.0, 0.0, 0.0), (1.0, 1.0, 1.0)), cylinder=True)
        self.assertEqual((got != c.astype(numpy.float32)).any(axis=1).tolist(), [True, False, True, False, True])

    def test_all_vertices_and_the_falloff(self):
        # two points per axis, all moved by one along x: every vertex follows; a falloff f scales a vertex d
        # outside by 1 - (3 u^2 - 2 u^3), u = min(1, d / f), d its farthest axis
        points = [(x + 1.0, y, z) for x, y, z in rest((2, 2, 2))]
        box = ((0.0, 0.0, 0.0), (1.0, 1.0, 1.0))
        p = numpy.asarray([(0.5, 0.5, 0.5), (1.2, 0.5, 0.5), (1.2, 1.4, -0.1), (3.0, 0.5, 0.5)])
        got = run(p, points, (2, 2, 2), box=box, everything=True)
        self.assertLessEqual(float(numpy.abs(got[:, 0] - (p[:, 0] + 1)).max()), 1e-6)
        got = run(p, points, (2, 2, 2), box=box, everything=True, falloff=0.5)
        u = numpy.asarray([0.0, 0.4, 0.8, 1.0])
        self.assertLessEqual(float(numpy.abs(got[:, 0] - (p[:, 0] + 1 - 3 * u ** 2 + 2 * u ** 3)).max()), 1e-6)
        self.assertEqual(got[3].tolist(), p[3].astype(numpy.float32).tolist())  # beyond the falloff: stays

    def test_coincident_points_on_an_end_segment(self):
        points = rest((3, 3, 3), False)
        points[1] = points[0]  # (0, 0, 0) and (1, 0, 0): the mirror along x has no plane
        with self.assertRaisesRegex(stackeval.Refused, r"^coincident control points on an end segment of its "
                                                       r"lattice \(not measured\)$"):
            run([(1.0, 1.0, 1.0)], points, (3, 3, 3))

    def test_a_value_that_is_not_finite(self):
        far = [(3e9, 3e9, 3e9)] * 8
        with self.assertRaisesRegex(stackeval.Refused, "^a deformed vertex is not finite$"):
            run([(0.5, 0.5, 0.5)], far, (2, 2, 2), box=((0.0, 0.0, 0.0), (1e30, 1e30, 1e30)))

    def test_a_vertex_that_is_not_finite(self):
        # all vertices picks it (in volume never does: its distance is not finite): refused, never an index error
        for cylinder in (False, True):
            counts = (6, 2, 2) if cylinder else (2, 2, 2)
            points = rest(counts, cylinder)
            for bad in (float("nan"), float("inf")):
                with self.assertRaisesRegex(stackeval.Refused, "^a vertex in lattice space is not finite$"):
                    run([(0.5, 0.5, 0.5), (bad, 0.5, 0.5)], points, counts, box=((0.0, 0.0, 0.0), (1.0, 1.0, 1.0)),
                        everything=True, cylinder=cylinder)
            got = run([(0.5, 0.5, 0.5), (float("nan"), 0.5, 0.5)], points, counts,
                      box=((0.0, 0.0, 0.0), (1.0, 1.0, 1.0)), cylinder=cylinder)
            self.assertTrue(numpy.isnan(got[1, 0]))  # in volume: not picked, kept as it was

    def test_many_vertices(self):
        # gathered in blocks: the same vertices give the same result alone
        p = numpy.random.default_rng(2).uniform(0.0, 30.0, (ffd_spline.BLOCK + 7, 3))
        points = [(x + 0.1 * y, y, z * z) for x, y, z in rest((4, 3, 5))]
        got = run(p, points, (4, 3, 5))
        self.assertEqual(got[-7:].tolist(), run(p[-7:], points, (4, 3, 5)).tolist())


@unittest.skipIf(numpy is None, "numpy missing")
class Counts(unittest.TestCase):

    def test_read(self):
        self.assertEqual(edits.read_ffd_counts(own((3, 5, 2), rest((3, 5, 2)))), (3, 5, 2))
        self.assertEqual(len(edits.read_ffd(own((3, 5, 2), rest((3, 5, 2))), 30)), 30)

    def test_damaged(self):
        with self.assertRaisesRegex(edits.EditError, r"^no point counts \(0x0300\)$"):
            edits.read_ffd_counts(chunks.index(node(0x2500, leaf(0x0200, b"")))[0])
        with self.assertRaisesRegex(edits.EditError, "^0x0300 of 4 bytes, not three counts$"):
            edits.read_ffd_counts(chunks.index(node(0x2500, leaf(0x0300, u32(4))))[0])
        with self.assertRaisesRegex(edits.EditError, "^point counts 4 x 1 x 4$"):
            edits.read_ffd_counts(own((4, 1, 4), []))
        with self.assertRaisesRegex(edits.EditError, "^modifier chunk is not a container$"):
            edits.read_ffd_counts(chunks.index(leaf(0x2500, b""))[0])

    def test_the_points_are_charged(self):
        # counts come from the file: their points are charged to the read's MAX_ITEMS like every other list
        with mock.patch.object(edits, "MAX_ITEMS", 29):
            with self.assertRaisesRegex(edits.EditError, "^0x0200: more than the 29 items MaxDrop reads in one "):
                edits.read_ffd(own((3, 5, 2), rest((3, 5, 2))), 30)
        with mock.patch.object(edits, "MAX_ITEMS", 30):
            self.assertEqual(len(edits.read_ffd(own((3, 5, 2), rest((3, 5, 2))), 30)), 30)


@unittest.skipIf(numpy is None, "numpy missing")
class Evaluate(unittest.TestCase):
    """evaluate on synthetic modifiers: the lattice (object 3) evaluated by a patched controllers.matrix."""

    def setUp(self):
        self.carrier = stackeval.of_base(mesh([(0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (1.0, 1.0, 1.0), (0.2, 0.7, 0.4)],
                                              [[0, 1, 2], [0, 2, 3]]), stackeval.EDITABLE_POLY)
        self.scene = FakeScene({19: own((4, 4, 4), rest((4, 4, 4)))})
        self.lattice = (IDENTITY, [])
        patcher = mock.patch.object(controllers, "matrix", side_effect=lambda _scene, _i: self.lattice)
        patcher.start()
        self.addCleanup(patcher.stop)

    def run_it(self, m=None, scene=None):
        return ffd_spline.evaluate(self.scene if scene is None else scene, m or modifier(), self.carrier)

    def refused(self, pattern, m=None, scene=None):
        with self.assertRaisesRegex(stackeval.Refused, pattern):
            self.run_it(m, scene)

    def test_applied(self):
        out, notes = self.run_it()
        self.assertEqual(notes, ())
        self.assertLessEqual(float(numpy.abs(out.data.positions - self.carrier.data.positions).max()), 1e-6)
        self.assertEqual(out._replace(data=None), self.carrier._replace(data=None))
        self.scene = FakeScene({19: own((6, 4, 4), rest((6, 4, 4), True))})
        out, notes = self.run_it(modifier(cls=classids.FFD_CYL))
        self.assertGreater(float(numpy.abs(out.data.positions - self.carrier.data.positions).max()), 1e-3)

    def test_the_registry(self):
        for cls in (classids.FFD_BOX, classids.FFD_CYL):
            m = modifier(cls=cls)
            found = stackeval.entry(m)
            self.assertIs(found.evaluate, ffd_spline.evaluate)
            self.assertTrue(found.moves)
            self.assertEqual(stackeval.key_part(m), (m.index, (m.context.tm, m.context.box), None))

    def test_the_parameters(self):
        self.refused(r"^no parameter block \(reference slot 1\)$", ffd_modifier(blocks={}, cls=classids.FFD_BOX))
        for pid in (2, 3, 4, 5):
            self.refused("^parameter %d is not stored$" % pid, modifier({pid: None}))
            self.refused(r"^parameter %d is animated \(a controller\)$" % pid, modifier({pid: pblock.Animated(7)}))
            self.refused("^parameter %d is not a number: " % pid, modifier({pid: True}))
            self.refused("^parameter %d is not a number: " % pid, modifier({pid: float("nan")}))
        self.refused("^deform mode 2 is not known$", modifier({2: 2}))
        self.refused(r"^a falloff below 0 \(-0.5\)$", modifier({3: -0.5}))

    def test_all_vertices(self):
        # FFD(box) without a falloff (stack_ffd_c's FixtureFFDBoxAll) and FFD(cyl) (FixtureFFDCylAll) as well
        far = (2.0, 0.5, 0.5)  # outside the lattice: stays in volume, moves with all vertices
        self.carrier = stackeval.of_base(mesh([(0.0, 0.0, 0.0), (1.0, 0.0, 0.0), far], [[0, 1, 2]]),
                                         stackeval.EDITABLE_POLY)
        self.scene = FakeScene({19: own((2, 2, 2), [(x + 1.0, y, z) for x, y, z in rest((2, 2, 2))])})
        for values, want in (({2: 0}, far), ({2: 1}, (3.0, 0.5, 0.5)), ({2: 1, 3: 0.5}, far)):
            out, _notes = self.run_it(modifier(values))
            self.assertLessEqual(float(numpy.abs(out.data.positions[2] - want).max()), 1e-6, values)
        near = (1.3, 0.5, 0.5)  # 0.131 outside the cylinder's radius: moved within a falloff of 0.5, not in volume
        self.carrier = stackeval.of_base(mesh([(0.0, 0.0, 0.0), (1.0, 0.0, 0.0), near], [[0, 1, 2]]),
                                         stackeval.EDITABLE_POLY)
        self.scene = FakeScene({19: own((6, 4, 4), [(x + 1.0, y, z) for x, y, z in rest((6, 4, 4), True)])})
        out, _notes = self.run_it(modifier({2: 0}, cls=classids.FFD_CYL))
        self.assertLessEqual(float(numpy.abs(out.data.positions[2] - near).max()), 1e-6)
        out, _notes = self.run_it(modifier({2: 1, 3: 0.5}, cls=classids.FFD_CYL))
        self.assertGreater(float(out.data.positions[2][0]) - near[0], 0.1)

    def test_above_a_selection(self):
        picked = numpy.asarray([True, False, True, False])
        self.carrier = self.carrier._replace(selection=stackeval.Selected(stackeval.VERTEX, picked))
        fitted = ((1.0, 0.0, 0.0, 0.0), (0.0, 1.0, 0.0, 0.0), (0.0, 0.0, 1.0, 0.0), (-0.5, -0.5, -0.5, 1.0))
        box = ((-0.5, -0.5, -0.5), (0.5, 0.5, 0.5))  # the selected vertices' around their centre
        self.refused(r"^above a sub-object selection \(not measured\)$", modifier(tm=fitted, box=box))
        self.refused("^a sub-object selection below: its modifier context is not the selection's ")

    def test_a_point_controller(self):
        self.refused(r"^a point controller in reference slot 3 \(animated points are not decoded\)$",
                     modifier(refs={0: 3, 1: 4, 2: 5, 3: 6}))
        self.refused(r"^a point controller in reference slot 70 ", modifier(refs={0: 3, 1: 4, 2: 5, 70: 6}))

    def test_the_context(self):
        self.refused("^no modifier context$", modifier(context=False))
        self.refused(r"^no stored context box \(not measured\)$", modifier(box=None))
        self.refused(r"^its context box has an axis of no extent \(not measured\)$",
                     modifier(box=((0.0, 0.0, 0.0), (1.0, 0.0, 1.0))))
        self.refused("^its context box is not finite$", modifier(box=((0.0, 0.0, 0.0), (1.0, float("inf"), 1.0))))

    def test_the_control_points(self):
        self.refused(r"^its control points cannot be read: no point counts \(0x0300\)$",
                     scene=FakeScene({19: chunks.index(node(0x2500, leaf(0x0200, b"")))[0]}))
        self.refused("^its control points cannot be read: 0x0200 of 768 bytes for 27 points$",
                     scene=FakeScene({19: own((3, 3, 3), rest((4, 4, 4)))}))
        bad = rest((2, 2, 2))
        bad[2] = (0.0, float("nan"), 1.0)
        self.refused("^its control points cannot be read: control point 2 ", scene=FakeScene({19: own((2, 2, 2), bad)}))
        self.refused("^5 points around: 3ds Max makes 6 at least$", modifier(cls=classids.FFD_CYL),
                     scene=FakeScene({19: own((5, 4, 4), rest((5, 4, 4), True))}))

    def test_the_lattice(self):
        self.refused(r"^no lattice transform \(reference slot 0\)$", modifier(refs={1: 4, 2: 5}))
        self.lattice = (IDENTITY, [controllers.Issue(None, 3, None, None, controllers.DAMAGED + ": why")])
        self.refused("^its lattice cannot be evaluated: %s: why$" % controllers.DAMAGED)
        self.lattice = (IDENTITY, [controllers.Issue(None, 3, None, None, controllers.KEYS_INTERPOLATED)])
        _out, notes = self.run_it()
        self.assertEqual(notes, ("lattice: %s" % controllers.KEYS_INTERPOLATED,))
        self.lattice = (((1.0, 0, 0, 0), (0, 1.0, 0, 0), (0, 0, 0.0, 0), (0, 0, 0, 1.0)), [])
        self.refused("^its lattice cannot be inverted$")


if __name__ == "__main__":
    unittest.main()
