# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests of the Corona proxies of maxdrop/convert/proxies.py and of the sharp edges their normals make: no Blender. Every
CProxy of corona_proxy against 3ds Max's mesh of it (the sidecar corona_proxy.mesh.jsonl), that scene beside other files,
and modifiers above a proxy.

    python -I -m unittest discover tests
"""
import collections
import glob
import importlib
import io
import json
import os
import shutil
import sys
import tempfile
import types
import unittest
from unittest import mock

_TESTS = "maxdrop_unit_tests"  # tests/unit as a package: its files share their support modules, alone or under discover
if _TESTS not in sys.modules:
    _tests = types.ModuleType(_TESTS)
    _tests.__path__ = [os.path.dirname(os.path.abspath(__file__))]
    sys.modules[_TESTS] = _tests
from maxdrop_unit_tests.cgeo_support import block, cgeo, MESH, mesh, POINTS  # noqa: E402 (after the loader)
from maxdrop_unit_tests.convert_scene_support import (  # noqa: E402
    _described, _PKG, cfb, conv, numpy, reader_scene, ROOT, textures,
)
from maxdrop_unit_tests.proxies_support import (  # noqa: E402
    described, FOLD, folded, lines_of, nodes_of, one_file, preview, proxies, SQUARE, square,
)
from maxdrop_unit_tests.vrmesh_support import vrmesh  # noqa: E402

assets = importlib.import_module(_PKG + ".reader.assets")
pblock = importlib.import_module(_PKG + ".reader.pblock")
units = importlib.import_module(_PKG + ".reader.units")
stackeval = importlib.import_module(_PKG + ".convert.stackeval")
FIXTURES = os.path.join(ROOT, "tests", "fixtures")
ALL = {"FixtureGeo" + k for k in ("Proxy", "Inches", "Millimeters", "Anim", "Pair", "PairInst")}
ONE_MESH = {"FixtureGeo" + k for k in ("Proxy", "Anim", "Pair", "PairInst")}  # forceFileUnits -1
FOLDED = [[0, 2]]  # the sharp edge of folded()


def sidecar():
    with open(os.path.join(FIXTURES, "corona_proxy.mesh.jsonl"), encoding="utf-8") as f:
        return {d["name"]: d for d in map(json.loads, f) if "verts" in d}


def apart(faces):
    """The edges, as sorted vertex pairs, where two of the sidecar's faces have different normals at one end."""
    ends = collections.defaultdict(list)
    for f in faces:
        at = dict(zip(f["v"], f["n"]))
        for k in range(3):
            edge = tuple(sorted((f["v"][k], f["v"][(k + 1) % 3])))
            ends[edge].append(at[edge[0]] + at[edge[1]])
    return sorted(list(e) for e, (a, *rest) in ends.items() if any(abs(x - y) > 1e-5 for b in rest for x, y in zip(a, b)))


@unittest.skipIf(numpy is None, "numpy missing")
class Sidecar(unittest.TestCase):
    """The mesh of a CProxy node is 3ds Max's own, in object space and the scene's units, at each forced unit."""

    @classmethod
    def setUpClass(cls):
        cls.desc = _described(os.path.join(FIXTURES, "corona_proxy.max"))
        cls.nodes, cls.want = nodes_of(cls.desc, "CProxy"), sidecar()

    def test_every_proxy(self):
        self.assertEqual(set(self.nodes), ALL)
        for name, node in self.nodes.items():
            self.assertEqual(node.kind, conv.MESH, name)
            md, want = self.desc.meshes[node.mesh], self.want[name]
            faces = want["faces"]
            self.assertEqual((len(md.positions), md.loop_vertices.reshape(-1, 3).tolist()),
                             (len(want["verts"]), [f["v"] for f in faces]), name)
            numpy.testing.assert_allclose(md.positions / self.desc.meters, want["verts"], atol=1e-3, err_msg=name)
            self.assertEqual((md.material_indices + 1).tolist(), [f["mat"] for f in faces], name)
            layers = dict(md.uv_layers)
            self.assertEqual(sorted(layers), ["UVChannel_3", "UVMap"], name)
            for layer, key in (("UVMap", "uv"), ("UVChannel_3", "uv3")):
                numpy.testing.assert_allclose(layers[layer].reshape(-1, 3, 2), [[c[:2] for c in f[key]] for f in faces],
                                              atol=1e-5, err_msg=name)

    def test_the_sizes_of_the_forced_units(self):
        """docs/FORMAT.md "The .cgeo file": what 3ds Max shows, in the scene's millimeters."""
        for name, want in (("FixtureGeoProxy", (240, 300, 500)), ("FixtureGeoInches", (609.6, 762, 1270)),
                           ("FixtureGeoMillimeters", (24, 30, 50))):
            p = self.desc.meshes[self.nodes[name].mesh].positions
            numpy.testing.assert_allclose((p.max(axis=0) - p.min(axis=0)) * 1000.0, want, rtol=1e-6, err_msg=name)

    def test_the_sharp_edges_are_those_of_the_sources_normals(self):
        want = apart(self.want["FixtureGeoSource"]["faces"])
        self.assertTrue(0 < len(want) < 18)
        for name, node in self.nodes.items():
            md = self.desc.meshes[node.mesh]
            self.assertEqual(md.sharp_edges.tolist(), want, name)
            self.assertFalse(md.sharp_faces.any(), name)

    def test_one_mesh_per_file_and_unit(self):
        meshes = {name: node.mesh for name, node in self.nodes.items()}
        self.assertEqual(len({meshes[n] for n in ONE_MESH}), 1)
        self.assertEqual(len(set(meshes.values())), 3)

    def test_the_lines(self):
        """The file's own line once, not once per unit it is taken in."""
        self.assertEqual([r for _n, r in lines_of(self.desc, "CProxy")],
                         ["proxy: 'corona_proxy.cgeo': its point cloud, what the viewport shows, is not read"])


