# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""ChamferBox and ChamferCyl (maxdrop/convert/primitives/chamfer.py), no Blender.

The 35 of the fixtures parametric_objects, chamfers (ParamBlock2) and primitives_2017 (old ParamBlock): their parameters
against 3ds Max's (<fixture>.params.jsonl), their meshes against the TriMeshes 3ds Max built (<fixture>.mesh.jsonl),
points, polygons, IDs, smoothing groups, UVs and hidden edges, and through convert.scene the oracle's counts and world
boxes (the two under a TurboSmooth: test_polygons_caps.py). The Cylinder of chamfers: a Slice From 360 To 0; slices of
angles a turn or more apart on every sliced primitive.
Hand-made blocks: the defaults, a fillet at and past its limit, sizes and counts 3ds Max would change, the corner
budget, a height below 0, whole turns.

    python -I -m unittest discover tests
"""
import importlib
import itertools
import json
import math
import os
import sys
import types
import unittest

try:
    import numpy
except ImportError:  # optional here: CI installs it, Blender ships it
    numpy = None

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

_PKG = "maxdrop_convert_test"  # the package the convert tests make: maxdrop/__init__.py (bpy) never runs
if _PKG not in sys.modules:
    _pkg = types.ModuleType(_PKG)
    _pkg.__path__ = [os.path.join(ROOT, "maxdrop")]
    sys.modules[_PKG] = _pkg
cfb = importlib.import_module(_PKG + ".reader.cfb")
classids = importlib.import_module(_PKG + ".reader.classids")
geometry = importlib.import_module(_PKG + ".reader.geometry")
pblock = importlib.import_module(_PKG + ".reader.pblock")
scene = importlib.import_module(_PKG + ".reader.scene")
polygons = importlib.import_module(_PKG + ".convert.polygons")
prim = importlib.import_module(_PKG + ".convert.primitives")
conv = importlib.import_module(_PKG + ".convert.scene")
_TESTS = "maxdrop_unit_tests"  # tests/unit as a package: its files share their support modules, alone or under discover
if _TESTS not in sys.modules:
    _tests = types.ModuleType(_TESTS)
    _tests.__path__ = [os.path.dirname(os.path.abspath(__file__))]
    sys.modules[_TESTS] = _tests
from maxdrop_unit_tests.primitives_support import compare, load_dump  # noqa: E402 (the loader)

FIXTURES = {"parametric_objects": 8, "primitives_2017": 7, "chamfers": 20}  # chamfer objects in each
CLASSES = {"ChamferBox": classids.CHAMFER_BOX, "ChamferCyl": classids.CHAMFER_CYL}
SLICED = {"FixtureCCylSlice", "FixtureCCyl17", "FixtureCCyl17Slice", "FixtureCCylSliceDown", "FixtureCCylSliceDownReal",
          "FixtureCCylWhole", "FixtureCCylTurn", "FixtureCCylHalfSlice", "FixtureCCylTurbo"}
SMOOTHED = {"FixtureCBoxTurbo", "FixtureCCylTurbo"}
# where 3ds Max's V is infinite (null in the sidecar): on the axis of the cut planes of a side that has no height left
NO_SIDE = "FixtureCCylHalfSlice"
EXACT = 2e-5  # points and UVs, in 3ds Max's order: far below the 0.001 a box of 0.008 grows by


def _path(fixture, suffix):
    return os.path.join(ROOT, "tests", "fixtures", fixture + suffix)


def _edges(data):
    """{(vertex, next vertex): loop} of data's polygons."""
    v = data.loop_vertices.tolist()
    return {(v[s + k], v[s + (k + 1) % n]): s + k
            for s, n in zip(data.loop_starts.tolist(), data.loop_totals.tolist()) for k in range(n)}


def _without_nulls(dump):
    """The corners (point, u, v) of dump whose U or V is null; that number is made 0, MaxDrop's."""
    out = []
    for f in dump["faces"]:
        for v, uv in zip(f["v"], f.get("uv", ())):
            if None in uv:
                out.append((dump["verts"][v], *uv[:2]))
                uv[:] = [0.0 if x is None else x for x in uv]
    return out


