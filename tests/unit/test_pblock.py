# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests of maxdrop/reader/pblock.py on synthetic ParamBlock2 and ParamBlock chunks: every value type, tables,
references held by the block or by its owner, controllers, assets, and damaged input. No Blender. The committed
fixtures are checked against the 3ds Max oracle in test_materials.py.

    python -I -m unittest discover tests
"""
import glob
import importlib
import os
import struct
import sys
import types
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


_PKG = "maxdrop_convert_test"  # the package the convert tests make: maxdrop/__init__.py (bpy) never runs
if _PKG not in sys.modules:
    _pkg = types.ModuleType(_PKG)
    _pkg.__path__ = [os.path.join(ROOT, "maxdrop")]
    sys.modules[_PKG] = _pkg
chunks = importlib.import_module(_PKG + ".reader.chunks")
pblock = importlib.import_module(_PKG + ".reader.pblock")
ChunkError = chunks.ChunkError
Reference, Animated, Asset = pblock.Reference, pblock.Animated, pblock.Asset
FilePath = pblock.FilePath

FLOAT, INT, RGBA, POINT3, BOOL, ANGLE, STRING, FILENAME, MTL, TEXMAP, BITMAP, POINT4, FRGBA, POINT2, MATRIX3 = (
    0, 1, 2, 3, 4, 5, 8, 9, 14, 15, 16, 22, 23, 30, 20)
UNSIZED = 31  # the SDK's bitarray: no file has shown its layout
TAB = 0x800
ANIM, TRANSIENT, NO_REF, OWNERS = 0x1, 0x2, 0x100, 0x200


def leaf(cid, payload=b""):
    return struct.pack("<HI", cid, 6 + len(payload)) + payload


def container(cid, *children):
    body = b"".join(children)
    return struct.pack("<HI", cid, (6 + len(body)) | 0x80000000) + body


def head(pid, ptype, flags):
    return struct.pack("<HIII", pid, ptype, flags, 0)


def scalar(pid, ptype, flags, tag, value=b""):
    return leaf(0x100E, head(pid, ptype, flags) + bytes([tag]) + value)


def table(pid, ptype, flags, *elements):
    """elements: (tag, value bytes) pairs."""
    body = b"".join(bytes([tag]) + value for tag, value in elements)
    return leaf(0x100E, head(pid, ptype | TAB, flags) + b"\x00" + struct.pack("<I", len(elements)) + body)


def f32(*v):
    return struct.pack("<%df" % len(v), *v)


def i32(*v):
    return struct.pack("<%di" % len(v), *v)


def utf16(text):
    data = (text + "\x00").encode("utf-16-le")
    return struct.pack("<I", len(data)) + data


def block(*entries, block_id=1, owner=7, count=None, extra=(), header_id=0x0009):
    n = sum(1 for e in entries if e[:2] == b"\x0e\x10") if count is None else count
    tail = struct.pack("<IHIHI", 9, block_id, 0x55F03700, n, owner)
    if header_id == 0x000B:
        tail = struct.pack("<II", 0x5A06293C, 0x30420C1E) + tail
    return container(0x82, leaf(header_id, tail), *entries, *extra)


def owner_table(*triples):
    return leaf(0x0013, struct.pack("<I", len(triples)) + b"".join(struct.pack("<HHH", *t) for t in triples))


def parse(data, block_refs=None, owner_refs=None, owner_class=None):
    return pblock.ParamBlock2.from_chunk(chunks.index(data)[0], block_refs, owner_refs, owner_class=owner_class)


class Values(unittest.TestCase):
    def test_header(self):
        pb = parse(block(scalar(1, FLOAT, ANIM, 0xC0, f32(0.5)), block_id=3, owner=42))
        self.assertEqual((pb.block_id, pb.owner, pb.version, pb.count), (3, 42, 0x55F03700, 1))
        self.assertEqual(pb.issues, ())

    def test_class_header(self):
        pb = parse(block(scalar(1, INT, 0, 0x40, i32(5)), block_id=0, owner=1, header_id=0x000B))
        self.assertEqual((pb.block_id, pb.owner, pb.get(1)), (0, 1, 5))

    def test_older_entry_id(self):
        """Entries are 0x000E in a file saved as 3ds Max 2012 (corpus scene A), the same layout."""
        old = scalar(3, FLOAT, ANIM, 0xC0, f32(0.5)).replace(b"\x0e\x10", b"\x0e\x00", 1)
        pb = parse(block(old, count=1))
        self.assertEqual((pb.get(3), pb.issues), (0.5, ()))

    def test_every_scalar_type(self):
        pb = parse(block(
            scalar(1, FLOAT, ANIM, 0xC0, f32(0.25)), scalar(2, INT, 0, 0x40, i32(-3)),
            scalar(3, RGBA, ANIM, 0xC0, f32(0.1, 0.2, 0.3)), scalar(4, POINT3, 0, 0x40, f32(1, 2, 3)),
            scalar(5, BOOL, 0, 0x40, i32(1)), scalar(6, ANGLE, ANIM, 0xC0, f32(0.5)),
            scalar(7, STRING, 0, 0x40, utf16("Slot")), scalar(8, POINT4, 0, 0x40, f32(1, 2, 3, 4)),
            scalar(9, FRGBA, 0, 0x40, f32(0.5, 0.25, 0.125, 1)), scalar(10, POINT2, 0, 0x40, f32(7, 8)),
            scalar(11, STRING, 0, 0x40, struct.pack("<I", 0xFFFFFFFF))))
        self.assertEqual(pb.get(1), 0.25)
        self.assertEqual(pb.get(2), -3)
        self.assertEqual([round(v, 6) for v in pb.get(3)], [0.1, 0.2, 0.3])
        self.assertEqual(pb.get(4), (1.0, 2.0, 3.0))
        self.assertEqual((pb.get(5), pb.get(6)), (1, 0.5))
        self.assertEqual(pb.get(7), "Slot")
        self.assertEqual(pb.get(8), (1.0, 2.0, 3.0, 4.0))
        self.assertEqual(pb.get(9), (0.5, 0.25, 0.125, 1.0))
        self.assertEqual(pb.get(10), (7.0, 8.0))
        self.assertIsNone(pb.get(11))  # a string saved as none
        self.assertEqual(sorted(pb.ids()), list(range(1, 12)))
        self.assertEqual(pb.param(3).base_type, RGBA)
        self.assertFalse(pb.param(3).table)

    def test_missing_and_defaults(self):
        pb = parse(block(scalar(1, FLOAT, 0, 0x40, f32(2))))
        self.assertNotIn(99, pb)
        self.assertIsNone(pb.get(99))
        self.assertEqual(pb.get(99, default=7), 7)
        self.assertEqual(pb.get(1, tab=1, default="x"), "x")
        self.assertIsNone(pb.param(99))
        self.assertEqual(pb.value(1), 2.0)

    def test_tables(self):
        pb = parse(block(
            table(1, BOOL, 0, (0x40, i32(1)), (0x40, i32(0)), (0x40, i32(1))),
            table(2, STRING, 0, (0x40, utf16("A")), (0x40, utf16("Bc"))),
            table(3, RGBA, ANIM, (0xC0, f32(0.5, 0.5, 0.5)), (0xC0, f32(1, 0, 0))),
            table(4, INT, 0)))
        self.assertEqual(pb.value(1), [1, 0, 1])
        self.assertEqual(pb.value(2), ["A", "Bc"])
        self.assertEqual(pb.get(2, tab=1), "Bc")
        self.assertEqual(pb.value(3), [(0.5, 0.5, 0.5), (1.0, 0.0, 0.0)])
        self.assertEqual(pb.value(4), [])
        self.assertTrue(pb.param(1).table)

    def test_matrix3(self):
        """12 x f32, rows 1 to 4 (row 4 the translation), then a u32 of Matrix3 flags: rows of four floats, the
        fourth column (0, 0, 0, 1) as a modifier context's matrix; the flags are not kept."""
        pb = parse(block(scalar(13, MATRIX3, 0, 0x40, f32(*range(1, 13)) + i32(6)),
                         table(14, MATRIX3, 0, (0x40, f32(*range(12)) + i32(0)), (0x40, f32(*[1, 0, 0] * 4) + i32(7))),
                         scalar(15, INT, 0, 0x40, i32(5))))
        self.assertEqual(pb.get(13), ((1.0, 2.0, 3.0, 0.0), (4.0, 5.0, 6.0, 0.0), (7.0, 8.0, 9.0, 0.0),
                                      (10.0, 11.0, 12.0, 1.0)))
        self.assertEqual(pb.value(14), [((0.0, 1.0, 2.0, 0.0), (3.0, 4.0, 5.0, 0.0), (6.0, 7.0, 8.0, 0.0),
                                         (9.0, 10.0, 11.0, 1.0)), ((1.0, 0.0, 0.0, 0.0),) * 3 + ((1.0, 0.0, 0.0, 1.0),)])
        self.assertEqual((pb.get(15), pb.issues), (5, ()))

    def test_matrix3_cut_short(self):
        pb = parse(block(scalar(13, MATRIX3, 0, 0x40, f32(*range(12))), scalar(14, INT, 0, 0x40, i32(5))))
        self.assertIsNone(pb.get(13))
        self.assertIn("do not fit", pb.param(13).error)
        self.assertEqual(pb.param(13).raw[:2], b"\x0d\x00")  # kept raw
        self.assertEqual(pb.get(14), 5)

    def test_transient_flag_is_reported(self):
        pb = parse(block(scalar(56, BOOL, TRANSIENT, 0x40, i32(0))))
        self.assertTrue(pb.param(56).transient)