@unittest.skipIf(numpy is None, "numpy missing")
class Files(unittest.TestCase):
    """corona_proxy.max beside other files."""

    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.folder)
        self.scene = os.path.join(self.folder, "corona_proxy.max")
        shutil.copy(os.path.join(FIXTURES, "corona_proxy.max"), self.scene)

    def write(self, data):
        with open(os.path.join(self.folder, "corona_proxy.cgeo"), "wb") as f:
            f.write(data)

    def placeholders(self, reason):
        desc = _described(self.scene)
        self.assertEqual(dict(desc.placeholders), {"CProxy": 6})
        self.assertEqual({r for _n, r in lines_of(desc, "CProxy")}, {reason})
        return desc

    def sizes(self, desc):
        """The largest coordinate of each distinct proxy mesh, in meters."""
        return {name.replace("FixtureGeo", ""): float(desc.meshes[node.mesh].positions.max())
                for name, node in nodes_of(desc, "CProxy").items() if name not in ONE_MESH or name == "FixtureGeoProxy"}

    def test_a_file_not_found(self):
        desc = self.placeholders("proxy: 'corona_proxy.cgeo' not found")
        self.assertEqual(set(desc.proxies_missing), {"corona_proxy.cgeo"})

    def test_a_damaged_file(self):
        self.write(folded()[:-1])
        self.placeholders("proxy: 'corona_proxy.cgeo' not read: the file ends inside its snapshots")
        self.write(folded(version=b"9"))
        self.placeholders("proxy: 'corona_proxy.cgeo' not read: version 9 is not read (only 8)")

    def test_the_file_states_its_unit(self):
        """10 units: at 0.1 a millimeter 0.1 m, at 0.04 0.25 m; a forced unit is taken instead."""
        for scale, meters in ((b"0.100000001", 0.1), (b"0.0399999991", 0.25)):
            self.write(folded(scale=scale))
            sizes = self.sizes(_described(self.scene))
            self.assertEqual(set(sizes), {"Proxy", "Inches", "Millimeters"})
            for name, want in (("Proxy", meters), ("Inches", 0.254), ("Millimeters", 0.01)):
                self.assertAlmostEqual(sizes[name], want, 6, name)

    def test_every_forced_unit(self):
        self.write(folded())
        want = dict(enumerate((0.254, 3.048, 16093.44, 0.01, 0.1, 10.0, 10000.0)))
        want.update({-1: 0.1, -2: 0.1, 7: 0.1, 8: 0.1, None: 0.1, float("nan"): 0.1})
        real = pblock.ParamBlock2.get
        for forced, meters in want.items():
            def get(params, pid, *args, value=forced):
                return value if pid == proxies.P_FORCED_UNIT else real(params, pid, *args)
            with mock.patch.object(pblock.ParamBlock2, "get", get):
                self.assertAlmostEqual(self.sizes(_described(self.scene))["Proxy"] / meters, 1.0, 5, str(forced))

    def test_the_scenes_own_unit(self):
        """A scene stored in units of 2.5 cm, imported at another length of a unit: the proxy keeps its place in the
        scene's numbers, as every other mesh does."""
        self.write(folded())
        with cfb.CompoundFile(self.scene) as cf:
            desc = conv.describe(reader_scene.Scene.from_file(cf), 0.5, units.SystemUnit("2.5 centimeters", 0.025),
                                 assets=assets.AssetTable.from_file(cf), files=textures.TextureIndex(self.scene))
        self.assertAlmostEqual(self.sizes(desc)["Proxy"], 0.1 / 0.025 * 0.5, 5)

    def test_a_unit_past_single_precision_is_a_placeholder(self):
        self.write(folded(scale=b"1e-300"))
        desc = _described(self.scene)
        kinds = {name: node.kind for name, node in nodes_of(desc, "CProxy").items()}
        self.assertEqual({n for n, kind in kinds.items() if kind == conv.EMPTY}, ONE_MESH)
        self.assertTrue(any(r.startswith("geometry: not built") for _i, r in desc.issues))

    def test_several_snapshots(self):
        moved = [(x + 1, y, z) for x, y, z in SQUARE[0]]
        self.write(cgeo([block(MESH, mesh(v, SQUARE[1], *FOLD)) for v in (SQUARE[0], moved)]))
        desc = _described(self.scene)
        self.assertAlmostEqual(self.sizes(desc)["Proxy"], 0.1, 6)
        self.assertEqual([r for _n, r in lines_of(desc, "CProxy")],
                         ["proxy: 'corona_proxy.cgeo' is animated (2 frames): its first frame is built, its playback "
                          "is not followed"])

    def test_hair_and_points_are_lines(self):
        self.write(cgeo([block(MESH, mesh(*SQUARE, *FOLD, hair=1, tail=b"hair")) + block(POINTS, bytes(8))]))
        desc = _described(self.scene)
        self.assertEqual(len({n.mesh for n in nodes_of(desc, "CProxy").values()}), 3)
        self.assertEqual([r for _n, r in lines_of(desc, "CProxy")], [
            "proxy: 'corona_proxy.cgeo': its point cloud, what the viewport shows, is not read",
            "proxy: 'corona_proxy.cgeo': its hair is not read"])

    def test_the_file_is_read_once(self):
        self.write(folded())
        with mock.patch.object(proxies.cgeo, "read", side_effect=proxies.cgeo.read) as read:
            _described(self.scene)
        self.assertEqual(read.call_count, 1)


