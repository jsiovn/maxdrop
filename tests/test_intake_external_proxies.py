# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests of how maxdrop/intake/external.py unpacks the proxy files of a .rar or .7z: apart from the scene and its maps,
the damaged ones left out, and what still ends the unpack. Python stands in for the unpackers; the real ones are in
test_intake_external_real.py. No Blender.

    python -I -m unittest discover tests
"""
import errno
import os
import sys
import tempfile
import time
import types
import unittest
from unittest import mock

_TESTS = "maxdrop_tests"  # tests/ as a package: its files share their support modules, alone or under discover
if _TESTS not in sys.modules:
    _tests = types.ModuleType(_TESTS)
    _tests.__path__ = [os.path.dirname(os.path.abspath(__file__))]
    sys.modules[_TESTS] = _tests
from maxdrop_tests.intake_external_support import (  # noqa: E402 (after the loader)
    archive, BSDTAR, external, folder_files, PackError, PY, SEVENZIP, StandIn, Tool, UNRAR,
)

PROXY = b"vrmesh\0X"
PROXIES = ["p%d.vrmesh" % i for i in range(8)]
# A program: argv is the folder to write to ("" for a test run) and the list file. It writes every file it is asked for,
# the damaged ones too, and ends with CODE when there was one.
PROGRAM = """
import os, sys, time
out, names = sys.argv[1:3]
paths = [n for n in open(names, encoding='utf-8').read().replace('\\0', '\\n').split('\\n') if n]
asked = [n.replace('\\\\', '/').rsplit('/', 1)[-1] for n in paths]
with open(LOG, 'a') as f:
    f.write(' '.join([NAME if out else NAME + ' tests'] + asked) + '\\n')
bad = [n for n in asked if n in BAD]
if out:
    for n in asked + EXTRA * any(n.endswith('.vrmesh') for n in asked):
        with open(os.path.join(out, n), 'wb') as f:
            f.write(b'broken' if n in bad else PROXY)
if bad:
    for path, n in zip(paths, asked):
        if n in bad:
            sys.stderr.write(SAYS % path + '\\n')
    time.sleep(SLEEPS)
    sys.exit(CODE)