class References(unittest.TestCase):
    def test_block_held_references_take_slots_in_entry_order(self):
        # a VRayBlendMtl: baseMtl, an unrelated bool table, then a table of three coats
        pb = parse(block(scalar(0, MTL, 0, 0x40), table(6, BOOL, 0, (0x40, i32(1))),
                         table(1, MTL, 0, (0x40, b""), (0x40, b""), (0x40, b"")), scalar(3, TEXMAP, 0, 0x40)),
                   block_refs={0: 100, 1: 101, 3: 103})
        self.assertEqual(pb.get(0), Reference(100))
        self.assertEqual(pb.value(1), [Reference(101), Reference(None), Reference(103)])
        self.assertEqual(pb.get(3), Reference(None))  # slot 4: empty

    def test_transient_entries_take_slots_too(self):
        pb = parse(block(scalar(1000, MTL, TRANSIENT, 0x40), scalar(0, MTL, 0, 0x40)), block_refs={1: 55})
        self.assertEqual((pb.get(1000), pb.get(0)), (Reference(None), Reference(55)))

    def test_owner_references_through_0x0013(self):
        # a VRayMtl map whose stored index is -1 although set; a Multi/Sub-Object table at slots 1..3
        pb = parse(block(scalar(100, TEXMAP, OWNERS | NO_REF, 0x40, i32(-1)),
                         table(0, MTL, OWNERS, (0x40, i32(-1)), (0x40, i32(-1)), (0x40, i32(-1))),
                         extra=[owner_table((100, 7, 0), (0, 1, 0))]),
                   owner_refs={7: 300, 1: 301, 3: 303})
        self.assertEqual(pb.get(100), Reference(300))
        self.assertEqual(pb.value(0), [Reference(301), Reference(None), Reference(303)])

    def test_stored_index_without_a_table_entry(self):
        pb = parse(block(scalar(14, 18, OWNERS, 0x40, i32(358)), scalar(15, 18, OWNERS, 0x40, i32(-1)),
                         table(1, TEXMAP, NO_REF, (0x40, i32(-1)), (0x40, i32(77)))))
        self.assertEqual((pb.get(14), pb.get(15)), (Reference(358), Reference(None)))
        self.assertEqual(pb.value(1), [Reference(None), Reference(77)])  # Standard's maps: P_NO_REF

    def test_controllers_share_the_slot_sequence(self):
        # as pblock_animated's VRayBlendMtl: a controller takes the next slot in entry order, like a block reference
        pb = parse(block(scalar(1, RGBA, ANIM, 0x80), scalar(2, MTL, 0, 0x40), scalar(3, FLOAT, ANIM, 0x80),
                         table(4, FLOAT, ANIM, (0xC0, f32(1)), (0x80, b"")), scalar(5, TEXMAP, 0, 0x40)),
                   block_refs={0: 10, 1: 11, 2: 12, 3: 13, 4: 14})
        self.assertEqual((pb.get(1), pb.get(2), pb.get(3)), (Animated(10), Reference(11), Animated(12)))
        self.assertEqual(pb.value(4), [1.0, Animated(13)])
        self.assertEqual(pb.get(5), Reference(14))

    def test_assets_follow_their_entry(self):
        guid = bytes(range(16))
        pb = parse(block(scalar(13, BITMAP, 0, 0x40, b"\x01"),
                         container(0x0003, leaf(0x1201, b"\x00" * 8), container(0x1260, leaf(0x0002, guid))),
                         scalar(16, FILENAME, 0, 0x40, i32(-2)),
                         container(0x000F, leaf(0x0002, guid[::-1])),
                         scalar(17, FILENAME, 0, 0x40, i32(-1)), scalar(18, BITMAP, 0, 0x40, b"\x00"),
                         scalar(19, FILENAME, 0, 0x40, i32(-2))))  # its asset chunk is missing
        self.assertEqual(pb.get(13), Asset(guid))
        self.assertEqual(pb.get(16), Asset(guid[::-1]))
        self.assertEqual((pb.get(17), pb.get(18), pb.get(19)), (None, None, None))


