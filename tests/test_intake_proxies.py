# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests of the proxy files (.vrmesh, .cgeo) maxdrop/intake/archive/ writes from a scene pack: which, what is left out
and how it is said, the marker of an earlier unpack, and a pack from the zip to the proxy's mesh. No Blender.

    python -I -m unittest discover tests
"""
import errno
import importlib
import json
import os
import random
import shutil
import stat
import struct
import sys
import tempfile
import types
import unittest
import zipfile
from unittest import mock

_TESTS = "maxdrop_tests"  # tests/ as a package: its files share their support modules, alone or under discover
if _TESTS not in sys.modules:
    _tests = types.ModuleType(_TESTS)
    _tests.__path__ = [os.path.dirname(os.path.abspath(__file__))]
    sys.modules[_TESTS] = _tests
from maxdrop_tests.intake_support import (  # noqa: E402 (after the loader)
    archive, Base, files_under, PackError, patch_entry, read, ROOT, write,
)
from maxdrop_tests.unit.cgeo_support import block, cgeo, MESH, mesh  # noqa: E402
from maxdrop_tests.unit.vrmesh_support import GEOMETRY, mesh_channels, older, voxel, vrmesh  # noqa: E402

try:
    import numpy
except ImportError:  # optional here: CI installs it, Blender ships it
    numpy = None

FIXTURES = os.path.join(ROOT, "tests", "fixtures")
TRIANGLE = [(0, 0, 0), (1, 0, 0), (0, 1, 0)], [(0, 1, 2)]
NOT_VRMESH = "not a .vrmesh file of a layout MaxDrop reads"
UNREADABLE = "not a .vrmesh file MaxDrop can read: "
VRMESH = vrmesh([[(GEOMETRY, voxel(mesh_channels(*TRIANGLE)))]])
OLDER = older([[(GEOMETRY, voxel(mesh_channels(*TRIANGLE, packed=False)))]])
CGEO = cgeo([block(MESH, mesh(*TRIANGLE))])
LONG = VRMESH + random.Random(1).randbytes(20000)  # zipfile hands out what precedes the damage: it reads 4 KiB at once
ALL_OUT = "every proxy file left out: with them the scene is over "


def naming(*names):
    return lambda _max_path: list(names)


class Proxies(Base):
    def unpack(self, path, *names, **options):
        return archive.unpack(path, dest_parent=self.out, references=naming(*names), **options)

    def assert_holds(self, result, *names):
        self.assertEqual(self.listing(result.folder), sorted((archive.MARKER, "room.max") + names))
        self.assertEqual(result.written, 1 + len(names))
        self.assertEqual(self.marker(result.folder)["files"], 1 + len(names))

    def marker(self, folder):
        return json.loads(read(os.path.join(folder, archive.MARKER)))


class Written(Proxies):
    def test_only_the_proxies_the_scene_names(self):
        path = self.pack([("p/room.max", b"MAX"), ("p/proxy/Tree.VRMESH", VRMESH), ("p/chair.cgeo", CGEO),
                          ("p/unused.vrmesh", VRMESH), ("p/a.jpg", b"A"), ("p/tree.abc", b"Ogawa")])
        r = self.unpack(path, "tree.vrmesh", "chair.cgeo", "a.jpg", "tree.abc")
        self.assert_holds(r, "Tree.VRMESH", "chair.cgeo", "a.jpg")
        self.assertEqual((r.unwanted, r.skipped, r.refused), (1, {".abc": 1}, []))
        self.assertEqual(read(os.path.join(r.folder, "Tree.VRMESH")), VRMESH)
        self.assertEqual(self.marker(r.folder)["wanted"], ["a.jpg", "chair.cgeo", "tree.vrmesh"])

    def test_every_proxy_when_the_names_cannot_be_read(self):
        path = self.pack([("room.max", b"MAX"), ("a.vrmesh", VRMESH), ("b.cgeo", CGEO), ("c.jpg", b"C")])
        r = archive.unpack(path, dest_parent=self.out, references=lambda _p: None)
        self.assert_holds(r, "a.vrmesh", "b.cgeo", "c.jpg")

    def test_the_listing_counts_them_apart(self):
        path = self.pack([("room.max", b"MAX"), ("x/a.vrmesh", VRMESH), ("y/A.vrmesh", VRMESH), ("b.cgeo", CGEO),
                          ("c.jpg", b"C"), ("CON.vrmesh", VRMESH), ("d.txt", b"D")])
        listing = archive.list_pack(path)
        self.assertEqual((listing.assets, listing.proxies, listing.skipped), (1, 2, 2))

    def test_a_refused_name(self):
        path = self.pack([("room.max", b"MAX"), ("a:b.vrmesh", VRMESH), ("NUL.cgeo", CGEO)])
        r = archive.unpack(path, dest_parent=self.out)
        self.assert_holds(r)
        self.assertEqual(r.refused, [("a:b.vrmesh", "character Windows cannot store"),
                                     ("NUL.cgeo", "reserved device name")])

    def test_a_stored_path_is_only_a_base_name(self):
        path = self.pack([("room.max", b"MAX"), ("../../a.vrmesh", VRMESH), ("C:\\x\\b.cgeo", CGEO)])
        before = files_under(self.tmp)
        r = archive.unpack(path, dest_parent=self.out)
        self.assert_holds(r, "a.vrmesh", "b.cgeo")
        self.assertEqual({os.path.dirname(p) for p in files_under(self.tmp) - before}, {r.folder})

    def test_a_link_is_not_a_proxy(self):
        link = zipfile.ZipInfo("a.vrmesh")
        link.create_system = 3
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        r = self.unpack(self.pack([("room.max", b"MAX"), (link, b"/etc/passwd")]), "a.vrmesh")
        self.assert_holds(r)
        self.assertEqual(r.not_regular, ["a.vrmesh"])


class FirstBytes(Proxies):
    """A name does not make a proxy file: what does not start as its kind does is removed before the folder is made."""

    def test_a_file_that_is_none_is_left_out(self):
        files = [("room.max", b"MAX"), ("a.vrmesh", b"MZ\x90"), ("b.cgeo", b"C:\\not one"), ("c.cgeo", VRMESH),
                 ("d.vrmesh", CGEO), ("e.vrmesh", b""), ("f.cgeo", b"C"), ("good.vrmesh", VRMESH)]
        path = self.pack(files)
        names = [n for n, _data in files[1:]]
        for references in (None, naming(*names)):
            with self.subTest(references=references is not None):
                r = archive.unpack(path, dest_parent=self.out, references=references)
                self.assert_holds(r, "good.vrmesh")
                self.assertEqual(r.refused, [(n, NOT_VRMESH if n.endswith(".vrmesh") else "not a .cgeo file")
                                             for n in names[:-1]])
                self.assertEqual(os.listdir(self.out), ["pack"])
                shutil.rmtree(r.folder)

    def test_a_farther_copy_of_one_that_is_none(self):
        path = self.pack([("s/room.max", b"MAX"), ("s/a.vrmesh", b"not one"), ("s/b.jpg", b"B"), ("far/b.jpg", b"F"),
                          ("far/A.vrmesh", VRMESH)])
        r = self.unpack(path, "a.vrmesh", "b.jpg")
        self.assert_holds(r, "b.jpg")
        self.assertEqual(r.collided, ["far/b.jpg"])
        self.assertEqual(r.refused, [("s/a.vrmesh", NOT_VRMESH),
                                     ("far/A.vrmesh", "not tried: the copy nearer the scene is " + NOT_VRMESH)])

    def fault(self, data, name):
        path = os.path.join(self.tmp, name)
        write(path, data)
        return archive.proxy_fault(path)

    def test_a_cgeo_head(self):
        for text, options in (("the byte C alone", dict(text=b"some words\n")),
                              ("a head longer than the file", dict(length=1 << 15)),
                              ("a head past the limit", dict(text=b"Version: 8\n" + b" " * (1 << 16))),
                              ("another first byte", dict(first=b"D"))):
            with self.subTest(text):
                self.assertEqual(self.fault(cgeo([block(MESH, mesh(*TRIANGLE))], **options), "a.cgeo"),
                                 "not a .cgeo file")
        # another version is the reader's to refuse, with its own line
        self.assertIsNone(self.fault(cgeo([block(MESH, mesh(*TRIANGLE))], version=b"9"), "a.cgeo"))

    def test_what_the_readers_read_passes(self):
        self.assertIsNone(self.fault(VRMESH, "a.vrmesh"))
        self.assertIsNone(self.fault(CGEO, "a.cgeo"))
        found = [n for n in os.listdir(FIXTURES) if archive.is_proxy(n)]
        self.assertGreaterEqual(len(found), 5)
        for name in found:
            self.assertIsNone(archive.proxy_fault(os.path.join(FIXTURES, name)), name)
        reader = self.reader("vrmesh")
        self.assertEqual((archive._VRMESH_MAGIC, archive._VRMESH_OLD_MAGIC), (reader.MAGIC, reader.OLD_MAGIC))
        self.assertEqual(archive._CGEO_HEAD_MAX, self.reader("cgeo").MAX_HEAD)

    @staticmethod
    def reader(name):
        return importlib.import_module("%s.reader.%s" % (archive.__name__.split(".")[0], name))

    def test_a_vrmesh_that_is_none_is_refused_in_the_readers_words(self):
        reader, size = self.reader("vrmesh"), len(OLDER)
        outside = [OLDER[:4] + struct.pack("<Q", at) + OLDER[12:] for at in (0, 11, size - 3, size, 1 << 40)]
        for data in [b"", b"vra", b"Ogawa" + bytes(50), CGEO, b"vray", OLDER[:11],
                     b"vray settings, one a line"] + outside:
            with self.subTest(data[:12]):
                fault = self.fault(data, "a.vrmesh")
                with self.assertRaises(reader.VrmeshError) as refused:
                    reader.read(os.path.join(self.tmp, "a.vrmesh"))
                self.assertEqual(fault, ("" if data[:4] != b"vray" else UNREADABLE) + str(refused.exception))

    @unittest.skipIf(numpy is None, "numpy missing")
    def test_a_vrmesh_the_reader_reads_is_no_fault(self):
        for data in (VRMESH, VRMESH[:-4], OLDER, OLDER + bytes(4)):  # with and without a closing 0
            self.assertIsNone(self.fault(data, "a.vrmesh"))
            self.reader("vrmesh").read(os.path.join(self.tmp, "a.vrmesh"))
        for data in (VRMESH[:30], OLDER[:-1]):  # past the head it is the reader's to refuse
            self.assertIsNone(self.fault(data, "a.vrmesh"))

    def test_the_older_layout_in_a_pack_and_a_text_that_starts_like_it(self):
        path = self.pack([("room.max", b"MAX"), ("old.vrmesh", OLDER), ("text.vrmesh", b"vray settings, one a line")])
        r = self.unpack(path, "old.vrmesh", "text.vrmesh")
        self.assert_holds(r, "old.vrmesh")
        (name, fault), = r.refused
        self.assertEqual(name, "text.vrmesh")
        self.assertRegex(fault, "^" + UNREADABLE + r"its voxel tables are at \d+, outside the file's 25 bytes$")

    def test_a_farther_copy_of_a_damaged_older_one(self):
        """The reason ends the sentence "the copy nearer the scene is ..."."""
        path = self.pack([("s/room.max", b"MAX"), ("s/a.vrmesh", b"vray"), ("far/A.vrmesh", OLDER)])
        fault = "not a .vrmesh file MaxDrop can read: the file ends inside its head"
        self.assertEqual(self.unpack(path, "a.vrmesh").refused, [
            ("s/a.vrmesh", fault), ("far/A.vrmesh", "not tried: the copy nearer the scene is " + fault)])

    def test_a_link_in_its_place_ends_the_unpack(self):
        outside = os.path.join(self.tmp, "outside.txt")

        class Linking(archive.ZipBackend):
            def extract_proxies(self, path, wanted, staging, budget, labels):
                done = super().extract_proxies(path, wanted, staging, budget, labels)
                os.link(os.path.join(staging, "a.vrmesh"), outside)
                return done
        self.addCleanup(archive._BACKENDS.__setitem__, "zip", archive._BACKENDS["zip"])
        archive._BACKENDS["zip"] = Linking()
        with self.assertRaisesRegex(PackError, "wrote other files than asked for"):
            self.unpack(self.pack([("room.max", b"MAX"), ("a.vrmesh", b"not one")]), "a.vrmesh")
        self.assertEqual(read(outside), b"not one")
        self.assertEqual(os.listdir(self.out), [])


class LeftOut(Proxies):
    """A pack that imports without its proxies does not stop importing for them."""

    def pack_of(self, *more, **options):
        return self.pack([("room.max", b"M" * 100), ("a.jpg", b"A" * 100), ("a.vrmesh", VRMESH)] + list(more),
                         compression=zipfile.ZIP_STORED, **options)

    def both_ways(self, path, *names, limits=archive.DEFAULT_LIMITS):
        """The unpack of names, then of every file, each into a folder of its own."""
        return [archive.unpack(path, dest_parent=tempfile.mkdtemp(dir=self.tmp), references=references, limits=limits)
                for references in (naming(*names), None)]

    def test_a_proxy_over_the_limit_of_one_file(self):
        big = VRMESH + b"\0" * 5000
        path = self.pack_of(("big.vrmesh", big))
        for r in self.both_ways(path, "a.jpg", "a.vrmesh", "big.vrmesh", limits=archive.Limits(file_bytes=4096)):
            self.assert_holds(r, "a.jpg", "a.vrmesh")
            self.assertEqual(r.refused, [("big.vrmesh", "larger than 4.0 KiB, the most MaxDrop unpacks for one file")])

    def test_an_encrypted_proxy_and_one_of_an_unknown_method(self):
        path = self.pack_of(("secret.vrmesh", VRMESH), ("odd.cgeo", CGEO))
        patch_entry(path, "secret.vrmesh", flags=0x1)
        patch_entry(path, "odd.cgeo", method=9)
        for r in self.both_ways(path, "a.jpg", "a.vrmesh", "secret.vrmesh", "odd.cgeo"):
            self.assert_holds(r, "a.jpg", "a.vrmesh")
            self.assertEqual([n for n, _reason in r.refused], ["secret.vrmesh", "odd.cgeo"])
            self.assertEqual(r.refused[0][1], "password-protected")
            self.assertIn("compression method 9", r.refused[1][1])

    def test_a_copy_that_can_be_read_is_written(self):
        path = self.pack([("s/room.max", b"MAX"), ("s/a.vrmesh", b"locked"), ("far/away/a.vrmesh", VRMESH)])
        patch_entry(path, "s/a.vrmesh", flags=0x1)
        r = self.unpack(path, "a.vrmesh")
        self.assert_holds(r, "a.vrmesh")
        self.assertEqual(read(os.path.join(r.folder, "a.vrmesh")), VRMESH)

    def test_all_of_them_when_the_scene_fits_only_without(self):
        path = self.pack_of(("b.cgeo", CGEO))
        self.assertGreater(len(VRMESH) + len(CGEO), 200)
        for limits, limit in ((archive.Limits(total_bytes=300), "the limit of 300 bytes for one pack"),
                              (archive.Limits(files=3), "the limit of 3 files for one pack")):
            with self.subTest(limit):
                for r in self.both_ways(path, "a.jpg", "a.vrmesh", "b.cgeo", limits=limits):
                    self.assert_holds(r, "a.jpg")
                    self.assertEqual(r.refused, [("a.vrmesh", ALL_OUT + limit), ("b.cgeo", ALL_OUT + limit)])
        usage = types.SimpleNamespace(free=250)
        with mock.patch.object(archive.shutil, "disk_usage", lambda _folder: usage):
            for r in self.both_ways(path, "a.jpg", "a.vrmesh", "b.cgeo", limits=archive.Limits(free_margin=0)):
                self.assert_holds(r, "a.jpg")
                self.assertEqual({reason for _n, reason in r.refused}, {ALL_OUT + "the free disk space"})

    def test_proxies_left_out_for_space_come_once_there_is_room(self):
        path = self.pack_of()
        names = ("a.jpg", "a.vrmesh")
        limits = archive.Limits(free_margin=0)
        room = 200 + len(VRMESH)
        for references in (naming(*names), lambda _p: None):
            out = tempfile.mkdtemp(dir=self.tmp)

            def unpack(free, out=out, references=references):
                usage = types.SimpleNamespace(free=free)
                with mock.patch.object(archive.shutil, "disk_usage", lambda _folder: usage):
                    seen = archive.preview(path, "room.max", False, out, references=references)
                    r = archive.unpack(path, dest_parent=out, references=references, limits=limits)
                self.assertEqual(seen, (r.mode, r.max_path))
                return r
            short = unpack(250)
            self.assert_holds(short, "a.jpg")
            for free in (0, 250):  # still no room: no further folder, and the line again
                again = unpack(free)
                self.assertEqual((again.mode, again.folder), ("reused", short.folder))
                self.assertEqual(again.refused, short.refused)
            whole = unpack(room + 100)
            self.assertEqual((whole.mode, whole.folder), ("unpacked", os.path.join(out, "pack (2)")))
            self.assert_holds(whole, *names)
            for free in (250, 1 << 40):  # the whole one serves from now on, room or not
                last = unpack(free)
                self.assertEqual((last.mode, last.folder, last.refused), ("reused", whole.folder, []))

    def test_a_marker_whose_no_space_is_damaged(self):
        for value in (None, 3, [], {}, {"needs": "9"}, {"needs": -1, "files": ["a.vrmesh"]}):
            self.assertEqual(archive._left_for_space({"no_space": value}), (0, []), value)
        self.assertEqual(archive._left_for_space({"no_space": {"needs": 9, "files": ["b", 3, "a"]}}), (9, ["a", "b"]))

    def test_a_pack_over_a_limit_without_them_too(self):
        path = self.pack_of()
        before = files_under(self.tmp)
        for limits, message in ((archive.Limits(total_bytes=150), "unpacks to more than 150 bytes"),
                                (archive.Limits(files=1), "needs 2 files, more than the 1"),
                                (archive.Limits(free_margin=1 << 62), "Not enough free space")):
            for references in (naming("a.jpg", "a.vrmesh"), None):
                with self.subTest(message, named=references is not None):
                    with self.assertRaisesRegex(PackError, message):
                        archive.unpack(path, dest_parent=self.out, references=references, limits=limits)
                    self.assert_clean(before)


class Damaged(Proxies):
    """An entry whose data cannot be unpacked: a proxy is left out, anything else still ends the unpack."""

    NAMES = ("a.jpg", "bad.vrmesh", "good.vrmesh", "z.cgeo")
    zips = sys.modules[archive.__name__ + ".zips"]

    def pack_of(self, bad="bad.vrmesh", method=zipfile.ZIP_STORED, damage=None):
        """A pack of NAMES and an .ies, the entry bad damaged: by damage(data, info), else one byte in its middle."""
        files = {"room.max": b"MAX" * 100, "a.jpg": b"A" * 100, "bad.vrmesh": LONG, "good.vrmesh": VRMESH,
                 "l.ies": b"IESNA" * 20, "z.cgeo": CGEO}
        path = self.pack([("p/" + n, d) for n, d in files.items()], compression=method)
        data = bytearray(read(path))
        with zipfile.ZipFile(path) as z:
            info = z.getinfo("p/" + bad)
        if damage is None:
            data[info.header_offset + 30 + len(info.orig_filename) + info.compress_size // 2] ^= 0x55
        else:
            damage(data, info)
        write(path, bytes(data))
        return path

    def assert_left_out(self, path, *others):
        for references in (naming(*self.NAMES), None):
            with self.subTest(named=references is not None):
                r = archive.unpack(path, dest_parent=self.out, references=references)
                self.assert_holds(r, "a.jpg", "good.vrmesh", "z.cgeo", *(["l.ies"] if references is None else []))
                self.assertEqual(r.refused, [("p/bad.vrmesh", archive.DAMAGED)])
                self.assertEqual(r.backend, "zipfile")
                for name in ("good.vrmesh", "z.cgeo"):
                    self.assertEqual(read(os.path.join(r.folder, name)), CGEO if name == "z.cgeo" else VRMESH)
                self.assertEqual(os.listdir(self.out), ["pack"])
                shutil.rmtree(r.folder)

    def test_beside_a_good_one_and_a_map(self):
        for method in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED, zipfile.ZIP_BZIP2, zipfile.ZIP_LZMA):
            for chunk in (1 << 20, 16):  # 16: most of the file is on the disk before its damage shows
                with self.subTest(method=method, chunk=chunk), mock.patch.object(self.zips, "_CHUNK", chunk):
                    self.assert_left_out(self.pack_of(method=method))

    def test_a_local_header_that_is_none(self):
        def damage(data, info):
            data[info.header_offset] ^= 0x55
        self.assert_left_out(self.pack_of(damage=damage))

    def test_data_that_ends_too_early(self):
        def damage(data, info):  # the last entry's place, right before the central directory
            end = bytes(data).rindex(b"PK\x05\x06")
            directory = struct.unpack_from("<L", data, end + 16)[0]
            record = bytes(data).index(b"p/bad.vrmesh", directory) - 46
            for at in (record + 20, record + 24):  # the packed and the unpacked size: past the end of the file
                struct.pack_into("<L", data, at, len(data) * 2)
        self.assert_left_out(self.pack_of(damage=damage))

    def test_a_size_that_lies(self):
        path = self.pack([("room.max", b"MAX"), ("a.jpg", b"A"), ("b.vrmesh", LONG)])
        patch_entry(path, "b.vrmesh", size=10000)
        seen = []
        with mock.patch.object(self.zips, "_CHUNK", 16):
            r = self.unpack(path, "a.jpg", "b.vrmesh", watch=seen.append)
        self.assert_holds(r, "a.jpg")
        self.assertEqual(r.refused, [("b.vrmesh", archive.DAMAGED)])
        self.assertTrue(4000 < max(seen) <= 4 + 10000, max(seen))

    def test_every_one_damaged(self):
        path = self.pack([("room.max", b"MAX"), ("a.vrmesh", VRMESH), ("b.vrmesh", VRMESH)],
                         compression=zipfile.ZIP_STORED)
        write(path, read(path).replace(VRMESH, VRMESH[:-1] + b"X"))
        for references in (naming("a.vrmesh", "b.vrmesh"), None):
            r = archive.unpack(path, dest_parent=tempfile.mkdtemp(dir=self.tmp), references=references)
            self.assert_holds(r)
            self.assertEqual(r.refused, [("a.vrmesh", archive.DAMAGED), ("b.vrmesh", archive.DAMAGED)])

    def test_a_farther_copy_is_not_tried(self):
        path = self.pack([("s/room.max", b"MAX"), ("s/a.vrmesh", VRMESH[:-1] + b"Y"), ("s/b.jpg", b"B"),
                          ("far/b.jpg", b"F"), ("far/A.vrmesh", VRMESH)], compression=zipfile.ZIP_STORED)
        write(path, read(path).replace(VRMESH[:-1] + b"Y", VRMESH[:-1] + b"X"))
        r = self.unpack(path, "a.vrmesh", "b.jpg")
        self.assert_holds(r, "b.jpg")
        self.assertEqual(r.collided, ["far/b.jpg"])
        self.assertEqual(r.refused, [("s/a.vrmesh", archive.DAMAGED),
                                     ("far/A.vrmesh", "not tried: the copy nearer the scene is " + archive.DAMAGED)])

    def test_the_folder_is_used_again(self):
        path = self.pack_of()
        first = self.unpack(path, *self.NAMES)
        again = self.unpack(path, *self.NAMES)
        self.assertEqual((again.mode, again.folder), ("reused", first.folder))
        self.assertEqual(self.listing(self.out), ["pack"])

    def assert_ends(self, path, message, error=PackError, **options):
        before = files_under(self.tmp)
        for references in (naming("l.ies", *self.NAMES), None):
            with self.subTest(message, named=references is not None):
                with self.assertRaisesRegex(error, message):
                    archive.unpack(path, dest_parent=self.out, references=references, **options)
                self.assert_clean(before)

    def test_anything_else_damaged_ends_the_unpack(self):
        for bad in ("room.max", "a.jpg", "l.ies"):
            self.assert_ends(self.pack_of(bad), "Could not unpack p/%s .*CRC" % bad)

    def test_a_failed_write_ends_the_unpack(self):
        """Of a proxy that is whole, and of one whose damage comes after what could not be written."""
        for name in ("good.vrmesh", "bad.vrmesh"):
            def failing(path, mode, name=name):
                f = open(path, mode)
                if os.path.basename(path) != name:
                    return f

                def write_to(_data):
                    raise OSError(errno.ENOSPC, "No space left on device")
                return mock.MagicMock(write=write_to, __enter__=lambda me: me, __exit__=lambda *_exc: f.close())
            with mock.patch.object(self.zips, "open", failing, create=True), \
                    mock.patch.object(self.zips, "_CHUNK", 16):
                self.assert_ends(self.pack_of(), "Could not unpack p/%s .*No space left" % name)

    def test_a_proxy_that_cannot_be_created_ends_the_unpack(self):
        def refusing(path, mode):
            if path.endswith("good.vrmesh"):
                raise PermissionError(errno.EACCES, "Permission denied")
            return open(path, mode)
        with mock.patch.object(self.zips, "open", refusing, create=True):
            self.assert_ends(self.pack_of(), "Could not unpack p/good.vrmesh .*Permission denied")

    def test_a_failed_read_of_the_archive_ends_the_unpack(self):
        """An error of the disk the archive is on is no damage of the entry."""
        original = zipfile.ZipExtFile.read

        def failing(me, n=-1):
            if me.name.endswith("good.vrmesh"):
                raise OSError(errno.EIO, "Input/output error")
            return original(me, n)
        with mock.patch.object(zipfile.ZipExtFile, "read", failing):
            self.assert_ends(self.pack_of(), "Could not unpack p/good.vrmesh .*Input/output error")

    def test_a_limit_met_at_a_proxy_ends_the_unpack(self):
        policy = sys.modules[archive.__name__ + ".policy"]
        path = self.pack_of()
        clock = types.SimpleNamespace(now=0.0)

        def late(n):  # past the scene, the map and the .ies: a proxy file is being written
            clock.now += 1000.0 if n > 500 else 0.0
        with mock.patch.object(policy, "time", types.SimpleNamespace(monotonic=lambda: clock.now)):
            self.assert_ends(path, "longer than 900 seconds", watch=late)

        def stop(n):
            if n > 500:
                raise archive.Cancelled()
        self.assert_ends(path, "cancelled", error=archive.Cancelled, watch=stop)


class EarlierUnpack(Proxies):
    """Whether a folder an earlier unpack made serves a scene that names proxy files."""

    def setUp(self):
        super().setUp()
        self.path = self.pack([("room.max", b"MAX"), ("a.jpg", b"A"), ("a.vrmesh", VRMESH)])

    def unpacked_by_1_3_0(self, path, folder, scene, files, wanted, **fields):
        """The folder MaxDrop 1.3.0 left: no proxy file, a marker that says nothing of them."""
        os.makedirs(folder)
        for name in files:
            write(os.path.join(folder, name), b"MAX")
        self.write_marker(path, folder, scene, len(files), wanted=wanted, **fields)

    def unpacked_by_1_4_0(self, path, folder, scene, files, wanted, **fields):
        """The folder MaxDrop 1.4.0 left: a .vrmesh of the older layout is not in it, and no word of that."""
        self.unpacked_by_1_3_0(path, folder, scene, files, wanted, proxies=["cgeo", "vrmesh"], **fields)

    def asked_twice(self, path, out, references):
        """(mode, folder) of unpack(), after preview() said the same."""
        seen = archive.preview(path, "room.max", False, out, references=references)
        r = archive.unpack(path, dest_parent=out, references=references)
        self.assertEqual(seen, (r.mode, r.max_path))
        return r.mode, r.folder

    def write_marker(self, path, folder, scene, files, **fields):
        data = dict(archive._ident(path, os.stat(path)), format=1, scene=scene, files=files, **fields)
        write(os.path.join(folder, archive.MARKER), json.dumps(data).encode())

    def test_1_3_0_without_a_list(self):
        old = os.path.join(self.out, "pack")
        self.unpacked_by_1_3_0(self.path, old, "room.max", ["room.max", "a.jpg"], None)
        asked = []

        def unreadable(max_path):
            asked.append(max_path)
        for references in (naming("a.jpg", "b.max"), unreadable, None):
            r = archive.unpack(self.path, dest_parent=self.out, references=references)
            self.assertEqual((r.mode, r.folder), ("reused", old))
        before = {p: read(p) for p in files_under(old)}
        names = naming("a.jpg", "a.vrmesh")
        new = os.path.join(self.out, "pack (2)")
        self.assertEqual(archive.preview(self.path, "room.max", False, self.out, references=names),
                         ("unpacked", os.path.join(new, "room.max")))
        r = archive.unpack(self.path, dest_parent=self.out, references=names)
        self.assertEqual((r.mode, r.folder), ("unpacked", new))
        self.assert_holds(r, "a.jpg", "a.vrmesh")
        self.assertEqual({p: read(p) for p in files_under(old)}, before)
        again = archive.unpack(self.path, dest_parent=self.out, references=names)
        self.assertEqual((again.mode, again.folder), ("reused", new))
        self.assertEqual(asked, [os.path.join(old, "room.max")])

    def test_1_3_0_with_a_list(self):
        old = os.path.join(self.out, "pack")
        self.unpacked_by_1_3_0(self.path, old, "room.max", ["room.max", "a.jpg"], ["a.jpg"])
        self.assertEqual(self.unpack(self.path, "a.jpg").folder, old)
        # b.cgeo is not in the archive: one more unpack all the same, and only one
        r = self.unpack(self.path, "a.jpg", "b.cgeo")
        self.assertEqual((r.mode, r.folder), ("unpacked", os.path.join(self.out, "pack (2)")))
        again = self.unpack(self.path, "a.jpg", "b.cgeo")
        self.assertEqual((again.mode, again.folder), ("reused", r.folder))

    def test_a_proxy_left_out_does_not_unpack_again(self):
        path = self.pack([("room.max", b"MAX"), ("a.vrmesh", b"not one")], name="bad.zip")
        r = self.unpack(path, "a.vrmesh")
        self.assertEqual([n for n, _reason in r.refused], ["a.vrmesh"])
        self.assertEqual((self.unpack(path, "a.vrmesh").mode, self.listing(self.out)), ("reused", ["bad"]))

    def test_this_version_without_a_list_asks_nobody(self):
        r = archive.unpack(self.path, dest_parent=self.out)

        def never(_max_path):
            raise AssertionError("asked")
        self.assertEqual(archive.unpack(self.path, dest_parent=self.out, references=never).folder, r.folder)

    def test_a_marker_that_covers_less(self):
        folder = os.path.join(self.out, "pack")
        os.mkdir(folder)
        write(os.path.join(folder, "room.max"), b"MAX")
        for proxies in (["vrmesh"], [], None, "vrmesh cgeo", 3, [["vrmesh"], {}], {"vrmesh": 1, "cgeo": 1}):
            with self.subTest(proxies=proxies):
                self.write_marker(self.path, folder, "room.max", 1, wanted=None, proxies=proxies)
                marker, ident = archive._read_marker(folder), archive._ident(self.path, os.stat(self.path))
                max_path = os.path.join(folder, "room.max")
                self.assertTrue(archive._marker_matches(marker, ident, "room.max", naming("a.jpg"), max_path))
                self.assertFalse(archive._marker_matches(marker, ident, "room.max", naming("a.vrmesh"), max_path))
                self.assertFalse(archive._marker_matches(marker, ident, "room.max", {"a.cgeo"}, max_path))

    def test_a_damaged_list_matches_what_it_holds(self):
        folder = os.path.join(self.out, "pack")
        self.unpacked_by_1_3_0(self.path, folder, "room.max", ["room.max", "a.jpg"], ["a.jpg", ["b.jpg"], {}, 3])
        self.assertEqual(self.unpack(self.path, "a.jpg").folder, folder)
        self.assertEqual(self.unpack(self.path, "b.jpg").folder, os.path.join(self.out, "pack (2)"))

    def test_the_folder_of_a_pack_of_several_scenes(self):
        path = self.pack([("one.max", b"1"), ("two.max", b"2"), ("a.vrmesh", VRMESH)], name="two.zip")
        top = os.path.join(self.out, "two")
        self.unpacked_by_1_3_0(path, top, None, [], None)
        self.unpacked_by_1_3_0(path, os.path.join(top, "one"), "one.max", ["one.max"], None)
        self.assertTrue(archive._marker_matches(archive._read_marker(top), archive._ident(path, os.stat(path)), None))
        two = archive.unpack(path, "two.max", dest_parent=self.out, references=naming("a.vrmesh"))
        self.assertEqual((two.folder, self.listing(self.out)), (os.path.join(top, "two"), ["two"]))
        one = archive.unpack(path, "one.max", dest_parent=self.out, references=naming("a.vrmesh"))
        self.assertEqual((one.mode, one.folder), ("unpacked", os.path.join(top, "one (2)")))

    def test_1_4_0_without_its_older_vrmesh(self):
        """The folder holds the newer one of the pack's two."""
        path = self.pack([("room.max", b"MAX"), ("a.vrmesh", VRMESH), ("Old.vrmesh", OLDER)], name="older.zip")
        names = naming("a.vrmesh", "Old.vrmesh")
        for wanted in (["a.vrmesh", "old.vrmesh"], None):
            with self.subTest(wanted=wanted):
                out = tempfile.mkdtemp(dir=self.tmp)
                old, new = os.path.join(out, "older"), os.path.join(out, "older (2)")
                self.unpacked_by_1_4_0(path, old, "room.max", ["room.max", "a.vrmesh"], wanted)
                before = {p: read(p) for p in files_under(old)}
                self.assertEqual(self.asked_twice(path, out, names), ("unpacked", new))
                self.assertEqual(self.listing(new), sorted((archive.MARKER, "room.max", "a.vrmesh", "Old.vrmesh")))
                self.assertEqual(read(os.path.join(new, "Old.vrmesh")), OLDER)
                self.assertEqual({p: read(p) for p in files_under(old)}, before)
                self.assertEqual(self.asked_twice(path, out, names), ("reused", new))
                self.assertEqual(self.listing(out), ["older", "older (2)"])

    def test_1_4_0_with_every_vrmesh(self):
        for wanted in (["a.jpg", "a.vrmesh", "b.cgeo"], None):
            with self.subTest(wanted=wanted):
                out = tempfile.mkdtemp(dir=self.tmp)
                old = os.path.join(out, "pack")
                self.unpacked_by_1_4_0(self.path, old, "room.max", ["room.max", "a.jpg", "A.vrmesh"], wanted)
                for names in (("a.jpg", "a.vrmesh"), ("a.jpg", "a.vrmesh", "b.cgeo"), ("a.jpg",)):
                    self.assertEqual(self.asked_twice(self.path, out, naming(*names)), ("reused", old), names)
                if wanted is None:
                    self.assertEqual(self.asked_twice(self.path, out, lambda _max_path: None), ("reused", old))

    def test_1_4_0_is_unpacked_once_more_only(self):
        """Not for a file that is none, nor for one the pack does not hold."""
        path = self.pack([("room.max", b"MAX"), ("bad.vrmesh", b"not one")], name="bad.zip")
        for name in ("bad.vrmesh", "absent.vrmesh"):
            with self.subTest(name):
                out = tempfile.mkdtemp(dir=self.tmp)
                self.unpacked_by_1_4_0(path, os.path.join(out, "bad"), "room.max", ["room.max"], [name])
                new = os.path.join(out, "bad (2)")
                self.assertEqual(self.asked_twice(path, out, naming(name)), ("unpacked", new))
                self.assertEqual(self.asked_twice(path, out, naming(name)), ("reused", new))

    def test_1_4_0_left_out_for_space(self):
        """The disk had no room for the proxies: the folder serves until it has, as one of this version does."""
        path = self.pack([("room.max", b"MAX"), ("p/old.vrmesh", OLDER)], name="short.zip")
        old = os.path.join(self.out, "short")
        self.unpacked_by_1_4_0(path, old, "room.max", ["room.max"], ["old.vrmesh"],
                               no_space={"needs": 1000, "files": ["p/old.vrmesh"]})
        for free, expected in ((999, ("reused", old)), (1 << 40, ("unpacked", os.path.join(self.out, "short (2)")))):
            usage = types.SimpleNamespace(free=free)
            with self.subTest(free=free), mock.patch.object(archive.shutil, "disk_usage", lambda _folder, u=usage: u):
                self.assertEqual(self.asked_twice(path, self.out, naming("old.vrmesh")), expected)
        self.assertEqual(self.listing(expected[1]), sorted((archive.MARKER, "room.max", "old.vrmesh")))

    def test_1_4_0_a_pack_of_several_scenes(self):
        path = self.pack([("one.max", b"1"), ("two.max", b"2"), ("old.vrmesh", OLDER)], name="two.zip")
        top = os.path.join(self.out, "two")
        self.unpacked_by_1_4_0(path, top, None, [], None)
        self.unpacked_by_1_4_0(path, os.path.join(top, "one"), "one.max", ["one.max"], ["old.vrmesh"])
        for mode in ("unpacked", "reused"):
            one = archive.unpack(path, "one.max", dest_parent=self.out, references=naming("old.vrmesh"))
            self.assertEqual((one.mode, one.folder), (mode, os.path.join(top, "one (2)")))
        self.assertEqual((self.listing(self.out), self.listing(top)),
                         (["two"], sorted((archive.MARKER, "one", "one (2)"))))

    def test_a_marker_without_the_older_layout(self):
        folder = os.path.join(self.out, "pack")
        os.mkdir(folder)
        max_path, ident = os.path.join(folder, "room.max"), archive._ident(self.path, os.stat(self.path))
        kinds = ["cgeo", "vrmesh"]
        for wanted in (None, ["a.vrmesh"]):
            for proxies, serves in ((kinds, False), (kinds + [3, ["vrmesh:vray"]], False), (None, False),
                                    ("vrmesh:vray", False), (kinds + ["vrmesh:vray"], True)):
                with self.subTest(wanted=wanted, proxies=proxies):
                    self.write_marker(self.path, folder, "room.max", 1, wanted=wanted, proxies=proxies)
                    self.assertEqual(archive._marker_matches(archive._read_marker(folder), ident, "room.max",
                                                             naming("a.vrmesh"), max_path), serves)


