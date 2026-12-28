# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests of maxdrop/convert/proxies.py through the scene description: no Blender. Every VRayProxy of the fixtures
whose file is there against 3ds Max's mesh of it (the sidecars tests/fixtures/*.mesh.jsonl); the files that leave a
placeholder; what the report says of them. The Corona proxies: test_proxies_corona.py.

    python -I -m unittest discover tests
"""
import collections
import importlib
import json
import os
import shutil
import sys
import tempfile
import types
import unittest
import weakref
from unittest import mock

_TESTS = "maxdrop_unit_tests"  # tests/unit as a package: its files share their support modules, alone or under discover
if _TESTS not in sys.modules:
    _tests = types.ModuleType(_TESTS)
    _tests.__path__ = [os.path.dirname(os.path.abspath(__file__))]
    sys.modules[_TESTS] = _tests
from maxdrop_unit_tests.convert_scene_support import (  # noqa: E402
    _described, _PKG, cfb, conv, numpy, reader_scene, ROOT, textures,
)
from maxdrop_unit_tests.proxies_support import (  # noqa: E402
    described, lines_of, nodes_of, one_file, preview, proxies, SQUARE, square,
)
from maxdrop_unit_tests.vrmesh_support import (  # noqa: E402
    channel, GEOMETRY, grid, mesh_channels, PREVIEW, preview_channels, voxel, vrmesh, words,
)

options = importlib.import_module(_PKG + ".options")
report = importlib.import_module(_PKG + ".convert.report")
scene_stack = importlib.import_module(_PKG + ".convert.scene.stack")
walk = importlib.import_module(_PKG + ".convert.scene.walk")
assets = importlib.import_module(_PKG + ".reader.assets")
FIXTURES = os.path.join(ROOT, "tests", "fixtures")
OWN_PLAYBACK = "FixtureVoxFramesAnim"  # shows a later frame in 3ds Max: anim_type, anim_offset, anim_speed
NO_FILE = {"FixtureVoxMissing", "FixtureVoxAlembic"}


@unittest.skipIf(numpy is None, "numpy missing")
class Sidecars(unittest.TestCase):
    """The mesh of a proxy node is 3ds Max's own, in object space and file units: flip and scale are in the sidecar."""

    def _same(self, md, want, meters, label):
        faces = want["faces"]
        corners = md.loop_vertices.reshape(-1, 3)
        self.assertEqual((len(md.positions), corners.tolist()), (len(want["verts"]), [f["v"] for f in faces]), label)
        numpy.testing.assert_allclose(md.positions / meters, want["verts"], atol=1e-3, err_msg=label)
        self.assertEqual((md.material_indices + 1).tolist(), [f["mat"] for f in faces], label)
        self.assertEqual(md.sharp_faces.tolist(), [f["sg"] == 0 for f in faces], label)
        layers = dict(md.uv_layers)
        for name, key in (("UVMap", "uv"), ("UVChannel_3", "uv3")):
            self.assertEqual(name in layers, faces[0].get(key) is not None, label)
            if name in layers:
                numpy.testing.assert_allclose(layers[name].reshape(-1, 3, 2), [[c[:2] for c in f[key]] for f in faces],
                                              atol=1e-5, err_msg=label)

    def test_every_proxy_with_a_file(self):
        seen = set()
        for fixture in ("proxies", "proxy_voxels", "proxy_layouts"):
            desc = _described(os.path.join(FIXTURES, fixture + ".max"))
            with open(os.path.join(FIXTURES, fixture + ".mesh.jsonl"), encoding="utf-8") as f:
                want = {d["name"]: d for d in map(json.loads, f) if "verts" in d and not d.get("frame")}
            for name, node in nodes_of(desc).items():
                if name in NO_FILE:
                    self.assertEqual((node.kind, node.mesh), (conv.EMPTY, None), name)
                    continue
                self.assertEqual(node.kind, conv.MESH, name)
                if name != OWN_PLAYBACK:
                    self._same(desc.meshes[node.mesh], want[name], desc.meters, name)
                seen.add(name)
        self.assertEqual(len(seen), 12)


