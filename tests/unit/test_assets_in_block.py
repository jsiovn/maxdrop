# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests of the files a scene without an asset table names (3ds Max 2009 and older): the path is in the map's own
block. The files are built here byte by byte, in the layout of the local ones (docs/FORMAT.md, "Asset metadata"): no
program at hand writes one. From the bytes through Scene, MaterialGraph and TexmapConverter to the image. No Blender.

    python -I -m unittest discover tests
"""
import importlib
import os
import struct
import sys
import tempfile
import types
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_PKG = "maxdrop_convert_test"  # the package the convert tests make: maxdrop/__init__.py (bpy) never runs
if _PKG not in sys.modules:
    _pkg = types.ModuleType(_PKG)
    _pkg.__path__ = [os.path.join(ROOT, "maxdrop")]
    sys.modules[_PKG] = _pkg
assets = importlib.import_module(_PKG + ".reader.assets")
classids = importlib.import_module(_PKG + ".reader.classids")
materials = importlib.import_module(_PKG + ".reader.materials")
pblock = importlib.import_module(_PKG + ".reader.pblock")
scene = importlib.import_module(_PKG + ".reader.scene")
convert_materials = importlib.import_module(_PKG + ".convert.materials")
texmaps = importlib.import_module(_PKG + ".convert.texmaps")
textures = importlib.import_module(_PKG + ".convert.textures")

C_BLOCK, C_MAP = range(2)
CYRILLIC = "Дерево"  # "wood" in Russian: code page 1251


def leaf(cid, payload=b""):
    return struct.pack("<HI", cid, 6 + len(payload)) + payload


def node(cid, *children):
    body = b"".join(children)
    return struct.pack("<HI", cid, (6 + len(body)) | 0x80000000) + body


def wide(text):
    return text.encode("utf-16-le")


def entry(pid, ptype, value):
    return leaf(0x000E, struct.pack("<HIII", pid, ptype, 0, 0) + b"\x40" + value)


def file_name(pid, text, codec="ascii"):
    raw = text.encode(codec) + b"\0"
    return entry(pid, pblock.FILENAME, struct.pack("<i", len(raw)) + raw)


def bitmap(path, *more, again=None):
    """A Bitmap's parameters 13 (its data with the path in 0x1230) and 16 (again: the path in 8-bit text, as most have
    it; None: none stored, as beside an absolute path)."""
    data = node(0x0003, leaf(0x1201, bytes(56) + struct.pack("<fI", 1.0, 4) + bytes(6)), leaf(0x1230, wide(path)),
                leaf(0x1240, wide("JPEG File")), *more)
    return (entry(13, pblock.BITMAP, b"\x01"), data,
            entry(16, pblock.FILENAME, struct.pack("<i", -1)) if again is None else file_name(16, again))


class FakeFile:
    def __init__(self, **streams):
        self.streams = streams

    def exists(self, name):
        return name in self.streams

    def open(self, name, decompress=True, max_size=None):
        return Stream(self.streams[name])


class Stream(bytes):
    def read(self):
        return bytes(self)


def old_file(class_id, *entries, **streams):
    """A file of one map (object 1) and its block (object 0), with UTF-16 names and no asset stream."""
    def class_entry(a, b, superclass, name):
        return node(0x2040, leaf(0x2060, struct.pack("<iIII", -1, a, b, superclass)), leaf(0x2042, wide(name)))

    count = sum(e[:2] == b"\x0e\x00" for e in entries)
    return FakeFile(
        ClassDirectory3=(class_entry(0x82, 0, classids.SC_PARAMETER_BLOCK2, "ParamBlock2") +
                         class_entry(*class_id, classids.SC_TEXMAP, "Some map")),
        DllDirectory=node(0x2038, leaf(0x2039, wide("Some plug-in")), leaf(0x2037, wide("some.dlt"))),
        Scene=node(0x2011,
                   node(C_BLOCK, leaf(0x0009, struct.pack("<IHIHI", C_MAP, 0, 1, count, 1)), *entries),
                   node(C_MAP, leaf(0x2034, struct.pack("<i", 0)), node(0x4000, leaf(0x4001, wide("Map #1"))))),
        **streams)


def convert(cf, folder=None, encoding="AUTO"):
    """(the graph of object 1 as a color map, the converter's issues) of a file, textures looked up in folder."""
    maps = materials.MaterialGraph(scene.Scene.from_file(cf, encoding=encoding))
    index = textures.TextureIndex(os.path.join(folder, "scene.max")) if folder is not None else None
    tex = texmaps.TexmapConverter(maps, assets.AssetTable.from_file(cf), textures=index)
    graph = tex.convert(convert_materials.MapRef(1), texmaps.COLOR)
    return graph, [reason for _i, reason in tex.stats.issues]


class PathInTheBlock(unittest.TestCase):
    def test_bitmap_is_found_by_its_name(self):
        with tempfile.TemporaryDirectory() as folder:
            image = os.path.join(folder, "Wood.JPG")
            open(image, "wb").close()
            for stored in ("wood.jpg", r"Z:\old project\maps\wood.jpg", r"\\server\share\wood.jpg"):
                with self.subTest(stored):
                    g, issues = convert(old_file(classids.BITMAP_TEX, *bitmap(stored)), folder)
                    self.assertEqual(issues, [])
                    self.assertEqual((g.root.name, g.root.path, g.root.resolved), ("wood.jpg", stored, ""))
                    self.assertEqual((g.root.found.path, g.root.found.rule), (image, textures.SCENE))

    def test_network_path_is_never_opened(self):
        with tempfile.TemporaryDirectory() as folder:
            seen = []
            plain, textures._plain_file = textures._plain_file, lambda p: seen.append(p) or False
            try:
                for stored in (r"\\server\share\wood.jpg", r"//server/share/wood.jpg", r"\\?\C:\wood.jpg",
                               r"..\wood.jpg"):
                    with self.subTest(stored):
                        g, _issues = convert(old_file(classids.BITMAP_TEX, *bitmap(stored)), folder)
                        self.assertEqual((g.root.name, g.root.found), ("wood.jpg", None))
            finally:
                textures._plain_file = plain
            self.assertEqual(seen, [])

    def test_unicode_path_needs_no_code_page(self):
        g, _issues = convert(old_file(classids.BITMAP_TEX, *bitmap(CYRILLIC + ".jpg")))
        self.assertEqual(g.root.name, CYRILLIC + ".jpg")

    def test_vray_bitmap_in_the_chosen_code_page(self):
        cf = old_file(classids.VRAY_BITMAP, file_name(assets.VRAY_BITMAP_FILE, CYRILLIC + ".hdr", "cp1251"))
        self.assertEqual(convert(cf, encoding="cp1251")[0].root.name, CYRILLIC + ".hdr")
        self.assertEqual(convert(cf)[0].root.name, CYRILLIC.encode("cp1251").decode("cp1252") + ".hdr")

    def test_no_path_is_no_file(self):
        for data in (bitmap(""), (entry(13, pblock.BITMAP, b"\x01"), node(0x0003, leaf(0x1201, bytes(70)))),
                     (entry(13, pblock.BITMAP, b"\x01"), node(0x0003, node(0x1230, leaf(1)))),
                     bitmap("x" * (pblock.MAX_PATH + 1)), bitmap("x" * (3 * pblock.MAX_PATH))):
            g, issues = convert(old_file(classids.BITMAP_TEX, *data))
            self.assertIsNone(g)
            self.assertTrue(any("no file" in x for x in issues), issues)

    def test_a_file_with_an_asset_stream_takes_no_path(self):
        for stream in ("FileAssetMetaData2", "FileAssetMetaData3"):
            for class_id, data in ((classids.BITMAP_TEX, bitmap("wood.jpg", again="wood.jpg")),
                                   (classids.VRAY_BITMAP, (file_name(assets.VRAY_BITMAP_FILE, "sky.hdr"),))):
                g, issues = convert(old_file(class_id, *data, **{stream: b""}))
                self.assertIsNone(g)
                self.assertTrue(any("no file" in x for x in issues), issues)

    def test_the_first_path_of_the_bitmap_data_counts(self):
        """Parameter 16 repeats it in 8-bit text, 0x1250 (some files) in a second set of the same chunks."""
        second = node(0x1250, leaf(0x1201, bytes(70)), leaf(0x1230, wide("second.jpg")), leaf(0x1240, wide("JPEG File")))
        cf = old_file(classids.BITMAP_TEX, *bitmap("wood.jpg", second, again="again.jpg"))
        self.assertEqual(convert(cf)[0].root.name, "wood.jpg")
        m = materials.MaterialGraph(scene.Scene.from_file(cf)).get(1)
        self.assertEqual([(pid, e.name) for _block, pid, e in assets.files_of(assets.AssetTable.from_file(cf), m)],
                         [(assets.BITMAP_FILE, "wood.jpg"), (16, "again.jpg")])

    def test_table_and_entry(self):
        cf = old_file(classids.BITMAP_TEX, *bitmap(r"C:\maps\wood.jpg"))
        table = assets.AssetTable.from_file(cf)
        self.assertEqual((len(table), table.stream, table.issues), (0, None, []))  # a pack then unpacks every map
        m = materials.MaterialGraph(scene.Scene.from_file(cf)).get(1)
        e = assets.bitmap_file(table, m)
        self.assertEqual((e, e.name), (assets.AssetEntry(None, "", r"C:\maps\wood.jpg", ""), "wood.jpg"))
        self.assertEqual(assets.files_of(table, m), [(0, assets.BITMAP_FILE, e)])


if __name__ == "__main__":
    unittest.main()
