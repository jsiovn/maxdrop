# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests of maxdrop/reader/assets.py: the asset table on synthetic FileAssetMetaData2 / 3 streams (layout,
damaged and hostile input), and on the committed fixtures, where every Bitmap's file equals the file name 3ds Max
reports in the oracle. No Blender.

    python -I -m unittest discover tests
"""
import glob
import importlib
import json
import os
import struct
import sys
import types
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FIXTURE_DIR = os.path.join(ROOT, "tests", "fixtures")
FIXTURES = sorted(glob.glob(os.path.join(FIXTURE_DIR, "*.max")))
ASSET_COUNTS = {"vray_maps": 7, "standard_physical": 1, "texmap_rules": 22, "corona_maps": 13, "corona_layered": 1,
                "corona_light": 3, "vray_texmaps": 12, "texmap_wrappers": 17,
                "falloff_curve": 2,
                "corona_mix_blends": 1,
                "layered": 3,
                "displacement_vray": 1, "displacement_vray_dense": 1,  # one image, one record for all their Bitmaps
                "displacement_corona": 1, "displacement_corona_dense": 1,  # the same, a CoronaBitmap among them
                "realworld_maps": 1}  # the same, a VRayBitmap and CoronaBitmaps among them
# no other fixture's material names a file
# maps a modifier holds, which the oracle does not list: {fixture: how many are Bitmaps or CoronaBitmaps}
MODIFIER_BITMAPS = {"displacement_vray": 22, "displacement_vray_dense": 1, "displacement_corona": 11,
                    "displacement_corona_dense": 1}
# {fixture: how many more maps name a file than it has records}: realworld_maps' ten maps of one
# image, environment_wrapped's two
SHARED_FILES = {"realworld_maps": 9, "environment_wrapped": 1}
# files no material names: lights_photometric's web and IES file (one asset for both)
LIGHT_ASSETS = {"lights_photometric": [("Photometric", "fixture_web.ies")],
                "corona_lights": [("Photometric", "fixture_crn.ies")],  # corona_lights: a CoronaLight's IES file
                # a Corona proxy's file, and one record for the two VRayProxy nodes that name the same file
                "proxies": [("ExternalLink", "proxies.cgeo"), ("ExternalLink", "proxies.vrmesh")],
                # proxy_voxels: one record per file its ten VRayProxy nodes name, found or not
                "proxy_voxels": [("ExternalLink", "fixture_missing.abc"), ("ExternalLink", "fixture_missing.vrmesh"),
                                 ("ExternalLink", "proxy_cut.vrmesh"), ("ExternalLink", "proxy_frames.vrmesh"),
                                 ("ExternalLink", "proxy_voxels.vrmesh")],
                "corona_proxy": [("ExternalLink", "corona_proxy.cgeo")],  # one record for its six proxies
                "proxy_layouts": [("ExternalLink", "proxy_hidden.vrmesh"), ("ExternalLink", "proxy_old.vrmesh")]}
# images no material names: vray_dome's dome texture
DOME_ASSETS = {"vray_dome": [("Bitmap", "fixture_dome.png")],
               # environment: its environment map and V-Ray's GI environment map
               "environment": [("Bitmap", "fixture_env.png"), ("Bitmap", "fixture_env_gi.png")],
               "environment_owner": [("Bitmap", "fixture_sky.png")],  # environment_owner: its Skylight's map
               "environment_vray_map": [("Bitmap", "fixture_dome.png")],  # its environment map
               # one record for the environment map's Bitmap and the one of V-Ray's GI override
               "environment_wrapped": [("Bitmap", "fixture_dome.png")]}


_PKG = "maxdrop_convert_test"  # the package the convert tests make: maxdrop/__init__.py (bpy) never runs
if _PKG not in sys.modules:
    _pkg = types.ModuleType(_PKG)
    _pkg.__path__ = [os.path.join(ROOT, "maxdrop")]
    sys.modules[_PKG] = _pkg
_TESTS = "maxdrop_unit_tests"  # tests/unit as a package: its files share their support modules, alone or under discover
if _TESTS not in sys.modules:
    _tests = types.ModuleType(_TESTS)
    _tests.__path__ = [os.path.dirname(os.path.abspath(__file__))]
    sys.modules[_TESTS] = _tests
from maxdrop_unit_tests.parity_support import graph_roots  # noqa: E402 (after the loader)
# assets.py imports ..pathnames: the reader needs its parent package
cfb = importlib.import_module(_PKG + ".reader.cfb")
classids = importlib.import_module(_PKG + ".reader.classids")
scene = importlib.import_module(_PKG + ".reader.scene")
pblock = importlib.import_module(_PKG + ".reader.pblock")
materials = importlib.import_module(_PKG + ".reader.materials")
modifiers = importlib.import_module(_PKG + ".reader.modifiers")
assets = importlib.import_module(_PKG + ".reader.assets")
AssetTable, AssetEntry = assets.AssetTable, assets.AssetEntry
FILE_PARAMS = {"fileName": (classids.BITMAP_TEX, assets.BITMAP_FILE),
               "filename": (classids.CORONA_BITMAP, assets.CORONA_BITMAP_FILE),
               "HDRIMapName": (classids.VRAY_BITMAP, assets.VRAY_BITMAP_FILE)}  # oracle name -> class, param id


def _modifier_maps(s):
    """The maps the scene's modifiers hold, each once."""
    reader, out = modifiers.Modifiers(s), []
    for i in s.walk():
        for m in reader.stack(s.node(i)).modifiers:
            for _slot, block in sorted(m.blocks.items()):
                out.extend(v.index for p in block if p.base_type == pblock.TEXMAP for v in p.values
                           if v.index is not None and v.index not in out)
    return out


