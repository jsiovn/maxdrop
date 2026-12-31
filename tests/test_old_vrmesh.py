# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""tools/fixtures/old_vrmesh.py on .vrmesh files built here, and its committed output."""
import contextlib
import importlib.util
import io
import json
import os
import struct
import tempfile
import unittest
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURES = os.path.join(ROOT, "tests", "fixtures")
_spec = importlib.util.spec_from_file_location("old_vrmesh", os.path.join(ROOT, "tools", "fixtures", "old_vrmesh.py"))
old_vrmesh = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(old_vrmesh)

VERTICES = struct.pack("<9f", 0, 0, 0, 1, 0, 0, 0, 1, -2.5)
FACES = struct.pack("<3i", 0, 1, 2)
FACE_DATA = struct.pack("<IHHi", 0x80000001, 7, 3, 3)
BOX = (0.0, 0.0, -2.5, 1.0, 1.0, 0.0)
# (size, count, id, depends, flags as V-Ray 5.2 writes them, data): flag 0x10 is compression
GEOMETRY = [(12, 3, 0, 1, 0x411, VERTICES), (12, 1, 1, 0, 0x402, FACES), (12, 1, 6, 0, 0x418, FACE_DATA)]
PREVIEW = [(12, 3, 0, 1, 0x11, VERTICES), (12, 1, 1, 0, 0x2, FACES), (12, 1, 6, 0, 0x18, FACE_DATA),
           (5, 1, 8, 0, 0x414, b"names")]


def total(size, count, cid, depends, flags, data):
    words = struct.unpack("<%dI" % (len(data) // 4), data[:len(data) // 4 * 4])
    return (sum(words) + size + count + cid + depends + flags) & 0xFFFFFFFF


def voxel(channels, wrong_sum=0):
    heads = b"".join(struct.pack("<IIHHI", *c[:5]) for c in channels)
    blocks = b""
    for c in channels:
        packed = zlib.compress(c[5])
        blocks += struct.pack("<I", len(packed)) + packed if c[4] & 0x10 else c[5]
    return struct.pack("<I", len(channels)) + heads + blocks + b"".join(
        struct.pack("<I", total(*c) + wrong_sum) for c in channels)


def newer(geometry=None, preview=None, version=0x1000, frames=1, end=b"\0" * 4):
    parts = [geometry or voxel(GEOMETRY), preview or voxel(PREVIEW)]
    at = 19 + len(parts[0])
    table = struct.pack("<IQ6fIQ6fI", 2, 19, *BOX, 1, at, *BOX, 2)
    return struct.pack("<7sIQ", b"vrmesh\0", version, at + len(parts[1])) + b"".join(parts) + table * frames + end


class OldVrmesh(unittest.TestCase):
    def test_the_older_layout(self):
        plain = [(*c[:4], c[4] & 0xF, c[5]) for c in GEOMETRY]
        first, second = voxel(plain), voxel(plain[:2])
        at = 12 + len(first)
        want = (struct.pack("<4sQ", b"vray", at + len(second)) + first + second
                + struct.pack("<IQ6fIQ6fI", 2, 12, *BOX, 1, at, *BOX, 2))
        self.assertEqual(old_vrmesh.derive(newer()), want)

    def test_another_file_is_refused(self):
        whole = newer()
        short = [(12, 4, 0, 1, 0x411, VERTICES)] + GEOMETRY[1:]
        damaged = voxel(GEOMETRY).replace(zlib.compress(VERTICES), b"\xff" * len(zlib.compress(VERTICES)))
        cases = {
            "empty": b"", "a head alone": whole[:19], "the older layout itself": old_vrmesh.derive(whole),
            "another version": newer(version=0x1001), "two frames": newer(frames=2), "no closing 0": newer(end=b""),
            "bytes after the end": whole + b"\0", "cut in its table": whole[:-8],
            "a wrong sum": newer(geometry=voxel(GEOMETRY, wrong_sum=1)),
            "a channel of another size": newer(geometry=voxel(short)), "a damaged stream": newer(geometry=damaged),
            "half a word": newer(geometry=voxel([(5, 1, 0, 1, 0x401, b"abcde")])),
        }
        for name, data in cases.items():
            with self.subTest(name), self.assertRaises(ValueError):
                old_vrmesh.derive(data)

    def test_cli_writes_the_file_and_nothing_for_a_refused_one(self):
        with tempfile.TemporaryDirectory() as tmp:
            source, out = os.path.join(tmp, "in.vrmesh"), os.path.join(tmp, "out.vrmesh")
            shown, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(shown), contextlib.redirect_stderr(err):
                self.assertEqual(old_vrmesh.main(["old_vrmesh", source, out]), 1, "no such file")
                with open(source, "wb") as f:
                    f.write(newer(version=1))
                self.assertEqual(old_vrmesh.main(["old_vrmesh", source, out]), 1)
                self.assertEqual(os.listdir(tmp), ["in.vrmesh"])
                with open(source, "wb") as f:
                    f.write(newer())
                self.assertEqual(old_vrmesh.main(["old_vrmesh", source, out]), 0)
                self.assertEqual(old_vrmesh.main(["old_vrmesh", source]), 2)
            with open(out, "rb") as f:
                self.assertEqual(f.read(), old_vrmesh.derive(newer()))
            self.assertIn("not a .vrmesh of version 0x1000", err.getvalue())

    def test_the_committed_file_is_its_output(self):
        with open(os.path.join(FIXTURES, "proxies.vrmesh"), "rb") as f:
            derived = old_vrmesh.derive(f.read())
        with open(os.path.join(FIXTURES, "proxy_old.vrmesh"), "rb") as f:
            self.assertEqual(f.read(), derived)

    def test_v_ray_shows_the_committed_file_as_the_mesh_it_comes_from(self):
        def line(sidecar, name):
            with open(os.path.join(FIXTURES, sidecar), encoding="utf-8") as f:
                found = next(r for r in map(json.loads, f) if r["name"] == name)
            return {k: v for k, v in found.items() if k != "name"}
        self.assertEqual(line("proxy_layouts.mesh.jsonl", "FixtureLayoutOld"),
                         line("proxies.mesh.jsonl", "FixtureProxy"))


if __name__ == "__main__":
    unittest.main()