"""
CODES = {UNRAR: 3, SEVENZIP: 2, BSDTAR: 1}
SAYS = {UNRAR: "%s      - checksum error", SEVENZIP: "ERROR: CRC Failed : %s", BSDTAR: "%s: Checksum error: CRC32"}
NAMES = {UNRAR: "UnRAR", SEVENZIP: "7-Zip", BSDTAR: "bsdtar"}


class ProxyRuns(StandIn):
    def setUp(self):
        super().setUp()
        self.third = Tool(BSDTAR, PY, (3, 8, 8))
        self.log = os.path.join(tempfile.mkdtemp(prefix="maxdrop-ext-log-"), "runs")
        self.addCleanup(external._remove_tree, os.path.dirname(self.log))
        self.tests = {}             # flavor -> the script of its test run, the program itself when it has none
        patch = mock.patch.object(external, "verify_args", lambda tool, path, list_file: [
            PY, "-I", "-c", self.tests.get(tool.flavor, self.scripts[tool.flavor]), "", list_file])
        patch.start()
        self.addCleanup(patch.stop)
        self.names = list(PROXIES)
        self.folder = "pack"        # of the proxy files in the archive

    def _list(self, tool, path):
        stored = [self.folder + "\\" + n for n in self.names]
        return super()._list(tool, path) + [archive.Entry(name=n, size=len(PROXY), key=(tool, n)) for n in stored]

    def program(self, flavor, *bad, code=None, says=None, sleeps=0, extra=()):
        return "LOG, NAME, BAD, CODE, SAYS, SLEEPS, EXTRA, PROXY = %r\n%s" % (
            (self.log, NAMES[flavor], bad, CODES[flavor] if code is None else code, says or SAYS[flavor], sleeps,
             list(extra), PROXY), PROGRAM)

    def proxy_runs(self):
        """How many proxy files each run for them asked for, a test run as a negative number."""
        return [r.count(".vrmesh") * (-1 if "tests" in r else 1) for r in self.runs() if ".vrmesh" in r]

    def unpack(self, *tools, **options):
        self.use(*tools)
        return archive.unpack(self.pack, references=lambda _p: ["wood.jpg"] + self.names, **options)

    def runs(self):
        with open(self.log) as f:
            return f.read().splitlines()

    def assert_left_out(self, result, *bad):
        self.assertEqual(sorted(folder_files(result.folder)),
                         sorted(["scene.max", "wood.jpg"] + [n for n in self.names if n not in bad]))
        self.assertEqual(set(folder_files(result.folder).values()), {PROXY})
        self.assertEqual(result.refused, [(self.folder + "/" + n, archive.DAMAGED) for n in bad])
        self.assertEqual(result.written, 2 + len(self.names) - len(bad))
        self.assertEqual(self.left(), ["scene", "scene.rar"])

    def assert_ends(self, message, *tools, **options):
        with self.assertRaisesRegex(PackError, message) as caught:
            self.unpack(*tools, **options)
        self.assertEqual(self.left(), ["scene.rar"])
        return str(caught.exception)


class DamagedTests(ProxyRuns):
    def test_a_pack_without_damage_takes_one_run_more(self):
        self.scripts[UNRAR] = self.program(UNRAR)
        self.assert_left_out(self.unpack(self.first))
        every = " ".join(["UnRAR"] + PROXIES)
        self.assertEqual(self.runs(), ["UnRAR scene.max", "UnRAR wood.jpg", every])
        os.remove(self.log)
        external._remove_tree(os.path.join(self.tmp, "scene"))
        self.assert_left_out(self.use(self.first)())  # every file of the pack: the scene is written with the maps
        self.assertEqual(self.runs(), ["UnRAR scene.max wood.jpg", every])

    def test_no_proxy_no_run(self):
        self.names = []
        self.scripts[UNRAR] = self.program(UNRAR)
        self.assert_left_out(self.unpack(self.first))
        self.assertEqual(self.runs(), ["UnRAR scene.max", "UnRAR wood.jpg"])

    def test_the_damaged_ones_are_named_by_a_test_run(self):
        """However many there are, a failed run, a test run and a run for the others: each run of a solid archive is a
        decompression of all of it."""
        for flavor, tool in ((UNRAR, self.first), (SEVENZIP, self.second)):
            for bad in (("p5.vrmesh",), ("p0.vrmesh", "p3.vrmesh", "p7.vrmesh"), tuple(PROXIES)):
                with self.subTest(tool.label, damaged=len(bad)):
                    self.scripts[flavor] = self.program(flavor, *bad)
                    result = self.unpack(tool)
                    self.assert_left_out(result, *bad)
                    self.assertEqual(result.backend, tool.label)
                    self.assertEqual(self.proxy_runs(), [8, -8] + [8 - len(bad)] * (len(bad) < 8))
                    external._remove_tree(result.folder)
                    os.remove(self.log)

    def test_halves_where_no_file_is_named(self):
        """bsdtar has no test run; what another program says may not be understood."""
        for flavor, tool in ((UNRAR, self.first), (SEVENZIP, self.second), (BSDTAR, self.third)):
            for bad in (("p5.vrmesh",), ("p0.vrmesh", "p3.vrmesh", "p7.vrmesh"), tuple(PROXIES)):
                with self.subTest(tool.label, damaged=len(bad)):
                    self.scripts[flavor] = self.program(flavor, *bad, says="broken%.0s")
                    result = self.unpack(tool)
                    self.assert_left_out(result, *bad)
                    external._remove_tree(result.folder)

    def test_a_named_file_that_was_not_asked_for(self):
        """A solid archive names what it had to pass: the files asked for are not taken for it."""
        self.scripts[SEVENZIP] = self.program(SEVENZIP, "p5.vrmesh", says="ERROR: CRC Failed : pack\\x.jpg%.0s")
        self.assert_left_out(self.unpack(self.second), "p5.vrmesh")

    def test_a_damaged_map_or_scene_ends_the_unpack(self):
        for bad in ("wood.jpg", "scene.max"):
            self.scripts[UNRAR] = self.program(UNRAR, bad, "p1.vrmesh")
            self.assert_ends("could not be unpacked .*exit code 3", self.first)

    def test_the_next_program_is_not_asked_about_damaged_data(self):
        """It might write what is broken and end with 0, as bsdtar does."""
        self.scripts[UNRAR] = self.program(UNRAR, "p1.vrmesh")
        self.scripts[SEVENZIP] = self.program(SEVENZIP)
        self.assert_left_out(self.unpack(self.first, self.second), "p1.vrmesh")
        self.assertFalse([r for r in self.runs() if "7-Zip" in r])

    def test_the_program_of_the_maps_is_asked_first(self):
        """UnRAR fails at the scene here, whatever the cause: its word on the proxy files would leave them all out."""
        self.scripts[UNRAR] = self.program(UNRAR, "scene.max", "wood.jpg", *PROXIES)
        self.scripts[SEVENZIP] = self.program(SEVENZIP, "p1.vrmesh")
        result = self.unpack(self.first, self.second)
        self.assert_left_out(result, "p1.vrmesh")
        self.assertEqual(result.backend, "7-Zip 26.06")

    def test_the_program_of_the_maps_before_the_one_of_the_scene(self):
        self.scripts[UNRAR] = self.program(UNRAR, "wood.jpg", *PROXIES)
        self.scripts[SEVENZIP] = self.program(SEVENZIP)
        result = self.unpack(self.first, self.second)
        self.assert_left_out(result)
        self.assertEqual(result.backend, "UnRAR 7.23 and 7-Zip 26.06")


class DiskTests(ProxyRuns):
    """A write that fails is no damage: UnRAR has an exit code for it, UnRAR and 7-Zip test the file, bsdtar says so or
    the disk does not take a file of that size."""

    def test_unrar(self):
        for code in (5, 8, 9, 12):
            self.scripts[UNRAR] = self.program(UNRAR, "p1.vrmesh", code=code)
            self.assert_ends("could not be unpacked .*exit code %d" % code, self.first)

    def test_7_zip(self):
        self.scripts[SEVENZIP] = self.program(SEVENZIP, "p1.vrmesh")
        self.assert_left_out(self.unpack(self.second), "p1.vrmesh")
        external._remove_tree(os.path.join(self.tmp, "scene"))
        for test in (self.program(SEVENZIP), self.program(SEVENZIP, "p1.vrmesh", code=8)):
            self.tests[SEVENZIP] = test
            self.assert_ends("could not be unpacked .*exit code 2", self.second)

    def test_a_7_zip_that_cannot_test(self):
        self.scripts[SEVENZIP] = self.program(SEVENZIP, "p1.vrmesh")
        with mock.patch.object(external, "verify_args", lambda tool, path, list_file: [self.tmp + "/none.exe"]):
            self.assert_ends("could not be unpacked .*exit code 2", self.second)

    def test_bsdtar(self):
        self.scripts[BSDTAR] = self.program(BSDTAR, "p1.vrmesh")
        self.assert_left_out(self.unpack(self.third), "p1.vrmesh")
        self.assertFalse([r for r in self.runs() if "tests" in r])
        external._remove_tree(os.path.join(self.tmp, "scene"))
        for says in ("pack/%s: Write failed: No space left on device", "pack/%s: Can't create 'out'"):
            self.scripts[BSDTAR] = self.program(BSDTAR, "p1.vrmesh", says=says)
            self.assert_ends("could not be unpacked .*exit code 1", self.third)

    def test_bsdtar_on_a_disk_that_does_not_take_the_file(self):
        self.scripts[BSDTAR] = self.program(BSDTAR, "p1.vrmesh", says="%s: something else")

        def full(path, *args, **kwargs):
            if os.path.basename(path) == "p1.vrmesh":
                raise OSError(errno.ENOSPC, "No space left on device")
            return open(path, *args, **kwargs)
        with mock.patch.object(external, "open", full, create=True):
            self.assert_ends("Could not unpack scene.rar into .*No space left", self.third)

    def test_the_next_program_after_a_failed_write(self):
        self.scripts[UNRAR] = self.program(UNRAR, "p1.vrmesh", code=9)
        self.scripts[SEVENZIP] = self.program(SEVENZIP)
        result = self.unpack(self.first, self.second)
        self.assert_left_out(result)
        self.assertEqual(result.backend, "UnRAR 7.23 and 7-Zip 26.06")


class UnchangedTests(ProxyRuns):
    """What ends the unpack while proxy files are written, as for a map."""

    def test_a_password(self):
        for flavor, tool in ((UNRAR, self.first), (SEVENZIP, self.second), (BSDTAR, self.third)):
            self.scripts[flavor] = self.program(flavor, "p1.vrmesh", says="%s: Wrong password?")
            self.assertEqual(self.assert_ends("password", tool), archive.password_message(self.pack))

    def test_a_password_only_in_a_name(self):
        """Of a file or of its folder, as download sites give them; a failed write there is no password either."""
        for self.folder, name in (("pack", "Password room.vrmesh"), ("pack\\Password www.example.com", "bad.vrmesh")):
            self.names = [name, "b.vrmesh"]
            for flavor, tool in ((UNRAR, self.first), (SEVENZIP, self.second), (BSDTAR, self.third)):
                with self.subTest(self.folder, tool=tool.label):
                    self.scripts[flavor] = self.program(flavor, name)
                    result = self.unpack(tool)
                    self.assertEqual([why for _n, why in result.refused], [archive.DAMAGED])
                    self.assertIn("b.vrmesh", folder_files(result.folder))
                    external._remove_tree(result.folder)
                    self.scripts[flavor] = self.program(flavor, name, code=9)
                    self.assertIn("exit code 9", self.assert_ends("could not be unpacked", tool))

    def test_the_time_limit(self):
        limits = archive.Limits(seconds=4, free_margin=0)
        for flavor, tool in ((UNRAR, self.first), (SEVENZIP, self.second)):
            self.scripts[flavor] = self.program(flavor, "p1.vrmesh", sleeps=60)
            start = time.monotonic()
            self.assert_ends("longer than 4 seconds", tool, limits=limits)
            self.assertLess(time.monotonic() - start, 20)
        self.scripts[SEVENZIP] = self.program(SEVENZIP, "p1.vrmesh")
        self.tests[SEVENZIP] = self.program(SEVENZIP, "p1.vrmesh", sleeps=60)
        self.assert_ends("longer than 4 seconds", self.second, limits=limits)
        self.assertEqual(self.proxy_runs()[-1], -8)

    def test_a_cancel(self):
        self.scripts[UNRAR] = self.program(UNRAR, "p1.vrmesh", sleeps=60)

        def stop(n):
            if n >= 2 * len(PROXY) and os.path.exists(self.log) and len(self.runs()) > 2:
                raise archive.Cancelled()
        self.assert_ends("cancelled", self.first, watch=stop)

    def test_a_byte_limit(self):
        self.scripts[UNRAR] = self.program(UNRAR, *PROXIES, sleeps=60).replace("b'broken'", "b'B' * (1 << 20)")
        limits = archive.Limits(total_bytes=1 << 20, free_margin=0)
        self.assert_ends("unpacks to more than", self.first, limits=limits)

    def test_other_files_than_asked_for(self):
        self.scripts[UNRAR] = self.program(UNRAR, extra=["evil.vrmesh"])
        self.assert_ends("other files than asked for", self.first)

    def test_a_proxy_not_written(self):
        """Exit 0 and no file: not damage a program found."""
        self.scripts[UNRAR] = self.program(UNRAR).replace("n in asked + EXTRA", "n in [a for a in asked if a != 'p1.vrmesh'] + EXTRA")
        self.assert_ends("did not write p1.vrmesh", self.first)

    def test_a_program_that_cannot_list(self):
        """Its failure is its own: the next one writes the files."""
        self.scripts[UNRAR] = self.program(UNRAR, "p1.vrmesh", code=9)
        self.scripts[SEVENZIP] = self.program(SEVENZIP)
        self.unlistable.add(SEVENZIP)
        self.assert_ends("exit code 9.*7-Zip 26.06: exit code 2", self.first, self.second)


if __name__ == "__main__":
    unittest.main()
