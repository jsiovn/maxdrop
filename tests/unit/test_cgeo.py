# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests of maxdrop/reader/cgeo.py: no Blender. The committed .cgeo against 3ds Max's own meshes (the sidecar
tests/fixtures/corona_proxy.mesh.jsonl), files written by cgeo_support, and damaged ones: each a CgeoError.

    python -I -m unittest discover tests
"""
import importlib
import io
import json
import os
import random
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
from maxdrop_unit_tests.cgeo_support import block, BOX, cgeo, head, MESH, mesh, POINTS  # noqa: E402 (after the loader)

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
cg = importlib.import_module(_PKG + ".reader.cgeo")
geometry = importlib.import_module(_PKG + ".reader.geometry")
errors = importlib.import_module(_PKG + ".reader.errors")
vrmesh = importlib.import_module(_PKG + ".reader.vrmesh")

POSITION = 1e-4  # the sidecar has 6 significant digits
POINT_CLOUD = "its point cloud, what the viewport shows, is not read"
VERTS = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)]
FACES = [(0, 1, 2), (0, 2, 3)]
UVW = [(0, 0, 0), (1, 0, 0), (1, 1, 0)]
MAPS = {1: (UVW, [(0, 1, 2), (0, 2, 1)])}


def load(data, **options):
    return cg.read_stream(io.BytesIO(data), len(data), **options)


def quad(**options):
    """The unpacked mesh of a square with mapping channel 1."""
    return mesh(VERTS, FACES, **{"maps": MAPS, **options})


def one(data, **options):
    """The file whose only snapshot has the one mesh block of the unpacked data."""
    return cgeo([block(MESH, data)], **options)


def counting(made):
    """A zlib.decompressobj that appends to made the length of every piece it gives."""
    unpacker = zlib.decompressobj

    class Counting:
        def __init__(self):
            self.d = unpacker()

        def decompress(self, *args):
            out = self.d.decompress(*args)
            made.append(len(out))
            return out

        def __getattr__(self, name):
            return getattr(self.d, name)
    return mock.patch.object(cg.zlib, "decompressobj", Counting)


@unittest.skipIf(numpy is None, "numpy missing")
class Fixture(unittest.TestCase):
    """Corona's own file, face by face and in 3ds Max's order."""

    def setUp(self):
        self.p = cg.read(os.path.join(FIXTURES, "corona_proxy.cgeo"))
        with open(os.path.join(FIXTURES, "corona_proxy.mesh.jsonl"), encoding="utf-8") as f:
            self.lines = {d["name"]: d for d in map(json.loads, f) if "verts" in d}

    def test_every_mesh_of_the_sidecar(self):
        self.assertEqual(len(self.lines), 7)
        d = self.p.data
        corners = d.loop_vertices.reshape(-1, 3)
        sizes = {"FixtureGeoSource": 1, "FixtureGeoMillimeters": 1, "FixtureGeoInches": 25.4}
        for name, want in self.lines.items():
            faces = want["faces"]
            numpy.testing.assert_allclose(d.positions * sizes.get(name, 10), want["verts"], atol=1e-3, err_msg=name)
            self.assertEqual(corners.tolist(), [f["v"] for f in faces], name)
            self.assertEqual((d.material_ids + 1).tolist(), [f["mat"] for f in faces], name)
            self.assertEqual((~d.hidden).reshape(-1, 3).astype(int).tolist(), [f["vis"] for f in faces], name)
            self.assertEqual(sorted(d.maps), [1, 3])
            for k, key in ((1, "uv"), (3, "uv3")):
                mc = d.maps[k]
                numpy.testing.assert_allclose(mc.uvw[mc.indices].reshape(-1, 3, 3), [f[key] for f in faces], atol=1e-5)

    def test_the_normals_are_the_sources(self):
        want = [f["n"] for f in self.lines["FixtureGeoSource"]["faces"]]
        self.assertEqual(len(self.p.normals), 18)
        numpy.testing.assert_allclose(self.p.normals[self.p.corners].reshape(-1, 3, 3), want, atol=1e-5)

    def test_the_rest(self):
        p, d = self.p, self.p.data
        self.assertEqual((p.unit, p.frames, p.notes), (0.01, 1, [POINT_CLOUD]))
        self.assertEqual(d.smoothing_groups.tolist(), [1] * 12)
        self.assertEqual(d.loop_starts.tolist(), list(range(0, 36, 3)))
        self.assertEqual((d.positions.dtype, d.loop_vertices.dtype, d.loop_starts.dtype, d.smoothing_groups.dtype,
                          d.material_ids.dtype, d.hidden.dtype, p.normals.dtype, p.corners.dtype),
                         (numpy.float32, numpy.int32, numpy.int32, numpy.uint32, numpy.uint16, bool, numpy.float32,
                          numpy.int32))


@unittest.skipIf(numpy is None, "numpy missing")
class Written(unittest.TestCase):
    def test_a_mesh(self):
        p = load(one(quad(normals=[(0, 0, 1), (0, 1, 0)], corners=[(0, 1, 0), (1, 1, 1)], ids=[4, 65535],
                          visible=[3, 4], maps={0: (UVW, FACES[:1] * 2), 3: ([(.5, 2, 3)], [(0, 0, 0)] * 2)})))
        d = p.data
        self.assertEqual((d.positions.tolist(), d.loop_vertices.tolist()),
                         ([list(v) for v in VERTS], [0, 1, 2, 0, 2, 3]))
        self.assertEqual((p.normals.tolist(), p.corners.tolist()), ([[0, 0, 1], [0, 1, 0]], [0, 1, 0, 1, 1, 1]))
        self.assertEqual(d.material_ids.tolist(), [4, 65535])
        self.assertEqual(d.hidden.tolist(), [False, False, True, True, True, False])
        self.assertEqual(sorted(d.maps), [0, 3])  # 1 and 2 have a count of 0
        self.assertEqual((d.maps[3].channel, d.maps[3].uvw.tolist(), d.maps[3].indices.tolist()),
                         (3, [[.5, 2, 3]], [0] * 6))
        self.assertEqual((p.frames, p.notes), (1, []))

    def test_without_a_mapping_channel(self):
        self.assertEqual(load(one(mesh(VERTS, FACES))).data.maps, {})

    def test_two_snapshots(self):
        shifted = [(x + 1, y, z) for x, y, z in VERTS]
        data = cgeo([block(MESH, mesh(v, FACES)) for v in (VERTS, shifted)])
        self.assertEqual([load(data, frame=k).data.positions[0].tolist() for k in (0, 1)], [[0, 0, 0], [1, 0, 0]])
        self.assertEqual(load(data).frames, 2)
        for frame in (2, -1):
            with self.assertRaisesRegex(cg.CgeoError, "no snapshot %d: it has 2" % (frame + 1)):
                load(data, frame=frame)

    def test_a_later_snapshot_in_another_form(self):
        data = cgeo([block(MESH, quad()), block(MESH, b"\0" + bytes(200))])
        self.assertEqual(load(data).frames, 2)
        with self.assertRaisesRegex(cg.CgeoError, "does not hold a whole mesh"):
            load(data, frame=1)

    def test_blocks_that_are_not_read(self):
        """None of them is unpacked: their bytes are no zlib stream."""
        junk = [block(tag, b"", stream=b"no stream") for tag in (BOX, b"new1", b"new2")]
        p = load(cgeo([junk[0] + junk[1] + block(MESH, quad()) + junk[2]]))
        self.assertEqual(p.notes, ["2 blocks of an unknown kind left out"])
        p = load(cgeo([block(MESH, quad()) + block(POINTS, b"", stream=b"no stream")]))
        self.assertEqual(p.notes, [POINT_CLOUD])

    def test_hair(self):
        data = one(quad(hair=2, tail=b"h" * 1000))
        p = load(data)
        self.assertEqual((p.notes, len(p.data.loop_starts)), (["its hair is not read"], 2))
        with mock.patch.object(cg, "MAX_HAIR", 1000):
            load(data)
        with mock.patch.object(cg, "MAX_HAIR", 999), self.assertRaisesRegex(cg.CgeoError, "longer than its counts"):
            load(data)

    def test_units(self):
        for scale, meters in ((b"0.1", .01), (b"0.0399999991", .025), (b"1", .001), (b"1e-06", 1000.0), (b"5.", .0002)):
            self.assertAlmostEqual(load(one(quad(), scale=scale)).unit / meters, 1.0, 12, scale)

    def test_the_check_is_asked_during_a_large_mesh(self):
        class Stop(Exception):
            pass

        def stop():
            raise Stop()
        n = 60000
        verts = numpy.random.default_rng(1).random((3 * n, 3))
        faces = numpy.arange(3 * n).reshape(-1, 3)
        data = one(mesh(verts, faces, verts[:1], 0 * faces, maps={1: (verts, faces)}))
        asked = []
        p = load(data, check=lambda: asked.append(1))
        self.assertGreaterEqual(len(asked), 5)
        self.assertEqual(p.data.loop_vertices.tolist(), list(range(3 * n)))  # the faces come in several pieces
        numpy.testing.assert_array_equal(p.data.maps[1].uvw, verts.astype("<f4"))
        with self.assertRaises(Stop):
            load(data, check=stop)
        asked.clear()
        load(one(quad()), check=lambda: asked.append(1))
        self.assertEqual(asked, [])  # the caller asked just before


@unittest.skipIf(numpy is None, "numpy missing")
class Damaged(unittest.TestCase):
    """Each file refused with CgeoError, whatever is wrong with it."""

    def _refused(self, data, reason, **options):
        with self.assertRaisesRegex(cg.CgeoError, reason):
            load(data, **options)

    def test_cut_short_anywhere(self):
        """A file of one snapshot; of a file of two, the last one when it is asked for."""
        with open(os.path.join(FIXTURES, "corona_proxy.cgeo"), "rb") as f:
            files = [(f.read(), 0), (one(quad()), 0), (cgeo([block(MESH, quad())] * 2), 1)]
        for data, frame in files:
            load(data, frame=frame)
            for n in range(len(data)):
                with self.assertRaises(cg.CgeoError, msg="%d of %d bytes" % (n, len(data))):
                    load(data[:n], frame=frame)

    def test_a_mesh_cut_short_anywhere_in_a_whole_stream(self):
        data = quad()
        for n in range(len(data)):
            self._refused(one(data[:n]), "shorter than its counts say|cannot come from")

    def test_a_changed_byte(self):
        """Seeded: each a mesh or a CgeoError, never another exception; in the file and in its unpacked mesh."""
        rng = random.Random(14)

        def changed(data):
            bad = bytearray(data)
            for _k in range(rng.choice((1, 1, 4))):
                bad[rng.randrange(len(bad))] = rng.choice((0, 1, 0x7F, 0x80, 0xFF, rng.randrange(256)))
            return bytes(bad)
        whole, unpacked = one(quad()), quad(hair=1, tail=b"hair")
        for k in range(6000):
            try:
                load(changed(whole) if k % 2 else one(changed(unpacked)))
            except cg.CgeoError:
                pass

    def test_the_error_is_a_max_file_error(self):
        self.assertTrue(issubclass(cg.CgeoError, errors.MaxFileError))

    def test_a_missing_file(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaisesRegex(cg.CgeoError, "cannot be read"):
                cg.read(os.path.join(folder, "none.cgeo"))
            empty = os.path.join(folder, "empty.cgeo")
            open(empty, "wb").close()
            with self.assertRaisesRegex(cg.CgeoError, "not a .cgeo file"):
                cg.read(empty)

    def test_the_head(self):
        self._refused(b"vrmesh\0" + bytes(100), "not a .cgeo file")
        for version in (b"7", b"9"):
            self._refused(one(quad(), version=version), r"version %s is not read \(only 8\)" % version.decode())
        for key in ("Version", "Scale", "Animation snapshot count"):
            self._refused(one(quad(), drop=key.encode()), "no %s line" % key)
            self._refused(one(quad(), extra=[key.encode() + b": 1"]), "more than one %s line" % key)
        for scale in (b"", b"0", b"-0.1", b"nan", b"inf", b"0,1", b"1e999", b"1e-999", b"1e-312", b"0x1", b"1 1"):
            self._refused(one(quad(), scale=scale), "its Scale is not a usable number")
        for version in (b"", b"eight", b"-8", b"8" * 5000):
            self._refused(one(quad(), version=version), "its Version is not a usable number")
        for length in (1 << 31, (1 << 32) - 1):
            self._refused(one(quad(), length=length), "longer than the file")
        self._refused(one(quad(), extra=[b"x" * cg.MAX_HEAD]), "a head of")

    def test_names_of_the_scene_are_not_taken_for_keys(self):
        p = load(one(quad(), extra=[b"Original material name: Scale: 7", b" Version: 3", b"Scale 9", b"\xff\xfe\r\0"]))
        self.assertEqual((p.unit, p.notes), (.01, []))

    def test_snapshots(self):
        good = block(MESH, quad())
        self._refused(cgeo([good], text=head(0)), "0 snapshots")
        self._refused(cgeo([good], text=head(cg.MAX_SNAPSHOTS + 1)), "65537 snapshots")
        self._refused(cgeo([good], text=head(cg.MAX_SNAPSHOTS)), "ends inside its snapshot offsets")
        self._refused(cgeo([good], text=head(2)), "offsets are damaged|ends inside")
        self._refused(cgeo([good, good], text=head(1)), "offsets are damaged")
        self._refused(cgeo([good], tags=(b"\xa1\xcc\xd0\xfb", b"\x23\xac\x80\xe5")), "offsets are damaged")
        size = len(cgeo([good]))
        for at in (0, 200, size, 1 << 40, (1 << 64) - 1):
            self._refused(cgeo([good], offsets=[at]), "a snapshot at %d, outside" % at)
            self._refused(cgeo([good, good], offsets=[None, at if at != size else 1 << 32]), "outside")
        self._refused(cgeo([good], offsets=[size - 8]), "no snapshot at")
        self._refused(cgeo([good], start=b"\0\xef\xcd\xa4"), "no snapshot at")

    def test_several_offsets_may_name_one_snapshot(self):
        good = block(MESH, quad())
        at = len(cgeo([good, good])) - 2 * len(good) - 4 * 3
        data = cgeo([good, good], offsets=[at, at])
        self.assertEqual(len(load(data, frame=1).data.loop_starts), 2)

    def test_blocks(self):
        good = block(MESH, quad())
        for length in (len(good), 1 << 32, 1 << 63, (1 << 64) - 1):
            self._refused(cgeo([block(MESH, quad(), length=length)]), "longer than the rest of the file")
            self._refused(cgeo([block(b"new1", b"", length=length) + good]), "longer than the rest of the file")
        self._refused(cgeo([block(BOX, bytes(24))]), "no mesh in its snapshot")
        self._refused(cgeo([good * 2]), "two meshes")
        many = block(b"new1", b"") * (cg.MAX_BLOCKS - 1)
        load(cgeo([many + good]))
        self._refused(cgeo([many + good + block(b"new1", b"")]), "more than 256 blocks")
        self._refused(cgeo([good], end=b"\x11\xba\xd3\xff"), "ends inside its snapshots")

    def test_counts(self):
        """Nothing past the five counts is unpacked for them."""
        made = []
        with counting(made):
            for k, what in ((0, "vertices"), (1, "normals"), (3, "face corners")):
                for big in (1 << 31, (1 << 32) - 1):
                    counts = [4, 1, 2, 2, 0]
                    counts[k] = big
                    self._refused(one(quad(counts=counts)), "%d %s, more than" % (big * (3 if k == 3 else 1), what))
                counts[k] = 1 << 25
                self._refused(one(quad(counts=counts)), "cannot come from")
            self._refused(one(quad(counts=(4, 1, 1 << 31, 2, 0))), "mapping channels, more than 256")
            self._refused(one(quad(counts=(4, 1, 2, 0, 0))), "no faces")
            self._refused(one(quad(lead=0)), "does not hold a whole mesh")
        self.assertEqual(set(made), {21})
        self._refused(one(quad(channels={1: 1 << 31})), "%d map vertices and normals, more than" % ((1 << 31) + 1))
        self._refused(one(quad(channels={1: 1 << 25})), "shorter than its counts say")

    def test_counts_that_do_not_fit_their_arrays(self):
        for counts in ((3, 1, 2, 2, 0), (4, 2, 2, 2, 0), (4, 1, 1, 2, 0), (4, 1, 2, 1, 0), (4, 1, 3, 2, 0)):
            self._refused(one(quad(counts=counts)), "damaged|shorter|longer|past its|more than")
        self._refused(one(quad(tail=b"\0")), "longer than its counts say")

    def test_the_callers_corner_limit(self):
        self.assertEqual(len(load(one(quad()), max_loops=6).data.loop_starts), 2)

        def past(data, reason, max_loops):
            with self.assertRaisesRegex(cg.TooLarge, reason):
                load(data, max_loops=max_loops)
        made = []
        with counting(made):
            past(one(quad()), "6 face corners, more than the 5 read here", 5)
            past(one(mesh(VERTS * 5, FACES)), "20 vertices, more than the 6 read here", 6)
            past(one(mesh(VERTS, FACES, [(0, 0, 1)] * 7, FACES)), "7 normals, more than the 6 read here", 6)
        self.assertEqual(set(made), {21})  # before an array is unpacked
        data = one(quad(maps={k: (UVW, FACES[:1] * 2) for k in range(4)}))
        past(data, "24 map face corners, more than the 21 read here", 7)
        load(data, max_loops=8)
        past(one(quad(maps={1: (UVW * 7, FACES)})), "22 map vertices and normals, more than the 18 read here", 6)
        apart = one(mesh(VERTS * 2, FACES * 2, [(0, 0, 1)] * 12, FACES * 2, maps={1: (UVW * 8 + UVW[:1], FACES * 2)}))
        past(apart, "37 map vertices and normals, more than the 36 read here", 12)  # 25 and 12
        found = load(apart, max_loops=13)
        self.assertEqual(vrmesh.weight(found.data), 12)
        self.assertEqual(vrmesh.weight(found.data, len(found.normals)), 13)

    def test_the_readers_limits(self):
        for name, limit, reason in (("MAX_VERTICES", 3, "4 vertices, more than the 3"),
                                    ("MAX_LOOPS", 5, "6 face corners, more than the 5")):
            with mock.patch.object(geometry, name, limit), self.assertRaisesRegex(cg.CgeoError, reason) as caught:
                load(one(quad()))
            self.assertNotIsInstance(caught.exception, cg.TooLarge)

    def test_a_stream_that_unpacks_to_more_than_its_counts(self):
        """The unpacking stops one byte past what the counts allow, however much the stream holds."""
        whole, made = quad(), []
        with counting(made):
            self._refused(one(whole + bytes(64 << 20)), "longer than its counts say")
        self.assertEqual(sum(made), len(whole) + 1)

    def test_hair_without_end(self):
        whole, made = quad(hair=1), []
        with counting(made), mock.patch.object(cg, "MAX_HAIR", 1 << 20):
            self._refused(one(whole + bytes(64 << 20)), "longer than its counts say")
        self.assertEqual(sum(made), len(whole) + (1 << 20) + 1)

    def test_streams(self):
        whole = zlib.compress(quad())
        for stream, reason in ((whole[:-5], "cut short"), (b"", "cut short"), (b"\x01" * 40, "is damaged"),
                               (whole[:-4] + b"\0\0\0\0", "is damaged")):
            self._refused(cgeo([block(MESH, b"", stream=stream)]), reason)

    def test_indices(self):
        for bad in (4, 1 << 31, (1 << 32) - 1):
            self._refused(one(mesh(VERTS, [(0, 1, 2), (0, 2, bad)])), "index past its 4 vertices")
        self._refused(one(quad(normals=[(0, 0, 1)] * 2, corners=[(0, 1, 2)] * 2)), "index past its 2 normals")
        self._refused(one(quad(normals=[], corners=[(0, 0, 0)] * 2)), "index past its 0 normals")
        self._refused(one(quad(maps={1: (UVW, [(0, 1, 2), (0, 1, 3)])})), "past its 3 vertices of mapping channel 1")

    def test_the_tags_between_the_arrays(self):
        data = quad()
        for tag in ("cc42c342", "b0060bb0", "ca04acca", "66e56f5d"):
            at = data.index(bytes.fromhex(tag))
            self._refused(one(data[:at] + b"\0" + data[at + 1:]), "does not end where its count says")

    def test_too_little_memory(self):
        with mock.patch.object(cg, "_mesh", side_effect=MemoryError):
            self._refused(one(quad()), "does not fit in memory")


if __name__ == "__main__":
    unittest.main()
