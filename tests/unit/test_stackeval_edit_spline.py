# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests of maxdrop/convert/stackeval/edit_spline.py, the Edit Spline modifier: no Blender. The Edit Spline nodes of
stack_edits against 3ds Max's own evaluated splines (tests/fixtures/stack_edits.eval.jsonl: per knot its type,
position, in and out vector; closed), FixtureESplExtrude's probed knots and its extrusion against eval; each guard on
synthetic per-node data.

    python -I -m unittest discover tests
"""
import math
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
    cfb, edit_spline, edit_spline_data, edit_spline_modifier, EDITS, EDITS_SIDECAR, edits_spline_nodes, extrude,
    IDENTITY, numpy, reader_scene, shapes, sidecar, spline_record, stackeval, stored_spline,
)

TOLERANCE = 1e-4


def knot(x, y):
    return shapes.Knot(shapes.BEZIER_CORNER, shapes.CURVE, (x, y, 0.0), (x, y - 1.0, 0.0), (x - 1.0, y, 0.0))


def shape(*splines):
    """A reader Shape of splines (lists of knots, closed), 6 steps, optimize."""
    return shapes.Shape(0x10, tuple(shapes.Spline(tuple(k), True) for k in splines), 6, True, False,
                        shapes.DEFAULT_RENDER, ("an issue of the base",))


SQUARE = [knot(1, 1), knot(-1, 1), knot(-1, -1), knot(1, -1)]


def mapped(n=12, moved=None):
    """n records, record k naming vertex k of spline 0; moved {k: offset}."""
    return [spline_record(0, k, (moved or {}).get(k, (0.0, 0.0, 0.0))) for k in range(n)]


def run(data=None, base=None, **kw):
    return edit_spline.evaluate(None, edit_spline_modifier(data, **kw), base or shape(SQUARE))


def knots_of(sh):
    return [(shapes.KNOT_NAMES[k.kind], k.point, k.in_vec, k.out_vec) for sp in sh.splines for k in sp.knots]


@unittest.skipUnless(os.path.exists(EDITS) and os.path.exists(EDITS_SIDECAR), "no stack_edits")
class StackEdits(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.nodes = {name: (m, sh, above) for name, m, sh, above in edits_spline_nodes()}
        cls.side = sidecar(EDITS_SIDECAR)

    def assert_splines(self, got, want, label):
        self.assertEqual([(len(sp.knots), sp.closed) for sp in got.splines],
                         [(len(w["knots"]), w["closed"]) for w in want], label)
        for s, (sp, w) in enumerate(zip(got.splines, want)):
            for k, (kn, wk) in enumerate(zip(sp.knots, w["knots"])):
                where = "%s spline %d knot %d" % (label, s, k)
                self.assertEqual("#" + shapes.KNOT_NAMES[kn.kind], wk["type"], where)
                for have, key in ((kn.point, "pos"), (kn.in_vec, "in"), (kn.out_vec, "out")):
                    self.assertTrue(all(abs(a - b) <= TOLERANCE for a, b in zip(have, wk[key])),
                                    "%s %s: %s vs %s" % (where, key, have, wk[key]))

    def test_the_nodes(self):
        self.assertEqual(sorted(self.nodes), sorted(["FixtureESplPlain", "FixtureESplKnot", "FixtureESplAdded",
                                                     "FixtureESplKnotWide", "FixtureESplExtrude"]))

    def test_equal_to_3ds_max(self):
        """Plain passes, Knot and KnotWide replay the move (KnotWide on the widened Rectangle: its knot at -17, not
        the stored -12), Added is the stored shape (two splines); ESplExtrude's Extrude switched off (probed)."""
        for name in ("FixtureESplPlain", "FixtureESplKnot", "FixtureESplAdded", "FixtureESplKnotWide",
                     "FixtureESplExtrude"):
            m, sh, _above = self.nodes[name]
            got, notes = edit_spline.evaluate(None, m, sh)
            self.assertEqual(notes, (), name)
            rec = self.side[name]
            self.assert_splines(got, (rec["probed"] if "probed" in rec else rec["eval"])["splines"], name)
            self.assertEqual((got.steps, got.optimize, got.adaptive, got.render), (sh.steps, sh.optimize,
                                                                                  sh.adaptive, sh.render), name)
        wide = edit_spline.evaluate(None, *self.nodes["FixtureESplKnotWide"][:2])[0]
        self.assertEqual(wide.splines[0].knots[1].point, (-17.0, 14.0, 0.0))
        self.assertEqual(len(edit_spline.evaluate(None, *self.nodes["FixtureESplAdded"][:2])[0].splines), 2)

    @unittest.skipIf(numpy is None, "numpy missing")
    def test_the_extrude_above_equals_3ds_max(self):
        """FixtureESplExtrude: the Extrude made from the edited shape has eval's 8 vertices (within 1e-4) and its 12
        triangles."""
        m, sh, above = self.nodes["FixtureESplExtrude"]
        self.assertTrue(above and extrude.is_extrude(above[0]))
        with cfb.CompoundFile(EDITS) as cf:
            params, _issues = extrude.read_params(reader_scene.Scene.from_file(cf), above[0])
        data, _issues = extrude.extrude(edit_spline.evaluate(None, m, sh)[0], params)
        want = numpy.asarray(self.side["FixtureESplExtrude"]["eval"]["verts"], dtype=numpy.float64)
        got = numpy.asarray(data.positions, dtype=numpy.float64)
        self.assertEqual(got.shape, want.shape)
        self.assertEqual(sorted(map(tuple, numpy.round(got, 4).tolist())), sorted(map(tuple, numpy.round(want, 4)
                                                                                        .tolist())))
        self.assertEqual(int((data.loop_totals - 2).sum()), len(self.side["FixtureESplExtrude"]["eval"]["faces"]))


