# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests of the fixture tools (tools/cfb.py, tools/sanitize_fixture.py, tools/check_fixture.py) and the scan of
every committed tests/fixtures/*.max and proxy file for user names, computer names and user paths: no Blender, no
network.

    python -I -m unittest discover tests
"""
import contextlib
import glob
import importlib.util
import io
import os
import random
import shutil
import struct
import sys
import tempfile
import unittest
import zlib
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURES = sorted(glob.glob(os.path.join(ROOT, "tests", "fixtures", "*.max")))
PROXIES = sorted(p for ext in ("vrmesh", "cgeo")
                 for p in glob.glob(os.path.join(ROOT, "tests", "fixtures", "*." + ext)))
BOX = os.path.join(ROOT, "tests", "fixtures", "box_poly_standard.max")


def _load(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, "tools", name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


cfb = _load("cfb")
sanitize_fixture = _load("sanitize_fixture")
check_fixture = _load("check_fixture")

FREE, END, FATSECT, NOSTREAM = 0xFFFFFFFF, 0xFFFFFFFE, 0xFFFFFFFD, 0xFFFFFFFF


def build_cfb(big, small, small_name="Small", reverse_big=False):
    """A version 3 compound file (512-byte sectors): stream "Big" in the FAT, stream small_name in the mini stream.
    reverse_big stores the sectors of "Big" in the file in reverse order, as a fragmented file would."""
    ss = 512
    mini = small + b"\0" * (-len(small) % 64)
    n_mini_sectors = len(mini) // 64
    n_ministream = -(-len(mini) // ss)
    n_big = -(-len(big) // ss)
    ms_start, first_big = 3, 3 + n_ministream
    fat = [FREE] * (ss // 4)
    fat[0], fat[1], fat[2] = FATSECT, END, END
    big_chain = list(range(first_big, first_big + n_big))
    if reverse_big:
        big_chain.reverse()
    for chain in (list(range(ms_start, ms_start + n_ministream)), big_chain):
        for i, s in enumerate(chain):
            fat[s] = chain[i + 1] if i + 1 < len(chain) else END
    big_start = big_chain[0]
    chunks = [big[i * ss:(i + 1) * ss].ljust(ss, b"\0") for i in range(n_big)]
    physical = b"".join(chunks[big_chain.index(s)] for s in range(first_big, first_big + n_big))
    minifat = [FREE] * (ss // 4)
    for i in range(n_mini_sectors):
        minifat[i] = i + 1 if i + 1 < n_mini_sectors else END

    def entry(name, kind, child, right, start, size):
        raw = name.encode("utf-16-le") + b"\0\0" if name else b""
        return (raw.ljust(64, b"\0") + struct.pack("<HBB", len(raw), kind, 1)
                + struct.pack("<III", NOSTREAM, right, child) + b"\0" * 36 + struct.pack("<IQ", start, size))

    directory = (entry("Root Entry", 5, 1, NOSTREAM, ms_start, len(mini)) + entry("Big", 2, NOSTREAM, 2, big_start,
                 len(big)) + entry(small_name, 2, NOSTREAM, NOSTREAM, 0, len(small)) + entry("", 0, NOSTREAM,
                 NOSTREAM, 0, 0))
    header = (cfb.MAGIC + b"\0" * 16 + struct.pack("<HHHHH", 0x3E, 3, 0xFFFE, 9, 6) + b"\0" * 6
              + struct.pack("<IIIIIIIII", 0, 1, 1, 0, 4096, 2, 1, END, 0)
              + struct.pack("<109I", 0, *([FREE] * 108)))
    body = (struct.pack("<128I", *fat) + directory + struct.pack("<128I", *minifat)
            + mini.ljust(n_ministream * ss, b"\0") + physical)
    return header + body


def property_stream(code_page, entries, vector=None):
    """A DocumentSummaryInformation-like stream: one section with the code page and property 13, a vector of
    strings (VT_LPSTR, encoded in UTF-16 when the code page is 1200, as the format says) or the typed value given."""
    if vector is None:
        wide = code_page == 1200
        items = b""
        for text in entries:
            raw = (text + "\0").encode("utf-16-le" if wide else "latin-1")
            items += struct.pack("<I", len(raw)) + raw + b"\0" * (-len(raw) % 4)
        vector = struct.pack("<HxxI", 0x101E, len(entries)) + items
    cp = struct.pack("<Hxxhxx", 0x02, code_page - 65536 if code_page > 32767 else code_page)
    props = [(1, cp), (13, vector)]
    offset, table, values = 8 + 8 * len(props), b"", b""
    for pid, value in props:
        table += struct.pack("<II", pid, offset + len(values))
        values += value
    section = struct.pack("<II", 8 + len(table) + len(values), len(props)) + table + values
    fmtid = bytes.fromhex("02d5cdd59c2e1b10939708002b2cf9ae")
    return struct.pack("<HHI", 0xFFFE, 0, 0x2000A) + b"\0" * 16 + struct.pack("<I", 1) + fmtid + struct.pack(
        "<I", 48) + section


SUMMARY = "\x05SummaryInformation"


def _lpstr(raw):
    raw += b"\0"
    return struct.pack("<I", len(raw)) + raw + b"\0" * (-len(raw) % 4)


def summary_stream(props):
    """A SummaryInformation stream: one FMTID_SUMMARY section holding (property id, typed value) pairs."""
    offset, table, values = 8 + 8 * len(props), b"", b""
    for pid, value in props:
        table += struct.pack("<II", pid, offset + len(values))
        values += value + b"\0" * (-len(value) % 4)
    section = struct.pack("<II", 8 + len(table) + len(values), len(props)) + table + values
    return struct.pack("<HHI", 0xFFFE, 0, 0x2000A) + b"\0" * 16 + struct.pack("<I", 1) + \
        sanitize_fixture.FMTID_SUMMARY + struct.pack("<I", 48) + section


def dirty(data, filler=b"Jdoe7Qmz"):
    """The fixture with every identity value set to fake text of the same length, as Max would save it."""
    c = cfb.Compound(data)
    out = bytearray(data)
    for t in sanitize_fixture.identity_values(data):
        fake = (filler * len(t.raw))[:len(t.raw)]
        sanitize_fixture._write(out, c.runs(t.stream), t.offset, fake)
    return bytes(out)


class CompoundFile(unittest.TestCase):
    big = bytes(range(256)) * 20       # 5120 bytes: above the 4096 cut-off, in the FAT
    small = b"mini stream data " * 6   # 102 bytes: in the mini stream

    def test_reads_both_kinds_of_stream(self):
        c = cfb.Compound(build_cfb(self.big, self.small))
        self.assertEqual(sorted(c.names()), ["Big", "Small"])
        self.assertEqual(c.read("Big"), self.big)
        self.assertEqual(c.read("Small"), self.small)

    def test_runs_point_at_the_stream_bytes_in_the_file(self):
        data = build_cfb(self.big, self.small)
        c = cfb.Compound(data)
        for name in ("Big", "Small"):
            self.assertEqual(b"".join(data[o:o + n] for o, n in c.runs(name)), c.read(name))

    def test_a_cycle_in_the_fat_is_refused(self):
        data = bytearray(build_cfb(self.big, self.small))
        big_start = 4
        struct.pack_into("<I", data, 512 + 4 * (big_start + 2), big_start)
        with self.assertRaises(cfb.CfbError):
            cfb.Compound(bytes(data)).read("Big")

    def test_a_stream_larger_than_its_chain_is_refused(self):
        data = bytearray(build_cfb(self.big, self.small))
        struct.pack_into("<I", data, 1024 + 128 + 120, len(self.big) * 4)
        with self.assertRaises(cfb.CfbError):
            cfb.Compound(bytes(data)).read("Big")

    def test_not_a_compound_file(self):
        with self.assertRaises(cfb.CfbError):
            cfb.Compound(b"PK\x03\x04" + b"\0" * 1020)

    def test_a_fragmented_stream_reads_in_stream_order(self):
        data = build_cfb(self.big, self.small, reverse_big=True)
        c = cfb.Compound(data)
        self.assertEqual(c.read("Big"), self.big)
        self.assertGreater(len(c.runs("Big")), 1)
        self.assertEqual(dict(c.streams())["Big"], self.big)

    def test_write_across_two_pieces_of_a_stream(self):
        data = bytearray(build_cfb(self.big, self.small, reverse_big=True))
        c = cfb.Compound(bytes(data))
        sanitize_fixture._write(data, c.runs("Big"), 510, b"ABCDEF")
        expected = self.big[:510] + b"ABCDEF" + self.big[516:]
        self.assertEqual(cfb.Compound(bytes(data)).read("Big"), expected)
        with self.assertRaises(ValueError):
            sanitize_fixture._write(data, c.runs("Big"), len(self.big) - 2, b"ABCD")


class PropertySets(unittest.TestCase):
    def test_utf16_code_page_strings_are_read_whole(self):
        stream = property_stream(1200, ["General", "User Name=jdoe7", "Computer Name=box-42"])
        found = [(raw.decode("utf-16-le"), enc) for _f, _p, _o, raw, enc in sanitize_fixture.strings(stream)]
        self.assertIn(("User Name=jdoe7", sanitize_fixture.WIDE), found)

    def test_utf16_identity_values_are_blanked(self):
        data = build_cfb(b"\0" * 5000, property_stream(1200, ["User Name=jdoe7", "Computer Name=box-42"]),
                         small_name=sanitize_fixture.DOC_SUMMARY)
        targets = sanitize_fixture.identity_values(data)
        self.assertEqual(sorted((t.kind, t.text) for t in targets), [("computer name", "box-42"),
                                                                     ("user name", "jdoe7")])
        new, changed = sanitize_fixture.sanitize(data)
        self.assertEqual(changed, 2)
        self.assertNotIn("jdoe7".encode("utf-16-le"), new)
        self.assertEqual(check_fixture.problems(new, {}), [])

    def test_an_element_of_unknown_type_is_refused(self):
        filetime_in_variants = struct.pack("<HxxI", 0x100C, 1) + struct.pack("<HxxQ", 0x40, 0)
        with self.assertRaises(ValueError):
            list(sanitize_fixture.strings(property_stream(65001, [], vector=filetime_in_variants)))

    def test_a_file_without_the_user_name_slot_is_refused(self):
        data = build_cfb(b"\0" * 5000, property_stream(65001, ["General"]), small_name=sanitize_fixture.DOC_SUMMARY)
        with self.assertRaises(ValueError):
            sanitize_fixture.sanitize(data)
        self.assertIn(("identity slots not found", "-", None), check_fixture.problems(data, {}))


@unittest.skipUnless(os.path.isfile(BOX), "tests/fixtures/box_poly_standard.max is missing")
class Sanitizer(unittest.TestCase):
    def setUp(self):
        with open(BOX, "rb") as f:
            self.clean = f.read()

    def test_finds_what_3ds_max_writes(self):
        # Max 2020: User Name= and Computer Name= in DocumentSummaryInformation; last author (8) and property 34,
        # found because it equals the user name, in SummaryInformation.
        targets = sanitize_fixture.identity_values(self.clean)
        kinds = sorted((t.stream, t.kind) for t in targets)
        self.assertEqual(kinds, sorted([(sanitize_fixture.DOC_SUMMARY, "user name"),
                                        (sanitize_fixture.DOC_SUMMARY, "computer name"),
                                        (sanitize_fixture.SUMMARY, "user name"),
                                        (sanitize_fixture.SUMMARY, "user name")]))
        self.assertTrue(all(t.text == t.blank() for t in targets))

    def test_committed_fixture_is_already_blank(self):
        self.assertEqual(sanitize_fixture.sanitize(self.clean), (self.clean, 0))

    def test_blanks_exactly_the_identity_values(self):
        soiled = dirty(self.clean)
        self.assertNotEqual(soiled, self.clean)
        new, changed = sanitize_fixture.sanitize(soiled)
        self.assertEqual(new, self.clean)
        self.assertEqual(changed, len(sanitize_fixture.identity_values(self.clean)))
        self.assertEqual(sanitize_fixture.sanitize(new), (new, 0))

    def test_cli_rewrites_in_place_without_printing_the_values(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "dirty.max")
            with open(path, "wb") as f:
                f.write(dirty(self.clean))
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(sanitize_fixture.main(["sanitize_fixture", path]), 0)
            with open(path, "rb") as f:
                self.assertEqual(f.read(), self.clean)
            self.assertNotIn("Jdoe", out.getvalue())
            self.assertIn("value(s) blanked", out.getvalue())


@unittest.skipUnless(FIXTURES, "no tests/fixtures/*.max")
class Check(unittest.TestCase):
    def test_every_committed_fixture_is_clean(self):
        for path in FIXTURES:
            with open(path, "rb") as f:
                self.assertEqual(check_fixture.problems(f.read()), [], os.path.basename(path))

    def test_every_committed_fixture_is_small(self):
        for path in FIXTURES:
            self.assertLess(os.path.getsize(path), 1 << 20, os.path.basename(path))

    def inject(self, text, encoding, at=None):
        with open(BOX, "rb") as f:
            data = bytearray(f.read())
        raw = text.encode(encoding)
        at = 100000 if at is None else at  # before the thumbnail, whose picture is not scanned for paths
        data[at:at + len(raw)] = raw
        return bytes(data)

    def kinds(self, data, names=None):
        return {(kind, enc) for kind, enc, _where in check_fixture.problems(data, names)}

    def test_user_and_computer_names_in_both_encodings(self):
        names = {"user name": ["jdoe7"], "computer name": ["box-42"]}
        self.assertIn(("user name", "ASCII"), self.kinds(self.inject("JDOE7", "ascii"), names))
        self.assertIn(("user name", "UTF-16LE"), self.kinds(self.inject("jDoe7", "utf-16-le"), names))
        self.assertIn(("user name", "UTF-16LE"), self.kinds(self.inject("jdoe7", "utf-16-le", 12345), names))
        self.assertIn(("computer name", "ASCII"), self.kinds(self.inject("BOX-42", "ascii"), names))

    def test_the_current_user_and_computer(self):
        names = check_fixture.local_names()
        for kind, values in names.items():
            for value in values:
                self.assertIn((kind, "ASCII"), self.kinds(self.inject(value.upper(), "ascii")), kind)
                self.assertIn((kind, "UTF-16LE"), self.kinds(self.inject(value, "utf-16-le")), kind)

    def test_paths(self):
        self.assertIn(("drive path", "ASCII"), self.kinds(self.inject("D:\\scenes\\a.max", "ascii"), {}))
        self.assertIn(("user folder", "UTF-16LE"), self.kinds(self.inject("C:\\Users\\abc", "utf-16-le"), {}))
        self.assertIn(("user folder", "ASCII"), self.kinds(self.inject("/Users/abc/", "ascii"), {}))
        self.assertIn(("drive path", "UTF-16LE"), self.kinds(self.inject("e:/maps/wood.jpg", "utf-16-le"), {}))
        self.assertIn(("network path", "ASCII"), self.kinds(self.inject("\\\\fileserver\\share", "ascii"), {}))

    def test_a_non_ascii_name_in_utf8(self):
        names = {"user name": ["jürgen"]}
        self.assertIn(("user name", "UTF-8"), self.kinds(self.inject("JÜRGEN", "utf-8"), names))
        self.assertIn(("user name", "ASCII"), self.kinds(self.inject("jürgen", "cp1252"), names))

    def test_a_string_across_a_sector_boundary(self):
        big = bytearray(b"\0" * 5120)  # above the 4096-byte cut-off: in the FAT
        text = "C:\\Users\\abc\\maps".encode("utf-16-le")
        big[512 - 10:512 - 10 + len(text)] = text
        data = build_cfb(bytes(big), b"y" * 100, reverse_big=True)
        self.assertNotIn(text, data)
        self.assertIn(("user folder", "UTF-16LE", "Big"), check_fixture.problems(data, {}))

    def test_a_blank_that_is_not_blank(self):
        with open(BOX, "rb") as f:
            data = dirty(f.read())
        self.assertIn(("identity property not blank", "-"), self.kinds(data, {}))

    def test_a_compressed_stream_is_scanned_unpacked(self):
        import gzip
        big = gzip.compress(b"\0" * 3000 + "c:\\Users\\abc".encode("utf-16-le") + b"\0" * 3000)
        data = build_cfb(big.ljust(5000, b"\0"), b"x" * 100)
        self.assertNotIn(b"U\0s\0e\0r\0s", data)
        found = check_fixture.problems(data, {})
        self.assertIn(("user folder", "UTF-16LE", "Big"), found)

    RUN = "\\\\fileserver\\share".encode("ascii")  # a network path, as a thumbnail's pixels can spell one

    def test_a_path_in_the_thumbnail_picture_is_skipped(self):
        # maxdrop-6n0.6.13: the picture of PIDSI_THUMBNAIL (VT_CF) is pixels, never a name; a string property is not
        def stream(title, picture):
            return summary_stream([(2, struct.pack("<I", 0x1E) + _lpstr(title)),
                                   (17, struct.pack("<II", 0x47, 4 + len(picture)) + b"\xff" * 4 + picture)])
        picture = b"\0" * 40 + self.RUN + b"\0" * 40
        clean = build_cfb(b"\0" * 5120, stream(b"plain", picture), small_name=SUMMARY)
        self.assertIsNotNone(check_fixture.thumbnail(cfb.Compound(clean).read(SUMMARY)))
        self.assertNotIn("network path", {k for k, _e in self.kinds(clean, {})})
        named = build_cfb(b"\0" * 5120, stream(self.RUN, b"\0" * 64), small_name=SUMMARY)
        self.assertIn(("network path", "ASCII", SUMMARY), check_fixture.problems(named, {}))
        self.assertIn(("network path", "ASCII", None), check_fixture.problems(named, {}), "the file view too")
        # a picture that runs past its section: nothing skipped
        bad = bytearray(stream(b"plain", picture))
        at = bad.index(struct.pack("<I", 0x47))
        bad[at + 4:at + 8] = struct.pack("<I", 1 << 20)
        broken = build_cfb(b"\0" * 5120, bytes(bad), small_name=SUMMARY)
        self.assertIsNone(check_fixture.thumbnail(cfb.Compound(broken).read(SUMMARY)))
        self.assertIn("network path", {k for k, _e in self.kinds(broken, {})})

    def test_the_thumbnail_of_a_saved_file(self):
        # box_poly_standard's thumbnail fills its SummaryInformation stream from byte 260, in the FAT
        with open(BOX, "rb") as f:
            data = f.read()
        c = cfb.Compound(data)
        start, stop = check_fixture.thumbnail(c.read(SUMMARY))
        self.assertLess(start, stop)

        def at(offset, text):
            out = bytearray(data)
            sanitize_fixture._write(out, c.runs(SUMMARY), offset, text)
            return bytes(out)
        self.assertEqual(check_fixture.problems(at(start + 1000, self.RUN)), [], "in the picture: skipped")
        self.assertIn(("network path", "ASCII"), self.kinds(at(start - 60, self.RUN), {}), "before it: found")
        self.assertIn(("user name", "UTF-16LE"), self.kinds(at(start + 1000, "jdoe7".encode("utf-16-le")),
                                                            {"user name": ["jdoe7"]}), "a name: still found")

    def test_cli_names_the_kind_not_the_string(self):
        with tempfile.TemporaryDirectory() as tmp:
            clean = os.path.join(tmp, "clean.max")
            shutil.copy(BOX, clean)
            dirty_path = os.path.join(tmp, "dirty.max")
            with open(dirty_path, "wb") as f:
                f.write(self.inject("Q:\\private\\scene.max", "ascii"))
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                self.assertEqual(check_fixture.main(["check_fixture", clean]), 0)
                self.assertEqual(check_fixture.main(["check_fixture", clean, dirty_path]), 1)
            self.assertIn("clean.max: clean", out.getvalue())
            self.assertIn("dirty.max: drive path (ASCII)", err.getvalue())
            self.assertNotIn("private", err.getvalue().replace(dirty_path, ""))

    def test_cli_expands_a_recursive_pattern(self):
        # CI scans "tests/fixtures/**/*": files in subfolders and without an extension are scanned, the folders
        # the pattern also matches are not opened.
        with tempfile.TemporaryDirectory() as tmp:
            os.mkdir(os.path.join(tmp, "sub"))
            shutil.copy(BOX, os.path.join(tmp, "a.max"))
            shutil.copy(BOX, os.path.join(tmp, "sub", "b.max"))
            with open(os.path.join(tmp, "sub", "notes"), "wb") as f:
                f.write(b"plain text")
            with open(os.path.join(tmp, "sub", "dirty"), "wb") as f:
                f.write(b"see Q:\\private\\scene.max")
            os.mkdir(os.path.join(tmp, ".hid"))
            for hidden in (".marker.json", os.path.join(".hid", "inner")):
                with open(os.path.join(tmp, hidden), "wb") as f:
                    f.write(b"see Q:\\private\\scene.max")
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                self.assertEqual(check_fixture.main(["check_fixture", os.path.join(glob.escape(tmp), "**", "*")]), 1)
            for name in ("a.max", "b.max", "notes"):
                self.assertIn(name + ": clean", out.getvalue())
            self.assertIn("dirty: drive path (ASCII)", err.getvalue())
            self.assertNotIn("cannot read", err.getvalue())
            if sys.version_info >= (3, 11):  # CI's Python; glob cannot match hidden names before 3.11
                self.assertIn(".marker.json: drive path (ASCII)", err.getvalue())
                self.assertIn("inner: drive path (ASCII)", err.getvalue())


