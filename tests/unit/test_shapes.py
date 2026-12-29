# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests of maxdrop/reader/shapes.py, the splines of shape objects: no Blender. Every shape node of every committed
fixture against its 3ds Max oracle (knot types, segment types, positions and vectors within 1e-4, closed flags,
interpolation and rendering settings), and synthetic Scene streams for damaged input and the parameters no fixture
sets (odd side counts, Arc angles past the probed ones).

    python -I -m unittest discover tests
"""
import glob
import importlib
import json
import math
import os
import sys
import types
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FIXTURES = sorted(glob.glob(os.path.join(ROOT, "tests", "fixtures", "*.max")))
SHAPES = os.path.join(ROOT, "tests", "fixtures", "shapes.max")
SHAPES_MORE = os.path.join(ROOT, "tests", "fixtures", "shapes_more.max")


_TESTS = "maxdrop_unit_tests"  # tests/unit as a package: its files share their support modules
if _TESTS not in sys.modules:
    _tests = types.ModuleType(_TESTS)
    _tests.__path__ = [os.path.dirname(os.path.abspath(__file__))]
    sys.modules[_TESTS] = _tests
_shape = importlib.import_module(_TESTS + ".convert_scene_tables_support")._shape
_support = importlib.import_module(_TESTS + ".shapes_support")
cfb, scene, shapes = _support.cfb, _support.scene, _support.shapes
from maxdrop_unit_tests.shapes_support import (  # noqa: E402  (the package above)
    _children, _close, _knot, _old_block, _oracle, _parametric, _refs, _scene, _spline, _spline_shape, GOOD, leaf, node,
    read_fixture, RENDER)


@unittest.skipUnless(FIXTURES, "no fixtures")
class TestFixtures(unittest.TestCase):
    def test_every_fixture_against_the_oracle(self):
        """What 3ds Max's own conversion to an Editable Spline gives (the oracle) equals what the reader reads or
        makes, knot by knot; a node that is no shape, or of a class not read yet, reads as None."""
        for path in FIXTURES:
            got = read_fixture(path)
            for n in _oracle(path)["nodes"]:
                with self.subTest(fixture=os.path.basename(path), node=n["name"]):
                    self.check_node(got, n)

    def check_node(self, got, n):
        sh, want, label = got[n["name"]], _shape(n), n["name"]
        self.assertEqual(sh is None, want is None, label)
        if sh is None:
            return
        self.assertEqual(sh.issues, (), label)
        self.assertEqual("0x%08x" % sh.class_id[0], n["base_class_id"][0], label)
        self.assertEqual((sh.steps, sh.optimize, sh.adaptive),  # null: a Helix has none of the three
                         (want["steps"] or 0, bool(want["optimize"]), bool(want["adaptive"])), label)
        r = sh.render
        self.assertEqual((r.renderable, r.viewport, r.sides, r.rectangular),
                         (want["renderable"], want["display_render_mesh"], want["sides"],
                          want["rectangular"]), label)
        _close(self, [r.thickness, r.angle, r.width, r.length],
               [want["thickness"], want["angle"], want["width"], want["length"]], label)
        self.assertEqual(len(sh.splines), len(want["splines"]), label)
        for k, (sp, w) in enumerate(zip(sh.splines, want["splines"])):
            where = "%s spline %d" % (label, k)
            self.assertEqual(sp.closed, w["closed"], where)
            self.assertEqual([shapes.KNOT_NAMES[x.kind] for x in sp.knots],
                             [x["type"] for x in w["knots"]], where)
            # the oracle names no segment after the last knot of an open spline
            self.assertEqual([shapes.SEGMENT_NAMES[x.segment] for x in sp.knots][:len(w["knots"]) - 1
                             + sp.closed], [x["segment"] for x in w["knots"] if x["segment"]], where)
            # each segment's material ID: zero-based here, 1-based in the oracle (parametric shapes: 1)
            self.assertEqual([x.material + 1 for x in sp.knots][:len(w["knots"]) - 1 + sp.closed],
                             [x["material"] for x in w["knots"] if x["segment"]], where)
            for j, (x, y) in enumerate(zip(sp.knots, w["knots"])):
                _close(self, x.point + x.in_vec + x.out_vec, y["pos"] + y["in"] + y["out"],
                       "%s knot %d" % (where, j))

    def test_parameters_equal_3ds_max_s(self):
        """Every parameter of parametric_objects' Texts, Helices, Stars and Donuts, by index and type, as 3ds Max
        named them (its params.jsonl), the interpolation, and a Text's paragraph settings."""
        path = os.path.join(ROOT, "tests", "fixtures", "parametric_objects.max")
        with open(path[:-4] + ".params.jsonl", encoding="ascii") as f:
            want = [d for d in map(json.loads, f) if d["class"] in ("text", "Helix", "Star", "Donut")]
        self.assertEqual(len(want), 4 + 8)
        with cfb.CompoundFile(path) as cf:
            s = scene.Scene.from_file(cf)
            base = {n.name: s.object_stack(n.object).base for n in s.nodes() if n.object is not None}
            for d in want:
                i = base[d["name"]]
                for slot, key in ((shapes.SLOT_PARAMS, "params"), (shapes.SLOT_INTERPOLATION, "interpolation")):
                    with self.subTest(name=d["name"], block=key):
                        block = shapes._block(s, s.refs(i), slot, (shapes.classids.SC_PARAMETER_BLOCK,))
                        self.assertEqual(block is None, key not in d)
                        if block is None:
                            continue
                        self.assertEqual(block.indices(), [p[0] for p in d[key]])
                        self.assertEqual([block.type(p[0]) for p in d[key]], [p[2] for p in d[key]])
                        _close(self, [block.get(p[0]) for p in d[key]], [p[3] for p in d[key]], d["name"])
                if d["class"] == "text":
                    text = shapes.shapes_text.read(s.chunk(i), [])
                    self.assertEqual([text.italic, text.underline, text.alignment + 1],
                                     [d["object"][k] for k in ("italic", "underline", "alignment")], d["name"])

    @unittest.skipUnless(os.path.exists(SHAPES), "no shapes fixture")
    def test_shapes(self):
        got = read_fixture(SHAPES)
        line = got["FixtureLine"]
        self.assertEqual([len(sp.knots) for sp in line.splines], [4, 3])
        self.assertEqual(line.splines[1].knots[1].segment, shapes.LINE)  # straight, its vectors kept as stored
        self.assertEqual(line.render.thickness, 2.0)
        self.assertEqual(got["FixtureNGon"].class_id, shapes.classids.NGON)

    @unittest.skipUnless(os.path.exists(SHAPES_MORE), "no shapes_more fixture")
    def test_shapes_more(self):
        """The settings shapes.max leaves out; the rectangular angle (block index 14) is not in the oracle: the
        script's values, apart from the round angle's so that swapped indices fail."""
        got = read_fixture(SHAPES_MORE)
        r = got["FixtureSection"].render
        self.assertEqual((r.renderable, r.rectangular, r.width, r.length, r.section_angle, r.angle),
                         (True, True, 4.0, 1.0, 30.0, 15.0))
        self.assertEqual(got["FixtureSectionLoop"].render.section_angle, 0.0)
        self.assertEqual(len(got["FixtureEllOutline"].splines), 2)
        self.assertEqual(len(got["FixtureNGonCorner"].splines[0].knots), 12)
        self.assertEqual(len(got["FixtureNGonCornerRound"].splines[0].knots), 5)  # circular: no corner radius
        self.assertTrue(all(k.point == got["FixtureArcSame"].splines[0].knots[0].point
                            for k in got["FixtureArcSame"].splines[0].knots))

    def test_veccalc(self):
        """3ds Max's vector for a quarter circle, not the textbook 4/3 tan(a/4) = 0.552285; float32 like the SDK's
        loop, which stops at 1.5 / 1024 for a zero angle and at 0.0010986 for a sixth of a degree."""
        self.assertAlmostEqual(shapes.veccalc(math.pi / 2), 0.5517862, places=6)
        self.assertAlmostEqual(shapes.veccalc(math.radians(72)) * 12.3607, 5.35303, places=4)
        self.assertEqual(shapes.veccalc(0.0), 1.5 / 1024)
        self.assertAlmostEqual(shapes.veccalc(math.radians(0.5) / 3) * 10, 0.01098, places=4)  # the double: 0.0097


