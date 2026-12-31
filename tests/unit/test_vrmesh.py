# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests of maxdrop/reader/vrmesh.py: no Blender. The committed .vrmesh files against 3ds Max's own mesh of them (the
sidecars tests/fixtures/*.mesh.jsonl), files written by vrmesh_support, and damaged ones: each a VrmeshError.

    python -I -m unittest discover tests
"""
import importlib
import importlib.util
import io
import json
import os
import random
import struct
import sys
import tempfile
import types
import unittest
import zlib
from unittest import mock

_TESTS = "maxdrop_unit_tests"  # tests/unit as a package: its files share their support modules, alone or under discover
if _TESTS not in sys.modules:
    _tests = types.ModuleType(_TESTS)
    _tests.__path__ = [os.path.dirname(os.path.abspath(__file__))]
    sys.modules[_TESTS] = _tests
from maxdrop_unit_tests.vrmesh_support import (  # noqa: E402 (after the loader)
    channel, GEOMETRY, grid, HEAD, mesh_channels, older, OLDER_HEAD, PREVIEW, preview_channels, voxel, vrmesh, words,
)

try:
    import numpy
except ImportError:  # optional here: CI installs it, Blender ships it
    numpy = None

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FIXTURES = os.path.join(ROOT, "tests", "fixtures")
_PKG = "maxdrop_convert_test"  # the package the convert tests make: maxdrop/__init__.py (bpy) never runs
if _PKG not in sys.modules:
    _pkg = types.ModuleType(_PKG)
    _pkg.__path__ = [os.path.join(ROOT, "maxdrop")]
    sys.modules[_PKG] = _pkg
vr = importlib.import_module(_PKG + ".reader.vrmesh")
geometry = importlib.import_module(_PKG + ".reader.geometry")
errors = importlib.import_module(_PKG + ".reader.errors")
_spec = importlib.util.spec_from_file_location("old_vrmesh", os.path.join(ROOT, "tools", "fixtures", "old_vrmesh.py"))
old_vrmesh = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(old_vrmesh)

POSITION = 1e-4  # the sidecars have 6 significant digits
VERTS = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)]
FACES = [(0, 1, 2), (0, 2, 3)]
UVW = [(0, 0, 0), (1, 0, 0), (1, 1, 0)]


def file_bytes(name):
    with open(os.path.join(FIXTURES, name + ".vrmesh"), "rb") as f:
        return f.read()


def load(data, **options):
    return vr.read_stream(io.BytesIO(data), len(data), **options)


def quad(**options):
    """The channels of a square of two triangles with a mapping channel."""
    return mesh_channels(VERTS, FACES, maps={1: (UVW, [(0, 1, 2), (0, 2, 1)])}, **options)


def with_channel(cid, new):
    """The file of quad() with its channel cid replaced by new (None: left out; a list: those instead)."""
    ids = [0, 1, 6, 1001, 2001]
    chosen = [new if i == cid else c for i, c in zip(ids, quad())]
    flat = [c for x in chosen if x is not None for c in (x if isinstance(x, list) else [x])]
    return vrmesh([[(GEOMETRY, voxel(flat))]])


def sidecar(name):
    """The mesh lines of a sidecar by (node, frame), the ones with an animation of their own left out."""
    with open(os.path.join(FIXTURES, name + ".mesh.jsonl"), encoding="utf-8") as f:
        lines = [json.loads(line) for line in f]
    return {(d["name"], d.get("frame", 0)): d for d in lines if "verts" in d and "own_animation" not in d}


@unittest.skipIf(numpy is None, "numpy missing")
class Fixtures(unittest.TestCase):
    """V-Ray's own files, face by face and in 3ds Max's order."""

    def _same(self, data, want, vertex_order=True):
        corners = data.loop_vertices.reshape(-1, 3)
        faces = want["faces"]
        self.assertEqual((len(data.positions), len(corners)), (len(want["verts"]), len(faces)))
        if vertex_order:
            numpy.testing.assert_allclose(data.positions, want["verts"], atol=POSITION)
            self.assertEqual(corners.tolist(), [f["v"] for f in faces])
        numpy.testing.assert_allclose(data.positions[corners],
                                      [[want["verts"][v] for v in f["v"]] for f in faces], atol=POSITION)
        self.assertEqual(data.loop_starts.tolist(), list(range(0, 3 * len(faces), 3)))
        self.assertEqual(data.smoothing_groups.tolist(), [f["sg"] for f in faces])
        self.assertEqual((data.material_ids + 1).tolist(), [f["mat"] for f in faces])
        self.assertEqual((~data.hidden).reshape(-1, 3).astype(int).tolist(), [f["vis"] for f in faces])
        for k, key in ((1, "uv"), (3, "uv3")):
            if faces[0].get(key) is None:
                self.assertNotIn(k, data.maps)
                continue
            mc = data.maps[k]
            numpy.testing.assert_allclose(mc.uvw[mc.indices].reshape(-1, 3, 3), [f[key] for f in faces], atol=1e-5)

    def _read(self, name, frame=0):
        p = vr.read(os.path.join(FIXTURES, name + ".vrmesh"), frame=frame)
        self.assertEqual(p.notes, [], name)  # every sum holds
        self.assertEqual((p.data.positions.dtype, p.data.loop_vertices.dtype, p.data.loop_starts.dtype,
                          p.data.smoothing_groups.dtype, p.data.material_ids.dtype, p.data.hidden.dtype),
                         (numpy.float32, numpy.int32, numpy.int32, numpy.uint32, numpy.uint16, bool))
        return p

    def test_proxies(self):
        p, lines = self._read("proxies"), sidecar("proxies")
        self.assertEqual(p.frames, 1)
        self._same(p.data, lines["FixtureProxy", 0])
        self._same(p.data, lines["FixtureProxySource", 0], vertex_order=False)

    def test_three_voxels(self):
        p, lines = self._read("proxy_voxels"), sidecar("proxy_voxels")
        self.assertEqual((p.frames, len(p.data.positions), len(p.data.loop_starts)), (1, 40, 68))
        for name in ("FixtureVoxProxy", "FixtureVoxProxyA", "FixtureVoxProxyB", "FixtureVoxProxyAInst"):
            self._same(p.data, lines[name, 0])

    def test_two_frames(self):
        lines = sidecar("proxy_voxels")
        for frame in (0, 1):
            p = self._read("proxy_frames", frame)
            self.assertEqual(p.frames, 2)
            self._same(p.data, lines["FixtureVoxFrames", frame])

    def test_a_mesh_cut_into_two_voxels(self):
        p, lines = self._read("proxy_cut"), sidecar("proxy_voxels")
        self.assertEqual((len(p.data.positions), len(p.data.loop_starts)), (40, 48))
        self.assertEqual(len(numpy.unique(p.data.positions, axis=0)), 35)  # the cut's vertices are double
        self._same(p.data, lines["FixtureVoxCut", 0])

    def test_the_older_layout(self):
        p = self._read("proxy_old")
        self.assertEqual(p.frames, 1)
        self._same(p.data, sidecar("proxy_layouts")["FixtureLayoutOld", 0])

    def test_the_hidden_map_channels(self):
        p = self._read("proxy_hidden")
        self.assertEqual(list(p.data.maps), [1])
        self._same(p.data, sidecar("proxy_layouts")["FixtureLayoutHidden", 0])

    def test_several_voxels_in_the_older_layout(self):
        """Derived from V-Ray's files: the reference is V-Ray's mesh of those."""
        for name, node in (("proxy_voxels", "FixtureVoxProxy"), ("proxy_cut", "FixtureVoxCut")):
            data = old_vrmesh.derive(file_bytes(name))
            self.assertEqual(data[:4], b"vray")
            p = load(data)
            self.assertEqual((p.frames, p.notes), (1, []), name)
            self._same(p.data, sidecar("proxy_voxels")[node, 0])


@unittest.skipIf(numpy is None, "numpy missing")
class Written(unittest.TestCase):
    def test_voxels_are_joined_the_last_first(self):
        first = voxel(mesh_channels(VERTS, FACES, [1, 2], [7, 3], [4, 5], {0: (UVW, FACES[:1] * 2)}))
        last = voxel(mesh_channels([(5, 5, 5), (6, 5, 5), (6, 6, 5)], [(2, 1, 0)], [8], [1], [65535],
                                   {2: ([(.5, .5, .5)], [(0, 0, 0)])}))
        p = load(vrmesh([[(GEOMETRY, first), (PREVIEW, b"no voxel at all"), (GEOMETRY, last)]]))
        d = p.data
        self.assertEqual((p.frames, p.notes), (1, []))
        self.assertEqual(d.positions.tolist(), [[5, 5, 5], [6, 5, 5], [6, 6, 5]] + [list(v) for v in VERTS])
        self.assertEqual(d.loop_vertices.tolist(), [2, 1, 0, 3, 4, 5, 3, 5, 6])
        self.assertEqual(d.smoothing_groups.tolist(), [8, 1, 2])
        self.assertEqual(d.material_ids.tolist(), [65535, 4, 5])
        self.assertEqual(d.hidden.tolist(), [False, True, True] + [False] * 3 + [False, False, True])
        self.assertEqual(list(d.maps), [0, 2])
        self.assertEqual(d.maps[0].uvw[d.maps[0].indices].tolist(),
                         [[0, 0, 0]] * 3 + [list(v) for v in UVW] * 2)
        self.assertEqual(d.maps[2].uvw[d.maps[2].indices].tolist(), [[.5, .5, .5]] * 3 + [[0, 0, 0]] * 6)

    def test_a_stream_that_is_not_at_its_start(self):
        data = vrmesh([[(GEOMETRY, voxel(quad()))]])
        f = io.BytesIO(data)
        f.seek(0, os.SEEK_END)
        self.assertEqual(vr.read_stream(f, len(data)).data.positions.tolist(), [list(v) for v in VERTS])

    def test_without_compression(self):
        a, b = (load(vrmesh([[(GEOMETRY, voxel(quad(packed=packed)))]])) for packed in (True, False))
        self.assertEqual((a.notes, b.notes), ([], []))
        self.assertEqual(a.data.positions.tolist(), b.data.positions.tolist())
        self.assertEqual(a.data.maps[1].indices.tolist(), b.data.maps[1].indices.tolist())

    def test_frames(self):
        shifted = [(x + 1, y, z) for x, y, z in VERTS]
        data = vrmesh([[(GEOMETRY, voxel(mesh_channels(v, FACES)))] for v in (VERTS, shifted)])
        self.assertEqual([load(data, frame=k).data.positions[0].tolist() for k in (0, 1)], [[0, 0, 0], [1, 0, 0]])
        self.assertEqual(load(data).frames, 2)
        with self.assertRaisesRegex(vr.VrmeshError, "no frame 3: it has 2"):
            load(data, frame=2)

    def test_the_older_head_over_what_the_newer_layout_has(self):
        """V-Ray 5.2 reads such files (maxdrop-0nh.3): packed channels, a closing 0 or none, two frames."""
        shifted = [(x + 1, y, z) for x, y, z in VERTS]
        for write in (vrmesh, older):
            for packed in (True, False):
                frames = [[(GEOMETRY, voxel(mesh_channels(v, FACES, ids=[2, 5], packed=packed))), (PREVIEW, b"none")]
                          for v in (VERTS, shifted)]
                for end in (b"", bytes(4)):
                    with self.subTest(write=write.__name__, packed=packed, end=end):
                        data = write(frames, end=end)
                        for k in (0, 1):
                            p = load(data, frame=k)
                            self.assertEqual((p.frames, p.notes), (2, []))
                            self.assertEqual(p.data.positions.tolist(), [list(v) for v in (VERTS, shifted)[k]])
                            self.assertEqual(p.data.material_ids.tolist(), [2, 5])

    def test_channels_990_to_999_are_no_mapping_channels(self):
        """3ds Max's hidden channels -1 and -2 are 999 with 1999 and 998 with 1998."""
        def pair(k):
            return [channel(1000 + k, 12, words([.5] * 9, "f"), 0x401),
                    channel(2000 + k, 12, words([0, 1, 2, 2, 1, 0], "i"), 0x402)]
        for hidden in ([channel(cid, 12, bytes(36)) for cid in (990, 997, 998, 999, 1990, 1997, 1998, 1999)],
                       [channel(1998, 12, bytes(36))], [channel(998, 12, bytes(36))], pair(990), pair(999)):
            p = load(vrmesh([[(GEOMETRY, voxel(quad() + hidden))]]))
            self.assertEqual((p.notes, list(p.data.maps)), ([], [1]))
        self.assertEqual(list(load(vrmesh([[(GEOMETRY, voxel(quad() + pair(989)))]])).data.maps), [1, 989])
        for half in pair(989):
            with self.assertRaisesRegex(vr.VrmeshError, "mapping channel 989 has only one of its two parts"):
                load(vrmesh([[(GEOMETRY, voxel(quad() + [half]))]]))

    def test_the_visible_edges_are_three_bits(self):
        p = load(older([[(GEOMETRY, voxel(mesh_channels(VERTS, FACES, visible=[4096 + 64 + 16 + 5, 64])))]]))
        self.assertEqual(p.data.hidden.tolist(), [False, True, False] + [True] * 3)

    def test_a_wrong_sum_is_a_note(self):
        p = load(with_channel(1, channel(1, 12, words([0, 1, 2, 0, 2, 3], "i"), 0x402, stored=1)))
        self.assertEqual(p.notes, ["1 of its 5 checksums do not match their data"])
        self.assertEqual(len(p.data.loop_starts), 2)

    def test_without_face_data(self):
        p = load(with_channel(6, None))
        self.assertEqual(p.notes, ["2 faces without smoothing groups and material IDs: flat, ID 1"])
        self.assertEqual((p.data.smoothing_groups.tolist(), p.data.material_ids.tolist(), bool(p.data.hidden.any())),
                         ([0, 0], [0, 0], False))

    def test_the_material_id_is_the_second_of_the_two(self):
        p = load(vrmesh([[(GEOMETRY, voxel(mesh_channels(VERTS, FACES, ids=[0, 7], seconds=[4, 3])))]]))
        self.assertEqual((p.data.material_ids.tolist(), p.notes), ([4, 3], []))
        self.assertEqual((p.data.smoothing_groups.tolist(), bool(p.data.hidden.any())), ([1, 1], False))

    def test_a_material_id_out_of_range_is_id_1_with_a_note(self):
        first, last = (voxel(mesh_channels(VERTS, FACES, seconds=ids)) for ids in ([65537, 65535], [-1, 2]))
        p = load(vrmesh([[(GEOMETRY, first), (GEOMETRY, last)]]))
        self.assertEqual(p.data.material_ids.tolist(), [0, 2, 0, 65535])
        self.assertEqual(p.notes, ["2 faces with a material ID outside 0 to 65535: ID 1"])

    def test_a_voxel_of_another_kind_is_left_out_with_a_note(self):
        p = load(vrmesh([[(4, b"hair"), (GEOMETRY, voxel(quad()))]]))
        self.assertEqual(p.notes, ["1 voxels of another kind than a mesh left out"])

    def test_channels_that_are_not_read_are_skipped(self):
        extra = [channel(4, 12, bytes(36), 0x401), channel(7, 12, bytes(48), 0x401, packed=False),
                 channel(12, 1, b"names", 0x404, stored=9), channel(3000, 12, bytes(12))]
        p = load(vrmesh([[(GEOMETRY, voxel(extra + quad()))]]))
        self.assertEqual((p.notes, list(p.data.maps)), ([], [1]))

    def test_the_check_is_asked_for_empty_channels_too(self):
        asked = []
        empty = voxel([channel(cid, 12, b"") for cid in [0, 1] + [1000 + k for k in range(100)]
                       + [2000 + k for k in range(100)]])
        with mock.patch.object(geometry, "CHECK_EVERY", 10):
            load(vrmesh([[(GEOMETRY, voxel(quad())), (GEOMETRY, empty)]]), check=lambda: asked.append(1))
        self.assertGreater(len(asked), 200 // 10)

    def test_the_check_is_asked_during_a_large_mesh(self):
        class Stop(Exception):
            pass

        verts, faces, uvw = grid(200, 200)
        data = vrmesh([[(GEOMETRY, voxel(mesh_channels(verts, faces, maps={1: (uvw, faces)})))]])
        asked = []
        self.assertEqual(len(load(data, check=lambda: asked.append(1)).data.loop_starts), 80000)
        self.assertGreaterEqual(len(asked), 3)

        def stop():
            raise Stop()
        with self.assertRaises(Stop):
            load(data, check=stop)
        asked.clear()
        load(vrmesh([[(GEOMETRY, voxel(quad()))]]), check=lambda: asked.append(1))
        self.assertEqual(asked, [])  # the caller asked just before


def preview_voxels(data):
    """Per frame of a file, {channel id: its bytes} of the preview voxel, decoded from docs/FORMAT.md alone."""
    old = data[:4] == b"vray"
    at, = struct.unpack_from("<Q", data, 4 if old else 11)
    frames = []
    while at < len(data):
        n, = struct.unpack_from("<I", data, at)
        if not n:
            break
        records = [struct.unpack_from("<Q6fI", data, at + 4 + 36 * k) for k in range(n)]
        at += 4 + 36 * n
        (offset, *_box, _flags), = [r for r in records if r[-1] == PREVIEW]
        count, = struct.unpack_from("<I", data, offset)
        heads = [struct.unpack_from("<IIHHI", data, offset + 4 + 16 * k) for k in range(count)]
        pos, found = offset + 4 + 16 * count, {}
        for size, elements, cid, _depends, flags in heads:
            if flags & 0x10:
                packed, = struct.unpack_from("<I", data, pos)
                found[cid] = zlib.decompress(data[pos + 4:pos + 4 + packed])
                pos += 4 + packed
            else:
                found[cid] = data[pos:pos + size * elements]
                pos += size * elements
        frames.append(found)
    return frames


@unittest.skipIf(numpy is None, "numpy missing")
class Previews(unittest.TestCase):
    """read(..., preview=True): V-Ray's own previews against a decode of their own, and written ones."""

    # vertices, faces, the material IDs and how many of the triangles are faces of the whole mesh
    COMMITTED = {"proxies": (36, 12, {1, 4}, 12), "proxy_hidden": (36, 12, {1, 4}, 12),
                 "proxy_frames": (36, 12, set(range(6)), 12), "proxy_old": (36, 12, {0}, 12),
                 "proxy_voxels": (198, 66, {0, 1, 2}, 64), "proxy_cut": (42, 14, {0}, 2)}

    def _refused(self, data, reason, error=None, **options):
        with self.assertRaisesRegex(error or vr.VrmeshError, reason) as caught:
            load(data, preview=True, **options)
        return caught.exception

    def _file(self, channels, write=vrmesh):
        return write([[(GEOMETRY, voxel(quad())), (PREVIEW, voxel(channels))]])

    def test_every_committed_file(self):
        for name, (verts, faces, ids, shared) in self.COMMITTED.items():
            data = file_bytes(name)
            decoded = preview_voxels(data)
            self.assertEqual(len(decoded), 2 if name == "proxy_frames" else 1)
            for frame, want in enumerate(decoded):
                with self.subTest(name, frame=frame):
                    self.assertEqual(sorted(want), [0, 1] if name == "proxy_old" else [0, 1, 6, 8, 12])
                    p = load(data, frame=frame, preview=True)
                    d = p.data
                    self.assertEqual((p.frames, p.notes), (len(decoded), []))
                    self.assertEqual((len(d.positions), len(d.loop_starts)), (verts, faces))
                    self.assertEqual(d.positions.tobytes(), want[0])
                    self.assertEqual(d.loop_vertices.tobytes(), want[1])
                    face_data = list(struct.iter_unpack("<IHHi", want[6])) if 6 in want else [(0, 7, 0, 0)] * faces
                    self.assertEqual(d.material_ids.tolist(), [f[3] for f in face_data])
                    self.assertEqual({f[0] for f in face_data}, {0})  # V-Ray gives a preview no smoothing group
                    self.assertEqual(set(d.material_ids.tolist()), ids)
                    self.assertEqual((d.smoothing_groups.any(), d.hidden.any(), d.maps), (False, False, {}))
                    if 12 in want:
                        self.assertEqual(struct.unpack_from("<2I", want[12], 8), (verts, faces))
                    whole = load(data, frame=frame).data
                    points = {tuple(p) for p in numpy.round(whole.positions, 4).tolist()}
                    self.assertLessEqual({tuple(p) for p in numpy.round(d.positions, 4).tolist()}, points)
                    self.assertEqual(len(self._triangles(d) & self._triangles(whole)), shared)

    @staticmethod
    def _triangles(data):
        """The faces of data as sets of their corners' places, at four decimals."""
        corners = numpy.round(data.positions[data.loop_vertices.reshape(-1, 3)].astype(float), 4) + 0.0
        return {frozenset(map(tuple, face)) for face in corners.tolist()}

    def test_a_preview_that_is_the_whole_mesh_is_3ds_maxs(self):
        """The four files whose preview has every face, against 3ds Max's mesh of the proxy."""
        for name, scene, node, frames in (("proxies", "proxies", "FixtureProxy", 1),
                                          ("proxy_old", "proxy_layouts", "FixtureLayoutOld", 1),
                                          ("proxy_hidden", "proxy_layouts", "FixtureLayoutHidden", 1),
                                          ("proxy_frames", "proxy_voxels", "FixtureVoxFrames", 2)):
            for frame in range(frames):
                want = sidecar(scene)[node, frame]
                left = [([want["verts"][v] for v in f["v"]], f["mat"]) for f in want["faces"]]
                d = load(file_bytes(name), frame=frame, preview=True).data
                for corners, mat in zip(d.positions[d.loop_vertices.reshape(-1, 3)], (d.material_ids + 1).tolist()):
                    same = [k for k, (face, ref) in enumerate(left) if name == "proxy_old" or ref == mat
                            if any(numpy.abs(numpy.roll(face, turn, axis=0) - corners).max() <= POSITION
                                   for turn in range(3))]
                    self.assertEqual(len(same), 1, (name, frame))
                    left.pop(same[0])
                self.assertEqual(left, [], (name, frame))

    def test_what_is_read_of_a_written_one(self):
        """The second ID; neither groups, nor hidden edges, nor a mapping channel, whole or half."""
        channels = mesh_channels(VERTS, FACES, [1, 2], [0, 3], [0, 9], seconds=[4, 3])
        extra = [channel(1001, 12, words([.5] * 9, "f"), 0x401), channel(12, 1, b"names", 0x404, stored=9)]
        p = load(self._file(channels + extra), preview=True)
        self.assertEqual((p.notes, p.frames), ([], 1))
        self.assertEqual(p.data.positions.tolist(), [list(v) for v in VERTS])
        self.assertEqual(p.data.loop_vertices.tolist(), [0, 1, 2, 0, 2, 3])
        self.assertEqual(p.data.material_ids.tolist(), [4, 3])
        self.assertEqual((p.data.smoothing_groups.tolist(), p.data.hidden.any(), p.data.maps), ([0, 0], False, {}))

    def test_without_channel_6_the_first_material_and_no_note(self):
        for write, packed in ((older, False), (vrmesh, True)):
            p = load(self._file(preview_channels(VERTS, FACES, packed=packed), write), preview=True)
            self.assertEqual((p.notes, p.data.material_ids.tolist()), ([], [0, 0]))
            self.assertEqual(p.data.loop_vertices.tolist(), list(range(6)))

    def test_the_frames_own(self):
        moved = [(x + 1, y, z) for x, y, z in VERTS]
        data = vrmesh([[(PREVIEW, voxel(preview_channels(v, FACES, [2, 5]))), (GEOMETRY, voxel(quad()))]
                       for v in (VERTS, moved)])
        for frame, x in ((0, 0), (1, 1)):
            p = load(data, frame=frame, preview=True)
            self.assertEqual((p.frames, p.data.positions[0].tolist()), (2, [x, 0, 0]))
        self._refused(data, "no frame 3: it has 2", frame=2)

    def test_notes(self):
        channels = preview_channels(VERTS, FACES, [65536, -1])
        channels[0] = channel(0, 12, words([c for f in FACES for v in f for c in VERTS[v]], "f"), 0x1, stored=1)
        self.assertEqual(load(self._file(channels), preview=True).notes, [
            "2 faces with a material ID outside 0 to 65535: ID 1", "1 of its 3 checksums do not match their data"])

    def test_no_preview(self):
        self._refused(vrmesh([[(GEOMETRY, voxel(quad())), (4, b"hair")]]), "no preview in its frame")
        self._refused(self._file([]), "a preview voxel without vertices")
        self._refused(self._file(preview_channels(VERTS, FACES)[:1]), "a preview voxel without faces")
        self._refused(self._file(preview_channels([], [])), "no faces")

    def test_a_damaged_one(self):
        good = voxel(preview_channels(VERTS, FACES, [0, 0]))
        for at in (0, HEAD - 1, 1 << 40, (1 << 64) - 1):
            self._refused(vrmesh([[(GEOMETRY, voxel(quad())), (PREVIEW, at)]]), "a voxel at")
        self._refused(vrmesh([[(PREVIEW, good), (PREVIEW, HEAD)]]), "two entries")
        whole = zlib.compress(bytes(72))
        for cid, bad, reason in (
                (1, channel(1, 12, words([0, 1, 2, 3, 4, 6], "i")), "channel 1: an index past its 6 vertices"),
                (1, channel(1, 12, words([0, 1, 2, 3, 4, -1], "i")), "channel 1: an index past its 6 vertices"),
                (0, channel(0, 24, bytes(72)), "elements of 24 bytes"),
                (0, channel(0, 12, bytes(72), count=1 << 31), "cannot come from"),
                (0, channel(0, 12, bytes(72), count=1 << 31, packed=False), "leaves its part"),
                (0, channel(0, 12, bytes(72), stream=zlib.compress(bytes(1 << 20))), "to more than its 72 bytes"),
                (0, channel(0, 12, bytes(72), stream=whole[:-5]), "cut short"),
                (6, channel(6, 12, bytes(12)), "channel 6 has 1 elements for 2 faces")):
            channels = [bad if k == cid else c for k, c in zip((0, 1, 6), preview_channels(VERTS, FACES, [0, 0]))]
            data = self._file(channels)
            self._refused(data, reason)
            self.assertEqual(len(load(data).data.loop_starts), 2)  # the whole mesh is read all the same

    def test_cut_short_anywhere(self):
        for data in (file_bytes("proxies"), file_bytes("proxy_old")):
            for n in range(len(data) - 4):  # without the closing 0 it is a file too
                self.assertRaises(vr.VrmeshError, load, data[:n], preview=True)

    def test_a_changed_byte(self):
        """Seeded: each a mesh or a VrmeshError, never another exception."""
        rng = random.Random(15)
        for write, packed in ((vrmesh, True), (vrmesh, False), (older, False)):
            data = self._file(preview_channels(VERTS, FACES, [0, 1], packed=packed), write)
            for _ in range(3000):
                bad = bytearray(data)
                for _k in range(rng.choice((1, 1, 4))):
                    bad[rng.randrange(len(bad))] = rng.choice((0, 1, 0x7F, 0x80, 0xFF, rng.randrange(256)))
                try:
                    load(bytes(bad), preview=True)
                except vr.VrmeshError:
                    pass

    def test_the_callers_limit_is_met_before_anything_is_unpacked(self):
        data = self._file(preview_channels(VERTS, FACES, [0, 0]))
        p = load(data, max_loops=6, preview=True)
        self.assertEqual(vr.weight(p.data), 6)
        loose = self._file(mesh_channels(VERTS * 5, FACES))
        with mock.patch.object(vr.zlib, "decompressobj", side_effect=AssertionError("unpacked")):
            self._refused(data, "6 vertices, more than the 5 read here", vr.TooLarge, max_loops=5)
            shared = self._file(mesh_channels(VERTS, FACES))
            self._refused(shared, "6 face corners, more than the 5 read here", vr.TooLarge, max_loops=5)
            self._refused(loose, "20 vertices, more than the 6 read here", vr.TooLarge, max_loops=6)
        with mock.patch.object(geometry, "MAX_LOOPS", 5):
            self.assertNotIsInstance(self._refused(data, "6 face corners, more than the 5"), vr.TooLarge)

    def test_the_check_is_asked(self):
        class Stop(Exception):
            pass

        def stop():
            raise Stop()
        verts, faces, _uvw = grid(100, 100)
        data = self._file(mesh_channels(verts, faces))
        with mock.patch.object(geometry, "CHECK_EVERY", 5000):
            with self.assertRaises(Stop):
                load(data, check=stop, preview=True)

    def test_too_little_memory(self):
        with mock.patch.object(vr, "_mesh", side_effect=MemoryError):
            self._refused(self._file(preview_channels(VERTS, FACES)), "does not fit in memory")


@unittest.skipIf(numpy is None, "numpy missing")
class Damaged(unittest.TestCase):
    """Each file refused with VrmeshError, whatever is wrong with it."""

    def _refused(self, data, reason, **options):
        with self.assertRaisesRegex(vr.VrmeshError, reason):
            load(data, **options)

    def test_cut_short_anywhere(self):
        """Refused, but where a voxel table ends: a file without the closing 0 is one, of the frames before the cut."""
        frames, table = [[(GEOMETRY, voxel(quad(packed=False))), (PREVIEW, b"")]] * 2, 4 + 2 * 36
        for data, whole in ((file_bytes("proxies"), {4: 1}), (vrmesh(frames), {4: 2, 4 + table: 1}),
                            (file_bytes("proxy_old"), {}), (older(frames), {table: 1})):
            load(data)
            for n in range(len(data)):
                with self.subTest("%d of %d bytes" % (n, len(data))):
                    if len(data) - n in whole:
                        self.assertEqual(load(data[:n]).frames, whole[len(data) - n])
                    else:
                        self.assertRaises(vr.VrmeshError, load, data[:n])

    def test_a_count_cut_short_behind_the_last_table(self):
        for write in (vrmesh, older):
            for n in (1, 2, 3):
                self._refused(write([[(GEOMETRY, voxel(quad()))]], end=bytes(n)), "ends inside its voxel tables")

    def test_a_changed_byte(self):
        """Seeded: each a mesh or a VrmeshError, never another exception."""
        rng = random.Random(9)
        for write, packed in ((vrmesh, True), (vrmesh, False), (older, False)):
            data = write([[(GEOMETRY, voxel(quad(packed=packed)))] * 2])
            for _ in range(3000):
                bad = bytearray(data)
                for _k in range(rng.choice((1, 1, 4))):
                    bad[rng.randrange(len(bad))] = rng.choice((0, 1, 0x7F, 0x80, 0xFF, rng.randrange(256)))
                try:
                    load(bytes(bad))
                except vr.VrmeshError:
                    pass

    def test_the_error_is_a_max_file_error(self):
        self.assertTrue(issubclass(vr.VrmeshError, errors.MaxFileError))

    def test_not_a_vrmesh(self):
        for data in (b"", b"Ogawa" + bytes(100), b"vrmesh" + bytes([1]) * 100, b"vra"):
            self._refused(data, "not a .vrmesh file of a layout MaxDrop reads")
        self._refused(vrmesh([[(GEOMETRY, voxel(quad()))]], version=0x2001), r"version 0x2001 is not read \(only 0x1000\)")

    def test_a_missing_file(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaisesRegex(vr.VrmeshError, "cannot be read"):
                vr.read(os.path.join(folder, "none.vrmesh"))
            empty = os.path.join(folder, "empty.vrmesh")
            open(empty, "wb").close()
            with self.assertRaisesRegex(vr.VrmeshError, "not a .vrmesh file of a layout MaxDrop reads"):
                vr.read(empty)

    def test_offsets(self):
        good = voxel(quad())
        for at in (0, HEAD - 1, 1 << 40, (1 << 64) - 1):
            self._refused(vrmesh([[(GEOMETRY, good)]], tables=at), "its voxel tables are at")
        for at in (0, HEAD - 1, HEAD + len(good), 1 << 40, (1 << 64) - 1):  # the head, the tables, past the end
            self._refused(vrmesh([[(GEOMETRY, at), (PREVIEW, good)]]), "a voxel at")
        self._refused(vrmesh([[(GEOMETRY, good), (GEOMETRY, HEAD + 4)]]), "overlaps")

    def test_offsets_in_the_older_layout(self):
        """Four bytes are a weak sign: a text can start with them, the offset behind them is then far past its end."""
        good = voxel(quad(packed=False))
        size = len(older([[(GEOMETRY, good)]]))
        for at in (0, OLDER_HEAD - 1, size - 3, size, 1 << 40, (1 << 64) - 1):
            self._refused(older([[(GEOMETRY, good)]], tables=at), "its voxel tables are at %d, outside the file's %d "
                                                                  "bytes" % (at, size))
        self._refused(b"vray settings of this scene, one a line", "its voxel tables are at")
        self._refused(b"vray", "the file ends inside its head")
        for at in (0, OLDER_HEAD - 1, OLDER_HEAD + len(good), 1 << 40, (1 << 64) - 1):
            self._refused(older([[(GEOMETRY, at), (PREVIEW, good)]]), "a voxel at")
        self._refused(older([[(GEOMETRY, good), (GEOMETRY, OLDER_HEAD + 4)]]), "overlaps")

    def test_records_naming_one_voxel(self):
        good = voxel(quad())
        self._refused(vrmesh([[(GEOMETRY, good), (GEOMETRY, HEAD)]]), "two entries")
        self._refused(vrmesh([[(GEOMETRY, good)] + [(GEOMETRY, HEAD)] * 99999]), "100000 voxels in a frame")
        self._refused(vrmesh([[(GEOMETRY, good)] + [(GEOMETRY, HEAD)] * 60000]), "two entries")

    def test_limits(self):
        good = vrmesh([[(GEOMETRY, voxel(quad()))]] * 3)
        with mock.patch.object(vr, "MAX_FRAMES", 2):
            self._refused(good, "more than 2 frames")
        with mock.patch.object(vr, "MAX_CHANNELS", 4):
            self._refused(good, "5 channels in a voxel, more than 4")
        with mock.patch.object(vr, "MAX_FRAME_CHANNELS", 9):
            self._refused(vrmesh([[(GEOMETRY, voxel(quad()))] * 2]), "more than 9 channels in a frame")
        with mock.patch.object(vr, "MAX_VOXELS", 1):
            self._refused(vrmesh([[(GEOMETRY, voxel(quad()))] * 2]), "2 voxels in a frame, more than 1")
        for name, limit, reason in (("MAX_VERTICES", 3, "4 vertices, more than the 3"),
                                    ("MAX_LOOPS", 5, "6 face corners, more than the 5")):
            with mock.patch.object(geometry, name, limit):
                self._refused(good, reason)
        two = {k: (UVW, FACES[:1] * 2) for k in (1, 2)}
        data = vrmesh([[(GEOMETRY, voxel(mesh_channels(VERTS, FACES, maps=two)))]])
        with mock.patch.object(geometry, "MAX_VERTICES", 7):  # the channels count together
            self._refused(data, "8 map vertices, more than the 7")
        with mock.patch.object(geometry, "MAX_LOOPS", 11):
            self._refused(data, "12 map face corners, more than the 11")

    def test_the_callers_corner_limit_is_met_before_anything_is_unpacked(self):
        data = vrmesh([[(GEOMETRY, voxel(quad()))]])
        self.assertEqual(len(load(data, max_loops=6).data.loop_starts), 2)
        with mock.patch.object(vr.zlib, "decompressobj", side_effect=AssertionError("unpacked")):
            self._refused(data, "6 face corners, more than the 5 read here", max_loops=5)
            loose = vrmesh([[(GEOMETRY, voxel(mesh_channels(VERTS * 5, FACES)))]])
            self._refused(loose, "20 vertices, more than the 6 read here", max_loops=6)
            many = {k: (UVW, FACES[:1] * 2) for k in range(9)}
            data = vrmesh([[(GEOMETRY, voxel(mesh_channels(VERTS, FACES, maps=many)))]])
            self._refused(data, "54 map face corners, more than the 48 read here", max_loops=16)
            self._refused(data, "54 map face corners, more than the 51 read here", max_loops=17)
        self.assertEqual(vr.weight(load(data, max_loops=18).data), 18)

    def test_counts(self):
        big = 1 << 31
        self._refused(vrmesh([], end=struct.pack("<I", big)), "%d voxels" % big)
        self._refused(vrmesh([], end=struct.pack("<I", 1000)), "ends inside its voxel tables")
        self._refused(vrmesh([[(GEOMETRY, voxel(quad(), count=big))]]), "%d channels" % big)
        self._refused(vrmesh([[(GEOMETRY, voxel(quad(), count=200))]]), "leaves its part")
        for packed, reason in ((True, "cannot come from"), (False, "leaves its part")):
            for cid in (0, 1, 6, 1001, 2001):
                self._refused(with_channel(cid, channel(cid, 12, bytes(24), count=big, packed=packed)), reason)
            velocity = channel(7, 12, bytes(24), count=big, packed=packed)  # one that is not read
            self._refused(vrmesh([[(GEOMETRY, voxel(quad() + [velocity]))]]), reason)
        self._refused(vrmesh([[(GEOMETRY, voxel([]))]]), "without vertices")
        self._refused(vrmesh([[(PREVIEW, voxel(quad()))]]), "no geometry")
        self._refused(vrmesh([]), "no frame 1: it has 0")
        self._refused(vrmesh([[(GEOMETRY, voxel(mesh_channels([], [])))]]), "no faces")

    def test_a_stream_that_unpacks_to_more_than_its_size(self):
        """The unpacking stops one byte past the declared size, however much the stream holds."""
        flood = zlib.compress(bytes(64 << 20), 9)
        data = with_channel(0, channel(0, 12, bytes(48), 0x401, stream=flood))
        made, unpacker = [], zlib.decompressobj

        class Counting:
            def __init__(self):
                self.d = unpacker()

            def decompress(self, *args):
                out = self.d.decompress(*args)
                made.append(len(out))
                return out

            def __getattr__(self, name):
                return getattr(self.d, name)

        with mock.patch.object(vr.zlib, "decompressobj", Counting):
            self._refused(data, "channel 0 unpacks to more than its 48 bytes")
        self.assertEqual(sum(made), 49)

    def test_streams(self):
        whole = zlib.compress(bytes(48))
        for stream, reason in ((zlib.compress(bytes(36)), "unpacks to 36 bytes, not 48"), (whole[:-5], "cut short"),
                               (b"\x01" * 40, "is damaged"), (whole[:4] + b"\xff\xff" + whole[6:], "is damaged|cut short")):
            self._refused(with_channel(0, channel(0, 12, bytes(48), 0x401, stream=stream)), reason)

    def test_channels(self):
        faces = words([0, 1, 2, 0, 2, 3], "i")
        for bad in (4, -1, 1 << 30):
            self._refused(with_channel(1, channel(1, 12, words([0, 1, 2, 0, 2, bad], "i"), 0x402)),
                          "channel 1: an index past its 4 vertices")
        self._refused(with_channel(2001, channel(2001, 12, words([0, 1, 2, 0, 2, 3], "i"), 0x402)),
                      "channel 2001: an index past its 3 vertices")
        self._refused(with_channel(1, [channel(1, 12, faces)] * 2), "channel 1 twice")
        self._refused(with_channel(1, channel(1, 24, faces)), "elements of 24 bytes")
        self._refused(with_channel(6, channel(6, 12, bytes(12))), "channel 6 has 1 elements for 2 faces")
        self._refused(with_channel(2001, channel(2001, 12, bytes(12))), "channel 2001 has 1 elements for 2 faces")
        self._refused(with_channel(1001, None), "mapping channel 1 has only one of its two parts")
        self._refused(with_channel(2001, None), "mapping channel 1 has only one of its two parts")
        self._refused(with_channel(1, None), "without faces")

    def test_too_little_memory(self):
        with mock.patch.object(vr, "_mesh", side_effect=MemoryError):
            self._refused(vrmesh([[(GEOMETRY, voxel(quad()))]]), "does not fit in memory")


if __name__ == "__main__":
    unittest.main()
