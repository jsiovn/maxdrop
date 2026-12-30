# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests of a VRaySun's exclude or include list, no Blender: maxdrop/reader/nodelists.py and convert/lights/linking.py on
the fixture sun_lists (what its script set) and on scenes built from bytes: which nodes count below a group, nodes
deleted since, damage.

    python -I -m unittest discover tests
"""
import importlib
import os
import struct
import sys
import types
import unittest

_TESTS = "maxdrop_unit_tests"  # tests/unit as a package: its files share their support modules, alone or under discover
if _TESTS not in sys.modules:
    _tests = types.ModuleType(_TESTS)
    _tests.__path__ = [os.path.dirname(os.path.abspath(__file__))]
    sys.modules[_TESTS] = _tests
from maxdrop_unit_tests.controllers_support import (  # noqa: E402 (after the loader)
    _CLASSES, _PKG, Build, C_NODE, cfb, class_entry, classdir, leaf, node, refs34, ROOT, scene,
)
from maxdrop_unit_tests.convert_scene_support import conv  # noqa: E402 (after the loader)
nodelists = importlib.import_module(_PKG + ".reader.nodelists")
ChunkError = importlib.import_module(_PKG + ".reader.chunks").ChunkError
linking = importlib.import_module(conv.__name__.rsplit(".", 1)[0] + ".lights.linking") if conv else None

FIXTURE = os.path.join(ROOT, "tests", "fixtures", "sun_lists.max")
FLOOR, PLATE, HEAD, POST = "FixtureListFloor", "FixtureListPlate", "FixtureListGroup", "FixtureListPost"
# FixtureSun...: (include, light, shadows, the listed nodes, None one deleted since; the nodes that count), by the script
STORED = {"Plain": (False, True, True, []), "Shadow": (False, False, True, [PLATE]),
          "Light": (False, True, False, [PLATE]), "Both": (False, True, True, [PLATE, HEAD]),
          "Only": (True, True, False, [HEAD]), "Cast": (True, False, True, [FLOOR]),
          "None": (True, True, True, []), "Gone": (False, True, True, [None])}
LINKED = {"Shadow": (False, False, True, {PLATE}), "Light": (False, True, False, {PLATE}),
          "Both": (False, True, True, {PLATE, HEAD, POST}), "Only": (True, True, False, {HEAD, POST}),
          "Cast": (True, False, True, {FLOOR}), "None": (True, True, True, set())}


class Fixture(unittest.TestCase):
    def test_the_lists_as_stored(self):
        with cfb.CompoundFile(FIXTURE) as cf:
            sc = scene.Scene.from_file(cf)
            names = {sc.handle(i): sc.node(i).name for i in sc.walk()}
            got = {}
            for i in sc.walk():
                name = sc.node(i).name
                if name.startswith("FixtureSun"):
                    row = nodelists.read(sc, sc.object_stack(sc.node(i).object).base)
                    got[name[len("FixtureSun"):]] = row[:3] + ([names.get(h) for h in row.handles],)
            self.assertEqual(got, STORED)
            floor = next(i for i in sc.walk() if sc.node(i).name == FLOOR)
            self.assertIsNone(nodelists.read(sc, sc.object_stack(sc.node(floor).object).base))
            del sc

    @unittest.skipIf(conv is None, "numpy missing")
    def test_the_nodes_that_count(self):
        """A group's head stands for its member; an empty exclude list and one of a deleted node are no list."""
        desc = conv.read(FIXTURE)
        names = {n.index: n.name for n in desc.nodes}
        got = {}
        for n in desc.nodes:
            links = desc.lights[n.light].links if n.light is not None else None
            if links is not None:
                got[n.name[len("FixtureSun"):]] = links[:3] + ({names[i] for i in links.nodes},)
        self.assertEqual(got, LINKED)
        self.assertEqual(desc.issues, [])


C_SUN = len(_CLASSES)
DIRECTORY = classdir.ClassDirectory.parse(b"".join(
    [class_entry(*c) for c in _CLASSES] + [class_entry(0x732C0383, 0x7D993776, 0x30, "VRaySun")]))