def wstr(text):
    units = text.encode("utf-16-le")
    return struct.pack("<I", len(units) // 2) + units + b"\0\0"


def record(guid, kind, path, resolved=None):
    out = guid + wstr(kind) + wstr(path)
    return out if resolved is None else out + wstr(resolved)


G1, G2, G3 = bytes(range(16)), bytes(range(16, 32)), bytes(range(32, 48))


class LayoutTest(unittest.TestCase):
    def test_v3_records(self):
        data = record(G1, "Bitmap", "wood.jpg", r"D:\maps\wood.jpg") + record(G2, "Photometric", r"C:\ies\a.ies", "")
        t = AssetTable.parse(data, 3)
        self.assertEqual(t.issues, [])
        self.assertEqual(len(t), 2)
        self.assertEqual(t.get(G1), AssetEntry(G1, "Bitmap", "wood.jpg", r"D:\maps\wood.jpg"))
        self.assertEqual(t.get(G2).type, "Photometric")
        self.assertEqual(t.get(G2).name, "a.ies")
        self.assertEqual([e.guid for e in t], [G1, G2])

    def test_v2_records(self):
        t = AssetTable.parse(record(G1, "Bitmap", "a.png") + record(G2, "Bitmap", "maps/b.png"), 2)
        self.assertEqual(t.issues, [])
        self.assertEqual(t.get(G2), AssetEntry(G2, "Bitmap", "maps/b.png", ""))
        self.assertEqual(t.get(G2).name, "b.png")

    def test_empty_stream(self):
        t = AssetTable.parse(b"", 3)
        self.assertEqual((len(t), t.issues), (0, []))

    def test_name_falls_back_to_the_resolved_path(self):
        self.assertEqual(AssetEntry(G1, "Bitmap", "", r"C:\x\y.tga").name, "y.tga")
        self.assertEqual(AssetEntry(G1, "Bitmap", r"\\host\share\z.jpg", "").name, "z.jpg")
        self.assertEqual(AssetEntry(G1, "Bitmap", "", "").name, "")

    def test_get_takes_an_asset_value(self):
        t = AssetTable.parse(record(G1, "Bitmap", "a.png", ""), 3)
        self.assertEqual(t.get(pblock.Asset(G1)).path, "a.png")
        self.assertEqual(t.entry(pblock.Asset(G1)).path, "a.png")
        self.assertIsNone(t.entry(G1))  # raw bytes are not a parameter's asset value
        self.assertIsNone(t.entry(pblock.Reference(3)))
        self.assertIsNone(t.get(G2))

    def test_strings_must_be_two_or_three(self):
        with self.assertRaises(ValueError):
            AssetTable.parse(b"", 4)


class DamagedTest(unittest.TestCase):
    def test_count_past_the_end_keeps_the_records_before(self):
        good = record(G1, "Bitmap", "a.png", "")
        bad = G2 + wstr("Bitmap") + struct.pack("<I", 500) + "b.png".encode("utf-16-le")
        t = AssetTable.parse(good + bad, 3)
        self.assertEqual([e.guid for e in t], [G1])
        self.assertEqual(len(t.issues), 1)
        self.assertIn("leaves the stream", t.issues[0])

    def test_missing_nul(self):
        bad = G1 + struct.pack("<I", 1) + "ab".encode("utf-16-le")
        t = AssetTable.parse(bad + record(G2, "Bitmap", "x", ""), 3)
        self.assertEqual(len(t), 0)
        self.assertIn("NUL", t.issues[0])

    def test_short_guid(self):
        t = AssetTable.parse(record(G1, "Bitmap", "a", "") + b"\x01\x02", 3)
        self.assertEqual(len(t), 1)
        self.assertIn("asset id", t.issues[0])

    def test_over_long_string(self):
        bad = G1 + struct.pack("<I", assets.MAX_STRING + 1) + b"\0" * 64
        t = AssetTable.parse(bad, 3)
        self.assertEqual(len(t), 0)
        self.assertIn("longer than", t.issues[0])

    def test_repeated_id_keeps_the_first(self):
        t = AssetTable.parse(record(G1, "Bitmap", "first.png", "") + record(G1, "Bitmap", "second.png", ""), 3)
        self.assertEqual(t.get(G1).path, "first.png")
        self.assertIn("twice", t.issues[0])

    def test_too_many_records_keep_the_first_ones(self):
        three = [record(g, "Bitmap", "a.png", "") for g in (G1, G2, G3)]
        repeated = record(G1, "Bitmap", "a.png", "")
        with mock.patch.object(assets, "MAX_RECORDS", 2, create=True):
            full = AssetTable.parse(b"".join(three[:2]), 3)
            over = AssetTable.parse(b"".join(three), 3)
            twice = AssetTable.parse(repeated * 50, 3)
        self.assertEqual(([e.guid for e in full], full.issues), ([G1, G2], []))
        self.assertEqual([e.guid for e in over], [G1, G2])
        self.assertEqual(over.issues,
                         ["asset record 2: past the limit of 2 records; the records after it are not read"])
        self.assertEqual((len(twice), len(twice.issues)), (1, 2))  # the limit, and one id listed twice

    def test_wrong_layout_is_an_issue_not_an_exception(self):
        # a v2 stream read as v3: the third string swallows the next record's id
        data = record(G1, "Bitmap", "a.png") + record(G2, "Bitmap", "b.png") + record(G3, "Bitmap", "c.png")
        t = AssetTable.parse(data, 3)
        self.assertLess(len(t), 3)
        self.assertTrue(t.issues)

    def test_bad_utf16_is_replaced(self):
        data = G1 + wstr("Bitmap") + struct.pack("<I", 1) + b"\x00\xd8" + b"\0\0" + wstr("")
        t = AssetTable.parse(data, 3)
        self.assertEqual(t.get(G1).path, "\ufffd")

    def test_oversized_stream_is_not_read(self):
        old = assets.MAX_STREAM
        assets.MAX_STREAM = 10
        try:
            t = AssetTable.parse(record(G1, "Bitmap", "a.png", ""), 3)
        finally:
            assets.MAX_STREAM = old
        self.assertEqual(len(t), 0)
        self.assertIn("larger than", t.issues[0])


def _oracle(path):
    with open(path[:-len(".max")] + ".oracle.json", encoding="ascii") as f:
        return json.load(f)


def _cid(hex_pair):
    return tuple(int(h, 16) for h in hex_pair)


def _oracle_file_names(oracle):
    """{(class id, name): file name} of every Bitmap and CoronaBitmap in the oracle's material graph."""
    out = {}
    for e in oracle["material_graph"]:
        for b in e["blocks"]:
            for p in b.get("params", ()):
                # get(): procedurals' Gradient Ramp has old ParamBlock params, unnamed in the oracle
                cls = FILE_PARAMS.get(p.get("name"), (None,))[0]
                if cls is not None and _cid(e["class_id"]) == tuple(cls):
                    out[(_cid(e["class_id"]), e["name"])] = p["value"]
    return out


class FakeFile:
    """A compound file with the given streams (bytes, or an exception that open raises)."""

    def __init__(self, streams):
        self.streams, self.read_called = streams, False

    def exists(self, name):
        return name in self.streams

    def open(self, name, max_size=None):
        value = self.streams[name]
        if isinstance(value, Exception):
            raise value
        outer = self

        class Stream:
            def __len__(self):
                return len(value)

            def read(self):
                outer.read_called = True
                return value
        return Stream()


class FixtureTest(unittest.TestCase):
    def test_every_fixture(self):
        checked = 0
        for path in FIXTURES:
            name = os.path.basename(path)[:-4]
            with self.subTest(name), cfb.CompoundFile(path) as cf:
                t = AssetTable.from_file(cf)
                self.assertEqual(t.issues, [])
                self.assertEqual(t.stream, "FileAssetMetaData3")
                self.assertEqual(len(t), ASSET_COUNTS.get(name, 0) + len(LIGHT_ASSETS.get(name, ()))
                                 + len(DOME_ASSETS.get(name, ())))
                if name in DOME_ASSETS:
                    self.assertEqual(sorted((e.type, e.path) for e in t), DOME_ASSETS[name])
                others = sorted((e.type, e.path) for e in t if e.type != "Bitmap")
                self.assertEqual(others, LIGHT_ASSETS.get(name, []))
                oracle = _oracle(path)
                expected = _oracle_file_names(oracle)
                s = scene.Scene.from_file(cf)
                g = materials.MaterialGraph(s)
                found = {}
                for i in g.walk(graph_roots(s, oracle)):
                    m = g.get(i)
                    entry = assets.bitmap_file(t, m)
                    if entry is not None:
                        found[(tuple(m.class_id), m.name)] = entry.name
                        self.assertEqual(entry.type, "Bitmap")
                        pid = next(p for c, p in FILE_PARAMS.values() if tuple(c) == tuple(m.class_id))
                        self.assertIn((0, pid, entry), assets.files_of(t, m))
                    elif tuple(m.class_id) in (tuple(classids.BITMAP_TEX), tuple(classids.CORONA_BITMAP),
                                               tuple(classids.VRAY_BITMAP)):
                        self.fail("%s: bitmap %r without a file" % (name, m.name))
                    else:
                        self.assertEqual(assets.files_of(t, m), [], "%s %s" % (name, m.name))
                self.assertEqual(found, expected)
                # the maps of modifiers, which the oracle does not list: each names an asset record of the file
                held = [assets.bitmap_file(t, g.get(i)) for i in _modifier_maps(s)
                        if tuple(g.get(i).class_id) in (tuple(classids.BITMAP_TEX), tuple(classids.CORONA_BITMAP))]
                self.assertNotIn(None, held)
                self.assertEqual(len(held), MODIFIER_BITMAPS.get(name, 0))
                if name in MODIFIER_BITMAPS:  # one record for every Bitmap of the image
                    self.assertEqual({e.name for e in held} | set(found.values()), {"fixture_heights.png"})
                    checked += len(t)
                else:
                    checked += len(found)
                del cf
        self.assertEqual(checked, sum(ASSET_COUNTS.values()) + sum(len(v) for v in DOME_ASSETS.values())
                         + sum(SHARED_FILES.values()))

    def test_falls_back_to_the_older_stream(self):
        data = record(G1, "Bitmap", "a.png") + record(G2, "Photometric", "b.ies")
        t = AssetTable.from_file(FakeFile({"FileAssetMetaData2": data}))
        self.assertEqual((t.stream, len(t), t.issues), ("FileAssetMetaData2", 2, []))
        both = FakeFile({"FileAssetMetaData2": data, "FileAssetMetaData3": record(G3, "Bitmap", "c.png", "")})
        self.assertEqual([e.guid for e in AssetTable.from_file(both)], [G3])

    def test_unreadable_or_oversized_stream(self):
        t = AssetTable.from_file(FakeFile({"FileAssetMetaData3": cfb.CfbError("broken chain")}))
        self.assertEqual((len(t), t.stream), (0, "FileAssetMetaData3"))
        self.assertIn("broken chain", t.issues[0])
        big = FakeFile({"FileAssetMetaData3": b"x" * 64})
        old = assets.MAX_STREAM
        assets.MAX_STREAM = 10
        try:
            t = AssetTable.from_file(big)
        finally:
            assets.MAX_STREAM = old
        self.assertIn("larger than", t.issues[0])
        self.assertFalse(big.read_called)

    def test_files_of_reads_parts_too(self):
        t = AssetTable.parse(record(G1, "Bitmap", "a.png", "") + record(G2, "Bitmap", "b.png", ""), 3)
        own = pblock.ParamBlock2(0, 1, 0, {9: pblock.Param(9, 9, 0, (pblock.Asset(G1),), b"", None),
                                           3: pblock.Param(3, 0, 0, (1.0,), b"", None)})
        part_block = pblock.ParamBlock2(2, 1, 0, {4: pblock.Param(4, 9 | pblock.TABLE, 0,
                                                                  (pblock.Asset(G3), pblock.Asset(G2)), b"", None)})
        part = materials.Part(7, classids.BITMAP_TEX, classids.SC_UVGEN, {0: part_block}, {})
        m = materials.MtlBase(1, (1, 2), classids.SC_TEXMAP, "m", {}, {1: own}, {}, {5: part}, [], [])
        self.assertEqual(assets.files_of(t, m), [(0, 9, t.get(G1)), (2, 4, t.get(G2))])
        self.assertIsNone(assets.bitmap_file(t, m))  # not a Bitmap

    def test_no_stream_is_an_empty_table(self):
        class NoStreams:
            def exists(self, name):
                return False
        t = AssetTable.from_file(NoStreams())
        self.assertEqual((len(t), t.issues, t.stream), (0, [], None))


if __name__ == "__main__":
    unittest.main()