@unittest.skipIf(numpy is None, "numpy missing")
class Files(unittest.TestCase):
    """proxies.max (FixtureProxy, and FixtureProxyFlip: flip_axis, scale 2.5) beside other files."""

    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.folder)
        self.scene = os.path.join(self.folder, "proxies.max")
        shutil.copy(os.path.join(FIXTURES, "proxies.max"), self.scene)

    def write(self, data):
        with open(os.path.join(self.folder, "proxies.vrmesh"), "wb") as f:
            f.write(data)

    def placeholders(self, reason):
        desc = _described(self.scene)
        self.assertEqual(dict(desc.placeholders), {"VRayProxy": 2, "CProxy": 1})
        self.assertEqual({n.kind for n in nodes_of(desc).values()}, {conv.EMPTY})
        lines = [r for _n, r in lines_of(desc)]
        self.assertTrue(lines)
        self.assertEqual(set(lines), {reason})
        return desc

    def test_flip_then_scale(self):
        self.write(vrmesh([square()]))
        desc = _described(self.scene)
        plain, flipped = (desc.meshes[nodes_of(desc)[n].mesh] for n in ("FixtureProxy", "FixtureProxyFlip"))
        numpy.testing.assert_allclose(plain.positions / desc.meters, SQUARE[0], rtol=1e-6)
        numpy.testing.assert_allclose(flipped.positions / desc.meters,
                                      [(2.5 * x, -2.5 * z, 2.5 * y) for x, y, z in SQUARE[0]], rtol=1e-6)
        self.assertEqual(lines_of(desc), [])

    def test_a_file_not_found(self):
        desc = self.placeholders("proxy: 'proxies.vrmesh' not found")
        self.assertEqual(set(desc.proxies_missing), {"proxies.vrmesh", "proxies.cgeo"})  # the scene's CProxy too
        rep = report.gather(desc)
        lines = rep.text().split("\n")
        k = lines.index("  Proxy files not found: 2")  # each file once
        self.assertEqual(sorted(lines[k + 1:k + 3]), ["    proxies.cgeo", "    proxies.vrmesh"])
        others = len(desc.issues) - len(desc.proxies_missing)
        self.assertEqual(rep.left_out, 3 + sum(rep.modifiers.values()) + others)  # once, as its placeholder

    def test_a_damaged_file(self):
        self.write(vrmesh([square()])[:60])
        self.placeholders("proxy: 'proxies.vrmesh' not read: its voxel tables are at 158, outside the file's 60 bytes")
        self.write(b"")
        self.placeholders("proxy: 'proxies.vrmesh' not read: not a .vrmesh file of a layout MaxDrop reads")
        self.write(vrmesh([square()], version=0x2001))
        desc = self.placeholders("proxy: 'proxies.vrmesh' not read: version 0x2001 is not read (only 0x1000)")
        self.assertEqual(desc.proxies_missing, ["proxies.cgeo"])

    def test_a_wrong_sum_is_a_line(self):
        channels = mesh_channels(*SQUARE)
        channels[1] = channel(1, 12, words([v for f in SQUARE[1] for v in f], "i"), 0x402, stored=5)
        self.write(vrmesh([[(GEOMETRY, voxel(channels))]]))
        desc = _described(self.scene)
        self.assertEqual({r for _n, r in lines_of(desc)},
                         {"proxy: 'proxies.vrmesh': 1 of its 3 checksums do not match their data"})
        self.assertEqual(len([n for n in nodes_of(desc).values() if n.kind == conv.MESH]), 2)

    def test_without_a_lookup_a_placeholder_and_no_line(self):
        self.write(vrmesh([square()]))
        desc = conv.read(self.scene)
        self.assertEqual((dict(desc.placeholders), lines_of(desc)), ({"VRayProxy": 2, "CProxy": 1}, []))

    def test_a_file_is_read_once_per_import_and_again_by_the_next(self):
        self.write(vrmesh([square()]))
        with mock.patch.object(proxies.vrmesh, "read", side_effect=proxies.vrmesh.read) as read:
            _described(self.scene)
            self.assertEqual(read.call_count, 1)
            self.write(vrmesh([square()], version=2))
            self.placeholders("proxy: 'proxies.vrmesh' not read: version 0x2 is not read (only 0x1000)")
            self.assertEqual(read.call_count, 2)

    def test_a_cancel_ends_the_reading(self):
        verts, faces, _uvw = grid(200, 200)
        self.write(vrmesh([[(GEOMETRY, voxel(mesh_channels(verts, faces)))]]))
        reads, read = [], proxies.vrmesh.read

        def reading(*args, **options):
            reads.append("started")
            found = read(*args, **options)
            reads.append("ended")
            return found
        with mock.patch.object(proxies.vrmesh, "read", reading), cfb.CompoundFile(self.scene) as cf:
            with self.assertRaises(conv.Cancelled):
                conv.describe(reader_scene.Scene.from_file(cf), assets=assets.AssetTable.from_file(cf),
                              files=textures.TextureIndex(self.scene), cancel=lambda: bool(reads))
        self.assertEqual(reads, ["started"])

    def _stored(self, path):
        """The description of the scene as if its proxies named path, and the paths a recording lookup opened or
        listed."""
        opened = []

        def recording(real):
            def call(target, *args, **options):
                opened.append(os.fspath(target) if not isinstance(target, int) else "")
                return real(target, *args, **options)
            return call
        entry = assets.AssetTable.entry

        def stored(table, value):
            found = entry(table, value)
            return None if found is None else found._replace(path=path, resolved=path)
        with mock.patch.object(assets.AssetTable, "entry", stored), \
                mock.patch.object(proxies.vrmesh, "read", recording(proxies.vrmesh.read)), \
                mock.patch.object(os, "scandir", recording(os.scandir)), \
                mock.patch.object(os, "lstat", recording(os.lstat)), \
                mock.patch.object(os, "stat", recording(os.stat)):
            desc = conv.read(self.scene, files=textures.TextureIndex(self.scene))
        return desc, opened

    def test_a_network_path_is_never_opened(self):
        for path in ("\\\\server\\share\\far.vrmesh", "//server/share/far.vrmesh"):
            desc, opened = self._stored(path)
            self.assertEqual({r for _n, r in lines_of(desc)}, {"proxy: 'far.vrmesh' not found"})
            self.assertTrue(opened)  # the scene's own folder
            self.assertEqual([p for p in opened if "server" in p], [])

    def test_an_alembic_file_is_not_opened(self):
        path = os.path.join(self.folder, "tree.ABC")
        with open(path, "wb") as f:
            f.write(b"Ogawa")
        desc, opened = self._stored(path)
        self.assertEqual({r for _n, r in lines_of(desc)}, {"proxy: 'tree.ABC' not read: an Alembic file"})
        self.assertEqual([p for p in opened if p.endswith("ABC")], [])
        self.assertEqual(desc.proxies_missing, [])

    def test_no_file_named(self):
        with mock.patch.object(assets.AssetTable, "entry", lambda table, value: None):
            self.placeholders("proxy: no file named")

    def test_past_single_precision_is_a_placeholder(self):
        far = [(3e38, 0, 0), (0, 3e38, 0), (0, 0, 3e38)]
        self.write(vrmesh([[(GEOMETRY, voxel(mesh_channels(far, [(0, 1, 2)])))]]))
        desc = _described(self.scene)  # at a scale of 2.5 past it, in meters or not
        self.assertEqual(nodes_of(desc)["FixtureProxyFlip"].kind, conv.EMPTY)
        self.assertIn("geometry: not built", " ".join(r for _i, r in desc.issues))