@unittest.skipIf(numpy is None, "numpy missing")
class FromZipToMesh(Proxies):
    def setUp(self):
        super().setUp()
        package = archive.__name__.split(".")[0]
        self.scene, self.textures, self.report, self.assets, self.cfb = (importlib.import_module(package + n) for n in (
            ".convert.scene", ".convert.textures", ".convert.report", ".reader.assets", ".reader.cfb"))

    def references(self, max_path):
        """What packs._referenced_maps does (packs.py needs bpy)."""
        with self.cfb.CompoundFile(max_path) as cf:
            return {e.name for e in self.assets.AssetTable.from_file(cf) if e.name}

    def described(self, max_path):
        """The scene description, and the kind of each VRayProxy node."""
        desc = self.scene.read(max_path, files=self.textures.TextureIndex(max_path))
        return desc, {n.name: n.kind for n in desc.nodes if n.class_name == "VRayProxy"}

    def test_the_proxy_is_found_in_the_pack_folder(self):
        path = self.pack([("Pack/scene/room.max", read(os.path.join(FIXTURES, "proxies.max"))),
                          ("Pack/proxies/proxies.vrmesh", read(os.path.join(FIXTURES, "proxies.vrmesh"))),
                          ("Pack/proxies/other.vrmesh", VRMESH)])
        r = archive.unpack(path, dest_parent=self.out, references=self.references)
        self.assert_holds(r, "proxies.vrmesh")
        self.assertEqual(r.unwanted, 1)
        index = self.textures.TextureIndex(r.max_path)
        self.assertEqual(index.find("proxies.vrmesh", "").path, os.path.join(r.folder, "proxies.vrmesh"))
        _desc, kinds = self.described(r.max_path)
        self.assertEqual(kinds, {"FixtureProxy": self.scene.MESH, "FixtureProxyFlip": self.scene.MESH})

    def test_a_proxy_left_out_is_a_placeholder_with_a_line(self):
        max_bytes = read(os.path.join(FIXTURES, "proxies.max"))
        big = read(os.path.join(FIXTURES, "proxies.vrmesh")) + b"\0" * len(max_bytes)
        path = self.pack([("room.max", max_bytes), ("far/proxies.vrmesh", big)])
        r = archive.unpack(path, dest_parent=self.out, references=self.references,
                           limits=archive.Limits(file_bytes=len(max_bytes)))
        self.assert_holds(r)
        desc, kinds = self.described(r.max_path)
        self.assertEqual(kinds, {"FixtureProxy": self.scene.EMPTY, "FixtureProxyFlip": self.scene.EMPTY})
        reason = "larger than %s, the most MaxDrop unpacks for one file" % archive._size_text(len(max_bytes))
        self.assert_reported(desc, r, "far/proxies.vrmesh", reason)

    def assert_reported(self, desc, result, path, reason):
        text = self.report.gather(desc, pack=result).text()
        self.assertIn("\n  Refused: 1: %s (%s)\n" % (path, reason), text)
        self.assertIn("\n    proxies.vrmesh: in the archive, refused: %s\n" % reason, text)

    def test_a_damaged_proxy_is_a_placeholder_with_a_line(self):
        proxy = read(os.path.join(FIXTURES, "proxies.vrmesh"))
        path = self.pack([("room.max", read(os.path.join(FIXTURES, "proxies.max"))), ("p/proxies.vrmesh", proxy)],
                         compression=zipfile.ZIP_STORED)
        write(path, read(path).replace(proxy, proxy[:-1] + bytes([proxy[-1] ^ 0x55])))
        r = archive.unpack(path, dest_parent=self.out, references=self.references)
        self.assert_holds(r)
        desc, kinds = self.described(r.max_path)
        self.assertEqual(kinds, {"FixtureProxy": self.scene.EMPTY, "FixtureProxyFlip": self.scene.EMPTY})
        self.assert_reported(desc, r, "p/proxies.vrmesh", archive.DAMAGED)


if __name__ == "__main__":
    unittest.main()
