# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""ChamferBox and ChamferCyl (maxdrop/convert/primitives/chamfer.py), no Blender.

The 15 of the fixtures parametric_objects (ParamBlock2) and primitives_2017 (old ParamBlock): their parameters against
3ds Max's (<fixture>.params.jsonl), their meshes against the TriMeshes 3ds Max built (<fixture>.mesh.jsonl), points,
polygons, IDs, smoothing groups, UVs and hidden edges, and through convert.scene the oracle's counts and world boxes.
Hand-made blocks: the defaults, a fillet at and past its limit, sizes and counts 3ds Max would change, the corner
budget, a height below 0 with mapping, the slices no fixture shows.

    python -I -m unittest discover tests
"""
import importlib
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
from maxdrop_unit_tests.primitives_support import POSITION_TOLERANCE, compare, load_dump  # noqa: E402 (the loader)

FIXTURES = {"parametric_objects": 8, "primitives_2017": 7}  # chamfer objects in each
CLASSES = {"ChamferBox": classids.CHAMFER_BOX, "ChamferCyl": classids.CHAMFER_CYL}
SLICED = {"FixtureCCylSlice", "FixtureCCyl17", "FixtureCCyl17Slice"}
NO_MAPPING = "mapping coordinates are not built"


def _path(fixture, suffix):
    return os.path.join(ROOT, "tests", "fixtures", fixture + suffix)


def _edges(data):
    """{(vertex, next vertex): loop} of data's polygons."""
    v = data.loop_vertices.tolist()
    return {(v[s + k], v[s + (k + 1) % n]): s + k
            for s, n in zip(data.loop_starts.tolist(), data.loop_totals.tolist()) for k in range(n)}