@unittest.skipUnless(numpy is not None, "numpy is missing")
class Sidecars(unittest.TestCase):
    """The fixtures' objects against what 3ds Max wrote beside them."""

    @classmethod
    def setUpClass(cls):
        cls.rows, cls.built = {}, {}  # by node name: (its row of params.jsonl, its row of mesh.jsonl), what is built
        cls.nulls = {}
        for fixture, count in FIXTURES.items():
            with open(_path(fixture, ".params.jsonl"), encoding="ascii") as f:
                params = {r["name"]: r for r in map(json.loads, f) if r and r.get("class") in CLASSES}
            dump = load_dump(_path(fixture, ".mesh.jsonl"))
            assert len(params) == count, (fixture, len(params))
            with cfb.CompoundFile(_path(fixture, ".max")) as cf:
                sc = scene.Scene.from_file(cf)
                objects = {n.name: sc.object_stack(n.object).base for n in map(sc.node, sc.walk())}
                for name, row in params.items():
                    cls.rows[name] = row, dump[name]
                    cls.nulls[name] = _without_nulls(dump[name])
                    cls.built[name] = prim.read_params(sc, objects[name]), prim.mesh(sc, objects[name])

    def test_the_parameters_are_3ds_max_s(self):
        for name, (row, _dump) in self.rows.items():
            with self.subTest(name):
                (p, issues), _mesh = self.built[name]
                self.assertEqual((p.name, p.class_id, p.real_world, issues),
                                 (row["class"], CLASSES[row["class"]], bool(row["object"]["realWorldMapSize"]), []))
                want = {pid: value for pid, _name, _type, value in row["params"]}
                got = {pid: p.values[key] for key, (pid, _k, _d, _m) in prim._SPECS[p.class_id][1].items()}
                self.assertEqual(sorted(got), sorted(want))
                for pid, value in got.items():
                    self.assertTrue(math.isclose(value, want[pid], rel_tol=1e-6), "%d: %r, %r" % (
                        pid, value, want[pid]))

    def test_the_meshes_equal_3ds_max(self):
        self.assertEqual(len(self.rows), sum(FIXTURES.values()))
        problems = []
        for name, (_row, dump) in self.rows.items():
            _params, (data, issues) = self.built[name]
            self.assertEqual(issues, [], name)
            problems += compare(name, data, dump)
        self.assertEqual(problems, [])

    def test_an_infinite_v_is_0_on_the_axis_only(self):
        self.assertEqual({name for name, nulls in self.nulls.items() if nulls}, {NO_SIDE})
        self.assertEqual({(x, y, z, u, v) for (x, y, z), u, v in self.nulls[NO_SIDE]}, {(0, 0, 5, 0, None)})

    def test_the_points_and_triangles_are_in_3ds_max_s_order(self):
        """A polygon's triangles from its first corner are 3ds Max's, the split of a quad too; each corner's UV."""
        for name, (_row, dump) in self.rows.items():
            _params, (data, _issues) = self.built[name]
            want = numpy.asarray(dump["verts"], dtype=numpy.float64)
            self.assertEqual(data.positions.shape, want.shape, name)
            self.assertLessEqual(float(numpy.abs(data.positions - want).max()), EXACT, name)
            v = data.loop_vertices.tolist()
            corners = [(s, s + k, s + k + 1) for s, n in zip(data.loop_starts.tolist(), data.loop_totals.tolist())
                       for k in range(1, n - 1)]
            ours = [tuple(v[c] for c in t) for t in corners]
            theirs = [tuple(f["v"]) for f in dump["faces"]]
            self.assertEqual([t[t.index(min(t)):] + t[:t.index(min(t))] for t in ours],
                             [t[t.index(min(t)):] + t[:t.index(min(t))] for t in theirs], name)
            self.assertEqual(sorted(data.maps), [1] if "uv" in dump["faces"][0] else [], name)
            if data.maps:
                uv = data.maps[1].uvw[data.maps[1].indices, :2]
                got = [uv[t[o.index(x)]] for t, o, f in zip(corners, ours, theirs) for x in f]
                numpy.testing.assert_allclose(got, [x[:2] for f in dump["faces"] for x in f["uv"]], rtol=0, atol=EXACT,
                                              err_msg=name)

    def test_the_polygons_are_as_many_as_counted(self):
        """The count the corner budget is held against."""
        for name in self.rows:
            (p, _), (data, _issues) = self.built[name]
            self.assertEqual(prim._faces(p), len(data.loop_starts), name)

    def test_the_hidden_edges_are_those_3ds_max_hides_on_both_sides(self):
        """The spokes of a slice's four fans; a cap's, hidden on one side only, stay."""
        for name, (_row, dump) in self.rows.items():
            _params, (data, _issues) = self.built[name]
            seen = {}
            for f in dump["faces"]:
                for k in range(3):
                    seen.setdefault(frozenset((f["v"][k], f["v"][(k + 1) % 3])), []).append(f["vis"][k])
            ours = _edges(data)  # the points' order is 3ds Max's: the numbers are too
            want = {e for e in ours if not any(seen[frozenset(e)])}
            got = set() if data.hidden is None else {e for e, loop in ours.items() if data.hidden[loop]}
            self.assertEqual(got, want, name)
            self.assertEqual(bool(want), name in SLICED, name)

    def test_a_smoother_gets_3ds_max_s_polygons(self):
        """MaxDrop's polygons joined across their hidden edges are 3ds Max's triangles joined across theirs."""
        for name, (_row, dump) in self.rows.items():
            _params, (data, _issues) = self.built[name]
            faces = dump["faces"]
            theirs = geometry.MeshData(numpy.asarray(dump["verts"], dtype=numpy.float32),
                                       numpy.asarray([f["v"] for f in faces], dtype=numpy.int32).reshape(-1),
                                       numpy.arange(0, 3 * len(faces), 3, dtype=numpy.int32),
                                       numpy.asarray([f["sg"] for f in faces], dtype=numpy.uint32),
                                       numpy.asarray([f["mat"] - 1 for f in faces], dtype=numpy.uint16), {})
            theirs = polygons.join(theirs, [not x for f in faces for x in f["vis"]]).data
            ours = data if data.hidden is None else polygons.join(data, data.hidden).data
            self.assertEqual(sorted(ours.loop_totals.tolist()), sorted(theirs.loop_totals.tolist()), name)
            self.assertEqual(len(ours.positions), len(theirs.positions), name)

    def test_counts_and_world_boxes_equal_the_oracle(self):
        for fixture, count in FIXTURES.items():
            desc = conv.read(_path(fixture, ".max"), meters=1.0)
            with open(_path(fixture, ".oracle.json"), encoding="ascii") as f:
                oracle = {o["name"]: o for o in json.load(f)["nodes"]}
            nodes = [n for n in desc.nodes if n.name in self.rows]
            self.assertEqual(len(nodes), count)
            self.assertFalse({i for i, _line in desc.issues} & {n.index for n in nodes})
            for node in nodes:
                if node.name in SMOOTHED:
                    continue
                o = oracle[node.name]
                self.assertEqual(node.kind, conv.MESH, node.name)
                md = desc.meshes[node.mesh]
                self.assertEqual((len(md.positions), int((md.loop_totals - 2).sum())),
                                 (o["eval_verts"], o["eval_faces"]), node.name)
                m = numpy.asarray(node.world, dtype=numpy.float64)
                world = md.positions.astype(numpy.float64) @ m[:3, :3].T + m[:3, 3]
                numpy.testing.assert_allclose(world.min(axis=0), o["bbox_min"], atol=1e-3, err_msg=node.name)
                numpy.testing.assert_allclose(world.max(axis=0), o["bbox_max"], atol=1e-3, err_msg=node.name)