@unittest.skipIf(numpy is None, "numpy missing")
class OneMesh(unittest.TestCase):
    """Proxies of one file, flip and scale are one mesh, whatever objects they are."""

    def test_the_nodes_of_one_file_share_their_mesh(self):
        with mock.patch.object(proxies.vrmesh, "read", side_effect=proxies.vrmesh.read) as read:
            desc = _described(os.path.join(FIXTURES, "proxy_voxels.max"))
        keys = {name: node.mesh for name, node in nodes_of(desc).items() if node.mesh is not None}
        shared = {keys["FixtureVoxProxy" + k] for k in ("", "A", "B", "AInst")}
        self.assertEqual(len(shared), 1)
        self.assertEqual(keys["FixtureVoxFrames"], keys["FixtureVoxFramesAnim"])
        self.assertEqual(len(set(keys.values())), 4)  # those two, the flipped one, the plane
        self.assertEqual(len(desc.meshes[shared.pop()].users), 4)
        self.assertEqual(read.call_count, 3)  # the flipped one reads no file of its own

    def test_nothing_of_a_file_is_kept_past_its_last_node(self):
        made = []
        real = proxies.Lookup.__init__

        def init(lookup, *args):
            real(lookup, *args)
            made.append(lookup)
        with mock.patch.object(proxies.Lookup, "__init__", init):
            _described(os.path.join(FIXTURES, "proxy_voxels.max"))
        self.assertEqual([(lookup._read, lookup._read_previews, lookup._shown) for lookup in made], [({}, {}, {})])

    def test_each_node_keeps_its_own_modifiers(self):
        """stack_xform's Editable Meshes taken for proxies of one file: the nodes without a modifier are one mesh, each
        with one has the mesh its own XForms make of the file's."""
        path = os.path.join(FIXTURES, "stack_xform.max")
        plain = conv.read(path)
        with one_file() as file:
            desc = _described(path)
        self.assertEqual([n.applied for n in desc.nodes], [n.applied for n in plain.nodes])
        bases = {n.mesh[0] for n in desc.nodes}
        self.assertEqual(len(bases), 1)
        self.assertGreater(len({n.mesh[0] for n in plain.nodes}), 1)
        for node in desc.nodes:
            users = desc.meshes[node.mesh].users
            self.assertEqual({n.applied for n in desc.nodes if n.index in users}, {node.applied}, node.name)
        moved = [desc.meshes[n.mesh].positions.tolist() for n in desc.nodes if n.applied == ("XForm",)]
        self.assertGreater(len(moved), 1)
        self.assertNotEqual(moved[0], (file.data.positions * desc.meters).tolist())


def as_proxies(cap, previews, fixture="stack_xform"):
    """A fixture's Editable Meshes and Polys described as proxies of one square (one_file) under the two budgets."""
    with one_file(), mock.patch.object(proxies, "MAX_PROXY_CORNERS", cap), \
            mock.patch.object(proxies, "MAX_PREVIEW_CORNERS", previews):
        return _described(os.path.join(FIXTURES, fixture + ".max"))


@unittest.skipIf(numpy is None, "numpy missing")
class Cap(unittest.TestCase):
    """MAX_PROXY_CORNERS: each distinct mesh once, in the order of the nodes. proxy_voxels: 272 for proxy_voxels.vrmesh
    (204 corners, but four mapping channels where three are free), as many flipped, 36 of proxy_frames, 144 of
    proxy_cut. No room for a preview here: StandIn."""

    def _built(self, cap, fixture="proxy_voxels"):
        with mock.patch.object(proxies, "MAX_PROXY_CORNERS", cap), mock.patch.object(proxies, "MAX_PREVIEW_CORNERS", 0):
            desc = _described(os.path.join(FIXTURES, fixture + ".max"))
        built = {n.name for n in nodes_of(desc).values() if n.kind == conv.MESH}
        self.assertEqual(desc.placeholders["VRayProxy"], len(nodes_of(desc)) - len(built))
        return {n.replace("FixtureVox", "") for n in built}, desc

    def test_all_of_them_at_exactly_their_corners(self):
        built, desc = self._built(2 * 272 + 36 + 144)
        self.assertEqual(len(built), 8)
        self.assertEqual(len(lines_of(desc)), 3)

    def test_the_mesh_that_does_not_fit_is_a_placeholder(self):
        built, desc = self._built(2 * 272 + 36 + 143)
        self.assertEqual(built, {"Proxy", "ProxyA", "ProxyB", "ProxyAInst", "ProxyFlip", "Frames", "FramesAnim"})
        self.assertIn(("FixtureVoxCut", "proxy: 'proxy_cut.vrmesh' not built: the scene's proxies have more than 723 face "
                                        "corners with it; nor its preview: the previews have more than 0 face corners "
                                        "with it"), lines_of(desc))

    def test_a_flip_of_a_file_counts_again_an_instance_does_not(self):
        built, desc = self._built(272 + 36)
        self.assertEqual(built, {"Proxy", "ProxyA", "ProxyB", "ProxyAInst", "Frames", "FramesAnim"})
        self.assertIn(("FixtureVoxProxyFlip", "proxy: 'proxy_voxels.vrmesh' not built: the scene's proxies have more "
                                              "than 308 face corners with it; nor its preview: the previews have more "
                                              "than 0 face corners with it"), lines_of(desc))

    def test_an_offset_and_a_run_of_modifiers_count(self):
        """stack_xform's meshes as proxies of one square (6 corners): a mesh per distinct key, each counted."""
        whole = self._xform(1000)
        self.assertEqual([r for _i, r in whole.issues], [])
        meshes = len(whole.meshes)
        self.assertGreater(meshes, 3)
        self.assertEqual(len(self._xform(6 * meshes).meshes), meshes)
        short = self._xform(6 * 3 + 5)
        self.assertEqual(len(short.meshes), 3)
        left = [n for n in short.nodes if n.kind == conv.EMPTY]
        self.assertEqual([i for i, r in short.issues], [n.index for n in left])  # one line each
        self.assertEqual({r for _i, r in short.issues}, {
            "proxy: 'a.vrmesh' not built: the scene's proxies have more than 23 face corners with it; nor its preview: "
            "the previews have more than 0 face corners with it"})
        self.assertEqual({(n.applied, n.converted) for n in left}, {((), ())})
        self.assertEqual([len(n.applied) + len(n.converted) + len(n.modifiers) for n in short.nodes],
                         [len(n.applied) + len(n.converted) + len(n.modifiers) for n in whole.nodes])

    def test_a_mesh_that_is_there_costs_nothing(self):
        """stack_emesh's nodes whose modifiers are all refused have the mesh of those without any."""
        whole, short = self._xform(1000, "stack_emesh"), self._xform(6, "stack_emesh")
        (key, only), = short.meshes.items()
        self.assertGreater(len({n.modifiers for n in whole.nodes if n.index in only.users}), 1)
        self.assertEqual(only.users, whole.meshes[key].users)
        self.assertEqual({n.index for n in short.nodes if n.kind == conv.MESH}, set(only.users))

    def test_a_refused_run_is_evaluated_once_and_not_kept(self):
        runs = []
        real = scene_stack._Runs.refuse

        def refuse(made, base, ran):
            real(made, base, ran)
            runs.append([r.carrier for r in made.made[base].values() if r.key == ran.key])
        with mock.patch.object(scene_stack._Runs, "refuse", refuse):
            self._xform(6 * 3 + 5)
        self.assertTrue(runs)
        self.assertEqual({carrier for run in runs for carrier in run}, {None})

    def test_a_mesh_out_of_range_gives_its_corners_back(self):
        """The first file's mesh is refused for its positions: the next ones have its room."""
        real = proxies.vrmesh.read

        def read(path, *args, **options):
            file = real(path, *args, **options)
            if path.endswith("proxy_voxels.vrmesh"):
                file.data.positions[0, 0] = numpy.nan
            return file
        with mock.patch.object(proxies.vrmesh, "read", read):
            built, _desc = self._built(272 + 144)
        self.assertEqual(built, {"Cut"} | {"Frames", "FramesAnim"})

    def _xform(self, cap, fixture="stack_xform"):
        return as_proxies(cap, 0, fixture)