@unittest.skipUnless(numpy is not None, "numpy is missing")
class Sidecars(unittest.TestCase):
    """The fixtures' objects against what 3ds Max wrote beside them."""

    @classmethod
    def setUpClass(cls):
        cls.rows, cls.built = {}, {}  # by node name: (its row of params.jsonl, its row of mesh.jsonl), what is built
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
        self.assertEqual(len(self.rows), 15)
        problems = []
        for name, (_row, dump) in self.rows.items():
            _params, (data, issues) = self.built[name]
            self.assertEqual(issues, [], name)
            problems += compare(name, data, dump)
        self.assertEqual(problems, [])

    def test_the_points_and_triangles_are_in_3ds_max_s_order(self):
        """A polygon's triangles from its first corner are 3ds Max's, the split of a quad too."""
        for name, (_row, dump) in self.rows.items():
            _params, (data, _issues) = self.built[name]
            want = numpy.asarray(dump["verts"], dtype=numpy.float64)
            self.assertEqual(data.positions.shape, want.shape, name)
            self.assertLessEqual(float(numpy.abs(data.positions - want).max()),
                                 POSITION_TOLERANCE * float(numpy.abs(want).max()), name)
            v = data.loop_vertices.tolist()
            ours = [(v[s], v[s + k], v[s + k + 1]) for s, n in zip(data.loop_starts.tolist(), data.loop_totals.tolist())
                    for k in range(1, n - 1)]
            theirs = [tuple(f["v"]) for f in dump["faces"]]
            self.assertEqual([t[t.index(min(t)):] + t[:t.index(min(t))] for t in ours],
                             [t[t.index(min(t)):] + t[:t.index(min(t))] for t in theirs], name)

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
                o = oracle[node.name]
                self.assertEqual(node.kind, conv.MESH, node.name)
                md = desc.meshes[node.mesh]
                self.assertEqual((len(md.positions), int((md.loop_totals - 2).sum())),
                                 (o["eval_verts"], o["eval_faces"]), node.name)
                m = numpy.asarray(node.world, dtype=numpy.float64)
                world = md.positions.astype(numpy.float64) @ m[:3, :3].T + m[:3, 3]
                numpy.testing.assert_allclose(world.min(axis=0), o["bbox_min"], atol=1e-3, err_msg=node.name)
                numpy.testing.assert_allclose(world.max(axis=0), o["bbox_max"], atol=1e-3, err_msg=node.name)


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

    def test_a_sliced_one_with_no_side_left_has_finite_uvs(self):
        data, _issues = prim.build(_params("ChamferCyl", CYL, fillet=5.0, slice=1, slice_from=1.0, slice_to=2.0))
        self.assertTrue(numpy.isfinite(data.maps[1].uvw).all())

    def test_a_fillet_past_its_limit_is_refused(self):
        for cls, sizes, line in (
                ("ChamferBox", dict(BOX, fillet=4.0), r"^fillet 4 is not built \(past 3ds Max's limit, 3\.995\)$"),
                ("ChamferBox", dict(BOX, height=-8.0, fillet=5.0), r"^fillet 5 .* limit, 3\.995\)$"),
                ("ChamferBox", dict(BOX, length=2.0), r"^fillet 1 .* limit, 0\.995\)$"),
                ("ChamferCyl", dict(CYL, fillet=5.1), r"^fillet 5\.1 .* limit, 5\)$"),
                ("ChamferCyl", dict(CYL, radius=2.0, fillet=2.5), r"^fillet 2\.5 .* limit, 2\)$"),
                ("ChamferCyl", dict(CYL, fillet=-1.0), "^fillet -1 is not built$"),
                ("ChamferBox", dict(BOX, fillet=-1.0), "^fillet -1 is not built$")):
            with self.subTest(cls=cls, sizes=sizes):
                self._refused(line, cls, sizes)

    def test_a_fillet_at_the_limit_of_a_thin_box_is_built(self):
        """Its rounding is that of the size, much larger than the limit."""
        height, fillet = (float(numpy.float32(x)) for x in (0.0102, 0.0001))
        data, _issues = prim.build(_params("ChamferBox", BOX, height=height, fillet=fillet))
        self.assertTrue(numpy.isfinite(data.positions).all())

    def test_a_box_too_thin_for_a_limit_names_its_size(self):
        """Half of 0.01 less 0.005 leaves no fillet, not even 0: what 3ds Max makes of it no fixture shows."""
        for key, size in (("height", 0.008), ("height", -0.008), ("height", float(numpy.float32(0.01))),
                          ("width", 0.004), ("length", 0.01)):
            with self.subTest(key=key, size=size):
                self._refused(r"^%s %g is not built \(too thin for 3ds Max's fillet limit\)$" % (key, size),
                              "ChamferBox", BOX, **{key: size, "fillet": 0.0})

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

    def test_a_height_below_0_has_no_mapping_and_says_so(self):
        """No fixture shows its UVs. The mesh is that of the same height above 0, hanging from the pivot."""
        for cls, sizes in (("ChamferBox", BOX), ("ChamferCyl", CYL)):
            with self.subTest(cls):
                down, issues = prim.build(_params(cls, sizes, height=-sizes["height"]))
                self.assertEqual((down.maps, issues), ({}, [NO_MAPPING]))
                quiet, issues = prim.build(_params(cls, sizes, height=-sizes["height"], mapping=0))
                self.assertEqual((quiet.maps, issues), ({}, []))
                up, issues = prim.build(_params(cls, sizes))
                self.assertEqual((sorted(up.maps), issues), ([1], []))
                numpy.testing.assert_allclose(down.positions, up.positions - [0, 0, sizes["height"]], atol=1e-6)
                self.assertEqual(down.loop_vertices.tolist(), up.loop_vertices.tolist())

    def test_the_slices_no_fixture_shows_are_refused(self):
        turn = 2 * math.pi
        for a, b in ((0.0, 0.0), (1.0, 1.0), (turn, 0.0), (0.0, float(numpy.float32(turn)))):
            self._refused("^a slice of a whole turn is not built$", "ChamferCyl", CYL, slice=1, slice_from=a,
                          slice_to=b)
        self._refused(r"^a slice with a height below 0 is not built \(-10\)$", "ChamferCyl", CYL, height=-10.0,
                      slice=1, slice_from=1.0)

    def test_real_world_size_scales_the_mapping(self):
        """Without Slice no fixture shows it: a ChamferCyl's caps by the diameter, its side by the outline and the
        height without the fillets."""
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