@unittest.skipUnless(numpy is not None, "numpy is missing")
class WholeTurn(unittest.TestCase):
    """A Slice of angles whole turns apart (revolved.py _pie, which every sliced primitive shares)."""

    # (From, To) in degrees: whether 3ds Max 2020 built a whole turn, else a sliver, of a Cylinder, Cone and ChamferCyl,
    # of a Sphere, of a Tube and Torus (scratch objects)
    TURNS = {(-45, 315): (0, 1, 0), (315, -45): (1, 1, 1), (-30, 330): (0, 0, 0), (-60, 300): (1, 1, 0),
             (180, 540): (1, 0, 0), (540, 180): (1, 1, 1), (0, 1080): (1, 1, 0), (0, -720): (1, 1, 1),
             (10, 730): (1, 0, 0), (-553, -193): (0, 0, 1), (484, 844): (0, 1, 1), (-361, -1): (0, 0, 1),
             (4000, 400): (0, 1, 0)}
    SIZES = {"radius": 10.0, "radius1": 10.0, "radius2": 3.0, "height": 13.0, "fillet": 2.0, "sides": 5, "segs": 5}

    def test_a_turn_or_a_sliver_as_in_3ds_max(self):
        for k, group in enumerate(((classids.CYLINDER, classids.CONE, classids.CHAMFER_CYL), (classids.SPHERE,),
                                   (classids.TUBE, classids.TORUS))):
            for class_id in group:
                spec = prim._SPECS[class_id][1]
                for angles, want in self.TURNS.items():
                    a, b = (float(numpy.float32(math.radians(x))) for x in angles)
                    values = dict(self.SIZES, slice=1, slice_from=a, slice_to=b)
                    p, _issues = prim.params_of(class_id, Block({spec[key][0]: v for key, v in values.items()
                                                                 if key in spec}))
                    data, _issues = prim.build(p)
                    across = numpy.ptp(data.positions[:, :2], axis=0).max()
                    self.assertEqual(across > 15.0, bool(want[k]), "%s %s" % (p.name, angles))

    def _cylinder(self, angles, height=13.0, sides=5, real_world=False):
        """{material ID: [(points, UVs) per polygon]} of a sliced Cylinder of radius 10."""
        a, b = (math.radians(x) for x in angles)
        spec = prim._SPECS[classids.CYLINDER][1]
        values = dict(radius=10.0, height=height, height_segs=1, cap_segs=1, sides=sides, slice=1, slice_from=a,
                      slice_to=b)
        p, _issues = prim.params_of(classids.CYLINDER, Block({spec[key][0]: v for key, v in values.items()}))
        data, _issues = prim.build(p._replace(real_world=real_world))
        uv = data.maps[1].uvw[data.maps[1].indices, :2]
        out = {}
        for s, n, m in zip(data.loop_starts.tolist(), data.loop_totals.tolist(), data.material_ids.tolist()):
            out.setdefault(m + 1, []).append((data.positions[data.loop_vertices[s:s + n]], uv[s:s + n]))
        return out

    def test_the_seam_of_a_sliced_cylinder(self):
        """3ds Max's numbers (scratch objects): the U of each side face, and at a cut plane's rim, which is shifted by
        itself; under a negative height a whole turn starts a turn up."""
        for angles, height, side, plane in (
                ((20, 380), 13.0, (-0.19444, 0.00556, 0.20556, 0.40556, 0.60556), 0.80556),
                ((-720, 0), -13.0, (0.55, 0.35, 0.15, -0.05, 0.75), 0.75)):
            with self.subTest(angles=angles):
                faces = self._cylinder(angles, height)
                low = [float(uv[:, 0].min()) for _points, uv in faces[3]]
                numpy.testing.assert_allclose(low, side, atol=2e-5)
                for cut in (4, 5):
                    rim = [uv[k][0] for points, uv in faces[cut] for k, p in enumerate(points)
                           if numpy.hypot(*p[:2]) > 1.0]
                    numpy.testing.assert_allclose(rim, plane, atol=2e-5)

    def test_a_real_world_cap_reaches_to_its_center(self):
        """From 155 To 10: the arc lies above the axis, and the top cap's V starts at the axis (3ds Max's: 9.063078, 0
        at the center)."""
        faces = self._cylinder((155, 10), sides=6, real_world=True)
        top = [uv[k] for points, uv in faces[1] for k, p in enumerate(points) if abs(p[2] - 13.0) < 1e-6
               and numpy.hypot(*p[:2]) < 1e-6]
        self.assertGreater(len(top), 0)
        numpy.testing.assert_allclose(top, [[9.063078, 0.0]] * len(top), atol=2e-5)

    def test_the_cylinder_is_3ds_max_s(self):
        with cfb.CompoundFile(_path("chamfers", ".max")) as cf:
            sc = scene.Scene.from_file(cf)
            obj, = (n.object for n in map(sc.node, sc.walk()) if n.name == "FixtureCylinderTurn")
            data, issues = prim.mesh(sc, obj)
        dump = load_dump(_path("chamfers", ".mesh.jsonl"))["FixtureCylinderTurn"]
        self.assertEqual((issues, compare("FixtureCylinderTurn", data, dump)), ([], []))