@unittest.skipIf(numpy is None, "numpy missing")
class BothClasses(unittest.TestCase):
    """proxies.max: two VRayProxies (one flipped) and a CProxy."""

    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.folder)
        self.scene = os.path.join(self.folder, "proxies.max")
        shutil.copy(os.path.join(FIXTURES, "proxies.max"), self.scene)

    def write(self, name, data):
        with open(os.path.join(self.folder, name), "wb") as f:
            f.write(data)

    def test_one_cap_for_both(self):
        self.write("proxies.vrmesh", vrmesh([square()]))
        self.write("proxies.cgeo", folded())
        for cap, built in ((18, 3), (17, 2)):
            with mock.patch.object(proxies, "MAX_PROXY_CORNERS", cap):
                desc = _described(self.scene)
            meshes = [n for c in ("VRayProxy", "CProxy") for n in nodes_of(desc, c).values() if n.kind == conv.MESH]
            self.assertEqual(len(meshes), built)
            past = [r for c in ("VRayProxy", "CProxy") for _n, r in lines_of(desc, c)]
            self.assertEqual(len(past), 3 - built)
            self.assertTrue(all("proxies have more than 17 face corners with it" in r for r in past), past)

    def test_past_the_cap_a_cgeo_has_no_preview(self):
        """The .vrmesh files' previews stand in, the .cgeo leaves a placeholder and the line it always did."""
        self.write("proxies.vrmesh", vrmesh([square() + preview()]))
        self.write("proxies.cgeo", folded())
        with mock.patch.object(proxies, "MAX_PROXY_CORNERS", 5):
            desc = _described(self.scene)
        self.assertEqual({n.kind for n in nodes_of(desc).values()}, {conv.MESH})
        self.assertEqual({n.kind for n in nodes_of(desc, "CProxy").values()}, {conv.EMPTY})
        self.assertEqual({r for _n, r in lines_of(desc, "CProxy")}, {
            "proxy: 'proxies.cgeo' not built: the scene's proxies have more than 5 face corners with it"})

    def test_a_cgeo_under_each_mode(self):
        """Whole within the budget it shares with the previews (3 corners, 2 of the file's proxies), past it the line it
        always had; whole whatever it takes when all are asked for."""
        self.write("proxies.vrmesh", vrmesh([square() + preview()]))
        self.write("proxies.cgeo", folded())
        for mode, cap, faces, kind in ((proxies.PREVIEWS, 12, 1, conv.MESH), (proxies.PREVIEWS, 11, 1, conv.EMPTY),
                                       (proxies.ALL, 1, 2, conv.MESH)):
            desc = described(self.scene, mode, cap)
            self.assertEqual({len(desc.meshes[n.mesh].loop_starts) for n in nodes_of(desc).values()}, {faces})
            self.assertEqual({n.kind for n in nodes_of(desc, "CProxy").values()}, {kind})
            self.assertEqual({len(desc.meshes[n.mesh].loop_starts) for n in nodes_of(desc, "CProxy").values()
                              if n.mesh is not None}, {2} if kind == conv.MESH else set())
            self.assertEqual({r for _n, r in lines_of(desc, "CProxy")}, set() if kind == conv.MESH else {
                "proxy: 'proxies.cgeo' not built: the scene's proxies have more than 11 face corners with it"})

    def test_the_cap_counts_the_normals(self):
        """A mesh of 6 corners, 4 vertices, 13 map vertices and 6 normals weighs 7: a third of the last two together."""
        normals = [(0.0, 0.0, 1.0)] * 6
        uvw = [(0.0, 0.0, 0.0)] * 13
        self.write("proxies.cgeo", cgeo([block(MESH, mesh(*SQUARE, normals, [(0, 1, 2), (3, 4, 5)],
                                                          maps={1: (uvw, [(0, 1, 2)] * 2)}))]))
        for cap, kind in ((7, conv.MESH), (6, conv.EMPTY)):
            with mock.patch.object(proxies, "MAX_PROXY_CORNERS", cap):
                desc = _described(self.scene)
            self.assertEqual({n.kind for n in nodes_of(desc, "CProxy").values()}, {kind}, cap)
        found = proxies.cgeo.read_stream  # the reader stops at the same weight as the cap does
        with mock.patch.object(proxies, "MAX_PROXY_CORNERS", 6), \
                mock.patch.object(proxies.cgeo, "read_stream", lambda f, size, *_a, **_k: found(f, size)):
            self.assertEqual({n.kind for n in nodes_of(_described(self.scene), "CProxy").values()}, {conv.EMPTY})

    def test_the_normals_share_comes_back_with_the_normals(self):
        """The mesh above weighs 7 while its normals are held and 6 without them: they are until the last proxy of the
        file, in another unit here, has asked."""
        normals = [(0.0, 0.0, 1.0)] * 6
        data = cgeo([block(MESH, mesh(*SQUARE, normals, [(0, 1, 2), (3, 4, 5)],
                                      maps={1: ([(0.0, 0.0, 0.0)] * 13, [(0, 1, 2)] * 2)}))])
        file = proxies.cgeo.read_stream(io.BytesIO(data), len(data))
        lookup = proxies.Lookup(None, None, None, 0.001)
        for k, unit in enumerate((None, 1.0)):
            lookup._proxies[k] = proxies._Proxy(proxies.cgeo, "a.cgeo", "a.cgeo", None, False, False, 1.0, unit, [])
        lookup._waiting[proxies.cgeo, "a.cgeo"] = 2
        with mock.patch.object(proxies.cgeo, "read", return_value=file):
            for stand, spent in ((0, 7), (1, 13)):
                made, _normals, _lines = lookup.mesh(stand)
                self.assertTrue(lookup.room(stand, made))
                self.assertEqual(proxies.MAX_PROXY_CORNERS - lookup._whole.left, spent)

    def test_the_class_names_the_reader_not_the_file(self):
        """Both classes name one file: each is read by its own reader."""
        real = assets.AssetTable.entry

        def entry(table, value):
            found = real(table, value)
            return None if found is None else found._replace(path="one.bin", resolved="")
        for data, right, wrong, reason in (
                (folded(), "CProxy", "VRayProxy",
                 "proxy: 'one.bin' not read: not a .vrmesh file of a layout MaxDrop reads"),
                (vrmesh([square()]), "VRayProxy", "CProxy", "proxy: 'one.bin' not read: not a .cgeo file")):
            self.write("one.bin", data)
            with mock.patch.object(assets.AssetTable, "entry", entry):
                desc = _described(self.scene)
            self.assertEqual({n.kind for n in nodes_of(desc, right).values()}, {conv.MESH})
            self.assertEqual({n.kind for n in nodes_of(desc, wrong).values()}, {conv.EMPTY})
            self.assertEqual({r for _n, r in lines_of(desc, wrong)}, {reason})

    def test_an_alembic_file_is_not_read_by_either(self):
        entry = assets.AssetTable.entry
        self.write("tree.abc", folded())
        with mock.patch.object(assets.AssetTable, "entry",
                               lambda table, value: entry(table, value)._replace(path="tree.abc", resolved="")):
            desc = _described(self.scene)
        for name in ("VRayProxy", "CProxy"):
            self.assertEqual({r for _n, r in lines_of(desc, name)}, {"proxy: 'tree.abc' not read: an Alembic file"})


