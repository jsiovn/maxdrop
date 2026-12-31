# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The polygons a TurboSmooth subdivides on a primitive or an extrusion (convert/polygons.py inside(), the builders'
regions), without Blender: tests/fixtures/stack_smoothed_caps.eval.jsonl has per node the mesh the smoother receives
(probed), 3ds Max's polygons of it (poly) and the smoothed mesh (eval), chamfers.eval.jsonl the same of a ChamferBox and
a sliced ChamferCyl; synthetic meshes for inside() and the faces a polygon Blender cannot hold is left as.

    python -I -m unittest discover tests
"""
import importlib
import os
import sys
import time
import types
import unittest

_TESTS = "maxdrop_unit_tests"  # tests/unit as a package: its files share their support modules, alone or under discover
if _TESTS not in sys.modules:
    _tests = types.ModuleType(_TESTS)
    _tests.__path__ = [os.path.dirname(os.path.abspath(__file__))]
    sys.modules[_TESTS] = _tests
from maxdrop_unit_tests.convert_scene_support import _PKG, conv, geometry, numpy, ROOT  # noqa: E402
from maxdrop_unit_tests.stackeval_support import sidecar  # noqa: E402

polygons = importlib.import_module(_PKG + ".convert.polygons")
smoothed = importlib.import_module(_PKG + ".convert.scene.smoothed")
CAPS = os.path.join(ROOT, "tests", "fixtures", "stack_smoothed_caps.max")
CHAMFERS = os.path.join(ROOT, "tests", "fixtures", "chamfers.max")
PREFIX = "FixtureCap"
# the holed caps join into a polygon that visits vertices twice (3ds Max keeps it, Blender cannot): their faces stay
HOLED = ("ExtHole", "ExtGridHole")
# polygons whose corners' UVs are not 3ds Max's: a joined fan's map seam is carried over its triangles only
# approximately (docs/FORMAT.md "The polygons a smoother subdivides"); SphereHemi's base row is no join (no edge of a
# Sphere is hidden): Convert to Editable Poly gives it other map vertices than the TriMesh (test_primitives checks
# those)
UV_APPROXIMATED = {"Cylinder": 2, "CylinderDown": 2, "Cone": 2, "ConeTip": 2, "TubeSlice": 2, "TubeSliceTwo": 2,
                   "TubeSliceDown": 2, "TorusSlice": 2, "SphereHemi": 8}
# what MaxDrop's polygons left unjoined before (maxdrop-8gz.10): the nodes whose counts the regions change
JOINED = ("Cylinder", "CylinderDown", "CylinderSlice", "CylinderSliceTwo", "Cone", "ConeTip", "ConeSlice", "TubeSlice",
          "TubeSliceTwo", "TorusSlice", "CylinderSliceDown", "ConeSliceDown", "TubeSliceDown", "CylinderReal",
          "CylinderFlat", "ExtGrid", "ExtCircle", "ExtGridDown", "ExtGridIslands")
POSITION_TOLERANCE = 1e-3  # file units: the sidecar prints 7 digits, MaxDrop holds single precision


def _matched(ours, theirs):
    """Per vertex of ours (V, 3) the index of a vertex of theirs at its place, -1 for none (of vertices at one place,
    the first: compare their places, theirs[index], not the indices)."""
    theirs = numpy.asarray(theirs, dtype=numpy.float64)
    out = numpy.full(len(ours), -1, dtype=numpy.int64)
    for k, p in enumerate(numpy.asarray(ours, dtype=numpy.float64)):
        d = numpy.abs(theirs - p).max(axis=1)
        if len(d) and d.min() <= POSITION_TOLERANCE:
            out[k] = int(d.argmin())
    return out


def _turned(corners):
    corners = list(corners)
    k = corners.index(min(corners))
    return tuple(corners[k:] + corners[:k])


def _edges(md):
    return {frozenset((int(md.loop_vertices[s + k]), int(md.loop_vertices[s + (k + 1) % t])))
            for s, t in zip(md.loop_starts, md.loop_totals) for k in range(t)}


class _Compared:
    """The smoothed nodes of a fixture against its sidecar."""
    SCENE, PREFIX, COUNT = None, "", (0, 0)  # COUNT: the nodes compared, all of the scene's
    UV_APPROXIMATED = {}
    HOLED = ()

    @classmethod
    def setUpClass(cls):
        cls.records = sidecar(cls.SCENE[:-4] + ".eval.jsonl")
        cls.desc = conv.read(cls.SCENE)
        cls.nodes = {n.name[len(cls.PREFIX):]: n for n in cls.desc.nodes if n.name in cls.records}

    def _places(self, name):
        """(mesh description, 3ds Max's polygons, per vertex of the description the place of 3ds Max's vertex there:
        a tuple of the sidecar's coordinates)."""
        md = self.desc.meshes[self.nodes[name].mesh]
        want = self.records[self.PREFIX + name]["poly"]
        match = _matched(md.positions / self.desc.meters, want["verts"])
        return md, want, [tuple(want["verts"][k]) if k >= 0 else None for k in match.tolist()]

    def test_every_node_is_compared(self):
        self.assertEqual(sorted(self.nodes), sorted(n[len(self.PREFIX):] for n in self.records))
        self.assertEqual((len(self.nodes), len(self.desc.nodes)), self.COUNT)

    def test_the_polygons_are_3ds_max_s(self):
        """Per node the polygons by their corners and material IDs, and the vertices (a center inside a joined fan,
        a grid point inside a joined cap: gone)."""
        for name in self.nodes:
            if name in self.HOLED:
                continue
            md, want, place = self._places(name)
            self.assertEqual(len(md.positions), len(want["verts"]), name)
            self.assertEqual(set(place), {tuple(v) for v in want["verts"]}, name)
            ours = sorted((_turned(place[v] for v in md.loop_vertices[s:s + t]), int(m) + 1)
                          for s, t, m in zip(md.loop_starts, md.loop_totals, md.material_indices))
            theirs = sorted((_turned(tuple(want["verts"][v]) for v in f), m)
                            for f, m in zip(want["faces"], want["mat"]))
            self.assertEqual(ours, theirs, name)

    def test_one_iteration_gives_3ds_max_s_counts(self):
        """Catmull-Clark: a vertex per vertex, edge and polygon, a quad per corner; the holed caps' faces are not
        3ds Max's polygons (their line, below)."""
        for name in self.nodes:
            md = self.desc.meshes[self.nodes[name].mesh]
            got = len(md.positions) + len(_edges(md)) + len(md.loop_starts), 2 * len(md.loop_vertices)
            want = self.records[self.PREFIX + name]["eval"]
            if name in self.HOLED:
                self.assertNotEqual(got, (len(want["verts"]), len(want["faces"])), name)
            else:
                self.assertEqual(got, (len(want["verts"]), len(want["faces"])), name)

    def test_the_mapping_is_3ds_max_s(self):
        """Every corner's map vertex, but the polygons UV_APPROXIMATED counts."""
        for name in self.nodes:
            if name in self.HOLED:
                continue
            md, want, place = self._places(name)
            theirs = {}
            for f, tf in zip(want["faces"], want["tfaces"]):
                theirs[_turned(tuple(want["verts"][v]) for v in f)] = {tuple(want["verts"][v]): want["tverts"][t][:2]
                                                                       for v, t in zip(f, tf)}
            (_layer, uv), = md.uv_layers
            wrong = 0
            for s, t in zip(md.loop_starts, md.loop_totals):
                corners = [place[v] for v in md.loop_vertices[s:s + t]]
                mine = theirs[_turned(corners)]
                wrong += any(abs(float(uv[s + k][j]) - mine[c][j]) > 2e-5 for k, c in enumerate(corners)
                             for j in range(2))
            self.assertEqual(wrong, self.UV_APPROXIMATED.get(name, 0), name)


@unittest.skipIf(numpy is None, "numpy missing")
class Chamfers(_Compared, unittest.TestCase):
    """FixtureCBoxTurbo and FixtureCCylTurbo (a Slice)."""
    SCENE, PREFIX, COUNT = CHAMFERS, "Fixture", (2, 21)


@unittest.skipIf(numpy is None, "numpy missing")
class Fixture(_Compared, unittest.TestCase):
    """stack_smoothed_caps."""
    SCENE, PREFIX, COUNT = CAPS, PREFIX, (38, 38)
    UV_APPROXIMATED, HOLED = UV_APPROXIMATED, HOLED

    def test_the_holed_caps_keep_their_faces_and_are_named(self):
        """Their faces as without a smoother (the morph cap's triangles, the grid cap's cells and band); the line
        names the two caps of each; no other node has a line."""
        bare = conv.read(CAPS, convert_modifiers=False)
        bare_nodes = {n.name[len(PREFIX):]: n for n in bare.nodes}
        for name in HOLED:
            md = self.desc.meshes[self.nodes[name].mesh]
            before = bare.meshes[bare_nodes[name].mesh]
            self.assertEqual(sorted(md.loop_totals.tolist()), sorted(before.loop_totals.tolist()), name)
        by_index = {n.index: n.name[len(PREFIX):] for n in self.desc.nodes}
        self.assertEqual(sorted((by_index[i], text) for i, text in self.desc.issues),
                         [(name, smoothed.KEPT % 2) for name in sorted(HOLED)])

    def test_without_a_smoother_nothing_is_joined(self):
        """The same bases with the TurboSmooth not converted: MaxDrop's own polygons, more of them than 3ds Max's
        where a fan, a cut plane or a cap's inside joins; the others the same."""
        bare = conv.read(CAPS, convert_modifiers=False)
        for node in bare.nodes:
            name = node.name[len(PREFIX):]
            faces, theirs = len(bare.meshes[node.mesh].loop_starts), len(self.records[node.name]["poly"]["faces"])
            if name in JOINED:
                self.assertGreater(faces, theirs, name)
            elif name not in HOLED:
                self.assertEqual(faces, theirs, name)


@unittest.skipIf(numpy is None, "numpy missing")
class Inside(unittest.TestCase):
    """polygons.inside: the edges between two faces of one region hidden, on both sides."""

    @staticmethod
    def _data(faces):
        corners = [v for f in faces for v in f]
        totals = numpy.array([len(f) for f in faces], dtype=numpy.int64)
        positions = numpy.zeros((max(corners) + 1, 3), dtype=numpy.float32)
        return geometry.MeshData(positions, numpy.array(corners, dtype=numpy.int32),
                                 (numpy.cumsum(totals) - totals).astype(numpy.int32),
                                 numpy.ones(len(faces), dtype=numpy.uint32),
                                 numpy.zeros(len(faces), dtype=numpy.uint16), {})

    def test_no_region_hides_nothing(self):
        self.assertIsNone(polygons.inside(self._data([[0, 1, 2], [0, 2, 3]]), [-1, -1]))

    def test_one_face_alone_hides_nothing(self):
        self.assertIsNone(polygons.inside(self._data([[0, 1, 2], [0, 2, 3]]), [0, -1]))

    def test_an_edge_inside_a_region_is_hidden_on_both_sides(self):
        # a fan of three triangles around 0 (region 0) beside a quad (no region) on the rim 2-3
        data = self._data([[0, 1, 2], [0, 2, 3], [0, 3, 4], [3, 2, 5, 6]])
        hidden = polygons.inside(data, [0, 0, 0, -1])
        self.assertEqual(hidden.tolist(), [False, False, True, True, False, True, True, False, False] + [False] * 4)

    def test_two_regions_on_one_edge_hide_nothing(self):
        self.assertIsNone(polygons.inside(self._data([[0, 1, 2], [0, 2, 3]]), [0, 1]))


@unittest.skipIf(numpy is None, "numpy missing")
class Kept(unittest.TestCase):
    """A polygon Blender cannot hold is left as the faces it was made of."""

    def test_a_ring_of_quads_around_a_hole_stays_quads(self):
        """Eight quads of a 3 x 3 grid around its middle cell, every edge between them hidden: one polygon around
        the hole, kept; its quads come back."""
        n = 3
        positions = numpy.array([(i, j, 0) for j in range(n + 1) for i in range(n + 1)], dtype=numpy.float32)
        faces = [[j * 4 + i, j * 4 + i + 1, j * 4 + i + 5, j * 4 + i + 4] for j in range(n) for i in range(n)
                 if (i, j) != (1, 1)]
        data = Inside._data(faces)
        data = geometry.MeshData(positions, data.loop_vertices, data.loop_starts, data.smoothing_groups,
                                 data.material_ids, {})
        joined = polygons.join(data, polygons.inside(data, [0] * len(faces)))
        self.assertEqual(joined.kept, 1)
        self.assertEqual(sorted(_turned(f) for f in (joined.data.loop_vertices[s:s + 4].tolist()
                                                      for s in joined.data.loop_starts)),
                         sorted(_turned(f) for f in faces))
        self.assertEqual(joined.data.loop_totals.tolist(), [4] * 8)

    def test_a_face_partly_in_a_kept_polygon_comes_back_as_its_triangles(self):
        """The ring again with its first cell a quad that meets vertex 1 twice (a degenerate corner, as a radius of
        0 makes): its fan's first triangle goes (it meets a vertex twice), the other two are in the ring, so they come
        back one by one; the other cells come back whole."""
        n = 3
        positions = numpy.array([(i, j, 0) for j in range(n + 1) for i in range(n + 1)], dtype=numpy.float32)
        faces = [[j * 4 + i, j * 4 + i + 1, j * 4 + i + 5, j * 4 + i + 4] for j in range(n) for i in range(n)
                 if (i, j) != (1, 1)]
        faces[0] = [0, 1, 1, 5, 4]
        data = Inside._data(faces)
        data = geometry.MeshData(positions, data.loop_vertices, data.loop_starts, data.smoothing_groups,
                                 data.material_ids, {})
        joined = polygons.join(data, polygons.inside(data, [0] * len(faces)))
        self.assertEqual(joined.kept, 1)
        self.assertEqual(sorted(joined.data.loop_totals.tolist()), [3, 3] + [4] * 7)

    def test_a_large_cap_joins_within_two_seconds(self):
        """A cap of 120 x 120 cells (more than a grid cap's 50 divisions make), every inner edge hidden: one polygon,
        the points inside gone; check() called on the way."""
        n = 120
        i, j = numpy.meshgrid(numpy.arange(n), numpy.arange(n))
        a = (j * (n + 1) + i).reshape(-1)
        faces = numpy.stack((a, a + 1, a + n + 2, a + n + 1), axis=1)
        xy = numpy.array([(x, y, 0.0) for y in range(n + 1) for x in range(n + 1)], dtype=numpy.float32)
        data = geometry.MeshData(xy, faces.reshape(-1).astype(numpy.int32),
                                 numpy.arange(0, 4 * len(faces), 4, dtype=numpy.int32),
                                 numpy.ones(len(faces), dtype=numpy.uint32),
                                 numpy.zeros(len(faces), dtype=numpy.uint16), {})
        calls = []
        start = time.perf_counter()
        joined = polygons.join(data, polygons.inside(data, numpy.zeros(len(faces), dtype=numpy.int64)),
                               lambda: calls.append(1))
        self.assertLess(time.perf_counter() - start, 2.0)
        self.assertEqual((joined.kept, joined.data.loop_totals.tolist(), len(joined.data.positions)),
                         (0, [4 * n], 4 * n))
        self.assertGreater(len(calls), 3)


if __name__ == "__main__":
    unittest.main()
