# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests of maxdrop/convert/scene/helpers.py, no Blender: the square a VRayPlane is built as (its size on numbers, its
plane against 3ds Max's oracle) and how a Point's empty is drawn (against the parameters 3ds Max gives).

    python -I -m unittest discover tests
"""
import importlib
import json
import math
import os
import random
import sys
import types
import unittest
from unittest import mock

_TESTS = "maxdrop_unit_tests"  # tests/unit as a package: its files share their support modules, alone or under discover
if _TESTS not in sys.modules:
    _tests = types.ModuleType(_TESTS)
    _tests.__path__ = [os.path.dirname(os.path.abspath(__file__))]
    sys.modules[_TESTS] = _tests
from maxdrop_unit_tests.convert_scene_support import (  # noqa: E402 (after the loader)
    _described, _oracle, _PKG, _world_points, cfb, conv, numpy, reader_scene, ROOT,
)
helpers = importlib.import_module(_PKG + ".convert.scene.helpers")
classids = importlib.import_module(_PKG + ".reader.classids")
pblock = importlib.import_module(_PKG + ".reader.pblock")

FIXTURE = os.path.join(ROOT, "tests", "fixtures", "compounds_helpers.max")
LOOKAT = os.path.join(ROOT, "tests", "fixtures", "lookat.max")
X, Y, Z = (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)
IDENTITY = (X + (0.0,), Y + (0.0,), Z + (0.0,), (0.0, 0.0, 0.0, 1.0))
HALF = math.sqrt(0.5)


def rows(x=X, y=Y, z=Z, move=(0.0, 0.0, 0.0)):
    """A reader matrix (rows)."""
    return tuple(x) + (0.0,), tuple(y) + (0.0,), tuple(z) + (0.0,), tuple(move) + (1.0,)


class Size(unittest.TestCase):
    """plane_square(), the rule on numbers."""

    def check_square(self, got, want):
        for a, b in zip(got, want):
            self.assertAlmostEqual(a, b, places=6)

    def test_ten_times_the_larger_range_under_its_middle(self):
        box = [10.0, -5.0, 0.0], [50.0, 15.0, 3.0]
        self.check_square(helpers.plane_square(box, (0.0, 0.0, 0.0), X, Y), (30.0, 5.0, 400.0))
        self.check_square(helpers.plane_square(box, (30.0, 0.0, -2.0), X, Y), (0.0, 5.0, 400.0))

    def test_along_the_planes_own_axes(self):
        box = [10.0, -5.0, 0.0], [50.0, 15.0, 3.0]
        self.check_square(helpers.plane_square(box, (0.0, 0.0, 0.0), Y, (-1.0, 0.0, 0.0)), (5.0, -30.0, 400.0))
        # upright, the box's height along one axis
        self.check_square(helpers.plane_square(([0.0] * 3, [1.0, 2.0, 30.0]), (0.0, 0.0, 0.0), X, Z), (0.5, 15.0, 300.0))
        # turned by 45 degrees about Z: the corners of a 20 x 20 box reach 20 sqrt(2) along either axis
        self.check_square(helpers.plane_square(([0.0] * 3, [20.0, 20.0, 1.0]), (0.0, 0.0, 0.0), (HALF, HALF, 0.0),
                                               (-HALF, HALF, 0.0)), (20.0 * HALF, 0.0, 400.0 * HALF))

    def test_its_limits(self):
        for wide, side in ((9.0, 100.0), (10.0, 100.0), (11.0, 110.0), (9999.0, 99990.0), (10001.0, 100000.0),
                           (1e30, 100000.0), (0.0, 100.0)):
            self.check_square(helpers.plane_square(([0.0] * 3, [wide, 1.0, 1.0]), (0.0, 0.0, 0.0), X, Y)[2:], (side,))

    def test_a_scene_with_nothing_else(self):
        self.assertEqual(helpers.plane_square(None, (7.0, 8.0, 9.0), X, Y), (0.0, 0.0, 100.0))


def node(index, kind=conv.EMPTY, key=None, world=IDENTITY, **more):
    """A NodeDescription with a world matrix in Blender's convention."""
    return conv.NodeDescription(index, "n%d" % index, None, world, world, kind, key if kind == conv.MESH else None,
                                "VRayPlane", False, (), curve=key if kind == conv.CURVE else None, **more)


