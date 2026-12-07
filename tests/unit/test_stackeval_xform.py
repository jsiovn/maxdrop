# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests of maxdrop/convert/stackeval/xform.py, the XForm modifier: no Blender. Every node of stack_xform against
3ds Max's own evaluated mesh (tests/fixtures/stack_xform.eval.jsonl: probed, the modifier above switched off); the
rule alone and each guard on synthetic modifiers.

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
    controllers, conv, IDENTITY, mesh, numpy, reader_modifiers, ROOT, stackeval, UNIT_BOX,
)
import importlib  # noqa: E402

classids = stackeval.classids
xform = importlib.import_module(stackeval.__name__ + ".xform")

XFORM = os.path.join(ROOT, "tests", "fixtures", "stack_xform.max")
NODES = ("FixtureXFormMove", "FixtureXFormTurn", "FixtureXFormScale", "FixtureXFormCenterOnly", "FixtureXFormCenter",
         "FixtureXFormAll", "FixtureXFormDirect", "FixtureXFormSharedA", "FixtureXFormSharedB", "FixtureXFormUVW",
         "FixtureXFormTurbo", "FixtureXFormReset")
APPLIED = {"FixtureXFormUVW": ("XForm", "UVW Map")}  # the others: ("XForm",)
CONVERTED = {"FixtureXFormTurbo": ["TurboSmooth"]}
TOLERANCE = 1e-4  # file units: the sidecar's single-precision positions

CUBE = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0.5, 0.5, 1.0)]
FACES = [[0, 1, 2, 3], [0, 1, 4]]
TURNED = ((0.866025, 0.5, 0.0, 0.0), (-0.5, 0.866025, 0.0, 0.0), (0.0, 0.0, 1.0, 0.0), (3.0, -2.0, 1.0, 1.0))
GIZMO = ((1.5, 0.0, 0.0, 0.0), (0.0, 0.0, 0.75, 0.0), (0.0, -1.25, 0.0, 0.0), (1.0, 2.0, 3.0, 1.0))
POSITION_XYZ = (classids.SC_CTRL_POSITION, classids.POSITION_XYZ)
BEZIER_POSITION = (classids.SC_CTRL_POSITION, classids.ClassId(0x00002008, 0))


