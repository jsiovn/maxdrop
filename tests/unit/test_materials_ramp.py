# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests of gradient_ramp (maxdrop/reader/materials.py), no Blender: the flags and the interpolation type of the
fixtures' Gradient Ramps against what their scripts set, a flag's map among the map's children, and made-up ramps with
one thing wrong each.

    python -I -m unittest discover tests
"""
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
from maxdrop_unit_tests.parity_support import (  # noqa: E402 (after the loader)
    cfb, ChunkError, classdir, classids, materials, ROOT, scene,
)

CUSTOM, EASE_IN, EASE_IN_OUT, EASE_OUT, LINEAR, SOLID = range(6)  # a ramp's interpolation; a flag's own is one lower
CURVED = ((20, 40, 200), 0.0, 3, None), ((250, 200, 30), 0.37, 3, None), ((60, 220, 120), 1.0, 3, None)
GREY = ((0, 0, 0), 0.0, 3, None), ((128, 128, 128), 0.5, 3, None), ((255, 255, 255), 1.0, 3, None)
# {fixture: {ramp: (interpolation, its flags by position: color, position, own interpolation, map)}}, as
# tools/fixtures/procedurals.ms and procedurals_more.ms set them
RAMPS = {
    "procedurals": {
        "FixtureRampLinear": (CUSTOM, (((240, 40, 40), 0.0, 0, None), ((40, 220, 60), 0.4, 4, None),
                                       ((30, 40, 230), 1.0, 2, None))),
        "FixtureRampRadial": (LINEAR, (((250, 250, 220), 0.0, 3, None), ((200, 90, 20), 0.3, 3, None),
                                       ((20, 20, 60), 1.0, 3, None))),
        "FixtureRampTiled": (LINEAR, (((0, 0, 0), 0.0, 3, None), ((255, 128, 0), 0.5, 3, None),
                                      ((255, 255, 255), 1.0, 3, None))),
    },
    "procedurals_more": {
        "FixtureRampEaseIn": (EASE_IN, CURVED),
        "FixtureRampEaseInOut": (EASE_IN_OUT, CURVED),
        "FixtureRampEaseOut": (EASE_OUT, CURVED),
        "FixtureRampSolid": (SOLID, CURVED),
        "FixtureRampCustom": (CUSTOM, tuple((c, p, own, None) for (c, p, _i, _m), own in zip(CURVED, (1, 3, 0)))),
        "FixtureRampBox": (LINEAR, GREY),
        "FixtureRampSpiral": (LINEAR, GREY),
        "FixtureRampNormal": (LINEAR, GREY),
        "FixtureRampNoise": (LINEAR, GREY),
        "FixtureRampMap": (LINEAR, (GREY[0], GREY[1][:3] + ("FixtureRampFlagMap",), GREY[2])),
    },
}


class Fixtures(unittest.TestCase):
    def test_flags_and_interpolation(self):
        for name, ramps in RAMPS.items():
            with cfb.CompoundFile(os.path.join(ROOT, "tests", "fixtures", name + ".max")) as cf:
                s = scene.Scene.from_file(cf)
                graph = materials.MaterialGraph(s)
                ours = {graph.get(i).name: i for i in range(len(s))
                        if s.is_a(i, classids.SC_TEXMAP, classids.GRADIENT_RAMP)}
                self.assertEqual(sorted(ours), sorted(ramps))
                for ramp, (interpolation, flags) in ramps.items():
                    with self.subTest(ramp):
                        got = materials.gradient_ramp(s, ours[ramp])
                        self.assertEqual((got.interpolation, got.issues), (interpolation, ()))
                        # stored in the order of creation: the two ends, then the middle one
                        self.assertEqual([round(f.position, 6) for f in got.flags], [0.0, 1.0, flags[1][1]])
                        for f, (color, position, own, held) in zip(sorted(got.flags, key=lambda f: f.position), flags):
                            self.assertEqual(len(f.color), 3)
                            for a, b in zip(f.color, color):
                                self.assertAlmostEqual(a, b / 255, delta=1 / 255)
                            self.assertAlmostEqual(f.position, position, places=6)
                            self.assertEqual(f.interpolation, own)
                            self.assertIs(type(f.interpolation), int)
                            self.assertEqual(None if f.map is None else graph.get(f.map).name, held)
                        m = graph.get(ours[ramp])
                        self.assertEqual(m.issues, ())
                        self.assertEqual(m.children, [f.map for f in got.flags if f.map is not None])
                        self.assertEqual(graph.walk([ours[ramp]]), [ours[ramp], *m.children])


RAMP, THIS, CTL, FLAG_SET, FLAG, COLOR, PERCENT, FLOAT, SUBTEX, BFLOAT, BCOLOR, MAP, OTHER, FLIST = range(14)
CLASSES = classdir.ClassDirectory([classdir.ClassEntry(k, classdir.ClassId(*cid), sc, "", -1, None) for k, (sc, cid) in
                                   enumerate((
                                       (classids.SC_TEXMAP, classids.GRADIENT_RAMP),
                                       (classids.SC_REF_TARGET, classids.RAMP_THIS_DATA),
                                       (classids.SC_REF_TARGET, classids.RAMP_GRAD_CTL_DATA),
                                       (classids.SC_REF_TARGET, classids.RAMP_FLAG_SET_DATA),
                                       (classids.SC_REF_TARGET, classids.RAMP_FLAG_CTL_DATA),
                                       (classids.SC_REF_TARGET, classids.RAMP_COLOR_DATA),
                                       (classids.SC_REF_TARGET, classids.RAMP_PERCENT_DATA),
                                       (classids.SC_REF_TARGET, classids.RAMP_FLOAT_DATA),
                                       (classids.SC_REF_TARGET, classids.RAMP_SUBTEX),
                                       (classids.SC_CTRL_FLOAT, classids.BEZIER_FLOAT),
                                       (classids.SC_CTRL_POINT3, classids.BEZIER_COLOR),
                                       (classids.SC_TEXMAP, (0x20, 0)), (classids.SC_REF_TARGET, (0x30, 0)),
                                       (classids.SC_CTRL_FLOAT, classids.FLOAT_LIST)))])
# the objects of a made-up ramp: 0 to 5 the ramp's own, then 8 a flag, from FLAGS on; the last one is a plain map
THIS_AT, CTL_AT, SET_AT, TYPE_AT, TYPE_CONTROLLER, FLAGS, PER_FLAG = 1, 2, 3, 4, 5, 6, 8


def leaf(cid, payload):
    return struct.pack("<HI", cid, 6 + len(payload)) + payload


def container(cid, *children):
    body = b"".join(children)
    return struct.pack("<HI", cid, (6 + len(body)) | 0x80000000) + body


class Made:
    """A ramp of count flags spread evenly, its objects as [class, references, saved value], to be changed one by one
    before scene() writes them. The second flag holds the plain map, the last object."""

    def __init__(self, count=3):
        self.objects = [[RAMP, [None, None, None, THIS_AT], None], [THIS, [CTL_AT], None],
                        [CTL, [None, SET_AT, None, TYPE_AT], None],
                        [FLAG_SET, [FLAGS + PER_FLAG * k for k in range(count)], None],
                        [FLOAT, [TYPE_CONTROLLER], None], [BFLOAT, [], (4.0,)]]
        for k in range(count):
            at = len(self.objects)
            self.objects += [[FLAG, [at + 1, at + 3, None, None, at + 5, at + 7], None],
                             [COLOR, [at + 2], None], [BCOLOR, [], (0.1, 0.2, 0.3)],
                             [PERCENT, [at + 4], None], [BFLOAT, [], (k / max(count - 1, 1),)],
                             [FLOAT, [at + 6], None], [BFLOAT, [], (3.0,)], [SUBTEX, [], None]]
        self.map = len(self.objects)
        self.objects.append([MAP, [], None])
        if count > 1:
            self.objects[FLAGS + PER_FLAG + 7][1] = [self.map]

    def scene(self):
        out = []
        for c, held, value in self.objects:
            parts = [leaf(0x2034, struct.pack("<%di" % len(held), *(-1 if i is None else i for i in held)))]
            if value is not None:
                parts.append(leaf(0x2501, struct.pack("<%df" % len(value), *value)))
            out.append(container(c, *parts))
        return scene.Scene(container(0x2025, *out), CLASSES)


class MadeUp(unittest.TestCase):
    def refused(self, made, *words):
        """The function names the ramp and the reason; the map is still read, that reason in its issues and no child
        of its flags, and a walk goes on to the next map."""
        s = made.scene()
        with self.assertRaises(ChunkError) as caught:
            materials.gradient_ramp(s, 0)
        reason = str(caught.exception)
        self.assertTrue(reason.startswith("the gradient ramp at object 0: "), reason)
        for w in words:
            self.assertIn(w, reason)
        graph = materials.MaterialGraph(s)
        m = graph.get(0)
        self.assertEqual((m.issues, m.children), ((reason,), []))
        self.assertEqual((graph.walk([0, made.map]), graph.issues), ([0, made.map], []))

    def test_whole(self):
        made = Made()
        s = made.scene()
        ramp = materials.gradient_ramp(s, 0)
        self.assertEqual((ramp.interpolation, ramp.issues), (4, ()))
        self.assertEqual([(f.position, f.interpolation, f.map) for f in ramp.flags],
                         [(0.0, 3, None), (0.5, 3, made.map), (1.0, 3, None)])
        self.assertEqual(materials.MaterialGraph(s).walk([0]), [0, made.map])

    def test_the_flag_count_is_bounded(self):
        ramp = materials.gradient_ramp(Made(materials.MAX_RAMP_FLAGS).scene(), 0)
        self.assertEqual(len(ramp.flags), materials.MAX_RAMP_FLAGS)
        self.refused(Made(materials.MAX_RAMP_FLAGS + 1), "257 flags")
        self.refused(Made(1), "1 flags")
        made = Made()
        made.objects[SET_AT][1] = []
        self.refused(made, "0 flags")

    def test_a_controller_all_flags_share_is_read_once(self):
        """A Float List without stored weights answers with a line per entry: its value is read, the line kept once
        however many entries it has and flags lead to it; a flag that stands in the set many times is read once."""
        count = 40
        made = Made(count)
        zero = len(made.objects)
        made.objects += [[BFLOAT, [], (0.0,)], [FLIST, [zero] * 50, None]]
        for k in range(count):
            for data in (3, 5):  # position and interpolation
                made.objects[FLAGS + PER_FLAG * k + data][1] = [zero + 1]
        made.objects[SET_AT][1] += [FLAGS] * 60
        s = made.scene()
        read = materials.controllers.parameter_value
        with mock.patch.object(materials.controllers, "parameter_value", side_effect=read) as value, \
                mock.patch.object(s, "refs", side_effect=s.refs) as refs:
            ramp = materials.gradient_ramp(s, 0)
        self.assertEqual([(f.position, f.interpolation) for f in ramp.flags], [(0.0, 0)] * 100)
        self.assertEqual(len(ramp.issues), 1, ramp.issues)
        self.assertTrue(ramp.issues[0].startswith("flag 1's position at frame 0 (controller %d): " % (zero + 1)))
        self.assertEqual(value.call_count, 1 + count + 1, "the type, a color a flag, the list")
        reads = [c.args[0] for c in refs.call_args_list]
        self.assertEqual({i: reads.count(i) for i in (SET_AT, FLAGS, FLAGS + 3, FLAGS + 7)},
                         dict.fromkeys((SET_AT, FLAGS, FLAGS + 3, FLAGS + 7), 1))

    def test_the_graph_decodes_a_ramp_once(self):
        for made, refused in ((Made(), False), (Made(1), True)):
            graph = materials.MaterialGraph(made.scene())
            with mock.patch.object(materials, "gradient_ramp", side_effect=materials.gradient_ramp) as decode:
                graph.get(0)
                for _again in range(3):
                    if refused:
                        self.assertRaisesRegex(ChunkError, "at object 0: 1 flags", graph.ramp, 0)
                    else:
                        self.assertEqual(len(graph.ramp(0).flags), 3)
            self.assertEqual(decode.call_count, 1)

    def test_a_map_held_twice_is_one_child(self):
        made = Made()
        made.objects[FLAGS + 7][1] = [made.map]
        self.assertEqual(materials.MaterialGraph(made.scene()).get(0).children, [made.map])

    def test_a_flag_that_holds_its_own_ramp(self):
        made = Made()
        made.objects[FLAGS + PER_FLAG + 7][1] = [0]
        s = made.scene()
        self.assertEqual(materials.gradient_ramp(s, 0).flags[1].map, 0)
        self.assertEqual(materials.MaterialGraph(s).walk([0]), [0])

    def test_an_object_missing_or_of_another_class(self):
        """At every step of the way: (object, slot) of the reference changed."""
        steps = {"This_Data": (0, 3), "Gradient_GradCtlData": (THIS_AT, 0), "JFlagSetData": (CTL_AT, 1),
                 "JFlagCtlData": (SET_AT, 1), "JColor3Data": (FLAGS, 0), "JPercentData": (FLAGS, 1),
                 "JFloatData": (FLAGS, 4), "JSubtex": (FLAGS, 5)}
        for name, (holder, slot) in steps.items():
            for target in (None, "other"):
                if name == "JFlagCtlData" and target is None:
                    continue  # an empty slot of the flag set is no flag
                with self.subTest(name, target=target):
                    made = Made()
                    made.objects.append([OTHER, [], None])
                    made.objects[holder][1][slot] = None if target is None else len(made.objects) - 1
                    self.refused(made, "no %s at reference %d of object %d" % (name, slot, holder))
            with self.subTest(name, target="outside the scene"):
                made = Made()
                made.objects[holder][1][slot] = 9999
                if holder == 0:  # the map's own reference: the map itself cannot be read, as any other
                    with self.assertRaises(ChunkError):
                        materials.gradient_ramp(made.scene(), 0)
                else:
                    self.refused(made)
        for slot in (0, 1):  # one J*Data class in another's place
            made = Made()
            made.objects[FLAGS][1][slot] = FLAGS + 5
            with self.subTest("a JFloatData", slot=slot):
                self.refused(made, "at reference %d of object %d" % (slot, FLAGS))

    def test_a_value_that_is_not_read(self):
        nan, inf = float("nan"), float("inf")
        cases = {
            "no controller": (FLAGS + 3, [PERCENT, [], None], "flag 1's position without a controller"),
            "no controller of the type": (TYPE_AT, [FLOAT, [], None], "the interpolation type without a controller"),
            "another class": (FLAGS + 4, [OTHER, [], None], "flag 1's position not read"),
            "a color for a position": (FLAGS + 4, [BCOLOR, [], (0.0, 0.0, 0.0)], "flag 1's position not read"),
            "a float for a color": (FLAGS + 2, [BFLOAT, [], (0.5,)], "flag 1's color not read"),
            "no value": (FLAGS + 4, [BFLOAT, [], None], "flag 1's position not read"),
            "NaN": (FLAGS + PER_FLAG + 4, [BFLOAT, [], (nan,)], "flag 2's position not read", "not finite"),
            "an infinite color": (FLAGS + 2, [BCOLOR, [], (0.0, inf, 0.0)], "flag 1's color not read", "not finite"),
            "a NaN code": (FLAGS + 6, [BFLOAT, [], (nan,)], "flag 1's interpolation not read"),
            "past the end": (FLAGS + 4, [BFLOAT, [], (1.5,)], "flag 1's position is 1.5"),
            "before the start": (FLAGS + 4, [BFLOAT, [], (-0.25,)], "flag 1's position is -0.25"),
            "a type past the list": (TYPE_CONTROLLER, [BFLOAT, [], (6.0,)], "the interpolation type is 6"),
            "a type below it": (TYPE_CONTROLLER, [BFLOAT, [], (-1.0,)], "the interpolation type is -1"),
            "no whole type": (TYPE_CONTROLLER, [BFLOAT, [], (2.5,)], "the interpolation type is 2.5"),
            "a flag's code past the list": (FLAGS + 6, [BFLOAT, [], (5.0,)], "flag 1's interpolation is 5"),
            "a flag's map that is none": (FLAGS + 7, [SUBTEX, [THIS_AT], None], "flag 1's map, object 1, is not a map"),
        }
        for what, (at, instead, *words) in cases.items():
            with self.subTest(what):
                made = Made()
                made.objects[at] = instead
                self.refused(made, *words)

    def test_only_this_class_is_looked_into(self):
        made = Made()
        made.objects[0][0] = MAP
        m = materials.MaterialGraph(made.scene()).get(0)
        self.assertEqual((m.children, m.issues), ([], ()))


if __name__ == "__main__":
    unittest.main()