def scene_of(points, nodes):
    """A SceneDescription of meshes {key: points} and nodes."""
    desc = conv.SceneDescription(1.0)
    desc.meshes = {k: types.SimpleNamespace(positions=numpy.asarray(p, dtype=numpy.float32).reshape(-1, 3))
                   for k, p in points.items()}
    desc.nodes = nodes
    return desc


@unittest.skipIf(numpy is None, "numpy missing")
class WorldBox(unittest.TestCase):
    def test_every_point_through_its_nodes_matrix(self):
        rng = random.Random(20)
        points = {k: [[rng.uniform(-3, 3) for _ in range(3)] for _ in range(50)] for k in "ab"}
        nodes = []
        for i in range(40):  # instances at turned, scaled and mirrored places, most inside the others' box
            turn = [[rng.uniform(-1, 1) for _ in range(3)] + [rng.uniform(-9, 9)] for _ in range(3)]
            nodes.append(node(i, conv.MESH, rng.choice("ab"), turn + [[0.0, 0.0, 0.0, 1.0]]))
        desc = scene_of(points, nodes)
        every = numpy.concatenate([_world_points(n, desc.meshes[n.mesh]) for n in nodes])
        low, high = helpers.world_box(desc)
        numpy.testing.assert_allclose(low, every.min(axis=0), atol=1e-12)
        numpy.testing.assert_allclose(high, every.max(axis=0), atol=1e-12)

    def test_a_cancel_stops_it_in_a_large_mesh_and_between_nodes(self):
        class Stop(Exception):
            pass

        def after(n):
            left = [n]

            def check():
                left[0] -= 1
                if left[0] < 0:
                    raise Stop
            return check
        points = [[k, -k, 2 * k] for k in range(50)]
        with mock.patch.object(helpers.geometry, "CHECK_EVERY", 7):
            one = scene_of({"a": points}, [node(0, conv.MESH, "a")])
            self.assertEqual(helpers.world_box(one, after(9)), ([0.0, -49.0, 0.0], [49.0, 0.0, 98.0]))
            with self.assertRaises(Stop):  # in its seventh and last block but one
                helpers.world_box(one, after(7))
        still = scene_of({"a": points}, [node(k, conv.MESH, "a") for k in range(30)])  # 29 whose box adds nothing
        with self.assertRaises(Stop):
            helpers.world_box(still, after(20))

    def test_a_curves_knots_are_read_once_for_its_instances(self):
        reads = []

        class Curve:
            @property
            def splines(self):
                reads.append(1)
                return [conv.SplineDescription([(0.0, 0.0, 0.0), (1.0, 2.0, 3.0)], [], [], False)]
        desc = scene_of({}, [node(k, conv.CURVE, "c", ((1.0, 0, 0, float(k)),) + IDENTITY[1:]) for k in range(9)])
        desc.curves = {"c": Curve()}
        self.assertEqual(helpers.world_box(desc), ([0.0, 0.0, 0.0], [9.0, 2.0, 3.0]))
        self.assertEqual(len(reads), 1)

    def test_the_knots_of_a_curve(self):
        desc = scene_of({}, [node(0, conv.CURVE, "c", ((2.0, 0, 0, 1.0),) + IDENTITY[1:])])
        far = (99.0, 99.0, 99.0)  # a handle
        desc.curves = {"c": types.SimpleNamespace(splines=[
            conv.SplineDescription([(0.0, 0.0, 0.0), (1.0, 2.0, 0.0)], [far] * 2, [far] * 2, False),
            conv.SplineDescription([(0.0, -4.0, 5.0)], [far], [far], False)])}
        self.assertEqual(helpers.world_box(desc), ([1.0, -4.0, 0.0], [3.0, 2.0, 5.0]))

    def test_what_adds_nothing(self):
        bad = ((math.inf, 0.0, 0.0, 0.0),) + IDENTITY[1:]
        nan = ((1.0, 0.0, 0.0, math.nan),) + IDENTITY[1:]
        points = {"a": [[1, 2, 3], [4, 5, 6]], "none": []}
        nodes = [node(0), node(1, conv.MESH, "none"), node(2, conv.MESH, "a", bad), node(3, conv.MESH, "a", nan)]
        self.assertIsNone(helpers.world_box(scene_of(points, nodes)))
        nodes.append(node(4, conv.MESH, "a"))
        self.assertEqual(helpers.world_box(scene_of(points, nodes)), ([1.0, 2.0, 3.0], [4.0, 5.0, 6.0]))


