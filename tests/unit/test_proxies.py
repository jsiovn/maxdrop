# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests of maxdrop/convert/proxies.py through the scene description: no Blender. Every VRayProxy of the fixtures
whose file is there against 3ds Max's mesh of it (the sidecars tests/fixtures/*.mesh.jsonl); the files that leave a
placeholder; what the report says of them.

    python -I -m unittest discover tests
"""
import contextlib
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
from maxdrop_unit_tests.convert_scene_support import (  # noqa: E402
    _described, _PKG, cfb, conv, numpy, reader_scene, ROOT, textures,
)
from maxdrop_unit_tests.vrmesh_support import (  # noqa: E402
    channel, GEOMETRY, grid, mesh_channels, voxel, vrmesh, words,
)

proxies = importlib.import_module(_PKG + ".convert.proxies")
report = importlib.import_module(_PKG + ".convert.report")
scene_stack = importlib.import_module(_PKG + ".convert.scene.stack")
assets = importlib.import_module(_PKG + ".reader.assets")
classids = importlib.import_module(_PKG + ".reader.classids")
FIXTURES = os.path.join(ROOT, "tests", "fixtures")
OWN_PLAYBACK = "FixtureVoxFramesAnim"  # shows a later frame in 3ds Max: anim_type, anim_offset, anim_speed
NO_FILE = {"FixtureVoxMissing", "FixtureVoxAlembic"}
SQUARE = ([(0, 0, 0), (10, 0, 0), (10, 10, 0), (0, 10, 5)], [(0, 1, 2), (0, 2, 3)])


def nodes_of(desc, class_name="VRayProxy"):
    return {n.name: n for n in desc.nodes if n.class_name == class_name}


def lines_of(desc):
    names = {n.index: n.name for n in desc.nodes}
    return [(names[i], reason) for i, reason in desc.issues if reason.startswith("proxy: ")]


def square(**options):
    return [(GEOMETRY, voxel(mesh_channels(*SQUARE, **options)))]


@contextlib.contextmanager
def one_file():
    """Every Editable Mesh and Editable Poly is taken for a VRayProxy of one .vrmesh, a square, meanwhile; yields its
    vrmesh.Proxy. No fixture has a proxy under modifiers."""
    data = vrmesh([square()])
    file = proxies.vrmesh.read_stream(io.BytesIO(data), len(data))
    meshes = (classids.EDITABLE_MESH, classids.EDITABLE_POLY)

    def is_proxy(lookup, base):
        return any(lookup.scene.is_a(base, classids.SC_GEOMOBJECT, cid) for cid in meshes)

    def proxy(lookup, base):
        return proxies._Proxy("a.vrmesh", "a.vrmesh", None, False, False, 1.0, [])
    with mock.patch.object(proxies.Lookup, "is_proxy", is_proxy), mock.patch.object(proxies.Lookup, "_proxy", proxy), \
            mock.patch.object(proxies.vrmesh, "read", lambda *args, **options: file):
        yield file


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
            self.assertEqual(name in layers, faces[0][key] is not None, label)
            if name in layers:
                numpy.testing.assert_allclose(layers[name].reshape(-1, 3, 2), [[c[:2] for c in f[key]] for f in faces],
                                              atol=1e-5, err_msg=label)

    def test_every_proxy_with_a_file(self):
        seen = set()
        for fixture in ("proxies", "proxy_voxels"):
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
        self.assertEqual(len(seen), 10)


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
        self.assertEqual(set(desc.proxies_missing), {"proxies.vrmesh"})
        rep = report.gather(desc)
        lines = rep.text().split("\n")
        k = lines.index("  Proxy files not found: 1")  # each file once
        self.assertEqual(lines[k + 1], "    proxies.vrmesh")
        others = len(desc.issues) - len(desc.proxies_missing)
        self.assertEqual(rep.left_out, 3 + sum(rep.modifiers.values()) + others)  # once, as its placeholder

    def test_a_file_not_found_in_a_pack(self):
        pack = types.SimpleNamespace(mode="unpacked", skipped={".vrmesh": 1})
        text = report.gather(_described(self.scene), pack=pack).text()
        self.assertIn("\n    proxies.vrmesh: the archive's .vrmesh files were skipped", text)

    def test_a_damaged_file(self):
        self.write(vrmesh([square()])[:60])
        self.placeholders("proxy: 'proxies.vrmesh' not read: its voxel tables are at 158, outside the file's 60 bytes")
        self.write(b"")
        self.placeholders("proxy: 'proxies.vrmesh' not read: not a .vrmesh file")
        self.write(vrmesh([square()], version=0x2001))
        desc = self.placeholders("proxy: 'proxies.vrmesh' not read: version 0x2001 is not read (only 0x1000)")
        self.assertEqual(desc.proxies_missing, [])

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
        self.assertEqual([lookup._read for lookup in made], [{}])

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


@unittest.skipIf(numpy is None, "numpy missing")
class Cap(unittest.TestCase):
    """MAX_PROXY_CORNERS: each distinct mesh once, in the order of the nodes. proxy_voxels: 272 for proxy_voxels.vrmesh
    (204 corners, but four mapping channels where three are free), as many flipped, 36 of proxy_frames, 144 of
    proxy_cut."""

    def _built(self, cap, fixture="proxy_voxels"):
        with mock.patch.object(proxies, "MAX_PROXY_CORNERS", cap):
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
                                        "corners with it"), lines_of(desc))

    def test_a_flip_of_a_file_counts_again_an_instance_does_not(self):
        built, desc = self._built(272 + 36)
        self.assertEqual(built, {"Proxy", "ProxyA", "ProxyB", "ProxyAInst", "Frames", "FramesAnim"})
        self.assertIn(("FixtureVoxProxyFlip", "proxy: 'proxy_voxels.vrmesh' not built: the scene's proxies have more "
                                              "than 308 face corners with it"), lines_of(desc))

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
            "proxy: 'a.vrmesh' not built: the scene's proxies have more than 23 face corners with it"})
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
        with one_file(), mock.patch.object(proxies, "MAX_PROXY_CORNERS", cap):
            return _described(os.path.join(FIXTURES, fixture + ".max"))


class Names(unittest.TestCase):
    def test_each_file_once(self):
        self.assertEqual(proxies.names(["b.vrmesh", "A.vrmesh", "a.VRMESH", "b.vrmesh"]), ["b.vrmesh", "A.vrmesh"])


if __name__ == "__main__":
    unittest.main()