@unittest.skipIf(numpy is None, "numpy missing")
class Modifiers(unittest.TestCase):
    """The sharp edges of a .cgeo below the modifiers evaluated on it: the Editable Meshes and Polys of other fixtures
    taken for proxies (one_file)."""

    def _nodes(self, fixture):
        """(the description, the nodes taken for proxies)."""
        with one_file(proxies.cgeo):
            desc = _described(os.path.join(FIXTURES, fixture + ".max"))
        nodes = [n for n in desc.nodes if n.class_name in ("Editable Mesh", "Editable Poly")]
        self.assertLessEqual({n.kind for n in nodes}, {conv.MESH})
        return desc, nodes

    def test_they_fit_the_mesh_below_every_evaluator(self):
        """Each class evaluated on a proxy keeps the numbers of its vertices, so the edges name the same ones."""
        seen = set()
        for path in sorted(glob.glob(os.path.join(FIXTURES, "stack_*.max"))) + [os.path.join(FIXTURES, "uvwmap.max")]:
            desc, nodes = self._nodes(os.path.basename(path)[:-4])
            for node in nodes:
                md, label = desc.meshes[node.mesh], "%s %s" % (os.path.basename(path), node.name)
                if any(c.kind == "SUBSURF" for c in node.converted):  # test_below_a_smoother_they_go
                    self.assertNotIn(FOLDED[0], md.sharp_edges.tolist(), label)
                    continue
                self.assertEqual(sorted(map(sorted, md.loop_vertices.reshape(-1, 3).tolist())), [[0, 1, 2], [0, 2, 3]],
                                 label)
                self.assertFalse(md.sharp_faces.any(), label)
                if node.converted:  # a Shell's rim edges are sharp too
                    self.assertIn(FOLDED[0], md.sharp_edges.tolist(), label)
                else:
                    self.assertEqual(md.sharp_edges.tolist(), FOLDED, label)
                seen.update(node.applied)
        self.assertLessEqual({"XForm", "UVW Map", "FFD 2x2x2", "Noise", "Edit Mesh", "Edit Poly"}, seen, seen)

    def test_what_changes_the_groups_or_the_faces_is_refused(self):
        """A Smooth, and an edit but one that changes nothing the import builds (it hides faces, say)."""
        for fixture, name in (("stack_select", "Smooth"), ("stack_emesh", "Edit Mesh"), ("stack_epoly", "Edit Poly")):
            desc, nodes = self._nodes(fixture)
            self.assertTrue(any(name in n.modifiers for n in nodes), name)
            self.assertFalse(any("Smooth" in n.applied for n in nodes), name)
            for node in nodes:
                md = desc.meshes[node.mesh]
                self.assertEqual(md.loop_vertices.tolist(), [0, 1, 2, 0, 2, 3], node.name)
                self.assertEqual(md.sharp_edges.tolist(), FOLDED, node.name)

    def test_a_further_mesh_past_the_cap_is_a_placeholder(self):
        with one_file(proxies.cgeo), mock.patch.object(proxies, "MAX_PROXY_CORNERS", 6 * 3 + 5):
            desc = _described(os.path.join(FIXTURES, "stack_xform.max"))
        self.assertEqual(len(desc.meshes), 3)
        self.assertEqual([r for _i, r in desc.issues], [
            "proxy: 'a.cgeo' not built: the scene's proxies have more than 23 face corners with it"] * len(
                [n for n in desc.nodes if n.kind == conv.EMPTY]))

    def test_below_a_smoother_they_go(self):
        """Its faces are joined (0 to 2 hidden) and the vertices numbered anew."""
        data = mesh(*SQUARE, *FOLD, visible=[3, 6])
        data = cgeo([block(MESH, data)])
        file = proxies.cgeo.read_stream(io.BytesIO(data), len(data))
        carrier = stackeval.of_base(file.data, None)._replace(sharp=numpy.array(FOLDED))
        desc = types.SimpleNamespace(meshes={}, issues=[])
        got = []
        for below in (None, ()):
            ran = types.SimpleNamespace(key=(7, None), carrier=carrier, done=())
            got.append(desc.meshes[conv._described(desc, ran, 0, "n", None, 1.0, below=below)])
        self.assertEqual([md.sharp_edges.tolist() for md in got], [FOLDED, []])
        self.assertEqual([md.loop_totals.tolist() for md in got], [[3, 3], [4]])