@unittest.skipIf(numpy is None, "numpy missing")
class Planes(unittest.TestCase):
    """compounds_helpers' two VRayPlanes against the oracle's object_transform (the node's transform with the object
    offset), which V-Ray's render showed to be the plane (docs/FORMAT.md, "VRayPlane and Point")."""

    @classmethod
    def setUpClass(cls):
        cls.desc, oracle = _described(FIXTURE), _oracle(FIXTURE)
        cls.cases = [(n, o) for n, o in zip(cls.desc.nodes, oracle["nodes"]) if o["base_class_name"] == "VRayPlane"]

    def corners(self, n):
        """The square's corners in the world, in file units, in the order of its face."""
        md = self.desc.meshes[n.mesh]
        return _world_points(n, md)[md.loop_vertices] / self.desc.meters

    def test_the_corners_lie_in_the_objects_plane(self):
        self.assertEqual([n.name for n, _o in self.cases], ["FixtureVRayPlane", "FixtureVRayPlaneBare"])
        for n, o in self.cases:
            m = numpy.asarray(o["object_transform"]).reshape(4, 3)
            normal = numpy.cross(m[0], m[1])
            away = (self.corners(n) - m[3]) @ (normal / numpy.linalg.norm(normal))
            self.assertLess(numpy.abs(away).max(), 0.01, n.name)  # inches; the square is 3937 wide
            # the face turns as the object's axes do: its normal is the object's Z
            a, b, c, _d = self.corners(n)
            self.assertGreater(numpy.dot(numpy.cross(b - a, c - b), normal), 0.0, n.name)

    def test_a_square_of_the_floor_centered_under_the_scene(self):
        others = [n for n in self.desc.nodes if n.kind == conv.MESH and n.class_name != "VRayPlane"]
        low, high = (numpy.asarray(x) / self.desc.meters for x in helpers.world_box(scene_of(
            {n.mesh: self.desc.meshes[n.mesh].positions for n in others}, others)))
        names = [n.name for n in others]
        cut = [n for n in others if n.index in self.desc.booleans]  # the oracle's box is the result's
        boxes = [(o["bbox_min"], o["bbox_max"]) for o in _oracle(FIXTURE)["nodes"]
                 if o["name"] in names and o["name"] not in [n.name for n in cut]]
        boxes.append([numpy.asarray(x) / self.desc.meters for x in helpers.world_box(scene_of(
            {n.mesh: self.desc.meshes[n.mesh].positions for n in cut}, cut))])
        box = numpy.min([a for a, _b in boxes], axis=0), numpy.max([b for _a, b in boxes], axis=0)  # 3ds Max's
        self.assertEqual(names, ["FixtureBox"] + ["FixtureBool" + k for k in (
            "Union", "Intersect", "Subtract", "Reverse", "Nested")] + ["FixtureProSubtract", "FixtureProMixed"])
        numpy.testing.assert_allclose((low, high), box, atol=1e-3)
        for n, o in self.cases:
            p = self.corners(n)
            for k in range(4):
                edge, after = p[(k + 1) % 4] - p[k], p[(k + 2) % 4] - p[(k + 1) % 4]
                self.assertAlmostEqual(numpy.linalg.norm(edge) * self.desc.meters, 100.0, delta=1e-3)
                self.assertAlmostEqual(numpy.dot(edge, after) / (edge @ edge), 0.0, places=5)
            m = numpy.asarray(o["object_transform"]).reshape(4, 3)
            middle = numpy.array([[x, y, z] for x, _y, _z in box for _x, y, _z in box for _x, _y, z in box]) - m[3]
            for axis in m[:2]:
                along = middle @ (axis / numpy.linalg.norm(axis))
                self.assertAlmostEqual((p.mean(axis=0) - m[3]) @ (axis / numpy.linalg.norm(axis)),
                                       (along.min() + along.max()) / 2, delta=0.01, msg=n.name)

    def test_one_plain_face_of_its_own(self):
        for n, _o in self.cases:
            md = self.desc.meshes[n.mesh]
            self.assertEqual((n.kind, md.users, md.name), (conv.MESH, [n.index], n.name))
            self.assertEqual((len(md.positions), md.loop_totals.tolist(), md.material_indices.tolist(),
                              md.sharp_faces.tolist(), len(md.sharp_edges), md.uv_layers),
                             (4, [4], [0], [True], 0, []))
        self.assertEqual([x for x in self.desc.issues if x[1].startswith("plane")],
                         [(n.index, "plane: a VRayPlane has no end in 3ds Max: built as a square of 100 m")
                          for n, _o in self.cases])

    def scene(self):
        cf = cfb.CompoundFile(FIXTURE)
        self.addCleanup(cf.close)
        return reader_scene.Scene.from_file(cf)

    def test_its_material_on_its_one_slot(self):
        """The material of FixtureProSubtract, given to the planes' nodes: the fixture's planes have none."""
        mat = importlib.import_module(_PKG + ".convert.materials")
        reader_materials = importlib.import_module(_PKG + ".reader.materials")
        sc = self.scene()
        desc = conv.describe(sc, 0.0254)
        materials = mat.node_materials(sc, desc)
        used = materials[next(n.index for n in desc.nodes if n.name == "FixtureProSubtract")]
        planes = [n for n in desc.nodes if n.class_name == "VRayPlane"]
        materials[planes[0].index] = used
        slots = mat.assign(desc, materials, mat.MaterialConverter(reader_materials.MaterialGraph(sc)))
        plan = slots[planes[0].mesh]
        self.assertEqual((plan.users, plan.indices.tolist(), len(plan.slots)), ([planes[0].index], [0], 1))
        self.assertIsNotNone(plan.slots[0][0])
        self.assertEqual(slots[planes[1].mesh].slots, [])

    def test_a_displacement_modifier_above_one(self):
        walk = importlib.import_module(_PKG + ".convert.scene.walk")
        fact = types.SimpleNamespace(class_name="VRayDisplacementMod", reason=None, relative=False)
        with mock.patch.object(walk, "_displacements", lambda *a: [fact]):
            desc = conv.describe(self.scene(), 0.0254)
        for n in desc.nodes:
            lines = [r for i, r in desc.issues if i == n.index and r.startswith("modifiers: VRayDisplacementMod")]
            if n.class_name == "VRayPlane":
                self.assertEqual((len(lines), n.displacements), (1, ()))
                self.assertTrue(lines[0].endswith(helpers.ON_PLANE), lines)

    def test_the_modifiers_above_one_are_named_not_applied(self):
        """The Smooth of the fixture's Boolean operand, put above both planes: no fixture has a plane with a modifier."""
        sc = self.scene()
        smooth = next(i for i in range(len(sc)) if sc.is_a(i, classids.SC_OSMODIFIER, classids.SMOOTH))
        real = sc.object_stack

        def stacked(i):
            stack = real(i)
            return stack._replace(modifiers=(smooth,)) if sc.is_a(
                stack.base, classids.SC_GEOMOBJECT, classids.VRAY_PLANE) else stack
        with mock.patch.object(sc, "object_stack", stacked):
            desc = conv.describe(sc, 0.0254)
        planes = [n for n in desc.nodes if n.class_name == "VRayPlane"]
        self.assertEqual([(n.kind, list(n.modifiers), list(n.applied), list(n.converted)) for n in planes],
                         [(conv.MESH, ["Smooth"], [], [])] * 2)


