# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The polygons a TurboSmooth or MeshSmooth subdivides (convert/polygons.py), without Blender: joined from an Editable
Mesh's triangles across their hidden edges against 3ds Max's own (tests/fixtures/stack_smoothed.eval.jsonl: per node
probed, the mesh the smoother receives, poly, 3ds Max's polygons of it, and eval), on synthetic meshes, and where the
scene asks for them (convert/scene/smoothed.py).

    python -I -m unittest discover tests
"""
import importlib
import os
import sys
import time
import types
import unittest
from unittest import mock

_TESTS = "maxdrop_unit_tests"  # tests/unit as a package: its files share their support modules, alone or under discover
if _TESTS not in sys.modules:
    _tests = types.ModuleType(_TESTS)
    _tests.__path__ = [os.path.dirname(os.path.abspath(__file__))]
    sys.modules[_TESTS] = _tests
from maxdrop_unit_tests.convert_scene_support import _PKG, cfb, conv, geometry, numpy, reader_scene, ROOT  # noqa: E402
from maxdrop_unit_tests.stackeval_support import classids, edit_mesh, EMESH, EMESH_SIDECAR, sidecar  # noqa: E402
from maxdrop_unit_tests.stackeval_support import emesh_nodes, stackeval  # noqa: E402

polygons = importlib.import_module(_PKG + ".convert.polygons")
rules = importlib.import_module(_PKG + ".convert.modifiers")
smoothed = importlib.import_module(_PKG + ".convert.scene.smoothed")
SMOOTHED = os.path.join(ROOT, "tests", "fixtures", "stack_smoothed.max")
SIDECAR = SMOOTHED[:-4] + ".eval.jsonl"
MESH = (classids.SC_GEOMOBJECT, classids.EDITABLE_MESH)
# the smoother right above the mesh or above modifiers MaxDrop evaluates: its polygons are the mesh in Blender
JOINED = ("Visible", "Quads", "QuadsTwo", "Nurms", "NurmsTwo", "Mixed", "Ngon", "Inner", "IDs", "Groups", "Seam",
          "OneSided", "Three", "Triangle", "TriangleOnly", "Box", "Cylinder", "None", "Smooth", "EditMesh",
          "EditMeshPoly", "EditPoly")
ONE_ITERATION = tuple(n for n in JOINED if n not in ("QuadsTwo", "NurmsTwo", "Box", "None"))


def _mesh(faces, positions, hidden=(), groups=None, ids=None, uv=None, uv_faces=None):
    """(reader MeshData, hidden) of triangles; hidden the vertex pairs hidden on every triangle that has them."""
    tri = numpy.asarray(faces, dtype=numpy.int32).reshape(-1, 3)
    pairs = {frozenset(p) for p in hidden}
    flags = numpy.array([frozenset((int(t[k]), int(t[(k + 1) % 3]))) in pairs for t in tri for k in range(3)], dtype=bool)
    maps = {}
    if uv is not None:
        maps[1] = geometry.MapChannel(1, numpy.asarray(uv, dtype=numpy.float32),
                                      numpy.asarray(uv_faces if uv_faces is not None else faces,
                                                    dtype=numpy.int32).reshape(-1))
    n = len(tri)
    data = geometry.MeshData(numpy.asarray(positions, dtype=numpy.float32), tri.reshape(-1),
                             numpy.arange(0, 3 * n, 3, dtype=numpy.int32),
                             numpy.asarray([1] * n if groups is None else groups, dtype=numpy.uint32),
                             numpy.asarray([0] * n if ids is None else ids, dtype=numpy.uint16), maps)
    return data, flags


def _fan(n):
    """_mesh of n triangles around vertex n, the spokes hidden, each triangle with map vertices of its own."""
    turn = 2 * numpy.pi * numpy.arange(n) / n
    k = numpy.arange(n)
    rim = numpy.stack((numpy.cos(turn), numpy.sin(turn), numpy.zeros(n)), axis=1)
    data, hidden = _mesh(numpy.stack((k, (k + 1) % n, numpy.full(n, n)), axis=1), numpy.concatenate((rim, [[0, 0, 0]])),
                         uv=numpy.random.default_rng(1).random((3 * n, 3)), uv_faces=numpy.arange(3 * n))
    hidden[:] = numpy.tile([False, True, True], n)
    return data, hidden


def _area(data):
    """The summed area vector of the faces (twice the area)."""
    total = numpy.zeros(3)
    for face in _faces(data):
        p = data.positions[face].astype(numpy.float64)
        total += numpy.cross(p[1:-1] - p[0], p[2:] - p[0]).sum(axis=0)
    return total


def _faces(data):
    """The faces of reader MeshData data as lists of vertices."""
    return [data.loop_vertices[s:s + t].tolist() for s, t in zip(data.loop_starts, data.loop_totals)]


def _turned(corners):
    """A face's corners from its smallest on (where it starts does not matter)."""
    corners = list(corners)
    k = corners.index(min(corners))
    return tuple(corners[k:] + corners[:k])


def _at(point):
    return tuple(round(float(c), 3) + 0.0 for c in point)


def _grid(n):
    """(faces, positions, diagonals) of n x n quads, each two triangles from its first to its third corner."""
    faces, diagonals = [], []
    for j in range(n):
        for i in range(n):
            a = j * (n + 1) + i
            faces += [[a, a + 1, a + n + 2], [a, a + n + 2, a + n + 1]]
            diagonals.append((a, a + n + 2))
    return faces, [(i, j, 0.1 * ((3 * i + j) % 4)) for j in range(n + 1) for i in range(n + 1)], diagonals


@unittest.skipIf(numpy is None, "numpy missing")
class EdgeVisibility(unittest.TestCase):

    def test_the_reader_keeps_the_hidden_edges(self):
        """Face flags 0x1, 0x2, 0x4: the edges from corner 0, 1, 2; the sidecar's masks are 3ds Max's getEdgeVis."""
        records, compared = sidecar(SIDECAR), 0
        with cfb.CompoundFile(SMOOTHED) as cf:
            sc = reader_scene.Scene.from_file(cf)
            for i in sc.walk():
                node = sc.node(i)
                stack = sc.object_stack(node.object)
                data = geometry.read_mesh(sc, stack.base)
                if not sc.is_a(stack.base, *MESH):
                    self.assertIsNone(data.hidden, node.name)
                    continue
                self.assertEqual(data.hidden.shape, data.loop_vertices.shape, node.name)
                self.assertEqual(stackeval.of_base(data, stackeval.EDITABLE_MESH).hidden.tolist(), data.hidden.tolist())
                if len(stack.modifiers) == 1:  # probed: the base mesh itself
                    want = [not mask >> k & 1 for mask in records[node.name]["probed"]["edges"] for k in range(3)]
                    self.assertEqual(data.hidden.tolist(), want, node.name)
                    compared += 1
        self.assertEqual(compared, 21)

    def test_an_edit_mesh_replays_them(self):
        """stack_emesh: the edges 3ds Max's evaluated meshes show and hide, also where the edit changes them
        (FixtureEMEdges), makes faces or deletes some."""
        records, compared, changed = sidecar(EMESH_SIDECAR), 0, 0
        for name, mods, whole, data in emesh_nodes():
            carrier = stackeval.of_base(data, stackeval.EDITABLE_MESH)
            before = carrier.hidden.tolist()
            for m in mods:
                carrier, _notes = edit_mesh.evaluate(None, m, carrier)
            if not whole:
                continue
            want = [not mask >> k & 1 for mask in records[name]["eval"]["edges"] for k in range(3)]
            self.assertEqual(carrier.hidden.tolist(), want, name)
            compared += 1
            changed += want != before
        self.assertGreaterEqual(compared, 15, EMESH)
        self.assertGreaterEqual(changed, 8)


@unittest.skipIf(numpy is None, "numpy missing")
class Fixture(unittest.TestCase):
    """stack_smoothed against its sidecar."""

    @classmethod
    def setUpClass(cls):
        cls.records = sidecar(SIDECAR)
        cls.desc = conv.read(SMOOTHED)
        cls.nodes = {n.name[len("FixtureSm"):]: n for n in cls.desc.nodes}

    def test_the_polygons_are_3ds_max_s(self):
        """Per node the polygons with their corners (by position), material ID and smoothing groups, and the vertices."""
        for name in JOINED:
            node, want = self.nodes[name], self.records["FixtureSm" + name]["poly"]
            md = self.desc.meshes[node.mesh]
            p = md.positions / self.desc.meters
            self.assertEqual(len(p), len(want["verts"]), name)
            ours = sorted((_turned(_at(p[v]) for v in md.loop_vertices[s:s + t]), int(m) + 1)
                          for s, t, m in zip(md.loop_starts, md.loop_totals, md.material_indices))
            theirs = sorted((_turned(_at(want["verts"][v]) for v in f), m) for f, m in zip(want["faces"], want["mat"]))
            self.assertEqual(ours, theirs, name)

    def test_the_groups_are_united(self):
        records = self.records["FixtureSmGroups"]
        data, hidden = self._base("FixtureSmGroups")
        self.assertEqual(sorted(polygons.join(data, hidden).data.smoothing_groups.tolist()),
                         sorted(records["poly"]["sg"]))
        self.assertEqual(sorted(records["poly"]["sg"]), [3] * 6 + [12] * 3)

    def test_the_mapping_is_3ds_max_s(self):
        """Every corner's map vertex, also over the two seams (extended from the larger triangle). Not the Cylinder's
        caps: their U folds onto a line around the center, and how 3ds Max carries that over eight triangles is only
        approximated (docs/FORMAT.md)."""
        for name in JOINED:
            want = self.records["FixtureSm" + name]["poly"]
            md = self.desc.meshes[self.nodes[name].mesh]
            p = md.positions / self.desc.meters
            theirs = {}
            for f, tf in zip(want["faces"], want["tfaces"]):
                theirs[_turned(_at(want["verts"][v]) for v in f)] = {
                    _at(want["verts"][v]): want["tverts"][t] for v, t in zip(f, tf)}
            (_layer, uv), = md.uv_layers
            for s, t in zip(md.loop_starts, md.loop_totals):
                if name == "Cylinder" and t == 8:
                    continue
                corners = [_at(p[v]) for v in md.loop_vertices[s:s + t]]
                for k, c in enumerate(corners):
                    for ours, wanted in zip(uv[s + k], theirs[_turned(corners)][c]):
                        self.assertAlmostEqual(float(ours), wanted, delta=2e-5, msg="%s %s" % (name, c))

    def test_one_iteration_gives_3ds_max_s_counts(self):
        """Catmull-Clark: a vertex per vertex, edge and polygon, a quad per corner."""
        for name in ONE_ITERATION:
            md = self.desc.meshes[self.nodes[name].mesh]
            edges = {frozenset((int(md.loop_vertices[s + k]), int(md.loop_vertices[s + (k + 1) % t])))
                     for s, t in zip(md.loop_starts, md.loop_totals) for k in range(t)}
            got = len(md.positions) + len(edges) + len(md.loop_starts), 2 * len(md.loop_vertices)
            want = self.records["FixtureSm" + name]["eval"]
            self.assertEqual(got, (len(want["verts"]), len(want["faces"])), name)

    def test_a_mesh_without_a_smoother_stays_triangles(self):
        for name in ("ShellOnly", "SymmetryOnly"):
            md = self.desc.meshes[self.nodes[name].mesh]
            self.assertEqual((len(md.positions), md.loop_totals.tolist()), (16, [3] * 18), name)
        desc = conv.read(SMOOTHED, convert_modifiers=False)
        for node in desc.nodes:
            if node.name not in ("FixtureSmEditMeshPoly",):
                self.assertEqual(set(desc.meshes[node.mesh].loop_totals.tolist()), {3}, node.name)

    def test_what_blender_cannot_do_is_named(self):
        """The ring around a hole stays triangles; a Symmetry that slices through the splits; a Shell on bent quads;
        nothing else (but the bare Shell's rim)."""
        by_index = {n.index: n.name for n in self.desc.nodes}
        self.assertEqual([(by_index[i], text) for i, text in self.desc.issues if by_index[i] != "FixtureSmShellOnly"],
                         [("FixtureSmRing", smoothed.KEPT % 1), ("FixtureSmShell", smoothed.BENT % 8),
                          ("FixtureSmSymmetryCut", smoothed.CUT % 3)])
        self.assertEqual(set(self.desc.meshes[self.nodes["Ring"].mesh].loop_totals.tolist()), {3, 4})

    def _base(self, name):
        with cfb.CompoundFile(SMOOTHED) as cf:
            sc = reader_scene.Scene.from_file(cf)
            for i in sc.walk():
                if sc.node(i).name == name:
                    data = geometry.read_mesh(sc, sc.object_stack(sc.node(i).object).base)
                    return data, data.hidden
        raise AssertionError(name)


@unittest.skipIf(numpy is None, "numpy missing")
class Join(unittest.TestCase):
    """polygons.join on synthetic meshes; each rule as measured on 3ds Max 2020."""

    SQUARE = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)]

    def test_nothing_hidden_is_the_mesh_itself(self):
        faces, positions, _d = _grid(3)
        data, hidden = _mesh(faces, positions)
        joined = polygons.join(data, hidden)
        self.assertIs(joined.data, data)
        self.assertEqual((joined.kept, joined.loose, len(joined.edges), joined.bent), (0, 0, 0, 0))

    def test_a_tie_keeps_the_first_triangle_s_id(self):
        data, hidden = _mesh([[0, 1, 2], [0, 2, 3]], self.SQUARE, [(0, 2)], groups=[1, 6], ids=[4, 9])
        joined = polygons.join(data, hidden)
        self.assertEqual(_faces(joined.data), [[0, 1, 2, 3]])
        self.assertEqual((joined.data.material_ids.tolist(), joined.data.smoothing_groups.tolist()), ([4], [7]))
        self.assertEqual(joined.edges.tolist(), [[2, 0]])

    def test_the_larger_one_keeps_its_id_place_and_corners(self):
        positions = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 3, 0)]
        data, hidden = _mesh([[0, 1, 2], [0, 2, 3]], positions, [(0, 2)], ids=[4, 9])
        joined = polygons.join(data, hidden).data
        self.assertEqual((_faces(joined), joined.material_ids.tolist()), ([[0, 1, 2, 3]], [9]))

    def test_an_edge_hidden_on_one_side_stays(self):
        data, hidden = _mesh([[0, 1, 2], [0, 2, 3]], self.SQUARE, [(0, 2)])
        hidden[3] = False
        self.assertIs(polygons.join(data, hidden).data, data)

    def test_a_seam_extends_the_larger_one_s_mapping(self):
        """The second triangle's own map vertices differ: its far corner gets the first one's mapping, carried on."""
        uv = [(0, 0, 0), (2, 0, 0), (2, 2, 0), (7, 7, 0), (8, 7, 0), (9, 9, 0)]
        data, hidden = _mesh([[0, 1, 2], [0, 2, 3]], self.SQUARE, [(0, 2)], uv=uv, uv_faces=[0, 1, 2, 3, 4, 5])
        joined = polygons.join(data, hidden).data
        numpy.testing.assert_allclose(joined.maps[1].uvw[joined.maps[1].indices],
                                      [(0, 0, 0), (2, 0, 0), (2, 2, 0), (0, 2, 0)], atol=1e-6)

    def test_map_vertices_a_hair_apart_are_no_seam(self):
        uv = [(0, 0, 0), (2, 0, 0), (2, 2, 0), (1e-4, 0, 0), (2, 2.0001, 0), (9, 9, 0)]
        data, hidden = _mesh([[0, 1, 2], [0, 2, 3]], self.SQUARE, [(0, 2)], uv=uv, uv_faces=[0, 1, 2, 3, 4, 5])
        joined = polygons.join(data, hidden).data
        self.assertEqual(joined.maps[1].uvw[joined.maps[1].indices][3].tolist(), [9, 9, 0])

    def test_a_seam_on_a_larger_polygon(self):
        """Three triangles of a fan, the last one's mapping apart: the two joined first carry on to its far corner."""
        positions = [(0, 0, 0), (2, 0, 0), (2, 2, 0), (0, 2, 0), (-1, 1, 0)]
        uv = [(x, y, 0) for x, y, _z in positions] + [(5, 5, 0), (6, 5, 0), (6, 6, 0)]
        data, hidden = _mesh([[0, 1, 2], [0, 2, 3], [0, 3, 4]], positions, [(0, 2), (0, 3)], uv=uv,
                             uv_faces=[0, 1, 2, 0, 2, 3, 5, 6, 7])
        joined = polygons.join(data, hidden).data
        self.assertEqual(_faces(joined), [[0, 1, 2, 3, 4]])
        numpy.testing.assert_allclose(joined.maps[1].uvw[joined.maps[1].indices][4], (-1, 1, 0), atol=1e-6)

    def test_a_vertex_used_twice_goes_with_its_triangle(self):
        data, hidden = _mesh([[0, 1, 2], [0, 2, 2], [0, 2, 3]], self.SQUARE, ids=[1, 2, 3])
        joined = polygons.join(data, hidden).data
        self.assertEqual((_faces(joined), joined.material_ids.tolist()), ([[0, 1, 2], [0, 2, 3]], [1, 3]))

    def test_an_edge_of_three_triangles(self):
        """The third comes loose, with vertices of its own; split False leaves the vertices shared."""
        positions = [(0, -1, 0), (0, 1, 0), (1, 0, 0), (-1, 0, 0), (0, 0, 1)]
        faces = [[0, 1, 3], [1, 0, 2], [0, 1, 4]]
        data, hidden = _mesh(faces, positions, [(0, 1)])
        joined = polygons.join(data, hidden)
        self.assertEqual((joined.kept, joined.loose, len(joined.data.positions)), (0, 1, 7))
        self.assertEqual([len(f) for f in _faces(joined.data)], [4, 3])
        self.assertFalse(set(_faces(joined.data)[0]) & set(_faces(joined.data)[1]))
        shared = polygons.join(data, hidden, split=False)
        self.assertEqual((shared.loose, len(shared.data.positions)), (1, 5))
        self.assertEqual([sorted(f) for f in _faces(shared.data)], [[0, 1, 2, 3], [0, 1, 4]])

    def test_fans_on_one_vertex_come_apart(self):
        """Two open fans and two closed ones (cones tip to tip) on one vertex: a vertex each."""
        data, hidden = _mesh([[0, 1, 2], [0, 3, 4]], [(0, 0, 0), (1, 0, 0), (1, 1, 0), (-1, 0, 0), (-1, -1, 0)])
        self.assertEqual(len(polygons.join(data, hidden).data.positions), 6)
        ring = [(numpy.cos(a), numpy.sin(a)) for a in numpy.arange(5) * 2 * numpy.pi / 5]
        faces = [[0, 1 + k, 1 + (k + 1) % 5] for k in range(5)] + [[0, 6 + (k + 1) % 5, 6 + k] for k in range(5)]
        data, hidden = _mesh(faces, [(0, 0, 0)] + [(x, y, 1) for x, y in ring] + [(x, y, -1) for x, y in ring])
        self.assertEqual(len(polygons.join(data, hidden).data.positions), 12)

    def test_an_inner_vertex_goes_and_an_unused_one_stays(self):
        """A fan around vertex 4, its spokes hidden: one quad; the last spoke joined across goes as a spike."""
        positions = self.SQUARE + [(0.5, 0.5, 0.2), (9, 9, 9)]
        spokes = [(k, 4) for k in range(4)]
        for hidden_spokes in (spokes, spokes[1:]):  # a visible edge that ends in the polygon goes too
            data, hidden = _mesh([[k, (k + 1) % 4, 4] for k in range(4)], positions, hidden_spokes)
            joined = polygons.join(data, hidden)
            self.assertEqual((joined.kept, joined.data.positions.tolist()[-1]), (0, [9, 9, 9]))
            self.assertEqual([_turned(f) for f in _faces(joined.data)], [(0, 1, 2, 3)])
            self.assertEqual(len(joined.data.positions), 5)

    def test_a_polygon_around_a_hole_stays_triangles(self):
        faces, positions, diagonals = _grid(3)
        ring = [(1, 5), (2, 6), (4, 5), (6, 7), (8, 9), (10, 11), (9, 13), (10, 14)]
        data, hidden = _mesh(faces, positions, diagonals + ring, ids=range(18))
        joined = polygons.join(data, hidden)
        self.assertEqual((joined.kept, sorted(map(len, _faces(joined.data)))), (1, [3] * 16 + [4]))
        self.assertEqual(len(joined.data.positions), 16)

    def test_a_closed_mesh_with_every_edge_hidden_stays_triangles(self):
        faces = [[0, 2, 1], [0, 1, 3], [1, 2, 3], [2, 0, 3]]
        data, hidden = _mesh(faces, [(0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1)])
        joined = polygons.join(data, numpy.ones_like(hidden))
        self.assertGreaterEqual(joined.kept, 1)
        self.assertEqual([len(f) for f in _faces(joined.data)], [3] * 4)

    def test_a_large_polygon_with_seams_is_bounded(self):
        """16,000 triangles around one vertex, each with map vertices of its own: the corners walked stop at MAP_WORK
        (half a minute without it) and check() is called by the work."""
        data, hidden = _fan(16000)
        calls = []
        start = time.perf_counter()
        joined = polygons.join(data, hidden, lambda: calls.append(1))
        self.assertLess(time.perf_counter() - start, 20.0)
        self.assertEqual((joined.kept, joined.data.loop_totals.tolist()), (0, [16000]))
        self.assertGreater(joined.seams, 0)
        self.assertGreater(len(calls), polygons.MAP_WORK // polygons.CHECK_STEP)

    def test_an_extrusion_below_an_edit_mesh_gives_its_sides_and_caps(self):
        """3ds Max 2020 hides the splits of an Extrude's sides and caps: a pentagon's is 5 quads and 2 pentagons (32
        vertices after one TurboSmooth iteration)."""
        k = 5
        ring = [(numpy.cos(2 * numpy.pi * i / k), numpy.sin(2 * numpy.pi * i / k)) for i in range(k)]
        sides = [[i, (i + 1) % k, k + (i + 1) % k, k + i] for i in range(k)]
        faces = sides + [list(range(k))[::-1], list(range(k, 2 * k))]
        totals = numpy.array([len(f) for f in faces])
        data = geometry.MeshData(numpy.array([(x, y, z) for z in (0, 1) for x, y in ring], dtype=numpy.float32),
                                 numpy.array(sum(faces, []), dtype=numpy.int32),
                                 (numpy.cumsum(totals) - totals).astype(numpy.int32), numpy.ones(7, dtype=numpy.uint32),
                                 numpy.zeros(7, dtype=numpy.uint16), {})
        cut, count = edit_mesh._extrusion(numpy, data)
        joined = polygons.join(cut, cut.hidden)
        self.assertEqual((count, joined.kept, sorted(_turned(f) for f in _faces(joined.data))),
                         (10, 0, sorted(_turned(f) for f in faces)))

    def test_random_triangles_give_faces_blender_holds(self):
        """Whatever the triangles: no face with a vertex twice, every index in range, the summed area vector kept."""
        rng = numpy.random.default_rng(9)
        for turn in range(300):
            nv, nf = int(rng.integers(3, 12)), int(rng.integers(1, 24))
            tri = rng.integers(0, nv, (nf, 3))
            data, _h = _mesh(tri, rng.random((nv, 3)), uv=rng.random((7, 2)) @ numpy.eye(2, 3),
                             uv_faces=rng.integers(0, 7, (nf, 3)))
            joined = polygons.join(data, rng.random(3 * nf) < 0.7, split=bool(turn % 2)).data
            for face in _faces(joined):
                self.assertTrue(len(face) >= 3 and len(set(face)) == len(face), (turn, face))
            self.assertTrue((joined.loop_vertices < len(joined.positions)).all(), turn)
            self.assertTrue((joined.maps[1].indices < len(joined.maps[1].uvw)).all(), turn)
            self.assertTrue(numpy.allclose(_area(joined), _area(data), atol=1e-5), turn)

    def test_two_triangles_back_to_back_stay_two(self):
        data, _h = _mesh([[0, 1, 2], [0, 2, 1]], self.SQUARE[:3])
        for flags in (numpy.ones(6, dtype=bool), numpy.array([1, 0, 0, 0, 0, 1], dtype=bool)):
            joined = polygons.join(data, flags)
            self.assertEqual((joined.kept, [len(f) for f in _faces(joined.data)]), (0, [3, 3]))

    def test_a_larger_face_goes_in_and_comes_out_whole(self):
        """A cap an Edit Mesh on an extrusion passes on whole, beside a quad cut in two."""
        positions = [(0, 0, 0), (2, 0, 0), (2, 2, 0), (1, 1, 0), (0, 2, 0), (2, 0, 3), (0, 0, 3)]
        data = geometry.MeshData(numpy.asarray(positions, dtype=numpy.float32),
                                 numpy.array([1, 0, 6, 6, 5, 1, 0, 1, 2, 3, 4], dtype=numpy.int32),
                                 numpy.array([0, 3, 6], dtype=numpy.int32), numpy.array([1, 1, 2], dtype=numpy.uint32),
                                 numpy.array([0, 0, 5], dtype=numpy.uint16), {})
        hidden = numpy.array([0, 0, 1, 0, 0, 1] + [0] * 5, dtype=bool)
        hidden[2], hidden[5] = True, True  # 6 -> 1 of the first, 1 -> 6 of the second
        joined = polygons.join(data, hidden).data
        self.assertEqual(sorted(map(_turned, _faces(joined))), [(0, 1, 2, 3, 4), (0, 6, 5, 1)])
        self.assertEqual(sorted(zip(map(len, _faces(joined)), joined.material_ids.tolist())), [(4, 0), (5, 5)])

    def test_an_empty_mesh(self):
        data, hidden = _mesh([], numpy.zeros((2, 3)))
        self.assertIs(polygons.join(data, hidden).data, data)

    def test_check_is_called_and_what_it_raises_passes(self):
        class Stop(Exception):
            pass

        def stop():
            raise Stop

        faces, positions, diagonals = _grid(3)
        data, hidden = _mesh(faces, positions, diagonals)
        with self.assertRaises(Stop):
            polygons.join(data, hidden, stop)


@unittest.skipIf(numpy is None, "numpy missing")
class Smoothed(unittest.TestCase):
    """Where the scene joins (convert/scene/smoothed.py)."""

    @staticmethod
    def modifier(kind, **settings):
        return rules.ModifierDescription(1, kind, "", "", True, tuple(settings.items()), None, None)

    def mirror(self, bisect=True):
        return self.modifier(rules.MIRROR, use_axis=(True, False, False), use_bisect_axis=(bisect, False, False))

    def test_only_below_a_smoother(self):
        smoother, shell = self.modifier(rules.SUBSURF), self.modifier(rules.SOLIDIFY)
        self.assertIsNone(smoothed._below((shell,)))
        self.assertEqual(smoothed._below((smoother, shell)), ())
        self.assertEqual(smoothed._below((shell, smoother, smoother)), (shell,))
        hidden = numpy.zeros(3, dtype=bool)
        self.assertIsNone(smoothed._polygons_part(hidden, None))
        self.assertIsNone(smoothed._polygons_part(None, ()))
        self.assertNotEqual(smoothed._polygons_part(hidden, ()), smoothed._polygons_part(hidden, (shell,)))
        mirror = self.mirror(bisect=False)  # no slice: no matrix in the part
        self.assertNotEqual(smoothed._polygons_part(hidden, (mirror,)), smoothed._polygons_part(hidden, (shell,)))

    def test_parts_that_meet_in_a_point_below_a_shell_are_named(self):
        """3ds Max 2020: two triangles on one vertex, a Shell and a TurboSmooth above, 55 vertices and 80 triangles."""
        data, hidden = _mesh([[0, 1, 2], [0, 3, 4]], [(0, 0, 0), (1, 0, 0), (1, 1, 0), (-1, 0, 0), (-1, -1, 0)])
        for below, points, issues in (((), 6, []), ((self.modifier(rules.SOLIDIFY),), 5, [smoothed.LOOSE % (0, 1)])):
            made, got = smoothed._smoothed(data, hidden, below, None, 1.0)
            self.assertEqual((len(made.positions), got), (points, issues))

    def test_map_seams_past_the_limit_are_named(self):
        data, hidden = _fan(20)
        with mock.patch.object(polygons, "MAP_WORK", 200):
            made, issues = smoothed._smoothed(data, hidden, (), None, 1.0)
        self.assertEqual((made.loop_totals.tolist(), len(issues)), ([20], 1))
        self.assertIn("do not go on over the map seam at", issues[0])
        self.assertEqual(smoothed._smoothed(data, hidden, (), None, 1.0)[1], [])

    def test_a_smoothed_and_a_plain_node_of_one_base_have_their_own_meshes(self):
        """Also where the smoother leaves the shading alone (shading None): the key tells them apart."""
        data, hidden = _mesh([[0, 1, 2], [0, 2, 3]], Join.SQUARE, [(0, 2)])
        carrier = types.SimpleNamespace(data=data, hidden=hidden, sharp=None)
        ran = types.SimpleNamespace(key=(7, None), carrier=carrier, done=())
        desc = types.SimpleNamespace(meshes={}, issues=[])
        keys = [conv._described(desc, ran, i, "n", None, 1.0, below=below) for i, below in enumerate((None, (), None, ()))]
        self.assertEqual([desc.meshes[k].loop_totals.tolist() for k in keys[:2]], [[3, 3], [4]])
        self.assertEqual((keys[2:], [desc.meshes[k].users for k in keys[:2]]), (keys[:2], [[0, 2], [1, 3]]))

    def test_the_cuts_of_a_symmetry_are_counted(self):
        """The three splits a plane at x = 1.5 runs through; none at a grid line, none without the slice."""
        faces, positions, diagonals = _grid(3)
        for x, bisect, count in ((1.5, True, 3), (1.0, True, 0), (1.5, False, 0)):
            data, hidden = _mesh(faces, [(p[0] - x, p[1], p[2]) for p in positions], diagonals)
            _data, issues = smoothed._smoothed(data, hidden, (self.mirror(bisect),), None, 1.0)
            self.assertEqual(issues, [smoothed.CUT % count] if count else [], (x, bisect))

    def test_bent_faces_below_a_shell_are_named(self):
        """Not flat ones, and not below a Symmetry or the smoother alone."""
        shell = self.modifier(rules.SOLIDIFY)
        for lift, below, count in ((0.5, (shell,), 1), (0.0, (shell,), 0), (0.5, (), 0), (0.5, (self.mirror(),), 0)):
            data, hidden = _mesh([[0, 1, 2], [0, 2, 3]], [(1, 1, 0), (2, 1, 0), (2, 2, 0), (1, 2, lift)], [(0, 2)])
            _data, issues = smoothed._smoothed(data, hidden, below, None, 1.0)
            self.assertEqual(issues, [smoothed.BENT % count] if count else [], (lift, below))

    def test_loose_triangles_below_a_shell_are_named(self):
        positions = [(0, -1, 0), (0, 1, 0), (1, 0, 0), (-1, 0, 0), (0, 0, 1)]
        data, hidden = _mesh([[0, 1, 3], [1, 0, 2], [0, 1, 4]], positions, [(0, 1)])
        made, issues = smoothed._smoothed(data, hidden, (self.modifier(rules.SOLIDIFY),), None, 1.0)
        self.assertEqual((len(made.positions), issues), (5, [smoothed.LOOSE % (1, 2)]))
        made, issues = smoothed._smoothed(data, hidden, (), None, 1.0)
        self.assertEqual((len(made.positions), issues), (7, []))


if __name__ == "__main__":
    unittest.main()