class Rules(unittest.TestCase):

    def test_untouched_passes(self):
        base = shape(SQUARE)
        for data in (edit_spline_data(mapped(moved={1: (5.0, 0.0, 0.0)}), state=0), edit_spline_data(state=4),
                     edit_spline_data([], state=4), edit_spline_data(mapped(n=9), state=0, inputs=2)):
            got, notes = run(data, base)
            self.assertIs(got, base)
            self.assertEqual(notes, ())

    def test_offsets_follow_the_input(self):
        """Record 3k is knot k's in vector, 3k + 1 the knot, 3k + 2 its out vector; the rest of the shape stays."""
        got, _notes = run(edit_spline_data(mapped(moved={3: (1.0, 0.0, 0.0), 4: (0.0, 2.0, 0.0),
                                                         5: (0.0, 0.0, 3.0)}), state=None))
        k = got.splines[0].knots[1]
        self.assertEqual((k.in_vec, k.point, k.out_vec), ((0.0, 0.0, 0.0), (-1.0, 3.0, 0.0), (-2.0, 1.0, 3.0)))
        self.assertEqual(got.splines[0].knots[0], SQUARE[0])
        self.assertEqual((k.kind, k.segment, k.material), (SQUARE[1].kind, SQUARE[1].segment, SQUARE[1].material))
        self.assertEqual(got.issues, ())

    def test_unmapped_records_take_the_stored_shape(self):
        other = [knot(5, 5), knot(-5, 5), knot(-5, -5)]
        got, _notes = run(edit_spline_data([spline_record(-1, -1)] * 12, stored=[stored_spline(other, False)]))
        self.assertEqual([(len(sp.knots), sp.closed) for sp in got.splines], [(3, False)])
        self.assertEqual(got.splines[0].knots[0].point, (5.0, 5.0, 0.0))
        self.assertEqual((got.steps, got.optimize), (6, True))

    def assert_refused(self, data, reason, **kw):
        with self.assertRaises(stackeval.Refused) as cm:
            run(data, **kw)
        self.assertIn(reason, str(cm.exception))

    def test_refusals(self):
        partly = mapped()
        partly[4] = spline_record(-1, -1)
        self.assert_refused(edit_spline_data(partly), "some of its records")
        elsewhere = mapped()
        elsewhere[4] = spline_record(0, 5)
        self.assert_refused(edit_spline_data(elsewhere), "record 4 names spline 0 vertex 5")
        self.assert_refused(edit_spline_data(mapped(), inputs=2), "2 input splines")
        self.assert_refused(edit_spline_data(lists=[mapped(), mapped()]), "2 record lists")
        self.assert_refused(edit_spline_data(mapped(n=9)), "made on 9 Bezier vertices")
        self.assert_refused(edit_spline_data(mapped(n=12)), "2 splines", base=shape(SQUARE, SQUARE))
        turned = tuple(tuple(r) for r in IDENTITY[:3]) + ((1.0, 0.0, 0.0, 1.0),)
        self.assert_refused(edit_spline_data(mapped()), "context matrix", tm=turned)
        self.assert_refused(edit_spline_data([spline_record(-1, -1)] * 12), "no stored shape")
        self.assert_refused(edit_spline_data(mapped(moved={4: (math.inf, 0.0, 0.0)})), "cannot be read")
        self.assert_refused(None, "no per-node data")

    def test_no_context(self):
        m = edit_spline_modifier(None)._replace(context=None)
        with self.assertRaises(stackeval.Refused):
            edit_spline.evaluate(None, m, shape(SQUARE))

    def test_registered_for_shapes_only(self):
        m = edit_spline_modifier(None)
        self.assertIs(stackeval.shape_entry(m), edit_spline.evaluate)
        self.assertIsNone(stackeval.entry(m))  # a mesh run ends at an Edit Spline


if __name__ == "__main__":
    unittest.main()