HELIX, STAR, DONUT = 9, 10, 11  # class indices of _scene
# parameters of each parametric class
DEFAULTS = {5: (20.0, 30.0, 3.0), 7: (10.0,), 3: (10.0, 6, 0, 0.0, 0), 4: (20.0, 40.0, 0.0, 0),
            6: (15.0, 30.0, 200.0, 0, 0), HELIX: (10.0, 5.0, 20.0, 2.0, 0.5, 1), STAR: (20.0, 10.0, 5, 10.0, 1.0, 2.0),
            DONUT: (20.0, 10.0)}


class TestSynthetic(unittest.TestCase):
    def test_line_wrapper_and_steps(self):
        """A Line keeps the Editable Spline's chunks in a 0x2000 container; inner steps -1 = adaptive."""
        sp = _spline_shape(2, [_spline([GOOD, GOOD])], steps=9, inner=-1, optimize=0)
        body = sp[6:]  # the children of the class-2 container
        s = _scene(node(2, _refs(0, -1), leaf(0x204B, b"\x2e"), node(0x2000, *_children(body))))
        sh = shapes.read_shape(s, 1)
        self.assertEqual((sh.steps, sh.optimize, sh.adaptive, len(sh.splines)), (9, False, True, 1))

    def test_segment_material_ids(self):
        """The knot record's last u32 holds the zero-based material ID of the segment from that knot in its high 16
        bits (3ds Max 2020: IDs 1, 4, 7, 2 -> 0x0, 0x30000, 0x60000, 0x10000); parametric knots are ID 1."""
        ids = (0, 3, 6, 1, 0xFFFF)
        s = _scene(_spline_shape(1, [_spline([_knot(1, 0, (k, 0, 0), (k, 0, 0), (k, 0, 0), i << 16 | 0x5)
                                              for k, i in enumerate(ids)])]))
        sh = shapes.read_shape(s, 1)
        self.assertEqual([k.material for k in sh.splines[0].knots], list(ids))
        self.assertEqual({k.material for sp in shapes._rectangle(shapes._Params(None), []) for k in sp.knots}, {0})

    def test_damaged_spline_poisons_itself(self):
        bad_type = _knot(7, 0, (0, 0, 0), (0, 0, 0), (0, 0, 0))
        nan = _knot(1, 0, (float("nan"), 0, 0), (0, 0, 0), (0, 0, 0))
        s = _scene(_spline_shape(1, [_spline([GOOD]), _spline([GOOD], count=9), _spline([bad_type]),
                                     _spline([nan]), node(0x1010, leaf(0x2900, b"\1\0\0\0")), leaf(0x1010)]))
        sh = shapes.read_shape(s, 1)
        self.assertEqual(len(sh.splines), 1)
        self.assertEqual(len(sh.issues), 5)
        self.assertTrue(all(i.startswith("spline %d left out" % k) for i, k in zip(sh.issues, range(1, 6))))

    def test_no_bezier_shape_raises(self):
        s = _scene(node(1, _refs(0, -1), leaf(0x204B, b"\x2e")))
        with self.assertRaises(shapes.ShapeError):
            shapes.read_shape(s, 1)
        s = _scene(leaf(1))
        with self.assertRaises(shapes.ShapeError):
            shapes.read_shape(s, 1)

    def test_not_a_shape(self):
        s = _scene(_old_block(1.0))
        self.assertIsNone(shapes.read_shape(s, 1))
        self.assertFalse(shapes.is_shape(s, 0))

    def test_missing_rendering_block(self):
        s = _scene(node(1, _refs(-1, -1), node(0x1010, _spline([GOOD]))))
        sh = shapes.read_shape(s, 1)
        self.assertEqual(sh.render, shapes.DEFAULT_RENDER)
        self.assertEqual(len(sh.issues), 1)

    def test_missing_parameters_raise(self):
        s = _scene(node(3, _refs(0, -1, -1)))
        with self.assertRaises(shapes.ShapeError):
            shapes.read_shape(s, 1)
        with self.assertRaises(shapes.ShapeError):  # a radius that is not a number
            shapes.read_shape(_parametric(7, (float("inf"),)), 3)

    def test_ngon_corner_radius_and_sides(self):
        """A corner radius makes two knots per corner, at radius * tan(180 / sides) along the sides (no clamp)."""
        sh = shapes.read_shape(_parametric(3, (10.0, 4, 0, 2.0, 1)), 3)
        self.assertEqual(sh.issues, ())
        pts = [c for k in sh.splines[0].knots for c in k.point[:2]]
        d = 2.0 * math.tan(math.pi / 4) / math.sqrt(2)
        _close(self, pts[:4], [10 - d, -d, 10 - d, d], "square, corner 0")
        self.assertEqual(len(pts), 16)
        k = sh.splines[0].knots[1]
        _close(self, [k.out_vec[0] - k.point[0], k.out_vec[1] - k.point[1]],
               [-2.0 * shapes.veccalc(math.pi / 2) / math.sqrt(2), 2.0 * shapes.veccalc(math.pi / 2) / math.sqrt(2)],
               "out vector along the side")
        sh = shapes.read_shape(_parametric(3, (10.0, 5, 1, 2.0, 1)), 3)  # circular: the corner radius is ignored
        self.assertEqual(len(sh.splines[0].knots), 5)
        sh = shapes.read_shape(_parametric(3, (10.0, 2, 0, 0.0, 1)), 3)
        self.assertEqual((len(sh.splines[0].knots), len(sh.issues)), (3, 1))
        sh = shapes.read_shape(_parametric(3, (10.0, 1 << 30, 0, 0.0, 1)), 3)
        self.assertEqual((len(sh.splines[0].knots), len(sh.issues)), (shapes.MAX_SIDES, 1))
        sh = shapes.read_shape(_parametric(3, (10.0, 4, 0, (1.0, 2.0, 3.0), 1)), 3)  # no number: sharp corners
        self.assertEqual((len(sh.splines[0].knots), len(sh.issues)), (4, 1))
        self.assertIn("corner radius", sh.issues[0])

    def test_ellipse_outline(self):
        """The outline is a second spline with both semi-axes plus the thickness, each clamped at 0."""
        sh = shapes.read_shape(_parametric(4, (20.0, 40.0, 3.0, 1)), 3)
        self.assertEqual((len(sh.splines), sh.issues), (2, ()))
        _close(self, sh.splines[0].knots[0].point, (20, 0, 0), "ellipse")
        _close(self, sh.splines[1].knots[0].point + sh.splines[1].knots[1].point, (23, 0, 0, 0, 13, 0), "outline")
        sh = shapes.read_shape(_parametric(4, (20.0, 40.0, -15.0, 1)), 3)
        _close(self, sh.splines[1].knots[1].point + sh.splines[1].knots[1].in_vec, (0, 0, 0, 5 * 0.5517862, 0, 0),
               "inset")
        sh = shapes.read_shape(_parametric(4, (20.0, 40.0, 3.0, 0)), 3)
        self.assertEqual(len(sh.splines), 1)
        sh = shapes.read_shape(_parametric(4, (20.0, 40.0, (1.0, 2.0, 3.0), 1)), 3)  # the ellipse kept, an issue
        self.assertEqual((len(sh.splines), len(sh.issues)), (1, 1))
        self.assertIn("outline", sh.issues[0])

    def test_an_ellipse_s_animated_outline_switch_is_named(self):
        issues = []
        params = shapes._Params({0: 20.0, 1: 10.0, 2: 3.0, 3: shapes.pblock.Animated(7)})
        self.assertEqual(len(shapes._ellipse(params, issues)), 1)
        self.assertEqual(issues, ["the outline is left out: its switch is animated (a controller)"])

    def test_arc_angles_clamped(self):
        """from and to are clamped to [0, 360] first: 400 -> 500 is a zero-length arc at 360, 0 -> 720 a full turn
        ending at 360, 0 -> -90 a zero-length arc at 0."""
        for start, end, first, span in ((400.0, 500.0, 360, 0), (0.0, 720.0, 0, 360), (0.0, -90.0, 0, 0),
                                        (40.0, 40.0, 40, 0), (100.0, 50.0, 100, 310), (-30.0, 60.0, 0, 60)):
            with self.subTest(start=start, end=end):
                sp = shapes.read_shape(_parametric(6, (10.0, start, end, 0, 0)), 3).splines[0]
                angles = [math.degrees(math.atan2(k.point[1], k.point[0])) % 360 for k in sp.knots]
                want = [(first + span * j / 3.0) % 360 for j in range(4)]
                _close(self, [math.cos(math.radians(a)) for a in angles], [math.cos(math.radians(a)) for a in want],
                       "cos")
                _close(self, [math.sin(math.radians(a)) for a in angles], [math.sin(math.radians(a)) for a in want],
                       "sin")
        k = shapes.read_shape(_parametric(6, (1000.0, 0.0, 0.0, 0, 0)), 3).splines[0].knots[0]
        _close(self, k.out_vec, (1000, 1.46484375, 0), "zero-length arc vector")

    def test_a_size_below_0_is_drawn_as_0(self):
        """As 3ds Max draws each of them (scratch, -10); an Ellipse and a Rectangle keep their other side."""
        for cls, params, extent in ((7, (-10.0,), (0, 0)), (6, (-10.0, 20.0, 200.0, 0, 0), (0, 0)),
                                    (3, (-10.0, 5, 0, 0.0, 0), (0, 0)), (3, (-10.0, 5, 1, 0.0, 1), (0, 0)),
                                    (4, (-10.0, 20.0, 0.0, 0), (10, 0)), (5, (-10.0, 20.0, 0.0), (10, 0)),
                                    (HELIX, (-10.0, -5.0, 0.0, 1.3, 0.0, 1), (0, 0)),
                                    (STAR, (-20.0, -10.0, 5, 0.0, -1.0, -1.0), (0, 0)),
                                    (DONUT, (-20.0, -10.0), (0, 0))):
            with self.subTest(cls=cls, params=params):
                points = [k.point for sp in shapes.read_shape(_parametric(cls, params), 3).splines for k in sp.knots]
                _close(self, [max(abs(p[0]) for p in points), max(abs(p[1]) for p in points)], extent, "extent")

    def test_steps_clamped(self):
        sh = shapes.read_shape(_parametric(7, (5.0,), interp=(1000, 1, 0)), 3)
        self.assertEqual(sh.steps, shapes.MAX_STEPS)

    def test_parameters_of_any_type(self):
        """Every parameter of every parametric class stored as a float, an int, a point3 or NaN gives a Shape or a
        ShapeError, never another exception: the file decides each value's type."""
        for cls, params in DEFAULTS.items():
            for k in range(len(params)):
                for bad in (6.5, 7, (1.0, 2.0, 3.0), float("nan"), -1e30, 1e30):
                    values = list(params)
                    values[k] = bad
                    with self.subTest(cls=cls, index=k, value=bad):
                        try:
                            sh = shapes.read_shape(_parametric(cls, tuple(values)), 3)
                        except shapes.ShapeError:
                            continue
                        self.assertTrue(all(math.isfinite(c) for sp in sh.splines for kn in sp.knots
                                            for c in kn.point + kn.in_vec + kn.out_vec) or bad in (1e30, -1e30))
        for interp in ((float("nan"), 1, 0), ((1.0, 2.0, 3.0), 1, 0), (6, (1.0, 2.0, 3.0), 2.5)):
            with self.subTest(interp=interp):
                try:
                    sh = shapes.read_shape(_parametric(7, (5.0,), interp=interp), 3)
                except shapes.ShapeError:
                    continue
                self.assertTrue(0 <= sh.steps <= shapes.MAX_STEPS)

    def test_helix_segments(self):
        """The whole part of 40 x turns, the product in float32 (1.15 x 40 is 46 there), at least 1; no turn below 0."""
        for turns, segments in ((1.15, 46), (0.35, 14), (0.7, 28), (2.5, 100), (0.026, 1), (0.024, 1), (0.0, 1),
                                (-2.5, 1), (0.0499, 1), (0.05, 2)):
            with self.subTest(turns=turns):
                sh = shapes.read_shape(_parametric(HELIX, (10.0, 5.0, 20.0, turns, 0.0, 1)), 3)
                self.assertEqual((len(sh.splines), sh.splines[0].closed, sh.issues), (1, False, ()))
                knots = sh.splines[0].knots
                self.assertEqual(len(knots), segments + 1)
                self.assertEqual({(k.kind, k.segment) for k in knots}, {(shapes.CORNER, shapes.LINE)})
                a = math.radians(360 * max(turns, 0))
                _close(self, knots[0].point + knots[-1].point, (10, 0, 0, 5 * math.cos(a), 5 * math.sin(a), 20), "ends")
        k = shapes.read_shape(_parametric(HELIX, (10.0, 5.0, 20.0, 0.0, 0.0, 1)), 3).splines[0].knots
        _close(self, k[0].in_vec + k[0].out_vec + k[1].in_vec + k[1].out_vec,
               (10, 0, 0, 10 - 5 / 3, 0, 20 / 3, 5 + 5 / 3, 0, 40 / 3, 5, 0, 20), "a third of the way")

    def test_helix_without_interpolation(self):
        """It has no such block: straight segments, whatever a slot 2 holds."""
        block = _old_block(10.0, 5.0, 20.0, 1.0, 0.0, 1)
        for refs in ((0, 1), (0, 1, -1), (0, 1, 2)):
            for interp in (_old_block(9, 1, 1), _old_block((1.0, 2.0, 3.0), None)):
                sh = shapes.read_shape(_scene(block, interp, node(HELIX, _refs(*refs))), 3)
                self.assertEqual((sh.steps, sh.optimize, sh.adaptive, sh.issues), (0, False, False, ()))

    def test_a_rendering_value_a_controller_holds_is_named(self):
        """The default is drawn in its place: a line, when the shape renders or the switch itself is held."""
        def issues(**held):
            values = dict(enumerate(RENDER))
            values.update({int(k[1:]): v for k, v in held.items()})
            objects = _old_block(10.0, 5.0), _old_block(6, 1, 0), node(DONUT, _refs(0, 1, 2))
            return shapes.read_shape(_scene(*objects, render=_old_block(*values.values())), 3).issues
        ending = " animated (a controller): the default is drawn"
        self.assertEqual(issues(_6=1), ())
        self.assertEqual(issues(_0=None), ())  # not rendered: nothing is drawn with it
        self.assertEqual(issues(_6=1, _0=None, _12=None), ("rendering: thickness, width" + ending,))
        self.assertEqual(issues(_6=None, _0=None), ("rendering: Enable In Renderer" + ending,))
        sh = shapes.read_shape(_parametric(DONUT, (10.0, 5.0), (None, 1, 0)), 3)
        self.assertEqual((sh.steps, sh.issues), (shapes.DEFAULT_STEPS, ("interpolation: steps" + ending,)))

    def test_what_a_damaged_block_lost_is_named(self):
        """An entry without an index: its parameter is drawn with the default, the block's own issue says so."""
        cut = node(0x0002, leaf(0x0003, b"\0"), leaf(0x0100, b"\0\0\0\0"))
        for slot in range(3):
            blocks = [_old_block(*RENDER), _old_block(10.0, 5.0), _old_block(6, 1, 0)]
            blocks[slot] = _old_block(*(RENDER, (10.0, 5.0), (6, 1, 0))[slot], more=(cut,))
            with self.subTest(slot=slot):
                sh = shapes.read_shape(_scene(*blocks[1:], node(DONUT, _refs(0, 1, 2)), render=blocks[0]), 3)
                self.assertEqual(len(sh.issues), 1, sh.issues)
                self.assertIn("without an index", sh.issues[0])

    def test_helix_direction_and_bias(self):
        """Direction 1 turns counterclockwise, any other value clockwise; the bias is held to -1 .. 1."""
        def middle(bias, direction=1):
            sh = shapes.read_shape(_parametric(HELIX, (10.0, 10.0, 16.0, 0.5, bias, direction)), 3)
            return sh.splines[0].knots[10]
        _close(self, middle(0.0).point, (0, 10, 8), "bias 0")
        for direction in (0, 2, -1):
            _close(self, middle(0.0, direction).point, (0, -10, 8), "clockwise")
        _close(self, [middle(b).point[2] for b in (1 / 9.0, -1 / 9.0)], (12, 4), "exponent 2")
        for bias in (1.0, -1.0):
            self.assertEqual(middle(bias * 7), middle(bias))
            _close(self, [middle(bias).point[2]], [16 * (0.5 ** 10 if bias < 0 else 1 - 0.5 ** 10)], "exponent 10")

    def test_a_helix_of_too_many_turns_is_refused_before_a_knot_is_made(self):
        with mock.patch.object(shapes, "Knot", side_effect=AssertionError("a knot was made")):
            for turns in (shapes.MAX_KNOTS / 40.0, 1e30):
                with self.assertRaises(shapes.ShapeError) as caught:
                    shapes.read_shape(_parametric(HELIX, (10.0, 5.0, 20.0, turns, 0.0, 1)), 3)
                self.assertIn("more than %d knots" % shapes.MAX_KNOTS, str(caught.exception))

    def test_star_points(self):
        """3 to 100, as 3ds Max draws them, an issue names the stored count; one fillet makes two knots of its own
        corners only."""
        for stored, drawn in ((0, 3), (1, 3), (-7, 3), (101, 100), (1 << 30, 100), (6.5, 6)):
            sh = shapes.read_shape(_parametric(STAR, (20.0, 10.0, stored, 0.0, 0.0, 0.0)), 3)
            self.assertEqual((len(sh.splines[0].knots), sh.issues),
                             (2 * drawn, ("%g points, drawn with %d" % (stored, drawn),)))
        for fillets, kinds in (((2.0, 0.0), (1, 2)), ((0.0, 2.0), (2, 1)), ((2.0, -1.0), (1, 2)), ((2.0, 1.0), (2, 2))):
            sh = shapes.read_shape(_parametric(STAR, (20.0, 10.0, 4, 0.0) + fillets), 3)
            self.assertEqual((len(sh.splines[0].knots), sh.issues), (4 * sum(kinds), ()))
        k = shapes.read_shape(_parametric(STAR, (20.0, 10.0, 4, 0.0, 0.0, 0.0)), 3).splines[0].knots
        _close(self, k[0].point + k[1].point, (10, 0, 0, 20 / math.sqrt(2), 20 / math.sqrt(2), 0), "even at radius 2")
        self.assertTrue(all(x.point == x.in_vec == x.out_vec for x in k))

    def test_star_fillet_and_distort(self):
        """A fillet's knots lie at its length from the corner, mirror images in the corner's radius; distort turns the
        corners at radius 2 alone and is held to -180 .. 180."""
        k = shapes.read_shape(_parametric(STAR, (20.0, 10.0, 4, 0.0, 0.0, 3.0)), 3).splines[0].knots
        first, second = k[0], k[1]
        self.assertAlmostEqual(math.dist(first.point, (10, 0, 0)), 3.0, places=5)
        _close(self, second.point + second.in_vec + second.out_vec,
               [c * s for p in (first.point, first.out_vec, first.in_vec) for c, s in zip(p, (1, -1, 1))], "mirrored")
        self.assertAlmostEqual(math.dist(first.point, first.in_vec), 3 * 0.5517862, places=5)
        self.assertAlmostEqual(math.dist((10, 0, 0), first.out_vec), 3 * (1 - 0.5517862), places=5)

        def corners(distort):
            return shapes.read_shape(_parametric(STAR, (20.0, 10.0, 4, distort, 0.0, 0.0)), 3).splines[0].knots
        _close(self, corners(90.0)[0].point + corners(90.0)[1].point,
               (0, 10, 0, 20 / math.sqrt(2), 20 / math.sqrt(2), 0), "distort 90")
        self.assertEqual(corners(400.0), corners(180.0))
        self.assertEqual(corners(-200.0), corners(-180.0))

    def test_donut(self):
        """Two circles, both counterclockwise, the larger second one too."""
        for radii in ((30.0, 10.0), (10.0, 30.0)):
            sh = shapes.read_shape(_parametric(DONUT, radii), 3)
            self.assertEqual([sp.closed for sp in sh.splines], [True, True])
            for sp, r in zip(sh.splines, radii):
                self.assertEqual(sp, shapes.read_shape(_parametric(7, (r,)), 3).splines[0])
                _close(self, sp.knots[1].point, (0, r, 0), "counterclockwise")

    def test_float_sides_and_point3_radius(self):
        sh = shapes.read_shape(_parametric(3, (10.0, 6.5, 0, 0.0, 1)), 3)
        self.assertEqual((len(sh.splines[0].knots), len(sh.issues)), (6, 1))
        with self.assertRaises(shapes.ShapeError):
            shapes.read_shape(_parametric(7, ((1.0, 2.0, 3.0),)), 3)
        with self.assertRaises(shapes.ShapeError):  # NaN steps
            shapes.read_shape(_parametric(7, (5.0,), interp=(float("nan"), 1, 0)), 3)

    def test_animated_parameter_is_refused(self):
        """An animated ParamBlock2 parameter (an Ellipse's length) has a controller, no value: the shape is
        refused with a reason instead of failing on the controller."""
        class Block:
            def get(self, i, default=None):
                return shapes.pblock.Animated(9) if i == 0 else 20.0

        with self.assertRaises(shapes.ChunkError) as caught:
            shapes._ellipse(shapes._Params(Block()), [])
        self.assertIn("animated", str(caught.exception))

    def test_a_parameter_an_old_block_has_no_value_for_is_refused(self):
        """An old ParamBlock gives None for a parameter a controller holds, as for one not stored: a shape would be
        drawn with 0 in its place. One not stored keeps its default."""
        for cls, params in DEFAULTS.items():
            for k in range(len(params)):
                with self.subTest(cls=cls, index=k), self.assertRaises(shapes.ShapeError) as caught:
                    shapes.read_shape(_parametric(cls, params[:k] + (None,) + params[k + 1:]), 3)
                self.assertIn("parameter %d is animated (a controller)" % k, str(caught.exception))
        self.assertEqual(shapes.read_shape(_parametric(5, (20.0, 30.0)), 3).issues, ())
        cut = shapes.pblock.ParamBlock({0: (0, None)})
        with self.assertRaises(shapes.ChunkError) as caught:
            shapes._values(cut)
        self.assertEqual(str(caught.exception), "parameter 0 has no value")

    def test_rendering_values_of_any_type(self):
        """A rendering value that is no number keeps 3ds Max's default: the shape is still read."""
        s = scene.Scene(node(0x2025, _old_block((1.0, 2.0, 3.0), float("nan"), 0.0, 1.0, 12, 0.0, (1.0, 1.0, 1.0)),
                             _spline_shape(1, [_spline([GOOD])])), _scene().classes)
        sh = shapes.read_shape(s, 1)
        self.assertEqual(sh.render, shapes.DEFAULT_RENDER)

    def test_arc_wraps_and_pie_reversed(self):
        """to below from runs on past 360 degrees; a reversed pie is the closed pie reversed with its first knot
        kept first: from, the center, to, back to from (arc_pie_reverse, as 3ds Max orders it)."""
        sh = shapes.read_shape(_parametric(6, (10.0, 270.0, 90.0, 1, 1)), 3)
        sp = sh.splines[0]
        self.assertTrue(sp.closed)
        _close(self, [c for k in sp.knots for c in k.point[:2]],
                   [0, -10, 0, 0, 0, 10, 10 * math.cos(math.radians(30)), 5, 10 * math.cos(math.radians(30)), -5],
                   "pie")
        self.assertEqual(sp.knots[0].out_vec, sp.knots[0].point)
        self.assertNotEqual(sp.knots[0].in_vec, sp.knots[0].point)
        self.assertEqual(sp.knots[2].in_vec, sp.knots[2].point)
        sh = shapes.read_shape(_parametric(6, (10.0, 270.0, 90.0, 0, 1)), 3)  # reverse alone: to back to from
        _close(self, [c for k in sh.splines[0].knots for c in k.point[:2]],
               [0, 10, 10 * math.cos(math.radians(30)), 5, 10 * math.cos(math.radians(30)), -5, 0, -10], "reversed")
        self.assertFalse(sh.splines[0].closed)


if __name__ == "__main__":
    unittest.main()