def old_entry(data):
    """An entry (scalar(), table()) as a file in the 3ds Max 2012 format or older has it: 0x000E."""
    return data.replace(b"\x0e\x10", b"\x0e\x00", 1)


def narrow(text):
    data = text.encode("cp1252") + b"\x00"
    return struct.pack("<I", len(data)) + data


class Paths(unittest.TestCase):
    """A path stored in place of an asset id (docs/FORMAT.md, "Asset metadata")."""

    def _bitmap(self, *data):
        return parse(block(scalar(13, BITMAP, 0, 0x40, b"\x01"), container(0x0003, *data)))

    def test_bitmap_path(self):
        path = "D:\\maps\\wo\u00f6d.jpg"
        for raw in (path.encode("utf-16-le"), (path + "\x00").encode("utf-16-le")):
            pb = self._bitmap(leaf(0x1201, b"\x00" * 70), leaf(0x1230, raw), leaf(0x1240, b"J\x00"))
            self.assertEqual((pb.get(13), pb.issues), (FilePath(path), ()))

    def test_asset_id_wins_over_a_path(self):
        guid = bytes(range(16))
        pb = self._bitmap(leaf(0x1230, "a.jpg".encode("utf-16-le")), container(0x1260, leaf(0x0002, guid)))
        self.assertEqual(pb.get(13), Asset(guid))

    def test_bitmap_path_empty_or_not_a_string(self):
        self.assertEqual((self._bitmap(leaf(0x1230)).get(13), self._bitmap(leaf(0x1230)).issues), (None, ()))
        self.assertIsNone(self._bitmap(container(0x1230, leaf(1))).get(13))

    def test_longest_path(self):
        fits = "x" * pblock.MAX_PATH
        self.assertEqual(self._bitmap(leaf(0x1230, fits.encode("utf-16-le"))).get(13), FilePath(fits))
        for text in (fits + "x", fits * 3):
            pb = self._bitmap(leaf(0x1230, text.encode("utf-16-le")))
            self.assertIsNone(pb.get(13))
            self.assertIn("asset chunk damaged: path of", pb.issues[0])

    def test_file_name_as_text(self):
        pb = parse(block(scalar(1, FILENAME, 0, 0x40, utf16("a\u4e2d.ies")),
                         table(2, FILENAME, 0, (0x40, utf16("b.jpg")), (0x40, i32(-1)), (0x40, utf16("")),
                               (0x40, utf16("c.jpg")))))
        self.assertEqual(pb.get(1), FilePath("a\u4e2d.ies"))
        self.assertEqual(pb.value(2), [FilePath("b.jpg"), None, None, FilePath("c.jpg")])
        self.assertEqual(pb.issues, ())

    def test_file_name_longer_than_its_entry(self):
        pb = parse(block(scalar(1, FILENAME, 0, 0x40, i32(1000) + b"ab"), scalar(2, INT, 0, 0x40, i32(7))))
        self.assertEqual((pb.get(1), pb.get(2)), (None, 7))
        self.assertIn("file name of 1000 bytes, 2 left", pb.param(1).error)

    def test_damaged_file_name_and_the_slots_after_it(self):
        """A scalar takes no slot; a table may have (a controller tag), so the slots after it stay empty."""
        bad = (0x40, i32(1000) + b"ab")
        for entry, target in ((scalar(1, FILENAME, 0, *bad), 5), (table(1, FILENAME, 0, bad), None)):
            pb = parse(block(entry, scalar(2, MTL, 0, 0x40)), block_refs={0: 5})
            self.assertEqual((pb.value(1), pb.get(2)), (None, Reference(target)))

    def test_older_entries_hold_8_bit_text(self):
        """0x000E: 8-bit strings, whatever the file's names are (here UTF-16)."""
        pb = parse(block(old_entry(scalar(1, FILENAME, 0, 0x40, narrow("wo\u00f6d.jpg"))),
                         old_entry(scalar(2, STRING, 0, 0x40, narrow("Gl\u00e4s"))),
                         old_entry(table(3, STRING, 0, (0x40, narrow("a")), (0x40, narrow("")))), count=3))
        self.assertEqual((pb.get(1), pb.get(2), pb.value(3)), (FilePath("wo\u00f6d.jpg"), "Gl\u00e4s", ["a", ""]))
        self.assertEqual(pb.issues, ())