def cgeo_head(date="Date created: 0000-00-00 00:00:00", length=None):
    """The start of a .cgeo as Corona 12 writes it (version 8), with this line as its date."""
    text = ("\nChaos Corona Proxy file.\nThis file contains an animated Mesh object.\nThis file is BINARY.\n"
            "Version: 8\n%s\nNumber of faces: 12\nNumber of vertices: 8\n"
            "Bounding box size (original units) : 20 30 10\nBounding box size (millimeters) : 508 762 254\n"
            "Original material name: [none]\nOriginal object name: FixtureProxySource\n"
            "Animation snapshot count: 1\nTime per animation snapshot [microseconds]: 33333\n"
            "Animation time start: 0\nScale: 0.0393700786\nCompressed: True\n\n" % date).encode("utf-8")
    return b"C" + struct.pack("<I", len(text) if length is None else length) + text


class ProxyFiles(unittest.TestCase):
    """Files that are not compound files: a .vrmesh and a .cgeo hold their data in zlib streams, a .vrmesh of the older
    layout as it is."""
    NAMES = {"user name": ["jdoe7"], "computer name": ["box-42"]}
    HEAD = b"vrmesh\0" + struct.pack("<I", 0x1000)
    TOO_LARGE = "unreadable: too large to scan"

    def block(self, content):
        packed = zlib.compress(content)
        return struct.pack("<I", len(packed)) + packed

    def test_a_string_inside_a_stream_is_found_at_its_offset(self):
        plain = self.HEAD + self.block(b"\0" * 300)
        self.assertEqual(check_fixture.problems(plain, self.NAMES), [])
        where = "at offset %d" % (len(plain) + 4)
        for kind, text, encoding, label in (
                ("user name", "JDOE7", "ascii", "ASCII"), ("user name", "jdoe7", "utf-16-le", "UTF-16LE"),
                ("computer name", "Box-42", "ascii", "ASCII"), ("user folder", "/Users/abc", "utf-16-le", "UTF-16LE"),
                ("drive path", "D:\\scenes\\a.max", "ascii", "ASCII"),
                ("network path", "\\\\fileserver\\share", "ascii", "ASCII")):
            with self.subTest(kind=kind, encoding=encoding):
                raw = text.encode(encoding)
                data = plain + self.block(b"\0" * 300 + raw + b"\0" * 300) + b"\0" * 4
                self.assertNotIn(raw, data)
                self.assertEqual(check_fixture.problems(data, self.NAMES), [(kind, label, where)])
        accented = plain + self.block("J\u00dcRGEN".encode("utf-8") * 3)
        self.assertEqual(check_fixture.problems(accented, {"user name": ["j\u00fcrgen"]}),
                         [("user name", "UTF-8", where)])

    def test_packed_bytes_that_spell_a_path_are_no_finding(self):
        # Which seed gives such bytes depends on the zlib build; the content holds no ASCII, so no path
        for seed in range(100):
            content = random.Random(seed).getrandbits(8 << 20).to_bytes(1 << 20, "little")
            content = content.translate(bytes(128 + b % 128 for b in range(256)))
            packed = self.block(content)
            if any(pattern.search(packed.decode("latin-1").casefold()) for _kind, pattern in check_fixture.PATTERNS):
                break
        else:
            self.fail("no seed gives packed bytes that read as a path")
        self.assertEqual(check_fixture.problems(self.HEAD + packed, {}), [])
        beside = self.HEAD + packed + b"D:\\scenes\\a.max"
        self.assertEqual(check_fixture.problems(beside, {}), [("drive path", "ASCII", None)])

    def test_a_damaged_or_cut_stream_is_skipped(self):
        whole = zlib.compress(b"\0" * 300 + b"jdoe7" + bytes(range(256)))
        wrong_sum = whole[:-1] + bytes([whole[-1] ^ 1])
        for bad in (wrong_sum, whole[:-6], whole[:2], b"\x78"):
            with self.subTest(length=len(bad)):
                self.assertEqual(check_fixture.problems(self.HEAD + bad, self.NAMES), [])
                data = self.HEAD + bad + b"\xff" * 8
                found = check_fixture.problems(data + whole, self.NAMES)
                self.assertEqual(found, [("user name", "ASCII", "at offset %d" % len(data))])

    def test_a_stream_over_the_cap_is_a_finding_and_the_next_is_scanned(self):
        first = self.HEAD + self.block(b"\0" * 5000)
        data = first + self.block(b"jdoe7" * 20)
        with mock.patch.object(check_fixture, "GZIP_CAP", 5000):
            self.assertEqual(check_fixture.problems(first, self.NAMES), [], "as large as the cap")
        with mock.patch.object(check_fixture, "GZIP_CAP", 4999):
            self.assertEqual(check_fixture.problems(data, self.NAMES), [
                (self.TOO_LARGE, "-", "at offset %d" % (len(self.HEAD) + 4)),
                ("user name", "ASCII", "at offset %d" % (len(first) + 4))])

    def test_a_spent_cap_on_the_whole_file_is_a_finding(self):
        first = self.HEAD + self.block(b"\0" * 5000)
        data = first + self.block(b"\0" * 5000)
        second = (self.TOO_LARGE, "-", "at offset %d" % (len(first) + 4))
        for cap, enough in (("INFLATE_CAP", 10000), ("ZLIB_TRIES", 2)):
            with self.subTest(cap=cap):
                with mock.patch.object(check_fixture, cap, enough):
                    self.assertEqual(check_fixture.problems(data, {}), [])
                with mock.patch.object(check_fixture, cap, enough // 2):
                    self.assertEqual(check_fixture.problems(data, {}), [second])

    def test_the_date_in_the_head_of_a_cgeo(self):
        blocks = b"\xa1\xcc\xd0\xfa" + self.block(b"\0" * 300)
        dated = ("creation date", "-", None)
        self.assertEqual(check_fixture.problems(cgeo_head() + blocks, {}), [])
        for line in ("Date created: 2026-12-24 23:47:27", "Date created: 0000-00-00 00:00:01", "Created: 1798156047",
                     "Created: 20261224T234727", "Date: 2026 12 24",
                     "Created: Thu Dec 24 2026", "Created: 24 december", "Written: 24/12/26", "Written: 24.12.2026",
                     "Written: 23:47"):
            with self.subTest(line=line):
                self.assertEqual(check_fixture.problems(cgeo_head(line) + blocks, {}), [dated])
        for line in ("Created: 00 Dec 0000 00:00", "Date created:", "Objects: 3 -4 5", "Decimals: 3", "Maya: 1"):
            with self.subTest(line=line):
                self.assertEqual(check_fixture.problems(cgeo_head(line) + blocks, {}), [])

    def test_a_head_that_is_no_cgeo_head(self):
        date = "Date created: 2026-12-24 23:47:27"
        cut = cgeo_head(date, length=1 << 20)
        self.assertEqual(check_fixture.problems(cut, {}), [("creation date", "-", None)], "longer than the file")
        for data in (b"", b"C", b"C\1\0\0", b"C\0\0\0\0", ("Created\n" + date).encode(), cgeo_head(date)[1:]):
            with self.subTest(start=data[:8]):
                self.assertEqual(check_fixture.problems(data, {}), [])

    def test_every_committed_proxy_file_is_clean(self):
        self.assertTrue(PROXIES)
        for path in PROXIES:
            with open(path, "rb") as f:
                data = f.read()
            self.assertEqual(check_fixture.problems(data), [], os.path.basename(path))
            whole = [stop for _start, stop, _content in check_fixture._zlib_streams(data) if stop is not None]
            self.assertEqual(bool(whole), os.path.basename(path) != "proxy_old.vrmesh", os.path.basename(path))

    def test_cli_refuses_a_cgeo_without_the_head_it_knows(self):
        with tempfile.TemporaryDirectory() as tmp:
            good, bad = os.path.join(tmp, "good.cgeo"), os.path.join(tmp, "bad.CGEO")
            for path, content in ((good, cgeo_head()), (bad, b"D" + cgeo_head()[1:])):
                with open(path, "wb") as f:
                    f.write(content)
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                self.assertEqual(check_fixture.main(["check_fixture", good]), 0)
                self.assertEqual(check_fixture.main(["check_fixture", bad]), 1)
            self.assertIn("bad.CGEO: text head not found (-)", err.getvalue())

    def test_cli_says_where_and_keeps_the_notice_of_a_short_name(self):
        with tempfile.TemporaryDirectory() as tmp:
            clean, dirty_path = os.path.join(tmp, "clean.vrmesh"), os.path.join(tmp, "dirty.vrmesh")
            for path, content in ((clean, b"\0" * 300), (dirty_path, b"\0" * 300 + b"Q:\\private\\a.max")):
                with open(path, "wb") as f:
                    f.write(self.HEAD + self.block(content))
            out, err = io.StringIO(), io.StringIO()
            short = (("user name", {"jo"}), ("computer name", {"box-42"}))
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), \
                    mock.patch.object(check_fixture, "_local", return_value=short):
                self.assertEqual(check_fixture.main(["check_fixture", clean]), 0)
                self.assertIn("clean.vrmesh: clean", out.getvalue())
                self.assertIn("the local user name is shorter than 3 characters and is not searched for",
                              err.getvalue())
                self.assertEqual(check_fixture.main(["check_fixture", dirty_path]), 1)
            self.assertIn("dirty.vrmesh: drive path (ASCII, stream at offset 15)", err.getvalue())
            self.assertNotIn("private", err.getvalue())


if __name__ == "__main__":
    unittest.main()
