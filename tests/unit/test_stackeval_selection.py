# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests of the sub-object selection passed up a modifier stack (P2, docs/FORMAT.md "A sub-object selection below"):
what a base passes up (stackeval.of_mesh), what each modifier of the run passes on (stackeval.passed), the hook of
the modifiers that act on a selection (stackeval.selected) and FFD 2x2x2, Smooth and the stack's UVW Map on it; no
Blender. stack_select's own results against 3ds Max are in test_stackeval_sidecars.py and test_uvwmap.py; here
synthetic carriers and modifiers, stack_select read with a level remapped (each consumer refused with its line) and
stack_soft's soft selections (refused) beside their hard twins.

    python -I -m unittest discover tests
"""
import os
import re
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
    chunks, classids, controllers, conv, edit_mesh_data, edit_mesh_modifier, FakeScene, ffd, ffd_modifier, ffd_points,
    geometry, hard_edges, IDENTITY, leaf, mesh, node, numpy, poly_operation, reader_modifiers, REST, ROOT, smooth,
    smooth_modifier, stackeval, u32, UNIT_BOX,
)

SELECT = os.path.join(ROOT, "tests", "fixtures", "stack_select.max")
SOFT = os.path.join(ROOT, "tests", "fixtures", "stack_soft.max")
SOFT_LINE = "a sub-object selection below: a soft selection (not measured)"
VERTEX, FACE, OBJECT = stackeval.VERTEX, stackeval.FACE, geometry.OBJECT
# three quads in a row on the plane z = 0, and a fourth folded up along the last one's far edge
STRIP = [(0, 0, 0), (1, 0, 0), (2, 0, 0), (3, 0, 0), (0, 1, 0), (1, 1, 0), (2, 1, 0), (3, 1, 0), (3, 0, 1), (3, 1, 1)]
QUADS = [[0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6], [3, 8, 9, 7]]


def bits(cid, count, *on):
    raw = bytearray((count + 7) // 8)
    for i in on:
        raw[i // 8] |= 1 << i % 8
    return node(cid, leaf(0x2700, u32(count) + bytes(raw)))


def own(level=None, cid=0x2800, fmt="<H", soft=0):
    """A modifier's own chunk holding its level and an Edit Mesh's soft selection switch 0x2820 (None: not stored)."""
    import struct
    held = [] if level is None else [leaf(cid, struct.pack(fmt, level))]
    held += [] if soft is None else [leaf(0x2820, u32(soft))]
    return chunks.index(node(0x2500, leaf(0x2000, u32(1)), *held))[0]


def edit_poly_modifier(data, index=12, soft=0):
    """An Edit Poly reader Modifier whose context holds data, its block 0 storing soft (None: a block without it)."""
    blocks = {0: types.SimpleNamespace(block_id=0, get={}.get if soft is None else {5: soft}.get)}
    return reader_modifiers.Modifier(index, classids.EDIT_POLY, classids.SC_OSMODIFIER, "Edit Poly", True, True, True,
                                     reader_modifiers.Context(IDENTITY, None, data), blocks, {}, {}, None, 100, False,
                                     0)


def carrier(data, selection=None, order=stackeval.TRIANGLES, kind=stackeval.EDITABLE_MESH, native=True):
    return stackeval.Carrier(data, order, native, kind, selection=selection)


def mask(n, *on):
    out = numpy.zeros(n, dtype=bool)
    out[list(on)] = True
    return out


def fitted(data, level, picked):
    """The reader Context 3ds Max gives a modifier added above the selection picked (a mask of level) of data: the
    box of the selected vertices (of the selected faces' vertices) around their centre, a translation by minus it."""
    if level == FACE:
        picked = numpy.repeat(numpy.asarray(picked, dtype=bool), data.loop_totals)
        p = data.positions[numpy.unique(data.loop_vertices[picked])]
    else:
        p = data.positions[numpy.asarray(picked, dtype=bool)]
    lo, hi = p.min(axis=0).astype(float), p.max(axis=0).astype(float)
    c = (lo + hi) / 2
    tm = IDENTITY[:3] + ((float(-c[0]), float(-c[1]), float(-c[2]), 1.0),)
    return reader_modifiers.Context(tm, (tuple(lo - c), tuple(hi - c)))


@unittest.skipIf(numpy is None, "numpy missing")
class Base(unittest.TestCase):
    """What a base passes up: its SubObject as the reader kept it."""

    def of(self, **kw):
        data = mesh(STRIP, QUADS)
        so = dict(level=OBJECT, raw=0, vertices=mask(10), faces=mask(4), error=None, soft=False)
        so.update(kw)
        data.subobject = geometry.SubObject(**so)
        return stackeval.of_base(data, stackeval.EDITABLE_POLY).selection

    def test_levels(self):
        self.assertIsNone(self.of())
        self.assertIsNone(self.of(faces=None, error="damaged"))  # at object level the selection does not count
        got = self.of(level=VERTEX, raw=1, vertices=mask(10, 2, 3))
        self.assertEqual((got.level, got.mask.tolist()), (VERTEX, mask(10, 2, 3).tolist()))
        got = self.of(level=FACE, raw=3, faces=mask(4, 1))
        self.assertEqual((got.level, got.mask.tolist()), (FACE, [False, True, False, False]))
        self.assertIsNone(stackeval.of_base(mesh(STRIP, QUADS), stackeval.PRIMITIVE).selection)  # none stored

    def test_what_no_fixture_shows_is_unknown(self):
        for kw, reason in ((dict(level=None, raw=None), "the level of the object below is not stored"),
                           (dict(level=None, raw=2), "the object below is at sub-object level 2"),
                           (dict(level=None, raw=None, error="0130 of 2 bytes"), "cannot be read: 0130 of 2 bytes"),
                           (dict(level=FACE, raw=3, faces=None, error="no BitArray"),
                            "its selection cannot be read: no BitArray"),
                           (dict(level=VERTEX, raw=1), "an empty vertex selection")):
            with self.subTest(reason=reason):
                got = self.of(**kw)
                self.assertIsInstance(got, stackeval.Unknown)
                self.assertIn(reason, got.reason)

    def test_a_soft_selection_is_unknown(self):
        """Soft selection on (stack_soft) or not read, at a sub-object level: Unknown; at object level it does not
        count."""
        for level, raw in ((VERTEX, 1), (FACE, 3)):
            sel = dict(level=level, raw=raw, vertices=mask(10, 2), faces=mask(4, 1))
            self.assertEqual(self.of(soft=True, **sel), stackeval.Unknown("a soft selection"))
            self.assertEqual(self.of(soft=None, **sel),
                             stackeval.Unknown("its soft selection is not stored or cannot be read"))
        self.assertIsNone(self.of(soft=True))
        self.assertIsNone(self.of(soft=None))
        # the reader's default: an Editable Poly read without its scene (read_editable_poly) has none
        so = geometry.SubObject(VERTEX, 1, mask(10, 2), mask(4), None)
        self.assertIsNone(so.soft)


@unittest.skipIf(numpy is None, "numpy missing")
class Hook(unittest.TestCase):

    def test_selected(self):
        data = mesh(STRIP, QUADS)
        self.assertIsNone(stackeval.selected(carrier(data), VERTEX, None))
        m = mask(4, 0)
        ctx = fitted(data, FACE, m)
        self.assertEqual(ctx, reader_modifiers.Context(IDENTITY[:3] + ((-0.5, -0.5, 0.0, 1.0),),
                                                       ((-0.5, -0.5, 0.0), (0.5, 0.5, 0.0))))
        self.assertIs(stackeval.selected(carrier(data, stackeval.Selected(FACE, m)), FACE, ctx), m)
        v = mask(10, 2, 9)
        self.assertIs(stackeval.selected(carrier(data, stackeval.Selected(VERTEX, v)), VERTEX,
                                         fitted(data, VERTEX, v)), v)
        for sel, level, text in ((stackeval.Selected(FACE, m), VERTEX, "at face level"),
                                 (stackeval.Selected(VERTEX, mask(10, 1)), FACE, "at vertex level"),
                                 (stackeval.Unknown("passed up through Smooth"), FACE, "passed up through Smooth"),
                                 (stackeval.Selected(FACE, mask(5, 0)), FACE, "of 5 faces, the mesh has 4")):
            with self.subTest(text=text), self.assertRaisesRegex(stackeval.Refused, "^a sub-object selection below.*"
                                                                 + text):
                stackeval.selected(carrier(data, sel), level, ctx)

    def test_a_soft_selection_fitted_as_a_plain_one_is_refused(self):
        """A soft selection whose context is the plain selection's (a falloff that reaches no vertex outside its box):
        not applied to the plain selection, 3ds Max weighs the vertices around it."""
        data = mesh(STRIP, QUADS)
        v = mask(10, 2, 9)
        data.subobject = geometry.SubObject(VERTEX, 1, v, mask(4), None, True)
        c = stackeval.of_base(data, stackeval.EDITABLE_POLY)
        with self.assertRaisesRegex(stackeval.Refused, "^%s$" % re.escape(SOFT_LINE)):
            stackeval.selected(c, VERTEX, fitted(data, VERTEX, v))
        data.subobject = data.subobject._replace(soft=False)
        got = stackeval.selected(stackeval.of_base(data, stackeval.EDITABLE_POLY), VERTEX, fitted(data, VERTEX, v))
        self.assertEqual(got.tolist(), v.tolist())

    def test_the_context_is_the_selections(self):
        """A modifier added before the object was put in its level keeps the object's context (open): refused."""
        data = mesh(STRIP, QUADS)
        sel = carrier(data, stackeval.Selected(FACE, mask(4, 0)))
        ctx = fitted(data, FACE, mask(4, 0))
        whole = reader_modifiers.Context(IDENTITY, ((0.0, 0.0, 0.0), (3.0, 1.0, 1.0)))
        nudged = ctx._replace(box=(ctx.box[0], (0.5, 0.5, 0.001)))
        for context, text in ((whole, "is not the selection's"), (nudged, "is not the selection's"),
                              (ctx._replace(box=None), "without a stored modifier context"),
                              (None, "without a stored modifier context"),
                              (ctx._replace(tm=((float("nan"),) * 4,) + IDENTITY[1:]), "is not finite")):
            with self.subTest(text=text), self.assertRaisesRegex(stackeval.Refused, "^a sub-object selection below.*"
                                                                 + text):
                stackeval.selected(sel, FACE, context)
        # within single precision of it
        near = ctx._replace(box=(ctx.box[0], (0.5, 0.5, 0.00001)))
        self.assertIsNotNone(stackeval.selected(sel, FACE, near))

    def test_the_context_far_from_the_origin(self):
        """3ds Max's centre in single precision, 1e5 units out: still the selection's; a real offset is not."""
        data = mesh(STRIP, QUADS)
        data.positions[:] = (data.positions.astype(numpy.float64) + (1e5, 0.0, 0.0)).astype(numpy.float32)
        sel = carrier(data, stackeval.Selected(FACE, mask(4, 0)))
        ctx = fitted(data, FACE, mask(4, 0))
        step = float(numpy.spacing(numpy.float32(1e5)))
        tm = ctx.tm[:3] + ((ctx.tm[3][0] + step,) + ctx.tm[3][1:],)
        self.assertIsNotNone(stackeval.selected(sel, FACE, ctx._replace(tm=tm)))
        tm = ctx.tm[:3] + ((ctx.tm[3][0] + 0.1,) + ctx.tm[3][1:],)
        with self.assertRaisesRegex(stackeval.Refused, "is not the selection's"):
            stackeval.selected(sel, FACE, ctx._replace(tm=tm))


@unittest.skipIf(numpy is None, "numpy missing")
class Passed(unittest.TestCase):
    """What a modifier of the run passes on (stackeval.passed), per row of docs/FORMAT.md's Open list."""

    @classmethod
    def setUpClass(cls):  # not in the class body: that runs without numpy too, the skip or not
        cls.DATA = mesh(STRIP[:4], [[0, 1, 2], [1, 3, 2]])  # 4 vertices, 2 triangles

    def em(self, level, *records, incoming=None, order=stackeval.TRIANGLES, counts=(4, 2), held=None):
        m = edit_mesh_modifier(edit_mesh_data(*records, counts=counts))
        before = carrier(self.DATA, incoming, order)
        scene = FakeScene({m.index: own(level) if held is None else held})
        return stackeval.passed(scene, m, "Edit Mesh", incoming, before, before)

    def test_another_modifier(self):
        m = smooth_modifier()
        c = carrier(self.DATA)
        self.assertIsNone(stackeval.passed(None, m, "Smooth", None, c, c))
        for incoming in (stackeval.Selected(FACE, mask(2, 0)), stackeval.Unknown("x")):
            got = stackeval.passed(None, m, "Smooth", incoming, c, c)
            self.assertEqual(got, stackeval.Unknown("passed up through Smooth"))

    def test_edit_mesh(self):
        got = self.em(1, bits(0x0400, 4, 1, 3))
        self.assertEqual((got.level, got.mask.tolist()), (VERTEX, [False, True, False, True]))
        got = self.em(3, bits(0x0420, 2, 1), bits(0x0400, 4, 0))
        self.assertEqual((got.level, got.mask.tolist()), (FACE, [False, True]))
        self.assertIsNone(self.em(0, bits(0x0400, 4, 1)))  # object level: everything, the selection stored or not
        self.assertIsNone(self.em(0, bits(0x0400, 4, 1), order=None))

    def test_edit_mesh_cases_no_fixture_shows(self):
        sel = stackeval.Selected(VERTEX, mask(4, 0))
        deleted = node(0x0270, leaf(0x2700, u32(2) + b"\x01"))
        for kw, reason in ((dict(level=0, incoming=sel), "Edit Mesh at object level above it"),
                           (dict(level=1, incoming=sel), "at a sub-object level above another selection"),
                           (dict(level=1, incoming=stackeval.Unknown("x")), "above another selection"),
                           (dict(level=None), "the level of Edit Mesh is not stored"),
                           (dict(level=2), "Edit Mesh at sub-object level 2"),
                           (dict(level=1, held=own(1, fmt="<I")), "the level of Edit Mesh cannot be read"),
                           (dict(level=1, order=stackeval.POLYGONS), "at vertex level on another mesh"),
                           (dict(level=1, order=None), "on another mesh"),
                           (dict(level=1, records=()), "an empty vertex selection"),
                           (dict(level=1, records=(bits(0x0400, 4),)), "an empty vertex selection"),
                           (dict(level=1, records=(bits(0x0400, 5, 1),)), "counts 5, the mesh 4"),
                           (dict(level=3, records=(bits(0x0420, 2, 0), deleted)), "at face level deletes faces"),
                           # an edit that makes or deletes vertices or faces, at either level: not in stack_select
                           (dict(level=1, records=(bits(0x0400, 4, 1), leaf(0x0130, u32(1) + bytes(16)))),
                            "at vertex level makes vertices or faces or deletes vertices"),
                           (dict(level=3, records=(bits(0x0420, 2, 0), leaf(0x0208, u32(1) + bytes(24)))),
                            "at face level makes vertices or faces or deletes vertices"),
                           (dict(level=1, records=(bits(0x0400, 4, 1), node(0x0170, leaf(0x2700, u32(4) + b"\x01")))),
                            "at vertex level makes vertices or faces or deletes vertices"),
                           (dict(level=1, records=(leaf(0x0140, u32(9)),)), "the selection of Edit Mesh cannot be "
                                                                            "read")):
            with self.subTest(reason=reason):
                records = kw.pop("records", (bits(0x0400, 4, 1),))
                got = self.em(kw.pop("level"), *records, **kw)
                self.assertIsInstance(got, stackeval.Unknown)
                self.assertIn(reason, got.reason)

    def test_a_soft_edit_mesh_or_edit_poly(self):
        """An Edit Mesh or Edit Poly left at a sub-object level with soft selection on (stack_soft) or its switch not
        read passes up Unknown; at object level it passes everything."""
        not_read = stackeval.Unknown("its soft selection is not stored or cannot be read")
        for soft, want in ((1, stackeval.Unknown("a soft selection")), (None, not_read), (2, not_read)):
            with self.subTest(soft=soft):
                self.assertEqual(self.em(1, bits(0x0400, 4, 1), held=own(1, soft=soft)), want)
                self.assertIsNone(self.em(0, bits(0x0400, 4, 1), held=own(0, soft=soft)))
        # its switch of one byte, not a u32
        broken = chunks.index(node(0x2500, leaf(0x2800, (1).to_bytes(2, "little")), leaf(0x2820, bytes(1))))[0]
        self.assertEqual(self.em(1, bits(0x0400, 4, 1), held=broken), not_read)
        data = chunks.index(node(0x2512, bits(0x0200, 4, 2), leaf(0x0240)))[0]
        before = carrier(self.DATA, order=stackeval.POLYGONS, kind=stackeval.EDITABLE_POLY)
        for soft, want in ((1, stackeval.Unknown("a soft selection")), (None, not_read), (2, not_read)):
            with self.subTest(edit_poly=soft):
                m = edit_poly_modifier(data, soft=soft)
                got = stackeval.passed(FakeScene({m.index: own(1, 0x0100, "<I")}), m, "Edit Poly", None, before, before)
                self.assertEqual(got, want)
        m = edit_poly_modifier(data)._replace(blocks={})
        got = stackeval.passed(FakeScene({m.index: own(1, 0x0100, "<I")}), m, "Edit Poly", None, before, before)
        self.assertEqual(got, not_read)

    def test_edit_poly(self):
        data = chunks.index(node(0x2512, bits(0x0200, 4, 2), bits(0x0220, 2), leaf(0x0240)))[0]
        m = edit_poly_modifier(data)
        before = carrier(self.DATA, order=stackeval.POLYGONS, kind=stackeval.EDITABLE_POLY)
        got = stackeval.passed(FakeScene({m.index: own(1, 0x0100, "<I")}), m, "Edit Poly", None, before, before)
        self.assertEqual((got.level, got.mask.tolist()), (VERTEX, [False, False, True, False]))
        got = stackeval.passed(FakeScene({m.index: own(4, 0x0100, "<I")}), m, "Edit Poly", None, before, before)
        self.assertEqual(got, stackeval.Unknown("an empty face selection"))
        got = stackeval.passed(FakeScene({m.index: own(1, 0x0100, "<I")}), m, "Edit Poly", None,
                               before._replace(order=stackeval.TRIANGLES), before)
        self.assertIn("on another mesh", got.reason)
        no_data = edit_poly_modifier(None)
        got = stackeval.passed(FakeScene({no_data.index: own(1, 0x0100, "<I")}), no_data, "Edit Poly", None, before,
                               before)
        self.assertIn("without per-node data", got.reason)

    def test_edit_poly_records(self):
        """stack_select's Edit Polys pass a selection up above transforms alone: one that replays another record (a
        delete, a flip, a material) passes up what is not shown. A transform that moved nothing (an empty 0x0238,
        stack_epoly_b) is no record."""
        level = FakeScene({12: own(1, 0x0100, "<I")})
        before = carrier(self.DATA, order=stackeval.POLYGONS, kind=stackeval.EDITABLE_POLY)
        for ops, passes in (((poly_operation(53, offsets=[(0.0, 0.0, 0.0)] * 4),), True),
                            ((poly_operation(53, data=False) + leaf(0x0238, b""),), True),
                            ((poly_operation(70, ((58, u32(1)),), data=False, selection=(2, 0)),), False),
                            ((poly_operation(53, offsets=[(0.0, 0.0, 0.0)] * 4),
                              poly_operation(30, (), data=False, selection=(2, 1))), False)):
            data = chunks.index(node(0x2512, bits(0x0200, 4, 2), leaf(0x0240), *ops))[0]
            got = stackeval.passed(level, edit_poly_modifier(data), "Edit Poly", None, before, before)
            if passes:
                self.assertEqual((got.level, got.mask.tolist()), (VERTEX, [False, False, True, False]))
            else:
                self.assertEqual(got, stackeval.Unknown("Edit Poly at vertex level replays a record other than a "
                                                        "transform"))


@unittest.skipIf(numpy is None, "numpy missing")
class FFDOnASelection(unittest.TestCase):

    def test_deform_moves_the_selected_vertices_only(self):
        points = list(REST)
        points[7] = (2.0, 1.0, 1.0)
        p = numpy.asarray([(0.5, 0.5, 0.5)] * 3, dtype=numpy.float32)
        got = ffd.deform(p, points, IDENTITY, UNIT_BOX, IDENTITY, mask(3, 0, 2))
        self.assertEqual(got[:, 0].tolist(), [0.625, 0.5, 0.625])

    def test_evaluate(self):
        """Vertices 1 and 2 selected, the lattice fitted to them; vertex 0, on vertex 1, stays."""
        scene = FakeScene({19: ffd_points([(2.0, 1.0, 1.0) if i == 7 else p for i, p in enumerate(REST)])})
        data = mesh([(0.5, 0.5, 0.5), (0.5, 0.5, 0.5), (0, 0, 0)], [[0, 1, 2]])
        ctx = fitted(data, VERTEX, mask(3, 1, 2))
        m = ffd_modifier(tm=ctx.tm, box=ctx.box)
        with mock.patch.object(controllers, "matrix", return_value=(IDENTITY, [])):
            out, _notes = ffd.evaluate(scene, m, carrier(data, stackeval.Selected(VERTEX, mask(3, 1, 2))))
            self.assertEqual(out.data.positions[:, 0].tolist(), [0.5, 1.0, 0.0])
            for sel in (stackeval.Selected(FACE, mask(1, 0)), stackeval.Unknown("passed up through Smooth")):
                with self.assertRaisesRegex(stackeval.Refused, "^a sub-object selection below"):
                    ffd.evaluate(scene, m, carrier(data, sel))
            with self.assertRaisesRegex(stackeval.Refused, "is not the selection's"):  # the object's box
                ffd.evaluate(scene, ffd_modifier(), carrier(data, stackeval.Selected(VERTEX, mask(3, 1, 2))))
            # FFD 3x3x3 the same: its corner (2, 2, 2) moved as FFD 2x2x2's (1, 1, 1), so a vertex at s = 1 follows
            rest3 = [tuple(c / 2 for c in (i, j, k)) for i in range(3) for j in range(3) for k in range(3)]
            rest3[26] = (2.0, 1.0, 1.0)
            out, _notes = ffd.evaluate(FakeScene({19: ffd_points(rest3)}), ffd_modifier(tm=ctx.tm, box=ctx.box,
                                                                                         cls=classids.FFD_3X3X3),
                                       carrier(data, stackeval.Selected(VERTEX, mask(3, 1, 2))))
            self.assertEqual(out.data.positions[:, 0].tolist(), [0.5, 1.0, 0.0])


@unittest.skipIf(numpy is None, "numpy missing")
class SmoothOnASelection(unittest.TestCase):
    """Auto smooth on the selected faces alone, the others keeping their groups (stack_select's Sub nodes)."""

    def run_smooth(self, groups, on, m=None, native=True, faces=QUADS):
        data = mesh(STRIP, faces)
        data.smoothing_groups[:] = groups
        picked = mask(len(faces), *on)
        c = carrier(data, stackeval.Selected(FACE, picked), stackeval.POLYGONS, stackeval.EDITABLE_POLY, native)
        m = (m or smooth_modifier())._replace(context=fitted(data, FACE, picked))
        out, notes = smooth.evaluate(None, m, c)
        return out, notes

    def test_the_selection_alone(self):
        far = 1 << 19
        out, notes = self.run_smooth(far, (0, 1))
        self.assertEqual(notes, ())
        self.assertFalse(out.groups_native)
        g = out.data.smoothing_groups.tolist()
        self.assertEqual(g[2:], [far, far])  # the others keep theirs
        self.assertEqual(g[0], g[1])
        self.assertFalse(g[0] & far)
        # around the selection hard; between the two faces left alone their own groups decide (smooth)
        self.assertEqual(hard_edges(out.data), {(2, 6)})
        out, _notes = self.run_smooth(far, (1, 2, 3))  # the fold between faces 2 and 3 is over 30 degrees
        self.assertEqual(hard_edges(out.data), {(1, 5), (3, 7)})
        out, _notes = self.run_smooth(2, (0, 1))  # bit 1: above the one region's bits
        self.assertEqual(hard_edges(out.data), {(2, 6)})

    def test_groups_around_it_that_3ds_max_could_hand_out(self):
        with self.assertRaisesRegex(stackeval.Refused, "^a face around a sub-object selection below in a smoothing"):
            self.run_smooth(1, (0, 1))
        with self.assertRaisesRegex(stackeval.Refused, "smoothing group 3ds Max's auto smooth could hand out"):
            self.run_smooth([1 << 19, 1 << 19, 2, 1 << 19], (0, 1, 3))  # two regions: bits 0 and 1

    def test_refused(self):
        fin = QUADS + [[1, 5, 9, 8]]  # a fourth face on the edge (1, 5): three faces there
        for kw, text in ((dict(m=smooth_modifier(auto=0, bits=4)), "smoothing bits over a sub-object selection"),
                         (dict(m=smooth_modifier(indirect=1)), "prevent indirect smoothing over a sub-object"),
                         (dict(native=False), "whose groups are not 3ds Max's"),
                         (dict(faces=fin, on=(0,)), "an edge of more than two faces at a sub-object selection")):
            with self.subTest(text=text), self.assertRaisesRegex(stackeval.Refused, text):
                self.run_smooth(1 << 19, kw.pop("on", (0, 1)), **kw)
        data = mesh(STRIP, QUADS)
        for sel in (stackeval.Selected(VERTEX, mask(10, 0)), stackeval.Unknown("an empty face selection"),
                    stackeval.Selected(FACE, mask(4, 0))):  # its context the identity: the object's
            with self.assertRaisesRegex(stackeval.Refused, "^a sub-object selection below"):
                smooth.evaluate(None, smooth_modifier(), carrier(data, sel, stackeval.POLYGONS,
                                                                 stackeval.EDITABLE_POLY))


@unittest.skipIf(numpy is None, "numpy missing")
class StackSelectRemapped(unittest.TestCase):
    """stack_select read with a level that no fixture shows: each modifier above it refused with its line, the run's
    mesh built without it."""

    def lines(self, desc, prefix):
        names = {n.index: n.name for n in desc.nodes}
        return sorted({(names[i], x) for i, x in desc.issues if x.startswith(prefix)})

    def test_a_poly_face_level_not_listed(self):
        with mock.patch.object(geometry, "POLY_LEVELS", {0: OBJECT, 1: VERTEX}):
            desc = conv.read(SELECT)
        why = "a sub-object selection below: the object below is at sub-object level 3 (not measured)"
        self.assertEqual(self.lines(desc, "modifiers: Smooth") + self.lines(desc, "uvw map:"), [
            ("FixtureSelPolyFaceSmoothSub", "modifiers: Smooth not applied: " + why),
            ("FixtureSelPolyFaceUVWSub", "uvw map: %s: the stored channel stays" % why)])
        by = {n.name: n for n in desc.nodes}
        self.assertEqual((by["FixtureSelPolyFaceUVWSub"].applied, by["FixtureSelPolyVertFFDSub"].applied),
                         ((), ("FFD 2x2x2",)))

    def test_a_mesh_level_of_the_other_kind(self):
        """Vertex level read as face level and the other way round: the selection of that level is empty."""
        with mock.patch.object(geometry, "MESH_LEVELS", {1: OBJECT, 2: FACE, 4: VERTEX}):
            desc = conv.read(SELECT)
        why = "a sub-object selection below: an empty %s selection (not measured)"
        self.assertEqual(self.lines(desc, "modifiers: FFD") + self.lines(desc, "modifiers: Smooth")
                         + self.lines(desc, "uvw map:"), [
            ("FixtureSelMeshVertFFDSub", "modifiers: FFD 2x2x2 not applied: " + why % "face"),
            ("FixtureSelMeshFaceSmoothSub", "modifiers: Smooth not applied: " + why % "vertex"),
            ("FixtureSelMeshFaceUVWSub", "uvw map: %s: the stored channel stays" % (why % "vertex"))])


@unittest.skipIf(numpy is None, "numpy missing")
class StackSoft(unittest.TestCase):
    """stack_soft: an FFD 2x2x2 above a vertex selection with soft selection on (falloff 15, its sidecar moves 16
    vertices) refused with its line, its hard twin applied (test_stackeval_sidecars compares it with 3ds Max)."""

    def test_soft_refused_hard_applied(self):
        desc = conv.read(SOFT)
        lines = {n.index: [] for n in desc.nodes}
        for i, x in desc.issues:
            lines[i].append(x)
        got = {n.name: (n.applied, n.modifiers, lines[n.index]) for n in desc.nodes}
        refused = ["modifiers: FFD 2x2x2 not applied: " + SOFT_LINE]
        self.assertEqual(got, {
            "FixtureSoftPolyVertFFDSoft": ((), ("FFD 2x2x2",), refused),
            "FixtureSoftPolyVertFFDHard": (("FFD 2x2x2",), (), []),
            "FixtureSoftMeshVertFFDSoft": ((), ("FFD 2x2x2",), refused),
            "FixtureSoftMeshVertFFDHard": (("FFD 2x2x2",), (), []),
            "FixtureSoftEMeshVertFFDSoft": (("Edit Mesh",), ("FFD 2x2x2",), refused),
            "FixtureSoftEMeshVertFFDHard": (("Edit Mesh", "FFD 2x2x2"), (), []),
            "FixtureSoftEPolyVertFFDSoft": (("Edit Poly",), ("FFD 2x2x2",), refused),
            "FixtureSoftEPolyVertFFDHard": (("Edit Poly", "FFD 2x2x2"), (), [])})


if __name__ == "__main__":
    unittest.main()