class Damaged(unittest.TestCase):
    def test_no_header(self):
        with self.assertRaises(ChunkError):
            parse(container(0x82, scalar(1, FLOAT, 0, 0x40, f32(1))))
        with self.assertRaises(ChunkError):
            parse(leaf(0x82, b"\x00" * 4))
        with self.assertRaises(ChunkError):
            parse(container(0x82, leaf(0x0009, b"\x00" * 10)))

    def test_bad_entry_poisons_only_itself(self):
        pb = parse(block(scalar(1, FLOAT, 0, 0x40, f32(1)), scalar(2, FLOAT, 0, 0x40, b"\x00\x00"),
                         scalar(3, UNSIZED, 0, 0x40, f32(*range(12))), leaf(0x100E, b"\x05\x00"),
                         scalar(4, INT, 0, 0x40, i32(9))))
        self.assertEqual((pb.get(1), pb.get(4)), (1.0, 9))
        self.assertIsNone(pb.get(2))
        self.assertIsNotNone(pb.param(2).error)
        self.assertEqual(pb.param(3).raw[:2], b"\x03\x00")  # unknown element size: kept raw
        self.assertIsNone(pb.value(3))
        self.assertIsNotNone(pb.param(5))
        self.assertEqual(len(pb.issues), 4)  # three entries, and the 2-byte one may have held slots
        self.assertIn("block references and controllers after parameter 5 unresolved", pb.issues)

    def test_damaged_reference_table_leaves_later_slots_empty(self):
        cut = leaf(0x100E, head(1, MTL | TAB, 0) + b"\x00" + struct.pack("<I", 2) + b"\x40")  # 2 elements, 1 there
        pb = parse(block(scalar(0, MTL, 0, 0x40), cut, scalar(2, MTL, 0, 0x40), scalar(3, FLOAT, ANIM, 0x80),
                         scalar(4, MTL, NO_REF, 0x40, i32(9))),
                   block_refs={0: 100, 1: 101, 2: 102, 3: 103})
        self.assertEqual(pb.get(0), Reference(100))  # before the damage: kept
        self.assertEqual(pb.get(2), Reference(None))  # not slot 1's target
        self.assertEqual(pb.get(3), Animated(None))
        self.assertEqual(pb.get(4), Reference(9))  # a stored index does not depend on slots
        self.assertIn("block references and controllers after parameter 1 unresolved", pb.issues)

    def test_damaged_scalar_after_its_tag_keeps_every_slot(self):
        # the tag says a stored value: a controller has none, so the entry held no slot
        pb = parse(block(scalar(1, FLOAT, ANIM, 0xC0, b"\x00"), scalar(2, MTL, 0, 0x40),
                         scalar(3, FLOAT, ANIM, 0x80)), block_refs={0: 100, 1: 101})
        self.assertEqual((pb.get(2), pb.get(3)), (Reference(100), Animated(101)))
        self.assertFalse(any("unresolved" in x for x in pb.issues))

    def test_damaged_animatable_table_leaves_later_slots_empty(self):
        cut = leaf(0x100E, head(1, FLOAT | TAB, ANIM) + b"\x00" + struct.pack("<I", 2) + b"\x80\xc0")  # 2nd cut
        pb = parse(block(cut, scalar(2, MTL, 0, 0x40), scalar(3, FLOAT, ANIM, 0x80)), block_refs={0: 100, 1: 101})
        self.assertEqual((pb.get(2), pb.get(3)), (Reference(None), Animated(None)))
        self.assertIn("block references and controllers after parameter 1 unresolved", pb.issues)

    def test_damaged_table_without_the_animatable_flag_leaves_later_slots_empty(self):
        # a controller tag counts whatever the flags say, so the flag cannot clear a damaged table
        cut = leaf(0x100E, head(1, FLOAT | TAB, 0) + b"\x00" + struct.pack("<I", 2) + b"\x80\xc0")
        pb = parse(block(cut, scalar(2, MTL, 0, 0x40), scalar(3, FLOAT, ANIM, 0x80)), block_refs={0: 100, 1: 101})
        self.assertIsNotNone(pb.param(1).error)
        self.assertEqual((pb.get(2), pb.get(3)), (Reference(None), Animated(None)))
        self.assertIn("block references and controllers after parameter 1 unresolved", pb.issues)

    def test_damaged_scalar_without_a_slot_type_keeps_every_slot(self):
        pb = parse(block(scalar(1, STRING, 0, 0x40, struct.pack("<I", 16)), scalar(2, MTL, 0, 0x40),
                         scalar(3, FLOAT, ANIM, 0x80)), block_refs={0: 100, 1: 101})
        self.assertIsNotNone(pb.param(1).error)
        self.assertEqual((pb.get(2), pb.get(3)), (Reference(100), Animated(101)))

    def test_stored_index_outside_the_objects(self):
        pb = pblock.ParamBlock2.from_chunk(
            chunks.index(block(scalar(1, MTL, NO_REF, 0x40, i32(1000000000)), scalar(2, MTL, NO_REF, 0x40, i32(4))))[0],
            object_count=5)
        self.assertEqual((pb.get(1), pb.get(2)), (Reference(None), Reference(4)))
        self.assertTrue(any("outside the 5 objects" in x for x in pb.issues))

    def test_asset_only_right_after_its_entry(self):
        guid = bytes(range(16))
        pb = parse(block(scalar(1, FILENAME, 0, 0x40, i32(-2)),  # its 0x000F is missing
                         scalar(2, BITMAP, 0, 0x40, b"\x01"),
                         container(0x0003, container(0x1260, leaf(0x0002, guid))),
                         container(0x000F, leaf(0x0002, guid))))  # belongs to no entry
        self.assertIsNone(pb.get(1))
        self.assertEqual(pb.get(2), Asset(guid))
        self.assertIn("parameter 1: asset chunk missing", pb.issues)
        self.assertTrue(any("belongs to no entry" in x for x in pb.issues))

    def test_asset_of_the_wrong_kind_is_not_taken(self):
        guid = bytes(range(16))
        pb = parse(block(scalar(1, FILENAME, 0, 0x40, i32(-2)), container(0x0003, container(0x1260, leaf(2, guid)))))
        self.assertIsNone(pb.get(1))
        self.assertEqual(len(pb.issues), 2)

    def test_asset_table_takes_a_run_of_chunks(self):
        a, b = bytes(range(16)), bytes(range(16, 32))
        pb = parse(block(table(1, FILENAME, 0, (0x40, i32(-2)), (0x40, i32(-1)), (0x40, i32(-2))),
                         container(0x000F, leaf(0x0002, a)), container(0x000F, leaf(0x0002, b))))
        self.assertEqual(pb.value(1), [Asset(a), None, Asset(b)])
        self.assertEqual(pb.issues, ())

    def test_damaged_asset_chunk_spoils_only_its_parameter(self):
        broken = struct.pack("<HI", 0x0003, (6 + 9) | 0x80000000) + struct.pack("<HI", 0x1260, 3) + b"\x00" * 3
        pb = parse(block(scalar(1, BITMAP, 0, 0x40, b"\x01"), broken, scalar(2, INT, 0, 0x40, i32(7))))
        self.assertEqual((pb.get(1), pb.get(2)), (None, 7))
        self.assertTrue(any("asset chunk damaged" in x for x in pb.issues))

    def test_values_are_read_only(self):
        pb = parse(block(table(1, INT, 0, (0x40, i32(1)), (0x40, i32(2)))))
        self.assertIsInstance(pb.param(1).values, tuple)
        pb.value(1).append(3)
        self.assertEqual(pb.value(1), [1, 2])

    def test_table_larger_than_its_payload(self):
        data = leaf(0x100E, head(1, INT | TAB, 0) + b"\x00" + struct.pack("<I", 0xFFFFFFF0) + b"\x40" + i32(1))
        pb = parse(block(data, scalar(2, INT, 0, 0x40, i32(3))))
        self.assertIsNone(pb.value(1))
        self.assertEqual(pb.get(2), 3)

    def test_string_longer_than_its_entry(self):
        pb = parse(block(scalar(1, STRING, 0, 0x40, struct.pack("<I", 1000) + b"ab")))
        self.assertIsNone(pb.get(1))
        self.assertIn("string", pb.param(1).error)

    def test_owner_table_cut_short(self):
        pb = parse(block(scalar(100, TEXMAP, OWNERS, 0x40, i32(5)),
                         extra=[leaf(0x0013, struct.pack("<I", 3) + b"\x01\x00")]), owner_refs={7: 300})
        self.assertEqual(pb.get(100), Reference(5))  # the stored index, the table being unusable
        self.assertTrue(any("0x0013" in x for x in pb.issues))

    def test_duplicate_and_count_mismatch(self):
        pb = parse(block(scalar(1, INT, 0, 0x40, i32(1)), scalar(1, INT, 0, 0x40, i32(2)), count=5))
        self.assertEqual(pb.get(1), 1)
        self.assertEqual(len(pb.issues), 2)