@unittest.skipIf(numpy is None, "numpy missing")
class StandIn(unittest.TestCase):
    """Past MAX_PROXY_CORNERS the preview of the file, counted against MAX_PREVIEW_CORNERS. proxy_voxels: 198 for the
    preview of proxy_voxels.vrmesh, as many flipped, 36 of proxy_frames, 42 of proxy_cut."""

    WITHOUT_CUT = 2 * 272 + 36 + 143

    def _voxels(self, cap, previews):
        with mock.patch.object(proxies, "MAX_PROXY_CORNERS", cap), \
                mock.patch.object(proxies, "MAX_PREVIEW_CORNERS", previews):
            return _described(os.path.join(FIXTURES, "proxy_voxels.max"))

    def _preview(self, name):
        return proxies.vrmesh.read(os.path.join(FIXTURES, name + ".vrmesh"), preview=True).data

    def _is(self, desc, node, data, positions=None):
        md = desc.meshes[nodes_of(desc)[node].mesh]
        numpy.testing.assert_allclose(md.positions / desc.meters, data.positions if positions is None else positions,
                                      rtol=1e-5, atol=1e-5)
        self.assertEqual(md.loop_vertices.tolist(), data.loop_vertices.tolist())
        self.assertEqual(md.material_indices.tolist(), data.material_ids.tolist())
        self.assertEqual((bool(md.sharp_faces.all()), dict(md.uv_layers)), (True, {}))

    def test_the_mesh_past_the_budget_is_the_files_preview(self):
        whole, desc = _described(os.path.join(FIXTURES, "proxy_voxels.max")), self._voxels(self.WITHOUT_CUT, 42)
        self.assertEqual(desc.placeholders, whole.placeholders)
        self._is(desc, "FixtureVoxCut", self._preview("proxy_cut"))
        self.assertEqual(len(desc.meshes[nodes_of(desc)["FixtureVoxCut"].mesh].loop_starts), 14)
        line = ("FixtureVoxCut", "proxy: 'proxy_cut.vrmesh': its preview mesh is built: the scene's proxies have more "
                                 "than 723 face corners with it")
        self.assertEqual([x for x in lines_of(desc) if x != line], lines_of(whole))
        self.assertEqual(lines_of(desc).count(line), 1)
        for name, node in nodes_of(whole).items():
            self.assertEqual(node.mesh, nodes_of(desc)[name].mesh)
            if node.mesh is not None and name != "FixtureVoxCut":
                a, b = whole.meshes[node.mesh], desc.meshes[node.mesh]
                self.assertEqual((a.positions.tolist(), a.loop_vertices.tolist()),
                                 (b.positions.tolist(), b.loop_vertices.tolist()), name)

    def test_past_the_previews_budget_a_placeholder(self):
        desc = self._voxels(self.WITHOUT_CUT, 41)
        self.assertEqual(nodes_of(desc)["FixtureVoxCut"].kind, conv.EMPTY)
        self.assertEqual([r for n, r in lines_of(desc) if n == "FixtureVoxCut"], [
            "proxy: 'proxy_cut.vrmesh' not built: the scene's proxies have more than 723 face corners with it; nor its "
            "preview: the previews have more than 41 face corners with it"])

    def test_each_distinct_preview_once(self):
        """Instances share it, a flip of the same file counts again, one line per file."""
        desc = self._voxels(1, 2 * 198 + 36 + 42)
        nodes = nodes_of(desc)
        self.assertEqual(len([n for n in nodes.values() if n.kind == conv.MESH]), 8)
        self.assertEqual(len({n.mesh for n in nodes.values() if n.mesh is not None}), 4)
        data = self._preview("proxy_voxels")
        self._is(desc, "FixtureVoxProxyA", data)
        x, y, z = data.positions.T
        self._is(desc, "FixtureVoxProxyFlip", data, numpy.stack((x, -z, y), axis=1) * 0.5)
        lines = [r for _n, r in lines_of(desc)]
        self.assertEqual(sorted(r for r in lines if "preview" in r), [
            "proxy: '%s.vrmesh': its preview mesh is built: the scene's proxies have more than 1 face corners with it"
            % name for name in ("proxy_cut", "proxy_frames", "proxy_voxels")])
        self.assertEqual(len([r for r in lines if "is animated (2 frames)" in r]), 1)
        short = self._voxels(1, 2 * 198 + 36 + 41)
        self.assertEqual(len([n for n in nodes_of(short).values() if n.kind == conv.MESH]), 7)

    def test_a_preview_leaves_the_whole_meshes_their_budget(self):
        """The flipped proxy does not fit; the two files after it still do, to the last corner."""
        desc = self._voxels(272 + 36 + 144, 198)
        self.assertEqual({n.replace("FixtureVox", ""): len(desc.meshes[node.mesh].loop_starts)
                          for n, node in nodes_of(desc).items() if node.mesh is not None and "Anim" not in n},
                         {"Proxy": 68, "ProxyA": 68, "ProxyB": 68, "ProxyAInst": 68, "ProxyFlip": 66, "Frames": 12,
                          "Cut": 48})

    def test_one_file_whole_and_as_its_preview(self):
        """The flipped proxy does not fit beside the plain one: the file is read once for each."""
        with mock.patch.object(proxies.vrmesh, "read", side_effect=proxies.vrmesh.read) as read:
            desc = self._voxels(272, 1000)
        faces = {n: len(desc.meshes[nodes_of(desc)["FixtureVox" + n].mesh].loop_starts) for n in ("Proxy", "ProxyFlip")}
        self.assertEqual(faces, {"Proxy": 68, "ProxyFlip": 66})
        asked = [(os.path.basename(c.args[0]), c.kwargs.get("preview", False)) for c in read.call_args_list]
        self.assertEqual(sorted(asked), [(n + ".vrmesh", p) for n in ("proxy_cut", "proxy_frames", "proxy_voxels")
                                         for p in (False, True)])

    def test_a_file_without_a_preview_that_can_be_read(self):
        bad = preview_channels(*SQUARE)
        bad[1] = channel(1, 12, words([0, 1, 2, 3, 4, 6], "i"))
        for voxels, reason in (([], "no preview in its frame"),
                               ([(PREVIEW, voxel(bad))], "channel 1: an index past its 6 vertices")):
            desc = self._written(vrmesh([square() + voxels]))
            self.assertEqual({n.kind for n in nodes_of(desc).values()}, {conv.EMPTY})
            self.assertEqual({r for _n, r in lines_of(desc)}, {
                "proxy: 'proxies.vrmesh' not built: the scene's proxies have more than 5 face corners with it; nor its "
                "preview: " + reason})

    def test_what_the_reader_says_of_a_preview(self):
        channels = preview_channels(*SQUARE, ids=[0, 70000])
        desc = self._written(vrmesh([square() + [(PREVIEW, voxel(channels))]]))
        self.assertEqual([r for _n, r in lines_of(desc)], [
            "proxy: 'proxies.vrmesh': its preview mesh is built: the scene's proxies have more than 5 face corners with it",
            "proxy: 'proxies.vrmesh': its preview: 1 faces with a material ID outside 0 to 65535: ID 1"])

    def test_out_of_single_precision(self):
        """FixtureProxyFlip's scale of 2.5 takes the preview past it. That its corners come back: Held."""
        far = [(3e38, 0, 0), (0, 3e38, 0), (0, 0, 3e38)]
        desc = self._written(vrmesh([square() + preview(far, [(0, 1, 2)])]))
        self.assertEqual(nodes_of(desc)["FixtureProxyFlip"].kind, conv.EMPTY)
        self.assertIn("geometry: not built", " ".join(r for _i, r in desc.issues))

    def _written(self, data):
        """proxies.max beside a file, no whole mesh of which fits."""
        with tempfile.TemporaryDirectory() as folder:
            scene = os.path.join(folder, "proxies.max")
            shutil.copy(os.path.join(FIXTURES, "proxies.max"), scene)
            with open(os.path.join(folder, "proxies.vrmesh"), "wb") as f:
                f.write(data)
            with mock.patch.object(proxies, "MAX_PROXY_CORNERS", 5):
                return _described(scene)

    def test_a_further_mesh_of_a_file_that_is_there(self):
        """stack_xform's meshes as proxies of one square: those past three meshes have its preview, one face, under the
        same modifiers."""
        whole, desc = as_proxies(1000, 0), as_proxies(6 * 3 + 5, 1000)
        self.assertEqual([(n.kind, n.applied, n.converted, n.modifiers) for n in desc.nodes],
                         [(n.kind, n.applied, n.converted, n.modifiers) for n in whole.nodes])
        self.assertEqual(len(desc.meshes), len(whole.meshes))
        faces = collections.Counter(len(md.loop_starts) for md in desc.meshes.values())
        self.assertEqual(faces, {2: 3, 1: len(whole.meshes) - 3})
        applied = set()
        for a, b in zip(whole.nodes, desc.nodes):
            before, after = whole.meshes[a.mesh], desc.meshes[b.mesh]
            numpy.testing.assert_allclose(after.positions[:3], before.positions[:3], rtol=1e-6)
            self.assertEqual(after.users, before.users)
            if len(after.loop_starts) == 1:
                self.assertEqual(after.material_indices.tolist(), [3])
                applied.update(b.applied)
        self.assertIn("XForm", applied)
        self.assertEqual([r for _i, r in desc.issues], [
            "proxy: 'a.vrmesh': its preview mesh is built: the scene's proxies have more than 23 face corners with it"])

    def test_further_previews_are_counted(self):
        meshes = len(as_proxies(1000, 0).meshes)
        for cap, whole in ((6 * 3 + 5, 3), (5, 0)):  # some whole; none, the base itself is the preview
            previews = 3 * (meshes - whole)
            self.assertEqual(len(as_proxies(cap, previews).meshes), meshes)
            short = as_proxies(cap, previews - 1)
            self.assertEqual(len(short.meshes), meshes - 1)
            left = [n.index for n in short.nodes if n.kind == conv.EMPTY]
            self.assertTrue(left)
            self.assertEqual([x for x in short.issues if "nor its preview" in x[1]], [
                (i, "proxy: 'a.vrmesh' not built: the scene's proxies have more than %d face corners with it; nor its "
                    "preview: the previews have more than %d face corners with it" % (cap, previews - 1)) for i in left])

    def test_a_line_of_both_meshes_is_said_once(self):
        """Modifiers refused, passed or not converted on the whole mesh and again on the preview; what depends on the
        mesh (a Shell's rim) may differ."""
        kinds = ("not applied", "is not applied", "is not converted", "is not evaluated")
        for fixture in ("stack_basic", "stack_convert", "stack_rest", "stack_select", "stack_smoothed", "uvwmap"):
            with self.subTest(fixture):
                whole, desc = as_proxies(10000, 0, fixture), as_proxies(6, 10000, fixture)
                self.assertGreater(len(whole.meshes), 1)
                self.assertEqual(max(collections.Counter(desc.issues).values()), 1)
                said = {x for x in whole.issues if any(k in x[1] for k in kinds)}
                self.assertTrue(said)
                self.assertLessEqual(said, set(desc.issues))
                self.assertEqual(len([x for x in desc.issues if "its preview mesh is built" in x[1]]), 1)

    def test_a_modifiers_own_lines_are_kept(self):
        """A Blender modifier's lines come once, on its first node: also where that node's whole mesh is refused."""
        convert = scene_stack.rules.convert

        def noted(*args):
            made, _more = convert(*args)
            return made, ["a note"]
        with mock.patch.object(scene_stack.rules, "convert", noted):
            whole, desc = as_proxies(10000, 0, "stack_convert"), as_proxies(6, 10000, "stack_convert")
        said = [x for x in whole.issues if x[1].endswith(": a note")]
        self.assertGreater(len(said), 3)
        self.assertEqual([x for x in desc.issues if x[1].endswith(": a note")], said)

    def test_a_refused_meshs_arrays_go(self):
        """What the modifiers made of the whole mesh is let go once the preview is taken, not with the last node."""
        refused, alive, runs = [], [], scene_stack._Runs
        refuse, drop = runs.refuse, runs.drop

        def refusing(made, base, ran):
            if ran.done and ran.carrier is not None:
                refused.append(weakref.ref(ran.carrier.data.positions))
            refuse(made, base, ran)

        def dropping(made, base):
            drop(made, base)
            alive.extend(r for r in refused if r() is not None)
        with mock.patch.object(runs, "refuse", refusing), mock.patch.object(runs, "drop", dropping):
            as_proxies(6, 1000)
        self.assertGreater(len(refused), 1)
        self.assertEqual(alive, [])

    def test_a_refused_preview_is_not_kept(self):
        runs, real = [], scene_stack._Runs.refuse

        def refuse(made, base, ran):
            real(made, base, ran)
            runs.append((walk.PREVIEW in ran.key, [r.carrier for r in made.made[base].values() if r.key == ran.key]))
        with mock.patch.object(scene_stack._Runs, "refuse", refuse):
            as_proxies(6 * 3 + 5, 4)
        self.assertEqual({of_preview for of_preview, _kept in runs}, {False, True})
        self.assertEqual({carrier for _of_preview, kept in runs for carrier in kept}, {None})