def stored(flags, *handles, count=None):
    """The chunk of a list."""
    return node(0x0200, leaf(0x03E9, struct.pack("<I", len(handles) if count is None else count)),
                leaf(0x03EC, struct.pack("<I", flags)), leaf(0x03EA, struct.pack("<%dI" % len(handles), *handles)))


@unittest.skipIf(conv is None, "numpy missing")
class Bytes(unittest.TestCase):
    """What the fixture does not hold."""

    def setUp(self):
        self.b = Build()

    def place(self, handle, parent=0, head=False):
        """A node of a handle (None: without one) below another node."""
        parts = [leaf(0x0960, struct.pack("<iI", parent, 0x840 if head else 0x800)), leaf(0x0962, "n".encode("utf-16-le"))]
        if handle is not None:
            parts.append(leaf(0x0A32, struct.pack("<I", handle)))
        return self.b.add(node(C_NODE, *parts))

    def links(self, *chunks):
        """light_links of a sun with these chunks."""
        sun = self.b.add(node(C_SUN, refs34(), *chunks))
        return linking.light_links(scene.Scene(node(0x2025, *self.b.objects), DIRECTORY), sun)

    def test_below_a_group(self):
        """Nested groups count, whatever stands below a listed head; not what stands below a node that is no head."""
        outer = self.place(10, head=True)
        inner = self.place(11, outer, head=True)
        member, deep = self.place(12, outer), self.place(13, inner)
        self.place(14, member)
        plain = self.place(20)
        self.place(21, plain)
        self.assertEqual(self.links(stored(6, 20, 10)),
                         (False, True, True, (outer, inner, deep, member, plain)))
        self.assertEqual(self.links(stored(3, 11)), (True, True, False, (inner, deep)))

    def test_a_member_alone(self):
        head = self.place(1, head=True)
        member = self.place(2, head)
        self.place(3, head)
        self.assertEqual(self.links(stored(4, 2)).nodes, (member,))

    def test_nodes_without_a_handle(self):
        self.place(None)
        self.assertIsNone(self.links(stored(6, 0)))
        self.assertEqual(self.links(stored(7, 0)).nodes, ())

    def test_two_nodes_of_one_handle(self):
        """Seen in two scenes: both count."""
        a, b = self.place(5), self.place(5)
        self.assertEqual(self.links(stored(6, 5, 5)).nodes, (a, b))

    def test_what_changes_nothing(self):
        self.place(5)
        self.assertIsNone(self.links())  # no list
        self.assertIsNone(self.links(stored(0, 5)))  # of neither light nor shadows
        self.assertIsNone(self.links(stored(1, 5)))
        self.assertIsNone(self.links(stored(6)))
        self.assertIsNone(self.links(stored(6, 99)))  # deleted since

    def test_damage(self):
        self.place(5)
        bad = {"too few": stored(6, 5, count=2), "too many": stored(6, 5, count=0),
               "a huge count": stored(6, 5, count=0xFFFFFFFF), "a leaf": leaf(0x0200, b"\0" * 8),
               "no flags": node(0x0200, leaf(0x03E9, struct.pack("<I", 0))),
               "short flags": node(0x0200, leaf(0x03E9, struct.pack("<I", 0)), leaf(0x03EC, b"\6")),
               "no count": node(0x0200, leaf(0x03EC, struct.pack("<I", 6))),
               "no handles": node(0x0200, leaf(0x03E9, struct.pack("<I", 1)), leaf(0x03EC, struct.pack("<I", 6))),
               "a container of handles": node(0x0200, leaf(0x03E9, struct.pack("<I", 2)),
                                              leaf(0x03EC, struct.pack("<I", 6)), node(0x03EA, leaf(1, b"\0\0")))}
        for label, chunk in bad.items():
            with self.subTest(label), self.assertRaises(ChunkError):
                self.links(chunk)


if __name__ == "__main__":
    unittest.main()