MIX_OWNER = (0x0C10, (0x230, 0))  # Mix: map1 6 -> owner slot 1, map2 7 -> 2, mask 8 -> 3


class OwnerSlotsWithoutTable(unittest.TestCase):
    """A block without 0x0013 (format 14000) takes owner slots from the fixed per-class table."""

    def test_empty_stored_index_takes_the_class_slot(self):
        pb = parse(block(scalar(6, TEXMAP, OWNERS, 0x40, i32(-1)), scalar(8, TEXMAP, OWNERS, 0x40, i32(-1)),
                         block_id=0), owner_refs={1: 301, 2: 302, 3: 303}, owner_class=MIX_OWNER)
        self.assertEqual((pb.get(6), pb.get(8)), (Reference(301), Reference(303)))
        self.assertEqual(pb.issues, ())

    def test_the_class_slot_wins_over_a_stale_stored_index(self):
        # a format-14000 scene stores stale indices (another map's, a controller's) where the owner's slot is right
        pb = parse(block(scalar(6, TEXMAP, OWNERS, 0x40, i32(77)), block_id=0), owner_refs={1: 301},
                   owner_class=MIX_OWNER)
        self.assertEqual(pb.get(6), Reference(301))

    def test_a_stored_index_the_owner_holds_is_kept(self):
        pb = parse(block(scalar(6, TEXMAP, OWNERS, 0x40, i32(302)), block_id=0), owner_refs={1: 301, 2: 302},
                   owner_class=MIX_OWNER)
        self.assertEqual(pb.get(6), Reference(302))

    def test_table_elements_with_stale_and_held_indices(self):
        multi = (0x0C00, (0x200, 0))  # Multi/Sub-Object materialList 0 -> slot 1
        pb = parse(block(table(0, MTL, OWNERS, (0x40, i32(77)), (0x40, i32(88)), (0x40, i32(301))), block_id=0),
                   owner_refs={1: 301, 2: 302}, owner_class=multi)
        # stale with its slot set: the slot; held by the owner: kept
        self.assertEqual(pb.value(0), [Reference(301), Reference(302), Reference(301)])
        pb = parse(block(table(0, MTL, OWNERS, (0x40, i32(77)), (0x40, i32(88))), block_id=0),
                   owner_refs={1: 301}, owner_class=multi)
        self.assertEqual(pb.value(0), [Reference(301), Reference(88)])  # stale, its slot empty: the stored index

    def test_stored_index_when_the_class_slot_is_empty(self):
        pb = parse(block(scalar(6, TEXMAP, OWNERS, 0x40, i32(77)), block_id=0), owner_refs={2: 302},
                   owner_class=MIX_OWNER)
        self.assertEqual(pb.get(6), Reference(77))

    def test_unknown_class_or_none_or_other_block_stays_empty(self):
        data = block(scalar(6, TEXMAP, OWNERS, 0x40, i32(-1)), block_id=0)
        for owner_class in (None, (0x0C10, (0x12345678, 0x9ABCDEF0)), (0x0C00, (0x230, 0))):
            self.assertEqual(parse(data, owner_refs={1: 301}, owner_class=owner_class).get(6), Reference(None))
        other_block = block(scalar(6, TEXMAP, OWNERS, 0x40, i32(-1)), block_id=1)
        self.assertEqual(parse(other_block, owner_refs={1: 301}, owner_class=MIX_OWNER).get(6), Reference(None))

    def test_only_owners_ref_parameters(self):
        pb = parse(block(scalar(6, TEXMAP, NO_REF, 0x40, i32(-1)), block_id=0), owner_refs={1: 301},
                   owner_class=MIX_OWNER)
        self.assertEqual(pb.get(6), Reference(None))

    def test_slot_past_the_owner_references_is_empty(self):
        pb = parse(block(scalar(8, TEXMAP, OWNERS, 0x40, i32(-1)), block_id=0), owner_refs={0: 5, 1: 301},
                   owner_class=MIX_OWNER)
        self.assertEqual(pb.get(8), Reference(None))

    def test_table_elements_follow_the_slot(self):
        multi = (0x0C00, (0x200, 0))  # Multi/Sub-Object materialList 0 -> slot 1
        pb = parse(block(table(0, MTL, OWNERS, (0x40, i32(-1)), (0x40, i32(-1)), (0x40, i32(-1))), block_id=0),
                   owner_refs={1: 301, 3: 303}, owner_class=multi)
        self.assertEqual(pb.value(0), [Reference(301), Reference(None), Reference(303)])

    def test_output_map1_at_owner_slot_0(self):
        """An Output map's map1 (pid 0) stored -1 in a block without 0x0013 is the owner's slot 0, its output (pid 2)
        slot 1 (corpus scene A, maxdrop-6n0.6.3); a stored index the owner holds is kept."""
        output = (0x0C10, (0x2B0, 0))
        refs = {0: 301, 1: 302, 2: 303}  # the map, the TexOutput, the block
        pb = parse(block(scalar(0, TEXMAP, OWNERS, 0x40, i32(-1)), scalar(2, 17, OWNERS, 0x40, i32(-1)),
                         block_id=0), owner_refs=refs, owner_class=output)
        self.assertEqual((pb.get(0), pb.get(2)), (Reference(301), Reference(302)))  # 17: a reference target
        self.assertEqual(pb.issues, ())
        pb = parse(block(scalar(0, TEXMAP, OWNERS, 0x40, i32(302)), block_id=0), owner_refs=refs,
                   owner_class=output)
        self.assertEqual(pb.get(0), Reference(302))

    def test_a_0x0013_table_wins_for_what_it_lists(self):
        # 6 listed at 3: the table's slot, not the class's 1; 7 not listed: the class's slot, as a Checker's coords (7),
        # which a file saved by 3ds Max 2020 stores as -1 and leaves out of its 0x0013 (maxdrop-zuw.3)
        pb = parse(block(scalar(6, TEXMAP, OWNERS, 0x40, i32(-1)), scalar(7, TEXMAP, OWNERS, 0x40, i32(-1)),
                         block_id=0, extra=[owner_table((6, 3, 0))]),
                   owner_refs={1: 301, 2: 302, 3: 303}, owner_class=MIX_OWNER)
        self.assertEqual((pb.get(6), pb.get(7)), (Reference(303), Reference(302)))
        pb = parse(block(scalar(7, TEXMAP, OWNERS, 0x40, i32(302)), block_id=0, extra=[owner_table((6, 3, 0))]),
                   owner_refs={2: 302}, owner_class=None)
        self.assertEqual(pb.get(7), Reference(302))  # no class: the stored index

    def test_a_damaged_0x0013_is_not_replaced(self):
        pb = parse(block(scalar(6, TEXMAP, OWNERS, 0x40, i32(-1)), block_id=0,
                         extra=[leaf(0x0013, struct.pack("<I", 3) + b"\x01\x00")]),
                   owner_refs={1: 301}, owner_class=MIX_OWNER)
        self.assertEqual(pb.get(6), Reference(None))
        self.assertTrue(any("0x0013" in x for x in pb.issues))


