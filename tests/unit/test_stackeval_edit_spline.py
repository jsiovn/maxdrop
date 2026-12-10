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
from unittest import mock

_TESTS = "maxdrop_unit_tests"  # tests/unit as a package: its files share their support modules, alone or under discover
if _TESTS not in sys.modules:
    _tests = types.ModuleType(_TESTS)
    _tests.__path__ = [os.path.dirname(os.path.abspath(__file__))]
    sys.modules[_TESTS] = _tests
from maxdrop_unit_tests.stackeval_support import (  # noqa: E402 (after the loader)
    cfb, classids, conv, edit_spline, edit_spline_data, edit_spline_modifier, EDITS, EDITS_SIDECAR, edits_spline_nodes, extrude,
    MOVED_CONTEXT, NOT_RIGID_CONTEXTS, numpy, reader_modifiers, reader_scene, ROOT, shapes, sidecar,
    spline_record, stackeval, stored_spline, TURNED_CONTEXT,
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

    def test_under_a_turned_and_moved_context_the_offsets_stay_in_object_space(self):
        # stack_contexts: a shared Edit Spline's offsets are stored in each node's object space; the context is not
        # applied
        for tm in (MOVED_CONTEXT, TURNED_CONTEXT):
            got, _notes = run(edit_spline_data(mapped(moved={4: (0.0, 2.0, 0.0)})), tm=tm)
            self.assertEqual(got.splines[0].knots[1].point, (-1.0, 3.0, 0.0))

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
        for what, tm in NOT_RIGID_CONTEXTS.items():
            with self.subTest(what):
                self.assert_refused(edit_spline_data(mapped()),
                                    "its context matrix is not a rotation and a translation", tm=tm)
        # the stored shape (records -1) under another context than the identity: stack_contexts holds mapped records
        # only
        other = [stored_spline([knot(5, 5), knot(-5, 5), knot(-5, -5)], False)]
        for tm in (MOVED_CONTEXT, TURNED_CONTEXT):
            self.assert_refused(edit_spline_data([spline_record(-1, -1)] * 12, stored=other),
                                "its stored shape under a context matrix other than the identity is not evaluated",
                                tm=tm)
        self.assert_refused(edit_spline_data([spline_record(-1, -1)] * 12), "no stored shape")
        self.assert_refused(edit_spline_data([spline_record(-1, -1)] * 12, stored=[]),
                            "its stored shape holds no spline")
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


@unittest.skipIf(numpy is None, "numpy missing")
@unittest.skipUnless(os.path.exists(EDITS) and os.path.exists(EDITS_SIDECAR), "no stack_edits")
class ShapeStage(unittest.TestCase):
    """The shape stage of convert/scene/stack.py (_evaluated, _shaped) on stack_edits and extrude.max."""

    @classmethod
    def setUpClass(cls):
        cls.desc = conv.read(EDITS)
        cls.side = sidecar(EDITS_SIDECAR)

    def by_name(self, desc=None):
        return {n.name: n for n in (desc or self.desc).nodes}

    def test_the_extrude_above_an_edit_spline_is_made(self):
        node = self.by_name()["FixtureESplExtrude"]
        self.assertEqual((node.kind, node.applied, node.modifiers), (conv.MESH, ("Edit Spline", "Extrude"), ()))
        md = self.desc.meshes[node.mesh]
        want = self.side["FixtureESplExtrude"]["eval"]
        got = numpy.asarray(md.positions, dtype=numpy.float64) / self.desc.meters
        self.assertEqual((len(got), int((md.loop_totals - 2).sum())), (len(want["verts"]), len(want["faces"])))
        self.assertEqual(sorted(map(tuple, numpy.round(got, 4).tolist())),
                         sorted(map(tuple, numpy.round(numpy.asarray(want["verts"], dtype=numpy.float64), 4)
                                    .tolist())))

    def test_the_curves_apply_their_edit_spline(self):
        nodes = self.by_name()
        for name in ("FixtureESplPlain", "FixtureESplKnot", "FixtureESplAdded", "FixtureESplKnotWide"):
            node = nodes[name]
            self.assertEqual((node.kind, node.applied, node.modifiers), (conv.CURVE, ("Edit Spline",), ()), name)
            cd = self.desc.curves[node.curve]
            want = self.side[name]["eval"]["splines"]
            got = [p for sp in cd.splines for p in sp.points]
            numpy.testing.assert_allclose(numpy.asarray(got) / self.desc.meters,
                                          [k["pos"] for w in want for k in w["knots"]], atol=1e-4, err_msg=name)
        self.assertFalse([r for _i, r in self.desc.issues if "Edit Spline" in r])

    def test_a_refused_edit_spline_keeps_the_base_shape_a_curve(self):
        """Refused: one issue, the shape below drawn as a curve, the Extrude above it not made (today's issue)."""
        def refusing(_scene, _m, _shape):
            raise stackeval.Refused("refused here")

        with mock.patch.dict(stackeval.SHAPES, {(classids.SC_OSMODIFIER, classids.EDIT_SPLINE): refusing}):
            desc = conv.read(EDITS)
        nodes = self.by_name(desc)
        node = nodes["FixtureESplExtrude"]
        self.assertEqual((node.kind, node.applied, node.modifiers), (conv.CURVE, (), ("Extrude", "Edit Spline")))
        mine = sorted(r for i, r in desc.issues if i == node.index)
        self.assertEqual(mine, ["extrude: an Extrude above Edit Spline is not evaluated: the shape is a curve",
                                "modifiers: Edit Spline not applied: refused here"])
        knot = nodes["FixtureESplKnot"]
        self.assertEqual((knot.kind, knot.applied), (conv.CURVE, ()))
        self.assertEqual(desc.curves[knot.curve].splines[0].points[1][0] / desc.meters, -15.0)  # not moved

    def test_shaped_keeps_the_edits_of_one_base_apart(self):
        """_shaped on one base for two Edit Splines that differ only in their per-node slot (the context's data):
        two stage keys, two shapes, two extrusions (also made again once dropped); a repeat is the cached _Shaped; a
        refusal is named once per stage key; the base's stages go with runs.drop."""
        with cfb.CompoundFile(os.path.join(ROOT, "tests", "fixtures", "extrude.max")) as cf:
            sc = reader_scene.Scene.from_file(cf)
            stacks = reader_modifiers.Modifiers(sc)
            node = next(i for i in sc.walk() if sc.node(i).name == "FixtureExtRect")
            obj = sc.node(node).object
            base = sc.object_stack(obj).base
            ext = [m for m in stacks.object_stack(obj).modifiers if m.renders][0]
            desc, shape_of, runs = conv.SceneDescription(1.0), {}, conv._Runs()
            sh = conv._shape(sc, desc, shape_of, base, node)
            n = 3 * len(sh.splines[0].knots)
            a = edit_spline_modifier(edit_spline_data(mapped(n, {4: (1.0, 0.0, 0.0)})), index=21)
            b = a._replace(context=a.context._replace(data=edit_spline_data(mapped(n, {4: (0.0, 2.0, 0.0)}))),
                           slot=1)
            sa, sb = (conv._shaped(sc, desc, shape_of, runs, base, (m,), node) for m in (a, b))
            self.assertNotEqual(sa.key, sb.key)
            self.assertEqual((sa.done, sb.done, sa.stop, sb.stop), ((a,), (b,), None, None))
            moved = [s.shape.splines[0].knots[1].point for s in (sa, sb)]
            p = sh.splines[0].knots[1].point
            self.assertEqual(moved, [(p[0] + 1.0, p[1], p[2]), (p[0], p[1] + 2.0, p[2])])
            self.assertIs(conv._shaped(sc, desc, shape_of, runs, base, (a,), node + 1), sa)
            extrusions = conv._Extrusions(sc, desc, shape_of, [0])
            da, db = (extrusions.get(base, ext, node, shaped=s) for s in (sa, sb))
            self.assertFalse(numpy.array_equal(da.positions, db.positions))
            extrusions.drop(base)
            numpy.testing.assert_array_equal(extrusions.get(base, ext, node, shaped=sb).positions, db.positions)

            def refusing(_scene, _m, _shape):
                raise stackeval.Refused("refused here")

            c = a._replace(index=22)
            with mock.patch.dict(stackeval.SHAPES, {(classids.SC_OSMODIFIER, classids.EDIT_SPLINE): refusing}):
                refused = [conv._shaped(sc, desc, shape_of, runs, base, (c,), k) for k in (node, node + 1)]
        self.assertEqual([(s.stop, s.done, s.key, s.shape) for s in refused], [(0, (), (), sh)] * 2)
        self.assertEqual(len([r for _i, r in desc.issues if r.endswith(" not applied: refused here")]), 1)
        runs.drop(base)
        self.assertNotIn(base, runs.shaped)

    def test_each_edit_gets_its_own_curve_and_extrusion(self):
        """Two nodes of one base under different edits: the caches keyed per base keep them apart; without an edit
        the keys are those of a shape without a stage."""
        path = os.path.join(ROOT, "tests", "fixtures", "extrude.max")
        with cfb.CompoundFile(path) as cf:
            sc = reader_scene.Scene.from_file(cf)
            stacks = reader_modifiers.Modifiers(sc)
            node = next(i for i in sc.walk() if sc.node(i).name == "FixtureExtRect")
            obj = sc.node(node).object
            base = sc.object_stack(obj).base
            ext = [m for m in stacks.object_stack(obj).modifiers if m.renders][0]
            desc = conv.SceneDescription(1.0)
            shape_of = {}
            sh = conv._shape(sc, desc, shape_of, base, node)
            moved = sh._replace(splines=(sh.splines[0]._replace(knots=tuple(
                k._replace(point=(k.point[0] + 1.0,) + k.point[1:]) for k in sh.splines[0].knots)),))
            a = conv._Shaped(sh, ("a",), None, (("part a",),))
            b = conv._Shaped(moved, ("b",), None, (("part b",),))
            extrusions, runs = conv._Extrusions(sc, desc, shape_of, [0]), conv._Runs()
            made = [conv._extruded(sc, desc, extrusions, runs, {}, base, ext, (), node, None, 1.0, None, s)
                    for s in (None, a, b)]
            curves = [conv._curve(sc, desc, shape_of, set(), base, node, "n", conv.controllers.IDENTITY, 1.0, s)[1]
                      for s in (None, a, b)]
        self.assertEqual([r.key for r in made], [(base, None, ext.index), (base, None, ("part a",), ext.index),
                                                 (base, None, ("part b",), ext.index)])
        self.assertEqual(curves, [(base, None), (base, None, ("part a",)), (base, None, ("part b",))])
        self.assertFalse(numpy.array_equal(made[1].carrier.data.positions, made[2].carrier.data.positions))
        numpy.testing.assert_array_equal(made[0].carrier.data.positions, made[1].carrier.data.positions)
        self.assertEqual(desc.curves[curves[2]].splines[0].points[0][0] - desc.curves[curves[1]].splines[0].points[0][0],
                         1.0)


class CurveUnderUVWMap(unittest.TestCase):
    """_evaluated on a shape with no Extrude right above its shape stage: a UVW Map above it is one issue line (3ds
    Max makes a closed shape a filled mesh, MaxDrop draws the curve); an Extrude above another modifier keeps its own line."""

    LINE = "uvw map: a UVW Map above a shape is not evaluated: the shape is a curve"
    NAMES = {21: "UVW Map", 22: "Extrude", 23: "Bend"}

    def modifier(self, index, class_id, renders=True):
        return reader_modifiers.Modifier(index, class_id, classids.SC_OSMODIFIER, self.NAMES.get(index, ""), True,
                                         True, renders, None, {}, {}, {}, None, 100, False, 0)

    def evaluated(self, *mods):
        scene = types.SimpleNamespace(entry=lambda i: types.SimpleNamespace(name=self.NAMES.get(i, "Edit Spline")))
        stacks = types.SimpleNamespace(object_stack=lambda _obj: types.SimpleNamespace(modifiers=mods))
        issues = []
        got = conv._evaluated(scene, stacks, types.SimpleNamespace(object=7), issues, 3, True)
        return got, issues

    def test_a_uvw_map_above_a_curve_is_named(self):
        uvw, bend = self.modifier(21, classids.UVW_MAP), self.modifier(23, classids.ClassId(0x42, 0))
        espl = edit_spline_modifier(None)
        for mods, stage in (((uvw,), ()), ((espl, uvw), (espl,)), ((bend, uvw), ()), ((espl, bend, uvw), (espl,))):
            got, issues = self.evaluated(*mods)
            self.assertEqual(got, (stage, None, (), ()), mods)
            self.assertEqual(issues, [(3, self.LINE)], mods)

    def test_no_line_without_a_uvw_map_or_with_an_extrude(self):
        uvw, ext = self.modifier(21, classids.UVW_MAP), self.modifier(22, classids.EXTRUDE)
        espl = edit_spline_modifier(None)
        for mods in ((espl,), (self.modifier(23, classids.ClassId(0x42, 0)),), (self.modifier(21, classids.UVW_MAP,
                                                                                               False),)):
            self.assertEqual(self.evaluated(*mods)[1], [], mods)
        self.assertEqual(self.evaluated(uvw, ext)[1],
                         [(3, "extrude: an Extrude above UVW Map is not evaluated: the shape is a curve")])
        got, issues = self.evaluated(espl, ext, uvw)
        self.assertEqual((got, issues), (((espl,), ext, (uvw,), ()), []))


if __name__ == "__main__":
    unittest.main()