class Block:
    """A stand-in parameter block: get(pid) from a dict."""

    issues = ()

    def __init__(self, values):
        self.values = values

    def get(self, pid, tab=0, default=None):
        return self.values.get(pid, default)


BOX = dict(length=10.0, width=12.0, height=8.0, fillet=1.0)
CYL = dict(radius=6.0, height=10.0, fillet=1.0)


def _params(cls, sizes, **values):
    spec = prim._SPECS[CLASSES[cls]][1]
    p, issues = prim.params_of(CLASSES[cls], Block({spec[key][0]: v for key, v in {**sizes, **values}.items()}))
    assert issues == [], issues
    return p


@unittest.skipUnless(numpy is not None, "numpy is missing")
class HandMade(unittest.TestCase):
    def _refused(self, reason, cls, sizes, **values):
        with self.assertRaisesRegex(prim.PrimitiveError, reason):
            prim.build(_params(cls, sizes, **values))

    def test_the_defaults_of_parameters_not_stored(self):
        """The fillet, counts and switches of MAXScript's help (3ds Max 2018); a size not stored stays 0, refused."""
        p = _params("ChamferBox", {})
        self.assertEqual(p.values, dict(length=0.0, width=0.0, height=0.0, fillet=0.01, length_segs=1, width_segs=1,
                                        height_segs=1, fillet_segs=3, mapping=True, smooth=True))
        p = _params("ChamferCyl", {})
        self.assertEqual(p.values, dict(radius=0.0, height=0.0, fillet=0.0, height_segs=1, fillet_segs=1, sides=12,
                                        cap_segs=1, smooth=True, slice=False, slice_from=0.0, slice_to=0.0,
                                        mapping=True))

    def test_a_fillet_at_its_limit_is_built(self):
        """Half of a ChamferBox's smallest size less 0.005; a ChamferCyl's radius (its caps then a point) or half its
        height (its side then a line), also stored a rounding past it."""
        for cls, sizes in (("ChamferBox", dict(BOX, fillet=3.995)), ("ChamferBox", dict(BOX, width=3.0, fillet=1.495)),
                           ("ChamferCyl", dict(CYL, fillet=5.0)), ("ChamferCyl", dict(CYL, fillet=5.0000004)),
                           ("ChamferCyl", dict(CYL, radius=2.0, fillet=2.0)),
                           ("ChamferCyl", dict(CYL, height=-10.0, fillet=5.0, mapping=0))):
            with self.subTest(cls=cls, sizes=sizes):
                p = _params(cls, sizes)
                data, issues = prim.build(p)
                self.assertEqual((issues, len(data.loop_starts)), ([], prim._faces(p)))
                self.assertTrue(numpy.isfinite(data.positions).all())

    def test_a_box_s_fillet_past_its_limit_is_cut(self):
        """The mesh of one at the limit, whichever size is the smallest."""
        for sizes, limit in ((dict(BOX, fillet=4.0), 3.995), (dict(BOX, height=-8.0, fillet=50.0), 3.995),
                             (dict(BOX, length=2.0), 0.995), (dict(BOX, width=1.5, fillet=0.75), 0.745)):
            with self.subTest(sizes=sizes):
                cut, issues = prim.build(_params("ChamferBox", sizes, length_segs=2))
                want, _issues = prim.build(_params("ChamferBox", dict(sizes, fillet=limit), length_segs=2))
                self.assertEqual(issues, [])
                numpy.testing.assert_array_equal(cut.positions, want.positions)
                numpy.testing.assert_array_equal(cut.maps[1].uvw, want.maps[1].uvw)

    def test_a_box_too_thin_for_a_fillet_grows(self):
        """Half of a size of 0.008 less 0.005 is a fillet of -0.001: 0.001 more on every side."""
        for key, size in (("height", 0.008), ("height", -0.008), ("width", 0.008), ("length", 0.008)):
            for fillet in (0.0, 1.0):
                with self.subTest(key=key, size=size, fillet=fillet):
                    data, issues = prim.build(_params("ChamferBox", BOX, **{key: size, "fillet": fillet}))
                    self.assertEqual(issues, [])
                    spans = [abs({**BOX, key: size}[k]) + 0.002 for k in ("width", "length", "height")]
                    numpy.testing.assert_allclose(numpy.ptp(data.positions, axis=0), spans, atol=1e-6)

    def test_a_box_thin_all_round_has_finite_uvs_or_is_refused(self):
        """Under a fillet below 0 what the side's U is divided by can be 0: about 0.0017 long and wide."""
        sizes = (1e-30, 0.0005, 0.0017, 0.004, 0.0099, 3e38)
        built = 0
        for length, width, height, segs in itertools.product(sizes, sizes, sizes, (1, 2, 5)):
            p = _params("ChamferBox", dict(length=length, width=width, height=height, fillet=0.0), fillet_segs=segs)
            try:
                data, _issues = prim.build(p)
            except prim.PrimitiveError:
                continue
            built += 1
            self.assertTrue(numpy.isfinite(data.positions).all() and numpy.isfinite(data.maps[1].uvw).all(), p)
        self.assertGreater(built, 0)

    def test_what_is_refused_of_a_fillet(self):
        """A ChamferCyl's past its limit (3ds Max itself never stores one), either one's below 0."""
        for cls, sizes, line in (
                ("ChamferCyl", dict(CYL, fillet=5.1), r"^fillet 5\.1 is not built \(past 3ds Max's limit, 5\)$"),
                ("ChamferCyl", dict(CYL, radius=2.0, fillet=2.5), r"^fillet 2\.5 .* limit, 2\)$"),
                ("ChamferCyl", dict(CYL, fillet=-1.0), "^fillet -1 is not built$"),
                ("ChamferBox", dict(BOX, fillet=-1.0), "^fillet -1 is not built$")):
            with self.subTest(cls=cls, sizes=sizes):
                self._refused(line, cls, sizes)

    def test_a_parameter_a_controller_holds_is_refused(self):
        """In a ParamBlock2; the old block: test_primitives_2017.py."""
        for cls, class_id in CLASSES.items():
            for pid, _k, _d, _m in prim._SPECS[class_id][1].values():
                with self.assertRaisesRegex(prim.PrimitiveError, r"^parameter %d is animated" % pid):
                    prim.params_of(class_id, Block({pid: pblock.Animated(7)}))

    def test_a_size_of_0_or_below_is_refused(self):
        for cls, sizes, keys in (("ChamferBox", BOX, ("length", "width")), ("ChamferCyl", CYL, ("radius",))):
            for key in keys:
                for size in (0.0, -3.0):
                    with self.subTest(cls=cls, key=key, size=size):
                        self._refused("^%s %g is not built$" % (key, size), cls, sizes, **{key: size})
            self._refused("^height 0 is not built$", cls, sizes, height=0.0)

    def test_a_count_too_low_is_refused_not_raised(self):
        for cls, sizes in (("ChamferBox", BOX), ("ChamferCyl", CYL)):
            for key, (_pid, kind, _d, _m) in prim._SPECS[CLASSES[cls]][1].items():
                least = 3 if key == "sides" else 1
                for count in (least - 1, -5, -2 ** 31) if kind == "i" else ():
                    with self.subTest(cls=cls, key=key, count=count):
                        self._refused(r"^%s %d is not built \(less than %d\)$" % (key.replace("_", " "), count, least),
                                      cls, sizes, **{key: count})

    def test_past_the_corner_budget_nothing_is_built(self):
        for cls, sizes in (("ChamferBox", BOX), ("ChamferCyl", CYL)):
            for key, (_pid, kind, _d, _m) in prim._SPECS[CLASSES[cls]][1].items():
                if kind == "i":
                    with self.subTest(cls=cls, key=key):
                        self._refused("face", cls, sizes, **{key: 2 ** 31 - 1})

    def test_a_mesh_just_below_the_budget(self):
        for cls, sizes, counts in (("ChamferBox", BOX, dict(length_segs=500, width_segs=500)),
                                   ("ChamferCyl", CYL, dict(sides=1000, cap_segs=200, height_segs=100, slice=1,
                                                            slice_from=1.0))):
            with self.subTest(cls):
                p = _params(cls, sizes, **counts)
                self.assertGreater(prim._faces(p) * 4, prim.MAX_CORNERS * 0.9)
                data, _issues = prim.build(p)
                self.assertEqual(len(data.loop_starts), prim._faces(p))

    def test_a_height_below_0_hangs_the_same_mesh_from_the_pivot(self):
        """The same UVs too, the cut planes' V from the bottom up."""
        for cls, sizes, values in (("ChamferBox", BOX, {}), ("ChamferCyl", CYL, {}), ("ChamferCyl", CYL, dict(
                slice=1, slice_from=1.0, slice_to=3.0))):
            for real in (False, True):
                with self.subTest(cls=cls, values=values, real=real):
                    down, issues = prim.build(_params(cls, sizes, height=-sizes["height"], **values)._replace(
                        real_world=real))
                    self.assertEqual(issues, [])
                    up, _issues = prim.build(_params(cls, sizes, **values)._replace(real_world=real))
                    numpy.testing.assert_allclose(down.positions, up.positions - [0, 0, sizes["height"]], atol=1e-6)
                    self.assertEqual(down.loop_vertices.tolist(), up.loop_vertices.tolist())
                    numpy.testing.assert_allclose(down.maps[1].uvw, up.maps[1].uvw, atol=2e-6)

    def test_a_whole_turn_keeps_its_cut_planes(self):
        """The mesh of From 0 To 0, turned; a From 0.00001 degrees past To is a sliver."""
        turn = float(numpy.float32(2 * math.pi))
        whole, _issues = prim.build(_params("ChamferCyl", CYL, slice=1))
        for a, b in ((turn, 0.0), (0.0, turn), (-turn, 0.0), (2 * turn, 0.0), (0.0, 2 * turn), (1.0, 1.0)):
            with self.subTest(a=a, b=b):
                data, _issues = prim.build(_params("ChamferCyl", CYL, slice=1, slice_from=a, slice_to=b))
                cos, sin = math.cos(b), math.sin(b)
                turned = whole.positions @ [[cos, sin, 0], [-sin, cos, 0], [0, 0, 1]]
                numpy.testing.assert_allclose(data.positions, turned, atol=1e-5)
        sliver, _issues = prim.build(_params("ChamferCyl", CYL, slice=1, slice_from=math.radians(1e-5)))
        self.assertLess(numpy.ptp(sliver.positions[:, 1]), 1e-5)

    def test_one_fillet_segment_has_smoothing_groups_of_its_own(self):
        """3ds Max's edges around the fillets, but not where Smooth is off or the fillet has more segments."""
        for values, groups in ((dict(fillet_segs=1), {4, 8, 16}), (dict(fillet_segs=2), {4}),
                               (dict(fillet_segs=1, smooth=0), {0})):
            data, _issues = prim.build(_params("ChamferCyl", CYL, **values))
            self.assertEqual(set(data.smoothing_groups.tolist()), groups, values)

    def test_real_world_size_scales_the_mapping(self):
        """A ChamferCyl's caps by the diameter, its side by the outline and the height without the fillets."""
        p = _params("ChamferCyl", CYL)
        plain, _issues = prim.build(p)
        real, _issues = prim.build(p._replace(real_world=True))
        outermost = numpy.isclose(numpy.hypot(*plain.positions[plain.loop_vertices, :2].T), 6.0)
        side = numpy.repeat(numpy.logical_and.reduceat(outermost, plain.loop_starts), plain.loop_totals)
        self.assertEqual(int(side.sum()), 12 * 4)
        a, b = (d.maps[1].uvw[d.maps[1].indices, :2] for d in (plain, real))
        numpy.testing.assert_allclose(b[side], a[side] * [12 * math.pi, 8.0], atol=1e-5)
        numpy.testing.assert_allclose(b[~side], a[~side] * 12.0, atol=1e-5)


if __name__ == "__main__":
    unittest.main()