def _rebuild(chunk, blank):
    """The chunk's bytes again (6-byte headers); blank(chunk) may return a replacement payload or None."""
    if chunk.container:
        return container(chunk.id, *(_rebuild(c, blank) for c in chunk.children if blank(c) is not False))
    payload = blank(chunk)
    return leaf(chunk.id, chunk.tobytes() if payload is None else payload)


def _blank(chunk, listed):
    """False drops 0x0013; an owner-held reference entry listed in it gets -1 in every stored index (one it does not
    list, Bitmap coords 14, keeps its stored index, -1 or the owner's slot 0 as 3ds Max 2020 saved it); None keeps the
    chunk."""
    if chunk.id == 0x0013:
        return False
    if chunk.id not in (0x100E, 0x000E) or chunk.container:
        return None
    buf = bytearray(chunk.tobytes())
    pid, ptype, flags, _unknown = struct.unpack_from("<HIII", buf)
    if ptype & ~TAB not in pblock.REFERENCE_TYPES or not flags & OWNERS or pid not in listed:
        return None
    def has_value(tag):  # as pblock._element: only a controller without a stored value has none
        return not (tag & 0x80 and not tag & 0x40)

    if not ptype & TAB:
        if has_value(buf[14]):
            struct.pack_into("<i", buf, 15, -1)
        return bytes(buf)
    pos = 19
    for _ in range(struct.unpack_from("<I", buf, 15)[0]):
        tag, pos = buf[pos], pos + 1
        if has_value(tag):
            struct.pack_into("<i", buf, pos, -1)
            pos += 4
    return bytes(buf)


class OwnerSlotsOnFixtures(unittest.TestCase):
    """Every fixture block with a 0x0013 table, blanked like a format-14000 block, gives the same references. A
    parameter the table does not list goes through owner_slots.py in both reads, so it is not checked here: the coords
    are (CoordinatesOnFixtures), Output's map1 against the oracle (test_materials.py)."""

    def test_blanked_blocks_resolve_the_same(self):
        cfb = importlib.import_module(_PKG + ".reader.cfb")
        scene = importlib.import_module(_PKG + ".reader.scene")
        checked, classes = 0, set()
        for path in sorted(glob.glob(os.path.join(ROOT, "tests", "fixtures", "*.max"))):
            with cfb.CompoundFile(path) as cf:
                sc = scene.Scene.from_file(cf)
                for i in range(len(sc)):
                    owner = sc.entry(i)
                    if owner is None or not sc.chunk(i).container:
                        continue
                    refs = sc.refs(i)
                    for slot, t in sorted(refs.items()):
                        te = sc.entry(t)
                        if te is None or te.superclass != 0x82 or sc.chunk(t).first(0x0013) is None:
                            continue
                        chunk, owner_class = sc.chunk(t), (owner.superclass, owner.class_id)
                        with self.subTest(fixture=os.path.basename(path), owner=i, slot=slot):
                            before = pblock.ParamBlock2.from_chunk(chunk, sc.refs(t), refs, len(sc), owner_class)
                            buf = chunk.first(0x0013).tobytes()
                            listed = {struct.unpack_from("<H", buf, 4 + 6 * k)[0]
                                      for k in range(struct.unpack_from("<I", buf)[0])}
                            data = _rebuild(chunk, lambda c: _blank(c, listed))
                            after = pblock.ParamBlock2.from_chunk(chunks.index(data)[0], sc.refs(t), refs,
                                                                  len(sc), owner_class)
                            self.assertEqual({p.id: p.values for p in after}, {p.id: p.values for p in before})
                        checked += 1
                        classes.add(owner_class)
        self.assertGreater(checked, 0)
        for wanted in ((0x0C10, (0x230, 0)), (0x0C10, (0x2D0, 0)), (0x0C10, (0x6EC3730C, 0)),
                       (0x0C10, (0x2B0, 0)), (0x0C00, (0x37BF3F2F, 0x7034695C)), (0x0C00, (0x200, 0)),
                       (0x0030, (0x7BF61478, 0x522E4705)), (0x0F00, (0x73BAB286, 0x77F8FD0C)),
                       (0x0810, (0x765F3FE6, 0x15716C20))):
            self.assertIn(wanted, classes)


