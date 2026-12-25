# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""tools/fixtures/blank_cgeo.py on .cgeo heads built here."""
import contextlib
import importlib.util
import io
import os
import struct
import tempfile
import unittest
import zlib
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_spec = importlib.util.spec_from_file_location("blank_cgeo", os.path.join(ROOT, "tools", "fixtures", "blank_cgeo.py"))
blank_cgeo = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(blank_cgeo)

DATED = "Date created: 2026-12-24 23:47:27"
BLANK = "Date created: 0000-00-00 00:00:00"
# After the head: its own digits and a line like the head's are data
BLOCKS = b"\0\0\0\0\xa1\xcc\xd0\xfa" + zlib.compress(b"123" * 50) + b"\nDate created: 2026-12-24 23:47:27\n"


def cgeo(date=DATED, version="Version: 8", length=None):
    text = ("\nChaos Corona Proxy file.\nThis file is BINARY.\n%s\n%s\nNumber of faces: 12\n"
            "Original object name: Fixture2026-12-24\nTime per animation snapshot [microseconds]: 33333\n"
            "Scale: 0.0393700786\nCompressed: True\n\n" % (version, date)).encode("utf-8")
    return b"C" + struct.pack("<I", len(text) if length is None else length) + text + BLOCKS


class BlankCgeo(unittest.TestCase):
    def test_only_the_digits_of_the_date_change(self):
        self.assertEqual(blank_cgeo.blank(cgeo()), cgeo(BLANK))
        self.assertEqual(blank_cgeo.blank(cgeo(BLANK)), cgeo(BLANK))

    def test_another_file_is_refused(self):
        cases = {
            "empty": b"", "short": b"C\1\0", "no C": b"D" + cgeo()[1:],
            "a head longer than the file": cgeo(length=1 << 20), "a head cut before the date": cgeo(length=60),
            "version 7": cgeo(version="Version: 7"), "version 80": cgeo(version="Version: 80"),
            "no version": cgeo(version="Kind: 8"), "two versions": cgeo(version="Version: 8\nVersion: 9"),
            "no date": cgeo("Author: 8"), "two dates": cgeo(DATED + "\n" + DATED),
            "another shape": cgeo("Date created: 24 Dec 2026"), "more on the line": cgeo(DATED + " +07:00"),
            "a second date in lower case": cgeo(DATED + "\n" + DATED.lower()),
            "a second date behind a CR": cgeo(DATED + "\nOriginal material name: a\r" + DATED),
            "a second date behind a NUL": cgeo(DATED + "\nOriginal material name: a\0" + DATED),
        }
        for name, data in cases.items():
            with self.subTest(name), self.assertRaises(ValueError):
                blank_cgeo.blank(data)

    def test_cli_writes_in_place_and_leaves_a_refused_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            good, bad = os.path.join(tmp, "good.cgeo"), os.path.join(tmp, "bad.cgeo")
            refused = cgeo(version="Version: 9")
            for path, data in ((good, cgeo()), (bad, refused)):
                with open(path, "wb") as f:
                    f.write(data)
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                self.assertEqual(blank_cgeo.main(["blank_cgeo", bad, good]), 1)
                self.assertEqual(blank_cgeo.main(["blank_cgeo", good]), 0)
                self.assertEqual(blank_cgeo.main(["blank_cgeo"]), 2)
            for path, data in ((good, cgeo(BLANK)), (bad, refused)):
                with open(path, "rb") as f:
                    self.assertEqual(f.read(), data)
            self.assertEqual(sorted(os.listdir(tmp)), ["bad.cgeo", "good.cgeo"])
            self.assertIn("good.cgeo: date blanked", out.getvalue())
            self.assertIn("good.cgeo: already blank", out.getvalue())
            self.assertIn("bad.cgeo: ", err.getvalue())

    def test_a_failed_write_leaves_nothing_behind(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stderr(io.StringIO()):
            path = os.path.join(tmp, "a.cgeo")
            with open(path, "wb") as f:
                f.write(cgeo())
            with mock.patch.object(blank_cgeo.os, "replace", side_effect=PermissionError("in use")):
                self.assertEqual(blank_cgeo.main(["blank_cgeo", path]), 1)
            self.assertEqual(os.listdir(tmp), ["a.cgeo"])
            with open(path, "rb") as f:
                self.assertEqual(f.read(), cgeo())


if __name__ == "__main__":
    unittest.main()