@unittest.skipIf(numpy is None, "numpy missing")
class Held(unittest.TestCase):
    """What a Lookup keeps of a file: two stand-ins of one, base objects 0 and 1, at the scales 1 and 2."""

    def setUp(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder)
        path = os.path.join(folder, "a.vrmesh")
        with open(path, "wb") as f:
            f.write(vrmesh([square() + preview()]))
        for name, value in (("is_proxy", lambda _lookup, base: True),
                            ("_proxy", lambda _lookup, base: proxies._Proxy(
                                proxies.vrmesh, "a.vrmesh", path, None, False, False, base + 1.0, None, []))):
            patch = mock.patch.object(proxies.Lookup, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        patch = mock.patch.object(proxies.vrmesh, "read", side_effect=proxies.vrmesh.read)
        self.read = patch.start()
        self.addCleanup(patch.stop)

    def _lookup(self, cap, previews=100, mode=proxies.BUDGET):
        with mock.patch.object(proxies, "MAX_PROXY_CORNERS", cap), \
                mock.patch.object(proxies, "MAX_PREVIEW_CORNERS", previews):
            lookup = proxies.Lookup(None, None, None, 1.0, mode)
        self.assertEqual([lookup.stand(k) for k in (0, 1)], [0, 1])
        self.read.reset_mock()
        return lookup

    def test_a_preview_goes_with_the_last_stand_in(self):
        lookup = self._lookup(0)
        for k in (0, 1):
            data, _normals, lines = lookup.mesh(k)
            self.assertEqual((len(data.loop_starts), len(lines)), (1, 1 - k))
            self.assertTrue(lookup.room(k, data))
            self.assertEqual(len(lookup._read_previews), 1)
            lookup.drop(k)
        self.assertEqual((lookup._read, lookup._read_previews, lookup._shown), ({}, {}, {}))
        self.assertEqual([bool(c.kwargs.get("preview")) for c in self.read.call_args_list], [False, True])
        self.assertEqual((lookup._whole.left, lookup._previews.left), (0, 100 - 2 * 3))

    def test_what_is_not_counted_is_not_held(self):
        """No mesh was made of what base 0 paid for: the file is let go, and read again for base 1."""
        for cap, held in ((6, "_read"), (0, "_read_previews")):
            lookup = self._lookup(cap)
            first = lookup.mesh(0)[0]
            self.assertEqual(len(getattr(lookup, held)), 1)
            lookup.drop(0)
            self.assertEqual((getattr(lookup, held), lookup._whole.left, lookup._previews.left), ({}, cap, 100))
            again = lookup.mesh(1)[0]
            self.assertEqual((again.positions / 2).tolist(), first.positions.tolist())
            self.assertEqual(len([c for c in self.read.call_args_list if bool(c.kwargs.get("preview")) == (cap == 0)]), 2)

    def test_the_seam_charges_the_budget_it_is_given(self):
        """What maxdrop-0nh.16 builds on: previews charged to the budget of the whole meshes."""
        lookup = self._lookup(5)
        data, lines, refusal = lookup._preview(0, lookup._whole)
        self.assertEqual((len(data.loop_starts), lines, refusal), (1, [], None))
        self.assertEqual((lookup._whole.left, lookup._previews.left), (2, 100))
        again = lookup._preview(0, lookup._whole)
        self.assertIs(again[0], data)
        self.assertEqual(lookup._whole.left, 2)
        data, lines, refusal = lookup._preview(1, lookup._whole)
        self.assertEqual((data, lines, str(refusal)), (None, [], "the previews have more than 5 face corners with it"))
        self.assertIsInstance(refusal, proxies.vrmesh.TooLarge)
        lookup.drop(0)
        self.assertEqual((lookup._whole.left, lookup._read_previews), (5, {}))

    def test_what_no_mesh_was_made_of_comes_back_under_previews(self):
        lookup = self._lookup(5, mode=proxies.PREVIEWS)
        self.assertEqual(len(lookup.mesh(0)[0].loop_starts), 1)
        self.assertEqual(lookup._whole.left, 2)
        self.assertEqual(lookup.mesh(1), (None, None, [
            "proxy: 'a.vrmesh' not built: the scene's proxies have more than 5 face corners with it"]))
        lookup.drop(0)
        lookup.drop(1)
        self.assertEqual((lookup._whole.left, lookup._read_previews, lookup._shown), (5, {}, {}))
        self.assertEqual(lookup.scene_lines(), [])

    def test_a_cancel_ends_the_reading_of_a_preview(self):
        class Stop(Exception):
            pass

        def check():
            raise Stop()
        lookup = self._lookup(0)
        with mock.patch.object(proxies.geometry, "CHECK_EVERY", 1), self.assertRaises(Stop):
            lookup._preview(0, lookup._previews, check)


@unittest.skipIf(numpy is None, "numpy missing")
class Modes(unittest.TestCase):
    """What the caller says the proxies are made of. proxy_voxels' weights: Cap, StandIn."""

    def _faces(self, desc):
        """{node: faces} of the VRayProxy nodes, None for one without a mesh."""
        return {n.replace("FixtureVox", ""): None if node.mesh is None else len(desc.meshes[node.mesh].loop_starts)
                for n, node in nodes_of(desc).items()}

    def _scene_lines(self, desc):
        return [r for i, r in desc.issues if i is None and "prox" in r]

    def _as_previews(self, files):
        return ["proxies: the preview mesh is built for %s (the import option Proxies: Preview Meshes)" % files]

    def _written(self, data, mode, **budgets):
        """proxies.max beside a file."""
        with tempfile.TemporaryDirectory() as folder:
            scene = os.path.join(folder, "proxies.max")
            shutil.copy(os.path.join(FIXTURES, "proxies.max"), scene)
            with open(os.path.join(folder, "proxies.vrmesh"), "wb") as f:
                f.write(data)
            return described(scene, mode, **budgets)

    def _same(self, desc, want):
        self.assertEqual([(n.kind, n.mesh) for n in desc.nodes], [(n.kind, n.mesh) for n in want.nodes])
        self.assertEqual(desc.issues, want.issues)
        for key, md in want.meshes.items():
            self.assertEqual((desc.meshes[key].positions.tolist(), desc.meshes[key].loop_vertices.tolist()),
                             (md.positions.tolist(), md.loop_vertices.tolist()))

    def test_the_budget_is_what_a_caller_without_a_mode_gets(self):
        self._same(_described(os.path.join(FIXTURES, "proxy_voxels.max")), described("proxy_voxels", proxies.BUDGET))
        self.assertEqual(self._scene_lines(described("proxy_voxels", cap=1)), [])

    def test_previews_of_every_file(self):
        whole, desc = described("proxy_voxels"), described("proxy_voxels", proxies.PREVIEWS)
        faces = {n: len(proxies.vrmesh.read(os.path.join(FIXTURES, n + ".vrmesh"), preview=True).data.loop_starts)
                 for n in ("proxy_voxels", "proxy_frames", "proxy_cut")}
        self.assertEqual(self._faces(desc), dict(
            {n: faces["proxy_voxels"] for n in ("Proxy", "ProxyA", "ProxyB", "ProxyAInst", "ProxyFlip")},
            Frames=faces["proxy_frames"], FramesAnim=faces["proxy_frames"], Cut=faces["proxy_cut"], Missing=None,
            Alembic=None))
        self.assertNotEqual(self._faces(whole)["Proxy"], faces["proxy_voxels"])
        self.assertNotEqual(self._faces(whole)["Cut"], faces["proxy_cut"])
        self.assertEqual([n.mesh for n in desc.nodes], [n.mesh for n in whole.nodes])
        self.assertEqual(self._scene_lines(desc), self._as_previews("3 files"))
        self.assertEqual(lines_of(desc), lines_of(whole))
        plain, flipped = (desc.meshes[nodes_of(desc)["FixtureVox" + n].mesh].positions for n in ("Proxy", "ProxyFlip"))
        x, y, z = plain.T
        numpy.testing.assert_allclose(flipped, numpy.stack((x, -z, y), axis=1) * 0.5, rtol=1e-6)

    def test_previews_are_charged_to_the_budget_of_the_whole_meshes(self):
        enough = 2 * 198 + 36 + 42
        self.assertNotIn("Cut", {n for n, faces in self._faces(
            described("proxy_voxels", proxies.PREVIEWS, enough, 0)).items() if faces is None})
        for previews in (0, 1000):
            desc = described("proxy_voxels", proxies.PREVIEWS, enough - 1, previews)
            self.assertEqual({n for n, faces in self._faces(desc).items() if faces is None}, {"Cut", "Missing", "Alembic"})
            self.assertEqual([r for n, r in lines_of(desc) if n == "FixtureVoxCut"], [
                "proxy: 'proxy_cut.vrmesh' not built: the scene's proxies have more than 473 face corners with it"])
            self.assertEqual(self._scene_lines(desc), self._as_previews("2 files"))

    def test_a_further_preview_past_the_budget(self):
        """stack_xform's meshes as proxies of one square, whose preview has 3 corners."""
        with one_file():
            whole = described("stack_xform", proxies.PREVIEWS)
            meshes = len(whole.meshes)
            self.assertGreater(meshes, 3)
            self.assertEqual({len(md.loop_starts) for md in whole.meshes.values()}, {1})
            self.assertEqual([r for _i, r in whole.issues], self._as_previews("1 file"))
            self.assertEqual(len(described("stack_xform", proxies.PREVIEWS, 3 * meshes, 0).meshes), meshes)
            short = described("stack_xform", proxies.PREVIEWS, 3 * 3 + 2)
        self.assertEqual(len(short.meshes), 3)
        left = [n.index for n in short.nodes if n.kind == conv.EMPTY]
        self.assertEqual(short.issues, [
            (i, "proxy: 'a.vrmesh' not built: the scene's proxies have more than 11 face corners with it")
            for i in left] + [(None, r) for r in self._as_previews("1 file")])

    def test_a_file_without_a_preview_is_built_whole(self):
        bad = preview_channels(SQUARE[0], SQUARE[1][:1])
        bad[1] = channel(1, 12, words([0, 1, 3], "i"))
        for voxels, reason in (([], "no preview in its frame"),
                               ([(PREVIEW, voxel(bad))], "channel 1: an index past its 3 vertices")):
            data = vrmesh([square() + voxels])
            desc = self._written(data, proxies.PREVIEWS)
            self.assertEqual({len(desc.meshes[n.mesh].loop_starts) for n in nodes_of(desc).values()}, {2})
            self.assertEqual([r for _n, r in lines_of(desc)], [
                "proxy: 'proxies.vrmesh': its own mesh is built, it has no preview to take: " + reason])
            self.assertEqual(self._scene_lines(desc), [])
            desc = self._written(data, proxies.PREVIEWS, cap=5)
            self.assertEqual({n.kind for n in nodes_of(desc).values()}, {conv.EMPTY})
            self.assertEqual({r for _n, r in lines_of(desc)}, {
                "proxy: 'proxies.vrmesh' not built: the scene's proxies have more than 5 face corners with it; nor its "
                "preview: " + reason})

    def test_a_further_mesh_of_a_file_without_a_preview(self):
        with one_file(previewed=False):
            desc = described("stack_xform", proxies.PREVIEWS, 6 * 3 + 5, 1000)
        self.assertEqual({len(md.loop_starts) for md in desc.meshes.values()}, {2})
        self.assertEqual(len(desc.meshes), 3)
        left = [n.index for n in desc.nodes if n.kind == conv.EMPTY]
        self.assertEqual([x for x in desc.issues if x[0] in left], [
            (i, "proxy: 'a.vrmesh' not built: the scene's proxies have more than 23 face corners with it; nor its "
                "preview: no preview in its frame") for i in left])
        self.assertEqual([r for i, r in desc.issues if i not in left], [
            "proxy: 'a.vrmesh': its own mesh is built, it has no preview to take: no preview in its frame"])

    def test_a_file_that_is_not_read(self):
        """The one line it always had, whatever is asked of it."""
        for mode in (proxies.BUDGET, proxies.PREVIEWS, proxies.ALL):
            desc = self._written(b"nothing", mode)
            self.assertEqual({n.kind for n in nodes_of(desc).values()}, {conv.EMPTY})
            self.assertEqual({r for _n, r in lines_of(desc)}, {
                "proxy: 'proxies.vrmesh' not read: not a .vrmesh file of a layout MaxDrop reads"})
            self.assertEqual(self._scene_lines(desc), [])

    def test_a_preview_out_of_single_precision_is_not_counted(self):
        far = [(float("inf"), 0, 0), (0, 1, 0), (0, 0, 1)]
        desc = self._written(vrmesh([square() + preview(far, [(0, 1, 2)])]), proxies.PREVIEWS)
        self.assertEqual({n.kind for n in nodes_of(desc).values()}, {conv.EMPTY})
        self.assertEqual(self._scene_lines(desc), [])

    def test_all_has_no_budget(self):
        self._same(described("proxy_voxels", proxies.ALL, 1, 1), described("proxy_voxels"))
        with one_file():
            self._same(described("stack_xform", proxies.ALL, 1, 0), described("stack_xform"))

    def test_all_keeps_the_readers_limits(self):
        with mock.patch.object(proxies.geometry, "MAX_LOOPS", 5):
            desc = self._written(vrmesh([square() + preview()]), proxies.ALL)
        self.assertEqual({n.kind for n in nodes_of(desc).values()}, {conv.EMPTY})
        self.assertEqual({r for _n, r in lines_of(desc)}, {
            "proxy: 'proxies.vrmesh' not read: 6 face corners, more than the 5 read here"})

    def test_nothing_of_a_file_is_kept(self):
        made = []
        real = proxies.Lookup.__init__

        def init(lookup, *args):
            real(lookup, *args)
            made.append(lookup)
        with mock.patch.object(proxies.Lookup, "__init__", init):
            for mode in (proxies.PREVIEWS, proxies.ALL):
                described("proxy_voxels", mode)
                described("proxy_voxels", mode, 40)
        self.assertEqual([(lookup._read, lookup._read_previews, lookup._shown) for lookup in made], [({}, {}, {})] * 4)


class Option(unittest.TestCase):
    """maxdrop/options.py: what the operator's enum stands for."""

    def test_its_choices(self):
        self.assertEqual([(item[0], item[1], item[3]) for item in options.PROXIES], [
            ("PREVIEW", "Preview Meshes", 0), ("BUDGET", "Up to the Budget", 1), ("ALL", "All", 2)])
        self.assertEqual(options.PROXY_MODES, {"PREVIEW": proxies.PREVIEWS, "BUDGET": proxies.BUDGET, "ALL": proxies.ALL})

    def test_what_its_words_say_of_convert(self):
        labels = {item[0]: item for item in options.PROXIES}
        self.assertIn("%.1f million face corners" % (proxies.MAX_PROXY_CORNERS / 1e6), labels["BUDGET"][2])
        self.assertIn("Proxies: %s)" % labels["PREVIEW"][1], proxies.AS_PREVIEWS)

    def test_options_built_without_it_have_the_default(self):
        values = dict.fromkeys(set(options.ImportOptions.__slots__) - set(options.ImportOptions.DEFAULTS))
        self.assertEqual(options.ImportOptions(**values).proxies, "BUDGET")
        self.assertEqual(options.ImportOptions(proxies="ALL", **values).proxies, "ALL")


class Names(unittest.TestCase):
    def test_each_file_once(self):
        self.assertEqual(proxies.names(["b.vrmesh", "A.vrmesh", "a.VRMESH", "b.vrmesh"]), ["b.vrmesh", "A.vrmesh"])


if __name__ == "__main__":
    unittest.main()