@unittest.skipIf(numpy is None, "numpy missing")
class HandMadePlanes(unittest.TestCase):
    def build(self, world, offset=None, points=None, meters=1.0, **more):
        """(SceneDescription, the plane's NodeDescription) of a VRayPlane whose node has the reader matrix world, beside
        a mesh of points."""
        placed = numpy.asarray(world) if offset is None else numpy.asarray(offset) @ numpy.asarray(world)
        t = types.SimpleNamespace(object_world=lambda i: tuple(map(tuple, placed.tolist())),
                                  offset=lambda i: IDENTITY if offset is None else offset)
        plane = node(5, world=conv.blender_matrix(world, meters), **more)
        desc = scene_of({"a": points or []}, [node(0, conv.MESH, "a"), plane])
        helpers.build_planes(desc, t, [plane], meters)
        return desc, plane

    def corners(self, desc, plane):
        return _world_points(plane, desc.meshes[plane.mesh])

    def test_a_scaled_node_gets_the_same_world_size(self):
        points = [[0, 0, 0], [40, 20, 5]]
        for x, y in (((3.0, 0.0, 0.0), (0.0, 0.25, 0.0)), ((-2.0, 0.0, 0.0), Y), ((0.0, 7.0, 0.0), (5.0, 0.0, 0.0))):
            desc, plane = self.build(rows(x, y, move=(1.0, 2.0, 3.0)), points=points)
            p = self.corners(desc, plane)
            numpy.testing.assert_allclose(p.min(axis=0), (-180, -190, 3), atol=1e-4)
            numpy.testing.assert_allclose(p.max(axis=0), (220, 210, 3), atol=1e-4)
            self.assertEqual(desc.issues, [(5, helpers.PLANE_LINE % 400.0)])

    def test_file_units(self):
        desc, plane = self.build(rows(move=(100.0, 0.0, 200.0)), points=[[0, 0, 0], [40, 20, 5]], meters=0.01)
        p = self.corners(desc, plane)  # the points are in meters, the matrix in centimeters
        numpy.testing.assert_allclose((p.min(axis=0), p.max(axis=0)), ((-180, -190, 2), (220, 210, 2)), atol=1e-4)

    def test_a_sheared_object_keeps_a_square(self):
        desc, plane = self.build(rows(y=(2.0, 1.0, 0.0)), points=[[0, 0, 0], [40, 20, 5]])
        p = self.corners(desc, plane)
        numpy.testing.assert_allclose((p.min(axis=0), p.max(axis=0)), ((-180, -190, 0), (220, 210, 0)), atol=1e-4)

    def test_a_mirrored_offset_turns_the_face_back(self):
        """The offset is baked: the winding follows it, as on any mesh, so the object's Z stays the normal."""
        desc, plane = self.build(rows(), rows((-1.0, 0.0, 0.0), move=(4.0, 5.0, 6.0)))
        md = desc.meshes[plane.mesh]
        a, b, c, _d = md.positions[md.loop_vertices]
        self.assertGreater(numpy.cross(b - a, c - b)[2], 0.0)
        numpy.testing.assert_allclose(md.positions[:, 2], 6.0)
        numpy.testing.assert_allclose(md.positions.mean(axis=0), (4.0, 5.0, 6.0), atol=1e-5)  # no other mesh

    def test_one_that_cannot_be_built_is_a_placeholder(self):
        cases = {"zero": rows(x=(0.0, 0.0, 0.0)), "parallel": rows(y=(3.0, 0.0, 0.0)),
                 "nan": rows(x=(math.nan, 0.0, 0.0)), "far": rows(move=(1e39, 0.0, 0.0)),
                 "infinite": rows(move=(0.0, math.inf, 0.0)), "overflowing": rows(x=(1e200, 1e200, 1e200), y=(1e308,) * 3),
                 "tiny": rows(x=(1e-320, 0.0, 0.0)), "small": rows(x=(1e-39, 0.0, 0.0))}
        for name, world in cases.items():
            with self.subTest(name):
                desc, plane = self.build(world, points=[[0, 0, 0], [40, 20, 5]])
                self.assertEqual((plane.kind, plane.mesh, dict(desc.placeholders)), (conv.EMPTY, None, {"VRayPlane": 1}))
                self.assertEqual(list(desc.meshes), ["a"])
                (index, line), = desc.issues
                self.assertEqual(index, 5)
                self.assertRegex(line, "^plane: not built: (its two axes give no plane|its points do not fit single)")

    def test_receive_shadows_off_is_named_as_on_any_mesh(self):
        desc, _plane = self.build(rows(), receive_shadows=False)
        self.assertEqual(desc.issues, [(5, helpers.PLANE_LINE % 100.0), (5, conv.NO_RECEIVE)])