@unittest.skipIf(numpy is None, "numpy missing")
@unittest.skipUnless(os.path.exists(XFORM), "no stack_xform")
class StackXForm(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        with open(XFORM[:-4] + ".eval.jsonl", encoding="ascii") as f:
            cls.side = {r["name"]: r for r in map(json.loads, f) if r}
        cls.desc = conv.read(XFORM)
        cls.nodes = {n.name: n for n in cls.desc.nodes}
        cls.issues = collections.defaultdict(list)
        for i, text in cls.desc.issues:
            cls.issues[i].append(text)

    def test_the_nodes(self):
        self.assertEqual(sorted(self.nodes), sorted(NODES))

    def test_equal_to_3ds_max(self):
        for name in NODES:
            node = self.nodes[name]
            with self.subTest(name):
                self.assertEqual(self.issues[node.index], [])
                self.assertEqual(node.modifiers, ())
                self.assertEqual(node.applied, APPLIED.get(name, ("XForm",)))
                self.assertEqual([c.name for c in node.converted], CONVERTED.get(name, []))
                ours = numpy.asarray(self.desc.meshes[node.mesh].positions, dtype=numpy.float64) / self.desc.meters
                theirs = numpy.asarray(self.side[name]["probed"]["verts"], dtype=numpy.float64)
                self.assertEqual(ours.shape, theirs.shape)
                self.assertLessEqual(float(numpy.abs(ours - theirs).max()), TOLERANCE)

    def test_one_mesh_per_context(self):
        # FixtureXFormSharedA and B: one XForm, two contexts
        a, b = self.nodes["FixtureXFormSharedA"], self.nodes["FixtureXFormSharedB"]
        self.assertNotEqual(a.mesh, b.mesh)


@unittest.skipIf(numpy is None, "numpy missing")
class Transform(unittest.TestCase):

    def rule(self, positions, tm, c, g):
        """p * C * T(c) * G * inverse(C), written out per vertex."""
        ctx, gm = numpy.asarray(tm, dtype=numpy.float64), numpy.asarray(g, dtype=numpy.float64)
        out = []
        for p in positions:
            v = numpy.append(numpy.asarray(p, dtype=numpy.float64), 1.0) @ ctx
            v[:3] += c
            out.append((v @ gm @ numpy.linalg.inv(ctx))[:3])
        return numpy.asarray(out)

    def test_the_rule(self):
        p = numpy.asarray(CUBE, dtype=numpy.float32)
        got = xform.transform(p, TURNED, (-4.0, -3.0, 5.0), GIZMO)
        self.assertEqual(got.dtype, numpy.float32)
        self.assertIsNot(got, p)
        self.assertLessEqual(float(numpy.abs(got - self.rule(CUBE, TURNED, (-4.0, -3.0, 5.0), GIZMO)).max()), 1e-5)

    def test_the_center_alone_moves_by_it(self):
        got = xform.transform(numpy.asarray(CUBE, dtype=numpy.float32), IDENTITY, (1.0, -2.0, 0.5), IDENTITY)
        want = numpy.asarray(CUBE, dtype=numpy.float64) + (1.0, -2.0, 0.5)
        self.assertLessEqual(float(numpy.abs(got - want).max()), 1e-6)

    def test_a_center_offset_by_the_gizmo_moves_nothing(self):
        # the panel's Center move (FixtureXFormCenterOnly): the gizmo by +d, the center by -d
        d = (4.0, 3.0, -5.0)
        g = IDENTITY[:3] + (d + (1.0,),)
        p = numpy.asarray(CUBE, dtype=numpy.float32)
        got = xform.transform(p, TURNED, tuple(-v for v in d), g)
        self.assertLessEqual(float(numpy.abs(got - p).max()), 1e-5)

    def test_refused(self):
        p = numpy.asarray(CUBE, dtype=numpy.float32)
        nan = IDENTITY[:3] + ((float("nan"), 0.0, 0.0, 1.0),)
        flat = IDENTITY[:2] + ((0.0, 0.0, 0.0, 0.0), IDENTITY[3])
        with self.assertRaisesRegex(stackeval.Refused, "^its context matrix is not finite$"):
            xform.transform(p, nan, (0.0, 0.0, 0.0), IDENTITY)
        with self.assertRaisesRegex(stackeval.Refused, "^its gizmo is not finite$"):
            xform.transform(p, IDENTITY, (0.0, 0.0, 0.0), nan)
        with self.assertRaisesRegex(stackeval.Refused, "^its context matrix cannot be inverted$"):
            xform.transform(p, flat, (0.0, 0.0, 0.0), IDENTITY)
        huge = ((1e30, 0.0, 0.0, 0.0),) + IDENTITY[1:]  # finite in float64, past single precision
        with self.assertRaisesRegex(stackeval.Refused, "^a moved vertex is not finite$"):
            xform.transform(p * 1e10, IDENTITY, (0.0, 0.0, 0.0), huge)


class _Entry(collections.namedtuple("_Entry", "superclass class_id name")):
    __slots__ = ()


class _Scene:
    """A scene stand-in for the center: classes {object: (superclass, ClassID)} and refs {object: {slot: object}}."""

    def __init__(self, classes, refs):
        self.classes, self.held = classes, refs

    def entry(self, i):
        found = self.classes.get(i)
        return None if found is None else _Entry(found[0], found[1], "Bezier Position")

    def is_a(self, i, superclass, class_id):
        return self.classes.get(i) == (superclass, class_id)

    def refs(self, i):
        if i == 99:
            raise controllers.ChunkError("object 99: 0x2035 of 3 bytes")
        return self.held.get(i, {})


def xform_modifier(refs=None, tm=IDENTITY, context=True, index=23):
    """A reader XForm: references refs (default: the gizmo in slot 0, the center in slot 1), the context tm."""
    refs = {0: 3, 1: 4} if refs is None else refs
    ctx = reader_modifiers.Context(tm, UNIT_BOX) if context else None
    return reader_modifiers.Modifier(index, classids.XFORM, classids.SC_OSMODIFIER, "XForm", True, True, True, ctx,
                                     {}, {}, refs, refs.get(0), 100, False, 0)


@unittest.skipIf(numpy is None, "numpy missing")
class Evaluate(unittest.TestCase):
    """evaluate on synthetic modifiers: the gizmo (object 3) and the center's axes (objects 5, 6, 7) evaluated by a
    patched controllers.matrix and controllers.parameter_value."""

    def setUp(self):
        self.carrier = stackeval.of_base(mesh(CUBE, FACES), stackeval.EDITABLE_POLY)
        self.scene = _Scene({4: POSITION_XYZ}, {4: {0: 5, 1: 6, 2: 7}})
        self.gizmo = (IDENTITY, [])
        self.axes = {5: (1.0, []), 6: (2.0, []), 7: (3.0, [])}
        for name, fake in (("matrix", lambda _scene, _i: self.gizmo),
                           ("parameter_value", lambda _scene, i: self.axes[i])):
            patcher = mock.patch.object(controllers, name, side_effect=fake)
            patcher.start()
            self.addCleanup(patcher.stop)

    def run_xform(self, m=None):
        return xform.evaluate(self.scene, m or xform_modifier(), self.carrier)

    def refused(self, pattern, m=None):
        with self.assertRaisesRegex(stackeval.Refused, pattern):
            self.run_xform(m)

    def issue(self, reason):
        return controllers.Issue(None, 3, None, None, reason)

    def test_applied(self):
        out, notes = self.run_xform()
        self.assertEqual(notes, ())
        want = numpy.asarray(CUBE, dtype=numpy.float64) + (1.0, 2.0, 3.0)
        self.assertLessEqual(float(numpy.abs(out.data.positions - want).max()), 1e-6)
        self.assertEqual(out._replace(data=None), self.carrier._replace(data=None))
        self.assertIs(out.data.loop_vertices, self.carrier.data.loop_vertices)
        self.assertEqual(self.carrier.data.positions.tolist(), numpy.asarray(CUBE, dtype=numpy.float32).tolist())

    def test_registered(self):
        found = stackeval.entry(xform_modifier())
        self.assertIs(found.evaluate, xform.evaluate)
        self.assertTrue(found.moves)
        self.assertIsNone(found.key)
        self.assertEqual(classids.CLASSES[classids.SC_OSMODIFIER, classids.XFORM], "XForm")

    def test_keyed_per_context(self):
        a, b = xform_modifier(), xform_modifier(tm=TURNED)
        self.assertNotEqual(stackeval.key_part(a), stackeval.key_part(b))

    def test_any_mesh_below(self):
        for kind in (stackeval.EDITABLE_MESH, stackeval.PRIMITIVE, stackeval.EXTRUSION):
            self.carrier = stackeval.of_base(mesh(CUBE, FACES), kind)
            out, _notes = self.run_xform()
            self.assertEqual(out._replace(data=None), self.carrier._replace(data=None), kind)

    def test_a_selection_below(self):
        mask = numpy.ones(len(CUBE), dtype=bool)
        for sel in (stackeval.Selected(stackeval.VERTEX, mask), stackeval.Unknown("passed up through Bend")):
            self.carrier = self.carrier._replace(selection=sel)
            self.refused(r"^a sub-object selection below is not evaluated \(not measured\)$")

    def test_the_context(self):
        self.refused("^no modifier context$", xform_modifier(context=False))
        scaled = ((2.0, 0.0, 0.0, 0.0),) + IDENTITY[1:]
        self.refused(r"^its context matrix is not a rotation and a translation \(not measured\)$",
                     xform_modifier(tm=scaled))
        out, _notes = self.run_xform(xform_modifier(tm=TURNED))  # turned and moved: applied, c turned back by it
        shift = numpy.asarray((1.0, 2.0, 3.0)) @ numpy.linalg.inv(numpy.asarray(TURNED)[:3, :3])
        self.assertLessEqual(float(numpy.abs(out.data.positions - (numpy.asarray(CUBE) + shift)).max()), 1e-5)

    def test_the_gizmo(self):
        self.refused(r"^no gizmo \(reference slot 0\)$", xform_modifier(refs={1: 4}))
        for reason in (controllers.UNKNOWN_CLASS, controllers.DAMAGED + ": a payload too short",
                       controllers.NON_FINITE):
            self.gizmo = (IDENTITY, [self.issue(reason)])
            self.refused("^its gizmo cannot be evaluated: %s$" % reason)
        self.gizmo = (GIZMO, [self.issue(controllers.KEYS_INTERPOLATED)])  # frame 0, a note
        out, notes = self.run_xform()
        self.assertEqual(notes, ("gizmo: " + controllers.KEYS_INTERPOLATED,))
        want = (numpy.asarray(CUBE, dtype=numpy.float64) + (1.0, 2.0, 3.0)) @ numpy.asarray(GIZMO)[:3, :3] + \
            numpy.asarray(GIZMO)[3, :3]
        self.assertLessEqual(float(numpy.abs(out.data.positions - want).max()), 1e-5)

    def test_the_center(self):
        out, _notes = self.run_xform(xform_modifier(refs={0: 3}))  # none: c = 0
        self.assertLessEqual(float(numpy.abs(out.data.positions - numpy.asarray(CUBE)).max()), 0.0)
        self.scene.held[4] = {0: 5, 2: 7}  # an axis without a controller: 0
        out, _notes = self.run_xform()
        self.assertLessEqual(float(numpy.abs(out.data.positions - (numpy.asarray(CUBE) + (1.0, 0.0, 3.0))).max()),
                             1e-6)
        self.scene.held[4] = {0: 5, 1: 6, 2: 7}
        self.axes[6] = (2.0, [self.issue(controllers.KEYS_INTERPOLATED)])
        _out, notes = self.run_xform()
        self.assertEqual(notes, ("center: " + controllers.KEYS_INTERPOLATED,))
        self.axes[6] = (None, [self.issue(controllers.UNKNOWN_CLASS)])
        self.refused("^its center cannot be evaluated: %s$" % controllers.UNKNOWN_CLASS)
        self.axes[6] = (None, [])
        self.refused("^its center cannot be evaluated: no value$")
        self.axes[6] = ((1.0, 2.0, 3.0), [])  # a Point3 controller's value
        self.refused("^its center cannot be evaluated: no value$")
        self.axes[6] = (float("inf"), [])
        self.refused("^its center is not finite$")

    def test_the_center_of_another_class(self):
        self.scene.classes[4] = BEZIER_POSITION
        self.refused(r"^its center is not a Position XYZ \(Bezier Position: not measured\)$")
        del self.scene.classes[4]
        self.refused(r"^its center is not a Position XYZ \(no class: not measured\)$")
        self.scene.classes[99] = POSITION_XYZ
        self.refused("^its center cannot be read: object 99: 0x2035 of 3 bytes$", xform_modifier(refs={0: 3, 1: 99}))


if __name__ == "__main__":
    unittest.main()