@unittest.skipIf(numpy is None, "numpy missing")
class NormalEdges(unittest.TestCase):
    def edges(self, faces, normals, corners=None):
        lv = numpy.array(faces, dtype=numpy.int32).reshape(-1)
        starts = numpy.arange(0, len(lv), 3, dtype=numpy.int32)
        corners = numpy.arange(len(lv)) if corners is None else numpy.array(corners).reshape(-1)
        return conv.normal_edges(lv, starts, numpy.full(len(starts), 3), numpy.array(normals, dtype=numpy.float32),
                                 corners).tolist()

    TWO = [(0, 1, 2), (0, 2, 3)]
    UP, TILTED = (0, 0, 1), (0, .6, .8)

    def test_one_end_is_enough(self):
        self.assertEqual(self.edges(self.TWO, [self.UP] * 6), [])
        for corner in (0, 2, 3, 4):  # of the two faces, at the edge's ends
            normals = [self.UP] * 6
            normals[corner] = self.TILTED
            self.assertEqual(self.edges(self.TWO, normals), [[0, 2]], corner)
        for corner in (1, 5):  # off the edge
            normals = [self.UP] * 6
            normals[corner] = self.TILTED
            self.assertEqual(self.edges(self.TWO, normals), [], corner)

    def test_values_are_compared_not_indices(self):
        near = (0, 0, 0.99999994)
        self.assertEqual(self.edges(self.TWO, [self.UP, near], [0, 0, 0, 1, 1, 1]), [])
        self.assertEqual(self.edges(self.TWO, [self.UP, (0, 0, 0.999)], [0, 0, 0, 1, 1, 1]), [[0, 2]])

    def test_values_that_are_no_numbers_are_sharp(self):
        for bad in (float("nan"), float("inf")):
            self.assertEqual(self.edges(self.TWO, [self.UP, (0, 0, bad)], [0, 0, 0, 1, 1, 1]), [[0, 2]])

    def test_more_than_two_faces_on_an_edge(self):
        faces = self.TWO + [(0, 2, 4)]
        for k in range(3):
            corners = [[1 if f == k else 0] * 3 for f in range(3)]
            self.assertEqual(self.edges(faces, [self.UP, self.TILTED], corners), [[0, 2]], k)

    def test_a_face_that_is_left_out_makes_nothing_sharp(self):
        """The back of a doubled face, whose normals point the other way, and a face that uses a vertex twice."""
        faces = self.TWO + [(2, 1, 0), (0, 2, 2)]
        self.assertEqual(self.edges(faces, [self.UP, (0, 0, -1)], [0] * 6 + [1] * 6), [])
        self.assertEqual(self.edges([(0, 0, 1)], [self.UP], [0, 0, 0]), [])
        self.assertEqual(self.edges([], [self.UP], []), [])

    def test_in_pieces(self):
        geometry = importlib.import_module(_PKG + ".reader.geometry")
        n = 40  # a strip, every second face tilted: each inner edge sharp
        faces = [(k, k + 1, k + 2) if k % 2 else (k + 1, k, k + 2) for k in range(n)]
        corners = [[k % 2] * 3 for k in range(n)]
        whole = self.edges(faces, [self.UP, self.TILTED], corners)
        self.assertEqual(whole, [[k, k + 1] for k in range(1, n)])
        with mock.patch.object(geometry, "CHECK_EVERY", 7):
            self.assertEqual(self.edges(faces, [self.UP, self.TILTED], corners), whole)


if __name__ == "__main__":
    unittest.main()