class OwnerSlotsOfLightAndRenderer(unittest.TestCase):
    """environment_owner's Skylight sky color map (block 0, 2: the light's slot 2, a Bitmap) and V-Ray's image filter
    (blocks 2 and 3, 185: the renderer's slot 1, a VRayLanczosFilter), read through 0x0013 and again blanked like a
    format-14000 block, where only owner_slots.py names the slot (maxdrop-zuw.2)."""

    # owner -> {block id: (parameter id, owner slot, the target's (superclass, class id))}
    CASES = {(0x0030, (0x7BF61478, 0x522E4705)): {0: (2, 2, (0x0C10, (0x240, 0)))},  # Skylight: a Bitmap
             (0x0F00, (0x73BAB286, 0x77F8FD0C)): {2: (185, 1, (0x10A0, (0x71605479, 0x6ADF0691))),
                                                  3: (185, 1, (0x10A0, (0x71605479, 0x6ADF0691)))}}  # V-Ray 5

    def test_blanked_blocks_take_the_class_slot(self):
        cfb = importlib.import_module(_PKG + ".reader.cfb")
        scene = importlib.import_module(_PKG + ".reader.scene")
        seen = set()
        with cfb.CompoundFile(os.path.join(ROOT, "tests", "fixtures", "environment_owner.max")) as cf:
            sc = scene.Scene.from_file(cf)
            for i in range(len(sc)):
                owner = sc.entry(i)
                if owner is None or (owner.superclass, tuple(owner.class_id)) not in self.CASES:
                    continue
                owner_class = (owner.superclass, owner.class_id)
                want = self.CASES[(owner.superclass, tuple(owner.class_id))]
                refs = sc.refs(i)
                for t in refs.values():
                    te = sc.entry(t)
                    if te is None or te.superclass != 0x82:
                        continue
                    chunk = sc.chunk(t)
                    block_id = pblock.ParamBlock2.from_chunk(chunk).block_id
                    if block_id not in want:
                        continue
                    pid, slot, target_class = want[block_id]
                    target = refs.get(slot)
                    with self.subTest(owner=i, block=block_id):
                        self.assertIsNotNone(target)
                        self.assertEqual((sc.entry(target).superclass, tuple(sc.entry(target).class_id)), target_class)
                        before = pblock.ParamBlock2.from_chunk(chunk, sc.refs(t), refs, len(sc), owner_class)
                        self.assertEqual(before.get(pid), Reference(target))  # through 0x0013
                        data = _rebuild(chunk, lambda c: _blank(c, {pid}))
                        after = pblock.ParamBlock2.from_chunk(chunks.index(data)[0], sc.refs(t), refs, len(sc),
                                                              owner_class)
                        self.assertEqual(after.get(pid), Reference(target))
                    seen.add((owner.superclass, block_id))
        self.assertEqual(seen, {(0x0030, 0), (0x0F00, 2), (0x0F00, 3)})


# block 0's coords parameter: Checker, Bitmap, Gradient, Noise, Dent
COORDINATES = {(0x0C10, (0x200, 0)): 7, (0x0C10, (0x240, 0)): 14, (0x0C10, (0x270, 0)): 19,
               (0x0C10, (0x234, 0)): 12, (0x0C10, (0x218, 0)): 9}
SC_UVGEN, SC_XYZGEN = 0x0C20, 0x0C30


class CoordinatesOnFixtures(unittest.TestCase):
    """A map's coords parameter (block 0) is an owner reference its 0x0013 does not list, mostly stored as -1: it is
    the owner's slot 0, the UVGen (Noise, Dent: the XYZGen) 3ds Max reports (maxdrop-zuw.3)."""

    def _blocks(self, path):
        """(owner index, owner class, its block 0 as ParamBlock2, the owner's references) of every coords owner."""
        cfb = importlib.import_module(_PKG + ".reader.cfb")
        scene = importlib.import_module(_PKG + ".reader.scene")
        with cfb.CompoundFile(path) as cf:
            sc = scene.Scene.from_file(cf)
            for i in range(len(sc)):
                owner = sc.entry(i)
                if owner is None or (owner.superclass, tuple(owner.class_id)) not in COORDINATES:
                    continue
                refs, owner_class = sc.refs(i), (owner.superclass, owner.class_id)
                for t in refs.values():
                    te = sc.entry(t)
                    if te is None or te.superclass != 0x82:
                        continue
                    pb = pblock.ParamBlock2.from_chunk(sc.chunk(t), sc.refs(t), refs, len(sc), owner_class)
                    if pb.block_id == 0:
                        yield i, owner_class, pb, refs, sc

    def test_corona_lights_checkers(self):
        found = []
        for i, owner_class, pb, refs, sc in self._blocks(os.path.join(ROOT, "tests", "fixtures", "corona_lights.max")):
            if tuple(owner_class[1]) != (0x200, 0):
                continue
            coords = pb.get(7)
            self.assertIsNotNone(coords.index, i)
            entry = sc.entry(coords.index)
            self.assertEqual((entry.superclass, tuple(entry.class_id)), (SC_UVGEN, (0x100, 0)))  # Placement
            self.assertEqual(coords.index, refs[0])
            found.append(i)
        self.assertEqual(len(found), 2)

    def test_every_fixture_map_names_its_coordinates(self):
        counts = dict.fromkeys(COORDINATES, 0)
        for path in sorted(glob.glob(os.path.join(ROOT, "tests", "fixtures", "*.max"))):
            for i, owner_class, pb, refs, sc in self._blocks(path):
                key = (owner_class[0], tuple(owner_class[1]))
                with self.subTest(fixture=os.path.basename(path), owner=i):
                    self.assertIsNotNone(refs.get(0))
                    coords = pb.get(COORDINATES[key])
                    self.assertEqual(coords, Reference(refs.get(0)))
                    self.assertEqual(sc.entry(coords.index).superclass,
                                     SC_XYZGEN if key[1] in ((0x234, 0), (0x218, 0)) else SC_UVGEN)
                counts[key] += 1
        self.assertTrue(all(counts.values()), counts)