def params_of(path):
    """{node name: {id: value}} of the Points in a fixture's params sidecar."""
    with open(path[:-4] + ".params.jsonl", encoding="ascii") as f:
        return {r["name"]: {p[0]: p[3] for p in r["params"]} for r in map(json.loads, f) if r.get("class") == "Point"}


class FakeScene:
    """One Point, object 0, whose ParamBlock2 is object 1 (or missing)."""

    def __init__(self, block=True):
        self.block = block

    def __len__(self):
        return 2

    def entry(self, i):
        return types.SimpleNamespace(superclass=classids.SC_PARAMETER_BLOCK2 if i else classids.SC_HELPER,
                                     class_id=classids.PARAM_BLOCK2 if i else classids.POINT)

    def refs(self, i):
        return {0: 1} if self.block and i == 0 else {}

    def chunk(self, i):
        return None


class Points(unittest.TestCase):
    @unittest.skipIf(numpy is None, "numpy missing")
    def test_the_fixture_points_as_their_parameters_say(self):
        desc, params = _described(FIXTURE), params_of(FIXTURE)
        got = {n.name: n for n in desc.nodes if n.class_name == "Point"}
        self.assertEqual(sorted(got), sorted(params))
        self.assertEqual(len(got), 6)
        shapes = {}
        for name, p in params.items():
            shape, size, in_front = got[name].display
            shapes[name] = shape
            self.assertEqual(shape, "CUBE" if p[4] else "ARROWS" if p[2] else "PLAIN_AXES", name)
            self.assertAlmostEqual(size, p[0] * 0.0254, places=9, msg=name)
            self.assertIs(in_front, bool(p[6]), name)
            self.assertEqual((got[name].kind, got[name].mesh), (conv.EMPTY, None), name)
        self.assertEqual(sorted(shapes.values()), ["ARROWS", "CUBE"] + ["PLAIN_AXES"] * 4)
        self.assertEqual([n for n in got if got[n].display.in_front], ["FixturePointTop"])
        self.assertNotIn("Point", desc.placeholders)
        self.assertTrue(all(n.display is None for n in desc.nodes if n.class_name != "Point"))

    @unittest.skipIf(numpy is None, "numpy missing")
    def test_lookats_point_is_an_empty_and_no_placeholder(self):
        desc = _described(LOOKAT)
        point = next(n for n in desc.nodes if n.name == "FixtureAim")
        self.assertEqual((point.kind, point.class_name, point.display.shape, point.display.in_front),
                         (conv.EMPTY, "Point", "PLAIN_AXES", False))
        self.assertAlmostEqual(point.display.size, 20 * desc.meters)
        self.assertEqual(dict(desc.placeholders), {})

    def display(self, values, damaged=()):
        params = {pid: pblock.Param(pid, 0, 0, (v,), None, None) for pid, v in values.items()}
        params.update({pid: pblock.Param(pid, 0, 0, None, b"", "cut") for pid in damaged})
        block = pblock.ParamBlock2(0, 1, 0, params)
        with mock.patch.object(pblock.ParamBlock2, "from_chunk", lambda *a, **k: block):
            return helpers.point_display(FakeScene(), 0, 0.5)

    def test_the_box_comes_before_the_tripod(self):
        self.assertEqual(self.display({0: 3.0, 2: 1, 4: 1, 6: 1}), ("CUBE", 1.5, True))
        self.assertEqual(self.display({0: 3.0, 1: 1, 2: 1, 3: 1, 5: 1}), ("ARROWS", 1.5, False))
        self.assertEqual(self.display({0: 0.0}), ("PLAIN_AXES", 0.0, False))  # the switches not stored: off

    def test_a_block_that_cannot_be_read(self):
        for values, damaged, why in (({}, (), "^no size$"), ({}, (0,), "^no size$"), ({0: -1.0}, (), "^a size of -1$"),
                                     ({0: math.nan}, (), "parameter 0 is not a number"),
                                     ({0: math.inf}, (), "parameter 0 is not a number"),
                                     ({0: pblock.Animated(7)}, (), "parameter 0 is animated"),
                                     ({0: 1.0, 4: pblock.Animated(7)}, (), "parameter 4 is animated")):
            with self.subTest(why), self.assertRaisesRegex(conv.ChunkError, why):
                self.display(values, damaged)
        with self.assertRaisesRegex(conv.ChunkError, "no parameter block"):
            helpers.point_display(FakeScene(block=False), 0, 1.0)

    @unittest.skipIf(numpy is None, "numpy missing")
    def test_it_stays_a_placeholder_with_a_line(self):
        def refuse(scene, base, meters):
            raise conv.ChunkError("no size")
        cf = cfb.CompoundFile(FIXTURE)
        self.addCleanup(cf.close)
        with mock.patch.object(helpers, "point_display", refuse):
            desc = conv.describe(reader_scene.Scene.from_file(cf), 0.0254)
        points = [n for n in desc.nodes if n.class_name == "Point"]
        self.assertEqual((desc.placeholders["Point"], {n.display for n in points}), (6, {None}))
        self.assertEqual([x for x in desc.issues if x[1].startswith("point")],
                         [(n.index, "point: its parameters cannot be read: no size") for n in points])


if __name__ == "__main__":
    unittest.main()