class HeaderOnFixtures(unittest.TestCase):
    """docs/FORMAT.md's header rows on every ParamBlock2 of every fixture's Scene stream: the owner's object index
    names an object that references the block; 0x0009's first u32 is the owner's class index (its chunk id); 0x000B
    gives the owner's ClassID, then its superclass where 0x0009 has the class index (every 0x000B owner of the
    fixtures is of superclass 0x1160, so that half is not told apart from a constant yet)."""

    def test_header_names_the_owner_and_its_class(self):
        cfb = importlib.import_module(_PKG + ".reader.cfb")
        scene = importlib.import_module(_PKG + ".reader.scene")
        seen = {0x0009: 0, 0x000B: 0}
        for path in sorted(glob.glob(os.path.join(ROOT, "tests", "fixtures", "*.max"))):
            with cfb.CompoundFile(path) as cf:
                sc = scene.Scene.from_file(cf)
                for i in range(len(sc)):
                    entry = sc.entry(i)
                    if entry is None or entry.superclass != 0x82:
                        continue
                    chunk = sc.chunk(i)
                    head_, skip = chunk.first(0x0009), 0
                    if head_ is None:
                        head_, skip = chunk.first(0x000B), 8
                    with self.subTest(fixture=os.path.basename(path), block=i):
                        self.assertIsNotNone(head_)
                        first, _block_id, _version, _count, owner = struct.unpack_from("<IHIHI", head_.view(), skip)
                        self.assertTrue(0 <= owner < len(sc))
                        self.assertIn(i, sc.refs(owner).values())
                        owner_entry = sc.entry(owner)
                        if skip:
                            self.assertEqual(struct.unpack_from("<II", head_.view()), tuple(owner_entry.class_id))
                            self.assertEqual(first, owner_entry.superclass)
                        else:
                            self.assertEqual(first, sc.chunk(owner).id)
                        seen[head_.id] += 1
        self.assertGreater(seen[0x0009], 0)
        self.assertGreater(seen[0x000B], 0)


class OldParamBlock(unittest.TestCase):
    def entry(self, index, cid, payload, controller=False):
        return container(0x0002, leaf(0x0003, struct.pack("<I", index)), *([leaf(0x0004)] if controller else []),
                         leaf(cid, payload))

    def test_values_by_index(self):
        data = container(0x08, leaf(0x0001, struct.pack("<I", 5)), leaf(0x0005, b"\x02\x00"),
                         self.entry(0, 0x0100, f32(0.1)), self.entry(1, 0x0101, i32(4), True),
                         self.entry(2, 0x0102, f32(1, 0.5, 0)), self.entry(3, 0x0103, f32(1, 2, 3)),
                         self.entry(4, 0x0104, i32(1)))
        pb = pblock.ParamBlock.from_chunk(chunks.index(data)[0])
        self.assertEqual(pb.indices(), [0, 1, 2, 3, 4])
        self.assertAlmostEqual(pb.get(0), 0.1, places=6)
        self.assertEqual((pb.get(1), pb.get(2), pb.get(3), pb.get(4)), (4, (1.0, 0.5, 0.0), (1.0, 2.0, 3.0), 1))
        self.assertEqual([pb.type(i) for i in range(5)], [0, 1, 2, 3, 4])
        self.assertIsNone(pb.get(9))
        self.assertEqual(pb.issues, ())

    def test_damaged(self):
        with self.assertRaises(ChunkError):
            pblock.ParamBlock.from_chunk(chunks.index(leaf(0x08, b"x"))[0])
        data = container(0x08, leaf(0x0002, b"x"), container(0x0002, leaf(0x0100, f32(1))),
                         self.entry(0, 0x0102, f32(1)), self.entry(1, 0x0100, f32(2)))
        pb = pblock.ParamBlock.from_chunk(chunks.index(data)[0])
        self.assertEqual(pb.get(1), 2.0)
        self.assertIsNone(pb.get(0))
        self.assertEqual(len(pb.issues), 3)

    def test_declared_count(self):
        data = container(0x08, leaf(0x0001, struct.pack("<I", 3)), self.entry(0, 0x0100, f32(1)))
        pb = pblock.ParamBlock.from_chunk(chunks.index(data)[0])
        self.assertEqual(pb.issues, ("0x0001 announces 3 parameters, 1 found",))

    def test_controllers(self):
        """A parameter a controller holds: an empty 0x0200 + type, no value; its controller at the block's reference
        slot of its rank among such parameters, in index order (maxdrop-6n0.6.32)."""
        data = container(0x08, leaf(0x0001, struct.pack("<I", 4)), self.entry(3, 0x0202, b"", True),
                         self.entry(0, 0x0200, b"", True), self.entry(1, 0x0100, f32(2), True),
                         self.entry(5, 0x0204, b"", True))
        pb = pblock.ParamBlock.from_chunk(chunks.index(data)[0])
        self.assertEqual([pb.controller(i) for i in (0, 1, 3, 5, 9)], [0, None, 1, 2, None])
        self.assertEqual(pb.controller_slots(), 3)
        self.assertEqual([pb.get(i) for i in (0, 3, 5)], [None, None, None])
        self.assertEqual([pb.type(i) for i in (0, 1, 3, 5)], [0, 0, 2, 4])
        self.assertEqual(pb.get(1), 2.0)
        self.assertEqual(pb.issues, ())

    def test_controllers_on_fixtures(self):
        """The fixtures' old blocks that animate entries: each such entry's slot holds a controller of its type (a
        Bezier Float for a float, int or bool, a Bezier Color for a color), and the block has one reference per such
        entry. stack_basic's Noise block animates entry 7 alone (slot 0); the Standard shader blocks animate entry 2,
        a color, second (slot 1)."""
        cfb = importlib.import_module(_PKG + ".reader.cfb")
        scene = importlib.import_module(_PKG + ".reader.scene")
        classids = importlib.import_module(_PKG + ".reader.classids")
        seen = {}
        for name in ("stack_basic", "standard_physical", "standard_shaders"):
            with cfb.CompoundFile(os.path.join(ROOT, "tests", "fixtures", name + ".max")) as cf:
                sc = scene.Scene.from_file(cf)
                for i in range(len(sc)):
                    entry = sc.entry(i)
                    if entry is None or entry.superclass != classids.SC_PARAMETER_BLOCK or not sc.refs(i):
                        continue
                    pb = pblock.ParamBlock.from_chunk(sc.chunk(i))
                    animated = [k for k in pb.indices() if pb.controller(k) is not None]
                    refs = sc.refs(i)
                    with self.subTest(fixture=name, block=i):
                        self.assertEqual(sorted(refs), list(range(len(animated))))
                        for k in animated:
                            c = sc.entry(refs[pb.controller(k)])
                            want = classids.BEZIER_COLOR if pb.type(k) == 2 else classids.BEZIER_FLOAT
                            if pb.type(k) == 4 and c.class_id != classids.BEZIER_FLOAT:
                                continue  # a bool's On/Off controller: not a class the reader knows
                            self.assertEqual(c.class_id, want)
                    seen[name] = [(k, pb.controller(k)) for k in animated][:2]
        self.assertEqual(seen["stack_basic"], [(7, 0)])
        self.assertEqual(seen["standard_physical"], [(0, 0), (2, 1)])
        self.assertEqual(seen["standard_shaders"], [(0, 0), (2, 1)])


if __name__ == "__main__":
    unittest.main()
